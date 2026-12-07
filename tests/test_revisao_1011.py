"""4.21.2: o que a revisão do código de 10/11/2026 achou.
- o WhatsApp do app que parava por um erro inesperado (ou porque o Windows não deixou o Chrome abrir depois de todas as tentativas) ficava
  parado até você clicar em Iniciar: agora ele volta como a janela fechada, quando você está longe do PC, no máximo 3 vezes por hora."""
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
from test_robo_respostas import BaseDoRobo, _analise
from test_uso_real_0911 import ErroDoWindows
from test_whatsapp_monitor import CHROME_INSTALADO

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.notificacoes as notificacoes
import modules.robo_respostas as robo
import modules.whatsapp_automation as wpp


class MonitorFalso:
    """Faz o papel do MonitorWhatsApp na thread do WhatsApp: termina do jeito que o teste mandar."""
    def __init__(self, erro=None, janela_fechada=False, desistiu_de_abrir="", parado=False, conversa="Rainha"):
        self.erro, self.janela_fechada, self.desistiu_de_abrir, self.nome_conversa = erro, janela_fechada, desistiu_de_abrir, conversa
        self.parar = threading.Event()
        if parado:
            self.parar.set()

    def executar(self):
        if self.erro:
            raise self.erro


class TestWhatsAppQueParouSozinhoVolta(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(nome_grupo_vagas="Rainha")
        self.addCleanup(wpp._reabertura.update, conversa=None)
        self.avisos = []
        aviso = mock.patch.object(notificacoes, "notificar", side_effect=lambda titulo, texto, **_: self.avisos.append((titulo, texto)))
        aviso.start()
        self.addCleanup(aviso.stop)
        botao = mock.patch.object(wpp, "na_ui")  # O botão Iniciar da tela: aqui não há tela
        botao.start()
        self.addCleanup(botao.stop)

    def test_erro_inesperado_programa_a_volta(self):
        with mock.patch.object(wpp, "print_log"):
            wpp._rodar_sessao(MonitorFalso(erro=KeyError("data-id")))
        self.assertEqual(wpp._reabertura["conversa"], "Rainha")
        titulo, texto = self.avisos[-1]
        self.assertEqual(titulo, "⚠️ O WhatsApp do app parou")
        self.assertIn("parou por um erro", texto)
        self.assertIn("10 minutos sem usar o PC", texto)
        with mock.patch.object(wpp, "iniciar_monitoramento_whatsapp_gerenciador_agora") as iniciar:
            self.assertTrue(wpp.reabrir_se_der(sem_uso=15, ocupada=False))
        iniciar.assert_called_once()

    def test_chrome_que_o_windows_nao_deixou_abrir_tambem_volta(self):
        wpp._rodar_sessao(MonitorFalso(desistiu_de_abrir="o Controle Inteligente de Aplicativos do Windows bloqueou o ChromeDriver"))
        self.assertEqual(wpp._reabertura["conversa"], "Rainha")
        self.assertIn("Controle Inteligente", self.avisos[-1][1])

    def test_janela_fechada_continua_como_antes(self):
        wpp._rodar_sessao(MonitorFalso(janela_fechada=True))
        self.assertEqual(self.avisos[-1][0], "📴 O WhatsApp do app foi fechado")
        self.assertEqual(wpp._reabertura["conversa"], "Rainha")

    def test_parado_por_voce_ou_so_para_enviar_nao_volta(self):
        with mock.patch.object(wpp, "print_log"):
            wpp._rodar_sessao(MonitorFalso(erro=RuntimeError("x"), parado=True))
            wpp._rodar_sessao(MonitorFalso(erro=RuntimeError("x"), conversa=""))  # A sessão aberta só para enviar a fila
        self.assertIsNone(wpp._reabertura["conversa"])
        self.assertEqual(self.avisos, [])

    def test_no_maximo_tres_vezes_por_hora(self):
        with mock.patch.object(wpp, "print_log"):
            for _ in range(wpp.QUEDAS_POR_HORA):
                wpp._reabertura["conversa"] = None
                wpp._rodar_sessao(MonitorFalso(erro=RuntimeError("quebrou")))
                self.assertEqual(wpp._reabertura["conversa"], "Rainha")
            wpp._reabertura["conversa"] = None
            wpp._rodar_sessao(MonitorFalso(erro=RuntimeError("quebrou")))
        self.assertIsNone(wpp._reabertura["conversa"])  # A quarta parada na mesma hora não volta sozinha
        self.assertIn("fica parado até você clicar em Iniciar", self.avisos[-1][1])

    def test_chave_desligada_nao_volta(self):
        config_mgr._current_config["whatsapp_reabrir_sozinho"] = False
        with mock.patch.object(wpp, "print_log"):
            wpp._rodar_sessao(MonitorFalso(erro=RuntimeError("x")))
        self.assertIsNone(wpp._reabertura["conversa"])

    def test_monitor_de_verdade_anota_quando_desiste_do_chrome(self):
        erro = ErroDoWindows("[WinError 4551] Uma política de Controle de Aplicativo bloqueou este arquivo")
        erro.winerror = 4551
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(side_effect=erro))
        with mock.patch.object(wpp, "ESPERAS_PARA_ABRIR_MIN", (0,)), mock.patch.object(monitor, "_cancelar_pendentes"):
            monitor.executar()
        self.assertIn("Controle Inteligente", monitor.desistiu_de_abrir)
        outro = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(side_effect=RuntimeError("cannot find Chrome binary")))
        with mock.patch.object(outro, "_cancelar_pendentes"):
            outro.executar()
        self.assertEqual(outro.desistiu_de_abrir, "")  # Chrome que não existe não passa sozinho: não adianta tentar de novo


