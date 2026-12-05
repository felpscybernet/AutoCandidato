"""Foto de vaga da conversa principal que demora a baixar (5.0.3): nunca é marcada como analisada sem a foto.

No log de 26/11/2026, 5 fotos da Rainha das 19:27 só foram lidas às 07:37 do dia seguinte (a janela do WhatsApp fica minimizada), e o código
marcava como analisada, sem a foto, a mensagem cuja foto não baixava em 3 ciclos: a vaga se perdia."""
import threading
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.whatsapp_automation as wpp


def _foto(identificador, carregando=True):
    """Foto sem legenda (sem data própria), como chega do WhatsApp Web: borrada enquanto baixa."""
    return {"id": f"false_556190000111@c.us_{identificador}", "meta": "", "texto": "", "entrega": False, "lado": "esquerda", "audio": False,
            "imagem": "" if carregando else "blob:https://web.whatsapp.com/foto", "imagem_carregando": carregando, "ler_mais": False,
            "enviada_por_mim": False}


class TestFotoPresa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.recebidas = []
        self.monitor = wpp.MonitorWhatsApp("Rainha", self.recebidas.append, threading.Event(), criar_driver=mock.MagicMock())
        self.monitor._primeira_leitura = False
        self.log = mock.patch.object(wpp, "print_log").start()
        self.addCleanup(mock.patch.stopall)

    def _ler(self, *mensagens, conversa="Rainha", principal=True):
        self.monitor._entregar_novas(list(mensagens), conversa, principal=principal)

    def _no_log(self, trecho):
        return [c.args[0] for c in self.log.call_args_list if trecho in c.args[0]]

    def test_foto_presa_na_conversa_principal_nunca_e_marcada_sem_a_foto(self):
        for _ in range(10):
            self._ler(_foto("F1"))
        self.assertEqual(self.recebidas, [])
        self.assertFalse(cand_db.mensagem_whatsapp_processada(_foto("F1")["id"]))

    def test_quando_a_foto_baixa_a_vaga_e_lida(self):
        for _ in range(5):
            self._ler(_foto("F1"))
        with mock.patch.object(self.monitor, "_baixar_imagem", return_value=("QUJD", "image/jpeg")):
            self._ler(_foto("F1", carregando=False))
        recebida, = self.recebidas
        self.assertEqual(recebida.imagem_b64, "QUJD")
        self.assertTrue(cand_db.mensagem_whatsapp_processada(_foto("F1")["id"]))

    def test_foto_presa_por_15_minutos_vai_para_o_log_uma_vez_e_depois_diz_quando_baixou(self):
        agora = [1000.0]
        with mock.patch.object(wpp.time, "monotonic", side_effect=lambda: agora[0]), \
                mock.patch.object(self.monitor, "_baixar_imagem", return_value=("QUJD", "image/jpeg")):
            self._ler(_foto("F1"))
            agora[0] += wpp.MINUTOS_FOTO_PRESA * 60
            self._ler(_foto("F1"))
            self._ler(_foto("F1"))
            agora[0] += 25 * 60
            self._ler(_foto("F1", carregando=False))
        presa, = self._no_log("diagnóstico da foto")
        self.assertIn("não foi marcada como lida", presa)
        baixou, = self._no_log("baixou depois de")
        self.assertIn("40 minutos", baixou)

    def test_foto_presa_no_topo_nao_faz_subir_a_conversa_toda_vez(self):
        for _ in range(4):
            self._ler(_foto("F1"))
        self.assertTrue(self.monitor._conhecida(_foto("F1"), datetime.now()))

    def test_noutra_conversa_continua_seguindo_depois_de_3_ciclos(self):
        for _ in range(4):
            self._ler(_foto("F2"), conversa="Grupo de Vagas", principal=False)
        self.assertEqual(self.recebidas, [])  # Sem foto e sem texto de vaga: fica de fora, como antes
        self.assertIn(_foto("F2")["id"], self.monitor._vistas)


if __name__ == "__main__":
    unittest.main()
