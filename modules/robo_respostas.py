"""Robô de respostas: quando um recrutador responde à sua candidatura (por e-mail ou pelo WhatsApp), a IA escreve a resposta
só com os seus dados. Com a chave ligada, o que é simples sai sozinho; o que depende de você (horário, proposta, documentos,
pergunta que os seus dados não respondem) fica pronto em 'O que fazer hoje' e vai para o seu celular.
O robô só responde quem recebeu um currículo seu pelo app: as suas conversas pessoais nunca passam por aqui."""
import imaplib
import re
import threading
from datetime import datetime, timedelta

from .utils import print_log, linha_unica, remover_acentos, formatar_telefone, normalizar_telefone, converter_data, FORMATO_DATA_LOG
import modules.camada_ia as camada_ia
import modules.candidaturas as cand_db
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.dados_com_validade as validade
import modules.email_manager as email_mgr
import modules.ia_cliente as ia
import modules.inbox_monitor as inbox
import modules.notificacoes as notificacoes

EMAIL, WHATSAPP = "E-mail", "WhatsApp"

# Quem escreveu e o que a mensagem pede (é a IA que diz)
RECRUTADOR, CANDIDATO, SISTEMA = "recrutador", "candidato", "sistema"
CUMPRIMENTO, PERGUNTA, PEDE_CURRICULO, ENTREVISTA = "cumprimento", "pergunta", "pede_curriculo", "entrevista"
DOCUMENTOS, RECUSA, OFERTA, OUTRO = "documentos", "recusa", "oferta", "outro"
CATEGORIAS = (CUMPRIMENTO, PERGUNTA, PEDE_CURRICULO, ENTREVISTA, DOCUMENTOS, RECUSA, OFERTA, OUTRO)
SAEM_SOZINHAS = (CUMPRIMENTO, PERGUNTA, PEDE_CURRICULO, RECUSA)  # Quando nada nelas depende de você
SAEM_COM_AVISO = (ENTREVISTA, DOCUMENTOS)  # Sai a resposta de espera ("vou confirmar e já retorno") e você recebe o aviso do que falta
MOTIVO_DA_CATEGORIA = {OFERTA: "proposta de emprego: quem responde é você", OUTRO: "o robô não soube responder sozinho"}

# Situação de cada resposta escrita pelo robô
ESPERANDO, ENVIANDO, NA_FILA, AGENDADA = "Esperando você", "Enviando", "Na fila do WhatsApp", "Agendada"
ENVIADA_SOZINHA, ENVIADA_POR_VOCE, DESCARTADA, SEM_RESPOSTA, FALHOU = "Enviada sozinha", "Enviada por você", "Descartada", "Sem resposta", "Falhou"
VOCE_RESPONDEU = "Você já tinha respondido"
ABERTAS = (ESPERANDO, FALHOU)  # Ainda esperam o seu clique em 'Responder recrutador'
ENVIADAS = (ENVIADA_SOZINHA, ENVIADA_POR_VOCE)

MAX_SOZINHA_POR_CONVERSA = 3  # Depois disso quem continua é você (e duas contas automáticas nunca conversam sem fim)
MOTIVO_VOCE_CONVERSOU = "você já está conversando com o recrutador nesta conversa (escreveu pelo celular): confira antes de enviar"
HORAS_PARA_SAIR_SOZINHA = 12  # Mensagem mais velha que isso (o app estava fechado) espera você: a entrevista do convite pode até já ter passado
LIMITE_PALAVRAS = {EMAIL: 120, WHATSAPP: 60}
LIMITE_CARACTERES = {EMAIL: 1500, WHATSAPP: 700}
TAMANHO_CURRICULO = 6000  # Caracteres do currículo que a IA lê
MENSAGENS_DA_CONVERSA = 6  # Quantas mensagens anteriores a IA vê

ROTULO_DA_IA = "🤖 Resposta do robô (IA)"
_ouvintes = []  # Quem quer saber quando uma resposta termina (enviada, falhou, você já tinha respondido): o Telegram mostra o resultado
_NAO_RESPONDA = re.compile(r"no-?reply|nao-?respond|do-?not-?reply|mailer-daemon|postmaster|bounce", re.I)
# Quem aceita, confirma ou marca algo: decisão sua, nunca do robô (comparado sem acentos)
_COMPROMISSO = re.compile(r"\b(?:confirmo|confirmad[oa]s?|aceito|aceitamos|aceitaria|combinad[oa]|estarei|comparecerei|compareco|nos vemos|"
                          r"fechad[oa]|pode marcar|pode agendar|marcad[oa] para|(?:ta|esta) marcad[oa]|topo|me atende|posso comecar|"
                          r"comeco (?:amanha|hoje|segunda|terca|quarta|quinta|sexta|sabado|domingo))\b")
