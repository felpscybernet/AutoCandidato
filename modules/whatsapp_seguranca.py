"""Proteção da conta do WhatsApp. Mandar muitas mensagens para números que não estão nos seus contatos pode fazer o
WhatsApp restringir ou banir a conta, então os envios automáticos:
- só saem no horário comercial (mensagem de madrugada incomoda o recrutador e parece spam);
- respeitam um limite por hora e por dia (o que passar fica agendado e sai sozinho depois);
- param sozinhos quando o WhatsApp Web mostra um aviso de conta restrita ou banida, ou quando os envios falham
  seguidos (melhor parar e avisar você do que insistir).
"""
import re
from datetime import datetime, timedelta

from .utils import print_log, remover_acentos, linha_unica, converter_data
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.notificacoes as notificacoes

FALHAS_ATE_PAUSAR = 2  # Envios seguidos com falha até pausar (número sem WhatsApp e currículo faltando não contam)
PAUSA_POR_FALHAS_HORAS = 2
TIPO_AVISO, TIPO_FALHAS, TIPO_SUA = "Aviso do WhatsApp", "Envios falhando", "Pausa sua"
HORAS_DE_RECUPERACAO = 48  # Depois de um aviso de risco, os envios voltam devagar: metade do limite
CHAVE_FALHAS = "whatsapp_falhas_seguidas"
CHAVE_FATOR, CHAVE_FATOR_EM = "whatsapp_fator_limite", "whatsapp_fator_limite_em"
FATOR_MINIMO = 0.25  # O limite nunca cai abaixo de um quarto do que você configurou (e nunca passa do que você configurou)
BAIXA_PARA = 0.75  # Cada sinal ruim leva o limite a 75% do que valia
RECUPERA_POR_DIA = 0.1  # Sem novos sinais, o limite volta 10 pontos por dia
ENVIOS_SEM_RESPOSTA = 15  # Tantos envios seguidos (com mais de um dia) sem nenhuma resposta: o limite cai pela metade

# Avisos de conta em risco (comparados sem acentos e em minúsculas). Só os textos da interface do WhatsApp são
# conferidos (janelas, faixas e rodapé), nunca o conteúdo das mensagens.
_FRASES_DE_RISCO = re.compile(
    r"\bbanid[ao]|\bbanned\b|(?:por|for)\s+(?:enviar\s+)?spam\b"
    r"|conta\s+(?:foi\s+|esta\s+|sera\s+)?(?:temporariamente\s+)?(?:restrita|suspensa|bloqueada|banida|desativada)"
    r"|(?:account|number)\s+(?:is\s+|has\s+been\s+|was\s+)?(?:temporarily\s+)?(?:restricted|banned|suspended|blocked)"
    r"|temporariamente\s+(?:restrit|bloquead|banid|suspens)"
    r"|nao\s+(?:pode|podera|consegue)\s+(?:mais\s+)?(?:enviar|iniciar|mandar)\s+(?:mensagens|novas\s+conversas|conversas)"
    r"|(?:can'?t|cannot|can\s+not)\s+(?:send\s+messages|start\s+new\s+chats|message\s+new)"
    r"|atividade\s+(?:incomum|suspeita)|unusual\s+activity"
    r"|(?:enviando|enviou|mandando|mandou)\s+(?:muitas\s+mensagens|mensagens\s+demais)|too\s+many\s+messages"
    r"|limite\s+de\s+mensagens\s+(?:atingido|diario|por\s+dia)"
    r"|viol\w+\s+(?:os\s+|our\s+)?(?:termos|terms)")
# "Você não pode enviar mensagens para este grupo" é sobre o grupo, não sobre a sua conta
_CONTEXTO_DE_GRUPO = re.compile(r"\bgrupo\b|\bgroup\b|participante|administrador|\badmins?\b|comunidade|community")


def detectar_risco(textos):
    """O primeiro aviso de conta em risco entre os textos da tela, ou None."""
    for texto in textos or []:
        normalizado = re.sub(r"\s+", " ", remover_acentos(texto or "").lower())
        if _FRASES_DE_RISCO.search(normalizado) and not _CONTEXTO_DE_GRUPO.search(normalizado):
            return linha_unica(texto)[:200]
    return None


