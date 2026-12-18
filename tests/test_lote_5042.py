"""Lote 5.0.42: contratos que você não quer (estágio, aprendiz...) ficam fora. Só textos de exemplo."""
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.condicoes_vaga as condicoes
import modules.config_manager as config_mgr
import modules.vagas_whatsapp as vagas


class TestContratoNaoAceito(unittest.TestCase):
    def test_nomes_e_acentos(self):
        self.assertEqual(condicoes.contrato_nao_aceito("Vaga de ESTÁGIO em TI", "estágio, PJ"), "Estágio")
        self.assertEqual(condicoes.contrato_nao_aceito("Estagiário de suporte", "estagio"), "Estágio")
        self.assertEqual(condicoes.contrato_nao_aceito("Programa Jovem Aprendiz", "aprendiz"), "Jovem aprendiz")
        self.assertEqual(condicoes.contrato_nao_aceito("Contrato PJ, remoto", "estágio; pj"), "PJ")

    def test_so_o_que_esta_na_lista(self):
        self.assertEqual(condicoes.contrato_nao_aceito("Vaga CLT, suporte técnico", "estágio"), "")
        self.assertEqual(condicoes.contrato_nao_aceito("Vaga de estágio", ""), "")
        self.assertEqual(condicoes.contrato_nao_aceito("", "estágio"), "")

    def test_filtro_das_vagas_usa_a_opcao(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        cfg = {"contratos_fora": "estágio", "palavras_chave_obrigatorias": "", "palavras_chave_proibidas": ""}
        with mock.patch.object(config_mgr, "get_config", return_value=cfg):
            ok, motivo = vagas.filtro_palavras("Estagiário de TI, envie o currículo para rh@exemplo.com")
            self.assertFalse(ok)
            self.assertIn("Estágio", motivo)
            self.assertTrue(vagas.filtro_palavras("Técnico de TI CLT, envie o currículo para rh@exemplo.com")[0])


if __name__ == "__main__":
    unittest.main()
