"""Celular: Cola de comandos de TI. Busque um comando de Windows, Linux, Git, redes ou SQL (sem acento), veja o que ele faz, o exemplo e o aviso de cuidado, e
copie o comando ou o exemplo. O app só mostra e copia: nunca executa nada."""
import modules.cola_de_comandos as cola
import modules.celular_telas as t

ID = "comandos"
TITULO = "📋 Cola de comandos"
RESUMO = "Busque um comando de Windows, Linux, Git, redes ou SQL, veja o que faz e copie. O app só mostra e copia: nunca executa nada."
MAX_NA_TELA = 30
MAX_BUSCA = 100  # Letras da busca que voltam no botão de voltar


def _categoria(valor):
    if valor in (None, "", cola.TODAS):
        return cola.TODAS
    if valor not in cola.CATEGORIAS:
        raise ValueError("essa categoria não existe")
    return valor


def _busca(texto, categoria):
    achados = cola.buscar(texto, categoria)
    seletor = t.opcoes(*[t.opcao(("✔ " if c == categoria else "") + c, "buscar", cat=c) for c in (cola.TODAS, *cola.CATEGORIAS)], em_linha=True)
    nota = f"{len(achados)} comando(s)" + (f" (mostro os {MAX_NA_TELA} primeiros: escreva mais letras para afinar)" if len(achados) > MAX_NA_TELA else "") + "."
    return t.tela(TITULO, t.campo("busca", "O que você procura? (ex.: ping, permissões, branch)", texto), t.botao("🔎 Buscar", "buscar", cat=categoria), seletor, t.texto(nota),
                  t.opcoes(*[t.opcao(c.comando, "ver", c.faz, id=c.id, q=texto, cat=categoria) for c in achados[:MAX_NA_TELA]]), manter=True)


def _ver(id_do_comando, texto, categoria):
    c = cola.comando(id_do_comando)
    aviso = [t.aviso(c.cuidado, False)] if c.cuidado else []
    return t.tela(TITULO, t.botao("← Voltar à busca", "buscar", q=texto, cat=categoria), t.secao(c.comando), t.texto(c.faz), *aviso,
                  t.copiar("📋 Copiar o comando", c.comando), t.secao("Exemplo"), t.texto(c.exemplo), t.copiar("📋 Copiar o exemplo", c.exemplo),
                  t.texto("Troque o que está entre < > pelo que é seu. O app só mostra e copia: nunca executa nada."))


def abrir():
    return _busca("", cola.TODAS)


def agir(acao, dados, campos):
    categoria = _categoria(dados.get("cat"))
    texto = dados["q"] if isinstance(dados.get("q"), str) else campos.get("busca", "")
    texto = texto[:MAX_BUSCA]
    if acao == "ver":
        return _ver(dados.get("id"), texto, categoria)
    return _busca(texto, categoria)
