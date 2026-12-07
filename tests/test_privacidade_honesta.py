"""Privacidade honesta (5.0.15). O README prometia 'Os seus dados ficam só no seu computador', mas o anúncio, o currículo e as mensagens vão
para a IA (com e-mails, telefones, CPF e o nome trocados por marcas); e o link do perfil do LinkedIn, que leva o nome da pessoa, ia como era.
Agora o link do perfil também vira marca e volta na resposta, e o README e as boas-vindas dizem o que fica no computador e o que vai para a IA.
Os dados são inventados."""
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import main_app
import modules.camada_ia as camada
import modules.gemini_api as gemini
import modules.ia_cliente as ia

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = {"type": "OBJECT", "properties": {"texto": {"type": "STRING"}}}
PERFIL = "linkedin.com/in/maria-silva-a1b2c3"


class TestLinkDoPerfil(unittest.TestCase):
    def test_o_link_vira_marca_e_volta(self):
        mascara = camada.Mascara("Maria Silva", "Maria")
        texto = mascara.esconder(f"Maria Silva | {PERFIL} | Brasília")
        self.assertNotIn("maria-silva", texto)
        self.assertEqual(texto, "[MEU_NOME] | [LINK_1] | Brasília")
        self.assertEqual(mascara.devolver("Meu perfil: [LINK_1]"), f"Meu perfil: {PERFIL}")

    def test_o_mesmo_perfil_escrito_de_outro_jeito_ganha_a_mesma_marca(self):
        mascara = camada.Mascara()
        texto = mascara.esconder(f"https://www.{PERFIL}/ e {PERFIL} e br.linkedin.com/in/joao-souza")
        self.assertEqual(texto, "[LINK_1] e [LINK_1] e [LINK_2]")

    def test_numero_dentro_do_link_nao_vira_telefone(self):
        self.assertEqual(camada.Mascara().esconder("linkedin.com/in/maria-61900005678"), "[LINK_1]")

    def test_link_de_vaga_e_de_empresa_fica(self):  # Só o perfil de pessoa (linkedin.com/in/) vira marca
        texto = "Inscreva-se em https://www.linkedin.com/jobs/view/123456 ou https://empresa.example/vagas; página linkedin.com/company/loja-boa"
        self.assertEqual(camada.Mascara().esconder(texto), texto)

    def test_marca_torta_estragada_ou_perfil_inventado(self):
        mascara = camada.Mascara()
        mascara.esconder(f"Perfil: {PERFIL}")
        self.assertEqual(mascara.devolver("Veja [link 1]"), f"Veja {PERFIL}")
        self.assertTrue(camada.marca_quebrada(mascara.devolver("Veja [LINK_4]")))
        resposta = mascara.devolver("Meu perfil: [LINK_1]. Outro: https://linkedin.com/in/perfil-inventado")
        self.assertEqual(mascara.contatos_inventados(resposta), ["https://linkedin.com/in/perfil-inventado"])


class TestNoPontoUnico(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()  # Perfil: Maria Silva
        self.addCleanup(self.ambiente.encerrar)
        self.pedidos = []

        def gemini_falso(parts, schema, temperature, timeout, modelo):
            self.pedidos.append(parts)
            return {"texto": "Segue o meu perfil: [LINK_1]"}
        for patch in (mock.patch.object(gemini, "gemini_configurado", return_value=True), mock.patch.object(gemini, "gerar_json", side_effect=gemini_falso)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_ia_nao_ve_o_link_e_o_app_recebe_de_volta(self):
        dados = ia.gerar_json([{"text": f"Recrutador: me mande o seu LinkedIn. Currículo: Maria Silva, {PERFIL}"}], SCHEMA)
        self.assertEqual(dados, {"texto": f"Segue o meu perfil: {PERFIL}"})
        enviado = " ".join(p.get("text", "") for p in self.pedidos[-1])
        self.assertNotIn("linkedin.com/in/", enviado)
        self.assertIn("[LINK_1]", camada.AVISO_DAS_MARCAS)


class TestTextoHonesto(unittest.TestCase):
    def test_o_readme_nao_promete_o_que_nao_e(self):
        with open(os.path.join(RAIZ, "README.md"), encoding="utf-8") as arquivo:
            readme = arquivo.read()
        self.assertNotIn("Os seus dados ficam só no seu computador", readme)
        self.assertIn("Na chave grátis do Gemini", readme)
        self.assertIn("Para apagar tudo", readme)

    def test_as_boas_vindas_contam_o_que_vai_para_a_ia(self):
        self.assertIn("ficam só neste computador", main_app.BOAS_VINDAS)
        self.assertIn("Na chave grátis do Gemini", main_app.BOAS_VINDAS)


if __name__ == "__main__":
    unittest.main()
