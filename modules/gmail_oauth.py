"""Login do Gmail pelo Google (OAuth 2.0), sem senha de app: a pessoa clica em Entrar com o Google e permite o acesso. Sem conectar, vale
a senha de app. Usa o fluxo de aplicativo de computador com PKCE e guarda só o token de renovação, no Gerenciador de Credenciais do Windows.
O cliente OAuth vem com o programa instalado (cliente_google.json) ou das Configurações."""
import base64
import hashlib
import json
import secrets
import smtplib
import threading
import time
import webbrowser
from email.message import EmailMessage
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse
import mimetypes
import os

import requests

from .utils import print_log
import modules.config_manager as config_mgr
import modules.profile_manager as profile_mgr

ESCOPO = "https://mail.google.com/"  # O único escopo que vale para SMTP e IMAP
URL_AUTORIZACAO = "https://accounts.google.com/o/oauth2/v2/auth"
URL_TOKEN = "https://oauth2.googleapis.com/token"
URL_REVOGAR = "https://oauth2.googleapis.com/revoke"
SERVICO_NO_COFRE = "AutoCandidato Gmail OAuth"
ARQUIVO_DO_CLIENTE = "cliente_google.json"  # Na pasta do programa; o scripts/gerar_instalador.py põe lá (nunca vai para o repositório)
TEMPO_MAX_LOGIN_SEG = 300

_tokens = {}  # usuario: (token de acesso, quando expira)
_lock = threading.Lock()


class ErroOAuth(Exception):
    pass


def _cofre():
    return profile_mgr.keyring

def _token_de_renovacao(usuario):
    if not (_cofre() and usuario):
        return None
    try:
        return _cofre().get_password(SERVICO_NO_COFRE, usuario)
    except Exception:
        return None

def conectado(usuario):
    return bool(_token_de_renovacao(usuario))

