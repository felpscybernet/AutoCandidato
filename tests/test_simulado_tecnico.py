"""Testes do Simulado de prova técnica: o banco de 80 questões, a montagem da prova, a correção, o histórico, a janela (escondida, sem mostrar nada
na tela) e a função no celular, do começo ao fim. Nada aqui usa internet, IA nem os arquivos reais do app."""
import ast
import collections
import inspect
import json
import os
import re
import sqlite3
import tkinter
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_simulado as celular
import modules.celular_telas as t
import modules.simulado_tecnico as simulado
import modules.simulado_tecnico_gui as gui
import modules.ui_tema as tema

PASTA_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
AGORA = datetime(2026, 12, 28, 9, 5)
ONDE_EXISTE = {"Cola de comandos", "Calculadora de redes", "Treino técnico", "Cenários de suporte", "Praticar SQL"}  # Funções do app que ensinam


def respostas(prova, certas):
    """As `certas` primeiras questões certas e as outras erradas (uma posição depois da certa)."""
    return [i.certa if n < certas else (i.certa + 1) % 4 for n, i in enumerate(prova.itens)]


def resultado_com(certas, quantidade=10, semente=1, area=None, segundos=0):
    prova = simulado.montar(semente, quantidade, area)
    return simulado.corrigir(prova, respostas(prova, certas), segundos)


def so_erradas(prova, ids):
    """Erra só as questões de `ids` e acerta as outras."""
    return [(i.certa + 1) % 4 if i.questao.id in ids else i.certa for i in prova.itens]


class TestBanco(unittest.TestCase):
    def test_80_questoes_em_8_areas_de_10(self):
        q = simulado.QUESTOES
        self.assertEqual(len(q), 80)
        self.assertEqual(len(simulado.AREAS), 8)
        self.assertEqual(collections.Counter(x.area for x in q), {a: 10 for a in simulado.AREAS})
        self.assertEqual(len({x.id for x in q}), 80)
        self.assertEqual(len({x.enunciado for x in q}), 80)

    def test_cada_questao_tem_4_alternativas_diferentes_a_certa_valida_e_o_porque(self):
        for q in simulado.QUESTOES:
            with self.subTest(q.id):
                textos = [a.strip() for a in q.alternativas]
                self.assertEqual(len(textos), 4)
                self.assertTrue(all(textos))
                self.assertEqual(len({x.lower() for x in textos}), 4, "alternativas repetidas")
                self.assertIn(q.certa, range(4))
                self.assertIn(q.nivel, simulado.NIVEIS)
                self.assertGreater(len(q.enunciado), 15)
                frases = [f for f in re.split(r"(?<=[.!?])\s+", q.porque) if f]
                self.assertTrue(1 <= len(frases) <= 3 and len(q.porque) > 60, q.porque)
                self.assertTrue(q.revise.strip())

    def test_sem_todas_nem_nenhuma_das_anteriores(self):
        proibido = re.compile(r"todas as (anteriores|alternativas|op[çc][õo]es)|nenhuma d(as|e) (anteriores|alternativas|op[çc][õo]es)|\bambas\b", re.I)
        for q in simulado.QUESTOES:
            for a in q.alternativas:
                self.assertIsNone(proibido.search(a), (q.id, a))

    def test_sem_versao_preco_nem_data_que_envelhecem(self):
        envelhece = re.compile(r"R\$|US\$|\breais\b|\b(19|20)\d\d\b|\bvers[ãa]o\b|Windows (XP|7|8|10|11)\b|Ubuntu|Debian|CentOS|\bv\d", re.I)
        for q in simulado.QUESTOES:
            for texto in (q.enunciado, *q.alternativas, q.porque, q.revise):
                self.assertIsNone(envelhece.search(texto), (q.id, texto))

    def test_a_certa_nao_se_denuncia_pelo_tamanho_nem_pelo_lugar(self):
        # maiores[n] = quantas questões têm n alternativas MAIORES que a certa (0 = a certa é a mais longa)
        maiores = collections.Counter(sum(len(a) > len(q.alternativas[q.certa]) for a in q.alternativas) for q in simulado.QUESTOES)
        self.assertEqual(set(maiores), {0, 1, 2, 3}, maiores)
        self.assertLessEqual(maiores[0], 24, maiores)  # A certa mais longa em no máximo 30%
        self.assertLessEqual(max(maiores.values()), 32, maiores)  # E nenhum "lugar" no tamanho passa de 40% (nem a segunda mais longa)
        lugares = collections.Counter(q.certa for q in simulado.QUESTOES)
        self.assertEqual(set(lugares), {0, 1, 2, 3})
        self.assertLessEqual(max(lugares.values()), 24, lugares)

    def test_cabe_na_janela_e_no_botao_do_celular(self):
        for q in simulado.QUESTOES:
            self.assertLessEqual(len(q.enunciado), 200, q.id)
            for a in q.alternativas:
                self.assertLessEqual(len("A) ") + len(a), t.MAX_ROTULO, (q.id, a))

    def test_cada_area_diz_onde_treinar_com_nomes_de_funcoes_que_existem(self):
        self.assertEqual(set(simulado.ONDE_TREINAR), set(simulado.AREAS))
        for area, onde in simulado.ONDE_TREINAR.items():
            self.assertTrue(onde and set(onde) <= ONDE_EXISTE, (area, onde))

    def test_cada_assunto_de_revisao_pertence_a_uma_area_so(self):
        areas_do_assunto = collections.defaultdict(set)
        for q in simulado.QUESTOES:
            areas_do_assunto[q.revise].add(q.area)
        self.assertEqual([a for a, v in areas_do_assunto.items() if len(v) > 1], [])
        for area in simulado.AREAS:
            self.assertGreaterEqual(len({q.revise for q in simulado.QUESTOES if q.area == area}), 8, area)

    def test_os_tres_niveis_aparecem_e_cada_area_mistura(self):
        self.assertGreaterEqual(min(collections.Counter(q.nivel for q in simulado.QUESTOES).values()), 15)
        for area in simulado.AREAS:
            self.assertGreaterEqual(len({q.nivel for q in simulado.QUESTOES if q.area == area}), 2, area)


