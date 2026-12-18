"""Vagas recebidas pelo WhatsApp: separa as vagas de cada mensagem, decide e envia o currículo sozinho.

Fluxo: mensagem -> vagas (IA ou leitura local) -> compatibilidade com o currículo -> decisão -> envio do e-mail
com o assunto pedido no anúncio -> registro em `vagas_recebidas` (e no funil de candidaturas, quando enviada).
"""
import base64
import json
import re
import threading
import time
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from .utils import (print_log, extrair_emails, extrair_telefones, normalizar_telefone, formatar_telefone, remover_acentos,
                    linha_unica, contem_palavra, empresa_pelo_email, extrair_assunto_pedido, converter_data, REGEX_EMAIL, preencher_assunto_pedido)
import modules.agenda as agenda
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.checklist_envio as checklist
import modules.condicoes_vaga as condicoes_vaga
import modules.conferencia_contato as conferencia_contato
import modules.conversa_de_volta as conversa_de_volta
import modules.camada_ia as camada_ia
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.envio_seguro as envio_seguro
import modules.experimentos as experimentos
import modules.provas as provas
import modules.verificacao_empresa as verificacao_empresa
import modules.temperatura as temperatura
import modules.curriculo_por_vaga as curriculo_por_vaga
import modules.email_manager as email_mgr
import modules.entrevistas as entrevistas
import modules.filtro_golpe as filtro_golpe
import modules.inbox_monitor as inbox
import modules.ia_cliente as ia  # Gemini ou Claude, conforme as Configurações
import modules.leitor_de_links as leitor_de_links
import modules.notificacoes as notificacoes
import modules.prazos_vaga as prazos
import modules.prioridade_vagas as prioridade_vagas
import modules.profile_manager as profile_mgr
import modules.qualidade_mensagem as qualidade_mensagem
import modules.registro_envios as registro
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

MODO_AUTOMATICO, MODO_CONFIRMAR = "Automático", "Confirmar"

# Decisões registradas para cada vaga
ENVIADA = "Enviada"
IGNORADA = "Ignorada"
DUPLICADA = "Já enviada"
VIA_WHATSAPP = "Pelo WhatsApp"
SEM_CONTATO = "Sem contato"
BLOQUEADA = "Bloqueada"
LIMITE = "Limite diário"
AGUARDANDO = "Aguardando você"
ERRO = "Erro"
SIMULACAO = "Simulação"
ENVIANDO_WHATSAPP = cand_db.ENVIANDO_WHATSAPP  # Na fila do WhatsApp Web (mensagem + currículo)
AGENDADA = cand_db.AGENDADA_WHATSAPP  # Espera o horário, o limite por hora/dia ou o fim de uma pausa e sai sozinha
CANCELADA = "Cancelada"  # Você desistiu de enviar
SUSPEITA = "Suspeita de golpe"  # Pede dinheiro, senha ou promete ganho fácil: só vai se você mandar
INSCRICAO_LINK = "Inscrição pelo link"  # Sem e-mail nem WhatsApp, mas com link: você se inscreve e marca como feita
PRESENCIAL = "Presencial"  # O anúncio pede para entregar o currículo pessoalmente
PERDIDA = "Perdida por prazo"  # O prazo do anúncio passou com a vaga esperando você
_ENVIAR = "enviar"  # Decisão interna: pode enviar
MAX_TENTATIVAS_DE_ENVIO = 3  # Envio automático pelo WhatsApp que falha: tenta de novo sozinho até aqui
ESPERA_ENTRE_TENTATIVAS_MIN = 30
DIAS_PARA_TENTAR_DE_NOVO = 3  # Vaga antiga que falhou não sai de repente, dias depois
# Não adianta repetir: número sem WhatsApp, currículo faltando, senha errada, destinatário inválido ou bloqueado
_FALHA_DEFINITIVA = re.compile(r"não tem WhatsApp|não foi encontrado|recusados pelo Gmail|lista de bloqueio|inválido|Confira o perfil|Conferência antes do envio")
HABILIDADES = ("excel", "word", "powerpoint", "pacote office", "power bi", "google sheets", "sql", "python", "java", "javascript", "typescript", "php", "c#", ".net", "react",
               "angular", "node", "git", "docker", "aws", "linux", "windows server", "redes", "active directory", "help desk", "suporte técnico", "sap", "totvs", "protheus",
               "erp", "crm", "scrum", "atendimento ao cliente", "atendimento ao público", "telemarketing", "vendas", "negociação", "faturamento", "contas a pagar",
               "contas a receber", "departamento pessoal", "folha de pagamento", "recursos humanos", "logística", "estoque", "almoxarifado", "inglês", "espanhol",
               "marketing digital", "redes sociais", "empilhadeira", "liderança")
HORAS_ENTRE_VAGAS_DO_CONTATO = 24  # Outra vaga do mesmo contato sai um dia depois do último envio, para não insistir com o recrutador
FAIXA_DA_NOTA_DUVIDOSA = 15  # Nota até esse tanto acima do mínimo pede uma conferida
LIMITE_DE_SEMELHANCA = 0.8  # Anúncios com textos ao menos tão parecidos assim podem ser a mesma vaga
HORA_FIM_DA_RESERVA = 18  # Depois disso, os envios reservados podem ser usados por qualquer vaga

# Cada vaga dessas listas começa com uma linha como "BSB 26.10.26" ou "FB 27.10.26"
_CABECALHO_VAGA = re.compile(r"(?m)^[ \t]*(?:[A-Z]{2,5}[ \t]+)?\d{1,2}[./]\d{1,2}[./]\d{2,4}[ \t]*$")
# Prefixo das mensagens copiadas do WhatsApp: "[17:15, 27/10/2026] Rainha: "
_PREFIXO_COPIADO = re.compile(r"(?m)^\[\d{1,2}:\d{2}(?::\d{2})?(?:\s?[APap][Mm])?, \d{1,2}/\d{1,2}/\d{2,4}\] [^:\n]{1,60}: ")
_PALAVRAS_DE_VAGA = re.compile(r"\b(vagas?|curriculos?|cv|contrat\w*|interessad\w*|salario|requisitos|exigencias|beneficios|"
                               r"remuneracao|candidat\w*|oportunidades?|admite|admissao|horario de trabalho|cargo|"
                               r"precisa-se|procura-se|empregos?|selecao|seletivo|rh)\b")
_PALAVRAS_WHATSAPP = ("whatsapp", "whats app", "zap", "wpp", "whats", "wa.me")
# Inscrição por link (site da empresa, Gupy, formulário...). Links do próprio WhatsApp são contato, não inscrição.
_LINK = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"'()]+|\b(?:[a-z0-9-]+\.)*(?:gupy\.io|solides\.jobs|forms\.gle|"
                   r"docs\.google\.com/forms|catho\.com\.br|infojobs\.com\.br|indeed\.com|linkedin\.com/jobs|vagas\.com\.br)"
                   r"[^\s<>\"'()]*")
_LINK_DO_WHATSAPP = re.compile(r"(?i)(wa\.me/|whatsapp\.com/|chat\.whatsapp)")
# Sites de vagas: o link sozinho já é uma vaga, mesmo sem a palavra "vaga" na mensagem
_SITE_DE_VAGAS = re.compile(r"(?i)linkedin\.com/(?:comm/)?jobs/|lnkd\.in/|gupy\.io|solides\.jobs|catho\.com\.br|infojobs\.com\.br|"
                            r"indeed\.com|vagas\.com\.br|glassdoor\.com|bne\.com\.br|empregos\.com\.br")
_VAGA_DO_LINKEDIN = re.compile(r"(?i)linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#\s]*-)?(\d{6,})")
_SUFIXO_LINKEDIN = re.compile(r"(?i)\s*\|\s*linkedin\s*$")
# Nas outras conversas só passa o que fala mesmo de vaga: "contrato" e "oportunidade" também aparecem em conversa comum
_FALA_DE_VAGA = re.compile(r"\b(vagas?|curriculos?|contrata-se|contratando|contratamos|empregos?|processo seletivo|precisa-se|"
                           r"admite-se|estamos admitindo)\b")
# Anúncio que pede para ir pessoalmente: o endereço e o horário são copiados do texto, nunca inventados
_PRESENCIAL = re.compile(r"(?i)\b(compare[cç]a|comparecer|comparecimento|entregar\s+(?:o\s+|seu\s+)?curr[ií]culo|"
                         r"(?:levar|leve|traga|trazer)\s+(?:o\s+|seu\s+)?curr[ií]culo|deixar\s+(?:o\s+|seu\s+)?curr[ií]culo|"
                         r"munid[oa]s?\s+de\s+curr[ií]culo|portando\s+(?:o\s+)?curr[ií]culo|presencialmente|pessoalmente|"
                         r"entrevista\s+(?:no\s+local|presencial)|feir[aã]o|feira\s+de\s+(?:empregos?|oportunidades|vagas)|"
                         r"mutir[aã]o\s+(?:de|do)\s+emprego|"
                         # 13/11/2026: 'ENTREVISTA: 16/11 (SEGUNDA) às 09:30 - Procurar por Fulana' e 'Confirme sua participação'
                         r"entrevistas?\b[^\n\d]{0,15}\d{1,2}/\d{1,2}|procurar\s+(?:por|pel[oa])\b|"
                         r"confirm(?:e|ar)\s+(?:a\s+|sua\s+)?(?:participa[cç][aã]o|presen[cç]a))")
_ENTREVISTA_COM_DATA = re.compile(r"(?i)\bentrevistas?\b[^\n\d]{0,15}\d{1,2}/\d{1,2}")
_ENDERECO = re.compile(r"(?i)(\b(rua|avenida|av\.|rodovia|cep)\b|\b(quadra|qd\.?|lote|lt\.?|loja|sala|conjunto|conj\.?|bloco)\s*[a-z]?\d"
                       r"|\bq[nsl][a-z]?\s*\d|\bn[º°]\s*\d|\b(sia|sig|scs|sds|cln|cls|crs|crn|sqs|sqn|eqn|eqs)\b)")
_DATA_DO_DIA = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
_HORARIO = re.compile(r"(?i)((segunda|ter[cç]a|quarta|quinta|sexta|s[aá]bado|domingo)[^\n\d]{0,25})?"
                      r"\b(?:das|de|a partir das|[àa]s)?\s*\d{1,2}\s*(?:h|:)\s*\d{0,2}\s*(?:h|hs|horas)?"
                      r"(?:\s*(?:[àa]s|at[ée]|a)\s*\d{1,2}\s*(?:h|:)\s*\d{0,2}\s*(?:h|hs|horas)?)?")

SCHEMA_VAGAS = {"type": "OBJECT", "properties": {"vagas": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "cargo": {"type": "STRING"},
    "empresa": {"type": "STRING", "description": "Nome da empresa; vazio se for confidencial ou não informado"},
    "local": {"type": "STRING"},
    "categoria": {"type": "STRING", "enum": list(categorias.CATEGORIAS),
                  "description": "Tipo da vaga: TI, Administrativo, Atendimento (inclui vendas) ou Operacional (estoque, logística, serviços)"},
    "email": {"type": "STRING", "description": "E-mail para enviar o currículo, exatamente como aparece; vazio se não houver"},
    "whatsapp": {"type": "STRING", "description": "Número de WhatsApp para enviar o currículo, se o anúncio pedir; vazio se não"},
    "link": {"type": "STRING", "description": "Link para se candidatar (site, formulário, Gupy...), exatamente como aparece; vazio se não houver"},
    "endereco": {"type": "STRING", "description": "Endereço para entregar o currículo pessoalmente, exatamente como escrito; vazio se o anúncio não pedir"},
    "horario": {"type": "STRING", "description": "Dia e horário para comparecer, exatamente como escrito; vazio se não houver"},
    "assunto_pedido": {"type": "STRING", "description": "Assunto que o anúncio exige no e-mail, exatamente como escrito; vazio se não exigir"},
    "confianca": {"type": "STRING", "enum": ["alta", "media", "baixa"],
                  "description": "Certeza da leitura desta vaga: baixa se o texto ou a imagem estiverem confusos, cortados ou incompletos"},
    "texto": {"type": "STRING", "description": "Texto completo desta vaga, copiado da mensagem"}},
    "required": ["cargo", "empresa", "local", "categoria", "email", "whatsapp", "link", "endereco", "horario", "assunto_pedido",
                 "confianca", "texto"]}}},
    "required": ["vagas"]}


# --- Leitura das mensagens (funções puras) ---
def separar_mensagens_coladas(texto):
    """Separa mensagens copiadas do WhatsApp ('[17:15, 27/10/2026] Rainha: ...'), removendo o prefixo."""
    partes = [p.strip() for p in _PREFIXO_COPIADO.split(texto or "")]
    return [p for p in partes if p]

def separar_vagas(texto):
    """Divide uma mensagem com várias vagas; cada uma começa com uma linha de data ('BSB 26.10.26')."""
    texto = (texto or "").strip()
    inicios = [m.start() for m in _CABECALHO_VAGA.finditer(texto)]
    if len(inicios) <= 1:
        return [texto] if texto else []
    trechos = [texto[inicio:fim].strip() for inicio, fim in zip(inicios, inicios[1:] + [len(texto)])]
    introducao = texto[:inicios[0]].strip()
    if introducao and parece_vaga(introducao):  # Texto antes da primeira data que também é uma vaga
        trechos.insert(0, introducao)
    return [t for t in trechos if t]

def parece_vaga(texto):
    return _PALAVRAS_DE_VAGA.search(remover_acentos(texto or "").lower()) is not None

def pode_ser_vaga(texto):
    """Filtro rápido antes da IA: conversa pessoal ('Tem feijão na geladeira') não gasta tempo nem cota."""
    return (parece_vaga(texto) or tem_link_de_vaga(texto) or
            bool(extrair_emails(texto) or extrair_telefones(_LINK.sub(" ", texto or ""))))  # Número dentro de um link não é telefone

def tem_link_de_vaga(texto):
    return any(_SITE_DE_VAGAS.search(achado.group(0)) for achado in _LINK.finditer(texto or ""))

def tem_cara_de_vaga(texto):
    """Filtro das outras conversas, mais rígido que pode_ser_vaga: o que não passa aqui não é aberto nem sai do computador."""
    return bool(_FALA_DE_VAGA.search(remover_acentos(texto or "").lower())) or tem_link_de_vaga(texto)

def link_canonico(link):
    """O link do LinkedIn muda a cada compartilhamento (rastreio na URL): o número identifica a vaga."""
    achado = _VAGA_DO_LINKEDIN.search(link or "")
    return f"https://www.linkedin.com/jobs/view/{achado.group(1)}" if achado else link

def _pede_whatsapp(texto):
    normalizado = remover_acentos(texto or "").lower()
    return any(p in normalizado for p in _PALAVRAS_WHATSAPP)

_PALAVRAS_MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "em", "para", "com", "a", "o"}

