"""Segundo plano: o ícone ao lado do relógio do Windows. Com a opção ligada (o padrão desde a 4.17.0), fechar a janela no X deixa o app
trabalhando escondido, como a Steam ou o ExitLag: ele some da tela e da barra de tarefas, e o ícone tem Abrir e Sair. Abrir o app de novo
pelo atalho também traz a janela de volta. O pystray é opcional: sem ele, o app funciona como sempre (o X fecha)."""
import sys
import zlib

from .utils import na_ui, print_log
import modules.config_manager as config_mgr

MAX_MENSAGEM, MAX_TITULO = 240, 60  # O aviso do Windows não aceita mais que isso
LINHAS_DE_ESTADO = 5
_icone = None
_menu = {"estado": None, "motor": None, "linhas": [], "pausado": False}  # O que o menu mostra (lido de novo a cada atualizar_menu)
_escondido = False  # A janela está no ícone ao lado do relógio (o robô do post abre a janela dele minimizada)
_win32 = None


def disponivel():
    try:
        import pystray  # noqa: F401
        return True
    except Exception:  # ImportError ou arquivo bloqueado pelo Windows
        return False

def ligada():
    return bool(config_mgr.get_config().get("minimizar_para_bandeja")) and disponivel()

def ativa():
    """O ícone existe mesmo. Sem ele, esconder a janela deixaria o app sem caminho de volta."""
    return _icone is not None

def iniciar(titulo, caminho_icone, ao_abrir, ao_sair, extras=(), estado=None, motor=None):
    """Cria o ícone numa thread própria. Os cliques voltam para a thread da interface. Se der errado, o app segue com a janela normal.
    `extras`: [(texto, função)] entre Abrir e Sair, como 'Analisar a vaga copiada'. `estado`: função que devolve até 5 linhas sobre o motor
    (aparecem no alto do menu, sem clique). `motor`: {'pausado', 'pausar', 'retomar', 'verificar'}: as funções do controle do motor."""
    global _icone
    if _icone is not None or not ligada():
        return False
    import pystray
    from PIL import Image
    _menu.update(estado=estado, motor=motor)
    _ler_estado()
    itens = []
    if estado:
        itens += [pystray.MenuItem((lambda i: lambda *_: _linha(i))(i), None, enabled=False, visible=(lambda i: lambda *_: bool(_linha(i)))(i))
                  for i in range(LINHAS_DE_ESTADO)]
        itens.append(pystray.Menu.SEPARATOR)
    itens.append(pystray.MenuItem("Abrir o AutoCandidato", lambda *_: na_ui(ao_abrir), default=True))
    itens += [pystray.MenuItem(texto, (lambda funcao: lambda *_: na_ui(funcao))(funcao)) for texto, funcao in extras]
    if motor:
        itens += [pystray.MenuItem("🔄 Verificar o Gmail e os sites agora", lambda *_: na_ui(motor["verificar"])),
                  pystray.MenuItem("⏸ Pausar os envios do WhatsApp por 2 horas", lambda *_: na_ui(_controlar, motor["pausar"]),
                                   visible=lambda *_: not _menu["pausado"]),
                  pystray.MenuItem("▶ Retomar os envios do WhatsApp", lambda *_: na_ui(_controlar, motor["retomar"]), visible=lambda *_: _menu["pausado"])]
    if extras or motor:  # O Sair fica sozinho no fim: em 05/12/2026, quem ia sair clicou no Pausar, logo acima dele
        itens.append(pystray.Menu.SEPARATOR)
    itens.append(pystray.MenuItem("Sair (fechar de vez)", lambda *_: na_ui(ao_sair)))
    menu = pystray.Menu(*itens)
    try:
        icone = pystray.Icon("AutoCandidato", Image.open(caminho_icone), titulo, menu)
        icone.run_detached()
    except Exception as e:
        print_log(f"Não foi possível criar o ícone ao lado do relógio ({e.__class__.__name__}).")
        return False
    _icone = icone
    return True

def _linha(indice):
    linhas = _menu["linhas"]
    return linhas[indice] if indice < len(linhas) else ""

