"""Pretensão salarial e contraproposta de TI: a resposta para "qual é a sua pretensão salarial?" e para a proposta que veio abaixo do esperado.
Com os números que você digita (ou os da Faixa salarial do app, tirados dos anúncios que ele já leu) o módulo monta a faixa para dizer (do mais
alto entre o seu piso e a mediana, até 15% acima, na centena), o número único para formulário, a comparação da proposta com a faixa e a
contraproposta (a proposta ou o piso, o que for maior, mais um degrau de 10%, sem passar do máximo que você viu), sempre com a conta passo a
passo. Os textos prontos só levam números que você deu ou que saíram dessas contas; o que só você sabe fica como [preencha: ...]. Sem piso nem
mediana o app não inventa número: pede o que falta. Sem IA e sem internet; no banco do app ficam só os últimos campos digitados."""
import json
from collections import namedtuple
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

import modules.candidaturas as cand_db
import modules.clt_pj as clt_pj
import modules.faixa_salarial as faixa_salarial
import modules.inteligencia_salarial as salarial

CHAVE_CAMPOS = "pretensao_salarial:campos"
CLT, PJ = "CLT", "PJ"
REGIMES = (CLT, PJ)
ABAIXO, DENTRO, ACIMA = "abaixo", "dentro", "acima"
MARGEM = 15  # % acima do ponto de partida, onde a faixa termina
DEGRAU, DEGRAU_MINIMO, DEGRAU_MAXIMO = 10, 8, 12  # % da contraproposta: o meio de 8% a 12%
MINIMO_REAIS, MAXIMO_REAIS = 500.0, 500_000.0  # shortcut: por mês; abaixo disso ou acima disso é quase sempre erro de digitação, ajustar se alguém precisar
MAX_CAMPO = 30  # Letras de cada campo guardado no banco

Cargo = namedtuple("Cargo", "id nome grupo")  # grupo: o da Faixa salarial do app que vale para o cargo
Beneficio = namedtuple("Beneficio", "id nome titulo dica")  # nome: a caixinha; titulo e dica: a linha de "o que negociar"
Faixa = namedtuple("Faixa", "de ate unico base")  # reais inteiros (base: de onde a faixa parte)
Comparacao = namedtuple("Comparacao", "posicao proposta dif pct")  # dif e pct em relação ao meio da faixa (negativos quando abaixo)
Contra = namedtuple("Contra", "proposta valor base degrau teto limitado sem_espaco aumento")
Texto = namedtuple("Texto", "id titulo quando corpo")
Resultado = namedtuple("Resultado", "cargo regime faixa comparacao contra faltam avisos passos negociar textos")


class ErroPretensao(ValueError):
    """Valor que não dá para usar (texto, zero, negativo, faixa de trás para frente...); a mensagem já vem em português simples."""


def _p(o_que):
    return f"[preencha: {o_que}]"


CARGOS = (Cargo("suporte_n1", "Suporte N1 (help desk)", faixa_salarial.SUPORTE), Cargo("suporte_n2", "Suporte N2", faixa_salarial.SUPORTE),
          Cargo("infra", "Infraestrutura e redes", faixa_salarial.INFRA), Cargo("dev", "Desenvolvimento", faixa_salarial.DEV),
          Cargo("dados", "Dados e BI", faixa_salarial.DADOS), Cargo("seguranca", "Segurança júnior", faixa_salarial.SEGURANCA),
          Cargo("outro", "Outro cargo de TI", faixa_salarial.OUTROS))
