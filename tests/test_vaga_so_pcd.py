"""Vaga só para PcD (pelo título) perde pontos na fila, a não ser que você marque que é PcD (4.24.4)."""
import unittest

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.prioridade_vagas as prioridade
import modules.vagas_whatsapp as vagas


class TestTituloSoPcd(unittest.TestCase):
    def test_titulos_reais_so_para_pcd(self):
        for cargo in ("Auxiliar Administrativo-Pcd", "Promotor (A) De Vendas - Vaga Afirmativa PCD (Brasília/DF)",
                      "ADMINISTRATIVO I - FILIAL| AFIRMATIVA PARA PESSOA COM DEFICIÊNCIA | TAGUATINGA/DF", "Repositor | Vaga Exclusiva Para PCD",
                      "Promotor De Vendas E Atendimento - Banco De Talentos - Brasilia/ DF(Vagas Exclusivas PCD)", "Atendente De Loja - PCD",
                      "AUXILIAR ADMINISTRATIVO - LOGÍSTICA - EXCLUSIVA PESSOAS COM DEFICIÊNCIA - CEILÂNDIA"):
            self.assertTrue(prioridade.so_para_pcd(cargo), cargo)

    def test_nao_e_so_para_pcd(self):
        for cargo in ("Atendente de Loja - também para PcD", "Vendedor - vagas para PcD e não PcD", "Auxiliar de Estoque", "",
                      None, "Consultor Técnico Jr TI - Vaga Afirmativa para Pessoas Pretas e Pardas", "Assistente de Compras",
                      "Operador de Caixa - inclusive PcD"):
            self.assertFalse(prioridade.so_para_pcd(cargo), cargo)


class TestPrioridadeSoPcd(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_perde_pontos_e_explica(self):
        pontos, fatores = prioridade.calcular({"cargo": "Atendente de Loja PCD", "local": "São Paulo", "texto": ""}, 80)
        self.assertEqual(pontos, 80 - 40)
        self.assertIn("só para PcD -40", fatores)
        self.assertIn("sou_pcd", fatores)

    def test_sou_pcd_conta_como_qualquer_outra(self):
        config_mgr._current_config["sou_pcd"] = True
        self.assertEqual(prioridade.calcular({"cargo": "Atendente de Loja PCD", "local": "São Paulo", "texto": ""}, 80), (80, "nota 80"))

    def test_so_o_titulo_conta(self):
        vaga = {"cargo": "Atendente de Loja", "local": "São Paulo", "texto": "Vaga também para pessoas com deficiência (PcD)."}
        self.assertEqual(prioridade.calcular(vaga, 80), (80, "nota 80"))

    def test_nunca_fica_negativa(self):
        self.assertEqual(prioridade.calcular({"cargo": "Repositor PCD", "local": "São Paulo", "texto": ""}, 10)[0], 0)


class TestRebaixarAsAntigas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _vaga(self, cargo, prioridade_atual, decisao=vagas.INSCRICAO_LINK):
        return cand_db.registrar_vaga_recebida(cargo=cargo, decisao=decisao, link="https://x.gupy.io/jobs/1", prioridade=prioridade_atual,
                                               fatores_prioridade="nota 85")

    def test_uma_vez_so_e_so_as_abertas_so_pcd(self):
        pcd = self._vaga("ADMINISTRATIVO I | AFIRMATIVA PARA PESSOA COM DEFICIÊNCIA", 85)
        comum = self._vaga("Auxiliar Administrativo", 88)
        enviada = self._vaga("Atendente PCD", 90, decisao=vagas.ENVIADA)
        self.assertEqual(vagas.rebaixar_as_so_pcd(), 1)
        linha = cand_db.obter_vaga_recebida(pcd)
        self.assertEqual(linha["prioridade"], 45)
        self.assertTrue(linha["fatores_prioridade"].startswith("nota 85, só para PcD -40"))
        self.assertEqual(cand_db.obter_vaga_recebida(comum)["prioridade"], 88)
        self.assertEqual(cand_db.obter_vaga_recebida(enviada)["prioridade"], 90)
        self.assertEqual(vagas.rebaixar_as_so_pcd(), 0)  # A segunda vez não tira de novo
        self.assertEqual(cand_db.obter_vaga_recebida(pcd)["prioridade"], 45)

    def test_sou_pcd_nao_mexe(self):
        config_mgr._current_config["sou_pcd"] = True
        pcd = self._vaga("Atendente de Loja - PCD", 85)
        self.assertEqual(vagas.rebaixar_as_so_pcd(), 0)
        self.assertEqual(cand_db.obter_vaga_recebida(pcd)["prioridade"], 85)


if __name__ == "__main__":
    unittest.main()
