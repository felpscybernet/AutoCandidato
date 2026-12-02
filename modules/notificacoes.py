"""Avisos no celular quando você está longe do PC: um e-mail para você mesmo (o Gmail do celular avisa) e, se você
configurar um bot, uma mensagem no Telegram. Só para o que pede ação: convite para entrevista, entrevista chegando,
vaga para ir pessoalmente e envios do WhatsApp pausados."""
import os
import threading
import time
import urllib.parse
import urllib.request

from .utils import print_log, executar_em_thread
import modules.bandeja as bandeja
import modules.config_manager as config_mgr

LIMITE_POR_HORA = 12  # Nunca vira spam na sua caixa de entrada
NAO_REPETIR_SEG = 6 * 3600  # O mesmo aviso não é mandado de novo em 6 horas
ASSUNTO = "[AutoCandidato] {titulo}"
RODAPE = "\n\n—\nAviso automático do AutoCandidato. Para desligar: Configurações > Avisos no celular."

_trava = threading.Lock()
_enviados = []  # Horários (time.monotonic) dos avisos da última hora
_ultimos = {}  # chave do aviso -> horário do último envio


def _telegram(cfg):
    token = os.getenv("TELEGRAM_BOT_TOKEN") or (cfg.get("telegram_token") or "").strip()
    chat = (cfg.get("telegram_chat_id") or "").strip()
    return (token, chat) if token and chat else None

def ativo(cfg=None):
    cfg = cfg or config_mgr.get_config()
    return bool(cfg.get("notificar_por_email")) or _telegram(cfg) is not None

def notificar(titulo, texto, chave=None, em_segundo_plano=True, pelo_telegram=True):
    """Manda o aviso (e-mail para você e/ou Telegram). Retorna False se os avisos estão desligados, se o mesmo aviso
    já foi mandado há pouco ou se o limite por hora foi atingido. Com o ícone ao lado do relógio ligado, o aviso também aparece no canto da tela.
    pelo_telegram=False: o Telegram já recebeu o mesmo assunto com botões (só o e-mail sai)."""
    cfg = config_mgr.get_config()
    bandeja.avisar(titulo, texto)
    if not ativo(cfg):
        return False
    chave = chave or f"{titulo}|{texto}"
    with _trava:
        agora = time.monotonic()
        _enviados[:] = [t for t in _enviados if agora - t < 3600]
        if len(_enviados) >= LIMITE_POR_HORA or agora - _ultimos.get(chave, -NAO_REPETIR_SEG) < NAO_REPETIR_SEG:
            return False
        _enviados.append(agora)
        _ultimos[chave] = agora
    if em_segundo_plano:
        executar_em_thread(_enviar, titulo, texto, cfg, pelo_telegram)
    else:
        _enviar(titulo, texto, cfg, pelo_telegram)
    return True

def _enviar(titulo, texto, cfg, pelo_telegram=True):
    if cfg.get("notificar_por_email"):
        _por_email(titulo, texto)
    telegram = _telegram(cfg) if pelo_telegram else None
    if telegram:
        _pelo_telegram(*telegram, f"{titulo}\n{texto}")

def _por_email(titulo, texto):
    import modules.email_manager as email_mgr  # Import local: o email_manager também usa módulos que avisam
    try:
        dados = email_mgr._dados_perfil_ativo()
        destino = (dados.get("email_usuario") or "").strip()
        if not destino or not email_mgr.tem_acesso(dados):  # Senha de app ou login do Google
            return
        ok, detalhe, _ = email_mgr.enviar_mensagem(dados, destino, ASSUNTO.format(titulo=titulo), texto + RODAPE,
                                                   "Aviso do AutoCandidato", anexar_curriculo=False, registrar_no_historico=False)
        if not ok:
            print_log(f"Não foi possível mandar o aviso por e-mail: {detalhe}")
    except Exception as e:
        print_log(f"Não foi possível mandar o aviso por e-mail: {e}")

def _pelo_telegram(token, chat_id, mensagem):
    dados = urllib.parse.urlencode({"chat_id": chat_id, "text": mensagem[:4000]}).encode()
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=dados, timeout=15) as resposta:
            return resposta.status == 200
    except Exception as e:  # Nunca mostra o token no log
        print_log(f"Não foi possível mandar o aviso pelo Telegram ({e.__class__.__name__}).")
        return False

def limpar_memoria():
    """Para os testes: esquece os avisos já mandados."""
    with _trava:
        _enviados.clear()
        _ultimos.clear()
