"""Celular como controle remoto, pelo Telegram. A resposta do robô que espera você e a vaga duvidosa chegam com botões (Enviar,
Editar, Depois 2h, Descartar), e os comandos /fila, /pausar, /retomar e /hoje mandam no app. O PC continua ligado com o app aberto:
o celular só aperta os botões.

Segurança: só a sua conversa com o bot é atendida (qualquer outra é ignorada em silêncio), cada botão leva uma assinatura feita com um
segredo que fica só no seu PC, e antes de enviar o app confere tudo de novo (a conversa mudou? você já respondeu pelo celular?).
Resposta que confirma entrevista ou aceita proposta pede um segundo toque. O texto passa pelos servidores do Telegram, então a
mensagem leva só o necessário. Usa só a biblioteca padrão (urllib), com long polling no getUpdates numa thread própria."""
import hashlib
import hmac
import json
import secrets
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta

from .utils import print_log, linha_unica, remover_acentos, FORMATO_DATA_LOG
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.notificacoes as notificacoes

API = "https://api.telegram.org"
ESPERA_DO_POLLING_SEG = 50  # O Telegram segura o pedido até chegar algo (ou até esse tempo)
PAUSA_DEPOIS_DE_ERRO_SEG = 30
HORAS_DO_DEPOIS = 2
MAX_VAGAS_POR_DIA = 20  # Vagas duvidosas mandadas por dia (as outras ficam no app e aparecem no /fila)
MAX_ITENS_DO_FILA = 5  # Quantos itens de cada tipo o /fila manda de novo, com os botões
MENSAGENS_DA_CONVERSA = 3
CHAVE_SEGREDO, CHAVE_OFFSET = "telegram_segredo", "telegram_offset"
TAMANHO_ASSINATURA = 12

# Ações dos botões: cabem nos 64 bytes do callback_data junto com o id e a assinatura
ENVIAR, CONFIRMAR, EDITAR, DEPOIS, DESCARTAR = "e", "s", "t", "d", "x"
APROVAR_VAGA, RECUSAR_VAGA, DEPOIS_VAGA = "v", "r", "w"
# O que cada mensagem com botões oferece
ROBO, VAGA, EDICAO = "robo", "vaga", "edicao"
ABERTA, RESOLVIDA, ADIADA, RELEMBRADA = "", "resolvida", "adiada", "relembrada"

AJUDA = ("🤖 AutoCandidato no celular\n\n"
         "Viu uma vaga? Encaminhe o texto ou a foto do cartaz para mim: eu leio e cuido do envio, como faço com as vagas da Rainha.\n\n"
         "Vaga mandada por áudio? Encaminhe o áudio: ele vira texto, e a vaga espera você conferir o contato antes do envio.\n\n"
         "As respostas do robô que esperam você e as vagas duvidosas chegam aqui com botões. Para mudar o texto de uma resposta, toque em "
         "✏️ Editar e responda à mensagem que eu mandar.\n\n"
         "/fila: o que está esperando você\n/hoje: os números de hoje\n/estudo: o plano de estudos de hoje (/feito 1 marca a tarefa 1)\n"
         "/estado: o que o app está fazendo agora\n"
         "/pausar 3: pausa os envios pelo WhatsApp por 3 horas (sem número: o "
         "padrão das configurações)\n/parar 6: PARA TUDO por 6 horas (sem número: 12): nada de e-mail, WhatsApp, robô, post, Gmail e sites\n"
         "/retomar: volta a enviar e desliga a pausa geral\n\nO PC precisa estar ligado com o app aberto.")

EM_SEGUNDO_PLANO = True  # Os avisos com botões não seguram quem chamou (a thread do WhatsApp, do robô); os testes desligam
_trava = threading.RLock()
_estado = {"thread": None, "parar": None, "ultimo_erro": ""}


class ErroTelegram(Exception):
    pass


# --- Configuração ---
def credenciais(cfg=None):
    """(token, chat_id) do bot, ou None. O token vem da variável TELEGRAM_BOT_TOKEN ou das configurações."""
    return notificacoes._telegram(cfg or config_mgr.get_config())

def ativo(cfg=None):
    cfg = cfg or config_mgr.get_config()
    return bool(cfg.get("telegram_aprovar", True)) and credenciais(cfg) is not None


# --- API do Telegram ---
def chamar(metodo, token, parametros=None, espera=20):
    """Chama um método da API do bot. Erros viram ErroTelegram com um texto que nunca mostra o token."""
    pedido = urllib.request.Request(f"{API}/bot{token}/{metodo}", data=json.dumps(parametros or {}).encode("utf-8"),
                                    headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=espera) as resposta:
            corpo = json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            descricao = json.loads(e.read().decode("utf-8")).get("description") or ""
        except (OSError, ValueError):
            descricao = ""
        raise ErroTelegram(f"o Telegram recusou o pedido (erro {e.code}{': ' + linha_unica(descricao)[:120] if descricao else ''})") from None
    except (OSError, ValueError) as e:
        raise ErroTelegram(f"sem conexão com o Telegram ({e.__class__.__name__})") from None
    if not isinstance(corpo, dict) or not corpo.get("ok"):
        raise ErroTelegram(f"o Telegram recusou o pedido ({linha_unica((corpo or {}).get('description') if isinstance(corpo, dict) else '')[:120]})")
    return corpo.get("result")

def _mandar_texto(token, chat_id, texto, botoes=None, forcar_resposta=False):
    parametros = {"chat_id": chat_id, "text": texto[:4000], "disable_web_page_preview": True}
    if botoes:
        parametros["reply_markup"] = {"inline_keyboard": botoes}
    elif forcar_resposta:
        parametros["reply_markup"] = {"force_reply": True, "input_field_placeholder": "Texto da resposta"}
    return chamar("sendMessage", token, parametros)

