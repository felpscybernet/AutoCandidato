"""Celular: Salário líquido. Digite o salário bruto de uma oferta CLT e veja o INSS, o imposto de renda e o líquido estimado, com ou sem vale-transporte. As
tabelas e o aviso são os da calculadora de salário do PC (modules.salario_liquido); nada do que você digita é guardado."""
import re

import modules.celular_telas as t
import modules.salario_liquido as sl

ID = "salario"
TITULO = "🧾 Salário líquido"
RESUMO = "Digite o salário bruto de uma oferta CLT e veja o INSS, o imposto de renda e o líquido estimado, com ou sem vale-transporte."
MAX_VALOR = 1_000_000


class _Digitacao(ValueError):
    """O que foi digitado não dá para entender; a mensagem já vem em português simples."""


def _reais(texto, nome, obrigatorio=True):
    """Um valor em reais escrito do jeito brasileiro (4500, 4.500 ou 4.500,00; com ou sem R$)."""
    if "-" in str(texto or ""):
        raise _Digitacao(f"O valor de {nome} não pode ser negativo.")
    limpo = re.sub(r"[^\d,.]", "", str(texto or ""))
    if not limpo:
        if str(texto or "").strip():
            raise _Digitacao(f"Não entendi “{str(texto)[:30]}”: escreva só o valor, por exemplo 4500 ou 4.500,00.")
        if obrigatorio:
            raise _Digitacao(f"Escreva {nome}.")
        return 0.0
    if "," in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", limpo):
        limpo = limpo.replace(".", "")
    try:
        valor = float(limpo)
    except ValueError:
        raise _Digitacao(f"Não entendi “{str(texto)[:30]}”: escreva só o valor, por exemplo 4500 ou 4.500,00.") from None
    if not 0 <= valor <= MAX_VALOR or (obrigatorio and valor == 0):
        raise _Digitacao(f"O valor de {nome} precisa estar entre 0 e {MAX_VALOR:,}.".replace(",", "."))
    return valor


def _tela(bruto="", dependentes="0", transporte="", resultado=None, aviso=None):
    blocos = [aviso] if aviso else []
    blocos += [t.texto("Para uma oferta CLT. PJ e MEI dependem do regime de impostos: use o Comparador CLT × PJ no PC."),
               t.campo("bruto", "Salário bruto (R$)", bruto), t.campo("dependentes", "Dependentes (para o imposto de renda)", dependentes),
               t.campo("transporte", "Quanto você gasta por mês com transporte (opcional)", transporte),
               t.opcoes(t.opcao("🧾 Calcular", "calcular"), t.opcao("🚌 Com vale-transporte", "com_vt"), em_linha=True)]
    if resultado:
        linhas = [("Salário bruto", sl.reais(resultado["bruto"])), ("INSS", sl.reais(resultado["inss"])), ("Imposto de renda", sl.reais(resultado["ir"]))]
        if resultado["vale_transporte"]:
            linhas.append(("Vale-transporte (6%)", sl.reais(resultado["vale_transporte"])))
        linhas.append(("Líquido estimado", sl.reais(resultado["liquido"])))
        if resultado["transporte_por_sua_conta"]:
            linhas.append(("Sobra depois do transporte", sl.reais(resultado["efetivo"])))
        blocos += [t.tabela(("O quê", "Valor"), linhas), t.texto(sl.AVISO)]
    return t.tela(TITULO, *blocos, manter=bool(resultado or aviso))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    bruto, dependentes, transporte = (campos.get(n, "") for n in ("bruto", "dependentes", "transporte"))
    if acao not in ("calcular", "com_vt"):
        return _tela()
    try:
        valor = _reais(bruto, "o salário bruto")
        filhos = int(dependentes) if dependentes.strip().isdigit() and int(dependentes) <= 20 else (0 if not dependentes.strip() else None)
        if filhos is None:
            raise _Digitacao("Dependentes é um número de 0 a 20.")
        gasto = _reais(transporte, "o gasto com transporte", obrigatorio=False)
    except _Digitacao as erro:
        return _tela(bruto, dependentes, transporte, aviso=t.aviso(str(erro), False))
    return _tela(bruto, dependentes, transporte, sl.estimar(valor, sl.CLT, vale_transporte=acao == "com_vt", custo_transporte=gasto, dependentes=filhos))
