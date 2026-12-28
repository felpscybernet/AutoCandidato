"""Celular: Pendências. O que o app deixa esperando você, para resolver sem ir ao PC: as respostas do robô para recrutadores (editar, enviar ou descartar)
e os follow-ups por e-mail e pelo WhatsApp (mandar agora ou dispensar). Nada sai com um toque só: o envio pede um segundo toque, numa tela que mostra o
texto exato. As listas escondem o contato (e-mail e telefone). Quem envia são as mesmas funções do PC e do Telegram, com as mesmas proteções."""
import hashlib
import re
import threading
from datetime import datetime

import modules.candidaturas as cand_db
import modules.celular_candidaturas as celular_candidaturas
import modules.celular_telas as t
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.email_manager as email_mgr
import modules.followup as followup
import modules.respostas_rapidas as respostas
import modules.robo_respostas as robo
import modules.telegram_bot as telegram
from modules.utils import REGEX_EMAIL, converter_data, linha_unica, normalizar_telefone

ID = "pendencias"
TITULO = "📬 Pendências"
RESUMO = ("Respostas do robô para recrutadores e follow-ups de e-mail e WhatsApp que esperam você: aprove, edite, descarte ou dispense pelo celular. "
          "Nada sai sem o segundo toque.")
MAX_POR_LISTA = 12  # shortcut: só 12 por lista (a tela do celular cabe 80 blocos); o resto aparece quando você resolver estas. Paginar se isso incomodar
MAX_MENSAGEM = 1500
VIAS = ("email", "whatsapp")
JA_TRATADO = "Esse follow-up já foi tratado (ou deixou de ser necessário): nada foi enviado."
_contato, _titulo = celular_candidaturas._contato, celular_candidaturas._titulo  # As mesmas máscaras e nomes da função Candidaturas
_trava = threading.Lock()  # Um envio, ou um descarte, de cada vez por aqui: dois toques seguidos não passam juntos pela conferência


# --- Peças ---
def _quando(texto):
    data = converter_data(texto)
    return f"{data:%d/%m %H:%M}" if data else ""


def _trecho(texto, limite):
    """O começo do texto, numa linha só e sem telefone nem e-mail inteiros: as listas não mostram contato."""
    limpo = diagnostico.mascarar(linha_unica(texto))
    return limpo if len(limpo) <= limite else limpo[:limite].rstrip() + "…"


def _destino(linha, c):
    """Para quem a resposta vai, mascarado: o mesmo endereço ou número que o robô usa ao enviar."""
    if linha["canal"] == robo.WHATSAPP:
        return _contato(cand_db.PREFIXO_WHATSAPP + (normalizar_telefone(linha["de"]) or re.sub(r"\D", "", c["destinatario"])))
    achado = re.search(REGEX_EMAIL, linha["de"] or "")
    return _contato(achado.group(0) if achado else c["destinatario"])


