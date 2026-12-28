"""Celular: Agenda de entrevistas. A lista das próximas entrevistas (e das 'A confirmar' que já passaram), o detalhe com o roteiro do que conferir e os botões
Já fiz, Cancelada e Voltar para agendada, que só mudam o estado no segundo toque. Nada é enviado ao recrutador (aqui o e-mail iria para um SMTP falso e o WhatsApp
para a fila em memória) e o contato aparece mascarado. O relógio da função é fixo (segunda-feira, 28/12, 10h). Nomes, empresas e números são inventados."""
import json
import os
import re
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.celular_agenda as agenda_celular
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr

ADAPTADORES_REAIS = celular.ADAPTADORES  # A lista de verdade, antes de os testes trocarem por uma só com esta função
PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGORA = datetime(2026, 12, 28, 10, 0)  # segunda-feira
HOJE_15H30, AMANHA_14H, SEXTA_9H30 = datetime(2026, 12, 28, 15, 30), datetime(2026, 12, 29, 14, 0), datetime(2027, 1, 1, 9, 30)
SABADO_14H = datetime(2026, 12, 26, 14, 0)  # Passou há 2 dias
DDD, FINAL = "61", "4837"
NUMERO = f"{DDD}90000{FINAL}"  # Montados aqui: um número comprido escrito direto no arquivo confunde a faxina de privacidade
NUMERO_FORMATADO = f"({DDD}) 90000-{FINAL}"
EMAIL_RH = "ana.rh@lojaboa.test"
LINK = "https://meet.exemplo.test/abc-defg"
PALAVRAS_DA_LUPA = ("agenda", "entrevistas", "entrevista", "proximas", "local", "falta", "conferir", "fiz", "cancelada", "agendada", "recrutador", "hora", "agenda entrevistas")


