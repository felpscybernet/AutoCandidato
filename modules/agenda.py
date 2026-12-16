"""Agenda no celular e promessas de retorno. A entrevista confirmada vira um link do Google Agenda já preenchido (data, local, telefone
do recrutador, o que levar) e um arquivo .ics para qualquer outra agenda, escrito à mão pelo formato RFC 5545. Quando o recrutador
promete retorno ('damos retorno até sexta', 'em 5 dias úteis'), a data fica guardada, contando dias úteis e os feriados nacionais e do
DF; se nada chegar até o dia útil seguinte, O que fazer hoje sugere um acompanhamento curto, uma vez por promessa (você aprova)."""
import os
import re
import time as relogio
import urllib.parse
from datetime import date, datetime, time, timedelta, timezone

from .utils import print_log, remover_acentos, linha_unica, formatar_telefone, normalizar_telefone, FORMATO_DATA_LOG
import modules.candidaturas as cand_db
import modules.notificacoes as notificacoes

PASTA = "agenda"  # Os .ics das entrevistas (ficam no seu PC; não vão para o GitHub)
DURACAO_PADRAO = timedelta(hours=1)
LEMBRETE = "-PT2H"  # O celular avisa 2 horas antes
PRODID = "-//AutoCandidato//Entrevistas//PT-BR"


# --- Google Agenda e .ics ---
def _utc(momento):
    """O horário do PC (Brasília) em UTC, no formato das agendas: 20261106T170000Z."""
    return momento.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

def detalhes_da_entrevista(entrevista, candidatura):
    """O texto do evento: vaga, empresa, contato do recrutador e o que levar."""
    destino = candidatura.get("destinatario") or ""
    contato = (formatar_telefone(normalizar_telefone(destino[len("whatsapp:"):])) if destino.startswith("whatsapp:")
               else destino if "@" in destino else "")
    partes = [f"Entrevista: {linha_unica(candidatura.get('vaga')) or 'vaga'}" + (f" na {linha_unica(candidatura.get('empresa'))}" if candidatura.get("empresa") else "")]
    if contato:
        partes.append(f"Contato do recrutador: {contato}")
    if entrevista.get("observacoes"):
        partes.append(linha_unica(entrevista["observacoes"])[:500])
    partes.append("Leve: documento com foto e currículo impresso. Chegue 15 minutos antes (online: teste o link 10 minutos antes).")
    partes.append("Criado pelo AutoCandidato.")
    return "\n".join(partes)

def _titulo(candidatura):
    return f"Entrevista: {linha_unica(candidatura.get('empresa')) or linha_unica(candidatura.get('vaga')) or 'vaga'}"

def link_google_agenda(entrevista, candidatura):
    """Link que abre o Google Agenda (no celular, o app) com o evento já preenchido."""
    inicio = entrevista["data_hora"] if isinstance(entrevista["data_hora"], datetime) else datetime.strptime(entrevista["data_hora"][:16], "%Y-%m-%d %H:%M")
    parametros = {"action": "TEMPLATE", "text": _titulo(candidatura), "dates": f"{_utc(inicio)}/{_utc(inicio + DURACAO_PADRAO)}",
                  "details": detalhes_da_entrevista(entrevista, candidatura), "location": linha_unica(entrevista.get("local")) or ""}
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(parametros, quote_via=urllib.parse.quote)

