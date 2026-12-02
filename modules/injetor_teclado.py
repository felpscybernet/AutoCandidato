"""Colar no formulário pelo atalho (o 'injetor de teclado' das sugestões de 05/11/2026). Nos sites de vagas (Gupy, Catho, Google Forms)
quem preenche é você: clique no campo e aperte o atalho, e o app cola ali o que você pediu, como se você tivesse apertado Ctrl+V.
- Ctrl+Alt+Shift+D cola o próximo dado da barra de inscrição: Nome, depois E-mail, Telefone, Onde moro... A barra (aberta) mostra qual é o
  próximo e tem ◀ ▶ para escolher outro. Com a opção 'em sequência', um aperto cola Nome, Tab, E-mail, Tab, Telefone.
- Ctrl+Alt+Shift+R responde a pergunta copiada: copie a pergunta do formulário, clique no campo da resposta e aperte. A resposta vem do modo
  inscrição (resposta salva, os seus dados ou a IA) e é colada no campo se a mesma janela ainda estiver na frente quando ela ficar pronta;
  senão, ela fica copiada para você colar.
O app nunca aperta Enter, nunca clica em Enviar e nunca preenche sozinho: cada colagem é um aperto seu, no campo que você escolheu, e o
site vê um Ctrl+V comum. O texto colado também fica copiado (Ctrl+V cola de novo). O Ctrl+Shift+V que a sugestão pedia ficou de fora: ele
é o 'colar sem formatação' do Chrome. Só o Windows tem isso."""
import os
import sys
import threading
import time

from .utils import executar_em_thread, linha_unica, na_ui, na_ui_e_esperar, print_log
import modules.config_manager as config_mgr

VK_TAB, VK_SHIFT, VK_CONTROL, VK_MENU, VK_D, VK_R, VK_V = 0x09, 0x10, 0x11, 0x12, 0x44, 0x52, 0x56
DADOS, RESPOSTA = "Ctrl+Alt+Shift+D", "Ctrl+Alt+Shift+R"
MINUTOS_PARA_RECOMECAR = 5  # Depois de 5 minutos sem usar, o próximo dado volta a ser o primeiro (o Nome)
ESPERA_SOLTAR_SEG = 3  # Espera você soltar as teclas do atalho: com o Alt ainda apertado, o Ctrl+V sairia como Ctrl+Alt+V
PAUSA_ENTRE_COLAGENS_SEG = 0.35  # Em sequência: tempo para o site ler a colagem antes da próxima
EM_SEQUENCIA = ("Nome", "E-mail", "Telefone")
INPUT_KEYBOARD, KEYEVENTF_KEYUP = 1, 0x0002
_estado = {"indice": 0, "usado_em": 0.0, "root": None}
_trava = threading.Lock()
_api_win = None
_dormir = time.sleep  # Nos testes, a espera é falsa


# --- Qual dado vem agora ---
def ligado(cfg=None):
    return sys.platform == "win32" and bool((cfg or config_mgr.get_config()).get("injetor_teclado_ativo", True))

def _recomecar_se_parado(agora):
    if agora - _estado["usado_em"] > MINUTOS_PARA_RECOMECAR * 60:
        _estado["indice"] = 0

def proximo(campos, agora=None):
    """(índice, rótulo) do dado que o próximo aperto cola, sem avançar. None sem dados."""
    if not campos:
        return None
    with _trava:
        _recomecar_se_parado(time.monotonic() if agora is None else agora)
        indice = _estado["indice"] % len(campos)
    return indice, campos[indice][0]

def tirar_proximo(campos, agora=None):
    """(índice, rótulo, valor) do dado da vez, e o próximo aperto já cola o seguinte (depois do último, volta ao primeiro). None sem dados."""
    if not campos:
        return None
    agora = time.monotonic() if agora is None else agora
    with _trava:
        _recomecar_se_parado(agora)
        indice = _estado["indice"] % len(campos)
        _estado["indice"], _estado["usado_em"] = indice + 1, agora
    rotulo, valor = campos[indice]
    return indice, rotulo, valor

