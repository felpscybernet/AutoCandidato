"""Importar do GitHub: ler os repositórios públicos (a resposta do GitHub é de mentira, nada vai à internet), virar candidato a projeto sem confiar no
texto que vem de fora, não repetir o que já está em Meus projetos, cadastrar só o que foi marcado, a tela do celular, a janela e o registro nas listas.
Nada real: banco temporário, janela escondida, sem internet."""
import ast
import email.message
import http.client
import inspect
import io
import json
import os
import re
import sqlite3
import threading
import time
import tkinter
import unittest
import urllib.error
from datetime import date
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_importar_github as celular_ig
import modules.celular_menu as celular_menu
import modules.celular_telas as celular
import modules.importar_github as ig
import modules.importar_github_gui as ig_gui
import modules.novas_funcoes_gui as novas_funcoes_gui
import modules.portfolio as portfolio
import modules.portfolio_site as portfolio_site
import modules.revisao_gui as revisao_gui

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
USUARIO = "maria-exemplo"
HOJE = date(2026, 12, 30)


def repo(nome, **campos):
    base = {"name": nome, "description": "Faz uma coisa útil", "language": "Python", "topics": ["flask", "api"], "fork": False, "archived": False, "private": False,
            "size": 120, "homepage": "", "html_url": f"https://github.com/{USUARIO}/{nome}"}
    return {**base, **campos}


class GitHubDeMentira:
    """No lugar do urlopen: devolve as páginas combinadas (ou levanta o erro combinado) e anota o que foi pedido."""

    def __init__(self, *paginas, erro=None):
        self.paginas, self.erro, self.pedidos = list(paginas), erro, []

    def __call__(self, pedido, timeout=None):
        self.pedidos.append({"url": pedido.full_url, "metodo": pedido.get_method(), "cabecalhos": dict(pedido.header_items()), "dados": pedido.data, "timeout": timeout})
        if self.erro:
            raise self.erro
        pagina = int(re.search(r"[?&]page=(\d+)", pedido.full_url).group(1))  # Com [?&] não pega o "per_page=100"
        corpo = self.paginas[pagina - 1] if pagina <= len(self.paginas) else []
        return io.BytesIO(corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode("utf-8"))


class Bloqueado(GitHubDeMentira):
    """Só responde quando o teste manda: para ver a janela durante a busca."""

    def __init__(self, *paginas):
        super().__init__(*paginas)
        self.liberar = threading.Event()

    def __call__(self, pedido, timeout=None):
        self.liberar.wait(10)
        return super().__call__(pedido, timeout)


def erro_http(codigo, **cabecalhos):
    hdrs = email.message.Message()
    for nome, valor in cabecalhos.items():
        hdrs[nome.replace("_", "-")] = valor
    return urllib.error.HTTPError("https://api.github.com/x", codigo, "erro de mentira", hdrs, None)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def sem_internet_de_verdade(self, falso):
        """Qualquer coisa que chame urlopen sem passar `abrir` cai no GitHub de mentira."""
        patch = mock.patch.object(ig.urllib.request, "urlopen", falso)
        self.addCleanup(patch.stop)
        patch.start()
        return falso


class TestUsuario(Base):
    def test_aceita_o_usuario_escrito_de_varios_jeitos(self):
        for texto in ("maria-exemplo", "  maria-exemplo ", "@maria-exemplo", "github.com/maria-exemplo", "https://github.com/maria-exemplo",
                      "https://www.github.com/maria-exemplo/", "https://github.com/maria-exemplo/controle-de-chamados", "HTTP://GITHUB.COM/maria-exemplo?tab=repositories"):
            self.assertEqual(ig.usuario_de(texto), "maria-exemplo" if texto.lower() == texto or "maria-exemplo" in texto else "", texto)
        self.assertEqual(ig.usuario_de("MariaExemplo"), "MariaExemplo")

    def test_recusa_o_que_nao_e_usuario(self):
        for texto in (None, "", "   ", "a b", "-x", "x-", "x--y", "a" * 40, "maria/exemplo", "maria.exemplo", "github.com", "github.com/", "https://", "<script>", "maria@exemplo.com"):
            self.assertEqual(ig.usuario_de(texto), "", repr(texto))
        self.assertEqual(ig.usuario_de("a" * 39), "a" * 39)

    def test_guarda_o_ultimo_usuario_e_aproveita_o_link_do_site_de_portfolio(self):
        self.assertEqual(ig.usuario_guardado(), "")
        portfolio_site.salvar_identidade(github="https://github.com/maria-exemplo")
        self.assertEqual(ig.usuario_guardado(), "maria-exemplo")
        cand_db.meta_salvar(ig.CHAVE_USUARIO, "outra-pessoa")
        self.assertEqual(ig.usuario_guardado(), "outra-pessoa")
        cand_db.meta_salvar(ig.CHAVE_USUARIO, "lixo com espaço")  # O que está guardado e não serve não atrapalha
        self.assertEqual(ig.usuario_guardado(), "maria-exemplo")


