"""5.0.18: a conferência de 30 em 30 minutos (uma tarefa do Windows roda o guardião com --conferir) abre o app de novo quando ele e o
guardião foram fechados juntos, como em 05/12/2026, mas nunca depois do seu Sair. Nada aqui cria tarefa de verdade (o schtasks é sempre
trocado por um falso) nem abre o app de verdade (o 'app' é um Python que só deixa um arquivo)."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime
from unittest import mock
from xml.dom import minidom

from apoio import AmbienteDeTeste

import modules.config_manager as config_mgr
import modules.guardiao as guardiao
import modules.inicio_windows as inicio
import modules.motor as motor

AGORA = 1_000_000.0
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPOIS_DO_SAIR = {"aberto_em": AGORA - 1800, "saida_normal_em": AGORA - 2700}  # Aberto às 00h34, o último Sair foi às 00h19


class _Pasta(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="conferencia_teste_")
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def log(self):
        caminho = os.path.join(self.pasta, "autocandidato.log")
        return open(caminho, encoding="utf-8").read() if os.path.exists(caminho) else ""

    def anotar(self, **estado):
        with open(os.path.join(self.pasta, guardiao.ARQUIVO), "w", encoding="utf-8") as f:
            json.dump(estado, f)


class TestDecisaoDaConferencia(unittest.TestCase):
    def test_reabre_o_app_que_sumiu_sem_o_seu_sair(self):
        self.assertEqual(guardiao.decidir_conferencia(dict(DEPOIS_DO_SAIR, reinicios=[AGORA - 3000]), AGORA), guardiao.REABRIR)

    def test_nao_reabre(self):
        casos = [("você saiu pelo ícone depois de abrir", guardiao.VOCE_FECHOU, dict(estado={"aberto_em": AGORA - 2700, "saida_normal_em": AGORA - 1800})),
                 ("sem a anotação de abertura (app de antes da 5.0.18)", guardiao.VOCE_FECHOU, dict(estado={"saida_normal_em": AGORA - 1800})),
                 ("nada anotado", guardiao.VOCE_FECHOU, dict(estado={})),
                 ("o app está aberto", guardiao.JA_ABERTO, dict(estado=DEPOIS_DO_SAIR, aberto=True)),
                 ("um guardião está cuidando", guardiao.GUARDIAO_CUIDANDO, dict(estado=DEPOIS_DO_SAIR, guardiao_vivo=True)),
                 ("o Windows está desligando", guardiao.DESLIGANDO, dict(estado=DEPOIS_DO_SAIR, desligando=True)),
                 ("3 reaberturas na última hora", guardiao.VEZES_DEMAIS,
                  dict(estado=dict(DEPOIS_DO_SAIR, reinicios=[AGORA - 100, AGORA - 200, AGORA - 300]))),
                 ("o guardião desistiu depois da abertura", guardiao.VEZES_DEMAIS, dict(estado=dict(DEPOIS_DO_SAIR, desistiu_em=AGORA - 600)))]
        for nome, esperado, caso in casos:
            with self.subTest(nome):
                self.assertEqual(guardiao.decidir_conferencia(agora=AGORA, **caso), esperado)

    def test_voce_abriu_de_novo_depois_que_o_guardiao_desistiu(self):
        estado = {"aberto_em": AGORA - 600, "desistiu_em": AGORA - 1800, "saida_normal_em": AGORA - 7200}
        self.assertEqual(guardiao.decidir_conferencia(estado, AGORA), guardiao.REABRIR)


class TestConferenciaComFalsos(_Pasta):
    def _conferir(self, aberto=False, vivo=False, desligando=False):
        abrir = mock.Mock(return_value=4242)
        decisao = guardiao.conferir(self.pasta, aberto=lambda _p: aberto, vivo=lambda _p: vivo, desligando=lambda: desligando,
                                    abrir_app=abrir, relogio=lambda: AGORA)
        return decisao, abrir

    def test_abre_o_app_com_o_guardiao_dele_e_anota(self):
        self.anotar(**DEPOIS_DO_SAIR)
        decisao, abrir = self._conferir()
        self.assertEqual(decisao, guardiao.REABRIR)
        comando, pasta = abrir.call_args.args
        self.assertEqual(pasta, self.pasta)
        self.assertEqual(comando[-2:], [os.path.join(self.pasta, "main_app.py"), "--reaberto"])  # Sem --com-guardiao: o app abre o dele
        self.assertIn("você não tinha saído pelo ícone", self.log())
        self.assertEqual(guardiao.ler_estado(self.pasta)["reinicios"], [AGORA])

    def test_depois_do_seu_sair_fica_fechado_e_calado(self):
        self.anotar(aberto_em=AGORA - 2700, saida_normal_em=AGORA - 1800)
        decisao, abrir = self._conferir()
        self.assertEqual(decisao, guardiao.VOCE_FECHOU)
        abrir.assert_not_called()
        self.assertEqual(self.log(), "")  # Roda 48 vezes por dia: nada no log quando não abre

    def test_app_aberto_guardiao_cuidando_ou_windows_desligando_nao_abre(self):
        self.anotar(**DEPOIS_DO_SAIR)
        for opcoes in (dict(aberto=True), dict(vivo=True), dict(desligando=True)):
            with self.subTest(**opcoes):
                decisao, abrir = self._conferir(**opcoes)
                self.assertNotEqual(decisao, guardiao.REABRIR)
                abrir.assert_not_called()
        self.assertEqual(self.log(), "")

    def test_quando_o_guardiao_desiste_a_conferencia_espera_voce(self):
        relogio, codigos = [AGORA], [1, 1, 1, 1]

        def esperar(pid):
            relogio[0] += 60
            return codigos.pop(0)
        guardiao.marcar_abertura(self.pasta, AGORA)
        guardiao.guardar(100, self.pasta, comando=["app-falso"], espera=0, esperar=esperar, abrir_app=lambda c, p: 1,
                         desligando=lambda: False, aberto=lambda _p: False, dormir=lambda _s: None, relogio=lambda: relogio[0])
        self.assertIn("fica fechado até você abrir", self.log())
        estado = guardiao.ler_estado(self.pasta)
        self.assertGreater(estado["desistiu_em"], estado["aberto_em"])
        self.assertEqual(guardiao.decidir_conferencia(estado, relogio[0] + 7200), guardiao.VEZES_DEMAIS)  # Nem duas horas depois

    def test_anotacoes_nao_apagam_as_outras(self):
        guardiao.marcar_saida_normal(self.pasta, AGORA - 10)
        guardiao.anotar_reinicio(self.pasta, AGORA - 5)
        guardiao.marcar_abertura(self.pasta, AGORA)
        self.assertEqual(guardiao.ler_estado(self.pasta), {"saida_normal_em": AGORA - 10, "reinicios": [AGORA - 5], "aberto_em": AGORA})

    def test_argumentos(self):
        self.assertEqual(guardiao._argumentos([guardiao.ARGUMENTO_CONFERIR, "--pasta", "C:\\App"]),
                         (None, "C:\\App", None, guardiao.ESPERA_ANTES_DE_REABRIR_SEG))

    def test_no_exe_gerado(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", "C:\\App\\AutoCandidato.exe"):
            self.assertEqual(guardiao.comando_da_conferencia("C:\\App"), ["C:\\App\\AutoCandidato.exe", "--reaberto"])
            self.assertEqual(inicio._destino_conferir("C:\\App"), ("C:\\App\\AutoCandidato.exe", '--guardiao --conferir --pasta "C:\\App"'))

    def test_no_exe_o_guardiao_nao_segura_o_log(self):
        with open(os.path.join(RAIZ, "main_app.py"), encoding="utf-8") as f:
            codigo = f.read()
        self.assertLess(codigo.index('if "--guardiao" in sys.argv'), codigo.index("\n_redirecionar_saida_sem_console()"))


@unittest.skipUnless(sys.platform == "win32", "a conferência é do Windows")
class TestConferenciaDeVerdade(_Pasta):
    """main() de verdade com --conferir: as travas do Windows (nenhum app nem guardião nesta pasta temporária) e um 'app' que só deixa um
    arquivo."""

    def _main(self, espera):
        marca = os.path.join(self.pasta, "reaberto.txt")
        comando = [sys.executable, "-c", f"open({marca!r}, 'w').write('ok')"]
        self.assertEqual(guardiao.main([guardiao.ARGUMENTO_CONFERIR, "--pasta", self.pasta, "--comando-json", json.dumps(comando)]), 0)
        limite = time.time() + espera
        while time.time() < limite and not os.path.exists(marca):
            time.sleep(0.1)
        return os.path.exists(marca)

    def test_app_e_guardiao_fechados_juntos_voltam(self):
        self.anotar(aberto_em=time.time() - 1800, saida_normal_em=time.time() - 2700)
        self.assertTrue(self._main(espera=20))
        self.assertIn("Abro de novo no ícone ao lado do relógio", self.log())

    def test_depois_do_seu_sair_nao_abre(self):
        self.anotar(aberto_em=time.time() - 2700, saida_normal_em=time.time() - 1800)
        self.assertFalse(self._main(espera=1))

    def test_guardiao_vivo_pela_trava_dele(self):
        import ctypes
        self.assertFalse(guardiao.guardiao_vivo(self.pasta))
        trava = guardiao._so_um_guardiao(self.pasta, 0)
        try:
            self.assertTrue(guardiao.guardiao_vivo(self.pasta))
        finally:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(trava))
        self.assertFalse(guardiao.guardiao_vivo(self.pasta))


class TestTarefaDeConferir(unittest.TestCase):
    def test_xml_repete_de_30_em_30_minutos_sem_fim(self):
        texto = inicio.xml_da_tarefa_de_conferir(*inicio._destino_conferir(r"D:\A & B"), r"D:\A & B", comeco=datetime(2026, 12, 5, 3, 0))
        documento = minidom.parseString(texto.replace('encoding="UTF-16"', 'encoding="UTF-8"').encode("utf-8"))
        gatilho = documento.getElementsByTagName("TimeTrigger")[0]
        repeticao = gatilho.getElementsByTagName("Repetition")[0]
        self.assertEqual(repeticao.getElementsByTagName("Interval")[0].firstChild.data, "PT30M")
        self.assertEqual(repeticao.getElementsByTagName("Duration"), [])  # Sem fim
        self.assertEqual(gatilho.getElementsByTagName("StartBoundary")[0].firstChild.data, "2026-12-05T03:00:00")
        self.assertEqual(documento.getElementsByTagName("Principal")[0].getElementsByTagName("UserId"), [])  # Para você, sem administrador
        self.assertIn(r'"D:\A &amp; B\modules\guardiao.py" --conferir --pasta "D:\A &amp; B"', texto)
        self.assertIn("pythonw.exe", texto)
        self.assertEqual(inicio.ARGUMENTO_CONFERIR, guardiao.ARGUMENTO_CONFERIR)

    def test_ajustar_usa_o_nome_da_tarefa_de_conferir(self):
        resposta = mock.Mock(returncode=1)  # Não existe
        with mock.patch.object(inicio.subprocess, "run", return_value=resposta) as rodar:
            self.assertTrue(inicio.ajustar_tarefa_de_conferir(r"D:\App", True))
        consulta, criar = (chamada.args[0] for chamada in rodar.call_args_list)
        self.assertEqual(consulta[consulta.index("/TN") + 1], inicio.NOME_DA_TAREFA_DE_CONFERIR)
        self.assertEqual(criar[criar.index("/TN") + 1], inicio.NOME_DA_TAREFA_DE_CONFERIR)
        self.assertEqual(len({inicio.NOME_DA_TAREFA, inicio.NOME_DA_TAREFA_DE_ENTRAR, inicio.NOME_DA_TAREFA_DE_CONFERIR}), 3)

    def _desinstalar(self, programa, aponta_para):
        with mock.patch.object(inicio, "ligado", return_value=False), mock.patch.object(inicio.subprocess, "run") as rodar, \
                mock.patch.object(inicio, "_perguntar_ao_powershell",
                                  side_effect=lambda comando: aponta_para if inicio.NOME_DA_TAREFA_DE_CONFERIR in comando else ""):
            return inicio.limpar_ao_desinstalar(programa), rodar

    def test_o_desinstalador_tira_a_conferencia_do_programa_instalado(self):
        programa = r"C:\Programas\AutoCandidato\AutoCandidato.exe"
        tirados, rodar = self._desinstalar(programa, aponta_para=programa)
        self.assertEqual(tirados, [inicio.NOME_DA_TAREFA_DE_CONFERIR])
        self.assertEqual(rodar.call_args.args[0], ["schtasks", "/Delete", "/TN", inicio.NOME_DA_TAREFA_DE_CONFERIR, "/F"])

    def test_o_desinstalador_de_outra_pasta_deixa_a_conferencia_desta(self):
        # O teste do instalador desinstala uma cópia em outra pasta: a conferência do app que roda do código fica
        tirados, rodar = self._desinstalar(r"C:\Teste\AutoCandidato.exe", aponta_para=r"D:\projetos\app\.venv2\Scripts\pythonw.exe")
        self.assertEqual(tirados, [])
        rodar.assert_not_called()


@unittest.skipUnless(sys.platform == "win32", "a tarefa é do Windows")
class TestMotorCuidaDaConferencia(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _cuidar(self, atalho_ligado, **ajustar):
        with mock.patch.object(inicio, "ligado", return_value=atalho_ligado), mock.patch.object(motor, "print_log") as log, \
                mock.patch.object(inicio, "ajustar_tarefa_de_conferir", **(ajustar or {"return_value": True})) as falso:
            resultado = motor.cuidar_da_tarefa_de_conferir("D:\\App")
        return resultado, falso, log

    def test_so_existe_com_abrir_junto_com_o_windows_e_a_reabertura(self):
        _, ajustar, log = self._cuidar(True)
        self.assertEqual(ajustar.call_args.args, ("D:\\App", True))
        self.assertIn("30 em 30 minutos", log.call_args.args[0])
        _, ajustar, log = self._cuidar(False)  # Sem abrir com o Windows, o app que ficou aberto ao desligar não aparece sozinho depois
        self.assertEqual(ajustar.call_args.args, ("D:\\App", False))
        self.assertIn("apagada", log.call_args.args[0])
        config_mgr._current_config["reabrir_se_fechar_com_erro"] = False
        _, ajustar, _ = self._cuidar(True)
        self.assertEqual(ajustar.call_args.args, ("D:\\App", False))

    def test_erro_do_windows_nao_impede_o_app(self):
        resultado, _, log = self._cuidar(True, side_effect=OSError("acesso negado"))
        self.assertIsNone(resultado)
        self.assertIn("Não deu para criar", log.call_args.args[0])


class TestOAppAnotaQueAbriu(unittest.TestCase):
    """main() com a janela, o guardião e as tarefas trocados por falsos: só o app aberto de verdade (com a trava) anota a abertura."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        import main_app
        self.app = main_app

    def _main(self, trava):
        app = self.app
        with mock.patch.object(sys, "argv", ["main_app.py"]), mock.patch.object(app, "_ja_esta_aberto", return_value=False), \
                mock.patch.object(app, "_mutex_instancia", trava), mock.patch.object(app, "construir_app"), \
                mock.patch.object(app.bandeja, "criar_sinal", return_value=None), mock.patch.object(app.motor, "iniciar_guardiao"), \
                mock.patch.object(app.utils, "executar_em_thread"), mock.patch.object(app.motor, "marcar_saida_normal"), \
                mock.patch.object(app.motor, "marcar_abertura") as anotar:
            app.main()
        return anotar

    def test_so_o_app_de_verdade_anota(self):
        self._main(trava=1234).assert_called_once_with(self.app.BASE_DIR)
        self._main(trava=None).assert_not_called()



