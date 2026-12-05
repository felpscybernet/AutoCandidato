"""Entrevistas: data e hora sugeridas a partir da resposta do recrutador (sempre para você confirmar) e preparação com
perguntas para treinar, com sugestões de resposta baseadas só no seu currículo e no anúncio."""
import re
from datetime import date, datetime, time, timedelta

from .utils import print_log, remover_acentos
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.ia_cliente as ia

_DIAS_DA_SEMANA = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}
_DATA = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
_DIA_DO_MES = re.compile(r"\bdia\s+(\d{1,2})\b")
_DIA_DA_SEMANA = re.compile(r"\b(segunda|terca|quarta|quinta|sexta|sabado|domingo)(?:-feira| feira)?\b")
# Hora: "14h", "8h30", "9:30" ou "às 9". Número solto (salário, escala 12x36, "44 horas") não é hora.
_HORA = re.compile(r"(?P<prefixo>\b(?:as|a partir das)\s+)?\b(?P<h>\d{1,2})\s*(?P<sep>h|:|horas\b)?\s*(?P<m>\d{2})?(?!\d)(?!\s*/)")
JANELA_DA_ENTREVISTA = 100  # Caracteres depois de 'entrevista' onde costumam estar o dia e a hora dela
# Convite em duas mensagens ('Amanhã você pode vir aqui?' e, 2 minutos depois, 'Pode vir as 8h?', em 03/12/2026): a parte que chegou
# primeiro espera a outra por este tempo
HORAS_PARA_JUNTAR = 3
_FIM_DA_FRASE = re.compile(r"[.!?](?=\s|$)|\n")


def sugerir_data(texto, agora=None):
    """(data, hora) de uma entrevista escrita no texto: '31/10 às 9:30', 'quinta-feira às 14h', 'amanhã 10h'.
    Só o que estiver explícito: cada parte que não aparecer volta como None. Primeiro o que vem logo depois de cada 'entrevista': em
    05/11/2026 o convite tinha o horário de trabalho (12h30) antes de '...uma entrevista amanhã, 05/11, às 10h?', e em 13/11/2026 o anúncio
    tinha 'Horário: 04:00 às 13:00' antes de 'ENTREVISTA: 16/11 às 09:30'."""
    t = remover_acentos(texto or "").lower()
    parcial = None
    for achado in re.finditer("entrevista", t):
        janela = t[achado.start():achado.start() + JANELA_DA_ENTREVISTA]
        fim = _FIM_DA_FRASE.search(janela, len("entrevista"))  # Só a frase da entrevista: 'uma entrevista. Horário: das 12h30...' não
        dia, hora = _sugerir_data(janela[:fim.end()] if fim else janela, agora)
        if dia and hora:
            return dia, hora
        if (dia or hora) and parcial is None:
            parcial = (dia, hora)
    dia, hora = _sugerir_data(texto, agora)
    return (parcial[0] or dia, parcial[1] or hora) if parcial else (dia, hora)

def _sugerir_data(texto, agora=None):
    agora = agora or datetime.now()
    hoje = agora.date()
    t = remover_acentos(texto or "").lower()
    dia = None
    achado = _DATA.search(t)
    if achado:
        ano = int(achado.group(3)) if achado.group(3) else hoje.year
        ano += 2000 if ano < 100 else 0
        try:
            dia = date(ano, int(achado.group(2)), int(achado.group(1)))
            if not achado.group(3) and dia < hoje - timedelta(days=1):
                dia = dia.replace(year=ano + 1)  # "05/01" escrito em dezembro é janeiro do ano que vem
        except ValueError:
            dia = None
    if dia is None:
        if "depois de amanha" in t:
            dia = hoje + timedelta(days=2)
        elif "amanha" in t:
            dia = hoje + timedelta(days=1)
        elif re.search(r"\bhoje\b", t):
            dia = hoje
        elif _DIA_DA_SEMANA.search(t):
            alvo = _DIAS_DA_SEMANA[_DIA_DA_SEMANA.search(t).group(1)]
            dia = hoje + timedelta(days=(alvo - hoje.weekday()) % 7 or 7)  # O próximo (não hoje)
        elif _DIA_DO_MES.search(t):
            numero = int(_DIA_DO_MES.search(t).group(1))
            for meses in (0, 1):
                mes, ano = (hoje.month + meses - 1) % 12 + 1, hoje.year + (hoje.month + meses > 12)
                try:
                    candidato = date(ano, mes, numero)
                except ValueError:
                    continue
                if candidato >= hoje:
                    dia = candidato
                    break
    hora = None
    for h in _HORA.finditer(t):
        if not (h.group("prefixo") or h.group("sep")):
            continue
        horas, minutos = int(h.group("h")), int(h.group("m") or 0)
        if 6 <= horas <= 22 and minutos < 60:
            hora = time(horas, minutos)
            break
    return dia, hora

