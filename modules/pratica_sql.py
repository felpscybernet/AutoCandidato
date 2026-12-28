"""Praticar SQL: 15 exercícios de consulta (iniciante, intermediário e avançado) com correção automática, para quem vai fazer teste técnico
de vaga de TI (suporte, dados, desenvolvimento). O banco dos exercícios (setores, técnicos, equipamentos e chamados de suporte, tudo
inventado) é criado na memória a cada uso e nunca é o banco do app. A consulta digitada só lê, para em 2 segundos e mostra no máximo
200 linhas. O que você resolveu fica no banco do app (meta), só neste computador. Sem IA e sem internet."""
import re
import sqlite3
import time
from collections import Counter, namedtuple

import modules.candidaturas as cand_db

PREFIXO = "pratica_sql:"
PRAZO_SEG = 2.0
LIMITE_LINHAS = 200  # O que a janela mostra
LIMITE_CONFERIR = 1000  # Acima disso o resultado já está errado em qualquer exercício (o maior esperado tem uns 30 linhas)
INICIANTE, INTERMEDIARIO, AVANCADO = "Iniciante", "Intermediário", "Avançado"
NIVEIS = (INICIANTE, INTERMEDIARIO, AVANCADO)

ESQUEMA = """
CREATE TABLE setores (id INTEGER PRIMARY KEY, nome TEXT NOT NULL, andar INTEGER NOT NULL);
CREATE TABLE tecnicos (id INTEGER PRIMARY KEY, nome TEXT NOT NULL, nivel TEXT NOT NULL, salario REAL NOT NULL, admissao TEXT NOT NULL);
CREATE TABLE equipamentos (id INTEGER PRIMARY KEY, patrimonio TEXT NOT NULL, tipo TEXT NOT NULL, modelo TEXT NOT NULL,
                           setor_id INTEGER REFERENCES setores(id), data_compra TEXT, valor REAL, status TEXT NOT NULL);
CREATE TABLE chamados (id INTEGER PRIMARY KEY, titulo TEXT NOT NULL, equipamento_id INTEGER REFERENCES equipamentos(id),
                       tecnico_id INTEGER REFERENCES tecnicos(id), prioridade TEXT NOT NULL, status TEXT NOT NULL,
                       aberto_em TEXT NOT NULL, fechado_em TEXT);
"""
# Dados fixos e inventados. Os NULL são de propósito (equipamento no estoque, chamado sem técnico, sem data de compra...). Os valores que os
# exercícios ordenam (salário, valor, data de abertura) não repetem, para a ordem esperada não depender de desempate.
SETORES = [
    (1, "Recepção", 0), (2, "Financeiro", 1), (3, "Recursos Humanos", 1), (4, "Comercial", 2), (5, "Marketing", 2), (6, "Jurídico", 3),
    (7, "Compras", 1), (8, "Logística", 0), (9, "Almoxarifado", 0), (10, "Diretoria", 3), (11, "Atendimento", 2), (12, "Contabilidade", 1),
    (13, "Engenharia", 2), (14, "Produção", 0), (15, "Qualidade", 0), (16, "Manutenção", 0), (17, "TI", 3), (18, "Vendas Online", 2),
    (19, "Pós-venda", 2), (20, "Projetos", 3),
]
TECNICOS = [
    (1, "Ana Beatriz Lopes", "N2", 5200.0, "2019-03-11"), (2, "Bruno Carvalho", "N1", 2800.0, "2023-08-01"),
    (3, "Carla Mendes", "N3", 8900.0, "2016-05-23"), (4, "Diego Fontes", "N1", 3100.0, "2022-11-07"),
    (5, "Eduarda Pires", "N2", 5600.0, "2020-01-20"), (6, "Fábio Nascimento", "N2", 4950.0, "2021-04-12"),
    (7, "Gabriela Torres", "N1", 2950.0, "2024-02-05"), (8, "Heitor Ramos", "N3", 9400.0, "2015-09-14"),
    (9, "Isabela Cunha", "N1", 3250.0, "2023-03-27"), (10, "João Pedro Braga", "N2", 5100.0, "2020-10-19"),
    (11, "Karina Duarte", "N1", 2700.0, "2024-06-17"), (12, "Leandro Teixeira", "N2", 5800.0, "2018-07-30"),
    (13, "Marcela Rocha", "N1", 3400.0, "2022-05-09"), (14, "Natan Albuquerque", "N2", 4700.0, "2021-09-06"),
    (15, "Olívia Barros", "N3", 8200.0, "2017-02-13"), (16, "Paulo Henrique Matos", "N1", 3000.0, "2023-12-04"),
    (17, "Quitéria Lima", "N2", 5350.0, "2019-11-25"), (18, "Rafael Siqueira", "N1", 3550.0, "2022-02-21"),
    (19, "Sabrina Moura", "N2", 4850.0, "2021-06-28"), (20, "Tiago Vasconcelos", "N1", 2650.0, "2024-09-02"),
]
EQUIPAMENTOS = [
    (1, "PAT-1001", "Notebook", "Latitude 5440", 4, "2023-02-14", 4890.0, "em uso"),
    (2, "PAT-1002", "Notebook", "Latitude 5440", 4, "2023-02-14", 4890.0, "em uso"),
    (3, "PAT-1003", "Notebook", "ThinkPad E14", 2, "2022-08-30", 4350.0, "em uso"),
    (4, "PAT-1004", "Notebook", "ThinkPad E14", 12, "2022-08-30", 4350.0, "em uso"),
    (5, "PAT-1005", "Notebook", "IdeaPad 3", 5, "2024-03-18", 3290.0, "em uso"),
    (6, "PAT-1006", "Notebook", "IdeaPad 3", 18, "2024-03-18", 3290.0, "em uso"),
    (7, "PAT-1007", "Notebook", "Aspire 5", None, "2021-06-07", 2780.0, "estoque"),
    (8, "PAT-1008", "Notebook", "Latitude 3420", 10, "2020-11-12", 4120.0, "manutencao"),
    (9, "PAT-1009", "Notebook", "MacBook Air", 10, "2025-01-21", 9850.0, "em uso"),
    (10, "PAT-1010", "Desktop", "OptiPlex 3080", 1, "2019-05-20", 3100.0, "em uso"),
    (11, "PAT-1011", "Desktop", "OptiPlex 3080", 2, "2019-05-20", 3100.0, "em uso"),
    (12, "PAT-1012", "Desktop", "OptiPlex 3080", 2, "2019-05-20", 3100.0, "em uso"),
    (13, "PAT-1013", "Desktop", "ProDesk 400", 7, "2021-09-15", None, "em uso"),
    (14, "PAT-1014", "Desktop", "ProDesk 400", 8, None, None, "em uso"),
    (15, "PAT-1015", "Desktop", "Vostro 3710", 9, "2022-02-03", 2650.0, "em uso"),
    (16, "PAT-1016", "Impressora", "LaserJet M404", 2, "2021-04-19", 2190.0, "em uso"),
    (17, "PAT-1017", "Impressora", "LaserJet M404", 11, "2021-04-19", 2190.0, "em uso"),
    (18, "PAT-1018", "Impressora", "EcoTank L3250", 5, "2023-07-11", 1280.0, "em uso"),
    (19, "PAT-1019", "Impressora", "Brother 8157", 3, "2018-10-02", 1750.0, "em uso"),
    (20, "PAT-1020", "Impressora", "Multifuncional MX", None, "2017-03-09", 1590.0, "baixado"),
    (21, "PAT-1021", "Monitor", "24 pol P2422H", 4, "2023-02-14", 980.0, "em uso"),
    (22, "PAT-1022", "Monitor", "24 pol P2422H", 4, "2023-02-14", 980.0, "em uso"),
    (23, "PAT-1023", "Monitor", "27 pol U2723", 13, "2024-05-06", 2150.0, "em uso"),
    (24, "PAT-1024", "Monitor", "22 pol E2222", 1, None, 650.0, "em uso"),
    (25, "PAT-1025", "Servidor", "PowerEdge R750", 17, "2023-10-23", 28500.0, "em uso"),
    (26, "PAT-1026", "Servidor", "PowerEdge R650", 17, "2022-01-17", 19800.0, "em uso"),
    (27, "PAT-1027", "Servidor", "ProLiant DL20", 17, "2020-07-28", 12900.0, "em uso"),
    (28, "PAT-1028", "Roteador", "Archer AX55", 17, "2024-01-09", 780.0, "em uso"),
    (29, "PAT-1029", "Switch", "Catalyst 2960", 17, "2019-12-05", 5400.0, "em uso"),
    (30, "PAT-1030", "Switch", "SG350-28", 14, "2022-06-21", 3900.0, "em uso"),
    (31, "PAT-1031", "Nobreak", "SMS Station II", 17, "2021-11-30", 1450.0, "em uso"),
    (32, "PAT-1032", "Nobreak", "APC Back-UPS", None, None, None, "estoque"),
]
CHAMADOS = [
    (1, "Impressora não imprime", 16, 3, "alta", "resolvido", "2026-01-20", "2026-01-23"),
    (2, "Notebook não liga", 8, 5, "critica", "resolvido", "2026-02-25", "2026-03-03"),
    (3, "Esqueci a senha do e-mail", None, 2, "baixa", "resolvido", "2026-04-02", "2026-04-04"),
    (4, "Computador muito lento", 10, 4, "media", "resolvido", "2026-05-05", "2026-05-10"),
    (5, "Servidor de arquivos fora do ar", 25, 8, "critica", "resolvido", "2026-02-01", "2026-02-08"),
    (6, "Impressora com papel enroscado", 17, 2, "media", "resolvido", "2026-03-06", "2026-03-09"),
    (7, "Instalar o pacote Office", 5, 9, "baixa", "resolvido", "2026-04-11", "2026-04-17"),
    (8, "Sem acesso ao Wi-Fi", None, 6, "alta", "resolvido", "2026-01-05", "2026-01-05"),
    (9, "Monitor com imagem piscando", 21, 4, "media", "resolvido", "2026-02-10", "2026-02-14"),
    (10, "Troca de toner da impressora", 16, 13, "baixa", "resolvido", "2026-03-18", "2026-03-25"),
    (11, "VPN não conecta", None, 12, "alta", "resolvido", "2026-04-20", "2026-04-21"),
    (12, "Teclado com teclas travando", 12, 2, "baixa", "cancelado", "2026-01-17", "2026-01-18"),
    (13, "Switch com porta queimada", 29, 15, "alta", "resolvido", "2026-02-19", "2026-02-26"),
    (14, "Backup do servidor falhou", 26, 8, "critica", "resolvido", "2026-03-27", "2026-03-29"),
    (15, "Notebook com tela quebrada", 3, 10, "media", "resolvido", "2026-05-02", "2026-05-08"),
    (16, "Impressora offline na rede", 19, 14, "media", "resolvido", "2026-01-26", "2026-01-27"),
    (17, "Criar usuário para funcionário novo", None, 1, "baixa", "resolvido", "2026-03-03", "2026-03-07"),
    (18, "Notebook esquentando demais", 8, 17, "media", "resolvido", "2026-04-05", "2026-04-12"),
    (19, "Computador reiniciando sozinho", 14, 6, "alta", "resolvido", "2026-05-11", "2026-05-12"),
    (20, "Instalar impressora nova", 18, 9, "baixa", "resolvido", "2026-02-04", "2026-02-09"),
    (21, "Bateria do notebook não carrega", 1, 12, "media", "andamento", "2026-05-22", None),
    (22, "Troca de monitor", 23, 18, "baixa", "andamento", "2026-06-02", None),
    (23, "ERP muito lento", None, 5, "alta", "andamento", "2026-06-11", None),
    (24, "Impressora imprime borrado", 16, 14, "media", "andamento", "2026-05-25", None),
    (25, "Queda de energia no rack", 29, 15, "critica", "andamento", "2026-06-03", None),
    (26, "Computador sem som", 15, 7, "baixa", "andamento", "2026-06-14", None),
    (27, "Notebook sem internet", 2, None, "alta", "aberto", "2026-05-26", None),
    (28, "Instalar antivírus", 4, None, "media", "aberto", "2026-06-06", None),
    (29, "Impressora mudou de nome na rede", 17, None, "baixa", "aberto", "2026-05-18", None),
    (30, "Liberar acesso à pasta do financeiro", None, None, "media", "aberto", "2026-05-29", None),
    (31, "Configurar notebook novo", 9, 1, "media", "aberto", "2026-06-07", None),
    (32, "Impressora multifuncional sem scanner", 20, 14, "baixa", "cancelado", "2026-03-12", "2026-03-15"),
    (33, "Notebook não reconhece o carregador", 6, 18, "media", "resolvido", "2026-04-17", "2026-04-21"),
    (34, "Disco cheio no computador", 15, 7, "baixa", "resolvido", "2026-01-11", "2026-01-18"),
    (35, "Falha ao imprimir relatório", 17, None, "alta", "aberto", "2026-05-21", None),
    (36, "Atualização do Windows travada", 4, 19, "media", "cancelado", "2026-02-16", "2026-02-17"),
    (37, "Pedido de e-mail para estagiário", None, None, "baixa", "aberto", "2026-05-30", None),
    (38, "Câmera da reunião sem imagem", 3, 10, "baixa", "cancelado", "2026-03-21", "2026-03-24"),
    (39, "Cabo de rede rompido", 29, 15, "alta", "resolvido", "2026-04-26", "2026-05-01"),
    (40, "Notebook com vírus", 1, 12, "critica", "aberto", "2026-06-10", None),
]
_DADOS = {"setores": SETORES, "tecnicos": TECNICOS, "equipamentos": EQUIPAMENTOS, "chamados": CHAMADOS}

