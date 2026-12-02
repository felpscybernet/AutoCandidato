"""Prazo, urgência e condições tirados do anúncio, e o que eles mudam na fila."""
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.condicoes_vaga as condicoes
import modules.config_manager as config_mgr
import modules.prazos_vaga as prazos
import modules.prioridade_vagas as prioridade
import modules.vagas_whatsapp as vagas
import modules.whatsapp_seguranca as seguranca

HOJE = date(2026, 10, 30)  # Uma sexta-feira
CONTATO = "Currículo pelo WhatsApp (61) 90000-4333"


def _prazo(texto, **extras):
    return prazos.extrair_prazo(texto, HOJE, **extras)[0]


class TestPrazo(unittest.TestCase):
    def test_datas_escritas_de_varios_jeitos(self):
        for texto, esperado in (("Inscrições até 10/11", date(2026, 11, 10)), ("Envie até o dia 5 de novembro", date(2026, 11, 5)),
                                ("Prazo: 15/11/2026", date(2026, 11, 15)), ("Vaga válida até 12/11/26", date(2026, 11, 12)),
                                ("Encerra em 01.12.2026", date(2026, 12, 1)), ("Currículos até amanhã!", date(2026, 10, 31)),
                                ("Somente hoje", HOJE), ("Mande até segunda", date(2026, 11, 2)), ("Até sexta", HOJE),
                                ("Recebemos até dia 15", date(2026, 11, 15)), ("Recebemos até dia 31", date(2026, 10, 31)),
                                ("Até esta semana", date(2026, 11, 1)), ("Até 15/01", date(2027, 1, 15))):
            with self.subTest(texto):
                self.assertEqual(_prazo(texto), esperado)

    def test_o_que_parece_prazo_mas_nao_e(self):
        for texto in ("De segunda até sexta, das 8h às 18h", "Segunda-feira até sábado", "Salário até 2.100,00", "Idade até 20-30 anos",
                      "Até 5 km da loja", "Vaga de Vendedor", "Entregar até 18.30", ""):
            with self.subTest(texto):
                self.assertIsNone(_prazo(texto))

    def test_guarda_o_trecho_do_anuncio(self):
        self.assertEqual(prazos.extrair_prazo("Envie até 10/11 sem falta", HOJE)[1], "ate 10/11")

    def test_data_que_ja_passou_fica_no_passado(self):
        self.assertEqual(_prazo("Até 15/09"), date(2026, 9, 15))
        self.assertLess(prazos.dias_restantes("2026-09-15", HOJE), 0)

    def test_dia_do_evento_so_conta_na_entrega_pessoal(self):
        texto = "Compareça dia 05/11 às 9h"
        self.assertIsNone(_prazo(texto))
        self.assertEqual(_prazo(texto, presencial=True), date(2026, 11, 5))

    def test_data_do_feirao(self):  # Texto real
        texto = "Auxiliar de Produção - Feirão de Oportunidades ASAP Facilities, 30/10/2026, das 09h às 14h, no Aeroporto"
        self.assertEqual(_prazo(texto, presencial=True), HOJE)
        self.assertIsNone(_prazo(texto))

    def test_linha_so_com_a_data_e_o_dia_do_anuncio(self):
        self.assertIsNone(_prazo("VAGA 28/10/2026\nCompareça com currículo", presencial=True))

    def test_rotulo_da_tabela(self):
        for prazo, esperado in (("", "—"), ("2026-10-29", "Venceu"), ("2026-10-30", "Vence hoje"), ("2026-10-31", "Vence amanhã"), ("2026-11-03", "4 dias")):
            self.assertEqual(prazos.rotulo(prazo, hoje=HOJE), esperado)
        self.assertEqual(prazos.rotulo("", True, HOJE), "🔥")
        self.assertEqual(prazos.rotulo("2026-10-30", True, HOJE), "🔥 Vence hoje")

    def test_urgencia(self):
        for texto in ("URGENTE: vendedor", "Contratação imediata", "Início imediato", "Entrevista amanhã", "Últimas vagas"):
            self.assertTrue(prazos.urgencia(texto), texto)
        self.assertEqual(prazos.urgencia("Vaga de Vendedor"), "")

    def test_pressa(self):
        self.assertTrue(prazos.tem_pressa({"urgente": 1}, HOJE))
        self.assertTrue(prazos.tem_pressa({"prazo": "2026-10-31"}, HOJE))
        self.assertFalse(prazos.tem_pressa({"prazo": "2026-11-20"}, HOJE))
        self.assertFalse(prazos.tem_pressa({"prazo": ""}, HOJE))


