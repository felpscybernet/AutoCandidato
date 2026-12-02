"""4.13.0: candidatura parada vira 'Sem retorno' (e volta se responderem), silêncio de um canal inteiro, reengajamento depois de 30 dias,
link da inscrição revisitado (anúncio encerrado ou que mudou), provas com prazo próprio, inscrição com comprovante e de onde veio cada
contato. Páginas, e-mails e contatos são inventados; nenhuma página de verdade é aberta."""
import json
import tkinter
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
from test_inbox import ImapFalso, _email

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.config_manager as config_mgr
import modules.followup as followup
import modules.inbox_monitor as inbox
import modules.inscricoes_por_email as inscricoes
import modules.processo_seletivo as processo
import modules.provas as provas
import modules.proximas_acoes as proximas_acoes
import modules.revisita_links as revisita
import modules.silencio as silencio
import modules.vagas_whatsapp as vagas
import modules.whatsapp_gui as whatsapp_gui

AGORA = datetime(2026, 11, 5, 10, 0)
GUPY = "naoresponda@gupy.io"


def _dias_atras(dias, base=None):
    return ((base or datetime.now()) - timedelta(days=dias)).strftime("%Y-%m-%d %H:%M:%S")

def _candidatura(id_, status=cand_db.ENVIADO, dias=31, **campos):
    return {"id": id_, "status": status, "destinatario": "rh@lojaboa.com.br", "criado_em": _dias_atras(dias, AGORA),
            "ultimo_contato_em": _dias_atras(dias, AGORA), "resposta_em": None, **campos}

def _pagina(titulo="Operador de Caixa", descricao="Atendimento ao cliente e caixa. Salário: R$ 1.800,00. CLT. Segunda a sábado.", prazo=None, extra=""):
    prazo = prazo or (date.today() + timedelta(days=365)).isoformat()  # Sempre no futuro, em qualquer dia que o teste rodar
    anuncio = {"@context": "https://schema.org", "@type": "JobPosting", "title": titulo, "description": descricao, "validThrough": prazo,
               "hiringOrganization": {"@type": "Organization", "name": "Mercado Bom"}}
    return (f'<html><head><title>{titulo}</title><script type="application/ld+json">{json.dumps(anuncio, ensure_ascii=False)}</script></head>'
            f"<body><h1>{titulo}</h1><p>{descricao}</p>{extra}</body></html>")


