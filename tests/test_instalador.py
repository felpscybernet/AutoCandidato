"""O instalador para outras pessoas: o .spec não embute dados, o .iss instala sem administrador e não apaga dados ao desinstalar, o
executável se confere sozinho e, ao desinstalar, só sai o atalho e as tarefas do Windows que apontam para o programa instalado."""
import ast
import importlib.util
import os
import re
import tempfile
import unittest
from unittest import mock

import apoio  # noqa: F401 (põe a pasta do app no caminho do Python)

import modules.diagnostico as diagnostico
import modules.inicio_windows as inicio_windows
import modules.relatorios as relatorios

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAMA = r"D:\Programas\AutoCandidato\AutoCandidato.exe"


def _ler(*partes, encoding="utf-8"):
    with open(os.path.join(RAIZ, *partes), encoding=encoding) as arquivo:
        return arquivo.read()

def _gerador():
    especificacao = importlib.util.spec_from_file_location("gerar_instalador", os.path.join(RAIZ, "scripts", "gerar_instalador.py"))
    modulo = importlib.util.module_from_spec(especificacao)
    especificacao.loader.exec_module(modulo)
    return modulo


class TestArquivosDoInstalador(unittest.TestCase):
    def test_spec_gera_a_pasta_do_programa_sem_nenhum_dado(self):
        texto = _ler("AutoCandidato.spec")
        ast.parse(texto)
        self.assertIn("COLLECT(", texto)
        self.assertIn("collect_data_files('selenium')", texto)
        self.assertIn("'pystray._win32'", texto)
        self.assertIn("+ programas", texto)
        codigo = [linha for linha in texto.splitlines() if not linha.strip().startswith("#")]
        self.assertFalse([linha for linha in codigo if re.search(r"\.(json|db|csv|pdf)\b", linha)])

    def test_spec_poe_no_pacote_o_que_so_e_carregado_pelo_nome(self):
        """As funções do celular e os bancos do simulado são importados por texto: sem a lista do spec o instalador levava a página do celular vazia."""
        linha = next(l for l in _ler("AutoCandidato.spec").splitlines() if l.startswith("programas = "))
        escopo = {"os": os, "SPECPATH": RAIZ}
        exec(linha, escopo)
        import modules.celular_telas as celular_telas
        import modules.simulado_certificacao as simulado_certificacao
        esperados = {f"modules.{n}" for n in (*celular_telas.ADAPTADORES, *(f"cert_{i}" for i in simulado_certificacao.ORDEM))}
        self.assertGreater(len(esperados), 60)
        self.assertEqual(esperados - set(escopo["programas"]), set())
        self.assertNotIn("modules.__init__", escopo["programas"])

    def test_iss_instala_sem_administrador_e_desinstalar_nao_apaga_dados(self):
        texto = _ler("instalador", "AutoCandidato.iss", encoding="utf-8-sig")
        self.assertIn("PrivilegesRequired=lowest", texto)
        self.assertIn(r"DefaultDirName={localappdata}\Programs\AutoCandidato", texto)
        self.assertNotIn("[UninstallDelete]", texto)
        self.assertIn('Parameters: "--limpar-ao-desinstalar"', texto)
        mutex = re.search(r'^MUTEX_DO_INSTALADOR = "([^"]+)"', _ler("main_app.py"), re.MULTILINE).group(1)
        self.assertIn(f"AppMutex={mutex}", texto)

    def test_main_app_atende_o_instalador_antes_de_abrir_a_janela(self):
        texto = _ler("main_app.py")
        janela = texto.index("import customtkinter")
        self.assertLess(texto.index('"--limpar-ao-desinstalar" in sys.argv'), janela)
        self.assertLess(texto.index('"--conferir-pacotes" in sys.argv'), janela)

    def test_gerador_le_a_versao_do_app(self):
        self.assertEqual(_gerador().versao(), re.search(r'^APP_VERSAO = "([^"]+)"', _ler("main_app.py"), re.MULTILINE).group(1))

    def test_gerador_recusa_dados_pessoais_na_pasta_do_programa(self):
        with tempfile.TemporaryDirectory() as pasta:
            for relativo in ("AutoCandidato.exe", os.path.join("_internal", "base_library.zip"), "config.json", os.path.join("x", "candidaturas.db")):
                os.makedirs(os.path.dirname(os.path.join(pasta, relativo)), exist_ok=True)
                open(os.path.join(pasta, relativo), "w").close()
            self.assertEqual(_gerador().dados_pessoais_em(pasta), ["config.json", os.path.join("x", "candidaturas.db")])


