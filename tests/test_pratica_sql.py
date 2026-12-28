"""Praticar SQL: banco de exercícios, correção automática, segurança da consulta digitada, progresso e a janela. Nada real: banco na memória,
pasta temporária e janela escondida (nenhuma janela aparece na tela)."""
import ast
import inspect
import os
import sqlite3
import tempfile
import threading
import time
import tkinter
import unittest
from collections import Counter
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.pratica_sql as pratica
import modules.pratica_sql_gui as pratica_gui

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
CTE_SEM_FIM = "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r) SELECT COUNT(*) FROM r"
CTE_ATE_1000 = "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r WHERE n < 1000) SELECT n FROM r"
PROIBIDAS = ["INSERT INTO setores VALUES (99, 'X', 1)", "UPDATE tecnicos SET salario = 1", "DELETE FROM chamados", "DROP TABLE chamados",
             "CREATE TABLE x (a)", "CREATE TEMP TABLE x (a)", "CREATE INDEX i ON chamados (status)", "CREATE VIEW v AS SELECT 1",
             "ALTER TABLE setores ADD COLUMN z", "ATTACH DATABASE ':memory:' AS o", "PRAGMA table_info(setores)", "BEGIN", "SAVEPOINT a",
             "VACUUM", "REPLACE INTO setores VALUES (1, 'X', 1)", "WITH x AS (SELECT 1) DELETE FROM chamados", "ANALYZE",
             "SELECT load_extension('nada')"]
