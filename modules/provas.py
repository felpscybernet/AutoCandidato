"""Provas e atividades com prazo próprio. 'Faça o teste online até sexta, às 18h', 'envie os documentos em até 48 horas': quando a mensagem
do recrutador (ou o e-mail da plataforma) pede uma atividade com prazo, ela entra nas etapas do processo com a data, e O que fazer hoje
mostra 'Fazer a atividade' até você marcar como feita. O prazo é lido do texto, então a etapa diz para conferir na mensagem. Atividade sem
data escrita não vira etapa (o app não chuta prazo). O app nunca faz a prova por você."""
import hashlib
import re
from datetime import date, datetime, timedelta

from .utils import linha_unica, print_log, remover_acentos
import modules.candidaturas as cand_db
import modules.prazos_vaga as prazos

# (padrão da atividade no texto sem acento, nome da etapa)
_ATIVIDADES = ((r"\btestes? (?:online|on-line|tecnico|de logica|de perfil|comportamental|de excel|pratico|de portugues|de matematica|psicologico)\b", None),
               (r"\btestes?\b", "Teste"), (r"\bprovas? (?:online|on-line|pratica|tecnica|objetiva)\b", None), (r"\bprovas?\b", "Prova"),
               (r"\bavaliac(?:ao|oes) (?:online|on-line|tecnica|pratica)\b", None), (r"\bavaliac(?:ao|oes)\b", "Avaliação"),
               (r"\bdesafio(?: tecnico)?\b", "Desafio"), (r"\bestudo de caso\b|\bcase\b", "Estudo de caso"), (r"\bexercicios?\b", "Exercício"),
               (r"\bquestionario\b", "Questionário"), (r"\bformulario(?: complementar)?\b", "Formulário"), (r"\bvideo(?: de apresentacao)?\b", "Vídeo de apresentação"),
               (r"\bredacao\b", "Redação"), (r"\b(?:envi\w*|mand\w*|encaminh\w*|apresent\w*) (?:os |seus |a |sua |as |suas )?(?:documentos|documentacao)\b", "Enviar documentos"))
_ATIVIDADE = re.compile("|".join(f"(?:{padrao})" for padrao, _ in _ATIVIDADES))
_PRAZO = re.compile(r"\b(?:ate|prazo|dentro de|em ate|expira\w*|valid[oa] ate|disponivel ate|encerra\w*)\b")
_RELATIVO = re.compile(r"\b(?:em ate|dentro de|no prazo de|prazo de)\s+(\d{1,3})\s*(horas?|h|dias?(?: uteis)?)\b")
_HORA = re.compile(r"\b(?:ate\s+(?:as\s+)?|as\s+)(\d{1,2})(?::(\d{2})|h(\d{2})?)(?!\d)")
_FRASES = re.compile(r"(?<=[.!?\n])\s+|\n+")
_DE_PERTO = re.compile(r"\b(?:entrevista|dinamica)\b")


def _nome_da_atividade(trecho_sem_acento, original):
    for padrao, nome in _ATIVIDADES:
        achado = re.search(padrao, trecho_sem_acento)
        if achado:
            if nome:
                return nome
            palavras = original[achado.start():achado.end()] if len(original) == len(trecho_sem_acento) else achado.group(0)
            return palavras[0].upper() + palavras[1:]
    return "Atividade"

