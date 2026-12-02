"""Diário da busca: tudo o que aconteceu na sua busca numa linha do tempo só, da mais nova para a mais antiga, com busca por palavra.
Junta os currículos enviados, as respostas, as entrevistas, os follow-ups, as respostas mandadas (pelo robô ou por você), os posts publicados
e as suas anotações (o que você quiser lembrar: uma ligação, como foi a entrevista, um contato que alguém passou)."""
import re

from .utils import linha_unica, remover_acentos
import modules.candidaturas as cand_db

NOMES_DOS_EVENTOS = {"envio": "Currículo enviado", "resposta": "Resposta do recrutador", "status": "Mudança na candidatura", "entrevista": "Entrevista",
                     "followup": "Follow-up", "robo": "Resposta enviada", "nota": "Anotação na candidatura", "nao_entregue": "E-mail não entregue",
                     "resposta_automatica": "Resposta automática"}  # A correção da 4.5.0 ('resposta_desfeita') fica de fora: não aconteceu nada
ANOTACAO, ENTREVISTA_MARCADA, POST = "Anotação", "Entrevista marcada", "Post no LinkedIn"
LIMITE_LIDO = 3000  # De cada tipo, os mais novos


def _comparavel(texto):
    return re.sub(r"\s+", " ", remover_acentos(texto or "").lower()).strip()

def _nome(registro):
    return " – ".join(p for p in (registro.get("vaga"), registro.get("empresa")) if p) or cand_db.descrever_destinatario(registro.get("destinatario") or "")

def _item(quando, tipo, vaga="", detalhe="", candidatura_id=None, anotacao_id=None):
    return {"quando": quando or "", "tipo": tipo, "vaga": vaga, "detalhe": linha_unica(detalhe), "candidatura_id": candidatura_id, "anotacao_id": anotacao_id}

def linha_do_tempo(busca="", limite=500):
    """Os acontecimentos da busca (dicionários com quando, tipo, vaga, detalhe, candidatura_id e anotacao_id), do mais novo para o mais
    antigo. Com `busca`, só os que têm todas as palavras procuradas (sem diferença de acento ou maiúscula)."""
    itens = [_item(e["data"], NOMES_DOS_EVENTOS[e["tipo"]], _nome(e), e["descricao"], e["candidatura_id"])
             for e in cand_db.eventos_de_todas(LIMITE_LIDO) if e["tipo"] in NOMES_DOS_EVENTOS]
    itens += [_item(f"{e['data_hora']}:00", f"{ENTREVISTA_MARCADA} ({e['status'].lower()})", _nome(e),
                    " · ".join(p for p in (e["modalidade"], e["local"], e["observacoes"]) if p), e["candidatura_id"])
              for e in cand_db.entrevistas_listar(LIMITE_LIDO)]
    itens += [_item(p["publicado_em"] or p["criado_em"], POST, "", p["texto"][:300]) for p in cand_db.posts_recentes(200) if p["status"] == "Publicado"]
    itens += [_item(a["criado_em"], ANOTACAO, "", a["texto"], anotacao_id=a["id"]) for a in cand_db.anotacoes_listar(LIMITE_LIDO)]
    palavras = _comparavel(busca).split()
    if palavras:
        itens = [i for i in itens if all(p in _comparavel(f"{i['tipo']} {i['vaga']} {i['detalhe']}") for p in palavras)]
    itens.sort(key=lambda i: i["quando"], reverse=True)
    return itens[:limite]

def anotar(texto):
    """Guarda uma anotação sua no diário. Retorna o id, ou None se o texto estiver vazio."""
    texto = (texto or "").strip()
    return cand_db.anotacao_salvar(texto[:2000]) if texto else None

def apagar_anotacao(anotacao_id):
    cand_db.anotacao_excluir(anotacao_id)
