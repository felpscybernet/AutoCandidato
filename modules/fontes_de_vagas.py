"""Vagas dos sites: as listas públicas de vagas do DF, o portal da Gupy e feeds RSS. O app só lê o que o robots.txt do site permite, sem
login e com pausa entre as páginas. Ele não se candidata nesses sites: a vaga boa vira uma tarefa, e quem se inscreve é você."""
import hashlib
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from itertools import zip_longest
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests

from .utils import FORMATO_DATA_LOG, contem_palavra, converter_data, linha_unica, print_log, remover_acentos
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.filtro_golpe as filtro_golpe
import modules.ia_cliente as ia
import modules.leitor_de_links as leitor
import modules.notificacoes as notificacoes
import modules.prioridade_vagas as prioridade_vagas
import modules.vagas_whatsapp as vagas

PAUSA_ENTRE_PAGINAS_SEG = 2
PAUSA_ENTRE_NOTAS_SEG = 4  # A cota grátis da IA aceita poucas chamadas por minuto
META_ULTIMA_LEITURA = "fontes_ultima_verificacao"
NOME_DOS_SITES = {"gupy.io": "Gupy", "vagas.com.br": "Vagas.com", "catho.com.br": "Catho", "bne.com.br": "BNE", "empregos.com.br": "Empregos.com",
                  "infojobs.com.br": "InfoJobs"}
# Como é o endereço da página de uma vaga em cada site
CAMINHO_DA_VAGA = {"vagas.com.br": r"/vagas/v\d+/", "catho.com.br": r"/vagas/[^/]+/\d+", "bne.com.br": r"/vaga-de-emprego-na-area-[^/]+/[^/]+/\d+",
                   "empregos.com.br": r"/vaga/\d+/", "infojobs.com.br": r"/vaga-de-.+__\d+\.aspx"}
_ANCORA = re.compile(r"""(?is)<a\b([^>]*\bhref=["']([^"']+)["'][^>]*)>(.*?)</a>""")
_TITULO_DA_ANCORA = re.compile(r"""(?i)\btitle=["']([^"']+)["']""")
_ROTULO_SEM_CARGO = re.compile(r"(?i)^(?:mais detalhes|ver (?:a )?vaga|ver mais|saiba mais|candidatar-se)$")
_DADOS_DA_PAGINA = re.compile(r'(?s)<script id="__NEXT_DATA__"[^>]*>(.*?)</script>')
_NO_DF = re.compile(r"(?i)\bDF\b|distrito federal")
# Na lista só há o título: 'Técnico de Suporte l - DF' e 'Auxiliar de Loja' não têm palavra de nenhum tipo de vaga, mas valem a leitura
_CARGO_DE_ENTRADA = re.compile(r"\b(?:auxiliar|assistente|estagi\w+|aprendiz|suporte|hardware)\b")


# --- Leitura das páginas ---
def _permitido(url, robots):
    """O robots.txt do site deixa ler esta página? Sem conseguir saber, a resposta é não."""
    if not leitor.link_seguro(url):
        return False
    partes = urlparse(url)
    raiz = f"{partes.scheme}://{partes.netloc}"
    if raiz not in robots:
        regras = RobotFileParser()
        try:
            resposta = requests.get(f"{raiz}/robots.txt", headers=leitor.CABECALHOS, timeout=leitor.TEMPO_MAXIMO_SEG)
            regras.parse(resposta.text.splitlines() if resposta.status_code == 200 else [])
            regras.disallow_all = resposta.status_code >= 500
        except requests.RequestException:
            regras.disallow_all = True
        robots[raiz] = regras
    return robots[raiz].can_fetch("*", url)

def _site(url):
    """A entrada de NOME_DOS_SITES a que o endereço pertence, ou o próprio domínio."""
    dominio = cand_db.dominio_do_link(url)
    return next((site for site in NOME_DOS_SITES if dominio == site or dominio.endswith("." + site)), dominio)

def _titulo_limpo(texto):
    titulo = linha_unica(html.unescape(texto or ""))
    return re.sub(r"(?i)^vaga\s+de\s+", "", titulo)

def vagas_da_lista(pagina, url):
    """[{cargo, link}] da página de lista de um site conhecido. O cargo pode vir vazio: aí ele sai da página da vaga."""
    site = _site(url)
    caminho = CAMINHO_DA_VAGA.get(site)
    achadas = {}
    for atributos, href, miolo in _ANCORA.findall(pagina) if caminho else ():
        link = urljoin(url, html.unescape(href)).split("?")[0]
        if _site(link) != site or not re.search(caminho, urlparse(link).path):  # O botão de compartilhar leva o endereço da vaga, mas é de outro site
            continue
        texto = leitor._texto_de_html(miolo).replace("\n", " ")
        titulo = _TITULO_DA_ANCORA.search(atributos)
        nome = _titulo_limpo(texto if texto and not _ROTULO_SEM_CARGO.match(texto) else titulo[1] if titulo else "")
        achadas[link] = achadas.get(link) or nome
    return [{"cargo": nome, "link": link} for link, nome in achadas.items()]