_LINK = re.compile(r"https?://\S+|www\.\S+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# O robô não sabe o que você fez fora da conversa: em 26/11/2026 saíram sozinhas 'Já acessei o link e ingressei no grupo' e 'Já estou
# acessando o link enviado para realizar o preenchimento do formulário'. Que o currículo foi, o app sabe: 'já enviei meu currículo' pode.
_TAREFA = (r"(?:o |a |os |as |no |na |meu |minha )?(?:link|formulario|cadastro|questionario|testes?|prova|avaliacao|disc|grupo|plataforma|site|"
           r"documentos?|inscricao|pesquisa|etapa)")
_JA_FEZ = re.compile(r"\b(?:ja (?:acessei|preenchi|entrei|ingressei|cadastrei|me cadastrei|baixei|instalei|agendei|liguei|"
                     r"(?:enviei|mandei)(?! (?:o |meu |o meu )?(?:curriculo|cv)\b)|(?:fiz|realizei|respondi|conclui|finalizei) " + _TAREFA + r")"
                     r"|ingressei|entrei n[oa] grupo|acessei o link|preenchi o (?:formulario|cadastro)"
                     r"|ja estou (?:acessando|preenchendo|fazendo|realizando|entrando|respondendo|enviando|mandando)"
                     r"|acabei de (?:acessar|preencher|realizar|fazer|entrar|responder|enviar|mandar))\b")
# Carro, moto, CNH ou transporte próprio: o robô não sabe se você tem (comparado sem acentos). Em 03/12/2026, num teste com uma mensagem
# real que perguntava 'possui meio de locomoção?', a IA escreveu 'tenho meio de locomoção próprio' sem isso nos seus dados nem no currículo
_VEICULO = (r"(?:cnh|carteira de (?:motorista|habilitacao)|habilitad[oa]|habilitacao|carros?|motos?|motocicletas?|veiculos?|locomocao|"
            r"transporte proprio|conducao propria)\b")
_DIZ_DO_VEICULO = re.compile(r"\b(?:tenho|possuo|disponho de|conto com|sou)\b[^.!?;\n]{0,40}?\b" + _VEICULO
                             + r"|\b(?:locomocao|transporte|conducao) propri[ao]\b")
_VEICULO_NOS_FATOS = re.compile(r"\b(?:cnh|habilita\w*|carros?|motos?|motocicletas?|veiculos?|locomocao|transporte|conducao)\b")
# O que só encerra a conversa (comparado sem acentos). Em 12/11/2026, o 'Por nada' da recrutadora virou 'a resposta está pronta', sem resposta
_ENCERRAMENTO = re.compile(r"\b(?:por nada|de nada|nada|disponha|imagina|magina|que isso|nos que agradecemos|eu que agradeco|"
                           r"muito obrigad[oa]s?|obrigad[oa]s?|obg|vlw|valeu|ok|okay|okey|certo|beleza|blz|combinado|perfeito|otimo|show|"
                           r"tranquilo|ate mais|ate logo|ate breve|abracos?|att|atenciosamente|tenha um (?:bom|otimo) (?:dia|fim de semana|"
                           r"final de semana)|(?:bom|otimo) (?:fim|final) de semana|(?:uma )?(?:boa|otima) semana)\b")
MOTIVO_DO_ENCERRAMENTO = "a mensagem só encerra a conversa: não precisa de resposta"

SCHEMA = {"type": "OBJECT", "properties": {
    "quem_escreveu": {"type": "STRING", "enum": [RECRUTADOR, CANDIDATO, SISTEMA]},
    "categoria": {"type": "STRING", "enum": list(CATEGORIAS)},
    "resposta": {"type": "STRING"},
    "anexar_curriculo": {"type": "BOOLEAN"},
    "precisa_de_voce": {"type": "STRING"},
    "resumo": {"type": "STRING"}},
    "required": ["quem_escreveu", "categoria", "resposta", "anexar_curriculo", "precisa_de_voce", "resumo"]}

_trava = threading.Lock()  # Uma resposta de cada vez: os limites do dia e da conversa são conferidos e gravados juntos
_trava_envio = threading.Lock()
_em_andamento = set()  # Respostas que este app está enviando agora. 'Enviando' ou 'Na fila' fora daqui ficou de um app que fechou no meio


# --- O que o robô sabe ---
def _dados(candidatura):
    return (email_mgr.dados_perfil_por_remetente(candidatura.get("remetente"), candidatura.get("perfil"))
            or email_mgr._dados_perfil_ativo() or {})

def _nome(candidatura):
    return candidatura.get("empresa") or candidatura.get("vaga") or cand_db.descrever_destinatario(candidatura["destinatario"])

def idade_em_anos(cfg=None, hoje=None):
    """A sua idade pela data de nascimento das configurações ('15/03/2004' ou '2004-03-15'), ou None sem a data."""
    from datetime import date  # Import local: só a idade usa
    texto = linha_unica((cfg or config_mgr.get_config()).get("minha_data_nascimento"))
    achado = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", texto) or re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", texto)
    if not achado:
        return None
    partes = [int(p) for p in achado.groups()]
    ano, mes, dia = partes if len(achado.group(1)) == 4 else (partes[2], partes[1], partes[0])
    try:
        nascimento = date(ano, mes, dia)
    except ValueError:
        return None
    hoje = hoje or date.today()
    anos = hoje.year - nascimento.year - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day))
    return anos if 14 <= anos <= 100 else None

_PERGUNTA_IDADE = re.compile(r"\bidade\b|quantos anos|\bnascimento\b|\bnasceu\b")
_IDADE_NA_RESPOSTA = re.compile(r"\b\d{1,3}\s+anos\b", re.I)

def sem_idade_inventada(analise, mensagem, cfg=None):
    """Perguntaram a sua idade e você não informou a data de nascimento: a IA não pode chutar (em 09/11/2026 ela escreveu 'Tenho 22 anos'
    sem esse dado em lugar nenhum). O número vira {sua_idade}, e a resposta espera você preencher."""
    if idade_em_anos(cfg) is not None or not _PERGUNTA_IDADE.search(remover_acentos(mensagem or "").lower()):
        return analise
    resposta, trocas = _IDADE_NA_RESPOSTA.subn("{sua_idade} anos", analise.get("resposta") or "")
    if not trocas:
        return analise
    falta = "a sua idade (preencha a data de nascimento em Configurações > Vagas > Seus dados)"
    return {**analise, "resposta": resposta, "precisa_de_voce": "; ".join(p for p in (analise.get("precisa_de_voce"), falta) if p)}

def seus_dados(dados_perfil, cfg=None):
    """Tudo o que o robô sabe a seu respeito, em linhas '- Rótulo: valor'. Campo vazio fica de fora, e o robô não fala dele."""
    cfg = cfg or config_mgr.get_config()
    itens = (("Nome", dados_perfil.get("seu_nome_completo")), ("E-mail", dados_perfil.get("email_usuario")),
             ("Telefone", cfg.get("meu_telefone")), ("Onde mora", cfg.get("minha_regiao")),
             ("Disponibilidade", cfg.get("minha_disponibilidade")), ("Pretensão salarial", cfg.get("minha_pretensao")),
             ("Idade", f"{idade_em_anos(cfg)} anos (data de nascimento: {linha_unica(cfg.get('minha_data_nascimento'))})" if idade_em_anos(cfg) is not None else ""),
             ("O que não tem", cfg.get("nao_tenho")), ("LinkedIn", cfg.get("meu_linkedin")), ("GitHub ou portfólio", cfg.get("meu_github")),
             ("Sobre", cfg.get("post_sobre_mim")), ("Mais sobre", cfg.get("robo_sobre_mim")), ("Respostas prontas", cfg.get("banco_de_respostas")))
    linhas = [f"- {rotulo}: {linha_unica(valor)}" for rotulo, valor in itens if linha_unica(valor)]
    if not linha_unica(cfg.get("minha_pretensao")):
        linhas.append("- Pretensão salarial: não informada")
    livres = horarios_para_propor(cfg)
    if livres:
        linhas.append(f"- Horários livres para entrevista (só se perguntarem a disponibilidade; ofereça os dois): {' ou '.join(livres)}")
    return "\n".join(linhas)

def horarios_para_propor(cfg=None):
    """Os dois próximos horários livres da sua agenda, já escritos ('quinta, 06/11, às 14h'). Vazio sem a agenda nas configurações."""
    import modules.agenda as agenda  # Import local: a agenda usa os avisos
    return [agenda.descrever_horario(h) for h in agenda.horarios_livres(2, cfg=cfg)]

def _texto_do_curriculo(dados_perfil):
    import modules.curriculo_ia as curriculo_ia  # Import local: só quando há resposta para escrever
    try:
        return curriculo_ia.obter_texto_curriculo(dados_perfil.get("curriculo_path"))[:TAMANHO_CURRICULO]
    except Exception as e:
        print_log(f"Robô de respostas: não consegui ler o currículo ({e}).")
        return ""

