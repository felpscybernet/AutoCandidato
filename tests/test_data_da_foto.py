"""5.0.19: a data da foto sem legenda no WhatsApp. A foto sem legenda não traz a data: o dia vem do separador da conversa ('HOJE', 'ONTEM',
'QUARTA-FEIRA', '04/12/2026') e a hora, da bolha. Até a 5.0.18 ela ficava com a data da mensagem de texto de cima e, passando de 48 horas,
era pulada como antiga. Os testes usam a imitação do WhatsApp Web (tests/fixtures/whatsapp_falso.html), nunca o WhatsApp de verdade."""
import queue
import shutil
import tempfile
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from apoio import AmbienteDeTeste

import modules.bandeja as bandeja
import modules.notificacoes as notificacoes
import modules.whatsapp_automation as wpp

PAGINA_FALSA = Path(__file__).parent / "fixtures" / "whatsapp_falso.html"
SABADO = date(2026, 12, 5)


class TestDiaDoSeparador(unittest.TestCase):
    def test_hoje_ontem_e_datas(self):
        self.assertEqual(wpp._dia_do_separador("HOJE", SABADO), SABADO)
        self.assertEqual(wpp._dia_do_separador("Ontem", SABADO), date(2026, 12, 4))
        self.assertEqual(wpp._dia_do_separador("04/12/2026", SABADO), date(2026, 12, 4))
        self.assertEqual(wpp._dia_do_separador("4/12/26", SABADO), date(2026, 12, 4))
        self.assertEqual(wpp._dia_do_separador("YESTERDAY", SABADO), date(2026, 12, 4))  # WhatsApp em inglês

    def test_dia_da_semana_e_o_mais_recente_antes_de_hoje(self):
        self.assertEqual(wpp._dia_do_separador("TERÇA-FEIRA", SABADO), date(2026, 12, 1))
        self.assertEqual(wpp._dia_do_separador("domingo", SABADO), date(2026, 11, 29))
        self.assertEqual(wpp._dia_do_separador("SÁBADO", SABADO), date(2026, 11, 28))  # O sábado de hoje seria 'HOJE'
        self.assertEqual(wpp._dia_do_separador("Wednesday", SABADO), date(2026, 12, 2))

    def test_o_que_nao_e_separador(self):
        for texto in ("Rainha", "", None, "31/02/2026", "Bom dia", "12:03"):
            self.assertIsNone(wpp._dia_do_separador(texto, SABADO), texto)


class TestDataSemMeta(unittest.TestCase):
    AGORA = datetime(2026, 12, 5, 15, 0)
    DE_CIMA = datetime(2026, 12, 4, 8, 59)  # O texto de cima das 4 fotos de 05/12/2026

    def test_o_caso_de_05_12(self):  # A foto de hoje às 09:30, abaixo do separador 'HOJE' e de um texto de ontem às 08:59
        self.assertEqual(wpp._data_sem_meta({"dia": "HOJE", "hora": "09:30"}, self.DE_CIMA, self.AGORA), datetime(2026, 12, 5, 9, 30))

    def test_sem_a_hora_vale_o_comeco_do_dia(self):
        self.assertEqual(wpp._data_sem_meta({"dia": "HOJE", "hora": ""}, self.DE_CIMA, self.AGORA), datetime(2026, 12, 5))
        self.assertEqual(wpp._data_sem_meta({"dia": "HOJE", "hora": "16:00"}, self.DE_CIMA, self.AGORA), datetime(2026, 12, 5))  # Hora que não chegou
        self.assertEqual(wpp._data_sem_meta({"dia": "HOJE", "hora": "16:00"}, None, self.AGORA), datetime(2026, 12, 5))  # Nem mensagem de cima

    def test_sem_o_separador_vale_a_hora_da_bolha(self):  # 02/12/2026: fotos das 12:03 abaixo do texto das 19:48 da véspera
        self.assertEqual(wpp._data_sem_meta({"dia": "", "hora": "12:03"}, datetime(2026, 12, 1, 19, 48), datetime(2026, 12, 2, 12, 10)),
                         datetime(2026, 12, 2, 12, 3))

    def test_separador_que_volta_no_tempo_nao_vale(self):  # As mensagens estão em ordem: um separador mais velho que a de cima está errado
        self.assertIsNone(wpp._data_sem_meta({"dia": "ONTEM", "hora": ""}, datetime(2026, 12, 5, 10, 0), self.AGORA))
        self.assertIsNone(wpp._data_sem_meta({"dia": "HOJE", "hora": "09:00"}, datetime(2026, 12, 5, 10, 0), self.AGORA))

    def test_sem_nada_fica_a_data_de_cima(self):
        self.assertIsNone(wpp._data_sem_meta({}, self.DE_CIMA, self.AGORA))
        self.assertIsNone(wpp._data_sem_meta({"dia": "", "hora": "09:30"}, None, self.AGORA))  # Sem separador nem mensagem de cima


class TestFotoSemLegendaNaPagina(unittest.TestCase):
    """O monitor de verdade (Chrome invisível) na imitação do WhatsApp Web: a foto de 1 hora atrás vem abaixo de um texto de 60 horas atrás."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.perfil = tempfile.mkdtemp(prefix="wpp_foto_")
        self.addCleanup(shutil.rmtree, self.perfil, True)
        for p in (mock.patch.object(bandeja, "avisar", return_value=True), mock.patch.object(notificacoes, "notificar")):
            p.start()
            self.addCleanup(p.stop)

    def test_a_foto_de_hoje_nao_herda_a_data_antiga(self):
        recebidas, parar = [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + "?foto_sem_data=sim", horas_retroativas=48, intervalo=0.5,
                                      fila_envios=queue.Queue())
        antes = datetime.now() - timedelta(hours=1)
        with mock.patch.object(wpp, "print_log") as log:
            thread = threading.Thread(target=monitor.executar, daemon=True)
            thread.start()
            limite = time.time() + 120
            while time.time() < limite and not any(m.id.endswith("FOTOHOJE") for m in recebidas):
                time.sleep(0.3)
            time.sleep(1.5)  # Mais alguns ciclos: nada pode chegar duas vezes
            parar.set()
            thread.join(30)
        depois = datetime.now() - timedelta(hours=1)
        fotos = [m for m in recebidas if m.id.endswith("FOTOHOJE")]
        self.assertEqual(len(fotos), 1, [m.id for m in recebidas])  # Até a 5.0.18: a data de 60 horas atrás, e a foto era pulada
        self.assertTrue(fotos[0].imagem_b64)
        self.assertIn(fotos[0].data.strftime("%d/%m %H:%M"), {antes.strftime("%d/%m %H:%M"), depois.strftime("%d/%m %H:%M")})
        self.assertFalse([m for m in recebidas if m.id.endswith("TEXTO60")])  # O texto de 60 horas atrás continua antigo demais
        registrado = " ".join(str(c.args[0]) for c in log.call_args_list)
        self.assertIn("WhatsApp (diagnóstico da data da foto)", registrado)
        self.assertEqual(registrado.count("diagnóstico da data da foto"), 1)  # Uma vez por abertura


if __name__ == "__main__":
    unittest.main()
