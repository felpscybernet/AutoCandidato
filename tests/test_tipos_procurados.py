"""Tipos de vaga que você procura (5.0.37): os sites, as Agências do Trabalhador e 'Enviar todas as pendentes' ficam só com eles; vazio
é todos, como antes. 13/12/2026: o blog de vagas do DF trazia loja, restaurante e supermercado, e você procura TI. Dados falsos."""
import unittest

from apoio import AmbienteDeTeste

import modules.agencias_trabalhador as agencias
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.config_manager as config_mgr
import modules.fontes_de_vagas as fontes
import modules.vagas_whatsapp as vagas


class TestTiposProcurados(unittest.TestCase):
    def test_nomes_abreviados_sem_acento_e_vazio(self):
        self.assertEqual(categorias.procurados({"tipos_de_vaga": "ti, adm"}), {categorias.TI, categorias.ADMINISTRATIVO})
        self.assertEqual(categorias.procurados({"tipos_de_vaga": " Atendimento ,OPERACIONAL"}), {categorias.ATENDIMENTO, categorias.OPERACIONAL})
        self.assertEqual(categorias.procurados({"tipos_de_vaga": ""}), set())
        self.assertEqual(categorias.procurados({"tipos_de_vaga": "a, xyz"}), set())  # Uma letra só ou nome que não existe: nada muda


class TestSitesSoComOsTipos(unittest.TestCase):
    CFG = {**config_mgr.DEFAULT_CONFIG, "tipos_de_vaga": "TI, Administrativo"}

    def _serve(self, cargo, texto="", feed=False, cfg=None):
        return fontes._titulo_serve({"cargo": cargo, "texto": texto, "feed": feed}, cfg or self.CFG)

    def test_feed_de_loja_e_restaurante_fica_de_fora(self):
        self.assertFalse(self._serve("Operador(a) de Loja", "Mercado Exemplo contrata. Atividades: atendimento ao cliente, caixa e reposição.", feed=True))
        self.assertFalse(self._serve("Atendente de Restaurante", "Atendimento no salão e no caixa.", feed=True))
        self.assertTrue(self._serve("Auxiliar Administrativo", "Rotinas administrativas, planilhas no Excel e arquivo de documentos.", feed=True))
        self.assertTrue(self._serve("Operador(a) de Loja", "Atendimento ao cliente e caixa.", feed=True, cfg=config_mgr.DEFAULT_CONFIG))  # Vazio: todos

    def test_so_pelo_titulo_e_depois_com_a_pagina(self):
        self.assertTrue(self._serve("Desenvolvedor Python Júnior"))
        self.assertFalse(self._serve("Repositor"))
        self.assertFalse(self._serve("Frentista"))
        self.assertTrue(self._serve("Técnico de Suporte"))  # O título não diz o tipo: vale abrir a página
        self.assertTrue(self._serve("Técnico de Suporte", "Help desk, suporte de TI e redes de computadores."))
        self.assertFalse(self._serve("Técnico de Suporte", "Atendimento ao cliente na loja e operação de caixa."))
        self.assertTrue(self._serve("Técnico de Suporte", "Técnico de Suporte\nhttps://exemplo.com.br/vaga/1"))  # Alerta por e-mail sem a página

    def test_agencias_do_trabalhador_so_com_os_tipos(self):
        self.assertTrue(agencias.combina("Auxiliar administrativo", self.CFG))
        self.assertFalse(agencias.combina("Operador de caixa", self.CFG))
        self.assertFalse(agencias.combina("Repositor de mercadorias", self.CFG))
        self.assertTrue(agencias.combina("Operador de caixa", {**config_mgr.DEFAULT_CONFIG, "fontes_palavras_fora": ""}))  # Vazio: todos


class TestPendentesSoComOsTipos(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_enviar_todas_as_pendentes_fica_com_os_tipos_escolhidos(self):
        ti = cand_db.registrar_vaga_recebida(cargo="Suporte de TI", email="rh@empresaexemplo.com.br", decisao=vagas.AGUARDANDO, categoria=categorias.TI)
        loja = cand_db.registrar_vaga_recebida(cargo="Operador de Loja", email="rh@mercadoexemplo.com.br", decisao=vagas.AGUARDANDO,
                                               categoria=categorias.ATENDIMENTO)
        frentista = cand_db.registrar_vaga_recebida(cargo="Frentista", whatsapp="61900004333", decisao=vagas.VIA_WHATSAPP, categoria=categorias.OPERACIONAL)
        sem_tipo = cand_db.registrar_vaga_recebida(cargo="Vaga", email="rh@outraexemplo.com.br", decisao=vagas.AGUARDANDO)
        self.assertEqual({v["id"] for v in vagas.vagas_pendentes()}, {ti, loja, frentista, sem_tipo})  # Vazio: todas, como antes
        config_mgr._current_config["tipos_de_vaga"] = "TI, Administrativo"
        self.assertEqual([v["id"] for v in vagas.vagas_pendentes()], [ti])


if __name__ == "__main__":
    unittest.main()