def _cliente_embutido():
    """(id, segredo) do cliente que vem com o programa instalado, no formato que o Google Cloud baixa. É um cliente de 'App para computador':
    o Google não trata esse segredo como sigiloso, mas ele fica fora do repositório."""
    try:
        with open(ARQUIVO_DO_CLIENTE, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except (OSError, ValueError):
        return "", ""
    dados = (dados.get("installed") or dados) if isinstance(dados, dict) else {}
    return (dados.get("client_id") or "").strip(), (dados.get("client_secret") or "").strip()

def _credenciais():
    """As Configurações valem primeiro (quem gera o próprio instalador); senão, o cliente que veio com o programa."""
    cfg = config_mgr.get_config()
    cliente, segredo = (cfg.get("gmail_oauth_client_id") or "").strip(), (cfg.get("gmail_oauth_client_secret") or "").strip()
    if not cliente:
        cliente, segredo = _cliente_embutido()
    if not cliente:
        raise ErroOAuth("Este programa não veio com o login do Google, e o ID do cliente OAuth não está nas Configurações. Use a senha de "
                        "app: o botão 'Como criar a senha de app', na página Perfis, mostra os passos.")
    return cliente, segredo

def disponivel():
    """Dá para entrar com o Google: o cliente veio com o programa ou está nas Configurações."""
    try:
        return bool(_credenciais()[0])
    except ErroOAuth:
        return False

def _pedir_token(dados):
    try:
        resposta = requests.post(URL_TOKEN, data=dados, timeout=30)
    except requests.RequestException as e:
        raise ErroOAuth(f"Sem conexão com o Google ({e.__class__.__name__}).") from e
    corpo = resposta.json() if "json" in resposta.headers.get("Content-Type", "json") else {}
    if resposta.status_code != 200:
        raise ErroOAuth(f"O Google recusou o pedido ({corpo.get('error') or resposta.status_code}).")
    return corpo


class _Receptor(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.resposta = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write("<h2>Pronto. Pode fechar esta aba e voltar para o AutoCandidato.</h2>".encode("utf-8"))

    def log_message(self, *args):
        pass  # Nada de código de autorização no log


def conectar(usuario, abrir=webbrowser.open, tempo_max=TEMPO_MAX_LOGIN_SEG):
    """Abre a tela do Google no navegador, recebe a autorização numa porta local e guarda o token no cofre do Windows."""
    if not _cofre():
        raise ErroOAuth("O cofre de senhas do Windows não está disponível: não dá para guardar o login com segurança.")
    cliente, segredo = _credenciais()
    verificador = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    estado = secrets.token_urlsafe(16)
    servidor = HTTPServer(("127.0.0.1", 0), _Receptor)
    servidor.timeout, servidor.resposta = 1, None
    retorno = f"http://127.0.0.1:{servidor.server_port}"
    try:
        abrir(URL_AUTORIZACAO + "?" + urlencode({
            "client_id": cliente, "redirect_uri": retorno, "response_type": "code", "scope": ESCOPO, "access_type": "offline", "prompt": "consent",
            "code_challenge": desafio, "code_challenge_method": "S256", "state": estado, "login_hint": usuario}))
        limite = time.monotonic() + tempo_max
        while servidor.resposta is None and time.monotonic() < limite:
            servidor.handle_request()
    finally:
        servidor.server_close()
    resposta = servidor.resposta
    if not resposta:
        raise ErroOAuth("O tempo para autorizar no navegador acabou.")
    if resposta.get("state") != estado or not resposta.get("code"):
        raise ErroOAuth(f"O Google não autorizou ({resposta.get('error') or 'resposta inválida'}).")
    tokens = _pedir_token({"client_id": cliente, "client_secret": segredo, "code": resposta["code"], "code_verifier": verificador,
                           "grant_type": "authorization_code", "redirect_uri": retorno})
    if not tokens.get("refresh_token"):
        raise ErroOAuth("O Google não devolveu o token de renovação. Remova o acesso do app na sua conta Google e conecte de novo.")
    _cofre().set_password(SERVICO_NO_COFRE, usuario, tokens["refresh_token"])
    print_log(f"Gmail conectado pelo Google para {usuario}.")

def token_de_acesso(usuario):
    """Token de acesso válido, renovado quando precisa."""
    with _lock:
        token, expira = _tokens.get(usuario, (None, 0))
        if token and time.time() < expira - 60:
            return token
        renovacao = _token_de_renovacao(usuario)
        if not renovacao:
            raise ErroOAuth("Gmail não conectado.")
        cliente, segredo = _credenciais()
        tokens = _pedir_token({"client_id": cliente, "client_secret": segredo, "refresh_token": renovacao, "grant_type": "refresh_token"})
        _tokens[usuario] = (tokens["access_token"], time.time() + int(tokens.get("expires_in", 3000)))
        return tokens["access_token"]

def desconectar(usuario):
    """Apaga o token do cofre e avisa o Google. Volta a valer a senha de app."""
    renovacao = _token_de_renovacao(usuario)
    if not renovacao:
        return
    _tokens.pop(usuario, None)
    _cofre().delete_password(SERVICO_NO_COFRE, usuario)
    try:
        requests.post(URL_REVOGAR, data={"token": renovacao}, timeout=15)
    except requests.RequestException:
        pass  # O token local já foi apagado; dá para revogar depois na conta Google
    print_log(f"Gmail desconectado para {usuario}.")

def texto_xoauth2(usuario):
    return f"user={usuario}\x01auth=Bearer {token_de_acesso(usuario)}\x01\x01"

def entrar_no_imap(imap, usuario):
    imap.authenticate("XOAUTH2", lambda _: texto_xoauth2(usuario).encode("ascii"))


class SmtpOAuth:
    """Envia pelo SMTP do Gmail com o token do Google. Tem a mesma função send() usada com o yagmail."""
    def __init__(self, usuario, conexao=smtplib.SMTP_SSL):
        self.usuario, self.conexao = usuario, conexao

    def _mensagem(self, to, subject, contents, attachments, headers, message_id):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"], msg["Date"] = self.usuario, to, subject, formatdate(localtime=True)
        if message_id:
            msg["Message-ID"] = message_id
        for nome, valor in (headers or {}).items():
            msg[nome] = valor
        msg.set_content(contents)
        if attachments:
            tipo = (mimetypes.guess_type(attachments)[0] or "application/octet-stream").split("/")
            with open(attachments, "rb") as arquivo:
                msg.add_attachment(arquivo.read(), maintype=tipo[0], subtype=tipo[1], filename=os.path.basename(attachments))
        return msg

    def send(self, to, subject, contents, attachments=None, headers=None, message_id=None):
        msg = self._mensagem(to, subject, contents, attachments, headers, message_id)
        credencial = base64.b64encode(texto_xoauth2(self.usuario).encode("ascii")).decode("ascii")
        with self.conexao("smtp.gmail.com", 465, timeout=60) as servidor:
            servidor.ehlo()
            codigo, resposta = servidor.docmd("AUTH", f"XOAUTH2 {credencial}")
            if codigo != 235:
                raise smtplib.SMTPAuthenticationError(codigo, resposta)
            servidor.send_message(msg)
        return {}
