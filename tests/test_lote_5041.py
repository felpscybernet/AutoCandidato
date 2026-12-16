"""Lote 3 da 5.0.41: fotos presas na hora (opção) e o limite de envios do WhatsApp que se ajusta sozinho. Só páginas e relógios falsos."""
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_fotos_presas import _foto

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

AGORA = datetime(2026, 12, 16, 10, 0)


class TestFotosPresasNaHora(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.monitor = wpp.MonitorWhatsApp("Rainha", [].append, threading.Event(), criar_driver=mock.MagicMock())
        self.monitor._primeira_leitura = False
        self.monitor.driver = mock.MagicMock()
        mock.patch.object(wpp, "print_log").start()
        self.dormir = mock.patch.object(wpp.time, "sleep").start()
        self.addCleanup(mock.patch.stopall)

    def _ler(self):
        self.monitor._entregar_novas([_foto("F1")], "Rainha", principal=True)

    def _ativacoes(self):
        return [c.args[1]["enabled"] for c in self.monitor.driver.execute_cdp_cmd.call_args_list if c.args[0] == "Emulation.setFocusEmulationEnabled"]

    def test_desligada_por_padrao_a_pagina_nao_e_ativada(self):
        self.assertFalse(config_mgr.get_config()["whatsapp_carregar_fotos_presas"])
        self._ler()
        self.assertEqual(self._ativacoes(), [])

    def test_ligada_ativa_a_pagina_por_instantes_e_desliga(self):
        config_mgr._current_config["whatsapp_carregar_fotos_presas"] = True
        self._ler()
        self.assertEqual(self._ativacoes(), [True, False])
        self.dormir.assert_called_once_with(wpp.SEGUNDOS_PARA_A_FOTO_BAIXAR)
        self.assertEqual(self.monitor.recebidas if hasattr(self.monitor, "recebidas") else [], [])  # A foto ainda espera: não foi marcada sem ela

    def test_a_mesma_foto_so_ativa_a_pagina_uma_vez_a_cada_10_minutos(self):
        config_mgr._current_config["whatsapp_carregar_fotos_presas"] = True
        agora = [1000.0]
        with mock.patch.object(wpp.time, "monotonic", side_effect=lambda: agora[0]):
            self._ler()
            self._ler()
            self.assertEqual(self._ativacoes(), [True, False])
            agora[0] += wpp.MINUTOS_ENTRE_ATIVACOES * 60
            self._ler()
        self.assertEqual(self._ativacoes(), [True, False, True, False])

    def test_a_pagina_volta_ao_normal_mesmo_se_der_erro(self):
        config_mgr._current_config["whatsapp_carregar_fotos_presas"] = True
        self.dormir.side_effect = RuntimeError("fechou")
        with self.assertRaises(RuntimeError):
            self.monitor._carregar_a_foto_agora("m1")
        self.assertEqual(self._ativacoes(), [True, False])


class TestLimiteQueSeAjusta(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(limite_envios_whatsapp_hora=8, limite_envios_whatsapp_dia=20, whatsapp_limite_adaptativo=True)
        mock.patch.object(seguranca, "print_log").start()
        self.addCleanup(mock.patch.stopall)

    def test_sem_sinais_o_limite_e_o_que_voce_configurou(self):
        self.assertEqual(seguranca.fator_do_limite(AGORA), 1.0)
        self.assertEqual(seguranca._limites(config_mgr.get_config(), AGORA), (8, 20))

    def test_cada_sinal_ruim_baixa_o_limite_e_ele_volta_devagar(self):
        seguranca.registrar_sinal_ruim("mensagem não entregue", AGORA)
        self.assertAlmostEqual(seguranca.fator_do_limite(AGORA), 0.75)
        self.assertEqual(seguranca._limites(config_mgr.get_config(), AGORA), (6, 15))
        seguranca.registrar_sinal_ruim("mensagem não entregue", AGORA)
        self.assertAlmostEqual(seguranca.fator_do_limite(AGORA), 0.5625, places=3)
        self.assertAlmostEqual(seguranca.fator_do_limite(AGORA + timedelta(days=2)), 0.7625, places=3)  # 10 pontos por dia
        self.assertEqual(seguranca.fator_do_limite(AGORA + timedelta(days=10)), 1.0)  # Nunca passa do configurado

    def test_o_limite_nunca_cai_abaixo_de_um_quarto(self):
        for _ in range(20):
            seguranca.registrar_sinal_ruim("falhou", AGORA)
        self.assertEqual(seguranca.fator_do_limite(AGORA), seguranca.FATOR_MINIMO)
        self.assertEqual(seguranca._limites(config_mgr.get_config(), AGORA), (2, 5))
        config_mgr._current_config.update(limite_envios_whatsapp_hora=1, limite_envios_whatsapp_dia=1)
        self.assertEqual(seguranca._limites(config_mgr.get_config(), AGORA), (1, 1))  # Pelo menos 1, nunca mais do que o configurado

    def test_envio_que_falha_conta_como_sinal(self):
        seguranca.registrar_resultado(False, conta=True, detalhe="a mensagem ficou no relógio")
        self.assertLess(seguranca.fator_do_limite(), 1.0)
        antes = seguranca.fator_do_limite()
        seguranca.registrar_resultado(False, conta=False, detalhe="número sem WhatsApp")  # Não é culpa da conta
        self.assertAlmostEqual(seguranca.fator_do_limite(), antes, places=3)

    def test_muitos_envios_seguidos_sem_nenhuma_resposta(self):
        for n in range(seguranca.ENVIOS_SEM_RESPOSTA):
            cid = cand_db.registrar_candidatura(f"{cand_db.PREFIXO_WHATSAPP}6190000{n:04d}", vaga="TI", empresa=f"Empresa {n}")
            self.assertTrue(cid)
        depois = datetime.now() + timedelta(days=2)
        self.assertEqual(seguranca.fator_do_limite(depois), 0.5)
        with cand_db._conexao(escrita=True) as con:
            con.execute("UPDATE candidaturas SET resposta_em = '2026-12-16 10:00:00' WHERE id = (SELECT MAX(id) FROM candidaturas)")
        self.assertEqual(seguranca.fator_do_limite(depois), 1.0)  # Alguém respondeu: o limite volta

    def test_com_a_opcao_desligada_o_limite_nao_muda(self):
        seguranca.registrar_sinal_ruim("falhou", AGORA)
        config_mgr._current_config["whatsapp_limite_adaptativo"] = False
        self.assertEqual(seguranca._limites(config_mgr.get_config(), AGORA), (8, 20))

    def test_a_faixa_da_pagina_diz_que_o_limite_foi_ajustado(self):
        seguranca.registrar_sinal_ruim("falhou")
        texto, _ = seguranca.resumo()
        self.assertIn("ajustado para 75%", texto)


if __name__ == "__main__":
    unittest.main()
