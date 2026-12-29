"""Celular: E-mails bloqueados. A mesma lista da página Bloqueados do PC (endereços e "@dominio" que nunca recebem currículo): veja a lista com os endereços
escondidos, procure, bloqueie mais um e desbloqueie com o segundo toque. Bloquear um domínio inteiro também pede o segundo toque. Nada é enviado."""
import hashlib
import re
from collections import Counter

import modules.celular_candidaturas as celular_candidaturas
import modules.celular_telas as t
import modules.email_manager as email_mgr
from modules.utils import REGEX_EMAIL, na_ui_e_esperar, print_log

ID = "bloqueados"
TITULO = "🚫 E-mails bloqueados"
RESUMO = ("Veja os e-mails e domínios que nunca recebem o seu currículo, com a opção de bloquear mais um e desbloquear (com confirmação). "
          "A mesma lista da página Bloqueados do PC.")
MAX_NA_TELA = 30  # shortcut: só 30 por tela (a busca acha os outros); paginar se isso incomodar
MAX_BUSCA, MAX_ENDERECO = 60, 254
# shortcut: cópia da conferência de domínio que mora dentro de email_manager.adicionar_email_bloqueado_gui (presa à janela); se mudar lá, mudar aqui (um teste compara as duas)
_DOMINIO = r"@[a-z0-9.-]+\.[a-z]{2,}"
_CHAVE = re.compile(r"[0-9a-f]{12}")
SUMIU = "Esse endereço já não está na lista: nada mudou."


# --- Peças ---
def _chave(entrada):
    """Um código curto no lugar do endereço nos botões: o endereço inteiro não vai para a tela e o código acha o mesmo item mesmo que a lista tenha mudado entre dois toques."""
    return hashlib.sha256(entrada.encode("utf-8")).hexdigest()[:12]


def _chave_de(dados):
    chave = dados.get("h")
    if not isinstance(chave, str) or not _CHAVE.fullmatch(chave):
        raise ValueError("endereço inválido")
    return chave


def _bloqueados():
    """A lista do app, por ordem (como a página do PC); o que não for texto, vindo de um arquivo mexido à mão, não entra."""
    return sorted({e for e in email_mgr.get_blocked_emails() if isinstance(e, str) and e.strip()})


def _mascara(entrada):
    """O endereço escondido (a***@empresa.com.br); o domínio inteiro não é de uma pessoa e aparece como está."""
    return entrada if entrada.startswith("@") else celular_candidaturas._contato(entrada)


def _rotulos(todos):
    """O rótulo de cada entrada: o endereço escondido e, se outro fica igual depois de escondido (n***@empresa.com), o tamanho do que vem antes do @."""
    mascaras = {e: _mascara(e) for e in todos}
    iguais = Counter(mascaras.values())
    return {e: m if e.startswith("@") or iguais[m] == 1 else f"{m} ({len(e.partition('@')[0])} letras antes do @)" for e, m in mascaras.items()}


def _formato_valido(email):
    """O formato que a página do PC aceita: nome@empresa.com ou @empresa.com (já em minúsculas)."""
    return len(email) <= MAX_ENDERECO and bool(re.fullmatch(REGEX_EMAIL, email) or re.fullmatch(_DOMINIO, email))


def _achar(dados):
    """A entrada da lista que o botão aponta; None se ela já saiu da lista."""
    chave = _chave_de(dados)
    return next((e for e in _bloqueados() if _chave(e) == chave), None)


# --- Telas ---
def _lista(aviso=None, ok=True, busca="", novo=""):
    """O formulário de bloquear fica em cima, junto do aviso: com a página parada onde estava (`manter`), quem tocou nele vê o resultado sem rolar."""
    todos = _bloqueados()
    achados = [e for e in todos if busca.lower() in e.lower()]
    rotulos = _rotulos(todos)
    itens = [t.opcao(rotulos[e], "desbloquear", ("domínio inteiro · " if e.startswith("@") else "") + "toque para desbloquear", h=_chave(e)) for e in achados[:MAX_NA_TELA]]
    if not todos:
        resumo = "Nenhum endereço bloqueado."
    else:
        resumo = (f"{len(achados)} encontrado(s) de {len(todos)}." if busca else f"{len(todos)} bloqueado(s).") + ("" if achados else " Nenhum com esse pedaço de texto.")
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None,
                  t.texto("Endereços e domínios que nunca recebem o seu currículo: a mesma lista da página Bloqueados do PC. Os endereços aparecem escondidos."),
                  t.secao("Bloquear mais um"), t.texto("Um e-mail (nome@empresa.com) ou um domínio inteiro (@empresa.com)."),
                  t.campo("novo", "E-mail ou @dominio", novo), t.botao("🚫 Bloquear", "bloquear"),
                  t.secao("Lista"), t.campo("busca", "Procurar na lista (parte do endereço)", busca), t.botao("🔎 Procurar", "lista"), t.texto(resumo),
                  t.opcoes(*itens) if itens else None, t.texto("Toque num endereço para desbloquear (pede confirmação).") if itens else None,
                  t.texto(f"Mostrando {MAX_NA_TELA} de {len(achados)}: use a busca para achar os outros.") if len(achados) > MAX_NA_TELA else None,
                  manter=bool(aviso or busca))


def _confirmar_dominio(dominio):
    return t.tela(TITULO, t.secao(f"Bloquear todo o domínio {dominio}?"),
                  t.aviso(f"Nenhum currículo nem resposta do robô vai para QUALQUER endereço que termine em {dominio}. Se for um serviço de e-mail comum "
                          "(como gmail.com), você deixa de falar com muita gente.", False),
                  t.botao("✔ Sim, bloquear o domínio", "bloquear_sim", d=dominio), t.botao("✘ Não, voltar", "abrir"))


