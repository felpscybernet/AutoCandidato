"""Meu site de portfólio: a página (só o que foi cadastrado, texto sem virar HTML, links só http/https, nada da internet), o que a pessoa escreve (no banco),
gravar numa pasta sem trocar um index.html que não é do app, a foto, a função no celular, a janela e o registro nas listas. Nada real: pasta temporária,
janela escondida (nenhuma janela aparece na tela), sem navegador, sem internet e sem IA."""
import ast
import inspect
import json
import os
import re
import sqlite3
import tempfile
import tkinter
import unittest
from datetime import date
from html.parser import HTMLParser
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.apagar_dados as apagar_dados
import modules.celular_menu as celular_menu
import modules.celular_site_portfolio as celular_site
import modules.celular_telas as celular
import modules.novas_funcoes_gui as novas_funcoes_gui
import modules.portfolio as portfolio
import modules.portfolio_site as ps
import modules.portfolio_site_gui as ps_gui

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
DADOS = dict(nome="Maria da Silva", cargo="Analista de suporte", sobre="Atendo chamados.\nGosto de automatizar.\n\nProcuro minha primeira vaga de TI.",
             email="maria@exemplo.com.br", linkedin="linkedin.com/in/maria-exemplo", github="https://github.com/maria-exemplo")
CHAMADOS = dict(nome="Controle de chamados", tecnologias="Python, SQLite", descricao="Registra os chamados e mostra os atrasados.",
                link="github.com/maria-exemplo/chamados")
PLANILHAS = dict(nome="Robô de planilhas", tecnologias="python, Excel", descricao="Junta as planilhas do financeiro.",
                 link="https://github.com/maria-exemplo/planilhas")
HOJE = date(2026, 12, 29)
TAGS_PERMITIDAS = {"html", "head", "meta", "title", "style", "body", "div", "header", "img", "h1", "h2", "h3", "p", "br", "ul", "li", "a", "main", "section", "footer"}


class Estrutura(HTMLParser):
    """As tags e os atributos da página, como um navegador os leria."""
    def __init__(self, texto):
        super().__init__()
        self.tags, self.atributos = [], []
        self.feed(texto)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.atributos += [(tag, nome, valor or "") for nome, valor in attrs]


def pagina(dados=None, projetos=None, **extras):
    texto, avisos = ps.montar(dados if dados is not None else DADOS, projetos if projetos is not None else [CHAMADOS, PLANILHAS], hoje=HOJE, **extras)
    return texto, avisos


