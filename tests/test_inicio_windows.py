"""Abrir junto com o Windows: o atalho fica numa pasta temporária nos testes, nunca na pasta Inicializar de verdade."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import apoio  # Põe a pasta do app no caminho de importação
import modules.inicio_windows as inicio


class TestAbrirComOWindows(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.ambiente = mock.patch.dict(os.environ, {"APPDATA": self.pasta.name})
        self.ambiente.start()

    def tearDown(self):
        self.ambiente.stop()
        self.pasta.cleanup()

    def test_o_atalho_fica_na_pasta_inicializar_do_usuario(self):
        self.assertTrue(inicio.caminho_do_atalho().startswith(self.pasta.name))
        self.assertIn(os.path.join("Start Menu", "Programs", "Startup"), inicio.caminho_do_atalho())

    def test_comeca_desligado_e_desligar_sem_atalho_nao_da_erro(self):
        self.assertFalse(inicio.ligado())
        inicio.desligar()

    def test_abre_sem_terminal_e_minimizado(self):
        with mock.patch.object(inicio.subprocess, "run") as rodar:
            inicio.ligar(r"D:\projetos\python codigo enviar email")
        comando = rodar.call_args.args[0][-1]
        self.assertIn("pythonw.exe", comando)
        self.assertIn(r'"D:\projetos\python codigo enviar email\main_app.py" --minimizado', comando)
        self.assertIn(r"$atalho.WorkingDirectory = 'D:\projetos\python codigo enviar email'", comando)

    def test_apostrofo_no_caminho_nao_quebra_o_comando(self):
        with mock.patch.object(inicio.subprocess, "run") as rodar:
            inicio.ligar(r"D:\pasta d'agua")
        self.assertIn("pasta d''agua", rodar.call_args.args[0][-1])

    def test_executavel_gerado_aponta_para_ele_mesmo(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", r"C:\App\AutoCandidato.exe"):
            self.assertEqual(inicio._destino(r"C:\App"), (r"C:\App\AutoCandidato.exe", "--minimizado"))

    @unittest.skipUnless(sys.platform == "win32", "Atalhos são do Windows")
    def test_liga_e_desliga_de_verdade(self):
        inicio.ligar(self.pasta.name)
        self.assertTrue(inicio.ligado())
        self.assertGreater(os.path.getsize(inicio.caminho_do_atalho()), 0)
        inicio.desligar()
        self.assertFalse(inicio.ligado())

    def test_tarefa_de_reabrir_abre_o_app_no_icone_pelo_evento_1073(self):
        texto = inicio.xml_da_tarefa(*inicio._destino_reaberto(r"D:\A & B"), r"D:\A & B")
        self.assertIn("*[System[Provider[@Name='User32'] and EventID=1073]]", texto)
        self.assertIn(r'"D:\A &amp; B\main_app.py" --reaberto', texto)  # O & do caminho não quebra o XML
        self.assertIn("<LogonType>InteractiveToken</LogonType>", texto)
        from xml.dom import minidom
        minidom.parseString(texto.replace('encoding="UTF-16"', 'encoding="UTF-8"').encode("utf-8"))
        import modules.motor as motor
        self.assertEqual(inicio.ARGUMENTO_REABERTO, motor.ARGUMENTO_REABERTO)

    def test_ajustar_tarefa_so_mexe_quando_precisa(self):
        resposta = mock.Mock(returncode=0)
        with mock.patch.object(inicio.subprocess, "run", return_value=resposta) as rodar:
            self.assertFalse(inicio.ajustar_tarefa_de_reabrir(self.pasta.name, True))  # Já existe
            self.assertEqual(rodar.call_count, 1)
            self.assertTrue(inicio.ajustar_tarefa_de_reabrir(self.pasta.name, False))  # Opção desligada: apaga
            self.assertIn("/Delete", rodar.call_args.args[0])
            resposta.returncode = 1
            rodar.reset_mock()
            self.assertTrue(inicio.ajustar_tarefa_de_reabrir(self.pasta.name, True))  # Não existe: cria
            comando = rodar.call_args.args[0]
            self.assertIn("/Create", comando)
            self.assertFalse(os.path.exists(comando[comando.index("/XML") + 1]))  # O arquivo temporário foi apagado
            self.assertFalse(inicio.ajustar_tarefa_de_reabrir(self.pasta.name, False))  # Não existe e não quer: nada

    def test_erro_do_windows_chega_a_quem_chamou(self):
        with mock.patch.object(inicio.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "powershell")):
            with self.assertRaises(subprocess.SubprocessError):
                inicio.ligar(self.pasta.name)


if __name__ == "__main__":
    unittest.main()
