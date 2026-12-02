"""O que vai para o GitHub: nada de segredo ou dado pessoal nos textos, e a documentação acompanhando o código."""
import glob
import os
import re
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXTOS = ("README.md", "CONTRIBUTING.md", "docs/contexto_para_ia.md", "config.example.json", "profiles.example.json")
SEGREDOS = (("chave do Gemini", r"AIza[0-9A-Za-z_-]{20,}"), ("chave do Claude", r"sk-ant-[0-9A-Za-z_-]{10,}"), ("token do Telegram", r"\b\d{8,12}:[0-9A-Za-z_-]{30,}\b"), ("token do GitHub", r"gh[pousr]_[0-9A-Za-z]{20,}"),
            ("caminho da sua máquina", r"(?i)\b[cd]:\\\\?users\\|\\\\projetos\\"), ("telefone", r"\(?\b61\)?\s?9\d{4}-?\d{4}\b"))


def _ler(relativo):
    with open(os.path.join(RAIZ, relativo), encoding="utf-8") as arquivo:
        return arquivo.read()


class TestDocumentacao(unittest.TestCase):
    def test_nada_de_segredo_nos_textos(self):
        for relativo in TEXTOS:
            texto = _ler(relativo)
            for nome, padrao in SEGREDOS:
                self.assertIsNone(re.search(padrao, texto), f"{nome} em {relativo}")

    def test_nada_de_email_pessoal_nos_textos(self):
        for relativo in TEXTOS:
            for email in re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", _ler(relativo)):
                self.assertTrue(email.endswith(("exemplo.com", "example.com", "anthropic.com")) or email.startswith("seu_email@"), f"{email} em {relativo}")

    def test_todo_modulo_aparece_no_readme(self):
        readme = _ler("README.md")
        faltam = [os.path.basename(c) for c in glob.glob(os.path.join(RAIZ, "modules", "*.py")) if os.path.basename(c) not in readme and not c.endswith("__init__.py")]
        self.assertEqual(faltam, [])

    def test_todo_modulo_diz_para_que_serve(self):
        import ast
        sem_descricao = [os.path.basename(c) for c in glob.glob(os.path.join(RAIZ, "modules", "*.py"))
                         if not c.endswith("__init__.py") and not ast.get_docstring(ast.parse(_ler(os.path.relpath(c, RAIZ))))]
        self.assertEqual(sem_descricao, [])


if __name__ == "__main__":
    unittest.main()