class TestNotificacaoDoLinkedInNaoEInscricao(unittest.TestCase):
    """Em 07/11 e 10/11/2026 'Fulano publicou...' e '... compartilham novidades no LinkedIn' viraram candidaturas falsas com 'Respondeu'."""
    LINKEDIN = "notifications-noreply@linkedin.com"
    POST = "Olá, Maria! Veja o que a sua rede publicou. Hoje encerramos o processo seletivo do nosso time de vendas. Parabéns a todos!"

    def setUp(self):
        from datetime import datetime, timedelta
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.data = datetime.now() - timedelta(hours=2)

    def test_assuntos_de_rede_social_nunca_sao_inscricao(self):
        import modules.inscricoes_por_email as inscricoes
        for assunto in ("Cíntia Lucy M. e outras pessoas compartilham novidades no LinkedIn",
                        "Wildimara Compasso - Auxiliar de Recursos Humanos publicou: Dia das Crianças na Empresa Exemplo",
                        "João comentou a publicação de Ana", "Você tem 3 novas conexões", "Deseje feliz aniversário a Pedro"):
            with self.subTest(assunto=assunto):
                self.assertFalse(inscricoes.fala_da_inscricao(assunto, self.POST + " Sua candidatura", "LinkedIn"))
                self.assertFalse(inscricoes.fala_da_inscricao(assunto, self.POST + " Sua candidatura"))

    def test_no_linkedin_so_o_assunto_decide(self):
        import modules.inscricoes_por_email as inscricoes
        self.assertTrue(inscricoes.fala_da_inscricao("Sua candidatura foi enviada para Mercado Exemplo", "", "LinkedIn"))
        self.assertTrue(inscricoes.fala_da_inscricao("Atualização sobre sua candidatura na Loja Exemplo", "", "LinkedIn"))
        self.assertFalse(inscricoes.fala_da_inscricao("Novidades da sua rede", self.POST, "LinkedIn"))  # O post fala de processo seletivo
        self.assertTrue(inscricoes.fala_da_inscricao("Atualização", "Você avançou para a próxima etapa do processo seletivo.", "Gupy"))  # Na Gupy, o texto vale

    def test_na_caixa_de_entrada_nao_vira_candidatura(self):
        import modules.candidaturas as cand_db
        import modules.inbox_monitor as inbox
        from test_inbox import ImapFalso, _email
        antes = len(cand_db.listar())
        novidades = inbox.verificar_respostas(fabrica=ImapFalso({"100": _email(self.LINKEDIN, "Ana Souza - Recrutadora publicou: vagas abertas no Mercado Exemplo",
                                                                              self.POST, self.data, "<n1@linkedin.com>")}))
        self.assertEqual(novidades, [])
        self.assertEqual(len(cand_db.listar()), antes)

    def test_as_falsas_que_ja_entraram_saem_do_funil_uma_vez(self):
        import modules.candidaturas as cand_db
        import modules.inbox_monitor as inbox
        falsa = cand_db.registrar_candidatura("link:https://linkedin.com", assunto="Cíntia Lucy M. e outras pessoas compartilham novidades no LinkedIn",
                                              vaga="Cíntia Lucy M. e outras pessoas compartilham novidades no LinkedIn", origem="E-mail da LinkedIn")
        cand_db.atualizar(falsa, status=cand_db.RESPONDEU)
        de_verdade = cand_db.registrar_candidatura("link:https://www.linkedin.com/jobs/view/123", assunto="Sua candidatura foi enviada para Mercado Exemplo",
                                                   vaga="Repositor", empresa="Mercado Exemplo", origem="E-mail da LinkedIn")
        do_whatsapp = cand_db.registrar_candidatura("rh@exemplo.com.br", assunto="Fulano publicou a vaga", vaga="Caixa", origem="WhatsApp (Rainha)")
        with mock.patch.object(inbox, "print_log") as log:
            self.assertEqual(inbox.consertar_notificacoes_sociais(), 1)
        self.assertIsNone(cand_db.obter(falsa))
        self.assertIsNotNone(cand_db.obter(de_verdade))
        self.assertIsNotNone(cand_db.obter(do_whatsapp))  # Só as registradas pelo e-mail de uma plataforma
        self.assertIn("notificações do LinkedIn", log.call_args.args[0])
        self.assertEqual(inbox.consertar_notificacoes_sociais(), 0)  # Uma vez só


GOLPE = ("Olá! 😊 Temos uma ótima notícia! 🎉 Seu currículo foi pré-aprovado para a vaga de Recepcionista. Seu processo seletivo foi encaminhado "
         "para a etapa online. 📲 Para prosseguir, entre em contato pelo Telegram: 👉 telegram.me/SetorExemplo 🔐 Código de seleção: X99. Ao entrar "
         "em contato, procure pela recrutadora Ana Exemplo e informe o seu código. 🍀 Boa sorte!")


