"""5.0.30: em 07/12/2026 o WhatsApp Web do app saiu da conta às 03h43 (pediu o QR Code) e o app esperou até 13h07 sem avisar ninguém,
com três linhas no log a cada 5 minutos. Agora ele avisa uma vez (e-mail, Telegram e o canto da tela) e espera calado."""
import queue
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO, PAGINA_FALSA

import modules.notificacoes as notificacoes
import modules.whatsapp_automation as wpp


class TelaDoQR:
    """O Chrome falso: a tela do QR Code, até `conectado` virar True."""
    conectado = False

    def find_elements(self, por, seletor):
        if seletor == "#pane-side":
            return [object()] if self.conectado else []
        return [object()] if seletor == "canvas" and not self.conectado else []

    def execute_script(self, *args):
        return ""


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.status = []
        self.monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue(),
                                           ao_mudar_status=self.status.append)
        self.monitor.driver = TelaDoQR()
        self.notificar = mock.Mock()
        for p in (mock.patch.object(wpp, "TEMPO_MAX_LOGIN_SEG", 0.05), mock.patch.object(self.monitor.parar, "wait"),
                  mock.patch.object(notificacoes, "notificar", self.notificar)):
            p.start()
            self.addCleanup(p.stop)

    def contar(self, trecho):
        return sum(trecho in s for s in self.status)


class TestSaiuDaContaNoMeioDoMonitoramento(Base):
    def test_avisa_uma_vez_e_espera_calado(self):
        for _ in range(4):  # Quatro esperas de 5 minutos seguidas (em 07/12 foram 105)
            self.assertTrue(self.monitor._desconectado())
        self.notificar.assert_called_once()
        titulo, texto = self.notificar.call_args.args[:2]
        self.assertIn("QR Code", titulo)
        self.assertIn("conversa 'Rainha'", texto)
        self.assertIn("'AutoCandidato (não feche)'", texto)
        self.assertEqual(self.notificar.call_args.kwargs["chave"], "whatsapp-qr")
        self.assertEqual([self.contar("desconectou"), self.contar("escaneie"), self.contar("Avisei você")], [1, 1, 1])
        self.assertEqual(len(self.status), 3)

    def test_quem_entra_de_novo_e_sai_outra_vez_recebe_outro_aviso(self):
        self.monitor._desconectado()
        self.monitor.driver.conectado = True
        self.assertFalse(self.monitor._desconectado())  # Entrou entre uma espera e outra
        self.assertIsNone(self.monitor.sem_login_desde)
        self.assertEqual(self.contar("conectado ao WhatsApp Web"), 1)
        self.monitor.driver.conectado = False
        self.monitor._desconectado()
        self.assertEqual(self.notificar.call_count, 2)
        self.assertEqual(self.contar("desconectou"), 2)

    def test_entrar_durante_a_espera_encerra_o_aviso(self):
        self.monitor._desconectado()
        self.monitor.driver.conectado = True
        self.assertTrue(self.monitor._aguardar_login(continua_esperando=True))
        self.assertIsNone(self.monitor.sem_login_desde)


class TestQRCodeAoAbrir(Base):
    def test_o_aviso_manda_clicar_em_iniciar(self):
        self.assertFalse(self.monitor._aguardar_login())
        texto = self.notificar.call_args.args[1]
        self.assertIn("clique em Iniciar", texto)
        self.assertEqual(self.monitor.desistiu_de_abrir, "")  # Não é a internet: o app não reabre o QR Code sozinho de tempos em tempos

    def test_pagina_que_nao_carregou_nao_avisa_do_qr(self):
        self.monitor.driver.find_elements = lambda por, seletor: []
        self.assertFalse(self.monitor._aguardar_login())
        self.notificar.assert_not_called()
        self.assertIn("não carregou", self.monitor.desistiu_de_abrir)


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestComAPaginaFalsa(unittest.TestCase):
    def test_o_monitor_de_verdade_avisa_uma_vez(self):
        ambiente, perfil = AmbienteDeTeste(), tempfile.mkdtemp(prefix="wpp_teste_")  # Nunca usa o perfil real do WhatsApp
        self.addCleanup(shutil.rmtree, perfil, True)
        self.addCleanup(ambiente.encerrar)
        status, parar, esperas = [], threading.Event(), []
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, parar, intervalo=0.3, ao_mudar_status=status.append,
                                      criar_driver=lambda: wpp.criar_driver(perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + "?cenario=desconectar", fila_envios=queue.Queue())
        original = monitor._aguardar_login
        monitor._aguardar_login = lambda **k: esperas.append(k) or original(**k)
        with mock.patch.object(wpp, "TEMPO_MAX_LOGIN_SEG", 1.5), mock.patch.object(notificacoes, "notificar") as notificar:
            thread = threading.Thread(target=monitor.executar, daemon=True)
            thread.start()
            limite = time.time() + 90
            while time.time() < limite and len(esperas) < 4:  # A abertura e três esperas pelo QR Code
                time.sleep(0.3)
            parar.set()
            thread.join(30)
        self.assertGreaterEqual(len(esperas), 4, status)
        notificar.assert_called_once()
        self.assertEqual(sum("desconectou" in s for s in status), 1, status)


if __name__ == "__main__":
    unittest.main()
