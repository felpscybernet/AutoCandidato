"""Silêncio e reengajamento.
- Candidatura 'Enviado' que ficou 30 dias sem resposta passa a 'Sem retorno': sai do que ainda está andando, mas a resposta que chegar
  depois continua sendo reconhecida, e a candidatura volta sozinha para o funil.
- Um canal inteiro em silêncio (8 envios ou mais em duas semanas e nenhuma resposta, num canal que já teve resposta) vira aviso: pode ser
  e-mail caindo no spam ou WhatsApp desconectado.
- Depois de 30 dias sem retorno (ou de uma recusa), uma mensagem curta de reengajamento fica pronta para você mandar, uma vez por
  candidatura. Sem IA: o texto vem dos seus dados. Quem envia é você."""
import re
from datetime import date, datetime, timedelta

from .utils import FORMATO_DATA_LOG, linha_unica, print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr

DIAS_SEM_RESPOSTA = 30
DIAS_DO_SILENCIO, MINIMO_DE_ENVIOS = 14, 8
DIAS_PARA_REENGAJAR, MAX_REENGAJAR_POR_DIA = 30, 3
IDADE_MAXIMA_PARA_REENGAJAR = 180  # Candidatura de mais de seis meses: o recrutador já nem lembra, e a vaga mudou
PREFIXO_REENGAJADO = "reengajado:"
EMAIL, WHATSAPP = "e-mail", "WhatsApp"
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
_NAO_RESPONDA = re.compile(r"(?i)no-?reply|nao-?responda|naoresponda|do-?not-?reply|mailer-daemon")


def _data(texto):
    try:
        return datetime.strptime((texto or "")[:19], FORMATO_DATA_LOG)
    except ValueError:
        return None

def _canal(destinatario):
    destinatario = destinatario or ""
    if destinatario.startswith(cand_db.PREFIXO_WHATSAPP):
        return WHATSAPP
    return EMAIL if cand_db.canal_por_email(destinatario) else ""


# --- Sem retorno ---
def para_arquivar(candidaturas, agora, dias=DIAS_SEM_RESPOSTA, hoje=None):
    """Função pura: as 'Enviado' sem resposta cujo último contato foi há `dias` ou mais. Retorno prometido ainda no prazo segura."""
    if not dias:
        return []
    limite, hoje = agora - timedelta(days=dias), (hoje or agora.date()).isoformat()
    promessa_no_prazo = lambda c: (c.get("retorno_prometido") or "") >= hoje  # 'Damos retorno até dia 20' ainda vale
    return [c for c in candidaturas if c.get("status") == cand_db.ENVIADO and not c.get("resposta_em")
            and (_data(c.get("ultimo_contato_em")) or _data(c.get("criado_em")) or agora) <= limite and not promessa_no_prazo(c)]

def arquivar_parados(agora=None, cfg=None):
    """Passa a 'Sem retorno' o que ficou parado. Roda no ciclo das automações. Retorna quantas mudaram."""
    cfg = cfg or config_mgr.get_config()
    agora = agora or datetime.now()
    dias = int(cfg.get("arquivar_sem_resposta_dias", DIAS_SEM_RESPOSTA) or 0)
    mudaram = sum(cand_db.marcar_sem_retorno(c["id"], f"{dias} dias sem resposta; se responderem, ela volta sozinha")
                  for c in para_arquivar(cand_db.listar(cand_db.ENVIADO), agora, dias))
    if mudaram:
        print_log(f"{mudaram} candidatura(s) sem resposta há {dias} dias ou mais passaram a 'Sem retorno'.")
    return mudaram


# --- Silêncio de um canal inteiro ---
def silencio_por_canal(candidaturas, agora, dias=DIAS_DO_SILENCIO, minimo=MINIMO_DE_ENVIOS):
    """Função pura: [(canal, envios)] dos canais com `minimo` envios ou mais nos últimos `dias` e nenhuma resposta nesse tempo. Só conta
    canal que já teve resposta antes: o que nunca respondeu não mostra defeito novo."""
    inicio = agora - timedelta(days=dias)
    achados = []
    for canal in (EMAIL, WHATSAPP):
        do_canal = [c for c in candidaturas if _canal(c.get("destinatario")) == canal and c.get("status") != cand_db.NAO_ENTREGUE]
        envios = sum(1 for c in do_canal if (_data(c.get("criado_em")) or datetime.min) >= inicio)
        respostas = sum(1 for c in do_canal if (_data(c.get("resposta_em")) or datetime.min) >= inicio)
        if envios >= minimo and not respostas and any(c.get("resposta_em") for c in do_canal):
            achados.append((canal, envios))
    return achados

