"""O post do dia no X e no Facebook: o resumo cabe no X, o link e as hashtags vão junto, e os botões da tela do post (X pela API só depois da
sua confirmação; o robô do Facebook só escreve e, se falhar, o texto vai copiado)."""
import ast
import os
import tkinter
import unittest
from datetime import date
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.post_gui as post_gui
import modules.post_linkedin as post
import modules.post_redes as redes
import modules.x_api as x_api

FRASE = "Um vazamento grande sempre traz uma pergunta simples: quem cuida dos dados de quem compra online?"
LINK = "https://tiinside.com.br/vazamento"
POST = (f"{FRASE} {FRASE} {FRASE} Para quem está começando em TI, é um bom lembrete de que segurança nasce nas decisões pequenas.\n\n"
        f"O que você olha primeiro num sistema novo?\n\nFonte: TI Inside\n{LINK}\n\n#TI #Seguranca #Carreira")


class TestResumoParaOX(unittest.TestCase):
    def test_link_conta_23_e_emoji_conta_2(self):
        self.assertEqual(redes.tamanho_no_x("Olá https://exemplo.com/um/caminho/bem/comprido 🚀"), 4 + 23 + 1 + 2)
        self.assertEqual(redes.tamanho_no_x("—"), 1)  # Travessão conta 1, como no X
        self.assertEqual(redes.tamanho_no_x("…"), 2)

    def test_separa_texto_link_e_hashtags_do_post_montado_pelo_app(self):
        corpo, link, hashtags = redes.partes(POST)
        self.assertEqual(len(corpo), 2)
        self.assertTrue(corpo[0].startswith(FRASE))
        self.assertEqual((link, hashtags), (LINK, ["#TI", "#Seguranca", "#Carreira"]))

    def test_resumo_cabe_no_x_com_frases_inteiras_hashtags_e_link(self):
        resumo = redes.texto_para_x(POST)
        self.assertLessEqual(redes.tamanho_no_x(resumo), redes.LIMITE_DO_X)
        self.assertEqual(resumo.split("\n\n"), [f"{FRASE} {FRASE}", "#TI #Seguranca #Carreira", LINK])

    def test_post_curto_vai_inteiro(self):
        self.assertEqual(redes.texto_para_x("Curto e direto. Segunda frase!"), "Curto e direto. Segunda frase!")

    def test_primeira_frase_comprida_demais_e_cortada_na_palavra(self):
        resumo = redes.texto_para_x("palavra " * 60 + "fim.")
        self.assertLessEqual(redes.tamanho_no_x(resumo), redes.LIMITE_DO_X)
        self.assertTrue(resumo.endswith("palavra…"))

    def test_endereco_abre_a_caixa_do_x_com_o_texto(self):
        partes = urlsplit(redes.endereco_do_x("Bom dia\n#TI"))
        self.assertEqual((partes.netloc, partes.path), ("x.com", "/intent/tweet"))
        self.assertEqual(parse_qs(partes.query)["text"], ["Bom dia\n#TI"])
        self.assertNotIn("+", partes.query)  # Espaço vai como %20

    def test_o_modulo_so_monta_texto_e_endereco(self):
        """Sem navegador controlado e sem internet aqui: o robô do Facebook fica em post_facebook, e a API do X em x_api."""
        with open(os.path.join(os.path.dirname(redes.__file__), "post_redes.py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        importados = {n.name for no in ast.walk(arvore) if isinstance(no, ast.Import) for n in no.names} | {
            no.module for no in ast.walk(arvore) if isinstance(no, ast.ImportFrom)}
        self.assertEqual(importados, {"re", "urllib.parse"})


class TestBotoesDasRedes(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.post_id = cand_db.post_criar(date.today().isoformat(), noticia_titulo="Vazamento expõe contas", noticia_link=LINK,
                                          noticia_resumo="Resumo.", fonte="TI Inside", tema="Segurança digital", texto=POST)

    def tearDown(self):
        self.root.destroy()
        self.ambiente.encerrar()

    def test_abrir_no_x_guarda_a_edicao_e_abre_a_caixa_com_o_resumo(self):
        refs = post_gui.abrir(self.root)
        refs["caixa"].insert("1.0", "Editado agora. ")
        with mock.patch.object(post_gui.webbrowser, "open") as abrir:
            refs["abrir_no_x"]()
        salvo = cand_db.post_obter(self.post_id)
        self.assertTrue(salvo["texto"].startswith("Editado agora."))
        texto_no_x = parse_qs(urlsplit(abrir.call_args.args[0]).query)["text"][0]
        self.assertEqual(texto_no_x, redes.texto_para_x(salvo["texto"]))
        self.assertTrue(texto_no_x.startswith("Editado agora."))
        self.assertIn("Postar", refs["status"].cget("text"))
        self.assertEqual(salvo["status"], post.RASCUNHO)  # Só você sabe se postou
        self.assertFalse(cand_db.meta_obter(f"post_copiado:{date.today().isoformat()}"))  # O X não conta como o post do LinkedIn

    def test_facebook_copia_o_post_inteiro_e_abre_o_site(self):
        refs = post_gui.abrir(self.root)
        with mock.patch.object(post_gui.webbrowser, "open") as abrir:
            refs["copiar_e_abrir_facebook"]()
        abrir.assert_called_once_with(redes.URL_DO_FACEBOOK)
        self.assertEqual(refs["dialogo"].clipboard_get(), POST)
        self.assertIn("Ctrl+V", refs["status"].cget("text"))
        self.assertFalse(cand_db.meta_obter(f"post_copiado:{date.today().isoformat()}"))

    def _na_hora(self):
        return mock.patch.multiple(post_gui, executar_em_thread=lambda f, *a: f(*a), na_ui=lambda f, *a: f(*a))

    def test_postar_no_x_pela_api_vai_sem_link_depois_da_confirmacao(self):
        with mock.patch.object(x_api, "conectado", return_value=True):
            refs = post_gui.abrir(self.root)
        self.assertEqual(refs["botao_postar_no_x"].winfo_manager(), "pack")
        with mock.patch.object(post_gui.messagebox, "askyesno", return_value=True) as pergunta, \
                mock.patch.object(x_api, "publicar", return_value="99") as publicar, self._na_hora():
            refs["postar_no_x"]()
        resumo = redes.texto_para_x(POST, com_link=False)
        publicar.assert_called_once_with(resumo)
        self.assertNotIn(LINK, resumo)
        self.assertIn(resumo, pergunta.call_args.args[1])
        self.assertTrue(cand_db.meta_obter(f"post_x:{date.today().isoformat()}"))  # O automático do X não repete o post do dia
        self.assertIn("Postado", refs["status"].cget("text"))

    def test_sem_login_do_x_o_botao_some_e_sem_confirmar_nada_sai(self):
        refs = post_gui.abrir(self.root)
        self.assertEqual(refs["botao_postar_no_x"].winfo_manager(), "")
        with mock.patch.object(post_gui.messagebox, "askyesno", return_value=False), mock.patch.object(x_api, "publicar") as publicar:
            refs["postar_no_x"]()
        publicar.assert_not_called()

    def test_erro_do_x_aparece_na_tela(self):
        refs = post_gui.abrir(self.root)
        with mock.patch.object(post_gui.messagebox, "askyesno", return_value=True), \
                mock.patch.object(x_api, "publicar", side_effect=x_api.ErroX(x_api.SEM_CREDITOS)), self._na_hora():
            refs["postar_no_x"]()
        self.assertEqual(refs["status"].cget("text"), x_api.SEM_CREDITOS)
        self.assertEqual(refs["botao_postar_no_x"].cget("state"), "normal")

    def test_robo_do_facebook_escreve_e_avisa_quando_esta_pronto(self):
        refs = post_gui.abrir(self.root)
        vistos = []

        def robo(texto, pronto=None):
            vistos.append(texto)
            pronto()
            vistos.append(refs["status"].cget("text"))
            return True, ""
        with mock.patch.object(post_gui.post_facebook, "escrever", side_effect=robo), mock.patch.object(post_gui.webbrowser, "open") as abrir, self._na_hora():
            refs["escrever_no_facebook"]()
        self.assertEqual(vistos[0], POST)
        self.assertIn("clique em Publicar", vistos[1])
        abrir.assert_not_called()
        self.assertIn("Facebook", refs["status"].cget("text"))
        self.assertEqual(refs["botao_facebook"].cget("state"), "normal")

    def test_robo_do_facebook_que_falha_copia_e_abre_o_site(self):
        refs = post_gui.abrir(self.root)
        with mock.patch.object(post_gui.post_facebook, "escrever", return_value=(False, "não achei a caixa de publicação do Facebook")), \
                mock.patch.object(post_gui.webbrowser, "open") as abrir, self._na_hora():
            refs["escrever_no_facebook"]()
        abrir.assert_called_once_with(redes.URL_DO_FACEBOOK)
        self.assertEqual(refs["dialogo"].clipboard_get(), POST)
        texto = refs["status"].cget("text")
        self.assertIn("não achei a caixa", texto)
        self.assertIn("Ctrl+V", texto)

    def test_janela_do_x_guarda_o_client_id_e_a_chave_do_automatico(self):
        refs = post_gui.abrir(self.root)
        janela = refs["janela_do_x"]()
        janela["campo"].insert(0, "  cliente-123 ")
        with mock.patch.object(x_api, "conectar", side_effect=x_api.ErroX("O tempo para autorizar no navegador acabou.")), self._na_hora():
            janela["conectar"]()
        self.assertEqual(config_mgr.get_config()["x_client_id"], "cliente-123")
        self.assertIn("tempo", janela["situacao"].cget("text"))
        janela["caixa_sozinho"].toggle()
        self.assertIs(config_mgr.get_config()["post_x_sozinho"], True)
        janela["janela"].destroy()


if __name__ == "__main__":
    unittest.main()