# Respostas que parecem certas e não são: cada uma tem que ser recusada
ERRADAS = {
    "setores": ["SELECT * FROM setores", "SELECT nome FROM setores", "SELECT andar, nome FROM setores", "SELECT nome, andar FROM setores WHERE andar > 0"],
    "notebooks": ["SELECT patrimonio, modelo FROM equipamentos", "SELECT patrimonio, modelo FROM equipamentos WHERE tipo = 'Desktop'",
                  "SELECT patrimonio, modelo FROM equipamentos WHERE tipo = 'notebook'"],
    "salarios": ["SELECT nome, salario FROM tecnicos ORDER BY salario", "SELECT nome, salario FROM tecnicos", "SELECT nome, salario FROM tecnicos ORDER BY nome"],
    "mais_caros": ["SELECT patrimonio, valor FROM equipamentos LIMIT 3", "SELECT patrimonio, valor FROM equipamentos ORDER BY valor LIMIT 3",
                   "SELECT patrimonio, valor FROM equipamentos ORDER BY valor DESC LIMIT 4"],
    "abertos": ["SELECT COUNT(*) FROM chamados", "SELECT COUNT(*) FROM chamados WHERE status = 'andamento'", "SELECT id FROM chamados WHERE status = 'aberto'"],
    "tipos": ["SELECT tipo FROM equipamentos", "SELECT DISTINCT tipo, modelo FROM equipamentos"],
    "impressora": ["SELECT id, titulo FROM chamados WHERE titulo LIKE 'impressora%'", "SELECT id, titulo FROM chamados WHERE titulo = 'impressora'",
                   "SELECT id, titulo FROM chamados WHERE titulo LIKE '%imprim%'"],
    "marco": ["SELECT id, aberto_em FROM chamados WHERE aberto_em >= '2026-03-01'", "SELECT id, aberto_em FROM chamados WHERE aberto_em LIKE '2026-04%'",
              "SELECT id, aberto_em FROM chamados WHERE aberto_em BETWEEN '2026-03-01' AND '2026-03-20'"],
    "equip_setor": ["SELECT e.patrimonio, s.nome FROM equipamentos e LEFT JOIN setores s ON s.id = e.setor_id", "SELECT patrimonio, setor_id FROM equipamentos"],
    "por_tecnico": ["SELECT t.nome, COUNT(*) FROM tecnicos t LEFT JOIN chamados c ON c.tecnico_id = t.id GROUP BY t.id, t.nome",
                    "SELECT tecnico_id, COUNT(*) FROM chamados GROUP BY tecnico_id",
                    "SELECT t.nome, COUNT(*) FROM chamados c JOIN tecnicos t ON t.id = c.tecnico_id"],
    "setores_cheios": ["SELECT s.nome, COUNT(*) FROM setores s JOIN equipamentos e ON e.setor_id = s.id GROUP BY s.id, s.nome HAVING COUNT(*) >= 2",
                       "SELECT s.nome, COUNT(*) FROM setores s JOIN equipamentos e ON e.setor_id = s.id GROUP BY s.id, s.nome"],
    "acima_media": ["SELECT nome, salario FROM tecnicos WHERE salario > 5000", "SELECT nome FROM tecnicos WHERE salario > (SELECT AVG(salario) FROM tecnicos)",
                    "SELECT nome, salario FROM tecnicos WHERE salario < (SELECT AVG(salario) FROM tecnicos)"],
    "criticos": ["SELECT t.nome FROM tecnicos t JOIN chamados c ON c.tecnico_id = t.id WHERE c.prioridade = 'critica'",
                 "SELECT nome FROM tecnicos WHERE id IN (SELECT tecnico_id FROM chamados WHERE prioridade = 'alta')"],
    "sem_chamado": ["SELECT patrimonio FROM equipamentos WHERE id NOT IN (SELECT equipamento_id FROM chamados)",  # A armadilha do NULL
                    "SELECT e.patrimonio FROM equipamentos e JOIN chamados c ON c.equipamento_id = e.id", "SELECT patrimonio FROM equipamentos"],
    "idade_equip": ["SELECT patrimonio, CASE WHEN data_compra >= '2024-01-01' THEN 'Novo' WHEN data_compra >= '2022-01-01' THEN 'Recente' ELSE 'Antigo' END FROM equipamentos",
                    "SELECT patrimonio, strftime('%Y', data_compra) FROM equipamentos"],
}
# Outros jeitos de acertar: o que vale é o resultado, não o texto da consulta
CERTAS = {
    "setores": ["select nome as n, andar as a from setores;", "SELECT s.nome, s.andar FROM setores AS s  -- comentário"],
    "notebooks": ["SELECT patrimonio, modelo FROM equipamentos WHERE tipo = 'Notebook' ORDER BY patrimonio DESC"],
    "salarios": ["SELECT nome, salario FROM tecnicos ORDER BY 2 DESC"],
    "mais_caros": ["SELECT patrimonio, valor FROM equipamentos WHERE valor IS NOT NULL ORDER BY valor DESC LIMIT 3"],
    "abertos": ["SELECT COUNT(id) FROM chamados WHERE status = 'aberto'", "SELECT count(*) AS total FROM chamados WHERE status LIKE 'aberto'"],
    "marco": ["SELECT id, aberto_em FROM chamados WHERE strftime('%Y-%m', aberto_em) = '2026-03'", "SELECT id, aberto_em FROM chamados WHERE aberto_em LIKE '2026-03%'"],
    "equip_setor": ["SELECT e.patrimonio, s.nome FROM equipamentos e, setores s WHERE s.id = e.setor_id",
                    "SELECT e.patrimonio, s.nome FROM equipamentos e INNER JOIN setores s ON e.setor_id = s.id ORDER BY s.nome"],
    "por_tecnico": ["SELECT t.nome, COUNT(c.id) FROM tecnicos t JOIN chamados c ON c.tecnico_id = t.id GROUP BY t.nome"],
    "setores_cheios": ["SELECT s.nome, COUNT(e.id) FROM setores s JOIN equipamentos e ON e.setor_id = s.id GROUP BY s.nome HAVING COUNT(e.id) > 2"],
    "acima_media": ["SELECT t.nome, t.salario FROM tecnicos t WHERE t.salario > (SELECT AVG(salario) FROM tecnicos) ORDER BY t.nome"],
    "criticos": ["SELECT DISTINCT t.nome FROM tecnicos t JOIN chamados c ON c.tecnico_id = t.id WHERE c.prioridade = 'critica'",
                 "SELECT nome FROM tecnicos t WHERE EXISTS (SELECT 1 FROM chamados c WHERE c.tecnico_id = t.id AND c.prioridade = 'critica')"],
    "sem_chamado": ["SELECT patrimonio FROM equipamentos e WHERE NOT EXISTS (SELECT 1 FROM chamados c WHERE c.equipamento_id = e.id)",
                    "SELECT patrimonio FROM equipamentos WHERE id NOT IN (SELECT equipamento_id FROM chamados WHERE equipamento_id IS NOT NULL)"],
    "idade_equip": ["SELECT patrimonio, CASE WHEN data_compra IS NULL THEN 'Sem data' WHEN strftime('%Y', data_compra) >= '2024' THEN 'Novo' "
                    "WHEN strftime('%Y', data_compra) >= '2022' THEN 'Recente' ELSE 'Antigo' END AS faixa FROM equipamentos",
                    "SELECT patrimonio, CASE WHEN data_compra < '2022-01-01' THEN 'Antigo' WHEN data_compra < '2024-01-01' THEN 'Recente' "
                    "WHEN data_compra IS NOT NULL THEN 'Novo' ELSE 'Sem data' END FROM equipamentos"],
}
ERROS = {  # Erros comuns do SQLite, na ordem em que um iniciante os encontra
    "SELECT nome FROM naoexiste": "A tabela 'naoexiste' não existe",
    "SELECT naocol FROM setores": "A coluna 'naocol' não existe",
    "SELEC nome FROM setores": "perto de 'SELEC'",
    "SELECT nome FROM": "incompleta",
    "SELECT 'abc": "sem fechar as aspas",
    "SELECT nome FROM setores WHERE COUNT(*) > 1": "HAVING",
    "SELECT id FROM setores a, setores b": "existe em mais de uma tabela",
    "SELECT fn(1)": "A função 'fn' não existe",
    "SELECT *": "de qual tabela",
    "SELECT (SELECT id, nome FROM setores)": "2 colunas",
    "SELECT 1; SELECT 2": "uma instrução por vez",
    "DELETE FROM chamados": "não é permitida",
}


def linhas(sql, **opcoes):
    return pratica.executar(sql, limite=1000, **opcoes).linhas