class TestMontagem(unittest.TestCase):
    def test_tamanhos_10_20_e_40_sem_questao_repetida(self):
        for quantidade in simulado.QUANTIDADES:
            prova = simulado.montar(7, quantidade)
            ids = [i.questao.id for i in prova.itens]
            self.assertEqual(len(ids), quantidade)
            self.assertEqual(len(set(ids)), quantidade)
            self.assertEqual(prova.limite, quantidade * 90)  # 1 min 30 s por questão

    def test_mesma_semente_mesma_prova_e_outra_semente_outra(self):
        a, b = simulado.montar(123, 20), simulado.montar(123, 20)
        self.assertEqual(a, b)
        self.assertEqual([i.textos for i in a.itens], [i.textos for i in b.itens])
        self.assertGreater(len({tuple(i.questao.id for i in simulado.montar(s, 20).itens) for s in range(30)}), 25)

    def test_todas_as_areas_dividem_a_prova_em_partes_iguais(self):
        esperado = {10: {1, 2}, 20: {2, 3}, 40: {5}}
        for quantidade, por_area in esperado.items():
            for semente in range(40):
                contagem = collections.Counter(i.questao.area for i in simulado.montar(semente, quantidade).itens)
                self.assertEqual(set(contagem), set(simulado.AREAS), (quantidade, semente))
                self.assertEqual(set(contagem.values()), por_area, (quantidade, semente))

    def test_prova_de_uma_area_so_tem_questoes_dela_e_no_maximo_10(self):
        for area in simulado.AREAS:
            for quantidade in simulado.QUANTIDADES:
                prova = simulado.montar(5, quantidade, area)
                self.assertEqual(len(prova.itens), 10)
                self.assertEqual({i.questao.area for i in prova.itens}, {area})
                self.assertEqual(len({i.questao.id for i in prova.itens}), 10)
                self.assertEqual(prova.limite, 900)
        self.assertEqual(simulado.tamanho_da_prova(40, "Windows"), 10)
        self.assertEqual(simulado.tamanho_da_prova(40), 40)

    def test_a_certa_cai_nas_4_posicoes_e_nenhuma_passa_de_30_por_cento(self):
        for quantidade in simulado.QUANTIDADES:
            for semente in range(150):
                posicoes = collections.Counter(i.certa for i in simulado.montar(semente, quantidade).itens)
                self.assertLessEqual(max(posicoes.values()), quantidade * 0.3, (quantidade, semente, posicoes))
                self.assertEqual(set(posicoes), {0, 1, 2, 3}, (quantidade, semente))

    def test_embaralhar_nao_troca_as_alternativas_nem_perde_a_certa(self):
        for item in simulado.montar(9, 40).itens:
            q = item.questao
            self.assertEqual(sorted(item.textos), sorted(q.alternativas))
            self.assertEqual(item.textos[item.certa], q.alternativas[q.certa])
            self.assertEqual(sorted(item.ordem), [0, 1, 2, 3])

    def test_semente_quantidade_ou_area_invalidas(self):
        for semente in (-1, "3", 1.5, True, None):
            with self.assertRaises(ValueError, msg=semente):
                simulado.montar(semente, 10)
        for quantidade in (0, 5, 15, 41, "10", 10.0, True, None):
            with self.assertRaises(ValueError, msg=quantidade):
                simulado.montar(1, quantidade)
        for area in ("", "Cozinha", 3, ["Windows"]):
            with self.assertRaises(ValueError, msg=area):
                simulado.montar(1, 10, area)


