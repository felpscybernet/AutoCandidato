"""Agências do Trabalhador do DF (agencias_trabalhador.py): o feed de exemplo imita o do site (RSS com o texto completo em content:encoded,
tabela por ocupação e tabela por região), com números inventados. Nenhum teste usa a rede."""
import unittest
from datetime import datetime, timedelta
from email.utils import format_datetime
from unittest import mock

from apoio import AmbienteDeTeste

import modules.agencias_trabalhador as agencias
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.notificacoes as notificacoes
import modules.proximas_acoes as proximas_acoes
import modules.vagas_whatsapp as vagas

TABELAS = """<p>Veja as ocupações:</p>
<h2>Quais ocupações têm mais vagas e quanto pagam?</h2>
<table><thead><tr><th>Ocupação</th><th>Vagas</th><th>Salário informado</th></tr></thead>
<tbody><tr><td>Operador de caixa</td><td>120</td><td>R$ 1.680 a R$ 1.790</td></tr>
<tr><td>Repositor de mercadorias</td><td>75</td><td>R$ 1.700</td></tr>
<tr><td>Motorista de caminhão</td><td>40</td><td>R$ 2.900</td></tr>
<tr><td>Atendente de lanchonete</td><td>1.020</td><td>&nbsp;</td></tr>
<tr><td>Auxiliar administrativo</td><td>12</td><td>R$ 1.900</td></tr></tbody></table>
<h2>Onde estão as vagas?</h2>
<table><tr><th>Região</th><th>Vagas</th></tr><tr><td>Ceilândia</td><td>210</td></tr><tr><td>Gama</td><td>95</td></tr>
<tr><td>Taguatinga</td><td>130</td></tr><tr><td>Local de trabalho não fixo</td><td>300</td></tr><tr><td>Santa Maria</td><td>20</td></tr></table>"""


def _feed(*itens):
    corpo = "".join(f"""<item><title>{titulo}</title><link>{link}</link><pubDate>{format_datetime(data)}</pubDate>
<description><![CDATA[Resumo]]></description><content:encoded><![CDATA[{html}]]></content:encoded></item>""" for titulo, link, data, html in itens)
    return (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">'
            f"<channel><title>Agências do trabalhador</title>{corpo}</channel></rss>")