class TestBanco(unittest.TestCase):
    def test_quatro_tabelas_com_20_a_40_linhas(self):
        con = pratica.criar_banco()
        self.addCleanup(con.close)
        tabelas = [n for (n,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        self.assertEqual(sorted(tabelas), ["chamados", "equipamentos", "setores", "tecnicos"])
        for tabela in tabelas:
            self.assertTrue(20 <= con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0] <= 40, tabela)

    def test_tem_null_e_datas_de_proposito(self):
        for sql, esperado in (("SELECT COUNT(*) FROM equipamentos WHERE setor_id IS NULL", 3), ("SELECT COUNT(*) FROM equipamentos WHERE data_compra IS NULL", 3),
                              ("SELECT COUNT(*) FROM equipamentos WHERE valor IS NULL", 3), ("SELECT COUNT(*) FROM chamados WHERE equipamento_id IS NULL", 7),
                              ("SELECT COUNT(*) FROM chamados WHERE tecnico_id IS NULL", 6), ("SELECT COUNT(*) FROM chamados WHERE fechado_em IS NULL", 14),
                              ("SELECT COUNT(*) FROM chamados WHERE aberto_em LIKE '2026-__-__'", 40)):
            self.assertEqual(linhas(sql), [(esperado,)], sql)

    def test_ligacoes_entre_as_tabelas_batem(self):
        con = pratica.criar_banco()
        self.addCleanup(con.close)
        self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])  # Nenhum setor, técnico ou equipamento que não existe

    def test_o_que_os_exercicios_ordenam_nao_empata(self):
        self.assertEqual(linhas("SELECT COUNT(DISTINCT salario) FROM tecnicos"), [(20,)])
        self.assertEqual(linhas("SELECT COUNT(DISTINCT aberto_em) FROM chamados"), [(40,)])
        topo = [v for (v,) in linhas("SELECT valor FROM equipamentos ORDER BY valor DESC LIMIT 4")]
        self.assertEqual(len(set(topo)), 4)  # O 3º e o 4º mais caros são diferentes: o LIMIT 3 não depende de desempate
        por_data = [i for (i,) in linhas("SELECT id FROM chamados ORDER BY aberto_em")]
        self.assertNotEqual(por_data, sorted(por_data))  # ORDER BY id não vale como atalho para ORDER BY data

    def test_banco_novo_a_cada_uso_e_so_na_memoria(self):
        a, b = pratica.criar_banco(), pratica.criar_banco()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        a.execute("DELETE FROM chamados")
        self.assertEqual(b.execute("SELECT COUNT(*) FROM chamados").fetchone()[0], 40)
        self.assertEqual(a.execute("PRAGMA database_list").fetchone()[2], "")  # Sem arquivo

    def test_texto_das_tabelas_lista_colunas_e_ligacoes(self):
        texto = pratica.texto_das_tabelas()
        for esperado in ("setores  (20 linhas)", "chamados  (40 linhas)", "equipamento_id", "→ equipamentos.id", "setor_id", "→ setores.id", "AAAA-MM-DD", "NULL"):
            self.assertIn(esperado, texto)


