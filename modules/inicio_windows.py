"""Abrir junto com o Windows: um atalho na pasta Inicializar do usuário, sem pedir permissão de administrador.
É o próprio atalho que diz se a opção está ligada: apagá-lo pelo Windows tem o mesmo efeito de desligar a chave no app."""
import getpass
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from xml.sax.saxutils import escape

NOME_DO_ATALHO = "AutoCandidato.lnk"
ARGUMENTO_MINIMIZADO = "--minimizado"  # Ao ligar o PC, o app abre na barra de tarefas, sem ficar na frente do que você abriu


def caminho_do_atalho():
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup", NOME_DO_ATALHO)

def ligado():
    return os.path.isfile(caminho_do_atalho())

def _destino(pasta_do_app):
    """(programa, argumentos) do atalho. No executável gerado, o próprio .exe; no código, o pythonw da pasta do app, que não abre terminal."""
    if getattr(sys, "frozen", False):
        return sys.executable, ARGUMENTO_MINIMIZADO
    return os.path.join(os.path.dirname(sys.executable), "pythonw.exe"), f'"{os.path.join(pasta_do_app, "main_app.py")}" {ARGUMENTO_MINIMIZADO}'

def _texto_powershell(valor):
    return "'" + valor.replace("'", "''") + "'"

def ligar(pasta_do_app):
    """Cria o atalho. Levanta OSError ou subprocess.SubprocessError se o Windows não deixar."""
    programa, argumentos = _destino(pasta_do_app)
    campos = {"TargetPath": programa, "Arguments": argumentos, "WorkingDirectory": pasta_do_app, "Description": "AutoCandidato",
              "IconLocation": os.path.join(pasta_do_app, "assets", "autocandidato.ico") + ",0"}
    comando = (f"$atalho = (New-Object -ComObject WScript.Shell).CreateShortcut({_texto_powershell(caminho_do_atalho())}); "
               + "".join(f"$atalho.{campo} = {_texto_powershell(valor)}; " for campo, valor in campos.items()) + "$atalho.Save()")
    os.makedirs(os.path.dirname(caminho_do_atalho()), exist_ok=True)
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", comando], check=True, timeout=30, capture_output=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

def desligar():
    if ligado():
        os.remove(caminho_do_atalho())


# --- O Windows desistiu de desligar: abre o app de novo ---
# Ao reiniciar, o Windows fecha os programas; se outro programa segura o desligamento e o Windows desiste (evento 1073 do User32), o PC
# continua ligado e o app fica fechado. Em 22/11/2026 foram 12 horas sem ler vaga. Uma tarefa do Agendador, disparada por esse evento,
# abre o app no ícone. Não precisa de administrador. Se você tinha saído pelo ícone antes, o app aberto por ela fecha calado (5.0.25).
NOME_DA_TAREFA = "AutoCandidato - reabrir se o Windows desistir de desligar"
ARGUMENTO_REABERTO = "--reaberto"  # O mesmo de motor.ARGUMENTO_REABERTO: abre escondido e, se já estiver aberto, a cópia nova fecha calada
_SEM_JANELA = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}

# Em 23/11/2026 o app abriu junto com o Windows e sumiu 16 segundos depois, com o guardião, sem erro: ficou quase 2 horas fechado. Esta
# segunda tarefa roda alguns minutos depois de você entrar no Windows e abre o app se ele não estiver aberto.
NOME_DA_TAREFA_DE_ENTRAR = "AutoCandidato - conferir se abriu depois de entrar no Windows"
ARGUMENTO_DEPOIS_DE_ENTRAR = "--depois-de-entrar"  # O mesmo de motor.ARGUMENTO_DEPOIS_DE_ENTRAR
MINUTOS_DEPOIS_DE_ENTRAR = 5

# Em 05/12/2026 alguma coisa fechou dezenas de programas e serviços de uma vez, o app e o guardião juntos, e o app ficou a madrugada fechado:
# as duas tarefas acima só rodam num evento. Esta terceira roda o guardião de 30 em 30 minutos, só para conferir (sem janela, em menos de um
# segundo): ele abre o app se ele sumiu sem o seu Sair (guardiao.conferir). Existe com as mesmas duas opções da tarefa de entrar.
NOME_DA_TAREFA_DE_CONFERIR = "AutoCandidato - conferir de tempos em tempos se o app está aberto"
ARGUMENTO_CONFERIR = "--conferir"  # O mesmo de guardiao.ARGUMENTO_CONFERIR
MINUTOS_ENTRE_CONFERENCIAS = 30