class TestCondicoes(unittest.TestCase):
    def test_anuncio_completo(self):
        achado = condicoes.extrair("Salário R$ 1.800,00 + comissão. CLT, escala 6x1, VT, VR e plano de saúde. Exige CNH B e 2 anos de experiência. Presencial.")
        self.assertEqual(achado["salario"], "R$ 1.800,00")
        self.assertEqual((achado["contrato"], achado["jornada"], achado["modalidade"]), ("CLT", "6x1", "Presencial"))
        self.assertCountEqual(achado["beneficios"], ["Vale-transporte", "Vale-refeição", "Plano de saúde", "Comissão"])
        self.assertEqual(achado["exigencias"], ["CNH B", "2 anos de experiência"])

    def test_faixa_de_salario_e_jornada(self):
        self.assertEqual(condicoes.extrair("De R$ 1.800 a R$ 2.200")["salario"], "R$ 1.800 a R$ 2.200")
        self.assertEqual(condicoes.extrair("44 horas semanais")["jornada"], "44 horas semanais")
        self.assertEqual(condicoes.extrair("Das 08h às 18h")["jornada"], "Das 08h às 18h")

    def test_sem_informacao_fica_nao_informado(self):
        vazio = condicoes.extrair("Vaga de vendedor")
        self.assertIn("Salário: Não informado", condicoes.texto(vazio))
        self.assertIn("Exigências: Nenhuma encontrada", condicoes.texto(vazio))
        self.assertEqual(condicoes.em_json(vazio), "")

    def test_nao_confunde_com_outra_coisa(self):
        self.assertEqual(condicoes.extrair("Horário a combinar")["salario"], "")
        self.assertEqual(condicoes.extrair("Salário: a combinar")["salario"], "A combinar")
        self.assertEqual(condicoes.extrair("Vá até a loja")["beneficios"], [])
        self.assertEqual(condicoes.extrair("Horário das 08h às 18h")["jornada"], "das 08h às 18h")
        self.assertEqual(condicoes.extrair("Chega às 18h")["jornada"], "")

    def test_valor_de_beneficio_ou_comissao_nao_e_salario(self):  # Textos reais
        self.assertEqual(condicoes.extrair("Vale Alimentação (R$ 28,00/Dia), Vale Transporte")["salario"], "")
        self.assertEqual(condicoes.extrair("Comissões que podem chegar de R$ 2.000 a R$ 3.000; 100% home office")["salario"], "")
        self.assertEqual(condicoes.extrair("Salário fixo: R$ 1.600,00, Vale-Transporte (VT): R$ 450,00, SALÁRIO TOTAL R$ 2.500,00")["salario"], "R$ 1.600,00")
        self.assertEqual(condicoes.extrair("Vale-transporte, salário R$ 1.500")["salario"], "R$ 1.500")
        self.assertEqual(condicoes.extrair("Vale transporte de R$ 300. Ganhos de até R$ 3.400,00")["salario"], "R$ 3.400,00")
        self.assertEqual(condicoes.extrair("Ganha R$ 40 por dia")["salario"], "")

    def test_turno_a_escolher_nao_e_exigencia(self):  # Texto real
        self.assertEqual(condicoes.extrair("Horários disponíveis: Diurno 07:00 às 16:00, Noturno 15:00 às 00:00.")["exigencias"], [])
        self.assertEqual(condicoes.extrair("Trabalho noturno")["exigencias"], ["Trabalho noturno"])

    def test_desejavel_nao_e_exigencia(self):
        self.assertEqual(condicoes.extrair("CNH desejável. Carro próprio não é necessário.")["exigencias"], [])
        self.assertEqual(condicoes.extrair("Precisa de CNH e carro próprio")["exigencias"], ["CNH", "Carro próprio"])

    def test_conflito_com_o_que_voce_nao_tem(self):
        achado = condicoes.extrair("Exige CNH B e carro próprio")
        self.assertEqual(condicoes.conflitos(achado, "cnh, moto própria"), ["CNH B"])
        self.assertEqual(condicoes.conflitos(achado, ""), [])

    def test_json(self):
        achado = condicoes.extrair("CLT")
        self.assertEqual(condicoes.de_json(condicoes.em_json(achado)), achado)
        self.assertEqual(condicoes.de_json("quebrado"), {})
        self.assertEqual(condicoes.de_json(""), {})


