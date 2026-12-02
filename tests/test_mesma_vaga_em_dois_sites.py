"""A mesma vaga publicada em dois sites, com o nome da empresa escrito de outro jeito, cai como repetida."""
import unittest
from unittest import mock

from apoio import AmbienteDeTeste  # noqa: F401 (põe a pasta do app no caminho)
import modules.candidaturas as cand_db


class TestMesmaEmpresa(unittest.TestCase):
    def test_nomes_dos_sites_que_sao_a_mesma_empresa(self):
        # Pares vistos na leitura real dos sites, de 15/11 a 29/11/2026.
        for a, b in [("EVER TRADE", "EVER Trade Marketing"), ("Adecco", "ADECCO - MATRIZ"), ("PROFARMA", "Grupo Profarma"),
                     ("MAXIMIZA DF ADMINISTRACAO E CORRETAGEM DE SEGUROS EIRELI", "Maximiza DF Administração e Corretagem de Seguros"),
                     ("RHF TALENTOS", "RHF Talentos - Valparaíso de Goiás/GO"), ("Lojas Exemplo S.A.", "LOJAS EXEMPLO")]:
            self.assertTrue(cand_db.mesma_empresa(a, b), (a, b))

    def test_empresas_diferentes(self):
        for a, b in [("IEL - Instituto Euvaldo Lodi", "IEL SP"), ("Grupo Leger", "CHACUR E BORDIN"), ("Zelo", "RHF TALENTOS"),
                     ("Empresa Confidencial", "Empresa confidencial"), ("Grupo", "Grupo"), ("", ""), ("Oba", "Oba Hortifruti")]:
            self.assertFalse(cand_db.mesma_empresa(a, b), (a, b))

    def test_vaga_ja_na_tabela_com_o_nome_de_outro_site(self):
        recentes = [{"empresa": "EVER Trade Marketing", "cargo": "Vendedor Externo PDV"}]
        with mock.patch.object(cand_db, "vagas_recentes", return_value=recentes):
            self.assertTrue(cand_db.vaga_ja_na_tabela("EVER TRADE", "Vendedor externo PDV"))
            self.assertFalse(cand_db.vaga_ja_na_tabela("EVER TRADE", "Promotor Comercial"))
            self.assertFalse(cand_db.vaga_ja_na_tabela("Empresa confidencial", "Vendedor Externo PDV"))


if __name__ == "__main__":
    unittest.main()