class TestBuscar(Base):
    def test_pede_so_a_lista_publica_do_usuario_certo_e_sem_login(self):
        falso = GitHubDeMentira([repo("a"), repo("b")])
        self.assertEqual([r["name"] for r in ig.buscar("@maria-exemplo", falso)], ["a", "b"])
        self.assertEqual(len(falso.pedidos), 1)
        pedido = falso.pedidos[0]
        self.assertRegex(pedido["url"], r"^https://api\.github\.com/users/maria-exemplo/repos\?type=owner&sort=pushed&direction=desc&per_page=100&page=1$")
        self.assertEqual((pedido["metodo"], pedido["dados"], pedido["timeout"]), ("GET", None, 15))
        self.assertEqual(pedido["cabecalhos"].get("User-agent"), "AutoCandidato")  # Nome genérico: nada da pessoa vai no cabeçalho
        self.assertFalse([c for c in pedido["cabecalhos"] if c.lower() in ("authorization", "cookie")])

    def test_pede_a_pagina_seguinte_so_enquanto_vier_cheia_e_para_na_terceira(self):
        cheia = [repo(f"r{i}") for i in range(ig.POR_PAGINA)]
        falso = GitHubDeMentira(cheia, [repo("ultimo")])
        self.assertEqual(len(ig.buscar(USUARIO, falso)), ig.POR_PAGINA + 1)
        self.assertEqual(len(falso.pedidos), 2)
        sempre_cheio = GitHubDeMentira(cheia, cheia, cheia, cheia)
        self.assertEqual(len(ig.buscar(USUARIO, sempre_cheio)), ig.MAX_PAGINAS * ig.POR_PAGINA)
        self.assertEqual(len(sempre_cheio.pedidos), ig.MAX_PAGINAS)

    def test_ignora_o_que_nao_e_um_repositorio(self):
        self.assertEqual(ig.buscar(USUARIO, GitHubDeMentira([repo("a"), "texto", 5, None, ["x"]])), [repo("a")])

    def test_explica_cada_falha_em_portugues_sem_detalhe_tecnico(self):
        reset = str(int(time.time()) + 600)
        casos = [(erro_http(404), r"Não achei o usuário “maria-exemplo”"),
                 (erro_http(403, X_RateLimit_Remaining="0", X_RateLimit_Reset=reset), r"limita as consultas sem login.*cerca de (9|10|11) minutos"),
                 (erro_http(429), r"limita as consultas sem login.*Tente de novo em um pouco"),
                 (erro_http(403), r"erro 403"),
                 (erro_http(500), r"erro 500"),
                 (urllib.error.URLError("sem rede"), r"Não consegui falar com o GitHub"),
                 (TimeoutError(), r"Não consegui falar com o GitHub"),
                 (http.client.IncompleteRead(b""), r"Não consegui falar com o GitHub")]
        for erro, esperado in casos:
            with self.assertRaises(ValueError) as contexto:
                ig.buscar(USUARIO, GitHubDeMentira(erro=erro))
            self.assertRegex(str(contexto.exception), esperado)
            self.assertNotRegex(str(contexto.exception), r"Traceback|Errno|urllib|HTTPError")
        for corpo in (b"<html>oi</html>", b"", {"message": "x"}, "texto"):
            with self.assertRaisesRegex(ValueError, "não entendi"):
                ig.buscar(USUARIO, GitHubDeMentira(corpo))

    def test_usuario_invalido_nem_chega_a_pedir(self):
        falso = GitHubDeMentira([repo("a")])
        for texto in ("a b", "", "../x", "x?y=1"):
            with self.assertRaisesRegex(ValueError, "Escreva o seu usuário do GitHub"):
                ig.buscar(texto, falso)
        self.assertEqual(falso.pedidos, [])