class TestATarefaNaoDesfazOSeuSair(unittest.TestCase):
    """5.0.25: em 08/12/2026 o Windows desistiu de reiniciar à 01h13, e a tarefa do Windows abriu o app que você tinha fechado pelo Sair
    às 00h28 (você teve de sair de novo). Aberto com --reaberto depois do seu Sair, o app fecha calado, antes de abrir a janela."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.pasta = tempfile.mkdtemp(prefix="sair_teste_")
        self.addCleanup(shutil.rmtree, self.pasta, True)
        import main_app
        self.app = main_app

    def _main(self, estado):
        with open(os.path.join(self.pasta, guardiao.ARQUIVO), "w", encoding="utf-8") as f:
            json.dump(estado, f)
        app = self.app
        with mock.patch.object(sys, "argv", ["main_app.py", motor.ARGUMENTO_REABERTO]), mock.patch.object(app, "BASE_DIR", self.pasta), \
                mock.patch.object(app, "_ja_esta_aberto", return_value=False), mock.patch.object(app, "_mutex_instancia", 1234), \
                mock.patch.object(app, "construir_app") as construir, mock.patch.object(app.bandeja, "criar_sinal", return_value=None), \
                mock.patch.object(app.motor, "iniciar_guardiao"), mock.patch.object(app.utils, "executar_em_thread"), \
                mock.patch.object(app.motor, "marcar_saida_normal"), mock.patch.object(app.motor, "marcar_abertura") as anotar, \
                mock.patch.object(app.utils, "print_log") as log:
            app.main()
        return construir, anotar, log

    def test_depois_do_seu_sair_fica_fechado(self):
        construir, anotar, log = self._main({"aberto_em": AGORA - 2700, "saida_normal_em": AGORA - 1800})
        construir.assert_not_called()
        anotar.assert_not_called()  # Nem conta como aberto: a conferência de 30 em 30 minutos continua respeitando o seu Sair
        self.assertIn("você tinha saído pelo ícone", log.call_args.args[0])

    def test_o_app_que_estava_aberto_volta(self):
        for estado in (DEPOIS_DO_SAIR, {}, {"saida_normal_em": AGORA}):  # Sem a anotação de abertura, vale o de antes: abre
            with self.subTest(estado=estado):
                construir, anotar, _ = self._main(estado)
                construir.assert_called_once()
                anotar.assert_called_once_with(self.pasta)

    def test_a_regra_e_a_da_conferencia(self):
        for estado in ({"aberto_em": AGORA - 2700, "saida_normal_em": AGORA - 1800}, {"aberto_em": AGORA, "saida_normal_em": AGORA}):
            with self.subTest(estado=estado):
                with open(os.path.join(self.pasta, guardiao.ARQUIVO), "w", encoding="utf-8") as f:
                    json.dump(estado, f)
                self.assertTrue(motor.voce_tinha_saido(self.pasta))
                self.assertEqual(guardiao.decidir_conferencia(estado, AGORA + 60), guardiao.VOCE_FECHOU)


if __name__ == "__main__":
    unittest.main()
