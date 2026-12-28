"""Comparador CLT × PJ, para quem recebeu uma oferta de vaga de TI e precisa saber se o valor compensa. Duas contas: (1) tenho uma oferta CLT:
quanto preciso cobrar como PJ para ficar igual?; (2) tenho uma oferta PJ: qual CLT equivale a ela? O CLT vale o que cai na sua conta (12 salários,
13º e 1/3 de férias já sem INSS e IR, pelas tabelas de salario_liquido) mais o PLR, o FGTS e os benefícios; o PJ vale as notas do ano menos o
imposto, o contador e os gastos que só o PJ tem. Tudo o que não vem de salario_liquido é premissa editável, mostrada na tela. Só a biblioteca
padrão, sem IA e sem internet. Os valores digitados nunca são guardados: no banco do app (meta) ficam só as premissas genéricas (imposto,
contador e meses pagos)."""
import math
import re
from collections import namedtuple

import modules.candidaturas as cand_db
import modules.salario_liquido as liquido

PREFIXO = "clt_pj:"  # No banco do app (meta) ficam só 3 chaves: imposto, contador e meses
AVISO = "É uma estimativa; confirme com um contador. Não é aconselhamento fiscal."
FGTS = 0.08  # A regra da lei (8% do salário e do 13º), por isso não é premissa editável
MAXIMO, MAXIMO_IMPOSTO = 10_000_000.0, 50.0  # shortcut: no máximo R$ 10 milhões por valor e 50% de imposto (o Simples não passa de 33%), subir se alguém precisar
IDA, VOLTA = "clt_para_pj", "pj_para_clt"
ROTULOS = {"bruto": "Salário bruto do CLT", "nota": "Nota do PJ", "beneficios": "Benefícios do CLT", "plr": "PLR ou bônus", "imposto": "Imposto do PJ",
           "contador": "Contador", "meses": "Meses pagos por ano", "gastos": "Benefícios do seu bolso no PJ"}

Premissas = namedtuple("Premissas", "imposto contador meses gastos")  # imposto em % das notas; contador e gastos por mês; meses pagos por ano
PADRAO = Premissas(6.0, 200.0, 11.0, 0.0)
Clt = namedtuple("Clt", "mensal decimo terco plr cai fgts beneficios total retido")  # Tudo no ano; mensal, decimo e terco são líquidos
Pj = namedtuple("Pj", "notas imposto contador gastos sobra")
Resultado = namedtuple("Resultado", "direcao bruto nota beneficios plr clt pj premissas")
reais = liquido.reais  # O mesmo formato de dinheiro do resto do app

_MILHAR = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", re.ASCII)  # 5.000 ou 5.000,50 (ASCII: sem os dígitos de outras escritas)
_SIMPLES = re.compile(r"\d+(?:[.,]\d{1,2})?", re.ASCII)  # 5000 ou 5000,50 ou 5000.50


class ErroComparador(ValueError):
    """Valor que não dá para usar (negativo, texto, vazio...); a mensagem já vem em português simples."""


# --- Ler o que foi digitado ---
def _eco(texto):
    texto = str(texto)
    return texto if len(texto) <= 30 else texto[:30] + "…"


def _numero(valor):
    return reais(valor)[3:].removesuffix(",00")


