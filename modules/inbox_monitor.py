"""Leitura da caixa de entrada (IMAP, somente leitura) para detectar respostas dos recrutadores."""
import email
import html
import imaplib
import re
from datetime import datetime, timedelta
from email import policy
from email.header import decode_header, make_header
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

from .utils import (print_log, remover_acentos, linha_unica, converter_data, dominio_do_email, dominio_base,
                    DOMINIOS_GENERICOS)
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.agenda as agenda
import modules.inscricoes_por_email as inscricoes
import modules.conversa_de_volta as conversa_de_volta
import modules.entrevistas as entrevistas
import modules.gmail_oauth as gmail_oauth
import modules.ia_cliente as ia
import modules.notificacoes as notificacoes
import modules.profile_manager as profile_mgr
import modules.provas as provas
import modules.temperatura as temperatura
import modules.vinculo_recrutador as vinculo

JANELA_MAXIMA_DIAS = 60  # Candidaturas mais antigas que isso não são mais verificadas
TAMANHO_LOTE = 200
LIMITE_CORPO_BYTES = 60000
TOLERANCIA_ENVIO = timedelta(hours=2)  # Diferenças de fuso entre o horário de envio e o da resposta
MESES_IMAP = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
CABECALHOS = "FROM SUBJECT DATE MESSAGE-ID IN-REPLY-TO REFERENCES AUTO-SUBMITTED X-AUTOREPLY X-AUTORESPOND X-FAILED-RECIPIENTS LIST-UNSUBSCRIBE PRECEDENCE"

ASSUNTOS_AUTOMATICOS = ("resposta automatica", "automatic reply", "auto-reply", "autoreply", "out of office",
                        "ausencia temporaria", "fora do escritorio", "recebemos sua candidatura", "candidatura recebida")
PALAVRAS_RECUSA = ("infelizmente", "nao seguiremos", "nao vamos seguir", "optamos por seguir", "optamos por outro",
                   "outros candidatos", "outro candidato", "nao foi selecionad", "nao foi aprovad", "nao avancara",
                   "nao avancaremos", "processo foi encerrado", "vaga foi preenchida", "vaga ja foi preenchida",
                   "nao daremos continuidade", "nao dar continuidade", "unfortunately", "not moving forward",
                   "other candidates", "decided to move forward with")
PALAVRAS_OFERTA = ("carta oferta", "carta-oferta", "proposta de trabalho", "proposta formal", "proposta de contratacao",
                   "exame admissional", "documentos para admissao", "documentacao para admissao", "bem-vindo ao time",
                   "bem-vinda ao time", "job offer", "offer letter")
PALAVRAS_ENTREVISTA = ("entrevista", "agendar", "agendamento", "disponibilidade para", "bate-papo", "bate papo",
                       "conversar com voce", "meet.google", "teams.microsoft", "zoom.us", "teste tecnico", "desafio tecnico",
                       "case tecnico", "dinamica", "proxima etapa", "proxima fase", "interview", "schedule a call")

# Por que a empresa recusou: transforma as recusas em aprendizado (a primeira que combinar vale)
MOTIVOS_RECUSA = (("Vaga encerrada", ("vaga foi preenchida", "vaga ja foi preenchida", "processo foi encerrado", "vaga encerrada",
                                      "encerramos", "ja preenchemos", "foi preenchida", "congelada", "cancelada")),
                  ("Falta de experiência", ("experiencia", "mais experiente", "senioridade", "qualificacao", "requisitos")),
                  ("Salário", ("salario", "salarial", "remuneracao")),
                  ("Distância", ("distancia", "reside", "mora longe", "muito longe", "localizacao", "proximo ao local")),
                  ("Perfil", ("perfil", "outro candidato", "outros candidatos", "outra pessoa")))
SEM_MOTIVO = "Não informado"

# Mensagem que é só cumprimento ou confirmação: "oi" não é convite, mesmo que a IA ache que sim
_SO_CUMPRIMENTO = re.compile(r"^(?:\W*(?:oi+|ola|opa|e ai|bom dia|boa tarde|boa noite|tudo bem|tudo bom|como vai|ok|okay|certo|"
                             r"recebido|recebi|obrigad[oa]|blz|beleza|sim)\b)+\W*$")

# Onde começa o texto citado do e-mail original (não deve influenciar a classificação)
_MARCADORES_CITACAO = [
    re.compile(r"^[ \t]*(Em|On)\b[^\n]{0,200}(\n[^\n]{0,120})?(escreveu|wrote)\s*:", re.I | re.M),
    re.compile(r"^-{2,}\s*(Original Message|Mensagem original|Forwarded message|Mensagem encaminhada)", re.I | re.M),
    re.compile(r"^_{10,}", re.M),
    re.compile(r"^[ \t]*(De|From)[ \t]*:.*\n[ \t]*(Enviad[oa]|Sent|Data|Date)[ \t]*:", re.I | re.M),
]


# --- Funções puras (testáveis sem servidor) ---
def data_imap(data):
    """Data no formato do IMAP ('05-Oct-2026'), independente do idioma do Windows."""
    return f"{data.day:02d}-{MESES_IMAP[data.month - 1]}-{data.year}"

def _decodificar(valor):
    if not valor:
        return ""
    try:
        return str(make_header(decode_header(str(valor))))
    except Exception:
        return str(valor)

def _message_ids(valor):
    return re.findall(r"<[^<>\s]+>", str(valor or ""))

