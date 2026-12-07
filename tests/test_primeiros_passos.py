"""Primeiros passos: até sair o primeiro currículo, O que fazer hoje mostra o que falta para o app começar (a chave da IA e o perfil) e, com
tudo pronto, 'Mandar o primeiro currículo'. As boas-vindas somem quando o perfil é salvo, e antes disto o resto ficava escondido no 'Verificar
o sistema'. Os dados são inventados."""
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.gemini_api as gemini
import modules.profile_manager as profile_mgr
import modules.proximas_acoes as proximas_acoes


class TestPrimeirosPassos(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()  # Perfil pronto (e-mail, senha de app e currículo) e a IA sem chave
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config["lembrar_primeiros_passos"] = True

    def passos(self):
        return [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.PRIMEIROS_PASSOS]

    def test_sem_a_chave_da_ia(self):
        passos = self.passos()
        self.assertEqual([a["chave"] for a in passos], ["primeiros_passos:ia"])
        self.assertEqual(passos[0]["pagina"], "config")
        self.assertIn("aistudio.google.com/apikey", passos[0]["detalhe"])

    def test_perfil_sem_senha_e_sem_curriculo(self):
        profile_mgr._current_profiles["Teste"].update(email_senha="", curriculo_path=os.path.join(self.ambiente.pasta.name, "nao_existe.pdf"))
        with mock.patch.object(gemini, "gemini_configurado", return_value=True):
            passos = self.passos()
        self.assertEqual([a["chave"] for a in passos], ["primeiros_passos:perfil"])
        self.assertEqual(passos[0]["pagina"], "perfis")
        self.assertIn("Sem senha de app nem login do Google", passos[0]["detalhe"])
        self.assertIn("currículo não encontrado", passos[0]["detalhe"])

    def test_tudo_pronto_pede_o_primeiro_curriculo(self):
        with mock.patch.object(gemini, "gemini_configurado", return_value=True):
            passos = self.passos()
        self.assertEqual([(a["chave"], a["pagina"]) for a in passos], [("primeiros_passos:primeiro_envio", "vaga")])

    def test_somem_depois_do_primeiro_curriculo(self):
        self.assertTrue(self.passos())
        cand_db.registrar_candidatura("rh@empresa.example", vaga="Assistente", empresa="Loja Boa")
        self.assertEqual(self.passos(), [])

    def test_da_para_dispensar_ou_desligar(self):
        proximas_acoes.dispensar(self.passos()[0])
        self.assertEqual(self.passos(), [])
        with mock.patch.object(gemini, "gemini_configurado", return_value=True):
            self.assertEqual(len(self.passos()), 1)  # Outra linha (o primeiro envio) ainda aparece
            config_mgr._current_config["lembrar_primeiros_passos"] = False
            self.assertEqual(self.passos(), [])

    def test_vem_logo_depois_do_que_e_urgente(self):
        ordem = proximas_acoes.ORDEM
        self.assertLess(ordem.index(proximas_acoes.PRIMEIROS_PASSOS), ordem.index(proximas_acoes.INSCREVER))


class TestMesmoTesteDoVerificarSistema(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_perfil_pronto_nao_tem_problema(self):
        self.assertEqual(diagnostico.problemas_do_perfil("Teste", profile_mgr._current_profiles["Teste"]), [])

    def test_o_verificar_sistema_usa_o_mesmo_teste(self):
        profile_mgr._current_profiles["Teste"].update(email_usuario="sem-arroba")
        resultados = {item: (nivel, detalhe) for nivel, item, detalhe in diagnostico.verificar_sistema()}
        self.assertEqual(resultados["Perfil 'Teste'"][0], diagnostico.AVISO)
        self.assertIn("e-mail do remetente inválido", resultados["Perfil 'Teste'"][1])


if __name__ == "__main__":
    unittest.main()
