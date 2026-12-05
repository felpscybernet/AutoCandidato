"""Vagas dos sites e dos alertas por e-mail: sem internet nos testes, com páginas no formato real de cada site."""
import json
import time
import unittest
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate
from unittest import mock

import requests

from apoio import AmbienteDeTeste, SmtpFalso
from test_inbox import ImapFalso

import modules.candidaturas as cand_db
import modules.claude_api as claude
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.email_manager as email_mgr
import modules.fontes_de_vagas as fontes
import modules.gemini_api as gemini
import modules.ia_cliente as ia
import modules.leitor_de_links as leitor
import modules.linkedin_automacao as linkedin_automacao
import modules.newsletters_vagas as newsletters
import modules.notificacoes as notificacoes
import modules.vagas_whatsapp as vagas

HOJE = date.today().isoformat()
LISTA_VAGAS = "https://www.vagas.com.br/vagas-de-brasilia"
LISTA_GUPY = "https://portal.gupy.io/job-search/state=Distrito%20Federal"
PAGINA_VAGAS = """<div class="informacoes-header"><h2 class="cargo">
<a class="link-detalhes-vaga" data-id-vaga="1" title="Auxiliar Administrativo - Brasília" id="v1" onclick="ga('send');" href="/vagas/v1/auxiliar-administrativo?origem=lista">
 Auxiliar Administrativo - <mark>Brasília</mark> </a></h2><span class="emprVaga"> HStern </span></div>
<a href="/vagas/v2/farmaceutico-oncologia">Farmacêutico Oncologia</a><a href="/sobre">Quem somos</a>"""
PAGINA_DA_VAGA = """<html><head><script type="application/ld+json">{"@context": "https://schema.org", "@type": "JobPosting", "title": "Auxiliar Administrativo",
"description": "&lt;p&gt;Rotinas de escritório e atendimento. Salário R$ 1.900,00. CLT.&lt;/p&gt;", "datePosted": "%(publicada)s", "validThrough": "%(fim)s",
"hiringOrganization": {"@type": "Organization", "name": "HStern"}, "jobLocation": {"address": {"addressLocality": "%(cidade)s", "addressRegion": "%(uf)s"}}}
</script></head><body>Menu</body></html>"""


def _pagina_da_vaga(publicada=None, fim="2099-01-01", cidade="Brasília", uf="DF"):
    return PAGINA_DA_VAGA % {"publicada": publicada or HOJE, "fim": fim, "cidade": cidade, "uf": uf}