def eh_resposta_automatica(cabecalhos, assunto):
    auto = str(cabecalhos.get("Auto-Submitted", "") or "").strip().lower()
    if auto and auto != "no":
        return True
    if cabecalhos.get("X-Autoreply") or cabecalhos.get("X-Autorespond"):
        return True
    assunto_norm = remover_acentos(assunto).lower()
    return any(p in assunto_norm for p in ASSUNTOS_AUTOMATICOS)

def analisar_cabecalhos(uid, cabecalho_bytes):
    """Transforma os cabeçalhos brutos de um e-mail em um dicionário simples."""
    msg = email.message_from_bytes(cabecalho_bytes)
    assunto = linha_unica(_decodificar(msg.get("Subject")))
    data = None
    try:
        data = parsedate_to_datetime(msg.get("Date"))
        if data.tzinfo is not None:
            data = data.astimezone().replace(tzinfo=None)  # Converte para o horário local
    except (TypeError, ValueError, IndexError):
        pass
    falhas = [endereco.lower() for _, endereco in getaddresses(msg.get_all("X-Failed-Recipients", [])) if endereco]
    return {
        "uid": uid,
        "remetente": parseaddr(_decodificar(msg.get("From")))[1].lower(),
        "assunto": assunto,
        "data": data,
        "message_id": (_message_ids(msg.get("Message-ID")) or [""])[0],
        "in_reply_to": _message_ids(msg.get("In-Reply-To")),
        "references": _message_ids(msg.get("References")),
        "automatica": eh_resposta_automatica(msg, assunto),
        "falhas_entrega": falhas,
        "em_massa": bool(msg.get("List-Unsubscribe")) or str(msg.get("Precedence") or "").strip().lower() in ("bulk", "list", "junk"),
    }

def associar_resposta(mensagem, candidaturas, ids_enviados, emails=None):
    """Descobre a qual candidatura um e-mail recebido responde.
    Ordem: 1) cabeçalhos In-Reply-To/References  2) mesmo remetente  3) mesmo domínio corporativo (menos e-mail em massa)."""
    referencias = set(mensagem["in_reply_to"]) | set(mensagem["references"])
    if referencias:
        for c in candidaturas:
            if referencias & set(ids_enviados.get(c["id"], [])):
                return c

    remetente = mensagem["remetente"]
    if not remetente:
        return None
    if emails and remetente in emails:  # E-mail que você confirmou para essa candidatura
        return emails[remetente]
    data_msg = mensagem.get("data")

    def enviada_antes_da_mensagem(c):  # Um e-mail recebido antes da candidatura não é resposta a ela
        envio = converter_data(c["criado_em"])
        return data_msg is None or envio is None or envio - TOLERANCIA_ENVIO <= data_msg

    possiveis = sorted((c for c in candidaturas if enviada_antes_da_mensagem(c)), key=lambda c: c["criado_em"], reverse=True)

    for c in possiveis:
        if c["destinatario"] == remetente:
            return c
    if mensagem.get("em_massa"):  # Boletim ou lista de e-mails da empresa (novidades@...): o mesmo domínio não basta
        return None
    dominio = dominio_do_email(remetente)
    if dominio and dominio not in DOMINIOS_GENERICOS:
        for c in possiveis:
            dominio_dest = dominio_do_email(c["destinatario"])
            if dominio_dest not in DOMINIOS_GENERICOS and dominio_base(dominio_dest) == dominio_base(dominio):
                return c
    return None

def html_para_texto(conteudo_html):
    for marcador in ('class="gmail_quote"', "id=\"appendonsend\"", 'id="divRplyFwdMsg"', 'class="yahoo_quoted"'):
        posicao = conteudo_html.find(marcador)
        if posicao != -1:
            conteudo_html = conteudo_html[:conteudo_html.rfind("<", 0, posicao)]
    texto = re.sub(r"(?is)<(script|style).*?</\1>", "", conteudo_html)
    texto = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", texto)
    texto = html.unescape(re.sub(r"<[^>]+>", "", texto))
    return re.sub(r"\n\s*\n+", "\n\n", texto).strip()

def remover_citacao(texto):
    """Remove o e-mail original citado na resposta ('Em ..., Fulano escreveu:' e linhas com '>')."""
    corte = len(texto)
    for padrao in _MARCADORES_CITACAO:
        achado = padrao.search(texto)
        if achado:
            corte = min(corte, achado.start())
    linhas = [linha for linha in texto[:corte].splitlines() if not linha.lstrip().startswith(">")]
    return "\n".join(linhas).strip()

# Texto de e-mail com várias partes que começa direto na fronteira ('--000...'), sem o cabeçalho que diz onde cada parte começa
_FRONTEIRA_SEM_CABECALHO = re.compile(rb"\A\s*--([0-9A-Za-z'()+_,./:=?-]{8,70})[ \t]*\r?\n(?:[^\r\n]*\r?\n){0,3}?Content-Type:", re.I)

def _com_cabecalho_se_faltar(conteudo_bytes):
    """E-mail de várias partes sem o cabeçalho ganha um cabeçalho mínimo: sem ele, o texto inteiro seria lido cru, com as fronteiras e
    os códigos ('Ol=C3=A1!')."""
    achado = _FRONTEIRA_SEM_CABECALHO.match(conteudo_bytes or b"")
    if not achado:
        return conteudo_bytes
    return b'MIME-Version: 1.0\r\nContent-Type: multipart/alternative; boundary="' + achado.group(1) + b'"\r\n\r\n' + conteudo_bytes

