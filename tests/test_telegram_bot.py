"""Aprovar pelo celular (Telegram com botões). Um servidor falso da API do Telegram roda numa thread: nenhum teste usa a rede.
A IA é falsa e o e-mail vai para um SMTP falso, como nos testes do robô de respostas."""
import base64
import json
import threading
import time
import unittest
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from apoio import SmtpFalso
from test_robo_respostas import BaseDoRobo, LEGENDA, _analise, _horas_atras

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.notificacoes as notificacoes
import modules.robo_respostas as robo
import modules.telegram_bot as telegram
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

TOKEN, MEU_CHAT, OUTRO_CHAT = "123456:ABC-token-de-teste", "777", "888"
NOTIFICAR_DE_VERDADE = notificacoes.notificar  # Antes de qualquer teste trocar pelo falso


class TelegramFalso:
    """Servidor falso da API do bot: guarda cada pedido e devolve os updates que o teste mandar (respeitando o offset)."""
    def __init__(self):
        self.pedidos, self.updates, self.mandadas, self.arquivos = [], [], [], {}
        self.proximo_id, self.proximo_update = 100, 1
        self.trava = threading.Lock()
        falso = self

        class Pedido(BaseHTTPRequestHandler):
            def do_GET(self):  # O download de um arquivo (a foto que você mandou)
                conteudo = falso.arquivos.get(self.path)
                self.send_response(200 if conteudo is not None else 404)
                self.send_header("Content-Length", str(len(conteudo or b"")))
                self.end_headers()
                self.wfile.write(conteudo or b"")

            def do_POST(self):
                corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                _, bot, metodo = self.path.split("/", 2)
                status, resposta = falso.responder(bot, metodo, corpo)
                dados = json.dumps(resposta).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def log_message(self, *args):
                pass
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}"

    def responder(self, bot, metodo, corpo):
        if bot != f"bot{TOKEN}":
            return 401, {"ok": False, "error_code": 401, "description": "Unauthorized"}
        with self.trava:
            self.pedidos.append((metodo, corpo))
            if metodo == "getUpdates":
                prontos = [u for u in self.updates if u["update_id"] >= corpo.get("offset", 0)]
                if not prontos:
                    time.sleep(0.05)  # Como o long polling: sem nada novo, o Telegram segura um pouco
                return 200, {"ok": True, "result": prontos}
            if metodo == "getFile":
                return 200, {"ok": True, "result": {"file_id": corpo["file_id"], "file_path": f"photos/{corpo['file_id']}.jpg"}}
            if metodo == "sendMessage":
                self.proximo_id += 1
                mensagem = {"message_id": self.proximo_id, **corpo}
                self.mandadas.append(mensagem)
                return 200, {"ok": True, "result": {"message_id": self.proximo_id, "chat": {"id": int(corpo["chat_id"])}, "text": corpo["text"]}}
            return 200, {"ok": True, "result": True}

    def encerrar(self):
        self.servidor.shutdown()
        self.servidor.server_close()

    def chamadas(self, metodo):
        with self.trava:
            return [corpo for nome, corpo in self.pedidos if nome == metodo]

    def _update(self, **conteudo):
        with self.trava:
            self.updates.append({"update_id": self.proximo_update, **conteudo})
            self.proximo_update += 1

    def tocar(self, mensagem, texto_do_botao, chat=MEU_CHAT, dados=None):
        """Você toca num botão da mensagem (ou alguém manda um toque com dados mexidos)."""
        if dados is None:
            dados = next(b["callback_data"] for linha in mensagem["reply_markup"]["inline_keyboard"] for b in linha if b["text"].startswith(texto_do_botao))
        self._update(callback_query={"id": f"toque{self.proximo_update}", "from": {"id": int(chat)}, "data": dados,
                                     "message": {"message_id": mensagem["message_id"], "chat": {"id": int(chat), "type": "private"}}})

    def escrever(self, texto, chat=MEU_CHAT, respondendo=None):
        mensagem = {"message_id": 5000 + self.proximo_update, "chat": {"id": int(chat), "type": "private", "first_name": "Maria", "last_name": "Silva",
                                                                       "username": "maria"}, "text": texto}
        if respondendo:
            mensagem["reply_to_message"] = {"message_id": respondendo["message_id"]}
        self._update(message=mensagem)


