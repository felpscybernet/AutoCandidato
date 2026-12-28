"""Versão nova para quem instalou pelo instalador. O app pergunta ao GitHub qual é a última versão publicada e, se for mais nova, avisa.
No botão Atualizar agora, ele baixa o instalador dessa versão (só do endereço de downloads do projeto, e só se o SHA-256 bater com o que o
GitHub publica), fecha, instala por cima sem perguntar nada e abre de novo. Os dados continuam: o instalador só troca os arquivos do
programa."""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import webbrowser

REPOSITORIO = "felpscybernet/AutoCandidato"
ENDERECO = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
PAGINA = f"https://github.com/{REPOSITORIO}/releases/latest"
DOWNLOADS = f"https://github.com/{REPOSITORIO}/releases/download/"
ARQUIVO_PENDENTE = "atualizacao.json"  # Ao lado do programa: a atualização que o app começou antes de fechar
ESPERA_PELO_APP_SEG = 30 * 60  # Antes de fechar, o app espera até 15 minutos a fila do WhatsApp acabar
NOVO_GRUPO, SEM_JANELA = 0x00000200, 0x08000000  # CREATE_NEW_PROCESS_GROUP e CREATE_NO_WINDOW do Windows


def _numeros(versao):
    return tuple(int(parte) for parte in re.findall(r"\d+", versao or "")[:3])

def mais_nova(atual, publicada):
    """'v5.0.10' é mais nova que '5.0.9' (compara os números, não o texto)."""
    return _numeros(publicada) > _numeros(atual)

def _instalador(tag, arquivos):
    """O instalador desta versão, publicado junto com ela e com o SHA-256 que o GitHub calcula ao receber o arquivo; None se faltar."""
    if not re.fullmatch(r"[vV]?\d+(\.\d+){1,3}", tag):  # A versão vira nome de arquivo e parte do endereço: só números
        return None
    nome = f"AutoCandidato-Setup-{tag.lstrip('vV')}.exe"
    for arquivo in arquivos:
        digest = str(arquivo.get("digest") or "")
        if arquivo.get("name") == nome and re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            return {"nome": nome, "url": f"{DOWNLOADS}{tag}/{nome}", "sha256": digest.split(":", 1)[1]}
    return None

def conferir(atual, abrir=urllib.request.urlopen):
    """Só a versão nova (ou None): veja `consultar`, que também diz se o GitHub não respondeu."""
    return consultar(atual, abrir)[1]


def consultar(atual, abrir=urllib.request.urlopen):
    """Se o GitHub tem uma versão mais nova que a atual: {'versao': '5.0.24', 'instalador': {...}}, com o instalador None quando ele não
    foi publicado junto (aí o aviso manda baixar pela página). Devolve (estado, versão nova): ('nova', {...}), ('em_dia', None) ou
    ('sem_resposta', None) quando o GitHub não respondeu."""
    pedido = urllib.request.Request(ENDERECO, headers={"Accept": "application/vnd.github+json", "User-Agent": "AutoCandidato"})
    try:
        with abrir(pedido, timeout=15) as resposta:
            dados = json.load(resposta)
        tag = str(dados.get("tag_name") or "")
        if not tag:
            return "sem_resposta", None
        if not mais_nova(atual, tag):
            return "em_dia", None
        return "nova", {"versao": tag.lstrip("vV"), "instalador": _instalador(tag, dados.get("assets") or [])}
    except Exception:  # Sem internet, GitHub fora do ar ou limite de consultas: tenta de novo amanhã
        return "sem_resposta", None

def baixar(instalador, pasta=None, abrir=urllib.request.urlopen):
    """Baixa o instalador para a pasta temporária e confere o SHA-256. Devolve o caminho. Se o arquivo vier diferente do publicado, apaga e
    dá erro: nada é instalado."""
    pasta = pasta or os.path.join(tempfile.gettempdir(), "AutoCandidato-atualizacao")
    os.makedirs(pasta, exist_ok=True)
    caminho, conta = os.path.join(pasta, instalador["nome"]), hashlib.sha256()
    try:
        with abrir(urllib.request.Request(instalador["url"], headers={"User-Agent": "AutoCandidato"}), timeout=60) as resposta, \
                open(caminho, "wb") as arquivo:
            while bloco := resposta.read(1 << 20):
                conta.update(bloco)
                arquivo.write(bloco)
        if conta.hexdigest() != instalador["sha256"]:
            raise ValueError("o arquivo baixado não é igual ao publicado no GitHub")
    except Exception:
        with contextlib.suppress(OSError):
            os.remove(caminho)
        raise
    return caminho

def anotar_pendente(pasta, versao, de):
    with open(os.path.join(pasta, ARQUIVO_PENDENTE), "w", encoding="utf-8") as arquivo:
        json.dump({"versao": versao, "de": de}, arquivo)

def ler_pendente(pasta):
    """A atualização que o app começou antes de fechar ({'versao', 'de'}), uma vez só: o arquivo é apagado ao ler."""
    caminho = os.path.join(pasta, ARQUIVO_PENDENTE)
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except (OSError, ValueError):
        dados = None
    with contextlib.suppress(OSError):
        os.remove(caminho)
    return dados if isinstance(dados, dict) and dados.get("versao") else None

def _aspas(texto):
    """Texto literal no PowerShell: entre aspas simples, nada dentro é interpretado."""
    return "'" + texto.replace("'", "''") + "'"

def comando_de_instalar(instalador, exe, espera_seg=ESPERA_PELO_APP_SEG):
    """O PowerShell que espera o app fechar (o guardião também é o AutoCandidato.exe), instala sem perguntar nada e abre o app de novo.
    Se o app não fechar a tempo, não instala nem abre outro. Se a instalação falhar (ou o Windows barrar), abre o app como estava, e ele
    avisa que a versão nova não entrou."""
    nome, pasta = os.path.splitext(os.path.basename(exe))[0], os.path.dirname(exe)
    aberto = f"(Get-Process -Name {_aspas(nome)} -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -eq {_aspas(exe)} }})"
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
            f"$limite = (Get-Date).AddSeconds({espera_seg}); "
            f"while ({aberto} -and (Get-Date) -lt $limite) {{ Start-Sleep -Seconds 1 }}; "
            f"if (-not {aberto}) {{ "
            f"try {{ Start-Process -FilePath {_aspas(instalador)} -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' "
            f"-WindowStyle Hidden -Wait }} catch {{ }}; "
            f"Start-Process -FilePath {_aspas(exe)} -WorkingDirectory {_aspas(pasta)} }}; "
            f"Remove-Item -LiteralPath {_aspas(instalador)} -ErrorAction SilentlyContinue"]

def instalar_e_reabrir(instalador, exe=sys.executable, espera_seg=ESPERA_PELO_APP_SEG, abrir=subprocess.Popen):
    """Deixa o PowerShell esperando o app fechar para instalar e abrir de novo, solto do app e sem janela. Devolve o processo dele."""
    return abrir(comando_de_instalar(instalador, exe, espera_seg), cwd=os.path.dirname(instalador), stdin=subprocess.DEVNULL,
                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, creationflags=NOVO_GRUPO | SEM_JANELA)

def abrir_pagina():
    webbrowser.open(PAGINA)
