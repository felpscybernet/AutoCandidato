"""Lote para as vagas presenciais (Comparecer): você escolhe as vagas do dia e o app junta num PDF só uma página de roteiro (empresa, cargo,
endereço e horário de cada uma) e uma cópia do currículo para cada vaga, prontos para imprimir de uma vez, e abre a rota no Google Maps
com todos os endereços. Nada é enviado: é para você levar."""
import os
from datetime import datetime
from urllib.parse import quote, urlencode

from .utils import linha_unica
import modules.documentos as documentos

MAXIMO_DE_PARADAS = 9  # O Google Maps aceita até 9 paradas no link de rota


def rota(origem, vagas):
    """O link do Google Maps com a sua casa como origem e os endereços das vagas como paradas, na ordem escolhida."""
    enderecos = [linha_unica(v.get("endereco") or v.get("local")) for v in vagas if linha_unica(v.get("endereco") or v.get("local"))][:MAXIMO_DE_PARADAS + 1]
    if not enderecos:
        return ""
    destino, paradas = enderecos[-1], enderecos[:-1]
    campos = {"api": "1", "destination": destino, "travelmode": "transit"}
    if linha_unica(origem):
        campos["origin"] = linha_unica(origem)
    if paradas:
        campos["waypoints"] = "|".join(paradas)
    return "https://www.google.com/maps/dir/?" + urlencode(campos, quote_via=quote, safe="|")

def roteiro(vagas, dia=None):
    """As linhas da página de roteiro: uma por vaga, na ordem da rota."""
    linhas = [f"Roteiro de entrega de currículos — {(dia or datetime.now()):%d/%m/%Y}", ""]
    for numero, v in enumerate(vagas, 1):
        linhas.append(f"{numero}. {linha_unica(v.get('empresa')) or 'Empresa não informada'} — {linha_unica(v.get('cargo')) or 'vaga'}")
        linhas.append(f"   Onde: {linha_unica(v.get('endereco') or v.get('local')) or 'veja o anúncio'}")
        if linha_unica(v.get("horario")):
            linhas.append(f"   Quando: {linha_unica(v['horario'])}")
        linhas.append("")
    linhas.append("Leve um documento com foto e a carteira de trabalho (digital ou física).")
    return linhas

def gerar(caminho_destino, vagas, curriculo, dia=None):
    """O PDF do lote: o roteiro e uma cópia do currículo para cada vaga. Retorna o caminho. Levanta ValueError sem vagas ou sem currículo."""
    from pypdf import PdfReader, PdfWriter  # Import local: só o lote usa
    if not vagas:
        raise ValueError("Escolha pelo menos uma vaga presencial.")
    if not curriculo or not os.path.isfile(curriculo):
        raise ValueError("O currículo do perfil não foi encontrado.")
    pasta = os.path.dirname(os.path.abspath(caminho_destino))
    capa = os.path.join(pasta, "_roteiro_temporario.pdf")
    linhas = roteiro(vagas, dia)
    documentos.escrever_pdf(capa, [("titulo", linhas[0])] + [("texto", linha) for linha in linhas[1:]], "Roteiro")
    escritor = PdfWriter()
    try:
        for pagina in PdfReader(capa).pages:
            escritor.add_page(pagina)
        leitura_do_curriculo = PdfReader(curriculo)
        for _ in vagas:
            for pagina in leitura_do_curriculo.pages:
                escritor.add_page(pagina)
        with open(caminho_destino, "wb") as arquivo:
            escritor.write(arquivo)
    finally:
        try:
            os.remove(capa)
        except OSError:
            pass
    return caminho_destino
