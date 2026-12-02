"""Revisão de 23/11/2026 (4.24.2): a mesma vaga saiu duas vezes, e um assunto saiu 'Identifique a Vendas ao enviar o e-mail!'.

Às 10:15 e às 10:16 de 23/11/2026 a vaga 'Vendedor Interno' foi para o mesmo e-mail duas vezes: dois envios dela correram juntos (a carta
da IA, com o Gemini sobrecarregado, levou um minuto) e nenhum conferia se o outro já tinha mandado. Às 10:16 o anúncio de uma papelaria dizia
'Identifique a vaga pretendida ao enviar o e-mail!', a leitura guardou a frase como o assunto pedido, e o currículo saiu com o assunto
'Identifique a Vendas ao enviar o e-mail!' (outras três vagas da loja estavam agendadas para o dia seguinte do mesmo jeito)."""
import threading
import time
import unittest
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
import modules.candidaturas as cand_db
import modules.checklist_envio as checklist
import modules.email_manager as email_mgr
import modules.utils as utils
import modules.vagas_whatsapp as vagas

NOME = "Maria Silva"
PEDIDO_REAL = "Identifique a vaga pretendida ao enviar o e-mail!"  # O texto que a leitura guardou em 23/11/2026
EMAIL = "rh@empresa.com.br"


class TestAssuntoQueEhUmPedido(unittest.TestCase):
    def test_o_pedido_vira_a_vaga(self):
        for cargo in ("Vendas", "Estoque", "Repositor", "Motorista"):
            self.assertEqual(utils.preencher_assunto_pedido(PEDIDO_REAL, NOME, cargo), cargo)

    def test_outros_jeitos_de_pedir(self):
        casos = {"Informe no assunto o cargo e seu nome": "Vendas - Maria Silva",
                 "Favor colocar a vaga desejada no assunto": "Vendas",
                 "Coloque seu nome completo no assunto": "Maria Silva",
                 "Indique a função ao enviar o currículo": "Vendas",
                 "vaga de pretenção": "Vendas",  # 10/11/2026: saiu assim, ao pé da letra
                 "Cargo de sua pretensão": "Vendas"}
        for pedido, esperado in casos.items():
            self.assertEqual(utils.preencher_assunto_pedido(pedido, NOME, "Vendas"), esperado, pedido)

    def test_assuntos_reais_continuam_iguais(self):
        for pedido in ("Digitador/Recepção", "Currículo – CRC Comercial – Santorini Clinic", "Confirmação de Entrevista – Vaga de Arte-Finalista / Marketing",
                       "Vaga – Suporte Técnico de TI", "AUXILIAR ADMINISTRATIVO", "Divulgação – Sobradinho", "Vaga_ASS.ASSESS 11.26"):
            self.assertEqual(utils.preencher_assunto_pedido(pedido, NOME, "Vendas"), pedido, pedido)
        self.assertEqual(utils.preencher_assunto_pedido("Vaga Recepção + seu nome", NOME, "Recepção"), "Vaga Recepção - Maria Silva")


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.smtp = SmtpFalso()
        smtp = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        smtp.start()
        self.addCleanup(smtp.stop)

    def _vaga(self, **extra):
        dados = dict(cargo="Vendedor Interno", email=EMAIL, decisao=vagas.AGUARDANDO, texto=f"Vaga de Vendedor Interno: currículo para {EMAIL}")
        return cand_db.registrar_vaga_recebida(**{**dados, **extra})


class TestUmEnvioSoPorVaga(Base):
    def test_dois_envios_juntos_mandam_um_email(self):
        vaga_id = self._vaga()
        montar = vagas.montar_email

        def devagar(*args, **kwargs):  # A carta da IA levando tempo, como às 10:15 de 23/11/2026
            time.sleep(0.3)
            return montar(*args, **kwargs)
        resultados = []
        with mock.patch.object(vagas, "montar_email", side_effect=devagar):
            envios = [threading.Thread(target=lambda: resultados.append(vagas.enviar_vaga_registrada(vaga_id))) for _ in range(2)]
            for envio in envios:
                envio.start()
            for envio in envios:
                envio.join()
        self.assertEqual(len(self.smtp.enviados), 1)
        self.assertEqual(sorted(ok for ok, _ in resultados), [False, True])
        self.assertIn((False, vagas.JA_SAINDO), resultados)
        self.assertEqual(len(cand_db.candidaturas_do_destino(EMAIL)), 1)
        self.assertEqual(vagas._enviando, set())  # Terminou: a vaga não fica presa como "saindo"

    def test_a_vaga_que_ja_saiu_nao_sai_de_novo(self):
        vaga_id = self._vaga()
        self.assertTrue(vagas.enviar_vaga_registrada(vaga_id)[0])
        self.assertEqual(vagas.enviar_vaga_registrada(vaga_id), (False, vagas.JA_SAINDO))
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_a_revisao_aberta_antes_do_outro_envio_nao_manda_de_novo(self):
        vaga_id = self._vaga()
        vista = cand_db.obter_vaga_recebida(vaga_id)  # A revisão abriu com a vaga esperando você
        self.assertTrue(vagas.enviar_vaga_registrada(vaga_id)[0])  # Enquanto você revisava, o 'Enviar pendentes' mandou
        self.assertEqual(vagas.enviar_email_revisado(vaga_id, "Vendedor Interno", "Texto.", "Revisado", vista=vista), (False, vagas.JA_SAINDO))
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_reenviar_de_proposito_continua_valendo(self):
        vaga_id = self._vaga()
        self.assertTrue(vagas.enviar_vaga_registrada(vaga_id)[0])
        vista = cand_db.obter_vaga_recebida(vaga_id)  # Você abriu 'Enviar agora' na vaga já enviada e disse que sim, enviar de novo
        ok, detalhe = vagas.enviar_email_revisado(vaga_id, "Vendedor Interno", "Texto.", "Revisado", vista=vista)
        self.assertTrue(ok, detalhe)
        self.assertEqual(len(self.smtp.enviados), 2)

    def test_a_agenda_nao_marca_erro_na_vaga_que_esta_saindo(self):
        vaga_id = self._vaga(decisao=vagas.AGENDADA)
        vagas._enviando.add(vaga_id)  # Outro envio dela está saindo agora
        vagas._tentar_email_de_novo(cand_db.obter_vaga_recebida(vaga_id))
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.AGENDADA)
        self.assertEqual(self.smtp.enviados, [])


class TestAssuntoNoEmail(Base):
    def test_a_vaga_da_papelaria_sai_com_o_nome_da_vaga_no_assunto(self):
        vaga = {"cargo": "Estoque", "assunto_pedido": PEDIDO_REAL, "email": EMAIL, "texto": f"Estoque. {PEDIDO_REAL} {EMAIL}"}
        perfil = {"seu_nome_completo": NOME, "curriculo_path": self.ambiente.curriculo}
        with mock.patch.object(vagas.ia, "ia_configurada", return_value=False):
            assunto, corpo, _ = vagas.montar_email(vaga, perfil, "")
        self.assertEqual(assunto, "Estoque")
        self.assertEqual(checklist.criticos(checklist.conferir("email", vaga, perfil, assunto, corpo)), [])

    def test_a_agendada_sai_com_o_assunto_certo(self):
        vaga_id = self._vaga(cargo="Repositor", assunto_pedido=PEDIDO_REAL, decisao=vagas.AGENDADA)
        ok, detalhe = vagas.enviar_vaga_registrada(vaga_id)
        self.assertTrue(ok, detalhe)
        self.assertEqual(self.smtp.enviados[0]["subject"], "Repositor")


if __name__ == "__main__":
    unittest.main()
