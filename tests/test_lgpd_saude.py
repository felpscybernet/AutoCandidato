"""LGPD e dados de saúde para TI: o conteúdo (estrutura, tom, higiene e honestidade), a ordem sorteada das opções, a nota e as caixinhas no banco do app, a janela escondida e a função
no celular. Tudo local: pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import os
import random
import re
import tkinter
import unittest
from collections import Counter
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import faxina
import modules.candidaturas as cand_db
import modules.celular_lgpd_saude as celular_lgpd
import modules.celular_menu as celular_menu
import modules.celular_telas as celular
import modules.lgpd_saude as lg
import modules.lgpd_saude_gui as lg_gui
import modules.ui_tema as tema
from modules.utils import remover_acentos

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
RAIZ = os.path.dirname(PASTA_DOS_MODULOS)
MEUS_MODULOS = ("lgpd_saude", "lgpd_saude_gui", "celular_lgpd_saude")
AVISO_DO_PEDIDO = ("Material de estudo, escrito de memória. Não é aconselhamento jurídico e não substitui o encarregado (DPO) nem o jurídico da sua empresa. "
                   "A lei e as normas mudam: confira os textos oficiais.")
# O que a melhor opção nunca pode mandar fazer (são os erros clássicos que os casos ensinam a evitar)
PROIBIDO_NA_MELHOR = ("pagar o resgate", "formatar", "desligar", "culpar", "apagar a conta", "apagar os registros", "apagar o e-mail", "passar a senha", "senha de administrador",
                      "sem anotar", "só desta vez")
# Siglas e nomes comuns que podem aparecer com inicial maiúscula no meio da frase; qualquer outra palavra assim seria nome de pessoa, de empresa ou de produto
MAIUSCULAS_PERMITIDAS = {"TI", "RH", "HD", "Wi", "IA", "LGPD", "Windows", "L", "CPF", "ANPD", "DPO", "VPN"}  # O “L” é da tecla do atalho (Windows e L)
CASO_DE_4 = next(c for c in lg.CASOS if len(c.opcoes) == 4).id
CASO_DE_3 = next(c for c in lg.CASOS if len(c.opcoes) == 3).id
OUTRO_CASO = next(c for c in lg.CASOS if c.id not in (CASO_DE_4, CASO_DE_3)).id


def fonte(nome):
    with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
        return arquivo.read()


def frases(texto):
    return len(re.findall(r"[.!?](?:\s|$)", texto.strip()))


def textos_do_conteudo():
    """Todo texto de cartão, caso e item da lista (sem a referência da lei, que é feita de números de artigo)."""
    textos = []
    for n in lg.NOCOES:
        textos += [n.termo, n.explicacao, n.exemplo, n.ti_faz]
    for c in lg.CASOS:
        textos += [c.titulo, c.contexto, *c.pratica]
        for texto, porque in c.opcoes:
            textos += [texto, porque]
    for i in lg.ITENS:
        textos += [i.titulo, i.por_que, i.como_comecar]
    return textos


def textos_da_tela():
    return [lg.TITULO, lg.AVISO, lg.INTRO, lg.LIMITES, lg.INTRO_NOCOES, lg.INTRO_CASOS, lg.INTRO_LISTA, lg.ACERTOU, lg.ERROU, lg.ROTULO_EXEMPLO, lg.ROTULO_TI,
            *lg.NIVEIS.values(), *lg.GRUPOS_NOCOES, *lg.GRUPOS_LISTA]


def descendentes(widget):
    for filho in widget.winfo_children():
        yield filho
        yield from descendentes(filho)


def textos_de(widget):
    """Todo texto que a tela mostra dentro de `widget`: rótulos, botões e caixinhas."""
    saida = []
    for w in (widget, *descendentes(widget)):
        try:
            saida.append(w.cget("text"))
        except (tkinter.TclError, ValueError, AttributeError):  # Quadro, canvas e outras peças sem texto
            pass
    return [s for s in saida if isinstance(s, str) and s.strip()]


class SemBanco(unittest.TestCase):
    """Base dos testes que não podem tocar no banco do app: se algum tocar, falha na hora (e nenhum arquivo de banco nasce na pasta dos testes)."""
    def setUp(self):
        patch = mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app"))
        self.addCleanup(patch.stop)
        patch.start()


class TestConteudo(SemBanco):
    def test_20_nocoes_em_4_grupos_24_casos_em_3_niveis_e_24_itens_em_6_grupos(self):
        self.assertEqual((len(lg.NOCOES), len(lg.CASOS), len(lg.ITENS)), (20, 24, 24))
        self.assertEqual((len(lg.GRUPOS_NOCOES), len(lg.NIVEIS), len(lg.GRUPOS_LISTA)), (4, 3, 6))
        for lista, campo in ((lg.NOCOES, "termo"), (lg.CASOS, "titulo"), (lg.ITENS, "titulo")):
            ids = [x.id for x in lista]
            self.assertEqual(len(set(ids)), len(ids))
            for i in ids:
                self.assertRegex(i, r"^[a-z0-9_]{1,30}$")
            nomes = [getattr(x, campo) for x in lista]
            self.assertEqual(len(set(nomes)), len(nomes))
        self.assertEqual({n.grupo for n in lg.NOCOES}, set(lg.GRUPOS_NOCOES))
        self.assertEqual({i.grupo for i in lg.ITENS}, set(lg.GRUPOS_LISTA))
        for grupo in lg.GRUPOS_NOCOES:
            self.assertGreaterEqual(len(lg.nocoes_do_grupo(grupo)), 3, grupo)
        for grupo in lg.GRUPOS_LISTA:
            self.assertGreaterEqual(len([i for i in lg.ITENS if i.grupo == grupo]), 3, grupo)
        self.assertEqual(Counter(c.nivel for c in lg.CASOS), {1: 8, 2: 8, 3: 8})
        self.assertEqual([c.nivel for c in lg.CASOS], sorted(c.nivel for c in lg.CASOS))  # Do básico ao mais difícil
        self.assertEqual(set(lg.NIVEIS), {1, 2, 3})
        # Cartões e itens vêm agrupados na ordem dos grupos, porque as telas e o plano contam com isso
        self.assertEqual([n.grupo for n in lg.NOCOES], sorted((n.grupo for n in lg.NOCOES), key=lg.GRUPOS_NOCOES.index))
        self.assertEqual([i.grupo for i in lg.ITENS], sorted((i.grupo for i in lg.ITENS), key=lg.GRUPOS_LISTA.index))

    def test_cada_nocao_tem_explicacao_de_2_a_4_frases_exemplo_e_o_que_a_ti_faz(self):
        for n in lg.NOCOES:
            self.assertTrue(n.termo.strip(), n.id)
            self.assertIn(frases(n.explicacao), (2, 3, 4), n.id)
            self.assertIn(frases(n.exemplo), (1, 2), n.id)
            self.assertIn(frases(n.ti_faz), (1, 2), n.id)

    def test_as_nocoes_pedidas_estao_todas_la(self):
        termos = " | ".join(remover_acentos(n.termo).lower() for n in lg.NOCOES)
        for pedida in ("dado pessoal", "sensivel", "titular", "tratamento", "controlador", "operador", "encarregado", "finalidade", "necessidade", "bases legais", "direitos",
                       "minimizacao", "retencao", "seguranca", "registro das operacoes", "incidente", "anonimizacao", "pseudonimizacao", "sigilo", "prontuario", "perfil",
                       "auditoria", "fornecedor", "descarte"):
            self.assertIn(pedida, termos)

    def test_cada_caso_tem_3_ou_4_opcoes_diferentes_cada_uma_com_o_seu_porque_e_2_ou_3_passos(self):
        for c in lg.CASOS:
            self.assertIn(len(c.opcoes), (3, 4), c.id)
            self.assertLessEqual(len(c.opcoes), lg.MAX_OPCOES)
            textos, porques = [o[0] for o in c.opcoes], [o[1] for o in c.opcoes]
            self.assertEqual(len(set(textos)), len(textos), c.id)
            self.assertEqual(len(set(porques)), len(porques), c.id)
            self.assertIn(len(c.pratica), (2, 3), c.id)
            for texto in (c.contexto, *c.pratica, *textos, *porques):
                self.assertTrue(texto.strip(), c.id)
            self.assertIn(frases(c.contexto), (2, 3), c.id)
        self.assertEqual(set(Counter(len(c.opcoes) for c in lg.CASOS)), {3, 4})  # Tem casos de um tamanho e do outro

    def test_a_melhor_nao_e_sempre_a_mais_longa_nem_a_mais_curta(self):
        # Se a melhor fosse quase sempre a mais comprida, dava para acertar sem ler o caso
        mais_longa = sum(len(c.opcoes[lg.MELHOR][0]) > max(len(o[0]) for o in c.opcoes[1:]) for c in lg.CASOS)
        mais_curta = sum(len(c.opcoes[lg.MELHOR][0]) < min(len(o[0]) for o in c.opcoes[1:]) for c in lg.CASOS)
        self.assertLessEqual(mais_longa, 9)
        self.assertLessEqual(mais_curta, 9)

    def test_as_erradas_explicam_o_erro_e_a_melhor_nunca_manda_fazer_o_que_a_ti_nao_faz(self):
        for c in lg.CASOS:
            for texto, porque in c.opcoes:
                self.assertGreaterEqual(len(porque.split()), 8, (c.id, texto))  # Mais que um “está errada”
            for proibido in PROIBIDO_NA_MELHOR:
                self.assertNotIn(proibido, c.opcoes[lg.MELHOR][0].lower(), c.id)

    def test_tamanhos_que_cabem_na_tela_e_no_celular(self):
        for c in lg.CASOS:
            self.assertLessEqual(len(c.titulo), 32, c.id)
            for texto, _ in c.opcoes:
                self.assertLessEqual(len(texto), 90, c.id)  # Cabe em poucas linhas na janela e no botão do celular (que corta em 120)
        for n in lg.NOCOES:
            self.assertLessEqual(len(n.termo), 60, n.id)
        for i in lg.ITENS:
            self.assertLessEqual(len(i.titulo), 90, i.id)  # A caixinha do celular corta em 120
        for texto in textos_do_conteudo() + textos_da_tela():
            self.assertLess(len(texto), 1200, texto[:60])  # Um parágrafo; o celular corta um texto em 6000

    def test_sem_numero_percentual_multa_preco_prazo_nem_lei_alem_da_lgpd(self):
        for texto in textos_do_conteudo():
            self.assertIsNone(re.search(r"\d", texto), texto[:60])  # Sem prazo em horas ou dias, valor, percentual ou número de lei
            for palavra in ("%", "multa", "r$", "http", "www", ".com"):
                self.assertNotIn(palavra, texto.lower(), texto[:60])
        todos = "\n".join(textos_do_conteudo() + textos_da_tela())
        self.assertEqual(set(re.findall(r"\d{1,2}\.\d{3}/\d{4}", todos)), {"13.709/2018"})  # A única lei com número é a própria LGPD
        self.assertIsNone(re.search(r"\b(?:decreto|resolu[cç][aã]o|portaria|nbr|iso|cfm)\b", todos, re.I))

    def test_as_referencias_sao_so_artigos_da_lgpd_e_a_tela_sempre_manda_conferir_o_texto(self):
        self.assertGreaterEqual(len([n for n in lg.NOCOES if n.referencia]), 15)
        for n in lg.NOCOES:
            for pedaco in filter(None, re.split(r"[ ,]+", n.referencia.strip())):
                self.assertTrue(pedaco in ("art.", "arts.", "inciso", "incisos", "e") or re.fullmatch(r"\d{1,3}º?|[IVX]{1,4}", pedaco), (n.id, pedaco))
            texto = lg.texto_da_referencia(n)
            if n.referencia:
                self.assertTrue(texto.startswith("Lei 13.709/2018 (LGPD), art"), n.id)
                self.assertTrue(texto.endswith("Confira o texto atual."), n.id)
            else:
                self.assertEqual(texto, "")
        self.assertEqual(lg.nocao("sigilo_prontuario").referencia, "")  # Depende de outras normas, que o conteúdo não numera

    def test_sem_nome_de_pessoa_empresa_ou_marca_so_siglas_e_o_windows(self):
        achadas = set()
        for texto in textos_do_conteudo():
            achadas |= set(re.findall(r"(?<=[a-zà-ú,;)] )([A-ZÀ-Ú][\wÀ-ú]*)", texto))
        self.assertEqual(achadas - MAIUSCULAS_PERMITIDAS, set())
        marcas = ["goo" + "gle", "micro" + "soft", "whats" + "app", "tele" + "gram", "chat" + "gpt", "open" + "ai", "face" + "book", "insta" + "gram", "linked" + "in", "ama" + "zon",
                  "gem" + "ini", "cla" + "ude", "copi" + "lot"]
        for texto in textos_do_conteudo() + textos_da_tela():
            for marca in marcas:
                self.assertNotIn(marca, texto.lower(), texto[:60])

    def test_o_aviso_obrigatorio_e_os_limites_estao_escritos_como_o_pedido_manda(self):
        self.assertEqual(lg.AVISO, AVISO_DO_PEDIDO)
        for frase in ("de memória", "confira o texto atual", "inventadas", "Não usa IA nem internet", "parecer jurídico", "neste computador"):
            self.assertIn(frase, lg.LIMITES)
        self.assertIn("20 cartões em 4 grupos", lg.INTRO_NOCOES)
        self.assertIn("24 situações inventadas", lg.INTRO_CASOS)
        self.assertIn("100 se você acertou de primeira e 0 se não", lg.INTRO_CASOS)
        self.assertIn("só a melhor nota de cada caso fica guardada", lg.INTRO_CASOS)
        self.assertIn("o app não confere nada no seu ambiente", lg.INTRO_LISTA)
        self.assertIn("é um guia, não uma auditoria", lg.INTRO_LISTA)

    def test_o_titulo_e_o_mesmo_na_logica_e_no_celular_e_comeca_pelo_emoji_pedido(self):
        self.assertEqual(lg.TITULO, "🔐 LGPD e dados de saúde para TI")
        self.assertEqual(celular_lgpd.TITULO, lg.TITULO)
        self.assertIn("lg.TITULO", fonte("lgpd_saude_gui"))


class TestOrdem(SemBanco):
    def test_a_mesma_semente_da_sempre_a_mesma_ordem_e_cada_ordem_tem_cada_opcao_uma_vez(self):
        for c in lg.CASOS:
            for semente in (0, 1, 7, 12345, lg.MAX_SEMENTE - 1, lg.MAX_SEMENTE):
                ordem = lg.ordem_das_opcoes(c.id, semente)
                self.assertEqual(sorted(ordem), list(range(len(c.opcoes))), c.id)
                self.assertEqual(ordem, lg.ordem_das_opcoes(c.id, semente))
            self.assertGreater(len({tuple(lg.ordem_das_opcoes(c.id, s)) for s in range(40)}), 1, c.id)  # Outra semente, outra ordem

    def test_o_sorteio_e_repetivel_entre_execucoes_nao_depende_de_estado_nem_da_ordem_das_chamadas(self):
        pares = [(c.id, s) for c in lg.CASOS for s in (0, 5, 99)]
        random.seed(123)
        primeiro = [lg.ordem_das_opcoes(*p) for p in pares]
        for caso_id, semente in reversed(pares):
            lg.ordem_das_opcoes(caso_id, semente + 1000)  # Outras sementes, outra ordem de chamadas
        random.seed(456)  # O sorteio do módulo é só dele: o random do resto do programa não muda nada
        self.assertEqual(primeiro, [lg.ordem_das_opcoes(*p) for p in pares])

    def test_a_melhor_cai_em_posicoes_variadas_e_nenhuma_posicao_passa_de_40_por_cento_com_qualquer_semente(self):
        total = Counter()
        for semente in range(150):
            posicoes = Counter(lg.ordem_das_opcoes(c.id, semente).index(lg.MELHOR) for c in lg.CASOS)
            self.assertLessEqual(max(posicoes.values()), 0.4 * len(lg.CASOS), (semente, posicoes))
            total += posicoes
        self.assertEqual(set(total), {0, 1, 2, 3})
        for c in lg.CASOS:  # E em cada caso, de uma semente para outra, ela anda de lugar
            self.assertEqual({lg.ordem_das_opcoes(c.id, s).index(lg.MELHOR) for s in range(60)}, set(range(len(c.opcoes))), c.id)

    def test_semente_caso_ou_escolha_que_nao_existe_e_erro_comum(self):
        for semente in (-1, True, False, "1", 1.5, None, [1]):
            with self.assertRaises(ValueError, msg=semente):
                lg.ordem_das_opcoes(CASO_DE_4, semente)
        for caso_id in ("nada", None, ["x"], 5, ""):
            for funcao in (lg.caso, lg.opcoes, lg.pratica_em_texto, lg.proximo):
                with self.assertRaises(ValueError, msg=(funcao.__name__, caso_id)):
                    funcao(caso_id)
            with self.assertRaises(ValueError, msg=caso_id):
                lg.ordem_das_opcoes(caso_id, 1)
            with self.assertRaises(ValueError, msg=caso_id):
                lg.responder(caso_id, 0)

    def test_responder_certo_errado_e_escolha_invalida(self):
        for c in lg.CASOS:
            self.assertEqual([i for i in range(len(c.opcoes)) if lg.responder(c.id, i)[0]], [lg.MELHOR], c.id)  # Uma só é a melhor
            for i, (_, porque) in enumerate(c.opcoes):
                self.assertEqual(lg.responder(c.id, i)[1], porque)
                self.assertEqual(lg.nota(c.id, i), 100 if i == lg.MELHOR else 0)
            for ruim in (-1, len(c.opcoes), True, False, "0", None, 1.5, [0]):
                with self.assertRaises(ValueError, msg=(c.id, ruim)):
                    lg.responder(c.id, ruim)
                with self.assertRaises(ValueError, msg=(c.id, ruim)):
                    lg.nota(c.id, ruim)

    def test_o_proximo_caso_segue_a_lista_e_volta_ao_comeco(self):
        ids = [c.id for c in lg.CASOS]
        self.assertEqual([lg.proximo(i) for i in ids], ids[1:] + ids[:1])

    def test_o_que_fazer_na_pratica_vem_numerado(self):
        for c in lg.CASOS:
            linhas = lg.pratica_em_texto(c.id).split("\n")
            self.assertEqual(linhas, [f"{n}. {passo}" for n, passo in enumerate(c.pratica, 1)])

    def test_textos_curtos_das_notas_e_do_recorde(self):
        self.assertEqual(lg.rotulo_da_nota(None), "ainda não feito")
        self.assertEqual(lg.rotulo_da_nota(0), "melhor nota: 0")
        self.assertEqual(lg.rotulo_da_nota(100), "⭐ melhor nota: 100")
        self.assertEqual(lg.frase_do_recorde(None, 100, 100), "Primeira vez neste caso: a nota ficou guardada.")
        self.assertEqual(lg.frase_do_recorde(0, 100, 100), "🏆 Nova melhor nota! (antes: 0)")
        self.assertEqual(lg.frase_do_recorde(100, 0, 100), "Sua melhor nota neste caso: 100.")
        self.assertEqual(lg.frase_do_recorde(100, 100, 100), "Sua melhor nota neste caso: 100.")
        self.assertEqual(lg.frase_do_recorde(0, 0, 0), "Sua melhor nota neste caso: 0.")
        self.assertEqual(lg.frase_do_recorde(None, 100, None), "Não consegui guardar a nota agora.")


class TestBusca(SemBanco):
    def ids(self, texto):
        return [n.id for n in lg.buscar_nocoes(texto)]

    def test_sem_texto_vem_tudo_na_ordem_dos_grupos(self):
        for vazio in ("", "   ", " \n "):
            self.assertEqual(self.ids(vazio), [n.id for n in lg.NOCOES])

    def test_acha_sem_ligar_para_acento_nem_maiuscula(self):
        self.assertEqual(self.ids("SENSÍVEL"), self.ids("sensivel"))
        self.assertIn("dado_sensivel", self.ids("sensivel"))
        self.assertIn("incidente", self.ids("Incidente"))

    def test_varias_palavras_so_acham_o_cartao_que_tem_todas(self):
        self.assertLess(set(self.ids("dado sensivel")), set(self.ids("dado")))
        self.assertEqual(self.ids("incidente xyzw"), [])

    def test_o_cartao_com_a_palavra_no_proprio_termo_vem_primeiro(self):
        for palavra, primeiro in (("incidente", "incidente"), ("encarregado", "encarregado"), ("prontuario", "sigilo_prontuario"), ("fornecedor", "compartilhamento_fornecedor")):
            self.assertEqual(self.ids(palavra)[0], primeiro, palavra)

    def test_so_as_5_primeiras_palavras_contam_e_texto_sem_resultado_da_lista_vazia(self):
        self.assertEqual(self.ids("dado dado dado dado dado xyzw"), self.ids("dado"))
        self.assertEqual(self.ids("xyzw"), [])

    def test_cartao_grupo_ou_nivel_que_nao_existem_sao_erro_comum(self):
        for ruim in ("nada", None, ["x"], 5):
            with self.assertRaises(ValueError, msg=ruim):
                lg.nocao(ruim)
            with self.assertRaises(ValueError, msg=ruim):
                lg.item(ruim)
            with self.assertRaises(ValueError, msg=ruim):
                lg.nocoes_do_grupo(ruim)
        for ruim in (0, 4, "1", None):
            with self.assertRaises(ValueError, msg=ruim):
                lg.casos_do_nivel(ruim)


class TestBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(lg.PREFIXO)}

    def test_a_melhor_nota_so_sobe_e_fica_no_banco_como_numero(self):
        self.assertIsNone(lg.melhor_nota(CASO_DE_4))
        self.assertEqual(lg.registrar(CASO_DE_4, 1), (0, 0))
        self.assertEqual(lg.melhor_nota(CASO_DE_4), 0)
        self.assertEqual(lg.registrar(CASO_DE_4, lg.MELHOR), (100, 100))
        self.assertEqual(lg.registrar(CASO_DE_4, 2), (0, 100))  # Tentativa pior: a melhor nota fica
        self.assertEqual(lg.melhor_nota(CASO_DE_4), 100)
        self.assertEqual(self.meta(), {f"lgpd_saude:{CASO_DE_4}": "100"})
        self.assertIsNone(lg.melhor_nota(CASO_DE_3))  # Um caso não mexe no outro

    def test_registrar_a_mesma_tentativa_de_novo_nao_muda_nada(self):
        lg.registrar(CASO_DE_3, 1)
        antes = self.meta()
        self.assertEqual(lg.registrar(CASO_DE_3, 1), (0, 0))
        self.assertEqual(self.meta(), antes)

    def test_nota_zero_tambem_conta_como_feito_e_o_progresso_conta_feitos_e_notas_100(self):
        self.assertEqual(lg.progresso(), {"total": 24, "feitos": 0, "certos": 0})
        lg.registrar(CASO_DE_4, 1)
        self.assertEqual(lg.progresso(), {"total": 24, "feitos": 1, "certos": 0})
        lg.registrar(CASO_DE_3, lg.MELHOR)
        lg.registrar(OUTRO_CASO, lg.MELHOR)
        self.assertEqual(lg.progresso(), {"total": 24, "feitos": 3, "certos": 2})
        self.assertEqual(lg.notas_guardadas(), {CASO_DE_4: 0, CASO_DE_3: 100, OUTRO_CASO: 100})

    def test_valor_estragado_no_banco_vira_nao_feito_e_o_proximo_registro_conserta(self):
        for lixo in ("abc", "101", "-1", "", "2.5", "None"):
            cand_db.meta_salvar(f"lgpd_saude:{CASO_DE_4}", lixo)
            self.assertIsNone(lg.melhor_nota(CASO_DE_4), lixo)
        self.assertEqual(lg.progresso()["feitos"], 0)
        self.assertEqual(lg.registrar(CASO_DE_4, lg.MELHOR), (100, 100))
        self.assertEqual(lg.melhor_nota(CASO_DE_4), 100)

    def test_chave_parecida_ou_de_caso_que_nao_existe_nao_conta(self):
        cand_db.meta_salvar(f"lgpdXsaude:{CASO_DE_4}", "100")  # No LIKE do banco o “_” vale por qualquer letra
        cand_db.meta_salvar("lgpd_saude:nada", "100")
        cand_db.meta_salvar("lgpd_saude:", "100")
        self.assertEqual(lg.notas_guardadas(), {})
        self.assertIsNone(lg.melhor_nota(CASO_DE_4))
        cand_db.meta_salvar("lgpdXsaude:marca:inventario", "1")
        self.assertEqual(lg.marcados(), set())

    def test_so_a_melhor_nota_e_as_marcas_vao_para_o_banco_nunca_texto_ou_escolhas(self):
        lg.registrar(CASO_DE_4, 2)
        lg.registrar(CASO_DE_3, lg.MELHOR)
        lg.marcar("inventario")
        lg.marcar("backup_automatico", False)
        for chave, valor in self.meta().items():
            self.assertTrue(chave.startswith("lgpd_saude:"), chave)
            if chave.startswith(lg.PREFIXO_MARCA):
                self.assertIn(valor, ("0", "1"))
            else:
                self.assertRegex(valor, r"^\d{1,3}$")
        self.assertEqual(sorted(self.meta()), sorted([f"lgpd_saude:{CASO_DE_4}", f"lgpd_saude:{CASO_DE_3}", "lgpd_saude:marca:inventario", "lgpd_saude:marca:backup_automatico"]))

    def test_caso_ou_escolha_que_nao_existe_e_erro_comum_e_nao_grava(self):
        for ruim in ("nada", None, ["x"], 5):
            with self.assertRaises(ValueError, msg=ruim):
                lg.melhor_nota(ruim)
            with self.assertRaises(ValueError, msg=ruim):
                lg.registrar(ruim, 0)
        for escolha in (-1, 3, 9, True, "0", None):  # O caso de 3 opções vai de 0 a 2
            with self.assertRaises(ValueError, msg=escolha):
                lg.registrar(CASO_DE_3, escolha)
        self.assertEqual(self.meta(), {})

    def test_as_notas_e_as_caixinhas_nao_se_misturam(self):
        lg.marcar("inventario")
        self.assertEqual((lg.notas_guardadas(), lg.progresso()["feitos"]), ({}, 0))
        lg.registrar(CASO_DE_4, lg.MELHOR)
        self.assertEqual(lg.marcados(), {"inventario"})


class TestLista(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(lg.PREFIXO)}

    def test_comeca_vazia_e_marcar_devolve_a_porcentagem_nova(self):
        self.assertEqual((lg.marcados(), lg.porcentagem()), (set(), 0))
        self.assertEqual([i.id for i in lg.pendentes()], [i.id for i in lg.ITENS])
        self.assertEqual(lg.marcar(lg.ITENS[0].id), 4)  # 1 de 24
        self.assertEqual(lg.marcados(), {lg.ITENS[0].id})
        self.assertEqual(self.meta(), {f"lgpd_saude:marca:{lg.ITENS[0].id}": "1"})
        self.assertEqual(lg.marcar(lg.ITENS[0].id, False), 0)
        self.assertEqual(lg.marcados(), set())
        self.assertEqual(self.meta(), {f"lgpd_saude:marca:{lg.ITENS[0].id}": "0"})

    def test_marcar_tudo_da_100_e_a_porcentagem_arredonda(self):
        for i in lg.ITENS[:12]:
            lg.marcar(i.id)
        self.assertEqual(lg.porcentagem(), 50)
        for i in lg.ITENS[12:]:
            pontos = lg.marcar(i.id)
        self.assertEqual(pontos, 100)
        self.assertEqual(lg.pendentes(), [])
        self.assertEqual(lg.porcentagem([i.id for i in lg.ITENS[:5]]), 21)  # 5 de 24 = 20,8
        self.assertEqual(lg.porcentagem(["inventario", "nada"]), 4)  # Item que não existe não conta
        self.assertEqual(lg.porcentagem([]), 0)

    def test_valor_estranho_ou_item_que_nao_existe_no_banco_nao_conta(self):
        for lixo in ("sim", "true", "2", "", "01", "1 "):
            cand_db.meta_salvar("lgpd_saude:marca:inventario", lixo)
            self.assertEqual(lg.marcados(), set(), lixo)
        cand_db.meta_salvar("lgpd_saude:marca:nada", "1")
        self.assertEqual((lg.marcados(), lg.porcentagem()), (set(), 0))

    def test_item_que_nao_existe_e_erro_comum_e_nao_grava(self):
        for ruim in ("nada", None, ["x"], 5, ""):
            with self.assertRaises(ValueError, msg=ruim):
                lg.marcar(ruim)
            with self.assertRaises(ValueError, msg=ruim):
                lg.marcar(ruim, False)
        self.assertEqual(self.meta(), {})

    def test_o_resumo_diz_quantos_faltam_e_por_qual_comecar(self):
        self.assertEqual(lg.resumo_da_lista(), f"Faltam 24 itens de 24. Comece pelo primeiro da lista que falta: {lg.ITENS[0].titulo}.")
        for i in lg.ITENS[:-1]:
            lg.marcar(i.id)
        self.assertEqual(lg.resumo_da_lista(), f"Falta 1 item de 24. Comece pelo primeiro da lista que falta: {lg.ITENS[-1].titulo}.")
        lg.marcar(lg.ITENS[-1].id)
        self.assertTrue(lg.resumo_da_lista().startswith("✔ Tudo marcado."))

    def test_o_plano_lista_so_o_que_falta_em_ordem_de_grupo_com_o_como_comecar(self):
        plano = lg.plano_de_melhoria()
        linhas = plano.split("\n")
        self.assertEqual(linhas[0], "Plano de melhoria da segurança dos dados de pacientes na TI da clínica")
        self.assertEqual(linhas[1], lg.resumo_da_lista())
        self.assertTrue(linhas[-1].startswith("Material de estudo, escrito de memória"))
        posicoes = [plano.index(f"- {i.titulo}") for i in lg.ITENS]  # Todos faltam: todos aparecem, na ordem da lista
        self.assertEqual(posicoes, sorted(posicoes))
        self.assertEqual(plano.count("  Como começar: "), 24)
        for grupo in lg.GRUPOS_LISTA:
            self.assertIn(f"\n{grupo}\n", plano)
        marcados = [lg.ITENS[0], lg.ITENS[-1]]
        for i in marcados:
            lg.marcar(i.id)
        plano = lg.plano_de_melhoria()
        for i in marcados:
            self.assertNotIn(i.titulo, plano.split("\n", 2)[2])  # No resumo de cima só entra o primeiro que falta
            self.assertNotIn(i.como_comecar, plano)
        self.assertEqual(plano.count("  Como começar: "), 22)
        self.assertEqual(plano, lg.plano_de_melhoria([i.id for i in marcados]))  # Dar as marcas de fora dá o mesmo plano
        for i in lg.ITENS:
            lg.marcar(i.id)
        pronto = lg.plano_de_melhoria()
        self.assertNotIn("Como começar", pronto)
        self.assertIn("✔ Tudo marcado.", pronto)

    def test_o_grupo_so_aparece_no_plano_se_falta_algo_nele(self):
        primeiro = lg.GRUPOS_LISTA[0]
        for i in lg.ITENS:
            if i.grupo == primeiro:
                lg.marcar(i.id)
        plano = lg.plano_de_melhoria()
        self.assertNotIn(f"\n{primeiro}\n", plano)
        self.assertIn(f"\n{lg.GRUPOS_LISTA[1]}\n", plano)


class TestArquitetura(SemBanco):
    def imports(self, nome):
        arvore = ast.parse(fonte(nome))
        nomes = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(("modules." if no.level == 1 else "") + no.module)
        return nomes, ast.get_docstring(arvore)

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        logica, doc_logica = self.imports("lgpd_saude")
        celular_, doc_celular = self.imports("celular_lgpd_saude")
        tela, doc_tela = self.imports("lgpd_saude_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas", "modules.utils"})
        self.assertLessEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.lgpd_saude"})
        self.assertLessEqual({i for i in tela if i.startswith("modules")}, {"modules.lgpd_saude", "modules.ui_tema", "modules.utils"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(lg_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(lg_gui.abrir).bind(None, None)

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_da_lista_nem_de_pagina_do_menu(self):
        emoji = lg.TITULO.split()[0]
        self.assertEqual(emoji, "🔐")
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte("novas_funcoes_gui"), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        self.assertNotIn(emoji, [pagina[1].split()[0] for pagina in celular_menu.PAGINAS])  # O nome da página do menu é o segundo item
        for nome in (m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_lgpd_saude.py"):
            achou = re.search(r'^TITULO = "(\S+) ', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != emoji, nome)  # Nenhum outro adaptador do celular usa o mesmo emoji
        self.assertNotIn(emoji, "".join(n.termo + n.explicacao for n in lg.NOCOES))

    def test_o_id_do_celular_e_do_formato_pedido_e_nao_repete_o_de_outro_adaptador(self):
        self.assertEqual(celular_lgpd.ID, "lgpd_saude")
        self.assertRegex(celular_lgpd.ID, r"^[a-z0-9_]+$")
        for nome in (m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_lgpd_saude.py"):
            achou = re.search(r'^ID = "([^"]+)"', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != celular_lgpd.ID, nome)
        self.assertGreaterEqual(len(celular_lgpd.RESUMO), 25)
        self.assertTrue(celular_lgpd.RESUMO.endswith("."))
        self.assertNotIn("Novo na", celular_lgpd.RESUMO + celular_lgpd.TITULO)

    def test_higiene_dos_arquivos_e_dos_textos(self):
        caminhos = [os.path.join("modules", n + ".py") for n in MEUS_MODULOS] + [os.path.join("tests", "test_lgpd_saude.py")]
        for caminho in caminhos:
            with open(os.path.join(RAIZ, caminho), encoding="utf-8") as arquivo:
                conteudo = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", conteudo), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", conteudo), caminho)  # Nenhum número de versão do app
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", conteudo), caminho)  # Nem e-mail
            self.assertIsNone(re.search(r"[A-Za-z]:\\+Users", conteudo), caminho)
            for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", conteudo):
                self.assertRegex(ip, r"^(192\.0\.2|198\.51\.100|203\.0\.113)\.\d{1,3}$", f"{caminho}: {ip}")  # Só endereços reservados para exemplos
            self.assertNotIn("\r", conteudo, caminho)
        refs = faxina.carregar_referencias(RAIZ, com_dados_locais=False)  # Sem ler nenhum dado do seu PC
        for caminho in caminhos:
            with open(os.path.join(RAIZ, caminho), encoding="utf-8") as arquivo:
                self.assertEqual(faxina.verificar_texto(caminho.replace(os.sep, "/"), arquivo.read(), refs), [], caminho)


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

    def abrir(self):
        refs = lg_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def copiando(self):
        """Troca a área de transferência de verdade por peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(lg.PREFIXO)}

    def cartoes_visiveis(self, refs):
        return [i for i, c in refs["cartoes"].items() if c.winfo_manager()]

    def linhas_visiveis(self, refs):
        return [linha for linha in refs["linhas"] if linha[0].winfo_manager()]

    def quadros_visiveis(self, refs):
        return [nome for nome, quadro in refs["quadros"].items() if quadro.winfo_manager()]

    def lugar_da_melhor(self, refs):
        return refs["estado"]["ordem"].index(lg.MELHOR)

    def lugar_de_uma_errada(self, refs):
        return next(p for p, i in enumerate(refs["estado"]["ordem"]) if i != lg.MELHOR)

    # --- A janela e o aviso ---
    def test_abre_escondida_com_titulo_aviso_no_topo_tres_abas_e_a_aba_das_nocoes(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), lg.TITULO)
        self.assertEqual(refs["aviso"].cget("text"), lg.AVISO)
        self.assertEqual(list(refs["abas"]._name_list), ["Noções", "Casos", "Minha lista"])
        self.assertEqual(refs["abas"].get(), "Noções")
        self.assertTrue(refs["dialogo"].bind("<Escape>"))
        self.assertEqual(refs["contagem"].cget("text"), "20 de 20 cartões")
        self.assertEqual(sorted(self.cartoes_visiveis(refs)), sorted(n.id for n in lg.NOCOES))
        self.assertTrue(refs["intro_nocoes"].winfo_manager())

    def test_o_aviso_fica_fora_das_abas_entao_aparece_em_todas(self):
        refs = self.abrir()
        for aba in ("Noções", "Casos", "Minha lista"):
            refs["abas"].set(aba)
            self.assertEqual(refs["abas"].get(), aba)
            self.assertEqual(refs["aviso"].cget("text"), AVISO_DO_PEDIDO, aba)
            self.assertEqual(refs["aviso"].winfo_manager(), "pack", aba)
            self.assertIs(refs["aviso"].master, refs["dialogo"])  # Filho da janela e não de uma aba
        self.assertIn(lg.AVISO, textos_de(refs["dialogo"]))

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    # --- Noções ---
    def test_cada_cartao_mostra_termo_explicacao_exemplo_o_que_a_ti_faz_e_a_referencia_so_quando_ha(self):
        refs = self.abrir()
        for n in lg.NOCOES:
            textos = textos_de(refs["cartoes"][n.id])
            for esperado in (n.termo, n.explicacao, f"{lg.ROTULO_EXEMPLO}: {n.exemplo}", f"{lg.ROTULO_TI}: {n.ti_faz}"):
                self.assertIn(esperado, textos, n.id)
            referencias = {t for t in textos if t.startswith("Referência:")}  # O rótulo do CustomTkinter e o de dentro dele contam duas vezes: por isso um conjunto
            self.assertEqual(referencias, {f"Referência: {lg.texto_da_referencia(n)}"} if n.referencia else set(), n.id)
        tela = "\n".join(textos_de(refs["rolagem_nocoes"]))
        for esperado in (lg.INTRO, lg.INTRO_NOCOES, lg.LIMITES, *lg.GRUPOS_NOCOES):  # Os limites da função ficam na tela
            self.assertIn(esperado, tela)

    def test_a_busca_mostra_so_os_cartoes_com_todas_as_palavras_agrupados_e_avisa_quando_nao_acha(self):
        refs = self.abrir()
        achados = lg.buscar_nocoes("dado")
        self.assertEqual(refs["buscar"]("dado"), len(achados))
        self.assertEqual(sorted(self.cartoes_visiveis(refs)), sorted(n.id for n in achados))
        self.assertEqual(refs["busca"].get(), "dado")
        self.assertEqual(refs["contagem"].cget("text"), f"{len(achados)} de 20 cartões com “dado”")
        self.assertFalse(refs["intro_nocoes"].winfo_manager())  # Buscando, a explicação sai da frente
        self.assertFalse(refs["sem_resultado"].winfo_manager())
        for grupo, titulo in refs["titulos_dos_grupos"].items():
            self.assertEqual(bool(titulo.winfo_manager()), any(n.grupo == grupo for n in achados), grupo)  # Grupo sem cartão visível não mostra o título
        # Os títulos e os cartões aparecem na ordem dos grupos, cada título antes dos seus cartões
        pecas = {**{w: ("titulo", g) for g, w in refs["titulos_dos_grupos"].items()}, **{w: ("cartao", i) for i, w in refs["cartoes"].items()}}
        na_tela = [pecas[w] for w in refs["rolagem_nocoes"].pack_slaves() if w in pecas]
        grupo_atual, vistos = None, []
        for tipo, valor in na_tela:
            if tipo == "titulo":
                grupo_atual = valor
                vistos.append(valor)
            else:
                self.assertEqual(lg.nocao(valor).grupo, grupo_atual, valor)
        self.assertEqual(vistos, [g for g in lg.GRUPOS_NOCOES if g in vistos])
        # Sem resultado: a mensagem aparece e nenhum cartão
        self.assertEqual(refs["buscar"]("xyzw"), 0)
        self.assertEqual(self.cartoes_visiveis(refs), [])
        self.assertTrue(refs["sem_resultado"].winfo_manager())
        self.assertEqual(refs["contagem"].cget("text"), "0 de 20 cartões com “xyzw”")
        # Limpar volta a mostrar tudo
        self.assertEqual(refs["buscar"](""), 20)
        self.assertEqual(refs["busca"].get(), "")
        self.assertEqual(len(self.cartoes_visiveis(refs)), 20)
        self.assertTrue(refs["intro_nocoes"].winfo_manager())
        self.assertFalse(refs["sem_resultado"].winfo_manager())

    def test_escrever_no_campo_de_busca_filtra_igual_e_o_teclado_esta_ligado(self):
        refs = self.abrir()
        self.assertTrue(refs["busca"]._entry.bind("<KeyRelease>"))  # Cada tecla solta refaz a lista (a marca fica no campo de dentro)
        refs["busca"].insert(0, "  SENSÍVEL ")
        self.assertEqual(refs["filtrar"](), len(lg.buscar_nocoes("sensivel")))
        self.assertEqual(sorted(self.cartoes_visiveis(refs)), sorted(n.id for n in lg.buscar_nocoes("sensivel")))
        self.assertIn("dado_sensivel", self.cartoes_visiveis(refs))

    # --- Casos ---
    def test_a_aba_dos_casos_abre_na_explicacao_com_os_24_casos_sem_nota_e_com_os_limites(self):
        refs = self.abrir()
        self.assertEqual(self.quadros_visiveis(refs), ["intro"])
        self.assertEqual(set(refs["botoes"]), {c.id for c in lg.CASOS})
        for c in lg.CASOS:
            self.assertEqual(refs["botoes"][c.id].cget("text"), c.titulo)
            self.assertEqual(refs["notas"][c.id].cget("text"), f"{lg.NIVEIS[c.nivel]} · ainda não feito")
        self.assertEqual(refs["progresso"].cget("text"), "0 de 24 casos feitos • 0 com nota 100")
        self.assertEqual((refs["proximo"].cget("state"), refs["refazer"].cget("state")), ("disabled", "disabled"))
        tela = "\n".join(textos_de(refs["quadros"]["intro"]))
        for esperado in (lg.INTRO_CASOS, lg.LIMITES):
            self.assertIn(esperado, tela)

    def test_clicar_no_caso_mostra_titulo_nivel_contexto_e_as_opcoes_na_ordem_sorteada(self):
        refs = self.abrir()
        c = lg.caso(CASO_DE_4)
        refs["botoes"][CASO_DE_4].invoke()  # O clique de verdade
        self.assertEqual(self.quadros_visiveis(refs), ["caso"])
        self.assertEqual((refs["titulo_do_caso"].cget("text"), refs["nivel_do_caso"].cget("text"), refs["contexto"].cget("text")), (c.titulo, lg.NIVEIS[c.nivel], c.contexto))
        self.assertEqual(len(self.linhas_visiveis(refs)), 4)
        refs["iniciar"](CASO_DE_4, semente=7)
        ordem = lg.ordem_das_opcoes(CASO_DE_4, 7)
        self.assertEqual(refs["estado"]["ordem"], ordem)
        self.assertEqual([linha[2].cget("text") for linha in refs["linhas"]], [c.opcoes[i][0] for i in ordem])
        self.assertEqual([linha[1].cget("text") for linha in refs["linhas"]], list("ABCD"))
        self.assertFalse(refs["feedback"].winfo_manager())  # Nada de resposta antes de escolher
        self.assertEqual((refs["proximo"].cget("state"), refs["refazer"].cget("state")), ("disabled", "normal"))
        for linha in refs["linhas"]:
            self.assertTrue(linha[2]._label.bind("<Button-1>"))  # Clicar no texto da opção também escolhe (o CTkLabel só devolve a marca pelo rótulo de dentro)
        refs["iniciar"](CASO_DE_3, semente=7)  # Caso de 3 opções: a quarta linha some
        self.assertEqual(len(self.linhas_visiveis(refs)), 3)
        self.assertFalse(refs["linhas"][3][0].winfo_manager())

    def test_acertar_pinta_de_verde_mostra_o_porque_a_pratica_e_libera_o_proximo(self):
        refs = self.abrir()
        refs["iniciar"](CASO_DE_4, semente=3)
        c = lg.caso(CASO_DE_4)
        lugar = self.lugar_da_melhor(refs)
        antes = refs["linhas"][lugar][1].cget("fg_color")
        refs["linhas"][lugar][1].invoke()  # O clique de verdade na letra
        self.assertNotEqual(refs["linhas"][lugar][1].cget("fg_color"), antes)
        self.assertEqual(refs["feedback"].cget("text"), f"✔ {lg.ACERTOU} {c.opcoes[lg.MELHOR][1]}")
        self.assertFalse(refs["dica"].winfo_manager())  # Acertou: não há “a melhor era”
        self.assertEqual(refs["pratica_texto"].cget("text"), lg.pratica_em_texto(CASO_DE_4))
        self.assertTrue(refs["pratica_titulo"].winfo_manager())
        self.assertEqual(refs["nota_texto"].cget("text"), "Nota deste caso: 100 de 100. Primeira vez neste caso: a nota ficou guardada.")
        self.assertEqual(refs["proximo"].cget("state"), "normal")
        self.assertEqual(self.meta(), {f"lgpd_saude:{CASO_DE_4}": "100"})
        self.assertEqual(refs["notas"][CASO_DE_4].cget("text"), f"{lg.NIVEIS[c.nivel]} · ⭐ melhor nota: 100")
        self.assertEqual(refs["progresso"].cget("text"), "1 de 24 casos feitos • 1 com nota 100")

    def test_errar_mostra_o_porque_da_escolhida_qual_era_a_melhor_e_a_pratica(self):
        refs = self.abrir()
        refs["iniciar"](CASO_DE_3, semente=4)
        c = lg.caso(CASO_DE_3)
        lugar = self.lugar_de_uma_errada(refs)
        escolhida = refs["estado"]["ordem"][lugar]
        refs["linhas"][lugar][1].invoke()
        self.assertEqual(refs["feedback"].cget("text"), f"✘ {lg.ERROU} {c.opcoes[escolhida][1]}")
        self.assertTrue(refs["dica"].winfo_manager())
        self.assertEqual(refs["dica"].cget("text"), f"✔ A melhor opção era: {c.opcoes[lg.MELHOR][0]}\n{c.opcoes[lg.MELHOR][1]}")
        self.assertEqual(refs["pratica_texto"].cget("text"), lg.pratica_em_texto(CASO_DE_3))
        self.assertEqual(refs["nota_texto"].cget("text"), "Nota deste caso: 0 de 100. Primeira vez neste caso: a nota ficou guardada.")
        self.assertEqual(self.meta(), {f"lgpd_saude:{CASO_DE_3}": "0"})  # Nota zero também fica guardada: o caso foi feito
        self.assertEqual(refs["notas"][CASO_DE_3].cget("text"), f"{lg.NIVEIS[c.nivel]} · melhor nota: 0")
        self.assertEqual(refs["progresso"].cget("text"), "1 de 24 casos feitos • 0 com nota 100")

    def test_so_vale_a_primeira_resposta_de_cada_tentativa_e_botoes_sem_caso_aberto_nao_fazem_nada(self):
        refs = self.abrir()
        self.assertIsNone(refs["escolher"](0))  # Nenhum caso aberto
        refs["proximo"].invoke()
        refs["refazer"].invoke()
        self.assertEqual((self.quadros_visiveis(refs), self.meta()), (["intro"], {}))
        refs["iniciar"](CASO_DE_4, semente=1)
        self.assertIsNone(refs["escolher"](-1))
        self.assertIsNone(refs["escolher"](4))  # O caso tem 4 opções: de 0 a 3
        self.assertIsNone(refs["escolher"](9))
        self.assertFalse(refs["escolher"](self.lugar_de_uma_errada(refs)))
        feedback = refs["feedback"].cget("text")
        self.assertIsNone(refs["escolher"](self.lugar_da_melhor(refs)))  # Já respondeu: trocar para a certa depois não vale
        self.assertEqual((refs["feedback"].cget("text"), self.meta()), (feedback, {f"lgpd_saude:{CASO_DE_4}": "0"}))

    def test_refazer_recomeca_o_caso_e_o_proximo_leva_ao_caso_seguinte_ate_voltar_ao_primeiro(self):
        refs = self.abrir()
        refs["iniciar"](CASO_DE_4, semente=2)
        refs["escolher"](self.lugar_de_uma_errada(refs))
        refs["refazer"].invoke()
        self.assertEqual((refs["estado"]["id"], refs["estado"]["respondida"]), (CASO_DE_4, False))
        self.assertFalse(refs["feedback"].winfo_manager())
        self.assertEqual(refs["proximo"].cget("state"), "disabled")
        refs["escolher"](self.lugar_da_melhor(refs))
        self.assertEqual(self.meta(), {f"lgpd_saude:{CASO_DE_4}": "100"})  # Refazer e acertar sobe a nota
        self.assertIn("Nova melhor nota", refs["nota_texto"].cget("text"))
        refs["proximo"].invoke()
        self.assertEqual(refs["estado"]["id"], lg.proximo(CASO_DE_4))
        self.assertEqual(refs["titulo_do_caso"].cget("text"), lg.caso(lg.proximo(CASO_DE_4)).titulo)
        ultimo = lg.CASOS[-1].id
        refs["iniciar"](ultimo, semente=0)
        refs["escolher"](self.lugar_da_melhor(refs))
        refs["proximo"].invoke()
        self.assertEqual(refs["estado"]["id"], lg.CASOS[0].id)

    def test_pior_tentativa_nao_apaga_a_melhor_nota(self):
        refs = self.abrir()
        refs["iniciar"](CASO_DE_4, semente=5)
        refs["escolher"](self.lugar_da_melhor(refs))
        refs["iniciar"](CASO_DE_4, semente=6)
        refs["escolher"](self.lugar_de_uma_errada(refs))
        self.assertEqual(refs["nota_texto"].cget("text"), "Nota deste caso: 0 de 100. Sua melhor nota neste caso: 100.")
        self.assertEqual(self.meta(), {f"lgpd_saude:{CASO_DE_4}": "100"})
        self.assertEqual(refs["notas"][CASO_DE_4].cget("text"), f"{lg.NIVEIS[lg.caso(CASO_DE_4).nivel]} · ⭐ melhor nota: 100")

    def test_todos_os_casos_abrem_e_respondem_certo_na_janela_e_o_progresso_chega_a_24(self):
        refs = self.abrir()
        for c in lg.CASOS:
            refs["botoes"][c.id].invoke()
            self.assertEqual(refs["estado"]["id"], c.id)
            self.assertEqual(len(self.linhas_visiveis(refs)), len(c.opcoes), c.id)
            self.assertEqual(refs["escolher"](self.lugar_da_melhor(refs)), True, c.id)
        self.assertEqual(refs["progresso"].cget("text"), "24 de 24 casos feitos • 24 com nota 100")
        self.assertEqual(lg.progresso(), {"total": 24, "feitos": 24, "certos": 24})

    def test_o_que_o_celular_guardou_aparece_na_janela_ao_abrir(self):
        celular_lgpd.agir("escolher", {"c": CASO_DE_4, "o": lg.MELHOR}, {})
        celular_lgpd.agir("escolher", {"c": CASO_DE_3, "o": 1}, {})
        celular_lgpd.agir("marcar", {"id": "inventario", "marcada": True}, {})
        refs = self.abrir()
        self.assertEqual(refs["notas"][CASO_DE_4].cget("text"), f"{lg.NIVEIS[lg.caso(CASO_DE_4).nivel]} · ⭐ melhor nota: 100")
        self.assertEqual(refs["notas"][CASO_DE_3].cget("text"), f"{lg.NIVEIS[lg.caso(CASO_DE_3).nivel]} · melhor nota: 0")
        self.assertEqual(refs["progresso"].cget("text"), "2 de 24 casos feitos • 1 com nota 100")
        self.assertEqual(refs["caixas"]["inventario"].get(), 1)
        self.assertEqual(refs["porcentagem"].cget("text"), "4% pronto")

    # --- Minha lista ---
    def test_a_lista_abre_vazia_com_as_24_caixinhas_agrupadas_e_o_porque_e_o_como_comecar(self):
        refs = self.abrir()
        self.assertEqual(set(refs["caixas"]), {i.id for i in lg.ITENS})
        self.assertEqual({c.get() for c in refs["caixas"].values()}, {0})
        self.assertEqual(refs["porcentagem"].cget("text"), "0% pronto")
        self.assertEqual(refs["barra"].get(), 0)
        self.assertEqual(refs["resumo"].cget("text"), lg.resumo_da_lista())
        self.assertEqual(refs["botao_copiar"].cget("text"), "📋 Copiar meu plano de melhoria")
        tela = textos_de(refs["dialogo"])
        for i in lg.ITENS:
            self.assertEqual(refs["caixas"][i.id].cget("text"), i.titulo)
            self.assertIn(f"Por que importa: {i.por_que}", tela)
            self.assertIn(f"Como começar: {i.como_comecar}", tela)
        for grupo in lg.GRUPOS_LISTA:
            self.assertIn(grupo, tela)
        self.assertIn(lg.INTRO_LISTA, tela)  # O limite (“o app não confere nada”) está escrito na própria aba

    def test_cada_clique_guarda_no_banco_atualiza_a_porcentagem_e_desmarcar_volta_atras(self):
        refs = self.abrir()
        refs["caixas"]["inventario"].toggle()  # É o que o clique faz
        self.assertEqual(lg.marcados(), {"inventario"})
        self.assertEqual(refs["porcentagem"].cget("text"), "4% pronto")
        self.assertAlmostEqual(refs["barra"].get(), 0.04)
        self.assertEqual(refs["resumo"].cget("text"), lg.resumo_da_lista())
        self.assertEqual(self.meta(), {"lgpd_saude:marca:inventario": "1"})
        refs["caixas"]["inventario"].toggle()
        self.assertEqual((lg.marcados(), refs["porcentagem"].cget("text")), (set(), "0% pronto"))
        self.assertEqual(self.meta(), {"lgpd_saude:marca:inventario": "0"})
        for i in lg.ITENS:
            refs["caixas"][i.id].toggle()
        self.assertEqual((refs["porcentagem"].cget("text"), refs["barra"].get()), ("100% pronto", 1))
        self.assertTrue(refs["resumo"].cget("text").startswith("✔ Tudo marcado."))

    def test_as_marcas_do_banco_aparecem_marcadas_ao_abrir_a_janela(self):
        for i in lg.ITENS[:6]:
            lg.marcar(i.id)
        refs = self.abrir()
        self.assertEqual({i for i, c in refs["caixas"].items() if c.get()}, {i.id for i in lg.ITENS[:6]})
        self.assertEqual(refs["porcentagem"].cget("text"), "25% pronto")
        self.assertEqual(refs["resumo"].cget("text"), lg.resumo_da_lista())

    def test_o_botao_de_copiar_leva_o_plano_de_melhoria_e_nada_mais_para_a_area_de_transferencia(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        refs["caixas"]["inventario"].toggle()
        refs["botao_copiar"].invoke()  # O clique de verdade
        limpar.assert_called_once_with()
        anexar.assert_called_once_with(lg.plano_de_melhoria())
        self.assertNotIn("Inventário dos equipamentos", anexar.call_args[0][0].split("\n", 2)[2])  # O que já está marcado não vai no plano
        self.assertEqual(refs["status_da_lista"].cget("text"), "✔ Plano copiado. Cole num documento ou numa mensagem ao responsável.")
        self.assertEqual(refs["copiar_plano"](), lg.plano_de_melhoria())
        for i in lg.ITENS:
            lg.marcar(i.id)
        limpar.reset_mock()
        anexar.reset_mock()
        refs["copiar_plano"]()
        anexar.assert_called_once_with(lg.plano_de_melhoria())
        self.assertIn("Tudo está marcado", refs["status_da_lista"].cget("text"))

    # --- Tamanhos e erros ---
    def test_o_texto_de_cada_opcao_e_o_titulo_de_cada_caso_cabem_na_tela(self):
        fonte_do_texto = tema.fonte(13)
        largura_da_opcao = lg_gui.LARGURA_DO_CASO - 100  # O que o texto da opção tem para quebrar linha
        for c in lg.CASOS:
            for texto, _ in c.opcoes:
                self.assertLess(fonte_do_texto.measure(texto), 3 * largura_da_opcao, texto)  # No máximo três linhas
            self.assertLess(fonte_do_texto.measure(c.titulo), lg_gui.LARGURA_DA_LISTA - 50, c.titulo)  # O título cabe numa linha do botão da esquerda
        refs = self.abrir()
        self.assertLessEqual(len(refs["linhas"]), lg.MAX_OPCOES)
        self.assertEqual(len(refs["linhas"]), max(len(c.opcoes) for c in lg.CASOS))  # Uma linha para o caso que tem mais opções
        self.assertEqual(len(lg_gui.LETRAS), lg.MAX_OPCOES)

    def test_banco_com_erro_nao_derruba_a_janela(self):
        limpar, anexar = self.copiando()
        with mock.patch.object(cand_db, "meta_com_prefixo", side_effect=RuntimeError("banco travado")), \
                mock.patch.object(cand_db, "meta_salvar", side_effect=RuntimeError("banco travado")):
            refs = self.abrir()
            self.assertEqual(refs["notas"][CASO_DE_4].cget("text"), f"{lg.NIVEIS[lg.caso(CASO_DE_4).nivel]} · ainda não feito")
            self.assertEqual(refs["progresso"].cget("text"), "24 casos")
            self.assertEqual(refs["porcentagem"].cget("text"), "—")
            refs["iniciar"](CASO_DE_4, semente=1)
            self.assertTrue(refs["escolher"](self.lugar_da_melhor(refs)))  # O resultado aparece mesmo sem poder guardar
            self.assertEqual(refs["nota_texto"].cget("text"), "Nota deste caso: 100 de 100. Não consegui guardar a nota agora.")
            refs["caixas"]["inventario"].toggle()  # Não deu para guardar: a caixinha volta ao que estava
            self.assertEqual(refs["caixas"]["inventario"].get(), 0)
            self.assertIn("Não consegui guardar a marca", refs["status_da_lista"].cget("text"))
            self.assertIsNone(refs["copiar_plano"]())  # Sem as marcas não dá para saber o que falta
            self.assertIn("Não consegui montar o plano", refs["status_da_lista"].cget("text"))
            limpar.assert_not_called()
            anexar.assert_not_called()


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def tela(self, acao="abrir", dados=None, campos=None):
        """A tela como a página do celular a receberia: depois da conferência do motor (limite de blocos, ações e nomes de campo)."""
        bruta = celular_lgpd.abrir() if acao == "abrir" else celular_lgpd.agir(acao, dados or {}, campos or {})
        tela = celular.validar(bruta)
        self.assertEqual(tela["titulo"], bruta["titulo"])
        self.assertEqual(len(tela["blocos"]), len(bruta["blocos"]))
        for antes, depois in zip(bruta["blocos"], tela["blocos"]):
            for chave in ("texto", "rotulo"):  # A conferência não cortou nenhum texto
                self.assertEqual(antes.get(chave), depois.get(chave))
            if antes["t"] == "opcoes":
                self.assertEqual([(i["rotulo"], i.get("detalhe", "")) for i in antes["itens"]], [(i["rotulo"], i.get("detalhe", "")) for i in depois["itens"]])
        self.assertIn(lg.AVISO, self.textos(tela), (acao, dados))  # O aviso de material de estudo vai em toda tela
        return tela

    def itens(self, tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))

    def botoes(self, tela):
        return [(b["rotulo"], b["acao"], b["dados"]) for b in tela["blocos"] if b["t"] == "botao"]

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(lg.PREFIXO)}

    def escolher(self, tela, certa=True):
        """Toca na opção certa (ou numa errada) da tela do caso, como a página faz: manda a ação dela com os dados dela."""
        item = next(i for i in self.itens(tela) if (i["dados"]["o"] == lg.MELHOR) == certa)
        return self.tela(item["acao"], item["dados"])

    def test_identidade_e_resumo_da_funcao(self):
        self.assertEqual(celular_lgpd.ID, "lgpd_saude")
        self.assertEqual(celular_lgpd.TITULO, "🔐 LGPD e dados de saúde para TI")
        self.assertGreaterEqual(len(celular_lgpd.RESUMO), 25)
        self.assertTrue(celular_lgpd.RESUMO.endswith("."))
        self.assertEqual(celular_lgpd.abrir()["titulo"], celular_lgpd.TITULO)
        self.assertTrue(all(hasattr(celular_lgpd, x) for x in ("ID", "TITULO", "RESUMO", "abrir", "agir")))

    def test_o_menu_tem_o_aviso_os_limites_e_as_tres_partes_com_o_progresso(self):
        tela = self.tela()
        self.assertEqual(tela["blocos"][0]["texto"], lg.AVISO)  # O aviso é a primeira coisa que se lê
        for esperado in (lg.INTRO, lg.LIMITES):
            self.assertIn(esperado, self.textos(tela))
        itens = self.itens(tela)
        self.assertEqual([i["acao"] for i in itens], ["nocoes", "casos", "lista"])
        self.assertIn("20 cartões", itens[0]["rotulo"])
        self.assertEqual(itens[1]["detalhe"], "0 de 24 feitos · 0 com nota 100")
        self.assertEqual(itens[2]["detalhe"], "0% pronto")
        lg.registrar(CASO_DE_4, lg.MELHOR)
        lg.marcar("inventario")
        itens = self.itens(self.tela())
        self.assertEqual((itens[1]["detalhe"], itens[2]["detalhe"]), ("1 de 24 feitos · 1 com nota 100", "4% pronto"))

    def test_as_nocoes_chegam_pelos_4_grupos_e_cada_cartao_tem_exemplo_o_que_a_ti_faz_e_referencia(self):
        grupos = self.itens(self.tela("nocoes"))
        self.assertEqual([i["rotulo"] for i in grupos], list(lg.GRUPOS_NOCOES))
        self.assertEqual({i["acao"] for i in grupos}, {"grupo"})
        vistos = []
        for item in grupos:
            lista = self.tela(item["acao"], item["dados"])
            cartoes = self.itens(lista)
            self.assertEqual([c["rotulo"] for c in cartoes], [n.termo for n in lg.nocoes_do_grupo(lg.GRUPOS_NOCOES[item["dados"]["g"]])])
            for cartao in cartoes:
                n = lg.nocao(cartao["dados"]["n"])
                tela = self.tela(cartao["acao"], cartao["dados"])
                texto = self.textos(tela)
                for esperado in (n.termo, n.explicacao, lg.ROTULO_EXEMPLO, n.exemplo, lg.ROTULO_TI, n.ti_faz):
                    self.assertIn(esperado, texto, n.id)
                if n.referencia:
                    self.assertIn(lg.texto_da_referencia(n), texto, n.id)
                else:
                    self.assertNotIn("Referência", texto, n.id)  # Cartão sem artigo certo não inventa um
                self.assertEqual(self.botoes(tela)[0][1:], ("grupo", {"g": lg.GRUPOS_NOCOES.index(n.grupo)}))  # O botão de baixo volta para o grupo certo
                vistos.append(n.id)
        self.assertEqual(sorted(vistos), sorted(n.id for n in lg.NOCOES))

    def test_a_lista_de_casos_tem_os_24_por_nivel_com_a_melhor_nota(self):
        tela = self.tela("casos")
        itens = self.itens(tela)
        self.assertEqual([i["rotulo"] for i in itens], [c.titulo for nivel in lg.NIVEIS for c in lg.casos_do_nivel(nivel)])
        self.assertEqual({i["detalhe"] for i in itens}, {"ainda não feito"})
        self.assertEqual({i["acao"] for i in itens}, {"iniciar"})
        secoes = [b["texto"] for b in tela["blocos"] if b["t"] == "secao"]
        self.assertEqual(secoes, list(lg.NIVEIS.values()))
        lg.registrar(CASO_DE_4, lg.MELHOR)
        lg.registrar(CASO_DE_3, 1)
        detalhes = {i["dados"]["c"]: i["detalhe"] for i in self.itens(self.tela("casos"))}
        self.assertEqual((detalhes[CASO_DE_4], detalhes[CASO_DE_3], detalhes[OUTRO_CASO]), ("⭐ melhor nota: 100", "melhor nota: 0", "ainda não feito"))

    def test_o_caso_mostra_contexto_e_as_opcoes_embaralhadas_com_a_melhor_em_lugares_variados(self):
        for caso_id in (CASO_DE_4, CASO_DE_3):
            c = lg.caso(caso_id)
            tela = self.tela("iniciar", {"c": caso_id})
            self.assertEqual(tela["titulo"], c.titulo)
            self.assertIn(c.contexto, self.textos(tela))
            self.assertIn(lg.NIVEIS[c.nivel], self.textos(tela))
            itens = self.itens(tela)
            self.assertEqual(sorted(i["dados"]["o"] for i in itens), list(range(len(c.opcoes))))  # Cada opção uma vez
            for i in itens:
                self.assertEqual((i["acao"], i["dados"]["c"], i["rotulo"]), ("escolher", caso_id, c.opcoes[i["dados"]["o"]][0]))
            self.assertEqual(self.botoes(tela), [("← Casos", "casos", {})])
            ordens, lugares = set(), set()
            for _ in range(40):
                o = [i["dados"]["o"] for i in self.itens(self.tela("iniciar", {"c": caso_id}))]
                ordens.add(tuple(o))
                lugares.add(o.index(lg.MELHOR))
            self.assertGreater(len(ordens), 1)  # Cada vez que começa, a ordem é outra
            self.assertGreater(len(lugares), 1, caso_id)

    def test_acertar_mostra_o_porque_a_pratica_a_nota_e_os_botoes_de_continuar(self):
        c = lg.caso(CASO_DE_4)
        tela = self.escolher(self.tela("iniciar", {"c": CASO_DE_4}), certa=True)
        aviso = next(b for b in tela["blocos"] if b["t"] == "aviso")
        self.assertEqual((aviso["texto"], aviso["ok"]), (f"✅ {lg.ACERTOU}", True))
        texto = self.textos(tela)
        for esperado in (c.opcoes[lg.MELHOR][0], c.opcoes[lg.MELHOR][1], "O que fazer na prática", lg.pratica_em_texto(CASO_DE_4), "Nota deste caso: 100 de 100",
                         "Primeira vez neste caso: a nota ficou guardada."):
            self.assertIn(esperado, texto)
        self.assertNotIn("A melhor opção era", texto)
        itens = self.itens(tela)
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"]) for i in itens],
                         [("🔁 Tentar de novo", "iniciar", {"c": CASO_DE_4}), ("➡ Próximo caso", "iniciar", {"c": lg.proximo(CASO_DE_4)})])
        self.assertEqual(self.botoes(tela), [("← Casos", "casos", {})])
        self.assertEqual(self.meta(), {f"lgpd_saude:{CASO_DE_4}": "100"})

    def test_errar_mostra_o_porque_da_escolhida_e_qual_era_a_melhor(self):
        c = lg.caso(CASO_DE_3)
        inicio = self.tela("iniciar", {"c": CASO_DE_3})
        errada = next(i for i in self.itens(inicio) if i["dados"]["o"] != lg.MELHOR)
        tela = self.tela(errada["acao"], errada["dados"])
        aviso = next(b for b in tela["blocos"] if b["t"] == "aviso")
        self.assertEqual((aviso["texto"], aviso["ok"]), (f"❌ {lg.ERROU}", False))
        texto = self.textos(tela)
        escolhida = errada["dados"]["o"]
        for esperado in (f"Você escolheu: {c.opcoes[escolhida][0]}", c.opcoes[escolhida][1], "A melhor opção era", c.opcoes[lg.MELHOR][0], c.opcoes[lg.MELHOR][1],
                         lg.pratica_em_texto(CASO_DE_3), "Nota deste caso: 0 de 100"):
            self.assertIn(esperado, texto)
        self.assertEqual(self.meta(), {f"lgpd_saude:{CASO_DE_3}": "0"})
        # Acertar depois sobe a nota, e errar de novo não a derruba
        self.assertIn("🏆 Nova melhor nota! (antes: 0)", self.textos(self.escolher(self.tela("iniciar", {"c": CASO_DE_3}), certa=True)))
        self.assertIn("Sua melhor nota neste caso: 100.", self.textos(self.escolher(self.tela("iniciar", {"c": CASO_DE_3}), certa=False)))
        self.assertEqual(self.meta(), {f"lgpd_saude:{CASO_DE_3}": "100"})

    def test_o_fluxo_inteiro_de_todos_os_casos_guarda_as_notas_e_a_lista_mostra_as_estrelas(self):
        for c in lg.CASOS:
            tela = self.escolher(self.tela("iniciar", {"c": c.id}), certa=True)
            seguinte = next(i for i in self.itens(tela) if i["rotulo"] == "➡ Próximo caso")
            self.assertEqual(seguinte["dados"], {"c": lg.proximo(c.id)})
        self.assertEqual(lg.progresso(), {"total": 24, "feitos": 24, "certos": 24})
        self.assertEqual({i["detalhe"] for i in self.itens(self.tela("casos"))}, {"⭐ melhor nota: 100"})
        self.assertEqual(self.itens(self.tela())[1]["detalhe"], "24 de 24 feitos · 24 com nota 100")

    def test_as_notas_do_celular_e_as_do_pc_sao_as_mesmas(self):
        self.escolher(self.tela("iniciar", {"c": CASO_DE_4}), certa=False)
        self.assertEqual(lg.notas_guardadas(), {CASO_DE_4: 0})
        lg.registrar(CASO_DE_3, lg.MELHOR)  # O que o PC guardou aparece na lista do celular
        detalhes = {i["dados"]["c"]: i["detalhe"] for i in self.itens(self.tela("casos"))}
        self.assertEqual((detalhes[CASO_DE_4], detalhes[CASO_DE_3]), ("melhor nota: 0", "⭐ melhor nota: 100"))

    def test_a_lista_de_verificacao_tem_6_grupos_24_caixinhas_e_o_botao_de_copiar_o_plano(self):
        tela = self.tela("lista")
        self.assertFalse(tela["manter"])
        self.assertEqual([b["texto"] for b in tela["blocos"] if b["t"] == "secao"], list(lg.GRUPOS_LISTA))
        marcas = [b for b in tela["blocos"] if b["t"] == "marca"]
        self.assertEqual([(m["rotulo"], m["dados"]) for m in marcas], [(i.titulo, {"id": i.id}) for i in lg.ITENS])
        self.assertEqual({m["acao"] for m in marcas}, {"marcar"})
        self.assertFalse(any(m["marcado"] for m in marcas))
        self.assertEqual([i["dados"]["id"] for i in self.itens(tela)], [i.id for i in lg.ITENS])
        self.assertEqual({i["acao"] for i in self.itens(tela)}, {"info"})
        copiar = [b for b in tela["blocos"] if b["t"] == "copiar"]
        self.assertEqual([(b["rotulo"], b["texto"]) for b in copiar], [("📋 Copiar meu plano de melhoria", lg.plano_de_melhoria())])
        self.assertIn("0% pronto: 0 de 24 itens marcados.", self.textos(tela))
        self.assertIn(lg.INTRO_LISTA, self.textos(tela))
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_marcar_guarda_a_caixinha_e_desenha_a_lista_de_novo_na_mesma_altura(self):
        marca = next(b for b in self.tela("lista")["blocos"] if b["t"] == "marca")
        nova = self.tela(marca["acao"], {**marca["dados"], "marcada": True})
        self.assertTrue(nova["manter"])
        self.assertEqual(lg.marcados(), {marca["dados"]["id"]})
        self.assertEqual([m["marcado"] for m in nova["blocos"] if m["t"] == "marca"], [True] + [False] * 23)
        self.assertIn("4% pronto: 1 de 24 itens marcados.", self.textos(nova))
        self.assertEqual(next(b for b in nova["blocos"] if b["t"] == "copiar")["texto"], lg.plano_de_melhoria())
        self.assertNotIn(lg.ITENS[0].como_comecar, next(b for b in nova["blocos"] if b["t"] == "copiar")["texto"])  # O que está marcado sai do plano
        desmarcada = self.tela("marcar", {**marca["dados"], "marcada": False})
        self.assertEqual((lg.marcados(), any(m["marcado"] for m in desmarcada["blocos"] if m["t"] == "marca")), (set(), False))
        self.assertEqual(self.meta(), {f"lgpd_saude:marca:{lg.ITENS[0].id}": "0"})

    def test_o_detalhe_do_item_mostra_o_porque_e_o_como_comecar_e_volta_para_a_lista(self):
        for i in lg.ITENS:
            tela = self.tela("info", {"id": i.id})
            texto = self.textos(tela)
            for esperado in (i.titulo, i.grupo, i.por_que, i.como_comecar):
                self.assertIn(esperado, texto, i.id)
            self.assertEqual(self.botoes(tela), [("← Minha lista", "lista", {})])

    def test_toda_tela_cabe_no_limite_de_blocos_e_os_botoes_levam_so_o_estado_minimo(self):
        telas = [self.tela(), self.tela("nocoes"), self.tela("casos"), self.tela("lista")]
        telas += [self.tela("grupo", {"g": g}) for g in range(4)]
        telas += [self.tela("nocao", {"n": n.id}) for n in lg.NOCOES]
        telas += [self.tela("info", {"id": i.id}) for i in lg.ITENS]
        for c in lg.CASOS:
            inicio = self.tela("iniciar", {"c": c.id})
            telas += [inicio, self.escolher(inicio, certa=False)]
        for tela in telas:
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
            for item in self.itens(tela):
                self.assertLessEqual(len(str(item["dados"])), 200)
                self.assertLessEqual(len(item["rotulo"]), 120)
            for _, _, dados in self.botoes(tela):
                self.assertLessEqual(len(str(dados)), 200)

    def test_dados_que_nao_servem_dao_erro_e_nao_gravam_nada(self):
        base = {"c": CASO_DE_3, "o": 1}
        self.assertTrue(celular_lgpd.agir("escolher", base, {}))  # O ponto de partida é válido
        lg_notas_antes = self.meta()
        sem_caso = [{**base, "c": "nada"}, {**base, "c": None}, {**base, "c": ["x"]}, {**base, "c": 5}, {"o": 0}]
        for acao in ("escolher", "iniciar"):
            for dados in sem_caso:
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    celular_lgpd.agir(acao, dados, {})
        for o in (-1, 3, 9, True, False, "0", None, 1.5, [0]):  # O caso de 3 opções vai de 0 a 2
            with self.assertRaises(ValueError, msg=o):
                celular_lgpd.agir("escolher", {**base, "o": o}, {})
        for g in (-1, 4, True, "0", None, 1.5):
            with self.assertRaises(ValueError, msg=g):
                celular_lgpd.agir("grupo", {"g": g}, {})
        for n in ("nada", None, ["x"], 5, ""):
            with self.assertRaises(ValueError, msg=n):
                celular_lgpd.agir("nocao", {"n": n}, {})
            with self.assertRaises(ValueError, msg=n):
                celular_lgpd.agir("info", {"id": n}, {})
        self.assertEqual(self.meta(), lg_notas_antes)

    def test_so_um_verdadeiro_ou_falso_de_verdade_marca_a_caixinha(self):
        for marcada in (1, 0, "true", "1", "", None, [], [True], 1.0):
            with self.assertRaises(ValueError, msg=marcada):
                celular_lgpd.agir("marcar", {"id": "inventario", "marcada": marcada}, {})
        with self.assertRaises(ValueError):
            celular_lgpd.agir("marcar", {"id": "inventario"}, {})
        for item in ("nada", None, ["x"], 5, ""):
            with self.assertRaises(ValueError, msg=item):
                celular_lgpd.agir("marcar", {"id": item, "marcada": True}, {})
        self.assertEqual((self.meta(), lg.marcados()), ({}, set()))
        celular_lgpd.agir("marcar", {"id": "inventario", "marcada": True}, {})
        self.assertEqual(lg.marcados(), {"inventario"})

    def test_acao_desconhecida_ou_abrir_volta_para_o_menu_e_o_que_vem_nos_campos_nao_importa(self):
        menu = self.tela()
        for acao in ("abrir", "qualquer", "iniciar_tudo", ""):
            self.assertEqual(self.tela(acao, {"c": CASO_DE_4}, {"busca": "x"}), menu)
        self.assertEqual(self.tela("iniciar", {"c": CASO_DE_4}, {"busca": "x"})["titulo"], lg.caso(CASO_DE_4).titulo)


if __name__ == "__main__":
    unittest.main()
