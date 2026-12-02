"""Relatórios: planilha em Excel, relatório em PDF e o relatório do projeto para o portfólio (sem dados de recrutadores)."""
import ast
import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from datetime import datetime

import modules.candidaturas as cand_db
import modules.registro_envios as registro_envios
import modules.documentos as documentos

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFESTO = "manifesto.json"
NOME_DO_BANCO = "candidaturas.db"
_COLUNAS_DO_PDF = (("Enviada em", 58), ("Empresa", 98), ("Vaga", 120), ("Canal", 52), ("Status", 62), ("Nota", 28), ("Contato", 77))


def _entrevistas():
    linhas = [["Quando", "Empresa", "Vaga", "Modalidade", "Local", "Status"]]
    for e in cand_db.proximas_entrevistas(limite=1000):
        linhas.append([e.get("data_hora"), e.get("empresa"), e.get("vaga"), e.get("modalidade"), e.get("local"), e.get("status")])
    return linhas

def _empresas():
    return [["Empresa", "Candidaturas", "Respostas", "Entrevistas", "Última candidatura"]] + [
        [e["empresa"], e["candidaturas"], e["respostas"], e["entrevistas"], e["ultima"]] for e in cand_db.empresas()]

def exportar_xlsx(caminho):
    """Planilha do Excel com as candidaturas, as próximas entrevistas e as empresas. Retorna quantas candidaturas."""
    linhas = cand_db.linhas_da_planilha()
    documentos.escrever_xlsx(caminho, {"Candidaturas": linhas, "Entrevistas": _entrevistas(), "Empresas": _empresas()})
    return len(linhas) - 1

def exportar_pdf(caminho):
    """Relatório em PDF: números da busca por emprego e a lista das candidaturas. Retorna quantas candidaturas."""
    linhas = cand_db.linhas_da_planilha()
    cabecalho = linhas[0]
    tabela = [[c for c, _ in _COLUNAS_DO_PDF]]
    for linha in linhas[1:]:
        dados = dict(zip(cabecalho, linha))
        tabela.append([str(dados["Enviada em"])[:10], dados["Empresa"], dados["Vaga"], dados["Canal"], dados["Status"],
                       dados["Compatibilidade"], dados["Contato"]])
    funil = cand_db.resumo_funil()
    blocos = [("titulo", "Candidaturas"), ("texto", f"Gerado em {datetime.now():%d/%m/%Y %H:%M}."),
              ("subtitulo", "Resumo"), ("texto", f"Total: {funil['total']}. Taxa de resposta: {funil['taxa_resposta']}%."),
              ("subtitulo", "Lista"), ("tabela", ([l for _, l in _COLUNAS_DO_PDF], tabela))]
    documentos.escrever_pdf(caminho, blocos, "Candidaturas")
    return len(linhas) - 1

