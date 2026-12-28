"""Primeiros 90 dias no emprego: o plano de cada cargo (estrutura e texto dos itens), a fase pela data, a data de início, os itens próprios e as marcas
no banco do app, os textos para copiar (resposta de entrevista, lista e perguntas), a janela escondida e a função no celular. Tudo local: pasta
temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import os
import re
import tkinter
import unittest
from datetime import date
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_plano90 as celular_plano
import modules.celular_telas as celular
import modules.plano_90_dias as plano90
import modules.plano_90_dias_gui as janela
import modules.ui_tema as tema
from modules.utils import remover_acentos

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
INICIO = date(2026, 12, 29)  # Datas fixas: o dia 30 é 27/01/2027, o 60 é 26/02/2027 e o 90 é 28/03/2027
SUPORTE_1 = "suporte_1_sistemas"  # "mapear os sistemas e quem é o dono de cada um"
GRANDE = "x" * 140


def chaves_do_banco():
    with cand_db._conexao() as con:
        return {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta")}


def todos_os_itens():
    return [(c, n, i) for c in plano90.CARGOS for n, fase in enumerate(c.fases, 1) for i in fase]


class TestEstrutura(unittest.TestCase):
    def test_cinco_cargos_tres_fases_e_de_cinco_a_sete_itens_por_fase(self):
        self.assertEqual([c.id for c in plano90.CARGOS], ["suporte", "infra", "dev", "dados", "seguranca"])
        self.assertEqual([(f.primeiro, f.ultimo) for f in plano90.FASES], [(1, 30), (31, 60), (61, 90)])
        for c in plano90.CARGOS:
            self.assertTrue(c.nome and c.resumo and c.da_empresa, c.id)
            self.assertEqual(len(c.fases), 3, c.id)
            for n, fase in enumerate(c.fases, 1):
                self.assertTrue(5 <= len(fase) <= 7, (c.id, n, len(fase)))

    def test_ids_unicos_curtos_e_com_cargo_e_fase_e_nenhum_parece_item_do_usuario(self):
        ids = [i.id for _, _, i in todos_os_itens()]
        self.assertEqual(len(ids), len(set(ids)))
        for c, n, i in todos_os_itens():
            self.assertRegex(i.id, rf"^{c.id}_{n}_[a-z0-9]+$")
            self.assertLessEqual(len(i.id), 30, i.id)
            self.assertNotRegex(i.id.rsplit("_", 1)[1], r"^p[1-3]$", i.id)  # pN é o id dos itens que o usuário acrescenta

    def test_textos_ate_140_letras_sem_repetir_no_cargo_e_cada_um_e_uma_acao_no_infinitivo(self):
        for c, n, i in todos_os_itens():
            self.assertTrue(0 < len(i.texto) <= 140, (i.id, len(i.texto)))
            self.assertEqual(i.texto, " ".join(i.texto.split()), i.id)
            self.assertFalse(i.texto.endswith((".", ",", ";", ":")) or ";" in i.texto, i.id)  # A resposta de entrevista junta os itens com ponto e vírgula
            self.assertRegex(i.texto, r"^[a-zçãõáéíóúê]+(ar|er|ir|or) ", i.id)  # "Eu vou" + verbo: é assim que a resposta de entrevista os usa
        for c in plano90.CARGOS:
            textos = [i.texto for fase in c.fases for i in fase]
            self.assertEqual(len(textos), len(set(textos)), c.id)

    def test_nenhum_item_perigoso_e_acesso_e_producao_so_com_cuidado(self):
        perigosos = re.compile(r"\b(apag|delet|exclu|desligu|desativ|format|reinici|derrub|admin|root|privileg|irrestrit|sudo|chmod)")
        for c, n, i in todos_os_itens():
            sem_acento = remover_acentos(i.texto.lower())
            self.assertIsNone(perigosos.search(sem_acento), i.id)
            if "acesso" in sem_acento:
                self.assertTrue(any(t in sem_acento for t in ("so de leitura", "so com leitura", "combinar", "dono", "aprova", "autorizacao")), i.id)
            if "producao" in sem_acento:
                self.assertIn("sem mexer", sem_acento, i.id)

    def test_exemplos_do_roteiro_estao_em_todos_os_cargos(self):
        for c in plano90.CARGOS:
            primeira, segunda = [i.texto for i in c.fases[0]], [i.texto for i in c.fases[1]]
            self.assertIn("pedir ao gestor como será medido o meu trabalho", primeira, c.id)
            self.assertTrue(any(t.startswith("documentar") for t in segunda), c.id)

    def test_seis_perguntas_para_o_gestor(self):
        self.assertEqual(len(plano90.PERGUNTAS_AO_GESTOR), 6)
        self.assertEqual(len(set(plano90.PERGUNTAS_AO_GESTOR)), 6)
        for pergunta in plano90.PERGUNTAS_AO_GESTOR:
            self.assertTrue(pergunta.endswith("?"), pergunta)


class TestSituacao(unittest.TestCase):
    def sit(self, hoje, inicio=INICIO):
        return plano90.situacao(inicio, hoje)

    def test_limites_de_cada_fase(self):
        for hoje, dia, fase in ((date(2026, 12, 29), 1, 1), (date(2027, 1, 27), 30, 1), (date(2027, 1, 28), 31, 2), (date(2027, 2, 26), 60, 2),
                                (date(2027, 2, 27), 61, 3), (date(2027, 3, 28), 90, 3)):
            s = self.sit(hoje)
            self.assertEqual((s["estado"], s["dia"], s["fase"]), (plano90.DURANTE, dia, fase), hoje)

    def test_no_meio_da_primeira_fase_diz_quanto_falta_para_o_fim_de_cada_uma(self):
        s = self.sit(date(2027, 1, 9))
        self.assertEqual(s["texto"], "Hoje é o dia 12 de 90: você está na fase 1 (aprender e observar); faltam 18 dias para o fim (até 27/01/2027).")
        self.assertEqual([f["texto"] for f in s["fases"]], ["faltam 18 dias para o fim (até 27/01/2027)", "começa em 28/01/2027; faltam 48 dias para o fim",
                                                            "começa em 27/02/2027; faltam 78 dias para o fim"])
        self.assertEqual([f["faltam"] for f in s["fases"]], [18, 48, 78])
        self.assertEqual((s["fases"][0]["de"], s["fases"][0]["ate"], s["fases"][2]["ate"]), (date(2026, 12, 29), date(2027, 1, 27), date(2027, 3, 28)))

    def test_fase_que_passou_ultimo_dia_e_falta_um_dia(self):
        s = self.sit(date(2027, 2, 10))
        self.assertEqual((s["dia"], s["fase"]), (44, 2))
        self.assertEqual(s["fases"][0]["texto"], "terminou em 27/01/2027")
        self.assertEqual(s["fases"][1]["texto"], "faltam 16 dias para o fim (até 26/02/2027)")
        self.assertEqual(self.sit(date(2027, 1, 27))["texto"], "Hoje é o dia 30 de 90: você está na fase 1 (aprender e observar); hoje é o último dia (até 27/01/2027).")
        self.assertEqual(self.sit(date(2027, 1, 26))["fases"][0]["texto"], "falta 1 dia para o fim (até 27/01/2027)")

    def test_antes_de_comecar_e_depois_dos_90_dias(self):
        antes = self.sit(date(2026, 12, 20))
        self.assertEqual((antes["estado"], antes["fase"]), (plano90.ANTES, None))
        self.assertEqual(antes["texto"], "O emprego começa em 9 dias (29/12/2026). Use o plano para a entrevista e para a primeira semana.")
        self.assertIn("começa amanhã (29/12/2026)", self.sit(date(2026, 12, 28))["texto"])
        self.assertIn("começa em 2 dias", self.sit(date(2026, 12, 27))["texto"])
        self.assertEqual(self.sit(date(2026, 12, 28))["fases"][0]["texto"], "começa em 29/12/2026; faltam 30 dias para o fim")
        depois = self.sit(date(2027, 3, 29))
        self.assertEqual((depois["estado"], depois["dia"], depois["fase"]), (plano90.DEPOIS, 91, None))
        self.assertEqual(depois["texto"], "Os 90 dias terminaram em 28/03/2027. Combine com o gestor as metas dos próximos 90 dias.")

    def test_sem_data_nao_inventa_fase_e_ano_bissexto_conta_certo(self):
        s = plano90.situacao(None, date(2027, 1, 9))
        self.assertEqual((s["estado"], s["dia"], s["fase"]), (plano90.SEM_DATA, None, None))
        self.assertTrue(s["texto"].startswith("Sem data de início"))
        self.assertEqual([f["texto"] for f in s["fases"]], ["", "", ""])
        bissexto = plano90.situacao(date(2028, 2, 10), date(2028, 3, 10))  # 2028 tem 29 de fevereiro
        self.assertEqual((bissexto["dia"], bissexto["fase"]), (30, 1))
        self.assertEqual([f["ate"] for f in bissexto["fases"]], [date(2028, 3, 10), date(2028, 4, 9), date(2028, 5, 9)])

    def test_sem_dar_o_dia_vale_o_dia_de_hoje(self):
        with mock.patch.object(plano90, "dia_de_hoje", return_value=date(2027, 1, 9)):
            self.assertEqual(plano90.situacao(INICIO)["dia"], 12)


class TestData(unittest.TestCase):
    HOJE = date(2026, 12, 28)

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_os_jeitos_de_escrever_a_data(self):
        for texto in ("29/12/2026", "  29/12/2026  ", "29/12/26", "29-12-2026", "29.12.2026", "2026-12-29", "29/12/2026\n"):
            self.assertEqual(plano90.ler_data(texto, self.HOJE), INICIO, repr(texto))
        self.assertEqual(plano90.ler_data("1/2/2027", self.HOJE), date(2027, 2, 1))

    def test_data_que_nao_da_para_ler_explica_o_que_fazer(self):
        for texto, trecho in (("", "Escreva a data de início, como 29/12/2026."), ("abc", "Não entendi a data “abc”"), ("29/12", "Não entendi"), ("29/12/20266", "Não entendi"),
                              ("2026/12/29", "Não entendi"), ("31/02/2026", "O dia 31/02/2026 não existe no calendário"), ("29/13/2026", "O dia 29/13/2026 não existe"),
                              ("0/1/2027", "O dia 00/01/2027 não existe"), ("29/12/2062", "29/12/2062 está a mais de 1 ano de hoje (28/12/2026). Confira o ano."),
                              ("30/12/2027", "está a mais de 1 ano"), ("26/12/2025", "está a mais de 1 ano")):
            with self.assertRaises(plano90.ErroPlano, msg=texto) as erro:
                plano90.ler_data(texto, self.HOJE)
            self.assertIn(trecho, str(erro.exception), texto)
        self.assertEqual(plano90.ler_data("29/12/2027", self.HOJE), date(2027, 12, 29))  # Exatamente 366 dias para a frente ainda vale
        self.assertEqual(plano90.ler_data("27/12/2025", self.HOJE), date(2025, 12, 27))  # E para trás também

    def test_salvar_guardar_tirar_e_erro_que_nao_apaga_a_data_antiga(self):
        self.assertIsNone(plano90.inicio())
        self.assertEqual(plano90.salvar_inicio("29/12/2026", self.HOJE), INICIO)
        self.assertEqual((plano90.inicio(), chaves_do_banco()["plano_90_dias:inicio"]), (INICIO, "2026-12-29"))
        with self.assertRaises(plano90.ErroPlano):
            plano90.salvar_inicio("31/02/2026", self.HOJE)
        self.assertEqual(plano90.inicio(), INICIO)
        self.assertIsNone(plano90.salvar_inicio("   ", self.HOJE))  # Vazio tira a data
        self.assertIsNone(plano90.inicio())

    def test_valor_estranho_no_banco_vira_sem_data(self):
        for lixo in ("lixo", "2026-13-40", "29/12/2026", "None"):
            cand_db.meta_salvar("plano_90_dias:inicio", lixo)
            self.assertIsNone(plano90.inicio(), lixo)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def textos(self, fase, cargo=None):
        return [l.texto for l in plano90.plano(cargo)[fase - 1]]


class TestPlanoNoBanco(Base):
    def test_sem_escolha_vale_o_primeiro_cargo_e_valor_estranho_tambem(self):
        self.assertEqual(plano90.cargo_atual().id, "suporte")
        plano90.escolher_cargo("dev")
        self.assertEqual(plano90.cargo_atual().id, "dev")
        for lixo in ("nao_existe", "DEV", "5"):
            cand_db.meta_salvar("plano_90_dias:cargo", lixo)
            self.assertEqual(plano90.cargo_atual().id, "suporte", lixo)

    def test_cargo_que_nao_existe_levanta_erro_e_nao_grava(self):
        antes = chaves_do_banco()
        for ruim in ("nao_existe", None, 3, ["dev"]):
            with self.assertRaises(ValueError):
                plano90.escolher_cargo(ruim)
        self.assertEqual(chaves_do_banco(), antes)

    def test_o_plano_traz_as_tres_fases_com_os_itens_do_cargo_sem_marcas(self):
        fases = plano90.plano()
        self.assertEqual([len(f) for f in fases], [7, 7, 7])
        self.assertFalse(any(l.feito or l.proprio for fase in fases for l in fase))
        self.assertEqual([l.id for l in fases[0]], [i.id for i in plano90.cargo("suporte").fases[0]])
        self.assertEqual([(l.fase, l.id.split("_")[1]) for fase in fases for l in fase if l.fase != int(l.id.split("_")[1])], [])
        plano90.escolher_cargo("seguranca")
        self.assertTrue(all(l.id.startswith("seguranca_") for fase in plano90.plano() for l in fase))
        self.assertTrue(all(l.id.startswith("infra_") for fase in plano90.plano("infra") for l in fase))  # Pedindo o cargo, vale o pedido

    def test_marcar_e_desmarcar_grava_e_conta(self):
        self.assertEqual(plano90.marcar(SUPORTE_1).feito, True)
        self.assertTrue(plano90.item(SUPORTE_1).feito)
        self.assertEqual(chaves_do_banco()["plano_90_dias:feito:" + SUPORTE_1], "1")
        plano90.marcar("suporte_1_medida")
        self.assertEqual(plano90.contagem(plano90.plano()[0]), (2, 7))
        self.assertEqual(plano90.contagem(plano90.plano()[1]), (0, 7))
        self.assertEqual(plano90.marcar(SUPORTE_1, False).feito, False)
        self.assertEqual(plano90.contagem(plano90.plano()[0]), (1, 7))
        self.assertEqual(plano90.plano("dev")[0][0].feito, False)  # A marca é do item do cargo, não de todos

    def test_item_que_nao_existe_levanta_erro_sem_gravar(self):
        antes = chaves_do_banco()
        for ruim in ("nao_existe", None, 5, [SUPORTE_1], {"id": SUPORTE_1}, "suporte_1_p1", "suporte_4_p1", "dev_1_sistemas", "../x"):
            with self.assertRaises(ValueError, msg=str(ruim)):
                plano90.marcar(ruim)
            with self.assertRaises(ValueError, msg=str(ruim)):
                plano90.item(ruim)
        self.assertEqual(chaves_do_banco(), antes)

    def test_valores_estranhos_no_banco_nao_derrubam_nada(self):
        cand_db.meta_salvar("plano_90_dias:feito:" + SUPORTE_1, "sim")
        cand_db.meta_salvar("plano_90_dias:feito:item_antigo_que_nao_existe_mais", "1")
        cand_db.meta_salvar("plano_90_dias:proprio:suporte:1:1", "x" * 300)
        cand_db.meta_salvar("plano_90_dias:proprio:suporte:1:2", "   \n  ")
        cand_db.meta_salvar("plano_90_dias:proprio:cargo_que_nao_existe:1:1", "fantasma")
        cand_db.meta_salvar("plano_90_dias:proprio:suporte:1:9", "posição que não existe")
        fase = plano90.plano()[0]
        self.assertFalse(fase[0].feito)
        self.assertEqual([l.texto for l in fase if l.proprio], ["x" * 140])
        self.assertEqual(sum(l.feito for f in plano90.plano() for l in f), 0)


class TestItensProprios(Base):
    def test_acrescentar_limpa_o_texto_e_vai_para_o_fim_da_fase_certa(self):
        linha = plano90.acrescentar(1, "  estudar   o sistema\nde chamados  ")
        self.assertEqual((linha.id, linha.fase, linha.texto, linha.proprio, linha.feito), ("suporte_1_p1", 1, "estudar o sistema de chamados", True, False))
        self.assertEqual(self.textos(1)[-1], "estudar o sistema de chamados")
        self.assertEqual(len(self.textos(1)), 8)
        self.assertEqual((len(self.textos(2)), len(self.textos(3))), (7, 7))
        self.assertEqual(chaves_do_banco()["plano_90_dias:proprio:suporte:1:1"], "estudar o sistema de chamados")
        self.assertEqual(plano90.item("suporte_1_p1").texto, "estudar o sistema de chamados")

    def test_ate_tres_por_fase_e_a_quarta_explica(self):
        for n in (1, 2, 3):
            self.assertEqual(plano90.acrescentar(2, f"item {n}").id, f"suporte_2_p{n}")
        antes = chaves_do_banco()
        with self.assertRaises(plano90.ErroPlano) as erro:
            plano90.acrescentar(2, "item 4")
        self.assertEqual(str(erro.exception), "Você já tem 3 itens seus na fase 2. Tire um para acrescentar outro.")
        self.assertEqual(chaves_do_banco(), antes)
        self.assertEqual(plano90.acrescentar(1, "outra fase aceita").id, "suporte_1_p1")  # O limite é por fase
        plano90.escolher_cargo("dev")
        self.assertEqual(plano90.acrescentar(2, "outro cargo aceita").id, "dev_2_p1")  # E por cargo

    def test_ate_140_letras_e_erro_de_digitacao_nao_grava(self):
        self.assertEqual(plano90.acrescentar(1, GRANDE).texto, GRANDE)  # Exatamente 140 vale
        antes = chaves_do_banco()
        for texto, trecho in (("x" * 141, "O item tem 141 letras e o máximo é 140. Encurte 1."), ("", "Escreva o item antes de acrescentar."), ("  \n ", "Escreva o item"),
                              (None, "Escreva o item"), ("X" * 140, "Esse item já está nesta fase."), ("MAPEAR os sistemas e quem é o dono de cada um", "Esse item já está nesta fase."),
                              (GRANDE, "Esse item já está nesta fase.")):
            with self.assertRaises(plano90.ErroPlano, msg=str(texto)) as erro:
                plano90.acrescentar(1, texto)
            self.assertIn(trecho, str(erro.exception))
        self.assertEqual(chaves_do_banco(), antes)

    def test_fase_impossivel_levanta_erro_de_dado_e_nao_de_digitacao(self):
        for ruim in (0, 4, -1, True, "1", None, 1.0):
            with self.assertRaises(ValueError, msg=str(ruim)) as erro:
                plano90.acrescentar(ruim, "texto")
            self.assertNotIsInstance(erro.exception, plano90.ErroPlano)
        with self.assertRaises(ValueError):
            plano90.acrescentar(1, "texto", "cargo_que_nao_existe")

    def test_marcar_um_item_seu_e_tirar_limpa_a_marca_e_o_lugar_volta(self):
        plano90.acrescentar(1, "primeiro")
        plano90.acrescentar(1, "segundo")
        plano90.marcar("suporte_1_p2")
        self.assertTrue(plano90.item("suporte_1_p2").feito)
        self.assertEqual(plano90.tirar("suporte_1_p2").texto, "segundo")
        self.assertEqual([l.id for l in plano90.plano()[0] if l.proprio], ["suporte_1_p1"])
        with self.assertRaises(ValueError):
            plano90.item("suporte_1_p2")  # Já foi tirado
        novo = plano90.acrescentar(1, "terceiro")  # Pega o lugar livre e não herda a marca do item tirado
        self.assertEqual((novo.id, plano90.item(novo.id).feito), ("suporte_1_p2", False))
        self.assertEqual([l.texto for l in plano90.plano()[0] if l.proprio], ["primeiro", "terceiro"])

    def test_so_tira_o_que_e_seu(self):
        plano90.acrescentar(3, "meu")
        antes = chaves_do_banco()
        for ruim in (SUPORTE_1, "suporte_3_p2", "nao_existe", None, 4):
            with self.assertRaises(ValueError, msg=str(ruim)):
                plano90.tirar(ruim)
        self.assertEqual(chaves_do_banco(), antes)
        self.assertEqual(plano90.tirar("suporte_3_p1").fase, 3)

    def test_os_itens_de_cada_cargo_ficam_guardados_no_cargo(self):
        plano90.acrescentar(1, "do suporte")
        plano90.escolher_cargo("infra")
        self.assertFalse(any(l.proprio for f in plano90.plano() for l in f))
        plano90.acrescentar(1, "da infra")
        plano90.escolher_cargo("suporte")
        self.assertEqual([l.texto for l in plano90.plano()[0] if l.proprio], ["do suporte"])
        self.assertEqual([l.texto for l in plano90.plano("infra")[0] if l.proprio], ["da infra"])

    def test_so_chaves_com_o_prefixo_e_nada_de_dado_de_empresa(self):
        antes = set(chaves_do_banco())
        plano90.escolher_cargo("dados")
        plano90.salvar_inicio("29/12/2026", date(2026, 12, 28))
        plano90.marcar("dados_1_fontes")
        plano90.acrescentar(2, "meu item")
        plano90.tirar("dados_2_p1")
        plano90.texto_entrevista()
        plano90.texto_lista()
        novas = set(chaves_do_banco()) - antes
        self.assertTrue(novas)
        self.assertEqual({c for c in novas if not c.startswith("plano_90_dias:")}, set())
        self.assertEqual({c for c in novas if c.count(":") > 1 and not c.startswith(("plano_90_dias:feito:dados_", "plano_90_dias:proprio:dados:"))}, set())


class TestTextos(Base):
    def paragrafos(self, texto):
        return texto.strip().split("\n\n")

    def itens_falados(self, paragrafo):
        """Os itens que a fase cita: o que vem depois de 'Eu vou', separado por ponto e vírgula."""
        corpo = paragrafo.split(" Eu vou ", 1)[1].rstrip(".")
        return [p.removeprefix("e ") for p in corpo.split("; ")]

    def test_a_resposta_de_entrevista_usa_so_itens_do_plano_em_primeira_pessoa_e_dura_de_60_a_90_segundos(self):
        for c in plano90.CARGOS:
            texto = plano90.texto_entrevista(c.id)
            partes = self.paragrafos(texto)
            self.assertEqual(len(partes), 4, c.id)
            self.assertTrue(partes[0].startswith("Nos primeiros 30 dias, o meu foco é aprender e observar"), c.id)
            self.assertTrue(partes[1].startswith("Do dia 31 ao dia 60, o foco é entregar o primeiro resultado."), c.id)
            self.assertTrue(partes[2].startswith("Do dia 61 ao dia 90, o foco é melhorar e propor."), c.id)
            self.assertTrue(partes[3].startswith("Antes de mexer em qualquer sistema, eu combino com o gestor"), c.id)
            for fase, parte in zip(c.fases, partes):
                citados = self.itens_falados(parte)
                self.assertTrue(2 <= len(citados) <= 3, (c.id, citados))
                self.assertEqual([t for t in citados if t not in {i.texto for i in fase}], [], c.id)  # Nada que não esteja no plano do cargo
                self.assertEqual(citados[0], fase[0].texto)  # Sem itens seus, a ordem do plano
            self.assertEqual(plano90.pendencias(texto), 3, c.id)
            self.assertIn(c.da_empresa, partes[3])
            self.assertTrue(60 <= plano90.segundos_de_fala(texto) <= 90, (c.id, plano90.segundos_de_fala(texto)))
            self.assertTrue(texto.endswith(".\n"))

    def test_os_itens_seus_entram_primeiro_e_so_na_fase_deles_e_a_marca_nao_muda_o_texto(self):
        plano90.acrescentar(1, "Estudar o sistema de chamados.")
        plano90.acrescentar(2, "SQL avançado para relatórios")
        plano90.marcar(SUPORTE_1)
        partes = self.paragrafos(plano90.texto_entrevista())
        self.assertEqual(self.itens_falados(partes[0])[0], "estudar o sistema de chamados")  # Sem ponto e com a inicial minúscula
        self.assertEqual(self.itens_falados(partes[1])[0], "SQL avançado para relatórios")  # Sigla fica como está
        self.assertEqual(self.itens_falados(partes[1])[1], plano90.cargo("suporte").fases[1][0].texto)
        self.assertNotIn("estudar o sistema", partes[1] + partes[2])
        self.assertIn("mapear os sistemas", partes[0])  # O item já marcado como feito também entra: a resposta é sobre o plano
        self.assertEqual(plano90.pendencias(plano90.texto_entrevista()), 3)

    def test_com_itens_seus_do_tamanho_maximo_a_resposta_continua_curta(self):
        for fase in (1, 2, 3):
            for n in (1, 2, 3):
                plano90.acrescentar(fase, (f"estudar o tema {n} " + "bem " * 40)[:140].strip())  # 140 letras e uns 30 palavras cada
        texto = plano90.texto_entrevista()
        for parte in self.paragrafos(texto)[:3]:
            self.assertTrue(1 <= len(self.itens_falados(parte)) <= 3)
        self.assertLessEqual(plano90.segundos_de_fala(texto), 90)
        self.assertGreaterEqual(plano90.segundos_de_fala(texto), 60)

    def test_a_lista_para_o_gestor_tem_as_tres_fases_as_marcas_e_os_itens_seus(self):
        plano90.marcar(SUPORTE_1)
        plano90.acrescentar(2, "um item meu")
        plano90.marcar("suporte_2_p1")
        texto = plano90.texto_lista()
        linhas = texto.splitlines()
        self.assertEqual(linhas[:3], ["Plano dos meus primeiros 90 dias: Suporte técnico (N1/N2)", "", "Dias 1 a 30: aprender e observar"])
        self.assertIn("Dias 31 a 60: entregar o primeiro resultado", linhas)
        self.assertIn("Dias 61 a 90: melhorar e propor", linhas)
        self.assertIn("- [x] mapear os sistemas e quem é o dono de cada um", linhas)
        self.assertIn("- [ ] ler os chamados dos últimos 3 meses e achar os 5 que mais se repetem", linhas)
        self.assertIn("- [x] um item meu", linhas)
        self.assertEqual(sum(l.startswith("- [") for l in linhas), 22)
        self.assertNotIn("Início do emprego", texto)
        self.assertTrue(texto.endswith("Posso ajustar o plano ao que for mais importante para a equipe.\n"))
        plano90.salvar_inicio("29/12/2026", date(2026, 12, 28))
        self.assertEqual(plano90.texto_lista().splitlines()[:3], ["Plano dos meus primeiros 90 dias: Suporte técnico (N1/N2)", "Início do emprego: 29/12/2026", ""])
        self.assertIn("Desenvolvimento", plano90.texto_lista("dev").splitlines()[0])

    def test_perguntas_para_o_gestor_numeradas(self):
        linhas = plano90.texto_perguntas().splitlines()
        self.assertEqual(linhas[0], "Perguntas para o meu gestor na primeira semana")
        self.assertEqual([l[:3] for l in linhas[2:]], ["1. ", "2. ", "3. ", "4. ", "5. ", "6. "])
        self.assertEqual([l[3:] for l in linhas[2:]], list(plano90.PERGUNTAS_AO_GESTOR))

    def test_duracao_e_pendencias(self):
        self.assertEqual((plano90.segundos_de_fala(""), plano90.segundos_de_fala(None), plano90.segundos_de_fala("a " * 144)), (0, 0, 60))
        self.assertEqual((plano90.pendencias(""), plano90.pendencias(None), plano90.pendencias("[preencha] e [preencha] (x)")), (0, 0, 2))

    def test_texto_de_cargo_que_nao_existe(self):
        for funcao in (plano90.texto_entrevista, plano90.texto_lista, plano90.plano):
            with self.assertRaises(ValueError):
                funcao("nao_existe")


class TestArquitetura(unittest.TestCase):
    def imports(self, nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        nomes = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(("modules." if no.level == 1 else "") + no.module)
        return nomes, ast.get_docstring(arvore)

    def test_logica_sem_janela_tela_sem_navegador_e_ninguem_chama_ia(self):
        logica, doc_logica = self.imports("plano_90_dias")
        tela, doc_tela = self.imports("plano_90_dias_gui")
        celular_, doc_celular = self.imports("celular_plano90")
        self.assertTrue(doc_logica and doc_tela and doc_celular)
        for nome, imports in (("lógica", logica), ("celular", celular_)):
            self.assertEqual([i for i in imports if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [], nome)
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | tela | celular_) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas", "modules.utils"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(janela.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(janela.abrir).bind(None, None)

    def test_o_adaptador_do_celular_tem_o_que_o_motor_pede(self):
        self.assertRegex(celular_plano.ID, r"^[a-z0-9_]+$")
        self.assertEqual(celular_plano.ID, "plano90")
        self.assertTrue(celular_plano.TITULO.startswith("🌱 "))
        self.assertGreater(len(celular_plano.RESUMO), 25)
        self.assertTrue(callable(celular_plano.abrir) and callable(celular_plano.agir))


class TestJanela(Base):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        super().setUp()

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        patch = mock.patch.object(ctk, "CTkToplevel", Escondida)
        self.addCleanup(patch.stop)
        patch.start()
        self.hoje = mock.patch.object(plano90, "dia_de_hoje", return_value=date(2027, 1, 9))  # Dia 12 do plano que começa em 29/12/2026
        self.addCleanup(self.hoje.stop)
        self.hoje.start()

    def abrir(self):
        refs = janela.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar, anexar = mock.patch.object(tkinter.Misc, "clipboard_clear"), mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def previa(self, refs):
        return refs["previa"].get("1.0", "end-1c")

    def escrever(self, entrada, texto):
        entrada.delete(0, "end")
        entrada.insert(0, texto)

    def andamento(self, refs, fase):
        return refs["colunas"][fase]["andamento"].cget("text")

    def test_abre_escondida_com_cargo_tres_colunas_e_botoes(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🌱 Primeiros 90 dias no emprego")
        self.assertEqual(refs["menu_cargo"].get(), "Suporte técnico (N1/N2)")
        self.assertEqual(set(refs["colunas"]), {1, 2, 3})
        self.assertEqual(set(refs["caixas"]), {i.id for fase in plano90.cargo("suporte").fases for i in fase})
        self.assertEqual(refs["etiquetas"][SUPORTE_1].cget("text"), "mapear os sistemas e quem é o dono de cada um")
        self.assertTrue(refs["situacao"].cget("text").startswith("Sem data de início"))
        self.assertEqual([self.andamento(refs, n) for n in (1, 2, 3)], ["0 de 7 feitos"] * 3)
        self.assertEqual(refs["botao_entrevista"].cget("text"), "🎤 Copiar como resposta de entrevista")
        self.assertEqual(refs["botao_lista"].cget("text"), "📋 Copiar o plano em lista")
        self.assertIn("perguntas para o gestor", refs["botao_perguntas"].cget("text"))
        self.assertEqual(self.previa(refs), "")
        self.assertEqual(refs["campo_inicio"].get(), "")
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))  # Esc chama a mesma função do botão Fechar (não dá para apertar a tecla numa janela escondida)
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_marcar_grava_conta_e_escurece_o_texto_e_ao_reabrir_a_marca_continua(self):
        refs = self.abrir()
        refs["caixas"][SUPORTE_1].toggle()  # É o que o clique faz
        self.assertTrue(plano90.item(SUPORTE_1).feito)
        self.assertEqual(self.andamento(refs, 1), "1 de 7 feitos")
        self.assertEqual(refs["etiquetas"][SUPORTE_1].cget("text_color"), tema.cor_par("texto_secundario"))
        self.assertTrue(refs["etiquetas"][SUPORTE_1]._label.bind("<Button-1>"))  # Clicar no texto também marca
        refs["caixas"][SUPORTE_1].toggle()
        self.assertEqual((plano90.item(SUPORTE_1).feito, self.andamento(refs, 1)), (False, "0 de 7 feitos"))
        refs["caixas"][SUPORTE_1].toggle()
        refs["caixas"]["suporte_3_proximos"].toggle()
        outra = self.abrir()
        self.assertEqual({i for i, c in outra["caixas"].items() if c.get()}, {SUPORTE_1, "suporte_3_proximos"})
        self.assertEqual((self.andamento(outra, 1), self.andamento(outra, 3)), ("1 de 7 feitos", "1 de 7 feitos"))

    def test_trocar_de_cargo_refaz_as_colunas_e_cada_cargo_guarda_o_seu(self):
        refs = self.abrir()
        refs["caixas"][SUPORTE_1].toggle()
        self.assertTrue(refs["escolher_cargo"]("Desenvolvimento"))
        self.assertEqual((plano90.cargo_atual().id, refs["menu_cargo"].get()), ("dev", "Desenvolvimento"))
        self.assertEqual(set(refs["caixas"]), {i.id for fase in plano90.cargo("dev").fases for i in fase})
        self.assertEqual(self.andamento(refs, 1), "0 de 7 feitos")
        refs["caixas"]["dev_1_ambiente"].toggle()
        refs["escolher_cargo"]("Suporte técnico (N1/N2)")
        self.assertTrue(refs["caixas"][SUPORTE_1].get())
        self.assertFalse(refs["escolher_cargo"]("Cargo que não existe"))
        self.assertEqual(plano90.cargo_atual().id, "suporte")
        self.assertEqual(self.abrir()["menu_cargo"].get(), "Suporte técnico (N1/N2)")

    def test_acrescentar_ate_tres_itens_seus_tirar_e_erros_no_lugar_certo(self):
        refs = self.abrir()
        coluna = refs["colunas"][1]
        self.escrever(coluna["entrada"], "  estudar o sistema de chamados ")
        self.assertEqual(refs["acrescentar"](1).id, "suporte_1_p1")
        self.assertEqual(coluna["entrada"].get(), "")
        self.assertEqual(refs["etiquetas"]["suporte_1_p1"].cget("text"), "estudar o sistema de chamados  (seu)")
        self.assertIn("suporte_1_p1", refs["botoes_tirar"])
        self.assertNotIn(SUPORTE_1, refs["botoes_tirar"])  # Só os seus têm o ✕
        self.assertEqual(self.andamento(refs, 1), "0 de 8 feitos")
        self.assertEqual(refs["colunas"][2]["entrada"].cget("state"), "normal")
        self.escrever(coluna["entrada"], "x" * 141)  # Erro de digitação: a explicação aparece na própria coluna e o texto fica para corrigir
        self.assertIsNone(refs["acrescentar"](1))
        self.assertTrue(coluna["dica"].cget("text").startswith("✘ O item tem 141 letras e o máximo é 140"))
        self.assertEqual(coluna["entrada"].get(), "x" * 141)
        self.escrever(coluna["entrada"], "")
        self.assertIsNone(refs["acrescentar"](1))
        self.assertIn("Escreva o item", coluna["dica"].cget("text"))
        for texto in ("segundo", "terceiro"):
            self.escrever(coluna["entrada"], texto)
            refs["acrescentar"](1)
        self.assertEqual((coluna["entrada"].cget("state"), coluna["botao"].cget("state")), ("disabled", "disabled"))  # Cheio: 3 de 3
        self.assertIn("Você já tem 3 itens seus aqui", coluna["dica"].cget("text"))
        self.assertEqual(refs["colunas"][2]["botao"].cget("state"), "normal")
        refs["botoes_tirar"]["suporte_1_p2"].invoke()
        self.assertEqual((coluna["entrada"].cget("state"), coluna["botao"].cget("state")), ("normal", "normal"))
        self.assertNotIn("suporte_1_p2", refs["caixas"])
        self.assertEqual([l.texto for l in plano90.plano()[0] if l.proprio], ["estudar o sistema de chamados", "terceiro"])
        self.assertIsNone(refs["tirar"]("suporte_1_p2"))  # Já tirado: nada acontece
        self.assertTrue(coluna["entrada"]._entry.bind("<Return>"))  # Enter acrescenta

    def test_data_de_inicio_mostra_a_fase_de_hoje_e_quanto_falta_em_cada_uma(self):
        refs = self.abrir()
        self.escrever(refs["campo_inicio"], "29/12/2026")
        refs["botao_data"].invoke()
        self.assertEqual(refs["situacao"].cget("text"), "Hoje é o dia 12 de 90: você está na fase 1 (aprender e observar); faltam 18 dias para o fim (até 27/01/2027).")
        self.assertEqual(self.andamento(refs, 1), "0 de 7 feitos · faltam 18 dias para o fim (até 27/01/2027)")
        self.assertEqual(self.andamento(refs, 2), "0 de 7 feitos · começa em 28/01/2027; faltam 48 dias para o fim")
        self.assertEqual(self.andamento(refs, 3), "0 de 7 feitos · começa em 27/02/2027; faltam 78 dias para o fim")
        self.assertEqual([refs["colunas"][n]["cartao"].cget("border_width") for n in (1, 2, 3)], [2, 1, 1])  # A fase de hoje fica destacada
        self.assertEqual(refs["status"].cget("text"), "✔ Data guardada.")
        self.assertEqual(plano90.inicio(), INICIO)
        refs["caixas"][SUPORTE_1].toggle()
        self.assertTrue(self.andamento(refs, 1).startswith("1 de 7 feitos · faltam 18 dias"))
        self.assertEqual(self.abrir()["campo_inicio"].get(), "29/12/2026")  # Reabrir mostra a data guardada

    def test_data_com_erro_explica_no_alto_sem_apagar_a_data_antiga_e_vazio_tira(self):
        refs = self.abrir()
        self.escrever(refs["campo_inicio"], "29/12/2026")
        refs["salvar_data"]()
        for texto, trecho in (("31/02/2026", "✘ O dia 31/02/2026 não existe no calendário"), ("abc", "✘ Não entendi a data “abc”"), ("29/12/2062", "✘ 29/12/2062 está a mais de 1 ano")):
            self.escrever(refs["campo_inicio"], texto)
            self.assertIsNone(refs["salvar_data"]())
            self.assertTrue(refs["situacao"].cget("text").startswith(trecho), texto)
            self.assertEqual(plano90.inicio(), INICIO)
        self.escrever(refs["campo_inicio"], "")
        self.assertIsNone(refs["salvar_data"]())
        self.assertIsNone(plano90.inicio())
        self.assertTrue(refs["situacao"].cget("text").startswith("Sem data de início"))
        self.assertEqual(refs["status"].cget("text"), "Data tirada: o plano continua valendo, sem a conta dos dias.")
        self.assertEqual(self.andamento(refs, 1), "0 de 7 feitos")

    def test_copiar_leva_o_texto_certo_mostra_na_caixa_e_nao_toca_na_area_de_transferencia_de_verdade(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        plano90.acrescentar(1, "estudar o sistema de chamados")
        refs["botao_entrevista"].invoke()
        entrevista = plano90.texto_entrevista()
        anexar.assert_called_once_with(entrevista)
        limpar.assert_called_once_with()
        self.assertEqual(self.previa(refs).strip(), entrevista.strip())
        self.assertIn("estudar o sistema de chamados", self.previa(refs))
        self.assertEqual(refs["status"].cget("text"), f"✔ Resposta copiada: uns {plano90.segundos_de_fala(entrevista)} segundos falando. Faltam 3 trechos [preencha] com o que só a empresa sabe.")
        refs["caixas"][SUPORTE_1].toggle()
        anexar.reset_mock()
        refs["botao_lista"].invoke()
        lista = plano90.texto_lista()
        anexar.assert_called_once_with(lista)
        self.assertIn("- [x] mapear os sistemas e quem é o dono de cada um", self.previa(refs))
        self.assertIn("- [ ] estudar o sistema de chamados", self.previa(refs))
        self.assertTrue(refs["status"].cget("text").startswith("✔ Plano em lista copiado"))
        anexar.reset_mock()
        refs["botao_perguntas"].invoke()
        anexar.assert_called_once_with(plano90.texto_perguntas())
        self.assertEqual(refs["status"].cget("text"), "✔ 6 perguntas copiadas. Leve para a primeira semana.")
        self.assertEqual(self.previa(refs), plano90.texto_perguntas())

    def test_banco_travado_nao_deixa_marca_falsa_e_nao_copia_nada(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        with mock.patch.object(plano90, "marcar", side_effect=RuntimeError("banco travado")):
            refs["caixas"][SUPORTE_1].toggle()
        self.assertEqual(refs["caixas"][SUPORTE_1].get(), 0)  # A caixinha volta ao que está guardado
        self.assertTrue(refs["status"].cget("text").startswith("Não consegui guardar a marca"))
        with mock.patch.object(plano90, "texto_entrevista", side_effect=RuntimeError("banco travado")):
            self.assertIsNone(refs["copiar_entrevista"]())
        self.assertTrue(refs["status"].cget("text").startswith("Não consegui montar o texto"))
        anexar.assert_not_called()
        with mock.patch.object(plano90, "escolher_cargo", side_effect=RuntimeError("banco travado")):
            self.assertFalse(refs["escolher_cargo"]("Dados e BI"))
        self.assertEqual(refs["menu_cargo"].get(), "Suporte técnico (N1/N2)")

    def test_o_conteudo_fixo_cabe_na_altura_e_as_colunas_na_largura_da_janela(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada parte pede: as colunas rolam, mas o resto não pode comer a janela de 700 (nem a de 542
        de quem usa a escala de 125% do Windows num notebook de 768)."""
        refs = self.abrir()
        for n in (1, 2, 3):
            for texto in (f"item seu {n}a", f"item seu {n}b", f"item seu {n}c"):
                self.escrever(refs["colunas"][n]["entrada"], texto)
                refs["acrescentar"](n)
        self.escrever(refs["campo_inicio"], "29/12/2026")
        refs["salvar_data"]()
        self.copiando()
        refs["copiar_entrevista"]()  # A caixa com o texto montado também ocupa lugar na janela
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        fixo = sum(w.winfo_reqheight() for w in refs["dialogo"].grid_slaves() if int(w.grid_info()["row"]) != 2) / escala
        self.assertLessEqual(fixo, 330, fixo)  # Sobra o resto da janela de 700 para as colunas (que têm rolagem)
        cartoes = [refs["colunas"][n]["cartao"] for n in (1, 2, 3)]
        self.assertLessEqual(sum(c.winfo_reqwidth() for c in cartoes) / escala, 900)
        self.assertLessEqual(max(c.winfo_reqheight() for c in cartoes) / escala, 420)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")


