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
                  "infojobs.com.br": "InfoJobs", "horadoempregodf.com.br": "Hora do Emprego DF",
                  "programathor.com.br": "Programathor", "pciconcursos.com.br": "PCI Concursos"}
# Como é o endereço da página de uma vaga em cada site
CAMINHO_DA_VAGA = {"vagas.com.br": r"/vagas/v\d+/", "catho.com.br": r"/vagas/[^/]+/\d+", "bne.com.br": r"/vaga-de-emprego-na-area-[^/]+/[^/]+/\d+",
                   "empregos.com.br": r"/vaga/\d+/", "infojobs.com.br": r"/vaga-de-.+__\d+\.aspx"}
_ANCORA = re.compile(r"""(?is)<a\b([^>]*\bhref=["']([^"']+)["'][^>]*)>(.*?)</a>""")
_TITULO_DA_ANCORA = re.compile(r"""(?i)\btitle=["']([^"']+)["']""")
_ROTULO_SEM_CARGO = re.compile(r"(?i)^(?:mais detalhes|ver (?:a )?vaga|ver mais|saiba mais|candidatar-se)$")
_DADOS_DA_PAGINA = re.compile(r'(?s)<script id="__NEXT_DATA__"[^>]*>(.*?)</script>')
_NO_DF = re.compile(r"(?i)\bDF\b|distrito federal")
# A UF de outro estado no título, como os sites escrevem: 'Shopping Villa Lobos| São Paulo/SP', 'ROD. FERNÃO DIAS KM44/SP', 'PROMOTOR DE
# VENDAS I - CUIABÁ MT'. Só em maiúsculas, porque 'se', 'pa' e 'to' são palavras.
# shortcut: um título que termine numa sigla igual a uma UF ('Técnico de Enfermagem - PA', de pronto-atendimento) também fica de fora;
# se acontecer, ler o endereço na página da vaga
_OUTRAS_UFS = "AC|AL|AP|AM|BA|CE|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO"
_OUTRO_ESTADO_NO_TITULO = re.compile(rf"/\s*(?:{_OUTRAS_UFS})\b|[\s\-–|(,](?:{_OUTRAS_UFS})\s*\)?\s*$")
# Na lista só há o título: 'Técnico de Suporte l - DF' e 'Auxiliar de Loja' não têm palavra de nenhum tipo de vaga, mas valem a leitura
_CARGO_DE_ENTRADA = re.compile(r"\b(?:auxiliar|assistente|estagi\w+|aprendiz|suporte|hardware)\b")


# --- Leitura das páginas ---
def _permitido(url, robots):
    """O robots.txt do site deixa ler esta página? Sem conseguir saber, a resposta é não (e fora_do_ar diz se foi por isso)."""
    if not leitor.link_seguro(url):
        return False
    partes = urlparse(url)
    raiz = f"{partes.scheme}://{partes.netloc}"
    if raiz not in robots:
        regras = RobotFileParser()
        regras.fora_do_ar = False
        for tentativa in range(2):  # Uma queda de segundos não pode virar 'o site proíbe'
            try:
                resposta = requests.get(f"{raiz}/robots.txt", headers=leitor.CABECALHOS, timeout=leitor.TEMPO_MAXIMO_SEG)
                regras.parse(resposta.text.splitlines() if resposta.status_code == 200 else [])
                regras.disallow_all = regras.fora_do_ar = resposta.status_code >= 500
                break
            except requests.RequestException:
                regras.disallow_all = regras.fora_do_ar = True
                time.sleep(2 if tentativa == 0 else 0)
        robots[raiz] = regras
    return robots[raiz].can_fetch("*", url)

def fora_do_ar(url, robots):
    """O site não respondeu (queda ou erro 5xx) quando o app pediu o robots.txt: o app não lê, mas não é o site que proíbe."""
    partes = urlparse(url)
    return bool(getattr(robots.get(f"{partes.scheme}://{partes.netloc}"), "fora_do_ar", False))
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

