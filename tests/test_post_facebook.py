"""Robô do Facebook, testado numa imitação do feed: escreve o post inteiro na caixa de publicação, nunca clica em Publicar, espera você
entrar sem tocar no login, para em verificação, não se disfarça e só fecha a janela depois que você publica."""
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO

import faxina
import modules.fotografia_pagina as fotografia
import modules.post_facebook as facebook
import modules.whatsapp_automation as wpp

PAGINA = (Path(__file__).parent / "fixtures" / "facebook_post_falso.html").as_uri()
TEXTO = "Primeira linha do post, com acentuação 🚀\n\nSegunda parte: o que eu aprendi com a notícia.\n\nFonte: TI Inside\nhttps://tiinside.com.br/vazamento\n\n#TI #Segurança"


def _juntar(texto):
    return " ".join((texto or "").split())


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestRoboDoFacebook(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="facebook_teste_")
        self.addCleanup(shutil.rmtree, self.perfil, ignore_errors=True)
        self.addCleanup(self.ambiente.encerrar)
        self.pagina = {}
        for nome, valor in (("TEMPO_DEPOIS_DE_FECHAR_SEG", 0), ("TEMPO_MAX_ESPERANDO_VOCE_SEG", 3)):
            troca = mock.patch.object(facebook, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def _driver(self):
        """Chrome sem janela que guarda o que a página registrou antes de fechar."""
        driver = wpp.criar_driver(self.perfil, headless=True, aviso_de_automacao=True)
        sair = driver.quit

        def guardar_e_sair():
            try:
                self.pagina = driver.execute_script("return {publicados: window.publicados, login: window.mexeuNoLogin, "
                                                    "comentario: window.comentario(), caixa: window.textoDaCaixa()}")
            except Exception:
                pass
            sair()
        driver.quit = guardar_e_sair
        return driver

    def _escrever(self, cenario="simples", pronto=None):
        robo = lambda: facebook.RoboDoFacebook(criar_driver=self._driver, url=f"{PAGINA}?cenario={cenario}")
        return facebook.escrever(TEXTO, pronto=pronto, criar_robo=robo)

    def test_escreve_o_post_inteiro_e_nao_clica_em_publicar(self):  # O feed falso fala em 'verificação de segurança' e 'conta bloqueada'
        avisos = []
        self.assertEqual(self._escrever(pronto=lambda: avisos.append(1)), (True, ""))
        self.assertEqual(avisos, [1])
        self.assertEqual(self.pagina["publicados"], [])  # Esperou você e fechou sem clicar em Publicar
        self.assertEqual(_juntar(self.pagina["caixa"]), _juntar(TEXTO))  # Acentos, emoji, link e hashtags
        self.assertIn("\n", self.pagina["caixa"].strip())  # As linhas continuam separadas
        self.assertEqual(self.pagina["comentario"], "")  # Nada no campo de comentário do post do feed

    def test_quem_publica_e_voce_e_a_janela_fecha_depois(self):
        with mock.patch.object(facebook, "TEMPO_MAX_ESPERANDO_VOCE_SEG", 60):
            inicio = time.monotonic()
            self.assertEqual(self._escrever("voce_publica"), (True, ""))
        self.assertLess(time.monotonic() - inicio, 45)  # Fechou logo depois do seu Publicar, sem esperar o tempo todo
        self.assertEqual([_juntar(p) for p in self.pagina["publicados"]], [_juntar(TEXTO)])

    def test_na_segunda_tela_do_avancar_a_janela_continua_aberta(self):
        with mock.patch.object(facebook, "TEMPO_MAX_ESPERANDO_VOCE_SEG", 60):
            self.assertEqual(self._escrever("avancar"), (True, ""))
        self.assertEqual(len(self.pagina["publicados"]), 1)  # A janela ainda estava aberta quando você clicou em Publicar

    def test_espera_voce_entrar_sem_tocar_no_login(self):
        self.assertEqual(self._escrever("login"), (True, ""))
        self.assertFalse(self.pagina["login"])
        self.assertEqual(_juntar(self.pagina["caixa"]), _juntar(TEXTO))

    def test_sem_entrar_desiste_e_nao_digita_nada(self):
        with mock.patch.object(facebook, "TEMPO_MAX_LOGIN_SEG", 2):
            self.assertEqual(self._escrever("nunca_entra"), (False, facebook.SEM_LOGIN))
        self.assertFalse(self.pagina["login"])

    def test_verificacao_para_e_nao_tenta_passar(self):
        self.assertEqual(self._escrever("verificacao"), (False, facebook.VERIFICACAO))
        self.assertEqual(self.pagina["publicados"], [])

    def test_sem_a_caixa_deixa_diagnostico_e_fotografia_limpa(self):
        with mock.patch.object(facebook, "TEMPO_MAX_PAGINA_SEG", 1):
            self.assertEqual(self._escrever("vazio"), (False, facebook.SEM_CAIXA))
        fotos = [f for f in os.listdir(fotografia.PASTA) if f.startswith("facebook_")]
        self.assertEqual(len(fotos), 1)
        with open(os.path.join(fotografia.PASTA, fotos[0]), encoding="utf-8") as arquivo:
            self.assertNotIn("Bia", arquivo.read())  # Nomes e textos da página viram x


class TestSemChrome(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_uma_janela_por_vez(self):
        facebook._rodando.acquire()
        try:
            self.assertEqual(facebook.escrever("Olá"), (False, facebook.OCUPADO))
        finally:
            facebook._rodando.release()

    def test_chrome_que_nao_abre_explica_o_motivo(self):
        def sem_chrome():
            raise RuntimeError("session not created: user data directory is already in use")
        escreveu, motivo = facebook.escrever("Olá", criar_robo=lambda: facebook.RoboDoFacebook(criar_driver=sem_chrome))
        self.assertFalse(escreveu)
        self.assertIn("perfil do Facebook já está aberto", motivo)

    def test_nao_se_disfarca_nunca_clica_em_publicar_e_o_login_fica_fora_do_github(self):
        with mock.patch.object(wpp, "criar_driver") as criar:
            facebook.RoboDoFacebook().criar_driver()
        self.assertEqual(criar.call_args.args, ("facebook-profile",))
        self.assertTrue(criar.call_args.kwargs.get("aviso_de_automacao"))
        with open(facebook.__file__, encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        for proibido in ("automationcontrolled", "navigator.webdriver", "stealth", "undetected", "user-agent", "password\"]').value", "send_keys(senha"):
            self.assertNotIn(proibido, fonte.lower())
        self.assertEqual(fonte.count(".click()"), 1)  # Só o 'No que você está pensando?'
        self.assertIn("achados[0].click()", fonte)
        self.assertIn("facebook-profile", faxina.PASTAS_PROIBIDAS)


if __name__ == "__main__":
    unittest.main()
