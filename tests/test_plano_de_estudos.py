"""Plano de estudos da semana: plano com dados e sem dados, marcar e desmarcar, sequência de dias, tarefa de hoje e a janela. Tudo local, sem internet."""
import tkinter
import unittest
from datetime import date, timedelta
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.plano_de_estudos as plano
import modules.plano_de_estudos_gui as plano_gui
import modules.radar_ti as radar_ti
import modules.treino_tecnico as treino
import modules.trilha_carreira as trilha

HOJE = date(2026, 12, 28)
VAGAS_DE_TI = ["Python e Docker", "Python, SQL", "Python e Linux", "Docker e SQL", "Python e Docker"]  # Python 4, Docker 3, SQL 2, Linux 1


def _vagas_de_ti(textos=VAGAS_DE_TI):
    for i, texto in enumerate(textos):
        cand_db.registrar_vaga_recebida(email=f"v{i}@exemplo.com", empresa=f"Empresa {i}", cargo="Analista", texto=texto, categoria="TI")


def _tudo_em_dia():
    """Trilha completa e todos os cartões respondidos agora: não sobra nada para estudar."""
    for _, item in trilha.itens():
        trilha.marcar(item[0])
    for cartao in treino.CARTOES:
        treino.responder(cartao[0], True)


def _curriculo_falso(teste):
    """O texto do currículo vem de teste.curriculo (nenhum PDF é lido nos testes); o leitor falso fica em teste.leitor."""
    teste.curriculo = ""
    p = mock.patch.object(plano.curriculo_ia, "obter_texto_curriculo", side_effect=lambda caminho: teste.curriculo)
    teste.leitor = p.start()
    teste.addCleanup(p.stop)