def vagas_da_gupy(pagina):
    """As vagas da busca do portal da Gupy, que já vêm completas dentro da página."""
    achado = _DADOS_DA_PAGINA.search(pagina)
    try:
        lista = json.loads(achado[1])["props"]["pageProps"]["initialJobList"]["data"]
    except (TypeError, ValueError, KeyError):
        return []
    return [{"cargo": _titulo_limpo(v.get("name")), "empresa": linha_unica(v.get("careerPageName")), "link": v["jobUrl"],
             "local": ", ".join(p for p in (v.get("city"), v.get("state")) if p), "texto": leitor._texto_de_html(v.get("description")),
             "publicada": (v.get("publishedDate") or "")[:10], "prazo_site": (v.get("applicationDeadline") or "")[:10],
             "remota": v.get("workplaceType") == "remote"} for v in lista if v.get("jobUrl")]

def _nome_do_no(no):
    return no.tag.rsplit("}", 1)[-1].lower()

def _link_do_item(item):
    for filho in item:
        if _nome_do_no(filho) == "link":
            if filho.get("href") and filho.get("rel", "alternate") == "alternate":
                return filho.get("href")
            if (filho.text or "").strip():
                return filho.text.strip()
    return ""

def _data_do_item(texto):
    texto = (texto or "").strip()
    try:
        return parsedate_to_datetime(texto).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return texto[:10] if re.match(r"\d{4}-\d{2}-\d{2}", texto) else ""

def ler_feed(conteudo):
    """Itens de um feed RSS ou Atom, no formato das outras vagas."""
    if "<!ENTITY" in conteudo[:4000]:  # Feed de vagas não precisa disso, e entidades podem ser usadas para travar quem lê
        return []
    try:
        raiz = ET.fromstring(conteudo.lstrip("﻿ \r\n\t"))
    except ET.ParseError:
        return []
    achadas = []
    for item in raiz.iter():
        if _nome_do_no(item) not in ("item", "entry"):
            continue
        campos = {_nome_do_no(filho): filho.text or "" for filho in item}
        link = _link_do_item(item)
        texto = campos.get("encoded") or campos.get("content") or campos.get("description") or campos.get("summary")
        if link:
            achadas.append({"cargo": _titulo_limpo(campos.get("title")), "empresa": linha_unica(campos.get("company") or campos.get("creator")), "link": link,
                            "local": linha_unica(campos.get("location") or campos.get("region")), "texto": leitor._texto_de_html(texto),
                            "publicada": _data_do_item(campos.get("pubdate") or campos.get("published") or campos.get("updated")), "feed": True})
    return achadas

def _vagas_da_fonte(url, robots):
    """As vagas de uma lista ou feed da sua lista de fontes."""
    if not _permitido(url, robots):
        print_log(f"Sites de vagas: o robots.txt de {cand_db.dominio_do_link(url)} não permite ler {url}.")
        return []
    baixado = leitor.baixar(url)
    if not baixado:
        return []
    pagina, final, tipo = baixado
    site = _site(final)
    if "xml" in tipo or pagina.lstrip()[:6].lower() in ("<?xml ", "<rss v", "<feed "):
        achadas = ler_feed(pagina)
    else:
        achadas = vagas_da_gupy(pagina) if site == "gupy.io" else vagas_da_lista(pagina, final)
    if not achadas:
        print_log(f"Sites de vagas: não reconheci as vagas de {url} (o site pode ter mudado).")
    return [{**vaga, "origem": NOME_DOS_SITES.get(site, site)} for vaga in achadas]


# --- O que vale a pena ---
def _chave(vaga):
    return "fonte:" + hashlib.sha1(vaga["link"].encode("utf-8")).hexdigest()

def e_nova(vaga):
    return not (cand_db.mensagem_whatsapp_processada(_chave(vaga)) or cand_db.vaga_recebida_com_link(vaga["link"]))

def _titulo_serve(vaga, cfg):
    """Filtro de graça, antes de abrir a página e de gastar a IA: o tipo de vaga que você procura, e sem as palavras que você tirou."""
    cargo = vaga.get("cargo")
    if not cargo:
        return True
    if any(contem_palavra(cargo, p.strip()) for p in (cfg.get("fontes_palavras_fora") or "").split(",") if p.strip()):
        return False
    return bool(vaga.get("feed") or categorias.classificar(cargo) or _CARGO_DE_ENTRADA.search(remover_acentos(cargo).lower()))

