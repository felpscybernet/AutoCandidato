"""Respostas sugeridas para o recrutador. O texto vem dos seus modelos (página Modelos de e-mail), então dá para editar à vontade.
Para convite de entrevista com dia e hora, vêm antes as respostas prontas com os dados da entrevista: confirmar a presença e pedir outro
horário. O app só sugere: quem envia é sempre você."""
import re
from datetime import datetime, timedelta

from .utils import remover_acentos
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr

AGRADECIMENTO = "Agradecimento após entrevista"
PADRAO = "Responder recrutador"
CONFIRMAR_ENTREVISTA = "Confirmar entrevista"
CONFIRMAR_PRESENCA = "✅ Confirmar presença"
OUTRO_HORARIO = "📅 Pedir outro horário"
RECUSAR = "🙏 Não vou participar"
REMARCAR = "📅 Pedir para remarcar"
DIAS_PARA_REMARCAR = 7  # Entrevista a confirmar que passou há mais tempo que isso já não pede remarcação
# (palavras na mensagem do recrutador, modelo sugerido)
TEMAS = ((r"entrevista|pode vir|pode comparecer|comparecer|horario|agendar|disponivel para conversar", CONFIRMAR_ENTREVISTA),
         (r"pretensao|salario|salarial|remuneracao", "Informar pretensão salarial"),
         (r"disponibilidade|pode comecar|quando pode|inicio imediato", "Informar disponibilidade"),
         (r"documento|\brg\b|\bcpf\b|comprovante|carteira de trabalho|\bctps\b", "Enviar documentos"),
         (r"onde (?:voce )?mora|endereco|reside|regiao|bairro", "Informar onde moro"))
# 'Pedimos que traga uma cópia do seu currículo', 'leve o currículo impresso'
_LEVAR_CURRICULO = re.compile(r"\b(?:traga|trazer|tragam|leve|levar|levem)\b[^.\n]{0,60}\bcurriculo|\bcurriculo\b[^.\n]{0,30}\bimpresso")
# A saudação que o robô (IA) escreveu com o nome de quem mandou a mensagem: 'Olá, Denila.'
_SAUDACAO_COM_NOME = re.compile(r"^\s*(?:Ol[áa]|Oi|Bom dia|Boa tarde|Boa noite),?\s+([A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]{1,20})\s*[.!,]")


def preencher(nome_modelo, candidatura, dados_perfil=None):
    """O modelo com os dados da candidatura e os seus. Campo sem valor fica à vista, como {minha_pretensao}."""
    cfg = config_mgr.get_config()
    valores = {"nome_vaga": candidatura.get("vaga"), "nome_empresa": candidatura.get("empresa"),
               "minha_pretensao": cfg.get("minha_pretensao"), "minha_disponibilidade": cfg.get("minha_disponibilidade"), "minha_regiao": cfg.get("minha_regiao")}
    return email_mgr.formatar_corpo_email_com_placeholders(email_mgr.get_email_models().get(nome_modelo, ""), valores, dados_perfil)

def sugerir(mensagem, candidatura, dados_perfil=None, limite=3, texto_da_ia="", recebida=""):
    """[(título, texto)] com as respostas mais adequadas à mensagem do recrutador, sem repetir modelo. Entrevista marcada para vir: confirmar
    a presença, pedir outro horário e 'não vou participar' vêm primeiro (com o dia e a hora); entrevista a confirmar cujo horário já passou: o pedido para remarcar
    vem primeiro, e nada confirma a presença; retorno prometido que não veio: o acompanhamento curto vem primeiro.
    `texto_da_ia` (a resposta do robô) dá o nome de quem escreveu; `recebida` (a mensagem inteira) diz se pediram o currículo impresso."""
    base = remover_acentos(mensagem or "").lower()
    entrevista = entrevista_a_responder(candidatura)
    passou = None if entrevista else entrevista_que_passou(candidatura)
    nomes = [nome for padrao, nome in TEMAS if re.search(padrao, base) and not ((entrevista or passou) and nome == CONFIRMAR_ENTREVISTA)]
    nomes = list(dict.fromkeys(nomes + [PADRAO]))[:limite]
    sugestoes = [(nome, texto) for nome in nomes for texto in [preencher(nome, candidatura, dados_perfil)] if texto.strip()]
    da_entrevista = (_respostas_da_entrevista(entrevista, candidatura, dados_perfil, texto_da_ia, recebida or mensagem) if entrevista else
                     [_pedir_para_remarcar(passou, candidatura, dados_perfil, texto_da_ia)] if passou else [])
    hoje = _confirmacao_de_hoje(candidatura, dados_perfil)
    if hoje:  # No dia da entrevista marcada, a confirmação curta da manhã ('Bom dia! Confirmo minha presença na entrevista de hoje') vale mais
        da_entrevista = [s for s in da_entrevista if s[0] != CONFIRMAR_PRESENCA]
    primeiras = [s for s in (hoje,) if s] + da_entrevista + [s for s in (_acompanhamento(candidatura, dados_perfil),) if s]
    return (primeiras + sugestoes)[:max(limite, len(primeiras) + 1)] if primeiras else sugestoes  # E uma sobre o resto da mensagem (pretensão...)