class TestExercicios(unittest.TestCase):
    def test_quinze_exercicios_em_tres_niveis(self):
        exercicios = pratica.EXERCICIOS
        self.assertEqual(len(exercicios), 15)
        self.assertEqual(len({e.id for e in exercicios}), 15)
        self.assertEqual(Counter(e.nivel for e in exercicios), {"Iniciante": 5, "Intermediário": 6, "Avançado": 4})
        self.assertEqual([e.nivel for e in exercicios], sorted((e.nivel for e in exercicios), key=pratica.NIVEIS.index))  # Do fácil para o difícil
        for e in exercicios:
            self.assertTrue(all([e.titulo, e.enunciado, e.dica, e.solucao]), e.id)
            self.assertLessEqual(len(e.titulo), 31, e.id)  # Cabe no botão da lista
            self.assertNotEqual(e.dica, e.solucao)
        self.assertEqual({e.id for e in exercicios if e.ordenado}, {"salarios", "mais_caros"})

    def test_a_ordem_dos_exercicios_cobre_o_que_foi_prometido(self):
        todas = " ".join(e.solucao.upper() for e in pratica.EXERCICIOS)
        for palavra in ("WHERE", "ORDER BY", "LIMIT", "COUNT", "JOIN", "GROUP BY", "HAVING", "DISTINCT", "LIKE", "BETWEEN", "AVG(", "IN (SELECT", "LEFT JOIN",
                        "IS NULL", "CASE"):
            self.assertIn(palavra, todas)

    def test_cada_solucao_roda_e_o_esperado_vem_dela(self):
        for e in pratica.EXERCICIOS:
            resultado = pratica.executar(e.solucao, limite=1000)
            self.assertFalse(resultado.truncado, e.id)
            self.assertTrue(1 <= len(resultado.linhas) <= 40, e.id)
            self.assertEqual(pratica.conferir(e, resultado)[0], True, e.id)

    def test_resultados_conhecidos(self):
        def resolver(id_do_exercicio):
            return pratica.executar(pratica.exercicio(id_do_exercicio).solucao, limite=1000).linhas
        self.assertEqual(resolver("abertos"), [(8,)])
        self.assertEqual(len(resolver("setores")), 20)
        self.assertEqual({t for (t,) in resolver("tipos")}, {"Notebook", "Desktop", "Impressora", "Monitor", "Servidor", "Roteador", "Switch", "Nobreak"})
        self.assertEqual(resolver("mais_caros"), [("PAT-1025", 28500.0), ("PAT-1026", 19800.0), ("PAT-1027", 12900.0)])
        self.assertEqual((resolver("salarios")[0], resolver("salarios")[-1]), (("Heitor Ramos", 9400.0), ("Tiago Vasconcelos", 2650.0)))
        self.assertEqual({i for i, _ in resolver("marco")}, {6, 10, 14, 17, 32, 38})
        self.assertEqual({i for i, _ in resolver("impressora")}, {1, 6, 10, 16, 20, 24, 29, 32})
        self.assertEqual(len(resolver("equip_setor")), 29)  # Os 3 do estoque ficam de fora
        por_tecnico = resolver("por_tecnico")
        self.assertEqual((len(por_tecnico), sum(n for _, n in por_tecnico)), (17, 34))  # 3 técnicos sem chamado; 6 chamados sem técnico
        self.assertEqual(set(resolver("setores_cheios")), {("Financeiro", 4), ("Comercial", 4), ("TI", 6)})
        self.assertEqual(len(resolver("acima_media")), 10)
        self.assertEqual({n for (n,) in resolver("criticos")}, {"Eduarda Pires", "Heitor Ramos", "Leandro Teixeira", "Olívia Barros"})
        self.assertEqual(len(resolver("sem_chamado")), 10)
        self.assertEqual(Counter(faixa for _, faixa in resolver("idade_equip")), {"Novo": 5, "Recente": 11, "Antigo": 13, "Sem data": 3})

    def test_respostas_erradas_comuns_nao_passam(self):
        self.assertEqual(set(ERRADAS), {e.id for e in pratica.EXERCICIOS})  # Nenhum exercício ficou sem teste de erro
        for id_do_exercicio, consultas in ERRADAS.items():
            for sql in consultas:
                certo, mensagem = pratica.conferir(pratica.exercicio(id_do_exercicio), pratica.executar(sql, limite=1000))
                self.assertFalse(certo, f"{id_do_exercicio}: {sql} -> {mensagem}")

    def test_outros_jeitos_certos_passam(self):
        for id_do_exercicio, consultas in CERTAS.items():
            for sql in consultas:
                certo, mensagem = pratica.conferir(pratica.exercicio(id_do_exercicio), pratica.executar(sql, limite=1000))
                self.assertTrue(certo, f"{id_do_exercicio}: {sql} -> {mensagem}")

    def test_ordem_so_conta_nos_exercicios_ordenados(self):
        invertida = "SELECT nome, salario FROM tecnicos ORDER BY salario"
        certo, mensagem = pratica.conferir(pratica.exercicio("salarios"), pratica.executar(invertida))
        self.assertFalse(certo)
        self.assertIn("ordem", mensagem)
        self.assertNotIn("Faltam", mensagem)  # As linhas são as mesmas: só a ordem está errada
        solta = pratica.executar("SELECT nome, andar FROM setores ORDER BY nome DESC")  # No 'setores' a ordem não importa
        self.assertTrue(pratica.conferir(pratica.exercicio("setores"), solta)[0])