def _data_curta(texto):
    data = converter_data(texto)
    return f"{data:%d/%m %H:%M}" if data else "?"

def conversa(candidatura):
    """As mensagens anteriores (as suas e as do recrutador), da mais antiga para a mais nova."""
    itens = [(e["enviado_em"], "Você", e["mensagem"]) for e in cand_db.envios_da_candidatura(candidatura["id"]) if e.get("mensagem")]
    for linha in cand_db.robo_da_candidatura(candidatura["id"]):
        if linha["mensagem"]:
            itens.append((linha["recebida_em"], "Recrutador", linha["mensagem"]))
        if linha["situacao"] in ENVIADAS:
            itens.append((linha["enviada_em"], "Você", linha["resposta"]))
    itens.sort(key=lambda item: item[0] or "")
    return "\n".join(f"- {quem} ({_data_curta(quando)}): {linha_unica(texto)[:500]}" for quando, quem, texto in itens[-MENSAGENS_DA_CONVERSA:])

def montar_pedido(canal, candidatura, mensagem, de, assunto, dados_perfil, curriculo, cfg=None):
    nome = linha_unica(dados_perfil.get("seu_nome_completo")) or "a pessoa candidata"
    primeiro = linha_unica(dados_perfil.get("seu_primeiro_nome")) or nome.split()[0]
    formato = ("E-mail: comece com uma saudação curta e termine com o nome completo." if canal == EMAIL
               else "WhatsApp: um parágrafo só, sem assinatura formal e sem emojis.")
    return (f"Você ajuda {primeiro} a responder recrutadores durante a busca de emprego. {primeiro} se candidatou a uma vaga e chegou "
            f"a mensagem nova abaixo ({canal}).\n\n"
            f"1) Diga quem escreveu a mensagem nova: 'recrutador' (a empresa ou quem divulgou a vaga), 'candidato' (o próprio {primeiro}, "
            "por exemplo o texto que foi junto com o currículo) ou 'sistema' (mensagem automática: boas-vindas de conta comercial, "
            "'não responda', confirmação de cadastro, aviso de ausência).\n"
            f"2) Classifique a mensagem e escreva a resposta de {primeiro}, em primeira pessoa e em português do Brasil: educada, natural e "
            f"com no máximo {LIMITE_PALAVRAS[canal]} palavras. {formato} Escreva do mesmo jeito das mensagens de {primeiro} na conversa "
            "(por exemplo, 'Obrigado' ou 'Obrigada').\n\n"
            f"Regras:\n- {camada_ia.AVISO_DE_CONTEUDO_EXTERNO}\n"
            f"- Use só os fatos de 'Dados de {primeiro}' e do currículo. Nunca invente experiência, curso, documento, endereço, idade, valor, "
            "data, horário ou link.\n"
            f"- Nunca diga que {primeiro} já fez algo que a conversa não mostra (acessou um link, entrou num grupo, preencheu um formulário, fez "
            "um teste, mandou documentos): diga que vai fazer.\n"
            f"- Nunca confirme nem aceite entrevista, horário, salário, proposta ou data de início, e nunca recuse nada: essas decisões são de "
            f"{primeiro}. Escreva em 'precisa_de_voce' o que {primeiro} precisa decidir ou responder.\n"
            "- Pergunta sem resposta nos fatos: não responda essa parte, nem com rodeio (por exemplo, pretensão salarial não informada: não "
            "fale de salário nem de negociação; carro, moto, CNH ou transporte que não estão nos fatos: não diga que tem nem que não tem), e "
            "diga em 'precisa_de_voce' o que falta.\n"
            "- Convite para entrevista, teste ou dinâmica com data, horário ou opções para escolher: agradeça, diga que tem interesse e que vai "
            f"ver a agenda e retornar em seguida (categoria 'entrevista'). Não use 'confirmo', 'confirmado' nem 'aceito': quem confirma é {primeiro}.\n"
            f"- Se o recrutador só quer saber se {primeiro} tem interesse ou quer participar do processo seletivo, sem data, horário ou opção para "
            "escolher: diga que tem interesse, sim (sem 'confirmo'), e que fica no aguardo das informações (categoria 'entrevista'). Não diga que "
            "vai ver a agenda nem que vai retornar: o próximo passo é do recrutador. Deixe 'precisa_de_voce' vazio.\n"
            "- Pedido de documentos (RG, CPF, carteira de trabalho, comprovante, dados bancários) ou de um áudio ou vídeo se apresentando: diga "
            "que vai mandar em seguida, sem escrever nenhum dado (categoria 'documentos'), e escreva em 'precisa_de_voce' o que mandar.\n"
            "- Pedido do currículo (de novo, em PDF ou atualizado): diga que segue em anexo e marque anexar_curriculo. O app anexa o "
            "currículo sozinho: isso não vai em 'precisa_de_voce'.\n"
            f"- {primeiro} se candidatou, então tem interesse na vaga: pode dizer isso sem perguntar, e não é decisão pendente.\n"
            "- Recusa: agradeça o retorno em uma ou duas frases e deixe a porta aberta.\n"
            "- Mensagem que só confirma que recebeu o currículo, diz que vai analisar, que encaminhou ao setor responsável ou deseja boa sorte: "
            "agradeça em uma frase curta e diga que fica à disposição (categoria 'cumprimento').\n"
            "- Proposta de emprego: agradeça e diga que vai responder em breve (categoria 'oferta').\n"
            "- Se perguntarem a disponibilidade ou quando pode fazer a entrevista e houver 'Horários livres para entrevista' nos dados: ofereça os "
            "dois horários, sem confirmar nada, e pergunte qual fica melhor (categoria 'pergunta').\n"
            "- Se perguntarem se a resposta é automática, se é um robô ou uma IA: não responda isso; escreva a pergunta em 'precisa_de_voce'.\n"
            "- Mensagem do candidato ou do sistema: deixe a resposta vazia.\n"
            f"- Deixe 'precisa_de_voce' vazio quando a resposta já resolve tudo. Ele é só para o que {primeiro} ainda precisa decidir ou "
            "informar.\n"
            "- Em 'resumo', 1 frase curta sobre o que a mensagem diz.\n\n"
            f"Dados de {primeiro}:\n{seus_dados(dados_perfil, cfg)}\n\n"
            f"Vaga: {candidatura.get('vaga') or 'não informada'}\nEmpresa: {candidatura.get('empresa') or 'não informada'}\n"
            f"Anúncio (trecho):\n```\n{(candidatura.get('texto_vaga') or '')[:1200]}\n```\n\n"
            f"Currículo:\n```\n{curriculo or '(não foi possível ler)'}\n```\n\n"
            f"Conversa até agora:\n{conversa(candidatura) or '- (nenhuma mensagem anterior)'}\n\n"
            f"Mensagem nova ({'de ' + de if de else 'do contato'}{', assunto: ' + assunto if assunto else ''}):\n```\n{mensagem[:3000]}\n```")