# --- Convite de entrevista: confirmar ou pedir outro horário, já com o dia e a hora ---
def entrevista_a_responder(candidatura, agora=None):
    """A próxima entrevista da candidatura que ainda vai acontecer (a confirmar ou marcada), ou None."""
    if not (candidatura or {}).get("id"):
        return None
    agora = agora or datetime.now()
    proximas = [e for e in cand_db.entrevistas_da_candidatura(candidatura["id"])
                if e["status"] in (cand_db.ENTREVISTA_A_CONFIRMAR, cand_db.ENTREVISTA_AGENDADA) and momento_da(e) and momento_da(e) >= agora]
    return min(proximas, key=momento_da) if proximas else None

def entrevista_que_passou(candidatura, agora=None):
    """A última entrevista da candidatura, se o horário dela passou há poucos dias e ela continua a confirmar (você não confirmou), ou None.
    12/12/2026: o convite do hotel era para 11/12 às 14h, o app só o leu de madrugada, e a tela sugeria 'Confirmo a minha presença'."""
    if not (candidatura or {}).get("id"):
        return None
    agora = agora or datetime.now()
    passadas = [e for e in cand_db.entrevistas_da_candidatura(candidatura["id"])
                if momento_da(e) and momento_da(e) < agora]  # A cancelada ou a já feita depois do convite também contam: nada a remarcar
    ultima = max(passadas, key=momento_da) if passadas else None
    if not ultima or ultima["status"] != cand_db.ENTREVISTA_A_CONFIRMAR or agora - momento_da(ultima) > timedelta(days=DIAS_PARA_REMARCAR):
        return None
    return ultima

