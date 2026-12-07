"""4.20.0: vaga mandada por áudio vira texto (pelo Telegram, por um arquivo no PC e pelo WhatsApp do app) e sempre espera você conferir
antes do envio. Nos testes a IA é falsa (nenhum áudio vai para o Gemini) e o WhatsApp é a página de imitação."""
import base64
import os
import queue
import shutil
import tempfile
import threading
import time
import tkinter
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
from test_telegram_bot import MEU_CHAT, TOKEN, BaseDoTelegram

import customtkinter as ctk

import modules.audio_vaga as audio_vaga
import modules.bandeja as bandeja
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.ia_cliente as ia
import modules.ia_processing as ia_proc
import modules.notificacoes as notificacoes
import modules.robo_respostas as robo
import modules.telegram_bot as telegram
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

PAGINA_FALSA = Path(__file__).parent / "fixtures" / "whatsapp_falso.html"
FALA = "Filho, tem vaga de repositor no Mercado Bom Preço, é para mandar o currículo para rh@mercadobompreco.test, tá?"
AUDIO = base64.b64encode(b"OggS\x00\x02audio-falso").decode("ascii")


class TestTranscricao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.pedidos = []

        def ia_falsa(parts, schema, **opcoes):
            self.pedidos.append((parts, opcoes, ia.provedor()))
            return {"transcricao": FALA, "clareza": "boa"}
        self._ia = mock.patch.object(ia, "gerar_json", side_effect=ia_falsa)
        self._ia.start()
        self.addCleanup(self._ia.stop)

    def test_vai_so_para_o_gemini_com_o_audio_e_conta_no_dia(self):
        transcricao = audio_vaga.transcrever(AUDIO, "audio/ogg; codecs=opus", segundos=35, origem="Rainha")
        self.assertEqual(transcricao, {"texto": FALA, "clareza": "boa"})
        (parts, opcoes, provedor), = self.pedidos
        self.assertEqual(provedor, ia.GEMINI)  # O Claude não ouve áudio: nunca cai no provedor pago
        self.assertEqual(parts[1]["inline_data"], {"mime_type": "audio/ogg", "data": AUDIO})
        self.assertTrue(opcoes["sem_reserva"])
        self.assertEqual(audio_vaga.usadas_hoje(), 1)

    def test_teto_do_dia_tamanho_e_duracao(self):
        cand_db.meta_salvar(audio_vaga._chave_do_dia(), audio_vaga.TRANSCRICOES_POR_DIA)
        with self.assertRaisesRegex(audio_vaga.AudioRecusado, "teto do dia"):
            audio_vaga.transcrever(AUDIO, "audio/ogg")
        self.assertEqual(self.pedidos, [])
        self.assertIsNone(audio_vaga.pode_transcrever(10, 30, dia=date(2030, 1, 1)))  # Outro dia: conta do zero
        self.assertIn("minutos", audio_vaga.pode_transcrever(10, audio_vaga.DURACAO_MAXIMA_SEG + 1, dia=date(2030, 1, 1)))
        self.assertIn("MB", audio_vaga.pode_transcrever(audio_vaga.TAMANHO_MAXIMO + 1, dia=date(2030, 1, 1)))

    def test_a_ia_que_nao_entendeu_nada_vira_motivo(self):
        with mock.patch.object(ia, "gerar_json", return_value={"transcricao": "  ", "clareza": "ruim"}):
            with self.assertRaisesRegex(audio_vaga.AudioRecusado, "não entendeu"):
                audio_vaga.transcrever(AUDIO, "audio/ogg")

    def test_arquivo_do_pc(self):
        pasta = tempfile.mkdtemp(prefix="audio_")
        self.addCleanup(shutil.rmtree, pasta, True)
        caminho = os.path.join(pasta, "vaga.opus")
        with open(caminho, "wb") as f:
            f.write(b"OggS\x00\x02audio-falso")
        self.assertEqual(audio_vaga.transcrever_arquivo(caminho)["texto"], FALA)
        self.assertEqual(self.pedidos[0][0][1]["inline_data"]["mime_type"], "audio/ogg")
        self.assertTrue(os.path.exists(caminho))  # O arquivo é seu: o app não apaga nem copia
        with self.assertRaises(audio_vaga.AudioRecusado):
            audio_vaga.transcrever_arquivo(os.path.join(pasta, "vaga.txt"))

    def test_duracao_e_texto_para_a_leitura(self):
        self.assertEqual((audio_vaga.duracao_em_segundos("▶ 1:23"), audio_vaga.duracao_em_segundos("")), (83, None))
        texto = audio_vaga.texto_para_vaga({"texto": FALA, "clareza": "ruim"}, "Rainha")
        self.assertTrue(texto.startswith(f"{audio_vaga.PREFIXO} de Rainha (fala difícil de entender):\n"))
        self.assertTrue(audio_vaga.veio_de_audio(texto))
        self.assertFalse(audio_vaga.veio_de_audio(FALA))


