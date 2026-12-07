"""A tarefa do Windows que, alguns minutos depois de você entrar no Windows, abre o app se ele não estiver aberto (4.24.3).
Nada aqui cria tarefa de verdade: o schtasks é sempre trocado por um falso."""
import os
import sys
import unittest
from unittest import mock
from xml.dom import minidom

from apoio import AmbienteDeTeste

import modules.config_manager as config_mgr
import modules.inicio_windows as inicio
import modules.motor as motor


def _ler_xml(texto):
    return minidom.parseString(texto.replace('encoding="UTF-16"', 'encoding="UTF-8"').encode("utf-8"))


class TestXmlDaTarefa(unittest.TestCase):
    def test_roda_depois_de_voce_entrar_so_para_voce(self):
        texto = inicio.xml_da_tarefa_de_entrar(*inicio._destino_depois_de_entrar(r"D:\A & B"), r"D:\A & B", "PC\\fulano")
        documento = _ler_xml(texto)
        gatilho = documento.getElementsByTagName("LogonTrigger")[0]
        self.assertEqual(gatilho.getElementsByTagName("UserId")[0].firstChild.data, "PC\\fulano")  # Sem administrador, só para você
        self.assertEqual(gatilho.getElementsByTagName("Delay")[0].firstChild.data, f"PT{inicio.MINUTOS_DEPOIS_DE_ENTRAR}M")
        self.assertEqual(documento.getElementsByTagName("Principal")[0].getElementsByTagName("UserId")[0].firstChild.data, "PC\\fulano")
        self.assertIn(r'"D:\A &amp; B\main_app.py" --depois-de-entrar', texto)
        self.assertNotIn("--minimizado", texto)
        self.assertEqual(inicio.ARGUMENTO_DEPOIS_DE_ENTRAR, motor.ARGUMENTO_DEPOIS_DE_ENTRAR)

    def test_a_tarefa_do_evento_1073_continua_igual(self):
        texto = inicio.xml_da_tarefa(*inicio._destino_reaberto(r"D:\App"), r"D:\App")
        documento = _ler_xml(texto)
        self.assertEqual(len(documento.getElementsByTagName("EventTrigger")), 1)
        self.assertEqual(documento.getElementsByTagName("LogonTrigger"), [])
        self.assertEqual(documento.getElementsByTagName("Principal")[0].getElementsByTagName("UserId"), [])
        self.assertIn("--reaberto", texto)

    def test_usuario_com_dominio(self):
        with mock.patch.dict(os.environ, {"USERDOMAIN": "PC"}), mock.patch.object(inicio.getpass, "getuser", return_value="fulano"):
            self.assertEqual(inicio._usuario(), "PC\\fulano")
        with mock.patch.dict(os.environ, {"USERDOMAIN": ""}), mock.patch.object(inicio.getpass, "getuser", return_value="fulano"):
            self.assertEqual(inicio._usuario(), "fulano")

    def test_ajustar_usa_o_nome_da_tarefa_de_entrar(self):
        resposta = mock.Mock(returncode=1)  # Não existe
        with mock.patch.object(inicio.subprocess, "run", return_value=resposta) as rodar:
            self.assertTrue(inicio.ajustar_tarefa_de_entrar(r"D:\App", True))
        consulta, criar = (chamada.args[0] for chamada in rodar.call_args_list)
        self.assertEqual(consulta[consulta.index("/TN") + 1], inicio.NOME_DA_TAREFA_DE_ENTRAR)
        self.assertEqual(criar[criar.index("/TN") + 1], inicio.NOME_DA_TAREFA_DE_ENTRAR)
        self.assertNotEqual(inicio.NOME_DA_TAREFA_DE_ENTRAR, inicio.NOME_DA_TAREFA)