def _editar(token, chat_id, mensagem_id, texto, botoes=None):
    """Troca o texto (e os botões) de uma mensagem já mandada. Sem botões, eles somem."""
    parametros = {"chat_id": chat_id, "message_id": mensagem_id, "text": texto[:4000], "disable_web_page_preview": True,
                  "reply_markup": {"inline_keyboard": botoes or []}}
    try:
        chamar("editMessageText", token, parametros)
    except ErroTelegram as e:
        if "not modified" not in str(e):
            print_log(f"Telegram: não deu para atualizar a mensagem ({e}).")

def _responder_toque(token, toque_id, texto=""):
    try:
        chamar("answerCallbackQuery", token, {"callback_query_id": toque_id, "text": texto[:190]})
    except ErroTelegram:
        pass  # Só tira o "carregando" do botão


# --- Assinatura dos botões ---
def _segredo():
    with _trava:
        valor = cand_db.meta_obter(CHAVE_SEGREDO)
        if not valor:
            valor = secrets.token_hex(32)
            cand_db.meta_salvar(CHAVE_SEGREDO, valor)
    return valor.encode("utf-8")

def assinar(acao, ref_id):
    return hmac.new(_segredo(), f"{acao}:{ref_id}".encode("utf-8"), hashlib.sha256).hexdigest()[:TAMANHO_ASSINATURA]

def botao(texto, acao, ref_id):
    return {"text": texto, "callback_data": f"{acao}:{ref_id}:{assinar(acao, ref_id)}"}

def ler_botao(dados):
    """(ação, id) de um botão assinado pelo app, ou None (botão de outro lugar ou mexido)."""
    partes = (dados or "").split(":")
    if len(partes) != 3 or not partes[1].isdigit():
        return None
    acao, ref_id, assinatura = partes[0], int(partes[1]), partes[2]
    return (acao, ref_id) if hmac.compare_digest(assinatura, assinar(acao, ref_id)) else None


def _em_segundo_plano(funcao, *args):
    def rodar():
        try:
            funcao(*args)
        except Exception as e:  # O celular é um extra: nada aqui atrapalha o app
            print_log(f"Telegram: {e.__class__.__name__}: {linha_unica(e)[:150]}")
    if EM_SEGUNDO_PLANO:
        threading.Thread(target=rodar, daemon=True, name="telegram-aviso").start()
    else:
        rodar()

def avisar_rascunho(resposta_id):
    """Para o robô: manda a resposta que espera você com os botões, sem segurar quem chamou. True se o bot está configurado (o aviso
    comum, então, não vai para o Telegram de novo)."""
    if not ativo():
        return False
    _em_segundo_plano(oferecer_rascunho, resposta_id)
    return True

def avisar_vaga(vaga_id):
    """Para as vagas: manda a vaga duvidosa com os botões, sem segurar a leitura das mensagens."""
    if not ativo():
        return False
    _em_segundo_plano(oferecer_vaga, vaga_id)
    return True


# --- Respostas do robô ---
def _robo():
    import modules.robo_respostas as robo  # Import local: o robô também avisa por aqui
    return robo

def _nome(candidatura):
    return linha_unica(candidatura.get("empresa")) or linha_unica(candidatura.get("vaga")) or "Recrutador"

def _ultimas_mensagens(candidatura):
    linhas = [l for l in _robo().conversa(candidatura).splitlines() if l.strip()]
    return "\n".join(linhas[-MENSAGENS_DA_CONVERSA:])

def texto_do_rascunho(linha, candidatura, titulo="💬"):
    robo = _robo()
    partes = [f"{titulo} {_nome(candidatura)} ({linha['canal']}" + (f", {linha_unica(candidatura.get('vaga'))}" if candidatura.get("vaga") and
                                                                      candidatura.get("empresa") else "") + ")"]
    ultimas = _ultimas_mensagens(candidatura)
    if ultimas:
        partes.append(f"Últimas mensagens:\n{ultimas}")
    partes.append(f"🤖 Resposta pronta:\n{linha['resposta']}" if linha["resposta"] else "🤖 O robô não escreveu a resposta: toque em ✏️ Escrever.")
    if linha["precisa_de_voce"]:
        partes.append(f"Falta você: {linha['precisa_de_voce']}")
    if linha["motivo"] and linha["situacao"] in robo.ABERTAS:
        partes.append(f"Por que esperou você: {linha['motivo']}")
    return "\n\n".join(partes)

def _botoes_do_rascunho(linha):
    resposta_id = linha["id"]
    if not linha["resposta"]:
        return [[botao("✏️ Escrever", EDITAR, resposta_id), botao("🗑 Descartar", DESCARTAR, resposta_id)]]
    return [[botao("✅ Enviar", ENVIAR, resposta_id), botao("✏️ Editar", EDITAR, resposta_id)],
            [botao(f"⏰ Depois ({HORAS_DO_DEPOIS}h)", DEPOIS, resposta_id), botao("🗑 Descartar", DESCARTAR, resposta_id)]]

def oferecer_rascunho(resposta_id, titulo="💬", forcar=False):
    """Manda para o seu Telegram a resposta do robô que espera você, com os botões. Retorna True se mandou. A mesma resposta não é mandada
    duas vezes enquanto a anterior ainda tem botões (forcar=True manda de novo, como no /fila)."""
    cfg = config_mgr.get_config()
    if not ativo(cfg):
        return False
    robo = _robo()
    linha = cand_db.robo_obter(resposta_id)
    candidatura = cand_db.obter(linha["candidatura_id"]) if linha else None
    if not candidatura or linha["situacao"] not in robo.ABERTAS:
        return False
    if not forcar and cand_db.telegram_oferta_aberta(ROBO, resposta_id):
        return False
    return _oferecer(cfg, ROBO, resposta_id, texto_do_rascunho(linha, candidatura, titulo), _botoes_do_rascunho(linha))

