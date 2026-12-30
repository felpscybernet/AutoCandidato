"""Testes do Simulado de certificação: os bancos de questões (todos os `cert_*.py` da pasta), a montagem da prova, a correção, o histórico, a janela (escondida, sem
mostrar nada na tela) e a função no celular, do começo ao fim. Nada aqui usa internet, IA nem os arquivos reais do app."""
import ast
import collections
import contextlib
import glob
import importlib
import inspect
import json
import os
import re
import sqlite3
import sys
import tkinter
import types
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_simulado_cert as celular
import modules.celular_telas as t
import modules.simulado_certificacao as simulado
import modules.simulado_certificacao_gui as gui
import modules.simulado_tecnico as tecnico
import modules.ui_tema as tema

PASTA_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
AGORA = datetime(2026, 12, 30, 9, 5)
MEUS_BANCOS = ("linux_essentials", "itil4")  # Os dois bancos deste lote; os outros só passam pelas regras de formato
ARQUIVOS_DA_FUNCAO = ("cert_linux_essentials", "cert_itil4", "simulado_certificacao", "simulado_certificacao_gui", "celular_simulado_cert")
LINUX = "linux_essentials"
NOVE = "0123" * 2 + "0"  # Nove respostas dadas numa prova de 10 (montado assim para o arquivo não ter número comprido, que a faxina de privacidade estranha)
DEZ = NOVE + "1"

SEM_ANTERIORES = re.compile(r"todas as (anteriores|alternativas|op[çc][õo]es)|nenhuma d(as|e) (anteriores|alternativas|op[çc][õo]es)|\bambas\b", re.I)
SITE = re.compile(r"https?://|www\.|\b[\w-]+\.(com|org|gov|edu|io|net|br)\b", re.I)
PRECO = re.compile(r"R\$|US\$|\$\s?\d|€|£|\b\d+\s?(reais|dólares|dolares|euros)\b", re.I)
NUMERO_LONGO = re.compile(r"\d{9,}")
DATA_E_VERSAO = re.compile(r"\b(19|20)\d\d\b|\bvers[ãa]o\b|\b\d+\.\d+\.\d+", re.I)  # Nada que muda com a versão da prova
CODIGO_DE_PROVA = re.compile(r"\b[A-Z]{1,3}-?\d{3}\b|\b\d{3}-\d{3}\b")
FALA_DE_APROVACAO = re.compile(r"aprovad|reprovad|passaria|passar na prova|vai passar|nota de corte|nota m[ií]nima", re.I)


def texto_ok(valor):
    return isinstance(valor, str) and bool(valor.strip())


def ids_dos_bancos():
    return sorted(os.path.basename(a)[len("cert_"):-len(".py")] for a in glob.glob(os.path.join(PASTA_MODULOS, "cert_*.py")))


def dados_do_banco(cert_id):
    return importlib.import_module(f"modules.cert_{cert_id}").CERTIFICACAO


def frases(texto):
    return [f for f in re.split(r"(?<=[.!?])\s+", texto.strip()) if f]


def textos_do_banco(dados):
    """Todo texto que a pessoa lê em um banco: (de onde, texto)."""
    saida = [("nome", dados["nome"]), ("para_quem", dados["para_quem"])] + [("domínio", d) for d in dados["dominios"]]
    for n, (_, enunciado, alternativas, _, porque) in enumerate(dados["questoes"], 1):
        saida += [(f"questão {n}", enunciado), (f"questão {n} (porquê)", porque)] + [(f"questão {n} (alternativa)", a) for a in alternativas]
    return saida


def respostas(prova, certas):
    """As `certas` primeiras questões certas e as outras erradas (uma posição depois da certa)."""
    return [i.certa if n < certas else (i.certa + 1) % 4 for n, i in enumerate(prova.itens)]


def resultado_com(certas, quantidade=10, semente=1, cert_id=LINUX, dominio=None, segundos=0):
    prova = simulado.montar(cert_id, semente, quantidade, dominio)
    return simulado.corrigir(prova, respostas(prova, certas), segundos)


def prova_de_mentira(tamanhos):
    """Uma prova só com questões inventadas: `tamanhos` = quantas questões de cada domínio. A certa de cada uma é a primeira alternativa."""
    dominios = tuple(f"Domínio {chr(65 + i)}" for i in range(len(tamanhos)))
    cert = simulado.Certificacao(LINUX, "Certificação de mentira", "Para quem testa.", dominios, ())
    itens = []
    for d, n in enumerate(tamanhos):
        for k in range(n):
            q = simulado.Questao(f"x:{d}{k}", dominios[d], f"Enunciado {d}-{k}", ("certa", "b", "c", "d"), 0, f"Porque {d}-{k}.")
            itens.append(tecnico.Item(q, (0, 1, 2, 3)))
    return simulado.Prova(cert, 1, None, tuple(itens))


def erros_por_dominio(prova, erros):
    """Respostas que erram `erros[i]` questões do domínio i (e acertam o resto)."""
    restantes, saida = list(erros), []
    for item in prova.itens:
        d = prova.cert.dominios.index(item.questao.dominio)
        errou = restantes[d] > 0
        restantes[d] -= errou
        saida.append(1 if errou else 0)
    return saida


BOAS_QUESTOES = tuple((n % 2, f"Pergunta {n}?", ("a", "b", "c", "d"), n % 4, f"Porque {n}.") for n in range(12))


@contextlib.contextmanager
def so_o_banco(**mudancas):
    """Um banco de mentira (de 12 questões em 2 domínios) como a única certificação do simulado."""
    dados = {"id": "fake", "nome": "Certificação de mentira", "para_quem": "Quem testa.", "dominios": ("Um", "Dois"), "questoes": BOAS_QUESTOES, **mudancas}
    modulo = types.ModuleType("modules.cert_fake")
    modulo.CERTIFICACAO = dados
    with mock.patch.dict(sys.modules, {"modules.cert_fake": modulo}), mock.patch.object(simulado, "ORDEM", ("fake",)):
        yield


class TestBancos(unittest.TestCase):
    def test_os_dois_bancos_deste_lote_existem_e_nenhum_arquivo_tem_nome_fora_da_lista(self):
        ids = ids_dos_bancos()
        for meu in MEUS_BANCOS:
            self.assertIn(meu, ids)
        self.assertEqual(sorted(set(ids) - set(simulado.ORDEM)), [], "banco com nome que o simulado não conhece")

    def test_a_ordem_fixa_das_certificacoes(self):
        self.assertEqual(simulado.ORDEM, ("a_plus", "network_plus", "security_plus", "linux_essentials", "itil4", "az900"))

    def test_o_motor_acha_todos_os_bancos_da_pasta_na_ordem_fixa(self):
        esperado = [i for i in simulado.ORDEM if i in ids_dos_bancos()]
        self.assertEqual([c.id for c in simulado.certificacoes()], esperado)  # Banco que existe mas o motor recusou ficaria de fora

    def test_formato_de_cada_banco(self):
        for cert_id in ids_dos_bancos():
            with self.subTest(cert_id):
                d = dados_do_banco(cert_id)
                self.assertEqual(set(d), {"id", "nome", "para_quem", "dominios", "questoes"})
                self.assertEqual(d["id"], cert_id)
                self.assertTrue(texto_ok(d["nome"]) and texto_ok(d["para_quem"]))
                dominios = d["dominios"]
                self.assertIsInstance(dominios, (tuple, list))
                self.assertTrue(4 <= len(dominios) <= 6, len(dominios))
                self.assertTrue(all(map(texto_ok, dominios)))
                self.assertEqual(len(set(dominios)), len(dominios))
                self.assertEqual(len(d["questoes"]), 40)
                por_dominio, enunciados = collections.Counter(), set()
                for n, q in enumerate(d["questoes"], 1):
                    with self.subTest(f"questão {n}"):
                        self.assertEqual(len(q), 5)
                        dominio, enunciado, alternativas, certa, porque = q
                        self.assertTrue(isinstance(dominio, int) and not isinstance(dominio, bool) and 0 <= dominio < len(dominios), dominio)
                        self.assertTrue(texto_ok(enunciado) and len(enunciado) > 15)
                        self.assertEqual(len(alternativas), 4)
                        self.assertTrue(all(map(texto_ok, alternativas)))
                        self.assertEqual(len({a.strip().lower() for a in alternativas}), 4, "alternativas repetidas")
                        self.assertTrue(isinstance(certa, int) and not isinstance(certa, bool) and 0 <= certa <= 3, certa)
                        self.assertTrue(texto_ok(porque))
                        por_dominio[dominio] += 1
                        enunciados.add(enunciado.strip().lower())
                self.assertEqual(len(enunciados), 40, "enunciado repetido")
                for i, dominio in enumerate(dominios):
                    self.assertGreaterEqual(por_dominio[i], 5, f"domínio {dominio}")

    def test_sem_todas_nem_nenhuma_das_anteriores_nem_ambas(self):
        for cert_id in ids_dos_bancos():
            for onde, texto in textos_do_banco(dados_do_banco(cert_id)):
                self.assertIsNone(SEM_ANTERIORES.search(texto), (cert_id, onde, texto))

    def test_sem_endereco_de_site_preco_nem_numero_de_9_digitos(self):
        for cert_id in ids_dos_bancos():
            for onde, texto in textos_do_banco(dados_do_banco(cert_id)):
                for regra in (SITE, PRECO, NUMERO_LONGO):
                    self.assertIsNone(regra.search(texto), (cert_id, onde, texto))

    def test_a_letra_da_certa_esta_espalhada_entre_20_e_30_por_cento(self):
        for cert_id in ids_dos_bancos():
            with self.subTest(cert_id):
                contagem = collections.Counter(q[3] for q in dados_do_banco(cert_id)["questoes"])
                self.assertEqual(sum(contagem.values()), 40)
                for letra in range(4):
                    self.assertTrue(8 <= contagem[letra] <= 12, f"{'ABCD'[letra]} é a certa em {contagem[letra]} de 40")

    def test_cada_banco_so_tem_docstring_e_dados(self):
        for cert_id in ids_dos_bancos():
            with open(os.path.join(PASTA_MODULOS, f"cert_{cert_id}.py"), encoding="utf-8") as arquivo:
                arvore = ast.parse(arquivo.read())
            self.assertTrue(ast.get_docstring(arvore), cert_id)
            self.assertTrue(all(isinstance(no, ast.Assign) for no in arvore.body[1:]), f"{cert_id}: só atribuições, sem import nem função")

    def test_nada_passa_de_um_tamanho_absurdo(self):
        for cert_id in ids_dos_bancos():
            d = dados_do_banco(cert_id)
            self.assertLessEqual(len(d["para_quem"]), 400, cert_id)
            for n, (_, enunciado, alternativas, _, porque) in enumerate(d["questoes"], 1):
                self.assertLessEqual(len(enunciado), 600, (cert_id, n))
                self.assertLessEqual(max(map(len, alternativas)), 300, (cert_id, n))
                self.assertLessEqual(len(porque), 1000, (cert_id, n))

    # --- Só os dois bancos deste lote: regras mais duras ---
    def test_os_meus_bancos_tem_alternativas_que_cabem_no_botao_do_celular(self):
        for cert_id in MEUS_BANCOS:
            for n, (_, _, alternativas, _, _) in enumerate(dados_do_banco(cert_id)["questoes"], 1):
                self.assertLessEqual(max(len(f"A) {a}") for a in alternativas), t.MAX_ROTULO, (cert_id, n))

    def test_os_meus_bancos_explicam_em_1_a_3_frases_e_o_para_quem_e_uma_frase(self):
        for cert_id in MEUS_BANCOS:
            d = dados_do_banco(cert_id)
            self.assertEqual(len(frases(d["para_quem"])), 1, cert_id)
            for n, q in enumerate(d["questoes"], 1):
                self.assertTrue(1 <= len(frases(q[4])) <= 3 and len(q[4]) > 60, (cert_id, n, q[4]))

    def test_os_meus_bancos_nao_entregam_a_certa_pelo_tamanho(self):
        for cert_id in MEUS_BANCOS:
            de_texto = [q for q in dados_do_banco(cert_id)["questoes"] if max(map(len, q[2])) >= 40]  # Alternativas de uma palavra só (comandos) não contam
            mais_longa = [q for q in de_texto if all(len(q[2][q[3]]) > len(a) for i, a in enumerate(q[2]) if i != q[3])]
            self.assertGreater(len(de_texto), 10, cert_id)
            self.assertLessEqual(len(mais_longa) * 2, len(de_texto), f"{cert_id}: a certa é a mais longa em {len(mais_longa)} de {len(de_texto)}")

    def test_os_meus_bancos_nao_tem_ano_versao_nem_codigo_de_prova(self):
        for cert_id in MEUS_BANCOS:
            for onde, texto in textos_do_banco(dados_do_banco(cert_id)):
                self.assertIsNone(DATA_E_VERSAO.search(texto), (cert_id, onde, texto))
                self.assertIsNone(CODIGO_DE_PROVA.search(texto), (cert_id, onde, texto))

    def test_os_meus_bancos_tem_o_numero_de_dominios_e_questoes_planejado(self):
        self.assertEqual([len(dados_do_banco(i)["dominios"]) for i in MEUS_BANCOS], [6, 5])
        for cert_id in MEUS_BANCOS:
            self.assertEqual(len(dados_do_banco(cert_id)["questoes"]), 40)


