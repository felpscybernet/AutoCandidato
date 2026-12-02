"""Guardião: um processo pequeno, separado da janela, que abre o AutoCandidato de novo se ele fechar de repente (um erro que derrubou o
programa, falta de memória, o Windows fechando um programa travado). É a parte 'motor separado da janela' das sugestões de 05/11/2026 que
mais protege a sua busca: com o app no ícone ao lado do relógio (4.17.0), fechar a janela já não para nada; com o guardião, nem uma queda.

Como funciona: o app abre o guardião ao começar e anota quando fecha por vontade sua (Sair no ícone). O guardião só espera o app terminar.
Se ele terminou sem essa anotação e com erro, o guardião espera 15 segundos e abre o app de novo, escondido no ícone ao lado do relógio
(o app avisa que foi reaberto). Ele não reabre: quando você fechou o app, quando o Windows está desligando, quando você já abriu o app de
novo, nem mais de 3 vezes na mesma hora (um erro que derruba o app logo ao abrir não vira um abre-e-fecha sem fim). Só um guardião por pasta
do app; ele usa só a biblioteca padrão do Python e não lê nem grava nada além do arquivo guardiao.json e de uma linha no autocandidato.log.
Só o Windows tem isso.

Uso (o app faz sozinho): pythonw modules/guardiao.py --pid <número do app> --pasta <pasta do app>"""
import json
import os
import subprocess
import sys
import time
import zlib
from datetime import datetime

ARQUIVO = "guardiao.json"  # {"saida_normal_em": segundos, "reinicios": [segundos, ...]}
REINICIOS_POR_HORA = 3
ESPERA_ANTES_DE_REABRIR_SEG = 15
ESPERA_PELO_OUTRO_GUARDIAO_SEG = 180  # Ao reabrir o app à mão logo depois de fechar, o guardião anterior ainda está terminando
ESPERA_PELO_DESLIGAMENTO_SEG = 300  # O Windows pode desistir de desligar (um programa pediu para esperar): em 10/11/2026, às 11h10
REABRIR, VOCE_FECHOU, SEM_ERRO, DESLIGANDO, JA_ABERTO, VEZES_DEMAIS, SEM_PROCESSO = "reabrir", "você fechou o app", "o app terminou sem erro", \
    "o Windows está desligando", "o app já está aberto de novo", "vezes demais", "não deu para acompanhar o app"
SYNCHRONIZE, PROCESS_QUERY_LIMITED_INFORMATION, INFINITE, SM_SHUTTINGDOWN, ERROR_ALREADY_EXISTS = 0x00100000, 0x1000, 0xFFFFFFFF, 0x2000, 183
DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP = 0x00000008, 0x00000200


# --- O que decidir quando o app terminou ---
def decidir(codigo_saida, estado, desde, agora, desligando=False, ja_aberto=False):
    """REABRIR ou o motivo de não reabrir. `desde`: quando o guardião começou a esperar este app (a anotação de saída tem de ser depois)."""
    if desligando:
        return DESLIGANDO
    if (estado.get("saida_normal_em") or 0) >= desde:
        return VOCE_FECHOU
    if codigo_saida is None:  # O app já tinha terminado quando o guardião foi olhar (ou o Windows não deixou): na dúvida, não reabre
        return SEM_PROCESSO
    if codigo_saida == 0:
        return SEM_ERRO
    if ja_aberto:
        return JA_ABERTO
    if len(reinicios_recentes(estado, agora)) >= REINICIOS_POR_HORA:
        return VEZES_DEMAIS
    return REABRIR

def esperar_o_desligamento(desligando, dormir, limite=ESPERA_PELO_DESLIGAMENTO_SEG, passo=5):
    """True se o Windows desistiu de desligar dentro do limite (e o guardião continua vivo); False se continuou desligando."""
    esperado = 0
    while esperado < limite:
        dormir(passo)
        esperado += passo
        if not desligando():
            return True
    return False

