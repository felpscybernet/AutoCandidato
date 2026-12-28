"""Celular: Pretensão e contraproposta. Escolha o cargo e o regime, escreva a faixa que você viu (ou use a da Faixa salarial do app), o piso e a proposta,
marque o que a proposta já tem e veja a faixa para dizer, a comparação, a contraproposta, a conta passo a passo e os textos prontos para copiar. A conta é a
mesma da janela do PC (pretensao_salarial). O celular não guarda nada: o cargo, o regime e as caixinhas vão e voltam nos botões; só os últimos campos
digitados ficam no banco do PC, como na janela (o salário atual nunca)."""
import modules.celular_telas as t
import modules.pretensao_salarial as ps

ID = "pretensao"
TITULO = "🏷 Pretensão e contraproposta"
RESUMO = ("Monte a resposta para “qual a sua pretensão salarial?” e a contraproposta de uma oferta abaixo do esperado, com a conta à vista e textos "
          "prontos para copiar.")
CAMPOS = ("minimo", "mediana", "maximo", "piso", "atual", "proposta")
AJUDA = ("Escreva os valores em reais por mês (ex.: 3.500). Piso é o menos que você aceita: ele e o salário atual não vão para nenhum texto pronto. "
         "O app só usa os números que você escrever ou os da Faixa salarial dele; sem eles, não inventa nada.")


def _estado(dados):
    """Cargo, regime e caixinhas que vão e voltam nos botões. Vêm do celular: um valor que não existe é ValueError."""
    cargo, regime, marcados = dados.get("c", ""), dados.get("r", ps.CLT), dados.get("b", [])
    if cargo not in ("", *(c.id for c in ps.CARGOS)) or regime not in ps.REGIMES:
        raise ValueError("cargo ou regime inválido")
    if not isinstance(marcados, list) or not all(isinstance(i, str) for i in marcados) or not set(marcados) <= {b.id for b in ps.BENEFICIOS}:
        raise ValueError("benefícios inválidos")
    return {"c": cargo, "r": regime, "b": [b.id for b in ps.BENEFICIOS if b.id in marcados]}


def _formulario(estado, valores, aviso_faixa=None, aviso_calcular=None, manter=False):
    """Os campos. Os avisos ficam junto do botão que o usuário acabou de tocar, que é onde a página continua depois de desenhar a tela."""
    def campo(nome, rotulo):
        return t.campo(nome, rotulo, valores.get(nome, ""))

    cargos = t.opcoes(*[t.opcao(("✔ " if c.id == estado["c"] else "") + c.nome, "cargo", **{**estado, "c": c.id}) for c in ps.CARGOS])
    regimes = t.opcoes(*[t.opcao(("✔ " if r == estado["r"] else "") + r, "regime", **{**estado, "r": r}) for r in ps.REGIMES], em_linha=True)
    return t.tela(TITULO, t.texto(AJUDA), t.secao("Cargo"), cargos, t.secao("Regime"), regimes,
                  t.secao("A faixa que você viu (R$ por mês)"), campo("minimo", "Mínimo"), campo("mediana", "Mediana (o valor do meio)"), campo("maximo", "Máximo"),
                  t.botao("📊 Usar a faixa do app", "faixa_app", **estado), aviso_faixa,
                  t.secao("Seus números (R$ por mês)"), campo("piso", "Piso (o menos que você aceita)"),
                  campo("atual", "Salário atual (opcional; não fica guardado)"), campo("proposta", "Proposta recebida (se já veio)"),
                  t.secao("O que a proposta já tem"), *[t.marca(b.nome, b.id in estado["b"], "marcar", id=b.id, **estado) for b in ps.BENEFICIOS],
                  aviso_calcular, t.botao("🧮 Calcular", "calcular", **estado), manter=manter)


def _resultado(r):
    conta = ps.texto_da_conta(r, com_faixa=False)
    blocos = [t.botao("← Mudar os números", "abrir"), t.aviso(ps.frase_da_faixa(r), r.faixa is not None)]
    blocos += [t.secao("A conta"), t.texto(conta)] if conta else []
    blocos += [t.secao("O que negociar além do salário"), t.texto(ps.texto_do_que_negociar(r)), t.secao("Textos prontos")]
    for x in r.textos:  # O texto vai num campo: dá para completar o [preencha: ...] aqui mesmo e o Copiar leva o que estiver escrito
        nome = f"texto_{x.id}"
        blocos += [t.secao(x.titulo), t.texto(x.quando), t.campo(nome, x.titulo, x.corpo, linhas=min(12, 2 + len(x.corpo) // 45)),
                   t.copiar("📋 Copiar este texto", campo=nome)]
    return t.tela(TITULO, *blocos, t.botao("← Mudar os números", "abrir"))


def abrir():
    salvos = ps.campos_salvos()
    return _formulario({"c": salvos["cargo"], "r": salvos["regime"], "b": salvos["beneficios"]}, salvos)


def agir(acao, dados, campos):
    if acao not in ("cargo", "regime", "marcar", "faixa_app", "calcular"):
        return abrir()
    estado = _estado(dados)
    valores = {nome: campos.get(nome, "") for nome in CAMPOS}
    if acao == "marcar":
        if not isinstance(dados.get("id"), str) or dados["id"] not in {b.id for b in ps.BENEFICIOS} or not isinstance(dados.get("marcada"), bool):
            raise ValueError("caixinha inválida")
        marcados = set(estado["b"]) - {dados["id"]} | ({dados["id"]} if dados["marcada"] else set())
        return _formulario({**estado, "b": [b.id for b in ps.BENEFICIOS if b.id in marcados]}, valores, manter=True)
    if acao == "faixa_app":
        try:
            achados, mensagem = ps.faixa_do_app(estado["c"])
        except ps.ErroPretensao as erro:
            return _formulario(estado, valores, aviso_faixa=t.aviso(str(erro), False), manter=True)
        valores.update({nome: str(valor) for nome, valor in (achados or {}).items()})  # Sem anúncios suficientes: os campos ficam como estavam
        return _formulario(estado, valores, aviso_faixa=t.aviso(mensagem, achados is not None), manter=True)
    if acao == "calcular":
        try:
            resultado = ps.calcular(cargo=estado["c"], regime=estado["r"], beneficios=estado["b"], **valores)
        except ps.ErroPretensao as erro:  # Erro de digitação: a mesma tela, com o aviso em vermelho e o que você escreveu
            return _formulario(estado, valores, aviso_calcular=t.aviso(str(erro), False), manter=True)
        ps.salvar_campos({"cargo": estado["c"], "regime": estado["r"], "beneficios": estado["b"], **valores})
        return _resultado(resultado)
    return _formulario(estado, valores, manter=True)  # Cargo e regime: a mesma tela com a escolha nova
