"""Procurar atualização na hora: `consultar` diz se há versão nova, se está em dia ou se o GitHub não respondeu; `conferir` continua igual."""
import io
import json
import os
import unittest

from apoio import AmbienteDeTeste  # noqa: F401  (o apoio tem que vir antes dos módulos do app)
import modules.versao_nova as versao_nova

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def _abrir_com(corpo):
    return lambda pedido, timeout=0: _Resposta(json.dumps(corpo).encode("utf-8"))


def _abrir_sem_rede(pedido, timeout=0):
    raise OSError("sem rede")


class TestConsultar(unittest.TestCase):
    def test_versao_nova_sem_instalador(self):
        estado, nova = versao_nova.consultar("1.2.3", _abrir_com({"tag_name": "v1.2.4", "assets": []}))
        self.assertEqual(estado, "nova")
        self.assertEqual(nova["versao"], "1.2.4")
        self.assertIsNone(nova["instalador"])

    def test_em_dia_quando_a_versao_e_a_mesma_ou_mais_velha(self):
        for tag in ("v1.2.3", "v1.2.2"):
            self.assertEqual(versao_nova.consultar("1.2.3", _abrir_com({"tag_name": tag, "assets": []})), ("em_dia", None))

    def test_sem_resposta_quando_o_github_nao_responde_ou_vem_vazio(self):
        self.assertEqual(versao_nova.consultar("1.2.3", _abrir_sem_rede), ("sem_resposta", None))
        self.assertEqual(versao_nova.consultar("1.2.3", _abrir_com({})), ("sem_resposta", None))

    def test_conferir_continua_devolvendo_so_a_versao_nova(self):
        self.assertIsNone(versao_nova.conferir("1.2.3", _abrir_com({"tag_name": "v1.2.3"})))
        self.assertIsNone(versao_nova.conferir("1.2.3", _abrir_sem_rede))
        self.assertEqual(versao_nova.conferir("1.2.3", _abrir_com({"tag_name": "v1.3.0", "assets": []}))["versao"], "1.3.0")


class TestBotaoNoApp(unittest.TestCase):
    def test_o_rotulo_da_versao_e_o_menu_do_icone_chamam_a_conferencia(self):
        with open(os.path.join(RAIZ, "main_app.py"), encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("def _procurar_atualizacao(root):", texto)
        self.assertIn('rotulo_versao.bind("<Button-1>", lambda _evento: _procurar_atualizacao(root))', texto)
        self.assertIn('("🔄 Procurar atualização", lambda: _procurar_atualizacao(root))', texto)


if __name__ == "__main__":
    unittest.main()