# --- Pausa ---
def pausa_ativa(momento=None):
    """A pausa em andamento ({'tipo', 'motivo', 'pausa_ate' (datetime)...}) ou None."""
    alerta = cand_db.alerta_whatsapp_ativo(momento)
    if alerta:
        alerta["pausa_ate"] = converter_data(alerta["pausa_ate"])
    return alerta

def pausar(motivo, tipo=TIPO_AVISO, horas=None, momento=None):
    """Pausa os envios pelo WhatsApp (as vagas ficam agendadas para depois da pausa). Retorna até quando."""
    momento = momento or datetime.now()
    if horas is None:
        horas = PAUSA_POR_FALHAS_HORAS if tipo == TIPO_FALHAS else max(1, int(config_mgr.get_config().get("whatsapp_pausa_horas", 24) or 24))
    ate = momento + timedelta(hours=horas)
    cand_db.registrar_alerta_whatsapp(tipo, motivo, ate)
    cand_db.meta_salvar(CHAVE_FALHAS, 0)
    print_log(f"⛔ WhatsApp: envios pausados até {ate:%d/%m %H:%M} ({tipo.lower()}: {linha_unica(motivo)}). "
              "Para voltar antes, use 'Retomar envios' na página do WhatsApp.")
    notificacoes.notificar("⛔ Envios pelo WhatsApp pausados", f"{tipo}: {linha_unica(motivo)}\n\nAs vagas ficam agendadas e "
                           f"saem sozinhas depois de {ate:%d/%m às %H:%M} (ou use 'Retomar envios' na página do WhatsApp).")
    return ate

def retomar():
    cand_db.encerrar_alertas_whatsapp()
    cand_db.meta_salvar(CHAVE_FALHAS, 0)
    print_log("WhatsApp: envios retomados por você.")

def registrar_resultado(ok, conta=True, detalhe=""):
    """Chamada depois de cada envio. Falhas seguidas que contam (o WhatsApp Web não enviou, não o número sem WhatsApp)
    pausam os envios. Retorna até quando ficou pausado, ou None."""
    if ok:
        cand_db.meta_salvar(CHAVE_FALHAS, 0)
        return None
    if not conta:
        return None
    registrar_sinal_ruim(f"envio não entregue: {detalhe}")
    falhas = int(cand_db.meta_obter(CHAVE_FALHAS, 0) or 0) + 1
    cand_db.meta_salvar(CHAVE_FALHAS, falhas)
    if falhas >= FALHAS_ATE_PAUSAR and not pausa_ativa():  # Envio seu durante uma pausa não gera outro alerta
        return pausar(f"{falhas} envios seguidos falharam (o último: {linha_unica(detalhe)[:150]})", TIPO_FALHAS)
    return None


# --- Horário e limites ---
def horario_de_envio(cfg=None):
    """(hora de início, hora de fim). Início maior ou igual ao fim (ex.: 0 e 24) = qualquer hora."""
    cfg = cfg or config_mgr.get_config()
    inicio = min(23, max(0, int(cfg.get("whatsapp_hora_inicio", 7) or 0)))
    fim = min(24, max(0, int(cfg.get("whatsapp_hora_fim", 21) or 0)))
    return inicio, fim

def descrever_horario(cfg=None):
    inicio, fim = horario_de_envio(cfg)
    return "a qualquer hora" if inicio == 0 and fim == 24 or inicio >= fim else f"das {inicio}h às {fim}h"

def dentro_do_horario(momento, cfg=None):
    inicio, fim = horario_de_envio(cfg)
    return inicio >= fim or inicio <= momento.hour < fim

def proximo_horario(momento, cfg=None):
    """O próprio momento, se estiver no horário de envio; senão, o próximo início do horário."""
    if dentro_do_horario(momento, cfg):
        return momento
    inicio, _ = horario_de_envio(cfg)
    dia = momento if momento.hour < inicio else momento + timedelta(days=1)
    return dia.replace(hour=inicio, minute=0, second=0, microsecond=0)

def recuperacao_ate(momento=None):
    """Até quando vale o modo recuperação (as 48 horas depois de uma pausa por aviso de risco), ou None."""
    momento = momento or datetime.now()
    aviso = cand_db.ultimo_aviso_encerrado(TIPO_AVISO, momento)
    if not aviso:
        return None
    ate = aviso["fim"] + timedelta(hours=HORAS_DE_RECUPERACAO)
    return ate if momento < ate else None

