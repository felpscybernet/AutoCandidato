"""Indicar a um amigo: em Minha busca e no ícone perto do relógio, '📣 Indicar a um amigo' copia uma mensagem pronta com o link para baixar o
app. A mensagem não anuncia os robôs do WhatsApp e do LinkedIn, que os termos dessas empresas proíbem. Os testes não mexem na área de
transferência de verdade."""
import os
import tkinter
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import customtkinter as ctk

import modules.painel_da_busca as painel
import modules.versao_nova as versao_nova

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestMensagem(unittest.TestCase):
    def test_termina_com_o_link_para_baixar(self):  # No fim, o link fica clicável nas conversas
        self.assertTrue(painel.TEXTO_PARA_INDICAR.endswith(versao_nova.PAGINA))
        self.assertIn("grátis", painel.TEXTO_PARA_INDICAR)

    def test_nao_anuncia_os_robos(self):
        for palavra in ("whatsapp", "linkedin", "robô", "automático"):
            self.assertNotIn(palavra, painel.TEXTO_PARA_INDICAR.lower())


class TestCopiar(unittest.TestCase):
    def test_copia_e_mostra_o_aviso_da_janela(self):
        janela = mock.Mock()
        with mock.patch.object(painel.tema, "mostrar_toast") as toast:
            painel.indicar(janela)
        janela.clipboard_clear.assert_called_once_with()
        janela.clipboard_append.assert_called_once_with(painel.TEXTO_PARA_INDICAR)
        toast.assert_called_once()

    def test_pelo_icone_usa_o_aviso_do_windows(self):  # Com a janela escondida, o aviso do canto da janela não apareceria
        janela, avisar = mock.Mock(), mock.Mock()
        with mock.patch.object(painel.tema, "mostrar_toast") as toast:
            painel.indicar(janela, avisar=avisar)
        avisar.assert_called_once()
        toast.assert_not_called()
        janela.clipboard_append.assert_called_once_with(painel.TEXTO_PARA_INDICAR)

    def test_o_icone_perto_do_relogio_tem_a_opcao(self):
        with open(os.path.join(RAIZ, "main_app.py"), encoding="utf-8") as arquivo:
            codigo = arquivo.read()
        self.assertIn('("📣 Indicar a um amigo", lambda: painel_da_busca.indicar(root, avisar=bandeja.avisar))', codigo)


class TestMinhaBusca(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_tem_o_botao(self):
        refs = painel.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        textos = [b.cget("text") for quadro in refs["dialogo"].winfo_children() if isinstance(quadro, ctk.CTkFrame)
                  for b in quadro.winfo_children() if isinstance(b, ctk.CTkButton)]
        self.assertIn("📣 Indicar a um amigo", textos)
        self.assertIn("📄 Salvar em PDF", textos)


if __name__ == "__main__":
    unittest.main()