Exercicio = namedtuple("Exercicio", "id nivel titulo enunciado dica solucao ordenado", defaults=(False,))
# ordenado=True: a ordem das linhas também conta na correção
EXERCICIOS = [
    Exercicio("setores", INICIANTE, "Nome e andar dos setores",
              "Na tabela setores, mostre o nome e o andar de todos os setores.",
              "SELECT coluna1, coluna2 FROM tabela. Escreva só as duas colunas pedidas, nessa ordem: o * traria todas.",
              "SELECT nome, andar\nFROM setores"),
    Exercicio("notebooks", INICIANTE, "Só os notebooks",
              "Na tabela equipamentos, mostre o patrimônio e o modelo dos equipamentos do tipo 'Notebook'.",
              "Filtre as linhas com WHERE coluna = 'texto'. Texto vai entre aspas simples.",
              "SELECT patrimonio, modelo\nFROM equipamentos\nWHERE tipo = 'Notebook'"),
    Exercicio("salarios", INICIANTE, "Salários, do maior ao menor",
              "Na tabela tecnicos, mostre o nome e o salário de todos os técnicos, do maior salário para o menor.",
              "ORDER BY coluna ordena o resultado. Sem nada, a ordem é do menor para o maior; DESC inverte.",
              "SELECT nome, salario\nFROM tecnicos\nORDER BY salario DESC", True),
    Exercicio("mais_caros", INICIANTE, "Os 3 equipamentos mais caros",
              "Na tabela equipamentos, mostre o patrimônio e o valor dos 3 equipamentos mais caros, do mais caro para o mais barato.",
              "Ordene pelo valor (do maior para o menor) e só depois corte com LIMIT 3. Sem a ordem, o LIMIT pega 3 linhas quaisquer.",
              "SELECT patrimonio, valor\nFROM equipamentos\nORDER BY valor DESC\nLIMIT 3", True),
    Exercicio("abertos", INICIANTE, "Quantos chamados abertos",
              "Na tabela chamados, quantos chamados estão com o status 'aberto'? O resultado é um número só.",
              "COUNT(*) conta linhas. Use WHERE para contar só as que têm o status pedido.",
              "SELECT COUNT(*)\nFROM chamados\nWHERE status = 'aberto'"),
    Exercicio("tipos", INTERMEDIARIO, "Tipos de equipamento",
              "Quais tipos de equipamento existem? Mostre cada tipo uma única vez.",
              "DISTINCT logo depois do SELECT tira as linhas repetidas.",
              "SELECT DISTINCT tipo\nFROM equipamentos"),
    Exercicio("impressora", INTERMEDIARIO, "Chamados de impressora",
              "Mostre o id e o título dos chamados que têm a palavra 'impressora' no título, em qualquer parte do texto.",
              "LIKE procura um pedaço de texto, e o % vale por 'qualquer coisa': '%abc%' acha abc em qualquer posição. No SQLite o LIKE ignora maiúsculas e minúsculas.",
              "SELECT id, titulo\nFROM chamados\nWHERE titulo LIKE '%impressora%'"),
    Exercicio("marco", INTERMEDIARIO, "Chamados de março de 2026",
              "Mostre o id e a data de abertura (aberto_em) dos chamados abertos em março de 2026.",
              "As datas são texto no formato AAAA-MM-DD, então dá para usar BETWEEN '2026-03-01' AND '2026-03-31' ou strftime('%Y-%m', aberto_em).",
              "SELECT id, aberto_em\nFROM chamados\nWHERE aberto_em BETWEEN '2026-03-01' AND '2026-03-31'"),
    Exercicio("equip_setor", INTERMEDIARIO, "Equipamento e seu setor",
              "Mostre o patrimônio de cada equipamento e o nome do setor onde ele está. Equipamento sem setor (guardado no estoque) não entra.",
              "JOIN liga duas tabelas por uma coluna em comum: equipamentos.setor_id aponta para setores.id. Apelidos (equipamentos e, setores s) encurtam o texto.",
              "SELECT e.patrimonio, s.nome\nFROM equipamentos e\nJOIN setores s ON s.id = e.setor_id"),
    Exercicio("por_tecnico", INTERMEDIARIO, "Chamados por técnico",
              "Quantos chamados cada técnico atendeu? Mostre o nome do técnico e o total de chamados dele (qualquer status). Só aparecem os técnicos que atenderam pelo menos um.",
              "Ligue chamados e tecnicos com JOIN e agrupe com GROUP BY: o COUNT(*) conta as linhas de cada grupo.",
              "SELECT t.nome, COUNT(*)\nFROM chamados c\nJOIN tecnicos t ON t.id = c.tecnico_id\nGROUP BY t.id, t.nome"),
    Exercicio("setores_cheios", INTERMEDIARIO, "Setores com muitos equipamentos",
              "Quais setores têm mais de 2 equipamentos? Mostre o nome do setor e a quantidade de equipamentos dele.",
              "WHERE filtra as linhas antes de agrupar. Para filtrar pelo resultado do COUNT, depois do GROUP BY, use HAVING.",
              "SELECT s.nome, COUNT(*)\nFROM setores s\nJOIN equipamentos e ON e.setor_id = s.id\nGROUP BY s.id, s.nome\nHAVING COUNT(*) > 2"),
    Exercicio("acima_media", AVANCADO, "Salário acima da média",
              "Quais técnicos ganham mais do que a média de salário de todos os técnicos? Mostre o nome e o salário.",
              "Calcule a média numa subconsulta, entre parênteses, e compare com ela no WHERE: salario > (SELECT ...).",
              "SELECT nome, salario\nFROM tecnicos\nWHERE salario > (SELECT AVG(salario) FROM tecnicos)"),
    Exercicio("criticos", AVANCADO, "Técnicos de chamado crítico",
              "Quais técnicos atenderam pelo menos um chamado de prioridade 'critica'? Mostre o nome de cada técnico uma única vez.",
              "Uma subconsulta com IN devolve os técnicos dos chamados críticos: WHERE id IN (SELECT ...). Assim ninguém aparece repetido.",
              "SELECT nome\nFROM tecnicos\nWHERE id IN (SELECT tecnico_id FROM chamados WHERE prioridade = 'critica')"),
    Exercicio("sem_chamado", AVANCADO, "Equipamentos sem chamado",
              "Quais equipamentos nunca tiveram nenhum chamado? Mostre o patrimônio.",
              "O LEFT JOIN mantém todos os equipamentos e deixa NULL nas colunas do chamado quando não há nenhum; procure esse NULL com IS NULL. "
              "Cuidado: NOT IN não funciona quando a lista tem NULL.",
              "SELECT e.patrimonio\nFROM equipamentos e\nLEFT JOIN chamados c ON c.equipamento_id = e.id\nWHERE c.id IS NULL"),
    Exercicio("idade_equip", AVANCADO, "Faixa de idade do equipamento",
              "Para cada equipamento, mostre o patrimônio e a faixa de idade pela data de compra: 'Novo' (2024 ou depois), 'Recente' (2022 ou 2023), "
              "'Antigo' (antes de 2022) e 'Sem data' (quando a data de compra é NULL).",
              "CASE WHEN condição THEN 'texto' ... ELSE 'texto' END cria uma coluna nova; vale o primeiro WHEN verdadeiro. Datas são texto: data_compra >= '2024-01-01'.",
              "SELECT patrimonio,\n  CASE\n    WHEN data_compra IS NULL THEN 'Sem data'\n    WHEN data_compra >= '2024-01-01' THEN 'Novo'\n"
              "    WHEN data_compra >= '2022-01-01' THEN 'Recente'\n    ELSE 'Antigo'\n  END\nFROM equipamentos"),
]
_POR_ID = {e.id: e for e in EXERCICIOS}
Resultado = namedtuple("Resultado", "colunas linhas truncado")


