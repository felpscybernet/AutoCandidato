"""Celular: Fila de chamados. A lista das 12 rodadas (com a melhor nota); a rodada escolhida, com os 5 chamados em ordem sorteada e um botão “Atender em seguida” por chamado ainda
não escolhido (a sua ordem e a semente do sorteio voltam nos botões, então o celular não guarda nada); e, ao conferir, na mesma tela, a nota por pares, a sua ordem ao lado da
ordem de referência, o “por que” de cada chamado e a armadilha da rodada. As regras e a nota são do módulo fila_chamados, as mesmas da janela do PC, que guarda só a melhor nota."""
import modules.celular_telas as t
import modules.fila_chamados as fc

ID = "fila_chamados"
TITULO = "🎯 Fila de chamados: quem atender primeiro?"
RESUMO = "Cinco chamados de uma clínica chegam juntos: escolha a ordem de atendimento e veja a nota, a prioridade de cada um e a armadilha da rodada."
INTRO = ("Chegaram cinco chamados ao mesmo tempo: por qual você começa? Escolha uma rodada, toque nos chamados na ordem em que os atenderia e confira. O app compara com a ordem que "
         "as regras dão (toque em Como o app decide para ver a tabela) e mostra a nota e o porquê de cada chamado. É um treino com chamados inventados, sem IA e sem internet; "
         "só a sua melhor nota de cada rodada fica guardada, no PC.")
AJUDA = "Toque em Atender em seguida nos chamados, na ordem em que você os atenderia. A ordem na tela é sorteada. Dá para desfazer o último toque."


def _lista():
    p = fc.progresso()
    itens = [t.opcao(f"{r.numero}. {r.titulo}", "iniciar", f"{fc.NOMES_DOS_NIVEIS[r.nivel]} · {fc.nota_em_texto(fc.melhor_nota(r.id))}", r=r.id) for r in fc.RODADAS]
    return t.tela(TITULO, t.texto(INTRO), t.texto(f"{p['feitas']} de {p['total']} rodadas com nota; {p['boas']} com nota {fc.NOTA_BOA} ou mais."), t.opcoes(*itens),
                  t.botao("📚 Como o app decide", "regras"), t.texto(fc.AVISO))


def _regras():
    blocos = [t.botao("← Rodadas", "abrir")]
    for nome, texto in fc.REGRAS:
        blocos += [t.secao(nome), t.texto(texto)]
    blocos += [t.secao("Tabela impacto × urgência = prioridade"), t.tabela(fc.CABECALHO_DA_MATRIZ, fc.linhas_da_matriz()), t.texto(fc.AVISO)]
    return t.tela(TITULO, *blocos)


def _fila(rodada_id, semente, ordem, manter=False):
    """A tela da rodada. `ordem` são os números dos chamados já escolhidos (voltam nos botões); `manter` deixa a página na altura em que você tocou."""
    r = fc.rodada(rodada_id)
    na_tela = fc.ordem_na_tela(r.id, semente)
    blocos = [t.botao("← Rodadas", "abrir"), t.secao(f"Rodada {r.numero} · {r.titulo}"), t.texto(f"{fc.NOMES_DOS_NIVEIS[r.nivel]}. {r.cenario}"), t.texto(AJUDA), t.texto(fc.LEGENDA)]
    for i in na_tela:
        c = fc.chamado(r.id, i)
        lugar = f"{ordem.index(i) + 1}º ✔ " if i in ordem else ""
        blocos += [t.secao(f"{lugar}{c.id} · {c.titulo}"), t.texto(f"Quem pede: {c.quem}\n{c.relato}\n{fc.fatos(c)}")]
    blocos.append(t.texto("Sua ordem: " + (" → ".join(str(i) for i in ordem) or "nenhum chamado escolhido ainda")))
    if len(ordem) == len(na_tela):
        blocos.append(t.opcoes(t.opcao("✔ Conferir", "conferir", r=r.id, s=semente, o=list(ordem))))
    else:
        blocos.append(t.opcoes(*[t.opcao(f"{i} · {fc.chamado(r.id, i).titulo}", "pegar", "Atender em seguida", r=r.id, s=semente, o=list(ordem), c=i) for i in na_tela if i not in ordem]))
    if ordem:
        blocos.append(t.opcoes(t.opcao("↩ Desfazer o último", "desfazer", r=r.id, s=semente, o=list(ordem)), t.opcao("🔁 Recomeçar", "iniciar", r=r.id), em_linha=True))
    return t.tela(TITULO, *blocos, manter=manter)


def _resultado(res, melhor):
    r = res.rodada
    blocos = [t.botao("← Rodadas", "abrir"), t.secao(f"Nota {res.nota} de 100  {fc.estrelas_em_texto(res.estrelas)}"), t.aviso(fc.veredito(res.nota), res.nota >= fc.NOTA_BOA),
              t.texto(fc.conta_da_nota(res)),
              t.texto(f"Sua melhor nota nesta rodada: {melhor} de 100." if melhor is not None else "Não consegui guardar a nota agora (o banco do PC está ocupado)."),
              t.secao("Sua ordem × ordem de referência"), t.tabela(("Posição", "Sua ordem", "Ordem de referência"), fc.linhas_da_comparacao(r.id, res.ordem)),
              t.secao("Por que cada chamado vai nessa posição")]
    for e in res.explicacoes:
        blocos += [t.secao(e.cabecalho), t.texto(e.texto)]
    blocos += [t.secao("A armadilha da rodada"), t.texto(r.armadilha or "Sem armadilha nesta rodada: é só aplicar a tabela e os desempates."),
               t.opcoes(t.opcao("🔁 Tentar de novo", "iniciar", r=r.id), t.opcao("➡ Próxima rodada", "iniciar", r=fc.proxima_rodada(r.id)), em_linha=True), t.botao("← Rodadas", "abrir")]
    return t.tela(TITULO, *blocos)


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "regras":
        return _regras()
    if acao not in ("iniciar", "pegar", "desfazer", "conferir"):
        return _lista()
    r = fc.rodada(dados.get("r"))  # Rodada que não existe: ValueError
    if acao == "iniciar":
        return _fila(r.id, fc.nova_semente(), [])
    semente = t.inteiro(dados.get("s"), 0, fc.MAX_SEMENTE, "semente")
    ordem = list(fc.ordem_valida(r.id, dados.get("o"), completa=acao == "conferir"))
    if acao == "pegar":
        c = fc.chamado(r.id, dados.get("c"))  # Chamado que não é da rodada: ValueError
        if c.id in ordem or len(ordem) == len(r.chamados):
            raise ValueError("chamado já escolhido")
        return _fila(r.id, semente, ordem + [c.id], manter=True)
    if acao == "desfazer":
        if not ordem:
            raise ValueError("não há o que desfazer")
        return _fila(r.id, semente, ordem[:-1], manter=True)
    res = fc.conferir(r.id, ordem)
    try:
        melhor = fc.registrar(r.id, res.nota)
    except Exception:  # Banco ocupado: o resultado aparece mesmo assim, só a nota não fica guardada
        melhor = None
    return _resultado(res, melhor)
