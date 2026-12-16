"""Leitura de todas as conversas: o app só abre a que tem cara de vaga, conversa comum não sai do computador nem vai para o
log, foto só de quem você escolheu, e a vaga de outras pessoas espera o seu clique até você ligar o envio sozinho."""
import queue
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
from test_whatsapp_monitor import CHROME_INSTALADO, PAGINA_FALSA

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

LINK = "https://www.linkedin.com/jobs/view/tecnico-de-seguranca-at-alfa-4012345678/?trk=share"
LINK_CANONICO = "https://www.linkedin.com/jobs/view/4012345678"
VAGA_POR_EMAIL = "Vaga de Auxiliar Administrativo. Currículo para rh@empresa.com.br"


class TestCaraDeVaga(unittest.TestCase):
    def test_o_que_faz_a_conversa_ser_aberta(self):
        for texto in ("Olha essa vaga de esporte NR1", "Contratando vendedor", LINK, "https://lnkd.in/dAbCdEfG",
                      "Vê aqui https://empresa.gupy.io/jobs/123", "Manda seu currículo pra mim"):
            self.assertTrue(vagas.tem_cara_de_vaga(texto), texto)

    def test_conversa_comum_nao_abre(self):
        for texto in ("Almoço domingo?", "Assinei o contrato do aluguel", "Que oportunidade boa de churrasco", "Foto", "",
                      "Vê esse vídeo https://www.youtube.com/watch?v=abc", "Me liga no 61 90000-4333"):
            self.assertFalse(vagas.tem_cara_de_vaga(texto), texto)

    def test_numero_dentro_de_um_link_nao_e_telefone(self):
        self.assertFalse(vagas.pode_ser_vaga("https://x.com/fulano/status/6198191674"))
        self.assertTrue(vagas.pode_ser_vaga("Me chama no 61 90000-4333"))


