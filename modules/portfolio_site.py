"""Meu site de portfólio: monta uma página de portfólio (um arquivo index.html, sem internet e sem IA) com os projetos de "Meus projetos" e com o
que você escrever sobre você (nome, cargo, resumo, e-mail, LinkedIn, GitHub e uma foto). A página usa só o que está cadastrado: nenhuma
tecnologia, projeto ou número é inventado, e o que ficou sem texto simplesmente não aparece. Todo texto sai com escape de HTML, os links só
abrem em http ou https e a página não puxa nada da internet (nem fonte, nem script). O app só grava os arquivos numa pasta do seu computador:
quem coloca no ar é você. O que você escreve fica no banco do app, só neste computador, e some no "Apagar meus dados"."""
import os
import re
import shutil
from collections import Counter
from datetime import date
from html import escape

from .utils import linha_unica
import modules.candidaturas as cand_db
import modules.portfolio as portfolio

PASTA = "site_portfolio"  # Dentro da pasta de dados: a prévia e o celular gravam aqui, e o "Apagar meus dados" leva a pasta junto
ARQUIVO = "index.html"
MARCA = "gerado-pelo-autocandidato:site-portfolio"  # Comentário no começo da página: só um index.html com esta marca é reescrito sem perguntar
PREFIXO = "portfolio_site:"
CHAVE_FOTO = PREFIXO + "foto"
CHAVE_OCULTOS = PREFIXO + "ocultos"
# (nome do campo, rótulo, dica, tamanho máximo)
CAMPOS = (("nome", "Seu nome", "Ex.: Maria da Silva", 80),
          ("cargo", "Cargo ou título", "Ex.: Analista de suporte | Windows, Linux e redes", 120),
          ("sobre", "Sobre você", "2 ou 3 frases: o que você faz e o que procura", 600),
          ("email", "E-mail de contato", "O que você lê todo dia", 120),
          ("linkedin", "Link do LinkedIn", "Ex.: linkedin.com/in/seu-nome", 200),
          ("github", "Link do GitHub", "Ex.: github.com/seu-usuario", 200))
EXTENSOES_DE_FOTO = (".jpg", ".jpeg", ".png", ".webp")
MAX_FOTO = 3 * 1024 * 1024
COMO_PUBLICAR = ("O site é só uma pasta com o index.html (e a foto, se você escolheu uma): o app não publica nada. Para pôr no ar de graça: "
                 "(1) GitHub Pages: crie um repositório público no GitHub, envie os arquivos da pasta (Add file > Upload files) e, em Settings > Pages, "
                 "escolha “Deploy from a branch”, a branch main e a pasta “/ (root)”; em cerca de um minuto o endereço aparece ali mesmo. "
                 "(2) Netlify Drop: procure “Netlify Drop” e arraste a pasta inteira para a página; o endereço sai na hora. "
                 "Depois de pôr no ar, abra o endereço no celular e ponha o link no LinkedIn, no GitHub e no currículo.")

_EMAIL = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']+$")
_SITE = re.compile(r"(?i)^https?://[^\s/?#]+\.[^\s/?#]+")


class PaginaDeOutraOrigem(ValueError):
    """Já existe um index.html na pasta que não foi feito por este gerador: trocar só com a pessoa confirmando."""