BENEFICIOS = (
    Beneficio("vr_va", "VR ou VA", "VR ou VA (vale-refeição ou alimentação)", "Pergunte o valor por dia e se ele vale também nos dias de home office."),
    Beneficio("saude", "Plano de saúde", "Plano de saúde",
              "Pergunte se há plano (e odontológico), desde quando vale, se inclui dependentes e quanto é descontado do salário."),
    Beneficio("home_office", "Home office ou híbrido", "Home office ou híbrido",
              "Peça quantos dias por semana dá para trabalhar de casa e deixe isso escrito na proposta."),
    Beneficio("plr", "PLR ou bônus", "PLR ou bônus", "Pergunte se existe PLR ou bônus, quais metas valem e quando o valor é pago."),
    Beneficio("educacao", "Curso ou certificação paga", "Certificação e curso pagos (auxílio-educação)",
              f"Peça que a empresa pague cursos e provas de certificação, com um valor por ano: {_p('budget anual para cursos e certificações')}."),
    Beneficio("sobreaviso", "Sobreaviso ou plantão pago", "Sobreaviso ou plantão com adicional ou folga",
              "Se a vaga tem plantão ou sobreaviso, combine antes se ele é pago com adicional ou compensado em folga e como as horas são registradas."),
    Beneficio("banco_horas", "Banco de horas", "Banco de horas",
              "Pergunte como ele funciona: em quanto tempo as horas precisam ser compensadas e o que acontece com as que sobrarem."),
    Beneficio("equipamento", "Equipamento fornecido", "Equipamento e acesso",
              "Peça notebook e periféricos fornecidos pela empresa e os acessos (VPN, sistemas, licenças) liberados desde o início."))
SEMPRE_NEGOCIAR = (("Revisão salarial em 6 meses com metas escritas",
                    "Se o valor não chega agora, peça uma data de revisão (6 meses) e as metas combinadas por escrito, para saber o que precisa entregar."),
                   ("Plano de carreira", f"Pergunte como é a evolução do cargo (de {_p('cargo atual')} para {_p('próximo cargo')}), em quanto tempo e quais critérios contam."))
AVISOS_FIXOS = (
    "As faixas são estimativas: vêm do que o app leu nos anúncios ou do que você digitou, e cada empresa decide. Não é aconselhamento financeiro nem "
    "jurídico, e nada aqui é promessa de resultado.",
    "Dúvidas sobre direitos (sobreaviso, horas extras, rescisão) são com o sindicato da sua categoria ou com um advogado do trabalho.",
    "Não minta sobre o seu salário atual nem sobre a proposta de outra empresa: isso pode ser descoberto e custa a sua credibilidade.",
    "Anote por escrito o que foi combinado (valor, benefícios, data de início), de preferência na proposta ou num e-mail de confirmação.",
    "Compare proposta CLT e PJ pelo líquido, não pelo bruto: abra o Comparador CLT × PJ (aba Novas funções) e o Salário líquido (no celular e na "
    "janela Salários e benefícios).")
CAMPOS_GUARDADOS = ("cargo", "regime", "minimo", "mediana", "maximo", "piso", "proposta", "beneficios")  # O salário atual nunca é guardado


# --- Ler o que foi digitado ---
def reais(valor):
    """'R$ 3.500' (reais inteiros) ou 'R$ 3.450,50' quando o valor tem centavos."""
    valor = Decimal(str(valor))
    if valor == valor.to_integral_value():
        return f"R$ {int(valor):,}".replace(",", ".")
    return "R$ " + f"{valor:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")

def _pct(valor):
    return f"{valor:.1f}".replace(".", ",") + "%"

def _valor(texto, rotulo):
    """O valor em reais (None se o campo está vazio). Texto, negativo, zero e valor fora do razoável viram ErroPretensao."""
    if texto is None or (isinstance(texto, str) and not texto.strip()):
        return None
    try:
        valor = clt_pj.ler_valor(texto, rotulo, maximo=MAXIMO_REAIS)
    except clt_pj.ErroComparador as erro:
        raise ErroPretensao(str(erro)) from None
    if valor == 0:
        raise ErroPretensao(f"{rotulo}: escreva um valor maior que zero (ou deixe em branco).")
    if valor < MINIMO_REAIS:
        raise ErroPretensao(f"{rotulo}: o menor valor aceito é {reais(MINIMO_REAIS)} por mês; confira se não digitou a menos.")
    return valor

def _cargo(cargo):
    if not cargo:
        raise ErroPretensao("Escolha o cargo de TI.")
    achado = next((c for c in CARGOS if c.id == cargo), None)
    if achado is None:
        raise ErroPretensao("Esse cargo não está na lista: escolha um dos cargos de TI.")
    return achado

def _regime(regime):
    regime = str(regime or CLT).strip().upper()
    if regime not in REGIMES:
        raise ErroPretensao("Escolha CLT ou PJ.")
    return regime

