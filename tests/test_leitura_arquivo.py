import os
import unittest
from unittest import mock

from PIL import Image

from apoio import AmbienteDeTeste

import modules.ia_cliente as ia
import modules.ia_processing as ia_proc


class TestLeituraDeArquivoDeVaga(unittest.TestCase):
    """Aba 'Arquivo / OCR': com IA a imagem vai direto para a IA; sem IA (ou se ela falhar), usa o OCR."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.imagem = os.path.join(self.ambiente.pasta.name, "vaga.png")
        Image.new("RGB", (400, 200), "white").save(self.imagem)
        self.texto = os.path.join(self.ambiente.pasta.name, "vaga.txt")
        with open(self.texto, "w", encoding="utf-8") as f:
            f.write("Vaga de Dev Python. Envie para rh@acme.com")

    def tearDown(self):
        self.ambiente.encerrar()

    def test_com_ia_a_imagem_nao_passa_pelo_ocr(self):
        dados = {"_texto_completo_ia_": "VAGA SDR - envie para rh@acme.com", "nome_vaga": "SDR"}
        with mock.patch.object(ia, "ia_configurada", return_value=True), \
             mock.patch.object(ia_proc, "extrair_info_vaga_com_ia", return_value=dict(dados)), \
             mock.patch.object(ia_proc, "_ocr_tesseract", side_effect=AssertionError("não deveria usar o OCR")):
            texto, extraidos = ia_proc.ler_arquivo_de_vaga(self.imagem)
        self.assertEqual(texto, "VAGA SDR - envie para rh@acme.com")
        self.assertEqual(extraidos, {"nome_vaga": "SDR"})

    def test_sem_ia_usa_o_ocr(self):
        with mock.patch.object(ia, "ia_configurada", return_value=False), \
             mock.patch.object(ia_proc, "_ocr_tesseract", return_value="texto do OCR") as ocr:
            texto, extraidos = ia_proc.ler_arquivo_de_vaga(self.imagem)
        self.assertEqual((texto, extraidos), ("texto do OCR", None))
        ocr.assert_called_once_with(self.imagem, True)  # Sem IA, avisa se o Tesseract faltar

    def test_se_a_ia_nao_ler_a_imagem_tenta_o_ocr_sem_janelas_de_erro(self):
        with mock.patch.object(ia, "ia_configurada", return_value=True), \
             mock.patch.object(ia_proc, "extrair_info_vaga_com_ia", side_effect=[{"_texto_completo_ia_": ""}, {"nome_vaga": "Dev"}]), \
             mock.patch.object(ia_proc, "_ocr_tesseract", return_value="texto do OCR") as ocr:
            texto, extraidos = ia_proc.ler_arquivo_de_vaga(self.imagem)
        self.assertEqual((texto, extraidos), ("texto do OCR", {"nome_vaga": "Dev"}))
        ocr.assert_called_once_with(self.imagem, False)

    def test_arquivo_de_texto(self):
        with mock.patch.object(ia, "ia_configurada", return_value=False):
            texto, extraidos = ia_proc.ler_arquivo_de_vaga(self.texto)
        self.assertEqual((texto, extraidos), ("Vaga de Dev Python. Envie para rh@acme.com", None))

    def test_sem_tesseract_explica_como_resolver(self):
        import pytesseract
        mensagens = []
        with mock.patch.object(ia_proc, "msg_erro", side_effect=lambda titulo, texto: mensagens.append(texto)), \
             mock.patch.object(pytesseract, "image_to_string", side_effect=pytesseract.TesseractNotFoundError()):
            self.assertEqual(ia_proc._ocr_tesseract(self.imagem), "")
        self.assertIn("API Key do Gemini", mensagens[0])


if __name__ == "__main__":
    unittest.main()
