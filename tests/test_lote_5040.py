"""Lote 2 da 5.0.40: Apagar meus dados (só dentro da pasta temporária do teste), imagem do resultado, link de apoio e a página do projeto."""
import os
import re
import struct
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.apagar_dados as apagar_dados
import modules.candidaturas as cand_db
import modules.imagem_do_resultado as imagem_do_resultado
import modules.painel_da_busca as painel_da_busca
import modules.relatorios as relatorios

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _CofreFalso:
    def __init__(self):
        self.apagadas = []

    def delete_password(self, servico, chave):
        self.apagadas.append((servico, chave))


class TestApagarMeusDados(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.pasta = os.path.dirname(os.path.abspath(cand_db._caminho_db))  # A pasta temporária do teste: nunca a do app
        self.assertTrue(self.pasta.startswith(os.path.abspath(self.ambiente.pasta.name)))

    def _criar(self, *nomes):
        for nome in nomes:
            caminho = os.path.join(self.pasta, nome)
            if nome.endswith("/"):
                os.makedirs(os.path.join(caminho, "dentro"), exist_ok=True)
                open(os.path.join(caminho, "dentro", "x.txt"), "w").close()
            else:
                with open(caminho, "w") as f:
                    f.write("dado")

    def test_apaga_so_os_dados_e_nunca_o_codigo(self):
        self._criar("config.json", "profiles.json", "log_envios.csv", "autocandidato.log", "backups/", "whatsapp-profile/", "linkedin-profile/",
                    "main_app.py", "modules/", "README.md", "curriculo_do_usuario.pdf")
        resultado = apagar_dados.apagar(cofre=_CofreFalso(), agendar=False)
        for nome in ("config.json", "profiles.json", "log_envios.csv", "autocandidato.log", "backups", "whatsapp-profile", "linkedin-profile"):
            self.assertFalse(os.path.lexists(os.path.join(self.pasta, nome)), nome)
        self.assertFalse(os.path.exists(cand_db._caminho_db))
        for nome in ("main_app.py", "modules", "README.md", "curriculo_do_usuario.pdf"):  # O código e o que não é do app ficam
            self.assertTrue(os.path.lexists(os.path.join(self.pasta, nome)), nome)
        self.assertGreaterEqual(resultado["apagados"], 8)

    def test_tira_as_senhas_do_app_do_cofre(self):
        cofre = _CofreFalso()
        resultado = apagar_dados.apagar(cofre=cofre, agendar=False)
        servicos = {servico for servico, _ in cofre.apagadas}
        self.assertTrue({"AutoCandidato", "AutoCandidato Configuracoes", "AutoCandidato Gmail OAuth", "AutoCandidato LinkedIn", "AutoCandidato X"} <= servicos)
        self.assertEqual(resultado["credenciais"], len(cofre.apagadas))
        self.assertIn(("AutoCandidato", "eu@gmail.com"), cofre.apagadas)  # O perfil do ambiente de teste

    def test_um_item_preso_nao_impede_o_resto(self):
        self._criar("config.json", "profiles.json")
        original = apagar_dados._apagar_caminho

        def preso(caminho):
            if caminho.endswith("config.json"):
                raise PermissionError("em uso")
            original(caminho)
        with mock.patch.object(apagar_dados, "_apagar_caminho", side_effect=preso):
            apagar_dados.apagar(cofre=_CofreFalso(), agendar=False)
        self.assertTrue(os.path.exists(os.path.join(self.pasta, "config.json")))
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "profiles.json")))

    def test_o_que_ficou_preso_sai_depois_que_o_app_fecha(self):
        self._criar("autocandidato.log", "whatsapp-profile/")
        with mock.patch.object(apagar_dados.sys, "platform", "win32"), mock.patch.object(apagar_dados.subprocess, "Popen") as popen:
            apagar_dados.apagar(cofre=_CofreFalso())
        comando = popen.call_args[0][0]
        self.assertEqual(comando[:2], ["cmd", "/c"])
        self.assertIn('del /f /q "' + os.path.join(self.pasta, "autocandidato.log") + '"', comando[2])
        self.assertIn('rd /s /q "' + os.path.join(self.pasta, "whatsapp-profile") + '"', comando[2])

    def test_so_confirma_digitando_apagar(self):
        self.assertTrue(apagar_dados.confirmou(" apagar "))
        for resposta in ("", "sim", "APAGA", None):
            self.assertFalse(apagar_dados.confirmou(resposta))

    def test_a_copia_de_antes_e_o_exportar_tudo(self):
        cand_db.registrar_candidatura("rh@empresa.com.br", vaga="TI", empresa="Empresa")
        caminho = apagar_dados.gerar_copia_antes(os.path.join(self.ambiente.pasta.name, "copia.zip"))
        with __import__("tempfile").TemporaryDirectory() as temporaria:
            self.assertEqual(relatorios.conferir_pacote(caminho, temporaria)["candidaturas"], 1)


