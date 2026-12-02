import os
import queue
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from selenium.common.exceptions import WebDriverException

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.profile_manager as profile_mgr
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

PAGINA_FALSA = Path(__file__).parent / "fixtures" / "whatsapp_falso.html"
TEXTO_DO_ENVIO = "Olá! Tenho interesse na vaga de Vendedor Externo."
REPETIDA = "false_556199999999@c.us_REPETIDA"
CHROME_INSTALADO = any(os.path.exists(p) for p in (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"))) or bool(shutil.which("google-chrome"))


class TestMetadados(unittest.TestCase):
    def test_formato_brasileiro_e_americano(self):
        self.assertEqual(wpp.interpretar_meta("[17:15, 27/10/2026] Rainha: "), (datetime(2026, 10, 27, 17, 15), "Rainha"))
        self.assertEqual(wpp.interpretar_meta("[5:15 PM, 10/27/2026] Mom: "), (datetime(2026, 10, 27, 17, 15), "Mom"))
        self.assertEqual(wpp.interpretar_meta(""), (None, ""))


class TestMensagensQueNaoSaoVagas(unittest.TestCase):
    """O WhatsApp atual não marca mais 'enviada por mim' como antes: suas mensagens ("KD as vagas") eram analisadas."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()  # Perfil ativo: Maria Silva

    def tearDown(self):
        self.ambiente.encerrar()

    def test_reconhece_as_suas_mensagens(self):
        minha = wpp.MonitorWhatsApp("Rainha", lambda m: None)._e_mensagem_minha
        self.assertTrue(minha({"enviada_por_mim": True}, "Filipe"))  # Tiques de entrega (e aprende o nome)
        self.assertTrue(minha({}, "Filipe"))
        self.assertTrue(minha({}, "Maria Silva"))  # O nome do perfil usado no WhatsApp
        self.assertFalse(minha({}, "Rainha"))
        self.assertFalse(minha({}, ""))  # Imagem sem legenda não tem remetente

    def test_nome_de_outro_perfil_nao_conta(self):
        profile_mgr._current_profiles["Irmã"] = {"seu_nome_completo": "Ana Beatriz", "seu_primeiro_nome": "Ana"}
        self.assertFalse(wpp.MonitorWhatsApp("Família", lambda m: None)._e_mensagem_minha({}, "Ana Beatriz"))

    def test_mesma_vaga_encaminhada_de_novo_tem_a_mesma_chave(self):
        texto = "Vaga de Suporte Técnico de TI. Interessados enviar o currículo para rh@techsuporte.com.br"
        self.assertEqual(wpp._chave_do_conteudo(texto, None), wpp._chave_do_conteudo(texto.replace(". ", ".  ").upper(), None))
        self.assertIsNone(wpp._chave_do_conteudo("Pois é", None))  # Textos curtos se repetem naturalmente
        self.assertTrue(wpp._chave_do_conteudo("", "aW1hZ2Vt").startswith("imagem:"))


class TestEnvioSemNavegador(unittest.TestCase):
    """Partes do envio pelo WhatsApp que não precisam do Chrome."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_mensagem_que_acompanha_o_curriculo(self):
        perfil = {"seu_nome_completo": "Maria Silva", "seu_primeiro_nome": "Maria"}
        texto = wpp.mensagem_com_curriculo({"nome_vaga": "Vendedor Externo", "nome_empresa": "Vero"}, perfil)
        self.assertTrue(texto.startswith("Olá! Tenho interesse na vaga de Vendedor Externo"))
        self.assertTrue(texto.endswith("Maria Silva"))
        self.assertIn("vaga de emprego que vocês divulgaram", wpp.mensagem_com_curriculo({}, perfil))  # Sem o cargo

    def test_sem_monitoramento_abre_o_whatsapp_so_para_enviar(self):
        wpp.enfileirar_envio(wpp.EnvioWhatsApp("61900004333", "Olá"))
        self.assertEqual(self.ambiente.sessoes_whatsapp, [""])
        sessao = SimpleNamespace(encerrando=False)
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=True), mock.patch.object(wpp, "_monitor_atual", sessao):
            wpp.enfileirar_envio(wpp.EnvioWhatsApp("61900004333", "Olá"))  # Monitoramento ligado: só entra na fila
        self.assertEqual(self.ambiente.sessoes_whatsapp, [""])
        self.assertEqual(len(self.ambiente.envios_whatsapp()), 2)

    def test_se_o_chrome_nao_abre_o_envio_falha_com_aviso(self):
        resultados, fila = [], queue.Queue()
        fila.put(wpp.EnvioWhatsApp("61900004333", "Olá", ao_concluir=lambda ok, detalhe: resultados.append((ok, detalhe))))
        def sem_chrome():
            raise RuntimeError("cannot find Chrome binary")
        wpp.MonitorWhatsApp("", None, criar_driver=sem_chrome, fila_envios=fila, so_enviar=True).executar()
        self.assertEqual(resultados, [(False, wpp.MOTIVO_SEM_WHATSAPP)])  # A vaga fica como Erro, para tentar de novo

    def test_curriculo_copiado_para_colar_na_conversa(self):
        caminho = os.path.join(self.ambiente.pasta.name, "Currículo d'Maria.pdf")
        with open(caminho, "wb") as f:
            f.write(b"%PDF-1.4")
        with mock.patch.object(wpp.subprocess, "run") as executar:
            self.assertTrue(wpp.copiar_arquivo_para_area_de_transferencia(caminho))
            self.assertFalse(wpp.copiar_arquivo_para_area_de_transferencia(caminho + ".nao-existe"))
        comando = executar.call_args.args[0][-1]
        self.assertEqual(executar.call_count, 1)
        self.assertEqual(comando, f"Set-Clipboard -LiteralPath '{os.path.abspath(caminho).replace(chr(39), chr(39) * 2)}'")

    def test_abrir_conversa_com_mensagem_e_curriculo_copiado(self):
        with mock.patch.object(wpp, "copiar_arquivo_para_area_de_transferencia", return_value=True) as copiar, \
             mock.patch.object(wpp.webbrowser, "open") as abrir:
            self.assertTrue(wpp.abrir_whatsapp_com_mensagem("(61) 90000-4333", anexo=self.ambiente.curriculo, mensagem="Olá! Segue"))
        copiar.assert_called_once_with(self.ambiente.curriculo)
        abrir.assert_called_once_with("https://wa.me/5561900004333?text=Ol%C3%A1%21%20Segue")

    def test_recarrega_o_whatsapp_depois_de_varios_erros_seguidos(self):
        """No WhatsApp de verdade, um aviso na frente da lista travou o monitor (o mesmo erro a cada ciclo)."""
        from selenium.common.exceptions import ElementClickInterceptedException
        driver, parar, tentativas = mock.MagicMock(), threading.Event(), []
        monitor = wpp.MonitorWhatsApp("Rainha", None, parar, criar_driver=lambda: driver, intervalo=0, fila_envios=queue.Queue())

        def verificar():
            tentativas.append(1)
            if len(tentativas) >= 2 * wpp.FALHAS_ATE_RECARREGAR:
                parar.set()
            raise ElementClickInterceptedException("element click intercepted: Other element would receive the click")
        with mock.patch.object(monitor, "verificar", side_effect=verificar), mock.patch.object(monitor, "_aguardar_login", return_value=True):
            monitor.executar()
        # Abriu a página, recarregou depois de 5 erros seguidos e de novo depois de mais 5
        self.assertEqual([c.args[0] for c in driver.get.call_args_list], [wpp.URL_WHATSAPP] * 3)


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestMonitorComPaginaFalsa(unittest.TestCase):
    """Roda o monitor de verdade (Selenium + Chrome invisível) numa imitação do WhatsApp Web."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="wpp_teste_")  # Nunca usa o perfil real do WhatsApp

    def tearDown(self):
        self.ambiente.encerrar()
        shutil.rmtree(self.perfil, ignore_errors=True)

    def test_le_so_a_conversa_certa_com_texto_completo_e_imagens(self):
        recebidas, status, parar = [], [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar,
                                      criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri(), horas_retroativas=48, intervalo=0.5,
                                      ao_mudar_status=status.append)
        thread = threading.Thread(target=monitor.executar, daemon=True)
        thread.start()
        limite = time.time() + 90
        while time.time() < limite and not cand_db.mensagem_whatsapp_processada(REPETIDA):
            time.sleep(0.3)
        time.sleep(2)  # Mais alguns ciclos: nada pode chegar duas vezes
        parar.set()
        thread.join(30)

        ids = [m.id.split("_")[-1] for m in recebidas]
        # Sem a antiga, as minhas (formato antigo, tiques e pelo nome), a de outra conversa e a vaga repetida
        self.assertEqual(ids, ["LONGA", "NOVA", "IMAGEM"])
        self.assertTrue(cand_db.mensagem_whatsapp_processada(REPETIDA))  # A repetida foi vista, mas não entregue
        longa, nova, imagem = recebidas
        self.assertIn("univitta.alimentacao@gmail.com", longa.texto)  # Só aparece depois do "Ler mais"
        self.assertEqual((longa.remetente, longa.conversa), ("Rainha", "Rainha"))
        self.assertIn("rh@techsuporte.com.br", nova.texto)
        self.assertTrue(imagem.imagem_b64 and imagem.mime_type == "image/png")
        self.assertTrue(any("monitorando a conversa 'Rainha'" in s for s in status))
        self.assertTrue(any("parado" in s for s in status))

    def test_abre_a_conversa_mesmo_com_um_aviso_na_frente(self):
        for cenario in ("sobreposicao", "sobreposicao_fixa"):  # Um aviso que fecha com Esc e outro que não fecha
            with self.subTest(cenario=cenario):
                status, parar = [], threading.Event()
                monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, parar, intervalo=0.5, ao_mudar_status=status.append,
                                              criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                              url=PAGINA_FALSA.as_uri() + f"?cenario={cenario}", fila_envios=queue.Queue())
                thread = threading.Thread(target=monitor.executar, daemon=True)
                thread.start()
                limite = time.time() + 150  # Abrir o Chrome pode demorar quando o Selenium consulta a internet
                while time.time() < limite and not any("monitorando a conversa 'Rainha'" in s for s in status):
                    time.sleep(0.3)
                parar.set()
                thread.join(30)
                self.assertTrue(any("monitorando a conversa 'Rainha'" in s for s in status), status)

    def _monitor_de_envio(self):
        monitor = wpp.MonitorWhatsApp("", None, fila_envios=queue.Queue())
        monitor.driver = wpp.criar_driver(self.perfil, headless=True)
        return monitor

    def _enviar(self, monitor, parametros, numero="61900004333", texto=TEXTO_DO_ENVIO):
        monitor.url_envio = PAGINA_FALSA.as_uri() + (f"?{parametros}" if parametros else "")
        ok, detalhe = monitor.enviar_mensagem(numero, texto, self.ambiente.curriculo)
        return ok, detalhe, monitor.driver.execute_script("return window.enviados")

    def test_envia_o_curriculo_com_a_mensagem_mesmo_com_o_whatsapp_mudado(self):
        """Em 30/10 o WhatsApp de verdade recebia o texto e o PDF não ia: o app esperava ícones de tique com os nomes
        antigos, e depois um campo de arquivo que só nasce ao clicar em 'Documento'. A página falsa imita a estrutura
        real (lida do código público do WhatsApp Web): o PDF vai primeiro, com a mensagem na legenda."""
        monitor = self._monitor_de_envio()
        resultados, janelas = {}, {}
        try:
            for parametros in ("", "icones=antigos", "icones=novos", "icones=nenhum", "anexo=antigo", "legenda=nao&enter=nao"):
                resultados[parametros] = self._enviar(monitor, parametros)
                janelas[parametros] = monitor.driver.execute_script("return window.janelasDeArquivo")
            invalido = monitor.enviar_mensagem("61900000000", "Olá!", self.ambiente.curriculo)
            falha_do_invalido = monitor.ultima_falha
            campo_de_arquivo_intacto = monitor.driver.execute_script(
                "return !Object.prototype.hasOwnProperty.call(HTMLInputElement.prototype, 'click');")
        finally:
            monitor.driver.quit()
        documento = {"tipo": "documento", "conteudo": "cv.pdf", "legenda": TEXTO_DO_ENVIO, "para": "+5561900004333"}
        for parametros in ("", "icones=antigos", "icones=novos", "icones=nenhum", "anexo=antigo"):
            ok, detalhe, enviados = resultados[parametros]
            self.assertTrue(ok, f"{parametros}: {detalhe}")
            self.assertEqual(enviados, [documento], parametros)  # Uma mensagem só: o PDF (como documento) com a legenda
        ok, detalhe, enviados = resultados["legenda=nao&enter=nao"]
        self.assertTrue(ok, detalhe)  # Sem legenda: o PDF primeiro e depois a mensagem (pelo botão, já que o Enter não envia)
        self.assertEqual(enviados, [{**documento, "legenda": ""}, {"tipo": "texto", "conteudo": TEXTO_DO_ENVIO, "para": "+5561900004333"}])
        self.assertEqual(set(janelas.values()), {0})  # A janela de arquivos do Windows nunca abre
        self.assertTrue(campo_de_arquivo_intacto)  # Depois do envio, a página volta ao normal
        self.assertFalse(invalido[0])
        self.assertIn("não tem WhatsApp", invalido[1])
        self.assertEqual(falha_do_invalido, wpp.FALHA_NUMERO)

    def test_sem_o_item_documento_cola_o_arquivo_na_conversa(self):
        monitor = self._monitor_de_envio()
        try:
            ok, detalhe, enviados = self._enviar(monitor, "anexo=quebrado")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertEqual(enviados, [{"tipo": "documento", "conteudo": "cv.pdf", "legenda": TEXTO_DO_ENVIO, "para": "+5561900004333"}])

    def test_sem_a_caixa_de_busca_abre_a_conversa_pelo_atalho_de_teclado(self):
        recebidas, parar = [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri(), intervalo=0.5, fila_envios=queue.Queue())
        thread = threading.Thread(target=monitor.executar, daemon=True)
        with mock.patch.object(wpp, "SELETORES_BUSCA", ("#caixa-que-nao-existe",)):
            thread.start()
            limite = time.time() + 60
            while time.time() < limite and not recebidas:
                time.sleep(0.3)
            parar.set()
            thread.join(30)
        self.assertTrue(recebidas)
        self.assertEqual(recebidas[0].conversa, "Rainha")

    def test_botao_da_previa_mudou_envia_com_enter_na_legenda(self):
        monitor = self._monitor_de_envio()
        try:
            ok, detalhe, enviados = self._enviar(monitor, "botao_previa=sem_rotulo")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertEqual(enviados, [{"tipo": "documento", "conteudo": "cv.pdf", "legenda": TEXTO_DO_ENVIO, "para": "+5561900004333"}])

    def test_sem_legenda_nem_botao_nao_sai_texto_sem_o_pdf(self):
        monitor = self._monitor_de_envio()
        try:
            with mock.patch.object(wpp, "_JS_BOTAO_ENVIAR_ANEXO", "return null;"), mock.patch.object(wpp, "_JS_LEGENDA_DA_PREVIA", "return null;"):
                ok, detalhe, enviados = self._enviar(monitor, "")
        finally:
            monitor.driver.quit()
        self.assertFalse(ok)
        self.assertEqual(enviados, [])

    def test_quem_ja_recebeu_a_mensagem_recebe_so_o_pdf(self):
        """Os recrutadores de 30/10 receberam o texto sem o PDF: reenviar não pode repetir a apresentação."""
        monitor = self._monitor_de_envio()
        try:
            ok, detalhe, enviados = self._enviar(monitor, "ja_tem=mensagem")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertEqual(enviados, [{"tipo": "documento", "conteudo": "cv.pdf", "legenda": wpp.MENSAGEM_SO_PDF, "para": "+5561900004333"}])

    def test_conversa_que_demora_a_carregar_nao_confirma_pela_mensagem_antiga(self):
        """Em 30/10 o WhatsApp demorou a mostrar as mensagens logo depois de abrir: o app achou que a apresentação antiga,
        com o mesmo texto da legenda, era o envio novo e marcou 'enviado' antes de o PDF sair."""
        monitor = self._monitor_de_envio()
        try:
            ok, detalhe, enviados = self._enviar(monitor, "ja_tem=mensagem&carrega=4000")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertEqual(enviados, [{"tipo": "documento", "conteudo": "cv.pdf", "legenda": wpp.MENSAGEM_SO_PDF, "para": "+5561900004333"}])

    def test_mensagem_antiga_que_aparece_na_ultima_hora_nao_confirma_o_anexo(self):
        monitor = self._monitor_de_envio()
        try:
            with mock.patch.object(wpp, "TEMPO_MAX_CARREGAR_CONVERSA_SEG", 1):  # Só aparece depois de o app conferir a conversa
                ok, detalhe, enviados = self._enviar(monitor, "ja_tem=mensagem&carrega=2500")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertEqual(enviados, [{"tipo": "documento", "conteudo": "cv.pdf", "legenda": TEXTO_DO_ENVIO, "para": "+5561900004333"}])

    def test_o_mesmo_envio_repetido_nao_sai_de_novo(self):
        monitor = self._monitor_de_envio()
        try:
            ok, detalhe, enviados = self._enviar(monitor, "ja_tem=ambos")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertIn("já estava na conversa", detalhe)
        self.assertEqual(enviados, [])

    def test_outra_vaga_do_mesmo_contato_recebe_so_a_mensagem(self):
        """25/11/2026: o currículo tinha ido para a vaga 'Operador de Caixa'; a 'Vendedor' do mesmo número foi dada como enviada e nada saiu."""
        monitor = self._monitor_de_envio()
        try:
            ok, detalhe, enviados = self._enviar(monitor, "ja_tem=pdf")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertIn("o currículo já estava na conversa", detalhe)
        self.assertEqual([e["tipo"] for e in enviados], ["texto"])  # Nada de PDF repetido
        self.assertIn(TEXTO_DO_ENVIO, enviados[0]["conteudo"])
        self.assertIn(wpp.NOTA_CURRICULO_NA_CONVERSA, enviados[0]["conteudo"])

    def _monitor_minimizado(self):
        """Chrome de verdade com a janela minimizada, como no app com 'Minimizar o Chrome depois de conectar' ligado."""
        monitor = wpp.MonitorWhatsApp("", None, fila_envios=queue.Queue())
        monitor.driver = wpp.criar_driver(self.perfil)
        monitor.driver.get(PAGINA_FALSA.as_uri())
        monitor.driver.minimize_window()
        return monitor

    def _estado_da_janela(self, monitor):
        return monitor.driver.execute_cdp_cmd("Browser.getWindowForTarget", {})["bounds"]["windowState"]

    def _esperar_minimizar(self, monitor, tempo_max=5):
        limite = time.monotonic() + tempo_max
        while self._estado_da_janela(monitor) != "minimized" and time.monotonic() < limite:
            time.sleep(0.2)
        return self._estado_da_janela(monitor)

    @unittest.skipIf(os.environ.get("CI"), "Precisa de uma janela de verdade para minimizar")
    def test_envia_o_pdf_com_o_chrome_minimizado(self):
        """Em 30/10 o PDF não saía com o Chrome minimizado: a prévia fechava, mas o WhatsApp só cria a mensagem depois de
        um quadro da tela, e o Chrome não desenha janela minimizada."""
        monitor = self._monitor_minimizado()
        comando_real, comandos = monitor.driver.execute_cdp_cmd, []

        def anotar(comando, parametros):
            comandos.append((comando, parametros))
            return comando_real(comando, parametros)
        monitor.driver.execute_cdp_cmd = anotar
        try:
            with mock.patch.object(monitor.driver, "maximize_window") as mostrar:
                ok, detalhe, enviados = self._enviar(monitor, "")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertEqual(enviados, [{"tipo": "documento", "conteudo": "cv.pdf", "legenda": TEXTO_DO_ENVIO, "para": "+5561900004333"}])
        mostrar.assert_not_called()  # Nada aparece na tela
        self.assertEqual([p["enabled"] for c, p in comandos if c.startswith("Emulation.")], [True, False])  # Fora do anexo, volta ao normal

    @unittest.skipIf(os.environ.get("CI"), "Precisa de uma janela de verdade para minimizar")
    def test_sem_a_emulacao_mostra_a_janela_so_durante_o_envio(self):
        monitor = self._monitor_minimizado()
        comando_real = monitor.driver.execute_cdp_cmd

        def sem_emulacao(comando, parametros):
            if comando.startswith("Emulation."):
                raise WebDriverException("indisponível nesta versão do Chrome")
            return comando_real(comando, parametros)
        monitor.driver.execute_cdp_cmd = sem_emulacao
        try:
            ok, detalhe, enviados = self._enviar(monitor, "")
            estado = self._esperar_minimizar(monitor)
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertEqual(len(enviados), 1)
        self.assertEqual(estado, "minimized")  # O app esconde de novo a janela que ele mesmo mostrou

    def test_pagina_sem_quadros_nao_chega_a_clicar_em_enviar(self):
        monitor = self._monitor_de_envio()
        try:
            with mock.patch.object(monitor.driver, "execute_async_script", return_value=False), \
                    mock.patch.object(monitor.driver, "maximize_window"):
                ok, detalhe, enviados = self._enviar(monitor, "")
        finally:
            monitor.driver.quit()
        self.assertFalse(ok)
        self.assertIn("não está desenhando", detalhe)
        self.assertEqual(enviados, [])
        self.assertEqual(monitor.ultima_falha, wpp.FALHA_ENVIO)

    def test_nome_do_arquivo_cortado_na_conversa(self):
        caminho = os.path.join(self.ambiente.pasta.name, "Curriculo_Filipe_Santos_Araujo.pdf")
        with open(caminho, "wb") as f:
            f.write(b"%PDF-1.4")
        monitor = self._monitor_de_envio()
        try:
            monitor.url_envio = PAGINA_FALSA.as_uri() + "?nome=cortado&legenda=nao&icones=novos"
            ok, detalhe = monitor.enviar_mensagem("61900004333", TEXTO_DO_ENVIO, caminho)
            enviados = monitor.driver.execute_script("return window.enviados")
        finally:
            monitor.driver.quit()
        self.assertTrue(ok, detalhe)
        self.assertEqual([e["tipo"] for e in enviados], ["documento", "texto"])

    def test_pdf_preso_no_relogio_nao_conta_como_enviado(self):
        monitor = self._monitor_de_envio()
        try:
            with mock.patch.object(wpp, "TEMPO_MAX_UPLOAD_SEG", 3):
                ok, detalhe, enviados = self._enviar(monitor, "icones=novos&demora=30000")
        finally:
            monitor.driver.quit()
        self.assertFalse(ok)
        self.assertIn("ficou carregando", detalhe)
        self.assertEqual(monitor.ultima_falha, wpp.FALHA_ENVIO)

    def test_aviso_de_conta_restrita_pausa_os_envios(self):
        monitor = self._monitor_de_envio()
        try:
            ok, detalhe, enviados = self._enviar(monitor, "restrita=sim")
        finally:
            monitor.driver.quit()
        self.assertFalse(ok)
        self.assertEqual((monitor.ultima_falha, enviados), (wpp.FALHA_RISCO, []))
        pausa = seguranca.pausa_ativa()
        self.assertEqual(pausa["tipo"], seguranca.TIPO_AVISO)
        self.assertIn("restrita", pausa["motivo"])

    def _rodar_monitor(self, parametros, ate, limite=90):
        status, parar = [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, parar, intervalo=0.5, ao_mudar_status=status.append,
                                      criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + f"?{parametros}", fila_envios=queue.Queue())
        thread = threading.Thread(target=monitor.executar, daemon=True)
        thread.start()
        fim = time.time() + limite
        while time.time() < fim and not ate(status):
            time.sleep(0.3)
        parar.set()
        thread.join(30)
        return status

    def test_monitor_ve_a_faixa_de_conta_restrita(self):
        status = self._rodar_monitor("restrita=sim", lambda s: seguranca.pausa_ativa() is not None)
        self.assertIn("restrita", seguranca.pausa_ativa()["motivo"])
        self.assertTrue(any("envios pausados" in s for s in status), status)

    def test_monitor_percebe_que_o_whatsapp_desconectou_por_banimento(self):
        status = self._rodar_monitor("cenario=banida", lambda s: any("desconectou" in t for t in s))
        self.assertTrue(any("desconectou" in s for s in status), status)
        self.assertIn("banido", seguranca.pausa_ativa()["motivo"])

    def test_vaga_que_pede_pelo_whatsapp_recebe_o_curriculo_sozinha(self):
        """Do começo ao fim: a mãe manda a vaga, o app lê, decide e envia mensagem + PDF ao recrutador pelo WhatsApp."""
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, whatsapp_enviar_pelo_whatsapp=True,
                                          nota_minima_envio_automatico=0)
        fila, parar, status = queue.Queue(), threading.Event(), []

        def ao_receber(mensagem):
            if mensagem.id.endswith("VAGAWPP"):  # As outras mensagens da página já foram testadas acima
                vagas.processar_mensagem(mensagem.texto, origem=mensagem.conversa, message_id=mensagem.id)
                for envio in self.ambiente.envios_whatsapp():
                    fila.put(envio)  # A fila deste monitor (a do app é a mesma ideia)
        monitor = wpp.MonitorWhatsApp("Rainha", ao_receber, parar, criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + "?cenario=vaga_whatsapp", url_envio=PAGINA_FALSA.as_uri(),
                                      horas_retroativas=48, intervalo=0.5, ao_mudar_status=status.append, fila_envios=fila)
        with mock.patch.object(wpp, "PAUSA_ENTRE_ENVIOS_SEG", (0, 0)):
            thread = threading.Thread(target=monitor.executar, daemon=True)
            thread.start()
            limite = time.time() + 120
            while time.time() < limite and not any(r["decisao"] in (vagas.ENVIADA, vagas.ERRO) for r in cand_db.listar_vagas_recebidas()):
                time.sleep(0.3)
            depois_do_envio = len(status)
            while time.time() < limite and not any("monitorando a conversa 'Rainha'" in s for s in status[depois_do_envio:]):
                time.sleep(0.3)  # Depois do envio, volta sozinho para a conversa da Rainha
            parar.set()
            thread.join(30)

        vaga, = cand_db.listar_vagas_recebidas()
        self.assertEqual(vaga["decisao"], vagas.ENVIADA, vaga["motivo"])
        self.assertIn("pelo WhatsApp para (61) 90000-4333", vaga["motivo"])
        candidatura = cand_db.obter(vaga["candidatura_id"])
        self.assertEqual((candidatura["destinatario"], candidatura["vaga"]), ("whatsapp:61900004333", "Vendedor Externo"))
        self.assertTrue(any("enviando o currículo para (61) 90000-4333" in s for s in status))
        self.assertTrue(any("monitorando a conversa 'Rainha'" in s for s in status[depois_do_envio:]))


if __name__ == "__main__":
    unittest.main()


class TestConfirmacaoDoAnexo(unittest.TestCase):
    """Só uma mensagem com documento confirma o anexo: a legenda pode repetir o texto de uma apresentação antiga."""
    TRECHOS = ["Curriculo_Filip", "Olá! Tenho interesse na v"]

    def _situacao(self, mensagem):
        monitor = wpp.MonitorWhatsApp("", None, fila_envios=queue.Queue())
        monitor.driver = mock.MagicMock()
        monitor.driver.execute_script.return_value = [mensagem]
        return monitor._confirmar_envio([], self.TRECHOS, 0, arquivo=self.TRECHOS[0])[0]

    def test_mensagem_so_de_texto_nao_conta(self):
        self.assertEqual(self._situacao({"id": "A", "texto": "Olá! Tenho interesse na vaga de Vendedor", "titulos": [],
                                         "icones": ["tail-out"], "rotulos": ["Entregue", "Você:"]}), "ausente")

    def test_documento_conta_pelo_icone_ou_pelo_nome(self):
        self.assertEqual(self._situacao({"id": "B", "texto": "Olá! Tenho interesse na vaga de Vendedor", "titulos": [],
                                         "icones": ["document-PDF-icon"], "rotulos": ["Enviada", "Você:"]}), "enviada")
        self.assertEqual(self._situacao({"id": "C", "texto": "Curriculo_Filipe_Santos_Araujo.pdf", "titulos": [],
                                         "icones": [], "rotulos": ["Entregue"]}), "enviada")
