"""5.0.35: o feed do blog de vagas do DF. O anúncio inteiro vem no feed: a vaga entra com o contato, o cargo e a empresa do anúncio, e
nunca com o nome de quem escreveu o post. Quem já tem o app ganha o feed na lista uma vez só. Tudo com dados falsos, sem internet."""
import json
import os
import unittest
from email.utils import formatdate

from apoio import AmbienteDeTeste
from test_fontes_de_vagas import _ComAmbiente

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.fontes_de_vagas as fontes
import modules.vagas_whatsapp as vagas

# O rodapé que o blog põe em todo post: oferece um serviço de currículo pelo WhatsApp (não é contato da vaga) e diz quem escreveu o post
RODAPE = ('<p>Quer aumentar suas chances de contratação? Fazemos seu currículo profissional por apenas 25,00! Solicite o seu pelo '
          '<a href="https://wa.me/5561900001234">WhatsApp</a>.</p><p>O post foi publicado por Fulana Exemplo no site Blog de Vagas Exemplo.</p>')


def _item(numero, titulo, corpo):
    return (f"<item><title>{titulo}</title><link>https://www.horadoempregodf.com.br/vaga-{numero}/</link>"
            f"<dc:creator><![CDATA[Fulana Exemplo]]></dc:creator><pubDate>{formatdate(usegmt=True)}</pubDate><category>Regime CLT</category>"
            f"<content:encoded><![CDATA[{corpo}{RODAPE}]]></content:encoded></item>")


FEED = ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>Blog de Vagas Exemplo</title>'
        + _item(1, "Mercado Exemplo está a recrutar para o cargo de Auxiliar de Estoque com Salário de R$ 1.800,00",
                "<p>Cargo: Auxiliar de Estoque<br>Empresa: Mercado Exemplo<br>Local de trabalho: Taguatinga – DF</p><p>Como se candidatar:</p>"
                "<p>Envie o seu currículo em formato PDF para o e-mail rh@mercadoexemplo.com.br</p>")
        + _item(2, "Padaria Exemplo está recrutando profissionais para os cargos de Balconista e Atendente",
                "<p>Empresa: Padaria Exemplo</p><p>Cargos: Balconista e Atendente</p><p>Interessados devem enviar o currículo pelo WhatsApp (61) 90000-4333</p>")
        + _item(3, "Loja Exemplo abre vaga de Vendedor", "<p>Cargo: Vendedor<br>Empresa: Loja Exemplo</p><p>Inscrições no site da loja.</p>")
        + "</channel></rss>")


class TestLerOFeed(unittest.TestCase):
    def test_cargo_e_empresa_vem_do_anuncio_e_nunca_de_quem_escreveu_o_post(self):
        mercado, padaria, loja = fontes.ler_feed(FEED)
        self.assertEqual((mercado["cargo"], mercado["empresa"]), ("Auxiliar de Estoque", "Mercado Exemplo"))
        self.assertEqual([padaria["empresa"], loja["empresa"]], ["Padaria Exemplo", "Loja Exemplo"])
        self.assertNotIn("Fulana", " ".join(v["empresa"] + v["cargo"] for v in (mercado, padaria, loja)))

    def test_post_com_dois_cargos_fica_com_o_titulo(self):
        self.assertEqual(fontes.ler_feed(FEED)[1]["cargo"], "Padaria Exemplo está recrutando profissionais para os cargos de Balconista e Atendente")


class TestVagasDoFeed(_ComAmbiente):
    def setUp(self):
        super().setUp()
        config_mgr._current_config.update(fontes_sites=config_mgr.FEED_DO_DF)

    def test_cada_vaga_entra_com_o_contato_do_anuncio_e_espera_o_seu_clique(self):
        self.assertEqual(len(self._ler({config_mgr.FEED_DO_DF: FEED})), 3)
        tabela = {v["empresa"]: v for v in cand_db.listar_vagas_recebidas()}
        mercado, padaria, loja = tabela["Mercado Exemplo"], tabela["Padaria Exemplo"], tabela["Loja Exemplo"]
        self.assertEqual((mercado["decisao"], mercado["email"], mercado["cargo"]), (vagas.AGUARDANDO, "rh@mercadoexemplo.com.br", "Auxiliar de Estoque"))
        self.assertEqual(mercado["contato_origem"], vagas.NO_TEXTO_DA_VAGA)
        self.assertEqual((padaria["decisao"], padaria["whatsapp"]), (vagas.VIA_WHATSAPP, "61900004333"))
        self.assertEqual((loja["decisao"], loja["whatsapp"]), (vagas.INSCRICAO_LINK, ""))  # O WhatsApp do rodapé é o serviço de currículo do blog
        self.assertEqual({v["origem"] for v in tabela.values()}, {"Hora do Emprego DF"})
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.assertEqual(cand_db.listar(), [])  # Nada sai sem o seu 'Enviar agora'
        self.assertEqual(self.internet.pedidos, [config_mgr.FEED_DO_DF])  # O anúncio já veio no feed: nenhuma página do blog é aberta


