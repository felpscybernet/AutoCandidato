"""Utilitários compartilhados pelos testes: ambiente isolado (pasta temporária) e servidores falsos."""
import gc
import json
import os
import sys
import tempfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import modules.candidaturas as cand_db
import modules.agenda as agenda
import modules.claude_api as claude
import modules.conferencia_contato as conferencia_contato
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.fotografia_pagina as fotografia
import modules.gemini_api as gemini
import modules.notificacoes as notificacoes
import modules.profile_manager as profile_mgr
import modules.telegram_bot as telegram_bot
import modules.whatsapp_automation as wpp


class SmtpFalso:
    """Substitui o yagmail.SMTP: guarda as mensagens em vez de enviá-las."""
    def __init__(self, resultado=None):
        self.enviados = []
        self.resultado = {} if resultado is None else resultado

    def send(self, to, subject, contents, attachments=None, headers=None, message_id=None):
        self.enviados.append({"to": to, "subject": subject, "contents": contents, "attachments": attachments,
                              "headers": headers, "message_id": message_id})
        return self.resultado

    def close(self):
        pass


class ClaudeFalso:
    """Servidor falso da API do Claude: o SDK de verdade monta o pedido, mas ele vai para um transporte em memória.
    respostas: (status, corpo JSON) ou exceções do httpx2 (ex.: ReadTimeout), devolvidas na ordem das chamadas."""
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.pedidos = []  # {"headers": ..., "json": ...} de cada chamada recebida

    def _responder(self, request):
        import httpx2
        self.pedidos.append({"headers": request.headers, "json": json.loads(request.content)})
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        status, corpo = resposta
        return httpx2.Response(status, json=corpo)

    def _criar_cliente(self, api_key, timeout):
        import anthropic
        import httpx2
        return anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=0,
                                   http_client=httpx2.Client(transport=httpx2.MockTransport(self._responder)))

    def ativar(self):
        """Use com 'with': o claude_api passa a falar com este servidor falso."""
        return mock.patch.object(claude, "_criar_cliente", self._criar_cliente)

def resposta_claude(texto, stop_reason="end_turn", **extras):
    """Resposta da API do Claude, com o bloco de raciocínio (vazio) que os modelos atuais mandam antes do texto."""
    return 200, {"id": "msg_teste", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                 "content": [{"type": "thinking", "thinking": "", "signature": "assinatura"}, {"type": "text", "text": texto}],
                 "stop_reason": stop_reason, "stop_sequence": None, "stop_details": None,
                 "usage": {"input_tokens": 10, "output_tokens": 5}, **extras}

def erro_claude(status, tipo, mensagem="erro simulado"):
    return status, {"type": "error", "error": {"type": tipo, "message": mensagem}, "request_id": "req_teste"}