def _beneficios(ids):
    marcados = set(ids or ())
    if not marcados <= {b.id for b in BENEFICIOS}:
        raise ValueError("benefício desconhecido")
    return tuple(b.id for b in BENEFICIOS if b.id in marcados)

def _faixa_na_ordem(v):
    """Mínimo, mediana e máximo (os que foram escritos) têm que vir em ordem crescente; senão, quase sempre foram trocados de campo."""
    nomes = (("minimo", "o mínimo"), ("mediana", "a mediana"), ("maximo", "o máximo"))
    escritos = [(nome, rotulo) for nome, rotulo in nomes if v[nome] is not None]
    for (a, rotulo_a), (b, rotulo_b) in zip(escritos, escritos[1:]):
        if v[a] > v[b]:
            raise ErroPretensao(f"{rotulo_a.capitalize()} ({reais(v[a])}) é maior que {rotulo_b} ({reais(v[b])}): confira se você não trocou os campos.")


# --- As contas ---
def _centena(valor, modo):
    """O valor na centena de cima (ROUND_CEILING) ou de baixo (ROUND_FLOOR). Decimal: 1,15 × 2000 não pode virar 2299,99."""
    return int((Decimal(str(valor)) / 100).to_integral_value(modo) * 100)

def faixa_para_dizer(partida):
    """(começo, fim, meio) da faixa. O começo sobe para a centena de cima (nunca abaixo do piso) e o fim desce para a centena de baixo (nunca mais
    que 15% acima), então piso <= começo <= fim <= partida + 15%."""
    de = _centena(partida, ROUND_CEILING)
    ate = max(de, _centena(Decimal(str(partida)) * (100 + MARGEM) / 100, ROUND_FLOOR))
    return de, ate, (de + ate) // 2

def _comparar(proposta, faixa):
    posicao = ABAIXO if proposta < faixa.de else ACIMA if proposta > faixa.ate else DENTRO
    dif = Decimal(str(proposta)) - faixa.unico
    return Comparacao(posicao, proposta, dif, float(dif / faixa.unico * 100))

def contraproposta(proposta, piso=None, maximo=None, degrau=DEGRAU):
    """O que pedir de volta: o maior entre a proposta e o piso, mais o degrau (de 8% a 12%), na centena de cima, sem passar do máximo que você viu
    (e sem ficar abaixo do que já tem de base). `sem_espaco`: nada sobra acima da proposta, então só dá para pedir benefício."""
    if not DEGRAU_MINIMO <= degrau <= DEGRAU_MAXIMO:
        raise ValueError(f"o degrau vai de {DEGRAU_MINIMO}% a {DEGRAU_MAXIMO}%")
    base = max(proposta, piso or 0)
    pedido = _centena(Decimal(str(base)) * (100 + degrau) / 100, ROUND_CEILING)
    valor = max(base, min(pedido, maximo)) if maximo is not None else pedido
    sem_espaco = valor <= proposta
    aumento = 0.0 if sem_espaco else float((Decimal(str(valor)) - Decimal(str(proposta))) / Decimal(str(proposta)) * 100)
    return Contra(proposta, valor, base, degrau, maximo, maximo is not None and pedido > maximo, sem_espaco, aumento)


# --- A faixa do app ---
def faixa_do_app(cargo, faixas=None):
    """({'minimo', 'mediana', 'maximo'} em reais inteiros, mensagem) com a Faixa salarial do app para o cargo. Sem anúncios suficientes: (None, o
    motivo), e nada é inventado. `faixas` só existe para teste; sem ele, lê os anúncios dos últimos dias no banco."""
    grupo = _cargo(cargo).grupo
    achada = next((f for f in (faixa_salarial.faixas_recentes() if faixas is None else faixas) if f["grupo"] == grupo), None)
    if achada is None:
        return None, (f"O app ainda não leu nenhum anúncio de “{grupo}” com salário mensal escrito nos últimos {salarial.DIAS} dias. Escreva a faixa "
                      "que você viu em outro lugar ou deixe em branco e use só o seu piso.")
    if achada["fraco"]:
        return None, (f"O app só leu {achada['n']} anúncio{'' if achada['n'] == 1 else 's'} de “{grupo}” com salário escrito nos últimos {salarial.DIAS} "
                      f"dias e só usa a faixa a partir de {salarial.MINIMO}: com tão pouco, o número engana. Escreva a faixa que você viu.")
    valores = {chave: int(achada[chave] + 0.5) for chave in ("minimo", "mediana", "maximo")}
    return valores, (f"Faixa do app para “{grupo}”: {achada['n']} anúncios dos últimos {salarial.DIAS} dias, de todos os níveis (do júnior ao sênior) "
                     "e de várias cidades. Confira se combina com o nível e o lugar da vaga.")