def _titulo(texto):
    """'AUXILIAR DE ESCRITÓRIO' -> 'Auxiliar de Escritório'; siglas curtas ficam em maiúsculas ('SUPORTE DE TI' -> 'Suporte de TI')."""
    def ajustar(i, palavra):
        minuscula = palavra.lower()
        if i and minuscula in _PALAVRAS_MINUSCULAS:
            return minuscula
        if len(palavra) <= 3 and palavra.isalpha() and minuscula not in _PALAVRAS_MINUSCULAS:
            return palavra.upper()  # Siglas: TI, RH, SDR, JR, PJ...
        return minuscula[:1].upper() + minuscula[1:]
    return " ".join(ajustar(i, p) for i, p in enumerate(texto.split()))

def _cargo(trecho):
    linhas = [_SUFIXO_LINKEDIN.sub("", l.strip(" *_-•")) for l in trecho.splitlines() if l.strip(" *_-•") and not _LINK.search(l)]
    for linha in linhas:
        achado = re.match(r"(?i)^(?:vaga|cargo|fun[cç][aã]o)\s*(?:de|para)?\s*[:\-–]\s*(.+)$", linha)
        if achado:
            return achado.group(1).strip()
    for linha in linhas:
        if _CABECALHO_VAGA.fullmatch(linha):
            continue
        if ":" in linha or re.search(r"\d", linha) or len(linha.split()) > 8:
            # "Auxiliar de Produção - Feirão de Oportunidades, 30/10/2026, das 9h às 14h...": o cargo vem antes do traço
            antes_do_traco = re.match(r"^([^\d:\-–]{3,60}?)\s+[-–]\s+\S", linha)
            if antes_do_traco and len(antes_do_traco.group(1).split()) <= 6:
                cargo = antes_do_traco.group(1).strip()
                return _titulo(cargo) if cargo.isupper() else cargo
            continue
        return _titulo(linha) if linha.isupper() else linha
    return ""

def _empresa(trecho, email):
    achado = re.search(r"(?im)^\s*empresa\s*:\s*(.+)$", trecho)
    if achado:
        return achado.group(1).strip()
    if re.search(r"(?i)empresa\s+(de\s+nome\s+)?confidencial", trecho):
        return "Confidencial"
    return empresa_pelo_email(email)

def extrair_link(texto):
    """Primeiro link de inscrição do anúncio (sem os links do próprio WhatsApp e sem 'mailto:'); '' se não houver."""
    for achado in _LINK.finditer(texto or ""):
        link = achado.group(0).rstrip(".,;:!?)]}*_")
        if not _LINK_DO_WHATSAPP.search(link) and "@" not in link:
            return link
    return ""

def instrucoes_presenciais(texto):
    """Se o anúncio pede para comparecer pessoalmente: {'endereco', 'horario'} copiados das linhas do anúncio
    (vazios quando não estão escritos). None se o anúncio não pede isso."""
    linhas = [l.strip(" *_-•\t") for l in (texto or "").splitlines() if l.strip(" *_-•\t")]
    pedidos = [i for i, linha in enumerate(linhas) if _PRESENCIAL.search(linha)]
    if not pedidos:
        return None
    perto = range(max(0, pedidos[0] - 2), min(len(linhas), pedidos[-1] + 4))
    enderecos = [linhas[i] for i in perto if _ENDERECO.search(linhas[i])] or [l for l in linhas if _ENDERECO.search(l)]
    if not enderecos and len(linhas[pedidos[0]]) <= 220:
        enderecos = [linhas[pedidos[0]]]  # Sem rua/quadra escrita: a própria frase com o local ("no Aeroporto de Brasília")
    # Na linha do pedido, primeiro o que vem depois dele: em 05/11/2026 o convite veio numa linha só, com o horário de trabalho
    # ('das 12h30 às 21h30') antes de '...uma entrevista amanhã, 05/11, às 10h?'
    primeira = linhas[pedidos[0]]
    onde = [primeira[_PRESENCIAL.search(primeira).start():], primeira] + [linhas[i] for i in perto if i > pedidos[0]]
    horario = next((h.group(0).strip(" ,.;") for trecho in onde for h in [_HORARIO.search(trecho)] if h), "")
    data = next((d.group(0) for trecho in onde for d in [_DATA_DO_DIA.search(trecho)] if d), "")
    if data and data not in horario:
        horario = f"{data}, {horario}" if horario else data
    return {"endereco": linha_unica(" · ".join(enderecos[:2])), "horario": linha_unica(horario)}

def _completar(vaga, trecho):
    """Tipo da vaga, link de inscrição e instruções para ir pessoalmente (tudo tirado do próprio anúncio)."""
    presencial = instrucoes_presenciais(trecho)
    vaga["categoria"] = categorias.validar(vaga.get("categoria"), vaga.get("cargo"), trecho)
    vaga["link"] = link_canonico(vaga.get("link") or extrair_link(trecho))
    vaga["presencial"] = presencial is not None
    vaga["endereco"] = vaga.get("endereco") or (presencial or {}).get("endereco", "")
    vaga["horario"] = vaga.get("horario") or (presencial or {}).get("horario", "")
    return vaga

def analisar_localmente(texto):
    """Leitura por padrões, usada sem IA: uma entrada por vaga encontrada na mensagem."""
    vagas = []
    for trecho in separar_vagas(texto):
        emails = [e for e in extrair_emails(trecho) if not email_mgr.esta_bloqueado(e)] or extrair_emails(trecho)
        email = emails[0] if emails else ""
        telefones = extrair_telefones(trecho) if _pede_whatsapp(trecho) else []
        if not (parece_vaga(trecho) or email or tem_link_de_vaga(trecho)):
            continue
        vagas.append(_completar({"cargo": _cargo(trecho), "empresa": _empresa(trecho, email), "local": "", "email": email,
                                 "whatsapp": telefones[0] if telefones else "", "assunto_pedido": extrair_assunto_pedido(trecho),
                                 "texto": trecho, "contato_origem": NO_TEXTO_DA_VAGA if email or telefones else ""}, trecho))
    return vagas

# --- De onde veio cada contato ---
NO_TEXTO_DA_VAGA, NA_MENSAGEM, DE_OUTRA_VAGA = "no texto da vaga", "na mensagem, fora do texto da vaga", "de outra vaga da mesma mensagem"
DA_IMAGEM, DA_PAGINA = "lido da imagem pela IA", "na página do link"

def _contatos_do_texto(texto):
    return {e.lower() for e in extrair_emails(texto or "")} | set(extrair_telefones(texto or ""))

def _esta_em(contato, texto):
    if not contato or not texto:
        return False
    return contato.lower() in texto.lower() if "@" in contato else normalizar_telefone(contato) in extrair_telefones(texto)

def origem_dos_contatos(vagas, texto_da_mensagem, com_imagem=False):
    """Marca em cada vaga de onde veio o contato escolhido. A vaga cujo texto tem um contato próprio, mas recebeu outro, fica como 'de outra
    vaga' (a IA pode ter trocado os contatos de duas vagas da mesma mensagem). Contato do fim da mensagem, numa vaga sem contato próprio,
    é o comum ('interessados enviar para...')."""
    for vaga in vagas:
        contato = vaga.get("email") or vaga.get("whatsapp")
        if not contato:
            continue
        if com_imagem and not _esta_em(contato, texto_da_mensagem):
            vaga["contato_origem"] = DA_IMAGEM
        elif _esta_em(contato, vaga.get("texto")):
            vaga["contato_origem"] = NO_TEXTO_DA_VAGA
        elif len(vagas) > 1 and _contatos_do_texto(vaga.get("texto")):
            vaga["contato_origem"] = DE_OUTRA_VAGA
        else:
            vaga["contato_origem"] = NA_MENSAGEM
    return vagas

def _esta_no_texto(valor, texto):
    """O valor sugerido pela IA aparece no anúncio? (palavras de 2+ letras; tolera pontuação e acentos)."""
    palavras = [p for p in re.findall(r"\w{2,}", remover_acentos(valor or "").lower())]
    base = set(re.findall(r"\w{2,}", remover_acentos(texto or "").lower()))
    return bool(palavras) and sum(p in base for p in palavras) >= 0.8 * len(palavras)

def _validar_contatos(vaga, texto_original):
    """Descarta e-mail/telefone que não estão no texto (a IA nunca pode inventar um contato)."""
    base = (texto_original or vaga.get("texto") or "").lower()
    email = (vaga.get("email") or "").strip().lower().rstrip(".")
    if email and (not re.fullmatch(REGEX_EMAIL, email) or email not in base):
        print_log(f"Contato '{email}' descartado: não aparece no texto da vaga.")
        email = ""
    whatsapp = normalizar_telefone(vaga.get("whatsapp")) or ""
    if whatsapp and whatsapp not in extrair_telefones(texto_original or vaga.get("texto", "")):
        whatsapp = ""
    return email, whatsapp

def _contato_do_proprio_texto(trecho, texto_original=None):
    """O contato escrito no texto da vaga que a IA leu, quando ela não o separou (05/11/2026: 'Enviar currículo para: (o e-mail da empresa)' ficou
    'Sem contato'). Sem imagem, ele também precisa estar na mensagem original (a IA nunca inventa contato)."""
    base = (texto_original or trecho or "").lower()
    emails = [e.lower() for e in extrair_emails(trecho or "") if not email_mgr.esta_bloqueado(e) and e.lower() in base]
    if emails:
        return emails[0], ""
    if _pede_whatsapp(trecho or ""):
        do_original = set(extrair_telefones(texto_original or trecho or ""))
        telefones = [t for t in extrair_telefones(trecho or "") if t in do_original]
        if telefones:
            return "", telefones[0]
    return "", ""

def analisar_com_ia(texto, imagem_b64=None, mime_type="image/jpeg"):
    prompt = ("A mensagem abaixo foi recebida no WhatsApp e pode conter nenhuma, uma ou várias vagas de emprego "
              "(ou ser a imagem de divulgação de uma vaga). Liste cada vaga separadamente.\n"
              "Regras: copie e-mail, telefone, link, endereço, horário e assunto exatamente como aparecem; não invente "
              "contatos, links ou endereços; use string vazia quando a informação não existir. Classifique cada vaga em "
              "TI, Administrativo, Atendimento (inclui vendas) ou Operacional (estoque, logística, serviços). "
              "Se não houver vaga de emprego, retorne a lista vazia. " + camada_ia.AVISO_DE_CONTEUDO_EXTERNO)
    parts = [{"text": prompt + (f"\n\nMensagem:\n```\n{texto}\n```" if texto else "")}]
    if imagem_b64:
        parts.append({"inline_data": {"mime_type": mime_type, "data": imagem_b64}})
    dados = ia.gerar_json(parts, SCHEMA_VAGAS, temperature=0, guardar=True, tarefa="triagem", prioridade=ia.P1)
    vagas = []
    for v in dados.get("vagas") or []:
        email, whatsapp = _validar_contatos(v, texto if not imagem_b64 else None)
        trecho = v.get("texto") or texto or ""
        if not email and not whatsapp:
            email, whatsapp = _contato_do_proprio_texto(trecho, texto if not imagem_b64 else None)
        base = texto if not imagem_b64 else trecho  # Na imagem, o texto da vaga é o que a IA leu da própria imagem
        cargo = linha_unica(v.get("cargo"))
        link = (v.get("link") or "").strip()
        if link and link.lower().rstrip("/") not in (base or "").lower():
            print_log(f"Link '{link}' descartado: não aparece no texto da vaga.")
            link = ""
        vaga = {"cargo": _titulo(cargo) if cargo.isupper() else cargo,
                "empresa": linha_unica(v.get("empresa")) or _empresa(trecho, email),
                "local": linha_unica(v.get("local")), "email": email, "whatsapp": whatsapp, "categoria": v.get("categoria"),
                "link": "" if _LINK_DO_WHATSAPP.search(link) else link,
                "endereco": linha_unica(v.get("endereco")) if _esta_no_texto(v.get("endereco"), base) else "",
                "horario": linha_unica(v.get("horario")) if _esta_no_texto(v.get("horario"), base) else "",
                "assunto_pedido": linha_unica(v.get("assunto_pedido")) or extrair_assunto_pedido(trecho),
                "confianca": v.get("confianca") or "", "texto": trecho}
        vagas.append(_completar(vaga, trecho))
    return origem_dos_contatos(vagas, texto, bool(imagem_b64))

def contato_para_o_curriculo(descricao):
    """(e-mail, WhatsApp) que o anúncio dá para o currículo: o e-mail só se houver um. Sem e-mail, o celular que o anúncio pede para o
    currículo (30/11/2026: 'encaminhem o currículo para: WhatsApp: (61) 9...' virou tarefa de link). Só com 'currículo' no texto
    ('atendimento via WhatsApp' é tarefa do cargo, e o número seria o da loja) e só com um único celular: com dois, o app não
    adivinha qual é o do recrutador."""
    emails = [e for e in extrair_emails(descricao) if not email_mgr.esta_bloqueado(e)]
    email = emails[0] if len(emails) == 1 else ""
    pede_o_curriculo_no_whatsapp = _pede_whatsapp(descricao) and "curriculo" in remover_acentos(descricao).lower()
    celulares = [] if email or not pede_o_curriculo_no_whatsapp else [t for t in extrair_telefones(descricao) if len(t) == 11 and t[2] == "9"]
    return email, celulares[0] if len(celulares) == 1 else ""

def completar_pelo_link(vaga):
    """Vaga que só tem o link de um site de vagas: lê a página para ter cargo, empresa, descrição e, se houver, um contato."""
    if not config_mgr.get_config().get("ler_paginas_de_vagas", True) or canal_da_vaga(vaga) != "link" or not tem_link_de_vaga(vaga["link"]):
        return vaga
    pagina = leitor_de_links.ler_link(vaga["link"])
    if not pagina:
        return vaga
    achado_email, achado_whatsapp = contato_para_o_curriculo(pagina["descricao"])
    email = vaga.get("email") or achado_email
    whatsapp = vaga.get("whatsapp") or ("" if email else achado_whatsapp)
    return {**vaga, "cargo": vaga.get("cargo") or pagina["cargo"], "empresa": vaga.get("empresa") or pagina["empresa"],
            "local": vaga.get("local") or pagina["local"], "link": link_canonico(pagina["link"]),
            "email": email, "whatsapp": whatsapp, "publicada": pagina["publicada"], "prazo_site": pagina["prazo"],
            "contato_origem": vaga.get("contato_origem") or (DA_PAGINA if email or whatsapp else ""),
            "texto": f"{vaga.get('texto') or ''}\n{pagina['cargo']}\n{pagina['descricao']}".strip(), "pagina_lida": True}

ADIADA = "adiada"  # A IA não respondeu e o anúncio está na foto: a leitura fica para depois (ver reler_fotos_guardadas)
PREFIXO_RELER = "reler_foto:"
TENTATIVAS_PARA_RELER = 8  # Uma por verificação (a cada 30 min, mais ou menos): umas 4 horas de IA sobrecarregada

