"""Convite de entrevista em duas mensagens, e entrevista que já passou travando a nova (5.0.11). Em 03/12/2026 a Policlínica escreveu
pelo WhatsApp 'Amanhã você pode vir aqui na Policlinica para conversar com o nosso responsável da TI?' e, dois minutos depois, 'Pode vir as
8h?': cada mensagem tinha só o dia ou só a hora, e a entrevista não entrou na agenda. E a entrevista 'A confirmar' de 26/11 da mesma
candidatura, que já tinha passado, também impedia a nova."""
import unittest
from datetime import datetime, time, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.entrevistas as entrevistas
import modules.inbox_monitor as inbox
import modules.vagas_whatsapp as vagas

PRIMEIRA = "Oi Maria tudo bem? Amanhã você pode vir aqui na Policlinica para conversar com o nosso responsável da TI?"
SEGUNDA = "Pode vir as 8h?"


class TestEntrevistaEmDuasMensagens(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.id = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Recepção", empresa="Policlínica", followup_desativado=True,
                                                data=(datetime.now() - timedelta(days=8)).strftime("%Y-%m-%d %H:%M:%S"))
        self.agora = datetime.now().replace(hour=15, minute=28, second=0, microsecond=0)
        self.amanha_as_8 = datetime.combine(self.agora.date() + timedelta(days=1), time(8, 0))

    def _marcadas(self):
        return [e["data_hora"] for e in cand_db.entrevistas_da_candidatura(self.id)]

    def test_o_convite_de_03_12(self):
        self.assertIsNone(entrevistas.sugerir_entrevista(self.id, PRIMEIRA, self.agora))
        entrevista = entrevistas.sugerir_entrevista(self.id, SEGUNDA, self.agora + timedelta(minutes=2))
        self.assertEqual(entrevista["data_hora"], self.amanha_as_8)
        self.assertEqual(self._marcadas(), [self.amanha_as_8.strftime("%Y-%m-%d %H:%M")])

    def test_a_hora_antes_do_dia(self):
        self.assertIsNone(entrevistas.sugerir_entrevista(self.id, "A conversa é às 14h, tudo bem?", self.agora))
        entrevista = entrevistas.sugerir_entrevista(self.id, "Pode ser amanhã?", self.agora + timedelta(minutes=5))
        self.assertEqual(entrevista["data_hora"], self.amanha_as_8.replace(hour=14))

    def test_muito_tempo_depois_nao_junta(self):
        self.assertIsNone(entrevistas.sugerir_entrevista(self.id, PRIMEIRA, self.agora))
        depois = self.agora + timedelta(hours=entrevistas.HORAS_PARA_JUNTAR, minutes=1)
        self.assertIsNone(entrevistas.sugerir_entrevista(self.id, SEGUNDA, depois))
        self.assertEqual(self._marcadas(), [])

    def test_a_parte_de_outra_candidatura_nao_junta(self):
        outra = cand_db.registrar_candidatura("whatsapp:61900001111", vaga="Caixa", empresa="Mercado")
        self.assertIsNone(entrevistas.sugerir_entrevista(outra, PRIMEIRA, self.agora))
        self.assertIsNone(entrevistas.sugerir_entrevista(self.id, SEGUNDA, self.agora + timedelta(minutes=2)))

    def test_entrevista_que_ja_passou_nao_trava_a_nova(self):
        cand_db.agendar_entrevista(self.id, self.agora - timedelta(days=7), observacoes="A de 26/11", status=cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertIsNotNone(entrevistas.sugerir_entrevista(self.id, "Pode vir amanhã às 8h?", self.agora))
        self.assertEqual(self._marcadas(), [self.amanha_as_8.strftime("%Y-%m-%d %H:%M")])  # A sugestão que passou vira a nova (5.0.12)

    def test_entrevista_marcada_que_passou_fica_no_historico(self):
        cand_db.agendar_entrevista(self.id, self.agora - timedelta(days=7), status=cand_db.ENTREVISTA_AGENDADA)
        entrevistas.sugerir_entrevista(self.id, "Pode vir amanhã às 8h?", self.agora)
        self.assertEqual(len(self._marcadas()), 2)

    def test_entrevista_marcada_para_depois_ainda_trava(self):
        cand_db.agendar_entrevista(self.id, self.agora + timedelta(days=2), status=cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertIsNone(entrevistas.sugerir_entrevista(self.id, "Pode vir amanhã às 8h?", self.agora))

    def test_pelo_whatsapp(self):
        with mock.patch.object(inbox, "classificar_resposta", return_value=(cand_db.ENTREVISTA, "Convite para conversar.")):
            vagas.registrar_resposta_do_recrutador(cand_db.obter(self.id), PRIMEIRA, self.agora, "whatsapp:3EB0P1")
            novidade = vagas.registrar_resposta_do_recrutador(cand_db.obter(self.id), SEGUNDA, self.agora + timedelta(minutes=2),
                                                              "whatsapp:3EB0P2")
        self.assertEqual(novidade["entrevista"]["data_hora"], self.amanha_as_8)


if __name__ == "__main__":
    unittest.main()
