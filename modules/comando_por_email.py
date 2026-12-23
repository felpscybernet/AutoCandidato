"""Parar tudo por e-mail: você manda, do seu próprio e-mail para o seu próprio e-mail (o do app), uma mensagem com o assunto
    AUTOCANDIDATO PARAR <segredo> 6      (para tudo por 6 horas; sem o número, 12)
    AUTOCANDIDATO RETOMAR <segredo>      (volta tudo)
O segredo é o que você escreveu em Configurações > Celular (vazio = desligado, mínimo de 6 letras). O app confere o remetente (tem que ser o
seu e-mail) e o segredo, marca a mensagem como lida (cada uma só vale uma vez) e avisa o resultado. Só olha o assunto: o corpo nunca é lido.
O app confere de tempos em tempos, junto com o Gmail (Configurações > intervalo de verificação), então a pausa pode levar alguns minutos."""
import hmac
import imaplib
import re
from email import message_from_bytes
from email.utils import parseaddr

from .utils import print_log, linha_unica
import modules.config_manager as config_mgr
import modules.inbox_monitor as inbox
import modules.notificacoes as notificacoes
import modules.pausa_geral as pausa_geral

ASSUNTO = re.compile(r"\s*AUTOCANDIDATO\s+(PARAR|RETOMAR)\s+(\S+)(?:\s+(\d{1,3}))?\s*", re.I)
MINIMO_DO_SEGREDO = 6


def interpretar(assunto, segredo):
    """('parar', horas ou None) / ('retomar', None) se o assunto é um comando com o segredo certo; senão None."""
    achado = ASSUNTO.fullmatch(linha_unica(assunto or ""))
    if not achado or len(segredo or "") < MINIMO_DO_SEGREDO:
        return None
    comando, tentativa, horas = achado.groups()
    if not hmac.compare_digest(tentativa.encode("utf-8"), segredo.encode("utf-8")):
        return None
    return comando.lower(), int(horas) if horas else None

def conferir(dados_perfil=None, fabrica=imaplib.IMAP4_SSL):
    """Lê os e-mails novos com AUTOCANDIDATO no assunto e executa o comando. Retorna o que fez ('parar', 'retomar') ou None."""
    cfg = config_mgr.get_config()
    segredo = (cfg.get("comando_por_email_codigo") or "").strip()
    if len(segredo) < MINIMO_DO_SEGREDO:
        return None
    if dados_perfil is None:
        import modules.email_manager as email_mgr  # Import local: o perfil ativo
        dados_perfil = email_mgr._dados_perfil_ativo()
    usuario = (dados_perfil.get("email_usuario") or "").strip().lower()
    if not usuario:
        return None
    imap = inbox.conectar(cfg.get("imap_servidor") or "imap.gmail.com", usuario, dados_perfil.get("email_senha"), fabrica)
    feito = None
    try:
        if imap.select("INBOX")[0] != "OK":
            return None
        status, dados = imap.uid("SEARCH", None, "UNSEEN", "SUBJECT", '"AUTOCANDIDATO"')
        for uid in (dados[0].split() if status == "OK" and dados and dados[0] else []):
            status, partes = imap.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
            imap.uid("STORE", uid, "+FLAGS", "(\\Seen)")  # Cada e-mail só vale uma vez
            if status != "OK" or not partes or not isinstance(partes[0], tuple):
                continue
            cabecalho = message_from_bytes(partes[0][1])
            if parseaddr(cabecalho.get("From", ""))[1].lower() != usuario:
                continue  # Só vale o que sai do seu próprio e-mail
            comando = interpretar(inbox._decodificar(cabecalho.get("Subject")), segredo)
            if comando:
                feito = _executar(*comando)
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    return feito

def _executar(comando, horas):
    if comando == "parar":
        fim = pausa_geral.parar(horas or pausa_geral.HORAS_PADRAO)
        notificacoes.notificar("⛔ Pausa geral ligada por e-mail", f"O app parou tudo até {fim:%d/%m às %H:%M}. Para voltar: AUTOCANDIDATO RETOMAR <segredo>.")
    else:
        pausa_geral.retomar()
        notificacoes.notificar("▶️ Pausa geral desligada por e-mail", "O app voltou a trabalhar.")
    print_log(f"Comando por e-mail: {comando}.")
    return comando
