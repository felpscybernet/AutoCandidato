"""Respostas dos recrutadores pelo WhatsApp: entram no funil (com a entrevista sugerida) e a conversa continua não lida."""
import queue
import shutil
import tempfile
import threading
import time
import tkinter
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO, PAGINA_FALSA

import json

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp


def _horas_atras(horas):
    return (datetime.now() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")


class TestContaComercial(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue())

    def tearDown(self):
        self.ambiente.encerrar()

    def test_conversa_que_nao_abre_sai_da_lista_depois_de_tres_tentativas(self):
        for _ in range(wpp.MAX_TENTATIVAS_DE_ABRIR - 1):
            self.monitor._contar_falha_ao_abrir("previa:1", "Fulano")
            self.assertFalse(self.monitor.ja_processada("previa:1"))
        self.monitor._contar_falha_ao_abrir("previa:1", "Fulano")
        self.assertTrue(self.monitor.ja_processada("previa:1"))

    def test_rotulo_do_cabecalho_nao_e_o_nome_do_contato(self):
        self.monitor.driver = mock.Mock()
        self.monitor.driver.execute_script.return_value = "Conta comercial"
        self.assertEqual(self.monitor._titulo_da_conversa(), "")
        self.monitor.driver.execute_script.return_value = "Maria RH"
        self.assertEqual(self.monitor._titulo_da_conversa(), "Maria RH")


class TestConversaLidaCedoDemais(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_a_migracao_esquece_so_as_conversas_da_versao_com_defeito(self):
        with cand_db._conexao(escrita=True) as con:
            con.execute("PRAGMA user_version = 7")
            con.executemany("INSERT INTO mensagens_whatsapp VALUES (?, ?)", [("previa:6100004166:e88ad", "2026-10-31 18:57:50"), ("previa:6100000611:11dba", "2026-10-30 14:15:03"),
                                                                             ("resposta:3EB0A", "2026-10-31 19:00:00")])
        cand_db._migrar()
        self.assertFalse(cand_db.mensagem_whatsapp_processada("previa:6100004166:e88ad"))
        self.assertTrue(cand_db.mensagem_whatsapp_processada("previa:6100000611:11dba"))
        self.assertTrue(cand_db.mensagem_whatsapp_processada("resposta:3EB0A"))


class TestRegistroDaResposta(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.id = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", empresa="Loja Boa",
                                                data=_horas_atras(4), followup_desativado=True)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_mesmo_numero_com_e_sem_o_nono_digito(self):
        self.assertTrue(wpp.mesmo_numero("61900004837", "61900004837"))
        self.assertTrue(wpp.mesmo_numero("61900004837", "6100004837"))
        self.assertFalse(wpp.mesmo_numero("61900004837", "11900004837"))  # Outro DDD
        self.assertFalse(wpp.mesmo_numero("61900004837", None))

    def test_convite_vira_entrevista_a_confirmar(self):
        recebida = datetime.now() - timedelta(minutes=30)
        candidatura = cand_db.obter(self.id)
        novidade = vagas.registrar_resposta_do_recrutador(candidatura, "Pode vir fazer uma entrevista amanhã às 14h?",
                                                          recebida, "whatsapp:3EB0R2")
        self.assertEqual((novidade["status"], novidade["canal"]), (cand_db.ENTREVISTA, "WhatsApp"))
        self.assertEqual(novidade["entrevista"]["data_hora"].hour, 14)
        self.assertEqual(cand_db.obter(self.id)["status"], cand_db.ENTREVISTA)
        resposta = next(e for e in cand_db.eventos(self.id) if e["tipo"] == "resposta")
        self.assertIn("(61) 90000-4837: pelo WhatsApp", resposta["descricao"])
        self.assertTrue(any("detectado no WhatsApp" in e["descricao"] for e in cand_db.eventos(self.id)))
        self.assertIsNone(vagas.registrar_resposta_do_recrutador(candidatura, "repetida", recebida, "whatsapp:3EB0R2"))

    def test_audio_ou_foto_conta_como_resposta(self):
        novidade = vagas.registrar_resposta_do_recrutador(cand_db.obter(self.id), "", None, "whatsapp:3EB0AUDIO")
        self.assertEqual(novidade["status"], cand_db.RESPONDEU)
        self.assertIn("veja no celular", novidade["resumo"])

    def test_aviso_na_tela_mostra_que_veio_pelo_whatsapp(self):
        root = tkinter.Tk()
        root.withdraw()
        try:
            cand_gui._refs["root"] = root
            novidade = vagas.registrar_resposta_do_recrutador(cand_db.obter(self.id), "Infelizmente a vaga foi preenchida.",
                                                              None, "whatsapp:3EB0R9")
            with mock.patch.object(cand_gui.tema, "mostrar_toast") as toast:
                cand_gui.avisar_respostas([novidade])
            titulo, texto = toast.call_args.args[1:3]
            self.assertEqual(titulo, "📬 Retorno recebido")
            self.assertIn("Loja Boa (pelo WhatsApp): Recusado", texto)
        finally:
            cand_gui._refs.pop("root", None)
            root.destroy()


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestMonitorDeRespostas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="wpp_teste_")

    def tearDown(self):
        self.ambiente.encerrar()
        shutil.rmtree(self.perfil, ignore_errors=True)

    def _rodar_monitor(self, quantas, parametros="respostas=sim"):
        """Roda o monitor na página falsa até chegarem `quantas` respostas. Retorna (novidades, conversas abertas, marcadas, status)."""
        novidades, status, parar, drivers = [], [], threading.Event(), []
        wpp._refs["ao_resposta"] = novidades.append

        def criar():
            driver = wpp.criar_driver(self.perfil, headless=True)
            drivers.append(driver)
            driver.quit = lambda: None  # O teste lê a página depois que o monitor para
            return driver
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, parar, criar_driver=criar, intervalo=0.5,
                                      url=PAGINA_FALSA.as_uri() + "?" + parametros, ao_mudar_status=status.append,
                                      fila_envios=queue.Queue(), ao_responder=wpp._ao_receber_resposta, intervalo_respostas=0)
        thread = threading.Thread(target=monitor.executar, daemon=True)
        thread.start()
        limite = time.time() + 120
        while time.time() < limite and len(novidades) < quantas:
            time.sleep(0.3)
        time.sleep(4)  # Mais alguns ciclos: nada pode ser registrado duas vezes nem aberto à toa
        parar.set()
        thread.join(30)
        driver, = drivers
        try:
            abertas = driver.execute_script("return window.abertas")
            marcadas = driver.execute_script("return window.marcadasComoNaoLidas")
        finally:
            type(driver).quit(driver)
        return novidades, abertas, marcadas, status

    def test_le_so_as_conversas_dos_recrutadores_e_deixa_nao_lida(self):
        vendedora = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", data=_horas_atras(4),
                                                  followup_desativado=True)
        repositor = cand_db.registrar_candidatura("whatsapp:61988887777", vaga="Repositor", data=_horas_atras(6),
                                                  followup_desativado=True)
        novidades, abertas, marcadas, status = self._rodar_monitor(2)
        self.assertEqual(sorted(n["candidatura"]["vaga"] for n in novidades), ["Repositor", "Vendedora"])
        self.assertEqual(cand_db.obter(vendedora)["status"], cand_db.ENTREVISTA)
        self.assertEqual(cand_db.obter(repositor)["status"], cand_db.RECUSADO)  # Lida antes no celular: vista pela lista
        entrevista, = cand_db.entrevistas_da_candidatura(vendedora)
        self.assertEqual((entrevista["status"], entrevista["data_hora"][-5:]), (cand_db.ENTREVISTA_A_CONFIRMAR, "14:00"))
        self.assertNotIn("+55 61 3333-4444", abertas)  # Quem não recebeu currículo nunca é aberto
        self.assertNotIn("RH Mercado Bom", abertas)
        self.assertEqual(abertas.count("+55 61 90000-4837"), 1)
        self.assertEqual(marcadas, ["+55 61 90000-4837"])  # Estava não lida: continua não lida no celular
        self.assertTrue(any("monitorando a conversa 'Rainha'" in s for s in status[1:]), status)

    def test_conta_comercial_abre_uma_vez_e_a_resposta_entra_no_funil(self):
        """Em 31/10/2026: numa conta comercial o app lia o rótulo 'Conta comercial' como nome da conversa, achava que a conversa não tinha
        aberto e tentava de novo a cada 30 segundos, sem nunca registrar a resposta."""
        vendedora = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", data=_horas_atras(4), followup_desativado=True)
        novidades, abertas, _, status = self._rodar_monitor(1, "respostas=sim&comercial=sim")
        self.assertEqual([n["candidatura"]["vaga"] for n in novidades], ["Vendedora"])
        self.assertEqual(cand_db.obter(vendedora)["status"], cand_db.ENTREVISTA)
        self.assertEqual(abertas.count("+55 61 90000-4837"), 1)
        self.assertLessEqual(sum("monitorando a conversa" in s for s in status), 3)

    def test_mensagens_que_demoram_a_carregar_nao_perdem_a_resposta(self):
        """Em 31/10/2026, logo depois de abrir o WhatsApp: o cabeçalho trocou na hora, as mensagens ainda não tinham chegado, o app não viu
        nenhuma e marcou a conversa como lida. A resposta nunca entrou no funil."""
        vendedora = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", data=_horas_atras(4), followup_desativado=True)
        novidades, abertas, _, _ = self._rodar_monitor(1, "respostas=sim&comercial=sim&abertura=2500")
        self.assertEqual([n["candidatura"]["vaga"] for n in novidades], ["Vendedora"])
        self.assertEqual(cand_db.obter(vendedora)["status"], cand_db.ENTREVISTA)
        self.assertEqual(abertas.count("+55 61 90000-4837"), 1)

    def test_mensagem_automatica_sem_data_entra_pela_previa_da_lista(self):
        cascol = cand_db.registrar_candidatura("whatsapp:61900004166", vaga="Jovem Aprendiz", empresa="Cascol", data=_horas_atras(9), followup_desativado=True)
        novidades, abertas, _, _ = self._rodar_monitor(1, "respostas=sim&comercial=sim&automatica=sim")
        self.assertEqual([n["candidatura"]["vaga"] for n in novidades], ["Jovem Aprendiz"])
        self.assertEqual(cand_db.obter(cascol)["status"], cand_db.RESPONDEU)
        self.assertEqual(abertas.count("+55 61 90000-4166"), 1)

    def test_recrutador_salvo_nos_contatos_e_reconhecido_pelo_nome(self):
        salvo = cand_db.registrar_candidatura("whatsapp:61977776666", vaga="Caixa", data=_horas_atras(4), followup_desativado=True)
        cand_db.atualizar(salvo, contato_whatsapp="RH Mercado Bom")
        novidades, abertas, _, _ = self._rodar_monitor(1)
        self.assertEqual([n["candidatura"]["vaga"] for n in novidades], ["Caixa"])
        self.assertEqual(cand_db.obter(salvo)["status"], cand_db.RESPONDEU)
        self.assertEqual(abertas.count("RH Mercado Bom"), 1)

    def test_previa_com_a_marca_invisivel_nao_esconde_o_recrutador(self):
        """Em 04/11/2026 a 4.5.0 não leu nenhum recrutador: a prévia de toda mensagem na lista vem entre U+202A e U+202C, e ela achava
        que a marca era de mensagem sua."""
        vendedora = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", data=_horas_atras(4), followup_desativado=True)
        repositor = cand_db.registrar_candidatura("whatsapp:61988887777", vaga="Repositor", data=_horas_atras(6), followup_desativado=True)
        novidades, abertas, _, _ = self._rodar_monitor(2, "respostas=sim&previa_marcada=sim")
        self.assertEqual(sorted(n["candidatura"]["vaga"] for n in novidades), ["Repositor", "Vendedora"])
        self.assertEqual(cand_db.obter(vendedora)["status"], cand_db.ENTREVISTA)
        self.assertEqual(cand_db.obter(repositor)["status"], cand_db.RECUSADO)
        self.assertEqual(abertas.count("+55 61 90000-4837"), 1)

    def test_legenda_do_curriculo_sem_tiques_nao_e_resposta(self):
        """Em 03/11/2026 a legenda do currículo chegou sem nenhum sinal de 'enviada por mim' e virou 'resposta do recrutador' em 9
        conversas. Agora o app reconhece pelo texto que ele mesmo mandou, e aprende o seu nome do WhatsApp com ela."""
        legenda = "Olá! Tenho interesse na vaga de {} que vocês divulgaram. Segue meu currículo em anexo. Fico à disposição para uma entrevista."
        caixa = cand_db.registrar_candidatura("whatsapp:61977771111", vaga="Caixa", data=_horas_atras(4), followup_desativado=True)
        repositor = cand_db.registrar_candidatura("whatsapp:61966662222", vaga="Repositor", data=_horas_atras(4), followup_desativado=True)
        cand_db.registrar_envio(caixa, "WhatsApp", "whatsapp:61977771111", mensagem=legenda.format("Caixa"))
        cand_db.registrar_envio(repositor, "WhatsApp", "whatsapp:61966662222", mensagem=legenda.format("Repositor"))
        novidades, abertas, _, _ = self._rodar_monitor(1, "propria=sim&previa_marcada=sim")
        novidade, = novidades
        self.assertEqual(novidade["candidatura"]["vaga"], "Repositor")
        self.assertIn("Recebemos sim", novidade["resumo"])  # Só a mensagem do recrutador: nem a legenda nem a pergunta que você fez no celular
        self.assertNotIn("Tenho interesse", novidade["resumo"])
        self.assertNotIn("Vocês receberam", novidade["resumo"])
        self.assertEqual(cand_db.obter(caixa)["status"], cand_db.ENVIADO)
        self.assertNotIn("+55 61 97777-1111", abertas)  # A prévia da lista já é o texto que o app mandou: nem abre
        self.assertEqual(abertas.count("+55 61 96666-2222"), 1)
        self.assertIn("lipe", json.loads(cand_db.meta_obter(wpp.CHAVE_MEUS_NOMES)))


if __name__ == "__main__":
    unittest.main()
