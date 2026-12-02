"""Ler as mensagens antigas da conversa principal: o monitor sobe a conversa até a data pedida e analisa, aos poucos, só o que nunca foi analisado."""
import queue
import shutil
import tempfile
import threading
import time
import tkinter
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO, PAGINA_FALSA, REPETIDA

import modules.candidaturas as cand_db
import modules.whatsapp_automation as wpp
import modules.whatsapp_gui as whatsapp_gui

PROCESSADA = "false_556199999999@c.us_HPROCESSADA"


def _sufixo(mensagem):
    return mensagem.id.split("_")[-1]


def _esperar(condicao, segundos):
    limite = time.time() + segundos
    while time.time() < limite and not condicao():
        time.sleep(0.3)


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestLeituraAntigaNaPaginaFalsa(unittest.TestCase):
    """Roda o monitor de verdade (Selenium + Chrome invisível) numa conversa falsa com 19 dias de mensagens."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="wpp_antigas_")  # Nunca usa o perfil real do WhatsApp
        self.addCleanup(shutil.rmtree, self.perfil, ignore_errors=True)
        self.addCleanup(self.ambiente.encerrar)
        for nome, valor in (("ESPERA_HISTORICO_SEG", 0.7), ("SUBIDAS_SEM_NOVIDADE", 3), ("TEMPO_MAX_FOTO_ANTIGA_SEG", 3)):
            trocar = mock.patch.object(wpp, nome, valor)
            trocar.start()
            self.addCleanup(trocar.stop)

    def _rodar(self, historico, dias=16):
        cand_db.marcar_mensagem_whatsapp(PROCESSADA)  # Analisada numa leitura anterior
        recebidas, status, parar = [], [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + f"?historico={historico}", horas_retroativas=48, intervalo=0.5,
                                      ao_mudar_status=status.append, fila_envios=queue.Queue())
        thread = threading.Thread(target=monitor.executar, daemon=True)
        thread.start()
        _esperar(lambda: cand_db.mensagem_whatsapp_processada(REPETIDA), 90)  # As mensagens novas passaram pelo caminho de sempre
        novas = [_sufixo(m) for m in recebidas]
        monitor.leitura_antiga = datetime.now() - timedelta(days=dias)
        _esperar(lambda: any("terminei de analisar" in s for s in status), 120)
        time.sleep(2)  # Mais alguns ciclos: nada pode chegar duas vezes
        parar.set()
        thread.join(30)
        return novas, recebidas[len(novas):], status

    def test_sobe_a_conversa_e_analisa_so_o_que_ficou_para_tras(self):
        novas, antigas, status = self._rodar("sim")
        self.assertEqual(novas, ["LONGA", "NOVA", "IMAGEM"])  # Sozinho, o monitor só olha as últimas 48 horas
        # Da mais antiga para a mais nova, sem a de 19 dias (antes da data pedida), a sua, a já analisada e a repetida
        self.assertEqual([_sufixo(m) for m in antigas], [f"H{n:02d}" for n in range(1, 11)] + ["HLONGA", "HFOTO", "H11", "ANTIGA"])
        longa = next(m for m in antigas if _sufixo(m) == "HLONGA")
        self.assertIn("recepcao@clinica.com.br", longa.texto)  # Só aparece depois do "Ler mais"
        foto = next(m for m in antigas if _sufixo(m) == "HFOTO")
        self.assertTrue(foto.imagem_b64 and foto.mime_type == "image/png")  # A foto baixou quando o app rolou até ela
        self.assertEqual(foto.data, longa.data)  # Foto sem legenda: vale a data da mensagem anterior
        self.assertTrue(all(m.principal and m.conversa == "Rainha" for m in antigas))
        self.assertTrue(any("5 já tinham sido analisadas" in s for s in status), status)

    def test_com_a_pagina_curta_a_leitura_antiga_junta_tudo(self):  # O WhatsApp Web tira da página as mensagens de baixo ao subir
        novas, antigas, status = self._rodar("sim&janela=8")
        self.assertEqual(novas, ["LONGA", "NOVA", "IMAGEM"])
        self.assertEqual([_sufixo(m) for m in antigas], [f"H{n:02d}" for n in range(1, 11)] + ["HLONGA", "HFOTO", "H11", "ANTIGA"])
        self.assertIn("recepcao@clinica.com.br", next(m for m in antigas if _sufixo(m) == "HLONGA").texto)
        self.assertTrue(next(m for m in antigas if _sufixo(m) == "HFOTO").imagem_b64)

    def test_leva_maior_que_a_pagina_chega_inteira(self):  # Em 03/11/2026, de umas 30 vagas encaminhadas de uma vez, o monitor leu 5
        recebidas, parar = [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + "?janela=8&rajada=20", horas_retroativas=48, intervalo=0.5, fila_envios=queue.Queue())
        thread = threading.Thread(target=monitor.executar, daemon=True)
        thread.start()
        _esperar(lambda: cand_db.mensagem_whatsapp_processada(REPETIDA), 90)
        time.sleep(2)
        parar.set()
        thread.join(30)
        self.assertEqual([_sufixo(m) for m in recebidas], ["LONGA"] + [f"R{n:02d}" for n in range(1, 21)] + ["NOVA", "IMAGEM"])

    def test_foto_que_nao_baixa_fica_para_uma_proxima_leitura(self):
        _, antigas, status = self._rodar("foto_presa")
        self.assertNotIn("HFOTO", [_sufixo(m) for m in antigas])
        self.assertFalse(cand_db.mensagem_whatsapp_processada("false_556199999999@c.us_HFOTO"))  # Não foi dada como analisada
        self.assertTrue(any("1 foto(s) não carregaram" in s for s in status), status)


class TestDataDaLeitura(unittest.TestCase):
    HOJE = datetime(2026, 11, 3, 10, 0)

    def test_com_e_sem_o_ano(self):
        ler = whatsapp_gui.data_da_leitura_antiga
        self.assertEqual(ler("18/10/2026", self.HOJE), datetime(2026, 10, 18))
        self.assertEqual(ler("18/10", self.HOJE), datetime(2026, 10, 18))
        self.assertEqual(ler(" 5/1/26 ", self.HOJE), datetime(2026, 1, 5))
        self.assertEqual(ler("20/12", self.HOJE), datetime(2025, 12, 20))  # Sem o ano e ainda não chegou: é do ano passado

    def test_data_que_nao_serve(self):
        ler = whatsapp_gui.data_da_leitura_antiga
        for texto in ("20/12/2026", "31/02/2026", "ontem", ""):
            self.assertIsNone(ler(texto, self.HOJE), texto)


class TestPedidoDaTela(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_sem_monitoramento_o_pedido_nao_vai(self):
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=False):
            self.assertFalse(wpp.ler_mensagens_antigas(datetime(2026, 10, 18)))

    def test_o_pedido_chega_no_monitor_da_conversa(self):
        monitor = SimpleNamespace(nome_conversa="Rainha", leitura_antiga=None)
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=True), mock.patch.object(wpp, "_monitor_atual", monitor):
            self.assertTrue(wpp.ler_mensagens_antigas(datetime(2026, 10, 18)))
        self.assertEqual(monitor.leitura_antiga, datetime(2026, 10, 18))

    def test_sessao_so_de_envios_nao_tem_conversa_para_ler(self):
        monitor = SimpleNamespace(nome_conversa="", leitura_antiga=None)
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=True), mock.patch.object(wpp, "_monitor_atual", monitor):
            self.assertFalse(wpp.ler_mensagens_antigas(datetime(2026, 10, 18)))


class TestJanelaDaLeitura(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def _ler(self, texto, aceito=True):
        with mock.patch.object(wpp, "ler_mensagens_antigas", return_value=aceito) as pedir, mock.patch.object(whatsapp_gui.tema, "mostrar_toast"):
            janela = whatsapp_gui.perguntar_leitura_antiga(self.root)
            janela["data"].set(texto)
            janela["ler"]()
        return janela, pedir

    def test_vem_preenchida_com_trinta_dias_atras(self):
        janela = whatsapp_gui.perguntar_leitura_antiga(self.root)
        self.assertEqual(janela["data"].get(), (datetime.now() - timedelta(days=whatsapp_gui.DIAS_DA_LEITURA_ANTIGA)).strftime("%d/%m/%Y"))

    def test_data_que_nao_passou_avisa(self):
        janela, pedir = self._ler("amanhã")
        self.assertIn("data que já passou", janela["aviso"].cget("text"))
        pedir.assert_not_called()

    def test_sem_monitoramento_avisa(self):
        janela, _ = self._ler("18/10/2026", aceito=False)
        self.assertIn("Inicie o monitoramento", janela["aviso"].cget("text"))

    def test_o_pedido_vai_com_a_data(self):
        _, pedir = self._ler("18/10/2026")
        pedir.assert_called_once_with(datetime(2026, 10, 18))


if __name__ == "__main__":
    unittest.main()
