"""Quem eu conheço lá? A sua rede (o arquivo de conexões que o próprio LinkedIn exporta e quem você cadastra à mão) comparada com as
empresas das vagas. Quando chega vaga de uma empresa onde você conhece alguém, O que fazer hoje sugere pedir indicação, com uma mensagem
curta feita de um modelo (sem IA). O mesmo contato não recebe pedido de novo em menos de 30 dias, e o resultado fica guardado.
Os dados da sua rede ficam só no seu PC: nunca vão para a IA nem para o relatório de diagnóstico."""
import csv
import io
import re
import unicodedata
from datetime import datetime, timedelta
from difflib import SequenceMatcher

from .utils import print_log, linha_unica, FORMATO_DATA_LOG
import modules.candidaturas as cand_db

DIAS_SEM_REPETIR = 30
DIAS_DA_VAGA = 7  # Vaga recebida nos últimos dias: ainda dá tempo de pedir
PARECIDO = 0.88
_SUFIXOS = re.compile(r"\b(?:ltda|s\s?/?\s?a|sa|me|epp|eireli|grupo|cia|companhia|holding|do brasil|brasil|comercio|servicos|industria)\b")
_LIGACAO = {"e", "de", "do", "da", "dos", "das", "and", "of", "the"}
PEDIU, INDICOU, NAO_RESPONDEU, NAO_PODE = "pediu", "indicou", "não respondeu", "não pôde"
LINKEDIN, VOCE = "LinkedIn", "você"


def chave_da_empresa(nome):
    """'Mercado Bom Ltda.' e 'MERCADO BOM' viram a mesma chave: minúsculas, sem acento, sem Ltda, S.A., ME, EIRELI, Grupo..."""
    sem_acento = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode("ascii").lower()
    sem_acento = re.sub(r"[^a-z0-9 ]+", " ", sem_acento)
    palavras = _SUFIXOS.sub(" ", sem_acento).split()
    sem_ligacao = [p for p in palavras if p not in _LIGACAO]
    return " ".join(sem_ligacao or palavras)

