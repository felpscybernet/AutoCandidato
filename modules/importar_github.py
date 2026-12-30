"""Importar do GitHub: traz os seus repositórios PÚBLICOS para o "Meus projetos" (nome, linguagem e assuntos como tecnologias, descrição e link).
O app só lê a lista que o GitHub mostra a qualquer pessoa: sem login, sem senha e sem chave; repositório privado não aparece (cadastre à mão).
O que vem do GitHub é tratado como texto de estranho: sem caracteres de controle, com tamanho cortado, e o link do projeto é montado aqui
(https://github.com/usuário/nome), nunca copiado do que o GitHub mandou. Nada é publicado, nada é apagado e nada é cadastrado sem você marcar."""
import http.client
import json
import re
import time
import urllib.error
import urllib.request
from datetime import date

from .utils import linha_unica, print_log
import modules.candidaturas as cand_db
import modules.portfolio as portfolio
import modules.portfolio_site as portfolio_site

CHAVE_USUARIO = "importar_github:usuario"
ENDERECO = "https://api.github.com/users/{usuario}/repos?type=owner&sort=pushed&direction=desc&per_page=100&page={pagina}"
POR_PAGINA = 100
MAX_PAGINAS = 3  # shortcut: até 300 repositórios; quem tiver mais cadastra o resto à mão
MAX_DESCRICAO, MAX_TECNOLOGIAS, MAX_ASSUNTOS = 350, 8, 12
MAX_MARCADOS_DE_INICIO = 6  # Um portfólio mostra de 3 a 6 projetos: só os 6 mais recentes sem aviso vêm marcados (a pessoa marca mais se quiser)
JA_TEM = "já está em Meus projetos"
# Nomes e descrições que lembram programa de invasão ou espionagem: vêm desmarcados, com um aviso (quem decide é a pessoa)
_ALERTA = {"keylog", "keylogger", "stealer", "grabber", "spyware", "trojan", "ransomware", "botnet", "ddos", "aimbot", "wallhack"}

_USUARIO = re.compile(r"[A-Za-z0-9](?:-?[A-Za-z0-9]){0,38}")  # 1 a 39 letras ou números; hífen só no meio e nunca dois seguidos
_NOME_DO_REPOSITORIO = re.compile(r"[A-Za-z0-9._-]{1,100}")
_ASSUNTO = re.compile(r"[a-z0-9][a-z0-9-]{0,49}")  # Os assuntos (topics) do GitHub: minúsculas, números e hífen
_PAGINA_DO_USUARIO = re.compile(r"(?i)^(?:https?://)?(?:www\.)?github\.com/([^/?#\s]+)")
_CONTROLE = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")  # Controle e troca de direção do texto (que esconde letras)


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


# --- O usuário ---
def usuario_de(texto):
    """O usuário do GitHub que a pessoa escreveu ('maria', '@maria', 'github.com/maria' ou o endereço de um repositório dela), ou '' se não for um usuário válido."""
    texto = linha_unica(texto)
    achado = _PAGINA_DO_USUARIO.match(texto)
    nome = achado.group(1) if achado else texto.lstrip("@")
    return nome if _USUARIO.fullmatch(nome) else ""


def usuario_guardado():
    """O usuário da última busca ou, se nunca buscou, o do link do GitHub escrito no Meu site de portfólio ('' se nenhum)."""
    return usuario_de(cand_db.meta_obter(CHAVE_USUARIO, "")) or usuario_de(portfolio_site.identidade()["github"])