class TestPlano(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        _curriculo_falso(self)

    def test_plano_com_dados_do_treino_da_trilha_e_do_radar(self):
        _vagas_de_ti()
        p = plano.gerar(HOJE, "Sei Python e SQL.")
        self.assertEqual([dia for dia, _ in p], [HOJE + timedelta(days=i) for i in range(7)])
        for _, tarefas in p:
            self.assertEqual(tarefas[0]["texto"], "Treino técnico: revisar 5 cartões")
            self.assertTrue(1 <= len(tarefas) <= 3 and sum(t["min"] for t in tarefas) <= 30, tarefas)
        # Trilha e Radar em revezamento; o Radar só sugere o que o currículo não cita (Python e SQL ficam de fora)
        self.assertEqual([tarefas[1]["id"] for _, tarefas in p], ["trilha:n1a", "radar:Docker", "trilha:n1b", "radar:Linux", "trilha:n1c", "trilha:n1a", "radar:Docker"])
        self.assertEqual(p[0][1][1]["texto"], "Trilha: Instalar e formatar Windows, drivers e Office")
        self.assertEqual(p[1][1][1]["texto"], "Radar: estudar Docker")
        self.assertEqual(p[1][1][1]["link"], radar_ti.trilha("Docker")[0][1])
        self.assertTrue(p[1][1][1]["link"].startswith("https://www.google.com/search?q="))
        self.assertTrue(p[0][1][1]["link"].startswith("https://www.google.com/search?q="))
        self.assertEqual(p[0][1][0]["link"], "")  # O treino não tem link: a janela abre o próprio treino

    def test_sem_vagas_o_plano_sai_so_com_treino_e_trilha(self):
        p = plano.gerar(HOJE, "")
        self.assertEqual({t["id"] for _, tarefas in p for t in tarefas}, {"treino", "trilha:n1a", "trilha:n1b", "trilha:n1c"})
        self.assertTrue(all(len(tarefas) == 2 for _, tarefas in p))

    def test_radar_com_erro_nao_derruba_o_plano(self):
        _vagas_de_ti()
        with mock.patch.object(radar_ti, "radar", side_effect=RuntimeError("sem banco")):
            p = plano.gerar(HOJE, "")
        self.assertEqual({t["id"] for _, tarefas in p for t in tarefas}, {"treino", "trilha:n1a", "trilha:n1b", "trilha:n1c"})

    def test_trilha_completa_o_plano_sai_com_treino_e_radar(self):
        _vagas_de_ti()
        for _, item in trilha.itens():
            trilha.marcar(item[0])
        p = plano.gerar(HOJE, "Sei Python e SQL.")
        self.assertEqual({t["id"] for _, tarefas in p for t in tarefas}, {"treino", "radar:Docker", "radar:Linux"})

    def test_sem_nada_para_estudar_o_plano_sai_vazio_sem_erro(self):
        _tudo_em_dia()
        p = plano.gerar(HOJE, "")
        self.assertEqual([tarefas for _, tarefas in p], [[]] * 7)
        self.assertEqual(plano.progresso(p), (0, 0))
        self.assertEqual(plano.tarefa_de_hoje(HOJE), "")

    def test_poucos_cartoes_e_um_so_cartao(self):
        for cartao in treino.CARTOES[1:]:
            treino.responder(cartao[0], True)
        p = plano.gerar(HOJE, "")
        self.assertEqual(p[0][1][0]["texto"], "Treino técnico: revisar 1 cartão")
        self.assertEqual(p[0][1][0]["min"], 2)

    def test_o_radar_usa_o_curriculo_do_perfil_ativo(self):
        _vagas_de_ti()
        self.curriculo = "Sei Python e SQL."
        p = plano.gerar(HOJE)
        self.leitor.assert_called_with(self.ambiente.curriculo)
        self.assertEqual({t["id"] for _, tarefas in p for t in tarefas if t["id"].startswith("radar:")}, {"radar:Docker", "radar:Linux"})

    def test_curriculo_ilegivel_nao_derruba_o_plano(self):
        _vagas_de_ti()
        self.leitor.side_effect = FileNotFoundError("sem currículo")
        p = plano.gerar(HOJE)
        self.assertIn("radar:Python", {t["id"] for _, tarefas in p for t in tarefas})  # Sem o currículo, nada "já consta"

    def test_gerar_de_novo_refaz_o_plano_e_guarda_as_marcas_do_dia(self):
        plano.gerar(HOJE, "")
        plano.marcar(HOJE, "trilha:n1a")
        trilha.marcar("n1a")  # A trilha avançou: o próximo passo muda
        novo = plano.gerar(HOJE, "")
        self.assertEqual(novo[0][1][1]["id"], "trilha:n1b")
        self.assertEqual(plano.plano_atual(HOJE), novo)
        self.assertEqual(plano.feitas(HOJE), {"trilha:n1a"})

    def test_o_plano_vale_a_semana_e_depois_se_renova(self):
        primeiro = plano.plano_atual(HOJE)
        self.assertEqual(plano.plano_atual(HOJE + timedelta(days=6)), primeiro)
        trilha.marcar("n1a")
        self.assertEqual(plano.plano_atual(HOJE + timedelta(days=6)), primeiro)  # Guardado: não muda sozinho no meio da semana
        outro = plano.plano_atual(HOJE + timedelta(days=7))
        self.assertEqual(outro[0][0], HOJE + timedelta(days=7))
        self.assertEqual(outro[0][1][1]["id"], "trilha:n1b")

    def test_plano_guardado_estragado_e_refeito(self):
        cand_db.meta_salvar(plano.CHAVE_PLANO, "{estragado")
        self.assertEqual(len(plano.plano_atual(HOJE)), 7)
        cand_db.meta_salvar(plano.CHAVE_FEITAS + HOJE.isoformat(), "nao e json")
        self.assertEqual(plano.feitas(HOJE), set())

    def test_marcar_e_desmarcar_por_data(self):
        plano.marcar(HOJE, "treino")
        plano.marcar(HOJE, "trilha:n1a")
        plano.marcar(HOJE, "treino")  # Marcar duas vezes é o mesmo que uma
        self.assertEqual(plano.feitas(HOJE), {"treino", "trilha:n1a"})
        self.assertEqual(plano.feitas(HOJE + timedelta(days=1)), set())
        plano.marcar(HOJE, "treino", False)
        self.assertEqual(plano.feitas(HOJE), {"trilha:n1a"})

    def test_progresso_da_semana(self):
        p = plano.plano_atual(HOJE)
        self.assertEqual(plano.progresso(p), (0, 14))
        plano.marcar(HOJE, "treino")
        plano.marcar(HOJE + timedelta(days=1), "trilha:n1b")
        plano.marcar(HOJE + timedelta(days=2), "nao-esta-no-plano")  # Marca de uma tarefa que o plano não tem: não conta
        self.assertEqual(plano.progresso(p), (2, 14))

    def test_sequencia_de_dias_seguidos(self):
        dia = lambda atras: HOJE - timedelta(days=atras)
        self.assertEqual(plano.sequencia(HOJE), 0)
        plano.marcar(dia(1), "treino")
        plano.marcar(dia(2), "treino")
        self.assertEqual(plano.sequencia(HOJE), 2)  # Hoje ainda sem tarefa feita não quebra a sequência
        plano.marcar(HOJE, "treino")
        self.assertEqual(plano.sequencia(HOJE), 3)
        plano.marcar(dia(4), "treino")  # Um dia sem nada (D-3) separa
        self.assertEqual(plano.sequencia(HOJE), 3)
        plano.marcar(dia(1), "treino", False)
        self.assertEqual(plano.sequencia(HOJE), 1)
        self.assertEqual(plano.sequencia(HOJE + timedelta(days=2)), 0)  # Dois dias depois sem nada: recomeça

    def test_tarefa_de_hoje_e_a_primeira_que_falta(self):
        self.assertEqual(plano.tarefa_de_hoje(HOJE), "")  # Ainda sem plano: só lê, não monta nada
        self.assertIsNone(cand_db.meta_obter(plano.CHAVE_PLANO))
        plano.plano_atual(HOJE)
        self.assertEqual(plano.tarefa_de_hoje(HOJE), "Treino técnico: revisar 5 cartões")
        plano.marcar(HOJE, "treino")
        self.assertEqual(plano.tarefa_de_hoje(HOJE), "Trilha: Instalar e formatar Windows, drivers e Office")
        plano.marcar(HOJE, "trilha:n1a")
        self.assertEqual(plano.tarefa_de_hoje(HOJE), "")
        plano.marcar(HOJE, "treino", False)
        self.assertEqual(plano.tarefa_de_hoje(HOJE), "Treino técnico: revisar 5 cartões")
        self.assertEqual(plano.tarefa_de_hoje(HOJE + timedelta(days=7)), "")  # O plano guardado já não cobre esse dia


def _botoes(widget):
    achados = [widget] if isinstance(widget, ctk.CTkButton) else []
    for filho in widget.winfo_children():
        achados += _botoes(filho)
    return achados


class TestJanela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        _curriculo_falso(self)

    def _abrir(self):
        refs = plano_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        return refs

    def test_marcar_na_janela_salva_e_atualiza_a_barra_e_a_sequencia(self):
        refs = self._abrir()
        hoje = date.today()
        self.assertEqual(refs["dialogo"].title(), "📅 Plano de estudos da semana")
        self.assertEqual(len(refs["caixas"]), 14)
        self.assertEqual(refs["barra"].get(), 0)
        self.assertIn("0 de 14", refs["progresso"].cget("text"))
        self.assertIn("Sem sequência", refs["sequencia"].cget("text"))
        refs["caixas"][(0, "treino")].toggle()  # Faz o que o clique faz: marca a caixa e chama o comando da janela
        self.assertEqual(plano.feitas(hoje), {"treino"})
        self.assertAlmostEqual(refs["barra"].get(), 1 / 14)
        self.assertIn("1 de 14", refs["progresso"].cget("text"))
        self.assertIn("1 dia seguido", refs["sequencia"].cget("text"))
        refs["caixas"][(0, "trilha:n1a")].select()
        refs["clicou"](0, "trilha:n1a")
        self.assertAlmostEqual(refs["barra"].get(), 2 / 14)
        self.assertIn("1 dia seguido", refs["sequencia"].cget("text"))  # Duas tarefas no mesmo dia: continua 1 dia
        refs["caixas"][(1, "treino")].toggle()  # O dia que ainda não chegou está desabilitado: o clique não faz nada
        self.assertEqual(refs["caixas"][(1, "treino")].cget("state"), "disabled")
        self.assertEqual(plano.feitas(hoje + timedelta(days=1)), set())
        refs["caixas"][(0, "treino")].toggle()
        refs["caixas"][(0, "trilha:n1a")].toggle()
        self.assertEqual(plano.feitas(hoje), set())
        self.assertEqual(refs["barra"].get(), 0)
        self.assertIn("Sem sequência", refs["sequencia"].cget("text"))

    def test_a_janela_mostra_a_sequencia_que_ja_existia(self):
        for atras in (1, 2, 3):
            plano.marcar(date.today() - timedelta(days=atras), "treino")
        self.assertIn("3 dias seguidos", self._abrir()["sequencia"].cget("text"))

    def test_gerar_de_novo_refaz_a_lista(self):
        refs = self._abrir()
        self.assertIn((0, "trilha:n1a"), refs["caixas"])
        trilha.marcar("n1a")
        refs["gerar"]()
        self.assertNotIn((0, "trilha:n1a"), refs["caixas"])
        self.assertIn((0, "trilha:n1b"), refs["caixas"])
        self.assertIn("refeito", refs["status"].cget("text"))
        self.assertEqual(plano.progresso(plano.plano_atual())[1], 14)

    def test_botoes_de_estudar_e_de_treinar(self):
        _vagas_de_ti()
        self.curriculo = "Sei Python e SQL."
        refs = self._abrir()
        botoes = _botoes(refs["dialogo"])
        estudar = [b for b in botoes if b.cget("text") == "📚 Estudar"]
        treinar = [b for b in botoes if b.cget("text") == "🧠 Treinar"]
        self.assertEqual((len(estudar), len(treinar)), (7, 7))
        with mock.patch.object(plano_gui.webbrowser, "open") as abrir_pagina:
            estudar[1].invoke()
        self.assertIn("Docker", abrir_pagina.call_args[0][0])  # O segundo dia do plano é o do Radar
        with mock.patch.object(plano_gui.treino_tecnico_gui, "abrir") as abrir_treino:
            treinar[0].invoke()
        abrir_treino.assert_called_once_with(self.root)

    def test_sem_nada_para_estudar_a_janela_abre_vazia(self):
        _tudo_em_dia()
        refs = self._abrir()
        self.assertEqual(refs["caixas"], {})
        self.assertIn("0 de 0", refs["progresso"].cget("text"))
        self.assertEqual(refs["barra"].get(), 0)


if __name__ == "__main__":
    unittest.main()
