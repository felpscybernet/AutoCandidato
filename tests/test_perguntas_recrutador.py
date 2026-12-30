"""Perguntas para o recrutador e sinais de alerta: o conteúdo dos 6 tipos de vaga (quantidades, campos, ids, tom e higiene), as caixinhas no banco do app (o limite de
8 perguntas, só “1” e “0” e nada digitado), a orientação por faixa de sinais, os textos para copiar, a janela escondida e a função no celular. Tudo local: pasta
temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import os
import re
import sqlite3
import tkinter
import unittest
from collections import Counter
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_perguntas_recrutador as celular_pr
import modules.celular_telas as celular
import modules.perguntas_recrutador as pr
import modules.perguntas_recrutador_gui as pr_gui
import modules.ui_tema as tema

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
MEUS_MODULOS = ("perguntas_recrutador", "perguntas_recrutador_gui", "celular_perguntas_recrutador")
PREFIXO_DOS_IDS = {"suporte": "sup_", "infra": "inf_", "dev": "dev_", "dados": "dad_", "seguranca": "seg_", "cloud": "cld_"}
EMPRESAS = ("google|microsoft|amazon|aws|azure|oracle|ibm|cisco|nubank|totvs|locaweb|linkedin|github|gitlab|facebook|whatsapp|telegram|zoom|slack|jira|docker|kubernetes|"
            "terraform|ansible|vmware|dell|lenovo|apple|samsung|intel|red hat|itil")


def fonte(nome):
    with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
        return arquivo.read()


def todas_as_perguntas():
    """Cada pergunta uma vez só: as de cada tipo de vaga e as 8 gerais."""
    return [q for p in pr.PERFIS for q in p.perguntas] + list(pr.PERGUNTAS_GERAIS)


def todos_os_sinais():
    return [s for p in pr.PERFIS for s in p.sinais] + list(pr.SINAIS_GERAIS)


def todos_os_textos():
    textos = [g.nome for g in pr.GRUPOS] + [pr.AVISO, pr.AVISO_CURTO, pr.AVISO_DECIFRADOR, pr.MENSAGEM_DO_LIMITE, *pr.ROTULOS.values()]
    textos += [x for p in pr.PERFIS for x in (p.nome, p.resumo)]
    textos += [x for q in todas_as_perguntas() for x in (q.texto, q.por_que, q.boa_resposta)]
    textos += [x for s in todos_os_sinais() for x in (s.observar, s.significa, s.como_perguntar)]
    return textos


class SemBanco(unittest.TestCase):
    """Base dos testes que não podem tocar no banco do app: se algum tocar, falha na hora (e nenhum arquivo de banco nasce na pasta dos testes)."""
    def setUp(self):
        patch = mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app"))
        self.addCleanup(patch.stop)
        patch.start()


class TestConteudo(SemBanco):
    def test_sao_seis_tipos_de_vaga_com_id_nome_emoji_e_resumo(self):
        self.assertEqual([p.id for p in pr.PERFIS], list(PREFIXO_DOS_IDS))
        self.assertEqual([p.nome for p in pr.PERFIS], ["Suporte e help desk (N1 e N2)", "Infraestrutura, redes e servidores", "Desenvolvimento de software", "Dados, BI e SQL",
                                                       "Segurança da informação", "Cloud, DevOps e SRE"])
        for p in pr.PERFIS:
            self.assertRegex(p.id, r"^[a-z0-9_]{1,30}$")
            self.assertRegex(p.emoji, r"^\S+$")
            self.assertGreater(len(p.resumo), 40, p.id)
            self.assertEqual(pr.perfil(p.id), p)
            self.assertEqual(pr.titulo(p.id), f"{p.emoji} {p.nome}")
        self.assertEqual(len({p.emoji for p in pr.PERFIS}), 6)

    def test_os_cinco_grupos_na_ordem_do_pedido(self):
        self.assertEqual([g.nome for g in pr.GRUPOS], ["A rotina e a equipe", "Ferramentas e tecnologias", "Crescimento e treinamento", "Processo seletivo e próximos passos",
                                                       "Remuneração e condições"])
        self.assertEqual(len({g.id for g in pr.GRUPOS}), 5)

    def test_cada_tipo_tem_de_14_a_16_perguntas_em_5_grupos_e_de_10_a_12_sinais(self):
        grupos = {g.id for g in pr.GRUPOS}
        for p in pr.PERFIS:
            self.assertTrue(14 <= len(p.perguntas) <= 16, p.id)
            self.assertTrue(10 <= len(p.sinais) <= 12, p.id)
            por_grupo = Counter(q.grupo for q in p.perguntas)
            self.assertEqual(set(por_grupo), grupos, p.id)
            self.assertGreaterEqual(min(por_grupo.values()), 2, p.id)  # Nenhum grupo fica quase vazio

    def test_as_8_perguntas_e_os_6_sinais_gerais_valem_para_todos_os_tipos(self):
        self.assertEqual(len(pr.PERGUNTAS_GERAIS), 8)
        self.assertEqual(len(pr.SINAIS_GERAIS), 6)
        self.assertEqual({q.grupo for q in pr.PERGUNTAS_GERAIS}, {g.id for g in pr.GRUPOS})
        for p in pr.PERFIS:
            self.assertEqual(len(pr.perguntas(p.id)), len(p.perguntas) + 8, p.id)
            self.assertEqual(len(pr.sinais(p.id)), len(p.sinais) + 6, p.id)

    def test_ids_unicos_no_formato_e_com_o_prefixo_do_tipo(self):
        ids = [q.id for q in todas_as_perguntas()] + [s.id for s in todos_os_sinais()]
        self.assertEqual(len(ids), len(set(ids)))  # Nem entre pergunta e sinal: a chave do banco já separa, mas a tela não pode confundir
        for i in ids:
            self.assertRegex(i, r"^[a-z0-9_]{1,40}$")
        for p in pr.PERFIS:
            for item in (*p.perguntas, *p.sinais):
                self.assertTrue(item.id.startswith(PREFIXO_DOS_IDS[p.id]), item.id)
        for item in (*pr.PERGUNTAS_GERAIS, *pr.SINAIS_GERAIS):
            self.assertTrue(item.id.startswith("ger_"), item.id)

    def test_nenhuma_pergunta_nem_sinal_repete_o_texto_de_outro(self):
        # No celular o texto é o rótulo da caixinha: dois iguais na mesma tela não dariam para tocar um só
        self.assertEqual(len({q.texto for q in todas_as_perguntas()}), len(todas_as_perguntas()))
        self.assertEqual(len({s.observar for s in todos_os_sinais()}), len(todos_os_sinais()))

    def test_todos_os_campos_preenchidos_e_do_tamanho_que_cabe_na_tela_e_no_celular(self):
        grupos = {g.id for g in pr.GRUPOS}
        for q in todas_as_perguntas():
            self.assertIn(q.grupo, grupos, q.id)
            for texto in (q.texto, q.por_que, q.boa_resposta):
                self.assertEqual(texto, " ".join(texto.split()), q.id)  # Sem espaço sobrando nem quebra de linha
            self.assertTrue(q.texto.endswith("?"), q.id)  # É uma frase pronta para dizer
            self.assertLessEqual(len(q.texto), 110, q.id)  # O rótulo da caixinha no celular é cortado em 120
            for texto in (q.por_que, q.boa_resposta):
                self.assertTrue(30 <= len(texto) <= 200 and texto.endswith("."), q.id)
        for s in todos_os_sinais():
            for texto in (s.observar, s.significa, s.como_perguntar):
                self.assertEqual(texto, " ".join(texto.split()), s.id)
            self.assertTrue(30 <= len(s.observar) <= 110 and s.observar.endswith("."), s.id)
            self.assertTrue(40 <= len(s.significa) <= 300 and s.significa.endswith("."), s.id)
            self.assertTrue(20 <= len(s.como_perguntar) <= 200 and "?" in s.como_perguntar, s.id)  # É uma pergunta pronta, feita com educação

    def test_os_sinais_dizem_pode_ser_e_nao_acusam_ninguem(self):
        for s in todos_os_sinais():
            self.assertTrue(any(h in s.significa.lower() for h in ("pode", "podem", "costuma", "costumam", "às vezes", "talvez")), s.id)
        acusacao = re.search(r"\b(golpe\w*|fraude\w*|mentir\w*|mentiros\w*|criminos\w*|ilegal\w*|enganar\w*|estelion\w*)\b", "\n".join(todos_os_textos()), re.I)
        self.assertIsNone(acusacao, acusacao and acusacao.group(0))

    def test_sem_empresa_preco_data_versao_endereco_ou_dado_pessoal(self):
        tudo = "\n".join(todos_os_textos() + [fonte(m) for m in MEUS_MODULOS])
        proibidos = ((r"\d{9,}", "número comprido (telefone ou documento)"), (r"\b5\.0\.\d+\b", "número de versão do app"), (r"[\w.+-]+@[\w-]+\.\w+", "e-mail"),
                     (r"https?://|www\.", "endereço de site"), (r"[A-Z]:\\", "pasta do computador"), (r"R\$|US\$|\d+\s*(reais|mil|k)\b", "preço"),
                     (r"\b(19|20)\d{2}\b", "ano"), (r"\b\d{1,2}/\d{1,2}\b", "data"),
                     (r"\b(janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)\b", "mês"), (rf"\b({EMPRESAS})\b", "empresa ou marca"))
        for padrao, nome in proibidos:
            achou = re.search(padrao, tudo, re.I)
            self.assertIsNone(achou, f"{nome}: {achou and achou.group(0)}")

    def test_os_avisos_dizem_o_que_o_pedido_manda(self):
        self.assertEqual(pr.LIMITE_ROTEIRO, 8)
        self.assertTrue(pr.AVISO.startswith(pr.AVISO_CURTO))
        self.assertIn("não prova de nada", pr.AVISO_CURTO)
        for trecho in ("sindicato", "profissional de direito do trabalho", "A decisão de aceitar ou não uma vaga é sempre sua"):
            self.assertIn(trecho, pr.AVISO)
        self.assertIn("Decifrar vaga de TI", pr.AVISO_DECIFRADOR)  # Esta função é para a conversa; ler o anúncio é da outra
        self.assertIn("8", pr.MENSAGEM_DO_LIMITE)
        self.assertIn("Desmarque", pr.MENSAGEM_DO_LIMITE)

    def test_perguntas_na_ordem_da_tela_por_grupo_com_as_do_tipo_antes_das_gerais(self):
        ordem = [g.id for g in pr.GRUPOS]
        for p in pr.PERFIS:
            lista = pr.perguntas(p.id)
            self.assertEqual({q.id for q in lista}, {q.id for q in (*p.perguntas, *pr.PERGUNTAS_GERAIS)})
            self.assertEqual([q.grupo for q in lista], sorted((q.grupo for q in lista), key=ordem.index), p.id)
            proprias = {q.id for q in p.perguntas}
            for g in pr.GRUPOS:
                do_grupo = pr.perguntas(p.id, g.id)
                self.assertEqual(do_grupo, [q for q in lista if q.grupo == g.id])
                flags = [q.id in proprias for q in do_grupo]
                self.assertEqual(flags, sorted(flags, reverse=True), (p.id, g.id))
            self.assertEqual(pr.sinais(p.id), [*p.sinais, *pr.SINAIS_GERAIS])

    def test_tipo_ou_grupo_que_nao_existe_e_erro_comum_mesmo_com_valor_estranho(self):
        for ruim in ("nao_existe", "", None, 5, ["suporte"], {"a": 1}):
            for funcao in (pr.perfil, pr.titulo, pr.perguntas, pr.sinais, pr.marcadas, pr.percebidos, pr.contagem, pr.texto_do_roteiro, pr.resumo_em_texto):
                with self.assertRaises(ValueError, msg=f"{funcao.__name__}({ruim!r})"):
                    funcao(ruim)
            with self.assertRaises(ValueError):
                pr.grupo(ruim)
        with self.assertRaises(ValueError):
            pr.perguntas("suporte", "nao_existe")

    def test_as_linhas_de_cada_pergunta_e_de_cada_sinal(self):
        q, s = pr.perguntas("dev")[0], pr.sinais("dev")[0]
        self.assertEqual(pr.linhas_da_pergunta(q), [("Por que perguntar:", q.por_que), ("Uma boa resposta parece:", q.boa_resposta)])
        self.assertEqual(pr.linhas_do_sinal(s), [("O que pode significar:", s.significa), ("Como perguntar sem soar mal:", s.como_perguntar)])


class TestMarcas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(pr.PREFIXO)}

    def marcar_oito(self, perfil="dev"):
        ids = [q.id for q in pr.perguntas(perfil)][:8]
        for i in ids:
            pr.marcar_pergunta(perfil, i, True)
        return ids

    def test_comeca_sem_nada_marcado(self):
        self.assertEqual((pr.marcadas("suporte"), pr.percebidos("suporte"), pr.contagem("suporte")), (set(), set(), (0, 0)))
        self.assertEqual(pr.resumo_em_texto("suporte"), "Nada marcado ainda")
        self.assertEqual(self.meta(), {})

    def test_marcar_e_desmarcar_uma_pergunta_devolve_a_contagem_e_guarda_um_ou_zero(self):
        self.assertEqual(pr.marcar_pergunta("suporte", "sup_volume", True), 1)
        self.assertEqual(pr.marcar_pergunta("suporte", "sup_niveis", True), 2)
        self.assertEqual(pr.marcadas("suporte"), {"sup_volume", "sup_niveis"})
        self.assertEqual(self.meta(), {f"{pr.PREFIXO}suporte:p:sup_volume": "1", f"{pr.PREFIXO}suporte:p:sup_niveis": "1"})
        self.assertEqual(pr.marcar_pergunta("suporte", "sup_volume", False), 1)
        self.assertEqual(pr.marcadas("suporte"), {"sup_niveis"})
        self.assertEqual(self.meta()[f"{pr.PREFIXO}suporte:p:sup_volume"], "0")

    def test_marcar_e_desmarcar_um_sinal(self):
        self.assertEqual(pr.marcar_sinal("cloud", "cld_chaves", True), 1)
        self.assertEqual(pr.marcar_sinal("cloud", "ger_pressa", True), 2)  # Sinal geral vale em qualquer tipo
        self.assertEqual(pr.percebidos("cloud"), {"cld_chaves", "ger_pressa"})
        self.assertEqual(pr.marcar_sinal("cloud", "cld_chaves", False), 1)
        self.assertEqual(pr.percebidos("cloud"), {"ger_pressa"})
        self.assertEqual(pr.marcadas("cloud"), set())  # Sinal e pergunta não se misturam
        self.assertEqual(self.meta(), {f"{pr.PREFIXO}cloud:s:cld_chaves": "0", f"{pr.PREFIXO}cloud:s:ger_pressa": "1"})

    def test_a_marca_de_uma_pergunta_geral_e_de_cada_tipo_de_vaga(self):
        pr.marcar_pergunta("suporte", "ger_dia", True)
        self.assertEqual((pr.marcadas("suporte"), pr.marcadas("infra")), ({"ger_dia"}, set()))
        pr.marcar_pergunta("infra", "ger_dia", True)
        pr.marcar_pergunta("suporte", "ger_dia", False)
        self.assertEqual((pr.marcadas("suporte"), pr.marcadas("infra")), (set(), {"ger_dia"}))

    def test_marcar_de_novo_o_que_ja_esta_marcado_nao_muda_nada(self):
        pr.marcar_pergunta("dados", "dad_fontes", True)
        self.assertEqual(pr.marcar_pergunta("dados", "dad_fontes", True), 1)
        self.assertEqual(pr.marcar_pergunta("dados", "dad_ferramentas", False), 1)  # Desmarcar o que nunca foi marcado também passa
        self.assertEqual(pr.marcadas("dados"), {"dad_fontes"})

    def test_a_nona_pergunta_levanta_o_limite_sem_gravar_nada(self):
        ids = self.marcar_oito()
        nona = next(q.id for q in pr.perguntas("dev") if q.id not in ids)
        antes = self.meta()
        with self.assertRaises(pr.LimiteDoRoteiro) as contexto:
            pr.marcar_pergunta("dev", nona, True)
        self.assertIsInstance(contexto.exception, ValueError)  # Quem trata ValueError já trata o limite
        self.assertEqual(str(contexto.exception), pr.MENSAGEM_DO_LIMITE)
        self.assertEqual((self.meta(), pr.marcadas("dev")), (antes, set(ids)))
        self.assertEqual(pr.marcar_pergunta("dev", ids[0], True), 8)  # Marcar de novo uma que já está no roteiro não é a nona
        self.assertEqual(pr.marcar_pergunta("dev", ids[0], False), 7)  # Desmarcar libera a vaga
        self.assertEqual(pr.marcar_pergunta("dev", nona, True), 8)
        with self.assertRaises(pr.LimiteDoRoteiro):
            pr.marcar_pergunta("dev", ids[0], True)

    def test_o_limite_vale_para_cada_tipo_de_vaga_e_nao_vale_para_sinais(self):
        self.marcar_oito("dev")
        self.assertEqual(pr.marcar_pergunta("dados", "dad_equipe", True), 1)  # Outro tipo de vaga tem o seu roteiro
        for s in pr.sinais("dev"):
            pr.marcar_sinal("dev", s.id, True)
        self.assertEqual(pr.contagem("dev"), (8, len(pr.sinais("dev"))))

    def test_o_limite_nunca_trava_quem_ja_tem_mais_de_oito_no_banco(self):
        for q in pr.perguntas("infra")[:10]:
            cand_db.meta_salvar(f"{pr.PREFIXO}infra:p:{q.id}", "1")
        self.assertEqual(len(pr.marcadas("infra")), 10)
        self.assertEqual(pr.marcar_pergunta("infra", pr.perguntas("infra")[0].id, True), 10)
        self.assertEqual(pr.marcar_pergunta("infra", pr.perguntas("infra")[0].id, False), 9)
        with self.assertRaises(pr.LimiteDoRoteiro):
            pr.marcar_pergunta("infra", pr.perguntas("infra")[12].id, True)

    def test_item_de_outro_tipo_ou_que_nao_existe_e_valor_que_nao_e_bool_dao_erro_e_nao_gravam(self):
        ruins_p = ("inf_escopo", "sup_faz_tudo", "nao_existe", "", None, 5, ["sup_volume"], {"sup_volume": 1})  # Pergunta de outro tipo, sinal no lugar de pergunta, lixo
        for ruim in ruins_p:
            with self.assertRaises(ValueError, msg=repr(ruim)):
                pr.marcar_pergunta("suporte", ruim, True)
        for ruim in ("sup_volume", "inf_sem_doc", "nao_existe", None, 7):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                pr.marcar_sinal("suporte", ruim, True)
        for ruim in (1, 0, "1", "sim", None, [], 1.0):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                pr.marcar_pergunta("suporte", "sup_volume", ruim)
            with self.assertRaises(ValueError, msg=repr(ruim)):
                pr.marcar_sinal("suporte", "sup_faz_tudo", ruim)
        for ruim in ("nao_existe", None, 3):
            with self.assertRaises(ValueError):
                pr.marcar_pergunta(ruim, "sup_volume", True)
        self.assertEqual(self.meta(), {})

    def test_valor_estranho_pergunta_que_nao_existe_mais_e_chave_parecida_nao_contam(self):
        marcas = {"suporte:p:sup_volume": "1", "suporte:p:sup_niveis": "talvez", "suporte:p:sup_local": "0", "suporte:p:pergunta_velha": "1", "suporte:p:sup_faz_tudo": "1",
                  "suporte:s:sup_faz_tudo": "1", "suporte:s:sup_volume": "1", "infra:p:sup_local": "1"}
        for chave, valor in marcas.items():
            cand_db.meta_salvar(pr.PREFIXO + chave, valor)
        cand_db.meta_salvar("perguntasXrecrutador:suporte:p:sup_local", "1")  # O "_" do LIKE do banco vale por qualquer letra: a chave parecida não pode contar
        self.assertEqual(pr.marcadas("suporte"), {"sup_volume"})
        self.assertEqual(pr.percebidos("suporte"), {"sup_faz_tudo"})
        self.assertEqual((pr.marcadas("infra"), pr.percebidos("infra")), (set(), set()))
        self.assertEqual(pr.contagem("suporte"), (1, 1))

    def test_ler_nunca_grava(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco do app")):
            for p in pr.PERFIS:
                pr.perguntas(p.id), pr.sinais(p.id), pr.marcadas(p.id), pr.percebidos(p.id), pr.contagem(p.id), pr.resumo_em_texto(p.id)
                pr.texto_do_roteiro(p.id), pr.texto_dos_sinais(p.id)
            pr.orientacao(5)

    def test_so_as_caixinhas_ficam_no_banco_nunca_o_texto(self):
        self.marcar_oito("seguranca")
        for s in pr.sinais("seguranca")[:3]:
            pr.marcar_sinal("seguranca", s.id, True)
        pr.texto_do_roteiro("seguranca"), pr.texto_dos_sinais("seguranca")
        meta = self.meta()
        self.assertEqual(len(meta), 11)
        for chave, valor in meta.items():
            self.assertRegex(chave, r"^perguntas_recrutador:[a-z]+:[ps]:[a-z0-9_]+$")
            self.assertIn(valor, ("1", "0"))
        with cand_db._conexao() as con:
            tudo = " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta"))
        for q in pr.perguntas("seguranca"):
            self.assertNotIn(q.texto, tudo)

    def test_o_resumo_conta_perguntas_e_sinais_com_o_plural_certo(self):
        pr.marcar_pergunta("dev", "dev_metodo", True)
        self.assertEqual(pr.resumo_em_texto("dev"), "1 de 8 perguntas no roteiro")
        pr.marcar_sinal("dev", "dev_legado", True)
        self.assertEqual(pr.resumo_em_texto("dev"), "1 de 8 perguntas no roteiro · 1 sinal percebido")
        pr.marcar_sinal("dev", "dev_sozinho", True)
        self.assertEqual(pr.resumo_em_texto("dev"), "1 de 8 perguntas no roteiro · 2 sinais percebidos")
        pr.marcar_pergunta("dev", "dev_metodo", False)
        self.assertEqual(pr.resumo_em_texto("dev"), "2 sinais percebidos")


class TestOrientacao(SemBanco):
    def test_zero_nada_um_e_dois_perguntar_tres_ou_mais_pesar(self):
        niveis = {n: pr.orientacao(n).nivel for n in (0, 1, 2, 3, 4, 10, 17, 50)}
        self.assertEqual(niveis, {0: "nada", 1: "perguntar", 2: "perguntar", 3: "pesar", 4: "pesar", 10: "pesar", 17: "pesar", 50: "pesar"})
        self.assertEqual(len({pr.orientacao(n).titulo for n in (0, 1, 3)}), 3)
        self.assertEqual(pr.orientacao(2), pr.orientacao(1))
        self.assertEqual(pr.orientacao(3), pr.orientacao(30))

    def test_o_texto_de_cada_faixa_diz_o_que_fazer_e_deixa_a_decisao_com_a_pessoa(self):
        self.assertIn("Nada a fazer", pr.orientacao(0).titulo)
        self.assertIn("por escrito", pr.orientacao(1).texto)
        for trecho in ("alguém de confiança", "por escrito", "A decisão é sua", "não é prova de nada"):
            self.assertIn(trecho, pr.orientacao(3).texto)
        for n in (0, 1, 3):
            self.assertEqual(pr.orientacao(n).texto, " ".join(pr.orientacao(n).texto.split()))

    def test_quantidade_invalida_e_erro_comum(self):
        for ruim in (-1, 1.5, 2.0, "2", None, True, [], {}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                pr.orientacao(ruim)


class TestTextos(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_sem_marcas_os_dois_textos_ficam_vazios(self):
        self.assertEqual((pr.texto_do_roteiro("dev"), pr.texto_dos_sinais("dev")), ("", ""))
        pr.marcar_pergunta("dev", "dev_metodo", True)
        pr.marcar_pergunta("dev", "dev_metodo", False)
        self.assertEqual(pr.texto_do_roteiro("dev"), "")

    def test_o_roteiro_sai_numerado_na_ordem_da_tela_e_so_com_as_perguntas_marcadas(self):
        escolhidas = {"sup_sistema", "ger_dia", "sup_local", "sup_escala"}
        for i in ("sup_sistema", "ger_dia", "sup_local", "sup_escala"):  # Marcadas fora de ordem
            pr.marcar_pergunta("suporte", i, True)
        ordem = [q for q in pr.perguntas("suporte") if q.id in escolhidas]
        self.assertEqual([q.id for q in ordem], ["sup_local", "ger_dia", "sup_sistema", "sup_escala"])  # Por grupo; no grupo, a do tipo de vaga antes da geral
        texto = pr.texto_do_roteiro("suporte")
        self.assertEqual(texto, "Perguntas para o recrutador — Suporte e help desk (N1 e N2)\n" + "\n".join(f"{n}. {q.texto}" for n, q in enumerate(ordem, 1)))
        for q in ordem:
            self.assertNotIn(q.por_que, texto)  # O roteiro leva só o que se diz; o porquê fica para a pessoa
        self.assertNotIn("sup_volume", texto)

    def test_o_texto_dos_sinais_traz_o_que_pode_significar_como_perguntar_e_a_orientacao(self):
        sinais = pr.sinais("dev")
        pr.marcar_sinal("dev", sinais[1].id, True)
        texto = pr.texto_dos_sinais("dev")
        for trecho in ("Sinais que percebi — Desenvolvimento de software", pr.AVISO_CURTO, f"1. {sinais[1].observar}", f"{pr.ROTULOS['significa']} {sinais[1].significa}",
                       f"{pr.ROTULOS['como']} {sinais[1].como_perguntar}", f"Orientação: {pr.orientacao(1).titulo}. {pr.orientacao(1).texto}"):
            self.assertIn(trecho, texto)
        for s in sinais[:5]:
            pr.marcar_sinal("dev", s.id, True)
        texto = pr.texto_dos_sinais("dev")
        self.assertIn("5. ", texto)
        self.assertNotIn("6. ", texto)
        self.assertIn(f"Orientação: {pr.orientacao(5).titulo}.", texto)
        self.assertLess(texto.index(sinais[0].observar), texto.index(sinais[1].observar))  # Na ordem da tela, não na ordem em que foram marcados

    def test_tudo_marcado_cabe_na_copia_do_celular(self):
        for p in pr.PERFIS:
            for i in [q.id for q in pr.perguntas(p.id)][:8]:
                pr.marcar_pergunta(p.id, i, True)
            for s in pr.sinais(p.id):
                pr.marcar_sinal(p.id, s.id, True)
            self.assertLessEqual(len(pr.texto_do_roteiro(p.id)), 2000, p.id)
            self.assertLessEqual(len(pr.texto_dos_sinais(p.id)), celular.MAX_COPIA, p.id)
            self.assertEqual(pr.texto_do_roteiro(p.id).count("\n"), 8)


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
        logica, doc_logica = self.imports("perguntas_recrutador")
        celular_, doc_celular = self.imports("celular_perguntas_recrutador")
        tela, doc_tela = self.imports("perguntas_recrutador_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas"})
        self.assertLessEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.perguntas_recrutador"})
        self.assertLessEqual({i for i in tela if i.startswith("modules")}, {"modules.utils", "modules.perguntas_recrutador", "modules.ui_tema"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(pr_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(pr_gui.abrir).bind(None, None)

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_da_lista(self):
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte("novas_funcoes_gui"), re.M)
        emoji = celular_pr.TITULO.split()[0]
        self.assertEqual(emoji, "🙋")
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        outros = [m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_perguntas_recrutador.py"]
        for nome in outros:
            achou = re.search(r'^TITULO = "(\S+) ', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != emoji, nome)  # Nenhum outro adaptador do celular usa o mesmo emoji
        self.assertEqual(len({p.emoji for p in pr.PERFIS} | {emoji}), 7)  # Os emojis dos tipos de vaga também não repetem o da função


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
        refs = pr_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(pr.PREFIXO)}

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def rotulos(self, lista):
        """Os textos de todos os rótulos que estão dentro de uma lista rolável."""
        achados, pilha = [], [lista]
        while pilha:
            widget = pilha.pop()
            pilha += widget.winfo_children()
            if isinstance(widget, ctk.CTkLabel):
                achados.append(widget.cget("text"))
        return achados

    # --- A janela e os tipos de vaga ---
    def test_abre_escondida_com_os_seis_tipos_as_duas_abas_e_o_primeiro_tipo(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), celular_pr.TITULO)
        self.assertEqual(refs["abas"].get(), "Perguntas")
        for nome in ("Perguntas", "Sinais de alerta"):
            refs["abas"].tab(nome)  # Não existe aba com outro nome: daria erro
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertEqual(list(refs["botoes"]), [p.id for p in pr.PERFIS])
        for p in pr.PERFIS:
            self.assertEqual(refs["botoes"][p.id].cget("text"), pr.titulo(p.id))
            self.assertEqual(refs["resumos"][p.id].cget("text"), "Nada marcado ainda")
        self.assertEqual(refs["estado"]["perfil"], "suporte")
        self.assertEqual(refs["titulo"].cget("text"), pr.titulo("suporte"))
        self.assertEqual(refs["descricao"].cget("text"), pr.perfil("suporte").resumo)
        self.assertEqual(refs["contador"].cget("text"), "Meu roteiro: 0 de 8 perguntas")
        self.assertEqual(refs["barra"].get(), 0)
        self.assertEqual(refs["contador_sinais"].cget("text"), "Sinais percebidos: 0")
        self.assertEqual(refs["orientacao_titulo"].cget("text"), pr.orientacao(0).titulo)
        self.assertEqual(refs["orientacao_titulo"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(list(refs["caixas_perguntas"]), [q.id for q in pr.perguntas("suporte")])
        self.assertEqual(list(refs["caixas_sinais"]), [s.id for s in pr.sinais("suporte")])
        for caixa in refs["caixas_perguntas"].values():
            self.assertEqual((caixa.cget("text"), caixa.get()), ("Quero perguntar", 0))
        for caixa in refs["caixas_sinais"].values():
            self.assertEqual((caixa.cget("text"), caixa.get()), ("Percebi isto", 0))
        self.assertEqual(refs["mensagem"].cget("text"), "")
        notas = refs["notas"].get("1.0", "end")
        self.assertIn("Decifrar vaga de TI", notas)  # Diz que a outra função lê o anúncio
        self.assertIn("não prova de nada", notas)

    def test_abre_no_primeiro_tipo_que_ja_tem_marca_e_mostra_o_resumo_de_cada_um(self):
        pr.marcar_sinal("dados", "dad_manual", True)
        pr.marcar_pergunta("cloud", "ger_dia", True)
        pr.marcar_pergunta("cloud", "cld_equipe", True)
        refs = self.abrir()
        self.assertEqual(refs["estado"]["perfil"], "dados")  # Continua de onde parou
        self.assertEqual(refs["caixas_sinais"]["dad_manual"].get(), 1)
        self.assertEqual(refs["resumos"]["dados"].cget("text"), "1 sinal percebido")
        self.assertEqual(refs["resumos"]["cloud"].cget("text"), "2 de 8 perguntas no roteiro")
        self.assertEqual(refs["resumos"]["suporte"].cget("text"), "Nada marcado ainda")

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_de_cada_aba_cabe_na_janela_ate_com_tudo_marcado(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada aba pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        for i in list(refs["caixas_perguntas"])[:8]:
            refs["caixas_perguntas"][i].toggle()
        for i in list(refs["caixas_sinais"])[:4]:
            refs["caixas_sinais"][i].toggle()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        for nome in ("Perguntas", "Sinais de alerta"):
            self.assertLessEqual(refs["abas"].tab(nome).winfo_reqheight() / escala, 520, nome)  # A janela tem 700 e o título, as abas e o Fechar ocupam uns 150
        # À direita da lista de 290 e das margens sobram 622 dos 940: mais largo que isso ficaria cortado
        self.assertLessEqual(refs["abas"].winfo_reqwidth() / escala, 622)
        self.assertLessEqual(refs["dialogo"].winfo_reqheight() / escala, 700)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_trocar_de_tipo_refaz_as_listas_e_cada_tipo_guarda_as_suas_marcas(self):
        refs = self.abrir()
        for i in ("sup_volume", "ger_dia"):
            refs["caixas_perguntas"][i].toggle()
        refs["caixas_sinais"]["sup_sozinho"].toggle()
        refs["botoes"]["infra"].invoke()
        self.assertEqual(refs["estado"]["perfil"], "infra")
        self.assertEqual(refs["titulo"].cget("text"), pr.titulo("infra"))
        self.assertEqual(refs["descricao"].cget("text"), pr.perfil("infra").resumo)
        self.assertEqual(list(refs["caixas_perguntas"]), [q.id for q in pr.perguntas("infra")])
        self.assertEqual(list(refs["caixas_sinais"]), [s.id for s in pr.sinais("infra")])
        self.assertEqual(sum(c.get() for c in refs["caixas_perguntas"].values()) + sum(c.get() for c in refs["caixas_sinais"].values()), 0)  # A marca de um tipo não passa para o outro
        self.assertEqual(refs["contador"].cget("text"), "Meu roteiro: 0 de 8 perguntas")
        self.assertEqual(refs["contador_sinais"].cget("text"), "Sinais percebidos: 0")
        self.assertEqual(len(refs["lista_perguntas"].winfo_children()), 5 + len(pr.perguntas("infra")))  # Os 5 títulos de grupo e uma linha por pergunta: nada da lista anterior sobra
        self.assertEqual(len(refs["lista_sinais"].winfo_children()), 2 + len(pr.sinais("infra")))
        self.assertEqual(refs["botoes"]["infra"].cget("fg_color"), tema.cor_par("nav_ativo"))
        self.assertEqual(refs["botoes"]["suporte"].cget("fg_color"), "transparent")
        refs["botoes"]["suporte"].invoke()
        self.assertEqual(refs["caixas_perguntas"]["sup_volume"].get() + refs["caixas_perguntas"]["ger_dia"].get() + refs["caixas_sinais"]["sup_sozinho"].get(), 3)
        self.assertEqual(refs["contador"].cget("text"), "Meu roteiro: 2 de 8 perguntas")
        self.assertEqual(refs["resumos"]["suporte"].cget("text"), "2 de 8 perguntas no roteiro · 1 sinal percebido")
        self.assertEqual(refs["resumos"]["infra"].cget("text"), "Nada marcado ainda")

    def test_tipo_que_nao_existe_e_erro_e_nao_muda_a_janela(self):
        refs = self.abrir()
        for ruim in ("nao_existe", None, 3):
            with self.assertRaises(ValueError):
                refs["selecionar"](ruim)
        self.assertEqual(refs["estado"]["perfil"], "suporte")
        self.assertEqual(list(refs["caixas_perguntas"]), [q.id for q in pr.perguntas("suporte")])

    def test_cada_pergunta_e_cada_sinal_aparecem_com_o_porque_e_a_boa_resposta(self):
        refs = self.abrir()
        for perfil_id in ("suporte", "cloud"):
            refs["selecionar"](perfil_id)
            textos = self.rotulos(refs["lista_perguntas"])
            for g in pr.GRUPOS:
                self.assertIn(g.nome, textos)
            for q in pr.perguntas(perfil_id):
                for esperado in (q.texto, f"{pr.ROTULOS['por_que']} {q.por_que}", f"{pr.ROTULOS['boa']} {q.boa_resposta}"):
                    self.assertIn(esperado, textos, q.id)
            textos = self.rotulos(refs["lista_sinais"])
            for s in pr.sinais(perfil_id):
                for esperado in (s.observar, f"{pr.ROTULOS['significa']} {s.significa}", f"{pr.ROTULOS['como']} {s.como_perguntar}"):
                    self.assertIn(esperado, textos, s.id)
            self.assertIn("Neste tipo de vaga", textos)
            self.assertIn("Em qualquer vaga", textos)

    # --- As caixinhas ---
    def test_marcar_uma_pergunta_guarda_no_banco_e_atualiza_o_contador_a_barra_e_o_resumo(self):
        refs = self.abrir()
        refs["caixas_perguntas"]["sup_volume"].toggle()
        self.assertEqual(refs["contador"].cget("text"), "Meu roteiro: 1 de 8 perguntas")
        self.assertEqual(refs["barra"].get(), 1 / 8)
        self.assertEqual(refs["resumos"]["suporte"].cget("text"), "1 de 8 perguntas no roteiro")
        self.assertEqual(pr.marcadas("suporte"), {"sup_volume"})
        self.assertEqual(self.meta(), {f"{pr.PREFIXO}suporte:p:sup_volume": "1"})
        refs["caixas_perguntas"]["sup_volume"].toggle()
        self.assertEqual(refs["contador"].cget("text"), "Meu roteiro: 0 de 8 perguntas")
        self.assertEqual(refs["barra"].get(), 0)
        self.assertEqual(refs["resumos"]["suporte"].cget("text"), "Nada marcado ainda")
        self.assertEqual(self.meta(), {f"{pr.PREFIXO}suporte:p:sup_volume": "0"})
        self.assertEqual(pr.marcadas("suporte"), set())

    def test_a_nona_pergunta_e_recusada_com_mensagem_gentil_e_a_caixinha_desmarca(self):
        refs = self.abrir()
        ids = list(refs["caixas_perguntas"])
        for i in ids[:8]:
            refs["caixas_perguntas"][i].toggle()
        self.assertEqual(refs["contador"].cget("text"), "Meu roteiro: 8 de 8 perguntas")
        self.assertEqual(refs["barra"].get(), 1)
        self.assertEqual(refs["mensagem"].cget("text"), "")
        refs["caixas_perguntas"][ids[8]].toggle()
        self.assertEqual(refs["caixas_perguntas"][ids[8]].get(), 0)  # A caixinha volta sozinha
        self.assertEqual(refs["mensagem"].cget("text"), pr.MENSAGEM_DO_LIMITE)
        self.assertEqual(refs["mensagem"].cget("text_color"), tema.cor_par("aviso"))  # É um aviso gentil, não um erro
        self.assertEqual(refs["contador"].cget("text"), "Meu roteiro: 8 de 8 perguntas")
        self.assertEqual(pr.marcadas("suporte"), set(ids[:8]))
        self.assertNotIn(f"{pr.PREFIXO}suporte:p:{ids[8]}", self.meta())
        refs["caixas_perguntas"][ids[0]].toggle()  # Desmarcar uma libera a vaga e limpa a mensagem
        self.assertEqual(refs["mensagem"].cget("text"), "")
        refs["caixas_perguntas"][ids[8]].toggle()
        self.assertEqual(refs["caixas_perguntas"][ids[8]].get(), 1)
        self.assertEqual(len(pr.marcadas("suporte")), 8)

    def test_marcar_sinais_muda_o_contador_a_orientacao_e_a_cor_por_faixa(self):
        refs = self.abrir()
        sinais = list(refs["caixas_sinais"])
        for quantos, cor in ((1, "aviso"), (2, "aviso"), (3, "erro"), (4, "erro")):
            refs["caixas_sinais"][sinais[quantos - 1]].toggle()
            o = pr.orientacao(quantos)
            self.assertEqual(refs["contador_sinais"].cget("text"), f"Sinais percebidos: {quantos}")
            self.assertEqual((refs["orientacao_titulo"].cget("text"), refs["orientacao_texto"].cget("text")), (o.titulo, o.texto))
            self.assertEqual(refs["orientacao_titulo"].cget("text_color"), tema.cor_par(cor), quantos)
        for quantos, cor in ((3, "erro"), (2, "aviso"), (1, "aviso"), (0, "sucesso")):
            refs["caixas_sinais"][sinais[quantos]].toggle()  # Desmarca do último para o primeiro
            self.assertEqual(refs["orientacao_titulo"].cget("text"), pr.orientacao(quantos).titulo)
            self.assertEqual(refs["orientacao_titulo"].cget("text_color"), tema.cor_par(cor), quantos)
        self.assertEqual(pr.percebidos("suporte"), set())
        self.assertEqual(refs["resumos"]["suporte"].cget("text"), "Nada marcado ainda")

    def test_se_o_banco_falhar_a_caixinha_volta_e_a_janela_avisa_sem_o_texto_no_registro(self):
        refs = self.abrir()
        refs["caixas_perguntas"]["sup_volume"].toggle()  # Esta fica guardada
        with mock.patch.object(cand_db, "meta_salvar", side_effect=sqlite3.OperationalError("database is locked")), mock.patch.object(pr_gui, "print_log") as registro:
            refs["caixas_perguntas"]["sup_niveis"].toggle()  # Tenta marcar
            self.assertEqual(refs["caixas_perguntas"]["sup_niveis"].get(), 0)
            refs["caixas_perguntas"]["sup_volume"].toggle()  # Tenta desmarcar
            self.assertEqual(refs["caixas_perguntas"]["sup_volume"].get(), 1)
            refs["caixas_sinais"]["sup_sozinho"].toggle()
            self.assertEqual(refs["caixas_sinais"]["sup_sozinho"].get(), 0)
        self.assertIn("Não consegui guardar a marca agora", refs["mensagem"].cget("text"))
        self.assertEqual(refs["mensagem"].cget("text_color"), tema.cor_par("erro"))
        self.assertEqual(pr.marcadas("suporte"), {"sup_volume"})
        self.assertEqual(pr.percebidos("suporte"), set())
        self.assertEqual(refs["contador"].cget("text"), "Meu roteiro: 1 de 8 perguntas")
        self.assertEqual(registro.call_count, 3)
        for chamada in registro.call_args_list:
            for q in pr.perguntas("suporte"):
                self.assertNotIn(q.texto, chamada.args[0])

    # --- Copiar ---
    def test_copiar_o_roteiro_leva_as_perguntas_marcadas_para_a_area_de_transferencia(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        for i in ("sup_sistema", "ger_dia"):
            refs["caixas_perguntas"][i].toggle()
        self.assertTrue(refs["copiar_roteiro"]())
        limpar.assert_called_once_with()
        anexar.assert_called_once_with(pr.texto_do_roteiro("suporte"))
        self.assertIn("Roteiro copiado", refs["mensagem"].cget("text"))
        self.assertEqual(refs["mensagem"].cget("text_color"), tema.cor_par("sucesso"))
        refs["botao_copiar_roteiro"].invoke()  # O botão chama a mesma função
        self.assertEqual(anexar.call_count, 2)

    def test_copiar_os_sinais_leva_os_sinais_percebidos_e_a_orientacao(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        for i in list(refs["caixas_sinais"])[:3]:
            refs["caixas_sinais"][i].toggle()
        self.assertTrue(refs["copiar_sinais"]())
        limpar.assert_called_once_with()
        texto = anexar.call_args.args[0]
        self.assertEqual(texto, pr.texto_dos_sinais("suporte"))
        self.assertIn(pr.orientacao(3).titulo, texto)
        self.assertIn("Sinais copiados", refs["mensagem"].cget("text"))
        refs["botao_copiar_sinais"].invoke()
        self.assertEqual(anexar.call_count, 2)

    def test_copiar_sem_nada_marcado_avisa_e_nao_copia(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        self.assertFalse(refs["copiar_roteiro"]())
        self.assertIn("Marque pelo menos uma pergunta", refs["mensagem"].cget("text"))
        self.assertFalse(refs["copiar_sinais"]())
        self.assertIn("Marque pelo menos um sinal", refs["mensagem"].cget("text"))
        self.assertEqual(refs["mensagem"].cget("text_color"), tema.cor_par("aviso"))
        limpar.assert_not_called()
        anexar.assert_not_called()

    def test_o_banco_so_recebe_as_caixinhas_nunca_o_que_foi_copiado(self):
        self.copiando()
        refs = self.abrir()
        refs["caixas_perguntas"]["sup_volume"].toggle()
        refs["caixas_sinais"]["sup_sozinho"].toggle()
        refs["copiar_roteiro"]()
        refs["copiar_sinais"]()
        refs["selecionar"]("dev")
        self.assertEqual(self.meta(), {f"{pr.PREFIXO}suporte:p:sup_volume": "1", f"{pr.PREFIXO}suporte:s:sup_sozinho": "1"})
        with cand_db._conexao() as con:
            tudo = " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta"))
        self.assertNotIn(pr.perguntas("suporte")[0].texto, tudo)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def tela(self, acao="abrir", dados=None, campos=None):
        """A tela como a página do celular a receberia: depois da conferência do motor (limite de blocos, ações e nomes de campo)."""
        if acao == "abrir":
            return celular.validar(celular_pr.abrir())
        return celular.validar(celular_pr.agir(acao, dados or {}, campos or {}))

    def itens(self, tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))

    def avisos(self, tela):
        return [(b["texto"], b["ok"]) for b in tela["blocos"] if b["t"] == "aviso"]

    def copias(self, tela):
        return {b["rotulo"]: b["texto"] for b in tela["blocos"] if b["t"] == "copiar"}

    def marcas(self, tela):
        return [b for b in tela["blocos"] if b["t"] == "marca"]

    def botoes(self, tela):
        return [(b["rotulo"], b["acao"], b["dados"]) for b in tela["blocos"] if b["t"] == "botao"]

    def marcar(self, tela, rotulo, marcada=True):
        """Toca numa caixinha como a página faz: manda a ação dela com os dados dela e a marcação (`marcada`) dentro."""
        achadas = [b for b in self.marcas(tela) if b["rotulo"] == rotulo]
        self.assertEqual(len(achadas), 1, rotulo)
        return self.tela(achadas[0]["acao"], {**achadas[0]["dados"], "marcada": marcada})

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(pr.PREFIXO)}

    def test_identidade_e_resumo_da_funcao(self):
        self.assertEqual(celular_pr.ID, "perguntas_recrutador")
        self.assertRegex(celular_pr.ID, r"^[a-z0-9_]+$")
        self.assertEqual(celular_pr.TITULO, "🙋 Perguntas para o recrutador")
        self.assertGreaterEqual(len(celular_pr.RESUMO), 25)
        self.assertTrue(celular_pr.RESUMO.endswith("."))
        self.assertNotIn("Novo na", celular_pr.RESUMO + celular_pr.TITULO)
        self.assertEqual(celular_pr.abrir()["titulo"], celular_pr.TITULO)

    def test_a_lista_mostra_os_seis_tipos_com_o_resumo_das_marcas_e_os_avisos(self):
        tela = self.tela()
        tipos = [i for i in self.itens(tela) if i["acao"] == "perfil"]
        self.assertEqual([(i["rotulo"], i["dados"]) for i in tipos], [(pr.titulo(p.id), {"p": p.id}) for p in pr.PERFIS])
        for i, p in zip(tipos, pr.PERFIS):
            self.assertEqual(i["detalhe"], f"Nada marcado ainda. {p.resumo}")
        self.assertIn(pr.AVISO, self.textos(tela))
        self.assertIn("Decifrar vaga de TI", self.textos(tela))
        self.assertFalse(tela["manter"])
        pr.marcar_pergunta("dev", "dev_metodo", True)
        pr.marcar_sinal("dev", "dev_legado", True)
        dev = next(i for i in self.itens(self.tela()) if i["dados"] == {"p": "dev"})
        self.assertTrue(dev["detalhe"].startswith("1 de 8 perguntas no roteiro · 1 sinal percebido. "))

    def test_o_tipo_mostra_os_grupos_com_a_contagem_os_sinais_e_so_copia_o_que_tem_marca(self):
        tela = self.tela("perfil", {"p": "suporte"})
        grupos = [i for i in self.itens(tela) if i["acao"] == "grupo"]
        self.assertEqual([(i["rotulo"], i["dados"]) for i in grupos], [(g.nome, {"p": "suporte", "g": g.id}) for g in pr.GRUPOS])
        self.assertEqual([i["detalhe"] for i in grupos], [f"0 de {len(pr.perguntas('suporte', g.id))} marcadas" for g in pr.GRUPOS])
        sinais = [i for i in self.itens(tela) if i["acao"] == "sinais"]
        self.assertEqual([(i["rotulo"], i["dados"], i["detalhe"]) for i in sinais], [("🚩 Sinais de alerta", {"p": "suporte"}, f"0 percebido(s) de {len(pr.sinais('suporte'))}")])
        self.assertEqual(self.copias(tela), {})
        self.assertEqual(self.botoes(tela), [("← Tipos de vaga", "abrir", {})])
        self.assertIn(pr.perfil("suporte").resumo, self.textos(tela))
        pr.marcar_pergunta("suporte", "sup_base", True)
        pr.marcar_sinal("suporte", "sup_sozinho", True)
        nova = self.tela("perfil", {"p": "suporte"})
        self.assertEqual(self.copias(nova), {"📋 Copiar meu roteiro": pr.texto_do_roteiro("suporte"), "📋 Copiar sinais percebidos": pr.texto_dos_sinais("suporte")})
        detalhes = {i["rotulo"]: i["detalhe"] for i in self.itens(nova)}
        self.assertEqual(detalhes["Crescimento e treinamento"], f"1 de {len(pr.perguntas('suporte', 'crescimento'))} marcadas")
        self.assertIn("1 percebido(s) de", detalhes["🚩 Sinais de alerta"])
        self.assertIn("Meu roteiro: 1 de 8 perguntas. Sinais percebidos: 1.", self.textos(nova))

    def test_o_grupo_mostra_cada_pergunta_com_caixinha_o_porque_e_a_boa_resposta(self):
        tela = self.tela("grupo", {"p": "infra", "g": "ferramentas"})
        perguntas = pr.perguntas("infra", "ferramentas")
        self.assertEqual([(b["rotulo"], b["acao"], b["dados"], b["marcado"]) for b in self.marcas(tela)],
                         [(q.texto, "marcar", {"p": "infra", "g": "ferramentas", "q": q.id}, False) for q in perguntas])
        texto = self.textos(tela)
        for q in perguntas:
            self.assertIn(f"{pr.ROTULOS['por_que']} {q.por_que}\n{pr.ROTULOS['boa']} {q.boa_resposta}", texto)
        self.assertIn("Ferramentas e tecnologias", texto)
        self.assertIn("Meu roteiro: 0 de 8 perguntas.", texto)
        self.assertEqual(self.copias(tela), {})
        self.assertEqual(self.botoes(tela), [("← Infraestrutura, redes e servidores", "perfil", {"p": "infra"})])
        self.assertFalse(tela["manter"])

    def test_marcar_grava_na_hora_a_tela_fica_na_altura_do_toque_e_o_roteiro_pode_ser_copiado(self):
        tela = self.tela("grupo", {"p": "dados", "g": "rotina"})
        q = pr.perguntas("dados", "rotina")[1]
        nova = self.marcar(tela, q.texto)
        self.assertTrue(nova["manter"])
        self.assertEqual({b["rotulo"] for b in self.marcas(nova) if b["marcado"]}, {q.texto})
        self.assertEqual(pr.marcadas("dados"), {q.id})
        self.assertEqual(self.meta(), {f"{pr.PREFIXO}dados:p:{q.id}": "1"})
        self.assertEqual(self.copias(nova), {"📋 Copiar meu roteiro": f"Perguntas para o recrutador — Dados, BI e SQL\n1. {q.texto}"})
        self.assertIn("Meu roteiro: 1 de 8 perguntas.", self.textos(nova))
        desmarcada = self.marcar(nova, q.texto, False)
        self.assertEqual(self.meta(), {f"{pr.PREFIXO}dados:p:{q.id}": "0"})
        self.assertEqual((self.copias(desmarcada), [b for b in self.marcas(desmarcada) if b["marcado"]]), ({}, []))

    def test_a_nona_pergunta_mostra_o_aviso_logo_abaixo_dela_e_nao_grava(self):
        ids = [q.id for q in pr.perguntas("cloud")][:8]
        for i in ids:
            pr.marcar_pergunta("cloud", i, True)
        nona = next(q for q in pr.perguntas("cloud") if q.id not in ids)
        antes = self.meta()
        nova = self.marcar(self.tela("grupo", {"p": "cloud", "g": nona.grupo}), nona.texto)
        self.assertTrue(nova["manter"])  # A página fica onde a pessoa tocou, e o aviso aparece ali
        blocos = nova["blocos"]
        posicao = next(n for n, b in enumerate(blocos) if b["t"] == "marca" and b["rotulo"] == nona.texto)
        self.assertFalse(blocos[posicao]["marcado"])
        self.assertEqual((blocos[posicao + 1]["t"], blocos[posicao + 2]["t"], blocos[posicao + 2]["texto"], blocos[posicao + 2]["ok"]), ("texto", "aviso", pr.MENSAGEM_DO_LIMITE, False))
        self.assertEqual(self.avisos(nova), [(pr.MENSAGEM_DO_LIMITE, False)])
        self.assertEqual((self.meta(), pr.marcadas("cloud")), (antes, set(ids)))
        livre = self.marcar(nova, next(b["rotulo"] for b in self.marcas(nova) if b["marcado"]), False)  # Desmarcar uma libera a vaga e tira o aviso
        self.assertEqual(self.avisos(livre), [])
        self.assertTrue(next(b for b in self.marcas(self.marcar(livre, nona.texto)) if b["rotulo"] == nona.texto)["marcado"])

    def test_os_sinais_marcam_mostram_a_orientacao_e_copiam(self):
        tela = self.tela("sinais", {"p": "seguranca"})
        sinais = pr.sinais("seguranca")
        self.assertEqual([b["rotulo"] for b in self.marcas(tela)], [s.observar for s in sinais])
        self.assertTrue(all(b["acao"] == "percebi" and set(b["dados"]) == {"p", "s"} and not b["marcado"] for b in self.marcas(tela)))
        self.assertFalse(tela["manter"])
        texto = self.textos(tela)
        for esperado in (pr.AVISO_CURTO, "Sinais percebidos: 0", pr.orientacao(0).titulo, "Neste tipo de vaga", "Em qualquer vaga"):
            self.assertIn(esperado, texto)
        for s in sinais:
            self.assertIn(f"{pr.ROTULOS['significa']} {s.significa}\n{pr.ROTULOS['como']} {s.como_perguntar}", texto)
        self.assertEqual((self.avisos(tela), self.copias(tela)), ([(pr.orientacao(0).texto, True)], {}))
        for quantos, ok in ((1, True), (2, True), (3, False)):
            tela = self.marcar(tela, sinais[quantos - 1].observar)
            o = pr.orientacao(quantos)
            self.assertTrue(tela["manter"])
            self.assertIn(f"Sinais percebidos: {quantos}", self.textos(tela))
            self.assertIn(o.titulo, self.textos(tela))
            self.assertEqual(self.avisos(tela), [(o.texto, ok)])
            self.assertEqual(self.copias(tela), {"📋 Copiar sinais percebidos": pr.texto_dos_sinais("seguranca")})
        self.assertEqual(pr.percebidos("seguranca"), {s.id for s in sinais[:3]})
        self.assertEqual(self.botoes(tela), [("← Segurança da informação", "perfil", {"p": "seguranca"})])

    def test_as_marcas_do_celular_e_as_do_pc_sao_as_mesmas(self):
        q = pr.perguntas("dev", "processo")[0]
        pr.marcar_pergunta("dev", q.id, True)  # Marcada pelo PC
        self.assertEqual([b["marcado"] for b in self.marcas(self.tela("grupo", {"p": "dev", "g": "processo"}))][0], True)
        self.marcar(self.tela("sinais", {"p": "dev"}), pr.sinais("dev")[2].observar)  # Marcada pelo celular
        self.assertEqual(pr.percebidos("dev"), {pr.sinais("dev")[2].id})
        self.assertEqual(pr.resumo_em_texto("dev"), "1 de 8 perguntas no roteiro · 1 sinal percebido")

    def test_dados_que_nao_servem_dao_erro_e_nao_gravam_nada(self):
        base = {"p": "suporte", "g": "rotina", "q": "sup_volume", "marcada": True}
        completos = {**base, "s": "sup_faz_tudo"}  # Com o tipo certo, cada uma destas ações aceitaria os dados: o erro abaixo vem só do tipo de vaga
        for acao in ("perfil", "grupo", "sinais", "marcar", "percebi"):
            with self.assertRaises(ValueError, msg=acao):
                celular_pr.agir(acao, {k: v for k, v in completos.items() if k != "p"}, {})
            for ruim in ("nao_existe", None, 5, ["suporte"], {"a": 1}):
                with self.assertRaises(ValueError, msg=f"{acao} {ruim}"):
                    celular_pr.agir(acao, {**completos, "p": ruim}, {})
        for ruim in ({"g": "nao_existe"}, {"g": None}, {"g": 3}):
            with self.assertRaises(ValueError, msg=str(ruim)):
                celular_pr.agir("grupo", {"p": "suporte", **ruim}, {})
        for ruim in ({"q": "inf_escopo"}, {"q": "sup_sistema"}, {"q": "sup_faz_tudo"}, {"q": None}, {"q": 7}, {"q": ["sup_volume"]}, {"g": "nao_existe"}, {"g": "processo"}):
            with self.assertRaises(ValueError, msg=str(ruim)):  # Pergunta de outro tipo, de outro grupo, que é sinal ou que não é texto
                celular_pr.agir("marcar", {**base, **ruim}, {})
        for ruim in (1, 0, "1", "sim", None, [], 1.0):
            with self.assertRaises(ValueError, msg=repr(ruim)):  # A caixinha manda verdadeiro ou falso e mais nada
                celular_pr.agir("marcar", {**base, "marcada": ruim}, {})
            with self.assertRaises(ValueError, msg=repr(ruim)):
                celular_pr.agir("percebi", {"p": "suporte", "s": "sup_faz_tudo", "marcada": ruim}, {})
        with self.assertRaises(ValueError):
            celular_pr.agir("marcar", {k: v for k, v in base.items() if k != "marcada"}, {})
        for ruim in ("sup_volume", "inf_sem_doc", "nao_existe", None, 4):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                celular_pr.agir("percebi", {"p": "suporte", "s": ruim, "marcada": True}, {})
        self.assertEqual(self.meta(), {})

    def test_acao_desconhecida_volta_para_a_lista_e_o_que_vem_nos_campos_nao_importa(self):
        self.assertEqual(self.tela("qualquer", {}), self.tela())
        self.assertEqual(self.tela("qualquer", {"p": "dev"}, {"x": "texto"}), self.tela())
        self.assertEqual(self.tela("perfil", {"p": "dev"}, {"x": "y" * 9000}), self.tela("perfil", {"p": "dev"}))

    def test_cada_tela_passa_pela_conferencia_do_motor_sem_corte_nem_excesso_mesmo_com_tudo_marcado(self):
        for p in pr.PERFIS:
            for i in [q.id for q in pr.perguntas(p.id)][:8]:
                pr.marcar_pergunta(p.id, i, True)
            for s in pr.sinais(p.id):
                pr.marcar_sinal(p.id, s.id, True)
            telas = [celular_pr.agir("perfil", {"p": p.id}, {}), celular_pr.agir("sinais", {"p": p.id}, {}),
                     *[celular_pr.agir("grupo", {"p": p.id, "g": g.id}, {}) for g in pr.GRUPOS]]
            for tela in telas:
                self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS, p.id)
                for b in tela["blocos"]:
                    if b["t"] in ("texto", "secao", "aviso"):
                        self.assertLessEqual(len(b["texto"]), celular.MAX_TEXTO)
                    if b["t"] == "copiar":
                        self.assertLessEqual(len(b["texto"]), celular.MAX_COPIA)
                    if "rotulo" in b:
                        self.assertLessEqual(len(b["rotulo"]), celular.MAX_ROTULO, b["rotulo"])
                    for i in b.get("itens", []):
                        self.assertLessEqual(len(i["rotulo"]), celular.MAX_ROTULO)
                self.assertEqual(celular.validar(tela)["blocos"], tela["blocos"], p.id)  # O motor não cortou nada

    def test_so_a_tela_nova_volta_para_o_topo_e_o_resto_fica_na_altura_do_toque(self):
        self.assertFalse(self.tela()["manter"])
        self.assertFalse(self.tela("perfil", {"p": "dev"})["manter"])
        self.assertFalse(self.tela("grupo", {"p": "dev", "g": "rotina"})["manter"])
        self.assertFalse(self.tela("sinais", {"p": "dev"})["manter"])
        q = pr.perguntas("dev", "rotina")[0]
        self.assertTrue(self.tela("marcar", {"p": "dev", "g": "rotina", "q": q.id, "marcada": True})["manter"])
        self.assertTrue(self.tela("percebi", {"p": "dev", "s": "dev_legado", "marcada": True})["manter"])

    def test_pelo_motor_do_celular_a_funcao_abre_age_e_recusa_acao_ruim(self):
        q = pr.perguntas("suporte", "rotina")[0]
        with mock.patch.object(celular, "ADAPTADORES", ("celular_perguntas_recrutador",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["perguntas_recrutador"])
            self.assertIn(celular_pr.TITULO, [i["rotulo"] for b in celular.agir("")["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
            procura = celular.agir("", "buscar", {}, {"busca": "recrutador"})
            self.assertIn(celular_pr.TITULO, [i["rotulo"] for b in procura["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
            self.assertEqual(celular.agir("perguntas_recrutador")["titulo"], celular_pr.TITULO)
            self.assertIn(q.texto, [b["rotulo"] for b in celular.agir("perguntas_recrutador", "grupo", {"p": "suporte", "g": "rotina"}, {})["blocos"] if b["t"] == "marca"])
            marcada = celular.agir("perguntas_recrutador", "marcar", {"p": "suporte", "g": "rotina", "q": q.id, "marcada": True}, {})
            self.assertTrue(marcada["manter"])
            self.assertEqual(pr.marcadas("suporte"), {q.id})
            for acao, dados in (("Ação Ruim", {}), ("perfil", {"p": "nao_existe"}), ("marcar", {"p": "suporte", "g": "rotina", "q": q.id, "marcada": "sim"})):
                with self.assertRaises(ValueError, msg=acao):
                    celular.agir("perguntas_recrutador", acao, dados, {})
        celular._cache["modulos"] = None  # Volta a carregar a lista de verdade na próxima


if __name__ == "__main__":
    unittest.main()
