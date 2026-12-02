"""Revisão de 25/11/2026 (4.24.4): o robô respondeu de novo o que você já tinha respondido no celular.

Às 15:29 de 25/11/2026 a recrutadora escreveu de um número novo; a conversa foi ligada à vaga, o app juntou todas as mensagens dela desde o
currículo (inclusive 'Você teria interesse?', que você já tinha respondido pelo celular) e o robô respondeu sozinho 'Tenho bastante
interesse... vou verificar a minha agenda'. Você apagou a mensagem. Também: o mesmo e-mail de recrutador recebeu sete follow-ups em seis dias,
e o log guardava as conversas pessoais da Rainha."""
import queue
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_robo_respostas import BaseDoRobo
import modules.candidaturas as cand_db
import modules.checklist_envio as checklist
import modules.followup as followup
import modules.robo_respostas as robo
import modules.whatsapp_automation as wpp

NUMERO = "61900001111"


def _horas_atras(horas):
    return (datetime.now() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")


def _meta(horas_atras, quem):
    quando = datetime.now() - timedelta(hours=horas_atras)
    return f"[{quando:%H:%M}, {quando:%d/%m/%Y}] {quem}: "


def _dela(n, horas_atras, texto):
    return {"id": f"false_{NUMERO}@c.us_{n}", "meta": _meta(horas_atras, "Recrutadora"), "texto": texto, "lado": "esquerda"}


def _minha(n, horas_atras, texto):
    return {"id": f"true_{NUMERO}@c.us_{n}", "meta": _meta(horas_atras, "Maria"), "texto": texto, "lado": "direita", "entrega": True}


class TestSoAsMensagensDepoisDaSua(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.cid = cand_db.registrar_candidatura("rh.grupo@gmail.com", vaga="Recepção", empresa="Grupo Exemplo", data=_horas_atras(48))
        self.respostas = []
        self.monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue(),
                                           ao_responder=lambda c, texto, data, message_id: self.respostas.append((c, texto, message_id)))
        self.monitor.driver = mock.Mock()
        self.monitor._abrir_da_lista = lambda titulo: True
        self.monitor._esperar = lambda *a, **k: True
        dormir = mock.patch.object(wpp.time, "sleep")
        dormir.start()
        self.addCleanup(dormir.stop)

    def _ler(self, mensagens):
        self.monitor.driver.execute_script.return_value = mensagens
        conversa = {"titulo": "+55 61 90000-1111", "ultima": mensagens[-1]["texto"], "ultima_minha": False, "nao_lidas": 0}
        return self.monitor._ler_resposta(conversa, dict(cand_db.obter(self.cid), numero_da_conversa=NUMERO))

    def test_o_robo_so_ve_o_que_veio_depois_da_sua_ultima_mensagem(self):
        self.assertTrue(self._ler([_dela(1, 5, "Olá Maria, tudo bem? Você teria interesse na vaga?"), _minha(2, 4.9, "Sim, tenho interesse!"),
                                   _dela(3, 4.8, "Certo, você mora em qual cidade?"), _minha(4, 4.7, "Moro em Ceilândia."),
                                   _dela(5, 1, "Pode vir amanhã às 14h para a entrevista?")]))
        (candidatura, texto, message_id), = self.respostas
        self.assertIn("Você teria interesse", texto)  # Tudo entra no funil (status, entrevista marcada)
        self.assertEqual(candidatura["sem_resposta"], "Pode vir amanhã às 14h para a entrevista?")  # Para o robô, só o que falta responder
        self.assertEqual(message_id, f"whatsapp:false_{NUMERO}@c.us_5")
        self.assertTrue(candidatura["voce_conversou"])
        self.assertTrue(self.monitor.ja_processada(f"resposta:false_{NUMERO}@c.us_1"))  # Não volta na próxima leitura

    def test_voce_respondeu_a_ultima_o_funil_registra_e_o_robo_nao_responde(self):
        self.assertTrue(self._ler([_dela(1, 5, "Você teria interesse na vaga?"), _minha(2, 4.9, "Sim, tenho interesse!"),
                                   _dela(3, 1, "Pode vir amanhã às 14h?"), _minha(4, 0.5, "Posso sim, obrigado!")]))
        (candidatura, texto, _), = self.respostas
        self.assertIn("Pode vir amanhã às 14h?", texto)  # A entrevista marcada continua virando lembrete
        self.assertEqual(candidatura["sem_resposta"], "")
        self.assertTrue(self.monitor.ja_processada(f"resposta:false_{NUMERO}@c.us_3"))

    def test_conversa_sem_mensagem_sua_continua_como_antes(self):
        self.assertTrue(self._ler([_dela(1, 1, "Recebemos seu currículo! Pode me mandar seu telefone?")]))
        (candidatura, texto, _), = self.respostas
        self.assertEqual(texto, "Recebemos seu currículo! Pode me mandar seu telefone?")
        self.assertEqual(candidatura["sem_resposta"], texto)
        self.assertFalse(candidatura["voce_conversou"])


class TestRoboRecebeSoOQueFaltaResponder(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.cid = cand_db.registrar_candidatura(f"whatsapp:{NUMERO}", vaga="Recepção", empresa="Grupo Exemplo", data=_horas_atras(48))

    def _receber(self, sem_resposta, texto, message_id):
        candidatura = dict(cand_db.obter(self.cid), sem_resposta=sem_resposta, voce_conversou=True)
        rodar_agora = lambda target, args, daemon: mock.Mock(start=lambda: target(*args))  # Sem thread: o teste vê a chamada na hora
        with mock.patch("modules.vagas_whatsapp.registrar_resposta_do_recrutador", return_value={"candidatura": cand_db.obter(self.cid)}), \
             mock.patch.object(wpp.threading, "Thread", side_effect=rodar_agora), mock.patch.object(wpp, "_responder_com_o_robo") as robo_:
            wpp._ao_receber_resposta(candidatura, texto, None, message_id)
        return robo_

    def test_tudo_respondido_o_robo_nem_e_chamado(self):
        self._receber("", "Você teria interesse?\nPode vir amanhã?", "whatsapp:1").assert_not_called()

    def test_o_robo_recebe_so_a_mensagem_sem_resposta(self):
        robo_ = self._receber("Pode vir amanhã?", "Você teria interesse?\nPode vir amanhã?", "whatsapp:2")
        candidatura, texto, message_id, _ = robo_.call_args.args
        self.assertEqual((texto, message_id), ("Pode vir amanhã?", "whatsapp:2"))
        self.assertTrue(candidatura["voce_conversou"])


class TestRoboComVoceNaConversa(BaseDoRobo):
    def setUp(self):
        super().setUp()
        self.id = cand_db.registrar_candidatura(f"whatsapp:{NUMERO}", vaga="Recepção", empresa="Grupo Exemplo", data=_horas_atras(4), followup_desativado=True)

    def test_so_prepara_a_resposta_e_espera_voce(self):
        linha = robo.responder_whatsapp(dict(cand_db.obter(self.id), voce_conversou=True), "Oi, Maria! Recebemos o seu currículo.", "whatsapp:3EB0C1")
        self.assertEqual((linha["situacao"], linha["motivo"]), (robo.ESPERANDO, robo.MOTIVO_VOCE_CONVERSOU))
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_sem_voce_na_conversa_ainda_sai_sozinha(self):
        linha = robo.responder_whatsapp(cand_db.obter(self.id), "Oi, Maria! Recebemos o seu currículo.", "whatsapp:3EB0C2")
        self.assertEqual(linha["situacao"], robo.NA_FILA)


def _cand(**campos):
    base = {"id": 1, "status": cand_db.ENVIADO, "criado_em": "2026-11-10 10:00:00", "ultimo_contato_em": None, "followups_enviados": 0,
            "followup_desativado": 0}
    return {**base, **campos}


class TestUmFollowupPorRecrutadorNoIntervalo(unittest.TestCase):
    CANDIDATURAS = [_cand(id=1, destinatario="rh@grupo.com.br", criado_em="2026-11-10 10:00:00"),
                    _cand(id=2, destinatario="rh@grupo.com.br", criado_em="2026-11-11 10:00:00", followups_enviados=1,
                          ultimo_contato_em="2026-11-22 10:44:00"),
                    _cand(id=3, destinatario="rh@outra.com.br", criado_em="2026-11-12 10:00:00")]

    def _ids(self, agora):
        return [c["id"] for c in followup.candidaturas_para_followup(self.CANDIDATURAS, agora, dias=7, maximo=1, idade_maxima=30)]

    def test_o_recrutador_que_recebeu_follow_up_espera_os_dias(self):
        self.assertEqual(self._ids(datetime(2026, 11, 25, 15, 0)), [3])  # rh@grupo.com.br recebeu um há 3 dias
        self.assertEqual(self._ids(datetime(2026, 11, 30, 15, 0)), [1, 3])  # Passou a semana: vai o da outra vaga


class TestConversaPessoalForaDoLog(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.recebidas = []
        self.monitor = wpp.MonitorWhatsApp("Rainha", self.recebidas.append, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue())

    def test_so_a_mensagem_com_cara_de_vaga_aparece_no_log(self):
        with mock.patch.object(wpp, "print_log") as log:
            self.monitor._entregar(wpp.Mensagem("m1", "Vai comer por aí? Almoçou o quê?", datetime.now(), "Rainha", "Rainha"))
            self.monitor._entregar(wpp.Mensagem("m2", "Vaga de Auxiliar Administrativo. Enviar currículo para rh@empresa.com.br", datetime.now(),
                                                "Rainha", "Rainha"))
        linhas = " ".join(str(c) for c in log.call_args_list)
        self.assertNotIn("Almoçou", linhas)
        self.assertIn("[conversa, sem cara de vaga]", linhas)
        self.assertIn("Auxiliar Administrativo", linhas)
        self.assertEqual(len(self.recebidas), 2)  # As duas continuam indo para a leitura: só o log mudou


class TestCargoComCondicoes(unittest.TestCase):
    def test_o_que_vem_depois_do_c_barra_nao_precisa_aparecer(self):
        self.assertTrue(checklist._cita_o_cargo("Atendente Comercial (Home Office) c/ alta comissão e horário flexivel",
                                                "Gostaria de me candidatar à vaga de Atendente Comercial."))
        self.assertFalse(checklist._cita_o_cargo("Atendente Comercial (Home Office) c/ alta comissão", "Tenho interesse na vaga de Motorista."))


if __name__ == "__main__":
    unittest.main()
