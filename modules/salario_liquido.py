"""Salário líquido estimado, com as tabelas de 2026. É uma estimativa, não é contabilidade: plano de saúde, pensão, faltas, adiantamento e
outros descontos mudam o valor, e as tabelas mudam todo ano.
- CLT (e temporário e jovem aprendiz): INSS progressivo; IR pela tabela mensal sobre o salário menos o INSS (ou menos o desconto
  simplificado de R$ 607,20, se for maior), com a redução da Lei 15.270/2025 calculada sobre o salário bruto (zera o IR até R$ 5.000 e some
  em R$ 7.350); vale-transporte desconta até 6% do salário, nunca mais que o custo da passagem.
- Estágio: bolsa sem INSS; o IR segue a mesma tabela (até R$ 5.000 fica zero).
- PJ e MEI dependem do regime de impostos: o app não estima e diz que está incompleto.
Conferido em 05/11/2026 na página de tabelas de 2026 da Receita Federal e nas tabelas do INSS de 2026."""
import re
from decimal import Decimal, ROUND_HALF_UP

from .utils import remover_acentos

ANO_DAS_TABELAS = 2026
INSS = ((1621.00, 0.075), (2902.84, 0.09), (4354.27, 0.12), (8475.55, 0.14))  # (até, alíquota da parte do salário nesta faixa)
IR = ((2428.80, 0.0, 0.0), (2826.65, 0.075, 182.16), (3751.05, 0.15, 394.16), (4664.68, 0.225, 675.49), (float("inf"), 0.275, 908.73))
DEPENDENTE, DESCONTO_SIMPLIFICADO = 189.59, 607.20
ISENTO_ATE, REDUCAO_ATE, REDUCAO_FIXA, REDUCAO_FATOR = 5000.00, 7350.00, 978.62, 0.133145
VALE_TRANSPORTE = 0.06
CLT, ESTAGIO, PJ = "CLT", "Estágio", "PJ"
AVISO = f"Estimativa com as tabelas de {ANO_DAS_TABELAS} (INSS, IR e vale-transporte). Não é contabilidade: outros descontos mudam o valor."


def tipo_de_contrato(texto):
    """'CLT', 'Estágio', 'PJ' ou '' (não diz). Temporário e jovem aprendiz são CLT para o desconto."""
    base = remover_acentos(texto or "").lower()
    if re.search(r"\bestagi", base):
        return ESTAGIO
    if re.search(r"\b(?:pj|pessoa juridica|mei|autonomo|freela\w*|prestador de servico)\b", base):
        return PJ
    if re.search(r"\b(?:clt|carteira assinada|registro em carteira|efetiv\w*|temporari\w*|jovem aprendiz|aprendiz)\b", base):
        return CLT
    return ""

def _d(valor):
    return Decimal(str(valor))

def _centavos(valor):
    """Arredonda como a folha de pagamento: meio centavo para cima (R$ 121,575 vira R$ 121,58)."""
    return float(valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

def inss(bruto):
    """Desconto do INSS do empregado: cada alíquota só vale para a parte do salário dentro da faixa, até o teto."""
    total, inicio, bruto = Decimal(0), Decimal(0), _d(bruto)
    for teto, aliquota in INSS:
        if bruto <= inicio:
            break
        total += (min(bruto, _d(teto)) - inicio) * _d(aliquota)
        inicio = _d(teto)
    return _centavos(total)

def imposto_de_renda(bruto, desconto_inss, dependentes=0):
    """IR retido no mês, com a redução de 2026."""
    if bruto <= ISENTO_ATE:
        return 0.0
    bruto = _d(bruto)
    base = bruto - max(_d(desconto_inss) + _d(DEPENDENTE) * dependentes, _d(DESCONTO_SIMPLIFICADO))
    aliquota, deducao = next((_d(a), _d(d)) for teto, a, d in IR if base <= _d(teto))
    imposto = max(Decimal(0), base * aliquota - deducao)
    if bruto <= _d(REDUCAO_ATE):
        imposto = max(Decimal(0), imposto - (_d(REDUCAO_FIXA) - _d(REDUCAO_FATOR) * bruto))
    return _centavos(imposto)

def estimar(bruto, contrato=CLT, vale_transporte=False, custo_transporte=0.0, dependentes=0):
    """{'bruto', 'inss', 'ir', 'vale_transporte', 'liquido', 'transporte_por_sua_conta', 'efetivo'} ou {'incompleto': motivo}.
    'efetivo' é o que sobra depois de pagar o transporte: com vale-transporte, a passagem já vem paga."""
    if not bruto or bruto <= 0:
        return {"incompleto": "sem salário informado"}
    contrato = contrato or CLT  # Anúncio que não diz o contrato quase sempre é CLT; a tela mostra que é suposição
    if contrato == PJ:
        return {"incompleto": "PJ e MEI dependem do regime de impostos: pergunte o valor líquido ou consulte um contador"}
    desconto_inss = 0.0 if contrato == ESTAGIO else inss(bruto)
    ir = imposto_de_renda(bruto, desconto_inss, dependentes)
    custo = max(0.0, float(custo_transporte or 0))
    desconto_vt = round(min(VALE_TRANSPORTE * bruto, custo) if custo else VALE_TRANSPORTE * bruto, 2) if vale_transporte and contrato == CLT else 0.0
    liquido = round(bruto - desconto_inss - ir - desconto_vt, 2)
    por_sua_conta = 0.0 if vale_transporte else round(custo, 2)
    return {"bruto": round(bruto, 2), "inss": desconto_inss, "ir": ir, "vale_transporte": desconto_vt, "liquido": liquido,
            "transporte_por_sua_conta": por_sua_conta, "efetivo": round(liquido - por_sua_conta, 2), "contrato": contrato}

def tem_vale_transporte(beneficios):
    """Os benefícios (lista ou texto) incluem vale-transporte?"""
    texto = remover_acentos(", ".join(beneficios) if isinstance(beneficios, (list, tuple)) else (beneficios or "")).lower()
    return bool(re.search(r"\bvale[- ]?transporte\b|\bvt\b|\bauxilio[- ]?transporte\b", texto))

def reais(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def resumo(estimativa):
    """Uma linha para as telas: 'Líquido ~R$ 1.661,46 (INSS R$ 138,54; IR R$ 0,00; VT R$ 0,00)'."""
    if "incompleto" in estimativa:
        return f"Líquido: não estimado ({estimativa['incompleto']})"
    partes = [f"INSS {reais(estimativa['inss'])}", f"IR {reais(estimativa['ir'])}"]
    if estimativa["vale_transporte"]:
        partes.append(f"VT {reais(estimativa['vale_transporte'])}")
    texto = f"Líquido ~{reais(estimativa['liquido'])} ({'; '.join(partes)})"
    if estimativa["transporte_por_sua_conta"]:
        texto += f"; sobra ~{reais(estimativa['efetivo'])} depois de {reais(estimativa['transporte_por_sua_conta'])} de transporte"
    return texto