def _botoes(tela):
    """Tudo que dá para tocar na tela: (rótulo, ação, dados)."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] == "botao":
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _itens(tela):
    return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _avisos(tela):
    return [b for b in tela["blocos"] if b["t"] == "aviso"]


def _tudo(tela):
    """A tela inteira como a página recebe, para conferir que um contato não aparece em lugar nenhum."""
    return json.dumps(tela, ensure_ascii=False)


def _devagar(original):
    """A mesma função, 0,3 s mais lenta: dá tempo de o segundo toque chegar enquanto o primeiro ainda está passando pela conferência."""
    def com_atraso(*args, **kwargs):
        time.sleep(0.3)
        return original(*args, **kwargs)
    return com_atraso


def _em_dois_fios(toque):
    """Dois toques ao mesmo tempo (a página não trava o botão enquanto o PC responde). Devolve as duas respostas, ou o erro de quem falhou."""
    respostas = []

    def tocar():
        try:
            respostas.append(toque())
        except Exception as erro:
            respostas.append(erro)
    fios = [threading.Thread(target=tocar) for _ in range(2)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join()
    return respostas


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.smtp, self.n = SmtpFalso(), 0
        for p in (mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp),
                  mock.patch.object(celular, "ADAPTADORES", ("celular_agenda",)), mock.patch.dict(celular._cache, {"modulos": None}),  # Só esta função na lista do celular
                  mock.patch.object(agenda_celular, "_agora", return_value=AGORA)):
            p.start()
            self.addCleanup(p.stop)

    def agir(self, acao="abrir", dados=None, campos=None):
        """O toque como a página manda: pelo motor de telas (que confere nome da ação, tamanho dos dados e a tela devolvida)."""
        return celular.agir("agenda", acao, dados or {}, campos or {})

    def tocar(self, tela, parte, para=None):
        """Toca no botão da tela cujo rótulo tem `parte` (e, se for o caso, que muda para o estado `para`)."""
        _, acao, dados = next(b for b in _botoes(tela) if parte in b[0] and (para is None or b[2].get("para") == para))
        return self.agir(acao, dados)

    def entrevista(self, quando, status=cand_db.ENTREVISTA_AGENDADA, empresa=None, vaga="Analista de Suporte", local="", modalidade="Presencial", observacoes="",
                   destinatario=None, candidatura=None):
        """Uma entrevista numa candidatura nova (ou na `candidatura`). Devolve (id da candidatura, id da entrevista)."""
        self.n += 1
        cid = candidatura or cand_db.registrar_candidatura(destinatario or f"rh{self.n}@empresa{self.n}.test", assunto="Candidatura", remetente="eu@gmail.com",
                                                           empresa=empresa or f"Empresa {self.n}", vaga=vaga)
        return cid, cand_db.agendar_entrevista(cid, quando, local, modalidade, observacoes, status)

    def estado(self, entrevista_id):
        return next(e["status"] for e in cand_db.entrevistas_listar() if e["id"] == entrevista_id)

    def mudancas_na_linha_do_tempo(self, candidatura_id):
        return [e["descricao"] for e in cand_db.eventos(candidatura_id) if e["tipo"] == "entrevista" and e["descricao"].startswith("Entrevista de ")]


class TestLista(Base):
    def test_sem_entrevista_mostra_um_texto_amigavel_e_so_os_botoes_de_sempre(self):
        tela = self.agir()
        self.assertEqual(tela["titulo"], "🕒 Agenda de entrevistas")
        self.assertIn("Nenhuma entrevista pela frente por enquanto.", _texto(tela))
        self.assertEqual(_itens(tela), [])
        self.assertEqual([b[:2] for b in _botoes(tela)], [("🎓 Preparar-me", "preparar"), ("🔄 Atualizar", "abrir")])

    def test_proximas_em_ordem_de_data_com_dia_hora_quanto_falta_local_e_estado(self):
        self.entrevista(SEXTA_9H30, cand_db.ENTREVISTA_A_CONFIRMAR, "Tecno Sul", "Técnico de TI", LINK, "Online")  # Criadas fora de ordem
        self.entrevista(AMANHA_14H, empresa="Loja Boa", vaga="Analista de Suporte", local="Rua das Flores, 120")
        _, hoje = self.entrevista(HOJE_15H30, empresa="Clínica Vida", vaga="Suporte N1", modalidade="Telefone")
        tela = self.agir()
        self.assertIn("3 entrevista(s) pela frente.", _texto(tela))
        self.assertIn("📅 Próximas (3)", _texto(tela))
        self.assertEqual([(i["rotulo"], i["detalhe"]) for i in _itens(tela)],
                         [("seg 28/12 às 15:30 · Clínica Vida — Suporte N1", "hoje, daqui a 5 h 30 min · Telefone · Agendada"),
                          ("ter 29/12 às 14:00 · Loja Boa — Analista de Suporte", "amanhã · Presencial · Rua das Flores, 120 · Agendada"),
                          ("sex 01/01 às 09:30 · Tecno Sul — Técnico de TI", f"daqui a 4 dias · Online · {LINK} · A confirmar")])
        self.assertEqual(_itens(tela)[0]["acao"], "ver")
        self.assertEqual(_itens(tela)[0]["dados"], {"id": hoje})

    def test_so_entram_as_que_ainda_vao_acontecer_e_estao_marcadas_ou_a_confirmar(self):
        self.entrevista(AMANHA_14H, cand_db.ENTREVISTA_REALIZADA)
        self.entrevista(AMANHA_14H, cand_db.ENTREVISTA_CANCELADA)
        self.entrevista(AGORA - timedelta(days=8))  # Marcada, mas o horário passou
        _, valida = self.entrevista(SEXTA_9H30, empresa="Tecno Sul")
        tela = self.agir()
        self.assertEqual([i["dados"]["id"] for i in _itens(tela)], [valida])
        self.assertIn("1 entrevista(s) pela frente.", _texto(tela))

    def test_a_confirmar_que_passou_aparece_a_parte_com_o_aviso_de_remarcar(self):
        _, passou = self.entrevista(SABADO_14H, cand_db.ENTREVISTA_A_CONFIRMAR, empresa="Café Central", vaga="Atendente de TI")
        tela = self.agir()
        texto = _texto(tela)
        self.assertIn("0 entrevista(s) pela frente e 1 com o horário já passado e ainda a confirmar.", texto)
        self.assertIn("⏰ O horário passou (1)", texto)
        self.assertNotIn("Nenhuma entrevista pela frente", texto)
        aviso, = _avisos(tela)
        self.assertFalse(aviso["ok"])
        self.assertIn("peça para remarcar no PC ou em 📬 Pendências", aviso["texto"])
        self.assertEqual([(i["rotulo"], i["detalhe"], i["dados"]) for i in _itens(tela)],
                         [("sáb 26/12 às 14:00 · Café Central — Atendente de TI", "passou há 2 dias · Presencial · A confirmar", {"id": passou})])

    def test_as_proximas_e_as_que_passaram_ficam_em_listas_separadas(self):
        _, passou = self.entrevista(SABADO_14H, cand_db.ENTREVISTA_A_CONFIRMAR)
        _, proxima = self.entrevista(AMANHA_14H)
        blocos = [b for b in self.agir()["blocos"] if b["t"] == "opcoes"]
        self.assertEqual([[i["dados"]["id"] for i in b["itens"]] for b in blocos], [[proxima], [passou]])

    def test_a_que_passou_so_aparece_quando_ainda_e_a_ultima_da_candidatura_e_nao_e_antiga(self):
        self.entrevista(AGORA - timedelta(days=8), cand_db.ENTREVISTA_A_CONFIRMAR)  # Passou há mais de 7 dias: o app já não pede para remarcar
        cid, _ = self.entrevista(SABADO_14H, cand_db.ENTREVISTA_A_CONFIRMAR)
        self.entrevista(datetime(2026, 12, 27, 10, 0), cand_db.ENTREVISTA_REALIZADA, candidatura=cid)  # Depois do convite você já foi: nada a remarcar
        self.entrevista(SABADO_14H)  # Marcada que passou: não está a confirmar
        self.entrevista(SABADO_14H, cand_db.ENTREVISTA_CANCELADA)
        _, a_resolver = self.entrevista(datetime(2026, 12, 27, 9, 0), cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertEqual([i["dados"]["id"] for i in _itens(self.agir())], [a_resolver])

    def test_cada_lista_mostra_no_maximo_12_e_diz_quantas_faltam(self):
        for i in range(15):
            self.entrevista(AMANHA_14H + timedelta(hours=i))
        for i in range(14):
            self.entrevista(AGORA - timedelta(hours=i + 1), cand_db.ENTREVISTA_A_CONFIRMAR)
        tela = self.agir()
        self.assertEqual([len(b["itens"]) for b in tela["blocos"] if b["t"] == "opcoes"], [agenda_celular.MAX_POR_LISTA] * 2)
        self.assertIn("15 entrevista(s) pela frente e 14 com o horário já passado e ainda a confirmar.", _texto(tela))
        self.assertIn("E mais 3: veja todas no PC.", _texto(tela))
        self.assertIn("E mais 2: veja todas no PC.", _texto(tela))

    def test_o_local_comprido_e_cortado_na_lista(self):
        local = "Avenida das Árvores Altas, bloco C, sala 1204, segundo andar, ao lado da farmácia"
        self.entrevista(AMANHA_14H, local=local)
        detalhe, = [i["detalhe"] for i in _itens(self.agir())]
        self.assertIn(local[:agenda_celular.MAX_LOCAL_NA_LISTA] + "… · Agendada", detalhe)
        self.assertNotIn("farmácia", detalhe)
        _, eid = self.entrevista(SEXTA_9H30, local=local)
        self.assertIn(f"Local: {local}\n", _texto(self.agir("ver", {"id": eid})))  # No detalhe vem inteiro

    def test_o_contato_do_recrutador_nao_aparece_na_lista(self):
        self.entrevista(AMANHA_14H, destinatario=EMAIL_RH)
        self.entrevista(SEXTA_9H30, destinatario=f"whatsapp:{NUMERO}")
        tela = self.agir()
        self.assertEqual(len(_itens(tela)), 2)
        for contato in (EMAIL_RH, "ana.rh", NUMERO, NUMERO_FORMATADO, "90000"):
            self.assertNotIn(contato, _tudo(tela))

    def test_acao_desconhecida_volta_para_a_lista(self):
        self.entrevista(AMANHA_14H)
        self.assertEqual(self.agir("qualquer_coisa", {"id": 1}), self.agir())


class TestFalta(unittest.TestCase):
    def test_quanto_falta_em_palavras_simples(self):
        casos = ((datetime(2026, 12, 28, 10, 0, 20), "hoje, daqui a 1 min"), (datetime(2026, 12, 28, 10, 45), "hoje, daqui a 45 min"),
                 (datetime(2026, 12, 28, 11, 0), "hoje, daqui a 1 h"), (datetime(2026, 12, 28, 15, 30), "hoje, daqui a 5 h 30 min"),
                 (datetime(2026, 12, 29, 8, 0), "amanhã"), (datetime(2026, 12, 30, 8, 0), "daqui a 2 dias"), (datetime(2027, 1, 12, 8, 0), "daqui a 15 dias"),
                 (datetime(2026, 12, 28, 9, 0), "passou hoje"), (datetime(2026, 12, 27, 23, 0), "passou ontem"), (datetime(2026, 12, 25, 8, 0), "passou há 3 dias"))
        for momento, esperado in casos:
            self.assertEqual(agenda_celular._falta(momento, AGORA), esperado, momento)

    def test_o_dia_da_semana_vem_em_portugues(self):
        dias = [datetime(2026, 12, 28) + timedelta(days=d, hours=8, minutes=5) for d in range(7)]
        self.assertEqual([agenda_celular._quando(d) for d in dias],
                         ["seg 28/12 às 08:05", "ter 29/12 às 08:05", "qua 30/12 às 08:05", "qui 31/12 às 08:05", "sex 01/01 às 08:05", "sáb 02/01 às 08:05",
                          "dom 03/01 às 08:05"])


class TestDetalhe(Base):
    def test_a_confirmar_online_mostra_tudo_o_roteiro_o_link_e_os_botoes(self):
        _, eid = self.entrevista(SEXTA_9H30, cand_db.ENTREVISTA_A_CONFIRMAR, "Tecno Sul", "Técnico de TI", LINK, "Online", "Falar com a equipe de TI.", destinatario=EMAIL_RH)
        tela = self.agir("ver", {"id": eid})
        texto = _texto(tela)
        for esperado in ("Tecno Sul — Técnico de TI", "sex 01/01 às 09:30 (daqui a 4 dias)", "Estado: A confirmar", "Modalidade: Online", f"Local: {LINK}",
                         "Contato: a***@lojaboa.test", "Observações", "Falar com a equipe de TI.", "✅ O que conferir antes",
                         "• Abra o link da reunião e teste 10 minutos antes.", "• Câmera, microfone e internet funcionando, com o aparelho carregado.",
                         "• Revise a vaga e ensaie o seu “fale sobre você” de 1 minuto (botão 🎓 Preparar-me)."):
            self.assertIn(esperado, texto)
        self.assertNotIn(EMAIL_RH, _tudo(tela))
        link, = [b for b in tela["blocos"] if b["t"] == "link"]
        self.assertEqual((link["rotulo"], link["url"]), ("🔗 Abrir o link da reunião", LINK))
        aviso, = _avisos(tela)
        self.assertFalse(aviso["ok"])
        self.assertIn("você ainda não confirmou", aviso["texto"])
        self.assertEqual(_botoes(tela), [("← Agenda", "abrir", {}), ("✔ Já fiz", "pedir_estado", {"id": eid, "para": "Realizada"}),
                                         ("✘ Cancelada", "pedir_estado", {"id": eid, "para": "Cancelada"}),
                                         ("✔ Confirmada: marcar como agendada", "pedir_estado", {"id": eid, "para": "Agendada"}),
                                         ("🎓 Preparar-me", "preparar", {"id": eid})])

    def test_marcada_presencial_tem_o_roteiro_presencial_e_so_dois_botoes_de_estado(self):
        _, eid = self.entrevista(AMANHA_14H, empresa="Loja Boa", local="Rua das Flores, 120", observacoes="Falar com a recepção.", destinatario=f"whatsapp:{NUMERO}")
        tela = self.agir("ver", {"id": eid})
        texto = _texto(tela)
        for esperado in ("ter 29/12 às 14:00 (amanhã)", "Estado: Agendada", "Modalidade: Presencial", "Local: Rua das Flores, 120", f"Contato: WhatsApp final {FINAL}",
                         "• Leve documento com foto e o currículo impresso.", "• Veja a rota antes e saia com folga: chegue 10 minutos antes."):
            self.assertIn(esperado, texto)
        self.assertEqual([b["t"] for b in tela["blocos"]].count("link"), 0)
        self.assertEqual(_avisos(tela), [])
        self.assertEqual([b[0] for b in _botoes(tela)], ["← Agenda", "✔ Já fiz", "✘ Cancelada", "🎓 Preparar-me"])
        for contato in (NUMERO, NUMERO_FORMATADO, "90000"):
            self.assertNotIn(contato, _tudo(tela))

    def test_o_roteiro_muda_com_a_modalidade(self):
        casos = (("Presencial", "• Leve documento com foto"), ("Online", "• Abra o link da reunião"), ("Online (Teams)", "• Abra o link da reunião"),
                 ("Telefone", "• Fique num lugar silencioso"), ("Híbrido", "• Confirme com o recrutador se é presencial, online ou por telefone."),
                 ("", "• Confirme com o recrutador se é presencial, online ou por telefone."))
        for modalidade, esperado in casos:
            with self.subTest(modalidade=modalidade):
                _, eid = self.entrevista(AMANHA_14H, modalidade=modalidade)
                texto = _texto(self.agir("ver", {"id": eid}))
                self.assertIn(esperado, texto)
                self.assertIn("• Revise a vaga e ensaie o seu “fale sobre você”", texto)  # A última linha vale para todas
                self.assertIn("(Roteiro geral do app, igual para toda entrevista: confira também o que o recrutador pediu.)", texto)  # É texto do app, não do recrutador
                self.assertIn(f"Modalidade: {modalidade or 'não informada'}", texto)
        self.assertNotIn("Leve documento", agenda_celular._roteiro("Online"))
        self.assertNotIn("Abra o link", agenda_celular._roteiro("Presencial"))

    def test_observacoes_escondem_telefone_e_email_e_cortam_o_que_for_longo(self):
        _, eid = self.entrevista(AMANHA_14H, observacoes=f"Falar com Ana: {NUMERO_FORMATADO} ou {EMAIL_RH}. Levar o RG.")
        tela = self.agir("ver", {"id": eid})
        self.assertIn("Falar com Ana: [telefone] ou [e-mail]. Levar o RG.\n(telefone e e-mail escondidos: veja no PC)", _texto(tela))
        for contato in (NUMERO_FORMATADO, NUMERO, EMAIL_RH, "90000"):
            self.assertNotIn(contato, _tudo(tela))
        _, longa = self.entrevista(AMANHA_14H, observacoes="Levar o RG e o currículo. " * 100)
        texto = _texto(self.agir("ver", {"id": longa}))
        self.assertIn("(texto cortado: leia inteiro no PC)", texto)
        self.assertNotIn("Levar o RG e o currículo. " * 70, texto)

    def test_sem_observacoes_nao_tem_a_secao(self):
        _, eid = self.entrevista(AMANHA_14H)
        self.assertNotIn("Observações", _texto(self.agir("ver", {"id": eid})))

    def test_o_link_da_reuniao_so_aparece_quando_e_um_link_de_verdade(self):
        casos = (("Reunião no Meet: https://meet.exemplo.test/abc-defg.", "https://meet.exemplo.test/abc-defg"), ("Rua das Flores, 120", None),
                 ("ftp://servidor.exemplo.test/sala", None), ("HTTPS://MEET.EXEMPLO.TEST/ABC", None), ("https://exemplo.test/" + "a" * (celular.MAX_LINK + 10), None), ("", None))
        for local, esperado in casos:
            with self.subTest(local=local[:40]):
                _, eid = self.entrevista(AMANHA_14H, local=local)
                tela = self.agir("ver", {"id": eid})  # O motor recusaria a tela inteira com um link que não é de site ou é grande demais
                self.assertEqual([b["url"] for b in tela["blocos"] if b["t"] == "link"], [esperado] if esperado else [])

    def test_entrevista_resolvida_nao_tem_roteiro_e_oferece_os_outros_estados(self):
        _, feita = self.entrevista(AMANHA_14H, cand_db.ENTREVISTA_REALIZADA)
        _, cancelada = self.entrevista(AMANHA_14H, cand_db.ENTREVISTA_CANCELADA)
        for id_, esperado in ((feita, ["← Agenda", "✘ Cancelada", "↩ Voltar para agendada", "🎓 Preparar-me"]),
                              (cancelada, ["← Agenda", "✔ Já fiz", "↩ Voltar para agendada", "🎓 Preparar-me"])):
            tela = self.agir("ver", {"id": id_})
            self.assertNotIn("O que conferir antes", _texto(tela))
            self.assertEqual([b[0] for b in _botoes(tela)], esperado)

    def test_a_confirmar_que_passou_avisa_para_remarcar_e_nao_mostra_o_roteiro(self):
        _, eid = self.entrevista(SABADO_14H, cand_db.ENTREVISTA_A_CONFIRMAR)
        tela = self.agir("ver", {"id": eid})
        self.assertIn("sáb 26/12 às 14:00 (passou há 2 dias)", _texto(tela))
        self.assertEqual([a["texto"] for a in _avisos(tela)], [agenda_celular.AVISO_PASSOU])  # Um aviso só: o de "ainda não confirmou" ficaria repetido
        self.assertNotIn("O que conferir antes", _texto(tela))
        self.assertEqual([b[0] for b in _botoes(tela)], ["← Agenda", "✔ Já fiz", "✘ Cancelada", "🎓 Preparar-me"])  # Como no PC: a que passou é Já fiz ou Cancelada

    def test_marcada_que_passou_pergunta_como_foi_sem_mandar_remarcar(self):
        _, eid = self.entrevista(SABADO_14H)
        avisos = [a["texto"] for a in _avisos(self.agir("ver", {"id": eid}))]
        self.assertEqual(avisos, [agenda_celular.AVISO_PASSOU_MARCADA])
        self.assertNotIn("remarcar", avisos[0])

    def test_avisa_quando_bate_com_outra_entrevista(self):
        _, a = self.entrevista(AMANHA_14H, empresa="Loja Boa")
        _, b = self.entrevista(AMANHA_14H, empresa="Café Central")
        self.assertIn("Bate com a entrevista de Café Central às 14:00.", [x["texto"] for x in _avisos(self.agir("ver", {"id": a}))][0])
        self.assertIn("Bate com a entrevista de Loja Boa às 14:00.", [x["texto"] for x in _avisos(self.agir("ver", {"id": b}))][0])

    def test_avisa_quando_cai_no_horario_de_trabalho(self):
        _, eid = self.entrevista(AMANHA_14H)
        self.assertEqual(_avisos(self.agir("ver", {"id": eid})), [])
        config_mgr._current_config.update(meu_horario_de_trabalho="seg a sex 8h às 18h")
        aviso, = _avisos(self.agir("ver", {"id": eid}))
        self.assertFalse(aviso["ok"])
        self.assertIn("Cai no seu horário de trabalho (seg a sex 8h às 18h)", aviso["texto"])

    def test_candidatura_sem_empresa_e_sem_vaga_usa_o_mesmo_titulo_da_funcao_candidaturas(self):
        cid = cand_db.registrar_candidatura("rh@semnome.test", assunto="Candidatura", remetente="eu@gmail.com")
        cand_db.atualizar(cid, empresa="", vaga="")  # O app tira a empresa do domínio do e-mail: aqui ela é apagada
        _, eid = self.entrevista(AMANHA_14H, candidatura=cid)
        self.assertIn("Sem empresa e sem vaga anotadas", _texto(self.agir("ver", {"id": eid})))
        self.assertIn("ter 29/12 às 14:00 · Sem empresa e sem vaga anotadas", _itens(self.agir())[0]["rotulo"])

    def test_id_que_nao_existe_mais_vira_aviso_em_portugues_e_volta_para_a_lista(self):
        tela = self.agir("ver", {"id": 987654})
        aviso = tela["blocos"][0]
        self.assertEqual((aviso["t"], aviso["ok"]), ("aviso", False))
        self.assertIn("Essa entrevista não existe mais", aviso["texto"])
        self.assertIn("Nenhuma entrevista pela frente", _texto(tela))

    def test_dados_impossiveis_levantam_erro(self):
        for dados in ({}, {"id": "1"}, {"id": True}, {"id": 0}, {"id": -3}, {"id": 10 ** 10}, {"id": None}, {"id": [1]}, {"id": 1.0}):
            with self.assertRaises(ValueError, msg=dados):
                self.agir("ver", dados)


class TestMudarEstado(Base):
    def test_cada_botao_so_muda_no_segundo_toque_e_so_uma_vez(self):
        casos = ((cand_db.ENTREVISTA_AGENDADA, "Já fiz", cand_db.ENTREVISTA_REALIZADA), (cand_db.ENTREVISTA_AGENDADA, "Cancelada", cand_db.ENTREVISTA_CANCELADA),
                 (cand_db.ENTREVISTA_REALIZADA, "Voltar para agendada", cand_db.ENTREVISTA_AGENDADA), (cand_db.ENTREVISTA_CANCELADA, "Já fiz", cand_db.ENTREVISTA_REALIZADA),
                 (cand_db.ENTREVISTA_A_CONFIRMAR, "Confirmada", cand_db.ENTREVISTA_AGENDADA), (cand_db.ENTREVISTA_A_CONFIRMAR, "Cancelada", cand_db.ENTREVISTA_CANCELADA))
        for antes, botao, depois in casos:
            with self.subTest(antes=antes, depois=depois):
                cid, eid = self.entrevista(AMANHA_14H, antes, empresa="Loja Boa", vaga="Analista de Suporte")
                ja_anotadas = len(self.mudancas_na_linha_do_tempo(cid))
                with mock.patch.object(cand_db, "alterar_status_entrevista", wraps=cand_db.alterar_status_entrevista) as espiao:
                    confirmar = self.tocar(self.agir("ver", {"id": eid}), botao)  # 1º toque
                    espiao.assert_not_called()
                    self.assertEqual(self.estado(eid), antes)  # Nada mudou ainda
                    self.assertEqual(len(self.mudancas_na_linha_do_tempo(cid)), ja_anotadas)
                    texto = _texto(confirmar)
                    for esperado in ("Confirme a mudança", "Nada mudou ainda: só o toque em “Sim, marcar” muda.", "Loja Boa — Analista de Suporte", "ter 29/12 às 14:00",
                                     f"De “{antes}” para “{depois}”.", "O recrutador não recebe nada: só muda a anotação no app."):
                        self.assertIn(esperado, texto)
                    self.assertEqual([b[0] for b in _botoes(confirmar)], [f"✔ Sim, marcar como {depois}", "← Voltar sem mudar"])
                    final = self.tocar(confirmar, "Sim, marcar")  # 2º toque
                    espiao.assert_called_once_with(eid, depois)
                self.assertEqual(self.estado(eid), depois)
                self.assertEqual(self.mudancas_na_linha_do_tempo(cid)[ja_anotadas:], [f"Entrevista de {AMANHA_14H:%Y-%m-%d %H:%M}: {depois.lower()}"])
                aviso, = [a for a in _avisos(final) if a["ok"]]
                self.assertEqual(aviso["texto"], f"✔ Marcada como “{depois}”.")
                self.assertIn(f"Estado: {depois}", _texto(final))  # A tela volta no detalhe, onde dá para desfazer

    def test_a_confirmacao_explica_o_efeito_de_cada_estado(self):
        _, eid = self.entrevista(AMANHA_14H)
        self.assertIn("Ela sai da lista das próximas e deixa de ser lembrada.", _texto(self.tocar(self.agir("ver", {"id": eid}), "Já fiz")))
        self.assertIn("os lembretes dela param", _texto(self.tocar(self.agir("ver", {"id": eid}), "Cancelada")))
        _, feita = self.entrevista(AMANHA_14H, cand_db.ENTREVISTA_REALIZADA)
        volta = _texto(self.tocar(self.agir("ver", {"id": feita}), "Voltar para agendada"))
        self.assertIn("Não avisa o recrutador (responda em 📬 Pendências ou pelo PC)", volta)  # Os limites aparecem na tela: o PC faz mais ao salvar a entrevista
        self.assertIn("não cria o evento na agenda do celular (isso é o Salvar entrevista, no PC)", volta)

    def test_o_que_ja_passou_so_pode_ser_ja_fiz_ou_cancelada(self):
        _, feita = self.entrevista(SABADO_14H, cand_db.ENTREVISTA_REALIZADA)
        _, a_confirmar = self.entrevista(SABADO_14H, cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertEqual([b[0] for b in _botoes(self.agir("ver", {"id": feita}))], ["← Agenda", "✘ Cancelada", "🎓 Preparar-me"])  # Sem voltar para agendada
        with mock.patch.object(cand_db, "alterar_status_entrevista") as espiao:
            for id_, de in ((feita, "Realizada"), (a_confirmar, "A confirmar")):  # Nem por um toque velho, de uma tela de antes de o horário passar
                for acao, dados in (("pedir_estado", {"id": id_, "para": "Agendada"}), ("mudar_estado", {"id": id_, "para": "Agendada", "de": de})):
                    self.assertIn(agenda_celular.SO_FEITA_OU_CANCELADA, [a["texto"] for a in _avisos(self.agir(acao, dados))], (acao, de))
            espiao.assert_not_called()
        self.tocar(self.tocar(self.agir("ver", {"id": a_confirmar}), "Já fiz"), "Sim, marcar")
        self.tocar(self.tocar(self.agir("ver", {"id": feita}), "Cancelada"), "Sim, marcar")
        self.assertEqual((self.estado(a_confirmar), self.estado(feita)), (cand_db.ENTREVISTA_REALIZADA, cand_db.ENTREVISTA_CANCELADA))

    def test_se_o_horario_passou_entre_os_dois_toques_nao_volta_para_agendada(self):
        _, eid = self.entrevista(AMANHA_14H, cand_db.ENTREVISTA_REALIZADA)
        confirmar = self.tocar(self.agir("ver", {"id": eid}), "Voltar para agendada")  # Ainda dá: a entrevista é amanhã
        agenda_celular._agora.return_value = AMANHA_14H + timedelta(hours=1)  # E então o horário passa
        tela = self.tocar(confirmar, "Sim, marcar")
        self.assertIn(agenda_celular.SO_FEITA_OU_CANCELADA, [a["texto"] for a in _avisos(tela)])
        self.assertEqual(self.estado(eid), cand_db.ENTREVISTA_REALIZADA)

    def test_voltar_sem_mudar_nao_muda(self):
        cid, eid = self.entrevista(AMANHA_14H)
        confirmar = self.tocar(self.agir("ver", {"id": eid}), "Já fiz")
        voltou = self.tocar(confirmar, "Voltar sem mudar")
        self.assertIn("Estado: Agendada", _texto(voltou))
        self.assertEqual(self.estado(eid), cand_db.ENTREVISTA_AGENDADA)
        self.assertEqual(self.mudancas_na_linha_do_tempo(cid), [])

    def test_o_segundo_toque_repetido_nao_muda_de_novo(self):
        cid, eid = self.entrevista(AMANHA_14H)
        confirmar = self.tocar(self.agir("ver", {"id": eid}), "Já fiz")
        with mock.patch.object(cand_db, "alterar_status_entrevista", wraps=cand_db.alterar_status_entrevista) as espiao:
            self.tocar(confirmar, "Sim, marcar")
            segunda = self.tocar(confirmar, "Sim, marcar")  # O toque duplo da página
            self.assertEqual(espiao.call_count, 1)
        self.assertEqual(len(self.mudancas_na_linha_do_tempo(cid)), 1)
        aviso, = _avisos(segunda)
        self.assertFalse(aviso["ok"])
        self.assertIn("já está como “Realizada”: nada mudou.", aviso["texto"])

    def test_dois_toques_ao_mesmo_tempo_em_sim_marcar_mudam_uma_vez(self):
        cid, eid = self.entrevista(AMANHA_14H)
        confirmar = self.tocar(self.agir("ver", {"id": eid}), "Cancelada")
        _, acao, dados = next(b for b in _botoes(confirmar) if "Sim, marcar" in b[0])
        with mock.patch.object(cand_db, "alterar_status_entrevista", side_effect=_devagar(cand_db.alterar_status_entrevista)) as lento:
            respostas = _em_dois_fios(lambda: self.agir(acao, dados))
            self.assertEqual(lento.call_count, 1)
        self.assertEqual([r for r in respostas if isinstance(r, Exception)], [])
        self.assertEqual(self.estado(eid), cand_db.ENTREVISTA_CANCELADA)
        self.assertEqual(len(self.mudancas_na_linha_do_tempo(cid)), 1)

    def test_se_o_estado_mudou_depois_da_conferencia_nada_muda(self):
        _, eid = self.entrevista(AMANHA_14H)
        confirmar = self.tocar(self.agir("ver", {"id": eid}), "Já fiz")  # Conferiu: de Agendada para Realizada
        cand_db.alterar_status_entrevista(eid, cand_db.ENTREVISTA_CANCELADA)  # Entre os dois toques você cancelou no PC
        with mock.patch.object(cand_db, "alterar_status_entrevista") as espiao:
            tela = self.tocar(confirmar, "Sim, marcar")
            espiao.assert_not_called()
        self.assertIn("O estado mudou depois que você conferiu (agora é “Cancelada”): nada foi alterado.", _texto(tela))
        self.assertEqual(self.estado(eid), cand_db.ENTREVISTA_CANCELADA)

    def test_entrevista_que_ja_esta_no_estado_pedido_nao_muda_nada(self):
        _, eid = self.entrevista(AMANHA_14H, cand_db.ENTREVISTA_REALIZADA)
        with mock.patch.object(cand_db, "alterar_status_entrevista") as espiao:
            for acao, dados in (("pedir_estado", {"id": eid, "para": "Realizada"}), ("mudar_estado", {"id": eid, "para": "Realizada", "de": "Agendada"})):
                self.assertIn("já está como “Realizada”: nada mudou.", _texto(self.agir(acao, dados)))
            espiao.assert_not_called()

    def test_id_que_nao_existe_mais_vira_aviso_em_portugues_e_nada_muda(self):
        with mock.patch.object(cand_db, "alterar_status_entrevista") as espiao:
            for acao, dados in (("ver", {"id": 987654}), ("pedir_estado", {"id": 987654, "para": "Realizada"}),
                                ("mudar_estado", {"id": 987654, "para": "Realizada", "de": "Agendada"})):
                aviso = self.agir(acao, dados)["blocos"][0]
                self.assertEqual((aviso["t"], aviso["ok"]), ("aviso", False), acao)
                self.assertIn("Essa entrevista não existe mais", aviso["texto"])
            espiao.assert_not_called()

    def test_dados_impossiveis_levantam_erro_e_nada_muda(self):
        cid, eid = self.entrevista(AMANHA_14H)
        with mock.patch.object(cand_db, "alterar_status_entrevista") as espiao:
            for acao in ("pedir_estado", "mudar_estado"):
                for dados in ({}, {"id": "1"}, {"id": True}, {"id": 0}, {"id": -3}, {"id": 10 ** 10}, {"id": None}, {"id": [1]}):
                    with self.assertRaises(ValueError, msg=(acao, dados)):
                        self.agir(acao, {**dados, "para": "Realizada", "de": "Agendada"})
                for para in ("Excluída", "A confirmar", "", None, 5, ["Realizada"], {"a": 1}, True):  # Só Realizada, Cancelada e Agendada são destinos
                    with self.assertRaises(ValueError, msg=(acao, para)):
                        self.agir(acao, {"id": eid, "para": para, "de": "Agendada"})
                with self.assertRaises(ValueError):
                    self.agir(acao, {"id": eid, "de": "Agendada"})  # Sem o estado de destino
            for de in ("Outra", "", None, 3, ["Agendada"], "agendada"):
                with self.assertRaises(ValueError, msg=de):
                    self.agir("mudar_estado", {"id": eid, "para": "Realizada", "de": de})
            espiao.assert_not_called()
        self.assertEqual(self.estado(eid), cand_db.ENTREVISTA_AGENDADA)
        self.assertEqual(self.mudancas_na_linha_do_tempo(cid), [])

    def test_nenhum_e_mail_nem_whatsapp_sai_em_nenhum_toque(self):
        _, eid = self.entrevista(AMANHA_14H, cand_db.ENTREVISTA_A_CONFIRMAR, destinatario=EMAIL_RH)
        _, zap = self.entrevista(AMANHA_14H, destinatario=f"whatsapp:{NUMERO}")
        for id_, botao in ((eid, "Confirmada"), (zap, "Cancelada"), (eid, "Já fiz")):
            self.tocar(self.tocar(self.agir("ver", {"id": id_}), botao), "Sim, marcar")
        self.agir()
        self.assertEqual(self.smtp.enviados, [])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_a_entrevista_que_saiu_da_lista_some_das_proximas(self):
        _, eid = self.entrevista(AMANHA_14H)
        _, outra = self.entrevista(SEXTA_9H30)
        self.tocar(self.tocar(self.agir("ver", {"id": eid}), "Já fiz"), "Sim, marcar")
        self.assertEqual([i["dados"]["id"] for i in _itens(self.agir())], [outra])


class TestPreparar(Base):
    def test_cada_botao_leva_a_uma_funcao_do_celular_que_existe(self):
        tela = celular.validar(agenda_celular.agir("preparar", {}, {}))
        destinos = [b["funcao"] for b in tela["blocos"] if b["t"] == "botao" and b.get("funcao")]
        self.assertEqual(destinos, [d for d, _ in agenda_celular.PREPARACAO])
        self.assertEqual(len(set(destinos)), len(destinos))
        with mock.patch.object(celular, "ADAPTADORES", ADAPTADORES_REAIS), mock.patch.dict(celular._cache, {"modulos": None}):
            existentes = {f.ID for f in celular.funcoes()}  # Depois da junção a lista também tem esta função
        self.assertGreater(len(existentes), 5)  # Carregou as outras de verdade
        self.assertEqual(sorted(set(destinos) - existentes), [])
        self.assertEqual({b["acao"] for b in tela["blocos"] if b["t"] == "botao" and b.get("funcao")}, {"abrir"})  # Abre a tela inicial da outra função
        self.assertNotIn(agenda_celular.ID, destinos)

    def test_a_tela_pelo_motor_tem_os_botoes_e_o_caminho_de_volta(self):
        tela = self.agir("preparar")
        self.assertIn("Treinos do app que servem para entrevista de TI.", _texto(tela))
        self.assertEqual(_botoes(tela)[0], ("← Agenda", "abrir", {}))
        self.assertEqual(len(_botoes(tela)), 1 + len(agenda_celular.PREPARACAO))
        _, eid = self.entrevista(AMANHA_14H)
        self.assertEqual(_botoes(self.agir("preparar", {"id": eid}))[0], ("← Entrevista", "ver", {"id": eid}))
        with self.assertRaises(ValueError):
            self.agir("preparar", {"id": "x"})

    def test_a_lista_e_o_detalhe_tem_o_botao_preparar_me(self):
        _, eid = self.entrevista(AMANHA_14H)
        self.assertIn(("🎓 Preparar-me", "preparar", {}), _botoes(self.agir()))
        self.assertIn(("🎓 Preparar-me", "preparar", {"id": eid}), _botoes(self.agir("ver", {"id": eid})))


class TestLimitesDoMotor(Base):
    def test_muitas_entrevistas_cabem_na_tela_do_celular_e_dizem_quantas_faltam(self):
        for i in range(30):
            self.entrevista(AMANHA_14H + timedelta(hours=i))
            self.entrevista(AGORA - timedelta(hours=i + 1), cand_db.ENTREVISTA_A_CONFIRMAR)
        tela = self.agir()  # O motor confere o limite de blocos (MAX_BLOCOS) e o formato de cada bloco
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertIn("30 entrevista(s) pela frente e 30 com o horário já passado e ainda a confirmar.", _texto(tela))
        self.assertEqual(_texto(tela).count("E mais 18: veja todas no PC."), 2)
        self.assertEqual([a for _, a, _ in _botoes(tela)].count("ver"), 24)

    def test_texto_enorme_no_local_e_nas_observacoes_nao_derruba_a_tela(self):
        _, eid = self.entrevista(AMANHA_14H, local="Sala " * 1200, observacoes="Levar o RG. " * 2000)
        tela = self.agir("ver", {"id": eid})
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertIn("(texto cortado: leia inteiro no PC)", _texto(tela))

    def test_todas_as_telas_passam_pela_conferencia_do_motor(self):
        _, a_confirmar = self.entrevista(SEXTA_9H30, cand_db.ENTREVISTA_A_CONFIRMAR, local=LINK, modalidade="Online", observacoes=f"Ligar {NUMERO_FORMATADO}")
        self.entrevista(SABADO_14H, cand_db.ENTREVISTA_A_CONFIRMAR)
        telas = (agenda_celular.abrir(), agenda_celular.agir("ver", {"id": a_confirmar}, {}), agenda_celular.agir("pedir_estado", {"id": a_confirmar, "para": "Cancelada"}, {}),
                 agenda_celular.agir("mudar_estado", {"id": a_confirmar, "para": "Agendada", "de": "A confirmar"}, {}), agenda_celular.agir("preparar", {}, {}),
                 agenda_celular.agir("ver", {"id": 987654}, {}))
        for tela in telas:
            self.assertLessEqual(len(celular.validar(tela)["blocos"]), celular.MAX_BLOCOS)


class TestIdentidade(Base):
    def test_a_funcao_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(agenda_celular.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual((agenda_celular.ID, agenda_celular.TITULO), ("agenda", "🕒 Agenda de entrevistas"))
        self.assertGreaterEqual(len(agenda_celular.RESUMO), 25)
        self.assertEqual([f.ID for f in celular.funcoes()], ["agenda"])  # Pelo motor, com a lista trocada pela do teste

    def test_os_estados_do_celular_sao_os_do_banco(self):
        self.assertEqual(agenda_celular.ESTADOS, (cand_db.ENTREVISTA_A_CONFIRMAR, cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_REALIZADA, cand_db.ENTREVISTA_CANCELADA))
        self.assertEqual(set(agenda_celular.MUDANCAS), {cand_db.ENTREVISTA_REALIZADA, cand_db.ENTREVISTA_CANCELADA, cand_db.ENTREVISTA_AGENDADA})

    def test_nao_repete_id_nem_emoji_de_outra_funcao_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_agenda")))), mock.patch.dict(celular._cache, {"modulos": None}):
            outras = [f for f in celular.funcoes() if f.ID != agenda_celular.ID]  # Ignora a própria (depois da junção ela também está na lista)
            self.assertGreater(len(outras), 5)  # Carregou as outras de verdade
            self.assertNotIn(agenda_celular.ID, [f.ID for f in outras])
            self.assertNotIn(agenda_celular.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_lupa_do_celular_acha_a_funcao_pelo_titulo_e_pelo_resumo(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_agenda")))), mock.patch.dict(celular._cache, {"modulos": None}):
            for palavra in PALAVRAS_DA_LUPA:
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")  # Pelo tipo: a posição muda quando entram funções
                self.assertIn(("🕒 Agenda de entrevistas", "agenda"), [(i["rotulo"], i.get("funcao")) for i in lista["itens"]], palavra)

    def test_os_arquivos_da_funcao_nao_tem_numero_comprido_nem_versao_do_app(self):
        for caminho in (os.path.join(PASTA, "modules", "celular_agenda.py"), os.path.abspath(__file__)):
            with open(caminho, encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fonte), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", fonte), caminho)  # O app proíbe número de versão fora do main_app


if __name__ == "__main__":
    unittest.main()