def _juntar_com_a_anterior(candidatura_id, dia, hora, recebida_em):
    """Só o dia ou só a hora: junta com a parte que veio numa mensagem anterior da mesma candidatura (até HORAS_PARA_JUNTAR horas antes)
    ou guarda esta parte esperando a outra. Com dia e hora na mesma mensagem (ou sem nenhum dos dois), nada muda."""
    if bool(dia) == bool(hora):
        return dia, hora
    chave = f"entrevista_parcial:{candidatura_id}"
    guardada = (cand_db.meta_obter(chave) or "").split("|")
    if len(guardada) == 3 and guardada[0] >= f"{recebida_em - timedelta(hours=HORAS_PARA_JUNTAR):%Y-%m-%d %H:%M:%S}":
        dia = dia or (date.fromisoformat(guardada[1]) if guardada[1] else None)
        hora = hora or (time.fromisoformat(guardada[2]) if guardada[2] else None)
    cand_db.meta_salvar(chave, "" if dia and hora else
                        f"{recebida_em:%Y-%m-%d %H:%M:%S}|{dia.isoformat() if dia else ''}|{hora.strftime('%H:%M') if hora else ''}")
    return dia, hora

def sugerir_entrevista(candidatura_id, texto, recebida_em=None, remetente=""):
    """Resposta de entrevista com dia e hora escritos (na mesma mensagem ou em duas seguidas): cria a entrevista 'A confirmar' (se ainda
    não houver uma marcada para depois). Retorna a entrevista criada ou None."""
    recebida_em = recebida_em or datetime.now()
    dia, hora = _juntar_com_a_anterior(candidatura_id, *sugerir_data(texto, recebida_em), recebida_em)
    if not (dia and hora):
        return None
    data_hora = datetime.combine(dia, hora)
    if data_hora < recebida_em:
        return None
    referencia = recebida_em.strftime("%Y-%m-%d %H:%M")  # A que já passou não trava a nova (em 03/12/2026, a 'A confirmar' de 26/11 travava)
    marcadas = [e for e in cand_db.entrevistas_da_candidatura(candidatura_id)
                if e["status"] in (cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_A_CONFIRMAR) and (e["data_hora"] or "") >= referencia]
    if marcadas:
        return None
    observacoes = f"Sugerida pela resposta de {remetente or 'recrutador'}. Confira o dia, a hora e o local e confirme."
    # A sugestão antiga que já passou sem ser confirmada vira esta: sem duas 'A confirmar' na mesma candidatura
    antiga = next((e["id"] for e in cand_db.entrevistas_da_candidatura(candidatura_id)
                   if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR and (e["data_hora"] or "") < referencia), None)
    entrevista_id = cand_db.agendar_entrevista(candidatura_id, data_hora, observacoes=observacoes,
                                               status=cand_db.ENTREVISTA_A_CONFIRMAR, entrevista_id=antiga)
    print_log(f"Entrevista sugerida para {data_hora:%d/%m/%Y %H:%M} (confirme em Candidaturas).")
    return {"id": entrevista_id, "data_hora": data_hora}


# --- Preparação ---
SCHEMA_PREPARACAO = {"type": "OBJECT", "properties": {
    "resumo_vaga": {"type": "STRING", "description": "2 ou 3 frases sobre a vaga, só com o que está no anúncio"},
    "perguntas": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "pergunta": {"type": "STRING"},
        "como_responder": {"type": "STRING", "description": "Sugestão de resposta usando só fatos do currículo"}},
        "required": ["pergunta", "como_responder"]}},
    "perguntas_para_o_recrutador": {"type": "ARRAY", "items": {"type": "STRING"}},
    "estudar": {"type": "ARRAY", "items": {"type": "STRING"}},
    "dicas_do_dia": {"type": "ARRAY", "items": {"type": "STRING"}}},
    "required": ["resumo_vaga", "perguntas", "perguntas_para_o_recrutador", "estudar", "dicas_do_dia"]}