class TestConferir(unittest.TestCase):
    EXERCICIO = pratica.Exercicio("x", "Iniciante", "t", "e", "d", "SELECT 1 AS a, 'um' AS b UNION ALL SELECT 2, 'dois'")

    def resultado(self, colunas, *linhas, truncado=False):
        return pratica.Resultado(colunas.split(), list(linhas), truncado)

    def test_nome_da_coluna_nao_conta_e_a_ordem_das_linhas_tambem_nao(self):
        self.assertTrue(pratica.conferir(self.EXERCICIO, self.resultado("x y", (2, "dois"), (1, "um")))[0])

    def test_numero_com_decimais_vale_com_duas_casas(self):
        media = pratica.Exercicio("m", "Avançado", "t", "e", "d", "SELECT 5133.333333")
        self.assertTrue(pratica.conferir(media, self.resultado("m", (5133.33,)))[0])
        self.assertTrue(pratica.conferir(media, self.resultado("m", (5133.3333,)))[0])
        self.assertFalse(pratica.conferir(media, self.resultado("m", (5133.4,)))[0])
        inteiro = pratica.Exercicio("i", "Iniciante", "t", "e", "d", "SELECT 3")
        self.assertTrue(pratica.conferir(inteiro, self.resultado("i", (3.0,)))[0])  # 3 e 3.0 são o mesmo número

    def test_linhas_repetidas_contam(self):
        um = pratica.Exercicio("u", "Iniciante", "t", "e", "d", "SELECT 1")
        certo, mensagem = pratica.conferir(um, self.resultado("a", (1,), (1,)))
        self.assertFalse(certo)
        self.assertIn("Sobram 1", mensagem)

    def test_null_vale_como_null(self):
        nulo = pratica.Exercicio("n", "Iniciante", "t", "e", "d", "SELECT NULL")
        self.assertTrue(pratica.conferir(nulo, self.resultado("a", (None,)))[0])
        self.assertFalse(pratica.conferir(nulo, self.resultado("a", ("NULL",)))[0])

    def test_mensagens_dizem_o_que_difere(self):
        _, mensagem = pratica.conferir(self.EXERCICIO, self.resultado("a", (1,), (2,)))
        self.assertIn("1 coluna(s), mas o enunciado pede 2", mensagem)
        _, mensagem = pratica.conferir(self.EXERCICIO, self.resultado("a b", (1, "um")))
        self.assertIn("1 linha(s), mas o esperado tem 2", mensagem)
        self.assertIn("Faltam 1", mensagem)
        self.assertNotIn("Sobram", mensagem)
        _, mensagem = pratica.conferir(self.EXERCICIO, self.resultado("a b", (1, "um"), (2, "dois"), (3, "tres")))
        self.assertIn("Sobram 1", mensagem)
        self.assertNotIn("Faltam", mensagem)
        _, mensagem = pratica.conferir(self.EXERCICIO, self.resultado("a b", (1, "um"), (9, "nove")))  # Mesma quantidade, conteúdo diferente
        self.assertIn("Faltam 1", mensagem)
        self.assertIn("Sobram 1", mensagem)
        self.assertNotIn("tem 2 linha(s), mas", mensagem)

    def test_a_mensagem_nunca_entrega_a_solucao(self):
        for id_do_exercicio, consultas in ERRADAS.items():
            ex = pratica.exercicio(id_do_exercicio)
            for sql in consultas:
                _, mensagem = pratica.conferir(ex, pratica.executar(sql, limite=1000))
                self.assertNotIn(ex.solucao.split("\n")[0], mensagem)
                self.assertNotIn("SELECT", mensagem.upper())

    def test_resultado_grande_demais_ja_esta_errado(self):
        certo, mensagem = pratica.conferir(pratica.exercicio("setores"), self.resultado("a b", (1, 2), truncado=True))
        self.assertFalse(certo)
        self.assertIn(str(pratica.LIMITE_CONFERIR), mensagem)


