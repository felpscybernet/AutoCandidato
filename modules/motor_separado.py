"""Motor em processo próprio (opção desligada: Configurações > Geral). A leitura do Gmail e dos sites roda num segundo processo do app, ligado à
janela por um cano (entrada e saída padrão): se ele travar ou cair, a janela continua de pé e abre outro no ciclo seguinte. Ele roda com prioridade
baixa, então não atrapalha o jogo que estiver aberto. O WhatsApp, o Chrome, o Telegram e a página do celular ficam na janela: o que o motor
decidiria mandar pelo WhatsApp fica agendado, e a janela libera no minuto seguinte.

Os pedidos e as respostas são dicionários em pickle (base64, uma linha cada). É seguro porque os dois lados são este mesmo programa e o cano é
anônimo: ninguém de fora escreve nele. Só a janela grava config.json, profiles.json, email_templates.json e blocked_emails.json."""
import base64
import os
import pickle
import queue
import re
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime

from .utils import print_log
import modules.config_manager as config_mgr

ARGUMENTO = "--motor"
SEM_COFRE = "--sem-cofre"  # Só os testes: o motor não lê o cofre de senhas do Windows
LIMITES_SEG = {"caixa": 30 * 60, "sites": 90 * 60}  # Quanto a janela espera por cada bloco antes de fechar o motor
LIMITE_PADRAO_SEG = 60 * 60
ESPERA_ABRIR_SEG = 120  # Abrir o programa de novo e carregar os módulos leva alguns segundos
FALHAS_PARA_DESISTIR = 2  # Duas quedas seguidas: o resto desta abertura do app volta ao jeito de sempre
SEM_JANELA, BAIXA_PRIORIDADE = 0x08000000, 0x00004000  # CREATE_NO_WINDOW e BELOW_NORMAL_PRIORITY_CLASS do Windows
HORA_NO_LOG = re.compile(r"^\[\d\d/\d\d \d\d:\d\d:\d\d\] ")

_trava = threading.Lock()  # Um pedido de cada vez: o ciclo de verificação já é um só
_estado = {"filho": None, "falhas": 0, "desistiu": False, "pedidos": 0, "ultimo": None}


def _codificar(mensagem):
    return base64.b64encode(pickle.dumps(mensagem, protocol=4)) + b"\n"

def _decodificar(linha):
    return pickle.loads(base64.b64decode(linha))


class MotorIndisponivel(Exception):
    """O motor não respondeu. comecou=False: o pedido nem chegou (quem pediu faz o trabalho na própria janela). comecou=True: ele pode ter feito
    parte do trabalho, então não se repete."""
    def __init__(self, motivo, comecou):
        super().__init__(motivo)
        self.comecou = comecou


# --- O lado da janela ---
def opcao_ligada():
    return bool(config_mgr.get_config().get("motor_em_processo_proprio"))

def ligado():
    """Os blocos do ciclo vão para o motor? Só com a opção ligada, no Windows e enquanto o motor não desistiu nesta abertura do app."""
    return opcao_ligada() and sys.platform == "win32" and not _estado["desistiu"]

def resumo():
    """Uma frase para o diagnóstico e para o menu do ícone ao lado do relógio."""
    if not opcao_ligada():
        return "desligado"
    if _estado["desistiu"]:
        return f"caiu {FALHAS_PARA_DESISTIR} vezes seguidas: nesta abertura do app a verificação roda na janela"
    filho = _estado["filho"]
    if filho and filho.proc.poll() is None:
        return f"ligado (processo {filho.proc.pid})"
    return "ligado (abre no próximo ciclo)"

def comando_do_motor(pasta):
    """Como abrir o motor: no executável gerado, o próprio .exe; no código, o Python com janela de console (escondida pela opção do Windows),
    porque o pythonw não tem entrada e saída padrão."""
    if getattr(sys, "frozen", False):
        return [sys.executable, ARGUMENTO, pasta]
    python = sys.executable
    console = os.path.join(os.path.dirname(python), "python.exe")
    if os.path.basename(python).lower() == "pythonw.exe" and os.path.exists(console):
        python = console
    codigo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [python, os.path.join(codigo, "main_app.py"), ARGUMENTO, pasta]

