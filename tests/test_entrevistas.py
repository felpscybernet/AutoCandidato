"""Entrevistas: data sugerida pela resposta do recrutador, lembrete, preparação e as janelas de entrevista e de tarefa."""
import tkinter
import unittest
from datetime import date, datetime, time, timedelta
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste
from test_inbox import ImapFalso, _email

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.entrevistas as entrevistas
import modules.inbox_monitor as inbox
import modules.vagas_whatsapp as vagas
import modules.whatsapp_gui as whatsapp_gui

QUINTA_A_NOITE = datetime(2026, 10, 29, 22, 0)


class TestDataSugerida(unittest.TestCase):
    def test_datas_e_horas_escritas_pelo_recrutador(self):
        casos = {"Podemos marcar sua entrevista na quinta-feira às 14h?": (date(2026, 11, 5), time(14, 0)),
                 "Entrevista dia 31/10 às 9:30 no SIG": (date(2026, 10, 31), time(9, 30)),
                 "amanhã às 10h, Taguatinga": (date(2026, 10, 30), time(10, 0)),
                 "Venha na segunda, 8h30": (date(2026, 11, 2), time(8, 30)),
                 "Entrevista 05/01 às 9h": (date(2027, 1, 5), time(9, 0)),  # Já passou neste ano: é o próximo janeiro
                 "dia 3 às 14h": (date(2026, 11, 3), time(14, 0))}
        for texto, esperado in casos.items():
            self.assertEqual(entrevistas.sugerir_data(texto, QUINTA_A_NOITE), esperado, texto)

    def test_numeros_que_nao_sao_hora_nem_data(self):
        self.assertEqual(entrevistas.sugerir_data("Carga de 44 horas semanais, escala 12x36, salário R$ 1.800", QUINTA_A_NOITE),
                         (None, None))
        self.assertEqual(entrevistas.sugerir_data("Obrigado pelo interesse na vaga.", QUINTA_A_NOITE), (None, None))


