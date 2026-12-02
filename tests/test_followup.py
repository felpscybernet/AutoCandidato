import unittest
from datetime import datetime

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.followup as followup

AGORA = datetime(2026, 10, 24, 12, 0, 0)


def _cand(**campos):
    base = {"id": 1, "status": cand_db.ENVIADO, "criado_em": "2026-10-10 12:00:00", "ultimo_contato_em": None,
            "followups_enviados": 0, "followup_desativado": 0}
    return {**base, **campos}


class TestRegrasFollowup(unittest.TestCase):
    def test_regras(self):
        def pendente(c):
            return bool(followup.candidaturas_para_followup([c], AGORA, dias=7, maximo=1, idade_maxima=30))
        self.assertTrue(pendente(_cand()))                                         # 14 dias sem resposta
        self.assertFalse(pendente(_cand(criado_em="2026-10-20 12:00:00")))          # Só 4 dias
        self.assertFalse(pendente(_cand(status=cand_db.RESPONDEU)))                 # Já respondeu
        self.assertFalse(pendente(_cand(followups_enviados=1)))                     # Atingiu o máximo
        self.assertFalse(pendente(_cand(followup_desativado=1)))                    # Usuário desativou
        self.assertFalse(pendente(_cand(criado_em="2026-08-01 12:00:00")))          # Antiga demais
        self.assertFalse(pendente(_cand(ultimo_contato_em="2026-10-20 12:00:00")))  # Contato recente

    def test_um_por_endereco_por_dia(self):
        mesmo = [_cand(id=1, destinatario="rh@acme.com", criado_em="2026-10-12 12:00:00"),
                 _cand(id=2, destinatario="RH@acme.com", criado_em="2026-10-10 12:00:00"),
                 _cand(id=3, destinatario="rh@outra.com")]
        ids = [c["id"] for c in followup.candidaturas_para_followup(mesmo, AGORA, dias=7, maximo=1, idade_maxima=30)]
        self.assertEqual(ids, [2, 3])  # O mais antigo de rh@acme.com; o outro fica para outro dia
        ja_cobrado = mesmo + [_cand(id=4, destinatario="rh@acme.com", followups_enviados=1, ultimo_contato_em="2026-10-24 09:00:00")]
        ids = [c["id"] for c in followup.candidaturas_para_followup(ja_cobrado, AGORA, dias=7, maximo=1, idade_maxima=30)]
        self.assertEqual(ids, [3])  # rh@acme.com já recebeu um hoje

    def test_descricao_vaga(self):
        self.assertEqual(followup.descricao_vaga({"vaga": "Dev", "empresa": "Acme"}), "a vaga de Dev na Acme")
        self.assertEqual(followup.descricao_vaga({"vaga": "", "empresa": "Acme"}), "a vaga divulgada pela Acme")
        self.assertEqual(followup.descricao_vaga({}), "a vaga divulgada")


class TestEnvioFollowup(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.cid = cand_db.registrar_candidatura("rh@acme.com", assunto="Candidatura Dev - Maria", vaga="Dev", remetente="eu@gmail.com",
                                                 perfil="Teste", message_id="<orig@gmail.com>", data="2026-10-01 09:00:00")

    def tearDown(self):
        self.ambiente.encerrar()

    def test_monta_texto_com_dados_da_vaga(self):
        assunto, corpo = followup.montar_followup(cand_db.obter(self.cid), {"seu_nome_completo": "Maria Silva"})
        self.assertEqual(assunto, "Re: Candidatura Dev - Maria")
        self.assertIn("01/10/2026", corpo)
        self.assertIn("a vaga de Dev na Acme", corpo)
        self.assertTrue(corpo.rstrip().endswith("Maria Silva"))

    def test_envia_na_mesma_conversa_e_registra(self):
        smtp = SmtpFalso()
        ok, _ = followup.enviar_followup(cand_db.obter(self.cid), smtp=smtp)
        self.assertTrue(ok)
        enviado = smtp.enviados[0]
        self.assertEqual(enviado["headers"], {"In-Reply-To": "<orig@gmail.com>", "References": "<orig@gmail.com>"})
        self.assertEqual(enviado["subject"], "Re: Candidatura Dev - Maria")
        c = cand_db.obter(self.cid)
        self.assertEqual(c["followups_enviados"], 1)
        self.assertEqual(cand_db.message_ids_enviados([self.cid])[self.cid], ["<orig@gmail.com>", enviado["message_id"]])

    def test_pendentes_respeita_configuracao(self):
        config_mgr._current_config.update(followup_dias=7, followup_max=1, followup_idade_max_dias=10000)
        self.assertEqual([c["id"] for c in followup.pendentes()], [self.cid])
        config_mgr._current_config["followup_ativo"] = False
        self.assertEqual(followup.pendentes(), [])


if __name__ == "__main__":
    unittest.main()
