"""API oficial do X (antigo Twitter): publica o post do dia na sua conta, sem robô e sem copiar e colar. O X permite publicar pela API e
cobra por post dos créditos que você compra no console.x.com (em 12/2026, US$ 0,015 por post, ou US$ 0,20 se o post tiver link: por isso
o texto vai com o nome da fonte, sem o link). Login OAuth 2.0 com PKCE, como app de computador ('Native App', sem segredo): você autoriza
na página do X, e o app guarda só o token de renovação, no Gerenciador de Credenciais do Windows. O token de acesso vale 2 horas, e cada
renovação troca também o token de renovação (o antigo para de valer)."""
import base64
import hashlib
import secrets
import threading
import time
import webbrowser
from http.server import HTTPServer
from urllib.parse import quote, urlencode

import requests

from .utils import print_log
import modules.config_manager as config_mgr
import modules.gmail_oauth as gmail_oauth
import modules.profile_manager as profile_mgr

URL_AUTORIZACAO = "https://x.com/i/oauth2/authorize"
URL_TOKEN = "https://api.x.com/2/oauth2/token"
URL_POSTS = "https://api.x.com/2/tweets"
URL_CONSOLE = "https://console.x.com"
ESCOPOS = "tweet.read tweet.write users.read offline.access"  # Sem offline.access o X não dá o token de renovação
PORTA = 8766  # O X só aceita o endereço de retorno cadastrado no app, então a porta é fixa (a 8765 é a do LinkedIn)
ENDERECO_DE_RETORNO = f"http://127.0.0.1:{PORTA}/x"  # No computador, o X pede 127.0.0.1, e não localhost
SERVICO_NO_COFRE = "AutoCandidato X"
TEMPO_MAX_LOGIN_SEG = 300
NAO_CONECTADO = "O X não está conectado. Abra Post do dia > 🔗 Conectar o X."
VENCIDO = "O login do X venceu ou foi tirado. Abra Post do dia > 🔗 Conectar o X e conecte de novo."
SEM_CREDITOS = f"Acabaram os créditos da API do X. Compre mais em {URL_CONSOLE}, em Billing > Credits."

_lock = threading.Lock()  # O token de renovação vale uma vez só: duas renovações ao mesmo tempo derrubariam o login
_acesso = {"token": "", "expira": 0.0}


class ErroX(Exception):
    pass


class LoginRecusado(ErroX):
    """O X respondeu que o código ou o token de renovação não vale mais (não foi falta de internet)."""


def _cofre():
    return profile_mgr.keyring

def _renovacao():
    if not _cofre():
        return None
    try:
        return _cofre().get_password(SERVICO_NO_COFRE, "renovacao")
    except Exception:
        return None

def conectado():
    return bool(_renovacao())

def cliente():
    return (config_mgr.get_config().get("x_client_id") or "").strip()

def _guardar(tokens):
    if tokens.get("refresh_token"):
        _cofre().set_password(SERVICO_NO_COFRE, "renovacao", tokens["refresh_token"])
    _acesso.update(token=tokens["access_token"], expira=time.time() + int(tokens.get("expires_in") or 7200))

def _esquecer():
    if _renovacao():
        _cofre().delete_password(SERVICO_NO_COFRE, "renovacao")
    _acesso.update(token="", expira=0.0)

def _pedir_token(dados):
    try:
        resposta = requests.post(URL_TOKEN, data=dados, timeout=30)
    except requests.RequestException as e:
        raise ErroX(f"Sem resposta do X ({e.__class__.__name__}).") from e
    try:
        corpo = resposta.json()
    except ValueError:
        corpo = {}
    if resposta.status_code == 200 and corpo.get("access_token"):
        return corpo
    motivo = str(corpo.get("error_description") or corpo.get("error") or f"erro {resposta.status_code}")
    if "authorization header" in motivo.lower():  # App criado como 'Web App': o X pede um segredo, que o app de computador não usa
        motivo = "o app do X precisa ser do tipo 'Native App' (troque em User authentication settings, no console.x.com)"
    raise (LoginRecusado if resposta.status_code in (400, 401) else ErroX)(f"O X recusou o login ({motivo}).")

