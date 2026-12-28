"""5.0.54: a tarefa de estudo de hoje aparece na página Início (com botão para abrir o plano)."""
import http.client
import json
import os
import tkinter
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste
from test_telegram_bot import BaseDoTelegram

import modules.candidaturas as cand_db
import modules.central_gui as central
import modules.plano_de_estudos as plano_de_estudos
import modules.servidor_mobile as servidor
import modules.silencio as silencio
import modules.vagas_whatsapp as vagas


class TestEstudoNoInicio(unittest.TestCase):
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
        self.caminho = os.path.join(self.ambiente.pasta.name, "autocandidato.log")
        with open(self.caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("")

    def tearDown(self):
        self.pagina.destroy()
        self.ambiente.encerrar()

    def _montar(self, tarefa):
        with mock.patch.object(central.plano_de_estudos, "tarefa_de_hoje", tarefa):
            central.criar_pagina(self.pagina, self.root, self.caminho, lambda: None, lambda: None, lambda: None)

    def test_mostra_a_tarefa_de_hoje(self):
        self._montar(mock.Mock(return_value="Treino técnico: 5 cartões de redes"))
        self.assertEqual(central._refs["estudo"].cget("text"), "Treino técnico: 5 cartões de redes")

    def test_sem_tarefa_diz_que_nao_ha_nada_pendente(self):
        self._montar(mock.Mock(return_value=""))
        self.assertEqual(central._refs["estudo"].cget("text"), "Nada pendente de estudo hoje.")

    def test_erro_ao_ler_o_plano_nao_derruba_a_pagina(self):
        self._montar(mock.Mock(side_effect=RuntimeError("banco travado")))
        self.assertEqual(central._refs["estudo"].cget("text"), "")
        self.assertEqual(central._refs["numeros"]["enviadas"].cget("text"), "0")  # O resto da página foi montado normalmente

    def test_o_botao_abre_o_plano(self):
        self._montar(mock.Mock(return_value=""))
        with mock.patch.object(central.plano_de_estudos_gui, "abrir") as abrir:
            central._refs["abrir_estudo"].invoke()
        abrir.assert_called_once_with(self.root)


class TestResumoDoCelular(unittest.TestCase):
    """O "Hoje" da página do celular: o PC monta o resumo e só sai texto curto (nada de e-mail ou telefone)."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_dia_vazio(self):
        r = servidor.resumo_do_dia()
        self.assertEqual(r["numeros"], {"recebidas": 0, "enviadas": 0, "respostas": 0, "na_fila": 0, "tarefas": 0})
        self.assertEqual(r["entrevistas"], [])
        self.assertEqual(r["mais_a_fazer"], max(0, len(r["fazer_hoje"]) - 5))

    def test_conta_o_que_foi_enviado_e_mostra_a_proxima_entrevista_sem_dado_pessoal(self):
        cid = cand_db.registrar_candidatura("rh.secreto@acme.com", empresa="ACME Informática", vaga="Suporte N1")
        cand_db.agendar_entrevista(cid, datetime.now() + timedelta(days=1, hours=2), local="Rua Inventada 10", modalidade="Presencial")
        r = servidor.resumo_do_dia()
        self.assertEqual(r["numeros"]["enviadas"], 1)
        self.assertEqual(len(r["entrevistas"]), 1)
        self.assertRegex(r["entrevistas"][0], r"^\d{2}/\d{2} \d{2}:\d{2} · ACME Informática$")
        texto = json.dumps(r, ensure_ascii=False)
        self.assertNotIn("@", texto)  # O e-mail do recrutador nunca sai
        self.assertNotIn("Rua Inventada", texto)  # Nem o local

    def test_entrevista_a_confirmar_avisa(self):
        cid = cand_db.registrar_candidatura("x@acme.com", empresa="Beta", vaga="Analista")
        cand_db.agendar_entrevista(cid, datetime.now() + timedelta(hours=5), status=cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertTrue(servidor.resumo_do_dia()["entrevistas"][0].endswith("Beta (a confirmar)"))

    def test_data_fora_do_formato_aparece_como_esta(self):
        self.assertEqual(servidor._quando("2026-12-28 14:00"), "28/12 14:00")
        self.assertEqual(servidor._quando("amanhã cedo"), "amanhã cedo")
        self.assertEqual(servidor._quando(None), "")

    def test_a_rota_resumo_pede_a_sessao_e_devolve_o_resumo(self):
        resumo_falso = {"numeros": {"recebidas": 1, "enviadas": 2, "respostas": 0, "na_fila": 0, "tarefas": 0}, "entrevistas": [], "fazer_hoje": ["A: b"],
                        "mais_a_fazer": 0, "estudo": ""}
        controle = {"estado": lambda: ["ok"], "parar": lambda h: datetime.now(), "retomar": lambda: None, "pausada": lambda: False,
                    "resumo": lambda: resumo_falso}
        endereco, codigo = servidor.ligar(processar=lambda *a: [], ip="127.0.0.1", porta=0, controle=controle)
        self.addCleanup(servidor.desligar)
        porta = int(endereco.rsplit(":", 1)[1])

        def pedir(caminho, corpo, cookie=""):
            conexao = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
            cabecalhos = {"Content-Type": "application/json", servidor.CABECALHO: "1"}
            if cookie:
                cabecalhos["Cookie"] = cookie
            conexao.request("POST", caminho, body=json.dumps(corpo).encode("utf-8"), headers=cabecalhos)
            resposta = conexao.getresponse()
            dados = resposta.read().decode("utf-8")
            cookie_novo = resposta.getheader("Set-Cookie") or ""
            conexao.close()
            return resposta.status, json.loads(dados), cookie_novo

        status, _, _ = pedir("/resumo", {})
        self.assertEqual(status, 401)  # Sem entrar com o código, nada do resumo aparece
        status, _, cookie = pedir("/entrar", {"codigo": codigo})
        self.assertEqual(status, 200)
        status, dados, _ = pedir("/resumo", {}, cookie.split(";")[0])
        self.assertEqual((status, dados), (200, resumo_falso))

    def test_a_pagina_pede_o_resumo(self):
        self.assertIn('id="resumo"', servidor.PAGINA)
        self.assertIn('chamar("/resumo", {})', servidor.PAGINA)


class _ThreadNaHora:
    """No teste a 'thread' roda na hora, na thread principal (assim a janela escondida pode ser mexida sem laço de eventos)."""
    def __init__(self, target=None, daemon=None):
        self.target = target

    def start(self):
        self.target()


class TestInicioSemTravar(unittest.TestCase):
    """A lista 'O que fazer hoje' é montada fora da janela e desenhada pronta; o reengajamento pergunta ao banco uma vez só."""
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
        self.caminho = os.path.join(self.ambiente.pasta.name, "autocandidato.log")
        with open(self.caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("")
        central.criar_pagina(self.pagina, self.root, self.caminho, lambda: None, lambda: None, lambda: None)

    def tearDown(self):
        self.pagina.destroy()
        self.ambiente.encerrar()

    def _linhas(self):
        return central._refs["tree_acoes"].get_children()

    def test_a_lista_pronta_e_desenhada_depois_de_montada(self):
        cand_db.registrar_vaga_recebida(cargo="Dev", empresa="Acme", link="gupy.io/1", decisao=vagas.INSCRICAO_LINK, motivo="Inscreva-se")
        self.assertEqual(self._linhas(), ())
        with mock.patch.object(central.threading, "Thread", _ThreadNaHora):
            central.atualizar(em_segundo_plano=True)
        self.assertEqual(len(self._linhas()), 1)
        self.assertFalse(central._refs["montando_acoes"])

    def test_enquanto_uma_lista_monta_nao_comeca_outra(self):
        central._refs["montando_acoes"] = True
        with mock.patch.object(central.threading, "Thread") as thread:
            central.atualizar_acoes_em_segundo_plano()
        thread.assert_not_called()
        central._refs["montando_acoes"] = False

    def test_erro_ao_montar_libera_a_proxima_tentativa_e_mantem_a_tela(self):
        cand_db.registrar_vaga_recebida(cargo="Dev", empresa="Acme", link="gupy.io/1", decisao=vagas.INSCRICAO_LINK, motivo="Inscreva-se")
        with mock.patch.object(central.threading, "Thread", _ThreadNaHora), mock.patch.object(central.proximas_acoes, "listar",
                                                                                              side_effect=RuntimeError("banco ocupado")):
            central.atualizar_acoes_em_segundo_plano()
        self.assertFalse(central._refs["montando_acoes"])
        self.assertEqual(self._linhas(), ())  # Nada foi apagado nem desenhado pela metade

    def test_janela_fechada_enquanto_monta_nao_estoura(self):
        with mock.patch.object(central, "atualizar_acoes", side_effect=tkinter.TclError("a janela foi fechada")):
            central._desenhar_acoes_prontas([])
        self.assertFalse(central._refs["montando_acoes"])

    def test_reengajamento_nao_pergunta_candidatura_por_candidatura(self):
        agora = datetime.now()
        for i in range(4):
            cand_db.registrar_candidatura(f"rh@empresa{i}.com.br", vaga=f"Vaga {i}", empresa=f"Empresa {i}",
                                          data=(agora - timedelta(days=70)).strftime("%Y-%m-%d %H:%M:%S"), compatibilidade=50 + i)
        silencio.arquivar_parados()
        with mock.patch.object(cand_db, "meta_obter", side_effect=AssertionError("uma consulta ao banco por candidatura")):
            sugeridas = silencio.sugestoes_de_reengajamento(agora)
        self.assertEqual(len(sugeridas), 3)  # No máximo três por dia
        silencio.marcar_reengajado(sugeridas[0]["id"])
        outras = silencio.sugestoes_de_reengajamento(agora)
        self.assertNotIn(sugeridas[0]["id"], [c["id"] for c in outras])
        self.assertEqual(len(outras), 3)  # A quarta candidatura ocupa o lugar da que já foi reengajada


def _guardar_plano(inicio, link="https://exemplo.org/curso"):
    dias = [[{"id": "treino", "texto": "Treino técnico: revisar 2 cartões", "min": 4, "link": ""},
             {"id": f"trilha:p{i}", "texto": f"Trilha: passo {i}", "min": 15, "link": link}] for i in range(7)]
    cand_db.meta_salvar(plano_de_estudos.CHAVE_PLANO, json.dumps({"inicio": inicio.isoformat(), "dias": dias}))


class TestEstudoNoCelular(unittest.TestCase):
    """O plano de estudos da semana na página do celular: ver por dia, marcar o que fez e só gravar o que existe no plano."""
    HOJE = date(2026, 12, 28)  # Uma segunda-feira

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        _guardar_plano(self.HOJE)

    def test_o_plano_vai_para_o_celular_dia_a_dia(self):
        r = servidor.estudo_do_celular(self.HOJE)
        self.assertEqual([d["rotulo"] for d in r["dias"][:3]], ["Hoje", "Amanhã", "qua 30/12"])
        self.assertEqual([d["pode_marcar"] for d in r["dias"][:3]], [True, False, False])
        self.assertEqual((r["feitas"], r["total"], r["sequencia"]), (0, 14, 0))
        self.assertEqual(r["dias"][0]["tarefas"][1], {"id": "trilha:p0", "texto": "Trilha: passo 0", "min": 15, "link": "https://exemplo.org/curso", "feita": False})

    def test_marcar_conta_na_semana_e_na_sequencia_e_desmarcar_desfaz(self):
        r = servidor.marcar_estudo("2026-12-28", "treino", True, self.HOJE)
        self.assertEqual((r["feitas"], r["sequencia"]), (1, 1))
        self.assertTrue(r["dias"][0]["tarefas"][0]["feita"])
        r = servidor.marcar_estudo("2026-12-28", "treino", False, self.HOJE)
        self.assertEqual((r["feitas"], r["sequencia"]), (0, 0))

    def test_so_grava_o_que_existe_no_plano_e_ate_hoje(self):
        for dia, tarefa in (("2026-12-29", "treino"), ("2026-12-28", "nao-existe"), ("2026-12-28", 5), ("ontem", "treino"), (None, "treino"),
                            ("2025-01-01", "treino")):
            with self.assertRaises(ValueError, msg=(dia, tarefa)):
                servidor.marcar_estudo(dia, tarefa, True, self.HOJE)
        self.assertEqual(servidor.estudo_do_celular(self.HOJE)["feitas"], 0)  # Nada foi gravado

    def test_link_que_nao_e_de_site_nao_chega_ao_celular(self):
        _guardar_plano(self.HOJE, link="javascript:alert(1)")
        self.assertEqual({t["link"] for d in servidor.estudo_do_celular(self.HOJE)["dias"] for t in d["tarefas"]}, {""})

    def test_pelas_rotas_com_a_sessao(self):
        hoje = date.today()
        _guardar_plano(hoje)
        endereco, codigo = servidor.ligar(processar=lambda *a: [], ip="127.0.0.1", porta=0,
                                          controle={"estado": lambda: [], "parar": lambda h: datetime.now(), "retomar": lambda: None,
                                                    "pausada": lambda: False, "resumo": lambda: {}})
        self.addCleanup(servidor.desligar)
        porta = int(endereco.rsplit(":", 1)[1])

        def pedir(caminho, corpo, cookie=""):
            conexao = http.client.HTTPConnection("127.0.0.1", porta, timeout=20)
            cabecalhos = {"Content-Type": "application/json", servidor.CABECALHO: "1"}
            if cookie:
                cabecalhos["Cookie"] = cookie
            conexao.request("POST", caminho, body=json.dumps(corpo).encode("utf-8"), headers=cabecalhos)
            resposta = conexao.getresponse()
            dados = json.loads(resposta.read().decode("utf-8"))
            cookie_novo = resposta.getheader("Set-Cookie") or ""
            conexao.close()
            return resposta.status, dados, cookie_novo

        self.assertEqual(pedir("/estudo", {})[0], 401)
        self.assertEqual(pedir("/estudo/marcar", {"dia": hoje.isoformat(), "id": "treino", "feita": True})[0], 401)
        cookie = pedir("/entrar", {"codigo": codigo})[2].split(";")[0]
        status, plano, _ = pedir("/estudo", {}, cookie)
        self.assertEqual((status, plano["total"]), (200, 14))
        status, plano, _ = pedir("/estudo/marcar", {"dia": hoje.isoformat(), "id": "treino", "feita": True}, cookie)
        self.assertEqual((status, plano["feitas"]), (200, 1))
        status, erro, _ = pedir("/estudo/marcar", {"dia": hoje.isoformat(), "id": "outra", "feita": True}, cookie)
        self.assertEqual((status, erro["erro"]), (400, "Essa tarefa não está no plano."))

    def test_a_pagina_mostra_o_estudo(self):
        self.assertIn('id="estudo"', servidor.PAGINA)
        self.assertIn('chamar("/estudo", {})', servidor.PAGINA)
        self.assertIn('chamar("/estudo/marcar"', servidor.PAGINA)
        self.assertIn('rel = "noopener noreferrer"', servidor.PAGINA)  # O link de curso sai da página sem levar a sessão


class TestEstudoNoTelegram(BaseDoTelegram):
    """Fora de casa, sem configurar rede: o plano de estudos pelo Telegram (/estudo lista, /feito 1 marca)."""
    def setUp(self):
        super().setUp()
        _guardar_plano(date.today())

    def _responder_a(self, comando):
        self.falso.escrever(comando)
        self.rodada()
        return self.falso.mandadas[-1]["text"]

    def test_estudo_lista_as_tarefas_e_feito_marca(self):
        texto = self._responder_a("/estudo")
        self.assertIn("📅 Estudo de hoje: 0 de 14 tarefas da semana", texto)
        self.assertIn("1. ⬜ Treino técnico: revisar 2 cartões (4 min)", texto)
        self.assertIn("2. ⬜ Trilha: passo 0 (15 min)\n    https://exemplo.org/curso", texto)
        self.assertEqual(self._responder_a("/feito 1"), "✅ Marcada: Treino técnico: revisar 2 cartões")
        texto = self._responder_a("/estudo")
        self.assertIn("1 de 14", texto)
        self.assertIn("🔥 1 dia(s) seguido(s)", texto)
        self.assertIn("1. ✅ Treino técnico", texto)

    def test_numero_errado_explica_e_nao_marca_nada(self):
        for comando in ("/feito", "/feito 9", "/feito x", "/feito 0"):
            self.assertIn("Diga o número da tarefa", self._responder_a(comando))
        self.assertEqual(servidor.estudo_do_celular()["feitas"], 0)

    def test_dia_sem_tarefa_avisa(self):
        cand_db.meta_salvar(plano_de_estudos.CHAVE_PLANO, json.dumps({"inicio": date.today().isoformat(), "dias": [[]] * 7}))
        self.assertIn("Nada para estudar hoje", self._responder_a("/estudo"))

    def test_a_ajuda_fala_do_estudo(self):
        self.assertIn("/estudo", self._responder_a("/ajuda"))


if __name__ == "__main__":
    unittest.main()
