"""Leitura do currículo e recursos que comparam o currículo com a vaga (nota de compatibilidade e carta sob medida)."""
import base64
import html
import json
import os
import re
import zipfile
from collections import Counter

from .utils import print_log, remover_acentos, REGEX_EMAIL
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.config_manager as config_mgr
import modules.ia_cliente as ia

LIMITE_TEXTO_CURRICULO = 15000
LIMITE_TEXTO_VAGA = 10000
TAMANHO_MAX_PDF_IA = 15 * 1024 * 1024

# Palavras que não ajudam a medir a aderência (português, inglês e jargão genérico de anúncios de vaga)
STOPWORDS = set("""
a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela pelos pelas para pra com sem sob sobre entre
e ou mas se que quem qual quais cujo onde quando como mais menos muito muita muitos muitas pouco ja nao sim tambem
ao aos à às este esta estes estas esse essa esses essas isso isto aquele aquela seu sua seus suas nosso nossa nossos
nossas voce voces ele ela eles elas nos eu meu minha ser estar ter haver ha sera sao foi era sendo tem temos possui
vaga vagas empresa empresas oportunidade oportunidades requisito requisitos desejavel desejaveis diferencial diferenciais
beneficio beneficios salario remuneracao contratacao clt pj estagio local horario segunda sexta sabado atividades
atividade responsabilidades responsabilidade conhecimento conhecimentos experiencia experiencias profissional profissionais
area areas cargo funcao interessados interessado enviar envie curriculo curriculos email mail contato assunto candidato
candidata candidatos buscamos procuramos estamos contratando contrata selecionar processo seletivo time equipe trabalho
trabalhar atuar atuacao junto todos todas cada bem boa bom grande nivel anos ano mes meses dia dias hora horas regime
modelo presencial hibrido remoto vale refeicao transporte alimentacao plano saude odontologico seguro vida auxilio
pleno junior senior jr sr estagiario estagiaria trainee rh desenvolvedor desenvolvedora analista engenheiro engenheira
programador programadora assistente especialista coordenador coordenadora gerente lider tech
the and or of to in for with on at by from as is are be this that you your we our will an job role team work
""".split())  # Cargos e senioridade também ficam de fora: a nota mede habilidades


# --- Texto do currículo ---
def _texto_pdf(caminho):
    from pypdf import PdfReader
    leitor = PdfReader(caminho)
    return "\n".join((pagina.extract_text() or "") for pagina in leitor.pages)