def _destino_reaberto(pasta_do_app):
    programa, argumentos = _destino(pasta_do_app)
    return programa, argumentos.replace(ARGUMENTO_MINIMIZADO, ARGUMENTO_REABERTO)

def _destino_depois_de_entrar(pasta_do_app):
    programa, argumentos = _destino(pasta_do_app)
    return programa, argumentos.replace(ARGUMENTO_MINIMIZADO, ARGUMENTO_DEPOIS_DE_ENTRAR)

def _destino_conferir(pasta_do_app):
    """(programa, argumentos) da conferência: o guardião (no .exe gerado, o próprio .exe com --guardiao)."""
    programa, _ = _destino(pasta_do_app)
    if getattr(sys, "frozen", False):
        return programa, f'--guardiao {ARGUMENTO_CONFERIR} --pasta "{pasta_do_app}"'
    return programa, f'"{os.path.join(pasta_do_app, "modules", "guardiao.py")}" {ARGUMENTO_CONFERIR} --pasta "{pasta_do_app}"'

def _usuario():
    """DOMÍNIO\\usuário de quem está usando o Windows: sem administrador, a tarefa de entrada só pode ser para você mesmo."""
    dominio = os.environ.get("USERDOMAIN", "")
    return f"{dominio}\\{getpass.getuser()}" if dominio else getpass.getuser()

def xml_da_tarefa(programa, argumentos, pasta_do_app):
    """O XML da tarefa: evento 1073 do User32 no log Sistema, espera 1 minuto (o Windows termina de desistir) e abre o app."""
    filtro = ("<QueryList><Query Id=\"0\" Path=\"System\"><Select Path=\"System\">"
              "*[System[Provider[@Name='User32'] and EventID=1073]]</Select></Query></QueryList>")
    return _xml("AutoCandidato: abre o app de novo quando o Windows desiste de desligar ou reiniciar.",
                f"<EventTrigger><Enabled>true</Enabled><Subscription>{escape(filtro)}</Subscription><Delay>PT1M</Delay></EventTrigger>",
                "", programa, argumentos, pasta_do_app)

def xml_da_tarefa_de_entrar(programa, argumentos, pasta_do_app, usuario):
    """O XML da tarefa de entrada: alguns minutos depois de `usuario` entrar no Windows, abre o app (se já estiver aberto, nada muda)."""
    quem = f"<UserId>{escape(usuario)}</UserId>"
    return _xml("AutoCandidato: confere se o app abriu depois que você entra no Windows e, se não, abre no ícone ao lado do relógio.",
                f"<LogonTrigger><Enabled>true</Enabled>{quem}<Delay>PT{MINUTOS_DEPOIS_DE_ENTRAR}M</Delay></LogonTrigger>",
                quem, programa, argumentos, pasta_do_app)

def xml_da_tarefa_de_conferir(programa, argumentos, pasta_do_app, comeco=None):
    """O XML da conferência: começa agora e repete de MINUTOS_ENTRE_CONFERENCIAS em MINUTOS_ENTRE_CONFERENCIAS minutos, sem fim, enquanto
    você estiver no Windows."""
    return _xml("AutoCandidato: de tempos em tempos, confere se o app está aberto e, se ele fechou sem você sair pelo ícone, abre de novo.",
                f"<TimeTrigger><Repetition><Interval>PT{MINUTOS_ENTRE_CONFERENCIAS}M</Interval></Repetition>"
                f"<StartBoundary>{comeco or datetime.now():%Y-%m-%dT%H:%M:%S}</StartBoundary><Enabled>true</Enabled></TimeTrigger>",
                "", programa, argumentos, pasta_do_app)

def _xml(descricao, gatilho, quem, programa, argumentos, pasta_do_app):
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>{escape(descricao)}</Description></RegistrationInfo>
  <Triggers>{gatilho}</Triggers>
  <Principals><Principal id="Author">{quem}<LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(programa)}</Command><Arguments>{escape(argumentos)}</Arguments><WorkingDirectory>{escape(pasta_do_app)}</WorkingDirectory></Exec></Actions>