def formatar_campo(valor):
    """6.0 -> '6' e 5000.5 -> '5000,5': o número como se escreve num campo (sem ponto de milhar)."""
    return f"{valor:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def ler_valor(texto, rotulo, padrao=None, minimo=0.0, maximo=MAXIMO):
    """O número de 'R$ 5.000,50', '5000' ou '5000,5' (ou um número pronto). Vazio vale `padrao` (sem padrão, é erro); negativo, letras, fora de
    [minimo, maximo] e o 5,000.50 do inglês (ambíguo) são recusados."""
    if texto is None or (isinstance(texto, str) and not texto.strip()):
        if padrao is None:
            raise ErroComparador(f"{rotulo}: escreva um valor.")
        return padrao
    if isinstance(texto, str):
        limpo = re.sub(r"\s+|R\$", "", texto)
        if limpo.startswith("-"):
            raise ErroComparador(f"{rotulo} não pode ser negativo (você escreveu “{_eco(texto)}”).")
        if _MILHAR.fullmatch(limpo):
            valor = float(limpo.replace(".", "").replace(",", "."))
        elif _SIMPLES.fullmatch(limpo):
            valor = float(limpo.replace(",", "."))
        else:
            raise ErroComparador(f"{rotulo}: escreva só números, como 5.000,00 (você escreveu “{_eco(texto)}”).")
    elif isinstance(texto, (int, float)) and not isinstance(texto, bool) and math.isfinite(texto):
        valor = float(texto)
    else:
        raise ErroComparador(f"{rotulo}: escreva só números, como 5.000,00.")
    if valor < 0:
        raise ErroComparador(f"{rotulo} não pode ser negativo.")
    if valor < minimo:
        raise ErroComparador(f"{rotulo}: o menor valor aceito é {_numero(minimo)}.")
    if valor > maximo:
        raise ErroComparador(f"{rotulo}: o maior valor aceito é {_numero(maximo)}; confira se não digitou a mais.")
    return valor


def ler_premissas(imposto="", contador="", meses="", gastos=""):
    """As premissas dos campos, conferidas; campo vazio vale o padrão (a tela mostra o que foi usado)."""
    return Premissas(ler_valor(imposto, ROTULOS["imposto"], PADRAO.imposto, maximo=MAXIMO_IMPOSTO), ler_valor(contador, ROTULOS["contador"], PADRAO.contador),
                     ler_valor(meses, ROTULOS["meses"], PADRAO.meses, minimo=1, maximo=12), ler_valor(gastos, ROTULOS["gastos"], PADRAO.gastos))


def premissas_salvas():
    """As premissas que ficaram no banco do app (imposto, contador e meses) ou as padrão. Os gastos do PJ não ficam: são pessoais."""
    try:
        return ler_premissas(*(cand_db.meta_obter(PREFIXO + chave, "") for chave in ("imposto", "contador", "meses")))
    except ErroComparador:  # Valor estragado no banco: volta ao padrão em vez de travar a janela
        return PADRAO


def salvar_premissas(premissas):
    for chave in ("imposto", "contador", "meses"):
        cand_db.meta_salvar(PREFIXO + chave, formatar_campo(getattr(premissas, chave)))


# --- As contas ---
def _liquido(pagamento):
    return liquido.estimar(pagamento)["liquido"] if pagamento > 0 else 0.0


def clt_do_ano(bruto, beneficios=0.0, plr=0.0):
    """O CLT em um ano. O 13º tem o valor do salário; as férias pagam o salário e mais 1/3 juntos, e o 1/3 líquido é o que passa do salário
    (INSS e IR do 13º e das férias pelas mesmas tabelas: é estimativa). FGTS: 8% de 12 salários e do 13º."""
    mensal = _liquido(bruto)
    terco = round(_liquido(bruto * 4 / 3) - mensal, 2)  # shortcut: 13º e férias usam a tabela mensal (a lei tributa o 13º à parte), refinar se alguém reclamar
    cai = round(13 * mensal + terco + plr, 2)
    fgts, beneficios_ano = round(FGTS * 13 * bruto, 2), round(12 * beneficios, 2)
    retido = round(13 * bruto + bruto / 3 - 13 * mensal - terco, 2)
    return Clt(mensal, mensal, terco, plr, cai, fgts, beneficios_ano, round(cai + fgts + beneficios_ano, 2), retido)


def pj_do_ano(nota, premissas):
    notas = round(nota * premissas.meses, 2)
    imposto = round(notas * premissas.imposto / 100, 2)
    contador, gastos = round(12 * premissas.contador, 2), round(12 * premissas.gastos, 2)
    return Pj(notas, imposto, contador, gastos, round(notas - imposto - contador - gastos, 2))


