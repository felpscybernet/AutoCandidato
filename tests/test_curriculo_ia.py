import os
import time
import unittest
import zipfile

from apoio import AmbienteDeTeste

import modules.curriculo_ia as curriculo_ia


def _pdf_minimo(texto):
    """Gera um PDF válido de uma página com o texto informado (sem bibliotecas externas)."""
    conteudo = f"BT /F1 12 Tf 72 720 Td ({texto}) Tj ET".encode("latin-1")
    objetos = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length " + str(len(conteudo)).encode() + b" >>\nstream\n" + conteudo + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    saida, posicoes = b"%PDF-1.4\n", []
    for numero, objeto in enumerate(objetos, start=1):
        posicoes.append(len(saida))
        saida += f"{numero} 0 obj\n".encode() + objeto + b"\nendobj\n"
    inicio_xref = len(saida)
    saida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    saida += b"".join(f"{p:010d} 00000 n \n".encode() for p in posicoes)
    saida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio_xref}\n%%EOF".encode()
    return saida


VAGA = """Vaga: Desenvolvedor Python Pleno. Requisitos: Python, Django, PostgreSQL, Docker e APIs REST.
Desejável: AWS e testes automatizados. Envie o currículo para rh@empresa.com."""


class TestCompatibilidadeLocal(unittest.TestCase):
    def test_palavras_chave_ignoram_termos_genericos(self):
        chaves = curriculo_ia.palavras_chave(VAGA)
        for termo in ("python", "django", "postgresql", "docker"):
            self.assertIn(termo, chaves)
        for generico in ("vaga", "requisitos", "envie", "curriculo", "pleno", "rh", "empresa.com"):
            self.assertNotIn(generico, chaves)  # Termos genéricos, cargo/senioridade e o e-mail de contato

    def test_ignora_nome_da_empresa(self):
        texto = "Vaga na Acme Tecnologia: Python e SQL. A Acme oferece home office."
        self.assertNotIn("acme", curriculo_ia.palavras_chave(texto, termos_ignorados=["Acme Tecnologia"]))
        self.assertIn("acme", curriculo_ia.palavras_chave(texto))

    def test_nota_maior_para_curriculo_aderente(self):
        aderente = "Desenvolvedor com 3 anos de Python, Django, APIs REST, PostgreSQL, Docker e testes automatizados na AWS."
        distante = "Vendedor com experiência em atendimento ao cliente, metas comerciais e negociação."
        nota_alta = curriculo_ia.nota_compatibilidade_local(aderente, VAGA)
        nota_baixa = curriculo_ia.nota_compatibilidade_local(distante, VAGA)
        self.assertGreater(nota_alta["nota"], 60)
        self.assertLess(nota_baixa["nota"], 20)
        self.assertIn("python", nota_alta["pontos_fortes"])
        self.assertIn("django", nota_baixa["lacunas"])
        self.assertEqual(nota_alta["fonte"], "local")

    def test_plural_conta_como_mesma_palavra(self):
        self.assertEqual(curriculo_ia.nota_compatibilidade_local("Experiência com sistema ERP", "Sistemas ERP")["nota"], 100)

    def test_texto_insuficiente(self):
        self.assertIsNone(curriculo_ia.nota_compatibilidade_local("", VAGA)["nota"])

    def test_sem_ia_usa_estimativa_local(self):
        ambiente = AmbienteDeTeste()  # Desliga o Gemini
        try:
            self.assertEqual(curriculo_ia.calcular_compatibilidade("Python Django", VAGA)["fonte"], "local")
        finally:
            ambiente.encerrar()


class TestTextoCurriculo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pasta = self.ambiente.pasta.name

    def tearDown(self):
        self.ambiente.encerrar()

    def test_le_pdf(self):
        caminho = os.path.join(self.pasta, "cv.pdf")
        with open(caminho, "wb") as f:
            f.write(_pdf_minimo("Experiencia com Python e Django"))
        self.assertIn("Python e Django", curriculo_ia.obter_texto_curriculo(caminho))

    def test_le_docx(self):
        caminho = os.path.join(self.pasta, "cv.docx")
        with zipfile.ZipFile(caminho, "w") as z:
            z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Analista de Dados</w:t></w:r></w:p>"
                                            "<w:p><w:r><w:t>SQL &amp; Power BI</w:t></w:r></w:p></w:body></w:document>")
        self.assertEqual(curriculo_ia.obter_texto_curriculo(caminho), "Analista de Dados\nSQL & Power BI")

    def test_cache_relido_quando_arquivo_muda(self):
        caminho = os.path.join(self.pasta, "cv.txt")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("versão 1")
        self.assertEqual(curriculo_ia.obter_texto_curriculo(caminho), "versão 1")
        time.sleep(0.05)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("versão 2 atualizada")
        self.assertEqual(curriculo_ia.obter_texto_curriculo(caminho), "versão 2 atualizada")

    def test_arquivo_inexistente(self):
        with self.assertRaises(FileNotFoundError):
            curriculo_ia.obter_texto_curriculo(os.path.join(self.pasta, "nao_existe.pdf"))


if __name__ == "__main__":
    unittest.main()