def _texto_docx(caminho):
    with zipfile.ZipFile(caminho) as arquivo:
        xml = arquivo.read("word/document.xml").decode("utf-8", errors="replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))

def _transcrever_pdf_com_ia(caminho):
    """Para PDFs escaneados (imagem), pede à IA para transcrever o texto."""
    if os.path.getsize(caminho) > TAMANHO_MAX_PDF_IA:
        return ""
    with open(caminho, "rb") as f:
        dados = base64.b64encode(f.read()).decode("utf-8")
    print_log("Currículo sem texto selecionável: transcrevendo com IA...")
    return ia.gerar_conteudo([{"text": "Transcreva todo o texto deste currículo, sem comentários."},
                              {"inline_data": {"mime_type": "application/pdf", "data": dados}}],
                             {"temperature": 0}, timeout=120)

def obter_texto_curriculo(caminho):
    """Texto do currículo (PDF, DOCX ou TXT), com cache: só é lido de novo se o arquivo mudar."""
    if not caminho or not os.path.exists(caminho):
        raise FileNotFoundError(f"Currículo não encontrado: '{caminho}'")
    caminho_abs, info = os.path.abspath(caminho), os.stat(caminho)
    em_cache = cand_db.cache_curriculo_obter(caminho_abs, info.st_mtime, info.st_size)
    if em_cache:
        return em_cache

    extensao = os.path.splitext(caminho)[1].lower()
    texto = ""
    try:
        if extensao == ".pdf":
            texto = _texto_pdf(caminho)
        elif extensao == ".docx":
            texto = _texto_docx(caminho)
        else:
            with open(caminho, "r", encoding="utf-8", errors="replace") as f:
                texto = f.read()
    except Exception as e:
        print_log(f"Não foi possível ler o texto do currículo ({e}).")

    if extensao == ".pdf" and len(texto.strip()) < 200 and ia.ia_configurada():
        try:
            texto = _transcrever_pdf_com_ia(caminho) or texto
        except ia.IAErro as e:
            print_log(f"Falha ao transcrever o currículo com IA: {e}")

    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
    if texto:
        cand_db.cache_curriculo_salvar(caminho_abs, info.st_mtime, info.st_size, texto)
    return texto


# --- Compatibilidade local (sem IA) ---
def _tokens(texto):
    brutos = re.findall(r"[a-z0-9][a-z0-9+#.]*", remover_acentos(texto or "").lower())
    return [t.rstrip(".") for t in brutos]

def _raiz(palavra):
    """Normalização simples para plural ('vendas' == 'venda', 'sistemas' == 'sistema')."""
    return palavra[:-1] if len(palavra) > 4 and palavra.endswith("s") else palavra

def palavras_chave(texto, limite=30, termos_ignorados=()):
    """Termos mais relevantes de um texto (frequência, sem stopwords, números, e-mails, links e termos ignorados)."""
    texto = re.sub(REGEX_EMAIL, " ", texto or "")
    texto = re.sub(r"(https?://|www\.)\S+", " ", texto)
    ignorados = STOPWORDS | {t for termo in termos_ignorados for t in _tokens(termo)}
    contagem = Counter(t for t in _tokens(texto)
                       if len(t) >= 2 and t not in ignorados and not t.replace(".", "").isdigit() and len(t) <= 30)
    return [palavra for palavra, _ in contagem.most_common(limite)]

def nota_compatibilidade_local(texto_curriculo, texto_vaga, termos_ignorados=()):
    """Estimativa sem IA: porcentagem dos termos importantes da vaga que aparecem no currículo."""
    chaves = palavras_chave(texto_vaga, termos_ignorados=termos_ignorados)
    if not chaves or not (texto_curriculo or "").strip():
        return {"nota": None, "pontos_fortes": [], "lacunas": [], "fonte": "local",
                "resumo": "Texto insuficiente para estimar a compatibilidade."}
    vocabulario = {_raiz(t) for t in _tokens(texto_curriculo)}
    encontrados = [c for c in chaves if _raiz(c) in vocabulario]
    faltando = [c for c in chaves if _raiz(c) not in vocabulario]
    nota = round(100 * len(encontrados) / len(chaves))
    return {"nota": nota, "pontos_fortes": encontrados[:8], "lacunas": faltando[:8], "fonte": "local",
            "resumo": f"Estimativa local: {len(encontrados)} de {len(chaves)} termos importantes da vaga aparecem no seu currículo."}


# --- Recursos com IA ---
def _orientacao_do_tipo(categoria):
    orientacao = categorias.ORIENTACAO.get(categoria)
    return f"\nTipo da vaga: {categoria}. {orientacao}\n" if orientacao else ""

def _compatibilidade_ia(texto_curriculo, texto_vaga, categoria="", sem_reserva=False):
    schema = {"type": "OBJECT", "properties": {
        "nota": {"type": "INTEGER", "description": "Aderência de 0 a 100"},
        "pontos_fortes": {"type": "ARRAY", "items": {"type": "STRING"}},
        "lacunas": {"type": "ARRAY", "items": {"type": "STRING"}},
        "resumo": {"type": "STRING"}},
        "required": ["nota", "pontos_fortes", "lacunas", "resumo"]}
    prompt = ("Você é um recrutador experiente. Compare o currículo com a vaga e dê uma nota de 0 a 100 para a aderência "
              "do candidato, considerando requisitos obrigatórios, tecnologias/habilidades, experiência e formação. "
              "Liste até 5 pontos fortes do candidato para esta vaga e até 5 lacunas (requisitos que não aparecem no currículo). "
              "Baseie-se só no que está no currículo, sem supor experiências. "
              "No resumo, escreva 1-2 frases com a recomendação. Responda em português do Brasil.\n"
              f"{_orientacao_do_tipo(categoria)}\n"
              f"CURRÍCULO:\n```\n{texto_curriculo[:LIMITE_TEXTO_CURRICULO]}\n```\n\n"
              f"VAGA:\n```\n{texto_vaga[:LIMITE_TEXTO_VAGA]}\n```")
    dados = ia.gerar_json([{"text": prompt}], schema, temperature=0.2, guardar=True, tarefa="triagem", sem_reserva=sem_reserva,
                          prioridade=ia.P3 if sem_reserva else ia.P2)  # A nota das vagas dos sites (em segundo plano) é a primeira a esperar
    try:
        nota = max(0, min(100, int(dados.get("nota", 0))))
    except (TypeError, ValueError):
        nota = None
    return {"nota": nota, "pontos_fortes": [str(p) for p in dados.get("pontos_fortes", [])][:5],
            "lacunas": [str(p) for p in dados.get("lacunas", [])][:5], "resumo": str(dados.get("resumo", "")), "fonte": "ia"}

def calcular_compatibilidade(texto_curriculo, texto_vaga, termos_ignorados=(), categoria="", sem_reserva=False):
    """Nota de 0 a 100 entre currículo e vaga: usa a IA se configurada, senão a estimativa local.
    termos_ignorados: palavras que não são requisitos (ex.: o nome da empresa). categoria: o tipo da vaga (TI,
    Administrativo, Atendimento, Operacional), para a IA usar a régua certa."""
    if ia.ia_configurada():
        try:
            return _compatibilidade_ia(texto_curriculo, texto_vaga, categoria, sem_reserva)
        except ia.IAErro as e:
            print_log(f"Compatibilidade com IA indisponível ({e}). Usando estimativa local.")
    return nota_compatibilidade_local(texto_curriculo, texto_vaga, termos_ignorados)

def gerar_carta_sob_medida(texto_curriculo, texto_vaga, dados_vaga, nome_candidato, tom="profissional e direto", categoria=""):
    """Escreve um e-mail de candidatura específico para a vaga usando só fatos do currículo. Requer a IA (Gemini ou Claude).
    Fora de TI, a carta é mais curta e destaca o que serve para a função (organização, atendimento, informática...)."""
    schema = {"type": "OBJECT", "properties": {"assunto": {"type": "STRING"}, "corpo": {"type": "STRING"}},
              "required": ["assunto", "corpo"]}
    dados_relevantes = {k: v for k, v in (dados_vaga or {}).items() if v and not k.startswith("_")}
    fora_de_ti = categoria in categorias.CATEGORIAS and categoria != categorias.TI
    regra_do_tipo = ("- A vaga não é de tecnologia: não fale de programação; destaque habilidades do currículo que servem para "
                     "esta função (organização, atendimento ao público, responsabilidade, informática, trabalho em equipe).\n"
                     if fora_de_ti else "")
    base = (config_mgr.get_config().get(f"carta_base_{categorias.CHAVES.get(categoria, '')}") or "").strip()
    regra_da_base = f"- Siga o tom e a estrutura deste texto-base, adaptando à vaga:\n{base}\n" if base else ""
    prompt = ("Escreva um e-mail de candidatura (carta de apresentação) em português do Brasil, personalizado para a vaga abaixo.\n"
              "Regras:\n"
              "- Use SOMENTE informações que estão no currículo; não invente experiências, números, empresas ou certificações.\n"
              + regra_do_tipo + regra_da_base +
              f"- Entre {'80 e 140' if fora_de_ti else '120 e 200'} palavras, tom " + tom + ".\n"
              "- Comece com uma saudação adequada (use o nome da empresa se souber).\n"
              "- Cite 2 ou 3 experiências ou habilidades do currículo que atendem aos requisitos da vaga.\n"
              "- Diga que o currículo está em anexo e demonstre disponibilidade para entrevista.\n"
              f"- Assine como: {nome_candidato}\n"
              "- Sugira também um assunto curto e objetivo para o e-mail.\n\n"
              f"DADOS DA VAGA: {json.dumps(dados_relevantes, ensure_ascii=False)}\n\n"
              f"VAGA:\n```\n{(texto_vaga or '')[:LIMITE_TEXTO_VAGA]}\n```\n\n"
              f"CURRÍCULO:\n```\n{(texto_curriculo or '')[:LIMITE_TEXTO_CURRICULO]}\n```")
    dados = ia.gerar_json([{"text": prompt}], schema, temperature=0.6, timeout=120, tarefa="carta")
    return {"assunto": str(dados.get("assunto", "")).strip(), "corpo": ia.limpar_bloco_codigo(str(dados.get("corpo", "")))}