class TestRespostaComCaraDeGolpe(unittest.TestCase):
    """Em 10/11/2026 o roteiro do golpe da vaga (a seleção levada para o Telegram, com código) virou 'Entrevista' e o robô respondeu sozinho."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.avisos = []
        aviso = mock.patch.object(notificacoes, "notificar", side_effect=lambda titulo, texto, **_: self.avisos.append((titulo, texto)))
        aviso.start()
        self.addCleanup(aviso.stop)

    def test_o_filtro_reconhece_a_selecao_no_telegram(self):
        import modules.filtro_golpe as filtro_golpe
        self.assertIn("leva a seleção para o Telegram", filtro_golpe.sinais_de_golpe(GOLPE))
        self.assertEqual(filtro_golpe.sinais_de_golpe("Vaga de vendedor na Loja Exemplo: currículo para rh@exemplo.com.br. Siga nosso canal: t.me/vagasexemplo"), [])
        self.assertEqual(filtro_golpe.sinais_de_golpe("Recebemos seu currículo para o processo seletivo. Entraremos em contato por e-mail."), [])

    def test_resposta_por_email_fica_respondeu_com_o_aviso(self):
        import modules.candidaturas as cand_db
        import modules.inbox_monitor as inbox
        config_mgr._current_config["classificar_respostas_com_ia"] = True
        with mock.patch.object(inbox.ia, "ia_configurada", return_value=True), \
                mock.patch.object(inbox, "classificar_resposta_ia", return_value=(cand_db.ENTREVISTA, "O recrutador convidou para a etapa online.")):
            status, resumo = inbox.classificar_resposta("Re: Vaga Recepção", GOLPE)
        self.assertEqual(status, cand_db.RESPONDEU)  # Nunca 'Entrevista': nada de convite nem de boa notícia
        self.assertTrue(resumo.startswith("⚠ Possível golpe (leva a seleção para o Telegram)"))
        self.assertIn("convidou", resumo)  # O resumo da IA continua, depois do aviso
        self.assertTrue(inbox.avisar_se_golpe("Odonto Exemplo", resumo, "<m1>"))
        self.assertEqual(self.avisos[-1][0], "⚠️ Possível golpe numa resposta")
        self.assertFalse(inbox.avisar_se_golpe("Loja", "O recrutador pediu a sua disponibilidade.", "<m2>"))

    def test_resposta_pelo_whatsapp_nao_vira_entrevista_nem_boa_noticia(self):
        from datetime import datetime
        import modules.candidaturas as cand_db
        import modules.vagas_whatsapp as vagas
        config_mgr._current_config.update(retorno_ativo=True)
        cid = cand_db.registrar_candidatura("whatsapp:61900004321", vaga="Recepcionista", empresa="Odonto Exemplo", origem="WhatsApp (Rainha)")
        novidade = vagas.registrar_resposta_do_recrutador(cand_db.obter(cid), GOLPE, datetime.now(), "whatsapp:3EB0GOLPE")
        self.assertEqual(novidade["status"], cand_db.RESPONDEU)
        self.assertIsNone(novidade["entrevista"])
        c = cand_db.obter(cid)
        self.assertEqual((c["status"], c["temperatura"]), (cand_db.RESPONDEU, 2))  # Fria: não sobe em O que fazer hoje
        self.assertFalse(any(t.startswith("🎉") for t, _ in self.avisos))
        self.assertTrue(any(t.startswith("⚠️ Possível golpe") for t, _ in self.avisos))
        self.assertEqual([r for r in cand_db.retornos_pendentes() if r["tipo"] == "boa_noticia"], [])  # Nada de 'Mãe, me chamaram!'

    def test_o_robo_nao_responde_sozinho(self):
        import modules.robo_respostas as robo
        situacao, motivo = robo._segurar_se_precisar(robo.ENVIANDO, "", GOLPE, config_mgr.get_config())
        self.assertEqual(situacao, robo.ESPERANDO)
        self.assertIn("cara de golpe", motivo)

    def test_a_de_hoje_e_corrigida_uma_vez(self):
        import modules.candidaturas as cand_db
        import modules.conversa_de_volta as volta
        import modules.inbox_monitor as inbox
        cid = cand_db.registrar_candidatura("rh@odonto.example", vaga="Recepção/atendimento", empresa="Odonto Exemplo", origem="WhatsApp (Rainha)")
        cand_db.alterar_status(cid, cand_db.ENTREVISTA, automatico=True)
        cand_db.atualizar(cid, temperatura=5, resposta_resumo="O recrutador convidou para a etapa online.")
        cand_db.robo_salvar(None, candidatura_id=cid, canal="E-mail", recebida_id="<golpe@odonto.example>", recebida_em=cand_db.agora(), mensagem=GOLPE,
                            resposta="Obrigado pelo retorno!", situacao="Enviada sozinha", categoria="entrevista")
        cand_db.retorno_salvar("boa_noticia", f"noticia:{cid}:Entrevista", "Mãe, aquela vaga me chamou pra entrevista!")
        outra = cand_db.registrar_candidatura("rh@loja.example", vaga="Caixa", empresa="Loja Exemplo")
        cand_db.alterar_status(outra, cand_db.ENTREVISTA, automatico=True)
        with mock.patch.object(inbox, "print_log") as log:
            self.assertEqual(inbox.consertar_golpes_nas_respostas(), 1)
        c = cand_db.obter(cid)
        self.assertEqual((c["status"], c["temperatura"]), (cand_db.RESPONDEU, 2))
        self.assertTrue(c["resposta_resumo"].startswith("⚠ Possível golpe"))
        self.assertTrue(any("possível golpe" in e["descricao"] for e in cand_db.eventos(cid)))  # Fica na linha do tempo
        self.assertEqual(cand_db.obter(outra)["status"], cand_db.ENTREVISTA)  # A entrevista de verdade não muda
        self.assertEqual([r for r in cand_db.retornos_pendentes() if r["tipo"] == "boa_noticia"], [])
        self.assertIn("cara de golpe", log.call_args.args[0])
        self.assertEqual(inbox.consertar_golpes_nas_respostas(), 0)  # Uma vez só


class TestRevisaoDa4213(unittest.TestCase):
    """4.21.3: o erro que o WhatsApp viu quando 'a janela foi fechada' vai para o log, e o 'digitando...' antigo sai de O que fazer hoje."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_digitando_antigo_sai_uma_vez(self):
        import modules.candidaturas as cand_db
        import modules.vagas_whatsapp as vagas
        cid = cand_db.registrar_candidatura("whatsapp:61900004321", vaga="Vendedor", origem="WhatsApp (Rainha)")
        digitando = cand_db.mensagem_incerta_salvar(cid, "3EB0D1", "61900004321", "digitando...", cand_db.agora(), "", "")
        de_verdade = cand_db.mensagem_incerta_salvar(cid, "3EB0D2", "61900004321", "Pode vir amanhã às 10h?", cand_db.agora(), "", "")
        with mock.patch.object(vagas, "print_log") as log:
            self.assertEqual(vagas.limpar_incertas_que_eram_status(), 1)
        self.assertIn("digitando", log.call_args.args[0])
        pendentes = [m["id"] for m in cand_db.mensagens_incertas_pendentes()]
        self.assertNotIn(digitando, pendentes)
        self.assertIn(de_verdade, pendentes)  # A mensagem de verdade continua para você decidir
        self.assertEqual(vagas.limpar_incertas_que_eram_status(), 0)  # Uma vez só

    def test_janela_fechada_anota_o_erro_que_o_chrome_deu(self):
        from selenium.common.exceptions import NoSuchWindowException
        driver = mock.Mock()
        driver.find_elements.return_value = [object()]  # O WhatsApp Web já está conectado (#pane-side)
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=lambda: driver, intervalo=0)
        with mock.patch.object(monitor, "verificar", side_effect=NoSuchWindowException("no such window: target window already closed")), \
                mock.patch.object(wpp, "_manter_pc_acordado"), mock.patch.object(monitor, "_cancelar_pendentes"), mock.patch.object(wpp, "print_log") as log:
            monitor.executar()
        self.assertTrue(monitor.janela_fechada)
        registrado = " ".join(str(c.args[0]) for c in log.call_args_list)
        self.assertIn("WhatsApp (diagnóstico): o Chrome respondeu NoSuchWindowException: no such window", registrado)

    def test_vagas_do_dia_das_agencias_vencem(self):
        from datetime import datetime, timedelta
        import modules.agencias_trabalhador as agencias
        import modules.candidaturas as cand_db
        import modules.vagas_whatsapp as vagas
        ha_seis_dias = (datetime.now() - timedelta(days=6)).strftime("%Y-%m-%d %H:%M:%S")
        antiga = cand_db.registrar_vaga_recebida(data_mensagem=ha_seis_dias, origem=agencias.ORIGEM, cargo="Repositor", decisao=vagas.PRESENCIAL)
        de_hoje = cand_db.registrar_vaga_recebida(data_mensagem=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), origem=agencias.ORIGEM, cargo="Caixa",
                                                  decisao=vagas.PRESENCIAL)
        de_outra_fonte = cand_db.registrar_vaga_recebida(data_mensagem=ha_seis_dias, origem="Rainha", cargo="Feirão", decisao=vagas.PRESENCIAL)
        self.assertEqual(agencias.dar_prazo_as_antigas(), 2)
        self.assertTrue(cand_db.obter_vaga_recebida(antiga)["prazo_texto"].startswith("vagas do dia "))
        self.assertEqual(vagas.marcar_perdidas_por_prazo(), 1)  # Só a de 6 dias atrás: o prazo de 3 dias passou
        self.assertEqual(cand_db.obter_vaga_recebida(antiga)["decisao"], vagas.PERDIDA)
        self.assertEqual(cand_db.obter_vaga_recebida(de_hoje)["decisao"], vagas.PRESENCIAL)
        self.assertEqual(cand_db.obter_vaga_recebida(de_outra_fonte)["prazo"] or "", "")  # Vaga de outra fonte não ganha prazo inventado
        self.assertEqual(agencias.dar_prazo_as_antigas(), 0)  # Uma vez só
        self.assertEqual(agencias.prazo_das_vagas(datetime(2026, 11, 4, 9, 0)), ("2026-11-09", "vagas do dia 04/11"))  # Quarta + 3 dias úteis: segunda