class AmbienteDeTeste:
    """Cria banco, log, currículo e perfil em uma pasta temporária e desliga integrações externas."""
    def __init__(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.curriculo = os.path.join(self.pasta.name, "cv.pdf")
        with open(self.curriculo, "wb") as f:
            f.write(b"%PDF-1.4")
        config_mgr._current_config.clear()
        # Envios pelo WhatsApp liberados a qualquer hora (os testes de horário escolhem o próprio relógio) e o PC
        # pode dormir normalmente durante os testes
        config_mgr._current_config.update(config_mgr.DEFAULT_CONFIG, log_path=os.path.join(self.pasta.name, "log.csv"),
                                          classificar_respostas_com_ia=False, intervalo_entre_envios_seg=0,
                                          whatsapp_hora_inicio=0, whatsapp_hora_fim=24, manter_pc_acordado=False,
                                          notificar_por_email=False, fila_janela_min=0, whatsapp_reserva_dia=0,
                                          segurar_duvidosas=False, ler_paginas_de_vagas=False, fontes_ativo=False, newsletters_ativo=False,
                                          lembrar_seus_dados=False, lembrar_primeiros_passos=False, resumo_da_manha=False,
                                          agencias_trabalhador_ativo=False, conferir_cnpj_online=False, modo_bateria=False)
        cand_db.inicializar(os.path.join(self.pasta.name, "teste.db"))
        profile_mgr._current_profiles.clear()
        profile_mgr._current_profiles["Teste"] = {"email_usuario": "eu@gmail.com", "email_senha": "senha-app",
                                                  "curriculo_path": self.curriculo, "seu_nome_completo": "Maria Silva",
                                                  "seu_primeiro_nome": "Maria"}
        profile_mgr.set_active_profile_name("Teste")
        email_mgr._blocked_emails_list[:] = ["noreply@x.com", "@spam.com"]
        email_mgr._email_modelos.clear()
        email_mgr._email_modelos.update(email_mgr.DEFAULT_EMAIL_TEMPLATES)
        import modules.leitor_de_links as leitor_de_links  # Import local: cada teste começa sem site 'recusando'
        leitor_de_links._RECUSAS.clear()
        import modules.conversa_de_volta as conversa_de_volta  # Imports locais: as travas contra envio duplo
        import modules.followup as followup
        import modules.injetor_teclado as injetor_teclado
        import modules.linkedin_automacao as linkedin_automacao
        import modules.manutencao as manutencao
        import modules.robo_respostas as robo
        import modules.servidor_mobile as servidor_mobile
        import modules.vagas_whatsapp as vagas_whatsapp
        # Nada de Gemini, Claude, keyring, SMTP ou WhatsApp reais durante os testes, e nenhum arquivo real é gravado
        temporario = lambda nome: os.path.join(self.pasta.name, nome)
        self.sessoes_whatsapp = []  # Sessões do WhatsApp Web que o app tentou abrir (nos testes nunca abre de verdade)
        self._patches = [mock.patch.dict(os.environ),  # As chaves de API deste computador não valem nos testes
                         mock.patch.object(gemini, "gemini_configurado", return_value=False),
                         mock.patch.object(claude, "claude_configurado", return_value=False),
                         mock.patch.object(claude, "_criar_cliente", side_effect=AssertionError("chamada real à API do Claude")),
                         mock.patch.object(profile_mgr, "keyring", None),
                         mock.patch.object(config_mgr, "CONFIG_FILE", temporario("config.json")),
                         mock.patch.object(cand_db, "PASTA_BACKUPS_EXTRA", temporario("backups_outro_disco")),  # Nunca a pasta AppData de verdade
                         mock.patch.object(profile_mgr, "PROFILES_FILE", temporario("profiles.json")),
                         mock.patch.object(email_mgr, "EMAIL_TEMPLATES_FILE", temporario("email_templates.json")),
                         mock.patch.object(email_mgr, "BLOCKED_EMAILS_FILE", temporario("blocked_emails.json")),
                         mock.patch.object(wpp, "_iniciar_sessao", side_effect=lambda nome="": self.sessoes_whatsapp.append(nome)),
                         mock.patch.object(notificacoes, "_pelo_telegram", side_effect=AssertionError("acesso real ao Telegram")),
                         mock.patch.object(telegram_bot, "API", "http://127.0.0.1:9"),
                         mock.patch.object(conferencia_contato, "SERVIDORES_DNS", ()),  # Sem DNS de verdade: a conferência fica em "sem resposta"
                         mock.patch.dict(conferencia_contato._sem_resposta, ate=None),  # Nunca o Telegram de verdade (os testes do bot usam um servidor falso)
                         mock.patch.dict(telegram_bot._estado, thread=None, parar=None, ultimo_erro=""),
                         mock.patch.object(wpp, "_thread_monitor", None),
                         mock.patch.object(wpp, "_monitor_atual", None),
                         mock.patch.object(wpp, "_quedas", []),  # Cada teste começa sem paradas do WhatsApp por erro
                         mock.patch.object(wpp, "_estado_da_tela", return_value=None),  # Nada em tela cheia (seja o que for que está na sua tela)
                         mock.patch.object(wpp, "_janela_da_frente_cobre_a_tela", return_value=False),  # Nem a janela da frente
                         mock.patch.object(wpp, "_fechar_chrome_esquecido", return_value=False),  # Nunca procura nem fecha Chrome de verdade
                         mock.patch.object(manutencao, "_encerrar", side_effect=AssertionError("fechar processo de verdade nos testes")),
                         mock.patch.dict(wpp._refs, clear=True),
                         mock.patch.object(email_mgr, "ESPERAS_REENVIO_SEG", ()),
                         mock.patch.object(fotografia, "PASTA", temporario("diagnosticos")),
                         # Cada teste começa sem nada "saindo agora": o banco é novo e os números das linhas recomeçam do 1
                         mock.patch.object(robo, "_em_andamento", set()),
                         mock.patch.object(conversa_de_volta, "_na_fila", set()),
                         mock.patch.object(followup, "_enviando", set()),
                         mock.patch.object(followup, "_na_fila_whatsapp", set()),
                         mock.patch.object(vagas_whatsapp, "_enviando", set()),
                         # Nada de IMAP de verdade para conferir os Enviados quando um envio cai no meio
                         mock.patch.object(email_mgr, "_ja_saiu", return_value=False),
                         # Nenhuma tecla vai para o Windows nos testes (ela cairia no programa que você está usando)
                         mock.patch.object(injetor_teclado, "_mandar_teclas", side_effect=AssertionError("teclas de verdade nos testes")),
                         # A página do celular só escuta no próprio PC nos testes (na rede de casa, o Windows perguntaria do Firewall)
                         mock.patch.object(servidor_mobile, "ip_da_rede", return_value="127.0.0.1"),
                         mock.patch.object(agenda, "PASTA", temporario("agenda"))]
        for p in self._patches:
            p.start()
        self.envios_whatsapp()  # Começa com a fila do WhatsApp vazia
        for variavel in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
            os.environ.pop(variavel, None)
        gemini.limpar_memoria_de_falhas()  # Cada teste começa sem modelos "em pausa"
        notificacoes.limpar_memoria()
        cand_db.meta_salvar(linkedin_automacao.META_ENTROU, "2026-01-01 08:00:00")  # Como quem já entrou pela janela do LinkedIn do app
    def envios_whatsapp(self):
        """Tira da fila (e devolve) os envios que o app mandou fazer pelo WhatsApp Web."""
        envios = []
        while not wpp._fila_envios.empty():
            envios.append(wpp._fila_envios.get_nowait())
        return envios

    def encerrar(self):
        self.envios_whatsapp()
        gc.collect()  # Variáveis do Tk das janelas de teste são liberadas aqui, na thread principal (e não numa thread qualquer)
        for p in self._patches:
            p.stop()
        self.pasta.cleanup()
