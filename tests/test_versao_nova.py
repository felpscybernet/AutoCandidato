"""Aviso de versão nova: compara os números (5.0.10 é mais nova que 5.0.9), só lê a versão no GitHub e fica quieto sem internet."""
import io
import json
import unittest

import apoio  # noqa: F401 (põe a pasta do app no caminho do Python)

import modules.versao_nova as versao_nova


def _github(tag):
    def abrir(pedido, timeout):
        return io.BytesIO(json.dumps({"tag_name": tag, "html_url": versao_nova.PAGINA}).encode())
    return abrir


class TestVersaoNova(unittest.TestCase):
    def test_compara_os_numeros_e_nao_o_texto(self):
        self.assertTrue(versao_nova.mais_nova("5.0.9", "v5.0.10"))
        self.assertTrue(versao_nova.mais_nova("5.0.0", "v5.1.0"))
        self.assertFalse(versao_nova.mais_nova("5.0.0", "v5.0.0"))
        self.assertFalse(versao_nova.mais_nova("5.0.10", "5.0.9"))

    def test_avisa_so_quando_o_github_tem_uma_mais_nova(self):
        self.assertEqual(versao_nova.conferir("5.0.0", abrir=_github("v5.0.1")), "5.0.1")
        self.assertIsNone(versao_nova.conferir("5.0.1", abrir=_github("v5.0.1")))

    def test_sem_internet_fica_quieto(self):
        def sem_rede(pedido, timeout):
            raise OSError("sem rede")
        self.assertIsNone(versao_nova.conferir("5.0.0", abrir=sem_rede))

    def test_pergunta_so_a_ultima_versao_publicada(self):
        pedidos = []

        def abrir(pedido, timeout):
            pedidos.append(pedido)
            return _github("v5.0.0")(pedido, timeout)
        versao_nova.conferir("5.0.0", abrir=abrir)
        self.assertEqual(pedidos[0].full_url, versao_nova.ENDERECO)
        self.assertEqual(pedidos[0].get_method(), "GET")


if __name__ == "__main__":
    unittest.main()