def momento_da(entrevista):
    try:
        return datetime.strptime((entrevista.get("data_hora") or "")[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return None

def quando(momento):
    """'na segunda, 09/11, às 16h' ('no sábado, ...')."""
    import modules.agenda as agenda  # Import local: a agenda usa o banco e os avisos
    return f"{'no' if momento.weekday() >= 5 else 'na'} {agenda.descrever_horario(momento)}"

def saudacao(texto_da_ia):
    """'Olá, Denila!' quando o robô achou o nome de quem escreveu; senão, 'Olá, tudo bem?'."""
    achado = _SAUDACAO_COM_NOME.match(texto_da_ia or "")
    return f"Olá, {achado.group(1)}!" if achado and achado.group(1).lower() not in ("tudo", "bom", "boa") else "Olá, tudo bem?"

def _pelo_whatsapp(candidatura):
    return (candidatura.get("destinatario") or "").startswith(cand_db.PREFIXO_WHATSAPP)

def _montar(candidatura, dados_perfil, ola, frases):
    """E-mail: parágrafos e assinatura com o nome completo. WhatsApp: um parágrafo só, sem assinatura."""
    if _pelo_whatsapp(candidatura):
        return " ".join([ola] + frases)
    nome = ((dados_perfil or {}).get("seu_nome_completo") or "").strip()
    return f"{ola}\n\n" + " ".join(frases[:-1]) + f"\n\n{frases[-1]}\n\nAtenciosamente,\n" + (nome or "{seu_nome_completo}")

def _respostas_da_entrevista(entrevista, candidatura, dados_perfil, texto_da_ia, recebida):
    momento = momento_da(entrevista)
    ola = saudacao(texto_da_ia)
    vaga = f" para a vaga de {candidatura['vaga']}" if candidatura.get("vaga") else ""
    local = (entrevista.get("local") or "").strip()
    onde = f", em {local}" if local and not local.lower().startswith("http") else ""
    curriculo = _LEVAR_CURRICULO.search(remover_acentos(recebida or "").lower())
    confirmar = [f"Confirmo minha presença na entrevista{vaga} {quando(momento)}{onde}."]
    if curriculo:
        confirmar.append("Levarei a cópia do currículo impressa." if not _pelo_whatsapp(candidatura) else "Levo a cópia do currículo impressa.")
    confirmar.append("Agradeço pela oportunidade!")
    import modules.agenda as agenda  # Import local: a agenda usa o banco e os avisos
    livres = [agenda.descrever_horario(h) for h in agenda.horarios_livres(2)]
    outro = [f"Agradeço pelo convite para a entrevista{vaga} {quando(momento)}, mas infelizmente não consigo nesse horário.",
             f"Posso {' ou '.join(livres)}?" if livres else "Seria possível outro dia ou horário?",
             "Sigo com muito interesse na vaga."]
    recusar = [f"Agradeço muito pelo convite para a entrevista{vaga} {quando(momento)}.", "No momento, não vou poder seguir no processo seletivo.",
               "Desejo sucesso na seleção!"]
    return [(CONFIRMAR_PRESENCA, _montar(candidatura, dados_perfil, ola, confirmar)), (OUTRO_HORARIO, _montar(candidatura, dados_perfil, ola, outro)),
            (RECUSAR, _montar(candidatura, dados_perfil, ola, recusar))]

def _pedir_para_remarcar(entrevista, candidatura, dados_perfil, texto_da_ia):
    import modules.agenda as agenda  # Import local: a agenda usa o banco e os avisos
    vaga = f" para a vaga de {candidatura['vaga']}" if candidatura.get("vaga") else ""
    livres = [agenda.descrever_horario(h) for h in agenda.horarios_livres(2)]
    frases = [f"Peço desculpas por não ter confirmado a tempo a entrevista{vaga} {quando(momento_da(entrevista))}.",
              f"Ainda seria possível remarcar? Posso {' ou '.join(livres)}." if livres else "Ainda seria possível remarcar para outro dia ou horário?",
              "Sigo com muito interesse na vaga."]
    return REMARCAR, _montar(candidatura, dados_perfil, saudacao(texto_da_ia), frases)

def confirmou_presenca(texto):
    """O texto que você mandou confirma a presença na entrevista?"""
    return bool(re.search(r"\bconfirmo (?:a )?minha presenca\b", remover_acentos(texto or "").lower()))

def recusou(texto):
    """O texto que você mandou sai do processo ('não vou poder seguir no processo seletivo')? Pedir outro horário não conta."""
    return bool(re.search(r"\bnao (?:vou|irei|poderei)(?: poder)? (?:seguir|continuar|participar)(?: no| do)? processo\b", remover_acentos(texto or "").lower()))


CONFIRMAR_HOJE = "Confirmar a entrevista de hoje"

def _confirmacao_de_hoje(candidatura, dados_perfil):
    import modules.agenda as agenda  # Import local: a agenda usa o banco e os avisos
    hoje = [e for e in agenda.entrevistas_de_hoje() if e["candidatura_id"] == (candidatura or {}).get("id")]
    if not hoje:
        return None
    return CONFIRMAR_HOJE, agenda.texto_de_confirmacao(hoje[0], ((dados_perfil or {}).get("seu_primeiro_nome") or "").strip())

ACOMPANHAMENTO = "Acompanhar o retorno prometido"

def _acompanhamento(candidatura, dados_perfil):
    import modules.agenda as agenda  # Import local: a agenda usa o banco e os avisos
    from datetime import date
    try:
        prazo = date.fromisoformat((candidatura or {}).get("retorno_prometido") or "")
    except ValueError:
        return None
    if date.today() < agenda.cobrar_a_partir_de(prazo):
        return None
    nome = ((dados_perfil or {}).get("seu_primeiro_nome") or "").strip()
    return ACOMPANHAMENTO, agenda.texto_de_acompanhamento(candidatura, prazo, nome)