def _como_data(texto):
    try:
        return date.fromisoformat((texto or "")[:10])
    except ValueError:
        return None

def _na_regiao(vaga, cfg):
    local = vaga.get("local") or ""
    if vaga.get("feed") or not local or vaga.get("remota") or _NO_DF.search(local):
        return True
    return bool(prioridade_vagas._regiao({"local": local}, cfg)) or condicoes_vaga.extrair(vaga.get("texto"))["modalidade"] == "Remoto"

def _motivo_para_ficar_de_fora(vaga, cfg):
    hoje = date.today()
    publicada, fim = _como_data(vaga.get("publicada")), _como_data(vaga.get("prazo_site"))
    if publicada and (hoje - publicada).days > int(cfg.get("fontes_idade_max_dias", 30) or 30):
        return "antiga"
    if fim and fim < hoje:
        return "vencida"
    if not _na_regiao(vaga, cfg):
        return "fora da região"
    if not vagas.filtro_palavras(vaga.get("texto") or "")[0] or filtro_golpe.sinais_de_golpe(vaga.get("texto")):
        return "barrada pelos filtros"
    if cand_db.candidatura_parecida(vaga.get("empresa"), vaga.get("cargo")) or cand_db.vaga_ja_na_tabela(vaga.get("empresa"), vaga.get("cargo")):
        return "repetida"
    return ""

def _chave_da_cota():
    return f"fontes_ia:{date.today().isoformat()}"

def _nota(vaga, texto_cv, cfg):
    """(nota, pode continuar). Aqui a IA é só o Gemini, que é grátis, com limite por dia e sem cair no Claude, que é pago. Se ele não
    responder, as vagas que faltam esperam a próxima leitura. Com o Claude como IA principal, a vaga entra sem nota."""
    if ia.provedor() != ia.GEMINI or not ia.ia_configurada() or not texto_cv:
        return None, True
    usadas = int(cand_db.meta_obter(_chave_da_cota(), 0) or 0)
    if usadas >= int(cfg.get("fontes_max_ia_dia", 60) or 0):
        return None, False
    cand_db.meta_salvar(_chave_da_cota(), usadas + 1)
    resultado = curriculo_ia.calcular_compatibilidade(texto_cv, vaga["texto"], [vaga.get("empresa", "")], vaga["categoria"], sem_reserva=True)
    time.sleep(PAUSA_ENTRE_NOTAS_SEG)
    return resultado["nota"], resultado["fonte"] == "ia"


# --- Leitura das fontes ---
def _com_a_pagina(vaga, robots):
    """Abre a página da vaga, se a lista só trouxe o título."""
    if vaga.get("texto") or not _permitido(vaga["link"], robots):
        return vaga
    completa = vagas.completar_pelo_link(vaga)
    time.sleep(PAUSA_ENTRE_PAGINAS_SEG)
    return completa

def avaliar(fila, robots=None, exigir_pagina=True):
    """Lê as vagas da fila até o limite de cada leitura e deixa as boas na tabela. Retorna as que entraram."""
    cfg = config_mgr.get_config()
    robots = {} if robots is None else robots
    limite, minimo = int(cfg.get("fontes_max_por_ciclo", 12) or 0), int(cfg.get("nota_minima_fontes", 40) or 0)
    texto_cv = vagas._texto_curriculo(vagas._perfil_envio())
    novas, resumo, avaliadas = [], Counter(), 0

    def deixar_de_fora(vaga, motivo):
        resumo[motivo] += 1
        cand_db.marcar_mensagem_whatsapp(_chave(vaga))

    for vaga in fila:
        if not _titulo_serve(vaga, cfg):
            deixar_de_fora(vaga, "fora do que você procura")
            continue
        if avaliadas >= limite:
            break
        avaliadas += 1
        vaga = _com_a_pagina(vaga, robots)
        so_o_titulo = not vaga.get("texto")
        if so_o_titulo and exigir_pagina:
            deixar_de_fora(vaga, "sem página")
            continue
        vaga["texto"] = vaga.get("texto") or "\n".join(p for p in (vaga.get("cargo"), vaga["link"]) if p)
        if not _titulo_serve(vaga, cfg):
            deixar_de_fora(vaga, "fora do que você procura")
            continue
        motivo = _motivo_para_ficar_de_fora(vaga, cfg)
        if motivo:
            deixar_de_fora(vaga, motivo)
            continue
        vaga["categoria"] = categorias.classificar(vaga.get("cargo"), vaga["texto"])
        nota, pode_continuar = (None, True) if so_o_titulo else _nota(vaga, texto_cv, cfg)  # Só com o título, a nota não diria nada
        if not pode_continuar:
            print_log("Sites de vagas: a IA grátis não respondeu ou o limite do dia acabou. As outras vagas ficam para a próxima leitura.")
            break
        if nota is not None and nota < minimo:
            deixar_de_fora(vaga, "nota baixa")
            continue
        novas.append(vagas.registrar_vaga_de_site(vaga, nota))
        cand_db.marcar_mensagem_whatsapp(_chave(vaga))
    if novas or resumo:
        detalhes = "".join(f", {quantas} {motivo}" for motivo, quantas in resumo.most_common())
        print_log(f"Sites de vagas: {len(novas)} vaga(s) nova(s) na tabela{detalhes}.")
    _avisar(novas, cfg)
    return novas