def _oferecer(cfg, tipo, ref_id, texto, botoes):
    token, chat_id = credenciais(cfg)
    try:
        enviada = _mandar_texto(token, chat_id, texto, botoes)
    except ErroTelegram as e:
        print_log(f"Telegram: não deu para mandar a mensagem com os botões ({e}). Ela continua em O que fazer hoje.")
        return False
    cand_db.telegram_salvar(tipo, ref_id, enviada["message_id"])
    return True

def _o_que_mudou(linha, candidatura):
    """Por que não dá mais para enviar esta resposta pelo botão (a situação mudou desde que ela chegou ao celular), ou ''."""
    robo = _robo()
    if linha["situacao"] not in robo.ABERTAS:
        return f"essa resposta já está como '{linha['situacao']}' no app"
    depois = [l for l in cand_db.robo_da_candidatura(candidatura["id"]) if l["id"] > linha["id"] and l["mensagem"] and not l["recebida_id"].startswith("voce:")]
    if depois:
        return "o recrutador mandou outra mensagem depois desta"
    return ""

def _pede_segundo_toque(linha):
    """Resposta que confirma entrevista ou aceita proposta: um toque só pode ser engano."""
    robo = _robo()
    return linha["categoria"] in (robo.ENTREVISTA, robo.OFERTA) or bool(robo._COMPROMISSO.search(remover_acentos(linha["resposta"] or "").lower()))

def _tratar_rascunho(acao, resposta_id, mensagem_id, toque_id, cred):
    token, chat_id = cred
    robo = _robo()
    linha = cand_db.robo_obter(resposta_id)
    candidatura = cand_db.obter(linha["candidatura_id"]) if linha else None
    if not candidatura:
        _responder_toque(token, toque_id, "Essa resposta não existe mais no app.")
        _editar(token, chat_id, mensagem_id, "Essa resposta não existe mais no app (a candidatura foi excluída?).")
        return
    cabecalho = texto_do_rascunho(linha, candidatura)
    oferta = cand_db.telegram_da_mensagem(mensagem_id)
    if acao in (ENVIAR, CONFIRMAR):
        mudou = _o_que_mudou(linha, candidatura)
        if mudou:
            _responder_toque(token, toque_id, "Nada foi enviado.")
            _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n⚠️ Nada foi enviado: {mudou}. Revise no app.")
            _resolver(oferta)
            return
        if acao == ENVIAR and _pede_segundo_toque(linha):
            _responder_toque(token, toque_id, "Confirme com o segundo botão.")
            _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n⚠️ Esta resposta confirma um compromisso (entrevista ou proposta). Enviar mesmo?",
                    [[botao("✅ Sim, enviar", CONFIRMAR, resposta_id), botao("✏️ Editar", EDITAR, resposta_id)],
                     [botao(f"⏰ Depois ({HORAS_DO_DEPOIS}h)", DEPOIS, resposta_id), botao("🗑 Descartar", DESCARTAR, resposta_id)]])
            return
        _responder_toque(token, toque_id, "Enviando...")
        ok, detalhe = robo.enviar(resposta_id, conferir=True)
        linha = cand_db.robo_obter(resposta_id)
        if not ok:
            _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n⚠️ Não foi enviada: {detalhe}")
        elif linha["situacao"] in robo.ENVIADAS:
            _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n✅ Enviada às {datetime.now():%H:%M}.")
        else:
            _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n⏳ {detalhe} Eu aviso aqui quando sair.")
        _resolver(oferta)
    elif acao == EDITAR:
        _responder_toque(token, toque_id)
        try:
            pedido = _mandar_texto(token, chat_id, f"✏️ Escreva a resposta para {_nome(candidatura)} respondendo a esta mensagem "
                                                   "(segure a mensagem e toque em Responder).", forcar_resposta=True)
            cand_db.telegram_salvar(EDICAO, resposta_id, pedido["message_id"])
        except ErroTelegram as e:
            print_log(f"Telegram: não deu para pedir o texto novo ({e}).")
    elif acao == DEPOIS:
        quando = datetime.now() + timedelta(hours=HORAS_DO_DEPOIS)
        _responder_toque(token, toque_id, f"Pergunto de novo às {quando:%H:%M}.")
        _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n⏰ Pergunto de novo às {quando:%H:%M}.")
        if oferta:
            cand_db.telegram_atualizar(oferta["id"], situacao=ADIADA, lembrar_em=quando.strftime(FORMATO_DATA_LOG))
    elif acao == DESCARTAR:
        if linha["situacao"] in robo.ABERTAS:
            robo.descartar(resposta_id)
        _responder_toque(token, toque_id, "Descartada.")
        _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n🗑 Descartada: o robô não responde essa mensagem.")
        _resolver(oferta)
    _atualizar_tela()

def _texto_novo(resposta_id, texto, cred):
    """Você respondeu ao pedido de texto novo: a resposta muda e volta com os botões."""
    token, chat_id = cred
    robo = _robo()
    linha = cand_db.robo_obter(resposta_id)
    if not linha or linha["situacao"] not in robo.ABERTAS:
        _mandar_texto(token, chat_id, "Essa resposta não espera mais você no app: nada mudou.")
        return
    texto = texto.strip()
    limite = robo.LIMITE_CARACTERES.get(linha["canal"], 1500)
    if len(texto) > limite:
        _mandar_texto(token, chat_id, f"O texto passou de {limite} caracteres. Mande um mais curto respondendo ao pedido de novo.")
        return
    cand_db.robo_salvar(resposta_id, resposta=texto, motivo="você escreveu pelo celular")
    oferecer_rascunho(resposta_id, titulo="✏️ Texto novo para", forcar=True)