def _botoes(tela):
    """Tudo que dá para tocar na tela: (rótulo, ação, dados) de botões, opções e caixinhas."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] in ("botao", "marca"):
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


class TestCelular(Base):
    def agir(self, acao, dados=None, campos=None):
        """O que a página faz: manda a ação, e a tela que volta passa pela mesma conferência da rota."""
        return celular.validar(celular_plano.agir(acao, dados or {}, campos or {}))

    def tocar(self, tela, parte, **extra):
        rotulo, acao, dados = next(b for b in _botoes(tela) if parte in b[0])
        return self.agir(acao, {**dados, **extra})

    def setUp(self):
        super().setUp()
        hoje = mock.patch.object(plano90, "dia_de_hoje", return_value=date(2027, 1, 9))
        self.addCleanup(hoje.stop)
        hoje.start()

    def test_a_tela_inicial_tem_cargos_data_fases_e_os_botoes_de_copiar(self):
        tela = celular.validar(celular_plano.abrir())
        self.assertEqual(tela["titulo"], "🌱 Primeiros 90 dias no emprego")
        cargos = next(b for b in tela["blocos"] if b["t"] == "opcoes")["itens"]
        self.assertEqual([i["dados"]["c"] for i in cargos], [c.id for c in plano90.CARGOS])
        self.assertEqual([i["rotulo"].startswith("✔ ") for i in cargos], [True, False, False, False, False])
        campo = next(b for b in tela["blocos"] if b["t"] == "campo")
        self.assertEqual((campo["nome"], campo["valor"]), ("inicio", ""))
        self.assertIn("Sem data de início", _texto(tela))
        copias = {b["rotulo"]: b["texto"] for b in tela["blocos"] if b["t"] == "copiar"}
        self.assertEqual(copias, {"🎤 Copiar como resposta de entrevista": plano90.texto_entrevista(), "📋 Copiar o plano em lista": plano90.texto_lista()})
        self.assertEqual([i["dados"]["f"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"] if i["acao"] == "fase"], [1, 2, 3])
        self.assertFalse(tela["manter"])
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_escolher_cargo_e_cargo_que_nao_existe(self):
        tela = self.tocar(celular_plano.abrir(), "Desenvolvimento")
        self.assertEqual(plano90.cargo_atual().id, "dev")
        self.assertIn("✔ Desenvolvimento", [b[0] for b in _botoes(tela)])
        self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "copiar")["texto"], plano90.texto_entrevista("dev"))
        for ruim in ({"c": "nao_existe"}, {"c": 5}, {"c": None}, {}):
            with self.assertRaises(ValueError, msg=str(ruim)):
                self.agir("cargo", ruim)
        self.assertEqual(plano90.cargo_atual().id, "dev")

    def test_data_guardada_mostra_a_fase_e_erro_volta_na_mesma_tela_com_o_que_foi_digitado(self):
        tela = self.agir("data", campos={"inicio": "29/12/2026"})
        self.assertEqual(plano90.inicio(), INICIO)
        self.assertTrue(tela["blocos"][0]["ok"] and tela["blocos"][0]["texto"] == "✔ Data guardada.")
        self.assertIn("Hoje é o dia 12 de 90: você está na fase 1", _texto(tela))
        self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "campo")["valor"], "29/12/2026")
        self.assertTrue(any(i.startswith("▶ Dias 1 a 30") for i, _, _ in _botoes(tela)))
        self.assertTrue(tela["manter"])
        erro = self.agir("data", campos={"inicio": "31/02/2026"})
        self.assertFalse(erro["blocos"][0]["ok"])
        self.assertIn("não existe no calendário", erro["blocos"][0]["texto"])
        self.assertEqual(next(b for b in erro["blocos"] if b["t"] == "campo")["valor"], "31/02/2026")
        self.assertEqual(plano90.inicio(), INICIO)  # A data antiga continua
        vazio = self.agir("data", campos={"inicio": ""})
        self.assertIsNone(plano90.inicio())
        self.assertIn("Data tirada", vazio["blocos"][0]["texto"])

    def test_cada_fase_tem_as_caixinhas_o_andamento_e_a_navegacao_certa(self):
        self.agir("data", campos={"inicio": "29/12/2026"})
        for numero, vizinhas in ((1, ["Dias 31 a 60 →"]), (2, ["← Dias 1 a 30", "Dias 61 a 90 →"]), (3, ["← Dias 31 a 60"])):
            tela = self.agir("fase", {"f": numero})
            self.assertEqual(sum(b["t"] == "marca" for b in tela["blocos"]), 7)
            self.assertFalse(tela["manter"])
            self.assertEqual(tela["blocos"][0]["acao"], "abrir")  # ← Plano
            self.assertEqual([i["rotulo"] for i in tela["blocos"][-1]["itens"]], vizinhas)
            self.assertTrue(tela["blocos"][-1]["em_linha"])
            self.assertTrue(any(b["t"] == "campo" and b["nome"] == "novo" for b in tela["blocos"]))
        self.assertIn("0 de 7 feitos. Esta fase: faltam 18 dias para o fim (até 27/01/2027).", _texto(self.agir("fase", {"f": 1})))
        self.assertIn("Esta fase: começa em 28/01/2027; faltam 48 dias para o fim.", _texto(self.agir("fase", {"f": 2})))
        for ruim in (0, 4, True, "1", None, 1.0, -1):
            with self.assertRaises(ValueError, msg=str(ruim)):
                self.agir("fase", {"f": ruim})

    def test_marcar_grava_desmarca_e_mantem_a_posicao_da_tela(self):
        tela = self.agir("marcar", {"id": SUPORTE_1, "marcada": True})
        self.assertTrue(plano90.item(SUPORTE_1).feito)
        self.assertTrue(tela["manter"])
        self.assertTrue(next(b for b in tela["blocos"] if b["t"] == "marca" and b["dados"]["id"] == SUPORTE_1)["marcado"])
        self.assertIn("1 de 7 feitos", _texto(tela))
        self.agir("marcar", {"id": SUPORTE_1, "marcada": False})
        self.assertFalse(plano90.item(SUPORTE_1).feito)
        for nao_e_verdadeiro in ("true", 1, None, "sim"):  # Só o verdadeiro de verdade marca
            self.agir("marcar", {"id": SUPORTE_1, "marcada": nao_e_verdadeiro})
            self.assertFalse(plano90.item(SUPORTE_1).feito, repr(nao_e_verdadeiro))
        antes = chaves_do_banco()
        for ruim in ({"id": "nao_existe", "marcada": True}, {"marcada": True}, {"id": 7}, {"id": "suporte_1_p1", "marcada": True}):
            with self.assertRaises(ValueError, msg=str(ruim)):
                self.agir("marcar", ruim)
        self.assertEqual(chaves_do_banco(), antes)

    def test_acrescentar_item_seu_tirar_limite_e_erros_com_o_texto_digitado(self):
        tela = self.agir("novo", {"f": 1}, {"novo": "estudar o sistema de chamados"})
        marca = next(b for b in tela["blocos"] if b["t"] == "marca" and b["dados"]["id"] == "suporte_1_p1")
        self.assertEqual(marca["rotulo"], "estudar o sistema de chamados  (seu)")
        self.assertTrue(tela["manter"])
        self.assertIn(("✕ Tirar o item acima", "tirar", {"id": "suporte_1_p1"}), _botoes(tela))
        self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "campo")["valor"], "")
        erro = self.agir("novo", {"f": 1}, {"novo": "x" * 141})
        self.assertFalse(erro["blocos"][0]["ok"])
        self.assertIn("O item tem 141 letras", erro["blocos"][0]["texto"])
        self.assertEqual(next(b for b in erro["blocos"] if b["t"] == "campo")["valor"], "x" * 141)
        self.assertEqual(len(self.textos(1)), 8)
        for texto in ("segundo", "terceiro"):
            tela = self.agir("novo", {"f": 1}, {"novo": texto})
        self.assertFalse(any(b["t"] == "campo" for b in tela["blocos"]))  # Cheio: sem campo para escrever
        self.assertIn("Você já tem 3 itens seus nesta fase", _texto(tela))
        cheio = self.agir("novo", {"f": 1}, {"novo": "quarto"})
        self.assertFalse(cheio["blocos"][0]["ok"])
        self.assertIn("Você já tem 3 itens seus na fase 1", cheio["blocos"][0]["texto"])
        tela = self.agir("tirar", {"id": "suporte_1_p2"})
        self.assertTrue(tela["manter"] and any(b["t"] == "campo" for b in tela["blocos"]))
        self.assertEqual([l.texto for l in plano90.plano()[0] if l.proprio], ["estudar o sistema de chamados", "terceiro"])
        for ruim in ({"id": SUPORTE_1}, {"id": "suporte_1_p2"}, {"id": None}, {}):
            with self.assertRaises(ValueError, msg=str(ruim)):
                self.agir("tirar", ruim)
        with self.assertRaises(ValueError):
            self.agir("novo", {"f": 9}, {"novo": "x"})
        with self.assertRaises(ValueError):
            self.agir("novo", {}, {"novo": "x"})

    def test_item_seu_de_140_letras_aparece_inteiro_porque_a_caixinha_corta_em_120(self):
        grande = "estudar " + "bastante " * 14  # 8 + 126 = 134
        grande = grande.strip()
        tela = self.agir("novo", {"f": 2}, {"novo": grande})
        marca = next(b for b in tela["blocos"] if b["t"] == "marca" and b["dados"]["id"] == "suporte_2_p1")
        self.assertLessEqual(len(marca["rotulo"]), 120)
        self.assertTrue(marca["rotulo"].endswith("…  (seu)"))
        self.assertIn(grande, [b["texto"] for b in tela["blocos"] if b["t"] == "texto"])

    def test_perguntas_para_o_gestor_com_copiar(self):
        tela = self.tocar(celular_plano.abrir(), "Perguntas para o gestor")
        self.assertEqual([b["texto"] for b in tela["blocos"] if b["t"] == "texto"], [f"{n}. {p}" for n, p in enumerate(plano90.PERGUNTAS_AO_GESTOR, 1)])
        self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "copiar")["texto"], plano90.texto_perguntas())
        self.assertEqual(tela["blocos"][0]["acao"], "abrir")

    def test_acao_que_nao_existe_volta_para_a_tela_inicial_e_nada_grava_no_celular(self):
        antes = chaves_do_banco()
        self.assertEqual(self.agir("outra_coisa"), celular.validar(celular_plano.abrir()))
        self.assertEqual(chaves_do_banco(), antes)

    def test_nenhuma_tela_passa_de_80_blocos_nem_com_tudo_cheio(self):
        for cargo in plano90.CARGOS:
            plano90.escolher_cargo(cargo.id)
            for fase in (1, 2, 3):
                for n in (1, 2, 3):
                    plano90.acrescentar(fase, f"{n}" + GRANDE[1:])  # 140 letras: a caixinha corta e o texto inteiro vem num bloco à parte
            self.assertLessEqual(len(celular.validar(celular_plano.abrir())["blocos"]), celular.MAX_BLOCOS)
            for fase in (1, 2, 3):
                tela = self.agir("fase", {"f": fase})
                self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS, (cargo.id, fase))
                self.assertEqual(sum(b["t"] == "marca" for b in tela["blocos"]), 10)

    def textos(self, fase):
        return [l.texto for l in plano90.plano()[fase - 1]]


if __name__ == "__main__":
    unittest.main()
