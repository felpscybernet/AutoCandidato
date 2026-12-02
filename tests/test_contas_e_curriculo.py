"""Candidatura simplificada no LinkedIn (com uma página falsa), currículo adaptado à vaga e login do Gmail pelo Google."""
import base64
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from pypdf import PdfReader

from apoio import AmbienteDeTeste, SmtpFalso
from test_inbox import ImapFalso
from test_whatsapp_monitor import CHROME_INSTALADO

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.curriculo_por_vaga as curriculo
import modules.email_manager as email_mgr
import modules.gmail_oauth as oauth
import modules.inbox_monitor as inbox
import modules.linkedin_automacao as linkedin
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

PAGINA = (Path(__file__).parent / "fixtures" / "linkedin_falso.html").as_uri()
CV = """Maria Silva
maria@gmail.com | (61) 90000-4333
Objetivo profissional
Crescer na área de tecnologia.
Experiência
Auxiliar de estoque na Loja Boa, 2024
Conferência de mercadorias e organização do depósito
Formação
Sistemas de Informação, 2025
Habilidades
Python, SQL e Excel"""


class _CofreFalso:
    def __init__(self):
        self.dados = {}

    def get_password(self, servico, nome):
        return self.dados.get((servico, nome))

    def set_password(self, servico, nome, valor):
        self.dados[(servico, nome)] = valor

    def delete_password(self, servico, nome):
        del self.dados[(servico, nome)]


class _RespostaHttp:
    def __init__(self, corpo, status=200):
        self.corpo, self.status_code, self.headers = corpo, status, {"Content-Type": "application/json"}

    def json(self):
        return self.corpo


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestRoboDoLinkedIn(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="linkedin_teste_")
        self.robo = linkedin.RoboLinkedIn(criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True), url_inicial=PAGINA)
        self.robo.driver = self.robo.criar_driver()

    def tearDown(self):
        self.robo.driver.quit()
        self.ambiente.encerrar()
        shutil.rmtree(self.perfil, ignore_errors=True)

    def _candidatar(self, cenario):
        return self.robo.candidatar({"link": f"{PAGINA}?cenario={cenario}", "cargo": "Analista"})

    def _pagina(self, variavel):
        return self.robo.driver.execute_script(f"return window.{variavel}")

    def test_um_clique_envia(self):
        self.assertEqual(self._candidatar("simples"), "")
        self.assertEqual(self._pagina("enviadas"), 1)

    def test_segue_os_passos_ate_o_fim(self):
        self.assertEqual(self._candidatar("passos"), "")
        self.assertEqual(self._pagina("enviadas"), 1)

    def test_pergunta_sem_resposta_fica_para_voce_e_nada_e_enviado(self):
        self.assertIn("só você pode responder", self._candidatar("pergunta"))
        self.assertEqual(self._pagina("enviadas"), 0)
        self.assertEqual(self._pagina("descartadas"), 1)  # Não deixa o formulário aberto pela metade

    def test_formulario_que_nao_avanca_fica_para_voce(self):
        self.assertIn("só você pode responder", self._candidatar("trava"))
        self.assertEqual(self._pagina("enviadas"), 0)

    def test_vaga_sem_candidatura_simplificada(self):
        with mock.patch.object(linkedin, "TEMPO_MAX_PAGINA_SEG", 1):
            self.assertIn("não tem candidatura simplificada", self._candidatar("sem_botao"))

    def test_sem_confirmacao_nao_conta_como_enviada(self):
        with mock.patch.object(linkedin, "TEMPO_MAX_PAGINA_SEG", 1):
            self.assertIn("não confirmou", self._candidatar("sem_confirmacao"))

    def test_verificacao_para_tudo_e_nao_tenta_passar(self):
        with mock.patch.object(linkedin.notificacoes, "notificar") as avisar:
            self.assertIn("verificação", self._candidatar("verificacao"))
        self.assertTrue(self.robo.bloqueado)
        self.assertIsNotNone(linkedin.pausado_ate())
        avisar.assert_called_once()


