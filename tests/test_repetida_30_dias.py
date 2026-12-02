"""4.25.6: a vaga repetida é achada nos 30 dias inteiros, mesmo com mais de 300 vagas novas depois dela."""
import unittest

from apoio import AmbienteDeTeste
import modules.candidaturas as cand_db
import modules.vagas_whatsapp as vagas_whatsapp

TEXTO = ("Atendente de restaurante na Asa Sul, escala 6x1, salário e benefícios, envie o currículo hoje mesmo para a seleção da loja.")


class TestRepetidaNosTrintaDias(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.antiga = cand_db.registrar_vaga_recebida(origem="Gupy", cargo="Atendente de Restaurante", empresa="Restaurante Exemplo",
                                                      texto=TEXTO)
        for i in range(320):  # Mais que as 300 linhas do limite padrão de vagas_recentes
            cand_db.registrar_vaga_recebida(origem="InfoJobs", cargo=f"Vaga {i}", empresa=f"Empresa {i}", texto=f"Outra vaga {i}")

    def tearDown(self):
        self.ambiente.encerrar()

    def test_site(self):
        self.assertTrue(cand_db.vaga_ja_na_tabela("Restaurante Exemplo", "Atendente de Restaurante"))

    def test_anuncio_parecido(self):
        parecida = vagas_whatsapp.vaga_parecida({"cargo": "Atendente de Restaurante", "texto": TEXTO + " "})
        self.assertEqual(parecida and parecida["id"], self.antiga)


if __name__ == "__main__":
    unittest.main()
