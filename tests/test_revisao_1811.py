"""Revisão de 18/11/2026 (4.24.0): os convites de entrevista de números novos (04/11 Rafaela, 13/11 Noboru e 18/11 Sasse viraram vagas 'Sem
contato' e ninguém respondeu), a conversa trocada na janela do WhatsApp (um grupo de amigos lido como a Rainha), o 'Ler mais' sem role="button",
o contato escrito no texto que a IA leu e os números da mensagem do recrutador na resposta do robô."""
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO, PAGINA_FALSA, REPETIDA

import modules.candidaturas as cand_db
import modules.robo_respostas as robo
import modules.vagas_whatsapp as vagas
import modules.vinculo_recrutador as vinculo
import modules.whatsapp_automation as wpp
from modules.utils import normalizar_telefone

CONVITE = ("Assunto: Confirmação de Entrevista – Vaga de Arte-Finalista / Marketing\n\nBom dia, Maria Silva! Tudo bem?\n\nMeu nome é Carlos e falo "
           "em nome da Empresa Exemplo.\n\nRecebemos seu currículo e gostaríamos de convidá-lo para participar de uma entrevista por videochamada "
           "(Google Meet), no dia 19/11 (quinta-feira).\nHorário da entrevista: nossa equipe entrará em contato entre 16h e 18h.\n\n"
           "Por gentileza, confirme o recebimento desta mensagem e sua disponibilidade para participar da entrevista.")
CONVITE_SEM_VOCE = "VAGA: AUXILIAR DE LOGÍSTICA\nEntrevista: 16/11 às 09:30, no SAAN.\nConfirme sua participação e boa sorte!\nJoyce | RH"
ANUNCIO = "Vaga de Auxiliar Administrativo. Envie seu currículo para rh@empresa.com.br com o assunto Auxiliar."
GUPY = "A Empresa Exemplo tem a missão de alimentar uma vida melhor. Convidamos você a fazer parte do nosso time de atendimento!"
NOMES = {"maria"}
RECRUTADOR = "+55 61 90000-1111"


class TestFalaComVoce(unittest.TestCase):
    def test_convites(self):
        self.assertTrue(vinculo.fala_com_voce(CONVITE, NOMES))
        self.assertTrue(vinculo.fala_com_voce("Olá, Felipe! Recebemos seu currículo e gostaríamos de convidar você para uma entrevista.", {"filipe"}))

    def test_na_conversa_so_de_voces_o_convite_basta(self):  # 13/11/2026: 'Confirme sua participação e boa sorte!', sem 'você'
        self.assertFalse(vinculo.fala_com_voce(CONVITE_SEM_VOCE, NOMES))
        self.assertTrue(vinculo.fala_com_voce(CONVITE_SEM_VOCE, NOMES, so_com_voce=True))

    def test_anuncio_nao_e_convite(self):
        for texto in (ANUNCIO, GUPY, "Envie seu currículo pelo WhatsApp", "Interessados enviar currículo", ""):
            self.assertFalse(vinculo.fala_com_voce(texto, NOMES), texto)
            self.assertFalse(vinculo.fala_com_voce(texto, NOMES, so_com_voce=True), texto)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _candidatura(self, vaga, empresa=""):  # E-mail do Gmail: o domínio não vira nome de empresa (como na candidatura real de 03/11)
        return cand_db.registrar_candidatura(f"rh.selecao{len(cand_db.abertas())}@gmail.com", assunto=vaga, vaga=vaga, empresa=empresa)


class TestQualVagaNoConvite(Base):
    def test_o_cargo_inteiro_decide(self):  # 'finalista' parece 'analista': sem saber que é convite, ninguém ganha com folga
        arte = self._candidatura("Arte Finalista")
        self._candidatura("Analista de Marketing Pleno", "Agência Um")
        self._candidatura("Analista de Marketing Digital", "Agência Dois")
        self.assertIsNone(vinculo.pontuar(CONVITE, cand_db.abertas(), NOMES)["candidatura"])
        self.assertEqual(vinculo.pontuar(CONVITE, cand_db.abertas(), NOMES, convite=True)["candidatura"]["id"], arte)

    def test_cargo_generico_nao_decide(self):
        self._candidatura("Atendente", "Loja Um")
        self._candidatura("Atendente", "Loja Dois")
        texto = "Olá, Maria! Recebemos seu currículo para a vaga de Atendente e gostaríamos de convidar você para uma entrevista."
        self.assertIsNone(vinculo.pontuar(texto, cand_db.abertas(), NOMES, convite=True)["candidatura"])