class TestCandidatos(Base):
    def test_vira_projeto_com_o_que_o_github_mostra(self):
        c = ig._candidato(repo("controle-de-chamados", description="Registra os chamados", language="Python", topics=["flask", "sqlite", "api"],
                               homepage="https://exemplo.com.br/chamados"), USUARIO)
        self.assertEqual((c["nome"], c["tecnologias"], c["descricao"], c["link"], c["site"], c["fixos"]),
                         ("controle-de-chamados", "Python, flask, sqlite, api", "Registra os chamados", f"https://github.com/{USUARIO}/controle-de-chamados",
                          "https://exemplo.com.br/chamados", []))

    def test_o_link_e_montado_pelo_app_e_o_site_so_vale_se_for_http_ou_https(self):
        c = ig._candidato(repo("x", html_url="https://malvado.example/x", homepage="javascript:alert(1)"), USUARIO)
        self.assertEqual((c["link"], c["site"]), (f"https://github.com/{USUARIO}/x", ""))
        for homepage, esperado in (("exemplo.com.br", "https://exemplo.com.br"), ("ftp://exemplo.com.br", ""), ("mailto:a@exemplo.com.br", ""), ("//exemplo.com.br", ""),
                                   ("https://exemplo.com.br/a b", ""), ("", ""), (None, ""), (5, ""), (["https://exemplo.com.br"], "")):
            self.assertEqual(ig._candidato(repo("x", homepage=homepage), USUARIO)["site"], esperado, repr(homepage))

    def test_texto_de_estranho_e_limpo(self):
        sujo = "Linha 1\x00\x07\nlinha 2\t\u202etexto invertido\u202c  fim"
        self.assertEqual(ig._candidato(repo("x", description=sujo), USUARIO)["descricao"], "Linha 1 linha 2 texto invertido fim")
        longo = ig._candidato(repo("x", description="palavra " * 300), USUARIO)["descricao"]
        self.assertLessEqual(len(longo), ig.MAX_DESCRICAO)
        self.assertTrue(longo.endswith("…"))
        for esquisito in (None, 5, ["a"], {"a": 1}, True):
            self.assertEqual(ig._candidato(repo("x", description=esquisito, language=esquisito), USUARIO)["descricao"], "")
            self.assertEqual(ig._candidato(repo("x", description="ok", language=esquisito, topics=[]), USUARIO)["tecnologias"], "")

    def test_assuntos_estranhos_ficam_de_fora(self):
        topicos = ["ok", "Maiúscula", "<b>x</b>", "a" * 60, 5, None, "com espaco", "-comeca-com-hifen", "docker", {"a": 1}]
        self.assertEqual(ig._candidato(repo("x", language=None, topics=topicos), USUARIO)["tecnologias"], "ok, docker")
        self.assertEqual(ig._candidato(repo("x", language=None, topics="não é lista"), USUARIO)["tecnologias"], "")
        muitos = [f"t{i}" for i in range(40)]
        self.assertEqual(len(ig._candidato(repo("x", language="Go", topics=muitos), USUARIO)["tecnologias"].split(", ")), ig.MAX_TECNOLOGIAS)

    def test_tecnologias_sem_repetir_a_linguagem_nem_o_mesmo_assunto(self):
        c = ig._candidato(repo("x", language="Python", topics=["python", "machine-learning", "ml", "machine-learning"]), USUARIO)
        self.assertEqual(c["tecnologias"], "Python, machine-learning, ml")

    def test_nome_que_nao_e_de_repositorio_ou_repositorio_privado_fica_de_fora(self):
        for nome in (None, "", "a b", "../x", "x/y", ".", "..", "a" * 101, 5, ["a"], "x\n", "<b>"):
            self.assertIsNone(ig._candidato(repo("ok", name=nome), USUARIO), repr(nome))
        self.assertIsNone(ig._candidato(repo("secreto", private=True), USUARIO))
        self.assertIsNotNone(ig._candidato(repo("a" * 100), USUARIO))
        self.assertIsNotNone(ig._candidato(repo("nome.com_pontos-e-hifens"), USUARIO))

    def test_o_que_merece_aviso(self):
        casos = [({"fork": True}, "cópia de outro repositório"), ({"archived": True}, "arquivado"), ({"size": 0}, "vazio"),
                 ({"name": USUARIO.upper()}, "repositório do seu perfil"), ({"name": "keylog-em-python"}, "nome que pode assustar quem recruta"),
                 ({"description": "Um Keylogger didático"}, "nome que pode assustar quem recruta"), ({"topics": ["ddos"]}, "nome que pode assustar quem recruta")]
        for campos, aviso in casos:
            c = ig._candidato(repo(campos.pop("name", "projeto"), **campos), USUARIO)
            self.assertEqual(c["fixos"], [aviso], campos)
        for nome in ("cheat-sheet-linux", "hackathon-2025", "stealth-mode", "crack-the-code", "ratinho"):  # Parecidos, mas nada de invasão
            self.assertEqual(ig._candidato(repo(nome), USUARIO)["fixos"], [], nome)
        self.assertEqual(ig._candidato(repo("x", size=None), USUARIO)["fixos"], [])  # Sem o tamanho, não dá para dizer que está vazio

    def test_so_os_seis_mais_recentes_sem_aviso_vem_marcados(self):
        repos = [repo(f"p{i}") for i in range(10)]
        repos[1] = repo("copia", fork=True)
        itens = ig.listar(USUARIO, GitHubDeMentira(repos))["itens"]
        self.assertEqual([i["nome"] for i in itens if i["marcado"]], ["p0", "p2", "p3", "p4", "p5", "p6"])
        self.assertEqual(sum(i["marcado"] for i in itens), ig.MAX_MARCADOS_DE_INICIO)
        self.assertEqual([i["nome"] for i in itens], ["p0", "copia"] + [f"p{i}" for i in range(2, 10)])  # A ordem do GitHub (mais recente primeiro) fica

    def test_o_que_ja_esta_em_meus_projetos_nao_vem_marcado(self):
        portfolio.salvar(nome="Outro nome", link="github.com/Maria-Exemplo/ALFA/")
        portfolio.salvar(nome="beta", link="")
        portfolio.salvar(nome="Gama", link="https://github.com/maria-exemplo/gama.git")
        itens = {i["nome"]: i for i in ig.listar(USUARIO, GitHubDeMentira([repo("alfa"), repo("Beta"), repo("gama"), repo("delta")]))["itens"]}
        for nome in ("alfa", "Beta", "gama"):
            self.assertTrue(itens[nome]["ja_tem"], nome)
            self.assertFalse(itens[nome]["marcado"], nome)
            self.assertIn(ig.JA_TEM, itens[nome]["avisos"])
        self.assertEqual((itens["delta"]["ja_tem"], itens["delta"]["marcado"], itens["delta"]["avisos"]), (False, True, []))

    def test_atualizar_pode_desmarcar_tudo(self):
        itens = ig.listar(USUARIO, GitHubDeMentira([repo("a"), repo("b")]))["itens"]
        self.assertTrue(all(i["marcado"] for i in itens))
        self.assertFalse(any(i["marcado"] for i in ig.atualizar(itens, marcar=False)))
        portfolio.salvar(nome="a")
        self.assertEqual([(i["nome"], i["marcado"]) for i in ig.atualizar(itens)], [("a", False), ("b", True)])

    def test_listar_guarda_o_usuario_so_se_deu_certo(self):
        with self.assertRaises(ValueError):
            ig.listar(USUARIO, GitHubDeMentira(erro=erro_http(404)))
        self.assertEqual(cand_db.meta_obter(ig.CHAVE_USUARIO, ""), "")
        resultado = ig.listar("@" + USUARIO, GitHubDeMentira([]))
        self.assertEqual((resultado["usuario"], resultado["itens"]), (USUARIO, []))
        self.assertEqual(cand_db.meta_obter(ig.CHAVE_USUARIO, ""), USUARIO)


