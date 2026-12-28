"""Preparar meu GitHub, para quem procura vaga de TI e vai ter o perfil do GitHub olhado pelo recrutador. Duas partes, sem internet e sem IA:
(1) um checklist de 14 itens (perfil, projetos, código e extras), cada um com o porquê e um jeito simples de fazer; você marca à mão o que já
é verdade e a nota de 0 a 100 (a soma dos pesos marcados) fica no banco do app, só neste computador; (2) um gerador de README.md em Markdown
a partir do que você escreve ou do que já cadastrou em "Meus projetos". O README usa só o que você escreveu: nenhuma tecnologia, função ou
resultado é inventado, e o que ficou sem texto aparece com o aviso [preencha]. O app nunca entra no GitHub e o texto digitado não é guardado."""
import re
from collections import namedtuple

from .utils import linha_unica
import modules.candidaturas as cand_db
import modules.portfolio as portfolio

PREFIXO = "portfolio_github:"
CHAVE_NOTA = PREFIXO + "nota"  # A nota de 0 a 100 na última marca, para outras telas lerem sem refazer a conta
_PREFIXO_MARCA = PREFIXO + "marca:"
PERFIL, PROJETOS, CODIGO, EXTRAS = "Perfil", "Projetos", "Código", "Extras"
GRUPOS = (PERFIL, PROJETOS, CODIGO, EXTRAS)

Item = namedtuple("Item", "id grupo titulo peso por_que como_fazer")
# Os pesos somam 100 e são um palpite razoável, não uma medida: pesam mais o segredo exposto e o README dos projetos. As dicas falam em
# termos gerais, com os nomes que o GitHub mostra na tela; nada aqui depende de dado pessoal.
ITENS = [
    Item("foto_nome", PERFIL, "Foto e nome de verdade", 5,
         "Quem recebe o seu currículo quase sempre abre o seu perfil. Foto e nome reais mostram que existe uma pessoa ali e passam confiança.",
         "Em Settings > Public profile, escreva o nome que você usa no currículo e ponha uma foto de rosto, com fundo simples."),
    Item("bio", PERFIL, "Bio de uma linha com o cargo que você procura", 8,
         "A bio aparece logo embaixo do seu nome. Em dez segundos o recrutador precisa entender o que você procura.",
         "Escreva uma linha só, com o cargo e as 2 ou 3 tecnologias principais. Ex.: “Analista de suporte | Windows, Linux e redes”."),
    Item("contato", PERFIL, "Link do LinkedIn e e-mail de contato", 6,
         "Se o recrutador gostou do que viu, precisa de um jeito rápido de falar com você. Sem contato, ele passa para o próximo.",
         "Em Settings > Public profile, preencha “Social accounts” com o link do seu LinkedIn e escolha um e-mail em “Public email” "
         "(um que você leia todo dia)."),
    Item("readme_perfil", PERFIL, "README do perfil", 7,
         "É o texto de apresentação no topo do seu perfil: o único lugar onde você conta a sua história do seu jeito.",
         "Crie um repositório público com o mesmo nome do seu usuário e um arquivo README.md. Conte quem você é, o que procura, o que está "
         "estudando e como falar com você. O GitHub mostra esse texto no seu perfil."),
    Item("fixados", PROJETOS, "De 3 a 6 projetos fixados no perfil", 8,
         "O recrutador olha os projetos fixados antes de decidir se continua. Os que não estão fixados quase ninguém abre.",
         "No seu perfil, clique em “Customize your pins” e escolha de 3 a 6 projetos: os mais completos, não os mais antigos."),
    Item("readme_projetos", PROJETOS, "Cada projeto fixado tem um README claro", 12,
         "Sem README, quem chega ao projeto não entende o que ele faz e vai embora. O README é a vitrine do projeto.",
         "Para cada projeto, diga o que ele resolve, as tecnologias, como instalar e rodar e o que você aprendeu. A aba “Gerar README” "
         "desta janela monta o texto."),
    Item("testes", PROJETOS, "Pelo menos um projeto com testes", 7,
         "Testes mostram que você se preocupa em saber se o código funciona. Poucos candidatos de entrada têm, e isso chama atenção.",
         "Crie uma pasta tests com alguns testes simples (em Python, por exemplo, com o unittest) e escreva no README como rodá-los."),
    Item("demo", PROJETOS, "Pelo menos um projeto com demonstração ou prints", 8,
         "O recrutador não vai instalar nada para testar. Ele quer ver o projeto funcionando em poucos segundos.",
         "Tire 2 ou 3 prints da tela (ou grave um GIF curto), ponha no README e, se o projeto roda na internet, deixe o link."),
    Item("descricao_repos", PROJETOS, "Descrição curta em cada repositório", 5,
         "A descrição aparece na lista dos seus repositórios e nas buscas. Repositório sem descrição parece abandonado.",
         "Na página do repositório, clique na engrenagem ao lado de “About” e escreva uma frase dizendo o que ele faz."),
    Item("commits", CODIGO, "Commits recentes e com mensagem clara", 7,
         "Commits recentes mostram que você está programando agora. Mensagens claras mostram que você trabalha de forma organizada.",
         "Faça commits pequenos, com mensagem que diga o que mudou (ex.: “Corrige o cálculo do desconto”), e evite “teste” ou “arrumei”. "
         "Procure ter algum commit dos últimos 30 dias."),
    Item("sem_segredos", CODIGO, "Nenhum segredo (senha, chave, token) nos repositórios", 13,
         "Robôs varrem o GitHub atrás de senhas e chaves, e quem avalia código procura isso logo de cara. Um segredo exposto pode custar "
         "dinheiro e a sua credibilidade.",
         "Pesquise em cada repositório por password, senha, token, secret e api_key. Achou uma de verdade? Troque a senha ou gere outra chave "
         "no serviço de origem (apagar o arquivo não basta: o histórico do Git guarda). Depois guarde os segredos num arquivo fora do "
         "repositório e ponha o nome dele no .gitignore."),
    Item("gitignore_licenca", CODIGO, ".gitignore e licença", 4,
         "O .gitignore deixa lixo e segredos fora do repositório. A licença diz o que os outros podem fazer com o seu código: sem ela, "
         "ninguém tem permissão clara para usá-lo.",
         "Ao criar um repositório, marque “Add .gitignore” (escolha a sua linguagem) e “Choose a license” (a MIT é a mais comum em projetos "
         "de portfólio). Num repositório que já existe, use “Add file” > “Create new file” e escreva .gitignore ou LICENSE no nome do arquivo."),
    Item("topicos", EXTRAS, "Tópicos (topics) nos repositórios", 4,
         "Os tópicos ajudam a achar o seu projeto nas buscas do GitHub e mostram a tecnologia de relance.",
         "Na página do repositório, clique na engrenagem ao lado de “About” e acrescente de 3 a 6 tópicos, em minúsculas (ex.: python, sqlite)."),
    Item("problema_real", EXTRAS, "Um projeto que resolve um problema real", 6,
         "Projeto copiado de tutorial todo candidato tem. Um que resolve um problema de verdade dá assunto para a entrevista, e você conta "
         "a história com segurança.",
         "Pense numa tarefa chata que você (ou alguém que você conhece) faz à mão e automatize. No README, conte qual era o problema e como "
         "o projeto ajuda."),
]
_POR_ID = {i.id: i for i in ITENS}


