"""Celular: Treino técnico de TI. Um cartão de pergunta por vez (suporte, redes, Linux, SQL, programação, Git, segurança, nuvem): Mostrar a
resposta, Acertei ou Errei, com a mesma repetição espaçada da janela do PC. Dá para treinar só uma área."""
import modules.celular_telas as t
import modules.treino_tecnico as treino

ID = "treino"
TITULO = "🧠 Treino técnico"
RESUMO = "Cartões de pergunta e resposta (suporte, redes, Linux, SQL, programação, Git, segurança, nuvem) que voltam nos dias certos."


def _cartao(id_do_cartao):
    achado = next((c for c in treino.CARTOES if c[0] == id_do_cartao), None)
    if achado is None:
        raise ValueError("esse cartão não existe")
    return achado


def _area(valor):
    if valor in (None, ""):
        return ""
    if valor not in treino.AREAS:
        raise ValueError("essa área não existe")
    return valor


def _escolher_area(atual):
    return t.opcoes(t.opcao("Todas" if atual else "✔ Todas", "area"), *[t.opcao(("✔ " if a == atual else "") + a, "area", area=a) for a in treino.AREAS], em_linha=True)


def _principal(area="", ultimo=None):
    r = treino.resumo(area or None)
    cartao = treino.proximo(area or None, fora=(ultimo,) if ultimo else ()) or treino.proximo(area or None)  # O que acabou de sair não volta na hora
    cabecalho = [t.texto(f"{r['para_hoje']} para hoje · {r['dominados']} dominados de {r['total']}" + (f" · área: {area}" if area else "")), _escolher_area(area)]
    if cartao is None:
        return t.tela(TITULO, *cabecalho, t.secao("🎉 Por hoje é só!"), t.texto("Volte amanhã: os cartões que você acertou voltam nos dias certos."))
    return t.tela(TITULO, *cabecalho, t.texto(cartao[1]), t.secao(cartao[3]), t.botao("👁 Mostrar a resposta", "mostrar", id=cartao[0], area=area))


def _resposta(id_do_cartao, area):
    c = _cartao(id_do_cartao)
    return t.tela(TITULO, t.texto(c[1]), t.secao(c[3]), t.texto(c[4]),
                  t.opcoes(t.opcao("✔ Acertei", "acertei", id=c[0], area=area), t.opcao("✘ Errei", "errei", id=c[0], area=area), em_linha=True))


def abrir():
    return _principal()


def agir(acao, dados, campos):
    area = _area(dados.get("area"))
    if acao == "mostrar":
        return _resposta(dados.get("id"), area)
    if acao in ("acertei", "errei"):
        c = _cartao(dados.get("id"))
        treino.responder(c[0], acao == "acertei")
        return _principal(area, ultimo=c[0])
    return _principal(area)