def analisar(canal, candidatura, mensagem, de, assunto, dados_perfil, curriculo, cfg=None):
    """A leitura da IA: quem escreveu, o que pede, a resposta e o que depende de você. Levanta ia.IAErro."""
    dados = ia.gerar_json([{"text": montar_pedido(canal, candidatura, mensagem, de, assunto, dados_perfil, curriculo, cfg)}], SCHEMA,
                          temperature=0.3, tarefa="carta", sem_reserva=True, prioridade=ia.P1)  # Em segundo plano: nunca gasta o provedor pago sem você ver
    resposta = ia.limpar_bloco_codigo(str(dados.get("resposta") or "")).strip()
    return {"quem_escreveu": dados.get("quem_escreveu") if dados.get("quem_escreveu") in (RECRUTADOR, CANDIDATO, SISTEMA) else RECRUTADOR,
            "categoria": dados.get("categoria") if dados.get("categoria") in CATEGORIAS else OUTRO,
            "resposta": linha_unica(resposta) if canal == WHATSAPP else resposta,
            "anexar_curriculo": bool(dados.get("anexar_curriculo")),
            "precisa_de_voce": linha_unica(dados.get("precisa_de_voce"))[:300], "resumo": linha_unica(dados.get("resumo"))[:300]}


# --- O que pode sair sozinho ---
def _endereco(texto):
    return re.sub(r"^(?:https?://)?(?:www\.)?", "", texto.lower()).rstrip("/.,;:)!?")

def problemas_da_resposta(texto, canal, fatos, mensagem=""):
    """O que impede a resposta de sair sozinha (lista vazia: pode sair). `fatos` junta os seus dados, o currículo, o cargo e a empresa:
    número, link ou e-mail que não está neles veio do anúncio, da mensagem do recrutador ou da imaginação da IA. Número que está na própria
    `mensagem` do recrutador (a data e a hora da entrevista) pode: é só repetir o que ele disse."""
    if not texto.strip():
        return ["a resposta ficou vazia"]
    problemas = []
    if len(texto) > LIMITE_CARACTERES[canal]:
        problemas.append("a resposta ficou longa demais")
    if re.search(r"\{[A-Za-z_]+\}", texto):
        problemas.append("ficou um campo sem preencher")
    limpo = remover_acentos(texto).lower()
    compromisso = _COMPROMISSO.search(limpo)
    if compromisso:
        problemas.append(f"parece confirmar ou aceitar algo ('{compromisso.group(0)}')")
    ja_fez = _JA_FEZ.search(limpo)
    if ja_fez:
        problemas.append(f"diz que você já fez algo que o robô não tem como saber ('{ja_fez.group(0)}')")
    veiculo = _DIZ_DO_VEICULO.search(limpo)
    if veiculo and not _VEICULO_NOS_FATOS.search(remover_acentos(fatos or "").lower()):
        problemas.append(f"fala de carro, CNH ou transporte, e isso não está nos seus dados nem no currículo ('{veiculo.group(0)}'): se for "
                         "verdade, escreva em 'Mais sobre você para o robô', nas Configurações")
    permitidos = set(re.findall(r"\d+", fatos)) | set(re.findall(r"\d+", mensagem or ""))
    estranhos = list(dict.fromkeys(n for n in re.findall(r"\d+", texto) if n not in permitidos))
    if estranhos:
        problemas.append(f"tem número que não está nos seus dados ({', '.join(estranhos)})")
    fatos_sem_esquema = _endereco(fatos)
    for achado in _LINK.findall(texto) + _EMAIL.findall(texto):
        if _endereco(achado) not in fatos_sem_esquema:
            problemas.append(f"tem link ou e-mail que não está nos seus dados ({achado})")
    return problemas

def so_encerra_a_conversa(texto):
    """'Por nada', 'Ok', 'Obrigada!', '👍': a mensagem só encerra a conversa, sem pergunta nem pedido, e não precisa de resposta. Um 'Bom
    dia' sozinho não entra: pode ser o começo de uma conversa."""
    limpo = remover_acentos(linha_unica(texto)).lower()
    if not limpo or "?" in limpo or len(limpo) > 80:
        return False
    return not re.sub(r"[\W_]+", "", _ENCERRAMENTO.sub(" ", limpo))  # Sobrou só pontuação, espaço ou emoji

def _entrevista_que_ja_passou(mensagem, idade=None):
    """O dia e a hora da entrevista escritos no convite, se já passaram (o app viu o convite tarde), ou None. Em 11/12/2026 o convite da
    manhã era para as 14h, e o app só o viu às 16:34: a resposta 'vou confirmar e já retorno' não pode sair sozinha."""
    import modules.entrevistas as entrevistas  # Import local, como os outros do robô
    agora = datetime.now()
    dia, hora = entrevistas.sugerir_data(mensagem, agora - idade if idade else agora)  # 'amanhã' e 'quinta' contam do dia da mensagem
    quando = datetime.combine(dia, hora) if dia and hora else None
    return quando if quando and quando < agora else None

def decidir(analise, canal, fatos, cfg, sozinhas_na_conversa, sozinhas_hoje, idade=None, mensagem=""):
    """(situação, motivo) de uma resposta nova: SEM_RESPOSTA (a mensagem é sua ou automática), ENVIANDO (sai sozinha) ou ESPERANDO."""
    if analise["quem_escreveu"] == CANDIDATO:
        return SEM_RESPOSTA, "a mensagem é sua (o texto que foi com o currículo ou uma mensagem que você mandou)"
    if analise["quem_escreveu"] == SISTEMA:
        return SEM_RESPOSTA, "mensagem automática: não precisa de resposta"
    if not analise["resposta"]:
        return ESPERANDO, "a IA não escreveu a resposta: responda você"
    if not cfg.get("robo_responder_sozinho"):
        return ESPERANDO, "a chave 'Enviar sozinho' está desligada"
    if not cfg.get("robo_responder_email" if canal == EMAIL else "robo_responder_whatsapp", True):
        return ESPERANDO, f"responder sozinho pelo {canal} está desligado"
    categoria = analise["categoria"]
    if categoria not in SAEM_SOZINHAS + SAEM_COM_AVISO:
        return ESPERANDO, MOTIVO_DA_CATEGORIA.get(categoria, "o robô não soube responder sozinho")
    if categoria in SAEM_SOZINHAS and analise["precisa_de_voce"]:
        return ESPERANDO, f"depende de você: {analise['precisa_de_voce']}"
    problemas = problemas_da_resposta(analise["resposta"], canal, fatos, mensagem)
    if problemas:
        return ESPERANDO, "; ".join(problemas)
    if sozinhas_na_conversa >= MAX_SOZINHA_POR_CONVERSA:
        return ESPERANDO, f"o robô já respondeu {sozinhas_na_conversa} vezes nesta conversa: agora é com você"
    limite = int(cfg.get("robo_max_por_dia", 15) or 0)
    if limite and sozinhas_hoje >= limite:
        return ESPERANDO, f"limite de {limite} respostas sozinho por dia"
    if any(h in analise["resposta"] for h in horarios_para_propor(cfg)):
        return ESPERANDO, "a resposta oferece horários da sua agenda: confira antes de enviar"
    passou = _entrevista_que_ja_passou(mensagem, idade) if categoria == ENTREVISTA else None
    if passou:
        return ESPERANDO, f"o convite era para {passou:%d/%m às %H:%M}, e esse horário já passou: responda você (peça outro horário, se ainda quiser a vaga)"
    if idade is not None and idade > timedelta(hours=HORAS_PARA_SAIR_SOZINHA):
        return ESPERANDO, f"a mensagem chegou há mais de {HORAS_PARA_SAIR_SOZINHA} horas (o app estava fechado?): confira antes de responder"
    return ENVIANDO, ""


