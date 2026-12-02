"""Horários livres para entrevista (agenda.py e o robô de respostas): a sua agenda da semana, os feriados, as entrevistas marcadas (com
folga para o trajeto), o conflito entre duas entrevistas e o rascunho de confirmação no dia. 'Agora' fixo em datas conhecidas."""
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_robo_respostas import BaseDoRobo, _analise, _horas_atras

import modules.agenda as agenda
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.notificacoes as notificacoes
import modules.proximas_acoes as proximas_acoes
import modules.respostas_rapidas as respostas
import modules.robo_respostas as robo

QUARTA = datetime(2026, 11, 18, 10, 0)  # O dia seguinte (19/11) é quinta; 20/11 é feriado (Consciência Negra)


class TestAgendaDaSemana(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_ler_as_faixas(self):
        faixas = agenda.faixas_da_semana("seg a sex 8h às 18h; sáb 8h às 12h")
        self.assertEqual(sorted(faixas), [0, 1, 2, 3, 4, 5])
        self.assertEqual(faixas[5], [(agenda.time(8, 0), agenda.time(12, 0))])
        manha_e_tarde = agenda.faixas_da_semana("Segunda das 9h às 12h, segunda de 14:30 às 17h, quinta-feira 13h-18h")
        self.assertEqual(manha_e_tarde[0], [(agenda.time(9, 0), agenda.time(12, 0)), (agenda.time(14, 30), agenda.time(17, 0))])
        self.assertEqual(manha_e_tarde[3], [(agenda.time(13, 0), agenda.time(18, 0))])
        self.assertEqual(agenda.faixas_da_semana("qualquer horário"), {})

    def test_dois_horarios_em_dias_diferentes_sem_feriado(self):
        config_mgr._current_config["minha_agenda_semana"] = "seg a sex 9h às 17h"
        livres = agenda.horarios_livres(2, QUARTA)
        self.assertEqual(livres, [datetime(2026, 11, 19, 9, 0), datetime(2026, 11, 23, 9, 0)])  # 20/11 é feriado; 21 e 22 são fim de semana
        self.assertEqual(agenda.descrever_horario(livres[0]), "quinta, 19/11, às 9h")
        self.assertEqual(agenda.descrever_horario(datetime(2026, 11, 19, 14, 30)), "quinta, 19/11, às 14h30")

    def test_entrevista_marcada_e_o_trajeto(self):
        config_mgr._current_config["minha_agenda_semana"] = "qui 9h às 13h; seg 9h às 12h"
        cid = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", empresa="Loja Boa")
        cand_db.agendar_entrevista(cid, datetime(2026, 11, 19, 10, 0), "Rua 1", "Presencial")  # Ocupa das 8h30 às 12h30 (com o trajeto)
        self.assertEqual(agenda.horarios_livres(2, QUARTA), [datetime(2026, 11, 23, 9, 0), datetime(2026, 11, 26, 9, 0)])  # Quinta 19 não cabe mais nada até 13h
        config_mgr._current_config["minha_agenda_semana"] = ""
        self.assertEqual(agenda.horarios_livres(2, QUARTA), [])  # Sem a agenda, o robô não propõe horário

    def test_conflito_de_entrevistas(self):
        a = cand_db.registrar_candidatura("rh@a.com.br", vaga="Caixa", empresa="Mercado A")
        b = cand_db.registrar_candidatura("rh@b.com.br", vaga="Repositor", empresa="Mercado B")
        quando = datetime.now() + timedelta(days=2)
        cand_db.agendar_entrevista(a, quando.replace(hour=14, minute=0), "Rua 1", "Presencial")
        cand_db.agendar_entrevista(b, quando.replace(hour=15, minute=0), "Rua 2", "Presencial")
        acao = next(x for x in proximas_acoes.listar() if x["tipo"] == proximas_acoes.CONFLITO)
        self.assertIn("às 14:00 e às 15:00", acao["detalhe"])
        self.assertEqual(proximas_acoes.listar()[0]["tipo"], proximas_acoes.CONFLITO)  # Vem antes de tudo

    def test_no_dia_resumo_as_7h_e_rascunho_no_responder(self):
        cid = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", empresa="Loja Boa")
        hoje = datetime.now().replace(hour=7, minute=5, second=0, microsecond=0)
        cand_db.agendar_entrevista(cid, hoje.replace(hour=14, minute=0), "Rua 1", "Presencial")
        avisos = []
        with mock.patch.object(notificacoes, "notificar", side_effect=lambda titulo, texto, **_: avisos.append((titulo, texto))):
            self.assertEqual(agenda.avisar_entrevistas_de_hoje(hoje.replace(hour=6)), 0)  # Antes das 7h
            self.assertEqual(agenda.avisar_entrevistas_de_hoje(hoje), 1)
            self.assertEqual(agenda.avisar_entrevistas_de_hoje(hoje + timedelta(minutes=1)), 0)  # Uma vez só
        titulo, texto = avisos[0]
        self.assertEqual(titulo, "📅 Hoje: Loja Boa às 14:00")
        self.assertIn("Confirmo minha presença na entrevista de hoje às 14h", texto)
        if datetime.now().hour < 14:  # A sugestão some depois do horário da entrevista
            primeira = respostas.sugerir("", cand_db.obter(cid), {"seu_primeiro_nome": "Maria"})[0]
            self.assertEqual(primeira, (respostas.CONFIRMAR_HOJE, "Bom dia! Confirmo minha presença na entrevista de hoje às 14h. Obrigado(a)! Maria"))


class TestRoboPropoeHorarios(BaseDoRobo):
    def setUp(self):
        super().setUp()
        self.cid = cand_db.registrar_candidatura("whatsapp:61900002222", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(4))
        config_mgr._current_config["minha_agenda_semana"] = "seg a sáb 9h às 17h"

    def test_os_horarios_vao_para_a_ia_e_a_resposta_espera_voce(self):
        livres = robo.horarios_para_propor()
        self.assertEqual(len(livres), 2)
        self.leituras = [_analise(categoria="pergunta", resposta=f"Olá! Tenho disponibilidade {livres[0]} ou {livres[1]}. Qual fica melhor?")]
        linha = robo.responder_whatsapp(cand_db.obter(self.cid), "Qual a sua disponibilidade para uma entrevista?", "whatsapp:3EB0H1")
        self.assertIn(f"Horários livres para entrevista (só se perguntarem a disponibilidade; ofereça os dois): {livres[0]} ou {livres[1]}", self.pedidos[0])
        self.assertIn("ofereça os dois horários, sem confirmar nada", self.pedidos[0])
        self.assertEqual(linha["situacao"], robo.ESPERANDO)
        self.assertIn("oferece horários da sua agenda", linha["motivo"])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_sem_agenda_nada_muda(self):
        config_mgr._current_config["minha_agenda_semana"] = ""
        robo.responder_whatsapp(cand_db.obter(self.cid), "Oi, Maria! Recebemos seu currículo.", "whatsapp:3EB0H2")
        self.assertNotIn("- Horários livres para entrevista (só se", self.pedidos[0])


if __name__ == "__main__":
    unittest.main()