def _escapar(texto):
    return (texto or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")

def _dobrar(linha):
    """Linhas de no máximo 75 octetos; as seguintes começam com um espaço (RFC 5545, 3.1). Nunca corta um caractere no meio."""
    pedacos, atual, tamanho = [], "", 0
    for caractere in linha:
        octetos = len(caractere.encode("utf-8"))
        if tamanho + octetos > (75 if not pedacos else 74):
            pedacos.append(atual)
            atual, tamanho = "", 0
        atual += caractere
        tamanho += octetos
    pedacos.append(atual)
    return "\r\n ".join(pedacos)

def arquivo_ics(entrevista, candidatura, sequencia=0, cancelada=False, agora=None):
    """O evento em .ics (bytes). O UID é o mesmo para a mesma entrevista: remarcar (SEQUENCE maior) ou cancelar atualiza o evento que já
    está na agenda, em vez de criar outro."""
    inicio = entrevista["data_hora"] if isinstance(entrevista["data_hora"], datetime) else datetime.strptime(entrevista["data_hora"][:16], "%Y-%m-%d %H:%M")
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN", f"METHOD:{'CANCEL' if cancelada else 'PUBLISH'}",
              "BEGIN:VEVENT", f"UID:entrevista-{entrevista['id']}@autocandidato.local", f"SEQUENCE:{int(sequencia)}",
              f"DTSTAMP:{_utc(agora or datetime.now())}", f"DTSTART:{_utc(inicio)}", f"DTEND:{_utc(inicio + DURACAO_PADRAO)}",
              f"SUMMARY:{_escapar(_titulo(candidatura))}", f"DESCRIPTION:{_escapar(detalhes_da_entrevista(entrevista, candidatura))}"]
    if entrevista.get("local"):
        linhas.append(f"LOCATION:{_escapar(linha_unica(entrevista['local']))}")
    linhas.append(f"STATUS:{'CANCELLED' if cancelada else 'CONFIRMED'}")
    if not cancelada:
        linhas += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_escapar(_titulo(candidatura))}", f"TRIGGER:{LEMBRETE}", "END:VALARM"]
    linhas += ["END:VEVENT", "END:VCALENDAR"]
    return ("\r\n".join(_dobrar(linha) for linha in linhas) + "\r\n").encode("utf-8")


def entrevista_confirmada(entrevista_id, candidatura):
    """Você confirmou (ou remarcou) a entrevista: guarda o .ics e manda para o celular o link do Google Agenda (e o .ics pelo Telegram).
    Retorna o link."""
    entrevista = next((e for e in cand_db.entrevistas_da_candidatura(candidatura["id"]) if e["id"] == entrevista_id), None)
    if not entrevista:
        return ""
    link = link_google_agenda(entrevista, candidatura)
    conteudo = arquivo_ics(entrevista, candidatura, sequencia=int(relogio.time()))  # Cada nova versão tem SEQUENCE maior
    nome = f"entrevista_{entrevista_id}.ics"
    try:
        os.makedirs(PASTA, exist_ok=True)
        with open(os.path.join(PASTA, nome), "wb") as arquivo:
            arquivo.write(conteudo)
    except OSError as e:
        print_log(f"Agenda: não deu para guardar o {nome} ({e.__class__.__name__}).")
    quando = datetime.strptime(entrevista["data_hora"][:16], "%Y-%m-%d %H:%M")
    titulo = linha_unica(candidatura.get("empresa")) or linha_unica(candidatura.get("vaga")) or "Entrevista"
    notificacoes.notificar(f"📅 Entrevista confirmada: {titulo}", f"{quando:%d/%m/%Y às %H:%M}" + (f" — {linha_unica(entrevista['local'])}" if entrevista.get("local") else "")
                           + "".join(f"\n{aviso}" for aviso in avisos_de_choque({**entrevista, "id": entrevista_id}))
                           + f"\n\nPôr na agenda (abre o Google Agenda já preenchido):\n{link}", chave=f"agenda:{entrevista_id}:{entrevista['data_hora']}")
    try:
        import modules.telegram_bot as telegram  # Import local: o Telegram é opcional
        telegram.mandar_arquivo(nome, conteudo, f"📅 {titulo}: toque para pôr na agenda do celular")
    except Exception as e:  # O celular é um extra
        print_log(f"Agenda: o .ics não foi para o Telegram ({e.__class__.__name__}).")
    return link


