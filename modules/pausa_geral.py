"""Pausa geral: o botão de 'parar tudo' (pelo Telegram: /parar e /retomar). Enquanto ela vale, o app não manda e-mail (candidatura, follow-up),
não manda nada pelo WhatsApp, o robô não responde sozinho, o post do dia não sai e o ciclo de verificação (Gmail, sites) não roda.
O app continua aberto e as vagas ficam guardadas. Passado o prazo, ou com /retomar, tudo volta sozinho."""
from datetime import datetime, timedelta

from .utils import print_log, FORMATO_DATA_LOG
import modules.candidaturas as cand_db

CHAVE = "pausa_geral_ate"
HORAS_PADRAO = 12
HORAS_MAXIMAS = 24 * 14


def ate(agora=None):
    """Até quando a pausa geral vale (datetime), ou None se não há pausa."""
    agora = agora or datetime.now()
    try:
        fim = datetime.strptime(cand_db.meta_obter(CHAVE) or "", FORMATO_DATA_LOG)
    except ValueError:
        return None
    return fim if fim > agora else None

def ativa(agora=None):
    return ate(agora) is not None

def parar(horas=HORAS_PADRAO, agora=None):
    """Liga a pausa geral por `horas` e pausa o WhatsApp também. Retorna até quando."""
    import modules.whatsapp_seguranca as seguranca  # Import local: carrega o WhatsApp só quando precisa
    agora = agora or datetime.now()
    horas = max(1, min(int(horas), HORAS_MAXIMAS))
    fim = agora + timedelta(hours=horas)
    cand_db.meta_salvar(CHAVE, fim.strftime(FORMATO_DATA_LOG))
    seguranca.pausar("pausa geral pedida por você", tipo=seguranca.TIPO_SUA, horas=horas, momento=agora)
    print_log(f"⛔ PAUSA GERAL até {fim:%d/%m %H:%M}: o app não envia nada e não verifica Gmail nem sites. Para voltar: /retomar no Telegram.")
    return fim

def retomar():
    """Desliga a pausa geral e a do WhatsApp. Retorna quantas vagas do WhatsApp voltaram para a agenda."""
    import modules.vagas_whatsapp as vagas  # Import local: carrega o WhatsApp só quando precisa
    estava = ativa()
    cand_db.meta_salvar(CHAVE, "")
    if estava:
        print_log("▶️ Pausa geral desligada por você.")
    return vagas.retomar_envios()

def motivo():
    return f"Pausa geral ligada até {ate():%d/%m às %H:%M} (/retomar no Telegram)" if ativa() else ""