# --- Os textos e as frases ---
def _unidade(regime):
    return "em CLT (salário bruto)" if regime == CLT else "como PJ (valor da nota)"

def _textos(faixa, comparacao, contra, regime):
    de_a = f"{reais(faixa.de)} a {reais(faixa.ate)}" if faixa else f"R$ {_p('valor inicial')} a R$ {_p('valor final')}"
    de_e = f"{reais(faixa.de)} e {reais(faixa.ate)}" if faixa else f"R$ {_p('valor inicial')} e R$ {_p('valor final')}"
    unidade = _unidade(regime)
    textos = [
        Texto("formulario", "Campo de formulário (um valor só)", "Para campos que só aceitam um número: é o meio da faixa, só com os algarismos.",
              str(faixa.unico) if faixa else _p("valor")),
        Texto("recrutador", "Mensagem para o recrutador (WhatsApp ou e-mail)", "Quando o recrutador pergunta a pretensão por mensagem.",
              f"Olá, {_p('nome do recrutador')}! Obrigado pelo contato sobre a vaga na {_p('empresa')}.\n"
              f"Pela minha pesquisa, a minha pretensão para esse cargo é de {de_a} por mês, {unidade}. Fico à vontade para conversar sobre o escopo "
              "da vaga e sobre os benefícios do pacote."),
        Texto("triagem", "Triagem por telefone", "Na primeira ligação, antes de saber o que a vaga envolve.",
              f"Obrigado pela ligação, {_p('nome de quem ligou')}. Prefiro entender melhor o escopo da vaga antes de fechar um número, mas, pela minha "
              f"pesquisa, a faixa para esse cargo é de {de_a} por mês, {unidade}. Pode me contar o que está previsto para o dia a dia da posição e quais "
              "benefícios fazem parte do pacote? Assim eu consigo ser mais preciso."),
        Texto("gestor", "Entrevista com o gestor", "Quando o gestor ou a gestora pergunta quanto você espera receber.",
              f"Obrigado por perguntar. Pela minha pesquisa para essa função, busco algo entre {de_e} por mês, {unidade}. Tenho "
              f"{_p('número de anos')} de experiência com {_p('área ou ferramenta')} e, no projeto {_p('projeto')}, eu {_p('o que você entregou')}: "
              f"é isso que quero trazer para o time da {_p('empresa')}. Esse número é uma referência: me interessa entender o desafio da vaga e o pacote completo.")]
    if contra and not contra.sem_espaco:
        textos.append(Texto("contraproposta", "Contraproposta (e-mail ou mensagem)", "Quando a proposta chegou abaixo do que você esperava.",
                            f"Assunto: Proposta para {_p('nome da vaga')}\n\nOlá, {_p('nome do recrutador')},\n\n"
                            f"Muito obrigado pela proposta e pela atenção durante o processo: fiquei animado com a oportunidade na {_p('empresa')}.\n\n"
                            f"Pela minha pesquisa, a faixa para esse cargo é de {de_a} por mês, {unidade}, e a proposta recebida é de "
                            f"{reais(comparacao.proposta)}. Pelo que eu entrego ({_p('o que você entrega: projetos, certificações, anos de experiência')}), "
                            f"consigo fechar com {reais(contra.valor)} por mês.\n\n"
                            f"Se esse valor não for possível agora, posso conversar sobre benefícios no lugar, como "
                            f"{_p('itens da lista “O que negociar além do salário”')}, ou sobre uma revisão do salário depois de um período combinado, "
                            "com metas escritas.\n\nFico no aguardo e à disposição.\n\nUm abraço,\n" + _p("seu nome")))
    textos.append(Texto("salario_atual", "Quando perguntam quanto você ganha hoje",
                        "Você decide se responde. Se for dizer o número, diga o verdadeiro: mentir pode ser descoberto e custa a sua credibilidade.",
                        f"Prefiro falar da faixa que busco para esta função: {de_a} por mês, {unidade}. O meu salário atual é uma informação que "
                        f"prefiro manter reservada; o que faz sentido comparar é o escopo da vaga e o que ela paga. Se quiser, conto mais sobre o que "
                        f"eu entrego em {_p('projeto ou área')}."))
    textos.append(Texto("prazo", "Pedir 24 horas antes de responder", "Quando chega a proposta e você quer pensar antes de responder.",
                        f"Olá, {_p('nome do recrutador')}! Muito obrigado pela proposta para a vaga de {_p('nome da vaga')} na {_p('empresa')}. "
                        "Quero responder com cuidado: posso retornar em até 24 horas? Assim eu avalio o pacote completo (salário, benefícios e a "
                        "rotina da vaga) e dou uma resposta clara. Obrigado pela compreensão!"))
    return tuple(textos)

