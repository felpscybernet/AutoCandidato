"""Celular: Calculadoras de infraestrutura. A lista das 6 calculadoras (tempo de transferência, RAID, janela de backup, disponibilidade e SLA, nobreak e conversor
de unidades); cada uma abre os campos, calcula e mostra o resultado com a conta passo a passo, a frase para dizer na entrevista e as premissas, com botões para
copiar. A conta é a mesma da janela do PC (calculadoras_infra). Nada fica guardado, nem no celular nem no PC: as escolhas dos menus vão e voltam nos botões e o
que você escreve vai e volta com cada toque."""
import modules.calculadoras_infra as infra
import modules.celular_telas as t

ID = "infra"
TITULO = "💽 Calculadoras de infraestrutura"
RESUMO = ("Contas de infraestrutura para o dia a dia e a entrevista: tempo de cópia num link, capacidade de RAID, janela de backup, disponibilidade (SLA), "
          "autonomia de nobreak e conversor de unidades, cada uma com a conta e a frase para dizer.")
AJUDA = ("Escolha uma calculadora. Os números que já vêm nos campos são um exemplo: troque pelos seus. Pode escrever 1.500,5 ou 1500.5. As contas são aproximadas: "
         "leia as premissas no fim do resultado. Nada do que você escreve é guardado.")
LARGURA_DA_OPCAO = 14  # Opções com nome até este tamanho ficam lado a lado (3 por linha); as mais compridas, uma embaixo da outra


def _estado(dados):
    """A calculadora e as escolhas dos menus, que vão e voltam nos botões. Vêm do celular: um valor que não existe é ValueError."""
    calc = infra.calculadora(dados.get("c"))
    escolhas = dados.get("o", {})
    menus = {c.nome: c for c in calc.campos if c.opcoes}
    if not isinstance(escolhas, dict) or not set(escolhas) <= set(menus) or not all(isinstance(v, str) and v in menus[k].opcoes for k, v in escolhas.items()):
        raise ValueError("escolha inválida")
    return calc, {nome: escolhas.get(nome, c.padrao) for nome, c in menus.items()}


def _prontos(calc, dados):
    """Os valores que um botão de sugestão põe num campo (as porcentagens de SLA): só os que a calculadora oferece."""
    prontos = dados.get("v", {})
    oferecidos = {c.nome: c.sugestoes for c in calc.campos if c.sugestoes}
    if not isinstance(prontos, dict) or not all(k in oferecidos and isinstance(v, str) and v in oferecidos[k] for k, v in prontos.items()):
        raise ValueError("valor pronto inválido")
    return prontos


def _valores(calc, campos, prontos):
    """O texto de cada campo: o botão de sugestão, senão o que foi escrito, senão o exemplo."""
    return {c.nome: prontos.get(c.nome, campos.get(c.nome, c.padrao)) for c in calc.campos if not c.opcoes}


def _resultado(r):
    conta = "\n".join(f"{i}) {passo}" for i, passo in enumerate(r.conta, 1))
    return [t.secao("Resultado"), t.tabela(("O quê", "Valor"), r.linhas), t.secao("A conta"), t.texto(conta), t.secao("Como dizer na entrevista"),
            t.texto(f"“{r.entrevista}”"), t.copiar("📋 Copiar a frase", r.entrevista), *[t.texto(f"⚠ {aviso}") for aviso in r.lembretes],
            t.secao("Premissas"), t.texto(r.premissas), t.copiar("📋 Copiar tudo", infra.texto_do_resultado(r))]


def _formulario(calc, escolhas, valores, aviso=None, resultado=None, manter=False):
    """Os campos da calculadora, o Calcular e, embaixo, o aviso de erro ou o resultado (os campos ficam na tela com o que foi escrito)."""
    blocos = [t.botao("← Calculadoras", "abrir"), t.secao(calc.titulo), t.texto(calc.resumo)]
    for c in infra.visiveis(calc, escolhas):
        if c.opcoes:  # Menu sem rótulo é a unidade do campo de cima: os botões ficam logo embaixo dele
            blocos += [t.secao(c.rotulo)] if c.rotulo else []
            blocos.append(t.opcoes(*[t.opcao(("✔ " if o == escolhas[c.nome] else "") + o, "opcao", c=calc.id, o={**escolhas, c.nome: o}) for o in c.opcoes],
                                   em_linha=max(len(o) for o in c.opcoes) <= LARGURA_DA_OPCAO))
        else:
            blocos.append(t.campo(c.nome, c.rotulo, valores[c.nome]))
            if c.sugestoes:  # Um toque põe a porcentagem no campo e já calcula
                blocos.append(t.opcoes(*[t.opcao(f"{p}%", "calcular", c=calc.id, o=escolhas, v={c.nome: p}) for p in c.sugestoes], em_linha=True))
    blocos += [t.botao("🧮 Calcular", "calcular", c=calc.id, o=escolhas), aviso, *(_resultado(resultado) if resultado else []), t.botao("← Calculadoras", "abrir")]
    return t.tela(TITULO, *blocos, manter=manter)


def abrir():
    return t.tela(TITULO, t.texto(AJUDA), t.opcoes(*[t.opcao(c.titulo, "calc", c.resumo, c=c.id) for c in infra.CALCULADORAS]))


def agir(acao, dados, campos):
    if acao not in ("calc", "opcao", "calcular"):
        return abrir()
    calc, escolhas = _estado(dados)
    if acao == "calc":
        return _formulario(calc, escolhas, _valores(calc, {}, {}))
    valores = _valores(calc, campos, _prontos(calc, dados) if acao == "calcular" else {})
    if acao == "opcao":  # Trocou uma unidade ou um modo: a mesma tela, com o que você escreveu
        return _formulario(calc, escolhas, valores, manter=True)
    try:
        resultado = infra.calcular(calc.id, {**escolhas, **valores})
    except infra.ErroInfra as erro:  # Erro de digitação: a mesma tela, com o aviso em vermelho e o que você escreveu
        return _formulario(calc, escolhas, valores, aviso=t.aviso(str(erro), False), manter=True)
    return _formulario(calc, escolhas, valores, resultado=resultado, manter=True)