class TestAgenciasDoTrabalhador(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(agencias_trabalhador_ativo=True, fontes_palavras_fora="motorista")
        self.agora = datetime.now().astimezone()
        self.feed = _feed(("Agências do Trabalhador do DF têm 1.267 vagas, 1.100 sem exigir experiência", "https://exemplo.test/agencias-hoje", self.agora, TABELAS),
                          ("Agências do Trabalhador no DF: endereços e telefones de cada unidade", "https://exemplo.test/enderecos", self.agora, "<p>Endereços</p>"),
                          ("Agências do Trabalhador do DF têm 900 vagas", "https://exemplo.test/agencias-velha", self.agora - timedelta(days=10), TABELAS))
        self.avisos = []
        aviso = mock.patch.object(notificacoes, "notificar", side_effect=lambda titulo, texto, **_: self.avisos.append((titulo, texto)))
        aviso.start()
        self.addCleanup(aviso.stop)

    def _verificar(self, feed=None, permitido=True, **extras):
        return agencias.verificar(forcar=True, baixar=lambda url: (feed or self.feed, url, "application/rss+xml"), permitido=lambda url: permitido, **extras)

    def test_tabelas_da_noticia(self):
        self.assertEqual(agencias.ocupacoes(TABELAS)[:2], [("Operador de caixa", 120, "R$ 1.680 a R$ 1.790"), ("Repositor de mercadorias", 75, "R$ 1.700")])
        self.assertEqual(agencias.ocupacoes(TABELAS)[3], ("Atendente de lanchonete", 1020, ""))  # 1.020 com ponto e salário vazio
        self.assertEqual(agencias.regioes(TABELAS)[0], ("Ceilândia", 210))

    def test_tarefa_so_com_o_que_combina(self):
        vaga, = self._verificar()
        self.assertEqual((vaga["decisao"], vaga["origem"], vaga["link"], vaga["urgente"]), (vagas.PRESENCIAL, agencias.ORIGEM, "https://exemplo.test/agencias-hoje", 1))
        self.assertTrue(vaga["cargo"].startswith(f"Agências do Trabalhador ({self.agora:%d/%m}): Atendente de lanchonete, Operador de caixa"))
        self.assertIn("• Operador de caixa (120 vagas, R$ 1.680 a R$ 1.790)", vaga["texto"])
        self.assertNotIn("Motorista", vaga["texto"])  # Palavra que você tirou
        self.assertIn("Regiões com mais vagas: Ceilândia (210), Taguatinga (130), Gama (95).", vaga["texto"])
        self.assertIn("Carteira de Trabalho Digital", vaga["texto"])
        (titulo, texto), = self.avisos
        self.assertEqual(titulo, "📍 Agências do Trabalhador: vagas para você")
        self.assertIn("https://exemplo.test/agencias-hoje", texto)
        self.assertEqual(self._verificar(), [])  # A mesma notícia não entra duas vezes
        self.assertTrue(any(a["tipo"] == proximas_acoes.COMPARECER and a["vaga_id"] == vaga["id"] for a in proximas_acoes.listar()))

    def test_nada_que_combine_nao_vira_tarefa(self):
        so_motorista = TABELAS.split("<tr><td>Operador")[0] + "<tr><td>Motorista de caminhão</td><td>40</td><td>R$ 2.900</td></tr></tbody></table>"
        feed = _feed(("Agências do Trabalhador do DF têm 40 vagas", "https://exemplo.test/so-motorista", self.agora, so_motorista))
        self.assertEqual(self._verificar(feed), [])

    def test_sem_a_tabela_ainda_avisa_com_o_link(self):
        feed = _feed(("Agências do Trabalhador do DF têm 800 vagas nesta sexta", "https://exemplo.test/sem-tabela", self.agora, "<p>Confira no site da Sedet.</p>"))
        vaga, = self._verificar(feed)
        self.assertIn("não trouxe a tabela por ocupação", vaga["texto"])

    def test_robots_desligado_e_intervalo(self):
        self.assertEqual(self._verificar(permitido=False), [])
        config_mgr._current_config["agencias_trabalhador_ativo"] = False
        self.assertEqual(self._verificar(), [])
        config_mgr._current_config["agencias_trabalhador_ativo"] = True
        self.assertEqual(len(self._verificar()), 1)
        leituras = []
        agencias.verificar(baixar=lambda url: leituras.append(url) or (self.feed, url, "xml"), permitido=lambda url: True)
        self.assertEqual(leituras, [])  # Leu agora há pouco: espera 3 horas

    def test_recusa_do_robots_tambem_espera(self):
        # Em 29/11/2026 a recusa voltava a cada 30 minutos: agora espera as 3 horas, como uma leitura feita
        conferencias = []
        agencias.verificar(baixar=lambda url: (self.feed, url, "xml"), permitido=lambda url: conferencias.append(url) or False)
        agencias.verificar(baixar=lambda url: (self.feed, url, "xml"), permitido=lambda url: conferencias.append(url) or True)
        self.assertEqual(len(conferencias), 1)
        depois = datetime.now() + timedelta(hours=agencias.HORAS_ENTRE_LEITURAS, minutes=1)
        self.assertEqual(len(agencias.verificar(momento=depois, baixar=lambda url: (self.feed, url, "xml"), permitido=lambda url: True)), 1)

    def test_feed_estranho_nao_quebra(self):
        self.assertEqual(agencias.noticias("não é xml"), [])
        self.assertEqual(agencias.noticias('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss/>'), [])


if __name__ == "__main__":
    unittest.main()