class ErroSql(Exception):
    """Consulta que não pôde rodar; a mensagem já vem em português simples."""


def exercicio(id_do_exercicio):
    if id_do_exercicio not in _POR_ID:
        raise ValueError(f"exercício desconhecido: {id_do_exercicio}")
    return _POR_ID[id_do_exercicio]


# --- Banco de exercícios e execução segura ---
def criar_banco():
    """Banco novo na memória, com as 4 tabelas e os dados fixos. Cada uso cria o seu: nada que alguém fizer sobra para o próximo."""
    con = sqlite3.connect(":memory:", isolation_level=None)
    con.executescript(ESQUEMA)
    for tabela, linhas in _DADOS.items():
        con.executemany(f"INSERT INTO {tabela} VALUES ({', '.join('?' * len(linhas[0]))})", linhas)
    return con


_LEITURA = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def _proteger(con, segundos):
    """Deixa a conexão só para leitura, com prazo e tamanho máximo de texto (sem isso um hex(randomblob(...)) montaria gigabytes)."""
    prazo = time.monotonic() + segundos
    con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
    con.set_authorizer(lambda acao, *_: sqlite3.SQLITE_OK if acao in _LEITURA else sqlite3.SQLITE_DENY)
    # shortcut: só o prazo freia uma ordenação gigante na memória; se virar problema, limitar também o tamanho do banco temporário
    con.set_progress_handler(lambda: time.monotonic() > prazo, 10_000)


