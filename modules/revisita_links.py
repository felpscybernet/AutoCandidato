"""O link da vaga revisitado. A cada 2 dias, no máximo 3 por vez, o app relê a página pública:
- das inscrições pelo link ainda abertas (até 60 dias): anúncio encerrado ('vaga encerrada', página que sumiu, prazo do anúncio vencido)
  e anúncio que mudou (salário, contrato, jornada, modalidade, cargo) viram uma linha na linha do tempo. A seleção pode continuar depois
  que as inscrições fecham, então o status não muda;
- das tarefas de inscrição ainda não feitas (até 30 dias): anúncio encerrado tira a tarefa da lista (vai para as perdidas).
A comparação é sempre entre duas leituras da página (a primeira vira a referência), nunca com o texto da mensagem que trouxe a vaga.
Só leitura pública, sem login e com o mesmo cliente da leitura das páginas. Nada é enviado nem preenchido."""
import hashlib
import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

from .utils import FORMATO_DATA_LOG, linha_unica, print_log, remover_acentos
import modules.candidaturas as cand_db
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.leitor_de_links as leitor

DIAS_ENTRE_VISITAS, LIMITE_POR_VEZ = 2, 3
DIAS_DAS_INSCRICOES, DIAS_DAS_TAREFAS = 60, 30
ABERTA, ENCERRADA, SEM_LEITURA = "aberta", "encerrada", "sem leitura"
STATUS_REVISITADOS = (cand_db.ENVIADO, cand_db.RESPONDEU, cand_db.ENTREVISTA, cand_db.SEM_RETORNO)
_ENCERRADA = re.compile(
    r"\bvaga (?:foi )?(?:encerrada|expirada|finalizada)\b|\binscricoes (?:foram )?encerradas\b|\bcandidaturas (?:foram )?encerradas\b"
    r"|\b(?:esta|essa) vaga (?:nao esta mais disponivel|foi encerrada|expirou|nao existe mais|nao esta mais ativa)\b|\bvaga (?:nao esta mais disponivel|indisponivel)\b"
    r"|\bprocesso seletivo (?:foi )?encerrado\b|\bnao (?:aceita|recebe|aceitamos) mais candidaturas\b|\banuncio (?:expirado|encerrado|removido)\b"
    r"|\bno longer accepting applications\b|\bthis job (?:has expired|is no longer available)\b|\bjob (?:has been )?closed\b|\bposition (?:has been )?filled\b")
_CAMPOS = (("cargo", "cargo"), ("salario", "salário"), ("contrato", "contrato"), ("jornada", "jornada"), ("modalidade", "modalidade"))


def _agora_txt(momento):
    return momento.strftime(FORMATO_DATA_LOG)

def _sumiu(link, final):
    """O link de uma vaga agora leva para a página inicial do site (o anúncio saiu do ar)."""
    antes, depois = urlparse(link or ""), urlparse(final or "")
    return bool(antes.path.strip("/")) and not depois.path.strip("/") and antes.hostname == depois.hostname

def situacao_da_pagina(codigo, pagina, link, final, hoje=None):
    """Função pura: (situação, detalhe, dados da página ou None) do que a página diz do anúncio."""
    if codigo in (404, 410):
        return ENCERRADA, f"a página do anúncio não existe mais (resposta {codigo})", None
    if codigo != 200 or not pagina:
        return SEM_LEITURA, f"resposta {codigo}", None
    dados = leitor.ler_pagina(pagina)
    try:
        prazo = date.fromisoformat((dados or {}).get("prazo", "")[:10])
    except ValueError:
        prazo = None
    if prazo and prazo < (hoje or date.today()):
        return ENCERRADA, f"o prazo do anúncio era {prazo:%d/%m/%Y}", dados
    achado = _ENCERRADA.search(remover_acentos(leitor._texto_de_html(pagina)).lower())
    if achado:
        return ENCERRADA, f"a página diz “{achado.group(0)}”", dados
    if _sumiu(link, final):
        return ENCERRADA, "o link agora leva para a página inicial do site", dados
    return (ABERTA, "", dados) if dados else (SEM_LEITURA, "sem anúncio reconhecível na página", None)

def foto(dados):
    """O que vale comparar entre duas leituras da página."""
    condicoes = condicoes_vaga.extrair(f"{dados.get('cargo') or ''}\n{dados.get('descricao') or ''}")
    return {"cargo": linha_unica(dados.get("cargo")), "salario": condicoes["salario"], "contrato": condicoes["contrato"],
            "jornada": linha_unica(condicoes["jornada"]), "modalidade": condicoes["modalidade"],
            "hash": hashlib.sha256((dados.get("descricao") or "").encode("utf-8")).hexdigest()[:16]}

def mudancas(antes, depois):
    """Função pura: [(rótulo, antes, depois)] do que mudou entre duas fotos da página (texto diferente sem campo mudado não conta)."""
    return [(rotulo, antes.get(campo) or "(não dizia)", depois.get(campo) or "(não diz mais)") for campo, rotulo in _CAMPOS
            if (antes.get(campo) or "") != (depois.get(campo) or "") and (antes.get(campo) or depois.get(campo))]


