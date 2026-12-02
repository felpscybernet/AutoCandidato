"""Portfólio por vaga. Você cadastra os seus projetos (nome, tecnologias, o que resolve, link, prova de que existe) e, para cada vaga, o app
sugere quais mostrar, pelas tecnologias que o anúncio pede, e monta uma apresentação curta para colar na mensagem ou no formulário. A
apresentação usa só o que você cadastrou: nenhuma tecnologia ou funcionalidade é inventada. Nada é publicado em lugar nenhum."""
import re

from .utils import linha_unica, remover_acentos
import modules.candidaturas as cand_db

# Termos que o anúncio usa de jeitos diferentes: o projeto com 'SQLite' combina com a vaga que pede 'banco de dados'
_SINONIMOS = {"sql": ("sql", "sqlite", "mysql", "postgres", "postgresql", "banco de dados", "bancos de dados"),
              "python": ("python",), "javascript": ("javascript", "js", "node", "react", "typescript"),
              "web": ("html", "css", "web", "site", "front-end", "frontend"), "automacao": ("automacao", "selenium", "robo", "rpa", "script"),
              "api": ("api", "apis", "rest", "integracao", "integracoes"), "excel": ("excel", "planilha", "planilhas", "vba"),
              "suporte": ("suporte", "manutencao", "hardware", "formatacao", "windows", "redes", "helpdesk", "help desk"),
              "dados": ("dados", "power bi", "bi", "dashboard", "relatorio", "relatorios", "analise de dados"),
              "git": ("git", "github", "versionamento"), "java": ("java", "spring"), "csharp": ("c#", ".net", "dotnet")}


def _normal(texto):
    return " " + re.sub(r"[^\w#.+ -]", " ", remover_acentos(texto or "").lower()) + " "

def _grupos(texto):
    base = _normal(texto)
    return {grupo for grupo, termos in _SINONIMOS.items() if any(f" {termo} " in base or f" {termo}," in base for termo in termos)}

def tecnologias(texto):
    return [t.strip() for t in re.split(r"[,;/]", texto or "") if t.strip()]

def sugerir(texto_da_vaga, projetos, limite=3):
    """[(projeto, [o que combina])] dos projetos que têm o que o anúncio pede, do que mais combina para o que menos. Sem nada em comum, nada."""
    pedidos = _grupos(texto_da_vaga)
    escolhidos = []
    for projeto in projetos:
        comuns = sorted(pedidos & _grupos(f"{projeto.get('tecnologias') or ''} {projeto.get('descricao') or ''}"))
        if comuns:
            escolhidos.append((projeto, comuns))
    return sorted(escolhidos, key=lambda item: (-len(item[1]), item[0].get("nome") or ""))[:limite]

def apresentacao(sugeridos, cargo=""):
    """Texto curto com os projetos sugeridos: nome, tecnologias, o que resolve e o link. Só o que está cadastrado."""
    if not sugeridos:
        return ""
    linhas = [f"Projetos que mostram o que sei fazer{' para a vaga de ' + linha_unica(cargo) if linha_unica(cargo) else ''}:"]
    for projeto, _ in sugeridos:
        partes = [f"• {linha_unica(projeto['nome'])}"]
        if tecnologias(projeto.get("tecnologias")):
            partes.append(f" ({', '.join(tecnologias(projeto['tecnologias']))})")
        if linha_unica(projeto.get("descricao")):
            partes.append(f": {linha_unica(projeto['descricao'])}")
        if linha_unica(projeto.get("link")):
            partes.append(f" — {linha_unica(projeto['link'])}")
        linhas.append("".join(partes))
    return "\n".join(linhas)

def salvar(projeto_id=None, nome="", tecnologias_texto="", descricao="", link="", evidencias=""):
    if not linha_unica(nome):
        raise ValueError("Escreva o nome do projeto.")
    return cand_db.projeto_salvar(projeto_id, nome=linha_unica(nome), tecnologias=linha_unica(tecnologias_texto), descricao=(descricao or "").strip(),
                                  link=linha_unica(link), evidencias=(evidencias or "").strip())

def para_a_vaga(texto_da_vaga, cargo="", limite=3):
    """A apresentação pronta para uma vaga, com os projetos cadastrados, ou ''."""
    return apresentacao(sugerir(texto_da_vaga, cand_db.projetos_listar(), limite), cargo)