def _fator_dos_sinais(momento):
    """O que sobrou do último sinal ruim (mensagem não entregue, envios falhando), voltando devagar até 1."""
    base = float(cand_db.meta_obter(CHAVE_FATOR, 1.0) or 1.0)
    desde = converter_data(cand_db.meta_obter(CHAVE_FATOR_EM))
    if base >= 1 or not desde:
        return 1.0
    return min(1.0, base + RECUPERA_POR_DIA * max(0.0, (momento - desde).total_seconds() / 86400))

def _sem_resposta_ha_muitos_envios(momento):
    """Os últimos ENVIOS_SEM_RESPOSTA currículos pelo WhatsApp (todos com mais de um dia) sem uma resposta sequer."""
    limite = (momento - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    with cand_db._conexao() as con:
        linhas = con.execute("SELECT resposta_em FROM candidaturas WHERE destinatario LIKE ? AND criado_em <= ? ORDER BY id DESC LIMIT ?",
                             (cand_db.PREFIXO_WHATSAPP + "%", limite, ENVIOS_SEM_RESPOSTA)).fetchall()
    return len(linhas) >= ENVIOS_SEM_RESPOSTA and not any(l[0] for l in linhas)

def fator_do_limite(momento=None, cfg=None):
    """Quanto do limite que você configurou vale agora (1 = tudo). Cai com sinais ruins e volta devagar; nunca passa de 1."""
    momento = momento or datetime.now()
    cfg = cfg or config_mgr.get_config()
    if not cfg.get("whatsapp_limite_adaptativo", True):
        return 1.0
    fator = _fator_dos_sinais(momento) * (0.5 if _sem_resposta_ha_muitos_envios(momento) else 1.0)
    return max(FATOR_MINIMO, min(1.0, fator))

def registrar_sinal_ruim(motivo, momento=None):
    """Mensagem não entregue ou envios falhando: o limite baixa e volta devagar. Retorna o fator novo."""
    momento = momento or datetime.now()
    novo = max(FATOR_MINIMO, round(_fator_dos_sinais(momento) * BAIXA_PARA, 3))
    cand_db.meta_salvar(CHAVE_FATOR, novo)
    cand_db.meta_salvar(CHAVE_FATOR_EM, momento.strftime("%Y-%m-%d %H:%M:%S"))
    print_log(f"WhatsApp: o limite de envios baixou para {round(novo * 100)}% do que você configurou ({linha_unica(motivo)[:100]}). Ele volta sozinho, aos poucos.")
    return novo

def _limites(cfg, momento=None):
    por_hora, por_dia = int(cfg.get("limite_envios_whatsapp_hora", 5) or 0), int(cfg.get("limite_envios_whatsapp_dia", 10) or 0)
    fator = fator_do_limite(momento, cfg)
    if fator < 1:
        por_hora, por_dia = (max(1, int(por_hora * fator)) if por_hora else 0, max(1, int(por_dia * fator)) if por_dia else 0)
    if recuperacao_ate(momento):
        return (max(1, por_hora // 2) if por_hora else 0, max(1, por_dia // 2) if por_dia else 0)
    return por_hora, por_dia

def _contagens(momento):
    hoje = momento.replace(hour=0, minute=0, second=0, microsecond=0)
    return (cand_db.whatsapp_enviados_desde(momento - timedelta(hours=1)), cand_db.whatsapp_enviados_desde(hoje),
            cand_db.whatsapp_em_andamento())

def envios_que_restam_hoje(momento=None, cfg=None):
    """Quantos envios ainda cabem no limite do dia, ou None se não há limite."""
    momento = momento or datetime.now()
    cfg = cfg or config_mgr.get_config()
    _, por_dia = _limites(cfg, momento)
    if not por_dia:
        return None
    _, hoje, na_fila = _contagens(momento)
    return max(0, por_dia - len(hoje) - na_fila)

def quando_pode_enviar(momento=None, cfg=None, contar_fila=True):
    """None se um envio automático pelo WhatsApp pode sair agora; senão (motivo, quando tentar de novo).
    contar_fila: os envios que já estão na fila contam para os limites (ao decidir se uma vaga nova entra na fila)."""
    momento = momento or datetime.now()
    cfg = cfg or config_mgr.get_config()
    pausa = pausa_ativa(momento)
    if pausa:
        return f"envios pausados ({pausa['motivo']})", pausa["pausa_ate"]
    if not dentro_do_horario(momento, cfg):
        return f"fora do horário de envio ({descrever_horario(cfg)})", proximo_horario(momento, cfg)
    por_hora, por_dia = _limites(cfg, momento)
    ultima_hora, hoje, na_fila = _contagens(momento)
    na_fila = na_fila if contar_fila else 0
    if por_dia and len(hoje) + na_fila >= por_dia:
        amanha = momento.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return f"limite de {por_dia} envios pelo WhatsApp por dia", proximo_horario(amanha, cfg)
    if por_hora and len(ultima_hora) + na_fila >= por_hora:
        if len(ultima_hora) >= por_hora:  # Libera quando o envio mais antigo da última hora completar uma hora
            quando = converter_data(ultima_hora[len(ultima_hora) - por_hora]) + timedelta(hours=1, minutes=1)
        else:  # Só a fila enche o limite: confere de novo daqui a pouco
            quando = momento + timedelta(minutes=5)
        return f"limite de {por_hora} envios pelo WhatsApp por hora", proximo_horario(max(momento, quando), cfg)
    return None

def quando_pode_responder(momento=None, cfg=None):
    """Como quando_pode_enviar, para a resposta do robô a quem escreveu para você: valem a pausa e o horário de envio, mas não o limite de
    currículos por hora e por dia (o recrutador que respondeu não espera o dia seguinte)."""
    momento = momento or datetime.now()
    cfg = cfg or config_mgr.get_config()
    pausa = pausa_ativa(momento)
    if pausa:
        return f"envios pausados ({pausa['motivo']})", pausa["pausa_ate"]
    if not dentro_do_horario(momento, cfg):
        return f"fora do horário de envio ({descrever_horario(cfg)})", proximo_horario(momento, cfg)
    return None

def envios_que_cabem(momento=None, cfg=None):
    """Quantas vagas agendadas podem ir para a fila agora, sem passar do limite por hora e por dia."""
    momento = momento or datetime.now()
    cfg = cfg or config_mgr.get_config()
    if quando_pode_enviar(momento, cfg):
        return 0
    por_hora, por_dia = _limites(cfg, momento)
    ultima_hora, hoje, na_fila = _contagens(momento)
    sobras = [limite - len(enviados) - na_fila for limite, enviados in ((por_hora, ultima_hora), (por_dia, hoje)) if limite]
    return max(0, min(sobras)) if sobras else 1000

def resumo(momento=None, cfg=None):
    """(texto, situação) da faixa 'Proteção da conta' da página do WhatsApp. Situação: 'ok', 'espera' ou 'pausado'."""
    momento = momento or datetime.now()
    cfg = cfg or config_mgr.get_config()
    agendadas = len(cand_db.vagas_agendadas())
    fila = f"  •  {agendadas} vaga(s) agendada(s)" if agendadas else ""
    pausa = pausa_ativa(momento)
    if pausa:
        return (f"⛔ Envios pelo WhatsApp pausados até {pausa['pausa_ate']:%d/%m às %H:%M} — {pausa['motivo']}{fila}", "pausado")
    por_hora, por_dia = _limites(cfg, momento)
    ultima_hora, hoje, _ = _contagens(momento)
    limites = (f"{len(ultima_hora)} envio(s) na última hora" + (f" (máx. {por_hora})" if por_hora else "") +
               f", {len(hoje)} hoje" + (f" (máx. {por_dia})" if por_dia else ""))
    fator = fator_do_limite(momento, cfg)
    if fator < 1:
        limites += f"; limite ajustado para {round(fator * 100)}% do configurado por sinais ruins (volta sozinho)"
    recuperacao = recuperacao_ate(momento)
    if recuperacao:
        limites += f"; modo recuperação até {recuperacao:%d/%m às %H:%M} (metade do limite, depois do aviso do WhatsApp)"
    horario = descrever_horario(cfg)
    if not dentro_do_horario(momento, cfg):
        return f"🌙 Fora do horário de envio ({horario}): as vagas do WhatsApp ficam agendadas{fila}", "espera"
    return f"🛡 Proteção da conta: {limites}, envios {horario}{fila}", "ok"