def juntar_cabecalho_e_texto(resposta):
    """As partes de um FETCH com BODY[HEADER] e BODY[TEXT], com o cabeçalho antes do texto. O Gmail pode mandar o texto primeiro, e juntar
    na ordem da resposta deixava o e-mail inteiro cru (em 07/11/2026, o convite de entrevista da Havaianas chegou assim)."""
    cabecalho, texto, outras = b"", b"", []
    for parte in resposta or []:
        if not (isinstance(parte, tuple) and len(parte) >= 2):
            continue
        descricao = parte[0].upper() if isinstance(parte[0], (bytes, bytearray)) else b""
        if b"BODY[HEADER]" in descricao:
            cabecalho = parte[1]
        elif b"BODY[TEXT]" in descricao:
            texto = parte[1]
        else:
            outras.append(parte[1])
    return cabecalho + texto if (cabecalho or texto) else b"".join(outras)

def extrair_texto_mensagem(conteudo_bytes):
    """Texto da resposta do recrutador (sem o e-mail original citado)."""
    msg = email.message_from_bytes(_com_cabecalho_se_faltar(conteudo_bytes), policy=policy.default)
    try:
        parte = msg.get_body(preferencelist=("plain", "html"))
        if parte is None:
            return ""
        texto = parte.get_content()
    except Exception:
        return ""
    if parte.get_content_type() == "text/html":
        texto = html_para_texto(texto)
    return remover_citacao(texto)[:4000]

def classificar_resposta_local(texto):
    """Classificação por palavras-chave (usada sem IA ou se a IA falhar)."""
    normalizado = remover_acentos(texto or "").lower()
    if any(p in normalizado for p in PALAVRAS_RECUSA):
        return cand_db.RECUSADO
    if any(p in normalizado for p in PALAVRAS_OFERTA):
        return cand_db.OFERTA
    if any(p in normalizado for p in PALAVRAS_ENTREVISTA):
        return cand_db.ENTREVISTA
    return cand_db.RESPONDEU

def motivo_da_recusa(texto):
    normalizado = remover_acentos(texto or "").lower()
    return next((motivo for motivo, palavras in MOTIVOS_RECUSA if any(p in normalizado for p in palavras)), SEM_MOTIVO)

def _resumo_curto(texto):
    texto = linha_unica(texto)
    return texto[:160] + ("…" if len(texto) > 160 else "")


# --- Classificação com IA ---
_CATEGORIAS_IA = {"entrevista": cand_db.ENTREVISTA, "recusa": cand_db.RECUSADO, "oferta": cand_db.OFERTA, "outro": cand_db.RESPONDEU}

def classificar_resposta_ia(assunto, corpo):
    schema = {"type": "OBJECT", "properties": {
        "categoria": {"type": "STRING", "enum": list(_CATEGORIAS_IA)},
        "resumo": {"type": "STRING"}}, "required": ["categoria", "resumo"]}
    prompt = ("Classifique a resposta de um recrutador a uma candidatura de emprego.\n"
              "Categorias: 'entrevista' (convite para entrevista, teste, dinâmica ou próxima etapa), "
              "'recusa' (o candidato não seguirá no processo), 'oferta' (proposta de contratação), "
              "'outro' (pedido de informações, confirmação de recebimento, cumprimento como 'oi' ou 'boa tarde' etc.).\n"
              "Use só o que está escrito: nunca deduza um convite que a mensagem não faz.\n"
              "No resumo, escreva 1 frase curta em português.\n\n"
              f"Assunto: {assunto}\n\nMensagem:\n```\n{corpo[:3000]}\n```")
    dados = ia.gerar_json([{"text": prompt}], schema, temperature=0, tarefa="triagem", prioridade=ia.P1)
    return _CATEGORIAS_IA.get(dados.get("categoria"), cand_db.RESPONDEU), str(dados.get("resumo", ""))[:300]

def classificar_resposta(assunto, corpo):
    """Retorna (status, resumo) para uma resposta recebida. Com sinal de golpe (pagamento, senha, a seleção levada para o Telegram), fica
    'Respondeu' com o aviso no resumo: nunca vira convite de entrevista, nem boa notícia para quem manda as vagas."""
    import modules.filtro_golpe as filtro_golpe  # Import local: o filtro dos anúncios vale também para as respostas
    status, resumo = _classificar_resposta(assunto, corpo)
    sinais = filtro_golpe.sinais_de_golpe(f"{assunto}\n{corpo}") if config_mgr.get_config().get("filtro_golpe_ativo", True) else []
    if sinais:
        return cand_db.RESPONDEU, filtro_golpe.resumo_de_golpe(sinais, resumo)[:300]
    return status, resumo

def avisar_se_golpe(nome, resumo, chave):
    """O aviso no celular e no canto da tela quando a resposta de um recrutador tem sinal de golpe. True se avisou."""
    import modules.filtro_golpe as filtro_golpe  # Import local: o filtro dos anúncios vale também para as respostas
    if not (resumo or "").startswith(filtro_golpe.PREFIXO_DA_RESPOSTA):
        return False
    notificacoes.notificar("⚠️ Possível golpe numa resposta", f"A resposta de {nome} tem cara de golpe: {resumo}", chave=f"golpe:{chave}")
    return True