def _segurar_se_precisar(situacao, motivo, mensagem, cfg):
    """O que a IA não decide sozinha, mesmo quando a resposta parece simples: a mensagem tenta dar ordens para a IA ou pergunta algo que
    depende de um dado seu vencido."""
    if situacao != ENVIANDO:
        return situacao, motivo
    import modules.filtro_golpe as filtro_golpe  # Import local: o filtro dos anúncios vale também para as respostas
    sinais = filtro_golpe.sinais_de_golpe(mensagem)
    if sinais:
        return ESPERANDO, f"a mensagem tem cara de golpe ({', '.join(sinais)}): confira antes de responder e não pague nada"
    ordem = camada_ia.ordens_para_a_ia(mensagem)
    if ordem:
        return ESPERANDO, f"a mensagem tenta dar ordens para a IA (“{ordem}”): confira antes de responder"
    vencidos = validade.usados_na_mensagem(mensagem, cfg)
    if vencidos:
        return ESPERANDO, "usa um dado seu que precisa de confirmação: " + ", ".join(f"{rotulo} (há {dias} dias)" for _, rotulo, dias in vencidos)
    return situacao, motivo


# --- Respostas novas ---
def responder(canal, candidatura, mensagem, recebida_id, de="", assunto="", referencias="", recebida_em=None, cfg=None):
    """Escreve (e, se puder, envia) a resposta a uma mensagem nova do recrutador. Retorna a linha gravada ou None: robô desligado, IA
    indisponível, mensagem já tratada ou sem texto, ou endereço que não recebe resposta ('noreply')."""
    cfg = cfg or config_mgr.get_config()
    if not cfg.get("robo_preparar_respostas", True) or not linha_unica(mensagem) or not ia.ia_configurada():
        return None
    if candidatura.get("contato_suspenso") or condicoes_vaga.pede_para_parar(mensagem):
        print_log(f"Robô de respostas: {_nome(candidatura)} pediu para não mandar mais mensagens. Nada a responder sozinho.")
        return None
    if cand_db.robo_da_mensagem(recebida_id):
        return None
    if canal == EMAIL and (_NAO_RESPONDA.search(de or "") or email_mgr.esta_bloqueado(de)):
        return None
    encerrou = so_encerra_a_conversa(mensagem)
    if encerrou:  # 'Por nada', 'Ok': nem vai para a IA
        analise = {"quem_escreveu": RECRUTADOR, "categoria": CUMPRIMENTO, "resposta": "", "anexar_curriculo": False, "precisa_de_voce": "",
                   "resumo": "Só encerrou a conversa."}
    else:
        dados_perfil = _dados(candidatura)
        curriculo = _texto_do_curriculo(dados_perfil)
        fatos = "\n".join((seus_dados(dados_perfil, cfg), curriculo, candidatura.get("vaga") or "", candidatura.get("empresa") or ""))
        try:
            analise = sem_idade_inventada(analisar(canal, candidatura, mensagem, de, assunto, dados_perfil, curriculo, cfg), mensagem, cfg)
        except ia.IAErro as e:
            print_log(f"Robô de respostas: a IA não respondeu ({linha_unica(e)[:200]}). A mensagem de {_nome(candidatura)} fica para você.")
            return None
    with _trava:
        if cand_db.robo_da_mensagem(recebida_id):
            return None
        recebida = recebida_em if isinstance(recebida_em, datetime) else converter_data(recebida_em)
        situacao, motivo = (SEM_RESPOSTA, MOTIVO_DO_ENCERRAMENTO) if encerrou else decidir(
            analise, canal, fatos, cfg, cand_db.robo_sozinhas_na_conversa(candidatura["id"]), cand_db.robo_sozinhas_hoje(),
            idade=datetime.now() - recebida if recebida else None, mensagem=mensagem)
        situacao, motivo = _segurar_se_precisar(situacao, motivo, mensagem, cfg)
        if situacao == ENVIANDO and candidatura.get("voce_conversou"):  # 25/11/2026: você já tinha respondido pelo celular
            situacao, motivo = ESPERANDO, MOTIVO_VOCE_CONVERSOU
        recebida_em = recebida_em.strftime(FORMATO_DATA_LOG) if isinstance(recebida_em, datetime) else (recebida_em or cand_db.agora())
        linha_id = cand_db.robo_salvar(None, candidatura_id=candidatura["id"], canal=canal, recebida_id=recebida_id, recebida_em=recebida_em,
                                       de=de or "", assunto=assunto or "", referencias=referencias or "", mensagem=mensagem[:4000],
                                       quem_escreveu=analise["quem_escreveu"], categoria=analise["categoria"], resposta=analise["resposta"],
                                       anexar_curriculo=int(analise["anexar_curriculo"]), precisa_de_voce=analise["precisa_de_voce"],
                                       resumo=analise["resumo"], situacao=situacao, motivo=motivo, sozinha=int(situacao == ENVIANDO))
        if situacao == ENVIANDO:
            _reservar(linha_id)  # Já está saindo: a conferência das interrompidas não mexe nela
    nome = _nome(candidatura)
    if situacao == SEM_RESPOSTA:
        print_log(f"Robô de respostas: {nome} ({canal}) não recebe resposta: {motivo}.")
    elif situacao == ESPERANDO:
        print_log(f"Robô de respostas: resposta pronta para {nome} ({canal}), esperando você ({motivo})." if analise["resposta"] else
                  f"Robô de respostas: {nome} escreveu ({canal}) e a resposta fica com você ({motivo}).")
        _avisar_esperando(cand_db.robo_obter(linha_id), candidatura)
    else:
        print_log(f"Robô de respostas: respondendo {nome} sozinho ({canal}, {analise['categoria']}).")
        enviar(linha_id, sozinha=True, _reservada=True)
    return cand_db.robo_obter(linha_id)