class TestPreencherSeusDados(unittest.TestCase):
    """4.21.3: em 10/11/2026 telefone, onde mora, pretensão, disponibilidade e data de nascimento estavam vazios, e o aviso só existia no
    'O que mudou'. Agora O que fazer hoje pede, e a janelinha salva o que você escrever."""
    def setUp(self):
        import tkinter
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        for chave in ("meu_telefone", "minha_regiao", "minha_pretensao", "minha_disponibilidade", "minha_data_nascimento", "meu_linkedin"):
            config_mgr._current_config[chave] = ""
        config_mgr._current_config["lembrar_seus_dados"] = True  # O ambiente de teste começa com o lembrete desligado
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def test_o_que_fazer_hoje_pede_o_que_falta(self):
        import modules.proximas_acoes as acoes
        acao, = [a for a in acoes.listar() if a["tipo"] == acoes.PREENCHER_DADOS]
        self.assertIn("telefone, onde você mora, pretensão salarial, disponibilidade, data de nascimento e endereço do seu LinkedIn", acao["detalhe"])
        self.assertEqual(acao["pagina"], "preencher_dados")
        config_mgr._current_config.update(meu_telefone="(61) 90000-1234", minha_regiao="Taguatinga", minha_pretensao="R$ 1.800",
                                          minha_disponibilidade="imediata", minha_data_nascimento="15/03/2004",
                                          meu_linkedin="https://www.linkedin.com/in/maria-silva")
        self.assertEqual([a for a in acoes.listar() if a["tipo"] == acoes.PREENCHER_DADOS], [])  # Tudo preenchido: a linha some

    def test_so_o_que_falta_aparece(self):
        import modules.proximas_acoes as acoes
        config_mgr._current_config.update(meu_telefone="(61) 90000-1234", minha_regiao="Taguatinga", minha_pretensao="R$ 1.800")
        acao, = [a for a in acoes.listar() if a["tipo"] == acoes.PREENCHER_DADOS]
        self.assertIn("Falta disponibilidade, data de nascimento e endereço do seu LinkedIn", acao["detalhe"])

    def test_a_janelinha_salva_e_confere_a_data(self):
        import modules.revisao_gui as revisao_gui
        terminou = mock.Mock()
        refs = revisao_gui.abrir_preencher_dados(self.root, ao_terminar=terminou, modal=False)
        self.assertEqual(set(refs["entradas"]), {"meu_telefone", "minha_regiao", "minha_pretensao", "minha_disponibilidade", "minha_data_nascimento",
                                                 "meu_linkedin"})
        refs["entradas"]["minha_regiao"].insert(0, "Taguatinga")
        refs["entradas"]["minha_data_nascimento"].insert(0, "31/02/2004")  # Não existe
        self.assertFalse(refs["salvar"]())
        self.assertIn("15/03/2004", refs["aviso"].cget("text"))
        self.assertEqual(config_mgr.get_config()["minha_regiao"], "")  # Nada foi salvo com a data errada
        refs["entradas"]["minha_data_nascimento"].delete(0, "end")
        refs["entradas"]["minha_data_nascimento"].insert(0, "15/03/2004")
        self.assertTrue(refs["salvar"]())
        self.assertEqual((config_mgr.get_config()["minha_regiao"], config_mgr.get_config()["minha_data_nascimento"]), ("Taguatinga", "15/03/2004"))
        self.assertEqual(config_mgr.get_config()["meu_telefone"], "")  # O que ficou em branco continua faltando
        terminou.assert_called_once()

    def test_a_janelinha_confere_o_endereco_do_linkedin(self):
        import modules.revisao_gui as revisao_gui
        refs = revisao_gui.abrir_preencher_dados(self.root, modal=False)
        refs["entradas"]["meu_linkedin"].insert(0, "Maria Silva no LinkedIn")
        self.assertFalse(refs["salvar"]())
        self.assertIn("linkedin.com/in/", refs["aviso"].cget("text"))
        self.assertEqual(config_mgr.get_config()["meu_linkedin"], "")
        refs["entradas"]["meu_linkedin"].delete(0, "end")
        refs["entradas"]["meu_linkedin"].insert(0, "https://www.linkedin.com/in/maria-silva-123/")
        self.assertTrue(refs["salvar"]())
        self.assertEqual(config_mgr.get_config()["meu_linkedin"], "https://www.linkedin.com/in/maria-silva-123/")

    def test_lembrete_desligado_nao_aparece(self):
        import modules.proximas_acoes as acoes
        config_mgr._current_config["lembrar_seus_dados"] = False
        self.assertEqual([a for a in acoes.listar() if a["tipo"] == acoes.PREENCHER_DADOS], [])

    def test_a_linha_abre_a_janelinha(self):
        import modules.central_gui as central_gui
        import modules.proximas_acoes as acoes
        acao, = [a for a in acoes.listar() if a["tipo"] == acoes.PREENCHER_DADOS]
        central_gui._refs["root"] = self.root
        self.addCleanup(central_gui._refs.pop, "root", None)
        with mock.patch.object(central_gui.revisao_gui, "abrir_preencher_dados") as abrir, mock.patch.object(central_gui, "_acao_selecionada", return_value=acao):
            central_gui.abrir_acao()
        abrir.assert_called_once()