class TestVagaDeAudioEsperaVoce(unittest.TestCase):
    """No modo automático, a mesma vaga escrita sairia sozinha; vinda de áudio, ela espera você conferir o contato."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, nota_minima_operacional=0)
        self.smtp = SmtpFalso()
        envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        envio.start()
        self.addCleanup(envio.stop)

    def test_escrita_sai_e_de_audio_espera(self):
        escrita, = vagas.processar_mensagem(FALA, origem="Rainha", message_id="ESCRITA")
        self.assertEqual(escrita["decisao"], vagas.ENVIADA)
        texto = audio_vaga.texto_para_vaga({"texto": FALA.replace("Bom Preço", "Preço Certo").replace("mercadobompreco", "precocerto"), "clareza": "boa"}, "Rainha")
        falada, = vagas.processar_mensagem(texto, origem="Rainha", message_id="FALADA")
        self.assertEqual(falada["decisao"], vagas.AGUARDANDO)
        self.assertIn("áudio transcrito", falada["motivo"])
        self.assertEqual(len(self.smtp.enviados), 1)  # Só a escrita saiu


class TestAudioNoWhatsApp(unittest.TestCase):
    """O monitor de verdade (Chrome invisível) na imitação do WhatsApp Web: a Rainha manda a vaga por áudio."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.perfil = tempfile.mkdtemp(prefix="wpp_audio_")
        self.addCleanup(shutil.rmtree, self.perfil, True)
        self.avisos, self.emails = [], []
        for p in (mock.patch.object(bandeja, "avisar", side_effect=lambda titulo, texto: self.avisos.append((titulo, texto)) or True),
                  mock.patch.object(notificacoes, "notificar", side_effect=lambda titulo, texto, **_: self.emails.append(titulo))):
            p.start()
            self.addCleanup(p.stop)
        wpp._aviso_de_audio["em"] = None  # Cada teste começa sem aviso recente
        self.addCleanup(wpp._aviso_de_audio.update, em=None)

    def _rodar(self, parametro):
        recebidas, parar = [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + f"?audio_rainha={parametro}", horas_retroativas=48, intervalo=0.5,
                                      fila_envios=queue.Queue())
        thread = threading.Thread(target=monitor.executar, daemon=True)
        thread.start()
        limite = time.time() + 120
        while time.time() < limite and not any(m.id.endswith("AUDR") for m in recebidas) and not self.avisos:
            time.sleep(0.3)
        time.sleep(1.5)  # Mais alguns ciclos: nada pode chegar duas vezes
        parar.set()
        thread.join(30)
        return [m for m in recebidas if m.id.endswith("AUDR")]

    def test_sem_o_arquivo_na_pagina_chega_um_aviso_uma_vez(self):
        with mock.patch.object(wpp, "print_log") as log:
            audios = self._rodar("sim")
        self.assertEqual(audios, [])  # Nada foi para a leitura das vagas
        (titulo, texto), = [a for a in self.avisos if a[0].startswith("🎤")]
        self.assertEqual(titulo, "🎤 Áudio de Rainha")
        self.assertIn("0:35", texto)
        self.assertFalse([t for t in self.emails if t.startswith("🎤")])  # Nem e-mail nem Telegram: o celular já avisa de cada áudio
        registrado = " ".join(str(c.args[0]) for c in log.call_args_list)
        self.assertIn("mandou um áudio de 0:35", registrado)
        self.assertIn("diagnóstico do áudio", registrado)
        self.assertIn("papel slider", registrado)  # Como a bolha é feita (sem texto nem nomes), para ajustar ao WhatsApp de verdade

    def test_varios_audios_seguidos_dao_um_aviso_so(self):
        self.assertTrue(wpp.avisar_audio_sem_arquivo("Rainha", "0:10", datetime.now(), "A1"))
        self.assertFalse(wpp.avisar_audio_sem_arquivo("Rainha", "0:20", datetime.now(), "A2"))  # Menos de 30 minutos depois: só o log
        wpp._aviso_de_audio["em"] -= wpp.MINUTOS_ENTRE_AVISOS_DE_AUDIO * 60 + 1
        self.assertTrue(wpp.avisar_audio_sem_arquivo("Rainha", "0:30", datetime.now(), "A3"))
        self.assertEqual(len(self.avisos), 2)

    def test_com_o_arquivo_na_pagina_vai_para_a_transcricao(self):
        audios = self._rodar("arquivo")
        audio, = audios
        self.assertEqual(audio.texto, "")
        self.assertEqual(base64.b64decode(audio.audio_b64), bytes([79, 103, 103, 83, 0, 2, 0, 0]))
        self.assertEqual((audio.audio_mime, audio.audio_segundos), ("audio/ogg", 35))
        self.assertEqual([a for a in self.avisos if a[0].startswith("🎤")], [])

    def test_a_transcricao_segue_para_a_leitura_da_vaga(self):
        mensagem = wpp.Mensagem("false_x_AUDR", "", datetime.now(), "Rainha", "Rainha", audio_b64=AUDIO, audio_segundos=35)
        with mock.patch.object(audio_vaga, "transcrever", return_value={"texto": FALA, "clareza": "boa"}) as transcrever, \
                mock.patch.object(vagas, "processar_mensagem", return_value=[]) as processar:
            wpp._ao_receber_mensagem(mensagem)
        self.assertEqual(transcrever.call_args.args[:3], (AUDIO, "audio/ogg", 35))
        self.assertTrue(processar.call_args.args[0].startswith(f"{audio_vaga.PREFIXO} de Rainha:\n"))
        self.assertIn(FALA, processar.call_args.args[0])

    def test_sem_ia_o_audio_vira_aviso(self):
        mensagem = wpp.Mensagem("false_x_AUDR", "", datetime.now(), "Rainha", "Rainha", audio_b64=AUDIO)
        with mock.patch.object(audio_vaga, "transcrever", side_effect=ia.IAErro("cota do dia acabou")), \
                mock.patch.object(vagas, "processar_mensagem") as processar:
            wpp._ao_receber_mensagem(mensagem)
        processar.assert_not_called()
        self.assertEqual(self.avisos[-1][0], "🎤 Áudio de Rainha")

    def _hora_de_uma_hora_atras(self, rodar):
        """O que rodar() registrou e as horas 'de uma hora atrás' possíveis (o minuto pode virar no meio do teste)."""
        antes = datetime.now() - timedelta(hours=1)
        with mock.patch.object(wpp, "print_log") as log:
            rodar()
        depois = datetime.now() - timedelta(hours=1)
        return " ".join(str(c.args[0]) for c in log.call_args_list), {antes.strftime("%H:%M"), depois.strftime("%H:%M")}

    def test_audio_sem_data_e_sem_duracao_usa_a_hora_da_bolha(self):
        """11/11/2026: a bolha do áudio não traz a data e, antes de a duração aparecer, só mostra a hora (13:57). O app dizia 'um áudio de
        13:57 às 08:32': a hora virou a duração, e a hora veio da mensagem de cima."""
        registrado, horas = self._hora_de_uma_hora_atras(lambda: self._rodar("como_em_1111"))
        self.assertTrue(any(f"Rainha mandou um áudio às {hora}." in registrado for hora in horas), registrado[-600:])
        self.assertNotIn("Rainha mandou um áudio de", registrado)  # A hora não vira a duração
        self.assertIn("horários ", registrado)  # O diagnóstico mostra a duração e a hora que a bolha tem
        (titulo, texto), = [a for a in self.avisos if a[0].startswith("🎤")]
        self.assertTrue(any(f"mandou um áudio às {hora}." in texto for hora in horas), texto)

    def test_audio_sem_data_com_duracao(self):
        registrado, horas = self._hora_de_uma_hora_atras(lambda: self._rodar("como_em_1111_com_duracao"))
        self.assertTrue(any(f"Rainha mandou um áudio de 0:10 às {hora}." in registrado for hora in horas), registrado[-600:])

    def test_hora_repetida_na_bolha_nao_vira_duracao(self):
        """05/12/2026: antes de a duração carregar, a bolha mostrou a hora duas vezes e o app disse 'um áudio de 18:37 às 18:37'."""
        registrado, horas = self._hora_de_uma_hora_atras(lambda: self._rodar("como_em_0512"))
        self.assertTrue(any(f"Rainha mandou um áudio às {hora}." in registrado for hora in horas), registrado[-600:])
        self.assertNotIn("Rainha mandou um áudio de", registrado)  # A hora repetida não vira a duração
        (titulo, texto), = [a for a in self.avisos if a[0].startswith("🎤")]
        self.assertNotIn("áudio de", texto)

    def test_a_data_do_audio_pela_hora_da_bolha(self):
        anterior = datetime(2026, 11, 11, 8, 32)
        agora = datetime(2026, 11, 11, 14, 0)
        self.assertEqual(wpp._pela_hora_da_bolha("13:57", anterior, agora), datetime(2026, 11, 11, 13, 57))
        self.assertEqual(wpp._pela_hora_da_bolha("1:57 PM", anterior, agora), datetime(2026, 11, 11, 13, 57))  # WhatsApp em inglês
        self.assertEqual(wpp._pela_hora_da_bolha("00:10", datetime(2026, 11, 10, 23, 50), agora), datetime(2026, 11, 11, 0, 10))  # Meia-noite
        self.assertEqual(wpp._pela_hora_da_bolha("08:32", anterior, agora), anterior)  # No mesmo minuto da de cima
        self.assertIsNone(wpp._pela_hora_da_bolha("13:57", None, agora))  # Sem mensagem de cima com data: o jeito de sempre
        self.assertIsNone(wpp._pela_hora_da_bolha("13:57", anterior, datetime(2026, 11, 11, 9, 0)))  # Uma hora que ainda não chegou
        self.assertIsNone(wpp._pela_hora_da_bolha("", anterior, agora))
        self.assertIsNone(wpp._pela_hora_da_bolha("25:99", anterior, agora))

    def test_bolha_de_voz_e_mensagem_com_legenda(self):
        self.assertTrue(wpp._so_audio({"audio": True, "texto": "▶\n0:35"}))
        self.assertFalse(wpp._so_audio({"audio": True, "texto": "Olha essa vaga de repositor"}))
        self.assertFalse(wpp._so_audio({"audio": False, "texto": ""}))


