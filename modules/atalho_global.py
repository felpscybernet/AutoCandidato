"""Atalhos do Windows, que funcionam em qualquer programa (só o Windows tem isso; em outro sistema, nada acontece):
- Ctrl+Alt+Shift+V captura a vaga copiada: copie o anúncio (texto ou imagem) em qualquer programa e aperte. O app aparece já na página
  Analisar vaga, lendo o que foi copiado, mesmo se estava escondido no ícone ao lado do relógio. Nada é enviado sem você ver: é o mesmo
  caminho do Ctrl+V na página.
- Ctrl+Alt+Shift+D e Ctrl+Alt+Shift+R são os do formulário (injetor_teclado.py): colam os seus dados e a resposta da pergunta copiada.
O Ctrl+Alt+V sozinho fica de fora porque é o 'Colar especial' do Word e do Excel, e o Ctrl+Shift+V porque é o 'colar sem formatação' do
Chrome e de muitos programas."""
import sys
import threading

from .utils import na_ui, print_log

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x0001, 0x0002, 0x0004, 0x4000
VK_V, WM_HOTKEY, WM_QUIT = 0x56, 0x0312, 0x0012
ID_DO_ATALHO = 0xACAD
DESCRICAO = "Ctrl+Alt+Shift+V"
_estado = {"thread": None, "thread_id": None, "ativo": False, "ligados": {}}


def descricao(tecla):
    """0x44 -> 'Ctrl+Alt+Shift+D'."""
    return f"Ctrl+Alt+Shift+{chr(tecla)}"


def iniciar(ao_apertar, extras=()):
    """Registra os atalhos numa thread própria (o Windows entrega o aviso para a thread que registrou). `ao_apertar` (o Ctrl+Alt+Shift+V;
    None para não registrar) e as funções de `extras` ([(tecla, função)]: outros Ctrl+Alt+Shift+tecla) rodam na thread da interface. Um
    atalho que outro programa já usa fica desligado, sem atrapalhar os outros. Retorna se o Ctrl+Alt+Shift+V ficou ligado (com ele de
    fora, se algum ficou); False fora do Windows ou se já estava ligado."""
    if sys.platform != "win32" or _estado["thread"] is not None:
        return False
    atalhos = {ID_DO_ATALHO: (VK_V, ao_apertar)} if ao_apertar else {}
    for posicao, (tecla, funcao) in enumerate(extras, start=1):
        atalhos[ID_DO_ATALHO + posicao] = (tecla, funcao)
    if not atalhos:
        return False
    pronto = threading.Event()

    def escutar():
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
        user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
        user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
        _estado["thread_id"] = kernel32.GetCurrentThreadId()
        registrados = []
        for ident, (tecla, _) in atalhos.items():
            if user32.RegisterHotKey(None, ident, MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT, tecla):
                registrados.append(ident)
            elif ident == ID_DO_ATALHO:
                print_log(f"O atalho {DESCRICAO} já é usado por outro programa: a captura de vaga por atalho fica desligada.")
            else:
                print_log(f"O atalho {descricao(tecla)} já é usado por outro programa: ele fica desligado no app.")
        _estado["ligados"] = {descricao(tecla): ident in registrados for ident, (tecla, _) in atalhos.items()}
        _estado["ativo"] = ID_DO_ATALHO in registrados
        pronto.set()
        if not registrados:
            return
        mensagem = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(mensagem), None, 0, 0) > 0:
                if mensagem.message == WM_HOTKEY and mensagem.wParam in registrados:
                    na_ui(atalhos[mensagem.wParam][1])
        finally:
            for ident in registrados:
                user32.UnregisterHotKey(None, ident)
            _estado["ativo"] = False
            _estado["ligados"] = {}

    _estado["thread"] = threading.Thread(target=escutar, name="atalho_global", daemon=True)
    _estado["thread"].start()
    pronto.wait(5)
    return _estado["ativo"] or (not ao_apertar and any(_estado["ligados"].values()))


def ativo():
    """O Ctrl+Alt+Shift+V está ligado."""
    return _estado["ativo"]


def ligados():
    """{'Ctrl+Alt+Shift+V': True, 'Ctrl+Alt+Shift+D': False...}: quais atalhos o Windows deixou o app usar."""
    return dict(_estado["ligados"])


def encerrar():
    """Desliga os atalhos (o Windows libera as combinações para outros programas)."""
    if sys.platform == "win32" and _estado["thread_id"]:
        import ctypes
        ctypes.windll.user32.PostThreadMessageW(_estado["thread_id"], WM_QUIT, 0, 0)
    if _estado["thread"] is not None:
        _estado["thread"].join(timeout=3)
    _estado.update(thread=None, thread_id=None, ativo=False, ligados={})
