"""Registro do que foi enviado (mensagem, currículo e anúncio, como estavam na hora) e pacote da entrevista em PDF."""
import base64
import os
import sqlite3
import tkinter
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.pacote_entrevista as pacote
import modules.registro_envios as registro
import modules.vagas_whatsapp as vagas

ANUNCIO_EMAIL = "Vaga: Caixa\nSalário R$ 1.800,00. CLT.\nEnviar currículo para rh@lojaboa.com.br"
ANUNCIO_WHATSAPP = "Vaga: Repositor\nInteressados enviar currículo pelo WhatsApp (61) 90000-4333"
IMAGEM = base64.b64encode(b"\xff\xd8\xff imagem do cartaz").decode()


def _automatico():
    config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, nota_minima_atendimento=0,
                                      nota_minima_operacional=0, whatsapp_enviar_pelo_whatsapp=True, limite_envios_whatsapp_hora=5,
                                      limite_envios_whatsapp_dia=10, carta_sob_medida_automatica=False)


class TestRegistroDosEnvios(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        _automatico()
        self.smtp = SmtpFalso()
        self.envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self.envio.start()

    def tearDown(self):
        self.envio.stop()
        self.ambiente.encerrar()

    def _registro_de(self, destino):
        return cand_db.envios_da_candidatura(cand_db.ultima_para_destinatario(destino)["id"])

    def test_email_guarda_a_mensagem_o_curriculo_e_o_anuncio(self):
        vagas.processar_mensagem(ANUNCIO_EMAIL, origem="Rainha")
        envio, = self._registro_de("rh@lojaboa.com.br")
        self.assertEqual((envio["canal"], envio["destino"]), ("E-mail", "rh@lojaboa.com.br"))
        self.assertEqual(envio["mensagem"], self.smtp.enviados[0]["contents"])
        self.assertEqual(envio["assunto"], self.smtp.enviados[0]["subject"])
        self.assertIn("Salário R$ 1.800,00", envio["anuncio"])
        self.assertTrue(envio["curriculo"].endswith("_cv.pdf"))
        self.assertEqual(len(envio["curriculo_sha256"]), 64)

    def test_a_copia_do_curriculo_nao_muda_quando_voce_muda_o_seu(self):
        vagas.processar_mensagem(ANUNCIO_EMAIL, origem="Rainha")
        envio, = self._registro_de("rh@lojaboa.com.br")
        with open(self.ambiente.curriculo, "wb") as arquivo:
            arquivo.write(b"%PDF-1.4 curriculo novo")
        with open(registro.caminho(envio["curriculo"]), "rb") as arquivo:
            self.assertEqual(arquivo.read(), b"%PDF-1.4")

    def test_mesmo_curriculo_ocupa_um_arquivo_so(self):
        vagas.processar_mensagem(ANUNCIO_EMAIL, origem="Rainha")
        vagas.processar_mensagem(ANUNCIO_EMAIL.replace("Caixa", "Atendente").replace("rh@lojaboa", "rh@outra"), origem="Rainha")
        self.assertEqual(len(os.listdir(registro._pasta())), 1)

    def test_whatsapp_guarda_o_que_foi_na_conversa(self):
        vagas.processar_mensagem(ANUNCIO_WHATSAPP, origem="Rainha")
        envio_na_fila, = self.ambiente.envios_whatsapp()
        envio_na_fila.ao_concluir(True, "enviado")
        envio, = self._registro_de("whatsapp:61900004333")
        self.assertEqual((envio["canal"], envio["destino"]), ("WhatsApp", "(61) 90000-4333"))
        self.assertEqual(envio["mensagem"], envio_na_fila.texto)
        self.assertTrue(envio["curriculo"])

    def test_envio_que_falhou_nao_vai_para_o_registro(self):
        vagas.processar_mensagem(ANUNCIO_WHATSAPP, origem="Rainha")
        envio_na_fila, = self.ambiente.envios_whatsapp()
        envio_na_fila.ao_concluir(False, "falhou")
        self.assertIsNone(cand_db.ultima_para_destinatario("whatsapp:61900004333"))

    def test_foto_do_anuncio_fica_guardada_com_a_vaga(self):
        with mock.patch.object(vagas, "analisar_mensagem", return_value=([{"cargo": "Repositor", "whatsapp": "61900004333", "texto": ANUNCIO_WHATSAPP}], "ia")):
            resultado, = vagas.processar_mensagem("", origem="Rainha", imagem_b64=IMAGEM, mime_type="image/png")
        vaga = cand_db.obter_vaga_recebida(resultado["id"])
        self.assertTrue(vaga["anuncio_imagem"].endswith("_anuncio.png"))
        with open(registro.caminho(vaga["anuncio_imagem"]), "rb") as arquivo:
            self.assertEqual(arquivo.read(), base64.b64decode(IMAGEM))
        self.ambiente.envios_whatsapp()[0].ao_concluir(True, "enviado")
        self.assertEqual(self._registro_de("whatsapp:61900004333")[0]["anuncio_imagem"], vaga["anuncio_imagem"])

    def test_simulacao_nao_guarda_a_foto(self):
        with mock.patch.object(vagas, "analisar_mensagem", return_value=([{"cargo": "Repositor", "whatsapp": "61900004333", "texto": ANUNCIO_WHATSAPP}], "ia")):
            vagas.processar_mensagem("", origem="Rainha", imagem_b64=IMAGEM, simular=True)
        self.assertFalse(os.path.exists(registro._pasta()))

    def test_imagem_invalida_nao_atrapalha(self):
        self.assertEqual(registro.guardar_imagem("não é base64!!"), "")

    def test_inscricao_pelo_link_e_entrega_pessoal(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Dev", link="https://x.gupy.io/job/1", texto="Anúncio da Gupy", decisao=vagas.INSCRICAO_LINK)
        vagas.concluir_tarefa(vaga_id)
        envio, = cand_db.envios_da_candidatura(cand_db.obter_vaga_recebida(vaga_id)["candidatura_id"])
        self.assertEqual((envio["canal"], envio["destino"], envio["anuncio"]), ("Inscrição pelo link", "x.gupy.io", "Anúncio da Gupy"))
        self.assertEqual(envio["anuncio_link"], "https://x.gupy.io/job/1")

    def test_envio_por_voce_no_modo_assistido(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Caixa", whatsapp="61900004333", texto="Anúncio", decisao=vagas.AGUARDANDO)
        candidatura_id = vagas.marcar_enviada_por_voce(vaga_id)
        self.assertEqual(cand_db.envios_da_candidatura(candidatura_id)[0]["canal"], "WhatsApp (enviado por você)")

    def test_o_registro_nao_pode_ser_alterado_nem_apagado(self):
        cand_db.registrar_envio(1, "E-mail", "rh@x.com", mensagem="original")
        with closing(sqlite3.connect(cand_db._caminho_db)) as con:
            with self.assertRaises(sqlite3.DatabaseError):
                con.execute("UPDATE registro_envios SET mensagem = 'mudei'")
            with self.assertRaises(sqlite3.DatabaseError):
                con.execute("DELETE FROM registro_envios")
        self.assertEqual(cand_db.envios_da_candidatura(1)[0]["mensagem"], "original")

    def test_falha_no_registro_nao_derruba_o_envio(self):
        with mock.patch.object(cand_db, "registrar_envio", side_effect=sqlite3.OperationalError("banco ocupado")):
            resultado, = vagas.processar_mensagem(ANUNCIO_EMAIL, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)

    def test_texto_para_a_tela(self):
        vagas.processar_mensagem(ANUNCIO_EMAIL, origem="Rainha")
        candidatura = cand_db.ultima_para_destinatario("rh@lojaboa.com.br")
        texto = registro.descrever(candidatura)
        for trecho in ("E-mail", "rh@lojaboa.com.br", "MENSAGEM ENVIADA", "ANÚNCIO", "Currículo: cv.pdf", "Salário R$ 1.800,00"):
            self.assertIn(trecho, texto)

    def test_candidatura_antiga_mostra_o_anuncio_que_havia(self):
        candidatura = cand_db.obter(cand_db.registrar_candidatura("rh@x.com", texto_vaga="Anúncio antigo"))
        texto = registro.descrever(candidatura)
        self.assertIn("anterior ao registro", texto)
        self.assertIn("Anúncio antigo", texto)


class TestPacoteDaEntrevista(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.candidatura = cand_db.registrar_candidatura("rh@empresaboa.com.br", vaga="Assistente Administrativo", empresa="Empresa Boa", assunto="Candidatura",
                                                         texto_vaga="Salário R$ 2.000,00. CLT. Exige CNH B.", categoria="Administrativo")
        self.quando = (datetime.now() + timedelta(days=2)).replace(second=0, microsecond=0)
        cand_db.agendar_entrevista(self.candidatura, self.quando, "SIA Trecho 3", "Presencial", "Levar portfólio")
        self.site = mock.Mock(return_value={"descricao": "A Empresa Boa vende material de escritório desde 1990.", "cargo": "Empresa Boa", "link": "https://empresaboa.com.br"})

    def tearDown(self):
        self.ambiente.encerrar()

    def _blocos(self, envio=None):
        c = cand_db.obter(self.candidatura)
        return pacote.montar_blocos(c, pacote._entrevista_da_candidatura(self.candidatura), envio, pacote.dossie(c, self.site), "PERGUNTAS PARA TREINAR\n1. Fale de você\n   ➜ Como responder: curto")

    def _texto(self, blocos):
        return "\n".join(conteudo for _, conteudo in blocos)

    def test_tem_o_que_voce_precisa_rever(self):
        texto = self._texto(self._blocos())
        for trecho in (f"{self.quando:%d/%m/%Y às %H:%M}", "SIA Trecho 3", "Levar portfólio", "rh@empresaboa.com.br", "Documento com foto", "Salário: R$ 2.000,00",
                       "Contrato: CLT", "CNH B", "https://empresaboa.com.br", "vende material de escritório", "Fale de você", "agradecimento"):
            self.assertIn(trecho, texto)

    def test_mostra_o_que_foi_enviado(self):
        envio = {"enviado_em": "2026-10-30 10:00:00", "canal": "E-mail", "destino": "rh@empresaboa.com.br", "curriculo": "abcdef123456_cv.pdf", "mensagem": "Olá, segue meu currículo.",
                 "anuncio": "Texto do registro"}
        texto = self._texto(self._blocos(envio))
        for trecho in ("30/10/2026 às 10:00", "Currículo: cv.pdf", "Olá, segue meu currículo.", "Texto do registro"):
            self.assertIn(trecho, texto)

    def test_sem_registro_avisa_em_vez_de_inventar(self):
        self.assertIn("anterior ao registro", self._texto(self._blocos()))

    def test_simbolo_que_a_fonte_do_pdf_nao_tem(self):
        self.assertNotIn("➜", self._texto(self._blocos()))

    def test_site_so_de_email_da_propria_empresa(self):
        self.assertEqual(pacote.site_da_empresa({"destinatario": "rh@empresaboa.com.br"}), "https://empresaboa.com.br")
        self.assertEqual(pacote.site_da_empresa({"destinatario": "fulano@gmail.com"}), "")
        self.assertEqual(pacote.site_da_empresa({"destinatario": "whatsapp:61900004333"}), "")
        self.assertEqual(pacote.site_da_empresa({"destinatario": "link:https://x.gupy.io/job/1"}), "")

    def test_empresa_sem_site_nao_abre_nada(self):
        leitura = mock.Mock()
        c = cand_db.obter(cand_db.registrar_candidatura("whatsapp:61900004333", vaga="Caixa", empresa="Loja"))
        sobre = pacote.dossie(c, leitura)
        leitura.assert_not_called()
        self.assertEqual((sobre["site"], sobre["sobre"]), ("", ""))
        self.assertEqual(sobre["pesquisar"][0], "No Google: Loja Brasília")

    def test_empresa_confidencial_nao_vira_pesquisa(self):
        c = cand_db.obter(cand_db.registrar_candidatura("whatsapp:61900004333", vaga="Caixa", empresa="Confidencial"))
        blocos = pacote.montar_blocos(c, None, None, pacote.dossie(c), "roteiro")
        self.assertIn("O anúncio não diz qual é a empresa", self._texto(blocos))
        self.assertIn("A data ainda não foi marcada", self._texto(blocos))

    def test_outras_candidaturas_na_empresa(self):
        cand_db.registrar_candidatura("rh2@empresaboa.com.br", vaga="Recepcionista", empresa="Empresa Boa")
        self.assertIn("Recepcionista", self._texto(self._blocos()))

    def test_gera_um_pdf_de_verdade_e_guarda_o_roteiro(self):
        with mock.patch.object(pacote.leitor, "ler_link", return_value=None):
            caminho = pacote.gerar(self.candidatura, ler_site=self.site)
        with open(caminho, "rb") as arquivo:
            conteudo = arquivo.read()
        self.assertTrue(conteudo.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", conteudo)
        self.assertTrue(os.path.basename(caminho).startswith(f"entrevista_{self.candidatura}_Empresa_Boa"))
        self.assertIn("PREPARAÇÃO PARA A ENTREVISTA", cand_db.obter(self.candidatura)["preparacao"])

    def test_reaproveita_o_roteiro_salvo(self):
        cand_db.atualizar(self.candidatura, preparacao="ROTEIRO SALVO")
        with mock.patch.object(pacote.entrevistas, "preparar_entrevista") as preparar:
            pacote.gerar(self.candidatura, ler_site=self.site)
        preparar.assert_not_called()


class TestTelas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        cand_gui._refs["root"] = self.root
        self.pagina = ctk.CTkFrame(self.root)
        self.toast = mock.patch.object(cand_gui.tema, "mostrar_toast")
        self.toast.start()

    def tearDown(self):
        self.toast.stop()
        cand_gui._refs.pop("root", None)
        self.pagina.destroy()
        self.ambiente.encerrar()

    def test_o_que_foi_enviado_mostra_o_registro_e_abre_o_curriculo(self):
        c = cand_db.registrar_candidatura("rh@x.com", vaga="Caixa")
        registro.guardar_envio(c, "E-mail", "rh@x.com", "Candidatura", "Mensagem que saiu", self.ambiente.curriculo, "O anúncio")
        refs = cand_gui.abrir_registro(c, modal=False)
        self.assertIn("Mensagem que saiu", refs["caixa"].get("1.0", "end"))
        botoes = [w.cget("text") for w in refs["botoes"].winfo_children()]
        self.assertIn("📄 Abrir o currículo enviado", botoes)
        self.assertNotIn("🖼 Ver o anúncio original", botoes)
        refs["dialogo"].destroy()

    def test_candidatura_antiga_abre_sem_erro(self):
        refs = cand_gui.abrir_registro(cand_db.registrar_candidatura("rh@x.com", texto_vaga="Anúncio"), modal=False)
        self.assertIn("anterior ao registro", refs["caixa"].get("1.0", "end"))
        refs["dialogo"].destroy()

    def test_botao_do_pacote_na_entrevista(self):
        c = cand_db.registrar_candidatura("whatsapp:61900004333", vaga="Caixa")
        cand_db.agendar_entrevista(c, datetime.now() + timedelta(days=1))
        refs = cand_gui.abrir_entrevista(c, modal=False)
        with mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda f, *a: f(*a)), mock.patch.object(cand_gui, "na_ui", side_effect=lambda f, *a: f(*a)), \
                mock.patch.object(cand_gui, "_abrir_arquivo") as abrir:
            refs["gerar_pacote"]()
        self.assertTrue(abrir.call_args.args[0].endswith(".pdf"))
        cand_gui.tema.mostrar_toast.assert_called_once()
        refs["dialogo"].destroy()

    def test_falha_no_pacote_avisa(self):
        c = cand_db.registrar_candidatura("whatsapp:61900004333", vaga="Caixa")
        refs = cand_gui.abrir_entrevista(c, modal=False)
        with mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda f, *a: f(*a)), mock.patch.object(cand_gui, "na_ui", side_effect=lambda f, *a: f(*a)), \
                mock.patch.object(cand_gui.pacote_entrevista, "gerar", side_effect=OSError("disco cheio")):
            refs["gerar_pacote"]()
        self.assertIn("disco cheio", cand_gui.tema.mostrar_toast.call_args.args[2])
        refs["dialogo"].destroy()


if __name__ == "__main__":
    unittest.main()
