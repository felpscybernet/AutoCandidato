"""4.19.0: o que o uso real de 09/11/2026 mostrou e o que faltava das sugestões das IAs.
- assunto pedido pelo anúncio com o seu nome no lugar de '+ seu nome' (e espera você quando pede '+ seu curso');
- conferência do cargo citado com outras palavras; Chrome bloqueado por um tempo pelo Windows;
- idade que a IA chutou; 'digitando...' que virou mensagem; site que recusa o app;
- atalho do Windows, microfone e voz no treino, 'O que a IA vê' e a fotografia pedida do WhatsApp;
- e-mail já lido que não era com você não é baixado de novo a cada conferência;
- resposta do robô que o app fechou no meio do envio volta para você (e nenhuma sai duas vezes);
- a mensagem de volta para quem manda as vagas e o follow-up não saem duas vezes com dois cliques;
- parar o WhatsApp durante a espera para abrir o Chrome avisa o que ficou na fila;
- entrevista que passou ainda 'a confirmar' vira 'Como foi a entrevista?';
- WhatsApp com a janela do Chrome fechada abre de novo quando você está longe do PC, e sem internet ao abrir ele tenta de novo."""
import os
import sys
import tempfile
import threading
import tkinter
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_inbox import ImapFalso, _email
from test_leitor_de_links import _Resposta

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.checklist_envio as checklist
import modules.config_manager as config_mgr
import modules.inbox_monitor as inbox
import modules.leitor_de_links as leitor
import modules.post_navegador as robo_post
import modules.robo_respostas as robo
import modules.utils as utils
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp


class TestAssuntoPedido(unittest.TestCase):
    NOME = "Maria Silva Souza"

    def test_marcas_viram_o_seu_nome_e_o_cargo(self):
        casos = {"Vaga Recepção + seu nome": "Vaga Recepção - Maria Silva Souza",  # O que saiu ao pé da letra em 09/11
                 "Seu nome - Vaga Recepção": "Maria Silva Souza - Vaga Recepção",
                 "[Nome da vaga] - [Seu nome]": "Recepção - Maria Silva Souza",
                 "VAGA RECEPÇÃO + NOME": "VAGA RECEPÇÃO - Maria Silva Souza",
                 "Recepção (nome completo)": "Recepção - Maria Silva Souza",
                 "Nome da vaga de interesse": "Recepção",
                 "vaga pretendida": "Recepção",
                 "Auxiliar de Estoque": "Auxiliar de Estoque",
                 "Vaga – Suporte Técnico de TI": "Vaga – Suporte Técnico de TI"}
        for pedido, esperado in casos.items():
            self.assertEqual(utils.preencher_assunto_pedido(pedido, self.NOME, "Recepção"), esperado, pedido)
        self.assertEqual(utils.preencher_assunto_pedido("", self.NOME), "")

    def test_o_que_so_voce_sabe_fica_marcado(self):
        self.assertEqual(utils.marcas_que_sobraram(utils.preencher_assunto_pedido("ESTÁGIO MARKETING + seu curso", self.NOME)), ["seu curso"])
        self.assertEqual(utils.marcas_que_sobraram("Vaga Recepção - Maria Silva Souza"), [])

    def test_email_sai_com_o_nome_e_a_conferencia_nao_barra(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        perfil = {"seu_nome_completo": "Maria Silva", "curriculo_path": ambiente.curriculo}
        vaga = {"cargo": "Recepção/atendimento", "assunto_pedido": "Vaga Recepção + seu nome", "email": "rh@clinica.com.br", "texto": "Envie para rh@clinica.com.br"}
        with mock.patch.object(vagas.ia, "ia_configurada", return_value=False):
            assunto, corpo, _ = vagas.montar_email(vaga, perfil, "")
        self.assertEqual(assunto, "Vaga Recepção - Maria Silva")
        achados = checklist.conferir("email", vaga, perfil, assunto, "Tenho interesse na vaga de recepção e atendimento.")
        self.assertEqual(checklist.criticos(achados), [])
        self.assertFalse(any("não cita o cargo" in texto for _, texto in achados))  # 'recepção e atendimento' cita 'Recepção/atendimento'

    def test_marca_que_so_voce_sabe_segura_o_envio_ate_voce_revisar(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        perfil = {"seu_nome_completo": "Maria Silva", "curriculo_path": ambiente.curriculo}
        vaga = {"cargo": "Estágio Marketing", "assunto_pedido": "ESTÁGIO MARKETING + seu curso", "email": "rh@agencia.com.br", "texto": "rh@agencia.com.br"}
        criticos = checklist.criticos(checklist.conferir("email", vaga, perfil, "ESTÁGIO MARKETING + seu curso", "Estágio em marketing"))
        self.assertTrue(any("seu curso" in c and "só você sabe" in c for c in criticos))
        revisado = checklist.conferir("email", vaga, perfil, "ESTÁGIO MARKETING - Publicidade", "Estágio em marketing")
        self.assertEqual(checklist.criticos(revisado), [])  # Você escreveu o curso na revisão: pode ir

    def test_cargo_citado_com_outras_palavras(self):
        self.assertTrue(checklist._cita_o_cargo("Recepção/atendimento", "vaga de recepção e atendimento"))
        self.assertTrue(checklist._cita_o_cargo("Auxiliar de Supervisão (Área Administrativa e Comercial)", "a vaga de auxiliar de supervisão"))
        self.assertTrue(checklist._cita_o_cargo("Auxiliar de Almoxorifado", "a vaga de auxiliar de almoxarifado"))  # Erro de digitação do anúncio
        self.assertFalse(checklist._cita_o_cargo("Motorista", "a vaga de recepção"))


class ErroDoWindows(OSError):
    pass


class TestChromeBloqueadoPorUmTempo(unittest.TestCase):
    """Em 09/11/2026 o Controle Inteligente de Aplicativos bloqueou o ChromeDriver das 12h27 às 14h49 (WinError 4551)."""

    def _bloqueio(self):
        erro = ErroDoWindows("[WinError 4551] Uma política de Controle de Aplicativo bloqueou este arquivo")
        erro.winerror = 4551
        return erro

    def test_explicacao_e_nova_tentativa(self):
        self.assertTrue(wpp.chrome_bloqueado_pelo_windows(self._bloqueio()))
        self.assertIn("Controle Inteligente", wpp.explicar_erro_chrome(self._bloqueio()))
        self.assertTrue(wpp.vale_tentar_abrir_de_novo(self._bloqueio()))
        self.assertFalse(wpp.vale_tentar_abrir_de_novo(RuntimeError("unknown error: cannot find Chrome binary")))

    def test_whatsapp_tenta_abrir_de_novo_e_so_depois_desiste(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        criar = mock.Mock(side_effect=self._bloqueio())
        status = []
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=criar, ao_mudar_status=status.append)
        with mock.patch.object(wpp, "ESPERAS_PARA_ABRIR_MIN", (0, 0)), mock.patch.object(monitor, "_cancelar_pendentes") as cancelar:
            monitor.executar()
        self.assertEqual(criar.call_count, 3)  # A primeira e mais duas tentativas
        self.assertTrue(any("Tento de novo em 0 min" in s for s in status))
        self.assertTrue(status[-1].startswith("não foi possível abrir o Chrome"))
        cancelar.assert_called_once()  # A fila só é cancelada quando o app desiste

    def test_parado_desiste_na_hora(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        parar = threading.Event()
        parar.set()
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, parar, criar_driver=mock.Mock(side_effect=self._bloqueio()))
        with mock.patch.object(monitor, "_cancelar_pendentes") as cancelar:
            monitor.executar()
        cancelar.assert_called_once()  # Parado: desiste na hora

    def test_parado_durante_a_espera_avisa_o_que_ficou(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        parar, status = threading.Event(), []
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, parar, criar_driver=mock.Mock(side_effect=self._bloqueio()),
                                      ao_mudar_status=status.append)

        def voce_parou(segundos):
            parar.set()
            return True
        with mock.patch.object(parar, "wait", side_effect=voce_parou), mock.patch.object(monitor, "_cancelar_pendentes") as cancelar:
            monitor.executar()
        cancelar.assert_called_once()  # A fila não fica 'Na fila' até reabrir o app: cada envio recebe o aviso
        self.assertEqual(status[-1], "parado.")

    def test_post_automatico_nao_gasta_tentativa_quando_o_chrome_nem_abre(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        robo_que_nao_abre = lambda: robo_post.RoboDoPost(criar_driver=mock.Mock(side_effect=self._bloqueio()))
        self.assertIsNone(robo_post.publicar("Texto", clicar=True, criar_robo=robo_que_nao_abre))  # O post_automatico tenta na próxima, sem contar
        situacao, motivo = robo_post.publicar("Texto", clicar=False, criar_robo=robo_que_nao_abre)
        self.assertEqual(situacao, robo_post.NAO)
        self.assertIn("o Chrome não abriu", motivo)
        self.assertTrue(robo_post.linkedin_automacao._rodando.acquire(blocking=False))  # O Chrome do robô ficou livre
        robo_post.linkedin_automacao._rodando.release()


class TestIdadeQueAIAChutou(unittest.TestCase):
    """09/11/2026: 'pode nos informar sua idade?' e o robô escreveu 'Tenho 22 anos' sem a data de nascimento em lugar nenhum."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_idade_pela_data_de_nascimento(self):
        hoje = date(2026, 11, 9)
        for texto, anos in (("15/03/2004", 22), ("2004-03-15", 22), ("09/11/2004", 22), ("10/11/2004", 21), ("31/02/2004", None), ("", None)):
            self.assertEqual(robo.idade_em_anos({"minha_data_nascimento": texto}, hoje=hoje), anos, texto)

    def test_sem_a_data_a_idade_vira_campo_para_voce(self):
        analise = {"resposta": "Boa tarde. Tenho 22 anos. Fico à disposição.", "precisa_de_voce": ""}
        corrigida = robo.sem_idade_inventada(analise, "Boa tarde amigo, pode nos informar sua idade?", {"minha_data_nascimento": ""})
        self.assertEqual(corrigida["resposta"], "Boa tarde. Tenho {sua_idade} anos. Fico à disposição.")
        self.assertIn("sua idade", corrigida["precisa_de_voce"])
        problemas = robo.problemas_da_resposta(corrigida["resposta"], robo.WHATSAPP, "")
        self.assertTrue(any("campo sem preencher" in p for p in problemas))  # Não sai sozinha, e a tela pede para preencher

    def test_com_a_data_a_idade_entra_nos_seus_dados(self):
        cfg = {**config_mgr.get_config(), "minha_data_nascimento": "15/03/2004"}
        analise = {"resposta": "Tenho 22 anos.", "precisa_de_voce": ""}
        self.assertEqual(robo.sem_idade_inventada(analise, "Qual a sua idade?", cfg), analise)
        self.assertIn("- Idade: ", robo.seus_dados({"seu_nome_completo": "Maria Silva"}, cfg))
        self.assertEqual(robo.sem_idade_inventada(analise, "Pode mandar o currículo?", {"minha_data_nascimento": ""}), analise)  # Não perguntaram


class TestDigitandoNaoEMensagem(unittest.TestCase):
    def test_status_da_conversa(self):
        for texto in ("digitando...", "Digitando…", "gravando áudio...", "typing...", "‪digitando...‬"):
            self.assertTrue(wpp.e_status_da_conversa(texto), texto)
        for texto in ("Olá, tudo bem?", "Estou digitando o endereço para você", ""):
            self.assertFalse(wpp.e_status_da_conversa(texto), texto)

    def test_mensagem_sem_texto_fica_no_app_sem_aviso_no_celular(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        c = cand_db.obter(cand_db.registrar_candidatura("whatsapp:61900001111", vaga="Vendedor", followup_desativado=True))
        with mock.patch.object(vagas.notificacoes, "notificar") as notificar:
            self.assertTrue(vagas.registrar_autor_incerto(c, {"id": "AAA1", "texto": "", "data": datetime.now()}))
            notificar.assert_not_called()
            self.assertTrue(vagas.registrar_autor_incerto(c, {"id": "AAA2", "texto": "Pode vir amanhã?", "data": datetime.now()}))
            notificar.assert_called_once()


class TestSiteQueRecusaOApp(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_depois_de_um_403_o_site_espera_um_dia(self):
        link = "https://www.vagas.com.br/vagas-em-brasilia"
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta("", status=403, url=link)) as baixar, mock.patch.object(leitor, "print_log") as log:
            self.assertIsNone(leitor.baixar(link))
            self.assertIsNone(leitor.baixar(link))
            self.assertIsNone(leitor.baixar("https://www.vagas.com.br/outra"))  # O site todo espera
        self.assertEqual(baixar.call_count, 1)
        self.assertEqual(sum("recusando o app" in c.args[0] for c in log.call_args_list), 1)  # Uma linha no log, não uma a cada 3 horas
        self.assertTrue(leitor.site_recusando(link))
        self.assertFalse(leitor.site_recusando(link, agora=datetime.now() + timedelta(hours=leitor.HORAS_DEPOIS_DE_RECUSA + 1)))
        with mock.patch.object(leitor.requests, "get", return_value=_Resposta("", status=404, url="https://www.outro.com.br/x")):
            self.assertIsNone(leitor.baixar("https://www.outro.com.br/x"))
        self.assertFalse(leitor.site_recusando("https://www.outro.com.br/x"))  # Página que não existe não é recusa


@unittest.skipUnless(sys.platform == "win32", "atalho do Windows")
class TestAtalhoDoWindows(unittest.TestCase):
    def test_atalho_chama_a_captura_e_desliga(self):
        import ctypes
        import modules.atalho_global as atalho
        self.addCleanup(atalho.encerrar)
        apertou = threading.Event()
        with mock.patch.object(atalho, "na_ui", side_effect=lambda f: f()):
            if not atalho.iniciar(apertou.set):
                self.skipTest("o atalho já é usado por outro programa neste computador")
            self.assertTrue(atalho.ativo())
            ctypes.windll.user32.PostThreadMessageW(atalho._estado["thread_id"], atalho.WM_HOTKEY, atalho.ID_DO_ATALHO, 0)
            self.assertTrue(apertou.wait(5))
        atalho.encerrar()
        self.assertFalse(atalho.ativo())
        self.assertIsNone(atalho._estado["thread"])


class TestMicrofoneEVoz(unittest.TestCase):
    """Nos testes nada é gravado de verdade: o gravador do Windows é falso."""

    def test_grava_e_salva_num_wav(self):
        import modules.microfone as microfone
        comandos = []
        pasta = tempfile.mkdtemp(prefix="microfone_")
        self.addCleanup(lambda: os.rmdir(pasta))
        microfone.comecar_gravacao(mci=comandos.append)
        caminho = microfone.parar_gravacao(mci=comandos.append, pasta=pasta)
        self.assertTrue(caminho.endswith(".wav") and caminho.startswith(pasta))
        self.assertEqual([c.split()[0] for c in comandos], ["close", "open", "set", "set", "set", "set", "set", "record", "stop", "save", "close"])
        self.assertIn("samplespersec 16000", " ".join(comandos))

    def test_voz_le_o_texto_com_acentos(self):
        import modules.microfone as microfone
        abrir = mock.Mock()
        microfone.falar("Fale sobre você e a sua experiência", abrir=abrir)
        args, kwargs = abrir.call_args
        self.assertEqual(args[0][0], "powershell")
        self.assertEqual(kwargs["env"]["AUTOCANDIDATO_FALAR"], "Fale sobre você e a sua experiência")  # Por variável: sem problema de acento

    def test_no_treino_a_gravacao_e_transcrita_e_apagada(self):
        import modules.microfone as microfone
        import modules.treino_falado as treino_falado
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        c = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", empresa="Loja Boa")
        audio = os.path.join(tempfile.mkdtemp(prefix="treino_"), "resposta.wav")
        self.addCleanup(lambda: os.rmdir(os.path.dirname(audio)))
        open(audio, "wb").write(b"RIFF")
        treino = cand_gui.abrir_treino(c, modal=False)
        with mock.patch.object(microfone, "comecar_gravacao") as comecar, mock.patch.object(microfone, "parar_gravacao", return_value=audio), \
                mock.patch.object(treino_falado, "transcrever", return_value=("Eu atendia os clientes no caixa.", 5)), \
                mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda f: f()), mock.patch.object(cand_gui, "na_ui", side_effect=lambda f, *a: f(*a)):
            treino["gravar"]()
            comecar.assert_called_once()
            self.assertEqual(treino["botao_gravar"].cget("text"), "⏹ Parar e transcrever")
            treino["gravar"]()
        self.assertIn("atendia os clientes", treino["resposta"].get("1.0", "end"))
        self.assertFalse(os.path.exists(audio))  # O áudio não fica guardado
        with mock.patch.object(microfone, "falar", return_value=None) as falar:
            treino["ouvir_pergunta"]()
        falar.assert_called_once()
        treino["dialogo"].destroy()


class TestOQueAIAVeEFotografia(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def test_o_que_a_ia_ve(self):
        import modules.laboratorio_gui as laboratorio_gui
        janela = laboratorio_gui.abrir_o_que_a_ia_ve(self.root)
        janela["entrada"].insert("1.0", "Oi Maria Silva, mande para rh@lojaboa.com.br ou (61) 90000-4321")
        janela["mostrar"]()
        texto = janela["saida"].get("1.0", "end")
        self.assertIn("Oi [MEU_NOME], mande para [EMAIL_1] ou [TEL_1]", texto)
        self.assertIn("[EMAIL_1] = rh@lojaboa.com.br", texto)
        janela["dialogo"].destroy()

    def test_fotografia_pedida_sai_na_volta_do_monitor(self):
        import modules.laboratorio_gui as laboratorio_gui
        with mock.patch.object(wpp, "_monitor_atual", None), mock.patch.object(laboratorio_gui.messagebox, "showinfo") as aviso:
            self.assertFalse(laboratorio_gui.fotografar_whatsapp(self.root))
        aviso.assert_called_once()
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock())
        monitor.driver = mock.Mock()
        with mock.patch.object(wpp, "_monitor_atual", monitor), mock.patch.object(laboratorio_gui.tema, "mostrar_toast"):
            self.assertTrue(laboratorio_gui.fotografar_whatsapp(self.root))
        self.assertTrue(monitor.pedido_de_fotografia)
        with mock.patch.object(wpp.fotografia, "fotografar", return_value="diagnosticos/x.html") as fotografar:
            monitor._fotografar_se_pediram()
            monitor._fotografar_se_pediram()
        fotografar.assert_called_once()  # Um pedido, uma fotografia
        self.assertFalse(monitor.pedido_de_fotografia)


class ImapQueConta(ImapFalso):
    """Anota cada e-mail que teve o texto baixado (e pode falhar o download, como numa conexão ruim)."""
    def __init__(self, mensagens):
        super().__init__(mensagens)
        self.textos_baixados = []
        self.falhar_texto = False

    def uid(self, comando, *args):
        if comando == "FETCH" and "HEADER.FIELDS" not in args[1]:
            self.textos_baixados += args[0].split(",")
            if self.falhar_texto:
                return "NO", [b"falhou"]
        return super().uid(comando, *args)


class TestEmailLidoNaoEBaixadoDeNovo(unittest.TestCase):
    """Revisão de 09/11/2026: os e-mails dos sites que não falam de inscrição (alerta de vagas, novidade) e os de assunto de seleção que
    não citam você voltavam a ser baixados inteiros a cada 30 minutos (25 a 37 e-mails por conferência)."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        cand_db.registrar_candidatura("rh@acme.com.br", assunto="Vaga Dev", remetente="eu@gmail.com",
                                      data=(datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"))
        ontem = datetime.now() - timedelta(days=1)
        self.servidor = ImapQueConta({
            "20": _email("naoresponda@gupy.io", "Novas vagas que combinam com você", "Confira as vagas abertas desta semana.", ontem, "<alerta@gupy.io>"),
            "21": _email("contato@empresa-x.com.br", "Processo seletivo aberto", "Temos vagas para diversas áreas.", ontem, "<sel@empresa-x.com.br>"),
        })

    def tearDown(self):
        self.ambiente.encerrar()

    def test_o_texto_e_baixado_uma_vez_so(self):
        self.assertEqual(inbox.verificar_respostas(fabrica=self.servidor), [])
        self.assertEqual(sorted(self.servidor.textos_baixados), ["20", "21"])
        self.servidor.textos_baixados.clear()
        self.assertEqual(inbox.verificar_respostas(fabrica=self.servidor), [])
        self.assertEqual(self.servidor.textos_baixados, [])  # Os dois já foram lidos e não eram com você

    def test_download_que_falhou_e_tentado_de_novo(self):
        self.servidor.falhar_texto = True
        inbox.verificar_respostas(fabrica=self.servidor)
        self.servidor.falhar_texto = False
        self.servidor.textos_baixados.clear()
        inbox.verificar_respostas(fabrica=self.servidor)
        self.assertEqual(sorted(self.servidor.textos_baixados), ["20", "21"])

    def test_noticia_da_inscricao_continua_valendo(self):
        ontem = datetime.now() - timedelta(days=1)
        self.servidor.mensagens["22"] = _email("naoresponda@gupy.io", "Sua candidatura avançou",
                                               "Você passou para a etapa de entrevista da vaga de Caixa na Loja Boa.", ontem, "<etapa@gupy.io>")
        novidades = inbox.verificar_respostas(fabrica=self.servidor)
        self.assertEqual([n["status"] for n in novidades], [cand_db.ENTREVISTA])
        self.assertFalse(inbox.ja_visto("<etapa@gupy.io>"))  # Ficou registrada como resposta, não como 'visto'
        self.assertTrue(inbox.ja_visto("<alerta@gupy.io>"))


class TestRespostaQueFicouNoMeioDoEnvio(unittest.TestCase):
    """Revisão de 09/11/2026: a resposta do robô que ficou 'Enviando' ou 'Na fila do WhatsApp' quando o app fechou sumia da lista para
    sempre (nunca saía). E a mesma resposta podia sair duas vezes com a aprovação pelo celular e o clique no app quase juntos."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.cid = cand_db.registrar_candidatura("rh@acme.com.br", assunto="Vaga Dev", remetente="eu@gmail.com")
        self.avisos = []
        aviso = mock.patch.object(robo, "_avisar_esperando", lambda linha, candidatura: self.avisos.append(linha["id"]))
        aviso.start()
        self.addCleanup(aviso.stop)

    def tearDown(self):
        self.ambiente.encerrar()

    def _linha(self, canal, situacao, recebida_id):
        de = "(61) 90000-1234" if canal == robo.WHATSAPP else "rh@acme.com.br"
        return cand_db.robo_salvar(None, candidatura_id=self.cid, canal=canal, recebida_id=recebida_id, recebida_em=cand_db.agora(), de=de,
                                   mensagem="Pode mandar o currículo?", resposta="Claro, segue em anexo.", situacao=situacao, sozinha=1)

    def test_volta_para_voce_em_vez_de_sumir(self):
        whatsapp = self._linha(robo.WHATSAPP, robo.NA_FILA, "wpp-1")
        email = self._linha(robo.EMAIL, robo.ENVIANDO, "<r1@acme.com.br>")
        with mock.patch.object(robo.inbox, "voce_ja_respondeu", side_effect=OSError("sem internet")):
            self.assertEqual(robo.retomar_interrompidas(), 2)
        for linha_id in (whatsapp, email):
            linha = cand_db.robo_obter(linha_id)
            self.assertEqual(linha["situacao"], robo.ESPERANDO)
            self.assertIn("o app fechou", linha["motivo"])
        self.assertEqual(sorted(self.avisos), sorted([whatsapp, email]))  # E o aviso chega no celular
        self.assertIn(self.cid, cand_db.robo_abertas())  # Aparece de novo em Responder recrutador
        self.assertEqual(robo.retomar_interrompidas(), 0)

    def test_email_que_ja_saiu_fica_como_respondido(self):
        email = self._linha(robo.EMAIL, robo.ENVIANDO, "<r2@acme.com.br>")
        with mock.patch.object(robo.inbox, "voce_ja_respondeu", return_value=True):
            self.assertEqual(robo.retomar_interrompidas(), 0)
        self.assertEqual(cand_db.robo_obter(email)["situacao"], robo.VOCE_RESPONDEU)
        self.assertEqual(self.avisos, [])

    def test_o_que_esta_saindo_agora_nao_e_mexido_e_sai_uma_vez_so(self):
        linha_id = self._linha(robo.WHATSAPP, robo.ESPERANDO, "wpp-2")
        fila = []
        with mock.patch("modules.whatsapp_automation.enfileirar_envio", fila.append):
            self.assertTrue(robo.enviar(linha_id)[0])
            self.assertEqual(cand_db.robo_obter(linha_id)["situacao"], robo.NA_FILA)
            self.assertEqual(robo.retomar_interrompidas(), 0)  # Está na fila deste app: não foi interrompida
            self.assertEqual(robo.enviar(linha_id), (False, "Essa resposta já está sendo enviada."))
        self.assertEqual(len(fila), 1)  # Entrou na fila uma vez só
        fila[0].ao_concluir(True, "")
        self.assertEqual(cand_db.robo_obter(linha_id)["situacao"], robo.ENVIADA_POR_VOCE)
        self.assertEqual(robo.retomar_interrompidas(), 0)
        self.assertEqual(self.avisos, [])


class TestMensagemDeVoltaNaoSaiDuasVezes(unittest.TestCase):
    """Revisão de 09/11/2026: dois cliques em Enviar (o rascunho continua na lista até sair) mandavam a mensagem duas vezes."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_segundo_clique_nao_manda_de_novo(self):
        import modules.conversa_de_volta as volta
        registro = cand_db.retorno_salvar(volta.RESUMO, "resumo:teste", "Oi! O resumo da semana das vagas")
        fila = []
        with mock.patch.object(volta, "numero", return_value="61900001234"), mock.patch("modules.whatsapp_automation.enfileirar_envio", fila.append):
            self.assertTrue(volta.enviar(registro)[0])
            self.assertFalse(volta.enviar(registro)[0])
            self.assertEqual(len(fila), 1)
            fila[0].ao_concluir(False, "sem internet")  # Não foi: o próximo clique tenta de novo
            self.assertTrue(volta.enviar(registro)[0])
            self.assertEqual(len(fila), 2)
            fila[1].ao_concluir(True, "")
            self.assertFalse(volta.enviar(registro)[0])  # Já foi
        self.assertEqual(cand_db.retorno_obter(registro)["situacao"], volta.ENVIADA)
        self.assertEqual(len(fila), 2)


class TestFollowupNaoSaiDuasVezes(unittest.TestCase):
    """Revisão de 09/11/2026: enquanto o lote de follow-ups saía (uns segundos por e-mail), a janela ainda mostrava os que faltavam, e um
    segundo Enviar mandava o mesmo follow-up de novo para o recrutador."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.cid = cand_db.registrar_candidatura("rh@acme.com", assunto="Candidatura Dev - Maria", vaga="Dev", remetente="eu@gmail.com",
                                                 perfil="Teste", message_id="<orig@gmail.com>", data="2026-10-01 09:00:00")

    def tearDown(self):
        self.ambiente.encerrar()

    def test_lista_antiga_nao_manda_de_novo(self):
        import modules.followup as followup
        from apoio import SmtpFalso
        da_janela = cand_db.obter(self.cid)  # A lista que a janela montou antes do primeiro envio
        smtp = SmtpFalso()
        self.assertTrue(followup.enviar_followup(da_janela, smtp=smtp)[0])
        ok, detalhe = followup.enviar_followup(da_janela, smtp=smtp)  # O segundo clique, com a mesma lista
        self.assertFalse(ok)
        self.assertIn("já foi enviado", detalhe)
        self.assertEqual(len(smtp.enviados), 1)
        self.assertEqual(cand_db.obter(self.cid)["followups_enviados"], 1)
        self.assertTrue(followup.enviar_followup(cand_db.obter(self.cid), smtp=smtp)[0])  # Você abriu a candidatura e pediu outro: sai
        self.assertEqual(len(smtp.enviados), 2)

    def test_o_que_esta_saindo_nao_sai_junto(self):
        import modules.followup as followup
        from apoio import SmtpFalso
        da_janela = cand_db.obter(self.cid)
        resultados = []

        class SmtpQueDemora(SmtpFalso):
            def send(self, **campos):
                resultados.append(followup.enviar_followup(da_janela, smtp=SmtpFalso()))  # O outro clique, no meio deste envio
                return super().send(**campos)
        smtp = SmtpQueDemora()
        self.assertTrue(followup.enviar_followup(da_janela, smtp=smtp)[0])
        self.assertEqual(resultados, [(False, "esse follow-up já está sendo enviado")])
        self.assertEqual(len(smtp.enviados), 1)
        self.assertEqual(followup._enviando, set())


class TestEntrevistaQueFicouAConfirmar(unittest.TestCase):
    """Uso real de 09/11/2026: 4 entrevistas continuavam 'A confirmar' depois do dia. Elas sumiam de O que fazer hoje, e o agradecimento
    não vinha."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.cid = cand_db.registrar_candidatura("rh@lojaboa.com.br", assunto="Vaga de Caixa", vaga="Caixa", empresa="Loja Boa", remetente="eu@gmail.com")

    def tearDown(self):
        self.ambiente.encerrar()

    def _tipos(self, momento=None):
        import modules.proximas_acoes as acoes
        return {a["tipo"] for a in acoes.listar(momento) if a["candidatura_id"] == self.cid}

    def test_pergunta_como_foi_e_depois_vem_o_agradecimento(self):
        import modules.proximas_acoes as acoes
        entrevista = cand_db.agendar_entrevista(self.cid, datetime.now() - timedelta(hours=20), "Boulevard Shopping", "Presencial", "",
                                                cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertIn(acoes.COMO_FOI, self._tipos())
        self.assertNotIn(acoes.AGRADECER, self._tipos())
        cand_db.alterar_status_entrevista(entrevista, cand_db.ENTREVISTA_REALIZADA)  # O botão 'Já fiz'
        self.assertNotIn(acoes.COMO_FOI, self._tipos())
        self.assertIn(acoes.AGRADECER, self._tipos())

    def test_antes_e_durante_a_entrevista_ainda_nao_pergunta(self):
        import modules.proximas_acoes as acoes
        daqui_a_pouco = datetime.now() + timedelta(hours=3)
        cand_db.agendar_entrevista(self.cid, daqui_a_pouco, "Boulevard Shopping", "Presencial", "", cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertIn(acoes.CONFIRMAR, self._tipos())
        self.assertNotIn(acoes.COMO_FOI, self._tipos())
        self.assertNotIn(acoes.COMO_FOI, self._tipos(daqui_a_pouco + timedelta(hours=1)))  # Ainda pode estar na entrevista
        self.assertIn(acoes.COMO_FOI, self._tipos(daqui_a_pouco + timedelta(hours=3)))


class TestWhatsAppNaoAbreNoMeioDoJogo(unittest.TestCase):
    """4.20.0: com um jogo (ou apresentação) em tela cheia, o WhatsApp fechado espera, mesmo sem tecla nem mouse há muito tempo."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(nome_grupo_vagas="Rainha")
        wpp._reabertura["conversa"] = "Rainha"
        self.addCleanup(wpp._reabertura.update, conversa=None)

    def test_tela_cheia_espera_e_depois_abre(self):
        with mock.patch.object(wpp, "iniciar_monitoramento_whatsapp_gerenciador_agora") as iniciar:
            self.assertFalse(wpp.reabrir_se_der(sem_uso=40, ocupada=True))  # Jogando com controle: o Windows acha que você saiu
            self.assertEqual(wpp._reabertura["conversa"], "Rainha")  # Continua esperando
            iniciar.assert_not_called()
            self.assertTrue(wpp.reabrir_se_der(sem_uso=40, ocupada=False))
        iniciar.assert_called_once()

    def test_estados_do_windows(self):
        for estado, ocupada in ((2, True), (3, True), (4, True), (7, True), (1, False), (5, False), (6, False), (None, False)):
            with self.subTest(estado=estado), mock.patch.object(wpp, "_estado_da_tela", return_value=estado):
                self.assertEqual(wpp.tela_ocupada(), ocupada)



class TestTelaDoWindowsDeVerdade(unittest.TestCase):
    def test_pergunta_ao_windows_sem_quebrar(self):
        self.assertIn(wpp._estado_da_tela(), (None, 1, 2, 3, 4, 5, 6, 7))  # Só lê o estado: não muda nada na tela


class TestWhatsAppFechadoAbreQuandoVoceSai(unittest.TestCase):
    """Uso real de 06/11 e 09/11/2026: a janela do Chrome do WhatsApp foi fechada, e as vagas deixaram de ser lidas até alguém religar.
    Ele abre de novo só quando você está longe do PC, para a janela não aparecer no meio de um jogo."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(nome_grupo_vagas="Rainha")
        self.addCleanup(wpp._reabertura.update, conversa=None)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_avisa_e_so_abre_quando_voce_esta_longe(self):
        with mock.patch("modules.notificacoes.notificar") as aviso, mock.patch.object(wpp, "iniciar_monitoramento_whatsapp_gerenciador_agora") as iniciar:
            wpp._reabrir_depois("Rainha")
            aviso.assert_called_once()
            self.assertFalse(wpp.reabrir_se_der(sem_uso=2))  # Você está usando o PC (jogando): nada abre
            iniciar.assert_not_called()
            self.assertTrue(wpp.reabrir_se_der(sem_uso=15))
            iniciar.assert_called_once_with(silencioso=True)
            self.assertFalse(wpp.reabrir_se_der(sem_uso=30))  # Uma vez só

    def test_parar_cancela(self):
        with mock.patch("modules.notificacoes.notificar"), mock.patch.object(wpp, "iniciar_monitoramento_whatsapp_gerenciador_agora") as iniciar:
            wpp._reabrir_depois("Rainha")
            wpp.encerrar_monitoramento_whatsapp_agora(silencioso=True)
            self.assertFalse(wpp.reabrir_se_der(sem_uso=60))
        iniciar.assert_not_called()

    def test_chave_desligada_nao_reabre(self):
        config_mgr._current_config["whatsapp_reabrir_sozinho"] = False
        with mock.patch("modules.notificacoes.notificar") as aviso:
            wpp._reabrir_depois("Rainha")
        aviso.assert_not_called()
        self.assertFalse(wpp.reabrir_se_der(sem_uso=60))

    def test_janela_fechada_marca_o_monitor(self):
        from selenium.common.exceptions import WebDriverException
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock())
        fechada = WebDriverException("no such window: target window already closed")
        with mock.patch.object(monitor, "_aguardar_login", return_value=True), mock.patch.object(monitor, "verificar", side_effect=fechada),                 mock.patch.object(wpp, "_manter_pc_acordado"):
            monitor.executar()
        self.assertTrue(monitor.janela_fechada)
        self.assertFalse(monitor.parar.is_set())  # Não foi o botão Parar: o app pode abrir de novo

    @unittest.skipUnless(sys.platform == "win32", "só no Windows")
    def test_o_windows_diz_ha_quanto_tempo_o_pc_esta_parado(self):
        minutos = wpp.minutos_sem_uso()
        self.assertIsNotNone(minutos)
        self.assertGreaterEqual(minutos, 0)


class TestSemInternetAoAbrirOWhatsApp(unittest.TestCase):
    """Log de 06/11/2026: sem internet na hora de abrir a página (o DNS caiu às 11h06), o monitor desistia na hora, e foram três cliques
    em Iniciar até conectar."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        sem_acordar = mock.patch.object(wpp, "_manter_pc_acordado")
        sem_acordar.start()
        self.addCleanup(sem_acordar.stop)

    def tearDown(self):
        self.ambiente.encerrar()

    def _monitor(self, driver, status):
        return wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=lambda: driver, ao_mudar_status=status.append)

    def test_tenta_de_novo_e_conecta(self):
        from selenium.common.exceptions import WebDriverException
        driver, status = mock.Mock(), []
        driver.get.side_effect = [WebDriverException("unknown error: net::ERR_NAME_NOT_RESOLVED")] * 2 + [None]
        monitor = self._monitor(driver, status)
        with mock.patch.object(wpp, "ESPERAS_SEM_INTERNET_SEG", (0, 0, 0)), mock.patch.object(monitor, "_aguardar_login", return_value=False) as login:
            monitor.executar()
        self.assertEqual(driver.get.call_count, 3)
        login.assert_called_once()  # A página abriu na terceira vez
        self.assertTrue(any("sem internet" in s for s in status))

    def test_desiste_depois_das_tentativas(self):
        from selenium.common.exceptions import WebDriverException
        driver = mock.Mock()
        driver.get.side_effect = WebDriverException("unknown error: net::ERR_INTERNET_DISCONNECTED")
        monitor = self._monitor(driver, [])
        with mock.patch.object(wpp, "ESPERAS_SEM_INTERNET_SEG", (0, 0)), self.assertRaises(WebDriverException):
            monitor.executar()
        self.assertEqual(driver.get.call_count, 3)

    def test_outro_erro_nao_espera(self):
        from selenium.common.exceptions import WebDriverException
        driver = mock.Mock()
        driver.get.side_effect = WebDriverException("unknown error: something else")
        with self.assertRaises(WebDriverException):
            self._monitor(driver, []).executar()
        self.assertEqual(driver.get.call_count, 1)

    def test_janela_fechada_durante_o_login(self):
        from selenium.common.exceptions import WebDriverException
        monitor = self._monitor(mock.Mock(), [])
        with mock.patch.object(monitor, "_aguardar_login", side_effect=WebDriverException("no such window: target window already closed")):
            monitor.executar()  # Não vira 'Erro inesperado'
        self.assertTrue(monitor.janela_fechada)  # E o app abre de novo quando você estiver longe do PC

    def test_reconhece_os_erros_de_rede_do_chrome(self):
        self.assertTrue(wpp.sem_internet(Exception("unknown error: net::ERR_NAME_NOT_RESOLVED")))
        self.assertTrue(wpp.sem_internet(Exception("unknown error: net::ERR_INTERNET_DISCONNECTED")))
        self.assertFalse(wpp.sem_internet(Exception("no such element: Unable to locate element")))

    def test_internet_que_cai_nao_e_janela_fechada(self):
        from selenium.common.exceptions import WebDriverException
        self.assertFalse(wpp.MonitorWhatsApp._navegador_fechado(WebDriverException("unknown error: net::ERR_INTERNET_DISCONNECTED")))
        self.assertTrue(wpp.MonitorWhatsApp._navegador_fechado(WebDriverException("disconnected: not connected to DevTools")))
        self.assertTrue(wpp.MonitorWhatsApp._navegador_fechado(WebDriverException("no such window: target window already closed")))


class TestSeleniumNaoMandaEstatisticas(unittest.TestCase):
    """Log de 10/11/2026: 'Error sending stats to Plausible'. O Selenium Manager mandava estatísticas de uso para fora a cada Chrome aberto."""

    def test_o_envio_fica_desligado(self):
        perfil = tempfile.mkdtemp(prefix="perfil_")
        self.addCleanup(lambda: __import__("shutil").rmtree(perfil, ignore_errors=True))
        with mock.patch.dict(os.environ, {}), mock.patch("selenium.webdriver.Chrome") as chrome:
            os.environ.pop("SE_AVOID_STATS", None)
            wpp.criar_driver(perfil)
            self.assertEqual(os.environ.get("SE_AVOID_STATS"), "true")
            chrome.assert_called_once()
        with mock.patch.dict(os.environ, {"SE_AVOID_STATS": "false"}), mock.patch("selenium.webdriver.Chrome"):
            wpp.criar_driver(perfil)
            self.assertEqual(os.environ["SE_AVOID_STATS"], "false")  # Quem mudou no Windows decide


class TestErrosConhecidosDe0911(unittest.TestCase):
    """O laboratório explica os erros do log: o bloqueio do ChromeDriver pelo Windows de 09/11/2026 tem a explicação certa."""

    def test_bloqueio_do_windows_e_janela_fechada(self):
        import modules.relatorios_laboratorio as relatorios
        log = "\n".join(("[09/11 12:27:54] LinkedIn: robô do post: erro no robô (OSError: [WinError 4551] Uma política de Controle de Aplicativo "
                         "bloqueou este arquivo).", "[09/11 19:25:38] WhatsApp: a janela do Chrome foi fechada. Monitoramento encerrado."))
        achados = {titulo: (vezes, solucao) for titulo, vezes, _, _, solucao in relatorios.erros_conhecidos(log)}
        self.assertEqual(achados["O Windows bloqueou o ChromeDriver por um tempo"][0], 1)
        self.assertIn("tenta de novo", achados["O Windows bloqueou o ChromeDriver por um tempo"][1])
        self.assertIn("10 minutos sem usar o PC", achados["A janela do WhatsApp foi fechada"][1])


if __name__ == "__main__":
    unittest.main()