def gupy_sem_vagas(pagina):
    """A página da Gupy foi reconhecida e a lista está vazia: isso é uma lista vazia, não um site que mudou."""
    achado = _DADOS_DA_PAGINA.search(pagina)
    try:
        return json.loads(achado[1])["props"]["pageProps"]["initialJobList"]["data"] == []
    except (TypeError, ValueError, KeyError):
        return False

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

_VAGA_DO_PROGRAMATHOR = re.compile(r'(?s)<a href="(/jobs/\d[^"]*)">(.*?)</a>')
_NIVEL = re.compile(r"(?i)^(?:est[aá]gio|trainee|j[uú]nior|pleno|s[eê]nior|especialista|lideran[cç]a)")

def vagas_do_programathor(pagina, url):
    """As vagas da lista do Programathor (a página das remotas): título, empresa, local, nível, contrato e as tecnologias."""
    achadas = {}
    for href, miolo in _VAGA_DO_PROGRAMATHOR.findall(pagina):
        titulo = re.search(r"(?s)<h3[^>]*>(.*?)(?:<span|</h3>)", miolo)
        itens = [linha_unica(html.unescape(re.sub(r"<[^>]+>", " ", i))) for i in re.findall(r"(?s)<span><i [^>]*></i>(.*?)</span>", miolo)]
        tecnologias = [linha_unica(html.unescape(t)) for t in re.findall(r"tag-list[^>]*>(.*?)</span>", miolo)]
        if not (titulo and itens):
            continue
        cargo, nivel = _titulo_limpo(re.sub(r"<[^>]+>", " ", titulo[1])), next((i for i in itens if _NIVEL.match(i)), "")
        local = itens[1] if len(itens) > 1 else ""
        texto = "\n".join(l for l in (cargo, f"Empresa: {itens[0]}", f"Local: {local}", f"Nível: {nivel}" if nivel else "",
                                      "Tecnologias: " + ", ".join(tecnologias) if tecnologias else "") if l)
        achadas[urljoin(url, href).split("?")[0]] = {"cargo": cargo, "empresa": itens[0], "local": local, "nivel": nivel, "texto": texto,
                                                      "remota": "remot" in remover_acentos(local).lower()}
    return [{**vaga, "link": link} for link, vaga in achadas.items()]

_DE_TI = re.compile(r"(?i)inform[aá]tica|tecnologia da informa|analista de (?:sistemas|ti|tecnologia)|\bT\.?I\.?\b|desenvolvedor|programador|suporte t[eé]cnico|seguran[cç]a da informa|dados")
_NO_DF_CONCURSO = re.compile(r"(?i)\bDF\b|distrito federal|bras[ií]lia|\b(?:TCDF|CLDF|GDF|TJDFT|MPDFT|PCDF|PMDF|CBMDF|Novacap|Caesb|Terracap|Codhab|Detran-DF|SES-DF|BRB|IFB|UnB)\b")
_NOTICIA_PCI = re.compile(r'(?s)<a[^>]+href="(https://www\.pciconcursos\.com\.br/noticias/[^"]+)"[^>]*>(.*?)</a>')

def vagas_de_concursos(pagina, url):
    """As notícias de concurso e processo seletivo do PCI Concursos que são de TI e do DF. Quem se inscreve é você, pelo site do órgão."""
    achadas = {}
    for link, miolo in _NOTICIA_PCI.findall(pagina):
        titulo = _titulo_limpo(leitor._texto_de_html(miolo).replace("\n", " "))
        if titulo and _DE_TI.search(titulo) and _NO_DF_CONCURSO.search(titulo):
            achadas[link] = {"cargo": f"Concurso: {titulo}", "empresa": "", "local": "Distrito Federal"}
    return [{**vaga, "link": link} for link, vaga in achadas.items()]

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

