"""4.22.0: o que a revisão do uso real de 13 a 16/11/2026 achou (fora a troca de conta do LinkedIn e a prontidão, que têm arquivos próprios)."""
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste

import modules.fontes_de_vagas as fontes


def _vaga(prioridade, cargo):
    return {"cargo": cargo, "empresa": "Loja Boa", "origem": "Gupy", "link": f"https://exemplo.test/{cargo}", "prioridade": prioridade}


class TestAvisoDosSitesJuntaAsVagas(unittest.TestCase):
    """Em 12/11/2026 chegaram 7 e-mails 'Vagas boas nos sites', um por leitura dos sites."""
    CFG = {"prioridade_alta": 70}

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_no_maximo_um_aviso_a_cada_8_horas_com_o_que_juntou(self):
        with mock.patch.object(fontes.notificacoes, "notificar") as notificar:
            fontes._avisar([_vaga(90, "Caixa")], self.CFG, datetime(2026, 11, 17, 8, 0))  # O primeiro sai na hora
            fontes._avisar([_vaga(95, "Repositor"), _vaga(80, "Atendente"), _vaga(40, "Baixa")], self.CFG, datetime(2026, 11, 17, 11, 0))
            fontes._avisar([], self.CFG, datetime(2026, 11, 17, 14, 0))  # Seis horas depois: ainda junta
            self.assertEqual(notificar.call_count, 1)
            fontes._avisar([], self.CFG, datetime(2026, 11, 17, 16, 1))  # Passou das 8 horas: sai o que juntou, mesmo sem vaga nova agora
        self.assertEqual(notificar.call_count, 2)
        texto = notificar.call_args.args[1]
        self.assertIn("2 vaga(s) de prioridade alta", texto)  # A de nota baixa não conta
        self.assertIn("A melhor: Repositor", texto)

    def test_sem_vaga_boa_nada_sai(self):
        with mock.patch.object(fontes.notificacoes, "notificar") as notificar:
            fontes._avisar([_vaga(40, "Baixa")], self.CFG, datetime(2026, 11, 17, 8, 0))
        notificar.assert_not_called()


class TestDataDaEntrevistaEOPrazo(unittest.TestCase):
    """Os convites de 05/11 e 16/11/2026 viraram tarefas de ir pessoalmente sem prazo e ficariam em O que fazer hoje depois do dia."""
    NOBORU = ("VAGA: AUXILIAR DE LOGÍSTICA\nHorário: Seg e quinta: 04:00 às 13:00.\nEMPRESA: Hortifruti Boa Safra\n"
              "ENTREVISTA: 16/11 (SEGUNDA) às 09:30 - Procurar por Ana, do RH.\nLOCAL DO TRABALHO: SAAN - Quadra 01 Lote 100.\nConfirme sua participação!")

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_a_data_da_entrevista_e_o_prazo_de_ir_pessoalmente(self):
        import modules.prazos_vaga as prazos
        from datetime import date
        self.assertEqual(prazos.extrair_prazo(self.NOBORU, date(2026, 11, 13), presencial=True)[0], date(2026, 11, 16))
        convite = "Você tem disponibilidade para uma entrevista amanhã, 05/11, às 10h? Confirme por aqui."
        self.assertEqual(prazos.extrair_prazo(convite, date(2026, 11, 4), presencial=True)[0], date(2026, 11, 5))
        self.assertEqual(prazos.extrair_prazo(self.NOBORU, date(2026, 11, 13))[0], None)  # Por e-mail, a data da entrevista não é prazo de inscrição

    def test_as_tarefas_antigas_ganham_o_prazo_uma_vez(self):
        import modules.candidaturas as cand_db
        import modules.vagas_whatsapp as vagas
        vaga = cand_db.registrar_vaga_recebida(cargo="Auxiliar de Logística", texto=self.NOBORU, decisao=vagas.PRESENCIAL,
                                               data_mensagem="2026-11-13 07:30:00")
        com_prazo = cand_db.registrar_vaga_recebida(cargo="Feirão", texto="Compareça dia 20/11", decisao=vagas.PRESENCIAL, prazo="2026-11-20")
        self.assertEqual(vagas.dar_prazo_as_entrevistas(), 1)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga)["prazo"], "2026-11-16")
        self.assertEqual(cand_db.obter_vaga_recebida(com_prazo)["prazo"], "2026-11-20")  # Quem já tinha prazo fica como estava
        self.assertEqual(vagas.dar_prazo_as_entrevistas(), 0)  # Uma vez só

    def test_a_reavaliacao_das_sem_contato_ja_poe_o_prazo(self):
        import modules.candidaturas as cand_db
        import modules.vagas_whatsapp as vagas
        vaga = cand_db.registrar_vaga_recebida(cargo="Auxiliar de Logística", texto=self.NOBORU, decisao=vagas.SEM_CONTATO,
                                               data_mensagem="2026-11-13 07:30:00")
        self.assertEqual(vagas.reavaliar_sem_contato(), 1)
        linha = cand_db.obter_vaga_recebida(vaga)
        self.assertEqual((linha["decisao"], linha["prazo"]), (vagas.PRESENCIAL, "2026-11-16"))
        self.assertTrue(linha["motivo"].startswith("Ir à entrevista"))


if __name__ == "__main__":
    unittest.main()
