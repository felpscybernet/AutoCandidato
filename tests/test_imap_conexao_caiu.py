"""5.0.32: em 11/12/2026, às 01h45, a rede caiu enquanto o PC desligava, e o log mandou conferir a senha de app ('Falha no login IMAP').
Não era a senha: o imaplib avisa a queda da conexão como IMAP4.abort ('socket error: EOF'), que também é um IMAP4.error."""
import imaplib
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_inbox import ImapFalso

import modules.candidaturas as cand_db
import modules.inbox_monitor as inbox

QUEDA = imaplib.IMAP4.abort("command: LOGIN => socket error: EOF")  # O que o imaplib levanta quando a conexão cai no meio
SENHA_ERRADA = imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials (Failure)")


class ServidorQueFalha(ImapFalso):
    def __init__(self, erro):
        super().__init__({})
        self.erro = erro

    def login(self, usuario, senha):
        raise self.erro


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)


class TestLeituraDaCaixaDeEntrada(Base):
    def setUp(self):
        super().setUp()
        envio = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
        cand_db.registrar_candidatura("rh@acme.com.br", assunto="Vaga Dev", remetente="eu@gmail.com", data=envio)

    def _log(self, erro):
        with mock.patch.object(inbox, "print_log") as log:
            self.assertEqual(inbox.verificar_respostas(fabrica=ServidorQueFalha(erro)), [])
        return " ".join(str(c.args[0]) for c in log.call_args_list)

    def test_a_queda_da_conexao_nao_culpa_a_senha(self):
        log = self._log(QUEDA)
        self.assertIn("Sem conexão com o servidor IMAP", log)
        self.assertNotIn("senha", log)

    def test_senha_errada_continua_apontando_a_senha(self):
        self.assertIn("Confira a senha de app", self._log(SENHA_ERRADA))


class TestBotaoTestarDasConfiguracoes(Base):
    def test_a_queda_da_conexao_nao_culpa_a_senha(self):
        ok, texto = inbox.testar_conexao({"email_usuario": "eu@gmail.com", "email_senha": "senha-app"}, fabrica=ServidorQueFalha(QUEDA))
        self.assertFalse(ok)
        self.assertIn("Não foi possível conectar", texto)
        self.assertNotIn("senha", texto)

    def test_senha_errada_continua_apontando_a_senha(self):
        ok, texto = inbox.testar_conexao({"email_usuario": "eu@gmail.com", "email_senha": "senha-app"}, fabrica=ServidorQueFalha(SENHA_ERRADA))
        self.assertFalse(ok)
        self.assertIn("Login recusado", texto)


if __name__ == "__main__":
    unittest.main()
