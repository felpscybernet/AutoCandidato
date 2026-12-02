"""Modo inscrição: copiou a pergunta do formulário, a resposta fica pronta para colar. A parte lenta de uma inscrição na Gupy são as perguntas
da empresa ('Conte uma situação em que resolveu um problema com um cliente', 'Qual sua pretensão salarial?'). Com o modo ligado (aviso
visível na barra de inscrição; desliga sozinho depois de 30 minutos sem pergunta), o app olha a área de transferência: quando você copia uma
pergunta, ele procura uma resposta salva parecida, ou monta uma com os seus dados (pretensão, disponibilidade), ou pede à IA uma resposta
com o anúncio e os seus dados, sem inventar experiência. A resposta vai para a área de transferência; o clique de enviar o formulário é
sempre seu: não há robô no site. Modo maratona: as tarefas de inscrição uma a uma, com cronômetro."""
import difflib
import re
from datetime import datetime

from .utils import linha_unica, print_log, remover_acentos
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr

MINIMO, MAXIMO = 15, 600
MINUTOS_ATE_DESLIGAR = 30
SEMELHANCA = 0.8
SALARIO, DISPONIBILIDADE, SALVA, IA, MODELO = "salário", "disponibilidade", "resposta salva", "IA", "modelo"
_INICIO_DE_PERGUNTA = re.compile(r"^(?:descreva|conte|explique|por que|porque|qual|quais|fale|cite|como|o que|quando|onde|voce|tem |possui|ja )", re.I)
_LIMITE = re.compile(r"(?:max(?:imo)?\.?|ate|limite de)\s*(\d{2,4})\s*caracteres|\b0\s*/\s*(\d{2,4})\b|(\d{2,4})\s*caracteres", re.I)
_SALARIO = re.compile(r"pretens|salari|remunera|quanto (?:voce )?(?:deseja|quer|espera) ganhar")
_DISPONIBILIDADE = re.compile(r"disponibilidade|pode comecar|quando (?:voce )?pode|inicio imediato|sabados|domingos|escala|turno|horario")


def normalizar(pergunta):
    return " ".join(re.sub(r"[^\w ]", " ", remover_acentos(pergunta or "").lower()).split())

def parece_pergunta(texto):
    """Uma pergunta de formulário: termina com '?' ou começa como pergunta ('Descreva', 'Conte', 'Qual'), com 15 a 600 letras."""
    texto = (texto or "").strip()
    if not MINIMO <= len(texto) <= MAXIMO or "\n\n\n" in texto or re.search(r"https?://|@\w+\.\w", texto):
        return False
    return texto.endswith("?") or bool(_INICIO_DE_PERGUNTA.match(remover_acentos(texto)))

def limite_de_caracteres(texto):
    """'(máx. 500 caracteres)', '0/500' ou '300 caracteres' -> 500, 500, 300; sem limite escrito, None."""
    achado = _LIMITE.search(remover_acentos(texto or "").lower())
    return int(next(g for g in achado.groups() if g)) if achado else None

def cortar(resposta, limite):
    """Respeita o limite de caracteres sem cortar palavra no meio (termina na última frase que cabe, se der)."""
    if not limite or len(resposta) <= limite:
        return resposta
    cabe = resposta[:limite]
    fim = max(cabe.rfind(". "), cabe.rfind("! "), cabe.rfind("? "))
    return cabe[:fim + 1] if fim > limite * 0.3 else cabe.rsplit(" ", 1)[0].rstrip(",;:") + "."  # Termina numa frase inteira, se der

def procurar(pergunta, categoria="", salvas=None):
    """A resposta salva da pergunta mais parecida (mesmo tipo de vaga primeiro), ou None."""
    alvo = normalizar(pergunta)
    melhor, nota_melhor = None, 0.0
    for salva in salvas if salvas is not None else cand_db.perguntas_formulario():
        nota = difflib.SequenceMatcher(None, alvo, salva["pergunta_normalizada"]).ratio() + (0.05 if categoria and salva.get("categoria") == categoria else 0)
        if nota > nota_melhor:
            melhor, nota_melhor = salva, nota
    return melhor if melhor and nota_melhor >= SEMELHANCA else None

def _resposta_do_salario(categoria, cfg):
    import modules.inteligencia_salarial as salarial  # Import local: a estatística lê o banco
    pretensao = linha_unica(cfg.get("minha_pretensao"))
    estatisticas = salarial.estatisticas(cand_db.vagas_recentes(salarial.DIAS, limite=5000))
    dados = estatisticas.get(categoria or "Outros") or {}
    referencia = (f" (para conferir: os anúncios de {categoria} dos últimos {salarial.DIAS} dias pagam em mediana {salarial._reais(dados['mediana'])}, "
                  f"de {salarial._reais(dados['minimo'])} a {salarial._reais(dados['maximo'])}, em {dados['n']} anúncios)") if dados and not dados.get("pouco") else ""
    if pretensao:
        return f"Minha pretensão salarial é {pretensao}, e posso conversar sobre o valor conforme os benefícios e a jornada.", referencia
    return "", "Preencha a sua pretensão salarial em Configurações > Vagas > Seus dados" + referencia

