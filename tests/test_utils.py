import io
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules import utils


class TestExtracao(unittest.TestCase):
    def test_extrai_emails_unicos_em_minusculas(self):
        texto = "Envie para RH@Empresa.com.br ou rh@empresa.com.br. Dúvidas: vagas@tech.io."
        self.assertEqual(utils.extrair_emails(texto), ["rh@empresa.com.br", "vagas@tech.io"])
        self.assertEqual(utils.extrair_email(texto), "rh@empresa.com.br")

    def test_sem_email(self):
        self.assertIsNone(utils.extrair_email("sem contato"))
        self.assertEqual(utils.extrair_emails(None), [])

    def test_telefones_brasileiros(self):
        casos = {
            "Ligue (11) 90000-2856": "11900002856",
            "WhatsApp +55 11 90000-2856": "11900002856",
            "Fixo: 11 3456-7890": "1134567890",
            "5511900002856": "11900002856",
            "Cel 21 9 0000 2856": "21900002856",  # Com espaços no meio
        }
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(utils.extrair_telefone(texto), esperado)

    def test_nao_confunde_cep_com_telefone(self):
        self.assertIsNone(utils.extrair_telefone("CEP 01310-100, São Paulo"))

    def test_normalizar_telefone_invalido(self):
        self.assertIsNone(utils.normalizar_telefone("123"))
        self.assertIsNone(utils.normalizar_telefone(None))

    def test_placeholders_ignoram_dados_do_perfil(self):
        texto = "Olá {nome_empresa}, vaga {nome_vaga}. {seu_nome_completo} {nome_vaga}"
        self.assertEqual(utils.encontrar_placeholders(texto), ["nome_empresa", "nome_vaga"])

    def test_contem_palavra_inteira_sem_acentos(self):
        self.assertTrue(utils.contem_palavra("Vaga para Técnico em Informática", "tecnico"))
        self.assertTrue(utils.contem_palavra("Experiência com Java e SQL", "java"))
        self.assertFalse(utils.contem_palavra("Experiência com JavaScript", "java"))

    def test_linha_unica(self):
        self.assertEqual(utils.linha_unica("Prezados,\n\n  equipe\tRH "), "Prezados, equipe RH")


class TestLogEnvios(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.pasta.name, "log.csv")

    def tearDown(self):
        self.pasta.cleanup()

    def test_salvar_e_ler(self):
        utils.salvar_log_envio(self.log, "a@b.com", "Assunto\ncom quebra", "Modelo", "Sucesso", perfil="Principal")
        utils.salvar_log_envio(self.log, "c@d.com", "Outro", "Modelo", "Falha", "erro, com vírgula")
        registros = utils.ler_log_envios(self.log)
        self.assertEqual(len(registros), 2)
        self.assertEqual(registros[0]["assunto"], "Assunto com quebra")
        self.assertEqual(registros[1]["detalhe"], "erro, com vírgula")

    def test_ultimo_envio_com_sucesso_ignora_falhas(self):
        utils.salvar_log_envio(self.log, "a@b.com", "x", "m", "Falha")
        self.assertIsNone(utils.ultimo_envio_com_sucesso(self.log, "a@b.com"))
        utils.salvar_log_envio(self.log, "a@b.com", "x", "m", "Sucesso")
        self.assertIsNotNone(utils.ultimo_envio_com_sucesso(self.log, "A@B.COM"))

    def test_migrar_log_legado(self):
        legado = ("Para: rh@x.com | Assunto: Prezados,\n\nTexto longo\n\nAtenciosamente,\nFulano | Modelo: Padrão | Status: Sucesso | Data: 2025-07-09 20:00:43\n"
                  "Para: y@z.com | Assunto: Vaga | Modelo: Padrão | Status: Falha (senha errada) | Data: 2025-07-10 10:00:00\n")
        with open(self.log, "w", encoding="utf-8") as f:
            f.write(legado)
        self.assertTrue(utils.migrar_log_legado(self.log))
        registros = utils.ler_log_envios(self.log)
        self.assertEqual([r["destinatario"] for r in registros], ["rh@x.com", "y@z.com"])
        self.assertEqual(registros[0]["assunto"], "Prezados, Texto longo Atenciosamente, Fulano")
        self.assertEqual((registros[1]["status"], registros[1]["detalhe"]), ("Falha", "senha errada"))
        self.assertTrue(any(n.endswith(".bak") for n in os.listdir(self.pasta.name)))
        self.assertFalse(utils.migrar_log_legado(self.log))  # Já está no formato novo