# --- Horários livres para entrevista ---
DIAS_DA_SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_ABREVIADOS = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}
_FAIXA = re.compile(r"\b(seg|ter|qua|qui|sex|sab|dom)[a-z-]*(?:\s*(?:-|a|ate)\s*(seg|ter|qua|qui|sex|sab|dom)[a-z-]*)?\s*,?\s*(?:das\s+|de\s+)?"
                    r"(\d{1,2})(?:\s*[h:]\s*(\d{2})?)?\s*(?:h\s*)?(?:as|a|-|ate)\s*(\d{1,2})(?:\s*[h:]\s*(\d{2})?)?")
FOLGA_PRESENCIAL = timedelta(minutes=90)  # Trajeto antes e depois de uma entrevista presencial
FOLGA_ONLINE = timedelta(minutes=30)
DIAS_PARA_PROPOR = 10

def faixas_da_semana(texto):
    """'seg a sex 8h às 18h; sáb 8h às 12h' -> {0: [(8:00, 18:00)], ..., 5: [(8:00, 12:00)]}. O que não der para ler fica de fora."""
    faixas = {}
    for achado in _FAIXA.finditer(remover_acentos(texto or "").lower()):
        primeiro = _ABREVIADOS[achado.group(1)]
        ultimo = _ABREVIADOS[achado.group(2)] if achado.group(2) else primeiro
        inicio = time(int(achado.group(3)) % 24, int(achado.group(4) or 0) % 60)
        fim = time(int(achado.group(5)) % 24, int(achado.group(6) or 0) % 60)
        if fim <= inicio:
            continue
        dia = primeiro
        while True:
            faixas.setdefault(dia, []).append((inicio, fim))
            if dia == ultimo:
                break
            dia = (dia + 1) % 7
    return faixas

def _ocupado(entrevistas):
    """Os intervalos já ocupados por entrevistas marcadas ou a confirmar, com a folga do trajeto."""
    intervalos = []
    for e in entrevistas:
        if e["status"] not in (cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_A_CONFIRMAR):
            continue
        inicio = datetime.strptime(e["data_hora"][:16], "%Y-%m-%d %H:%M")
        folga = FOLGA_ONLINE if remover_acentos(e.get("modalidade") or "").lower().startswith("online") else FOLGA_PRESENCIAL
        intervalos.append((inicio - folga, inicio + DURACAO_PADRAO + folga))
    return intervalos

def horarios_livres(quantos=2, a_partir_de=None, cfg=None, dias=DIAS_PARA_PROPOR):
    """Os próximos horários livres para propor (um por dia, a partir de amanhã), pela sua agenda da semana, sem feriado e sem bater com
    outra entrevista. Lista vazia quando a agenda não foi preenchida."""
    import modules.config_manager as config_mgr  # Import local: a agenda também é usada sem as configurações
    cfg = cfg or config_mgr.get_config()
    faixas = faixas_da_semana(cfg.get("minha_agenda_semana"))
    if not faixas:
        return []
    agora = a_partir_de or datetime.now()
    ocupado = _ocupado(cand_db.entrevistas_desde(agora - timedelta(hours=3)))
    livres = []
    for passo in range(1, dias + 1):
        dia = agora.date() + timedelta(days=passo)
        if dia in feriados(dia.year):
            continue
        for inicio, fim in sorted(faixas.get(dia.weekday(), [])):
            momento = datetime.combine(dia, time(inicio.hour + (inicio.minute > 0), 0)) if inicio.minute else datetime.combine(dia, inicio)
            achou = None
            while momento + DURACAO_PADRAO <= datetime.combine(dia, fim):
                if not any(comeco < momento + DURACAO_PADRAO and momento < termino for comeco, termino in ocupado) and not no_horario_de_trabalho(momento, cfg=cfg):
                    achou = momento
                    break
                momento += timedelta(hours=1)
            if achou:
                livres.append(achou)
                break  # Um por dia: as opções ficam em dias diferentes
        if len(livres) >= quantos:
            break
    return livres

