"""4.20.0: o motor visto de fora da janela (o estado e o controle no menu do ícone ao lado do relógio) e o guardião, que abre o app de novo
se ele fechar de repente. Nos testes o guardião cuida de programinhas falsos (um Python que fecha com erro): o app de verdade nunca é aberto
nem fechado."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.atalho_global as atalho_global
import modules.automacoes as automacoes
import modules.bandeja as bandeja
import modules.config_manager as config_mgr
import modules.guardiao as guardiao
import modules.motor as motor
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

AGORA = 1_000_000.0


class _Pasta(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="guardiao_teste_")
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def log(self):
        caminho = os.path.join(self.pasta, "autocandidato.log")
        return open(caminho, encoding="utf-8").read() if os.path.exists(caminho) else ""


class TestDecisaoDoGuardiao(unittest.TestCase):
    def test_reabre_so_a_queda(self):
        self.assertEqual(guardiao.decidir(1, {}, desde=AGORA - 10, agora=AGORA), guardiao.REABRIR)
        self.assertEqual(guardiao.decidir(0xC0000005, {}, desde=AGORA - 10, agora=AGORA), guardiao.REABRIR)  # Erro grave do Windows

    def test_nao_reabre(self):
        casos = {guardiao.VOCE_FECHOU: dict(codigo_saida=1, estado={"saida_normal_em": AGORA - 5}),
                 guardiao.SEM_ERRO: dict(codigo_saida=0, estado={}),
                 guardiao.SEM_PROCESSO: dict(codigo_saida=None, estado={}),
                 guardiao.DESLIGANDO: dict(codigo_saida=1, estado={}, desligando=True),
                 guardiao.JA_ABERTO: dict(codigo_saida=1, estado={}, ja_aberto=True),
                 guardiao.VEZES_DEMAIS: dict(codigo_saida=1, estado={"reinicios": [AGORA - 100, AGORA - 200, AGORA - 300]})}
        for esperado, caso in casos.items():
            with self.subTest(esperado):
                self.assertEqual(guardiao.decidir(desde=AGORA - 10, agora=AGORA, **caso), esperado)

    def test_saida_de_uma_abertura_anterior_nao_vale(self):
        self.assertEqual(guardiao.decidir(1, {"saida_normal_em": AGORA - 3600}, desde=AGORA - 10, agora=AGORA), guardiao.REABRIR)

    def test_reaberturas_de_mais_de_uma_hora_nao_contam(self):
        estado = {"reinicios": [AGORA - 4000, AGORA - 5000, AGORA - 100, AGORA - 200]}
        self.assertEqual(guardiao.decidir(1, estado, desde=AGORA - 10, agora=AGORA), guardiao.REABRIR)


class TestGuardiaoComProcessosFalsos(_Pasta):
    """O guardião inteiro, com o Windows trocado por funções falsas: cada 'app' é um número e o código com que ele terminou."""
    def _guardar(self, codigos, **opcoes):
        codigos, abertos, relogio = list(codigos), [], [AGORA]

        def esperar(pid):
            relogio[0] += 60  # Cada app falso fica aberto um minuto
            return codigos.pop(0)

        def abrir_app(comando, pasta):
            abertos.append(comando)
            return 500 + len(abertos)
        reabriu = guardiao.guardar(100, self.pasta, comando=["app-falso"], espera=0, esperar=esperar, abrir_app=abrir_app,
                                   desligando=opcoes.get("desligando", lambda: False), aberto=opcoes.get("aberto", lambda _p: False),
                                   dormir=lambda _s: None, relogio=lambda: relogio[0])
        return reabriu, abertos

    def test_reabre_depois_da_queda_e_para_quando_voce_fecha(self):
        codigos = [1, 0]  # Caiu; o reaberto fechou sem erro
        reabriu, abertos = self._guardar(codigos)
        self.assertEqual((reabriu, abertos), (1, [["app-falso"]]))
        self.assertIn("fechou de repente (código 1)", self.log())
        self.assertEqual(len(guardiao.ler_estado(self.pasta)["reinicios"]), 1)

    def test_no_maximo_tres_vezes_por_hora(self):
        reabriu, abertos = self._guardar([1, 1, 1, 1])
        self.assertEqual(reabriu, guardiao.REINICIOS_POR_HORA)
        self.assertIn("fica fechado até você abrir", self.log())

    def test_voce_ja_abriu_de_novo_durante_a_espera(self):
        reabriu, abertos = self._guardar([1], aberto=lambda _p: True)
        self.assertEqual((reabriu, abertos), (0, []))
        self.assertIn("você já abriu de novo", self.log())

    def test_windows_desligando_nao_reabre(self):
        reabriu, abertos = self._guardar([1], desligando=lambda: True)
        self.assertEqual((reabriu, abertos), (0, []))

    def test_saida_anotada_pelo_app_nao_reabre(self):
        def esperar_e_fechar(pid):
            guardiao.marcar_saida_normal(self.pasta)  # O app anota antes de terminar (Sair no ícone)
            return 1
        reabriu = guardiao.guardar(100, self.pasta, comando=["app-falso"], espera=0, esperar=esperar_e_fechar, abrir_app=mock.Mock(),
                                   desligando=lambda: False, aberto=lambda _p: False, dormir=lambda _s: None)
        self.assertEqual(reabriu, 0)

    def test_arquivo_estragado_conta_como_vazio(self):
        with open(os.path.join(self.pasta, guardiao.ARQUIVO), "w", encoding="utf-8") as f:
            f.write("{não é json")
        self.assertEqual(guardiao.ler_estado(self.pasta), {})
        guardiao.anotar_reinicio(self.pasta, AGORA)
        self.assertEqual(guardiao.ler_estado(self.pasta)["reinicios"], [AGORA])

    def test_argumentos(self):
        self.assertEqual(guardiao._argumentos(["--pid", "42", "--pasta", "C:\\App", "--espera", "0", "--comando-json", '["x"]']),
                         (42, "C:\\App", ["x"], 0.0))


@unittest.skipUnless(sys.platform == "win32", "o guardião é do Windows")
class TestGuardiaoDeVerdade(_Pasta):
    """Processos de verdade: um Python que fecha com erro faz o papel do app, e o 'reaberto' é outro Python que só deixa um arquivo."""
    def _app_falso(self, codigo, antes=""):
        return subprocess.Popen([sys.executable, "-c", f"import json, os, sys, time; time.sleep(0.5); {antes + '; ' if antes else ''}sys.exit({codigo})"])

    def _reaberto(self):
        marca = os.path.join(self.pasta, "reaberto.txt")
        return marca, [sys.executable, "-c", f"open({marca!r}, 'w').write('ok')"]

    def test_app_que_caiu_e_aberto_de_novo(self):
        app = self._app_falso(3)
        marca, comando = self._reaberto()
        guardiao.main(["--pid", str(app.pid), "--pasta", self.pasta, "--espera", "0", "--comando-json", json.dumps(comando)])
        limite = time.time() + 20
        while time.time() < limite and not os.path.exists(marca):
            time.sleep(0.1)
        self.assertTrue(os.path.exists(marca))
        self.assertIn("fechou de repente (código 3)", self.log())
        app.wait(5)

    def test_app_que_voce_fechou_nao_volta(self):
        anotar = f"open(os.path.join({self.pasta!r}, 'guardiao.json'), 'w').write(json.dumps({{'saida_normal_em': time.time()}}))"
        app = self._app_falso(1, antes=anotar)
        marca, comando = self._reaberto()
        guardiao.main(["--pid", str(app.pid), "--pasta", self.pasta, "--espera", "0", "--comando-json", json.dumps(comando)])
        time.sleep(1)
        self.assertFalse(os.path.exists(marca))
        app.wait(5)

    def test_so_um_guardiao_por_pasta(self):
        primeiro = guardiao._so_um_guardiao(self.pasta, 0)
        self.assertTrue(primeiro)
        try:
            self.assertIsNone(guardiao._so_um_guardiao(self.pasta, 0))
        finally:
            import ctypes
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(primeiro))
        segundo = guardiao._so_um_guardiao(self.pasta, 0)  # O primeiro terminou: a pasta fica livre
        self.assertTrue(segundo)
        import ctypes
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(segundo))

    def test_app_aberto_pela_mesma_trava_do_app(self):
        import ctypes
        self.assertFalse(guardiao.app_aberto(self.pasta))
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
        trava = kernel32.CreateMutexW(None, False, guardiao.nome_da_trava_do_app(self.pasta))
        try:
            self.assertTrue(guardiao.app_aberto(self.pasta))
        finally:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(trava))


class TestAbrirOGuardiao(_Pasta):
    def setUp(self):
        super().setUp()
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    @unittest.skipUnless(sys.platform == "win32", "o guardião é do Windows")
    def test_o_app_abre_o_guardiao_com_o_proprio_numero(self):
        abrir = mock.Mock(return_value=4321)
        self.assertTrue(motor.iniciar_guardiao(self.pasta, argv=["main_app.py"], abrir=abrir))
        comando, pasta = abrir.call_args.args
        self.assertEqual(pasta, self.pasta)
        self.assertTrue(comando[1].endswith(os.path.join("modules", "guardiao.py")))
        self.assertEqual(comando[2:], ["--pid", str(os.getpid()), "--pasta", self.pasta])
        self.assertTrue(os.path.basename(comando[0]).lower().startswith("python"))

    def test_nao_abre_outro_quando_ja_foi_reaberto_nem_desligado(self):
        abrir = mock.Mock()
        self.assertFalse(motor.iniciar_guardiao(self.pasta, argv=["main_app.py", motor.ARGUMENTO_COM_GUARDIAO], abrir=abrir))
        config_mgr._current_config["reabrir_se_fechar_com_erro"] = False
        self.assertFalse(motor.iniciar_guardiao(self.pasta, argv=["main_app.py"], abrir=abrir))
        abrir.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "o guardião é do Windows")
    def test_erro_ao_abrir_nao_impede_o_app(self):
        with mock.patch.object(motor, "print_log") as log:
            self.assertFalse(motor.iniciar_guardiao(self.pasta, argv=["main_app.py"], abrir=mock.Mock(side_effect=OSError("sem permissão"))))
        self.assertIn("abra de novo à mão", log.call_args.args[0])

    def test_executavel_gerado_usa_o_proprio_exe(self):
        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "executable", "C:\\App\\AutoCandidato.exe"):
            self.assertEqual(motor.comando_do_guardiao("C:\\App", pid=7), ["C:\\App\\AutoCandidato.exe", "--guardiao", "--pid", "7", "--pasta", "C:\\App"])
            self.assertEqual(guardiao.comando_para_reabrir("C:\\App"), ["C:\\App\\AutoCandidato.exe", "--reaberto", "--com-guardiao"])

    def test_reaberto_pelo_guardiao(self):
        self.assertTrue(motor.foi_reaberto(["main_app.py", "--reaberto", "--com-guardiao"]))
        self.assertFalse(motor.foi_reaberto(["main_app.py", "--minimizado"]))
        comando = guardiao.comando_para_reabrir(self.pasta)
        self.assertEqual(comando[-3:], [os.path.join(self.pasta, "main_app.py"), "--reaberto", "--com-guardiao"])


class TestEstadoDoMotor(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.addCleanup(automacoes._horarios.update, ultima=None, proxima=None)

    def test_linhas_do_menu(self):
        automacoes._horarios.update(ultima=datetime(2026, 11, 10, 8, 12), proxima=datetime(2026, 11, 10, 8, 42))
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=True), mock.patch.object(wpp, "ultimo_status", return_value="monitorando a conversa 'Rainha'."), \
                mock.patch.object(atalho_global, "ligados", return_value={"Ctrl+Alt+Shift+V": True, "Ctrl+Alt+Shift+D": True, "Ctrl+Alt+Shift+R": False}):
            linhas = motor.linhas()
        self.assertEqual(linhas, ["WhatsApp: monitorando a conversa 'Rainha'", "Gmail e sites: última às 08:12, próxima às 08:42", "Atalhos: Ctrl+Alt+Shift+V, D"])

    def test_pausa_e_whatsapp_desligado(self):
        ate = motor.pausar()
        self.assertTrue(motor.pausado())
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=False):
            linhas = motor.linhas()
        self.assertEqual(linhas[:2], ["WhatsApp: desligado", f"Envios do WhatsApp pausados até {ate:%d/%m %H:%M}"])
        self.assertAlmostEqual((ate - datetime.now()).total_seconds(), motor.HORAS_DA_PAUSA * 3600, delta=60)
        self.assertEqual(seguranca.pausa_ativa()["tipo"], seguranca.TIPO_SUA)
        motor.retomar()
        self.assertFalse(motor.pausado())

    def test_verificando_agora(self):
        with mock.patch.object(automacoes, "em_execucao", return_value=True):
            self.assertIn("Gmail e sites: verificando agora", motor.linhas())

    def test_status_comprido_e_cortado(self):
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=True), mock.patch.object(wpp, "ultimo_status", return_value="x" * 200):
            self.assertLessEqual(len(motor.linhas()[0]), 70)

    def test_verificar_agora_usa_o_ciclo(self):
        with mock.patch.object(automacoes, "executar_agora", return_value=True) as executar:
            self.assertTrue(motor.verificar_agora())
        executar.assert_called_once_with(manual=True)

    def test_o_ciclo_anota_a_ultima_e_a_proxima(self):
        with mock.patch.object(automacoes, "executar_agora"), mock.patch.object(automacoes, "_root", mock.Mock()):
            automacoes._ciclo()
        self.assertGreater(automacoes.proxima_verificacao(), datetime.now() + timedelta(minutes=4))


class TestMenuDoIcone(unittest.TestCase):
    def setUp(self):
        config_mgr._current_config.update(minimizar_para_bandeja=True)
        self.addCleanup(config_mgr._current_config.clear)
        self.addCleanup(bandeja.encerrar)
        self.addCleanup(lambda: setattr(bandeja, "_icone", None))
        self.linhas = ["WhatsApp: monitorando a conversa 'Rainha'", "Gmail e sites: última às 08:12"]
        self.estado = {"pausado": False}
        self.chamadas = []
        self.controle = {"pausado": lambda: self.estado["pausado"], "pausar": lambda: self.estado.update(pausado=True) or self.chamadas.append("pausar"),
                         "retomar": lambda: self.estado.update(pausado=False) or self.chamadas.append("retomar"),
                         "verificar": lambda: self.chamadas.append("verificar")}

    def _menu(self):
        import pystray
        with mock.patch.object(pystray, "Icon") as icone, mock.patch("PIL.Image.open"):
            self.assertTrue(bandeja.iniciar("AutoCandidato", "i.ico", mock.Mock(), mock.Mock(), estado=lambda: self.linhas, motor=self.controle))
        return icone, list(icone.call_args.args[3].items)

    def test_sair_fica_separado_do_pausar(self):  # 05/12/2026: quem ia dar Sair clicou no Pausar, logo acima
        import pystray
        icone, itens = self._menu()
        visiveis = [item for item in itens if item.visible]
        self.assertEqual(visiveis[-1].text, "Sair (fechar de vez)")
        self.assertIs(visiveis[-2], pystray.Menu.SEPARATOR)
        self.assertTrue(visiveis[-3].text.startswith("⏸"))

    def test_estado_no_alto_e_o_controle_do_motor(self):
        icone, itens = self._menu()
        visiveis = [item.text for item in itens if item.visible and item.text]
        self.assertEqual(visiveis[:2], self.linhas)
        self.assertFalse(any(item.enabled for item in itens[:2]))  # As linhas de estado não são botões
        self.assertIn("🔄 Verificar o Gmail e os sites agora", visiveis)
        self.assertIn("⏸ Pausar os envios do WhatsApp por 2 horas", visiveis)
        self.assertNotIn("▶ Retomar os envios do WhatsApp", visiveis)
        self.assertEqual(visiveis[-1], "Sair (fechar de vez)")

    def test_pausar_pelo_icone_troca_o_botao(self):
        icone, itens = self._menu()
        pausar = next(item for item in itens if item.text.startswith("⏸"))
        with mock.patch.object(bandeja, "na_ui", side_effect=lambda f, *a: f(*a)):
            pausar(icone.return_value)
        self.assertEqual(self.chamadas, ["pausar"])
        icone.return_value.update_menu.assert_called()
        visiveis = [item.text for item in itens if item.visible and item.text]
        self.assertIn("▶ Retomar os envios do WhatsApp", visiveis)
        self.assertNotIn("⏸ Pausar os envios do WhatsApp por 2 horas", visiveis)

    def test_atualizar_le_o_estado_de_novo(self):
        icone, itens = self._menu()
        self.linhas = ["WhatsApp: desligado"]
        self.assertTrue(bandeja.atualizar_menu())
        visiveis = [item.text for item in itens if item.visible and item.text]
        self.assertEqual(visiveis[0], "WhatsApp: desligado")
        self.assertNotIn("Gmail e sites: última às 08:12", visiveis)

    def test_estado_que_falha_nao_derruba_o_menu(self):
        icone, itens = self._menu()
        self.linhas = None  # list(None) falha
        with mock.patch.object(bandeja, "print_log") as log:
            bandeja.atualizar_menu()
        self.assertIn("estado do app", log.call_args.args[0])

    def test_sem_icone_atualizar_nao_faz_nada(self):
        self.assertFalse(bandeja.atualizar_menu())


if __name__ == "__main__":
    unittest.main()