class TestPagina(unittest.TestCase):
    def test_pagina_com_tudo_o_que_foi_escrito(self):
        texto, avisos = pagina()
        self.assertEqual(avisos, [])
        self.assertTrue(texto.startswith("<!DOCTYPE html>\n<!-- " + ps.MARCA + " -->\n<html lang=\"pt-BR\">"))
        for trecho in ("<title>Maria da Silva | Analista de suporte</title>", "<h1>Maria da Silva</h1>", '<p class="cargo">Analista de suporte</p>',
                       '<p class="sobre">Atendo chamados.<br>Gosto de automatizar.</p>', '<p class="sobre">Procuro minha primeira vaga de TI.</p>',
                       '<li><a href="mailto:maria@exemplo.com.br">E-mail</a></li>',
                       '<li><a href="https://linkedin.com/in/maria-exemplo" target="_blank" rel="noopener noreferrer">LinkedIn</a></li>',
                       '<li><a href="https://github.com/maria-exemplo" target="_blank" rel="noopener noreferrer">GitHub</a></li>',
                       "<h3>Controle de chamados</h3>", "<li>Python</li><li>SQLite</li>", "Registra os chamados e mostra os atrasados.",
                       'href="https://github.com/maria-exemplo/chamados" target="_blank" rel="noopener noreferrer" aria-label="Abrir o projeto Controle de chamados (abre em outra aba)">Ver o projeto</a>',
                       "<footer>Atualizado em 29/12/2026.</footer>", '<meta name="description" content="Atendo chamados. Gosto de automatizar.">'):
            self.assertIn(trecho, texto)
        self.assertLess(texto.index(">Projetos</h2>"), texto.index(">Tecnologias dos projetos</h2>"))

    def test_so_aparece_o_que_foi_cadastrado_e_o_que_falta_vira_aviso(self):
        texto, avisos = pagina({"nome": "Ana"}, [{"nome": "Meu app"}])
        for ausente in ('class="cargo"', 'class="sobre"', 'class="contatos"', "<img", 'class="botao"', "Tecnologias dos projetos", 'class="etiquetas"', "<p>"):
            self.assertNotIn(ausente, texto)
        self.assertIn("<title>Ana | Portfólio</title>", texto)
        self.assertIn("Portfólio de Ana: projetos e contato.", texto)
        for parte in ("Sem cargo", "Sem o texto “Sobre você”", "Sem nenhum contato", "Sem link: “Meu app”", "Sem o texto “O que resolve”: “Meu app”", "Sem tecnologias: “Meu app”"):
            self.assertEqual(len([a for a in avisos if parte in a]), 1, parte)

    def test_texto_digitado_nunca_vira_html_nem_script(self):
        ruim = '<script>alert(1)</script>'
        dados = dict(DADOS, nome=ruim, cargo='"><img src=x onerror=alert(1)>', sobre="<b>negrito</b>\n\n<iframe src=x></iframe>",
                     email='a"b@exemplo.com', linkedin="javascript:alert(1)", github="<a href=x>")
        projeto = dict(nome="<i>proj</i>", tecnologias="<u>t</u>, C#", descricao='<a href="javascript:alert(2)">x</a>', link="javascript:alert(3)")
        texto, avisos = pagina(dados, [projeto], foto='"><script>.png')
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", texto)
        for cru in ("<script", "<iframe", "<b>negrito", "<i>proj", "<u>t</u>", "onerror=alert(1)>", 'src=x"'):
            self.assertNotIn(cru, texto)
        estrutura = Estrutura(texto)
        self.assertLessEqual(set(estrutura.tags), TAGS_PERMITIDAS)
        self.assertEqual([a for a in estrutura.atributos if a[1].startswith("on")], [])
        self.assertEqual([a for a in estrutura.atributos if "javascript" in a[2].lower()], [])  # Como texto na tela pode aparecer; como endereço, nunca
        self.assertTrue(avisos)  # E-mail, LinkedIn, GitHub e o link do projeto ficaram de fora, com aviso

    def test_so_http_e_https_viram_link(self):
        for ruim in ("javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,<b>x</b>", "mailto:a@b.com", "ftp://exemplo.com/x", "//evil.exemplo.com", "vbscript:x",
                     "file:///C:/x", "meusite", "meu site.com", "https://exemplo.com/a b", "https://localhost", "", "   ", None, "https://" + "a" * 2100 + ".com"):
            self.assertEqual(ps.endereco(ruim), "", repr(ruim))
        for texto, esperado in (("github.com/maria", "https://github.com/maria"), ("  exemplo.com.br/projeto  ", "https://exemplo.com.br/projeto"),
                                ("www.exemplo.com", "https://www.exemplo.com"), ("http://exemplo.com", "http://exemplo.com"), ("HTTPS://Exemplo.com/X", "HTTPS://Exemplo.com/X")):
            self.assertEqual(ps.endereco(texto), esperado)
        texto, avisos = pagina(projetos=[dict(CHAMADOS, link="javascript:alert(1)")])
        self.assertNotIn("javascript", texto)
        self.assertTrue(any("não é um endereço de site" in a and "Controle de chamados" in a for a in avisos))
        for tag, nome, valor in Estrutura(texto).atributos:
            if nome == "href":
                self.assertRegex(valor, r"^(https?://|mailto:)", valor)

    def test_email_que_nao_parece_email_fica_de_fora(self):
        for estranho in ("sem arroba", "a@b", "a b@exemplo.com", 'a"b@exemplo.com', "<x>@exemplo.com"):
            texto, avisos = pagina(dict(DADOS, email=estranho))
            self.assertNotIn("mailto:", texto, estranho)
            self.assertTrue(any("e-mail" in a.lower() and "ficou de fora" in a for a in avisos), estranho)

    def test_sem_nome_ou_sem_projeto_nao_monta(self):
        with self.assertRaisesRegex(ValueError, "Escreva o seu nome"):
            pagina(dict(DADOS, nome="  \n "))
        with self.assertRaisesRegex(ValueError, "Nenhum projeto no site"):
            pagina(projetos=[])

    def test_tecnologias_sem_repetir_e_as_mais_usadas_primeiro(self):
        projetos = [dict(nome="A", tecnologias="Python, SQLite, python"), dict(nome="B", tecnologias="python; Excel"), dict(nome="C", tecnologias="Excel, Git, Python")]
        texto, _ = pagina(projetos=projetos)
        secao = texto[texto.index('<h2 id="tecnologias">'):]
        self.assertEqual(re.findall(r"<li>(.*?)</li>", secao), ["Python", "Excel", "Git", "SQLite"])  # A primeira grafia de cada uma, de quem aparece em mais projetos

    def test_avisos_juntam_os_projetos_de_cada_assunto(self):
        projetos = [dict(nome=f"P{i}", tecnologias="Python", descricao="faz algo") for i in range(1, 7)]
        _, avisos = pagina(projetos=projetos)
        sem_link = [a for a in avisos if a.startswith("Sem link")]
        self.assertEqual(sem_link, ["Sem link: “P1”, “P2”, “P3”, “P4” e mais 2."])

    def test_a_pagina_nao_puxa_nada_da_internet(self):
        texto, _ = pagina(foto="foto.jpg")
        estrutura = Estrutura(texto)
        self.assertFalse({"script", "link", "iframe", "object", "embed", "form", "video", "audio", "base"} & set(estrutura.tags))
        for tag, nome, valor in estrutura.atributos:
            if nome == "src":
                self.assertEqual((tag, valor), ("img", "foto.jpg"))  # Só a foto, que está ao lado da página
        css = texto[texto.index("<style>"):texto.index("</style>")]
        self.assertNotRegex(css, r"@import|url\(|https?:")
        fora_dos_links = re.sub(r"<a [^>]*>", "", texto)
        self.assertNotRegex(fora_dos_links, r"https?://")

    def test_foto_com_texto_alternativo_e_nome_com_aspas(self):
        texto, _ = pagina(dict(DADOS, nome='Maria "Mimi" <Silva>'), foto="foto.png")
        self.assertIn('<img class="foto" src="foto.png" alt="Foto de Maria &quot;Mimi&quot; &lt;Silva&gt;" width="150" height="150">', texto)
        self.assertNotIn("<img", pagina()[0])

    def test_o_que_a_pessoa_digita_nunca_e_lido_como_modelo(self):
        texto, _ = pagina(dict(DADOS, nome="[[CARGO]] [[DATA]]", cargo="Dev"))
        self.assertIn("<h1>[[CARGO]] [[DATA]]</h1>", texto)  # Uma passada só: o nome não é trocado pelo cargo nem pela data

    def test_mesma_entrada_mesma_pagina(self):
        self.assertEqual(pagina(), pagina())
        self.assertNotIn("\r", pagina()[0])