def no_horario_de_trabalho(inicio, duracao=DURACAO_PADRAO, cfg=None):
    """O compromisso (que começa em 'inicio') invade o seu horário de trabalho (Configurações > Seus dados)?"""
    import modules.config_manager as config_mgr  # Import local: a agenda também é usada sem as configurações
    faixas = faixas_da_semana((cfg or config_mgr.get_config()).get("meu_horario_de_trabalho"))
    return any(inicio < datetime.combine(inicio.date(), fim) and inicio + duracao > datetime.combine(inicio.date(), abre)
               for abre, fim in faixas.get(inicio.weekday(), []))

def avisos_de_choque(entrevista, cfg=None):
    """['⚠ ...']: a entrevista cai no horário do trabalho ou bate com outra entrevista. Lista vazia quando está tudo livre."""
    import modules.config_manager as config_mgr
    cfg = cfg or config_mgr.get_config()
    inicio = datetime.strptime(entrevista["data_hora"][:16], "%Y-%m-%d %H:%M")
    avisos = []
    if no_horario_de_trabalho(inicio, cfg=cfg):
        avisos.append(f"⚠ Cai no seu horário de trabalho ({cfg.get('meu_horario_de_trabalho')}): combine outro horário ou a sua saída.")
    for a, b in conflitos(inicio - timedelta(hours=3)):
        if entrevista.get("id") in (a["id"], b["id"]):
            outra = b if a["id"] == entrevista.get("id") else a
            avisos.append(f"⚠ Bate com a entrevista de {linha_unica(outra.get('empresa') or outra.get('vaga')) or 'outra vaga'} às {outra['data_hora'][11:16]}.")
    return avisos

def descrever_horario(momento):
    """'quinta, 06/11, às 14h' (ou 'às 14h30')."""
    hora = f"{momento.hour}h" + (f"{momento.minute:02d}" if momento.minute else "")
    return f"{DIAS_DA_SEMANA[momento.weekday()]}, {momento:%d/%m}, às {hora}"

def conflitos(a_partir_de=None):
    """[(entrevista, outra)] marcadas ou a confirmar que se sobrepõem, contando o trajeto das presenciais."""
    agora = a_partir_de or datetime.now()
    entrevistas = [e for e in cand_db.entrevistas_desde(agora) if e["status"] in (cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_A_CONFIRMAR)]
    pares = []
    for i, e in enumerate(entrevistas):
        (inicio_e, fim_e), = _ocupado([e])
        for outra in entrevistas[i + 1:]:
            (inicio_o, fim_o), = _ocupado([outra])
            if inicio_e < fim_o and inicio_o < fim_e and e["candidatura_id"] != outra["candidatura_id"]:
                pares.append((e, outra))
    return pares

def texto_de_confirmacao(entrevista, nome=""):
    quando = datetime.strptime(entrevista["data_hora"][:16], "%Y-%m-%d %H:%M")
    hora = f"{quando.hour}h" + (f"{quando.minute:02d}" if quando.minute else "")
    return f"Bom dia! Confirmo minha presença na entrevista de hoje às {hora}. Obrigado(a)!" + (f" {nome}" if nome else "")

def entrevistas_de_hoje(agora=None):
    agora = agora or datetime.now()
    return [e for e in cand_db.entrevistas_desde(agora.replace(hour=0, minute=0, second=0, microsecond=0))
            if e["status"] == cand_db.ENTREVISTA_AGENDADA and e["data_hora"][:10] == agora.strftime("%Y-%m-%d") and e["data_hora"][11:16] > agora.strftime("%H:%M")]

