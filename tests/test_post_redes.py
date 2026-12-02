"""O post do dia no X e no Facebook: o resumo cabe no X, o link e as hashtags vão junto, e quem publica é sempre você."""
import ast
import os
import tkinter
import unittest
from datetime import date
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.post_gui as post_gui
import modules.post_linkedin as post
import modules.post_redes as redes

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

    def test_x_e_facebook_sem_robo_e_sem_internet(self):
        """Quem publica no X e no Facebook é você: o módulo só monta texto e endereço, sem navegador controlado e sem chamar a internet."""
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


if __name__ == "__main__":
    unittest.main()