PERGUNTAS_GERAIS = [
    ("Fale um pouco sobre você.", "Em 1 minuto: formação, experiências principais e por que quer esta vaga."),
    ("Por que você quer trabalhar aqui?", "Ligue o que a vaga pede ao que você já fez e mostre que leu o anúncio."),
    ("Quais são seus pontos fortes? E um ponto a melhorar?", "Um ponto forte com exemplo real; um ponto a melhorar e o que faz para melhorar."),
    ("Conte uma situação difícil que você resolveu.", "Situação, o que você fez e o resultado (exemplo real do currículo)."),
    ("Qual é a sua disponibilidade de horário?", "Seja claro sobre horários, escala e início."),
]
PERGUNTAS_DO_TIPO = {
    categorias.TI: [("Explique um projeto que você fez.", "Escolha um projeto do currículo: o problema, as tecnologias e o resultado."),
                    ("Como você resolveria um computador sem acesso à internet?", "Passo a passo: cabo/Wi-Fi, IP, DNS, reiniciar o roteador, testar outro aparelho."),
                    ("Como você aprende uma tecnologia nova?", "Documentação, prática em projeto pequeno e exemplo de algo que aprendeu sozinho.")],
    categorias.ADMINISTRATIVO: [("Como você organiza suas tarefas e prazos?", "Lista de prioridades, agenda e conferência antes de entregar."),
                                ("Quais programas do Pacote Office você usa?", "Diga o que já fez de verdade em Excel e Word."),
                                ("Como você lida com informações sigilosas?", "Discrição, acesso só a quem precisa e cuidado com documentos.")],
    categorias.ATENDIMENTO: [("Como você atende um cliente irritado?", "Escutar, ter calma, entender o problema e resolver ou encaminhar."),
                             ("Já trabalhou com metas?", "Exemplo real de objetivo que você cumpriu (aulas, atendimentos...)."),
                             ("Como explica algo para quem tem dificuldade?", "Linguagem simples, paciência e confirmar se a pessoa entendeu.")],
    categorias.OPERACIONAL: [("Você tem disponibilidade para escala ou turnos?", "Responda com sinceridade sobre horários e deslocamento."),
                             ("Como você evita erros na conferência de mercadorias?", "Atenção, conferir duas vezes e seguir o procedimento da empresa."),
                             ("Está acostumado a trabalho físico ou em pé?", "Seja sincero e mostre disposição.")],
}
PERGUNTAS_PARA_O_RECRUTADOR = ["Como é um dia normal nessa função?", "Quais são os próximos passos do processo seletivo?",
                               "O que vocês esperam de quem entra nos primeiros meses?", "Como é a equipe com quem vou trabalhar?"]
DICAS_DO_DIA = ["Chegue 15 minutos antes (se for online, teste o link e a câmera 10 minutos antes).",
                "Leve documento com foto e o currículo impresso.", "Releia o anúncio e o seu currículo antes de sair.",
                "Treine em voz alta a resposta de 'fale sobre você' (1 minuto)."]


def formatar_preparacao(dados, candidatura):
    """Texto pronto para ler na tela (e guardar na candidatura)."""
    vaga = candidatura.get("vaga") or "vaga"
    empresa = candidatura.get("empresa")
    linhas = [f"PREPARAÇÃO PARA A ENTREVISTA — {vaga}" + (f" ({empresa})" if empresa else ""),
              "As perguntas são uma simulação para você treinar, não o roteiro da empresa.", ""]
    if dados.get("resumo_vaga"):
        linhas += ["SOBRE A VAGA", dados["resumo_vaga"].strip(), ""]
    linhas.append("PERGUNTAS PARA TREINAR")
    for i, p in enumerate(dados.get("perguntas") or [], start=1):
        linhas += [f"{i}. {p.get('pergunta', '').strip()}", f"   ➜ Como responder: {p.get('como_responder', '').strip()}"]
    for titulo, chave in (("PERGUNTAS PARA FAZER AO RECRUTADOR", "perguntas_para_o_recrutador"), ("O QUE ESTUDAR ANTES", "estudar"),
                          ("NO DIA DA ENTREVISTA", "dicas_do_dia")):
        itens = [str(i).strip() for i in dados.get(chave) or [] if str(i).strip()]
        if itens:
            linhas += ["", titulo] + [f"• {item}" for item in itens]
    return "\n".join(linhas).strip()