def conectar(abrir=webbrowser.open, tempo_max=TEMPO_MAX_LOGIN_SEG):
    """Abre a página do X no navegador. Você entra e autoriza lá (o app não vê a sua senha); o app recebe a autorização numa porta local e
    guarda o token de renovação no cofre do Windows."""
    if not _cofre():
        raise ErroX("O cofre de senhas do Windows não está disponível: não dá para guardar o login com segurança.")
    id_do_cliente = cliente()
    if not id_do_cliente:
        raise ErroX("Cole o Client ID do seu app do X e clique em Conectar. Os passos estão na janela 🔗 Conectar o X, no Post do dia.")
    verificador = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    estado = secrets.token_urlsafe(16)
    try:
        servidor = HTTPServer(("127.0.0.1", PORTA), gmail_oauth._Receptor)
    except OSError as e:
        raise ErroX(f"A porta {PORTA} está em uso. Feche o programa que a usa e tente de novo.") from e
    servidor.timeout, servidor.resposta = 1, None
    try:
        abrir(URL_AUTORIZACAO + "?" + urlencode({"response_type": "code", "client_id": id_do_cliente, "redirect_uri": ENDERECO_DE_RETORNO,
                                                 "scope": ESCOPOS, "state": estado, "code_challenge": desafio, "code_challenge_method": "S256"},
                                                quote_via=quote))  # Escopos separados por %20, como o X pede
        limite = time.monotonic() + tempo_max
        while servidor.resposta is None and time.monotonic() < limite:
            servidor.handle_request()
    finally:
        servidor.server_close()
    resposta = servidor.resposta
    if not resposta:
        raise ErroX("O tempo para autorizar no navegador acabou.")
    if resposta.get("state") != estado or not resposta.get("code"):
        raise ErroX(f"O X não autorizou ({resposta.get('error_description') or resposta.get('error') or 'resposta inválida'}).")
    with _lock:  # O código de autorização vale só 30 segundos: a troca vem logo em seguida
        tokens = _pedir_token({"code": resposta["code"], "grant_type": "authorization_code", "client_id": id_do_cliente,
                               "redirect_uri": ENDERECO_DE_RETORNO, "code_verifier": verificador})
        if not tokens.get("refresh_token"):
            raise ErroX("O X não devolveu o token de renovação. Conecte de novo e permita o acesso.")
        _guardar(tokens)
    print_log("X: API oficial conectada.")

def desconectar():
    """Apaga o login deste computador. Para tirar a autorização de vez: no X, Configurações > Segurança e acesso à conta > Apps e sessões."""
    with _lock:
        _esquecer()
    print_log("X: API oficial desconectada.")

def _token_de_acesso():
    with _lock:
        if _acesso["token"] and time.time() < _acesso["expira"] - 60:
            return _acesso["token"]
        renovacao = _renovacao()
        if not renovacao:
            raise ErroX(NAO_CONECTADO)
        try:
            tokens = _pedir_token({"refresh_token": renovacao, "grant_type": "refresh_token", "client_id": cliente()})
        except LoginRecusado as e:  # O token de renovação venceu (dura uns 6 meses) ou você tirou a autorização no X
            _esquecer()
            raise ErroX(VENCIDO) from e
        _guardar(tokens)
        return tokens["access_token"]

def _explicar(resposta):
    try:
        corpo = resposta.json()
    except ValueError:
        corpo = {}
    detalhe = str(corpo.get("detail") or corpo.get("title") or "").strip() if isinstance(corpo, dict) else ""
    if "duplicate" in detalhe.lower():
        return "O X recusou porque este texto já foi publicado na sua conta."
    if resposta.status_code == 402 or "credit" in detalhe.lower():
        return SEM_CREDITOS
    if resposta.status_code == 401:
        return VENCIDO
    if resposta.status_code == 429:
        return "O X recusou por limite de publicações. Tente de novo mais tarde."
    return f"O X recusou a publicação (erro {resposta.status_code}{': ' + detalhe[:150] if detalhe else ''})."

def publicar(texto):
    """Publica na sua conta e retorna o id do post. Quem chama é a tela do post, depois do seu clique, ou o post_automatico, se você ligou a
    chave do X. Erro de rede não tenta de novo: o post pode ter saído."""
    token = _token_de_acesso()
    try:
        resposta = requests.post(URL_POSTS, json={"text": texto}, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    except requests.RequestException as e:
        raise ErroX(f"Sem resposta do X ({e.__class__.__name__}). Confira no seu perfil se o post saiu antes de tentar de novo.") from e
    if resposta.status_code == 201:
        try:
            id_do_post = str(resposta.json()["data"]["id"])
        except (ValueError, KeyError, TypeError):
            id_do_post = ""
        print_log("X: post publicado pela API oficial.")
        return id_do_post
    if resposta.status_code == 401:
        _acesso.update(token="", expira=0.0)  # A próxima tentativa renova o token
    raise ErroX(_explicar(resposta))
