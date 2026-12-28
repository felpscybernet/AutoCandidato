"""Celular: Escrever um bom chamado. A lista das 10 situações de suporte (com a sua melhor nota); a situação escolhida, com o relato, os 5 campos para escrever o
chamado, o tipo e a prioridade (as escolhas voltam nos botões); e, ao conferir, na mesma tela, a nota, a conta dela, um ✔ ou ✘ com dica em cada item e o
chamado-modelo. A conferência é do módulo redacao_chamado, a mesma da janela do PC. O celular não guarda nada, e o PC guarda só a melhor nota: o texto vai
e volta nos campos da tela."""
import modules.celular_telas as t
import modules.redacao_chamado as rc

ID = "chamado"
TITULO = "🎫 Escrever um bom chamado"
RESUMO = "Escolha uma situação de suporte, escreva o chamado e veja a nota, um ✔ ou ✘ com dica em cada item e um chamado-modelo para comparar."
INTRO = ("Escolha uma situação, escreva o chamado nos 5 campos, escolha o tipo e a prioridade e toque em Conferir. A conferência é feita no PC, sem IA e sem "
         "internet: o app dá uma nota de 0 a 100, mostra a conta e um chamado-modelo. Só a sua melhor nota de cada situação fica guardada; o texto não.")
ROTULOS_DOS_CAMPOS = {"titulo": "Título (o quê, onde ou quem e o que acontece)", "descricao": "Descrição do problema", "tentado": "O que já foi tentado",
                      "impacto": "Impacto e urgência", "proximo": "Próximo passo"}
LINHAS_DOS_CAMPOS = {"titulo": 1, "descricao": 5, "tentado": 3, "impacto": 3, "proximo": 3}


def _lista():
    p = rc.progresso()
    itens = []
    for s in rc.SITUACOES:
        nota = rc.melhor_nota(s.id)
        itens.append(t.opcao(s.titulo, "situacao", "Ainda não feita" if nota is None else f"Melhor nota: {nota} de 100", s=s.id))
    return t.tela(TITULO, t.texto(INTRO), t.texto(f"{p['feitas']} de {p['total']} situações com nota; {p['boas']} com nota {rc.BOA} ou mais."), t.opcoes(*itens),
                  t.botao("📚 Como classificar: Incidente, Requisição e Problema", "guia"), t.copiar("📋 Copiar modelo em branco", rc.MODELO_EM_BRANCO),
                  t.texto(rc.AVISO))


def _guia():
    blocos = [t.botao("← Situações", "abrir")]
    for nome, texto in rc.GUIA:
        blocos += [t.secao(nome), t.texto(texto)]
    blocos += [t.secao("Tabela impacto × urgência = prioridade"), t.tabela(rc.CABECALHO_DA_MATRIZ, rc.linhas_da_matriz()), t.texto(rc.AVISO)]
    return t.tela(TITULO, *blocos)


def _resultado(r, melhor):
    blocos = [t.secao(f"Nota {r.nota} de 100"), t.texto(f"{rc.veredito(r.nota)}\n{r.conta}"),
              t.texto(f"Sua melhor nota nesta situação: {melhor} de 100." if melhor is not None else "Não consegui guardar a nota agora (o banco do PC está ocupado).")]
    blocos += [t.aviso(rc.linha_do_item(i), i.ok) for i in r.itens]
    blocos += [t.secao("O chamado-modelo"), t.texto(rc.texto_do_modelo(r.situacao.id)), t.copiar("📋 Copiar o chamado-modelo", rc.texto_do_modelo(r.situacao.id)),
               t.copiar("📋 Copiar modelo em branco", rc.MODELO_EM_BRANCO)]
    return blocos


def _situacao(situacao_id, valores, tipo="", prioridade="", resultado=None, aviso=None, manter=False):
    """A tela da situação. `valores` são os 5 textos (voltam nos campos); `resultado` é (conferência, melhor nota); `manter` deixa a página na altura em que você tocou."""
    s = rc.situacao(situacao_id)
    blocos = [t.botao("← Situações", "abrir"), t.secao(s.titulo), t.secao("O que a pessoa disse"), t.texto(s.usuario),
              t.secao("O que a equipe técnica viu e já fez"), t.texto("\n".join("• " + fato for fato in s.viu)), t.secao("Escreva o chamado")]
    blocos += [t.campo(chave, ROTULOS_DOS_CAMPOS[chave], valores[chave], linhas=LINHAS_DOS_CAMPOS[chave]) for chave in rc.CAMPOS]
    bolinha = lambda x, atual: ("● " if x == atual else "○ ") + x
    blocos += [t.secao("Tipo"), t.opcoes(*[t.opcao(bolinha(x, tipo), "escolher", s=s.id, ti=x, pr=prioridade) for x in rc.TIPOS], em_linha=True),
               t.secao("Prioridade"), t.opcoes(*[t.opcao(bolinha(x, prioridade), "escolher", s=s.id, ti=tipo, pr=x) for x in rc.PRIORIDADES], em_linha=True),
               t.opcoes(t.opcao("✔ Conferir", "conferir", s=s.id, ti=tipo, pr=prioridade), t.opcao("🗑 Limpar", "situacao", s=s.id), em_linha=True)]
    if aviso:
        blocos.append(aviso)  # Logo abaixo dos botões: a tela é comprida e o aviso lá em cima ficaria fora da vista
    if resultado:
        blocos += _resultado(*resultado)
    return t.tela(TITULO, *blocos, manter=bool(manter or aviso or resultado))


def _escolha(valor, validos):
    """O tipo ou a prioridade que voltou no botão: um dos válidos ou vazio (ainda não escolhido); qualquer outra coisa é ValueError."""
    if valor in ("", None):
        return ""
    if valor not in validos:
        raise ValueError("tipo ou prioridade inválidos")
    return valor


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "guia":
        return _guia()
    if acao not in ("situacao", "escolher", "conferir"):
        return _lista()
    s = rc.situacao(dados.get("s"))  # Situação que não existe: ValueError
    if acao == "situacao":
        return _situacao(s.id, {chave: "" for chave in rc.CAMPOS})
    valores = {chave: campos[chave] if isinstance(campos.get(chave), str) else "" for chave in rc.CAMPOS}
    tipo, prioridade = _escolha(dados.get("ti"), rc.TIPOS), _escolha(dados.get("pr"), rc.PRIORIDADES)
    if acao == "escolher":
        return _situacao(s.id, valores, tipo, prioridade, manter=True)
    try:
        r = rc.conferir(s.id, valores, tipo, prioridade)
    except rc.ErroChamado as erro:  # Nada escrito: a mesma tela, com o aviso em vermelho
        return _situacao(s.id, valores, tipo, prioridade, aviso=t.aviso(str(erro), False))
    try:
        melhor = rc.registrar(s.id, r.nota)
    except Exception:  # Banco ocupado: o resultado aparece mesmo assim, só a nota não fica guardada
        melhor = None
    return _situacao(s.id, valores, tipo, prioridade, resultado=(r, melhor))