def roteiro_local(candidatura, categoria=""):
    """Preparação sem IA: perguntas comuns e as do tipo da vaga."""
    perguntas = PERGUNTAS_GERAIS + PERGUNTAS_DO_TIPO.get(categoria, [])
    estudar = ["Releia o anúncio e marque cada requisito que você atende (com um exemplo).",
               "Pesquise a empresa: o que faz, onde fica e como chegar."]
    return {"resumo_vaga": "", "perguntas": [{"pergunta": p, "como_responder": r} for p, r in perguntas],
            "perguntas_para_o_recrutador": PERGUNTAS_PARA_O_RECRUTADOR, "estudar": estudar, "dicas_do_dia": DICAS_DO_DIA}

def preparar_entrevista(candidatura, texto_curriculo=""):
    """Roteiro de preparação (texto) e a fonte ('ia' ou 'local'). Com IA: resumo da vaga, perguntas prováveis com
    sugestão de resposta baseada no seu currículo, perguntas para o recrutador, o que estudar e dicas para o dia."""
    categoria = candidatura.get("categoria") or categorias.classificar(candidatura.get("vaga"), candidatura.get("texto_vaga"))
    if ia.ia_configurada() and (candidatura.get("texto_vaga") or candidatura.get("vaga")):
        prompt = ("Você é um orientador de carreira. Prepare o candidato para a entrevista desta vaga, em português do Brasil.\n"
                  "Regras:\n"
                  "- As perguntas são uma simulação para treinar; não diga que a empresa vai fazer essas perguntas.\n"
                  "- As sugestões de resposta usam SOMENTE fatos do currículo. Se o currículo não tiver algo que a vaga pede, "
                  "sugira responder com honestidade e mostrar vontade de aprender. Não invente experiências.\n"
                  "- 8 perguntas (comportamentais, da função e situacionais), 4 perguntas para o candidato fazer ao "
                  "recrutador, 3 a 6 tópicos para estudar e 4 dicas práticas para o dia.\n"
                  f"- {categorias.ORIENTACAO.get(categoria, '')}\n\n"
                  f"CARGO: {candidatura.get('vaga') or '(não informado)'}\nEMPRESA: {candidatura.get('empresa') or '(não informada)'}\n\n"
                  f"ANÚNCIO:\n```\n{(candidatura.get('texto_vaga') or '')[:6000]}\n```\n\n"
                  f"CURRÍCULO:\n```\n{(texto_curriculo or '')[:12000]}\n```")
        try:
            return formatar_preparacao(ia.gerar_json([{"text": prompt}], SCHEMA_PREPARACAO, temperature=0.5, timeout=120),
                                       candidatura), "ia"
        except ia.IAErro as e:
            print_log(f"Preparação com IA indisponível ({e}). Usando o roteiro geral.")
    return formatar_preparacao(roteiro_local(candidatura, categoria), candidatura), "local"


# --- Treino de entrevista (uma pergunta por vez, com avaliação da sua resposta) ---
SCHEMA_AVALIACAO = {"type": "OBJECT", "properties": {
    "nota": {"type": "INTEGER", "description": "De 0 a 10"},
    "pontos_fortes": {"type": "STRING"},
    "melhorar": {"type": "STRING"},
    "resposta_sugerida": {"type": "STRING", "description": "Versão melhorada, só com fatos do currículo e da resposta"}},
    "required": ["nota", "pontos_fortes", "melhorar", "resposta_sugerida"]}
DICA_DO_DIARIO = "Você anotou isto na sua última entrevista: treine até sair natural."
_PERGUNTA_DO_ROTEIRO = re.compile(r"(?m)^\d+\.\s+(.+?)\s*\n\s+➜ Como responder:\s+(.+?)\s*$")
_FALA_DE_SI = re.compile(r"(?i)\b(eu|fiz|resolvi|aprendi|organizei|atendi|criei|ajudei|desenvolvi|consegui|trabalhei)\b")


