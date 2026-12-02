import unittest

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db


class TestCandidaturas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_registrar_e_listar(self):
        a = cand_db.registrar_candidatura("RH@Acme.com.br", assunto="Vaga Dev", vaga="Dev", data="2026-10-01 10:00:00")
        b = cand_db.registrar_candidatura("vagas@gmail.com", vaga="QA", data="2026-10-02 10:00:00")
        self.assertEqual([c["id"] for c in cand_db.listar()], [b, a])  # Mais recentes primeiro
        self.assertEqual(cand_db.obter(a)["destinatario"], "rh@acme.com.br")
        self.assertEqual(cand_db.obter(a)["empresa"], "Acme")       # Sugerida pelo domínio
        self.assertEqual(cand_db.obter(b)["empresa"], "")            # Gmail não identifica a empresa
        self.assertEqual([c["id"] for c in cand_db.listar(busca="QA")], [b])
        self.assertEqual(cand_db.eventos(a)[0]["tipo"], "envio")

    def test_status_automatico_nunca_regride(self):
        cid = cand_db.registrar_candidatura("rh@acme.com")
        self.assertTrue(cand_db.alterar_status(cid, cand_db.ENTREVISTA, automatico=True))
        self.assertFalse(cand_db.alterar_status(cid, cand_db.RESPONDEU, automatico=True))  # Não volta etapa
        self.assertTrue(cand_db.alterar_status(cid, cand_db.RECUSADO, automatico=True))    # Status final é aceito
        self.assertFalse(cand_db.alterar_status(cid, cand_db.ENTREVISTA, automatico=True)) # Final não é sobrescrito
        self.assertTrue(cand_db.alterar_status(cid, cand_db.ENTREVISTA))                   # Manual sempre pode
        self.assertEqual(cand_db.obter(cid)["status"], cand_db.ENTREVISTA)
        with self.assertRaises(ValueError):
            cand_db.alterar_status(cid, "Inventado")

    def test_resposta_processada_uma_unica_vez(self):
        cid = cand_db.registrar_candidatura("rh@acme.com")
        self.assertTrue(cand_db.registrar_resposta(cid, "<r1@acme.com>", "2026-10-03 09:00:00", "rh@acme.com", "Re: Vaga", cand_db.ENTREVISTA, "Convite"))
        self.assertFalse(cand_db.registrar_resposta(cid, "<r1@acme.com>", "2026-10-03 09:00:00", "rh@acme.com", "Re: Vaga", cand_db.ENTREVISTA))
        c = cand_db.obter(cid)
        self.assertEqual((c["status"], c["resposta_resumo"], c["resposta_em"]), (cand_db.ENTREVISTA, "Convite", "2026-10-03 09:00:00"))
        self.assertTrue(cand_db.message_id_processado("<r1@acme.com>"))

    def test_followup_e_message_ids(self):
        cid = cand_db.registrar_candidatura("rh@acme.com", message_id="<orig@gmail.com>", data="2026-10-01 10:00:00")
        cand_db.registrar_followup(cid, "<fu1@gmail.com>", data="2026-10-08 10:00:00")
        c = cand_db.obter(cid)
        self.assertEqual((c["followups_enviados"], c["ultimo_contato_em"]), (1, "2026-10-08 10:00:00"))
        self.assertEqual(cand_db.message_ids_enviados([cid])[cid], ["<orig@gmail.com>", "<fu1@gmail.com>"])

    def test_calcular_funil(self):
        funil = cand_db.calcular_funil({"Enviado": 5, "Respondeu": 2, "Entrevista": 2, "Oferta": 1, "Recusado": 1, "Não entregue": 1})
        self.assertEqual((funil["total"], funil["entregues"], funil["responderam"], funil["entrevistas"]), (12, 11, 6, 3))
        self.assertEqual(funil["taxa_resposta"], round(100 * 6 / 11, 1))
        self.assertEqual(cand_db.calcular_funil({})["taxa_resposta"], 0.0)

    def test_importar_historico_uma_vez(self):
        log = [{"data_hora": "2025-07-01 10:00:00", "destinatario": "rh@x.com", "assunto": "A" * 300, "modelo": "M", "status": "Sucesso", "perfil": ""},
               {"data_hora": "2025-07-05 10:00:00", "destinatario": "RH@x.com", "assunto": "Novo", "modelo": "M", "status": "Sucesso", "perfil": ""},
               {"data_hora": "2025-07-06 10:00:00", "destinatario": "y@z.com", "assunto": "Falhou", "modelo": "M", "status": "Falha", "perfil": ""}]
        self.assertEqual(cand_db.importar_historico(log), 1)
        c = cand_db.listar()[0]
        self.assertEqual((c["destinatario"], c["assunto"], c["criado_em"], c["followup_desativado"]), ("rh@x.com", "Novo", "2025-07-05 10:00:00", 1))
        self.assertEqual(cand_db.importar_historico(log), 0)  # Não importa de novo

    def test_cache_e_meta(self):
        cand_db.meta_salvar("chave", "1")
        cand_db.meta_salvar("chave", "2")
        self.assertEqual(cand_db.meta_obter("chave"), "2")
        cand_db.cache_curriculo_salvar("cv.pdf", 1.0, 10, "texto")
        self.assertEqual(cand_db.cache_curriculo_obter("cv.pdf", 1.0, 10), "texto")
        self.assertIsNone(cand_db.cache_curriculo_obter("cv.pdf", 2.0, 10))  # Arquivo mudou

    def test_excluir_remove_eventos(self):
        cid = cand_db.registrar_candidatura("rh@acme.com", message_id="<m@gmail.com>")
        cand_db.excluir(cid)
        self.assertIsNone(cand_db.obter(cid))
        self.assertEqual(cand_db.eventos(cid), [])


if __name__ == "__main__":
    unittest.main()
