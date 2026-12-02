"""E-mails da Gupy e dos sites de vagas atualizam as inscrições (inscricoes_por_email.py e a caixa de entrada). O IMAP é falso e os
e-mails são inventados, no formato que essas plataformas costumam usar."""
import unittest
from datetime import datetime, timedelta
from email.header import Header
from unittest import mock

from apoio import AmbienteDeTeste
from test_inbox import ImapFalso, _email

import modules.candidaturas as cand_db
import modules.inbox_monitor as inbox
import modules.inscricoes_por_email as inscricoes
import modules.robo_respostas as robo

GUPY = "naoresponda@gupy.io"


class TestLeitura(unittest.TestCase):
    def test_plataforma_e_assunto(self):
        self.assertEqual(inscricoes.plataforma("naoresponda@gupy.io"), "Gupy")
        self.assertEqual(inscricoes.plataforma("Mercado <vagas@mercadobom.gupy.io>"), "Gupy")
        self.assertEqual(inscricoes.plataforma("jobs-noreply@linkedin.com"), "LinkedIn")
        self.assertEqual(inscricoes.plataforma("rh@lojaboa.com.br"), "")
        self.assertTrue(inscricoes.fala_da_inscricao("Recebemos sua candidatura para a vaga de Operador de Caixa - Mercado Bom"))
        self.assertTrue(inscricoes.fala_da_inscricao("Atualização", "Olá! Você avançou para a próxima etapa do processo seletivo."))
        self.assertFalse(inscricoes.fala_da_inscricao("Novas vagas para você: Operador de Caixa e mais 10", "Veja sua candidatura ideal"))
        self.assertFalse(inscricoes.fala_da_inscricao("Dicas para a sua entrevista", "Prepare-se para o processo seletivo"))

    def test_so_confirmacao_ou_etapa(self):
        self.assertTrue(inscricoes.so_confirmacao("Recebemos sua candidatura!", "Obrigado por se candidatar à vaga de Repositor."))
        self.assertFalse(inscricoes.so_confirmacao("Recebemos sua candidatura", "Você foi aprovado para a próxima etapa: entrevista."))

    def test_vaga_e_empresa_do_assunto(self):
        self.assertEqual(inscricoes.vaga_e_empresa("Recebemos sua candidatura para a vaga de Operador de Caixa - Mercado Bom"), ("Operador de Caixa", "Mercado Bom"))
        self.assertEqual(inscricoes.vaga_e_empresa("[Loja Boa] Atualização sobre a vaga de Repositor"), ("Repositor", "Loja Boa"))
        self.assertEqual(inscricoes.vaga_e_empresa("Mercado Bom | Operador de Caixa: próxima etapa"), ("Operador de Caixa", "Mercado Bom"))
        self.assertEqual(inscricoes.link_da_vaga("Veja em https://mercadobom.gupy.io/jobs/12345?jobBoardSource=gupy_public_page."),
                         "https://mercadobom.gupy.io/jobs/12345?jobBoardSource=gupy_public_page")


