"""5.0.27: em 09/12/2026 às 01h42, com você jogando, o WhatsApp do app voltou depois de 1 hora fechado e abriu por cima do jogo. O
Windows dizia que nada estava em tela cheia: o jogo estava em "tela cheia sem borda", uma janela do tamanho do monitor. Agora essa janela
também conta, e os robôs do LinkedIn que abrem o Chrome sozinhos (o post do dia e a candidatura) esperam do mesmo jeito."""
import sys
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_post_automatico import Base, COMPLETO, DIA, MEIO_DIA

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.linkedin_api as api
import modules.linkedin_automacao as linkedin
import modules.post_automatico as automatico
import modules.whatsapp_automation as wpp

MONITOR = (0, 0, 1920, 1080)


class TestJanelaDoTamanhoDoMonitor(unittest.TestCase):
    def test_so_conta_a_que_cobre_o_proprio_monitor_inteiro(self):
        self.assertTrue(wpp._cobre_o_monitor((0, 0, 1920, 1080), MONITOR))  # Tela cheia sem borda
        self.assertTrue(wpp._cobre_o_monitor((1920, 0, 3840, 1080), (1920, 0, 3840, 1080)))  # No segundo monitor
        self.assertFalse(wpp._cobre_o_monitor((-8, -8, 1928, 1040), MONITOR))  # Maximizada: a barra de tarefas continua à vista
        self.assertFalse(wpp._cobre_o_monitor((100, 100, 1200, 800), MONITOR))
        self.assertFalse(wpp._cobre_o_monitor((0, 0, 1920, 1080), (1920, 0, 3840, 1080)))

    def test_conta_mesmo_com_o_windows_dizendo_que_nada_esta_em_tela_cheia(self):
        with mock.patch.object(wpp, "_estado_da_tela", return_value=5):  # 5: o Windows aceitaria avisos (o que ele disse em 09/12)
            with mock.patch.object(wpp, "_janela_da_frente_cobre_a_tela", return_value=True):
                self.assertTrue(wpp.tela_ocupada())
            with mock.patch.object(wpp, "_janela_da_frente_cobre_a_tela", return_value=False):
                self.assertFalse(wpp.tela_ocupada())

    @unittest.skipUnless(sys.platform == "win32", "só no Windows")
    def test_le_a_janela_da_frente_sem_quebrar(self):
        self.assertIn(wpp._janela_da_frente_cobre_a_tela(), (True, False))  # Só lê: não muda nada na tela


class TestWhatsAppEsperaOJogoSemBorda(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(nome_grupo_vagas="Rainha")

        def limpar():
            for chave in ("desde", "minimizar"):
                wpp._reabertura.pop(chave, None)
            wpp._reabertura["conversa"] = None
        self.addCleanup(limpar)

    def test_depois_de_uma_hora_espera_o_jogo_sair_da_frente(self):
        """O caso de 09/12: fechada às 00h40; às 01h42 (62 minutos), você jogando com teclado e mouse."""
        wpp._reabertura.update(conversa="Rainha", desde=time.monotonic() - 62 * 60)
        with mock.patch.object(wpp, "iniciar_monitoramento_whatsapp_gerenciador_agora") as iniciar:
            with mock.patch.object(wpp, "_janela_da_frente_cobre_a_tela", return_value=True):
                self.assertFalse(wpp.reabrir_se_der(sem_uso=0))
            iniciar.assert_not_called()
            self.assertEqual(wpp._reabertura["conversa"], "Rainha")  # Continua esperando
            self.assertTrue(wpp.reabrir_se_der(sem_uso=0))  # O jogo saiu da frente
        iniciar.assert_called_once_with(silencioso=True)


class TestPostDoRoboEsperaOJogo(Base):
    def setUp(self):
        super().setUp()
        config_mgr._current_config["post_publicar_por"] = automatico.NAVEGADOR
        api.conectado.return_value = False
        self.robo = mock.patch.object(automatico.post_navegador, "publicar", return_value=(automatico.post_navegador.PUBLICADO, "")).start()

    def test_com_tela_cheia_nem_abre_o_chrome_e_publica_depois(self):
        post_id = self._rascunho()
        with mock.patch.object(wpp, "_janela_da_frente_cobre_a_tela", return_value=True):
            self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.robo.assert_not_called()
        self.assertFalse(cand_db.meta_obter(f"post_tentado:{DIA}"))  # A tentativa do dia continua livre
        self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=30)), post_id)
        self.robo.assert_called_once_with(COMPLETO, clicar=True)

    def test_pela_api_nao_precisa_esperar(self):
        config_mgr._current_config["post_publicar_por"] = automatico.API
        api.conectado.return_value = True
        post_id = self._rascunho()
        with mock.patch.object(wpp, "_janela_da_frente_cobre_a_tela", return_value=True):
            self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA), post_id)  # Sem janela nenhuma: não atrapalha o jogo
        self.robo.assert_not_called()


class TestCandidaturaDoLinkedInEsperaOJogo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config["linkedin_auto_ativo"] = True

    def test_com_tela_cheia_nem_procura_as_vagas(self):
        dez_horas = datetime(2026, 11, 17, 10, 0)
        with mock.patch.object(linkedin, "conta_errada", return_value=False), mock.patch.object(linkedin, "conta_conferida", return_value=True), \
                mock.patch.object(linkedin, "_quantas_cabem", return_value=5), mock.patch.object(linkedin, "vagas_elegiveis", return_value=[]) as fila:
            with mock.patch.object(wpp, "_janela_da_frente_cobre_a_tela", return_value=True):
                self.assertFalse(linkedin.iniciar_se_ligado(dez_horas))
            fila.assert_not_called()
            self.assertFalse(linkedin.iniciar_se_ligado(dez_horas))  # Sem jogo na frente ele procura (e a fila está vazia)
        fila.assert_called_once()


if __name__ == "__main__":
    unittest.main()