# --- Vagas duvidosas ---
def _texto_da_vaga(vaga):
    destino = "por e-mail" if vaga["email"] else "pelo WhatsApp" if vaga["whatsapp"] else "sem contato"
    nota = f"nota {vaga['compatibilidade']}" if vaga["compatibilidade"] is not None else "sem nota"
    return (f"🟡 Vaga duvidosa: {linha_unica(vaga['cargo'])[:80] or 'sem título'}" + (f" — {linha_unica(vaga['empresa'])[:60]}" if vaga["empresa"] else "")
            + f"\n{nota}, currículo {destino}" + (f", {linha_unica(vaga['local'])}" if vaga["local"] else "")
            + f"\n\nPor que esperou você: {linha_unica(vaga['duvida'] or vaga['motivo'])[:300]}"
            + (f"\n\nAnúncio: {linha_unica(vaga['texto'])[:500]}" if vaga["texto"] else ""))

def oferecer_vaga(vaga_id, forcar=False):
    """Manda a vaga duvidosa com os botões Enviar e Recusar (no máximo MAX_VAGAS_POR_DIA por dia). Retorna True se mandou."""
    import modules.vagas_whatsapp as vagas  # Import local: as vagas também oferecem por aqui
    cfg = config_mgr.get_config()
    if not ativo(cfg):
        return False
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    if not vaga or vaga["candidatura_id"] or vaga["decisao"] not in vagas.DECISOES_PENDENTES or not (vaga["email"] or vaga["whatsapp"]):
        return False
    if not forcar and (cand_db.telegram_oferta_aberta(VAGA, vaga_id) or cand_db.telegram_ofertas_hoje(VAGA) >= MAX_VAGAS_POR_DIA):
        return False
    botoes = [[botao("✅ Enviar currículo", APROVAR_VAGA, vaga_id), botao("🚫 Recusar", RECUSAR_VAGA, vaga_id)],
              [botao(f"⏰ Depois ({HORAS_DO_DEPOIS}h)", DEPOIS_VAGA, vaga_id)]]
    return _oferecer(cfg, VAGA, vaga_id, _texto_da_vaga(vaga), botoes)

def _tratar_vaga(acao, vaga_id, mensagem_id, toque_id, cred):
    import modules.vagas_whatsapp as vagas  # Import local: as vagas também oferecem por aqui
    token, chat_id = cred
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    oferta = cand_db.telegram_da_mensagem(mensagem_id)
    if not vaga:
        _responder_toque(token, toque_id, "Essa vaga não existe mais no app.")
        return
    cabecalho = _texto_da_vaga(vaga)
    pendente = not vaga["candidatura_id"] and vaga["decisao"] in vagas.DECISOES_PENDENTES
    if acao in (APROVAR_VAGA, RECUSAR_VAGA) and not pendente:
        _responder_toque(token, toque_id, "Nada mudou.")
        _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\nEssa vaga não espera mais você: está como '{vaga['decisao']}' no app.")
        _resolver(oferta)
        return
    if acao == APROVAR_VAGA:
        vagas.aprovar_em_lote([vaga_id])
        _responder_toque(token, toque_id, "Aprovada.")
        _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n✅ Aprovada: o currículo sai respeitando o horário e os limites.")
        _resolver(oferta)
    elif acao == RECUSAR_VAGA:
        vagas.cancelar_envio(vaga_id)
        _responder_toque(token, toque_id, "Recusada.")
        _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n🚫 Recusada: o currículo não vai.")
        _resolver(oferta)
    elif acao == DEPOIS_VAGA:
        quando = datetime.now() + timedelta(hours=HORAS_DO_DEPOIS)
        _responder_toque(token, toque_id, f"Pergunto de novo às {quando:%H:%M}.")
        _editar(token, chat_id, mensagem_id, f"{cabecalho}\n\n⏰ Pergunto de novo às {quando:%H:%M}.")
        if oferta:
            cand_db.telegram_atualizar(oferta["id"], situacao=ADIADA, lembrar_em=quando.strftime(FORMATO_DATA_LOG))
    _atualizar_tela()


