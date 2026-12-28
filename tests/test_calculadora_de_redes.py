"""Calculadora de redes: leitura do endereço e da máscara, contas conferidas com valores conhecidos e com a biblioteca ipaddress, divisão em
sub-redes (iguais e VLSM), exercícios do treino (sorteio repetível, conta passo a passo, conferência das respostas), placar no banco do app e a
janela escondida. Tudo local: pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import ipaddress
import os
import random
import re
import tkinter
import unittest
from collections import Counter
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.calculadora_de_redes as redes
import modules.calculadora_de_redes_gui as redes_gui
import modules.candidaturas as cand_db

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")


def ip(texto):
    return int(ipaddress.IPv4Address(texto))


def tamanho_certo(hosts):
    """Quantos endereços um setor de `hosts` hosts leva: a menor potência de 2 (mínimo 4) que comporta os hosts mais a rede e o broadcast."""
    tamanho = 4
    while tamanho < hosts + 2:
        tamanho *= 2
    return tamanho


class TestLeitura(unittest.TestCase):
    def test_os_dois_jeitos_de_escrever_e_espacos_sobrando(self):
        esperado = (ip("192.168.10.37"), 26)
        for texto in ("192.168.10.37/26", "192.168.10.37 255.255.255.192", "  192.168.10.37   /   26  ", "192.168.10.37 / 255.255.255.192",
                      "192.168.10.37/255.255.255.192", "\t192.168.10.37\t255.255.255.192\n", "192.168.10.37 /26", "192.168.10.37/ 26"):
            self.assertEqual(redes.analisar(texto), esperado, repr(texto))

    def test_as_33_mascaras_batem_com_a_biblioteca_padrao(self):
        for prefixo in range(33):
            mascara = str(ipaddress.IPv4Network((0, prefixo)).netmask)
            self.assertEqual(redes.analisar(f"10.1.2.3 {mascara}"), (ip("10.1.2.3"), prefixo), mascara)
            self.assertEqual(redes.analisar(f"10.1.2.3/{prefixo}"), (ip("10.1.2.3"), prefixo))

    ERROS = {  # texto digitado: pedaço da mensagem em português
        "": "Escreva um endereço IP com a máscara", "   ": "Escreva um endereço IP com a máscara",
        "192.168.10.37": "Faltou a máscara: escreva 192.168.10.37/24", "192.168.10.37/": "Faltou a máscara",
        "192.168.10.256/24": "não é um endereço IPv4 válido", "192.168.10/24": "não é um endereço IPv4 válido",
        "192.168.010.1/24": "não é um endereço IPv4 válido", "abc/24": "não é um endereço IPv4 válido", "/26": "não é um endereço IPv4 válido",
        "::1/64": "só de IPv4", "192.168.10.37/33": "vai de 0 a 32 (você escreveu /33)", "192.168.10.37/999": "vai de 0 a 32",
        "192.168.10.37/-1": "não é uma máscara válida", "192.168.10.37/abc": "não é uma máscara válida",
        "192.168.10.37 255.255.255.256": "não é uma máscara válida", "192.168.10.37 255.0.255.0": "os bits 1 têm que vir todos juntos",
        "192.168.10.37 255.255.255.191": "os bits 1 têm que vir todos juntos", "192.168.10.37 0.0.0.255": "máscara curinga",
        "192.168.10.37/24/8": "Escreva só o endereço e a máscara", "192.168.10.37 255.255.255.0 10.0.0.1": "Escreva só o endereço e a máscara",
    }

    def test_erros_em_portugues_claro(self):
        for texto, trecho in self.ERROS.items():
            with self.assertRaises(redes.ErroRede, msg=repr(texto)) as erro:
                redes.analisar(texto)
            self.assertIn(trecho, str(erro.exception), repr(texto))
            self.assertFalse(re.search(r"Octet|Expected|permitted|netmask", str(erro.exception)), "nada de inglês da biblioteca")
        with self.assertRaises(redes.ErroRede):
            redes.analisar(None)
        self.assertTrue(issubclass(redes.ErroRede, ValueError))

    def test_mascara_nao_continua_mostra_o_binario_e_a_curinga_ganha_um_aviso(self):
        with self.assertRaises(redes.ErroRede) as erro:
            redes.analisar("10.0.0.1 255.0.255.0")
        self.assertIn("11111111.00000000.11111111.00000000", str(erro.exception))
        self.assertNotIn("curinga", str(erro.exception))  # Só a que é mesmo o inverso de uma máscara ganha o aviso
        self.assertEqual(redes.analisar("10.0.0.1 255.255.255.255")[1], 32)  # Estas duas são válidas, nas pontas
        self.assertEqual(redes.analisar("10.0.0.1 0.0.0.0")[1], 0)

    def test_texto_enorme_nao_estoura_a_mensagem(self):
        with self.assertRaises(redes.ErroRede) as erro:
            redes.analisar("1" * 5000 + "/24")
        self.assertLess(len(str(erro.exception)), 400)
        with self.assertRaises(redes.ErroRede) as erro:
            redes.analisar("10.0.0.1/" + "9" * 5000)
        self.assertLess(len(str(erro.exception)), 200)


class TestCalculo(unittest.TestCase):
    def test_exemplo_da_prova_192_168_10_37_barra_26(self):
        c = redes.calcular("192.168.10.37/26")
        self.assertEqual((c.rede, c.broadcast, c.primeiro, c.ultimo, c.hosts), ("192.168.10.0", "192.168.10.63", "192.168.10.1", "192.168.10.62", 62))
        self.assertEqual((c.endereco, c.prefixo, c.mascara, c.curinga), ("192.168.10.37", 26, "255.255.255.192", "0.0.0.63"))
        self.assertEqual(c.binario_endereco, "11000000.10101000.00001010.00-100101")
        self.assertEqual(c.binario_mascara, "11111111.11111111.11111111.11-000000")
        self.assertTrue(c.tipo.startswith("privado"))
        self.assertTrue(c.classe.startswith("C "))
        self.assertIsNone(c.observacao)
        self.assertEqual(redes.calcular("192.168.10.37 255.255.255.192"), c)  # Com a máscara em decimal dá o mesmo

    def test_exemplo_172_16_45_200_barra_20(self):
        c = redes.calcular("172.16.45.200/20")
        self.assertEqual((c.rede, c.broadcast, c.primeiro, c.ultimo, c.hosts), ("172.16.32.0", "172.16.47.255", "172.16.32.1", "172.16.47.254", 4094))
        self.assertEqual((c.mascara, c.curinga), ("255.255.240.0", "0.0.15.255"))
        self.assertEqual(c.binario_endereco, "10101100.00010000.0010-1101.11001000")
        self.assertEqual(c.binario_mascara, "11111111.11111111.1111-0000.00000000")
        self.assertTrue(c.classe.startswith("B "))

    def test_redes_de_classe_inteira_com_o_traco_no_lugar_do_ponto(self):
        c = redes.calcular("10.1.2.3/8")
        self.assertEqual((c.rede, c.broadcast, c.hosts, c.classe[0]), ("10.0.0.0", "10.255.255.255", 16777214, "A"))
        self.assertEqual(c.binario_endereco, "00001010-00000001.00000010.00000011")
        c = redes.calcular("172.16.5.9/16")
        self.assertEqual((c.rede, c.broadcast, c.hosts), ("172.16.0.0", "172.16.255.255", 65534))
        self.assertEqual(c.binario_mascara, "11111111.11111111-00000000.00000000")
        c = redes.calcular("192.168.10.37/24")
        self.assertEqual((c.rede, c.broadcast, c.hosts), ("192.168.10.0", "192.168.10.255", 254))
        self.assertEqual(c.binario_endereco, "11000000.10101000.00001010-00100101")

    def test_barra_30_tem_dois_hosts(self):
        c = redes.calcular("10.0.0.5/30")
        self.assertEqual((c.rede, c.broadcast, c.primeiro, c.ultimo, c.hosts), ("10.0.0.4", "10.0.0.7", "10.0.0.5", "10.0.0.6", 2))

    def test_barra_31_e_um_enlace_ponto_a_ponto_sem_broadcast(self):
        for texto in ("10.0.0.4/31", "10.0.0.5/31"):
            c = redes.calcular(texto)
            self.assertEqual((c.rede, c.primeiro, c.ultimo, c.hosts), ("10.0.0.4", "10.0.0.4", "10.0.0.5", 2), texto)
            self.assertIsNone(c.broadcast)
            self.assertIn("ponto a ponto", c.observacao)
        self.assertEqual(redes.calcular("10.0.0.4/31").curinga, "0.0.0.1")
        texto = redes.texto_do_calculo(redes.calcular("10.0.0.4/31"))
        self.assertRegex(texto, r"Broadcast:\s+não tem")
        self.assertIn("Observação:", texto)

    def test_barra_32_e_um_host_so(self):
        c = redes.calcular("10.0.0.9/32")
        self.assertEqual((c.rede, c.primeiro, c.ultimo, c.hosts, c.mascara, c.curinga), ("10.0.0.9", "10.0.0.9", "10.0.0.9", 1, "255.255.255.255", "0.0.0.0"))
        self.assertIsNone(c.broadcast)
        self.assertEqual(c.binario_endereco, "00001010.00000000.00000000.00001001-")  # O traço no fim: todos os bits são da rede
        self.assertIn("um endereço só", c.observacao)

    def test_barra_0_e_a_rota_padrao(self):
        c = redes.calcular("1.2.3.4/0")
        self.assertEqual((c.rede, c.broadcast, c.primeiro, c.ultimo, c.hosts), ("0.0.0.0", "255.255.255.255", "0.0.0.1", "255.255.255.254", 4294967294))
        self.assertEqual((c.mascara, c.curinga), ("0.0.0.0", "255.255.255.255"))
        self.assertEqual(c.binario_mascara, "-00000000.00000000.00000000.00000000")  # O traço no começo: nenhum bit é da rede
        self.assertIn("rota padrão", c.observacao)
        self.assertIn("4.294.967.294", redes.texto_do_calculo(c))  # Ponto de milhar, como se escreve em português

    def test_confere_com_a_biblioteca_padrao_em_todos_os_prefixos(self):
        rng = random.Random(2026)
        for prefixo in range(33):
            for _ in range(12):
                endereco = rng.getrandbits(32)
                c = redes.calcular_rede(endereco, prefixo)
                rede = ipaddress.IPv4Network((endereco, prefixo), strict=False)
                with self.subTest(endereco=str(ipaddress.IPv4Address(endereco)), prefixo=prefixo):
                    self.assertEqual((c.rede, c.mascara, c.curinga), (str(rede.network_address), str(rede.netmask), str(rede.hostmask)))
                    if prefixo < 31:
                        self.assertEqual((c.broadcast, c.hosts), (str(rede.broadcast_address), rede.num_addresses - 2))
                        self.assertEqual((c.primeiro, c.ultimo), (str(rede.network_address + 1), str(rede.broadcast_address - 1)))
                    else:
                        self.assertEqual((c.broadcast, c.hosts), (None, rede.num_addresses))
                        self.assertEqual((c.primeiro, c.ultimo), (str(rede.network_address), str(rede.broadcast_address)))
                    for binario, valor in ((c.binario_endereco, endereco), (c.binario_mascara, int(rede.netmask))):
                        self.assertEqual(binario.count("-"), 1)
                        self.assertEqual(binario.replace(".", "").replace("-", ""), f"{valor:032b}")
                        self.assertEqual(binario.replace(".", "").index("-"), prefixo)  # O traço fica depois dos bits da rede

    TIPOS = {"10.0.0.1": "privado", "10.255.255.255": "privado", "172.16.0.1": "privado", "172.31.255.254": "privado", "192.168.0.1": "privado",
             "172.15.255.255": "público", "172.32.0.1": "público", "192.169.0.1": "público", "11.0.0.1": "público", "8.8.8.8": "público",
             "1.1.1.1": "público", "223.255.255.254": "público", "127.0.0.1": "loopback", "127.255.255.255": "loopback",
             "169.254.1.1": "link-local / APIPA", "169.254.255.255": "link-local / APIPA", "169.253.1.1": "público", "224.0.0.1": "multicast",
             "239.255.255.255": "multicast", "240.0.0.1": "reservado", "255.255.255.255": "broadcast limitado", "0.0.0.0": "reservado",
             "100.64.0.1": "compartilhado das operadoras", "100.127.255.255": "compartilhado das operadoras", "100.63.255.255": "público",
             "100.128.0.1": "público", "192.0.2.10": "reservado para documentação"}

    def test_tipo_do_endereco(self):
        for endereco, tipo in self.TIPOS.items():
            self.assertTrue(redes.calcular(endereco + "/24").tipo.startswith(tipo), f"{endereco}: {redes.calcular(endereco + '/24').tipo}")

    def test_tipo_nao_contradiz_a_biblioteca_padrao(self):
        rng = random.Random(7)
        for _ in range(4000):
            endereco = rng.getrandbits(32)
            tipo = redes.calcular_rede(endereco, 24).tipo
            ip_ = ipaddress.IPv4Address(endereco)
            if ip_.is_loopback:
                self.assertTrue(tipo.startswith("loopback"), str(ip_))
            if ip_.is_multicast:
                self.assertTrue(tipo.startswith("multicast"), str(ip_))
            if ip_.is_link_local:
                self.assertTrue(tipo.startswith("link-local"), str(ip_))
            if ip_.is_global and not ip_.is_multicast:  # Global para a biblioteca é público aqui (ela chama de global até o multicast 232.x)
                self.assertTrue(tipo.startswith("público"), str(ip_))
            if tipo.startswith("privado"):
                self.assertTrue(ip_.is_private, str(ip_))

    def test_classe_antiga_pelo_primeiro_numero(self):
        for endereco, letra in (("0.1.1.1", "A"), ("10.0.0.1", "A"), ("127.0.0.1", "A"), ("128.0.0.1", "B"), ("191.255.0.1", "B"), ("192.0.0.1", "C"),
                                ("223.1.1.1", "C"), ("224.0.0.1", "D"), ("239.1.1.1", "D"), ("240.0.0.1", "E"), ("255.255.255.255", "E")):
            self.assertEqual(redes.calcular(endereco + "/24").classe[0], letra, endereco)
        self.assertIn("só curiosidade", redes.calcular("10.0.0.1/24").classe)

    def test_texto_do_resultado_tem_todos_os_campos_com_os_valores_alinhados(self):
        c = redes.calcular("192.168.10.37/26")
        linhas = redes.texto_do_calculo(c).split("\n")
        rotulos = [linha.split(":")[0] for linha in linhas]
        for esperado in ("Endereço", "Máscara", "Máscara curinga (wildcard)", "Endereço de rede", "Broadcast", "Primeiro host", "Último host", "Hosts úteis",
                         "Tipo", "Classe antiga", "Endereço em binário", "Máscara em binário"):
            self.assertIn(esperado, rotulos)
        self.assertEqual(len({re.match(r"[^:]+:\s*", linha).end() for linha in linhas}), 1)  # Todos os valores começam na mesma coluna
        self.assertEqual([r for r, _ in redes.campos(c)], rotulos)
        for valor in ("192.168.10.37/26", "255.255.255.192  (/26)", "0.0.0.63", "192.168.10.0", "192.168.10.63", "192.168.10.1", "192.168.10.62"):
            self.assertIn(valor, redes.texto_do_calculo(c))


class TestDividirIgual(unittest.TestCase):
    def linhas(self, divisao):
        return [(s.nome, s.rede, s.prefixo, s.primeiro, s.ultimo, s.broadcast, s.hosts) for s in divisao.subs]

    def test_quatro_sub_redes_iguais_de_um_24(self):
        d = redes.dividir_igual("192.168.0.0/24", 4)
        self.assertEqual(d.bloco, "192.168.0.0/24")
        self.assertEqual(self.linhas(d), [
            ("Sub-rede 1", "192.168.0.0", 26, "192.168.0.1", "192.168.0.62", "192.168.0.63", 62),
            ("Sub-rede 2", "192.168.0.64", 26, "192.168.0.65", "192.168.0.126", "192.168.0.127", 62),
            ("Sub-rede 3", "192.168.0.128", 26, "192.168.0.129", "192.168.0.190", "192.168.0.191", 62),
            ("Sub-rede 4", "192.168.0.192", 26, "192.168.0.193", "192.168.0.254", "192.168.0.255", 62)])
        self.assertEqual(({s.mascara for s in d.subs}, {s.pediu for s in d.subs}, d.sem_lugar), ({"255.255.255.192"}, {None}, []))
        avisos = " ".join(d.avisos)
        self.assertIn("2 bits emprestados", avisos)
        self.assertIn("de /24 para /26", avisos)
        self.assertNotIn("livre", avisos)  # Quatro cabe certinho: nada sobra

    def test_cinco_nao_e_potencia_de_2_entao_sobram_tres_livres(self):
        d = redes.dividir_igual("192.168.0.0/24", "5")
        self.assertEqual([(s.rede, s.prefixo) for s in d.subs], [(f"192.168.0.{32 * i}", 27) for i in range(5)])
        avisos = " ".join(d.avisos)
        self.assertIn("3 bits emprestados", avisos)
        self.assertIn("sobram 3 sub-redes livres", avisos)
        self.assertIn("192.168.0.160/27", avisos)  # Onde começa a primeira livre
        d = redes.dividir_igual("192.168.0.0/24", 7)
        self.assertIn("sobra 1 sub-rede livre", " ".join(d.avisos))  # No singular

    def test_uma_sub_rede_e_o_proprio_bloco_e_dois_dividem_ao_meio(self):
        d = redes.dividir_igual("10.0.0.0/16", 1)
        self.assertEqual(self.linhas(d), [("Sub-rede 1", "10.0.0.0", 16, "10.0.0.1", "10.0.255.254", "10.0.255.255", 65534)])
        self.assertIn("próprio bloco", " ".join(d.avisos))
        d = redes.dividir_igual("10.0.0.0/16", 2)
        self.assertEqual([(s.rede, s.prefixo) for s in d.subs], [("10.0.0.0", 17), ("10.0.128.0", 17)])

    def test_no_limite_o_bloco_vira_barra_30(self):
        d = redes.dividir_igual("192.168.0.0/24", 64)
        self.assertEqual((len(d.subs), {s.prefixo for s in d.subs}, {s.hosts for s in d.subs}), (64, {30}, {2}))
        self.assertEqual(self.linhas(d)[-1], ("Sub-rede 64", "192.168.0.252", 30, "192.168.0.253", "192.168.0.254", "192.168.0.255", 2))
        with self.assertRaises(redes.ErroRede) as erro:
            redes.dividir_igual("192.168.0.0/24", 65)
        self.assertIn("até 64 sub-redes", str(erro.exception))
        self.assertEqual(len(redes.dividir_igual("192.168.0.0/30", 1).subs), 1)
        with self.assertRaises(redes.ErroRede) as erro:
            redes.dividir_igual("192.168.0.0/30", 2)
        self.assertIn("até 1 sub-redes", str(erro.exception))

    def test_quantidade_invalida(self):
        for quantidade in (0, "0", "", "abc", "-3", "1.5", None, "4 e meio", "1" * 30):
            with self.assertRaises(redes.ErroRede, msg=repr(quantidade)) as erro:
                redes.dividir_igual("192.168.0.0/24", quantidade)
            self.assertIn("só o número", str(erro.exception))

    def test_a_tabela_tem_um_limite(self):
        self.assertEqual(len(redes.dividir_igual("10.0.0.0/8", redes.MAX_SUBREDES).subs), redes.MAX_SUBREDES)
        with self.assertRaises(redes.ErroRede) as erro:
            redes.dividir_igual("10.0.0.0/8", redes.MAX_SUBREDES + 1)
        self.assertIn(str(redes.MAX_SUBREDES), str(erro.exception))

    def test_bloco_com_endereco_de_host_ou_com_a_mascara_em_decimal(self):
        d = redes.dividir_igual("192.168.0.77/24", 2)
        self.assertEqual(d.bloco, "192.168.0.0/24")
        self.assertIn("192.168.0.77 está no meio do bloco", d.avisos[0])
        self.assertIn("192.168.0.0/24", d.avisos[0])
        self.assertEqual(redes.dividir_igual("192.168.0.0 255.255.255.0", 2).subs, redes.dividir_igual("192.168.0.0/24", 2).subs)
        self.assertNotIn("meio do bloco", " ".join(redes.dividir_igual("192.168.0.0/24", 2).avisos))

    def test_bloco_ruim(self):
        for bloco in ("", "192.168.0.0", "300.0.0.0/24", "192.168.0.0 255.0.255.0"):
            with self.assertRaises(redes.ErroRede, msg=bloco):
                redes.dividir_igual(bloco, 2)
        for bloco in ("10.0.0.0/31", "10.0.0.1/32"):
            with self.assertRaises(redes.ErroRede, msg=bloco) as erro:
                redes.dividir_igual(bloco, 1)
            self.assertIn("pequeno demais para dividir", str(erro.exception))


class TestVlsm(unittest.TestCase):
    SETORES = "Vendas 100\nFinanceiro 50\nSuporte 25\nServidores 10"

    def linhas(self, divisao):
        return [(s.nome, s.pediu, f"{s.rede}/{s.prefixo}", s.primeiro, s.ultimo, s.broadcast, s.hosts) for s in divisao.subs]

    def test_100_50_25_e_10_hosts_em_192_168_0_0_barra_24(self):
        esperado = [("Vendas", 100, "192.168.0.0/25", "192.168.0.1", "192.168.0.126", "192.168.0.127", 126),
                    ("Financeiro", 50, "192.168.0.128/26", "192.168.0.129", "192.168.0.190", "192.168.0.191", 62),
                    ("Suporte", 25, "192.168.0.192/27", "192.168.0.193", "192.168.0.222", "192.168.0.223", 30),
                    ("Servidores", 10, "192.168.0.224/28", "192.168.0.225", "192.168.0.238", "192.168.0.239", 14)]
        d = redes.dividir_vlsm("192.168.0.0/24", self.SETORES)
        self.assertEqual(self.linhas(d), esperado)
        self.assertEqual(d.sem_lugar, [])
        self.assertEqual(d.avisos, ["Usados 240 de 256 endereços. Sobram 16 (de 192.168.0.240 até 192.168.0.255)."])
        embaralhado = redes.dividir_vlsm("192.168.0.0/24", "Servidores 10\nVendas 100\nSuporte 25\nFinanceiro 50")
        self.assertEqual(self.linhas(embaralhado), esperado)  # Do maior para o menor, qualquer que seja a ordem em que foram escritos
        self.assertEqual(self.linhas(redes.dividir_vlsm("192.168.0.0 255.255.255.0", [("Vendas", 100), ("Financeiro", 50), ("Suporte", 25),
                                                                                       ("Servidores", 10)])), esperado)  # Lista e máscara decimal

    def test_o_tamanho_do_bloco_de_cada_pedido(self):
        # hosts pedidos -> prefixo: o menor bloco é o /30 (2 hosts úteis) e cada limite de potência de 2 sobe um bloco
        esperado = {1: 30, 2: 30, 3: 29, 6: 29, 7: 28, 14: 28, 15: 27, 30: 27, 31: 26, 62: 26, 63: 25, 126: 25, 127: 24, 254: 24, 255: 23}
        for hosts, prefixo in esperado.items():
            sub = redes.dividir_vlsm("10.0.0.0/16", [("x", hosts)]).subs[0]
            self.assertEqual(sub.prefixo, prefixo, f"{hosts} hosts")
            self.assertGreaterEqual(sub.hosts, hosts)

    def test_pedidos_iguais_ficam_na_ordem_escrita(self):
        d = redes.dividir_vlsm("10.0.0.0/24", "A 10\nB 10\nC 50")
        self.assertEqual([s.nome for s in d.subs], ["C", "A", "B"])
        self.assertEqual([s.rede for s in d.subs], ["10.0.0.0", "10.0.0.64", "10.0.0.80"])

    def test_nao_cabe_diz_quanto_falta_e_o_que_ficou_de_fora(self):
        d = redes.dividir_vlsm("192.168.0.0/24", [("A", 200), ("B", 100)])
        self.assertEqual([(s.nome, s.prefixo) for s in d.subs], [("A", 24)])
        self.assertEqual(d.sem_lugar, [("B", 100, 128)])
        avisos = " ".join(d.avisos)
        for trecho in ("Não cabe", "pedem 384 endereços", "tem só 256", "Um bloco /23 resolveria", "Ficou de fora: B (100 hosts, precisaria de 128 endereços)",
                       "Usados 256 de 256 endereços. Não sobra nenhum."):
            self.assertIn(trecho, avisos)

    def test_pedido_maior_que_o_bloco_inteiro_nao_atrapalha_os_que_cabem(self):
        d = redes.dividir_vlsm("192.168.0.0/24", [("Gigante", 1000), ("Pequeno", 10)])
        self.assertEqual([(s.nome, f"{s.rede}/{s.prefixo}") for s in d.subs], [("Pequeno", "192.168.0.0/28")])
        self.assertEqual(d.sem_lugar, [("Gigante", 1000, 1024)])
        self.assertIn("Um bloco /21 resolveria", " ".join(d.avisos))
        d = redes.dividir_vlsm("192.168.0.0/24", [("Absurdo", 9_999_999_999)])
        self.assertEqual((d.subs, len(d.sem_lugar)), ([], 1))
        self.assertNotIn("resolveria", " ".join(d.avisos))  # Nem o IPv4 inteiro comporta: sem sugestão

    def test_cabe_exatamente(self):
        d = redes.dividir_vlsm("10.0.0.0/24", [("A", 126), ("B", 62), ("C", 30), ("D", 14), ("E", 6), ("F", 2), ("G", 2)])
        self.assertEqual(d.sem_lugar, [])  # 128 + 64 + 32 + 16 + 8 + 4 + 4 = 256
        self.assertEqual(d.avisos, ["Usados 256 de 256 endereços. Não sobra nenhum."])
        d = redes.dividir_vlsm("10.0.0.0/24", [("A", 126), ("B", 62), ("C", 30), ("D", 14), ("E", 6), ("F", 2), ("G", 2), ("H", 1)])
        self.assertEqual([n for n, _, _ in d.sem_lugar], ["H"])  # Mais um /30 e já estoura

    def test_sem_sobreposicao_dentro_do_bloco_e_do_tamanho_certo_em_sorteios(self):
        rng = random.Random(11)
        for rodada in range(60):
            bloco = ipaddress.ip_network(f"10.{rng.randrange(256)}.0.0/{rng.choice((16, 20, 24))}", strict=False)
            setores = [(f"S{i}", rng.randint(1, 1500)) for i in range(rng.randint(1, 9))]
            with self.subTest(rodada=rodada, bloco=str(bloco), setores=setores):
                d = redes.dividir_vlsm(str(bloco), setores)
                redes_alocadas = [ipaddress.ip_network(f"{s.rede}/{s.prefixo}") for s in d.subs]  # strict: cada uma começa no endereço certo
                for rede in redes_alocadas:
                    self.assertTrue(rede.subnet_of(bloco))
                for i, rede in enumerate(redes_alocadas):
                    for outra in redes_alocadas[i + 1:]:
                        self.assertFalse(rede.overlaps(outra))
                for s in d.subs:
                    self.assertEqual(s.hosts, ipaddress.ip_network(f"{s.rede}/{s.prefixo}").num_addresses - 2)
                    self.assertEqual(1 << (32 - s.prefixo), tamanho_certo(s.pediu))  # Nem folga demais nem de menos
                self.assertEqual([s.pediu for s in d.subs], sorted((s.pediu for s in d.subs), reverse=True))
                self.assertEqual(len(d.subs) + len(d.sem_lugar), len(setores))
                total = sum(tamanho_certo(h) for _, h in setores)
                self.assertEqual(bool(d.sem_lugar), total > bloco.num_addresses)  # Só diz que não cabe se de fato não cabe

    def test_ler_setores_aceita_varios_jeitos(self):
        casos = {"Vendas 100": [("Vendas", 100)], "Vendas: 100": [("Vendas", 100)], "Vendas = 100": [("Vendas", 100)], "Vendas - 100": [("Vendas", 100)],
                 "Vendas – 100": [("Vendas", 100)], "Vendas, 100": [("Vendas", 100)], "Vendas 100 hosts": [("Vendas", 100)], "Vendas 1 host": [("Vendas", 1)],
                 "Sala 2 100": [("Sala 2", 100)], "  Recursos Humanos   40  ": [("Recursos Humanos", 40)], "A-B 50": [("A-B", 50)],
                 "100, 50, 25,\n10": [("Setor 1", 100), ("Setor 2", 50), ("Setor 3", 25), ("Setor 4", 10)], "100 50": [("Setor 1", 100), ("Setor 2", 50)],
                 "Vendas 100; Suporte 25": [("Vendas", 100), ("Suporte", 25)], "Vendas 100\n\n\nSuporte 25\n": [("Vendas", 100), ("Suporte", 25)],
                 "100\nSuporte 25\n50": [("Setor 1", 100), ("Suporte", 25), ("Setor 3", 50)], "": [], "  \n ": [], ",,": []}
        for texto, esperado in casos.items():
            self.assertEqual(redes.ler_setores(texto), esperado, repr(texto))

    def test_ler_setores_recusa_o_que_nao_entende(self):
        for texto in ("Vendas", "100 Vendas", "Vendas abc", "Vendas 12345678901", "99999999999", "Vendas 1.5", "Vendas 1,5", "Vendas " + " " * 300 + "x"):
            with self.assertRaises(redes.ErroRede, msg=texto[:30]) as erro:
                redes.ler_setores(texto)
            self.assertIn("Não entendi", str(erro.exception))
            self.assertLess(len(str(erro.exception)), 300)
        for texto in ("Vendas 0", "0", "Vendas 100\nSuporte 00"):
            with self.assertRaises(redes.ErroRede, msg=texto) as erro:
                redes.ler_setores(texto)
            self.assertIn("pelo menos 1 host", str(erro.exception))

    def test_vlsm_sem_setor_ou_com_lista_ruim(self):
        for setores in ("", "  \n", []):
            with self.assertRaises(redes.ErroRede, msg=repr(setores)) as erro:
                redes.dividir_vlsm("10.0.0.0/24", setores)
            self.assertIn("pelo menos um setor", str(erro.exception))
        for setores in ([("x", 0)], [("x", -5)], [("x", 2.5)], [("x", "10")]):
            with self.assertRaises(redes.ErroRede, msg=repr(setores)):
                redes.dividir_vlsm("10.0.0.0/24", setores)
        with self.assertRaises(redes.ErroRede) as erro:
            redes.dividir_vlsm("10.0.0.0/24", [("x", 1)] * (redes.MAX_SUBREDES + 1))
        self.assertIn(str(redes.MAX_SUBREDES), str(erro.exception))

    def test_texto_para_copiar_cola_em_planilha(self):
        d = redes.dividir_vlsm("192.168.0.0/24", self.SETORES)
        linhas = redes.texto_da_divisao(d).split("\n")
        self.assertEqual(linhas[0].split("\t"), list(redes.CABECALHO))
        self.assertEqual(linhas[1].split("\t"), ["Vendas", "100", "192.168.0.0/25", "255.255.255.128", "192.168.0.1", "192.168.0.126", "192.168.0.127", "126"])
        self.assertTrue(all(len(linha.split("\t")) == 8 for linha in linhas[:5]))
        self.assertEqual((linhas[5], linhas[6]), ("", d.avisos[0]))  # Uma linha em branco e os avisos embaixo
        iguais = redes.texto_da_divisao(redes.dividir_igual("192.168.0.0/24", 2)).split("\n")
        self.assertEqual(iguais[1].split("\t")[:3], ["Sub-rede 1", "", "192.168.0.0/25"])  # Nas iguais ninguém "pediu" nada


class TestExercicios(unittest.TestCase):
    def test_conta_conhecida_da_rede_de_172_16_45_200_barra_20(self):
        ex = redes.montar_exercicio("rede", ip("172.16.45.200"), 20)
        self.assertEqual((ex.tipo, ex.pergunta, ex.resposta, ex.prefixo), ("rede", "Qual é o endereço de rede de 172.16.45.200/20?", "172.16.32.0", 20))
        for trecho in ("255.255.240.0", "10101100.00010000.0010-1101.11001000", "11111111.11111111.1111-0000.00000000", "10101100.00010000.0010-0000.00000000",
                       "E (AND) bit a bit", "Resposta: 172.16.32.0", "o octeto da vez é o 3º (máscara 240)", "256 − 240 = 16", "bloco que vai de 32 a 47",
                       "00100000 = 32"):
            self.assertIn(trecho, ex.passos)

    def test_conta_conhecida_do_broadcast_de_192_168_10_37_barra_26(self):
        ex = redes.montar_exercicio("broadcast", ip("192.168.10.37"), 26)
        self.assertEqual((ex.pergunta, ex.resposta), ("Qual é o endereço de broadcast de 192.168.10.37/26?", "192.168.10.63"))
        for trecho in ("11000000.10101000.00001010.00-100101", "11000000.10101000.00001010.00-000000", "11000000.10101000.00001010.00-111111",
                       "todos os bits da parte dos hosts", "Resposta: 192.168.10.63", "o octeto da vez é o 4º (máscara 192)", "bloco que vai de 0 a 63"):
            self.assertIn(trecho, ex.passos)

    def test_conta_conhecida_dos_hosts_de_uma_barra_27_e_de_uma_barra_16(self):
        ex = redes.montar_exercicio("hosts", 27)
        self.assertEqual((ex.pergunta, ex.resposta), ("Quantos hosts úteis tem um /27?", "30"))
        for trecho in ("32 − 27 = 5 bits", "2^5 = 32", "32 − 2 = 30", "Resposta: 30"):
            self.assertIn(trecho, ex.passos)
        ex = redes.montar_exercicio("hosts", 16)
        self.assertEqual(ex.resposta, "65.534")
        self.assertIn("2^16 = 65.536", ex.passos)

    def test_conta_conhecida_da_mascara_de_uma_barra_21_e_barra_24(self):
        ex = redes.montar_exercicio("mascara", 21)
        self.assertEqual((ex.pergunta, ex.resposta), ("Qual é a máscara de um /21?", "255.255.248.0"))
        for trecho in ("11111111.11111111.11111-000.00000000", "11111000 = 248", "256 − 2^3 = 248", "Resposta: 255.255.248.0"):
            self.assertIn(trecho, ex.passos)
        ex = redes.montar_exercicio("mascara", 24)
        self.assertEqual(ex.resposta, "255.255.255.0")
        self.assertNotIn("Atalho", ex.passos)  # Máscara só com 255 e 0 não tem o que abreviar

    def test_conta_conhecida_da_sub_rede_do_host(self):
        ex = redes.montar_exercicio("subrede", ip("192.168.1.0"), 24, 27, ip("192.168.1.100"))
        self.assertTrue(ex.pergunta.startswith("O bloco 192.168.1.0/24 foi dividido em sub-redes /27. Em qual sub-rede está o host 192.168.1.100?"))
        self.assertEqual(ex.resposta, "192.168.1.96/27")
        for trecho in ("11000000.10101000.00000001.011-00100", "11000000.10101000.00000001.011-00000", "vai de 192.168.1.96 a 192.168.1.127 (32 endereços)",
                       "bloco que vai de 96 a 127"):
            self.assertIn(trecho, ex.passos)

    def test_o_traco_e_as_colunas_ficam_alinhados_na_conta_em_binario(self):
        for ex in (redes.montar_exercicio("broadcast", ip("10.1.2.3"), 13), redes.montar_exercicio("rede", ip("10.1.2.3"), 16),
                   redes.montar_exercicio("subrede", ip("10.0.0.0"), 8, 12, ip("10.9.9.9"))):
            tabela = [linha for linha in ex.passos.split("\n") if linha.startswith("   ")]
            self.assertGreaterEqual(len(tabela), 3)
            for linha in tabela:
                binario = linha.split()[-1]
                self.assertEqual((binario.count("-"), len(binario.replace(".", "").replace("-", ""))), (1, 32), linha)
                self.assertEqual(len(linha) - len(binario), 29, linha)  # Rótulo, decimal e binário em colunas fixas

    def test_o_sorteio_e_repetivel_com_a_mesma_semente(self):
        antes = random.getstate()
        self.addCleanup(random.setstate, antes)
        a = [redes.gerar_exercicio(random.Random(semente)) for semente in range(40)]
        self.assertEqual(a, [redes.gerar_exercicio(random.Random(semente)) for semente in range(40)])
        self.assertGreater(len({e.pergunta for e in a}), 30)  # Sementes diferentes, exercícios diferentes
        random.seed(1)
        x = redes.gerar_exercicio(random.Random(5))
        random.seed(2)
        self.assertEqual(x, redes.gerar_exercicio(random.Random(5)))  # Não usa o sorteio global: só o que recebeu
        rng = random.Random(3)
        sequencia = [redes.gerar_exercicio(rng) for _ in range(30)]
        self.assertGreaterEqual(len({e.tipo for e in sequencia}), 4)  # O mesmo sorteador vai dando exercícios diferentes
        self.assertEqual(redes.gerar_exercicio().tipo in redes.TIPOS, True)  # Sem sorteador: usa o próprio

    def test_o_tipo_pode_ser_pedido_e_tipo_desconhecido_e_recusado(self):
        for tipo in redes.TIPOS:
            self.assertEqual(redes.gerar_exercicio(random.Random(1), tipo).tipo, tipo)
        for chamada in (lambda: redes.gerar_exercicio(random.Random(1), "banana"), lambda: redes.montar_exercicio("banana", 24)):
            with self.assertRaises(ValueError):
                chamada()

    def test_quatrocentos_exercicios_sorteados_batem_com_a_biblioteca_padrao(self):
        vistos = Counter()
        for semente in range(400):
            ex = redes.gerar_exercicio(random.Random(semente))
            vistos[ex.tipo] += 1
            with self.subTest(semente=semente, tipo=ex.tipo):
                self.assertTrue(ex.pergunta and ex.formato and ex.passos.startswith(ex.passos.split("\n")[0]))
                self.assertIn(f"Resposta: {ex.resposta}", ex.passos)
                if ex.tipo in ("rede", "broadcast"):
                    host, prefixo = re.fullmatch(r"Qual é o endereço de (?:rede|broadcast) de (\S+)/(\d+)\?", ex.pergunta).groups()
                    rede = ipaddress.ip_network(f"{host}/{prefixo}", strict=False)
                    self.assertEqual(ex.resposta, str(rede.network_address if ex.tipo == "rede" else rede.broadcast_address))
                    self.assertNotIn(ipaddress.ip_address(host), (rede.network_address, rede.broadcast_address))  # Um host de verdade
                    self.assertTrue(rede.network_address.is_private and rede.broadcast_address.is_private)
                    self.assertEqual(ex.prefixo, int(prefixo))
                elif ex.tipo == "hosts":
                    prefixo = int(re.fullmatch(r"Quantos hosts úteis tem um /(\d+)\?", ex.pergunta).group(1))
                    self.assertEqual(ex.resposta.replace(".", ""), str(ipaddress.ip_network(f"0.0.0.0/{prefixo}").num_addresses - 2))
                elif ex.tipo == "mascara":
                    prefixo = int(re.fullmatch(r"Qual é a máscara de um /(\d+)\?", ex.pergunta).group(1))
                    self.assertEqual(ex.resposta, str(ipaddress.ip_network(f"0.0.0.0/{prefixo}").netmask))
                else:
                    bloco, p0, p1, host = re.match(r"O bloco (\S+)/(\d+) foi dividido em sub-redes /(\d+)\. Em qual sub-rede está o host (\S+)\?", ex.pergunta).groups()
                    rede_do_bloco = ipaddress.ip_network(f"{bloco}/{p0}")  # Estrito: o bloco começa no endereço certo
                    sub = ipaddress.ip_network(f"{host}/{p1}", strict=False)
                    self.assertEqual(ex.resposta, str(sub))
                    self.assertTrue(sub.subnet_of(rede_do_bloco) and rede_do_bloco.is_private)
                    self.assertTrue(2 <= int(p1) - int(p0) <= 8 and int(p1) <= 30)
        self.assertEqual(set(vistos), set(redes.TIPOS))
        self.assertGreater(min(vistos.values()), 30)  # Nenhum tipo some do sorteio


class TestConferir(unittest.TestCase):
    def test_rede_aceita_espacos_e_a_barra_e_recusa_o_errado(self):
        ex = redes.montar_exercicio("rede", ip("172.16.45.200"), 20)
        for resposta in ("172.16.32.0", "  172.16.32.0  ", "172.16. 32.0", "172.16.32.0/20", " 172.16.32.0 / 20 ", "\t172.16.32.0\n"):
            self.assertEqual(redes.conferir(ex, resposta), (True, "Certo!"), repr(resposta))
        for resposta in ("172.16.32.1", "172.16.47.255", "172.16.0.0", "172.16.32.0/21", "0.0.0.0", "172.16.32.0/abc"):
            certo, mensagem = redes.conferir(ex, resposta)
            self.assertFalse(certo, resposta)
            self.assertEqual(mensagem, "Não é essa. A resposta certa é 172.16.32.0.")

    def test_resposta_ilegivel_levanta_erro_e_nao_vale_como_erro_do_aluno(self):
        ex = redes.montar_exercicio("broadcast", ip("192.168.10.37"), 26)
        for resposta in ("", "   ", None, "abc", "192.168.10", "192.168.10.256", "192.168.10.063", "/26", "x" * 50):
            with self.assertRaises(redes.ErroRede, msg=repr(resposta)):
                redes.conferir(ex, resposta)
        with self.assertRaises(redes.ErroRede) as erro:
            redes.conferir(ex, "")
        self.assertEqual(str(erro.exception), "Escreva a resposta primeiro.")
        self.assertEqual(redes.conferir(ex, "192.168.10.63")[0], True)

    def test_hosts_aceita_ponto_de_milhar_e_avisa_de_quem_esqueceu_o_menos_2(self):
        ex = redes.montar_exercicio("hosts", 27)
        for resposta in ("30", " 30 ", "030"):
            self.assertTrue(redes.conferir(ex, resposta)[0], resposta)
        certo, mensagem = redes.conferir(ex, "32")
        self.assertFalse(certo)
        self.assertIn("A resposta certa é 30.", mensagem)
        self.assertIn("tirar o de rede e o de broadcast", mensagem)  # Contou os 32 endereços
        self.assertNotIn("tirar", redes.conferir(ex, "28")[1])
        for resposta in ("trinta", "30 hosts", "3.0", "30,5", "-30", "30/27"):
            with self.assertRaises(redes.ErroRede, msg=resposta):
                redes.conferir(ex, resposta)
        grande = redes.montar_exercicio("hosts", 16)
        for resposta in ("65534", "65.534", "65 534"):
            self.assertTrue(redes.conferir(grande, resposta)[0], resposta)
        self.assertFalse(redes.conferir(grande, "65.536")[0])
        with self.assertRaises(redes.ErroRede):
            redes.conferir(grande, "65,534")

    def test_mascara(self):
        ex = redes.montar_exercicio("mascara", 21)
        self.assertTrue(redes.conferir(ex, " 255.255.248.0 ")[0])
        for errada in ("255.255.240.0", "255.255.255.0", "255.255.252.0"):
            self.assertEqual(redes.conferir(ex, errada), (False, "Não é essa. A resposta certa é 255.255.248.0."))
        for resposta in ("/21", "255.255.248", "21"):
            with self.assertRaises(redes.ErroRede, msg=resposta):
                redes.conferir(ex, resposta)

    def test_sub_rede_com_ou_sem_o_prefixo(self):
        ex = redes.montar_exercicio("subrede", ip("192.168.1.0"), 24, 27, ip("192.168.1.100"))
        for resposta in ("192.168.1.96/27", "192.168.1.96", " 192.168.1.96 / 27 "):
            self.assertTrue(redes.conferir(ex, resposta)[0], resposta)
        for resposta in ("192.168.1.0/27", "192.168.1.96/28", "192.168.1.64/27", "192.168.1.100/27"):
            self.assertEqual(redes.conferir(ex, resposta), (False, "Não é essa. A resposta certa é 192.168.1.96/27."), resposta)

    def test_a_resposta_certa_de_todo_exercicio_sorteado_passa_e_a_vizinha_nao(self):
        for semente in range(150):
            ex = redes.gerar_exercicio(random.Random(semente))
            self.assertTrue(redes.conferir(ex, ex.resposta)[0], ex.pergunta)
            if ex.tipo == "hosts":
                vizinha = str(int(ex.resposta.replace(".", "")) + 2)
            else:
                endereco, _, barra = ex.resposta.partition("/")
                vizinha = str(ipaddress.IPv4Address(int(ipaddress.IPv4Address(endereco)) ^ 1)) + (f"/{barra}" if barra else "")
            self.assertFalse(redes.conferir(ex, vizinha)[0], f"{ex.pergunta} -> {vizinha}")


class TestPlacar(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_comeca_zerado_e_soma_no_banco_do_app(self):
        self.assertEqual(redes.placar(), (0, 0))
        self.assertEqual([redes.registrar(True), redes.registrar(True), redes.registrar(False)], [(1, 0), (2, 0), (2, 1)])
        self.assertEqual((cand_db.meta_obter("calc_redes:acertos"), cand_db.meta_obter("calc_redes:erros")), ("2", "1"))
        self.assertEqual(redes.placar(), (2, 1))

    def test_valor_ilegivel_ou_negativo_no_banco_comeca_do_zero_e_o_proximo_resultado_conserta(self):
        for lixo in ("abc", "", "-5", "1.5", "None", "999999999999999999999999x"):
            cand_db.meta_salvar("calc_redes:acertos", lixo)
            self.assertEqual(redes.placar(), (0, 0), repr(lixo))
        cand_db.meta_salvar("calc_redes:acertos", "abc")
        self.assertEqual(redes.registrar(True), (1, 0))

    def test_calcular_dividir_e_treinar_nao_tocam_no_banco_e_so_o_placar_fica_nele(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")):
            redes.calcular("192.168.10.37/26")
            redes.dividir_igual("192.168.0.0/24", 4)
            redes.dividir_vlsm("192.168.0.0/24", "Vendas 100\nSuporte 25")
            ex = redes.gerar_exercicio(random.Random(4))
            redes.conferir(ex, ex.resposta)
            redes.montar_exercicio("rede", ip("10.1.2.3"), 12)
        redes.registrar(True)
        redes.registrar(False)
        with cand_db._conexao() as con:
            linhas = {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta")}
        self.assertEqual({c: v for c, v in linhas.items() if c.startswith("calc_redes")}, {"calc_redes:acertos": "1", "calc_redes:erros": "1"})
        self.assertNotIn("192.168", " ".join(linhas.values()))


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

    def test_logica_sem_janela_tela_sem_navegador_e_sem_ia(self):
        logica, doc_logica = self.imports("calculadora_de_redes")
        tela, doc_tela = self.imports("calculadora_de_redes_gui")
        self.assertTrue(doc_logica and doc_tela)
        self.assertEqual([i for i in logica if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas"})  # Só o banco do app, para o placar

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(redes_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(redes_gui.abrir).bind(None, None)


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
        refs = redes_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def digitar(self, campo, texto):
        campo.delete(0, "end")
        campo.insert(0, texto)

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def linhas_da_tabela(self, refs):
        tabela = refs["tabela"]
        return [tuple(str(v) for v in tabela.item(i, "values")) for i in tabela.get_children()]

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def exercicio_fixo(self, refs):
        """O exercício 'qual é a rede de 172.16.45.200/20' (resposta 172.16.32.0), sem sorteio."""
        ex = redes.montar_exercicio("rede", ip("172.16.45.200"), 20)
        refs["mostrar_exercicio"](ex)
        return ex

    # --- A janela e as abas ---
    def test_abre_escondida_com_as_tres_abas_e_o_primeiro_exercicio(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🧮 Calculadora de redes e sub-redes")
        self.assertEqual(refs["abas"].get(), "Calcular")
        for nome in ("Calcular", "Dividir em sub-redes", "Treinar"):
            refs["abas"].tab(nome)  # Não existe aba com outro nome: daria erro
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertEqual(refs["placar"].cget("text"), "Acertos: 0   Erros: 0")
        self.assertIsNotNone(refs["estado_treino"]["ex"])
        self.assertEqual(refs["pergunta"].cget("text"), refs["estado_treino"]["ex"].pergunta)
        self.assertEqual(self.texto(refs["resultado"]), "")
        self.assertEqual(refs["modo"].get(), "Sub-redes iguais")

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_de_cada_aba_cabe_na_altura_da_janela_ate_com_resultado(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada aba pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        self.digitar(refs["entrada"], "192.168.10.37/26")
        refs["calcular"]()
        self.digitar(refs["bloco"], "192.168.0.0/24")
        refs["escolher_modo"]("Por setor (VLSM)")
        refs["setores"].insert("1.0", "\n".join(f"Setor{i} {10 * i}" for i in range(1, 9)))
        refs["dividir"]()
        self.exercicio_fixo(refs)
        refs["desistir"]()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        for nome in ("Calcular", "Dividir em sub-redes", "Treinar"):
            self.assertLessEqual(refs["abas"].tab(nome).winfo_reqheight() / escala, 520, nome)  # A janela tem 700 e as abas e o Fechar ocupam uns 120
            self.assertLessEqual(refs["abas"].tab(nome).winfo_reqwidth() / escala, 910, nome)  # E tem 940 de largura: a tabela de sub-redes não pode ficar cortada
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    # --- Aba Calcular ---
    def test_calcular_mostra_tudo_e_o_botao_chama_o_calculo(self):
        refs = self.abrir()
        self.digitar(refs["entrada"], "  192.168.10.37   255.255.255.192 ")
        refs["botao_calcular"].invoke()
        texto = self.texto(refs["resultado"])
        for esperado in ("192.168.10.0", "192.168.10.63", "192.168.10.1", "192.168.10.62", "62", "255.255.255.192", "0.0.0.63", "privado",
                         "11000000.10101000.00001010.00-100101", "11111111.11111111.11111111.11-000000"):
            self.assertIn(esperado, texto)
        self.assertEqual(texto, redes.texto_do_calculo(redes.calcular("192.168.10.37/26")))
        self.assertEqual(refs["mensagem"].cget("text"), "")
        self.assertTrue(refs["entrada"]._entry.bind("<Return>"))  # Enter calcula

    def test_calcular_com_erro_explica_e_nao_deixa_o_resultado_antigo(self):
        refs = self.abrir()
        self.digitar(refs["entrada"], "10.0.0.1/8")
        self.assertIsNotNone(refs["calcular"]())
        self.digitar(refs["entrada"], "10.0.0.1 255.0.255.0")
        self.assertIsNone(refs["calcular"]())
        self.assertTrue(refs["mensagem"].cget("text").startswith("✘ A máscara 255.0.255.0 não é válida"))
        self.assertEqual(self.texto(refs["resultado"]), "")
        limpar, anexar = self.copiando()
        self.assertFalse(refs["copiar"]())
        self.assertEqual(refs["aviso_copia"].cget("text"), "Calcule um endereço primeiro.")
        anexar.assert_not_called()
        self.digitar(refs["entrada"], "")
        refs["calcular"]()
        self.assertIn("Escreva um endereço IP", refs["mensagem"].cget("text"))

    def test_copiar_leva_o_resultado_sem_tocar_na_area_de_transferencia_de_verdade(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        refs["botao_copiar"].invoke()  # Antes de calcular: não copia nada
        anexar.assert_not_called()
        self.digitar(refs["entrada"], "172.16.45.200/20")
        refs["calcular"]()
        refs["botao_copiar"].invoke()
        limpar.assert_called_once_with()
        anexar.assert_called_once_with(redes.texto_do_calculo(redes.calcular("172.16.45.200/20")))
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Copiado")
        self.digitar(refs["entrada"], "x")
        refs["calcular"]()
        self.assertEqual(refs["aviso_copia"].cget("text"), "")  # O aviso é do resultado anterior

    def test_barra_31_e_32_aparecem_com_a_observacao(self):
        refs = self.abrir()
        for texto, trecho in (("10.0.0.4/31", "ponto a ponto"), ("10.0.0.9/32", "um endereço só"), ("0.0.0.0/0", "rota padrão")):
            self.digitar(refs["entrada"], texto)
            refs["calcular"]()
            self.assertIn(trecho, self.texto(refs["resultado"]), texto)

    # --- Aba Dividir ---
    def test_dividir_em_partes_iguais_enche_a_tabela_e_explica(self):
        refs = self.abrir()
        self.assertEqual([refs["tabela"].heading(c)["text"] for c in refs["tabela"]["columns"]], list(redes.CABECALHO))
        self.digitar(refs["bloco"], "192.168.0.0/24")
        self.digitar(refs["quantidade"], "5")
        refs["botao_dividir"].invoke()
        linhas = self.linhas_da_tabela(refs)
        self.assertEqual(len(linhas), 5)
        self.assertEqual(linhas[0], ("Sub-rede 1", "", "192.168.0.0/27", "255.255.255.224", "192.168.0.1", "192.168.0.30", "192.168.0.31", "30"))
        self.assertEqual(linhas[4][2], "192.168.0.128/27")
        avisos = self.texto(refs["avisos"])
        self.assertIn("de /24 para /27", avisos)
        self.assertIn("sobram 3 sub-redes livres", avisos)
        self.assertTrue(refs["bloco"]._entry.bind("<Return>") and refs["quantidade"]._entry.bind("<Return>"))

    def test_trocar_o_modo_mostra_so_o_campo_que_vale(self):
        refs = self.abrir()
        iguais, vlsm = refs["quantidade"].master, refs["setores"].master
        self.assertEqual((iguais.winfo_manager(), vlsm.winfo_manager()), ("pack", ""))
        refs["escolher_modo"]("Por setor (VLSM)")
        self.assertEqual((iguais.winfo_manager(), vlsm.winfo_manager(), refs["modo"].get()), ("", "pack", "Por setor (VLSM)"))
        refs["escolher_modo"]("Sub-redes iguais")
        self.assertEqual((iguais.winfo_manager(), vlsm.winfo_manager()), ("pack", ""))

    def test_dividir_por_setor_ordena_do_maior_para_o_menor_e_copia_a_tabela(self):
        refs = self.abrir()
        refs["escolher_modo"]("Por setor (VLSM)")
        self.digitar(refs["bloco"], "192.168.0.0/24")
        refs["setores"].insert("1.0", "Servidores 10\nVendas 100\nSuporte 25\nFinanceiro 50")
        self.assertEqual(refs["atalho_dividir"](), "break")  # Ctrl+Enter divide e não quebra a linha
        self.assertEqual(refs["setores"].get("1.0", "end-1c"), "Servidores 10\nVendas 100\nSuporte 25\nFinanceiro 50")
        self.assertTrue(refs["setores"]._textbox.bind("<Control-Return>"))
        linhas = self.linhas_da_tabela(refs)
        self.assertEqual([(l[0], l[1], l[2], l[7]) for l in linhas], [("Vendas", "100", "192.168.0.0/25", "126"), ("Financeiro", "50", "192.168.0.128/26", "62"),
                                                                       ("Suporte", "25", "192.168.0.192/27", "30"), ("Servidores", "10", "192.168.0.224/28", "14")])
        self.assertIn("Usados 240 de 256", self.texto(refs["avisos"]))
        limpar, anexar = self.copiando()
        refs["botao_copiar_tabela"].invoke()
        divisao = redes.dividir_vlsm("192.168.0.0/24", "Servidores 10\nVendas 100\nSuporte 25\nFinanceiro 50")
        anexar.assert_called_once_with(redes.texto_da_divisao(divisao))
        self.assertEqual(refs["aviso_tabela"].cget("text"), "✔ Copiado")

    def test_nao_cabe_aparece_nos_avisos_e_o_que_coube_na_tabela(self):
        refs = self.abrir()
        refs["escolher_modo"]("Por setor (VLSM)")
        self.digitar(refs["bloco"], "192.168.0.0/24")
        refs["setores"].insert("1.0", "A 200\nB 100")
        refs["dividir"]()
        self.assertEqual([l[0] for l in self.linhas_da_tabela(refs)], ["A"])
        avisos = self.texto(refs["avisos"])
        self.assertIn("Não cabe", avisos)
        self.assertIn("Ficou de fora: B", avisos)

    def test_dividir_com_erro_limpa_a_tabela_e_nao_copia_a_velha(self):
        refs = self.abrir()
        self.digitar(refs["bloco"], "192.168.0.0/24")
        self.digitar(refs["quantidade"], "4")
        refs["dividir"]()
        self.assertEqual(len(self.linhas_da_tabela(refs)), 4)
        self.digitar(refs["quantidade"], "100")  # Um /24 só vai até 64 sub-redes
        self.assertIsNone(refs["dividir"]())
        self.assertEqual(self.linhas_da_tabela(refs), [])
        self.assertTrue(self.texto(refs["avisos"]).startswith("✘ Um bloco /24 só pode ser dividido em até 64"))
        limpar, anexar = self.copiando()
        self.assertFalse(refs["copiar_tabela"]())
        self.assertEqual(refs["aviso_tabela"].cget("text"), "Divida um bloco primeiro.")
        anexar.assert_not_called()
        self.digitar(refs["bloco"], "999.1.1.1/24")
        refs["dividir"]()
        self.assertIn("não é um endereço IPv4 válido", self.texto(refs["avisos"]))
        refs["escolher_modo"]("Por setor (VLSM)")
        self.digitar(refs["bloco"], "192.168.0.0/24")
        refs["dividir"]()  # Sem nenhum setor escrito
        self.assertIn("pelo menos um setor", self.texto(refs["avisos"]))

    # --- Aba Treinar ---
    def test_acertar_vale_um_ponto_mostra_a_conta_e_so_conta_uma_vez(self):
        refs = self.abrir()
        ex = self.exercicio_fixo(refs)
        self.assertEqual(refs["pergunta"].cget("text"), "Qual é o endereço de rede de 172.16.45.200/20?")
        self.assertEqual(self.texto(refs["passos"]), "")  # A conta só aparece depois de responder
        self.digitar(refs["resposta"], "  172.16.32.0 ")
        refs["botao_conferir"].invoke()
        self.assertEqual(refs["veredito"].cget("text"), "✔ Certo!")
        self.assertEqual(self.texto(refs["passos"]), ex.passos.strip())
        self.assertIn("10101100.00010000.0010-0000.00000000", self.texto(refs["passos"]))
        self.assertEqual(refs["placar"].cget("text"), "Acertos: 1   Erros: 0   (100% de acerto)")
        self.assertEqual((cand_db.meta_obter("calc_redes:acertos"), cand_db.meta_obter("calc_redes:erros")), ("1", None))
        self.assertEqual((refs["botao_conferir"].cget("state"), refs["botao_desistir"].cget("state")), ("disabled", "disabled"))
        self.assertIsNone(refs["conferir"]())  # Conferir de novo não soma nada
        self.assertFalse(refs["desistir"]())
        self.assertEqual(redes.placar(), (1, 0))

    def test_errar_vale_um_erro_e_diz_a_resposta_certa(self):
        refs = self.abrir()
        self.exercicio_fixo(refs)
        self.digitar(refs["resposta"], "172.16.32.1")
        self.assertIs(refs["conferir"](), False)
        self.assertEqual(refs["veredito"].cget("text"), "✘ Não é essa. A resposta certa é 172.16.32.0.")
        self.assertIn("Resposta: 172.16.32.0", self.texto(refs["passos"]))
        self.assertEqual(refs["placar"].cget("text"), "Acertos: 0   Erros: 1   (0% de acerto)")
        self.assertEqual(redes.placar(), (0, 1))

    def test_resposta_que_nao_da_para_ler_nao_conta_e_deixa_tentar_de_novo(self):
        refs = self.abrir()
        self.exercicio_fixo(refs)
        for resposta, trecho in (("", "Escreva a resposta primeiro."), ("abc", "Não entendi “abc”"), ("172.16.32", "Não entendi")):
            self.digitar(refs["resposta"], resposta)
            self.assertIsNone(refs["conferir"](), resposta)
            self.assertIn(trecho, refs["veredito"].cget("text"))
            self.assertEqual((redes.placar(), self.texto(refs["passos"])), ((0, 0), ""))
            self.assertEqual(refs["botao_conferir"].cget("state"), "normal")
        self.digitar(refs["resposta"], "172.16.32.0")
        self.assertIs(refs["conferir"](), True)

    def test_nao_sei_mostra_a_conta_e_conta_como_erro(self):
        refs = self.abrir()
        refs["mostrar_exercicio"](redes.montar_exercicio("hosts", 27))
        refs["botao_desistir"].invoke()
        self.assertEqual(refs["veredito"].cget("text"), "👁 A resposta é 30. Isso conta como erro: veja a conta abaixo.")
        self.assertIn("Resposta: 30", self.texto(refs["passos"]))
        self.assertEqual(redes.placar(), (0, 1))
        self.assertEqual(refs["placar"].cget("text"), "Acertos: 0   Erros: 1   (0% de acerto)")
        self.digitar(refs["resposta"], "30")
        self.assertIsNone(refs["conferir"]())  # Depois de ver a conta não dá para "acertar" o mesmo exercício
        self.assertEqual(redes.placar(), (0, 1))

    def test_proximo_traz_outro_exercicio_limpo(self):
        refs = self.abrir()
        self.exercicio_fixo(refs)
        self.digitar(refs["resposta"], "172.16.32.0")
        refs["conferir"]()
        novo = redes.montar_exercicio("mascara", 21)
        with mock.patch.object(redes, "gerar_exercicio", return_value=novo) as sorteio:
            refs["botao_proximo"].invoke()
        sorteio.assert_called_once_with()
        self.assertEqual(refs["pergunta"].cget("text"), "Qual é a máscara de um /21?")
        self.assertEqual((refs["resposta"].get(), refs["veredito"].cget("text"), self.texto(refs["passos"])), ("", "", ""))
        self.assertEqual((refs["botao_conferir"].cget("state"), refs["botao_desistir"].cget("state")), ("normal", "normal"))
        self.digitar(refs["resposta"], "255.255.248.0")
        self.assertIs(refs["conferir"](), True)
        self.assertEqual(redes.placar(), (2, 0))

    def test_enter_confere_e_depois_passa_para_o_proximo(self):
        refs = self.abrir()
        self.assertTrue(refs["resposta"]._entry.bind("<Return>"))
        self.exercicio_fixo(refs)
        self.digitar(refs["resposta"], "172.16.32.0")
        refs["enter"]()
        self.assertEqual(redes.placar(), (1, 0))
        novo = redes.montar_exercicio("hosts", 27)
        with mock.patch.object(redes, "gerar_exercicio", return_value=novo):
            refs["enter"]()  # O mesmo Enter, já respondido, vai para o próximo
        self.assertEqual(refs["pergunta"].cget("text"), "Quantos hosts úteis tem um /27?")
        self.assertEqual(redes.placar(), (1, 0))

    def test_o_placar_aparece_ao_reabrir_a_janela(self):
        redes.registrar(True)
        redes.registrar(True)
        redes.registrar(False)
        refs = self.abrir()
        self.assertEqual(refs["placar"].cget("text"), "Acertos: 2   Erros: 1   (66% de acerto)")

    # --- Privacidade ---
    def test_so_o_placar_vai_para_o_banco_nada_do_que_foi_digitado(self):
        refs = self.abrir()
        self.digitar(refs["entrada"], "10.77.88.99/21")
        refs["calcular"]()
        self.digitar(refs["bloco"], "10.77.0.0/16")
        refs["setores"].insert("1.0", "Contabilidade 33\nSetorSecreto 44")
        refs["escolher_modo"]("Por setor (VLSM)")
        refs["dividir"]()
        self.exercicio_fixo(refs)
        self.digitar(refs["resposta"], "10.77.88.99")
        refs["conferir"]()
        with cand_db._conexao() as con:
            guardado = " ".join(f"{linha['chave']}={linha['valor']}" for linha in con.execute("SELECT chave, valor FROM meta"))
        for segredo in ("10.77", "88.99", "Contabilidade", "SetorSecreto", "172.16"):
            self.assertNotIn(segredo, guardado)
        self.assertEqual(re.findall(r"calc_redes:\w+=\d+", guardado), ["calc_redes:erros=1"])


if __name__ == "__main__":
    unittest.main()