def analisar_mensagem(texto, imagem_b64=None, mime_type="image/jpeg"):
    """Vagas contidas na mensagem e a fonte da leitura ('ia', 'local' ou ADIADA: a IA não respondeu e a mensagem tem foto)."""
    if not imagem_b64 and not pode_ser_vaga(texto):
        return [], "local"  # Mensagem comum: nem chama a IA (imagens sempre vão, só a IA consegue lê-las)
    if ia.ia_configurada():
        try:
            vagas = analisar_com_ia(texto, imagem_b64, mime_type)
            if vagas or not tem_link_de_vaga(texto):  # A IA não abre o link: sem mais nada na mensagem, ela não vê a vaga
                return vagas, "ia"
        except ia.IAErro as e:
            if imagem_b64:  # O anúncio quase sempre é a foto, e a leitura local só veria a legenda (24/11/2026: três anúncios se perderam)
                print_log(f"IA indisponível para ler a foto da mensagem ({e}).")
                return [], ADIADA
            print_log(f"IA indisponível para ler a mensagem ({e}). Usando a leitura local.")
    if not (texto or "").strip():
        if imagem_b64:
            print_log("Imagem recebida, mas sem IA configurada não é possível lê-la.")
        return [], "local"
    return analisar_localmente(texto), "local"


# --- Regras de decisão ---
def filtro_palavras(texto):
    """(passou, motivo) segundo as palavras-chave obrigatórias/proibidas das Configurações."""
    cfg = config_mgr.get_config()
    lista = lambda chave: [p.strip() for p in cfg.get(chave, "").split(",") if p.strip()]
    faltando = [p for p in lista("palavras_chave_obrigatorias") if not contem_palavra(texto, p)]
    if faltando:
        return False, f"Faltam palavras obrigatórias: {', '.join(faltando)}."
    proibida = next((p for p in lista("palavras_chave_proibidas") if contem_palavra(texto, p)), None)
    if proibida:
        return False, f"Contém a palavra proibida '{proibida}'."
    contrato = condicoes_vaga.contrato_nao_aceito(texto, cfg.get("contratos_fora"))
    if contrato:
        return False, f"Contrato que você não quer: {contrato}."
    if condicoes_vaga.anuncio_abaixo_do_minimo(texto, cfg.get("salario_minimo")):
        return False, f"Salário abaixo do mínimo que você aceita (R$ {cfg.get('salario_minimo')})."
    return True, ""

def respeitar_o_canal_do_anuncio(vaga):
    """O anúncio diz 'somente e-mail' ou 'currículo só pelo WhatsApp': o outro contato sai da vaga (o app nunca troca de canal sozinho)."""
    canal, trecho = condicoes_vaga.permissao_de_contato(vaga.get("texto"))
    if canal == "email" and vaga.get("whatsapp"):
        print_log(f"Vaga '{vaga.get('cargo') or 'sem título'}': o anúncio diz '{trecho}': o currículo não vai pelo WhatsApp.")
        return {**vaga, "whatsapp": ""}
    if canal == "whatsapp" and vaga.get("email"):
        print_log(f"Vaga '{vaga.get('cargo') or 'sem título'}': o anúncio diz '{trecho}': o currículo não vai por e-mail.")
        return {**vaga, "email": ""}
    return vaga

def preferir_o_whatsapp(vaga):
    """O anúncio aceita o currículo por e-mail e pelo celular: vai pelo WhatsApp, e o e-mail sai da vaga. Você escolheu em 05/12/2026: em
    11/2026, 15 de 30 envios pelo WhatsApp tiveram resposta, contra 13 de 126 por e-mail, e as 15 vagas com os dois contatos tinham ido por
    e-mail, sem nenhuma resposta boa. Fica no e-mail com o envio pelo WhatsApp desligado, com o e-mail na lista de bloqueio e com telefone
    que não é celular (pode não ter WhatsApp). Vem depois de respeitar_o_canal_do_anuncio: o 'somente por e-mail' continua valendo."""
    numero = normalizar_telefone(vaga.get("whatsapp")) or ""
    if (not (vaga.get("email") and len(numero) == 11 and numero[2] == "9") or email_mgr.esta_bloqueado(vaga["email"])
            or not config_mgr.get_config().get("whatsapp_enviar_pelo_whatsapp", False)):
        return vaga
    print_log(f"Vaga '{vaga.get('cargo') or 'sem título'}': o anúncio aceita e-mail e WhatsApp: o currículo vai pelo WhatsApp {formatar_telefone(numero)}.")
    return {**vaga, "email": ""}

def canal_da_vaga(vaga):
    """Como se candidatar: 'email', 'whatsapp', 'link', 'presencial' ou '' (sem contato)."""
    if vaga.get("email"):
        return "email"
    if vaga.get("whatsapp"):
        return "whatsapp"
    if vaga.get("link"):
        return "link"
    return "presencial" if vaga.get("presencial") else ""

def destino_da_vaga(vaga, vaga_id=None):
    """Destino gravado na candidatura (e usado para não se candidatar duas vezes)."""
    canal = canal_da_vaga(vaga)
    return {"email": vaga.get("email"), "whatsapp": cand_db.PREFIXO_WHATSAPP + (vaga.get("whatsapp") or ""),
            "link": cand_db.PREFIXO_LINK + (vaga.get("link") or ""),
            "presencial": f"{cand_db.PREFIXO_PRESENCIAL}{vaga_id or ''}"}.get(canal, "")

def _motivo_presencial(vaga):
    detalhes = " — ".join(p for p in (vaga.get("endereco"), vaga.get("horario")) if p)
    acao = "Ir à entrevista" if _ENTREVISTA_COM_DATA.search(vaga.get("texto") or "") else "Entregar o currículo pessoalmente"
    return acao + (f": {detalhes}." if detalhes else " (veja o anúncio).")

def _maior_espera(*esperas):
    """Entre as esperas (motivo, quando), a que termina por último."""
    return max(filter(None, esperas), key=lambda espera: espera[1], default=None)

def decidir(vaga, nota, contexto):
    """Decide o que fazer com uma vaga (função pura). Retorna (decisão, motivo). Sem e-mail no anúncio, o currículo vai
    pelo WhatsApp do anúncio se essa opção estiver ligada (contexto['enviar_pelo_whatsapp']); com só um link ou um
    endereço, a vaga vira uma tarefa para você (inscrição pelo link ou entrega pessoal)."""
    canal = canal_da_vaga(vaga)
    if not canal:
        return SEM_CONTATO, "O anúncio não tem e-mail, WhatsApp, link de inscrição nem endereço para entregar o currículo."
    if contexto.get("golpe"):
        return SUSPEITA, filtro_golpe.descrever(contexto["golpe"])
    if canal == "whatsapp" and not contexto.get("enviar_pelo_whatsapp"):
        return VIA_WHATSAPP, f"O anúncio pede o currículo pelo WhatsApp {formatar_telefone(vaga['whatsapp'])}."
    if canal == "email" and contexto.get("bloqueado"):
        return BLOQUEADA, f"{vaga['email']} está na lista de bloqueio."
    if contexto.get("ja_enviado"):
        return DUPLICADA, f"Você já se candidatou ({contexto['ja_enviado']})."
    passou, motivo = contexto.get("filtro", (True, ""))
    if not passou:
        return IGNORADA, motivo
    if canal == "link":
        return INSCRICAO_LINK, (f"Inscrição pelo link ({cand_db.dominio_do_link(vaga['link'])}): abra, inscreva-se e "
                                "marque como feita.")
    if canal == "presencial":
        return PRESENCIAL, _motivo_presencial(vaga)
    pelo_whatsapp = canal == "whatsapp"
    minimo = contexto.get("nota_minima", 0)
    if nota is not None and nota < minimo:
        tipo = f" para vagas de {vaga['categoria']}" if vaga.get("categoria") else ""
        return IGNORADA, f"Compatibilidade {nota}/100, abaixo do mínimo de {minimo}{tipo}."
    if contexto.get("modo") != MODO_AUTOMATICO:
        return AGUARDANDO, contexto.get("motivo_espera") or "Modo de confirmação: revise e clique em 'Enviar agora'."
    limite = contexto.get("limite_dia", 0)
    if limite and contexto.get("enviadas_hoje", 0) >= limite:
        return LIMITE, f"Limite de {limite} envios automáticos por dia atingido."
    espera = _maior_espera(contexto.get("espera_contato"), contexto.get("espera_whatsapp") if pelo_whatsapp else None)
    if espera:  # Horário, limite por hora/dia, pausa ou outra vaga do mesmo contato: a vaga fica agendada e sai sozinha depois
        motivo, quando = espera
        return AGENDADA, f"Agendada para {quando:%d/%m às %H:%M}: {motivo}."
    return _ENVIAR, ""


# --- Vagas duvidosas e parecidas ---
def _texto_comparavel(texto):
    return re.sub(r"\W+", " ", remover_acentos(_LINK.sub(" ", texto or "")).lower()).strip()

def vaga_parecida(vaga, dias=30):
    """A vaga recente com o texto quase igual (o mesmo anúncio reescrito ou com outro contato), ou None."""
    texto = _texto_comparavel(vaga.get("texto"))
    if len(texto) < 60:
        return None
    for outra in cand_db.vagas_recentes(dias, limite=5000):  # Com as vagas dos sites, 300 linhas eram só 11 dias
        if outra["id"] == vaga.get("id") or not _mesmo_cargo(vaga.get("cargo"), outra["cargo"]):  # Um cartaz só pode trazer várias vagas, com o mesmo texto e cargos diferentes
            continue
        comparador = SequenceMatcher(None, texto, _texto_comparavel(outra["texto"]), autojunk=False)
        if comparador.quick_ratio() >= LIMITE_DE_SEMELHANCA and comparador.ratio() >= LIMITE_DE_SEMELHANCA:
            return outra
    return None

def _mesmo_cargo(um, outro):
    """Sem o cargo de um dos lados, não dá para dizer que são vagas diferentes."""
    a, b = _texto_comparavel(um), _texto_comparavel(outro)
    return (not a or not b or f" {a} " in f" {b} " or f" {b} " in f" {a} "
            or SequenceMatcher(None, a, b, autojunk=False).ratio() >= LIMITE_DE_SEMELHANCA)

def conferir_contato(vaga, destino, momento=None):
    """O contato já recebeu o seu currículo? Retorna (descrição do envio anterior, espera). A mesma vaga vira 'Já enviada'. Outra
    vaga do mesmo contato não é repetição: sai um dia depois do último envio, com espera = (motivo, quando)."""
    if not destino:
        return None, None
    if canal_da_vaga(vaga) not in ("email", "whatsapp"):
        return email_mgr.descrever_envio_anterior(destino), None
    momento = momento or datetime.now()
    anteriores = cand_db.candidaturas_do_destino(destino)
    so_no_log = None if anteriores else email_mgr.descrever_envio_anterior(destino)
    if so_no_log:  # Envio antigo, sem o cargo para comparar
        return so_no_log, None
    mesma = next((c for c in anteriores if _mesmo_cargo(vaga.get("cargo"), c["vaga"])), None)
    if mesma:
        return email_mgr.descrever_candidatura(mesma), None
    na_fila = [v for v in cand_db.vagas_com_decisao(ENVIANDO_WHATSAPP) if vaga.get("whatsapp") and v["whatsapp"] == vaga["whatsapp"] and v["id"] != vaga.get("id")]
    if any(_mesmo_cargo(vaga.get("cargo"), v["cargo"]) for v in na_fila):
        return "o envio pelo WhatsApp já está na fila", None
    ultimo = momento if na_fila else converter_data(anteriores[0]["criado_em"]) if anteriores else None
    quando = ultimo + timedelta(hours=HORAS_ENTRE_VAGAS_DO_CONTATO) if ultimo else None
    if quando and quando > momento:
        return None, ("outra vaga do mesmo contato, que sai um dia depois do último envio", quando)
    return None, None

def motivo_de_duvida(vaga, nota, minimo):
    """Por que a vaga merece uma conferida antes de sair sozinha, ou '' se ela está clara."""
    texto = vaga.get("texto") or ""
    ordem = camada_ia.ordens_para_a_ia(texto)
    if ordem:
        return f"o anúncio tem uma instrução para a IA (“{ordem}”): confira antes de enviar"
    if vaga.get("duvida_empresa"):
        return f"{vaga['duvida_empresa']}: confira a empresa antes de enviar"
    if vaga.get("contato_origem") == DE_OUTRA_VAGA:
        return "o texto desta vaga tem um contato próprio, mas a leitura escolheu o de outra vaga da mesma mensagem: confira qual é o certo"
    if vaga.get("confianca") == "baixa":
        return "a IA não teve certeza da leitura do anúncio"
    dias = prazos.dias_restantes(vaga.get("prazo"))
    if dias is not None and dias < 0:
        return f"o prazo do anúncio já passou ('{vaga['prazo_texto']}')"
    faltando = condicoes_vaga.conflitos(condicoes_vaga.de_json(vaga.get("condicoes")), config_mgr.get_config().get("nao_tenho"))
    if faltando:
        return f"o anúncio pede o que você marcou que não tem ({', '.join(faltando)})"
    if len(set(extrair_emails(texto))) > 1:
        return "o anúncio tem mais de um e-mail"
    if not vaga.get("email") and len(set(extrair_telefones(_LINK.sub(" ", texto)))) > 1:
        return "o anúncio tem mais de um telefone"
    contato = conferencia_contato.duvida_do_email(vaga["email"]) if vaga.get("email") else conferencia_contato.duvida_do_telefone(vaga.get("whatsapp"))
    if contato:
        return contato
    if nota is not None and minimo and minimo <= nota < minimo + FAIXA_DA_NOTA_DUVIDOSA:
        return f"a nota {nota} ficou perto do mínimo {minimo}"
    parecida = vaga_parecida(vaga)
    if parecida:
        return f"parece com a vaga '{parecida['cargo'] or 'sem título'}' recebida em {parecida['recebida_em'][:10]}"
    return ""


# --- Envio ---
def _perfil_envio():
    """Perfil usado nos envios automáticos (o configurado ou, se vazio, o perfil ativo)."""
    nome = (config_mgr.get_config().get("whatsapp_perfil") or "").strip()
    if nome not in profile_mgr.get_profiles_data():
        nome = profile_mgr.get_active_profile_name()
    return email_mgr._dados_perfil(nome)

def _perfil_da_vaga(dados_perfil, vaga):
    """O perfil com o currículo do tipo da vaga (se você configurou um currículo para esse tipo)."""
    curriculo = categorias.curriculo(vaga.get("categoria"), config_mgr.get_config(), dados_perfil.get("curriculo_path"), vaga.get("curriculo_escolhido") or "")
    return dados_perfil if curriculo == dados_perfil.get("curriculo_path") else {**dados_perfil, "curriculo_path": curriculo}