# --- Comandos ---
def _comando(texto, cred):
    token, chat_id = cred
    partes = texto.strip().split()
    comando = partes[0].split("@")[0].lower() if partes else ""
    if comando == "/fila":
        _mandar_texto(token, chat_id, _texto_da_fila())
        for linha in _rascunhos_abertos()[:MAX_ITENS_DO_FILA]:
            oferecer_rascunho(linha["id"], forcar=True)
        for vaga in _vagas_duvidosas()[:MAX_ITENS_DO_FILA]:
            oferecer_vaga(vaga["id"], forcar=True)
    elif comando == "/hoje":
        _mandar_texto(token, chat_id, _texto_de_hoje())
    elif comando == "/estudo":
        _mandar_texto(token, chat_id, _texto_do_estudo())
    elif comando == "/feito":
        _mandar_texto(token, chat_id, _marcar_estudo_de_hoje(partes[1] if len(partes) > 1 else ""))
    elif comando == "/estado":
        import modules.motor as motor  # Import local: o estado junta um pouco de cada parte do app
        _mandar_texto(token, chat_id, "⚙️ Agora no app:\n" + "\n".join(f"• {linha}" for linha in motor.linhas()))
    elif comando == "/pausar":
        import modules.whatsapp_seguranca as seguranca  # Import local: carrega o WhatsApp só quando precisa
        horas = int(partes[1]) if len(partes) > 1 and partes[1].isdigit() and 0 < int(partes[1]) <= 72 else None
        ate = seguranca.pausar("pausado por você pelo Telegram", tipo=seguranca.TIPO_SUA, horas=horas)
        _mandar_texto(token, chat_id, f"⛔ Envios pelo WhatsApp pausados até {ate:%d/%m às %H:%M}. Para voltar antes: /retomar")
    elif comando == "/parar":
        import modules.pausa_geral as pausa_geral  # Import local: a pausa geral usa o banco
        horas = int(partes[1]) if len(partes) > 1 and partes[1].isdigit() and 0 < int(partes[1]) <= pausa_geral.HORAS_MAXIMAS else pausa_geral.HORAS_PADRAO
        fim = pausa_geral.parar(horas)
        _mandar_texto(token, chat_id, f"⛔ PAUSA GERAL até {fim:%d/%m às %H:%M}. O app não manda e-mail nem WhatsApp, o robô não responde sozinho e o Gmail e os sites "
                                      "não são verificados. Para voltar antes: /retomar")
    elif comando == "/retomar":
        import modules.pausa_geral as pausa_geral  # Import local: a pausa geral usa o banco
        voltaram = pausa_geral.retomar()
        _mandar_texto(token, chat_id, "▶️ Tudo retomado (pausa geral desligada)" + (f": {voltaram} vaga(s) do WhatsApp voltaram para a agenda." if voltaram else "."))
    else:
        _mandar_texto(token, chat_id, AJUDA)
    _atualizar_tela()

def _rascunhos_abertos():
    robo = _robo()
    return [l for l in reversed(cand_db.robo_listar(100)) if l["situacao"] in robo.ABERTAS]

def _vagas_duvidosas():
    import modules.vagas_whatsapp as vagas  # Import local: carrega as vagas só quando precisa
    return [v for v in cand_db.vagas_com_decisao(vagas.AGUARDANDO) if not v["candidatura_id"] and (v["email"] or v["whatsapp"])]

def _texto_da_fila():
    rascunhos, duvidosas = _rascunhos_abertos(), _vagas_duvidosas()
    if not rascunhos and not duvidosas:
        return "✅ Nada esperando você."
    return (f"📋 Esperando você: {len(rascunhos)} resposta(s) do robô e {len(duvidosas)} vaga(s) duvidosa(s)."
            + (f" Mando as {MAX_ITENS_DO_FILA} primeiras de cada; o resto está em O que fazer hoje." if max(len(rascunhos), len(duvidosas)) > MAX_ITENS_DO_FILA else ""))

def _texto_de_hoje():
    import modules.whatsapp_seguranca as seguranca  # Import local: carrega o WhatsApp só quando precisa
    agora = datetime.now()
    meia_noite = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    numeros = cand_db.resumo_do_periodo(dias=(agora - meia_noite).total_seconds() / 86400, fim=agora)
    entrevistas = cand_db.proximas_entrevistas(agora, limite=3)
    pausa = seguranca.pausa_ativa(agora)
    linhas = [f"📊 Hoje, {agora:%d/%m} até {agora:%H:%M}", f"Vagas recebidas: {numeros.get('recebidas', 0)}",
              f"Currículos enviados: {numeros.get('enviadas', 0)}", f"Respostas de recrutadores: {numeros.get('respostas', 0)}",
              f"Na fila: {numeros.get('agendadas', 0)}", f"Esperando você: {len(_rascunhos_abertos())} resposta(s), {len(_vagas_duvidosas())} vaga(s)"]
    if pausa:
        linhas.append(f"⛔ WhatsApp pausado até {pausa['pausa_ate']:%d/%m %H:%M}")
    for e in entrevistas:
        linhas.append(f"📅 {(e['data_hora'] or '')[:16]} {linha_unica(e['empresa'] or e['vaga']) or 'Entrevista'}"
                      + (" (a confirmar)" if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR else ""))
    return "\n".join(linhas)


def _tarefas_de_hoje():
    """(plano da semana, dia de hoje em AAAA-MM-DD, tarefas de hoje): o mesmo plano que a página do celular mostra."""
    import modules.servidor_mobile as servidor_mobile  # Import local: o plano do Telegram e o da página do celular são um só
    plano = servidor_mobile.estudo_do_celular()
    hoje = next((d for d in plano["dias"] if d["hoje"]), None)
    return plano, (hoje["dia"] if hoje else ""), (hoje["tarefas"] if hoje else [])

def _texto_do_estudo():
    plano, _, tarefas = _tarefas_de_hoje()
    if not tarefas:
        return "📅 Nada para estudar hoje. Abra o plano de estudos no app para montar a semana."
    cabecalho = f"📅 Estudo de hoje: {plano['feitas']} de {plano['total']} tarefas da semana" + (f" · 🔥 {plano['sequencia']} dia(s) seguido(s)" if plano["sequencia"] else "")
    linhas = [f"{n}. {'✅' if t['feita'] else '⬜'} {t['texto']} ({t['min']} min)" + (f"\n    {t['link']}" if t["link"] and not t["feita"] else "")
              for n, t in enumerate(tarefas, 1)]
    return "\n".join([cabecalho, *linhas]) + "\n\nPara marcar uma: /feito 1"

