"""Lote 5.0.44: Treino técnico de TI (cartões e repetição espaçada). Sem IA e sem internet."""
import tkinter
import unittest
from datetime import datetime, timedelta

import customtkinter as ctk

from apoio import AmbienteDeTeste

import modules.painel_da_busca as painel_da_busca
import modules.radar_ti as radar_ti
import modules.treino_tecnico as treino
import modules.treino_tecnico_gui as treino_gui

AGORA = datetime(2026, 12, 19, 10, 0)


class TestCartoes(unittest.TestCase):
    def test_banco_bem_formado(self):
        ids = [c[0] for c in treino.CARTOES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 40)
        for id_, area, techs, pergunta, resposta in treino.CARTOES:
            self.assertTrue(pergunta.endswith("?") or pergunta.endswith("."), id_)
            self.assertGreater(len(resposta), 20, id_)
            for t in techs:  # Cada tecnologia citada existe no radar: o treino da tecnologia escolhida acha o cartão
                self.assertIn(t, radar_ti.TECNOLOGIAS, f"{id_}: {t}")

    def test_cada_area_do_radar_com_treino_tem_cartao(self):
        for tecnologia in ("Linux", "SQL", "Git", "Docker", "Redes", "Python"):
            self.assertTrue(any(tecnologia in c[2] for c in treino.CARTOES), tecnologia)


class TestRepeticao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_errou_volta_ja_e_acertou_espaca(self):
        self.assertEqual(treino.responder("git1", False, AGORA), 0)
        self.assertEqual(treino.proximo(tecnologia="Git", agora=AGORA)[0], "git1")  # Vencido: vem antes dos novos
        self.assertEqual(treino.responder("git1", True, AGORA), 1)
        self.assertNotEqual(treino.proximo(tecnologia="Git", agora=AGORA)[0], "git1")  # Volta só amanhã
        self.assertEqual(treino.proximo(tecnologia="Git", agora=AGORA + timedelta(days=1, minutes=1), fora=())[0], "git1")
        for _ in range(5):
            caixa = treino.responder("git1", True, AGORA)
        self.assertEqual(caixa, len(treino.DIAS_ENTRE_REVISOES) - 1)

    def test_pular_o_que_acabou_de_sair_e_filtros(self):
        primeiro = treino.proximo(area="SQL", agora=AGORA)
        self.assertEqual(primeiro[1], "SQL")
        segundo = treino.proximo(area="SQL", agora=AGORA, fora=[primeiro[0]])
        self.assertNotEqual(primeiro[0], segundo[0])
        self.assertIsNone(treino.proximo(area="Inexistente", agora=AGORA))

    def test_resumo_conta(self):
        antes = treino.resumo("Git", AGORA)
        self.assertEqual((antes["vistos"], antes["dominados"]), (0, 0))
        for _ in range(4):
            treino.responder("git2", True, AGORA)
        depois = treino.resumo("Git", AGORA)
        self.assertEqual((depois["vistos"], depois["dominados"]), (1, 1))
        self.assertEqual(depois["para_hoje"], antes["total"] - 1)


class TestJanela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_fluxo_do_cartao(self):
        refs = treino_gui.abrir(self.root, "Git")
        self.addCleanup(refs["dialogo"].destroy)
        primeira = refs["pergunta"].cget("text")
        self.assertIn("Git", primeira)
        self.assertEqual(refs["resposta"].cget("text"), "")
        refs["ver_resposta"]()
        self.assertNotEqual(refs["resposta"].cget("text"), "")
        refs["errei"]()
        self.assertEqual(refs["resposta"].cget("text"), "")
        self.assertIn("1/", refs["progresso"].cget("text"))
        self.assertNotEqual(refs["pergunta"].cget("text"), primeira)  # O que acabou de sair não repete na hora

    def test_botao_em_minha_busca(self):
        refs = painel_da_busca.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        textos = [b.cget("text") for q in refs["dialogo"].winfo_children() if isinstance(q, ctk.CTkFrame)
                  for b in q.winfo_children() if isinstance(b, ctk.CTkButton)]
        self.assertIn("🧠 Treino técnico de TI", textos)


if __name__ == "__main__":
    unittest.main()
