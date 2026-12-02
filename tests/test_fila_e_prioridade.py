"""Fila do dia: as melhores vagas saem primeiro, as duvidosas esperam você, e o e-mail que falha tenta de novo sozinho."""
import smtplib
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.inbox_monitor as inbox
import modules.prioridade_vagas as prioridade
import modules.vagas_whatsapp as vagas
import modules.whatsapp_seguranca as seguranca

VENDEDOR = "Vaga de Vendedor Externo em Ceilândia. Interessados enviar currículo pelo WhatsApp (61) 90000-4333"
DEV = "Vaga de Desenvolvedor Python em Taguatinga. Interessados enviar currículo pelo WhatsApp (61) 90000-6282"


def _hoje_as(hora, minuto=0):
    return datetime.now().replace(hour=hora, minute=minuto, second=0, microsecond=0)


class TestPrioridade(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_soma_nota_tipo_e_regiao_e_explica(self):
        pontos, fatores = prioridade.calcular({"categoria": "TI", "local": "Taguatinga", "texto": ""}, 60)
        self.assertEqual(pontos, 60 + 15 + 10)
        self.assertEqual(fatores, "nota 60, TI +15, Taguatinga +10")

    def test_sem_nota_e_fora_da_regiao(self):
        pontos, fatores = prioridade.calcular({"categoria": "Operacional", "local": "São Paulo", "texto": ""}, None)
        self.assertEqual((pontos, fatores), (50, "sem nota (50)"))

    def test_tipo_que_responde_mais_ganha_pontos_so_com_historico_suficiente(self):
        for i in range(6):
            cand_db.registrar_candidatura(f"ti{i}@x.com", categoria="TI")
            cand_db.registrar_candidatura(f"op{i}@x.com", categoria="Operacional")
        self.assertEqual(prioridade.ajuste_do_historico("TI"), 0)  # Ninguém respondeu ainda
        for c in cand_db.listar():
            if c["categoria"] == "TI":
                cand_db.alterar_status(c["id"], cand_db.RESPONDEU)
        self.assertEqual(prioridade.ajuste_do_historico("TI"), prioridade.MAXIMO_DO_HISTORICO)
        self.assertEqual(prioridade.ajuste_do_historico("Operacional"), -prioridade.MAXIMO_DO_HISTORICO)
        self.assertEqual(prioridade.ajuste_do_historico("Atendimento"), 0)  # Sem envios desse tipo

    def test_poucos_envios_nao_mudam_nada(self):
        cand_db.registrar_candidatura("a@x.com", categoria="TI")
        self.assertEqual(prioridade.ajuste_do_historico("TI"), 0)


class TestFilaDoDia(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, nota_minima_ti=0,
                                          whatsapp_enviar_pelo_whatsapp=True, fila_janela_min=10, limite_envios_whatsapp_hora=5,
                                          limite_envios_whatsapp_dia=10)
        self.notas = mock.patch.object(vagas, "_compatibilidade", side_effect=lambda cv, vaga: 80 if "Python" in vaga["texto"] else 30)
        self.notas.start()
        config_mgr._current_config.update(nota_minima_operacional=1, nota_minima_atendimento=1)  # Pede a nota

    def tearDown(self):
        self.notas.stop()
        self.ambiente.encerrar()

    def test_vaga_espera_a_janela_e_a_melhor_sai_primeiro(self):
        vendedor, = vagas.processar_mensagem(VENDEDOR, origem="Rainha")
        dev, = vagas.processar_mensagem(DEV, origem="Rainha")
        self.assertEqual({vendedor["decisao"], dev["decisao"]}, {vagas.AGENDADA})
        self.assertEqual(vagas.liberar_agendadas(), 0)  # Ainda dentro da janela
        config_mgr._current_config.update(limite_envios_whatsapp_hora=1)
        depois = datetime.now() + timedelta(minutes=11)
        self.assertEqual(vagas.liberar_agendadas(depois), 1)
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual(envio.numero, "61900006282")  # O desenvolvedor chegou depois e saiu antes
        self.assertEqual(cand_db.obter_vaga_recebida(vendedor["id"])["decisao"], vagas.AGENDADA)

    def test_a_tabela_guarda_a_prioridade_e_o_motivo(self):
        dev, = vagas.processar_mensagem(DEV, origem="Rainha")
        vaga = cand_db.obter_vaga_recebida(dev["id"])
        self.assertEqual(vaga["prioridade"], 80 + 15 + 10)
        self.assertIn("Taguatinga +10", vaga["fatores_prioridade"])

    def test_os_ultimos_envios_do_dia_ficam_para_as_melhores(self):
        config_mgr._current_config.update(limite_envios_whatsapp_dia=2, whatsapp_reserva_dia=2, fila_janela_min=0, prioridade_alta=70)
        comum = cand_db.registrar_vaga_recebida(cargo="Atendente", whatsapp="61900000071", decisao=vagas.VIA_WHATSAPP)
        cand_db.atualizar_vaga_recebida(comum, prioridade=40)
        vagas.agendar_vaga(comum, _hoje_as(9))
        self.assertEqual(vagas.liberar_agendadas(_hoje_as(10)), 0)  # Fica reservado até as 18h
        self.assertEqual(vagas.liberar_agendadas(_hoje_as(18, 1)), 1)  # Depois, qualquer vaga pode usar

    def test_prioridade_alta_usa_a_reserva(self):
        config_mgr._current_config.update(limite_envios_whatsapp_dia=2, whatsapp_reserva_dia=2, fila_janela_min=0, prioridade_alta=70)
        boa = cand_db.registrar_vaga_recebida(cargo="Dev", whatsapp="61900000072", decisao=vagas.VIA_WHATSAPP)
        cand_db.atualizar_vaga_recebida(boa, prioridade=90)
        vagas.agendar_vaga(boa, _hoje_as(9))
        self.assertEqual(vagas.liberar_agendadas(_hoje_as(10)), 1)


class TestCartazComVariasVagas(unittest.TestCase):
    CARTAZ = "Posto de combustível contrata para a unidade de Taguatinga. Interessados chamar no WhatsApp (61) 90000-4166 com o currículo atualizado."

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        cand_db.registrar_vaga_recebida(cargo="Frentista", whatsapp="61900004166", texto=self.CARTAZ, decisao=vagas.AGENDADA)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_outro_cargo_do_mesmo_cartaz_nao_e_vaga_parecida(self):  # Em 30/10/2026, 4 das 5 vagas de um cartaz ficaram seguradas como duvidosas
        self.assertIsNone(vagas.vaga_parecida({"cargo": "Lavador de Veículos", "texto": self.CARTAZ}))

    def test_o_mesmo_cargo_continua_parecido(self):
        self.assertIsNotNone(vagas.vaga_parecida({"cargo": "Frentista", "texto": self.CARTAZ}))

    def test_sem_saber_o_cargo_continua_parecido(self):
        self.assertIsNotNone(vagas.vaga_parecida({"cargo": "", "texto": self.CARTAZ}))


class TestVagasDuvidosas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.smtp = SmtpFalso()
        self.envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self.envio.start()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, segurar_duvidosas=True)

    def tearDown(self):
        self.envio.stop()
        self.ambiente.encerrar()

    def test_dois_emails_nao_saem_sozinhos(self):
        resultado, = vagas.processar_mensagem("Vaga de Auxiliar. Currículo para rh@empresa.com.br ou vagas@empresa.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertIn("mais de um e-mail", resultado["motivo"])
        self.assertEqual(self.smtp.enviados, [])
        self.assertIn("mais de um e-mail", cand_db.obter_vaga_recebida(resultado["id"])["duvida"])

    def test_vaga_clara_sai_normal(self):
        resultado, = vagas.processar_mensagem("Vaga de Auxiliar. Currículo para rh@empresa.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)

    def test_baixa_confianca_da_ia(self):
        self.assertIn("certeza", vagas.motivo_de_duvida({"confianca": "baixa", "texto": "x"}, None, 0))

    def test_nota_perto_do_minimo(self):
        self.assertIn("perto do mínimo", vagas.motivo_de_duvida({"texto": "Vaga"}, 55, 50))
        self.assertEqual(vagas.motivo_de_duvida({"texto": "Vaga"}, 80, 50), "")

    def test_chave_desligada_nao_segura(self):
        config_mgr._current_config.update(segurar_duvidosas=False)
        resultado, = vagas.processar_mensagem("Vaga de Auxiliar. Currículo para rh@empresa.com.br ou vagas@empresa.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)

    def test_anuncio_reescrito_fica_para_conferir(self):
        original = ("Estamos contratando Auxiliar Administrativo para a loja de Taguatinga. Requisitos: ensino médio completo e "
                    "boa comunicação. Enviar currículo para vagas@lojaboa.com.br")
        reescrito = ("Estamos contratando Auxiliar Administrativo para nossa loja de Taguatinga! Requisitos: ensino médio completo e "
                     "boa comunicação. Enviar currículo para selecao@lojaboa.com.br")
        vagas.processar_mensagem(original, origem="Rainha")
        resultado, = vagas.processar_mensagem(reescrito, origem="Josiel")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertIn("parece com a vaga", resultado["motivo"])

    def test_vagas_diferentes_da_mesma_empresa_nao_se_confundem(self):
        vagas.processar_mensagem("Loja Boa contrata Auxiliar de Estoque em Taguatinga, experiência com conferência de mercadorias. "
                                 "Currículo para rh@lojaboa.com.br", origem="Rainha")
        resultado, = vagas.processar_mensagem("Loja Boa contrata Programador Python júnior para o time de sistemas internos, remoto. "
                                              "Currículo para ti@lojaboa.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)


class _SmtpInstavel(SmtpFalso):
    """Cai nas primeiras tentativas, como uma internet oscilando."""
    def __init__(self, falhas, erro):
        super().__init__()
        self.falhas, self.erro = falhas, erro

    def send(self, *args, **kwargs):
        if self.falhas:
            self.falhas -= 1
            raise self.erro
        return super().send(*args, **kwargs)


class TestEmailQueFalha(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.esperas = mock.patch.object(email_mgr, "ESPERAS_REENVIO_SEG", (0, 0))
        self.esperas.start()
        self.dados = {"email_usuario": "eu@gmail.com", "email_senha": "x", "curriculo_path": self.ambiente.curriculo,
                      "_nome_perfil": "Teste", "seu_nome_completo": "Maria Silva", "seu_primeiro_nome": "Maria"}

    def tearDown(self):
        self.esperas.stop()
        self.ambiente.encerrar()

    def _enviar(self, smtp):
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp):
            return email_mgr.enviar_mensagem(self.dados, "rh@empresa.com.br", "Assunto", "Corpo", "Modelo")

    def test_queda_de_conexao_tenta_de_novo(self):
        smtp = _SmtpInstavel(2, smtplib.SMTPServerDisconnected("Connection unexpectedly closed"))
        ok, detalhe, _ = self._enviar(smtp)
        self.assertTrue(ok, detalhe)
        self.assertEqual(len(smtp.enviados), 1)

    def test_desiste_depois_das_tentativas(self):
        ok, detalhe, _ = self._enviar(_SmtpInstavel(3, ConnectionResetError("conexão caiu")))
        self.assertFalse(ok)
        self.assertIn("conexão caiu", detalhe)

    def test_senha_errada_nao_repete(self):
        smtp = _SmtpInstavel(1, smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted"))
        ok, detalhe, _ = self._enviar(smtp)
        self.assertFalse(ok)
        self.assertIn("Senha de app", detalhe)
        self.assertEqual(smtp.enviados, [])
        self.assertEqual(smtp.falhas, 0)

    def test_erro_de_conexao_na_agenda_tenta_de_novo_sozinho(self):
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO)
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Auxiliar", email="rh@empresa.com.br", decisao=vagas.ERRO, motivo="Connection closed")
        agora = datetime.now()
        self.assertEqual(vagas.reagendar_falhas(agora), 1)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.AGENDADA)
        smtp = SmtpFalso()
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp):
            vagas.liberar_agendadas(agora + timedelta(minutes=vagas.ESPERA_ENTRE_TENTATIVAS_MIN, seconds=1))
        self.assertEqual(len(smtp.enviados), 1)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.ENVIADA)

    def test_falha_de_novo_conta_a_tentativa(self):
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO)
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Auxiliar", email="rh@empresa.com.br", decisao=vagas.ERRO, motivo="Connection closed")
        agora = datetime.now()
        vagas.reagendar_falhas(agora)
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=_SmtpInstavel(9, ConnectionResetError("caiu"))):
            vagas.liberar_agendadas(agora + timedelta(minutes=vagas.ESPERA_ENTRE_TENTATIVAS_MIN, seconds=1))
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual((vaga["decisao"], vaga["tentativas_envio"]), (vagas.ERRO, 1))

    def test_senha_errada_nao_volta_para_a_agenda(self):
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO)
        cand_db.registrar_vaga_recebida(cargo="Auxiliar", email="rh@empresa.com.br", decisao=vagas.ERRO,
                                        motivo="Usuário/senha recusados pelo Gmail. Use uma 'Senha de app'.")
        self.assertEqual(vagas.reagendar_falhas(), 0)


