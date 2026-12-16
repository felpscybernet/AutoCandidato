"""Imagem do meu resultado: um PNG de 1080x1080 com os números da semana ou do mês (currículos enviados, respostas e entrevistas), para
postar. Só números e o nome do app: nada de empresa, recrutador ou contato."""
import os
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

import modules.candidaturas as cand_db

LADO = 1080
PERIODOS = {"Semana": 7, "Mês": 30}
PASTA = "imagens_do_resultado"
FUNDO, CARTAO, TEXTO, DESTAQUE, DISCRETO = "#0f172a", "#1e293b", "#f8fafc", "#38bdf8", "#94a3b8"
_FONTES = ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf")
_FONTES_FINAS = ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")


def _fonte(tamanho, negrito=True):
    for nome in (_FONTES if negrito else _FONTES_FINAS):
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(tamanho)  # Sem as fontes do Windows (fora dele): a que vem com o Pillow

def numeros(dias, momento=None):
    """Os três números do período, pelo mesmo resumo da semana do app."""
    r = cand_db.resumo_do_periodo(dias=dias, fim=momento)
    return {"Currículos enviados": r["enviadas"], "Respostas": r["respostas"], "Entrevistas": r["entrevistas"]}

def pasta_de_saida():
    return os.path.join(os.path.dirname(os.path.abspath(cand_db._caminho_db)), PASTA)

def _centralizado(desenho, texto, y, fonte, cor):
    largura = desenho.textlength(texto, font=fonte)
    desenho.text(((LADO - largura) / 2, y), texto, font=fonte, fill=cor)

def gerar(caminho=None, dias=7, momento=None):
    """Salva o PNG (por padrão na pasta imagens_do_resultado, ao lado dos seus dados) e retorna o caminho."""
    momento = momento or datetime.now()
    dados = numeros(dias, momento)
    imagem = Image.new("RGB", (LADO, LADO), FUNDO)
    desenho = ImageDraw.Draw(imagem)
    _centralizado(desenho, "Minha busca de emprego", 90, _fonte(64), TEXTO)
    _centralizado(desenho, f"Últimos {dias} dias, até {momento:%d/%m/%Y}", 180, _fonte(36, False), DISCRETO)
    for posicao, (rotulo, valor) in enumerate(dados.items()):
        topo = 280 + posicao * 220
        desenho.rounded_rectangle((120, topo, LADO - 120, topo + 190), radius=28, fill=CARTAO)
        desenho.text((170, topo + 30), str(valor), font=_fonte(120), fill=DESTAQUE)
        desenho.text((480, topo + 70), rotulo, font=_fonte(52), fill=TEXTO)
    _centralizado(desenho, "Feito com o AutoCandidato", 960, _fonte(40, False), DISCRETO)
    caminho = caminho or os.path.join(pasta_de_saida(), f"resultado_{momento:%Y-%m-%d}.png")
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    imagem.save(caminho, "PNG")
    return caminho
