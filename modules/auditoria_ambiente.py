"""Auditor do ambiente: o que está instalado no Python do app, antes que uma biblioteca nova quebre no Windows. O Controle Inteligente de
Aplicativos já bloqueou bibliotecas com partes compiladas não reconhecidas, então o auditor aponta quais pacotes trazem arquivos compilados
(.pyd, .dll, .exe), quais do requirements.txt faltam ou estão sem versão mínima, quais estão instalados sem estar na lista, e a versão do
Python que cada um pede. Só lê os metadados do que já está instalado: nada é baixado nem executado. A procura de vulnerabilidades conhecidas
(pip-audit) roda no GitHub Actions."""
import importlib.metadata as metadata
import os
import re
import sys

NATIVOS = (".pyd", ".dll", ".so", ".exe")
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _normal(nome):
    return re.sub(r"[-_.]+", "-", (nome or "").lower())

def requisitos(caminho=None):
    """[(nome, especificação)] do requirements.txt ('pypdf', '>=4.0')."""
    caminho = caminho or os.path.join(RAIZ, "requirements.txt")
    lista = []
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            for linha in arquivo:
                linha = linha.split("#", 1)[0].strip()
                achado = re.match(r"([A-Za-z0-9_.\-]+)(\[[^\]]*\])?\s*(.*)", linha)
                if linha and achado:
                    lista.append((achado.group(1), achado.group(3).split(";")[0].strip()))
    except OSError:
        pass
    return lista

def distribuicoes():
    """{nome normalizado: {'nome', 'versao', 'requer_python', 'dependencias', 'nativos'}} do que está instalado."""
    instaladas = {}
    for dist in metadata.distributions():
        nome = dist.metadata.get("Name") or ""
        if not nome:
            continue
        arquivos = dist.files or []
        nativos = sorted({os.path.basename(str(f)) for f in arquivos if str(f).lower().endswith(NATIVOS)})
        instaladas[_normal(nome)] = {"nome": nome, "versao": dist.version, "requer_python": dist.metadata.get("Requires-Python") or "",
                                     "dependencias": [d.split(";")[0].strip() for d in (dist.requires or []) if "extra ==" not in d], "nativos": nativos}
    return instaladas

def relatorio(caminho_requirements=None, instaladas=None):
    """O que o auditor achou, separado por assunto."""
    instaladas = instaladas if instaladas is not None else distribuicoes()
    pedidos = requisitos(caminho_requirements)
    nomes_pedidos = {_normal(nome) for nome, _ in pedidos}
    faltando = [nome for nome, _ in pedidos if _normal(nome) not in instaladas]
    sem_minimo = [nome for nome, especificacao in pedidos if not re.search(r"[<>=~]", especificacao)]
    # O que veio junto (dependência de outro pacote pedido) não é 'a mais'
    junto = set()
    for nome in list(nomes_pedidos):
        fila = [nome]
        while fila:
            atual = fila.pop()
            for dependencia in (instaladas.get(atual) or {}).get("dependencias", []):
                nome_dep = _normal(re.match(r"[A-Za-z0-9_.\-]+", dependencia).group(0)) if re.match(r"[A-Za-z0-9_.\-]+", dependencia) else ""
                if nome_dep and nome_dep not in junto and nome_dep not in nomes_pedidos:
                    junto.add(nome_dep)
                    fila.append(nome_dep)
    sobrando = sorted(dados["nome"] for nome, dados in instaladas.items() if nome not in nomes_pedidos and nome not in junto and nome not in ("pip", "setuptools", "wheel"))
    nativos = sorted((dados["nome"], dados["nativos"]) for dados in instaladas.values() if dados["nativos"])
    return {"python": sys.version.split()[0], "pedidos": pedidos, "faltando": faltando, "sem_minimo": sem_minimo, "junto": sorted(junto),
            "sobrando": sobrando, "nativos": nativos, "instaladas": len(instaladas)}

def texto(dados=None):
    dados = dados or relatorio()
    linhas = [f"Python {dados['python']}, {dados['instaladas']} pacote(s) instalado(s), {len(dados['pedidos'])} no requirements.txt."]
    linhas.append("Faltando: " + (", ".join(dados["faltando"]) or "nenhum"))
    linhas.append("Sem versão mínima no requirements.txt: " + (", ".join(dados["sem_minimo"]) or "nenhum"))
    linhas.append(f"Instalados por dependência: {len(dados['junto'])}")
    linhas.append("Instalados sem estar na lista (podem ser de outro uso): " + (", ".join(dados["sobrando"]) or "nenhum"))
    linhas.append("")
    linhas.append("Com arquivos compilados (os que o Controle Inteligente de Aplicativos pode bloquear):")
    linhas += [f"  {nome}: {', '.join(arquivos[:4])}" + (f" e mais {len(arquivos) - 4}" if len(arquivos) > 4 else "") for nome, arquivos in dados["nativos"]] or ["  nenhum"]
    linhas += ["", "Antes de aceitar uma biblioteca nova, prefira as que não aparecem nesta última lista."]
    return "\n".join(linhas)
