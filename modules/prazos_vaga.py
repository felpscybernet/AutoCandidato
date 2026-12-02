"""Prazo e urgência das vagas, tirados do próprio anúncio. Uma vaga com prazo curto ou contratação imediata fura a fila."""
import re
from datetime import date, datetime, timedelta

from .utils import remover_acentos

MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10,
         "novembro": 11, "dezembro": 12}
DIAS_DA_SEMANA = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}
DIAS_DE_PRAZO_CURTO = 2  # A vaga que vence até aqui ganha pontos na fila
_MES = "|".join(MESES)
_DIA = "|".join(DIAS_DA_SEMANA)
_ANTES = r"(?:\bate\s+(?:o\s+|a\s+)?(?:dia\s+)?|\bprazo\b[^.\n]{0,25}?|\bencerra\w*\b[^.\n]{0,25}?|\bvalid[oa]\b[^.\n]{0,25}?|\bvalidade\b[^.\n]{0,25}?)"
_DATA = r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?(?!\d)"  # O (?!\d) separa 02.10 de 2.100 ('salário até 2.100,00')
_NUMERICA = re.compile(_ANTES + _DATA)
_POR_EXTENSO = re.compile(_ANTES + rf"(\d{{1,2}})\s+de\s+({_MES})")
_HOJE_OU_AMANHA = re.compile(r"\b(?:ate|somente|apenas|so)\s+(hoje|amanha)\b")
_DIA_DA_SEMANA = re.compile(rf"\bate\s+(?:a\s+|o\s+|esta\s+|essa\s+|proxima\s+)?({_DIA})\b")
_FAIXA_DE_DIAS = re.compile(rf"(?:{_DIA})(?:-feira)?\s*$")  # 'de segunda até sexta' é o horário, não um prazo
_SO_O_DIA = re.compile(r"\bate\s+(?:o\s+)?dia\s+(\d{1,2})\b(?![/.-]\d|\s+de\s)")
_ESTA_SEMANA = re.compile(r"\bate\s+(?:o\s+fim\s+d[ae]\s+)?(?:esta|essa)\s+semana\b")
# Estas duas, só para a entrega pessoal: 'dia 05/11, às 9h' e (4.22.0) 'ENTREVISTA: 16/11 (SEGUNDA) às 09:30' ou 'entrevista amanhã, 05/11'
_DATA_DO_EVENTO = re.compile(r"\b(?:dia\s+|data:?\s+|entrevistas?\b[^\n\d]{0,15})" + _DATA)
_DATA_COMPLETA = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b")  # 'Feirão de Oportunidades, 30/10/2026, das 09h às 14h'
_URGENTE = re.compile(r"\b(urgente|urgencia|contratacao imediata|admissao imediata|inicio imediato|vaga imediata|inicio (?:hoje|amanha)|"
                      r"comecar (?:hoje|amanha|imediatamente)|entrevistas? (?:hoje|amanha)|ultimas vagas|poucas vagas)\b")


def _montar(dia, mes, ano, hoje):
    """A data do anúncio. Sem ano, vale o ano atual, a não ser que ela já tenha passado há bastante tempo."""
    try:
        data = date(ano or hoje.year, mes, dia)
        if ano is None and data < hoje - timedelta(days=60):
            data = date(hoje.year + 1, mes, dia)
    except ValueError:  # Não era uma data: 'até 20-30 anos'
        return None
    return data

def _ano(texto):
    if not texto:
        return None
    return int(texto) + (2000 if len(texto) == 2 else 0)

def _numerica(achado, hoje):
    return _montar(int(achado[1]), int(achado[2]), _ano(achado[3]), hoje)

def _por_extenso(achado, hoje):
    return _montar(int(achado[1]), MESES[achado[2]], None, hoje)

def _hoje_ou_amanha(achado, hoje):
    return hoje + timedelta(days=1 if achado[1] == "amanha" else 0)

def _dia_da_semana(achado, hoje):
    if _FAIXA_DE_DIAS.search(achado.string[:achado.start()]):
        return None
    return hoje + timedelta(days=(DIAS_DA_SEMANA[achado[1]] - hoje.weekday()) % 7)

def _so_o_dia(achado, hoje):
    dia, mes, ano = int(achado[1]), hoje.month, hoje.year
    if dia < hoje.day:
        mes, ano = (1, ano + 1) if mes == 12 else (mes + 1, ano)
    return _montar(dia, mes, ano, hoje)

def _esta_semana(achado, hoje):
    return hoje + timedelta(days=6 - hoje.weekday())

def _data_completa(achado, hoje):
    inicio, fim = achado.string.rfind("\n", 0, achado.start()) + 1, achado.string.find("\n", achado.end())
    linha = achado.string[inicio:None if fim < 0 else fim].strip()
    return None if len(linha) <= len(achado[0]) + 6 else _numerica(achado, hoje)  # Linha só com a data: é o dia em que o anúncio saiu

_LEITORES = ((_NUMERICA, _numerica), (_POR_EXTENSO, _por_extenso), (_HOJE_OU_AMANHA, _hoje_ou_amanha), (_DIA_DA_SEMANA, _dia_da_semana),
             (_SO_O_DIA, _so_o_dia), (_ESTA_SEMANA, _esta_semana))

def extrair_prazo(texto, hoje=None, presencial=False):
    """(data, trecho do anúncio que diz isso), ou (None, ''). Só conta o que está escrito: sem prazo no texto, não há prazo."""
    hoje = hoje or date.today()
    base = remover_acentos(texto or "").lower()
    for padrao, ler in _LEITORES + (((_DATA_DO_EVENTO, _numerica), (_DATA_COMPLETA, _data_completa)) if presencial else ()):
        for achado in padrao.finditer(base):
            data = ler(achado, hoje)
            if data:
                return data, achado[0].strip()
    return None, ""

def urgencia(texto):
    """O trecho que mostra pressa ('contratacao imediata'), ou ''."""
    achado = _URGENTE.search(remover_acentos(texto or "").lower())
    return achado[0] if achado else ""

def dias_restantes(prazo, hoje=None):
    """Dias até o prazo (texto AAAA-MM-DD), negativo se já passou, ou None se não houver prazo."""
    if not prazo:
        return None
    return (datetime.strptime(prazo, "%Y-%m-%d").date() - (hoje or date.today())).days

def tem_pressa(vaga, hoje=None):
    """Urgente, ou vence hoje ou amanhã: a vaga não espera a janela da fila."""
    return bool(vaga.get("urgente")) or dias_restantes(vaga.get("prazo"), hoje) in (0, 1)

def rotulo(prazo, urgente=False, hoje=None):
    """Texto curto para a tabela."""
    dias = dias_restantes(prazo, hoje)
    if dias is None:
        texto = ""
    elif dias < 0:
        texto = "Venceu"
    else:
        texto = {0: "Vence hoje", 1: "Vence amanhã"}.get(dias, f"{dias} dias")
    return " ".join(p for p in ("🔥" if urgente else "", texto) if p) or "—"