class TestMotorComBancosFalsos(unittest.TestCase):
    """O motor funciona com os bancos que existirem e pula, sem erro, o que falta ou está com defeito."""

    def test_banco_que_nao_existe_e_pulado(self):
        with mock.patch.object(simulado, "ORDEM", ("nao_existe", LINUX)):
            self.assertEqual([c.id for c in simulado.certificacoes()], [LINUX])
        with mock.patch.object(simulado, "ORDEM", ("nao_existe",)):
            self.assertEqual(simulado.certificacoes(), ())

    def test_modulo_que_quebra_ao_abrir_e_pulado(self):
        with mock.patch.object(simulado.importlib, "import_module", side_effect=SyntaxError("arquivo estragado")):
            self.assertEqual(simulado.certificacoes(), ())

    def test_um_banco_pequeno_e_valido_funciona_e_a_prova_nunca_passa_do_que_ele_tem(self):
        with so_o_banco():
            (c,) = simulado.certificacoes()
            self.assertEqual((c.id, c.nome, len(c.questoes), c.dominios), ("fake", "Certificação de mentira", 12, ("Um", "Dois")))
            self.assertEqual(c.questoes[0].id, "fake:01")
            self.assertEqual((simulado.tamanho_da_prova("fake", 10), simulado.tamanho_da_prova("fake", 40)), (10, 12))
            prova = simulado.montar("fake", 3, 40)
            self.assertEqual((len(prova.itens), prova.limite), (12, 12 * 90))
            self.assertEqual(simulado.corrigir(prova, respostas(prova, 12)).nota, 100)
            self.assertEqual(simulado.tamanho_da_prova("fake", 10, "Um"), 6)

    def test_cada_defeito_tira_o_banco_da_lista_em_vez_de_dar_erro(self):
        defeitos = {
            "id diferente": {"id": "outro"}, "sem nome": {"nome": ""}, "para quem que não é texto": {"para_quem": None}, "domínio repetido": {"dominios": ("Um", "Um")},
            "sem domínios": {"dominios": ()}, "domínio sem questão": {"dominios": ("Um", "Dois", "Três")}, "sem questões": {"questoes": ()},
            "3 alternativas": {"questoes": BOAS_QUESTOES + ((0, "P?", ("a", "b", "c"), 0, "x"),)},
            "certa 4": {"questoes": BOAS_QUESTOES + ((0, "P?", ("a", "b", "c", "d"), 4, "x"),)},
            "certa -1": {"questoes": BOAS_QUESTOES + ((0, "P?", ("a", "b", "c", "d"), -1, "x"),)},
            "certa verdadeiro": {"questoes": BOAS_QUESTOES + ((0, "P?", ("a", "b", "c", "d"), True, "x"),)},
            "certa em texto": {"questoes": BOAS_QUESTOES + ((0, "P?", ("a", "b", "c", "d"), "1", "x"),)},
            "domínio fora": {"questoes": BOAS_QUESTOES + ((2, "P?", ("a", "b", "c", "d"), 0, "x"),)},
            "domínio negativo": {"questoes": BOAS_QUESTOES + ((-1, "P?", ("a", "b", "c", "d"), 0, "x"),)},
            "domínio verdadeiro": {"questoes": BOAS_QUESTOES + ((True, "P?", ("a", "b", "c", "d"), 0, "x"),)},
            "enunciado vazio": {"questoes": BOAS_QUESTOES + ((0, "  ", ("a", "b", "c", "d"), 0, "x"),)},
            "alternativa vazia": {"questoes": BOAS_QUESTOES + ((0, "P?", ("a", "", "c", "d"), 0, "x"),)},
            "sem porquê": {"questoes": BOAS_QUESTOES + ((0, "P?", ("a", "b", "c", "d"), 0, None),)},
            "questão com 4 partes": {"questoes": BOAS_QUESTOES + ((0, "P?", ("a", "b", "c", "d"), 0),)},
            "alternativas que não são lista": {"questoes": BOAS_QUESTOES + ((0, "P?", 5, 0, "x"),)},
        }
        for nome, mudanca in defeitos.items():
            with self.subTest(nome), so_o_banco(**mudanca):
                self.assertEqual(simulado.certificacoes(), ())
                with self.assertRaises(ValueError):
                    simulado.certificacao("fake")
        with self.subTest("banco sem uma das chaves"), so_o_banco():
            sys.modules["modules.cert_fake"].CERTIFICACAO.pop("questoes")
            self.assertEqual(simulado.certificacoes(), ())

    def test_so_importa_banco_que_esta_na_lista(self):
        with mock.patch.object(simulado.importlib, "import_module", side_effect=AssertionError("importou à toa")):
            for ruim in ("", "nada", "../cert", "ITIL4", "linux_essentials ", None, 3, True, ["itil4"]):
                with self.assertRaises(ValueError, msg=repr(ruim)):
                    simulado.certificacao(ruim)


