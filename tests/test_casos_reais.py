"""Casos reais: anúncios de verdade, sem e-mail e sem telefone, guardados pelo botão Caso de teste. Se um leitor mudar o que entende de um deles, este teste avisa."""
import glob
import json
import os
import unittest
from datetime import date

import apoio  # noqa: F401
import modules.laboratorio_ia as laboratorio

PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "casos_reais")


class TestCasosReais(unittest.TestCase):
    def test_ha_casos_guardados(self):
        self.assertGreaterEqual(len(glob.glob(os.path.join(PASTA, "caso_*.json"))), 3)

    def test_leitores_continuam_entendendo_igual(self):
        for caminho in sorted(glob.glob(os.path.join(PASTA, "caso_*.json"))):
            with open(caminho, encoding="utf-8") as arquivo:
                caso = json.load(arquivo)
            with self.subTest(os.path.basename(caminho)):
                self.assertEqual(laboratorio.resultado_dos_leitores(caso["texto"], date.fromisoformat(caso["data"])), caso["esperado"])

    def test_nenhum_caso_tem_contato_de_verdade(self):
        for caminho in sorted(glob.glob(os.path.join(PASTA, "caso_*.json"))):
            with open(caminho, encoding="utf-8") as arquivo:
                texto = json.load(arquivo)["texto"]
            self.assertEqual(laboratorio.anonimizar(texto), texto, os.path.basename(caminho))


if __name__ == "__main__":
    unittest.main()