def _avisos(v, regime, comparacao):
    avisos = []
    if v["piso"] is not None and v["mediana"] is not None and v["piso"] > v["mediana"]:
        avisos.append(f"Seu piso ({reais(v['piso'])}) está acima da mediana que você viu ({reais(v['mediana'])}): a faixa parte do piso. Pode ser difícil "
                      "fechar com vagas que pagam a mediana.")
    if v["piso"] is not None and v["maximo"] is not None and v["piso"] > v["maximo"]:
        avisos.append(f"Seu piso ({reais(v['piso'])}) está acima do máximo que você viu ({reais(v['maximo'])}): vagas desse tipo dificilmente pagam isso. "
                      "Confira o piso e a faixa.")
    if v["proposta"] is not None and v["piso"] is not None:
        if v["proposta"] < v["piso"]:
            avisos.append(f"A proposta ({reais(v['proposta'])}) está abaixo do seu piso ({reais(v['piso'])}).")
        elif v["proposta"] == v["piso"]:
            avisos.append("A proposta é igual ao seu piso: não há margem para aceitar menos que isso.")
    if v["atual"] is not None and v["proposta"] is not None and v["proposta"] < v["atual"]:
        avisos.append("A proposta é menor que o salário atual que você informou.")  # Sem o número: o salário atual não vai para nenhuma frase
    if v["atual"] is not None and v["piso"] is not None and v["piso"] < v["atual"]:
        avisos.append("O seu piso é menor que o salário atual que você informou: confira se é isso mesmo.")
    if regime == PJ and comparacao is not None:
        avisos.append("Em PJ a nota não é o que sobra: compare pelo líquido, no Comparador CLT × PJ.")
    return tuple(avisos)