def _do_anuncio(texto, campo):
    """O valor da linha 'Cargo: ...' ou 'Empresa: ...' do anúncio, se ela aparece uma vez só (o post com dois cargos fica com o título)."""
    achados = re.findall(rf"(?im)^[ \t]*{campo}[ \t]*:[ \t]*(\S.*)$", texto or "")
    return linha_unica(achados[0]) if len(achados) == 1 else ""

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
        texto = leitor._texto_de_html(campos.get("encoded") or campos.get("content") or campos.get("description") or campos.get("summary"))
        if link:
            # O 'creator' de um blog é quem escreveu o post, não a empresa: em 11/12/2026 ele iria na carta no lugar da empresa
            achadas.append({"cargo": _do_anuncio(texto, "cargo") or _titulo_limpo(campos.get("title")),
                            "empresa": linha_unica(campos.get("company")) or _do_anuncio(texto, "empresa"), "link": link,
                            "local": linha_unica(campos.get("location") or campos.get("region")), "texto": texto,
                            "publicada": _data_do_item(campos.get("pubdate") or campos.get("published") or campos.get("updated")), "feed": True})
    return achadas

def _vagas_da_fonte(url, robots):
    """As vagas de uma lista ou feed da sua lista de fontes."""
    if not _permitido(url, robots):
        if fora_do_ar(url, robots):
            print_log(f"Sites de vagas: {cand_db.dominio_do_link(url)} está fora do ar (sem o robots.txt o app não lê). Tento na próxima leitura.")
        else:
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
        achadas = (vagas_da_gupy(pagina) if site == "gupy.io" else vagas_do_programathor(pagina, final) if site == "programathor.com.br"
                   else vagas_de_concursos(pagina, final) if site == "pciconcursos.com.br" else vagas_da_lista(pagina, final))
    if not achadas and not (site == "gupy.io" and gupy_sem_vagas(pagina)):
        print_log(f"Sites de vagas: não reconheci as vagas de {url} (o site pode ter mudado).")
    return [{**vaga, "origem": NOME_DOS_SITES.get(site, site)} for vaga in achadas]


# --- O que vale a pena ---
def _chave(vaga):
    return "fonte:" + hashlib.sha1(vaga["link"].encode("utf-8")).hexdigest()

def e_nova(vaga):
    return not (cand_db.mensagem_whatsapp_processada(_chave(vaga)) or cand_db.vaga_recebida_com_link(vaga["link"]))

PALAVRAS_DE_MERCADO = ("supermercado", "supermercados", "atacarejo", "atacadista", "hipermercado", "minimercado", "mercadinho")

def _empresa_de_mercado(vaga, cfg):
    """Com alguma palavra de mercado em 'fontes_palavras_fora', todas elas valem também para o nome da empresa ('sr' e 'pl' não são nome de empresa)."""
    empresa = vaga.get("empresa") or ""
    fora = {remover_acentos(p).strip().lower() for p in (cfg.get("fontes_palavras_fora") or "").split(",")}
    return bool(empresa) and bool(fora & set(PALAVRAS_DE_MERCADO)) and any(contem_palavra(empresa, m) for m in PALAVRAS_DE_MERCADO)

def _titulo_serve(vaga, cfg):
    """Filtro de graça, antes de abrir a página e de gastar a IA: o tipo de vaga que você procura, e sem as palavras que você tirou."""
    cargo = vaga.get("cargo")
    if not cargo:
        return True
    cargo_e_nivel = f"{cargo} {vaga.get('nivel') or ''}"
    if any(contem_palavra(cargo_e_nivel, p.strip()) for p in (cfg.get("fontes_palavras_fora") or "").split(",") if p.strip()) or _empresa_de_mercado(vaga, cfg):
        return False
    de_entrada = bool(_CARGO_DE_ENTRADA.search(remover_acentos(cargo).lower()))
    tipos = categorias.procurados(cfg)
    if tipos:  # Com o anúncio (feed, Gupy ou a página aberta), o tipo sai do cargo e do texto; 'Técnico de Suporte' sozinho não diz o tipo
        tipo = categorias.classificar(cargo, vaga.get("texto") or "")
        return tipo in tipos or (not tipo and de_entrada)
    return bool(vaga.get("feed") or categorias.classificar(cargo) or de_entrada)

def _como_data(texto):
    try:
        return date.fromisoformat((texto or "")[:10])
    except ValueError:
        return None