def avisar_entrevistas_de_hoje(agora=None):
    """A partir das 7h do dia: o resumo de cada entrevista de hoje, com o rascunho de confirmação (uma vez por entrevista). Retorna quantas."""
    agora = agora or datetime.now()
    if agora.hour < 7:
        return 0
    avisadas = 0
    for e in entrevistas_de_hoje(agora):
        chave = f"resumo_entrevista:{e['id']}:{e['data_hora']}"
        if cand_db.meta_obter(chave):
            continue
        cand_db.meta_salvar(chave, agora.strftime(FORMATO_DATA_LOG))
        titulo = linha_unica(e.get("empresa")) or linha_unica(e.get("vaga")) or "Entrevista"
        quando = datetime.strptime(e["data_hora"][:16], "%Y-%m-%d %H:%M")
        notificacoes.notificar(f"📅 Hoje: {titulo} às {quando:%H:%M}", (f"Local: {linha_unica(e['local'])}\n" if e.get("local") else "")
                               + ("Presencial: saia com folga para o trajeto e chegue 15 minutos antes.\n" if not (e.get("modalidade") or "").lower().startswith("online")
                                  else "Online: teste o link e a câmera 10 minutos antes.\n")
                               + "".join(f"{aviso}\n" for aviso in avisos_de_choque(e))
                               + f"\nRascunho para confirmar com o recrutador (Início > Responder recrutador):\n{texto_de_confirmacao(e)}",
                               chave=chave)
        avisadas += 1
    return avisadas