class TestVagasPorLink(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0)
        self.smtp = SmtpFalso()
        self.envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self.envio.start()

    def tearDown(self):
        self.envio.stop()
        self.ambiente.encerrar()

    def test_link_do_linkedin_sozinho_vira_tarefa(self):
        resultado, = vagas.processar_mensagem(LINK, origem="Josiel", de_outra_conversa=True)
        self.assertEqual(resultado["decisao"], vagas.INSCRICAO_LINK)
        self.assertEqual(resultado["link"], LINK_CANONICO)
        vaga = cand_db.obter_vaga_recebida(resultado["id"])
        self.assertEqual((vaga["origem"], vaga["link"]), ("Josiel", LINK_CANONICO))

    def test_o_titulo_vem_da_previa_do_link(self):
        resultado, = vagas.processar_mensagem(f"{LINK}\nTécnico de Segurança do Trabalho | LinkedIn\nwww.linkedin.com", origem="Josiel")
        self.assertEqual(resultado["cargo"], "Técnico de Segurança do Trabalho")

    def test_link_curto_tambem_vira_tarefa(self):
        resultado, = vagas.processar_mensagem("https://lnkd.in/dAbCdEfG", origem="Josiel")
        self.assertEqual((resultado["decisao"], resultado["link"]), (vagas.INSCRICAO_LINK, "https://lnkd.in/dAbCdEfG"))

    def test_o_mesmo_link_nao_entra_duas_vezes(self):
        vagas.processar_mensagem(LINK, origem="Josiel")
        self.assertEqual(vagas.processar_mensagem("Olha essa: https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=abc", origem="Carla"), [])
        self.assertEqual(len(cand_db.listar_vagas_recebidas()), 1)

    def test_com_ia_o_link_nao_se_perde_quando_ela_nao_ve_vaga(self):
        with mock.patch.object(vagas.ia, "ia_configurada", return_value=True), mock.patch.object(vagas, "analisar_com_ia", return_value=[]):
            resultado, = vagas.processar_mensagem(LINK, origem="Josiel")
        self.assertEqual(resultado["link"], LINK_CANONICO)

    def test_vaga_de_outra_conversa_espera_o_seu_clique(self):
        resultado, = vagas.processar_mensagem(VAGA_POR_EMAIL, origem="Grupo de Vagas", de_outra_conversa=True)
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertIn("Grupo de Vagas", resultado["motivo"])
        self.assertEqual(self.smtp.enviados, [])

    def test_com_a_chave_ligada_a_vaga_de_outra_conversa_vai_sozinha(self):
        config_mgr._current_config.update(whatsapp_automatico_outras_conversas=True)
        resultado, = vagas.processar_mensagem(VAGA_POR_EMAIL, origem="Grupo de Vagas", de_outra_conversa=True)
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)

    def test_a_conversa_principal_continua_automatica(self):
        resultado, = vagas.processar_mensagem(VAGA_POR_EMAIL, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestVarreduraComPaginaFalsa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="wpp_teste_")

    def tearDown(self):
        self.ambiente.encerrar()
        shutil.rmtree(self.perfil, ignore_errors=True)

    def _rodar(self, esperar_por, parametros="todas=sim", **config):
        config_mgr._current_config.update(config)
        recebidas, parar, drivers, situacoes = [], threading.Event(), [], []

        def criar():
            driver = wpp.criar_driver(self.perfil, headless=True)
            drivers.append(driver)
            driver.quit = lambda: None  # O teste lê a página depois que o monitor para
            return driver
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=criar, intervalo=0.5, fila_envios=queue.Queue(),
                                      url=f"{PAGINA_FALSA.as_uri()}?{parametros}", intervalo_varredura=0, ao_mudar_status=situacoes.append)
        with mock.patch.object(wpp, "print_log") as log:
            thread = threading.Thread(target=monitor.executar, daemon=True)
            thread.start()
            limite = time.time() + 90
            while time.time() < limite and not (any(s.startswith("monitorando a conversa") for s in situacoes)
                                                and esperar_por <= {m.conversa for m in recebidas if not m.principal}):
                time.sleep(0.3)  # Primeiro o Chrome abre e entra na conversa principal (com o PC ocupado, passava dos 5 s finais)
            time.sleep(5)  # Mais alguns ciclos: nada pode ser aberto de novo nem entregue duas vezes
            parar.set()
            thread.join(30)
        driver, = drivers
        try:
            abertas = driver.execute_script("return window.abertas")
            marcadas = driver.execute_script("return window.marcadasComoNaoLidas")
        finally:
            type(driver).quit(driver)
        return [m for m in recebidas if not m.principal], abertas, marcadas, " ".join(str(c.args) for c in log.call_args_list)

    def test_abre_so_o_que_tem_cara_de_vaga_e_deixa_nao_lida(self):
        recebidas, abertas, marcadas, log = self._rodar({"Josiel", "Grupo de Vagas"}, whatsapp_todas_as_conversas=True)
        self.assertEqual(sorted(m.conversa for m in recebidas), ["Grupo de Vagas", "Josiel", "Lucas"])
        self.assertEqual(sorted(n for n in abertas if n != "Rainha"), ["Grupo de Vagas", "Josiel", "Lucas"])  # Uma vez cada
        self.assertEqual(sorted(marcadas), ["Grupo de Vagas", "Josiel"])
        josiel = next(m for m in recebidas if m.conversa == "Josiel")
        self.assertIn("Técnico de Segurança do Trabalho | LinkedIn", josiel.texto)
        self.assertNotIn("14:", josiel.texto)
        grupo = next(m for m in recebidas if m.conversa == "Grupo de Vagas")
        self.assertEqual((grupo.texto, grupo.remetente), (VAGA_POR_EMAIL, "Carla"))  # "Bom dia, pessoal!" ficou de fora
        for particular in ("Almoço", "Bom dia, pessoal", "FOTO"):
            self.assertNotIn(particular, log)

    def test_foto_so_da_conversa_escolhida(self):
        recebidas, abertas, _, _ = self._rodar({"Prima"}, whatsapp_todas_as_conversas=True, whatsapp_conversas_com_foto="Prima, Outra")
        foto = next(m for m in recebidas if m.conversa == "Prima")
        self.assertTrue(foto.imagem_b64)
        self.assertEqual(abertas.count("Prima"), 1)

    def test_desligado_nao_abre_nenhuma_outra_conversa(self):
        recebidas, abertas, _, _ = self._rodar(set(), whatsapp_todas_as_conversas=False)
        self.assertEqual(recebidas, [])
        self.assertEqual(set(abertas), {"Rainha"})


if __name__ == "__main__":
    unittest.main()
