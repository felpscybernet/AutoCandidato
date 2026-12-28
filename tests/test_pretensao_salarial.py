"""Pretensão salarial e contraproposta: leitura dos números, a faixa para dizer e as contas conferidas à mão (arredondamentos e bordas), a comparação, a
contraproposta, o que o app não inventa quando falta número, os textos prontos (só com números que você deu), o que negociar, o "Usar a faixa do app"
com anúncios inventados, os campos guardados no banco do app, a janela escondida e a página do celular. Tudo local: pasta temporária, sem internet e sem
IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import json
import os
import re
import tkinter
import unittest
from decimal import Decimal
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_pretensao as celular_pretensao
import modules.celular_telas as celular
import modules.pretensao_salarial as ps
import modules.pretensao_salarial_gui as pretensao_gui

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_DOS_MODULOS = os.path.join(RAIZ, "modules")
SUPORTE = {"cargo": "suporte_n1", "regime": "CLT"}
IDS_DOS_TEXTOS = ["formulario", "recrutador", "triagem", "gestor", "contraproposta", "salario_atual", "prazo"]


def numeros(texto):
    """Os números escritos num texto, como '3.500', '3750' ou '24'."""
    return re.findall(r"\d[\d.]*\d|\d", texto)


def padrao(**mudancas):
    """Piso 3200 e mediana 3500 (a faixa fica de 3500 a 4000, com 3750 no meio) e, se quiser, o resto por cima."""
    return ps.calcular(**{**SUPORTE, "piso": "3200", "mediana": "3500", **mudancas})


def guardar_anuncios(cargo, salarios, categoria="TI"):
    """Anúncios inventados no banco de teste, um por salário, cada um de uma empresa para nenhum contar como repetido."""
    for i, salario in enumerate(salarios):
        cand_db.registrar_vaga_recebida(origem="Teste", cargo=cargo, empresa=f"Empresa {cargo} {i}", categoria=categoria, decisao="Enviada",
                                        texto=f"Salário: R$ {salario}")


class TestLeitura(unittest.TestCase):
    def test_os_jeitos_de_escrever_um_valor(self):
        casos = {"3500": 3500.0, "3.500": 3500.0, "3.500,50": 3500.5, "3500,5": 3500.5, "R$ 3.500,00": 3500.0, "  R$3500 ": 3500.0, 3500: 3500.0, 3500.5: 3500.5}
        for escrito, esperado in casos.items():
            self.assertEqual(ps.calcular(cargo="outro", piso=escrito).faixa.base, esperado, repr(escrito))

    def test_campo_vazio_nao_e_erro_e_zero_negativo_e_texto_sim(self):
        self.assertIsNone(ps.calcular(cargo="outro", piso="", mediana="  ", proposta=None).faixa)
        casos = {"0": "maior que zero", "0,00": "maior que zero", "-100": "negativo", "três mil": "escreva só números", "abc": "escreva só números",
                 "499": "menor valor aceito é R$ 500", "3": "menor valor aceito é R$ 500", "500001": "maior valor aceito",
                 True: "escreva só números", float("nan"): "escreva só números"}
        for escrito, trecho in casos.items():
            with self.subTest(escrito=escrito):
                with self.assertRaises(ps.ErroPretensao) as erro:
                    ps.calcular(cargo="outro", piso=escrito)
                self.assertIn("Piso", str(erro.exception))
                self.assertIn(trecho, str(erro.exception))
        self.assertEqual(ps.calcular(cargo="outro", piso="500").faixa.de, 500)  # Os limites valem
        self.assertEqual(ps.calcular(cargo="outro", piso="500000").faixa.de, 500000)

    def test_cada_campo_diz_qual_e(self):
        for campo, rotulo in (("minimo", "Mínimo da faixa"), ("mediana", "Mediana da faixa"), ("maximo", "Máximo da faixa"), ("piso", "Piso"),
                              ("atual", "Salário atual"), ("proposta", "Proposta")):
            with self.assertRaises(ps.ErroPretensao) as erro:
                ps.calcular(cargo="outro", **{"piso": "3200", campo: "dez mil"})
            self.assertTrue(str(erro.exception).startswith(rotulo), (campo, str(erro.exception)))

    def test_texto_enorme_nao_estoura_a_mensagem(self):
        with self.assertRaises(ps.ErroPretensao) as erro:
            ps.calcular(cargo="outro", piso="x" * 6000)
        self.assertLess(len(str(erro.exception)), 300)

    def test_cargo_regime_e_caixinhas(self):
        with self.assertRaises(ps.ErroPretensao) as erro:
            ps.calcular(piso="3200")
        self.assertEqual(str(erro.exception), "Escolha o cargo de TI.")
        with self.assertRaises(ps.ErroPretensao):
            ps.calcular(cargo="astronauta", piso="3200")
        with self.assertRaises(ps.ErroPretensao) as erro:
            ps.calcular(cargo="outro", regime="MEI", piso="3200")
        self.assertEqual(str(erro.exception), "Escolha CLT ou PJ.")
        self.assertEqual([ps.calcular(cargo="outro", regime=r).regime for r in ("pj", " PJ ", "", None, "clt")], ["PJ", "PJ", "CLT", "CLT", "CLT"])
        with self.assertRaises(ValueError) as erro:  # Caixinha que não existe não é erro de digitação: é dado impossível
            ps.calcular(cargo="outro", beneficios=["vale_tudo"])
        self.assertNotIsInstance(erro.exception, ps.ErroPretensao)

    def test_faixa_de_tras_para_frente_pede_para_conferir(self):
        casos = ({"minimo": "5000", "mediana": "4000"}, {"mediana": "6000", "maximo": "5000"}, {"minimo": "6000", "maximo": "5000"},
                 {"minimo": "5000", "mediana": "5500", "maximo": "4000"})
        for campos in casos:
            with self.assertRaises(ps.ErroPretensao) as erro:
                ps.calcular(cargo="outro", piso="3200", **campos)
            self.assertIn("confira se você não trocou os campos", str(erro.exception), campos)
        with self.assertRaises(ps.ErroPretensao) as erro:
            ps.calcular(cargo="outro", minimo="5000", mediana="4000")
        self.assertEqual(str(erro.exception), "O mínimo (R$ 5.000) é maior que a mediana (R$ 4.000): confira se você não trocou os campos.")
        ps.calcular(cargo="outro", minimo="4000", mediana="4000", maximo="4000")  # Iguais não é de trás para frente

    def test_o_formato_do_dinheiro(self):
        casos = {0: "R$ 0", 500: "R$ 500", 3500: "R$ 3.500", 3500.0: "R$ 3.500", 12500: "R$ 12.500", 3450.5: "R$ 3.450,50", Decimal("4025"): "R$ 4.025"}
        for valor, esperado in casos.items():
            self.assertEqual(ps.reais(valor), esperado)


class TestFaixaParaDizer(unittest.TestCase):
    def test_piso_abaixo_da_mediana_a_faixa_parte_da_mediana(self):
        f = padrao().faixa
        self.assertEqual((f.de, f.ate, f.unico, f.base), (3500, 4000, 3750, 3500.0))  # 3500 + 15% = 4025, que desce para 4000

    def test_piso_acima_da_mediana_a_faixa_parte_do_piso(self):
        r = padrao(piso="4000")
        self.assertEqual((r.faixa.de, r.faixa.ate, r.faixa.unico, r.faixa.base), (4000, 4600, 4300, 4000.0))
        self.assertTrue(any("acima da mediana" in a for a in r.avisos))
        self.assertFalse(any("acima da mediana" in a for a in padrao().avisos))

    def test_so_o_piso_ou_so_a_mediana(self):
        for campos in ({"piso": "3450"}, {"mediana": "3450"}):
            f = ps.calcular(cargo="outro", **campos).faixa
            self.assertEqual((f.de, f.ate, f.unico), (3500, 3900, 3700), campos)  # 3450 sobe para 3500; 3450 + 15% = 3967,50 desce para 3900

    def test_arredondamentos_nas_bordas(self):
        casos = {"3500": (3500, 4000), "3500,01": (3600, 4000), "3499,99": (3500, 4000), "2000": (2000, 2300),  # 1,15 × 2000 tem que dar 2300, não 2299
                 "4000": (4000, 4600), "870": (900, 1000), "1334": (1400, 1500), "500": (500, 500), "600": (600, 600), "500000": (500000, 575000)}
        for escrito, (de, ate) in casos.items():
            f = ps.calcular(cargo="outro", piso=escrito).faixa
            self.assertEqual((f.de, f.ate), (de, ate), escrito)

    def test_o_unico_e_o_meio_da_faixa(self):
        for piso in range(500, 15000, 311):
            f = ps.calcular(cargo="outro", piso=piso).faixa
            self.assertEqual(f.unico * 2, f.de + f.ate, piso)

    def test_a_faixa_nunca_comeca_abaixo_do_piso_nem_passa_de_15_por_cento(self):
        for piso in list(range(500, 20000, 37)) + [3499.99, 3500.01, 1333.33, 4999.5]:
            for mediana in ("", "500", "3000", "9000"):
                f = ps.calcular(cargo="outro", piso=piso, mediana=mediana).faixa
                maior = max(Decimal(str(piso)), Decimal(mediana or "0"))
                self.assertGreaterEqual(f.de, piso, (piso, mediana))  # O piso nunca fica de fora para baixo
                self.assertGreaterEqual(f.de, maior)
                self.assertLessEqual(f.de, f.ate)
                self.assertEqual((f.de % 100, f.ate % 100), (0, 0))
                if maior >= 800:  # Abaixo disso a centena de cima já passa de 15%: o fim da faixa acompanha o começo
                    self.assertLessEqual(Decimal(f.ate), maior * Decimal("1.15"), (piso, mediana))


class TestComparacao(unittest.TestCase):
    def test_abaixo_dentro_e_acima_com_reais_e_porcentagem(self):
        casos = ((3000, ps.ABAIXO, -750, -20.0), (3499.99, ps.ABAIXO, None, None), (3500, ps.DENTRO, -250, None), (3750, ps.DENTRO, 0, 0.0),
                 (4000, ps.DENTRO, 250, None), (4000.01, ps.ACIMA, None, None), (4500, ps.ACIMA, 750, 20.0))
        for proposta, posicao, dif, pct in casos:
            c = padrao(proposta=str(proposta).replace(".", ",")).comparacao
            self.assertEqual(c.posicao, posicao, proposta)
            self.assertEqual(c.proposta, float(proposta))
            if dif is not None:
                self.assertEqual(c.dif, dif, proposta)
            if pct is not None:
                self.assertAlmostEqual(c.pct, pct, places=6)
        self.assertAlmostEqual(padrao(proposta="3500").comparacao.pct, -250 / 3750 * 100, places=6)

    def test_sem_proposta_nao_ha_comparacao_nem_contraproposta(self):
        r = padrao()
        self.assertEqual((r.comparacao, r.contra), (None, None))
        self.assertEqual((ps.frase_da_comparacao(r), ps.frase_da_contra(r)), ("", ""))

    def test_as_frases(self):
        self.assertEqual(ps.frase_da_comparacao(padrao(proposta="3000")),
                         "A proposta de R$ 3.000 está abaixo da faixa (R$ 3.500 a R$ 4.000), R$ 750 (20,0%) abaixo do meio dela (R$ 3.750).")
        self.assertEqual(ps.frase_da_comparacao(padrao(proposta="4500")),
                         "A proposta de R$ 4.500 está acima da faixa (R$ 3.500 a R$ 4.000), R$ 750 (20,0%) acima do meio dela (R$ 3.750).")
        self.assertEqual(ps.frase_da_comparacao(padrao(proposta="3750")),
                         "A proposta de R$ 3.750 está dentro da faixa (R$ 3.500 a R$ 4.000), exatamente no meio dela (R$ 3.750).")
        self.assertEqual(ps.frase_da_faixa(padrao()), "Diga: “minha pretensão é de R$ 3.500 a R$ 4.000 por mês, em CLT (salário bruto)”. "
                                                      "Em formulário que aceita um valor só: R$ 3.750.")
        self.assertIn("como PJ (valor da nota)", ps.frase_da_faixa(padrao(regime="PJ")))

    def test_proposta_igual_ao_piso(self):
        r = padrao(proposta="3200")  # O piso (3200) está abaixo da mediana: a proposta fica abaixo da faixa
        self.assertEqual(r.comparacao.posicao, ps.ABAIXO)
        self.assertIn("A proposta é igual ao seu piso: não há margem para aceitar menos que isso.", r.avisos)
        r = padrao(piso="3500", mediana="3200", proposta="3500")  # Piso acima da mediana: a faixa parte do piso e a proposta cai no começo dela
        self.assertEqual((r.faixa.de, r.comparacao.posicao), (3500, ps.DENTRO))
        self.assertIn("A proposta é igual ao seu piso: não há margem para aceitar menos que isso.", r.avisos)

    def test_proposta_abaixo_do_piso_e_do_salario_atual_avisa_sem_dizer_o_salario(self):
        r = padrao(proposta="3000", atual="3300")
        self.assertIn("A proposta (R$ 3.000) está abaixo do seu piso (R$ 3.200).", r.avisos)
        self.assertIn("A proposta é menor que o salário atual que você informou.", r.avisos)
        self.assertNotIn("3.300", ps.texto_da_conta(r) + ps.texto_do_que_negociar(r) + " ".join(t.corpo for t in r.textos))
        self.assertIn("O seu piso é menor que o salário atual que você informou: confira se é isso mesmo.", padrao(atual="3300").avisos)
        self.assertEqual(padrao(atual="3100").avisos, ())  # Nada a avisar: o piso e a proposta não ficam abaixo do atual

    def test_piso_maior_que_o_maximo(self):
        r = padrao(piso="6000", maximo="5000", proposta="4000")
        self.assertTrue(any("acima do máximo que você viu" in a for a in r.avisos))
        self.assertEqual((r.faixa.de, r.faixa.ate), (6000, 6900))  # A faixa continua partindo do piso: o app só avisa


class TestContraproposta(unittest.TestCase):
    def test_o_maior_entre_a_proposta_e_o_piso_mais_o_degrau_na_centena_de_cima(self):
        c = padrao(proposta="3000", maximo="5000").contra  # Piso 3200 > proposta: 3200 + 10% = 3520, que sobe para 3600
        self.assertEqual((c.valor, c.base, c.degrau, c.limitado, c.sem_espaco), (3600, 3200, 10, False, False))
        self.assertAlmostEqual(c.aumento, 20.0, places=6)
        self.assertEqual(padrao(proposta="3300").contra.valor, 3700)  # 3300 + 10% = 3630 → 3700
        self.assertEqual(ps.contraproposta(3300).valor, 3700)  # Sem piso: a proposta
        self.assertAlmostEqual(padrao(proposta="3300").contra.aumento, 400 / 3300 * 100, places=6)

    def test_o_decimal_nao_deixa_a_conta_passar_da_centena(self):
        for proposta, esperado in ((4000, 4400), (2000, 2200), (3000, 3300), (5000, 5500), (4500, 5000)):  # Em ponto flutuante, 1,1 × 4000 passa um tiquinho de 4400
            self.assertEqual(ps.contraproposta(proposta).valor, esperado, proposta)

    def test_proposta_igual_ao_piso(self):
        self.assertEqual(ps.contraproposta(3500, piso=3500).valor, 3900)  # 3500 + 10% = 3850 → 3900

    def test_nao_passa_do_maximo_que_voce_viu(self):
        c = ps.contraproposta(4800, maximo=5000)  # 4800 + 10% = 5280 → 5300, que o máximo corta para 5000
        self.assertEqual((c.valor, c.limitado, c.sem_espaco, c.teto), (5000, True, False, 5000))
        self.assertAlmostEqual(c.aumento, 200 / 4800 * 100, places=6)
        self.assertEqual(ps.contraproposta(4800, maximo=6000).valor, 5300)  # Com folga, o máximo nem entra na conta
        self.assertEqual(ps.contraproposta(4800, maximo=5300).valor, 5300)

    def test_sem_espaco_quando_a_proposta_ja_esta_no_maximo_ou_acima(self):
        for proposta in (5000, 5200):
            c = ps.contraproposta(proposta, maximo=5000)
            self.assertTrue(c.sem_espaco, proposta)
            self.assertEqual((c.valor, c.aumento), (proposta, 0.0))
        r = padrao(proposta="3900", maximo="3900")
        self.assertEqual(ps.frase_da_contra(r), "Sem espaço para pedir mais salário: a proposta já está no máximo que você viu. Peça benefícios no lugar.")
        self.assertNotIn("contraproposta", [t.id for t in r.textos])  # Sem número para pedir, não há e-mail de contraproposta

    def test_o_piso_acima_do_maximo_nunca_vira_pedido_abaixo_do_piso(self):
        c = ps.contraproposta(4000, piso=6000, maximo=5000)
        self.assertEqual((c.valor, c.base, c.limitado), (6000, 6000, True))
        self.assertAlmostEqual(c.aumento, 50.0, places=6)

    def test_o_degrau_vai_de_8_a_12_por_cento(self):
        self.assertEqual([ps.contraproposta(4000, degrau=d).valor for d in (8, 10, 12)], [4400, 4400, 4500])  # 4320, 4400, 4480
        for degrau in (7, 13, 0, 100):
            with self.assertRaises(ValueError):
                ps.contraproposta(4000, degrau=degrau)

    def test_proposta_acima_da_faixa_nao_pede_mais_salario(self):
        r = padrao(proposta="4500")
        self.assertIsNone(r.contra)
        self.assertEqual(ps.frase_da_contra(r), "A proposta está acima da faixa que você diria: se o salário agrada, foque nos benefícios.")
        self.assertNotIn("contraproposta", [t.id for t in r.textos])

    def test_a_frase_e_a_conta_passo_a_passo(self):
        r = padrao(proposta="3000", maximo="5000")
        self.assertEqual(ps.frase_da_contra(r), "Contraproposta sugerida: R$ 3.600 por mês (20,0% sobre a proposta de R$ 3.000).")
        self.assertEqual(list(r.passos), [
            "1. Seu piso (o menos que você aceita): R$ 3.200. Ele não aparece em nenhum texto pronto.",
            "2. Mediana da faixa que você viu: R$ 3.500.",
            "3. Ponto de partida: o mais alto entre o piso e a mediana = R$ 3.500.",
            "4. Começo da faixa: o ponto de partida na centena de cima = R$ 3.500.",
            "5. Fim da faixa: o ponto de partida mais 15% = R$ 4.025, na centena de baixo = R$ 4.000.",
            "6. Número único para formulário: o meio da faixa, (R$ 3.500 + R$ 4.000) ÷ 2 = R$ 3.750.",
            "7. Proposta: R$ 3.000, menor que o começo da faixa (R$ 3.500): abaixo da faixa. Diferença para o meio da faixa (R$ 3.750): R$ 750 (20,0%) abaixo.",
            "8. Contraproposta: o maior entre a proposta (R$ 3.000) e o piso (R$ 3.200) = R$ 3.200; mais 10% = R$ 3.520; na centena de cima = R$ 3.600."])
        limitada = ps.calcular(cargo="outro", piso="4800", proposta="4800", maximo="5000").passos[-1]
        self.assertTrue(limitada.endswith("= R$ 5.300. Como passa do máximo que você viu (R$ 5.000), fica em R$ 5.000."), limitada)
        piso_alto = ps.calcular(cargo="outro", piso="6000", maximo="5000", proposta="4000").passos[-1]
        self.assertIn("O máximo que você viu (R$ 5.000) é menor que esse ponto de partida", piso_alto)
        self.assertEqual(ps.calcular(cargo="outro", mediana="3500", proposta="3000").passos[-1],
                         "7. Contraproposta: a proposta = R$ 3.000; mais 10% = R$ 3.300; na centena de cima = R$ 3.300.")  # Sem piso: só a proposta

    def test_em_pj_o_aviso_manda_comparar_pelo_liquido(self):
        self.assertIn("Em PJ a nota não é o que sobra: compare pelo líquido, no Comparador CLT × PJ.", padrao(regime="PJ", proposta="3000").avisos)
        self.assertFalse(any("Em PJ" in a for a in padrao(regime="PJ").avisos))  # Sem proposta, não há o que comparar
        self.assertFalse(any("Em PJ" in a for a in padrao(proposta="3000").avisos))


class TestSemNumeroNaoInventa(unittest.TestCase):
    def test_sem_piso_nem_mediana_nao_ha_faixa_nem_conta_nem_numero(self):
        for campos in ({}, {"minimo": "3000", "maximo": "5000"}, {"proposta": "3000"}, {"atual": "2800", "proposta": "3000", "minimo": "2500"}):
            r = ps.calcular(cargo="dev", **campos)
            self.assertEqual((r.faixa, r.comparacao, r.contra, r.passos), (None, None, None, ()), campos)
            self.assertEqual(r.faltam, "Falta o seu piso (o menos que você aceita) ou a mediana da faixa que você viu: escreva um dos dois. "
                                       "Sem isso o app não inventa números.")
            self.assertEqual(ps.frase_da_faixa(r), r.faltam)
            self.assertEqual(ps.texto_da_conta(r), r.faltam)
            textos = " ".join(t.corpo for t in r.textos)
            self.assertEqual(set(numeros(textos)), {"24"})  # Só o "24 horas" do pedido de prazo
            self.assertIn("R$ [preencha: valor inicial] a R$ [preencha: valor final]", textos)
            self.assertEqual(r.textos[0].corpo, "[preencha: valor]")
            self.assertNotIn("contraproposta", [t.id for t in r.textos])

    def test_com_piso_ou_mediana_o_faltam_some(self):
        self.assertEqual(padrao().faltam, "")
        self.assertEqual(ps.calcular(cargo="dev", piso="3000").faltam, "")


class TestTextos(unittest.TestCase):
    def test_ids_ordem_e_a_contraproposta_so_com_proposta(self):
        self.assertEqual([t.id for t in padrao(proposta="3000").textos], IDS_DOS_TEXTOS)
        self.assertEqual([t.id for t in padrao().textos], [i for i in IDS_DOS_TEXTOS if i != "contraproposta"])
        for t in padrao(proposta="3000").textos:
            self.assertTrue(t.titulo and t.quando and t.corpo, t.id)

    def test_cada_texto_diz_o_que_promete(self):
        textos = {t.id: t.corpo for t in padrao(proposta="3000").textos}
        self.assertEqual(textos["formulario"], "3750")
        faixa = "R$ 3.500 a R$ 4.000 por mês, em CLT (salário bruto)"
        self.assertIn("Olá, [preencha: nome do recrutador]!", textos["recrutador"])
        self.assertIn("[preencha: empresa]", textos["recrutador"])
        self.assertIn(f"a minha pretensão para esse cargo é de {faixa}", textos["recrutador"])
        self.assertIn("Prefiro entender melhor o escopo da vaga antes de fechar um número, mas, pela minha pesquisa, a faixa para esse cargo é de " + faixa,
                      textos["triagem"])
        self.assertIn("busco algo entre R$ 3.500 e R$ 4.000 por mês", textos["gestor"])
        for marca in ("[preencha: número de anos]", "[preencha: projeto]", "[preencha: empresa]"):
            self.assertIn(marca, textos["gestor"])
        contra = textos["contraproposta"]
        for trecho in ("Muito obrigado pela proposta", faixa, "a proposta recebida é de R$ 3.000", "consigo fechar com R$ 3.600 por mês",
                       "posso conversar sobre benefícios no lugar", "[preencha: o que você entrega"):
            self.assertIn(trecho, contra)
        self.assertIn("Prefiro falar da faixa que busco para esta função: " + faixa, textos["salario_atual"])
        self.assertIn("prefiro manter reservada", textos["salario_atual"])
        self.assertIn("posso retornar em até 24 horas", textos["prazo"])

    def test_todo_texto_menos_o_do_formulario_tem_preencha(self):
        for r in (padrao(proposta="3000"), padrao(), ps.calcular(cargo="outro"), padrao(regime="PJ", proposta="3000")):
            for t in r.textos:
                self.assertEqual("[preencha" in t.corpo, t.id != "formulario" or not r.faixa, t.id)

    def test_so_numeros_que_a_pessoa_deu_ou_que_saem_das_contas(self):
        r = ps.calcular(cargo="infra", regime="CLT", minimo="3011", mediana="3500", maximo="5123", piso="3210", atual="2987", proposta="3000")
        self.assertEqual(ps.reais(r.contra.valor), "R$ 3.600")  # O maior entre a proposta e o piso (3210) + 10% = 3531, que sobe para 3600
        permitidos = {"3.500", "4.000", "3750", "3.000", "3.600", "24"}  # Faixa, número único, proposta, contraproposta e as "24 horas" do prazo
        textos = " ".join(t.corpo + t.titulo + t.quando for t in r.textos)
        encontrados = {n for t in r.textos for n in numeros(t.corpo + t.titulo + t.quando)}
        self.assertLessEqual(encontrados, permitidos, encontrados - permitidos)
        for privado in ("3.210", "3210", "2.987", "2987", "3.011", "3011", "5.123", "5123"):
            self.assertNotIn(privado, textos, privado)  # Piso, atual, mínimo e máximo ficam fora dos textos
        tudo = ps.texto_da_conta(r) + ps.texto_do_que_negociar(r) + textos
        for privado in ("2.987", "2987"):
            self.assertNotIn(privado, tudo, privado)  # E o salário atual não aparece em lugar nenhum

    def test_em_pj_o_texto_fala_da_nota_e_nao_do_clt(self):
        for t in padrao(regime="PJ", proposta="3000").textos:
            self.assertNotIn("CLT", t.corpo, t.id)
        self.assertIn("como PJ (valor da nota)", padrao(regime="PJ").textos[1].corpo)

    def test_nada_de_numero_de_9_digitos_nem_de_versao_nos_textos(self):
        for r in (padrao(proposta="3000"), padrao(piso="500000", proposta="500000", maximo="500000")):
            tudo = ps.texto_da_conta(r) + ps.texto_do_que_negociar(r) + " ".join(t.corpo for t in r.textos)
            self.assertIsNone(re.search(r"\d{9,}", tudo))


class TestOQueNegociar(unittest.TestCase):
    TITULOS = [b.titulo for b in ps.BENEFICIOS]

    def titulos(self, **campos):
        return [titulo for titulo, _ in ps.calcular(cargo="outro", piso="3000", **campos).negociar]

    def test_sem_caixinha_marcada_vem_tudo_mais_a_revisao_e_a_carreira(self):
        titulos = self.titulos()
        self.assertEqual(titulos, self.TITULOS + ["Revisão salarial em 6 meses com metas escritas", "Plano de carreira"])
        self.assertEqual(len(titulos), 10)
        self.assertIn("Home office ou híbrido", titulos)
        self.assertIn("Sobreaviso ou plantão com adicional ou folga", titulos)
        self.assertIn("Banco de horas", titulos)
        self.assertIn("Equipamento e acesso", titulos)

    def test_so_o_que_falta_na_proposta(self):
        self.assertEqual(self.titulos(beneficios=["vr_va", "saude", "plr"]), self.TITULOS[2:3] + self.TITULOS[4:] + ["Revisão salarial em 6 meses com metas escritas", "Plano de carreira"])
        faltando = self.titulos(beneficios=[b.id for b in ps.BENEFICIOS if b.id != "sobreaviso"])
        self.assertEqual(faltando, ["Sobreaviso ou plantão com adicional ou folga", "Revisão salarial em 6 meses com metas escritas", "Plano de carreira"])
        self.assertEqual(self.titulos(beneficios=[b.id for b in ps.BENEFICIOS]), ["Revisão salarial em 6 meses com metas escritas", "Plano de carreira"])
        self.assertEqual(self.titulos(beneficios=("equipamento", "equipamento")), [t for t in self.titulos() if t != "Equipamento e acesso"])  # Repetida conta uma vez

    def test_a_certificacao_leva_o_budget_para_preencher(self):
        dica = dict(ps.calcular(cargo="outro", piso="3000").negociar)["Certificação e curso pagos (auxílio-educação)"]
        self.assertIn("[preencha: budget anual para cursos e certificações]", dica)
        self.assertEqual(self.titulos(beneficios=["educacao"]).count("Certificação e curso pagos (auxílio-educação)"), 0)

    def test_a_lista_pode_ser_pedida_sem_calcular_e_recusa_caixinha_que_nao_existe(self):
        self.assertEqual(len(ps.o_que_negociar()), 10)
        with self.assertRaises(ValueError):
            ps.o_que_negociar(["vale_tudo"])

    def test_os_avisos_em_linguagem_simples(self):
        texto = ps.texto_do_que_negociar(ps.calcular(cargo="outro", piso="3000"))
        for trecho in ("estimativas", "cada empresa decide", "Não é aconselhamento financeiro nem jurídico", "sindicato da sua categoria", "advogado do trabalho",
                       "Não minta sobre o seu salário atual nem sobre a proposta de outra empresa", "Anote por escrito o que foi combinado",
                       "Comparador CLT × PJ", "Salário líquido", "pelo líquido"):
            self.assertIn(trecho, texto)


class TestFaixaDoApp(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_com_anuncios_suficientes_devolve_minimo_mediana_e_maximo(self):
        guardar_anuncios("Analista de Suporte", [2000, 2500, 3000, 3500, 4000, 4500])
        valores, mensagem = ps.faixa_do_app("suporte_n1")
        self.assertEqual(valores, {"minimo": 2000, "mediana": 3250, "maximo": 4500})
        self.assertIn("6 anúncios", mensagem)
        self.assertIn("Suporte e help desk", mensagem)
        self.assertIn("de todos os níveis", mensagem)
        self.assertEqual(ps.faixa_do_app("suporte_n2")[0], valores)  # O app não separa N1 de N2: é o mesmo grupo
        self.assertEqual(ps.calcular(cargo="suporte_n1", **valores).faixa.base, 3250.0)  # E os números servem direto de entrada

    def test_o_grupo_e_o_do_cargo_escolhido(self):
        guardar_anuncios("Analista de Suporte", [2000, 2500, 3000, 3500, 4000])
        guardar_anuncios("Analista de Infraestrutura", [5000, 5500, 6000, 6500, 7000])
        self.assertEqual(ps.faixa_do_app("infra")[0], {"minimo": 5000, "mediana": 6000, "maximo": 7000})
        self.assertEqual(ps.faixa_do_app("suporte_n2")[0]["mediana"], 3000)
        self.assertIsNone(ps.faixa_do_app("dev")[0])

    def test_sem_anuncio_diz_que_nao_ha_e_nao_inventa(self):
        valores, mensagem = ps.faixa_do_app("dev")
        self.assertIsNone(valores)
        self.assertIn("O app ainda não leu nenhum anúncio de “Desenvolvimento” com salário mensal escrito nos últimos 90 dias", mensagem)
        self.assertIn("use só o seu piso", mensagem)

    def test_com_poucos_anuncios_o_app_nao_usa_a_faixa(self):
        guardar_anuncios("Analista de Infraestrutura", [5000, 5500, 6000])
        valores, mensagem = ps.faixa_do_app("infra")
        self.assertIsNone(valores)
        self.assertIn("só leu 3 anúncios de “Infraestrutura e redes”", mensagem)
        self.assertIn("a partir de 5", mensagem)
        guardar_anuncios("Desenvolvedor Python", [6000])
        self.assertIn("só leu 1 anúncio de “Desenvolvimento”", ps.faixa_do_app("dev")[1])  # No singular
        guardar_anuncios("Analista de Infraestrutura", [6500, 7000])  # Chegou a 5: passa a valer
        self.assertEqual(ps.faixa_do_app("infra")[0]["mediana"], 6000)

    def test_anuncio_sem_salario_estagio_e_outro_tipo_nao_contam(self):
        guardar_anuncios("Estagiário de Suporte", [1500, 1500, 1500, 1600, 1700])
        guardar_anuncios("Auxiliar de Estoque", [1800, 1900, 2000, 2100, 2200], categoria="Operacional")
        guardar_anuncios("Analista de Suporte", [None] * 6)  # Anúncios sem salário escrito
        self.assertIsNone(ps.faixa_do_app("suporte_n1")[0])
        self.assertIsNone(ps.faixa_do_app("outro")[0])

    def test_sem_cargo_pede_o_cargo(self):
        with self.assertRaises(ps.ErroPretensao):
            ps.faixa_do_app("")

    def test_faixas_de_mentira_por_parametro_e_nada_gravado(self):
        faixas = [{"grupo": "Dados e BI", "n": 12, "minimo": 3000.4, "mediana": 4500.5, "maximo": 7000.0, "fraco": False}]
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            self.assertEqual(ps.faixa_do_app("dados", faixas)[0], {"minimo": 3000, "mediana": 4501, "maximo": 7000})  # Meio real arredonda para cima
            self.assertIsNone(ps.faixa_do_app("seguranca", faixas)[0])
            self.assertIsNone(ps.faixa_do_app("dados", [])[0])


class TestCamposGuardados(unittest.TestCase):
    VAZIOS = {"cargo": "", "regime": "CLT", "minimo": "", "mediana": "", "maximo": "", "piso": "", "proposta": "", "beneficios": []}

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_sem_nada_guardado_vale_o_vazio(self):
        self.assertEqual(ps.campos_salvos(), self.VAZIOS)

    def test_guarda_e_devolve_so_os_campos_combinados(self):
        entrada = {"cargo": "infra", "regime": "PJ", "minimo": "4000", "mediana": "5000", "maximo": "6500", "piso": "4800", "proposta": "4500",
                   "beneficios": ["saude", "vr_va"], "atual": "3999", "senha": "x"}
        esperado = {"cargo": "infra", "regime": "PJ", "minimo": "4000", "mediana": "5000", "maximo": "6500", "piso": "4800", "proposta": "4500",
                    "beneficios": ["vr_va", "saude"]}  # Na ordem das caixinhas
        self.assertEqual(ps.salvar_campos(entrada), esperado)
        self.assertEqual(ps.campos_salvos(), esperado)
        self.assertEqual(sorted(json.loads(cand_db.meta_obter(ps.CHAVE_CAMPOS))), sorted(ps.CAMPOS_GUARDADOS))
        self.assertNotIn("3999", cand_db.meta_obter(ps.CHAVE_CAMPOS))  # O salário atual nunca vai para o banco
        self.assertEqual([chave for chave, _ in cand_db.meta_com_prefixo("pretensao_salarial")], ["pretensao_salarial:campos"])  # Uma chave só

    def test_valor_estragado_no_banco_volta_ao_vazio_sem_travar(self):
        for estragado in ("isso não é json", "[1, 2]", "null", '"texto"', '{"cargo": ["x"], "regime": 5, "piso": {"a": 1}, "beneficios": "vr_va"}', "{"):
            cand_db.meta_salvar(ps.CHAVE_CAMPOS, estragado)
            self.assertEqual(ps.campos_salvos(), self.VAZIOS, estragado)
        cand_db.meta_salvar(ps.CHAVE_CAMPOS, json.dumps({"cargo": "astronauta", "regime": "MEI", "piso": "9" * 100, "mediana": 3500, "proposta": True,
                                                         "beneficios": ["vr_va", "vale_tudo", ["lista"]]}))
        guardado = ps.campos_salvos()
        self.assertEqual((guardado["cargo"], guardado["regime"], guardado["beneficios"]), ("", "CLT", ["vr_va"]))
        self.assertEqual((len(guardado["piso"]), guardado["mediana"], guardado["proposta"]), (ps.MAX_CAMPO, "3500", ""))

    def test_apagar_deixa_tudo_vazio(self):
        ps.salvar_campos({"cargo": "dev", "piso": "5000"})
        ps.apagar_campos()
        self.assertEqual(ps.campos_salvos(), self.VAZIOS)
        self.assertEqual(cand_db.meta_obter(ps.CHAVE_CAMPOS), "")

    def test_a_conta_nunca_toca_no_banco(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            padrao(proposta="3000", atual="2800", beneficios=["vr_va"])
            ps.contraproposta(3000, 3200, 5000)
            ps.o_que_negociar(["plr"])


class TestArquitetura(unittest.TestCase):
    def imports(self, nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        arvore = ast.parse(fonte)
        nomes = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(no.module)
        return nomes, ast.get_docstring(arvore), fonte

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        logica, doc_logica, _ = self.imports("pretensao_salarial")
        celular_, doc_celular, _ = self.imports("celular_pretensao")
        tela, doc_tela, _ = self.imports("pretensao_salarial_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")},
                         {"modules.candidaturas", "modules.clt_pj", "modules.faixa_salarial", "modules.inteligencia_salarial"})

    def test_nenhum_arquivo_tem_numero_de_9_digitos_nem_de_versao(self):
        for nome in ("modules/pretensao_salarial.py", "modules/pretensao_salarial_gui.py", "modules/celular_pretensao.py", "tests/test_pretensao_salarial.py"):
            with open(os.path.join(RAIZ, nome), encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fonte), nome)  # A faxina de privacidade confundiria com CPF ou telefone
            self.assertIsNone(re.search(r"\b\d+\.\d+\.\d+", fonte), nome)  # Nem com versão do app

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(pretensao_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(pretensao_gui.abrir).bind(None, None)

    def test_o_emoji_do_titulo_nao_repete_o_de_outra_funcao(self):
        emoji = pretensao_gui.TITULO.split()[0]
        self.assertEqual(emoji, celular_pretensao.TITULO.split()[0])
        self.assertEqual(pretensao_gui.TITULO, celular_pretensao.TITULO)
        with open(os.path.join(PASTA_DOS_MODULOS, "novas_funcoes_gui.py"), encoding="utf-8") as arquivo:
            titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', arquivo.read(), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        with open(os.path.join(RAIZ, "main_app.py"), encoding="utf-8") as arquivo:
            self.assertNotIn(emoji, re.findall(r'\("\w+", "(\S+)\s', arquivo.read()))  # Nem o de uma página do menu
        import importlib
        outros = [importlib.import_module("modules." + n) for n in celular.ADAPTADORES if n != "celular_pretensao"]  # Depois da junção, ele mesmo está na lista
        self.assertNotIn(celular_pretensao.ID, [m.ID for m in outros])
        self.assertNotIn(emoji, [m.TITULO.split()[0] for m in outros])


class TestJanela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        patch = mock.patch.object(ctk, "CTkToplevel", Escondida)
        self.addCleanup(patch.stop)
        patch.start()

    def abrir(self):
        refs = pretensao_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def digitar(self, refs, cargo="Suporte N1 (help desk)", **campos):
        if cargo:
            refs["cargo"].set(cargo)
        for nome, texto in campos.items():
            refs[nome].delete(0, "end")
            refs[nome].insert(0, texto)

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def visiveis(self, refs):
        return [i for i, q in refs["textos"].items() if q["quadro"].winfo_manager()]

    def test_abre_escondida_com_tudo_vazio_e_a_dica(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🏷 Pretensão e contraproposta")
        self.assertIn("<Key-Escape>", refs["dialogo"].bind())  # Esc fecha
        self.assertEqual((refs["cargo"].get(), refs["regime"].get()), (pretensao_gui.ESCOLHA, "CLT"))
        self.assertEqual([refs[n].get() for n in ("minimo", "mediana", "maximo", "piso", "atual", "proposta")], [""] * 6)
        self.assertEqual([v.get() for v in refs["variaveis"].values()], [False] * 8)
        self.assertEqual([c.cget("text") for c in refs["caixinhas"].values()],
                         ["VR ou VA", "Plano de saúde", "Home office ou híbrido", "PLR ou bônus", "Curso ou certificação paga", "Sobreaviso ou plantão pago", "Banco de horas",
                          "Equipamento fornecido"])
        self.assertEqual(refs["frase"].cget("text"), pretensao_gui.DICA)
        self.assertEqual((self.texto(refs["conta"]), self.texto(refs["lista"])), ("", pretensao_gui.SEM_LISTA))
        self.assertEqual((refs["conta"].cget("state"), refs["lista"].cget("state")), ("disabled", "disabled"))  # Só leitura
        self.assertEqual(refs["aviso_textos"].winfo_manager(), "pack")
        self.assertEqual((refs["textos"], refs["estado"]["resultado"], refs["mensagem"].cget("text")), ({}, None, ""))
        self.assertEqual(refs["abas"].get(), "Conta")

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))  # Não dá para apertar a tecla numa janela escondida: confere que o Esc chama a função do botão
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_cabe_na_janela_de_940_por_700_ate_com_tudo_na_tela(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada coluna pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        guardar_anuncios("Analista de Suporte", [2000, 2500, 3000, 3500, 4000, 4500])
        refs = self.abrir()
        self.digitar(refs, piso="123456,78", atual="123456,78", proposta="123456,78", minimo="123456,78")
        refs["usar_faixa"]()  # A mensagem do app (a mais comprida) fica à vista
        for variavel in refs["variaveis"].values():
            variavel.set(True)
        self.assertIsNotNone(refs["calcular"]())
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        self.assertLessEqual(refs["esquerda"].winfo_reqheight() / escala, 600)  # A janela tem 700; o título, as margens e o Fechar ocupam uns 90
        self.assertLessEqual(refs["direita"].winfo_reqheight() / escala, 600)
        self.assertLessEqual(refs["corpo"].winfo_reqwidth() / escala, 916)  # E tem 940 de largura menos as margens
        refs["piso"].delete(0, "end")
        refs["piso"].insert(0, "abc")
        refs["calcular"]()  # Com a mensagem de erro no lugar
        refs["dialogo"].update_idletasks()
        self.assertLessEqual(refs["esquerda"].winfo_reqheight() / escala, 600)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_calcular_mostra_a_faixa_a_comparacao_a_contraproposta_e_os_textos(self):
        refs = self.abrir()
        self.digitar(refs, piso="3200", mediana="3500", maximo="5000", proposta="3000")
        refs["botao_calcular"].invoke()  # O botão chama o cálculo
        self.assertEqual(refs["frase"].cget("text"), ps.frase_da_faixa(padrao()))
        conta = self.texto(refs["conta"])
        self.assertTrue(conta.startswith("A proposta de R$ 3.000 está abaixo da faixa (R$ 3.500 a R$ 4.000)"))
        for esperado in ("Contraproposta sugerida: R$ 3.600 por mês", "A conta passo a passo:", "5. Fim da faixa: o ponto de partida mais 15% = R$ 4.025",
                         "Atenção:", "A proposta (R$ 3.000) está abaixo do seu piso (R$ 3.200)."):
            self.assertIn(esperado, conta)
        self.assertNotIn("Diga:", conta)  # A faixa já está no alto da coluna
        self.assertEqual(self.visiveis(refs), IDS_DOS_TEXTOS)
        r = refs["estado"]["resultado"]
        for t in r.textos:
            self.assertEqual(self.texto(refs["textos"][t.id]["caixa"]), t.corpo)
            self.assertEqual(refs["textos"][t.id]["titulo"].cget("text"), t.titulo)
            self.assertEqual(refs["textos"][t.id]["quando"].cget("text"), t.quando)
        self.assertEqual(refs["aviso_textos"].winfo_manager(), "")
        self.assertEqual(self.texto(refs["lista"]), ps.texto_do_que_negociar(r))
        self.assertEqual(refs["mensagem"].cget("text"), "")

    def test_sem_proposta_some_o_email_de_contraproposta(self):
        refs = self.abrir()
        self.digitar(refs, piso="3200", mediana="3500", proposta="3000")
        refs["calcular"]()
        self.assertIn("contraproposta", self.visiveis(refs))
        refs["proposta"].delete(0, "end")
        refs["calcular"]()
        self.assertEqual(self.visiveis(refs), [i for i in IDS_DOS_TEXTOS if i != "contraproposta"])
        self.assertEqual(self.texto(refs["conta"]).split("\n")[0], "A conta passo a passo:")

    def test_sem_piso_nem_mediana_pede_o_que_falta_e_os_textos_ficam_com_preencha(self):
        refs = self.abrir()
        self.digitar(refs, maximo="5000", proposta="3000")
        refs["calcular"]()
        self.assertEqual(refs["frase"].cget("text"), refs["estado"]["resultado"].faltam)
        self.assertEqual(self.texto(refs["conta"]), "")
        self.assertEqual(self.texto(refs["textos"]["formulario"]["caixa"]), "[preencha: valor]")
        self.assertIn("R$ [preencha: valor inicial] a R$ [preencha: valor final]", self.texto(refs["textos"]["triagem"]["caixa"]))

    def test_erro_explica_e_nao_deixa_o_resultado_antigo(self):
        refs = self.abrir()
        self.digitar(refs, piso="3200", mediana="3500", proposta="3000")
        refs["calcular"]()
        self.assertTrue(self.visiveis(refs))
        for campo, texto, mensagem in (("piso", "abc", "✘ Piso: escreva só números"), ("piso", "0", "✘ Piso: escreva um valor maior que zero"),
                                       ("piso", "-5", "✘ Piso não pode ser negativo")):
            self.digitar(refs, cargo="", **{campo: texto})
            self.assertIsNone(refs["calcular"]())
            self.assertTrue(refs["mensagem"].cget("text").startswith(mensagem), refs["mensagem"].cget("text"))
            self.assertEqual((self.visiveis(refs), self.texto(refs["conta"]), refs["frase"].cget("text")), ([], "", pretensao_gui.DICA))
            self.assertEqual((refs["estado"]["resultado"], refs["aviso_textos"].winfo_manager()), (None, "pack"))
        refs["cargo"].set(pretensao_gui.ESCOLHA)
        self.digitar(refs, cargo="", piso="3200")
        self.assertIsNone(refs["calcular"]())
        self.assertEqual(refs["mensagem"].cget("text"), "✘ Escolha o cargo de TI.")
        self.digitar(refs, piso="3200")
        self.assertIsNotNone(refs["calcular"]())  # Corrigiu: o erro some
        self.assertEqual(refs["mensagem"].cget("text"), "")

    def test_um_valor_com_erro_nao_e_guardado(self):
        refs = self.abrir()
        self.digitar(refs, piso="abc")
        refs["calcular"]()
        self.assertEqual(ps.campos_salvos()["piso"], "")

    def test_copiar_leva_o_que_esta_na_caixa_inclusive_o_que_voce_completou(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        self.assertFalse(refs["copiar"]("recrutador"))  # Antes de calcular não há o que copiar
        limpar.assert_not_called()
        self.digitar(refs, piso="3200", mediana="3500")
        refs["calcular"]()
        caixa = refs["textos"]["recrutador"]["caixa"]
        editado = self.texto(caixa).replace("[preencha: nome do recrutador]", "Ana").replace("[preencha: empresa]", "Acme")
        caixa.delete("1.0", "end")
        caixa.insert("1.0", editado)
        refs["textos"]["recrutador"]["botao"].invoke()  # O botão Copiar chama o copiar
        limpar.assert_called_once_with()
        anexar.assert_called_once_with(editado)
        self.assertIn("Olá, Ana!", editado)
        self.assertEqual(refs["textos"]["recrutador"]["aviso"].cget("text"), "✔ Copiado")
        self.assertEqual(refs["textos"]["gestor"]["aviso"].cget("text"), "")  # Só o do botão tocado
        self.assertTrue(refs["copiar"]("formulario"))
        self.assertEqual(anexar.call_args[0][0], "3750")
        self.assertFalse(refs["copiar"]("nao_existe"))

    def test_cada_texto_tem_o_seu_botao_copiar_que_leva_o_texto_certo(self):
        _, anexar = self.copiando()
        refs = self.abrir()
        self.digitar(refs, piso="3200", mediana="3500", proposta="3000")
        refs["calcular"]()
        for t in refs["estado"]["resultado"].textos:
            refs["textos"][t.id]["botao"].invoke()
            self.assertEqual(anexar.call_args[0][0], t.corpo.strip(), t.id)
        self.assertEqual(anexar.call_count, len(IDS_DOS_TEXTOS))

    def test_usar_a_faixa_do_app_preenche_a_faixa_com_o_que_o_app_leu(self):
        guardar_anuncios("Analista de Suporte", [2000, 2500, 3000, 3500, 4000, 4500])
        refs = self.abrir()
        self.digitar(refs, piso="3300")
        self.assertEqual(refs["usar_faixa"](), {"minimo": 2000, "mediana": 3250, "maximo": 4500})
        self.assertEqual([refs[n].get() for n in ("minimo", "mediana", "maximo")], ["2000", "3250", "4500"])
        self.assertEqual(refs["piso"].get(), "3300")  # Os números da pessoa ficam como estavam
        self.assertIn("6 anúncios", refs["aviso_faixa"].cget("text"))
        refs["botao_faixa"].invoke()  # O botão chama a função
        self.assertEqual(refs["calcular"]().faixa.base, 3300.0)

    def test_usar_a_faixa_do_app_sem_amostra_avisa_e_nao_mexe_nos_campos(self):
        refs = self.abrir()
        self.digitar(refs, cargo="Desenvolvimento", minimo="111", mediana="222", maximo="333")
        self.assertIsNone(refs["usar_faixa"]())
        self.assertIn("O app ainda não leu nenhum anúncio de “Desenvolvimento”", refs["aviso_faixa"].cget("text"))
        self.assertEqual([refs[n].get() for n in ("minimo", "mediana", "maximo")], ["111", "222", "333"])
        guardar_anuncios("Desenvolvedor Python", [6000, 7000])
        self.assertIsNone(refs["usar_faixa"]())
        self.assertIn("só leu 2 anúncios", refs["aviso_faixa"].cget("text"))
        refs["cargo"].set(pretensao_gui.ESCOLHA)
        self.assertIsNone(refs["usar_faixa"]())
        self.assertEqual(refs["aviso_faixa"].cget("text"), "✘ Escolha o cargo de TI.")

    def test_o_que_voce_digitou_fica_para_a_proxima_vez_menos_o_salario_atual(self):
        refs = self.abrir()
        self.digitar(refs, cargo="Infraestrutura e redes", piso="4800", mediana="5000", maximo="6500", minimo="4000", atual="3999", proposta="4500")
        refs["regime"].set("PJ")
        refs["variaveis"]["saude"].set(True)
        refs["variaveis"]["equipamento"].set(True)
        refs["calcular"]()
        refs["fechar"]()
        outra = self.abrir()
        self.assertEqual((outra["cargo"].get(), outra["regime"].get()), ("Infraestrutura e redes", "PJ"))
        self.assertEqual([outra[n].get() for n in ("minimo", "mediana", "maximo", "piso", "atual", "proposta")], ["4000", "5000", "6500", "4800", "", "4500"])
        self.assertEqual([i for i, v in outra["variaveis"].items() if v.get()], ["saude", "equipamento"])
        self.assertEqual(refs["estado"]["resultado"].regime, "PJ")
        self.assertNotIn("3999", cand_db.meta_obter(ps.CHAVE_CAMPOS))

    def test_limpar_apaga_os_campos_e_o_que_estava_guardado(self):
        refs = self.abrir()
        self.digitar(refs, piso="4800", mediana="5000", proposta="4500", atual="3999")
        refs["variaveis"]["plr"].set(True)
        refs["regime"].set("PJ")
        refs["calcular"]()
        self.assertTrue(self.visiveis(refs))
        refs["botao_limpar"].invoke()
        self.assertEqual((refs["cargo"].get(), refs["regime"].get()), (pretensao_gui.ESCOLHA, "CLT"))
        self.assertEqual([refs[n].get() for n in ("minimo", "mediana", "maximo", "piso", "atual", "proposta")], [""] * 6)
        self.assertEqual([v.get() for v in refs["variaveis"].values()], [False] * 8)
        self.assertEqual((self.visiveis(refs), refs["frase"].cget("text"), refs["estado"]["resultado"]), ([], pretensao_gui.DICA, None))
        self.assertEqual(ps.campos_salvos(), TestCamposGuardados.VAZIOS)
        self.assertTrue(refs["mensagem"].cget("text").startswith("Campos limpos."))
        refs["fechar"]()
        self.assertEqual(self.abrir()["cargo"].get(), pretensao_gui.ESCOLHA)

    def test_as_caixinhas_mudam_a_lista_do_que_negociar(self):
        refs = self.abrir()
        self.digitar(refs, piso="3200")
        refs["calcular"]()
        self.assertIn("• Home office ou híbrido", self.texto(refs["lista"]))
        refs["caixinhas"]["home_office"].select()
        refs["calcular"]()
        lista = self.texto(refs["lista"])
        self.assertNotIn("• Home office ou híbrido", lista)
        self.assertIn("• Banco de horas", lista)
        self.assertIn("Só o que a proposta ainda não tem:", lista)
        self.assertIn("sindicato da sua categoria", lista)

    def test_enter_em_qualquer_campo_calcula(self):
        refs = self.abrir()
        for nome in ("minimo", "mediana", "maximo", "piso", "atual", "proposta"):
            self.assertTrue(refs[nome]._entry.bind("<Return>"), nome)

    def test_a_janela_nao_grava_nada_ao_abrir_nem_ao_usar_a_faixa(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            refs = self.abrir()
            refs["usar_faixa"]()
            self.digitar(refs, piso="abc")  # E um erro não grava
            refs["calcular"]()


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def blocos(self, tela, tipo):
        return [b for b in tela["blocos"] if b["t"] == tipo]

    def valores(self, tela):
        return {b["nome"]: b["valor"] for b in self.blocos(tela, "campo")}

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)

    def estado(self, cargo="suporte_n1", regime="CLT", marcados=()):
        return {"c": cargo, "r": regime, "b": list(marcados)}

    def agir(self, acao="calcular", dados=None, **campos):
        return celular.validar(celular_pretensao.agir(acao, self.estado() if dados is None else dados, campos))

    def selecionado(self, tela, indice):
        """Os nomes dos botões do bloco de opções número `indice`, com o ✔ de quem está escolhido."""
        return [i["rotulo"] for i in self.blocos(tela, "opcoes")[indice]["itens"]]

    def test_a_funcao_tem_o_que_o_motor_pede(self):
        self.assertTrue(re.fullmatch(r"[a-z0-9_]{1,30}", celular_pretensao.ID))
        self.assertEqual(celular_pretensao.ID, "pretensao")
        self.assertTrue(celular_pretensao.TITULO.startswith("🏷 "))
        self.assertGreater(len(celular_pretensao.RESUMO), 25)
        self.assertEqual(list(inspect.signature(celular_pretensao.abrir).parameters), [])
        self.assertEqual(list(inspect.signature(celular_pretensao.agir).parameters), ["acao", "dados", "campos"])

    def test_abre_com_cargo_regime_campos_caixinhas_e_botoes(self):
        tela = celular.validar(celular_pretensao.abrir())
        self.assertEqual(tela["titulo"], celular_pretensao.TITULO)
        self.assertFalse(tela["manter"])
        self.assertEqual(self.selecionado(tela, 0), [c.nome for c in ps.CARGOS])  # Nenhum escolhido ainda
        self.assertEqual(self.selecionado(tela, 1), ["✔ CLT", "PJ"])
        self.assertEqual(set(self.valores(tela)), set(celular_pretensao.CAMPOS))
        self.assertEqual(set(self.valores(tela).values()), {""})
        self.assertEqual([b["rotulo"] for b in self.blocos(tela, "marca")], [b.nome for b in ps.BENEFICIOS])
        self.assertEqual({b["marcado"] for b in self.blocos(tela, "marca")}, {False})
        self.assertEqual([b["acao"] for b in self.blocos(tela, "botao")], ["faixa_app", "calcular"])
        self.assertEqual({i["acao"] for i in self.blocos(tela, "opcoes")[0]["itens"]}, {"cargo"})
        self.assertEqual({i["acao"] for i in self.blocos(tela, "opcoes")[1]["itens"]}, {"regime"})
        self.assertIn("não inventa nada", self.textos(tela))
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_o_estado_vai_e_volta_nos_botoes(self):
        tela = self.agir("cargo", self.estado(cargo="dev", marcados=["vr_va"]), piso="3200", mediana="3500")
        self.assertTrue(tela["manter"])
        self.assertEqual([r for r in self.selecionado(tela, 0) if r.startswith("✔")], ["✔ Desenvolvimento"])
        self.assertEqual({(self.valores(tela)["piso"], self.valores(tela)["mediana"])}, {("3200", "3500")})  # O que estava escrito volta
        for botao in self.blocos(tela, "botao") + self.blocos(tela, "marca") + [i for b in self.blocos(tela, "opcoes") for i in b["itens"]]:
            dados = botao["dados"]
            self.assertTrue({"c", "r", "b"} <= set(dados), dados)  # Todo botão leva cargo, regime e caixinhas
            if botao["acao"] in ("faixa_app", "calcular", "marcar"):
                self.assertEqual((dados["c"], dados["r"], dados["b"]), ("dev", "CLT", ["vr_va"]))
        tela = self.agir("regime", {"c": "dev", "r": "PJ", "b": []})
        self.assertEqual([r for r in self.selecionado(tela, 1) if r.startswith("✔")], ["✔ PJ"])

    def test_marcar_e_desmarcar_uma_caixinha(self):
        tela = self.agir("marcar", {**self.estado(marcados=["saude"]), "id": "plr", "marcada": True})
        self.assertEqual({b["rotulo"] for b in self.blocos(tela, "marca") if b["marcado"]}, {"Plano de saúde", "PLR ou bônus"})
        self.assertTrue(tela["manter"])
        marca = next(b for b in self.blocos(tela, "marca") if b["rotulo"] == "PLR ou bônus")
        self.assertEqual(marca["dados"]["b"], ["plr" if False else "saude", "plr"])  # Na ordem das caixinhas
        tela = self.agir("marcar", {**self.estado(marcados=["saude", "plr"]), "id": "saude", "marcada": False})
        self.assertEqual({b["rotulo"] for b in self.blocos(tela, "marca") if b["marcado"]}, {"PLR ou bônus"})
        tela = self.agir("marcar", {**self.estado(marcados=["saude"]), "id": "saude", "marcada": True})  # Marcar de novo o que já está marcado
        self.assertEqual([b["rotulo"] for b in self.blocos(tela, "marca") if b["marcado"]], ["Plano de saúde"])

    def test_usar_a_faixa_do_app_no_celular(self):
        guardar_anuncios("Analista de Suporte", [2000, 2500, 3000, 3500, 4000, 4500])
        tela = self.agir("faixa_app", self.estado(), piso="3300")
        self.assertEqual((self.valores(tela)["minimo"], self.valores(tela)["mediana"], self.valores(tela)["maximo"], self.valores(tela)["piso"]),
                         ("2000", "3250", "4500", "3300"))
        aviso = self.blocos(tela, "aviso")[0]
        self.assertTrue(aviso["ok"])
        self.assertIn("6 anúncios", aviso["texto"])
        self.assertTrue(tela["manter"])
        self.assertIn("faixa_app", [b["acao"] for b in tela["blocos"] if b["t"] == "botao"])

    def test_usar_a_faixa_do_app_sem_amostra_avisa_e_deixa_os_campos(self):
        tela = self.agir("faixa_app", self.estado(cargo="dados"), minimo="111", mediana="222")
        aviso = self.blocos(tela, "aviso")[0]
        self.assertFalse(aviso["ok"])
        self.assertIn("O app ainda não leu nenhum anúncio de “Dados e BI”", aviso["texto"])
        self.assertEqual((self.valores(tela)["minimo"], self.valores(tela)["mediana"], self.valores(tela)["maximo"]), ("111", "222", ""))
        sem_cargo = self.agir("faixa_app", self.estado(cargo=""))
        self.assertEqual((self.blocos(sem_cargo, "aviso")[0]["ok"], self.blocos(sem_cargo, "aviso")[0]["texto"]), (False, "Escolha o cargo de TI."))

    def test_calcular_mostra_a_faixa_a_conta_a_lista_e_os_textos_para_copiar(self):
        tela = self.agir("calcular", self.estado(marcados=["vr_va"]), piso="3200", mediana="3500", maximo="5000", proposta="3000", atual="2800")
        self.assertFalse(tela["manter"])
        aviso = self.blocos(tela, "aviso")[0]
        self.assertTrue(aviso["ok"])
        self.assertEqual(aviso["texto"], ps.frase_da_faixa(padrao()))
        texto = self.textos(tela)
        for esperado in ("A proposta de R$ 3.000 está abaixo da faixa", "Contraproposta sugerida: R$ 3.600 por mês", "A conta passo a passo:",
                         "Só o que a proposta ainda não tem:", "• Plano de saúde:", "Antes de responder:"):
            self.assertIn(esperado, texto)
        self.assertNotIn("• VR ou VA", texto)  # A proposta já tem VR ou VA
        self.assertNotIn("2.800", texto)  # O salário atual nunca aparece
        campos = {b["nome"]: b for b in self.blocos(tela, "campo")}
        self.assertEqual(list(campos), [f"texto_{i}" for i in IDS_DOS_TEXTOS])
        self.assertEqual(campos["texto_formulario"]["valor"], "3750")
        self.assertEqual([b["campo"] for b in self.blocos(tela, "copiar")], list(campos))  # Cada texto com o seu Copiar, que leva o que estiver escrito
        for b in self.blocos(tela, "copiar"):
            self.assertEqual(b["rotulo"], "📋 Copiar este texto")
            self.assertEqual(b["texto"], "")
        self.assertIn("[preencha: nome do recrutador]", campos["texto_recrutador"]["valor"])
        self.assertEqual([b["acao"] for b in self.blocos(tela, "botao")], ["abrir", "abrir"])  # Voltar, em cima e embaixo
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertLessEqual(max(b["linhas"] for b in campos.values()), 12)

    def test_calcular_sem_proposta_nao_traz_o_email_de_contraproposta(self):
        tela = self.agir("calcular", self.estado(), piso="3200", mediana="3500")
        self.assertNotIn("texto_contraproposta", [b["nome"] for b in self.blocos(tela, "campo")])
        self.assertEqual(len(self.blocos(tela, "campo")), 6)

    def test_sem_piso_nem_mediana_a_tela_pede_o_que_falta(self):
        tela = self.agir("calcular", self.estado(), maximo="5000", proposta="3000")
        aviso = self.blocos(tela, "aviso")[0]
        self.assertFalse(aviso["ok"])
        self.assertIn("Falta o seu piso", aviso["texto"])
        self.assertNotIn("A conta passo a passo", self.textos(tela))
        self.assertEqual({b["nome"]: b["valor"] for b in self.blocos(tela, "campo")}["texto_formulario"], "[preencha: valor]")

    def test_erro_de_digitacao_vira_aviso_e_guarda_o_que_voce_escreveu(self):
        tela = self.agir("calcular", self.estado(marcados=["plr"]), piso="três mil", mediana="3500", proposta="3000", atual="2800")
        aviso = self.blocos(tela, "aviso")[0]
        self.assertFalse(aviso["ok"])
        self.assertTrue(aviso["texto"].startswith("Piso: escreva só números"))
        self.assertEqual({k: v for k, v in self.valores(tela).items() if v}, {"piso": "três mil", "mediana": "3500", "proposta": "3000", "atual": "2800"})
        self.assertTrue(tela["manter"])
        self.assertEqual([b["rotulo"] for b in self.blocos(tela, "marca") if b["marcado"]], ["PLR ou bônus"])
        self.assertEqual(ps.campos_salvos()["piso"], "")  # Erro não é guardado
        sem_cargo = self.agir("calcular", self.estado(cargo=""), piso="3200")
        self.assertEqual(self.blocos(sem_cargo, "aviso")[0]["texto"], "Escolha o cargo de TI.")

    def test_o_aviso_fica_junto_do_botao_que_o_usuario_tocou(self):
        """A página continua na mesma altura (manter): um aviso lá no alto ficaria fora da tela."""
        erro = self.agir("calcular", self.estado(), piso="abc")["blocos"]
        posicao = next(i for i, b in enumerate(erro) if b["t"] == "aviso")
        self.assertEqual(erro[posicao + 1]["acao"], "calcular")
        faixa = self.agir("faixa_app", self.estado(cargo="dados"))["blocos"]
        posicao = next(i for i, b in enumerate(faixa) if b["t"] == "aviso")
        self.assertEqual(faixa[posicao - 1]["acao"], "faixa_app")

    def test_o_que_voce_digitou_fica_no_pc_para_a_proxima_vez_menos_o_salario_atual(self):
        self.agir("calcular", self.estado(cargo="infra", regime="PJ", marcados=["saude", "equipamento"]), minimo="4000", mediana="5000", maximo="6500",
                  piso="4800", proposta="4500", atual="3999")
        self.assertEqual(ps.campos_salvos(), {"cargo": "infra", "regime": "PJ", "minimo": "4000", "mediana": "5000", "maximo": "6500", "piso": "4800",
                                              "proposta": "4500", "beneficios": ["saude", "equipamento"]})
        tela = celular.validar(celular_pretensao.abrir())
        self.assertEqual([r for r in self.selecionado(tela, 0) if r.startswith("✔")], ["✔ Infraestrutura e redes"])
        self.assertEqual(self.selecionado(tela, 1), ["CLT", "✔ PJ"])
        self.assertEqual(self.valores(tela), {"minimo": "4000", "mediana": "5000", "maximo": "6500", "piso": "4800", "atual": "", "proposta": "4500"})
        self.assertEqual([b["rotulo"] for b in self.blocos(tela, "marca") if b["marcado"]], ["Plano de saúde", "Equipamento fornecido"])
        self.assertNotIn("3999", cand_db.meta_obter(ps.CHAVE_CAMPOS))
        voltar = celular.validar(celular_pretensao.agir("abrir", {}, {}))  # O botão "Mudar os números" volta com o que foi guardado
        self.assertEqual(self.valores(voltar)["piso"], "4800")

    def test_o_celular_so_grava_os_campos_guardados_e_so_ao_calcular(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            celular_pretensao.abrir()
            for acao in ("cargo", "regime", "faixa_app", "marcar"):
                dados = {**self.estado(), "id": "plr", "marcada": True} if acao == "marcar" else self.estado()
                celular_pretensao.agir(acao, dados, {"piso": "3200"})
            celular_pretensao.agir("calcular", self.estado(), {"piso": "abc"})  # Erro: nada a guardar
            celular_pretensao.agir("calcular", self.estado(cargo=""), {"piso": "3200"})
            with self.assertRaises(AssertionError):  # O cálculo certo guarda, e é o único
                celular_pretensao.agir("calcular", self.estado(), {"piso": "3200"})

    def test_nada_e_cortado_pelo_motor_de_telas(self):
        """O motor corta rótulo de campo em 120 letras e texto em 6000 sem avisar: a conferência é no que o adaptador monta."""
        casos = (("abrir", None, {}), ("cargo", None, {"piso": "3200"}), ("faixa_app", None, {}),
                 ("calcular", self.estado(marcados=[b.id for b in ps.BENEFICIOS]), {"piso": "3200", "mediana": "3500", "maximo": "5000", "proposta": "3000", "atual": "2800"}),
                 ("calcular", self.estado(regime="PJ"), {"piso": "4000", "proposta": "9000"}), ("calcular", self.estado(), {"piso": "x" * 6000}))
        for acao, dados, campos in casos:
            bruta = celular_pretensao.abrir() if acao == "abrir" else celular_pretensao.agir(acao, self.estado() if dados is None else dados, campos)
            self.assertLessEqual(len(bruta["blocos"]), celular.MAX_BLOCOS, acao)
            for b in bruta["blocos"]:
                if b["t"] in ("texto", "campo"):
                    self.assertLessEqual(len(b.get("texto", b.get("valor"))), celular.MAX_TEXTO, (acao, b))
                if b["t"] in ("campo", "botao", "copiar", "marca"):
                    self.assertLessEqual(len(b["rotulo"]), celular.MAX_ROTULO, (acao, b))
            self.assertEqual(celular.validar(bruta)["blocos"], bruta["blocos"], acao)  # Nada mudou ao passar pelo motor

    def test_acao_desconhecida_volta_ao_comeco_sem_precisar_de_dados(self):
        for acao in ("abrir", "outra_coisa", "calcularx"):
            tela = celular.validar(celular_pretensao.agir(acao, {}, {"piso": "9999"}))
            self.assertEqual(self.valores(tela)["piso"], "", acao)
            self.assertEqual(len(self.blocos(tela, "marca")), 8)

    def test_entrada_hostil_nao_derruba_a_tela(self):
        for dados in ({"c": "astronauta"}, {"c": ["dev"]}, {"r": "MEI"}, {"b": "vr_va"}, {"b": ["vale_tudo"]}, {"b": [["vr_va"]]}, {"b": [3]}, {"b": [None]},
                      {"c": {"a": 1}}, {"r": None}):
            for acao in ("cargo", "regime", "faixa_app", "calcular", "marcar"):
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    celular_pretensao.agir(acao, {**dados, "id": "plr", "marcada": True}, {})
        for dados in ({"id": "vale_tudo", "marcada": True}, {"id": "plr"}, {"id": "plr", "marcada": "sim"}, {"id": "plr", "marcada": 1}, {"id": ["plr"], "marcada": True}):
            with self.assertRaises(ValueError, msg=dados):
                celular_pretensao.agir("marcar", {**self.estado(), **dados}, {})
        repetidas = self.agir("cargo", {"c": "dev", "r": "CLT", "b": ["vr_va"] * 9})  # Caixinha repetida vale uma vez só e volta limpa nos botões
        self.assertEqual([b["rotulo"] for b in self.blocos(repetidas, "marca") if b["marcado"]], ["VR ou VA"])
        self.assertEqual(self.blocos(repetidas, "botao")[0]["dados"]["b"], ["vr_va"])
        tela = self.agir(piso="x" * 6000, mediana="9" * 6000, proposta="-" * 500, atual="<b>1</b>", minimo="1;DROP TABLE meta", maximo="1e9")
        self.assertFalse(self.blocos(tela, "aviso")[0]["ok"])
        self.assertLess(len(self.blocos(tela, "aviso")[0]["texto"]), 300)
        celular.validar(celular_pretensao.agir("calcular", self.estado(), {"piso": 5000, "mediana": None}))  # Número pronto também é lido, mesmo fora do combinado

    def test_o_tocar_pelo_motor_segue_o_combinado_quando_a_funcao_for_ligada(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_pretensao",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["pretensao"])
            lista = next(b for b in celular.agir("")["blocos"] if b["t"] == "opcoes")  # A lista começa com a lupa: acha o bloco pelo tipo
            self.assertIn(celular_pretensao.TITULO, [i["rotulo"] for i in lista["itens"]])
            tela = celular.agir("pretensao", "calcular", self.estado(), {"piso": "3200", "mediana": "3500"})
            self.assertIn("R$ 3.500 a R$ 4.000", self.textos(tela))
            self.assertEqual(self.selecionado(celular.agir("pretensao"), 1), ["✔ CLT", "PJ"])  # "abrir" vem sem dados
            with self.assertRaises(ValueError):
                celular.agir("pretensao", "Ação Ruim", {}, {})
            with self.assertRaises(ValueError):
                celular.agir("pretensao", "cargo", {"c": "astronauta"}, {})
        celular._cache["modulos"] = None  # Volta a carregar a lista de verdade na próxima


if __name__ == "__main__":
    unittest.main()