class TestChromeDoWhatsAppQueFicouPreso(unittest.TestCase):
    """13/11/2026: a janela 'fechada' continuou viva, escondida, com o perfil do WhatsApp, e as 5 tentativas de abrir de novo falharam."""
    ERRO = "session not created: Chrome instance exited. Examine ChromeDriver verbose log to determine the cause."

    def test_reconhece_o_perfil_preso(self):
        self.assertTrue(wpp.perfil_preso(RuntimeError(self.ERRO)))
        self.assertTrue(wpp.perfil_preso(RuntimeError("unknown error: user data directory is already in use")))
        self.assertFalse(wpp.perfil_preso(RuntimeError("[WinError 4551] Uma política de Controle de Aplicativo bloqueou este arquivo")))
        self.assertIn("pare o WhatsApp e use Ferramentas > Reparar o app", wpp.explicar_erro_chrome(RuntimeError(self.ERRO)))  # E não 'SessionNotCreatedException'
        do_linkedin = wpp.explicar_erro_chrome(RuntimeError(self.ERRO), perfil="do LinkedIn")  # O robô do post usa o mesmo texto
        self.assertIn("perfil do LinkedIn", do_linkedin)
        self.assertNotIn("WhatsApp", do_linkedin)

    def test_fecha_o_chrome_esquecido_e_abre_na_hora(self):
        from selenium.common.exceptions import SessionNotCreatedException
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        driver = mock.Mock()
        criar = mock.Mock(side_effect=[SessionNotCreatedException(self.ERRO), driver])
        status = []
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=criar, ao_mudar_status=status.append)
        with mock.patch.object(wpp, "_fechar_chrome_esquecido", return_value=True) as fechar, mock.patch.object(wpp, "ESPERAS_PARA_ABRIR_MIN", (60,)), \
                mock.patch.object(monitor, "_abrir_a_pagina", return_value=False), mock.patch.object(wpp, "_manter_pc_acordado"):
            monitor.executar()  # A página 'não abre' de propósito: o teste só olha a abertura do Chrome
        self.assertEqual(criar.call_count, 2)  # De novo na hora, sem esperar a tentativa de 60 minutos
        fechar.assert_called_once()
        self.assertTrue(any("tinha ficado aberto, escondido" in s for s in status))

    def test_sem_chrome_esquecido_seguem_as_tentativas_de_sempre(self):
        from selenium.common.exceptions import SessionNotCreatedException
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        criar = mock.Mock(side_effect=SessionNotCreatedException(self.ERRO))
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=criar)
        with mock.patch.object(wpp, "_fechar_chrome_esquecido", return_value=False) as fechar, mock.patch.object(wpp, "ESPERAS_PARA_ABRIR_MIN", (0,)), \
                mock.patch.object(monitor, "_cancelar_pendentes"):
            monitor.executar()
        fechar.assert_called_once()  # Uma vez por abertura
        self.assertEqual(criar.call_count, 2)  # A primeira e a tentativa de sempre

    def test_so_o_chrome_com_o_perfil_do_app(self):
        import modules.manutencao as manutencao
        processos = [{"ProcessId": 11, "CommandLine": f'chrome.exe "--user-data-dir={os.path.abspath(wpp.PASTA_PERFIL)}" --remote-debugging-port=0'},
                     {"ProcessId": 12, "CommandLine": f'chrome.exe "--user-data-dir={os.path.abspath(wpp.PASTA_PERFIL)}" --type=renderer'},
                     {"ProcessId": 13, "CommandLine": 'chrome.exe --profile-directory="Default"'}]  # O seu Chrome
        with mock.patch.object(manutencao, "_processos_do_chrome", return_value=processos), mock.patch.object(manutencao, "_encerrar") as encerrar, \
                mock.patch.object(manutencao, "_quem_segura", return_value=[]), \
                mock.patch.object(wpp.time, "sleep"), mock.patch.object(wpp.sys, "platform", "win32"), mock.patch.object(wpp, "print_log"):
            self.assertTrue(wpp._fechar_chrome_esquecido())
        encerrar.assert_called_once_with([11])  # Só o processo principal do Chrome do app (a árvore dele cai junto)
        with mock.patch.object(manutencao, "_processos_do_chrome", return_value=processos[2:]), mock.patch.object(manutencao, "_encerrar") as encerrar, \
                mock.patch.object(manutencao, "_quem_segura", return_value=[]), mock.patch.object(wpp.sys, "platform", "win32"):
            self.assertFalse(wpp._fechar_chrome_esquecido())
        encerrar.assert_not_called()

    def test_acha_pelo_arquivo_de_trava_quando_a_linha_de_comando_vem_vazia(self):
        """Neste PC o Windows não deixa ler a linha de comando do Chrome (vem vazia): quem diz qual Chrome segura o perfil é o próprio Windows."""
        import modules.manutencao as manutencao
        processos = [{"ProcessId": 21, "CommandLine": None}, {"ProcessId": 22, "CommandLine": ""}, {"ProcessId": 23, "CommandLine": None}]
        with mock.patch.object(manutencao, "_processos_do_chrome", return_value=processos), mock.patch.object(manutencao, "_encerrar") as encerrar, \
                mock.patch.object(manutencao, "_quem_segura", return_value=[21, 77]) as quem_segura, \
                mock.patch.object(wpp.time, "sleep"), mock.patch.object(wpp.sys, "platform", "win32"), mock.patch.object(wpp, "print_log"):
            self.assertTrue(wpp._fechar_chrome_esquecido())
        quem_segura.assert_called_once_with(os.path.join(os.path.abspath(wpp.PASTA_PERFIL), "lockfile"))
        encerrar.assert_called_once_with([21])  # O 77 não é Chrome (um antivírus lendo o arquivo, por exemplo): nunca é fechado

    def test_o_reparo_nao_fecha_o_chrome_do_robo_do_linkedin_trabalhando(self):
        import modules.linkedin_automacao as linkedin
        import modules.manutencao as manutencao
        self.assertTrue(linkedin._rodando.acquire(blocking=False))
        self.addCleanup(linkedin._rodando.release)
        with mock.patch.object(manutencao.wpp, "monitoramento_ativo", return_value=False), mock.patch.object(manutencao, "chrome_preso") as procurar, \
                mock.patch.object(manutencao, "_encerrar") as encerrar:
            situacao, _, detalhe = manutencao._reparar_chrome()
        self.assertEqual(situacao, manutencao.AVISO)
        self.assertIn("robô do LinkedIn", detalhe)
        procurar.assert_not_called()
        encerrar.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32" and CHROME_INSTALADO, "Precisa do Windows e do Google Chrome")
    def test_o_windows_diz_qual_chrome_segura_o_perfil(self):
        """Com um Chrome de verdade (invisível, com um perfil temporário): o Windows aponta o Chrome que segura o perfil e, com ele fechado,
        mais ninguém. Nada é fechado à força aqui."""
        import modules.manutencao as manutencao
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        perfil = tempfile.mkdtemp(prefix="trava_")
        self.addCleanup(shutil.rmtree, perfil, ignore_errors=True)
        trava = os.path.join(perfil, manutencao.ARQUIVO_DE_TRAVA)
        driver = wpp.criar_driver(perfil, headless=True)
        try:
            segura = manutencao._quem_segura(trava)
            self.assertEqual(len(segura), 1)
            self.assertEqual(manutencao.chrome_preso((perfil,)), segura)  # E ele está na lista dos processos do Chrome
        finally:
            driver.quit()
        for _ in range(20):  # O Chrome pode levar um instante para soltar o perfil
            if not manutencao._quem_segura(trava):
                break
            time.sleep(0.25)
        self.assertEqual(manutencao._quem_segura(trava), [])