def _assinatura(texto):
    """Marca do texto conferido: o segundo toque só envia se o texto guardado ainda for exatamente o que você viu."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]


def _id(dados, nome):
    return t.inteiro(dados.get("id"), 1, 10 ** 9, nome)


def _via(dados):
    if dados.get("via") not in VIAS:
        raise ValueError("canal do follow-up inválido")
    return dados["via"]


def _mais(total):
    return t.texto(f"E mais {total - MAX_POR_LISTA}: resolva estas e toque em 🔄 Atualizar.") if total > MAX_POR_LISTA else None


def _ha(c):
    data = converter_data(c.get("criado_em"))
    dias = max((datetime.now() - data).days, 0) if data else None
    return "enviada em data desconhecida" if dias is None else "enviada hoje" if dias == 0 else f"enviada há {dias} dia(s)"


def _problema_do_texto(texto, canal):
    """O que impede de enviar esse texto (vazio, grande demais ou com campo sem preencher, como {sua_idade}), ou ''."""
    if not texto:
        return "Escreva a resposta antes de enviar."
    limite = robo.LIMITE_CARACTERES.get(canal, 1500)
    if len(texto) > limite:
        return f"O texto passou de {limite} caracteres (tem {len(texto)}). Encurte e toque em Enviar de novo."
    faltam = email_mgr.placeholders_restantes(texto)
    return f"Falta preencher: {', '.join('{' + f + '}' for f in faltam)}. Troque pelo que é certo e toque em Enviar de novo." if faltam else ""


def _carregar(dados):
    linha = cand_db.robo_obter(_id(dados, "id da resposta"))
    return linha, (cand_db.obter(linha["candidatura_id"]) if linha else None)


def _o_que_impede(linha, c):
    """Por que essa resposta não pode sair agora (já tratada, o recrutador escreveu de novo...), ou ''. A mesma conferência do Telegram."""
    if not linha or not c:
        return "Essa resposta não existe mais (a candidatura foi apagada?). Nada foi enviado."
    mudou = telegram._o_que_mudou(linha, c)
    return f"Nada foi enviado: {mudou}." if mudou else ""


# --- A lista ---
def _item_resposta(linha, c):
    onde = " · ".join(x for x in (linha["canal"], _destino(linha, c), _quando(linha["recebida_em"] or linha["criado_em"])) if x)
    trecho = _trecho(linha["mensagem"], 90)
    return t.opcao(("⚠ " if linha["situacao"] == robo.FALHOU else "") + _titulo(c), "ver_resposta", onde + (f" — “{trecho}”" if trecho else ""), id=linha["id"])


def _secao_followups(titulo, via, lista, ligado):
    blocos = [t.secao(f"{titulo} ({len(lista)})")]
    if not ligado:
        blocos.append(t.texto("Desligado: o app não prepara esses lembretes. Para ligar, use o botão ⚙ Ajustes rápidos no fim da tela."))
    elif not lista:
        blocos.append(t.texto("Nenhum follow-up esperando você."))
    for c in lista[:MAX_POR_LISTA]:
        blocos += [t.texto(f"{_titulo(c)}\n{_ha(c)} · {_contato(c['destinatario'])}"),
                   t.opcoes(t.opcao("✉ Mandar agora", "conferir_followup", id=c["id"], via=via), t.opcao("🔕 Dispensar", "dispensar_followup", id=c["id"], via=via),
                            em_linha=True)]
    return [*blocos, _mais(len(lista))]


def _inicio(aviso=None, manter=False):
    cfg = config_mgr.get_config()
    linhas = list(reversed(cand_db.robo_com_situacao(*robo.ABERTAS)))  # As mais novas primeiro
    por_email, por_whatsapp = followup.pendentes(), followup.pendentes_whatsapp()
    total = len(linhas) + len(por_email) + len(por_whatsapp)
    itens = [_item_resposta(linha, c) for linha in linhas[:MAX_POR_LISTA] if (c := cand_db.obter(linha["candidatura_id"]))]
    blocos = [aviso, t.texto(f"{total} coisa(s) esperando você: {len(linhas)} resposta(s) do robô, {len(por_email)} follow-up(s) por e-mail e {len(por_whatsapp)} "
                             "pelo WhatsApp. Nada sai sem o seu segundo toque, em “Sim, enviar”." if total else "Nada esperando você 🎉")]
    if cfg.get("followup_envio_automatico"):
        blocos.append(t.aviso("“Enviar follow-ups sozinho” está ligado: o app manda follow-ups sem esperar você (pelo WhatsApp, só se o follow-up do WhatsApp também estiver ligado). "
                              "Para ele só avisar, desligue em ⚙ Ajustes rápidos, no fim da tela.", False))
    blocos += [t.secao(f"🤖 Respostas do robô ({len(linhas)})"), t.opcoes(*itens) if itens else t.texto("Nenhuma resposta do robô esperando você."), _mais(len(linhas))]
    blocos += _secao_followups("📨 Follow-ups por e-mail", "email", por_email, cfg.get("followup_ativo", True))
    blocos += _secao_followups("💬 Follow-ups pelo WhatsApp", "whatsapp", por_whatsapp, cfg.get("followup_whatsapp_ativo", False))
    return t.tela(TITULO, *blocos, t.botao("⚙ Ajustes rápidos", "abrir", "ajustes"), t.botao("🔄 Atualizar", "abrir"), manter=manter)


# --- Respostas do robô ---
def _detalhe(linha, c, aviso=None, texto=None):
    mudou = telegram._o_que_mudou(linha, c)
    mensagem = (linha["mensagem"] or "").strip()
    visivel = diagnostico.mascarar(mensagem[:MAX_MENSAGEM])  # Telefone e e-mail escritos pelo recrutador também ficam escondidos (a tela do celular pode ser vista por outros)
    notas = ("…\n(mensagem cortada: leia inteira no PC)" if len(mensagem) > MAX_MENSAGEM else "") + ("\n(telefone e e-mail escondidos: veja na conversa original)" if visivel != mensagem[:MAX_MENSAGEM] else "")
    blocos = [aviso, t.botao("← Pendências", "abrir"), t.secao(_titulo(c)),
              t.texto(f"{linha['canal']} · para {_destino(linha, c)} · chegou {_quando(linha['recebida_em'] or linha['criado_em'])}"), t.secao("O que o recrutador escreveu"),
              t.texto(visivel + notas if mensagem else "(o app não guardou a mensagem)")]
    if linha["precisa_de_voce"]:
        blocos.append(t.aviso(f"Falta você: {linha['precisa_de_voce']}", False))
    if linha["motivo"]:
        blocos.append(t.texto(f"{'Última tentativa' if linha['situacao'] == robo.FALHOU else 'Por que esperou você'}: {linha['motivo']}"))
    if mudou:  # Como no Telegram: a resposta velha não sai; dá para descartar
        blocos += [t.aviso(f"Esta resposta não pode ser enviada: {mudou}.", False), t.botao("✘ Descartar", "descartar_resposta", id=linha["id"])]
    else:
        blocos += [t.secao("Sua resposta"), t.texto("O robô não escreveu a resposta: escreva a sua abaixo.") if not linha["resposta"] else None,
                   t.campo("texto", "Resposta (você pode editar antes de enviar)", linha["resposta"] if texto is None else texto, 8),
                   t.botao("✔ Enviar", "enviar_resposta", id=linha["id"]), t.botao("✘ Descartar", "descartar_resposta", id=linha["id"])]
    return t.tela(TITULO, *blocos)  # Sem `manter`: a página volta ao topo, onde está o aviso de erro


def _ver_resposta(dados):
    linha, c = _carregar(dados)
    if not linha or not c or linha["situacao"] not in robo.ABERTAS:
        return _inicio(t.aviso("Essa resposta já foi tratada ou não existe mais.", False))
    return _detalhe(linha, c)


def _conferir_resposta(dados, campos):
    """1º toque em Enviar: confere o texto, guarda o que você editou e mostra o texto exato. Nada é enviado aqui."""
    linha, c = _carregar(dados)
    problema = _o_que_impede(linha, c)
    if problema:
        return _inicio(t.aviso(problema, False))
    digitado = campos.get("texto", linha["resposta"])
    texto = digitado.strip()
    erro = _problema_do_texto(texto, linha["canal"])
    if erro:
        return _detalhe(linha, c, t.aviso(erro, False), digitado)  # Fica na mesma tela, com o que você escreveu
    if texto != linha["resposta"]:
        cand_db.robo_salvar(linha["id"], resposta=texto, motivo="você escreveu pelo celular")  # Como o Telegram: o que vai sair é o que está guardado
    return t.tela(TITULO, t.secao("Confira o texto que vai sair"), t.texto("Nada foi enviado ainda: só o toque em “Sim, enviar” manda."),
                  t.texto(f"Para: {_titulo(c)} · {linha['canal']} · {_destino(linha, c)}"), t.texto(linha_unica(texto) if linha["canal"] == robo.WHATSAPP else texto),  # O WhatsApp manda num parágrafo só
                  t.texto("📎 O currículo vai em anexo.") if linha["anexar_curriculo"] else None,
                  t.botao("✔ Sim, enviar", "confirmar_resposta", id=linha["id"], h=_assinatura(texto)), t.botao("✎ Voltar e editar", "ver_resposta", id=linha["id"]),
                  t.botao("✘ Cancelar", "abrir"))


def _acertar_entrevista(entrevista, texto):
    """Como a janela do PC: “Confirmo minha presença” deixa a entrevista marcada e “Não vou participar” a cancela (os lembretes dela param)."""
    if not entrevista:
        return
    if entrevista["status"] == cand_db.ENTREVISTA_A_CONFIRMAR and respostas.confirmou_presenca(texto):
        cand_db.alterar_status_entrevista(entrevista["id"], cand_db.ENTREVISTA_AGENDADA)
    elif respostas.recusou(texto):
        cand_db.alterar_status_entrevista(entrevista["id"], cand_db.ENTREVISTA_CANCELADA)


def _enviar_resposta(dados):
    """2º toque, em “Sim, enviar”: envia o texto que foi conferido, uma vez só, pela mesma função do Telegram (conferindo se você já respondeu)."""
    with _trava:
        linha, c = _carregar(dados)
        problema = _o_que_impede(linha, c)
        if problema:
            return _inicio(t.aviso(problema, False))
        texto = linha["resposta"].strip()
        if _assinatura(texto) != dados.get("h"):
            return _inicio(t.aviso("O texto mudou depois que você conferiu: nada foi enviado. Abra a resposta de novo.", False))
        erro = _problema_do_texto(texto, linha["canal"])
        if erro:
            return _inicio(t.aviso(f"Nada foi enviado: {erro}", False))
        entrevista = respostas.entrevista_a_responder(c)  # Olhada antes de enviar, como na janela do PC
        ok, detalhe = robo.enviar(linha["id"], texto, conferir=True)
        if ok:
            _acertar_entrevista(entrevista, texto)
    if not ok:
        return _inicio(t.aviso(f"Não foi enviada: {diagnostico.mascarar(str(detalhe))}", False))
    return _inicio(t.aviso(f"✔ {_titulo(c)}: {detalhe}" if linha["canal"] == robo.WHATSAPP else f"✔ Resposta enviada para {_titulo(c)}, por e-mail."))


def _descartar_resposta(dados):
    with _trava:
        linha, c = _carregar(dados)
        if not linha or linha["situacao"] not in robo.ABERTAS:  # Sem isto, descartar uma resposta já enviada apagaria o registro de que ela saiu
            return _inicio(t.aviso("Essa resposta já foi tratada ou não existe mais: nada mudou.", False))
        robo.descartar(linha["id"])
    return _inicio(t.aviso(f"🗑 Descartada: o robô não vai mais responder essa mensagem de {_titulo(c) if c else 'o recrutador'}."))


# --- Follow-ups ---
def _achar_followup(candidatura_id, via):
    return next((c for c in (followup.pendentes() if via == "email" else followup.pendentes_whatsapp()) if c["id"] == candidatura_id), None)


def _conferir_followup(dados):
    """1º toque em Mandar agora: mostra o texto que o envio vai usar. Nada é enviado aqui."""
    candidatura_id, via = _id(dados, "id da candidatura"), _via(dados)
    c = _achar_followup(candidatura_id, via)
    if c is None:
        return _inicio(t.aviso(JA_TRATADO, False))
    perfil = email_mgr.dados_perfil_por_remetente(c.get("remetente"), c.get("perfil"))
    if via == "email":
        if not perfil:
            return _inicio(t.aviso("Não achei o perfil que mandou essa candidatura (ele foi excluído?): o follow-up não pode sair por aqui.", False))
        assunto, corpo = followup.montar_followup(c, perfil)
        antes, depois = [t.texto(f"Assunto: {diagnostico.mascarar(assunto)}")], [t.texto("Sai como resposta ao e-mail que você já mandou, com o currículo anexo.")]
        if config_mgr.get_config().get("followup_com_ia"):  # shortcut: o envio escreve o texto de novo (não aceita texto pronto), então só dá para avisar
            depois.append(t.aviso("A IA está ligada para os follow-ups: ela escreve o texto de novo na hora de enviar, então o final pode ficar um pouco diferente deste.", False))
    else:
        corpo = followup.mensagem_followup_whatsapp(c, perfil or email_mgr._dados_perfil_ativo())  # O mesmo perfil que o envio usa
        antes, depois = [], [t.texto("Vai pela fila do WhatsApp, sem anexo.")]
    faltam = email_mgr.placeholders_restantes(corpo)
    if faltam:
        return _inicio(t.aviso(f"Nada foi enviado: o texto do follow-up tem campo sem preencher ({', '.join('{' + f + '}' for f in faltam)}). Ajuste o modelo ou o perfil no PC.", False))
    return t.tela(TITULO, t.secao("Confira o texto que vai sair"), t.texto("Nada foi enviado ainda: só o toque em “Sim, enviar” manda."),
                  t.texto(f"Para: {_titulo(c)} · {_contato(c['destinatario'])}"), *antes, t.texto(corpo), *depois,
                  t.botao("✔ Sim, enviar", "confirmar_followup", id=candidatura_id, via=via), t.botao("✘ Cancelar", "abrir"))


def _mandar_followup(dados):
    """2º toque: manda o follow-up pela mesma função da janela do PC, uma vez só (se ele já não está mais na lista, não sai nada)."""
    candidatura_id, via = _id(dados, "id da candidatura"), _via(dados)
    with _trava:
        c = _achar_followup(candidatura_id, via)
        if c is None:
            return _inicio(t.aviso(JA_TRATADO, False))
        if via == "email":
            ok, detalhe = followup.enviar_followup(c)
        else:
            followup.enviar_followup_whatsapp(c, manual=True)  # O resultado chega depois: aqui só entra na fila
            ok, detalhe = True, ""
    if not ok:
        return _inicio(t.aviso(f"Não foi enviado: {diagnostico.mascarar(str(detalhe))}", False))
    return _inicio(t.aviso(f"✔ Follow-up para {_titulo(c)}: " + ("enviado por e-mail." if via == "email" else "entrou na fila do WhatsApp e sai em instantes.")))


def _dispensar_followup(dados):
    candidatura_id, via = _id(dados, "id da candidatura"), _via(dados)
    with _trava:
        c = _achar_followup(candidatura_id, via)
        if c is None:
            return _inicio(t.aviso(JA_TRATADO.replace("nada foi enviado", "nada mudou"), False))
        cand_db.atualizar(candidatura_id, followup_desativado=1)  # O mesmo que o botão “Não lembrar” da janela de follow-ups do PC
    return _inicio(t.aviso(f"🔕 Dispensado: não vou mais sugerir follow-up para {_titulo(c)}. Para desfazer, desmarque “não fazer follow-up” na candidatura, no PC."), manter=True)


def abrir():
    return _inicio()


def agir(acao, dados, campos):
    if acao == "ver_resposta":
        return _ver_resposta(dados)
    if acao == "enviar_resposta":
        return _conferir_resposta(dados, campos)
    if acao == "confirmar_resposta":
        return _enviar_resposta(dados)
    if acao == "descartar_resposta":
        return _descartar_resposta(dados)
    if acao == "conferir_followup":
        return _conferir_followup(dados)
    if acao == "confirmar_followup":
        return _mandar_followup(dados)
    if acao == "dispensar_followup":
        return _dispensar_followup(dados)
    return _inicio()