class _Filho:
    """Um motor aberto: o processo, o que ele já respondeu e se já ficou pronto. Uma thread lê o que ele escreve."""
    def __init__(self, proc):
        self.proc = proc
        self.respostas = queue.Queue()  # None = o motor fechou
        self.pronto = threading.Event()
        self.abriu = False
        self.erro = ""
        threading.Thread(target=self._ler, daemon=True).start()

    def mandar(self, mensagem):
        self.proc.stdin.write(_codificar(mensagem))
        self.proc.stdin.flush()

    def _ler(self):
        try:
            for linha in self.proc.stdout:
                try:
                    mensagem = _decodificar(linha)
                except Exception:
                    continue
                if "log" in mensagem:
                    _repassar_log(mensagem["log"])
                elif "aviso" in mensagem:
                    _repassar_aviso(*mensagem["aviso"])
                elif "pronto" in mensagem:
                    self.abriu, self.erro = bool(mensagem["pronto"]), mensagem.get("erro", "")
                    self.pronto.set()
                else:
                    self.respostas.put(mensagem)
        except (OSError, ValueError):
            pass  # Cano fechado
        finally:
            self.pronto.set()
            self.respostas.put(None)

def _repassar_log(linha):
    """O que o motor escreveu entra no log do app, marcado."""
    print_log("[motor] " + HORA_NO_LOG.sub("", linha))

def _repassar_aviso(titulo, mensagem):
    """O aviso do canto da tela é da janela (o ícone ao lado do relógio mora lá)."""
    try:
        import modules.bandeja as bandeja  # Import local: o ícone só existe na janela
        bandeja.avisar(titulo, mensagem)
    except Exception as erro:
        print_log(f"Motor: não deu para mostrar o aviso ({erro.__class__.__name__}).")

def _matar(proc):
    """Fecha o motor e o que ele abriu (no código, o Python do ambiente virtual vem com um processo intermediário)."""
    if proc.poll() is None:
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10, creationflags=SEM_JANELA)
        except Exception:
            pass
        try:
            proc.kill()
        except OSError:
            pass
    for ponta in (proc.stdin, proc.stdout):
        try:
            ponta.close()
        except Exception:
            pass

def _fechar(filho):
    if _estado["filho"] is filho:
        _estado["filho"] = None
    _matar(filho.proc)

def _falhou():
    _estado["falhas"] += 1
    if _estado["falhas"] >= FALHAS_PARA_DESISTIR and not _estado["desistiu"]:
        _estado["desistiu"] = True
        print_log(f"Motor em processo próprio: caiu {FALHAS_PARA_DESISTIR} vezes seguidas. O resto desta abertura do app roda tudo na janela, como sempre foi.")

def _abrir():
    filho = _estado["filho"]
    if filho and filho.proc.poll() is None:
        return filho
    pasta = os.getcwd()
    opcoes = {"creationflags": SEM_JANELA | BAIXA_PRIORIDADE} if sys.platform == "win32" else {}
    try:
        proc = subprocess.Popen(comando_do_motor(pasta), cwd=pasta, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                close_fds=True, **opcoes)
    except OSError as erro:
        _falhou()
        raise MotorIndisponivel(f"não deu para abrir o motor ({erro})", comecou=False)
    filho = _Filho(proc)
    _estado["filho"] = filho
    if not filho.pronto.wait(ESPERA_ABRIR_SEG) or not filho.abriu:
        motivo = filho.erro or "ele não ficou pronto a tempo"
        _fechar(filho)
        _falhou()
        raise MotorIndisponivel(f"o motor não abriu ({motivo})", comecou=False)
    print_log(f"Motor em processo próprio aberto (processo {proc.pid}).")
    return filho

def pedir(bloco, **argumentos):
    """Manda um bloco do ciclo para o motor e espera a resposta (o que o bloco devolve). Levanta MotorIndisponivel se não deu."""
    with _trava:
        filho = _abrir()
        _estado["pedidos"] += 1
        numero = _estado["pedidos"]
        try:
            filho.mandar({"id": numero, "bloco": bloco, "args": argumentos})
        except OSError as erro:
            _fechar(filho)
            _falhou()
            raise MotorIndisponivel(f"o motor não recebeu o pedido ({erro.__class__.__name__})", comecou=False)
        limite = LIMITES_SEG.get(bloco, LIMITE_PADRAO_SEG)
        fim = time.monotonic() + limite
        while True:
            try:
                resposta = filho.respostas.get(timeout=max(1.0, fim - time.monotonic()))
            except queue.Empty:
                _fechar(filho)
                raise MotorIndisponivel(f"o motor passou de {limite // 60} minutos no bloco '{bloco}' e foi fechado", comecou=True)
            if resposta is None:
                _fechar(filho)
                _falhou()
                raise MotorIndisponivel(f"o motor fechou no meio do bloco '{bloco}'", comecou=True)
            if resposta.get("id") == numero:
                break
        _estado["falhas"] = 0
        _estado["ultimo"] = datetime.now()
    if not resposta["ok"]:
        raise MotorIndisponivel(f"erro no bloco '{bloco}': {resposta['erro']}", comecou=True)
    return resposta["valor"]

