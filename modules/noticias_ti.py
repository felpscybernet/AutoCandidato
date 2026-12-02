"""Notícias de TI para o post do dia: lê os feeds RSS dos sites de tecnologia e separa o que interessa a quem trabalha na área,
deixando de fora promoção, jogo, filme e assunto delicado. Do site só vêm o título e o resumo que ele mesmo publica no feed."""
import re
import xml.etree.ElementTree as ET
from datetime import date

from .utils import contem_palavra, linha_unica, print_log, remover_acentos
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.fontes_de_vagas as fontes
import modules.leitor_de_links as leitor

IDADE_MAXIMA_DIAS = 3
LIMITE_DO_RESUMO = 700
RESUMO_MINIMO = 80  # Com menos que isso a IA não tem fato para contar
DIAS_SEM_REPETIR_TEMA = 2
NOME_DOS_SITES = {"tecnoblog.net": "Tecnoblog", "canaltech.com.br": "Canaltech", "olhardigital.com.br": "Olhar Digital", "convergenciadigital.com.br": "Convergência Digital",
                  "cisoadvisor.com.br": "CISO Advisor", "itforum.com.br": "IT Forum", "tiinside.com.br": "TI Inside", "mobiletime.com.br": "Mobile Time",
                  "infomoney.com.br": "InfoMoney", "folha.uol.com.br": "Folha", "estadao.com.br": "TecMundo"}
# Sites feitos para quem trabalha com TI: o assunto já é da área
SITES_DA_AREA = ("convergenciadigital.com.br", "itforum.com.br", "tiinside.com.br")
_TEXTO_DE_OPINIAO = re.compile(r"(?i)\bespecial\b|\bpatrocinad|\bpublieditorial\b|^\W*[\"“]")  # Carta de executivo e entrevista não trazem fato para comentar
TEMAS = {"Inteligência artificial": ("inteligencia artificial", "ia", "ias", "chatgpt", "openai", "gemini", "anthropic", "copilot", "agentes", "agentica", "llm", "machine learning", "deepfake"),
         "Segurança digital": ("ciberseguranca", "seguranca digital", "ciberataque", "vazamento", "ransomware", "phishing", "ataque hacker", "hackers", "hacker", "malware", "lgpd", "privacidade", "fraude"),
         "Programação": ("programacao", "programador", "programadores", "desenvolvedor", "desenvolvedores", "python", "javascript", "java", "open source", "codigo aberto", "github", "software"),
         "Dados e nuvem": ("dados", "nuvem", "cloud", "data center", "aws", "azure", "banco de dados", "infraestrutura"),
         "Carreira em TI": ("profissionais de ti", "mercado de ti", "carreira", "empregos", "contratacoes", "demissoes", "capacitacao", "qualificacao", "talentos"),
         "Tecnologia no Brasil": ("transformacao digital", "pix", "gov.br", "governo digital", "anatel", "startup", "startups", "5g", "automacao")}


def _sem_redirecionamento(link):
    """A Folha põe o endereço verdadeiro depois de um asterisco."""
    return link.rsplit("*", 1)[-1] if "*https://" in link else link

def _nome_do_site(link):
    dominio = cand_db.dominio_do_link(link)
    return next((nome for site, nome in NOME_DOS_SITES.items() if dominio == site or dominio.endswith("." + site)), dominio)

def ler_feed(conteudo):
    """[{titulo, link, resumo, publicada, categorias, fonte}] de um feed RSS ou Atom. Feed com entidades é recusado: elas podem ser usadas para travar quem lê."""
    if "<!ENTITY" in conteudo[:4000]:
        return []
    try:
        raiz = ET.fromstring(conteudo.lstrip("﻿ \r\n\t"))
    except ET.ParseError:
        return []
    noticias = []
    for item in raiz.iter():
        if fontes._nome_do_no(item) not in ("item", "entry"):
            continue
        campos = {fontes._nome_do_no(filho): filho.text or "" for filho in item}
        link = _sem_redirecionamento(fontes._link_do_item(item))
        titulo = linha_unica(leitor._texto_de_html(campos.get("title")))
        if link and titulo:
            resumo = linha_unica(leitor._texto_de_html(campos.get("description") or campos.get("summary") or campos.get("encoded") or ""))
            noticias.append({"titulo": titulo, "link": link, "resumo": resumo[:LIMITE_DO_RESUMO], "fonte": _nome_do_site(link),
                             "publicada": fontes._data_do_item(campos.get("pubdate") or campos.get("published") or campos.get("updated")),
                             "categorias": [(f.text or "").strip() for f in item if fontes._nome_do_no(f) == "category"]})
    return noticias