def _classificar_resposta(assunto, corpo):
    if corpo and config_mgr.get_config().get("classificar_respostas_com_ia", True) and ia.ia_configurada():
        try:
            status, resumo = classificar_resposta_ia(assunto, corpo)
            if status in (cand_db.ENTREVISTA, cand_db.OFERTA) and _SO_CUMPRIMENTO.match(remover_acentos(corpo).lower()):
                return cand_db.RESPONDEU, _resumo_curto(corpo)  # Em 30/10 a IA viu um convite num "oi"
            return status, resumo
        except ia.IAErro as e:
            print_log(f"Classificação com IA indisponível ({e}). Usando palavras-chave.")
    return classificar_resposta_local(f"{assunto}\n{corpo}"), _resumo_curto(corpo or assunto)


# --- Acesso ao servidor ---
def _lotes(itens, tamanho):
    for i in range(0, len(itens), tamanho):
        yield itens[i:i + tamanho]

def _respostas_fetch(resposta):
    """Separa a resposta de um FETCH em [(uid, bytes), ...]."""
    itens = []
    for parte in resposta or []:
        if isinstance(parte, tuple) and len(parte) >= 2:
            achado = re.search(rb"UID (\d+)", parte[0])
            if achado:
                itens.append((achado.group(1).decode(), parte[1]))
    return itens

def _baixar_corpo(imap, uid):
    """Baixa só os cabeçalhos e o começo do corpo (sem anexos grandes), sem marcar como lido."""
    status, resposta = imap.uid("FETCH", uid, f"(BODY.PEEK[HEADER] BODY.PEEK[TEXT]<0.{LIMITE_CORPO_BYTES}>)")
    if status != "OK":
        return ""
    conteudo = juntar_cabecalho_e_texto(resposta)
    return extrair_texto_mensagem(conteudo) if conteudo else ""

def conectar(servidor, usuario, senha, fabrica=imaplib.IMAP4_SSL):
    imap = fabrica(servidor, timeout=30)
    if gmail_oauth.conectado(usuario):
        gmail_oauth.entrar_no_imap(imap, usuario)
    else:
        imap.login(usuario, senha)
    return imap

def testar_conexao(dados_perfil, fabrica=imaplib.IMAP4_SSL):
    """Testa o login IMAP do perfil. Retorna (sucesso, mensagem)."""
    servidor = config_mgr.get_config().get("imap_servidor") or "imap.gmail.com"
    try:
        imap = conectar(servidor, dados_perfil["email_usuario"], dados_perfil["email_senha"], fabrica)
        try:
            status, dados = imap.select("INBOX", readonly=True)
            total = dados[0].decode() if status == "OK" and dados else "?"
        finally:
            imap.logout()
        return True, f"Conexão com {servidor} OK. Mensagens na caixa de entrada: {total}."
    except (imaplib.IMAP4.abort, OSError) as e:  # A conexão caiu no meio ('socket error: EOF'): não é a senha
        return False, f"Não foi possível conectar a {servidor}: {e}"
    except imaplib.IMAP4.error as e:
        return False, f"Login recusado ({e}). Use a mesma senha de app do envio e confirme que o IMAP está ativo no Gmail."

def pasta_de_enviados(imap):
    """O nome da pasta de enviados (no Gmail em português, '[Gmail]/E-mails enviados'), achado pela marca \\Sent da lista de pastas."""
    status, linhas = imap.list()
    for linha in (linhas or []) if status == "OK" else []:
        texto = linha.decode("utf-8", "replace") if isinstance(linha, bytes) else str(linha)
        achado = re.match(r'\((?P<marcas>[^)]*)\)\s+(?:"[^"]*"|NIL)\s+(?P<nome>.+)$', texto.strip())
        if achado and "\\sent" in achado.group("marcas").lower():
            return achado.group("nome").strip()
    return None

def email_nos_enviados(dados_perfil, message_id, fabrica=imaplib.IMAP4_SSL):
    """True se a pasta de enviados tem o e-mail com esse Message-ID (o envio interrompido saiu). Levanta erro se não der para conferir."""
    servidor = config_mgr.get_config().get("imap_servidor") or "imap.gmail.com"
    imap = conectar(servidor, dados_perfil["email_usuario"], dados_perfil.get("email_senha"), fabrica)
    try:
        pasta = pasta_de_enviados(imap)
        if not pasta:
            raise imaplib.IMAP4.error("a pasta de enviados não foi encontrada")
        status, _ = imap.select(pasta, readonly=True)
        if status != "OK":
            raise imaplib.IMAP4.error(f"não foi possível abrir {pasta}")
        status, dados = imap.uid("SEARCH", None, "HEADER", "Message-ID", f'"{message_id}"')
        return status == "OK" and bool(dados and dados[0] and dados[0].split())
    finally:
        try:
            imap.logout()
        except Exception:
            pass

def voce_ja_respondeu(dados_perfil, message_id, fabrica=imaplib.IMAP4_SSL):
    """True se a sua pasta de enviados já tem uma resposta a esse e-mail (In-Reply-To): você respondeu pelo celular antes do robô.
    Levanta imaplib.IMAP4.error ou OSError se não der para conferir (e aí o robô não responde sozinho)."""
    servidor = config_mgr.get_config().get("imap_servidor") or "imap.gmail.com"
    imap = conectar(servidor, dados_perfil["email_usuario"], dados_perfil.get("email_senha"), fabrica)
    try:
        pasta = pasta_de_enviados(imap)
        if not pasta:
            raise imaplib.IMAP4.error("a pasta de enviados não foi encontrada")
        status, _ = imap.select(pasta, readonly=True)
        if status != "OK":
            raise imaplib.IMAP4.error(f"não foi possível abrir {pasta}")
        status, dados = imap.uid("SEARCH", None, "HEADER", "In-Reply-To", f'"{message_id}"')
        return status == "OK" and bool(dados and dados[0] and dados[0].split())
    finally:
        try:
            imap.logout()
        except Exception:
            pass