# --- O que a pessoa escreveu (no banco do app) ---
def _paragrafos_limpos(texto):
    """O texto com os parágrafos separados por uma linha em branco, sem espaço sobrando."""
    linhas = [linha.strip() for linha in str(texto or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()


def identidade():
    """O que a pessoa escreveu para o site (vazio onde não escreveu)."""
    return {nome: cand_db.meta_obter(PREFIXO + nome, "") for nome, _, _, _ in CAMPOS}


def salvar_identidade(**valores):
    """Guarda os campos que vierem (nome, cargo, sobre, email, linkedin, github). Texto grande demais: ValueError dizendo qual, e nada é gravado."""
    limpos = {}
    for nome, rotulo, _, maximo in CAMPOS:
        if nome in valores:
            texto = _paragrafos_limpos(valores[nome]) if nome == "sobre" else linha_unica(valores[nome])
            if len(texto) > maximo:
                raise ValueError(f"“{rotulo}” passou de {maximo} letras: encurte o texto.")
            limpos[nome] = texto
    for nome, texto in limpos.items():
        cand_db.meta_salvar(PREFIXO + nome, texto)


def _conferir_foto(caminho):
    """A extensão da foto (em minúsculas), ou ValueError explicando por que não serve."""
    extensao = os.path.splitext(caminho)[1].lower()
    if extensao not in EXTENSOES_DE_FOTO:
        raise ValueError("A foto precisa ser um arquivo .jpg, .png ou .webp.")
    if not os.path.isfile(caminho):
        raise ValueError("Não achei o arquivo da foto.")
    if os.path.getsize(caminho) > MAX_FOTO:
        raise ValueError("A foto tem mais de 3 MB: use uma menor, para a página abrir rápido.")
    return extensao


def foto_escolhida():
    return cand_db.meta_obter(CHAVE_FOTO, "")


def definir_foto(caminho):
    """Guarda o caminho da foto (vazio tira a foto). A foto é copiada para a pasta do site só na hora de gerar."""
    caminho = (caminho or "").strip()
    if caminho:
        _conferir_foto(caminho)
    cand_db.meta_salvar(CHAVE_FOTO, caminho)


def ocultos():
    """Os ids dos projetos que a pessoa tirou do site."""
    return {int(i) for i in cand_db.meta_obter(CHAVE_OCULTOS, "").split(",") if i.strip().isdigit()}


def mostrar_projeto(projeto_id, visivel):
    """Põe o projeto no site ou tira dele e devolve os ids que estão fora."""
    fora = ocultos()
    (fora.discard if visivel else fora.add)(int(projeto_id))
    cand_db.meta_salvar(CHAVE_OCULTOS, ",".join(str(i) for i in sorted(fora)))
    return fora


def projetos_do_site():
    """Os projetos de "Meus projetos" que não foram tirados do site, por ordem de nome. shortcut: a ordem é a alfabética; ordem à mão se pedirem."""
    fora = ocultos()
    return [p for p in cand_db.projetos_listar() if p["id"] not in fora]


# --- A página ---
def endereco(texto):
    """O link como endereço de site (http ou https), ou '' quando não é: só o endereço (github.com/fulano) ganha https://; javascript:, mailto:,
    ftp: e link com espaço ficam de fora. shortcut: endereço com porta (site.com:8080) também fica de fora; liberar se alguém precisar."""
    link = (texto or "").strip()
    if ":" not in link and "." in link.split("/")[0]:
        link = "https://" + link
    return link if len(link) <= 2000 and _SITE.match(link) and not re.search(r"\s", link) else ""


def _e(texto):
    return escape(str(texto if texto is not None else ""), quote=True)


def _paragrafos(texto, classe=""):
    """O texto em <p> (um por parágrafo; quebra de linha simples vira <br>), já com escape."""
    atributo = f' class="{classe}"' if classe else ""
    return "".join(f"<p{atributo}>" + "<br>".join(_e(linha) for linha in bloco.split("\n")) + "</p>\n" for bloco in _paragrafos_limpos(texto).split("\n\n") if bloco)


def _sem_repetir(itens):
    vistos, saida = set(), []
    for item in itens:
        if item.lower() not in vistos:
            vistos.add(item.lower())
            saida.append(item)
    return saida


def _nomes(projetos):
    nomes = [f"“{n}”" for n in projetos]
    return ", ".join(nomes[:4]) + (f" e mais {len(nomes) - 4}" if len(nomes) > 4 else "")


def _etiquetas(tecnologias):
    return '<ul class="etiquetas">' + "".join(f"<li>{_e(t)}</li>" for t in tecnologias) + "</ul>"


_PAGINA = '''<!DOCTYPE html>
<!-- [[MARCA]] -->
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>[[TITULO]]</title>
<meta name="description" content="[[DESCRICAO]]">
<style>
:root{color-scheme:light dark;--fundo:#f6f7fb;--cartao:#ffffff;--texto:#1b1f2e;--suave:#576078;--linha:#dde1ec;--destaque:#4338ca;--texto-botao:#ffffff}
@media (prefers-color-scheme:dark){:root{--fundo:#0e1120;--cartao:#171b2d;--texto:#eceef8;--suave:#a6adc6;--linha:#2a3050;--destaque:#9aa2ff;--texto-botao:#0e1120}}
*{box-sizing:border-box}
body{margin:0;font:16px/1.6 system-ui,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:var(--fundo);color:var(--texto)}
.pagina{max-width:940px;margin:0 auto;padding:0 20px 48px}
header{display:flex;flex-wrap:wrap;align-items:center;gap:28px;padding:56px 0 24px}
.foto{width:150px;height:150px;border-radius:50%;object-fit:cover;border:3px solid var(--linha)}
.apresentacao{flex:1 1 320px}
h1{font-size:clamp(2rem,5vw,3rem);line-height:1.15;margin:0 0 6px}
.cargo{font-size:1.2rem;font-weight:600;color:var(--destaque);margin:0 0 14px}
.sobre{max-width:65ch;margin:0 0 10px;color:var(--suave)}
h2{font-size:1.4rem;margin:40px 0 16px}
ul{list-style:none;padding:0;margin:0}
.contatos{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px}
.contatos a{display:inline-block;padding:7px 16px;border:1px solid var(--destaque);border-radius:999px;text-decoration:none;font-weight:600}
.grade{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(270px,1fr))}
.projeto{display:flex;flex-direction:column;gap:10px;padding:20px;background:var(--cartao);border:1px solid var(--linha);border-radius:14px}
.projeto h3{margin:0;font-size:1.1rem}
.projeto p{margin:0;color:var(--suave)}
.etiquetas{display:flex;flex-wrap:wrap;gap:6px}
.etiquetas li{padding:2px 11px;font-size:.82rem;color:var(--suave);border:1px solid var(--linha);border-radius:999px}
a{color:var(--destaque)}
a.botao{align-self:flex-start;margin-top:auto;padding:8px 16px;border-radius:10px;background:var(--destaque);color:var(--texto-botao);text-decoration:none;font-weight:600}
a:focus-visible{outline:3px solid var(--destaque);outline-offset:3px}
footer{margin-top:48px;font-size:.85rem;color:var(--suave)}
@media print{body{background:#fff;color:#000}.projeto{break-inside:avoid}a.botao{display:none}}
</style>
</head>
<body>
<div class="pagina">
<header>
[[FOTO]]<div class="apresentacao">
<h1>[[NOME]]</h1>
[[CARGO]][[SOBRE]][[CONTATOS]]</div>
</header>
<main>
<section aria-labelledby="projetos">
<h2 id="projetos">Projetos</h2>
<ul class="grade">
[[PROJETOS]]</ul>
</section>
[[TECNOLOGIAS]]</main>
<footer>Atualizado em [[DATA]].</footer>
</div>
</body>
</html>
'''


def _cartao(projeto, avisos_do_projeto):
    """O cartão do projeto, só com o que foi cadastrado; anota em `avisos_do_projeto` o que faltou."""
    nome = linha_unica(projeto.get("nome")) or "(sem nome)"
    descricao = (projeto.get("descricao") or "").strip()
    tecnologias = _sem_repetir(portfolio.tecnologias(projeto.get("tecnologias")))
    bruto = (projeto.get("link") or "").strip()
    link = endereco(bruto)
    for faltou, chave in ((not descricao, "descricao"), (not tecnologias, "tecnologias"), (not bruto, "sem_link"), (bool(bruto) and not link, "link_ruim")):
        if faltou:
            avisos_do_projeto[chave].append(nome)
    partes = [f"<li class=\"projeto\">\n<h3>{_e(nome)}</h3>\n"]
    if tecnologias:
        partes.append(_etiquetas(tecnologias) + "\n")
    if descricao:
        partes.append(_paragrafos(descricao))
    if link:
        partes.append(f'<a class="botao" href="{_e(link)}" target="_blank" rel="noopener noreferrer" aria-label="Abrir o projeto {_e(nome)} (abre em outra aba)">Ver o projeto</a>\n')
    partes.append("</li>\n")
    return "".join(partes), tecnologias


def montar(dados, projetos, foto="", hoje=None):
    """(texto da página, avisos). `dados` tem o que a pessoa escreveu (nome, cargo, sobre, email, linkedin, github); `projetos`, os projetos que entram;
    `foto`, o nome do arquivo da foto ao lado da página (ou ''). Sem nome ou sem projeto: ValueError. Nada aqui lê ou grava arquivo."""
    nome = linha_unica(dados.get("nome"))
    if not nome:
        raise ValueError("Escreva o seu nome: ele é o título da página.")
    if not projetos:
        raise ValueError("Nenhum projeto no site: cadastre um em “Meus projetos” ou marque algum nas caixinhas.")
    avisos = []
    cargo, sobre = linha_unica(dados.get("cargo")), _paragrafos_limpos(dados.get("sobre"))
    if not cargo:
        avisos.append("Sem cargo ou título: o recrutador não vê o que você procura logo no começo.")
    if not sobre:
        avisos.append("Sem o texto “Sobre você”: a página fica só com o nome e os projetos.")
    contatos = []
    email = linha_unica(dados.get("email"))
    if email and _EMAIL.match(email):
        contatos.append(("E-mail", "mailto:" + email))
    elif email:
        avisos.append("O e-mail não parece um e-mail de verdade e ficou de fora.")
    for chave, rotulo in (("linkedin", "LinkedIn"), ("github", "GitHub")):
        bruto = linha_unica(dados.get(chave))
        if endereco(bruto):
            contatos.append((rotulo, endereco(bruto)))
        elif bruto:
            avisos.append(f"O link do {rotulo} não parece um endereço de site (https://...) e ficou de fora.")
    if not contatos:
        avisos.append("Sem nenhum contato (e-mail, LinkedIn ou GitHub): quem gostar do site não tem como falar com você.")
    faltas = {"descricao": [], "tecnologias": [], "sem_link": [], "link_ruim": []}
    cartoes, grafias, contagem = [], {}, Counter()
    for projeto in projetos:
        cartao, tecnologias = _cartao(projeto, faltas)
        cartoes.append(cartao)
        for tecnologia in tecnologias:
            grafias.setdefault(tecnologia.lower(), tecnologia)
            contagem[tecnologia.lower()] += 1
    for chave, texto in (("link_ruim", "O link de {} não é um endereço de site (https://...) e ficou de fora."), ("sem_link", "Sem link: {}."),
                         ("descricao", "Sem o texto “O que resolve”: {}."), ("tecnologias", "Sem tecnologias: {}.")):
        if faltas[chave]:
            avisos.append(texto.format(_nomes(faltas[chave])))
    mais_usadas = sorted(contagem, key=lambda t: (-contagem[t], t))
    valores = {
        "MARCA": MARCA, "TITULO": _e(f"{nome} | {cargo or 'Portfólio'}"),
        "DESCRICAO": _e((sobre.split("\n\n")[0].replace("\n", " ") if sobre else f"Portfólio de {nome}: projetos e contato.")[:160]),
        "FOTO": f'<img class="foto" src="{_e(foto)}" alt="Foto de {_e(nome)}" width="150" height="150">\n' if foto else "",
        "NOME": _e(nome), "CARGO": f'<p class="cargo">{_e(cargo)}</p>\n' if cargo else "", "SOBRE": _paragrafos(sobre, "sobre"),
        "CONTATOS": ('<ul class="contatos">' + "".join(f'<li><a href="{_e(url)}"' + ("" if url.startswith("mailto:") else ' target="_blank" rel="noopener noreferrer"') + f">{rotulo}</a></li>"
                                                      for rotulo, url in contatos) + "</ul>\n") if contatos else "",
        "PROJETOS": "".join(cartoes),
        "TECNOLOGIAS": ('<section aria-labelledby="tecnologias">\n<h2 id="tecnologias">Tecnologias dos projetos</h2>\n' + _etiquetas([grafias[t] for t in mais_usadas])
                        + "\n</section>\n") if mais_usadas else "",
        "DATA": f"{hoje or date.today():%d/%m/%Y}"}
    return re.sub(r"\[\[([A-Z]+)\]\]", lambda achado: valores[achado.group(1)], _PAGINA), avisos  # Uma passada só: o texto digitado nunca é lido como [[MODELO]]


# --- Gravar na pasta ---
def _e_nosso(caminho):
    try:
        with open(caminho, "rb") as arquivo:
            return MARCA.encode() in arquivo.read(400)
    except OSError:
        return False  # Sem ler não dá para provar que foi o app que fez


def _guardar_o_antigo(caminho):
    """Copia o index.html que não era do app para index.antigo.html (index.antigo-2.html... se já houver) e devolve o caminho da cópia."""
    base, extensao = os.path.splitext(caminho)
    n = 1
    while os.path.exists(destino := f"{base}.antigo{'' if n == 1 else f'-{n}'}{extensao}"):
        n += 1
    shutil.copyfile(caminho, destino)
    return destino


def gerar(pasta, substituir=False, hoje=None):
    """Monta a página com o que está no banco e grava em `pasta` (a pasta é criada se preciso), com a foto ao lado se houver. Devolve
    {'pagina': caminho, 'projetos': n, 'avisos': [...], 'antigo': caminho da cópia ou ''}. Se a pasta já tem um index.html que o app não fez,
    levanta PaginaDeOutraOrigem; com `substituir`, o antigo vira index.antigo.html e a página nova toma o lugar. Outro erro: ValueError."""
    pasta = (pasta or "").strip()
    if not pasta:
        raise ValueError("Escolha a pasta onde o site será gravado.")
    foto, nome_da_foto, aviso_da_foto = foto_escolhida(), "", ""
    if foto:
        try:
            nome_da_foto = "foto" + _conferir_foto(foto)
        except ValueError as erro:
            aviso_da_foto = f"A foto ficou de fora: {erro}"
    projetos = projetos_do_site()
    pagina, avisos = montar(identidade(), projetos, nome_da_foto, hoje)
    destino, antigo = os.path.join(pasta, ARQUIVO), ""
    try:
        os.makedirs(pasta, exist_ok=True)
        if os.path.exists(destino) and not _e_nosso(destino):
            if not substituir:
                raise PaginaDeOutraOrigem(f"Já existe um {ARQUIVO} nessa pasta que não foi feito por este gerador. Escolha outra pasta ou confirme a troca "
                                          f"(o antigo fica guardado como index.antigo.html).")
            antigo = _guardar_o_antigo(destino)
        with open(destino, "w", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(pagina)
        if nome_da_foto:
            try:
                shutil.copyfile(foto, os.path.join(pasta, nome_da_foto))
            except shutil.SameFileError:  # A foto já está na pasta do site, com o nome certo
                pass
    except OSError as erro:
        raise ValueError(f"Não consegui gravar o site: {erro.strerror or erro}") from erro
    return {"pagina": destino, "projetos": len(projetos), "avisos": avisos + ([aviso_da_foto] if aviso_da_foto else []), "antigo": antigo}
