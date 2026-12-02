"""4.25.0: o resumo da manhã no celular e o WhatsApp do app que volta depois de 1 hora fechado, mesmo com você usando o PC."""
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.proximas_acoes as proximas_acoes
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

DE_MANHA, CEDO = datetime(2026, 11, 26, 8, 5), datetime(2026, 11, 26, 7, 30)
_INICIAR_SESSAO = wpp._iniciar_sessao  # O AmbienteDeTeste troca por uma lista durante os testes; aqui fica a de verdade


class TestResumoDaManha(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(resumo_da_manha=True, resumo_da_manha_hora=8)
        aviso = mock.patch.object(proximas_acoes.notificacoes, "notificar", return_value=True)
        self.aviso = aviso.start()
        self.addCleanup(aviso.stop)

    def _vaga_esperando(self):
        return cand_db.registrar_vaga_recebida(cargo="Assessor de Marketing", whatsapp="61900004333", decisao=vagas.VIA_WHATSAPP,
                                               motivo="O anúncio pede o currículo pelo WhatsApp (61) 90000-4333.")

    def test_vai_uma_vez_por_dia_a_partir_da_hora(self):
        self._vaga_esperando()
        self.assertFalse(proximas_acoes.talvez_mandar_resumo(CEDO))
        self.assertTrue(proximas_acoes.talvez_mandar_resumo(DE_MANHA))
        self.assertFalse(proximas_acoes.talvez_mandar_resumo(datetime(2026, 11, 26, 15, 0)))  # Já foi hoje
        self.assertTrue(proximas_acoes.talvez_mandar_resumo(datetime(2026, 11, 27, 8, 0)))
        titulo, texto = self.aviso.call_args_list[0].args[:2]
        self.assertEqual(titulo, "☀ O que fazer hoje")
        self.assertIn("Conferir vaga: Assessor de Marketing", texto)

    def test_sem_nada_que_peca_voce_nao_manda(self):
        self.assertFalse(proximas_acoes.talvez_mandar_resumo(DE_MANHA))
        self.aviso.assert_not_called()

    def test_aviso_que_nao_saiu_tenta_de_novo(self):
        self._vaga_esperando()
        self.aviso.return_value = False  # Avisos no limite da hora
        self.assertFalse(proximas_acoes.talvez_mandar_resumo(DE_MANHA))
        self.aviso.return_value = True
        self.assertTrue(proximas_acoes.talvez_mandar_resumo(datetime(2026, 11, 26, 8, 35)))

    def test_desligado_nao_manda(self):
        self._vaga_esperando()
        config_mgr._current_config["resumo_da_manha"] = False
        self.assertFalse(proximas_acoes.talvez_mandar_resumo(DE_MANHA))
        self.aviso.assert_not_called()

    def test_texto_com_o_horario_da_entrevista_e_as_melhores_inscricoes(self):
        acoes = [proximas_acoes._acao("entrevista:1", proximas_acoes.ENTREVISTA, "Grupo Exemplo", "Asa Norte", datetime(2026, 11, 26, 14, 0)),
                 proximas_acoes._acao("vaga:9", proximas_acoes.INSCREVER, "Auxiliar Administrativo", vaga_id=9, link="https://exemplo.gupy.io/vaga/1")]
        texto = proximas_acoes.texto_do_resumo(acoes)
        self.assertIn("• Entrevista: Grupo Exemplo (26/11 14:00) — Asa Norte", texto)
        self.assertIn("• Auxiliar Administrativo — https://exemplo.gupy.io/vaga/1", texto)


class TestWhatsAppVoltaDepoisDeUmaHora(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(nome_grupo_vagas="Rainha")
        def limpar():
            for chave in ("desde", "minimizar"):
                wpp._reabertura.pop(chave, None)
            wpp._reabertura["conversa"] = None
        self.addCleanup(limpar)

    def test_com_voce_usando_o_pc_volta_depois_de_uma_hora_minimizado(self):
        with mock.patch("modules.notificacoes.notificar"), mock.patch.object(wpp, "iniciar_monitoramento_whatsapp_gerenciador_agora") as iniciar:
            wpp._reabrir_depois("Rainha")
            self.assertFalse(wpp.reabrir_se_der(sem_uso=1, ocupada=False))  # Fechada agora: espera você sair ou a hora passar
            wpp._reabertura["desde"] -= (wpp.MINUTOS_FECHADA_PARA_REABRIR + 1) * 60
            self.assertFalse(wpp.reabrir_se_der(sem_uso=1, ocupada=True))  # Jogo em tela cheia: nunca abre na frente
            self.assertTrue(wpp.reabrir_se_der(sem_uso=1, ocupada=False))
        iniciar.assert_called_once_with(silencioso=True)
        self.assertTrue(wpp._reabertura.get("minimizar"))

    def test_a_proxima_sessao_abre_minimizada_uma_vez(self):
        wpp._reabertura["minimizar"] = True
        with mock.patch.object(wpp, "MonitorWhatsApp") as monitor, mock.patch.object(wpp.threading, "Thread"), \
             mock.patch.object(wpp, "_definir_botao_iniciar"):
            _INICIAR_SESSAO("Rainha")
            self.assertTrue(monitor.call_args.kwargs["minimizar"])
            _INICIAR_SESSAO("Rainha")
            self.assertFalse(monitor.call_args.kwargs["minimizar"])  # Só a reabertura com você usando o PC vem minimizada


if __name__ == "__main__":
    unittest.main()
