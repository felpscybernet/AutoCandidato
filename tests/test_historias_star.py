"""Minhas histórias para entrevista (método STAR): as 10 competências e as 40 perguntas, as histórias no banco (limites, trava, JSON quebrado), a revisão sem IA (cada regra com um
caso que passa e um que não passa), o roteiro de 2 minutos, o ensaio e a cobertura, a janela escondida e a função no celular. Tudo local: pasta temporária, só histórias inventadas,
sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import json
import os
import random
import re
import sqlite3
import threading
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_historias_star as cel
import modules.celular_menu as celular_menu
import modules.celular_telas as celular
import modules.historias_star as hs
import modules.historias_star_gui as gui
import modules.pitch_ti as pitch

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
MEUS_MODULOS = ("historias_star", "historias_star_gui", "celular_historias_star")
COMPETENCIAS = ("problema", "pressao", "cliente", "erro", "equipe", "aprender", "iniciativa", "prioridades", "seguranca", "explicar")
# Os nomes que a tela diz que já existem no app: cada um tem de ser o título de uma função de verdade
FUNCOES_QUE_JA_EXISTEM = ("celular_pitch", "celular_explique", "celular_perguntas_recrutador", "celular_entrevista")
PASSIVA = ("Foi feita a troca do disco de maneira planejada e o serviço foi reiniciado depois do expediente por precaução.")  # 19 palavras, nenhuma marca de primeira pessoa
# Os padrões que nenhum arquivo meu pode ter: e-mail, número de 9 dígitos ou mais, versão do app (x.y.z), telefone com hífen e endereço de internet
PROIBIDOS = (r"\w\x40\w", r"\d{9,}", r"\d+\.\d+\.\d+", r"\d{4,5}-\d{4}", r"https?://", r"www\.")


def fonte(nome):
    with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
        return arquivo.read()


def campos(titulo="Servidor lento de manhã", competencia="problema", **partes):
    """Os campos de uma história inventada (a do exemplo do app), prontos para hs.salvar; `partes` troca o que o teste quiser."""
    return {"titulo": titulo, "competencia": competencia, **{c: hs.EXEMPLO[c] for c in hs.CAMPOS}, **partes}


def com_palavras(n):
    """Os campos de uma história cujo roteiro tem exatamente `n` palavras (n de 55 para cima): palavras repetidas, só para a conta."""
    ligacoes = sum(len(frase.split()) for frase in hs.LIGACOES.values())
    sobra = n - ligacoes - sum(p.minimo for p in hs.PARTES)
    dados = campos(**{p.chave: " ".join(["palavra"] * (p.minimo + (sobra if p.chave == "acao" else 0))) for p in hs.PARTES})
    assert hs.palavras_do_roteiro(dados) == n
    return dados


def chaves_do_banco():
    with cand_db._conexao() as con:
        return {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta")}


def tabelas_do_banco():
    with cand_db._conexao() as con:
        return [linha["name"] for linha in con.execute("SELECT name FROM sqlite_master ORDER BY name")]


def todos_os_textos():
    """Todo texto fixo que o app mostra nesta função (menos o das telas montadas na hora)."""
    textos = [hs.TITULO, hs.AVISO, hs.COMO_FUNCIONA, hs.JA_EXISTE, hs.LIMITES, hs.SEM_COMPETENCIA, cel.RESUMO, *hs.LIGACOES.values(), *[x for regra in hs.REGRAS for x in regra]]
    for p in hs.PARTES:
        textos += [p.nome, p.dica]
    for c in hs.COMPETENCIAS:
        textos += [c.nome, c.quer, *c.perguntas]
    textos += [hs.EXEMPLO[k] for k in ("titulo", *hs.CAMPOS)]
    return textos


class SemBanco(unittest.TestCase):
    """Base dos testes que não podem tocar no banco do app: se algum tocar, falha na hora (e nenhum arquivo de banco nasce na pasta dos testes)."""
    def setUp(self):
        patch = mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app"))
        self.addCleanup(patch.stop)
        patch.start()


class TestConteudo(SemBanco):
    def test_dez_competencias_cada_uma_com_uma_frase_do_que_o_entrevistador_quer_e_quatro_perguntas(self):
        self.assertEqual([c.id for c in hs.COMPETENCIAS], list(COMPETENCIAS))
        self.assertEqual(len({c.nome for c in hs.COMPETENCIAS}), 10)
        for c in hs.COMPETENCIAS:
            self.assertEqual(len(c.perguntas), 4, c.id)
            self.assertTrue(c.quer.endswith(".") and c.quer.count(".") == 1 and len(c.quer) >= 40, c.id)  # Uma frase só
            self.assertIs(hs.competencia(c.id), c)

    def test_quarenta_perguntas_diferentes_e_cada_numero_leva_a_competencia_certa(self):
        self.assertEqual(len(hs.PERGUNTAS), 40)
        self.assertEqual(len({texto for _, texto in hs.PERGUNTAS}), 40)
        for numero, (comp_id, texto) in enumerate(hs.PERGUNTAS):
            comp, devolvida = hs.pergunta(numero)
            self.assertEqual((comp.id, devolvida), (comp_id, texto))
            self.assertIn(texto, comp.perguntas)
            self.assertTrue(texto.endswith(("?", ".")), texto)

    def test_pergunta_e_competencia_invalidas_dao_erro(self):
        for ruim in (-1, 40, 10 ** 6, True, False, "1", None, 1.0, [0]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                hs.pergunta(ruim)
        for ruim in ("xyz", "", None, 3, ["erro"], {"erro": 1}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                hs.competencia(ruim)

    def test_o_aviso_fixo_e_os_textos_dizem_o_que_a_funcao_faz_e_o_que_nao_faz(self):
        self.assertEqual(hs.AVISO, "Escreva só o que de fato aconteceu com você. Não ponha nomes de colegas, pacientes ou clientes. Fica só neste app; só sai se você copiar.")
        self.assertIn("sem IA", hs.LIMITES)
        self.assertIn("pode errar", hs.LIMITES)
        self.assertIn("impede de salvar", hs.LIMITES)
        for chave in ("Situação", "Tarefa", "Ação", "Resultado", "30", "10"):
            self.assertIn(chave, hs.COMO_FUNCIONA)

    def test_as_quatro_funcoes_que_a_tela_diz_que_ja_existem_existem_com_esse_nome(self):
        for modulo in FUNCOES_QUE_JA_EXISTEM:
            nome = re.search(r'^TITULO = "\S+ (.+)"', fonte(modulo), re.M).group(1)
            self.assertIn(nome, hs.JA_EXISTE, modulo)

    def test_o_exemplo_e_inventado_nao_se_confunde_com_historia_guardada_e_passa_nas_5_regras(self):
        ex = hs.EXEMPLO
        self.assertEqual(ex["id"], 0)  # Nenhuma história guardada tem número 0
        self.assertIn("fictícia", ex["situacao"])
        self.assertTrue(hs.completa(ex))
        self.assertLessEqual(len(ex["titulo"]), hs.MAX_TITULO)
        self.assertTrue(all(len(ex[c]) <= hs.MAX_PARTE for c in hs.CAMPOS))
        self.assertEqual([d.estado for d in hs.revisar(ex)], ["ok"] * 5)
        self.assertEqual(hs.competencia(ex["competencia"]).id, "problema")

    def test_nenhum_texto_fixo_tem_email_telefone_numero_longo_versao_ou_endereco(self):
        for texto in todos_os_textos():
            for padrao in PROIBIDOS:
                self.assertIsNone(re.search(padrao, texto), (padrao, texto[:60]))

    def test_partes_e_ligacoes_cobrem_exatamente_as_quatro_letras_do_star(self):
        self.assertEqual(hs.CAMPOS, ("situacao", "tarefa", "acao", "resultado"))
        self.assertEqual(set(hs.LIGACOES), set(hs.CAMPOS))
        self.assertEqual([p.nome[0] for p in hs.PARTES], ["S", "T", "A", "R"])
        self.assertEqual((hs.MAX_HISTORIAS, hs.MAX_TITULO, hs.MAX_PARTE), (30, 80, 700))


class TestArmazenamento(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_sem_nada_guardado_a_lista_e_vazia_e_ler_nao_cria_a_chave(self):
        self.assertEqual(hs.listar(), [])
        self.assertIsNone(hs.obter(1))
        self.assertEqual(hs.cobertura()[0], [])
        self.assertNotIn(hs.CHAVE, chaves_do_banco())

    def test_criar_listar_obter_editar_e_excluir(self):
        h = hs.salvar(campos())
        self.assertEqual((h["id"], h["ensaios"]), (1, 0))
        self.assertRegex(h["alterada_em"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        self.assertEqual(hs.listar(), [h])
        self.assertEqual(hs.obter(1), h)
        self.assertEqual({k: h[k] for k in ("titulo", "competencia", *hs.CAMPOS)}, campos())
        hs.contar_ensaio(1)
        editado = hs.salvar(campos(titulo="Outro título", resultado="Voltou ao normal em 2 s."), 1)
        self.assertEqual((editado["id"], editado["ensaios"], editado["titulo"], editado["resultado"]), (1, 1, "Outro título", "Voltou ao normal em 2 s."))
        self.assertEqual(len(hs.listar()), 1)
        self.assertTrue(hs.excluir(1))
        self.assertEqual(hs.listar(), [])
        self.assertFalse(hs.excluir(1))

    def test_o_numero_de_uma_historia_excluida_nunca_volta(self):
        a, b = hs.salvar(campos("A")), hs.salvar(campos("B"))
        hs.excluir(b["id"])
        c = hs.salvar(campos("C"))
        self.assertEqual((a["id"], b["id"], c["id"]), (1, 2, 3))

    def test_o_que_o_usuario_nao_manda_ou_nao_pode_mudar_e_ignorado_ao_salvar(self):
        h = hs.salvar(campos())
        hs.contar_ensaio(h["id"])
        depois = hs.salvar({**campos("Editada"), "id": 99, "ensaios": 0, "alterada_em": "ontem", "outra": "x"}, h["id"])
        self.assertEqual((depois["id"], depois["ensaios"]), (1, 1))
        self.assertRegex(depois["alterada_em"], r"^\d{4}-")
        self.assertNotIn("outra", depois)

    def test_no_maximo_30_historias_a_31a_e_recusada_com_mensagem_e_editar_continua_valendo(self):
        for i in range(30):
            hs.salvar(campos(f"História {i}"))
        antes = hs.listar()
        with self.assertRaises(hs.ErroHistoria) as erro:
            hs.salvar(campos("A trigésima primeira"))
        self.assertIn("30", str(erro.exception))
        self.assertIn("Exclua", str(erro.exception))
        self.assertEqual(hs.listar(), antes)
        self.assertEqual(hs.salvar(campos("Editada"), 5)["titulo"], "Editada")
        hs.excluir(1)
        hs.salvar(campos("Agora cabe"))
        self.assertEqual(len(hs.listar()), 30)

    def test_titulo_ate_80_e_cada_parte_ate_700_letras_e_acima_disso_recusa_sem_cortar_em_silencio(self):
        no_limite = campos("t" * 80, **{c: "a" * 700 for c in hs.CAMPOS})
        h = hs.salvar(no_limite)
        self.assertEqual((len(h["titulo"]), [len(h[c]) for c in hs.CAMPOS]), (80, [700] * 4))  # Guardou inteiro
        self.assertEqual(hs.obter(h["id"])["situacao"], "a" * 700)
        for campo, valor, esperado in (("titulo", "t" * 81, "81 letras"), ("situacao", "a" * 701, "701 letras"), ("tarefa", "a" * 701, "701 letras"),
                                       ("acao", "a" * 705, "tire 5"), ("resultado", "a" * 701, "tire 1")):
            for id_ in (None, h["id"]):  # Ao criar e ao editar
                with self.assertRaises(hs.ErroHistoria, msg=campo) as erro:
                    hs.salvar({**no_limite, campo: valor}, id_)
                self.assertIn(esperado, str(erro.exception))
        self.assertEqual(hs.listar(), [h])  # Nada foi gravado nem mudou

    def test_as_letras_sao_contadas_como_o_app_guarda(self):
        self.assertEqual(hs.tamanho("  a  \r\n b "), len("a  \n b"))  # Quebra do Windows conta uma só; espaços nas pontas não contam
        self.assertEqual(hs.tamanho("  a   b  ", uma_linha=True), 3)
        h = hs.salvar(campos(situacao="a" * 349 + "\r\n" + "a" * 350, titulo="  um   título  "))
        self.assertEqual(len(h["situacao"]), 700)
        self.assertEqual(h["titulo"], "um título")

    def test_titulo_competencia_e_partes_invalidos_sao_recusados_sem_gravar_nada(self):
        base = campos()
        casos = [({**base, "titulo": ""}, "título"), ({**base, "titulo": "   \n "}, "título"), ({**base, "titulo": None}, "título"), ({**base, "titulo": 7}, "título"),
                 ({**base, "competencia": "xyz"}, "competências"), ({**base, "competencia": None}, "competências"), ({**base, "competencia": ""}, "competências"),
                 ({**base, "competencia": 3}, "competências"), ({**base, "situacao": 5}, "não é um texto"), ({**base, "resultado": ["x"]}, "não é um texto")]
        for dados, trecho in casos:
            with self.assertRaises(hs.ErroHistoria, msg=dados) as erro:
                hs.salvar(dados)
            self.assertIn(trecho, str(erro.exception))
        for ruim in (None, "texto", 5, ["a"]):
            with self.assertRaises(ValueError):
                hs.salvar(ruim)
        with self.assertRaises(hs.ErroHistoria):
            hs.salvar(campos(), 99)  # Editar uma que não existe
        self.assertEqual(hs.listar(), [])
        self.assertNotIn(hs.CHAVE, chaves_do_banco())

    def test_rascunho_so_com_titulo_e_competencia_guarda_mas_nao_conta_na_cobertura(self):
        h = hs.salvar({"titulo": "Só o começo", "competencia": "erro"})
        self.assertEqual([h[c] for c in hs.CAMPOS], ["", "", "", ""])
        self.assertFalse(hs.completa(h))
        self.assertEqual(hs.cobertura()[0], [])
        self.assertEqual(hs.historias_da_competencia("erro"), [])
        hs.salvar(campos("Completa", "erro"))
        self.assertEqual([c.id for c in hs.cobertura()[0]], ["erro"])
        self.assertEqual([x["titulo"] for x in hs.historias_da_competencia("erro")], ["Completa"])

    def test_nada_da_revisao_impede_de_salvar(self):
        ruim = campos(situacao="O Tobias pediu ajuda.", tarefa="Resolver.", acao="Foi feito.", resultado="Nada de mais.")
        h = hs.salvar(ruim)
        self.assertEqual(hs.resumo_da_revisao(hs.revisar(h)), "0 de 5 conferências sem aviso.")
        self.assertEqual(hs.obter(h["id"])["acao"], "Foi feito.")

    def test_json_quebrado_ou_de_outro_formato_vira_lista_vazia_e_a_proxima_gravacao_conserta(self):
        for lixo in ("", "{nao e json", "[1, 2]", "null", "123", '"texto"', '{"historias": "x"}', '{"historias": {"1": 2}}', "{}", "\ufffd\ufffd"):
            cand_db.meta_salvar(hs.CHAVE, lixo)
            self.assertEqual(hs.listar(), [], lixo)
            self.assertIsNone(hs.obter(1))
            self.assertEqual(hs.cobertura()[0], [])
        h = hs.salvar(campos())
        self.assertEqual(h["id"], 1)
        self.assertEqual([x["id"] for x in hs.listar()], [1])
        json.loads(chaves_do_banco()[hs.CHAVE])  # Voltou a ser um JSON de verdade

    def test_historias_ruins_no_banco_sao_cortadas_ou_descartadas_sem_travar(self):
        bom = {"id": 1, "titulo": "Boa", "competencia": "erro", "ensaios": 3, "alterada_em": "2026-01-01 10:00:00", "situacao": "s", "tarefa": "t", "acao": "a", "resultado": "r"}
        enorme = {**bom, "id": 2, "titulo": "T" * 500, "situacao": "s" * 5000, "ensaios": -4, "alterada_em": "x" * 100, "acao": 77}
        lixos = [None, "texto", 5, [1], {**bom, "id": 0}, {**bom, "id": -1}, {**bom, "id": True}, {**bom, "id": "7"}, {**bom, "id": 3, "competencia": "xyz"},
                 {**bom, "id": 4, "competencia": None}, {"competencia": "erro"}, {**bom, "titulo": "Repetida"}]  # A última repete o número 1
        cand_db.meta_salvar(hs.CHAVE, json.dumps({"proximo": 1, "historias": [bom, enorme, *lixos]}))
        lidas = hs.listar()
        self.assertEqual([h["id"] for h in lidas], [1, 2])
        self.assertEqual(lidas[0], bom)
        cortada = lidas[1]
        self.assertEqual((len(cortada["titulo"]), len(cortada["situacao"]), cortada["ensaios"], len(cortada["alterada_em"]), cortada["acao"]), (80, 700, 0, 20, ""))
        self.assertEqual(hs.salvar(campos())["id"], 3)  # O "proximo" do banco estava errado: o número novo nunca repete um que existe

    def test_mais_de_30_no_banco_sao_lidas_so_30_e_o_proximo_numero_do_banco_vale_se_for_maior(self):
        lista = [{"id": i, "titulo": f"H{i}", "competencia": "erro", "ensaios": 0, "alterada_em": "", **{c: "x" for c in hs.CAMPOS}} for i in range(1, 41)]
        cand_db.meta_salvar(hs.CHAVE, json.dumps({"proximo": 500, "historias": lista}))
        self.assertEqual([h["id"] for h in hs.listar()], list(range(1, 31)))
        hs.excluir(1)
        self.assertEqual(hs.salvar(campos())["id"], 500)

    def test_so_a_chave_esperada_entra_no_banco_e_o_json_guarda_so_o_que_deveria(self):
        chaves, tabelas = chaves_do_banco(), tabelas_do_banco()
        h = hs.salvar(campos())
        hs.contar_ensaio(h["id"])
        hs.salvar(campos("Outra", "erro"))
        hs.excluir(2)
        hs.salvar(campos("Mais uma", "equipe"))
        depois = chaves_do_banco()
        self.assertEqual(set(depois) - set(chaves), {hs.CHAVE})
        self.assertEqual({k: v for k, v in depois.items() if k != hs.CHAVE}, chaves)  # Nenhuma outra mudou
        self.assertEqual(tabelas_do_banco(), tabelas)
        dados = json.loads(depois[hs.CHAVE])
        self.assertEqual(set(dados), {"proximo", "historias"})
        self.assertTrue(all(set(x) == {"id", "titulo", "competencia", "ensaios", "alterada_em", *hs.CAMPOS} for x in dados["historias"]))

    def test_contar_ensaio_soma_devolve_o_total_e_para_no_teto(self):
        h = hs.salvar(campos())
        self.assertEqual([hs.contar_ensaio(h["id"]) for _ in range(3)], [1, 2, 3])
        self.assertEqual(hs.obter(h["id"])["ensaios"], 3)
        self.assertIsNone(hs.contar_ensaio(99))
        cand_db.meta_salvar(hs.CHAVE, json.dumps({"proximo": 2, "historias": [{**hs.obter(1), "ensaios": hs.MAX_ENSAIOS}]}))
        self.assertEqual(hs.contar_ensaio(1), hs.MAX_ENSAIOS)

    def test_ler_mudar_e_gravar_acontecem_sempre_dentro_da_trava(self):
        """O celular e a janela mexem na mesma lista: nenhuma leitura nem gravação de quem muda a lista pode ficar fora da trava."""
        fora = []

        def vigiar(funcao):
            def vigiada(*args, **kwargs):
                if not hs._trava._is_owned():
                    fora.append(funcao.__name__)
                return funcao(*args, **kwargs)
            return vigiada
        with mock.patch.object(cand_db, "meta_obter", vigiar(cand_db.meta_obter)), mock.patch.object(cand_db, "meta_salvar", vigiar(cand_db.meta_salvar)):
            h = hs.salvar(campos())
            hs.salvar(campos(titulo="Editada"), h["id"])
            hs.contar_ensaio(h["id"])
            hs.contar_ensaio(99)
            hs.excluir(h["id"])
            hs.excluir(99)
        self.assertEqual(fora, [])

    def test_varios_acessos_ao_mesmo_tempo_nao_se_atropelam(self):
        h = hs.salvar(campos())
        erros = []

        def ensaiar():
            try:
                for _ in range(5):
                    hs.contar_ensaio(h["id"])
            except Exception as erro:
                erros.append(erro)

        def criar(n):
            try:
                for i in range(3):
                    hs.salvar(campos(f"Fio {n}, número {i}"))
            except Exception as erro:
                erros.append(erro)
        fios = [threading.Thread(target=ensaiar) for _ in range(6)] + [threading.Thread(target=criar, args=(n,)) for n in range(6)]
        for fio in fios:
            fio.start()
        for fio in fios:
            fio.join(60)  # Só para o teste não ficar preso se a trava travar de verdade
        self.assertEqual([fio for fio in fios if fio.is_alive()], [])
        self.assertEqual(erros, [])
        lidas = hs.listar()
        self.assertEqual((len(lidas), len({x["id"] for x in lidas})), (19, 19))
        self.assertEqual(hs.obter(h["id"])["ensaios"], 30)  # Nenhum ensaio se perdeu

    def test_dois_acessos_seguidos_da_janela_e_do_celular_nao_perdem_o_que_o_outro_fez(self):
        h = hs.salvar(campos("Da janela"))
        copia_da_janela = hs.obter(h["id"])  # A janela abriu a história e guardou esta cópia
        cel.agir("ensaiei", {"h": h["id"], "q": 0}, {})
        cel.agir("salvar", {"h": 0, "c": "erro"}, {"titulo": "Do celular", **{c: hs.EXEMPLO[c] for c in hs.CAMPOS}})
        hs.salvar(campos("Da janela, editada"), copia_da_janela["id"])
        lidas = {x["id"]: x for x in hs.listar()}
        self.assertEqual(sorted(lidas), [1, 2])
        self.assertEqual((lidas[1]["titulo"], lidas[1]["ensaios"], lidas[2]["titulo"]), ("Da janela, editada", 1, "Do celular"))


def historia_com(**partes):
    return {**hs.EXEMPLO, **partes}


class TestRevisao(SemBanco):
    def dica(self, h, chave):
        return next(d for d in hs.revisar(h) if d.chave == chave)

    def test_sao_5_conferencias_na_ordem_que_a_janela_espera_e_as_regras_da_tela_sao_as_mesmas(self):
        dicas = hs.revisar(hs.EXEMPLO)
        self.assertEqual(tuple(d.chave for d in dicas), hs.CHAVES_DA_REVISAO)
        self.assertEqual([d.titulo for d in dicas], [titulo for titulo, _ in hs.REGRAS])
        self.assertEqual({d.estado for d in dicas}, {"ok"})
        self.assertTrue(all(hs.linha_da_dica(d).startswith("✅ ") for d in dicas))
        self.assertEqual(hs.resumo_da_revisao(dicas), "5 de 5 conferências sem aviso.")
        aviso = hs.revisar({})
        self.assertTrue(all(hs.linha_da_dica(d).startswith(("✅ ", "⚠ ")) for d in aviso))
        self.assertEqual(hs.resumo_da_revisao(aviso), "1 de 5 conferências sem aviso.")  # Só a dos nomes passa: não há o que achar numa história vazia

    def test_partes_cada_uma_precisa_do_seu_minimo_de_palavras(self):
        self.assertEqual(self.dica(hs.EXEMPLO, "partes").estado, "ok")
        for p in hs.PARTES:
            exata = " ".join(["palavra"] * p.minimo)
            curta = " ".join(["palavra"] * (p.minimo - 1))
            self.assertEqual(self.dica(historia_com(**{p.chave: exata}), "partes").estado, "ok", p.chave)
            d = self.dica(historia_com(**{p.chave: curta}), "partes")
            self.assertEqual(d.estado, "aviso", p.chave)
            self.assertIn(p.nome, d.mensagem)
        d = self.dica(historia_com(situacao="", tarefa="   "), "partes")
        self.assertIn("Situação (vazia", d.mensagem)
        self.assertIn("Tarefa (vazia", d.mensagem)

    def test_acao_precisa_ser_sua_em_primeira_pessoa(self):
        casos = (("Eu analisei os registros e configurei o serviço. Depois testei tudo.", "ok"),
                 ("Nós analisamos os registros e decidimos trocar o disco. A gente testou depois.", "aviso"),
                 (PASSIVA, "aviso"),
                 ("", "aviso"),
                 ("Eu analisei o problema. Nós decidimos juntos. Eu executei a troca.", "ok"),
                 ("Eu analisei o disco. Nós decidimos trocar.", "ok"))  # Empate (2 a 2): só avisa quando o “nós” passa o “eu”
        for texto, estado in casos:
            self.assertEqual(self.dica(historia_com(acao=texto), "acao").estado, estado, texto)
        so_nos = self.dica(historia_com(acao=casos[1][0]), "acao").mensagem
        self.assertIn("“nós”", so_nos)
        self.assertIn("VOCÊ", so_nos)
        self.assertIn("Não achei verbos na primeira pessoa", self.dica(historia_com(acao=PASSIVA), "acao").mensagem)
        self.assertIn("vazia", self.dica(historia_com(acao=""), "acao").mensagem)
        mais_nos = self.dica(historia_com(acao="Eu vi o erro. Nós decidimos trocar. A gente testou. Nós avisamos todos."), "acao")
        self.assertEqual(mais_nos.estado, "aviso")
        self.assertIn("mais “nós”", mais_nos.mensagem)

    def test_palavras_parecidas_nao_enganam_a_conta_de_eu_e_de_nos(self):
        self.assertEqual(hs.pessoas("Os últimos dias foram ótimos e os próximos serão melhores."), (0, 0))  # -imos que não é verbo
        self.assertEqual(hs.pessoas("Isso nos ajudou muito."), (0, 0))  # “nos” (em os) não é “nós”
        self.assertEqual(hs.pessoas("Liguei o wifi aqui e usei o multi-fator no antivírus."), (2, 0))  # wifi, aqui e multi não são verbos
        self.assertEqual(hs.pessoas("A gente resolveu."), (0, 1))
        self.assertEqual(hs.pessoas("Nosso time e nossas regras."), (0, 2))
        self.assertEqual(hs.pessoas("Fizemos, temos, vamos, somos, fomos."), (0, 5))
        self.assertEqual(hs.pessoas("Eu fiz, eu vi e eu resolvi."), (6, 0))

    def test_resultado_concreto_numero_ou_mudanca_que_da_para_observar(self):
        casos = (("A lentidão acabou: abrir uma planilha passou de 3 minutos para 5 segundos.", "ok", "tem número"),
                 ("Os chamados caíram pela metade.", "ok", "tem número"),
                 ("A lentidão acabou e o problema não voltou mais.", "ok", "diz o que mudou"),
                 ("Nada de mais aconteceu.", "aviso", "Não achei número"),
                 ("", "aviso", "vazio"))
        for texto, estado, trecho in casos:
            d = self.dica(historia_com(resultado=texto), "resultado")
            self.assertEqual(d.estado, estado, texto)
            self.assertIn(trecho, d.mensagem)

    def test_tamanho_do_roteiro_entre_90_e_300_palavras(self):
        for n, estado, trecho in ((89, "aviso", "Curta: 89 palavras"), (90, "ok", "No tamanho"), (300, "ok", "No tamanho"), (301, "aviso", "Longa: 301 palavras")):
            d = self.dica(com_palavras(n), "tamanho")
            self.assertEqual(d.estado, estado, n)
            self.assertIn(trecho, d.mensagem)
        self.assertIn("corte 1 palavra,", self.dica(com_palavras(301), "tamanho").mensagem)
        self.assertIn("2 min", self.dica(com_palavras(260), "tamanho").mensagem)  # A 130 palavras por minuto

    def test_nomes_de_terceiros_aparecem_como_aviso_com_o_nome_e_o_motivo(self):
        casos = (("Pedi ajuda ao Tobias, que cuidava da rede.", "Tobias"), ("A paciente Clotilde ficou nervosa com a demora.", "Clotilde"),
                 ("O Dr. Epaminondas autorizou a troca.", "Epaminondas"), ("Falei com a colega Genoveva sobre o prazo.", "Genoveva"),
                 ("Mandei para o Valdemar conferir.", "Valdemar"))
        for texto, nome in casos:
            d = self.dica(historia_com(situacao=texto), "nomes")
            self.assertEqual(d.estado, "aviso", texto)
            self.assertIn(nome, d.mensagem)
            self.assertIn("LGPD", d.mensagem)
            self.assertNotIn("e-mail, telefone ou CPF", d.mensagem)
        d = self.dica(historia_com(titulo="Chamado do Ariovaldo"), "nomes")  # O título também é olhado
        self.assertEqual(d.estado, "aviso")
        self.assertIn("Ariovaldo", d.mensagem)

    def test_email_telefone_e_cpf_escritos_aparecem_como_aviso(self):
        email = "fulano" + chr(64) + "exemplo.invalido"
        telefone = "(" + "00" + ") " + "0" * 5 + "-" + "0" * 4
        celular_ = "9" + "0" * 4 + "-" + "0" * 4
        cpf = ".".join(["000"] * 3) + "-00"
        for contato in (email, telefone, celular_, cpf):
            d = self.dica(historia_com(situacao=f"O cliente pediu retorno em {contato} depois."), "nomes")
            self.assertEqual(d.estado, "aviso", contato)
            self.assertIn("e-mail, telefone ou CPF", d.mensagem)
            self.assertNotIn("podem ser nomes", d.mensagem)

    def test_programas_marcas_e_texto_comum_nao_sao_apontados_como_nome(self):
        for texto in ("O Windows travou e o Zabbix avisou.", "Usei o Active Directory e a Microsoft respondeu.", "o servidor caiu e a gente resolveu com o chefe.",
                      "Em " + "2023" + "-" + "2024" + " migramos 40 máquinas."):
            self.assertEqual(self.dica(historia_com(situacao=texto), "nomes").estado, "ok", texto)

    def test_revisar_aceita_historia_vazia_ou_estranha_sem_travar(self):
        for h in ({}, None, "texto", 5, {"acao": None, "resultado": 3}, {"titulo": ["a"], "situacao": {"x": 1}}):
            self.assertEqual(len(hs.revisar(h)), 5, repr(h))
            self.assertEqual(hs.roteiro(h).count(hs.PREENCHA), 4)


class TestRoteiro(SemBanco):
    def test_quatro_paragrafos_cada_um_com_a_sua_frase_de_ligacao_e_o_texto_como_esta(self):
        paragrafos = hs.roteiro(hs.EXEMPLO).split("\n\n")
        self.assertEqual(len(paragrafos), 4)
        for paragrafo, parte in zip(paragrafos, hs.PARTES):
            self.assertTrue(paragrafo.startswith(hs.LIGACOES[parte.chave] + " "), parte.chave)
            self.assertIn(hs.EXEMPLO[parte.chave], paragrafo)

    def test_ponto_final_so_quando_falta_e_quebra_de_linha_vira_espaco(self):
        roteiro = hs.roteiro({"situacao": "Servidor lento", "tarefa": "Achar a causa!", "acao": "Olhei\nos registros\r\ne testei,", "resultado": "Voltou ao normal…"})
        self.assertIn("Servidor lento.", roteiro)
        self.assertIn("Achar a causa!", roteiro)
        self.assertNotIn("causa!.", roteiro)
        self.assertIn("Olhei os registros e testei.", roteiro)
        self.assertTrue(roteiro.endswith("Voltou ao normal…"))

    def test_parte_vazia_vira_preencha_e_nao_entra_na_contagem_de_palavras(self):
        h = {**hs.EXEMPLO, "tarefa": "", "resultado": "  "}
        roteiro = hs.roteiro(h)
        self.assertEqual((roteiro.count(hs.PREENCHA), hs.pendencias(h), hs.pendencias(hs.EXEMPLO)), (2, 2, 0))
        self.assertEqual(hs.palavras_do_roteiro(h), pitch.contar_palavras(roteiro.replace(hs.PREENCHA, "")))
        self.assertEqual(hs.palavras_do_roteiro({}), sum(len(frase.split()) for frase in hs.LIGACOES.values()))  # Só as frases de ligação

    def test_tempo_de_fala_a_130_palavras_por_minuto(self):
        self.assertEqual(hs.tempo_do_roteiro(0), "0 s")
        self.assertEqual(hs.tempo_do_roteiro(130), "1 min")
        self.assertEqual(hs.tempo_do_roteiro(195), "1 min 30 s")
        self.assertEqual(hs.tempo_do_roteiro(260), "2 min")


class TestEnsaio(SemBanco):
    def test_o_sorteio_escolhe_entre_as_outras_39_e_nunca_devolve_a_pergunta_de_antes(self):
        vistas = []

        def primeira(lista):
            vistas.append(list(lista))
            return lista[0]
        self.assertEqual(hs.sortear_pergunta(None, sorteio=primeira), 0)
        self.assertEqual(vistas[0], list(range(40)))
        self.assertEqual(hs.sortear_pergunta(0, sorteio=primeira), 1)
        self.assertEqual(vistas[1], list(range(1, 40)))
        for ultima in range(40):
            for escolher in (lambda lista: lista[0], lambda lista: lista[-1]):  # Os dois extremos da lista
                self.assertNotEqual(hs.sortear_pergunta(ultima, sorteio=escolher), ultima)
            self.assertNotEqual(hs.sortear_pergunta(ultima), ultima)  # E com o sorteio de verdade

    def test_com_sorteio_de_verdade_aparecem_as_40_perguntas_e_nunca_a_mesma_duas_vezes_seguidas(self):
        sorteio, ultima, vistas = random.Random(7), None, set()
        for _ in range(2000):
            numero = hs.sortear_pergunta(ultima, sorteio=sorteio.choice)
            self.assertNotEqual(numero, ultima)
            vistas.add(numero)
            ultima = numero
        self.assertEqual(vistas, set(range(40)))

    def test_texto_dos_ensaios_e_detalhe_da_historia_na_lista(self):
        self.assertEqual([hs.texto_dos_ensaios(n) for n in (0, 1, 2)], ["ainda não ensaiada", "ensaiada 1 vez", "ensaiada 2 vezes"])
        completa = historia_com(competencia="erro")
        self.assertEqual(hs.detalhe_da_historia(completa), "Errar e aprender com isso · ainda não ensaiada")
        self.assertEqual(hs.detalhe_da_historia({**completa, "ensaios": 1, "tarefa": ""}), "Errar e aprender com isso · ensaiada 1 vez · rascunho (faltam partes)")


class TestCobertura(SemBanco):
    def test_so_contam_historias_com_as_quatro_partes_e_cada_competencia_conta_uma_vez(self):
        tem, faltam = hs.cobertura([])
        self.assertEqual((tem, len(faltam)), ([], 10))
        self.assertEqual(hs.cobertura([historia_com(competencia="erro", resultado="")])[0], [])  # Rascunho não conta
        completas = [historia_com(competencia="erro"), historia_com(competencia="erro"), historia_com(competencia="equipe")]
        tem, faltam = hs.cobertura(completas)
        self.assertEqual(([c.id for c in tem], len(faltam)), (["erro", "equipe"], 8))
        texto = hs.texto_da_cobertura(completas)
        self.assertIn("2 de 10", texto)
        self.assertIn("Faltam:", texto)
        self.assertNotIn("Errar e aprender", texto.split("Faltam:")[1])
        self.assertIn("Resolver um problema técnico difícil", texto.split("Faltam:")[1])

    def test_com_as_10_competencias_cobertas_nao_falta_nada(self):
        texto = hs.texto_da_cobertura([historia_com(competencia=c.id) for c in hs.COMPETENCIAS])
        self.assertIn("10 de 10", texto)
        self.assertIn("Parabéns", texto)
        self.assertNotIn("Faltam", texto)

    def test_historias_que_servem_para_a_competencia(self):
        a, rascunho, outra = historia_com(competencia="erro"), historia_com(competencia="erro", resultado=""), historia_com(competencia="equipe")
        self.assertEqual(hs.historias_da_competencia("erro", [a, rascunho, outra]), [a])
        self.assertEqual(hs.historias_da_competencia("pressao", [a, rascunho, outra]), [])
        with self.assertRaises(ValueError):
            hs.historias_da_competencia("xyz", [a])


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

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia_internet_ou_email(self):
        logica, doc_logica = self.imports("historias_star")
        celular_, doc_celular = self.imports("celular_historias_star")
        tela, doc_tela = self.imports("historias_star_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        for modulo in (logica, celular_, tela):
            self.assertEqual([i for i in modulo if i.split(".")[0] in ("selenium", "requests", "urllib", "http", "socket", "smtplib", "yagmail", "anthropic", "google")], [])
            self.assertEqual(modulo & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente", "modules.email_manager", "modules.whatsapp_automation"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas", "modules.pitch_ti", "modules.utils"})
        self.assertEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.historias_star"})
        self.assertEqual({i for i in tela if i.startswith("modules")}, {"modules.historias_star", "modules.ui_tema", "modules.utils"})

    def test_abrir_so_pede_a_janela_principal_e_o_dialogo_tem_o_tamanho_pedido(self):
        inspect.signature(gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(gui.abrir).bind(None, None)
        self.assertIn("tema.criar_dialogo(root, hs.TITULO, 940, 700)", fonte("historias_star_gui"))

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_da_lista_nem_de_pagina_do_menu(self):
        emoji = cel.TITULO.split()[0]
        self.assertEqual(emoji, "⭐")
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte("novas_funcoes_gui"), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        self.assertNotIn(emoji, [pagina[1].split()[0] for pagina in celular_menu.PAGINAS])  # O nome da página do menu é o segundo item
        for nome in (m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_historias_star.py"):
            achou = re.search(r'^TITULO = "(\S+) ', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != emoji, nome)  # Nenhum outro adaptador do celular usa o mesmo emoji

    def test_o_id_do_celular_e_do_formato_pedido_e_nao_repete_o_de_outro_adaptador(self):
        self.assertEqual(cel.ID, "historias_star")
        self.assertRegex(cel.ID, r"^[a-z0-9_]+$")
        for nome in (m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_historias_star.py"):
            achou = re.search(r'^ID = "([^"]+)"', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != cel.ID, nome)
        self.assertGreaterEqual(len(cel.RESUMO), 25)
        self.assertTrue(cel.RESUMO.endswith("."))
        self.assertNotIn("Novo na", cel.RESUMO + cel.TITULO)

    def test_o_titulo_do_celular_esta_escrito_por_extenso_numa_linha_e_e_o_mesmo_da_logica(self):
        achou = re.search(r'^TITULO = "([^"]+)"$', fonte("celular_historias_star"), re.M)
        self.assertEqual(achou.group(1), hs.TITULO)
        self.assertEqual(cel.TITULO, hs.TITULO)

    def test_nenhum_arquivo_meu_tem_email_numero_longo_versao_telefone_ou_endereco(self):
        arquivos = {nome: fonte(nome) for nome in MEUS_MODULOS}
        with open(os.path.abspath(__file__), encoding="utf-8") as este:
            arquivos["este teste"] = este.read()
        for nome, texto in arquivos.items():
            for padrao in PROIBIDOS:
                self.assertIsNone(re.search(padrao, texto), (nome, padrao))
            self.assertNotIn("C:" + chr(92) + "Users", texto)

    def test_o_codigo_so_guarda_no_banco_e_nunca_em_arquivo(self):
        for nome in MEUS_MODULOS:
            texto = fonte(nome)
            self.assertNotRegex(texto, r"\bopen\(|\.write_text|\.write\(|os\.makedirs|shutil|tempfile", nome)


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
        for patch in (mock.patch.object(ctk, "CTkToplevel", Escondida), mock.patch.object(gui, "print_log")):
            self.addCleanup(patch.stop)
            patch.start()

    def abrir(self):
        refs = gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def preencher(self, refs, titulo="Disco cheio", competencia="problema", **partes):
        refs["titulo"].delete(0, "end")
        refs["titulo"].insert(0, titulo)
        refs["competencia"].set(hs.competencia(competencia).nome if competencia else hs.SEM_COMPETENCIA)
        valores = {**{c: hs.EXEMPLO[c] for c in hs.CAMPOS}, **partes}
        for chave, caixa in refs["caixas"].items():
            caixa.delete("1.0", "end")
            caixa.insert("1.0", valores[chave])
        refs["contar"]()

    def texto(self, caixa):
        return caixa.get("1.0", "end-1c")

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def sorteando(self, refs, competencia):
        """Sorteia a primeira pergunta da competência (e não uma qualquer), para o teste saber o que vai aparecer."""
        with mock.patch.object(gui, "SORTEIO", lambda lista: next(i for i in lista if hs.PERGUNTAS[i][0] == competencia)):
            refs["botao_sortear"].invoke()
        return refs["estado"]["pergunta"]

    def test_abre_escondida_vazia_com_o_aviso_fixo_no_topo_e_as_abas(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), hs.TITULO)
        self.assertEqual(refs["aviso"].cget("text"), hs.AVISO)
        self.assertEqual(refs["ja_existe"].cget("text"), hs.JA_EXISTE)  # Na aba Ensaiar: o que já existe no app para as outras perguntas
        self.assertEqual(refs["resumo_da_lista"].cget("text"), "Minhas histórias: 0 de 30")
        self.assertIn("0 de 10", refs["cobertura"].cget("text"))
        self.assertEqual(refs["botoes"], {})
        self.assertIn("ainda não guardou nenhuma história", refs["status"].cget("text"))
        self.assertEqual(refs["abas"].get(), gui.ABA_HISTORIA)
        self.assertEqual(refs["competencia"].get(), hs.SEM_COMPETENCIA)
        self.assertEqual(refs["contador_titulo"].cget("text"), "0/80 letras")
        self.assertTrue(all(refs["contadores"][c].cget("text") == "0/700 letras" for c in hs.CAMPOS))
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))  # Não dá para apertar a tecla numa janela escondida: confere que o Esc chama a função do botão
        self.assertIn("fechar", refs["dialogo"].protocol("WM_DELETE_WINDOW"))  # E o X da janela também
        self.assertEqual(hs.listar(), [])
        self.assertNotIn(hs.CHAVE, chaves_do_banco())

    def test_salvar_cria_a_historia_mostra_a_revisao_o_roteiro_e_atualiza_a_lista_e_a_cobertura(self):
        refs = self.abrir()
        self.preencher(refs)
        refs["botao_salvar"].invoke()
        h = hs.obter(1)
        self.assertEqual((h["titulo"], h["competencia"], h["acao"]), ("Disco cheio", "problema", hs.EXEMPLO["acao"]))
        self.assertEqual(refs["estado"]["id"], 1)
        self.assertEqual([b.cget("text") for b in refs["botoes"].values()], ["Disco cheio"])
        self.assertIn("ainda não ensaiada", refs["detalhes"][1].cget("text"))
        self.assertEqual(refs["resumo_da_lista"].cget("text"), "Minhas histórias: 1 de 30")
        self.assertIn("1 de 10", refs["cobertura"].cget("text"))
        self.assertIn("História guardada", refs["status"].cget("text"))
        self.assertEqual(refs["resumo_revisao"].cget("text"), "5 de 5 conferências sem aviso.")
        self.assertTrue(all(refs["linhas"][d.chave].cget("text") == hs.linha_da_dica(d) for d in hs.revisar(h)))
        self.assertEqual(self.texto(refs["caixa_roteiro"]), hs.roteiro(h))
        self.assertIn("palavras", refs["contagem_roteiro"].cget("text"))

    def test_texto_grande_demais_nao_e_cortado_nem_gravado_e_a_mensagem_diz_quanto_tirar(self):
        refs = self.abrir()
        self.preencher(refs, titulo="x" * 81, acao="a" * 701)
        self.assertEqual(refs["contador_titulo"].cget("text"), "81/80 letras")
        self.assertEqual(refs["contadores"]["acao"].cget("text"), "701/700 letras")
        self.assertEqual(refs["contadores"]["tarefa"].cget("text"), f"{len(hs.EXEMPLO['tarefa'])}/700 letras")
        self.assertIsNone(refs["salvar"]())
        self.assertIn("81 letras", refs["status"].cget("text"))
        refs["titulo"].delete(0, "end")
        refs["titulo"].insert(0, "Título bom")
        self.assertIsNone(refs["salvar"]())
        self.assertIn("A Ação tem 701 letras e o máximo é 700: tire 1", refs["status"].cget("text"))
        self.assertEqual(self.texto(refs["caixas"]["acao"]), "a" * 701)  # O que você escreveu continua na caixa
        self.assertEqual(hs.listar(), [])

    def test_sem_titulo_ou_sem_competencia_nao_salva_e_diz_o_que_falta(self):
        refs = self.abrir()
        self.preencher(refs, titulo="")
        self.assertIsNone(refs["salvar"]())
        self.assertIn("título", refs["status"].cget("text"))
        self.preencher(refs, competencia=None)
        self.assertIsNone(refs["salvar"]())
        self.assertIn("competências", refs["status"].cget("text"))
        self.assertEqual(refs["quer"].cget("text"), "Escolha a competência: é com ela que o ensaio acha a história certa.")
        self.assertEqual(hs.listar(), [])

    def test_escolher_a_competencia_mostra_o_que_o_entrevistador_quer_saber(self):
        refs = self.abrir()
        self.preencher(refs, competencia="erro")
        self.assertEqual(refs["quer"].cget("text"), "O que o entrevistador quer saber: " + hs.competencia("erro").quer)

    def test_escolher_na_lista_abre_a_historia_com_a_revisao_e_editar_mantem_o_numero_e_os_ensaios(self):
        hs.salvar(campos("Primeira"))
        hs.salvar(campos("Segunda", "erro"))
        hs.contar_ensaio(2)
        refs = self.abrir()
        self.assertEqual([b.cget("text") for b in refs["botoes"].values()], ["Primeira", "Segunda"])
        refs["botoes"][2].invoke()
        self.assertEqual((refs["titulo"].get(), refs["competencia"].get()), ("Segunda", hs.competencia("erro").nome))
        self.assertEqual(self.texto(refs["caixas"]["acao"]), hs.EXEMPLO["acao"])
        self.assertEqual(refs["resumo_revisao"].cget("text"), "5 de 5 conferências sem aviso.")
        self.assertEqual(self.texto(refs["caixa_roteiro"]), hs.roteiro(hs.obter(2)))
        refs["titulo"].delete(0, "end")
        refs["titulo"].insert(0, "Segunda, editada")
        refs["botao_salvar"].invoke()
        self.assertEqual([(h["id"], h["titulo"], h["ensaios"]) for h in hs.listar()], [(1, "Primeira", 0), (2, "Segunda, editada", 1)])
        self.assertEqual(refs["botoes"][2].cget("text"), "Segunda, editada")
        self.assertIsNone(refs["selecionar"](99))
        self.assertIn("não existe mais", refs["status"].cget("text"))

    def test_titulo_muito_longo_na_lista_aparece_cortado_com_reticencias_mas_inteiro_no_formulario(self):
        hs.salvar(campos("Um título muito comprido, de oitenta letras, que não cabe no botão da lista de histórias"[:80]))
        refs = self.abrir()
        botao = refs["botoes"][1].cget("text")
        self.assertTrue(botao.endswith("…") and len(botao) < 80)
        refs["selecionar"](1)
        self.assertEqual(len(refs["titulo"].get()), 80)

    def test_mudar_de_historia_ou_fechar_com_texto_nao_salvo_pede_o_segundo_toque(self):
        hs.salvar(campos("Primeira"))
        hs.salvar(campos("Segunda", "erro"))
        refs = self.abrir()
        refs["selecionar"](1)
        refs["titulo"].insert("end", " mexido")
        self.assertIsNone(refs["selecionar"](2))  # Primeiro toque: só avisa
        self.assertEqual((refs["estado"]["id"], refs["status"].cget("text"), refs["titulo"].get()), (1, gui.NAO_SALVO, "Primeira mexido"))
        self.assertIsNotNone(refs["selecionar"](2))  # Segundo toque igual: descarta e abre
        self.assertEqual(refs["titulo"].get(), "Segunda")
        refs["titulo"].insert("end", "!")
        self.assertFalse(refs["nova"]())
        self.assertEqual(refs["titulo"].get(), "Segunda!")
        self.assertTrue(refs["nova"]())
        self.assertEqual((refs["titulo"].get(), refs["estado"]["id"]), ("", None))
        refs["titulo"].insert(0, "Rascunho solto")
        self.assertFalse(refs["fechar"]())
        self.assertTrue(refs["dialogo"].winfo_exists())
        self.assertTrue(refs["fechar"]())
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_fechar_sem_nada_novo_fecha_de_uma_vez_e_salvar_deixa_de_contar_como_nao_salvo(self):
        refs = self.abrir()
        self.preencher(refs)
        refs["salvar"]()
        self.assertTrue(refs["fechar"]())
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_excluir_pede_dois_toques_e_qualquer_outra_acao_desfaz_o_pedido(self):
        hs.salvar(campos("Para excluir"))
        refs = self.abrir()
        self.assertFalse(refs["excluir"]())  # Nada escolhido
        self.assertIn("Escolha uma história", refs["status"].cget("text"))
        refs["selecionar"](1)
        refs["botao_excluir"].invoke()
        self.assertEqual(len(hs.listar()), 1)
        self.assertEqual(refs["botao_excluir"].cget("text"), gui.EXCLUIR_DE_NOVO)
        self.assertIn("Para excluir", refs["status"].cget("text"))
        self.assertIn("não tem volta", refs["status"].cget("text"))
        refs["botao_revisar"].invoke()  # Outra ação: desfaz o pedido
        self.assertEqual(refs["botao_excluir"].cget("text"), gui.EXCLUIR)
        refs["botao_excluir"].invoke()  # Começa de novo: é o primeiro toque outra vez
        self.assertEqual(len(hs.listar()), 1)
        refs["botao_excluir"].invoke()  # Segundo toque
        self.assertEqual(hs.listar(), [])
        self.assertEqual((refs["botoes"], refs["titulo"].get(), refs["estado"]["id"], refs["botao_excluir"].cget("text")), ({}, "", None, gui.EXCLUIR))
        self.assertIn("foi excluída", refs["status"].cget("text"))
        self.assertIn("0 de 10", refs["cobertura"].cget("text"))

    def test_excluir_uma_historia_que_o_celular_ja_excluiu_avisa_sem_erro(self):
        hs.salvar(campos())
        refs = self.abrir()
        refs["selecionar"](1)
        refs["excluir"]()
        hs.excluir(1)  # O celular foi mais rápido
        self.assertFalse(refs["excluir"]())
        self.assertIn("já tinha sido excluída", refs["status"].cget("text"))

    def test_revisar_confere_o_que_esta_nas_caixas_sem_salvar_nada(self):
        refs = self.abrir()
        self.preencher(refs, acao=PASSIVA)
        refs["botao_revisar"].invoke()
        dicas = hs.revisar(refs["ler_campos"]())
        self.assertEqual(refs["linhas"]["acao"].cget("text"), hs.linha_da_dica(next(d for d in dicas if d.chave == "acao")))
        self.assertTrue(refs["linhas"]["acao"].cget("text").startswith("⚠"))
        self.assertTrue(refs["linhas"]["partes"].cget("text").startswith("✅"))
        self.assertEqual(refs["resumo_revisao"].cget("text"), "4 de 5 conferências sem aviso.")
        self.assertIn("1 aviso", refs["status"].cget("text"))
        self.assertIn("Nada disso impede de salvar", refs["status"].cget("text"))
        self.assertEqual(self.texto(refs["caixa_roteiro"]), hs.roteiro(refs["ler_campos"]()))
        self.assertEqual(hs.listar(), [])
        self.assertNotIn(hs.CHAVE, chaves_do_banco())

    def test_historia_com_avisos_salva_do_mesmo_jeito_e_mostra_os_avisos(self):
        refs = self.abrir()
        self.preencher(refs, situacao="O Tobias pediu ajuda.", acao=PASSIVA)
        self.assertIsNotNone(refs["salvar"]())
        self.assertEqual(len(hs.listar()), 1)
        self.assertIn("avisos", refs["status"].cget("text"))
        self.assertTrue(refs["linhas"]["nomes"].cget("text").startswith("⚠"))

    def test_copiar_roteiro_poe_o_texto_na_area_de_transferencia_falsa_e_avisa_do_que_falta(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        self.assertFalse(refs["copiar"]())
        anexar.assert_not_called()
        self.assertIn("Escreva a história primeiro", refs["status"].cget("text"))
        self.preencher(refs, tarefa="")
        self.assertTrue(refs["copiar"]())
        limpar.assert_called_once()
        self.assertEqual(anexar.call_args[0][0], hs.roteiro(refs["ler_campos"]()))
        self.assertIn(hs.PREENCHA, anexar.call_args[0][0])
        self.assertIn(f"1 parte está em {hs.PREENCHA}", refs["status"].cget("text"))
        self.preencher(refs)
        refs["botao_copiar"].invoke()
        self.assertEqual(anexar.call_count, 2)
        self.assertEqual(anexar.call_args[0][0], hs.roteiro(hs.EXEMPLO))
        self.assertIn("Roteiro copiado", refs["status"].cget("text"))
        self.assertNotIn(hs.PREENCHA, refs["status"].cget("text"))

    def test_o_exemplo_aparece_na_aba_propria_marcado_como_inventado_e_nao_vai_para_o_banco(self):
        refs = self.abrir()
        refs["botao_exemplo"].invoke()
        self.assertEqual(refs["abas"].get(), gui.ABA_EXEMPLO)
        exemplo = self.texto(refs["caixa_exemplo"])
        for trecho in ("EXEMPLO INVENTADO", hs.EXEMPLO["titulo"], hs.EXEMPLO["acao"], hs.roteiro(hs.EXEMPLO)):
            self.assertIn(trecho, exemplo)
        self.assertEqual(refs["titulo"].get(), "")  # O formulário não foi tocado
        self.assertEqual(hs.listar(), [])
        self.assertNotIn(hs.CHAVE, chaves_do_banco())

    def test_a_aba_como_funciona_diz_as_regras_os_limites_e_o_que_ja_existe(self):
        refs = self.abrir()
        texto = self.texto(refs["caixa_como"])
        for trecho in (hs.COMO_FUNCIONA, hs.JA_EXISTE, hs.LIMITES, *[titulo for titulo, _ in hs.REGRAS]):
            self.assertIn(trecho, texto)

    def test_ensaiar_so_mostra_a_historia_depois_do_botao_e_o_ensaiei_conta_uma_vez(self):
        hs.salvar(campos("Meu erro", "erro"))
        refs = self.abrir()
        numero = self.sorteando(refs, "erro")
        comp, pergunta = hs.pergunta(numero)
        self.assertEqual(comp.id, "erro")
        self.assertEqual(refs["pergunta"].cget("text"), pergunta)
        self.assertIn(comp.nome, refs["competencia_da_pergunta"].cget("text"))
        self.assertIn(comp.quer, refs["quer_da_pergunta"].cget("text"))
        self.assertEqual(len(refs["servem_botoes"]), 1)
        self.assertIn("Meu erro", refs["servem_botoes"][0].cget("text"))
        self.assertEqual(self.texto(refs["caixa_ensaio"]), "")  # A história só aparece depois do botão
        self.assertEqual(refs["botao_ensaiei"].cget("state"), "disabled")
        self.assertIsNone(refs["ensaiei"]())  # Sem abrir a história, não conta
        self.assertEqual(hs.obter(1)["ensaios"], 0)
        refs["servem_botoes"][0].invoke()
        self.assertEqual(self.texto(refs["caixa_ensaio"]), hs.roteiro(hs.obter(1)))
        self.assertEqual(refs["botao_ensaiei"].cget("state"), "normal")
        refs["botao_ensaiei"].invoke()
        self.assertEqual(hs.obter(1)["ensaios"], 1)
        self.assertEqual(refs["botao_ensaiei"].cget("state"), "disabled")
        self.assertIsNone(refs["ensaiei"]())  # Tocar de novo não conta de novo
        self.assertEqual(hs.obter(1)["ensaios"], 1)
        self.assertIn("ensaiada 1 vez", refs["detalhes"][1].cget("text"))
        self.sorteando(refs, "erro")  # Outra pergunta: a caixa esvazia e o Ensaiei volta a esperar
        self.assertEqual((self.texto(refs["caixa_ensaio"]), refs["botao_ensaiei"].cget("state")), ("", "disabled"))

    def test_pergunta_sem_historia_pronta_convida_a_criar_e_um_rascunho_nao_serve(self):
        hs.salvar({"titulo": "Só o título", "competencia": "erro"})
        refs = self.abrir()
        self.sorteando(refs, "erro")
        self.assertEqual(refs["servem_botoes"], [])
        self.assertIn("Crie uma", refs["servem"].cget("text"))
        self.assertEqual((self.texto(refs["caixa_ensaio"]), refs["botao_ensaiei"].cget("state")), ("", "disabled"))

    def test_o_sorteio_da_janela_nao_repete_a_pergunta_em_seguida(self):
        refs = self.abrir()
        seguidas = []
        with mock.patch.object(gui, "SORTEIO", lambda lista: lista[0]):
            for _ in range(4):
                refs["sortear"]()
                seguidas.append(refs["estado"]["pergunta"])
        self.assertEqual(seguidas, [0, 1, 0, 1])
        self.assertEqual(refs["pergunta"].cget("text"), hs.pergunta(1)[1])

    def test_banco_que_nao_responde_nao_derruba_a_janela(self):
        with mock.patch.object(cand_db, "meta_obter", side_effect=sqlite3.OperationalError("database is locked")):
            refs = self.abrir()
            self.assertEqual((refs["status"].cget("text"), refs["botoes"], refs["cobertura"].cget("text")), (gui.AVISO_DO_BANCO, {}, ""))
            refs["botao_sortear"].invoke()  # A pergunta aparece do mesmo jeito
            self.assertTrue(refs["pergunta"].cget("text").endswith(("?", ".")))
            self.assertEqual(refs["status"].cget("text"), gui.AVISO_DO_BANCO)
            self.assertTrue(gui.print_log.called)

    def test_salvar_com_o_banco_travado_avisa_e_o_texto_continua_na_tela(self):
        refs = self.abrir()
        self.preencher(refs)
        with mock.patch.object(cand_db, "meta_salvar", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertIsNone(refs["salvar"]())
        self.assertIn("Não consegui guardar", refs["status"].cget("text"))
        self.assertEqual((refs["titulo"].get(), self.texto(refs["caixas"]["acao"])), ("Disco cheio", hs.EXEMPLO["acao"]))
        self.assertEqual(hs.listar(), [])
        self.assertIsNotNone(refs["salvar"]())  # Quando o banco volta, salvar funciona
        self.assertEqual(len(hs.listar()), 1)

    def test_excluir_e_ensaiar_com_o_banco_travado_avisam_sem_derrubar(self):
        hs.salvar(campos("Meu erro", "erro"))
        refs = self.abrir()
        refs["selecionar"](1)
        refs["excluir"]()
        with mock.patch.object(cand_db, "meta_salvar", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertFalse(refs["excluir"]())
            self.assertIn("Não consegui excluir", refs["status"].cget("text"))
            self.sorteando(refs, "erro")
            refs["mostrar"](1)
            self.assertIsNone(refs["ensaiei"]())
            self.assertIn("Não consegui anotar", refs["status"].cget("text"))
        self.assertEqual(len(hs.listar()), 1)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def visivel(self, bloco):
        """Tudo que o usuário lê num bloco: a conferência do motor não pode ter cortado nada disso."""
        return (bloco.get("texto"), bloco.get("valor"), bloco.get("rotulo"), [(i["rotulo"], i["detalhe"]) for i in bloco.get("itens", [])])

    def tela(self, acao="abrir", dados=None, campos_=None):
        """A tela como a página do celular a receberia: depois da conferência do motor (limite de blocos, ações e nomes de campo)."""
        bruta = cel.abrir() if acao == "abrir" else cel.agir(acao, dados or {}, celular.campos_validos(campos_ or {}))
        tela = celular.validar(bruta)
        self.assertEqual([self.visivel(b) for b in tela["blocos"]], [self.visivel(b) for b in bruta["blocos"]])  # A conferência não cortou nada
        return tela

    def itens(self, tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def toques(self, tela):
        """Tudo em que dá para tocar na tela: os botões e as opções."""
        return [b for b in tela["blocos"] if b["t"] == "botao"] + self.itens(tela)

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))

    def avisos(self, tela):
        return [(b["texto"], b["ok"]) for b in tela["blocos"] if b["t"] == "aviso"]

    def campos_da(self, tela):
        return {b["nome"]: (b["valor"], b["linhas"]) for b in tela["blocos"] if b["t"] == "campo"}

    def copiar(self, tela):
        return [b["texto"] for b in tela["blocos"] if b["t"] == "copiar"]

    def toque(self, tela, acao, onde=None, campos_=None):
        """Toca no botão ou na opção que tem essa ação (e esse trecho no rótulo): manda a ação e os dados dele, como a página faz."""
        achados = [b for b in self.toques(tela) if b["acao"] == acao and (onde is None or onde in b["rotulo"])]
        self.assertEqual(len(achados), 1, (acao, onde, [b["rotulo"] for b in self.toques(tela)]))
        return self.tela(acao, achados[0]["dados"], campos_)

    def meta(self):
        return chaves_do_banco()

    def test_identidade_e_resumo_da_funcao(self):
        self.assertEqual((cel.ID, cel.TITULO), ("historias_star", hs.TITULO))
        self.assertGreaterEqual(len(cel.RESUMO), 25)
        self.assertTrue(cel.RESUMO.endswith("."))
        self.assertEqual(cel.abrir()["titulo"], cel.TITULO)
        self.assertTrue(all(hasattr(cel, x) for x in ("ID", "TITULO", "RESUMO", "abrir", "agir")))

    def test_a_lista_vazia_tem_o_aviso_a_cobertura_o_que_ja_existe_e_os_limites(self):
        tela = self.tela()
        texto = self.textos(tela)
        for trecho in (hs.AVISO, hs.COMO_FUNCIONA, hs.JA_EXISTE, hs.LIMITES, "Minhas histórias (0 de 30)", "ainda não guardou nenhuma história", "0 de 10"):
            self.assertIn(trecho, texto)
        self.assertEqual([i["acao"] for i in self.itens(tela)], ["nova", "ensaiar", "exemplo"])
        self.assertEqual(self.tela("abrir")["blocos"], tela["blocos"])  # A ação reservada volta para a mesma tela
        self.assertEqual(self.tela("coisa_que_nao_existe")["blocos"], tela["blocos"])
        self.assertNotIn(hs.CHAVE, self.meta())

    def test_a_lista_mostra_cada_historia_com_competencia_ensaios_e_se_e_rascunho(self):
        hs.salvar(campos("Completa", "erro"))
        hs.contar_ensaio(1)
        hs.salvar({"titulo": "Rascunho", "competencia": "equipe"})
        tela = self.tela()
        historias = [i for i in self.itens(tela) if i["acao"] == "historia"]
        self.assertEqual([(i["rotulo"], i["dados"]) for i in historias], [("Completa", {"h": 1}), ("Rascunho", {"h": 2})])
        self.assertEqual(historias[0]["detalhe"], "Errar e aprender com isso · ensaiada 1 vez")
        self.assertEqual(historias[1]["detalhe"], "Trabalhar em equipe e lidar com conflito com colega · ainda não ensaiada · rascunho (faltam partes)")
        self.assertIn("1 de 10", self.textos(tela))

    def test_a_lista_com_30_historias_no_limite_de_tamanho_passa_pela_conferencia_do_motor(self):
        for i in range(30):
            hs.salvar(campos("T" * 80, "equipe", tarefa=""))
        cand_db.meta_salvar(hs.CHAVE, json.dumps({"proximo": 31, "historias": [{**h, "ensaios": hs.MAX_ENSAIOS} for h in hs.listar()]}))
        tela = self.tela()
        self.assertEqual(len([i for i in self.itens(tela) if i["acao"] == "historia"]), 30)
        self.assertIn("Minhas histórias (30 de 30)", self.textos(tela))
        self.assertTrue(all("ensaiada 9999 vezes" in i["detalhe"] for i in self.itens(tela) if i["acao"] == "historia"))

    def test_nova_historia_tem_titulo_as_quatro_partes_em_linhas_maiores_e_as_10_competencias(self):
        tela = self.tela("nova")
        self.assertEqual({k: v[1] for k, v in self.campos_da(tela).items()}, {"titulo": 1, "situacao": 5, "tarefa": 5, "acao": 5, "resultado": 5})
        competencias = [i for i in self.itens(tela) if i["acao"] == "competencia"]
        self.assertEqual([i["dados"]["c"] for i in competencias], list(COMPETENCIAS))
        self.assertTrue(all(i["rotulo"].startswith("○ ") for i in competencias))
        self.assertIn(hs.AVISO, self.textos(tela))
        for p in hs.PARTES:
            self.assertIn(p.dica, self.textos(tela))
        self.assertFalse(tela["manter"])
        self.assertNotIn(hs.CHAVE, self.meta())

    def test_escolher_a_competencia_mantem_o_que_ja_foi_digitado_e_marca_a_escolhida(self):
        digitado = {"titulo": "Disco cheio", "situacao": "Servidor lento", "tarefa": "", "acao": "", "resultado": ""}
        tela = self.toque(self.tela("nova"), "competencia", "Errar", digitado)
        self.assertTrue(tela["manter"])
        self.assertEqual({k: v[0] for k, v in self.campos_da(tela).items()}, digitado)
        self.assertEqual([i["rotulo"][:2] for i in self.itens(tela) if i["acao"] == "competencia"].count("● "), 1)
        self.assertTrue(next(i for i in self.itens(tela) if i["acao"] == "salvar")["dados"]["c"] == "erro")
        self.assertEqual(hs.listar(), [])

    def test_criar_revisar_editar_e_ver_a_historia_com_a_revisao_o_roteiro_e_o_botao_de_copiar(self):
        bons = {"titulo": "Disco cheio", **{c: hs.EXEMPLO[c] for c in hs.CAMPOS}}
        formulario = self.toque(self.tela("nova"), "competencia", "Errar", bons)
        tela = self.toque(formulario, "salvar", campos_=bons)
        h = hs.obter(1)
        self.assertEqual((h["titulo"], h["competencia"], h["situacao"]), ("Disco cheio", "erro", hs.EXEMPLO["situacao"]))
        self.assertEqual(self.avisos(tela)[0], ("✔ História guardada. Veja abaixo a revisão e o roteiro.", True))
        revisao = self.avisos(tela)[1:]
        self.assertEqual(len(revisao), 5)
        self.assertTrue(all(ok and texto.startswith("✅") for texto, ok in revisao))
        self.assertIn("5 de 5 conferências sem aviso.", self.textos(tela))
        self.assertEqual(self.copiar(tela), [hs.roteiro(h)])
        self.assertIn(hs.roteiro(h), self.textos(tela))
        for parte in hs.CAMPOS:
            self.assertIn(h[parte], self.textos(tela))
        self.assertIn("O que o entrevistador quer saber: " + hs.competencia("erro").quer, self.textos(tela))
        editar = self.toque(tela, "editar")
        self.assertEqual({k: v[0] for k, v in self.campos_da(editar).items()}, {k: bons[k] for k in ("titulo", *hs.CAMPOS)})
        self.assertEqual(next(i for i in self.itens(editar) if i["acao"] == "salvar")["dados"], {"h": 1, "c": "erro"})
        novos = {**bons, "titulo": "Disco cheio, editada"}
        depois = self.toque(editar, "salvar", campos_=novos)
        self.assertEqual([(x["id"], x["titulo"]) for x in hs.listar()], [(1, "Disco cheio, editada")])
        self.assertIn("Disco cheio, editada", self.textos(depois))

    def test_tela_da_historia_com_avisos_mostra_os_avisos_em_vermelho_sem_impedir_nada(self):
        ruim = {"titulo": "Com avisos", "situacao": "O Tobias pediu ajuda.", "tarefa": "Resolver.", "acao": PASSIVA, "resultado": "Nada de mais."}
        tela = self.tela("salvar", {"h": 0, "c": "problema"}, ruim)
        avisos = self.avisos(tela)
        self.assertEqual(avisos[0][1], True)  # A história foi guardada
        self.assertEqual([ok for _, ok in avisos[1:]], [False] * 5)
        self.assertIn("Tobias", avisos[5][0])
        self.assertEqual(len(hs.listar()), 1)

    def test_salvar_com_erro_de_digitacao_volta_ao_formulario_com_o_aviso_e_o_que_foi_digitado(self):
        bons = {"titulo": "Disco cheio", **{c: hs.EXEMPLO[c] for c in hs.CAMPOS}}
        casos = ((dict(bons, titulo=""), "erro", "título"), (bons, "", "competências"), (dict(bons, titulo="x" * 81), "erro", "81 letras"),
                 (dict(bons, resultado="r" * 701), "erro", "O Resultado tem 701 letras e o máximo é 700: tire 1"), (dict(bons, tarefa="t" * 6500), "erro", "tire"))
        for digitado, competencia, trecho in casos:
            tela = self.tela("salvar", {"h": 0, "c": competencia}, digitado)
            avisos = self.avisos(tela)
            self.assertEqual(len(avisos), 1, trecho)
            self.assertFalse(avisos[0][1])
            self.assertIn(trecho, avisos[0][0])
            self.assertTrue(tela["manter"])
            self.assertEqual(self.campos_da(tela)["titulo"][0], digitado["titulo"])  # O que digitou continua nos campos
            self.assertEqual(self.campos_da(tela)["resultado"][0], digitado["resultado"][:6000])
        self.assertEqual(hs.listar(), [])
        self.assertNotIn(hs.CHAVE, self.meta())

    def test_campo_que_nao_e_texto_vira_vazio_e_o_aviso_diz_o_que_falta(self):
        tela = cel.agir("salvar", {"h": 0, "c": "erro"}, {"titulo": 5, "situacao": None})
        self.assertIn("título", self.avisos(celular.validar(tela))[0][0])

    def test_salvar_a_31a_historia_pelo_celular_e_recusado_com_o_motivo(self):
        bons = {"titulo": "Uma", **{c: hs.EXEMPLO[c] for c in hs.CAMPOS}}
        for _ in range(30):
            self.tela("salvar", {"h": 0, "c": "erro"}, bons)
        tela = self.tela("salvar", {"h": 0, "c": "erro"}, bons)
        self.assertFalse(self.avisos(tela)[0][1])
        self.assertIn("30 histórias", self.avisos(tela)[0][0])
        self.assertEqual(len(hs.listar()), 30)

    def test_textos_no_tamanho_maximo_sao_guardados_inteiros_e_a_tela_da_historia_nao_corta(self):
        enormes = {"titulo": "t" * 80, **{c: "a" * 700 for c in hs.CAMPOS}}
        tela = self.tela("salvar", {"h": 0, "c": "erro"}, enormes)
        h = hs.obter(1)
        self.assertEqual((len(h["titulo"]), [len(h[c]) for c in hs.CAMPOS]), (80, [700] * 4))
        self.assertEqual(len(self.copiar(tela)[0]), len(hs.roteiro(h)))
        self.assertEqual(self.copiar(tela)[0], hs.roteiro(h))
        for tocavel in self.toques(self.tela("historia", {"h": 1})):
            self.assertLessEqual(len(str(tocavel["dados"])), 1500)

    def test_excluir_pede_confirmacao_em_dois_toques_e_cancelar_nao_exclui(self):
        hs.salvar(campos("Para excluir"))
        tela = self.tela("historia", {"h": 1})
        confirmacao = self.toque(tela, "excluir")
        self.assertEqual(len(hs.listar()), 1)
        self.assertIn("Para excluir", self.avisos(confirmacao)[0][0])
        self.assertIn("não tem volta", self.avisos(confirmacao)[0][0])
        self.assertFalse(self.avisos(confirmacao)[0][1])
        self.assertEqual({i["acao"] for i in self.itens(confirmacao)}, {"excluir_ok", "historia"})
        self.toque(confirmacao, "historia", "Cancelar")
        self.assertEqual(len(hs.listar()), 1)
        lista = self.toque(confirmacao, "excluir_ok")
        self.assertEqual(hs.listar(), [])
        self.assertEqual(self.avisos(lista), [("✔ História excluída.", True)])
        self.assertIn("ainda não guardou nenhuma história", self.textos(lista))

    def test_historia_que_sumiu_leva_de_volta_a_lista_com_o_aviso_sem_erro(self):
        for acao in ("historia", "editar", "excluir", "excluir_ok", "mostrar", "ensaiei"):
            tela = self.tela(acao, {"h": 99, "q": 0})
            self.assertEqual(self.avisos(tela), [("Essa história não existe mais: ela foi excluída?", False)], acao)
            self.assertEqual([i["acao"] for i in self.itens(tela)], ["nova", "ensaiar", "exemplo"], acao)
        tela = self.tela("salvar", {"h": 99, "c": "erro"}, {"titulo": "Editando uma que sumiu", **{c: hs.EXEMPLO[c] for c in hs.CAMPOS}})
        self.assertIn("não existe mais", self.avisos(tela)[0][0])
        self.assertEqual(self.campos_da(tela)["titulo"][0], "Editando uma que sumiu")  # O texto não se perde
        self.assertNotIn(hs.CHAVE, self.meta())

    def test_ensaiar_sem_historia_pronta_convida_a_criar_e_leva_ao_formulario_com_a_competencia(self):
        hs.salvar({"titulo": "Só um rascunho", "competencia": "erro"})
        with mock.patch.object(hs, "sortear_pergunta", return_value=12) as sorteio:
            tela = self.tela("ensaiar")
        sorteio.assert_called_once_with(None)
        self.assertEqual(hs.pergunta(12)[0].id, "erro")
        self.assertIn(hs.pergunta(12)[1], self.textos(tela))
        self.assertIn("Você ainda não tem uma história pronta", self.textos(tela))
        self.assertEqual([i["acao"] for i in self.itens(tela)], ["ensaiar"])
        formulario = self.toque(tela, "nova", "Criar uma")
        self.assertEqual([i["rotulo"][:2] for i in self.itens(formulario) if i["acao"] == "competencia"].count("● "), 1)
        self.assertEqual(next(i for i in self.itens(formulario) if i["acao"] == "salvar")["dados"]["c"], "erro")

    def test_ensaiar_so_mostra_a_historia_depois_do_toque_e_o_ensaiei_conta_uma_vez(self):
        hs.salvar(campos("Meu erro", "erro"))
        with mock.patch.object(hs, "sortear_pergunta", return_value=12):
            pergunta = self.tela("ensaiar")
        self.assertIn("Tente responder em voz alta", self.textos(pergunta))
        for parte in hs.CAMPOS:
            self.assertNotIn(hs.EXEMPLO[parte][:40], self.textos(pergunta))  # A história não aparece antes do toque
        mostrar = [i for i in self.itens(pergunta) if i["acao"] == "mostrar"]
        self.assertEqual([(i["rotulo"], i["detalhe"], i["dados"]) for i in mostrar], [("👁 Mostrar minha história", "Meu erro", {"h": 1, "q": 12})])
        historia = self.toque(pergunta, "mostrar")
        self.assertIn(hs.roteiro(hs.obter(1)), self.textos(historia))
        self.assertIn(hs.pergunta(12)[1], self.textos(historia))
        self.assertEqual(hs.obter(1)["ensaios"], 0)  # Ver não conta
        pronto = self.toque(historia, "ensaiei")
        self.assertEqual(hs.obter(1)["ensaios"], 1)
        self.assertEqual(self.avisos(pronto), [("✔ Anotado: “Meu erro” está ensaiada 1 vez.", True)])
        self.assertNotIn("ensaiei", [i["acao"] for i in self.toques(pronto)])  # Nada para tocar de novo nesta tela
        self.assertEqual([i["dados"] for i in self.itens(pronto)], [{"q": 12}])

    def test_outra_pergunta_nunca_repete_a_de_antes(self):
        with mock.patch.object(hs, "sortear_pergunta", side_effect=[3, 4, 5]) as sorteio:
            primeira = self.tela("ensaiar")
            outra = self.toque(primeira, "ensaiar")
            self.toque(outra, "ensaiar")
        self.assertEqual(sorteio.call_args_list, [mock.call(None), mock.call(3), mock.call(4)])  # Cada pedido leva a pergunta de antes, para o sorteio não repetir
        for _ in range(60):  # E com o sorteio de verdade
            q = next(i for i in self.itens(self.tela("ensaiar", {"q": 7})) if i["acao"] == "ensaiar")["dados"]["q"]
            self.assertNotEqual(q, 7)
            self.assertIn(q, range(40))

    def test_o_exemplo_vem_marcado_como_inventado_com_a_revisao_e_nao_vai_para_o_banco(self):
        tela = self.tela("exemplo")
        self.assertEqual(self.avisos(tela)[0][1], False)
        self.assertIn("EXEMPLO INVENTADO", self.avisos(tela)[0][0])
        for trecho in (hs.EXEMPLO["titulo"], hs.EXEMPLO["acao"], hs.roteiro(hs.EXEMPLO), "5 de 5 conferências sem aviso."):
            self.assertIn(trecho, self.textos(tela))
        self.assertEqual(self.copiar(tela), [hs.roteiro(hs.EXEMPLO)])
        self.assertNotIn(hs.CHAVE, self.meta())
        self.assertEqual(hs.listar(), [])

    def test_dados_impossiveis_dao_erro_e_nada_e_gravado(self):
        for acao in ("historia", "editar", "excluir", "excluir_ok", "mostrar", "ensaiei"):
            for ruim in ("1", 1.5, None, -1, 0, 10 ** 9 + 1, True, [1]):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    cel.agir(acao, {"h": ruim, "q": 0}, {})
            with self.assertRaises(ValueError, msg=acao):
                cel.agir(acao, {"q": 0}, {})  # Sem o número
        for acao in ("mostrar", "ensaiei", "ensaiar"):
            for ruim in (-1, 40, "3", True, None, 2.0, [1]):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    cel.agir(acao, {"h": 1, "q": ruim}, {})
        for acao in ("nova", "competencia", "salvar"):
            for ruim in ("xyz", 5, True, ["erro"], {"c": "erro"}):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    cel.agir(acao, {"h": 0, "c": ruim}, {})
        for acao in ("editar", "competencia", "salvar"):
            for ruim in ("1", -1, True, None, 10 ** 9 + 1):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    cel.agir(acao, {"h": ruim, "c": "erro"}, {})
        self.assertNotIn(hs.CHAVE, self.meta())

    def test_o_celular_e_a_janela_veem_a_mesma_lista(self):
        hs.salvar(campos("Da janela"))
        self.tela("salvar", {"h": 0, "c": "erro"}, {"titulo": "Do celular", **{c: hs.EXEMPLO[c] for c in hs.CAMPOS}})
        self.assertEqual([h["titulo"] for h in hs.listar()], ["Da janela", "Do celular"])
        self.assertEqual([i["rotulo"] for i in self.itens(self.tela()) if i["acao"] == "historia"], ["Da janela", "Do celular"])

    def test_fluxo_completo_criar_revisar_ensaiar_e_excluir(self):
        chaves = set(self.meta())
        bons = {"titulo": "Meu erro de backup", **{c: hs.EXEMPLO[c] for c in hs.CAMPOS}}
        formulario = self.toque(self.tela(), "nova")
        formulario = self.toque(formulario, "competencia", "Errar", bons)
        historia = self.toque(formulario, "salvar", campos_=bons)
        self.assertEqual([h["titulo"] for h in hs.listar()], ["Meu erro de backup"])
        lista = self.toque(historia, "abrir")  # O botão ← Histórias manda a ação reservada, que é a tela inicial
        self.assertIn("1 de 10", self.textos(lista))
        with mock.patch.object(hs, "sortear_pergunta", return_value=12):
            pergunta = self.toque(lista, "ensaiar")
        historia_ensaio = self.toque(pergunta, "mostrar")
        anotado = self.toque(historia_ensaio, "ensaiei")
        self.assertEqual(hs.obter(1)["ensaios"], 1)
        lista = self.tela()
        self.assertIn("ensaiada 1 vez", [i for i in self.itens(lista) if i["acao"] == "historia"][0]["detalhe"])
        confirmacao = self.toque(self.toque(lista, "historia"), "excluir")
        final = self.toque(confirmacao, "excluir_ok")
        self.assertEqual(hs.listar(), [])
        self.assertIn("0 de 10", self.textos(final))
        self.assertEqual(set(self.meta()) - chaves, {hs.CHAVE})  # Só a chave da função entrou no banco
        self.assertEqual(self.avisos(anotado)[0][1], True)


if __name__ == "__main__":
    unittest.main()