HORAS_ENTRE_AVISOS = 8  # Em 12/11/2026 chegaram 7 e-mails 'Vagas boas nos sites' (um por leitura): agora no máximo um a cada 8 horas
META_AVISO_PENDENTE, META_ULTIMO_AVISO = "sites_aviso_pendente", "sites_ultimo_aviso"

def _avisar(novas, cfg, momento=None):
    """Junta as vagas boas das leituras e avisa no máximo uma vez a cada HORAS_ENTRE_AVISOS, com o total e a melhor do período."""
    momento = momento or datetime.now()
    boas = [{"cargo": v.get("cargo") or "", "empresa": v.get("empresa") or "", "origem": v.get("origem") or "", "link": v.get("link") or "",
             "prioridade": v["prioridade"] or 0} for v in novas if (v["prioridade"] or 0) >= int(cfg.get("prioridade_alta", 70) or 0)]
    try:
        pendente = json.loads(cand_db.meta_obter(META_AVISO_PENDENTE) or "{}")
    except ValueError:
        pendente = {}
    quantas = int(pendente.get("quantas") or 0) + len(boas)
    if not quantas:
        return
    melhor = max(boas + ([pendente["melhor"]] if pendente.get("melhor") else []), key=lambda v: v.get("prioridade") or 0)
    ultimo = converter_data(cand_db.meta_obter(META_ULTIMO_AVISO))
    if ultimo and momento - ultimo < timedelta(hours=HORAS_ENTRE_AVISOS):
        cand_db.meta_salvar(META_AVISO_PENDENTE, json.dumps({"quantas": quantas, "melhor": melhor}, ensure_ascii=False))  # Vai no próximo aviso
        return
    cand_db.meta_salvar(META_AVISO_PENDENTE, "")
    cand_db.meta_salvar(META_ULTIMO_AVISO, momento.strftime(FORMATO_DATA_LOG))
    notificacoes.notificar("🌐 Vagas boas nos sites", f"{quantas} vaga(s) de prioridade alta na página WhatsApp do app.\nA melhor: {melhor.get('cargo') or 'Vaga'}"
                           + (f" — {melhor['empresa']}" if melhor.get("empresa") else "") + f" ({melhor['origem']})\n{melhor['link']}")

def rodizio(por_fonte):
    """Uma vaga de cada fonte por vez, sem repetir link: o limite de cada leitura não fica todo com a primeira fonte da lista."""
    fila, vistos = [], set()
    for grupo in zip_longest(*por_fonte):
        for vaga in grupo:
            if vaga and vaga["link"] not in vistos:
                vistos.add(vaga["link"])
                fila.append(vaga)
    return fila

def verificar_fontes(forcar=False, momento=None):
    """Lê as suas fontes, no máximo a cada tantas horas (Configurações > Vagas). Retorna as vagas novas que entraram na tabela."""
    cfg = config_mgr.get_config()
    momento = momento or datetime.now()
    ultima = converter_data(cand_db.meta_obter(META_ULTIMA_LEITURA))
    intervalo = timedelta(hours=int(cfg.get("fontes_intervalo_horas", 3) or 3))
    if not cfg.get("fontes_ativo", True) or (ultima and not forcar and momento - ultima < intervalo):
        return []
    robots, por_fonte = {}, []
    for url in (cfg.get("fontes_sites") or "").split():
        por_fonte.append([v for v in _vagas_da_fonte(url, robots) if e_nova(v)])
        time.sleep(PAUSA_ENTRE_PAGINAS_SEG)
    cand_db.meta_salvar(META_ULTIMA_LEITURA, momento.strftime(FORMATO_DATA_LOG))
    return avaliar(rodizio(por_fonte), robots)
