"""Registro do que foi enviado: o anúncio, a mensagem e o currículo de cada candidatura, como estavam na hora. Quando o recrutador ligar, você
sabe o que ele recebeu, mesmo que o anúncio tenha saído do ar ou que o currículo tenha mudado. Depois de gravado, o registro não muda."""
import base64
import binascii
import hashlib
import os

from .utils import converter_data, print_log
import modules.candidaturas as cand_db

PASTA = "registro_envios"
_EXTENSOES = {"image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}


def _pasta():
    return os.path.join(os.path.dirname(os.path.abspath(cand_db._caminho_db)), PASTA)

def caminho(nome):
    """Onde está guardado um arquivo do registro."""
    return os.path.join(_pasta(), os.path.basename(nome or ""))

def _guardar(dados, nome):
    """Uma cópia por conteúdo: o mesmo arquivo enviado cem vezes ocupa o espaço de um. Retorna (nome no registro, sha256)."""
    resumo = hashlib.sha256(dados).hexdigest()
    guardado = f"{resumo[:12]}_{os.path.basename(nome)}"
    os.makedirs(_pasta(), exist_ok=True)
    destino = caminho(guardado)
    if not os.path.exists(destino):
        with open(destino, "wb") as arquivo:
            arquivo.write(dados)
    return guardado, resumo

def guardar_imagem(imagem_b64, mime_type="image/jpeg"):
    """Guarda a foto do anúncio. Retorna o nome no registro, ou '' se não der. Falhar aqui nunca atrapalha a leitura da vaga."""
    try:
        return _guardar(base64.b64decode(imagem_b64), "anuncio" + _EXTENSOES.get(mime_type, ".jpg"))[0]
    except (binascii.Error, ValueError, TypeError, OSError) as e:
        print_log(f"Não foi possível guardar a imagem do anúncio: {e}")
        return ""

def guardar_envio(candidatura_id, canal, destino, assunto="", mensagem="", curriculo="", anuncio="", imagem="", link=""):
    """Grava o que saiu nesta candidatura. Falhar aqui nunca atrapalha o envio, que já aconteceu."""
    try:
        nome, resumo = "", ""
        if curriculo and os.path.isfile(curriculo):
            with open(curriculo, "rb") as arquivo:
                nome, resumo = _guardar(arquivo.read(), curriculo)
        cand_db.registrar_envio(candidatura_id, canal, destino, assunto, mensagem, nome, resumo, anuncio, imagem, link)
    except Exception as e:
        print_log(f"AVISO: o envio saiu, mas não foi para o registro: {e}")

def descrever(candidatura):
    """O registro da candidatura em texto, para ler na tela."""
    envios = cand_db.envios_da_candidatura(candidatura["id"])
    if not envios:
        return ("Este envio é anterior ao registro, então a mensagem e o currículo não foram guardados.\n\nANÚNCIO GUARDADO\n"
                + (candidatura.get("texto_vaga") or "(sem texto)"))
    partes = []
    for envio in envios:
        linhas = [f"{converter_data(envio['enviado_em']):%d/%m/%Y às %H:%M}  •  {envio['canal']}  •  {envio['destino']}"]
        if envio["assunto"]:
            linhas.append(f"Assunto: {envio['assunto']}")
        if envio["curriculo"]:
            linhas.append(f"Currículo: {envio['curriculo'][13:]} (código {envio['curriculo_sha256'][:12]})")
        if envio["anuncio_link"]:
            linhas.append(f"Link do anúncio: {envio['anuncio_link']}")
        if envio["mensagem"]:
            linhas += ["", "MENSAGEM ENVIADA", envio["mensagem"]]
        if envio["anuncio"]:
            linhas += ["", "ANÚNCIO", envio["anuncio"]]
        partes.append("\n".join(linhas))
    return ("\n\n" + "-" * 60 + "\n\n").join(partes)
