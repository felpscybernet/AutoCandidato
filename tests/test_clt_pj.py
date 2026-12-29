"""Comparador CLT × PJ: leitura dos valores digitados, contas conferidas à mão (com números redondos e com as tabelas de 2026), as duas direções, a
volta que devolve o valor de partida, entradas inválidas, premissas no banco do app (e só elas), a janela escondida e a página do celular.
Tudo local: pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import os
import re
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_clt_pj as celular_clt_pj
import modules.celular_telas as celular
import modules.clt_pj as cp
import modules.clt_pj_gui as clt_pj_gui
import modules.salario_liquido as liquido

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
PREMISSAS_REDONDAS = cp.Premissas(imposto=10.0, contador=100.0, meses=12.0, gastos=200.0)


def noventa_por_cento(pagamento, *argumentos, **nomeados):
    """O líquido trocado por 90% do bruto (INSS e IR de mentira): a conta fica com números redondos para conferir à mão."""
    return {"liquido": pagamento * 0.9}


def tabelas_de_mentira():
    return mock.patch.object(liquido, "estimar", side_effect=noventa_por_cento)


class TestLeitura(unittest.TestCase):
    def test_os_jeitos_de_escrever_um_valor(self):
        casos = {"5000": 5000.0, "5.000": 5000.0, "5.000,50": 5000.5, "5000,5": 5000.5, "5000.50": 5000.5, "R$ 5.000,00": 5000.0, "  R$5000 ": 5000.0,
                 "1.234.567,89": 1234567.89, "0": 0.0, "0,5": 0.5, "12.5": 12.5, "10.000.000": 10_000_000.0, "R$\t7,25\n": 7.25}
        for texto, esperado in casos.items():
            self.assertEqual(cp.ler_valor(texto, "x"), esperado, repr(texto))
        self.assertEqual((cp.ler_valor(5000, "x"), cp.ler_valor(5000.5, "x"), cp.ler_valor(0, "x")), (5000.0, 5000.5, 0.0))

    def test_vazio_vale_o_padrao_e_sem_padrao_e_erro(self):
        for vazio in ("", "   ", "\n", None):
            self.assertEqual(cp.ler_valor(vazio, "x", 7.0), 7.0)
            self.assertEqual(cp.ler_valor(vazio, "x", 0.0), 0.0)  # O zero também é um padrão
            with self.assertRaises(cp.ErroComparador) as erro:
                cp.ler_valor(vazio, "Salário bruto do CLT")
            self.assertEqual(str(erro.exception), "Salário bruto do CLT: escreva um valor.")

    def test_recusa_negativo_texto_e_o_formato_ambiguo(self):
        for texto in ("-5", "-0,5", " - 5", "-R$ 5"):
            with self.assertRaises(cp.ErroComparador, msg=texto) as erro:
                cp.ler_valor(texto, "Contador")
            self.assertIn("não pode ser negativo", str(erro.exception))
        for texto in ("abc", "5000 reais", "5,000.50", "1.2.3", "1,2,3", "5000,555", "1e5", "0x10", "5..0", ",5", ".5", "٣", "R$", "5000,"):
            with self.assertRaises(cp.ErroComparador, msg=texto) as erro:
                cp.ler_valor(texto, "Contador")
            self.assertIn("Contador: escreva só números, como 5.000,00", str(erro.exception))
        for ruim in (True, False, float("nan"), float("inf"), [5], {"a": 1}, b"5"):
            with self.assertRaises(cp.ErroComparador, msg=repr(ruim)):
                cp.ler_valor(ruim, "x", 1.0)
        for pronto in (-1, -0.01, -5000.5):  # Número pronto (não texto) negativo também diz "negativo", e não só "fora do limite"
            with self.assertRaises(cp.ErroComparador, msg=pronto) as erro:
                cp.ler_valor(pronto, "Contador")
            self.assertEqual(str(erro.exception), "Contador não pode ser negativo.")
        self.assertTrue(issubclass(cp.ErroComparador, ValueError))

    def test_limites(self):
        self.assertEqual(cp.ler_valor("10.000.000", "x"), cp.MAXIMO)
        with self.assertRaises(cp.ErroComparador) as erro:
            cp.ler_valor("10.000.001", "Nota do PJ")
        self.assertIn("o maior valor aceito é 10.000.000", str(erro.exception))
        with self.assertRaises(cp.ErroComparador) as erro:
            cp.ler_valor("0", "Nota do PJ", minimo=0.01)
        self.assertEqual(str(erro.exception), "Nota do PJ: o menor valor aceito é 0,01.")

    def test_texto_enorme_nao_estoura_a_mensagem(self):
        with self.assertRaises(cp.ErroComparador) as erro:
            cp.ler_valor("9" * 6000, "Nota do PJ")  # Passa do máximo, mas só com o rótulo e o limite na mensagem
        self.assertLess(len(str(erro.exception)), 200)
        with self.assertRaises(cp.ErroComparador) as erro:
            cp.ler_valor("x" * 6000, "Nota do PJ")
        self.assertLess(len(str(erro.exception)), 200)

    def test_premissas_vazias_valem_o_padrao_e_os_limites_valem(self):
        self.assertEqual(cp.ler_premissas(), cp.PADRAO)
        self.assertEqual(cp.PADRAO, cp.Premissas(6.0, 200.0, 11.0, 0.0))
        self.assertEqual(cp.ler_premissas("0", "0", "12", "0"), cp.Premissas(0.0, 0.0, 12.0, 0.0))
        self.assertEqual(cp.ler_premissas("50", "", "1"), cp.Premissas(50.0, 200.0, 1.0, 0.0))
        for ruim in (("51", "", "", ""), ("-1", "", "", ""), ("abc", "", "", ""), ("", "-1", "", ""), ("", "x", "", ""), ("", "", "0", ""), ("", "", "13", ""),
                     ("", "", "-2", ""), ("", "", "onze", ""), ("", "", "", "-5"), ("", "", "", "x")):
            with self.assertRaises(cp.ErroComparador, msg=ruim):
                cp.ler_premissas(*ruim)

    def test_campo_com_virgula_e_sem_zeros_a_toa(self):
        for valor, texto in ((6.0, "6"), (200.0, "200"), (5000.5, "5000,5"), (0.0, "0"), (10.0, "10"), (100.0, "100"), (7.25, "7,25"), (11.0, "11")):
            self.assertEqual(cp.formatar_campo(valor), texto)
            self.assertEqual(cp.ler_valor(texto, "x"), valor)  # O que a tela escreve, a tela lê de volta


class TestContasConferidasAMao(unittest.TestCase):
    def test_conta_redonda_com_o_liquido_de_90_por_cento_ida(self):
        # CLT de R$ 5.000 com R$ 1.000 de benefícios por mês e R$ 5.600 de PLR. Líquido de mentira = 90%.
        with tabelas_de_mentira():
            r = cp.clt_para_pj(5000, 1000, 5600, PREMISSAS_REDONDAS)
        c = r.clt
        self.assertEqual((c.mensal, c.decimo), (4500.0, 4500.0))  # 90% de 5.000
        self.assertEqual(c.terco, 1500.0)  # Férias de 5.000 + 1/3 = 6.666,67; 90% = 6.000; menos o salário líquido de 4.500
        self.assertEqual(c.cai, 65600.0)  # 12 × 4.500 + 4.500 (13º) + 1.500 + 5.600 de PLR
        self.assertEqual(c.fgts, 5200.0)  # 8% de (12 × 5.000 + 5.000)
        self.assertEqual(c.beneficios, 12000.0)  # 12 × 1.000
        self.assertEqual(c.total, 82800.0)  # 65.600 + 5.200 + 12.000
        self.assertEqual(c.retido, 6666.67)  # 13 × 5.000 + 1.666,67 de 1/3 menos o que caiu na conta (60.000)
        # PJ: nota × 12 × (1 − 10%) − 12 × 100 de contador − 12 × 200 de gastos = 82.800  =>  nota = 86.400 / 10,8
        self.assertEqual(r.nota, 8000.0)
        self.assertEqual((r.pj.notas, r.pj.imposto, r.pj.contador, r.pj.gastos, r.pj.sobra), (96000.0, 9600.0, 1200.0, 2400.0, 82800.0))
        self.assertEqual(cp.frase(r), "Para valer o mesmo que o CLT, a nota PJ precisa ser de R$ 8.000,00 por mês (60,0% a mais que o bruto).")

    def test_conta_redonda_com_o_liquido_de_90_por_cento_volta(self):
        with tabelas_de_mentira():
            r = cp.pj_para_clt(8000, 1000, 5600, PREMISSAS_REDONDAS)
        # PJ: 8.000 × 12 = 96.000; menos 9.600 de imposto, 1.200 de contador e 2.400 de gastos = 82.800 por ano.
        self.assertEqual(r.pj.sobra, 82800.0)
        # CLT: 13,04 × salário (12 salários, 13º e 1/3 líquidos a 90% = 12 × S, mais FGTS de 1,04 × S) + 12.000 + 5.600 = 82.800  =>  S = 5.000
        self.assertEqual(r.bruto, 5000.0)
        self.assertEqual(r.clt.total, 82800.0)
        self.assertEqual(cp.frase(r), "Essa nota PJ equivale a um CLT bruto de R$ 5.000,00 por mês (a nota é 60,0% a mais que o bruto).")

    def test_clt_de_3000_com_as_tabelas_de_2026(self):
        # INSS de 3.000: 7,5% de 1.621,00 = 121,575 + 9% de (2.902,84 − 1.621,00) = 115,3656 + 12% de (3.000 − 2.902,84) = 11,6592 => 248,5998 = 248,60.
        # IR: até R$ 5.000 não paga (2026). Líquido: 3.000 − 248,60 = 2.751,40; o 13º é igual.
        # Férias: 3.000 + 1/3 = 4.000. INSS: 121,575 + 115,3656 + 12% de (4.000 − 2.902,84) = 131,6592 => 368,5998 = 368,60. Líquido 3.631,40.
        # O 1/3 líquido é 3.631,40 − 2.751,40 = 880,00. Cai na conta: 13 × 2.751,40 + 880 = 36.648,20. FGTS: 8% de 13 × 3.000 = 3.120.
        c = cp.clt_do_ano(3000)
        self.assertEqual((c.mensal, c.decimo, c.terco, c.cai, c.fgts, c.beneficios, c.total), (2751.4, 2751.4, 880.0, 36648.2, 3120.0, 0, 39768.2))
        self.assertEqual(c.retido, 3351.8)  # 13 × 3.000 + 1.000 − 36.648,20
        # PJ com as premissas padrão (6%, R$ 200 e 11 meses): nota × 11 × 0,94 − 2.400 = 39.768,20  =>  nota = 42.168,20 / 10,34 = 4.078,1625
        r = cp.clt_para_pj(3000)
        self.assertEqual(r.nota, 4078.16)
        self.assertEqual((r.pj.notas, r.pj.imposto, r.pj.contador, r.pj.sobra), (44859.76, 2691.59, 2400.0, 39768.17))  # 4.078,16 × 11; 6% disso
        self.assertEqual(cp.frase(r), "Para valer o mesmo que o CLT, a nota PJ precisa ser de R$ 4.078,16 por mês (35,9% a mais que o bruto).")

    def test_clt_de_4000_tem_imposto_de_renda_nas_ferias(self):
        # Férias de 4.000 + 1/3 = 5.333,33: INSS 548,18; como passa de R$ 5.000 o IR existe: base 5.333,33 − 607,20 (desconto simplificado, maior que o INSS)
        # = 4.726,13; 27,5% = 1.299,69 − 908,73 = 390,96; redução de 2026: 978,62 − 0,133145 × 5.333,33 = 268,51; IR = 122,44; líquido 4.662,71.
        # Salário de 4.000: INSS 368,60, líquido 3.631,40. O 1/3 líquido: 4.662,71 − 3.631,40 = 1.031,31.
        c = cp.clt_do_ano(4000)
        self.assertEqual((c.mensal, c.terco), (3631.4, 1031.31))
        self.assertEqual((c.cai, c.fgts, c.total), (48239.51, 4160.0, 52399.51))  # 13 × 3.631,40 + 1.031,31; 8% de 52.000

    def test_o_liquido_e_o_do_salario_liquido_em_varias_faixas(self):
        for bruto in (1621, 2000, 3000, 5000, 6500, 7350, 9000, 20000):
            c = cp.clt_do_ano(bruto)
            mensal = liquido.estimar(bruto)["liquido"]
            self.assertEqual((c.mensal, c.decimo), (mensal, mensal), bruto)
            self.assertAlmostEqual(c.terco, liquido.estimar(bruto * 4 / 3)["liquido"] - mensal, places=2)
            self.assertAlmostEqual(c.cai + c.retido, 13 * bruto + bruto / 3, delta=0.011)  # O que cai na conta mais o retido é o bruto de 12 salários, 13º e 1/3
            self.assertAlmostEqual(c.total, c.cai + c.fgts + c.beneficios, places=2)

    def test_beneficios_plr_e_gastos_entram_na_conta(self):
        base = cp.clt_para_pj(3000)
        # Benefícios de R$ 500 por mês e PLR de R$ 3.000: o CLT passa de 39.768,20 para 39.768,20 + 6.000 + 3.000 = 48.768,20
        r = cp.clt_para_pj(3000, 500, 3000)
        self.assertEqual(r.clt.total, 48768.2)
        self.assertEqual(r.nota, round((39768.20 + 6000 + 3000 + 2400) / 10.34, 2))
        self.assertGreater(r.nota, base.nota)
        # R$ 300 por mês de benefícios que só o PJ paga: mais 3.600 por ano que a nota precisa cobrir
        r = cp.clt_para_pj(3000, premissas=cp.Premissas(6.0, 200.0, 11.0, 300.0))
        self.assertEqual(r.nota, round((39768.20 + 2400 + 3600) / 10.34, 2))

    def test_cada_premissa_muda_a_nota_do_jeito_certo(self):
        total = 39768.20  # CLT de 3.000
        casos = {cp.Premissas(0.0, 0.0, 12.0, 0.0): total / 12, cp.Premissas(0.0, 200.0, 11.0, 0.0): (total + 2400) / 11,
                 cp.Premissas(15.0, 0.0, 12.0, 0.0): total / (12 * 0.85), cp.Premissas(6.0, 500.0, 10.0, 0.0): (total + 6000) / (10 * 0.94)}
        for premissas, esperado in casos.items():
            self.assertAlmostEqual(cp.clt_para_pj(3000, premissas=premissas).nota, esperado, delta=0.006, msg=str(premissas))

    def test_os_numeros_da_tela_fecham(self):
        for bruto, beneficios, plr in ((3000, 0, 0), (4000, 800, 2500), (12000, 1500, 20000)):
            ida = cp.clt_para_pj(bruto, beneficios, plr)
            for r in (ida, cp.pj_para_clt(ida.nota, beneficios, plr)):
                c, p = r.clt, r.pj
                self.assertAlmostEqual(c.cai, 13 * c.mensal + c.terco + c.plr, places=2)
                self.assertAlmostEqual(c.total, c.cai + c.fgts + c.beneficios, places=2)
                self.assertAlmostEqual(p.sobra, p.notas - p.imposto - p.contador - p.gastos, places=2)
                self.assertAlmostEqual(p.sobra, c.total, delta=0.2)  # Os dois lados valem o mesmo, com a folga de centavos da nota e do salário

    def test_o_total_do_clt_so_cresce_com_o_salario(self):
        anterior, salario = -1.0, 100.0
        while salario < 40000:
            total = cp.clt_do_ano(salario, 300, 1000).total
            self.assertGreaterEqual(total, anterior - 0.02, salario)  # Os centavos do INSS e do IR dão no máximo um tremor de 2 centavos
            anterior, salario = total, salario + 41.3
        self.assertGreater(cp.clt_do_ano(40000).total, cp.clt_do_ano(20000).total)


class TestVoltaEReciprocidade(unittest.TestCase):
    def test_a_volta_de_uma_nota_conhecida_cai_entre_dois_salarios_conferidos_a_mao(self):
        # Com as premissas padrão, a nota de R$ 5.000 deixa 5.000 × 11 × 0,94 − 2.400 = 49.300 por ano. O CLT de 3.000 vale 39.768,20 e o de 4.000
        # vale 52.399,51 (contas acima): o salário que iguala está entre os dois.
        r = cp.pj_para_clt(5000)
        self.assertEqual(r.pj.sobra, 49300.0)
        self.assertTrue(3000 < r.bruto < 4000)
        self.assertAlmostEqual(r.clt.total, 49300.0, delta=0.2)  # Um centavo no salário mexe uns 13 centavos no total
        self.assertGreater(cp.clt_do_ano(r.bruto + 0.02).total, 49300.0)

    def test_ida_e_volta_devolvem_o_salario_de_partida_dentro_de_centavos(self):
        for premissas in (cp.PADRAO, PREMISSAS_REDONDAS, cp.Premissas(0.0, 0.0, 12.0, 0.0), cp.Premissas(33.0, 800.0, 6.0, 450.0)):
            for beneficios, plr in ((0, 0), (800, 0), (1500, 12000)):
                for bruto in (1412, 1621.5, 2500, 3000, 4999.99, 5000, 5000.01, 6500, 7350, 9000.5, 15000, 40000, 250000):
                    ida = cp.clt_para_pj(bruto, beneficios, plr, premissas)
                    volta = cp.pj_para_clt(ida.nota, beneficios, plr, premissas)
                    self.assertAlmostEqual(volta.bruto, bruto, delta=0.02, msg=f"{bruto} {beneficios} {plr} {premissas}")

    def test_volta_e_ida_devolvem_a_nota_de_partida_dentro_de_centavos(self):
        for premissas in (cp.PADRAO, PREMISSAS_REDONDAS):
            for nota in (3000, 5000, 7777.77, 10000, 25000.5, 90000):
                volta = cp.pj_para_clt(nota, 600, 2000, premissas)
                ida = cp.clt_para_pj(volta.bruto, 600, 2000, premissas)
                self.assertAlmostEqual(ida.nota, nota, delta=0.05, msg=f"{nota} {premissas}")  # O centavo do salário vale uns 1,2 centavo de nota

    def test_as_duas_direcoes_preenchidas_dao_dois_resultados_na_ordem(self):
        ida, volta = cp.comparar(bruto="3000", nota="5.000,00")
        self.assertEqual((ida.direcao, volta.direcao), (cp.IDA, cp.VOLTA))
        self.assertEqual((ida.nota, volta.nota), (4078.16, 5000.0))
        self.assertEqual([r.direcao for r in cp.comparar(bruto="3000")], [cp.IDA])
        self.assertEqual([r.direcao for r in cp.comparar(nota="5000")], [cp.VOLTA])
        self.assertEqual(ida.premissas, volta.premissas)

    def test_salario_gigante_e_pequeno_funcionam(self):
        self.assertEqual(cp.pj_para_clt(cp.MAXIMO).pj.sobra, round(cp.MAXIMO * 11 * 0.94 - 2400, 2))
        self.assertAlmostEqual(cp.pj_para_clt(cp.MAXIMO).clt.total, cp.pj_para_clt(cp.MAXIMO).pj.sobra, delta=0.2)
        self.assertGreater(cp.clt_para_pj(0.01).nota, 0)
        self.assertGreater(cp.pj_para_clt(300).bruto, 0)  # 300 × 11 × 0,94 − 2.400 = 701: ainda cabe um salário pequeno


class TestEntradasInvalidas(unittest.TestCase):
    def erro(self, **campos):
        with self.assertRaises(cp.ErroComparador, msg=campos) as erro:
            cp.comparar(**campos)
        mensagem = str(erro.exception)
        self.assertFalse(re.search(r"could not|invalid|Error|Traceback|float|NaN", mensagem), mensagem)  # Nada de inglês da biblioteca
        self.assertLess(len(mensagem), 300)
        return mensagem

    def test_sem_nada_pede_o_clt_ou_o_pj(self):
        for vazio in ({}, {"bruto": "", "nota": ""}, {"bruto": "  ", "nota": None}, {"beneficios": "500", "plr": "1000"}):
            self.assertEqual(self.erro(**vazio), "Escreva o salário bruto do CLT, a nota do PJ ou os dois.")

    def test_salario_e_nota_negativos_texto_ou_zero(self):
        for ruim in ("-3000", "abc", "0", "0,00", "três mil", "3000 reais", "3,000.00", "10.000.001", "R$"):
            self.assertIn("Salário bruto do CLT", self.erro(bruto=ruim))
            self.assertIn("Nota do PJ", self.erro(nota=ruim))

    def test_beneficios_plr_e_premissas_ruins_dizem_qual_campo_e(self):
        for campo, rotulo in (("beneficios", "Benefícios do CLT"), ("plr", "PLR ou bônus"), ("imposto", "Imposto do PJ"), ("contador", "Contador"),
                              ("meses", "Meses pagos por ano"), ("gastos", "Benefícios do seu bolso no PJ")):
            for ruim in ("-1", "abc", "1.2.3"):
                self.assertIn(rotulo, self.erro(bruto="3000", **{campo: ruim}), (campo, ruim))
        self.assertIn("o maior valor aceito é 50", self.erro(bruto="3000", imposto="51"))
        self.assertIn("o menor valor aceito é 1", self.erro(bruto="3000", meses="0"))
        self.assertIn("o maior valor aceito é 12", self.erro(bruto="3000", meses="13"))

    def test_entrada_ruim_nao_deixa_resultado_pela_metade(self):
        with self.assertRaises(cp.ErroComparador):
            cp.comparar(bruto="3000", nota="abc")  # O CLT estava certo, mas a nota não: nenhum dos dois resultados sai
        with self.assertRaises(cp.ErroComparador):
            cp.comparar(bruto="3000", nota="5000", imposto="abc")

    def test_nota_que_nao_cobre_o_pj_ou_so_cobre_os_beneficios(self):
        mensagem = self.erro(nota="100")  # 100 × 11 × 0,94 − 2.400 = −1.366
        self.assertIn("não cobre nem o imposto, o contador e os gastos", mensagem)
        mensagem = self.erro(nota="3000", beneficios="3000")  # Sobram 28.620 por ano, e só os benefícios valem 36.000
        self.assertIn("nenhum salário CLT ficaria igual", mensagem)
        self.assertIn("R$ 28.620,00", mensagem)
        self.assertIn("R$ 36.000,00", mensagem)
        self.assertIn("nenhum salário CLT ficaria igual", self.erro(nota="3000", plr="40000"))
        cp.comparar(nota="3000", beneficios="2000")  # Já cabe um salário

    def test_valores_prontos_em_vez_de_texto_tambem_sao_conferidos(self):
        for chamada in (lambda: cp.clt_para_pj(-1), lambda: cp.clt_para_pj(0), lambda: cp.clt_para_pj(float("nan")), lambda: cp.clt_para_pj(True),
                        lambda: cp.clt_para_pj(3000, -1), lambda: cp.clt_para_pj(3000, 0, "x"), lambda: cp.pj_para_clt(None), lambda: cp.pj_para_clt(-5)):
            with self.assertRaises(cp.ErroComparador):
                chamada()


class TestTextos(unittest.TestCase):
    def test_a_comparacao_diz_a_mais_ou_a_menos(self):
        self.assertEqual(cp._comparacao(1600, 1000), "60,0% a mais que o bruto")
        self.assertEqual(cp._comparacao(900, 1000), "10,0% a menos que o bruto")
        self.assertEqual(cp._comparacao(1000, 1000), "0,0% a mais que o bruto")
        self.assertEqual(cp._comparacao(1359.4, 1000), "35,9% a mais que o bruto")

    def test_as_frases_usam_reais_em_portugues(self):
        ida, volta = cp.comparar(bruto="3000", nota="5000")
        self.assertEqual(cp.frase(ida), "Para valer o mesmo que o CLT, a nota PJ precisa ser de R$ 4.078,16 por mês (35,9% a mais que o bruto).")
        self.assertRegex(cp.frase(volta), r"^Essa nota PJ equivale a um CLT bruto de R\$ [\d.]+,\d\d por mês \(a nota é \d+,\d% a mais que o bruto\)\.$")
        self.assertEqual(cp.frases([ida, volta]), cp.frase(ida) + "\n" + cp.frase(volta))
        self.assertEqual((cp.titulo(ida), cp.titulo(volta)), ("Oferta CLT de R$ 3.000,00 por mês", "Oferta PJ de R$ 5.000,00 por mês"))

    def test_o_texto_mostra_o_que_cai_na_conta_o_que_nao_passa_pela_mao_e_as_premissas(self):
        texto = cp.texto_do_resultado(cp.comparar(bruto="3000"))
        for esperado in ("CLT por ano: o que cai na sua conta", "Salário líquido de cada mês", "R$ 2.751,40", "13º líquido", "1/3 de férias líquido", "R$ 880,00",
                         "CLT por ano: o que não passa pela sua mão", "FGTS (8% de 12 salários + 13º)", "R$ 3.120,00", "Benefícios (12 meses)", "R$ 39.768,20",
                         "PJ por ano", "(−) Imposto (6% das notas)", "Sobra do PJ por ano", "Premissas usadas (pode mudar)",
                         "Imposto do PJ: 6% das notas (Simples Nacional: confirme com um contador)", "Contador: R$ 200,00 por mês", "Meses pagos por ano: 11",
                         "porque o PJ não recebe nas férias", "FGTS do CLT: 8% do salário e do 13º", "tabelas de 2026", "multa de 40% do FGTS"):
            self.assertIn(esperado, texto)
        self.assertTrue(texto.endswith("É uma estimativa; confirme com um contador. Não é aconselhamento fiscal."))
        self.assertEqual(texto.count("Premissas usadas"), 1)

    def test_com_as_duas_direcoes_as_premissas_aparecem_uma_vez_e_o_aviso_no_fim(self):
        texto = cp.texto_do_resultado(cp.comparar(bruto="3000", nota="5000"))
        self.assertEqual((texto.count("Premissas usadas"), texto.count("É uma estimativa"), texto.count("▶ Oferta")), (1, 1, 2))
        sem_frases = cp.texto_do_resultado(cp.comparar(bruto="3000"), com_frases=False)
        self.assertNotIn("Para valer o mesmo", sem_frases)
        self.assertTrue(sem_frases.startswith("▶ Oferta CLT"))

    def test_as_linhas_cabem_na_caixa_de_texto_da_janela(self):
        for r in cp.comparar(bruto="123456,78", nota="999.999,99", beneficios="12000", plr="1.234.567", gastos="99999"):
            for nome, linhas in cp.grupos(r):
                for rotulo, valor in linhas:
                    self.assertLessEqual(len(rotulo), 40, rotulo)
                    self.assertLessEqual(len(valor), 16, valor)
        for linha in cp.texto_do_resultado(cp.comparar(bruto="3000", nota="5000")).split("\n"):
            if linha.startswith("  ") and "R$" in linha and ":" not in linha:
                self.assertLessEqual(len(linha), 60, linha)

    def test_as_premissas_mostram_o_que_foi_mudado(self):
        linhas = dict(cp.linhas_das_premissas(cp.ler_premissas("15,5", "350", "10", "120")))
        self.assertTrue(linhas["Imposto do PJ"].startswith("15,5% das notas"))
        self.assertEqual(linhas["Contador"], "R$ 350,00 por mês")
        self.assertTrue(linhas["Meses pagos por ano"].startswith("10 "))
        self.assertTrue(linhas["Benefícios do seu bolso no PJ"].startswith("R$ 120,00 por mês"))
        texto = cp.texto_do_resultado(cp.comparar(bruto="3000", imposto="15,5", contador="350", meses="10", gastos="120"))
        self.assertIn("(−) Imposto (15,5% das notas)", texto)


class TestPremissasNoBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def chaves(self):
        with cand_db._conexao() as con:
            return {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta") if linha["chave"].startswith("clt_pj")}

    def test_sem_nada_guardado_vale_o_padrao(self):
        self.assertEqual(cp.premissas_salvas(), cp.PADRAO)
        self.assertEqual(self.chaves(), {})

    def test_guarda_so_imposto_contador_e_meses(self):
        cp.salvar_premissas(cp.Premissas(7.5, 350.0, 10.0, 999.0))
        self.assertEqual(self.chaves(), {"clt_pj:imposto": "7,5", "clt_pj:contador": "350", "clt_pj:meses": "10"})  # Os gastos são pessoais: não ficam
        self.assertEqual(cp.premissas_salvas(), cp.Premissas(7.5, 350.0, 10.0, 0.0))

    def test_valor_estragado_no_banco_volta_ao_padrao_sem_travar(self):
        cp.salvar_premissas(cp.Premissas(7.5, 350.0, 10.0, 0.0))
        for lixo in ("abc", "-3", "999", "", "1e9", "None", "10.000.001"):
            cand_db.meta_salvar("clt_pj:imposto", lixo)
            self.assertEqual(cp.premissas_salvas(), cp.PADRAO if lixo else cp.Premissas(6.0, 350.0, 10.0, 0.0), repr(lixo))
        cand_db.meta_salvar("clt_pj:imposto", "7,5")
        cand_db.meta_salvar("clt_pj:meses", "0")  # Meses fora de 1 a 12
        self.assertEqual(cp.premissas_salvas(), cp.PADRAO)

    def test_a_conta_nunca_toca_no_banco_do_app(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")):
            cp.comparar(bruto="3000", nota="5000", beneficios="500", plr="2000")
            cp.texto_do_resultado(cp.comparar(bruto="3000"))
            with self.assertRaises(cp.ErroComparador):
                cp.comparar(bruto="abc")

    def test_so_as_tres_premissas_vao_para_o_banco_e_nenhum_valor_digitado(self):
        resultados = cp.comparar(bruto="7777,77", nota="8888", beneficios="4321", plr="9999", gastos="1234")
        with mock.patch.object(cand_db, "meta_salvar", wraps=cand_db.meta_salvar) as salvar:
            cp.salvar_premissas(resultados[0].premissas)
        self.assertEqual({chamada.args[0] for chamada in salvar.call_args_list}, {"clt_pj:imposto", "clt_pj:contador", "clt_pj:meses"})
        guardado = " ".join(self.chaves().values())
        for segredo in ("7777", "8888", "4321", "9999", "1234"):
            self.assertNotIn(segredo, guardado)


class TestArquitetura(unittest.TestCase):
    def imports(self, nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        nomes = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(no.module)
        return nomes, ast.get_docstring(arvore)

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        logica, doc_logica = self.imports("clt_pj")
        celular_, doc_celular = self.imports("celular_clt_pj")
        tela, doc_tela = self.imports("clt_pj_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas", "modules.salario_liquido"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(clt_pj_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(clt_pj_gui.abrir).bind(None, None)

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_da_lista(self):
        with open(os.path.join(PASTA_DOS_MODULOS, "novas_funcoes_gui.py"), encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte, re.M)
        self.assertLessEqual(titulos.count(celular_clt_pj.TITULO.split()[0]), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois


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
        refs = clt_pj_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def digitar(self, refs, **campos):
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

    def test_abre_escondida_com_as_premissas_e_o_aviso_a_vista(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "⚖ Comparador CLT × PJ")
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertEqual([refs[n].get() for n in ("imposto", "contador", "meses", "gastos")], ["6", "200", "11", "0"])
        self.assertEqual([refs[n].get() for n in ("bruto", "nota", "beneficios", "plr")], ["", "", "", ""])
        self.assertEqual(refs["aviso"].cget("text"), "É uma estimativa; confirme com um contador. Não é aconselhamento fiscal.")
        self.assertEqual(self.texto(refs["resultado"]), clt_pj_gui.DICA)
        self.assertEqual((refs["frase"].cget("text"), refs["mensagem"].cget("text")), ("", ""))
        self.assertEqual(refs["resultado"].cget("state"), "disabled")  # Só leitura
        for titulo in ("Oferta CLT", "Oferta PJ", "Premissas (pode mudar)"):
            self.assertTrue(any(titulo in str(w.cget("text")) for w in refs["esquerda"].winfo_children() if isinstance(w, ctk.CTkLabel)), titulo)
        rotulos = " ".join(str(w.cget("text")) for w in refs["esquerda"].winfo_children() if isinstance(w, ctk.CTkLabel))
        self.assertIn("Simples Nacional: confirme com um contador", rotulos)

    def test_as_premissas_guardadas_aparecem_ao_abrir(self):
        cp.salvar_premissas(cp.Premissas(8.0, 350.0, 10.0, 0.0))
        refs = self.abrir()
        self.assertEqual([refs[n].get() for n in ("imposto", "contador", "meses", "gastos")], ["8", "350", "10", "0"])

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))  # Não dá para apertar a tecla numa janela escondida: confere que o Esc chama a função do botão
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_cabe_na_janela_de_940_por_700_ate_com_resultado(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada coluna pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        self.digitar(refs, bruto="12345,67", nota="99999,99", beneficios="2500", plr="30000", gastos="1500")
        refs["calcular"]()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        self.assertLessEqual(refs["esquerda"].winfo_reqheight() / escala, 600)  # A janela tem 700; o título, as margens e o Fechar ocupam uns 90
        self.assertLessEqual(refs["direita"].winfo_reqheight() / escala, 600)
        self.assertLessEqual(refs["corpo"].winfo_reqwidth() / escala, 916)  # E tem 940 de largura menos as margens
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_calcular_o_clt_mostra_a_frase_as_contas_e_as_premissas(self):
        refs = self.abrir()
        self.digitar(refs, bruto="3000")
        refs["botao_calcular"].invoke()  # O botão chama o cálculo: a frase aparece
        self.assertTrue(refs["frase"].cget("text").startswith("Para valer o mesmo que o CLT"))
        resultados = refs["calcular"]()
        self.assertEqual([r.direcao for r in resultados], [cp.IDA])
        self.assertEqual(refs["frase"].cget("text"), "Para valer o mesmo que o CLT, a nota PJ precisa ser de R$ 4.078,16 por mês (35,9% a mais que o bruto).")
        texto = self.texto(refs["resultado"])
        for esperado in ("▶ Oferta CLT de R$ 3.000,00 por mês", "R$ 2.751,40", "R$ 880,00", "R$ 3.120,00", "R$ 39.768,20", "Sobra do PJ por ano",
                         "Premissas usadas (pode mudar)", "Simples Nacional: confirme com um contador"):
            self.assertIn(esperado, texto)
        self.assertEqual(refs["mensagem"].cget("text"), "")
        self.assertEqual(texto, cp.texto_do_resultado(resultados, com_frases=False).strip())
        self.assertEqual(refs["aviso"].cget("text"), cp.AVISO)  # O aviso continua à vista com o resultado na tela

    def test_calcular_o_pj_mostra_o_clt_equivalente(self):
        refs = self.abrir()
        self.digitar(refs, nota="5.000,00")
        (r,) = refs["calcular"]()
        self.assertEqual(r.direcao, cp.VOLTA)
        self.assertTrue(refs["frase"].cget("text").startswith("Essa nota PJ equivale a um CLT bruto de R$ 3.7"))
        self.assertIn("▶ Oferta PJ de R$ 5.000,00 por mês", self.texto(refs["resultado"]))
        self.assertIn("R$ 49.300,00", self.texto(refs["resultado"]))  # A sobra do PJ

    def test_as_duas_direcoes_ao_mesmo_tempo(self):
        refs = self.abrir()
        self.digitar(refs, bruto="3000", nota="5000", beneficios="500", plr="3000")
        resultados = refs["calcular"]()
        self.assertEqual(len(resultados), 2)
        linhas = refs["frase"].cget("text").split("\n")
        self.assertEqual(len(linhas), 2)
        self.assertTrue(linhas[0].startswith("Para valer o mesmo que o CLT") and linhas[1].startswith("Essa nota PJ equivale"))
        texto = self.texto(refs["resultado"])
        self.assertIn("▶ Oferta CLT", texto)
        self.assertIn("▶ Oferta PJ", texto)
        self.assertEqual(texto.count("Premissas usadas"), 1)

    def test_erro_explica_e_nao_deixa_o_resultado_antigo(self):
        refs = self.abrir()
        self.digitar(refs, bruto="3000")
        self.assertIsNotNone(refs["calcular"]())
        self.digitar(refs, bruto="três mil")
        self.assertIsNone(refs["calcular"]())
        self.assertTrue(refs["mensagem"].cget("text").startswith("✘ Salário bruto do CLT: escreva só números"))
        self.assertEqual((refs["frase"].cget("text"), self.texto(refs["resultado"])), ("", clt_pj_gui.DICA))
        limpar, anexar = self.copiando()
        self.assertFalse(refs["copiar"]())
        self.assertEqual(refs["aviso_copia"].cget("text"), "Calcule primeiro.")
        anexar.assert_not_called()
        self.digitar(refs, bruto="", nota="")
        self.assertIsNone(refs["calcular"]())
        self.assertIn("Escreva o salário bruto do CLT, a nota do PJ ou os dois", refs["mensagem"].cget("text"))
        self.digitar(refs, bruto="3000", imposto="99")
        self.assertIsNone(refs["calcular"]())
        self.assertIn("Imposto do PJ: o maior valor aceito é 50", refs["mensagem"].cget("text"))
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_copiar_leva_o_resultado_sem_tocar_na_area_de_transferencia_de_verdade(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        refs["botao_copiar"].invoke()  # Antes de calcular: não copia nada
        anexar.assert_not_called()
        self.digitar(refs, bruto="3000", nota="5000")
        resultados = refs["calcular"]()
        refs["botao_copiar"].invoke()
        limpar.assert_called_once_with()
        anexar.assert_called_once_with(cp.texto_do_resultado(resultados))
        self.assertIn("É uma estimativa; confirme com um contador", anexar.call_args.args[0])  # A cópia também leva o aviso e as premissas
        self.assertIn("Premissas usadas", anexar.call_args.args[0])
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Copiado")
        refs["calcular"]()
        self.assertEqual(refs["aviso_copia"].cget("text"), "")  # O aviso é do resultado anterior

    def test_premissas_mudadas_valem_na_conta_e_ficam_para_a_proxima_vez(self):
        refs = self.abrir()
        self.digitar(refs, bruto="3000", imposto="10", contador="0", meses="12", gastos="100")
        (r,) = refs["calcular"]()
        self.assertEqual(r.nota, round((39768.20 + 1200) / (12 * 0.90), 2))  # Sem contador, 12 meses, 10% de imposto e 1.200 de gastos por ano
        self.assertEqual(cp.premissas_salvas(), cp.Premissas(10.0, 0.0, 12.0, 0.0))  # Os gastos não ficam
        self.assertIn("(−) Imposto (10% das notas)", self.texto(refs["resultado"]))
        reaberta = self.abrir()
        self.assertEqual([reaberta[n].get() for n in ("imposto", "contador", "meses", "gastos")], ["10", "0", "12", "0"])

    def test_premissa_vazia_usa_o_padrao_e_a_tela_mostra_o_que_foi_usado(self):
        refs = self.abrir()
        self.digitar(refs, bruto="3000", imposto="", contador="", meses="")
        refs["calcular"]()
        self.assertEqual([refs[n].get() for n in ("imposto", "contador", "meses")], ["6", "200", "11"])

    def test_premissas_padrao_voltam_aos_campos_e_ao_banco(self):
        refs = self.abrir()
        self.digitar(refs, bruto="3000", imposto="12", contador="900", meses="9", gastos="50")
        refs["calcular"]()
        self.assertEqual(cp.premissas_salvas(), cp.Premissas(12.0, 900.0, 9.0, 0.0))
        refs["botao_padrao"].invoke()
        self.assertEqual([refs[n].get() for n in ("imposto", "contador", "meses", "gastos")], ["6", "200", "11", "0"])
        self.assertEqual(cp.premissas_salvas(), cp.PADRAO)
        self.assertIn("voltaram ao padrão", refs["mensagem"].cget("text"))
        self.assertEqual(refs["bruto"].get(), "3000")  # O que você escreveu na oferta continua lá

    def test_enter_em_qualquer_campo_calcula(self):
        refs = self.abrir()
        for nome in ("bruto", "nota", "beneficios", "plr", "imposto", "contador", "meses", "gastos"):
            self.assertTrue(refs[nome]._entry.bind("<Return>"), nome)

    def test_so_as_tres_premissas_vao_para_o_banco_nada_do_que_foi_digitado(self):
        refs = self.abrir()
        self.digitar(refs, bruto="7777,77", nota="8888", beneficios="4321", plr="9999", gastos="1234")
        with mock.patch.object(cand_db, "meta_salvar", wraps=cand_db.meta_salvar) as salvar:
            refs["calcular"]()
        self.assertEqual({c.args[0] for c in salvar.call_args_list}, {"clt_pj:imposto", "clt_pj:contador", "clt_pj:meses"})
        with cand_db._conexao() as con:
            guardado = " ".join(f"{linha['chave']}={linha['valor']}" for linha in con.execute("SELECT chave, valor FROM meta"))
        for segredo in ("7777", "8888", "4321", "9999", "1234"):
            self.assertNotIn(segredo, guardado)
        self.assertEqual(sorted(re.findall(r"clt_pj:\w+=[\d,]+", guardado)), ["clt_pj:contador=200", "clt_pj:imposto=6", "clt_pj:meses=11"])


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def agir(self, acao="calcular", **campos):
        return celular.validar(celular_clt_pj.agir(acao, {}, campos))

    def blocos(self, tela, tipo):
        return [b for b in tela["blocos"] if b["t"] == tipo]

    def valores(self, tela):
        return {b["nome"]: b["valor"] for b in self.blocos(tela, "campo")}

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)

    def test_a_funcao_tem_o_que_o_motor_pede(self):
        self.assertTrue(re.fullmatch(r"[a-z0-9_]{1,30}", celular_clt_pj.ID))
        self.assertEqual(celular_clt_pj.ID, "clt_pj")
        self.assertTrue(celular_clt_pj.TITULO.startswith("⚖ "))
        self.assertGreater(len(celular_clt_pj.RESUMO), 25)
        for nome in ("ID", "TITULO", "RESUMO", "abrir", "agir"):
            self.assertTrue(hasattr(celular_clt_pj, nome))

    def test_abre_com_os_campos_as_premissas_o_botao_e_o_aviso(self):
        tela = celular.validar(celular_clt_pj.abrir())
        self.assertEqual(tela["titulo"], celular_clt_pj.TITULO)
        self.assertEqual(set(self.valores(tela)), set(celular_clt_pj.CAMPOS))
        self.assertEqual(self.valores(tela), {"bruto": "", "nota": "", "beneficios": "", "plr": "", "imposto": "6", "contador": "200", "meses": "11", "gastos": "0"})
        acoes = [i["acao"] for b in self.blocos(tela, "opcoes") for i in b["itens"]]
        self.assertEqual(acoes, ["calcular", "abrir"])
        self.assertIn("É uma estimativa; confirme com um contador. Não é aconselhamento fiscal.", self.textos(tela))
        self.assertIn("Simples Nacional: confirme com um contador", " ".join(b["rotulo"] for b in self.blocos(tela, "campo")))
        self.assertFalse(tela["manter"])
        self.assertEqual(self.blocos(tela, "tabela"), [])

    def test_as_premissas_guardadas_no_pc_aparecem_no_celular(self):
        cp.salvar_premissas(cp.Premissas(8.0, 350.0, 10.0, 0.0))
        self.assertEqual({k: v for k, v in self.valores(celular_clt_pj.abrir()).items() if k in celular_clt_pj.PREMISSAS},
                         {"imposto": "8", "contador": "350", "meses": "10", "gastos": "0"})

    def test_calcular_o_clt(self):
        tela = self.agir(bruto="3000", imposto="6", contador="200", meses="11", gastos="0")
        self.assertTrue(tela["manter"])  # O resultado aparece embaixo do que você mexeu
        self.assertEqual(self.blocos(tela, "aviso")[0]["texto"], "Para valer o mesmo que o CLT, a nota PJ precisa ser de R$ 4.078,16 por mês (35,9% a mais que o bruto).")
        self.assertTrue(self.blocos(tela, "aviso")[0]["ok"])
        tabelas = self.blocos(tela, "tabela")
        self.assertEqual([t["colunas"][0] for t in tabelas], ["CLT por ano: o que cai na sua conta", "CLT por ano: o que não passa pela sua mão", "CLT: total do ano",
                                                             "PJ por ano", "Premissa"])
        valores = {linha[0]: linha[1] for t in tabelas for linha in t["linhas"]}
        self.assertEqual((valores["Salário líquido de cada mês"], valores["1/3 de férias líquido"], valores["Total do CLT por ano"]),
                         ("R$ 2.751,40", "R$ 880,00", "R$ 39.768,20"))
        self.assertIn("Simples Nacional: confirme com um contador", valores["Imposto do PJ"])
        copiar = self.blocos(tela, "copiar")
        self.assertEqual(len(copiar), 1)
        self.assertEqual(copiar[0]["texto"], cp.texto_do_resultado(cp.comparar(bruto="3000")))
        self.assertIn("Não é aconselhamento fiscal.", self.textos(tela))  # O aviso continua no fim, com o resultado na tela
        self.assertEqual(self.valores(tela)["bruto"], "3000")

    def test_calcular_o_pj(self):
        tela = self.agir(nota="5.000,00", beneficios="500", plr="2000")
        texto = self.textos(tela)
        self.assertIn("Essa nota PJ equivale a um CLT bruto de R$", texto)
        self.assertIn("Oferta PJ de R$ 5.000,00 por mês", texto)
        self.assertNotIn("Para valer o mesmo", texto)
        valores = {linha[0]: linha[1] for t in self.blocos(tela, "tabela") for linha in t["linhas"]}
        self.assertEqual(valores["Benefícios (12 meses)"], "R$ 6.000,00")
        self.assertEqual(valores["PLR ou bônus do ano"], "R$ 2.000,00")

    def test_as_duas_direcoes_com_um_toque(self):
        tela = self.agir(bruto="3000", nota="5000")
        self.assertEqual([b["texto"] for b in self.blocos(tela, "secao") if " de R$ " in b["texto"]], ["Oferta CLT de R$ 3.000,00 por mês", "Oferta PJ de R$ 5.000,00 por mês"])
        self.assertEqual(len(self.blocos(tela, "aviso")), 2)
        self.assertEqual(len(self.blocos(tela, "tabela")), 9)  # 4 de cada direção e a das premissas, uma vez só
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_erro_de_digitacao_vira_aviso_e_guarda_o_que_voce_escreveu(self):
        tela = self.agir(bruto="três mil", nota="5000", imposto="7", contador="abc")
        aviso = self.blocos(tela, "aviso")[0]
        self.assertFalse(aviso["ok"])
        self.assertIn("Salário bruto do CLT: escreva só números", aviso["texto"])
        self.assertEqual({k: v for k, v in self.valores(tela).items() if k in ("bruto", "nota", "imposto", "contador")},
                         {"bruto": "três mil", "nota": "5000", "imposto": "7", "contador": "abc"})
        self.assertEqual(self.blocos(tela, "tabela"), [])
        self.assertTrue(tela["manter"])
        self.assertIn("Não é aconselhamento fiscal.", self.textos(tela))
        sem_nada = self.agir()
        self.assertIn("Escreva o salário bruto do CLT, a nota do PJ ou os dois.", sem_nada["blocos"][0]["texto"])
        self.assertFalse(sem_nada["blocos"][0]["ok"])

    def test_premissa_vazia_mostra_o_padrao_que_foi_usado(self):
        tela = self.agir(bruto="3000", imposto="", contador="", meses="")
        self.assertEqual({k: v for k, v in self.valores(tela).items() if k in celular_clt_pj.PREMISSAS}, {"imposto": "6", "contador": "200", "meses": "11", "gastos": "0"})

    def test_nada_e_cortado_pelo_motor_de_telas(self):
        """O motor corta rótulo de campo em 120 letras e célula de tabela em 200 sem avisar: a conferência é no que o adaptador monta."""
        bruta = celular_clt_pj.agir("calcular", {}, {"bruto": "3000", "nota": "5000"})
        for b in bruta["blocos"]:
            if b["t"] == "campo":
                self.assertLessEqual(len(b["rotulo"]), celular.MAX_ROTULO, b["rotulo"])
            if b["t"] == "tabela":
                self.assertLessEqual(len(b["linhas"]), celular.MAX_LINHAS)
                self.assertTrue(all(len(celula) <= 200 for linha in b["linhas"] for celula in linha), b["colunas"])
                self.assertLessEqual(len(b["colunas"]), celular.MAX_COLUNAS)
        self.assertEqual(celular.validar(bruta)["blocos"], bruta["blocos"])  # Nada mudou ao passar pelo motor

    def test_o_celular_nao_guarda_nada(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("o celular gravou no banco")):
            self.agir(bruto="3000", nota="5000", imposto="9", contador="300", meses="10")
            self.agir(bruto="abc")
            celular_clt_pj.agir("outra_coisa", {}, {"bruto": "9999"})

    def test_acao_desconhecida_ou_limpar_volta_ao_comeco(self):
        for acao in ("abrir", "outra_coisa", "calcularx"):
            tela = celular.validar(celular_clt_pj.agir(acao, {}, {"bruto": "9999"}))
            self.assertEqual(self.valores(tela)["bruto"], "", acao)
            self.assertEqual(self.blocos(tela, "tabela"), [])

    def test_entrada_hostil_nao_derruba_a_tela(self):
        tela = self.agir(bruto="x" * 6000, nota="9" * 6000, plr="-" * 500, imposto="<b>1</b>", contador="1;DROP TABLE meta", meses="1e9")
        self.assertFalse(self.blocos(tela, "aviso")[0]["ok"])
        self.assertLess(len(self.blocos(tela, "aviso")[0]["texto"]), 300)
        for campo in ("bruto", "nota", "plr"):
            self.assertLessEqual(len(self.valores(tela)[campo]), celular.MAX_TEXTO)
        celular.validar(celular_clt_pj.agir("calcular", {}, {"bruto": 5000, "nota": None}))  # Número pronto também é lido, mesmo fora do combinado

    def test_o_tocar_pelo_motor_segue_o_combinado_quando_a_funcao_for_ligada(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_clt_pj",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["clt_pj"])
            self.assertIn(celular_clt_pj.TITULO, [i["rotulo"] for b in celular.agir("")["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
            tela = celular.agir("clt_pj", "calcular", {}, {"bruto": "3000"})
            self.assertIn("R$ 4.078,16", self.textos(tela))
            self.assertEqual(self.valores(celular.agir("clt_pj"))["imposto"], "6")
            with self.assertRaises(ValueError):
                celular.agir("clt_pj", "Ação Ruim", {}, {})
        celular._cache["modulos"] = None  # Volta a carregar a lista de verdade na próxima


if __name__ == "__main__":
    unittest.main()