# --- O que revisitar ---
def _chave(tipo, registro_id, nome):
    return f"link_{nome}:{tipo}:{registro_id}"

def _vencida(tipo, registro_id, agora):
    ultima = cand_db.meta_obter(_chave(tipo, registro_id, "visto"))
    try:
        return not ultima or datetime.strptime(ultima, FORMATO_DATA_LOG) <= agora - timedelta(days=DIAS_ENTRE_VISITAS)
    except ValueError:
        return True

def para_revisitar(agora):
    """[(tipo, id, link, registro)] das inscrições e tarefas com link que ainda podem mudar, das mais antigas visitas para as novas."""
    itens = []
    desde = _agora_txt(agora - timedelta(days=DIAS_DAS_INSCRICOES))
    for c in cand_db.candidaturas_desde(desde):
        if c["status"] in STATUS_REVISITADOS and c["destinatario"].startswith(cand_db.PREFIXO_LINK):
            itens.append(("candidatura", c["id"], c["destinatario"][len(cand_db.PREFIXO_LINK):], c))
    limite_tarefas = (agora - timedelta(days=DIAS_DAS_TAREFAS)).strftime(FORMATO_DATA_LOG)
    import modules.vagas_whatsapp as vagas  # Import local: as vagas usam a leitura das páginas
    for v in cand_db.vagas_com_decisao(vagas.INSCRICAO_LINK):
        if v["link"] and not v["candidatura_id"] and (v["recebida_em"] or "") >= limite_tarefas:
            itens.append(("vaga", v["id"], v["link"], v))
    return [i for i in itens if leitor.link_seguro(i[2]) and not cand_db.meta_obter(_chave(i[0], i[1], "encerrado")) and _vencida(i[0], i[1], agora)]

def revisitar(agora=None, cfg=None, baixar=None):
    """Uma rodada: relê até LIMITE_POR_VEZ páginas. Retorna [(tipo, id, situação, detalhe)]."""
    cfg = cfg or config_mgr.get_config()
    if not (cfg.get("revisitar_links", True) and cfg.get("ler_paginas_de_vagas", True)):
        return []
    agora = agora or datetime.now()
    baixar = baixar or leitor.baixar_com_codigo
    resultados = []
    for tipo, registro_id, link, registro in para_revisitar(agora)[:LIMITE_POR_VEZ]:
        baixado = baixar(link)
        cand_db.meta_salvar(_chave(tipo, registro_id, "visto"), _agora_txt(agora))
        if baixado is None:
            continue  # Sem internet ou site fora do ar: tenta de novo na próxima visita
        codigo, pagina, final = baixado[0], baixado[1], baixado[2]
        situacao, detalhe, dados = situacao_da_pagina(codigo, pagina, link, final, agora.date())
        if situacao == ENCERRADA:
            _encerrada(tipo, registro_id, registro, detalhe, agora)
        elif situacao == ABERTA and tipo == "candidatura":
            _talvez_mudou(registro_id, registro, foto(dados))
        resultados.append((tipo, registro_id, situacao, detalhe))
    return resultados

def _nome(registro):
    return registro.get("vaga") or registro.get("cargo") or "a vaga"

def _encerrada(tipo, registro_id, registro, detalhe, agora):
    cand_db.meta_salvar(_chave(tipo, registro_id, "encerrado"), _agora_txt(agora))
    if tipo == "candidatura":
        cand_db.registrar_evento_unico(registro_id, "nota", f"🔒 Anúncio encerrado ({detalhe}). As inscrições fecharam; a seleção pode continuar.",
                                       f"encerrado:{registro_id}")
        print_log(f"Inscrição em '{_nome(registro)}': o anúncio foi encerrado ({detalhe}).")
        return
    import modules.vagas_whatsapp as vagas  # Import local: as vagas usam a leitura das páginas
    cand_db.atualizar_vaga_recebida(registro_id, decisao=vagas.PERDIDA, motivo=f"O anúncio foi encerrado antes da inscrição ({detalhe}).", enviar_depois_de="")
    print_log(f"Tarefa de inscrição '{_nome(registro)}': o anúncio foi encerrado ({detalhe}). Saiu da lista.")

def _talvez_mudou(candidatura_id, registro, nova):
    chave = _chave("candidatura", candidatura_id, "foto")
    try:
        antiga = json.loads(cand_db.meta_obter(chave) or "{}")
    except ValueError:
        antiga = {}
    cand_db.meta_salvar(chave, json.dumps(nova, ensure_ascii=False))
    if not antiga or antiga.get("hash") == nova["hash"]:
        return []  # Primeira leitura (vira a referência) ou nada mudou
    diferencas = mudancas(antiga, nova)
    if diferencas:
        texto = "; ".join(f"{rotulo}: {antes} → {depois}" for rotulo, antes, depois in diferencas)
        cand_db.registrar_evento_unico(candidatura_id, "nota", f"✏️ O anúncio mudou depois da sua inscrição: {texto}.", f"mudou:{candidatura_id}:{nova['hash']}")
        print_log(f"Inscrição em '{_nome(registro)}': o anúncio mudou ({texto}).")
    return diferencas
