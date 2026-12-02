"""Ficha de cadastro em PDF que o recrutador manda: o app acha as perguntas, sugere as respostas com os seus dados e o seu currículo e gera
uma cópia preenchida. O que o app não sabe fica em branco (ele nunca inventa: sexo, deficiência, endereço e motivo de saída são seus). Na
cópia, cada resposta é um campo que você ainda pode mudar no navegador (Edge ou Chrome) antes de mandar de volta; o original não muda.

Funciona com fichas feitas no Canva, no Word ou em qualquer editor que escreve o texto de verdade no PDF (não com a foto de uma ficha).
Em 18/11/2026 a Sasse Uniformes mandou uma ficha assim pelo WhatsApp, um dia antes da entrevista."""
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (ArrayObject, BooleanObject, ContentStream, DecodedStreamObject, DictionaryObject, FloatObject, NameObject,
                           NumberObject, TextStringObject)

from .utils import REGEX_EMAIL, remover_acentos

COR_DA_RESPOSTA = "0 0 0"  # Preto: a ficha volta para a empresa
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
_IDENTIDADE = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


# --- Geometria do PDF (matrizes [a b c d e f], vetor-linha) ---
def _vezes(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])

def _ponto(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]

def _valor(objeto):
    return objeto.get_object() if hasattr(objeto, "get_object") else objeto

def _numeros(operandos):
    return tuple(float(_valor(v)) for v in operandos)


# --- Fontes: largura de cada letra e o texto de verdade (ToUnicode) ---
def _ler_tounicode(referencia):
    if referencia is None:
        return {}
    try:
        texto = _valor(referencia).get_data().decode("latin-1")
    except Exception:
        return {}

    def para_texto(hexa):
        try:
            return bytes.fromhex(hexa).decode("utf-16-be")
        except (ValueError, UnicodeDecodeError):
            return ""

    mapa = {}
    for bloco in re.findall(r"beginbfchar(.*?)endbfchar", texto, re.S):
        for origem, destino in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", bloco):
            mapa[int(origem, 16)] = para_texto(destino)
    for bloco in re.findall(r"beginbfrange(.*?)endbfrange", texto, re.S):
        for inicio, fim, destino in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]+>)", bloco):
            primeiro, ultimo = int(inicio, 16), int(fim, 16)
            if destino.startswith("["):
                for passo, hexa in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", destino)):
                    mapa[primeiro + passo] = para_texto(hexa)
            else:
                base, digitos = int(destino[1:-1], 16), len(destino) - 2
                for passo in range(min(ultimo - primeiro, 4096) + 1):
                    mapa[primeiro + passo] = para_texto(f"{base + passo:0{digitos}X}")
    return mapa


class _Fonte:
    def __init__(self, dicionario):
        self.composta = dicionario.get("/Subtype") == "/Type0"
        self.unicode = _ler_tounicode(dicionario.get("/ToUnicode"))
        self.larguras, self.padrao = {}, 1000.0
        if self.composta:
            descendente = _valor(_valor(dicionario["/DescendantFonts"])[0])
            self.padrao = float(_valor(descendente.get("/DW", 1000)))
            tabela = [_valor(item) for item in (_valor(descendente.get("/W")) or [])]
            i = 0
            while i + 1 < len(tabela):
                primeiro, seguinte = int(tabela[i]), tabela[i + 1]
                if isinstance(seguinte, list):
                    for passo, largura in enumerate(seguinte):
                        self.larguras[primeiro + passo] = float(_valor(largura))
                    i += 2
                elif i + 2 < len(tabela):
                    for codigo in range(primeiro, int(seguinte) + 1):
                        self.larguras[codigo] = float(tabela[i + 2])
                    i += 3
                else:
                    break
        else:
            primeiro = int(_valor(dicionario.get("/FirstChar", 0)))
            for passo, largura in enumerate(_valor(dicionario.get("/Widths")) or []):
                self.larguras[primeiro + passo] = float(_valor(largura))
            descritor = _valor(dicionario.get("/FontDescriptor"))
            self.padrao = float(_valor(descritor.get("/MissingWidth", 0))) if descritor is not None else 0.0
            if not self.larguras:  # Fonte padrão do PDF sem tabela de larguras (Helvetica, Times): uma média
                self.padrao = 556.0

    def glifos(self, dados):
        codigos = [int.from_bytes(dados[i:i + 2], "big") for i in range(0, len(dados) - 1, 2)] if self.composta else list(dados)
        saida = []
        for codigo in codigos:
            texto = self.unicode.get(codigo)
            if texto is None:
                texto = "" if self.composta else bytes([codigo]).decode("cp1252", "replace")
            saida.append((codigo, texto, self.larguras.get(codigo, self.padrao)))
        return saida


# --- O que está desenhado em cada página ---
@dataclass
class Trecho:  # Um pedaço de texto da página, em pontos, com a origem embaixo à esquerda
    pagina: int
    texto: str
    x0: float
    x1: float
    y: float
    tamanho: float


@dataclass
class Bolinha:  # Círculo de marcar
    pagina: int
    x: float
    y: float
    raio: float


@dataclass
class Linha:  # Linha horizontal onde se escreve
    pagina: int
    x0: float
    x1: float
    y: float


def _bytes_do_texto(parte):
    if isinstance(parte, bytes):
        return bytes(parte)
    original = getattr(parte, "_original_bytes", None)  # Os bytes como estão no PDF (get_original_bytes() pode pôr um BOM na frente)
    if original is not None:
        return bytes(original)
    if hasattr(parte, "get_original_bytes"):
        bruto, bom = parte.get_original_bytes(), getattr(parte, "utf16_bom", b"") or b""
        return bruto[len(bom):] if bom and bruto.startswith(bom) else bruto
    return str(parte).encode("latin-1", "replace")