class TestImportar(Base):
    def itens(self, *nomes, **campos):
        return ig.listar(USUARIO, GitHubDeMentira([repo(n, **campos) for n in nomes]))["itens"]

    def test_cadastra_os_campos_certos_e_diz_de_onde_veio(self):
        itens = ig.listar(USUARIO, GitHubDeMentira([repo("chamados", description="Registra os chamados", topics=["sqlite"], homepage="https://exemplo.com.br/c"),
                                                    repo("sem-texto", description=None, topics=[])]))["itens"]
        feito = ig.importar(itens, hoje=HOJE)
        self.assertEqual((feito["importados"], feito["ja_existiam"], feito["falhas"], feito["sem_descricao"]), (["chamados", "sem-texto"], [], [], ["sem-texto"]))
        projetos = {p["nome"]: p for p in cand_db.projetos_listar()}
        self.assertEqual({k: projetos["chamados"][k] for k in ("tecnologias", "descricao", "link", "evidencias")},
                         {"tecnologias": "Python, sqlite", "descricao": "Registra os chamados", "link": f"https://github.com/{USUARIO}/chamados",
                          "evidencias": "Repositório público no GitHub, importado em 30/12/2026. Site no ar: https://exemplo.com.br/c"})
        self.assertEqual((projetos["sem-texto"]["descricao"], projetos["sem-texto"]["evidencias"]), ("", "Repositório público no GitHub, importado em 30/12/2026."))

    def test_so_cadastra_o_que_foi_escolhido(self):
        itens = self.itens("a", "b", "c")
        ig.importar([itens[0], itens[2]], hoje=HOJE)
        self.assertEqual([p["nome"] for p in cand_db.projetos_listar()], ["a", "c"])
        self.assertEqual(ig.importar([], hoje=HOJE), {"importados": [], "ja_existiam": [], "falhas": [], "sem_descricao": []})

    def test_nao_repete_o_que_ja_existe_nem_o_repetido_na_mesma_lista_e_nao_mexe_no_que_a_pessoa_escreveu(self):
        portfolio.salvar(nome="alfa", tecnologias_texto="Excel", descricao="Texto que eu escrevi", link="meu-site.com.br/alfa", evidencias="prints")
        antes = [dict(p) for p in cand_db.projetos_listar()]
        itens = self.itens("alfa", "beta")
        feito = ig.importar([*itens, itens[1]], hoje=HOJE)
        self.assertEqual((feito["importados"], feito["ja_existiam"]), (["beta"], ["alfa", "beta"]))
        depois = {p["nome"]: p for p in cand_db.projetos_listar()}
        self.assertEqual(depois["alfa"], antes[0])
        self.assertEqual(len(depois), 2)
        self.assertEqual(ig.importar(itens, hoje=HOJE)["importados"], [])  # De novo, outra vez: nada de novo

    def test_um_que_falha_nao_derruba_os_outros(self):
        itens = self.itens("a", "b", "c")
        salvar = portfolio.salvar

        def salvar_com_defeito(projeto_id=None, **campos):
            if campos["nome"] == "b":
                raise sqlite3.OperationalError("database is locked")
            return salvar(projeto_id, **campos)
        with mock.patch.object(ig.portfolio, "salvar", salvar_com_defeito), mock.patch.object(ig, "print_log") as log:
            feito = ig.importar(itens, hoje=HOJE)
        self.assertEqual((feito["importados"], feito["falhas"]), (["a", "c"], ["b"]))
        self.assertEqual([p["nome"] for p in cand_db.projetos_listar()], ["a", "c"])
        self.assertTrue(log.called)

    def test_resumo_em_portugues(self):
        def feito(**campos):
            return {"importados": [], "ja_existiam": [], "falhas": [], "sem_descricao": [], **campos}
        texto, ok = ig.resumo(feito(importados=["a"]))
        self.assertEqual((texto.splitlines()[0], ok), ("✔ 1 projeto importado para o Meus projetos.", True))
        texto, ok = ig.resumo(feito(importados=["a", "b", "c"], sem_descricao=["a", "b"], ja_existiam=["d"]))
        self.assertIn("✔ 3 projetos importados", texto)
        self.assertIn("2 vieram sem descrição", texto)
        self.assertIn("1 já estava cadastrado e foi pulado.", texto)
        texto, ok = ig.resumo(feito(importados=["a"], sem_descricao=["a"], ja_existiam=["x", "y"]))
        self.assertIn("1 veio sem descrição", texto)
        self.assertIn("2 já estavam cadastrados e foram pulados.", texto)
        texto, ok = ig.resumo(feito(importados=["a"], falhas=["b", "c"]))
        self.assertEqual(ok, False)
        self.assertIn("Não consegui cadastrar: b, c.", texto)
        self.assertEqual(ig.resumo(feito()), ("Nada foi importado.", True))


