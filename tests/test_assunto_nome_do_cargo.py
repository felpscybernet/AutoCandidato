"""'Nome completo do cargo' no assunto pedido é o nome do cargo (5.0.8). Em 02/12/2026 o Colégio Inesa pediu 'No assunto do e-mail, informe
o nome completo do cargo de interesse', e o currículo saiu com o assunto '<seu nome> do Setor Administrativo'."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import utils

NOME = "Maria Silva Souza"


class TestAssuntoComONomeDoCargo(unittest.TestCase):
    def test_nome_completo_do_cargo_e_o_cargo(self):  # O caso real de 02/12/2026
        self.assertEqual(utils.preencher_assunto_pedido("nome completo do cargo de interesse", NOME, "Setor Administrativo"), "Setor Administrativo")

    def test_o_pedido_inteiro_tambem(self):
        pedido = "informe o nome completo do cargo de interesse"
        self.assertEqual(utils.preencher_assunto_pedido(pedido, NOME, "Setor Administrativo"), "Setor Administrativo")

    def test_outros_jeitos_de_pedir_o_nome_do_cargo(self):
        for pedido in ("nome do cargo", "Nome completo da vaga", "o nome da função pretendida", "Nome da vaga de interesse"):
            self.assertEqual(utils.preencher_assunto_pedido(pedido, NOME, "Recepção"), "Recepção", pedido)

    def test_o_seu_nome_continua_entrando(self):
        casos = {"Currículo - Nome completo": "Currículo - Maria Silva Souza", "Vaga Recepção + seu nome completo": "Vaga Recepção - Maria Silva Souza",
                 "[Nome da vaga] - [Seu nome]": "Recepção - Maria Silva Souza"}
        for pedido, esperado in casos.items():
            self.assertEqual(utils.preencher_assunto_pedido(pedido, NOME, "Recepção"), esperado, pedido)


if __name__ == "__main__":
    unittest.main()
