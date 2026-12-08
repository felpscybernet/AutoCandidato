"""Faxina antes do GitHub (faxina.py): cada teste monta uma pasta de projeto falsa, com configurações, perfil e banco inventados."""
import contextlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest import mock

import apoio  # noqa: F401  (põe a pasta do projeto no caminho)
import faxina

CHAVE_GOOGLE = "AIza" + "Sy" + "B1c2D3e4F5g6H7i8J9k0L1m2N3o4P5q6R"  # Formato de chave do Google, inventada
TOKEN_TELEGRAM = "987654321:" + "AAH" + "x" * 32
# Números e CPF montados em partes: no código-fonte nada aparece inteiro, então o anonimizador e a verificação do próprio repositório
# não mexem nem reclamam deste arquivo
DDD, PARTE_A, PARTE_B = "61", "98765", "4321"
REAL = DDD + PARTE_A + PARTE_B
REAL_FORMATADO = f"({DDD}) {PARTE_A}-{PARTE_B}"
REAL_INTERNACIONAL = f"+55 {DDD} {PARTE_A}-{PARTE_B}"
REAL_SEM_9 = DDD + PARTE_A[1:] + PARTE_B
REAL_SEM_DDD = f"{PARTE_A}-{PARTE_B}"
OUTRO_FORMATADO = f"({DDD}) 98123-" + "4567"
CPF_BOM, CPF_SEM_PONTOS = "529.982." + "247-25", "5299822" + "4725"


class BaseDaFaxina(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="faxina_")
        self.addCleanup(shutil.rmtree, self.pasta, ignore_errors=True)
        cofre = mock.patch.object(faxina, "_cofre_do_windows", return_value=None)  # A linha de comando nunca lê o cofre de verdade
        cofre.start()
        self.addCleanup(cofre.stop)

    def escrever(self, caminho, texto):
        completo = os.path.join(self.pasta, caminho)
        os.makedirs(os.path.dirname(completo), exist_ok=True)
        with open(completo, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)

    def banco(self, destinatarios=(), emails=(), whatsapps=()):
        with contextlib.closing(sqlite3.connect(os.path.join(self.pasta, "candidaturas.db"))) as con:
            con.executescript("CREATE TABLE candidaturas (destinatario TEXT); CREATE TABLE vagas_recebidas (email TEXT, whatsapp TEXT);")
            con.executemany("INSERT INTO candidaturas VALUES (?)", [(d,) for d in destinatarios])
            con.executemany("INSERT INTO vagas_recebidas VALUES (?, ?)", list(zip(emails, whatsapps)) or [])
            con.commit()

    def achados(self, tipo=None, **extras):
        return [a for a in faxina.verificar(self.pasta, **extras) if tipo is None or a.tipo == tipo]


class TestSegredosESeusDados(BaseDaFaxina):
    def test_segredo_das_configuracoes_e_chaves_conhecidas(self):
        self.escrever("config.json", json.dumps({"gemini_api_key": CHAVE_GOOGLE, "ocr_space_api_key": "helloworld"}))
        self.escrever("config.example.json", json.dumps({"ocr_space_api_key": "helloworld"}))  # Chave pública de demonstração
        self.escrever(".gitignore", "config.json\n")
        self.escrever("modules/ia.py", f'CHAVE = "{CHAVE_GOOGLE}"\nOCR = "helloworld"\n')
        self.escrever("modules/bot.py", f'TOKEN = "{TOKEN_TELEGRAM}"\n')
        segredos = self.achados(faxina.SEGREDO)
        self.assertEqual([(a.caminho, a.linha, a.detalhe) for a in segredos],
                         [("modules/bot.py", 1, "token de bot do Telegram"), ("modules/ia.py", 1, "config.json (gemini_api_key)")])
        self.assertTrue(all(CHAVE_GOOGLE not in str(a) and TOKEN_TELEGRAM not in str(a) for a in segredos))  # Nunca aparece inteira

    def test_chave_guardada_no_cofre_do_windows(self):  # 5.0.25: o config.json guarda as chaves vazias, e o valor está no cofre
        self.escrever("config.json", json.dumps({"ocr_space_api_key": "", "gemini_api_key": ""}))
        self.escrever(".gitignore", "config.json\n")
        self.escrever("modules/ocr.py", 'CHAVE = "K8abc12345678"\n')
        cofre = mock.Mock()
        cofre.get_password.side_effect = lambda servico, chave: ("K8abc12345678" if (servico, chave) == (faxina.COFRE_DAS_CONFIGURACOES,
                                                                                                         "ocr_space_api_key") else None)
        segredos = self.achados(faxina.SEGREDO, cofre=cofre)
        self.assertEqual([(a.caminho, a.detalhe) for a in segredos], [("modules/ocr.py", "cofre do Windows (ocr_space_api_key)")])
        self.assertNotIn("K8abc12345678", str(segredos))
        self.assertEqual(self.achados(faxina.SEGREDO), [])  # Sem o cofre (GitHub Actions), uma chave sem formato conhecido passa

    def test_seu_nome_seu_email_e_a_lista_particular(self):
        self.escrever("profiles.json", json.dumps({"Meu": {"seu_nome_completo": "Joana Pereira Lima", "email_usuario": "joana.lima@gmail.com",
                                                           "email_senha": "abcd efgh ijkl mnop"}}))
        self.escrever("faxina_privado.txt", "# Família\nDona Flor\n")
        self.escrever(".gitignore", "profiles.json\nfaxina_privado.txt\n")
        self.escrever("README.md", "Feito por Joana Pereira Lima (joana.lima@gmail.com).\n")
        self.escrever("tests/teste.py", 'MAE = "dona flôr"\nSENHA = "abcd efgh ijkl mnop"\n')
        achados = self.achados()
        self.assertEqual(sorted((a.caminho, a.tipo, a.valor) for a in achados),
                         [("README.md", faxina.SEU_DADO, "J*** P*** L***"), ("README.md", faxina.SEU_DADO, "j***@gmail.com"),
                          ("tests/teste.py", faxina.SEGREDO, "a*** e*** i*** m***"), ("tests/teste.py", faxina.SEU_DADO, "D*** F***")])
        self.escrever("faxina_permitidos.txt", "README.md::Joana Pereira Lima\n")
        self.assertNotIn(("README.md", "J*** P*** L***"), [(a.caminho, a.valor) for a in self.achados()])  # O nome do autor no README pode

    def test_cpf_so_quando_e_valido(self):
        self.escrever("docs/notas.md", f"CPF {CPF_BOM}, outro 111.111.111-11, errado {CPF_BOM[:-1]}6 e sem pontos {CPF_SEM_PONTOS}.\n")
        self.assertEqual([a.valor for a in self.achados(faxina.CPF)], ["***.***.***-25", "*********25"])


