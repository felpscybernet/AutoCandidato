"""Leitura da página dos links de vagas: sem internet nos testes, e o app nunca abre nada do seu próprio computador."""
import unittest
from unittest import mock

import requests

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.leitor_de_links as leitor
import modules.vagas_whatsapp as vagas

COM_JSON = """<html><head><title>Vaga</title><script type="application/ld+json">
{"@context": "https://schema.org", "@type": "JobPosting", "title": "Analista de Suporte &amp; TI",
 "hiringOrganization": {"@type": "Organization", "name": "Tech DF"},
 "jobLocation": {"address": {"addressLocality": "Brasília", "addressRegion": "DF"}},
 "description": "&lt;p&gt;Atendimento a usuários.&lt;/p&gt;&lt;p&gt;Enviar currículo para vagas@techdf.com.br&lt;/p&gt;"}
</script></head><body>Menu</body></html>"""
SO_META = """<html><head><meta property="og:title" content="Técnico de Segurança do Trabalho | LinkedIn">
<meta property="og:description" content="Empresa de construção em Taguatinga procura técnico de segurança com experiência em NR1."></head>
<body><script>var a=1;</script></body></html>"""
SEM_ANUNCIO = "<html><head><title>Entrar</title></head><body>Faça login</body></html>"
LINK = "https://www.linkedin.com/jobs/view/4012345678"


class _Resposta:
    def __init__(self, corpo, status=200, url=LINK, tipo="text/html; charset=utf-8"):
        self.corpo, self.status_code, self.url = corpo.encode("utf-8"), status, url
        self.headers, self.encoding = {"Content-Type": tipo}, "utf-8"

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False

    def iter_content(self, tamanho):
        return iter([self.corpo[:tamanho]])


class TestLerPagina(unittest.TestCase):
    def test_bloco_de_vaga_da_pagina(self):
        dados = leitor.ler_pagina(COM_JSON)
        self.assertEqual((dados["cargo"], dados["empresa"], dados["local"]), ("Analista de Suporte & TI", "Tech DF", "Brasília, DF"))
        self.assertIn("vagas@techdf.com.br", dados["descricao"])
        self.assertNotIn("<p>", dados["descricao"])

    def test_sem_o_bloco_usa_o_titulo_e_a_descricao_da_pagina(self):
        dados = leitor.ler_pagina(SO_META)
        self.assertEqual(dados["cargo"], "Técnico de Segurança do Trabalho")
        self.assertIn("NR1", dados["descricao"])

    def test_tela_de_login_nao_vira_vaga(self):
        self.assertIsNone(leitor.ler_pagina(SEM_ANUNCIO))

    def test_json_quebrado_nao_derruba(self):
        pagina = '<script type="application/ld+json">{quebrado</script>' + SO_META
        self.assertIn("Técnico", leitor.ler_pagina(pagina)["cargo"])


class TestLinkSeguro(unittest.TestCase):
    def test_nao_abre_nada_do_seu_computador(self):
        for link in ("http://localhost:8080/admin", "http://127.0.0.1/", "http://192.168.0.1/", "http://10.0.0.5/x", "file:///C:/segredos.txt",
                     "ftp://site.com/a", "http://impressora.local/", ""):
            self.assertFalse(leitor.link_seguro(link), link)

    def test_sites_normais_passam(self):
        for link in (LINK, "https://empresa.gupy.io/jobs/123", "http://8.8.8.8/x"):
            self.assertTrue(leitor.link_seguro(link), link)

    def test_nao_chega_a_baixar_link_inseguro(self):
        with mock.patch.object(leitor.requests, "get") as baixar:
            self.assertIsNone(leitor.ler_link("http://localhost/x"))
        baixar.assert_not_called()

    def test_redirecionamento_para_a_rede_local_e_ignorado(self):
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta(COM_JSON, url="http://192.168.0.1/x")):
            self.assertIsNone(leitor.ler_link(LINK))


class TestLerLink(unittest.TestCase):
    def test_bloqueio_do_site_nao_quebra(self):
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta("", status=999)):
            self.assertIsNone(leitor.ler_link(LINK))

    def test_sem_internet_nao_quebra(self):
        with mock.patch.object(leitor.requests, "get", side_effect=requests.ConnectionError("sem rede")):
            self.assertIsNone(leitor.ler_link(LINK))

    def test_arquivo_que_nao_e_pagina(self):
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta("x" * 500, tipo="application/pdf")):
            self.assertIsNone(leitor.ler_link(LINK))


class TestVagaPeloLink(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(ler_paginas_de_vagas=True, whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0)
        self.smtp = SmtpFalso()
        self.envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self.envio.start()

    def tearDown(self):
        self.envio.stop()
        self.ambiente.encerrar()

    def test_a_pagina_completa_a_tarefa_e_da_nota(self):
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta(SO_META)), \
                mock.patch.object(vagas, "_compatibilidade", return_value=77):
            resultado, = vagas.processar_mensagem(LINK, origem="Josiel")
        self.assertEqual((resultado["decisao"], resultado["cargo"], resultado["compatibilidade"]),
                         (vagas.INSCRICAO_LINK, "Técnico de Segurança do Trabalho", 77))

    def test_contato_na_pagina_vira_envio_por_email(self):
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta(COM_JSON, url="https://empresa.gupy.io/jobs/1")):
            resultado, = vagas.processar_mensagem("https://empresa.gupy.io/jobs/1", origem="Rainha")
        self.assertEqual((resultado["decisao"], resultado["email"]), (vagas.ENVIADA, "vagas@techdf.com.br"))
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_whatsapp_da_pagina_para_o_curriculo_vira_o_contato(self):
        """30/11/2026: a página pedia 'encaminhem o currículo para: WhatsApp: (61) 9...' e a vaga virou tarefa de link."""
        pagina = COM_JSON.replace("Enviar currículo para vagas@techdf.com.br", "Encaminhem o currículo para: WhatsApp: (61) 98765-4338")
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta(pagina, url="https://empresa.gupy.io/jobs/1")):
            resultado, = vagas.processar_mensagem("https://empresa.gupy.io/jobs/1", origem="Rainha")
        self.assertEqual((resultado["decisao"], resultado["whatsapp"], resultado["contato_origem"]), (vagas.VIA_WHATSAPP, "61987654338", vagas.DA_PAGINA))

    def test_pagina_fora_do_ar_continua_como_tarefa(self):
        with mock.patch.object(leitor.requests, "get", side_effect=requests.ConnectionError("sem rede")):
            resultado, = vagas.processar_mensagem(LINK, origem="Josiel")
        self.assertEqual((resultado["decisao"], resultado["link"]), (vagas.INSCRICAO_LINK, LINK))

    def test_chave_desligada_nao_acessa_a_internet(self):
        config_mgr._current_config.update(ler_paginas_de_vagas=False)
        with mock.patch.object(leitor.requests, "get") as baixar:
            vagas.processar_mensagem(LINK, origem="Josiel")
        baixar.assert_not_called()

    def test_link_comum_nao_e_baixado(self):
        with mock.patch.object(leitor.requests, "get") as baixar:
            vagas.processar_mensagem("Vaga de vendedor, inscreva-se em https://www.lojaboa.com.br/trabalhe", origem="Rainha")
        baixar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