def item(id_do_item):
    if id_do_item not in _POR_ID:
        raise ValueError(f"item desconhecido: {id_do_item}")
    return _POR_ID[id_do_item]


# --- Checklist (marcas e nota no banco do app) ---
def marcados():
    """Os ids dos itens marcados. Valor estranho no banco, ou item que não existe mais, não conta."""
    guardado = {chave[len(_PREFIXO_MARCA):]: valor for chave, valor in cand_db.meta_com_prefixo(_PREFIXO_MARCA)}
    return {i.id for i in ITENS if guardado.get(i.id) == "1"}


def nota(ids=None):
    """De 0 a 100: a soma dos pesos dos itens marcados (os de `ids`, ou os do banco)."""
    ids = marcados() if ids is None else ids
    return sum(i.peso for i in ITENS if i.id in ids)


def marcar(id_do_item, marcado=True):
    """Guarda a marca (e a nota nova) e devolve a nota. Item desconhecido levanta ValueError sem gravar nada."""
    item(id_do_item)
    cand_db.meta_salvar(_PREFIXO_MARCA + id_do_item, "1" if marcado else "0")
    pontos = nota()
    cand_db.meta_salvar(CHAVE_NOTA, pontos)
    return pontos


def pendentes():
    """Os itens que faltam, do mais pesado para o mais leve (em empate, a ordem da lista)."""
    feitos = marcados()
    return sorted((i for i in ITENS if i.id not in feitos), key=lambda i: -i.peso)


def resumo():
    """A frase que diz quantos itens faltam e por qual começar."""
    faltam = pendentes()
    if not faltam:
        return "✔ Tudo marcado: o seu GitHub está pronto para o recrutador. Confira de novo a cada projeto novo."
    primeiro = faltam[0]
    if len(faltam) == 1:
        return f"Falta 1 item: {primeiro.titulo} (vale {primeiro.peso} pontos)."
    return f"Faltam {len(faltam)} itens; comece pelo mais pesado: {primeiro.titulo} (vale {primeiro.peso} pontos)."


# --- Gerador de README ---
LICENCA_NENHUMA, LICENCA_MIT = "Nenhuma", "MIT"
LICENCAS = (LICENCA_NENHUMA, LICENCA_MIT)
PREENCHA = "[preencha]"
_FALTA = {"nome": "Nome do projeto", "resolve": "Escreva uma frase dizendo qual problema o projeto resolve.",
          "tecnologias": "Liste as tecnologias que você usou.", "como_rodar": "Escreva os passos para instalar e rodar o projeto.",
          "aprendi": "Conte o que você aprendeu fazendo este projeto."}
