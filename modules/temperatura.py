"""Temperatura da resposta do recrutador, de 1 a 5, sem IA:
- 5 🔥 quente: convite para entrevista, proposta, pedido de documentos ou de disponibilidade;
- 4 🔥 quente: pergunta de verdade sobre você (pretensão, experiência, onde mora) ou 'gostamos do seu perfil';
- 3 🟡 média: resposta de uma pessoa, sem pedido;
- 2 ❄️ fria: confirmação automática ('recebemos seu currículo');
- 1 ❄️ fria: recusa.
Serve para saber onde pôr a energia primeiro: as quentes sobem em O que fazer hoje e têm o filtro 'Quentes' em Candidaturas."""
import re

from .utils import remover_acentos
import modules.candidaturas as cand_db

QUENTE, MEDIA, FRIA = "🔥 Quente", "🟡 Média", "❄️ Fria"
_CONVITE = re.compile(r"\b(?:entrevista|dinamica|bate-?papo|conversar(?:mos)?|agendar|comparecer|pode vir|venha|ligar para voce|te ligar"
                      r"|documentos?|documentacao|carteira de trabalho|ctps|exame admissional|disponibilidade|quando (?:pode|voce pode) comecar|pode comecar)\b")
_PERGUNTA = re.compile(r"\b(?:pretensao|salario|experiencia|onde (?:voce )?mora|reside|bairro|cidade|idade|escala|turno|horario|cnh|"
                       r"gostamos do seu perfil|seu perfil (?:chamou|e interessante)|perfil interessante|tenho interesse no seu)\b")
_AUTOMATICA = re.compile(r"\b(?:recebemos (?:o |seu |a sua |sua )?(?:curriculo|candidatura|mensagem|e-?mail)|curriculo recebido|obrigad[oa] pelo (?:seu )?interesse"
                         r"|mensagem automatica|resposta automatica|nao responda|em breve (?:entraremos|retornaremos)|seu curriculo (?:foi|sera) (?:recebido|analisado|avaliado)"
                         r"|banco de talentos|caso (?:seu perfil|haja interesse)|entraremos em contato)\b")


def nota(status, texto=""):
    """A temperatura (1 a 5) a partir do status que o app deu à resposta e do texto dela."""
    import modules.filtro_golpe as filtro_golpe  # Import local: o filtro dos anúncios vale também para as respostas
    base = remover_acentos(texto or "").lower()
    if status == cand_db.RECUSADO:
        return 1
    if filtro_golpe.sinais_de_golpe(texto):
        return 2  # Com cara de golpe: fria, nunca no topo de O que fazer hoje
    if status in (cand_db.ENTREVISTA, cand_db.OFERTA) or _CONVITE.search(base):
        return 5
    if _PERGUNTA.search(base) and "?" in (texto or ""):
        return 4
    if _AUTOMATICA.search(base):
        return 2
    if re.search(r"gostamos do seu perfil|perfil interessante|seu perfil chamou", base):
        return 4
    return 3

def rotulo(valor):
    if not valor:
        return ""
    return QUENTE if valor >= 4 else MEDIA if valor == 3 else FRIA

def registrar(candidatura_id, status, texto=""):
    """Guarda a temperatura da resposta mais recente (a nova sempre substitui: o processo esquenta e esfria). Retorna a nota."""
    valor = nota(status, texto)
    cand_db.atualizar(candidatura_id, temperatura=valor)
    return valor