class TestCelular(Base):
    def setUp(self):
        super().setUp()
        celular_ig._busca.update(usuario="", itens=[], marcados=set())
        self.addCleanup(celular_ig._busca.update, usuario="", itens=[], marcados=set())
        self.github = self.sem_internet_de_verdade(GitHubDeMentira([repo("alfa"), repo("copia", fork=True), repo("keylog-em-python"), repo("beta")]))

    def agir(self, acao, dados=None, campos=None):
        return celular.agir("importar_github", acao, dados or {}, campos or {})

    def buscar(self, usuario=USUARIO):
        return self.agir("buscar", campos={"usuario": usuario})

    @staticmethod
    def marcas(tela):
        return {b["dados"]["nome"]: b for b in tela["blocos"] if b["t"] == "marca"}

    @staticmethod
    def textos(tela):
        return "\n".join(b.get("texto") or b.get("rotulo") or "" for b in tela["blocos"])

    def test_abre_no_formulario_com_o_usuario_guardado(self):
        cand_db.meta_salvar(ig.CHAVE_USUARIO, USUARIO)
        tela = celular.agir("importar_github")
        self.assertEqual([(b["nome"], b["valor"]) for b in tela["blocos"] if b["t"] == "campo"], [("usuario", USUARIO)])
        self.assertEqual([b["acao"] for b in tela["blocos"] if b["t"] == "botao"], ["buscar"])
        self.assertEqual(self.github.pedidos, [])  # Abrir a tela não fala com o GitHub

    def test_buscar_mostra_a_lista_com_o_que_vem_marcado_e_os_avisos(self):
        tela = self.buscar()
        marcas = self.marcas(tela)
        self.assertEqual({n: m["marcado"] for n, m in marcas.items()}, {"alfa": True, "copia": False, "keylog-em-python": False, "beta": True})
        self.assertIn("cópia de outro repositório", marcas["copia"]["rotulo"])
        self.assertIn("Python", marcas["alfa"]["rotulo"])
        self.assertIn("4 repositórios públicos", self.textos(tela))
        self.assertEqual([b["rotulo"] for b in tela["blocos"] if b["t"] == "botao"], ["📥 Importar os marcados (2)"])
        self.assertTrue(tela["manter"])

    def test_marcar_e_desmarcar_ficam_guardados_no_pc(self):
        self.buscar()
        self.agir("marcar", {"nome": "alfa", "marcada": False})
        tela = self.agir("marcar", {"nome": "copia", "marcada": True})
        self.assertEqual({n: m["marcado"] for n, m in self.marcas(tela).items()}, {"alfa": False, "copia": True, "keylog-em-python": False, "beta": True})
        self.assertIn("(2)", [b["rotulo"] for b in tela["blocos"] if b["t"] == "botao"][0])
        self.assertEqual({n: m["marcado"] for n, m in self.marcas(celular.agir("importar_github")).items()}["copia"], True)  # Reabrir mostra a mesma lista

    def test_nome_inventado_pelo_celular_e_ignorado(self):
        self.buscar()
        for nome in ("nao-existe", 123, None, ["alfa"], {"alfa": 1}, "../x"):
            tela = self.agir("marcar", {"nome": nome, "marcada": True})
            self.assertEqual(sorted(self.marcas(tela)), ["alfa", "beta", "copia", "keylog-em-python"], repr(nome))
        self.assertEqual(celular_ig._busca["marcados"], {"alfa", "beta"})

    def test_importar_cadastra_so_os_marcados_e_a_lista_passa_a_dizer_que_ja_tem(self):
        self.buscar()
        tela = self.agir("importar")
        self.assertEqual([p["nome"] for p in cand_db.projetos_listar()], ["alfa", "beta"])
        self.assertIn("✔ 2 projetos importados", self.textos(tela))
        marcas = self.marcas(tela)
        self.assertEqual([m["marcado"] for m in marcas.values()], [False] * 4)
        self.assertIn(ig.JA_TEM, marcas["alfa"]["rotulo"])
        tela = self.agir("importar")  # Segundo toque: nada marcado, nada repetido
        self.assertIn("Nada marcado", self.textos(tela))
        self.assertEqual(len(cand_db.projetos_listar()), 2)

    def test_o_que_a_pessoa_desmarcou_nao_volta_marcado_depois_de_importar(self):
        self.buscar()
        self.agir("marcar", {"nome": "beta", "marcada": False})  # Sem aviso nenhum, mas ficou de fora de propósito
        tela = self.agir("importar")
        self.assertEqual([p["nome"] for p in cand_db.projetos_listar()], ["alfa"])
        self.assertIn("✔ 1 projeto importado", self.textos(tela))
        self.assertEqual([m["marcado"] for m in self.marcas(tela).values()], [False] * 4)
        self.assertIn("(0)", [b["rotulo"] for b in tela["blocos"] if b["t"] == "botao"][0])

    def test_sem_lista_volta_ao_formulario_com_aviso(self):
        for acao in ("marcar", "importar"):
            tela = self.agir(acao, {"nome": "alfa", "marcada": True})
            self.assertEqual([b["t"] for b in tela["blocos"] if b["t"] in ("marca", "campo")], ["campo"])
            self.assertIn("Busque outra vez", self.textos(tela))
        self.assertEqual(cand_db.projetos_listar(), [])

    def test_erro_da_busca_volta_ao_formulario_com_o_que_foi_digitado(self):
        self.github.erro = erro_http(404)
        tela = self.buscar("usuario-que-nao-existe")
        self.assertEqual([b["valor"] for b in tela["blocos"] if b["t"] == "campo"], ["usuario-que-nao-existe"])
        aviso = [b for b in tela["blocos"] if b["t"] == "aviso"][0]
        self.assertEqual(aviso["ok"], False)
        self.assertIn("Não achei o usuário", aviso["texto"])
        tela = self.buscar("a b")
        self.assertEqual([b["valor"] for b in tela["blocos"] if b["t"] == "campo"], ["a b"])
        self.assertIn("Escreva o seu usuário", self.textos(tela))
        self.assertEqual(celular_ig._busca["itens"], [])

    def test_buscar_de_novo_apaga_a_lista(self):
        self.buscar()
        tela = self.agir("novo")
        self.assertEqual([b["t"] for b in tela["blocos"] if b["t"] in ("marca", "campo")], ["campo"])
        self.assertEqual(celular_ig._busca["itens"], [])

    def test_mostra_no_maximo_40_e_avisa_sem_estourar_a_tela(self):
        self.github.paginas = [[repo(f"p{i:02d}") for i in range(50)]]
        tela = self.buscar()
        self.assertEqual(len(self.marcas(tela)), celular_ig.MAX_NA_TELA)
        self.assertIn(f"Mostrando {celular_ig.MAX_NA_TELA} de 50", self.textos(tela))
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertEqual(sum(m["marcado"] for m in self.marcas(tela).values()), ig.MAX_MARCADOS_DE_INICIO)

    def test_esta_na_lista_de_funcoes_do_celular_e_no_menu(self):
        ids = [f.ID for f in celular.funcoes()]
        self.assertIn("importar_github", ids)
        self.assertIn("importar_github", dict(celular_menu.grupos(ids))["Crescer em TI"])
        self.assertIn("📥 Importar do GitHub", [i["rotulo"] for b in celular.indice()["blocos"] if b["t"] == "opcoes" for i in b["itens"]])