class TestReconhecerConvite(Base):
    def test_liga_sozinho_e_nao_repete(self):
        arte = self._candidatura("Arte Finalista")
        numero = normalizar_telefone(RECRUTADOR)
        candidatura, sugestao = vinculo.reconhecer_convite("WhatsApp", RECRUTADOR, numero, CONVITE, cand_db.abertas(), NOMES)
        self.assertEqual((candidatura["id"], sugestao), (arte, None))
        contatos = vinculo.contatos_conhecidos(cand_db.abertas(), cand_db.contatos_guardados())
        self.assertEqual(contatos[numero]["id"], arte)  # A próxima conferência das respostas lê a conversa como resposta
        self.assertEqual(vinculo.reconhecer_convite("WhatsApp", RECRUTADOR, numero, CONVITE, cand_db.abertas(), NOMES), (None, None))

    def test_sem_vaga_clara_vira_sugestao_uma_vez(self):
        numero = normalizar_telefone(RECRUTADOR)
        candidatura, sugestao = vinculo.reconhecer_convite("WhatsApp", RECRUTADOR, numero, CONVITE, [], NOMES)
        self.assertIsNone(candidatura)
        self.assertEqual((sugestao["contato"], sugestao["decisao"]), (RECRUTADOR, ""))
        self.assertEqual(vinculo.reconhecer_convite("WhatsApp", RECRUTADOR, numero, CONVITE, [], NOMES), (None, None))  # Sem aviso repetido

    def test_contato_salvo_no_celular_fica_pelo_nome(self):
        arte = self._candidatura("Arte Finalista")
        vinculo.reconhecer_convite("WhatsApp", "Carlos RH", "", CONVITE, cand_db.abertas(), NOMES)
        contatos = vinculo.contatos_conhecidos(cand_db.abertas(), cand_db.contatos_guardados())
        self.assertEqual(contatos["nome:carlos rh"]["id"], arte)
        self.assertEqual(wpp.MonitorWhatsApp._candidatura_do_contato("Carlos RH", contatos)["id"], arte)
        self.assertIsNone(wpp.MonitorWhatsApp._candidatura_do_contato("Outra Pessoa", contatos))

    def test_aviso_de_convite_no_celular(self):
        sugestao = {"id": 1, "canal": "WhatsApp", "contato": RECRUTADOR, "previa": CONVITE, "candidatura_id": None, "convite": True}
        with mock.patch.object(vagas.notificacoes, "notificar") as avisar:
            vagas.avisar_vinculo_sugerido(sugestao)
        self.assertIn("Convite de entrevista", avisar.call_args.args[0])
        self.assertIn("responda o recrutador", avisar.call_args.args[1])


def _mensagem(identificador, autor, texto, quando=None):
    quando = quando or datetime.now()
    return {"id": f"false_556190000111@c.us_{identificador}", "meta": f"[{quando:%H:%M}, {quando:%d/%m/%Y}] {autor}: ", "texto": texto,
            "entrega": False, "lado": "esquerda", "audio": False, "imagem": "", "imagem_carregando": False, "ler_mais": False,
            "enviada_por_mim": False}


class TestMonitorSemChrome(Base):
    def setUp(self):
        super().setUp()
        self.recebidas, self.sugestoes = [], []
        self.monitor = wpp.MonitorWhatsApp("Rainha", self.recebidas.append, threading.Event(), criar_driver=mock.MagicMock(),
                                           ao_sugerir_vinculo=self.sugestoes.append)
        self.monitor._primeira_leitura = False
        self.log = mock.patch.object(wpp, "print_log").start()
        self.addCleanup(mock.patch.stopall)

    def test_convite_de_numero_novo_nao_vira_vaga_e_liga_a_candidatura(self):  # 18/11/2026: o convite da Sasse virou 'Sem contato'
        arte = self._candidatura("Arte Finalista")
        self.monitor._entregar_novas([_mensagem("CONVITE", RECRUTADOR, CONVITE)], RECRUTADOR, principal=False)
        self.assertEqual(self.recebidas, [])  # Não foi para o leitor de vagas
        self.assertIn(normalizar_telefone(RECRUTADOR), [c["valor"] for c in cand_db.contatos_da_candidatura(arte)])
        self.assertEqual(self.monitor._proxima_conferencia, 0)  # O robô de respostas lê no próximo ciclo
        self.assertTrue(cand_db.mensagem_whatsapp_processada(f"false_556190000111@c.us_CONVITE"))

    def test_convite_sem_vaga_clara_vira_sugestao_com_aviso_de_convite(self):
        self.monitor._entregar_novas([_mensagem("CONVITE", RECRUTADOR, CONVITE)], RECRUTADOR, principal=False)
        self.assertEqual(self.recebidas, [])
        sugestao, = self.sugestoes
        self.assertTrue(sugestao["convite"])

    def test_vaga_de_outra_conversa_continua_indo_para_o_leitor(self):
        self.monitor._entregar_novas([_mensagem("VAGA", "Grupo de Vagas", ANUNCIO)], "Grupo de Vagas", principal=False)
        self.assertEqual([m.texto for m in self.recebidas], [ANUNCIO])

    def test_mensagem_de_outra_pessoa_na_conversa_da_rainha_fica_de_fora(self):  # 18/11/2026 às 09:31
        self.monitor._entregar_novas([_mensagem("R1", "Rainha", ANUNCIO), _mensagem("L1", "Lucas", "Tempero do felipe ae")], "Rainha")
        self.assertEqual([m.texto for m in self.recebidas], [ANUNCIO])
        texto_do_log = " ".join(str(c.args) for c in self.log.call_args_list)
        self.assertNotIn("Tempero", texto_do_log)  # O texto da conversa dos amigos não vai para o log
        self.assertIn("nome de outra pessoa", texto_do_log)

    def test_conversa_de_grupo_monitorada_nao_perde_mensagens(self):  # Nenhuma mensagem com o nome da conversa: o filtro não se aplica
        monitor = wpp.MonitorWhatsApp("Vagas DF", self.recebidas.append, threading.Event(), criar_driver=mock.MagicMock())
        monitor._primeira_leitura = False
        monitor._entregar_novas([_mensagem("G1", "Ana", ANUNCIO), _mensagem("G2", "Beto", ANUNCIO.replace("Auxiliar", "Vendedor"))], "Vagas DF")
        self.assertEqual(len(self.recebidas), 2)

    def test_a_janela_saiu_da_conversa_enquanto_lia(self):
        self.monitor.driver = mock.MagicMock()
        self.monitor.driver.execute_script.return_value = [_mensagem("R2", "Rainha", ANUNCIO)]
        with mock.patch.object(self.monitor, "_desconectado", return_value=False), mock.patch.object(self.monitor, "_checar_avisos"), \
             mock.patch.object(self.monitor, "conversa_aberta", side_effect=[True, False]), mock.patch.object(self.monitor, "_conhecida", return_value=True):
            self.monitor.verificar()
        self.assertEqual(self.recebidas, [])
        self.assertIn("saiu da conversa", " ".join(str(c.args) for c in self.log.call_args_list))