class TestDados(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def projeto(self, **campos):
        return portfolio.salvar(nome=campos.pop("nome"), tecnologias_texto=campos.pop("tecnologias", ""), **campos)

    def test_o_que_a_pessoa_escreve_fica_guardado_e_volta(self):
        self.assertEqual(ps.identidade(), {nome: "" for nome, _, _, _ in ps.CAMPOS})
        ps.salvar_identidade(nome="  Maria \n da  Silva ", sobre="Primeira linha.\r\n  Segunda.\r\n\r\n\r\n\r\nOutro parágrafo.  ", email=" maria@exemplo.com.br ")
        guardado = ps.identidade()
        self.assertEqual(guardado["nome"], "Maria da Silva")
        self.assertEqual(guardado["sobre"], "Primeira linha.\nSegunda.\n\nOutro parágrafo.")
        self.assertEqual(guardado["email"], "maria@exemplo.com.br")
        ps.salvar_identidade(cargo="Dev")  # Só o campo que veio muda
        self.assertEqual((ps.identidade()["cargo"], ps.identidade()["nome"]), ("Dev", "Maria da Silva"))
        ps.salvar_identidade(nome="")  # Esvaziar também vale
        self.assertEqual(ps.identidade()["nome"], "")

    def test_texto_grande_demais_recusa_e_nao_grava_nada(self):
        with self.assertRaisesRegex(ValueError, "“Sobre você” passou de 600 letras"):
            ps.salvar_identidade(nome="Ana", sobre="x" * 601)
        self.assertEqual(ps.identidade()["nome"], "")  # Nem o campo bom foi gravado
        ps.salvar_identidade(sobre="x" * 600, campo_que_nao_existe="y")
        self.assertEqual(len(ps.identidade()["sobre"]), 600)

    def test_projetos_do_site_e_os_que_a_pessoa_tirou(self):
        a, b, c = (self.projeto(nome=n) for n in ("Alfa", "Beta", "Gama"))
        self.assertEqual([p["nome"] for p in ps.projetos_do_site()], ["Alfa", "Beta", "Gama"])
        self.assertEqual(ps.mostrar_projeto(b, False), {b})
        self.assertEqual([p["nome"] for p in ps.projetos_do_site()], ["Alfa", "Gama"])
        ps.mostrar_projeto(c, False)
        self.assertEqual(ps.ocultos(), {b, c})
        ps.mostrar_projeto(b, True)
        self.assertEqual(ps.ocultos(), {c})
        portfolio.cand_db.projeto_excluir(c)  # Projeto apagado: o id que sobrou na lista não atrapalha
        self.assertEqual([p["nome"] for p in ps.projetos_do_site()], ["Alfa", "Beta"])
        ps.cand_db.meta_salvar(ps.CHAVE_OCULTOS, "abc,,7, 3x,-2")
        self.assertEqual(ps.ocultos(), {7})  # Lixo no banco não derruba nada

    def test_foto_so_jpg_png_webp_de_ate_3_mb_e_que_exista(self):
        with tempfile.TemporaryDirectory() as pasta:
            boa = os.path.join(pasta, "eu.JPG")
            with open(boa, "wb") as arquivo:
                arquivo.write(b"jpg")
            ps.definir_foto(boa)
            self.assertEqual(ps.foto_escolhida(), boa)
            for ruim, motivo in ((os.path.join(pasta, "eu.gif"), "jpg, .png ou .webp"), (os.path.join(pasta, "sumiu.png"), "Não achei"), (pasta + os.sep + "x.png", "Não achei")):
                with self.assertRaisesRegex(ValueError, motivo):
                    ps.definir_foto(ruim)
            grande = os.path.join(pasta, "grande.png")
            with open(grande, "wb") as arquivo:
                arquivo.write(b"0" * (ps.MAX_FOTO + 1))
            with self.assertRaisesRegex(ValueError, "mais de 3 MB"):
                ps.definir_foto(grande)
            self.assertEqual(ps.foto_escolhida(), boa)  # Foto recusada não troca a que estava
            ps.definir_foto("")
            self.assertEqual(ps.foto_escolhida(), "")


class TestGravar(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        ps.salvar_identidade(**DADOS)
        portfolio.salvar(**{"nome": CHAMADOS["nome"], "tecnologias_texto": CHAMADOS["tecnologias"], "descricao": CHAMADOS["descricao"], "link": CHAMADOS["link"]})
        self.destino = os.path.join(self.pasta.name, "site")

    def ler(self, caminho):
        with open(caminho, "rb") as arquivo:
            return arquivo.read()

    def test_grava_o_index_html_em_utf8_com_lf_e_cria_a_pasta(self):
        r = ps.gerar(os.path.join(self.destino, "nova", "pasta"), hoje=HOJE)
        self.assertEqual((r["pagina"], r["projetos"], r["antigo"]), (os.path.join(self.destino, "nova", "pasta", "index.html"), 1, ""))
        bruto = self.ler(r["pagina"])
        self.assertNotIn(b"\r", bruto)
        texto = bruto.decode("utf-8")
        self.assertIn("<h1>Maria da Silva</h1>", texto)
        self.assertIn("Controle de chamados", texto)
        self.assertEqual(os.listdir(os.path.dirname(r["pagina"])), ["index.html"])

    def test_foto_vai_junto_e_se_o_arquivo_sumir_a_pagina_sai_sem_foto_com_aviso(self):
        with tempfile.TemporaryDirectory() as outra:
            foto = os.path.join(outra, "eu.PNG")
            with open(foto, "wb") as arquivo:
                arquivo.write(b"png de mentira")
            ps.definir_foto(foto)
            r = ps.gerar(self.destino)
            self.assertEqual(self.ler(os.path.join(self.destino, "foto.png")), b"png de mentira")
            self.assertIn('src="foto.png"', self.ler(r["pagina"]).decode("utf-8"))
            os.remove(foto)
            r = ps.gerar(self.destino)
            self.assertNotIn("<img", self.ler(r["pagina"]).decode("utf-8"))
            self.assertTrue(any(a.startswith("A foto ficou de fora: Não achei") for a in r["avisos"]))

    def test_foto_que_ja_esta_na_pasta_do_site_nao_quebra(self):
        os.makedirs(self.destino)
        foto = os.path.join(self.destino, "foto.jpg")
        with open(foto, "wb") as arquivo:
            arquivo.write(b"jpg")
        ps.definir_foto(foto)
        self.assertIn('src="foto.jpg"', self.ler(ps.gerar(self.destino)["pagina"]).decode("utf-8"))
        self.assertEqual(self.ler(foto), b"jpg")

    def test_index_que_nao_e_do_app_so_e_trocado_com_confirmacao_e_o_antigo_fica_guardado(self):
        os.makedirs(self.destino)
        index = os.path.join(self.destino, "index.html")
        with open(index, "w", encoding="utf-8") as arquivo:
            arquivo.write("<h1>meu site antigo</h1>")
        for outro in ("style.css", "script.js"):
            with open(os.path.join(self.destino, outro), "w", encoding="utf-8") as arquivo:
                arquivo.write("/* meu */")
        with self.assertRaises(ps.PaginaDeOutraOrigem) as erro:
            ps.gerar(self.destino)
        self.assertIsInstance(erro.exception, ValueError)
        self.assertEqual(self.ler(index), b"<h1>meu site antigo</h1>")  # Nada foi trocado nem gravado
        self.assertEqual(sorted(os.listdir(self.destino)), ["index.html", "script.js", "style.css"])
        r = ps.gerar(self.destino, substituir=True)
        self.assertEqual(r["antigo"], os.path.join(self.destino, "index.antigo.html"))
        self.assertEqual(self.ler(r["antigo"]), b"<h1>meu site antigo</h1>")
        self.assertIn(b"Maria da Silva", self.ler(index))
        self.assertEqual(self.ler(os.path.join(self.destino, "style.css")), b"/* meu */")  # O que não é da página fica como estava
        # Agora o index.html é do app: reescreve sem perguntar e sem criar outra cópia
        r = ps.gerar(self.destino)
        self.assertEqual(r["antigo"], "")
        self.assertEqual(sorted(os.listdir(self.destino)), ["index.antigo.html", "index.html", "script.js", "style.css"])
        # Outro index.html de fora: a cópia antiga não é pisada
        with open(index, "w", encoding="utf-8") as arquivo:
            arquivo.write("<h1>terceiro</h1>")
        r = ps.gerar(self.destino, substituir=True)
        self.assertEqual(os.path.basename(r["antigo"]), "index.antigo-2.html")
        self.assertEqual(self.ler(os.path.join(self.destino, "index.antigo.html")), b"<h1>meu site antigo</h1>")

    def test_erros_explicam_em_portugues_e_nao_deixam_resto(self):
        with self.assertRaisesRegex(ValueError, "Escolha a pasta"):
            ps.gerar("  ")
        arquivo = os.path.join(self.pasta.name, "arquivo.txt")
        with open(arquivo, "w", encoding="utf-8") as f:
            f.write("x")
        with self.assertRaisesRegex(ValueError, "Não consegui gravar o site"):
            ps.gerar(arquivo)  # Um arquivo no lugar da pasta
        ps.salvar_identidade(nome="")
        with self.assertRaisesRegex(ValueError, "Escreva o seu nome"):
            ps.gerar(self.destino)
        self.assertFalse(os.path.exists(self.destino))  # Sem nome nem a pasta é criada
        ps.salvar_identidade(nome="Maria")
        ps.mostrar_projeto(ps.projetos_do_site()[0]["id"], False)
        with self.assertRaisesRegex(ValueError, "Nenhum projeto no site"):
            ps.gerar(self.destino)


def blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def textos(tela):
    return " ".join(str(b.get("texto") or b.get("rotulo") or "") for b in tela["blocos"])


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.alfa = portfolio.salvar(nome="Alfa", tecnologias_texto="Python", descricao="Faz isso", link="github.com/maria/alfa")
        self.beta = portfolio.salvar(nome="Beta", tecnologias_texto="SQL")

    def agir(self, acao="abrir", dados=None, campos=None):
        return celular.agir("site_portfolio", acao, dados or {}, campos or {})

    def test_tela_inicial_tem_os_campos_os_projetos_e_os_botoes(self):
        tela = self.agir()
        self.assertEqual([c["nome"] for c in blocos(tela, "campo")], [nome for nome, _, _, _ in ps.CAMPOS])
        self.assertEqual([(m["rotulo"], m["marcado"], m["dados"]) for m in blocos(tela, "marca")], [("Alfa", True, {"id": self.alfa}), ("Beta", True, {"id": self.beta})])
        self.assertEqual({b["acao"] for b in blocos(tela, "botao")}, {"salvar", "gerar"})
        self.assertIn("Projetos no site (2 de 2)", textos(tela))
        self.assertIn("Sem foto", textos(tela))
        self.assertTrue(tela["manter"])

    def test_cada_toque_guarda_o_que_foi_digitado(self):
        tela = self.agir("salvar", campos={"nome": "Maria", "sobre": "Linha 1\nLinha 2", "cargo": "Dev"})
        self.assertTrue(blocos(tela, "aviso")[0]["ok"])
        self.assertEqual((ps.identidade()["nome"], ps.identidade()["sobre"]), ("Maria", "Linha 1\nLinha 2"))
        self.assertEqual({c["nome"]: c["valor"] for c in blocos(tela, "campo")}["cargo"], "Dev")
        self.agir("como", campos={"nome": "Maria Souza"})  # Sair da tela também guarda
        self.assertEqual(ps.identidade()["nome"], "Maria Souza")
        self.agir("mostrar", {"id": self.alfa, "marcada": False}, {"github": "github.com/maria"})
        self.assertEqual(ps.identidade()["github"], "github.com/maria")

    def test_marcar_e_desmarcar_projeto(self):
        tela = self.agir("mostrar", {"id": self.alfa, "marcada": False})
        self.assertEqual(ps.ocultos(), {self.alfa})
        self.assertEqual([m["marcado"] for m in blocos(tela, "marca")], [False, True])
        self.assertIn("Projetos no site (1 de 2)", textos(tela))
        self.agir("mostrar", {"id": self.alfa, "marcada": True})
        self.assertEqual(ps.ocultos(), set())
        for ruim in ({}, {"id": "abc"}, {"id": 0}, {"id": True}, {"id": -3}, {"id": 10 ** 12}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                self.agir("mostrar", {**ruim, "marcada": False})
            self.assertEqual(ps.ocultos(), set())

    def test_texto_grande_demais_volta_com_o_aviso_e_o_que_estava_escrito(self):
        tela = self.agir("salvar", campos={"nome": "Ana", "sobre": "x" * 601})
        aviso = blocos(tela, "aviso")[0]
        self.assertFalse(aviso["ok"])
        self.assertIn("passou de 600 letras", aviso["texto"])
        self.assertEqual(len({c["nome"]: c["valor"] for c in blocos(tela, "campo")}["sobre"]), 601)
        self.assertEqual(ps.identidade()["nome"], "")  # Nada foi gravado

    def test_gerar_grava_na_pasta_do_app_e_nao_mostra_o_caminho_do_pc(self):
        tela = self.agir("gerar", campos={"nome": "Maria", "cargo": "Dev"})
        aviso = blocos(tela, "aviso")[0]
        self.assertTrue(aviso["ok"])
        self.assertIn("✔ Site gerado no PC com 2 projetos", aviso["texto"])
        pagina_gerada = os.path.join(self.ambiente.pasta.name, ps.PASTA, "index.html")
        with open(pagina_gerada, encoding="utf-8") as arquivo:
            self.assertIn("<h1>Maria</h1>", arquivo.read())
        self.assertIn("Para melhorar", textos(tela))  # Sem resumo e sem contato, por exemplo
        self.assertNotIn(json.dumps(self.ambiente.pasta.name)[1:-1], json.dumps(tela))  # Nem a pasta do computador aparece no celular (com a barra invertida como o JSON a escreve)

    def test_gerar_sem_nome_ou_sem_projeto_explica(self):
        aviso = blocos(self.agir("gerar"), "aviso")[0]
        self.assertEqual((aviso["ok"], "Escreva o seu nome" in aviso["texto"]), (False, True))
        ps.salvar_identidade(nome="Maria")
        ps.mostrar_projeto(self.alfa, False)
        ps.mostrar_projeto(self.beta, False)
        aviso = blocos(self.agir("gerar"), "aviso")[0]
        self.assertEqual((aviso["ok"], "Nenhum projeto no site" in aviso["texto"]), (False, True))
        self.assertFalse(os.path.exists(os.path.join(self.ambiente.pasta.name, ps.PASTA)))

    def test_como_colocar_no_ar_e_o_botao_de_voltar(self):
        tela = self.agir("como")
        self.assertIn("GitHub Pages", textos(tela))
        self.assertIn("Netlify Drop", textos(tela))
        self.assertEqual([b["acao"] for b in blocos(tela, "botao")], ["abrir"])

    def test_foto_aparece_so_como_aviso_de_que_a_troca_e_no_pc(self):
        with tempfile.TemporaryDirectory() as pasta:
            foto = os.path.join(pasta, "eu.jpg")
            with open(foto, "wb") as arquivo:
                arquivo.write(b"x")
            ps.definir_foto(foto)
            texto = textos(self.agir())
        self.assertIn("Foto: eu.jpg (para trocar, use o PC)", texto)
        self.assertNotIn(pasta, texto)

    def test_com_mais_de_30_projetos_a_tela_mostra_30_e_avisa(self):
        for n in range(31):
            portfolio.salvar(nome=f"Projeto {n:02d}")
        tela = self.agir()
        self.assertEqual(len(blocos(tela, "marca")), celular_site.MAX_NA_TELA)
        self.assertIn("Mostrando 30 de 33", textos(tela))

    def test_esta_na_lista_de_funcoes_do_celular_no_grupo_do_pc(self):
        self.assertIn("site_portfolio", [f.ID for f in celular.funcoes()])
        grupos = dict(celular_menu.grupos([f.ID for f in celular.funcoes()]))
        self.assertIn("site_portfolio", grupos["Crescer em TI"])
        self.assertIn("🌐 Meu site de portfólio", [i["rotulo"] for b in celular.indice()["blocos"] if b["t"] == "opcoes" for i in b["itens"]])


class TestRegistro(unittest.TestCase):
    def test_esta_na_lista_de_novas_funcoes_do_pc_com_alvo_que_abre_e_palavras_de_busca(self):
        achadas = [f for _, _, funcoes in novas_funcoes_gui.GRUPOS for f in funcoes if f[0] == "🌐 Meu site de portfólio"]
        self.assertEqual(len(achadas), 1)
        titulo, descricao, alvo, palavras = achadas[0]
        self.assertEqual(alvo, "portfolio_site_gui:abrir")
        self.assertIs(getattr(novas_funcoes_gui.MODULOS["portfolio_site_gui"], "abrir"), ps_gui.abrir)
        self.assertIn("5.0.66", descricao)
        indice = novas_funcoes_gui._chave(f"{titulo} {descricao} {palavras}")
        for consulta in ("portfolio", "site portf", "portifolio", "netlify", "github pages", "pagina html"):
            self.assertTrue(novas_funcoes_gui.casa(consulta, indice), consulta)

    def test_apagar_meus_dados_leva_a_pasta_do_site_junto(self):
        self.assertIn(ps.PASTA, apagar_dados.PASTAS)
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        pasta = os.path.join(ambiente.pasta.name, ps.PASTA)
        os.makedirs(pasta)
        with open(os.path.join(pasta, "index.html"), "w", encoding="utf-8") as arquivo:
            arquivo.write("x")
        self.assertIn(pasta, apagar_dados.o_que_sera_apagado(ambiente.pasta.name))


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

    def test_regra_sem_janela_tela_sem_navegador_robo_nem_ia(self):
        regra, doc_regra = self.imports("portfolio_site")
        celular_, doc_celular = self.imports("celular_site_portfolio")
        tela, doc_tela = self.imports("portfolio_site_gui")
        self.assertTrue(doc_regra and doc_celular and doc_tela)
        for sem_janela in (regra, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in regra | celular_ | tela if i.startswith(("selenium", "urllib", "requests", "http", "socket"))], [])  # Nada de rede: só grava arquivo
        self.assertEqual((regra | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(ps_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(ps_gui.abrir).bind(None, None)

    def test_arquivos_novos_sem_dado_pessoal_nem_segredo(self):
        proibidos = (r"AIza[0-9A-Za-z_-]{20,}", r"sk-ant-[0-9A-Za-z_-]{10,}", r"gh[pousr]_[0-9A-Za-z]{20,}", r"(?i)\b[cd]:\\\\?users\\", r"\(?\b61\)?\s?9\d{4}-?\d{4}\b",
                     r"[\w.+-]+@[\w-]+\.[\w.-]+")
        for nome in ("portfolio_site.py", "portfolio_site_gui.py", "celular_site_portfolio.py"):
            with open(os.path.join(PASTA_DOS_MODULOS, nome), encoding="utf-8") as arquivo:
                codigo = arquivo.read()
            for padrao in proibidos:
                self.assertIsNone(re.search(padrao, codigo), f"{padrao} em {nome}")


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
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        patches = [mock.patch.object(ctk, "CTkToplevel", Escondida),
                   mock.patch.object(ps_gui.filedialog, "askdirectory", return_value=""),
                   mock.patch.object(ps_gui.filedialog, "askopenfilename", return_value=""),
                   mock.patch.object(ps_gui.messagebox, "askyesno", side_effect=AssertionError("pergunta de verdade")),
                   mock.patch.object(ps_gui.webbrowser, "open", return_value=True),
                   mock.patch.object(ps_gui, "print_log")]
        mocks = []
        for patch in patches:
            self.addCleanup(patch.stop)
            mocks.append(patch.start())
        _, self.pasta_do_site, self.arquivo_da_foto, self.pergunta, self.navegador, self.log = mocks
        self.alfa = portfolio.salvar(nome="Alfa", tecnologias_texto="Python", descricao="Faz isso", link="github.com/maria/alfa")
        self.beta = portfolio.salvar(nome="Beta", tecnologias_texto="SQL", descricao="Faz aquilo")

    def abrir(self):
        refs = ps_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def digitar(self, refs, **valores):
        for nome, texto in valores.items():
            campo = refs["campo_" + nome]
            if isinstance(campo, ctk.CTkTextbox):
                campo.delete("1.0", "end")
                campo.insert("1.0", texto)
            else:
                campo.delete(0, "end")
                campo.insert(0, texto)

    def foto(self, nome="eu.jpg"):
        caminho = os.path.join(self.pasta.name, nome)
        with open(caminho, "wb") as arquivo:
            arquivo.write(b"jpg")
        return caminho

    def test_abre_escondida_com_o_que_estava_guardado(self):
        ps.salvar_identidade(**DADOS)
        ps.mostrar_projeto(self.beta, False)
        foto = self.foto()
        ps.definir_foto(foto)
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🌐 Meu site de portfólio")
        self.assertEqual(refs["campo_nome"].get(), "Maria da Silva")
        self.assertEqual(refs["campo_sobre"].get("1.0", "end-1c"), DADOS["sobre"].strip())
        self.assertEqual((refs["caixas"][self.alfa].get(), refs["caixas"][self.beta].get()), (1, 0))
        self.assertEqual(refs["contagem"].cget("text"), "Projetos no site: 1 de 2")
        self.assertEqual(refs["foto_rotulo"].cget("text"), "Foto: eu.jpg")

    def test_salvar_guarda_e_texto_grande_demais_avisa_sem_gravar(self):
        refs = self.abrir()
        self.digitar(refs, nome="Maria", sobre="Oi.\n\nTchau.", github="github.com/maria")
        self.assertTrue(refs["salvar"]())
        self.assertEqual((ps.identidade()["nome"], ps.identidade()["sobre"], ps.identidade()["github"]), ("Maria", "Oi.\n\nTchau.", "github.com/maria"))
        self.assertIn("Guardado", refs["status"].cget("text"))
        self.digitar(refs, nome="Outro nome", sobre="x" * 601)
        self.assertFalse(refs["salvar"]())
        self.assertIn("passou de 600 letras", refs["status"].cget("text"))
        self.assertEqual(ps.identidade()["nome"], "Maria")

    def test_caixinha_guarda_a_escolha_e_banco_travado_desfaz_a_marca(self):
        refs = self.abrir()
        refs["caixas"][self.alfa].deselect()
        refs["clicou"](self.alfa)
        self.assertEqual(ps.ocultos(), {self.alfa})
        self.assertEqual(refs["contagem"].cget("text"), "Projetos no site: 1 de 2")
        with mock.patch.object(ps, "mostrar_projeto", side_effect=sqlite3.OperationalError("database is locked")):
            refs["caixas"][self.alfa].select()
            refs["clicou"](self.alfa)
        self.assertEqual(refs["caixas"][self.alfa].get(), 0)  # Voltou ao que está guardado
        self.assertIn("Não consegui guardar", refs["status"].cget("text"))
        self.assertEqual(ps.ocultos(), {self.alfa})
        self.log.assert_called_once()

    def test_ver_como_fica_grava_na_pasta_do_app_e_abre_no_navegador(self):
        refs = self.abrir()
        self.assertIsNone(refs["previa"]())  # Sem nome: explica e não abre nada
        self.assertIn("Escreva o seu nome", refs["status"].cget("text"))
        self.navegador.assert_not_called()
        self.digitar(refs, nome="Maria")
        r = refs["previa"]()
        pagina_gerada = os.path.join(self.ambiente.pasta.name, ps.PASTA, "index.html")
        self.assertEqual(r["pagina"], pagina_gerada)
        self.assertTrue(os.path.isfile(pagina_gerada))
        endereco, = self.navegador.call_args.args
        self.assertTrue(endereco.startswith("file:///") and endereco.endswith("/index.html"), endereco)
        self.assertEqual(ps.identidade()["nome"], "Maria")  # Ver como fica também guarda o que estava escrito
        self.assertIn("✔ Site gerado", refs["status"].cget("text"))

    def test_gerar_numa_pasta_escolhida_cancelar_e_trocar_um_index_de_fora(self):
        refs = self.abrir()
        self.digitar(refs, nome="Maria")
        self.assertIsNone(refs["gerar"]())  # Cancelou o diálogo da pasta
        self.assertIn("você cancelou", refs["status"].cget("text"))
        destino = os.path.join(self.pasta.name, "meu_site")
        self.pasta_do_site.return_value = destino.replace(os.sep, "/")  # O diálogo do Windows devolve barras normais
        r = refs["gerar"]()
        self.assertEqual(r["pagina"], os.path.join(destino, "index.html"))
        self.assertIn(f"✔ Site gerado em {destino}", refs["status"].cget("text"))
        with open(os.path.join(destino, "index.html"), "w", encoding="utf-8") as arquivo:  # Agora um index.html que não é do app
            arquivo.write("meu antigo")
        self.pergunta.side_effect = lambda *a, **k: False
        self.assertIsNone(refs["gerar"]())
        self.assertIn("continua como estava", refs["status"].cget("text"))
        with open(os.path.join(destino, "index.html"), encoding="utf-8") as arquivo:
            self.assertEqual(arquivo.read(), "meu antigo")
        self.pergunta.side_effect = lambda *a, **k: True
        r = refs["gerar"]()
        self.assertEqual(os.path.basename(r["antigo"]), "index.antigo.html")
        self.assertIn("ficou guardado como index.antigo.html", refs["status"].cget("text"))
        self.assertEqual(self.pergunta.call_count, 2)

    def test_escolher_e_tirar_a_foto(self):
        refs = self.abrir()
        self.assertEqual(refs["foto_rotulo"].cget("text"), "Sem foto.")
        self.assertIsNone(refs["escolher_foto"]())  # Cancelou
        self.arquivo_da_foto.return_value = self.foto("minha foto.PNG").replace(os.sep, "/")
        self.assertTrue(refs["escolher_foto"]())
        self.assertEqual(refs["foto_rotulo"].cget("text"), "Foto: minha foto.PNG")
        self.assertEqual(os.path.basename(ps.foto_escolhida()), "minha foto.PNG")
        self.arquivo_da_foto.return_value = self.foto("outra.gif")
        self.assertIsNone(refs["escolher_foto"]())
        self.assertIn("jpg, .png ou .webp", refs["status"].cget("text"))
        self.assertEqual(refs["foto_rotulo"].cget("text"), "Foto: minha foto.PNG")  # A recusada não trocou a que estava
        refs["tirar_foto"]()
        self.assertEqual((refs["foto_rotulo"].cget("text"), ps.foto_escolhida()), ("Sem foto.", ""))


if __name__ == "__main__":
    unittest.main()