def reinicios_recentes(estado, agora):
    return [momento for momento in estado.get("reinicios") or [] if agora - momento < 3600]


# --- O arquivo de estado (na pasta do app) ---
def ler_estado(pasta):
    try:
        with open(os.path.join(pasta, ARQUIVO), encoding="utf-8") as f:
            estado = json.load(f)
        return estado if isinstance(estado, dict) else {}
    except (OSError, ValueError):
        return {}

def _gravar_estado(pasta, estado):
    caminho = os.path.join(pasta, ARQUIVO)
    temporario = caminho + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(estado, f)
    os.replace(temporario, caminho)

def marcar_saida_normal(pasta, agora=None):
    """O app chama ao fechar por vontade sua: o guardião não reabre."""
    try:
        estado = ler_estado(pasta)
        estado["saida_normal_em"] = time.time() if agora is None else agora
        _gravar_estado(pasta, estado)
    except OSError:
        pass  # Sem a anotação, o pior caso é o app reabrir uma vez no ícone

def anotar_reinicio(pasta, agora=None):
    agora = time.time() if agora is None else agora
    estado = ler_estado(pasta)
    estado["reinicios"] = reinicios_recentes(estado, agora) + [agora]
    _gravar_estado(pasta, estado)


# --- O Windows ---
def _kernel32():
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong)
    kernel32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    kernel32.WaitForSingleObject.restype = ctypes.c_ulong
    kernel32.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
    kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
    kernel32.OpenMutexW.restype = ctypes.c_void_p
    kernel32.OpenMutexW.argtypes = (ctypes.c_ulong, ctypes.c_bool, ctypes.c_wchar_p)
    return ctypes, kernel32

def esperar_terminar(pid):
    """Espera o processo terminar e devolve o código de saída; None se ele já não existia (ou não deu para olhar)."""
    ctypes, kernel32 = _kernel32()
    processo = kernel32.OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not processo:
        return None
    try:
        kernel32.WaitForSingleObject(processo, INFINITE)
        codigo = ctypes.c_ulong()
        return codigo.value if kernel32.GetExitCodeProcess(processo, ctypes.byref(codigo)) else None
    finally:
        kernel32.CloseHandle(processo)

def windows_desligando():
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetSystemMetrics(SM_SHUTTINGDOWN))
    except Exception:
        return False

def nome_da_trava_do_app(pasta):
    """A mesma trava que o app usa para não abrir duas cópias (main_app._ja_esta_aberto)."""
    return f"Local\\AutoCandidato_{zlib.crc32(pasta.lower().encode())}"

def app_aberto(pasta):
    """Alguém (você) já abriu o app de novo nesta pasta."""
    _, kernel32 = _kernel32()
    trava = kernel32.OpenMutexW(SYNCHRONIZE, False, nome_da_trava_do_app(pasta))
    if trava:
        kernel32.CloseHandle(trava)
        return True
    return False

def _so_um_guardiao(pasta, espera):
    """A trava deste guardião (None se outro guardião continuou com a pasta por `espera` segundos)."""
    ctypes, kernel32 = _kernel32()
    nome = f"Local\\AutoCandidato_guardiao_{zlib.crc32(pasta.lower().encode())}"
    limite = time.monotonic() + espera
    while True:
        trava = kernel32.CreateMutexW(None, False, nome)
        if trava and ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
            return trava
        if trava:
            kernel32.CloseHandle(trava)
        if time.monotonic() > limite:
            return None
        time.sleep(5)