class TestMontagem(unittest.TestCase):
    def test_o_tamanho_da_prova_e_o_limite_de_tempo(self):
        for c in simulado.certificacoes():
            for q in simulado.QUANTIDADES:
                prova = simulado.montar(c.id, 1, q)
                self.assertEqual((len(prova.itens), prova.limite), (q, q * 90), (c.id, q))
                self.assertEqual(len({i.questao.id for i in prova.itens}), q, "questão repetida")
                self.assertEqual((prova.cert.id, prova.semente, prova.dominio), (c.id, 1, None))
        self.assertEqual(simulado.QUANTIDADES, (10, 20, 40))
        self.assertEqual(simulado.SEGUNDOS_POR_QUESTAO, 90)

    def test_a_mesma_semente_da_a_mesma_prova_e_outra_semente_outra_prova(self):
        for c in simulado.certificacoes():
            for q in simulado.QUANTIDADES:
                self.assertEqual(simulado.montar(c.id, 5, q), simulado.montar(c.id, 5, q), (c.id, q))
                ordem = lambda s: [(i.questao.id, i.ordem) for i in simulado.montar(c.id, s, q).itens]  # noqa: E731
                self.assertNotEqual(ordem(5), ordem(6), (c.id, q))

    def test_as_alternativas_sao_embaralhadas_sem_perder_nem_trocar_a_certa(self):
        for c in simulado.certificacoes():
            prova = simulado.montar(c.id, 9, 40)
            for item in prova.itens:
                q = item.questao
                self.assertEqual(sorted(item.textos), sorted(q.alternativas))
                self.assertEqual(item.textos[item.certa], q.alternativas[q.certa])
            self.assertTrue(any(i.ordem != (0, 1, 2, 3) for i in prova.itens), "nada foi embaralhado")

    def test_a_certa_cai_em_todas_as_letras_e_nenhuma_passa_de_30_por_cento(self):
        for c in simulado.certificacoes():
            for q in simulado.QUANTIDADES:
                for semente in range(8):
                    contagem = collections.Counter(i.certa for i in simulado.montar(c.id, semente, q).itens)
                    self.assertEqual(set(contagem), {0, 1, 2, 3}, (c.id, q, semente))
                    self.assertLessEqual(max(contagem.values()) * 10, q * 3, (c.id, q, semente, contagem))

    def test_prova_de_um_dominio_so_tem_questoes_dele_e_nunca_passa_do_que_ele_tem(self):
        for c in simulado.certificacoes():
            for dominio in c.dominios:
                tem = sum(q.dominio == dominio for q in c.questoes)
                for q in simulado.QUANTIDADES:
                    prova = simulado.montar(c.id, 2, q, dominio)
                    self.assertEqual(len(prova.itens), min(q, tem), (c.id, dominio, q))
                    self.assertEqual({i.questao.dominio for i in prova.itens}, {dominio})
                    self.assertEqual(simulado.tamanho_da_prova(c.id, q, dominio), min(q, tem))
                    self.assertEqual((prova.dominio, prova.limite), (dominio, min(q, tem) * 90))
                    contagem = collections.Counter(i.certa for i in prova.itens)
                    self.assertLessEqual(max(contagem.values()), -(-len(prova.itens) // 4))  # A certa se espalha também nas provas pequenas

    def test_prova_de_40_tem_o_banco_inteiro(self):
        for c in simulado.certificacoes():
            self.assertEqual({i.questao.id for i in simulado.montar(c.id, 4, 40).itens}, {q.id for q in c.questoes})

    def test_dados_que_nao_fazem_sentido_dao_erro(self):
        for semente in (-1, "3", 1.5, True, None, [1]):
            with self.assertRaises(ValueError, msg=repr(semente)):
                simulado.montar(LINUX, semente, 10)
        for quantidade in (0, 5, 15, 41, "10", 10.0, True, None):
            with self.assertRaises(ValueError, msg=repr(quantidade)):
                simulado.montar(LINUX, 1, quantidade)
            with self.assertRaises(ValueError, msg=repr(quantidade)):
                simulado.tamanho_da_prova(LINUX, quantidade)
        for dominio in ("", "Cozinha", 3, ["x"]):
            with self.assertRaises(ValueError, msg=repr(dominio)):
                simulado.montar(LINUX, 1, 10, dominio)
        for cert_id in ("", "nada", None, 3, True):
            with self.assertRaises(ValueError, msg=repr(cert_id)):
                simulado.montar(cert_id, 1, 10)
        self.assertEqual(len(simulado.montar(LINUX, 0, 10).itens), 10)  # A semente 0 vale

    def test_certificacao_devolve_o_banco_certo(self):
        c = simulado.certificacao(LINUX)
        self.assertEqual((c.id, c.nome), (LINUX, "LPI Linux Essentials"))
        self.assertEqual(len(c.questoes), 40)
        self.assertEqual(c.dominios, tuple(dados_do_banco(LINUX)["dominios"]))
        self.assertEqual([q.alternativas for q in c.questoes], [tuple(q[2]) for q in dados_do_banco(LINUX)["questoes"]])


class TestCorrecao(unittest.TestCase):
    def test_toda_certa_vale_100_e_nada_para_revisar(self):
        for cert_id in MEUS_BANCOS:
            r = resultado_com(10, cert_id=cert_id)
            self.assertEqual((r.nota, r.acertos, r.em_branco, r.total, r.erradas, r.revisar), (100, 10, 0, 10, (), ()))
            self.assertEqual((r.cert, r.nome), (cert_id, simulado.certificacao(cert_id).nome))
            self.assertTrue(all(nota == 100 and a == n for _, a, n, nota in r.por_dominio))
            self.assertEqual(sum(n for _, _, n, _ in r.por_dominio), 10)

    def test_toda_errada_vale_zero_e_cada_erro_traz_o_que_a_pessoa_precisa(self):
        prova = simulado.montar(LINUX, 2, 20)
        marcadas = respostas(prova, 0)
        r = simulado.corrigir(prova, marcadas, 90)
        self.assertEqual((r.nota, r.acertos, r.em_branco, len(r.erradas), r.segundos, r.limite), (0, 0, 0, 20, 90, 1800))
        for numero, (e, item, marcada) in enumerate(zip(r.erradas, prova.itens, marcadas), 1):
            self.assertEqual((e.numero, e.dominio, e.enunciado, e.alternativas), (numero, item.questao.dominio, item.questao.enunciado, item.textos))
            self.assertEqual((e.escolhida, e.certa, e.porque), (marcada, item.certa, item.questao.porque))

    def test_em_branco_conta_como_erro_e_aparece_como_em_branco(self):
        prova = simulado.montar(LINUX, 2, 10)
        r = simulado.corrigir(prova, [prova.itens[0].certa] + [None] * 9)
        self.assertEqual((r.nota, r.acertos, r.em_branco, len(r.erradas)), (10, 1, 9, 9))
        self.assertTrue(all(e.escolhida is None for e in r.erradas))
        tudo = simulado.corrigir(prova, [None] * 10)
        self.assertEqual((tudo.nota, tudo.em_branco), (0, 10))

    def test_a_nota_arredonda_para_cima_na_metade(self):
        prova = simulado.montar(LINUX, 1, 40)
        for certas, nota in ((0, 0), (1, 3), (3, 8), (13, 33), (30, 75), (37, 93), (39, 98), (40, 100)):  # 1 de 40 = 2,5 e 3 de 40 = 7,5
            self.assertEqual(simulado.corrigir(prova, respostas(prova, certas)).nota, nota, certas)
        prova = simulado.montar(LINUX, 1, 20)
        for certas, nota in ((1, 5), (13, 65), (19, 95)):
            self.assertEqual(simulado.corrigir(prova, respostas(prova, certas)).nota, nota, certas)

    def test_a_nota_por_dominio_vem_na_ordem_do_banco_e_so_dos_dominios_que_cairam(self):
        for c in simulado.certificacoes():
            r = simulado.corrigir(simulado.montar(c.id, 3, 10), [None] * 10)
            nomes = [d for d, *_ in r.por_dominio]
            self.assertEqual(nomes, [d for d in c.dominios if d in nomes], c.id)
            self.assertEqual(sum(n for _, _, n, _ in r.por_dominio), 10)
        dominio = simulado.certificacao(LINUX).dominios[1]
        prova = simulado.montar(LINUX, 3, 10, dominio)
        self.assertEqual([d for d, *_ in simulado.corrigir(prova, [None] * len(prova.itens)).por_dominio], [dominio])

    def test_a_nota_por_dominio_confere_com_as_questoes(self):
        prova = prova_de_mentira((4, 5, 6))
        r = simulado.corrigir(prova, erros_por_dominio(prova, (1, 0, 3)))
        self.assertEqual(r.por_dominio, (("Domínio A", 3, 4, 75), ("Domínio B", 5, 5, 100), ("Domínio C", 3, 6, 50)))
        self.assertEqual((r.acertos, r.total, r.nota), (11, 15, 73))

    def test_revise_isto_pega_so_os_mais_fracos_com_erro_e_no_maximo_3(self):
        prova = prova_de_mentira((4, 5, 6, 5, 8))
        r = simulado.corrigir(prova, erros_por_dominio(prova, (1, 2, 3, 0, 4)))  # Notas: 75, 60, 50, 100, 50
        self.assertEqual([(x.dominio, x.erros, x.total, x.nota) for x in r.revisar], [("Domínio E", 4, 8, 50), ("Domínio C", 3, 6, 50), ("Domínio B", 2, 5, 60)])
        self.assertEqual(simulado.MAX_REVISAR, 3)
        self.assertNotIn("Domínio D", [x.dominio for x in r.revisar])  # Domínio sem erro nunca entra
        poucos = simulado.corrigir(prova, erros_por_dominio(prova, (0, 0, 1, 0, 0)))
        self.assertEqual([x.dominio for x in poucos.revisar], ["Domínio C"])

    def test_no_empate_vale_quem_errou_mais_e_depois_a_ordem_do_banco(self):
        prova = prova_de_mentira((4, 8, 6, 6, 5))
        r = simulado.corrigir(prova, erros_por_dominio(prova, (2, 4, 3, 3, 0)))  # Os quatro com nota 50
        self.assertEqual([x.dominio for x in r.revisar], ["Domínio B", "Domínio C", "Domínio D"])

    def test_o_tempo_nunca_fica_negativo_e_vira_inteiro(self):
        prova = simulado.montar(LINUX, 1, 10)
        self.assertEqual(simulado.corrigir(prova, [None] * 10, -5).segundos, 0)
        self.assertEqual(simulado.corrigir(prova, [None] * 10, 125.7).segundos, 125)

    def test_respostas_que_nao_combinam_com_a_prova_dao_erro(self):
        prova = simulado.montar(LINUX, 1, 10)
        for ruim in ([0] * 9, [0] * 11, [4] * 10, [-1] * 10, [True] * 10, ["1"] * 10, [1.0] * 10, [None] * 9 + [9]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                simulado.corrigir(prova, ruim)


class TestTextos(unittest.TestCase):
    def test_relogio_e_duracao(self):
        self.assertEqual([simulado.relogio(s) for s in (1800, 59, 0, -3, 3600)], ["30:00", "00:59", "00:00", "00:00", "60:00"])
        self.assertEqual([simulado.duracao(s) for s in (0, 59, 125, 1800, 3600, 86400)], ["0 s", "59 s", "2 min 05 s", "30 min 00 s", "1 h 00 min", "24 h 00 min"])
        self.assertEqual(simulado.limite_segundos(20), 1800)

    def test_os_avisos_dizem_o_que_a_brief_manda_e_nunca_falam_em_aprovacao(self):
        for aviso in (simulado.AVISO, simulado.AVISO_CURTO):
            self.assertIn("treino", aviso)
            self.assertIn("não medem" if aviso is simulado.AVISO else "não mede", aviso)
            self.assertIn("prova de verdade", aviso)
            self.assertIn("muda de versão", aviso)
            self.assertIn("guia de objetivos oficial", aviso)
        self.assertIn("só uma referência", simulado.AVISO)
        for texto in (simulado.AVISO, simulado.AVISO_CURTO, simulado.DICA_DE_ESTUDO, simulado.TITULO, simulado.TODOS, celular.RESUMO):
            self.assertIsNone(FALA_DE_APROVACAO.search(texto), texto)

    def test_linha_de_revisao(self):
        self.assertEqual(simulado.linha_de_revisao(simulado.Revisar("Redes", 1, 5, 80)), "Redes: 1 erro em 5 questões (nota 80)")
        self.assertEqual(simulado.linha_de_revisao(simulado.Revisar("Redes", 3, 1, 0)), "Redes: 3 erros em 1 questão (nota 0)")

    def test_texto_para_copiar_tem_nota_tempo_dominios_revise_isto_e_as_erradas(self):
        r = resultado_com(7, quantidade=10, semente=7, segundos=125)
        texto = simulado.texto_do_resultado(r, AGORA)
        linhas = texto.split("\n")
        self.assertEqual(linhas[0], "Simulado de certificação — LPI Linux Essentials — 30/12/2026 09:05")
        self.assertEqual(linhas[1], "Nota: 70 de 100 (7 de 10 questões certas)")
        self.assertEqual(linhas[2], "Tempo: 2 min 05 s (limite da prova: 15 min 00 s)")
        self.assertEqual(linhas[3], simulado.AVISO_CURTO)
        for dominio, acertos, total, nota in r.por_dominio:
            self.assertIn(f"- {dominio}: {acertos} de {total} ({nota})", linhas)
        self.assertIn("Revise isto:", linhas)
        for x in r.revisar:
            self.assertIn(f"- {simulado.linha_de_revisao(x)}", linhas)
        self.assertIn(simulado.DICA_DE_ESTUDO, linhas)
        self.assertIn("Questões erradas:", linhas)
        for e in r.erradas:
            self.assertIn(simulado.texto_da_errada(e), texto)
        self.assertIn("   Por quê: ", texto)
        self.assertIsNone(FALA_DE_APROVACAO.search(texto.split("Questões erradas:")[0]))

    def test_texto_de_prova_perfeita_nao_tem_revise_nem_erradas_e_o_em_branco_aparece(self):
        perfeita = simulado.texto_do_resultado(resultado_com(10), AGORA)
        self.assertNotIn("Revise isto", perfeita)
        self.assertNotIn("Questões erradas", perfeita)
        prova = simulado.montar(LINUX, 1, 10)
        self.assertIn("Nota: 10 de 100 (1 de 10 questões certas, 9 em branco)", simulado.texto_do_resultado(simulado.corrigir(prova, [prova.itens[0].certa] + [None] * 9), AGORA))

    def test_o_limite_de_letras_corta_so_as_ultimas_erradas_e_avisa(self):
        r = resultado_com(0, quantidade=40)
        inteiro = simulado.texto_do_resultado(r, AGORA)
        self.assertGreater(len(inteiro), 6000)
        for limite in (4000, 6000, 20000):
            texto = simulado.texto_do_resultado(r, AGORA, limite=limite)
            self.assertLessEqual(len(texto), limite)
            if len(inteiro) > limite:
                faltam = re.search(r"\(Mais (\d+) questões erradas não couberam aqui\.\)$", texto)
                self.assertTrue(faltam, texto[-100:])
                couberam = texto.count("   Por quê: ")
                self.assertEqual(couberam + int(faltam.group(1)), 40)
                self.assertTrue(texto.startswith(inteiro[:500]))  # O começo é o mesmo: só as últimas ficam de fora
        self.assertEqual(simulado.texto_do_resultado(r, AGORA, limite=10 ** 6), inteiro)  # Com folga de sobra, nada é cortado


class TestHistorico(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def chave(self, cert_id):
        return f"simulado_certificacao:{cert_id}:historico"

    def test_sem_prova_o_historico_vem_vazio(self):
        for c in simulado.certificacoes():
            self.assertEqual(simulado.historico(c.id), {"provas": [], "melhor": None}, c.id)
        self.assertEqual(simulado.texto_da_evolucao(simulado.historico(LINUX)), "Você ainda não fez nenhuma prova.")
        self.assertEqual(simulado.linhas_do_historico(simulado.historico(LINUX)), [])

    def test_cada_certificacao_tem_o_seu_historico_no_banco_do_app(self):
        novo = simulado.registrar(resultado_com(7, cert_id=LINUX), agora=AGORA)
        self.assertEqual(novo["melhor"], 70)
        self.assertEqual(json.loads(cand_db.meta_obter(self.chave(LINUX))), novo)
        self.assertIsNone(cand_db.meta_obter(self.chave("itil4")))
        self.assertEqual(simulado.historico("itil4"), {"provas": [], "melhor": None})  # A prova de Linux não aparece no ITIL
        simulado.registrar(resultado_com(9, cert_id="itil4"), agora=AGORA)
        self.assertEqual([p["nota"] for p in simulado.historico(LINUX)["provas"]], [70])
        self.assertEqual([p["nota"] for p in simulado.historico("itil4")["provas"]], [90])
        prova = simulado.historico(LINUX)["provas"][0]
        self.assertEqual((prova["data"], prova["questoes"], prova["nota"]), ("2026-12-30 09:05", 10, 70))
        self.assertEqual(set(prova["areas"]), {d for d, *_ in resultado_com(7).por_dominio})
        self.assertNotIn("chave", prova)

    def test_guarda_so_as_10_ultimas_e_a_melhor_nota_fica_mesmo_depois_de_sair_da_lista(self):
        notas = [100, 20, 30, 40, 50, 60, 70, 80, 90, 10, 20, 30]
        for n, nota in enumerate(notas):
            simulado.registrar(resultado_com(nota // 10), agora=datetime(2026, 12, 1 + n, 8, 0))
        hist = simulado.historico(LINUX)
        self.assertEqual([p["nota"] for p in hist["provas"]], notas[-10:])
        self.assertEqual(hist["melhor"], 100)  # A prova de 100 já saiu das 10, a nota fica
        self.assertEqual(simulado.MAX_PROVAS, 10)

    def test_prova_toda_em_branco_nao_entra(self):
        prova = simulado.montar(LINUX, 1, 10)
        self.assertIsNone(simulado.registrar(simulado.corrigir(prova, [None] * 10)))
        self.assertIsNone(cand_db.meta_obter(self.chave(LINUX)))

    def test_a_mesma_chave_nao_grava_duas_vezes(self):
        r = resultado_com(6)
        simulado.registrar(r, chave="5-1000")
        igual = simulado.registrar(r, chave="5-1000")
        self.assertEqual(len(igual["provas"]), 1)
        self.assertEqual(len(simulado.historico(LINUX)["provas"]), 1)
        simulado.registrar(r, chave="5-1001")
        simulado.registrar(r)  # Sem chave sempre entra
        self.assertEqual(len(simulado.historico(LINUX)["provas"]), 3)
        self.assertEqual(simulado.historico(LINUX)["provas"][0]["chave"], "5-1000")

    def test_texto_da_evolucao_e_linhas_do_historico(self):
        simulado.registrar(resultado_com(5), agora=datetime(2026, 12, 20, 8, 0))
        self.assertEqual(simulado.texto_da_evolucao(simulado.historico(LINUX)), "Sua primeira prova: 50. Melhor nota: 50.")
        simulado.registrar(resultado_com(8), agora=datetime(2026, 12, 21, 9, 30))
        hist = simulado.historico(LINUX)
        self.assertEqual(simulado.texto_da_evolucao(hist), "Sua média nas últimas 2 provas: 65. A última foi 30 pontos acima da anterior. Melhor nota: 80.")
        linhas = simulado.linhas_do_historico(hist)
        self.assertEqual([l[:3] for l in linhas], [("21/12 09:30", 10, 80), ("20/12 08:00", 10, 50)])  # A mais nova primeiro
        for l in linhas:
            self.assertIn(l[3], simulado.certificacao(LINUX).dominios)  # O domínio em que foi pior
        self.assertEqual(simulado.media_ultimas(3, hist), (65, 2))

    def test_registro_estragado_e_ignorado_e_a_proxima_gravacao_conserta(self):
        valida = {"data": "2026-12-01 08:00", "questoes": 10, "nota": 90, "areas": {"Redes": 90}}
        for lixo in ("lixo", "[]", "null", "5", '{"provas": 5}', '{"provas": [1, null, {"nota": "x"}], "melhor": "alto"}'):
            cand_db.meta_salvar(self.chave(LINUX), lixo)
            self.assertEqual(simulado.historico(LINUX), {"provas": [], "melhor": None}, lixo)
        cand_db.meta_salvar(self.chave(LINUX), json.dumps({"provas": [valida, {"nota": 120, "data": "x", "questoes": 1, "areas": {}}, {"nota": True}], "melhor": 95}))
        self.assertEqual(simulado.historico(LINUX), {"provas": [valida], "melhor": 95})
        cand_db.meta_salvar(self.chave(LINUX), "lixo")
        simulado.registrar(resultado_com(7))
        self.assertEqual([p["nota"] for p in simulado.historico(LINUX)["provas"]], [70])

    def test_certificacao_que_nao_existe_da_erro(self):
        for ruim in ("", "nada", None, 3, "../x"):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                simulado.historico(ruim)
        r = resultado_com(7)
        with self.assertRaises(ValueError):
            simulado.registrar(r._replace(cert="nada"))
        self.assertIsNone(cand_db.meta_obter(self.chave("nada")))

    def test_prova_de_um_dominio_tambem_entra_no_historico_da_certificacao(self):
        dominio = simulado.certificacao(LINUX).dominios[2]
        simulado.registrar(resultado_com(9, quantidade=10, dominio=dominio))
        (prova,) = simulado.historico(LINUX)["provas"]
        self.assertEqual((prova["questoes"], set(prova["areas"])), (9, {dominio}))


def escondendo(criar):
    """Faz o diálogo sair da tela assim que é criado: ninguém joga em tela cheia e vê uma janela surgir."""
    def criar_escondido(*args, **kwargs):
        dialogo = criar(*args, **kwargs)
        dialogo.withdraw()
        return dialogo
    return criar_escondido


class RelogioFalso:
    """O tempo da prova só passa quando o teste manda."""
    def __init__(self):
        self.agora = 1000.0

    def __call__(self):
        return self.agora


def textos_da(widget):
    """Todo texto de rótulo e botão dentro de um widget."""
    saida = []
    for filho in widget.winfo_children():
        try:
            saida.append(str(filho.cget("text")))
        except Exception:  # Widget sem texto (quadro, tabela)
            pass
        saida += textos_da(filho)
    return saida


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
        self.relogio = RelogioFalso()
        self.copiado = []  # O que a janela mandou para a área de transferência: a do usuário nunca é tocada

        def limpar(janela, **_):
            self.copiado.clear()

        def acrescentar(janela, texto, **_):
            self.copiado.append(texto)

        for alvo in (mock.patch.object(tema, "criar_dialogo", escondendo(tema.criar_dialogo)), mock.patch.object(gui, "_relogio", self.relogio),
                     mock.patch.object(tkinter.Misc, "clipboard_clear", limpar), mock.patch.object(tkinter.Misc, "clipboard_append", acrescentar)):
            alvo.start()
            self.addCleanup(alvo.stop)

    def abrir(self):
        refs = gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())
        return refs

    def telas_visiveis(self, refs):
        return [nome for nome, tela in refs["telas"].items() if tela.winfo_manager()]

    def comecar(self, refs, cert_id=LINUX, semente=5, quantidade=20, dominio=""):
        refs["escolher"](quantidade, dominio, cert_id)
        refs["comecar"](semente=semente)
        return simulado.montar(cert_id, semente, quantidade, dominio or None)

    def marcar(self, refs, prova, certas):
        """Clica na alternativa certa das `certas` primeiras questões e em uma errada nas outras, como a pessoa faria."""
        for n, item in enumerate(prova.itens):
            refs["ir_para"](n)
            refs["alternativas"][item.certa if n < certas else (item.certa + 1) % 4].invoke()

    def test_abre_escondida_na_escolha_com_20_questoes_todos_os_dominios_e_sem_historico(self):
        refs = self.abrir()
        primeira = simulado.certificacoes()[0]
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        self.assertEqual(refs["dialogo"].title(), "🏅 Simulado de certificação")
        self.assertEqual(self.telas_visiveis(refs), ["escolha"])
        self.assertEqual((refs["cert"].get(), refs["quantidade"].get(), refs["dominio"].get()), (primeira.nome, "20", "Todos os domínios"))
        self.assertEqual(refs["para_quem"].cget("text"), primeira.para_quem)
        self.assertEqual(refs["resumo"].cget("text"), "20 questões • tempo: 30 min 00 s")
        self.assertEqual(refs["evolucao"].cget("text"), "Você ainda não fez nenhuma prova.")
        self.assertEqual(refs["tabela_historico"].get_children(), ())
        self.assertEqual(refs["botao_comecar"].cget("state"), "normal")
        self.assertTrue(refs["dialogo"].bind("<Escape>"))

    def test_a_escolha_diz_que_a_nota_nao_mede_a_prova_de_verdade(self):
        refs = self.abrir()
        todos = " ".join(textos_da(refs["telas"]["escolha"]))
        self.assertIn(simulado.AVISO, todos)
        for parte in ("não são as da prova de verdade", "só uma referência", "muda de versão", "guia de objetivos oficial"):
            self.assertIn(parte, todos)
        self.assertIsNone(FALA_DE_APROVACAO.search(todos))

    def test_trocar_de_certificacao_muda_dominios_para_quem_resumo_e_historico(self):
        refs = self.abrir()
        a, b = simulado.certificacao(LINUX), simulado.certificacao("itil4")
        simulado.registrar(resultado_com(7, cert_id=LINUX), agora=AGORA)
        refs["escolher"](cert_id=LINUX)
        self.assertEqual(refs["cert"].get(), a.nome)
        self.assertEqual(refs["dominio"].cget("values"), [simulado.TODOS, *a.dominios])
        self.assertEqual(refs["para_quem"].cget("text"), a.para_quem)
        self.assertEqual(len(refs["tabela_historico"].get_children()), 1)
        self.assertIn("Sua primeira prova: 70.", refs["evolucao"].cget("text"))
        refs["escolher"](20, a.dominios[1])  # Um domínio escolhido não passa para a outra certificação
        refs["escolher"](cert_id="itil4")
        self.assertEqual((refs["cert"].get(), refs["dominio"].get()), (b.nome, simulado.TODOS))
        self.assertEqual(refs["dominio"].cget("values"), [simulado.TODOS, *b.dominios])
        self.assertEqual(refs["para_quem"].cget("text"), b.para_quem)
        self.assertEqual(refs["tabela_historico"].get_children(), ())
        self.assertEqual(refs["evolucao"].cget("text"), "Você ainda não fez nenhuma prova.")
        refs["cert"].set(a.nome)  # Como no menu: o menu muda o valor e chama a troca
        refs["trocar"]()
        (linha,) = refs["tabela_historico"].get_children()
        self.assertEqual(str(refs["tabela_historico"].item(linha, "values")[2]), "70")  # A nota da prova de Linux

    def test_o_resumo_acompanha_a_quantidade_e_o_dominio(self):
        refs = self.abrir()
        refs["escolher"](40, cert_id=LINUX)
        self.assertEqual(refs["resumo"].cget("text"), "40 questões • tempo: 1 h 00 min")
        dominio = simulado.certificacao(LINUX).dominios[0]
        total = sum(q.dominio == dominio for q in simulado.certificacao(LINUX).questoes)  # 8 questões, menos que as 10 da menor prova

        def esperado(pedidas):
            n = min(pedidas, total)
            return f"{n} questões • tempo: {simulado.duracao(n * 90)}" + (f"\nEsse domínio tem só {n} questões, então a prova dele fica com {n}." if n < pedidas else "")

        for pedidas in (40, 20, 10):
            refs["escolher"](pedidas, dominio)
            self.assertEqual(refs["resumo"].cget("text"), esperado(pedidas), pedidas)
        self.assertEqual(refs["resumo"].cget("text"), "8 questões • tempo: 12 min 00 s\nEsse domínio tem só 8 questões, então a prova dele fica com 8.")
        refs["escolher"](10, "")
        self.assertEqual((refs["dominio"].get(), refs["resumo"].cget("text")), ("Todos os domínios", "10 questões • tempo: 15 min 00 s"))

    def test_a_semente_do_campo_vale_e_semente_ruim_avisa_sem_comecar(self):
        refs = self.abrir()
        refs["escolher"](10, cert_id=LINUX)
        for ruim in ("abc", "12x", "-5", "1.5", "1" * 10, "²", "1 2"):  # Só números, até 9
            refs["semente"].delete(0, "end")
            refs["semente"].insert(0, ruim)
            refs["comecar"]()
            self.assertEqual((self.telas_visiveis(refs), refs["estado"]["prova"]), (["escolha"], None), ruim)
            self.assertIn("A semente só tem números", refs["aviso_escolha"].cget("text"))
        maior = 10 ** 9 - 1
        refs["semente"].delete(0, "end")
        refs["semente"].insert(0, f" {maior} ")
        refs["comecar"]()
        self.assertEqual(refs["estado"]["prova"], simulado.montar(LINUX, maior, 10))
        self.assertEqual((self.telas_visiveis(refs), refs["aviso_escolha"].cget("text")), (["prova"], ""))
        self.assertEqual(refs["enunciado"].cget("text"), simulado.montar(LINUX, maior, 10).itens[0].questao.enunciado)
        refs["nova_prova"]()
        refs["semente"].delete(0, "end")
        refs["semente"].insert(0, "0")  # A semente 0 vale
        refs["comecar"]()
        self.assertEqual(refs["estado"]["prova"], simulado.montar(LINUX, 0, 10))

    def test_sem_semente_a_prova_e_sorteada_e_a_semente_sorteada_vai_para_a_correcao(self):
        refs = self.abrir()
        refs["escolher"](10, cert_id=LINUX)
        with mock.patch.object(gui.random, "randrange", return_value=77) as sorteio:
            refs["comecar"]()
        sorteio.assert_called_once_with(10 ** 9)
        self.assertEqual(refs["estado"]["prova"], simulado.montar(LINUX, 77, 10))
        refs["botao_entregar"].invoke()
        refs["botao_entregar"].invoke()
        self.assertIn("semente: 77", refs["detalhe"].cget("text"))  # Para refazer a mesma prova

    def test_comecar_mostra_a_primeira_questao_as_4_alternativas_e_o_relogio(self):
        refs = self.abrir()
        item = self.comecar(refs).itens[0]
        self.assertEqual(self.telas_visiveis(refs), ["prova"])
        self.assertEqual(refs["cabecalho"].cget("text"), f"Questão 1 de 20   •   {item.questao.dominio}")
        self.assertEqual(refs["enunciado"].cget("text"), item.questao.enunciado)
        self.assertEqual([" ".join(r.cget("text").split()) for r in refs["alternativas"]], [f"{'ABCD'[p]}) {x}" for p, x in enumerate(item.textos)])
        self.assertEqual(refs["relogio"].cget("text"), "30:00")
        self.assertEqual(refs["contagem"].cget("text"), "0 de 20")
        self.assertEqual(len(refs["numeros"]), 20)
        self.assertEqual((refs["botao_anterior"].cget("state"), refs["botao_proxima"].cget("state")), ("disabled", "normal"))
        self.assertEqual(refs["marcada"].get(), -1)
        self.assertIsNotNone(refs["estado"]["depois"])  # O relógio está rodando

    def test_marcar_guarda_a_resposta_pinta_o_painel_e_a_marca_volta_ao_voltar_na_questao(self):
        refs = self.abrir()
        self.comecar(refs)
        refs["alternativas"][2].invoke()
        self.assertEqual((refs["estado"]["respostas"][0], refs["marcada"].get(), refs["contagem"].cget("text")), (2, 2, "1 de 20"))
        self.assertEqual(tuple(refs["numeros"][0].cget("fg_color")), tema.cor_par("selecao"))
        self.assertEqual(refs["numeros"][1].cget("fg_color"), "transparent")
        refs["alternativas"][1].invoke()  # Trocou de ideia
        self.assertEqual((refs["estado"]["respostas"][0], refs["contagem"].cget("text")), (1, "1 de 20"))
        refs["botao_proxima"].invoke()
        self.assertEqual((refs["marcada"].get(), refs["estado"]["atual"]), (-1, 1))
        refs["botao_anterior"].invoke()
        self.assertEqual(refs["marcada"].get(), 1)

    def test_pular_pelo_painel_e_nunca_sair_da_prova(self):
        refs = self.abrir()
        self.comecar(refs)
        refs["numeros"][19].invoke()
        self.assertIn("Questão 20 de 20", refs["cabecalho"].cget("text"))
        self.assertEqual((refs["botao_anterior"].cget("state"), refs["botao_proxima"].cget("state")), ("normal", "disabled"))
        for fora in (-1, 20, 99):
            refs["ir_para"](fora)
        self.assertEqual(refs["estado"]["atual"], 19)
        self.assertEqual((refs["numeros"][19].cget("border_width"), refs["numeros"][0].cget("border_width")), (3, 1))  # A questão de agora tem a borda grossa

    def test_o_relogio_conta_pelo_relogio_e_muda_de_cor_perto_do_fim(self):
        refs = self.abrir()
        self.comecar(refs)
        for passou, texto, cor in ((100, "28:20", "texto"), (1500, "05:00", "aviso"), (1741, "00:59", "erro")):
            self.relogio.agora = 1000.0 + passou
            refs["tique"]()
            self.assertEqual(refs["relogio"].cget("text"), texto)
            self.assertEqual(tuple(refs["relogio"].cget("text_color")), tema.cor_par(cor), texto)
            self.assertIsNotNone(refs["estado"]["depois"])  # Marcou o próximo toque

    def test_no_zero_a_prova_e_entregue_sozinha_com_o_que_estava_marcado(self):
        refs = self.abrir()
        prova = self.comecar(refs, quantidade=10)
        refs["alternativas"][prova.itens[0].certa].invoke()
        self.relogio.agora += 900
        refs["tique"]()
        self.assertEqual(self.telas_visiveis(refs), ["correcao"])
        r = refs["estado"]["resultado"]
        self.assertEqual((r.acertos, r.em_branco, r.segundos, r.limite), (1, 9, 900, 900))
        self.assertIn("o tempo acabou", refs["detalhe"].cget("text"))
        self.assertIsNone(refs["estado"]["depois"])  # Não marca mais nenhum toque
        refs["tique"]()
        refs["botao_entregar"].invoke()  # Depois de entregue, nada entrega de novo
        self.assertEqual(len(simulado.historico(LINUX)["provas"]), 1)

    def test_entregar_com_uma_questao_em_branco_pede_para_clicar_de_novo(self):
        refs = self.abrir()
        prova = self.comecar(refs, quantidade=10)
        for n in range(9):
            refs["ir_para"](n)
            refs["alternativas"][0].invoke()
        refs["botao_entregar"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["prova"])
        self.assertIn("Ainda há 1 questão sem resposta", refs["aviso"].cget("text"))
        self.relogio.agora += 5000  # O tempo gasto nunca passa do limite
        refs["botao_entregar"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["correcao"])
        r = refs["estado"]["resultado"]
        self.assertEqual((r.em_branco, r.segundos), (1, prova.limite))

    def test_responder_depois_do_aviso_desfaz_a_confirmacao(self):
        refs = self.abrir()
        self.comecar(refs, quantidade=10)
        refs["botao_entregar"].invoke()
        self.assertIn("Ainda há 10 questões sem resposta", refs["aviso"].cget("text"))
        refs["alternativas"][0].invoke()
        self.assertEqual(refs["aviso"].cget("text"), "")
        refs["botao_entregar"].invoke()  # Mudou o quadro: avisa de novo em vez de entregar
        self.assertEqual(self.telas_visiveis(refs), ["prova"])
        self.assertIn("Ainda há 9 questões sem resposta", refs["aviso"].cget("text"))
        refs["ir_para"](3)  # Andar pela prova também pede a confirmação outra vez
        refs["botao_entregar"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["prova"])
        refs["botao_entregar"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["correcao"])

    def test_correcao_mostra_nota_dominios_revise_e_erradas_e_guarda_no_historico(self):
        refs = self.abrir()
        prova = self.comecar(refs, semente=5, quantidade=20)
        self.marcar(refs, prova, 14)
        self.relogio.agora += 100
        refs["botao_entregar"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["correcao"])
        r = refs["estado"]["resultado"]
        self.assertEqual(r, simulado.corrigir(prova, respostas(prova, 14), 100))
        self.assertEqual(refs["nota"].cget("text"), "Nota 70 de 100")
        self.assertEqual(tuple(refs["nota"].cget("text_color")), tema.cor_par("sucesso"))
        self.assertEqual(refs["detalhe"].cget("text"), "LPI Linux Essentials  •  14 de 20 questões certas  •  tempo: 1 min 40 s de 30 min 00 s  •  semente: 5")
        self.assertEqual(refs["aviso_fim"].cget("text"), simulado.AVISO_CURTO)
        linhas = [tuple(map(str, refs["tabela_dominios"].item(i, "values"))) for i in refs["tabela_dominios"].get_children()]
        self.assertEqual(linhas, [(dominio, f"{acertos} de {total}", str(nota)) for dominio, acertos, total, nota in r.por_dominio])
        revisao = refs["caixa_revisao"].get("1.0", "end")
        for x in r.revisar:
            self.assertIn(simulado.linha_de_revisao(x), revisao)
        self.assertIn(simulado.DICA_DE_ESTUDO, revisao)
        erradas = refs["caixa_erradas"].get("1.0", "end")
        self.assertEqual(erradas.count("Por quê:"), 6)
        for e in r.erradas:
            self.assertIn(e.enunciado, erradas)
        self.assertEqual(refs["evolucao_fim"].cget("text"), "Sua primeira prova: 70. Melhor nota: 70.")
        self.assertEqual([p["nota"] for p in simulado.historico(LINUX)["provas"]], [70])
        refs["botao_entregar"].invoke()  # Um segundo clique no mesmo botão não grava a prova de novo
        self.assertEqual(len(simulado.historico(LINUX)["provas"]), 1)
        self.assertEqual(simulado.historico("itil4")["provas"], [])

    def test_nota_baixa_fica_vermelha_e_do_meio_amarela(self):
        for certas, cor in ((4, "erro"), (6, "aviso")):
            refs = self.abrir()
            self.marcar(refs, self.comecar(refs, quantidade=10), certas)
            refs["botao_entregar"].invoke()
            self.assertEqual(refs["nota"].cget("text"), f"Nota {certas * 10} de 100")
            self.assertEqual(tuple(refs["nota"].cget("text_color")), tema.cor_par(cor))
            refs["fechar"]()

    def test_prova_perfeita_nao_tem_o_que_revisar(self):
        refs = self.abrir()
        self.marcar(refs, self.comecar(refs, quantidade=10), 10)
        refs["botao_entregar"].invoke()  # Sem questão em branco: entrega no primeiro clique
        self.assertEqual(refs["nota"].cget("text"), "Nota 100 de 100")
        self.assertIn("Nenhum erro", refs["caixa_revisao"].get("1.0", "end"))
        self.assertNotIn(simulado.DICA_DE_ESTUDO, refs["caixa_revisao"].get("1.0", "end"))
        self.assertIn("Você acertou todas as questões.", refs["caixa_erradas"].get("1.0", "end"))
        self.assertEqual(refs["evolucao_fim"].cget("text"), "Sua primeira prova: 100. Melhor nota: 100.")
        tudo = " ".join(textos_da(refs["telas"]["correcao"])) + refs["caixa_revisao"].get("1.0", "end")
        self.assertIsNone(FALA_DE_APROVACAO.search(tudo))

    def test_prova_toda_em_branco_vale_zero_e_nao_entra_no_historico(self):
        refs = self.abrir()
        self.comecar(refs, quantidade=10)
        refs["botao_entregar"].invoke()
        refs["botao_entregar"].invoke()
        self.assertEqual(refs["nota"].cget("text"), "Nota 0 de 100")
        self.assertEqual(tuple(refs["nota"].cget("text_color")), tema.cor_par("erro"))
        self.assertIn("10 em branco", refs["detalhe"].cget("text"))
        self.assertIn("Prova toda em branco", refs["evolucao_fim"].cget("text"))
        self.assertEqual(simulado.historico(LINUX)["provas"], [])

    def test_prova_de_um_dominio_so_tem_perguntas_dele(self):
        refs = self.abrir()
        dominio = simulado.certificacao("itil4").dominios[3]
        prova = self.comecar(refs, cert_id="itil4", quantidade=40, dominio=dominio)
        self.assertEqual(len(prova.itens), 5)
        self.assertEqual(len(refs["numeros"]), 5)
        self.assertEqual(refs["relogio"].cget("text"), "07:30")
        for n in range(5):
            refs["ir_para"](n)
            self.assertTrue(refs["cabecalho"].cget("text").endswith(dominio))
        self.marcar(refs, prova, 5)
        refs["botao_entregar"].invoke()
        self.assertEqual([tuple(map(str, refs["tabela_dominios"].item(i, "values"))) for i in refs["tabela_dominios"].get_children()], [(dominio, "5 de 5", "100")])

    def test_copiar_o_resultado_manda_o_texto_para_a_area_de_transferencia_de_mentira(self):
        refs = self.abrir()
        self.marcar(refs, self.comecar(refs, quantidade=10), 6)
        refs["botao_entregar"].invoke()
        refs["botao_copiar"].invoke()
        (texto,) = self.copiado
        esperado = simulado.texto_do_resultado(refs["estado"]["resultado"])
        self.assertEqual(texto.split("\n", 1)[1], esperado.split("\n", 1)[1])  # A primeira linha traz a hora
        self.assertIn("Nota: 60 de 100", texto)
        self.assertIn("LPI Linux Essentials", texto.split("\n")[0])
        self.assertEqual(refs["copiado"].cget("text"), "✔ Resultado copiado.")

    def test_nova_prova_volta_para_a_escolha_com_o_historico_e_comeca_limpa(self):
        refs = self.abrir()
        self.marcar(refs, self.comecar(refs, quantidade=10), 6)
        refs["botao_entregar"].invoke()
        refs["botao_nova"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["escolha"])
        self.assertEqual(len(refs["tabela_historico"].get_children()), 1)
        self.assertIn("Sua primeira prova: 60.", refs["evolucao"].cget("text"))
        self.assertEqual((refs["quantidade"].get(), refs["cert"].get()), ("10", simulado.certificacao(LINUX).nome))  # Guarda a última escolha
        self.comecar(refs, semente=6, quantidade=20)
        self.assertEqual((refs["contagem"].cget("text"), refs["estado"]["entregue"], refs["marcada"].get()), ("0 de 20", False, -1))

    def test_o_historico_da_janela_e_de_uma_certificacao_so(self):
        refs = self.abrir()
        self.marcar(refs, self.comecar(refs, cert_id="itil4", quantidade=10), 8)
        refs["botao_entregar"].invoke()
        self.assertEqual(([p["nota"] for p in simulado.historico("itil4")["provas"]], simulado.historico(LINUX)["provas"]), ([80], []))
        refs["botao_nova"].invoke()
        self.assertEqual(len(refs["tabela_historico"].get_children()), 1)
        refs["escolher"](cert_id=LINUX)
        self.assertEqual(refs["tabela_historico"].get_children(), ())

    def test_esc_fora_da_prova_fecha_a_janela(self):
        refs = self.abrir()
        refs["esc"]()
        self.assertEqual(refs["dialogo"].winfo_exists(), 0)

    def test_esc_no_meio_da_prova_so_fecha_se_apertar_de_novo_em_3_segundos(self):
        refs = self.abrir()
        self.comecar(refs)
        refs["esc"]()
        self.assertEqual(refs["dialogo"].winfo_exists(), 1)
        self.assertIn("Aperte Esc de novo", refs["aviso"].cget("text"))
        self.relogio.agora += 10  # Passou do prazo: vale como o primeiro aperto outra vez
        refs["esc"]()
        self.assertEqual(refs["dialogo"].winfo_exists(), 1)
        self.relogio.agora += 2
        refs["esc"]()
        self.assertEqual(refs["dialogo"].winfo_exists(), 0)
        self.assertIsNone(refs["estado"]["depois"])  # O relógio parou junto

    def test_esc_depois_de_entregar_fecha_de_uma_vez_e_fechar_para_o_relogio(self):
        refs = self.abrir()
        self.marcar(refs, self.comecar(refs, quantidade=10), 10)
        refs["botao_entregar"].invoke()
        refs["esc"]()
        self.assertEqual(refs["dialogo"].winfo_exists(), 0)
        outra = self.abrir()
        self.comecar(outra)
        self.assertIsNotNone(outra["estado"]["depois"])
        outra["fechar"]()
        self.assertEqual((outra["dialogo"].winfo_exists(), outra["estado"]["depois"]), (0, None))

    def test_banco_ocupado_nao_derruba_a_janela(self):
        with mock.patch.object(simulado, "historico", side_effect=sqlite3.OperationalError("database is locked")):
            refs = self.abrir()
        self.assertEqual(refs["evolucao"].cget("text"), "Não consegui ler o histórico agora.")
        self.marcar(refs, self.comecar(refs, quantidade=10), 5)
        with mock.patch.object(simulado, "registrar", side_effect=sqlite3.OperationalError("database is locked")):
            refs["botao_entregar"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["correcao"])
        self.assertEqual(refs["nota"].cget("text"), "Nota 50 de 100")
        self.assertEqual(refs["evolucao_fim"].cget("text"), "Não consegui guardar esta prova no histórico agora.")

    def test_sem_nenhum_banco_a_janela_abre_e_nao_deixa_comecar(self):
        with mock.patch.object(simulado, "ORDEM", ("nao_existe",)):
            refs = self.abrir()
            self.assertEqual(refs["botao_comecar"].cget("state"), "disabled")
            self.assertEqual(refs["resumo"].cget("text"), "Nenhum banco de questões foi encontrado nesta instalação.")
            self.assertEqual((refs["cert"].get(), refs["evolucao"].cget("text"), refs["tabela_historico"].get_children()), (gui.SEM_BANCO, "", ()))
            refs["comecar"]()
            self.assertEqual((self.telas_visiveis(refs), refs["estado"]["prova"]), (["escolha"], None))

    def test_todas_as_questoes_de_todos_os_bancos_cabem_na_janela_sem_cortar_alternativa(self):
        refs = self.abrir()
        dialogo = refs["dialogo"]
        for c in simulado.certificacoes():
            self.comecar(refs, cert_id=c.id, quantidade=40)
            self.assertEqual(len(refs["estado"]["prova"].itens), 40)
            for n in range(40):
                refs["ir_para"](n)
                dialogo.update_idletasks()
                self.assertLessEqual(max(r.winfo_reqwidth() for r in refs["alternativas"]), gui.LARGURA_DO_TEXTO, (c.id, n))
                self.assertLessEqual(dialogo.winfo_reqwidth(), 940, (c.id, n))
                self.assertLessEqual(dialogo.winfo_reqheight(), 600, (c.id, n))

    def test_as_telas_de_escolha_e_de_correcao_cabem_numa_tela_de_768_de_altura(self):
        refs = self.abrir()
        dialogo = refs["dialogo"]
        for c in simulado.certificacoes():
            refs["escolher"](40, cert_id=c.id)
            dialogo.update_idletasks()
            self.assertLessEqual(dialogo.winfo_reqheight(), 640, ("escolha", c.id))
            self.assertLessEqual(dialogo.winfo_reqwidth(), 940, ("escolha", c.id))
        self.marcar(refs, self.comecar(refs, quantidade=40), 20)
        refs["botao_entregar"].invoke()
        dialogo.update_idletasks()
        self.assertEqual(self.telas_visiveis(refs), ["correcao"])
        self.assertLessEqual(dialogo.winfo_reqheight(), 640, "correção")
        self.assertLessEqual(dialogo.winfo_reqwidth(), 940, "correção")


def itens(tela):
    """Todos os botões da tela: (rótulo, ação, dados)."""
    saida = []
    for b in tela["blocos"]:
        if b["t"] == "opcoes":
            saida += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
        elif b["t"] == "botao":
            saida.append((b["rotulo"], b["acao"], b["dados"]))
    return saida


def conteudo(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))


class TestCelular(unittest.TestCase):
    """A função do celular do começo ao fim, sempre passando pela conferência (validar) que a página do celular faz."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.relogio = RelogioFalso()
        relogio = mock.patch.object(celular, "_agora", self.relogio)
        relogio.start()
        self.addCleanup(relogio.stop)
        self.cert = simulado.certificacao(LINUX)

    def ir(self, acao, dados=None):
        tela = t.validar(celular.agir(acao, dados or {}, {}))
        self.assertLessEqual(len(tela["blocos"]), t.MAX_BLOCOS)
        return tela

    def tocar(self, tela, rotulo):
        """Toca no único botão da tela cujo rótulo começa com `rotulo`."""
        achados = [(acao, dados) for r, acao, dados in itens(tela) if r.startswith(rotulo)]
        self.assertEqual(len(achados), 1, (rotulo, [r for r, _, _ in itens(tela)]))
        return self.ir(*achados[0])

    def comecar(self, quantidade=10, dominio=0, semente=5, cert_id=LINUX):
        with mock.patch.object(celular.random, "randrange", return_value=semente):
            return self.ir("comecar", {"c": cert_id, "q": quantidade, "d": dominio})

    def jogar(self, tela, prova, jogadas):
        for item, jogada in zip(prova.itens, jogadas):
            posicao = item.certa if jogada == "certa" else (item.certa + 1) % 4
            tela = self.tocar(tela, "⏭" if jogada == "pular" else f"{'ABCD'[posicao]})")
        return tela

    def test_o_comeco_lista_as_certificacoes_na_ordem_e_avisa_que_a_nota_e_so_treino(self):
        tela = t.validar(celular.abrir())
        self.assertEqual(tela["titulo"], "🏅 Simulado de certificação")
        lista = [(r, d) for r, a, d in itens(tela) if a == "cert"]
        self.assertEqual([d for _, d in lista], [{"c": c.id} for c in simulado.certificacoes()])
        self.assertEqual([r for r, _ in lista], [c.nome for c in simulado.certificacoes()])
        self.assertEqual({a for _, a, _ in itens(tela)}, {"cert"})
        for parte in ("Questões de treino", "não são as da prova de verdade", "muda de versão", "guia de objetivos oficial"):
            self.assertIn(parte, conteudo(tela))
        self.assertIsNone(FALA_DE_APROVACAO.search(conteudo(tela)))
        detalhes = [i["detalhe"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
        self.assertTrue(all(d.endswith("questões no banco") for d in detalhes), detalhes)
        self.assertEqual([b["t"] for b in tela["blocos"]].count("tabela"), 0)

    def test_escolher_a_certificacao_mostra_para_quem_e_as_3_quantidades(self):
        tela = self.tocar(t.validar(celular.abrir()), self.cert.nome)
        self.assertIn(self.cert.para_quem, conteudo(tela))
        self.assertIn("Você ainda não fez nenhuma prova.", conteudo(tela))
        self.assertEqual([(r, a) for r, a, _ in itens(tela)], [("10 questões", "quantas"), ("20 questões", "quantas"), ("40 questões", "quantas"), ("← Voltar", "abrir")])
        self.assertEqual([d for _, a, d in itens(tela) if a == "quantas"], [{"c": LINUX, "q": q} for q in (10, 20, 40)])
        detalhes = [i["detalhe"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
        self.assertEqual(detalhes, ["Tempo: 15 min 00 s", "Tempo: 30 min 00 s", "Tempo: 1 h 00 min"])
        self.assertEqual(self.tocar(tela, "← Voltar"), t.validar(celular.abrir()))

    def test_escolher_a_quantidade_mostra_todos_os_dominios_e_cada_um(self):
        tela = self.ir("quantas", {"c": LINUX, "q": 40})
        self.assertEqual([r for r, _, _ in itens(tela)], ["Todos os domínios", *self.cert.dominios, "← Voltar"])
        self.assertEqual([a for _, a, _ in itens(tela)], ["comecar"] * 7 + ["cert"])
        self.assertEqual([d["d"] for _, a, d in itens(tela) if a == "comecar"], list(range(7)))
        self.assertEqual({(d["c"], d["q"]) for _, a, d in itens(tela) if a == "comecar"}, {(LINUX, 40)})
        detalhes = [i["detalhe"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
        self.assertEqual(detalhes[0], "40 questões, sorteadas dos 6 domínios • 1 h 00 min")
        tamanhos = [sum(q.dominio == d for q in self.cert.questoes) for d in self.cert.dominios]
        self.assertEqual(detalhes[1:], [f"{n} questões • {simulado.duracao(n * 90)}" for n in tamanhos])
        self.assertEqual(itens(tela)[-1], ("← Voltar", "cert", {"c": LINUX}))  # Volta para a escolha da quantidade

    def test_comecar_mostra_a_questao_1_com_as_alternativas_na_ordem_da_prova(self):
        item = simulado.montar(LINUX, 5, 20).itens[0]
        tela = self.comecar(20)
        self.assertIn(f"Questão 1 de 20  •  {item.questao.dominio}", conteudo(tela))
        self.assertIn("LPI Linux Essentials. Limite da prova: 30 min 00 s", conteudo(tela))
        self.assertIn(item.questao.enunciado, conteudo(tela))
        respostas_ = [(r, d) for r, a, d in itens(tela) if a == "responder"]
        self.assertEqual([r for r, _ in respostas_], [f"{'ABCD'[p]}) {x}" for p, x in enumerate(item.textos)])
        self.assertEqual([d for _, d in respostas_], [{"c": LINUX, "s": 5, "q": 20, "d": 0, "i": 1000, "r": "", "o": p} for p in range(4)])
        self.assertEqual([r for r, a, _ in itens(tela) if a != "responder"], ["⏭ Pular", "✔ Entregar agora"])

    def test_uma_prova_inteira_toda_certa_do_comeco_ao_fim(self):
        with mock.patch.object(celular.random, "randrange", return_value=5):
            quantidades = self.tocar(t.validar(celular.abrir()), self.cert.nome)
            dominios = self.tocar(quantidades, "10 questões")
            tela = self.tocar(dominios, "Todos os domínios")  # Escolher o domínio já começa a prova
        prova = simulado.montar(LINUX, 5, 10)
        for n, item in enumerate(prova.itens):
            self.assertIn(f"Questão {n + 1} de 10", conteudo(tela))
            self.assertIn(item.questao.enunciado, conteudo(tela))
            self.assertEqual("Limite da prova" in conteudo(tela), n == 0)  # O aviso do tempo só na primeira
            self.relogio.agora += 60
            tela = self.tocar(tela, f"{'ABCD'[item.certa]})")
        self.assertEqual(tela["blocos"][0], {"t": "aviso", "texto": "Nota 100 de 100", "ok": True})
        self.assertIn("LPI Linux Essentials: 10 de 10 questões certas. Tempo: 10 min 00 s de 15 min 00 s.", conteudo(tela))
        self.assertIn(simulado.AVISO_CURTO, conteudo(tela))
        self.assertIn("Sua primeira prova: 100. Melhor nota: 100.", conteudo(tela))
        self.assertIn("Nenhum erro", conteudo(tela))
        self.assertNotIn("Questões erradas", conteudo(tela))
        self.assertIsNone(FALA_DE_APROVACAO.search(conteudo(tela)))
        self.assertEqual([b["t"] for b in tela["blocos"]].count("tabela"), 1)
        self.assertEqual([r for r, _, _ in itens(tela)], ["🔁 Nova prova"])
        self.assertEqual(itens(tela)[0][1], "abrir")  # A ação reservada: volta ao começo
        self.assertEqual(len(simulado.historico(LINUX)["provas"]), 1)
        self.assertEqual(simulado.historico("itil4")["provas"], [])
        com_historico = t.validar(celular.abrir())
        self.assertIn("40 questões no banco • melhor nota: 100", [i["detalhe"] for b in com_historico["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
        tela_da_cert = self.ir("cert", {"c": LINUX})
        self.assertIn("Sua primeira prova: 100.", conteudo(tela_da_cert))
        self.assertEqual([b["t"] for b in tela_da_cert["blocos"]].count("tabela"), 1)

    def test_resultado_com_erros_pulos_tempo_nota_por_dominio_e_texto_para_copiar(self):
        prova = simulado.montar(LINUX, 7, 10)
        jogadas = ["certa"] * 6 + ["errada"] * 2 + ["pular", "certa"]
        tela = self.comecar(10, semente=7)
        self.relogio.agora += 125  # O celular só olha a hora na entrega
        tela = self.jogar(tela, prova, jogadas)
        esperado = simulado.corrigir(prova, [None if j == "pular" else i.certa if j == "certa" else (i.certa + 1) % 4 for i, j in zip(prova.itens, jogadas)], 125)
        self.assertEqual((esperado.acertos, esperado.em_branco, esperado.nota), (7, 1, 70))
        self.assertEqual(tela["blocos"][0], {"t": "aviso", "texto": "Nota 70 de 100", "ok": True})
        self.assertIn(f"LPI Linux Essentials: {esperado.acertos} de 10 questões certas, 1 em branco. Tempo: 2 min 05 s de 15 min 00 s.", conteudo(tela))
        tabela = next(b for b in tela["blocos"] if b["t"] == "tabela")
        self.assertEqual(tabela["colunas"], ["Domínio", "Acertos", "Nota"])
        self.assertEqual(tabela["linhas"], [[d, f"{a} de {n}", str(nota)] for d, a, n, nota in esperado.por_dominio])
        for r in esperado.revisar:
            self.assertIn(simulado.linha_de_revisao(r), conteudo(tela))
        self.assertIn(simulado.DICA_DE_ESTUDO, conteudo(tela))
        self.assertIn(f"Questões erradas ({len(esperado.erradas)})", conteudo(tela))
        for e in esperado.erradas:
            self.assertIn(simulado.texto_da_errada(e), [b["texto"] for b in tela["blocos"] if b["t"] == "texto"])
        copia = next(b for b in tela["blocos"] if b["t"] == "copiar")
        self.assertEqual(copia["texto"].split("\n", 1)[1], simulado.texto_do_resultado(esperado, limite=t.MAX_COPIA).split("\n", 1)[1])  # A 1ª linha tem a hora

    def test_entregar_agora_pede_confirmacao_e_voltar_mostra_a_mesma_questao(self):
        prova = simulado.montar(LINUX, 5, 10)
        tela = self.jogar(self.comecar(10), prova, ["certa", "certa", "pular"])
        quarta = tela
        confirmar = self.tocar(tela, "✔ Entregar agora")
        self.assertIn("respondeu 2 de 10 questões; 8 contam como erro", conteudo(confirmar))
        self.assertEqual(confirmar["blocos"][0]["ok"], False)
        self.assertEqual([r for r, _, _ in itens(confirmar)], ["✔ Sim, entregar", "← Voltar para a prova"])
        self.assertEqual(self.tocar(confirmar, "← Voltar"), quarta)
        resultado = self.tocar(confirmar, "✔ Sim")
        self.assertEqual(resultado["blocos"][0]["texto"], "Nota 20 de 100")
        self.assertIn("2 de 10 questões certas, 8 em branco.", conteudo(resultado))
        self.assertEqual(len(simulado.historico(LINUX)["provas"]), 1)

    def test_uma_so_questao_que_falta_diz_conta_no_singular(self):
        dados = {"c": LINUX, "s": 5, "q": 10, "d": 0, "i": 1000, "r": NOVE}
        self.assertIn("respondeu 9 de 10 questões; 1 conta como erro", conteudo(self.ir("entregar", dados)))
        self.assertIn("Nota", conteudo(self.ir("confirmar", dados)))
        self.assertIn("Questão 10 de 10", conteudo(self.ir("voltar", dados)))

    def test_passar_do_limite_avisa_mas_corrige_e_o_tempo_nunca_passa_de_um_dia(self):
        dados = {"c": LINUX, "s": 5, "q": 10, "d": 0, "i": 1000, "r": NOVE, "o": 0}
        self.relogio.agora = 1000 + 901
        tela = self.ir("responder", dados)
        self.assertIn("⏱ Passou do tempo da prova", conteudo(tela))
        self.assertIn("Tempo: 15 min 01 s de 15 min 00 s", conteudo(tela))
        self.relogio.agora = 1000 + 10 * 86400
        self.assertIn("Tempo: 24 h 00 min de 15 min 00 s", conteudo(self.ir("responder", {**dados, "i": 1000})))
        self.relogio.agora = 500  # Relógio do PC voltou no tempo: não dá tempo negativo
        self.assertIn("Tempo: 0 s de 15 min 00 s", conteudo(self.ir("responder", dados)))

    def test_o_mesmo_toque_duas_vezes_nao_grava_a_prova_duas_vezes(self):
        dados = {"c": LINUX, "s": 5, "q": 10, "d": 0, "i": 1000, "r": NOVE, "o": 2}
        primeira, segunda = self.ir("responder", dados), self.ir("responder", dados)
        self.assertEqual(len(simulado.historico(LINUX)["provas"]), 1)
        sem_copia = lambda tela: [b for b in tela["blocos"] if b["t"] != "copiar"]  # noqa: E731 - A cópia traz a hora da prova
        self.assertEqual(sem_copia(primeira), sem_copia(segunda))
        self.ir("responder", {**dados, "i": 1001})  # Outra prova (outra hora de começo) entra
        self.assertEqual(len(simulado.historico(LINUX)["provas"]), 2)

    def test_prova_de_um_dominio_so_tem_as_questoes_dele(self):
        dominio = self.cert.dominios[1]
        total = sum(q.dominio == dominio for q in self.cert.questoes)
        tela = self.comecar(40, dominio=2)
        self.assertIn(f"Questão 1 de {total}", conteudo(tela))
        self.assertIn(f"Limite da prova: {simulado.duracao(total * 90)}", conteudo(tela))
        for n in range(total):
            self.assertIn(f"Questão {n + 1} de {total}  •  {dominio}", conteudo(tela))
            tela = self.tocar(tela, "⏭")
        self.assertIn("Prova toda em branco", conteudo(tela))
        self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "tabela")["linhas"], [[dominio, f"0 de {total}", "0"]])

    def test_prova_toda_pulada_vale_zero_e_nao_entra_no_historico(self):
        tela = self.comecar(40)
        for n in range(40):  # Em cada tela os dados dos botões cabem no limite (a conferência derruba se passar)
            self.assertIn(f"Questão {n + 1} de 40", conteudo(tela))
            tela = self.tocar(tela, "⏭")
        self.assertEqual(tela["blocos"][0], {"t": "aviso", "texto": "Nota 0 de 100", "ok": False})
        self.assertIn("40 em branco", conteudo(tela))
        self.assertIn("Prova toda em branco", conteudo(tela))
        self.assertEqual(simulado.historico(LINUX)["provas"], [])

    def test_o_pior_caso_de_40_erradas_cabe_nos_limites_da_tela_em_todos_os_bancos(self):
        for c in simulado.certificacoes():
            prova = simulado.montar(c.id, 3, 40)
            dados = {"c": c.id, "s": 3, "q": 40, "d": 0, "i": 1000, "r": "".join(str((i.certa + 1) % 4) for i in prova.itens[:39]), "o": (prova.itens[39].certa + 1) % 4}
            bruta = celular.agir("responder", dados, {})  # Antes da conferência, que cortaria sem avisar
            self.assertLessEqual(len(bruta["blocos"]), t.MAX_BLOCOS, c.id)
            for b in bruta["blocos"]:
                self.assertLessEqual(len(b.get("texto", "")), t.MAX_COPIA if b["t"] == "copiar" else t.MAX_TEXTO, c.id)
            self.assertEqual(t.validar(bruta)["blocos"], bruta["blocos"], c.id)  # A conferência não corta nada
            self.assertIn("Questões erradas (40)", conteudo(bruta))
            self.assertTrue(next(b for b in bruta["blocos"] if b["t"] == "copiar")["texto"].startswith("Simulado de certificação"))

    def test_nenhuma_tela_de_questao_de_nenhum_banco_corta_texto_nem_dados(self):
        for c in simulado.certificacoes():
            prova = simulado.montar(c.id, 3, 40)
            base = {"c": c.id, "s": 3, "q": 40, "d": 0, "i": 1000}
            for n in range(40):
                bruta = celular.agir("voltar", {**base, "r": "-" * n}, {})  # A tela da questão n + 1
                self.assertEqual(t.validar(bruta)["blocos"], bruta["blocos"], (c.id, n))
                self.assertIn(prova.itens[n].questao.enunciado, conteudo(bruta))
                for texto in prova.itens[n].textos:
                    self.assertIn(texto, conteudo(bruta) + "".join(r for r, _, _ in itens(bruta)))  # A alternativa inteira está na tela, no botão ou no texto

    def test_alternativa_grande_demais_para_o_botao_vai_inteira_no_texto_e_os_botoes_ficam_com_a_letra(self):
        grande = "Uma alternativa muito comprida " * 8
        questoes = tuple((n % 2, f"Pergunta {n}?", (grande, "b", "c", "d"), n % 4, "Porque sim.") for n in range(12))
        with so_o_banco(questoes=questoes):
            with mock.patch.object(celular.random, "randrange", return_value=3):
                tela = self.ir("comecar", {"c": "fake", "q": 10, "d": 0})
            item = simulado.montar("fake", 3, 10).itens[0]
            self.assertEqual([(r, a) for r, a, _ in itens(tela) if a == "responder"], [(letra, "responder") for letra in "ABCD"])
            self.assertEqual([d["o"] for _, a, d in itens(tela) if a == "responder"], [0, 1, 2, 3])
            texto = next(b["texto"] for b in tela["blocos"] if b["t"] == "texto" and b["texto"].startswith("A) "))
            self.assertEqual(texto, "\n".join(f"{'ABCD'[p]}) {x}" for p, x in enumerate(item.textos)))
            self.assertIn(grande, texto)

    def test_banco_ocupado_nao_derruba_a_funcao(self):
        with mock.patch.object(simulado, "historico", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertTrue(itens(t.validar(celular.abrir())))  # A lista aparece, só sem a melhor nota
            self.assertIn("Não consegui ler o histórico agora.", conteudo(self.ir("cert", {"c": LINUX})))
        with mock.patch.object(simulado, "registrar", side_effect=sqlite3.OperationalError("database is locked")):
            tela = self.ir("responder", {"c": LINUX, "s": 5, "q": 10, "d": 0, "i": 1000, "r": NOVE, "o": 0})
        self.assertIn("Não consegui guardar esta prova no histórico agora.", conteudo(tela))
        self.assertTrue(tela["blocos"][0]["texto"].startswith("Nota "))

    def test_sem_nenhum_banco_o_comeco_explica_e_nao_tem_botao(self):
        with mock.patch.object(simulado, "ORDEM", ("nao_existe",)):
            tela = t.validar(celular.abrir())
            self.assertEqual(itens(tela), [])
            self.assertIn("Nenhum banco de questões foi encontrado nesta instalação.", conteudo(tela))

    def test_dados_que_nao_fazem_sentido_dao_erro_e_nao_uma_tela(self):
        bons = {"c": LINUX, "s": 5, "q": 10, "d": 0, "i": 1000, "r": "012", "o": 0}
        ruins = {"c": ("", "nada", "itil4 ", "../etc", None, 3, True, ["itil4"]), "s": (-1, 10 ** 9 + 1, "5", 5.0, True, None),
                 "q": (5, 11, 41, "10", 10.0, True, None), "d": (-1, 7, "0", 0.0, True, None), "i": (-1, 4 * 10 ** 9 + 1, "1000", 1000.5, True, None),
                 "r": (5, ["0"], "9", "0x", "0" * 11, None, "-" * 41), "o": (-1, 4, "1", 1.5, True, None)}
        for acao in ("responder", "pular", "entregar", "confirmar", "voltar"):
            self.ir(acao, bons)  # Os dados bons funcionam em todas as ações
            for campo, valores in ruins.items():
                if campo == "o" and acao != "responder":
                    continue  # Só o "responder" usa a alternativa
                for valor in valores:
                    with self.assertRaises(ValueError, msg=(acao, campo, valor)):
                        celular.agir(acao, {**bons, campo: valor}, {})
                with self.assertRaises(ValueError, msg=(acao, campo, "faltando")):
                    celular.agir(acao, {k: v for k, v in bons.items() if k != campo}, {})
        for ruim in ("", "nada", None, 3, True):
            for acao in ("cert", "quantas", "comecar"):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    celular.agir(acao, {"c": ruim, "q": 10, "d": 0}, {})
        for q in (0, 11, 41, "10", None, True):
            for acao in ("quantas", "comecar"):
                with self.assertRaises(ValueError, msg=(acao, q)):
                    celular.agir(acao, {"c": LINUX, "q": q, "d": 0}, {})
        for d in (-1, 7, "1", None, True):
            with self.assertRaises(ValueError, msg=("comecar", d)):
                celular.agir("comecar", {"c": LINUX, "q": 10, "d": d}, {})

    def test_o_dominio_que_nao_existe_naquela_certificacao_da_erro(self):
        with self.assertRaises(ValueError):
            celular.agir("comecar", {"c": "itil4", "q": 10, "d": 6}, {})  # O ITIL tem 5 domínios; o Linux tem 6
        ultimo = self.cert.dominios[5]
        total = sum(q.dominio == ultimo for q in self.cert.questoes)
        self.assertIn(f"Questão 1 de {total}  •  {ultimo}", conteudo(self.ir("comecar", {"c": LINUX, "q": 10, "d": 6})))

    def test_responder_depois_da_ultima_questao_e_mais_respostas_que_questoes_dao_erro(self):
        completa = {"c": LINUX, "s": 5, "q": 10, "d": 0, "i": 1000, "r": DEZ, "o": 0}
        for acao in ("responder", "pular"):
            with self.assertRaises(ValueError, msg=acao):
                celular.agir(acao, completa, {})
        self.assertIn("Nota", conteudo(self.ir("entregar", completa)))  # Com todas respondidas, entregar vai direto ao resultado
        with self.assertRaises(ValueError):
            celular.agir("entregar", {**completa, "r": completa["r"] + "0"}, {})
        dominio_pequeno = next(n for n, d in enumerate(self.cert.dominios, 1) if sum(q.dominio == d for q in self.cert.questoes) < 10)
        with self.assertRaises(ValueError):  # 11 respostas numa prova de domínio (poucas questões)
            celular.agir("entregar", {**completa, "d": dominio_pequeno, "q": 20, "r": "0" * 11}, {})

    def test_acao_desconhecida_volta_para_o_comeco(self):
        self.assertEqual(self.ir("nada", {"q": 10}), t.validar(celular.abrir()))
        self.assertEqual(self.ir("seguir", {"c": LINUX}), t.validar(celular.abrir()))  # Não há modo estudo

    def test_funciona_pelo_motor_do_celular_quando_entrar_na_lista(self):
        com_a_nova = tuple(dict.fromkeys((*t.ADAPTADORES, "celular_simulado_cert")))
        with mock.patch.object(t, "ADAPTADORES", com_a_nova), mock.patch.dict(t._cache, {"modulos": None}):
            ids = [f.ID for f in t.funcoes()]
            self.assertIn("simulado_cert", ids)
            self.assertEqual(len(ids), len(set(ids)))
            lista = [i for b in t.indice()["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
            self.assertIn(celular.TITULO, [i["rotulo"] for i in lista])
            self.assertEqual(t.agir("simulado_cert"), t.validar(celular.abrir()))
            self.assertEqual(t.agir("simulado_cert", "cert", {"c": LINUX})["titulo"], celular.TITULO)
            self.assertEqual(t.agir("simulado_cert", "quantas", {"c": LINUX, "q": 10})["titulo"], celular.TITULO)
            with self.assertRaises(ValueError):
                t.agir("simulado_cert", "quantas", {"c": LINUX, "q": 11})
            with self.assertRaises(ValueError):
                t.agir("simulado_cert", "cert", {"c": "nada"})
            achadas = [i["funcao"] for b in t.indice("certificacao prova treino")["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
            self.assertIn("simulado_cert", achadas)  # A lupa acha pelas palavras do título e do resumo

    def test_o_modulo_tem_o_que_o_motor_pede(self):
        self.assertRegex(celular.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual(celular.ID, "simulado_cert")
        self.assertGreater(ord(celular.TITULO[0]), 0x2000)  # Começa com emoji
        self.assertEqual(celular.TITULO, simulado.TITULO)
        self.assertTrue(40 < len(celular.RESUMO) < 200 and ". " not in celular.RESUMO)
        self.assertIsNone(re.search(r"(?i)\bnovo|radar|linkedin", celular.RESUMO + celular.TITULO + celular.ID))
        self.assertEqual(list(inspect.signature(celular.abrir).parameters), [])
        self.assertEqual(list(inspect.signature(celular.agir).parameters), ["acao", "dados", "campos"])

    def test_nao_repete_id_nem_emoji_de_outra_funcao(self):
        emoji = celular.TITULO.split()[0]
        com_a_nova = tuple(dict.fromkeys((*t.ADAPTADORES, "celular_simulado_cert")))
        with mock.patch.object(t, "ADAPTADORES", com_a_nova), mock.patch.dict(t._cache, {"modulos": None}):
            outras = [f for f in t.funcoes() if f.ID != celular.ID]
            self.assertGreater(len(outras), 5)  # Carregou as outras de verdade
            self.assertNotIn(celular.ID, [f.ID for f in outras])
            self.assertNotIn(emoji, [f.TITULO.split()[0] for f in outras])
        raiz = os.path.dirname(PASTA_MODULOS)
        with open(os.path.join(PASTA_MODULOS, "novas_funcoes_gui.py"), encoding="utf-8") as arquivo:
            titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', arquivo.read(), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        with open(os.path.join(raiz, "main_app.py"), encoding="utf-8") as arquivo:
            self.assertNotIn(emoji, re.findall(r'\("\w+", "(\S+)\s', arquivo.read()))  # Nem o de uma página do menu


class TestRegrasDeArquitetura(unittest.TestCase):
    """Os módulos do simulado seguem as regras do projeto (conferidas no código, sem executar nada)."""

    def test_a_janela_abre_com_um_parametro_so(self):
        self.assertEqual(list(inspect.signature(gui.abrir).parameters), ["root"])

    def importados(self, nome):
        with open(os.path.join(PASTA_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        nomes = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(("modules." if no.level == 1 else "") + no.module)
        return arvore, nomes

    def test_a_regra_e_o_celular_nao_dependem_da_interface(self):
        for nome in ("simulado_certificacao", "celular_simulado_cert"):
            arvore, nomes = self.importados(nome)
            proibidos = sorted(i for i in nomes if i.split(".")[0] in ("tkinter", "customtkinter", "selenium") or i.endswith("_gui") or i == "modules.utils")
            self.assertEqual(proibidos, [], nome)
            self.assertTrue(ast.get_docstring(arvore), nome)

    def test_a_janela_nao_pilota_o_navegador_nem_chama_ia(self):
        arvore, nomes = self.importados("simulado_certificacao_gui")
        self.assertEqual(sorted(i for i in nomes if i.startswith(("selenium", "modules.gemini_api", "modules.claude_api", "modules.ia_cliente"))), [])
        self.assertTrue(ast.get_docstring(arvore))

    def test_nenhum_modulo_da_funcao_usa_ia_nem_rede(self):
        for nome in ARQUIVOS_DA_FUNCAO:
            _, nomes = self.importados(nome)
            self.assertEqual(sorted(i for i in nomes if i.split(".")[0] in ("requests", "urllib", "http", "socket", "smtplib", "subprocess")), [], nome)
            self.assertEqual(sorted(i for i in nomes if i.startswith(("modules.gemini_api", "modules.claude_api", "modules.ia_cliente"))), [], nome)

    def test_a_regra_nao_depende_da_janela_nem_o_contrario_do_celular(self):
        _, da_regra = self.importados("simulado_certificacao")
        _, da_janela = self.importados("simulado_certificacao_gui")
        _, do_celular = self.importados("celular_simulado_cert")
        self.assertNotIn("modules.simulado_certificacao_gui", da_regra | do_celular)
        self.assertNotIn("modules.celular_simulado_cert", da_regra | da_janela)
        self.assertIn("modules.simulado_certificacao", da_janela & do_celular)

    def test_os_bancos_nao_importam_nada(self):
        for nome in ("cert_linux_essentials", "cert_itil4"):
            _, nomes = self.importados(nome)
            self.assertEqual(nomes, set(), nome)


class TestPrivacidade(unittest.TestCase):
    def test_os_arquivos_da_funcao_nao_tem_numero_comprido_versao_do_app_email_nem_pasta_pessoal(self):
        pasta_pessoal = "C:" + "\\Users"
        arquivos = [os.path.join(PASTA_MODULOS, nome + ".py") for nome in ARQUIVOS_DA_FUNCAO] + [os.path.abspath(__file__)]
        for caminho in arquivos:
            with open(caminho, encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            nome = os.path.basename(caminho)
            self.assertIsNone(re.search(r"\d{9,}", fonte), nome)  # A faxina de privacidade confundiria com CPF ou telefone
            self.assertIsNone(re.search(r"\b\d{4,5}-\d{4}\b", fonte), nome)
            self.assertIsNone(re.search(r"\b\d+\.\d+\.\d+", fonte), nome)  # Nem com versão do app
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", fonte), nome)
            self.assertNotIn(pasta_pessoal, fonte, nome)
            self.assertNotIn("Novo" + " na", fonte, nome)

    def test_titulo_e_textos_da_lista_nao_comecam_com_novo_nem_citam_radar_ou_linkedin(self):
        for texto in (simulado.TITULO, celular.RESUMO, celular.ID):
            self.assertIsNone(re.search(r"(?i)\bnov[oa]|radar|linkedin", texto), texto)


if __name__ == "__main__":
    unittest.main()