class _Leitor:
    """Lê o conteúdo de cada página (inclusive o que está dentro de XObjects) guardando onde fica cada letra, cada bolinha e cada linha."""
    def __init__(self, leitor):
        self.leitor = leitor
        self.glifos, self.bolinhas, self.linhas = [], [], []
        self.numero = 0

    def ler_pagina(self, numero, pagina):
        self.numero = numero
        conteudo = pagina.get_contents()
        if conteudo is not None:
            self._executar(ContentStream(conteudo, self.leitor).operations, pagina.get("/Resources") or DictionaryObject(), _IDENTIDADE, 0)

    @staticmethod
    def _fonte(recursos, nome):
        try:
            return _Fonte(_valor(_valor(recursos["/Font"])[nome]))
        except (KeyError, TypeError, IndexError, ValueError):
            return None

    def _guardar_forma(self, pontos, tem_curva):
        if len(pontos) < 2:
            return
        xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
        largura, altura = max(xs) - min(xs), max(ys) - min(ys)
        if tem_curva and 4 <= largura <= 20 and 4 <= altura <= 20 and abs(largura - altura) <= 1.5:
            self.bolinhas.append(Bolinha(self.numero, (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (largura + altura) / 4))
        elif altura <= 1.5 and largura >= 40:
            self.linhas.append(Linha(self.numero, min(xs), max(xs), sum(ys) / len(ys)))

    def _executar(self, operacoes, recursos, ctm, profundidade):
        if profundidade > 8:
            return
        pilha = []
        fonte, tamanho, tc, tw, th, tl, trise = None, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0
        tm = tlm = _IDENTIDADE
        pontos, tem_curva = [], False
        for operandos, op in operacoes:
            try:
                if op == b"q":
                    pilha.append((ctm, fonte, tamanho, tc, tw, th, tl, trise))
                elif op == b"Q":
                    if pilha:
                        ctm, fonte, tamanho, tc, tw, th, tl, trise = pilha.pop()
                elif op == b"cm":
                    ctm = _vezes(_numeros(operandos), ctm)
                elif op == b"BT":
                    tm = tlm = _IDENTIDADE
                elif op == b"Tf":
                    fonte, tamanho = self._fonte(recursos, operandos[0]), float(_valor(operandos[1]))
                elif op == b"Tc":
                    tc = float(_valor(operandos[0]))
                elif op == b"Tw":
                    tw = float(_valor(operandos[0]))
                elif op == b"Tz":
                    th = float(_valor(operandos[0])) / 100
                elif op == b"TL":
                    tl = float(_valor(operandos[0]))
                elif op == b"Ts":
                    trise = float(_valor(operandos[0]))
                elif op in (b"Td", b"TD"):
                    tx, ty = _numeros(operandos)
                    if op == b"TD":
                        tl = -ty
                    tm = tlm = _vezes((1, 0, 0, 1, tx, ty), tlm)
                elif op == b"Tm":
                    tm = tlm = _numeros(operandos)
                elif op == b"T*":
                    tm = tlm = _vezes((1, 0, 0, 1, 0, -tl), tlm)
                elif op in (b"Tj", b"TJ", b"'", b'"'):
                    if op in (b"'", b'"'):
                        if op == b'"':
                            tw, tc = float(_valor(operandos[0])), float(_valor(operandos[1]))
                        tm = tlm = _vezes((1, 0, 0, 1, 0, -tl), tlm)
                    partes = _valor(operandos[0]) if op == b"TJ" else [operandos[-1]]
                    for parte in partes:
                        parte = _valor(parte)
                        if isinstance(parte, (int, float)):
                            tm = _vezes((1, 0, 0, 1, -float(parte) / 1000 * tamanho * th, 0), tm)
                            continue
                        if fonte is None:
                            continue
                        for codigo, texto, largura in fonte.glifos(_bytes_do_texto(parte)):
                            avanco = (largura / 1000 * tamanho + tc + (tw if codigo == 32 and not fonte.composta else 0)) * th
                            matriz = _vezes(tm, ctm)
                            x0, y0 = _ponto(matriz, 0, trise)
                            fim = _vezes((1, 0, 0, 1, avanco, 0), tm)
                            x1, _ = _ponto(_vezes(fim, ctm), 0, trise)
                            escala = (matriz[2] ** 2 + matriz[3] ** 2) ** 0.5
                            self.glifos.append(Trecho(self.numero, texto, min(x0, x1), max(x0, x1), y0, tamanho * escala))
                            tm = fim
                elif op == b"Do":
                    xobjetos = _valor(recursos.get("/XObject")) or {}
                    objeto = _valor(xobjetos.get(operandos[0])) if hasattr(xobjetos, "get") else None
                    if objeto is not None and objeto.get("/Subtype") == "/Form":
                        matriz = _numeros(_valor(objeto.get("/Matrix")) or _IDENTIDADE)
                        self._executar(ContentStream(objeto, self.leitor).operations, _valor(objeto.get("/Resources")) or recursos,
                                       _vezes(matriz, ctm), profundidade + 1)
                elif op in (b"m", b"l"):
                    pontos.append(_ponto(ctm, *_numeros(operandos)))
                elif op in (b"c", b"v", b"y"):
                    numeros = _numeros(operandos)
                    pontos.extend(_ponto(ctm, numeros[i], numeros[i + 1]) for i in range(0, len(numeros) - 1, 2))
                    tem_curva = True
                elif op == b"re":
                    x, y, largura, altura = _numeros(operandos)
                    pontos.extend(_ponto(ctm, px, py) for px, py in ((x, y), (x + largura, y), (x + largura, y + altura), (x, y + altura)))
                elif op in (b"S", b"s", b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*"):
                    self._guardar_forma(pontos, tem_curva)
                    pontos, tem_curva = [], False
                elif op == b"n":
                    pontos, tem_curva = [], False
            except (ValueError, TypeError, IndexError, KeyError, ZeroDivisionError):
                continue  # Um operador estranho não pode derrubar a leitura da ficha


def _trechos(glifos):
    """Junta as letras de cada linha em trechos (uma pergunta, uma opção). Espaço grande entre letras separa dois trechos."""
    linhas = []
    for glifo in sorted(glifos, key=lambda g: (g.pagina, -g.y, g.x0)):
        if not linhas or linhas[-1][0] != glifo.pagina or abs(linhas[-1][1] - glifo.y) > 0.3 * max(glifo.tamanho, 1):
            linhas.append([glifo.pagina, glifo.y, []])
        linhas[-1][2].append(glifo)
    trechos = []
    for pagina, _, letras in linhas:
        atual = []
        for letra in sorted(letras, key=lambda g: g.x0):
            visiveis = [g for g in atual if g.texto.strip()]
            if visiveis and letra.texto.strip() and letra.x0 - visiveis[-1].x1 > 0.9 * max(letra.tamanho, 1):
                trechos.append(_trecho(pagina, atual))
                atual = []
            atual.append(letra)
        if atual:
            trechos.append(_trecho(pagina, atual))
    return [t for t in trechos if t is not None]

def _trecho(pagina, letras):
    visiveis = [g for g in letras if g.texto.strip()]
    if not visiveis:
        return None
    texto = re.sub(r"\s+", " ", "".join(g.texto for g in letras)).strip()
    return Trecho(pagina, texto, min(g.x0 for g in visiveis), max(g.x1 for g in visiveis), sum(g.y for g in visiveis) / len(visiveis),
                  max(g.tamanho for g in visiveis))


def ler_pdf(caminho):
    """(trechos, bolinhas, linhas, direita de cada página, tem_campos): o que está desenhado na ficha."""
    leitor = PdfReader(caminho)
    desenho = _Leitor(leitor)
    direitas = {}
    for numero, pagina in enumerate(leitor.pages):
        desenho.ler_pagina(numero, pagina)
        direitas[numero] = float(pagina.mediabox.right)
    bolinhas = []
    for bolinha in desenho.bolinhas:  # O Canva desenha a mesma bolinha duas vezes (o fundo e o contorno)
        if not any(b.pagina == bolinha.pagina and abs(b.x - bolinha.x) < 1.5 and abs(b.y - bolinha.y) < 1.5 for b in bolinhas):
            bolinhas.append(bolinha)
    linhas = []
    for linha in sorted(desenho.linhas, key=lambda l: (l.pagina, -l.y, l.x0)):  # A mesma linha desenhada duas vezes vira uma só
        igual = next((l for l in linhas if l.pagina == linha.pagina and abs(l.y - linha.y) < 2 and l.x0 <= linha.x1 and linha.x0 <= l.x1), None)
        if igual is None:
            linhas.append(linha)
        else:
            igual.x0, igual.x1 = min(igual.x0, linha.x0), max(igual.x1, linha.x1)
    return _trechos(desenho.glifos), bolinhas, linhas, direitas, bool(leitor.get_fields())


# --- As perguntas da ficha ---
@dataclass
class Opcao:
    nome: str
    bolinha: Bolinha


@dataclass
class Pergunta:
    pagina: int
    texto: str
    tipo: str = "texto"  # texto (uma ou mais linhas), escolha, data (dia/mês/ano) ou local_data (cidade, dia de mês de ano)
    chave: str = ""  # O que ela pede ('telefone', 'empresa_1'...), ou '' quando o app não sabe responder
    areas: list = field(default_factory=list)  # [(x0, y0, x1, y1)] onde escrever
    opcoes: list = field(default_factory=list)  # [Opcao] das escolhas
    tamanho: float = 10.0
    resposta: str = ""  # Linhas separadas por '\n' (texto), 'dd/mm/aaaa' (data), 'cidade|dia|mês|ano' (local_data) ou o nome da opção


_ROTULO = re.compile(r"(?::|\?|\bR\$)\s*$")
_PALAVRA_DA_OPCAO = re.compile(r"(\S+)\s*$")

def _sem_acento(texto):
    return remover_acentos(texto or "").lower()

def _linhas_da_pagina(trechos, bolinhas):
    """Agrupa trechos e bolinhas da mesma linha: [(y, tamanho, [('t', Trecho) ou ('b', Bolinha)] da esquerda para a direita)]."""
    linhas = []
    for trecho in sorted(trechos, key=lambda t: -t.y):
        alvo = next((l for l in linhas if abs(l[0] - trecho.y) <= 0.45 * max(trecho.tamanho, l[1])), None)
        if alvo is None:
            linhas.append([trecho.y, trecho.tamanho, [("t", trecho)]])
        else:
            alvo[2].append(("t", trecho))
    for bolinha in bolinhas:
        alvo = min(linhas, key=lambda l: abs(l[0] + 0.33 * l[1] - bolinha.y), default=None)
        if alvo is not None and abs(alvo[0] + 0.33 * alvo[1] - bolinha.y) <= 0.7 * alvo[1]:
            alvo[2].append(("b", bolinha))
        else:
            linhas.append([bolinha.y - 3, 2 * bolinha.raio, [("b", bolinha)]])
    for linha in linhas:
        linha[2].sort(key=lambda e: e[1].x0 if e[0] == "t" else e[1].x - e[1].raio)
    return sorted(linhas, key=lambda l: -l[0])

def _inicio(elemento):
    return elemento[1].x0 if elemento[0] == "t" else elemento[1].x - elemento[1].raio

def _fim_da_linha(linhas, y, tamanho, x, direita):
    """Onde termina o espaço de escrever: o fim da linha desenhada embaixo do texto, ou a margem direita."""
    debaixo = [l for l in linhas if y - 1.2 * tamanho <= l.y <= y + 0.3 * tamanho and l.x1 > x + 20]
    return max(l.x1 for l in debaixo) if debaixo else direita - 30

def perguntas_da_ficha(caminho):
    """As perguntas de uma ficha em PDF, de cima para baixo. Ficha com campos de formulário de verdade usa os campos dela."""
    trechos, bolinhas, linhas, direitas, tem_campos = ler_pdf(caminho)
    if tem_campos:
        return _perguntas_dos_campos(caminho)
    perguntas = []
    for pagina in sorted(direitas):
        ts = [t for t in trechos if t.pagina == pagina]
        corte = max((t.y for t in ts if re.search(r"nao preencher|uso exclusivo", _sem_acento(t.texto))), default=None)
        if corte is not None:  # A parte da empresa ('PARA USO EXCLUSIVO DA EMPRESA (NÃO PREENCHER)') e o que vem abaixo dela
            ts = [t for t in ts if t.y > corte + 1]
        bs = [b for b in bolinhas if b.pagina == pagina and (corte is None or b.y > corte + 1)]
        ls = [l for l in linhas if l.pagina == pagina and (corte is None or l.y > corte + 1)]
        perguntas += _perguntas_da_pagina(pagina, ts, bs, ls, direitas[pagina])
    return _dar_chaves(perguntas)

def _tem_linha(linhas, y, tamanho, x0, x1):
    return any(y - 1.2 * tamanho <= l.y <= y + 0.3 * tamanho and l.x0 <= x1 and l.x1 >= x0 + 20 for l in linhas)

def _perguntas_da_pagina(pagina, trechos, bolinhas, linhas, direita):
    perguntas, usadas = [], set()
    tamanhos = sorted(t.tamanho for t in trechos)
    comum = tamanhos[len(tamanhos) // 2] if tamanhos else 10.0  # O tamanho das perguntas; título e logotipo são maiores
    for y, tamanho, elementos in _linhas_da_pagina(trechos, bolinhas):
        textos = [e[1] for e in elementos if e[0] == "t"]
        principal = ""  # A pergunta da linha ('Sexo:', 'Estuda atualmente?'), para as opções e o complemento ('. Qual?')
        escolhas = {}
        for i, (tipo, el) in enumerate(elementos):
            if tipo != "b":
                continue
            antes = next((elementos[j][1] for j in range(i - 1, -1, -1) if elementos[j][0] == "t"), None)
            depois = next((elementos[j][1] for j in range(i + 1, len(elementos)) if elementos[j][0] == "t"), None)
            if antes is not None and antes.tamanho > 1.6 * comum:
                continue  # Círculo ao lado do título, não de marcar
            if antes is not None and el.x - el.raio - antes.x1 < 16:  # 'Sim ◯', 'Sexo: F ◯'
                achado = _PALAVRA_DA_OPCAO.search(antes.texto)
                nome = achado.group(1).strip("/.,;() ") if achado else antes.texto
                if not principal:
                    principal = antes.texto[:achado.start()].strip() if achado and achado.start() else ""
                pergunta = principal or antes.texto
            elif antes is not None:  # Tabela: 'Word:' ... ◯ ◯ ◯, com o nome da coluna em cima
                cabecalho = min((t for t in trechos if t.y > el.y and t.x0 - 8 <= el.x <= t.x1 + 8), key=lambda t: t.y - el.y, default=None)
                if cabecalho is None:
                    continue
                nome, pergunta = cabecalho.texto, antes.texto
                usadas.add(id(antes))
            elif depois is not None and depois.x0 - (el.x + el.raio) < 16:  # '◯ Confirmo que os dados informados acima são verdadeiros.'
                nome = pergunta = depois.texto
                usadas.add(id(depois))
            else:
                continue
            escolhas.setdefault(pergunta, []).append(Opcao(nome, el))
        for pergunta, opcoes in escolhas.items():
            perguntas.append(Pergunta(pagina, pergunta, "escolha", opcoes=opcoes, tamanho=tamanho))
        if [t.texto for t in textos] == [",", "de", ","]:  # '________, ___ de ________, ____' (cidade e data antes da assinatura)
            virgula, de, virgula2 = textos
            inicio = min((l.x0 for l in linhas if abs(l.y - y) <= tamanho), default=virgula.x0 - 200)
            fim = _fim_da_linha(linhas, y, tamanho, virgula2.x1, direita)
            perguntas.append(Pergunta(pagina, "Cidade e data", "local_data", areas=[
                (inicio, y - 0.25 * tamanho, virgula.x0 - 3, y + 0.95 * tamanho), (virgula.x1 + 3, y - 0.25 * tamanho, de.x0 - 3, y + 0.95 * tamanho),
                (de.x1 + 3, y - 0.25 * tamanho, virgula2.x0 - 3, y + 0.95 * tamanho), (virgula2.x1 + 3, y - 0.25 * tamanho, fim, y + 0.95 * tamanho)],
                tamanho=tamanho))
            continue
        for i, (tipo, el) in enumerate(elementos):
            if tipo != "t" or id(el) in usadas or not _ROTULO.search(el.texto):
                continue
            seguintes = elementos[i + 1:]
            barras = [s[1] for s in seguintes if s[0] == "t" and s[1].texto == "/"]
            texto = el.texto
            if texto[:1] in ".," and principal:  # '. Qual?', '. Horário/Turno:', '. A partir de:'
                texto = f"{principal} {texto.lstrip('., ')}"
            elif not principal:
                principal = texto
            base, topo = y - 0.25 * tamanho, y + 0.95 * tamanho
            if len(barras) >= 2:  # 'A partir de: ___/___/___'
                fim = _fim_da_linha(linhas, y, tamanho, barras[-1].x1, direita)
                perguntas.append(Pergunta(pagina, texto, "data", tamanho=tamanho, areas=[
                    (el.x1 + 3, base, barras[0].x0 - 2, topo), (barras[0].x1 + 2, base, barras[1].x0 - 2, topo), (barras[1].x1 + 2, base, fim, topo)]))
                continue
            fim = _inicio(seguintes[0]) - 4 if seguintes else _fim_da_linha(linhas, y, tamanho, el.x1, direita)
            if el.texto == el.texto.upper() and not _tem_linha(linhas, y, tamanho, el.x1, fim):
                continue  # Título em maiúsculas sem linha para escrever ('NÍVEL DE CONHECIMENTO EM INFORMÁTICA / SOFTWARES:')
            if fim - (el.x1 + 3) >= 25:
                perguntas.append(Pergunta(pagina, texto, areas=[(el.x1 + 3, base, fim, topo)], tamanho=tamanho))
    _juntar_linhas_soltas(perguntas, trechos, linhas)
    return perguntas

def _juntar_linhas_soltas(perguntas, trechos, linhas):
    """Linha desenhada sem texto logo abaixo de uma pergunta é a continuação dela ('Qual a sua formação?' tem duas linhas). Linha com
    'Assinatura' embaixo vira o campo da assinatura (vazio: digitar o nome ali é decisão sua)."""
    for linha in linhas:
        if any(abs(t.y - linha.y) <= 1.2 * t.tamanho for t in trechos if t.x0 <= linha.x1 and t.x1 >= linha.x0):
            continue
        assinatura = next((t for t in trechos if re.match(r"assinatura", _sem_acento(t.texto)) and 0 < linha.y - t.y <= 2.5 * t.tamanho
                           and linha.x0 <= t.x0 <= linha.x1), None)
        if assinatura is not None:
            perguntas.append(Pergunta(assinatura.pagina, assinatura.texto, chave="assinatura", tamanho=assinatura.tamanho,
                                      areas=[(linha.x0 + 2, linha.y + 1.5, linha.x1, linha.y + 1.5 + 1.2 * assinatura.tamanho)]))
            continue
        acima = [p for p in perguntas if p.tipo == "texto" and p.areas and 8 <= p.areas[-1][1] - linha.y <= 2.6 * p.tamanho
                 and p.areas[-1][0] < linha.x1]
        if acima:
            pergunta = min(acima, key=lambda p: p.areas[-1][1] - linha.y)
            altura = pergunta.areas[0][3] - pergunta.areas[0][1]
            pergunta.areas.append((linha.x0 + 2, linha.y + 1.5, linha.x1, linha.y + 1.5 + altura))

def _perguntas_dos_campos(caminho):
    """Ficha com campos de formulário de verdade (feita para preencher no computador): cada campo vira uma pergunta."""
    perguntas = []
    leitor = PdfReader(caminho)
    for numero, pagina in enumerate(leitor.pages):
        for anotacao in _valor(pagina.get("/Annots")) or []:
            campo = _valor(anotacao)
            if campo.get("/Subtype") != "/Widget":
                continue
            nome = str(campo.get("/TU") or campo.get("/T") or (_valor(campo.get("/Parent")) or {}).get("/T") or "")
            if not nome:
                continue
            retangulo = tuple(float(_valor(v)) for v in campo.get("/Rect"))
            tipo = campo.get("/FT") or (_valor(campo.get("/Parent")) or {}).get("/FT")
            if tipo == "/Btn":
                estados = [str(k)[1:] for k in (_valor(_valor(campo.get("/AP") or {}).get("/N")) or {}).keys() if str(k) != "/Off"]
                cx, cy = (retangulo[0] + retangulo[2]) / 2, (retangulo[1] + retangulo[3]) / 2
                perguntas.append(Pergunta(numero, nome, "escolha", opcoes=[Opcao(estados[0] if estados else "Sim",
                                                                                    Bolinha(numero, cx, cy, (retangulo[2] - retangulo[0]) / 2))]))
            else:
                perguntas.append(Pergunta(numero, nome, areas=[retangulo], tamanho=min(10.0, max(6.0, (retangulo[3] - retangulo[1]) * 0.7))))
    return _dar_chaves(perguntas)


# --- O que cada pergunta pede ---
_CHAVES_DE_TEXTO = (  # A ordem importa: a primeira que bater vale
    ("nome_social", r"nome social|como prefere ser chamad"), ("pcd_qual", r"(deficiencia|pcd).*qual"), ("referencia", r"referencia"),
    ("motivo_saida", r"motivo da saida|por que deseja sair|motivo do desligamento"), ("data_nascimento", r"nascimento"),
    ("idade", r"^idade\b"), ("endereco", r"endereco"), ("cep", r"\bcep\b"), ("cidade", r"cidade|municipio"),
    ("telefone", r"telefone|whatsapp|celular"), ("email", r"e-?mail"), ("linkedin", r"linkedin|portfolio"), ("adaptacao", r"adaptacao"),
    ("conducoes", r"conducoes|onibus"), ("inicio", r"a partir de"), ("vaga", r"vaga pretendida|cargo pretendido|vaga de interesse|qual a vaga"),
    ("pretensao", r"pretensao"), ("formacao", r"formacao|escolaridade"), ("turno", r"turno"), ("outros_softwares", r"outros (softwares|programas)"),
    ("empresa", r"^empresa\b"), ("cargo", r"cargo|funcao"), ("tempo", r"tempo de empresa|periodo"), ("nome", r"^nome( completo)?\b"),
)
_CHAVES_DE_ESCOLHA = (("sexo", r"^sexo|genero"), ("pcd", r"deficiencia|pcd"), ("onibus", r"onibus"),
                      ("disponibilidade", r"disponibilidade|inicio imediato"), ("estuda", r"estuda"), ("confirmo", r"confirmo|declaro"))
_DO_EMPREGO = ("empresa", "cargo", "tempo", "referencia", "motivo_saida")

def _dar_chaves(perguntas):
    emprego = 0
    for pergunta in perguntas:
        if pergunta.chave:  # Já veio com o que pede (a assinatura)
            continue
        texto = _sem_acento(pergunta.texto)
        if pergunta.tipo == "escolha":
            nomes = {_sem_acento(o.nome) for o in pergunta.opcoes}
            if nomes & {"basico", "intermediario", "avancado"}:
                pergunta.chave = "nivel:" + pergunta.texto.strip(" :")
            else:
                pergunta.chave = next((chave for chave, padrao in _CHAVES_DE_ESCOLHA if re.search(padrao, texto)), "")
            continue
        if pergunta.tipo == "local_data":
            pergunta.chave = "local_data"
            continue
        chave = next((chave for chave, padrao in _CHAVES_DE_TEXTO if re.search(padrao, texto)), "")
        if chave == "empresa":
            emprego += 1
        if chave in _DO_EMPREGO:
            chave = f"{chave}_{max(emprego, 1)}"
        pergunta.chave = chave
    return perguntas


# --- Os seus dados (Configurações, perfil e currículo) ---
_CABECALHO = re.compile(r"^[A-ZÀ-Ú0-9][A-ZÀ-Ú0-9 &/–-]{3,}$")

def _secao(linhas, padrao):
    """As linhas de uma seção do currículo ('EXPERIÊNCIA PROFISSIONAL'), até o próximo título em maiúsculas."""
    dentro, saida = False, []
    for linha in linhas:
        limpa = linha.strip()
        if _CABECALHO.match(limpa) and "|" not in limpa:
            dentro = bool(re.search(padrao, _sem_acento(limpa)))
            continue
        if dentro and limpa:
            saida.append(limpa)
    return saida

def dados_do_curriculo(texto):
    """O que dá para tirar do texto do currículo, sem IA: contatos, cidade, formação, empregos (cargo | empresa | período) e ferramentas."""
    texto = texto or ""
    linhas = texto.splitlines()
    dados = {}
    telefone = re.search(r"\(?\b\d{2}\)?\s?9?\d{4}[-\s]?\d{4}\b", texto)
    if telefone:
        dados["telefone"] = telefone.group(0).strip()
    email = re.search(REGEX_EMAIL.strip("^$"), texto)
    if email:
        dados["email"] = email.group(0)
    linkedin = re.search(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w%-]+/?", texto, re.I)
    if linkedin:
        dados["linkedin"] = linkedin.group(0).rstrip("/")
    for linha in linhas[:15]:
        cidade = re.search(r"([A-ZÀ-Ú][\wÀ-ú'.]+(?: [\wÀ-ú'.]+){0,3})\s*[–-]\s*(AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO)\b",
                           linha)
        if cidade and "@" not in linha:
            dados["cidade"] = f"{cidade.group(1)} – {cidade.group(2)}"
            break
    empregos = []
    for linha in _secao(linhas, r"experiencia"):
        partes = [p.strip() for p in linha.split("|")]
        if len(partes) >= 3 and not linha.startswith(("▸", "•", "-")):
            empregos.append({"cargo": partes[0], "empresa": partes[1], "tempo": partes[2]})
    dados["empregos"] = empregos
    formacao = []
    for linha in _secao(linhas, r"formacao"):
        if linha.startswith(("▸", "•", "-")):
            continue
        partes = [p.strip() for p in linha.split("·")[0].split("|") if p.strip()]
        if partes:
            formacao.append(f"{partes[0]} – {partes[1]}" + (f" ({partes[2]})" if len(partes) > 2 else "") if len(partes) > 1 else partes[0])
    dados["formacao"] = formacao
    dados["estuda"] = bool(re.search(r"em andamento|cursando|\d+\s*[ºo°]\s*(semestre|periodo|ano)", " ".join(formacao) + " " + texto[:600], re.I))
    ferramentas = [l.lstrip("•▸- ").replace(" / ", "/") for l in _secao(linhas, r"ferramentas|softwares") if l.startswith(("•", "▸", "-"))]
    dados["ferramentas"] = ", ".join(f.split("/")[0] if f.lower().startswith("vercel") else f for f in ferramentas)
    return dados

def idade(data_nascimento, hoje=None):
    """A idade a partir de 'dd/mm/aaaa' (ou '' se a data não está nesse formato)."""
    try:
        nascimento = datetime.strptime((data_nascimento or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return ""
    hoje = hoje or date.today()
    return str(hoje.year - nascimento.year - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day)))

def meus_dados(dados_perfil=None, cfg=None, texto_cv=None, vaga="", hoje=None):
    """Tudo o que o app sabe de você para a ficha: Configurações > Seus dados primeiro, depois o perfil e o currículo."""
    import modules.config_manager as config_mgr  # Imports locais: a leitura do PDF não precisa deles
    import modules.profile_manager as profile_mgr
    cfg = config_mgr.get_config() if cfg is None else cfg
    if dados_perfil is None:
        dados_perfil = profile_mgr.get_profiles_data().get(profile_mgr.get_active_profile_name(), {})
    if texto_cv is None:
        try:
            import modules.curriculo_ia as curriculo_ia
            texto_cv = curriculo_ia.obter_texto_curriculo(dados_perfil.get("curriculo_path"))
        except Exception:
            texto_cv = ""
    cv = dados_do_curriculo(texto_cv)
    hoje = hoje or date.today()
    nascimento = (cfg.get("minha_data_nascimento") or "").strip()
    cidade = (cfg.get("minha_regiao") or "").strip() or cv.get("cidade", "")
    return {"nome": dados_perfil.get("seu_nome_completo", ""), "nome_social": dados_perfil.get("seu_primeiro_nome", ""),
            "email": dados_perfil.get("email_usuario") or cv.get("email", ""), "telefone": (cfg.get("meu_telefone") or "").strip() or cv.get("telefone", ""),
            "cidade": cidade, "endereco": (cfg.get("meu_endereco") or "").strip(), "cep": (cfg.get("meu_cep") or "").strip(),
            "linkedin": (cfg.get("meu_linkedin") or "").strip() or cv.get("linkedin", ""), "data_nascimento": nascimento,
            "idade": idade(nascimento, hoje), "pretensao": (cfg.get("minha_pretensao") or "").strip(),
            "disponibilidade": (cfg.get("minha_disponibilidade") or "").strip(), "vaga": vaga or "",
            "formacao": cv.get("formacao", []), "estuda": cv.get("estuda", False), "empregos": cv.get("empregos", []),
            "outros_softwares": cv.get("ferramentas", ""), "hoje": hoje}

def sugerir(perguntas, dados):
    """Põe em cada pergunta a resposta que os seus dados dão. O que eles não dizem fica vazio, para você responder."""
    for pergunta in perguntas:
        chave = pergunta.chave
        if pergunta.tipo == "escolha":
            nomes = {_sem_acento(o.nome): o.nome for o in pergunta.opcoes}
            if chave == "estuda" and dados.get("estuda") and "sim" in nomes:
                pergunta.resposta = nomes["sim"]
            elif chave == "disponibilidade" and re.search(r"imediat", _sem_acento(dados.get("disponibilidade"))) and "sim" in nomes:
                pergunta.resposta = nomes["sim"]
            continue
        if pergunta.tipo == "local_data":
            hoje = dados.get("hoje") or date.today()
            cidade = re.split(r"\s*[–-]\s*", dados.get("cidade") or "")[0]
            pergunta.resposta = f"{cidade}|{hoje.day}|{MESES[hoje.month - 1]}|{hoje.year}"
            continue
        emprego = re.match(r"(empresa|cargo|tempo)_(\d+)$", chave or "")
        if emprego:
            empregos = dados.get("empregos") or []
            indice = int(emprego.group(2)) - 1
            pergunta.resposta = empregos[indice][emprego.group(1)] if indice < len(empregos) else ""
        elif chave == "formacao":
            pergunta.resposta = "\n".join((dados.get("formacao") or [])[:max(1, len(pergunta.areas))])
        elif chave in ("nome", "nome_social", "email", "telefone", "cidade", "endereco", "cep", "linkedin", "data_nascimento", "idade",
                       "pretensao", "vaga", "outros_softwares"):
            valor = dados.get(chave) or ""
            pergunta.resposta = valor.replace("R$", "").strip() if chave == "pretensao" else valor
    return perguntas


# --- A cópia preenchida ---
_LARGURA_HELVETICA = {**{c: 278 for c in " .,:;'|!il"}, **{c: 333 for c in "frt()-/"}, **{c: 500 for c in "Jcksvxyz"},
                      **{c: 611 for c in "FTZ"}, **{c: 833 for c in "mMw"}, "W": 944, "@": 1015}

def _largura(texto, tamanho):
    total = 0
    for letra in texto:
        total += _LARGURA_HELVETICA.get(letra, 667 if letra.isupper() else 556)
    return total / 1000 * tamanho

def _texto_pdf(texto):
    bruto = texto.encode("cp1252", "replace").decode("latin-1")
    return bruto.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

def _destino(caminho):
    base, _ = os.path.splitext(caminho)
    destino, numero = f"{base} - preenchida.pdf", 2
    while os.path.exists(destino):
        destino, numero = f"{base} - preenchida ({numero}).pdf", numero + 1
    return destino

def _limpo(texto):
    """Sem travessão (a Helvetica do formulário desenha '–' com espaço sobrando) nem espaços repetidos."""
    return re.sub(r"\s+", " ", (texto or "").replace("–", "-").replace("—", "-")).strip()

def _respostas_por_area(pergunta):
    if pergunta.tipo == "data":
        partes = [_limpo(p) for p in (pergunta.resposta or "").split("/")]
        return (partes + ["", "", ""])[:3]
    if pergunta.tipo == "local_data":
        partes = [_limpo(p) for p in (pergunta.resposta or "").split("|")]
        return (partes + ["", "", "", ""])[:4]
    if len(pergunta.areas) == 1:
        return ["; ".join(_limpo(l) for l in (pergunta.resposta or "").split("\n") if l.strip())]
    # Várias linhas para escrever ('Qual a sua formação?' tem duas): o texto continua na linha de baixo, em vez de a letra encolher
    texto = "; ".join(_limpo(l) for l in (pergunta.resposta or "").split("\n") if l.strip())
    palavras = re.findall(r"\([^)]*\)[;,.]?|\S+", texto)  # O que está entre parênteses não se quebra: '(8º semestre - em andamento)'
    saida, tamanho = [], min(10.0, pergunta.tamanho)
    for indice, area in enumerate(pergunta.areas):
        if indice == len(pergunta.areas) - 1:
            saida.append(" ".join(palavras))
            break
        linha = []
        while palavras and _largura(" ".join(linha + [palavras[0]]), tamanho) <= area[2] - area[0] - 4:
            linha.append(palavras.pop(0))
        saida.append(" ".join(linha))
    return (saida + [""] * len(pergunta.areas))[:len(pergunta.areas)]

class _Gravador:
    def __init__(self, caminho):
        self.escritor = PdfWriter(clone_from=caminho)
        self.helvetica = self.escritor._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/Encoding"): NameObject("/WinAnsiEncoding")}))
        self.campos = ArrayObject()
        self.nomes = set()

    def _aparencia(self, largura, altura, valor, tamanho, centro):
        x = max(0.5, (largura - _largura(valor, tamanho)) / 2) if centro else 1.5
        y = max(0.5, (altura - tamanho * 0.7) / 2)
        conteudo = (f"/Tx BMC q BT /Helv {tamanho:.2f} Tf {COR_DA_RESPOSTA} rg {x:.2f} {y:.2f} Td ({_texto_pdf(valor)}) Tj ET Q EMC")
        fluxo = DecodedStreamObject()
        fluxo.set_data(conteudo.encode("latin-1"))
        fluxo.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
                      NameObject("/BBox"): ArrayObject([FloatObject(0), FloatObject(0), FloatObject(round(largura, 2)), FloatObject(round(altura, 2))]),
                      NameObject("/Resources"): DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/Helv"): self.helvetica})})})
        return self.escritor._add_object(fluxo)

    def campo(self, numero_pagina, nome, retangulo, valor, tamanho, centro=False):
        nome = re.sub(r"[.\s]+", " ", nome).strip()[:60] or "campo"
        unico, numero = nome, 2
        while unico in self.nomes:
            unico, numero = f"{nome} ({numero})", numero + 1
        self.nomes.add(unico)
        x0, y0, x1, y1 = retangulo
        largura, altura = x1 - x0, y1 - y0
        while valor and tamanho > 6 and _largura(valor, tamanho) > largura - 3:  # Resposta comprida: a letra diminui para caber
            tamanho -= 0.5
        pagina = self.escritor.pages[numero_pagina]
        widget = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"), NameObject("/FT"): NameObject("/Tx"),
            NameObject("/T"): TextStringObject(unico), NameObject("/V"): TextStringObject(valor or ""),
            NameObject("/Rect"): ArrayObject([FloatObject(round(v, 2)) for v in (x0, y0, x1, y1)]),
            NameObject("/DA"): TextStringObject(f"/Helv {tamanho:.2f} Tf {COR_DA_RESPOSTA} rg"), NameObject("/F"): NumberObject(4),
            NameObject("/Q"): NumberObject(1 if centro else 0), NameObject("/MK"): DictionaryObject(),
            NameObject("/P"): pagina.indirect_reference})
        if valor:
            widget[NameObject("/AP")] = DictionaryObject({NameObject("/N"): self._aparencia(largura, altura, valor, tamanho, centro)})
        referencia = self.escritor._add_object(widget)
        anotacoes = pagina.get("/Annots")
        if anotacoes is None:
            pagina[NameObject("/Annots")] = ArrayObject([referencia])
        else:
            _valor(anotacoes).append(referencia)
        self.campos.append(referencia)

    def salvar(self, destino):
        self.escritor.root_object[NameObject("/AcroForm")] = self.escritor._add_object(DictionaryObject({
            NameObject("/Fields"): self.campos, NameObject("/NeedAppearances"): BooleanObject(True),
            NameObject("/DA"): TextStringObject("/Helv 0 Tf 0 g"),
            NameObject("/DR"): DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/Helv"): self.helvetica})})}))
        with open(destino, "wb") as arquivo:
            self.escritor.write(arquivo)
        return destino

def gerar(caminho, perguntas, destino=None):
    """Grava a cópia preenchida ao lado da ficha original (ou em `destino`) e devolve o caminho. Cada resposta vira um campo editável."""
    if PdfReader(caminho).get_fields():
        return _preencher_campos(caminho, perguntas, destino or _destino(caminho))
    gravador = _Gravador(caminho)
    for numero, pergunta in enumerate(perguntas, 1):
        if pergunta.tipo == "escolha":
            for opcao in pergunta.opcoes:
                b = opcao.bolinha
                marcada = "X" if _sem_acento(opcao.nome) == _sem_acento(pergunta.resposta) else ""
                gravador.campo(b.pagina, f"{numero:02d} {pergunta.texto} {opcao.nome}", (b.x - b.raio, b.y - b.raio, b.x + b.raio, b.y + b.raio),
                               marcada, max(6.0, b.raio * 1.5), centro=True)
            continue
        for indice, (area, valor) in enumerate(zip(pergunta.areas, _respostas_por_area(pergunta)), 1):
            sufixo = f" {indice}" if len(pergunta.areas) > 1 else ""
            gravador.campo(pergunta.pagina, f"{numero:02d} {pergunta.texto}{sufixo}", area, valor, min(10.0, pergunta.tamanho),
                           centro=pergunta.tipo in ("data", "local_data") and indice > 1)
    return gravador.salvar(destino or _destino(caminho))

def _preencher_campos(caminho, perguntas, destino):
    escritor = PdfWriter(clone_from=caminho)
    valores = {}
    for pergunta in perguntas:
        if pergunta.tipo == "escolha":
            if pergunta.resposta:
                valores[pergunta.texto] = "/" + pergunta.opcoes[0].nome
        elif pergunta.resposta:
            valores[pergunta.texto] = pergunta.resposta.replace("\n", " ")
    for pagina in escritor.pages:
        nomes_da_pagina = {}
        for anotacao in _valor(pagina.get("/Annots")) or []:
            campo = _valor(anotacao)
            rotulo = str(campo.get("/TU") or campo.get("/T") or "")
            nome = str(campo.get("/T") or "")
            if rotulo in valores and nome:
                nomes_da_pagina[nome] = valores[rotulo]
        if nomes_da_pagina:
            escritor.update_page_form_field_values(pagina, nomes_da_pagina, auto_regenerate=False)
    escritor.set_need_appearances_writer(True)
    with open(destino, "wb") as arquivo:
        escritor.write(arquivo)
    return destino

def preencher_ficha(caminho, vaga="", dados=None):
    """Lê a ficha, sugere as respostas e devolve as perguntas (para você revisar antes de gerar a cópia)."""
    perguntas = perguntas_da_ficha(caminho)
    return sugerir(perguntas, dados if dados is not None else meus_dados(vaga=vaga))

def faltando(perguntas):
    """As perguntas que ficaram sem resposta (para você responder)."""
    return [p for p in perguntas if not (p.resposta or "").replace("|", "").replace("/", "").strip()]
