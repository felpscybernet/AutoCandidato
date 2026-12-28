"""Celular: Inglês para TI. O cartão do dia (termo, Mostrar, Acertei ou Errei, com repetição espaçada) e as perguntas de entrevista em inglês, com a
tradução, o esqueleto de resposta para você completar e copiar e uma dica. O que você escreve no esqueleto não é guardado."""
import modules.celular_telas as t
import modules.ingles_ti as ingles

ID = "ingles"
TITULO = "🌐 Inglês para TI"
RESUMO = "Cartões de vocabulário técnico (voltam em 1, 3, 7 e 14 dias) e perguntas de entrevista em inglês com esqueleto de resposta."


def _cartao(termo):
    achado = next((c for c in ingles.TERMOS if c[0] == termo), None)
    if achado is None:
        raise ValueError("esse cartão não existe")
    return achado


def _principal(ultimo=None):
    fila = ingles.sessao()
    proximo = next((c for c in fila if c[0] != ultimo), fila[0] if fila else None)  # O que acabou de sair não volta na hora
    aprendidos = "\n".join(f"{c}: {a} de {n}" for c, (a, n) in ingles.aprendidos_por_categoria().items())
    fim = [t.botao("💬 Perguntas de entrevista", "frases"), t.secao("Aprendidos (acertou 3 vezes seguidas)"), t.texto(aprendidos)]
    if proximo is None:
        return t.tela(TITULO, t.secao("🎉 Por hoje é só!"), t.texto("Volte amanhã: os cartões que você acertou voltam nos dias certos e entram cartões novos."), *fim)
    return t.tela(TITULO, t.texto(f"{'Falta' if len(fila) == 1 else 'Faltam'} {len(fila)} hoje · {proximo[3]}"), t.secao(proximo[0]),
                  t.botao("👁 Mostrar o significado", "mostrar", termo=proximo[0]), *fim)


def _significado(termo):
    c = _cartao(termo)
    return t.tela(TITULO, t.texto(c[3]), t.secao(c[0]), t.texto(c[1]), t.texto(f"Exemplo: {c[2]}"),
                  t.opcoes(t.opcao("✔ Acertei", "acertei", termo=termo), t.opcao("✘ Errei", "errei", termo=termo), em_linha=True))


def _frase(n):
    pergunta, traducao, esqueleto, dica = ingles.FRASES[n][:4]
    total = len(ingles.FRASES)
    return t.tela(TITULO, t.botao("← Perguntas", "frases"), t.secao(pergunta), t.texto(traducao), t.texto(f"💡 {dica}"),
                  t.texto("Troque o que está entre [colchetes] pelo que é verdade na sua história: o app não inventa experiência. "
                          "O que você escrever aqui não é guardado; copie antes de sair."),
                  t.campo("esqueleto", "Seu esqueleto de resposta", esqueleto, linhas=9), t.copiar("📋 Copiar o esqueleto", campo="esqueleto"),
                  t.opcoes(t.opcao("← Anterior", "frase", n=(n - 1) % total), t.opcao("Próxima pergunta →", "frase", n=(n + 1) % total), em_linha=True))


def abrir():
    return _principal()


def agir(acao, dados, campos):
    if acao == "mostrar":
        return _significado(dados.get("termo"))
    if acao in ("acertei", "errei"):
        termo = _cartao(dados.get("termo"))[0]
        ingles.responder(termo, acao == "acertei")
        return _principal(ultimo=termo)
    if acao == "frases":
        return t.tela(TITULO, t.botao("← Cartões", "abrir"), t.opcoes(*[t.opcao(f[0], "frase", n=i) for i, f in enumerate(ingles.FRASES)]))
    if acao == "frase":
        return _frase(t.inteiro(dados.get("n"), 0, len(ingles.FRASES) - 1, "pergunta"))
    return _principal()