def encerrar():
    """Sair pelo ícone: o motor fecha junto (sobrando um processo do app aberto, 'Atualizar agora' ficaria esperando)."""
    filho, _estado["filho"] = _estado["filho"], None
    if not filho:
        return
    try:
        filho.mandar({"op": "sair"})
    except Exception:
        pass
    try:
        filho.proc.wait(1.5)
    except subprocess.TimeoutExpired:
        _matar(filho.proc)


# --- O lado do motor ---
class _Canal:
    """A saída do motor para a janela, protegida para várias threads escreverem sem misturar as linhas."""
    def __init__(self, saida):
        self._saida = saida
        self._trava = threading.Lock()

    def enviar(self, mensagem):
        dados = _codificar(mensagem)  # Se não dá para serializar, falha aqui, antes de escrever qualquer coisa
        with self._trava:
            self._saida.write(dados)
            self._saida.flush()

class _SaidaDeLog:
    """No lugar do sys.stdout do motor: cada linha impressa vai para a janela, que a põe no log dela."""
    encoding = "utf-8"

    def __init__(self, canal):
        self._canal, self._resto, self._trava = canal, "", threading.Lock()

    def write(self, texto):
        with self._trava:
            self._resto += texto
            *linhas, self._resto = self._resto.split("\n")
        for linha in linhas:
            if linha.strip():
                try:
                    self._canal.enviar({"log": linha})
                except Exception:
                    pass  # A janela se foi: quem acaba com o motor é a leitura da entrada
        return len(texto)

    def flush(self):
        pass

    def isatty(self):
        return False

def _simples(valor):
    """A linha do banco (sqlite3.Row) não vai no cano: vira dicionário, também dentro de listas e dicionários."""
    if isinstance(valor, sqlite3.Row):
        return {chave: valor[chave] for chave in valor.keys()}
    if isinstance(valor, dict):
        return {chave: _simples(item) for chave, item in valor.items()}
    if isinstance(valor, (list, tuple)):
        return type(valor)(_simples(item) for item in valor)
    return valor

def _atender(pedido, blocos, antes=None):
    identificador = pedido.get("id")
    try:
        if antes:
            antes()
        return {"id": identificador, "ok": True, "valor": _simples(blocos[pedido["bloco"]](**(pedido.get("args") or {})))}
    except Exception as erro:
        return {"id": identificador, "ok": False, "erro": f"{erro.__class__.__name__}: {erro}"}

def servir(entrada, canal, blocos, antes=None, ao_acabar=None):
    """O laço do motor: uma resposta por pedido, na ordem. Acaba quando a janela manda 'sair' ou fecha a entrada (ao_acabar roda na hora, mesmo
    com um bloco no meio: sem janela, o motor não fica trabalhando sozinho)."""
    pedidos = queue.Queue()

    def ler():
        for linha in entrada:
            pedidos.put(linha)
        pedidos.put(None)
        if ao_acabar:
            ao_acabar()
    threading.Thread(target=ler, daemon=True).start()
    canal.enviar({"pronto": True, "pid": os.getpid()})
    while True:
        linha = pedidos.get()
        if linha is None:
            return
        try:
            pedido = _decodificar(linha)
        except Exception:
            continue
        if pedido.get("op") == "sair":
            return
        resposta = _atender(pedido, blocos, antes)
        try:
            canal.enviar(resposta)
        except OSError:
            return  # A janela se foi
        except Exception as erro:  # O que o bloco devolveu não cabe no cano
            try:
                canal.enviar({"id": resposta["id"], "ok": False, "erro": f"resposta que não cabe no cano: {erro.__class__.__name__}: {erro}"})
            except OSError:
                return

def _deixar_para_a_janela(envio):
    """No motor nada abre o WhatsApp: o envio que sairia agora fica agendado para este instante e a janela, que cuida do WhatsApp, o libera
    no minuto seguinte."""
    if not envio.ao_adiar:
        raise RuntimeError("o WhatsApp só abre na janela do app")
    envio.ao_adiar("o WhatsApp é aberto pela janela do app", datetime.now())

def _sem_janelas_de_aviso():
    """Nenhuma caixa de diálogo no motor (ninguém a veria e ela seguraria o trabalho): o texto vai para o log e a resposta é a mais prudente."""
    from tkinter import messagebox
    padroes = {"showinfo": "ok", "showwarning": "ok", "showerror": "ok", "askyesno": False, "askokcancel": False, "askretrycancel": False,
               "askquestion": "no", "askyesnocancel": None}
    for nome, resposta in padroes.items():
        def falso(titulo=None, mensagem=None, *_, _nome=nome, _resposta=resposta, **__):
            print_log(f"Aviso que o motor não mostra ({_nome}): {titulo}: {mensagem}")
            return _resposta
        setattr(messagebox, nome, falso)