class TestConferenciaDoExecutavel(unittest.TestCase):
    def test_grava_o_relatorio_e_falha_sem_o_que_e_obrigatorio(self):
        cofre = type("WinVaultKeyring", (), {})()
        with tempfile.TemporaryDirectory() as pasta, mock.patch("keyring.get_keyring", return_value=cofre):
            relatorio = os.path.join(pasta, "conferencia.txt")
            with mock.patch.object(diagnostico, "verificar_componente", side_effect=lambda m, d, o: (diagnostico.OK, d, "funcionando")):
                self.assertEqual(diagnostico.conferir_pacotes(relatorio), 0)
            with open(relatorio, encoding="utf-8") as arquivo:
                texto = arquivo.read()
            self.assertIn("cofre de senhas\tWinVaultKeyring", texto)
            self.assertIn("selenium-manager.exe\tpresente", texto)
            falha = lambda m, d, o: (diagnostico.ERRO if m == "yagmail" else diagnostico.OK, d, "")
            with mock.patch.object(diagnostico, "verificar_componente", side_effect=falha):
                self.assertEqual(diagnostico.conferir_pacotes(relatorio), 1)

    def test_falha_se_uma_funcao_do_celular_ou_um_banco_ficou_de_fora(self):
        cofre = type("WinVaultKeyring", (), {})()
        for faltando in ("celular_painel", "cert_itil4"):
            falha = lambda m, d, o, faltando=faltando: (diagnostico.ERRO if m == f"modules.{faltando}" else diagnostico.OK, d, "")
            with tempfile.TemporaryDirectory() as pasta, mock.patch("keyring.get_keyring", return_value=cofre), \
                    mock.patch.object(diagnostico, "verificar_componente", side_effect=falha):
                relatorio = os.path.join(pasta, "conferencia.txt")
                self.assertEqual(diagnostico.conferir_pacotes(relatorio), 1)
                with open(relatorio, encoding="utf-8") as arquivo:
                    self.assertIn(f"funções do celular e bancos do simulado\tnão carregam: {faltando}", arquivo.read())

    def test_sem_o_cofre_do_windows_falha(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch("keyring.get_keyring", return_value=object()), \
                mock.patch.object(diagnostico, "verificar_componente", side_effect=lambda m, d, o: (diagnostico.OK, d, "")):
            self.assertEqual(diagnostico.conferir_pacotes(os.path.join(pasta, "conferencia.txt")), 1)


class TestDesinstalar(unittest.TestCase):
    def _limpar(self, respostas):
        def responder(comando):
            return next((alvo for trecho, alvo in respostas.items() if trecho in comando), "")
        with mock.patch.object(inicio_windows, "ligado", return_value=True), mock.patch.object(inicio_windows, "desligar") as desligar, \
                mock.patch.object(inicio_windows, "_perguntar_ao_powershell", side_effect=responder), \
                mock.patch.object(inicio_windows.subprocess, "run") as rodar:
            tirados = inicio_windows.limpar_ao_desinstalar(PROGRAMA)
        return tirados, desligar, rodar

    def test_tira_so_o_que_aponta_para_o_programa_instalado(self):
        outra_copia = r"D:\projetos\app\.venv2\Scripts\pythonw.exe"
        tirados, desligar, rodar = self._limpar({"CreateShortcut": PROGRAMA.lower(), inicio_windows.NOME_DA_TAREFA: outra_copia,
                                                 inicio_windows.NOME_DA_TAREFA_DE_ENTRAR: f'"{PROGRAMA}"'})
        self.assertEqual(tirados, [inicio_windows.NOME_DO_ATALHO, inicio_windows.NOME_DA_TAREFA_DE_ENTRAR])
        desligar.assert_called_once_with()
        self.assertEqual([c.args[0] for c in rodar.call_args_list], [["schtasks", "/Delete", "/TN", inicio_windows.NOME_DA_TAREFA_DE_ENTRAR, "/F"]])

    def test_atalho_e_tarefas_de_outra_copia_ficam(self):
        tirados, desligar, rodar = self._limpar({"CreateShortcut": r"D:\projetos\app\.venv2\Scripts\pythonw.exe"})
        self.assertEqual(tirados, [])
        desligar.assert_not_called()
        rodar.assert_not_called()


class TestPortfolioNoAppEmpacotado(unittest.TestCase):
    def test_sem_a_pasta_do_codigo_o_relatorio_nao_quebra(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(relatorios, "RAIZ", pasta):
            self.assertEqual((relatorios._modulos(), relatorios._testes()), ([], (0, 0)))


if __name__ == "__main__":
    unittest.main()
