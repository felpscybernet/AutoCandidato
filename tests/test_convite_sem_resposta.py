"""5.0.34: o convite de entrevista que ficou sem resposta. Em 11/12/2026 um hotel convidou pelo WhatsApp, de manhã, para uma entrevista às
14h do mesmo dia, com o app aberto. (1) A página do WhatsApp Web do app, aberta desde as 02h, parou de receber mensagens sem erro nenhum:
o convite só apareceu às 16:34, quando o WhatsApp do app foi reaberto. (2) Visto, o convite não foi ligado à candidatura 'Analista de
Compras e Estoque': ele dizia 'vaga Analista de estoque e compras' e se apresentava pelo 'Departamento Pessoal', cargo de outras
candidaturas, e o empate deixou a conversa como '🔎 Recrutador novo?'. (3) Ligado tarde, o robô mandaria sozinho 'vou confirmar e já
retorno' para uma entrevista que já tinha passado. Agora o app recarrega o WhatsApp Web de hora em hora, o cargo escrito depois de 'vaga'
desempata (em qualquer ordem) e o convite cujo horário já passou espera você. Nomes, empresas e números são inventados."""
import queue
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO, PAGINA_FALSA

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.robo_respostas as robo
import modules.vinculo_recrutador as vinculo
import modules.whatsapp_automation as wpp

NOMES = {"maria"}
CONVITE = ("Olá, bom dia! Tudo bem? Meu nome é Carla, sou responsável pelo Departamento Pessoal do Hotel Central Exemplo. Estamos entrando "
           "em contato para verificar sua disponibilidade para participar de uma entrevista referente à oportunidade de emprego vaga Analista "
           "de estoque e compras. Endereço: Quadra 1 Bloco A - Asa Norte, Brasília - DF. Você teria disponibilidade para comparecer no dia "
           "11/12, às 14h?")


# --- (1) A página parada ---
class PaginaFalsa:
    """O Chrome falso: guarda as cargas da página e mostra a lista de conversas (ou o QR Code)."""
    def __init__(self):
        self.cargas, self.online, self.tela = [], True, "#pane-side"

    def get(self, url):
        self.cargas.append(url)

    def execute_script(self, script, *args):
        return self.online if "onLine" in script else None

    def find_elements(self, por, seletor):
        return [object()] if seletor == self.tela else []


class TestRecarregaDeHoraEmHora(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue())
        self.monitor.driver = PaginaFalsa()
        self.monitor.abrir_conversa = mock.Mock(return_value=True)
        self.monitor._recarregar_em = time.monotonic() - 1  # A página já está aberta há uma hora

    def test_recarrega_e_volta_para_a_conversa(self):
        self.monitor._recarregar_se_antiga()
        self.assertEqual(self.monitor.driver.cargas, [self.monitor.url])
        self.monitor.abrir_conversa.assert_called_once()
        self.monitor._recarregar_se_antiga()  # A próxima só daqui a uma hora
        self.assertEqual(len(self.monitor.driver.cargas), 1)
        self.assertGreater(self.monitor._recarregar_em - time.monotonic(), wpp.RECARREGAR_A_CADA_SEG - 60)

    def test_antes_da_hora_nao_recarrega(self):
        self.monitor._recarregar_em = time.monotonic() + 60
        self.monitor._recarregar_se_antiga()
        self.assertEqual(self.monitor.driver.cargas, [])

    def test_envio_na_fila_vem_primeiro(self):
        self.monitor.fila_envios.put("envio")
        self.monitor._recarregar_se_antiga()
        self.assertEqual(self.monitor.driver.cargas, [])
        self.monitor.fila_envios.get()
        self.monitor._recarregar_se_antiga()  # Fila vazia: recarrega na hora
        self.assertEqual(len(self.monitor.driver.cargas), 1)

    def test_sem_internet_fica_a_pagina_de_agora(self):
        self.monitor.driver.online = False
        self.monitor._recarregar_se_antiga()
        self.assertEqual(self.monitor.driver.cargas, [])

    def test_o_qr_code_fica_com_o_verificar(self):
        self.monitor.driver.tela = "canvas"
        self.monitor._recarregar_se_antiga()
        self.assertEqual(len(self.monitor.driver.cargas), 1)
        self.monitor.abrir_conversa.assert_not_called()