def _gupy(*vagas_gupy):
    dados = {"props": {"pageProps": {"initialJobList": {"data": list(vagas_gupy)}}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(dados)}</script></html>'

def _vaga_gupy(numero=1, nome="Auxiliar de Estoque", empresa="Lojas Renner", **extras):
    return {"id": numero, "name": nome, "careerPageName": empresa, "city": "Brasília", "state": "Distrito Federal", "publishedDate": f"{HOJE}T10:00:00.000Z",
            "applicationDeadline": "2099-01-01T00:00:00.000Z", "jobUrl": f"https://renner.gupy.io/job/{numero}?jobBoardSource=gupy_portal",
            "description": "<p>Organizar o estoque da loja e conferir mercadorias.</p>", "workplaceType": "on-site", **extras}


class _Resposta:
    def __init__(self, corpo, status=200, url="", tipo="text/html; charset=utf-8", pedacos=1):
        self.bruto, self.status_code, self.url, self.pedacos = corpo.encode("utf-8"), status, url, pedacos
        self.headers, self.encoding, self.text = {"Content-Type": tipo}, "utf-8", corpo

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False

    def iter_content(self, tamanho):
        passo = max(1, len(self.bruto) // self.pedacos)
        return (self.bruto[i:i + passo] for i in range(0, len(self.bruto), passo))


class Internet:
    """Substitui o requests.get. paginas: {endereço: texto ou (texto, status) ou exceção}. robots: o robots.txt de todos os sites."""
    def __init__(self, paginas, robots=""):
        self.paginas, self.robots, self.pedidos = paginas, robots, []

    def __call__(self, url, **parametros):
        if url.endswith("/robots.txt"):
            return _Resposta(self.robots, url=url) if self.robots else _Resposta("", 404, url)
        self.pedidos.append(url)
        pagina = self.paginas.get(url, ("", 404))
        if isinstance(pagina, Exception):
            raise pagina
        corpo, status = pagina if isinstance(pagina, tuple) else (pagina, 200)
        tipo = "application/rss+xml" if corpo.lstrip().startswith("<?xml") else "text/html; charset=utf-8"
        return _Resposta(corpo, status, url, tipo)


class TestListasDosSites(unittest.TestCase):
    def test_vagas_com(self):
        achadas = fontes.vagas_da_lista(PAGINA_VAGAS, LISTA_VAGAS)
        self.assertEqual(achadas[0], {"cargo": "Auxiliar Administrativo - Brasília", "link": "https://www.vagas.com.br/vagas/v1/auxiliar-administrativo"})
        self.assertEqual(len(achadas), 2)  # 'Quem somos' não é uma vaga

    def test_bne_tira_o_prefixo_e_traduz_os_acentos(self):
        pagina = '<a href="/vaga-de-emprego-na-area-producao-em-brasilia-df/ajudante/6186370">Vaga De Ajudante De Produ&#xE7;&#xE3;o</a>'
        achada, = fontes.vagas_da_lista(pagina, "https://www.bne.com.br/vagas-de-emprego-em-brasilia-df")
        self.assertEqual(achada["cargo"], "Ajudante De Produção")

    def test_empregos_com_mais_detalhes_nao_e_cargo(self):
        pagina = '<a href="/vaga/11978019/agente-em-brasilia-df">Mais detalhes</a>'
        achada, = fontes.vagas_da_lista(pagina, "https://www.empregos.com.br/vagas/brasilia-df")
        self.assertEqual(achada["cargo"], "")  # O cargo vem da página da vaga

    def test_infojobs_e_catho(self):
        info = '<a href="/vaga-de-concierge-em-distrito-federal__12174706.aspx">Concierge</a>'
        catho = '<a href="/vagas/gerente-comercial/39059854/">Gerente Comercial</a><a href="/vagas/brasilia-df/">Brasília</a>'
        self.assertEqual(len(fontes.vagas_da_lista(info, "https://www.infojobs.com.br/empregos-em-brasilia,-df.aspx")), 1)
        self.assertEqual([v["cargo"] for v in fontes.vagas_da_lista(catho, "https://www.catho.com.br/vagas/brasilia-df/")], ["Gerente Comercial"])

    def test_botao_de_compartilhar_nao_e_vaga(self):  # Formato real do BNE
        vaga = "/vaga-de-emprego-na-area-producao-em-brasilia-df/ajudante/6186370"
        pagina = (f'<a href="https://www.facebook.com/sharer.php?u=https://www.bne.com.br{vaga}">Compartilhe esta vaga no Facebook</a>'
                  f'<a href="https://api.whatsapp.com/send?text=https://www.bne.com.br{vaga}">Compartilhe esta vaga no Whatsapp</a><a href="{vaga}">Vaga De Ajudante</a>')
        self.assertEqual([v["cargo"] for v in fontes.vagas_da_lista(pagina, "https://www.bne.com.br/vagas-de-emprego-em-brasilia-df")], ["Ajudante"])

    def test_site_desconhecido_nao_devolve_nada(self):
        self.assertEqual(fontes.vagas_da_lista(PAGINA_VAGAS, "https://outro.site/lista"), [])

    def test_gupy_traz_a_vaga_completa(self):
        vaga, = fontes.vagas_da_gupy(_gupy(_vaga_gupy()))
        self.assertEqual((vaga["cargo"], vaga["empresa"], vaga["local"]), ("Auxiliar de Estoque", "Lojas Renner", "Brasília, Distrito Federal"))
        self.assertEqual((vaga["publicada"], vaga["prazo_site"]), (HOJE, "2099-01-01"))
        self.assertEqual(vaga["texto"], "Organizar o estoque da loja e conferir mercadorias.")
        self.assertIn("renner.gupy.io/job/1", vaga["link"])

    def test_gupy_vaga_remota(self):
        self.assertTrue(fontes.vagas_da_gupy(_gupy(_vaga_gupy(workplaceType="remote")))[0]["remota"])

    def test_gupy_com_outro_formato_nao_quebra(self):
        self.assertEqual(fontes.vagas_da_gupy("<html>sem dados</html>"), [])
        self.assertEqual(fontes.vagas_da_gupy('<script id="__NEXT_DATA__">{"props": {}}</script>'), [])
        self.assertEqual(fontes.vagas_da_gupy('<script id="__NEXT_DATA__">quebrado</script>'), [])


RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><title>Vagas</title>
<item><title>Full-Stack Developer</title><link>https://remotive.com/1</link><company>Fluence</company><location>Worldwide</location>
<pubDate>Thu, 29 Oct 2026 18:22:41 GMT</pubDate><content:encoded><![CDATA[<p>Python e React</p>]]></content:encoded></item></channel></rss>"""
ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Vagas</title><entry><title>QA Remoto</title>
<link rel="self" href="https://x.com/self"/><link href="https://x.com/vaga/1"/><updated>2026-10-29T10:00:00Z</updated><summary>Testes de software</summary></entry></feed>"""


class TestFeeds(unittest.TestCase):
    def test_rss(self):
        item, = fontes.ler_feed(RSS)
        self.assertEqual((item["cargo"], item["empresa"], item["local"]), ("Full-Stack Developer", "Fluence", "Worldwide"))
        self.assertEqual((item["link"], item["publicada"], item["texto"]), ("https://remotive.com/1", "2026-10-29", "Python e React"))

    def test_atom(self):
        item, = fontes.ler_feed(ATOM)
        self.assertEqual((item["cargo"], item["link"], item["publicada"], item["texto"]), ("QA Remoto", "https://x.com/vaga/1", "2026-10-29", "Testes de software"))

    def test_feed_quebrado_ou_perigoso_e_ignorado(self):
        self.assertEqual(fontes.ler_feed("<rss><channel>"), [])
        self.assertEqual(fontes.ler_feed('<?xml version="1.0"?><!DOCTYPE a [<!ENTITY b "c">]><rss></rss>'), [])


class TestRobots(unittest.TestCase):
    def _pode(self, robots, url=LISTA_VAGAS):
        with mock.patch("requests.get", Internet({}, robots)):
            return fontes._permitido(url, {})

    def test_sem_robots_pode(self):
        self.assertTrue(self._pode(""))

    def test_respeita_o_que_o_site_proibe(self):
        self.assertFalse(self._pode("User-agent: *\nDisallow: /vagas-de-brasilia"))
        self.assertTrue(self._pode("User-agent: *\nDisallow: /admin"))

    def test_sem_conseguir_ler_o_robots_nao_le_o_site(self):
        with mock.patch("requests.get", side_effect=requests.ConnectionError("sem rede")):
            self.assertFalse(fontes._permitido(LISTA_VAGAS, {}))
        with mock.patch("requests.get", return_value=_Resposta("", 503)):
            self.assertFalse(fontes._permitido(LISTA_VAGAS, {}))

    def test_endereco_local_nunca(self):
        with mock.patch("requests.get", Internet({})) as _:
            self.assertFalse(fontes._permitido("http://127.0.0.1/admin", {}))

    def test_le_o_robots_uma_vez_por_site(self):
        robots = {}
        internet = mock.Mock(side_effect=Internet({}))
        with mock.patch("requests.get", internet):
            fontes._permitido(LISTA_VAGAS, robots)
            fontes._permitido("https://www.vagas.com.br/vagas/v1/x", robots)
        self.assertEqual(internet.call_count, 1)


class TestPaginaEmPedacos(unittest.TestCase):
    def test_junta_todos_os_pedacos(self):
        """Em 30/10/2026, na leitura real: sites com transferência em blocos davam só o primeiro pedaço, e a vaga no fim da página sumia."""
        with mock.patch("requests.get", return_value=_Resposta("a" * 500 + "fim", url=LISTA_VAGAS, pedacos=20)):
            texto, _, _ = leitor.baixar(LISTA_VAGAS)
        self.assertTrue(texto.endswith("fim"))
        self.assertEqual(len(texto), 503)

    def test_para_no_tamanho_maximo(self):
        with mock.patch.object(leitor, "TAMANHO_MAXIMO", 100), mock.patch("requests.get", return_value=_Resposta("a" * 1000, url=LISTA_VAGAS, pedacos=50)):
            texto, _, _ = leitor.baixar(LISTA_VAGAS)
        self.assertLess(len(texto), 200)

    def test_a_pagina_da_vaga_traz_as_datas(self):
        dados = leitor.ler_pagina(_pagina_da_vaga(publicada="2026-10-01T10:00:00Z", fim="2026-12-01T10:00:00Z"))
        self.assertEqual((dados["publicada"], dados["prazo"]), ("2026-10-01", "2026-12-01"))


class _ComAmbiente(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(fontes_ativo=True, fontes_sites=f"{LISTA_VAGAS} {LISTA_GUPY}", ler_paginas_de_vagas=True, nota_minima_fontes=40)
        self.pausas = [mock.patch.object(fontes, "PAUSA_ENTRE_PAGINAS_SEG", 0), mock.patch.object(fontes, "PAUSA_ENTRE_NOTAS_SEG", 0)]
        for p in self.pausas:
            p.start()

    def tearDown(self):
        for p in self.pausas:
            p.stop()
        self.ambiente.encerrar()

    def _ler(self, paginas, robots="", **parametros):
        self.internet = Internet(paginas, robots)
        with mock.patch("requests.get", self.internet):
            return fontes.verificar_fontes(forcar=True, **parametros)


class TestLeituraDasFontes(_ComAmbiente):
    PAGINAS = {LISTA_VAGAS: PAGINA_VAGAS, "https://www.vagas.com.br/vagas/v1/auxiliar-administrativo": _pagina_da_vaga(), LISTA_GUPY: _gupy(_vaga_gupy())}

    def test_a_vaga_boa_entra_como_tarefa_e_nada_e_enviado(self):
        novas = self._ler(self.PAGINAS)
        self.assertEqual(len(novas), 2)
        tabela = {v["origem"]: v for v in cand_db.listar_vagas_recebidas()}
        vaga = tabela["Vagas.com"]
        self.assertEqual((vaga["decisao"], vaga["cargo"], vaga["empresa"]), (vagas.INSCRICAO_LINK, "Auxiliar Administrativo - Brasília", "HStern"))
        self.assertEqual((vaga["local"], vaga["categoria"], vaga["prazo"]), ("Brasília, DF", "Administrativo", "2099-01-01"))
        self.assertIn("R$ 1.900,00", vaga["condicoes"])
        self.assertEqual(tabela["Gupy"]["empresa"], "Lojas Renner")
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.assertEqual(cand_db.listar(), [])  # Só entra no funil quando você se inscreve

    def test_o_tipo_errado_nem_abre_a_pagina(self):
        self._ler(self.PAGINAS)
        self.assertNotIn("https://www.vagas.com.br/vagas/v2/farmaceutico-oncologia", self.internet.pedidos)

    def test_nao_le_de_novo_o_que_ja_viu(self):
        self.assertEqual(len(self._ler(self.PAGINAS)), 2)
        self.assertEqual(self._ler(self.PAGINAS), [])
        self.assertEqual(self.internet.pedidos, [LISTA_VAGAS, LISTA_GUPY])  # O farmacêutico também não: já foi visto

    def test_cargos_de_entrada_sem_palavra_de_tipo_passam(self):  # Títulos reais
        cfg = config_mgr.get_config()
        for cargo in ("Analista De Suporte", "Técnico de Suporte l - DF", "Auxiliar de Loja", "Estagiário(a) de Suporte", "Estagio em Hardware", "MARIA FILÓ | Auxiliar de loja"):
            self.assertTrue(fontes._titulo_serve({"cargo": cargo}, cfg), cargo)
        for cargo in ("Farmacêutico Oncologia - Brasília , DF", "Engenheiro(a) Mecânica (Ato) - Brasil", "Designer Gráfico", "Gerente Comercial", "Analistas de Negocios - Pleno",
                      "DESENVOLVEDOR FULLSTACK PL", "DESENVOLVEDOR RPA SR", "Supervisor (a) de Vendas"):
            self.assertFalse(fontes._titulo_serve({"cargo": cargo}, cfg), cargo)

    def test_palavras_fora_do_titulo(self):
        self.assertEqual(self._ler({LISTA_GUPY: _gupy(_vaga_gupy(nome="Assistente Administrativo Sênior"), _vaga_gupy(2, nome="Gerente Administrativo"))}), [])

    def test_filtros_depois_de_ler(self):
        antiga, vencida = (date.today() - timedelta(days=40)).isoformat(), (date.today() - timedelta(days=1)).isoformat()
        casos = {"antiga": _vaga_gupy(1, publishedDate=antiga), "vencida": _vaga_gupy(2, nome="Repositor", applicationDeadline=vencida),
                 "fora da região": _vaga_gupy(3, nome="Estoquista", city="São Paulo", state="São Paulo"),
                 "golpe": _vaga_gupy(4, nome="Conferente", description="Pague uma taxa de inscrição por Pix para começar")}
        self.assertEqual(self._ler({LISTA_GUPY: _gupy(*casos.values())}), [])

    def test_regioes_do_entorno_e_vaga_remota_passam(self):
        novas = self._ler({LISTA_GUPY: _gupy(_vaga_gupy(1, city="Valparaíso", state="Goiás"), _vaga_gupy(2, nome="Almoxarife", city="Recife", state="Pernambuco", workplaceType="remote"))})
        self.assertEqual(len(novas), 2)

    def test_mesma_vaga_em_dois_sites_entra_uma_vez(self):
        self.assertEqual(len(self._ler({LISTA_GUPY: _gupy(_vaga_gupy(1), _vaga_gupy(2))})), 1)

    def test_vaga_a_que_voce_ja_se_candidatou(self):
        cand_db.registrar_candidatura("rh@renner.com.br", empresa="Lojas Renner", vaga="Auxiliar de Estoque")
        self.assertEqual(self._ler({LISTA_GUPY: _gupy(_vaga_gupy())}), [])

    def test_palavra_proibida_das_configuracoes(self):
        config_mgr._current_config.update(palavras_chave_proibidas="estoque")
        self.assertEqual(self._ler({LISTA_GUPY: _gupy(_vaga_gupy())}), [])

    def test_com_email_no_anuncio_espera_o_seu_clique(self):
        pagina = _pagina_da_vaga().replace("Salário R$ 1.900,00.", "Currículos para rh@hstern.com.br.")
        self._ler({LISTA_VAGAS: PAGINA_VAGAS, "https://www.vagas.com.br/vagas/v1/auxiliar-administrativo": pagina})
        vaga, = cand_db.listar_vagas_recebidas()
        self.assertEqual((vaga["decisao"], vaga["email"]), (vagas.AGUARDANDO, "rh@hstern.com.br"))

    def _decisao_com(self, trecho):
        pagina = _pagina_da_vaga().replace("Salário R$ 1.900,00.", trecho)
        self._ler({LISTA_VAGAS: PAGINA_VAGAS, "https://www.vagas.com.br/vagas/v1/auxiliar-administrativo": pagina})
        vaga, = cand_db.listar_vagas_recebidas()
        return vaga["decisao"], vaga["whatsapp"], vaga["contato_origem"]

    def test_com_whatsapp_para_o_curriculo_espera_o_seu_clique(self):
        """30/11/2026: um anúncio do InfoJobs pedia o currículo pelo WhatsApp e virou 'Inscrição pelo link'."""
        self.assertEqual(self._decisao_com("Interessados, encaminhem o currículo para: WhatsApp: (61) 98765-4338."),
                         (vagas.VIA_WHATSAPP, "61987654338", vagas.DA_PAGINA))

    def test_telefone_de_duvidas_continua_pelo_link(self):
        self.assertEqual(self._decisao_com("Dúvidas: (61) 98765-4380.")[:2], (vagas.INSCRICAO_LINK, ""))

    def test_whatsapp_como_tarefa_do_cargo_nao_e_o_contato(self):
        """Muitos anúncios falam de 'atendimento via WhatsApp': o número da loja não é para mandar currículo."""
        self.assertEqual(self._decisao_com("Atendimento aos clientes pelo WhatsApp da loja: (61) 98765-4380.")[:2], (vagas.INSCRICAO_LINK, ""))

    def test_com_dois_celulares_o_app_nao_adivinha_qual_e_o_do_recrutador(self):
        self.assertEqual(self._decisao_com("Currículo pelo WhatsApp: (61) 98765-4338 ou (61) 98765-4339.")[:2], (vagas.INSCRICAO_LINK, ""))

    def test_limite_por_passada_em_rodizio(self):
        config_mgr._current_config.update(fontes_max_por_ciclo=2)
        novas = self._ler({LISTA_VAGAS: PAGINA_VAGAS, "https://www.vagas.com.br/vagas/v1/auxiliar-administrativo": _pagina_da_vaga(),
                           LISTA_GUPY: _gupy(*(_vaga_gupy(i, nome=f"Auxiliar de Estoque {i}") for i in range(5)))})
        self.assertEqual({v["origem"] for v in novas}, {"Vagas.com", "Gupy"})  # A primeira fonte não leva o limite todo

    def test_o_que_passou_do_limite_fica_para_a_proxima(self):
        config_mgr._current_config.update(fontes_max_por_ciclo=1)
        paginas = {LISTA_GUPY: _gupy(_vaga_gupy(1, nome="Repositor"), _vaga_gupy(2, nome="Estoquista"))}
        self.assertEqual(len(self._ler(paginas)), 1)
        self.assertEqual(len(self._ler(paginas)), 1)
        self.assertEqual(self._ler(paginas), [])

    def test_respeita_o_robots_do_site(self):
        self.assertEqual(self._ler({LISTA_VAGAS: PAGINA_VAGAS}, robots="User-agent: *\nDisallow: /"), [])
        self.assertEqual(self.internet.pedidos, [])

    def test_site_fora_do_ar_nao_atrapalha_o_outro(self):
        novas = self._ler({LISTA_VAGAS: requests.ConnectionError("fora do ar"), LISTA_GUPY: _gupy(_vaga_gupy())})
        self.assertEqual(len(novas), 1)

    def test_feed_na_lista_de_fontes(self):
        config_mgr._current_config.update(fontes_sites="https://remotive.com/remote-jobs/feed")
        # A data fixa do exemplo virou vaga 'antiga' 30 dias depois (falhou em 29/11/2026): aqui o item é de ontem
        de_ontem = RSS.replace("Thu, 29 Oct 2026 18:22:41 GMT", formatdate(time.time() - 86400, usegmt=True))
        self.assertEqual([v["cargo"] for v in self._ler({"https://remotive.com/remote-jobs/feed": de_ontem})], ["Full-Stack Developer"])

    def test_intervalo_entre_as_leituras(self):
        agora = datetime.now()
        internet = Internet({LISTA_GUPY: _gupy()})
        with mock.patch("requests.get", internet):
            fontes.verificar_fontes(momento=agora)
            pedidos = len(internet.pedidos)
            fontes.verificar_fontes(momento=agora + timedelta(hours=2))
            self.assertEqual(len(internet.pedidos), pedidos)
            fontes.verificar_fontes(momento=agora + timedelta(hours=4))
            self.assertGreater(len(internet.pedidos), pedidos)

    def test_desligado_nao_abre_nada(self):
        config_mgr._current_config.update(fontes_ativo=False)
        self.assertEqual(self._ler(self.PAGINAS), [])
        self.assertEqual(self.internet.pedidos, [])

    def test_o_robo_do_linkedin_nao_mexe_nas_vagas_dos_sites(self):
        self._ler(self.PAGINAS)
        self.assertEqual(linkedin_automacao.vagas_elegiveis(), [])


class TestNotaSoComAIAGratis(_ComAmbiente):
    PAGINAS = {LISTA_GUPY: _gupy(_vaga_gupy(1, nome="Repositor"), _vaga_gupy(2, nome="Estoquista"))}

    def setUp(self):
        super().setUp()
        config_mgr._current_config.update(fontes_sites=LISTA_GUPY, ia_provedor="Gemini")
        self.nota = {"nota": 80, "fonte": "ia"}
        self._patches = [mock.patch.object(gemini, "gemini_configurado", return_value=True), mock.patch.object(vagas, "_texto_curriculo", return_value="meu currículo"),
                         mock.patch.object(curriculo_ia, "calcular_compatibilidade", side_effect=lambda *a, **k: self.nota)]
        self.calcular = [p.start() for p in self._patches][-1]

    def tearDown(self):
        for p in self._patches:
            p.stop()
        super().tearDown()

    def test_nota_boa_entra_com_a_prioridade(self):
        nova, _ = self._ler(self.PAGINAS)
        self.assertEqual((nova["compatibilidade"], nova["prioridade"]), (80, 80 + 10))
        self.assertTrue(self.calcular.call_args.kwargs["sem_reserva"])  # Nunca cai no provedor pago

    def test_nota_baixa_fica_de_fora(self):
        self.nota = {"nota": 35, "fonte": "ia"}
        self.assertEqual(self._ler(self.PAGINAS), [])
        self.assertEqual(self._ler(self.PAGINAS), [])
        self.assertEqual(self.calcular.call_count, 2)  # Cada vaga gasta a IA uma vez só

    def test_sem_resposta_da_ia_as_vagas_esperam(self):
        self.nota = {"nota": 30, "fonte": "local"}
        self.assertEqual(self._ler(self.PAGINAS), [])
        self.nota = {"nota": 80, "fonte": "ia"}
        self.assertEqual(len(self._ler(self.PAGINAS)), 2)

    def test_limite_de_ia_por_dia(self):
        config_mgr._current_config.update(fontes_max_ia_dia=1)
        self.assertEqual(len(self._ler(self.PAGINAS)), 1)
        self.assertEqual(self.calcular.call_count, 1)
        self.assertEqual(self._ler(self.PAGINAS), [])  # A segunda espera o dia seguinte
        self.assertEqual(self.calcular.call_count, 1)

    def test_com_o_claude_como_ia_principal_nao_gasta(self):
        config_mgr._current_config.update(ia_provedor="Claude")
        with mock.patch.object(claude, "claude_configurado", return_value=True):
            novas = self._ler(self.PAGINAS)
        self.assertEqual([v["compatibilidade"] for v in novas], [None, None])
        self.calcular.assert_not_called()

    def test_aviso_so_para_prioridade_alta(self):
        with mock.patch.object(notificacoes, "notificar") as notificar:
            self._ler(self.PAGINAS)
        notificar.assert_called_once()
        self.assertIn("2 vaga(s) de prioridade alta", notificar.call_args.args[1])
        self.nota = {"nota": 60, "fonte": "ia"}
        config_mgr._current_config.update(prioridade_alta=95)
        with mock.patch.object(notificacoes, "notificar") as notificar:
            self._ler({LISTA_GUPY: _gupy(_vaga_gupy(3, nome="Separador"))})
        notificar.assert_not_called()


class TestSemReservaPaga(unittest.TestCase):
    def test_sem_reserva_nao_chama_o_outro_provedor(self):
        ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(ia_provedor="Gemini", ia_trocar_provedor_se_falhar=True)
        pago = mock.Mock(return_value={"nota": 90})
        with mock.patch.object(gemini, "gerar_json", side_effect=gemini.GeminiErro("cota", indisponivel=True)), mock.patch.object(claude, "gerar_json", pago), \
                mock.patch.object(gemini, "gemini_configurado", return_value=True), mock.patch.object(claude, "claude_configurado", return_value=True):
            with self.assertRaises(ia.IAErro):
                ia.gerar_json([{"text": "x"}], {}, sem_reserva=True)
            pago.assert_not_called()
            self.assertEqual(ia.gerar_json([{"text": "x"}], {}), {"nota": 90})  # Sem a marca, segue como sempre
        ambiente.encerrar()


def _email(remetente="InfoJobs <alertas@infojobs.com.br>", corpo="", message_id="<a1@infojobs.com.br>", assunto="Vagas para você"):
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = remetente, "maria@gmail.com", assunto
    msg["Date"], msg["Message-ID"] = "Fri, 30 Oct 2026 10:00:00 +0000", message_id
    msg.set_content(corpo, subtype="html")
    return msg.as_bytes().replace(b"\n", b"\r\n")

ALERTA_HTML = """<html><body><table><tr><td><a href="https://click.infojobs.com.br/x/1"><img src="logo.png"></a></td>
<td><a href="https://click.infojobs.com.br/x/1">Auxiliar Administrativo</a><br>Empresa Boa</td></tr>
<tr><td><a href="https://www.infojobs.com.br/vaga-de-estoquista__2.aspx">Estoquista &amp; Conferente</a></td></tr>
<tr><td><a href="https://www.infojobs.com.br/alertas">Ver todas as vagas de auxiliar</a> <a href="https://www.infojobs.com.br/sair">Cancelar alerta</a>
<a href="https://www.infojobs.com.br/x">Fale conosco</a> <a href="http://127.0.0.1/vaga">Auxiliar de Escritório</a></td></tr></table></body></html>"""


class TestAlertasPorEmail(_ComAmbiente):
    def setUp(self):
        super().setUp()
        config_mgr._current_config.update(newsletters_ativo=True, newsletters_remetentes="infojobs.com.br, gupy.io")
        self._patches = [mock.patch.object(email_mgr, "_abrir_smtp", return_value=SmtpFalso())]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        super().tearDown()

    def _ler_emails(self, imap, paginas=None):
        with mock.patch("requests.get", Internet(paginas or {})):
            return newsletters.verificar_newsletters(imap)

    def test_so_vale_link_com_cara_de_cargo(self):
        achadas = newsletters.vagas_do_email(ALERTA_HTML)
        self.assertEqual([v["cargo"] for v in achadas], ["Auxiliar Administrativo", "Estoquista & Conferente"])

    def test_alerta_em_texto_simples(self):
        corpo = "Vagas novas:\n\nAuxiliar Administrativo\nhttps://www.infojobs.com.br/vaga-1\n\nGerenciar alertas\nhttps://www.infojobs.com.br/alertas\n"
        self.assertEqual(newsletters.vagas_do_email(corpo), [{"cargo": "Auxiliar Administrativo", "link": "https://www.infojobs.com.br/vaga-1"}])

    def test_vaga_do_alerta_entra_na_tabela_e_nada_e_marcado_como_lido(self):
        imap = ImapFalso({"1": _email(corpo=ALERTA_HTML)})
        pagina = _pagina_da_vaga().replace("Auxiliar Administrativo", "Auxiliar Administrativo Pleno Sem Ser")
        novas = self._ler_emails(imap, {"https://click.infojobs.com.br/x/1": pagina})
        self.assertEqual(len(novas), 2)
        self.assertTrue(imap.readonly)
        self.assertEqual({v["origem"] for v in cand_db.listar_vagas_recebidas()}, {"InfoJobs"})

    def test_sem_conseguir_abrir_a_pagina_fica_com_o_titulo(self):
        self._ler_emails(ImapFalso({"1": _email(corpo=ALERTA_HTML)}))
        vaga = next(v for v in cand_db.listar_vagas_recebidas() if v["cargo"] == "Auxiliar Administrativo")
        self.assertEqual((vaga["decisao"], vaga["compatibilidade"]), (vagas.INSCRICAO_LINK, None))
        self.assertIn("click.infojobs.com.br", vaga["texto"])

    def test_nao_abre_email_de_outros_remetentes(self):
        imap = ImapFalso({"1": _email(remetente="Mãe <mae@gmail.com>", corpo=ALERTA_HTML), "2": _email(remetente="Banco <avisos@banco.com.br>", corpo=ALERTA_HTML, message_id="<b@b>"),
                          "3": _email(remetente="Falso <x@naoinfojobs.com.br>", corpo=ALERTA_HTML, message_id="<c@c>")})
        baixados = mock.Mock(wraps=imap.uid)
        imap.uid = baixados
        self.assertEqual(self._ler_emails(imap), [])
        self.assertFalse([c for c in baixados.call_args_list if "BODY.PEEK[TEXT]" in str(c)])  # Só o cabeçalho foi visto

    def test_o_mesmo_email_so_uma_vez(self):
        imap = ImapFalso({"1": _email(corpo=ALERTA_HTML)})
        self.assertEqual(len(self._ler_emails(imap)), 2)
        self.assertEqual(self._ler_emails(imap), [])

    def test_alerta_com_as_mesmas_vagas_nao_duplica(self):
        self.assertEqual(len(self._ler_emails(ImapFalso({"1": _email(corpo=ALERTA_HTML)}))), 2)
        self.assertEqual(self._ler_emails(ImapFalso({"2": _email(corpo=ALERTA_HTML, message_id="<a2@infojobs.com.br>")})), [])

    def test_desligado_nao_abre_a_caixa(self):
        config_mgr._current_config.update(newsletters_ativo=False)
        imap = mock.Mock()
        self.assertEqual(newsletters.verificar_newsletters(imap), [])
        imap.assert_not_called()


if __name__ == "__main__":
    unittest.main()
