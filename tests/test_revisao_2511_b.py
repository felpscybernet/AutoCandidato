"""Revisão de 25/11/2026, parte 2 (4.24.5): foto de vaga que a IA não leu, WhatsApp parado depois da queda da internet e conversa de
recrutador lida como vaga.

Em 10/11 e três vezes em 24/11/2026 a IA estava sobrecarregada quando chegou a foto de um anúncio da Rainha: a mensagem foi dada como 'sem
vaga' e o anúncio se perdeu. Em 24/11 às 16:19 a internet caiu logo depois que o app abriu: o WhatsApp Web não carregou, o app achou que era o
login e o WhatsApp ficou parado até o dia seguinte. Em 25/11 a mensagem da recrutadora (de um número novo, ligada à vaga) virou a vaga 'Sem
contato' 'TI e Manutenção de Computadores'."""
import base64
import json
import queue
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO, PAGINA_FALSA
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.vagas_whatsapp as vagas
import modules.vinculo_recrutador as vinculo
import modules.whatsapp_automation as wpp

FOTO = base64.b64encode(b"foto do anuncio da vaga").decode("ascii")
SOBRECARGA = "Nenhum modelo do Gemini respondeu agora: os servidores do Google parecem sobrecarregados."
LEITURA = {"vagas": [{"cargo": "Auxiliar de Estoque", "empresa": "Loja Exemplo", "local": "", "email": "rh@lojaexemplo.com.br", "whatsapp": "",
                      "assunto_pedido": "", "texto": "Auxiliar de Estoque. Currículo para rh@lojaexemplo.com.br"}]}


class TestFotoQueAIANaoLeu(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config["whatsapp_modo"] = vagas.MODO_CONFIRMAR
        self.avisos = []
        for p in (mock.patch.object(vagas.ia, "ia_configurada", return_value=True), mock.patch.object(vagas, "_compatibilidade", return_value=80),
                  mock.patch.object(vagas.notificacoes, "notificar", side_effect=lambda titulo, texto, **_: self.avisos.append((titulo, texto)))):
            p.start()
            self.addCleanup(p.stop)

    def _guardadas(self):
        return cand_db.meta_com_prefixo(vagas.PREFIXO_RELER)

    def test_a_foto_fica_guardada_e_e_lida_quando_a_ia_volta(self):
        with mock.patch.object(vagas.ia, "gerar_json", side_effect=vagas.ia.IAErro(SOBRECARGA)):
            self.assertEqual(vagas.processar_mensagem("", origem="Rainha", message_id="album-1", data_mensagem="2026-11-24 08:19:00", imagem_b64=FOTO), [])
        (_, valor), = self._guardadas()
        self.assertEqual((json.loads(valor)["tentativas"], json.loads(valor)["origem"]), (1, "Rainha"))
        with mock.patch.object(vagas.ia, "gerar_json", return_value=LEITURA):
            self.assertEqual(vagas.reler_fotos_guardadas(), 1)
        self.assertEqual(self._guardadas(), [])
        vaga, = [v for v in cand_db.listar_vagas_recebidas(limite=10) if v["message_id"] == "album-1"]
        self.assertEqual((vaga["cargo"], vaga["email"], vaga["data_mensagem"]), ("Auxiliar de Estoque", "rh@lojaexemplo.com.br", "2026-11-24 08:19:00"))

    def test_a_ia_fora_por_horas_sai_da_fila_com_aviso(self):
        with mock.patch.object(vagas.ia, "gerar_json", side_effect=vagas.ia.IAErro(SOBRECARGA)):
            vagas.processar_mensagem("", origem="Rainha", message_id="album-2", imagem_b64=FOTO)
            for _ in range(vagas.TENTATIVAS_PARA_RELER - 1):
                vagas.reler_fotos_guardadas()
            self.assertEqual(len(self._guardadas()), 1)  # Ainda tentando
            self.assertEqual(self.avisos, [])
            vagas.reler_fotos_guardadas()
        self.assertEqual(self._guardadas(), [])
        self.assertEqual(self.avisos[-1][0], "🖼 Foto de vaga sem leitura")

    def test_foto_sem_vaga_sai_da_fila_sem_aviso(self):
        with mock.patch.object(vagas.ia, "gerar_json", side_effect=vagas.ia.IAErro(SOBRECARGA)):
            vagas.processar_mensagem("", origem="Rainha", message_id="album-3", imagem_b64=FOTO)
        with mock.patch.object(vagas.ia, "gerar_json", return_value={"vagas": []}):
            self.assertEqual(vagas.reler_fotos_guardadas(), 0)
        self.assertEqual((self._guardadas(), self.avisos), ([], []))

    def test_colada_por_voce_nao_fica_guardada(self):
        with mock.patch.object(vagas.ia, "gerar_json", side_effect=vagas.ia.IAErro(SOBRECARGA)):
            self.assertEqual(vagas.processar_mensagem("", origem="Texto colado", imagem_b64=FOTO), [])
        self.assertEqual(self._guardadas(), [])

    def test_texto_sem_foto_continua_com_a_leitura_local(self):
        with mock.patch.object(vagas.ia, "gerar_json", side_effect=vagas.ia.IAErro(SOBRECARGA)):
            achadas, fonte = vagas.analisar_mensagem("Vaga de Auxiliar Administrativo. Currículo para rh@empresa.com.br")
        self.assertEqual(fonte, "local")
        self.assertTrue(achadas)


class TestWhatsAppQueNaoCarregou(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue())
        self.monitor.driver = mock.Mock()
        for p in (mock.patch.object(wpp, "TEMPO_MAX_LOGIN_SEG", 0.05), mock.patch.object(self.monitor.parar, "wait")):
            p.start()
            self.addCleanup(p.stop)

    def test_sem_qr_code_nao_e_login_e_tenta_de_novo_depois(self):
        self.monitor.driver.find_elements.return_value = []
        self.assertFalse(self.monitor._aguardar_login())
        self.assertIn("não carregou", self.monitor.desistiu_de_abrir)

    def test_com_qr_code_e_login_de_verdade(self):
        self.monitor.driver.find_elements.side_effect = lambda por, seletor: [object()] if seletor == "canvas" else []
        self.assertFalse(self.monitor._aguardar_login())
        self.assertEqual(self.monitor.desistiu_de_abrir, "")


class TestConversaDeRecrutadorNaoViraVaga(unittest.TestCase):
    PREVIA = "Vaga de Técnico de TI. Envie seu currículo para rh@empresa.com.br"

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config["whatsapp_todas_as_conversas"] = True
        cid = cand_db.registrar_candidatura("rh.grupo@gmail.com", vaga="Recepção", empresa="Grupo Exemplo")
        cand_db.contato_salvar(cid, "whatsapp", "61900001111", "o recrutador escreveu")
        self.monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue())
        self.monitor.driver = mock.Mock()
        self.monitor._limpar_busca = lambda: None
        self.monitor._proxima_varredura = 0

    def _abertas(self, titulo):
        self.monitor.driver.execute_script.return_value = [{"titulo": titulo, "ultima": self.PREVIA, "ultima_minha": False, "nao_lidas": 1}]
        with mock.patch.object(self.monitor, "_ler_outra_conversa", return_value=True) as ler:
            self.monitor.verificar_outras_conversas()
        return ler.call_count

    def test_recrutador_ligado_fica_so_com_as_respostas(self):
        self.assertEqual(self._abertas("+55 61 90000-1111"), 0)

    def test_outro_numero_com_vaga_continua_sendo_lido(self):
        self.assertEqual(self._abertas("+55 61 90000-2222"), 1)

    def test_voce_nos_encaminhou_um_curriculo_e_recrutador(self):
        self.assertTrue(vinculo.fala_com_voce("Oi bom dia tudo bem? Você nos encaminhou um curriculo, e temos uma vaga temporária", {"Maria"}))


