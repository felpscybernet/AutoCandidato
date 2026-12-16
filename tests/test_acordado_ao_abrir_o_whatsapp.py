"""5.0.31: em 10/12/2026 o PC entrou em suspensão 12 segundos depois de 'abrindo o Chrome...' (o Windows Update tinha reiniciado o PC
com ninguém usando), porque o pedido para ficar acordado só vinha com o Chrome já aberto. O WhatsApp só abriu 1 hora depois."""
import threading
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.whatsapp_automation as wpp


class TestAcordadoDesdeAAbertura(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.ordem = []
        p = mock.patch.object(wpp, "_manter_pc_acordado", side_effect=lambda ligar: self.ordem.append("acordado" if ligar else "pode dormir"))
        p.start()
        self.addCleanup(p.stop)

    def _monitor(self, criar_driver):
        return wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=criar_driver)

    def test_acordado_antes_de_abrir_o_chrome(self):
        def criar():
            self.ordem.append("abre o Chrome")
            raise RuntimeError("unknown error: cannot find Chrome binary")  # O Chrome nem está instalado: o monitor desiste na hora
        self._monitor(criar).executar()
        self.assertEqual(self.ordem, ["acordado", "abre o Chrome", "pode dormir"])

    def test_acordado_durante_as_novas_tentativas(self):
        monitor = self._monitor(None)
        tentativas = []

        def criar():
            tentativas.append(1)
            self.ordem.append("abre o Chrome")
            if len(tentativas) == 2:
                monitor.parar.set()  # Você clicou em Parar durante as tentativas
            raise RuntimeError("session not created: Chrome failed to start: crashed")
        monitor.criar_driver = criar
        with mock.patch.object(wpp, "vale_tentar_abrir_de_novo", return_value=True), mock.patch.object(wpp, "perfil_preso", return_value=False), \
                mock.patch.object(monitor.parar, "wait", return_value=False):
            monitor.executar()
        self.assertEqual(self.ordem, ["acordado", "abre o Chrome", "abre o Chrome", "pode dormir"])

    def test_com_o_chrome_aberto_fica_um_pedido_so(self):
        driver = mock.Mock()
        monitor = self._monitor(lambda: driver)
        with mock.patch.object(monitor, "_abrir_a_pagina", return_value=False):  # Você parou enquanto a página carregava
            monitor.executar()
        self.assertEqual(self.ordem, ["acordado", "pode dormir"])
        driver.quit.assert_called_once()


if __name__ == "__main__":
    unittest.main()