class TestCorrecao(unittest.TestCase):
    def test_tudo_certo_tudo_errado_e_em_branco(self):
        prova = simulado.montar(2, 20)
        tudo = simulado.corrigir(prova, [i.certa for i in prova.itens], 600)
        self.assertEqual((tudo.nota, tudo.acertos, tudo.total, tudo.em_branco, tudo.erradas, tudo.revisar), (100, 20, 20, 0, (), ()))
        nada = simulado.corrigir(prova, respostas(prova, 0))
        self.assertEqual((nada.nota, nada.acertos, nada.em_branco, len(nada.erradas)), (0, 0, 0, 20))
        branco = simulado.corrigir(prova, [None] * 20)
        self.assertEqual((branco.nota, branco.acertos, branco.em_branco, len(branco.erradas)), (0, 0, 20, 20))
        self.assertTrue(all(e.escolhida is None for e in branco.erradas))

    def test_nota_de_0_a_100_arredondando_a_metade_para_cima(self):
        for total, certas, esperado in ((10, 7, 70), (10, 5, 50), (20, 13, 65), (20, 1, 5), (40, 0, 0), (40, 1, 3), (40, 3, 8), (40, 5, 13), (40, 39, 98), (40, 40, 100)):
            self.assertEqual(resultado_com(certas, total).nota, esperado, (total, certas))

    def test_em_branco_conta_como_erro_e_aparece_na_conta(self):
        prova = simulado.montar(4, 10)
        r = simulado.corrigir(prova, [i.certa for i in prova.itens][:6] + [None] * 4)
        self.assertEqual((r.acertos, r.em_branco, r.nota), (6, 4, 60))
        self.assertEqual([e.numero for e in r.erradas], [7, 8, 9, 10])

    def test_nota_por_area(self):
        prova = simulado.montar(11, 20)
        r = simulado.corrigir(prova, [i.certa if i.questao.area == "Windows" else (i.certa + 2) % 4 for i in prova.itens])
        self.assertEqual([a for a, *_ in r.por_area], list(simulado.AREAS))  # Na ordem das áreas
        for area, acertos, total, nota in r.por_area:
            self.assertEqual(total, sum(i.questao.area == area for i in prova.itens))
            self.assertEqual((acertos, nota), (total, 100) if area == "Windows" else (0, 0))
        self.assertEqual(r.acertos, sum(a for _, a, _, _ in r.por_area))

    def test_prova_de_uma_area_so_mostra_so_a_nota_dela(self):
        r = resultado_com(8, 20, area="Redes básicas")
        self.assertEqual(r.por_area, (("Redes básicas", 8, 10, 80),))

    def test_revise_isto_comeca_pelo_assunto_com_mais_erros(self):
        prova = simulado.montar(3, 10, "Linux básico")
        r = simulado.corrigir(prova, so_erradas(prova, {"lin04", "lin05", "lin01"}))
        self.assertEqual([(x.assunto, x.erros) for x in r.revisar],
                         [("Permissões de arquivos (rwx e chmod)", 2), ("Navegação no terminal (pwd e cd)", 1)])
        primeiro = r.revisar[0]
        self.assertEqual((primeiro.area, primeiro.onde), ("Linux básico", simulado.ONDE_TREINAR["Linux básico"]))
        self.assertIn("Permissões de arquivos (rwx e chmod): 2 erros (Linux básico). Treine em: Cola de comandos e Treino técnico.", simulado.linha_de_revisao(primeiro))
        self.assertIn(": 1 erro (", simulado.linha_de_revisao(r.revisar[1]))  # No singular

    def test_revise_isto_empata_pela_ordem_em_que_errou(self):
        prova = simulado.montar(8, 10, "Windows")
        errados = {"win01", "win02", "win03"}
        r = simulado.corrigir(prova, so_erradas(prova, errados))
        esperado = [i.questao.revise for i in prova.itens if i.questao.id in errados]
        self.assertEqual([x.assunto for x in r.revisar], esperado)
        self.assertEqual({x.erros for x in r.revisar}, {1})

    def test_revise_isto_numa_prova_toda_errada_tem_um_assunto_por_questao_ou_menos(self):
        r = resultado_com(0, 40)
        self.assertEqual(sum(x.erros for x in r.revisar), 40)
        self.assertEqual([x.erros for x in r.revisar], sorted((x.erros for x in r.revisar), reverse=True))
        self.assertTrue(all(x.onde == simulado.ONDE_TREINAR[x.area] for x in r.revisar))

    def test_cada_errada_traz_o_enunciado_as_alternativas_na_ordem_da_prova_e_o_porque(self):
        prova = simulado.montar(6, 10)
        item = prova.itens[3]
        marcada = (item.certa + 1) % 4
        r = simulado.corrigir(prova, [i.certa if n != 3 else marcada for n, i in enumerate(prova.itens)])
        (e,) = r.erradas
        self.assertEqual((e.numero, e.enunciado, e.alternativas, e.escolhida, e.certa), (4, item.questao.enunciado, item.textos, marcada, item.certa))
        self.assertEqual((e.porque, e.revise, e.area), (item.questao.porque, item.questao.revise, item.questao.area))
        texto = simulado.texto_da_errada(e)
        self.assertIn(f"Sua resposta: {'ABCD'[marcada]}) {item.textos[marcada]}", texto)
        self.assertIn(f"Certa: {'ABCD'[item.certa]}) {item.textos[item.certa]}", texto)
        self.assertIn(item.questao.porque, texto)

    def test_respostas_que_nao_combinam_com_a_prova(self):
        prova = simulado.montar(1, 10)
        for ruim in ([], [0] * 9, [0] * 11, [4] + [0] * 9, [-1] + [0] * 9, ["0"] + [0] * 9, [1.0] + [0] * 9, [True] + [0] * 9):
            with self.assertRaises(ValueError, msg=ruim):
                simulado.corrigir(prova, ruim)

    def test_o_tempo_gasto_nunca_fica_negativo(self):
        prova = simulado.montar(1, 10)
        self.assertEqual(simulado.corrigir(prova, [None] * 10, -30).segundos, 0)
        r = simulado.corrigir(prova, [None] * 10, 125.9)
        self.assertEqual((r.segundos, r.limite), (125, 900))


class TestTextos(unittest.TestCase):
    def test_relogio_da_contagem_regressiva(self):
        self.assertEqual([simulado.relogio(s) for s in (0, 9, 59, 90, 900, 3600, -5)], ["00:00", "00:09", "00:59", "01:30", "15:00", "60:00", "00:00"])

    def test_duracao_em_palavras(self):
        self.assertEqual([simulado.duracao(s) for s in (0, 45, 90, 750, 3600, 3720, -3)], ["0 s", "45 s", "1 min 30 s", "12 min 30 s", "1 h 00 min", "1 h 02 min", "0 s"])

    def test_texto_para_copiar_tem_nota_tempo_areas_revisao_e_erradas(self):
        r = resultado_com(7, 10, segundos=610)
        texto = simulado.texto_do_resultado(r, AGORA)
        self.assertIn("28/12/2026 09:05", texto)
        self.assertIn("Nota: 70 de 100 (7 de 10 questões certas)", texto)
        self.assertIn("Tempo: 10 min 10 s (limite da prova: 15 min 00 s)", texto)
        self.assertIn("Nota por área:", texto)
        self.assertIn("Revise isto:", texto)
        self.assertIn("Questões erradas:", texto)
        self.assertEqual(texto.count("Por quê:"), 3)
        for e in r.erradas:
            self.assertIn(e.porque, texto)

    def test_texto_de_prova_perfeita_nao_tem_revisao_e_o_de_prova_com_branco_diz_quantas(self):
        perfeita = simulado.texto_do_resultado(resultado_com(10), AGORA)
        self.assertIn("Nota: 100 de 100 (10 de 10 questões certas)", perfeita)
        self.assertNotIn("Revise isto", perfeita)
        prova = simulado.montar(1, 10)
        branco = simulado.texto_do_resultado(simulado.corrigir(prova, [i.certa for i in prova.itens][:8] + [None, None]), AGORA)
        self.assertIn("(8 de 10 questões certas, 2 em branco)", branco)
        self.assertIn("(em branco)", branco)

    def test_texto_com_limite_corta_as_ultimas_erradas_e_avisa(self):
        for semente in range(40):
            r = resultado_com(0, 40, semente)
            completo = simulado.texto_do_resultado(r, AGORA)
            curto = simulado.texto_do_resultado(r, AGORA, limite=t.MAX_COPIA)
            self.assertLessEqual(len(curto), t.MAX_COPIA, semente)
            if len(completo) > t.MAX_COPIA:
                self.assertIn("questões erradas não couberam aqui", curto)
                self.assertTrue(completo.startswith(curto.split("\n(Mais ")[0]))
            else:
                self.assertEqual(curto, completo)
        r = resultado_com(0, 40)
        meio = simulado.texto_do_resultado(r, AGORA, limite=9000)  # O começo (nota, áreas e revisão) fica inteiro; só as erradas do fim saem
        cabem = meio.count("Por quê:")
        self.assertTrue(0 < cabem < 40)
        self.assertLessEqual(len(meio), 9000)
        self.assertTrue(meio.endswith(f"(Mais {40 - cabem} questões erradas não couberam aqui.)"))
        self.assertIn("Revise isto:", meio)

    def test_o_pior_caso_cabe_nos_blocos_do_celular(self):
        for semente in range(60):
            r = resultado_com(0, 40, semente)
            self.assertLessEqual(max(len(simulado.texto_da_errada(e)) for e in r.erradas), 1000)
            self.assertLessEqual(len("\n".join(simulado.linha_de_revisao(x) for x in r.revisar)), t.MAX_TEXTO - 500)