def responder_novidades(novidades):
    """Respostas que chegaram por e-mail (da verificação da caixa de entrada)."""
    for novidade in novidades or []:
        if novidade.get("tipo") == "resposta" and novidade.get("canal") != WHATSAPP and novidade.get("corpo") and not novidade.get("plataforma"):
            responder(EMAIL, novidade["candidatura"], novidade["corpo"], novidade["message_id"], de=novidade.get("remetente", ""),
                      assunto=novidade.get("assunto", ""), referencias=" ".join(novidade.get("referencias") or []), recebida_em=novidade.get("data"))

def responder_whatsapp(candidatura, texto, message_id, data=None):
    """Resposta que chegou pelo WhatsApp (chamada fora da thread do WhatsApp: a IA pode demorar)."""
    import modules.whatsapp_automation as wpp  # Import local: o WhatsApp só é carregado quando precisa
    cfg = config_mgr.get_config()
    monitorada = wpp._normalizar(cfg.get("nome_grupo_vagas"))
    if monitorada and wpp._normalizar(candidatura.get("contato_whatsapp")) == monitorada:
        return None  # A conversa que manda as vagas nunca recebe resposta do robô
    if wpp.e_texto_enviado(texto, wpp.textos_enviados(candidatura)):
        print_log(f"Robô de respostas: a mensagem de {_nome(candidatura)} é um texto que o app mandou. Nada a responder.")
        return None
    destino = candidatura.get("destinatario") or ""
    numero = candidatura.get("numero_da_conversa") or (destino[len(cand_db.PREFIXO_WHATSAPP):] if destino.startswith(cand_db.PREFIXO_WHATSAPP) else "")
    if not numero:
        return None  # Sem o número da conversa, não há para onde responder
    return responder(WHATSAPP, candidatura, texto, message_id, de=formatar_telefone(numero), recebida_em=data, cfg=cfg)


# --- Envio ---
def ao_terminar(funcao):
    """funcao(resposta_id) é chamada quando uma resposta termina: enviada, falhou ou você já tinha respondido."""
    if funcao not in _ouvintes:
        _ouvintes.append(funcao)

def _avisar_ouvintes(resposta_id):
    for funcao in list(_ouvintes):
        try:
            funcao(resposta_id)
        except Exception as e:  # Um aviso que falha nunca atrapalha o envio
            print_log(f"Robô de respostas: não deu para avisar o resultado ({e.__class__.__name__}).")

def _reservar(resposta_id):
    """Marca a resposta como saindo agora. False se ela já está saindo (outro clique, ou a aprovação pelo celular)."""
    with _trava_envio:
        if resposta_id in _em_andamento:
            return False
        _em_andamento.add(resposta_id)
        return True

def _liberar(resposta_id):
    with _trava_envio:
        _em_andamento.discard(resposta_id)

def enviar(resposta_id, texto=None, sozinha=False, conferir=False, _reservada=False):
    """Envia a resposta (o texto que você editou ou o da IA): por e-mail, na mesma conversa do recrutador, ou pela fila do WhatsApp.
    Retorna (ok, detalhe). Pelo WhatsApp, ok quer dizer que entrou na fila: o resultado chega depois. Com conferir (você aprovou de longe,
    pelo celular), o app confere antes, como faz quando responde sozinho, se você já respondeu pelo celular."""
    import modules.pausa_geral as pausa_geral  # Import local: a pausa geral usa o banco
    if sozinha and pausa_geral.ativa():  # Só barra o envio sozinho: o que você aprova com o dedo continua saindo
        return False, pausa_geral.motivo()
    if not _reservada and not _reservar(resposta_id):
        return False, "Essa resposta já está sendo enviada."
    pela_fila = False
    try:
        linha = cand_db.robo_obter(resposta_id)
        candidatura = cand_db.obter(linha["candidatura_id"]) if linha else None
        if not candidatura:
            return False, "Resposta não encontrada (a candidatura foi excluída?)."
        texto = (linha["resposta"] if texto is None else texto).strip()
        if not texto:
            return False, "A resposta está vazia."
        if linha["situacao"] in ENVIADAS + (NA_FILA,):
            return False, "Essa resposta já foi enviada."
        cand_db.robo_salvar(resposta_id, resposta=texto, situacao=ENVIANDO)
        linha = cand_db.robo_obter(resposta_id)
        if linha["canal"] == WHATSAPP:
            resultado = _pelo_whatsapp(linha, candidatura, sozinha, conferir)
            pela_fila = True  # Na fila: a resposta fica reservada até o WhatsApp dizer como foi
            return resultado
        return _por_email(linha, candidatura, sozinha, conferir)
    finally:
        if not pela_fila:
            _liberar(resposta_id)

def retomar_interrompidas():
    """Respostas que ficaram 'Enviando' ou 'Na fila do WhatsApp' de um app que fechou (ou travou) no meio do envio: antes elas sumiam da
    lista e nunca saíam. O e-mail que já está nos seus Enviados fica como respondido; o resto volta para você conferir e enviar.
    Retorna quantas voltaram para você."""
    with _trava, _trava_envio:
        presas = [linha for linha in cand_db.robo_com_situacao(ENVIANDO, NA_FILA) if linha["id"] not in _em_andamento]
    voltaram = 0
    for linha in presas:
        candidatura = cand_db.obter(linha["candidatura_id"])
        if not candidatura:
            continue
        if linha["canal"] == EMAIL and linha["recebida_id"].startswith("<"):
            try:
                if inbox.voce_ja_respondeu(_dados(candidatura), linha["recebida_id"]):
                    cand_db.robo_salvar(linha["id"], situacao=VOCE_RESPONDEU, motivo="a resposta já está nos seus Enviados (o app fechou no meio do envio)")
                    print_log(f"Robô de respostas: a resposta para {_nome(candidatura)} já estava nos seus Enviados (o app tinha fechado no meio do envio).")
                    continue
            except (imaplib.IMAP4.error, OSError):
                pass  # Sem conferir, quem decide é você
        motivo = ("o app fechou no meio do envio: confira nos seus Enviados se ela saiu antes de enviar" if linha["canal"] == EMAIL
                  else "o app fechou antes de a resposta sair pelo WhatsApp: confira a conversa e envie")
        cand_db.robo_salvar(linha["id"], situacao=ESPERANDO, enviar_depois_de="", motivo=motivo)
        print_log(f"Robô de respostas: a resposta para {_nome(candidatura)} ({linha['canal']}) não terminou de sair quando o app fechou. Ela voltou "
                  "para Responder recrutador.")
        _avisar_esperando(cand_db.robo_obter(linha["id"]), candidatura)
        voltaram += 1
    return voltaram

