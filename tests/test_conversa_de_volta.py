"""Conversa de volta com quem manda as vagas (conversa_de_volta.py): os três rascunhos, o envio só com o seu clique (ou o resumo com a
chave ligada) e a linha em O que fazer hoje. O WhatsApp é a fila falsa dos testes."""
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.config_manager as config_mgr
import modules.conversa_de_volta as volta
import modules.email_manager as email_mgr
import modules.proximas_acoes as proximas_acoes
import modules.vagas_whatsapp as vagas


def _proximo_domingo(hora=20):
    hoje = datetime.now().replace(hour=hora, minute=0, second=0, microsecond=0)
    return hoje + timedelta(days=(6 - hoje.weekday()) % 7)


class BaseDaConversa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.smtp = SmtpFalso()
        envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        envio.start()
        self.addCleanup(envio.stop)
        config_mgr._current_config.update(nome_grupo_vagas="Rainha", retorno_ativo=True, retorno_tratamento="Mãe", retorno_whatsapp="",
                                          whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0)


class TestRascunhos(BaseDaConversa):
    def test_vaga_dela_sem_contato_pede_o_print(self):
        resultado, = vagas.processar_mensagem("Vaga de Auxiliar de Estoque. Salário a combinar.", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.SEM_CONTATO)
        rascunho, = cand_db.retornos_pendentes()
        self.assertEqual(rascunho["tipo"], volta.FALTOU_CONTATO)
        self.assertTrue(rascunho["texto"].startswith("Mãe, essa vaga de"))
        self.assertIn("veio sem o contato 🙈", rascunho["texto"])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])  # Nada sai sem o seu clique

    def test_so_da_rainha_e_no_maximo_tres_por_dia(self):
        vagas.processar_mensagem("Vaga de Repositor. Salário a combinar.", origem="Grupo de Vagas DF")
        self.assertEqual(cand_db.retornos_pendentes(), [])  # Outra conversa: nada
        for cargo in ("Repositor", "Caixa", "Vendedor", "Estoquista"):
            vagas.processar_mensagem(f"Vaga de {cargo}. Salário a combinar.", origem="Rainha")
        self.assertEqual(len(cand_db.retornos_pendentes()), volta.MAX_FALTOU_POR_DIA)
        config_mgr._current_config["retorno_ativo"] = False
        self.assertIsNone(volta.faltou_contato(cand_db.listar_vagas_recebidas()[0]["id"]))

    def test_vaga_antiga_nao_vira_pergunta(self):
        antiga = cand_db.registrar_vaga_recebida(origem="Rainha", message_id="m-velha", cargo="Caixa", decisao=vagas.SEM_CONTATO, texto="x",
                                                 data_mensagem=datetime.now() - timedelta(days=5))
        self.assertIsNone(volta.faltou_contato(antiga))  # Da leitura das mensagens antigas: não adianta perguntar agora
        recente = cand_db.registrar_vaga_recebida(origem="Rainha", message_id="m-nova", cargo="Caixa", decisao=vagas.SEM_CONTATO, texto="x",
                                                  data_mensagem=datetime.now() - timedelta(hours=3))
        self.assertIsNotNone(volta.faltou_contato(recente))

    def test_boa_noticia_na_hora_uma_vez(self):
        cid = cand_db.registrar_candidatura("whatsapp:61900001234", vaga="Vendedora", empresa="Loja Boa", origem="WhatsApp (Rainha)")
        vagas.registrar_resposta_do_recrutador(cand_db.obter(cid), "Oi! Pode vir fazer uma entrevista amanhã às 14h?", datetime.now(), "whatsapp:3EB0A1")
        vagas.registrar_resposta_do_recrutador(cand_db.obter(cid), "Confirmando a entrevista de amanhã às 14h.", datetime.now(), "whatsapp:3EB0A2")
        rascunho, = cand_db.retornos_pendentes()
        self.assertEqual(rascunho["texto"], "Mãe, aquela vaga de Vendedora da Loja Boa que você me mandou me chamou pra entrevista!! 🎉 Obrigado por ficar de olho 💛")
        outra = cand_db.registrar_candidatura("whatsapp:61900005678", vaga="Caixa", empresa="Mercado", origem="WhatsApp (Grupo)")
        self.assertIsNone(volta.boa_noticia(outra, cand_db.ENTREVISTA))
        self.assertIsNotNone(volta.boa_noticia(cid, cand_db.OFERTA))  # A proposta é outra notícia