def _confirmar_desbloqueio(dados):
    entrada = _achar(dados)
    if entrada is None:
        return _lista(SUMIU, False)
    efeito = ("O app volta a poder mandar currículo para qualquer endereço desse domínio (os que você bloqueou um a um continuam bloqueados)." if entrada.startswith("@")
              else "O app volta a poder mandar currículo e resposta do robô para esse endereço. Se ele foi bloqueado porque o e-mail não existe, o envio vai falhar de novo.")
    return t.tela(TITULO, t.secao(f"Desbloquear {_rotulos(_bloqueados())[entrada]}?"), t.texto("Nada foi mudado ainda: só o toque em “Sim, desbloquear” tira da lista."),
                  t.texto(efeito + " Nada é enviado agora."), t.botao("✔ Sim, desbloquear", "desbloquear_sim", h=_chave(entrada)), t.botao("✘ Não, voltar", "abrir"))


# --- Ações ---
def _bloquear(novo):
    """Põe na lista pela mesma função do PC (ela confere se já existe, grava e atualiza a página); roda na thread da janela, onde mexer no Tk é seguro."""
    try:
        feito = na_ui_e_esperar(email_mgr.bloquear_email, novo)  # shortcut: se a gravação falhar, o PC mostra o erro e o endereço fica bloqueado só até fechar o app (lado seguro); conferir o arquivo se isso acontecer
    except Exception as e:  # A janela do PC pode falhar ao se atualizar: a lista mostra como ficou
        print_log(f"Celular: não consegui bloquear um endereço ({e.__class__.__name__}).")
        return _lista("Algo deu errado agora. Veja a lista abaixo e tente de novo.", False)
    if not feito:
        return _lista(f"{_mascara(novo)} já está bloqueado.", False)
    return _lista(f"🚫 Bloqueado: {_mascara(novo)}. O app não manda mais currículo " + ("para nenhum endereço desse domínio." if novo.startswith("@") else "para ele."))


def _pedir_bloqueio(campos):
    """1º toque em Bloquear: a mesma conferência da página do PC. Endereço entra na hora; domínio inteiro pede o segundo toque (errar um '@gmail.com' calaria muita gente)."""
    novo = campos.get("novo", "").strip().lower()
    if not novo:
        return _lista("Digite um e-mail ou um domínio (ex.: @empresa.com).", False)
    if not _formato_valido(novo):
        return _lista("Use um e-mail (nome@empresa.com) ou um domínio (@empresa.com).", False, novo=novo)
    if novo in email_mgr.get_blocked_emails():
        return _lista(f"{_mascara(novo)} já está bloqueado.", False)
    return _confirmar_dominio(novo) if novo.startswith("@") else _bloquear(novo)


def _bloquear_dominio(dados):
    """2º toque, em “Sim, bloquear o domínio”: o domínio vem do botão, então é conferido de novo."""
    dominio = dados.get("d")
    if not isinstance(dominio, str) or len(dominio) > MAX_ENDERECO or not re.fullmatch(_DOMINIO, dominio):
        raise ValueError("domínio inválido")
    return _bloquear(dominio)


def _remover(chave):
    """Na thread da janela do PC: tira a entrada da lista e grava o arquivo, como o botão Remover selecionado. Devolve ('ok', rótulo), ('sumiu', '') ou ('falhou', '')."""
    entrada = next((e for e in _bloqueados() if _chave(e) == chave), None)
    if entrada is None:
        return "sumiu", ""
    rotulo = _rotulos(_bloqueados())[entrada]
    lista = email_mgr.get_blocked_emails()
    antes = list(lista)
    lista[:] = [e for e in lista if e != entrada]
    # A mesma gravação de salvar_emails_bloqueados_para_arquivo, mas com o resultado na mão: sem gravar, o endereço não pode ficar liberado só na memória do app
    if not email_mgr.salvar_json_para_arquivo(_bloqueados(), email_mgr.BLOCKED_EMAILS_FILE, "E-mails bloqueados salvos."):
        lista[:] = antes
        return "falhou", ""
    email_mgr.popular_lista_emails_bloqueados_gui()
    print_log(f"Bloqueio: {rotulo} desbloqueado pelo celular.")
    return "ok", rotulo


def _desbloquear(dados):
    """2º toque, em “Sim, desbloquear”. A conferência e a troca rodam juntas na thread da janela: dois toques seguidos não passam juntos."""
    chave = _chave_de(dados)
    try:
        estado, rotulo = na_ui_e_esperar(_remover, chave)  # shortcut: com uma janela de aviso aberta no PC o toque espera ela fechar (a espera não tem limite); pôr limite se isso incomodar
    except Exception as e:  # A janela do PC pode falhar ao se atualizar: a lista mostra como ficou
        print_log(f"Celular: não consegui desbloquear um endereço ({e.__class__.__name__}).")
        return _lista("Algo deu errado agora. Veja a lista abaixo e tente de novo.", False)
    if estado == "sumiu":
        return _lista(SUMIU, False)
    if estado == "falhou":
        return _lista("Não consegui gravar o arquivo no PC: o endereço continua bloqueado.", False)
    return _lista(f"✔ Desbloqueado: {rotulo}.")


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "lista":
        return _lista(busca=campos.get("busca", "")[:MAX_BUSCA].strip(), novo=campos.get("novo", "")[:MAX_ENDERECO + 1])
    if acao == "bloquear":
        return _pedir_bloqueio(campos)
    if acao == "bloquear_sim":
        return _bloquear_dominio(dados)
    if acao == "desbloquear":
        return _confirmar_desbloqueio(dados)
    if acao == "desbloquear_sim":
        return _desbloquear(dados)
    raise ValueError("essa ação não existe")
