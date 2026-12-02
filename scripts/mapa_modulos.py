"""Mapa dos módulos do AutoCandidato, gerado do próprio código: lê os imports de cada arquivo com ast e escreve um diagrama Mermaid em
docs/mapa_modulos.md, com os módulos agrupados em interface, automação, IA, dados e regras. Também aponta ciclos de import (só os imports
do topo do arquivo: import dentro de função é o jeito de quebrar ciclo, e fica de fora).
Uso: python scripts/mapa_modulos.py            (escreve o mapa)
     python scripts/mapa_modulos.py --conferir (sai com erro se o mapa estiver desatualizado; roda no GitHub Actions)"""
import argparse
import ast
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA = os.path.join(RAIZ, "modules")
SAIDA = os.path.join(RAIZ, "docs", "mapa_modulos.md")
GRUPOS = (("Interface", lambda nome: nome.endswith("_gui") or nome in ("ui_tema", "bandeja", "barra_de_copia")),
          ("Automação", lambda nome: nome.startswith(("whatsapp_", "linkedin", "post_navegador", "post_automatico", "automacoes", "fontes_", "newsletters",
                                                      "agencias_", "leitor_de_links", "revisita_", "telegram", "notificacoes", "gmail_", "inbox_", "energia"))),
          ("IA", lambda nome: nome.startswith(("ia_", "gemini", "claude", "camada_ia", "curriculo_ia", "laboratorio_ia", "treino_falado"))),
          ("Dados", lambda nome: nome in ("candidaturas", "config_manager", "profile_manager", "registro_envios", "documentos", "cofre_documentos", "utils",
                                          "busca_rapida", "diario_busca", "envio_seguro")))


def grupo(nome):
    return next((titulo for titulo, pertence in GRUPOS if pertence(nome)), "Regras")

def imports_do_topo(caminho):
    """Os módulos do app importados no topo do arquivo (não dentro de função)."""
    with open(caminho, encoding="utf-8") as arquivo:
        arvore = ast.parse(arquivo.read(), caminho)
    nomes = set()
    for no in arvore.body:
        if isinstance(no, ast.Import):
            nomes |= {a.name.split(".", 1)[1] for a in no.names if a.name.startswith("modules.")}
        elif isinstance(no, ast.ImportFrom):
            if no.module and no.module.startswith("modules."):
                nomes.add(no.module.split(".", 1)[1])
            elif no.level == 1 and no.module:
                nomes.add(no.module)
    return nomes

def grafo(pasta=PASTA):
    modulos = sorted(n[:-3] for n in os.listdir(pasta) if n.endswith(".py") and n != "__init__.py")
    return {m: sorted(imports_do_topo(os.path.join(pasta, m + ".py")) & set(modulos)) for m in modulos}

def ciclos(arestas):
    """Os ciclos de import (cada um uma vez, começando pelo menor nome)."""
    achados, visitando, feitos = set(), [], set()

    def visitar(no):
        if no in visitando:
            ciclo = visitando[visitando.index(no):]
            menor = ciclo.index(min(ciclo))
            achados.add(tuple(ciclo[menor:] + ciclo[:menor]))
            return
        if no in feitos:
            return
        visitando.append(no)
        for proximo in arestas.get(no, []):
            visitar(proximo)
        visitando.pop()
        feitos.add(no)
    for no in arestas:
        visitar(no)
    return sorted(achados)

def mermaid(arestas):
    linhas = ["```mermaid", "graph LR"]
    por_grupo = {}
    for modulo in arestas:
        por_grupo.setdefault(grupo(modulo), []).append(modulo)
    for titulo in ("Interface", "Automação", "IA", "Regras", "Dados"):
        if por_grupo.get(titulo):
            linhas.append(f"  subgraph {titulo}")
            linhas += [f"    {m}" for m in sorted(por_grupo[titulo])]
            linhas.append("  end")
    linhas += [f"  {origem} --> {destino}" for origem, destinos in arestas.items() for destino in destinos if destino != "utils"]
    linhas.append("```")
    return linhas

def documento(arestas):
    encontrados = ciclos(arestas)
    total = sum(len(d) for d in arestas.values())
    texto = ["# Mapa dos módulos", "", "Gerado por `python scripts/mapa_modulos.py` a partir dos imports do código (o GitHub Actions confere se está em dia).",
             f"São {len(arestas)} módulos e {total} imports do topo dos arquivos; as setas para `utils` ficam de fora para o desenho caber.", ""]
    texto += mermaid(arestas)
    texto += ["", "## Ciclos de import", ""]
    texto += [f"- {' → '.join(c + (c[0],))}" for c in encontrados] or ["Nenhum: os imports que formariam ciclo ficam dentro das funções."]
    return "\n".join(texto) + "\n"

def main(argv=None):
    opcoes = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opcoes.add_argument("--conferir", action="store_true", help="só confere se o mapa está em dia")
    args = opcoes.parse_args(argv)
    novo = documento(grafo())
    if args.conferir:
        atual = open(SAIDA, encoding="utf-8").read() if os.path.exists(SAIDA) else ""
        if atual != novo:
            print("O mapa dos módulos está desatualizado: rode python scripts/mapa_modulos.py e faça o commit de docs/mapa_modulos.md.")
            return 1
        print("Mapa dos módulos em dia.")
        return 0
    with open(SAIDA, "w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(novo)
    print(f"Mapa escrito em {os.path.relpath(SAIDA, RAIZ)}.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