class TestEmailQueCaiNoMeioNaoSaiDuasVezes(unittest.TestCase):
    """A conexão caiu durante o envio: se o Gmail já tinha aceitado, o e-mail está nos seus Enviados e não sai de novo."""
    def setUp(self):
        import smtplib
        from test_fila_e_prioridade import _SmtpInstavel
        import modules.email_manager as email_mgr
        self.smtplib, self._SmtpInstavel, self.email_mgr = smtplib, _SmtpInstavel, email_mgr
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        esperas = mock.patch.object(email_mgr, "ESPERAS_REENVIO_SEG", (0, 0))
        esperas.start()
        self.addCleanup(esperas.stop)
        self.dados = {"email_usuario": "eu@gmail.com", "email_senha": "x", "curriculo_path": self.ambiente.curriculo,
                      "_nome_perfil": "Teste", "seu_nome_completo": "Maria Silva", "seu_primeiro_nome": "Maria"}

    def _enviar(self, smtp, ja_saiu):
        with mock.patch.object(self.email_mgr, "_abrir_smtp", return_value=smtp), \
                mock.patch.object(self.email_mgr, "_ja_saiu", side_effect=ja_saiu) as conferir:
            resultado = self.email_mgr.enviar_mensagem(self.dados, "rh@empresa.com.br", "Assunto", "Corpo", "Modelo")
        return resultado, conferir

    def test_ja_estava_nos_enviados_nao_manda_de_novo(self):
        smtp = self._SmtpInstavel(1, self.smtplib.SMTPServerDisconnected("Connection unexpectedly closed"))
        (ok, detalhe, message_id), conferir = self._enviar(smtp, lambda dados, mid: True)
        self.assertEqual((ok, detalhe), (True, "Enviado"))
        self.assertEqual(smtp.enviados, [])  # Só a tentativa que caiu: nenhuma segunda cópia
        self.assertEqual(conferir.call_args.args[1], message_id)  # Conferiu o mesmo Message-ID

    def test_nao_estava_nos_enviados_tenta_de_novo(self):
        smtp = self._SmtpInstavel(1, ConnectionResetError("conexão caiu"))
        (ok, _, _), conferir = self._enviar(smtp, lambda dados, mid: False)
        self.assertTrue(ok)
        self.assertEqual(len(smtp.enviados), 1)
        conferir.assert_called_once()

    def test_servidor_que_pediu_para_esperar_nao_confere(self):
        smtp = self._SmtpInstavel(1, self.smtplib.SMTPResponseException(451, b"Try again later"))  # O servidor recusou: nada saiu
        (ok, _, _), conferir = self._enviar(smtp, lambda dados, mid: True)
        self.assertTrue(ok)
        self.assertEqual(len(smtp.enviados), 1)
        conferir.assert_not_called()

    def test_conexao_que_nem_abriu_nao_confere(self):
        smtp = self._SmtpInstavel(0, None)
        aberturas = [ConnectionRefusedError("sem internet"), smtp]

        def abrir(_dados):
            proxima = aberturas.pop(0)
            if isinstance(proxima, Exception):
                raise proxima
            return proxima
        with mock.patch.object(self.email_mgr, "_abrir_smtp", side_effect=abrir), mock.patch.object(self.email_mgr, "_ja_saiu") as conferir:
            ok, _, _ = self.email_mgr.enviar_mensagem(self.dados, "rh@empresa.com.br", "Assunto", "Corpo", "Modelo")
        self.assertTrue(ok)
        conferir.assert_not_called()  # A mensagem nem começou a ir


