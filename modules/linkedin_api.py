"""API oficial do LinkedIn (opcional): publica o post no seu perfil, sem copiar e colar, quando você clica em Publicar. Este módulo não tem agenda: os Termos da API proíbem automatizar
postagens (seção 3.1, item 26), e quem decide isso é a chave do post_automatico, desligada por padrão. O token dura 60 dias, e o LinkedIn não dá renovação automática a apps comuns: perto de vencer, o app pede para conectar de novo."""
import re
import secrets
import time
import webbrowser
from datetime import date, datetime, timedelta
from http.server import HTTPServer
from urllib.parse import urlencode

import requests

from .utils import print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.gmail_oauth as gmail_oauth
import modules.profile_manager as profile_mgr

URL_AUTORIZACAO = "https://www.linkedin.com/oauth/v2/authorization"
URL_TOKEN = "https://www.linkedin.com/oauth/v2/accessToken"
URL_PERFIL = "https://api.linkedin.com/v2/userinfo"
URL_POSTS = "https://api.linkedin.com/rest/posts"
ESCOPOS = "openid profile w_member_social"
PORTA = 8765  # O LinkedIn só aceita o endereço de retorno cadastrado no seu app, então a porta é fixa
ENDERECO_DE_RETORNO = f"http://localhost:{PORTA}/callback"
SERVICO_NO_COFRE = "AutoCandidato LinkedIn"
META_EXPIRA, META_AUTOR, META_VERSAO = "linkedin_api_expira", "linkedin_api_autor", "linkedin_api_versao"
TEMPO_MAX_LOGIN_SEG = 300
DIAS_PARA_AVISAR = 7
MESES_DE_VERSOES = 12  # O LinkedIn aposenta cada versão da API em cerca de um ano
_RESERVADO = re.compile(r"([\\|{}@\[\]()<>#*_~])")
_HASHTAG = re.compile(r"(?<![\w#/\\])(#[^\W_]+)")
EXPLICACOES = {401: "O login do LinkedIn venceu. Clique em Conectar de novo.",
               403: "O LinkedIn negou a publicação. Confira se o produto 'Share on LinkedIn' está no seu app, na aba Products.",
               429: "Limite de publicações do LinkedIn atingido por hoje. Tente amanhã."}


class ErroLinkedIn(Exception):
    pass


def escapar(texto):
    """O campo do post usa o formato 'little': caractere reservado sem a barra corta ou quebra o texto. A hashtag de verdade continua valendo."""
    pedacos = _HASHTAG.split(texto)
    return "".join(p if i % 2 else _RESERVADO.sub(r"\\\1", p) for i, p in enumerate(pedacos))

def _cofre():
    return profile_mgr.keyring

def _token():
    if not _cofre():
        return None
    try:
        return _cofre().get_password(SERVICO_NO_COFRE, "token")
    except Exception:
        return None

def validade():
    """Quando o login vence (datetime), ou None se não há login."""
    texto = cand_db.meta_obter(META_EXPIRA)
    return datetime.fromisoformat(texto) if texto and _token() else None

def conectado(momento=None):
    vence = validade()
    return bool(vence and vence > (momento or datetime.now()))

def dias_restantes(momento=None):
    vence = validade()
    return (vence - (momento or datetime.now())).days if vence else None

def configurado():
    cfg = config_mgr.get_config()
    return bool((cfg.get("linkedin_client_id") or "").strip() and (cfg.get("linkedin_client_secret") or "").strip())

def _trocar_codigo(codigo, cliente, segredo):
    try:
        resposta = requests.post(URL_TOKEN, data={"grant_type": "authorization_code", "code": codigo, "client_id": cliente, "client_secret": segredo,
                                                  "redirect_uri": ENDERECO_DE_RETORNO}, timeout=30)
        corpo = resposta.json()
    except (requests.RequestException, ValueError) as e:
        raise ErroLinkedIn(f"Sem resposta do LinkedIn ({e.__class__.__name__}).") from e
    if resposta.status_code != 200 or not corpo.get("access_token"):
        raise ErroLinkedIn(f"O LinkedIn recusou a autorização ({corpo.get('error_description') or corpo.get('error') or resposta.status_code}).")
    return corpo

def _autor(token):
    try:
        resposta = requests.get(URL_PERFIL, headers={"Authorization": f"Bearer {token}"}, timeout=30)
        return f"urn:li:person:{resposta.json()['sub']}"
    except (requests.RequestException, ValueError, KeyError) as e:
        raise ErroLinkedIn("Não consegui ler o seu perfil. Confira se o produto 'Sign In with LinkedIn using OpenID Connect' está no seu app.") from e