def comando_para_reabrir(pasta):
    """Abre o app de novo, escondido no ícone, avisando que foi reaberto e sem abrir outro guardião (este continua cuidando)."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--reaberto", "--com-guardiao"]
    return [sys.executable, os.path.join(pasta, "main_app.py"), "--reaberto", "--com-guardiao"]

def abrir(comando, pasta):
    """Abre o programa sem janela de terminal, solto deste processo. Devolve o número dele."""
    opcoes = {"creationflags": DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {}
    return subprocess.Popen(comando, cwd=pasta, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **opcoes).pid

def anotar_no_log(pasta, texto):
    try:
        with open(os.path.join(pasta, "autocandidato.log"), "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%d/%m %H:%M:%S}] Guardião: {texto}\n")
    except OSError:
        pass


# --- O guardião ---
def guardar(pid, pasta, comando=None, espera=ESPERA_ANTES_DE_REABRIR_SEG, esperar=esperar_terminar, desligando=windows_desligando,
            aberto=app_aberto, abrir_app=abrir, dormir=time.sleep, relogio=time.time):
    """Cuida do app até ele fechar por vontade sua (ou até não dar mais para reabrir). Devolve quantas vezes reabriu."""
    reaberturas = 0
    while True:
        desde = relogio()
        codigo = esperar(pid)
        decisao = decidir(codigo, ler_estado(pasta), desde, relogio(), desligando())
        if decisao == DESLIGANDO and esperar_o_desligamento(desligando, dormir):
            # O Windows desistiu de desligar, mas o app já tinha fechado no caminho (sem ser pelo seu Sair): conta como queda, mesmo que o
            # app tenha saído sem erro (o Windows pediu para ele fechar)
            codigo = codigo if codigo not in (0, None) else 1
            decisao = decidir(codigo, ler_estado(pasta), desde, relogio(), False)
            if decisao == REABRIR:
                anotar_no_log(pasta, "o Windows desistiu de desligar, e o app tinha fechado no caminho.")
        if decisao == REABRIR:
            anotar_no_log(pasta, f"o app fechou de repente (código {codigo}). Abro de novo em {espera} s, no ícone ao lado do relógio.")
            dormir(espera)
            decisao = decidir(codigo, ler_estado(pasta), desde, relogio(), desligando(), aberto(pasta))  # Confere de novo depois da espera
        if decisao != REABRIR:
            if decisao == VEZES_DEMAIS:
                anotar_no_log(pasta, f"o app fechou de repente de novo (código {codigo}). Já reabri {REINICIOS_POR_HORA} vezes na última hora: "
                                     "fica fechado até você abrir.")
            elif decisao == JA_ABERTO:
                anotar_no_log(pasta, "o app fechou de repente, mas você já abriu de novo.")
            elif decisao != VOCE_FECHOU:  # Em 22/11/2026 o app fechou num desligamento cancelado sem deixar rastro de por que não reabriu
                anotar_no_log(pasta, f"o app terminou (código {codigo}) e não reabro: {decisao}.")
            return reaberturas
        anotar_reinicio(pasta, relogio())
        pid = abrir_app(comando or comando_para_reabrir(pasta), pasta)
        reaberturas += 1

def _argumentos(argv):
    pid, pasta, comando, espera = None, None, None, ESPERA_ANTES_DE_REABRIR_SEG
    i = 0
    while i < len(argv):
        nome = argv[i]
        valor = argv[i + 1] if i + 1 < len(argv) else ""
        if nome == "--pid":
            pid = int(valor)
        elif nome == "--pasta":
            pasta = valor
        elif nome == "--comando-json":  # Só nos testes: o que abrir no lugar do app
            comando = json.loads(valor)
        elif nome == "--espera":
            espera = float(valor)
        else:
            i += 1
            continue
        i += 2
    return pid, pasta, comando, espera

def main(argv=None):
    pid, pasta, comando, espera = _argumentos(sys.argv[1:] if argv is None else argv)
    if sys.platform != "win32" or not pid or not pasta:
        return 0
    trava = _so_um_guardiao(pasta, ESPERA_PELO_OUTRO_GUARDIAO_SEG)
    if trava is None:
        return 0  # Outro guardião já cuida desta pasta
    guardar(pid, pasta, comando, espera)
    return 0


if __name__ == "__main__":
    sys.exit(main())