# E-mail já baixado que não era com você (alerta de vagas, novidade de site, assunto de seleção que não cita você): não baixa de novo
VISTO = "email_visto:"

def ja_visto(message_id):
    return cand_db.mensagem_whatsapp_processada(VISTO + message_id)

def marcar_visto(message_id, corpo):
    """Marca o e-mail como lido e sem nada para você. Só se o texto veio mesmo (download que falhou é tentado de novo na próxima vez)."""
    if message_id and (corpo or "").strip():
        cand_db.marcar_mensagem_whatsapp(VISTO + message_id)

def _talvez_recrutador_por_email(imap, mensagem, candidaturas, usuario, message_id=""):
    """E-mail de quem não recebeu currículo, com assunto de seleção (nada de lista ou newsletter): se o texto cita você e uma vaga, vira sugestão
    de vínculo. O corpo só é lido nesse caso, e uma vez só."""
    if (mensagem["automatica"] or mensagem.get("em_massa") or not mensagem["remetente"] or not vinculo.ASSUNTO_DE_SELECAO.search(mensagem["assunto"] or "")
            or not config_mgr.get_config().get("whatsapp_sugerir_recrutadores", True) or cand_db.possivel_recrutador_do_contato("E-mail", mensagem["remetente"])
            or (message_id and ja_visto(message_id))):
        return None
    _, dados = _dados_perfil_por_email(usuario)
    corpo = _baixar_corpo(imap, mensagem["uid"])
    sugestao = vinculo.sugerir("E-mail", mensagem["remetente"], "", f"{mensagem['assunto']}\n{corpo[:1500]}", candidaturas, vinculo.nomes_do_dono(dados or {}))
    if not sugestao:
        marcar_visto(message_id, corpo)
    if sugestao:
        print_log(f"E-mail de {mensagem['remetente']} parece de recrutador ({sugestao['motivo']}). Diga de qual vaga é em O que fazer hoje.")
        candidatura = cand_db.obter(sugestao["candidatura_id"]) if sugestao["candidatura_id"] else None
        parece = f"Parece {candidatura.get('empresa') or 'a empresa'} ({candidatura.get('vaga') or 'vaga'})." if candidatura else "Não deu para saber de qual vaga é."
        notificacoes.notificar("🔎 Recrutador novo?", f"E-mail de {mensagem['remetente']}: “{mensagem['assunto']}”\n{parece}\nDiga de qual vaga é em Início > O que fazer hoje.",
                               chave=f"vinculo:{sugestao['id']}")
    return sugestao

def _suspender_se_pedirem(candidatura, corpo):
    import modules.vagas_whatsapp as vagas  # Import local: as vagas usam a caixa de entrada
    vagas.suspender_se_pedirem(candidatura, corpo)

def _atualizar_inscricao(imap, mensagem, candidaturas, nome_plataforma, message_id, data_txt):
    """E-mail da Gupy ou de outro site sobre uma inscrição sua. Só a confirmação ('Recebemos sua candidatura'): fica na linha do tempo, sem
    contar como resposta. Etapa nova, entrevista ou recusa: muda o funil, como a resposta de um recrutador. Inscrição que o app não
    conhecia (você se inscreveu direto no site): é registrada, para as próximas notícias dela caírem no lugar certo. Retorna a novidade."""
    corpo = _baixar_corpo(imap, mensagem["uid"])
    if not inscricoes.fala_da_inscricao(mensagem["assunto"], corpo, nome_plataforma):
        marcar_visto(message_id, corpo)
        return None  # Alerta de vagas, dica ou propaganda
    c, motivo = inscricoes.candidatura_do_email(mensagem["assunto"], corpo, candidaturas)
    if inscricoes.so_confirmacao(mensagem["assunto"], corpo):
        if c:
            cand_db.registrar_evento_unico(c["id"], "nota", f"✅ Inscrição confirmada pela {nome_plataforma}: {linha_unica(mensagem['assunto'])[:150]}", message_id, data_txt)
            if not c.get("comprovante"):
                cand_db.atualizar(c["id"], comprovante=f"E-mail de confirmação da {nome_plataforma} ({data_txt[:10]})")
            print_log(f"{nome_plataforma}: inscrição confirmada para {c.get('vaga') or 'a vaga'} ({c.get('empresa') or 'empresa'}; {motivo}).")
        else:
            _registrar_inscricao_nova(mensagem, corpo, nome_plataforma, message_id, data_txt, message_id)
        return None
    if not c:
        c = cand_db.obter(_registrar_inscricao_nova(mensagem, corpo, nome_plataforma, message_id, data_txt, f"inscricao:{message_id}"))
    status, resumo = classificar_resposta(mensagem["assunto"], corpo)
    motivo_recusa = motivo_da_recusa(f"{mensagem['assunto']}\n{corpo}") if status == cand_db.RECUSADO else ""
    if not cand_db.registrar_resposta(c["id"], message_id, data_txt, mensagem["remetente"], mensagem["assunto"], status, resumo, motivo_recusa=motivo_recusa):
        return None
    print_log(f"{nome_plataforma}: {c.get('vaga') or 'inscrição'} ({c.get('empresa') or 'empresa'}): {status} — {resumo}")
    entrevista = (entrevistas.sugerir_entrevista(c["id"], f"{mensagem['assunto']}\n{corpo}", mensagem["data"], mensagem["remetente"])
                  if status == cand_db.ENTREVISTA else None)
    agenda.registrar_promessa(c, corpo, mensagem["data"], message_id)
    conversa_de_volta.boa_noticia(c["id"], status)
    provas.registrar(c, corpo, mensagem["data"], message_id)  # 'Você tem até dia 10 para fazer o teste': vira etapa com prazo
    return {"tipo": "resposta", "candidatura": cand_db.obter(c["id"]), "status": status, "resumo": resumo, "remetente": mensagem["remetente"],
            "entrevista": entrevista, "corpo": corpo, "assunto": mensagem["assunto"], "message_id": message_id, "referencias": [],
            "data": mensagem["data"], "plataforma": nome_plataforma}