def _texto_curriculo(dados_perfil):
    try:
        return curriculo_ia.obter_texto_curriculo(dados_perfil.get("curriculo_path"))
    except Exception as e:
        print_log(f"Não foi possível ler o currículo para a compatibilidade: {e}")
        return ""

def _compatibilidade(texto_cv, vaga):
    if not (texto_cv and vaga.get("texto")) or not config_mgr.get_config().get("calcular_compatibilidade", True):
        return None
    try:
        return curriculo_ia.calcular_compatibilidade(texto_cv, vaga["texto"], termos_ignorados=[vaga.get("empresa", "")],
                                                     categoria=vaga.get("categoria", "")).get("nota")
    except Exception as e:
        print_log(f"Falha ao calcular a compatibilidade: {e}")
        return None

def montar_email(vaga, dados_perfil, texto_cv):
    """(assunto, corpo, modelo_log). Usa o assunto exigido pelo anúncio e, se possível, uma carta sob medida."""
    cfg = config_mgr.get_config()
    nome = dados_perfil.get("seu_nome_completo", "")
    pedido = preencher_assunto_pedido(vaga.get("assunto_pedido"), nome, vaga.get("cargo"))  # 'Vaga Recepção + seu nome' com o seu nome
    assunto = pedido or f"Candidatura – {vaga.get('cargo') or 'vaga divulgada'} – {nome}".strip(" –")
    if cfg.get("carta_sob_medida_automatica", True) and texto_cv and ia.ia_configurada():
        try:
            carta = curriculo_ia.gerar_carta_sob_medida(texto_cv, vaga.get("texto", ""),
                                                       {"nome_vaga": vaga.get("cargo"), "nome_empresa": vaga.get("empresa")}, nome,
                                                       categoria=vaga.get("categoria", ""))
            if carta.get("corpo"):
                if not vaga.get("assunto_pedido") and carta.get("assunto"):
                    assunto = carta["assunto"]
                return linha_unica(assunto), _com_assinatura(carta["corpo"]), "Carta sob medida (IA) - WhatsApp"
        except Exception as e:
            print_log(f"Carta sob medida indisponível ({e}). Usando o modelo de e-mail.")

    nome_modelo = cfg.get(f"modelo_email_{categorias.CHAVES.get(vaga.get('categoria'), '')}") or cfg.get("modelo_email_padrao") or "Modelo Padrão"
    valores = {"nome_vaga": vaga.get("cargo"), "nome_empresa": vaga.get("empresa")}
    corpo = email_mgr.formatar_corpo_email_com_placeholders(email_mgr.get_email_models().get(nome_modelo, ""), valores, dados_perfil)
    if (not corpo.strip() or email_mgr.placeholders_restantes(corpo) or email_mgr.modelo_incompleto(corpo)
            or (vaga.get("cargo") and not checklist._cita_o_cargo(vaga["cargo"], corpo))):  # O modelo não serve: a carta de reserva cita a vaga
        nome_modelo = "Carta de reserva"
        corpo = email_mgr.carta_de_reserva(vaga.get("cargo"), nome)
    return linha_unica(assunto), _com_assinatura(corpo), f"{nome_modelo} - WhatsApp"

def _com_assinatura(corpo):
    assinatura = (config_mgr.get_config().get("assinatura_email") or "").strip()
    return f"{corpo.rstrip()}\n\n{assinatura}" if assinatura and assinatura not in corpo else corpo

def _conferir_envio(canal, vaga, dados_perfil, assunto="", corpo=""):
    """Conferência antes do envio. Os alertas ficam no log. Retorna o motivo para não enviar, ou '' se pode ir."""
    achados = checklist.conferir(canal, vaga, dados_perfil, assunto, corpo)
    for nivel, texto in achados:
        print_log(f"Conferência antes do envio de '{vaga.get('cargo') or 'sem título'}' ({nivel}): {texto}.")
    problemas = checklist.criticos(achados)
    return f"Conferência antes do envio: {'; '.join(problemas)}. Corrija e clique em 'Enviar agora'." if problemas else ""

def _enviar(vaga, nota, dados_perfil, texto_cv, origem):
    assunto, corpo, modelo_log = montar_email(vaga, dados_perfil, texto_cv)
    dados_perfil = curriculo_por_vaga.aplicar(dados_perfil, vaga, texto_cv)
    problema = _conferir_envio("email", vaga, dados_perfil, assunto, corpo)
    if problema:
        return AGUARDANDO, problema, None
    return _enviar_email_pronto(vaga, nota, dados_perfil, origem, assunto, corpo, modelo_log)

def _enviar_email_pronto(vaga, nota, dados_perfil, origem, assunto, corpo, modelo_log):
    info = {"empresa": vaga.get("empresa", ""), "vaga": vaga.get("cargo", ""), "origem": f"WhatsApp ({origem})", "link": vaga.get("link", ""),
            "texto_vaga": vaga.get("texto", ""), "compatibilidade": nota, "categoria": vaga.get("categoria", ""), "anuncio_imagem": vaga.get("anuncio_imagem", "")}
    ok, detalhe = email_mgr.enviar_email_core(vaga["email"], assunto, corpo, modelo_log, dados_perfil, info_vaga=info)
    if not ok:
        return ERRO, detalhe, None
    candidatura = cand_db.ultima_para_destinatario(vaga["email"])
    return ENVIADA, f"Currículo enviado para {vaga['email']} com o assunto '{assunto}'.", candidatura["id"] if candidatura else None

MENSAGEM_SO_PDF = wpp.MENSAGEM_SO_PDF
# Falha da versão 2.4.0 (30/10/2026): a mensagem saía, mas o PDF não ia (o app não reconhecia o tique de enviada)
_FALHA_SEM_PDF = re.compile(r"mensagem para .{0,40} não foi confirmada pelo WhatsApp|apresentação não")

def mensagem_ja_saiu(vaga):
    """Numa tentativa anterior a mensagem pode ter chegado ao recrutador sem o currículo (só falta mandar o PDF)."""
    return vaga.get("decisao") == ERRO and bool(_FALHA_SEM_PDF.search(vaga.get("motivo") or ""))

def enviar_pelo_whatsapp(vaga, vaga_id=None, nota=None, origem="WhatsApp", dados_perfil=None, manual=False, texto=None):
    """Põe na fila do WhatsApp Web a mensagem + o currículo (PDF) para o número do anúncio. Quando o envio termina,
    a vaga passa a 'Enviada' (ou 'Erro') e o envio entra no funil de candidaturas, sem follow-up por e-mail.
    Retorna o motivo, se a conferência antes do envio segurou a vaga, ou '' se ela foi para a fila."""
    dados_perfil = _perfil_da_vaga(dados_perfil or _perfil_envio(), vaga)
    dados_perfil = curriculo_por_vaga.aplicar(dados_perfil, vaga, _texto_curriculo(dados_perfil))
    numero = vaga["whatsapp"]

    def adiar(motivo, quando):
        if not vaga_id:
            registrar(False, f"envio adiado ({motivo}). Use 'Enviar agora' de novo depois.")
            return
        cand_db.atualizar_vaga_recebida(vaga_id, decisao=AGENDADA, motivo=f"Agendada para {quando:%d/%m às %H:%M}: {motivo}.",
                                        enviar_depois_de=quando)
        print_log(f"Vaga '{vaga.get('cargo') or 'sem título'}': agendada para {quando:%d/%m %H:%M} ({motivo}).")

    def registrar(ok, detalhe):
        candidatura_id = None
        envio_seguro.concluir_whatsapp(vaga_id)  # Terminou (bem ou mal): não é mais um envio interrompido
        if ok:
            candidatura_id = cand_db.registrar_candidatura(
                cand_db.PREFIXO_WHATSAPP + numero, assunto="(enviado pelo WhatsApp)", modelo="WhatsApp",
                perfil=dados_perfil.get("_nome_perfil", ""), remetente=dados_perfil.get("email_usuario", ""),
                empresa=vaga.get("empresa") or "", vaga=vaga.get("cargo") or "", origem=f"WhatsApp ({origem})",
                compatibilidade=nota, texto_vaga=vaga.get("texto") or "", categoria=vaga.get("categoria") or "")
            if envio.titulo_conversa and not normalizar_telefone(envio.titulo_conversa):  # Salvo nos contatos: a resposta vem com este nome
                cand_db.atualizar(candidatura_id, contato_whatsapp=envio.titulo_conversa)
            registro.guardar_envio(candidatura_id, "WhatsApp", formatar_telefone(numero), mensagem=texto, curriculo=dados_perfil.get("curriculo_path"),
                                   anuncio=vaga.get("texto"), imagem=vaga.get("anuncio_imagem"), link=vaga.get("link"))
            if sorteio:
                experimentos.registrar_envio(sorteio[0]["id"], candidatura_id, sorteio[1])
            decisao, motivo = ENVIADA, f"Currículo enviado pelo WhatsApp para {formatar_telefone(numero)}." + (" (envio manual)" if manual else "")
        else:
            decisao, motivo = ERRO, f"WhatsApp: {detalhe}"
        if vaga_id:
            cand_db.atualizar_vaga_recebida(vaga_id, decisao=decisao, motivo=motivo, candidatura_id=candidatura_id, enviar_depois_de="")
            if not ok:
                cand_db.somar_tentativa_de_envio(vaga_id)
                _avisar_se_desistiu(vaga_id)
        print_log(f"Vaga '{vaga.get('cargo') or 'sem título'}': {decisao}. {motivo}")

    sorteio = None if texto else experimentos.escolher(vaga.get("categoria") or "")  # Experimento A/B ativo para esse tipo de vaga
    if sorteio:
        texto = wpp.preencher_modelo(sorteio[2], {"nome_vaga": vaga.get("cargo"), "nome_empresa": vaga.get("empresa")}, dados_perfil)
    texto = texto or wpp.mensagem_com_curriculo({"nome_vaga": vaga.get("cargo"), "nome_empresa": vaga.get("empresa"),
                                                 "categoria": vaga.get("categoria")}, dados_perfil)
    problema = _conferir_envio("whatsapp", vaga, dados_perfil, corpo=texto)
    if problema:
        if vaga_id:
            cand_db.atualizar_vaga_recebida(vaga_id, decisao=AGUARDANDO, motivo=problema, enviar_depois_de="")
        print_log(f"Vaga '{vaga.get('cargo') or 'sem título'}': {problema}")
        return problema
    envio = wpp.EnvioWhatsApp(numero, texto, dados_perfil.get("curriculo_path"), vaga.get("cargo") or "", registrar, ao_adiar=adiar, manual=manual,
                              ao_iniciar=lambda: envio_seguro.marcar_whatsapp(vaga_id))
    wpp.enfileirar_envio(envio)
    return ""

def dados_do_anuncio(vaga, hoje=None):
    """Prazo, urgência e condições que estão escritos no anúncio, como ficam no banco."""
    texto = vaga.get("texto") or ""
    prazo, trecho = prazos.extrair_prazo(texto, hoje, presencial=canal_da_vaga(vaga) == "presencial")
    fim = prazo.isoformat() if prazo else vaga.get("prazo_site") or ""
    return {"prazo": fim, "prazo_texto": trecho or ("prazo informado pelo site" if fim else ""), "urgente": int(bool(prazos.urgencia(texto))),
            "condicoes": condicoes_vaga.em_json(condicoes_vaga.extrair(texto))}

def completar_vagas_antigas():
    """Uma vez só: as vagas gravadas antes da versão 3.1 ganham prazo, urgência e condições, lidos do próprio texto (sem IA)."""
    if cand_db.meta_obter("vagas_com_condicoes"):
        return 0
    antigas = [v for v in cand_db.listar_vagas_recebidas(limite=1000) if v["texto"]]
    for vaga in antigas:
        recebida = converter_data(vaga["recebida_em"])
        cand_db.atualizar_vaga_recebida(vaga["id"], **dados_do_anuncio({**vaga, "presencial": vaga["decisao"] == PRESENCIAL}, recebida.date() if recebida else None))
    cand_db.meta_salvar("vagas_com_condicoes", "1")
    return len(antigas)