def _marcar_estudo_de_hoje(numero):
    import modules.servidor_mobile as servidor_mobile  # Import local: o plano do Telegram e o da página do celular são um só
    _, dia, tarefas = _tarefas_de_hoje()
    if not numero.isdigit() or not 1 <= int(numero) <= len(tarefas):
        return "Diga o número da tarefa que você fez, por exemplo /feito 1. Para ver a lista: /estudo"
    tarefa = tarefas[int(numero) - 1]
    servidor_mobile.marcar_estudo(dia, tarefa["id"], True)
    return f"✅ Marcada: {tarefa['texto']}"


# --- Leitura do que chega ---
def _resolver(oferta):
    if oferta:
        cand_db.telegram_atualizar(oferta["id"], situacao=RESOLVIDA, lembrar_em="")

def tratar(atualizacao, cred):
    """Um update do getUpdates: botão, texto novo de uma resposta ou comando. Só a sua conversa é atendida."""
    token, chat_id = cred
    toque = atualizacao.get("callback_query")
    if toque:
        mensagem = toque.get("message") or {}
        if str((mensagem.get("chat") or {}).get("id")) != str(chat_id):
            return  # Outra conversa: em silêncio
        lido = ler_botao(toque.get("data"))
        if not lido:
            _responder_toque(token, toque.get("id"), "Botão inválido ou antigo.")
            return
        acao, ref_id = lido
        if acao in (APROVAR_VAGA, RECUSAR_VAGA, DEPOIS_VAGA):
            _tratar_vaga(acao, ref_id, mensagem.get("message_id"), toque.get("id"), cred)
        elif acao in (ENVIAR, CONFIRMAR, EDITAR, DEPOIS, DESCARTAR):
            _tratar_rascunho(acao, ref_id, mensagem.get("message_id"), toque.get("id"), cred)
        else:
            _responder_toque(token, toque.get("id"), "Botão inválido ou antigo.")
        return
    mensagem = atualizacao.get("message") or {}
    if str((mensagem.get("chat") or {}).get("id")) != str(chat_id):
        return
    if mensagem.get("voice") or mensagem.get("audio") or (mensagem.get("document") or {}).get("mime_type", "").startswith("audio/"):
        _audio_do_celular(mensagem, cred)
        return
    if mensagem.get("photo") or (mensagem.get("document") or {}).get("mime_type", "").startswith("image/"):
        _vaga_do_celular(mensagem, cred)
        return
    if not isinstance(mensagem.get("text"), str):
        return
    texto = mensagem["text"]
    respondida = (mensagem.get("reply_to_message") or {}).get("message_id")
    oferta = cand_db.telegram_da_mensagem(respondida) if respondida else None
    if oferta and oferta["tipo"] in (EDICAO, ROBO) and not texto.startswith("/"):
        if oferta["tipo"] == EDICAO:
            _resolver(oferta)
        _texto_novo(oferta["ref_id"], texto, cred)
        _atualizar_tela()
        return
    if not texto.startswith("/") and _parece_vaga(texto):
        _vaga_do_celular(mensagem, cred)
        return
    _comando(texto, cred)

def _parece_vaga(texto):
    import modules.vagas_whatsapp as vagas  # Import local: carrega as vagas só quando precisa
    return len(texto.strip()) >= 30 and vagas.tem_cara_de_vaga(texto)

def _baixar_foto(token, mensagem):
    """(base64, tipo) da maior foto da mensagem (ou da imagem mandada como arquivo), ou (None, None)."""
    import base64
    arquivo = (mensagem.get("document") or {}).get("file_id") or (sorted(mensagem.get("photo") or [], key=lambda f: f.get("file_size") or 0) or [{}])[-1].get("file_id")
    if not arquivo:
        return None, None
    caminho = (chamar("getFile", token, {"file_id": arquivo}) or {}).get("file_path")
    if not caminho:
        return None, None
    with urllib.request.urlopen(f"{API}/file/bot{token}/{caminho}", timeout=30) as resposta:
        conteudo = resposta.read(12 * 1024 * 1024)
    tipo = (mensagem.get("document") or {}).get("mime_type") or ("image/png" if caminho.lower().endswith(".png") else "image/jpeg")
    return base64.b64encode(conteudo).decode("ascii"), tipo

def _baixar_audio(token, mensagem):
    """(base64, tipo, segundos) do áudio da mensagem (mensagem de voz, música ou arquivo de áudio). Levanta AudioRecusado se for grande."""
    import base64
    import modules.audio_vaga as audio_vaga  # Import local: só os áudios usam
    arquivo = mensagem.get("voice") or mensagem.get("audio") or mensagem.get("document") or {}
    if (arquivo.get("file_size") or 0) > audio_vaga.TAMANHO_MAXIMO:
        raise audio_vaga.AudioRecusado(f"O áudio passa de {audio_vaga.TAMANHO_MAXIMO // (1024 * 1024)} MB: mande um mais curto.")
    caminho = (chamar("getFile", token, {"file_id": arquivo.get("file_id")}) or {}).get("file_path")
    if not caminho:
        raise ErroTelegram("o Telegram não entregou o arquivo")
    with urllib.request.urlopen(f"{API}/file/bot{token}/{caminho}", timeout=60) as resposta:
        conteudo = resposta.read(audio_vaga.TAMANHO_MAXIMO + 1)
    if len(conteudo) > audio_vaga.TAMANHO_MAXIMO:
        raise audio_vaga.AudioRecusado(f"O áudio passa de {audio_vaga.TAMANHO_MAXIMO // (1024 * 1024)} MB: mande um mais curto.")
    tipo = arquivo.get("mime_type") or ("audio/ogg" if mensagem.get("voice") else "audio/mpeg")
    return base64.b64encode(conteudo).decode("ascii"), tipo, arquivo.get("duration")

