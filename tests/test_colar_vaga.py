"""Ctrl+V na página 'Analisar vaga': a imagem copiada no WhatsApp (sem salvar o arquivo) ou o texto copiado."""
import base64
import io
import os
import tempfile
import tkinter
import unittest
from types import SimpleNamespace
from unittest import mock

import customtkinter as ctk
from PIL import Image

from apoio import AmbienteDeTeste

import main_app
import modules.ia_processing as ia_proc


def _imagem(largura=1080, altura=1350):
    return Image.new("RGB", (largura, altura), "white")


class TestLerAreaDeTransferencia(unittest.TestCase):
    def setUp(self):
        self.refs = dict(ia_proc._refs)
        self.root = mock.MagicMock()
        ia_proc._refs["root"] = self.root
        self.pasta = tempfile.TemporaryDirectory()

    def tearDown(self):
        ia_proc._refs.clear()
        ia_proc._refs.update(self.refs)
        self.pasta.cleanup()

    def _copiado(self, conteudo, texto=None):
        """conteudo: o que o PIL encontra (imagem, lista de arquivos ou None); texto: o texto copiado."""
        if texto is None:
            self.root.clipboard_get.side_effect = tkinter.TclError("CLIPBOARD selection doesn't exist")
        else:
            self.root.clipboard_get.return_value = texto
        return mock.patch("PIL.ImageGrab.grabclipboard", return_value=conteudo)

    def test_imagem_copiada_no_whatsapp(self):
        imagem = _imagem()
        with self._copiado(imagem):
            self.assertEqual(ia_proc.ler_area_de_transferencia(), ("imagem", imagem))

    def test_arquivo_de_imagem_copiado_no_explorer(self):
        caminho = os.path.join(self.pasta.name, "vaga.png")
        _imagem(300, 200).save(caminho)
        with self._copiado([caminho]):
            tipo, imagem = ia_proc.ler_area_de_transferencia()
        self.assertEqual((tipo, imagem.size), ("imagem", (300, 200)))

    def test_texto_copiado(self):
        with self._copiado(None, "Vaga de auxiliar: rh@loja.com.br"):
            self.assertEqual(ia_proc.ler_area_de_transferencia(), ("texto", "Vaga de auxiliar: rh@loja.com.br"))
            self.assertEqual(ia_proc.ler_area_de_transferencia(com_texto=False), (None, None))

    def test_nada_que_sirva(self):
        with self._copiado(None):
            self.assertEqual(ia_proc.ler_area_de_transferencia(), (None, None))
        with self._copiado([os.path.join(self.pasta.name, "planilha.xlsx")], "   "):
            self.assertEqual(ia_proc.ler_area_de_transferencia(), (None, None))


class TestCtrlVNaPaginaAnalisarVaga(unittest.TestCase):
    """A página de verdade, numa janela escondida: o atalho, o botão e a análise em segundo plano."""

    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.refs = dict(ia_proc._refs)
        self.pagina = ctk.CTkFrame(self.root)
        main_app.criar_pagina_vaga(self.pagina, self.root)
        main_app._ui["pagina_atual"] = "vaga"
        self.para_a_ia, self.na_tela = [], []

        def extrair(texto, placeholders, imagem_base64=None, mime_type="image/jpeg", solicitar_resumo=False):
            self.para_a_ia.append(texto if imagem_base64 is None else (imagem_base64, mime_type))
            return {"nome_vaga": "Auxiliar"}
        self._patches = [mock.patch.object(ia_proc.ia, "ia_configurada", return_value=True),
                         mock.patch.object(ia_proc, "extrair_info_vaga_com_ia", side_effect=extrair),
                         mock.patch.object(ia_proc, "executar_em_thread", side_effect=lambda funcao: funcao()),
                         mock.patch.object(ia_proc, "na_ui", side_effect=lambda funcao, *args: self.na_tela.append(args)),
                         mock.patch.object(ia_proc, "messagebox")]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        main_app._ui.pop("pagina_atual", None)
        self.pagina.destroy()
        ia_proc._refs.clear()
        ia_proc._refs.update(self.refs)
        self.ambiente.encerrar()

    def _ctrl_v(self, copiado, widget=None):
        with mock.patch.object(ia_proc, "ler_area_de_transferencia", return_value=copiado):
            return main_app._ao_apertar_ctrl_v(SimpleNamespace(widget=widget or self.root))

    def test_atalho_registrado_na_janela(self):
        self.assertTrue(self.root.bind_all("<Control-v>"))
        self.assertTrue(self.root.bind_all("<Control-V>"))  # Caps Lock ligado

    def test_imagem_colada_vai_reduzida_para_a_ia(self):
        self.assertEqual(self._ctrl_v(("imagem", _imagem(3000, 1500))), "break")
        imagem_b64, mime = self.para_a_ia[0]
        self.assertEqual(mime, "image/jpeg")
        with Image.open(io.BytesIO(base64.b64decode(imagem_b64))) as enviada:
            self.assertEqual(enviada.size, (2000, 1000))
        self.assertEqual(ia_proc._ref("abas_vaga").get(), "Imagem (IA)")
        self.assertIn("imagem colada (3000x1500)", ia_proc._ref("label_status_analise_img").cget("text"))

    def test_nao_comeca_outra_analise_por_cima(self):
        self._ctrl_v(("imagem", _imagem()))
        self.assertEqual(ia_proc._ref("btn_colar_analise_img").cget("state"), "disabled")  # Até a IA responder
        self._ctrl_v(("imagem", _imagem()))
        self.assertEqual(len(self.para_a_ia), 1)

    def test_texto_colado_fora_de_um_campo_vai_para_a_aba_texto(self):
        self.assertEqual(self._ctrl_v(("texto", "Vaga: rh@loja.com.br")), "break")
        self.assertEqual(ia_proc._ref("abas_vaga").get(), "Texto colado")
        self.assertEqual(ia_proc._ref("text_area_colar").get("1.0", "end").strip(), "Vaga: rh@loja.com.br")
        self.assertEqual(self.para_a_ia, ["Vaga: rh@loja.com.br"])

    def test_dentro_de_um_campo_de_texto_o_texto_cola_normalmente(self):
        campo = ia_proc._ref("text_area_colar")._textbox  # O tkinter.Text dentro do CTkTextbox
        self.assertIsNone(self._ctrl_v((None, None), widget=campo))  # O próprio campo cola o texto
        self.assertEqual(self._ctrl_v(("imagem", _imagem()), widget=campo), "break")  # Imagem não cabe num campo de texto
        self.assertEqual(len(self.para_a_ia), 1)

    def test_fora_da_pagina_analisar_vaga_nao_faz_nada(self):
        main_app._ui["pagina_atual"] = "manual"
        self.assertIsNone(self._ctrl_v(("imagem", _imagem())))
        self.assertEqual(self.para_a_ia, [])

    def test_nada_copiado_explica_como_copiar_no_whatsapp(self):
        self.assertEqual(self._ctrl_v((None, None)), "break")
        self.assertIn("WhatsApp", ia_proc.messagebox.showinfo.call_args.args[1])

    def test_botao_colar(self):
        with mock.patch.object(ia_proc, "ler_area_de_transferencia", return_value=("imagem", _imagem())):
            ia_proc._ref("btn_colar_analise_img").invoke()
        self.assertEqual(len(self.para_a_ia), 1)


if __name__ == "__main__":
    unittest.main()
