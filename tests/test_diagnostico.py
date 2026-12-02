import importlib
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.diagnostico as diagnostico
import modules.profile_manager as profile_mgr


class TestDiagnostico(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_componente_instalado_e_ausente(self):
        self.assertEqual(diagnostico.verificar_componente("json", "JSON", True)[0], diagnostico.OK)
        self.assertEqual(diagnostico.verificar_componente("modulo_que_nao_existe", "X", True)[0], diagnostico.ERRO)
        self.assertEqual(diagnostico.verificar_componente("modulo_que_nao_existe", "X", False)[0], diagnostico.AVISO)

    def test_reconhece_bloqueio_do_windows(self):
        erro = ImportError("DLL load failed while importing jiter: Uma política de Controle de Aplicativo bloqueou este arquivo.")
        with mock.patch.object(importlib, "import_module", side_effect=erro):
            nivel, _, detalhe = diagnostico.verificar_componente("jiter", "jiter", False)
        self.assertEqual(nivel, diagnostico.AVISO)
        self.assertIn("Controle Inteligente de Aplicativos", detalhe)

    def test_aponta_perfil_com_curriculo_inexistente(self):
        profile_mgr._current_profiles["Ana"] = {"email_usuario": "ana@gmail.com", "email_senha": "x", "curriculo_path": "D:/nao_existe.pdf"}
        resultados = {item: (nivel, detalhe) for nivel, item, detalhe in diagnostico.verificar_sistema()}
        self.assertEqual(resultados["Perfil 'Teste'"][0], diagnostico.OK)
        self.assertEqual(resultados["Perfil 'Ana'"][0], diagnostico.AVISO)
        self.assertIn("currículo não encontrado", resultados["Perfil 'Ana'"][1])


if __name__ == "__main__":
    unittest.main()