# --- Dias úteis e feriados ---
def _pascoa(ano):
    """Domingo de Páscoa (algoritmo anônimo gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = (h + l - 7 * m + 114) % 31 + 1
    return date(ano, mes, dia)

def feriados(ano):
    """Feriados nacionais e do DF (com o Carnaval e o Corpus Christi, em que quase nenhuma empresa responde)."""
    pascoa = _pascoa(ano)
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (11, 30), (12, 25)]  # 30/11: Dia do Evangélico (DF)
    moveis = [pascoa - timedelta(days=48), pascoa - timedelta(days=47), pascoa - timedelta(days=2), pascoa + timedelta(days=60)]
    return {date(ano, mes, dia) for mes, dia in fixos} | set(moveis)

def dia_util(dia):
    return dia.weekday() < 5 and dia not in feriados(dia.year)

def somar_dias_uteis(dia, quantos):
    while quantos > 0:
        dia += timedelta(days=1)
        quantos -= dia_util(dia)
    return dia

def proximo_dia_util(dia):
    dia += timedelta(days=1)
    while not dia_util(dia):
        dia += timedelta(days=1)
    return dia


# --- Promessas de retorno ---
_FALA_DE_RETORNO = re.compile(r"\b(?:retorno|retornar|retornaremos|retornamos|daremos|entraremos em contato|entramos em contato|resposta|feedback|"
                              r"devolutiva|aviso|avisaremos|avisamos|resultado|posicionamento)\b")
_DIAS_DA_SEMANA = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}
_ATE_DIA_DA_SEMANA = re.compile(r"\bate (?:a |o )?(?:proxima |proximo )?(segunda|terca|quarta|quinta|sexta|sabado|domingo)(?:-feira| feira)?\b")
_EM_DIAS = re.compile(r"\b(?:em|em ate|dentro de|nos proximos|no prazo de|prazo de|ate)\s+(\d{1,2})\s+dias?(\s+uteis)?\b")
_ATE_DATA = re.compile(r"\bate (?:o )?(?:dia )?(\d{1,2})(?:/(\d{1,2}))?\b")
_NUMEROS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "dez": 10, "quinze": 15}

def prazo_prometido(texto, agora=None):
    """Até quando o recrutador prometeu retorno, ou None. Só vale quando a mensagem fala de retorno ('damos retorno até sexta',
    'entraremos em contato em 5 dias úteis', 'semana que vem damos uma resposta', 'até o fim do mês')."""
    agora = agora or datetime.now()
    hoje = agora.date()
    t = remover_acentos(texto or "").lower()
    for palavra, numero in _NUMEROS.items():
        t = re.sub(rf"\b{palavra}\b(?=\s+dias?\b)", str(numero), t)
    if not _FALA_DE_RETORNO.search(t):
        return None
    achado = _EM_DIAS.search(t)
    if achado:
        quantos = int(achado.group(1))
        return somar_dias_uteis(hoje, quantos) if achado.group(2) else hoje + timedelta(days=quantos)
    achado = _ATE_DIA_DA_SEMANA.search(t)
    if achado:
        alvo = _DIAS_DA_SEMANA[achado.group(1)]
        return hoje + timedelta(days=(alvo - hoje.weekday()) % 7 or 7)
    if re.search(r"\bate amanha\b", t):
        return hoje + timedelta(days=1)
    if re.search(r"\b(?:ate o |ate |no )?(?:fim|final) (?:do|deste) mes\b", t):
        proximo = date(hoje.year + (hoje.month == 12), hoje.month % 12 + 1, 1)
        return proximo - timedelta(days=1)
    if re.search(r"\b(?:semana que vem|proxima semana)\b", t):
        return hoje + timedelta(days=(4 - hoje.weekday()) % 7 + 7) if hoje.weekday() <= 4 else hoje + timedelta(days=(4 - hoje.weekday()) % 7)
    if re.search(r"\b(?:fim|final) (?:da|desta) semana\b", t):
        return hoje + timedelta(days=(4 - hoje.weekday()) % 7)
    achado = _ATE_DATA.search(t)
    if achado:
        dia, mes = int(achado.group(1)), int(achado.group(2) or hoje.month)
        try:
            prazo = date(hoje.year, mes, dia)
        except ValueError:
            return None
        if prazo < hoje:
            prazo = date(hoje.year + 1, mes, dia) if achado.group(2) else date(hoje.year + (mes == 12), mes % 12 + 1, min(dia, 28))
        return prazo
    return None

def registrar_promessa(candidatura, texto, recebida_em=None, message_id=""):
    """Resposta nova do recrutador: guarda até quando ele prometeu retorno. Qualquer resposta nova cumpre a promessa anterior (e pode
    trazer outra). Retorna a data prometida ou None."""
    prazo = prazo_prometido(texto, recebida_em if isinstance(recebida_em, datetime) else None)
    cand_db.promessa_salvar(candidatura["id"], prazo.isoformat() if prazo else "")
    if prazo:
        cand_db.registrar_evento_unico(candidatura["id"], "nota", f"📅 Prometeram retorno até {prazo:%d/%m/%Y}", f"promessa:{message_id or prazo.isoformat()}")
        print_log(f"Retorno prometido por {linha_unica(candidatura.get('empresa')) or 'recrutador'} até {prazo:%d/%m}: se nada chegar, O que fazer hoje lembra você.")
    return prazo

def promessas_vencidas(hoje=None):
    """[(candidatura, prazo)] cujo retorno prometido não veio até o dia útil seguinte ao prazo."""
    hoje = hoje or date.today()
    vencidas = []
    for c in cand_db.promessas_em_aberto():
        try:
            prazo = date.fromisoformat(c["retorno_prometido"])
        except ValueError:
            continue
        if hoje >= cobrar_a_partir_de(prazo):
            vencidas.append((c, prazo))
    return vencidas

def cobrar_a_partir_de(prazo):
    """O retorno prometido não veio: o acompanhamento entra no dia útil seguinte ao prazo."""
    return proximo_dia_util(prazo)

def texto_de_acompanhamento(candidatura, prazo, nome=""):
    """Mensagem curta e educada, sem cobrança: lembra o que foi dito e reforça o interesse."""
    vaga = linha_unica(candidatura.get("vaga")) or "a vaga"
    quando = f"até {prazo:%d/%m}" if isinstance(prazo, date) else "nestes dias"
    return (f"Olá! Tudo bem? Vocês comentaram que dariam um retorno {quando} sobre a vaga de {vaga}. Continuo com muito interesse e à "
            f"disposição para qualquer etapa. Obrigado(a)!" + (f" {nome}" if nome else ""))
