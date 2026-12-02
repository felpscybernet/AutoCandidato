"""Os seus dados com validade. Disponibilidade, pretensão salarial e horários livres mudam com o tempo (o semestre da faculdade mudou, você
já começou em outro lugar). Cada um guarda quando foi confirmado pela última vez; vencido, o robô não usa esse dado sozinho para responder
o recrutador (a resposta espera você), e O que fazer hoje pergunta se ele continua valendo."""
from datetime import datetime

from .utils import FORMATO_DATA_LOG, linha_unica, remover_acentos
import modules.candidaturas as cand_db

# campo: (rótulo, dias de validade, assuntos da mensagem que usam o dado)
CAMPOS = {"minha_disponibilidade": ("Disponibilidade", 30, ("disponib", "quando pode", "inicio", "comecar", "comeca", "imediat")),
          "minha_pretensao": ("Pretensão salarial", 60, ("pretens", "salari", "remunera", "quanto quer ganhar", "valor")),
          "minha_agenda_semana": ("Horários livres para entrevista", 21, ("horario", "disponib", "quando pode vir", "qual dia", "agenda"))}
PREFIXO = "dado_confirmado:"


def _quando(campo):
    valor = cand_db.meta_obter(PREFIXO + campo)
    try:
        return datetime.strptime(valor, FORMATO_DATA_LOG) if valor else None
    except ValueError:
        return None

def confirmar(campos, momento=None):
    """Você disse que esses dados continuam valendo (ou acabou de mudá-los)."""
    agora = (momento or datetime.now()).strftime(FORMATO_DATA_LOG)
    for campo in campos:
        if campo in CAMPOS:
            cand_db.meta_salvar(PREFIXO + campo, agora)

def registrar_alteracoes(alteracoes, momento=None):
    """Depois de salvar as configurações: o que mudou conta como confirmado agora."""
    confirmar([c for c in alteracoes if c in CAMPOS], momento)

def vencidos(cfg, momento=None):
    """[(campo, rótulo, dias)] preenchidos e vencidos. Dado preenchido que o app ainda não conhecia começa a contar agora."""
    agora = momento or datetime.now()
    achados = []
    for campo, (rotulo, validade, _) in CAMPOS.items():
        if not linha_unica(cfg.get(campo)):
            continue
        quando = _quando(campo)
        if quando is None:
            confirmar([campo], agora)
            continue
        dias = (agora - quando).days
        if dias > validade:
            achados.append((campo, rotulo, dias))
    return achados

def usados_na_mensagem(mensagem, cfg, momento=None):
    """Os dados vencidos que a resposta a essa mensagem usaria (pelo assunto da mensagem)."""
    texto = remover_acentos(mensagem or "").lower()
    return [(campo, rotulo, dias) for campo, rotulo, dias in vencidos(cfg, momento) if any(assunto in texto for assunto in CAMPOS[campo][2])]