class TestFilaDoLinkedIn(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(linkedin_auto_ativo=True, linkedin_limite_dia=2, linkedin_nota_minima=50)

    def tearDown(self):
        self.ambiente.encerrar()

    def _vaga(self, nota, numero):
        return cand_db.registrar_vaga_recebida(cargo=f"Vaga {numero}", link=f"https://www.linkedin.com/jobs/view/40000000{numero}", compatibilidade=nota,
                                               decisao=vagas.INSCRICAO_LINK, origem="LinkedIn")

    def test_so_as_vagas_com_nota_e_as_melhores_primeiro(self):
        self._vaga(60, 1)
        self._vaga(90, 2)
        self._vaga(30, 3)
        cand_db.registrar_vaga_recebida(cargo="Gupy", link="https://x.gupy.io/jobs/1", compatibilidade=99, decisao=vagas.INSCRICAO_LINK)
        self.assertEqual([v["cargo"] for v in linkedin.vagas_elegiveis()], ["Vaga 2", "Vaga 1"])

    def test_candidatura_enviada_entra_no_funil_e_conta_no_limite(self):
        vaga_id = self._vaga(80, 1)
        robo = linkedin.RoboLinkedIn(criar_driver=mock.MagicMock())
        robo._registrar(cand_db.obter_vaga_recebida(vaga_id), "")
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.ENVIADA)
        self.assertTrue(vaga["candidatura_id"])
        self.assertEqual(linkedin.candidaturas_hoje(), 1)

    def test_o_que_ficou_para_voce_nao_e_tentado_de_novo(self):
        vaga_id = self._vaga(80, 1)
        robo = linkedin.RoboLinkedIn(criar_driver=mock.MagicMock())
        robo._registrar(cand_db.obter_vaga_recebida(vaga_id), "o formulário pede informações")
        self.assertEqual(linkedin.vagas_elegiveis(), [])
        self.assertIn("ficou para você", cand_db.obter_vaga_recebida(vaga_id)["motivo"])

    def test_desligado_fora_do_horario_ou_sem_limite_nao_abre_o_chrome(self):
        from datetime import datetime
        self._vaga(80, 1)
        with mock.patch.object(linkedin.threading, "Thread") as fio:
            self.assertFalse(linkedin.iniciar_se_ligado(datetime.now().replace(hour=23)))
            config_mgr._current_config.update(linkedin_limite_dia=0)
            self.assertFalse(linkedin.iniciar_se_ligado(datetime.now().replace(hour=10)))
            config_mgr._current_config.update(linkedin_limite_dia=2, linkedin_auto_ativo=False)
            self.assertFalse(linkedin.iniciar_se_ligado(datetime.now().replace(hour=10)))
        fio.assert_not_called()

    def test_ligado_abre_uma_sessao_so(self):
        from datetime import datetime
        self._vaga(80, 1)
        with mock.patch.object(linkedin.threading, "Thread") as fio:
            self.assertTrue(linkedin.iniciar_se_ligado(datetime.now().replace(hour=10)))
            self.assertFalse(linkedin.iniciar_se_ligado(datetime.now().replace(hour=10)))  # Já tem uma rodando
        linkedin._rodando.release()
        fio.assert_called_once()

    def test_depois_de_uma_verificacao_fica_parado(self):
        from datetime import datetime, timedelta
        self._vaga(80, 1)
        cand_db.meta_salvar("linkedin_pausado_ate", (datetime.now() + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M:%S"))
        self.assertFalse(linkedin.iniciar_se_ligado(datetime.now().replace(hour=10)))


class TestCurriculoPorVaga(unittest.TestCase):
    VAGA = {"cargo": "Auxiliar de Estoque", "empresa": "Mercado Bom", "texto": "Auxiliar de estoque para conferência de mercadorias no depósito"}

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pasta = self.ambiente.pasta.name
        self.perfil = {"seu_primeiro_nome": "Maria", "seu_nome_completo": "Maria Silva", "curriculo_path": self.ambiente.curriculo}

    def tearDown(self):
        self.ambiente.encerrar()

    def test_separa_cabecalho_e_secoes(self):
        cabecalho, secoes = curriculo.dividir_em_secoes(CV)
        self.assertEqual(cabecalho[0], "Maria Silva")
        self.assertEqual([t for t, _ in secoes], ["Objetivo profissional", "Experiência", "Formação", "Habilidades"])

    def test_a_secao_mais_util_vem_primeiro_e_nada_some(self):
        linhas = curriculo.adaptar(CV, self.VAGA)
        self.assertEqual(linhas[:3], ["Maria Silva", "maria@gmail.com | (61) 90000-4333", "Objetivo: Auxiliar de Estoque"])
        self.assertEqual(linhas[3], "Experiência")
        for linha in CV.splitlines():
            self.assertEqual(linhas.count(linha), 1, linha)

    def test_ia_so_escolhe_a_ordem(self):
        with mock.patch.object(curriculo.ia, "ia_configurada", return_value=True), \
                mock.patch.object(curriculo.ia, "gerar_json", return_value={"ordem": [3, 2, 1, 0]}):
            self.assertEqual(curriculo.adaptar(CV, self.VAGA)[3], "Habilidades")

    def test_ordem_invalida_da_ia_e_ignorada(self):
        for ordem in ([0, 0, 1, 2], [0, 1], [9, 1, 2, 3], "texto inventado"):
            with mock.patch.object(curriculo.ia, "ia_configurada", return_value=True), \
                    mock.patch.object(curriculo.ia, "gerar_json", return_value={"ordem": ordem}):
                self.assertEqual(curriculo.adaptar(CV, self.VAGA)[3], "Experiência", ordem)

    def test_linha_inventada_e_recusada(self):
        self.assertFalse(curriculo.sem_invencao(CV, CV.splitlines() + ["Engenheiro sênior na Google"]))
        self.assertFalse(curriculo.sem_invencao(CV, CV.splitlines()[:-1]))  # Nem some nada
        self.assertTrue(curriculo.sem_invencao(CV, list(reversed(CV.splitlines())) + ["Objetivo: X"], "Objetivo: X"))

    def test_gera_o_pdf_sem_tocar_no_original(self):
        caminho = curriculo.gerar_pdf(self.perfil, self.VAGA, CV, self.pasta)
        self.assertTrue(os.path.basename(caminho).startswith("Curriculo_Maria_Auxiliar_de_Estoque"))
        texto = PdfReader(caminho).pages[0].extract_text()
        self.assertIn("Objetivo: Auxiliar de Estoque", texto)
        self.assertIn("Conferência de mercadorias", texto)
        with open(self.ambiente.curriculo, "rb") as original:
            self.assertEqual(original.read(), b"%PDF-1.4")

    def test_curriculo_sem_secoes_mantem_o_original(self):
        config_mgr._current_config.update(curriculo_por_vaga_ativo=True)
        self.assertIs(curriculo.aplicar(self.perfil, self.VAGA, "Só um parágrafo sem títulos"), self.perfil)

    def test_desligado_nao_muda_nada(self):
        self.assertIs(curriculo.aplicar(self.perfil, self.VAGA, CV), self.perfil)

    def test_ligado_o_email_leva_o_pdf_da_vaga(self):
        config_mgr._current_config.update(curriculo_por_vaga_ativo=True, whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0)
        smtp = SmtpFalso()
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp), mock.patch.object(vagas, "_texto_curriculo", return_value=CV):
            resultado, = vagas.processar_mensagem("Vaga de Auxiliar de Estoque na Mercado Bom. Currículo para rh@mercadobom.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)
        self.assertIn("curriculos_por_vaga", smtp.enviados[0]["attachments"])


class TestGmailPeloGoogle(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(gmail_oauth_client_id="id-do-app", gmail_oauth_client_secret="segredo-do-app")
        self.cofre = _CofreFalso()
        self.patch_cofre = mock.patch.object(oauth.profile_mgr, "keyring", self.cofre)
        self.patch_cofre.start()
        oauth._tokens.clear()

    def tearDown(self):
        self.patch_cofre.stop()
        self.ambiente.encerrar()

    def _conectar(self, resposta_do_google=None):
        """Faz o papel do navegador: recebe o endereço do Google e chama a porta local do app, como o Google faria."""
        visto = {}

        def navegador(url):
            consulta = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            visto.update(consulta)
            estado = consulta["state"][0]
            retorno = consulta["redirect_uri"][0]
            threading.Thread(target=lambda: urllib.request.urlopen(f"{retorno}/?code=codigo-123&state={resposta_do_google or estado}"), daemon=True).start()
        with mock.patch.object(oauth.requests, "post", return_value=_RespostaHttp({"access_token": "acesso", "refresh_token": "renovacao", "expires_in": 3600})) as post:
            oauth.conectar("maria@gmail.com", abrir=navegador, tempo_max=10)
        return visto, post

    def test_conectar_guarda_o_token_so_no_cofre(self):
        visto, post = self._conectar()
        self.assertTrue(oauth.conectado("maria@gmail.com"))
        self.assertEqual(visto["scope"], [oauth.ESCOPO])
        self.assertEqual(visto["code_challenge_method"], ["S256"])
        self.assertTrue(visto["redirect_uri"][0].startswith("http://127.0.0.1:"))
        self.assertEqual(post.call_args.kwargs["data"]["code"], "codigo-123")
        self.assertNotIn("renovacao", str(config_mgr.get_config()))

    def test_resposta_de_outra_origem_e_recusada(self):
        with self.assertRaises(oauth.ErroOAuth):
            self._conectar("estado-falso")
        self.assertFalse(oauth.conectado("maria@gmail.com"))

    def test_sem_id_do_cliente_explica_o_que_falta(self):
        config_mgr._current_config.update(gmail_oauth_client_id="")
        with self.assertRaisesRegex(oauth.ErroOAuth, "ID do cliente"):
            oauth.conectar("maria@gmail.com")

    def test_renova_o_token_uma_vez_e_reaproveita(self):
        self.cofre.set_password(oauth.SERVICO_NO_COFRE, "maria@gmail.com", "renovacao")
        with mock.patch.object(oauth.requests, "post", return_value=_RespostaHttp({"access_token": "acesso1", "expires_in": 3600})) as post:
            self.assertEqual(oauth.token_de_acesso("maria@gmail.com"), "acesso1")
            self.assertEqual(oauth.token_de_acesso("maria@gmail.com"), "acesso1")
        post.assert_called_once()
        self.assertEqual(post.call_args.kwargs["data"]["grant_type"], "refresh_token")

    def test_acesso_revogado_vira_erro_claro(self):
        self.cofre.set_password(oauth.SERVICO_NO_COFRE, "maria@gmail.com", "renovacao")
        with mock.patch.object(oauth.requests, "post", return_value=_RespostaHttp({"error": "invalid_grant"}, 400)):
            with self.assertRaisesRegex(oauth.ErroOAuth, "invalid_grant"):
                oauth.token_de_acesso("maria@gmail.com")

    def test_desconectar_apaga_e_avisa_o_google(self):
        self.cofre.set_password(oauth.SERVICO_NO_COFRE, "maria@gmail.com", "renovacao")
        with mock.patch.object(oauth.requests, "post") as post:
            oauth.desconectar("maria@gmail.com")
        self.assertFalse(oauth.conectado("maria@gmail.com"))
        self.assertEqual(post.call_args.args[0], oauth.URL_REVOGAR)

    def test_smtp_entra_com_o_token_e_envia_com_anexo(self):
        self.cofre.set_password(oauth.SERVICO_NO_COFRE, "maria@gmail.com", "renovacao")
        conexao = mock.MagicMock()
        servidor = conexao.return_value.__enter__.return_value
        servidor.docmd.return_value = (235, b"ok")
        with mock.patch.object(oauth.requests, "post", return_value=_RespostaHttp({"access_token": "acesso", "expires_in": 3600})):
            oauth.SmtpOAuth("maria@gmail.com", conexao).send("rh@x.com", "Assunto", "Corpo", self.ambiente.curriculo, {"In-Reply-To": "<a@b>"}, "<id@x>")
        credencial = servidor.docmd.call_args.args[1].split()[1]
        self.assertIn(b"auth=Bearer acesso", base64.b64decode(credencial))
        mensagem = servidor.send_message.call_args.args[0]
        self.assertEqual((mensagem["To"], mensagem["Message-ID"], mensagem["In-Reply-To"]), ("rh@x.com", "<id@x>", "<a@b>"))
        self.assertEqual([a.get_filename() for a in mensagem.iter_attachments()], ["cv.pdf"])

    def test_imap_usa_o_token_quando_conectado(self):
        self.cofre.set_password(oauth.SERVICO_NO_COFRE, "maria@gmail.com", "renovacao")
        imap = mock.MagicMock()
        with mock.patch.object(oauth.requests, "post", return_value=_RespostaHttp({"access_token": "acesso", "expires_in": 3600})):
            inbox.conectar("imap.gmail.com", "maria@gmail.com", "", lambda servidor, timeout: imap)
            credencial = imap.authenticate.call_args.args[1](None)
        self.assertIn(b"auth=Bearer acesso", credencial)
        imap.login.assert_not_called()

    def test_sem_conectar_tudo_continua_com_a_senha_de_app(self):
        imap = mock.MagicMock()
        inbox.conectar("imap.gmail.com", "maria@gmail.com", "senha", lambda servidor, timeout: imap)
        imap.login.assert_called_once_with("maria@gmail.com", "senha")
        self.assertIsNone(email_mgr._validar_perfil({"email_usuario": "maria@gmail.com", "email_senha": "x"}, exigir_curriculo=False))
        self.assertIn("Senha", email_mgr._validar_perfil({"email_usuario": "maria@gmail.com", "email_senha": ""}, exigir_curriculo=False))


if __name__ == "__main__":
    unittest.main()
