"""As funções do app no celular (modules/celular_*.py): o motor de telas, a conferência do que sai para a página, cada função em uso e a rota /f."""
import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste

import modules.calculadora_de_redes as redes
import modules.candidaturas as cand_db
import modules.cenarios_suporte as cenarios
import modules.celular_pagina as celular_pagina
import modules.celular_telas as celular
import modules.cola_de_comandos as cola
import modules.ingles_ti as ingles
import modules.portfolio_github as pg
import modules.pratica_sql as sql
import modules.proximas_acoes as proximas_acoes
import modules.servidor_mobile as servidor
import modules.treino_tecnico as treino


def _botoes(tela):
    """Tudo que dá para tocar na tela: (rótulo, ação, dados) de botões, opções e caixinhas."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] in ("botao", "marca"):
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _tipos(tela):
    return [b["t"] for b in tela["blocos"]]


def _tocar(funcao, tela, parte, campos=None, **extra):
    """Toca no primeiro botão cujo rótulo tem `parte` e devolve a tela seguinte (como a página faz)."""
    rotulo, acao, dados = next(b for b in _botoes(tela) if parte in b[0])
    return celular.agir(funcao, acao, {**dados, **extra}, campos or {})


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)


class TestMotor(Base):
    def test_todas_as_funcoes_abrem_e_cabem_na_tela(self):
        achadas = celular.funcoes()
        self.assertEqual(len(achadas), len(celular.ADAPTADORES))  # Nenhuma foi pulada por defeito
        self.assertEqual(len({f.ID for f in achadas}), len(achadas))
        indice = celular.agir("")
        self.assertEqual(sorted(i["rotulo"] for b in indice["blocos"] if b["t"] == "opcoes" for i in b["itens"]), sorted(f.TITULO for f in achadas))  # Por grupo, cada uma uma vez
        for f in achadas:
            tela = celular.agir(f.ID)
            self.assertTrue(tela["blocos"], f.ID)
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_validar_corta_o_texto_e_so_deixa_passar_o_que_e_conhecido(self):
        grande = celular.validar(celular.tela("t" * 200, celular.texto("a" * 9000), celular.copiar("c", "b" * 30000)))
        self.assertEqual((len(grande["titulo"]), len(grande["blocos"][0]["texto"]), len(grande["blocos"][1]["texto"])), (80, celular.MAX_TEXTO, celular.MAX_COPIA))
        for ruim in ({"t": "html", "texto": "<b>"}, celular.botao("x", "Ação Inválida"), celular.botao("x", "ok", **{"d": "x" * 2000}),
                     celular.link("x", "javascript:alert(1)"), celular.campo("Nome Ruim", "x"), {"t": "tabela", "colunas": ["a"], "linhas": [["1"]] * 101},
                     celular.marca("x", True, "../x"), "não é bloco"):
            with self.assertRaises(ValueError, msg=str(ruim)[:50]):
                celular.validar({"titulo": "x", "blocos": [ruim]})
        with self.assertRaises(ValueError):
            celular.validar({"titulo": "x", "blocos": [celular.texto("x")] * (celular.MAX_BLOCOS + 1)})

    def test_link_so_de_site_e_campos_so_com_nome_simples(self):
        self.assertEqual(celular.validar(celular.tela("x", celular.link("ok", "https://exemplo.org/a")))["blocos"][0]["url"], "https://exemplo.org/a")
        self.assertEqual(celular.campos_validos({"sql": "SELECT 1", "Nome Ruim": "x", "n": 5, "texto": "y"}), {"sql": "SELECT 1", "texto": "y"})
        self.assertEqual(celular.campos_validos("não é dict"), {})
        self.assertEqual(celular.inteiro(3, 0, 5), 3)
        for ruim in (True, "3", 3.0, -1, 6, None):
            with self.assertRaises(ValueError):
                celular.inteiro(ruim, 0, 5)

    def test_funcao_ou_acao_que_nao_existe(self):
        for funcao, acao in (("nao_existe", "abrir"), ("ingles", "Ação Ruim"), ("ingles", 5), (["x"], "abrir")):
            with self.assertRaises(ValueError, msg=(funcao, acao)):
                celular.agir(funcao, acao, {}, {})

    def test_uma_funcao_com_defeito_e_pulada_sem_derrubar_as_outras(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_ingles", "celular_que_nao_existe")), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["ingles"])
        celular._cache["modulos"] = None  # Volta a carregar todas na próxima


class TestFazerHoje(Base):
    def _acao(self, chave, tipo="Responder", titulo="Loja Boa", detalhe="Quer saber a pretensão", quando=None, link=""):
        return {"chave": chave, "tipo": tipo, "titulo": titulo, "detalhe": detalhe, "quando": quando, "link": link}

    def test_lista_com_os_botoes_e_o_link_so_de_site(self):
        acoes = [self._acao("a:1", quando=datetime(2026, 12, 29, 9, 30), link="https://vaga.exemplo.org/1"), self._acao("a:2", titulo="Outra", link="javascript:x")]
        with mock.patch.object(proximas_acoes, "listar", return_value=acoes):
            tela = celular.agir("fazer_hoje")
        texto = _texto(tela)
        self.assertIn("2 coisa(s) esperando você", texto)
        self.assertIn("Quer saber a pretensão · 29/12 09:30", texto)
        self.assertEqual([b["url"] for b in tela["blocos"] if b["t"] == "link"], ["https://vaga.exemplo.org/1"])
        self.assertEqual([b[1] for b in _botoes(tela) if b[2].get("chave") == "a:2"], ["feito", "amanha", "nao"])

    def test_cada_botao_chama_o_comando_certo_so_para_a_acao_que_existe(self):
        acoes = [self._acao("a:1")]
        for botao, comando in (("feito", "concluir"), ("amanha", "adiar"), ("nao", "dispensar")):
            with mock.patch.object(proximas_acoes, "listar", return_value=acoes), mock.patch.object(proximas_acoes, comando) as chamado:
                tela = celular.agir("fazer_hoje", botao, {"chave": "a:1"}, {})
                chamado.assert_called_once_with(acoes[0])
                self.assertTrue(tela["manter"])
        with mock.patch.object(proximas_acoes, "listar", return_value=acoes), mock.patch.object(proximas_acoes, "concluir") as chamado:
            tela = celular.agir("fazer_hoje", "feito", {"chave": "outra"}, {})
            chamado.assert_not_called()
            self.assertIn("já não estava na lista", _texto(tela))

    def test_sem_nada_pendente(self):
        with mock.patch.object(proximas_acoes, "listar", return_value=[]):
            self.assertIn("Nada pendente", _texto(celular.agir("fazer_hoje")))


class TestIngles(Base):
    def test_cartao_mostrar_e_acertar_grava_na_caixa(self):
        tela = celular.agir("ingles")
        termo = next(b for b in tela["blocos"] if b["t"] == "secao")["texto"]
        significado = _tocar("ingles", tela, "Mostrar")
        self.assertIn(termo, [b["texto"] for b in significado["blocos"] if b["t"] == "secao"])
        self.assertIn("Exemplo:", _texto(significado))
        _tocar("ingles", significado, "Acertei")
        self.assertEqual(json.loads(cand_db.meta_obter(ingles.CHAVE))[termo]["caixa"], 1)
        outro = _tocar("ingles", celular.agir("ingles"), "Mostrar")
        _tocar("ingles", outro, "Errei")
        self.assertIn(0, [e["caixa"] for t, e in json.loads(cand_db.meta_obter(ingles.CHAVE)).items() if t != termo])

    def test_perguntas_de_entrevista_com_esqueleto_que_se_copia(self):
        lista = _tocar("ingles", celular.agir("ingles"), "Perguntas")
        self.assertEqual(len(_botoes(lista)) - 1, len(ingles.FRASES))
        tela = celular.agir("ingles", "frase", {"n": 0}, {})
        campo = next(b for b in tela["blocos"] if b["t"] == "campo")
        self.assertEqual(campo["nome"], "esqueleto")
        self.assertTrue(any(b["t"] == "copiar" and b["campo"] == "esqueleto" for b in tela["blocos"]))

    def test_dados_ruins_nao_gravam_nada(self):
        for acao, dados in (("acertei", {"termo": "não existe"}), ("mostrar", {"termo": 5}), ("frase", {"n": -1}), ("frase", {"n": True}), ("frase", {"n": 999})):
            with self.assertRaises(ValueError, msg=(acao, dados)):
                celular.agir("ingles", acao, dados, {})
        self.assertEqual(cand_db.meta_obter(ingles.CHAVE), None)


class TestTreino(Base):
    def test_cartao_resposta_e_repeticao(self):
        tela = celular.agir("treino")
        pergunta = next(b for b in tela["blocos"] if b["t"] == "secao")["texto"]
        resposta = _tocar("treino", tela, "Mostrar")
        cartao = next(c for c in treino.CARTOES if c[3] == pergunta)
        self.assertIn(cartao[4], _texto(resposta))
        proxima = _tocar("treino", resposta, "Acertei")
        self.assertEqual(json.loads(cand_db.meta_obter(treino.PREFIXO + cartao[0]))["caixa"], 1)
        self.assertNotIn(pergunta, [b["texto"] for b in proxima["blocos"] if b["t"] == "secao"])  # O que acabou de sair não volta na hora

    def test_so_uma_area(self):
        tela = celular.agir("treino", "area", {"area": "Git"}, {})
        self.assertIn("área: Git", _texto(tela))
        pergunta = next(b for b in tela["blocos"] if b["t"] == "secao")["texto"]
        self.assertEqual(next(c for c in treino.CARTOES if c[3] == pergunta)[1], "Git")

    def test_dados_ruins(self):
        for acao, dados in (("mostrar", {"id": "x"}), ("acertei", {"id": "x"}), ("area", {"area": "Culinária"}), ("mostrar", {"id": ["a"]})):
            with self.assertRaises((ValueError, TypeError), msg=(acao, dados)):
                celular.agir("treino", acao, dados, {})


class TestPraticarSql(Base):
    def test_lista_por_nivel_e_marca_do_resolvido(self):
        sql.marcar_resolvido("setores")
        tela = celular.agir("pratica_sql")
        self.assertEqual([b["texto"] for b in tela["blocos"] if b["t"] == "secao"], list(sql.NIVEIS))
        self.assertIn("✔ Nome e andar dos setores", [b[0] for b in _botoes(tela)])
        self.assertIn(f"1 de {len(sql.EXERCICIOS)}", _texto(tela))

    def test_executar_mostra_a_tabela_e_erro_vira_aviso(self):
        ex = sql.exercicio("setores")
        tela = celular.agir("pratica_sql", "executar", {"id": ex.id}, {"sql": ex.solucao})
        tabela = next(b for b in tela["blocos"] if b["t"] == "tabela")
        self.assertEqual(tabela["colunas"], ["nome", "andar"])
        self.assertTrue(tela["manter"])
        for ruim in ("", "DROP TABLE setores", "SELECT * FROM nao_existe", "isto não é sql"):
            tela = celular.agir("pratica_sql", "executar", {"id": ex.id}, {"sql": ruim})
            avisos = [b for b in tela["blocos"] if b["t"] == "aviso"]
            self.assertTrue(avisos and not avisos[0]["ok"], ruim)
            self.assertNotIn("tabela", _tipos(tela))
        self.assertEqual(sql.estado(ex.id), "")

    def test_conferir_certo_marca_resolvido_e_errado_nao(self):
        ex = sql.exercicio("setores")
        celular.agir("pratica_sql", "conferir", {"id": ex.id}, {"sql": "SELECT nome FROM setores"})
        self.assertEqual(sql.estado(ex.id), "")
        tela = celular.agir("pratica_sql", "conferir", {"id": ex.id}, {"sql": ex.solucao})
        self.assertIn("Correto", _texto(tela))
        self.assertEqual(sql.estado(ex.id), "resolvido")

    def test_ver_a_solucao_nao_conta_como_resolver(self):
        tela = celular.agir("pratica_sql", "solucao", {"id": "notebooks"}, {})
        self.assertIn("WHERE tipo = 'Notebook'", _texto(tela))
        self.assertTrue(any(b["t"] == "copiar" for b in tela["blocos"]))
        self.assertEqual(sql.estado("notebooks"), "visto")
        self.assertTrue(any("Ver as tabelas" in b[0] for b in _botoes(celular.agir("pratica_sql", "exercicio", {"id": "notebooks"}, {}))))
        self.assertIn("chamados", _texto(celular.agir("pratica_sql", "tabelas", {}, {})))

    def test_exercicio_que_nao_existe(self):
        with self.assertRaises(ValueError):
            celular.agir("pratica_sql", "exercicio", {"id": "nao_existe"}, {})


class TestCenarios(Base):
    def _passar(self, tela, escolha):
        """Escolhe a opção que está na posição `escolha` de cenarios.opcoes() (os botões vêm embaralhados)."""
        return next(celular.agir("cenarios", a, d, {}) for _, a, d in _botoes(tela) if a == "escolher" and d["o"] == escolha)

    def test_tres_passos_certos_dao_nota_maxima_e_guardam(self):
        tela = celular.agir("cenarios", "iniciar", {"c": "nao_liga"}, {})
        self.assertEqual(sum(a == "escolher" for _, a, _ in _botoes(tela)), cenarios.OPCOES)
        for passo in range(cenarios.RODADAS):
            tela = self._passar(tela, cenarios.MELHOR)
            self.assertTrue(next(b for b in tela["blocos"] if b["t"] == "aviso")["ok"])
            if passo < cenarios.RODADAS - 1:
                tela = _tocar("cenarios", tela, "Continuar")
        self.assertIn(f"Resultado: {cenarios.RODADAS} de {cenarios.RODADAS}", _texto(tela))
        self.assertEqual(cenarios.melhor_nota("nao_liga"), cenarios.RODADAS)
        self.assertIn("O caminho ideal", _texto(tela))

    def test_opcao_errada_mostra_a_melhor_e_a_nota_so_sobe(self):
        tela = celular.agir("cenarios", "iniciar", {"c": "nao_liga"}, {})
        for passo in range(cenarios.RODADAS):
            tela = self._passar(tela, 1)
            self.assertFalse(next(b for b in tela["blocos"] if b["t"] == "aviso")["ok"])
            self.assertIn("A melhor era", _texto(tela))
            if passo < cenarios.RODADAS - 1:
                tela = _tocar("cenarios", tela, "Continuar")
        self.assertEqual(cenarios.melhor_nota("nao_liga"), 0)
        cenarios.registrar("nao_liga", [0, 0, 0])
        celular.agir("cenarios", "escolher", {"c": "nao_liga", "r": 2, "e": [1, 1], "s": 5, "o": 1}, {})
        self.assertEqual(cenarios.melhor_nota("nao_liga"), cenarios.RODADAS)  # Uma tentativa pior não baixa a melhor nota

    def test_lista_mostra_a_melhor_nota(self):
        cenarios.registrar("nao_liga", [0, 1, 1])
        tela = celular.agir("cenarios")
        self.assertIn("Melhor nota: 1 de 3", [i["detalhe"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]])

    def test_dados_ruins(self):
        base = {"c": "nao_liga", "r": 0, "e": [], "s": 1, "o": 0}
        for mudanca in ({"c": "x"}, {"r": 3}, {"r": 1}, {"e": [9]}, {"e": "0"}, {"s": -1}, {"s": "1"}, {"o": 4}, {"o": True}):
            with self.assertRaises(ValueError, msg=mudanca):
                celular.agir("cenarios", "escolher", {**base, **mudanca}, {})
        self.assertIsNone(cenarios.melhor_nota("nao_liga"))


class TestCalculadoraDeRedes(Base):
    def test_calcula_e_mostra_o_que_importa(self):
        tela = _tocar("redes", celular.agir("redes"), "Calcular", {"endereco": "192.168.10.37/26"})
        tabela = next(b for b in tela["blocos"] if b["t"] == "tabela")
        valores = dict(map(tuple, tabela["linhas"]))
        self.assertEqual((valores["Endereço de rede"], valores["Broadcast"], valores["Hosts úteis"]), ("192.168.10.0", "192.168.10.63", "62"))
        self.assertTrue(any(b["t"] == "copiar" for b in tela["blocos"]))

    def test_erro_de_digitacao_vira_aviso_e_guarda_o_que_voce_escreveu(self):
        tela = celular.agir("redes", "calcular", {}, {"endereco": "999.1.1.1/8"})
        self.assertFalse(next(b for b in tela["blocos"] if b["t"] == "aviso")["ok"])
        self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "campo")["valor"], "999.1.1.1/8")

    def test_divide_em_iguais_e_por_setor(self):
        tela = celular.agir("redes", "iguais", {}, {"bloco": "192.168.0.0/24", "quantidade": "4", "setores": ""})
        self.assertEqual([l[2] for l in next(b for b in tela["blocos"] if b["t"] == "tabela")["linhas"]],
                         ["192.168.0.0/26", "192.168.0.64/26", "192.168.0.128/26", "192.168.0.192/26"])
        tela = celular.agir("redes", "vlsm", {}, {"bloco": "192.168.0.0/24", "quantidade": "", "setores": "Vendas 100\nTI 50\nRH 25\nSuporte 10"})
        self.assertEqual([l[2] for l in next(b for b in tela["blocos"] if b["t"] == "tabela")["linhas"]],
                         ["192.168.0.0/25", "192.168.0.128/26", "192.168.0.192/27", "192.168.0.224/28"])
        for campos in ({"bloco": "x", "quantidade": "4", "setores": ""}, {"bloco": "192.168.0.0/24", "quantidade": "abc", "setores": ""}):
            self.assertFalse(next(b for b in celular.agir("redes", "iguais", {}, campos)["blocos"] if b["t"] == "aviso")["ok"])

    def test_treino_acerto_erro_e_resposta_ilegivel(self):
        for semente in (1, 2, 3):
            ex = redes.gerar_exercicio(__import__("random").Random(semente))
            tela = celular.agir("redes", "conferir", {"s": semente}, {"resposta": ex.resposta})
            self.assertTrue(next(b for b in tela["blocos"] if b["t"] == "aviso")["ok"], ex.tipo)
        self.assertEqual(redes.placar(), (3, 0))
        celular.agir("redes", "conferir", {"s": 1}, {"resposta": "0.0.0.0"})
        self.assertEqual(redes.placar(), (3, 1))
        tela = celular.agir("redes", "conferir", {"s": 1}, {"resposta": "não sei"})
        self.assertFalse(next(b for b in tela["blocos"] if b["t"] == "aviso")["ok"])
        self.assertEqual(redes.placar(), (3, 1))  # Resposta que não dá para ler não conta
        self.assertEqual(redes.placar(), (3, 1))
        with self.assertRaises(ValueError):
            celular.agir("redes", "conferir", {"s": "1"}, {"resposta": "x"})

    def test_o_treino_tem_a_pergunta_e_o_campo(self):
        tela = celular.agir("redes", "treinar", {}, {})
        self.assertEqual(sum(b["t"] == "campo" for b in tela["blocos"]), 1)
        self.assertIn("Placar: 0 acerto(s) e 0 erro(s).", _texto(tela))


class TestColaDeComandos(Base):
    def test_busca_sem_acento_com_categoria_e_os_botoes_de_ver(self):
        tela = celular.agir("comandos")
        self.assertIn(f"{len(cola.COMANDOS)} comando(s)", _texto(tela))
        tela = celular.agir("comandos", "buscar", {"cat": "Git"}, {"busca": "HISTORICO"})
        self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "campo")["valor"], "HISTORICO")
        ver = [(r, d) for r, a, d in _botoes(tela) if a == "ver"]
        self.assertTrue(ver and all(cola.comando(d["id"]).categoria == "Git" for _, d in ver))
        self.assertEqual({d["q"] for _, d in ver}, {"HISTORICO"})

    def test_ver_mostra_o_cuidado_e_os_dois_botoes_de_copiar(self):
        perigoso = next(c for c in cola.COMANDOS if c.cuidado)
        tela = celular.agir("comandos", "ver", {"id": perigoso.id, "q": "x", "cat": "Todas"}, {})
        self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "aviso")["texto"], perigoso.cuidado)
        self.assertEqual([b["texto"] for b in tela["blocos"] if b["t"] == "copiar"], [perigoso.comando, perigoso.exemplo])
        voltar = next(d for r, a, d in _botoes(tela) if "Voltar" in r)
        self.assertEqual((voltar["q"], voltar["cat"]), ("x", "Todas"))

    def test_mostra_so_os_primeiros_e_dados_ruins(self):
        tela = celular.agir("comandos", "buscar", {}, {"busca": ""})
        self.assertEqual(sum(a == "ver" for _, a, _ in _botoes(tela)), 30)
        for dados in ({"cat": "Culinária"}, {"id": "nao_existe"}):
            with self.assertRaises(ValueError):
                celular.agir("comandos", "ver", dados, {})


class TestPrepararGithub(Base):
    def test_checklist_marca_e_a_nota_sobe(self):
        tela = celular.agir("github")
        marcas = [b for b in tela["blocos"] if b["t"] == "marca"]
        self.assertEqual(len(marcas), len(pg.ITENS))
        self.assertIn("Nota: 0 de 100", _texto(tela))
        tela = celular.agir("github", "marcar", {"id": "bio", "marcada": True}, {})
        self.assertIn(f"Nota: {pg.item('bio').peso} de 100", _texto(tela))
        self.assertTrue(next(b for b in tela["blocos"] if b["t"] == "marca" and b["dados"]["id"] == "bio")["marcado"])
        celular.agir("github", "marcar", {"id": "bio", "marcada": False}, {})
        self.assertEqual(pg.nota(), 0)

    def test_por_que_e_como_fazer_e_item_que_nao_existe(self):
        tela = celular.agir("github", "info", {"id": "bio"}, {})
        self.assertIn(pg.item("bio").como_fazer, _texto(tela))
        with self.assertRaises(ValueError):
            celular.agir("github", "marcar", {"id": "nao_existe", "marcada": True}, {})
        self.assertEqual(pg.marcados(), set())


class TestRotaDasFuncoes(Base):
    def setUp(self):
        super().setUp()
        endereco, self.codigo = servidor.ligar(processar=lambda *a: [], ip="127.0.0.1", porta=0, controle={"estado": lambda: [], "parar": lambda h: datetime.now(), "retomar": lambda: None,
                                                                                                           "pausada": lambda: False, "resumo": lambda: {}})
        self.addCleanup(servidor.desligar)
        self.porta = int(endereco.rsplit(":", 1)[1])

    def _pedir(self, corpo, cookie="", cabecalho=True):
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=20)
        cabecalhos = {"Content-Type": "application/json", **({servidor.CABECALHO: "1"} if cabecalho else {}), **({"Cookie": cookie} if cookie else {})}
        conexao.request("POST", "/f", body=json.dumps(corpo).encode("utf-8"), headers=cabecalhos)
        resposta = conexao.getresponse()
        dados = json.loads(resposta.read().decode("utf-8"))
        conexao.close()
        return resposta.status, dados

    def _entrar(self):
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=20)
        conexao.request("POST", "/entrar", body=json.dumps({"codigo": self.codigo}).encode("utf-8"), headers={"Content-Type": "application/json", servidor.CABECALHO: "1"})
        resposta = conexao.getresponse()
        resposta.read()
        conexao.close()
        return resposta.getheader("Set-Cookie").split(";")[0]

    def test_so_com_a_sessao_e_o_cabecalho_da_pagina(self):
        self.assertEqual(self._pedir({"funcao": ""})[0], 401)
        self.assertEqual(self._pedir({"funcao": ""}, self._entrar(), cabecalho=False)[0], 403)

    def test_indice_funcao_e_erros_em_portugues(self):
        cookie = self._entrar()
        status, tela = self._pedir({"funcao": ""}, cookie)
        self.assertEqual(status, 200)
        self.assertEqual(sum(len(b["itens"]) for b in tela["blocos"] if b["t"] == "opcoes"), len(celular.ADAPTADORES))
        status, tela = self._pedir({"funcao": "github", "acao": "marcar", "dados": {"id": "bio", "marcada": True}, "campos": {}}, cookie)
        self.assertEqual((status, tela["manter"]), (200, True))
        self.assertEqual(pg.marcados(), {"bio"})
        status, erro = self._pedir({"funcao": "nao_existe"}, cookie)
        self.assertEqual((status, erro["erro"]), (400, "Essa função não existe."))
        self.assertEqual(self._pedir({"funcao": "github", "acao": "marcar", "dados": {"id": "x"}}, cookie)[0], 400)
        self.assertEqual(self._pedir({"funcao": "github", "acao": "Ruim!"}, cookie)[0], 400)

    def test_a_pagina_tem_o_painel_das_funcoes(self):
        pagina = servidor._Pedido._pagina(True)
        for trecho in ('id="tela"', 'id="gaveta"', 'id="abas"', 'chamar("/f"', "function desenharTela"):
            self.assertIn(trecho, pagina)
        self.assertNotIn("%FUNCOES", pagina)
        self.assertNotIn("innerHTML", servidor.PAGINA.split("function desenharBloco")[1])  # O que vem do PC entra na página só como texto


@unittest.skipUnless(shutil.which("node"), "sem Node.js neste computador")
class TestJavascriptDaPagina(unittest.TestCase):
    """O JavaScript da página do celular rodado no Node: a página inteira compila e as telas das funções funcionam num DOM de mentira."""
    def _rodar(self, *argumentos, conteudo):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = os.path.join(pasta, "pagina.js")
            with open(arquivo, "w", encoding="utf-8") as f:
                f.write(conteudo)
            return subprocess.run(["node", *[a.replace("%ARQUIVO%", arquivo) for a in argumentos]], capture_output=True, text=True, encoding="utf-8", timeout=60)

    def test_a_pagina_inteira_nao_tem_erro_de_sintaxe(self):
        js = re.search(r"<script>(.*)</script>", servidor._Pedido._pagina(True), re.S).group(1)
        r = self._rodar("--check", "%ARQUIVO%", conteudo=js)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_as_telas_das_funcoes_num_dom_de_mentira(self):
        r = self._rodar(os.path.join(os.path.dirname(os.path.abspath(__file__)), "testar_pagina_celular.js"), "%ARQUIVO%", conteudo=celular_pagina.JS)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PÁGINA DAS FUNÇÕES: OK", r.stdout)


if __name__ == "__main__":
    unittest.main()