class TestNaCaixaDeEntrada(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.data = datetime.now() - timedelta(hours=2)
        self.caixa = cand_db.registrar_candidatura("link:https://mercadobom.gupy.io/jobs/12345", vaga="Operador de Caixa", empresa="Mercado Bom Ltda",
                                                   remetente="eu@gmail.com", data=(datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"))
        self.outra = cand_db.registrar_candidatura("link:https://lojaboa.gupy.io/jobs/999", vaga="Vendedora", empresa="Loja Boa", remetente="eu@gmail.com",
                                                   data=(datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"))

    def _verificar(self, *emails):
        return inbox.verificar_respostas(fabrica=ImapFalso({str(100 + i): e for i, e in enumerate(emails)}))

    def test_confirmacao_vai_para_a_linha_do_tempo_sem_virar_resposta(self):
        novidades = self._verificar(_email(GUPY, "Recebemos sua candidatura para a vaga de Operador de Caixa - Mercado Bom",
                                           "Olá, Maria! Obrigado por se candidatar. Boa sorte!", self.data, "<g1@gupy.io>"))
        self.assertEqual(novidades, [])
        self.assertEqual(cand_db.obter(self.caixa)["status"], cand_db.ENVIADO)
        self.assertTrue(any("Inscrição confirmada pela Gupy" in e["descricao"] for e in cand_db.eventos(self.caixa)))
        self.assertEqual(self._verificar(_email(GUPY, "Recebemos sua candidatura para a vaga de Operador de Caixa - Mercado Bom", "x", self.data, "<g1@gupy.io>")), [])

    def test_etapa_nova_muda_o_funil_e_o_robo_nao_responde(self):
        novidade, = self._verificar(_email(GUPY, "Atualização sobre a sua candidatura: Operador de Caixa - Mercado Bom",
                                           "Parabéns, Maria! Você avançou para a próxima etapa do processo seletivo: entrevista na quinta às 14h.",
                                           self.data, "<g2@gupy.io>"))
        self.assertEqual((novidade["candidatura"]["id"], novidade["status"], novidade["plataforma"]), (self.caixa, cand_db.ENTREVISTA, "Gupy"))
        self.assertEqual(cand_db.obter(self.caixa)["status"], cand_db.ENTREVISTA)
        self.assertIsNotNone(novidade["entrevista"])  # "quinta às 14h": fica para você confirmar
        with mock.patch.object(robo, "responder") as responder:
            robo.responder_novidades([novidade])
        responder.assert_not_called()  # naoresponda@: ninguém lê resposta

    def test_inscricao_que_o_app_nao_conhecia_e_registrada(self):
        assunto = Header("Sua candidatura para a vaga de Repositor - Atacadão Exemplo", "utf-8").encode()  # Como as plataformas mandam (RFC 2047)
        novidade, = self._verificar(_email(GUPY, assunto,
                                           "Olá! Infelizmente não seguiremos com a sua candidatura neste momento. Veja em https://atacadao.gupy.io/jobs/777",
                                           self.data, "<g3@gupy.io>"))
        nova = cand_db.obter(novidade["candidatura"]["id"])
        self.assertNotIn(nova["id"], (self.caixa, self.outra))
        self.assertEqual((nova["vaga"], nova["empresa"], nova["destinatario"], nova["status"]), ("Repositor", "Atacadão Exemplo", "link:https://atacadao.gupy.io/jobs/777", cand_db.RECUSADO))
        self.assertEqual(nova["origem"], "E-mail da Gupy")

    def test_alerta_de_vagas_fica_de_fora(self):
        self.assertEqual(self._verificar(_email(GUPY, "Novas vagas para você: Operador de Caixa e mais 10", "Veja as vagas recomendadas.", self.data, "<g4@gupy.io>")), [])
        self.assertEqual([c["id"] for c in cand_db.listar()], [self.outra, self.caixa])  # Nenhuma inscrição inventada

    def test_empresa_com_duas_inscricoes_nao_chuta(self):
        segunda = cand_db.registrar_candidatura("link:https://mercadobom.gupy.io/jobs/678", vaga="Repositor", empresa="Mercado Bom", remetente="eu@gmail.com",
                                                data=(datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"))
        c, _ = inscricoes.candidatura_do_email("Atualização do processo seletivo - Mercado Bom", "Você avançou para a próxima etapa.", cand_db.abertas())
        self.assertIsNone(c)  # Só a empresa e duas vagas dela abertas: melhor registrar à parte do que mudar a errada
        c, motivo = inscricoes.candidatura_do_email("Atualização: Repositor - Mercado Bom", "Você avançou.", cand_db.abertas())
        self.assertEqual(c["id"], segunda)
        self.assertIn("cita o cargo Repositor", motivo)


if __name__ == "__main__":
    unittest.main()