def _registrar_inscricao_nova(mensagem, corpo, nome_plataforma, message_id, data_txt, id_do_registro):
    vaga, empresa = inscricoes.vaga_e_empresa(mensagem["assunto"], corpo)
    link = inscricoes.link_da_vaga(corpo) or f"https://{mensagem['remetente'].rsplit('@', 1)[-1]}"
    candidatura_id = cand_db.registrar_candidatura(f"{cand_db.PREFIXO_LINK}{link}", assunto=linha_unica(mensagem["assunto"])[:150], empresa=empresa,
                                                   vaga=vaga or linha_unica(mensagem["assunto"])[:80], origem=f"E-mail da {nome_plataforma}",
                                                   data=data_txt, followup_desativado=True)
    cand_db.registrar_evento_unico(candidatura_id, "nota", f"Inscrição pela {nome_plataforma} registrada pelo e-mail: {linha_unica(mensagem['assunto'])[:150]}",
                                   id_do_registro, data_txt)
    print_log(f"{nome_plataforma}: inscrição que o app não conhecia registrada ({vaga or 'vaga'}{', ' + empresa if empresa else ''}).")
    return candidatura_id

def _guardar_telefones_da_resposta(candidatura, corpo):
    """O celular na assinatura do recrutador vira contato da candidatura: se ele chamar no WhatsApp, a conversa já é reconhecida."""
    meu = "".join(ch for ch in config_mgr.get_config().get("meu_telefone") or "" if ch.isdigit())[-11:]
    destino = candidatura.get("destinatario") or ""
    for numero in vinculo.celulares(corpo):
        if numero != meu and not destino.endswith(numero) and cand_db.contato_salvar(candidatura["id"], "whatsapp", numero, "assinatura do e-mail"):
            print_log(f"WhatsApp do recrutador anotado para {candidatura.get('empresa') or candidatura['destinatario']} (estava no e-mail de resposta).")