def _passos(v, faixa, comparacao, contra):
    if faixa is None:
        return ()
    linhas = []
    if v["piso"] is not None:
        linhas.append(f"Seu piso (o menos que você aceita): {reais(v['piso'])}. Ele não aparece em nenhum texto pronto.")
    if v["mediana"] is not None:
        linhas.append(f"Mediana da faixa que você viu: {reais(v['mediana'])}.")
    origem = "o mais alto entre o piso e a mediana" if v["piso"] is not None and v["mediana"] is not None else "o piso" if v["piso"] is not None else "a mediana"
    linhas += [f"Ponto de partida: {origem} = {reais(faixa.base)}.",
               f"Começo da faixa: o ponto de partida na centena de cima = {reais(faixa.de)}.",
               f"Fim da faixa: o ponto de partida mais {MARGEM}% = {reais(Decimal(str(faixa.base)) * (100 + MARGEM) / 100)}, na centena de baixo = {reais(faixa.ate)}.",
               f"Número único para formulário: o meio da faixa, ({reais(faixa.de)} + {reais(faixa.ate)}) ÷ 2 = {reais(faixa.unico)}."]
    if comparacao is not None:
        onde = {ABAIXO: f"menor que o começo da faixa ({reais(faixa.de)}): abaixo da faixa", ACIMA: f"maior que o fim da faixa ({reais(faixa.ate)}): acima da faixa",
                DENTRO: "entre o começo e o fim da faixa: dentro da faixa"}[comparacao.posicao]
        lado = "abaixo" if comparacao.dif < 0 else "acima"
        linhas.append(f"Proposta: {reais(comparacao.proposta)}, {onde}. Diferença para o meio da faixa ({reais(faixa.unico)}): "
                      + ("nenhuma." if comparacao.dif == 0 else f"{reais(abs(comparacao.dif))} ({_pct(abs(comparacao.pct))}) {lado}."))
    if contra is not None:
        de_onde = (f"o maior entre a proposta ({reais(contra.proposta)}) e o piso ({reais(v['piso'])}) = {reais(contra.base)}" if v["piso"] is not None
                   else f"a proposta = {reais(contra.base)}")
        com_degrau = Decimal(str(contra.base)) * (100 + contra.degrau) / 100
        linha = f"Contraproposta: {de_onde}; mais {contra.degrau}% = {reais(com_degrau)}; na centena de cima = {reais(_centena(com_degrau, ROUND_CEILING))}."
        if contra.limitado:
            linha += (f" O máximo que você viu ({reais(contra.teto)}) é menor que esse ponto de partida: a contraproposta não desce dele e fica em {reais(contra.valor)}."
                      if contra.valor > contra.teto else f" Como passa do máximo que você viu ({reais(contra.teto)}), fica em {reais(contra.valor)}.")
        if contra.sem_espaco:
            linha += " Não sobra espaço acima da proposta: peça benefícios no lugar."
        linhas.append(linha)
    return tuple(f"{i}. {linha}" for i, linha in enumerate(linhas, 1))

def o_que_negociar(marcados=()):
    """[(título, como pedir)] só do que a proposta não tem (as caixinhas que ficaram sem marca), mais a revisão salarial e o plano de carreira."""
    marcados = _beneficios(marcados)
    return tuple((b.titulo, b.dica) for b in BENEFICIOS if b.id not in marcados) + SEMPRE_NEGOCIAR

def calcular(cargo="", regime=CLT, minimo="", mediana="", maximo="", piso="", atual="", proposta="", beneficios=()):
    """O Resultado completo. Cargo ou regime que não existem, número que não dá para ler e faixa de trás para frente levantam ErroPretensao. Sem piso
    nem mediana não há faixa: o resultado traz em `faltam` o que escrever e nenhum número inventado (os textos ficam com [preencha: ...])."""
    escolhido, regime = _cargo(cargo), _regime(regime)
    v = {nome: _valor(texto, rotulo) for nome, rotulo, texto in (
        ("minimo", "Mínimo da faixa", minimo), ("mediana", "Mediana da faixa", mediana), ("maximo", "Máximo da faixa", maximo), ("piso", "Piso", piso),
        ("atual", "Salário atual", atual), ("proposta", "Proposta", proposta))}
    marcados = _beneficios(beneficios)
    _faixa_na_ordem(v)
    partida = max((x for x in (v["piso"], v["mediana"]) if x is not None), default=None)
    faixa = comparacao = contra = None
    if partida is not None:
        de, ate, unico = faixa_para_dizer(partida)
        faixa = Faixa(de, ate, unico, partida)
        if v["proposta"] is not None:
            comparacao = _comparar(v["proposta"], faixa)
            if comparacao.posicao != ACIMA:  # Proposta acima do que você pediria não precisa de contraproposta de salário
                contra = contraproposta(v["proposta"], v["piso"], v["maximo"])
    faltam = "" if faixa else ("Falta o seu piso (o menos que você aceita) ou a mediana da faixa que você viu: escreva um dos dois. "
                               "Sem isso o app não inventa números.")
    return Resultado(escolhido, regime, faixa, comparacao, contra, faltam, _avisos(v, regime, comparacao), _passos(v, faixa, comparacao, contra),
                     o_que_negociar(marcados), _textos(faixa, comparacao, contra, regime))