class TestSemRetorno(unittest.TestCase):
    def test_quem_entra_em_sem_retorno(self):
        lista = [_candidatura(1), _candidatura(2, dias=29), _candidatura(3, status=cand_db.RESPONDEU),
                 _candidatura(4, retorno_prometido="2026-11-10"), _candidatura(5, retorno_prometido="2026-11-01"), _candidatura(6, resposta_em=_dias_atras(40, AGORA))]
        self.assertEqual([c["id"] for c in silencio.para_arquivar(lista, AGORA)], [1, 5])  # Retorno prometido ainda no prazo segura
        self.assertEqual(silencio.para_arquivar(lista, AGORA, dias=0), [])  # 0 = nunca

    def test_vira_sem_retorno_e_volta_quando_respondem(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        parada = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", empresa="Loja Boa", data=_dias_atras(31))
        recente = cand_db.registrar_candidatura("rh@mercadobom.com.br", vaga="Repositor", data=_dias_atras(5))
        self.assertEqual(silencio.arquivar_parados(), 1)
        self.assertEqual((cand_db.obter(parada)["status"], cand_db.obter(recente)["status"]), (cand_db.SEM_RETORNO, cand_db.ENVIADO))
        self.assertTrue(any("Enviado → Sem retorno (automático)" in e["descricao"] for e in cand_db.eventos(parada)))
        self.assertEqual(silencio.arquivar_parados(), 0)  # Uma vez só
        self.assertIn(parada, [c["id"] for c in cand_db.abertas()])  # A resposta que chegar ainda é reconhecida
        self.assertEqual(followup.candidaturas_para_followup([cand_db.obter(parada)], datetime.now(), dias=0, maximo=3, idade_maxima=60), [])
        self.assertEqual(cand_db.resumo_funil()["sem_retorno"], 1)
        cand_db.registrar_resposta(parada, "<r1@lojaboa.com.br>", _dias_atras(0), "rh@lojaboa.com.br", "Re: Candidatura", cand_db.RESPONDEU, "Podemos conversar?")
        self.assertEqual(cand_db.obter(parada)["status"], cand_db.RESPONDEU)  # Voltou sozinha

    def test_ninguem_volta_para_enviado_nem_sai_de_outro_status(self):
        self.assertFalse(cand_db.pode_atualizar_automaticamente(cand_db.SEM_RETORNO, cand_db.ENVIADO))
        self.assertFalse(cand_db.pode_atualizar_automaticamente(cand_db.ENVIADO, cand_db.SEM_RETORNO))
        self.assertTrue(cand_db.pode_atualizar_automaticamente(cand_db.SEM_RETORNO, cand_db.RECUSADO))


class TestSilencioDoCanal(unittest.TestCase):
    def test_canal_que_parou_de_responder(self):
        envios = [_candidatura(i, dias=i % 13 + 1) for i in range(1, 9)]
        antiga = _candidatura(99, status=cand_db.RESPONDEU, dias=60, resposta_em=_dias_atras(55, AGORA))
        self.assertEqual(silencio.silencio_por_canal(envios + [antiga], AGORA), [(silencio.EMAIL, 8)])
        self.assertEqual(silencio.silencio_por_canal(envios, AGORA), [])  # Canal que nunca respondeu não mostra defeito novo
        self.assertEqual(silencio.silencio_por_canal(envios[:7] + [antiga], AGORA), [])  # Poucos envios
        respondida = {**envios[0], "resposta_em": _dias_atras(1, AGORA)}
        self.assertEqual(silencio.silencio_por_canal([respondida] + envios[1:] + [antiga], AGORA), [])
        whatsapp = [{**c, "destinatario": cand_db.PREFIXO_WHATSAPP + "5561900001111"} for c in envios + [antiga]]
        self.assertEqual(silencio.silencio_por_canal(whatsapp, AGORA), [(silencio.WHATSAPP, 8)])

    def test_aviso_em_o_que_fazer_hoje(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        antiga = cand_db.registrar_candidatura("rh@antiga.com.br", vaga="Caixa", data=_dias_atras(60))
        cand_db.registrar_resposta(antiga, "<a1@antiga.com.br>", _dias_atras(55), "rh@antiga.com.br", "Re: Caixa", cand_db.RESPONDEU, "Recebemos")
        for i in range(8):
            cand_db.registrar_candidatura(f"rh{i}@empresa{i}.com.br", vaga="Repositor", data=_dias_atras(i + 1))
        acao, = [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.SILENCIO]
        self.assertIn("e-mail", acao["titulo"])
        self.assertIn("spam", acao["detalhe"])


class TestReengajamento(unittest.TestCase):
    def test_quem_pode_receber(self):
        lista = [_candidatura(1, status=cand_db.SEM_RETORNO, compatibilidade=60), _candidatura(2, status=cand_db.SEM_RETORNO, dias=20),
                 _candidatura(3, status=cand_db.RECUSADO, dias=60, resposta_em=_dias_atras(31, AGORA), compatibilidade=80),
                 _candidatura(4, status=cand_db.RECUSADO, dias=60, resposta_em=_dias_atras(10, AGORA)),
                 _candidatura(5, status=cand_db.SEM_RETORNO, contato_suspenso="pediu para parar"),
                 _candidatura(6, status=cand_db.SEM_RETORNO, destinatario="link:https://mercadobom.gupy.io/jobs/1"),
                 _candidatura(7, status=cand_db.SEM_RETORNO, destinatario="naoresponda@lojaboa.com.br"),
                 _candidatura(8, status=cand_db.ENVIADO), _candidatura(9, status=cand_db.SEM_RETORNO, destinatario=cand_db.PREFIXO_WHATSAPP + "5561900001111"),
                 _candidatura(10, status=cand_db.SEM_RETORNO, dias=200, compatibilidade=99)]  # Mais de seis meses: o recrutador nem lembra
        self.assertEqual([c["id"] for c in silencio.para_reengajar(lista, AGORA)], [3, 1, 9])  # As de nota maior primeiro
        self.assertEqual([c["id"] for c in silencio.para_reengajar(lista, AGORA, ja_feitos={3})], [1, 9])

    def test_a_mensagem(self):
        enviada = datetime.now() - timedelta(days=60)
        c = {"id": 1, "status": cand_db.SEM_RETORNO, "criado_em": enviada.strftime("%Y-%m-%d %H:%M:%S"), "vaga": "Auxiliar de Estoque", "empresa": "Mercado Bom"}
        texto = silencio.texto_de_reengajamento(c, "Maria", {"minha_novidade": "Concluí o curso de Excel avançado."})
        quando = silencio.MESES[enviada.month - 1] + (f" de {enviada.year}" if enviada.year != datetime.now().year else "")
        self.assertIn(f"Em {quando} enviei meu currículo para a vaga de Auxiliar de Estoque na empresa Mercado Bom.", texto)
        ano_passado = datetime.now() - timedelta(days=400)
        self.assertIn(f"Em {silencio.MESES[ano_passado.month - 1]} de {ano_passado.year} ",
                      silencio.texto_de_reengajamento({**c, "criado_em": ano_passado.strftime("%Y-%m-%d %H:%M:%S")}, "", {}))
        self.assertIn("e, desde então, concluí o curso de Excel avançado.", texto)
        self.assertTrue(texto.rstrip().endswith("Maria"))
        recusa = silencio.texto_de_reengajamento({**c, "status": cand_db.RECUSADO, "vaga": "", "empresa": ""}, "", {})
        self.assertIn("me candidatei para uma vaga e agradeço o retorno", recusa)
        self.assertNotIn("desde então", recusa)
        for palavra in ("obrigado ", "obrigada", "interessado", "interessada"):  # Nada que suponha o seu gênero
            self.assertNotIn(palavra, (texto + recusa).lower())

    def test_o_que_fazer_hoje_e_o_responder(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        ids = [cand_db.registrar_candidatura(f"rh@empresa{i}.com.br", vaga=f"Vaga {i}", empresa=f"Empresa {i}", data=_dias_atras(70), compatibilidade=50 + i)
               for i in range(5)]
        silencio.arquivar_parados()
        acoes = [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.REENGAJAR]
        self.assertEqual([a["candidatura_id"] for a in acoes], [ids[4], ids[3], ids[2]])  # No máximo três por dia
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        refs = cand_gui.abrir_respostas(ids[4], reengajar=True, modal=False)
        self.assertEqual(refs["escolha"].get(), cand_gui.ROTULO_REENGAJAMENTO)
        self.assertIn("Sigo com interesse", refs["caixa"].get("1.0", "end"))
        self.assertIsNone(refs["sugestao"])
        with mock.patch.object(cand_gui.robo, "enviar_pelo_app", return_value=(True, "enviada")) as enviar, \
                mock.patch.object(cand_gui.messagebox, "askyesno", return_value=True), mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda f: f()), \
                mock.patch.object(cand_gui, "na_ui", side_effect=lambda f, *a: None):
            refs["enviar_pelo_app"]()
        enviar.assert_called_once()
        self.assertTrue(silencio.reengajado(ids[4]))
        self.assertNotIn(ids[4], [a["candidatura_id"] for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.REENGAJAR])
        refs["dialogo"].destroy()


class TestLinkRevisitado(unittest.TestCase):
    LINK = "https://mercadobom.gupy.io/jobs/12345"

    def test_o_que_a_pagina_diz(self):
        hoje = date(2026, 11, 5)
        situacao, _, dados = revisita.situacao_da_pagina(200, _pagina(), self.LINK, self.LINK, hoje)
        self.assertEqual((situacao, dados["cargo"]), (revisita.ABERTA, "Operador de Caixa"))
        self.assertEqual(revisita.situacao_da_pagina(404, "", self.LINK, self.LINK, hoje)[0], revisita.ENCERRADA)
        self.assertEqual(revisita.situacao_da_pagina(500, "", self.LINK, self.LINK, hoje)[0], revisita.SEM_LEITURA)
        situacao, detalhe, _ = revisita.situacao_da_pagina(200, _pagina(extra="<p>Esta vaga não está mais disponível.</p>"), self.LINK, self.LINK, hoje)
        self.assertEqual(situacao, revisita.ENCERRADA)
        self.assertIn("nao esta mais disponivel", detalhe)
        self.assertEqual(revisita.situacao_da_pagina(200, _pagina(prazo="2026-11-01"), self.LINK, self.LINK, hoje)[1], "o prazo do anúncio era 01/11/2026")
        self.assertEqual(revisita.situacao_da_pagina(200, _pagina(), self.LINK, "https://mercadobom.gupy.io/", hoje)[0], revisita.ENCERRADA)
        lista = _pagina(extra="<h2>Vagas encerradas</h2><ul><li>Repositor</li></ul>")  # Lista de outras vagas encerradas não fecha esta
        self.assertEqual(revisita.situacao_da_pagina(200, lista, self.LINK, self.LINK, hoje)[0], revisita.ABERTA)

    def test_o_que_mudou(self):
        antes = revisita.foto({"cargo": "Operador de Caixa", "descricao": "Salário: R$ 1.800,00. CLT."})
        depois = revisita.foto({"cargo": "Operador de Caixa", "descricao": "Salário: R$ 2.000,00. CLT. Vale-transporte."})
        self.assertEqual(revisita.mudancas(antes, depois), [("salário", antes["salario"], depois["salario"])])
        self.assertEqual(revisita.mudancas(antes, revisita.foto({"cargo": "Operador de Caixa", "descricao": "Salário: R$ 1.800,00. CLT. Venha!"})), [])

    def test_inscricao_e_tarefa_revisitadas(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config["ler_paginas_de_vagas"] = True
        inscricao = cand_db.registrar_candidatura(f"link:{self.LINK}", vaga="Operador de Caixa", empresa="Mercado Bom", data=_dias_atras(3))
        tarefa = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Repositor", link="https://lojaboa.gupy.io/jobs/999", decisao=vagas.INSCRICAO_LINK,
                                                 texto="Vaga de repositor: https://lojaboa.gupy.io/jobs/999")
        paginas = {self.LINK: (200, _pagina(), self.LINK, "text/html"), "https://lojaboa.gupy.io/jobs/999": (404, "", "https://lojaboa.gupy.io/jobs/999", "text/html")}
        baixar = mock.Mock(side_effect=lambda link: paginas[link])
        agora = datetime.now()
        resultados = revisita.revisitar(agora, baixar=baixar)
        self.assertEqual(sorted(r[2] for r in resultados), [revisita.ABERTA, revisita.ENCERRADA])
        self.assertEqual(cand_db.obter_vaga_recebida(tarefa)["decisao"], vagas.PERDIDA)  # A tarefa sai da lista
        self.assertIn("encerrado antes da inscrição", cand_db.obter_vaga_recebida(tarefa)["motivo"])
        self.assertFalse(any("mudou" in e["descricao"] for e in cand_db.eventos(inscricao)))  # A primeira leitura vira a referência
        self.assertEqual(revisita.revisitar(agora, baixar=baixar), [])  # Cada link no máximo a cada 2 dias
        paginas[self.LINK] = (200, _pagina(descricao="Atendimento ao cliente e caixa. Salário: R$ 2.000,00. CLT. Segunda a sábado."), self.LINK, "text/html")
        revisita.revisitar(agora + timedelta(days=3), baixar=baixar)
        mudou, = [e["descricao"] for e in cand_db.eventos(inscricao) if "mudou" in e["descricao"]]
        self.assertIn("salário", mudou)
        self.assertIn("2.000", mudou)
        paginas[self.LINK] = (404, "", self.LINK, "text/html")
        revisita.revisitar(agora + timedelta(days=6), baixar=baixar)
        self.assertTrue(any("Anúncio encerrado" in e["descricao"] for e in cand_db.eventos(inscricao)))
        self.assertEqual(cand_db.obter(inscricao)["status"], cand_db.ENVIADO)  # A seleção pode continuar: o status não muda
        chamadas = baixar.call_count
        revisita.revisitar(agora + timedelta(days=9), baixar=baixar)
        self.assertEqual(baixar.call_count, chamadas)  # Encerrado não é mais visitado

    def test_sem_internet_ou_desligado(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        cand_db.registrar_candidatura(f"link:{self.LINK}", vaga="Operador de Caixa", data=_dias_atras(3))
        baixar = mock.Mock(return_value=None)
        self.assertEqual(revisita.revisitar(baixar=baixar), [])  # ler_paginas_de_vagas desligado nos testes
        baixar.assert_not_called()
        config_mgr._current_config["ler_paginas_de_vagas"] = True
        self.assertEqual(revisita.revisitar(baixar=baixar), [])  # Sem resposta: tenta de novo na próxima visita
        baixar.assert_called_once()


class TestProvas(unittest.TestCase):
    HOJE = date(2026, 11, 5)  # Quinta

    def test_le_a_atividade_e_o_prazo(self):
        casos = {"Faça o teste online até sexta, às 18h, pelo link abaixo.": ("Teste online", date(2026, 11, 6), "18:00"),
                 "Por favor, envie os documentos em até 48 horas.": ("Enviar documentos", date(2026, 11, 7), ""),
                 "O teste de lógica deve ser feito até 10/11/2026.": ("Teste de lógica", date(2026, 11, 10), ""),
                 "A avaliação online fica disponível até amanhã às 23:59.": ("Avaliação online", date(2026, 11, 6), "23:59")}
        for texto, (nome, prazo, hora) in casos.items():
            achado = provas.encontrar(texto, self.HOJE)
            self.assertEqual((achado["nome"], achado["prazo"], achado["hora"]), (nome, prazo, hora), texto)
        for texto in ("Sua entrevista está marcada para 10/11 às 14h.", "Faça o teste técnico assim que puder.",
                      "Gostaríamos de agendar uma entrevista até sexta.", "O teste era até 01/11."):
            self.assertIsNone(provas.encontrar(texto, self.HOJE), texto)

    def test_vira_etapa_e_linha_de_o_que_fazer_hoje(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        c = cand_db.obter(cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", empresa="Loja Boa"))
        amanha = (datetime.now() + timedelta(days=1)).strftime("%d/%m/%Y")
        texto = f"Parabéns! Você passou para a próxima etapa. Faça o teste online até {amanha}, às 18h."
        etapa_id = provas.registrar(c, texto, datetime.now(), "<m1@lojaboa.com.br>")
        etapa = cand_db.etapa_obter(etapa_id)
        self.assertTrue(etapa["nome"].startswith("Teste online (até "))
        self.assertIn("Confira", etapa["observacoes"])
        self.assertIsNone(provas.registrar(c, texto, datetime.now(), "<m1@lojaboa.com.br>"))  # A mesma mensagem não cria de novo
        self.assertIsNone(provas.registrar(c, texto, datetime.now(), "<m2@lojaboa.com.br>"))  # Nem a mesma atividade com o mesmo prazo
        acao, = [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.PROVA]
        self.assertIn("vence amanhã", acao["detalhe"])
        self.assertFalse(any(a["tipo"] == proximas_acoes.ETAPA for a in proximas_acoes.listar()))  # Sem linha repetida
        proximas_acoes.concluir(acao)
        self.assertEqual(cand_db.etapa_obter(etapa_id)["situacao"], processo.CONCLUIDA)

    def test_pela_resposta_do_whatsapp(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        c = cand_db.obter(cand_db.registrar_candidatura(cand_db.PREFIXO_WHATSAPP + "5561900004444", vaga="Repositor", empresa="Mercado Bom"))
        depois = (datetime.now() + timedelta(days=3)).strftime("%d/%m")
        vagas.registrar_resposta_do_recrutador(c, f"Oi! Responda o questionário até {depois}, por favor.", datetime.now(), "w1")
        self.assertTrue(any(e["nome"].startswith("Questionário (até ") for e in processo.etapas(c["id"])))


class TestComprovanteDaInscricao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_quem_fica_sem_confirmacao(self):
        base = {"status": cand_db.ENVIADO, "comprovante": ""}
        lista = [{**base, "id": 1, "destinatario": "link:https://mercadobom.gupy.io/jobs/1", "criado_em": _dias_atras(3, AGORA)},
                 {**base, "id": 2, "destinatario": "link:https://mercadobom.gupy.io/jobs/2", "criado_em": _dias_atras(1, AGORA)},
                 {**base, "id": 3, "destinatario": "link:https://mercadobom.gupy.io/jobs/3", "criado_em": _dias_atras(11, AGORA)},
                 {**base, "id": 4, "destinatario": "link:https://mercadobom.gupy.io/jobs/4", "criado_em": _dias_atras(3, AGORA), "comprovante": "Protocolo 9"},
                 {**base, "id": 5, "destinatario": "link:https://www.linkedin.com/jobs/view/5", "criado_em": _dias_atras(3, AGORA)},
                 {**base, "id": 6, "destinatario": "link:https://lojaboa.com.br/trabalhe-conosco", "criado_em": _dias_atras(3, AGORA)},
                 {**base, "id": 7, "destinatario": "rh@lojaboa.com.br", "criado_em": _dias_atras(3, AGORA)}]
        self.assertEqual([(c["id"], nome) for c, nome in inscricoes.sem_confirmacao(lista, AGORA)], [(1, "Gupy")])
        self.assertEqual(inscricoes.plataforma_do_link("https://empresa.solides.jobs/vaga/1"), "Sólides")

    def test_protocolo_na_tarefa_e_conferencia(self):
        vaga_id = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Operador de Caixa", link="https://mercadobom.gupy.io/jobs/12345", decisao=vagas.INSCRICAO_LINK,
                                                  texto="Vaga: https://mercadobom.gupy.io/jobs/12345")
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        with mock.patch.dict(whatsapp_gui._refs, {"root": root}), mock.patch.object(whatsapp_gui, "atualizar"), mock.patch.object(whatsapp_gui.tema, "mostrar_toast"):
            refs = whatsapp_gui.abrir_tarefa(vaga_id, modal=False)
            refs["protocolo"].insert(0, "GUPY-778899")
            refs["concluir"]()
        c = cand_db.obter(cand_db.obter_vaga_recebida(vaga_id)["candidatura_id"])
        self.assertEqual(c["comprovante"], "GUPY-778899")
        sem = cand_db.registrar_candidatura("link:https://lojaboa.gupy.io/jobs/999", vaga="Repositor", empresa="Loja Boa", data=_dias_atras(3))
        acao, = [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.CONFERIR_INSCRICAO]
        self.assertEqual((acao["candidatura_id"], acao["link"]), (sem, "https://lojaboa.gupy.io/jobs/999"))
        self.assertIn("Gupy", acao["detalhe"])
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        tela = cand_gui.abrir_comprovante(sem, modal=False)
        tela["protocolo"].insert(0, "123")
        tela["confirmar"]()
        self.assertEqual(cand_db.obter(sem)["comprovante"], "Protocolo 123")
        self.assertFalse(any(a["tipo"] == proximas_acoes.CONFERIR_INSCRICAO for a in proximas_acoes.listar()))

    def test_email_da_plataforma_vira_comprovante_e_prova(self):
        caixa = cand_db.registrar_candidatura("link:https://mercadobom.gupy.io/jobs/12345", vaga="Operador de Caixa", empresa="Mercado Bom Ltda",
                                              remetente="eu@gmail.com", data=_dias_atras(3))
        agora = datetime.now() - timedelta(hours=2)
        inbox.verificar_respostas(fabrica=ImapFalso({"100": _email(GUPY, "Recebemos sua candidatura para a vaga de Operador de Caixa - Mercado Bom",
                                                                   "Olá! Obrigado por se candidatar.", agora, "<g1@gupy.io>")}))
        self.assertTrue(cand_db.obter(caixa)["comprovante"].startswith("E-mail de confirmação da Gupy"))
        prazo = (datetime.now() + timedelta(days=4)).strftime("%d/%m")
        inbox.verificar_respostas(fabrica=ImapFalso({"101": _email(GUPY, "Atualização sobre a sua candidatura: Operador de Caixa - Mercado Bom",
                                                                   f"Você avançou para a próxima etapa! Faça o teste de perfil até {prazo}.", agora, "<g2@gupy.io>")}))
        self.assertTrue(any(e["nome"].startswith("Teste de perfil (até ") for e in processo.etapas(caixa)))


class TestOrigemDoContato(unittest.TestCase):
    def test_de_onde_veio(self):
        trocadas = [{"cargo": "Caixa", "email": "rh@lojaboa.com.br", "texto": "Vaga 1: Caixa. Enviar para vagas@mercadobom.com.br"},
                    {"cargo": "Repositor", "email": "rh@lojaboa.com.br", "texto": "Vaga 2: Repositor. Enviar para rh@lojaboa.com.br"}]
        mensagem = " ".join(v["texto"] for v in trocadas)
        self.assertEqual([v["contato_origem"] for v in vagas.origem_dos_contatos(trocadas, mensagem)], [vagas.DE_OUTRA_VAGA, vagas.NO_TEXTO_DA_VAGA])
        rodape = [{"cargo": "Caixa", "email": "rh@lojaboa.com.br", "texto": "Vaga 1: Caixa"},
                  {"cargo": "Repositor", "email": "rh@lojaboa.com.br", "texto": "Vaga 2: Repositor. Interessados enviar para rh@lojaboa.com.br"}]
        self.assertEqual([v["contato_origem"] for v in vagas.origem_dos_contatos(rodape, "Vaga 1: Caixa Vaga 2: Repositor. Interessados enviar para rh@lojaboa.com.br")],
                         [vagas.NA_MENSAGEM, vagas.NO_TEXTO_DA_VAGA])  # Contato do fim da mensagem, numa vaga sem contato próprio, é o comum
        cartaz = [{"cargo": "Caixa", "whatsapp": "5561900001111", "texto": "Caixa. WhatsApp (61) 90000-1111"}]
        self.assertEqual(vagas.origem_dos_contatos(cartaz, "", com_imagem=True)[0]["contato_origem"], vagas.DA_IMAGEM)
        self.assertIn("outra vaga", vagas.motivo_de_duvida({"texto": "Caixa", "contato_origem": vagas.DE_OUTRA_VAGA}, 90, 50))

    def test_vaga_com_contato_de_outra_espera_voce(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0)
        texto = "Vaga 1: Operador de Caixa. Currículo para vagas@mercadobom.com.br\nVaga 2: Repositor. Currículo para rh@lojaboa.com.br"
        comum = {"empresa": "", "local": "", "categoria": "Atendimento", "whatsapp": "", "link": "", "endereco": "", "horario": "", "assunto_pedido": "", "confianca": "alta"}
        leitura = {"vagas": [{**comum, "cargo": "Operador de Caixa", "email": "rh@lojaboa.com.br",  # A IA trocou: este é o contato da vaga 2
                              "texto": "Vaga 1: Operador de Caixa. Currículo para vagas@mercadobom.com.br"},
                             {**comum, "cargo": "Repositor", "email": "rh@lojaboa.com.br", "texto": "Vaga 2: Repositor. Currículo para rh@lojaboa.com.br"}]}
        with mock.patch.object(vagas.ia, "ia_configurada", return_value=True), mock.patch.object(vagas.ia, "gerar_json", return_value=leitura), \
                mock.patch.object(vagas.curriculo_ia, "obter_texto_curriculo", return_value="Operadora de caixa e repositora."), \
                mock.patch.object(vagas.curriculo_ia, "calcular_compatibilidade", return_value={"nota": 80}), \
                mock.patch.object(vagas.email_mgr, "_abrir_smtp", return_value=SmtpFalso()) as smtp:
            caixa, repositor = vagas.processar_mensagem(texto, origem="Rainha", message_id="M9")
        self.assertEqual(caixa["decisao"], vagas.AGUARDANDO)  # Mesmo com a trava das duvidosas desligada
        self.assertIn("outra vaga", caixa["motivo"])
        self.assertEqual(repositor["decisao"], vagas.ENVIADA)  # A vaga dona do contato segue normal
        self.assertEqual(smtp.return_value.enviados[0]["subject"].count("Repositor"), 1)
        registro = cand_db.obter_vaga_recebida(caixa["id"])
        self.assertEqual(registro["contato_origem"], vagas.DE_OUTRA_VAGA)
        self.assertIn(f"De onde veio o contato: {vagas.DE_OUTRA_VAGA}", whatsapp_gui._avisos_da_vaga(registro))

    def test_leitura_local_marca_o_texto_da_vaga(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        vaga, = vagas.analisar_localmente("VAGA: Repositor\nEnviar currículo para rh@lojaboa.com.br")
        self.assertEqual(vaga["contato_origem"], vagas.NO_TEXTO_DA_VAGA)


if __name__ == "__main__":
    unittest.main()