def _ler_estado():
    """Lê o estado do motor uma vez (o menu só copia daqui: ele é montado na thread do ícone, e o banco fica fora dela). True se mudou."""
    antes = (list(_menu["linhas"]), _menu["pausado"])
    try:
        _menu["linhas"] = list((_menu["estado"] or (lambda: []))())[:LINHAS_DE_ESTADO]
        _menu["pausado"] = bool(_menu["motor"] and _menu["motor"]["pausado"]())
    except Exception as e:  # O menu nunca derruba o app
        print_log(f"Não deu para ler o estado do app para o ícone ({e.__class__.__name__}).")
    return (_menu["linhas"], _menu["pausado"]) != antes

def atualizar_menu(forcar=False):
    """Lê o estado de novo e refaz o menu do ícone, só se algo mudou (a interface chama a cada 30 segundos e depois de Pausar ou Retomar):
    refazer o menu com ele aberto na tela o fecharia. True se o menu está em dia."""
    if _icone is None:
        return False
    if not _ler_estado() and not forcar:
        return True
    try:
        _icone.update_menu()
        return True
    except Exception:
        return False

def _controlar(funcao):
    try:
        funcao()
    finally:
        atualizar_menu(forcar=True)

def avisar(titulo, mensagem):
    """Aviso do Windows no canto da tela. Sem o ícone, não faz nada."""
    if _icone is None:
        return False
    try:
        _icone.notify(mensagem[:MAX_MENSAGEM], titulo[:MAX_TITULO])
        return True
    except Exception as e:
        print_log(f"Não foi possível mostrar o aviso do Windows ({e.__class__.__name__}).")
        return False

def encerrar():
    global _icone
    if _icone is not None:
        _icone.stop()
        _icone = None
    _menu.update(estado=None, motor=None, linhas=[], pausado=False)

def escondido():
    """True enquanto a janela do app está escondida no ícone ao lado do relógio."""
    return _escondido

def marcar_escondido(valor):
    global _escondido
    _escondido = bool(valor)


# --- Abrir o app de novo pelo atalho: a cópia que já está aberta mostra a janela, mesmo escondida no ícone ---
def _nome_do_sinal(pasta):
    return f"Local\\AutoCandidato_mostrar_{zlib.crc32(pasta.lower().encode())}"

def _api():
    """As funções do Windows usadas aqui, com os tipos certos (num objeto próprio, para não mexer no que os outros módulos usam)."""
    global _win32
    if _win32 is None:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateEventW.restype = ctypes.c_void_p
        kernel32.CreateEventW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_bool, ctypes.c_wchar_p)
        kernel32.OpenEventW.restype = ctypes.c_void_p
        kernel32.OpenEventW.argtypes = (ctypes.c_ulong, ctypes.c_bool, ctypes.c_wchar_p)
        kernel32.SetEvent.argtypes = (ctypes.c_void_p,)
        kernel32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
        kernel32.WaitForSingleObject.restype = ctypes.c_ulong
        kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.AllowSetForegroundWindow.argtypes = (ctypes.c_ulong,)
        _win32 = (kernel32, user32)
    return _win32

def criar_sinal(pasta):
    """Na cópia aberta: o sinal que uma nova cópia usa para pedir a janela. None fora do Windows ou se não der."""
    if sys.platform != "win32":
        return None
    try:
        return _api()[0].CreateEventW(None, False, False, _nome_do_sinal(pasta)) or None
    except Exception:  # Sem o sinal, abrir o app de novo só não traz a janela: nada para
        return None

def pediram_para_mostrar(sinal):
    """True (uma vez por pedido) se uma nova cópia do app pediu para mostrar a janela."""
    if not sinal:
        return False
    try:
        return _api()[0].WaitForSingleObject(sinal, 0) == 0  # Atendido, o sinal volta sozinho para 'sem pedido'
    except Exception:
        return False

def pedir_para_mostrar(pasta):
    """Na nova cópia: pede à cópia aberta que mostre a janela e deixa ela vir para a frente. True se a cópia aberta atende o pedido."""
    if sys.platform != "win32":
        return False
    try:
        kernel32, user32 = _api()
        user32.AllowSetForegroundWindow(0xFFFFFFFF)  # Qualquer processo: a cópia aberta pode passar para a frente das outras janelas
        sinal = kernel32.OpenEventW(0x0002, False, _nome_do_sinal(pasta))  # Só para avisar (EVENT_MODIFY_STATE)
        if not sinal:
            return False  # A cópia aberta é de uma versão sem o sinal
        kernel32.SetEvent(sinal)
        kernel32.CloseHandle(sinal)
        return True
    except Exception:
        return False