def frase_da_faixa(r):
    if r.faixa is None:
        return r.faltam
    return (f"Diga: “minha pretensão é de {reais(r.faixa.de)} a {reais(r.faixa.ate)} por mês, {_unidade(r.regime)}”. "
            f"Em formulário que aceita um valor só: {reais(r.faixa.unico)}.")

def frase_da_comparacao(r):
    c = r.comparacao
    if c is None:
        return ""
    onde = {ABAIXO: "abaixo da faixa", DENTRO: "dentro da faixa", ACIMA: "acima da faixa"}[c.posicao]
    meio = "exatamente no meio dela" if c.dif == 0 else f"{reais(abs(c.dif))} ({_pct(abs(c.pct))}) {'abaixo' if c.dif < 0 else 'acima'} do meio dela"
    return f"A proposta de {reais(c.proposta)} está {onde} ({reais(r.faixa.de)} a {reais(r.faixa.ate)}), {meio} ({reais(r.faixa.unico)})."

def frase_da_contra(r):
    k = r.contra
    if k is None:
        return "A proposta está acima da faixa que você diria: se o salário agrada, foque nos benefícios." if r.comparacao else ""
    if k.sem_espaco:
        return "Sem espaço para pedir mais salário: a proposta já está no máximo que você viu. Peça benefícios no lugar."
    return f"Contraproposta sugerida: {reais(k.valor)} por mês ({_pct(k.aumento)} sobre a proposta de {reais(k.proposta)})."

def texto_da_conta(r, com_faixa=True):
    """O que a aba Conta mostra: a faixa (a menos que a tela já a mostre em outro lugar), a comparação, a contraproposta, o passo a passo e os avisos."""
    partes = [frase for frase in (frase_da_faixa(r) if com_faixa else "", frase_da_comparacao(r), frase_da_contra(r)) if frase]
    if r.passos:
        partes.append("A conta passo a passo:\n" + "\n".join(r.passos))
    if r.avisos:
        partes.append("Atenção:\n" + "\n".join(f"• {a}" for a in r.avisos))
    return "\n\n".join(partes)

def texto_do_que_negociar(r):
    return ("Só o que a proposta ainda não tem:\n" + "\n".join(f"• {titulo}: {dica}" for titulo, dica in r.negociar)
            + "\n\nAntes de responder:\n" + "\n".join(f"• {a}" for a in AVISOS_FIXOS))


# --- Os últimos campos digitados (banco do app) ---
def _campos_limpos(campos):
    """Só os campos conhecidos, no formato certo: o que está estragado no banco (ou veio de fora) vira vazio, nunca derruba a tela."""
    campos = campos if isinstance(campos, dict) else {}
    texto = lambda x: str(x).strip()[:MAX_CAMPO] if isinstance(x, (str, int, float)) and not isinstance(x, bool) else ""
    marcados = campos.get("beneficios") if isinstance(campos.get("beneficios"), (list, tuple, set)) else ()
    return {"cargo": campos["cargo"] if campos.get("cargo") in tuple(c.id for c in CARGOS) else "",
            "regime": campos["regime"] if campos.get("regime") in REGIMES else CLT,
            **{nome: texto(campos.get(nome)) for nome in ("minimo", "mediana", "maximo", "piso", "proposta")},
            "beneficios": [b.id for b in BENEFICIOS if b.id in marcados]}

def campos_salvos():
    """Os últimos campos digitados (sem o salário atual), ou os campos vazios se nada foi guardado ou o guardado está estragado."""
    try:
        guardado = json.loads(cand_db.meta_obter(CHAVE_CAMPOS, "") or "{}")
    except ValueError:
        guardado = {}
    return _campos_limpos(guardado)

def salvar_campos(campos):
    """Guarda no banco do app os últimos campos (cargo, regime, faixa vista, piso, proposta e as caixinhas) e devolve o que ficou guardado."""
    limpos = _campos_limpos(campos)
    cand_db.meta_salvar(CHAVE_CAMPOS, json.dumps({nome: limpos[nome] for nome in CAMPOS_GUARDADOS}, ensure_ascii=False))
    return limpos

def apagar_campos():
    cand_db.meta_salvar(CHAVE_CAMPOS, "")