def responder(pergunta, vaga=None, cfg=None, usar_ia=True, mais_curta=False, outra_versao=False):
    """{'resposta', 'fonte', 'dica'} para a pergunta copiada. Nunca inventa experiência: a IA recebe só o anúncio e os seus dados."""
    cfg = cfg or config_mgr.get_config()
    vaga = vaga or {}
    base = normalizar(pergunta)
    limite = limite_de_caracteres(pergunta)
    if mais_curta:
        limite = min(limite or 600, 280)
    if _SALARIO.search(base):
        resposta, dica = _resposta_do_salario(vaga.get("categoria"), cfg)
        return {"resposta": cortar(resposta, limite), "fonte": SALARIO, "dica": dica}
    if _DISPONIBILIDADE.search(base) and linha_unica(cfg.get("minha_disponibilidade")):
        return {"resposta": cortar(f"Sim. Minha disponibilidade é {linha_unica(cfg.get('minha_disponibilidade'))}.", limite), "fonte": DISPONIBILIDADE, "dica": ""}
    salva = None if outra_versao else procurar(pergunta, vaga.get("categoria"))
    if salva:
        cand_db.pergunta_formulario_usada(salva["id"])
        return {"resposta": cortar(salva["resposta"], limite), "fonte": SALVA, "dica": f"Resposta salva para: “{salva['pergunta'][:80]}”"}
    if usar_ia:
        try:
            return {"resposta": cortar(_pela_ia(pergunta, vaga, cfg, limite, outra_versao), limite), "fonte": IA, "dica": "Confira: a IA só usou o anúncio e os seus dados."}
        except Exception as e:  # Sem IA agora: fica o modelo para você completar
            print_log(f"Modo inscrição: a IA não respondeu ({linha_unica(e)[:120]}).")
    return {"resposta": "", "fonte": MODELO, "dica": "Escreva com as suas palavras e salve como padrão: na próxima pergunta parecida, a resposta já vem pronta."}

SCHEMA = {"type": "OBJECT", "properties": {"resposta": {"type": "STRING", "description": "Resposta em primeira pessoa, pronta para colar no formulário"}},
          "required": ["resposta"]}

def _pela_ia(pergunta, vaga, cfg, limite, outra_versao):
    import modules.camada_ia as camada  # Imports locais: o modo inscrição só chama a IA quando precisa
    import modules.curriculo_ia as curriculo_ia
    import modules.email_manager as email_mgr
    import modules.ia_cliente as ia
    dados = email_mgr._dados_perfil_ativo()
    try:
        curriculo = curriculo_ia.obter_texto_curriculo(dados.get("curriculo_path")) if dados.get("curriculo_path") else ""
    except Exception:
        curriculo = ""
    prompt = (f"Responda à pergunta de um formulário de candidatura, em primeira pessoa, em português do Brasil, de um jeito simples e honesto"
              f"{f', com no máximo {limite} caracteres' if limite else ', em até 5 frases'}. Use só os fatos do currículo e dos dados abaixo: nunca "
              "invente experiência, empresa, curso, número ou ferramenta. Se os fatos não bastarem, responda com o que existe e com disposição para "
              f"aprender. {camada.AVISO_DE_CONTEUDO_EXTERNO}{' Escreva uma versão diferente da habitual.' if outra_versao else ''}\n\n"
              f"Pergunta:\n```\n{pergunta}\n```\n\nVaga: {vaga.get('cargo') or ''} {vaga.get('empresa') or ''}\nAnúncio (trecho):\n```\n{(vaga.get('texto') or '')[:1500]}\n```\n\n"
              f"Currículo:\n```\n{curriculo[:3000]}\n```\n\nSobre mim: {cfg.get('robo_sobre_mim') or ''}")
    dados_ia = ia.gerar_json([{"text": prompt}], SCHEMA, temperature=0.6 if outra_versao else 0.3, tarefa="carta", prioridade=ia.P1)
    return (dados_ia.get("resposta") or "").strip()

def salvar_como_padrao(pergunta, resposta, categoria=""):
    """A próxima pergunta parecida já vem com esta resposta."""
    if not linha_unica(pergunta) or not (resposta or "").strip():
        raise ValueError("Copie a pergunta e escreva a resposta antes de salvar.")
    return cand_db.pergunta_formulario_salvar(normalizar(pergunta), linha_unica(pergunta), resposta.strip(), categoria or "")


# --- Maratona ---
def fila_da_maratona(momento=None):
    """As tarefas de inscrição pelo link, das que vencem primeiro (e de nota maior) para as outras."""
    import modules.prazos_vaga as prazos  # Imports locais: a maratona lê as vagas
    import modules.vagas_whatsapp as vagas
    hoje = (momento or datetime.now()).date()
    tarefas = [v for v in cand_db.vagas_com_decisao(vagas.INSCRICAO_LINK) if not v["candidatura_id"] and (prazos.dias_restantes(v["prazo"], hoje) or 0) >= 0]
    return sorted(tarefas, key=lambda v: (v["prazo"] or "9999-12-31", -(v["compatibilidade"] or 0), v["id"]))

def resumo_da_maratona(feitas, puladas, nao_conseguiu, inicio, fim=None):
    """'6 inscrições em 52 minutos (2 puladas, 1 não deu)' para o diário da busca."""
    minutos = max(1, round(((fim or datetime.now()) - inicio).total_seconds() / 60))
    extras = [texto for texto, quantas in ((f"{puladas} pulada(s)", puladas), (f"{nao_conseguiu} não deu", nao_conseguiu)) if quantas]
    return f"Maratona: {feitas} inscrição(ões) em {minutos} minuto(s)" + (f" ({', '.join(extras)})" if extras else "") + "."
