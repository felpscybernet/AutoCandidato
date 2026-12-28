"""Preparar meu GitHub: o checklist (14 itens, pesos, nota e marcas no banco), o gerador de README (só o que a pessoa escreveu, [preencha] no que
falta) e a janela. Nada real: pasta temporária, janela escondida (nenhuma janela aparece na tela), sem internet, sem IA e sem arquivo de verdade."""
import ast
import inspect
import os
import re
import sqlite3
import tempfile
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.portfolio as portfolio
import modules.portfolio_github as pg
import modules.portfolio_github_gui as pg_gui
import modules.ui_tema as tema

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
PALAVRAS = lambda texto: set(re.findall(r"\w+", texto.lower()))
# Tudo o que o README tem além do que a pessoa escreveu. Escrito à mão aqui: palavra nova no esqueleto do gerador faz o teste falhar
ESQUELETO = PALAVRAS("preencha nome do projeto escreva uma frase dizendo qual problema o resolve liste as tecnologias que você usou os passos para "
                     "instalar e rodar conte aprendeu fazendo este demonstração veja funcionando tecnologias como rodar o que aprendi próximos "
                     "passos licença está sob a licença https")
# Nomes de tecnologia, comando ou resultado que o gerador jamais pode acrescentar sozinho
PROIBIDAS = PALAVRAS("python java javascript typescript sql sqlite mysql postgres docker git github linux windows api flask django react node html "
                     "css excel pip npm requirements install clone teste testes test pytest unittest funcionalidade resultado usuários clientes "
                     "melhorei reduzi aumentei")
COMPLETO = dict(nome="Controle de Chamados", resolve="Registra os chamados de suporte e mostra os que estão atrasados.",
                tecnologias="Python, SQLite, Tkinter", como_rodar="1. Instale o Python.\n2. Rode `python app.py`.",
                aprendi="Aprendi a modelar tabelas e a escrever testes.", proximos="- Exportar para Excel", demo="meusite.github.io/chamados",
                licenca="MIT")


class TestItens(unittest.TestCase):
    def test_14_itens_em_4_grupos_e_os_pesos_somam_100(self):
        self.assertEqual(len(pg.ITENS), 14)
        self.assertEqual(sum(i.peso for i in pg.ITENS), 100)
        self.assertEqual(pg.GRUPOS, ("Perfil", "Projetos", "Código", "Extras"))
        self.assertEqual([sum(i.grupo == g for i in pg.ITENS) for g in pg.GRUPOS], [4, 5, 3, 2])
        ordem = [pg.GRUPOS.index(i.grupo) for i in pg.ITENS]
        self.assertEqual(ordem, sorted(ordem))  # Os itens de um grupo ficam juntos, na ordem dos grupos
        self.assertEqual(len({i.id for i in pg.ITENS}), 14)
        self.assertEqual(len({i.titulo for i in pg.ITENS}), 14)
        self.assertTrue(all(i.peso > 0 for i in pg.ITENS))

    def test_o_segredo_exposto_e_o_que_mais_pesa(self):
        self.assertEqual(max(pg.ITENS, key=lambda i: i.peso).id, "sem_segredos")

    def test_cada_item_diz_por_que_importa_e_como_fazer_em_termos_gerais(self):
        for i in pg.ITENS:
            with self.subTest(item=i.id):
                self.assertGreater(len(i.titulo), 8)
                self.assertTrue(40 < len(i.por_que) <= 260, len(i.por_que))
                self.assertTrue(40 < len(i.como_fazer) <= 340, len(i.como_fazer))
                self.assertIsNone(re.search(r"@\w|https?://|www\.|\d{4}[- ]?\d{4}", " ".join((i.titulo, i.por_que, i.como_fazer))), "sem e-mail, link nem telefone")

    def test_os_itens_pedidos_estao_na_lista(self):
        titulos = " | ".join(i.titulo.lower() for i in pg.ITENS)
        for trecho in ("foto e nome", "bio", "linkedin", "readme do perfil", "projetos fixados", "readme claro", "testes", "demonstração", "descrição curta",
                       "commits", "segredo", ".gitignore", "licença", "tópicos", "problema real"):
            self.assertIn(trecho, titulos)

    def test_item_desconhecido_e_recusado(self):
        self.assertEqual(pg.item("bio").peso, 8)
        with self.assertRaises(ValueError):
            pg.item("nao_existe")