def processar_mensagem(texto, origem="WhatsApp", message_id="", data_mensagem=None, imagem_b64=None,
                       mime_type="image/jpeg", simular=False, de_outra_conversa=False, manual=False, vagas_lidas=None):
    """Analisa uma mensagem recebida e, no modo automático, envia o currículo para cada vaga aprovada.
    A vaga de outra conversa espera o seu clique, a não ser que você tenha ligado o envio sozinho para elas.
    Com manual=True (as vagas coladas de uma vez), quem escolhe é você: sem modo de confirmação, nota mínima, limite do dia nem trava
    das duvidosas. vagas_lidas reaproveita a leitura e a nota feitas na lista, sem chamar a IA de novo.
    Roda fora da thread da GUI. Retorna um resultado por vaga (com 'decisao' e 'motivo')."""
    vagas, fonte = (vagas_lidas, vagas_lidas[0].get("leitura_fonte") or "ia") if vagas_lidas else analisar_mensagem(texto, imagem_b64, mime_type)
    if fonte == ADIADA:
        _adiar_a_leitura(texto, origem, message_id, data_mensagem, imagem_b64, mime_type, de_outra_conversa, simular)
        return []
    if not vagas:
        print_log(f"Mensagem de {origem} sem vaga de emprego.")
        return []
    import modules.audio_vaga as audio_vaga  # Import local: só para saber se o texto veio de um áudio
    de_audio = audio_vaga.veio_de_audio(texto)
    print_log(f"{len(vagas)} vaga(s) encontrada(s) na mensagem de {origem} (leitura {'por IA' if fonte == 'ia' else 'local'}).")
    imagem_guardada = registro.guardar_imagem(imagem_b64, mime_type) if imagem_b64 and not simular else ""

    cfg = config_mgr.get_config()
    perfil_base = _perfil_envio()
    intervalo = cfg.get("intervalo_entre_envios_seg", 5)
    modo = cfg.get("whatsapp_modo", MODO_CONFIRMAR)
    if de_outra_conversa and not cfg.get("whatsapp_automatico_outras_conversas", False):
        modo = MODO_CONFIRMAR
    if manual:
        modo = MODO_AUTOMATICO
    resultados, enviou = [], False
    for vaga in vagas:
        if canal_da_vaga(vaga) == "link" and cand_db.vaga_recebida_com_link(vaga["link"]) and not email_mgr.descrever_envio_anterior(destino_da_vaga(vaga)):
            print_log(f"Vaga do link {vaga['link']} já está na tabela.")
            continue
        vaga = completar_pelo_link(vaga)
        vaga = {**vaga, **dados_do_anuncio(vaga), "anuncio_imagem": imagem_guardada}
        vaga = preferir_o_whatsapp(respeitar_o_canal_do_anuncio(vaga))
        if verificacao_empresa.cnpjs(vaga.get("texto")):  # CNPJ no anúncio: confere os dígitos e o cadastro público
            vaga["duvida_empresa"] = verificacao_empresa.verificar(vaga, cfg.get("conferir_cnpj_online", True))["duvida"]
        dados_perfil = _perfil_da_vaga(perfil_base, vaga)  # Cada tipo de vaga pode ter o seu currículo
        texto_cv = _texto_curriculo(dados_perfil)
        canal = canal_da_vaga(vaga)
        pelo_whatsapp = canal == "whatsapp"
        destino = destino_da_vaga(vaga) if canal in ("email", "whatsapp", "link") else ""
        ja_enviado, espera_contato = conferir_contato(vaga, destino)
        parecida = None if ja_enviado or canal not in ("email", "whatsapp") else cand_db.candidatura_parecida(vaga.get("empresa"), vaga.get("cargo"))
        if parecida:  # O mesmo anúncio voltou com outro contato
            ja_enviado = (f"a mesma vaga ({parecida['vaga']} – {parecida['empresa']}) em {parecida['criado_em'][:10]}, "
                          f"por {cand_db.descrever_destinatario(parecida['destinatario'])}")
        contexto = {"modo": modo, "nota_minima": 0 if manual else categorias.nota_minima(vaga.get("categoria"), cfg),
                    "motivo_espera": f"Veio de '{origem}': revise e clique em 'Enviar agora'." if de_outra_conversa else "",
                    "limite_dia": 0 if manual else cfg.get("limite_envios_automaticos_dia", 20), "enviadas_hoje": cand_db.envios_automaticos_hoje(),
                    "enviar_pelo_whatsapp": cfg.get("whatsapp_enviar_pelo_whatsapp", False) and not cfg.get("whatsapp_modo_assistido", False),
                    "espera_whatsapp": seguranca.quando_pode_enviar() if pelo_whatsapp else None, "espera_contato": espera_contato,
                    "bloqueado": email_mgr.esta_bloqueado(vaga.get("email")), "ja_enviado": ja_enviado,
                    "filtro": filtro_palavras(vaga.get("texto", "")),
                    "golpe": filtro_golpe.sinais_de_golpe(vaga.get("texto")) if cfg.get("filtro_golpe_ativo", True) else []}
        nota = vaga.get("compatibilidade") if vagas_lidas else None
        decisao, motivo = decidir(vaga, nota, contexto)
        # A compatibilidade custa uma chamada de IA: só é calculada se ainda puder enviar e se a nota fizer diferença
        # (no modo automático com nota mínima 0, todas as vagas com e-mail são enviadas; pelo WhatsApp, ela decide a ordem da fila).
        # Na lista das vagas coladas, a nota ajuda você a escolher.
        precisa_da_nota = manual or contexto["nota_minima"] > 0 or modo != MODO_AUTOMATICO or (pelo_whatsapp and cfg.get("fila_janela_min", 0))
        if nota is None and decisao in (_ENVIAR, AGUARDANDO, LIMITE, AGENDADA) and precisa_da_nota:
            nota = _compatibilidade(texto_cv, vaga)
            decisao, motivo = decidir(vaga, nota, contexto)
        elif nota is None and decisao == INSCRICAO_LINK and vaga.get("pagina_lida"):  # Com a descrição da página, a nota já vale alguma coisa
            nota = _compatibilidade(texto_cv, vaga)
        prioridade, fatores = prioridade_vagas.calcular(vaga, nota, cfg)
        duvida = motivo_de_duvida(vaga, nota, contexto["nota_minima"]) if decisao in (_ENVIAR, AGENDADA) and (manual or not simular) else ""
        segurar = (cfg.get("segurar_duvidosas", True) or camada_ia.ordens_para_a_ia(vaga.get("texto"))  # Instrução para a IA sempre espera você
                   or vaga.get("contato_origem") == DE_OUTRA_VAGA)  # E o currículo nunca vai sozinho para o contato de outra vaga
        if duvida and segurar and not manual:  # Na lista das coladas, a dúvida aparece e quem decide é você
            decisao, motivo = AGUARDANDO, f"Duvidosa: {duvida}. Confira e clique em 'Enviar agora'."
        if de_audio and decisao in (_ENVIAR, AGENDADA) and not manual and not simular:  # E-mail e telefone falados podem ter saído errados
            duvida = duvida or audio_vaga.DUVIDA
            decisao, motivo = AGUARDANDO, f"Duvidosa: {duvida}. Confira e clique em 'Enviar agora'."
        espera = _maior_espera(contexto["espera_contato"], contexto["espera_whatsapp"])
        candidatura_id, enviar_depois_de = None, espera[1] if decisao == AGENDADA else ""
        if decisao == _ENVIAR:
            if simular:
                tipo = f" (vaga de {vaga['categoria']})" if vaga.get("categoria") else ""
                decisao, motivo = SIMULACAO, f"Seria enviada para {cand_db.descrever_destinatario(destino)}{tipo}."
            elif pelo_whatsapp and cfg.get("fila_janela_min", 0) and not prazos.tem_pressa(vaga):  # As que chegam juntas saem pela prioridade
                enviar_depois_de = datetime.now() + timedelta(minutes=cfg["fila_janela_min"])
                decisao, motivo = AGENDADA, f"Na fila do dia: sai em cerca de {cfg['fila_janela_min']} min, pela prioridade {prioridade}."
            elif pelo_whatsapp:
                decisao, motivo = ENVIANDO_WHATSAPP, "Na fila: a mensagem e o currículo vão pelo WhatsApp em instantes."
            else:
                if enviou:
                    time.sleep(intervalo)  # Intervalo entre envios, como no envio em lote
                decisao, motivo, candidatura_id = _enviar(vaga, nota, dados_perfil, texto_cv, origem)
                enviou = enviou or decisao == ENVIADA
        resultado = {**vaga, "compatibilidade": nota, "decisao": decisao, "motivo": motivo, "origem": origem,
                     "candidatura_id": candidatura_id, "id": None, "prioridade": prioridade, "duvida": duvida, "leitura_fonte": fonte}
        if not simular:
            resultado["id"] = cand_db.registrar_vaga_recebida(data_mensagem=data_mensagem, origem=origem, message_id=message_id,
                                                              cargo=vaga.get("cargo"), empresa=vaga.get("empresa"), local=vaga.get("local"),
                                                              email=vaga.get("email"), whatsapp=vaga.get("whatsapp"),
                                                              assunto_pedido=vaga.get("assunto_pedido"), texto=vaga.get("texto"),
                                                              compatibilidade=nota, decisao=decisao, motivo=motivo,
                                                              candidatura_id=candidatura_id, categoria=vaga.get("categoria"),
                                                              link=vaga.get("link"), endereco=vaga.get("endereco"),
                                                              horario=vaga.get("horario"), enviar_depois_de=enviar_depois_de,
                                                              prioridade=prioridade, fatores_prioridade=fatores, duvida=duvida,
                                                              confianca=vaga.get("confianca", ""), prazo=vaga["prazo"],
                                                              prazo_texto=vaga["prazo_texto"], urgente=vaga["urgente"], condicoes=vaga["condicoes"],
                                                              anuncio_imagem=imagem_guardada, leitura="IA" if fonte == "ia" else "Sem IA",
                                                              contato_origem=vaga.get("contato_origem"))
        print_log(f"Vaga '{vaga.get('cargo') or 'sem título'}': {decisao}. {motivo}")
        if duvida and decisao == AGUARDANDO and resultado["id"] and not manual:
            _oferecer_no_celular(resultado["id"])
        if decisao == SEM_CONTATO and resultado["id"] and not manual:
            conversa_de_volta.faltou_contato(resultado["id"])  # Vaga da Rainha sem contato: o rascunho pede o print inteiro
        if decisao == ENVIANDO_WHATSAPP:
            problema = enviar_pelo_whatsapp(vaga, resultado["id"], nota, origem, dados_perfil)
            if problema:
                resultado.update(decisao=AGUARDANDO, motivo=problema)
        elif decisao in (PRESENCIAL, INSCRICAO_LINK) and not simular and not manual:  # Só você pode fazer: avisa no celular
            notificacoes.notificar(("📅 Vaga com entrevista marcada" if motivo.startswith("Ir à entrevista") else "📍 Vaga para entregar o currículo")
                                   if decisao == PRESENCIAL else "🔗 Vaga com inscrição pelo link",
                                   f"{vaga.get('cargo') or 'Vaga'}" + (f" — {vaga['empresa']}" if vaga.get("empresa") else "") +
                                   f"\n{motivo}" + (f"\n{vaga['link']}" if vaga.get("link") else ""))
        resultados.append(resultado)
    return resultados

def _oferecer_no_celular(vaga_id):
    """Vaga duvidosa: com o bot do Telegram configurado, ela chega no celular com os botões Enviar e Recusar."""
    try:
        import modules.telegram_bot as telegram  # Import local: o Telegram também usa as vagas
        telegram.avisar_vaga(vaga_id)
    except Exception as e:  # O celular é um extra: a vaga continua esperando você no app
        print_log(f"Telegram: não deu para mandar a vaga duvidosa ({e.__class__.__name__}).")

def suspender_se_pedirem(candidatura, texto):
    """O recrutador pediu para não mandar mais mensagens: sem follow-up e sem o robô nessa candidatura (você ainda pode responder à mão)."""
    trecho = condicoes_vaga.pede_para_parar(texto)
    if trecho and not candidatura.get("contato_suspenso"):
        cand_db.atualizar(candidatura["id"], contato_suspenso=f"{cand_db.agora()} — “{trecho}”")
        cand_db.registrar_evento_unico(candidatura["id"], "nota", f"⛔ Pediram para não mandar mais mensagens (“{trecho}”): sem follow-up e sem robô.",
                                       f"parar:{candidatura['id']}")
        print_log(f"{candidatura.get('empresa') or 'Recrutador'} pediu para não mandar mais mensagens: follow-ups e robô parados nessa candidatura.")
    return trecho

# --- Várias vagas coladas de uma vez ---
ORIGEM_COLADAS = "Texto colado"
DECISOES_DA_LISTA = (SIMULACAO, AGENDADA, INSCRICAO_LINK, PRESENCIAL, VIA_WHATSAPP)  # O que dá para enviar ou guardar como tarefa
_SO_DA_LISTA = ("decisao", "motivo", "origem", "candidatura_id", "id", "prioridade", "duvida", "repetida")

def trechos_colados(texto):
    """Cada mensagem do texto colado ('[13:09, 03/11/2026] Rainha: ...') e, dentro dela, cada anúncio que começa com uma linha de data
    ('HE 03.11.26'). Conversa sem cara de vaga ('Olha aí') e trecho repetido ficam de fora."""
    vistos, trechos = set(), []
    for mensagem in separar_mensagens_coladas(texto):
        for trecho in separar_vagas(mensagem):
            chave = re.sub(r"\s+", " ", remover_acentos(trecho).lower()).strip()
            if pode_ser_vaga(trecho) and chave not in vistos:
                vistos.add(chave)
                trechos.append(trecho)
    return trechos

def analisar_coladas(texto, ao_avancar=None):
    """Lê todas as vagas do texto colado sem enviar nada e diz o que aconteceria com cada uma (vai para tal e-mail, já enviada, sem
    contato...). ao_avancar(feitos, total) mostra o andamento. A mesma vaga duas vezes no texto conta uma vez só."""
    trechos, resultados, destinos = trechos_colados(texto), [], set()
    for indice, trecho in enumerate(trechos, start=1):
        if ao_avancar:
            ao_avancar(indice, len(trechos))
        for resultado in processar_mensagem(trecho, origem=ORIGEM_COLADAS, simular=True, manual=True):
            chave = (destino_da_vaga(resultado), _normalizar_cargo(resultado.get("cargo")))
            if chave[0] and chave in destinos:
                resultado.update(decisao=DUPLICADA, motivo="A mesma vaga aparece mais de uma vez no texto.", repetida=True)
            destinos.add(chave)
            resultados.append(resultado)
    return resultados

def _normalizar_cargo(cargo):
    return re.sub(r"\s+", " ", remover_acentos(cargo or "").lower()).strip()

def enviar_coladas(escolhidas, ao_avancar=None):
    """Manda o currículo para as vagas marcadas na lista e guarda as tarefas (link ou entrega) na tabela, com a leitura e a nota da lista.
    Retorna o resultado de cada uma, na mesma ordem."""
    intervalo = config_mgr.get_config().get("intervalo_entre_envios_seg", 5)
    feitos, mandou = [], False
    for indice, escolhida in enumerate(escolhidas, start=1):
        if ao_avancar:
            ao_avancar(indice, len(escolhidas))
        if mandou and escolhida["decisao"] == SIMULACAO:
            time.sleep(intervalo)  # Intervalo entre um e-mail e outro, como no envio em lote
        vaga = {k: v for k, v in escolhida.items() if k not in _SO_DA_LISTA}
        resultado = processar_mensagem(vaga.get("texto") or "", origem=ORIGEM_COLADAS, manual=True, vagas_lidas=[vaga])
        feito = resultado[0] if resultado else {**escolhida, "decisao": ERRO, "motivo": "A vaga não pôde ser processada de novo."}
        mandou = mandou or feito["decisao"] == ENVIADA
        feitos.append(feito)
    return feitos

def registrar_vaga_do_linkedin(cargo, empresa, local, link):
    """Vaga de um alerta do LinkedIn. O e-mail só traz cargo, empresa e local: a nota sai disso, e quem se candidata no site
    é você. Retorna o resultado, ou None se a vaga já estava na tabela."""
    link = link_canonico(link)
    if cand_db.vaga_recebida_com_link(link):
        return None
    texto = "\n".join(p for p in (cargo, empresa, local, link) if p)
    vaga = completar_pelo_link(_completar({"cargo": cargo, "empresa": empresa, "local": local, "link": link, "texto": texto}, texto))
    texto = vaga["texto"]
    passou, motivo = filtro_palavras(texto)
    nota = _compatibilidade(_texto_curriculo(_perfil_da_vaga(_perfil_envio(), vaga)), vaga) if passou else None
    minimo = categorias.nota_minima(vaga.get("categoria"), config_mgr.get_config())
    if not passou:
        decisao = IGNORADA
    elif nota is not None and nota < minimo:
        decisao, motivo = IGNORADA, f"Compatibilidade {nota}/100, abaixo do mínimo de {minimo}."
    else:
        decisao, motivo = INSCRICAO_LINK, "Inscrição pelo LinkedIn: abra, inscreva-se e marque como feita."
    vaga_id = cand_db.registrar_vaga_recebida(origem="LinkedIn", cargo=cargo, empresa=empresa, local=local, link=link, texto=texto,
                                              compatibilidade=nota, decisao=decisao, motivo=motivo, categoria=vaga.get("categoria"),
                                              **dados_do_anuncio(vaga))
    print_log(f"Vaga '{cargo or 'sem título'}': {decisao}. {motivo}")
    return {**vaga, "id": vaga_id, "compatibilidade": nota, "decisao": decisao, "motivo": motivo, "origem": "LinkedIn"}