def _processar_mensagem(imap, mensagem, candidaturas, ids_enviados, usuario, emails=None):
    if mensagem["remetente"] == usuario:
        return None  # E-mail enviado por nós mesmos
    message_id = mensagem["message_id"] or f"<uid-{mensagem['uid']}.{usuario}>"
    if cand_db.message_id_processado(message_id):
        return None
    data_txt = (mensagem["data"] or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")

    if mensagem["falhas_entrega"]:  # Aviso de "e-mail não entregue" do servidor
        for c in candidaturas:
            if c["destinatario"] in mensagem["falhas_entrega"]:
                if cand_db.registrar_evento_unico(c["id"], "nao_entregue", f"Endereço {c['destinatario']} não recebeu o e-mail.", message_id, data_txt):
                    cand_db.alterar_status(c["id"], cand_db.NAO_ENTREGUE, automatico=True, descricao="aviso de falha na entrega")
                    return {"tipo": "nao_entregue", "candidatura": c, "status": cand_db.NAO_ENTREGUE, "resumo": "E-mail não entregue"}
        return None

    nome_plataforma = inscricoes.plataforma(mensagem["remetente"])
    if nome_plataforma:  # Gupy, InfoJobs, LinkedIn...: e-mail sobre uma inscrição sua (ninguém lê resposta nesses endereços)
        if ja_visto(message_id):
            return None  # Já lido numa conferência anterior: não falava de inscrição
        return _atualizar_inscricao(imap, mensagem, candidaturas, nome_plataforma, message_id, data_txt)

    c = associar_resposta(mensagem, candidaturas, ids_enviados, emails)
    if c is None:
        _talvez_recrutador_por_email(imap, mensagem, candidaturas, usuario, message_id)
        return None
    if mensagem["automatica"]:
        cand_db.registrar_evento_unico(c["id"], "resposta_automatica", f"Resposta automática: {mensagem['assunto']}", message_id, data_txt)
        return None

    corpo = _baixar_corpo(imap, mensagem["uid"])
    status, resumo = classificar_resposta(mensagem["assunto"], corpo)
    motivo_recusa = motivo_da_recusa(f"{mensagem['assunto']}\n{corpo}") if status == cand_db.RECUSADO else ""
    if cand_db.registrar_resposta(c["id"], message_id, data_txt, mensagem["remetente"], mensagem["assunto"], status, resumo,
                                  motivo_recusa=motivo_recusa):
        print_log(f"Resposta de {mensagem['remetente']} ({c.get('empresa') or c['destinatario']}): {status} — {resumo}")
        avisar_se_golpe(c.get("empresa") or mensagem["remetente"], resumo, message_id)
        _guardar_telefones_da_resposta(c, corpo)
        entrevista = None
        if status == cand_db.ENTREVISTA:  # "Quinta às 14h": a entrevista já fica marcada, para você confirmar
            entrevista = entrevistas.sugerir_entrevista(c["id"], f"{mensagem['assunto']}\n{corpo}", mensagem["data"],
                                                        mensagem["remetente"])
        agenda.registrar_promessa(c, corpo, mensagem["data"], message_id)  # "Damos retorno até sexta": se não vier, O que fazer hoje lembra
        conversa_de_volta.boa_noticia(c["id"], status)  # Vaga da Rainha virou entrevista ou proposta: a boa notícia fica pronta
        _suspender_se_pedirem(c, corpo)
        provas.registrar(c, corpo, mensagem["data"], message_id)  # 'Faça o teste até sexta': vira etapa com prazo
        temperatura.registrar(c["id"], status, corpo)  # Quente, média ou fria: as quentes sobem em O que fazer hoje
        referencias = mensagem["references"] + [i for i in mensagem["in_reply_to"] if i not in mensagem["references"]]
        return {"tipo": "resposta", "candidatura": c, "status": status, "resumo": resumo, "remetente": mensagem["remetente"],
                "entrevista": entrevista, "corpo": corpo, "assunto": mensagem["assunto"], "message_id": message_id,
                "referencias": referencias, "data": mensagem["data"]}  # O robô de respostas responde na mesma conversa
    return None

def _verificar_conta(usuario, senha, candidaturas, fabrica):
    servidor = config_mgr.get_config().get("imap_servidor") or "imap.gmail.com"
    chave_meta = f"inbox_ultima_verificacao:{usuario}"
    inicio = min(converter_data(c["criado_em"]) or datetime.now() for c in candidaturas)
    ultima = converter_data(cand_db.meta_obter(chave_meta))
    if ultima:
        inicio = max(inicio, ultima - timedelta(days=1))
    ids_enviados = cand_db.message_ids_enviados([c["id"] for c in candidaturas])
    emails = vinculo.emails_conhecidos(candidaturas, cand_db.contatos_guardados())

    novidades = []
    imap = conectar(servidor, usuario, senha, fabrica)
    try:
        status, _ = imap.select("INBOX", readonly=True)  # readonly: nada é marcado como lido
        if status != "OK":
            raise imaplib.IMAP4.error("não foi possível abrir a caixa de entrada")
        status, dados = imap.uid("SEARCH", None, "SINCE", data_imap(inicio))
        uids = dados[0].split() if status == "OK" and dados and dados[0] else []
        print_log(f"Caixa de entrada de {usuario}: {len(uids)} e-mail(s) desde {inicio:%d/%m/%Y} para conferir.")
        for lote in _lotes([u.decode() if isinstance(u, bytes) else u for u in uids], TAMANHO_LOTE):
            status, resposta = imap.uid("FETCH", ",".join(lote), f"(BODY.PEEK[HEADER.FIELDS ({CABECALHOS})])")
            if status != "OK":
                continue
            for uid, cabecalho in _respostas_fetch(resposta):
                novidade = _processar_mensagem(imap, analisar_cabecalhos(uid, cabecalho), candidaturas, ids_enviados, usuario, emails)
                if novidade:
                    novidades.append(novidade)
        cand_db.meta_salvar(chave_meta, cand_db.agora())
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    return novidades

def _dados_perfil_por_email(email_usuario):
    for nome, dados in profile_mgr.get_profiles_data().items():
        if (dados.get("email_usuario") or "").strip().lower() == email_usuario:
            return nome, dados
    return None, None

def verificar_respostas(fabrica=imaplib.IMAP4_SSL):
    """Confere a caixa de entrada de cada remetente que tem candidaturas abertas. Retorna a lista de novidades."""
    if not config_mgr.get_config().get("verificar_respostas_inbox", True):
        return []
    abertas = cand_db.abertas(desde=datetime.now() - timedelta(days=JANELA_MAXIMA_DIAS))
    if not abertas:
        return []

    por_remetente = {}
    for c in abertas:
        remetente = c.get("remetente") or (_dados_perfil_ativo_email())
        if remetente:
            por_remetente.setdefault(remetente, []).append(c)

    novidades = []
    for remetente, candidaturas in por_remetente.items():
        nome, dados = _dados_perfil_por_email(remetente)
        if not dados:
            print_log(f"Nenhum perfil cadastrado com o e-mail {remetente}: respostas não verificadas.")
            continue
        senha = profile_mgr.obter_senha_perfil(nome, dados)
        if not senha and not gmail_oauth.conectado(remetente):
            print_log(f"Perfil '{nome}' sem senha: não é possível verificar a caixa de entrada.")
            continue
        try:
            novidades += _verificar_conta(remetente, senha, candidaturas, fabrica)
        except (imaplib.IMAP4.abort, OSError) as e:  # A conexão caiu no meio ('socket error: EOF'): não é a senha (11/12/2026)
            print_log(f"Sem conexão com o servidor IMAP ({remetente}): {e}")
        except imaplib.IMAP4.error as e:
            print_log(f"Falha no login IMAP de {remetente}: {e}. Confira a senha de app e se o IMAP está ativo.")
    return novidades

def _dados_perfil_ativo_email():
    return (profile_mgr.get_active_profile_data("email_usuario") or "").strip().lower()


# --- Conserto dos e-mails guardados crus (antes da 4.18.0) ---
CHAVE_DO_CONSERTO = "conserto_emails_crus_4180"
_CRU = re.compile(r"\A\s*--[0-9A-Za-z'()+_,./:=?-]{8,70}\s+Content-Type:", re.I)
_PREAMBULO_CRU = re.compile(r"\A\s*--[0-9A-Za-z'()+_,./:=?-]{8,70}\s+Content-Type:[^\n]*?(?:Content-Transfer-Encoding:\s*[\w-]+\s*)", re.I)

def texto_cru(texto):
    """O texto guardado é um e-mail cru (começa na fronteira '--000...' seguida de 'Content-Type:')?"""
    return bool(_CRU.match(texto or ""))

def decodificar_texto_cru(texto):
    """O texto de um e-mail guardado cru, lido de verdade (sem as fronteiras, sem os códigos e sem o e-mail citado). Uma linha só (como o
    resumo da candidatura) tem as quebras perdidas: aí só os códigos são desfeitos."""
    if not texto_cru(texto):
        return texto
    lido = extrair_texto_mensagem(texto.encode("utf-8", "replace")) if "\n" in texto else ""
    if lido:
        return lido
    import quopri  # Import local: só o conserto usa
    sem_preambulo = _PREAMBULO_CRU.sub("", texto)
    sem_quebras = re.sub(r"=\s", "", sem_preambulo)  # '= ' é o que sobrou de uma quebra de linha do e-mail
    return remover_citacao(quopri.decodestring(sem_quebras.encode("utf-8", "replace")).decode("utf-8", "replace")).strip() or texto

CHAVE_DO_CONSERTO_SOCIAL = "conserto_notificacoes_sociais_4212"

def consertar_notificacoes_sociais():
    """Uma vez: tira do funil as 'inscrições' que eram notificações de rede social (o assunto do e-mail ficou no lugar da vaga). Só as
    registradas pelo e-mail de uma plataforma, sem entrevista marcada. Retorna quantas saíram."""
    if cand_db.meta_obter(CHAVE_DO_CONSERTO_SOCIAL):
        return 0
    falsas = [c for c in cand_db.listar() if (c.get("origem") or "").startswith("E-mail da ") and (c.get("destinatario") or "").startswith(cand_db.PREFIXO_LINK)
              and inscricoes.notificacao_social(c.get("assunto") or c.get("vaga")) and c.get("status") in (cand_db.ENVIADO, cand_db.RESPONDEU)]
    for c in falsas:
        cand_db.excluir(c["id"])
    cand_db.meta_salvar(CHAVE_DO_CONSERTO_SOCIAL, cand_db.agora())
    if falsas:
        print_log(f"Tirei do funil {len(falsas)} 'inscrição(ões)' que eram notificações do LinkedIn (alguém publicou ou compartilhou algo), "
                  "e não candidaturas suas.")
    return len(falsas)

CHAVE_DO_CONSERTO_GOLPE = "conserto_golpes_nas_respostas_4212"

def consertar_golpes_nas_respostas():
    """Uma vez: a resposta de recrutador com sinal de golpe que já tinha virado 'Entrevista' ou 'Proposta' (em 10/11/2026, a seleção levada
    para o Telegram) volta a 'Respondeu', fria, com o aviso no resumo, e o rascunho de boa notícia para quem manda as vagas é descartado.
    Retorna quantas candidaturas mudaram."""
    import modules.filtro_golpe as filtro_golpe  # Imports locais: só o conserto usa
    import modules.conversa_de_volta as volta
    if cand_db.meta_obter(CHAVE_DO_CONSERTO_GOLPE):
        return 0
    mudaram = 0
    for linha in cand_db.robo_listar(1000):
        sinais = filtro_golpe.sinais_de_golpe(linha.get("mensagem"))
        c = cand_db.obter(linha["candidatura_id"]) if sinais else None
        if not c or c.get("status") not in (cand_db.ENTREVISTA, cand_db.OFERTA):
            continue
        cand_db.alterar_status(c["id"], cand_db.RESPONDEU, descricao=f"{filtro_golpe.PREFIXO_DA_RESPOSTA.lower()} ({', '.join(sinais)}): "
                                                                     "o app tinha marcado como entrevista")
        cand_db.atualizar(c["id"], resposta_resumo=filtro_golpe.resumo_de_golpe(sinais)[:300], temperatura=2)
        for registro in cand_db.retornos_pendentes():
            if (registro.get("chave") or "").startswith(f"noticia:{c['id']}:"):
                volta.descartar(registro["id"])
        mudaram += 1
    cand_db.meta_salvar(CHAVE_DO_CONSERTO_GOLPE, cand_db.agora())
    if mudaram:
        print_log(f"⚠ {mudaram} resposta(s) de recrutador com cara de golpe (a seleção levada para o Telegram) deixaram de contar como entrevista. "
                  "Não pague nada nem saia do e-mail ou do WhatsApp da empresa.")
    return mudaram

def consertar_textos_crus():
    """Uma vez: os e-mails de recrutador guardados crus antes da 4.18.0 (no robô de respostas, no resumo da candidatura e na linha do
    tempo) passam a ter o texto de verdade. Retorna quantos textos mudaram."""
    if cand_db.meta_obter(CHAVE_DO_CONSERTO):
        return 0
    mudaram = cand_db.consertar_textos(texto_cru, decodificar_texto_cru, _resumo_curto)
    cand_db.meta_salvar(CHAVE_DO_CONSERTO, cand_db.agora())
    if mudaram:
        print_log(f"Consertei {mudaram} texto(s) de e-mail de recrutador que tinham ficado com códigos ('Ol=C3=A1!') antes da 4.18.0.")
    return mudaram