class TestContatoNoTextoDaImagem(unittest.TestCase):
    def test_email_escrito_no_texto_lido_vale(self):  # 05/11/2026: 'Enviar currículo para: (o e-mail da empresa)' ficou 'Sem contato'
        trecho = "ASSISTENTE DE ASSESSORIA II. Salário: R$ 4.450,32. Enviar currículo para: vagas@exemplo.org.br com o título: Vaga_ASS"
        self.assertEqual(vagas._contato_do_proprio_texto(trecho), ("vagas@exemplo.org.br", ""))

    def test_sem_imagem_o_contato_precisa_estar_na_mensagem(self):
        self.assertEqual(vagas._contato_do_proprio_texto("Currículo para rh@inventado.com.br", "Vaga de Auxiliar, sem contato"), ("", ""))

    def test_whatsapp_so_quando_o_anuncio_pede(self):
        self.assertEqual(vagas._contato_do_proprio_texto("Vaga de Caixa. Currículo pelo WhatsApp 61 90000-2222")[1], "61900002222")

    def test_a_ia_que_nao_separou_o_email(self):
        resposta = {"vagas": [{"cargo": "Assistente de Assessoria II", "email": "", "whatsapp": "", "texto": "Enviar currículo para: vagas@exemplo.org.br"}]}
        with mock.patch.object(vagas.ia, "gerar_json", return_value=resposta), mock.patch.object(vagas, "print_log"):
            vaga, = vagas.analisar_com_ia("", imagem_b64="aW1hZ2Vt")
        self.assertEqual(vaga["email"], "vagas@exemplo.org.br")


class TestNumerosDaMensagemDoRecrutador(unittest.TestCase):
    def test_data_e_hora_que_ele_mandou_podem_aparecer_na_resposta(self):
        resposta = "Olá, Carlos! Recebi sim, obrigado. Fico no aguardo do contato no dia 19/11 entre 16h e 18h."
        self.assertTrue(any("número" in p for p in robo.problemas_da_resposta(resposta, robo.WHATSAPP, "Maria Silva")))
        self.assertEqual(robo.problemas_da_resposta(resposta, robo.WHATSAPP, "Maria Silva", mensagem=CONVITE), [])

    def test_numero_inventado_continua_segurando(self):
        problemas = robo.problemas_da_resposta("Minha pretensão é 3500 reais.", robo.WHATSAPP, "Maria Silva", mensagem=CONVITE)
        self.assertTrue(any("3500" in p for p in problemas))


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestLerMaisSemPapel(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="wpp_teste_")

    def tearDown(self):
        self.ambiente.encerrar()
        shutil.rmtree(self.perfil, ignore_errors=True)

    def test_o_botao_sem_role_tambem_abre_a_mensagem(self):  # 03 e 13/11/2026: duas vagas da Rainha chegaram cortadas em '…'
        recebidas, parar = [], threading.Event()
        monitor = wpp.MonitorWhatsApp("Rainha", recebidas.append, parar, criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True),
                                      url=PAGINA_FALSA.as_uri() + "?lermais=sem_papel", horas_retroativas=48, intervalo=0.5)
        thread = threading.Thread(target=monitor.executar, daemon=True)
        thread.start()
        limite = time.time() + 90
        while time.time() < limite and not cand_db.mensagem_whatsapp_processada(REPETIDA):
            time.sleep(0.3)
        parar.set()
        thread.join(30)
        longa = next(m for m in recebidas if m.id.endswith("LONGA"))
        self.assertIn("univitta.alimentacao@gmail.com", longa.texto)  # Só aparece depois do "Ler mais"
        self.assertFalse(longa.texto.rstrip().endswith("…"))


if __name__ == "__main__":
    unittest.main()
