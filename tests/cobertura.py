"""Cobertura dos testes sem biblioteca nova: usa o sys.monitoring do Python para ver quais linhas de modules/ rodaram. Uso: python tests/cobertura.py
Grava docs/cobertura.md e docs/cobertura.json. A suíte fica um pouco mais lenta só enquanto mede."""
import json
import os
import sys
import unittest
from datetime import date

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULOS = os.path.join(RAIZ, "modules")
FERRAMENTA = sys.monitoring.COVERAGE_ID


def linhas_executaveis(codigo):
    """As linhas do código e das funções dentro dele."""
    linhas = {linha for _, _, linha in codigo.co_lines() if linha}
    for constante in codigo.co_consts:
        if hasattr(constante, "co_lines"):
            linhas |= linhas_executaveis(constante)
    return linhas

def medir_arquivos(executadas):
    """{nome: (linhas cobertas, linhas executáveis)} de cada módulo."""
    resultado = {}
    for nome in sorted(os.listdir(MODULOS)):
        if nome.endswith(".py") and nome != "__init__.py":
            caminho = os.path.join(MODULOS, nome)
            with open(caminho, encoding="utf-8") as arquivo:
                todas = linhas_executaveis(compile(arquivo.read(), caminho, "exec"))
            resultado[nome] = (len(todas & executadas.get(os.path.normcase(caminho), set())), len(todas))
    return resultado

def porcentagem(cobertas, total):
    return round(100 * cobertas / total) if total else 100

def main():
    executadas = {}

    def ao_rodar_linha(codigo, linha):
        caminho = os.path.normcase(codigo.co_filename)
        if caminho.startswith(os.path.normcase(MODULOS)):
            executadas.setdefault(caminho, set()).add(linha)
        return sys.monitoring.DISABLE  # Cada linha só precisa ser vista uma vez: é o que deixa a medição rápida

    sys.path.insert(0, os.path.join(RAIZ, "tests"))
    sys.monitoring.use_tool_id(FERRAMENTA, "cobertura")
    sys.monitoring.register_callback(FERRAMENTA, sys.monitoring.events.LINE, ao_rodar_linha)
    sys.monitoring.set_events(FERRAMENTA, sys.monitoring.events.LINE)
    os.chdir(os.path.join(RAIZ, "tests"))
    resultado = unittest.TextTestRunner(verbosity=0).run(unittest.TestLoader().discover(".", "test_*.py"))
    sys.monitoring.set_events(FERRAMENTA, 0)
    sys.monitoring.free_tool_id(FERRAMENTA)

    medidos = medir_arquivos(executadas)
    cobertas, total = sum(m[0] for m in medidos.values()), sum(m[1] for m in medidos.values())
    dados = {"data": date.today().isoformat(), "total": porcentagem(cobertas, total), "testes": resultado.testsRun, "falhas": len(resultado.failures) + len(resultado.errors),
             "modulos": {nome: porcentagem(*m) for nome, m in medidos.items()}}
    with open(os.path.join(RAIZ, "docs", "cobertura.json"), "w", encoding="utf-8", newline="\n") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)
    with open(os.path.join(RAIZ, "docs", "cobertura.md"), "w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(f"# Cobertura dos testes\n\n{dados['total']}% das linhas de `modules/`, em {dados['testes']} testes ({dados['data']}).\n\n| Módulo | Cobertura |\n| --- | ---: |\n")
        arquivo.writelines(f"| `{nome}` | {valor}% |\n" for nome, valor in sorted(dados["modulos"].items(), key=lambda par: par[1]))
    print(f"Cobertura: {dados['total']}% ({cobertas} de {total} linhas), {dados['testes']} testes, {dados['falhas']} falha(s).")
    return dados["falhas"]


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