# O modelo vem comentado: o comentário do Markdown não aparece no README e o gerador o tira, então o exemplo nunca vira texto do projeto
MODELO_COMO_RODAR = """<!-- MODELO DE EXEMPLO (some quando o README é montado): troque pelos passos do SEU projeto.
1. Baixe o projeto: git clone <endereço do repositório>
2. Entre na pasta: cd <nome da pasta>
3. Instale o que ele precisa: <comando de instalação>
4. Rode: <comando que inicia o projeto>
-->
"""


def projetos_cadastrados():
    """Os projetos de "Meus projetos" (como o portfolio.py os guarda), por ordem de nome."""
    return cand_db.projetos_listar()


def dados_do_projeto(projeto):
    """O que o app já sabe do projeto cadastrado, para pré-preencher o formulário: nome, frase e tecnologias (as tecnologias, do jeito que o
    portfolio.py as entende). O link do cadastro fica de fora: costuma ser o do repositório, e o campo daqui é o da demonstração."""
    return {"nome": linha_unica(projeto.get("nome")), "resolve": linha_unica(projeto.get("descricao")),
            "tecnologias": ", ".join(portfolio.tecnologias(projeto.get("tecnologias")))}


def lista_de_tecnologias(texto):
    """As tecnologias que a pessoa escreveu, uma por item e sem repetir (Python e python são a mesma)."""
    # shortcut: só vírgula, ponto e vírgula e quebra de linha separam (CI/CD fica inteiro, mas "Python/SQLite" vira um item só); tratar a barra se a pessoa errar muito
    vistas, itens = set(), []
    for parte in re.split(r"[,;\n]", texto or ""):
        parte = linha_unica(re.sub(r"^\s*[-*•·]\s+", "", parte))
        if parte and parte.lower() not in vistas:
            vistas.add(parte.lower())
            itens.append(parte)
    return itens


def _sem_comentarios(texto):
    """Tira os comentários <!-- --> (o modelo) e as pontas soltas de um comentário que a pessoa não fechou: ele esconderia o resto do README."""
    texto = re.sub(r"<!--.*?-->", "", (texto or "").replace("\r\n", "\n"), flags=re.S).replace("<!--", "").replace("-->", "")
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


def _endereco(texto):
    """O link como a pessoa escreveu; só ganha https:// quando ela escreveu apenas o endereço (meusite.com/app), para clicar no GitHub."""
    link = linha_unica(texto)
    if link and " " not in link and "." in link and "://" not in link:
        return "https://" + link
    return link


def gerar_readme(nome="", resolve="", tecnologias="", como_rodar="", aprendi="", proximos="", demo="", licenca=LICENCA_NENHUMA):
    """O README.md em Markdown, só com o que foi escrito. Nome, frase, tecnologias, "Como rodar" e "O que aprendi" que ficaram vazios
    aparecem com [preencha]; demonstração, "Próximos passos" e licença (MIT, se escolhida) só entram quando têm conteúdo."""
    if licenca not in LICENCAS:
        raise ValueError(f"licença desconhecida: {licenca}")
    nome = linha_unica(nome).lstrip("# ")  # Um # a mais no começo viraria um título de nível 2
    lista = "\n".join(f"- {t}" for t in lista_de_tecnologias(tecnologias))
    endereco = _endereco(demo)
    blocos = [f"# {nome or PREENCHA + ' ' + _FALTA['nome']}", linha_unica(resolve) or f"{PREENCHA} {_FALTA['resolve']}"]
    if endereco:
        blocos += ["## Demonstração", f"Veja funcionando: {endereco}"]
    blocos += ["## Tecnologias", lista or f"{PREENCHA} {_FALTA['tecnologias']}",
               "## Como rodar", _sem_comentarios(como_rodar) or f"{PREENCHA} {_FALTA['como_rodar']}",
               "## O que aprendi", (aprendi or "").replace("\r\n", "\n").strip() or f"{PREENCHA} {_FALTA['aprendi']}"]
    if (proximos or "").strip():
        blocos += ["## Próximos passos", proximos.replace("\r\n", "\n").strip()]
    if licenca == LICENCA_MIT:
        blocos += ["## Licença", "Este projeto está sob a licença MIT."]
    return "\n\n".join(blocos) + "\n"


def pendencias(texto):
    """Quantos trechos do README ainda estão com [preencha]."""
    return (texto or "").count(PREENCHA)


def salvar_readme(caminho, texto):
    """Grava o README em UTF-8, com a quebra de linha do Git (LF). Levanta ValueError, com a explicação, se não der para gravar."""
    if not (caminho or "").strip():
        raise ValueError("Escolha onde salvar o arquivo.")
    texto = texto or ""
    try:
        with open(caminho, "w", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(texto if texto.endswith("\n") else texto + "\n")
    except OSError as erro:
        raise ValueError(f"Não consegui salvar o arquivo: {erro.strerror or erro}") from erro