</Task>
"""

def tarefa_existe(nome=NOME_DA_TAREFA):
    return subprocess.run(["schtasks", "/Query", "/TN", nome], capture_output=True, timeout=30, **_SEM_JANELA).returncode == 0

def ajustar_tarefa_de_reabrir(pasta_do_app, querer):
    """Cria a tarefa se `querer` e ela não existe; apaga se não `querer` e ela existe. True se mudou algo.
    shortcut: não confere se a tarefa aponta para esta pasta; se a pasta do app mudar, desligue e ligue a opção."""
    return _ajustar(NOME_DA_TAREFA, querer, lambda: xml_da_tarefa(*_destino_reaberto(pasta_do_app), pasta_do_app))

def ajustar_tarefa_de_entrar(pasta_do_app, querer):
    """O mesmo para a tarefa que confere o app alguns minutos depois de você entrar no Windows."""
    return _ajustar(NOME_DA_TAREFA_DE_ENTRAR, querer,
                    lambda: xml_da_tarefa_de_entrar(*_destino_depois_de_entrar(pasta_do_app), pasta_do_app, _usuario()))

def ajustar_tarefa_de_conferir(pasta_do_app, querer):
    """O mesmo para a tarefa que confere de tempos em tempos se o app está aberto."""
    return _ajustar(NOME_DA_TAREFA_DE_CONFERIR, querer, lambda: xml_da_tarefa_de_conferir(*_destino_conferir(pasta_do_app), pasta_do_app))

def _ajustar(nome, querer, fazer_xml):
    if tarefa_existe(nome) == bool(querer):
        return False
    if not querer:
        subprocess.run(["schtasks", "/Delete", "/TN", nome, "/F"], check=True, capture_output=True, timeout=30, **_SEM_JANELA)
        return True
    arquivo = tempfile.NamedTemporaryFile("w", encoding="utf-16", suffix=".xml", delete=False)
    try:
        with arquivo:
            arquivo.write(fazer_xml())
        subprocess.run(["schtasks", "/Create", "/TN", nome, "/XML", arquivo.name, "/F"], check=True, capture_output=True,
                       timeout=30, **_SEM_JANELA)
    finally:
        os.remove(arquivo.name)
    return True


# --- Desinstalar ---
# O desinstalador do programa instalado chama o .exe com --limpar-ao-desinstalar antes de apagar os arquivos. Sem isto, o atalho de abrir
# com o Windows ficaria apontando para um programa que não existe mais, e a cada entrada no Windows apareceria "Problema no Atalho".
def _perguntar_ao_powershell(comando):
    """A resposta de um comando do PowerShell, em UTF-8 ('' se o Windows não responder)."""
    try:
        resultado = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                    "[Console]::OutputEncoding = [Text.Encoding]::UTF8; " + comando],
                                   capture_output=True, timeout=30, **_SEM_JANELA)
    except (OSError, subprocess.SubprocessError):
        return ""
    return resultado.stdout.decode("utf-8", errors="replace").strip()

def limpar_ao_desinstalar(programa=None):
    """Tira o atalho de abrir com o Windows e as tarefas do Agendador, mas só se apontam para este programa: outra cópia do app,
    como a que roda do código, fica como está. Devolve os nomes do que foi tirado."""
    programa = os.path.normcase(os.path.abspath(programa or sys.executable))

    def deste_programa(caminho):
        caminho = caminho.strip().strip('"')
        return bool(caminho) and os.path.normcase(os.path.abspath(caminho)) == programa

    tirados = []
    if ligado() and deste_programa(_perguntar_ao_powershell(
            f"(New-Object -ComObject WScript.Shell).CreateShortcut({_texto_powershell(caminho_do_atalho())}).TargetPath")):
        desligar()
        tirados.append(NOME_DO_ATALHO)
    for nome in (NOME_DA_TAREFA, NOME_DA_TAREFA_DE_ENTRAR, NOME_DA_TAREFA_DE_CONFERIR):
        if deste_programa(_perguntar_ao_powershell(
                f"(Get-ScheduledTask -TaskName {_texto_powershell(nome)} -ErrorAction SilentlyContinue).Actions.Execute")):
            try:
                subprocess.run(["schtasks", "/Delete", "/TN", nome, "/F"], check=True, capture_output=True, timeout=30, **_SEM_JANELA)
                tirados.append(nome)
            except (OSError, subprocess.SubprocessError):
                pass  # A tarefa fica, mas sem o programa ela não abre nada
    return tirados
