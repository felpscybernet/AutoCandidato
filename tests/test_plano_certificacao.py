"""Planejador de certificação: o catálogo (8 itens, sem preço, código de exame nem endereço de site), a data e as horas digitadas, o plano semana a
semana com datas fixas, o encaixe das horas, o progresso e o ritmo no banco do app, o modelo de currículo antes e depois do "passei", a janela escondida
e a função no celular. Nada real: pasta temporária, janela escondida (nenhuma janela aparece na tela), sem internet e sem IA."""
import ast
import inspect
import os
import re
import sqlite3
import tkinter
import unittest
from datetime import date, timedelta
from math import ceil
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_certificacao as celular_cert
import modules.celular_telas as celular
import modules.plano_certificacao as pc
import modules.plano_certificacao_gui as pc_gui
import modules.ui_tema as tema

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
HOJE = date(2027, 1, 4)  # Uma segunda-feira: as datas das semanas dos testes não dependem do dia em que eles rodam
PROVA = date(2027, 3, 1)  # 56 dias depois: 8 semanas, a última termina no dia da prova
NOMES = ("CompTIA A+", "CompTIA Network+", "CompTIA Security+", "LPI Linux Essentials", "ITIL 4 Foundation", "Microsoft Azure Fundamentals (AZ-900)",
         "AWS Certified Cloud Practitioner", "Certificado Profissional de Suporte de TI do Google")
PRECO = re.compile(r"(?i)R\$|US\$|\$|€|£|\bUSD\b|\bBRL\b|\b(?:reais|dólares|dolares|euros)\b")
CODIGO_DE_EXAME = re.compile(r"\b[A-Z]{1,4}[- ]?\d{2,4}(?:-\d{3,4})?\b")
SITE = re.compile(r"(?i)https?:|www\.|\b[\w-]+\.(?:com|org|net|br|io|edu|gov|dev|app|ai)\b")


def textos_do_catalogo(cert, com_nome=True):
    return [*([cert.nome] if com_nome else []), cert.para_quem, cert.ordem, cert.gratis, cert.curriculo, *(t.titulo for t in cert.topicos)]


def plano_a_plus(horas=10, **extra):
    return pc.montar_plano("a_plus", extra.pop("prova", PROVA), horas, extra.pop("hoje", HOJE), **extra)