def apontar(indice, total, agora=None):
    """O ◀ ▶ da barra: escolhe o próximo dado (dá a volta nas pontas). Retorna o índice escolhido."""
    with _trava:
        _estado["indice"] = indice % total if total else 0
        _estado["usado_em"] = time.monotonic() if agora is None else agora
        return _estado["indice"]

def recomecar():
    with _trava:
        _estado["indice"], _estado["usado_em"] = 0, 0.0

def em_sequencia(campos):
    """Os valores de Nome, E-mail e Telefone que existem, na ordem, para colar com Tab entre eles."""
    valores = dict(campos or [])
    return [valores[rotulo] for rotulo in EM_SEQUENCIA if valores.get(rotulo)]


# --- O Windows: teclas, janela da frente e a colagem ---
def _api():
    global _api_win
    if _api_win is None:
        import ctypes
        from ctypes import wintypes

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = (("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_size_t))

        class MOUSEINPUT(ctypes.Structure):  # Só para o tamanho da união ficar o que o Windows espera
            _fields_ = (("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t))

        class _UNIAO(ctypes.Union):
            _fields_ = (("ki", KEYBDINPUT), ("mi", MOUSEINPUT))

        class INPUT(ctypes.Structure):
            _fields_ = (("type", wintypes.DWORD), ("u", _UNIAO))

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
        user32.SendInput.restype = wintypes.UINT
        user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
        user32.GetAsyncKeyState.restype = ctypes.c_short
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        user32.GetWindowThreadProcessId.argtypes = (ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD))
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        _api_win = (ctypes, user32, INPUT)
    return _api_win

def _tecla_apertada(vk):
    return bool(_api()[1].GetAsyncKeyState(vk) & 0x8000)

def janela_da_frente():
    """A janela que recebe o que você digita agora (o número dela no Windows), ou None."""
    if sys.platform != "win32":
        return None
    return _api()[1].GetForegroundWindow() or None

def janela_do_app(janela):
    """A janela é do próprio AutoCandidato (aí o Ctrl+V seria o da página Analisar vaga, não o do formulário)."""
    if not janela or sys.platform != "win32":
        return False
    ctypes, user32, _ = _api()
    from ctypes import wintypes
    processo = wintypes.DWORD()
    user32.GetWindowThreadProcessId(janela, ctypes.byref(processo))
    return processo.value == os.getpid()

def esperar_soltar(teclas=(VK_CONTROL, VK_MENU, VK_SHIFT, VK_D, VK_R), espera=None):
    """True quando você soltou as teclas do atalho; False se elas continuaram apertadas por `espera` segundos."""
    limite = time.monotonic() + (ESPERA_SOLTAR_SEG if espera is None else espera)
    while any(_tecla_apertada(vk) for vk in teclas):
        if time.monotonic() > limite:
            return False
        _dormir(0.02)
    return True

def _mandar_teclas(sequencia):
    """Manda ao Windows as teclas [(código, solta)], na ordem, como se fossem do teclado. Retorna quantas o Windows aceitou."""
    ctypes, user32, INPUT = _api()
    entradas = (INPUT * len(sequencia))()
    for posicao, (vk, solta) in enumerate(sequencia):
        entradas[posicao].type = INPUT_KEYBOARD
        entradas[posicao].u.ki.wVk = vk
        entradas[posicao].u.ki.dwFlags = KEYEVENTF_KEYUP if solta else 0
    return user32.SendInput(len(sequencia), entradas, ctypes.sizeof(INPUT))

CTRL_V = ((VK_CONTROL, False), (VK_V, False), (VK_V, True), (VK_CONTROL, True))
TAB = ((VK_TAB, False), (VK_TAB, True))

def _copiar(texto):
    """Põe o texto na área de transferência, pela janela do app (na thread da interface)."""
    root = _estado["root"]
    if root is None:
        raise RuntimeError("o app ainda não abriu a janela")
    root.clipboard_clear()
    root.clipboard_append(texto)
    root.update_idletasks()

def copiar(texto):
    """Copia o texto (de qualquer thread)."""
    na_ui_e_esperar(_copiar, texto)

def colar(texto, janela=None):
    """Cola o texto no campo da janela da frente, como um Ctrl+V seu. Com `janela`, só cola se ela ainda estiver na frente (a resposta da IA
    demora: você pode ter mudado de programa). Nunca aperta Enter. Retorna (ok, motivo)."""
    texto = (texto or "").strip()
    if not texto:
        return False, "nada para colar"
    copiar(texto)  # Primeiro copia: se não der para colar, o texto já está pronto para o seu Ctrl+V
    if not esperar_soltar():
        return False, "as teclas do atalho continuaram apertadas"
    frente = janela_da_frente()
    if janela is not None and frente != janela:
        return False, "a janela da frente mudou"
    if janela_do_app(frente):
        return False, "a janela da frente é a do próprio app: clique no campo do site primeiro"
    _dormir(0.05)
    if _mandar_teclas(CTRL_V) != len(CTRL_V):
        return False, "o Windows não aceitou as teclas (programa aberto como administrador?)"
    return True, ""

def colar_em_sequencia(textos):
    """Cola cada texto com Tab entre eles (Nome, Tab, E-mail, Tab, Telefone). Nunca aperta Enter. Retorna (ok, motivo)."""
    janela = janela_da_frente()  # A do formulário, na hora do aperto: se você mudar de programa no meio, o resto não é colado
    for posicao, texto in enumerate(textos):
        if posicao:
            _dormir(PAUSA_ENTRE_COLAGENS_SEG)
            if janela_da_frente() != janela:
                return False, "a janela da frente mudou no meio"
            _mandar_teclas(TAB)
            _dormir(PAUSA_ENTRE_COLAGENS_SEG / 2)
        ok, motivo = colar(texto, janela=janela)
        if not ok:
            return False, motivo
    return bool(textos), "" if textos else "nada para colar"


# --- Os atalhos ---
def _barra():
    import modules.barra_de_copia as barra  # Import local: a barra é da interface
    return barra

def _campos():
    """Os dados da barra de inscrição aberta (com a apresentação da vaga) ou, com ela fechada, os do perfil ativo."""
    barra = _barra()
    abertos = barra.campos_abertos()
    if abertos is not None:
        return abertos
    import modules.email_manager as email_mgr  # Import local: o perfil ativo
    return barra.campos(email_mgr._dados_perfil_ativo())

def _avisar(titulo, texto):
    """Aviso na barra de inscrição (se aberta) e no canto da tela. Pode ser chamado de qualquer thread."""
    import modules.bandeja as bandeja  # Import local: o aviso do Windows no canto da tela
    na_ui(_barra().mostrar_aviso_do_atalho, texto)
    if not bandeja.avisar(titulo, texto):
        print_log(f"{titulo}: {texto}")

def ao_apertar_dados():
    """Ctrl+Alt+Shift+D (na thread da interface): cola o próximo dado (ou Nome, Tab, E-mail, Tab, Telefone) no campo onde você clicou."""
    campos = _campos()
    if not campos:
        _avisar("⌨ Sem dados para colar", "Preencha o seu perfil e Configurações > Vagas > Seus dados.")
        return
    if config_mgr.get_config().get("injetor_em_sequencia"):
        textos = em_sequencia(campos)
        if not textos:
            _avisar("⌨ Sem dados para colar", "Preencha nome, e-mail e telefone no perfil e nas Configurações.")
            return

        def rodar_sequencia():
            ok, motivo = colar_em_sequencia(textos)
            print_log(f"Formulário: {'colei' if ok else 'não colei'} {', '.join(EM_SEQUENCIA[:len(textos)])} pelo atalho {DADOS}" + ("" if ok else f" ({motivo})") + ".")
        executar_em_thread(rodar_sequencia)
        return
    indice, rotulo, valor = tirar_proximo(campos)
    seguinte = campos[(indice + 1) % len(campos)][0]

    def rodar():
        ok, motivo = colar(valor)
        if ok:
            print_log(f"Formulário: colei {rotulo} pelo atalho {DADOS} (o próximo é {seguinte}).")  # Só o nome do campo: o seu dado não vai para o log
            na_ui(_barra().mostrar_proximo_do_atalho, seguinte)
        else:
            apontar(indice, len(campos))  # Não colou: o próximo aperto tenta o mesmo dado
            _avisar(f"⌨ Não colei: {rotulo}", f"{motivo[:1].upper()}{motivo[1:]}. Ele ficou copiado: clique no campo e aperte Ctrl+V.")
    executar_em_thread(rodar)

def ao_apertar_resposta():
    """Ctrl+Alt+Shift+R (na thread da interface): a pergunta que você copiou vira resposta, colada no campo onde você clicou."""
    import modules.modo_inscricao as modo_inscricao  # Import local: a resposta do modo inscrição
    root = _estado["root"]
    try:
        pergunta = root.clipboard_get() if root is not None else ""
    except Exception:  # Área de transferência vazia ou com imagem
        pergunta = ""
    if not modo_inscricao.parece_pergunta(pergunta):
        _avisar("⌨ Copie a pergunta", f"Selecione a pergunta do formulário, aperte Ctrl+C, clique no campo da resposta e aperte {RESPOSTA}.")
        return
    janela = janela_da_frente()
    vaga = _barra().vaga_aberta() or {}
    _barra().mostrar_aviso_do_atalho("Montando a resposta da pergunta copiada...")

    def rodar():
        try:
            resultado = modo_inscricao.responder(pergunta.strip(), vaga)
        except Exception as e:  # Um erro aqui nunca derruba o app: o aviso diz o que houve
            _avisar("⌨ Sem resposta", f"Não deu para montar a resposta ({linha_unica(e)[:120]}).")
            return
        resposta = (resultado.get("resposta") or "").strip()
        if not resposta:
            _avisar("⌨ Sem resposta pronta", "Escreva a resposta com as suas palavras e salve como padrão na barra de inscrição.")
            return
        ok, motivo = colar(resposta, janela=janela)
        if ok:
            print_log(f"Formulário: colei a resposta ({resultado['fonte']}) pelo atalho {RESPOSTA}. Confira antes de enviar.")
            na_ui(_barra().mostrar_aviso_do_atalho, f"Resposta colada ({resultado['fonte']}). Confira antes de enviar o formulário.")
        else:
            _avisar("⌨ A resposta ficou copiada", f"Não colei ({motivo}): clique no campo da resposta e aperte Ctrl+V.")
    executar_em_thread(rodar)

def atalhos(root):
    """[(tecla, função)] para o atalho_global, ou [] com a opção desligada (ou fora do Windows)."""
    _estado["root"] = root
    if not ligado():
        return []
    return [(VK_D, ao_apertar_dados), (VK_R, ao_apertar_resposta)]

def texto_do_estado(ligados):
    """'Atalhos do formulário: Ctrl+Alt+Shift+D (dados) e Ctrl+Alt+Shift+R (resposta) ligados' para a tela."""
    if not ligado():
        return "Atalhos do formulário desligados (Configurações > Avisos e aparência > Geral)."
    partes = [f"{nome} ({o_que}) {'ligado' if ligados.get(nome) else 'ocupado por outro programa'}" for nome, o_que in ((DADOS, "dados"), (RESPOSTA, "resposta"))]
    return "Atalhos do formulário: " + "; ".join(partes) + "."