def conselho_do_silencio(canal):
    if canal == EMAIL:
        return ("Mande um e-mail de teste para outro endereço seu e veja se chega na caixa de entrada (não no spam). Confira também a pasta "
                "Enviados do Gmail e se o currículo está anexado.")
    return "Confira no celular se as mensagens saíram (dois tiques) e se o WhatsApp Web continua conectado na página WhatsApp do app."


# --- Reengajamento ---
def reengajado(candidatura_id):
    return bool(cand_db.meta_obter(f"{PREFIXO_REENGAJADO}{candidatura_id}"))

def marcar_reengajado(candidatura_id, momento=None):
    cand_db.meta_salvar(f"{PREFIXO_REENGAJADO}{candidatura_id}", (momento or datetime.now()).strftime(FORMATO_DATA_LOG))
    cand_db.adicionar_nota_evento(candidatura_id, "💬 Mensagem de reengajamento enviada")

def para_reengajar(candidaturas, agora, dias=DIAS_PARA_REENGAJAR, ja_feitos=()):
    """Função pura: 'Sem retorno' ou 'Recusado' por e-mail ou WhatsApp, sem contato suspenso, com o último contato (seu ou deles) há `dias`
    ou mais, enviada há no máximo seis meses e ainda sem reengajamento. As de nota maior primeiro."""
    limite, mais_antiga = agora - timedelta(days=dias), agora - timedelta(days=IDADE_MAXIMA_PARA_REENGAJAR)
    escolhidas = []
    for c in candidaturas:
        if c.get("status") not in (cand_db.SEM_RETORNO, cand_db.RECUSADO) or c.get("contato_suspenso") or c["id"] in ja_feitos:
            continue
        if not _canal(c.get("destinatario")) or _NAO_RESPONDA.search(c.get("destinatario") or ""):
            continue
        if (_data(c.get("criado_em")) or agora) < mais_antiga:
            continue
        datas = [d for d in (_data(c.get("ultimo_contato_em")), _data(c.get("resposta_em")), _data(c.get("criado_em"))) if d]
        if datas and max(datas) <= limite:
            escolhidas.append(c)
    return sorted(escolhidas, key=lambda c: (-(c.get("compatibilidade") or 0), c["id"]))

def sugestoes_de_reengajamento(agora=None, limite=MAX_REENGAJAR_POR_DIA):
    agora = agora or datetime.now()
    candidatas = para_reengajar(cand_db.listar(cand_db.SEM_RETORNO) + cand_db.listar(cand_db.RECUSADO), agora)
    # Uma consulta só para todos os já feitos: perguntar candidatura por candidatura abria uma conexão por pergunta (mais de 1 s com o banco cheio)
    feitos = {chave[len(PREFIXO_REENGAJADO):] for chave, _ in cand_db.meta_com_prefixo(PREFIXO_REENGAJADO)}
    return [c for c in candidatas if str(c["id"]) not in feitos][:limite]

def texto_de_reengajamento(candidatura, primeiro_nome="", cfg=None):
    """A mensagem curta: quando você se candidatou, que continua com interesse e, se você preencheu, a sua novidade desde então."""
    cfg = cfg or config_mgr.get_config()
    quando = _data(candidatura.get("criado_em"))
    vaga = f"a vaga de {linha_unica(candidatura.get('vaga'))}" if linha_unica(candidatura.get("vaga")) else "uma vaga"
    empresa = linha_unica(candidatura.get("empresa"))
    onde = f" na empresa {empresa}" if empresa else ""
    inicio = f"Em {MESES[quando.month - 1]}" + (f" de {quando.year}" if quando.year != datetime.now().year else "") if quando else "Há um tempo"
    if candidatura.get("status") == cand_db.RECUSADO:
        abertura = f"{inicio} me candidatei para {vaga}{onde} e agradeço o retorno que recebi."
        convite = "Se surgir uma nova oportunidade, fico à disposição para conversar."
    else:
        abertura = f"{inicio} enviei meu currículo para {vaga}{onde}."
        convite = "Se essa ou outra vaga estiver aberta, fico à disposição para conversar."
    novidade = linha_unica(cfg.get("minha_novidade")).rstrip(".")
    interesse = "Sigo com interesse em fazer parte da equipe" + (f" e, desde então, {novidade[0].lower() + novidade[1:]}" if novidade else "") + "."
    assinatura = f"\n\n{primeiro_nome.strip()}" if (primeiro_nome or "").strip() else ""
    return f"Olá, tudo bem?\n\n{abertura} {interesse} {convite}\n\nAgradeço a atenção!{assinatura}"

def dias_desde(texto, hoje=None):
    data = _data(texto)
    return ((hoje or date.today()) - data.date()).days if data else None