class TestAudioPeloTelegram(BaseDoTelegram):
    def setUp(self):
        super().setUp()
        self.smtp = SmtpFalso()
        envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        envio.start()
        self.addCleanup(envio.stop)
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0)
        self.falso.arquivos[f"/file/bot{TOKEN}/photos/voz1.jpg"] = b"OggS\x00\x02voz-falsa"

    def _mandar_voz(self, **extras):
        self.falso._update(message={"message_id": 91, "chat": {"id": int(MEU_CHAT), "type": "private"},
                                    "voice": {"file_id": "voz1", "duration": 12, "mime_type": "audio/ogg", "file_size": 14, **extras}})

    def test_audio_de_vaga_vira_texto_e_espera_voce(self):
        self._mandar_voz()
        with mock.patch.object(audio_vaga, "transcrever", return_value={"texto": FALA, "clareza": "boa"}) as transcrever, \
                mock.patch.object(robo.ia, "ia_configurada", return_value=False):  # A vaga é lida sem IA
            self.rodada()
        dados, tipo, segundos = transcrever.call_args.args[:3]
        self.assertEqual((base64.b64decode(dados), tipo, segundos), (b"OggS\x00\x02voz-falsa", "audio/ogg", 12))
        textos = [m["text"] for m in self.falso.mandadas]
        self.assertTrue(any(t.startswith("📝 Transcrição:") and FALA in t for t in textos), textos)
        self.assertEqual(self.smtp.enviados, [])  # Veio de áudio: espera você conferir
        registro, = cand_db.listar_vagas_recebidas()
        self.assertEqual(registro["decisao"], vagas.AGUARDANDO)

    def test_audio_que_nao_e_vaga_so_mostra_a_transcricao(self):
        self._mandar_voz()
        with mock.patch.object(audio_vaga, "transcrever", return_value={"texto": "Oi filho, vem almoçar domingo", "clareza": "boa"}):
            self.rodada()
        self.assertIn("Não parece uma vaga", self.ultima()["text"])
        self.assertEqual(cand_db.listar_vagas_recebidas(), [])

    def test_audio_grande_demais_nem_baixa(self):
        self._mandar_voz(file_size=audio_vaga.TAMANHO_MAXIMO + 1)
        with mock.patch.object(audio_vaga, "transcrever") as transcrever:
            self.rodada()
        transcrever.assert_not_called()
        self.assertIn("MB", self.ultima()["text"])
        self.assertEqual(self.falso.chamadas("getFile"), [])