class TestSeguranca(unittest.TestCase):
    def test_so_leitura_e_nada_muda(self):
        con = pratica.criar_banco()
        self.addCleanup(con.close)
        pratica._proteger(con, 2)
        foto = "SELECT (SELECT COUNT(*) FROM chamados), (SELECT SUM(salario) FROM tecnicos), (SELECT COUNT(*) FROM sqlite_master), (SELECT COUNT(*) FROM setores)"
        antes = con.execute(foto).fetchone()
        for sql in PROIBIDAS:
            with self.assertRaises(sqlite3.Error, msg=sql):
                con.execute(sql)
        self.assertEqual(con.execute(foto).fetchone(), antes)

    def test_instrucao_proibida_vira_mensagem_simples(self):
        for sql in PROIBIDAS:
            with self.assertRaises(pratica.ErroSql, msg=sql) as erro:
                pratica.executar(sql)
            self.assertIn("não é permitida", str(erro.exception), sql)

    def test_vacuum_into_nao_cria_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            alvo = os.path.join(pasta, "copia.db").replace("\\", "/")
            with self.assertRaises(pratica.ErroSql):
                pratica.executar(f"VACUUM INTO '{alvo}'")
            self.assertEqual(os.listdir(pasta), [])

    def test_uma_instrucao_por_vez(self):
        with self.assertRaises(pratica.ErroSql) as erro:
            pratica.executar("SELECT 1; SELECT 2")
        self.assertIn("uma instrução por vez", str(erro.exception))
        with self.assertRaises(pratica.ErroSql):
            pratica.executar("SELECT 1; DELETE FROM chamados")
        self.assertEqual(pratica.executar("SELECT 1;").linhas, [(1,)])  # O ponto e vírgula do fim e o comentário depois dele são normais
        self.assertEqual(pratica.executar("SELECT 1; -- fim").linhas, [(1,)])

    def test_consulta_que_nao_acaba_e_interrompida(self):
        criar = pratica.criar_banco

        def criar_com_vigia():  # Se o prazo do módulo falhasse, o vigia interromperia a consulta aos 8 s e o teste falharia em vez de travar
            con = criar()
            vigia = threading.Timer(8, con.interrupt)
            vigia.daemon = True
            vigia.start()
            self.addCleanup(vigia.cancel)
            return con
        for sql in (CTE_SEM_FIM, "SELECT COUNT(*) FROM chamados a, chamados b, chamados c, chamados d, chamados e, chamados f, chamados g, chamados h"):
            inicio = time.monotonic()
            with mock.patch.object(pratica, "criar_banco", criar_com_vigia), self.assertRaises(pratica.ErroSql, msg=sql) as erro:
                pratica.executar(sql, segundos=0.3)
            self.assertLess(time.monotonic() - inicio, 5)
            self.assertIn("demorou mais de 0.3 segundos", str(erro.exception))

    def test_prazo_padrao_e_de_dois_segundos(self):
        self.assertEqual(pratica.PRAZO_SEG, 2)
        self.assertEqual(pratica.LIMITE_LINHAS, 200)

    def test_mostra_no_maximo_200_linhas(self):
        resultado = pratica.executar(CTE_ATE_1000)
        self.assertEqual((len(resultado.linhas), resultado.truncado, resultado.linhas[0]), (200, True, (1,)))
        exato = pratica.executar(CTE_ATE_1000, limite=1000)
        self.assertEqual((len(exato.linhas), exato.truncado), (1000, False))  # Exatamente no limite não é "tem mais"
        self.assertEqual((len(pratica.executar("SELECT * FROM chamados").linhas), pratica.executar("SELECT * FROM chamados").truncado), (40, False))

    def test_texto_gigante_e_recusado_sem_estourar_a_memoria(self):
        with self.assertRaises(pratica.ErroSql) as erro:
            pratica.executar("SELECT hex(randomblob(600000))")
        self.assertIn("grande demais", str(erro.exception))

    def test_consulta_vazia_ou_so_comentario(self):
        for sql in ("", "   ", "\n\t"):
            with self.assertRaises(pratica.ErroSql, msg=repr(sql)) as erro:
                pratica.executar(sql)
            self.assertIn("Escreva uma consulta", str(erro.exception))
        with self.assertRaises(pratica.ErroSql) as erro:
            pratica.executar("-- só um comentário")
        self.assertIn("SELECT", str(erro.exception))

    def test_nao_toca_no_banco_do_app(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")):
            pratica.conferir(pratica.exercicio("abertos"), pratica.executar("SELECT 8"))
            pratica.texto_das_tabelas()
            with self.assertRaises(pratica.ErroSql):
                pratica.executar("DELETE FROM chamados")


class TestErros(unittest.TestCase):
    def test_erros_comuns_em_portugues(self):
        for sql, trecho in ERROS.items():
            with self.assertRaises(pratica.ErroSql, msg=sql) as erro:
                pratica.executar(sql)
            self.assertIn(trecho, str(erro.exception), sql)
            self.assertNotIn("no such", str(erro.exception))  # Nada de inglês nos erros que a lista cobre

    def test_erro_fora_da_lista_mostra_a_mensagem_original(self):
        with self.assertRaises(pratica.ErroSql) as erro:
            pratica.executar("SELECT nome FROM setores LIMIT 'a'")
        self.assertTrue(str(erro.exception).startswith("Erro do SQLite: "), str(erro.exception))
        self.assertEqual(pratica.traduzir_erro(sqlite3.OperationalError("mensagem nova")), "Erro do SQLite: mensagem nova")

    def test_mensagem_de_tempo_diz_os_segundos(self):
        self.assertIn("mais de 2 segundos", pratica.traduzir_erro(sqlite3.OperationalError("interrupted")))
        self.assertIn("mais de 0.5 segundos", pratica.traduzir_erro(sqlite3.OperationalError("interrupted"), 0.5))


class TestProgresso(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_comeca_vazio_e_marca_resolvido_no_banco_do_app(self):
        self.assertEqual((pratica.resolvidos(), pratica.estado("abertos")), (0, ""))
        pratica.marcar_resolvido("abertos")
        self.assertEqual((pratica.resolvidos(), pratica.estado("abertos")), (1, "resolvido"))
        self.assertEqual(cand_db.meta_obter("pratica_sql:abertos"), "resolvido")
        self.assertEqual(pratica.estado("tipos"), "")

    def test_ver_a_solucao_nao_vale_como_resolver(self):
        pratica.marcar_visto("tipos")
        self.assertEqual((pratica.estado("tipos"), pratica.resolvidos()), ("visto", 0))

    def test_resolver_depois_de_ver_vale_e_ver_depois_de_resolver_nao_tira_o_certo(self):
        pratica.marcar_visto("tipos")
        pratica.marcar_resolvido("tipos")
        self.assertEqual(pratica.estado("tipos"), "resolvido")
        pratica.marcar_visto("tipos")
        self.assertEqual((pratica.estado("tipos"), pratica.resolvidos()), ("resolvido", 1))

    def test_exercicio_desconhecido(self):
        for funcao in (pratica.marcar_resolvido, pratica.marcar_visto, pratica.estado, pratica.exercicio):
            with self.assertRaises(ValueError):
                funcao("nao_existe")
        self.assertEqual(pratica.resolvidos(), 0)

    def test_cada_exercicio_tem_a_sua_chave_no_banco_do_app(self):
        for e in pratica.EXERCICIOS:
            pratica.marcar_resolvido(e.id)
        self.assertEqual(pratica.resolvidos(), 15)
        self.assertTrue(all(cand_db.meta_obter("pratica_sql:" + e.id) == "resolvido" for e in pratica.EXERCICIOS))


class TestArquitetura(unittest.TestCase):
    def imports(self, nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        nomes = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(no.module)
        return nomes, ast.get_docstring(arvore)

    def test_logica_sem_janela_tela_sem_navegador_e_sem_ia(self):
        logica, doc_logica = self.imports("pratica_sql")
        tela, doc_tela = self.imports("pratica_sql_gui")
        self.assertTrue(doc_logica and doc_tela)
        self.assertEqual([i for i in logica if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(pratica_gui.abrir).bind(None)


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
        for patch in (mock.patch.object(ctk, "CTkToplevel", Escondida),
                      mock.patch.object(pratica_gui.messagebox, "askyesno", return_value=True)):
            self.addCleanup(patch.stop)
            patch.start()
        self.confirmar = pratica_gui.messagebox.askyesno

    def abrir(self):
        refs = pratica_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def digitar(self, refs, sql):
        refs["caixa"].delete("1.0", "end")
        refs["caixa"].insert("1.0", sql)

    def linhas_da_tabela(self, refs):
        tabela = refs["tabela"]
        return [tuple(str(v) for v in tabela.item(i, "values")) for i in tabela.get_children()]

    def test_abre_com_a_lista_o_primeiro_exercicio_e_o_contador(self):
        refs = self.abrir()
        primeiro = pratica.EXERCICIOS[0]
        self.assertEqual(len(refs["botoes"]), 15)
        self.assertEqual(refs["contador"].cget("text"), "0 de 15 resolvidos")
        self.assertEqual((refs["titulo"].cget("text"), refs["enunciado"].cget("text")), (primeiro.titulo, primeiro.enunciado))
        self.assertEqual(refs["nivel"].cget("text").strip(), "Iniciante")
        self.assertEqual(refs["botoes"]["setores"].cget("text"), "   1. Nome e andar dos setores")
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertTrue(refs["caixa"]._textbox.bind("<Control-Return>"))  # Ctrl+Enter executa

    def test_executar_mostra_as_linhas_na_tabela(self):
        refs = self.abrir()
        self.digitar(refs, "SELECT nome, andar FROM setores")
        resultado = refs["executar"]()
        self.assertEqual(len(resultado.linhas), 20)
        self.assertEqual([refs["tabela"].heading(c)["text"] for c in refs["tabela"]["columns"]], ["nome", "andar"])
        self.assertEqual(self.linhas_da_tabela(refs)[0], ("Recepção", "0"))
        self.assertEqual(refs["mensagem"].cget("text"), "20 linha(s).")
        self.digitar(refs, "SELECT id FROM chamados WHERE id < 0")
        refs["executar"]()
        self.assertEqual((self.linhas_da_tabela(refs), refs["mensagem"].cget("text")), ([], "A consulta rodou, mas não devolveu nenhuma linha."))

    def test_ctrl_enter_executa_e_nao_quebra_a_linha(self):
        refs = self.abrir()
        self.digitar(refs, "SELECT COUNT(*) FROM chamados")
        self.assertEqual(refs["atalho_executar"](), "break")
        self.assertEqual(self.linhas_da_tabela(refs), [("40",)])
        self.assertEqual(refs["caixa"].get("1.0", "end-1c"), "SELECT COUNT(*) FROM chamados")

    def test_null_e_decimais_aparecem_como_o_aluno_espera(self):
        refs = self.abrir()
        self.digitar(refs, "SELECT patrimonio, setor_id FROM equipamentos WHERE setor_id IS NULL")
        refs["executar"]()
        self.assertEqual(self.linhas_da_tabela(refs), [("PAT-1007", "NULL"), ("PAT-1020", "NULL"), ("PAT-1032", "NULL")])
        self.digitar(refs, "SELECT nome, salario FROM tecnicos ORDER BY salario DESC LIMIT 1")
        refs["executar"]()
        self.assertEqual(self.linhas_da_tabela(refs), [("Heitor Ramos", "9400.00")])

    def test_colunas_com_o_mesmo_nome_e_resultado_muda_de_formato(self):
        refs = self.abrir()
        self.digitar(refs, "SELECT s.nome, t.nome FROM setores s, tecnicos t LIMIT 2")
        refs["executar"]()
        self.assertEqual([refs["tabela"].heading(c)["text"] for c in refs["tabela"]["columns"]], ["nome", "nome"])
        self.digitar(refs, "SELECT id FROM setores LIMIT 3")
        refs["executar"]()
        self.assertEqual(len(refs["tabela"]["columns"]), 1)
        self.assertEqual(len(self.linhas_da_tabela(refs)), 3)

    def test_mostra_so_200_linhas_e_avisa(self):
        refs = self.abrir()
        self.digitar(refs, CTE_ATE_1000)
        refs["executar"]()
        self.assertEqual(len(self.linhas_da_tabela(refs)), 200)
        self.assertIn("200 linhas", refs["mensagem"].cget("text"))

    def test_erro_vira_mensagem_e_limpa_a_tabela(self):
        refs = self.abrir()
        self.digitar(refs, "SELECT nome FROM setores")
        refs["executar"]()
        self.digitar(refs, "SELECT nome FROM naoexiste")
        self.assertIsNone(refs["executar"]())
        self.assertIn("A tabela 'naoexiste' não existe", refs["mensagem"].cget("text"))
        self.assertEqual(self.linhas_da_tabela(refs), [])
        self.digitar(refs, "")
        self.assertFalse(refs["conferir"]())
        self.assertIn("Escreva uma consulta", refs["mensagem"].cget("text"))
        self.assertEqual(refs["contador"].cget("text"), "0 de 15 resolvidos")

    def test_conferir_certo_marca_resolvido_e_conta(self):
        refs = self.abrir()
        refs["escolher"]("abertos")
        self.digitar(refs, "select count(*) as total from chamados where status = 'aberto'")
        self.assertTrue(refs["conferir"]())
        self.assertTrue(refs["mensagem"].cget("text").startswith("✔ Correto"))
        self.assertEqual(self.linhas_da_tabela(refs), [("8",)])  # Conferir também mostra o resultado
        self.assertEqual(refs["contador"].cget("text"), "1 de 15 resolvidos")
        self.assertTrue(refs["botoes"]["abertos"].cget("text").startswith("✔"))
        self.assertEqual(cand_db.meta_obter("pratica_sql:abertos"), "resolvido")

    def test_conferir_errado_diz_o_que_difere_e_nao_marca(self):
        refs = self.abrir()
        refs["escolher"]("mais_caros")
        self.digitar(refs, "SELECT patrimonio, valor FROM equipamentos LIMIT 3")
        self.assertFalse(refs["conferir"]())
        texto = refs["mensagem"].cget("text")
        self.assertTrue(texto.startswith("✘"))
        self.assertIn("Faltam 3", texto)
        self.assertNotIn("ORDER BY", texto)
        self.assertEqual((refs["contador"].cget("text"), cand_db.meta_obter("pratica_sql:mais_caros")), ("0 de 15 resolvidos", None))

    def test_dica_aparece_sem_marcar_nada(self):
        refs = self.abrir()
        refs["escolher"]("tipos")
        refs["dica"]()
        self.assertIn(pratica.exercicio("tipos").dica, refs["mensagem"].cget("text"))
        self.assertEqual(pratica.estado("tipos"), "")

    def test_ver_solucao_pede_confirmacao_e_marca_como_visto(self):
        refs = self.abrir()
        refs["escolher"]("tipos")
        self.confirmar.return_value = False
        refs["ver_solucao"]()
        self.assertNotIn("DISTINCT", refs["mensagem"].cget("text"))
        self.assertEqual(pratica.estado("tipos"), "")
        self.confirmar.return_value = True
        refs["ver_solucao"]()
        self.assertIn("SELECT DISTINCT tipo", refs["mensagem"].cget("text"))
        self.assertIn("visto", self.confirmar.call_args[0][1])
        self.assertEqual(pratica.estado("tipos"), "visto")
        self.assertTrue(refs["botoes"]["tipos"].cget("text").startswith("👁"))
        self.assertEqual(refs["contador"].cget("text"), "0 de 15 resolvidos")  # Ver a solução não é resolver
        self.digitar(refs, pratica.exercicio("tipos").solucao)
        self.assertTrue(refs["conferir"]())  # Digitar a resposta depois conta
        self.assertEqual(refs["contador"].cget("text"), "1 de 15 resolvidos")

    def test_ver_tabelas_abre_uma_janela_so_com_as_colunas(self):
        refs = self.abrir()
        janela = refs["ver_tabelas"]()
        self.assertEqual(janela.state(), "withdrawn")
        texto = [w for w in janela.winfo_children() if isinstance(w, ctk.CTkTextbox)][0].get("1.0", "end")
        for esperado in ("setores", "tecnicos", "equipamentos", "chamados", "equipamento_id", "aberto_em"):
            self.assertIn(esperado, texto)
        self.assertIs(refs["ver_tabelas"](), janela)
        janela.destroy()
        self.assertIsNot(refs["ver_tabelas"](), janela)  # Fechou: o próximo clique abre de novo

    def test_o_que_foi_digitado_fica_ao_trocar_de_exercicio(self):
        refs = self.abrir()
        refs["escolher"]("notebooks")
        self.digitar(refs, "SELECT patrimonio FROM equipamentos")
        refs["escolher"]("tipos")
        self.assertEqual(refs["caixa"].get("1.0", "end-1c"), "")
        self.assertEqual(refs["titulo"].cget("text"), "Tipos de equipamento")
        refs["escolher"]("notebooks")
        self.assertEqual(refs["caixa"].get("1.0", "end-1c"), "SELECT patrimonio FROM equipamentos")

    def test_clicar_no_botao_da_lista_troca_o_exercicio(self):
        refs = self.abrir()
        refs["botoes"]["acima_media"].invoke()
        self.assertEqual((refs["titulo"].cget("text"), refs["nivel"].cget("text").strip()), ("Salário acima da média", "Avançado"))

    def test_ao_reabrir_continua_do_primeiro_nao_resolvido(self):
        refs = self.abrir()
        refs["escolher"]("setores")
        self.digitar(refs, pratica.exercicio("setores").solucao)
        self.assertTrue(refs["conferir"]())
        refs["dialogo"].destroy()
        outra = self.abrir()
        self.assertEqual(outra["contador"].cget("text"), "1 de 15 resolvidos")
        self.assertEqual(outra["titulo"].cget("text"), pratica.EXERCICIOS[1].titulo)
        self.assertTrue(outra["botoes"]["setores"].cget("text").startswith("✔"))


if __name__ == "__main__":
    unittest.main()