class TestEntrevistasNoFunil(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.candidatura = cand_db.registrar_candidatura("rh@acme.com.br", empresa="Acme", vaga="Suporte Técnico",
                                                         remetente="eu@gmail.com", message_id="<orig@gmail.com>",
                                                         data=(datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"))

    def tearDown(self):
        self.ambiente.encerrar()

    def test_resposta_com_dia_e_hora_vira_entrevista_a_confirmar(self):
        recebida = datetime.now() - timedelta(hours=1)
        servidor = ImapFalso({"20": _email("ana@acme.com.br", "Re: Suporte Técnico",
                                           "Olá! Podemos marcar sua entrevista amanhã às 14h no nosso escritório?",
                                           recebida, "<r2@acme.com.br>", in_reply_to="<orig@gmail.com>")})
        novidade, = inbox.verificar_respostas(fabrica=servidor)
        entrevista, = cand_db.entrevistas_da_candidatura(self.candidatura)
        esperado = datetime.combine(recebida.date() + timedelta(days=1), time(14, 0))
        self.assertEqual((entrevista["status"], entrevista["data_hora"]),
                         (cand_db.ENTREVISTA_A_CONFIRMAR, esperado.strftime("%Y-%m-%d %H:%M")))
        self.assertEqual(novidade["entrevista"]["data_hora"], esperado)
        self.assertEqual(cand_db.obter(self.candidatura)["status"], cand_db.ENTREVISTA)

    def test_nao_duplica_e_nao_marca_no_passado(self):
        agora = datetime.now()
        self.assertIsNotNone(entrevistas.sugerir_entrevista(self.candidatura, "amanhã às 15h", agora))
        self.assertIsNone(entrevistas.sugerir_entrevista(self.candidatura, "amanhã às 16h", agora))  # Já tem uma marcada
        outra = cand_db.registrar_candidatura("rh@beta.com")
        self.assertIsNone(entrevistas.sugerir_entrevista(outra, "hoje às 7h", agora.replace(hour=12)))  # Já passou

    def test_proximas_e_lembretes(self):
        agora = datetime.now().replace(second=0, microsecond=0)
        daqui_1h = cand_db.agendar_entrevista(self.candidatura, agora + timedelta(hours=1), "SIG Quadra 4")
        outra = cand_db.registrar_candidatura("rh@beta.com", empresa="Beta")
        cand_db.agendar_entrevista(outra, agora + timedelta(days=3), "Online")
        cancelada = cand_db.agendar_entrevista(outra, agora + timedelta(days=1))
        cand_db.alterar_status_entrevista(cancelada, cand_db.ENTREVISTA_CANCELADA)
        self.assertEqual([e["empresa"] for e in cand_db.proximas_entrevistas()], ["Acme", "Beta"])
        lembrar, = cand_db.entrevistas_para_lembrar(agora, 2)
        self.assertEqual(lembrar["id"], daqui_1h)
        cand_db.marcar_lembrete_enviado(daqui_1h)
        self.assertEqual(cand_db.entrevistas_para_lembrar(agora, 2), [])  # Lembra uma vez só
        self.assertIn("entrevista", [e["tipo"] for e in cand_db.eventos(self.candidatura)])  # Fica na linha do tempo


class TestPreparacao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.candidatura = {"vaga": "Auxiliar de Estoque", "empresa": "Mercado DF", "categoria": "Operacional",
                            "texto_vaga": "Auxiliar de estoque: conferência de mercadorias, escala 6x1."}

    def tearDown(self):
        self.ambiente.encerrar()

    def test_sem_ia_usa_o_roteiro_do_tipo_da_vaga(self):
        roteiro, fonte = entrevistas.preparar_entrevista(self.candidatura, "CV")
        self.assertEqual(fonte, "local")
        self.assertIn("PREPARAÇÃO PARA A ENTREVISTA — Auxiliar de Estoque (Mercado DF)", roteiro)
        self.assertIn("conferência de mercadorias", roteiro)  # Pergunta do tipo Operacional
        self.assertIn("simulação", roteiro)

    def test_com_ia_as_respostas_vem_do_curriculo(self):
        resposta = {"resumo_vaga": "Vaga de estoque.", "perguntas": [{"pergunta": "Já trabalhou com estoque?",
                    "como_responder": "Cite a organização do laboratório de informática."}],
                    "perguntas_para_o_recrutador": ["Qual é a escala?"], "estudar": ["Conferência de notas"], "dicas_do_dia": ["Chegue cedo"]}
        with mock.patch.object(entrevistas.ia, "ia_configurada", return_value=True), \
             mock.patch.object(entrevistas.ia, "gerar_json", return_value=resposta) as gerar:
            roteiro, fonte = entrevistas.preparar_entrevista(self.candidatura, "Instrutor de informática na METHA")
        prompt = gerar.call_args.args[0][0]["text"]
        self.assertIn("SOMENTE fatos do currículo", prompt)
        self.assertIn("Instrutor de informática na METHA", prompt)
        self.assertEqual(fonte, "ia")
        self.assertIn("1. Já trabalhou com estoque?", roteiro)
        self.assertIn("➜ Como responder: Cite a organização do laboratório de informática.", roteiro)
        self.assertIn("• Qual é a escala?", roteiro)


class TestJanelas(unittest.TestCase):
    """As janelas novas, numa janela principal escondida."""

    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self._patches = [mock.patch.dict(cand_gui._refs, {"root": self.root}), mock.patch.object(cand_gui.tema, "mostrar_toast"),
                         mock.patch.dict(whatsapp_gui._refs, {"root": self.root}), mock.patch.object(whatsapp_gui.tema, "mostrar_toast"),
                         mock.patch.object(whatsapp_gui, "messagebox"), mock.patch.object(cand_gui, "messagebox"),
                         mock.patch.object(tkinter.Misc, "clipboard_clear"),  # Não mexe na área de transferência de verdade
                         mock.patch.object(tkinter.Misc, "clipboard_append")]
        for p in self._patches:
            p.start()
        self.candidatura = cand_db.registrar_candidatura("rh@acme.com.br", empresa="Acme", vaga="Auxiliar de Estoque",
                                                         categoria="Operacional", texto_vaga="Vaga de estoque")

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self.ambiente.encerrar()

    def test_marcar_entrevista(self):
        janela = cand_gui.abrir_entrevista(self.candidatura, modal=False)
        janela["campos"]["data"].set("31/12/2030")
        janela["campos"]["hora"].set("14h30")
        janela["campos"]["local"].set("SIG Quadra 4, Lote 125")
        self.assertTrue(janela["salvar"]())
        entrevista, = cand_db.entrevistas_da_candidatura(self.candidatura)
        self.assertEqual((entrevista["data_hora"], entrevista["local"], entrevista["status"]),
                         ("2030-12-31 14:30", "SIG Quadra 4, Lote 125", cand_db.ENTREVISTA_AGENDADA))
        self.assertEqual(cand_db.obter(self.candidatura)["status"], cand_db.ENTREVISTA)

    def test_data_invalida_nao_salva(self):
        janela = cand_gui.abrir_entrevista(self.candidatura, modal=False)
        janela["campos"]["data"].set("qualquer dia")
        janela["campos"]["hora"].set("14:00")
        self.assertFalse(janela["salvar"]())
        self.assertEqual(cand_db.entrevistas_da_candidatura(self.candidatura), [])
        janela["dialogo"].destroy()

    def test_confirmar_entrevista_sugerida(self):
        cand_db.agendar_entrevista(self.candidatura, datetime(2030, 12, 31, 9, 0), status=cand_db.ENTREVISTA_A_CONFIRMAR)
        janela = cand_gui.abrir_entrevista(self.candidatura, modal=False)
        self.assertEqual((janela["campos"]["data"].get(), janela["campos"]["hora"].get()), ("31/12/2030", "09:00"))
        janela["salvar"]()
        entrevista, = cand_db.entrevistas_da_candidatura(self.candidatura)
        self.assertEqual(entrevista["status"], cand_db.ENTREVISTA_AGENDADA)  # Confirmada, sem duplicar

    def test_preparar_entrevista_fica_salva(self):
        with mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda funcao: funcao()), \
             mock.patch.object(cand_gui, "na_ui", side_effect=lambda funcao, *args: funcao(*args)), \
             mock.patch.object(cand_gui, "_curriculo_da_candidatura", return_value="CV"):
            janela = cand_gui.abrir_preparacao(self.candidatura, modal=False)
        self.assertIn("PERGUNTAS PARA TREINAR", janela["texto"].get("1.0", "end"))
        self.assertIn("PERGUNTAS PARA TREINAR", cand_db.obter(self.candidatura)["preparacao"])
        janela["dialogo"].destroy()

    def test_tarefa_de_inscricao_pelo_link(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Analista de Suporte", link="https://techdf.gupy.io/jobs/1",
                                                  decisao=vagas.INSCRICAO_LINK, texto="Inscrições no link")
        whatsapp_gui.messagebox.askyesno.return_value = True
        janela = whatsapp_gui.abrir_tarefa(vaga_id, modal=False)
        with mock.patch.object(whatsapp_gui.webbrowser, "open") as abrir:
            janela["abrir_link"]()
        self.assertIn("techdf.gupy.io", whatsapp_gui.messagebox.askyesno.call_args.args[1])  # Mostra o site antes
        abrir.assert_called_once_with("https://techdf.gupy.io/jobs/1")
        janela["concluir"]()
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.ENVIADA)

    def test_tarefa_presencial_copia_endereco_e_horario(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Repositor", endereco="QS 1, Rua 210, Loja 3", horario="das 8h às 11h",
                                                  decisao=vagas.PRESENCIAL, texto="Compareça com currículo")
        janela = whatsapp_gui.abrir_tarefa(vaga_id, modal=False)
        janela["copiar"]("Repositor\nQS 1, Rua 210, Loja 3\ndas 8h às 11h", "Copiado")
        tkinter.Misc.clipboard_append.assert_called_once_with("Repositor\nQS 1, Rua 210, Loja 3\ndas 8h às 11h")
        janela["dialogo"].destroy()


if __name__ == "__main__":
    unittest.main()