class TestAudioNoPC(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.root = ctk.CTk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.abas = ctk.CTkTabview(self.root)
        for nome in ("Imagem (IA)", "Arquivo / OCR", "Texto colado"):
            self.abas.add(nome)
        self.caixa = ctk.CTkTextbox(self.abas.tab("Texto colado"))
        self.status = ctk.CTkLabel(self.root, text="")
        ia_proc.set_gui_refs(root=self.root, abas_vaga=self.abas, text_area_colar=self.caixa, label_status_analise_img=self.status)

    def test_transcricao_vai_para_a_aba_texto_colado(self):
        with mock.patch.object(ia_proc.filedialog, "askopenfilename", return_value="C:/vaga.ogg"), mock.patch.object(ia, "ia_configurada", return_value=True), \
                mock.patch.object(audio_vaga, "transcrever_arquivo", return_value={"texto": FALA, "clareza": "boa"}), \
                mock.patch.object(ia_proc, "executar_em_thread", side_effect=lambda f: f()), mock.patch.object(ia_proc, "na_ui", side_effect=lambda f, *a: f(*a)), \
                mock.patch.object(ia_proc.tema, "mostrar_toast"):
            ia_proc.transcrever_audio_vaga_gui()
        self.assertEqual(self.abas.get(), "Texto colado")
        self.assertTrue(self.caixa.get("1.0", "end").startswith(audio_vaga.PREFIXO))
        self.assertIn(FALA, self.caixa.get("1.0", "end"))

    def test_sem_ia_avisa_e_nao_transcreve(self):
        with mock.patch.object(ia_proc.filedialog, "askopenfilename", return_value="C:/vaga.ogg"), mock.patch.object(ia, "ia_configurada", return_value=False), \
                mock.patch.object(audio_vaga, "transcrever_arquivo") as transcrever, mock.patch.object(ia_proc.messagebox, "showwarning") as aviso:
            ia_proc.transcrever_audio_vaga_gui()
        transcrever.assert_not_called()
        aviso.assert_called_once()


if __name__ == "__main__":
    unittest.main()
