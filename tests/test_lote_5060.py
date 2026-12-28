"""5.0.60: o follow-up do WhatsApp só vai sozinho com "Enviar follow-ups sozinho" ligado, a tela Ajustes rápidos do celular e as perguntas de inglês com Anterior e Próxima."""
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.followup as followup

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _textos(tela):
    return " | ".join(b.get("texto") or b.get("rotulo") or "" for b in tela["blocos"])


class TestFollowupDoWhatsapp(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_com_a_chave_geral_desligada_nada_vai_sozinho(self):
        config_mgr._current_config.update(followup_whatsapp_ativo=True, followup_envio_automatico=False)
        with mock.patch.object(followup, "pendentes_whatsapp", return_value=[{"id": 1}]) as achar:
            self.assertEqual(followup.pendentes_whatsapp_para_enviar_sozinho(), [])
        achar.assert_not_called()

    def test_com_a_chave_geral_ligada_vai_como_antes(self):
        config_mgr._current_config.update(followup_whatsapp_ativo=True, followup_envio_automatico=True)
        with mock.patch.object(followup, "pendentes_whatsapp", return_value=[{"id": 1}]):
            self.assertEqual(followup.pendentes_whatsapp_para_enviar_sozinho(), [{"id": 1}])

    def test_a_verificacao_automatica_usa_so_a_lista_que_respeita_a_chave(self):
        with open(os.path.join(RAIZ, "modules", "automacoes.py"), encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("followup.pendentes_whatsapp_para_enviar_sozinho()", texto)
        self.assertNotIn("followup.pendentes_whatsapp()", texto)

    def test_a_tela_de_configuracao_avisa_que_o_whatsapp_depende_da_chave_geral(self):
        with open(os.path.join(RAIZ, "modules", "config_manager.py"), encoding="utf-8") as f:
            self.assertIn("só vai sozinho se 'Enviar follow-ups sozinho' estiver ligado", f.read())


class TestAjustesDoCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        parada = mock.patch.object(config_mgr, "salvar_configuracoes_internamente")  # Nunca grava o config.json de verdade
        self.salvou = parada.start()
        self.addCleanup(parada.stop)

    def test_liga_e_desliga_e_guarda(self):
        config_mgr._current_config["followup_whatsapp_ativo"] = True
        tela = celular.agir("ajustes", "trocar", {"chave": "followup_whatsapp_ativo"}, {})
        self.assertFalse(config_mgr.get_config()["followup_whatsapp_ativo"])
        self.assertIn("Follow-up pelo WhatsApp: desligado.", _textos(tela))
        self.salvou.assert_called_once()
        celular.agir("ajustes", "trocar", {"chave": "followup_whatsapp_ativo"}, {})
        self.assertTrue(config_mgr.get_config()["followup_whatsapp_ativo"])

    def test_so_mexe_nas_chaves_da_lista(self):
        config_mgr._current_config["gmail_senha_app"] = "x"
        for chave in ("gmail_senha_app", "", None, 7):
            try:
                celular.agir("ajustes", "trocar", {"chave": chave}, {})
            except Exception:  # Chave fora da lista: erro, e nada muda
                pass
        self.assertEqual(config_mgr.get_config()["gmail_senha_app"], "x")
        self.salvou.assert_not_called()

    def test_a_tela_mostra_o_estado_e_o_botao_certo_de_cada_chave(self):
        config_mgr._current_config.update(followup_envio_automatico=False, followup_whatsapp_ativo=True, followup_ativo=True)
        texto = _textos(celular.agir("ajustes"))
        self.assertIn("✘ Enviar follow-ups sozinho", texto)
        self.assertIn("✔ Follow-up pelo WhatsApp", texto)
        tela = celular.agir("ajustes")
        rotulos = [b["rotulo"] for b in tela["blocos"] if b["t"] == "botao"]
        self.assertEqual(rotulos[:3], ["Ligar", "Desligar", "Desligar"])  # Os 3 primeiros são do grupo Follow-up


class TestPerguntasDeInglesSeguem(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_cada_pergunta_tem_anterior_e_proxima_e_a_ultima_volta_para_a_primeira(self):
        lista = celular.agir("ingles", "frases", {}, {})
        total = sum(len(b["itens"]) for b in lista["blocos"] if b["t"] == "opcoes")
        self.assertGreater(total, 3)
        for n in (0, 1, total - 1):
            tela = celular.agir("ingles", "frase", {"n": n}, {})
            itens = {i["rotulo"]: i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]}
            self.assertEqual(itens["Próxima pergunta →"]["dados"]["n"], (n + 1) % total)
            self.assertEqual(itens["← Anterior"]["dados"]["n"], (n - 1) % total)


if __name__ == "__main__":
    unittest.main()
