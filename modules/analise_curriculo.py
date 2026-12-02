"""Confere o PDF do currículo do jeito que um sistema de recrutamento lê: extrai o texto e vê se o que importa aparece. Não existe nota universal de ATS, e cada
empresa usa um sistema: o app mostra o que achou, sem prometer aprovação em lugar nenhum."""
import os
import re
from collections import Counter

from .utils import REGEX_EMAIL, extrair_telefones, remover_acentos

OK, ATENCAO, PROBLEMA = "OK", "Atenção", "Problema"
TAMANHO_MAXIMO_MB = 5
TEXTO_MINIMO = 200
PAGINAS_RECOMENDADAS = 2
LINHA_REPETIDA_MINIMA = 25
SECOES = {"Experiência": r"experi[eê]ncias?|hist[oó]rico profissional", "Formação": r"forma[cç][aã]o|escolaridade|educa[cç][aã]o", "Habilidades": r"habilidades|compet[eê]ncias|conhecimentos|tecnologias"}
_CARACTERE_QUEBRADO = re.compile("[�-]|\\(cid:\\d+\\)")


def ler_pdf(caminho):
    """(texto de cada página). Lista vazia se o arquivo não abre."""
    from pypdf import PdfReader
    try:
        return [pagina.extract_text() or "" for pagina in PdfReader(caminho).pages]
    except Exception:
        return []

def _sem_acentos(texto):
    return remover_acentos(texto).lower()

def _secoes_achadas(texto):
    return {nome: bool(re.search(rf"(?im)^\W*(?:{remover_acentos(padrao)})\b", _sem_acentos(texto))) for nome, padrao in SECOES.items()}

def _repetidas(texto):
    linhas = Counter(l.strip() for l in texto.splitlines() if len(l.strip()) >= LINHA_REPETIDA_MINIMA)
    return [linha for linha, vezes in linhas.items() if vezes > 1]

def analisar(caminho, faltando=()):
    """[(situação, item, detalhe)]. `faltando`: palavras do anúncio que não estão no currículo."""
    if not caminho or not os.path.isfile(caminho):
        return [(PROBLEMA, "Arquivo", "o currículo não foi encontrado")]
    achados = []
    tamanho = os.path.getsize(caminho) / (1024 * 1024)
    achados.append((OK, "Tamanho", f"{tamanho:.1f} MB") if tamanho <= TAMANHO_MAXIMO_MB else (ATENCAO, "Tamanho", f"{tamanho:.1f} MB: alguns sites recusam arquivos grandes"))
    paginas = ler_pdf(caminho)
    texto = "\n".join(paginas)
    if len(texto.strip()) < TEXTO_MINIMO:
        return achados + [(PROBLEMA, "Texto selecionável", "quase nenhum texto foi lido: parece imagem. Sistemas automáticos não conseguem ler este PDF")]
    achados.append((OK, "Texto selecionável", f"{len(texto.split())} palavras lidas"))
    achados.append((OK, "Páginas", str(len(paginas))) if len(paginas) <= PAGINAS_RECOMENDADAS else (ATENCAO, "Páginas", f"{len(paginas)} páginas: duas costumam bastar"))
    quebrados = len(_CARACTERE_QUEBRADO.findall(texto))
    achados.append((OK, "Caracteres", "nada quebrado") if not quebrados else (ATENCAO, "Caracteres", f"{quebrados} caractere(s) quebrado(s): a fonte pode não estar embutida"))
    faltam = [nome for nome, achada in _secoes_achadas(texto).items() if not achada]
    achados.append((OK, "Seções", "experiência, formação e habilidades") if not faltam else (ATENCAO, "Seções", f"não reconheci: {', '.join(faltam)}. Use títulos simples"))
    contatos = [nome for nome, achado in (("e-mail", re.search(REGEX_EMAIL, texto)), ("telefone", extrair_telefones(texto))) if achado]
    achados.append((OK, "Contato", "e-mail e telefone") if len(contatos) == 2 else (PROBLEMA, "Contato", f"só achei {', '.join(contatos) or 'nenhum'}: recrutador precisa do e-mail e do telefone"))
    repetidas = _repetidas(texto)
    if repetidas:
        achados.append((ATENCAO, "Repetição", f"linha repetida: {repetidas[0][:60]}"))
    if faltando:
        achados.append((ATENCAO, "Palavras da vaga", f"o anúncio cita e o currículo não: {', '.join(faltando[:8])}. Só acrescente o que for verdade"))
    return achados

def problemas(achados):
    return [f"{item}: {detalhe}" for situacao, item, detalhe in achados if situacao == PROBLEMA]

def texto(achados):
    return "\n".join(f"{situacao:<8} {item}: {detalhe}" for situacao, item, detalhe in achados) + "\n\nIsto é uma conferência técnica do arquivo. Não existe aprovação garantida em nenhum sistema de recrutamento."