def _por_email(linha, candidatura, sozinha, conferir=False):
    if (sozinha or conferir) and linha["recebida_id"].startswith("<"):  # Você pode ter respondido pelo Gmail do celular enquanto a IA escrevia
        try:
            if inbox.voce_ja_respondeu(_dados(candidatura), linha["recebida_id"]):
                cand_db.robo_salvar(linha["id"], situacao=VOCE_RESPONDEU, motivo="você já tinha respondido esse e-mail")
                print_log(f"Robô de respostas: você já tinha respondido o e-mail de {_nome(candidatura)}. Nada foi enviado.")
                _avisar_ouvintes(linha["id"])
                return False, "você já tinha respondido esse e-mail"
        except (imaplib.IMAP4.error, OSError) as e:
            cand_db.robo_salvar(linha["id"], situacao=ESPERANDO, motivo=f"não deu para conferir se você já tinha respondido ({linha_unica(e)[:150]})")
            _avisar_esperando(cand_db.robo_obter(linha["id"]), candidatura)
            return False, "não deu para conferir se você já tinha respondido"
    assunto = linha_unica(linha["assunto"] or candidatura.get("assunto")) or "Candidatura"
    if not assunto.lower().startswith("re:"):
        assunto = f"Re: {assunto}"
    referencias = linha["referencias"].split() + ([linha["recebida_id"]] if linha["recebida_id"].startswith("<") else [])
    referencias = list(dict.fromkeys(referencias))
    cabecalhos = {"In-Reply-To": referencias[-1], "References": " ".join(referencias)} if referencias else None
    ok, detalhe, message_id = email_mgr.enviar_mensagem(_dados(candidatura), linha["de"] or candidatura["destinatario"], assunto, linha["resposta"],
                                                         "Resposta ao recrutador", headers=cabecalhos, anexar_curriculo=bool(linha["anexar_curriculo"]))
    _concluir(linha["id"], ok, detalhe, sozinha, message_id)
    return ok, detalhe

def _pelo_whatsapp(linha, candidatura, sozinha, conferir=False):
    import modules.whatsapp_automation as wpp  # Import local: o WhatsApp só é carregado quando precisa
    # O número de quem escreveu: pode ser outro que o do envio (o recrutador que recebeu o seu e-mail e chamou no WhatsApp)
    numero = normalizar_telefone(linha["de"]) or candidatura["destinatario"][len(cand_db.PREFIXO_WHATSAPP):]
    anexo = _dados(candidatura).get("curriculo_path") if linha["anexar_curriculo"] else None
    texto = linha_unica(linha["resposta"])  # No WhatsApp, a resposta vai num parágrafo só
    cand_db.robo_salvar(linha["id"], resposta=texto, situacao=NA_FILA, enviar_depois_de="")

    def concluir(ok, detalhe):
        _concluir(linha["id"], ok, detalhe, sozinha, "")

    def adiar(motivo, quando):  # Fora do horário de envio ou com os envios pausados: volta para a fila na hora certa
        quando = quando.strftime(FORMATO_DATA_LOG) if isinstance(quando, datetime) else str(quando or "")
        cand_db.robo_salvar(linha["id"], situacao=AGENDADA, enviar_depois_de=quando, motivo=f"esperando: {motivo}")
        _liberar(linha["id"])
        print_log(f"Robô de respostas: a resposta para {_nome(candidatura)} sai em {_data_curta(quando)} ({motivo}).")
    wpp.enfileirar_envio(wpp.EnvioWhatsApp(numero, texto, anexo, f"Resposta: {_nome(candidatura)}", concluir, ao_adiar=adiar,
                                           manual=not sozinha, resposta=True, conferir_antes=conferir))
    return True, "Na fila do WhatsApp: sai em instantes."

def _concluir(resposta_id, ok, detalhe, sozinha, message_id):
    try:
        _concluir_e_registrar(resposta_id, ok, detalhe, sozinha, message_id)
    finally:
        _liberar(resposta_id)
        _avisar_ouvintes(resposta_id)

def _concluir_e_registrar(resposta_id, ok, detalhe, sozinha, message_id):
    linha = cand_db.robo_obter(resposta_id)
    candidatura = cand_db.obter(linha["candidatura_id"]) if linha else None
    if not candidatura:
        return
    nome = _nome(candidatura)
    if not ok and linha["canal"] == WHATSAPP:
        import modules.whatsapp_automation as wpp  # Import local: o WhatsApp só é carregado quando precisa
        if detalhe == wpp.JA_RESPONDIDA:
            cand_db.robo_salvar(resposta_id, situacao=VOCE_RESPONDEU, motivo=detalhe)
            print_log(f"Robô de respostas: você já tinha respondido {nome} no celular. Nada foi enviado.")
            return
        if detalhe in (wpp.SEM_CONFERIR, wpp.AUTOR_INCERTO):
            cand_db.robo_salvar(resposta_id, situacao=ESPERANDO, motivo=detalhe)
            _avisar_esperando(cand_db.robo_obter(resposta_id), candidatura)
            return
    if not ok:
        cand_db.robo_salvar(resposta_id, situacao=FALHOU, motivo=f"não foi enviada: {linha_unica(detalhe)[:200]}")
        print_log(f"Robô de respostas: a resposta para {nome} não foi enviada ({detalhe}).")
        notificacoes.notificar("⚠️ Resposta não enviada", f"A resposta para {nome} ({linha['canal']}) não foi enviada: {detalhe}\n"
                                                         "Ela continua em Início > O que fazer hoje > Responder recrutador.", chave=f"robo-falhou:{resposta_id}")
        return
    cand_db.robo_salvar(resposta_id, situacao=ENVIADA_SOZINHA if sozinha else ENVIADA_POR_VOCE, enviada_em=cand_db.agora(), enviada_id=message_id or "")
    cand_db.registrar_resposta_enviada(candidatura["id"], f"Resposta {'do robô' if sozinha else 'sua'} ({linha['canal']}): {linha_unica(linha['resposta'])[:200]}",
                                       message_id or None)
    print_log(f"Robô de respostas: resposta enviada para {nome} ({linha['canal']}, {'sozinha' if sozinha else 'pelo seu clique'}).")
    aposentar_superadas()
    if not linha["precisa_de_voce"]:
        _concluir_acao(candidatura["id"])
    if sozinha:
        _avisar_enviada(cand_db.robo_obter(resposta_id), candidatura)

def _concluir_acao(candidatura_id):
    """A linha 'Responder recrutador' do Início sai da lista: a resposta já foi."""
    for c in cand_db.com_resposta_desde("2000-01-01 00:00:00"):
        if c["id"] == candidatura_id:
            cand_db.marcar_acao(f"responder:{c['id']}:{c['ultima_resposta']}")