class TestChecklist(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_nenhum_marcado_e_zero_e_todos_marcados_e_cem(self):
        self.assertEqual((pg.nota(), pg.marcados()), (0, set()))
        for i in pg.ITENS:
            pg.marcar(i.id)
        self.assertEqual((pg.nota(), pg.marcados()), (100, {i.id for i in pg.ITENS}))
        self.assertEqual(pg.pendentes(), [])

    def test_itens_com_pesos_diferentes_somam_so_o_que_esta_marcado(self):
        self.assertEqual(pg.marcar("sem_segredos"), 13)
        self.assertEqual(pg.marcar("foto_nome"), 18)
        self.assertEqual(pg.marcar("bio"), 26)
        self.assertEqual(pg.marcar("foto_nome", False), 21)
        self.assertEqual(pg.marcar("sem_segredos"), 21)  # Marcar de novo o mesmo item não soma duas vezes
        self.assertEqual(pg.marcar("topicos", False), 21)  # Desmarcar o que nunca foi marcado não muda nada
        self.assertEqual((pg.nota(), pg.marcados()), (21, {"sem_segredos", "bio"}))
        self.assertEqual(pg.nota({"readme_projetos", "topicos"}), 16)  # Conta de ids, sem ler o banco

    def test_marcas_e_nota_ficam_no_banco_do_app_com_o_prefixo(self):
        pg.marcar("bio")
        pg.marcar("testes")
        self.assertEqual(cand_db.meta_obter("portfolio_github:marca:bio"), "1")
        self.assertEqual(cand_db.meta_obter(pg.CHAVE_NOTA), "15")
        pg.marcar("bio", False)
        self.assertEqual(cand_db.meta_obter("portfolio_github:marca:bio"), "0")
        self.assertEqual(cand_db.meta_obter("portfolio_github:nota"), "7")
        self.assertEqual({c for c, _ in cand_db.meta_com_prefixo("portfolio_github:")},
                         {"portfolio_github:marca:bio", "portfolio_github:marca:testes", "portfolio_github:nota"})
        self.assertEqual(pg.marcados(), {"testes"})  # Lê o banco, não a memória

    def test_valor_estranho_ou_item_que_nao_existe_mais_nao_conta(self):
        for lixo in ("sim", "2", "true", "1 ", "0", " "):
            cand_db.meta_salvar("portfolio_github:marca:bio", lixo)
            self.assertEqual(pg.marcados(), set(), repr(lixo))
        cand_db.meta_salvar("portfolio_github:marca:item_de_uma_versao_antiga", "1")
        cand_db.meta_salvar(pg.CHAVE_NOTA, "999")  # A nota guardada nunca manda: a conta sempre vem das marcas
        self.assertEqual((pg.marcados(), pg.nota()), (set(), 0))
        cand_db.meta_salvar("portfolio_github:marca:bio", "1")
        self.assertEqual((pg.marcados(), pg.nota()), ({"bio"}, 8))

    def test_item_desconhecido_e_recusado_sem_gravar_nada(self):
        with self.assertRaises(ValueError):
            pg.marcar("nao_existe")
        self.assertEqual(cand_db.meta_com_prefixo("portfolio_github:"), [])

    def test_pendentes_vem_do_mais_pesado_e_o_empate_segue_a_ordem_da_lista(self):
        pendentes = pg.pendentes()
        self.assertEqual([i.peso for i in pendentes], sorted((i.peso for i in pg.ITENS), reverse=True))
        self.assertEqual(pendentes[0].id, "sem_segredos")
        for peso in {i.peso for i in pg.ITENS}:
            self.assertEqual([i.id for i in pendentes if i.peso == peso], [i.id for i in pg.ITENS if i.peso == peso], peso)
        pg.marcar("sem_segredos")
        self.assertEqual(pg.pendentes()[0].id, "readme_projetos")
        self.assertEqual(len(pg.pendentes()), 13)

    def test_resumo_diz_quantos_faltam_e_por_qual_comecar(self):
        self.assertEqual(pg.resumo(), "Faltam 14 itens; comece pelo mais pesado: Nenhum segredo (senha, chave, token) nos repositórios (vale 13 pontos).")
        pg.marcar("sem_segredos")
        self.assertEqual(pg.resumo(), "Faltam 13 itens; comece pelo mais pesado: Cada projeto fixado tem um README claro (vale 12 pontos).")
        for i in pg.ITENS:
            if i.id != "topicos":
                pg.marcar(i.id)
        self.assertEqual(pg.resumo(), "Falta 1 item: Tópicos (topics) nos repositórios (vale 4 pontos).")
        pg.marcar("topicos")
        self.assertIn("Tudo marcado", pg.resumo())


class TestReadme(unittest.TestCase):
    def test_readme_completo_com_todas_as_secoes_na_ordem(self):
        esperado = """# Controle de Chamados

Registra os chamados de suporte e mostra os que estão atrasados.

## Demonstração

Veja funcionando: https://meusite.github.io/chamados

## Tecnologias

- Python
- SQLite
- Tkinter

## Como rodar

1. Instale o Python.
2. Rode `python app.py`.

## O que aprendi

Aprendi a modelar tabelas e a escrever testes.

## Próximos passos

- Exportar para Excel

## Licença

Este projeto está sob a licença MIT.
"""
        texto = pg.gerar_readme(**COMPLETO)
        self.assertEqual(texto, esperado)
        self.assertEqual(pg.pendencias(texto), 0)

    def test_sem_nada_so_o_esqueleto_com_preencha_visivel_e_as_secoes_opcionais_de_fora(self):
        texto = pg.gerar_readme()
        self.assertEqual(pg.pendencias(texto), 5)  # Nome, frase, tecnologias, como rodar e o que aprendi
        self.assertTrue(texto.startswith("# [preencha] Nome do projeto\n\n[preencha] "))
        for secao in ("## Tecnologias\n\n[preencha] ", "## Como rodar\n\n[preencha] ", "## O que aprendi\n\n[preencha] "):
            self.assertIn(secao, texto)
        for fora in ("Demonstração", "Próximos passos", "Licença", "MIT"):
            self.assertNotIn(fora, texto)
        self.assertEqual(PALAVRAS(texto) & PROIBIDAS, set())

    def test_cada_campo_preenchido_tira_o_seu_preencha_e_so_o_dele(self):
        vazio = dict(nome="", resolve="", tecnologias="", como_rodar="", aprendi="")
        for campo, valor in (("nome", "Meu app"), ("resolve", "Faz uma coisa"), ("tecnologias", "Zumbi"), ("como_rodar", "Abra o programa"),
                             ("aprendi", "Aprendi a ver")):
            with self.subTest(campo=campo):
                texto = pg.gerar_readme(**{**vazio, campo: valor})
                self.assertEqual(pg.pendencias(texto), 4)
                self.assertIn(valor, texto)

    def test_texto_so_com_espacos_vale_como_vazio(self):
        texto = pg.gerar_readme(nome="  ", resolve="\n", tecnologias=" , ; ", como_rodar="\n\n", aprendi="  \r\n ", proximos=" \n", demo="  ", licenca="Nenhuma")
        self.assertEqual(texto, pg.gerar_readme())
        self.assertEqual(pg.gerar_readme(nome=None, resolve=None, tecnologias=None, como_rodar=None, aprendi=None, proximos=None, demo=None), pg.gerar_readme())

    def test_nada_alem_do_esqueleto_e_do_que_foi_escrito(self):
        escrito = PALAVRAS(" ".join(COMPLETO.values()))
        texto = pg.gerar_readme(**COMPLETO)
        self.assertEqual(PALAVRAS(texto) - escrito - ESQUELETO, set())
        # Com campos que não citam nenhuma tecnologia, nenhum nome de tecnologia, comando ou resultado aparece sozinho
        for campos in ({}, {"nome": "Zebra"}, {"tecnologias": "Zumbi, Xilofone"}, {"resolve": "Faz uma coisa", "aprendi": "Aprendi a ver",
                                                                                  "licenca": "MIT", "demo": "abc.de", "proximos": "Mais"}):
            texto = pg.gerar_readme(**campos)
            sozinhas = PALAVRAS(texto) - PALAVRAS(" ".join(campos.values()))
            self.assertEqual(sozinhas & PROIBIDAS, set(), campos)
            self.assertEqual(sozinhas - ESQUELETO, set(), campos)

    def test_tecnologias_so_as_escritas_uma_por_item_sem_repetir(self):
        casos = {"Python, SQLite": ["Python", "SQLite"], "python;Python,  PYTHON ": ["python"], "Python\nSQLite\n\n": ["Python", "SQLite"],
                 "- Python\n* SQLite\n• Git": ["Python", "SQLite", "Git"], "CI/CD, HTML/CSS": ["CI/CD", "HTML/CSS"], "": [], " , ;": [],
                 "C++, C#, .NET": ["C++", "C#", ".NET"], "-Net, *nix": ["-Net", "*nix"], None: [], "Visual  Basic": ["Visual Basic"]}
        for texto, esperado in casos.items():
            self.assertEqual(pg.lista_de_tecnologias(texto), esperado, repr(texto))
        readme = pg.gerar_readme(tecnologias="Zumbi, Xilofone, zumbi")
        self.assertIn("## Tecnologias\n\n- Zumbi\n- Xilofone\n\n## Como rodar", readme)

    def test_a_lista_de_tecnologias_nao_e_completada_com_o_que_aparece_nos_outros_campos(self):
        texto = pg.gerar_readme(nome="App Python", resolve="Usa SQL e Docker", tecnologias="Zumbi", como_rodar="Instale o Git e o Node",
                                aprendi="Aprendi React", proximos="Trocar para Linux", demo="meusite.com/java")
        self.assertEqual(texto.split("## Tecnologias\n\n")[1].split("\n\n## ")[0], "- Zumbi")

    def test_o_modelo_comentado_nao_vira_texto_do_projeto(self):
        texto = pg.gerar_readme(como_rodar=pg.MODELO_COMO_RODAR)
        self.assertIn("## Como rodar\n\n[preencha] ", texto)  # Modelo sem mexer: é como se estivesse vazio
        for exemplo in ("git clone", "<comando", "cd ", "MODELO", "<!--"):
            self.assertNotIn(exemplo, texto)
        escrito = pg.gerar_readme(como_rodar=pg.MODELO_COMO_RODAR + "\n1. Abra o programa.\n")
        self.assertIn("## Como rodar\n\n1. Abra o programa.\n\n## O que aprendi", escrito)
        self.assertNotIn("git clone", escrito)

    def test_comentario_nao_fechado_nao_esconde_o_resto_do_readme(self):
        solto = pg.gerar_readme(como_rodar="<!-- esqueci de fechar\n1. Abra o programa.")
        self.assertNotIn("<!--", solto)
        self.assertIn("1. Abra o programa.", solto)
        self.assertNotIn("-->", pg.gerar_readme(como_rodar="1. Abra o programa. -->"))
        meio = pg.gerar_readme(como_rodar="Antes\n\n<!-- nota -->\n\nDepois")
        self.assertIn("## Como rodar\n\nAntes\n\nDepois\n\n", meio)  # Sem linhas em branco a mais

    def test_nome_com_cerquilha_e_frase_com_varias_linhas_viram_uma_linha_so(self):
        texto = pg.gerar_readme(nome="## Meu   projeto\n", resolve="Faz uma coisa\ne outra\r\ncoisa.")
        self.assertTrue(texto.startswith("# Meu projeto\n\nFaz uma coisa e outra coisa.\n\n"))

    def test_licenca_so_mit_ou_nenhuma(self):
        self.assertNotIn("Licença", pg.gerar_readme(licenca="Nenhuma"))
        self.assertTrue(pg.gerar_readme(licenca="MIT").endswith("## Licença\n\nEste projeto está sob a licença MIT.\n"))
        self.assertEqual(pg.LICENCAS, ("Nenhuma", "MIT"))
        for invalida in ("GPL", "mit", "", None):
            with self.assertRaises(ValueError):
                pg.gerar_readme(licenca=invalida)

    def test_demonstracao_so_com_link_e_o_https_so_entra_quando_falta(self):
        casos = {"meusite.github.io/app": "https://meusite.github.io/app", "http://exemplo.com/a": "http://exemplo.com/a", "https://x.dev": "https://x.dev",
                 "  meusite.com/app \n": "https://meusite.com/app", "veja no meu canal": "veja no meu canal", "localhost": "localhost",
                 "meusite.com:8080/app": "https://meusite.com:8080/app"}
        for entrada, esperado in casos.items():
            self.assertIn(f"## Demonstração\n\nVeja funcionando: {esperado}\n", pg.gerar_readme(demo=entrada), entrada)
        for vazio in ("", "   ", None):
            self.assertNotIn("Demonstração", pg.gerar_readme(demo=vazio))

    def test_proximos_passos_so_com_texto(self):
        self.assertNotIn("Próximos passos", pg.gerar_readme(proximos="  \n"))
        self.assertIn("## Próximos passos\n\n- Mais um\n- Outro\n", pg.gerar_readme(proximos="\n- Mais um\r\n- Outro\n"))

    def test_conta_dos_preencha(self):
        self.assertEqual(pg.pendencias(pg.gerar_readme(nome="X")), 4)
        self.assertEqual((pg.pendencias(""), pg.pendencias(None)), (0, 0))


class TestProjetosCadastrados(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_lista_os_projetos_de_meus_projetos_e_pre_preenche_sem_o_link(self):
        self.assertEqual(pg.projetos_cadastrados(), [])
        portfolio.salvar(nome="Zeta", tecnologias_texto="Excel", descricao="Planilha de gastos")
        portfolio.salvar(nome="Alfa", tecnologias_texto="Python / SQLite; Git", descricao="Faz  isso\ne aquilo", link="github.com/fulano/alfa",
                         evidencias="README, prints")
        projetos = pg.projetos_cadastrados()
        self.assertEqual([p["nome"] for p in projetos], ["Alfa", "Zeta"])
        dados = pg.dados_do_projeto(projetos[0])
        self.assertEqual(dados, {"nome": "Alfa", "resolve": "Faz isso e aquilo", "tecnologias": "Python, SQLite, Git"})  # Sem o link do cadastro
        readme = pg.gerar_readme(**dados)
        self.assertIn("## Tecnologias\n\n- Python\n- SQLite\n- Git\n\n", readme)
        self.assertNotIn("github.com", readme)
        self.assertNotIn("Demonstração", readme)

    def test_projeto_com_campos_vazios_ou_faltando_nao_quebra(self):
        self.assertEqual(pg.dados_do_projeto({}), {"nome": "", "resolve": "", "tecnologias": ""})
        self.assertEqual(pg.dados_do_projeto({"nome": None, "descricao": None, "tecnologias": None}), {"nome": "", "resolve": "", "tecnologias": ""})


class TestSalvar(unittest.TestCase):
    def test_grava_em_utf8_com_quebra_de_linha_do_git_e_com_acentos(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "README.md")
            pg.salvar_readme(caminho, "# Título\n\nAção")  # Sem a quebra do fim: o arquivo ganha uma
            with open(caminho, "rb") as arquivo:
                self.assertEqual(arquivo.read(), "# Título\n\nAção\n".encode("utf-8"))
            pg.salvar_readme(caminho, "outro\n")  # Sobrescreve (o diálogo do Windows já perguntou)
            with open(caminho, "rb") as arquivo:
                self.assertEqual(arquivo.read(), b"outro\n")

    def test_caminho_que_nao_da_para_gravar_explica_em_portugues(self):
        with tempfile.TemporaryDirectory() as pasta:
            for ruim in ("", "   ", None, os.path.join(pasta, "nao_existe", "README.md"), pasta):
                with self.assertRaises(ValueError) as erro:
                    pg.salvar_readme(ruim, "texto")
                self.assertRegex(str(erro.exception), "Escolha onde salvar|Não consegui salvar", repr(ruim))
            self.assertEqual(os.listdir(pasta), [])  # Nada sobra no caminho

    def test_arquivos_novos_sem_dado_pessoal_nem_segredo(self):
        proibidos = (r"AIza[0-9A-Za-z_-]{20,}", r"sk-ant-[0-9A-Za-z_-]{10,}", r"gh[pousr]_[0-9A-Za-z]{20,}", r"(?i)\b[cd]:\\\\?users\\", r"\(?\b61\)?\s?9\d{4}-?\d{4}\b",
                     r"[\w.+-]+@[\w-]+\.[\w.-]+")
        for nome in ("portfolio_github.py", "portfolio_github_gui.py"):
            with open(os.path.join(PASTA_DOS_MODULOS, nome), encoding="utf-8") as arquivo:
                codigo = arquivo.read()
            for padrao in proibidos:
                self.assertIsNone(re.search(padrao, codigo), f"{padrao} em {nome}")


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
        logica, doc_logica = self.imports("portfolio_github")
        tela, doc_tela = self.imports("portfolio_github_gui")
        self.assertTrue(doc_logica and doc_tela)
        self.assertEqual([i for i in logica if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(pg_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(pg_gui.abrir).bind(None, None)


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
        patches = [mock.patch.object(ctk, "CTkToplevel", Escondida),
                   mock.patch.object(pg_gui.filedialog, "asksaveasfilename", side_effect=AssertionError("diálogo de arquivo de verdade")),
                   mock.patch.object(pg_gui, "print_log"),
                   mock.patch.object(tkinter.Misc, "clipboard_clear"),  # Nem a área de transferência de verdade
                   mock.patch.object(tkinter.Misc, "clipboard_append")]
        mocks = []
        for patch in patches:
            self.addCleanup(patch.stop)
            mocks.append(patch.start())
        _, self.salvar_em, self.log, self.limpar, self.anexar = mocks

    def abrir(self):
        refs = pg_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def digitar(self, campo, texto):
        campo.delete(0, "end")
        campo.insert(0, texto)

    def escrever(self, caixa, texto):
        caixa.delete("1.0", "end")
        caixa.insert("1.0", texto)

    def preencher(self, refs, **valores):
        for chave, texto in valores.items():
            campo = refs["campo_" + chave]
            (self.digitar if isinstance(campo, ctk.CTkEntry) else self.escrever)(campo, texto)

    def saida(self, refs):
        return refs["saida"].get("1.0", "end").strip()

    # --- Abertura e checklist ---
    def test_abre_escondida_com_as_duas_abas_e_o_checklist_zerado(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🐙 Preparar meu GitHub")
        self.assertEqual(refs["abas"].get(), "Checklist")
        for nome in ("Checklist", "Gerar README"):
            refs["abas"].tab(nome)  # Não existe aba com outro nome: daria erro
        self.assertEqual(set(refs["caixas"]), {i.id for i in pg.ITENS})
        self.assertEqual([c.get() for c in refs["caixas"].values()], [0] * 14)
        self.assertEqual(refs["nota"].cget("text"), "Nota: 0 de 100")
        self.assertEqual(refs["barra"].get(), 0)
        self.assertEqual(refs["faltam"].cget("text"), pg.resumo())
        self.assertIn("comece pelo mais pesado: Nenhum segredo", refs["faltam"].cget("text"))
        self.assertEqual(refs["caixas"]["bio"].cget("text"), "Bio de uma linha com o cargo que você procura   (8 pontos)")

    def test_marcar_grava_no_banco_e_atualiza_a_nota_a_barra_e_o_que_falta(self):
        refs = self.abrir()
        refs["caixas"]["sem_segredos"].toggle()  # É o que o clique faz
        self.assertEqual(cand_db.meta_obter("portfolio_github:marca:sem_segredos"), "1")
        self.assertEqual(refs["nota"].cget("text"), "Nota: 13 de 100")
        self.assertAlmostEqual(refs["barra"].get(), 0.13)
        self.assertEqual(refs["faltam"].cget("text"), "Faltam 13 itens; comece pelo mais pesado: Cada projeto fixado tem um README claro (vale 12 pontos).")
        refs["caixas"]["bio"].toggle()
        self.assertEqual(refs["nota"].cget("text"), "Nota: 21 de 100")
        refs["caixas"]["sem_segredos"].toggle()  # Desmarcar volta atrás
        self.assertEqual(cand_db.meta_obter("portfolio_github:marca:sem_segredos"), "0")
        self.assertEqual((refs["nota"].cget("text"), pg.nota()), ("Nota: 8 de 100", 8))
        self.assertIn("comece pelo mais pesado: Nenhum segredo", refs["faltam"].cget("text"))

    def test_a_cor_da_nota_acompanha_o_tamanho_dela(self):
        refs = self.abrir()
        cores = [tuple(refs["nota"].cget("text_color"))]
        for i in pg.pendentes():
            refs["caixas"][i.id].toggle()
            cores.append(tuple(refs["nota"].cget("text_color")))
        self.assertEqual(cores[0], tuple(tema.cor_par("erro")))
        self.assertEqual(cores[-1], tuple(tema.cor_par("sucesso")))
        self.assertIn(tuple(tema.cor_par("aviso")), cores)

    def test_tudo_marcado_da_cem_a_barra_cheia_e_a_mensagem_final(self):
        refs = self.abrir()
        for caixa in refs["caixas"].values():
            caixa.toggle()
        self.assertEqual(refs["nota"].cget("text"), "Nota: 100 de 100")
        self.assertEqual(refs["barra"].get(), 1)
        self.assertIn("Tudo marcado", refs["faltam"].cget("text"))
        self.assertEqual(cand_db.meta_obter(pg.CHAVE_NOTA), "100")

    def test_as_marcas_guardadas_voltam_marcadas_ao_abrir_a_janela_de_novo(self):
        refs = self.abrir()
        for item in ("bio", "testes", "sem_segredos"):
            refs["caixas"][item].toggle()
        refs["dialogo"].destroy()
        outra = self.abrir()
        self.assertEqual({i for i, c in outra["caixas"].items() if c.get()}, {"bio", "testes", "sem_segredos"})
        self.assertEqual(outra["nota"].cget("text"), "Nota: 28 de 100")
        self.assertEqual(outra["faltam"].cget("text"), pg.resumo())

    def test_se_o_banco_nao_guarda_a_marca_a_tela_volta_atras_e_avisa(self):
        refs = self.abrir()
        with mock.patch.object(pg, "marcar", side_effect=sqlite3.OperationalError("database is locked")):
            refs["caixas"]["bio"].toggle()
        self.assertEqual(refs["caixas"]["bio"].get(), 0)
        self.assertIn("Não consegui guardar a marca", refs["faltam"].cget("text"))
        self.assertEqual((refs["nota"].cget("text"), pg.marcados()), ("Nota: 0 de 100", set()))
        self.log.assert_called_once()
        pg.marcar("bio")  # O que já estava marcado e não pôde ser desmarcado também volta ao que está guardado
        refs = self.abrir()
        with mock.patch.object(pg, "marcar", side_effect=sqlite3.OperationalError("database is locked")):
            refs["caixas"]["bio"].toggle()
        self.assertEqual(refs["caixas"]["bio"].get(), 1)
        refs["caixas"]["testes"].toggle()  # Passou o problema: volta a funcionar normalmente
        self.assertEqual(refs["nota"].cget("text"), "Nota: 15 de 100")
        self.assertNotIn("Não consegui", refs["faltam"].cget("text"))

    # --- Gerar README ---
    def test_campos_vazios_nao_levam_o_texto_de_exemplo_para_o_readme(self):
        refs = self.abrir()
        for chave in ("nome", "resolve", "tecnologias", "demo"):
            self.assertEqual(refs["campo_" + chave].get(), "", chave)  # O exemplo cinza é só dica
        self.assertEqual(refs["campo_como_rodar"].get("1.0", "end").strip(), pg.MODELO_COMO_RODAR.strip())
        texto = refs["montar"]()
        self.assertEqual(texto, pg.gerar_readme())
        self.assertEqual(pg.pendencias(texto), 5)
        for exemplo in ("Controle de chamados", "Python, SQLite", "meusite", "git clone"):
            self.assertNotIn(exemplo, texto)
        self.assertIn("faltam 5 trechos com [preencha]", refs["status"].cget("text"))

    def test_sem_projeto_cadastrado_o_menu_fica_desligado_e_se_digita_tudo_a_mao(self):
        refs = self.abrir()
        self.assertEqual(refs["menu_projeto"].cget("values"), [pg_gui.SEM_PROJETO])
        self.assertEqual(refs["menu_projeto"].cget("state"), "disabled")
        self.assertFalse(refs["escolher_projeto"](pg_gui.SEM_PROJETO))
        self.preencher(refs, nome="Controle de Chamados", resolve="Registra os chamados.", tecnologias="Python, SQLite", aprendi="Aprendi a testar.",
                       como_rodar="Abra o programa.", demo="meusite.com/app")
        self.assertEqual(refs["menu_licenca"].get(), "Nenhuma")
        texto = refs["montar"]()
        self.assertEqual(self.saida(refs), texto.strip())
        self.assertEqual(texto, pg.gerar_readme("Controle de Chamados", "Registra os chamados.", "Python, SQLite", "Abra o programa.", "Aprendi a testar.",
                                                "", "meusite.com/app", "Nenhuma"))
        self.assertEqual(pg.pendencias(texto), 0)
        self.assertEqual(refs["status"].cget("text"), "✔ README montado. Leia, copie ou salve.")

    def test_escolher_projeto_cadastrado_preenche_nome_frase_e_tecnologias_e_so_isso(self):
        portfolio.salvar(nome="Zeta", tecnologias_texto="Excel", descricao="Primeiro", link="github.com/fulano/zeta")
        portfolio.salvar(nome="Alfa", tecnologias_texto="Python / SQLite", descricao="Faz isso", link="github.com/fulano/alfa")
        portfolio.salvar(nome="Zeta", tecnologias_texto="VBA", descricao="Segundo")  # Mesmo nome: continua escolhível
        refs = self.abrir()
        self.assertEqual(refs["menu_projeto"].cget("values"), [pg_gui.SEM_PROJETO, "Alfa", "Zeta", "Zeta (2)"])
        self.assertEqual(refs["menu_projeto"].cget("state"), "normal")
        self.assertEqual(refs["menu_projeto"].get(), pg_gui.SEM_PROJETO)
        self.preencher(refs, aprendi="Aprendi a testar.", demo="meusite.com/app", como_rodar="Passos meus", proximos="Mais um")
        self.assertTrue(refs["escolher_projeto"]("Alfa"))
        self.assertEqual((refs["campo_nome"].get(), refs["campo_resolve"].get(), refs["campo_tecnologias"].get()), ("Alfa", "Faz isso", "Python, SQLite"))
        self.assertEqual(refs["menu_projeto"].get(), "Alfa")
        self.assertEqual((refs["campo_demo"].get(), refs["campo_aprendi"].get("1.0", "end").strip(), refs["campo_como_rodar"].get("1.0", "end").strip(),
                          refs["campo_proximos"].get("1.0", "end").strip()), ("meusite.com/app", "Aprendi a testar.", "Passos meus", "Mais um"))
        self.assertTrue(refs["escolher_projeto"]("Zeta (2)"))
        self.assertEqual((refs["campo_nome"].get(), refs["campo_resolve"].get(), refs["campo_tecnologias"].get()), ("Zeta", "Segundo", "VBA"))
        self.assertTrue(refs["escolher_projeto"]("Zeta"))
        self.assertEqual(refs["campo_tecnologias"].get(), "Excel")
        self.assertFalse(refs["escolher_projeto"](pg_gui.SEM_PROJETO))  # Voltar para "à mão" não apaga o que está nos campos
        self.assertFalse(refs["escolher_projeto"]("Projeto que não existe"))
        self.assertEqual((refs["campo_nome"].get(), refs["campo_tecnologias"].get()), ("Zeta", "Excel"))
        texto = refs["montar"]()
        self.assertIn("- Excel\n", texto)
        self.assertNotIn("github.com", texto)

    def test_montar_de_novo_troca_o_texto_da_caixa_e_conta_o_que_falta(self):
        refs = self.abrir()
        self.preencher(refs, nome="Meu app")
        refs["botao_montar"].invoke()
        self.assertEqual(pg.pendencias(self.saida(refs)), 4)
        self.assertIn("faltam 4 trechos com [preencha]", refs["status"].cget("text"))
        self.escrever(refs["saida"], "mudei na mão")
        self.preencher(refs, resolve="Faz uma coisa", tecnologias="Python", como_rodar="Abra.")
        refs["botao_montar"].invoke()
        self.assertNotIn("mudei na mão", self.saida(refs))  # Montar de novo apaga o que foi mudado na caixa (a tela avisa)
        self.assertEqual(self.saida(refs).count("# Meu app"), 1)
        self.assertIn("falta 1 trecho com [preencha]", refs["status"].cget("text"))
        self.preencher(refs, aprendi="Aprendi.")
        refs["botao_montar"].invoke()
        self.assertEqual(pg.pendencias(self.saida(refs)), 0)

    def test_licenca_do_menu_vale_no_readme(self):
        refs = self.abrir()
        refs["menu_licenca"].set("MIT")
        self.assertTrue(refs["montar"]().endswith("## Licença\n\nEste projeto está sob a licença MIT.\n"))
        refs["menu_licenca"].set("Nenhuma")
        self.assertNotIn("Licença", refs["montar"]())

    def test_copiar_leva_o_texto_da_caixa_inclusive_o_que_foi_editado(self):
        refs = self.abrir()
        self.assertFalse(refs["copiar"]())  # Caixa vazia: nada a copiar
        self.assertIn("Monte o README primeiro", refs["status"].cget("text"))
        self.anexar.assert_not_called()
        refs["montar"]()
        refs["botao_copiar"].invoke()
        self.limpar.assert_called_once_with()
        self.anexar.assert_called_once_with(pg.gerar_readme().strip())
        self.assertIn("README copiado", refs["status"].cget("text"))
        self.escrever(refs["saida"], "# Editado por mim\n")
        refs["copiar"]()
        self.anexar.assert_called_with("# Editado por mim")

    def test_salvar_grava_o_arquivo_no_caminho_escolhido_com_nome_sugerido(self):
        refs = self.abrir()
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "README.md")
            self.assertIsNone(refs["salvar"]())  # Antes de montar: nem abre o diálogo de arquivo
            self.salvar_em.assert_not_called()
            self.assertIn("Monte o README primeiro", refs["status"].cget("text"))
            self.preencher(refs, nome="Controle de Chamados", resolve="Registra os chamados.", tecnologias="Python", como_rodar="Abra.", aprendi="Aprendi ação.")
            texto = refs["montar"]()
            self.salvar_em.side_effect, self.salvar_em.return_value = None, caminho
            refs["botao_salvar"].invoke()  # O botão chama o salvar
            self.salvar_em.assert_called_once()
            opcoes = self.salvar_em.call_args.kwargs
            self.assertEqual((opcoes["initialfile"], opcoes["defaultextension"]), ("README.md", ".md"))
            self.assertIs(opcoes["parent"], refs["dialogo"])
            with open(caminho, encoding="utf-8", newline="") as arquivo:
                self.assertEqual(arquivo.read(), texto)  # Com acento e quebra de linha do Git (\n)
            self.assertEqual(refs["salvar"](), caminho)  # Devolve o caminho gravado
            self.assertEqual(refs["status"].cget("text"), f"✔ Salvo em {caminho}. Ponha o arquivo na pasta do projeto e envie para o GitHub.")
            self.escrever(refs["saida"], "# Mudei antes de salvar\n")  # O que está na caixa é o que vai para o arquivo
            refs["salvar"]()
            with open(caminho, encoding="utf-8") as arquivo:
                self.assertEqual(arquivo.read(), "# Mudei antes de salvar\n")

    def test_salvar_avisa_dos_preencha_cancelar_nao_grava_e_erro_nao_derruba_a_janela(self):
        refs = self.abrir()
        refs["montar"]()  # Tudo vazio: 5 trechos com [preencha]
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "README.md")
            self.salvar_em.side_effect, self.salvar_em.return_value = None, ""  # Cancelou o diálogo
            self.assertIsNone(refs["salvar"]())
            self.assertEqual(os.listdir(pasta), [])
            self.assertIn("você cancelou", refs["status"].cget("text"))
            self.salvar_em.return_value = caminho
            self.assertEqual(refs["salvar"](), caminho)
            self.assertIn("Atenção: ainda faltam 5 trechos com [preencha]", refs["status"].cget("text"))
            self.salvar_em.return_value = os.path.join(pasta, "pasta_que_nao_existe", "README.md")  # Não dá para gravar
            self.assertIsNone(refs["salvar"]())
            self.assertTrue(refs["status"].cget("text").startswith("✘ Não consegui salvar o arquivo"))
            self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_o_que_se_digita_nao_vai_para_o_banco(self):
        refs = self.abrir()
        sentinela = "ZEBRA-NAO-PODE-FICAR"
        self.preencher(refs, nome=sentinela + "1", resolve=sentinela + "2", tecnologias=sentinela + "3", demo=sentinela + "4",
                       como_rodar=sentinela + "5", aprendi=sentinela + "6", proximos=sentinela + "7")
        refs["montar"]()
        refs["copiar"]()
        with tempfile.TemporaryDirectory() as pasta:
            self.salvar_em.side_effect, self.salvar_em.return_value = None, os.path.join(pasta, "README.md")
            refs["salvar"]()
        refs["caixas"]["bio"].toggle()  # Marcar um item grava, mas só a marca
        with cand_db._conexao() as con:
            tudo = "\n".join(con.iterdump())
        self.assertNotIn("ZEBRA", tudo)
        self.assertIn("portfolio_github:marca:bio", tudo)

    # --- Medidas e teclas ---
    def test_o_texto_dos_botoes_cabe_e_a_linha_deles_cabe_na_janela_mais_estreita(self):
        """Ninguém vê a janela aqui, mas dá para medir: o texto dentro do botão e os três botões lado a lado na janela de 884 (tela de 1366 em 150%)."""
        refs = self.abrir()
        total = 0
        for chave in ("botao_montar", "botao_copiar", "botao_salvar"):
            botao = refs[chave]
            self.assertLessEqual(botao.cget("font").measure(botao.cget("text")) + 16, botao.cget("width"), botao.cget("text"))
            total += botao.cget("width")
        coluna_da_direita = 884 - 24 - 16 - (pg_gui.LARGURA_DO_FORMULARIO + 20 + 16 + 12) - 4
        self.assertLessEqual(total + 2 * 8, coluna_da_direita)
        self.assertLessEqual(pg_gui.LARGURA_DA_SAIDA, coluna_da_direita)
        self.assertLessEqual(pg_gui.LARGURA_DO_TEXTO - 40 + 32 + 60 + 50, 884)  # Texto de cada item do checklist: recuo, barra de rolagem e margens

    def test_so_pede_a_janela_principal_e_esc_fecha(self):
        refs = self.abrir()
        self.assertTrue(refs["dialogo"].bind("<Escape>"))
        refs["dialogo"].destroy()
        self.assertFalse(refs["dialogo"].winfo_exists())


if __name__ == "__main__":
    unittest.main()
