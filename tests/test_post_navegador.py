"""Robô do post pelo Chrome, testado numa imitação do feed do LinkedIn: escreve o texto, só clica em Publicar com clicar=True, não se disfarça e para em qualquer verificação."""
import os
import shutil
import tempfile
import tkinter
import unittest
from pathlib import Path
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.linkedin_automacao as linkedin_automacao
import modules.post_gui as post_gui
import modules.post_linkedin as post
import modules.post_navegador as robo_post
import modules.whatsapp_automation as wpp

PAGINA = (Path(__file__).parent / "fixtures" / "linkedin_post_falso.html").as_uri()
TEXTO = "Primeira linha do post, com acentuação 🚀\n\nSegunda parte: o que eu aprendi com a notícia.\n\nFonte: TI Inside\nhttps://tiinside.com.br/vazamento\n\n#TI #Segurança"


def _juntar(texto):
    return " ".join((texto or "").split())


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestRoboDoPost(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="post_teste_")
        self.addCleanup(shutil.rmtree, self.perfil, ignore_errors=True)
        self.addCleanup(self.ambiente.encerrar)
        self.publicados, self.na_caixa = None, None

    def _driver(self):
        """Chrome sem janela que guarda o que a página registrou antes de fechar."""
        driver = wpp.criar_driver(self.perfil, headless=True, aviso_de_automacao=True)
        sair = driver.quit

        def guardar_e_sair():
            try:
                self.publicados = driver.execute_script("return window.publicados || []")
                self.na_caixa = driver.execute_script("const e = document.querySelector('[contenteditable]'); return e ? e.innerText : null;")
            except Exception:
                pass
            sair()
        driver.quit = guardar_e_sair
        return driver

    def _publicar(self, cenario="simples", clicar=True, texto=TEXTO, url=None):
        robo = lambda: robo_post.RoboDoPost(criar_driver=self._driver, url_inicial=url or f"{PAGINA}?cenario={cenario}")
        with mock.patch.object(linkedin_automacao.notificacoes, "notificar"):
            return robo_post.publicar(texto, clicar=clicar, criar_robo=robo)

    def test_escreve_o_texto_inteiro_e_publica(self):
        self.assertEqual(self._publicar(), (robo_post.PUBLICADO, ""))
        self.assertEqual(len(self.publicados), 1)
        self.assertEqual(_juntar(self.publicados[0]), _juntar(TEXTO))  # Acentos, emoji, link e hashtags
        self.assertIn("\n", self.publicados[0].strip())  # As linhas continuam separadas

    def test_texto_dos_posts_dos_outros_nao_conta_como_verificacao(self):  # O feed falso fala em 'verificação de segurança' e 'conta restrita'
        self._publicar()
        self.assertIsNone(linkedin_automacao.pausado_ate())

    def test_sem_clicar_o_robo_so_escreve(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_ESPERANDO_VOCE_SEG", 2):
            situacao, motivo = self._publicar(clicar=False)
        self.assertEqual((situacao, motivo), (robo_post.NAO, "o tempo para publicar acabou"))
        self.assertEqual(self.publicados, [])
        self.assertEqual(_juntar(self.na_caixa), _juntar(TEXTO))

    def test_sem_clicar_quem_publica_e_voce(self):
        self.assertEqual(self._publicar("voce_publica", clicar=False), (robo_post.PUBLICADO, ""))
        self.assertEqual(len(self.publicados), 1)

    def test_fechar_a_caixa_nao_conta_como_publicado(self):
        situacao, motivo = self._publicar("voce_fecha", clicar=False)
        self.assertEqual(situacao, robo_post.NAO)
        self.assertIn("fechada", motivo)
        self.assertEqual(self.publicados, [])

    def test_sem_o_botao_abre_a_caixa_pelo_endereco(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_PAGINA_SEG", 1):
            self.assertEqual(self._publicar("sem_botao"), (robo_post.PUBLICADO, ""))
        self.assertEqual(len(self.publicados), 1)

    def test_caixa_dentro_de_area_isolada_da_pagina(self):
        """Em 03 e 04/11/2026 o robô não achou a caixa no LinkedIn de verdade. Agora ele procura também dentro do shadow DOM."""
        self.assertEqual(self._publicar("sombra"), (robo_post.PUBLICADO, ""))
        self.assertEqual(_juntar(self.publicados[0]), _juntar(TEXTO))

    def test_botao_que_nao_abre_a_caixa_tenta_pelo_endereco(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_CAIXA_SEG", 1), mock.patch.object(robo_post, "print_log") as log:
            self.assertEqual(self._publicar("botao_morto"), (robo_post.PUBLICADO, ""))
        self.assertTrue(any("caixa não abriu" in c.args[0] for c in log.call_args_list))

    def test_sem_caixa_o_log_mostra_o_que_havia_na_pagina(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_PAGINA_SEG", 1), mock.patch.object(robo_post, "print_log") as log:
            self.assertEqual(self._publicar("vazio"), (robo_post.NAO, robo_post.SEM_CAIXA))
        self.assertIsNone(linkedin_automacao.pausado_ate())  # A dica do feed fala em 'verificação de segurança': não é aviso do LinkedIn
        diagnostico = next(c.args[0] for c in log.call_args_list if c.args[0].startswith("LinkedIn (diagnóstico)"))
        self.assertIn("0 janela(s) aberta(s)", diagnostico)
        self.assertNotIn("Dica do dia", diagnostico)  # Nada dos posts vai para o log

    def test_a_janela_do_post_nao_e_minimizada(self):
        """Você quer ver o Chrome abrir e publicar: a opção de minimizar é só do WhatsApp."""
        config_mgr._current_config["whatsapp_minimizar"] = True
        criados = []

        def driver():
            criados.append(self._driver())
            criados[-1].minimize_window = mock.Mock()
            return criados[-1]
        robo = lambda: robo_post.RoboDoPost(criar_driver=driver, url_inicial=f"{PAGINA}?cenario=simples")
        with mock.patch.object(linkedin_automacao.notificacoes, "notificar"):
            self.assertEqual(robo_post.publicar(TEXTO, clicar=True, criar_robo=robo), (robo_post.PUBLICADO, ""))
        criados[0].minimize_window.assert_not_called()

    def test_com_o_app_em_segundo_plano_a_janela_do_post_abre_minimizada(self):
        import modules.bandeja as bandeja
        bandeja.marcar_escondido(True)
        self.addCleanup(bandeja.marcar_escondido, False)
        criados = []

        def driver():
            criados.append(self._driver())
            criados[-1].minimize_window = mock.Mock()
            return criados[-1]
        robo = lambda: robo_post.RoboDoPost(criar_driver=driver, url_inicial=f"{PAGINA}?cenario=nativo")
        with mock.patch.object(linkedin_automacao.notificacoes, "notificar"):
            self.assertEqual(robo_post.publicar(TEXTO, clicar=True, criar_robo=robo), (robo_post.PUBLICADO, ""))
        criados[0].minimize_window.assert_called_once()

    def test_editor_que_recusa_texto_colado_recebe_tecla_por_tecla(self):
        texto = "Post sem emoji, digitado tecla por tecla.\nSegunda linha."
        self.assertEqual(self._publicar("ignora_colar", texto=texto), (robo_post.PUBLICADO, ""))
        self.assertEqual(_juntar(self.publicados[0]), _juntar(texto))

    def test_verificacao_para_tudo_e_nao_tenta_passar(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_PAGINA_SEG", 1):
            situacao, motivo = self._publicar("verificacao")
        self.assertEqual((situacao, motivo), (robo_post.NAO, "o LinkedIn pediu uma verificação"))
        self.assertIsNotNone(linkedin_automacao.pausado_ate())
        self.assertEqual(self.publicados, [])

    def test_sem_aviso_de_publicado_fica_para_voce_conferir(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_AVISO_SEG", 1):
            situacao, motivo = self._publicar("sem_confirmacao")
        self.assertEqual(situacao, robo_post.TALVEZ)
        self.assertIn("não confirmou", motivo)

    def test_caixa_que_continua_aberta_fica_para_voce_conferir(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_CONFIRMAR_SEG", 1):
            situacao, motivo = self._publicar("recusa")
        self.assertEqual(situacao, robo_post.TALVEZ)
        self.assertIn("continuou aberta", motivo)
        self.assertEqual(self.publicados, [])

    def test_caixa_em_dialog_nativo_como_o_linkedin_de_novembro(self):
        """Em 06/11/2026 a caixa do LinkedIn era um <dialog> nativo com um editor TipTap sem rótulo, e o robô não a reconhecia. O campo
        também é trocado no primeiro foco, como a página que se remonta (em 05/11 isso derrubou as 3 tentativas do dia)."""
        self.assertEqual(self._publicar("nativo"), (robo_post.PUBLICADO, ""))
        self.assertEqual(len(self.publicados), 1)
        self.assertEqual(_juntar(self.publicados[0]), _juntar(TEXTO))

    def test_dialog_nativo_tambem_abre_pelo_endereco(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_PAGINA_SEG", 2):
            self.assertEqual(self._publicar(url=f"{PAGINA}?cenario=nativo&botao=nao"), (robo_post.PUBLICADO, ""))
        self.assertEqual(len(self.publicados), 1)

    def test_dialog_nativo_sem_clicar_o_robo_so_escreve(self):
        with mock.patch.object(robo_post, "TEMPO_MAX_ESPERANDO_VOCE_SEG", 2):
            situacao, motivo = self._publicar("nativo", clicar=False)
        self.assertEqual((situacao, motivo), (robo_post.NAO, "o tempo para publicar acabou"))
        self.assertEqual(self.publicados, [])
        self.assertEqual(_juntar(self.na_caixa), _juntar(TEXTO))

    def test_botao_trocado_enquanto_a_pagina_monta(self):
        """O botão do começo ainda não funciona e é trocado por outro: o robô espera a página parar de mudar antes de clicar."""
        with mock.patch.object(robo_post, "TEMPO_MAX_CAIXA_SEG", 2), mock.patch.object(robo_post, "print_log") as log:
            self.assertEqual(self._publicar("hidrata"), (robo_post.PUBLICADO, ""))
        self.assertFalse(any("caixa não abriu" in c.args[0] for c in log.call_args_list))  # O clique valeu: não precisou do endereço

    def test_sem_login_nao_espera_quando_e_automatico(self):
        situacao, motivo = self._publicar(url=f"{PAGINA}?cenario=simples#/login")
        self.assertEqual(situacao, robo_post.NAO)
        self.assertIn("Clique em Entrar", motivo)


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestPaginaRealDoLinkedIn(unittest.TestCase):
    """Contrato com a página real: a fotografia limpa da caixa de publicação que o robô tirou do LinkedIn em 06/11/2026 (textos viraram x,
    números viraram 0). Se o robô deixar de achar o campo do post nela, um conserto quebrou o que já funcionava de verdade."""

    def test_o_robo_acha_o_campo_do_post_na_caixa_real(self):
        perfil = tempfile.mkdtemp(prefix="contrato_")
        self.addCleanup(shutil.rmtree, perfil, ignore_errors=True)
        driver = wpp.criar_driver(perfil, headless=True, aviso_de_automacao=True)
        self.addCleanup(driver.quit)
        driver.get((Path(__file__).parent / "fixtures" / "linkedin_post_real_20261106.html").as_uri())
        driver.execute_script("const d = document.querySelector('dialog'); if (d && !d.open) d.showModal();")  # A fotografia não guarda o 'aberta'
        campo = driver.execute_script(robo_post._JS_EDITOR)
        self.assertIsNotNone(campo)
        self.assertEqual(campo.get_attribute("contenteditable"), "true")
        self.assertIn("ProseMirror", campo.get_attribute("class"))
        self.assertGreaterEqual(driver.execute_script(robo_post._JS_DIAGNOSTICO)["janelas"], 1)


class TestQuandoORoboNaoRoda(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_outro_robo_do_linkedin_usando_o_chrome(self):
        criar = mock.MagicMock()
        self.assertTrue(linkedin_automacao._rodando.acquire(blocking=False))
        try:
            self.assertIsNone(robo_post.publicar("Texto", clicar=True, criar_robo=criar))
        finally:
            linkedin_automacao._rodando.release()
        criar.assert_not_called()

    def test_depois_de_uma_verificacao_nem_abre_o_chrome(self):
        cand_db.meta_salvar("linkedin_pausado_ate", "2999-01-01 00:00:00")
        criar = mock.MagicMock()
        situacao, motivo = robo_post.publicar("Texto", clicar=True, criar_robo=criar)
        self.assertEqual(situacao, robo_post.NAO)
        self.assertIn("parado até", motivo)
        criar.assert_not_called()

    def test_erro_depois_do_clique_fica_para_voce_conferir(self):
        robo = mock.MagicMock(clicou=True)
        robo.publicar.side_effect = RuntimeError("caiu")
        self.assertEqual(robo_post.publicar("Texto", clicar=True, criar_robo=lambda: robo)[0], robo_post.TALVEZ)
        robo.clicou = False
        self.assertEqual(robo_post.publicar("Texto", clicar=True, criar_robo=lambda: robo)[0], robo_post.NAO)
        self.assertTrue(linkedin_automacao._rodando.acquire(blocking=False))  # O Chrome ficou livre de novo
        linkedin_automacao._rodando.release()


class StaleElementReferenceException(Exception):
    """Mesmo nome do erro do Selenium: o robô reconhece o erro pelo nome."""


class JavascriptException(Exception):
    """Mesmo nome do erro do Selenium."""


class TestPaginaQueSeRemonta(unittest.TestCase):
    """Em 05/11/2026 o LinkedIn remontou a página no meio e as 3 tentativas do dia caíram com StaleElementReferenceException."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _robo(self, driver=None):
        robo = robo_post.RoboDoPost(criar_driver=lambda: driver)
        robo.driver = driver
        return robo

    def test_elemento_velho_conta_como_ainda_nao(self):
        respostas = iter([StaleElementReferenceException("stale element not found in the current frame"), None, "campo"])

        def condicao():
            resposta = next(respostas)
            if isinstance(resposta, Exception):
                raise resposta
            return resposta
        robo = self._robo()
        self.assertEqual(robo._esperar(condicao, 5), "campo")
        self.assertIn("StaleElementReferenceException", robo.ultimo_erro)

    def test_outro_erro_continua_aparecendo(self):
        with self.assertRaises(ValueError):
            self._robo()._esperar(mock.Mock(side_effect=ValueError("defeito")), 5)

    def test_erro_no_clique_em_publicar_nunca_clica_de_novo(self):
        """Se a chamada que clica em Publicar der erro, não dá para saber se o post saiu: o erro sobe (fica TALVEZ) e não há segundo clique."""
        driver = mock.Mock()
        driver.execute_script.side_effect = JavascriptException("execution context was destroyed")
        robo = self._robo(driver)
        with self.assertRaises(JavascriptException):
            robo._clicar_em_publicar()
        self.assertTrue(robo.clicou)
        self.assertEqual(driver.execute_script.call_count, 1)
        robo.publicar = mock.Mock(side_effect=JavascriptException("execution context was destroyed"))
        self.assertEqual(robo_post.publicar("Texto", clicar=True, criar_robo=lambda: robo)[0], robo_post.TALVEZ)

    def test_botao_que_nao_fica_liberado_nao_conta_como_clique(self):
        driver = mock.Mock()
        driver.execute_script.return_value = False
        robo = self._robo(driver)
        with mock.patch.object(robo_post, "TEMPO_MAX_BOTAO_PUBLICAR_SEG", 0.5), mock.patch.object(robo, "_registrar_diagnostico"):
            situacao, _ = robo._clicar_em_publicar()
        self.assertEqual(situacao, robo_post.NAO)
        self.assertFalse(robo.clicou)
        self.assertGreater(driver.execute_script.call_count, 1)  # Procurou de novo, sem nunca clicar


class TestAvisoDePublicado(unittest.TestCase):
    """O texto do aviso real do LinkedIn ainda não foi visto: os jeitos mais prováveis contam, e frases do feed sem relação não."""

    def test_avisos_que_contam(self):
        for aviso in ("Publicação realizada. Ver publicação", "Sua publicação foi compartilhada", "Post publicado", "Publicado com sucesso",
                      "1 notificação Visualizar publicação", "Post successful. View post"):
            self.assertTrue(robo_post._PUBLICACAO_FEITA.search(aviso), aviso)

    def test_frases_que_nao_contam(self):
        for aviso in ("0 notificações", "Começar publicação", "Publicar para qualquer pessoa", "Algo deu errado. Tente de novo."):
            self.assertFalse(robo_post._PUBLICACAO_FEITA.search(aviso), aviso)


class TestSemDisfarce(unittest.TestCase):
    def test_os_robos_do_linkedin_mostram_que_o_chrome_esta_sendo_controlado(self):
        with mock.patch("selenium.webdriver.Chrome") as chrome:
            wpp.criar_driver(tempfile.gettempdir(), aviso_de_automacao=True)
        self.assertNotIn("enable-automation", chrome.call_args.kwargs["options"].experimental_options["excludeSwitches"])
        with mock.patch.object(wpp, "criar_driver") as criar:
            robo_post.RoboDoPost().criar_driver()
            linkedin_automacao.RoboLinkedIn().criar_driver()
        self.assertTrue(all(c.kwargs.get("aviso_de_automacao") for c in criar.call_args_list))

    def test_nada_de_esconder_o_robo_ou_passar_por_verificacao(self):
        raiz = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
        for nome in ("post_navegador.py", "linkedin_automacao.py"):
            with open(os.path.join(raiz, nome), encoding="utf-8") as arquivo:
                fonte = arquivo.read().lower()
            for proibido in ("automationcontrolled", "navigator.webdriver", "stealth", "undetected", "user-agent"):
                self.assertNotIn(proibido, fonte, nome)


class TestBotaoDaTela(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.post_id = cand_db.post_criar(post_linkedin_hoje(), texto="Texto do post", noticia_titulo="Notícia")

    def _clicar(self, resultado):
        with mock.patch.object(post_gui, "executar_em_thread", side_effect=lambda f: f()), mock.patch.object(post_gui, "na_ui", side_effect=lambda f, *a: f(*a)), \
                mock.patch.object(post_gui.post_navegador, "publicar", return_value=resultado) as robo:
            refs = post_gui.abrir(self.root)
            refs["escrever_no_linkedin"]()
        return refs, robo

    def test_o_robo_da_tela_nunca_clica_em_publicar(self):
        refs, robo = self._clicar((robo_post.NAO, "o tempo para publicar acabou"))
        self.assertEqual(robo.call_args.args, ("Texto do post",))
        self.assertNotIn("clicar", robo.call_args.kwargs)
        self.assertEqual(cand_db.post_obter(self.post_id)["status"], post.RASCUNHO)
        self.assertIn("Já publiquei", refs["status"].cget("text"))

    def test_quando_voce_publica_a_tela_marca(self):
        refs, _ = self._clicar((robo_post.PUBLICADO, ""))
        self.assertEqual(cand_db.post_obter(self.post_id)["status"], post.PUBLICADO)
        self.assertEqual(refs["status"].cget("text"), "Publicado no seu perfil.")


def post_linkedin_hoje():
    from datetime import date
    return date.today().isoformat()


if __name__ == "__main__":
    unittest.main()