_TRADUCOES = [  # (trecho da mensagem do SQLite, texto em português)
    (r"no such table: (.+)", "A tabela '{0}' não existe. Clique em “Ver tabelas” para ver os nomes certos."),
    (r"no such column: (.+)", "A coluna '{0}' não existe. Confira os nomes em “Ver tabelas”."),
    (r"ambiguous column name: (.+)", "A coluna '{0}' existe em mais de uma tabela. Diga de qual: tabela.coluna (ou apelido.coluna)."),
    (r'near "(.*)": syntax error', "Erro de escrita (sintaxe) perto de '{0}'. Confira vírgulas, parênteses e a ordem SELECT ... FROM ... WHERE ..."),
    (r"incomplete input", "A consulta está incompleta: falta algo no fim (um nome de tabela, um parêntese ou uma aspa)."),
    (r"unrecognized token", "Tem um texto sem fechar as aspas (ou um símbolo que o SQL não conhece)."),
    (r"not authorized|authorization denied", "Esta instrução não é permitida aqui: dá para fazer só consultas de leitura (SELECT)."),
    (r"only execute one statement", "Rode uma instrução por vez: deixe só uma consulta na caixa."),
    (r"interrupted", "A consulta demorou mais de {s} segundos e foi interrompida. Confira se ela não tem um laço sem fim ou uma junção sem filtro."),
    (r"misuse of aggregate", "Uma função de resumo (COUNT, SUM, AVG...) está no lugar errado. Para filtrar pelo resultado dela, use HAVING no lugar do WHERE."),
    (r"no tables specified", "Faltou dizer de qual tabela vêm os dados (FROM tabela)."),
    (r"no such function: (.+)", "A função '{0}' não existe no SQLite."),
    (r"sub-select returns (\d+) columns", "A subconsulta devolve {0} colunas, mas aqui ela só pode devolver uma."),
    (r"too big", "O texto ou valor gerado é grande demais."),
]