def exportar_tudo(caminho):
    """Um .zip com o banco, o registro do que foi enviado, os modelos e os bloqueios, para levar a outro computador. Senhas e chaves ficam de fora."""
    pasta_dados = os.path.dirname(os.path.abspath(cand_db._caminho_db))
    with tempfile.TemporaryDirectory() as temporaria, zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as pacote:
        copia = cand_db.fazer_backup(temporaria, manter=0)
        pacote.write(copia, NOME_DO_BANCO)
        pacote.writestr(MANIFESTO, json.dumps({"versao_do_banco": cand_db.VERSAO_ESQUEMA, "sha256_do_banco": _sha256(copia), "candidaturas": cand_db.resumo_funil()["total"],
                                               "gerado_em": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False, indent=1))
        for nome in ("email_templates.json", "blocked_emails.json"):
            if os.path.isfile(os.path.join(pasta_dados, nome)):
                pacote.write(os.path.join(pasta_dados, nome), nome)
        pasta_registro = os.path.join(pasta_dados, registro_envios.PASTA)
        for nome in sorted(os.listdir(pasta_registro)) if os.path.isdir(pasta_registro) else ():
            pacote.write(os.path.join(pasta_registro, nome), f"{registro_envios.PASTA}/{nome}")
    return caminho

def _sha256(caminho):
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for pedaco in iter(lambda: arquivo.read(65_536), b""):
            resumo.update(pedaco)
    return resumo.hexdigest()

def conferir_pacote(caminho, pasta):
    """Abre o pacote em `pasta` e confere tudo antes de mexer em qualquer coisa. Retorna o manifesto, ou ValueError com a explicação."""
    try:
        with zipfile.ZipFile(caminho) as pacote:
            manifesto = json.loads(pacote.read(MANIFESTO))
            pacote.extract(NOME_DO_BANCO, pasta)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        raise ValueError("este arquivo não é um pacote exportado pelo AutoCandidato.") from e
    banco = os.path.join(pasta, NOME_DO_BANCO)
    if _sha256(banco) != manifesto.get("sha256_do_banco"):
        raise ValueError("o banco dentro do pacote não confere: o arquivo foi alterado ou está corrompido.")
    if manifesto.get("versao_do_banco", 0) > cand_db.VERSAO_ESQUEMA:
        raise ValueError("o pacote é de uma versão mais nova do app.")
    problema = cand_db.conferir_backup(banco)
    if problema:
        raise ValueError(problema)
    return manifesto

def importar_tudo(caminho):
    """Traz os dados de um pacote exportado. Antes, guarda uma cópia do estado atual. Só entram o banco, o registro dos envios, os modelos e os bloqueios. Retorna o caminho dessa cópia."""
    pasta_dados = os.path.dirname(os.path.abspath(cand_db._caminho_db))
    with tempfile.TemporaryDirectory() as temporaria:
        conferir_pacote(caminho, temporaria)
        preventiva = cand_db.restaurar_backup(os.path.join(temporaria, NOME_DO_BANCO))
        with zipfile.ZipFile(caminho) as pacote:
            for nome in pacote.namelist():
                base = os.path.basename(nome)
                if nome in ("email_templates.json", "blocked_emails.json") or (nome == f"{registro_envios.PASTA}/{base}" and base):  # Nada de caminho estranho dentro do zip
                    destino = os.path.join(pasta_dados, *nome.split("/"))
                    os.makedirs(os.path.dirname(destino), exist_ok=True)
                    with pacote.open(nome) as origem, open(destino, "wb") as arquivo:
                        shutil.copyfileobj(origem, arquivo)
    return preventiva

def exportar(caminho):
    """Escolhe o formato pela extensão do arquivo. Retorna quantas candidaturas foram exportadas."""
    extensao = os.path.splitext(caminho)[1].lower()
    return {".xlsx": exportar_xlsx, ".pdf": exportar_pdf}.get(extensao, cand_db.exportar_csv)(caminho)


# --- Portfólio ---
def _modulos():
    """[(arquivo, linhas, primeira frase da documentação)] dos módulos do app."""
    pasta = os.path.join(RAIZ, "modules")
    if not os.path.isdir(pasta):
        return []  # App empacotado: o código não vem em arquivos .py
    modulos = []
    for nome in sorted(n for n in os.listdir(pasta) if n.endswith(".py") and n != "__init__.py"):
        with open(os.path.join(pasta, nome), encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        descricao = (ast.get_docstring(ast.parse(fonte)) or "").split("\n")[0]
        modulos.append((nome, fonte.count("\n") + 1, descricao))
    return modulos

def _testes():
    """(arquivos de teste, testes). 0 se a pasta de testes não existir (app empacotado)."""
    pasta = os.path.join(RAIZ, "tests")
    if not os.path.isdir(pasta):
        return 0, 0
    arquivos = [n for n in os.listdir(pasta) if n.startswith("test_") and n.endswith(".py")]
    total = 0
    for nome in arquivos:
        with open(os.path.join(pasta, nome), encoding="utf-8") as arquivo:
            total += arquivo.read().count("    def test_")
    return len(arquivos), total

def relatorio_portfolio(versao=""):
    """Relatório em Markdown para o GitHub: números agregados e arquitetura. Nada de nomes, e-mails ou telefones."""
    funil = cand_db.resumo_funil()
    desempenho = cand_db.desempenho()
    recebidas = len(cand_db.listar_vagas_recebidas(limite=100000))
    arquivos, testes = _testes()
    modulos = _modulos()
    linhas = [f"# AutoCandidato{' ' + versao if versao else ''}: relatório do projeto", "",
              f"Gerado em {datetime.now():%d/%m/%Y}. Só números agregados: sem nomes, e-mails ou telefones.", "",
              "## Uso real", "", f"- Vagas processadas: {recebidas}", f"- Candidaturas: {funil['total']}",
              f"- Taxa de resposta: {funil['taxa_resposta']}%", ""]
    for titulo, grupo in (("Por canal", desempenho["por_canal"]), ("Por tipo de vaga", desempenho["por_tipo"])):
        if grupo:
            linhas += [f"### {titulo}", "", "| Grupo | Candidaturas | Respostas | Taxa |", "| --- | ---: | ---: | ---: |"]
            linhas += [f"| {nome} | {total} | {respostas} | {round(100 * respostas / total, 1) if total else 0}% |" for nome, total, respostas in grupo]
            linhas.append("")
    motivos = cand_db.motivos_de_recusa()
    if motivos:
        linhas += ["### Motivos de recusa", ""] + [f"- {motivo}: {n}" for motivo, n in motivos.items()] + [""]
    linhas += ["## Engenharia", "", f"- Módulos: {len(modulos)}, com {sum(m[1] for m in modulos)} linhas de Python",
               f"- Testes automatizados: {testes}, em {arquivos} arquivos", "- Banco SQLite com migração automática de versão",
               "- Integrações: WhatsApp Web (Selenium), Gmail (SMTP e IMAP), Gemini, Claude e API oficial do LinkedIn", "",
               "| Módulo | Linhas | Função |", "| --- | ---: | --- |"]
    linhas += [f"| `{nome}` | {total} | {descricao} |" for nome, total, descricao in modulos]
    return "\n".join(linhas) + "\n"