def registrar_vaga_de_site(vaga, nota):
    """Vaga lida num site de vagas ou num alerta: quem se inscreve por lá é você. Com um e-mail ou um WhatsApp para o currículo no anúncio,
    ela espera o seu 'Enviar agora'."""
    dados = dados_do_anuncio(vaga)
    prioridade, fatores = prioridade_vagas.calcular({**vaga, **dados}, nota)
    if vaga.get("email"):
        decisao, motivo = AGUARDANDO, f"Veio de {vaga['origem']}, com e-mail no anúncio: revise e clique em 'Enviar agora'."
    elif vaga.get("whatsapp"):  # Como a vaga do grupo que pede o currículo pelo WhatsApp: entra na fila de revisão
        decisao, motivo = VIA_WHATSAPP, (f"Veio de {vaga['origem']}: o anúncio pede o currículo pelo WhatsApp {formatar_telefone(vaga['whatsapp'])}. "
                                         "Revise e clique em 'Enviar agora'.")
    else:
        decisao, motivo = INSCRICAO_LINK, f"Inscrição em {cand_db.dominio_do_link(vaga['link'])}: abra, inscreva-se e marque como feita."
    vaga_id = cand_db.registrar_vaga_recebida(origem=vaga["origem"], cargo=vaga.get("cargo"), empresa=vaga.get("empresa"), local=vaga.get("local"), email=vaga.get("email"),
                                              whatsapp=vaga.get("whatsapp") or "", contato_origem=vaga.get("contato_origem") or "",
                                              link=vaga["link"], texto=vaga["texto"], compatibilidade=nota, decisao=decisao, motivo=motivo, categoria=vaga.get("categoria"),
                                              prioridade=prioridade, fatores_prioridade=fatores, **dados)
    print_log(f"Vaga '{vaga.get('cargo') or 'sem título'}' ({vaga['origem']}): {decisao}. Prioridade {prioridade}.")
    return {**vaga, **dados, "id": vaga_id, "compatibilidade": nota, "decisao": decisao, "motivo": motivo, "prioridade": prioridade}

def _adiar_a_leitura(texto, origem, message_id, data_mensagem, imagem_b64, mime_type, de_outra_conversa, simular=False):
    """A IA não leu a foto: ela fica guardada (no registro dos envios) e a leitura é tentada de novo nas próximas verificações. Depois de
    TENTATIVAS_PARA_RELER tentativas, sai da fila com um aviso para você olhar a foto no celular."""
    if simular or not message_id:  # Colada ou analisada por você: o resultado aparece na hora, e você tenta de novo
        print_log(f"A IA não respondeu agora e a foto da mensagem de {origem} não foi lida: tente de novo em alguns minutos.")
        return
    chave = PREFIXO_RELER + message_id
    try:
        item = json.loads(cand_db.meta_obter(chave) or "{}")
    except ValueError:
        item = {}
    if not item:
        nome = registro.guardar_imagem(imagem_b64, mime_type)
        if not nome:
            return
        item = {"texto": texto or "", "origem": origem, "data_mensagem": data_mensagem or "", "imagem": nome, "mime_type": mime_type,
                "de_outra_conversa": bool(de_outra_conversa), "tentativas": 0}
    item["tentativas"] += 1
    if item["tentativas"] > TENTATIVAS_PARA_RELER:
        cand_db.meta_salvar(chave, "")
        quando = (converter_data(item["data_mensagem"]) or datetime.now()).strftime("%d/%m às %H:%M")
        print_log(f"A IA não leu a foto da mensagem de {origem} ({quando}) depois de {TENTATIVAS_PARA_RELER} tentativas: olhe no celular.")
        notificacoes.notificar("🖼 Foto de vaga sem leitura", f"A IA ficou sobrecarregada e não leu a foto que {origem} mandou em {quando}. Olhe no "
                               "celular e, se for vaga, use Analisar vaga no app.", chave=f"reler:{message_id}")
        return
    cand_db.meta_salvar(chave, json.dumps(item, ensure_ascii=False))
    print_log(f"A IA não respondeu agora: a foto da mensagem de {origem} ficou guardada, e o app tenta ler de novo na próxima verificação "
              f"(tentativa {item['tentativas']} de {TENTATIVAS_PARA_RELER}).")

def reler_fotos_guardadas():
    """Mais uma tentativa de ler as fotos de anúncio que a IA não leu (chamada pelas verificações periódicas). Retorna quantas vagas saíram."""
    pendentes = cand_db.meta_com_prefixo(PREFIXO_RELER)
    if not pendentes or not ia.ia_configurada():
        return 0
    achadas = 0
    for chave, valor in pendentes:
        try:
            item = json.loads(valor)
            with open(registro.caminho(item["imagem"]), "rb") as arquivo:
                imagem_b64 = base64.b64encode(arquivo.read()).decode("ascii")
        except (ValueError, KeyError, TypeError, OSError):
            cand_db.meta_salvar(chave, "")  # Anotação estragada ou foto apagada: não há o que reler
            continue
        resultados = processar_mensagem(item["texto"], origem=item["origem"], message_id=chave[len(PREFIXO_RELER):],
                                        data_mensagem=item["data_mensagem"] or None, imagem_b64=imagem_b64, mime_type=item["mime_type"],
                                        de_outra_conversa=item["de_outra_conversa"])
        if cand_db.meta_obter(chave) == valor:  # Não ficou para depois de novo: a foto foi lida (com ou sem vaga)
            cand_db.meta_salvar(chave, "")
        achadas += len(resultados)
    return achadas

def marcar_enviada_por_voce(vaga_id):
    """Modo assistido: você mandou pelo seu WhatsApp e confirmou. A vaga entra no funil como as outras."""
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    dados_perfil = _perfil_da_vaga(_perfil_envio(), vaga)
    candidatura_id = cand_db.registrar_candidatura(
        cand_db.PREFIXO_WHATSAPP + vaga["whatsapp"], assunto="(enviado por você pelo WhatsApp)", modelo="WhatsApp",
        perfil=dados_perfil.get("_nome_perfil", ""), remetente=dados_perfil.get("email_usuario", ""), empresa=vaga["empresa"],
        vaga=vaga["cargo"], origem=f"WhatsApp ({vaga['origem'] or 'WhatsApp'})", compatibilidade=vaga["compatibilidade"],
        texto_vaga=vaga["texto"], categoria=vaga["categoria"])
    registro.guardar_envio(candidatura_id, "WhatsApp (enviado por você)", formatar_telefone(vaga["whatsapp"]), curriculo=dados_perfil.get("curriculo_path"),
                           anuncio=vaga["texto"], imagem=vaga["anuncio_imagem"], link=vaga["link"])
    cand_db.atualizar_vaga_recebida(vaga_id, decisao=ENVIADA, motivo="Você enviou o currículo pelo WhatsApp.", candidatura_id=candidatura_id,
                                    enviar_depois_de="")
    return candidatura_id

JA_SAINDO = "Esta vaga já foi enviada (ou está saindo agora): não mandei de novo."
_trava_envio = threading.Lock()
_enviando = set()  # Vagas saindo agora. Em 23/11/2026 dois envios da mesma vaga correram juntos e o recrutador recebeu dois e-mails em 70 s

def _uma_vez(vaga_id, vista, enviar):
    """Chama enviar(vaga) se nenhum outro envio desta vaga está saindo agora nem saiu depois que você a viu (`vista`: a vaga como estava
    na sua tela; sem ela, vale a que já foi enviada). Retorna (sucesso, detalhe)."""
    with _trava_envio:
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        if not vaga:
            return False, "Vaga não encontrada."
        saiu = vaga["candidatura_id"] != vista.get("candidatura_id") if vista else vaga["decisao"] == ENVIADA
        if saiu or vaga_id in _enviando or vaga["decisao"] == ENVIANDO_WHATSAPP:
            return False, JA_SAINDO
        _enviando.add(vaga_id)
    try:
        return enviar(vaga)
    finally:
        with _trava_envio:
            _enviando.discard(vaga_id)

def enviar_vaga_registrada(vaga_id):
    """Envia agora uma vaga que ficou de fora (ignorada, aguardando, limite ou erro). Retorna (sucesso, detalhe).
    Vagas sem e-mail e com WhatsApp entram na fila do WhatsApp como envio seu (sem esperar horário nem limite; o
    resultado aparece na tabela quando terminar)."""
    return _uma_vez(vaga_id, None, lambda vaga: _enviar_registrada(vaga_id, vaga))

def _enviar_registrada(vaga_id, vaga):
    if not vaga["email"]:
        if not vaga["whatsapp"]:
            return False, "Esta vaga não tem e-mail nem WhatsApp para envio."
        cand_db.atualizar_vaga_recebida(vaga_id, decisao=ENVIANDO_WHATSAPP, motivo="Na fila: enviando pelo WhatsApp...",
                                        enviar_depois_de="")
        problema = enviar_pelo_whatsapp(vaga, vaga_id, vaga["compatibilidade"], vaga["origem"] or "WhatsApp", manual=True)
        if problema:
            return False, problema
        return True, f"Enviando a mensagem e o currículo pelo WhatsApp para {formatar_telefone(vaga['whatsapp'])}..."
    if email_mgr.esta_bloqueado(vaga["email"]):
        return False, f"{vaga['email']} está na lista de bloqueio."
    dados_perfil = _perfil_da_vaga(_perfil_envio(), vaga)
    texto_cv = _texto_curriculo(dados_perfil)
    decisao, motivo, candidatura_id = _enviar(vaga, vaga["compatibilidade"], dados_perfil, texto_cv, vaga["origem"] or "WhatsApp")
    cand_db.atualizar_vaga_recebida(vaga_id, decisao=decisao, motivo=motivo + (" (envio manual)" if decisao == ENVIADA else ""),
                                    candidatura_id=candidatura_id)
    return decisao == ENVIADA, motivo

def termos_que_faltam(vaga):
    """Habilidades que o anúncio cita e o seu currículo não: é o que os filtros dos sites procuram. Sem IA."""
    texto_cv = _texto_curriculo(_perfil_da_vaga(_perfil_envio(), vaga))
    if not texto_cv:
        return []
    return [h for h in HABILIDADES if contem_palavra(vaga.get("texto") or "", h) and not contem_palavra(texto_cv, h)]

def preparar_email(vaga_id):
    """(assunto, corpo, modelo_log) do e-mail de uma vaga registrada, para você revisar antes de enviar (a carta sob
    medida é escrita pela IA, se estiver ligada)."""
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    dados_perfil = _perfil_da_vaga(_perfil_envio(), vaga)
    return montar_email(vaga, dados_perfil, _texto_curriculo(dados_perfil))

def conferir_email_revisado(vaga_id, assunto, corpo):
    """O que a conferência antes do envio acha do e-mail que você está revisando."""
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    dados_perfil = _perfil_da_vaga(_perfil_envio(), vaga)
    sugestoes = qualidade_mensagem.avaliar(corpo, "email", _texto_curriculo(dados_perfil), HABILIDADES)
    return checklist.conferir("email", vaga, dados_perfil, assunto, corpo) + [(checklist.ALERTA, s) for s in sugestoes]

def enviar_email_revisado(vaga_id, assunto, corpo, modelo_log, vista=None):
    """Envia o e-mail que você revisou (e talvez editou). Retorna (sucesso, detalhe). `vista` é a vaga como estava quando você abriu a
    revisão: se outro envio dela saiu enquanto você revisava, este não sai."""
    return _uma_vez(vaga_id, vista, lambda vaga: _enviar_revisado(vaga_id, vaga, assunto, corpo, modelo_log))

def _enviar_revisado(vaga_id, vaga, assunto, corpo, modelo_log):
    if not vaga["email"]:
        return False, "Esta vaga não tem e-mail."
    if email_mgr.esta_bloqueado(vaga["email"]):
        return False, f"{vaga['email']} está na lista de bloqueio."
    dados_perfil = _perfil_da_vaga(_perfil_envio(), vaga)
    decisao, motivo, candidatura_id = _enviar_email_pronto(vaga, vaga["compatibilidade"], dados_perfil, vaga["origem"] or "WhatsApp",
                                                           linha_unica(assunto), corpo, modelo_log)
    cand_db.atualizar_vaga_recebida(vaga_id, decisao=decisao, candidatura_id=candidatura_id,
                                    motivo=motivo + (" (revisado por você)" if decisao == ENVIADA else ""))
    return decisao == ENVIADA, motivo

def concluir_tarefa(vaga_id, comprovante="", motivo=None):
    """Você fez a inscrição pelo link ou entregou o currículo pessoalmente: a vaga entra no funil (sem follow-up por
    e-mail) e passa a 'Enviada'. O protocolo da inscrição, se você anotou, fica como comprovante. motivo: quando não foi você que
    marcou (o convite do recrutador mostrou que a inscrição foi feita). Retorna (sucesso, detalhe)."""
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    if not vaga:
        return False, "Vaga não encontrada."
    if vaga["candidatura_id"]:
        return False, "Esta vaga já está no funil de candidaturas."
    canal = "link" if vaga["link"] else "presencial"
    dados_perfil = _perfil_envio()
    candidatura_id = cand_db.registrar_candidatura(
        destino_da_vaga({**vaga, "presencial": True}, vaga_id), assunto="(inscrição pelo link)" if canal == "link" else "(entregue pessoalmente)",
        modelo="Inscrição pelo link" if canal == "link" else "Entrega pessoal", perfil=dados_perfil.get("_nome_perfil", ""),
        remetente=dados_perfil.get("email_usuario", ""), empresa=vaga["empresa"], vaga=vaga["cargo"],
        origem=f"WhatsApp ({vaga['origem'] or 'WhatsApp'})", compatibilidade=vaga["compatibilidade"], texto_vaga=vaga["texto"],
        followup_desativado=True, categoria=vaga["categoria"])
    registro.guardar_envio(candidatura_id, "Inscrição pelo link" if canal == "link" else "Entrega pessoal", cand_db.dominio_do_link(vaga["link"]) or vaga["endereco"],
                           anuncio=vaga["texto"], imagem=vaga["anuncio_imagem"], link=vaga["link"])
    motivo = motivo or ("Inscrição feita pelo link (marcada por você)." if canal == "link"
                        else "Currículo entregue pessoalmente (marcado por você).")
    cand_db.atualizar_vaga_recebida(vaga_id, decisao=ENVIADA, motivo=motivo, candidatura_id=candidatura_id)
    if linha_unica(comprovante):
        cand_db.atualizar(candidatura_id, comprovante=linha_unica(comprovante)[:300])
    print_log(f"Vaga '{vaga['cargo'] or 'sem título'}': {motivo}")
    return True, motivo

CHAVE_PRAZO_DAS_ENTREVISTAS = "prazo_das_entrevistas_4220"