class TestConviteDeEntrevistaNoAnuncio(unittest.TestCase):
    """13/11/2026: a recrutadora mandou direto no WhatsApp a vaga com 'ENTREVISTA: 16/11 (SEGUNDA) às 09:30 - Procurar por ...', o endereço
    e 'Confirme sua participação'. Sem IA (o Gemini estava fora), a vaga virou 'Sem contato'; e a entrevista sugerida sairia às 13h, a hora
    em que o turno acaba. (Anúncio inventado, no mesmo formato.)"""
    ANUNCIO = ("VAGA: AUXILIAR DE LOGÍSTICA\n\nSalário: R$ 1.700,00 + VT + VA\n\nHorário: Seg e quinta: 04:00 às 13:00.\n"
               "Terça a sábado: 05:00 às 13:00.\n\nEMPRESA: Hortifruti Boa Safra\n\n"
               "ENTREVISTA: 16/11 (SEGUNDA) às 09:30 - Procurar por Ana, do RH.\n\n"
               "LOCAL DO TRABALHO: SAAN - Quadra 01 Lote 100 - Próximo à rodoviária.\n\nConfirme sua participação e boa sorte!\nAna | RH Boa Safra.")

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_sem_ia_vira_ir_a_entrevista_com_o_endereco_e_a_hora(self):
        import modules.vagas_whatsapp as vagas
        vaga, = vagas.analisar_localmente(self.ANUNCIO)
        self.assertEqual(vagas.canal_da_vaga(vaga), "presencial")
        self.assertIn("Quadra 01 Lote 100", vaga["endereco"])
        self.assertIn("16/11", vaga["horario"])
        self.assertIn("09:30", vaga["horario"])
        self.assertNotIn("04:00", vaga["horario"])  # O horário do turno não é o da entrevista
        self.assertTrue(vagas._motivo_presencial(vaga).startswith("Ir à entrevista: "))

    def test_convite_numa_linha_so_usa_a_hora_da_entrevista(self):
        """05/11/2026: o convite veio numa linha só, com o horário de trabalho antes da entrevista (convite inventado, no mesmo formato)."""
        import modules.vagas_whatsapp as vagas
        convite = ("Olá! Sou Bia, do processo seletivo para a vaga de Atendente SDR. Recebemos seu currículo. Horário: segunda a sexta, das "
                   "12h30 às 21h30. Você tem disponibilidade para uma entrevista amanhã, 14/11, às 10h? Caso tenha interesse, confirme por aqui.")
        instrucoes = vagas.instrucoes_presenciais(convite)
        self.assertIn("às 10h", instrucoes["horario"])
        self.assertIn("14/11", instrucoes["horario"])
        self.assertNotIn("12h30", instrucoes["horario"])
        comparecer = vagas.instrucoes_presenciais("Das 8h às 12h, compareça na Rua 10, loja 3.\nAtendimento até 17h.")
        self.assertEqual(comparecer["horario"], "Das 8h às 12h")  # Sem nada depois do pedido: a linha inteira, como antes

    def test_com_e_mail_continua_por_e_mail(self):
        import modules.vagas_whatsapp as vagas
        vaga, = vagas.analisar_localmente("Vaga de Repositor. Envie o currículo para rh@mercadobom.com.br. Entrevistas em 20/11.")
        self.assertEqual(vagas.canal_da_vaga(vaga), "email")

    def test_a_entrevista_sugerida_e_a_da_linha_da_entrevista(self):
        import modules.entrevistas as entrevistas
        from datetime import date, datetime as dt, time as hora
        agora = dt(2026, 11, 13, 8, 0)
        self.assertEqual(entrevistas.sugerir_data(self.ANUNCIO, agora), (date(2026, 11, 16), hora(9, 30)))
        self.assertEqual(entrevistas.sugerir_data("Entrevista dia 20/11\nPode vir às 14h?", agora), (date(2026, 11, 20), hora(14, 0)))
        convite = ("Sou Bia, do processo seletivo. Gostaríamos de convidar você para uma entrevista. Horário: segunda a sexta, das 12h30 às "
                   "21h30. Você tem disponibilidade para uma entrevista amanhã, 14/11, às 10h?")  # Numa linha só, como em 05/11/2026
        self.assertEqual(entrevistas.sugerir_data(convite, agora), (date(2026, 11, 14), hora(10, 0)))
        self.assertEqual(entrevistas.sugerir_data("Dia 20/11 às 10h teremos a entrevista.", agora), (date(2026, 11, 20), hora(10, 0)))
        self.assertEqual(entrevistas.sugerir_data("Nosso bate-papo está confirmado para QUINTA (19/11) às 13:00h, via Teams.", agora),
                         (date(2026, 11, 19), hora(13, 0)))  # Sem a palavra 'entrevista': o texto todo, como sempre