class TestContatosReais(BaseDaFaxina):
    def setUp(self):
        super().setUp()
        self.banco(destinatarios=[f"whatsapp:{REAL}", "rh.real@lojareal.com.br"], emails=["vagas@outra-real.com.br"], whatsapps=[""])

    def test_contato_do_banco_em_qualquer_formato(self):
        self.escrever("tests/teste.py", "\n".join((f"A = '{REAL}'", f"B = '{REAL_FORMATADO}'", f"C = '{REAL_INTERNACIONAL}'", f"D = '{REAL_SEM_9}'",
                                                    f"E = 'ligue {REAL_SEM_DDD}'", "F = 'rh.real@lojareal.com.br e Vagas@Outra-Real.com.br'",
                                                    "G = '(61) 90000-1234 e 61944442222'", f"H = '{OUTRO_FORMATADO}'")))
        reais = self.achados(faxina.CONTATO_REAL)
        self.assertEqual([a.linha for a in reais], [1, 2, 3, 4, 5, 6, 6])
        self.assertEqual(self.achados(faxina.AVISO), [])  # Nos testes, número inventado com cara de real não é aviso
        self.assertTrue(all(PARTE_A not in str(a) and "rh.real" not in str(a) for a in reais))

    def test_fora_dos_testes_numero_com_cara_de_real_vira_aviso(self):
        self.escrever("README.md", f"Exemplo: {OUTRO_FORMATADO} ou (61) 90000-1234, contato@empresa-exemplo.com.br e fulano@gmail.com\n")
        avisos = self.achados(faxina.AVISO)
        self.assertEqual(sorted(a.valor for a in avisos), ["(**) *****-**67", "f***@gmail.com"])
        self.assertEqual(self.achados(faxina.CONTATO_REAL), [])

    def test_anonimizar_mantem_o_formato_e_e_estavel(self):
        texto = "\n".join((f"A = '{REAL}'", f"B = '{REAL_FORMATADO}'", f"C = '{REAL_SEM_9}'", f"D = '{REAL_INTERNACIONAL}'",
                           f"E = '{OUTRO_FORMATADO}'", "F = 'rh.real@lojareal.com.br'", "G = '(61) 90000-1234'"))
        self.escrever("tests/teste.py", texto)
        self.escrever("modules/codigo.py", f"# ex.: {REAL}\n")
        trocas = faxina.anonimizar(self.pasta, ["tests"])
        self.assertEqual(trocas, {"tests/teste.py": 6})
        with open(os.path.join(self.pasta, "tests/teste.py"), encoding="utf-8") as arquivo:
            novo = arquivo.read().splitlines()
        a, b, c, d, e, f, g = (re.search(r"'(.*)'", linha).group(1) for linha in novo)
        final = a[-4:]
        self.assertRegex(a, r"^619000\d{5}$")
        self.assertEqual((b, c, d), (f"(61) 90000-{final}", f"610000{final}", f"+55 61 90000-{final}"))  # O mesmo número, com ou sem o 9
        self.assertRegex(e, r"^\(61\) 90000-\d{4}$")
        self.assertNotEqual(e[-4:], final)  # Números diferentes continuam diferentes
        self.assertRegex(f, r"^contato\d{3}@lojareal\.com\.br$")
        self.assertEqual(g, "(61) 90000-1234")  # Já era exemplo
        self.assertEqual(faxina.anonimizar(self.pasta, ["tests"]), {})  # Rodar de novo não muda nada
        with open(os.path.join(self.pasta, "modules/codigo.py"), encoding="utf-8") as arquivo:
            self.assertIn(REAL, arquivo.read())  # Só onde foi pedido
        self.assertEqual(self.achados(faxina.CONTATO_REAL)[0].caminho, "modules/codigo.py")