@unittest.skipUnless(sys.platform == "win32", "a tarefa é do Windows")
class TestMotorCuidaDaTarefa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _cuidar(self, atalho_ligado, querer=None):
        with mock.patch.object(inicio, "ligado", return_value=atalho_ligado), \
                mock.patch.object(inicio, "ajustar_tarefa_de_entrar", return_value=True) as ajustar, \
                mock.patch.object(motor, "cuidar_da_tarefa_de_conferir") as conferir, \
                mock.patch.object(motor, "print_log") as log:  # Sem o falso da conferência, a tarefa seria criada de verdade
            motor.cuidar_da_tarefa_de_entrar("D:\\App", querer)
        self.assertEqual(conferir.call_args.args, ("D:\\App", ajustar.call_args.args[1]))  # A conferência segue as mesmas duas opções
        return ajustar.call_args.args[1], log.call_args.args[0]

    def test_so_existe_com_as_duas_opcoes_ligadas(self):
        self.assertEqual(self._cuidar(True)[0], True)
        self.assertEqual(self._cuidar(False)[0], False)  # Sem abrir com o Windows: apaga
        config_mgr._current_config["reabrir_se_fechar_com_erro"] = False
        querer, log = self._cuidar(True)
        self.assertFalse(querer)
        self.assertIn("apagada", log)

    def test_a_reabertura_desligada_apaga_mesmo_com_o_atalho(self):
        self.assertFalse(self._cuidar(True, querer=False)[0])
        self.assertTrue(self._cuidar(True, querer=True)[0])

    def test_cuidar_da_tarefa_de_reabrir_cuida_das_duas(self):
        with mock.patch.object(inicio, "ajustar_tarefa_de_reabrir", return_value=False), \
                mock.patch.object(motor, "cuidar_da_tarefa_de_entrar") as entrar:
            motor.cuidar_da_tarefa_de_reabrir("D:\\App", True)
        entrar.assert_called_once_with("D:\\App", True)

    def test_erro_do_windows_nao_impede_o_app(self):
        with mock.patch.object(inicio, "ligado", return_value=True), mock.patch.object(motor, "print_log") as log, \
                mock.patch.object(motor, "cuidar_da_tarefa_de_conferir"), \
                mock.patch.object(inicio, "ajustar_tarefa_de_entrar", side_effect=OSError("acesso negado")):
            self.assertIsNone(motor.cuidar_da_tarefa_de_entrar("D:\\App"))
        self.assertIn("Não deu para criar", log.call_args.args[0])

    def test_quem_abriu(self):
        self.assertTrue(motor.foi_aberto_depois_de_entrar(["main_app.py", "--depois-de-entrar"]))
        self.assertFalse(motor.foi_aberto_depois_de_entrar(["main_app.py", "--minimizado"]))
        self.assertFalse(motor.foi_reaberto(["main_app.py", "--depois-de-entrar"]))


class TestAberturaPelaTarefa(unittest.TestCase):
    """main() com a abertura trocada por falsos: confere só a decisão de abrir, calar ou mostrar."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        import main_app
        self.app = main_app

    def _main(self, argv, ja_aberto=False, deve=True):
        with mock.patch.object(sys, "argv", argv), mock.patch.object(motor, "deve_abrir_depois_de_entrar", return_value=deve), \
                mock.patch.object(self.app, "_ja_esta_aberto", return_value=ja_aberto) as aberto, \
                mock.patch.object(self.app, "construir_app") as construir:
            self.app.main()
        return aberto, construir

    def test_com_a_opcao_desligada_nem_abre(self):
        aberto, construir = self._main(["main_app.py", "--depois-de-entrar"], deve=False)
        aberto.assert_not_called()
        construir.assert_not_called()

    def test_com_o_app_ja_aberto_fecha_calado(self):
        for argv in (["main_app.py", "--depois-de-entrar"], ["main_app.py", "--minimizado"], ["main_app.py", "--reaberto"]):
            aberto, construir = self._main(argv, ja_aberto=True)
            self.assertEqual(aberto.call_args.kwargs, {"avisar": False}, argv)
            construir.assert_not_called()

    def test_aberto_por_voce_mostra_a_janela_que_ja_esta_aberta(self):
        aberto, _ = self._main(["main_app.py"], ja_aberto=True)
        self.assertEqual(aberto.call_args.kwargs, {"avisar": True})


if __name__ == "__main__":
    unittest.main()
