"""Lote 5.0.49: Trilha de carreira em TI. Tudo local, sem internet."""
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.painel_da_busca as painel_da_busca
import modules.radar_ti as radar_ti
import modules.trilha_carreira as trilha
import modules.trilha_carreira_gui as trilha_gui


class TestTrilha(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_ids_unicos_e_tecnologias_existem_no_radar(self):
        ids = [i[0] for _, i in trilha.itens()]
        self.assertEqual(len(ids), len(set(ids)))
        for _, i in trilha.itens():
            self.assertIn(i[1], (trilha.HABILIDADE, trilha.CERTIFICACAO, trilha.PROJETO))
            if i[3]:
                self.assertIn(i[3], radar_ti.TECNOLOGIAS, i)

    def test_cada_degrau_tem_habilidade_certificacao_e_projeto(self):
        for d in trilha.DEGRAUS:
            self.assertEqual({i[1] for i in d[3]}, {trilha.HABILIDADE, trilha.CERTIFICACAO, trilha.PROJETO}, d[0])

    def test_marcar_guarda_e_avanca_o_proximo_passo(self):
        self.assertEqual(trilha.proximo_passo()[1][0], "n1a")
        trilha.marcar("n1a")
        trilha.marcar("n1b")
        self.assertTrue(trilha.feito("n1a"))
        self.assertEqual(trilha.progresso("n1"), (2, 5))
        self.assertEqual(trilha.proximo_passo()[1][0], "n1c")
        trilha.marcar("n1a", False)
        self.assertEqual(trilha.proximo_passo()[1][0], "n1a")

    def test_item_desconhecido_e_recusado(self):
        with self.assertRaises(ValueError):
            trilha.marcar("x9")

    def test_trilha_completa(self):
        for _, i in trilha.itens():
            trilha.marcar(i[0])
        self.assertIsNone(trilha.proximo_passo())
        self.assertIn("Trilha completa", trilha.texto_do_resumo())

    def test_link_de_estudo_e_busca_codificada(self):
        link = trilha.link_de_estudo(("a", trilha.CERTIFICACAO, "CCNA (Cisco) ou CompTIA Security+", ""))
        self.assertTrue(link.startswith("https://www.google.com/search?q="))
        self.assertNotIn(" ", link)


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

    def test_marcar_na_janela_salva_e_atualiza_o_proximo_passo(self):
        refs = trilha_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        self.assertIn("Instalar e formatar", refs["proximo"].cget("text"))
        refs["caixas"]["n1a"].select()
        refs["clicou"]("n1a")
        self.assertTrue(trilha.feito("n1a"))
        self.assertIn("Atender chamados", refs["proximo"].cget("text"))

    def test_botao_na_minha_busca(self):
        refs = painel_da_busca.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        textos = [b.cget("text") for q in refs["dialogo"].winfo_children() if isinstance(q, ctk.CTkFrame)
                  for b in q.winfo_children() if isinstance(b, ctk.CTkButton)]
        self.assertIn("🎓 Trilha de carreira em TI", textos)

    def test_sem_radar_a_janela_abre(self):
        with mock.patch.object(radar_ti, "radar", side_effect=RuntimeError("sem banco")):
            refs = trilha_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        self.assertTrue(refs["caixas"])


if __name__ == "__main__":
    unittest.main()
