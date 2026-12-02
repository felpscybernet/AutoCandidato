"""Página WhatsApp: 'Enviar agora' numa vaga que pede o currículo pelo WhatsApp, a alternativa manual e os avisos."""
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.email_manager as email_mgr
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_gui as whatsapp_gui


class TestPaginaWhatsApp(unittest.TestCase):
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
        self._patches = [mock.patch.object(whatsapp_gui, "messagebox"), mock.patch.object(whatsapp_gui.tema, "mostrar_toast")]
        for p in self._patches:
            p.start()
        whatsapp_gui.criar_pagina(self.pagina, self.root)
        whatsapp_gui.messagebox.askyesno.return_value = True
        self.vaga_id = cand_db.registrar_vaga_recebida(cargo="Vendedor Externo", empresa="Vero", whatsapp="61900004333",
                                                       texto="Vaga de vendedor: currículo pelo WhatsApp (61) 90000-4333",
                                                       origem="Rainha", decisao=vagas.VIA_WHATSAPP, motivo="Pede pelo WhatsApp")
        whatsapp_gui.atualizar()
        item = next(i for i, vaga_id in whatsapp_gui._ids_na_tabela.items() if vaga_id == self.vaga_id)
        whatsapp_gui._refs["tree"].selection_set(item)

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.pagina.destroy()
        self.ambiente.encerrar()

    def test_enviar_agora_mostra_a_mensagem_e_o_anexo_e_poe_na_fila(self):
        whatsapp_gui.enviar_agora()
        pergunta = whatsapp_gui.messagebox.askyesno.call_args.args[1]
        for trecho in ("(61) 90000-4333", "vaga de Vendedor Externo", "Maria Silva", "Anexo: cv.pdf"):
            self.assertIn(trecho, pergunta)
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual((envio.numero, envio.anexo), ("61900004333", self.ambiente.curriculo))
        self.assertEqual(cand_db.obter_vaga_recebida(self.vaga_id)["decisao"], vagas.ENVIANDO_WHATSAPP)

    def test_cancelar_nao_envia(self):
        whatsapp_gui.messagebox.askyesno.return_value = False
        whatsapp_gui.enviar_agora()
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.assertEqual(cand_db.obter_vaga_recebida(self.vaga_id)["decisao"], vagas.VIA_WHATSAPP)

    def test_avisa_quando_ja_enviou_para_o_numero(self):
        cand_db.registrar_candidatura("whatsapp:61900004333", vaga="Vendedor Externo", followup_desativado=True)
        whatsapp_gui.enviar_agora()
        self.assertIn("já enviou o currículo para este número", whatsapp_gui.messagebox.askyesno.call_args.args[1])

    def test_abrir_whatsapp_deixa_o_curriculo_copiado(self):
        with mock.patch.object(wpp, "copiar_arquivo_para_area_de_transferencia", return_value=True) as copiar, \
             mock.patch.object(wpp.webbrowser, "open") as abrir:
            whatsapp_gui.abrir_whatsapp_da_vaga()
        copiar.assert_called_once_with(self.ambiente.curriculo)
        self.assertIn("wa.me/5561900004333", abrir.call_args.args[0])
        self.assertIn("COPIADO", whatsapp_gui.messagebox.askyesno.call_args.args[1])

    def test_aviso_quando_o_envio_termina(self):
        envio = wpp.EnvioWhatsApp("61900004333", "Olá", descricao="Vendedor Externo")
        whatsapp_gui.ao_concluir_envio_whatsapp(envio, True, "mensagem e currículo enviados para (61) 90000-4333.")
        titulo, texto = whatsapp_gui.tema.mostrar_toast.call_args.args[1:3]
        self.assertEqual(titulo, "📤 Currículo enviado pelo WhatsApp")
        self.assertIn("Vendedor Externo", texto)

    def test_enviar_todas_as_pendentes(self):
        cand_db.registrar_vaga_recebida(cargo="Auxiliar de Escritório", email="rh@empresa.com.br", decisao=vagas.IGNORADA,
                                        texto="Vaga de auxiliar de escritório: currículo para rh@empresa.com.br")
        smtp = SmtpFalso()
        with mock.patch.object(whatsapp_gui, "executar_em_thread", side_effect=lambda funcao: funcao()), \
             mock.patch.object(whatsapp_gui, "na_ui", side_effect=lambda funcao, *args: funcao(*args)), \
             mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp):
            whatsapp_gui.enviar_pendentes()
        self.assertIn("1 vaga(s) por e-mail e 1 pelo WhatsApp", whatsapp_gui.messagebox.askyesno.call_args.args[1])
        self.assertIn("no máximo 5 por hora", whatsapp_gui.messagebox.askyesno.call_args.args[1])
        self.assertEqual([e["to"] for e in smtp.enviados], ["rh@empresa.com.br"])
        envio, = self.ambiente.envios_whatsapp()  # Entrou na agenda e já saiu (dentro do horário e do limite)
        self.assertEqual((envio.numero, envio.manual), ("61900004333", False))

    def test_vaga_que_falhou_sem_pdf_manda_so_o_curriculo(self):
        """Em 30/10 quatro recrutadores receberam a mensagem sem o PDF: reenviar não pode repetir a mensagem."""
        cand_db.atualizar_vaga_recebida(self.vaga_id, decisao=vagas.ERRO,
                                        motivo="WhatsApp: a mensagem para (61) 90000-4333 não foi confirmada pelo WhatsApp.")
        whatsapp_gui.messagebox.askyesnocancel.return_value = True
        whatsapp_gui.enviar_agora()
        self.assertIn("SEM o currículo", whatsapp_gui.messagebox.askyesnocancel.call_args.args[1])
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual((envio.texto, envio.anexo, envio.manual), (vagas.MENSAGEM_SO_PDF, self.ambiente.curriculo, True))
        envio.ao_concluir(True, "currículo (PDF) e mensagem enviados")
        self.assertEqual(cand_db.obter_vaga_recebida(self.vaga_id)["decisao"], vagas.ENVIADA)

    def test_fora_do_horario_pergunta_se_envia_agora_ou_agenda(self):
        whatsapp_gui.config_mgr._current_config.update(whatsapp_hora_inicio=7, whatsapp_hora_fim=21)
        madrugada = whatsapp_gui.seguranca.datetime.now().replace(hour=3, minute=49)
        whatsapp_gui.messagebox.askyesnocancel.return_value = False  # "Não": agendar
        with mock.patch.object(whatsapp_gui.seguranca, "datetime", wraps=whatsapp_gui.seguranca.datetime) as relogio:
            relogio.now.return_value = madrugada
            whatsapp_gui.enviar_agora()
        self.assertIn("fora do horário de envio", whatsapp_gui.messagebox.askyesnocancel.call_args.args[1])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        vaga = cand_db.obter_vaga_recebida(self.vaga_id)
        self.assertEqual((vaga["decisao"], vaga["enviar_depois_de"][-8:]), (vagas.AGENDADA, "07:00:00"))

    def test_botao_de_envio_automatico_vale_na_hora(self):
        vagas.agendar_vaga(self.vaga_id)
        whatsapp_gui.atualizar_faixa()
        self.assertEqual(whatsapp_gui._refs["botao_automatico"].cget("text"), "Desligado")
        with mock.patch.object(whatsapp_gui, "iniciar") as iniciar, mock.patch.object(whatsapp_gui.wpp, "monitoramento_ativo", return_value=False):
            whatsapp_gui._refs["botao_automatico"].toggle()
        iniciar.assert_called_once_with(silencioso=True)  # Ligar também começa a monitorar
        self.assertTrue(vagas.envio_automatico_ligado())
        self.assertEqual(whatsapp_gui._refs["botao_automatico"].cget("text"), "Ligado")
        self.assertIn("sozinha", whatsapp_gui._refs["texto_automatico"].cget("text"))
        whatsapp_gui.tema.mostrar_toast.reset_mock()
        with mock.patch.object(whatsapp_gui, "iniciar") as iniciar:
            whatsapp_gui._refs["botao_automatico"].toggle()
        iniciar.assert_not_called()  # Desligar não para de ler as vagas: só deixa de enviar sozinho
        self.assertFalse(vagas.envio_automatico_ligado())
        self.assertEqual(whatsapp_gui._refs["botao_automatico"].cget("text"), "Desligado")
        self.assertEqual(cand_db.obter_vaga_recebida(self.vaga_id)["decisao"], vagas.AGUARDANDO)
        self.assertIn("1 vaga(s) agendada(s)", whatsapp_gui.tema.mostrar_toast.call_args.args[2])

    def test_botao_acompanha_a_mudanca_em_configuracoes(self):
        config_manager_valor = vagas.MODO_AUTOMATICO
        vagas.config_mgr.definir_valor("whatsapp_modo", config_manager_valor)
        whatsapp_gui.atualizar_faixa()
        self.assertEqual(whatsapp_gui._refs["modo"].get(), vagas.MODO_AUTOMATICO)
        self.assertEqual(whatsapp_gui._refs["botao_automatico"].cget("text"), "Ligado")

    def test_iniciar_nao_pergunta_de_novo_com_o_automatico_ligado(self):
        vagas.config_mgr.definir_valor("whatsapp_modo", vagas.MODO_AUTOMATICO)
        whatsapp_gui._refs["conversa"].set("Rainha")
        whatsapp_gui.atualizar_faixa()
        with mock.patch.object(whatsapp_gui.wpp, "iniciar_monitoramento_whatsapp_gerenciador_agora") as iniciar:
            whatsapp_gui.iniciar()
        iniciar.assert_called_once()
        whatsapp_gui.messagebox.askyesno.assert_not_called()

    def test_chave_de_envio_pelo_whatsapp_e_salva(self):
        whatsapp_gui._refs["pelo_whatsapp"].set(True)
        whatsapp_gui.salvar_ajustes(silencioso=True)
        self.assertTrue(whatsapp_gui._cfg("whatsapp_enviar_pelo_whatsapp"))


if __name__ == "__main__":
    unittest.main()