def _guardar_so_na_janela():
    """O motor lê os arquivos de configuração, mas nunca os grava: a janela é a dona deles."""
    import modules.email_manager as email_mgr
    import modules.profile_manager as profile_mgr
    nada = lambda *_, **__: True
    config_mgr.salvar_json_para_arquivo = email_mgr.salvar_json_para_arquivo = profile_mgr.salvar_json_para_arquivo = nada

_arquivos_lidos = {"assinatura": None}

def _recarregar():
    """Antes de cada bloco: se a janela gravou configurações, perfis, modelos ou e-mails bloqueados, o motor lê de novo."""
    import modules.email_manager as email_mgr
    import modules.profile_manager as profile_mgr
    import modules.utils as utils
    arquivos = (config_mgr.CONFIG_FILE, profile_mgr.PROFILES_FILE, email_mgr.EMAIL_TEMPLATES_FILE, email_mgr.BLOCKED_EMAILS_FILE)
    assinatura = tuple(os.path.getmtime(a) if os.path.exists(a) else None for a in arquivos)
    if assinatura != _arquivos_lidos["assinatura"]:
        config_mgr.carregar_configuracoes()
        profile_mgr.carregar_perfis(config_mgr.get_config)
        email_mgr.carregar_modelos_email()
        email_mgr.carregar_emails_bloqueados()
        _arquivos_lidos["assinatura"] = assinatura
    utils._log_pendente.clear()  # O log da tela não existe aqui: sem isso a lista só cresceria

def _blocos():
    import modules.automacoes as automacoes
    return {**automacoes.BLOCOS, "ping": lambda: {"pid": os.getpid(), "pasta": os.getcwd(), "cofre": config_mgr._cofre() is not None}}

def _preparar(canal, sem_cofre=False):
    """Carrega o que o motor usa (o mesmo que a janela carrega ao abrir) e tira dele o que só a janela faz."""
    import modules.bandeja as bandeja
    import modules.candidaturas as cand_db
    import modules.profile_manager as profile_mgr
    import modules.whatsapp_automation as wpp
    if sem_cofre:
        profile_mgr.keyring = None
    _guardar_so_na_janela()
    _sem_janelas_de_aviso()
    wpp.enfileirar_envio = _deixar_para_a_janela
    bandeja.avisar = lambda titulo, mensagem: canal.enviar({"aviso": (titulo, mensagem)}) or True
    cand_db.inicializar(cand_db.DB_FILE)
    _arquivos_lidos["assinatura"] = None
    _recarregar()  # Configurações, perfis, modelos e e-mails bloqueados, como a janela os carrega ao abrir
    return _blocos()

def _canos():
    """A entrada e a saída padrão em binário. No executável sem janela do Windows o Python pode deixar sys.stdin e sys.stdout vazios: aí os canos
    vêm direto do sistema (a janela os passou ao abrir o motor)."""
    if sys.stdin is not None and sys.stdout is not None:
        return sys.stdin.buffer, sys.stdout.buffer
    import ctypes
    import msvcrt
    ctypes.windll.kernel32.GetStdHandle.restype = ctypes.c_void_p

    def abrir(numero, modo, bandeira):
        handle = ctypes.windll.kernel32.GetStdHandle(numero)
        if not handle or handle == ctypes.c_void_p(-1).value:
            raise OSError("o motor não recebeu a entrada e a saída padrão")
        return os.fdopen(msvcrt.open_osfhandle(handle, bandeira), modo)
    return abrir(-10, "rb", os.O_RDONLY), abrir(-11, "wb", 0)

def principal(argv=None):
    """Ponto de entrada de 'main_app.py --motor <pasta de dados>': o motor de verdade, com o cano nas mãos. Nunca volta (fecha o processo)."""
    argv = list(sys.argv if argv is None else argv)
    indice = argv.index(ARGUMENTO)
    pasta = argv[indice + 1] if len(argv) > indice + 1 and not argv[indice + 1].startswith("--") else os.getcwd()
    entrada, saida = _canos()
    canal = _Canal(saida)
    sys.stdout = sys.stderr = _SaidaDeLog(canal)
    codigo = 0
    try:
        os.chdir(pasta)
        blocos = _preparar(canal, sem_cofre=SEM_COFRE in argv)
    except Exception as erro:  # Sem os dados não há o que fazer: a janela vê o motivo e cuida do ciclo sozinha
        canal.enviar({"pronto": False, "erro": f"{erro.__class__.__name__}: {erro}"})
        codigo = 1
    else:
        servir(entrada, canal, blocos, antes=_recarregar, ao_acabar=lambda: os._exit(0))
    os._exit(codigo)