class TestVagaPeloWhatsAppNaLista(unittest.TestCase):
    """No modo assistido, a vaga 'Pelo WhatsApp' esperava o seu clique sem aparecer em O que fazer hoje (25/11/2026: três esperando)."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_pelo_whatsapp_e_limite_do_dia_aparecem_para_conferir(self):
        import modules.proximas_acoes as proximas_acoes
        pelo = cand_db.registrar_vaga_recebida(cargo="Assessor de Marketing", whatsapp="61900004333", decisao=vagas.VIA_WHATSAPP,
                                               motivo="O anúncio pede o currículo pelo WhatsApp (61) 90000-4333.")
        limite = cand_db.registrar_vaga_recebida(cargo="Auxiliar Administrativo", email="rh@empresa.com.br", decisao=vagas.LIMITE)
        acoes = {a["vaga_id"]: a["tipo"] for a in proximas_acoes.listar() if a["vaga_id"]}
        self.assertEqual((acoes.get(pelo), acoes.get(limite)), (proximas_acoes.CONFERIR, proximas_acoes.CONFERIR))

    def test_enviar_agora_da_janela_usa_a_vaga_aberta(self):
        import modules.whatsapp_gui as whatsapp_gui
        config_mgr._current_config["whatsapp_modo_assistido"] = True
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Assessor de Marketing", whatsapp="61900004333", decisao=vagas.VIA_WHATSAPP)
        with mock.patch.object(whatsapp_gui, "abrir_whatsapp_da_vaga") as abrir, mock.patch.object(whatsapp_gui, "_selecionada",
                                                                                                     side_effect=AssertionError("usou a tabela")):
            whatsapp_gui.enviar_agora(cand_db.obter_vaga_recebida(vaga_id))
        self.assertEqual(abrir.call_args.args[0]["id"], vaga_id)


@unittest.skipUnless(CHROME_INSTALADO, "Chrome não instalado")
class TestJanelaDoWhatsAppComNome(unittest.TestCase):
    """A janela do WhatsApp do app era fechada à mão como um Chrome qualquer (20/11/2026: 6 horas sem ler as vagas da Rainha)."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.perfil = tempfile.mkdtemp(prefix="wpp_teste_")  # Nunca usa o perfil real do WhatsApp
        self.addCleanup(shutil.rmtree, self.perfil, True)

    def test_o_titulo_da_janela_diz_que_ela_e_do_app(self):
        parar = threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, parar, intervalo=0.5, url=PAGINA_FALSA.as_uri(), fila_envios=queue.Queue(),
                                      criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True))
        thread = threading.Thread(target=monitor.executar, daemon=True)
        thread.start()
        titulo, limite = "", time.time() + 150  # Abrir o Chrome pode demorar quando o Selenium consulta a internet
        while time.time() < limite and not titulo.startswith(wpp.MARCA_DA_JANELA):
            time.sleep(0.5)
            try:
                titulo = monitor.driver.title if getattr(monitor, "driver", None) else ""
            except Exception:
                titulo = ""
        parar.set()
        thread.join(30)
        self.assertTrue(titulo.startswith(wpp.MARCA_DA_JANELA), titulo)


if __name__ == "__main__":
    unittest.main()