@unittest.skipUnless(CHROME_INSTALADO, "Chrome não instalado")
class TestPaginaParadaComChrome(unittest.TestCase):
    """O monitor de verdade (Selenium + Chrome invisível) na imitação do WhatsApp Web: a mensagem que chegou com a página parada só
    aparece quando ela carrega de novo."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.perfil = tempfile.mkdtemp(prefix="wpp_teste_")  # Nunca usa o perfil real do WhatsApp
        self.addCleanup(shutil.rmtree, self.perfil, True)

    def test_a_mensagem_aparece_depois_de_recarregar(self):
        recebidas, status, parar, cargas = [], [], threading.Event(), []

        def criar():
            driver = wpp.criar_driver(self.perfil, headless=True)
            original = driver.get
            driver.get = lambda url: (cargas.append(url), original(url))[1]
            return driver

        ids = lambda: [m.id.split("_")[-1] for m in recebidas]
        with mock.patch.object(wpp, "RECARREGAR_A_CADA_SEG", 8):  # Depois das mensagens que a página falsa traz nos primeiros 7 s
            monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=criar, url=PAGINA_FALSA.as_uri() + "?cenario=parada",
                                          horas_retroativas=48, intervalo=0.5, ao_mudar_status=status.append)
            thread = threading.Thread(target=monitor.executar, daemon=True)
            thread.start()
            limite = time.time() + 90
            while time.time() < limite and "DEPOIS" not in ids():
                time.sleep(0.3)
            parar.set()
            thread.join(30)
        self.assertIn("DEPOIS", ids())
        self.assertEqual(len(ids()), len(set(ids())))  # Recarregar não entrega nada duas vezes
        self.assertGreaterEqual(len(cargas), 2)
        self.assertEqual(sum("monitorando a conversa 'Rainha'" in s for s in status), 1)  # Volta para a conversa sem repetir no log


# --- (2) O cargo fora de ordem ---
class TestConviteComOCargoForaDeOrdem(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        registrar = cand_db.registrar_candidatura
        self.certa = registrar("vagas.exemplo@gmail.com", vaga="Analista de Compras e Estoque", empresa="")
        registrar("rh@holding.example", vaga="Analista de Estoque", empresa="Holding Exemplo")
        registrar("whatsapp:61900001001", vaga="Departamento Pessoal", empresa="Condomínios Exemplo")
        registrar("whatsapp:61900001002", vaga="Analista de Departamento Pessoal", empresa="Assessoria Exemplo")
        registrar("whatsapp:61900001003", vaga="Estoque", empresa="Papelaria Exemplo")

    def test_o_convite_de_11_12(self):
        achado = vinculo.pontuar(CONVITE, cand_db.abertas(), NOMES, convite=True)
        self.assertEqual(achado["candidatura"]["id"], self.certa)
        self.assertIn("convida para a vaga Analista de Compras e Estoque", achado["motivo"])

    def test_a_conversa_fica_ligada_e_nao_vira_sugestao(self):
        candidatura, sugestao = vinculo.reconhecer_convite("WhatsApp", "+55 61 90000-2222", "61900002222", CONVITE, cand_db.abertas(), NOMES)
        self.assertEqual(candidatura["id"], self.certa)
        self.assertIsNone(sugestao)

    def test_a_sugestao_sem_vaga_e_ligada_na_proxima_leitura(self):  # A '🔎 Recrutador novo?' que a versão anterior deixou sem vaga
        cand_db.possivel_recrutador_salvar(canal="WhatsApp", contato="+55 61 90000-2222", numero="61900002222", previa=CONVITE,
                                           candidatura_id=None, pontos=0, motivo="convite de entrevista")
        ligadas = vinculo.reavaliar_pendentes(cand_db.abertas(), NOMES)
        self.assertEqual([c["id"] for _, c in ligadas], [self.certa])

    def test_o_cargo_de_quem_escreve_nao_ganha(self):
        cand_db.registrar_candidatura("whatsapp:61900001004", vaga="Assistente de Departamento Pessoal", empresa="")
        auxiliar = cand_db.registrar_candidatura("whatsapp:61900001005", vaga="Auxiliar Administrativo", empresa="")
        texto = ("Oi, Maria! Sou a Ana, Assistente de Departamento Pessoal da Loja Exemplo. Gostaria de convidar você para uma entrevista "
                 "para a vaga de Auxiliar Administrativo, amanhã às 10h.")
        self.assertEqual(vinculo.pontuar(texto, cand_db.abertas(), NOMES, convite=True)["candidatura"]["id"], auxiliar)

    def test_a_candidatura_de_outra_empresa_nao_e_escolhida(self):  # A empresa da candidatura é conhecida e o convite não a cita
        cand_db.registrar_candidatura("whatsapp:61900001006", vaga="Auxiliar Administrativo", empresa="Mercado Exemplo")
        texto = "Olá! Aqui é do RH da Farmácia Modelo. Você pode vir para uma entrevista para a vaga de Auxiliar Administrativo amanhã às 10h?"
        achado = vinculo.pontuar(texto, cand_db.abertas(), NOMES, convite=True)
        self.assertIsNone(achado and achado["candidatura"])

    def test_duas_candidaturas_do_mesmo_cargo_ficam_com_voce(self):
        cand_db.registrar_candidatura("whatsapp:61900001007", vaga="Analista de Compras e Estoque", empresa="")
        achado = vinculo.pontuar(CONVITE, cand_db.abertas(), NOMES, convite=True)
        self.assertIsNone(achado and achado["candidatura"])


# --- (3) O convite que já passou ---
class TestConviteQueJaPassou(unittest.TestCase):
    FATOS = "Maria Silva. Operadora de caixa no Mercado Bom por 2 anos. Ensino médio completo."
    RESPOSTA = "Olá! Muito obrigada pelo convite. Vou organizar a minha agenda e já retorno."

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.cfg = {**config_mgr.DEFAULT_CONFIG, "robo_responder_sozinho": True}

    def _decidir(self, quando, horas):
        mensagem = f"Gostaríamos de fazer uma entrevista com você. Pode comparecer no dia {quando:%d/%m}, às {quando:%H}h?"
        analise = {"quem_escreveu": "recrutador", "categoria": robo.ENTREVISTA, "resposta": self.RESPOSTA, "anexar_curriculo": False,
                   "precisa_de_voce": "", "resumo": "Convite de entrevista."}
        return robo.decidir(analise, robo.WHATSAPP, self.FATOS, self.cfg, 0, 0, idade=timedelta(hours=horas), mensagem=mensagem)

    def test_o_horario_que_ja_passou_espera_voce(self):
        # 14h de ontem, recebido 5 horas antes: com 'agora - 2 horas', a bateria das 2h da manhã de 12/12/2026 escreveu 'às 00h', que o app
        # não lê como horário de entrevista (só das 6h às 22h), e o teste falhou
        quando = (datetime.now() - timedelta(days=1)).replace(hour=14, minute=0, second=0, microsecond=0)
        situacao, motivo = self._decidir(quando, horas=(datetime.now() - quando).total_seconds() / 3600 + 5)
        self.assertEqual(situacao, robo.ESPERANDO)
        self.assertIn(f"{quando:%d/%m às %H:%M}", motivo)
        self.assertIn("já passou", motivo)

    def test_o_horario_que_ainda_vem_sai_sozinho(self):
        quando = (datetime.now() + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        self.assertEqual(self._decidir(quando, horas=1), (robo.ENVIANDO, ""))


if __name__ == "__main__":
    unittest.main()
