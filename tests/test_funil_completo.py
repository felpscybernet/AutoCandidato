"""O caminho inteiro, de ponta a ponta: a vaga chega, o currículo sai, o recrutador responde, a entrevista é marcada e o
follow-up não incomoda quem já respondeu. Só o SMTP, o IMAP e a IA são falsos: todo o resto é o código de verdade."""
import unittest
from datetime import datetime, timedelta
from email.message import EmailMessage
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
from test_inbox import ImapFalso

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.followup as followup
import modules.inbox_monitor as inbox
import modules.vagas_whatsapp as vagas

VAGA = "Vaga de Auxiliar Administrativo na Loja Boa. Enviar currículo para rh@lojaboa.com.br com o assunto “Auxiliar Administrativo”."


def _resposta(de, para_message_id, texto, data):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = de, "eu@gmail.com", "Re: Auxiliar Administrativo"
    msg["Date"] = data.strftime("%a, %d %b %Y %H:%M:%S +0000")
    msg["Message-ID"], msg["In-Reply-To"] = "<resposta1@lojaboa.com.br>", para_message_id
    msg.set_content(texto)
    return msg.as_bytes().replace(b"\n", b"\r\n")


class TestFunilCompleto(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, verificar_respostas_inbox=True)
        self.smtp = SmtpFalso()
        self.envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self.senha = mock.patch.object(inbox.profile_mgr, "obter_senha_perfil", return_value="senha-de-teste")
        self.envio.start()
        self.senha.start()

    def tearDown(self):
        self.senha.stop()
        self.envio.stop()
        self.ambiente.encerrar()

    def test_da_mensagem_da_rainha_ate_a_entrevista(self):
        # 1. A vaga chega pelo WhatsApp e o currículo sai sozinho, com o assunto que o anúncio pede
        resultado, = vagas.processar_mensagem(VAGA, origem="Rainha", message_id="wa1")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)
        enviado, = self.smtp.enviados
        self.assertEqual((enviado["to"], enviado["subject"]), ("rh@lojaboa.com.br", "Auxiliar Administrativo"))
        candidatura, = cand_db.listar()
        self.assertEqual(candidatura["status"], cand_db.ENVIADO)

        # 2. A mesma vaga encaminhada de novo não gera outro envio
        repetida, = vagas.processar_mensagem(VAGA, origem="Rainha", message_id="wa2")
        self.assertEqual(repetida["decisao"], vagas.DUPLICADA)
        self.assertEqual(len(self.smtp.enviados), 1)

        # 3. O recrutador convida para a entrevista e o funil atualiza sozinho
        data = datetime.now()
        imap = ImapFalso({"1": _resposta("Ana <rh@lojaboa.com.br>", candidatura["message_id"],
                                         "Olá! Podemos fazer uma entrevista na quinta-feira às 15h?", data)})
        novidade, = inbox.verificar_respostas(imap)
        self.assertEqual(novidade["tipo"], "resposta")
        atual = cand_db.obter(candidatura["id"])
        self.assertEqual(atual["status"], cand_db.ENTREVISTA)

        # 4. A entrevista fica para você confirmar
        entrevista, = cand_db.entrevistas_da_candidatura(candidatura["id"])
        self.assertEqual(entrevista["status"], cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertIn(" 15:00", entrevista["data_hora"])

        # 5. Quem já respondeu não recebe follow-up, mesmo muitos dias depois
        depois = datetime.now() + timedelta(days=20)
        self.assertEqual(followup.candidaturas_para_followup(cand_db.listar(), depois, 3, 3, 60), [])

        # 6. A mesma resposta lida de novo não muda nada
        self.assertEqual(inbox.verificar_respostas(imap), [])
        self.assertEqual(len(cand_db.entrevistas_da_candidatura(candidatura["id"])), 1)


if __name__ == "__main__":
    unittest.main()