def _audio_do_celular(mensagem, cred):
    """O áudio que você encaminhou (de vaga mandada por áudio no WhatsApp, por exemplo): vira texto, você vê a transcrição, e o que tem
    cara de vaga segue como as vagas escritas, sempre esperando você conferir antes do envio."""
    import modules.audio_vaga as audio_vaga  # Imports locais: só os áudios usam
    import modules.ia_cliente as ia
    token, chat_id = cred
    _mandar_texto(token, chat_id, "🎤 Recebi o áudio. Transcrevendo...")
    try:
        dados, tipo, segundos = _baixar_audio(token, mensagem)
        transcricao = audio_vaga.transcrever(dados, tipo, segundos, origem="Telegram")
    except audio_vaga.AudioRecusado as e:
        _mandar_texto(token, chat_id, f"🎤 {e}")
        return
    except (ErroTelegram, OSError) as e:
        _mandar_texto(token, chat_id, f"Não consegui baixar o áudio ({e.__class__.__name__}). Tente mandar de novo.")
        return
    except ia.IAErro as e:
        _mandar_texto(token, chat_id, f"A IA não transcreveu agora ({linha_unica(e)[:120]}). Tente de novo mais tarde.")
        return
    _mandar_texto(token, chat_id, f"📝 Transcrição:\n{transcricao['texto'][:3500]}")
    if not _parece_vaga(transcricao["texto"]):
        _mandar_texto(token, chat_id, "Não parece uma vaga de emprego: não fiz mais nada com esse áudio.")
        return
    _vaga_do_celular({**mensagem, "text": audio_vaga.texto_para_vaga(transcricao)}, cred)

def _vaga_do_celular(mensagem, cred):
    """A vaga que você encaminhou: lida e enviada com as mesmas regras das vagas da Rainha. Responde o que aconteceu com cada uma."""
    import modules.vagas_whatsapp as vagas  # Import local: carrega as vagas só quando precisa
    token, chat_id = cred
    texto = mensagem.get("text") or mensagem.get("caption") or ""
    try:
        imagem, tipo = _baixar_foto(token, mensagem) if not mensagem.get("text") else (None, None)
    except (ErroTelegram, OSError) as e:
        _mandar_texto(token, chat_id, f"Não consegui baixar a foto ({e.__class__.__name__}). Tente mandar de novo.")
        return
    _mandar_texto(token, chat_id, "📥 Recebi. Lendo a vaga...")
    resultados = vagas.processar_mensagem(texto, origem="Telegram", message_id=f"telegram:{mensagem.get('message_id')}", imagem_b64=imagem,
                                          mime_type=tipo or "image/jpeg", data_mensagem=datetime.now())
    if not resultados:
        _mandar_texto(token, chat_id, "Não achei vaga de emprego nessa mensagem. Se for um cartaz, mande a foto inteira.")
        return
    linhas = [f"• {linha_unica(r.get('cargo')) or 'Vaga'}" + (f" — {linha_unica(r.get('empresa'))}" if r.get("empresa") else "") + f": {r['decisao']}. "
              f"{linha_unica(r.get('motivo'))[:160]}" for r in resultados]
    _mandar_texto(token, chat_id, f"✅ {len(resultados)} vaga(s) lida(s):\n" + "\n".join(linhas))
    _atualizar_tela()

def lembrar_adiadas(agora=None):
    """O que você deixou para depois volta com os botões na hora marcada (se ainda espera você)."""
    for oferta in cand_db.telegram_para_lembrar((agora or datetime.now()).strftime(FORMATO_DATA_LOG)):
        cand_db.telegram_atualizar(oferta["id"], situacao=RELEMBRADA, lembrar_em="")
        if oferta["tipo"] == ROBO:
            oferecer_rascunho(oferta["ref_id"], titulo="⏰ Lembrete:", forcar=True)
        elif oferta["tipo"] == VAGA:
            oferecer_vaga(oferta["ref_id"], forcar=True)

def uma_rodada(espera=ESPERA_DO_POLLING_SEG):
    """Uma volta do long polling: lembra o que foi adiado, busca o que chegou e trata cada coisa. Retorna quantos updates tratou."""
    cfg = config_mgr.get_config()
    cred = credenciais(cfg)
    if not cred or not cfg.get("telegram_aprovar", True):
        return 0
    lembrar_adiadas()
    offset = int(cand_db.meta_obter(CHAVE_OFFSET, 0) or 0)
    atualizacoes = chamar("getUpdates", cred[0], {"offset": offset, "timeout": espera, "allowed_updates": ["message", "callback_query"]},
                          espera=espera + 15) or []
    for atualizacao in atualizacoes:
        cand_db.meta_salvar(CHAVE_OFFSET, int(atualizacao.get("update_id", 0)) + 1)  # Antes de tratar: um envio nunca sai duas vezes
        try:
            tratar(atualizacao, cred)
        except ErroTelegram as e:
            print_log(f"Telegram: {e}.")
        except Exception as e:  # Um update estranho nunca para o controle remoto
            print_log(f"Telegram: erro ao tratar uma mensagem ({e.__class__.__name__}: {linha_unica(e)[:150]}).")
    return len(atualizacoes)