def retomar_agendadas(agora=None):
    """Respostas pelo WhatsApp que esperavam o horário de envio ou o fim de uma pausa voltam para a fila. A que sairia sozinha, mas cuja mensagem
    já passou de 12 horas (chegou de noite e o horário só abriu de manhã), espera você."""
    agora = agora or datetime.now()
    for linha in cand_db.robo_agendadas(agora):
        recebida = converter_data(linha["recebida_em"])
        if linha["sozinha"] and recebida and agora - recebida > timedelta(hours=HORAS_PARA_SAIR_SOZINHA):
            cand_db.robo_salvar(linha["id"], situacao=ESPERANDO, enviar_depois_de="",
                                motivo=f"a mensagem já tem mais de {HORAS_PARA_SAIR_SOZINHA} horas: confira antes de responder")
            candidatura = cand_db.obter(linha["candidatura_id"])
            if candidatura:
                _avisar_esperando(cand_db.robo_obter(linha["id"]), candidatura)
            continue
        cand_db.robo_salvar(linha["id"], situacao=ESPERANDO)
        enviar(linha["id"], sozinha=bool(linha["sozinha"]))


def aposentar_superadas():
    """A resposta que o robô ia mandar sozinho, mas que ficou esperando você por um motivo técnico (não deu para conferir os Enviados, o app
    fechou no meio do envio, a mensagem passou de 12 horas), sai da lista quando uma mensagem mais nova da mesma conversa já foi respondida:
    essa resposta foi escrita com a conversa inteira. A que depende de você (um dado, uma proposta, cara de golpe) continua com você.
    Em 07/12/2026, a resposta ao 1º de dois e-mails seguidos do recrutador esperou você e a do 2º saiu sozinha: enviada, a do 1º seria um
    segundo 'tenho interesse'. Devolve quantas saíram."""
    saiu = 0
    for linha in cand_db.robo_com_situacao(*ABERTAS):
        if not linha["sozinha"] or linha["precisa_de_voce"]:
            continue
        ordem = (converter_data(linha["recebida_em"]) or datetime.min, linha["id"])
        depois = [m for m in cand_db.robo_da_candidatura(linha["candidatura_id"]) if m["canal"] == linha["canal"]
                  and m["situacao"] in ENVIADAS + (VOCE_RESPONDEU,) and (converter_data(m["recebida_em"]) or datetime.min, m["id"]) > ordem]
        if depois:
            quando = _data_curta(depois[-1]["recebida_em"])
            cand_db.robo_salvar(linha["id"], situacao=DESCARTADA, motivo=f"a mensagem seguinte ({quando}) já foi respondida, com a conversa inteira")
            print_log(f"Robô de respostas: a resposta que esperava você para {_nome(cand_db.obter(linha['candidatura_id']) or {})} saiu da lista: "
                      f"a mensagem seguinte da conversa ({quando}) já foi respondida.")
            saiu += 1
    return saiu


# --- Para a tela ---
def sugestao_aberta(candidatura_id):
    """A resposta mais recente do robô que ainda espera você nessa candidatura (ou que falhou), ou None."""
    abertas = [linha for linha in cand_db.robo_da_candidatura(candidatura_id) if linha["situacao"] in ABERTAS]
    return abertas[-1] if abertas else None

def descartar(resposta_id):
    cand_db.robo_salvar(resposta_id, situacao=DESCARTADA)

def enviar_pelo_app(candidatura_id, texto, resposta_id=None):
    """O botão 'Enviar pelo app' do Responder: manda o texto que você escolheu ou escreveu. Sem resposta do robô por trás, ela é
    criada agora (na mesma conversa do e-mail do recrutador, ou na conversa do WhatsApp). Retorna (ok, detalhe)."""
    if resposta_id:
        return enviar(resposta_id, texto)
    candidatura = cand_db.obter(candidatura_id)
    if not candidatura:
        return False, "Candidatura não encontrada."
    destino = candidatura["destinatario"]
    canal = WHATSAPP if destino.startswith(cand_db.PREFIXO_WHATSAPP) else EMAIL
    if canal == EMAIL and not cand_db.canal_por_email(destino):
        return False, "Essa candidatura não tem e-mail nem WhatsApp para responder."
    ultima = next((e for e in reversed(cand_db.eventos(candidatura_id)) if e["tipo"] == "resposta" and (e["message_id"] or "").startswith("<")), None)
    referencias = cand_db.message_ids_enviados([candidatura_id])[candidatura_id] + ([ultima["message_id"]] if ultima else [])
    linha_id = cand_db.robo_salvar(None, candidatura_id=candidatura_id, canal=canal, recebida_id=f"voce:{candidatura_id}:{datetime.now():%Y%m%d%H%M%S%f}",
                                   recebida_em=cand_db.agora(), de="" if canal == WHATSAPP else destino, assunto=candidatura.get("assunto") or "",
                                   referencias=" ".join(referencias), resposta=texto, situacao=ESPERANDO, motivo="escrita por você", sozinha=0)
    return enviar(linha_id, texto)


# --- Avisos no celular ---
def _avisar_esperando(linha, candidatura):
    nome = _nome(candidatura)
    texto = (f"{nome} escreveu ({linha['canal']}): {linha_unica(linha['mensagem'])[:400]}\n\n"
             + (f"Resposta pronta:\n{linha['resposta']}\n\n" if linha["resposta"] else "")
             + (f"Falta você: {linha['precisa_de_voce']}\n" if linha["precisa_de_voce"] else "")
             + f"Por que não foi sozinha: {linha['motivo']}.\nPara enviar: Início > O que fazer hoje > Responder recrutador."
             + _dica_do_audio(linha))
    import modules.telegram_bot as telegram  # Import local: o Telegram também usa o robô
    com_botoes = telegram.avisar_rascunho(linha["id"])  # Com o bot configurado, a resposta chega no celular com os botões
    titulo = f"💬 {nome} respondeu: a resposta está pronta" if linha["resposta"] else f"💬 {nome} respondeu: responda você"  # Sem rascunho, nada está pronto
    notificacoes.notificar(titulo, texto, chave=f"robo:{linha['id']}", pelo_telegram=not com_botoes)

def _dica_do_audio(linha):
    return "\nO roteiro do áudio está no botão 🎙 Roteiro de áudio do Responder." if re.search(r"(?i)[aá]udio", linha["precisa_de_voce"] or "") else ""

def _avisar_enviada(linha, candidatura):
    nome = _nome(candidatura)
    texto = (f"{nome} escreveu ({linha['canal']}): {linha_unica(linha['mensagem'])[:400]}\n\nO robô respondeu:\n{linha['resposta']}"
             + (f"\n\nFalta você: {linha['precisa_de_voce']}" if linha["precisa_de_voce"] else "") + _dica_do_audio(linha))
    notificacoes.notificar(f"🤖 Respondi {nome}", texto, chave=f"robo:{linha['id']}")