class TestMotivosDeRecusa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_reconhece_o_motivo(self):
        for texto, motivo in (("A vaga já foi preenchida, obrigado.", "Vaga encerrada"),
                              ("Buscamos alguém com mais experiência na área.", "Falta de experiência"),
                              ("Sua pretensão salarial ficou acima da faixa.", "Salário"),
                              ("Procuramos quem reside próximo ao local de trabalho.", "Distância"),
                              ("Seguimos com outro candidato.", "Perfil"),
                              ("Infelizmente não seguiremos.", inbox.SEM_MOTIVO)):
            self.assertEqual(inbox.motivo_da_recusa(texto), motivo, texto)

    def test_conta_as_recusas_por_motivo(self):
        for i, motivo in enumerate(("Salário", "Salário", "Perfil")):
            c = cand_db.registrar_candidatura(f"rh{i}@x.com")
            cand_db.registrar_resposta(c, f"m{i}", cand_db.agora(), "rh", "Retorno", cand_db.RECUSADO, "Recusa", motivo_recusa=motivo)
        self.assertEqual(cand_db.motivos_de_recusa(), {"Salário": 2, "Perfil": 1})

    def test_recusa_pelo_whatsapp_guarda_o_motivo(self):
        c = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora")
        vagas.registrar_resposta_do_recrutador(cand_db.obter(c), "Infelizmente a vaga já foi preenchida.", datetime.now(), "whatsapp:1")
        self.assertEqual(cand_db.obter(c)["motivo_recusa"], "Vaga encerrada")


if __name__ == "__main__":
    unittest.main()