class TestJanela(Base):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        super().setUp()

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        patches = [mock.patch.object(ctk, "CTkToplevel", Escondida), mock.patch.object(ig_gui, "print_log"), mock.patch.object(ig, "print_log")]
        mocks = []
        for patch in patches:
            self.addCleanup(patch.stop)
            mocks.append(patch.start())
        self.log = mocks[1]
        self.github = self.sem_internet_de_verdade(GitHubDeMentira([repo(f"p{i}") for i in range(8)] + [repo("copia", fork=True)]))

    def abrir(self, **opcoes):
        refs = ig_gui.abrir(self.root, **opcoes)
        self.addCleanup(refs["dialogo"].destroy)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def buscar(self, refs, usuario=USUARIO):
        refs["usuario"].delete(0, "end")
        refs["usuario"].insert(0, usuario)
        self.assertTrue(refs["buscar"]())
        refs["esperar"]()

    def test_abre_escondida_com_o_usuario_guardado(self):
        cand_db.meta_salvar(ig.CHAVE_USUARIO, USUARIO)
        refs = self.abrir()
        self.assertEqual(refs["usuario"].get(), USUARIO)
        self.assertEqual((len(refs["caixas"]), refs["contagem"].cget("text")), (0, ""))
        self.assertEqual(self.github.pedidos, [])

    def test_busca_sem_travar_e_mostra_a_lista_com_o_que_vem_marcado(self):
        self.github = self.sem_internet_de_verdade(Bloqueado([repo(f"p{i}") for i in range(8)] + [repo("copia", fork=True)]))
        refs = self.abrir()
        refs["usuario"].insert(0, USUARIO)
        self.assertTrue(refs["buscar"]())
        self.assertIsNone(refs["buscar"]())  # Já tem uma busca andando: outro toque não faz outra
        self.assertEqual(refs["botao_buscar"].cget("state"), "disabled")
        self.assertIn("Buscando", refs["status"].cget("text"))
        self.github.liberar.set()
        refs["esperar"]()
        self.assertEqual(len(self.github.pedidos), 1)
        self.assertEqual(refs["botao_buscar"].cget("state"), "normal")
        self.assertEqual(sorted(refs["caixas"]), sorted([f"p{i}" for i in range(8)] + ["copia"]))
        self.assertEqual([n for n, c in refs["caixas"].items() if c.get()], [f"p{i}" for i in range(ig.MAX_MARCADOS_DE_INICIO)])
        self.assertEqual(refs["contagem"].cget("text"), f"Marcados: {ig.MAX_MARCADOS_DE_INICIO} de 9")
        self.assertIn("9 repositórios públicos de " + USUARIO, refs["status"].cget("text"))
        self.assertEqual(cand_db.projetos_listar(), [])  # Buscar não cadastra nada

    def test_erro_da_busca_aparece_na_janela(self):
        self.github.erro = erro_http(404)
        refs = self.abrir()
        self.buscar(refs, "nao-existe")
        self.assertIn("✘ Não achei o usuário", refs["status"].cget("text"))
        self.assertEqual((len(refs["caixas"]), refs["botao_buscar"].cget("state")), (0, "normal"))

    def test_defeito_inesperado_vira_mensagem_simples_e_vai_para_o_log(self):
        refs = self.abrir()
        with mock.patch.object(ig, "listar", side_effect=RuntimeError("detalhe tecnico")):
            self.buscar(refs)
        self.assertIn("Não consegui buscar agora", refs["status"].cget("text"))
        self.assertNotIn("detalhe tecnico", refs["status"].cget("text"))
        self.assertTrue(self.log.called)

    def test_importar_cadastra_os_marcados_avisa_quem_chamou_e_nao_marca_mais_nada(self):
        chamado = mock.Mock()
        refs = self.abrir(ao_importar=chamado)
        self.buscar(refs)
        refs["caixas"]["p0"].deselect()
        refs["caixas"]["copia"].select()
        feito = refs["importar"]()
        self.assertEqual(feito["importados"], ["p1", "p2", "p3", "p4", "p5", "copia"])
        self.assertEqual([p["nome"] for p in cand_db.projetos_listar()], ["copia", "p1", "p2", "p3", "p4", "p5"])
        chamado.assert_called_once_with()
        self.assertIn("✔ 6 projetos importados", refs["status"].cget("text"))
        self.assertEqual([c.get() for c in refs["caixas"].values()], [0] * 9)
        self.assertEqual(refs["contagem"].cget("text"), "Marcados: 0 de 9")
        self.assertIsNone(refs["importar"]())  # Nada marcado: nada cadastrado, e ninguém é avisado
        self.assertIn("Nada marcado", refs["status"].cget("text"))
        self.assertEqual((len(cand_db.projetos_listar()), chamado.call_count), (6, 1))

    def test_o_que_ja_estava_cadastrado_nao_chama_ao_importar(self):
        for i in range(8):
            portfolio.salvar(nome=f"p{i}")
        chamado = mock.Mock()
        refs = self.abrir(ao_importar=chamado)
        self.buscar(refs)
        refs["caixas"]["copia"].select()
        refs["caixas"]["p0"].select()  # Já cadastrado: pulado
        feito = refs["importar"]()
        self.assertEqual((feito["importados"], feito["ja_existiam"]), (["copia"], ["p0"]))
        chamado.assert_called_once_with()

    def test_banco_travado_nao_derruba_a_janela(self):
        refs = self.abrir()
        self.buscar(refs)
        with mock.patch.object(ig, "importar", side_effect=sqlite3.OperationalError("database is locked")):
            self.assertIsNone(refs["importar"]())
        self.assertIn("Não consegui cadastrar agora", refs["status"].cget("text"))
        self.assertTrue(self.log.called)

    def test_meus_projetos_tem_o_botao_que_abre_o_importador_e_recarrega_a_lista(self):
        refs = revisao_gui.abrir_projetos(self.root, modal=False)
        self.addCleanup(refs["dialogo"].destroy)
        with mock.patch.object(ig_gui, "abrir") as abrir:
            refs["importar_github"]()
        abrir.assert_called_once()
        self.assertIs(abrir.call_args.args[0], refs["dialogo"])
        self.assertEqual(len(refs["tabela"].get_children()), 0)
        portfolio.salvar(nome="Novo")
        abrir.call_args.kwargs["ao_importar"]()
        self.assertEqual(len(refs["tabela"].get_children()), 1)