def _rodar(parar):
    print_log("Telegram: controle pelo celular ligado (os botões funcionam enquanto o app estiver aberto).")
    import modules.supervisor as supervisor  # Import local: o supervisor só recebe o sinal de vida
    while not parar.is_set():
        try:
            supervisor.batimento("Bot do Telegram", 180)
            tratados = uma_rodada()
            _estado["ultimo_erro"] = ""
            if not tratados:
                parar.wait(1 if ativo() else 60)  # Desligado nas configurações: espera ligar de novo
        except ErroTelegram as e:
            if str(e) != _estado["ultimo_erro"]:
                _estado["ultimo_erro"] = str(e)
                dica = " Outro programa (ou outro app aberto) está lendo este bot." if "409" in str(e) else ""
                print_log(f"Telegram: {e}.{dica} Tento de novo em {PAUSA_DEPOIS_DE_ERRO_SEG} s.")
            parar.wait(PAUSA_DEPOIS_DE_ERRO_SEG)
        except Exception as e:
            print_log(f"Telegram: erro no controle pelo celular ({e.__class__.__name__}).")
            parar.wait(PAUSA_DEPOIS_DE_ERRO_SEG)

def iniciar():
    """Liga a leitura dos botões e comandos (se o bot estiver configurado e a chave ligada). Pode ser chamada de novo depois de salvar
    as configurações. Retorna True se está rodando."""
    with _trava:
        thread = _estado["thread"]
        if thread and thread.is_alive():
            return True
        if not ativo():
            return False
        _robo().ao_terminar(resultado_da_resposta)
        _estado["parar"] = threading.Event()
        _estado["thread"] = threading.Thread(target=_rodar, args=(_estado["parar"],), daemon=True, name="telegram")
        _estado["thread"].start()
        return True

def encerrar():
    with _trava:
        if _estado["parar"]:
            _estado["parar"].set()

def rodando():
    thread = _estado["thread"]
    return bool(thread and thread.is_alive())

def resultado_da_resposta(resposta_id):
    """O robô terminou uma resposta (enviou, falhou ou você já tinha respondido): a mensagem do Telegram mostra o resultado."""
    if credenciais() and cand_db.telegram_do_item(ROBO, resposta_id):
        _em_segundo_plano(_mostrar_resultado, resposta_id)

def _mostrar_resultado(resposta_id):
    cred = credenciais()
    oferta = cand_db.telegram_do_item(ROBO, resposta_id)
    if not cred or not oferta:
        return
    robo = _robo()
    linha = cand_db.robo_obter(resposta_id)
    candidatura = cand_db.obter(linha["candidatura_id"]) if linha else None
    if not candidatura:
        return
    if linha["situacao"] in robo.ENVIADAS:
        fim = f"✅ Enviada às {datetime.now():%H:%M}."
    elif linha["situacao"] == robo.VOCE_RESPONDEU:
        fim = "Nada foi enviado: você já tinha respondido pelo celular."
    elif linha["situacao"] == robo.FALHOU:
        fim = f"⚠️ {linha['motivo']}. Ela continua em O que fazer hoje."
    else:
        return
    _editar(*cred, oferta["mensagem_id"], f"{texto_do_rascunho(linha, candidatura)}\n\n{fim}")


def mandar_arquivo(nome, conteudo, legenda=""):
    """Manda um arquivo pequeno (ex.: o .ics da entrevista) para a sua conversa. Retorna True se mandou."""
    cred = credenciais()
    if not cred or not config_mgr.get_config().get("telegram_aprovar", True):
        return False
    token, chat_id = cred
    fronteira = "autocandidato" + secrets.token_hex(8)
    partes = []
    for campo, valor in (("chat_id", str(chat_id)), ("caption", legenda[:1000])):
        partes.append(f'--{fronteira}\r\nContent-Disposition: form-data; name="{campo}"\r\n\r\n{valor}\r\n'.encode("utf-8"))
    partes.append(f'--{fronteira}\r\nContent-Disposition: form-data; name="document"; filename="{nome}"\r\n'
                  f"Content-Type: application/octet-stream\r\n\r\n".encode("utf-8") + conteudo + b"\r\n")
    partes.append(f"--{fronteira}--\r\n".encode("utf-8"))
    pedido = urllib.request.Request(f"{API}/bot{token}/sendDocument", data=b"".join(partes),
                                    headers={"Content-Type": f"multipart/form-data; boundary={fronteira}"})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            return json.loads(resposta.read().decode("utf-8")).get("ok", False)
    except (OSError, ValueError) as e:
        print_log(f"Telegram: o arquivo {nome} não foi ({e.__class__.__name__}).")
        return False


# --- Configurações ---
def descobrir_chat(token):
    """Para a configuração: a conversa mais recente com o bot (você manda qualquer mensagem para ele antes). Retorna (chat_id, nome) ou None."""
    for atualizacao in reversed(chamar("getUpdates", token, {"timeout": 0, "allowed_updates": ["message"]}) or []):
        chat = ((atualizacao.get("message") or {}).get("chat")) or {}
        if chat.get("type") == "private" and chat.get("id"):
            nome = " ".join(p for p in (chat.get("first_name"), chat.get("last_name")) if p) or "sem nome"
            return str(chat["id"]), nome + (f" (@{chat['username']})" if chat.get("username") else "")
    return None

def testar(token, chat_id):
    """Manda uma mensagem de teste. Retorna (ok, texto para mostrar)."""
    try:
        _mandar_texto(token, chat_id, "✅ Teste do AutoCandidato: os avisos e os botões vão chegar aqui.\n\n" + AJUDA)
        return True, "Mensagem de teste enviada. Confira o Telegram no celular."
    except ErroTelegram as e:
        return False, f"Não deu certo: {e}. Confira o token e o chat_id."

def _atualizar_tela():
    try:
        from .utils import na_ui
        import modules.central_gui as central_gui
        if central_gui._refs.get("tree_acoes"):
            na_ui(central_gui.atualizar_acoes)
    except Exception:
        pass  # A tela é só um extra: sem ela, a próxima atualização mostra tudo
