"""A janela de entrevista com uma entrevista que já passou (5.0.12). Em 03/12/2026 a Policlínica marcou uma conversa para 04/12 às 8h, mas
a candidatura tinha uma 'A confirmar' de 26/11 às 14h: a janela abriu com 26/11 e 14:00 preenchidos, o aviso 'confira e salve para
confirmar' e o botão 'Confirmar com o recrutador', e a nova não foi salva."""
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui


class TestJanelaDaEntrevistaQuePassou(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        for p in (mock.patch.dict(cand_gui._refs, {"root": self.root}), mock.patch.object(cand_gui.tema, "mostrar_toast"),
                  mock.patch.object(cand_gui, "messagebox")):
            p.start()
            self.addCleanup(p.stop)
        self.id = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Suporte de TI", empresa="Saúde", followup_desativado=True)
        self.passou = (datetime.now() - timedelta(days=8)).replace(hour=14, minute=0, second=0, microsecond=0)
        self.amanha_as_8 = (datetime.now() + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)

    def _salvar_amanha_as_8(self, janela):
        janela["campos"]["data"].set(f"{self.amanha_as_8:%d/%m/%Y}")
        janela["campos"]["hora"].set("08:00")
        self.assertTrue(janela["salvar"]())

    def _entrevistas(self):
        return sorted((e["data_hora"], e["status"]) for e in cand_db.entrevistas_da_candidatura(self.id))

    def test_a_confirmar_que_passou_abre_vazia_e_vira_a_nova(self):
        cand_db.agendar_entrevista(self.id, self.passou, status=cand_db.ENTREVISTA_A_CONFIRMAR)
        janela = cand_gui.abrir_entrevista(self.id, modal=False)
        self.assertEqual((janela["campos"]["data"].get(), janela["campos"]["hora"].get()), ("", ""))
        self.assertIsNone(janela["responder"])  # Nada de 'Confirmar com o recrutador' para uma data que já passou
        self._salvar_amanha_as_8(janela)
        self.assertEqual(self._entrevistas(), [(f"{self.amanha_as_8:%Y-%m-%d %H:%M}", cand_db.ENTREVISTA_AGENDADA)])

    def test_marcada_que_passou_fica_no_historico(self):
        cand_db.agendar_entrevista(self.id, self.passou)
        janela = cand_gui.abrir_entrevista(self.id, modal=False)
        self.assertEqual(janela["campos"]["data"].get(), "")
        self._salvar_amanha_as_8(janela)
        self.assertEqual(self._entrevistas(), [(f"{self.passou:%Y-%m-%d %H:%M}", cand_db.ENTREVISTA_AGENDADA),
                                               (f"{self.amanha_as_8:%Y-%m-%d %H:%M}", cand_db.ENTREVISTA_AGENDADA)])

    def test_ja_fiz_vale_para_a_que_passou(self):
        cand_db.agendar_entrevista(self.id, self.passou, status=cand_db.ENTREVISTA_A_CONFIRMAR)
        cand_gui.abrir_entrevista(self.id, modal=False)["mudar_status"](cand_db.ENTREVISTA_REALIZADA)
        self.assertEqual(self._entrevistas(), [(f"{self.passou:%Y-%m-%d %H:%M}", cand_db.ENTREVISTA_REALIZADA)])

    def test_a_que_vem_continua_preenchida(self):
        cand_db.agendar_entrevista(self.id, self.amanha_as_8, status=cand_db.ENTREVISTA_A_CONFIRMAR)
        janela = cand_gui.abrir_entrevista(self.id, modal=False)
        self.assertEqual((janela["campos"]["data"].get(), janela["campos"]["hora"].get()), (f"{self.amanha_as_8:%d/%m/%Y}", "08:00"))
        self.assertIsNotNone(janela["responder"])
        janela["dialogo"].destroy()


if __name__ == "__main__":
    unittest.main()
