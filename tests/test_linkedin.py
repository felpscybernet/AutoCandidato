"""Vagas do LinkedIn pelos alertas que chegam no e-mail: o app nunca entra no LinkedIn."""
import unittest
from datetime import datetime
from email.message import EmailMessage
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
from test_inbox import ImapFalso

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.inbox_monitor as inbox
import modules.linkedin_alertas as linkedin
import modules.linkedin_automacao as linkedin_automacao
import modules.vagas_whatsapp as vagas

ALERTA_TEXTO = """Seu alerta de vagas para analista de TI em Brasília

3 novas vagas correspondem às suas preferências.

Analista de Sistemas
Empresa Boa
Brasília, DF
Esta empresa está contratando ativamente
Ver vaga: https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=abc%3D%3D&refId=x&trk=eml-email_job_alert

---------------------------------------------------------

Técnico de Segurança do Trabalho
Construtora Alfa · Taguatinga, DF
Candidatura simplificada
Ver vaga: https://www.linkedin.com/comm/jobs/view/tecnico-at-alfa-4087654321/?trackingId=def

---------------------------------------------------------

Suporte Técnico de TI
Tech DF
Remoto
View job: https://www.linkedin.com/jobs/view/4012345679

---------------------------------------------------------

Ver todas as vagas: https://www.linkedin.com/comm/jobs/search/?keywords=analista
Cancelar a inscrição: https://www.linkedin.com/comm/psettings/email-unsubscribe?x=1
"""

ALERTA_HTML = """<html><body><table>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=a"><img src="logo.png" alt=""></a></td>
<td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=a">Analista de Sistemas</a>
<p>Empresa Boa &middot; Bras&iacute;lia, DF</p></td></tr>
<tr><td><a href="https://www.linkedin.com/comm/jobs/view/4087654321/?trackingId=b">
<table><tr><td>T&eacute;cnico de Seguran&ccedil;a</td></tr><tr><td>Construtora Alfa &middot; Taguatinga, DF</td></tr></table></a></td></tr>
<tr><td><a href="https://www.linkedin.com/comm/jobs/search/?keywords=analista">Ver todas as vagas</a></td></tr>
</table></body></html>"""


def _email(remetente="LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>", assunto="3 novas vagas para analista de TI",
           texto=ALERTA_TEXTO, html=None, message_id="<alerta1@linkedin.com>"):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = remetente, "maria@gmail.com", assunto
    msg["Date"], msg["Message-ID"] = "Fri, 30 Oct 2026 10:00:00 +0000", message_id
    if texto:
        msg.set_content(texto)
    if html:
        msg.add_alternative(html, subtype="html") if texto else msg.set_content(html, subtype="html")
    return msg.as_bytes().replace(b"\n", b"\r\n")


class TestLeituraDoAlerta(unittest.TestCase):
    def test_texto_do_alerta(self):
        vagas_lidas = linkedin.vagas_do_email(ALERTA_TEXTO)
        self.assertEqual(vagas_lidas, [
            {"cargo": "Analista de Sistemas", "empresa": "Empresa Boa", "local": "Brasília, DF",
             "link": "https://www.linkedin.com/jobs/view/4012345678"},
            {"cargo": "Técnico de Segurança do Trabalho", "empresa": "Construtora Alfa", "local": "Taguatinga, DF",
             "link": "https://www.linkedin.com/jobs/view/4087654321"},
            {"cargo": "Suporte Técnico de TI", "empresa": "Tech DF", "local": "Remoto",
             "link": "https://www.linkedin.com/jobs/view/4012345679"}])

    def test_alerta_so_em_html(self):
        vagas_lidas = linkedin.vagas_do_email_html(ALERTA_HTML)
        self.assertEqual(vagas_lidas, [
            {"cargo": "Analista de Sistemas", "empresa": "Empresa Boa", "local": "Brasília, DF",
             "link": "https://www.linkedin.com/jobs/view/4012345678"},
            {"cargo": "Técnico de Segurança", "empresa": "Construtora Alfa", "local": "Taguatinga, DF",
             "link": "https://www.linkedin.com/jobs/view/4087654321"}])

    def test_linha_a_mais_no_cartao_nao_troca_o_cargo(self):
        texto = ("Novas vagas para você\n\nAnalista de Sistemas\nEmpresa Boa\nBrasília, DF\nHá 2 dias\n"
                 "Ver vaga: https://www.linkedin.com/jobs/view/4012345678\n")
        self.assertEqual(linkedin.vagas_do_email(texto)[0]["cargo"], "Analista de Sistemas")

    def test_email_sem_vaga(self):
        self.assertEqual(linkedin.vagas_do_email("Fulano quer se conectar com você. https://www.linkedin.com/in/fulano"), [])