class TestCatalogo(unittest.TestCase):
    def test_os_oito_itens_do_pedido_e_so_o_curso_nao_tem_prova(self):
        self.assertEqual(tuple(c.nome for c in pc.CATALOGO), NOMES)
        self.assertEqual(len({c.id for c in pc.CATALOGO}), 8)
        self.assertEqual([c.tem_prova for c in pc.CATALOGO], [True] * 7 + [False])

    def test_cada_item_tem_todos_os_campos_e_de_6_a_10_topicos(self):
        for c in pc.CATALOGO:
            with self.subTest(item=c.id):
                self.assertRegex(c.id, r"^[a-z0-9_]+$")
                for texto in (c.para_quem, c.ordem, c.gratis):
                    self.assertGreater(len(texto), 60)
                self.assertTrue(c.curriculo.strip())
                self.assertTrue(6 <= len(c.topicos) <= 10, len(c.topicos))
                ids = [t.id for t in c.topicos]
                self.assertEqual(len(set(ids)), len(ids))  # Duas caixinhas com o mesmo id gravariam na mesma chave
                self.assertEqual(len({t.titulo for t in c.topicos}), len(ids))
                for t in c.topicos:
                    self.assertRegex(t.id, r"^[a-z0-9_]+$")
                    self.assertNotIn(t.id, pc.PARTES_RESERVADAS)  # prova, horas, inicio e passei são chaves do app, não tópicos
                    self.assertTrue(10 < len(t.titulo) <= 70, t.titulo)
                minimo, maximo = c.horas
                self.assertTrue(isinstance(minimo, int) and isinstance(maximo, int) and 0 < minimo < maximo <= 400)

    def test_nada_de_preco_de_codigo_de_exame_nem_de_endereco_de_site(self):
        for c in pc.CATALOGO:
            for texto in textos_do_catalogo(c, com_nome=False):
                with self.subTest(item=c.id, texto=texto[:30]):
                    self.assertIsNone(PRECO.search(texto), "preço")
                    self.assertIsNone(CODIGO_DE_EXAME.search(texto), "código de exame")
                    self.assertIsNone(SITE.search(texto), "endereço de site")
                    self.assertNotIn("@", texto)
            # O nome é o do pedido: só o do Azure traz o código, porque é assim que todo mundo procura essa prova
            codigos = CODIGO_DE_EXAME.findall(c.nome)
            self.assertEqual(codigos, ["AZ-900"] if c.id == "az900" else [], c.nome)
        for texto in (pc.AVISO_DA_PROVA, pc.AVISO_DO_CURSO, pc.DICA_CURRICULO):
            self.assertIsNone(PRECO.search(texto) or CODIGO_DE_EXAME.search(texto) or SITE.search(texto))

    def test_o_que_vai_para_o_curriculo_nao_afirma_nada(self):
        for c in pc.CATALOGO:
            self.assertIsNone(re.search(r"(?i)obtid|concluíd|aprovad|passei|certificad[ao] em", c.curriculo), c.curriculo)

    def test_o_aviso_manda_conferir_a_versao_atual_no_site_oficial(self):
        self.assertIn("guia de objetivos da versão atual do exame no site oficial antes de pagar a prova", pc.AVISO_DA_PROVA)
        self.assertIn("site oficial do curso", pc.AVISO_DO_CURSO)
        for c in pc.CATALOGO:
            self.assertIs(pc.aviso_de(c), pc.AVISO_DA_PROVA if c.tem_prova else pc.AVISO_DO_CURSO)

    def test_certificacao_que_nao_existe(self):
        self.assertIs(pc.certificacao("a_plus"), pc.CATALOGO[0])
        for ruim in ("", "A_PLUS", "nao_existe", None, 5, ["a_plus"], {"a_plus"}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                pc.certificacao(ruim)


class TestEntradas(unittest.TestCase):
    def test_a_data_com_barra_traco_ou_ponto_e_com_um_digito(self):
        for texto in ("15/03/2027", "15-03-2027", "15.03.2027", " 15/03/2027 ", "15/3/2027"):
            self.assertEqual(pc.ler_data(texto, HOJE), date(2027, 3, 15), texto)
        self.assertEqual(pc.ler_data("5/1/2027", HOJE), date(2027, 1, 5))

    def test_data_com_formato_ou_dia_que_nao_existe(self):
        for ruim in ("", "   ", None, "abc", "31/02/2027", "29/02/2027", "15/13/2027", "00/03/2027", "15/00/2027", "2027-03-15", "15/03/27",
                     "15/03/2027 10:00", "15 de março de 2027", "15//2027", 20270315):
            with self.assertRaises(pc.ErroPlano, msg=repr(ruim)) as contexto:
                pc.ler_data(ruim, HOJE)
            self.assertIn("dia/mês/ano", str(contexto.exception))

    def test_prova_amanha_vale_hoje_e_ontem_nao(self):
        self.assertEqual(pc.ler_data("05/01/2027", HOJE), date(2027, 1, 5))
        for ruim in ("04/01/2027", "03/01/2027", "01/01/2020"):
            with self.assertRaisesRegex(pc.ErroPlano, "depois de hoje"):
                pc.ler_data(ruim, HOJE)

    def test_no_maximo_dois_anos_contados_no_calendario(self):
        self.assertEqual(pc.ler_data("04/01/2029", HOJE), date(2029, 1, 4))  # Exatamente 2 anos (2028 é bissexto: são 731 dias)
        with self.assertRaisesRegex(pc.ErroPlano, "longe demais.*04/01/2029"):
            pc.ler_data("05/01/2029", HOJE)

    def test_hoje_29_de_fevereiro_o_limite_e_28_de_fevereiro_dois_anos_depois(self):
        bissexto = date(2028, 2, 29)
        self.assertEqual(pc.ler_data("28/02/2030", bissexto), date(2030, 2, 28))
        with self.assertRaises(pc.ErroPlano):
            pc.ler_data("01/03/2030", bissexto)

    def test_horas_de_1_a_40_inteiras(self):
        for texto, horas in (("1", 1), ("40", 40), ("10", 10), (" 12 h ", 12), ("8 horas", 8), ("8H", 8), ("1 hora", 1), ("007", 7)):
            self.assertEqual(pc.ler_horas(texto), horas, texto)

    def test_horas_fora_do_limite_ou_que_nao_sao_um_numero_inteiro(self):
        for ruim in ("0", "41", "100", "-3", "abc", "", "  ", None, "10,5", "1.5", "4 0", "10 dias", "1000", "0041"):
            with self.assertRaises(pc.ErroPlano, msg=repr(ruim)) as contexto:
                pc.ler_horas(ruim)
            self.assertIn("de 1 a 40", str(contexto.exception))


class TestPlano(unittest.TestCase):
    def test_plano_de_8_semanas_com_datas_fixas(self):
        p = plano_a_plus()
        self.assertEqual((p.dias, p.semanas, p.semana_atual, p.horas_por_semana, p.prova, p.inicio), (56, 8, 1, 10, PROVA, HOJE))
        self.assertEqual([(s.numero, s.inicio, s.fim, s.tipo) for s in p.semanas_do_plano][:2],
                         [(1, date(2027, 1, 4), date(2027, 1, 10), "estudo"), (2, date(2027, 1, 11), date(2027, 1, 17), "estudo")])
        self.assertEqual([s.tipo for s in p.semanas_do_plano], ["estudo"] * 6 + ["revisao"] * 2)  # As 2 últimas são de revisão e simulados
        self.assertEqual([s.topicos for s in p.semanas_do_plano],
                         [("hardware", "moveis"), ("rede_basica",), ("impressoras", "virtualizacao"), ("sistemas",), ("seguranca", "problemas"),
                          ("procedimentos",), (), ()])
        self.assertEqual(p.semanas_do_plano[2].texto,
                         "Semana 3 (18/01 a 24/01): estudar «Impressoras e outros periféricos» e «Virtualização e nuvem (conceitos)».")
        self.assertEqual(p.semanas_do_plano[5].texto, "Semana 6 (08/02 a 14/02): estudar «Atendimento, documentação e conduta profissional».")
        self.assertEqual(p.semanas_do_plano[6].texto,
                         "Semana 7 (15/02 a 21/02): revisar os tópicos em que você mais erra e fazer simulados completos.")
        ultima = p.semanas_do_plano[7]
        self.assertEqual((ultima.inicio, ultima.fim), (date(2027, 2, 22), PROVA))  # A última semana termina no dia da prova
        self.assertTrue(ultima.texto.startswith("Semana 8 (22/02 a 01/03): fazer os últimos simulados e uma revisão leve;"))
        self.assertTrue(ultima.texto.endswith("A prova é em 01/03/2027."))

    def test_tres_ou_mais_topicos_na_mesma_semana_usam_virgula_e_e(self):
        p = pc.montar_plano("lpi_linux_essentials", date(2027, 1, 20), 5, HOJE)  # 16 dias: 3 semanas, 2 de estudo e 1 de revisão para 6 tópicos
        self.assertEqual([len(s.topicos) for s in p.semanas_do_plano], [3, 3, 0])
        self.assertRegex(p.semanas_do_plano[0].corpo, r"^estudar «[^»]+», «[^»]+» e «[^»]+»$")

    def test_semana_que_muda_de_um_plano_para_outro_mas_a_ordem_do_catalogo_nunca(self):
        for c in pc.CATALOGO:
            for dias in (1, 2, 6, 7, 8, 14, 15, 21, 22, 28, 29, 56, 100, 400, 731):
                with self.subTest(cert=c.id, dias=dias):
                    prova = HOJE + timedelta(days=dias)
                    p = pc.montar_plano(c.id, prova, 10, HOJE)
                    semanas = p.semanas_do_plano
                    self.assertEqual((p.semanas, len(semanas)), (max(1, ceil(dias / 7)),) * 2)
                    self.assertEqual([i for s in semanas for i in s.topicos], [t.id for t in c.topicos])  # Cada tópico entra uma vez, na ordem
                    revisao = [s for s in semanas if s.tipo == "revisao"]
                    self.assertEqual(len(revisao), 0 if p.semanas == 1 else 1 if p.semanas <= 3 else 2)
                    self.assertEqual([s.tipo for s in semanas], ["estudo"] * (p.semanas - len(revisao)) + ["revisao"] * len(revisao))
                    self.assertTrue(all(not s.topicos for s in revisao))
                    for k, s in enumerate(semanas):
                        self.assertEqual((s.numero, s.inicio), (k + 1, HOJE + timedelta(days=7 * k)))
                        self.assertEqual(s.fim, prova if k == p.semanas - 1 else s.inicio + timedelta(days=6))
                    estudo = p.semanas - len(revisao)
                    for k, s in enumerate(semanas):
                        for i in s.topicos:  # O prazo de cada tópico não vem antes de ele entrar nem depois da última semana de estudo
                            self.assertTrue(k + 1 <= p.prazos[i] <= estudo, (i, p.prazos[i]))
                    self.assertEqual(sorted(p.prazos), sorted(t.id for t in c.topicos))

    def test_com_mais_semanas_do_que_topicos_as_semanas_sem_tema_novo_continuam_o_ultimo(self):
        p = pc.montar_plano("lpi_linux_essentials", HOJE + timedelta(days=70), 5, HOJE)  # 10 semanas: 8 de estudo para 6 tópicos
        self.assertEqual([len(s.topicos) for s in p.semanas_do_plano][:8], [1, 1, 1, 0, 1, 1, 1, 0])
        self.assertEqual(p.semanas_do_plano[3].corpo, "continuar «Criar, copiar, mover e apagar arquivos»: reler as anotações e fazer exercícios")
        self.assertEqual(p.semanas_do_plano[7].corpo[:12], "continuar «U")  # A última semana de estudo continua o último tópico
        self.assertEqual(p.prazos["comunidade"], 1)
        self.assertEqual(p.prazos["arquivos"], 4)  # Ele só vence no fim da semana em que ainda é o assunto, não na semana em que entrou
        self.assertEqual(p.prazos["permissoes"], 8)  # E o último, no fim da última semana de estudo

    def test_prova_amanha_e_uma_semana_so_com_tudo_e_sem_revisao(self):
        p = pc.montar_plano("a_plus", HOJE + timedelta(days=1), 10, HOJE)
        self.assertEqual((p.dias, p.semanas, p.horas_disponiveis, p.situacao), (1, 1, 1, pc.NAO_CABE))
        (semana,) = p.semanas_do_plano
        self.assertEqual((semana.inicio, semana.fim, semana.tipo), (HOJE, date(2027, 1, 5), "estudo"))
        self.assertEqual(len(semana.topicos), 9)
        self.assertTrue(semana.texto.endswith("A prova é em 05/01/2027."))
        self.assertIn("adiar a prova para", p.aviso)  # Em 1 dia não há como estudar mais por semana: só adiar
        self.assertNotIn("por semana ou", p.aviso)
        self.assertEqual(pc.texto_da_semana(p).count("\n"), 0)  # Não existe semana que vem

    def test_prova_em_dois_anos_gera_105_semanas_e_o_texto_para_copiar_cabe_no_celular(self):
        prova = pc.ler_data("04/01/2029", HOJE)
        for c in pc.CATALOGO:
            with self.subTest(cert=c.id):
                p = pc.montar_plano(c.id, prova, 5, HOJE)
                self.assertEqual((p.dias, p.semanas), (731, 105))
                self.assertEqual(p.situacao, pc.FOLGA)
                self.assertEqual(sum(s.tipo == "estudo" for s in p.semanas_do_plano), 103)
                self.assertLess(len(pc.texto_do_plano(p)), celular.MAX_COPIA)
                self.assertEqual(len(pc.linhas_do_plano(p)), 105)

    def test_encaixe_nas_tres_faixas_e_nas_bordas(self):
        # Linux Essentials: de 40 a 80 h. Em 70 dias (10 semanas) a hora por semana vale 10 h
        casos = ((70, 8, pc.FOLGA, 80), (70, 7, pc.APERTADO, 70), (70, 4, pc.APERTADO, 40), (69, 4, pc.NAO_CABE, 39), (70, 3, pc.NAO_CABE, 30),
                 (70, 12, pc.FOLGA, 120))
        for dias, horas, situacao, disponiveis in casos:
            with self.subTest(dias=dias, horas=horas):
                p = pc.montar_plano("lpi_linux_essentials", HOJE + timedelta(days=dias), horas, HOJE)
                self.assertEqual((p.situacao, p.horas_disponiveis, p.horas_min, p.horas_max), (situacao, disponiveis, 40, 80))
        self.assertTrue(pc.montar_plano("lpi_linux_essentials", HOJE + timedelta(days=70), 8, HOJE).aviso.startswith("Cabe com folga: são 80 h"))
        self.assertTrue(pc.montar_plano("lpi_linux_essentials", HOJE + timedelta(days=70), 7, HOJE).aviso.startswith("Cabe, mas apertado: são 70 h"))

    def test_o_curso_fala_em_prazo_e_nao_em_prova_nem_simulado(self):
        p = pc.montar_plano("google_suporte", HOJE + timedelta(days=84), 10, HOJE)  # 12 semanas
        todo = "\n".join([p.aviso, pc.texto_do_plano(p), pc.texto_da_semana(p)])
        self.assertIn("até o prazo", p.aviso)
        self.assertIn("O prazo que você escolheu é 29/03/2027.", todo)
        self.assertIn("prazo em 29/03/2027", pc.texto_do_plano(p).split("\n")[0])
        self.assertNotRegex(todo, r"(?i)simulado|prova")
        self.assertIn(pc.AVISO_DO_CURSO, todo)

    def test_aviso_gentil_com_o_que_fazer_quando_nao_cabe(self):
        p = pc.montar_plano("a_plus", PROVA, 10, HOJE)  # 80 h para 120 a 200
        self.assertEqual(p.situacao, pc.NAO_CABE)
        self.assertIn("Se você já tem alguma base, ainda pode dar certo", p.aviso)
        self.assertIn("Adiar não é desistir", p.aviso)
        self.assertNotRegex(p.aviso, r"(?i)desista|impossível|não vai conseguir|fracasso")
        self.assertIn("estudar 25 h por semana", p.aviso)
        self.assertIn("adiar a prova para 24/05/2027, mantendo 10 h por semana", p.aviso)
        self.assertEqual(p.sugestao_data, date(2027, 5, 24))

    def test_as_sugestoes_de_fato_resolvem_o_problema(self):
        for c in pc.CATALOGO:
            for dias, horas in ((20, 3), (35, 6), (60, 10), (100, 2)):
                p = pc.montar_plano(c.id, HOJE + timedelta(days=dias), horas, HOJE)
                if p.situacao != pc.NAO_CABE:
                    continue
                with self.subTest(cert=c.id, dias=dias, horas=horas):
                    if p.sugestao_data:  # Adiar mantendo as horas por semana chega à folga
                        self.assertGreater(p.sugestao_data, p.prova)
                        self.assertLessEqual(p.sugestao_data, pc._mais_anos(HOJE, 2))
                        self.assertEqual(pc.montar_plano(c.id, p.sugestao_data, horas, HOJE).situacao, pc.FOLGA)
                    mais = re.search(r"estudar (\d+) h por semana", p.aviso)
                    if mais:  # E estudar as horas sugeridas, na mesma data, também
                        self.assertTrue(horas < int(mais[1]) <= pc.MAX_HORAS)
                        self.assertEqual(pc.montar_plano(c.id, p.prova, int(mais[1]), HOJE).situacao, pc.FOLGA)

    def test_sem_sugestao_possivel_o_aviso_ainda_ajuda(self):
        p = pc.montar_plano("security_plus", HOJE + timedelta(days=21), 1, HOJE)  # 1 h por semana para 130 a 220 h
        self.assertEqual((p.situacao, p.sugestao_data), (pc.NAO_CABE, None))
        self.assertIn("estudar mais horas por semana ou começar por uma certificação mais curta", p.aviso)

    def test_o_que_ja_foi_marcado_diminui_o_que_falta_e_pode_virar_folga(self):
        todos = [t.id for t in pc.certificacao("a_plus").topicos]
        sem = plano_a_plus()
        metade = plano_a_plus(feitos=todos[:5])  # Faltam 4 dos 9 tópicos: 120 a 200 h viram 54 a 89 h
        self.assertEqual((sem.horas_min, sem.horas_max, metade.horas_min, metade.horas_max), (120, 200, 54, 89))
        self.assertEqual((sem.situacao, metade.situacao), (pc.NAO_CABE, pc.APERTADO))
        tudo = plano_a_plus(feitos=todos)
        self.assertEqual((tudo.situacao, tudo.horas_min, tudo.horas_max), (pc.FOLGA, 0, 0))
        self.assertIn("Você já marcou todos os tópicos", tudo.aviso)
        lixo = plano_a_plus(feitos=["nao_existe", "prova", *todos[:5]])  # O que não é tópico desta certificação não conta
        self.assertEqual((lixo.horas_min, lixo.horas_max), (54, 89))

    def test_semana_atual_quando_o_plano_ja_comecou_e_a_semana_que_vem(self):
        p = plano_a_plus(hoje=HOJE + timedelta(days=15), inicio=HOJE)
        self.assertEqual((p.semana_atual, p.semanas, p.dias), (3, 8, 41))
        texto = pc.texto_da_semana(p)
        self.assertTrue(texto.startswith("Esta semana (semana 3 de 8, de 18/01 a 24/01): estudar «Impressoras e outros periféricos»"))
        self.assertIn("\nNa semana que vem: estudar «Sistemas operacionais: Windows, Linux e macOS».", texto)
        ultima = plano_a_plus(hoje=PROVA, inicio=HOJE)  # No dia da prova: última semana, e sem "semana que vem"
        self.assertEqual((ultima.semana_atual, ultima.dias), (8, 0))
        self.assertNotIn("Na semana que vem", pc.texto_da_semana(ultima))
        self.assertEqual(plano_a_plus(hoje=HOJE, inicio=HOJE + timedelta(days=9)).semana_atual, 1)  # Início no futuro (relógio mudou): vale hoje

    def test_o_texto_do_plano_tem_titulo_semanas_e_o_aviso_da_versao(self):
        linhas = pc.texto_do_plano(plano_a_plus()).split("\n")
        self.assertEqual(linhas[0], "Plano para CompTIA A+: prova em 01/03/2027, 10 h por semana, 8 semana(s).")
        self.assertEqual(linhas[2], plano_a_plus().semanas_do_plano[0].texto)
        self.assertEqual(linhas[-1], pc.AVISO_DA_PROVA)
        self.assertEqual(pc.linhas_do_plano(plano_a_plus())[1], ("2", "11/01 a 17/01", "estudar «Redes básicas: cabos, Wi-Fi e endereços IP»"))

    def test_entradas_impossiveis_levantam_erro(self):
        for horas in (0, 41, -1, True, "10", None, 2.5):
            with self.assertRaises(pc.ErroPlano, msg=repr(horas)):
                plano_a_plus(horas)
        with self.assertRaisesRegex(pc.ErroPlano, "já passou"):
            plano_a_plus(prova=HOJE - timedelta(days=1))
        with self.assertRaises(ValueError):
            pc.montar_plano("nao_existe", PROVA, 10, HOJE)

    def test_montar_o_plano_nao_grava_nada(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        plano_a_plus()
        self.assertEqual(cand_db.meta_com_prefixo(pc.PREFIXO), [])


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def guardado(self):
        return {c: v for c, v in cand_db.meta_com_prefixo(pc.PREFIXO)}


class TestProgresso(Base):
    def test_salvar_o_plano_guarda_data_horas_e_o_dia_em_que_comecou(self):
        e = pc.salvar_plano("a_plus", "01/03/2027", "10", HOJE)
        self.assertEqual((e.prova, e.horas, e.inicio, e.passei, e.feitos), (PROVA, 10, HOJE, None, frozenset()))
        self.assertEqual(self.guardado(), {"plano_certificacao:a_plus:prova": "2027-03-01", "plano_certificacao:a_plus:horas": "10",
                                           "plano_certificacao:a_plus:inicio": "2027-01-04"})
        self.assertEqual(pc.estado("a_plus"), e)

    def test_data_ou_horas_ruins_nao_gravam_nem_a_parte_boa(self):
        for data, horas in (("31/02/2027", "10"), ("01/03/2027", "0"), ("01/03/2027", "41"), ("", ""), ("03/01/2027", "10"), ("01/03/2030", "10")):
            with self.assertRaises(pc.ErroPlano, msg=(data, horas)):
                pc.salvar_plano("a_plus", data, horas, HOJE)
        self.assertEqual(self.guardado(), {})
        with self.assertRaises(ValueError):
            pc.salvar_plano("nao_existe", "01/03/2027", "10", HOJE)
        self.assertEqual(self.guardado(), {})

    def test_mudar_so_as_horas_nao_recomeca_a_contagem_mas_mudar_a_data_sim(self):
        pc.salvar_plano("a_plus", "01/03/2027", "10", HOJE)
        outro_dia = HOJE + timedelta(days=9)
        e = pc.salvar_plano("a_plus", "01/03/2027", "15", outro_dia)
        self.assertEqual((e.horas, e.inicio), (15, HOJE))
        e = pc.salvar_plano("a_plus", "15/03/2027", "15", outro_dia)
        self.assertEqual((e.prova, e.inicio), (date(2027, 3, 15), outro_dia))

    def test_marcar_topico_grava_1_ou_0_na_chave_da_certificacao_e_do_topico(self):
        pc.marcar_topico("a_plus", "hardware")
        pc.marcar_topico("a_plus", "moveis", True)
        pc.marcar_topico("a_plus", "moveis", False)
        self.assertEqual(self.guardado(), {"plano_certificacao:a_plus:hardware": "1", "plano_certificacao:a_plus:moveis": "0"})
        self.assertEqual(pc.estado("a_plus").feitos, frozenset({"hardware"}))
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:hardware"), "1")

    def test_topico_que_nao_existe_nao_grava_nada(self):
        for ruim in ("nao_existe", "prova", "horas", "", None, 3, ["hardware"], "osi"):  # osi é do Network+, não da A+
            with self.assertRaises(ValueError, msg=repr(ruim)):
                pc.marcar_topico("a_plus", ruim)
        with self.assertRaises(ValueError):
            pc.marcar_topico("nao_existe", "hardware")
        self.assertEqual(self.guardado(), {})

    def test_cada_certificacao_tem_as_suas_marcas_mesmo_com_o_mesmo_nome_de_topico(self):
        pc.marcar_topico("a_plus", "seguranca")
        self.assertEqual(pc.estado("a_plus").feitos, {"seguranca"})
        self.assertEqual(pc.estado("network_plus").feitos, frozenset())
        self.assertEqual(pc.estado("google_suporte").feitos, frozenset())

    def test_valor_estranho_no_banco_e_ignorado(self):
        for parte, valor in (("prova", "lixo"), ("horas", "abc"), ("inicio", "2027-13-45"), ("passei", "ontem"), ("hardware", "sim"), ("moveis", "2")):
            cand_db.meta_salvar(f"plano_certificacao:a_plus:{parte}", valor)
        self.assertEqual(pc.estado("a_plus"), pc.Estado(None, None, None, None, frozenset()))
        for horas in ("0", "41", "-5"):  # Horas fora do que a janela aceita também não valem
            cand_db.meta_salvar("plano_certificacao:a_plus:horas", horas)
            self.assertIsNone(pc.estado("a_plus").horas)
        self.assertIsNone(pc.visao("a_plus", HOJE).plano)

    def test_passei_guarda_o_dia_uma_vez_so_e_pode_ser_desmarcado(self):
        pc.marcar_passei("a_plus", hoje=date(2027, 2, 1))
        pc.marcar_passei("a_plus", hoje=date(2027, 2, 9))  # Tocar duas vezes não muda o dia
        self.assertEqual(pc.estado("a_plus").passei, date(2027, 2, 1))
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:passei"), "2027-02-01")
        pc.marcar_passei("a_plus", False)
        self.assertIsNone(pc.estado("a_plus").passei)
        self.assertEqual(self.guardado(), {})  # Valor vazio não conta como guardado
        pc.marcar_passei("a_plus", hoje=date(2027, 3, 3))
        self.assertEqual(pc.estado("a_plus").passei, date(2027, 3, 3))
        with self.assertRaises(ValueError):
            pc.marcar_passei("nao_existe")

    def test_ritmo_no_ritmo_atrasado_e_adiantado(self):
        ids = [t.id for t in pc.certificacao("a_plus").topicos]
        semana1 = plano_a_plus()
        self.assertEqual((pc.ritmo(semana1, []).previstos, pc.ritmo(semana1, []).atraso), (0, 0))
        self.assertEqual(pc.ritmo(semana1, []).texto, "No ritmo: 0 de 9 tópicos marcados e o plano previa 0 até agora.")
        semana4 = plano_a_plus(hoje=HOJE + timedelta(days=21), inicio=HOJE)  # Até a semana 3 o plano previa 5 tópicos
        r = pc.ritmo(semana4, ids[:5])
        self.assertEqual((r.previstos, r.marcados, r.atraso), (5, 5, 0))
        self.assertEqual(r.texto, "No ritmo: 5 de 9 tópicos marcados e o plano previa 5 até agora.")
        r = pc.ritmo(semana4, ids[:3])
        self.assertEqual((r.marcados, r.atraso), (3, 2))
        self.assertTrue(r.texto.startswith("Atrasado em 2 tópicos: o plano previa 5 até agora e você marcou 3."))
        self.assertTrue(pc.ritmo(semana4, ids[:4]).texto.startswith("Atrasado em 1 tópico:"))  # No singular
        r = pc.ritmo(semana4, ids[:7])
        self.assertEqual((r.atraso, r.texto.endswith("Você está adiantado.")), (0, True))
        self.assertTrue(pc.ritmo(semana4, ids).texto.startswith("✔ Todos os tópicos marcados"))
        self.assertEqual(pc.ritmo(semana4, ["nao_existe", "prova", *ids[:5]]).marcados, 5)  # O que não é tópico não conta
        ultima = plano_a_plus(hoje=PROVA, inicio=HOJE)  # Na semana da prova todos os tópicos já deviam estar prontos
        self.assertEqual((pc.ritmo(ultima, ids[:2]).previstos, pc.ritmo(ultima, ids[:2]).atraso), (9, 7))

    def test_visao_sem_data_com_plano_com_data_que_passou_e_depois_do_passei(self):
        sem_nada = pc.visao("a_plus", HOJE)
        self.assertEqual((sem_nada.plano, sem_nada.ritmo, sem_nada.prova_passou), (None, None, False))
        pc.salvar_plano("a_plus", "01/03/2027", "10", HOJE)
        pc.marcar_topico("a_plus", "hardware")
        com = pc.visao("a_plus", HOJE + timedelta(days=15))
        self.assertEqual((com.plano.semana_atual, com.plano.inicio, com.plano.prova), (3, HOJE, PROVA))  # O plano parte do dia em que foi guardado
        self.assertEqual((com.ritmo.previstos, com.ritmo.marcados), (3, 1))
        self.assertEqual(com.plano.situacao, pc.NAO_CABE)
        depois = pc.visao("a_plus", PROVA + timedelta(days=1))
        self.assertEqual((depois.plano, depois.ritmo, depois.prova_passou), (None, None, True))
        self.assertIsNotNone(pc.visao("a_plus", PROVA).plano)  # No dia da prova ainda mostra o plano
        pc.marcar_passei("a_plus", hoje=PROVA)
        passou = pc.visao("a_plus", PROVA + timedelta(days=1))
        self.assertEqual((passou.plano, passou.prova_passou, passou.estado.passei), (None, False, PROVA))

    def test_resumo_da_lista(self):
        self.assertEqual(pc.resumo("a_plus", HOJE), "0 de 9 tópicos")
        pc.salvar_plano("a_plus", "01/03/2027", "10", HOJE)
        pc.marcar_topico("a_plus", "hardware")
        self.assertEqual(pc.resumo("a_plus", HOJE), "1 de 9 tópicos · prova em 01/03/2027")
        self.assertEqual(pc.resumo("a_plus", PROVA + timedelta(days=1)), "1 de 9 tópicos · prova em 01/03/2027 (já passou)")
        pc.salvar_plano("google_suporte", "01/03/2027", "10", HOJE)
        self.assertEqual(pc.resumo("google_suporte", HOJE), "0 de 7 tópicos · prazo em 01/03/2027")
        pc.marcar_passei("a_plus", hoje=date(2027, 2, 1))
        self.assertEqual(pc.resumo("a_plus", HOJE), "🎉 Passei em 01/02/2027")


class TestCurriculo(Base):
    def test_antes_do_passei_diz_que_esta_em_preparacao_e_deixa_a_data_para_preencher(self):
        for c in pc.CATALOGO:
            with self.subTest(item=c.id):
                texto = pc.modelo_curriculo(c.id)
                self.assertIn(pc.PREENCHA, texto)
                self.assertIn("em preparação", texto)
                self.assertTrue(texto.startswith(c.curriculo))
                self.assertIsNone(re.search(r"(?i)obtid|concluíd|aprovad|passei", texto), texto)
        self.assertEqual(pc.modelo_curriculo("a_plus"), "CompTIA A+ (em preparação; prova prevista para [preencha])")
        self.assertIn("conclusão prevista para [preencha]", pc.modelo_curriculo("google_suporte"))

    def test_so_depois_do_passei_diz_que_obteve_e_sem_preencha(self):
        self.assertEqual(pc.modelo_curriculo("a_plus", date(2027, 2, 15)), "CompTIA A+ (certificação obtida em 02/2027)")
        self.assertEqual(pc.modelo_curriculo("google_suporte", date(2027, 11, 3)),
                         "Certificado Profissional de Suporte de TI do Google (curso concluído em 11/2027)")
        for c in pc.CATALOGO:
            self.assertNotIn("preencha", pc.modelo_curriculo(c.id, date(2027, 2, 15)))

    def test_a_marca_do_banco_troca_o_modelo(self):
        antes = pc.modelo_curriculo("aws_ccp", pc.estado("aws_ccp").passei)
        pc.marcar_passei("aws_ccp", hoje=date(2027, 5, 20))
        depois = pc.modelo_curriculo("aws_ccp", pc.estado("aws_ccp").passei)
        self.assertEqual((pc.PREENCHA in antes, pc.PREENCHA in depois), (True, False))
        self.assertEqual(depois, "AWS Certified Cloud Practitioner (certificação obtida em 05/2027)")
        pc.marcar_passei("aws_ccp", False)
        self.assertEqual(pc.modelo_curriculo("aws_ccp", pc.estado("aws_ccp").passei), antes)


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

    def test_logica_sem_janela_tela_sem_navegador_e_nada_de_ia(self):
        logica, doc_logica = self.imports("plano_certificacao")
        tela, doc_tela = self.imports("plano_certificacao_gui")
        celular_, doc_celular = self.imports("celular_certificacao")
        self.assertTrue(doc_logica and doc_tela and doc_celular)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | tela | celular_) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas"})  # Só o banco do app, para o progresso
        self.assertEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.plano_certificacao"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(pc_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(pc_gui.abrir).bind(None, None)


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

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        patches = [mock.patch.object(ctk, "CTkToplevel", Escondida), mock.patch.object(pc, "dia_de_hoje", return_value=HOJE),
                   mock.patch.object(pc_gui, "print_log"),
                   mock.patch.object(tkinter.Misc, "clipboard_clear"),  # Nem a área de transferência de verdade
                   mock.patch.object(tkinter.Misc, "clipboard_append")]
        mocks = []
        for patch in patches:
            self.addCleanup(patch.stop)
            mocks.append(patch.start())
        _, self.hoje, self.log, self.limpar, self.anexar = mocks

    def abrir(self):
        refs = pc_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def preencher(self, refs, data, horas):
        for campo, texto in ((refs["campo_data"], data), (refs["campo_horas"], horas)):
            campo.delete(0, "end")
            campo.insert(0, texto)

    def plano_na_tela(self, refs):
        return refs["plano_completo"].get("1.0", "end").strip()

    def guardado(self):
        return {c: v for c, v in cand_db.meta_com_prefixo(pc.PREFIXO)}

    def test_abre_escondida_com_a_lista_e_a_primeira_certificacao(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🎖 Planejador de certificação")
        self.assertEqual(list(refs["botoes"]), [c.id for c in pc.CATALOGO])
        self.assertEqual(refs["botoes"]["a_plus"].cget("text"), "CompTIA A+\n0 de 9 tópicos")
        self.assertEqual(refs["botoes"]["google_suporte"].cget("text"), "Certificado Profissional de\nSuporte de TI do Google\n0 de 7 tópicos")
        self.assertEqual((refs["atual"]["cert"], refs["titulo"].cget("text")), ("a_plus", "CompTIA A+"))
        self.assertEqual(list(refs["caixas"]), [t.id for t in pc.certificacao("a_plus").topicos])
        self.assertEqual([c.get() for c in refs["caixas"].values()], [0] * 9)
        self.assertEqual(refs["caixa_passei"].get(), 0)
        self.assertIn("Montar plano", refs["mensagem"].cget("text"))
        self.assertEqual(self.plano_na_tela(refs), "")
        self.assertIn("Para quem serve:", refs["sobre"].cget("text"))
        self.assertIn("de 120 a 200 h", refs["sobre"].cget("text"))
        self.assertEqual(refs["aviso_versao"].cget("text"), pc.AVISO_DA_PROVA)
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha

    def test_escolher_outra_certificacao_troca_o_texto_os_campos_e_as_caixinhas(self):
        refs = self.abrir()
        refs["botoes"]["google_suporte"].invoke()  # É o que o clique na lista faz
        self.assertEqual(refs["titulo"].cget("text"), "Certificado Profissional de Suporte de TI do Google")
        self.assertEqual(refs["rotulo_data"].cget("text"), "Terminar o curso até:")
        self.assertEqual(list(refs["caixas"]), [t.id for t in pc.certificacao("google_suporte").topicos])
        self.assertEqual(refs["aviso_versao"].cget("text"), pc.AVISO_DO_CURSO)
        self.assertIn("de 180 a 260 h", refs["sobre"].cget("text"))
        self.assertEqual(tuple(refs["botoes"]["google_suporte"].cget("fg_color")), tuple(tema.cor_par("nav_ativo")))  # A escolhida fica destacada
        self.assertEqual(refs["botoes"]["a_plus"].cget("fg_color"), "transparent")
        refs["escolher"]("az900")
        self.assertEqual((refs["titulo"].cget("text"), refs["rotulo_data"].cget("text")), ("Microsoft Azure Fundamentals (AZ-900)", "Data da prova:"))
        self.assertEqual(refs["aviso_versao"].cget("text"), pc.AVISO_DA_PROVA)

    def test_montar_guarda_e_mostra_o_encaixe_a_semana_o_ritmo_e_o_plano_todo(self):
        refs = self.abrir()
        self.preencher(refs, "01/03/2027", "10")
        plano = refs["montar"]()
        self.assertEqual(plano.semanas, 8)
        self.assertEqual(self.guardado(), {"plano_certificacao:a_plus:prova": "2027-03-01", "plano_certificacao:a_plus:horas": "10",
                                           "plano_certificacao:a_plus:inicio": "2027-01-04"})
        self.assertTrue(refs["mensagem"].cget("text").startswith("Com 80 h de estudo até a prova"))
        self.assertEqual(tuple(refs["mensagem"].cget("text_color")), tuple(tema.cor_par("aviso")))  # Aviso gentil, não erro
        self.assertTrue(refs["semana"].cget("text").startswith("Esta semana (semana 1 de 8, de 04/01 a 10/01): estudar «Hardware"))
        self.assertTrue(refs["ritmo"].cget("text").startswith("No ritmo"))
        self.assertEqual(self.plano_na_tela(refs), pc.texto_do_plano(plano).strip())
        self.assertIn("Semana 8 (22/02 a 01/03)", self.plano_na_tela(refs))
        self.assertEqual(refs["botoes"]["a_plus"].cget("text"), "CompTIA A+\n0 de 9 tópicos · prova em\n01/03/2027")
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_o_enter_nos_campos_tambem_monta(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida: confere que os dois campos têm o Enter ligado e que a função dele monta o plano
        for campo in ("campo_data", "campo_horas"):
            self.assertTrue(refs[campo]._entry.bind("<Return>"), campo)  # O CTkEntry só mostra o que está ligado pelo Tk que ele guarda dentro
        self.preencher(refs, "01/03/2027", "10")
        refs["enter"]()
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:prova"), "2027-03-01")
        self.assertIn("Semana 8", self.plano_na_tela(refs))

    def test_data_ou_horas_ruins_mostram_o_erro_em_vermelho_e_nao_guardam_nada(self):
        refs = self.abrir()
        for data, horas in (("", "10"), ("31/02/2027", "10"), ("01/03/2027", "0"), ("01/03/2027", "41"), ("03/01/2027", "10"), ("01/03/2030", "10"),
                            ("01/03/2027", "dez")):
            self.preencher(refs, data, horas)
            self.assertIsNone(refs["montar"](), (data, horas))
            self.assertTrue(refs["mensagem"].cget("text").startswith("✘ "), (data, horas))
            self.assertEqual(tuple(refs["mensagem"].cget("text_color")), tuple(tema.cor_par("erro")))
        self.assertEqual(self.guardado(), {})
        self.assertEqual(self.plano_na_tela(refs), "")

    def test_caixinhas_gravam_e_o_ritmo_e_a_lista_acompanham(self):
        refs = self.abrir()
        self.preencher(refs, "01/03/2027", "10")
        refs["montar"]()
        self.hoje.return_value = HOJE + timedelta(days=21)  # Semana 4: o plano previa 5 tópicos
        refs["caixas"]["hardware"].toggle()  # É o que o clique faz
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:hardware"), "1")
        self.assertTrue(refs["ritmo"].cget("text").startswith("Atrasado em 4 tópicos"))
        self.assertEqual(tuple(refs["ritmo"].cget("text_color")), tuple(tema.cor_par("aviso")))
        self.assertTrue(refs["botoes"]["a_plus"].cget("text").startswith("CompTIA A+\n1 de 9 tópicos"))
        for tid in ("moveis", "rede_basica", "impressoras", "virtualizacao"):
            refs["caixas"][tid].toggle()
        self.assertTrue(refs["ritmo"].cget("text").startswith("No ritmo: 5 de 9"))
        self.assertEqual(tuple(refs["ritmo"].cget("text_color")), tuple(tema.cor_par("sucesso")))
        refs["caixas"]["hardware"].toggle()  # Desmarcar volta atrás
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:hardware"), "0")
        self.assertTrue(refs["ritmo"].cget("text").startswith("Atrasado em 1 tópico:"))

    def test_marcar_antes_de_montar_o_plano_so_conta_os_topicos(self):
        refs = self.abrir()
        refs["caixas"]["seguranca"].toggle()
        self.assertEqual(refs["botoes"]["a_plus"].cget("text"), "CompTIA A+\n1 de 9 tópicos")
        self.assertEqual((refs["ritmo"].cget("text"), self.plano_na_tela(refs)), ("", ""))

    def test_passei_guarda_o_dia_e_o_modelo_do_curriculo_perde_o_preencha(self):
        refs = self.abrir()
        refs["copiar_curriculo"]()
        self.assertEqual(self.anexar.call_args.args[0], "CompTIA A+ (em preparação; prova prevista para [preencha])")
        self.assertIn("Troque o [preencha]", refs["status"].cget("text"))
        refs["caixa_passei"].toggle()
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:passei"), "2027-01-04")
        self.assertIn("Parabéns", refs["mensagem"].cget("text"))
        self.assertEqual(refs["situacao"].cget("text"), "🎉 Passei em 04/01/2027")
        self.assertTrue(refs["botoes"]["a_plus"].cget("text").endswith("04/01/2027"))
        self.assertTrue(refs["copiar_curriculo"]())
        self.assertEqual(self.anexar.call_args.args[0], "CompTIA A+ (certificação obtida em 01/2027)")
        self.assertNotIn("Troque", refs["status"].cget("text"))
        refs["caixa_passei"].toggle()  # Desmarcar volta ao modelo de antes
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:passei"), "")
        self.assertIn("[preencha]", pc.modelo_curriculo("a_plus", pc.estado("a_plus").passei))
        refs["copiar_curriculo"]()
        self.assertIn("[preencha]", self.anexar.call_args.args[0])

    def test_copiar_o_plano_so_depois_de_montar(self):
        refs = self.abrir()
        self.assertFalse(refs["copiar_plano"]())
        self.limpar.assert_not_called()
        self.assertIn("Monte o plano primeiro", refs["status"].cget("text"))
        self.preencher(refs, "01/03/2027", "10")
        plano = refs["montar"]()
        self.assertTrue(refs["copiar_plano"]())
        self.limpar.assert_called_once()
        self.anexar.assert_called_once_with(pc.texto_do_plano(plano))
        self.assertEqual(refs["status"].cget("text"), "✔ Plano copiado.")
        refs["botao_copiar_plano"].invoke()
        self.assertEqual(self.anexar.call_count, 2)
        refs["botao_copiar_curriculo"].invoke()
        self.assertEqual(self.anexar.call_count, 3)

    def test_data_guardada_que_ja_passou_avisa_e_nao_mostra_plano(self):
        pc.salvar_plano("a_plus", "01/03/2027", "10", HOJE)
        self.hoje.return_value = PROVA + timedelta(days=3)
        refs = self.abrir()
        self.assertIn("A data guardada (01/03/2027) já passou", refs["mensagem"].cget("text"))
        self.assertEqual((refs["semana"].cget("text"), self.plano_na_tela(refs)), ("", ""))
        self.assertEqual(refs["campo_data"].get(), "01/03/2027")  # A pessoa vê a data e escreve a nova por cima
        self.assertFalse(refs["copiar_plano"]())
        self.assertTrue(refs["botoes"]["a_plus"].cget("text").endswith("(já passou)"))

    def test_o_que_foi_guardado_volta_ao_abrir_a_janela_de_novo(self):
        refs = self.abrir()
        self.preencher(refs, "01/03/2027", "10")
        refs["montar"]()
        for tid in ("hardware", "seguranca"):
            refs["caixas"][tid].toggle()
        refs["dialogo"].destroy()
        outra = self.abrir()
        self.assertEqual((outra["campo_data"].get(), outra["campo_horas"].get()), ("01/03/2027", "10"))
        self.assertEqual({t for t, c in outra["caixas"].items() if c.get()}, {"hardware", "seguranca"})
        self.assertIn("Semana 8", self.plano_na_tela(outra))
        outra["escolher"]("network_plus")  # Outra certificação não herda nada
        self.assertEqual((outra["campo_data"].get(), outra["campo_horas"].get(), [c.get() for c in outra["caixas"].values()]), ("", "", [0] * 9))
        outra["escolher"]("a_plus")
        self.assertEqual({t for t, c in outra["caixas"].items() if c.get()}, {"hardware", "seguranca"})

    def test_se_o_banco_nao_guarda_a_tela_volta_atras_e_avisa(self):
        refs = self.abrir()
        with mock.patch.object(pc, "marcar_topico", side_effect=sqlite3.OperationalError("database is locked")):
            refs["caixas"]["hardware"].toggle()
        self.assertEqual(refs["caixas"]["hardware"].get(), 0)
        self.assertIn("Não consegui guardar a marca", refs["status"].cget("text"))
        with mock.patch.object(pc, "marcar_passei", side_effect=sqlite3.OperationalError("database is locked")):
            refs["caixa_passei"].toggle()
        self.assertEqual(refs["caixa_passei"].get(), 0)
        self.assertIn("Não consegui guardar isso", refs["status"].cget("text"))
        self.preencher(refs, "01/03/2027", "10")
        with mock.patch.object(pc, "salvar_plano", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertIsNone(refs["montar"]())
        self.assertIn("Não consegui guardar a data", refs["mensagem"].cget("text"))
        self.assertEqual((self.plano_na_tela(refs), self.guardado()), ("", {}))
        self.assertEqual(self.log.call_count, 3)

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_a_lista_cabe_na_janela_de_700_de_altura(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço a lista pede: a rolagem da lista não deve ser preciso na tela de 768."""
        refs = self.abrir()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        altura = sum(b.winfo_reqheight() + 6 for b in refs["botoes"].values()) / escala
        self.assertLessEqual(altura, 580, altura)  # A janela tem 700; o título da lista e o botão Fechar ocupam uns 90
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


def _tipos(tela):
    return [b["t"] for b in tela["blocos"]]


class TestCelular(Base):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(pc, "dia_de_hoje", return_value=HOJE)
        self.addCleanup(patch.stop)
        self.hoje = patch.start()

    def ir(self, acao, campos=None, **dados):
        """O que a página do celular faz: manda a ação com os dados e os campos e confere a tela que volta."""
        return celular.validar(celular_cert.agir(acao, dados, campos or {}))

    def montar(self, cert="a_plus", data="01/03/2027", horas="10"):
        return self.ir("montar", {"data": data, "horas": horas}, c=cert)

    def marcas(self, tela):
        return {b["dados"].get("k", "passei"): b["marcado"] for b in tela["blocos"] if b["t"] == "marca"}

    def campos(self, tela):
        return {b["nome"]: b["valor"] for b in tela["blocos"] if b["t"] == "campo"}

    def test_identidade_e_lista_das_oito_certificacoes(self):
        self.assertRegex(celular_cert.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual(celular_cert.ID, "certificacao")
        self.assertTrue(celular_cert.TITULO.startswith("🎖 ") and len(celular_cert.RESUMO) > 60)
        self.assertEqual(celular_cert.TITULO, "🎖 Planejador de certificação")
        tela = celular.validar(celular_cert.abrir())
        itens = tela["blocos"][-1]["itens"]
        self.assertEqual([i["rotulo"] for i in itens], list(NOMES))
        self.assertEqual({i["acao"] for i in itens}, {"ver"})
        self.assertEqual([i["dados"]["c"] for i in itens], [c.id for c in pc.CATALOGO])
        self.assertEqual(itens[0]["detalhe"], "0 de 9 tópicos")
        self.assertFalse(tela["manter"])

    def test_abrir_uma_certificacao_mostra_o_sobre_os_campos_as_caixinhas_e_o_modelo(self):
        tela = self.ir("ver", c="a_plus")
        texto = _texto(tela)
        for parte in ("Para quem serve:", "de 120 a 200 h", "O que fazer antes e depois:", "Como estudar sem gastar:", pc.AVISO_DA_PROVA):
            self.assertIn(parte, texto)
        self.assertEqual(self.campos(tela), {"data": "", "horas": ""})
        self.assertEqual(list(self.marcas(tela)), [t.id for t in pc.certificacao("a_plus").topicos] + ["passei"])
        self.assertNotIn(True, self.marcas(tela).values())
        self.assertIn(("📅 Montar plano", "montar", {"c": "a_plus"}), _botoes(tela))
        self.assertNotIn("Ver o plano completo", " ".join(r for r, _, _ in _botoes(tela)))  # Ainda não há plano
        copias = [b["texto"] for b in tela["blocos"] if b["t"] == "copiar"]
        self.assertEqual(copias, ["CompTIA A+ (em preparação; prova prevista para [preencha])"])
        self.assertFalse(tela["manter"])  # Abrir uma tela nova começa do alto
        self.assertIn(("← Certificações", "abrir", {}), _botoes(tela))
        self.assertIn("Terminar o curso até", [b["rotulo"] for b in self.ir("ver", c="google_suporte")["blocos"] if b["t"] == "campo"][0])

    def test_montar_guarda_e_mostra_o_encaixe_a_semana_e_o_ritmo(self):
        tela = self.montar()
        self.assertEqual(self.guardado(), {"plano_certificacao:a_plus:prova": "2027-03-01", "plano_certificacao:a_plus:horas": "10",
                                           "plano_certificacao:a_plus:inicio": "2027-01-04"})
        texto = _texto(tela)
        self.assertIn("Com 80 h de estudo até a prova", texto)
        self.assertIn("Esta semana (semana 1 de 8, de 04/01 a 10/01): estudar «Hardware", texto)
        self.assertIn("No ritmo: 0 de 9", texto)
        avisos = [(b["texto"][:12], b["ok"]) for b in tela["blocos"] if b["t"] == "aviso"]
        self.assertEqual(avisos, [("Com 80 h de ", False), ("No ritmo: 0 ", True)])
        self.assertEqual(self.campos(tela), {"data": "01/03/2027", "horas": "10"})  # Os campos voltam com o que ficou guardado
        self.assertTrue(tela["manter"])
        rotulos = [r for r, _, _ in _botoes(tela)]
        self.assertIn("📅 Ver o plano completo", rotulos)
        copias = [b["texto"] for b in tela["blocos"] if b["t"] == "copiar"]
        self.assertEqual(copias[0], pc.texto_do_plano(pc.visao("a_plus", HOJE).plano))
        self.assertEqual(self.ir("ver", c="a_plus")["blocos"][2]["texto"], "0 de 9 tópicos · prova em 01/03/2027")  # E a lista também mostra
        self.assertEqual(celular.validar(celular_cert.abrir())["blocos"][-1]["itens"][0]["detalhe"], "0 de 9 tópicos · prova em 01/03/2027")

    def test_erro_de_digitacao_volta_na_mesma_tela_com_o_que_foi_digitado(self):
        for data, horas, parte in (("31/02/2027", "10", "dia/mês/ano"), ("01/03/2027", "50", "de 1 a 40"), ("", "", "dia/mês/ano"),
                                   ("03/01/2027", "10", "depois de hoje"), ("01/03/2030", "10", "longe demais")):
            tela = self.montar(data=data, horas=horas)
            aviso = next(b for b in tela["blocos"] if b["t"] == "aviso")
            self.assertEqual((aviso["ok"], parte in aviso["texto"]), (False, True), (data, horas))
            self.assertEqual(self.campos(tela), {"data": data, "horas": horas})  # O que a pessoa digitou fica na tela, para consertar
            self.assertTrue(tela["manter"])
        self.assertEqual(self.guardado(), {})
        sem_campos = celular.validar(celular_cert.agir("montar", {"c": "a_plus"}, {}))  # O celular não mandou campo nenhum
        self.assertEqual(next(b for b in sem_campos["blocos"] if b["t"] == "aviso")["ok"], False)

    def test_marcar_topico_e_passei_gravam_e_mantem_o_que_estava_digitado(self):
        self.montar()
        tela = self.ir("marcar", {"data": "15/03/2027", "horas": "12"}, c="a_plus", k="hardware", marcada=True)
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:hardware"), "1")
        self.assertTrue(self.marcas(tela)["hardware"])
        self.assertEqual(self.campos(tela), {"data": "15/03/2027", "horas": "12"})  # Ainda não montou de novo: nada foi guardado
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:prova"), "2027-03-01")
        self.assertTrue(tela["manter"])
        tela = self.ir("marcar", c="a_plus", k="hardware", marcada=False)
        self.assertFalse(self.marcas(tela)["hardware"])
        tela = self.ir("passei", c="a_plus", marcada=True)
        self.assertEqual(cand_db.meta_obter("plano_certificacao:a_plus:passei"), "2027-01-04")
        self.assertTrue(self.marcas(tela)["passei"])
        self.assertIn("Parabéns", _texto(tela) + " ".join(b["texto"] for b in tela["blocos"] if b["t"] == "aviso"))
        self.assertEqual([b["texto"] for b in tela["blocos"] if b["t"] == "copiar"], ["CompTIA A+ (certificação obtida em 01/2027)"])
        self.assertNotIn("Esta semana", _texto(tela))  # Depois de passar não há mais plano
        tela = self.ir("passei", c="a_plus", marcada=False)
        self.assertIn("em preparação", [b["texto"] for b in tela["blocos"] if b["t"] == "copiar"][-1])
        self.assertIn("Esta semana", _texto(tela))

    def test_o_ritmo_no_celular_muda_com_o_dia_e_com_as_marcas(self):
        self.montar()
        self.hoje.return_value = HOJE + timedelta(days=21)
        tela = self.ir("marcar", c="a_plus", k="hardware", marcada=True)
        avisos = [b for b in tela["blocos"] if b["t"] == "aviso"]
        self.assertTrue(avisos[-1]["texto"].startswith("Atrasado em 4 tópicos"))
        self.assertFalse(avisos[-1]["ok"])
        for tid in ("moveis", "rede_basica", "impressoras", "virtualizacao"):
            tela = self.ir("marcar", c="a_plus", k=tid, marcada=True)
        self.assertTrue([b for b in tela["blocos"] if b["t"] == "aviso"][-1]["texto"].startswith("No ritmo: 5 de 9"))

    def test_o_plano_completo_e_o_aviso_de_que_a_data_ja_passou(self):
        self.montar()
        tela = self.ir("plano", c="a_plus")
        (tabela,) = [b for b in tela["blocos"] if b["t"] == "tabela"]
        self.assertEqual(tabela["colunas"], ["Semana", "Período", "O que fazer"])
        self.assertEqual(len(tabela["linhas"]), 8)
        self.assertEqual(tabela["linhas"][0][:2], ["1", "04/01 a 10/01"])
        self.assertEqual([b["texto"] for b in tela["blocos"] if b["t"] == "copiar"], [pc.texto_do_plano(pc.visao("a_plus", HOJE).plano)])
        self.assertIn(("← CompTIA A+", "ver", {"c": "a_plus"}), _botoes(tela))
        self.hoje.return_value = PROVA + timedelta(days=1)
        self.assertEqual(next(b for b in self.ir("ver", c="a_plus")["blocos"] if b["t"] == "aviso")["ok"], False)
        self.assertNotIn("tabela", _tipos(self.ir("plano", c="a_plus")))  # Sem plano, a tela da certificação explica
        self.assertNotIn("tabela", _tipos(self.ir("plano", c="aws_ccp")))

    def test_prova_em_dois_anos_a_tabela_mostra_100_semanas_e_o_copiar_leva_as_105(self):
        tela = self.montar(data="04/01/2029", horas="5")
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        tela = self.ir("plano", c="a_plus")
        (tabela,) = [b for b in tela["blocos"] if b["t"] == "tabela"]
        self.assertEqual(len(tabela["linhas"]), 100)
        self.assertIn("as primeiras 100 de 105 semanas", _texto(tela))
        (copia,) = [b for b in tela["blocos"] if b["t"] == "copiar"]
        self.assertIn("Semana 105 (", copia["texto"])
        self.assertEqual(copia["texto"], pc.texto_do_plano(pc.visao("a_plus", HOJE).plano))  # Sem cortar nada: cabe no limite do celular

    def test_dados_impossiveis_levantam_erro_e_nada_e_gravado(self):
        for c in (None, "", "nao_existe", 5, ["a_plus"], {"c": "a_plus"}, True):
            for acao in ("ver", "montar", "marcar", "passei", "plano"):
                with self.assertRaises(ValueError, msg=(c, acao)):
                    celular_cert.agir(acao, {"c": c, "k": "hardware", "marcada": True}, {"data": "01/03/2027", "horas": "10"})
        with self.assertRaises(ValueError):
            celular_cert.agir("marcar", {}, {})
        for k in ("nao_existe", "prova", "osi", "", None, 3, ["hardware"]):
            with self.assertRaises(ValueError, msg=repr(k)):
                celular_cert.agir("marcar", {"c": "a_plus", "k": k, "marcada": True}, {})
        for marcada in ("sim", "false", 1, 0, None, [True]):
            for acao, extra in (("marcar", {"k": "hardware"}), ("passei", {})):
                with self.assertRaises(ValueError, msg=(acao, marcada)):
                    celular_cert.agir(acao, {"c": "a_plus", "marcada": marcada, **extra}, {})
        self.assertEqual(self.guardado(), {})

    def test_acao_que_nao_e_da_funcao_volta_para_a_lista(self):
        for acao in ("abrir", "outra", "", "VER"):
            self.assertEqual(self.ir(acao)["blocos"][-1]["itens"][0]["dados"], {"c": "a_plus"})

    def test_todas_as_telas_cabem_e_passam_pela_conferencia_do_celular(self):
        for c in pc.CATALOGO:
            self.montar(cert=c.id, horas="40")
            self.ir("marcar", c=c.id, k=c.topicos[0].id, marcada=True)
            for acao in ("ver", "plano", "montar"):
                tela = self.ir(acao, {"data": "01/03/2027", "horas": "10"}, c=c.id)
                self.assertTrue(0 < len(tela["blocos"]) <= celular.MAX_BLOCOS, (c.id, acao))
            self.ir("passei", c=c.id, marcada=True)
            self.assertLessEqual(len(self.ir("ver", c=c.id)["blocos"]), celular.MAX_BLOCOS)

    def test_pelo_motor_do_celular_a_funcao_abre_e_age(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_certificacao",)), mock.patch.dict(celular._cache, {"modulos": None}):
            indice = celular.agir("")
            itens = [i for b in indice["blocos"] if b["t"] == "opcoes" for i in b["itens"]]  # A lista é por grupo, como no PC
            self.assertEqual([i["rotulo"] for i in itens], [celular_cert.TITULO])
            self.assertEqual(itens[0]["funcao"], "certificacao")
            lista = celular.agir("certificacao")
            tela = celular.agir("certificacao", "ver", {"c": "a_plus"}, {})
            self.assertEqual((lista["titulo"], tela["blocos"][1]["texto"]), (celular_cert.TITULO, "CompTIA A+"))
            tela = celular.agir("certificacao", "montar", {"c": "a_plus"}, {"data": "01/03/2027", "horas": "10", "lixo": "x", "Nome Ruim": "y"})
            self.assertIn("Esta semana", _texto(tela))
            tela = celular.agir("certificacao", "marcar", {"c": "a_plus", "k": "moveis", "marcada": True}, {})
            self.assertTrue(self.marcas(tela)["moveis"])
            with self.assertRaises(ValueError):
                celular.agir("certificacao", "marcar", {"c": "a_plus", "k": "nao_existe", "marcada": True}, {})


if __name__ == "__main__":
    unittest.main()
