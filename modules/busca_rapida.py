"""Busca rápida (Ctrl+F) com o índice de texto do SQLite (FTS5), sem ligar para acento nem maiúscula. O índice é refeito sozinho quando chega
candidatura ou vaga nova (em milissegundos) e só guarda o que já está no banco. Busca com número (telefone, CNPJ) ou pedaço de palavra que o
índice não acha usa a busca de antes, que olha tudo: o resultado nunca fica pior que era."""
import re

from .utils import print_log
import modules.candidaturas as cand_db

_ESTADO = {"assinatura": None, "sem_fts": False}
_CAMPOS_CANDIDATURA = ("empresa", "vaga", "destinatario", "notas", "texto_vaga", "contato_whatsapp")
_CAMPOS_VAGA = ("cargo", "empresa", "local", "email", "whatsapp", "texto", "origem")


def _assinatura(con):
    c = con.execute("SELECT COUNT(*), MAX(atualizado_em) FROM candidaturas").fetchone()
    v = con.execute("SELECT COUNT(*), MAX(id) FROM vagas_recebidas").fetchone()
    return tuple(c) + tuple(v)

def _refazer(con):
    con.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS busca_fts USING fts5(tipo UNINDEXED, ref UNINDEXED, conteudo,
                   tokenize = "unicode61 remove_diacritics 2")""")
    con.execute("DELETE FROM busca_fts")
    juntar = lambda campos: " || ' ' || ".join(f"COALESCE({c}, '')" for c in campos)
    con.execute(f"INSERT INTO busca_fts (tipo, ref, conteudo) SELECT ?, id, {juntar(_CAMPOS_CANDIDATURA)} FROM candidaturas", (cand_db.BUSCA_CANDIDATURA,))
    con.execute(f"INSERT INTO busca_fts (tipo, ref, conteudo) SELECT ?, id, {juntar(_CAMPOS_VAGA)} FROM vagas_recebidas", (cand_db.BUSCA_VAGA,))

def _consulta(termo):
    """'auxiliar adm' -> '"auxiliar"* AND "adm"*' (cada palavra pelo começo)."""
    palavras = [p for p in re.findall(r"\w+", termo or "") if len(p) >= 2]
    return " AND ".join(f'"{p}"*' for p in palavras)

def ids(termo, limite=200):
    """[(tipo, id)] pelo índice, ou None se o índice não serve para esse termo (número, FTS5 indisponível)."""
    consulta = _consulta(termo)
    if not consulta or re.search(r"\d", termo or "") or _ESTADO["sem_fts"]:
        return None
    try:
        with cand_db._conexao(escrita=True) as con:
            assinatura = _assinatura(con)
            if assinatura != _ESTADO["assinatura"]:
                _refazer(con)
                _ESTADO["assinatura"] = assinatura
            return [(l[0], int(l[1])) for l in con.execute("SELECT tipo, ref FROM busca_fts WHERE busca_fts MATCH ? ORDER BY rank LIMIT ?", (consulta, limite))]
    except Exception as e:  # SQLite sem FTS5: fica a busca de antes
        print_log(f"Busca rápida indisponível ({e.__class__.__name__}): usando a busca completa.")
        _ESTADO["sem_fts"] = True
        return None

def buscar(termo, limite=100):
    """O mesmo resultado de candidaturas.buscar ([{tipo, id, titulo, situacao, data}]), mais rápido quando o índice acha."""
    achados_ids = ids(termo, limite * 2)
    if not achados_ids:
        return cand_db.buscar(termo, limite)
    candidaturas = {c["id"]: c for c in cand_db.candidaturas_por_ids([i for t, i in achados_ids if t == cand_db.BUSCA_CANDIDATURA])}
    vagas = {v["id"]: v for v in cand_db.vagas_por_ids([i for t, i in achados_ids if t == cand_db.BUSCA_VAGA])}
    titulo = lambda *partes: " – ".join(p for p in partes if p) or "Sem título"
    achados = []
    for tipo, registro_id in achados_ids:
        if tipo == cand_db.BUSCA_CANDIDATURA and registro_id in candidaturas:
            c = candidaturas[registro_id]
            achados.append({"tipo": tipo, "id": registro_id, "titulo": titulo(c["vaga"], c["empresa"]), "situacao": c["status"], "data": c["criado_em"][:10]})
        elif tipo == cand_db.BUSCA_VAGA and registro_id in vagas:
            v = vagas[registro_id]
            achados.append({"tipo": tipo, "id": registro_id, "titulo": titulo(v["cargo"], v["empresa"]), "situacao": v["decisao"], "data": v["recebida_em"][:10]})
    mais_novas = lambda tipo: sorted((a for a in achados if a["tipo"] == tipo), key=lambda a: (a["data"], a["id"]), reverse=True)
    return (mais_novas(cand_db.BUSCA_CANDIDATURA) + mais_novas(cand_db.BUSCA_VAGA))[:limite]  # Como a busca completa: candidaturas, depois vagas