def _botoes(mensagem):
    return [b["text"] for linha in (mensagem.get("reply_markup") or {}).get("inline_keyboard", []) for b in linha]


class BaseDoTelegram(BaseDoRobo):
    def setUp(self):
        super().setUp()
        self.falso = TelegramFalso()
        self.addCleanup(self.falso.encerrar)
        self._api = mock.patch.object(telegram, "API", self.falso.url)
        self._api.start()
        self._ouvintes = mock.patch.object(robo, "_ouvintes", [telegram.resultado_da_resposta])  # O que o iniciar() liga no app
        self._ouvintes.start()
        self._na_hora = mock.patch.object(telegram, "EM_SEGUNDO_PLANO", False)  # No app, os avisos vão em segundo plano
        self._na_hora.start()
        self.notificar = mock.MagicMock(return_value=True)
        self._notificar = mock.patch.object(robo.notificacoes, "notificar", self.notificar)
        self._notificar.start()
        config_mgr._current_config.update(telegram_token=TOKEN, telegram_chat_id=MEU_CHAT, telegram_aprovar=True, robo_responder_sozinho=False)

    def tearDown(self):
        for p in (self._notificar, self._na_hora, self._ouvintes, self._api):
            p.stop()
        super().tearDown()

    def rodada(self):
        return telegram.uma_rodada(espera=0)

    def ultima(self):
        return self.falso.mandadas[-1]