class TestRegistro(unittest.TestCase):
    def test_esta_na_lista_de_novas_funcoes_do_pc_com_alvo_que_abre_e_palavras_de_busca(self):
        achadas = [f for _, _, funcoes in novas_funcoes_gui.GRUPOS for f in funcoes if f[0] == "📥 Importar do GitHub"]
        self.assertEqual(len(achadas), 1)
        titulo, descricao, alvo, palavras = achadas[0]
        self.assertEqual(alvo, "importar_github_gui:abrir")
        self.assertIs(getattr(novas_funcoes_gui.MODULOS["importar_github_gui"], "abrir"), ig_gui.abrir)
        self.assertIn("5.0.67", descricao)
        indice = novas_funcoes_gui._chave(f"{titulo} {descricao} {palavras}")
        for consulta in ("github", "importar", "repositorios", "trazer projetos", "importar do github", "meus projetos"):
            self.assertTrue(novas_funcoes_gui.casa(consulta, indice), consulta)

    def test_abrir_aceita_so_a_janela_principal_e_mais_nada_obrigatorio(self):
        inspect.signature(ig_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        self.assertEqual([p.name for p in inspect.signature(ig_gui.abrir).parameters.values() if p.default is p.empty], ["root"])


class TestArquitetura(unittest.TestCase):
    def arvore(self, nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            return ast.parse(arquivo.read())

    def imports(self, nome):
        nomes = set()
        for no in ast.walk(self.arvore(nome)):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(no.module)
        return nomes

    def test_regra_e_celular_sem_janela_e_so_a_regra_fala_com_a_internet(self):
        regra, celular_, tela = (self.imports(n) for n in ("importar_github", "celular_importar_github", "importar_github_gui"))
        for sem_janela in (regra, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in celular_ | tela if i.startswith(("urllib", "requests", "http", "socket", "selenium"))], [])  # Só a regra fala com o GitHub
        self.assertEqual((regra | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())

    def test_a_regra_so_conhece_dois_enderecos_e_nao_manda_login_nem_chave(self):
        with open(os.path.join(PASTA_DOS_MODULOS, "importar_github.py"), encoding="utf-8") as arquivo:
            codigo = arquivo.read()
        enderecos = {no.value for no in ast.walk(ast.parse(codigo)) if isinstance(no, ast.Constant) and isinstance(no.value, str) and no.value.startswith(("http://", "https://"))}
        self.assertEqual({e.split("/")[2] for e in enderecos}, {"api.github.com", "github.com"})
        self.assertFalse([e for e in enderecos if e.startswith("http://")])
        self.assertNotRegex(codigo, r"(?i)authorization|bearer|token|password|cookie")  # Nada de credencial: nem no cabeçalho, nem em variável

    def test_arquivos_novos_sem_dado_pessoal_nem_segredo(self):
        proibidos = (r"AIza[0-9A-Za-z_-]{20,}", r"sk-ant-[0-9A-Za-z_-]{10,}", r"gh[pousr]_[0-9A-Za-z]{20,}", r"(?i)\b[cd]:\\\\?users\\", r"\(?\b61\)?\s?9\d{4}-?\d{4}\b",
                     r"[\w.+-]+@[\w-]+\.[\w.-]+")
        for nome in ("importar_github.py", "importar_github_gui.py", "celular_importar_github.py"):
            with open(os.path.join(PASTA_DOS_MODULOS, nome), encoding="utf-8") as arquivo:
                codigo = arquivo.read()
            for padrao in proibidos:
                self.assertIsNone(re.search(padrao, codigo), f"{padrao} em {nome}")


if __name__ == "__main__":
    unittest.main()