class TestDominios(unittest.TestCase):
    def test_empresa_pelo_email(self):
        self.assertEqual(utils.empresa_pelo_email("vagas@opah.com.br"), "Opah")
        self.assertEqual(utils.empresa_pelo_email("rh@talentos.minha-empresa.com"), "Minha Empresa")
        self.assertEqual(utils.empresa_pelo_email("fulano@gmail.com"), "")
        self.assertEqual(utils.empresa_pelo_email("invalido"), "")

    def test_dominio_base(self):
        self.assertEqual(utils.dominio_base("rh.empresa.com.br"), "empresa.com.br")
        self.assertEqual(utils.dominio_base("mail.empresa.com"), "empresa.com")
        self.assertEqual(utils.dominio_base("empresa.io"), "empresa.io")

    def test_converter_data(self):
        self.assertEqual(utils.converter_data("2026-10-24 08:30:00").hour, 8)
        self.assertIsNone(utils.converter_data("24/10/2026"))
        self.assertIsNone(utils.converter_data(None))


if __name__ == "__main__":
    unittest.main()


class TestGiroDoLog(unittest.TestCase):
    """Em 06/11/2026 o log passou de 1 MB, o app o apagou ao abrir e levou junto o motivo da falha do post de 05/11. Agora o anterior fica."""

    def test_log_grande_vira_o_anterior(self):

        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "autocandidato.log")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                arquivo.write("a" * 50)
            self.assertFalse(utils.girar_log(caminho, limite=100))  # Pequeno: continua o mesmo arquivo
            self.assertFalse(os.path.exists(caminho + ".1"))
            with open(caminho, "a", encoding="utf-8") as arquivo:
                arquivo.write("b" * 100)
            self.assertTrue(utils.girar_log(caminho, limite=100))
            self.assertFalse(os.path.exists(caminho))
            with open(caminho + ".1", encoding="utf-8") as arquivo:
                self.assertEqual(arquivo.read(), "a" * 50 + "b" * 100)
            with open(caminho, "w", encoding="utf-8") as arquivo:
                arquivo.write("c" * 150)
            self.assertTrue(utils.girar_log(caminho, limite=100))  # O .1 mais velho dá lugar ao novo
            with open(caminho + ".1", encoding="utf-8") as arquivo:
                self.assertEqual(arquivo.read(), "c" * 150)

    def test_sem_log_nada_acontece(self):

        with tempfile.TemporaryDirectory() as pasta:
            self.assertFalse(utils.girar_log(os.path.join(pasta, "autocandidato.log")))


class TestSemDestino(unittest.TestCase):
    """O guardião e a conferência abrem o app com a saída no NUL. O app não via isso como "sem saída" e ficava dias sem escrever no autocandidato.log."""

    def test_fluxos_que_nao_tem_para_onde_escrever(self):
        self.assertTrue(utils.sem_destino(None))
        self.assertFalse(utils.sem_destino(io.StringIO()))  # Captura de teste: alguém pôs de propósito
        with tempfile.TemporaryDirectory() as pasta, open(os.path.join(pasta, "saida.txt"), "w", encoding="utf-8") as arquivo:
            self.assertFalse(utils.sem_destino(arquivo))  # Arquivo de verdade (o log ou um redirecionamento)

    @unittest.skipUnless(sys.platform == "win32", "o NUL só se confunde com terminal no Windows")
    def test_o_app_aberto_com_a_saida_no_nul_se_ve_sem_destino(self):
        with tempfile.TemporaryDirectory() as pasta:
            resposta = os.path.join(pasta, "resposta.txt")
            codigo = ("import sys; sys.path.insert(0, sys.argv[1]); from modules import utils\n"
                      "open(sys.argv[2], 'w').write(str((utils.sem_destino(sys.stdout), utils.sem_destino(sys.stderr))))")
            raiz = os.path.dirname(os.path.dirname(os.path.abspath(utils.__file__)))
            nul = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x00000008)  # DETACHED_PROCESS: sem console, como o guardião
            subprocess.run([sys.executable, "-c", codigo, raiz, resposta], timeout=60, **nul)
            with open(resposta, encoding="utf-8") as f:
                self.assertEqual(f.read(), "(True, True)")
            subprocess.run([sys.executable, "-c", codigo, raiz, resposta], timeout=60, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            with open(resposta, encoding="utf-8") as f:
                self.assertEqual(f.read(), "(False, False)")  # Cano (como o motor e os testes): não é o NUL

    def test_o_main_app_usa_a_prova_para_ligar_a_saida_ao_log(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main_app.py"), encoding="utf-8") as f:
            codigo = f.read()
        trecho = codigo[codigo.index("def _redirecionar_saida_sem_console"):codigo.index("if \"--guardiao\" in sys.argv")]
        self.assertIn("sem_destino(sys.stdout)", trecho)
        self.assertIn("sys.stdout = arquivo if sem_destino(sys.stdout) else sys.stdout", trecho)
        self.assertIn("sys.stderr = arquivo if sem_destino(sys.stderr) else sys.stderr", trecho)