class TestPorNadaNaoPedeResposta(BaseDoRobo):
    """12/11/2026: a recrutadora escreveu só 'Por nada' e o app avisou 'a resposta está pronta', sem resposta nenhuma (a IA, com razão, não
    escreveu nada)."""
    def setUp(self):
        super().setUp()
        self.id = cand_db.registrar_candidatura("rh@lojaboa.com.br", assunto="Candidatura - Atendente", remetente="eu@gmail.com",
                                                message_id="<cv9@gmail.com>", empresa="Loja Boa", vaga="Atendente")
        self.smtp = SmtpFalso()
        smtp = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        smtp.start()
        self.addCleanup(smtp.stop)

    def _responder(self, texto, recebida_id="<r9@lojaboa.com.br>"):
        return robo.responder(robo.EMAIL, cand_db.obter(self.id), texto, recebida_id, de="rh@lojaboa.com.br", assunto="Re: Candidatura - Atendente",
                              referencias="<cv9@gmail.com>")

    def test_o_que_so_encerra_a_conversa(self):
        for texto in ("Por nada", "Por nada! 😊", "De nada.", "Ok", "Obrigada!", "👍", "Certo, obrigada.", "Disponha", "Até mais!",
                      "Tenha um ótimo dia!", "Imagina 🙏"):
            self.assertTrue(robo.so_encerra_a_conversa(texto), texto)
        for texto in ("Ok?", "Por nada! Te espero amanhã às 9h", "Bom dia", "Pode me mandar o currículo em PDF?", "",
                      "Obrigada! Qual a sua pretensão salarial?", "De nada, boa sorte no processo"):
            self.assertFalse(robo.so_encerra_a_conversa(texto), texto)

    def test_por_nada_nem_vai_para_a_ia_nem_vira_aviso(self):
        linha = self._responder("Por nada")
        self.assertEqual((linha["situacao"], linha["motivo"]), (robo.SEM_RESPOSTA, robo.MOTIVO_DO_ENCERRAMENTO))
        self.assertEqual(self.pedidos, [])  # Nem gastou a IA
        self.assertEqual(self.avisos, [])
        self.assertEqual(self.smtp.enviados, [])
        self.assertIsNone(self._responder("Por nada"))  # A mesma mensagem não é tratada duas vezes

    def test_sem_resposta_escrita_o_aviso_nao_diz_que_esta_pronta(self):
        self.leituras = [_analise(resposta="", categoria="pergunta", precisa_de_voce="Diga a sua pretensão salarial.")]
        linha = self._responder("Qual a sua pretensão salarial?")
        self.assertEqual(linha["situacao"], robo.ESPERANDO)
        (titulo, texto), = self.avisos
        self.assertEqual(titulo, "💬 Loja Boa respondeu: responda você")
        self.assertNotIn("Resposta pronta", texto)
        self.assertIn("Diga a sua pretensão salarial.", texto)


if __name__ == "__main__":
    unittest.main()