def _na_regiao(vaga, cfg):
    local = vaga.get("local") or ""
    if _NO_DF.search(local) and _OUTRO_ESTADO_NO_TITULO.search(vaga.get("cargo") or ""):
        local = vaga["cargo"]  # O título manda: em 11/12/2026 a Gupy pôs 'Brasília, Distrito Federal' numa vaga de um shopping de São Paulo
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
    if condicoes_vaga.anuncio_abaixo_do_minimo(vaga.get("texto"), cfg.get("salario_minimo")):
        return "salário abaixo do mínimo"
    if condicoes_vaga.contrato_nao_aceito(f"{vaga.get('cargo')} {vaga.get('texto')}", cfg.get("contratos_fora")):
        return "contrato que você não quer"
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
    """Abre a página da vaga, se a lista só trouxe o título. O feed já traz o anúncio inteiro: o contato para o currículo sai dele."""
    if vaga.get("feed") and vaga.get("texto"):
        email, whatsapp = vagas.contato_para_o_curriculo(vaga["texto"])
        return {**vaga, "email": email, "whatsapp": whatsapp, "contato_origem": vagas.NO_TEXTO_DA_VAGA if email or whatsapp else ""}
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

    tipos = categorias.procurados(cfg)
    if tipos:  # A IA grátis é curta: o limite de cada leitura vai primeiro para o que você escolheu
        fila = sorted(fila, key=lambda v: categorias.classificar(v.get("cargo"), v.get("texto") or "") not in tipos)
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

MAX_AVISOS_NA_HORA_POR_DIA = 5

def _avisar_na_hora(novas, cfg, momento):
    """A vaga dos tipos que você escolheu, com prioridade acima do limite (padrão 100; 0 desliga), vai para o celular já: no máximo 5 por dia.
    Quem se inscreve é você: o app nunca manda currículo por causa disso. Retorna as vagas avisadas."""
    limite = int(cfg.get("aviso_imediato_prioridade", 100) or 0)
    if limite <= 0:
        return []
    tipos = categorias.procurados(cfg)
    chave = f"sites_avisos_na_hora:{momento:%Y-%m-%d}"
    enviados, avisadas = int(cand_db.meta_obter(chave, 0) or 0), []
    for v in novas:
        if enviados >= MAX_AVISOS_NA_HORA_POR_DIA:
            break
        if (v["prioridade"] or 0) < limite or (tipos and v.get("categoria") not in tipos):
            continue
        salario = condicoes_vaga.extrair(v.get("texto"))["salario"]
        linhas = [f"{v.get('cargo') or 'Vaga'}" + (f" — {v['empresa']}" if v.get("empresa") else ""),
                  "; ".join(x for x in (v.get("local"), f"Salário: {salario}" if salario else "") if x), f"({v.get('origem') or 'site'})", v.get("link") or ""]
        if notificacoes.notificar("⭐ Vaga muito boa agora", "\n".join(l for l in linhas if l), chave=f"vaga_na_hora:{v.get('link')}"):
            enviados += 1
            avisadas.append(v)
    cand_db.meta_salvar(chave, enviados)
    return avisadas

def _avisar(novas, cfg, momento=None):
    """Junta as vagas boas das leituras e avisa no máximo uma vez a cada HORAS_ENTRE_AVISOS, com o total e a melhor do período."""
    momento = momento or datetime.now()
    na_hora = _avisar_na_hora(novas, cfg, momento)
    boas = [{"cargo": v.get("cargo") or "", "empresa": v.get("empresa") or "", "origem": v.get("origem") or "", "link": v.get("link") or "",
             "prioridade": v["prioridade"] or 0} for v in novas if (v["prioridade"] or 0) >= int(cfg.get("prioridade_alta", 70) or 0) and v not in na_hora]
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
    urls = (cfg.get("fontes_sites") or "").split()
    for ligado, lista in (("fontes_remotas_ativo", "fontes_remotas_sites"), ("fontes_concursos_ativo", "fontes_concursos_sites")):
        urls += (cfg.get(lista) or "").split() if cfg.get(ligado) else []
    for url in urls:
        por_fonte.append([v for v in _vagas_da_fonte(url, robots) if e_nova(v)])
        time.sleep(PAUSA_ENTRE_PAGINAS_SEG)
    cand_db.meta_salvar(META_ULTIMA_LEITURA, momento.strftime(FORMATO_DATA_LOG))
    return avaliar(rodizio(por_fonte), robots)
