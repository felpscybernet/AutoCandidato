"""4.21.1: o que o uso real de 10/11/2026 mostrou.
- um áudio de 2 segundos da Rainha chegou como a mensagem '0:02' (sem nenhum sinal do player): agora a bolha sem texto de verdade que só
  tem a duração é áudio, e um '10:30' escrito continua sendo texto;
- o Windows tentou reiniciar e desistiu, com o app já fechado no caminho: o guardião espera o desligamento e, se ele não acontece, reabre;
- o site que recusa o app espera as 24 horas mesmo depois de reabrir o app."""
import queue
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from apoio import AmbienteDeTeste
from test_leitor_de_links import _Resposta

import modules.bandeja as bandeja
import modules.candidaturas as cand_db
import modules.guardiao as guardiao
import modules.leitor_de_links as leitor
import modules.whatsapp_automation as wpp

PAGINA_FALSA = Path(__file__).parent / "fixtures" / "whatsapp_falso.html"
AGORA = 1_000_000.0


class TestAudioQueSoMostraADuracao(unittest.TestCase):
    """O monitor de verdade (Chrome invisível) na imitação do WhatsApp Web, com a bolha do áudio como a de 10/11."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.perfil = tempfile.mkdtemp(prefix="wpp_duracao_")
        self.addCleanup(shutil.rmtree, self.perfil, True)
        self.avisos = []
        aviso = mock.patch.object(bandeja, "avisar", side_effect=lambda titulo, texto: self.avisos.append((titulo, texto)) or True)
        aviso.start()
        self.addCleanup(aviso.stop)
        wpp._aviso_de_audio["em"] = None
        self.addCleanup(wpp._aviso_de_audio.update, em=None)

    def test_vira_aviso_de_audio_e_o_10_30_escrito_continua_texto(self):
        recebidas, parar = [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + "?audio_rainha=duracao", horas_retroativas=48, intervalo=0.5,
                                      fila_envios=queue.Queue())
        thread = threading.Thread(target=monitor.executar, daemon=True)
        with mock.patch.object(wpp, "print_log") as log:
            thread.start()
            limite = time.time() + 120
            while time.time() < limite and not (self.avisos and any(m.id.endswith("HORA") for m in recebidas)):
                time.sleep(0.3)
            time.sleep(1.5)
            parar.set()
            thread.join(30)
        self.assertEqual([m.id for m in recebidas if m.id.endswith("AUDR")], [])  # O '0:02' não vai para a leitura das vagas
        hora, = [m for m in recebidas if m.id.endswith("HORA")]
        self.assertEqual(hora.texto, "10:30")  # Escrito: span.selectable-text, continua texto
        (titulo, texto), = [a for a in self.avisos if a[0].startswith("🎤")]
        self.assertIn("0:02", texto)
        registrado = " ".join(str(c.args[0]) for c in log.call_args_list)
        self.assertIn("mandou um áudio de 0:02", registrado)
        self.assertIn("texto selecionável não", registrado)  # O diagnóstico conta como a bolha é feita
        self.assertNotIn("): 0:02", registrado)  # O '0:02' não virou 'Nova mensagem de Rainha (...): 0:02', como em 10/11

    def test_regra_da_bolha(self):
        self.assertTrue(wpp._so_audio({"audio": True, "so_duracao": True, "texto": "0:02"}))
        self.assertFalse(wpp._so_audio({"audio": False, "texto": "10:30"}))


class TestGuardiaoQuandoOWindowsDesisteDeDesligar(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="guardiao_desliga_")
        self.addCleanup(shutil.rmtree, self.pasta, True)

    def _guardar(self, desligando, codigos=(0, 0)):
        codigos, abertos, relogio = list(codigos), [], [AGORA]

        def esperar(pid):
            relogio[0] += 60
            return codigos.pop(0)

        def abrir_app(comando, pasta):
            abertos.append(comando)
            return 900 + len(abertos)
        reabriu = guardiao.guardar(100, self.pasta, comando=["app-falso"], espera=0, esperar=esperar, abrir_app=abrir_app, desligando=desligando,
                                   aberto=lambda _p: False, dormir=lambda _s: None, relogio=lambda: relogio[0])
        return reabriu, abertos

    def test_desistiu_de_desligar_abre_o_app_de_novo(self):
        respostas = iter([True, True, False])  # Desligando na hora em que o app fechou; 10 segundos depois o Windows desistiu
        reabriu, abertos = self._guardar(lambda: next(respostas, False))  # O app tinha saído com 0 no desligamento: conta mesmo assim
        self.assertEqual((reabriu, abertos), (1, [["app-falso"]]))
        log = open(f"{self.pasta}/autocandidato.log", encoding="utf-8").read()
        self.assertIn("desistiu de desligar", log)

    def test_desligou_de_verdade_nao_abre(self):
        reabriu, abertos = self._guardar(lambda: True)
        self.assertEqual((reabriu, abertos), (0, []))

    def test_voce_fechou_antes_do_desligamento_nao_abre(self):
        respostas = iter([True, False])

        def esperar_e_anotar(pid):
            guardiao.marcar_saida_normal(self.pasta)  # Você clicou em Sair e depois desligou o PC
            return 0
        reabriu = guardiao.guardar(100, self.pasta, comando=["app-falso"], espera=0, esperar=esperar_e_anotar, abrir_app=mock.Mock(),
                                   desligando=lambda: next(respostas, False), aberto=lambda _p: False, dormir=lambda _s: None)
        self.assertEqual(reabriu, 0)

    def test_espera_o_desligamento_com_limite(self):
        dormidas = []
        self.assertFalse(guardiao.esperar_o_desligamento(lambda: True, dormidas.append, limite=20, passo=5))
        self.assertEqual(sum(dormidas), 20)
        self.assertTrue(guardiao.esperar_o_desligamento(lambda: False, dormidas.append, limite=20, passo=5))


class TestRecusaDoSiteDepoisDeReabrir(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_a_recusa_vale_depois_de_reabrir_o_app(self):
        link = "https://www.vagas.com.br/vagas-em-brasilia"
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta("", status=403, url=link)), mock.patch.object(leitor, "print_log"):
            self.assertIsNone(leitor.baixar(link))
        leitor._RECUSAS.clear()  # O app fechou e abriu de novo: a memória começa vazia
        with mock.patch.object(leitor.requests, "get") as baixar:
            self.assertIsNone(leitor.baixar(link))
        baixar.assert_not_called()  # Ainda dentro das 24 horas: nem tenta
        self.assertTrue(cand_db.meta_obter(leitor.CHAVE_RECUSA + "www.vagas.com.br"))

    def test_o_site_que_volta_a_responder_sai_da_espera(self):
        link = "https://www.empregos.com.br/vagas"
        cand_db.meta_salvar(leitor.CHAVE_RECUSA + "www.empregos.com.br", (datetime.now() - timedelta(hours=30)).isoformat(timespec="seconds"))
        pagina = "<html><head><title>Vagas</title></head><body>" + "Vaga de repositor. " * 20 + "</body></html>"
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta(pagina, status=200, url=link)):
            self.assertIsNotNone(leitor.baixar(link))
        self.assertEqual(cand_db.meta_obter(leitor.CHAVE_RECUSA + "www.empregos.com.br"), "")
        self.assertFalse(leitor.site_recusando(link))

    def test_recusa_guardada_estragada_nao_quebra(self):
        cand_db.meta_salvar(leitor.CHAVE_RECUSA + "www.catho.com.br", "não é data")
        self.assertFalse(leitor.site_recusando("https://www.catho.com.br/vagas"))


if __name__ == "__main__":
    unittest.main()