def conectar(abrir=webbrowser.open, tempo_max=TEMPO_MAX_LOGIN_SEG):
    """Abre a tela do LinkedIn no navegador. Você faz o login e autoriza lá; o app recebe a autorização numa porta local e guarda o token no cofre do Windows."""
    if not _cofre():
        raise ErroLinkedIn("O cofre de senhas do Windows não está disponível: não dá para guardar o login com segurança.")
    if not configurado():
        raise ErroLinkedIn("Preencha o Client ID e o Client Secret em Configurações > LinkedIn.")
    cfg = config_mgr.get_config()
    cliente, segredo = cfg["linkedin_client_id"].strip(), cfg["linkedin_client_secret"].strip()
    estado = secrets.token_urlsafe(16)
    try:
        servidor = HTTPServer(("127.0.0.1", PORTA), gmail_oauth._Receptor)
    except OSError as e:
        raise ErroLinkedIn(f"A porta {PORTA} está em uso. Feche o programa que a usa e tente de novo.") from e
    servidor.timeout, servidor.resposta = 1, None
    try:
        abrir(URL_AUTORIZACAO + "?" + urlencode({"response_type": "code", "client_id": cliente, "redirect_uri": ENDERECO_DE_RETORNO, "state": estado, "scope": ESCOPOS}))
        limite = time.monotonic() + tempo_max
        while servidor.resposta is None and time.monotonic() < limite:
            servidor.handle_request()
    finally:
        servidor.server_close()
    resposta = servidor.resposta
    if not resposta:
        raise ErroLinkedIn("O tempo para autorizar no navegador acabou.")
    if resposta.get("state") != estado or not resposta.get("code"):
        raise ErroLinkedIn(f"O LinkedIn não autorizou ({resposta.get('error_description') or resposta.get('error') or 'resposta inválida'}).")
    tokens = _trocar_codigo(resposta["code"], cliente, segredo)
    autor = _autor(tokens["access_token"])
    _cofre().set_password(SERVICO_NO_COFRE, "token", tokens["access_token"])
    cand_db.meta_salvar(META_AUTOR, autor)
    cand_db.meta_salvar(META_EXPIRA, (datetime.now() + timedelta(seconds=int(tokens.get("expires_in", 0)))).isoformat(timespec="seconds"))
    print_log("LinkedIn: API oficial conectada.")

def desconectar():
    """Apaga o login deste computador. Para tirar a autorização de vez: LinkedIn > Configurações > Dados > Serviços permitidos."""
    if _token():
        _cofre().delete_password(SERVICO_NO_COFRE, "token")
    cand_db.meta_salvar(META_EXPIRA, "")
    print_log("LinkedIn: API oficial desconectada.")

def _versoes(hoje=None):
    """A versão que já funcionou e os últimos meses: o LinkedIn não lança versão todo mês, e cada uma é aposentada depois de um ano."""
    hoje = hoje or date.today()
    meses = [(hoje.year * 12 + hoje.month - 1 - n) for n in range(1, MESES_DE_VERSOES)]
    salva = cand_db.meta_obter(META_VERSAO)
    return list(dict.fromkeys(([salva] if salva else []) + [f"{m // 12}{m % 12 + 1:02d}" for m in meses]))

def _versao_recusada(resposta):
    return resposta.status_code in (400, 426) and "version" in resposta.text.lower()

def _explicar(resposta):
    if resposta.status_code in EXPLICACOES:
        return EXPLICACOES[resposta.status_code]
    if "duplicate" in resposta.text.lower():
        return "O LinkedIn recusou porque este texto já foi publicado."
    return f"O LinkedIn recusou a publicação (erro {resposta.status_code})."

def publicar(texto):
    """Publica no seu perfil e retorna o id do post. Quem chama é a tela do post, depois do seu clique, ou o post_automatico, se você ligou a chave. Erro de rede não tenta de novo: o post pode ter saído."""
    token, autor = _token(), cand_db.meta_obter(META_AUTOR)
    if not (conectado() and token and autor):
        raise ErroLinkedIn(EXPLICACOES[401])
    corpo = {"author": autor, "commentary": escapar(texto), "visibility": "PUBLIC", "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False,
             "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []}}
    for versao in _versoes():
        cabecalhos = {"Authorization": f"Bearer {token}", "X-Restli-Protocol-Version": "2.0.0", "Linkedin-Version": versao, "Content-Type": "application/json"}
        try:
            resposta = requests.post(URL_POSTS, json=corpo, headers=cabecalhos, timeout=30)
        except requests.RequestException as e:
            raise ErroLinkedIn(f"Sem resposta do LinkedIn ({e.__class__.__name__}). Confira no seu perfil se o post saiu antes de tentar de novo.") from e
        if resposta.status_code == 201:
            cand_db.meta_salvar(META_VERSAO, versao)
            print_log("LinkedIn: post publicado pela API oficial.")
            return resposta.headers.get("x-restli-id", "")
        if not _versao_recusada(resposta):
            raise ErroLinkedIn(_explicar(resposta))
    raise ErroLinkedIn("O LinkedIn não aceitou nenhuma versão da API. Use Copiar e abrir o LinkedIn.")
