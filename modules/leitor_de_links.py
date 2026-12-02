"""Lê a página pública de um link de vaga (Gupy, Indeed, LinkedIn...) para a vaga entrar na tabela com cargo, empresa e descrição.
Nunca faz login nem preenche nada. Se o site não deixar ler, a vaga continua como tarefa, só com o link."""
import html
import ipaddress
import json
import re
from urllib.parse import urlparse

import requests

from .utils import linha_unica, print_log

TEMPO_MAXIMO_SEG = 15
TAMANHO_MAXIMO = 2_000_000
TAMANHO_DO_PEDACO = 65_536
LIMITE_DA_DESCRICAO = 6000
CABECALHOS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
              "Accept-Language": "pt-BR,pt;q=0.9"}
_JSON_LD = re.compile(r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')
_SEM_TEXTO = re.compile(r"(?is)<(script|style|noscript|svg|head)\b.*?</\1>")
_FIM_DE_BLOCO = re.compile(r"(?i)</(p|div|li|h[1-6]|tr|section)>|<br\s*/?>")


def link_seguro(link):
    """Só http(s) para sites de verdade: um link recebido por mensagem não pode fazer o app abrir algo do seu computador."""
    partes = urlparse(link or "")
    host = (partes.hostname or "").lower()
    if partes.scheme not in ("http", "https") or not host or host == "localhost" or host.endswith(".local"):
        return False
    try:
        endereco = ipaddress.ip_address(host)
    except ValueError:
        return True
    return endereco.is_global

def _texto_de_html(trecho):
    sem_blocos = _FIM_DE_BLOCO.sub("\n", _SEM_TEXTO.sub(" ", trecho or ""))
    texto = html.unescape(re.sub(r"<[^>]+>", " ", sem_blocos))
    return "\n".join(l for l in (linha_unica(linha) for linha in texto.splitlines()) if l)

def _meta(pagina, nome):
    for padrao in (rf'<meta[^>]+(?:property|name)=["\']{nome}["\'][^>]+content=["\']([^"\']*)["\']',
                   rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:property|name)=["\']{nome}["\']'):
        achado = re.search(padrao, pagina, re.I)
        if achado:
            return html.unescape(achado.group(1)).strip()
    return ""

def _anuncios_em_json(pagina):
    """Os blocos JobPosting da página: é o formato que os sites de vagas usam para aparecer no Google."""
    for bloco in _JSON_LD.findall(pagina):
        try:
            dados = json.loads(bloco.strip())
        except ValueError:
            continue
        for item in dados if isinstance(dados, list) else dados.get("@graph", [dados]) if isinstance(dados, dict) else []:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                yield item

def _local(anuncio):
    lugares = anuncio.get("jobLocation")
    lugar = (lugares[0] if lugares else {}) if isinstance(lugares, list) else (lugares or {})
    endereco = lugar.get("address", {}) if isinstance(lugar, dict) else {}
    if isinstance(endereco, str):
        return endereco
    return ", ".join(p for p in (endereco.get("addressLocality"), endereco.get("addressRegion")) if p)

def ler_pagina(pagina):
    """{cargo, empresa, local, descricao} a partir do HTML, ou None se não houver um anúncio reconhecível."""
    for anuncio in _anuncios_em_json(pagina):
        empresa = anuncio.get("hiringOrganization") or {}
        return {"cargo": linha_unica(html.unescape(anuncio.get("title") or "")),
                "empresa": linha_unica(empresa.get("name", "") if isinstance(empresa, dict) else str(empresa)),
                "local": linha_unica(_local(anuncio)), "descricao": _texto_de_html(html.unescape(str(anuncio.get("description") or "")))[:LIMITE_DA_DESCRICAO],
                "publicada": str(anuncio.get("datePosted") or "")[:10], "prazo": str(anuncio.get("validThrough") or "")[:10]}
    titulo = _meta(pagina, "og:title")
    if not titulo:
        achado = re.search(r"(?is)<title[^>]*>(.*?)</title>", pagina)
        titulo = linha_unica(html.unescape(achado.group(1))) if achado else ""
    corpo = _texto_de_html(pagina)
    descricao = corpo if len(corpo) > 200 else _meta(pagina, "og:description") or corpo
    if not titulo or len(descricao) < 40:
        return None
    return {"cargo": re.sub(r"(?i)\s*\|\s*linkedin\s*$", "", titulo), "empresa": "", "local": "", "descricao": descricao[:LIMITE_DA_DESCRICAO],
            "publicada": "", "prazo": ""}

# Site que recusa o app (403: proibido; 429: pedidos demais) fica um tempo sem ser lido: em 09/11/2026 o Vagas.com, o Empregos.com e o
# Tecnoblog recusavam a cada leitura (a cada 3 horas), e tentar de novo só enchia o log
_RECUSAS = {}  # site -> quando recusou
HORAS_DEPOIS_DE_RECUSA = 24

CHAVE_RECUSA = "site_recusou:"  # No banco: a recusa vale também depois de reabrir o app (antes, cada abertura lia o site de novo)

def _recusa_de(site):
    """Quando o site recusou o app (da memória ou do banco), ou None."""
    from datetime import datetime  # Import local: só a espera depois da recusa usa
    if site in _RECUSAS:
        return _RECUSAS[site]
    try:
        import modules.candidaturas as cand_db  # Import local: o leitor de links funciona sem o banco
        guardada = cand_db.meta_obter(CHAVE_RECUSA + site)
        _RECUSAS[site] = datetime.fromisoformat(guardada) if guardada else None
    except Exception:
        _RECUSAS[site] = None
    return _RECUSAS[site]

def _guardar_recusa(site, quando):
    _RECUSAS[site] = quando
    try:
        import modules.candidaturas as cand_db  # Import local: o leitor de links funciona sem o banco
        cand_db.meta_salvar(CHAVE_RECUSA + site, quando.isoformat(timespec="seconds") if quando else "")
    except Exception:
        pass  # Sem o banco, a recusa fica só na memória

def site_recusando(link, agora=None):
    """True se o site do link recusou o app há menos de HORAS_DEPOIS_DE_RECUSA."""
    from datetime import datetime, timedelta  # Import local: só a espera depois da recusa usa
    recusa = _recusa_de((urlparse(link or "").hostname or "").lower())
    return bool(recusa) and (agora or datetime.now()) - recusa < timedelta(hours=HORAS_DEPOIS_DE_RECUSA)

def baixar(link):
    """(texto da página, endereço final, tipo do conteúdo), ou None se não der para ler."""
    from datetime import datetime  # Import local: só a espera depois da recusa usa
    site = (urlparse(link or "").hostname or "").lower()
    if site_recusando(link):
        return None  # Recusou há pouco: só tenta de novo depois da espera
    baixado = baixar_com_codigo(link)
    if not baixado:
        return None
    if baixado[0] != 200:
        if baixado[0] in (403, 429):
            _guardar_recusa(site, datetime.now())
            print_log(f"Não consegui ler {site} (resposta {baixado[0]}: o site está recusando o app). Tento de novo daqui a {HORAS_DEPOIS_DE_RECUSA} horas.")
        else:
            print_log(f"Não consegui ler {site} (resposta {baixado[0]}).")
        return None
    if _recusa_de(site):
        _guardar_recusa(site, None)  # Voltou a responder: a recusa guardada sai
    return baixado[1:]

def baixar_com_codigo(link):
    """(código da resposta, texto da página, endereço final, tipo do conteúdo), ou None se não houve resposta (sem internet, site fora do ar)."""
    if not link_seguro(link):
        return None
    try:
        with requests.get(link, headers=CABECALHOS, timeout=TEMPO_MAXIMO_SEG, stream=True) as resposta:
            if resposta.status_code != 200:
                return resposta.status_code, "", resposta.url, resposta.headers.get("Content-Type", "html")
            conteudo = bytearray()
            for pedaco in resposta.iter_content(TAMANHO_DO_PEDACO):
                conteudo += pedaco
                if len(conteudo) >= TAMANHO_MAXIMO:
                    break
            return 200, conteudo.decode(resposta.encoding or "utf-8", "replace"), resposta.url, resposta.headers.get("Content-Type", "html")
    except requests.RequestException as e:
        print_log(f"Não consegui ler {urlparse(link).hostname} ({e.__class__.__name__}).")
        return None

def ler_link(link):
    """Baixa a página do link. Retorna {cargo, empresa, local, descricao, publicada, prazo, link (o endereço final)} ou None."""
    baixado = baixar(link)
    if not baixado or "html" not in baixado[2]:
        return None
    pagina, final, _ = baixado
    dados = ler_pagina(pagina)
    return {**dados, "link": final} if dados and link_seguro(final) else None