class TestArquivos(BaseDaFaxina):
    def test_proibidos_e_para_liberar_respeitando_o_gitignore(self):
        self.escrever(".gitignore", "# comentário\n*.db\nsegredos/\n!importante.db\n")
        for caminho in ("candidaturas.db", "importante.db", "dados.sqlite", "backups/copia.txt", "docs/print.png", "segredos/chave.txt", "modules/ok.py"):
            self.escrever(caminho, CHAVE_GOOGLE if "segredos" in caminho else "x")
        achados = {(a.caminho, a.tipo) for a in self.achados()}
        self.assertEqual(achados, {("importante.db", faxina.PROIBIDO), ("dados.sqlite", faxina.PROIBIDO), ("backups/copia.txt", faxina.PROIBIDO),
                                   ("docs/print.png", faxina.LIBERAR)})
        self.escrever("faxina_permitidos.txt", "arquivo docs/*.png\n")
        self.assertNotIn(("docs/print.png", faxina.LIBERAR), {(a.caminho, a.tipo) for a in self.achados()})

    def test_mascarar_nunca_mostra_o_valor_inteiro(self):
        self.assertEqual(faxina.mascarar("joana.lima@gmail.com"), "j***@gmail.com")
        self.assertEqual(faxina.mascarar(REAL_FORMATADO), "(**) *****-**21")
        self.assertEqual(faxina.mascarar(CHAVE_GOOGLE), "AIza********")


class TestLinhaDeComandoEHistorico(BaseDaFaxina):
    def _rodar(self, *argumentos):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = faxina.main([*argumentos, "--pasta", self.pasta])
        return codigo, saida.getvalue()

    def test_verificar_sai_com_erro_so_quando_ha_o_que_resolver(self):
        self.escrever("README.md", f"Projeto limpo. Exemplo: {OUTRO_FORMATADO}\n")
        codigo, texto = self._rodar("--verificar")
        self.assertEqual(codigo, 0)
        self.assertIn("Tudo certo", texto)
        self.assertIn("AVISO (1)", texto)
        self.escrever("modules/bot.py", f'TOKEN = "{TOKEN_TELEGRAM}"\n')
        codigo, texto = self._rodar("--verificar")
        self.assertEqual(codigo, 1)
        self.assertIn("SEGREDO (1)", texto)
        self.assertNotIn(TOKEN_TELEGRAM, texto)

    def test_historico_sem_e_com_git(self):
        codigo, texto = self._rodar("--historico")
        self.assertEqual(codigo, 0)
        self.assertIn("ainda não é um repositório git", texto)
        if not shutil.which("git"):
            self.skipTest("git não instalado")
        git = ["git", "-c", "user.name=Teste", "-c", "user.email=teste@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(git + ["init", "-q"], cwd=self.pasta, check=True)
        self.escrever("modules/bot.py", f'TOKEN = "{TOKEN_TELEGRAM}"\n')
        subprocess.run(git + ["add", "."], cwd=self.pasta, check=True)
        subprocess.run(git + ["commit", "-q", "-m", "primeiro"], cwd=self.pasta, check=True)
        self.escrever("modules/bot.py", "TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')\n")
        subprocess.run(git + ["commit", "-q", "-am", "tira o token"], cwd=self.pasta, check=True)
        self.assertEqual(self._rodar("--verificar")[0], 0)  # Hoje está limpo...
        codigo, texto = self._rodar("--historico")
        self.assertEqual(codigo, 1)  # ...mas o token continua no histórico
        self.assertIn("token de bot do Telegram; commit", texto)
        self.assertIn("git filter-repo", texto)


class TestOProprioRepositorio(unittest.TestCase):
    def test_nada_que_bloqueie_no_que_iria_para_o_github(self):
        """Sem ler os seus dados (é o mesmo que roda no GitHub Actions): chaves, CPF, arquivos proibidos e imagens não liberadas."""
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        bloqueiam = [str(a) for a in faxina.verificar(raiz, com_dados_locais=False) if a.tipo in faxina.BLOQUEIAM]
        self.assertEqual(bloqueiam, [])


if __name__ == "__main__":
    unittest.main()
