"""E-mail sem senha de app: o login do Google com o cliente que vem no programa, a página Perfis que explica cada passo, as boas-vindas da
primeira vez, e os follow-ups e avisos que agora saem também para quem entrou com o Google."""
import importlib.util
import json
import os
import tempfile
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste

import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.followup as followup
import modules.gmail_oauth as gmail_oauth
import modules.notificacoes as notificacoes
import modules.profile_manager as profile_mgr

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SO_GOOGLE = {"email_usuario": "pessoa@gmail.com", "email_senha": "", "_nome_perfil": "Teste"}
na_hora = lambda funcao, *args: funcao(*args)


class TestClienteDoGoogle(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pasta = tempfile.TemporaryDirectory()
        self.arquivo = os.path.join(self.pasta.name, "cliente_google.json")
        self.addCleanup(self.pasta.cleanup)
        self.addCleanup(self.ambiente.encerrar)
        caminho = mock.patch.object(gmail_oauth, "ARQUIVO_DO_CLIENTE", self.arquivo)
        caminho.start()
        self.addCleanup(caminho.stop)

    def test_usa_o_cliente_que_veio_com_o_programa(self):
        with open(self.arquivo, "w", encoding="utf-8") as arquivo:
            json.dump({"installed": {"client_id": "123-abc.apps.googleusercontent.com", "client_secret": "segredo-de-exemplo"}}, arquivo)
        self.assertEqual(gmail_oauth._credenciais(), ("123-abc.apps.googleusercontent.com", "segredo-de-exemplo"))
        self.assertTrue(gmail_oauth.disponivel())

    def test_as_configuracoes_valem_primeiro(self):
        with open(self.arquivo, "w", encoding="utf-8") as arquivo:
            json.dump({"installed": {"client_id": "do-programa", "client_secret": "x"}}, arquivo)
        config_mgr._current_config.update(gmail_oauth_client_id="das-configuracoes", gmail_oauth_client_secret="y")
        self.assertEqual(gmail_oauth._credenciais(), ("das-configuracoes", "y"))

    def test_sem_cliente_o_app_manda_para_a_senha_de_app(self):
        self.assertFalse(gmail_oauth.disponivel())
        with self.assertRaises(gmail_oauth.ErroOAuth) as erro:
            gmail_oauth._credenciais()
        self.assertIn("senha de app", str(erro.exception))

    def test_arquivo_quebrado_nao_derruba_o_app(self):
        with open(self.arquivo, "w", encoding="utf-8") as arquivo:
            arquivo.write("{não é json")
        self.assertFalse(gmail_oauth.disponivel())


class TestQuemEntrouComOGoogle(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_acesso_por_senha_ou_pelo_google(self):
        self.assertTrue(email_mgr.tem_acesso({"email_usuario": "a@gmail.com", "email_senha": "abcd"}))
        with mock.patch.object(gmail_oauth, "conectado", return_value=True):
            self.assertTrue(email_mgr.tem_acesso(SO_GOOGLE))
        with mock.patch.object(gmail_oauth, "conectado", return_value=False):
            self.assertFalse(email_mgr.tem_acesso(SO_GOOGLE))

    def test_aviso_por_email_sai_sem_senha_de_app(self):
        with mock.patch.object(email_mgr, "_dados_perfil_ativo", return_value=dict(SO_GOOGLE)), \
                mock.patch.object(gmail_oauth, "conectado", return_value=True), \
                mock.patch.object(email_mgr, "enviar_mensagem", return_value=(True, "", None)) as enviar:
            notificacoes._por_email("Teste", "Texto do aviso")
        enviar.assert_called_once()
        self.assertEqual(enviar.call_args.args[1], "pessoa@gmail.com")

    def test_follow_up_em_lote_abre_a_conexao_do_google(self):
        conexao = mock.Mock()
        with mock.patch.object(email_mgr, "dados_perfil_por_remetente", return_value=dict(SO_GOOGLE)), \
                mock.patch.object(gmail_oauth, "conectado", return_value=True), \
                mock.patch.object(email_mgr, "_abrir_smtp", return_value=conexao) as abrir, \
                mock.patch.object(followup, "enviar_followup", return_value=(True, "")) as enviar:
            sucessos, falhas = followup.enviar_lote([{"remetente": "pessoa@gmail.com", "perfil": "Teste", "destinatario": "rh@exemplo.com"}])
        abrir.assert_called_once()
        self.assertIs(enviar.call_args.kwargs["smtp"], conexao)
        self.assertEqual((sucessos, falhas), (1, []))


class TestPaginaPerfis(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.ambiente.encerrar)
        self.addCleanup(self.root.destroy)

    def _montar(self, com_google):
        pagina = ctk.CTkFrame(self.root)
        with mock.patch.object(gmail_oauth, "disponivel", return_value=com_google):
            profile_mgr.criar_pagina_perfis(pagina)
        botoes, pendentes = [], [pagina]
        while pendentes:
            widget = pendentes.pop()
            pendentes.extend(widget.winfo_children())
            if isinstance(widget, ctk.CTkButton):
                botoes.append(widget.cget("text"))
        return botoes

    def test_botao_do_google_so_quando_o_programa_tem_o_login(self):
        self.assertIn("🔑 Entrar com o Google", self._montar(True))
        botoes = self._montar(False)
        self.assertNotIn("🔑 Entrar com o Google", botoes)
        self.assertIn("❓ Como criar a senha de app", botoes)

    def test_entrar_pede_o_email_antes(self):
        self._montar(True)
        profile_mgr._profile_details_entries_vars_ref["email_usuario"].set("")
        with mock.patch.object(profile_mgr.messagebox, "showerror") as erro, mock.patch.object(gmail_oauth, "conectar") as conectar:
            profile_mgr.entrar_com_o_google_gui()
        erro.assert_called_once()
        conectar.assert_not_called()

    def test_entrar_explica_o_aviso_do_google_e_conecta_o_email_do_campo(self):
        self._montar(True)
        profile_mgr._profile_details_entries_vars_ref["email_usuario"].set(" Pessoa@Gmail.com ")
        with mock.patch.object(profile_mgr.messagebox, "askokcancel", return_value=True) as pergunta, \
                mock.patch.object(gmail_oauth, "conectar") as conectar, mock.patch.object(profile_mgr, "msg_info") as pronto, \
                mock.patch.object(profile_mgr, "executar_em_thread", side_effect=na_hora):
            profile_mgr.entrar_com_o_google_gui()
        self.assertIn("Avançado", pergunta.call_args.args[1])
        conectar.assert_called_once_with("pessoa@gmail.com")
        self.assertIn("Salvar perfil", pronto.call_args.args[1])

    def test_passos_da_senha_de_app_abrem_a_pagina_do_google(self):
        with mock.patch.object(profile_mgr.messagebox, "askyesno", return_value=True), mock.patch.object(profile_mgr.webbrowser, "open") as abrir:
            profile_mgr.mostrar_passos_da_senha_de_app()
        abrir.assert_called_once_with("https://myaccount.google.com/apppasswords")


class TestBoasVindas(unittest.TestCase):
    def setUp(self):
        pasta = os.getcwd()
        import main_app  # Ao ser importado, o main_app muda a pasta atual para a dele
        os.chdir(pasta)
        self.main_app = main_app

    def _abrir(self, email):
        with mock.patch.object(self.main_app.profile_mgr, "get_active_profile_data", return_value=email), \
                mock.patch.object(self.main_app, "mostrar_pagina") as mostrar, \
                mock.patch.object(self.main_app.messagebox, "showinfo") as mensagem:
            self.main_app._boas_vindas_se_novo(None)
        return mostrar, mensagem

    def test_perfil_de_exemplo_abre_perfis_e_explica_os_passos(self):
        mostrar, mensagem = self._abrir("seu_email@gmail.com")
        mostrar.assert_called_once_with("perfis")
        self.assertIn("Entrar com o Google", mensagem.call_args.args[1])

    def test_diz_que_ja_procura_vagas_no_df_e_onde_trocar_a_cidade(self):
        """Um amigo instalou sem currículo, viu vagas novas e achou que eram dados do dono do app: são as fontes públicas padrão do DF."""
        import modules.config_manager as config_mgr
        _, mensagem = self._abrir("seu_email@gmail.com")
        texto = mensagem.call_args.args[1]
        self.assertIn("Brasília e do Entorno", texto)
        nomes = " | ".join(f"{secao} | " + " | ".join(campo[1] for campo in campos) for secao, campos in config_mgr.SECOES_CONFIG)
        for trecho in ("Listas de vagas e feeds RSS", "Sites de vagas e alertas por e-mail", "Regiões preferidas", "Fila e prioridade das vagas",
                       "Agências do Trabalhador do DF"):
            self.assertIn(trecho, texto)
            self.assertIn(trecho, nomes)  # O nome que a mensagem manda procurar existe nas Configurações

    def test_perfil_preenchido_nao_mostra_nada(self):
        mostrar, mensagem = self._abrir("pessoa@gmail.com")
        mostrar.assert_not_called()
        mensagem.assert_not_called()


class TestInstaladorLevaOLoginDoGoogle(unittest.TestCase):
    def test_copia_o_cliente_so_quando_ele_existe(self):
        especificacao = importlib.util.spec_from_file_location("gerar_instalador", os.path.join(RAIZ, "scripts", "gerar_instalador.py"))
        gerador = importlib.util.module_from_spec(especificacao)
        especificacao.loader.exec_module(gerador)
        with tempfile.TemporaryDirectory() as programa, tempfile.TemporaryDirectory() as origem:
            cliente = os.path.join(origem, "cliente.json")
            self.assertFalse(gerador.incluir_cliente_google(programa, cliente))
            with open(cliente, "w", encoding="utf-8") as arquivo:
                arquivo.write("{}")
            self.assertTrue(gerador.incluir_cliente_google(programa, cliente))
            self.assertTrue(os.path.isfile(os.path.join(programa, gmail_oauth.ARQUIVO_DO_CLIENTE)))


if __name__ == "__main__":
    unittest.main()
