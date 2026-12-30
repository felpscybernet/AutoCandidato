"""Fila de chamados: a tabela impacto × urgência e os ajustes (segurança, VIP), os desempates, as 12 rodadas (o que cada nível promete e que a ordem de referência sai sempre das
regras), a ordem sorteada na tela, a nota por pares, o "por que" de cada chamado, a melhor nota no banco do app (e só ela), a janela escondida e a função no celular. Tudo local:
pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import itertools
import os
import re
import sqlite3
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_fila_chamados as celular_fc
import modules.celular_telas as celular
import modules.fila_chamados as fc
import modules.fila_chamados_gui as fc_gui
import modules.ui_tema as tema
from modules.utils import remover_acentos

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
MEUS_MODULOS = ("fila_chamados", "fila_chamados_gui", "celular_fila_chamados")
ARROBA = chr(64)
MARCAS = ("google|microsoft|windows|amazon|aws|azure|oracle|ibm|cisco|nubank|totvs|whatsapp|telegram|zoom|slack|jira|docker|vmware|dell|lenovo|apple|samsung|intel|linkedin|"
          "github|facebook|excel|outlook|android|iphone")
NOMES = "maria|joao|jose|ana|carlos|pedro|paulo|lucas|marcos|fernanda|juliana|beatriz|renata|sergio|diego|henrique|tania|ricardo|marta|silva|souza|santos|oliveira|pereira"
# A ordem de cada rodada, calculada à mão pelas regras ao escrever os dados e conferida aqui contra o código (o módulo nunca guarda uma ordem pronta)
ESPERADA = {"r01": (3107, 3105, 3102, 3101, 3104), "r02": (3208, 3206, 3203, 3204, 3201), "r03": (3308, 3301, 3305, 3306, 3303), "r04": (3405, 3407, 3402, 3404, 3401),
            "r05": (3508, 3506, 3504, 3501, 3503), "r06": (3608, 3606, 3602, 3604, 3601), "r07": (3707, 3705, 3702, 3701, 3704), "r08": (3807, 3805, 3802, 3804, 3801),
            "r09": (3907, 3905, 3904, 3901, 3902), "r10": (4006, 4008, 4002, 4001, 4003), "r11": (4107, 4105, 4104, 4101, 4102), "r12": (4205, 4207, 4204, 4201, 4202)}
MAX_SEMENTE = 10 ** 9


def fonte(nome):
    with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
        return arquivo.read()


def novo(**mudancas):
    """Um chamado de teste (P4, incidente, sem segurança, sem VIP e sem espera), com as mudanças pedidas."""
    return fc.Chamado(1, "Título de teste", "Cargo · Setor", "Relato de teste.", 1, 1, fc.INCIDENTE, False, False, 2, 0, "")._replace(**mudancas)


def todos_os_chamados():
    return [(r, c) for r in fc.RODADAS for c in r.chamados]


def por_chegada(r):
    """A ordem ingênua de quem atende por ordem de chegada: o que espera há mais tempo primeiro."""
    return [c.id for c in sorted(r.chamados, key=lambda c: (-c.minutos, c.id))]


def por_barulho(r):
    """A ordem ingênua de quem atende quem reclama mais: pessoa importante primeiro, depois quem insiste mais e quem espera há mais tempo."""
    return [c.id for c in sorted(r.chamados, key=lambda c: (not c.vip, -c.barulho, -c.minutos, c.id))]


def todos_os_textos():
    textos = [fc.AVISO, fc.LEGENDA, *fc.NOMES_DO_IMPACTO.values(), *fc.NOMES_DA_URGENCIA.values(), *fc.NOMES_DOS_NIVEIS.values(), *[x for par in fc.REGRAS for x in par]]
    for r in fc.RODADAS:
        textos += [r.titulo, r.cenario, r.armadilha]
        textos += [x for c in r.chamados for x in (c.titulo, c.quem, c.relato, c.dica)]
    return textos


class SemBanco(unittest.TestCase):
    """Base dos testes que não podem tocar no banco do app: se algum tocar, falha na hora (e nenhum arquivo de banco nasce na pasta dos testes)."""
    def setUp(self):
        patch = mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app"))
        self.addCleanup(patch.stop)
        patch.start()


class TestTabelaEAjustes(SemBanco):
    def test_a_tabela_tem_as_nove_combinacoes_do_pedido(self):
        esperada = {(3, 3): 1, (3, 2): 2, (3, 1): 3, (2, 3): 2, (2, 2): 3, (2, 1): 4, (1, 3): 3, (1, 2): 4, (1, 1): 4}
        self.assertEqual(fc.MATRIZ, esperada)
        for (impacto, urgencia), p in esperada.items():
            self.assertEqual(fc.prioridade_pela_tabela(impacto, urgencia), p, (impacto, urgencia))
        self.assertEqual([k for k, p in esperada.items() if p == 1], [(3, 3)])  # Só o maior impacto com a maior urgência é crítico

    def test_a_prioridade_nunca_melhora_quando_o_impacto_ou_a_urgencia_crescem(self):
        for impacto, urgencia in itertools.product((1, 2, 3), repeat=2):
            if impacto < 3:
                self.assertLessEqual(fc.MATRIZ[(impacto + 1, urgencia)], fc.MATRIZ[(impacto, urgencia)])
            if urgencia < 3:
                self.assertLessEqual(fc.MATRIZ[(impacto, urgencia + 1)], fc.MATRIZ[(impacto, urgencia)])

    def test_as_linhas_da_matriz_mostram_do_maior_impacto_para_o_menor(self):
        self.assertEqual(fc.linhas_da_matriz(), [("3 · a empresa toda, ou pacientes afetados", "P3", "P2", "P1"), ("2 · um setor ou equipe", "P4", "P3", "P2"),
                                                 ("1 · uma pessoa", "P4", "P4", "P3")])
        self.assertEqual(len(fc.CABECALHO_DA_MATRIZ), len(fc.linhas_da_matriz()[0]))

    def test_impacto_ou_urgencia_fora_de_1_a_3_ou_que_nao_e_numero_inteiro_e_erro(self):
        for ruim in (0, 4, -1, "2", 2.0, None, True, [], {}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                fc.prioridade_pela_tabela(ruim, 1)
            with self.assertRaises(ValueError, msg=repr(ruim)):
                fc.prioridade_pela_tabela(1, ruim)

    def test_seguranca_sobe_um_nivel_e_nunca_passa_de_p1(self):
        for (impacto, urgencia), base in fc.MATRIZ.items():
            sem = novo(impacto=impacto, urgencia=urgencia)
            com = novo(impacto=impacto, urgencia=urgencia, seguranca=True)
            self.assertEqual(fc.prioridade(sem), base)
            self.assertEqual(fc.prioridade(com), max(1, base - 1), (impacto, urgencia))
        self.assertEqual([fc.prioridade(novo(impacto=i, urgencia=u, seguranca=True)) for i, u in ((1, 1), (2, 2), (2, 3), (3, 3))], [3, 2, 1, 1])  # P4→P3, P3→P2, P2→P1, P1 fica P1

    def test_pessoa_importante_e_insistencia_nao_mudam_a_prioridade_nem_a_chave(self):
        for (impacto, urgencia), seguranca in itertools.product(fc.MATRIZ, (False, True)):
            comum = novo(impacto=impacto, urgencia=urgencia, seguranca=seguranca, minutos=30)
            for mudado in (comum._replace(vip=True), comum._replace(barulho=3), comum._replace(vip=True, barulho=3), comum._replace(barulho=1)):
                self.assertEqual(fc.prioridade(mudado), fc.prioridade(comum))
                self.assertEqual(fc.chave(mudado), fc.chave(comum))
        a, b = novo(id=1, impacto=2, urgencia=2), novo(id=2, impacto=2, urgencia=2, vip=True, barulho=3)
        self.assertEqual([c.id for c in fc.ordenar([b, a])], [1, 2])  # O VIP com o mesmo impacto e a mesma urgência não passa na frente de quem chegou antes

    def test_os_prazos_de_treino_e_a_folga(self):
        self.assertEqual(fc.PRAZOS, {1: 15, 2: 60, 3: 240, 4: 480})
        self.assertEqual([fc.prazo(novo(impacto=i, urgencia=u)) for i, u in ((3, 3), (3, 2), (3, 1), (1, 1))], [15, 60, 240, 480])
        self.assertEqual(fc.prazo(novo(impacto=1, urgencia=2, seguranca=True)), 240)  # Segurança muda a prioridade e, com ela, o prazo
        self.assertEqual((fc.folga(novo(minutos=100)), fc.folga(novo(minutos=480)), fc.folga(novo(minutos=500))), (380, 0, -20))
        self.assertEqual((fc._folga_em_texto(novo(minutos=470)), fc._folga_em_texto(novo(minutos=480)), fc._folga_em_texto(novo(minutos=500))),
                         ("faltam 10 min", "o prazo acaba agora", "o prazo estourou há 20 min"))

    def test_a_prioridade_manda_mais_que_o_tipo_o_prazo_e_a_chegada(self):
        p2 = novo(id=9, impacto=2, urgencia=3, tipo=fc.REQUISICAO, minutos=0)  # P2, pedido, com muita folga e chegado por último
        p3 = novo(id=1, impacto=2, urgencia=2, tipo=fc.INCIDENTE, minutos=999)  # P3, incidente, prazo estourado há muito tempo
        self.assertEqual([c.id for c in fc.ordenar([p3, p2])], [9, 1])
        self.assertEqual(fc.criterio_entre(p2, p3), "prioridade")

    def test_na_mesma_prioridade_incidente_vem_antes_de_requisicao_mesmo_com_o_prazo_do_pedido_mais_perto(self):
        incidente = novo(id=7, impacto=2, urgencia=2, tipo=fc.INCIDENTE, minutos=0)  # P3 com 240 min de folga
        pedido = novo(id=3, impacto=2, urgencia=2, tipo=fc.REQUISICAO, minutos=239)  # P3 com 1 min de folga e número menor
        self.assertEqual([c.id for c in fc.ordenar([pedido, incidente])], [7, 3])
        self.assertEqual(fc.criterio_entre(incidente, pedido), "tipo")

    def test_na_mesma_prioridade_e_tipo_vence_o_prazo_mais_perto_de_estourar_e_o_estourado_vai_primeiro(self):
        folgado = novo(id=1, impacto=2, urgencia=2, minutos=100)  # 140 min de folga e número menor
        apertado = novo(id=2, impacto=2, urgencia=2, minutos=200)  # 40 min de folga
        estourado = novo(id=3, impacto=2, urgencia=2, minutos=300)  # estourou há 60 min
        self.assertEqual([c.id for c in fc.ordenar([folgado, apertado, estourado])], [3, 2, 1])
        self.assertEqual((fc.criterio_entre(estourado, apertado), fc.criterio_entre(apertado, folgado)), ("prazo", "prazo"))
        for tipo in (fc.INCIDENTE, fc.REQUISICAO):  # Entre dois pedidos o tipo empata e o prazo decide, como entre dois incidentes
            a, b = novo(id=1, tipo=tipo, minutos=10), novo(id=2, tipo=tipo, minutos=20)
            self.assertEqual(fc.criterio_entre(b, a), "prazo")

    def test_no_empate_final_chega_primeiro_o_numero_menor_em_qualquer_ordem_de_entrada(self):
        a, b = novo(id=3, tipo=fc.REQUISICAO, minutos=50), novo(id=5, tipo=fc.REQUISICAO, minutos=50)
        self.assertEqual([c.id for c in fc.ordenar([b, a])], [3, 5])
        self.assertEqual([c.id for c in fc.ordenar([a, b])], [3, 5])
        self.assertEqual(fc.criterio_entre(a, b), "chegada")

    def test_criterio_entre_devolve_o_primeiro_que_difere_e_nao_depende_de_quem_vem_primeiro(self):
        base = novo(id=1, impacto=2, urgencia=2, tipo=fc.INCIDENTE, minutos=100)
        casos = {"prioridade": base._replace(id=2, impacto=3, tipo=fc.REQUISICAO, minutos=0),  # Diferem em tudo: vale o primeiro critério
                 "tipo": base._replace(id=2, tipo=fc.REQUISICAO, minutos=200),
                 "prazo": base._replace(id=2, minutos=200),
                 "chegada": base._replace(id=2)}
        for nome, outro in casos.items():
            self.assertEqual(fc.criterio_entre(base, outro), nome)
            self.assertEqual(fc.criterio_entre(outro, base), nome)
        self.assertEqual(tuple(casos), fc.CRITERIOS)
        with self.assertRaises(ValueError):
            fc.criterio_entre(base, base)

    def test_mudar_um_dado_muda_a_ordem_como_o_esperado(self):
        chamados = {c.id: c for c in fc.rodada("r01").chamados}

        def ordem(mudancas):
            mudados = [c._replace(**mudancas[c.id]) if c.id in mudancas else c for c in chamados.values()]
            return tuple(c.id for c in fc.ordenar(mudados))

        self.assertEqual(ordem({}), ESPERADA["r01"])
        # O mouse (P4, pedido) vira um problema de todos e parado: sobe para P1 e, com o prazo já estourado, vai na frente até do prontuário
        self.assertEqual(ordem({3104: {"impacto": 3, "urgencia": 3, "tipo": fc.INCIDENTE, "minutos": 40}}), (3104, 3107, 3105, 3102, 3101))
        # Suspeita de invasão na impressora (P4 → P3, com menos folga que o sistema de convênios) passa na frente dele
        self.assertEqual(ordem({3101: {"seguranca": True}}), (3107, 3105, 3101, 3102, 3104))
        # O prontuário passa a afetar uma pessoa só: cai de P1 para P3 e vai depois da rede (P2) e do sistema de convênios (P3 com o prazo mais perto)
        self.assertEqual(ordem({3107: {"impacto": 1}}), (3105, 3102, 3107, 3101, 3104))
        # Pessoa importante, insistência e prazo estourado de um pedido que já é o último não mexem em nada (o tipo vem antes do prazo)
        self.assertEqual(ordem({3104: {"vip": True, "barulho": 3, "minutos": 500}}), ESPERADA["r01"])

    def test_a_ordem_nao_esta_escrita_a_mao_e_nao_depende_da_ordem_dos_dados(self):
        for r in fc.RODADAS:
            self.assertEqual(fc.ordem_de_referencia(r.id), tuple(c.id for c in sorted(r.chamados, key=fc.chave)))
            self.assertEqual(tuple(c.id for c in fc.ordenar(reversed(r.chamados))), fc.ordem_de_referencia(r.id))
            self.assertEqual(tuple(c.id for c in fc.ordenar(sorted(r.chamados, key=lambda c: c.titulo))), fc.ordem_de_referencia(r.id))
        nomes = {n.lower() for n in dir(fc)}
        self.assertEqual({n for n in nomes if "gabarito" in n or "esperada" in n or n.startswith("ordem_certa")}, set())
        for r in fc.RODADAS:  # Nenhuma estrutura do módulo repete a ordem como uma lista pronta de números
            self.assertFalse(any(isinstance(v, (list, tuple)) and tuple(v) == fc.ordem_de_referencia(r.id) for v in vars(fc).values()), r.id)


class TestRodadas(SemBanco):
    def test_sao_doze_rodadas_em_tres_niveis_de_quatro_com_id_titulo_e_cenario(self):
        self.assertEqual(len(fc.RODADAS), 12)
        self.assertEqual([r.numero for r in fc.RODADAS], list(range(1, 13)))
        self.assertEqual([r.nivel for r in fc.RODADAS], [1] * 4 + [2] * 4 + [3] * 4)
        self.assertEqual(len({r.id for r in fc.RODADAS}), 12)
        self.assertEqual(len({r.titulo for r in fc.RODADAS}), 12)
        for r in fc.RODADAS:
            self.assertRegex(r.id, r"^[a-z0-9_]{1,30}$")
            self.assertEqual(r.id, f"r{r.numero:02d}")
            self.assertEqual(fc.rodada(r.id), r)
            self.assertTrue(8 <= len(r.titulo) <= 40, r.id)
            self.assertTrue(30 <= len(r.cenario) <= 160 and r.cenario.endswith("."), r.id)
            self.assertEqual(fc.proxima_rodada(r.id), fc.RODADAS[r.numero % 12].id)
        self.assertEqual(fc.proxima_rodada("r12"), "r01")
        self.assertEqual(set(fc.NOMES_DOS_NIVEIS), {1, 2, 3})

    def test_cada_rodada_tem_cinco_chamados_de_numero_unico_e_a_numeracao_acompanha_a_chegada(self):
        numeros = [c.id for _, c in todos_os_chamados()]
        self.assertEqual((len(numeros), len(set(numeros))), (60, 60))  # Nem entre rodadas diferentes
        for r in fc.RODADAS:
            self.assertEqual(len(r.chamados), 5, r.id)
            for c in r.chamados:
                self.assertTrue(isinstance(c.id, int) and 1000 <= c.id <= 9999, c.id)  # Quatro dígitos: nada que lembre telefone ou documento
                self.assertEqual(fc.chamado(r.id, c.id), c)
            esperas = [c.minutos for c in sorted(r.chamados, key=lambda c: c.id)]
            self.assertEqual(esperas, sorted(esperas, reverse=True), r.id)  # Quem tem o número menor chegou antes e espera há mais tempo (ou há o mesmo tempo)

    def test_campos_de_cada_chamado_validos_e_textos_limpos(self):
        for r, c in todos_os_chamados():
            self.assertIn(c.impacto, (1, 2, 3))
            self.assertIn(c.urgencia, (1, 2, 3))
            self.assertIn(c.tipo, (fc.INCIDENTE, fc.REQUISICAO))
            self.assertIn(c.barulho, (1, 2, 3))
            self.assertIsInstance(c.seguranca, bool)
            self.assertIsInstance(c.vip, bool)
            self.assertTrue(isinstance(c.minutos, int) and 0 <= c.minutos <= 600, c.id)
            for texto in (c.titulo, c.quem, c.relato, c.dica):
                self.assertEqual(texto, " ".join(texto.split()), c.id)  # Sem espaço sobrando nem quebra de linha
            self.assertTrue(10 <= len(c.titulo) <= 60, c.id)
            self.assertRegex(c.quem, r"^[^·]+ · [^·]+$", c.id)  # Só cargo e setor, nunca o nome de uma pessoa
            frases = re.split(r"(?<=[.!?])\s+", c.relato)
            self.assertTrue(1 <= len(frases) <= 2 and c.relato.endswith("."), c.id)  # O relato tem uma ou duas frases
            self.assertTrue(30 <= len(c.relato) <= 260, c.id)
            if c.dica:
                self.assertTrue(30 <= len(c.dica) <= 200 and c.dica.endswith("."), c.id)
            self.assertEqual(len({x.titulo for x in r.chamados}), 5)

    def test_nivel_1_nao_tem_armadilha_nem_vip_nem_seguranca(self):
        for r in (r for r in fc.RODADAS if r.nivel == 1):
            self.assertEqual(r.armadilha, "", r.id)
            for c in r.chamados:
                self.assertEqual((c.vip, c.seguranca, c.dica, c.barulho <= 2), (False, False, "", True), c.id)
            self.assertGreaterEqual(len({fc.prioridade(c) for c in r.chamados}), 3, r.id)  # A fila mistura as prioridades: não é tudo igual

    def test_nivel_2_e_3_tem_um_vip_barulhento_de_prioridade_baixa_e_um_critico_calado(self):
        for r in (r for r in fc.RODADAS if r.nivel >= 2):
            vips = [c for c in r.chamados if c.vip]
            calados = [c for c in r.chamados if c.barulho == 1 and fc.prioridade(c) == 1]
            self.assertEqual(len(vips), 1, r.id)
            self.assertTrue(r.armadilha and len(r.armadilha) <= 400, r.id)
            self.assertGreaterEqual(fc.prioridade(vips[0]), 3, r.id)  # "Prioridade baixa": P3 ou P4
            self.assertEqual(vips[0].barulho, 3, r.id)
            self.assertTrue(vips[0].dica, r.id)
            self.assertGreaterEqual(len(calados), 1, r.id)
            for calado in calados:
                self.assertTrue(calado.dica, r.id)
            naive = por_barulho(r)  # Na ordem de quem reclama mais, o VIP vem antes de cada crítico calado...
            referencia = fc.ordem_de_referencia(r.id)  # ...e nas regras é o contrário
            for calado in calados:
                self.assertLess(naive.index(vips[0].id), naive.index(calado.id), r.id)
                self.assertLess(referencia.index(calado.id), referencia.index(vips[0].id), r.id)

    def test_nivel_2_e_so_o_barulho_e_nivel_3_traz_seguranca_prazos_no_limite_e_pedidos_misturados(self):
        for r in (r for r in fc.RODADAS if r.nivel == 2):
            self.assertFalse(any(c.seguranca for c in r.chamados), r.id)
        for r in (r for r in fc.RODADAS if r.nivel == 3):
            self.assertTrue(any(c.seguranca for c in r.chamados), r.id)
            self.assertTrue(any(fc.folga(c) <= 10 for c in r.chamados), r.id)  # Algum prazo está quase estourando (ou já estourou)
            self.assertEqual({c.tipo for c in r.chamados}, {fc.INCIDENTE, fc.REQUISICAO}, r.id)
        self.assertGreaterEqual(sum(c.tipo == fc.REQUISICAO for r in fc.RODADAS if r.nivel == 3 for c in r.chamados), 5)  # Os pedidos estão por toda parte, não só em uma rodada

    def test_a_ordem_ingenua_por_chegada_e_a_por_quem_reclama_mais_tiram_menos_de_100(self):
        for r in fc.RODADAS:
            self.assertLess(fc.nota_da_ordem(r.id, por_chegada(r)), 100, r.id)
            if r.nivel >= 2:
                self.assertLess(fc.nota_da_ordem(r.id, por_barulho(r)), 100, r.id)
                self.assertLessEqual(fc.nota_da_ordem(r.id, por_barulho(r)), 60, r.id)  # Cair na armadilha custa pelo menos 4 pares trocados

    def test_todos_os_criterios_de_desempate_aparecem_e_o_tipo_aparece_com_e_sem_conflito_de_prazo(self):
        usados, conflito, sem_conflito = set(), 0, 0
        for r in fc.RODADAS:
            ordenados = fc.ordenar(r.chamados)
            for a, b in zip(ordenados, ordenados[1:]):
                criterio = fc.criterio_entre(a, b)
                usados.add(criterio)
                if criterio == "tipo":
                    conflito += fc.folga(b) < fc.folga(a)
                    sem_conflito += fc.folga(b) >= fc.folga(a)
        self.assertEqual(usados, set(fc.CRITERIOS))
        self.assertGreaterEqual(conflito, 2)  # O pedido com o prazo mais perto de acabar espera pelo incidente
        self.assertGreaterEqual(sem_conflito, 2)

    def test_a_ordem_de_cada_rodada_e_estrita_sem_empate_sem_criterio(self):
        for r in fc.RODADAS:
            chaves = [fc.chave(c) for c in r.chamados]
            self.assertEqual(len(set(chaves)), 5, r.id)
            for a, b in itertools.combinations(r.chamados, 2):
                self.assertIn(fc.criterio_entre(a, b), fc.CRITERIOS)
                self.assertEqual(fc.chave(a) < fc.chave(b), fc.ordem_de_referencia(r.id).index(a.id) < fc.ordem_de_referencia(r.id).index(b.id))
            self.assertEqual(sorted(fc.ordem_de_referencia(r.id)), sorted(c.id for c in r.chamados), r.id)

    def test_a_ordem_de_referencia_de_cada_rodada_confere_com_a_conta_feita_a_mao(self):
        self.assertEqual({r.id: fc.ordem_de_referencia(r.id) for r in fc.RODADAS}, ESPERADA)

    def test_a_seguranca_cobre_todas_as_subidas_e_a_pessoa_importante_nunca_e_p1_ou_p2(self):
        subidas = {(fc.prioridade_pela_tabela(c.impacto, c.urgencia), fc.prioridade(c)) for _, c in todos_os_chamados() if c.seguranca}
        self.assertEqual(subidas, {(4, 3), (3, 2), (2, 1), (1, 1)})
        self.assertTrue(all(fc.prioridade(c) >= 3 for _, c in todos_os_chamados() if c.vip))
        self.assertEqual({fc.prioridade(c) for _, c in todos_os_chamados()}, {1, 2, 3, 4})
        self.assertEqual({c.tipo for _, c in todos_os_chamados()}, {fc.INCIDENTE, fc.REQUISICAO})

    def test_os_dois_chamados_iguais_so_se_desempatam_pela_chegada(self):
        iguais = [(a, b) for r in fc.RODADAS for a, b in itertools.combinations(r.chamados, 2) if fc.criterio_entre(a, b) == "chegada"]
        self.assertEqual([(a.id, b.id) for a, b in iguais], [(4201, 4202)])

    def test_textos_sem_numero_comprido_versao_arroba_endereco_pasta_ip_marca_ou_nome_de_pessoa(self):
        tudo = "\n".join(todos_os_textos() + [fonte(m) for m in MEUS_MODULOS])
        proibidos = ((r"\d{9,}", "número comprido (telefone ou documento)"), (r"\b5\.0\.\d+\b", "número de versão do app"), (ARROBA, "arroba"), (r"https?:|www\.", "endereço de site"),
                     (r"[A-Za-z]:\\", "pasta do computador"), (r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "endereço de rede"), (r"R\$|US\$", "preço"))
        for padrao, nome in proibidos:
            achou = re.search(padrao, tudo)
            self.assertIsNone(achou, f"{nome}: {achou and achou.group(0)}")
        so_os_dados = remover_acentos("\n".join(todos_os_textos())).lower()
        for padrao, nome in ((rf"\b({MARCAS})\b", "empresa ou marca"), (rf"\b({NOMES})\b", "nome de pessoa")):
            achou = re.search(padrao, so_os_dados)
            self.assertIsNone(achou, f"{nome}: {achou and achou.group(0)}")

    def test_os_textos_ensinados_dizem_o_que_o_pedido_manda(self):
        regras = " ".join(f"{nome} {texto}" for nome, texto in fc.REGRAS)
        for trecho in ("P1 (crítica) a P4 (baixa)", "sobe a prioridade em um nível", "nunca passa de P1", "não mudam o impacto nem a urgência", "avise a pessoa e informe o prazo",
                       "incidente (algo que funcionava e parou) antes da requisição", "mais perto de estourar o prazo de resposta", "o que chegou primeiro",
                       "P1 15 minutos, P2 60, P3 240 e P4 480", "inventados"):
            self.assertIn(trecho, regras)
        for trecho in ("inventados", "de memória", "estilo do ITIL", "sem IA", "outra tabela e outros prazos"):
            self.assertIn(trecho, fc.AVISO)
        for trecho in ("1 uma pessoa", "2 um setor ou equipe", "3 a empresa toda, ou pacientes afetados", "1 pode esperar", "2 atrapalha, mas há contorno", "3 trabalho"):
            self.assertIn(trecho, fc.LEGENDA)


class TestOrdemNaTela(SemBanco):
    def test_a_mesma_semente_da_sempre_a_mesma_ordem_com_os_cinco_chamados(self):
        for r in fc.RODADAS:
            for semente in (0, 1, 12345, MAX_SEMENTE):
                ordem = fc.ordem_na_tela(r.id, semente)
                self.assertEqual(ordem, fc.ordem_na_tela(r.id, semente))
                self.assertEqual(sorted(ordem), sorted(c.id for c in r.chamados))

    def test_a_ordem_na_tela_nunca_e_a_de_referencia_e_muda_com_a_semente(self):
        for r in fc.RODADAS:
            referencia = list(fc.ordem_de_referencia(r.id))
            ordens = [tuple(fc.ordem_na_tela(r.id, s)) for s in range(300)]
            self.assertNotIn(tuple(referencia), ordens, r.id)
            self.assertGreater(len(set(ordens)), 40, r.id)  # O sorteio varia de verdade (são 120 ordens possíveis)

    def test_se_o_sorteio_cair_na_ordem_de_referencia_a_lista_gira_uma_posicao(self):
        referencia = fc.ordem_de_referencia("r05")

        class SorteioPronto:  # Um sorteio que já deixa a lista na ordem certa: o pior caso
            def __init__(self, _semente):
                pass

            def shuffle(self, lista):
                lista.sort(key=referencia.index)

        with mock.patch.object(fc.random, "Random", SorteioPronto):
            ordem = fc.ordem_na_tela("r05", 7)
        self.assertEqual(ordem, list(referencia[1:] + referencia[:1]))
        self.assertNotEqual(tuple(ordem), referencia)

    def test_semente_que_nao_serve_e_rodada_que_nao_existe_sao_erro(self):
        for ruim in (-1, MAX_SEMENTE + 1, "5", 1.5, None, True, [1], {}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                fc.ordem_na_tela("r01", ruim)
        for ruim in ("nao_existe", "", None, 5, ["r01"], {"a": 1}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                fc.ordem_na_tela(ruim, 1)

    def test_a_semente_nova_fica_dentro_do_limite(self):
        sementes = [fc.nova_semente() for _ in range(200)]
        self.assertTrue(all(isinstance(s, int) and 0 <= s < MAX_SEMENTE for s in sementes))
        self.assertGreater(len(set(sementes)), 150)


class TestNotaEResultado(SemBanco):
    def test_ordem_certa_vale_100_invertida_0_e_uma_troca_de_vizinhos_vale_90(self):
        for r in fc.RODADAS:
            ref = list(fc.ordem_de_referencia(r.id))
            self.assertEqual(fc.nota_da_ordem(r.id, ref), 100)
            self.assertEqual(fc.nota_da_ordem(r.id, ref[::-1]), 0)
            for k in range(4):
                trocada = list(ref)
                trocada[k], trocada[k + 1] = trocada[k + 1], trocada[k]
                self.assertEqual(fc.nota_da_ordem(r.id, trocada), 90, (r.id, k))
            self.assertEqual(fc.pares_certos(r.id, ref), (10, 10))
            self.assertEqual(fc.pares_certos(r.id, ref[::-1]), (0, 10))

    def test_a_nota_de_todas_as_120_ordens_confere_com_a_conta_feita_a_mao(self):
        ref = fc.ordem_de_referencia("r01")
        notas = []
        for ordem in itertools.permutations(ref):
            certos = sum(ref.index(a) < ref.index(b) for a, b in itertools.combinations(ordem, 2))  # Conta independente da do módulo
            self.assertEqual(fc.pares_certos("r01", ordem), (certos, 10))
            self.assertEqual(fc.nota_da_ordem("r01", list(ordem)), certos * 10)
            notas.append(certos * 10)
        self.assertEqual((len(notas), notas.count(100), notas.count(0), min(notas), max(notas)), (120, 1, 1, 0, 100))
        self.assertEqual(sorted(set(notas)), list(range(0, 101, 10)))

    def test_um_chamado_fora_do_lugar_custa_pares_e_nao_so_uma_posicao(self):
        ref = list(fc.ordem_de_referencia("r02"))
        primeiro_no_fim = ref[1:] + ref[:1]  # O que era o primeiro vai para o último: erra os 4 pares dele
        self.assertEqual(fc.nota_da_ordem("r02", primeiro_no_fim), 60)
        ultimo_na_frente = ref[-1:] + ref[:-1]
        self.assertEqual(fc.nota_da_ordem("r02", ultimo_na_frente), 60)

    def test_as_estrelas_e_a_nota_boa_nos_limites(self):
        self.assertEqual(fc.NOTA_BOA, 80)
        self.assertEqual([fc.estrelas(n) for n in (100, 90, 80, 79, 70, 60, 59, 10, 0)], [3, 2, 2, 1, 1, 1, 0, 0, 0])
        self.assertEqual([fc.estrelas_em_texto(n) for n in range(4)], ["☆☆☆", "★☆☆", "★★☆", "★★★"])

    def test_o_veredito_muda_nos_limites_da_nota(self):
        textos = [fc.veredito(n) for n in (100, 90, 80, 79, 60, 59, 0)]
        self.assertEqual(textos[1], textos[2])
        self.assertEqual(textos[3], textos[4])
        self.assertEqual(textos[5], textos[6])
        self.assertEqual(len({textos[0], textos[1], textos[3], textos[5]}), 4)

    def test_ordem_incompleta_repetida_ou_de_outra_rodada_e_erro_e_a_parcial_vale_so_em_ordem_valida(self):
        ref = list(fc.ordem_de_referencia("r01"))
        ruins = ([], ref[:4], ref + [3105], [ref[0]] * 5, ref[:4] + [3208], ref[:4] + ["3101"], ref[:4] + [True], ref[:4] + [None], ref[:4] + [[3101]], "3107 3105", None, 5,
                 {3107: 1, 3105: 2, 3102: 3, 3101: 4, 3104: 5}, set(ref), iter(ref))
        for ruim in ruins:
            for funcao in (fc.conferir, fc.nota_da_ordem, fc.pares_certos):
                with self.assertRaises(ValueError, msg=f"{funcao.__name__} {ruim!r}"):
                    funcao("r01", ruim)
        self.assertEqual(fc.ordem_valida("r01", ref[:2]), tuple(ref[:2]))  # A ordem parcial vale (é a fila sendo montada)
        self.assertEqual(fc.ordem_valida("r01", []), ())
        self.assertEqual(fc.ordem_valida("r01", tuple(ref), completa=True), tuple(ref))
        with self.assertRaises(ValueError):
            fc.ordem_valida("r01", ref[:2], completa=True)
        with self.assertRaises(ValueError):
            fc.ordem_valida("nao_existe", ref)

    def test_conferir_traz_tudo_junto_e_nao_muda_o_que_o_chamador_passou(self):
        ref = list(fc.ordem_de_referencia("r09"))
        minha = ref[1:] + ref[:1]
        copia = list(minha)
        r = fc.conferir("r09", minha)
        self.assertEqual(minha, copia)
        self.assertEqual((r.rodada.id, r.ordem, r.referencia, r.certos, r.total, r.nota, r.estrelas), ("r09", tuple(minha), tuple(ref), 6, 10, 60, 1))
        self.assertEqual([e.chamado.id for e in r.explicacoes], ref)
        self.assertEqual(fc.conta_da_nota(r), "6 de 10 pares de chamados ficaram na ordem relativa certa = 60 de 100.")
        self.assertEqual(fc.conferir("r09", tuple(ref)).nota, 100)
        with self.assertRaises(ValueError):
            fc.conferir("nao_existe", ref)

    def test_a_comparacao_mostra_a_sua_ordem_ao_lado_da_de_referencia(self):
        ref = list(fc.ordem_de_referencia("r01"))
        linhas = fc.linhas_da_comparacao("r01", ref[::-1])
        self.assertEqual([l[0] for l in linhas], ["1º", "2º", "3º", "4º", "5º"])
        self.assertEqual([l[1] for l in linhas], [fc.descricao_curta("r01", i) for i in ref[::-1]])
        self.assertEqual([l[2] for l in linhas], [fc.descricao_curta("r01", i) for i in ref])
        self.assertEqual(linhas[0][2], "3107 · P1 · Prontuário eletrônico fora do ar")
        with self.assertRaises(ValueError):
            fc.linhas_da_comparacao("r01", ref[:3])


class TestExplicacoes(SemBanco):
    def textos(self, rodada_id):
        return {e.chamado.id: e.texto for e in fc.explicar(rodada_id)}

    def test_uma_explicacao_por_chamado_na_ordem_de_referencia_com_a_prioridade_no_cabecalho(self):
        for r in fc.RODADAS:
            explicacoes = fc.explicar(r.id)
            self.assertEqual([e.chamado.id for e in explicacoes], list(fc.ordem_de_referencia(r.id)))
            self.assertEqual([e.posicao for e in explicacoes], [1, 2, 3, 4, 5])
            for e in explicacoes:
                self.assertEqual(e.prioridade, fc.prioridade(e.chamado))
                self.assertEqual(e.cabecalho, f"{e.posicao}º · {e.chamado.id} · {e.chamado.titulo} — {fc.rotulo_com_nome(e.prioridade)}")
                self.assertEqual(e.texto, " ".join(e.texto.split()))

    def test_a_conta_da_prioridade_sai_dos_numeros_de_cada_chamado(self):
        textos = self.textos("r01")
        self.assertIn("Impacto 3 (a empresa toda, ou pacientes afetados) × urgência 3 (trabalho parado ou risco imediato) = P1 (crítica).", textos[3107])
        self.assertIn("Impacto 1 (uma pessoa) × urgência 2 (atrapalha, mas há contorno) = P4 (baixa).", textos[3101])
        for r, c in todos_os_chamados():
            base = fc.prioridade_pela_tabela(c.impacto, c.urgencia)
            self.assertIn(f"= {fc.rotulo_com_nome(base)}.", self.textos(r.id)[c.id])

    def test_seguranca_mostra_a_subida_ou_diz_que_a_prioridade_nunca_passa_de_p1(self):
        self.assertIn("Suspeita de invasão ou vazamento sobe um nível: P3 (média).", self.textos("r09")[3904])
        self.assertIn("Suspeita de invasão ou vazamento sobe um nível: P1 (crítica).", self.textos("r09")[3907])
        self.assertIn("Suspeita de invasão ou vazamento sobe um nível, mas já era P1 e a prioridade nunca passa disso.", self.textos("r12")[4205])
        for r, c in todos_os_chamados():
            self.assertEqual("Suspeita de invasão ou vazamento" in self.textos(r.id)[c.id], c.seguranca, c.id)

    def test_pessoa_importante_so_muda_a_comunicacao(self):
        for r, c in todos_os_chamados():
            texto = self.textos(r.id)[c.id]
            self.assertEqual("a prioridade não muda, só a comunicação: avise a pessoa e informe o prazo." in texto, c.vip, c.id)
        self.assertIn("Pedido de pessoa importante (VIP)", self.textos("r09")[3902])

    def test_o_prazo_diz_quanto_falta_ou_quanto_estourou(self):
        self.assertIn("Prazo de treino de P1: 15 min; espera há 9 min, então faltam 6 min.", self.textos("r01")[3107])
        self.assertIn("Prazo de treino de P3: 240 min; espera há 250 min, então o prazo estourou há 10 min.", self.textos("r11")[4101])
        self.assertIn("espera há 12 min, então faltam 3 min.", self.textos("r12")[4205])

    def test_cada_posicao_cita_o_criterio_que_decidiu_entre_ela_e_a_anterior(self):
        frases = {"prioridade": "tem prioridade maior (", "tipo": "incidente vai antes", "prazo": "acaba antes (", "chegada": "chegou primeiro (número menor)"}
        for r in fc.RODADAS:
            ordenados = fc.ordenar(r.chamados)
            textos = self.textos(r.id)
            self.assertIn(f"Vai primeiro: {fc._motivo(ordenados[0], ordenados[1])}.", textos[ordenados[0].id])
            for anterior, c in zip(ordenados, ordenados[1:]):
                criterio = fc.criterio_entre(anterior, c)
                self.assertIn(f"Vem depois do chamado {anterior.id}: ", textos[c.id])
                self.assertIn(frases[criterio], textos[c.id], (r.id, c.id, criterio))
                for outro, frase in frases.items():
                    if outro != criterio:
                        self.assertNotIn(frase, textos[c.id].split("Vem depois do chamado")[1].split(". ")[0], (r.id, c.id, outro))
                conflito = "mesmo com o prazo da requisição mais perto de acabar" in textos[c.id]
                self.assertEqual(conflito, criterio == "tipo" and fc.folga(c) < fc.folga(anterior), (r.id, c.id))

    def test_insistir_e_pedir_com_calma_so_aparecem_onde_cabem(self):
        for r, c in todos_os_chamados():
            texto = self.textos(r.id)[c.id]
            self.assertEqual("Insistir não muda a prioridade." in texto, c.barulho == 3 and fc.prioridade(c) >= 3, c.id)
            self.assertEqual("Pedir com calma não quer dizer que o problema é pequeno." in texto, c.barulho == 1 and fc.prioridade(c) <= 2, c.id)

    def test_a_frase_escrita_a_mao_fecha_o_texto_e_so_existe_onde_ha_armadilha(self):
        for r, c in todos_os_chamados():
            texto = self.textos(r.id)[c.id]
            if c.dica:
                self.assertTrue(texto.endswith(c.dica), c.id)
            else:
                self.assertTrue(texto.endswith("."), c.id)
        com_dica = [c.id for _, c in todos_os_chamados() if c.dica]
        self.assertGreaterEqual(len(com_dica), 20)

    def test_os_fatos_na_fila_mostram_os_numeros_e_os_avisos_sem_entregar_a_resposta(self):
        self.assertEqual(fc.fatos(fc.chamado("r01", 3107)), "Impacto 3 · Urgência 3 · Incidente · espera há 9 min")
        self.assertEqual(fc.fatos(fc.chamado("r12", 4205)), "Impacto 3 · Urgência 3 · Incidente · espera há 12 min · ⚠ suspeita de invasão ou vazamento")
        self.assertEqual(fc.fatos(fc.chamado("r05", 3503)), "Impacto 1 · Urgência 1 · Requisição · espera há 95 min · ⭐ pessoa importante (VIP)")
        for _, c in todos_os_chamados():
            self.assertIsNone(re.search(r"\bP[1-4]\b|\d+º", fc.fatos(c)), c.id)  # A prioridade e o lugar na ordem só aparecem depois de conferir
            self.assertIsNone(re.search(r"\bP[1-4]\b", c.titulo + c.quem + c.relato), c.id)

    def test_chamado_que_nao_existe_e_erro_comum_mesmo_com_valor_estranho(self):
        for ruim in (1, 0, None, "3107", True, [3107], {}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                fc.chamado("r01", ruim)
        with self.assertRaises(ValueError):
            fc.chamado("r01", 3208)  # É de outra rodada
        for ruim in ("nao_existe", None, 5, ["r01"]):
            for funcao in (fc.rodada, fc.explicar, fc.ordem_de_referencia, fc.melhor_nota, fc.proxima_rodada):
                with self.assertRaises(ValueError, msg=f"{funcao.__name__}({ruim!r})"):
                    funcao(ruim)


class TestBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(fc.PREFIXO)}

    def test_comeca_sem_nota_e_so_guarda_a_melhor(self):
        self.assertIsNone(fc.melhor_nota("r01"))
        self.assertEqual(fc.registrar("r01", 70), 70)
        self.assertEqual(fc.registrar("r01", 40), 70)  # Uma nota pior não apaga a melhor
        self.assertEqual(fc.registrar("r01", 90), 90)
        self.assertEqual(fc.melhor_nota("r01"), 90)
        self.assertEqual(self.meta(), {"fila_chamados:r01": "90"})
        self.assertIsNone(fc.melhor_nota("r02"))

    def test_nota_zero_tambem_e_uma_nota_feita(self):
        self.assertEqual(fc.registrar("r03", 0), 0)
        self.assertEqual(fc.melhor_nota("r03"), 0)
        self.assertEqual(fc.progresso()["feitas"], 1)

    def test_valor_estragado_no_banco_vira_sem_nota_e_o_proximo_registro_conserta(self):
        for estragado in ("", "abc", "-5", "101", "7.5", "dez"):
            cand_db.meta_salvar(fc.PREFIXO + "r02", estragado)
            self.assertIsNone(fc.melhor_nota("r02"), estragado)
        self.assertEqual(fc.registrar("r02", 60), 60)
        self.assertEqual(fc.melhor_nota("r02"), 60)

    def test_nota_ou_rodada_invalidas_nao_gravam_nada(self):
        for ruim in (-1, 101, 55.5, "80", None, True, [80]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                fc.registrar("r01", ruim)
        for ruim in ("nao_existe", None, 3):
            with self.assertRaises(ValueError):
                fc.registrar(ruim, 50)
        self.assertEqual(self.meta(), {})

    def test_o_progresso_conta_as_feitas_e_as_boas(self):
        self.assertEqual(fc.progresso(), {"total": 12, "feitas": 0, "boas": 0})
        for rodada_id, nota in (("r01", 100), ("r02", 80), ("r03", 70), ("r04", 0)):
            fc.registrar(rodada_id, nota)
        self.assertEqual(fc.progresso(), {"total": 12, "feitas": 4, "boas": 2})

    def test_conferir_e_ler_nunca_gravam_e_so_o_numero_da_nota_fica_no_banco(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco do app")):
            for r in fc.RODADAS:
                fc.conferir(r.id, fc.ordem_de_referencia(r.id))
                fc.melhor_nota(r.id), fc.explicar(r.id), fc.ordem_na_tela(r.id, 3)
            fc.progresso()
        fc.registrar("r05", fc.conferir("r05", fc.ordem_de_referencia("r05")[::-1]).nota)
        fc.registrar("r06", 100)
        meta = self.meta()
        self.assertEqual(meta, {"fila_chamados:r05": "0", "fila_chamados:r06": "100"})
        with cand_db._conexao() as con:
            tudo = " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta"))
        for c in fc.rodada("r05").chamados:
            self.assertNotIn(str(c.id), tudo)  # Nem a ordem nem os chamados vão para o banco

    def test_a_chave_parecida_nao_conta(self):
        cand_db.meta_salvar("filaXchamados:r01", "100")  # O "_" do LIKE do banco vale por qualquer letra: a chave parecida não pode contar
        cand_db.meta_salvar("fila_chamados:r99", "100")
        self.assertIsNone(fc.melhor_nota("r01"))
        self.assertEqual(fc.progresso()["feitas"], 0)


class TestArquitetura(SemBanco):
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

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        logica, doc_logica = self.imports("fila_chamados")
        celular_, doc_celular = self.imports("celular_fila_chamados")
        tela, doc_tela = self.imports("fila_chamados_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas"})
        self.assertLessEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.fila_chamados"})
        self.assertLessEqual({i for i in tela if i.startswith("modules")}, {"modules.utils", "modules.fila_chamados", "modules.ui_tema"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(fc_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(fc_gui.abrir).bind(None, None)

    def test_o_titulo_e_o_mesmo_na_janela_e_no_celular_e_o_emoji_nao_repete_o_de_outra_funcao(self):
        self.assertEqual(celular_fc.TITULO, fc.TITULO)
        self.assertEqual(fc.TITULO, "🎯 Fila de chamados: quem atender primeiro?")
        emoji = fc.TITULO.split()[0]
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte("novas_funcoes_gui"), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        for nome in (m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_fila_chamados.py"):
            achou = re.search(r'^TITULO = "(\S+) ', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != emoji, nome)  # Nenhum outro adaptador do celular usa o mesmo emoji
            achou_id = re.search(r'^ID = "([a-z0-9_]+)"', fonte(nome[:-3]), re.M)
            self.assertTrue(achou_id is None or achou_id.group(1) != celular_fc.ID, nome)  # Nem o mesmo ID

    def test_os_textos_da_lista_cumprem_o_que_a_juncao_confere(self):
        self.assertRegex(celular_fc.ID, r"^[a-z0-9_]{1,30}$")
        self.assertGreaterEqual(len(celular_fc.RESUMO), 25)
        self.assertNotIn("Novo na", celular_fc.RESUMO + celular_fc.TITULO)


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
        patch = mock.patch.object(ctk, "CTkToplevel", Escondida)
        self.addCleanup(patch.stop)
        patch.start()
        self.sementes = itertools.count(100)  # Cada sorteio da janela é a semente seguinte: nada de acaso nos testes
        patch_semente = mock.patch.object(fc, "nova_semente", side_effect=lambda: next(self.sementes))
        self.addCleanup(patch_semente.stop)
        patch_semente.start()

    def abrir(self):
        refs = fc_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(fc.PREFIXO)}

    def escolher_todos(self, refs, ordem):
        for i in ordem:
            self.assertTrue(refs["escolher"](i))
            self.assertEqual(refs["cartoes"][i].cget("state"), "disabled")

    def tabela(self, tabela):
        return [tuple(tabela.item(i, "values")) for i in tabela.get_children()]

    # --- A janela e as rodadas ---
    def test_abre_escondida_com_as_tres_abas_as_doze_rodadas_e_a_primeira_fila(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), fc.TITULO)
        self.assertEqual(refs["abas"].get(), "Fila")
        for nome in ("Fila", "Resultado", "Como o app decide"):
            refs["abas"].tab(nome)  # Não existe aba com outro nome: daria erro
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertEqual(list(refs["botoes"]), [r.id for r in fc.RODADAS])
        for r in fc.RODADAS:
            self.assertEqual(refs["botoes"][r.id].cget("text"), f"{r.numero}. {r.titulo}   —")
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 0 de 12    Boas (80+): 0")
        self.assertEqual(refs["estado"]["id"], "r01")
        self.assertEqual(refs["estado"]["semente"], 100)
        self.assertEqual(refs["titulo"].cget("text"), "Rodada 1 · Segunda de manhã")
        self.assertEqual(refs["cenario"].cget("text"), f"{fc.NOMES_DOS_NIVEIS[1]}. {fc.rodada('r01').cenario}")
        self.assertEqual(list(refs["cartoes"]), fc.ordem_na_tela("r01", 100))  # A fila aparece na ordem sorteada
        self.assertNotEqual(tuple(refs["cartoes"]), fc.ordem_de_referencia("r01"))
        for botao in refs["cartoes"].values():
            self.assertEqual((botao.cget("text"), botao.cget("state")), ("Atender em seguida", "normal"))
        self.assertEqual(refs["ordem_atual"].cget("text"), "Sua ordem: nenhum chamado escolhido ainda")
        self.assertEqual((refs["botao_conferir"].cget("state"), refs["botao_desfazer"].cget("state")), ("disabled", "disabled"))
        self.assertEqual(refs["nota"].cget("text"), fc_gui.SEM_RESULTADO)
        self.assertEqual(refs["mensagem"].cget("text"), "")
        self.assertEqual(len(refs["fila"].winfo_children()), 5)

    def test_cada_cartao_mostra_quem_pede_o_relato_e_os_fatos(self):
        refs = self.abrir()
        textos = []
        pilha = [refs["fila"]]
        while pilha:
            widget = pilha.pop()
            pilha += widget.winfo_children()
            if isinstance(widget, ctk.CTkLabel):
                textos.append(widget.cget("text"))
        for c in fc.rodada("r01").chamados:
            for esperado in (f"{c.id} · {c.titulo}", f"Quem pede: {c.quem}", c.relato, fc.fatos(c)):
                self.assertIn(esperado, textos, c.id)
        self.assertEqual([t for t in textos if re.search(r"\bP[1-4]\b", t)], [])  # A prioridade não aparece antes de conferir

    def test_abre_na_primeira_rodada_sem_nota_e_mostra_a_melhor_de_cada_uma(self):
        for rodada_id, nota in (("r01", 100), ("r02", 80), ("r03", 70)):
            fc.registrar(rodada_id, nota)
        refs = self.abrir()
        self.assertEqual(refs["estado"]["id"], "r04")  # Continua de onde parou
        self.assertEqual(refs["botoes"]["r01"].cget("text"), "1. Segunda de manhã   ✔ 100 ★★★")
        self.assertEqual(refs["botoes"]["r02"].cget("text"), "2. Tarde de pedidos   ✔ 80 ★★☆")
        self.assertEqual(refs["botoes"]["r03"].cget("text"), "3. Impacto e urgência   70 ★☆☆")
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 3 de 12    Boas (80+): 2")
        self.assertEqual(refs["botoes"]["r04"].cget("fg_color"), tema.cor_par("nav_ativo"))
        self.assertEqual(refs["botoes"]["r01"].cget("fg_color"), "transparent")

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_de_cada_aba_cabe_na_janela_ate_com_o_resultado(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada aba pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        self.escolher_todos(refs, fc.ordem_de_referencia("r01"))
        refs["conferir"]()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        for nome in ("Fila", "Resultado", "Como o app decide"):
            self.assertLessEqual(refs["abas"].tab(nome).winfo_reqheight() / escala, 520, nome)  # A janela tem 700 e o título, as abas e o Fechar ocupam uns 150
        # À direita da lista de 340 e das margens sobram 572 dos 940: mais largo que isso ficaria cortado
        self.assertLessEqual(refs["abas"].winfo_reqwidth() / escala, 572)
        self.assertLessEqual(refs["dialogo"].winfo_reqheight() / escala, 700)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_trocar_de_rodada_sorteia_outra_fila_e_apaga_o_que_foi_escolhido(self):
        refs = self.abrir()
        refs["escolher"](list(refs["cartoes"])[0])
        refs["botoes"]["r05"].invoke()
        self.assertEqual(refs["estado"]["id"], "r05")
        self.assertEqual(refs["estado"]["semente"], 101)
        self.assertEqual(refs["titulo"].cget("text"), "Rodada 5 · O diretor com pressa")
        self.assertEqual(refs["cenario"].cget("text"), f"{fc.NOMES_DOS_NIVEIS[2]}. {fc.rodada('r05').cenario}")
        self.assertEqual(list(refs["cartoes"]), fc.ordem_na_tela("r05", 101))
        self.assertEqual(refs["estado"]["ordem"], [])
        self.assertEqual(refs["ordem_atual"].cget("text"), "Sua ordem: nenhum chamado escolhido ainda")
        self.assertEqual(len(refs["fila"].winfo_children()), 5)  # Nada da fila anterior sobra
        self.assertEqual(refs["botoes"]["r05"].cget("fg_color"), tema.cor_par("nav_ativo"))
        self.assertEqual(refs["botoes"]["r01"].cget("fg_color"), "transparent")

    def test_rodada_que_nao_existe_e_erro_e_nao_muda_a_janela(self):
        refs = self.abrir()
        for ruim in ("nao_existe", None, 3, ["r01"]):
            with self.assertRaises(ValueError):
                refs["selecionar"](ruim)
        self.assertEqual(refs["estado"]["id"], "r01")
        self.assertEqual(list(refs["cartoes"]), fc.ordem_na_tela("r01", 100))

    def test_a_fila_nunca_aparece_na_ordem_de_referencia_em_nenhuma_rodada(self):
        refs = self.abrir()
        for r in fc.RODADAS:
            refs["selecionar"](r.id)
            self.assertNotEqual(tuple(refs["cartoes"]), fc.ordem_de_referencia(r.id), r.id)
            self.assertEqual(sorted(refs["cartoes"]), sorted(c.id for c in r.chamados))

    # --- Montar a ordem ---
    def test_escolher_os_chamados_mostra_o_lugar_de_cada_um_e_so_libera_o_conferir_com_os_cinco(self):
        refs = self.abrir()
        ordem = list(fc.ordem_de_referencia("r01"))
        for n, i in enumerate(ordem, 1):
            self.assertEqual(refs["botao_conferir"].cget("state"), "disabled")
            refs["cartoes"][i].invoke()  # O botão chama o escolher
            self.assertEqual((refs["cartoes"][i].cget("text"), refs["cartoes"][i].cget("state")), (f"{n}º", "disabled"))
            self.assertEqual(refs["estado"]["ordem"], ordem[:n])
            self.assertEqual(refs["ordem_atual"].cget("text"), "Sua ordem: " + " → ".join(str(x) for x in ordem[:n]))
            self.assertEqual(refs["botao_desfazer"].cget("state"), "normal")
        self.assertEqual(refs["botao_conferir"].cget("state"), "normal")
        self.assertEqual([b.cget("state") for b in refs["cartoes"].values()], ["disabled"] * 5)

    def test_desfazer_tira_so_o_ultimo_e_devolve_o_botao(self):
        refs = self.abrir()
        a, b, c = list(refs["cartoes"])[:3]
        self.assertFalse(refs["desfazer"]())  # Não há o que desfazer
        for i in (a, b, c):
            refs["escolher"](i)
        refs["botao_desfazer"].invoke()
        self.assertEqual(refs["estado"]["ordem"], [a, b])
        self.assertEqual((refs["cartoes"][c].cget("text"), refs["cartoes"][c].cget("state")), ("Atender em seguida", "normal"))
        self.assertEqual(refs["cartoes"][b].cget("text"), "2º")
        self.assertEqual(refs["ordem_atual"].cget("text"), f"Sua ordem: {a} → {b}")
        self.assertTrue(refs["desfazer"]() and refs["desfazer"]())
        self.assertEqual(refs["estado"]["ordem"], [])
        self.assertEqual(refs["botao_desfazer"].cget("state"), "disabled")
        self.assertTrue(refs["escolher"](c))  # Dá para escolher outra ordem depois de desfazer
        self.assertEqual(refs["cartoes"][c].cget("text"), "1º")

    def test_escolher_de_novo_um_chamado_ou_um_que_nao_existe_nao_muda_nada(self):
        refs = self.abrir()
        primeiro = list(refs["cartoes"])[0]
        self.assertTrue(refs["escolher"](primeiro))
        for ruim in (primeiro, 3208, None, "3105", True, [3105], 0):
            self.assertFalse(refs["escolher"](ruim), repr(ruim))
        self.assertEqual(refs["estado"]["ordem"], [primeiro])

    def test_conferir_sem_os_cinco_avisa_quantos_faltam_e_nao_grava_nada(self):
        refs = self.abrir()
        refs["escolher"](list(refs["cartoes"])[0])
        self.assertIsNone(refs["conferir"]())
        self.assertEqual(refs["mensagem"].cget("text"), "✘ Escolha os 5 chamados antes de conferir: faltam 4.")
        self.assertEqual(refs["mensagem"].cget("text_color"), tema.cor_par("erro"))
        self.assertEqual(refs["abas"].get(), "Fila")
        self.assertEqual(self.meta(), {})
        refs["escolher"](list(refs["cartoes"])[1])
        self.assertEqual(refs["mensagem"].cget("text"), "")  # A mensagem some quando a pessoa volta a mexer

    # --- Conferir ---
    def test_conferir_a_ordem_certa_da_100_guarda_a_nota_e_mostra_tudo_do_resultado(self):
        refs = self.abrir()
        self.escolher_todos(refs, fc.ordem_de_referencia("r01"))
        r = refs["botao_conferir"].invoke() or refs["estado"]["resultado"]
        self.assertEqual((r.nota, r.estrelas, r.certos), (100, 3, 10))
        self.assertEqual(refs["abas"].get(), "Resultado")
        self.assertEqual(refs["nota"].cget("text"), "Nota 100 de 100  ★★★")
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(refs["conta"].cget("text"), f"{fc.veredito(100)}\n{fc.conta_da_nota(r)}")
        self.assertEqual(refs["melhor"].cget("text"), "Sua melhor nota nesta rodada: 100 de 100.")
        self.assertEqual(self.tabela(refs["comparacao"]), fc.linhas_da_comparacao("r01", r.ordem))
        texto = refs["explicacao"].get("1.0", "end")
        for e in r.explicacoes:
            self.assertIn(e.cabecalho, texto)
            self.assertIn(e.texto, texto)
        self.assertIn("Sem armadilha nesta rodada", texto)
        self.assertEqual(self.meta(), {"fila_chamados:r01": "100"})
        self.assertEqual(refs["botoes"]["r01"].cget("text"), "1. Segunda de manhã   ✔ 100 ★★★")
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 1 de 12    Boas (80+): 1")

    def test_depois_de_conferir_a_fila_fica_travada_ate_tentar_de_novo(self):
        refs = self.abrir()
        self.escolher_todos(refs, fc.ordem_de_referencia("r01")[::-1])
        refs["conferir"]()
        self.assertEqual(refs["estado"]["resultado"].nota, 0)
        self.assertFalse(refs["desfazer"]())  # Sem consertar a ordem depois de ver a resposta
        self.assertFalse(refs["escolher"](list(refs["cartoes"])[0]))
        self.assertEqual((refs["botao_desfazer"].cget("state"), refs["botao_conferir"].cget("state")), ("disabled", "disabled"))
        self.assertIs(refs["conferir"](), refs["estado"]["resultado"])  # Conferir de novo não conta outra vez
        self.assertEqual(refs["nota"].cget("text"), "Nota 0 de 100  ☆☆☆")
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("erro"))

    def test_nota_baixa_nao_apaga_a_melhor_e_a_cor_segue_a_faixa(self):
        refs = self.abrir()
        ref = list(fc.ordem_de_referencia("r01"))
        faixas = ((ref[1:] + ref[:1], 60, "aviso"), (ref, 100, "sucesso"), (ref[::-1], 0, "erro"))
        for ordem, nota, cor in faixas:
            refs["tentar_de_novo"]()
            self.assertIsNone(refs["estado"]["resultado"])
            self.assertEqual(refs["nota"].cget("text"), fc_gui.SEM_RESULTADO)
            self.assertEqual(self.tabela(refs["comparacao"]), [])
            self.escolher_todos(refs, ordem)
            r = refs["conferir"]()
            self.assertEqual((r.nota, refs["nota"].cget("text_color")), (nota, tema.cor_par(cor)))
        self.assertEqual(refs["melhor"].cget("text"), "Sua melhor nota nesta rodada: 100 de 100.")  # A última foi 0 e a melhor continua 100
        self.assertEqual(self.meta(), {"fila_chamados:r01": "100"})

    def test_a_armadilha_da_rodada_aparece_no_resultado_dos_niveis_2_e_3(self):
        refs = self.abrir()
        refs["selecionar"]("r09")
        self.escolher_todos(refs, fc.ordem_na_tela("r09", refs["estado"]["semente"]))
        r = refs["conferir"]()
        texto = refs["explicacao"].get("1.0", "end")
        self.assertIn("A armadilha da rodada\n" + fc.rodada("r09").armadilha, texto)
        self.assertNotIn("Sem armadilha", texto)
        self.assertEqual(self.tabela(refs["comparacao"])[0], ("1º", fc.descricao_curta("r09", r.ordem[0]), fc.descricao_curta("r09", 3907)))

    def test_tentar_de_novo_sorteia_outra_ordem_e_proxima_passa_para_a_rodada_seguinte(self):
        refs = self.abrir()
        antes = list(refs["cartoes"])
        refs["escolher"](antes[0])
        refs["botao_de_novo"].invoke()
        self.assertEqual((refs["estado"]["id"], refs["estado"]["semente"], refs["estado"]["ordem"]), ("r01", 101, []))
        self.assertEqual(list(refs["cartoes"]), fc.ordem_na_tela("r01", 101))
        self.assertEqual(refs["abas"].get(), "Fila")
        refs["botao_proxima"].invoke()
        self.assertEqual(refs["estado"]["id"], "r02")
        refs["selecionar"]("r12")
        refs["proxima"]()
        self.assertEqual(refs["estado"]["id"], "r01")  # Depois da última volta para a primeira

    def test_recomecar_sorteia_outra_ordem_sem_trocar_de_rodada(self):
        refs = self.abrir()
        refs["escolher"](list(refs["cartoes"])[0])
        refs["botao_recomecar"].invoke()
        self.assertEqual((refs["estado"]["id"], refs["estado"]["semente"], refs["estado"]["ordem"]), ("r01", 101, []))
        self.assertEqual(refs["ordem_atual"].cget("text"), "Sua ordem: nenhum chamado escolhido ainda")

    def test_se_o_banco_falhar_o_resultado_aparece_e_o_aviso_diz_que_a_nota_nao_foi_guardada(self):
        refs = self.abrir()
        self.escolher_todos(refs, fc.ordem_de_referencia("r01"))
        with mock.patch.object(cand_db, "meta_salvar", side_effect=sqlite3.OperationalError("database is locked")), mock.patch.object(fc_gui, "print_log") as registro:
            r = refs["conferir"]()
        self.assertEqual(r.nota, 100)
        self.assertIn("Não consegui guardar a nota agora", refs["melhor"].cget("text"))
        self.assertEqual(refs["melhor"].cget("text_color"), tema.cor_par("aviso"))
        self.assertEqual(refs["abas"].get(), "Resultado")
        registro.assert_called_once()
        for c in fc.rodada("r01").chamados:
            self.assertNotIn(str(c.id), registro.call_args.args[0])  # O registro não leva a ordem escolhida
        self.assertEqual(self.meta(), {})

    def test_a_aba_como_o_app_decide_mostra_as_regras_e_a_tabela(self):
        refs = self.abrir()
        texto = refs["regras"].get("1.0", "end")
        for nome, corpo in fc.REGRAS:
            self.assertIn(nome, texto)
            self.assertIn(corpo, texto)
        self.assertEqual(self.tabela(refs["tabela_matriz"]), fc.linhas_da_matriz())
        self.assertEqual(refs["estado"]["id"], "r01")

    def test_o_banco_so_recebe_a_nota_nunca_a_ordem_nem_o_texto(self):
        refs = self.abrir()
        for rodada_id in ("r01", "r05", "r12"):
            refs["selecionar"](rodada_id)
            self.escolher_todos(refs, fc.ordem_na_tela(rodada_id, refs["estado"]["semente"]))
            refs["conferir"]()
        meta = self.meta()
        self.assertEqual(set(meta), {"fila_chamados:r01", "fila_chamados:r05", "fila_chamados:r12"})
        self.assertTrue(all(re.fullmatch(r"\d{1,3}", v) for v in meta.values()))
        with cand_db._conexao() as con:
            tudo = " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta"))
        for r, c in todos_os_chamados():
            self.assertNotIn(str(c.id), tudo)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.sementes = itertools.count(500)
        patch = mock.patch.object(fc, "nova_semente", side_effect=lambda: next(self.sementes))
        self.addCleanup(patch.stop)
        patch.start()

    def tela(self, acao="abrir", dados=None, campos=None):
        """A tela como a página do celular a receberia: depois da conferência do motor (limite de blocos, ações e nomes de campo)."""
        if acao == "abrir":
            return celular.validar(celular_fc.abrir())
        return celular.validar(celular_fc.agir(acao, dados or {}, campos or {}))

    def itens(self, tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))

    def secoes(self, tela):
        return [b["texto"] for b in tela["blocos"] if b["t"] == "secao"]

    def botoes(self, tela):
        return [(b["rotulo"], b["acao"], b["dados"]) for b in tela["blocos"] if b["t"] == "botao"]

    def tocar(self, tela, parte):
        """Toca na primeira opção cujo rótulo tem `parte`, como a página faz: manda a ação dela com os dados dela."""
        achados = [i for i in self.itens(tela) if parte in i["rotulo"]]
        self.assertTrue(achados, parte)
        return self.tela(achados[0]["acao"], achados[0]["dados"])

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(fc.PREFIXO)}

    def rodada_aberta(self, rodada_id="r01"):
        return self.tela("iniciar", {"r": rodada_id})

    def test_identidade_e_resumo_da_funcao(self):
        self.assertEqual(celular_fc.ID, "fila_chamados")
        self.assertRegex(celular_fc.ID, r"^[a-z0-9_]+$")
        self.assertEqual(celular_fc.TITULO, "🎯 Fila de chamados: quem atender primeiro?")
        self.assertGreaterEqual(len(celular_fc.RESUMO), 25)
        self.assertTrue(celular_fc.RESUMO.endswith("."))
        self.assertNotIn("Novo na", celular_fc.RESUMO + celular_fc.TITULO)
        self.assertEqual(celular_fc.abrir()["titulo"], celular_fc.TITULO)

    def test_a_lista_mostra_as_doze_rodadas_com_a_melhor_nota_o_progresso_e_os_avisos(self):
        tela = self.tela()
        itens = [i for i in self.itens(tela) if i["acao"] == "iniciar"]
        self.assertEqual([(i["rotulo"], i["dados"]) for i in itens], [(f"{r.numero}. {r.titulo}", {"r": r.id}) for r in fc.RODADAS])
        self.assertEqual(itens[0]["detalhe"], "Nível 1 · sem armadilha · Ainda não feita")
        self.assertEqual(itens[11]["detalhe"], "Nível 3 · segurança, prazos e pedidos · Ainda não feita")
        self.assertIn("0 de 12 rodadas com nota; 0 com nota 80 ou mais.", self.textos(tela))
        self.assertIn(fc.AVISO, self.textos(tela))
        self.assertEqual(self.botoes(tela), [("📚 Como o app decide", "regras", {})])
        self.assertFalse(tela["manter"])
        fc.registrar("r01", 90)
        fc.registrar("r02", 50)
        nova = self.tela()
        itens = [i for i in self.itens(nova) if i["acao"] == "iniciar"]
        self.assertEqual(itens[0]["detalhe"], "Nível 1 · sem armadilha · Melhor nota: 90 de 100 ★★☆")
        self.assertEqual(itens[1]["detalhe"], "Nível 1 · sem armadilha · Melhor nota: 50 de 100 ☆☆☆")
        self.assertIn("2 de 12 rodadas com nota; 1 com nota 80 ou mais.", self.textos(nova))

    def test_iniciar_mostra_os_cinco_chamados_na_ordem_sorteada_sem_entregar_a_resposta(self):
        tela = self.rodada_aberta()
        r = fc.rodada("r01")
        sorteada = fc.ordem_na_tela("r01", 500)
        chamados = [fc.chamado("r01", i) for i in sorteada]
        self.assertEqual(self.secoes(tela), [f"Rodada 1 · Segunda de manhã"] + [f"{c.id} · {c.titulo}" for c in chamados])
        texto = self.textos(tela)
        for c in chamados:
            self.assertIn(f"Quem pede: {c.quem}\n{c.relato}\n{fc.fatos(c)}", texto)
        self.assertIn(f"{fc.NOMES_DOS_NIVEIS[1]}. {r.cenario}", texto)
        self.assertIn(fc.LEGENDA, texto)
        self.assertIn("Sua ordem: nenhum chamado escolhido ainda", texto)
        self.assertIsNone(re.search(r"\bP[1-4]\b", texto))  # A prioridade só aparece depois de conferir
        opcoes = self.itens(tela)
        self.assertEqual([(i["rotulo"], i["acao"], i["detalhe"], i["dados"]) for i in opcoes],
                         [(f"{c.id} · {c.titulo}", "pegar", "Atender em seguida", {"r": "r01", "s": 500, "o": [], "c": c.id}) for c in chamados])
        self.assertEqual(self.botoes(tela), [("← Rodadas", "abrir", {})])
        self.assertFalse(tela["manter"])

    def test_pegar_marca_o_lugar_tira_o_botao_e_a_tela_fica_na_altura_do_toque(self):
        tela = self.rodada_aberta()
        sorteada = fc.ordem_na_tela("r01", 500)
        ordem = list(fc.ordem_de_referencia("r01"))
        for n, i in enumerate(ordem, 1):
            achados = [x for x in self.itens(tela) if x["acao"] == "pegar" and x["dados"]["c"] == i]
            self.assertEqual(len(achados), 1)
            tela = self.tela("pegar", achados[0]["dados"])
            self.assertTrue(tela["manter"])
            self.assertIn(f"{n}º ✔ {i} · {fc.chamado('r01', i).titulo}", self.secoes(tela))
            self.assertIn("Sua ordem: " + " → ".join(str(x) for x in ordem[:n]), self.textos(tela))
            if n < 5:
                self.assertEqual(sorted(x["dados"]["c"] for x in self.itens(tela) if x["acao"] == "pegar"), sorted(set(ordem) - set(ordem[:n])))
        self.assertEqual([x["rotulo"] for x in self.itens(tela) if x["acao"] == "pegar"], [])  # Com os cinco escolhidos não sobra botão de chamado
        conferir = [x for x in self.itens(tela) if x["acao"] == "conferir"]
        self.assertEqual([(x["rotulo"], x["dados"]) for x in conferir], [("✔ Conferir", {"r": "r01", "s": 500, "o": ordem})])
        self.assertEqual(self.secoes(tela)[1:], [f"{ordem.index(i) + 1}º ✔ {i} · {fc.chamado('r01', i).titulo}" for i in sorteada])  # A fila continua na ordem sorteada
        self.assertEqual(self.meta(), {})  # Nada vai para o banco antes de conferir

    def test_desfazer_tira_o_ultimo_e_recomecar_sorteia_outra_ordem(self):
        sorteada = fc.ordem_na_tela("r01", 500)
        tela = self.tela("pegar", {"r": "r01", "s": 500, "o": [], "c": sorteada[0]})
        tela = self.tela("pegar", {"r": "r01", "s": 500, "o": [sorteada[0]], "c": sorteada[1]})
        desfeita = self.tocar(tela, "Desfazer")
        self.assertTrue(desfeita["manter"])
        self.assertIn(f"Sua ordem: {sorteada[0]}", self.textos(desfeita))
        self.assertNotIn(f"2º ✔", self.textos(desfeita))
        self.assertEqual(sorted(x["dados"]["c"] for x in self.itens(desfeita) if x["acao"] == "pegar"), sorted(sorteada[1:]))
        vazia = self.tocar(desfeita, "Desfazer")
        self.assertNotIn("Desfazer", " ".join(i["rotulo"] for i in self.itens(vazia)))  # Sem ordem não há o que desfazer nem recomeçar
        outra = self.tocar(tela, "Recomeçar")
        self.assertEqual([i["dados"]["s"] for i in self.itens(outra) if i["acao"] == "pegar"], [500] * 5)  # É o primeiro sorteio deste teste
        self.assertIn("nenhum chamado escolhido ainda", self.textos(outra))
        self.assertFalse(outra["manter"])

    def test_conferir_mostra_nota_comparacao_porque_armadilha_e_guarda_so_a_melhor_nota(self):
        ref = list(fc.ordem_de_referencia("r09"))
        tela = self.tela("conferir", {"r": "r09", "s": 500, "o": ref})
        self.assertEqual(self.secoes(tela)[0], "Nota 100 de 100  ★★★")
        self.assertIn(fc.veredito(100), self.textos(tela))
        self.assertIn("10 de 10 pares de chamados ficaram na ordem relativa certa = 100 de 100.", self.textos(tela))
        self.assertIn("Sua melhor nota nesta rodada: 100 de 100.", self.textos(tela))
        tabela = next(b for b in tela["blocos"] if b["t"] == "tabela")
        self.assertEqual(tabela["colunas"], ["Posição", "Sua ordem", "Ordem de referência"])
        self.assertEqual([tuple(l) for l in tabela["linhas"]], fc.linhas_da_comparacao("r09", ref))
        texto = self.textos(tela)
        for e in fc.explicar("r09"):
            self.assertIn(e.cabecalho, self.secoes(tela))
            self.assertIn(e.texto, texto)
        self.assertIn("A armadilha da rodada", self.secoes(tela))
        self.assertIn(fc.rodada("r09").armadilha, texto)
        self.assertEqual([(i["rotulo"], i["dados"]) for i in self.itens(tela)], [("🔁 Tentar de novo", {"r": "r09"}), ("➡ Próxima rodada", {"r": "r10"})])
        self.assertEqual(self.meta(), {"fila_chamados:r09": "100"})
        pior = self.tela("conferir", {"r": "r09", "s": 500, "o": ref[::-1]})  # Uma nota pior não apaga a melhor
        self.assertEqual(self.secoes(pior)[0], "Nota 0 de 100  ☆☆☆")
        self.assertIn("Sua melhor nota nesta rodada: 100 de 100.", self.textos(pior))
        self.assertEqual(self.meta(), {"fila_chamados:r09": "100"})

    def test_no_nivel_1_o_resultado_diz_que_nao_ha_armadilha_e_depois_da_ultima_rodada_volta_para_a_primeira(self):
        tela = self.tela("conferir", {"r": "r01", "s": 1, "o": list(fc.ordem_de_referencia("r01"))})
        self.assertIn("Sem armadilha nesta rodada: é só aplicar a tabela e os desempates.", self.textos(tela))
        ultima = self.tela("conferir", {"r": "r12", "s": 1, "o": list(fc.ordem_de_referencia("r12"))})
        self.assertEqual([i["dados"] for i in self.itens(ultima)], [{"r": "r12"}, {"r": "r01"}])

    def test_o_toque_em_tentar_de_novo_e_proxima_abre_uma_fila_nova(self):
        resultado = self.tela("conferir", {"r": "r04", "s": 1, "o": list(fc.ordem_de_referencia("r04"))})
        nova = self.tocar(resultado, "Próxima")
        self.assertEqual(self.secoes(nova)[0], "Rodada 5 · O diretor com pressa")
        de_novo = self.tocar(resultado, "Tentar de novo")
        self.assertEqual(self.secoes(de_novo)[0], "Rodada 4 · Dia cheio")
        self.assertEqual(sorted(i["dados"]["s"] for i in self.itens(de_novo) if i["acao"] == "pegar"), [501] * 5)

    def test_se_o_banco_falhar_o_resultado_aparece_sem_a_nota_guardada(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=sqlite3.OperationalError("database is locked")):
            tela = self.tela("conferir", {"r": "r02", "s": 1, "o": list(fc.ordem_de_referencia("r02"))})
        self.assertIn("Não consegui guardar a nota agora (o banco do PC está ocupado).", self.textos(tela))
        self.assertEqual(self.secoes(tela)[0], "Nota 100 de 100  ★★★")
        self.assertEqual(self.meta(), {})

    def test_como_o_app_decide_mostra_as_regras_a_tabela_e_o_aviso(self):
        tela = self.tela("regras")
        self.assertEqual(self.secoes(tela), [nome for nome, _ in fc.REGRAS] + ["Tabela impacto × urgência = prioridade"])
        for nome, corpo in fc.REGRAS:
            self.assertIn(corpo, self.textos(tela))
        tabela = next(b for b in tela["blocos"] if b["t"] == "tabela")
        self.assertEqual((tabela["colunas"], [tuple(l) for l in tabela["linhas"]]), (list(fc.CABECALHO_DA_MATRIZ), fc.linhas_da_matriz()))
        self.assertIn(fc.AVISO, self.textos(tela))
        self.assertEqual(self.botoes(tela), [("← Rodadas", "abrir", {})])

    def test_dados_que_nao_servem_dao_erro_e_nao_gravam_nada(self):
        ref = list(fc.ordem_de_referencia("r01"))
        bom = {"r": "r01", "s": 5, "o": ref[:2], "c": ref[2]}
        for acao in ("iniciar", "pegar", "desfazer", "conferir"):
            for ruim in ("nao_existe", None, 5, ["r01"], {"a": 1}):
                with self.assertRaises(ValueError, msg=f"{acao} rodada {ruim!r}"):
                    celular_fc.agir(acao, {**bom, "r": ruim}, {})
            with self.assertRaises(ValueError, msg=f"{acao} sem rodada"):
                celular_fc.agir(acao, {k: v for k, v in bom.items() if k != "r"}, {})
        for acao in ("pegar", "desfazer", "conferir"):
            for ruim in (-1, MAX_SEMENTE + 1, "5", 5.5, None, True, [5]):
                with self.assertRaises(ValueError, msg=f"{acao} semente {ruim!r}"):
                    celular_fc.agir(acao, {**bom, "s": ruim, "o": ref}, {})
            with self.assertRaises(ValueError, msg=f"{acao} sem semente"):
                celular_fc.agir(acao, {k: v for k, v in bom.items() if k != "s"}, {})
        for ruim in (None, "3107", 3107, {3107: 1}, [3107, 3107], [3107, 3208], [3107, "3105"], [3107, True], [3107, None], [[3107]], ref + [3104], [0]):
            for acao in ("pegar", "desfazer", "conferir"):
                with self.assertRaises(ValueError, msg=f"{acao} ordem {ruim!r}"):
                    celular_fc.agir(acao, {**bom, "o": ruim}, {})
        for ruim in (3107, 3105, 3208, "3102", None, True, [3102], 0):  # Chamado repetido, de outra rodada ou que não é número
            with self.assertRaises(ValueError, msg=f"pegar {ruim!r}"):
                celular_fc.agir("pegar", {**bom, "c": ruim}, {})
        with self.assertRaises(ValueError):
            celular_fc.agir("pegar", {k: v for k, v in bom.items() if k != "c"}, {})
        with self.assertRaises(ValueError):
            celular_fc.agir("pegar", {**bom, "o": ref}, {})  # A ordem já está completa
        with self.assertRaises(ValueError):
            celular_fc.agir("desfazer", {**bom, "o": []}, {})  # Não há o que desfazer
        for incompleta in (ref[:4], ref[:1], []):
            with self.assertRaises(ValueError):
                celular_fc.agir("conferir", {**bom, "o": incompleta}, {})
        self.assertEqual(self.meta(), {})

    def test_acao_desconhecida_volta_para_a_lista_e_o_que_vem_nos_campos_nao_importa(self):
        self.assertEqual(self.tela("qualquer", {}), self.tela())
        self.assertEqual(self.tela("qualquer", {"r": "r03"}, {"x": "texto"}), self.tela())
        self.assertEqual(self.tela("regras", {}, {"x": "y" * 9000}), self.tela("regras"))

    def test_o_celular_nao_guarda_nada_o_estado_vai_e_volta_nos_botoes(self):
        tela = self.rodada_aberta("r07")
        repetida = self.tela("pegar", {"r": "r07", "s": 77, "o": [], "c": fc.ordem_na_tela("r07", 77)[0]})
        igual = self.tela("pegar", {"r": "r07", "s": 77, "o": [], "c": fc.ordem_na_tela("r07", 77)[0]})
        self.assertEqual(repetida, igual)  # A mesma entrada dá a mesma tela, sem estado escondido
        self.assertEqual(self.meta(), {})
        self.assertNotEqual(tela, repetida)

    def test_cada_tela_de_todas_as_rodadas_passa_pela_conferencia_do_motor_sem_corte_nem_excesso(self):
        for r in fc.RODADAS:
            telas = [celular_fc.agir("iniciar", {"r": r.id}, {}), celular_fc.agir("regras", {}, {})]
            ordem = []
            for i in fc.ordem_na_tela(r.id, 9):
                telas.append(celular_fc.agir("pegar", {"r": r.id, "s": 9, "o": list(ordem), "c": i}, {}))
                ordem.append(i)
            telas += [celular_fc.agir("desfazer", {"r": r.id, "s": 9, "o": list(ordem)}, {}), celular_fc.agir("conferir", {"r": r.id, "s": 9, "o": list(ordem)}, {})]
            for tela in telas:
                self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS, r.id)
                for b in tela["blocos"]:
                    if b["t"] in ("texto", "secao", "aviso"):
                        self.assertLessEqual(len(b["texto"]), celular.MAX_TEXTO)
                    if b["t"] == "tabela":
                        self.assertLessEqual(len(b["linhas"]), celular.MAX_LINHAS)
                        self.assertLessEqual(len(b["colunas"]), celular.MAX_COLUNAS)
                    for i in b.get("itens", []):
                        self.assertLessEqual(len(i["rotulo"]), celular.MAX_ROTULO)
                        self.assertLessEqual(len(str(i["dados"])), 1500)
                self.assertEqual(celular.validar(tela)["blocos"], tela["blocos"], r.id)  # O motor não cortou nada

    def test_so_a_tela_nova_volta_para_o_topo_e_o_resto_fica_na_altura_do_toque(self):
        self.assertFalse(self.tela()["manter"])
        self.assertFalse(self.tela("regras")["manter"])
        self.assertFalse(self.rodada_aberta()["manter"])
        primeiro = fc.ordem_na_tela("r01", 3)[0]
        self.assertTrue(self.tela("pegar", {"r": "r01", "s": 3, "o": [], "c": primeiro})["manter"])
        self.assertTrue(self.tela("desfazer", {"r": "r01", "s": 3, "o": [primeiro]})["manter"])
        self.assertFalse(self.tela("conferir", {"r": "r01", "s": 3, "o": list(fc.ordem_de_referencia("r01"))})["manter"])

    def test_pelo_motor_do_celular_a_funcao_abre_age_e_recusa_acao_ruim(self):
        ref = list(fc.ordem_de_referencia("r02"))
        with mock.patch.object(celular, "ADAPTADORES", ("celular_fila_chamados",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["fila_chamados"])
            self.assertIn(celular_fc.TITULO, [i["rotulo"] for b in celular.agir("")["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
            procura = celular.agir("", "buscar", {}, {"busca": "chamados"})
            self.assertIn(celular_fc.TITULO, [i["rotulo"] for b in procura["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
            self.assertEqual(celular.agir("fila_chamados")["titulo"], celular_fc.TITULO)
            iniciada = celular.agir("fila_chamados", "iniciar", {"r": "r02"}, {})
            self.assertEqual([b["texto"] for b in iniciada["blocos"] if b["t"] == "secao"][0], "Rodada 2 · Tarde de pedidos")
            resultado = celular.agir("fila_chamados", "conferir", {"r": "r02", "s": 4, "o": ref}, {})
            self.assertEqual([b["texto"] for b in resultado["blocos"] if b["t"] == "secao"][0], "Nota 100 de 100  ★★★")
            for acao, dados in (("Ação Ruim", {}), ("pegar", {"r": "r02", "s": 4, "o": ref, "c": ref[0]}), ("conferir", {"r": "r02", "s": "4", "o": ref}), ("iniciar", {"r": "nao_existe"})):
                with self.assertRaises(ValueError, msg=acao):
                    celular.agir("fila_chamados", acao, dados, {})
        celular._cache["modulos"] = None  # Volta a carregar a lista de verdade na próxima


if __name__ == "__main__":
    unittest.main()
