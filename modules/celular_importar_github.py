"""Celular: Importar do GitHub. Escreva o seu usuário, busque os seus repositórios públicos (quem fala com o GitHub é o PC, só lendo, sem login), marque os que
viram projetos e importe para o "Meus projetos". A lista fica na memória do app até você importar, buscar de novo ou fechar o app. Nada é publicado e nada é apagado."""
import threading

from .utils import print_log
import modules.celular_telas as t
import modules.importar_github as ig

ID = "importar_github"
TITULO = "📥 Importar do GitHub"
RESUMO = "Traga os seus repositórios públicos do GitHub para o Meus projetos: busque, marque os que quer e importe. O PC só lê o que qualquer pessoa vê, sem login."
MAX_NA_TELA = 40  # shortcut: os 40 mais recentes (a tela aceita 80 peças); para escolher entre mais, use o PC
_busca = {"usuario": "", "itens": [], "marcados": set()}  # shortcut: uma busca por vez, só na memória do app (some quando ele fecha)
_trava = threading.Lock()


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _formulario(aviso=None, ok=True, digitado=None):
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None,
                  t.texto("Traz os seus repositórios públicos do GitHub para o “Meus projetos” (nome, linguagem e assuntos, descrição e link). Só lê o que qualquer pessoa "
                          "vê, sem login e sem senha. Repositório privado não aparece: cadastre à mão. Nada é publicado e nada é apagado."),
                  t.campo("usuario", "Seu usuário do GitHub (o que vem depois de github.com/)", ig.usuario_guardado() if digitado is None else digitado),
                  t.botao("🔎 Buscar repositórios", "buscar"), manter=True)


def _lista(aviso=None, ok=True):
    with _trava:
        usuario, itens, marcados = _busca["usuario"], list(_busca["itens"]), set(_busca["marcados"])
    blocos = [t.aviso(aviso, ok) if aviso else None,
              t.secao(f"{usuario}: {_plural(len(itens), 'repositório público', 'repositórios públicos')}"),
              t.texto(f"Marque os que viram projetos. Já vêm marcados (até {ig.MAX_MARCADOS_DE_INICIO}) os mais recentes que não são cópia, nem vazios, nem arquivados, nem já cadastrados.")]
    for item in itens[:MAX_NA_TELA]:
        tecnologias = f" — {item['tecnologias'][:30]}" if item["tecnologias"] else ""
        avisos = f" ({'; '.join(item['avisos'])})" if item["avisos"] else ""
        blocos.append(t.marca(item["nome"] + tecnologias + avisos, item["nome"] in marcados, "marcar", nome=item["nome"]))
    if len(itens) > MAX_NA_TELA:
        blocos.append(t.texto(f"Mostrando {MAX_NA_TELA} de {len(itens)}. Para escolher entre os outros, use o PC."))
    blocos += [t.botao(f"📥 Importar os marcados ({len(marcados)})", "importar"), t.opcoes(t.opcao("🔎 Buscar de novo", "novo"))]
    return t.tela(TITULO, *blocos, manter=True)


def abrir():
    with _trava:
        tem_lista = bool(_busca["itens"])
    return _lista() if tem_lista else _formulario()


def agir(acao, dados, campos):
    if acao == "buscar":
        digitado = campos.get("usuario", "")
        try:
            resultado = ig.listar(digitado)
        except ValueError as erro:  # Usuário inválido, não achado, sem internet, limite do GitHub: a tela volta com o que foi digitado
            return _formulario(str(erro), False, digitado)
        with _trava:
            _busca.update(usuario=resultado["usuario"], itens=resultado["itens"], marcados={i["nome"] for i in resultado["itens"] if i["marcado"]})
        return _lista()
    if acao == "novo":
        with _trava:
            _busca.update(itens=[], marcados=set())
        return _formulario()
    with _trava:
        itens = list(_busca["itens"])
    if not itens:  # O app fechou e abriu de novo, ou nunca buscou
        return _formulario("A lista sumiu (o app foi fechado e aberto de novo). Busque outra vez.", False)
    if acao == "marcar":
        nome = dados.get("nome")
        if isinstance(nome, str) and any(item["nome"] == nome for item in itens):  # Só nomes que estão na lista
            with _trava:
                (_busca["marcados"].add if dados.get("marcada") else _busca["marcados"].discard)(nome)
        return _lista()
    if acao == "importar":
        with _trava:
            escolhidos = [item for item in itens if item["nome"] in _busca["marcados"]]
        if not escolhidos:
            return _lista("Nada marcado: marque ao menos um repositório.", False)
        try:
            feito = ig.importar(escolhidos)
        except Exception as erro:  # Banco travado antes de começar
            print_log(f"Importar do GitHub (celular): não consegui cadastrar ({erro.__class__.__name__}: {erro}).")
            return _lista("Não consegui cadastrar agora. Tente de novo em alguns segundos.", False)
        texto, ok = ig.resumo(feito)
        with _trava:
            _busca.update(itens=ig.atualizar(itens), marcados=set())  # Quem entrou agora aparece como já cadastrado; marcados vazio = nada vem marcado de novo
        return _lista(texto, ok)
    return _lista()
