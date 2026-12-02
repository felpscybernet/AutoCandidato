import unittest

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
from modules import utils


class TestEmailManager(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.dados = email_mgr._dados_perfil_ativo()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_bloqueio_por_email_e_dominio(self):
        self.assertTrue(email_mgr.esta_bloqueado("NoReply@x.com"))
        self.assertTrue(email_mgr.esta_bloqueado("rh@spam.com"))
        self.assertFalse(email_mgr.esta_bloqueado("rh@empresa.com"))

    def test_formatar_placeholders(self):
        texto = email_mgr.formatar_corpo_email_com_placeholders("Olá {nome_empresa}!\n{seu_nome_completo}", {"nome_empresa": "ACME"})
        self.assertEqual(texto, "Olá ACME!\nMaria Silva")
        outro_perfil = {"seu_nome_completo": "João Souza"}
        self.assertEqual(email_mgr.formatar_corpo_email_com_placeholders("{seu_nome_completo}", None, outro_perfil), "João Souza")
        self.assertEqual(email_mgr.placeholders_restantes("Vaga {nome_vaga} na {nome_empresa}"), ["nome_empresa", "nome_vaga"])

    def test_assunto_e_corpo_nao_sao_trocados(self):
        """Regressão: o envio manual mandava o corpo do e-mail no lugar do assunto."""
        smtp = SmtpFalso()
        ok, _ = email_mgr.enviar_email_core("rh@empresa.com", "Candidatura - Maria", "Corpo\ncom várias linhas", "Modelo", self.dados, smtp=smtp)
        self.assertTrue(ok)
        enviado = smtp.enviados[0]
        self.assertEqual(enviado["subject"], "Candidatura - Maria")
        self.assertEqual(enviado["contents"], "Corpo\ncom várias linhas")
        self.assertEqual(enviado["attachments"], self.ambiente.curriculo)
        registro = utils.ler_log_envios(config_mgr.get_config()["log_path"])[-1]
        self.assertEqual((registro["destinatario"], registro["status"], registro["perfil"]), ("rh@empresa.com", "Sucesso", "Teste"))

    def test_envio_registra_candidatura_com_message_id(self):
        smtp = SmtpFalso()
        email_mgr.enviar_email_core("vagas@opah.com.br", "Assunto", "corpo", "Modelo", self.dados, smtp=smtp,
                                    info_vaga={"vaga": "Dev Python", "origem": "Texto Colado", "compatibilidade": 80})
        c = cand_db.listar()[0]
        self.assertEqual((c["destinatario"], c["empresa"], c["vaga"], c["status"], c["compatibilidade"]),
                         ("vagas@opah.com.br", "Opah", "Dev Python", cand_db.ENVIADO, 80))
        self.assertEqual(c["message_id"], smtp.enviados[0]["message_id"])
        self.assertTrue(c["message_id"].startswith("<") and c["message_id"].endswith("@gmail.com>"))
        self.assertEqual(c["remetente"], "eu@gmail.com")

    def test_message_ids_sao_unicos(self):
        """O yagmail repete o Message-ID para o mesmo destinatário/assunto; geramos um novo a cada envio."""
        smtp = SmtpFalso()
        for _ in range(2):
            email_mgr.enviar_email_core("rh@empresa.com", "Mesmo assunto", "corpo", "Modelo", self.dados, smtp=smtp)
        self.assertNotEqual(smtp.enviados[0]["message_id"], smtp.enviados[1]["message_id"])

    def test_falha_do_servidor_nao_registra_candidatura(self):
        smtp = SmtpFalso(resultado=False)  # yagmail retorna False quando a conexão cai 3 vezes
        ok, detalhe = email_mgr.enviar_email_core("rh@empresa.com", "a", "b", "m", self.dados, smtp=smtp)
        self.assertFalse(ok)
        self.assertEqual(cand_db.listar(), [])
        self.assertEqual(utils.ler_log_envios(config_mgr.get_config()["log_path"])[-1]["status"], "Falha")

    def test_assunto_com_quebra_de_linha_e_sanitizado(self):
        smtp = SmtpFalso()
        email_mgr.enviar_email_core("rh@empresa.com", "Linha 1\nLinha 2", "corpo", "Modelo", self.dados, smtp=smtp)
        self.assertEqual(smtp.enviados[0]["subject"], "Linha 1 Linha 2")

    def test_nao_envia_para_bloqueado(self):
        smtp = SmtpFalso()
        ok, detalhe = email_mgr.enviar_email_core("rh@spam.com", "a", "b", "m", self.dados, smtp=smtp)
        self.assertFalse(ok)
        self.assertIn("bloqueio", detalhe)
        self.assertEqual(smtp.enviados, [])

    def test_valida_curriculo_e_senha(self):
        self.assertIsNone(email_mgr._validar_perfil(self.dados))
        self.assertIn("Senha", email_mgr._validar_perfil(dict(self.dados, email_senha="")))
        self.assertIn("Currículo", email_mgr._validar_perfil(dict(self.dados, curriculo_path="nao_existe.pdf")))

    def test_descreve_envio_anterior(self):
        self.assertIsNone(email_mgr.descrever_envio_anterior("novo@empresa.com"))
        email_mgr.enviar_email_core("rh@acme.com", "a", "b", "m", self.dados, smtp=SmtpFalso(), info_vaga={"vaga": "QA"})
        self.assertIn("QA", email_mgr.descrever_envio_anterior("rh@acme.com"))

    def test_modelo_followup_fora_da_lista_de_envio(self):
        self.assertNotIn(email_mgr.MODELO_FOLLOWUP, email_mgr.nomes_modelos_envio())

    def test_yagmail_monta_cabecalhos_de_resposta(self):
        """Confere com o yagmail real (sem conectar) que Message-ID e In-Reply-To vão no e-mail."""
        import yagmail
        smtp = yagmail.SMTP("eu@gmail.com", "x", smtp_skip_login=True)
        _, mensagem = smtp.prepare_send(to="rh@empresa.com", subject="Re: Vaga", contents="corpo",
                                        headers={"In-Reply-To": "<orig@gmail.com>", "References": "<orig@gmail.com>"},
                                        message_id="<novo@gmail.com>")
        self.assertIn("In-Reply-To: <orig@gmail.com>", mensagem)
        self.assertIn("Message-ID: <novo@gmail.com>", mensagem)
        self.assertIn("Subject: Re: Vaga", mensagem)


if __name__ == "__main__":
    unittest.main()