def dar_prazo_as_entrevistas():
    """Uma vez: as tarefas de ir pessoalmente sem prazo, cuja data está no texto do jeito que só a 4.22.0 lê ('ENTREVISTA: 16/11'), ganham o
    prazo (a passada sai na próxima conferência dos prazos). Retorna quantas mudaram."""
    if cand_db.meta_obter(CHAVE_PRAZO_DAS_ENTREVISTAS):
        return 0
    mudaram = 0
    for vaga in cand_db.vagas_com_decisao(PRESENCIAL):
        if vaga.get("prazo") or vaga.get("candidatura_id"):
            continue
        recebida = converter_data(vaga.get("data_mensagem")) or converter_data(vaga.get("recebida_em"))
        prazo, trecho = prazos.extrair_prazo(vaga.get("texto") or "", recebida.date() if recebida else None, presencial=True)
        if prazo:
            cand_db.atualizar_vaga_recebida(vaga["id"], prazo=prazo.isoformat(), prazo_texto=trecho)
            mudaram += 1
    cand_db.meta_salvar(CHAVE_PRAZO_DAS_ENTREVISTAS, cand_db.agora())
    if mudaram:
        print_log(f"{mudaram} tarefa(s) de ir pessoalmente ganharam o prazo que estava no anúncio (a data da entrevista).")
    return mudaram

CHAVE_SO_PCD = "so_pcd_4244"

def rebaixar_as_so_pcd():
    """Uma vez: as tarefas de inscrição pelo link ainda abertas, de antes da 4.24.4, cujo título diz que a vaga é só para PcD, perdem os
    pontos de `penalidade_so_pcd` (como as novas). Retorna quantas mudaram."""
    if cand_db.meta_obter(CHAVE_SO_PCD):
        return 0
    cfg = config_mgr.get_config()
    mudaram = 0
    for vaga in cand_db.vagas_com_decisao(INSCRICAO_LINK):
        bonus = prioridade_vagas.ajuste_so_pcd(vaga, cfg)
        if not bonus or vaga.get("prioridade") is None or "só para PcD" in (vaga.get("fatores_prioridade") or ""):
            continue
        fatores = ", ".join(f for f in ((vaga.get("fatores_prioridade") or ""), f"só para PcD {bonus:+d} (se você for PcD, ligue 'sou_pcd' "
                                                                               "em Configurações)") if f)
        cand_db.atualizar_vaga_recebida(vaga["id"], prioridade=max(0, vaga["prioridade"] + bonus), fatores_prioridade=fatores)
        mudaram += 1
    cand_db.meta_salvar(CHAVE_SO_PCD, cand_db.agora())
    if mudaram:
        print_log(f"{mudaram} tarefa(s) de inscrição só para PcD desceram na fila ({int(cfg.get('penalidade_so_pcd', 0) or 0):+d} pontos). "
                  "Se você for PcD, ligue 'sou_pcd' em Configurações > Fila e prioridade.")
    return mudaram

def reavaliar_sem_contato():
    """Vagas antigas 'Sem contato' que, pelas regras novas, têm link de inscrição ou pedem para ir pessoalmente viram
    tarefas (roda ao abrir o app; só leitura local, sem IA). Retorna quantas mudaram."""
    mudaram = 0
    for vaga in cand_db.listar_vagas_recebidas(limite=1000):
        if vaga["decisao"] != SEM_CONTATO:
            continue
        completa = _completar({"cargo": vaga["cargo"], "categoria": vaga["categoria"], "texto": vaga["texto"]}, vaga["texto"])  # O texto: 'Ir à entrevista'
        decisao, motivo = decidir({**completa, "email": "", "whatsapp": ""}, None, {"filtro": (True, "")})
        if decisao in (INSCRICAO_LINK, PRESENCIAL):
            recebida = converter_data(vaga["data_mensagem"]) or converter_data(vaga["recebida_em"])
            anuncio = dados_do_anuncio({**completa, "texto": vaga["texto"], "email": "", "whatsapp": ""}, recebida.date() if recebida else None)
            cand_db.atualizar_vaga_recebida(vaga["id"], decisao=decisao, motivo=motivo, categoria=completa["categoria"],
                                            link=completa["link"], endereco=completa["endereco"], horario=completa["horario"],
                                            prazo=anuncio["prazo"], prazo_texto=anuncio["prazo_texto"])  # A data da entrevista vence a tarefa
            mudaram += 1
    if mudaram:
        print_log(f"{mudaram} vaga(s) antiga(s) sem contato agora têm link de inscrição ou local para entregar o currículo.")
    return mudaram

# --- Agenda do WhatsApp (horário, limites e pausas) ---
def agendar_vaga(vaga_id, quando=None, motivo="na fila do WhatsApp: sai no horário de envio, respeitando o limite por hora"):
    """Põe a vaga na agenda do WhatsApp (sai sozinha, pela ordem de chegada, quando o horário e os limites deixarem)."""
    quando = quando or datetime.now()
    cand_db.atualizar_vaga_recebida(vaga_id, decisao=AGENDADA, motivo=f"Agendada: {motivo}.", enviar_depois_de=quando)

def liberar_agendadas(momento=None):
    """Põe na fila do WhatsApp as vagas agendadas cuja hora chegou, sem passar dos limites por hora e por dia.
    Chamada a cada minuto pela página do WhatsApp. Retorna quantas foram para a fila."""
    momento = momento or datetime.now()
    prontas = cand_db.vagas_agendadas(momento)
    for vaga in [v for v in prontas if v["email"]]:  # E-mail que falhou ou que esperou o dia: não depende dos limites do WhatsApp
        if _contato_libera(vaga, vaga["email"], momento):
            _tentar_email_de_novo(vaga)
    prontas = [v for v in prontas if not v["email"]]
    if not prontas or seguranca.quando_pode_enviar(momento):
        return 0
    liberadas = 0
    for vaga in _sem_gastar_a_reserva(prontas, momento)[:seguranca.envios_que_cabem(momento)]:
        if not _contato_libera(vaga, cand_db.PREFIXO_WHATSAPP + vaga["whatsapp"], momento):
            continue
        cand_db.atualizar_vaga_recebida(vaga["id"], decisao=ENVIANDO_WHATSAPP, enviar_depois_de="",
                                        motivo="Na fila: a mensagem e o currículo vão pelo WhatsApp em instantes.")
        liberadas += not enviar_pelo_whatsapp(vaga, vaga["id"], vaga["compatibilidade"], vaga["origem"] or "WhatsApp")
    if liberadas:
        print_log(f"WhatsApp: {liberadas} vaga(s) agendada(s) foram para a fila de envio.")
    return liberadas

def _contato_libera(vaga, destino, momento):
    """Na hora de sair, confere o contato de novo: a mesma vaga pode ter chegado duas vezes, e outra vaga dele espera o dia passar."""
    anterior, espera = conferir_contato(vaga, destino, momento)
    if anterior:
        cand_db.atualizar_vaga_recebida(vaga["id"], decisao=DUPLICADA, enviar_depois_de="", motivo=f"Você já se candidatou ({anterior}).")
    elif espera:
        motivo, quando = espera
        cand_db.atualizar_vaga_recebida(vaga["id"], decisao=AGENDADA, enviar_depois_de=quando, motivo=f"Agendada para {quando:%d/%m às %H:%M}: {motivo}.")
    return not (anterior or espera)

def envio_automatico_ligado():
    return config_mgr.get_config().get("whatsapp_modo", MODO_CONFIRMAR) == MODO_AUTOMATICO

def definir_envio_automatico(ligado):
    """Liga ou desliga o envio automático na hora. Desligado, nada sai sem o seu clique: o que estava agendado volta a
    esperar você. Retorna quantas vagas saíram da agenda."""
    config_mgr.definir_valor("whatsapp_modo", MODO_AUTOMATICO if ligado else MODO_CONFIRMAR)
    agendadas = [] if ligado else cand_db.vagas_agendadas()
    for vaga in agendadas:
        cand_db.atualizar_vaga_recebida(vaga["id"], decisao=AGUARDANDO, enviar_depois_de="",
                                        motivo="Envio automático desligado: revise e clique em 'Enviar agora'.")
    return len(agendadas)

def _pode_tentar_de_novo(vaga, momento=None):
    momento = momento or datetime.now()
    return (vaga["tentativas_envio"] < MAX_TENTATIVAS_DE_ENVIO and not _FALHA_DEFINITIVA.search(vaga["motivo"] or "")
            and converter_data(vaga["recebida_em"]) >= momento - timedelta(days=DIAS_PARA_TENTAR_DE_NOVO))

def reagendar_falhas(momento=None):
    """Com o envio automático ligado, a vaga que falhou tenta de novo sozinha, sem você clicar. Chamada a cada minuto pela
    página do WhatsApp. Retorna quantas voltaram para a agenda."""
    if not envio_automatico_ligado():
        return 0
    momento = momento or datetime.now()
    falhas = [v for v in cand_db.vagas_com_decisao(ERRO) if (v["whatsapp"] or v["email"]) and _pode_tentar_de_novo(v, momento)]
    for vaga in falhas:
        agendar_vaga(vaga["id"], momento + timedelta(minutes=ESPERA_ENTRE_TENTATIVAS_MIN),
                     f"tentativa {vaga['tentativas_envio'] + 1} de {MAX_TENTATIVAS_DE_ENVIO}, depois da falha anterior")
    return len(falhas)

def _avisar_se_desistiu(vaga_id):
    """O envio automático só desiste depois das tentativas: aí a vaga precisa de você e o aviso vai para o celular."""
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    if envio_automatico_ligado() and not _pode_tentar_de_novo(vaga):
        notificacoes.notificar("⚠ Currículo não enviado", f"{vaga['cargo'] or 'Vaga'}" + (f" — {vaga['empresa']}" if vaga["empresa"] else "") +
                               f"\n{vaga['motivo']}\n\nVeja a página WhatsApp do app.")

def _sem_gastar_a_reserva(prontas, momento):
    """Os últimos envios do dia ficam para as vagas de prioridade alta, até o fim da tarde: uma vaga boa pode chegar depois."""
    cfg = config_mgr.get_config()
    reserva, restam = int(cfg.get("whatsapp_reserva_dia", 0) or 0), seguranca.envios_que_restam_hoje(momento)
    if not reserva or restam is None or restam > reserva or momento.hour >= HORA_FIM_DA_RESERVA:
        return prontas
    return [v for v in prontas if (v["prioridade"] or 0) >= int(cfg.get("prioridade_alta", 70) or 0)]

def _tentar_email_de_novo(vaga):
    ok, detalhe = enviar_vaga_registrada(vaga["id"])
    if not ok and detalhe != JA_SAINDO:  # A que outro envio mandou (ou está mandando) não falhou
        cand_db.atualizar_vaga_recebida(vaga["id"], decisao=ERRO, motivo=detalhe, enviar_depois_de="")
        cand_db.somar_tentativa_de_envio(vaga["id"])
        _avisar_se_desistiu(vaga["id"])

def marcar_perdidas_por_prazo(momento=None):
    """O prazo passou com a vaga esperando você: ela sai da fila e entra na conta das perdidas. Retorna quantas."""
    hoje = (momento or datetime.now()).date()
    perdidas = [v for decisao in (AGUARDANDO, INSCRICAO_LINK, PRESENCIAL) for v in cand_db.vagas_com_decisao(decisao)
                if not v["candidatura_id"] and (prazos.dias_restantes(v["prazo"], hoje) or 0) < 0]
    for vaga in perdidas:
        cand_db.atualizar_vaga_recebida(vaga["id"], decisao=PERDIDA, motivo=f"O prazo do anúncio passou ('{vaga['prazo_texto']}').", enviar_depois_de="")
    return len(perdidas)

def comparecimentos(momento=None):
    """Vagas para ir pessoalmente, juntas por empresa e dia: num feirão, várias vagas são uma ida só. [{empresa, dia, cargos, onde, horario, curriculo, vagas}], da data mais próxima para a mais distante."""
    hoje = (momento or datetime.now()).date()
    grupos = {}
    for vaga in cand_db.vagas_com_decisao(PRESENCIAL):
        dias = prazos.dias_restantes(vaga["prazo"], hoje)
        if vaga["candidatura_id"] or (dias is not None and dias < 0):
            continue
        grupo = grupos.setdefault((cand_db._comparavel(vaga["empresa"]), vaga["prazo"]), {"empresa": vaga["empresa"] or "Empresa não informada", "dia": vaga["prazo"], "cargos": [], "onde": vaga["endereco"],
                                                                                          "horario": vaga["horario"], "vagas": [], "categoria": vaga["categoria"]})
        grupo["cargos"].append(vaga["cargo"] or "vaga")
        grupo["vagas"].append(vaga["id"])
        grupo["onde"] = grupo["onde"] or vaga["endereco"]
    return sorted(grupos.values(), key=lambda g: g["dia"] or "9999")

def avisar_comparecimentos(momento=None):
    """Na véspera, a partir das 7h, um aviso no celular com o dia escrito. Cada ida é lembrada uma vez só, mesmo com o app sendo reaberto.
    Retorna quantos avisos. (09/12/2026: o aviso das 00h02 dizia 'Amanhã' para a quinta; de madrugada, parecia ser a quarta.)"""
    momento = momento or datetime.now()
    if momento.hour < 7:  # Como o resumo das entrevistas de hoje
        return 0
    amanha = (momento + timedelta(days=1)).date()
    dia = f"{agenda.DIAS_DA_SEMANA[amanha.weekday()]}, {amanha:%d/%m}"
    avisados = 0
    for grupo in comparecimentos(momento):
        chave = f"comparecimento_avisado:{grupo['empresa']}:{grupo['dia']}"
        if grupo["dia"] == amanha.isoformat() and not cand_db.meta_obter(chave):
            cand_db.meta_salvar(chave, cand_db.agora())
            detalhe = "\n".join(p for p in (", ".join(grupo["cargos"]), grupo["onde"], grupo["horario"]) if p)
            notificacoes.notificar(f"📍 Amanhã ({dia}): {grupo['empresa']}", f"{detalhe}\nLeve currículo impresso e documento com foto.")
            avisados += 1
    return avisados

def vagas_para_revisar(momento=None):
    """As vagas que dependem de um sim seu para sair, da mais importante para a menos. As que você adiou voltam no dia seguinte."""
    ocultas = cand_db.acoes_ocultas(momento or datetime.now())
    fila = [v for decisao in (AGUARDANDO, LIMITE, VIA_WHATSAPP) for v in cand_db.vagas_com_decisao(decisao)
            if not v["candidatura_id"] and (v["email"] or v["whatsapp"]) and f"vaga:{v['id']}" not in ocultas]
    return sorted(fila, key=lambda v: -(v["prioridade"] or 0))

def adiar_revisao(vaga_id, dias=1, momento=None):
    cand_db.marcar_acao(f"vaga:{vaga_id}", (momento or datetime.now()) + timedelta(days=dias))

def vaga_parecida_registrada(vaga):
    """A outra vaga que deixou esta como duvidosa, para comparar as duas."""
    return vaga_parecida(vaga) if "parece com a vaga" in (vaga["duvida"] or "") else None

