"""Meus documentos: lista dos arquivos que as empresas costumam pedir, com a data e a impressão digital de cada um. O app guarda só o endereço do arquivo, não uma cópia,
e nunca anexa documento sozinho: quando o anúncio pede algo, ele avisa que você tem e quem decide é você."""
import hashlib
import os
import re

from .utils import print_log
import modules.candidaturas as cand_db

CATEGORIAS = ("Currículo", "Certificado", "Escolaridade", "Identificação", "Portfólio", "Outro")
EXTENSOES = (".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx")
TAMANHO_DO_PEDACO = 65_536
SEM_ARQUIVO, MUDOU, CERTO = "Arquivo não encontrado", "Arquivo mudou", "Em dia"
# O que o anúncio pode pedir e a categoria que atende
PEDIDOS = (("Certificado", r"(?i)\bcertificad[oa]s?\b"), ("Escolaridade", r"(?i)\b(?:diploma|comprovante de escolaridade|hist[óo]rico (?:escolar|acad[êe]mico))\b"),
           ("Identificação", r"(?i)\b(?:rg|cpf|cnh|documento com foto|carteira de trabalho|ctps)\b"), ("Portfólio", r"(?i)\bportf[óo]lio\b"))


def _impressao_digital(caminho):
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for pedaco in iter(lambda: arquivo.read(TAMANHO_DO_PEDACO), b""):
            resumo.update(pedaco)
    return resumo.hexdigest()

def adicionar(caminho, categoria, nome=""):
    """Cadastra o arquivo. Retorna o id. Erro de cadastro vem como ValueError, com a explicação."""
    if not os.path.isfile(caminho):
        raise ValueError("Arquivo não encontrado.")
    if not caminho.lower().endswith(EXTENSOES):
        raise ValueError(f"Use um destes formatos: {', '.join(EXTENSOES)}.")
    if categoria not in CATEGORIAS:
        raise ValueError("Escolha a categoria do documento.")
    sha = _impressao_digital(caminho)
    if any(d["sha256"] == sha for d in cand_db.documentos_listar()):
        raise ValueError("Este arquivo já está na lista.")
    return cand_db.documento_salvar(None, nome=(nome or os.path.basename(caminho)).strip(), categoria=categoria, caminho=os.path.abspath(caminho), sha256=sha,
                                    tamanho=os.path.getsize(caminho), atualizado_em=cand_db.agora())

def situacao(documento):
    """Sem conferir, o arquivo pode ter sumido ou mudado sem você perceber. Pasta sem permissão conta como não encontrado."""
    try:
        return CERTO if _impressao_digital(documento["caminho"]) == documento["sha256"] else MUDOU
    except OSError:
        return SEM_ARQUIVO

def atualizar(documento_id):
    """Você confirmou a versão nova do arquivo."""
    documento = cand_db.documento_obter(documento_id)
    try:
        sha = _impressao_digital(documento["caminho"])
    except OSError as e:
        raise ValueError("Arquivo não encontrado.") from e
    cand_db.documento_salvar(documento_id, sha256=sha, tamanho=os.path.getsize(documento["caminho"]), atualizado_em=cand_db.agora())

def remover(documento_id):
    """Sai da lista. O arquivo continua na pasta."""
    cand_db.documento_excluir(documento_id)
    print_log("Documento removido da lista. O arquivo continua no computador.")

def pedidos_do_anuncio(texto):
    return [categoria for categoria, padrao in PEDIDOS if re.search(padrao, texto or "")]

def sugestoes(texto):
    """[(o que o anúncio pede, [documentos que você tem])]."""
    documentos = cand_db.documentos_listar()
    return [(categoria, [d for d in documentos if d["categoria"] == categoria]) for categoria in pedidos_do_anuncio(texto)]

def texto_das_sugestoes(texto):
    linhas = [f"{categoria}: {', '.join(d['nome'] for d in docs) if docs else 'você não cadastrou nenhum'}" for categoria, docs in sugestoes(texto)]
    return "O anúncio pede documentos. " + "; ".join(linhas) + "." if linhas else ""
