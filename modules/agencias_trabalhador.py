"""Agências do Trabalhador do DF: as vagas que a Sedet-DF divulga quase todo dia. O app lê o feed público da tag 'Agências do Trabalhador'
do site SouBrasília (o robots.txt deixa), pega na notícia a tabela por ocupação (vagas e salário informado) e a tabela por região, e cria
uma tarefa de comparecimento só com as ocupações que combinam com os seus tipos de vaga, com o link da notícia. Algumas vagas são
preenchidas no mesmo dia: a tarefa lembra de chegar cedo. O currículo também pode ser cadastrado no app Carteira de Trabalho Digital.
O app não se candidata: quem vai é você."""
import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

from .utils import print_log, linha_unica, contem_palavra, remover_acentos, converter_data, FORMATO_DATA_LOG
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.notificacoes as notificacoes

META_AVISOU_QUEDA = "agencias_avisou_queda"
FEED = "https://soubrasilia.com/tag/agencias-do-trabalhador/feed/"
ORIGEM = "Agências do Trabalhador"
DIAS_DA_NOTICIA = 2  # Notícia mais velha que isso: as vagas já foram
DIAS_DAS_VAGAS = 3  # As vagas do dia ficam na sua lista por esses dias úteis e depois saem como perdidas por prazo
CHAVE_PRAZO_DAS_ANTIGAS = "agencias_prazo_das_antigas_4213"


def prazo_das_vagas(data):
    """(prazo, texto do prazo) das vagas do dia de uma notícia: elas valem por DIAS_DAS_VAGAS dias úteis, porque as Agências abrem de
    segunda a sexta. Com dias corridos, o prazo e o aviso '📍 Amanhã' caíam no sábado ou no domingo, com as Agências fechadas."""
    dia, faltam = data, DIAS_DAS_VAGAS
    while faltam:
        dia += timedelta(days=1)
        if dia.weekday() < 5:  # shortcut: só pula sábado e domingo; num feriado o prazo ainda pode cair com as Agências fechadas
            faltam -= 1
    return dia.strftime("%Y-%m-%d"), f"vagas do dia {data:%d/%m}"

def dar_prazo_as_antigas():
    """Uma vez: as tarefas das Agências registradas antes da 4.21.3, sem prazo, ganham o prazo de DIAS_DAS_VAGAS dias a partir da notícia
    (a passada sai na próxima conferência dos prazos). Retorna quantas mudaram."""
    import modules.vagas_whatsapp as vagas  # Import local: as decisões das vagas
    if cand_db.meta_obter(CHAVE_PRAZO_DAS_ANTIGAS):
        return 0
    mudaram = 0
    for vaga in cand_db.vagas_com_decisao(vagas.PRESENCIAL):
        data = converter_data(vaga.get("data_mensagem")) or converter_data(vaga.get("recebida_em"))
        if vaga.get("origem") == ORIGEM and not vaga.get("prazo") and not vaga.get("candidatura_id") and data:
            prazo, prazo_texto = prazo_das_vagas(data)
            cand_db.atualizar_vaga_recebida(vaga["id"], prazo=prazo, prazo_texto=prazo_texto)
            mudaram += 1
    cand_db.meta_salvar(CHAVE_PRAZO_DAS_ANTIGAS, cand_db.agora())
    return mudaram
MAX_OCUPACOES = 8
HORAS_ENTRE_LEITURAS = 3
META_ULTIMA_LEITURA = "agencias_ultima_leitura"
COMO_IR = ("Segunda a sexta, das 8h às 17h, com documento com foto, CPF e Carteira de Trabalho. Algumas vagas são preenchidas no mesmo dia: "
           "chegue cedo. Também dá para cadastrar o currículo no app Carteira de Trabalho Digital.")
_DAS_AGENCIAS = re.compile(r"(?i)ag[eê]ncias? do trabalhador")
_COM_VAGAS = re.compile(r"(?i)\b\d[\d.]*\s+vagas?\b")


# --- Ler a notícia ---
def _celula(trecho):
    return linha_unica(html.unescape(re.sub(r"(?s)<[^>]+>", " ", trecho)).replace("\xa0", " "))

def tabelas(pagina):
    """Cada tabela da página: lista de linhas, cada linha uma lista de células (texto)."""
    resultado = []
    for tabela in re.findall(r"(?is)<table\b.*?</table>", pagina or ""):
        linhas = [[_celula(c) for c in re.findall(r"(?is)<t[hd]\b[^>]*>(.*?)</t[hd]>", linha)] for linha in re.findall(r"(?is)<tr\b.*?</tr>", tabela)]
        resultado.append([l for l in linhas if any(l)])
    return resultado

