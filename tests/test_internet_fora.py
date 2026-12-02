"""4.25.0: sem internet, o WhatsApp do app continua tentando voltar. Em 24/11/2026 a internet ficou fora por horas; contar cada tentativa
como erro faria o WhatsApp desistir na terceira, e cada tentativa mandaria um aviso."""
import unittest
from unittest import mock

from apoio import AmbienteDeTeste
import modules.config_manager as config_mgr
import modules.whatsapp_automation as wpp


class TestSemInternetContinuaTentando(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(nome_grupo_vagas="Rainha")

        def limpar():
            for chave in ("desde", "minimizar"):
                wpp._reabertura.pop(chave, None)
            wpp._reabertura["conversa"] = None
        self.addCleanup(limpar)

    def test_falta_de_internet_nao_esgota_as_tentativas(self):
        with mock.patch("modules.notificacoes.notificar") as aviso:
            for _ in range(wpp.QUEDAS_POR_HORA + 3):
                self.assertTrue(wpp._reabrir_depois("Rainha", motivo=wpp.MOTIVO_NAO_CARREGOU))
            self.assertTrue(wpp._reabrir_depois("Rainha", motivo="unknown error: net::ERR_NAME_NOT_RESOLVED"))
        chaves = {chamada.kwargs["chave"] for chamada in aviso.call_args_list}
        self.assertEqual(len(chaves), 1)  # Um aviso por hora (o notificar não repete a mesma chave)
        self.assertIn("internet", aviso.call_args.args[1])

    def test_erro_de_verdade_ainda_para_na_terceira_queda(self):
        with mock.patch("modules.notificacoes.notificar"):
            resultados = [wpp._reabrir_depois("Rainha", motivo="Message: unknown error: web view not found") for _ in range(wpp.QUEDAS_POR_HORA + 1)]
        self.assertEqual(resultados, [True] * wpp.QUEDAS_POR_HORA + [False])


if __name__ == "__main__":
    unittest.main()