class TestRascunhoPorEmail(BaseDoTelegram):
    def setUp(self):
        super().setUp()
        self.id = cand_db.registrar_candidatura("rh@lojaboa.com.br", assunto="Candidatura - Operadora de Caixa", remetente="eu@gmail.com",
                                                message_id="<cv1@gmail.com>", empresa="Loja Boa", vaga="Operadora de Caixa", data=_horas_atras(30))
        self.smtp = SmtpFalso()
        self._smtp = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self._smtp.start()

    def tearDown(self):
        self._smtp.stop()
        super().tearDown()

    def _responder(self, texto="Olá, Maria! Recebemos o seu currículo.", recebida_id="<r1@lojaboa.com.br>"):
        return robo.responder(robo.EMAIL, cand_db.obter(self.id), texto, recebida_id, de="rh@lojaboa.com.br",
                              assunto="Re: Candidatura - Operadora de Caixa", referencias="<cv1@gmail.com>")

    def test_resposta_que_espera_voce_chega_com_os_botoes(self):
        linha = self._responder()
        mensagem, = self.falso.mandadas
        self.assertEqual(mensagem["chat_id"], MEU_CHAT)
        self.assertEqual(_botoes(mensagem), ["✅ Enviar", "✏️ Editar", "⏰ Depois (2h)", "🗑 Descartar"])
        self.assertIn(_analise()["resposta"], mensagem["text"])
        self.assertIn("Recebemos o seu currículo", mensagem["text"])  # As últimas mensagens da conversa vão junto
        self.assertIn("Enviar sozinho", mensagem["text"])  # Por que esperou você
        self.assertFalse(self.notificar.call_args.kwargs["pelo_telegram"])  # O aviso por e-mail sai; o Telegram não recebe duas vezes
        telegram.oferecer_rascunho(linha["id"])
        self.assertEqual(len(self.falso.mandadas), 1)  # Enquanto a mensagem tem botões, não vai de novo

    def test_enviar_pelo_botao(self):
        linha = self._responder()
        self.falso.tocar(self.ultima(), "✅ Enviar")
        self.assertEqual(self.rodada(), 1)
        enviado, = self.smtp.enviados
        self.assertEqual((enviado["to"], enviado["contents"]), ("rh@lojaboa.com.br", _analise()["resposta"]))
        self.assertEqual(enviado["headers"]["In-Reply-To"], "<r1@lojaboa.com.br>")
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.ENVIADA_POR_VOCE)
        editada = self.falso.chamadas("editMessageText")[-1]
        self.assertIn("✅ Enviada às", editada["text"])
        self.assertEqual(editada["reply_markup"], {"inline_keyboard": []})  # Os botões somem
        self.assertTrue(self.falso.chamadas("answerCallbackQuery"))
        self.assertEqual(self.rodada(), 0)  # O mesmo toque nunca é tratado duas vezes
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_voce_ja_tinha_respondido_pelo_celular(self):
        linha = self._responder()
        self.falso.tocar(self.ultima(), "✅ Enviar")
        with mock.patch.object(robo.inbox, "voce_ja_respondeu", return_value=True):
            self.rodada()
        self.assertEqual(self.smtp.enviados, [])
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.VOCE_RESPONDEU)
        self.assertIn("você já tinha respondido", self.falso.chamadas("editMessageText")[-1]["text"])

    def test_outra_conversa_e_botao_mexido_nao_fazem_nada(self):
        linha = self._responder()
        mensagem = self.ultima()
        self.falso.tocar(mensagem, "✅ Enviar", chat=OUTRO_CHAT)
        self.falso.escrever("/pausar", chat=OUTRO_CHAT)
        self.falso.tocar(mensagem, "", dados=f"{telegram.ENVIAR}:{linha['id']}:000000000000")
        self.assertEqual(self.rodada(), 3)
        self.assertEqual(self.smtp.enviados, [])
        self.assertIsNone(seguranca.pausa_ativa())
        self.assertEqual(len(self.falso.mandadas), 1)  # Ninguém de fora recebe resposta
        self.assertEqual(self.falso.chamadas("editMessageText"), [])
        toque, = self.falso.chamadas("answerCallbackQuery")  # Só o seu toque com a assinatura errada
        self.assertIn("inválido", toque["text"])
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.ESPERANDO)

    def test_conversa_que_mudou_nao_envia(self):
        self._responder()
        primeira = self.ultima()
        self._responder("Maria, ainda tem interesse? Precisamos fechar hoje.", "<r2@lojaboa.com.br>")
        self.falso.tocar(primeira, "✅ Enviar")
        self.rodada()
        self.assertEqual(self.smtp.enviados, [])
        texto = self.falso.chamadas("editMessageText")[-1]["text"]
        self.assertIn("outra mensagem depois desta", texto)
        self.assertIn("Revise no app", texto)

    def test_editar_pelo_celular(self):
        linha = self._responder()
        self.falso.tocar(self.ultima(), "✏️ Editar")
        self.rodada()
        pedido = self.ultima()
        self.assertEqual(pedido["reply_markup"]["force_reply"], True)
        self.falso.escrever("Olá! Posso sim, obrigada. Fico no aguardo do endereço.", respondendo=pedido)
        self.rodada()
        self.assertEqual(cand_db.robo_obter(linha["id"])["resposta"], "Olá! Posso sim, obrigada. Fico no aguardo do endereço.")
        nova = self.ultima()
        self.assertTrue(nova["text"].startswith("✏️ Texto novo para Loja Boa"))
        self.falso.tocar(nova, "✅ Enviar")
        self.rodada()
        enviado, = self.smtp.enviados
        self.assertEqual(enviado["contents"], "Olá! Posso sim, obrigada. Fico no aguardo do endereço.")

    def test_confirmar_entrevista_pede_segundo_toque(self):
        self.leituras = [_analise(categoria="entrevista", resposta="Olá! Confirmo a entrevista amanhã às 9h. Obrigada!")]
        linha = self._responder("Pode vir amanhã às 9h para a entrevista?")
        self.falso.tocar(self.ultima(), "✅ Enviar")
        self.rodada()
        self.assertEqual(self.smtp.enviados, [])
        pergunta = self.falso.chamadas("editMessageText")[-1]
        self.assertIn("Enviar mesmo?", pergunta["text"])
        self.falso.tocar({"message_id": self.ultima()["message_id"], "reply_markup": pergunta["reply_markup"]}, "✅ Sim, enviar")
        self.rodada()
        self.assertEqual(len(self.smtp.enviados), 1)
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.ENVIADA_POR_VOCE)

    def test_depois_volta_em_duas_horas(self):
        self._responder()
        self.falso.tocar(self.ultima(), "⏰ Depois")
        self.rodada()
        self.assertIn("Pergunto de novo às", self.falso.chamadas("editMessageText")[-1]["text"])
        telegram.lembrar_adiadas(datetime.now() + timedelta(hours=1))
        self.assertEqual(len(self.falso.mandadas), 1)  # Ainda não deu a hora
        telegram.lembrar_adiadas(datetime.now() + timedelta(hours=2, minutes=1))
        self.assertEqual(len(self.falso.mandadas), 2)
        self.assertTrue(self.ultima()["text"].startswith("⏰ Lembrete:"))
        self.assertIn("✅ Enviar", _botoes(self.ultima()))
        telegram.lembrar_adiadas(datetime.now() + timedelta(hours=5))
        self.assertEqual(len(self.falso.mandadas), 2)  # Uma vez só

    def test_descartar(self):
        linha = self._responder()
        self.falso.tocar(self.ultima(), "🗑 Descartar")
        self.rodada()
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.DESCARTADA)
        self.assertIn("Descartada", self.falso.chamadas("editMessageText")[-1]["text"])
        self.falso.tocar(self.falso.mandadas[0], "✅ Enviar")  # Um toque atrasado no mesmo botão não envia nada
        self.rodada()
        self.assertEqual(self.smtp.enviados, [])

    def test_resolvida_no_pc_nao_sai_pelo_celular(self):
        linha = self._responder()
        robo.enviar(linha["id"])  # Você enviou pelo app, no PC
        self.falso.tocar(self.ultima(), "✅ Enviar")
        self.rodada()
        self.assertEqual(len(self.smtp.enviados), 1)
        self.assertIn("já está como 'Enviada por você'", self.falso.chamadas("editMessageText")[-1]["text"])