def _numero(texto):
    digitos = re.sub(r"\D", "", texto or "")
    return int(digitos) if digitos else None

def _tabela_com(pagina, primeira_coluna):
    for tabela in tabelas(pagina):
        if not tabela:
            continue
        cabecalho = [remover_acentos(c).lower() for c in tabela[0]]
        if cabecalho and re.search(primeira_coluna, cabecalho[0]) and any("vaga" in c for c in cabecalho[1:]):
            coluna = next(i for i, c in enumerate(cabecalho) if i and "vaga" in c)
            return [(linha[0], _numero(linha[coluna]), linha[coluna + 1] if len(linha) > coluna + 1 else "") for linha in tabela[1:]
                    if len(linha) > coluna and linha[0] and _numero(linha[coluna])]
    return []

def ocupacoes(pagina):
    """[(ocupação, vagas, salário informado)] da tabela por ocupação."""
    return _tabela_com(pagina, r"ocupac|cargo|funcao")

_SEM_LUGAR = re.compile(r"(?i)n[aã]o fixo|a definir|n[aã]o informad|diversos")

def regioes(pagina):
    """[(região, vagas)] da tabela por região (ou por agência). 'Local de trabalho não fixo' não é um lugar e fica de fora."""
    return [(nome, vagas) for nome, vagas, _ in _tabela_com(pagina, r"regi|agencia|cidade|local") if not _SEM_LUGAR.search(nome)]

def noticias(conteudo):
    """As notícias do feed: título, link, data (datetime) e o HTML do texto completo."""
    if "<!ENTITY" in (conteudo or "")[:4000]:
        return []
    try:
        raiz = ET.fromstring((conteudo or "").lstrip("﻿ \r\n\t"))
    except ET.ParseError:
        return []
    achadas = []
    for item in raiz.iter("item"):
        campos = {filho.tag.split("}")[-1].lower(): filho.text or "" for filho in item}
        try:
            data = parsedate_to_datetime(campos.get("pubdate", "")).astimezone().replace(tzinfo=None)
        except (TypeError, ValueError, IndexError):
            data = None
        achadas.append({"titulo": linha_unica(campos.get("title")), "link": (campos.get("link") or "").strip(), "data": data,
                        "html": campos.get("encoded") or campos.get("description") or ""})
    return achadas


# --- O que serve para você ---
def combina(ocupacao, cfg=None):
    """A ocupação é de um dos tipos de vaga que você procura (todos, se não escolheu) e não tem palavra que você tirou (Configurações > Vagas)."""
    cfg = cfg or config_mgr.get_config()
    if any(contem_palavra(ocupacao, p.strip()) for p in (cfg.get("fontes_palavras_fora") or "").split(",") if p.strip()):
        return False
    tipo, tipos = categorias.classificar(ocupacao), categorias.procurados(cfg)
    return bool(tipo) and (not tipos or tipo in tipos)

def tarefa_da_noticia(noticia, cfg=None, momento=None):
    """A tarefa de comparecimento da notícia (dict para a tabela de vagas), ou None: notícia velha, sem vagas no título ou sem nenhuma
    ocupação que combine com você."""
    cfg = cfg or config_mgr.get_config()
    momento = momento or datetime.now()
    if not (_DAS_AGENCIAS.search(noticia["titulo"]) and _COM_VAGAS.search(noticia["titulo"]) and noticia["link"]):
        return None
    if noticia["data"] and momento - noticia["data"] > timedelta(days=DIAS_DA_NOTICIA):
        return None
    lista = ocupacoes(noticia["html"])
    servem = sorted((o for o in lista if combina(o[0], cfg) and not condicoes_vaga.contrato_nao_aceito(o[0], cfg.get("contratos_fora")) and not condicoes_vaga.salario_abaixo_do_minimo(o[2], cfg.get("salario_minimo"))),
                    key=lambda o: -o[1])
    if lista and not servem:
        return None  # A tabela veio, mas nada é para você
    dia = f"{noticia['data']:%d/%m}" if noticia["data"] else "hoje"
    linhas = [f"• {nome} ({vagas} vaga{'s' if vagas > 1 else ''}{', ' + salario if salario else ''})" for nome, vagas, salario in servem[:MAX_OCUPACOES]]
    if len(servem) > MAX_OCUPACOES:
        linhas.append(f"• e mais {len(servem) - MAX_OCUPACOES} ocupação(ões) que combinam com você")
    onde = ", ".join(f"{nome} ({vagas})" for nome, vagas in sorted(regioes(noticia["html"]), key=lambda r: -r[1])[:3])
    resumo = (f"{noticia['titulo']}\n\n" + (f"Combinam com você:\n" + "\n".join(linhas) + "\n\n" if linhas else
              "A notícia não trouxe a tabela por ocupação: veja a lista no link.\n\n") + (f"Regiões com mais vagas: {onde}.\n\n" if onde else "") + COMO_IR)
    tipos = [categorias.classificar(nome) for nome, _, _ in servem]
    return {"cargo": f"Agências do Trabalhador ({dia}): " + (", ".join(nome for nome, _, _ in servem[:3]) if servem else "vagas do dia"),
            "empresa": "Agências do Trabalhador (Sedet-DF)", "local": onde, "link": noticia["link"], "texto": resumo,
            "categoria": max(set(tipos), key=tipos.count) if tipos else "", "data": noticia["data"] or momento}