def _mesma_empresa(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    curta, longa = sorted((a, b), key=len)
    if len(curta) >= 5 and re.search(rf"(?<![a-z0-9]){re.escape(curta)}(?![a-z0-9])", longa):
        return True
    return SequenceMatcher(None, a, b).ratio() >= PARECIDO


# --- Importar ---
def ler_conexoes_do_linkedin(conteudo):
    """O Connections.csv do LinkedIn (Configurações > Privacidade de dados > Obter uma cópia dos seus dados). O arquivo pode começar com
    linhas de aviso antes do cabeçalho: a leitura começa na linha que tem 'First Name'. Retorna [{nome, empresa, cargo, conectado_em, url}]."""
    if isinstance(conteudo, bytes):
        conteudo = conteudo.decode("utf-8-sig", "replace")
    linhas = conteudo.splitlines()
    inicio = next((i for i, l in enumerate(linhas) if "first name" in l.lower() and "company" in l.lower()), None)
    if inicio is None:
        return []
    contatos = []
    for linha in csv.DictReader(io.StringIO("\n".join(linhas[inicio:]))):
        normal = {(k or "").strip().lower(): (v or "").strip() for k, v in linha.items()}
        nome = " ".join(p for p in (normal.get("first name"), normal.get("last name")) if p)
        empresa = normal.get("company", "")
        if nome and empresa:
            contatos.append({"nome": linha_unica(nome)[:80], "empresa": linha_unica(empresa)[:80], "cargo": linha_unica(normal.get("position"))[:80],
                             "conectado_em": normal.get("connected on", "")[:20], "url": normal.get("url", "")[:200]})
    return contatos

def importar_do_linkedin(conteudo):
    """Guarda as conexões (as que já estavam ficam como estão). Retorna (lidas, novas)."""
    contatos = ler_conexoes_do_linkedin(conteudo)
    novas = sum(1 for c in contatos if cand_db.rede_salvar(c["nome"], c["empresa"], chave_da_empresa(c["empresa"]), c["cargo"], LINKEDIN, c["conectado_em"], c["url"]))
    print_log(f"Minha rede: {len(contatos)} conexão(ões) lidas do LinkedIn, {novas} nova(s).")
    return len(contatos), novas

def adicionar(nome, empresa, cargo="", observacao=""):
    """Contato que você cadastra à mão (professor, ex-colega, conhecido). Retorna o id ou None (já existia)."""
    if not linha_unica(nome) or not linha_unica(empresa):
        return None
    return cand_db.rede_salvar(linha_unica(nome), linha_unica(empresa), chave_da_empresa(empresa), linha_unica(cargo), VOCE, "", "", linha_unica(observacao))


# --- Quem eu conheço lá ---
def _apelidos():
    return {a["apelido"]: a["empresa"] for a in cand_db.rede_apelidos()}

def quem_conheco(empresa):
    """Os contatos da sua rede que trabalham nessa empresa (pelo nome, por um apelido que você cadastrou ou por nome muito parecido)."""
    chave = chave_da_empresa(empresa)
    if len(chave) < 2:
        return []
    chave = _apelidos().get(chave, chave)
    return [c for c in cand_db.rede_listar() if _mesma_empresa(_apelidos().get(c["empresa_chave"], c["empresa_chave"]), chave)]

def selo(empresa):
    """'você conhece 2 pessoas lá' (ou '')."""
    quantos = len(quem_conheco(empresa))
    return f"você conhece {quantos} pessoa{'s' if quantos > 1 else ''} lá" if quantos else ""

def pode_pedir(contato_id, agora=None):
    """Sem pedido a essa pessoa nos últimos 30 dias."""
    ultimo = cand_db.rede_ultimo_pedido(contato_id)
    if not ultimo:
        return True
    quando = datetime.strptime(ultimo["criado_em"][:19], FORMATO_DATA_LOG)
    return (agora or datetime.now()) - quando >= timedelta(days=DIAS_SEM_REPETIR)

def mensagem_de_pedido(contato, empresa, vaga, seu_nome=""):
    """A mensagem curta do pedido, de um modelo (sem IA): os dados do seu contato não saem do seu PC."""
    primeiro = (contato["nome"] or "").split()[0] if contato.get("nome") else ""
    vaga = linha_unica(vaga) or "uma vaga"
    return (f"Oi, {primeiro}! Tudo bem? Vi que a {linha_unica(empresa)} abriu {'a vaga de ' + vaga if vaga != 'uma vaga' else 'uma vaga'} e me candidatei. "
            f"Você poderia me indicar ou me dizer com quem falar? Se ajudar, te mando o meu currículo. Obrigado(a)!" + (f" {seu_nome}" if seu_nome else ""))

DICA_DA_GUPY = "Se a vaga for pela Gupy, há um campo para dizer quem indicou: a pessoa valida a indicação pela plataforma."

def sugestoes(agora=None):
    """[(contato, vaga ou candidatura, empresa, cargo)] para pedir indicação: vagas e candidaturas dos últimos 7 dias em empresas onde você
    conhece alguém, um pedido por pessoa a cada 30 dias."""
    agora = agora or datetime.now()
    if not cand_db.rede_total():
        return []
    desde = (agora - timedelta(days=DIAS_DA_VAGA)).strftime(FORMATO_DATA_LOG)
    vistos, achadas = set(), []
    itens = [("candidatura", c["id"], c["empresa"], c["vaga"]) for c in cand_db.candidaturas_desde(desde) if c["status"] in cand_db.STATUS_ABERTOS]
    itens += [("vaga", v["id"], v["empresa"], v["cargo"]) for v in cand_db.vagas_recebidas_desde(desde) if not v["candidatura_id"]]
    for tipo, ref_id, empresa, cargo in itens:
        for contato in quem_conheco(empresa):
            if contato["id"] in vistos or not pode_pedir(contato["id"], agora):
                continue
            vistos.add(contato["id"])
            achadas.append({"contato": contato, "tipo": tipo, "ref_id": ref_id, "empresa": empresa, "cargo": cargo})
    return achadas

def registrar_pedido(contato_id, empresa, vaga, tipo="", ref_id=None):
    return cand_db.rede_pedido_salvar(contato_id, empresa, vaga, tipo, ref_id)

def registrar_resultado(pedido_id, resultado):
    cand_db.rede_pedido_resultado(pedido_id, resultado)
