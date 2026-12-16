"""5.0.29: em 09/12/2026, ao ligar o PC, o app caiu duas vezes antes de aparecer (o import do customtkinter falhou, com o disco D:
corrompido). A abertura só era anotada depois das bibliotecas grandes, e a conferência de 30 em 30 minutos achou que você tinha saído pelo
ícone (o último Sair era das 14h48): o app ficou fechado até 05h42. Agora a abertura feita por você é anotada antes delas."""
import os
import shutil
import tempfile
import unittest

import apoio  # noqa: F401 (põe a pasta do app no caminho dos imports)

import modules.guardiao as guardiao
import modules.motor as motor

AGORA = 1_000_000.0
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="abertura_teste_")
        self.addCleanup(shutil.rmtree, self.pasta, True)


class TestQuemAnota(Base):
    def test_aberto_por_voce_ou_pelo_atalho_do_windows(self):
        for argv in (["main_app.py"], ["main_app.py", "--minimizado"]):
            with self.subTest(argv=argv):
                self.assertTrue(guardiao.marcar_pedido_de_abertura(self.pasta, argv, agora=AGORA))
                self.assertEqual(guardiao.ler_estado(self.pasta)["aberto_em"], AGORA)

    def test_aberturas_automaticas_conferem_o_seu_sair_antes(self):
        for argv in (["main_app.py", "--reaberto"], ["main_app.py", "--reaberto", "--com-guardiao"], ["main_app.py", "--depois-de-entrar"]):
            with self.subTest(argv=argv):
                self.assertFalse(guardiao.marcar_pedido_de_abertura(self.pasta, argv, agora=AGORA))
                self.assertEqual(guardiao.ler_estado(self.pasta), {})


class TestOCasoDe0912(Base):
    def test_o_app_que_caiu_ao_abrir_volta_na_conferencia(self):
        guardiao._gravar_estado(self.pasta, {"aberto_em": AGORA - 34000, "saida_normal_em": AGORA - 32700})  # Aberto 14h26, Sair 14h48
        self.assertEqual(guardiao.decidir_conferencia(guardiao.ler_estado(self.pasta), AGORA), guardiao.VOCE_FECHOU)  # Antes: fechado a noite toda
        guardiao.marcar_pedido_de_abertura(self.pasta, ["main_app.py", "--minimizado"], agora=AGORA - 1800)  # 23h23: caiu no import
        self.assertEqual(guardiao.decidir_conferencia(guardiao.ler_estado(self.pasta), AGORA), guardiao.REABRIR)
        self.assertFalse(motor.voce_tinha_saido(self.pasta))  # A reabertura da conferência (--reaberto) não fecha calada

    def test_main_app_anota_antes_das_bibliotecas_grandes(self):
        with open(os.path.join(RAIZ, "main_app.py"), encoding="utf-8") as f:
            texto = f.read()
        self.assertLess(texto.index("guardiao.marcar_pedido_de_abertura("), texto.index("import customtkinter"))


if __name__ == "__main__":
    unittest.main()
