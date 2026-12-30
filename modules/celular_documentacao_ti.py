"""Celular: Documentação de TI. A lista das 6 situações inventadas (2 runbooks, 2 POPs e 2 post-mortems, com a sua melhor nota); a situação escolhida, com o pedido, os
fatos e as seções esperadas, o quadro para escrever (ou colar) o documento e, ao conferir, na mesma tela, a nota, a conta dela, um ✔ ou ✘ com dica em cada item e o
documento-modelo. A conferência é do módulo documentacao_ti, a mesma da janela do PC. O celular não guarda nada, e o PC guarda só a melhor nota: o texto vai e volta
no campo da tela."""
import modules.celular_telas as t
import modules.documentacao_ti as dt

ID = "documentacao_ti"
TITULO = "📚 Documentação de TI"
RESUMO = "Escreva um runbook, um POP ou um post-mortem sem culpados para uma situação inventada e veja a nota, um ✔ ou ✘ com dica em cada item e um documento-modelo."
INTRO = ("Escolha uma situação, escreva (ou cole) o documento no campo e toque em Conferir. A conferência é feita no PC, sem IA e sem internet: o app procura as seções, os "
         "passos, os horários e as palavras vagas, dá uma nota de 0 a 100, mostra a conta e um documento-modelo. Só a sua melhor nota de cada situação fica guardada; o texto não.")
LINHAS_DO_CAMPO = 10


def _lista():
    p = dt.progresso()
    itens = []
    for s in dt.SITUACOES:
        nota = dt.melhor_nota(s.id)
        itens.append(t.opcao(s.titulo, "situacao", "Ainda não feita" if nota is None else f"Melhor nota: {nota} de 100", s=s.id))
    brancos = [t.copiar(f"📋 Copiar modelo em branco: {tipo.curto}", dt.modelo_em_branco(tipo.id)) for tipo in dt.TIPOS.values()]
    return t.tela(TITULO, t.texto(INTRO), t.texto(f"{p['feitas']} de {p['total']} situações com nota; {p['boas']} com nota {dt.BOA} ou mais."), t.opcoes(*itens),
                  t.botao("📚 Runbook, POP e post-mortem: qual a diferença?", "guia"), *brancos, t.texto(dt.AVISO))


def _guia():
    blocos = [t.botao("← Situações", "abrir")]
    for nome, texto in dt.GUIA:
        blocos += [t.secao(nome), t.texto(texto)]
    for tipo in dt.TIPOS.values():
        blocos += [t.secao(f"O que o {tipo.curto} precisa ter"), t.texto(dt.texto_das_secoes(tipo.id))]
    blocos.append(t.texto(dt.AVISO))
    return t.tela(TITULO, *blocos)


def _resultado(r, melhor):
    blocos = [t.secao(f"Nota {r.nota} de 100"), t.texto(f"{dt.veredito(r.nota, r.segredo)}\n{r.conta}"),
              t.texto(f"Sua melhor nota nesta situação: {melhor} de 100." if melhor is not None else "Não consegui guardar a nota agora (o banco do PC está ocupado).")]
    blocos += [t.aviso(dt.linha_do_item(i), i.ok) for i in r.itens]
    blocos += [t.secao("O documento-modelo"), t.texto(dt.texto_do_modelo(r.situacao.id)), t.copiar("📋 Copiar o documento-modelo", dt.texto_do_modelo(r.situacao.id)),
               t.copiar(f"📋 Copiar modelo em branco: {dt.TIPOS[r.situacao.tipo].curto}", dt.modelo_em_branco(r.situacao.tipo))]
    return blocos


def _situacao(situacao_id, documento="", resultado=None, aviso=None):
    """A tela da situação. `documento` é o texto que volta no campo; `resultado` é (conferência, melhor nota)."""
    s = dt.situacao(situacao_id)
    tipo = dt.TIPOS[s.tipo]
    blocos = [t.botao("← Situações", "abrir"), t.secao(s.titulo), t.secao("O pedido"), t.texto(s.pedido), t.secao("Os fatos (fora de ordem; nem todos servem)"),
              t.texto("\n".join("• " + fato for fato in s.fatos)), t.secao(f"Seções esperadas ({tipo.curto})"), t.texto(" · ".join(x.nome for x in tipo.secoes)),
              t.secao("Escreva o documento"), t.campo("documento", f"Seu {tipo.curto} (escreva ou cole aqui)", documento, linhas=LINHAS_DO_CAMPO),
              t.opcoes(t.opcao("✔ Conferir", "conferir", s=s.id), t.opcao("🗑 Limpar", "situacao", s=s.id), em_linha=True),
              t.copiar(f"📋 Copiar modelo em branco: {tipo.curto}", dt.modelo_em_branco(tipo.id))]
    if aviso:
        blocos.append(aviso)  # Logo abaixo dos botões: a tela é comprida e o aviso lá em cima ficaria fora da vista
    if resultado:
        blocos += _resultado(*resultado)
    return t.tela(TITULO, *blocos, manter=bool(aviso or resultado))


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "guia":
        return _guia()
    if acao not in ("situacao", "conferir"):
        return _lista()
    s = dt.situacao(dados.get("s"))  # Situação que não existe: ValueError
    if acao == "situacao":
        return _situacao(s.id)
    documento = campos["documento"] if isinstance(campos.get("documento"), str) else ""
    try:
        r = dt.conferir(s.id, documento)
    except dt.ErroDocumento as erro:  # Nada escrito: a mesma tela, com o aviso em vermelho
        return _situacao(s.id, documento, aviso=t.aviso(str(erro), False))
    try:
        melhor = dt.registrar(s.id, r.nota)
    except Exception:  # Banco ocupado: o resultado aparece mesmo assim, só a nota não fica guardada
        melhor = None
    return _situacao(s.id, documento, resultado=(r, melhor))