# --- A leitura de cada dia ---
def verificar(forcar=False, momento=None, baixar=None, permitido=None):
    """Lê o feed (no máximo a cada 3 horas) e registra a tarefa de cada notícia nova que tem vagas para você. Retorna as vagas registradas."""
    import modules.fontes_de_vagas as fontes  # Import local: as fontes usam a tabela de vagas
    import modules.leitor_de_links as leitor
    import modules.vagas_whatsapp as vagas
    cfg = config_mgr.get_config()
    momento = momento or datetime.now()
    if not cfg.get("agencias_trabalhador_ativo", True):
        return []
    ultima = converter_data(cand_db.meta_obter(META_ULTIMA_LEITURA))
    if ultima and not forcar and momento - ultima < timedelta(hours=HORAS_ENTRE_LEITURAS):
        return []
    url = (cfg.get("agencias_trabalhador_feed") or FEED).strip()
    permitido = permitido or (lambda endereco: fontes._permitido(endereco, {}))
    cand_db.meta_salvar(META_ULTIMA_LEITURA, momento.strftime(FORMATO_DATA_LOG))  # Antes da conferência: uma recusa também espera 3 horas
    if not permitido(url):
        if not cand_db.meta_obter(META_AVISOU_QUEDA):  # Uma vez só por queda: em 15/12/2026 o mesmo aviso saiu 4 vezes no dia
            cand_db.meta_salvar(META_AVISOU_QUEDA, "1")
            print_log(f"Agências do Trabalhador: não deu para confirmar no robots.txt de {cand_db.dominio_do_link(url)} que o feed pode ser lido "
                      f"(o site pode estar fora do ar). Tento de novo daqui a {HORAS_ENTRE_LEITURAS} horas, sem avisar de novo até voltar.")
        return []
    cand_db.meta_salvar(META_AVISOU_QUEDA, "")
    baixado = (baixar or leitor.baixar)(url)
    if not baixado:
        return []
    registradas = []
    for noticia in noticias(baixado[0]):
        if not noticia["link"] or cand_db.vaga_recebida_com_link(noticia["link"]):
            continue
        tarefa = tarefa_da_noticia(noticia, cfg, momento)
        if not tarefa:
            continue
        vaga_id = cand_db.registrar_vaga_recebida(data_mensagem=tarefa["data"].strftime(FORMATO_DATA_LOG), origem=ORIGEM, message_id=f"agencias:{noticia['link']}",
                                                  cargo=tarefa["cargo"], empresa=tarefa["empresa"], local=tarefa["local"], link=tarefa["link"],
                                                  texto=tarefa["texto"], categoria=tarefa["categoria"], decisao=vagas.PRESENCIAL, urgente=True,
                                                  prazo=prazo_das_vagas(tarefa["data"])[0], prazo_texto=prazo_das_vagas(tarefa["data"])[1],
                                                  endereco="Agências do Trabalhador do DF", horario="Segunda a sexta, das 8h às 17h",
                                                  motivo="Vagas do dia nas Agências do Trabalhador: vá pessoalmente (ou cadastre o currículo no app Carteira de Trabalho Digital).")
        registradas.append(cand_db.obter_vaga_recebida(vaga_id))
        print_log(f"Agências do Trabalhador: {tarefa['cargo']}.")
        notificacoes.notificar("📍 Agências do Trabalhador: vagas para você", f"{tarefa['texto']}\n\n{tarefa['link']}", chave=f"agencias:{noticia['link']}")
    return registradas