def traduzir_erro(erro, segundos=PRAZO_SEG):
    """Erro do SQLite em português simples; o que não está na lista mostra a mensagem original."""
    texto = str(erro)
    for padrao, mensagem in _TRADUCOES:
        achou = re.search(padrao, texto)
        if achou:
            return mensagem.format(*achou.groups(), s=f"{segundos:g}")
    return f"Erro do SQLite: {texto}"


def executar(sql, limite=LIMITE_LINHAS, segundos=PRAZO_SEG):
    """Roda uma consulta de leitura no banco de exercícios. Devolve Resultado(colunas, linhas, truncado) (truncado = tinha mais linhas que
    o limite) ou levanta ErroSql com a explicação em português."""
    if not sql.strip():
        raise ErroSql("Escreva uma consulta primeiro.")
    con = criar_banco()
    try:
        _proteger(con, segundos)
        cursor = con.execute(sql)
        if cursor.description is None:  # Só comentário: o SQLite aceita e não devolve nada
            raise ErroSql("Escreva uma consulta SELECT.")
        linhas = cursor.fetchmany(limite + 1)
        return Resultado([c[0] for c in cursor.description], linhas[:limite], len(linhas) > limite)
    except (sqlite3.Error, OverflowError, ValueError) as erro:
        raise ErroSql(traduzir_erro(erro, segundos)) from erro
    finally:
        con.close()


