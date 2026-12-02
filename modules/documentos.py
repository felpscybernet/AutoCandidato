"""Gera planilhas (.xlsx) e PDFs só com a biblioteca padrão do Python: nada de pacote novo que o Windows possa bloquear."""
import re
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape

MARGEM, LARGURA_A4, ALTURA_A4 = 50, 595, 842
LARGURA_UTIL = LARGURA_A4 - 2 * MARGEM
ESTILOS = {"titulo": (16, True, 10), "subtitulo": (12, True, 7), "texto": (10, False, 4), "pequeno": (8, False, 2)}
LARGURA_MEDIA_DA_LETRA = 0.5  # Em relação ao tamanho da fonte (Helvetica); serve para quebrar as linhas


# --- Planilha ---
def _coluna(indice):
    nome = ""
    indice += 1
    while indice:
        indice, resto = divmod(indice - 1, 26)
        nome = chr(65 + resto) + nome
    return nome

def _celula(valor, referencia, estilo):
    if valor is None or valor == "":
        return ""
    if isinstance(valor, bool):
        valor = "Sim" if valor else "Não"
    if isinstance(valor, (int, float)):
        return f'<c r="{referencia}" s="{estilo}"><v>{valor}</v></c>'
    texto = escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(valor)))
    return f'<c r="{referencia}" s="{estilo}" t="inlineStr"><is><t xml:space="preserve">{texto}</t></is></c>'

def _aba(linhas):
    colunas = max((len(l) for l in linhas), default=1)
    larguras = [min(60, max([len(str(l[i])) if i < len(l) and l[i] is not None else 0 for l in linhas] + [8]) + 2) for i in range(colunas)]
    corpo = "".join(f'<row r="{n}">' + "".join(_celula(v, f"{_coluna(i)}{n}", 1 if n == 1 else 0) for i, v in enumerate(linha)) + "</row>"
                    for n, linha in enumerate(linhas, 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            "<cols>" + "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(larguras)) + "</cols>"
            f"<sheetData>{corpo}</sheetData>"
            + (f'<autoFilter ref="A1:{_coluna(colunas - 1)}{len(linhas)}"/>' if linhas else "") + "</worksheet>")

def escrever_xlsx(caminho, abas):
    """abas: {nome da aba: [linhas]}, com o cabeçalho na primeira linha."""
    nomes = [re.sub(r"[\[\]:*?/\\]", " ", nome)[:31] for nome in abas]
    planilhas = "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>' for i, n in enumerate(nomes, 1))
    relacoes = "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                       f'Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(nomes) + 1))
    tipos = "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                    'spreadsheetml.worksheet+xml"/>' for i in range(1, len(nomes) + 1))
    cabecalho = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    arquivos = {
        "[Content_Types].xml": cabecalho + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            + tipos + "</Types>",
        "_rels/.rels": cabecalho + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": cabecalho + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            f'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{planilhas}</sheets></workbook>',
        "xl/_rels/workbook.xml.rels": cabecalho + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + relacoes + f'<Relationship Id="rId{len(nomes) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/></Relationships>',
        "xl/styles.xml": cabecalho + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs></styleSheet>',
    }
    for i, linhas in enumerate(abas.values(), 1):
        arquivos[f"xl/worksheets/sheet{i}.xml"] = _aba(linhas)
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as pacote:
        for nome, conteudo in arquivos.items():
            pacote.writestr(nome, conteudo)


# --- PDF ---
def _em_bytes(texto):
    """Texto no formato da fonte padrão do PDF (acentos sim; emoji e símbolos raros somem)."""
    limpo = str(texto or "").encode("cp1252", "ignore").decode("cp1252")
    return limpo.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("cp1252")

def _largura(texto, tamanho):
    return len(texto) * tamanho * LARGURA_MEDIA_DA_LETRA

def _quebrar(texto, tamanho, largura=LARGURA_UTIL):
    linhas = []
    for paragrafo in str(texto or "").split("\n"):
        atual = ""
        for palavra in paragrafo.split():
            tentativa = f"{atual} {palavra}".strip()
            if _largura(tentativa, tamanho) > largura and atual:
                linhas.append(atual)
                atual = palavra
            else:
                atual = tentativa
        linhas.append(atual)
    return linhas

def _cortar(texto, tamanho, largura):
    texto = " ".join(str(texto if texto is not None else "").split())
    limite = int(largura / (tamanho * LARGURA_MEDIA_DA_LETRA))
    return texto if len(texto) <= limite else texto[:max(1, limite - 1)] + "..."

class _Pagina:
    def __init__(self):
        self.comandos = []
        self.y = ALTURA_A4 - MARGEM

    def escrever(self, texto, x, tamanho, negrito=False):
        self.comandos.append(b"BT /F%d %d Tf %d %.1f Td (" % (2 if negrito else 1, tamanho, x, self.y) + _em_bytes(texto) + b") Tj ET")

def _paginar(blocos):
    paginas = [_Pagina()]

    def espaco(altura):
        if paginas[-1].y - altura < MARGEM:
            paginas.append(_Pagina())

    for estilo, conteudo in blocos:
        if estilo == "tabela":
            larguras, linhas = conteudo
            for n, linha in enumerate(linhas):
                espaco(13)
                x = MARGEM
                for largura, valor in zip(larguras, linha):
                    paginas[-1].escrever(_cortar(valor, 8, largura - 6), x, 8, n == 0)
                    x += largura
                paginas[-1].y -= 13
            paginas[-1].y -= 8
            continue
        tamanho, negrito, depois = ESTILOS[estilo]
        for linha in _quebrar(conteudo, tamanho):
            espaco(tamanho * 1.4)
            if linha:
                paginas[-1].escrever(linha, MARGEM, tamanho, negrito)
            paginas[-1].y -= tamanho * 1.4
        paginas[-1].y -= depois
    return paginas

def escrever_pdf(caminho, blocos, titulo=""):
    """blocos: [(estilo, texto)], com estilo 'titulo', 'subtitulo', 'texto' ou 'pequeno', ou ('tabela', (larguras, linhas)),
    em que a primeira linha é o cabeçalho."""
    paginas = _paginar(blocos)
    primeiro_da_pagina = 5
    objetos = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    }
    filhos = []
    for i, pagina in enumerate(paginas):
        numero = primeiro_da_pagina + 2 * i
        filhos.append(f"{numero} 0 R".encode())
        conteudo = b"\n".join(pagina.comandos)
        objetos[numero] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                           b"/Contents %d 0 R >>" % (LARGURA_A4, ALTURA_A4, numero + 1))
        objetos[numero + 1] = b"<< /Length %d >>\nstream\n" % len(conteudo) + conteudo + b"\nendstream"
    objetos[2] = b"<< /Type /Pages /Kids [" + b" ".join(filhos) + b"] /Count %d >>" % len(paginas)
    info = max(objetos) + 1
    objetos[info] = (b"<< /Title (" + _em_bytes(titulo) + b") /Producer (AutoCandidato) /CreationDate (D:" +
                     datetime.now().strftime("%Y%m%d%H%M%S").encode() + b") >>")
    saida, posicoes = bytearray(b"%PDF-1.4\n"), {}
    for numero in sorted(objetos):
        posicoes[numero] = len(saida)
        saida += b"%d 0 obj\n" % numero + objetos[numero] + b"\nendobj\n"
    inicio = len(saida)
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % (info + 1)
    for numero in range(1, info + 1):
        saida += b"%010d 00000 n \n" % posicoes[numero]
    saida += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (info + 1, info, inicio)
    with open(caminho, "wb") as arquivo:
        arquivo.write(saida)
