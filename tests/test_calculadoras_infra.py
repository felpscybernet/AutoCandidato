"""Calculadoras de infraestrutura: leitura dos números (formato brasileiro e com ponto), contas conferidas à mão (tempo de transferência, RAID, janela de
backup, disponibilidade, nobreak e conversor), bordas e erros, os textos de cada resultado (conta, frase da entrevista, premissas), nada no banco, a janela
escondida e a página do celular. Tudo local: pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import importlib
import inspect
import itertools
import os
import re
import tkinter
import unittest
from fractions import Fraction
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.calculadoras_infra as infra
import modules.calculadoras_infra_gui as infra_gui
import modules.candidaturas as cand_db
import modules.celular_infra as celular_infra
import modules.celular_telas as celular

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_DOS_MODULOS = os.path.join(RAIZ, "modules")
ARQUIVOS = ("modules/calculadoras_infra.py", "modules/calculadoras_infra_gui.py", "modules/celular_infra.py", "tests/test_calculadoras_infra.py")
SLA_A, SLA_B, SLA_SERIE, SLA_PARALELO = infra.MODOS_SLA


def milhar(n):
    """1500 -> '1.500' (o ponto de milhar do português, escrito aqui por conta para os números não ficarem soltos no arquivo)."""
    return f"{n:,}".replace(",", ".")


def padrao(id_):
    return {c.nome: c.padrao for c in infra.calculadora(id_).campos}


def calc(id_, **mudancas):
    """A calculadora com os valores de exemplo, e o que mudar por cima."""
    return infra.calcular(id_, {**padrao(id_), **mudancas})


def sla(modo, **mudancas):
    return calc("sla", modo=modo, **mudancas)


def linhas(r):
    return dict(r.linhas)


class TestLeitura(unittest.TestCase):
    def test_os_jeitos_de_escrever_um_numero(self):
        casos = {"1500": 1500, "1500,5": Fraction(3001, 2), "1.500,5": Fraction(3001, 2), "1500.5": Fraction(3001, 2), "1.500": 1500, "12.345": 12345,
                 milhar(1234567): 1234567, milhar(1234567) + ",25": 1234567 + Fraction(1, 4), "1.500,00": 1500, "0,5": Fraction(1, 2), "0.5": Fraction(1, 2),
                 ",5": Fraction(1, 2), ".5": Fraction(1, 2), "  42  ": 42, "99,999": Fraction(99999, 1000), "007": 7, "0.500": Fraction(1, 2), "1.5": Fraction(3, 2),
                 "10.25": Fraction(41, 4), "\u00a042\u00a0": 42}
        for escrito, esperado in casos.items():
            self.assertEqual(infra.ler(escrito, "x"), esperado, repr(escrito))
        self.assertEqual(infra.ler(1500, "x"), 1500)  # Já é número: o texto dele vale
        self.assertEqual(infra.ler(0.5, "x"), Fraction(1, 2))

    def test_ponto_com_tres_digitos_e_milhar_e_so_vira_decimal_quando_o_milhar_estoura_o_maximo(self):
        self.assertEqual(infra.ler("1.500", "x"), 1500)  # Como se escreve no Brasil
        self.assertEqual(infra.ler("99.999", "x", maximo=100), Fraction(99999, 1000))  # Porcentagem: 99.999 só pode ser decimal
        self.assertEqual(infra.ler("1.500", "x", maximo=100), Fraction(3, 2))
        self.assertEqual(infra.ler_pct("99.999", "x"), Fraction(99999, 1000))
        self.assertEqual(infra.ler_pct("99.9", "x"), Fraction(999, 10))
        self.assertEqual(infra.ler_pct("100.000", "x"), 100)
        self.assertEqual(infra.ler_pct("99,999", "x"), infra.ler_pct("99.999", "x"))
        with self.assertRaises(infra.ErroInfra):
            infra.ler_pct("100.001", "x")  # 100001 nem 100,001: acima de 100 de qualquer jeito

    def test_sinal_de_porcento_so_nos_campos_de_porcentagem(self):
        for escrito in ("99,9%", " 99,9 % ", "99.9%"):
            self.assertEqual(infra.ler_pct(escrito, "x"), Fraction(999, 10), escrito)
        with self.assertRaises(infra.ErroInfra) as erro:
            infra.ler_pct("%", "Eficiência")
        self.assertIn("o campo está vazio", str(erro.exception))
        with self.assertRaises(infra.ErroInfra):
            infra.ler("99,9%", "Tamanho")  # Tamanho com % não faz sentido

    ERROS = {  # texto digitado: pedaço da mensagem em português
        "": "o campo está vazio", "   ": "o campo está vazio", None: "o campo está vazio", "abc": "não entendi “abc”", "1e3": "não entendi", "inf": "não entendi",
        "nan": "não entendi", "1,5,5": "não entendi", "1.5" + ".5": "não entendi", "1,500.5": "não entendi", "12 34": "não entendi", "1_000": "não entendi",
        "R$ 10": "não entendi", "10 GB": "não entendi", "٣": "não entendi", "--5": "não entendi", "5.": "não entendi", "1.50" + ".000": "não entendi",
        "-5": "não pode ser negativo", "−5": "não pode ser negativo", "-0,001": "não pode ser negativo", "0": "precisa ser maior que zero",
        "0,00": "precisa ser maior que zero", "-0": "precisa ser maior que zero", "000": "precisa ser maior que zero",
    }

    def test_vazio_texto_negativo_e_zero_com_mensagem_clara_em_portugues(self):
        for escrito, trecho in self.ERROS.items():
            with self.assertRaises(infra.ErroInfra, msg=repr(escrito)) as erro:
                infra.ler(escrito, "Tamanho do arquivo")
            self.assertTrue(str(erro.exception).startswith("Tamanho do arquivo: "), str(erro.exception))
            self.assertIn(trecho, str(erro.exception), repr(escrito))
            self.assertFalse(re.search(r"Fraction|invalid|literal|Error|None|Traceback", str(erro.exception)), "nada de erro técnico")
        self.assertTrue(issubclass(infra.ErroInfra, ValueError))

    def test_faixa_de_valores_com_as_pontas_incluidas(self):
        self.assertEqual((infra.ler("10", "x", 10, 100), infra.ler("100", "x", 10, 100), infra.ler("55,5", "x", 10, 100)), (10, 100, Fraction(111, 2)))
        for escrito in ("9", "9,99", "100,01", "150", "0", "abc"):
            with self.assertRaises(infra.ErroInfra, msg=escrito) as erro:
                infra.ler(escrito, "Eficiência", 10, 100)
            if escrito != "abc":
                self.assertIn("escreva um valor de 10 a 100", str(erro.exception))
        self.assertIn("(você escreveu 150)", self._erro(lambda: infra.ler("150", "Eficiência", 10, 100)))
        self.assertEqual(infra.ler("0", "x", 0), 0)  # Com mínimo dado, o zero pode valer
        self.assertEqual(infra.ler("0,0", "x", 0), 0)
        self.assertIn("maior que zero e até 100", self._erro(lambda: infra.ler_pct("100,5", "Disponibilidade")))
        self.assertIn("de 0,1 a 1", self._erro(lambda: infra.ler("2", "Fator", Fraction(1, 10), 1)))

    def _erro(self, chamada):
        with self.assertRaises(infra.ErroInfra) as erro:
            chamada()
        return str(erro.exception)

    def test_numero_grande_demais(self):
        for escrito in ("1" + "0" * 16, "9" * 20, milhar(10 ** 16)):
            self.assertIn("número grande demais", self._erro(lambda: infra.ler(escrito, "Tamanho")), escrito)
        self.assertEqual(infra.ler("1" + "0" * 15, "x"), infra.LIMITE)  # O limite vale

    def test_inteiro(self):
        self.assertEqual(infra.ler("4", "x", inteiro=True), 4)
        self.assertIsInstance(infra.ler("4", "x", inteiro=True), int)
        self.assertEqual(infra.ler("4,0", "x", inteiro=True), 4)
        for escrito in ("2,5", "4.5", "0,1"):
            self.assertIn("escreva um número inteiro", self._erro(lambda: infra.ler(escrito, "Número de discos", 0, 64, inteiro=True)), escrito)

    def test_texto_enorme_nao_estoura_a_mensagem_nem_vira_erro_tecnico(self):
        self.assertLess(len(self._erro(lambda: infra.ler("x" * 6000, "Tamanho"))), 200)
        self.assertLess(len(self._erro(lambda: infra.ler("1" * 6000 + ",5,5", "Tamanho"))), 200)
        for enorme in ("9" * 6000, "9" * 5000 + ",5", "0," + "0" * 5000 + "1", "9" * 61, milhar(10 ** 4000)):  # O Python recusa inteiros de milhares de dígitos
            self.assertLess(len(self._erro(lambda: infra.ler(enorme, "Tamanho"))), 200, enorme[:20])
        self.assertEqual(infra.ler("9" * 60, "x", maximo=10 ** 60), 10 ** 60 - 1)  # Até 60 caracteres ainda é número

    def test_minimo_sem_maximo_nao_diz_que_o_numero_e_grande(self):
        mensagem = self._erro(lambda: infra.ler("0,05", "Fator", Fraction(1, 10)))
        self.assertIn("escreva um valor de 0,1 a ", mensagem)
        self.assertNotIn("grande demais", mensagem)


class TestFormatacao(unittest.TestCase):
    def test_numero_no_formato_brasileiro_sem_zeros_sobrando(self):
        casos = ((Fraction(2469, 2), 2, "1.234,5"), (Fraction(1, 3), 2, "0,33"), (12, 2, "12"), (Fraction(5, 4), 2, "1,25"), (Fraction(1, 8), 2, "0,13"),
                 (Fraction(5, 2), 0, "3"), (0, 2, "0"), (Fraction(2, 3), 4, "0,6667"), (Fraction(999, 10), 6, "99,9"), (Fraction(-3, 2), 2, "-1,5"),
                 (Fraction(1, 1000), 2, "1,00e-03"), (Fraction(1005, 1000), 2, "1,01"), (Fraction(1, 20), 2, "0,05"), (Fraction(1, 2), 1, "0,5"), (1500, 2, "1.500"),
                 (Fraction(99999, 100), 2, "999,99"), (0.25, 2, "0,25"))
        for valor, casas, esperado in casos:
            self.assertEqual(infra.numero(valor, casas), esperado, (valor, casas))
        grande = infra.numero(1234567)
        self.assertEqual((grande.replace(".", ""), grande.count(".")), ("1234567", 2))  # Ponto de milhar, como se escreve em português
        self.assertEqual(infra.numero(10 ** 15).count("."), 5)

    def test_duracao_em_dias_horas_minutos_e_segundos(self):
        casos = ((0, "0 s"), (Fraction(1, 2), "menos de 1 s"), (Fraction(99, 100), "menos de 1 s"), (1, "1 s"), (59, "59 s"), (Fraction(596, 10), "1 min"), (60, "1 min"),
                 (80, "1 min 20 s"), (3600, "1 h"), (4100, "1 h 8 min 20 s"), (86400, "1 dia"), (90061, "1 dia 1 h 1 min 1 s"), (172800, "2 dias"),
                 (100000, "1 dia 3 h 46 min 40 s"), (Fraction(5, 2), "3 s"), (-5, "0 s"), (86400 * 1500, "1.500 dias"))
        for segundos, esperado in casos:
            self.assertEqual(infra.duracao(segundos), esperado, segundos)

    def test_aprox_como_se_diz_numa_conversa(self):
        casos = ((0, "zero segundos"), (Fraction(8, 10000), "menos de 1 segundo"), (1, "cerca de 1 segundo"), (30, "uns 30 segundos"), (89, "uns 89 segundos"),
                 (90, "uns 2 minutos"), (150, "uns 3 minutos"), (2592, "uns 43 minutos"), (5399, "uns 90 minutos"), (5400, "cerca de 1,5 horas"),
                 (31536, "cerca de 8,8 horas"), (172799, "cerca de 48 horas"), (172800, "cerca de 2 dias"), (315360, "cerca de 3,7 dias"))
        for segundos, esperado in casos:
            self.assertEqual(infra.aprox(segundos), esperado, segundos)


class TestTransferencia(unittest.TestCase):
    def test_1_gb_num_link_de_100_mbps_com_100_por_cento_leva_80_segundos(self):
        # 1 GB = 1000 MB; × 8 = 8000 Mb; ÷ 100 Mbps = 80 s; 100 Mbps ÷ 8 = 12,5 MB/s
        r = calc("transferencia", tamanho="1", tamanho_un="GB", link="100", link_un="Mbps", eficiencia="100")
        self.assertEqual((r.numeros["segundos"], r.numeros["mb_por_s"], r.numeros["mbps"]), (80, Fraction(25, 2), 100))
        self.assertEqual(linhas(r), {"Tempo de transferência": "1 min 20 s", "Velocidade efetiva": "12,5 MB/s (100 Mbps)"})
        self.assertIn("1.000 MB × 8 = 8" + ".000 Mb (megabits)", r.conta[1])
        self.assertIn("Tempo = megabits ÷ Mbps = 8" + ".000 ÷ 100 = 80 s = 1 min 20 s.", r.conta[3])

    def test_2_tb_num_link_de_200_mbps_com_80_por_cento(self):
        # 2 TB = 2 × 10^6 MB; × 8 = 16 × 10^6 Mb; link útil = 200 × 0,8 = 160 Mbps; tempo = 10^5 s = 1 dia 3 h 46 min 40 s; 160 ÷ 8 = 20 MB/s
        r = calc("transferencia", tamanho="2", tamanho_un="TB", link="200", link_un="Mbps", eficiencia="80")
        self.assertEqual((r.numeros["segundos"], r.numeros["mb_por_s"], r.numeros["mbps"]), (10 ** 5, 20, 160))
        self.assertEqual(linhas(r), {"Tempo de transferência": "1 dia 3 h 46 min 40 s", "Velocidade efetiva": "20 MB/s (160 Mbps)"})
        self.assertIn(f"{milhar(16 * 10 ** 6)} Mb (megabits)", " ".join(r.conta))
        self.assertTrue(r.entrevista.startswith("Copiar 2 TB num link de 200 Mbps leva cerca de 27,8 horas: o link é em bits"), r.entrevista)
        self.assertIn("200 Mbps dão no máximo 25 MB/s, e com 80% de eficiência ficam 20 MB/s", r.entrevista)

    def test_exemplo_de_abertura_500_gb_num_link_de_200_mbps(self):
        # 500 GB = 5 × 10^5 MB; × 8 = 4 × 10^6 Mb; ÷ 160 Mbps = 25000 s = 6 h 56 min 40 s
        r = calc("transferencia")
        self.assertEqual(linhas(r)["Tempo de transferência"], "6 h 56 min 40 s")
        self.assertEqual(r.numeros["segundos"], 25000)

    def test_gbps_vale_mil_mbps(self):
        # 1 TB = 10^6 MB; × 8 = 8 × 10^6 Mb; 1 Gbps = 1000 Mbps; × 80% = 800 Mbps; 8 × 10^6 ÷ 800 = 10^4 s = 2 h 46 min 40 s
        r = calc("transferencia", tamanho="1", tamanho_un="TB", link="1", link_un="Gbps", eficiencia="80")
        self.assertEqual((r.numeros["segundos"], r.numeros["mbps"]), (10 ** 4, 800))
        self.assertEqual(linhas(r)["Tempo de transferência"], "2 h 46 min 40 s")
        self.assertIn("1 Gbps = 1" + ".000 Mbps", " ".join(r.conta))  # A conta mostra de onde vieram os 1000
        self.assertEqual(calc("transferencia", link="1", link_un="Gbps").numeros, calc("transferencia", link="1" + ".000", link_un="Mbps").numeros)

    def test_unidades_binarias_sao_maiores_que_as_decimais(self):
        # 1 GiB = 2^30 bytes = 8 × 2^30 bits; num link de 1 Gbps (10^9 bits/s) e 100%: 8 × 2^30 ÷ 10^9 s
        r = calc("transferencia", tamanho="1", tamanho_un="GiB", link="1", link_un="Gbps", eficiencia="100")
        self.assertEqual(r.numeros["segundos"], Fraction(8 * 2 ** 30, 10 ** 9))
        decimal = calc("transferencia", tamanho="1", tamanho_un="GB", link="1", link_un="Gbps", eficiencia="100")
        self.assertEqual(decimal.numeros["segundos"], 8)
        self.assertGreater(r.numeros["segundos"], decimal.numeros["segundos"])
        for decimal_, binaria in (("1", "GiB"), ("1024", "MiB")):  # 1024 MiB é 1 GiB
            self.assertEqual(calc("transferencia", tamanho=decimal_, tamanho_un=binaria).numeros, calc("transferencia", tamanho="1", tamanho_un="GiB").numeros)
        self.assertEqual(calc("transferencia", tamanho="1000", tamanho_un="MB").numeros, calc("transferencia", tamanho="1", tamanho_un="GB").numeros)
        self.assertEqual(calc("transferencia", tamanho="1024", tamanho_un="GiB").numeros, calc("transferencia", tamanho="1", tamanho_un="TiB").numeros)

    def test_eficiencia_de_10_a_100(self):
        base = calc("transferencia", eficiencia="100").numeros["segundos"]
        self.assertEqual(calc("transferencia", eficiencia="10").numeros["segundos"], base * 10)
        self.assertEqual(calc("transferencia", eficiencia="80%").numeros["segundos"], calc("transferencia", eficiencia="80").numeros["segundos"])
        self.assertEqual(calc("transferencia", eficiencia="55,5").numeros["segundos"], base * Fraction(1000, 555))
        for ruim in ("9", "9,9", "101", "0", "-80", "", "oitenta"):
            with self.assertRaises(infra.ErroInfra, msg=ruim) as erro:
                calc("transferencia", eficiencia=ruim)
            self.assertTrue(str(erro.exception).startswith("Eficiência do link: "), str(erro.exception))

    def test_arquivo_pequeno_num_link_enorme(self):
        # 1 MB × 8 = 8 Mb; ÷ 10000 Mbps = 0,0008 s
        r = calc("transferencia", tamanho="1", tamanho_un="MB", link="10", link_un="Gbps", eficiencia="100")
        self.assertEqual(r.numeros["segundos"], Fraction(8, 10000))
        self.assertEqual(linhas(r)["Tempo de transferência"], "menos de 1 s")
        self.assertIn("leva menos de 1 segundo", r.entrevista)

    def test_numeros_em_formato_brasileiro_e_com_ponto_dao_o_mesmo(self):
        a = calc("transferencia", tamanho="1.500,5", link="2,5").numeros
        self.assertEqual(a, calc("transferencia", tamanho="1500.5", link="2.5").numeros)
        self.assertEqual(a, calc("transferencia", tamanho="1500,5", link="2,5").numeros)

    def test_entradas_invalidas_dizem_qual_campo(self):
        for campo, ruim, comeco in (("tamanho", "", "Tamanho do arquivo: "), ("tamanho", "-1", "Tamanho do arquivo: "), ("tamanho", "dez", "Tamanho do arquivo: "),
                                    ("tamanho", "0", "Tamanho do arquivo: "), ("link", "0", "Velocidade do link: "), ("link", "", "Velocidade do link: "),
                                    ("link", "rápido", "Velocidade do link: ")):
            with self.assertRaises(infra.ErroInfra, msg=(campo, ruim)) as erro:
                calc("transferencia", **{campo: ruim})
            self.assertTrue(str(erro.exception).startswith(comeco), str(erro.exception))

    def test_unidade_que_nao_existe_nao_e_erro_de_digitacao(self):
        for campo, ruim in (("tamanho_un", "PB"), ("tamanho_un", ""), ("link_un", "Kbps"), ("tamanho_un", None), ("link_un", ["Mbps"])):
            with self.assertRaises(ValueError, msg=(campo, ruim)) as erro:
                calc("transferencia", **{campo: ruim})
            self.assertNotIsInstance(erro.exception, infra.ErroInfra)

    def test_lembrete_bits_x_bytes_e_premissas(self):
        r = calc("transferencia")
        self.assertTrue(r.lembretes[0].startswith("bits x bytes: o link é em bits e o arquivo em bytes. Divida por 8: 200 Mbps são, no máximo, 25 MB/s."), r.lembretes)
        self.assertIn("1 GB = 1" + ".000 MB", r.premissas)
        self.assertIn("1 GiB = 1" + ".024 MiB", r.premissas)
        self.assertIn("link é sempre decimal", r.premissas)


class TestRaid(unittest.TestCase):
    def raid(self, nivel, discos, tamanho="4", un="TB"):
        return calc("raid", nivel=f"RAID {nivel}", discos=str(discos), disco=str(tamanho), disco_un=un)

    def test_raid_5_com_4_discos_de_4_tb_da_12_tb(self):
        # (4 − 1) × 4 TB = 12 TB de 16 TB; perde 4 TB = 25%; aguenta 1 disco; 12 × 10^12 ÷ 2^40 = 10,91 TiB no Windows
        r = self.raid(5, 4)
        self.assertEqual((r.numeros["util"], r.numeros["bruta"], r.numeros["perda"], r.numeros["falhas"]), (12, 16, Fraction(1, 4), 1))
        self.assertEqual(linhas(r), {"Capacidade útil": "12 TB", "Capacidade bruta (soma dos discos)": "16 TB", "Espaço “perdido”": "25% (4 TB)",
                                     "Discos que podem falhar": "1 disco", "No Windows": "cerca de 10,91 TB (na verdade TiB)", "Mínimo de discos do nível": "3"})
        self.assertEqual(r.entrevista, "RAID 5 com 4 discos de 4 TB dá 12 TB úteis (perde 25% do espaço, porque o espaço de 1 disco vai para a paridade) e aguenta a falha "
                                       "de 1 disco. RAID não é backup.")
        self.assertIn("RAID 5: capacidade útil = (n − 1) × tamanho = (4 − 1) × 4 TB = 12 TB.", r.conta)

    def test_a_capacidade_de_cada_nivel_bate_com_a_formula(self):
        formula = {0: lambda n, s: n * s, 1: lambda n, s: s, 5: lambda n, s: (n - 1) * s, 6: lambda n, s: (n - 2) * s, 10: lambda n, s: n // 2 * s}
        minimo = {0: 2, 1: 2, 5: 3, 6: 4, 10: 4}
        for nivel in formula:
            for n in range(minimo[nivel], 13):
                if nivel == 10 and n % 2:
                    continue
                for s in (1, 4, 18):
                    r = self.raid(nivel, n, s)
                    with self.subTest(nivel=nivel, discos=n, tamanho=s):
                        self.assertEqual(r.numeros["util"], formula[nivel](n, s))
                        self.assertEqual(r.numeros["bruta"], n * s)
                        self.assertEqual(r.numeros["perda"], Fraction(n * s - formula[nivel](n, s), n * s))
                        self.assertEqual(r.numeros["minimo"], minimo[nivel])
                        self.assertLessEqual(r.numeros["util"], r.numeros["bruta"])

    def test_cada_nivel_com_um_exemplo_conhecido(self):
        casos = {  # nível, discos, tamanho em TB: útil, % perdida, falhas com certeza
            (0, 2, 1): (2, "0%", 0), (1, 2, 4): (4, "50%", 1), (1, 3, 2): (2, "66,67%", 2), (5, 3, 2): (4, "33,33%", 1), (6, 4, 2): (4, "50%", 2),
            (6, 8, 4): (24, "25%", 2), (10, 4, 2): (4, "50%", 1), (10, 6, 2): (6, "50%", 1)}
        for (nivel, n, s), (util, perda, falhas) in casos.items():
            r = self.raid(nivel, n, s)
            self.assertEqual((r.numeros["util"], r.numeros["falhas"]), (util, falhas), (nivel, n, s))
            self.assertTrue(linhas(r)["Espaço “perdido”"].startswith(perda + " "), (nivel, n, s, linhas(r)["Espaço “perdido”"]))

    def test_quantos_discos_podem_falhar_em_cada_nivel(self):
        self.assertIn("nenhum", linhas(self.raid(0, 4))["Discos que podem falhar"])
        self.assertTrue(linhas(self.raid(1, 2))["Discos que podem falhar"].startswith("1 (todos menos um"))
        self.assertTrue(linhas(self.raid(1, 4))["Discos que podem falhar"].startswith("3 (todos menos um"))  # RAID 1 de 4 discos: 4 cópias, perde 3
        self.assertEqual(linhas(self.raid(5, 5))["Discos que podem falhar"], "1 disco")
        self.assertEqual(linhas(self.raid(6, 5))["Discos que podem falhar"], "2 discos")
        raid10 = linhas(self.raid(10, 6))["Discos que podem falhar"]
        self.assertTrue(raid10.startswith("1 disco com certeza; até 3 se cada falha cair num par de espelho diferente"), raid10)
        self.assertIn("os dados se perdem", raid10)
        self.assertIn("até 2 se forem de pares diferentes", self.raid(10, 4).entrevista)

    def test_minimo_de_discos_de_cada_nivel_com_erro_claro(self):
        for nivel, minimo, abaixo in ((0, 2, 1), (1, 2, 1), (5, 3, 2), (6, 4, 3), (10, 4, 2), (10, 4, 3)):
            with self.assertRaises(infra.ErroInfra, msg=(nivel, abaixo)) as erro:
                self.raid(nivel, abaixo)
            self.assertEqual(str(erro.exception), f"RAID {nivel} precisa de pelo menos {minimo} discos (você escreveu {abaixo}).")
            self.raid(nivel, minimo)  # O mínimo mesmo vale
        with self.assertRaises(infra.ErroInfra) as erro:
            self.raid(5, 0)
        self.assertIn("você escreveu 0", str(erro.exception))

    def test_raid_10_pede_numero_par(self):
        for impar, vizinhos in ((5, "4 ou 6"), (7, "6 ou 8"), (9, "8 ou 10")):
            with self.assertRaises(infra.ErroInfra, msg=impar) as erro:
                self.raid(10, impar)
            self.assertIn("número par de discos", str(erro.exception))
            self.assertIn(f"Tente {vizinhos}", str(erro.exception))
        self.assertEqual(self.raid(10, 8).numeros["util"], 16)
        self.assertEqual(self.raid(5, 5).numeros["util"], 16)  # Os outros níveis aceitam número ímpar

    def test_numero_de_discos_invalido(self):
        for ruim, trecho in (("", "o campo está vazio"), ("-4", "não pode ser negativo"), ("2,5", "número inteiro"), ("abc", "não entendi"), ("65", "de 0 a 64"),
                             ("100", "de 0 a 64")):
            with self.assertRaises(infra.ErroInfra, msg=ruim) as erro:
                self.raid(5, ruim)
            self.assertTrue(str(erro.exception).startswith("Número de discos: "), str(erro.exception))
            self.assertIn(trecho, str(erro.exception))
        self.assertEqual(self.raid(0, 64).numeros["util"], 64 * 4)
        for ruim in ("0", "-1", "", "grande"):
            with self.assertRaises(infra.ErroInfra, msg=ruim) as erro:
                self.raid(5, 4, ruim)
            self.assertTrue(str(erro.exception).startswith("Tamanho de cada disco: "), str(erro.exception))

    def test_discos_em_gb_e_o_que_o_windows_mostra(self):
        # 4 × 500 GB em RAID 5 = 1500 GB = 1,5 × 10^12 bytes; ÷ 2^40 = 1,36 TiB
        r = self.raid(5, 4, 500, "GB")
        self.assertEqual((r.numeros["util"], linhas(r)["Capacidade útil"]), (1500, milhar(1500) + " GB"))
        self.assertEqual(linhas(r)["No Windows"], "cerca de 1,36 TB (na verdade TiB)")
        # 2 × 100 GB em RAID 0 = 200 GB = 2 × 10^11 bytes; ÷ 2^30 = 186,26 GiB (menos de 1 TiB: o Windows mostra em GB)
        self.assertEqual(linhas(self.raid(0, 2, 100, "GB"))["No Windows"], "cerca de 186,26 GB (na verdade GiB)")
        # 1 TB do fabricante = 10^12 bytes = 931,32 GiB (menos de 1 TiB)
        self.assertEqual(linhas(self.raid(1, 2, 1))["No Windows"], "cerca de 931,32 GB (na verdade GiB)")
        um_tb = self.raid(0, 2, "0,5", "TB")
        self.assertEqual((um_tb.numeros["util"], linhas(um_tb)["No Windows"]), (1, "cerca de 931,32 GB (na verdade GiB)"))

    def test_raid_nao_e_backup_em_todo_resultado(self):
        for nivel, n in ((0, 2), (1, 2), (5, 3), (6, 4), (10, 4)):
            r = self.raid(nivel, n)
            self.assertTrue(r.lembretes[0].startswith("RAID não é backup: "), nivel)
            self.assertTrue(r.entrevista.endswith("RAID não é backup."), nivel)

    def test_discos_diferentes_valem_o_menor_nas_premissas(self):
        self.assertIn("com tamanhos diferentes, todos valem como o menor", self.raid(5, 4).premissas)
        self.assertIn("não desconta disco reserva", self.raid(5, 4).premissas)

    def test_nivel_que_nao_existe_nao_e_erro_de_digitacao(self):
        for ruim in ("RAID 7", "5", "", None):
            with self.assertRaises(ValueError, msg=ruim) as erro:
                calc("raid", nivel=ruim)
            self.assertNotIsInstance(erro.exception, infra.ErroInfra)


class TestBackup(unittest.TestCase):
    def backup(self, **mudancas):
        return calc("backup", **mudancas)

    def test_exemplo_de_2_tb_a_100_mb_por_segundo_em_8_horas(self):
        # 2 TB = 2 × 10^6 MB ÷ 100 MB/s = 20000 s = 5 h 33 min 20 s; a janela de 8 h tem 28800 s: 20000 ÷ 28800 = 69,44%; incremental 5% = 10^5 MB (100 GB)
        # ÷ 100 = 1000 s = 16 min 40 s; 7 dias = 2 TB + 6 × 100 GB = 2,6 TB; velocidade mínima = 2 × 10^6 ÷ 28800 = 69,44 MB/s
        r = self.backup()
        self.assertEqual((r.numeros["s_completo"], r.numeros["uso"], r.numeros["s_incremental"], r.numeros["retencao_mb"]), (20000, Fraction(25, 36), 1000, 26 * 10 ** 5))
        self.assertEqual(r.numeros["minima_mb_por_s"], Fraction(2 * 10 ** 6, 28800))
        self.assertEqual(linhas(r), {"Backup completo": "5 h 33 min 20 s: usa 69,44% da janela, cabe com folga",
                                     "Backup incremental": "16 min 40 s (100 GB por dia): usa 3,47% da janela, cabe com folga",
                                     "Espaço para 7 dias": "2,6 TB (1 completo + 6 incrementais)", "Velocidade mínima para o completo caber": "69,44 MB/s"})
        self.assertEqual(r.entrevista, "Um backup completo de 2 TB a 100 MB/s leva cerca de 5,6 horas e, numa janela de 8 h, cabe com folga; com 5% de mudança por dia "
                                       "o incremental leva uns 17 minutos, e guardar 7 dias pede uns 2,6 TB.")

    def test_as_fronteiras_do_veredito_valem_certinho(self):
        # 720 GB ÷ 100 MB/s = 7200 s = 2 h: com janela de 2,5 h usa exatamente 80%; de 2 h, 100%; abaixo disso, mais de 100%
        casos = (("2,5", Fraction(4, 5), "cabe com folga"), ("2,4", Fraction(5, 6), "cabe, mas apertado"), ("2", 1, "cabe, mas apertado"),
                 ("1,99", Fraction(200, 199), "não cabe"), ("100", Fraction(1, 50), "cabe com folga"), ("1", 2, "não cabe"))
        for janela, uso, veredito in casos:
            r = self.backup(tamanho="720", tamanho_un="GB", janela=janela)
            self.assertEqual((r.numeros["uso"], veredito in linhas(r)["Backup completo"]), (uso, True), (janela, linhas(r)["Backup completo"]))
        self.assertIn("não cabe", self.backup(tamanho="720", tamanho_un="GB", janela="1,5").entrevista)

    def test_incremental_e_retencao(self):
        # mudança 0%: incremental de 0 s e retenção = só o completo; 100%: incremental do tamanho do completo
        zero = self.backup(mudanca="0")
        self.assertEqual((zero.numeros["s_incremental"], zero.numeros["retencao_mb"]), (0, 2 * 10 ** 6))
        self.assertIn("0 s (0 MB por dia)", linhas(zero)["Backup incremental"])
        cheio = self.backup(mudanca="100")
        self.assertEqual((cheio.numeros["s_incremental"], cheio.numeros["retencao_mb"]), (20000, 2 * 10 ** 6 * 7))  # 1 completo + 6 completos
        um_dia = self.backup(dias="1")
        self.assertEqual(um_dia.numeros["retencao_mb"], 2 * 10 ** 6)  # 1 completo + 0 incrementais
        self.assertEqual(linhas(um_dia)["Espaço para 1 dia"], "2 TB (1 completo + 0 incrementais)")
        self.assertEqual(linhas(self.backup(dias="2"))["Espaço para 2 dias"], "2,1 TB (1 completo + 1 incremental)")
        self.assertEqual(self.backup(dias="365").numeros["retencao_mb"], 2 * 10 ** 6 + 364 * 10 ** 5)

    def test_unidades_binarias_e_decimais(self):
        self.assertEqual(self.backup(tamanho="1", tamanho_un="TB").numeros, self.backup(tamanho="1000", tamanho_un="GB").numeros)
        self.assertEqual(self.backup(tamanho="1", tamanho_un="TiB").numeros, self.backup(tamanho="1024", tamanho_un="GiB").numeros)
        self.assertGreater(self.backup(tamanho="1", tamanho_un="TiB").numeros["s_completo"], self.backup(tamanho="1", tamanho_un="TB").numeros["s_completo"])

    def test_janela_zero_velocidade_zero_e_valores_fora_da_faixa(self):
        casos = (("janela", "0", "Janela disponível (horas): precisa ser maior que zero"), ("janela", "-8", "Janela disponível (horas): não pode ser negativo"),
                 ("janela", "", "Janela disponível (horas): escreva um número"), ("velocidade", "0", "Velocidade efetiva (MB/s): precisa ser maior que zero"),
                 ("tamanho", "0", "Tamanho do backup completo: precisa ser maior que zero"), ("mudanca", "101", "escreva um valor de 0 a 100"),
                 ("mudanca", "-1", "Mudança por dia: não pode ser negativo"), ("dias", "0", "escreva um valor de 1 a 365"), ("dias", "366", "escreva um valor de 1 a 365"),
                 ("dias", "2,5", "número inteiro"), ("dias", "", "Dias de retenção: escreva um número"), ("mudanca", "abc", "Mudança por dia: não entendi"))
        for campo, ruim, trecho in casos:
            with self.assertRaises(infra.ErroInfra, msg=(campo, ruim)) as erro:
                self.backup(**{campo: ruim})
            self.assertIn(trecho, str(erro.exception))
        self.assertEqual(self.backup(mudanca="5%").numeros, self.backup(mudanca="5").numeros)

    def test_conta_e_premissas(self):
        r = self.backup()
        self.assertIn("até 80%: cabe com folga; até 100%: cabe, mas apertado; acima disso: não cabe", " ".join(r.conta))
        self.assertIn("Retenção de 7 dias = 1 completo + 6 incrementais = 2 TB + 6 × 100 GB = 2,6 TB.", r.conta)
        self.assertIn("sem compressão nem deduplicação", r.premissas)
        self.assertIn("Simplificação: 1 backup completo + (N − 1) incrementais", r.premissas)


class TestDisponibilidade(unittest.TestCase):
    def tabela(self, pct):
        return [valor for _, valor in sla(SLA_A, pct=pct).linhas]

    def test_99_9_deixa_43_2_minutos_por_mes_de_30_dias(self):
        # 0,1% de 30 × 24 × 60 = 43200 min = 43,2 min = 2592 s = 43 min 12 s; por dia 86,4 s; por semana 604,8 s; por ano 31536 s = 8 h 45 min 36 s
        r = sla(SLA_A, pct="99,9")
        self.assertEqual(linhas(r), {"Por dia": "1 min 26 s", "Por semana": "10 min 5 s", "Por mês (30 dias)": "43 min 12 s", "Por ano (365 dias)": "8 h 45 min 36 s"})
        self.assertEqual(r.numeros["segundos"]["mês (30 dias)"], 2592)
        self.assertTrue(r.entrevista.startswith("99,9% de disponibilidade deixa uns 43 minutos fora do ar por mês"), r.entrevista)
        self.assertEqual(r.entrevista, "99,9% de disponibilidade deixa uns 43 minutos fora do ar por mês e cerca de 8,8 horas por ano.")
        self.assertIn("Mês (30 dias): " + milhar(43200) + " min × 0,1% = 43,2 min = 43 min 12 s.", r.conta)

    def test_as_porcentagens_comuns_de_cada_dia_semana_mes_e_ano(self):
        # fora do ar = (100% − pct) × período em segundos (dia 86400; semana 604800; mês 2592000; ano 31536000), arredondado para o segundo
        esperado = {"99": ["14 min 24 s", "1 h 40 min 48 s", "7 h 12 min", "3 dias 15 h 36 min"],
                    "99,5": ["7 min 12 s", "50 min 24 s", "3 h 36 min", "1 dia 19 h 48 min"],
                    "99,9": ["1 min 26 s", "10 min 5 s", "43 min 12 s", "8 h 45 min 36 s"],
                    "99,95": ["43 s", "5 min 2 s", "21 min 36 s", "4 h 22 min 48 s"],
                    "99,99": ["9 s", "1 min", "4 min 19 s", "52 min 34 s"],
                    "99,999": ["menos de 1 s", "6 s", "26 s", "5 min 15 s"]}
        for pct, valores in esperado.items():
            self.assertEqual(self.tabela(pct), valores, pct)
        self.assertEqual(sorted(esperado), sorted(infra.SUGESTOES_SLA))  # As porcentagens prontas da janela são estas mesmas

    def test_cada_nove_a_mais_divide_o_tempo_por_dez(self):
        seg = [sla(SLA_A, pct=p).numeros["segundos"]["ano (365 dias)"] for p in ("99", "99,9", "99,99", "99,999")]
        self.assertEqual([seg[i] / seg[i + 1] for i in range(3)], [10, 10, 10])

    def test_cem_por_cento_nao_deixa_nada_fora_do_ar(self):
        r = sla(SLA_A, pct="100")
        self.assertEqual(set(linhas(r).values()), {"0 s"})
        self.assertIn("zero segundos", r.entrevista)

    def test_porcentagem_com_virgula_ponto_ou_sinal_de_porcento(self):
        base = sla(SLA_A, pct="99,95").numeros
        for escrito in ("99.95", "99,95%", " 99,95 % ", "99.95%"):
            self.assertEqual(sla(SLA_A, pct=escrito).numeros, base, escrito)
        self.assertEqual(sla(SLA_A, pct="99.999").numeros, sla(SLA_A, pct="99,999").numeros)  # Cinco noves com ponto não vira 99999

    def test_porcentagem_invalida(self):
        for ruim, trecho in (("0", "precisa ser maior que zero"), ("100,5", "maior que zero e até 100"), ("101", "maior que zero e até 100"), ("-99", "não pode ser negativo"),
                             ("", "o campo está vazio"), ("quase cem", "não entendi")):
            with self.assertRaises(infra.ErroInfra, msg=ruim) as erro:
                sla(SLA_A, pct=ruim)
            self.assertTrue(str(erro.exception).startswith("Disponibilidade: "), str(erro.exception))
            self.assertIn(trecho, str(erro.exception))

    def test_o_contrario_minutos_fora_do_ar_viram_porcentagem(self):
        # (período − fora) ÷ período: 43,2 min num mês de 43200 min = 99,9%; 5256 min num ano de 525600 min = 99%; 1,44 min num dia de 1440 min = 99,9%
        casos = (("43,2", "mês (30 dias)", "99,9%"), ("5256", "ano (365 dias)", "99%"), ("1,44", "dia", "99,9%"), ("10,08", "semana", "99,9%"), ("0", "mês (30 dias)", "100%"),
                 (str(43200), "mês (30 dias)", "0%"), ("21,6", "mês (30 dias)", "99,95%"), ("1", "dia", "99,930556%"))
        for fora, periodo, pct in casos:
            r = sla(SLA_B, fora=fora, periodo=periodo)
            self.assertEqual(linhas(r)["Disponibilidade"], pct, (fora, periodo))
        r = sla(SLA_B, fora="43,2", periodo="mês (30 dias)")
        self.assertEqual((r.numeros["pct"], linhas(r)["Tempo fora do ar"], linhas(r)["Período"]), (Fraction(999, 10), "43 min 12 s", "mês (30 dias): " + milhar(43200) + " minutos"))
        self.assertEqual(r.entrevista, "Ficar uns 43 minutos fora do ar em 1 mês (30 dias) dá 99,9% de disponibilidade.")

    def test_o_contrario_recusa_mais_minutos_que_o_periodo_e_valores_ruins(self):
        with self.assertRaises(infra.ErroInfra) as erro:
            sla(SLA_B, fora="50.000", periodo="mês (30 dias)")
        self.assertEqual(str(erro.exception), f"Minutos fora do ar: o período “mês (30 dias)” só tem {milhar(43200)} minutos (você escreveu {milhar(50000)}).")
        sla(SLA_B, fora="1440", periodo="dia")  # O dia inteiro fora do ar: 0%, vale
        for ruim, trecho in (("1441", "só tem"), ("-1", "não pode ser negativo"), ("", "o campo está vazio"), ("muito", "não entendi")):
            with self.assertRaises(infra.ErroInfra, msg=ruim) as erro:
                sla(SLA_B, fora=ruim, periodo="dia")
            self.assertIn(trecho, str(erro.exception))
        with self.assertRaises(ValueError) as erro:
            sla(SLA_B, periodo="década")
        self.assertNotIsInstance(erro.exception, infra.ErroInfra)

    def test_em_serie_a_disponibilidade_multiplica_e_cai(self):
        # 0,999 × 0,999 = 0,998001 = 99,8001%; fora do ar por ano = 0,001999 × 31536000 s = 63040,464 s = 17 h 30 min 40 s
        r = sla(SLA_SERIE, c1="99,9", c2="99,9", c3="", c4="", c5="")
        self.assertEqual(r.numeros["total"], Fraction(998001, 10 ** 6))
        self.assertEqual(linhas(r), {"Disponibilidade em série": "99,8001%", "Fora do ar por ano": "17 h 30 min 40 s",
                                     "Peça mais fraca sozinha": "99,9% (8 h 45 min 36 s fora do ar por ano)"})
        self.assertIn("0,999 × 0,999 = 0,998001 = 99,8001%", " ".join(r.conta))
        self.assertIn("pior que a pior peça sozinha", r.entrevista)
        # 0,999 × 0,995 × 0,99 = 0,98406495
        tres = sla(SLA_SERIE, c1="99,9", c2="99,5", c3="99", c4="", c5="")
        self.assertEqual(tres.numeros["total"], Fraction(98406495, 10 ** 8))
        self.assertEqual(linhas(tres)["Disponibilidade em série"], "98,406495%")
        self.assertEqual(linhas(tres)["Peça mais fraca sozinha"], "99% (3 dias 15 h 36 min fora do ar por ano)")

    def test_em_paralelo_so_para_se_todas_pararem_e_a_disponibilidade_sobe(self):
        # 1 − (0,001 × 0,001) = 0,999999 = 99,9999%; fora do ar por ano = 0,000001 × 31536000 s = 31,536 s = 32 s
        r = sla(SLA_PARALELO, c1="99,9", c2="99,9", c3="", c4="", c5="")
        self.assertEqual(r.numeros["total"], Fraction(999999, 10 ** 6))
        self.assertEqual(linhas(r), {"Disponibilidade em paralelo": "99,9999%", "Fora do ar por ano": "32 s",
                                     "Peça mais forte sozinha": "99,9% (8 h 45 min 36 s fora do ar por ano)"})
        self.assertIn("1 − 0,000001 = 0,999999 = 99,9999%", " ".join(r.conta))
        self.assertIn("melhor que a melhor peça sozinha", r.entrevista)
        três = sla(SLA_PARALELO, c1="99", c2="99", c3="99", c4="", c5="")  # 1 − 0,01³ = 0,999999
        self.assertEqual(três.numeros["total"], Fraction(999999, 10 ** 6))

    def test_serie_nunca_passa_da_pior_peca_e_paralelo_nunca_fica_abaixo_da_melhor(self):
        listas = (["99,9", "99,5"], ["99", "99", "99"], ["99,999", "50"], ["99,99", "99,95", "99,9", "99,5", "99"], ["10", "20", "30", "40", "50"], ["100", "99,9"])
        for lista in listas:
            pcts = [infra.ler_pct(x, "x") for x in lista]
            serie, paralelo = infra.compor(True, lista).numeros["total"] * 100, infra.compor(False, lista).numeros["total"] * 100
            self.assertLessEqual(serie, min(pcts), lista)
            self.assertGreaterEqual(paralelo, max(pcts), lista)
            self.assertLessEqual(paralelo, 100)
        self.assertEqual(infra.compor(True, ["100", "100"]).numeros["total"], 1)
        self.assertEqual(infra.compor(False, ["100", "50"]).numeros["total"], 1)  # Uma peça perfeita: o conjunto é perfeito
        self.assertEqual(linhas(infra.compor(False, ["100", "100"]))["Fora do ar por ano"], "0 s")

    def test_de_2_a_5_componentes_e_os_em_branco_nao_contam(self):
        for poucos in ([], ["99,9"], ["99,9", "", "  ", None], ["", "", "", "", ""]):
            with self.assertRaises(infra.ErroInfra, msg=poucos) as erro:
                infra.compor(True, poucos)
            self.assertIn("pelo menos 2 componentes", str(erro.exception))
        with self.assertRaises(infra.ErroInfra) as erro:
            infra.compor(False, ["99,9"] * 6)
        self.assertEqual(str(erro.exception), "Use no máximo 5 componentes.")
        infra.compor(True, ["99,9"] * 5)  # Cinco vale
        com_vazio = infra.compor(True, ["99,9", "", "99,5"])
        self.assertEqual(com_vazio.numeros, infra.compor(True, ["99,9", "99,5"]).numeros)
        self.assertEqual(sla(SLA_SERIE, c1="99,9", c2="", c3="99,5", c4="", c5="").numeros, com_vazio.numeros)

    def test_componente_com_erro_diz_qual_e(self):
        casos = (("99,9", "abc", "Componente 2: não entendi"), ("99,9", "0", "Componente 2: precisa ser maior que zero"), ("99,9", "101", "Componente 2: escreva um valor maior"),
                 ("99,9", "-5", "Componente 2: não pode ser negativo"))
        for primeiro, segundo, trecho in casos:
            with self.assertRaises(infra.ErroInfra, msg=segundo) as erro:
                infra.compor(True, [primeiro, segundo])
            self.assertTrue(str(erro.exception).startswith(trecho), str(erro.exception))
        with self.assertRaises(infra.ErroInfra) as erro:
            infra.compor(False, ["99,9", "", "99,5", "xx"])
        self.assertTrue(str(erro.exception).startswith("Componente 4: "), str(erro.exception))  # O número é o da posição na janela, não da fila sem os brancos

    def test_modo_que_nao_existe_nao_e_erro_de_digitacao(self):
        with self.assertRaises(ValueError) as erro:
            sla("Componentes em estrela")
        self.assertNotIsInstance(erro.exception, infra.ErroInfra)

    def test_o_campo_de_outro_modo_nao_atrapalha(self):
        sla(SLA_A, pct="99,9", fora="lixo", periodo="dia", c1="lixo", c2="lixo")  # Só o campo do modo escolhido é lido
        sla(SLA_SERIE, pct="lixo", fora="lixo", c1="99,9", c2="99,5")
        sla(SLA_B, pct="lixo", fora="43,2", c1="lixo")


class TestNobreak(unittest.TestCase):
    def nobreak(self, **mudancas):
        return calc("nobreak", **mudancas)

    def test_120_w_com_bateria_de_12_v_7_ah(self):
        # Wh = 12 × 7 × 0,80 × 0,85 = 57,12; minutos = 57,12 ÷ 120 × 60 = 28,56
        r = self.nobreak()
        self.assertEqual((r.numeros["wh"], r.numeros["minutos"], r.numeros["watts"]), (Fraction(1428, 25), Fraction(714, 25), 120))
        self.assertEqual(linhas(r), {"Autonomia (ordem de grandeza)": "uns 29 minutos (28,56 min)", "Energia útil da bateria": "57,12 Wh", "Carga em watts": "120 W",
                                     "Potência mínima do nobreak": "de 150 W a 171,43 W (carga em 80% a 70% da potência dele)"})
        self.assertIn("Bateria: 12 V × 7 Ah = 84 Wh de energia guardada.", r.conta)
        self.assertIn("Autonomia = Wh ÷ W × 60 = 57,12 ÷ 120 × 60 = 28,56 min.", r.conta)

    def test_carga_em_va_vira_watts_pelo_fator_de_potencia(self):
        # 150 VA × 0,7 = 105 W; 57,12 ÷ 105 × 60 = 32,64 min
        r = self.nobreak(carga="150", carga_un="VA", fp="0,7")
        self.assertEqual((r.numeros["watts"], r.numeros["minutos"]), (Fraction(2 * 105, 2), Fraction(816, 25)))
        self.assertEqual(linhas(r)["Carga em watts"], "105 W")
        self.assertIn("Carga em watts = VA × fator de potência = 150 × 0,7 = 105 W.", r.conta)
        self.assertIn("150 VA ligados", r.entrevista)
        self.assertEqual(self.nobreak(carga="150", carga_un="VA", fp="1").numeros, self.nobreak(carga="150", carga_un="W").numeros)  # Fator 1: VA = W

    def test_sem_perdas_a_conta_fica_redonda(self):
        # 12 V × 7 Ah = 84 Wh; com descarga e eficiência de 100%, 84 W duram 60 min e 42 W duram 120 min
        self.assertEqual(self.nobreak(carga="84", descarga="100", eficiencia="100").numeros["minutos"], 60)
        r = self.nobreak(carga="42", descarga="100", eficiencia="100")
        self.assertEqual((r.numeros["minutos"], linhas(r)["Autonomia (ordem de grandeza)"]), (120, "cerca de 2 horas (120 min)"))

    def test_folga_de_70_a_80_por_cento_da_potencia_do_nobreak(self):
        # 120 W ÷ 0,8 = 150 W (carga em 80%) e 120 ÷ 0,7 = 171,43 W (carga em 70%)
        self.assertEqual(self.nobreak().numeros["potencia_minima"], (150, Fraction(1200, 7)))
        self.assertIn("Para 120 W, o nobreak precisa ter de 150 W (carga em 80%) a 171,43 W (carga em 70%).", " ".join(self.nobreak().conta))
        self.assertIn("a carga deve ficar abaixo de 70% a 80% da potência do nobreak", self.nobreak().lembretes[1])

    def test_e_marcada_como_ordem_de_grandeza(self):
        r = self.nobreak()
        self.assertTrue(r.lembretes[0].startswith("ORDEM DE GRANDEZA: bateria velha, calor e carga que muda alteram muito"), r.lembretes)
        self.assertIn("só como ordem de grandeza", r.entrevista)
        self.assertIn("Autonomia (ordem de grandeza)", linhas(r))  # O próprio rótulo do número já avisa

    def test_mais_carga_menos_tempo_e_mais_bateria_mais_tempo(self):
        minutos = lambda **m: self.nobreak(**m).numeros["minutos"]
        self.assertEqual(minutos(carga="240"), minutos() / 2)
        self.assertEqual(minutos(capacidade="14"), minutos() * 2)
        self.assertEqual(minutos(tensao="24"), minutos() * 2)

    def test_fator_de_potencia_so_vale_em_va(self):
        self.nobreak(carga_un="W", fp="abc")  # Em watts o fator nem é lido
        self.assertEqual(self.nobreak(fp="0").numeros, self.nobreak().numeros)
        for ruim, trecho in (("0", "de 0,1 a 1"), ("1,5", "de 0,1 a 1"), ("70", "de 0,1 a 1"), ("", "o campo está vazio"), ("abc", "não entendi"), ("0,09", "de 0,1 a 1")):
            with self.assertRaises(infra.ErroInfra, msg=ruim) as erro:
                self.nobreak(carga_un="VA", fp=ruim)
            self.assertTrue(str(erro.exception).startswith("Fator de potência: "), str(erro.exception))
            self.assertIn(trecho, str(erro.exception))
        self.nobreak(carga_un="VA", fp="0,1")
        self.nobreak(carga_un="VA", fp="1")

    def test_campos_invalidos_dizem_qual_e(self):
        casos = (("carga", "0", "Carga ligada ao nobreak: precisa"), ("carga", "", "Carga ligada ao nobreak: escreva"), ("carga", "-5", "Carga ligada ao nobreak: não pode"),
                 ("tensao", "0", "Tensão da bateria (V): precisa"), ("capacidade", "-1", "Capacidade da bateria (Ah): não pode"),
                 ("eficiencia", "9", "Eficiência do nobreak: escreva um valor de 10 a 100"), ("eficiencia", "101", "Eficiência do nobreak: escreva um valor de 10 a 100"),
                 ("descarga", "9", "Descarga útil da bateria: escreva um valor de 10 a 100"), ("descarga", "100,1", "Descarga útil da bateria: escreva um valor de 10 a 100"),
                 ("descarga", "muita", "Descarga útil da bateria: não entendi"))
        for campo, ruim, trecho in casos:
            with self.assertRaises(infra.ErroInfra, msg=(campo, ruim)) as erro:
                self.nobreak(**{campo: ruim})
            self.assertTrue(str(erro.exception).startswith(trecho), str(erro.exception))
        self.nobreak(eficiencia="10", descarga="10")  # As pontas valem
        self.assertEqual(self.nobreak(eficiencia="85%", descarga="80%").numeros, self.nobreak().numeros)

    def test_unidade_da_carga_que_nao_existe(self):
        with self.assertRaises(ValueError) as erro:
            self.nobreak(carga_un="kW")
        self.assertNotIsInstance(erro.exception, infra.ErroInfra)


class TestConversor(unittest.TestCase):
    def converter(self, valor, unidade):
        return calc("conversor", valor=str(valor), unidade=unidade)

    def test_1_tb_em_todas_as_unidades(self):
        r = self.converter(1, "TB")
        esperado = {"bit": 8 * 10 ** 12, "byte": 10 ** 12, "KB": 10 ** 9, "MB": 10 ** 6, "GB": 1000, "TB": 1, "KiB": Fraction(10 ** 12, 2 ** 10),
                    "MiB": Fraction(10 ** 12, 2 ** 20), "GiB": Fraction(10 ** 12, 2 ** 30), "TiB": Fraction(10 ** 12, 2 ** 40)}
        self.assertEqual(r.numeros, esperado)
        self.assertEqual([rotulo for rotulo, _ in r.linhas], list(infra.UNIDADES))
        tabela = linhas(r)
        self.assertEqual((tabela["GB"], tabela["TB"], tabela["GiB"], tabela["TiB"], tabela["MiB"]), ("1.000", "1", "931,3226", "0,9095", "953.674,3164"))
        self.assertEqual((tabela["MB"].replace(".", ""), tabela["MB"].count("."), tabela["bit"].replace(".", "")), ("1000000", 2, "8" + "0" * 12))  # Ponto de milhar
        self.assertIn("cerca de 931 GiB no Windows", r.lembretes[0])
        self.assertTrue(r.lembretes[0].startswith("Um disco de 1 TB aparece"))

    def test_bits_e_bytes(self):
        self.assertEqual(self.converter(1, "byte").numeros["bit"], 8)
        self.assertEqual(self.converter(8, "bit").numeros["byte"], 1)
        self.assertEqual(self.converter(1, "bit").numeros["byte"], Fraction(1, 8))
        self.assertEqual(linhas(self.converter(1, "bit"))["byte"], "0,125")
        self.assertEqual(self.converter(1, "KB").numeros["bit"], 8000)

    def test_decimal_x_binario(self):
        self.assertEqual(self.converter(1, "KiB").numeros["byte"], 1024)
        self.assertEqual(self.converter(1, "KB").numeros["byte"], 1000)
        self.assertEqual(self.converter(1, "KB").numeros["KiB"], Fraction(1000, 1024))
        self.assertEqual(linhas(self.converter(1, "KB"))["KiB"], "0,9766")
        self.assertEqual(self.converter(1, "TiB").numeros["GiB"], 1024)
        self.assertEqual(self.converter(1, "GiB").numeros["MB"], Fraction(2 ** 30, 10 ** 6))

    def test_de_qualquer_unidade_para_todas_as_outras_ida_e_volta(self):
        for origem, destino in itertools.permutations(infra.UNIDADES, 2):
            ida = self.converter(1, origem).numeros[destino]
            self.assertEqual(ida * infra.UNIDADES[destino], infra.UNIDADES[origem], (origem, destino))  # O que cabe em 1 origem, medido em destinos
            self.assertEqual(self.converter(1, destino).numeros[origem], 1 / ida, (origem, destino))  # E a volta é o inverso
        for unidade in infra.UNIDADES:
            self.assertEqual(self.converter(1, unidade).numeros[unidade], 1)

    def test_contas_exatas_nos_dois_sentidos(self):
        casos = (("1024", "KiB", "MiB", 1), ("1", "MiB", "KiB", 1024), ("1000", "KB", "MB", 1), ("1", "MB", "KB", 1000), ("1024", "GiB", "TiB", 1), ("8", "bit", "byte", 1),
                 ("1", "byte", "bit", 8), ("1,5", "TB", "GB", 1500), ("1.500", "MB", "GB", Fraction(3, 2)), ("0,5", "KiB", "byte", 512))
        for valor, de, para, resultado in casos:
            self.assertEqual(self.converter(valor, de).numeros[para], resultado, (valor, de, para))

    def test_a_frase_muda_com_o_tipo_de_unidade(self):
        self.assertEqual(self.converter(1, "TB").entrevista, "1 TB do fabricante equivale a 0,9095 TiB, que é o que o Windows mostra (ele escreve TB): o fabricante conta de "
                                                             "1.000 em 1.000 e o Windows de 1.024 em 1.024.")
        self.assertIn("2 GB do fabricante equivalem a 1,8626 GiB", self.converter(2, "GB").entrevista)
        self.assertEqual(self.converter(1, "TiB").entrevista, "1 TiB no Windows equivale a 1,0995 TB do fabricante, que conta de 1.000 em 1.000.")
        self.assertEqual(self.converter(1, "byte").entrevista, "1 byte equivale a 8 bits (1 byte tem 8 bits).")
        self.assertEqual(self.converter(16, "bit").entrevista, "16 bits equivalem a 2 bytes (1 byte tem 8 bits).")
        self.assertEqual(self.converter(1, "bit").entrevista, "1 bit equivale a 0,125 byte (1 byte tem 8 bits).")

    def test_valor_invalido(self):
        for ruim, trecho in (("0", "precisa ser maior que zero"), ("", "o campo está vazio"), ("-1", "não pode ser negativo"), ("muito", "não entendi"), ("1" + "0" * 16, "grande demais")):
            with self.assertRaises(infra.ErroInfra, msg=ruim) as erro:
                self.converter(ruim, "GB")
            self.assertTrue(str(erro.exception).startswith("Valor: "), str(erro.exception))
            self.assertIn(trecho, str(erro.exception))
        with self.assertRaises(ValueError) as erro:
            self.converter(1, "PB")
        self.assertNotIsInstance(erro.exception, infra.ErroInfra)

    def test_numero_muito_pequeno_vira_notacao_cientifica_curta(self):
        r = self.converter(1, "bit")
        self.assertEqual(linhas(r)["TiB"], "1,14e-13")
        self.assertEqual(self.converter("0,001", "byte").numeros["bit"], Fraction(8, 1000))


class TestTextosDeTodosOsResultados(unittest.TestCase):
    def todos(self):
        """O resultado de cada calculadora (e cada modo da de SLA) com os valores de exemplo."""
        achados = {c.id: infra.calcular(c.id, padrao(c.id)) for c in infra.CALCULADORAS}
        for modo in infra.MODOS_SLA:
            achados[f"sla/{modo}"] = sla(modo)
        return achados

    def test_todo_resultado_traz_numeros_conta_frase_de_entrevista_e_premissas(self):
        for nome, r in self.todos().items():
            with self.subTest(nome):
                self.assertTrue(r.titulo and r.linhas and all(rotulo and valor for rotulo, valor in r.linhas))
                self.assertGreaterEqual(len(r.conta), 1)
                self.assertTrue(all(isinstance(passo, str) and passo.endswith(".") for passo in r.conta), r.conta)
                self.assertTrue(r.entrevista.endswith(".") and re.search(r"\d", r.entrevista), r.entrevista)  # Uma frase montada com os valores calculados
                self.assertGreater(len(r.premissas), 40)
                self.assertIsInstance(r.lembretes, list)

    def test_o_texto_para_copiar_tem_todas_as_partes_em_ordem(self):
        for nome, r in self.todos().items():
            texto = infra.texto_do_resultado(r)
            with self.subTest(nome):
                self.assertTrue(texto.startswith(r.titulo + "\n\n"))
                posicoes = [texto.index(parte) for parte in ("A conta:\n1) ", "Como dizer na entrevista:\n“", "Premissas: ")]
                self.assertEqual(posicoes, sorted(posicoes))
                for rotulo, valor in r.linhas:
                    self.assertIn(rotulo + ":", texto)
                    self.assertIn(valor, texto)
                self.assertIn(r.entrevista, texto)
                for aviso in r.lembretes:
                    self.assertIn("⚠ " + aviso, texto)

    def test_os_valores_da_tabela_ficam_alinhados_na_mesma_coluna(self):
        for nome, r in self.todos().items():
            corpo = infra.texto_do_resultado(r).split("\n\n")[1].split("\n")
            self.assertEqual(len(corpo), len(r.linhas), nome)
            self.assertEqual(len({re.match(r"[^:]+:\s*", linha).end() for linha in corpo}), 1, nome)

    def test_nenhum_texto_mostra_detalhe_tecnico_do_python(self):
        for nome, r in self.todos().items():
            texto = infra.texto_do_resultado(r)
            self.assertIsNone(re.search(r"Fraction|None|\{|\}|\bnan\b|\binf\b|e\+\d|Traceback", texto), nome)

    def test_toda_mensagem_de_erro_esta_em_portugues(self):
        ruins = ("", "abc", "-1", "0", "1e3", "1" + "0" * 16, "99,9,9")
        for calculadora in infra.CALCULADORAS:
            numericos = [c.nome for c in calculadora.campos if not c.opcoes and c.padrao != ""]
            for campo, ruim in itertools.product(numericos, ruins):
                valores = {**padrao(calculadora.id), campo: ruim}
                if calculadora.id == "sla":
                    valores["modo"] = {"pct": SLA_A, "fora": SLA_B}.get(campo, SLA_SERIE)
                try:
                    infra.calcular(calculadora.id, valores)
                except infra.ErroInfra as erro:  # Qualquer outro tipo de erro sobe e derruba o teste: é o que não pode acontecer
                    self.assertRegex(str(erro), r"^[A-ZÀ-Ú].*\.$", (calculadora.id, campo, ruim))  # Frase completa, com maiúscula e ponto final
                    self.assertIsNone(re.search(r"Fraction|invalid|literal|Error|None|Traceback|\{", str(erro)), (calculadora.id, campo, str(erro)))


class TestRegistro(unittest.TestCase):
    def test_as_seis_calculadoras_na_ordem(self):
        self.assertEqual([c.id for c in infra.CALCULADORAS], ["transferencia", "raid", "backup", "sla", "nobreak", "conversor"])
        self.assertEqual([c.titulo for c in infra.CALCULADORAS], ["Tempo de transferência", "Capacidade de RAID", "Janela de backup", "Disponibilidade e SLA",
                                                                  "Nobreak (autonomia)", "Conversor de unidades"])
        for c in infra.CALCULADORAS:
            self.assertGreater(len(c.resumo), 25, c.id)
            self.assertTrue(re.fullmatch(r"[a-z0-9_]{1,30}", c.id))

    def test_campos_bem_formados(self):
        for c in infra.CALCULADORAS:
            nomes = [campo.nome for campo in c.campos]
            self.assertEqual(len(nomes), len(set(nomes)), c.id)
            menus = {campo.nome: campo for campo in c.campos if campo.opcoes}
            for campo in c.campos:
                self.assertTrue(re.fullmatch(r"[a-z0-9_]{1,30}", campo.nome), campo.nome)  # O nome vira campo da página do celular
                self.assertIsInstance(campo.padrao, str)
                if campo.opcoes:
                    self.assertIn(campo.padrao, campo.opcoes, campo.nome)
                    self.assertEqual(len(campo.opcoes), len(set(campo.opcoes)))
                    self.assertTrue(campo.nome not in ("modo",) or campo.rotulo, campo.nome)  # Menu sem rótulo só para unidade, na linha do campo de cima
                else:
                    self.assertTrue(campo.rotulo, campo.nome)
                if campo.quando:
                    self.assertIn(campo.quando[0], menus, campo.nome)  # Só depende da escolha de um menu
                    self.assertTrue(set(campo.quando[1]) <= set(menus[campo.quando[0]].opcoes), campo.nome)
                if campo.sugestoes:
                    self.assertIsNone(campo.opcoes)
                    self.assertIn(campo.padrao, campo.sugestoes)
            self.assertFalse(c.campos[0].opcoes and not c.campos[0].rotulo, c.id)  # O primeiro campo tem rótulo (o menu sem rótulo vem junto de outro)

    def test_os_valores_de_exemplo_calculam_sem_erro(self):
        for c in infra.CALCULADORAS:
            self.assertEqual(infra.calcular(c.id, padrao(c.id)).titulo, c.titulo)

    def test_visiveis_depende_do_menu(self):
        sla_ = infra.calculadora("sla")
        nomes = lambda modo: [campo.nome for campo in infra.visiveis(sla_, {"modo": modo})]
        self.assertEqual(nomes(SLA_A), ["modo", "pct"])
        self.assertEqual(nomes(SLA_B), ["modo", "fora", "periodo"])
        self.assertEqual(nomes(SLA_SERIE), ["modo", "c1", "c2", "c3", "c4", "c5"])
        self.assertEqual(nomes(SLA_PARALELO), nomes(SLA_SERIE))
        self.assertEqual(nomes(None), ["modo"])
        nobreak = infra.calculadora("nobreak")
        self.assertNotIn("fp", [c.nome for c in infra.visiveis(nobreak, {"carga_un": "W"})])
        self.assertIn("fp", [c.nome for c in infra.visiveis(nobreak, {"carga_un": "VA"})])
        self.assertEqual([c.nome for c in infra.visiveis(infra.calculadora("raid"), {})], [c.nome for c in infra.calculadora("raid").campos])

    def test_calculadora_e_calcular_com_dados_impossiveis(self):
        for ruim in ("nao_existe", "", None, ["raid"], 5):
            with self.assertRaises(ValueError, msg=ruim):
                infra.calculadora(ruim)
        with self.assertRaises(ValueError):
            infra.calcular("raid", "texto")
        with self.assertRaises(ValueError):
            infra.calcular("nao_existe", {})

    def test_menu_que_falta_vale_o_padrao_e_numero_que_falta_e_erro(self):
        self.assertEqual(infra.calcular("raid", {"discos": "4", "disco": "4"}).numeros, calc("raid").numeros)  # Nivel e unidade vieram do padrão
        with self.assertRaises(infra.ErroInfra) as erro:
            infra.calcular("raid", {})
        self.assertIn("Número de discos: escreva um número", str(erro.exception))


class TestNadaNoBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_calcular_e_montar_o_texto_nao_tocam_no_banco(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), mock.patch.object(cand_db, "meta_salvar",
                                                                                                                          side_effect=AssertionError("gravou no banco")):
            for c in infra.CALCULADORAS:
                infra.texto_do_resultado(infra.calcular(c.id, padrao(c.id)))
            for modo in infra.MODOS_SLA:
                infra.texto_do_resultado(sla(modo))
            with self.assertRaises(infra.ErroInfra):
                calc("transferencia", tamanho="")
        chaves = [chave for chave, _ in cand_db.meta_com_prefixo("")]  # Todas as anotações do app (a pasta é a temporária do teste)
        self.assertEqual([c for c in chaves if re.search(r"infra|raid|backup|sla|nobreak|conversor", c)], [])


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
        return nomes, ast.get_docstring(arvore)

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        logica, doc_logica = self.imports("calculadoras_infra")
        celular_, doc_celular = self.imports("celular_infra")
        tela, doc_tela = self.imports("calculadoras_infra_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, set())  # A conta não depende de nenhum outro módulo do app (nem do banco)
        self.assertEqual({i for i in celular_ | tela if i.startswith("modules")} - {"modules.calculadoras_infra", "modules.celular_telas", "modules.ui_tema"}, set())

    def test_nenhum_arquivo_tem_numero_de_9_digitos_nem_de_versao(self):
        for nome in ARQUIVOS:
            with open(os.path.join(RAIZ, nome), encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fonte), nome)  # A faxina de privacidade confundiria com CPF ou telefone
            self.assertIsNone(re.search(r"\b\d+\.\d+\.\d+", fonte), nome)  # Nem com versão do app

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(infra_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(infra_gui.abrir).bind(None, None)

    def test_o_emoji_do_titulo_nao_repete_o_de_outra_funcao(self):
        emoji = infra_gui.TITULO.split()[0]
        self.assertEqual(emoji, celular_infra.TITULO.split()[0])
        self.assertEqual(infra_gui.TITULO, celular_infra.TITULO)
        self.assertEqual(infra_gui.TITULO, "💽 Calculadoras de infraestrutura")
        self.assertNotEqual(emoji, "🧮")  # É o da Calculadora de redes
        with open(os.path.join(PASTA_DOS_MODULOS, "novas_funcoes_gui.py"), encoding="utf-8") as arquivo:
            titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', arquivo.read(), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        with open(os.path.join(RAIZ, "main_app.py"), encoding="utf-8") as arquivo:
            self.assertNotIn(emoji, re.findall(r'\("\w+", "(\S+)\s', arquivo.read()))  # Nem o de uma página do menu
        outros = [importlib.import_module("modules." + n) for n in celular.ADAPTADORES if n != "celular_infra"]  # Depois da junção, ele mesmo está na lista
        self.assertNotIn(celular_infra.ID, [m.ID for m in outros])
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
        refs = infra_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def linhas_na_tela(self, refs):
        """Os campos que mandam em cada linha que está à vista (a unidade fica na linha do campo dela)."""
        return [nome for quadro, nome in refs["linhas"] if quadro.winfo_manager()]

    def test_abre_escondida_com_a_primeira_calculadora_e_os_numeros_de_exemplo(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "💽 Calculadoras de infraestrutura")
        self.assertIn("<Key-Escape>", refs["dialogo"].bind())  # Esc fecha
        self.assertEqual(list(refs["botoes"]), [c.id for c in infra.CALCULADORAS])
        self.assertEqual([b.cget("text") for b in refs["botoes"].values()], [c.titulo for c in infra.CALCULADORAS])
        self.assertEqual(refs["estado"], {"id": "transferencia", "resultado": None})
        self.assertEqual(refs["titulo_calculadora"].cget("text"), "Tempo de transferência")
        self.assertEqual(refs["resumo"].cget("text"), infra.calculadora("transferencia").resumo)
        self.assertEqual({nome: campo.get() for nome, campo in refs["campos"].items()}, padrao("transferencia"))
        self.assertEqual(self.texto(refs["resultado"]), infra_gui.SEM_RESULTADO)
        self.assertEqual(refs["resultado"].cget("state"), "disabled")  # Só leitura
        self.assertEqual((refs["mensagem"].cget("text"), refs["aviso_copia"].cget("text")), ("", ""))
        self.assertEqual(refs["botoes"]["transferencia"].cget("fg_color"), tuple(infra_gui.tema.cor_par("nav_ativo")))  # A escolhida fica destacada
        self.assertEqual({b.cget("fg_color") for i, b in refs["botoes"].items() if i != "transferencia"}, {"transparent"})

    def test_cada_calculadora_mostra_os_seus_campos_com_os_valores_de_exemplo(self):
        refs = self.abrir()
        for c in infra.CALCULADORAS:
            with self.subTest(c.id):
                refs["escolher"](c.id)
                self.assertEqual(refs["estado"]["id"], c.id)
                self.assertEqual((refs["titulo_calculadora"].cget("text"), refs["resumo"].cget("text")), (c.titulo, c.resumo))
                self.assertEqual(list(refs["campos"]), [campo.nome for campo in c.campos])
                self.assertEqual({nome: campo.get() for nome, campo in refs["campos"].items()}, padrao(c.id))
                esperado = [campo.nome for campo in infra.visiveis(c, padrao(c.id)) if campo.rotulo]
                self.assertEqual(self.linhas_na_tela(refs), esperado)
                self.assertEqual({b.cget("fg_color") for i, b in refs["botoes"].items() if i != c.id}, {"transparent"})
                self.assertNotEqual(refs["botoes"][c.id].cget("fg_color"), "transparent")
        with self.assertRaises(ValueError):
            refs["escolher"]("nao_existe")

    def test_os_menus_e_as_sugestoes_tem_as_opcoes_da_calculadora(self):
        refs = self.abrir()
        for c in infra.CALCULADORAS:
            refs["escolher"](c.id)
            for campo in c.campos:
                if campo.opcoes:
                    self.assertEqual(list(refs["campos"][campo.nome].cget("values")), list(campo.opcoes), (c.id, campo.nome))
                if campo.sugestoes:
                    self.assertIsInstance(refs["campos"][campo.nome], ctk.CTkComboBox)
                    self.assertEqual(list(refs["campos"][campo.nome].cget("values")), list(campo.sugestoes))

    def test_calcular_mostra_o_mesmo_texto_do_modulo_em_cada_calculadora(self):
        refs = self.abrir()
        for c in infra.CALCULADORAS:
            with self.subTest(c.id):
                refs["escolher"](c.id)
                r = refs["calcular"]()
                self.assertEqual(self.texto(refs["resultado"]), infra.texto_do_resultado(infra.calcular(c.id, padrao(c.id))))
                self.assertIs(refs["estado"]["resultado"], r)
                self.assertEqual(refs["mensagem"].cget("text"), "")

    def test_o_botao_calcular_e_o_enter_dos_campos_fazem_o_mesmo(self):
        refs = self.abrir()
        refs["botao_calcular"].invoke()
        self.assertIn("6 h 56 min 40 s", self.texto(refs["resultado"]))
        for nome in ("tamanho", "link", "eficiencia"):
            self.assertTrue(refs["campos"][nome]._entry.bind("<Return>"), nome)  # Enter num campo calcula
        refs["escolher"]("sla")
        self.assertTrue(refs["campos"]["pct"]._entry.bind("<Return>"))  # Também no que tem sugestões

    def test_o_que_foi_digitado_entra_na_conta(self):
        refs = self.abrir()
        for nome, valor in (("tamanho", "1"), ("tamanho_un", "GB"), ("link", "100"), ("link_un", "Mbps"), ("eficiencia", "100")):
            refs["definir"](nome, valor)
        refs["calcular"]()
        self.assertIn("1 min 20 s", self.texto(refs["resultado"]))
        refs["definir"]("link", "1")
        refs["definir"]("link_un", "Gbps")  # O menu também vale
        refs["calcular"]()
        self.assertIn("Tempo de transferência: 8 s", self.texto(refs["resultado"]))

    def test_o_menu_certo_mostra_e_esconde_campos(self):
        refs = self.abrir()
        refs["escolher"]("nobreak")
        self.assertNotIn("fp", self.linhas_na_tela(refs))
        self.assertEqual(refs["campos"]["fp"].master.winfo_manager(), "")  # Escondido, não destruído: o valor dele continua lá
        refs["definir"]("carga_un", "VA")
        self.assertIn("fp", self.linhas_na_tela(refs))
        self.assertEqual(self.linhas_na_tela(refs), ["carga", "fp", "tensao", "capacidade", "eficiencia", "descarga"])
        refs["definir"]("carga_un", "W")
        self.assertNotIn("fp", self.linhas_na_tela(refs))
        refs["escolher"]("sla")
        self.assertEqual(self.linhas_na_tela(refs), ["modo", "pct"])
        refs["campos"]["modo"]._dropdown_callback(SLA_B)  # É o que o clique numa opção do menu chama: prova que o menu está ligado
        self.assertEqual(self.linhas_na_tela(refs), ["modo", "fora", "periodo"])
        refs["definir"]("modo", SLA_SERIE)
        self.assertEqual(self.linhas_na_tela(refs), ["modo", "c1", "c2", "c3", "c4", "c5"])
        refs["definir"]("modo", SLA_PARALELO)
        self.assertEqual(self.linhas_na_tela(refs), ["modo", "c1", "c2", "c3", "c4", "c5"])
        refs["definir"]("modo", SLA_A)
        self.assertEqual(self.linhas_na_tela(refs), ["modo", "pct"])

    def test_a_calculadora_de_sla_calcula_cada_modo(self):
        refs = self.abrir()
        refs["escolher"]("sla")
        refs["calcular"]()
        self.assertIn("Por mês (30 dias):  43 min 12 s", self.texto(refs["resultado"]))
        refs["definir"]("pct", "99.99")  # Ponto decimal também vale
        refs["calcular"]()
        self.assertIn("4 min 19 s", self.texto(refs["resultado"]))
        refs["campos"]["pct"].set("99,5")  # Uma das sugestões do menu
        refs["calcular"]()
        self.assertIn("3 h 36 min", self.texto(refs["resultado"]))
        refs["definir"]("modo", SLA_B)
        refs["calcular"]()
        self.assertIn("Disponibilidade:  99,9%", self.texto(refs["resultado"]))
        refs["definir"]("modo", SLA_SERIE)
        refs["definir"]("c3", "")
        refs["calcular"]()
        self.assertIn("99,8001%", self.texto(refs["resultado"]))
        refs["definir"]("modo", SLA_PARALELO)
        refs["calcular"]()
        self.assertIn("99,9999%", self.texto(refs["resultado"]))
        refs["definir"]("c2", "")  # Só uma peça preenchida: não dá para combinar
        self.assertIsNone(refs["calcular"]())
        self.assertIn("pelo menos 2 componentes", refs["mensagem"].cget("text"))

    def test_erro_de_digitacao_mostra_a_mensagem_e_tira_o_resultado_velho(self):
        refs = self.abrir()
        refs["calcular"]()
        self.assertIsNotNone(refs["estado"]["resultado"])
        refs["definir"]("tamanho", "abc")
        self.assertIsNone(refs["calcular"]())
        self.assertEqual(refs["mensagem"].cget("text"), "✘ Tamanho do arquivo: não entendi “abc”. Escreva só o número, como 1.500,5 ou 1500.5.")
        self.assertEqual(refs["mensagem"].cget("text_color"), tuple(infra_gui.tema.cor_par("erro")))
        self.assertEqual(self.texto(refs["resultado"]), infra_gui.SEM_RESULTADO)  # Nada de resultado velho ao lado de um número com erro
        self.assertIsNone(refs["estado"]["resultado"])
        refs["definir"]("tamanho", "500")
        self.assertIsNotNone(refs["calcular"]())
        self.assertEqual(refs["mensagem"].cget("text"), "")

    def test_numero_gigante_vira_mensagem_e_nao_erro_do_python(self):
        refs = self.abrir()
        for enorme in ("9" * 6000, "1" * 100 + ",5"):
            refs["definir"]("tamanho", enorme)
            self.assertIsNone(refs["calcular"]())
            self.assertTrue(refs["mensagem"].cget("text").startswith("✘ Tamanho do arquivo: não entendi “"))
            self.assertLess(len(refs["mensagem"].cget("text")), 300)

    def test_cada_calculadora_mostra_o_erro_dela_em_portugues(self):
        casos = (("transferencia", "eficiencia", "5", "✘ Eficiência do link: escreva um valor de 10 a 100 (você escreveu 5)."),
                 ("raid", "discos", "2", "✘ RAID 5 precisa de pelo menos 3 discos (você escreveu 2)."),
                 ("backup", "janela", "0", "✘ Janela disponível (horas): precisa ser maior que zero."),
                 ("sla", "pct", "100,5", "✘ Disponibilidade: escreva um valor maior que zero e até 100 (você escreveu 100,5)."),
                 ("nobreak", "carga", "", "✘ Carga ligada ao nobreak: escreva um número (o campo está vazio)."),
                 ("conversor", "valor", "-1", "✘ Valor: não pode ser negativo."))
        refs = self.abrir()
        for id_, campo, valor, mensagem in casos:
            with self.subTest(id_):
                refs["escolher"](id_)
                refs["definir"](campo, valor)
                self.assertIsNone(refs["calcular"]())
                self.assertEqual(refs["mensagem"].cget("text"), mensagem)

    def test_copiar_leva_o_resultado_e_a_frase_para_a_area_de_transferencia(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        self.assertFalse(refs["copiar"]())  # Sem resultado, não copia nada
        self.assertFalse(refs["copiar_frase"]())
        self.assertEqual(refs["aviso_copia"].cget("text"), "Calcule primeiro.")
        anexar.assert_not_called()
        r = refs["calcular"]()
        self.assertTrue(refs["copiar"]())
        anexar.assert_called_once_with(infra.texto_do_resultado(r))
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Copiado")
        anexar.reset_mock()
        refs["botao_copiar_frase"].invoke()
        anexar.assert_called_once_with(r.entrevista)
        self.assertNotIn("“", r.entrevista)  # A frase vai sem aspas: quem cola põe as dela
        anexar.reset_mock()
        refs["botao_copiar"].invoke()
        anexar.assert_called_once_with(infra.texto_do_resultado(r))
        self.assertGreaterEqual(limpar.call_count, 3)
        refs["definir"]("tamanho", "xx")
        refs["calcular"]()  # Com erro, não sobra resultado velho para copiar
        anexar.reset_mock()
        self.assertFalse(refs["copiar"]())
        anexar.assert_not_called()

    def test_cada_calculadora_lembra_o_que_foi_escrito_nela_enquanto_a_janela_esta_aberta(self):
        refs = self.abrir()
        refs["definir"]("tamanho", "777")
        refs["definir"]("link_un", "Gbps")
        refs["calcular"]()
        refs["escolher"]("raid")
        self.assertEqual(self.texto(refs["resultado"]), infra_gui.SEM_RESULTADO)  # O resultado da outra não fica na tela
        self.assertIsNone(refs["estado"]["resultado"])
        refs["definir"]("discos", "6")
        refs["definir"]("nivel", "RAID 6")
        refs["escolher"]("transferencia")
        self.assertEqual((refs["campos"]["tamanho"].get(), refs["campos"]["link_un"].get()), ("777", "Gbps"))
        refs["escolher"]("raid")
        self.assertEqual((refs["campos"]["discos"].get(), refs["campos"]["nivel"].get()), ("6", "RAID 6"))
        refs["escolher"]("conversor")
        self.assertEqual(refs["campos"]["valor"].get(), "1")  # Nunca mexida: o exemplo
        outra = self.abrir()
        self.assertEqual(outra["campos"]["tamanho"].get(), "500")  # A janela nova começa do zero: nada fica guardado

    def test_escolher_a_calculadora_que_ja_esta_na_tela_nao_apaga_nada(self):
        refs = self.abrir()
        refs["definir"]("tamanho", "12")
        r = refs["calcular"]()
        refs["botoes"]["transferencia"].invoke()
        self.assertEqual(refs["campos"]["tamanho"].get(), "12")
        self.assertIs(refs["estado"]["resultado"], r)
        self.assertIn("Tempo de transferência", self.texto(refs["resultado"]))
        refs["botoes"]["backup"].invoke()  # O clique no botão da lista troca de calculadora
        self.assertEqual(refs["estado"]["id"], "backup")

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))  # Não dá para apertar a tecla numa janela escondida: confere que o Esc chama a função do botão
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_cabe_na_janela_de_940_por_700_em_todos_os_casos(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada coluna pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])

        def confere(texto):
            refs["dialogo"].update_idletasks()
            self.assertLessEqual(refs["esquerda"].winfo_reqheight() / escala, 600, texto)  # A janela tem 700; o título, as margens e o Fechar ocupam uns 90
            self.assertLessEqual(refs["direita"].winfo_reqheight() / escala, 600, texto)
            self.assertLessEqual(refs["corpo"].winfo_reqwidth() / escala, 916, texto)  # E tem 940 de largura menos as margens

        for c in infra.CALCULADORAS:
            refs["escolher"](c.id)
            refs["calcular"]()
            confere(c.id)
        refs["escolher"]("nobreak")
        refs["definir"]("carga_un", "VA")  # O formulário mais alto do nobreak
        refs["calcular"]()
        confere("nobreak em VA")
        refs["escolher"]("sla")
        for modo in infra.MODOS_SLA:
            refs["definir"]("modo", modo)
            refs["calcular"]()
            confere(modo)
        refs["definir"]("modo", SLA_SERIE)
        for nome in ("c1", "c2", "c3", "c4", "c5"):
            refs["definir"](nome, "abc")
        refs["calcular"]()  # Com a mensagem de erro no lugar
        confere("erro")
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_nada_vai_para_o_banco(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), mock.patch.object(
                cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            self.copiando()
            refs = self.abrir()
            for c in infra.CALCULADORAS:
                refs["escolher"](c.id)
                refs["calcular"]()
                refs["copiar"]()
                refs["copiar_frase"]()
            refs["definir"]("valor", "")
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

    def estado(self, id_, **escolhas):
        """Os dados que um botão do celular leva: a calculadora e os menus (os que não vierem valem o exemplo)."""
        menus = {c.nome: c.padrao for c in infra.calculadora(id_).campos if c.opcoes}
        return {"c": id_, "o": {**menus, **escolhas}}

    def agir(self, acao, dados, **campos):
        return celular.validar(celular_infra.agir(acao, dados, campos))

    def rotulos(self, tela, indice):
        """Os nomes dos botões do bloco de opções número `indice` (o ✔ marca o escolhido)."""
        return [i["rotulo"] for i in self.blocos(tela, "opcoes")[indice]["itens"]]

    def calcular(self, id_, escolhas=None, **campos):
        return self.agir("calcular", self.estado(id_, **(escolhas or {})), **campos)

    def test_a_funcao_tem_o_que_o_motor_pede(self):
        self.assertEqual(celular_infra.ID, "infra")
        self.assertTrue(re.fullmatch(r"[a-z0-9_]{1,30}", celular_infra.ID))
        self.assertEqual(celular_infra.TITULO, "💽 Calculadoras de infraestrutura")
        self.assertGreater(len(celular_infra.RESUMO), 25)
        for palavra in ("RAID", "backup", "SLA", "nobreak", "link"):  # É por elas que a lupa do celular acha a função
            self.assertIn(palavra, celular_infra.RESUMO)
        self.assertEqual(list(inspect.signature(celular_infra.abrir).parameters), [])
        self.assertEqual(list(inspect.signature(celular_infra.agir).parameters), ["acao", "dados", "campos"])

    def test_abre_com_a_lista_das_6_calculadoras(self):
        tela = celular.validar(celular_infra.abrir())
        self.assertEqual(tela["titulo"], celular_infra.TITULO)
        self.assertFalse(tela["manter"])
        itens = self.blocos(tela, "opcoes")[0]["itens"]
        self.assertEqual([i["rotulo"] for i in itens], [c.titulo for c in infra.CALCULADORAS])
        self.assertEqual([i["detalhe"] for i in itens], [c.resumo for c in infra.CALCULADORAS])
        self.assertEqual([(i["acao"], i["dados"]) for i in itens], [("calc", {"c": c.id}) for c in infra.CALCULADORAS])
        self.assertIn("Os números que já vêm nos campos são um exemplo", self.textos(tela))
        self.assertEqual((len(self.blocos(tela, "campo")), len(tela["blocos"])), (0, 2))

    def test_cada_calculadora_abre_com_os_campos_e_os_menus_de_exemplo(self):
        for c in infra.CALCULADORAS:
            with self.subTest(c.id):
                tela = self.agir("calc", {"c": c.id})
                self.assertFalse(tela["manter"])  # Abrir uma calculadora começa do topo
                esperado = {campo.nome: campo.padrao for campo in infra.visiveis(c, padrao(c.id)) if not campo.opcoes}
                self.assertEqual(self.valores(tela), esperado)
                self.assertEqual(list(self.valores(tela)), list(esperado))  # Na ordem da janela
                escolhido = [i["rotulo"][2:] for b in self.blocos(tela, "opcoes") for i in b["itens"] if i["rotulo"].startswith("✔ ")]
                menus = [campo.padrao for campo in infra.visiveis(c, padrao(c.id)) if campo.opcoes]  # Os menus à vista (o período do SLA só vale em outro modo)
                self.assertEqual(escolhido, menus)  # Cada menu mostra o ✔ no valor de exemplo
                self.assertEqual(self.blocos(tela, "botao")[0]["acao"], "abrir")  # ← Calculadoras
                self.assertEqual(self.blocos(tela, "botao")[0]["dados"], {})
                self.assertEqual([b["acao"] for b in self.blocos(tela, "botao")], ["abrir", "calcular", "abrir"])
                self.assertEqual(self.blocos(tela, "botao")[1]["dados"], self.estado(c.id))
                self.assertEqual(self.blocos(tela, "secao")[0]["texto"], c.titulo)
                self.assertIn(c.resumo, self.textos(tela))
                self.assertEqual(self.blocos(tela, "tabela"), [])  # Sem resultado antes do Calcular

    def test_a_ordem_da_tela_e_campo_unidade_campo_unidade(self):
        tela = self.agir("calc", {"c": "transferencia"})
        self.assertEqual([b["t"] for b in tela["blocos"]], ["botao", "secao", "texto", "campo", "opcoes", "campo", "opcoes", "campo", "botao", "botao"])
        self.assertEqual(self.rotulos(tela, 0), ["MB", "✔ GB", "TB", "MiB", "GiB", "TiB"])
        self.assertEqual(self.rotulos(tela, 1), ["✔ Mbps", "Gbps"])
        self.assertTrue(all(b["em_linha"] for b in self.blocos(tela, "opcoes")))  # Unidades curtas ficam lado a lado
        raid = self.agir("calc", {"c": "raid"})
        self.assertEqual(self.blocos(raid, "secao")[1]["texto"], "Nível do RAID")
        self.assertEqual(self.rotulos(raid, 0), ["RAID 0", "RAID 1", "✔ RAID 5", "RAID 6", "RAID 10"])
        sla_ = self.agir("calc", {"c": "sla"})
        self.assertFalse(self.blocos(sla_, "opcoes")[0]["em_linha"])  # Os modos têm nome comprido: um embaixo do outro
        self.assertEqual(self.rotulos(sla_, 0), [f"✔ {SLA_A}", SLA_B, SLA_SERIE, SLA_PARALELO])

    def test_calcular_mostra_o_mesmo_resultado_da_janela_em_cada_calculadora(self):
        for c in infra.CALCULADORAS:
            with self.subTest(c.id):
                r = infra.calcular(c.id, padrao(c.id))
                escritos = {x.nome: x.padrao for x in infra.visiveis(c, padrao(c.id)) if not x.opcoes}
                tela = self.calcular(c.id, **escritos)
                self.assertTrue(tela["manter"])  # O resultado aparece embaixo do botão, sem pular para o topo
                tabela = self.blocos(tela, "tabela")[0]
                self.assertEqual((tabela["colunas"], tabela["linhas"]), (["O quê", "Valor"], [[a, b] for a, b in r.linhas]))
                texto = self.textos(tela)
                for i, passo in enumerate(r.conta, 1):
                    self.assertIn(f"{i}) {passo}", texto)
                self.assertIn(f"“{r.entrevista}”", texto)
                self.assertIn(r.premissas, texto)
                self.assertEqual([b["texto"] for b in self.blocos(tela, "texto") if b["texto"].startswith("⚠ ")], [f"⚠ {aviso}" for aviso in r.lembretes])
                copias = self.blocos(tela, "copiar")
                self.assertEqual([(b["rotulo"], b["texto"]) for b in copias], [("📋 Copiar a frase", r.entrevista), ("📋 Copiar tudo", infra.texto_do_resultado(r))])
                self.assertEqual(self.valores(tela), escritos)  # Os campos continuam na tela
                self.assertEqual(self.blocos(tela, "aviso"), [])
                self.assertEqual(tela["blocos"][-1]["acao"], "abrir")  # ← Calculadoras no fim também
                self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_o_que_voce_escreveu_entra_na_conta_e_volta_para_os_campos(self):
        tela = self.calcular("transferencia", {"tamanho_un": "GB", "link_un": "Mbps"}, tamanho="1", link="100", eficiencia="100")
        self.assertEqual(self.blocos(tela, "tabela")[0]["linhas"][0], ["Tempo de transferência", "1 min 20 s"])
        self.assertEqual(self.valores(tela), {"tamanho": "1", "link": "100", "eficiencia": "100"})
        tela = self.calcular("transferencia", {"tamanho_un": "GB", "link_un": "Gbps"}, tamanho="1", link="1", eficiencia="100")  # O menu também vale
        self.assertEqual(self.blocos(tela, "tabela")[0]["linhas"][0], ["Tempo de transferência", "8 s"])
        self.assertEqual(self.rotulos(tela, 1), ["Mbps", "✔ Gbps"])
        tela = self.calcular("transferencia", tamanho="1.500,5", link="2,5")  # Formato brasileiro
        self.assertEqual(self.valores(tela)["tamanho"], "1.500,5")
        self.assertEqual(self.blocos(tela, "aviso"), [])

    def test_trocar_uma_opcao_guarda_o_que_estava_escrito_e_mostra_os_campos_certos(self):
        tela = self.agir("opcao", self.estado("nobreak", carga_un="VA"), carga="321", tensao="24")
        self.assertTrue(tela["manter"])
        self.assertEqual(list(self.valores(tela)), ["carga", "fp", "tensao", "capacidade", "eficiencia", "descarga"])  # O fator de potência aparece só em VA
        self.assertEqual((self.valores(tela)["carga"], self.valores(tela)["tensao"], self.valores(tela)["fp"]), ("321", "24", "0,7"))
        self.assertEqual(self.rotulos(tela, 0), ["W", "✔ VA"])
        self.assertEqual(self.blocos(tela, "tabela"), [])  # O resultado velho some: ele era de outra escolha
        tela = self.agir("opcao", self.estado("nobreak", carga_un="W"), carga="321", fp="0,5")
        self.assertNotIn("fp", self.valores(tela))
        self.assertEqual(self.valores(tela)["carga"], "321")
        for i in self.blocos(tela, "opcoes")[0]["itens"]:  # Cada botão leva o estado inteiro com a escolha dele
            self.assertEqual((i["acao"], i["dados"]), ("opcao", {"c": "nobreak", "o": {"carga_un": i["rotulo"].removeprefix("✔ ")}}))
        raid = self.agir("opcao", self.estado("raid", nivel="RAID 6", disco_un="GB"), discos="6", disco="800")
        self.assertEqual(self.rotulos(raid, 0), ["RAID 0", "RAID 1", "RAID 5", "✔ RAID 6", "RAID 10"])
        self.assertEqual({i["rotulo"]: i["dados"]["o"] for i in self.blocos(raid, "opcoes")[0]["itens"]}["RAID 10"], {"nivel": "RAID 10", "disco_un": "GB"})
        self.assertEqual((self.valores(raid)["discos"], self.valores(raid)["disco"]), ("6", "800"))

    def test_toda_opcao_e_todo_botao_levam_a_calculadora_e_as_escolhas(self):
        for c in infra.CALCULADORAS:
            tela = self.agir("calc", {"c": c.id})
            menus = {campo.nome for campo in c.campos if campo.opcoes}
            for botao in [b for b in self.blocos(tela, "botao") if b["acao"] != "abrir"] + [i for b in self.blocos(tela, "opcoes") for i in b["itens"]]:
                self.assertEqual(botao["dados"]["c"], c.id)
                self.assertEqual(set(botao["dados"]["o"]), menus, (c.id, botao["rotulo"]))

    def test_sla_modo_porcentagem_com_botoes_de_sugestao(self):
        tela = self.agir("calc", {"c": "sla"})
        self.assertEqual(list(self.valores(tela)), ["pct"])
        chips = self.blocos(tela, "opcoes")[1]
        self.assertTrue(chips["em_linha"])
        self.assertEqual([i["rotulo"] for i in chips["itens"]], [f"{p}%" for p in infra.SUGESTOES_SLA])
        self.assertEqual({i["acao"] for i in chips["itens"]}, {"calcular"})
        self.assertEqual([i["dados"]["v"] for i in chips["itens"]], [{"pct": p} for p in infra.SUGESTOES_SLA])
        toque = next(i for i in chips["itens"] if i["rotulo"] == "99,99%")  # O que o celular manda quando se toca no botão
        tela = self.agir(toque["acao"], toque["dados"], pct="50")
        self.assertEqual(self.valores(tela), {"pct": "99,99"})  # O botão manda mais que o que estava escrito
        self.assertEqual(dict(self.blocos(tela, "tabela")[0]["linhas"])["Por mês (30 dias)"], "4 min 19 s")
        self.assertTrue(tela["manter"])
        tela = self.calcular("sla", pct="99.5")  # Escrito à mão, com ponto
        self.assertEqual(dict(self.blocos(tela, "tabela")[0]["linhas"])["Por ano (365 dias)"], "1 dia 19 h 48 min")

    def test_sla_cada_modo_mostra_os_campos_dele(self):
        b = self.agir("calc", {"c": "sla", "o": {"modo": SLA_B, "periodo": "ano (365 dias)"}})
        self.assertEqual((list(self.valores(b)), self.rotulos(b, 1)), (["fora"], ["dia", "semana", "mês (30 dias)", "✔ ano (365 dias)"]))
        self.assertEqual(len(self.blocos(b, "opcoes")), 2)  # Só os modos e o período: sem sugestões
        tela = self.calcular("sla", {"modo": SLA_B, "periodo": "ano (365 dias)"}, fora="5256")
        self.assertEqual(dict(self.blocos(tela, "tabela")[0]["linhas"])["Disponibilidade"], "99%")
        for modo, esperado in ((SLA_SERIE, "99,8001%"), (SLA_PARALELO, "99,9999%")):
            aberta = self.agir("opcao", self.estado("sla", modo=modo))
            self.assertEqual(list(self.valores(aberta)), ["c1", "c2", "c3", "c4", "c5"])
            self.assertEqual(list(self.valores(aberta).values()), ["99,9", "99,9", "", "", ""])
            tela = self.calcular("sla", {"modo": modo}, c1="99,9", c2="99,9", c3="", c4="", c5="")
            self.assertIn(esperado, self.blocos(tela, "tabela")[0]["linhas"][0][1])
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_erro_de_digitacao_vira_aviso_e_guarda_o_que_voce_escreveu(self):
        tela = self.calcular("transferencia", tamanho="abc", link="50", eficiencia="80")
        aviso = self.blocos(tela, "aviso")[0]
        self.assertFalse(aviso["ok"])
        self.assertEqual(aviso["texto"], "Tamanho do arquivo: não entendi “abc”. Escreva só o número, como 1.500,5 ou 1500.5.")
        self.assertEqual(self.valores(tela), {"tamanho": "abc", "link": "50", "eficiencia": "80"})
        self.assertTrue(tela["manter"])
        self.assertEqual(self.blocos(tela, "tabela"), [])  # Sem resultado velho ao lado do erro
        casos = (("raid", {"nivel": "RAID 5"}, {"discos": "2", "disco": "4"}, "RAID 5 precisa de pelo menos 3 discos (você escreveu 2)."),
                 ("raid", {"nivel": "RAID 10"}, {"discos": "5", "disco": "4"}, "RAID 10 precisa de um número par de discos"),
                 ("backup", {}, {"janela": "0"}, "Janela disponível (horas): precisa ser maior que zero."),
                 ("sla", {"modo": SLA_SERIE}, {"c1": "99,9", "c2": ""}, "Preencha pelo menos 2 componentes"),
                 ("nobreak", {}, {"carga": ""}, "Carga ligada ao nobreak: escreva um número (o campo está vazio)."),
                 ("conversor", {}, {"valor": "-3"}, "Valor: não pode ser negativo."))
        for id_, escolhas, campos, trecho in casos:
            tela = self.calcular(id_, escolhas, **campos)
            self.assertFalse(self.blocos(tela, "aviso")[0]["ok"], id_)
            self.assertIn(trecho, self.blocos(tela, "aviso")[0]["texto"], id_)
            self.assertEqual({k: v for k, v in self.valores(tela).items() if k in campos}, campos, id_)

    def test_o_aviso_fica_junto_do_botao_que_o_usuario_tocou(self):
        """A página continua na mesma altura (manter): um aviso lá no alto ficaria fora da tela."""
        erro = self.calcular("transferencia", tamanho="abc")["blocos"]
        posicao = next(i for i, b in enumerate(erro) if b["t"] == "aviso")
        self.assertEqual(erro[posicao - 1]["acao"], "calcular")
        certo = self.calcular("transferencia")["blocos"]
        self.assertEqual(certo[next(i for i, b in enumerate(certo) if b["t"] == "secao" and b["texto"] == "Resultado") - 1]["acao"], "calcular")

    def test_nada_e_cortado_pelo_motor_de_telas(self):
        """O motor corta rótulo de campo em 120 letras e texto em 6000 sem avisar: a conferência é no que o adaptador monta."""
        casos = [("calc", self.estado(c.id), {}) for c in infra.CALCULADORAS] + [("calcular", self.estado(c.id), {}) for c in infra.CALCULADORAS]
        casos += [("calcular", self.estado("sla", modo=m), {"c1": "99,9", "c2": "99,5", "c3": "99", "c4": "98", "c5": "97"}) for m in infra.MODOS_SLA]
        casos += [("calcular", self.estado("nobreak", carga_un="VA"), {}), ("calcular", self.estado("conversor", unidade="bit"), {}),
                  ("calcular", self.estado("raid", nivel="RAID 10"), {"discos": "64"}), ("calcular", self.estado("transferencia"), {"tamanho": "x" * 6000}),
                  ("opcao", self.estado("sla", modo=SLA_SERIE), {"c1": "9" * 6000})]
        for acao, dados, campos in casos:
            bruta = celular_infra.abrir() if acao == "abrir" else celular_infra.agir(acao, dados, campos)
            self.assertLessEqual(len(bruta["blocos"]), celular.MAX_BLOCOS, (acao, dados))
            for b in bruta["blocos"]:
                if b["t"] in ("texto", "campo", "aviso"):
                    self.assertLessEqual(len(b.get("texto", b.get("valor"))), celular.MAX_TEXTO if b["t"] != "campo" else 6000, (acao, b["t"]))
                if b["t"] == "copiar":
                    self.assertLessEqual(len(b["texto"]), celular.MAX_COPIA)
                if b["t"] in ("campo", "botao", "copiar", "marca"):
                    self.assertLessEqual(len(b["rotulo"]), celular.MAX_ROTULO, (acao, b))
                if b["t"] == "tabela":
                    self.assertLessEqual(max(len(celula) for linha in b["linhas"] for celula in linha), 200)
                    self.assertLessEqual(len(b["linhas"]), celular.MAX_LINHAS)
            self.assertEqual(celular.validar(bruta)["blocos"], bruta["blocos"], (acao, dados))  # Nada mudou ao passar pelo motor

    def test_acao_desconhecida_volta_a_lista_sem_precisar_de_dados(self):
        for acao in ("abrir", "outra_coisa", "calcx"):
            tela = celular.validar(celular_infra.agir(acao, {}, {"tamanho": "9"}))
            self.assertEqual(len(self.blocos(tela, "opcoes")[0]["itens"]), 6, acao)
            self.assertEqual(self.valores(tela), {}, acao)

    def test_entrada_hostil_nao_derruba_a_tela(self):
        ruins = ({}, {"c": "astronauta"}, {"c": None}, {"c": ["raid"]}, {"c": {"a": 1}}, {"c": 5}, {"c": "raid", "o": "x"}, {"c": "raid", "o": ["RAID 5"]},
                 {"c": "raid", "o": {"nivel": "RAID 7"}}, {"c": "raid", "o": {"nao_existe": "x"}}, {"c": "raid", "o": {"nivel": ["RAID 5"]}},
                 {"c": "raid", "o": {"nivel": 5}}, {"c": "raid", "o": {"nivel": None}}, {"c": "raid", "o": {"discos": "4"}}, {"c": "transferencia", "o": {"tamanho": "x"}},
                 {"c": "raid", "o": {"nivel": "RAID 5", "disco_un": "PB"}})
        for dados in ruins:
            for acao in ("calc", "opcao", "calcular"):
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    celular_infra.agir(acao, dados, {})
        prontos = ({"v": {"pct": "50"}}, {"v": {"fora": "99"}}, {"v": "x"}, {"v": ["99"]}, {"v": {"pct": ["99"]}}, {"v": {"pct": None}}, {"v": {"nao_existe": "99"}})
        for dados in prontos:
            with self.assertRaises(ValueError, msg=dados):
                celular_infra.agir("calcular", {**self.estado("sla"), **dados}, {})
        tela = self.calcular("transferencia", tamanho="<b>1</b>", link="1;DROP TABLE meta", eficiencia="1e9")
        self.assertFalse(self.blocos(tela, "aviso")[0]["ok"])
        self.assertLess(len(self.blocos(tela, "aviso")[0]["texto"]), 300)
        for enorme in ("x" * 6000, "9" * 6000, "9" * 5000 + ",5"):  # Número de milhares de dígitos: o Python recusa, o app tem que explicar
            tela = self.calcular("transferencia", tamanho=enorme)
            self.assertLess(len(self.blocos(tela, "aviso")[0]["texto"]), 300)
        celular.validar(celular_infra.agir("calcular", self.estado("transferencia"), {"tamanho": 500, "link": None, "lixo": "x"}))  # Número pronto também é lido
        self.assertEqual(self.valores(self.agir("calc", self.estado("transferencia"), tamanho="999")), {"tamanho": "500", "link": "200", "eficiencia": "80"})  # "calc" começa do exemplo

    def test_o_tocar_pelo_motor_segue_o_combinado_quando_a_funcao_for_ligada(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_infra",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["infra"])
            lista = next(b for b in celular.agir("")["blocos"] if b["t"] == "opcoes")  # A lista começa com a lupa: acha o bloco pelo tipo
            self.assertIn(celular_infra.TITULO, [i["rotulo"] for i in lista["itens"]])
            for busca in ("raid", "backup nobreak", "sla", "infraestrutura", "link"):  # A lupa acha a função por palavras do resumo
                achadas = next(b for b in celular.agir("", "buscar", {}, {"busca": busca})["blocos"] if b["t"] == "opcoes")
                self.assertEqual([i["funcao"] for i in achadas["itens"]], ["infra"], busca)
            tela = celular.agir("infra", "calcular", self.estado("backup"), {"tamanho": "2", "velocidade": "100", "janela": "8", "mudanca": "5", "dias": "7"})
            self.assertIn("5 h 33 min 20 s", str(self.blocos(tela, "tabela")))
            self.assertEqual(len(self.blocos(celular.agir("infra"), "opcoes")[0]["itens"]), 6)  # "abrir" vem sem dados
            with self.assertRaises(ValueError):
                celular.agir("infra", "Ação Ruim", {}, {})
            with self.assertRaises(ValueError):
                celular.agir("infra", "calc", {"c": "astronauta"}, {})
        celular._cache["modulos"] = None  # Volta a carregar a lista de verdade na próxima

    def test_nada_vai_para_o_banco(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), mock.patch.object(
                cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            celular_infra.abrir()
            for c in infra.CALCULADORAS:
                for acao in ("calc", "opcao", "calcular"):
                    celular_infra.agir(acao, self.estado(c.id), {})
            celular_infra.agir("calcular", self.estado("transferencia"), {"tamanho": "abc"})


if __name__ == "__main__":
    unittest.main()