class TestResumoDeDomingo(BaseDaConversa):
    def setUp(self):
        super().setUp()
        for cargo, decisao in (("Atendente", vagas.ENVIADA), ("Caixa", vagas.ENVIADA), ("Auxiliar", vagas.SEM_CONTATO)):
            cand_db.registrar_vaga_recebida(origem="Rainha", message_id=f"m-{cargo}", cargo=cargo, decisao=decisao, texto=f"Vaga de {cargo}")
        cand_db.registrar_vaga_recebida(origem="Grupo", message_id="m-outra", cargo="Outra", decisao=vagas.ENVIADA, texto="Vaga")
        a = cand_db.registrar_candidatura("rh@a.com.br", vaga="Atendente", origem="WhatsApp (Rainha)", categoria="Atendimento")
        b = cand_db.registrar_candidatura("rh@b.com.br", vaga="Caixa", origem="WhatsApp (Rainha)", categoria="Atendimento")
        cand_db.alterar_status(a, cand_db.RESPONDEU)
        cand_db.alterar_status(b, cand_db.ENTREVISTA)

    def test_numeros_e_texto(self):
        rascunho_id = volta.talvez_resumo(_proximo_domingo())
        texto = cand_db.retorno_obter(rascunho_id)["texto"]
        for trecho in ("Oi, Mãe! 💛", "📨 3 vaga(s)", "✅ Me candidatei a 2", "💬 2 responderam", "🎉 1 entrevista(s)!",
                       "⭐ O que mais deu resposta: vagas de atendimento", "🙈 1 vieram sem contato"):
            self.assertIn(trecho, texto)
        self.assertIsNone(volta.talvez_resumo(_proximo_domingo(21)))  # Uma vez por semana
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_so_domingo_a_noite(self):
        self.assertIsNone(volta.talvez_resumo(_proximo_domingo(18)))
        self.assertIsNone(volta.talvez_resumo(_proximo_domingo() - timedelta(days=1)))
        self.assertEqual(cand_db.retornos_pendentes(), [])

    def test_com_a_chave_e_o_numero_sai_sozinho_no_horario(self):
        config_mgr._current_config.update(retorno_resumo_sozinho=True, retorno_whatsapp="(61) 90000-4321")
        volta.talvez_resumo(_proximo_domingo())
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual(envio.numero, "61900004321")
        self.assertTrue(envio.resposta)
        self.assertFalse(envio.manual)  # Sozinho: respeita o horário de envio e a pausa, sem gastar o limite de currículos


class TestEnviarEJanela(BaseDaConversa):
    def setUp(self):
        super().setUp()
        cid = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Vendedora", empresa="Loja Boa", origem="WhatsApp (Rainha)")
        self.registro = volta.boa_noticia(cid, cand_db.ENTREVISTA)

    def test_sem_numero_pede_para_copiar(self):
        ok, detalhe = volta.enviar(self.registro)
        self.assertFalse(ok)
        self.assertIn("Configurações > WhatsApp", detalhe)

    def test_com_numero_sai_na_hora_com_o_texto_editado(self):
        config_mgr._current_config["retorno_whatsapp"] = "+55 61 90000-4321"
        self.assertTrue(volta.enviar(self.registro, "Mãe, me chamaram pra entrevista! 🎉")[0])
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual((envio.numero, envio.texto, envio.manual), ("61900004321", "Mãe, me chamaram pra entrevista! 🎉", True))
        envio.ao_concluir(True, "enviado")
        self.assertEqual(cand_db.retorno_obter(self.registro)["situacao"], volta.ENVIADA)
        self.assertEqual(volta.enviar(self.registro), (False, "Essa mensagem já foi enviada ou descartada."))

    def test_linha_em_o_que_fazer_hoje_e_janela(self):
        acao = next(a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.MENSAGEM_DE_VOLTA)
        self.assertEqual((acao["titulo"], acao["pagina"], acao["registro_id"]), ("Rainha", "retorno", self.registro))
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        config_mgr._current_config["retorno_whatsapp"] = "61900004321"
        janela = cand_gui.abrir_mensagem_de_volta(self.registro, modal=False)
        janela["caixa"].delete("1.0", "end")
        janela["caixa"].insert("1.0", "Mãe, deu certo! 🎉")
        with mock.patch.object(cand_gui.tema, "mostrar_toast"):
            self.assertTrue(janela["enviar"]())
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual(envio.texto, "Mãe, deu certo! 🎉")
        self.assertTrue(any(a["registro_id"] == self.registro for a in proximas_acoes.listar()))  # Na fila, ainda não saiu: a linha fica
        envio.ao_concluir(True, "enviado")
        outro = volta.faltou_contato(cand_db.registrar_vaga_recebida(origem="Rainha", message_id="m-x", cargo="Caixa", decisao=vagas.SEM_CONTATO, texto="x"))
        janela = cand_gui.abrir_mensagem_de_volta(outro, modal=False)
        with mock.patch.object(cand_gui.tema, "mostrar_toast"):
            janela["copiar"]()
        self.assertEqual(root.clipboard_get(), cand_db.retorno_obter(outro)["texto"])
        self.assertEqual(cand_db.retorno_obter(outro)["situacao"], volta.ENVIADA)
        self.assertFalse(any(a["tipo"] == proximas_acoes.MENSAGEM_DE_VOLTA for a in proximas_acoes.listar()))


if __name__ == "__main__":
    unittest.main()