class TestHistorico(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_sem_prova_nenhuma(self):
        self.assertEqual(simulado.historico(), {"provas": [], "melhor": None})
        self.assertIsNone(simulado.media_ultimas())
        self.assertEqual(simulado.texto_da_evolucao(), "Você ainda não fez nenhuma prova.")
        self.assertEqual(simulado.linhas_do_historico(), [])

    def test_guarda_data_questoes_nota_e_nota_por_area(self):
        novo = simulado.registrar(resultado_com(6, 10, 3), agora=AGORA)
        self.assertEqual(novo, simulado.historico())
        (p,) = novo["provas"]
        self.assertEqual((p["data"], p["questoes"], p["nota"]), ("2026-12-28 09:05", 10, 60))
        self.assertEqual(set(p["areas"]), set(simulado.AREAS))
        self.assertEqual(novo["melhor"], 60)
        self.assertEqual(json.loads(cand_db.meta_obter(simulado.CHAVE))["melhor"], 60)  # Está no banco do app

    def test_guarda_so_as_ultimas_10_mas_a_melhor_nota_fica(self):
        notas = [100, 30, 40, 50, 60, 70, 80, 20, 10, 90, 0, 40]  # A melhor (100) é a primeira e sai da lista
        for n, nota in enumerate(notas):
            simulado.registrar(resultado_com(nota // 10, 10, n), agora=datetime(2026, 12, 1 + n, 8, 0))
        h = simulado.historico()
        self.assertEqual([p["nota"] for p in h["provas"]], notas[-10:])
        self.assertEqual(h["provas"][0]["data"], "2026-12-03 08:00")  # A mais antiga que ficou
        self.assertEqual(h["melhor"], 100)

    def test_prova_toda_em_branco_nao_entra_no_historico(self):
        prova = simulado.montar(1, 10)
        self.assertIsNone(simulado.registrar(simulado.corrigir(prova, [None] * 10)))
        self.assertIsNone(cand_db.meta_obter(simulado.CHAVE))
        self.assertIsNotNone(simulado.registrar(simulado.corrigir(prova, [None] * 9 + [0])))  # Uma resposta já conta

    def test_a_mesma_chave_nao_entra_duas_vezes(self):
        r = resultado_com(5)
        primeiro = simulado.registrar(r, chave="12-345")
        self.assertEqual(simulado.registrar(r, chave="12-345"), primeiro)
        self.assertEqual(len(simulado.historico()["provas"]), 1)
        simulado.registrar(r, chave="outra")
        self.assertEqual(len(simulado.historico()["provas"]), 2)
        simulado.registrar(r)  # Sem chave, sempre entra
        simulado.registrar(r)
        self.assertEqual(len(simulado.historico()["provas"]), 4)

    def test_media_das_ultimas_3_e_texto_da_evolucao(self):
        for nota in (40, 60, 70, 80):
            simulado.registrar(resultado_com(nota // 10))
        self.assertEqual(simulado.media_ultimas(), (70, 3))
        self.assertEqual(simulado.media_ultimas(2), (75, 2))
        self.assertEqual(simulado.texto_da_evolucao(), "Sua média nas últimas 3 provas: 70. A última foi 10 pontos acima da anterior. Melhor nota: 80.")
        simulado.registrar(resultado_com(5))
        self.assertEqual(simulado.texto_da_evolucao(), "Sua média nas últimas 3 provas: 67. A última foi 30 pontos abaixo da anterior. Melhor nota: 80.")
        simulado.registrar(resultado_com(5))
        self.assertIn("A última foi igual à anterior.", simulado.texto_da_evolucao())

    def test_primeira_prova_e_duas_provas(self):
        simulado.registrar(resultado_com(6))
        self.assertEqual(simulado.texto_da_evolucao(), "Sua primeira prova: 60. Melhor nota: 60.")
        simulado.registrar(resultado_com(8))
        self.assertEqual(simulado.texto_da_evolucao(), "Sua média nas últimas 2 provas: 70. A última foi 20 pontos acima da anterior. Melhor nota: 80.")

    def test_media_arredonda_a_metade_para_cima(self):
        self.assertEqual(simulado.media_ultimas(hist={"provas": [{"nota": 70}, {"nota": 75}], "melhor": 75}), (73, 2))

    def test_linhas_do_historico_da_mais_nova_para_a_mais_antiga_com_a_area_mais_fraca(self):
        prova = simulado.montar(2, 20)
        da_area = sum(i.questao.area == "Segurança básica" for i in prova.itens)  # 2 ou 3 questões dela
        simulado.registrar(simulado.corrigir(prova, [i.certa if i.questao.area != "Segurança básica" else (i.certa + 1) % 4 for i in prova.itens]), agora=AGORA)
        simulado.registrar(resultado_com(9), agora=datetime(2026, 12, 29, 20, 30))
        linhas = simulado.linhas_do_historico()
        self.assertEqual([l[:3] for l in linhas], [("29/12 20:30", 10, 90), ("28/12 09:05", 20, (20 - da_area) * 5)])
        self.assertEqual(linhas[1][3], "Segurança básica")

    def test_registro_estragado_no_banco_e_ignorado_e_o_proximo_conserta(self):
        valida = {"data": "2026-12-01 08:00", "questoes": 10, "nota": 50, "areas": {"Windows": 50}}
        for lixo in ("lixo", "", "null", "[1, 2]", '{"provas": "x"}', '{"provas": [1, {"nota": "a"}, {"nota": 5}], "melhor": "z"}', '{"melhor": 150, "provas": []}'):
            cand_db.meta_salvar(simulado.CHAVE, lixo)
            self.assertEqual(simulado.historico(), {"provas": [], "melhor": None}, lixo)
            self.assertEqual(simulado.texto_da_evolucao(), "Você ainda não fez nenhuma prova.")
        cand_db.meta_salvar(simulado.CHAVE, json.dumps({"provas": [valida, {"nota": 5}, "x"], "melhor": 90}))
        self.assertEqual(simulado.historico(), {"provas": [valida], "melhor": 90})
        cand_db.meta_salvar(simulado.CHAVE, "lixo")
        simulado.registrar(resultado_com(7))
        self.assertEqual([p["nota"] for p in simulado.historico()["provas"]], [70])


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

    def comecar(self, refs, semente=5, quantidade=20, area=""):
        refs["escolher"](quantidade, area)
        refs["comecar"](semente=semente)
        return simulado.montar(semente, quantidade, area or None)

    def marcar(self, refs, prova, certas):
        """Clica na alternativa certa das `certas` primeiras questões e em uma errada nas outras, como a pessoa faria."""
        for n, item in enumerate(prova.itens):
            refs["ir_para"](n)
            refs["alternativas"][item.certa if n < certas else (item.certa + 1) % 4].invoke()

    def test_abre_escondida_na_escolha_com_20_questoes_todas_as_areas_e_sem_historico(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        self.assertEqual(refs["dialogo"].title(), "🏁 Simulado de prova técnica")
        self.assertEqual(self.telas_visiveis(refs), ["escolha"])
        self.assertEqual((refs["quantidade"].get(), refs["area"].get()), ("20", "Todas as áreas"))
        self.assertEqual(refs["resumo"].cget("text"), "20 questões • tempo: 30 min 00 s")
        self.assertEqual(refs["evolucao"].cget("text"), "Você ainda não fez nenhuma prova.")
        self.assertEqual(refs["tabela_historico"].get_children(), ())
        self.assertTrue(refs["dialogo"].bind("<Escape>"))

    def test_o_resumo_acompanha_a_quantidade_e_a_area(self):
        refs = self.abrir()
        refs["escolher"](40)
        self.assertEqual(refs["resumo"].cget("text"), "40 questões • tempo: 1 h 00 min")
        refs["escolher"](40, "Windows")
        self.assertEqual(refs["resumo"].cget("text"), "10 questões • tempo: 15 min 00 s\nCada área tem só 10 questões, então a prova dela fica com 10.")
        refs["escolher"](10, "Windows")
        self.assertEqual(refs["resumo"].cget("text"), "10 questões • tempo: 15 min 00 s")
        refs["escolher"](10, "")
        self.assertEqual(refs["area"].get(), "Todas as áreas")

    def test_comecar_mostra_a_primeira_questao_as_4_alternativas_e_o_relogio(self):
        refs = self.abrir()
        item = self.comecar(refs).itens[0]
        self.assertEqual(self.telas_visiveis(refs), ["prova"])
        self.assertIn("Questão 1 de 20", refs["cabecalho"].cget("text"))
        self.assertIn(item.questao.area, refs["cabecalho"].cget("text"))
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
        self.assertEqual(len(simulado.historico()["provas"]), 1)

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

    def test_correcao_mostra_nota_areas_revise_e_erradas_e_guarda_no_historico(self):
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
        self.assertEqual(refs["detalhe"].cget("text"), "14 de 20 questões certas  •  tempo: 1 min 40 s de 30 min 00 s")
        linhas = [tuple(map(str, refs["tabela_areas"].item(i, "values"))) for i in refs["tabela_areas"].get_children()]
        self.assertEqual(linhas, [(area, f"{acertos} de {total}", str(nota)) for area, acertos, total, nota in r.por_area])
        revisao = refs["caixa_revisao"].get("1.0", "end")
        self.assertIn(simulado.linha_de_revisao(r.revisar[0]), revisao)
        erradas = refs["caixa_erradas"].get("1.0", "end")
        self.assertEqual(erradas.count("Por quê:"), 6)
        for e in r.erradas:
            self.assertIn(e.enunciado, erradas)
        self.assertEqual(refs["evolucao_fim"].cget("text"), "Sua primeira prova: 70. Melhor nota: 70.")
        self.assertEqual([p["nota"] for p in simulado.historico()["provas"]], [70])
        refs["botao_entregar"].invoke()  # Um segundo clique no mesmo botão não grava a prova de novo
        self.assertEqual(len(simulado.historico()["provas"]), 1)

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
        self.assertIn("Você acertou todas as questões.", refs["caixa_erradas"].get("1.0", "end"))
        self.assertEqual(refs["evolucao_fim"].cget("text"), "Sua primeira prova: 100. Melhor nota: 100.")

    def test_prova_toda_em_branco_vale_zero_e_nao_entra_no_historico(self):
        refs = self.abrir()
        self.comecar(refs, quantidade=10)
        refs["botao_entregar"].invoke()
        refs["botao_entregar"].invoke()
        self.assertEqual(refs["nota"].cget("text"), "Nota 0 de 100")
        self.assertEqual(tuple(refs["nota"].cget("text_color")), tema.cor_par("erro"))
        self.assertIn("10 em branco", refs["detalhe"].cget("text"))
        self.assertIn("Prova toda em branco", refs["evolucao_fim"].cget("text"))
        self.assertEqual(simulado.historico()["provas"], [])

    def test_copiar_o_resultado_manda_o_texto_para_a_area_de_transferencia_de_mentira(self):
        refs = self.abrir()
        self.marcar(refs, self.comecar(refs, quantidade=10), 6)
        refs["botao_entregar"].invoke()
        refs["botao_copiar"].invoke()
        (texto,) = self.copiado
        esperado = simulado.texto_do_resultado(refs["estado"]["resultado"])
        self.assertEqual(texto.split("\n", 1)[1], esperado.split("\n", 1)[1])  # A primeira linha traz a hora
        self.assertIn("Nota: 60 de 100", texto)
        self.assertEqual(refs["copiado"].cget("text"), "✔ Resultado copiado.")

    def test_nova_prova_volta_para_a_escolha_com_o_historico_e_comeca_limpa(self):
        refs = self.abrir()
        self.marcar(refs, self.comecar(refs, quantidade=10), 6)
        refs["botao_entregar"].invoke()
        refs["botao_nova"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["escolha"])
        self.assertEqual(len(refs["tabela_historico"].get_children()), 1)
        self.assertIn("Sua primeira prova: 60.", refs["evolucao"].cget("text"))
        self.assertEqual(refs["quantidade"].get(), "10")  # Guarda a última escolha
        self.comecar(refs, semente=6, quantidade=20)
        self.assertEqual((refs["contagem"].cget("text"), refs["estado"]["entregue"], refs["marcada"].get()), ("0 de 20", False, -1))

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

    def test_todas_as_questoes_cabem_na_janela_sem_cortar_alternativa(self):
        refs = self.abrir()
        dialogo = refs["dialogo"]
        for area in (*simulado.AREAS, ""):
            self.comecar(refs, quantidade=40, area=area)
            for n in range(len(refs["estado"]["prova"].itens)):
                refs["ir_para"](n)
                dialogo.update_idletasks()
                self.assertLessEqual(max(r.winfo_reqwidth() for r in refs["alternativas"]), gui.LARGURA_DO_TEXTO, (area, n))
                self.assertLessEqual(dialogo.winfo_reqwidth(), 940, (area, n))
                self.assertLessEqual(dialogo.winfo_reqheight(), 600, (area, n))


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

    def ir(self, acao, dados=None):
        tela = t.validar(celular.agir(acao, dados or {}, {}))
        self.assertLessEqual(len(tela["blocos"]), t.MAX_BLOCOS)
        return tela

    def tocar(self, tela, rotulo):
        """Toca no único botão da tela cujo rótulo começa com `rotulo`."""
        achados = [(acao, dados) for r, acao, dados in itens(tela) if r.startswith(rotulo)]
        self.assertEqual(len(achados), 1, (rotulo, [r for r, _, _ in itens(tela)]))
        return self.ir(*achados[0])

    def comecar(self, quantidade=10, area=0, semente=5):
        with mock.patch.object(celular.random, "randrange", return_value=semente):
            return self.ir("comecar", {"q": quantidade, "a": area})

    def jogar(self, tela, prova, jogadas):
        for item, jogada in zip(prova.itens, jogadas):
            posicao = item.certa if jogada == "certa" else (item.certa + 1) % 4
            tela = self.tocar(tela, "⏭" if jogada == "pular" else f"{'ABCD'[posicao]})")
        return tela

    def test_o_comeco_mostra_as_3_quantidades_e_diz_que_ainda_nao_ha_prova(self):
        tela = t.validar(celular.abrir())
        self.assertEqual(tela["titulo"], "🏁 Simulado de prova técnica")
        self.assertEqual([(r, a) for r, a, _ in itens(tela)], [("10 questões", "quantas"), ("20 questões", "quantas"), ("40 questões", "quantas"),
                                                               ("📖 10 questões", "quantas"), ("📖 20 questões", "quantas"), ("📖 40 questões", "quantas")])  # As 3 últimas: modo estudo
        self.assertIn("Você ainda não fez nenhuma prova.", conteudo(tela))
        self.assertEqual([b["t"] for b in tela["blocos"]].count("tabela"), 0)
        detalhes = [i["detalhe"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
        self.assertEqual(detalhes, ["Tempo: 15 min 00 s", "Tempo: 30 min 00 s", "Tempo: 1 h 00 min", "Sem relógio", "Sem relógio", "Sem relógio"])

    def test_escolher_a_quantidade_mostra_todas_as_areas_e_cada_uma_das_8(self):
        tela = self.ir("quantas", {"q": 40})
        self.assertEqual([r for r, _, _ in itens(tela)], ["Todas as áreas", *simulado.AREAS, "← Voltar"])
        self.assertEqual({a for _, a, _ in itens(tela)}, {"comecar", "abrir"})
        self.assertEqual([d["a"] for _, a, d in itens(tela) if a == "comecar"], list(range(9)))
        self.assertEqual({d["q"] for _, a, d in itens(tela) if a == "comecar"}, {40})
        detalhes = [i["detalhe"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
        self.assertEqual(detalhes[0], "40 questões, sorteadas das 8 áreas • 1 h 00 min")
        self.assertEqual(set(detalhes[1:]), {"10 questões • 15 min 00 s"})  # Uma área só tem 10 questões

    def test_comecar_mostra_a_questao_1_com_as_alternativas_na_ordem_da_prova(self):
        item = simulado.montar(5, 20).itens[0]
        tela = self.comecar(20)
        self.assertIn("Questão 1 de 20", conteudo(tela))
        self.assertIn(item.questao.area, conteudo(tela))
        self.assertIn("Limite da prova: 30 min 00 s", conteudo(tela))
        self.assertIn(item.questao.enunciado, conteudo(tela))
        respostas = [(r, d) for r, a, d in itens(tela) if a == "responder"]
        self.assertEqual([r for r, _ in respostas], [f"{'ABCD'[p]}) {x}" for p, x in enumerate(item.textos)])
        self.assertEqual([d for _, d in respostas], [{"s": 5, "q": 20, "a": 0, "i": 1000, "r": "", "o": p, "m": 0} for p in range(4)])
        self.assertEqual([r for r, a, _ in itens(tela) if a != "responder"], ["⏭ Pular", "✔ Entregar agora"])

    def test_uma_prova_inteira_toda_certa_do_comeco_ao_fim(self):
        areas = self.tocar(t.validar(celular.abrir()), "10 questões")
        self.assertIn("Questão 1 de 10  •  Windows", conteudo(self.tocar(areas, "Windows")))  # Escolher a área já começa a prova
        tela = self.comecar(10)
        prova = simulado.montar(5, 10)
        for n, item in enumerate(prova.itens):
            self.assertIn(f"Questão {n + 1} de 10", conteudo(tela))
            self.assertIn(item.questao.enunciado, conteudo(tela))
            self.assertEqual("Limite da prova" in conteudo(tela), n == 0)  # O aviso do tempo só na primeira
            self.relogio.agora += 60
            tela = self.tocar(tela, f"{'ABCD'[item.certa]})")
        self.assertEqual(tela["blocos"][0], {"t": "aviso", "texto": "Nota 100 de 100", "ok": True})
        self.assertIn("10 de 10 questões certas. Tempo: 10 min 00 s de 15 min 00 s.", conteudo(tela))
        self.assertIn("Sua primeira prova: 100. Melhor nota: 100.", conteudo(tela))
        self.assertIn("Nenhum erro", conteudo(tela))
        self.assertNotIn("Questões erradas", conteudo(tela))
        self.assertEqual([b["t"] for b in tela["blocos"]].count("tabela"), 1)
        self.assertEqual([r for r, _, _ in itens(tela)], ["🔁 Nova prova"])
        self.assertEqual(itens(tela)[0][1], "abrir")  # A ação reservada: volta ao começo
        self.assertEqual(len(simulado.historico()["provas"]), 1)
        com_historico = t.validar(celular.abrir())
        self.assertIn("Sua primeira prova: 100.", conteudo(com_historico))
        self.assertEqual([b["t"] for b in com_historico["blocos"]].count("tabela"), 1)

    def test_resultado_com_erros_pulos_tempo_nota_por_area_e_texto_para_copiar(self):
        prova = simulado.montar(7, 10)
        jogadas = ["certa"] * 6 + ["errada"] * 2 + ["pular", "certa"]
        tela = self.comecar(10, semente=7)
        self.relogio.agora += 125  # O celular só olha a hora na entrega
        tela = self.jogar(tela, prova, jogadas)
        esperado = simulado.corrigir(prova, [None if j == "pular" else i.certa if j == "certa" else (i.certa + 1) % 4 for i, j in zip(prova.itens, jogadas)], 125)
        self.assertEqual((esperado.acertos, esperado.em_branco, esperado.nota), (7, 1, 70))
        self.assertEqual(tela["blocos"][0], {"t": "aviso", "texto": "Nota 70 de 100", "ok": True})
        self.assertIn(f"{esperado.acertos} de 10 questões certas, 1 em branco. Tempo: 2 min 05 s de 15 min 00 s.", conteudo(tela))
        tabela = next(b for b in tela["blocos"] if b["t"] == "tabela")
        self.assertEqual(tabela["colunas"], ["Área", "Acertos", "Nota"])
        self.assertEqual(tabela["linhas"], [[a, f"{c} de {n}", str(nota)] for a, c, n, nota in esperado.por_area])
        for r in esperado.revisar:
            self.assertIn(simulado.linha_de_revisao(r), conteudo(tela))
        self.assertIn(f"Questões erradas ({len(esperado.erradas)})", conteudo(tela))
        for e in esperado.erradas:
            self.assertIn(simulado.texto_da_errada(e), [b["texto"] for b in tela["blocos"] if b["t"] == "texto"])
        copia = next(b for b in tela["blocos"] if b["t"] == "copiar")
        self.assertEqual(copia["texto"].split("\n", 1)[1], simulado.texto_do_resultado(esperado, limite=t.MAX_COPIA).split("\n", 1)[1])  # A 1ª linha tem a hora

    def test_entregar_agora_pede_confirmacao_e_voltar_mostra_a_mesma_questao(self):
        prova = simulado.montar(5, 10)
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
        self.assertEqual(len(simulado.historico()["provas"]), 1)

    def test_uma_so_questao_que_falta_diz_conta_no_singular(self):
        dados = {"s": 5, "q": 10, "a": 0, "i": 1000, "r": "012301230"}
        self.assertIn("respondeu 9 de 10 questões; 1 conta como erro", conteudo(self.ir("entregar", dados)))
        self.assertIn("Nota", conteudo(self.ir("confirmar", dados)))
        self.assertIn("Questão 10 de 10", conteudo(self.ir("voltar", dados)))

    def test_passar_do_limite_avisa_mas_corrige_e_o_tempo_nunca_passa_de_um_dia(self):
        dados = {"s": 5, "q": 10, "a": 0, "i": 1000, "r": "012301230", "o": 0}
        self.relogio.agora = 1000 + 901
        tela = self.ir("responder", dados)
        self.assertIn("⏱ Passou do tempo da prova", conteudo(tela))
        self.assertIn("Tempo: 15 min 01 s de 15 min 00 s", conteudo(tela))
        self.relogio.agora = 1000 + 10 * 86400
        self.assertIn("Tempo: 24 h 00 min de 15 min 00 s", conteudo(self.ir("responder", {**dados, "i": 1000})))
        self.relogio.agora = 500  # Relógio do PC voltou no tempo: não dá tempo negativo
        self.assertIn("Tempo: 0 s de 15 min 00 s", conteudo(self.ir("responder", dados)))

    def test_o_mesmo_toque_duas_vezes_nao_grava_a_prova_duas_vezes(self):
        dados = {"s": 5, "q": 10, "a": 0, "i": 1000, "r": "012301230", "o": 2}
        primeira, segunda = self.ir("responder", dados), self.ir("responder", dados)
        self.assertEqual(len(simulado.historico()["provas"]), 1)
        sem_copia = lambda tela: [b for b in tela["blocos"] if b["t"] != "copiar"]  # noqa: E731 - A cópia traz a hora da prova
        self.assertEqual(sem_copia(primeira), sem_copia(segunda))
        self.ir("responder", {**dados, "i": 1001})  # Outra prova (outra hora de começo) entra
        self.assertEqual(len(simulado.historico()["provas"]), 2)

    def test_prova_de_uma_area_so_tem_so_10_questoes_dela(self):
        tela = self.comecar(40, area=3)
        self.assertIn("Questão 1 de 10", conteudo(tela))
        for n in range(10):
            self.assertIn(f"Questão {n + 1} de 10  •  Linux básico", conteudo(tela))
            tela = self.tocar(tela, "⏭")
        self.assertIn("Prova toda em branco", conteudo(tela))
        self.assertIn("Limite da prova: 15 min 00 s", conteudo(self.comecar(40, area=3)))

    def test_prova_toda_pulada_vale_zero_e_nao_entra_no_historico(self):
        tela = self.comecar(40)
        for n in range(40):  # Em cada tela os dados dos botões cabem no limite (a conferência derruba se passar)
            self.assertIn(f"Questão {n + 1} de 40", conteudo(tela))
            tela = self.tocar(tela, "⏭")
        self.assertEqual(tela["blocos"][0], {"t": "aviso", "texto": "Nota 0 de 100", "ok": False})
        self.assertIn("40 em branco", conteudo(tela))
        self.assertIn("Prova toda em branco", conteudo(tela))
        self.assertEqual(simulado.historico()["provas"], [])

    def test_o_pior_caso_de_40_erradas_cabe_nos_limites_da_tela(self):
        prova = simulado.montar(3, 40)
        dados = {"s": 3, "q": 40, "a": 0, "i": 1000, "r": "".join(str((i.certa + 1) % 4) for i in prova.itens[:39]), "o": (prova.itens[39].certa + 1) % 4}
        bruta = celular.agir("responder", dados, {})  # Antes da conferência, que cortaria sem avisar
        self.assertLessEqual(len(bruta["blocos"]), t.MAX_BLOCOS)
        for b in bruta["blocos"]:
            self.assertLessEqual(len(b.get("texto", "")), t.MAX_COPIA if b["t"] == "copiar" else t.MAX_TEXTO)
        self.assertEqual(t.validar(bruta)["blocos"], bruta["blocos"])  # A conferência não corta nada
        self.assertIn("Questões erradas (40)", conteudo(bruta))
        self.assertTrue(next(b for b in bruta["blocos"] if b["t"] == "copiar")["texto"].startswith("Simulado de prova técnica"))

    def test_banco_ocupado_nao_derruba_a_funcao(self):
        with mock.patch.object(simulado, "historico", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertIn("Não consegui ler o histórico agora.", conteudo(t.validar(celular.abrir())))
        with mock.patch.object(simulado, "registrar", side_effect=sqlite3.OperationalError("database is locked")):
            tela = self.ir("responder", {"s": 5, "q": 10, "a": 0, "i": 1000, "r": "012301230", "o": 0})
        self.assertIn("Não consegui guardar esta prova no histórico agora.", conteudo(tela))
        self.assertTrue(tela["blocos"][0]["texto"].startswith("Nota "))

    def test_dados_que_nao_fazem_sentido_dao_erro_e_nao_uma_tela(self):
        bons = {"s": 5, "q": 10, "a": 0, "i": 1000, "r": "012", "o": 0}
        ruins = {"s": (-1, 10 ** 9 + 1, "5", 5.0, True, None), "q": (5, 11, 41, "10", 10.0, True, None), "a": (-1, 9, "0", 0.0, True, None),
                 "i": (-1, 4_000_000_001, "1000", 1000.5, True, None), "r": (5, ["0"], "9", "0x", "0" * 11, None, "-" * 41), "o": (-1, 4, "1", 1.5, True, None)}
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
        for acao in ("quantas", "comecar"):
            for q in (0, 11, 41, "10", None, True):
                with self.assertRaises(ValueError, msg=(acao, q)):
                    celular.agir(acao, {"q": q, "a": 0}, {})
        for a in (-1, 9, "1", None, True):
            with self.assertRaises(ValueError, msg=("comecar", a)):
                celular.agir("comecar", {"q": 10, "a": a}, {})

    def test_responder_depois_da_ultima_questao_e_mais_respostas_que_questoes_dao_erro(self):
        completa = {"s": 5, "q": 10, "a": 0, "i": 1000, "r": "0123012301", "o": 0}
        for acao in ("responder", "pular"):
            with self.assertRaises(ValueError, msg=acao):
                celular.agir(acao, completa, {})
        self.assertIn("Nota", conteudo(self.ir("entregar", completa)))  # Com todas respondidas, entregar vai direto ao resultado
        with self.assertRaises(ValueError):
            celular.agir("entregar", {**completa, "r": completa["r"] + "0"}, {})
        with self.assertRaises(ValueError):  # 20 respostas numa prova de área (10 questões)
            celular.agir("entregar", {**completa, "a": 2, "q": 20, "r": "0" * 11}, {})

    def test_acao_desconhecida_volta_para_o_comeco(self):
        self.assertEqual(self.ir("nada", {"q": 10}), t.validar(celular.abrir()))

    def test_funciona_pelo_motor_do_celular_quando_entrar_na_lista(self):
        com_a_nova = tuple(dict.fromkeys((*t.ADAPTADORES, "celular_simulado")))
        with mock.patch.object(t, "ADAPTADORES", com_a_nova), mock.patch.dict(t._cache, {"modulos": None}):
            ids = [f.ID for f in t.funcoes()]
            self.assertIn("simulado", ids)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertIn(celular.TITULO, [i["rotulo"] for b in t.indice()["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
            self.assertEqual(t.agir("simulado"), t.validar(celular.abrir()))
            self.assertEqual(t.agir("simulado", "quantas", {"q": 10})["titulo"], celular.TITULO)
            with self.assertRaises(ValueError):
                t.agir("simulado", "quantas", {"q": 11})

    def test_o_modulo_tem_o_que_o_motor_pede(self):
        self.assertRegex(celular.ID, r"^[a-z0-9_]{1,30}$")
        self.assertGreater(ord(celular.TITULO[0]), 0x2000)  # Começa com emoji
        self.assertTrue(40 < len(celular.RESUMO) < 200 and ". " not in celular.RESUMO)
        self.assertEqual(list(inspect.signature(celular.abrir).parameters), [])
        self.assertEqual(list(inspect.signature(celular.agir).parameters), ["acao", "dados", "campos"])


class TestRegrasDeArquitetura(unittest.TestCase):
    """Os 3 módulos do simulado seguem as regras do projeto (conferidas no código, sem executar nada)."""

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
        for nome in ("simulado_tecnico", "celular_simulado"):
            arvore, nomes = self.importados(nome)
            proibidos = sorted(i for i in nomes if i.split(".")[0] in ("tkinter", "customtkinter", "selenium") or i.endswith("_gui") or i == "modules.utils")
            self.assertEqual(proibidos, [], nome)
            self.assertTrue(ast.get_docstring(arvore), nome)

    def test_a_janela_nao_pilota_o_navegador_nem_chama_ia(self):
        arvore, nomes = self.importados("simulado_tecnico_gui")
        self.assertEqual(sorted(i for i in nomes if i.startswith(("selenium", "modules.gemini_api", "modules.claude_api", "modules.ia_cliente"))), [])
        self.assertTrue(ast.get_docstring(arvore))

    def test_nenhum_modulo_do_simulado_usa_ia_nem_rede(self):
        for nome in ("simulado_tecnico", "simulado_tecnico_gui", "celular_simulado"):
            _, nomes = self.importados(nome)
            self.assertEqual(sorted(i for i in nomes if i.split(".")[0] in ("requests", "urllib", "http", "socket", "smtplib", "subprocess")), [], nome)


if __name__ == "__main__":
    unittest.main()
