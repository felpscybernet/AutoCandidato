"""Agenda no celular e promessas de retorno (agenda.py): link do Google Agenda, .ics conferido linha a linha, feriados e dias úteis, e
cada jeito de prometer retorno com um 'agora' fixo, incluindo virada de mês e de ano."""
import os
import unittest
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from apoio import AmbienteDeTeste

import modules.agenda as agenda
import modules.candidaturas as cand_db
import modules.notificacoes as notificacoes
import modules.proximas_acoes as proximas_acoes
import modules.respostas_rapidas as respostas
import modules.telegram_bot as telegram


def _utc(momento):
    return momento.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # O fuso do PC (no GitHub Actions é UTC)


class TestAgendaDoCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.cid = cand_db.registrar_candidatura("whatsapp:61900001234", vaga="Atendente; Caixa", empresa="Silva & Filhos, Ltda")
        self.quando = datetime(2026, 11, 6, 14, 0)
        self.eid = cand_db.agendar_entrevista(self.cid, self.quando, "Rua 3, Lote 5 — Luziânia", observacoes="Levar carteira de trabalho")
        self.entrevista = cand_db.entrevistas_da_candidatura(self.cid)[0]

    def test_link_do_google_agenda(self):
        link = agenda.link_google_agenda(self.entrevista, cand_db.obter(self.cid))
        self.assertTrue(link.startswith("https://calendar.google.com/calendar/render?"))
        self.assertNotIn(" ", link)
        self.assertIn("%26", link)  # O '&' do nome da empresa não quebra o link
        campos = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(link).query))
        self.assertEqual(campos["action"], "TEMPLATE")
        self.assertEqual(campos["text"], "Entrevista: Silva & Filhos, Ltda")
        self.assertEqual(campos["dates"], f"{_utc(self.quando)}/{_utc(self.quando + timedelta(hours=1))}")
        self.assertEqual(campos["location"], "Rua 3, Lote 5 — Luziânia")
        self.assertIn("Contato do recrutador: (61) 90000-1234", campos["details"])
        self.assertIn("Levar carteira de trabalho", campos["details"])

    def test_ics_linha_a_linha(self):
        bruto = agenda.arquivo_ics(self.entrevista, cand_db.obter(self.cid), sequencia=3, agora=datetime(2026, 11, 5, 9, 0))
        texto = bruto.decode("utf-8")
        self.assertTrue(texto.endswith("\r\n"))
        fisicas = texto.split("\r\n")[:-1]
        self.assertTrue(all(len(l.encode("utf-8")) <= 75 for l in fisicas), [l for l in fisicas if len(l.encode("utf-8")) > 75])
        for linha in fisicas:
            linha.encode("utf-8").decode("utf-8")  # Nenhum caractere cortado no meio
        logicas = texto.replace("\r\n ", "").split("\r\n")[:-1]
        self.assertEqual(logicas[:5], ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{agenda.PRODID}", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"])
        self.assertIn(f"UID:entrevista-{self.eid}@autocandidato.local", logicas)
        self.assertIn("SEQUENCE:3", logicas)
        self.assertIn(f"DTSTART:{_utc(self.quando)}", logicas)
        self.assertIn(f"DTSTAMP:{_utc(datetime(2026, 11, 5, 9, 0))}", logicas)
        self.assertIn("SUMMARY:Entrevista: Silva & Filhos\\, Ltda", logicas)
        self.assertIn("LOCATION:Rua 3\\, Lote 5 — Luziânia", logicas)
        descricao = next(l for l in logicas if l.startswith("DESCRIPTION:Entrevista"))
        self.assertIn("Atendente\\; Caixa", descricao)
        self.assertIn("\\nContato do recrutador", descricao)  # Quebra de linha escapada
        self.assertIn("TRIGGER:-PT2H", logicas)
        self.assertEqual(logicas[-2:], ["END:VEVENT", "END:VCALENDAR"])

    def test_remarcar_e_cancelar_atualizam_o_mesmo_evento(self):
        candidatura = cand_db.obter(self.cid)
        primeira = agenda.arquivo_ics(self.entrevista, candidatura, sequencia=1).decode("utf-8")
        cancelada = agenda.arquivo_ics(self.entrevista, candidatura, sequencia=2, cancelada=True).decode("utf-8")
        uid = next(l for l in primeira.split("\r\n") if l.startswith("UID:"))
        self.assertIn(uid, cancelada)
        self.assertIn("METHOD:CANCEL", cancelada)
        self.assertIn("STATUS:CANCELLED", cancelada)
        self.assertNotIn("VALARM", cancelada)

    def test_entrevista_confirmada_vai_para_o_celular(self):
        avisos = []
        with mock.patch.object(notificacoes, "notificar", side_effect=lambda titulo, texto, **_: avisos.append((titulo, texto))), \
                mock.patch.object(telegram, "mandar_arquivo", return_value=True) as arquivo:
            link = agenda.entrevista_confirmada(self.eid, cand_db.obter(self.cid))
        (titulo, texto), = avisos
        self.assertEqual(titulo, "📅 Entrevista confirmada: Silva & Filhos, Ltda")
        self.assertIn("06/11/2026 às 14:00", texto)
        self.assertIn(link, texto)
        nome, conteudo, legenda = arquivo.call_args.args
        self.assertEqual(nome, f"entrevista_{self.eid}.ics")
        self.assertTrue(conteudo.startswith(b"BEGIN:VCALENDAR"))
        with open(os.path.join(agenda.PASTA, nome), "rb") as guardado:
            self.assertEqual(guardado.read(), conteudo)

    def test_ics_vai_pelo_telegram_como_documento(self):
        pedidos = []

        class Resposta:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"ok": true, "result": {}}'
        with mock.patch.dict(telegram.config_mgr._current_config, telegram_token="123:abc", telegram_chat_id="777", telegram_aprovar=True), \
                mock.patch.object(telegram.urllib.request, "urlopen", side_effect=lambda pedido, timeout=0: pedidos.append(pedido) or Resposta()):
            self.assertTrue(telegram.mandar_arquivo("entrevista_1.ics", b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", "📅 Loja"))
        pedido, = pedidos
        self.assertTrue(pedido.full_url.endswith("/sendDocument"))
        self.assertIn("multipart/form-data; boundary=", pedido.headers["Content-type"])
        self.assertIn(b'name="document"; filename="entrevista_1.ics"', pedido.data)
        self.assertIn(b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", pedido.data)
        self.assertIn(b'name="chat_id"\r\n\r\n777\r\n', pedido.data)


class TestDiasUteis(unittest.TestCase):
    def test_feriados(self):
        self.assertEqual(agenda._pascoa(2026), date(2026, 4, 5))
        self.assertEqual(agenda._pascoa(2027), date(2027, 3, 28))
        feriados = agenda.feriados(2026)
        for dia in (date(2026, 2, 16), date(2026, 2, 17), date(2026, 4, 3), date(2026, 4, 21), date(2026, 6, 4), date(2026, 11, 20),
                    date(2026, 11, 30), date(2026, 12, 25)):
            self.assertIn(dia, feriados)
        self.assertNotIn(date(2026, 11, 19), feriados)

    def test_somar_dias_uteis(self):
        self.assertEqual(agenda.somar_dias_uteis(date(2026, 11, 13), 5), date(2026, 11, 23))  # Pula o fim de semana e o 20/11
        self.assertEqual(agenda.proximo_dia_util(date(2026, 11, 6)), date(2026, 11, 9))  # Sexta -> segunda
        self.assertEqual(agenda.proximo_dia_util(date(2026, 12, 24)), date(2026, 12, 28))  # Natal no meio


class TestPromessas(unittest.TestCase):
    QUARTA = datetime(2026, 11, 4, 10, 0)

    def test_cada_jeito_de_prometer(self):
        casos = (("Damos retorno até sexta-feira.", self.QUARTA, date(2026, 11, 6)),
                 ("Entraremos em contato em 5 dias úteis.", datetime(2026, 11, 13, 9, 0), date(2026, 11, 23)),
                 ("Retornamos em até 3 dias.", self.QUARTA, date(2026, 11, 7)),
                 ("Retornamos em dois dias úteis.", self.QUARTA, date(2026, 11, 6)),
                 ("Daremos uma resposta semana que vem.", self.QUARTA, date(2026, 11, 13)),
                 ("Semana que vem damos o retorno.", datetime(2026, 11, 7, 10, 0), date(2026, 11, 13)),  # Sábado: a semana que começa
                 ("O resultado sai até o fim do mês.", datetime(2026, 12, 10, 9, 0), date(2026, 12, 31)),
                 ("Retornaremos até o dia 5.", datetime(2026, 12, 20, 9, 0), date(2027, 1, 5)),
                 ("Daremos o feedback até 10/01.", datetime(2026, 12, 20, 9, 0), date(2027, 1, 10)),
                 ("Retornamos até amanhã.", self.QUARTA, date(2026, 11, 5)))
        for texto, agora, esperado in casos:
            with self.subTest(texto=texto):
                self.assertEqual(agenda.prazo_prometido(texto, agora), esperado)

    def test_o_que_nao_e_promessa(self):
        for texto in ("Daremos retorno até 18h.", "Pode vir até sexta?", "Em breve retornaremos.", "Obrigado pelo seu interesse!",
                      "Daremos retorno até as 14:30"):
            with self.subTest(texto=texto):
                self.assertIsNone(agenda.prazo_prometido(texto, self.QUARTA))

    def test_acompanhamento_e_educado_e_curto(self):
        texto = agenda.texto_de_acompanhamento({"vaga": "Repositor"}, date(2026, 11, 6), "Maria")
        self.assertIn("até 06/11", texto)
        self.assertIn("Repositor", texto)
        self.assertTrue(texto.endswith("Maria"))
        self.assertLess(len(texto.split()), 45)


class TestPromessaNaCandidatura(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.cid = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Vendedora", empresa="Loja Boa", remetente="eu@gmail.com",
                                                 data=(datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S"))

    def test_guarda_e_a_resposta_nova_cumpre(self):
        prazo = agenda.registrar_promessa(cand_db.obter(self.cid), "Recebemos! Damos retorno até sexta.", datetime(2026, 11, 4, 10, 0), "<r1@x>")
        self.assertEqual(prazo, date(2026, 11, 6))
        self.assertEqual(cand_db.obter(self.cid)["retorno_prometido"], "2026-11-06")
        self.assertTrue(any("Prometeram retorno até 06/11/2026" in e["descricao"] for e in cand_db.eventos(self.cid)))
        agenda.registrar_promessa(cand_db.obter(self.cid), "Você pode vir na segunda?", datetime(2026, 11, 6, 10, 0), "<r2@x>")
        self.assertEqual(cand_db.obter(self.cid)["retorno_prometido"], "")  # Ele voltou a escrever: a promessa foi cumprida

    def test_vencida_vira_cobrar_retorno_com_o_acompanhamento_pronto(self):
        prazo = date.today() - timedelta(days=10)
        cand_db.promessa_salvar(self.cid, prazo.isoformat())
        self.assertEqual([c["id"] for c, _ in agenda.promessas_vencidas()], [self.cid])
        self.assertEqual(agenda.promessas_vencidas(prazo), [])  # No dia do prazo ainda não
        acao = next(a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.COBRAR)
        self.assertEqual((acao["candidatura_id"], acao["pagina"]), (self.cid, "responder"))
        self.assertIn(f"até {prazo:%d/%m}", acao["detalhe"])
        titulo, texto = respostas.sugerir("", cand_db.obter(self.cid), {"seu_primeiro_nome": "Maria"})[0]
        self.assertEqual(titulo, respostas.ACOMPANHAMENTO)
        self.assertIn(f"até {prazo:%d/%m}", texto)
        cand_db.alterar_status(self.cid, cand_db.RECUSADO)
        self.assertEqual(agenda.promessas_vencidas(), [])  # Candidatura encerrada não é cobrada


if __name__ == "__main__":
    unittest.main()