class TestImagemDoResultado(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_png_1080_por_1080_com_os_numeros_da_semana(self):
        cid = cand_db.registrar_candidatura("rh@empresa.com.br", vaga="TI", empresa="Empresa Secreta")
        self.assertTrue(cid)
        dados = imagem_do_resultado.numeros(7)
        self.assertEqual(list(dados), ["Currículos enviados", "Respostas", "Entrevistas"])
        self.assertEqual(dados["Currículos enviados"], 1)
        caminho = imagem_do_resultado.gerar(dias=7)
        self.assertTrue(caminho.startswith(self.ambiente.pasta.name) or os.path.abspath(caminho).startswith(os.path.abspath(self.ambiente.pasta.name)))
        with open(caminho, "rb") as f:
            cabecalho = f.read(24)
        self.assertEqual(cabecalho[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", cabecalho[16:24]), (1080, 1080))

    def test_a_imagem_nao_leva_empresa_nem_contato(self):
        fonte = open(os.path.join(RAIZ, "modules", "imagem_do_resultado.py"), encoding="utf-8").read()
        for proibido in ("empresa", "destinatario", "email", "telefone"):
            self.assertNotIn(proibido, re.sub(r'""".*?"""', "", fonte, flags=re.S).lower().replace("empresa secreta", ""), proibido)


class TestApoioEPagina(unittest.TestCase):
    def test_sem_link_nao_apoia(self):
        with mock.patch.object(painel_da_busca, "LINK_APOIO", ""), mock.patch.object(painel_da_busca.webbrowser, "open") as abrir:
            self.assertFalse(painel_da_busca.apoiar(mock.Mock()))
        abrir.assert_not_called()

    def test_link_abre_a_pagina_e_chave_pix_e_copiada(self):
        with mock.patch.object(painel_da_busca, "LINK_APOIO", "https://apoia.se/exemplo"), mock.patch.object(painel_da_busca.webbrowser, "open") as abrir:
            self.assertTrue(painel_da_busca.apoiar(mock.Mock()))
        abrir.assert_called_once_with("https://apoia.se/exemplo")
        raiz = mock.Mock()
        with mock.patch.object(painel_da_busca, "LINK_APOIO", "123e4567-e89b-12d3-a456-426614174000"), mock.patch.object(painel_da_busca.tema, "mostrar_toast"):
            self.assertTrue(painel_da_busca.apoiar(raiz))
        raiz.clipboard_append.assert_called_once_with("123e4567-e89b-12d3-a456-426614174000")

    def test_o_link_de_apoio_padrao_esta_vazio(self):
        self.assertEqual(painel_da_busca.LINK_APOIO, "")  # O autor preenche; nunca telefone, e-mail ou CPF

    def test_pagina_do_projeto(self):
        pagina = open(os.path.join(RAIZ, "site", "index.html"), encoding="utf-8").read()
        for pedaco in ("releases/latest", "Privacidade", "vídeo de 1 minuto", "<title>"):
            self.assertIn(pedaco, pagina)
        self.assertNotRegex(pagina, r"[\w.]+@[\w.]+\.\w+")  # Sem e-mail
        self.assertNotRegex(pagina, r"\(?\d{2}\)?\s?9?\d{4}-?\d{4}")  # Sem telefone


if __name__ == "__main__":
    unittest.main()