def unir_vagas(vaga_id, outra_id):
    """Você confirmou que é a mesma vaga: esta sai da fila e a outra continua com a história dela."""
    outra = cand_db.obter_vaga_recebida(outra_id)
    cand_db.atualizar_vaga_recebida(vaga_id, decisao=DUPLICADA, motivo=f"Você confirmou: é a mesma vaga de '{outra['cargo'] or 'sem título'}' recebida em {outra['recebida_em'][:10]}.",
                                    enviar_depois_de="", duvida="")

def manter_separada(vaga_id):
    cand_db.atualizar_vaga_recebida(vaga_id, duvida="", motivo="Você conferiu: não é a mesma vaga. Clique em 'Enviar agora' quando quiser.")

def _valor_do_salario(condicoes):
    valores = re.findall(r"\d[\d.]*(?:,\d{2})?", condicoes.get("salario") or "")
    return float(valores[0].replace(".", "").replace(",", ".")) if valores else -1

def vagas_por_salario():
    """[(vaga, condições)] das vagas abertas, do maior salário escrito para o menor. Sem salário no anúncio fica no fim."""
    abertas = [v for decisao in (AGUARDANDO, LIMITE, VIA_WHATSAPP, INSCRICAO_LINK, PRESENCIAL, AGENDADA) for v in cand_db.vagas_com_decisao(decisao) if not v["candidatura_id"]]
    linhas = [(v, condicoes_vaga.de_json(v["condicoes"])) for v in abertas]
    return sorted(linhas, key=lambda par: (-_valor_do_salario(par[1]), -(par[0]["prioridade"] or 0)))

def aprovar_em_lote(vaga_ids):
    """Você conferiu e aprovou: as vagas com e-mail ou WhatsApp vão para a agenda e saem respeitando o horário e os limites. Retorna quantas."""
    aprovadas = [v for v in map(cand_db.obter_vaga_recebida, vaga_ids) if v and not v["candidatura_id"] and (v["email"] or v["whatsapp"])
                 and v["decisao"] in DECISOES_PENDENTES]
    for vaga in aprovadas:
        agendar_vaga(vaga["id"], motivo="aprovada por você, sai respeitando o horário e os limites")
    return len(aprovadas)

def retomar_envios():
    """Você retomou os envios: o que esperava o fim da pausa já pode sair (sem passar dos limites). Retorna quantas vagas."""
    pausa = seguranca.pausa_ativa()
    seguranca.retomar()
    esperando = cand_db.vagas_agendadas(pausa["pausa_ate"]) if pausa else []
    for vaga in esperando:
        agendar_vaga(vaga["id"])
    return len(esperando)

CHAVE_LIMPEZA_DAS_INCERTAS = "limpeza_incertas_que_eram_status_4213"

def limpar_incertas_que_eram_status():
    """Uma vez: o 'Quem escreveu?' de um 'digitando...' ou 'gravando áudio...' (de antes da 4.19.0) sai de O que fazer hoje: não era
    mensagem. Retorna quantos saíram."""
    import modules.whatsapp_automation as wpp  # Import local: a regra do 'digitando...' é do WhatsApp
    if cand_db.meta_obter(CHAVE_LIMPEZA_DAS_INCERTAS):
        return 0
    saiu = 0
    for incerta in cand_db.mensagens_incertas_pendentes():
        if wpp.e_status_da_conversa(incerta.get("texto")):
            cand_db.mensagem_incerta_decidir(incerta["id"], "não era mensagem (digitando...)")
            saiu += 1
    cand_db.meta_salvar(CHAVE_LIMPEZA_DAS_INCERTAS, cand_db.agora())
    if saiu:
        print_log(f"Tirei {saiu} 'Quem escreveu?' de O que fazer hoje: era o aviso 'digitando...' do WhatsApp, e não uma mensagem.")
    return saiu

def recuperar_envios_interrompidos():
    """Vagas que estavam na fila do WhatsApp quando o app fechou voltam para a agenda (roda ao abrir o app)."""
    interrompidas = cand_db.vagas_com_decisao(ENVIANDO_WHATSAPP)
    for vaga in interrompidas:
        if envio_seguro.whatsapp_comecou(vaga["id"]):  # O anexo pode ter saído: nunca reenvia sem você conferir
            cand_db.atualizar_vaga_recebida(vaga["id"], decisao=AGUARDANDO, motivo=envio_seguro.RESULTADO_INCERTO, enviar_depois_de="")
            envio_seguro.concluir_whatsapp(vaga["id"])
            print_log(f"WhatsApp: '{vaga['cargo'] or 'vaga'}': o app fechou no meio do envio. Confira na conversa antes de reenviar.")
        else:
            agendar_vaga(vaga["id"], motivo="o app fechou antes de começar o envio; vai sozinha")
    incertos = sum(1 for vaga in interrompidas if cand_db.obter_vaga_recebida(vaga["id"])["decisao"] == AGUARDANDO)
    if interrompidas:
        print_log(f"WhatsApp: {len(interrompidas)} envio(s) interrompido(s) quando o app fechou: {len(interrompidas) - incertos} voltaram para a agenda"
                  + (f" e {incertos} espera(m) você conferir na conversa" if incertos else "") + ".")
    return len(interrompidas)

def cancelar_envio(vaga_id):
    """Você não quer mais mandar o currículo para esta vaga (ex.: agendada ou esperando você)."""
    cand_db.atualizar_vaga_recebida(vaga_id, decisao=CANCELADA, motivo="Você cancelou o envio.", enviar_depois_de="")

# --- Respostas dos recrutadores pelo WhatsApp ---
def registrar_resposta_do_recrutador(candidatura, texto, data, message_id):
    """Resposta de um recrutador pelo WhatsApp: classifica (entrevista, recusa, proposta...), registra no funil e
    marca a entrevista para você confirmar se a mensagem tiver dia e hora. Retorna a novidade (para o aviso na tela)
    ou None se essa resposta já estava registrada."""
    numero = candidatura.get("numero_da_conversa") or candidatura["destinatario"][len(cand_db.PREFIXO_WHATSAPP):]
    remetente = formatar_telefone(numero)
    if texto.strip():
        status, resumo = inbox.classificar_resposta("Resposta pelo WhatsApp", texto)
    else:
        status, resumo = cand_db.RESPONDEU, "Mensagem sem texto (áudio, foto, documento ou ligação): veja no celular."
    data = data or datetime.now()
    if not cand_db.registrar_resposta(candidatura["id"], message_id, data.strftime("%Y-%m-%d %H:%M:%S"), remetente,
                                      "pelo WhatsApp", status, resumo, detectada_em="no WhatsApp",
                                      motivo_recusa=inbox.motivo_da_recusa(texto) if status == cand_db.RECUSADO else ""):
        return None
    entrevista = entrevistas.sugerir_entrevista(candidatura["id"], texto, data, remetente) if status == cand_db.ENTREVISTA else None
    agenda.registrar_promessa(candidatura, texto, data, message_id)  # "Damos retorno até sexta": se não vier, O que fazer hoje lembra
    suspender_se_pedirem(candidatura, texto)
    provas.registrar(candidatura, texto, data, message_id)  # 'Faça o teste até sexta': vira etapa com prazo
    temperatura.registrar(candidatura["id"], status, texto)
    conversa_de_volta.boa_noticia(candidatura["id"], status)
    nome = candidatura.get("empresa") or candidatura.get("vaga") or "candidatura"
    print_log(f"Resposta pelo WhatsApp de {remetente} ({nome}): {status} — {resumo}")
    inbox.avisar_se_golpe(nome, resumo, message_id)
    if status in (cand_db.ENTREVISTA, cand_db.OFERTA):
        notificacoes.notificar("🎉 Convite para entrevista" if status == cand_db.ENTREVISTA else "🏆 Proposta recebida",
                               f"{nome} respondeu pelo WhatsApp ({remetente}): {resumo}" +
                               (f"\nEntrevista sugerida: {entrevista['data_hora']:%d/%m às %H:%M} (confirme no app)" if entrevista else ""))
    return {"tipo": "resposta", "canal": "WhatsApp", "candidatura": cand_db.obter(candidatura["id"]) or candidatura,
            "status": status, "resumo": resumo, "remetente": remetente, "entrevista": entrevista}

def _numero(candidatura):
    destino = candidatura.get("destinatario") or ""
    return candidatura.get("numero_da_conversa") or (destino[len(cand_db.PREFIXO_WHATSAPP):] if destino.startswith(cand_db.PREFIXO_WHATSAPP) else "")

def registrar_contato_urgente(candidatura, tipo, duracao, data, message_id):
    """Áudio ou ligação perdida de recrutador: vai para o topo de O que fazer hoje e para o celular na hora, porque é o contato que mais se
    perde nas vagas de loja, estoque e atendimento. Retorna a descrição, ou None se esse contato já estava registrado."""
    numero, nome, vaga = _numero(candidatura), candidatura.get("empresa") or candidatura.get("vaga") or "Recrutador", candidatura.get("vaga") or "vaga"
    data = data or datetime.now()
    if tipo == "ligacao":
        titulo, descricao = f"📞 {nome} te ligou", f"Chamada perdida de {formatar_telefone(numero)} às {data:%H:%M} ({vaga}). Ligue de volta."
    else:
        titulo, descricao = f"🎤 {nome} mandou um áudio", (f"Áudio{' de ' + duracao if duracao else ''} de {formatar_telefone(numero)} às {data:%H:%M} ({vaga}). "
                                                       "Ouça no celular e responda.")
    if not cand_db.registrar_evento_unico(candidatura["id"], "contato_urgente", f"{titulo}: {descricao}", "urgente:" + message_id, data.strftime("%Y-%m-%d %H:%M:%S")):
        return None
    print_log(f"{titulo}: {descricao}")
    notificacoes.notificar(titulo, descricao, chave="urgente:" + message_id)
    return descricao

def registrar_autor_incerto(candidatura, mensagem):
    """Mensagem em que o app não soube dizer quem escreveu: não vira resposta nem aciona o robô; fica em O que fazer hoje para você decidir."""
    numero = _numero(candidatura)
    data = mensagem.get("data")
    registro_id = cand_db.mensagem_incerta_salvar(candidatura["id"], "whatsapp:" + mensagem["id"], numero, mensagem.get("texto") or "",
                                                  data.strftime("%Y-%m-%d %H:%M:%S") if data else "", mensagem.get("remetente") or "", "; ".join(mensagem.get("motivos") or []))
    if registro_id and linha_unica(mensagem.get("texto")):  # Sem texto (figurinha, documento): fica no app, sem aviso no celular só com '[sem texto]'
        nome = candidatura.get("empresa") or candidatura.get("vaga") or formatar_telefone(numero)
        notificacoes.notificar("❓ Quem escreveu esta mensagem?", f"Na conversa com {nome} ({formatar_telefone(numero)}), o app não soube dizer se foi você ou o recrutador: "
                               f"“{linha_unica(mensagem.get('texto'))[:200] or '[sem texto]'}”. Decida em Início > O que fazer hoje.", chave=f"autoria:{registro_id}")
    return registro_id

def resolver_autoria(registro_id, foi_o_recrutador):
    """Você decidiu. Do recrutador: a mensagem entra no funil como resposta (e o robô pode responder). Sua: o app aprende o nome com que as
    suas mensagens aparecem. Retorna True se havia o que decidir."""
    mensagem = cand_db.mensagem_incerta_obter(registro_id)
    if not mensagem or mensagem["decisao"]:
        return False
    cand_db.mensagem_incerta_decidir(registro_id, "recrutador" if foi_o_recrutador else "eu")
    candidatura = cand_db.obter(mensagem["candidatura_id"])
    if not candidatura:
        return False
    if foi_o_recrutador:
        wpp._ao_receber_resposta(dict(candidatura, numero_da_conversa=mensagem["numero"]), mensagem["texto"],
                                 converter_data(mensagem["recebida_em"]) or datetime.now(), mensagem["message_id"])
    elif mensagem["remetente"]:
        wpp.lembrar_meu_nome(mensagem["remetente"])
    return True

def avisar_vinculo_sugerido(sugestao):
    """Conversa (ou e-mail) de quem não recebeu currículo, mas parece recrutador: aviso no celular para você dizer de qual vaga é."""
    candidatura = cand_db.obter(sugestao["candidatura_id"]) if sugestao.get("candidatura_id") else None
    parece = (f"Parece {candidatura.get('empresa') or 'a empresa'} ({candidatura.get('vaga') or 'vaga'})." if candidatura else "Não deu para saber de qual vaga é.")
    if sugestao.get("convite"):  # Convite de entrevista de um contato novo: responder logo importa (o robô responde depois que você disser a vaga)
        notificacoes.notificar("📅 Convite de entrevista de um contato novo", f"{sugestao['canal']}: {sugestao['contato']}\n“{sugestao['previa'][:300]}”\n"
                               f"{parece}\nDiga de qual vaga é em Início > O que fazer hoje > 🔎 Recrutador novo?, e responda o recrutador.",
                               chave=f"vinculo:{sugestao['id']}")
        return
    notificacoes.notificar("🔎 Recrutador novo?", f"{sugestao['canal']}: {sugestao['contato']}\n“{sugestao['previa'][:200]}”\n{parece}\n"
                           "Diga de qual vaga é em Início > O que fazer hoje.", chave=f"vinculo:{sugestao['id']}")

DECISOES_PENDENTES = (IGNORADA, AGUARDANDO, LIMITE, ERRO, VIA_WHATSAPP)

def vagas_pendentes():
    """Vagas que ficaram para trás e ainda podem receber o currículo: com contato, fora da lista de bloqueio, sem candidatura
    anterior para o mesmo destino (cada e-mail ou número aparece uma vez só) e dos tipos que você procura, se você escolheu (13/12/2026:
    quase todas as pendentes eram de loja, restaurante, limpeza e frentista, e você procura TI)."""
    pendentes, destinos = [], set()
    cfg = config_mgr.get_config()
    tipos, salario_minimo, contratos_fora = categorias.procurados(cfg), cfg.get("salario_minimo"), cfg.get("contratos_fora")
    for vaga in cand_db.listar_vagas_recebidas(limite=1000):
        destino = vaga["email"] or (cand_db.PREFIXO_WHATSAPP + vaga["whatsapp"] if vaga["whatsapp"] else "")
        if (vaga["decisao"] not in DECISOES_PENDENTES or not destino or destino in destinos or (tipos and vaga["categoria"] not in tipos)
                or (vaga["email"] and email_mgr.esta_bloqueado(vaga["email"])) or any(conferir_contato(vaga, destino))
                or condicoes_vaga.anuncio_abaixo_do_minimo(vaga["texto"], salario_minimo)
                or condicoes_vaga.contrato_nao_aceito(vaga["texto"], contratos_fora)):
            continue
        destinos.add(destino)
        pendentes.append(vaga)
    return pendentes
