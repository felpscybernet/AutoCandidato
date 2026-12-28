"""Celular: Comparador CLT × PJ. Escreva o salário bruto do CLT para ver quanto cobrar como PJ para valer o mesmo, a nota do PJ para ver o CLT
equivalente, ou os dois; as premissas (imposto, contador, meses pagos e gastos do PJ) ficam nos campos e no resultado. A conta é a mesma da janela
do PC (clt_pj). Nada do que você escreve é guardado: o celular manda os campos a cada toque e o PC só usa na hora."""
import modules.celular_telas as t
import modules.clt_pj as cp

ID = "clt_pj"
TITULO = "⚖ Comparador CLT × PJ"
RESUMO = "Recebeu uma oferta de vaga? Veja quanto cobrar como PJ para valer o mesmo que o CLT, ou o CLT equivalente a uma nota PJ, com as premissas à vista."
PREMISSAS = ("imposto", "contador", "meses", "gastos")
CAMPOS = ("bruto", "nota", "beneficios", "plr") + PREMISSAS


def _premissas(p):
    return {nome: cp.formatar_campo(valor) for nome, valor in zip(PREMISSAS, p)}


def _tela(valores, resultados=None, aviso=None):
    """Os campos com `valores` (o que foi escrito) e, se houver, os resultados embaixo. O aviso de estimativa aparece sempre, no fim."""
    def campo(nome, rotulo):
        return t.campo(nome, rotulo, valores.get(nome, ""))

    blocos = [aviso] if aviso else []
    blocos += [t.texto("Escreva o CLT, o PJ ou os dois e toque em Calcular. Valores em reais, como 5.000,00."),
               t.secao("Oferta CLT"), campo("bruto", "Salário bruto por mês"), campo("beneficios", "Benefícios por mês (VR/VA, plano de saúde, outros)"),
               campo("plr", "PLR ou bônus por ano"),
               t.secao("Oferta PJ"), campo("nota", "Nota por mês"),
               t.secao("Premissas (pode mudar)"), campo("imposto", "Imposto do PJ, % das notas (Simples Nacional: confirme com um contador)"),
               campo("contador", "Contador por mês"), campo("meses", "Meses pagos por ano (o PJ não recebe nas férias: o padrão é 11)"),
               campo("gastos", "Benefícios do seu bolso no PJ, por mês (só o que o CLT não cobre; o que a empresa paga já está no CLT)"),
               t.opcoes(t.opcao("🧮 Calcular", "calcular"), t.opcao("↺ Limpar tudo", "abrir"), em_linha=True)]
    for r in resultados or ():
        blocos += [t.secao(cp.titulo(r)), t.aviso(cp.frase(r))]
        blocos += [t.tabela((nome, "Valor"), linhas) for nome, linhas in cp.grupos(r)]
    if resultados:
        blocos += [t.secao("Premissas usadas"), t.tabela(("Premissa", "Valor"), cp.linhas_das_premissas(resultados[0].premissas)),
                   t.copiar("📋 Copiar o resultado", cp.texto_do_resultado(resultados))]
    blocos.append(t.texto(cp.AVISO))
    return t.tela(TITULO, *blocos, manter=bool(resultados or aviso))


def abrir():
    return _tela(_premissas(cp.premissas_salvas()))


def agir(acao, dados, campos):
    if acao == "calcular":
        digitado = {nome: campos.get(nome, "") for nome in CAMPOS}
        try:
            resultados = cp.comparar(**digitado)
        except cp.ErroComparador as erro:  # Erro de digitação: a mesma tela, com o aviso em vermelho e o que você escreveu
            return _tela(digitado, aviso=t.aviso(str(erro), False))
        return _tela({**digitado, **_premissas(resultados[0].premissas)}, resultados)  # Os campos vazios das premissas mostram o que foi usado
    return abrir()