class TestRascunhoPeloWhatsApp(BaseDoTelegram):
    def setUp(self):
        super().setUp()
        self.id = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(4), followup_desativado=True)
        cand_db.registrar_envio(self.id, "WhatsApp", "whatsapp:61900004837", mensagem=LEGENDA)

    def test_confere_a_conversa_antes_e_avisa_quando_sair(self):
        linha = robo.responder_whatsapp(cand_db.obter(self.id), "Oi, Maria! Recebemos o seu currículo.", "whatsapp:3EB0T1")
        self.falso.tocar(self.ultima(), "✅ Enviar")
        self.rodada()
        envio, = self.ambiente.envios_whatsapp()
        self.assertTrue(envio.manual and envio.resposta and envio.conferir_antes)  # Você aprovou: sai já, mas conferindo a conversa antes
        self.assertIn("Eu aviso aqui quando sair", self.falso.chamadas("editMessageText")[-1]["text"])
        envio.ao_concluir(True, "enviado")
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.ENVIADA_POR_VOCE)
        self.assertIn("✅ Enviada às", self.falso.chamadas("editMessageText")[-1]["text"])

    def test_voce_ja_respondeu_no_celular(self):
        linha = robo.responder_whatsapp(cand_db.obter(self.id), "Oi, Maria! Recebemos o seu currículo.", "whatsapp:3EB0T2")
        self.falso.tocar(self.ultima(), "✅ Enviar")
        self.rodada()
        envio, = self.ambiente.envios_whatsapp()
        envio.ao_concluir(False, wpp.JA_RESPONDIDA)
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.VOCE_RESPONDEU)
        self.assertIn("você já tinha respondido", self.falso.chamadas("editMessageText")[-1]["text"])