class TestPrazoNaFila(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, nota_minima_atendimento=0,
                                          nota_minima_operacional=0, whatsapp_enviar_pelo_whatsapp=True, fila_janela_min=10,
                                          limite_envios_whatsapp_hora=5, limite_envios_whatsapp_dia=10)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_vaga_urgente_nao_espera_a_janela(self):
        resultado, = vagas.processar_mensagem(f"Vaga de Vendedor URGENTE em Ceilândia. {CONTATO}", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.ENVIANDO_WHATSAPP)
        self.assertEqual(len(self.ambiente.envios_whatsapp()), 1)
        vaga = cand_db.obter_vaga_recebida(resultado["id"])
        self.assertEqual(vaga["urgente"], 1)
        self.assertIn("urgente +15", vaga["fatores_prioridade"])

    def test_vaga_comum_espera_a_janela(self):
        resultado, = vagas.processar_mensagem(f"Vaga de Vendedor em Ceilândia. {CONTATO}", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGENDADA)

    def test_prazo_curto_ganha_pontos(self):
        dia = lambda dias: (date.today() + timedelta(days=dias)).isoformat()
        self.assertEqual(prioridade.calcular({"prazo": dia(1), "texto": ""}, 50), (70, "nota 50, prazo curto +20"))
        self.assertEqual(prioridade.calcular({"prazo": dia(10), "texto": ""}, 50)[0], 50)
        self.assertEqual(prioridade.calcular({"prazo": dia(-1), "texto": ""}, 50)[0], 50)  # Vencida não fura a fila

    def test_a_vaga_grava_o_prazo_e_as_condicoes(self):
        fim = date.today() + timedelta(days=5)
        resultado, = vagas.processar_mensagem(f"Vaga de Vendedor. Salário R$ 1.900,00. Currículos até {fim:%d/%m/%Y}. {CONTATO}", origem="Rainha")
        vaga = cand_db.obter_vaga_recebida(resultado["id"])
        self.assertEqual(vaga["prazo"], fim.isoformat())
        self.assertIn(f"{fim:%d/%m/%Y}", vaga["prazo_texto"])
        self.assertEqual(condicoes.de_json(vaga["condicoes"])["salario"], "R$ 1.900,00")

    def test_prazo_vencido_pede_conferida_e_nao_descarta(self):
        config_mgr._current_config.update(segurar_duvidosas=True, fila_janela_min=0)
        ontem = date.today() - timedelta(days=1)
        resultado, = vagas.processar_mensagem(f"Vaga de Vendedor em Ceilândia. Currículos até {ontem:%d/%m/%Y}. {CONTATO}", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertIn("prazo do anúncio já passou", resultado["motivo"])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_exigencia_que_voce_nao_tem_pede_conferida(self):
        config_mgr._current_config.update(segurar_duvidosas=True, fila_janela_min=0, nao_tenho="CNH")
        resultado, = vagas.processar_mensagem(f"Vaga de Vendedor em Ceilândia. Exige CNH B. {CONTATO}", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertIn("CNH B", resultado["motivo"])

    def test_vaga_que_chega_fora_do_horario_tambem_passa_pela_nota_e_pela_duvida(self):
        config_mgr._current_config.update(nota_minima_envio_automatico=50, nota_minima_atendimento=50, nota_minima_operacional=50,
                                          segurar_duvidosas=True, fila_janela_min=0)
        espera =("fora do horário de envio", datetime.now() + timedelta(hours=8))
        with mock.patch.object(seguranca, "quando_pode_enviar", return_value=espera):
            with mock.patch.object(vagas, "_compatibilidade", return_value=20):
                baixa, = vagas.processar_mensagem(f"Vaga de Vendedor em Ceilândia. {CONTATO}", origem="Rainha")
            with mock.patch.object(vagas, "_compatibilidade", return_value=95):
                boa, = vagas.processar_mensagem("Clínica no Guará contrata recepcionista com boa comunicação. Vaga com currículo pelo WhatsApp (61) 90000-6282",
                                                origem="Rainha")
                dois_telefones, = vagas.processar_mensagem("Vaga de Vendedora em Ceilândia. Currículo pelo WhatsApp (61) 90000-3082 ou (61) 90000-1230",
                                                           origem="Rainha")
        self.assertEqual(baixa["decisao"], vagas.IGNORADA)
        self.assertEqual(boa["decisao"], vagas.AGENDADA)
        self.assertEqual(cand_db.obter_vaga_recebida(boa["id"])["enviar_depois_de"], espera[1].strftime("%Y-%m-%d %H:%M:%S"))
        self.assertEqual(dois_telefones["decisao"], vagas.AGUARDANDO)
        self.assertEqual(cand_db.obter_vaga_recebida(dois_telefones["id"])["enviar_depois_de"], "")

    def test_vagas_antigas_ganham_prazo_e_condicoes_uma_vez(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Caixa", texto="Salário R$ 1.600,00. Inscrições até 10/11/2026", decisao=vagas.ENVIADA)
        presencial = cand_db.registrar_vaga_recebida(cargo="Caixa", texto="Compareça dia 05/11/2026", decisao=vagas.PRESENCIAL)
        self.assertEqual(vagas.completar_vagas_antigas(), 2)
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["prazo"], "2026-11-10")
        self.assertEqual(condicoes.de_json(vaga["condicoes"])["salario"], "R$ 1.600,00")
        self.assertEqual(cand_db.obter_vaga_recebida(presencial)["prazo"], "2026-11-05")
        self.assertEqual(vagas.completar_vagas_antigas(), 0)


if __name__ == "__main__":
    unittest.main()