def _dias_relativos(achado, hoje):
    numero, unidade = int(achado.group(1)), achado.group(2)
    if unidade.startswith("h"):
        return hoje + timedelta(days=max(1, -(-numero // 24)))
    return hoje + timedelta(days=numero)

def encontrar(texto, hoje=None):
    """A primeira atividade com prazo escrito: {nome, prazo (date), hora ('18:00' ou ''), trecho}, ou None."""
    hoje = hoje or date.today()
    for frase in _FRASES.split(texto or ""):
        frase = frase.strip()
        base = remover_acentos(frase).lower()
        if not base or not _ATIVIDADE.search(base) or not _PRAZO.search(base):
            continue
        if _DE_PERTO.search(base) and not re.search(r"\b(?:teste|prova|avaliac|desafio|questionario|formulario|documento|video|redacao)\w*\b.{0,40}\bate\b", base):
            continue  # 'Entrevista até sexta' é marcação de entrevista, que tem o seu próprio caminho
        prazo, _ = prazos.extrair_prazo(frase, hoje)
        if not prazo:
            relativo = _RELATIVO.search(base)
            prazo = _dias_relativos(relativo, hoje) if relativo else None
        if not prazo or prazo < hoje:
            continue
        hora = _HORA.search(base)
        horas = int(hora.group(1)) if hora else -1
        return {"nome": _nome_da_atividade(base, frase), "prazo": prazo, "hora": f"{horas:02d}:{hora.group(2) or hora.group(3) or '00'}" if 0 <= horas <= 23 else "",
                "trecho": linha_unica(frase)[:200]}
    return None

def e_atividade(nome_da_etapa):
    """A etapa é uma atividade com entrega (prova, teste, documentos...)? Elas aparecem como 'Fazer a atividade', não como etapa comum."""
    return bool(_ATIVIDADE.search(remover_acentos(nome_da_etapa or "").lower()))

def descrever(achado):
    return f"{achado['nome']} (até {achado['prazo']:%d/%m}{' às ' + achado['hora'] if achado['hora'] else ''})"

def registrar(candidatura, texto, data_mensagem=None, message_id=""):
    """A mensagem pede uma atividade com prazo: vira etapa do processo (uma vez por mensagem e por atividade). Retorna o id da etapa ou None."""
    import modules.processo_seletivo as processo  # Import local: o processo usa a IA e as entrevistas
    if not candidatura or not texto:
        return None
    if isinstance(data_mensagem, str):
        try:
            data_mensagem = datetime.fromisoformat(data_mensagem[:19])
        except ValueError:
            data_mensagem = None
    achado = encontrar(texto, (data_mensagem or datetime.now()).date())
    if not achado:
        return None
    iguais = [e for e in processo.etapas(candidatura["id"]) if e["data_prevista"] == achado["prazo"].isoformat()
              and remover_acentos(e["nome"]).lower().startswith(remover_acentos(achado["nome"]).lower())]
    referencia = message_id or hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]
    if iguais or not cand_db.registrar_evento_unico(candidatura["id"], "nota", f"📝 {descrever(achado)}: lido da mensagem (“{achado['trecho']}”). Confira o prazo.",
                                                    f"atividade:{candidatura['id']}:{referencia}"):
        return None
    etapa_id = processo.adicionar(candidatura["id"], descrever(achado), data_prevista=achado["prazo"].isoformat())
    cand_db.etapa_salvar(etapa_id, observacoes=f"Prazo lido da mensagem: “{achado['trecho']}”. Confira na mensagem original.")
    print_log(f"{candidatura.get('empresa') or candidatura.get('vaga') or 'Candidatura'}: {descrever(achado)} entrou nas etapas do processo.")
    return etapa_id

def pendentes(momento=None, dias_depois=2):
    """Atividades ainda não feitas, com prazo de anteontem em diante (as atrasadas aparecem por dois dias, para você conferir)."""
    hoje = (momento or datetime.now()).date()
    inicio, fim = (hoje - timedelta(days=dias_depois)).isoformat(), (hoje + timedelta(days=366)).isoformat()
    return [e for e in cand_db.etapas_com_data(fim) if e["data_prevista"] >= inicio and e["situacao"] in ("Pendente", "Em andamento") and e_atividade(e["nome"])]

def rotulo_do_prazo(data_prevista, hoje=None):
    dias = prazos.dias_restantes(data_prevista, hoje)
    if dias is None:
        return ""
    if dias < 0:
        return "o prazo passou: confira se ainda dá"
    return {0: "vence hoje", 1: "vence amanhã"}.get(dias, f"faltam {dias} dias")