class TestVagasEComandos(BaseDoTelegram):
    def _vaga(self, cargo="Auxiliar", duvida="tem mais de um e-mail"):
        return cand_db.registrar_vaga_recebida(origem="Rainha", message_id=f"m-{cargo}", cargo=cargo, empresa="Loja Boa", email="rh@lojaboa.com.br",
                                               texto=f"Vaga de {cargo}. Currículo para rh@lojaboa.com.br", decisao=vagas.AGUARDANDO,
                                               motivo=f"Duvidosa: {duvida}.", duvida=duvida, compatibilidade=60)

    def test_vaga_duvidosa_chega_com_os_botoes(self):
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, segurar_duvidosas=True)
        with mock.patch.object(robo.ia, "ia_configurada", return_value=False):  # A vaga é lida sem IA (a IA falsa daqui é a do robô)
            resultado, = vagas.processar_mensagem("Vaga de Auxiliar. Currículo para rh@empresa.com.br ou vagas@empresa.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        mensagem = self.ultima()
        self.assertTrue(mensagem["text"].startswith("🟡 Vaga duvidosa: Vaga de Auxiliar"), mensagem["text"])  # Lida sem IA: o cargo é a linha
        self.assertIn("mais de um e-mail", mensagem["text"])
        self.assertEqual(_botoes(mensagem), ["✅ Enviar currículo", "🚫 Recusar", "⏰ Depois (2h)"])
        self.falso.tocar(mensagem, "✅ Enviar currículo")
        self.rodada()
        self.assertEqual(cand_db.obter_vaga_recebida(resultado["id"])["decisao"], vagas.AGENDADA)  # Sai respeitando o horário e os limites
        self.assertIn("Aprovada", self.falso.chamadas("editMessageText")[-1]["text"])

    def test_recusar_e_limite_por_dia(self):
        primeira, segunda = self._vaga("Auxiliar"), self._vaga("Repositor")
        with mock.patch.object(telegram, "MAX_VAGAS_POR_DIA", 1):
            self.assertTrue(telegram.oferecer_vaga(primeira))
            self.assertFalse(telegram.oferecer_vaga(segunda))  # O resto fica no app e no /fila
        self.falso.tocar(self.ultima(), "🚫 Recusar")
        self.rodada()
        self.assertEqual(cand_db.obter_vaga_recebida(primeira)["decisao"], vagas.CANCELADA)
        self.falso.tocar(self.falso.mandadas[0], "✅ Enviar currículo")  # Depois de recusada, o outro botão não faz nada
        self.rodada()
        self.assertEqual(cand_db.obter_vaga_recebida(primeira)["decisao"], vagas.CANCELADA)
        self.assertIn("não espera mais você", self.falso.chamadas("editMessageText")[-1]["text"])

    def test_comandos(self):
        self._vaga()
        self.falso.escrever("/hoje")
        self.falso.escrever("/pausar 3")
        self.rodada()
        hoje, pausa = (m["text"] for m in self.falso.mandadas[-2:])
        self.assertTrue(hoje.startswith("📊 Hoje"))
        self.assertIn("Esperando você: 0 resposta(s), 1 vaga(s)", hoje)
        self.assertIn("pausados até", pausa)
        ate = seguranca.pausa_ativa()["pausa_ate"]
        self.assertAlmostEqual((ate - datetime.now()).total_seconds() / 3600, 3, delta=0.1)
        self.falso.escrever("/retomar")
        self.falso.escrever("/fila")
        self.falso.escrever("oi")
        self.rodada()
        self.assertIsNone(seguranca.pausa_ativa())
        textos = [m["text"] for m in self.falso.mandadas]
        self.assertTrue(any(t.startswith("▶️ Envios pelo WhatsApp retomados") for t in textos))
        self.assertTrue(any(t.startswith("📋 Esperando você: 0 resposta(s) do robô e 1 vaga(s) duvidosa(s)") for t in textos))
        self.assertTrue(any(t.startswith("🟡 Vaga duvidosa") for t in textos))  # O /fila manda de novo, com os botões
        self.assertEqual(textos[-1], telegram.AJUDA)


class TestConfiguracaoDoBot(BaseDoTelegram):
    def test_descobrir_o_chat_e_testar(self):
        self.falso.escrever("/start")
        self.assertEqual(telegram.descobrir_chat(TOKEN), (MEU_CHAT, "Maria Silva (@maria)"))
        ok, texto = telegram.testar(TOKEN, MEU_CHAT)
        self.assertTrue(ok, texto)
        self.assertIn("Teste do AutoCandidato", self.ultima()["text"])

    def test_o_token_nunca_aparece_nos_erros(self):
        errado = "999999:token-errado-que-nao-pode-vazar"
        with self.assertRaises(telegram.ErroTelegram) as erro:
            telegram.chamar("getMe", errado)
        self.assertIn("401", str(erro.exception))
        self.assertNotIn("token-errado", str(erro.exception))
        ok, texto = telegram.testar(errado, MEU_CHAT)
        self.assertFalse(ok)
        self.assertNotIn("token-errado", texto)
        with mock.patch.object(telegram, "API", "http://127.0.0.1:9"):
            with self.assertRaises(telegram.ErroTelegram) as erro:
                telegram.chamar("getMe", TOKEN)
        self.assertIn("sem conexão", str(erro.exception))
        self.assertNotIn(TOKEN, str(erro.exception))

    def test_desligado_ou_sem_bot_nada_sai(self):
        config_mgr._current_config.update(telegram_aprovar=False)
        self.assertFalse(telegram.ativo())
        self.assertEqual(self.rodada(), 0)
        config_mgr._current_config.update(telegram_aprovar=True, telegram_chat_id="")
        self.assertFalse(telegram.oferecer_vaga(1))
        self.assertEqual(self.falso.pedidos, [])

    def test_liga_e_desliga_com_o_app(self):
        self.falso.escrever("/hoje")
        logs = []
        with mock.patch.object(telegram, "print_log", side_effect=logs.append):
            self.assertTrue(telegram.iniciar())
            limite = time.time() + 10
            while time.time() < limite and not any(m["text"].startswith("📊 Hoje") for m in self.falso.mandadas):
                time.sleep(0.05)
            telegram.encerrar()
            telegram._estado["thread"].join(5)
        self.assertFalse(telegram.rodando())
        self.assertTrue(any(m["text"].startswith("📊 Hoje") for m in self.falso.mandadas))
        self.assertTrue(any("controle pelo celular ligado" in linha for linha in logs))

    def test_aviso_com_botoes_nao_segura_quem_chamou(self):
        """No app, o Telegram fica em segundo plano: o robô e o WhatsApp não esperam a internet."""
        cid = cand_db.registrar_candidatura("rh@lojaboa.com.br", empresa="Loja Boa", vaga="Caixa", data=_horas_atras(5))
        linha_id = cand_db.robo_salvar(None, candidatura_id=cid, canal=robo.EMAIL, recebida_id="<x1@lojaboa.com.br>", recebida_em=cand_db.agora(),
                                       mensagem="Pode vir amanhã?", resposta="Posso sim!", situacao=robo.ESPERANDO, motivo="teste")
        liberar = threading.Event()
        original = telegram.oferecer_rascunho
        with mock.patch.object(telegram, "EM_SEGUNDO_PLANO", True), \
                mock.patch.object(telegram, "oferecer_rascunho", side_effect=lambda *a, **k: liberar.wait(5) and original(*a, **k)):
            inicio = time.monotonic()
            self.assertTrue(telegram.avisar_rascunho(linha_id))
            self.assertLess(time.monotonic() - inicio, 1)  # Voltou na hora, com o Telegram ainda "lento"
            liberar.set()
            for thread in [t for t in threading.enumerate() if t.name == "telegram-aviso"]:
                thread.join(5)  # Até gravar no banco: o banco temporário do teste não pode estar aberto na limpeza
        self.assertIn("Posso sim!", self.ultima()["text"])

    def test_aviso_sem_telegram_duplicado(self):
        """Com os botões no Telegram, o aviso comum não vai para o Telegram de novo (o e-mail para você continua)."""
        config_mgr._current_config.update(notificar_por_email=False)
        self.assertTrue(NOTIFICAR_DE_VERDADE("Teste", "texto", em_segundo_plano=False, pelo_telegram=False))  # O _pelo_telegram dos testes falharia aqui
        with self.assertRaises(AssertionError):
            NOTIFICAR_DE_VERDADE("Teste 2", "texto", em_segundo_plano=False)  # Sem o pelo_telegram=False, ele iria para o Telegram


if __name__ == "__main__":
    unittest.main()


class TestVagaPeloCelular(BaseDoTelegram):
    """Você viu uma vaga e encaminhou para o bot: ela entra como as vagas da Rainha."""
    def setUp(self):
        super().setUp()
        self.smtp = SmtpFalso()
        envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        envio.start()
        self.addCleanup(envio.stop)
        self._ia = mock.patch.object(robo.ia, "ia_configurada", return_value=False)  # A vaga é lida sem IA (a IA falsa daqui é a do robô)
        self._ia.start()
        self.addCleanup(self._ia.stop)
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0)

    def test_texto_encaminhado_vira_candidatura(self):
        self.falso.escrever("Vaga de Auxiliar de Estoque. Interessados enviar o currículo para rh@lojaexemplo.test")
        self.rodada()
        enviado, = self.smtp.enviados
        self.assertEqual(enviado["to"], "rh@lojaexemplo.test")
        resposta = self.ultima()["text"]
        self.assertTrue(resposta.startswith("✅ 1 vaga(s) lida(s)"), resposta)
        self.assertIn("Enviada", resposta)
        self.assertEqual(cand_db.listar_vagas_recebidas()[0]["origem"], "Telegram")

    def test_conversa_que_nao_e_vaga_recebe_a_ajuda(self):
        self.falso.escrever("bom dia")
        self.rodada()
        self.assertEqual(self.ultima()["text"], telegram.AJUDA)
        self.assertEqual(self.smtp.enviados, [])

    def test_foto_do_cartaz_vai_para_a_leitura(self):
        self.falso.arquivos[f"/file/bot{TOKEN}/photos/foto123.jpg"] = b"\xff\xd8imagem-falsa"
        self.falso._update(message={"message_id": 77, "chat": {"id": int(MEU_CHAT), "type": "private"}, "caption": "Vi no Instagram",
                                    "photo": [{"file_id": "foto-pequena", "file_size": 10}, {"file_id": "foto123", "file_size": 900}]})
        lido = [{"cargo": "Operador de Caixa", "empresa": "Mercado Exemplo", "decisao": vagas.ENVIADA, "motivo": "Currículo enviado por e-mail."}]
        with mock.patch.object(vagas, "processar_mensagem", return_value=lido) as processar:
            self.rodada()
        argumentos = processar.call_args
        self.assertEqual(argumentos.args[0], "Vi no Instagram")
        self.assertEqual(base64.b64decode(argumentos.kwargs["imagem_b64"]), b"\xff\xd8imagem-falsa")  # A maior das fotos
        self.assertEqual((argumentos.kwargs["origem"], argumentos.kwargs["mime_type"]), ("Telegram", "image/jpeg"))
        self.assertIn("Operador de Caixa — Mercado Exemplo: Enviada", self.ultima()["text"])

    def test_de_outra_conversa_nada_acontece(self):
        self.falso.escrever("Vaga de Auxiliar de Estoque. Interessados enviar o currículo para rh@lojaexemplo.test", chat=OUTRO_CHAT)
        self.rodada()
        self.assertEqual((self.smtp.enviados, self.falso.mandadas), ([], []))
