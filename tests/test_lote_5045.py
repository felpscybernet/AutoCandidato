"""Lote 5.0.45: Pausa geral (/parar no Telegram). Tudo com banco temporário, SMTP e Telegram falsos."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_telegram_bot import BaseDoTelegram

import modules.automacoes as automacoes
import modules.email_manager as email_mgr
import modules.motor as motor
import modules.pausa_geral as pausa_geral
import modules.telegram_bot as telegram
import modules.whatsapp_seguranca as seguranca


class TestPausaGeral(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        mock.patch.object(pausa_geral, "print_log").start()
        mock.patch.object(seguranca, "print_log").start()
        mock.patch.object(seguranca.notificacoes, "notificar").start()
        self.addCleanup(mock.patch.stopall)

    def test_parar_e_retomar(self):
        self.assertFalse(pausa_geral.ativa())
        fim = pausa_geral.parar(6)
        self.assertTrue(pausa_geral.ativa())
        self.assertAlmostEqual((fim - datetime.now()).total_seconds() / 3600, 6, delta=0.1)
        self.assertIsNotNone(seguranca.pausa_ativa())  # O WhatsApp para junto
        pausa_geral.retomar()
        self.assertFalse(pausa_geral.ativa())
        self.assertIsNone(seguranca.pausa_ativa())

    def test_acaba_sozinha(self):
        pausa_geral.parar(1)
        self.assertFalse(pausa_geral.ativa(datetime.now() + timedelta(hours=1, minutes=1)))

    def test_limites_das_horas(self):
        self.assertAlmostEqual((pausa_geral.parar(0) - datetime.now()).total_seconds() / 3600, 1, delta=0.1)
        self.assertLessEqual((pausa_geral.parar(10 ** 6) - datetime.now()).total_seconds() / 3600, pausa_geral.HORAS_MAXIMAS + 0.1)

    def test_email_de_candidatura_nao_sai(self):
        pausa_geral.parar(2)
        with mock.patch.object(email_mgr, "enviar_mensagem") as enviar:
            ok, detalhe = email_mgr.enviar_email_core("rh@exemplo.com", "Vaga", "Olá, segue o currículo.", "m", {"email_usuario": "eu@exemplo.com"})
        self.assertFalse(ok)
        self.assertIn("Pausa geral", detalhe)
        enviar.assert_not_called()

    def test_ciclo_de_verificacao_nao_roda(self):
        pausa_geral.parar(2)
        with mock.patch.object(automacoes, "print_log"), mock.patch.object(automacoes.cand_db, "backup_do_dia") as backup:
            automacoes._executar(manual=False)
        backup.assert_not_called()

    def test_o_estado_do_icone_mostra_a_pausa(self):
        pausa_geral.parar(2)
        self.assertTrue(motor.linhas()[0].startswith("⛔ Pausa geral"))


class TestComandosDoTelegram(BaseDoTelegram):
    def test_parar_e_retomar_pelo_celular(self):
        self.falso.escrever("/parar 5")
        self.rodada()
        self.assertTrue(pausa_geral.ativa())
        self.assertIn("PAUSA GERAL", self.falso.mandadas[-1]["text"])
        self.assertIn("/parar", telegram.AJUDA)
        self.falso.escrever("/retomar")
        self.rodada()
        self.assertFalse(pausa_geral.ativa())
        self.assertTrue(self.falso.mandadas[-1]["text"].startswith("▶️ Tudo retomado"))

    def test_de_outra_conversa_nao_para_nada(self):
        self.falso.escrever("/parar", chat="999")
        self.rodada()
        self.assertFalse(pausa_geral.ativa())


if __name__ == "__main__":
    unittest.main()