class TestAlertasNoGmail(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO)
        self.senha = mock.patch.object(linkedin.profile_mgr, "obter_senha_perfil", return_value="senha-de-teste")
        self.senha.start()
        self.nota = mock.patch.object(vagas, "_compatibilidade", side_effect=lambda cv, vaga: {"Analista de Sistemas": 82}.get(vaga["cargo"], 40))
        self.nota.start()
        self.aviso = mock.patch.object(linkedin.notificacoes, "notificar")
        self.avisar = self.aviso.start()
        self.smtp = SmtpFalso()
        self.envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self.envio.start()

    def tearDown(self):
        for p in (self.senha, self.nota, self.aviso, self.envio):
            p.stop()
        self.ambiente.encerrar()

    def test_as_vagas_entram_na_tabela_com_nota_e_a_candidatura_e_sua(self):
        imap = ImapFalso({"1": _email()})
        novas = linkedin.verificar_alertas(imap)
        self.assertEqual(len(novas), 3)
        self.assertTrue(imap.readonly)  # Nada é marcado como lido
        tabela = {v["cargo"]: v for v in cand_db.listar_vagas_recebidas()}
        vaga = tabela["Analista de Sistemas"]
        self.assertEqual((vaga["decisao"], vaga["origem"], vaga["compatibilidade"]), (vagas.INSCRICAO_LINK, "LinkedIn", 82))
        self.assertEqual(vaga["empresa"], "Empresa Boa")
        self.assertEqual(self.smtp.enviados, [])  # Nada é enviado: você se candidata no site
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.avisar.assert_called_once()
        self.assertIn("Analista de Sistemas", self.avisar.call_args.args[1])  # O aviso cita a melhor vaga
        self.assertIn("82", self.avisar.call_args.args[1])

    def test_o_mesmo_alerta_nao_entra_duas_vezes(self):
        imap = ImapFalso({"1": _email()})
        self.assertEqual(len(linkedin.verificar_alertas(imap)), 3)
        self.assertEqual(linkedin.verificar_alertas(imap), [])
        repetido = ImapFalso({"2": _email(message_id="<alerta2@linkedin.com>")})
        self.assertEqual(linkedin.verificar_alertas(repetido), [])  # Outro alerta com as mesmas vagas
        self.assertEqual(len(cand_db.listar_vagas_recebidas()), 3)

    def test_ignora_os_outros_emails_do_linkedin(self):
        imap = ImapFalso({"1": _email(remetente="LinkedIn <updates-noreply@linkedin.com>"),
                          "2": _email(remetente="Fulano <messages-noreply@linkedin.com>", message_id="<m@linkedin.com>")})
        self.assertEqual(linkedin.verificar_alertas(imap), [])
        self.assertEqual(cand_db.listar_vagas_recebidas(), [])

    def test_respeita_as_palavras_proibidas_e_a_nota_minima(self):
        config_mgr._current_config.update(palavras_chave_proibidas="Construtora", nota_minima_ti=50)
        linkedin.verificar_alertas(ImapFalso({"1": _email()}))
        tabela = {v["cargo"]: v for v in cand_db.listar_vagas_recebidas()}
        self.assertEqual(tabela["Técnico de Segurança do Trabalho"]["decisao"], vagas.IGNORADA)
        self.assertIn("Construtora", tabela["Técnico de Segurança do Trabalho"]["motivo"])

    def test_chave_desligada_nem_conecta(self):
        config_mgr._current_config.update(linkedin_alertas_ativo=False)
        fabrica = mock.MagicMock()
        self.assertEqual(linkedin.verificar_alertas(fabrica), [])
        fabrica.assert_not_called()


class InvalidSessionIdException(Exception):
    pass


class TestJanelaDoLinkedIn(unittest.TestCase):
    def _rodar_com_erro(self, erro):
        with mock.patch.object(linkedin_automacao, "RoboLinkedIn") as robo, mock.patch.object(linkedin_automacao, "print_log") as log:
            robo.return_value.executar.side_effect = erro
            linkedin_automacao._rodando.acquire()
            linkedin_automacao._rodar([])
        return log.call_args.args[0]

    def test_fechar_a_janela_nao_e_erro(self):  # Em 30/10/2026: quem fechou a janela do login via 'erro no robô'
        self.assertIn("a janela do Chrome foi fechada", self._rodar_com_erro(InvalidSessionIdException("session deleted")))

    def test_outro_problema_continua_aparecendo(self):
        self.assertIn("erro no robô (ValueError: quebrou)", self._rodar_com_erro(ValueError("quebrou")))


class TestRespostaCurta(unittest.TestCase):
    """Em 30/10 um recrutador escreveu só 'oi' e a IA registrou um convite para entrevista."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(classificar_respostas_com_ia=True)
        self.ia = mock.patch.object(inbox.ia, "ia_configurada", return_value=True)
        self.classificar = mock.patch.object(inbox, "classificar_resposta_ia", return_value=(cand_db.ENTREVISTA, "Convidou para entrevista."))
        self.ia.start()
        self.classificar.start()

    def tearDown(self):
        self.classificar.stop()
        self.ia.stop()
        self.ambiente.encerrar()

    def test_cumprimento_nao_vira_entrevista(self):
        for texto in ("oi", "Boa tarde!", "olá, tudo bem?"):
            status, resumo = inbox.classificar_resposta("Resposta pelo WhatsApp", texto)
            self.assertEqual(status, cand_db.RESPONDEU, texto)
            self.assertEqual(resumo, texto)

    def test_convite_de_verdade_continua_entrevista(self):
        for texto in ("Entrevista amanhã", "Pode vir fazer uma entrevista amanhã às 14h na Rua 10?", "Podemos conversar na quinta?",
                      "Oi, pode vir amanhã?", "Consegue vir aqui na loja amanhã cedo para conversar comigo?"):
            self.assertEqual(inbox.classificar_resposta("Resposta pelo WhatsApp", texto)[0], cand_db.ENTREVISTA, texto)


if __name__ == "__main__":
    unittest.main()