def buscar(cfg=None):
    """As notícias de todos os feeds configurados. Um site fora do ar não atrapalha os outros."""
    cfg = cfg or config_mgr.get_config()
    robots, noticias = {}, []
    for url in (cfg.get("post_fontes") or "").split():
        if not fontes._permitido(url, robots):
            print_log(f"Post do LinkedIn: o robots.txt de {cand_db.dominio_do_link(url)} não permite ler {url}.")
            continue
        baixado = leitor.baixar(url)
        lidas = ler_feed(baixado[0]) if baixado else []
        if not lidas:
            print_log(f"Post do LinkedIn: não consegui ler as notícias de {cand_db.dominio_do_link(url)}.")
        noticias += lidas
    return noticias

def tema_da_noticia(noticia):
    """(tema, quantas palavras do tema apareceram). O título vale mais que o resumo."""
    titulo = remover_acentos(noticia["titulo"]).lower()
    corpo = remover_acentos(f"{noticia['resumo']} {' '.join(noticia['categorias'])}").lower()
    pontos = {tema: sum(3 * contem_palavra(titulo, p) + contem_palavra(corpo, p) for p in palavras) for tema, palavras in TEMAS.items()}
    tema = max(pontos, key=pontos.get)
    return (tema, pontos[tema]) if pontos[tema] else ("", 0)

def fora(noticia, palavras_fora):
    """A notícia tem assunto que não combina com o seu perfil profissional?"""
    texto = remover_acentos(f"{noticia['titulo']} {' '.join(noticia['categorias'])} {cand_db.dominio_do_link(noticia['link'])}").lower()
    caminho = remover_acentos(noticia["link"]).lower()
    return any(contem_palavra(texto, p) for p in palavras_fora) or any(f"/{p}/" in caminho for p in ("responde", "reviews", "voxel", "entretenimento", "games", "cinema"))

def _idade(noticia, hoje):
    try:
        return (hoje - date.fromisoformat(noticia["publicada"][:10])).days
    except ValueError:
        return None

def pontuar(noticia, hoje, temas_recentes=()):
    """Nota da notícia para o post: None se ela não serve. Quanto mais do tema, mais nova e mais da área, melhor. O tema que acabou de sair perde pontos."""
    idade = _idade(noticia, hoje)
    tema, forca = tema_da_noticia(noticia)
    if idade is None or not 0 <= idade <= IDADE_MAXIMA_DIAS or not tema or len(noticia["resumo"]) < RESUMO_MINIMO:
        return None
    da_area = any(cand_db.dominio_do_link(noticia["link"]).endswith(site) for site in SITES_DA_AREA)
    opiniao = bool(_TEXTO_DE_OPINIAO.search(noticia["titulo"])) or "/artigos/" in noticia["link"]
    return min(forca, 8) + (IDADE_MAXIMA_DIAS - idade) * 2 + 3 * da_area - 6 * (tema in temas_recentes) - 8 * opiniao

def escolher(noticias, usadas, temas_recentes=(), hoje=None, cfg=None):
    """As notícias que servem, da melhor para a pior. `usadas` são os links que já viraram post."""
    cfg = cfg or config_mgr.get_config()
    hoje = hoje or date.today()
    palavras_fora = [p.strip().lower() for p in remover_acentos(cfg.get("post_palavras_fora") or "").split(",") if p.strip()]
    notas = {}
    for noticia in noticias:
        nota = None if noticia["link"] in usadas or fora(noticia, palavras_fora) else pontuar(noticia, hoje, temas_recentes)
        if nota is not None:
            notas.setdefault(noticia["link"], (nota, noticia))  # O mesmo link pode vir em dois feeds
    return [n for _, n in sorted(notas.values(), key=lambda par: -par[0])]