class TestFeedNaListaDeQuemJaTemOApp(unittest.TestCase):
    ANTIGA = " ".join(url for url in config_mgr.FONTES_PADRAO.split() if url != config_mgr.FEED_DO_DF and url not in config_mgr.FONTES_DO_ENTORNO)

    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def _carregar(self, **cfg):
        with open(config_mgr.CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        return config_mgr.carregar_configuracoes()

    def test_a_lista_do_df_ganha_o_feed_uma_vez(self):
        self.assertEqual(self._carregar(fontes_sites=self.ANTIGA)["fontes_sites"],
                         f"{self.ANTIGA} {config_mgr.FEED_DO_DF} {' '.join(config_mgr.FONTES_DO_ENTORNO)}")
        with open(config_mgr.CONFIG_FILE, encoding="utf-8") as f:
            gravado = json.load(f)
        self.assertIn("feed_do_df_5035", gravado["migracoes_feitas"])
        self.assertEqual(config_mgr.carregar_configuracoes()["fontes_sites"].split().count(config_mgr.FEED_DO_DF), 1)

    def test_se_voce_tirar_o_feed_depois_ele_nao_volta(self):
        self._carregar(fontes_sites=self.ANTIGA)
        with open(config_mgr.CONFIG_FILE, encoding="utf-8") as f:
            gravado = json.load(f)
        gravado["fontes_sites"] = self.ANTIGA  # Você tirou em Configurações
        with open(config_mgr.CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(gravado, f)
        self.assertEqual(config_mgr.carregar_configuracoes()["fontes_sites"], self.ANTIGA)

    def test_lista_de_outra_cidade_fica_como_esta(self):
        outra = "https://portal.gupy.io/job-search/state=Goi%C3%A1s https://exemplo.com.br/vagas/feed"
        self.assertEqual(self._carregar(fontes_sites=outra)["fontes_sites"], outra)

    def test_quem_ja_tinha_o_feed_ganha_o_entorno_uma_vez(self):
        """13/12/2026: você pediu as vagas de Valparaíso, Luziânia, Cidade Ocidental e do Entorno em geral."""
        com_o_feed = f"{self.ANTIGA} {config_mgr.FEED_DO_DF}"
        cfg = self._carregar(fontes_sites=com_o_feed, migracoes_feitas=["segundo_plano_4170", "feed_do_df_5035"])
        self.assertEqual(cfg["fontes_sites"], f"{com_o_feed} {' '.join(config_mgr.FONTES_DO_ENTORNO)}")
        self.assertIn("entorno_5037", cfg["migracoes_feitas"])
        self.assertEqual(config_mgr.carregar_configuracoes()["fontes_sites"].split().count(config_mgr.FONTES_DO_ENTORNO[0]), 1)
        self.assertTrue(config_mgr.FONTES_DO_ENTORNO[0].endswith("state=Goi%C3%A1s&city=Valpara%C3%ADso%20de%20Goi%C3%A1s"))
        self.assertEqual({fontes._site(url) for url in config_mgr.FONTES_DO_ENTORNO}, {"gupy.io", "bne.com.br"})

    def test_quem_instala_agora_tem_o_entorno_uma_vez(self):
        if os.path.exists(config_mgr.CONFIG_FILE):
            os.remove(config_mgr.CONFIG_FILE)
        lista = config_mgr.carregar_configuracoes()["fontes_sites"].split()
        self.assertEqual([lista.count(url) for url in config_mgr.FONTES_DO_ENTORNO], [1] * len(config_mgr.FONTES_DO_ENTORNO))

    def test_quem_instala_agora_tem_o_feed_uma_vez(self):
        if os.path.exists(config_mgr.CONFIG_FILE):
            os.remove(config_mgr.CONFIG_FILE)
        self.assertEqual(config_mgr.carregar_configuracoes()["fontes_sites"].split().count(config_mgr.FEED_DO_DF), 1)


if __name__ == "__main__":
    unittest.main()