def _bruto_que_rende(total, beneficios, plr):
    """O salário bruto de um CLT que vale `total` por ano. O total só cresce com o salário, então vale a busca pela metade (bisecção)."""
    baixo, alto = 0.0, 1000.0
    while clt_do_ano(alto, beneficios, plr).total < total:
        baixo, alto = alto, alto * 2
    for _ in range(60):
        meio = (baixo + alto) / 2
        baixo, alto = (meio, alto) if clt_do_ano(meio, beneficios, plr).total < total else (baixo, meio)
    return round(alto, 2)


def clt_para_pj(bruto, beneficios=0.0, plr=0.0, premissas=PADRAO):
    """Tenho uma oferta CLT: a nota PJ por mês que rende o mesmo no ano."""
    bruto = ler_valor(bruto, ROTULOS["bruto"], minimo=0.01)
    beneficios, plr = ler_valor(beneficios, ROTULOS["beneficios"], 0.0), ler_valor(plr, ROTULOS["plr"], 0.0)
    clt = clt_do_ano(bruto, beneficios, plr)
    nota = round((clt.total + 12 * (premissas.contador + premissas.gastos)) / (premissas.meses * (1 - premissas.imposto / 100)), 2)
    return Resultado(IDA, bruto, nota, beneficios, plr, clt, pj_do_ano(nota, premissas), premissas)


def pj_para_clt(nota, beneficios=0.0, plr=0.0, premissas=PADRAO):
    """Tenho uma oferta PJ: o salário bruto CLT que rende o mesmo no ano (com os benefícios e o PLR que esse CLT teria)."""
    nota = ler_valor(nota, ROTULOS["nota"], minimo=0.01)
    beneficios, plr = ler_valor(beneficios, ROTULOS["beneficios"], 0.0), ler_valor(plr, ROTULOS["plr"], 0.0)
    pj = pj_do_ano(nota, premissas)
    fixo = round(12 * beneficios + plr, 2)  # O que o CLT paga mesmo com salário zero
    if pj.sobra <= 0:
        raise ErroComparador(f"Essa nota PJ não cobre nem o imposto, o contador e os gastos do PJ (sobraria {reais(pj.sobra)} por ano).")
    if pj.sobra <= fixo:
        raise ErroComparador(f"Depois do imposto, do contador e dos gastos, essa nota deixa {reais(pj.sobra)} por ano, e só os benefícios e o PLR do CLT "
                             f"já valem {reais(fixo)}: nenhum salário CLT ficaria igual. Confira a nota, os benefícios e o PLR.")
    bruto = _bruto_que_rende(pj.sobra, beneficios, plr)
    return Resultado(VOLTA, bruto, nota, beneficios, plr, clt_do_ano(bruto, beneficios, plr), pj, premissas)


def comparar(bruto="", nota="", beneficios="", plr="", imposto="", contador="", meses="", gastos=""):
    """O que a tela chama: lê os textos dos campos e devolve os resultados das direções preenchidas (CLT para PJ se veio o bruto, PJ para CLT se veio
    a nota, as duas se vieram os dois). Entrada que não dá para usar levanta ErroComparador."""
    tem_bruto, tem_nota = [x is not None and str(x).strip() != "" for x in (bruto, nota)]
    if not (tem_bruto or tem_nota):
        raise ErroComparador("Escreva o salário bruto do CLT, a nota do PJ ou os dois.")
    bruto = ler_valor(bruto, ROTULOS["bruto"], minimo=0.01) if tem_bruto else None  # Na ordem da tela: o primeiro erro é o do primeiro campo
    nota = ler_valor(nota, ROTULOS["nota"], minimo=0.01) if tem_nota else None
    beneficios, plr = ler_valor(beneficios, ROTULOS["beneficios"], 0.0), ler_valor(plr, ROTULOS["plr"], 0.0)
    premissas = ler_premissas(imposto, contador, meses, gastos)
    resultados = []
    if tem_bruto:
        resultados.append(clt_para_pj(bruto, beneficios, plr, premissas))
    if tem_nota:
        resultados.append(pj_para_clt(nota, beneficios, plr, premissas))
    return resultados


# --- Os textos das telas ---
def _percentual(valor):
    return f"{abs(valor):.1f}".replace(".", ",") + "%"


