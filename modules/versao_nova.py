"""Aviso de versão nova para quem instalou pelo instalador: o app pergunta ao GitHub qual é a última versão publicada e, se for mais nova,
mostra onde baixar. Só lê o número da versão: não baixa nem instala nada sozinho."""
import json
import re
import urllib.request
import webbrowser

REPOSITORIO = "felpscybernet/AutoCandidato"
ENDERECO = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
PAGINA = f"https://github.com/{REPOSITORIO}/releases/latest"


def _numeros(versao):
    return tuple(int(parte) for parte in re.findall(r"\d+", versao or "")[:3])

def mais_nova(atual, publicada):
    """'v5.0.10' é mais nova que '5.0.9' (compara os números, não o texto)."""
    return _numeros(publicada) > _numeros(atual)

def conferir(atual, abrir=urllib.request.urlopen):
    """A versão publicada, sem o 'v', se for mais nova que a atual; None se não for ou se o GitHub não respondeu."""
    pedido = urllib.request.Request(ENDERECO, headers={"Accept": "application/vnd.github+json", "User-Agent": "AutoCandidato"})
    try:
        with abrir(pedido, timeout=15) as resposta:
            publicada = str(json.load(resposta).get("tag_name") or "")
    except Exception:  # Sem internet, GitHub fora do ar ou limite de consultas: tenta de novo amanhã
        return None
    return publicada.lstrip("vV") if publicada and mais_nova(atual, publicada) else None

def abrir_pagina():
    webbrowser.open(PAGINA)
