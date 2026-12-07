"""5.0.21: o anúncio que aceita o currículo por e-mail e pelo WhatsApp vai pelo WhatsApp (escolha do usuário em 05/12/2026: em 11/2026, 15 de
30 envios pelo WhatsApp tiveram resposta, contra 13 de 126 por e-mail). O 'somente por e-mail' do anúncio, o e-mail bloqueado, o telefone que
não é celular e o envio pelo WhatsApp desligado continuam no e-mail. Os dados são inventados."""
import unittest
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.email_manager as email_mgr
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

ANUNCIO = "VAGA: Operadora de Caixa\nEmpresa: Loja Boa\nEnvie o currículo para rh@lojaboa.com.br ou WhatsApp (61) 98765-4321."
VAGA = {"cargo": "Operadora de Caixa", "email": "rh@lojaboa.com.br", "whatsapp": "61987654321"}


class TestWhatsAppQuandoTemOsDois(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, whatsapp_enviar_pelo_whatsapp=True, whatsapp_modo_assistido=True,
                                          limite_envios_automaticos_dia=20)
        self.smtp = SmtpFalso()
        for trava in (mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp),
                      mock.patch.object(curriculo_ia, "obter_texto_curriculo", return_value="Operadora de caixa por 2 anos."),
                      mock.patch.object(curriculo_ia, "calcular_compatibilidade", side_effect=lambda *a, **k: {"nota": 80}),
                      mock.patch.object(wpp, "enfileirar_envio")):  # Nunca abre o WhatsApp de verdade
            self.addCleanup(trava.stop)
            trava.start()

    def _processar(self, texto=ANUNCIO):
        resultado, = vagas.processar_mensagem(texto, origem="Rainha", message_id="M1")
        return resultado, cand_db.obter_vaga_recebida(resultado["id"])

    def test_vai_pelo_whatsapp_e_espera_o_seu_enviar_no_modo_assistido(self):
        resultado, linha = self._processar()
        self.assertEqual(resultado["decisao"], vagas.VIA_WHATSAPP)
        self.assertEqual((linha["email"] or "", linha["whatsapp"]), ("", "61987654321"))
        self.assertEqual(self.smtp.enviados, [])

    def test_sem_o_modo_assistido_o_robo_manda_pelo_whatsapp(self):
        config_mgr._current_config["whatsapp_modo_assistido"] = False
        with mock.patch.object(vagas.seguranca, "quando_pode_enviar", return_value=None):
            resultado, linha = self._processar()
        self.assertEqual(resultado["decisao"], vagas.ENVIANDO_WHATSAPP)
        self.assertEqual(wpp.enfileirar_envio.call_args[0][0].numero, "61987654321")
        self.assertEqual(self.smtp.enviados, [])

    def test_o_anuncio_que_diz_somente_por_email_continua_no_email(self):
        resultado, linha = self._processar(ANUNCIO + " Currículos somente por e-mail.")
        self.assertEqual((linha["email"], linha["whatsapp"] or ""), ("rh@lojaboa.com.br", ""))
        self.assertNotIn(resultado["decisao"], (vagas.VIA_WHATSAPP, vagas.ENVIANDO_WHATSAPP))
        wpp.enfileirar_envio.assert_not_called()

    def test_com_o_envio_pelo_whatsapp_desligado_fica_tudo_como_antes(self):
        config_mgr._current_config["whatsapp_enviar_pelo_whatsapp"] = False
        resultado, linha = self._processar()
        self.assertEqual(linha["email"], "rh@lojaboa.com.br")
        self.assertNotIn(resultado["decisao"], (vagas.VIA_WHATSAPP, vagas.ENVIANDO_WHATSAPP))
        wpp.enfileirar_envio.assert_not_called()

    def test_quando_fica_no_email(self):
        self.assertEqual(vagas.preferir_o_whatsapp(VAGA)["email"], "")
        self.assertEqual(vagas.preferir_o_whatsapp({**VAGA, "whatsapp": "5561987654321"})["email"], "")  # Com o +55 também é celular
        for motivo, vaga in (("telefone fixo", {**VAGA, "whatsapp": "6133445566"}), ("celular sem o 9", {**VAGA, "whatsapp": "6187654321"}),
                             ("sem WhatsApp", {**VAGA, "whatsapp": ""}), ("sem e-mail", {**VAGA, "email": ""})):
            self.assertEqual(vagas.preferir_o_whatsapp(vaga), vaga, motivo)
        with mock.patch.object(email_mgr, "esta_bloqueado", return_value=True):
            self.assertEqual(vagas.preferir_o_whatsapp(VAGA), VAGA)


if __name__ == "__main__":
    unittest.main()
