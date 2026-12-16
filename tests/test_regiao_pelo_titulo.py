"""5.0.33: em 11/12/2026 a lista da Gupy deu 'Brasília, Distrito Federal' como local da vaga 'Pessoa Consultora de Vendas - Boticário
Shopping Villa Lobos| São Paulo/SP', que entrou na tabela com prioridade 98 (Brasília +10). No banco havia mais duas assim (Cuiabá/MT e uma
rodovia de SP). Quando a lista diz DF e o título diz a UF de outro estado, vale o título."""
import unittest

from test_fontes_de_vagas import LISTA_GUPY, _ComAmbiente, _gupy, _vaga_gupy

import modules.config_manager as config_mgr
import modules.fontes_de_vagas as fontes

FORA = ("Pessoa Consultora de Vendas - Boticário Shopping Villa Lobos| São Paulo/SP", "PROMOTOR DE VENDAS I - CUIABÁ MT",
        "FRENTISTA - ROD. FERNÃO DIAS KM44/SP")  # Os três títulos reais
DENTRO = ("Vendedor - Valparaíso de Goiás/GO", "PROMOTOR DE VENDAS BRASILIA - DF", "Auxiliar de Loja - Brasília/DF e São Paulo/SP",
          "Técnico de Suporte N1 - Presencial em Brasília/DF", "Analista de Suporte - SP")  # A última é remota


class TestRegiaoPeloTitulo(_ComAmbiente):
    def test_titulo_de_outro_estado_fica_de_fora(self):
        vagas_gupy = [_vaga_gupy(n, nome=cargo, empresa=f"Empresa {n}", workplaceType="remote" if cargo.endswith("- SP") else "on-site")
                      for n, cargo in enumerate(FORA + DENTRO, 1)]
        novas = self._ler({LISTA_GUPY: _gupy(*vagas_gupy)})
        self.assertEqual(sorted(v["cargo"] for v in novas), sorted(DENTRO))

    def test_a_regra_direto(self):
        cfg = config_mgr.get_config()
        for cargo in FORA + ("Estoquista - Goiânia/GO", "Atendente | Unaí - MG"):
            self.assertFalse(fontes._na_regiao({"cargo": cargo, "local": "Brasília, Distrito Federal"}, cfg), cargo)
        for cargo in DENTRO[:-1] + ("Atendente de Loja - Luziânia - GO", "Desenvolvedor PL", "Analista de TI", "Vendas na Asa Sul (SP Alimentos)"):
            self.assertTrue(fontes._na_regiao({"cargo": cargo, "local": "Brasília, DF"}, cfg), cargo)
        self.assertTrue(fontes._na_regiao({"cargo": "Atendente de SAC - São Paulo/SP", "local": "Brasília, DF",
                                           "texto": "Trabalho 100% remoto, de casa."}, cfg))

    def test_quem_procura_em_outro_estado_nao_muda(self):
        cfg = {**config_mgr.get_config(), "regioes_preferidas": "São Paulo, Osasco"}
        self.assertTrue(fontes._na_regiao({"cargo": "Auxiliar Administrativo - SP", "local": "São Paulo, São Paulo"}, cfg))
        self.assertTrue(fontes._na_regiao({"cargo": "Auxiliar de Loja - Osasco/SP", "local": "Osasco, SP"}, cfg))
        self.assertFalse(fontes._na_regiao({"cargo": "Auxiliar de Loja - Campinas/SP", "local": "Campinas, SP"}, cfg))


if __name__ == "__main__":
    unittest.main()