def _comparacao(nota, bruto):
    diferenca = (nota / bruto - 1) * 100
    return f"{_percentual(diferenca)} {'a mais' if diferenca >= 0 else 'a menos'} que o bruto"


def titulo(r):
    return f"Oferta CLT de {reais(r.bruto)} por mês" if r.direcao == IDA else f"Oferta PJ de {reais(r.nota)} por mês"


def frase(r):
    """O resultado em uma frase."""
    if r.direcao == IDA:
        return f"Para valer o mesmo que o CLT, a nota PJ precisa ser de {reais(r.nota)} por mês ({_comparacao(r.nota, r.bruto)})."
    return f"Essa nota PJ equivale a um CLT bruto de {reais(r.bruto)} por mês (a nota é {_comparacao(r.nota, r.bruto)})."


def grupos(r):
    """[(título, [(rótulo, valor em reais)])] de um resultado: o que cai na conta, o que não passa pela sua mão, o total do CLT e o PJ."""
    c, p, q = r.clt, r.pj, r.premissas
    return [("CLT por ano: o que cai na sua conta", [("Salário líquido de cada mês", reais(c.mensal)), ("13º líquido", reais(c.decimo)),
                                                     ("1/3 de férias líquido", reais(c.terco)), ("PLR ou bônus do ano", reais(c.plr)),
                                                     ("Soma do ano (12 salários + o resto)", reais(c.cai))]),
            ("CLT por ano: o que não passa pela sua mão", [("FGTS (8% de 12 salários + 13º)", reais(c.fgts)), ("Benefícios (12 meses)", reais(c.beneficios))]),
            ("CLT: total do ano", [("Total do CLT por ano", reais(c.total)), ("INSS e IR já descontados no ano", reais(c.retido))]),
            ("PJ por ano", [("Notas do ano (nota × meses pagos)", reais(p.notas)), (f"(−) Imposto ({formatar_campo(q.imposto)}% das notas)", reais(p.imposto)),
                            ("(−) Contador (12 meses)", reais(p.contador)), ("(−) Benefícios do seu bolso (12 meses)", reais(p.gastos)),
                            ("Sobra do PJ por ano", reais(p.sobra))])]


def linhas_das_premissas(p):
    """[(premissa, valor)]: tudo o que a conta supôs, para a tela mostrar sempre."""
    return [("Imposto do PJ", f"{formatar_campo(p.imposto)}% das notas (Simples Nacional: confirme com um contador)"),
            ("Contador", f"{reais(p.contador)} por mês"),
            ("Meses pagos por ano", f"{formatar_campo(p.meses)} (o padrão é 11, porque o PJ não recebe nas férias)"),
            ("Benefícios do seu bolso no PJ", f"{reais(p.gastos)} por mês (o que a empresa paga no CLT já está somado ao CLT)"),
            ("FGTS do CLT", "8% do salário e do 13º, como manda a lei"),
            ("Descontos do CLT", f"INSS e IR pelas tabelas de {liquido.ANO_DAS_TABELAS}, as mesmas do salário líquido do app, no salário, no 13º e nas férias; "
                                 "outros descontos em folha mudam o valor"),
            ("Fora da conta", "multa de 40% do FGTS, seguro-desemprego, aviso prévio e vale-transporte")]


def frases(resultados):
    return "\n".join(frase(r) for r in resultados)


def texto_do_resultado(resultados, com_frases=True):
    """O resultado todo em texto (é o que o botão Copiar leva): frases, contas de cada direção, premissas e o aviso."""
    partes = [frases(resultados)] if com_frases else []
    for r in resultados:
        partes.append(f"▶ {titulo(r)}")
        partes += [nome + "\n" + "\n".join(f"  {rotulo:<40}{valor:>16}" for rotulo, valor in linhas) for nome, linhas in grupos(r)]
    partes.append("Premissas usadas (pode mudar)\n" + "\n".join(f"  {rotulo}: {valor}" for rotulo, valor in linhas_das_premissas(resultados[0].premissas)))
    return "\n\n".join(partes + [AVISO])