def perguntas_para_treinar(candidatura):
    """[(pergunta, dica)]: as do roteiro salvo em 'Preparar entrevista' (feitas para esta vaga) ou, sem roteiro, as
    perguntas comuns e as do tipo da vaga."""
    anotadas = [(p, DICA_DO_DIARIO) for p in _perguntas_do_diario(candidatura.get("id"))]
    achadas = _PERGUNTA_DO_ROTEIRO.findall(candidatura.get("preparacao") or "")
    if achadas:
        return anotadas + achadas
    categoria = candidatura.get("categoria") or categorias.classificar(candidatura.get("vaga"), candidatura.get("texto_vaga"))
    return anotadas + PERGUNTAS_GERAIS + PERGUNTAS_DO_TIPO.get(categoria, [])

def _perguntas_do_diario(candidatura_id):
    """O que você anotou no diário da entrevista: uma por linha, sem repetir."""
    achadas = []
    for diario in cand_db.diarios_da_candidatura(candidatura_id) if candidatura_id else ():
        for linha in f"{diario['perguntas']}\n{diario['dificuldades']}".splitlines():
            texto = linha.strip(" -•\t")
            if len(texto) >= 8 and texto not in achadas:
                achadas.append(texto)
    return achadas

def avaliacao_local(resposta):
    """Checklist sem IA: tamanho, exemplo concreto, número e se você fala do que fez."""
    palavras = len(resposta.split())
    dicas = []
    if palavras < 25:
        dicas.append("Está curta: conte um exemplo concreto (a situação, o que você fez e o resultado).")
    elif palavras > 220:
        dicas.append("Está longa: tente responder em até 1 minuto falando (umas 150 palavras).")
    if not re.search(r"\d", resposta):
        dicas.append("Se puder, use um número (tempo, quantidade, resultado): deixa a resposta mais forte.")
    if not _FALA_DE_SI.search(resposta):
        dicas.append("Fale do que VOCÊ fez (\"eu organizei\", \"eu resolvi\"...).")
    return "AVALIAÇÃO (sem IA)\n" + ("\n".join(f"• {d}" for d in dicas) if dicas else
                                     "• Boa resposta: clara e com exemplo. Agora treine em voz alta.")

def formatar_avaliacao(dados):
    nota = max(0, min(10, int(dados.get("nota") or 0)))
    partes = [f"NOTA: {nota}/10", "", "O QUE FICOU BOM", (dados.get("pontos_fortes") or "").strip(), "",
              "O QUE MELHORAR", (dados.get("melhorar") or "").strip()]
    if (dados.get("resposta_sugerida") or "").strip():
        partes += ["", "UMA VERSÃO MELHOR (só com o que está no seu currículo)", dados["resposta_sugerida"].strip()]
    return "\n".join(partes).strip()

def avaliar_resposta(candidatura, pergunta, resposta, texto_curriculo=""):
    """Avalia a sua resposta de treino. Com IA: nota, pontos fortes, o que melhorar e uma versão melhor (sem inventar
    experiências); sem IA, o checklist. Retorna (texto, fonte 'ia' ou 'local')."""
    if not (resposta or "").strip():
        return "Escreva a sua resposta (ou um resumo do que você falaria) antes de avaliar.", "local"
    if ia.ia_configurada():
        prompt = ("Você é um recrutador experiente ajudando um candidato a treinar para uma entrevista, em português do Brasil.\n"
                  "Avalie a resposta com franqueza e gentileza. A versão melhorada usa SOMENTE fatos do currículo e da própria "
                  "resposta; nunca invente experiências, números ou empresas. Se faltar experiência, sugira honestidade e "
                  "vontade de aprender.\n\n"
                  f"CARGO: {candidatura.get('vaga') or '(não informado)'}\nEMPRESA: {candidatura.get('empresa') or '(não informada)'}\n"
                  f"PERGUNTA: {pergunta}\nRESPOSTA DO CANDIDATO:\n```\n{resposta[:3000]}\n```\n\n"
                  f"ANÚNCIO:\n```\n{(candidatura.get('texto_vaga') or '')[:3000]}\n```\n\n"
                  f"CURRÍCULO:\n```\n{(texto_curriculo or '')[:8000]}\n```")
        try:
            return formatar_avaliacao(ia.gerar_json([{"text": prompt}], SCHEMA_AVALIACAO, temperature=0.3, timeout=90)), "ia"
        except (ia.IAErro, ValueError, TypeError) as e:
            print_log(f"Avaliação com IA indisponível ({e}). Usando o checklist.")
    return avaliacao_local(resposta), "local"
