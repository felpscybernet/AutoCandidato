"""4.25.1: a conversa que espera você dizer de qual vaga é ('🔎 Recrutador novo?') não é lida como anúncio.

Em 25/11/2026 às 18:18 uma conversa de um número novo virou 'Recrutador novo?' (cita o seu nome e o cargo) e, na mesma volta, a leitura de
todas as conversas transformou a mensagem dela na vaga 'assistente Administrativo / Recepção', 'Sem contato'."""
import queue
import threading
import unittest
from unittest import mock

from apoio import AmbienteDeTeste
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.vinculo_recrutador as vinculo
import modules.whatsapp_automation as wpp

TITULO = "+55 61 90000-3333"
PREVIA = "Olá Maria, temos uma vaga de Assistente Administrativo. Envie seu currículo para rh@empresa.com.br"


class TestConversaSugeridaComoRecrutador(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config["whatsapp_todas_as_conversas"] = True
        self.monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue())
        self.monitor.driver = mock.Mock()
        self.monitor._limpar_busca = lambda: None

    def _sugerir(self):
        return cand_db.possivel_recrutador_salvar(canal="WhatsApp", contato=TITULO, numero="61900003333", previa=PREVIA, pontos=60,
                                                  motivo="cita o seu nome")

    def _abertas(self):
        self.monitor._proxima_varredura = 0
        self.monitor.driver.execute_script.return_value = [{"titulo": TITULO, "ultima": PREVIA, "ultima_minha": False, "nao_lidas": 1}]
        with mock.patch.object(self.monitor, "_ler_outra_conversa", return_value=True) as ler:
            self.monitor.verificar_outras_conversas()
        return ler.call_count

    def test_esperando_voce_dizer_a_vaga_nao_vira_anuncio(self):
        self._sugerir()
        self.assertEqual(self._abertas(), 0)

    def test_depois_de_nao_e_recrutador_volta_a_ser_lida(self):
        cand_db.possivel_recrutador_decidir(self._sugerir(), vinculo.NAO_E)
        self.assertEqual(self._abertas(), 1)

    def test_sem_sugestao_continua_sendo_lida(self):
        self.assertEqual(self._abertas(), 1)


if __name__ == "__main__":
    unittest.main()