def texto_das_tabelas():
    """O que a janela 'Ver tabelas' mostra: cada tabela com colunas, tipo e para onde as colunas _id apontam."""
    con = criar_banco()
    try:
        blocos = []
        for nome in _DADOS:
            ligacoes = {c[3]: f"{c[2]}.{c[4]}" for c in con.execute(f"PRAGMA foreign_key_list({nome})")}
            colunas = [f"    {c[1]:<16}{c[2]:<9}{'→ ' + ligacoes[c[1]] if c[1] in ligacoes else ''}".rstrip() for c in con.execute(f"PRAGMA table_info({nome})")]
            blocos.append(f"{nome}  ({con.execute(f'SELECT COUNT(*) FROM {nome}').fetchone()[0]} linhas)\n" + "\n".join(colunas))
    finally:
        con.close()
    return "\n\n".join(blocos) + "\n\nDatas são texto no formato AAAA-MM-DD. NULL quer dizer “sem valor”."


# --- Correção ---
def _normalizar(linha):
    """Número com decimais vale com 2 casas (5133.333 e 5133.33 são o mesmo resultado); o resto fica como veio."""
    return tuple(round(v, 2) if isinstance(v, float) else v for v in linha)


def conferir(ex, resultado):
    """(deu certo, mensagem). Compara o resultado do usuário com o que a solução do exercício devolve, sem entregar a solução: diz só o
    que difere (colunas, quantidade de linhas, faltam ou sobram linhas, ordem). Nome de coluna não conta; a ordem só conta se ex.ordenado."""
    if resultado.truncado:
        return False, f"O resultado tem mais de {LIMITE_CONFERIR} linhas. Confira o filtro (WHERE) e as ligações (JOIN)."
    esperado = executar(ex.solucao, limite=LIMITE_CONFERIR)
    if len(resultado.colunas) != len(esperado.colunas):
        return False, f"O resultado tem {len(resultado.colunas)} coluna(s), mas o enunciado pede {len(esperado.colunas)}."
    # shortcut: texto é comparado exatamente (maiúsculas e espaços contam), afrouxar se a prática mostrar que atrapalha
    obtido, certo = [_normalizar(l) for l in resultado.linhas], [_normalizar(l) for l in esperado.linhas]
    faltam, sobram = Counter(certo) - Counter(obtido), Counter(obtido) - Counter(certo)
    if faltam or sobram:
        partes = [f"O resultado tem {len(obtido)} linha(s), mas o esperado tem {len(certo)}."] if len(obtido) != len(certo) else []
        if faltam:
            partes.append(f"Faltam {sum(faltam.values())} linha(s) que deveriam aparecer.")
        if sobram:
            partes.append(f"Sobram {sum(sobram.values())} linha(s) que não deveriam aparecer.")
        return False, " ".join(partes + ["Confira o filtro, os valores e a ordem das colunas."])
    if ex.ordenado and obtido != certo:
        return False, "As linhas estão certas, mas a ordem não é a que o enunciado pede."
    return True, f"Correto! O resultado bate com o esperado ({len(certo)} linha(s))."


# --- Progresso (no banco do app) ---
def estado(id_do_exercicio):
    """'resolvido', 'visto' (olhou a solução e não resolveu) ou '' (ainda não)."""
    return cand_db.meta_obter(PREFIXO + exercicio(id_do_exercicio).id, "")


def marcar_resolvido(id_do_exercicio):
    cand_db.meta_salvar(PREFIXO + exercicio(id_do_exercicio).id, "resolvido")


def marcar_visto(id_do_exercicio):
    """Ver a solução não vale como resolver, e não tira o ✔ de quem já tinha resolvido."""
    if estado(id_do_exercicio) != "resolvido":
        cand_db.meta_salvar(PREFIXO + exercicio(id_do_exercicio).id, "visto")


def resolvidos():
    return sum(estado(e.id) == "resolvido" for e in EXERCICIOS)