# --- Falar com o GitHub (só leitura, sem login) ---
def _espera_em_minutos(cabecalhos):
    try:
        return max(1, -(-(int(cabecalhos.get("X-RateLimit-Reset")) - int(time.time())) // 60))
    except (AttributeError, TypeError, ValueError):
        return 0


def _motivo_do_erro(erro, usuario):
    if erro.code == 404:
        return f"Não achei o usuário “{usuario}” no GitHub. Confira o nome: é o que vem depois de github.com/ no endereço do seu perfil."
    cabecalhos = getattr(erro, "headers", None)
    if erro.code == 429 or (erro.code == 403 and cabecalhos is not None and cabecalhos.get("X-RateLimit-Remaining") == "0"):
        minutos = _espera_em_minutos(cabecalhos)
        quando = f"cerca de {_plural(minutos, 'minuto', 'minutos')}" if minutos else "um pouco"
        return f"O GitHub limita as consultas sem login e o limite acabou por agora. Tente de novo em {quando}."
    return f"O GitHub respondeu com o erro {erro.code}. Tente de novo mais tarde."


def buscar(usuario, abrir=None):
    """Os repositórios públicos de `usuario`, como o GitHub devolve (uma lista de dicionários). Se não deu: ValueError dizendo em português o que houve."""
    usuario = usuario_de(usuario)
    if not usuario:
        raise ValueError("Escreva o seu usuário do GitHub: é o que vem depois de github.com/ no endereço do seu perfil.")
    abrir = abrir or urllib.request.urlopen
    achados = []
    for pagina in range(1, MAX_PAGINAS + 1):
        pedido = urllib.request.Request(ENDERECO.format(usuario=usuario, pagina=pagina), headers={"Accept": "application/vnd.github+json", "User-Agent": "AutoCandidato"})
        try:
            with abrir(pedido, timeout=15) as resposta:
                lote = json.load(resposta)
        except urllib.error.HTTPError as erro:
            raise ValueError(_motivo_do_erro(erro, usuario)) from None
        except (OSError, http.client.HTTPException):  # Sem internet, tempo esgotado, conexão cortada no meio
            raise ValueError("Não consegui falar com o GitHub. Confira a internet e tente de novo.") from None
        except ValueError:  # Resposta que não é JSON
            raise ValueError("O GitHub respondeu algo que não entendi. Tente de novo mais tarde.") from None
        if not isinstance(lote, list):
            raise ValueError("O GitHub respondeu algo que não entendi. Tente de novo mais tarde.")
        achados += [repo for repo in lote if isinstance(repo, dict)]
        if len(lote) < POR_PAGINA:
            break
    return achados


# --- De repositório para projeto ---
def _limpo(texto, limite):
    """Texto do GitHub sem caracteres de controle, numa linha só e com no máximo `limite` letras (corta com reticências). Se não for texto: ''."""
    texto = linha_unica(_CONTROLE.sub(" ", texto)) if isinstance(texto, str) else ""
    return texto if len(texto) <= limite else texto[:limite - 1].rstrip() + "…"


def _normal(link):
    """O link sem 'https://', 'www.', barra ou '.git' no fim e em minúsculas: o que a pessoa digitou fica comparável com o que o app monta."""
    link = re.sub(r"(?i)^https?://(www\.)?", "", linha_unica(link)).lower().rstrip("/")
    return link[:-4] if link.endswith(".git") else link


def _ja_cadastrado(nome, link, projetos):
    nome, link = nome.lower(), _normal(link)
    return any((p.get("nome") or "").strip().lower() == nome or _normal(p.get("link") or "") == link for p in projetos)


def _candidato(repo, usuario):
    """Um repositório como candidato a projeto, ou None se não vier com nome de repositório ou se for privado. `fixos` são os avisos que não mudam."""
    nome = repo.get("name")
    if not isinstance(nome, str) or not _NOME_DO_REPOSITORIO.fullmatch(nome) or nome in (".", "..") or repo.get("private"):
        return None
    descricao = _limpo(repo.get("description"), MAX_DESCRICAO)
    topicos = repo.get("topics")
    assuntos = [a for a in (topicos if isinstance(topicos, list) else []) if isinstance(a, str) and _ASSUNTO.fullmatch(a)][:MAX_ASSUNTOS]
    tecnologias, vistos = [], set()
    for item in (_limpo(repo.get("language"), 40), *assuntos):
        chave = item.lower().replace("-", " ")  # 'machine-learning' e 'Machine Learning' são o mesmo assunto
        if item and chave not in vistos:
            vistos.add(chave)
            tecnologias.append(item)
    palavras = set(re.split(r"[^a-z0-9]+", f"{nome} {descricao} {' '.join(assuntos)}".lower()))
    fixos = [aviso for aviso, vale in (("cópia de outro repositório", repo.get("fork")), ("arquivado", repo.get("archived")), ("vazio", repo.get("size") == 0),
                                       ("repositório do seu perfil", nome.lower() == usuario.lower()),
                                       ("nome que pode assustar quem recruta", palavras & _ALERTA)) if vale]
    homepage = repo.get("homepage")
    return {"nome": nome, "tecnologias": ", ".join(tecnologias[:MAX_TECNOLOGIAS]), "descricao": descricao, "link": f"https://github.com/{usuario}/{nome}",
            "site": portfolio_site.endereco(homepage) if isinstance(homepage, str) else "", "fixos": fixos}


def atualizar(itens, marcar=True):
    """Os mesmos itens com `ja_tem`, `avisos` e `marcado` conferidos de novo com o que está em Meus projetos agora (sem falar com o GitHub).
    Pode vir marcado só o que não tem aviso nenhum; com `marcar` falso nada vem marcado (depois de importar, por exemplo)."""
    projetos, saida = cand_db.projetos_listar(), []
    for item in itens:
        ja_tem = _ja_cadastrado(item["nome"], item["link"], projetos)
        avisos = [*item["fixos"], *([JA_TEM] if ja_tem else [])]
        saida.append({**item, "ja_tem": ja_tem, "avisos": avisos, "marcado": marcar and not avisos})
    return saida


def listar(usuario, abrir=None):
    """Busca no GitHub e devolve {'usuario': 'maria', 'itens': [...]}: um item por repositório público, do mais recente ao mais antigo (nome, tecnologias,
    descricao, link, site, avisos, ja_tem, marcado). Vêm marcados só os 6 mais recentes sem aviso. Se não deu: ValueError em português. O usuário fica
    guardado para a próxima vez, só se a busca deu certo."""
    usuario = usuario_de(usuario)
    repositorios = buscar(usuario, abrir)
    itens, marcados = atualizar([c for c in (_candidato(repo, usuario) for repo in repositorios) if c]), 0
    for item in itens:
        marcados += item["marcado"]
        if marcados > MAX_MARCADOS_DE_INICIO:
            item["marcado"] = False
    cand_db.meta_salvar(CHAVE_USUARIO, usuario)
    return {"usuario": usuario, "itens": itens}


# --- Cadastrar ---
def importar(escolhidos, hoje=None):
    """Cadastra em Meus projetos os itens que vieram de `listar`, um por vez. Quem já está cadastrado (mesmo link ou mesmo nome) é pulado: dois toques
    ou duas buscas não repetem projeto. Se um falhar (banco ocupado), os outros seguem. Devolve {'importados', 'ja_existiam', 'falhas', 'sem_descricao'} (nomes)."""
    data = (hoje or date.today()).strftime("%d/%m/%Y")
    projetos = cand_db.projetos_listar()
    feito = {"importados": [], "ja_existiam": [], "falhas": [], "sem_descricao": []}
    for item in escolhidos:
        if _ja_cadastrado(item["nome"], item["link"], projetos):
            feito["ja_existiam"].append(item["nome"])
            continue
        prova = f"Repositório público no GitHub, importado em {data}." + (f" Site no ar: {item['site']}" if item["site"] else "")
        try:
            portfolio.salvar(None, nome=item["nome"], tecnologias_texto=item["tecnologias"], descricao=item["descricao"], link=item["link"], evidencias=prova)
        except Exception as erro:  # Banco ocupado ou defeito: o nome vai para as falhas e os outros continuam
            print_log(f"Importar do GitHub: não cadastrei {item['nome']} ({erro.__class__.__name__}: {erro}).")
            feito["falhas"].append(item["nome"])
            continue
        projetos.append({"nome": item["nome"], "link": item["link"]})
        feito["importados"].append(item["nome"])
        if not item["descricao"]:
            feito["sem_descricao"].append(item["nome"])
    return feito


def resumo(feito):
    """O que a importação fez, em frases para a janela e para o celular: (texto, deu tudo certo?)."""
    novos, ja, falhas, sem = feito["importados"], feito["ja_existiam"], feito["falhas"], feito["sem_descricao"]
    linhas = []
    if novos:
        linhas.append(f"✔ {_plural(len(novos), 'projeto importado', 'projetos importados')} para o Meus projetos.")
        if sem:
            linhas.append(f"{_plural(len(sem), 'veio', 'vieram')} sem descrição: complete em Meus projetos (o Meu site de portfólio avisa quando falta).")
        linhas.append("Revise em Meus projetos e ajuste o que quiser.")
    if ja:
        linhas.append(f"{_plural(len(ja), 'já estava cadastrado', 'já estavam cadastrados')} e {'foi pulado' if len(ja) == 1 else 'foram pulados'}.")
    if falhas:
        linhas.append(f"Não consegui cadastrar: {', '.join(falhas[:5])}{'…' if len(falhas) > 5 else ''}. Tente de novo em alguns segundos.")
    return "\n".join(linhas) or "Nada foi importado.", not falhas
