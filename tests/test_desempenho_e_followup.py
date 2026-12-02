"""Gráficos de desempenho, follow-up pelo WhatsApp (opcional), follow-up escrito pela IA e revisão do e-mail antes de
enviar."""
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.followup as followup
import modules.vagas_whatsapp as vagas
import modules.whatsapp_gui as whatsapp_gui
import modules.whatsapp_seguranca as seguranca


def _dias_atras(dias):
    return (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d %H:%M:%S")


class TestDesempenho(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_numeros_dos_graficos(self):
        cand_db.registrar_candidatura("rh@a.com", categoria="Administrativo")
        respondida = cand_db.registrar_candidatura("rh@b.com", categoria="Administrativo")
        cand_db.alterar_status(respondida, cand_db.ENTREVISTA)
        cand_db.registrar_candidatura("whatsapp:61900004837", categoria="Atendimento", data=_dias_atras(8))
        cand_db.registrar_candidatura("rh@velho.com", origem="Importado do histórico", data=_dias_atras(9))
        dados = cand_db.desempenho(semanas=4)
        self.assertEqual(len(dados["por_semana"]), 4)
        self.assertEqual(dados["por_semana"][-1][1], 2)  # Esta semana
        self.assertEqual(sum(n for _, n in dados["por_semana"]), 4)
        self.assertEqual(dados["por_canal"], [("E-mail", 2, 1), ("WhatsApp", 1, 0)])  # O importado fica fora da taxa
        self.assertEqual(dict((n, (t, r)) for n, t, r in dados["por_tipo"]), {"Administrativo": (2, 1), "Atendimento": (1, 0)})

    def test_janela_de_graficos(self):
        root = tkinter.Tk()
        root.withdraw()
        try:
            cand_gui._refs["root"] = root
            cand_db.alterar_status(cand_db.registrar_candidatura("rh@a.com", categoria="TI"), cand_db.RESPONDEU)
            janela = cand_gui.abrir_desempenho(modal=False)
            canvas = janela["canvas"]
            self.assertEqual(len(canvas.find_withtag("barra")), 3)  # 1 semana com envio + 1 canal + 1 tipo com resposta
            textos = " ".join(canvas.itemcget(i, "text") for i in canvas.find_all() if canvas.type(i) == "text")
            self.assertIn("100%  (1 de 1)", textos)
            self.assertIn("Candidaturas enviadas por semana", textos)
            janela["dialogo"].destroy()
        finally:
            cand_gui._refs.pop("root", None)
            root.destroy()


class TestFollowupPeloWhatsApp(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(followup_whatsapp_ativo=True, followup_whatsapp_dias=5)
        self.id = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", empresa="Loja Boa", data=_dias_atras(6))

    def tearDown(self):
        self.ambiente.encerrar()

    def test_uma_mensagem_so_depois_de_cinco_dias_sem_resposta(self):
        recente = cand_db.registrar_candidatura("whatsapp:61988887777", vaga="Repositor", data=_dias_atras(2))
        self.assertEqual([c["id"] for c in followup.pendentes_whatsapp()], [self.id])
        self.assertNotIn(recente, [c["id"] for c in followup.pendentes()])  # O follow-up por e-mail ignora o WhatsApp
        followup.enviar_followup_whatsapp(followup.pendentes_whatsapp()[0])
        self.assertEqual(followup.pendentes_whatsapp(), [])  # Já está na fila: não entra duas vezes
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual((envio.numero, envio.anexo, envio.manual), ("61900004837", None, False))
        self.assertIn("a vaga de Vendedora na Loja Boa", envio.texto)
        envio.ao_concluir(True, "mensagem enviada")
        self.assertEqual(cand_db.obter(self.id)["followups_enviados"], 1)
        self.assertEqual(followup.pendentes_whatsapp(), [])  # No máximo um
        self.assertEqual(len(cand_db.whatsapp_enviados_desde(datetime.now() - timedelta(hours=1))), 1)  # Conta no limite por hora

    def test_desligado_por_padrao(self):
        config_mgr._current_config["followup_whatsapp_ativo"] = config_mgr.DEFAULT_CONFIG["followup_whatsapp_ativo"]
        self.assertEqual(followup.pendentes_whatsapp(), [])

    def test_adiado_pela_protecao_continua_pendente(self):
        followup.enviar_followup_whatsapp(followup.pendentes_whatsapp()[0])
        envio, = self.ambiente.envios_whatsapp()
        envio.ao_adiar("fora do horário de envio", datetime.now() + timedelta(hours=3))
        self.assertEqual([c["id"] for c in followup.pendentes_whatsapp()], [self.id])


class TestFollowupPelaIA(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.c = cand_db.obter(cand_db.registrar_candidatura("rh@a.com", vaga="Auxiliar", empresa="ACME", assunto="Candidatura",
                                                             texto_vaga="Vaga de auxiliar administrativo na ACME."))

    def tearDown(self):
        self.ambiente.encerrar()

    def test_corpo_escrito_pela_ia_quando_ligado(self):
        config_mgr._current_config["followup_com_ia"] = True
        with mock.patch.object(followup.ia, "ia_configurada", return_value=True), \
             mock.patch.object(followup.ia, "gerar_conteudo", return_value="Olá! Sigo com interesse na vaga de Auxiliar. Maria Silva"):
            assunto, corpo = followup.montar_followup(self.c, {"seu_nome_completo": "Maria Silva"})
        self.assertEqual((assunto, corpo), ("Re: Candidatura", "Olá! Sigo com interesse na vaga de Auxiliar. Maria Silva"))

    def test_sem_ia_usa_o_modelo(self):
        config_mgr._current_config["followup_com_ia"] = True
        assunto, corpo = followup.montar_followup(self.c, {"seu_nome_completo": "Maria Silva"})
        self.assertIn("Auxiliar", corpo)  # O modelo 'Follow-up' de sempre


class TestRevisarAntesDeEnviar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pagina = ctk.CTkFrame(self.root)
        self._patches = [mock.patch.object(whatsapp_gui, "messagebox"), mock.patch.object(whatsapp_gui.tema, "mostrar_toast"),
                         mock.patch.object(whatsapp_gui, "executar_em_thread", side_effect=lambda funcao, *a: funcao(*a)),
                         mock.patch.object(whatsapp_gui, "na_ui", side_effect=lambda funcao, *a: funcao(*a))]
        for p in self._patches:
            p.start()
        whatsapp_gui.criar_pagina(self.pagina, self.root)

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.pagina.destroy()
        self.ambiente.encerrar()

    def test_voce_edita_a_carta_e_envia_o_texto_editado(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Auxiliar de Escritório", empresa="ACME", email="rh@acme.com.br",
                                                  assunto_pedido="Auxiliar - Maria", decisao=vagas.AGUARDANDO,
                                                  texto="Vaga de auxiliar de escritório: currículo para rh@acme.com.br")
        janela = whatsapp_gui.revisar_e_enviar(cand_db.obter_vaga_recebida(vaga_id), modal=False)
        self.assertEqual(janela["assunto"].get(), "Auxiliar - Maria")  # O assunto que o anúncio pede
        janela["corpo"].delete("1.0", "end")
        janela["corpo"].insert("1.0", "Texto que eu mesmo escrevi.")
        smtp = SmtpFalso()
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp):
            janela["enviar"]()
        enviado, = smtp.enviados
        self.assertEqual((enviado["to"], enviado["subject"], enviado["contents"]), ("rh@acme.com.br", "Auxiliar - Maria", "Texto que eu mesmo escrevi."))
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.ENVIADA)
        self.assertIn("(revisado por você)", vaga["motivo"])
        self.assertEqual(cand_db.obter(vaga["candidatura_id"])["empresa"], "ACME")


if __name__ == "__main__":
    unittest.main()
