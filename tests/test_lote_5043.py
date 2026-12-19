"""Lote 5.0.43: Radar de tecnologias, trilha de estudo e artigo para o blog. Só vagas de exemplo e IA falsa."""
import os
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste

import modules.artigo_ti as artigo_ti
import modules.candidaturas as cand_db
import modules.painel_da_busca as painel_da_busca
import modules.radar_gui as radar_gui
import modules.radar_ti as radar_ti


class TestRadar(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_reconhece_sem_confundir(self):
        achadas = radar_ti.tecnologias_no_texto("Vaga: JavaScript e React, banco PostgreSQL, C# e .NET. Conhecimento em Redes e Linux.")
        self.assertTrue({"JavaScript", "React", "PostgreSQL", "C#", ".NET", "Redes", "Linux"} <= achadas)
        self.assertNotIn("Java", achadas)  # JavaScript não é Java
        self.assertNotIn("Go", radar_ti.tecnologias_no_texto("Vamos go para a reunião"))

    def _vagas(self, textos, categoria="TI"):
        for i, t in enumerate(textos):
            cand_db.registrar_vaga_recebida(email=f"v{i}@exemplo.com", empresa=f"Empresa {i}", cargo="Analista", texto=t, categoria=categoria)

    def test_ranking_e_o_que_falta_no_curriculo(self):
        self._vagas(["Python e Docker", "Python, SQL", "Python e Linux", "Docker e SQL", "Python"])
        dados = radar_ti.radar(texto_do_curriculo="Sei Python e SQL.")
        self.assertEqual(dados["vagas"], 5)
        self.assertEqual(dados["itens"][0]["nome"], "Python")
        self.assertEqual(dados["itens"][0]["quantas"], 4)
        tenho = {i["nome"]: i["tenho"] for i in dados["itens"]}
        self.assertTrue(tenho["Python"] and tenho["SQL"])
        self.assertFalse(tenho["Docker"])
        texto = radar_ti.texto_do_radar(dados)
        self.assertIn("✘ Docker", texto)
        self.assertIn("✔ Python", texto)

    def test_so_conta_vaga_de_ti_e_avisa_quando_e_cedo(self):
        self._vagas(["Python"] * 6, categoria="Administrativo")
        dados = radar_ti.radar()
        self.assertEqual(dados["vagas"], 0)
        self.assertTrue(dados["cedo"])
        self.assertIn("cedo", radar_ti.texto_do_radar(dados))

    def test_trilha_tem_links_de_busca(self):
        links = dict(radar_ti.trilha("C#"))
        self.assertTrue(all(v.startswith("https://") for v in links.values()))
        self.assertIn("C%23", links["Cursos gratuitos"])


class TestArtigo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_escreve_e_salva_com_cabecalho(self):
        falsa = {"titulo": "Docker para iniciantes", "texto": "## O que é\nContêiner.", "tags": ["#docker", "devops"]}
        with mock.patch.object(artigo_ti.ia, "gerar_json", return_value=falsa) as ia:
            titulo, texto, tags, avisos = artigo_ti.escrever("Docker")
        self.assertEqual((titulo, avisos, tags), ("Docker para iniciantes", [], ["docker", "devops"]))
        self.assertEqual(ia.call_count, 1)
        caminho = artigo_ti.salvar(titulo, texto, tags)
        self.assertTrue(caminho.startswith(os.path.abspath(self.ambiente.pasta.name)))
        conteudo = open(caminho, encoding="utf-8").read()
        self.assertTrue(conteudo.startswith("---\ntitle: Docker para iniciantes\npublished: false"))
        self.assertIn("docker-para-iniciantes", os.path.basename(caminho))

    def test_vivencia_inventada_tenta_de_novo_e_avisa(self):
        ruim = {"titulo": "X", "texto": "No meu trabalho eu uso Docker todo dia.", "tags": []}
        with mock.patch.object(artigo_ti.ia, "gerar_json", return_value=ruim) as ia:
            *_, avisos = artigo_ti.escrever("Docker")
        self.assertEqual(ia.call_count, 2)
        self.assertEqual(len(avisos), 1)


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

    def test_minha_busca_tem_o_botao_do_radar(self):
        refs = painel_da_busca.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        textos = [b.cget("text") for q in refs["dialogo"].winfo_children() if isinstance(q, ctk.CTkFrame)
                  for b in q.winfo_children() if isinstance(b, ctk.CTkButton)]
        self.assertIn("🧭 Radar de tecnologias", textos)

    def test_janela_do_radar_e_a_trilha(self):
        for i in range(6):
            cand_db.registrar_vaga_recebida(email=f"v{i}@exemplo.com", empresa=f"E{i}", cargo="Dev", texto="Python e Docker", categoria="TI")
        with mock.patch.object(radar_gui, "_texto_do_meu_curriculo", return_value="Python"), mock.patch.object(radar_gui.webbrowser, "open") as abrir:
            refs = radar_gui.abrir(self.root)
            self.addCleanup(refs["dialogo"].destroy)
            self.assertIn("✘ Docker", refs["caixa"].get("1.0", "end"))
            self.assertEqual(refs["escolha"].get(), "Docker")
            refs["trilha"]()
        self.assertEqual(abrir.call_count, 4)


if __name__ == "__main__":
    unittest.main()
