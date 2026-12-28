"""Explique em 20 segundos: o banco de conceitos (cada explicação-modelo tira nota 100 na própria conferência), as conferências locais (tamanho, ideias-chave,
abertura, siglas, analogia e muletas), a nota com a conta à mostra, o que fica no banco do app (melhor nota, tentativas e data, nunca o texto), a ordem da lista,
o sorteio, a função no celular e a janela escondida.
Tudo local: pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import importlib
import inspect
import json
import os
import random
import re
import tkinter
import unittest
from datetime import date
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_explique as celular_explique
import modules.celular_telas as celular
import modules.explique_ti as explique
import modules.explique_ti_gui as explique_gui
import modules.ui_tema as tema

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
ESTE_ARQUIVO = os.path.abspath(__file__)
MEUS_MODULOS = ("explique_ti", "explique_ti_gui", "celular_explique")
IDEIA_1 = "O DNS traduz nome em endereço."  # As três ideias-chave do DNS, uma frase para cada
IDEIA_2 = "O computador pergunta ao servidor."
IDEIA_3 = "Sem ele teríamos de decorar os números."
FRASES_DOS_LIMITES = ("sem IA e sem internet", "não entende o sentido", "sem consultar fontes oficiais", "não é guardado")  # O que as telas dizem sobre o que a função não faz


def conferencia(texto, chave, conceito="dns"):
    return next(c for c in explique.conferir(conceito, texto).conferencias if c.chave == chave)


def palavras(n):
    return " ".join(["casa"] * n)


def banco_do_app():
    """Tudo o que está nas anotações do app (chave -> valor), para conferir o que foi e o que não foi guardado."""
    with cand_db._conexao() as con:
        return {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta")}


def os_meus_arquivos():
    return [ESTE_ARQUIVO] + [os.path.join(PASTA_DOS_MODULOS, nome + ".py") for nome in MEUS_MODULOS]


class TestBanco(unittest.TestCase):
    def test_o_banco_tem_cerca_de_40_conceitos_nas_5_areas(self):
        self.assertGreaterEqual(len(explique.CONCEITOS), 38)
        self.assertEqual(explique.AREAS, ("Redes", "Sistemas", "Nuvem e infraestrutura", "Segurança", "Atendimento e dados"))
        for area in explique.AREAS:
            self.assertGreaterEqual(len(explique.conceitos(area)), 5, area)
        self.assertEqual({c.area for c in explique.CONCEITOS}, set(explique.AREAS))
        self.assertEqual(sum(len(explique.conceitos(a)) for a in explique.AREAS), len(explique.CONCEITOS))

    def test_ids_e_nomes_sao_unicos_e_o_id_serve_de_chave_do_banco_e_de_dados_do_celular(self):
        ids = [c.id for c in explique.CONCEITOS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len({c.nome for c in explique.CONCEITOS}), len(ids))
        for c in explique.CONCEITOS:
            self.assertRegex(c.id, r"^[a-z0-9_]{1,30}$")
            self.assertIs(explique.conceito(c.id), c)
            self.assertLessEqual(len(c.nome), 60, c.id)

    def test_conceito_e_area_que_nao_existem_dao_erro_claro(self):
        for ruim in ("nao_existe", "", None, 5, ["dns"], {"dns": 1}, b"dns", "DNS"):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                explique.conceito(ruim)
        for ruim in ("Cozinha", "", 3):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                explique.conceitos(ruim)
        self.assertEqual(explique.conceitos(), explique.CONCEITOS)

    def test_cada_conceito_tem_todos_os_campos_e_o_formato_pedido(self):
        for c in explique.CONCEITOS:
            for campo in ("nome", "modelo", "analogia", "pergunta", "resposta", "erro"):
                valor = getattr(c, campo)
                self.assertIsInstance(valor, str, (c.id, campo))
                self.assertEqual(valor, valor.strip(), (c.id, campo))
                self.assertGreater(len(valor), 2 if campo == "nome" else 8, (c.id, campo))
            self.assertTrue(c.pergunta.endswith("?"), c.id)
            self.assertEqual(len(explique.frases(c.analogia)), 1, f"{c.id}: a analogia é uma frase só")
            self.assertEqual(c.analogia, c.analogia.replace("\n", " "), c.id)
            self.assertTrue(3 <= len(c.ideias) <= 5, c.id)
            rotulos = [i.texto for i in c.ideias]
            self.assertEqual(len(rotulos), len(set(rotulos)), c.id)
            for i in c.ideias:
                self.assertTrue(i.texto.strip(), c.id)
                self.assertTrue(2 <= len(i.formas) <= 5, f"{c.id}: {i.texto}")
                self.assertEqual(len(i.formas), len(i.padroes))
                for forma in i.formas:
                    self.assertEqual(forma, explique._normalizar(forma), f"{c.id}: forma com acento ou maiúscula")
                    self.assertTrue(forma.strip(), c.id)

    def test_o_modelo_tem_de_38_a_55_palavras_e_cabe_em_20_segundos(self):
        for c in explique.CONCEITOS:
            n = explique.contar_palavras(c.modelo)
            self.assertTrue(38 <= n <= 55, f"{c.id}: {n} palavras")
            self.assertTrue(15 <= explique.tempo_estimado(n) <= 23, f"{c.id}: {explique.tempo_estimado(n)} s")

    def test_cada_modelo_cita_as_proprias_ideias_e_tira_100_em_todas_as_conferencias(self):
        for c in explique.CONCEITOS:
            r = explique.conferir(c.id, c.modelo)
            self.assertEqual(explique.ideias_achadas(c, c.modelo), (True,) * len(c.ideias), c.id)
            self.assertEqual([x.estado for x in r.conferencias], ["ok"] * 6, (c.id, [(x.chave, x.mensagem) for x in r.conferencias if x.estado != "ok"]))
            self.assertEqual(r.nota, 100, c.id)

    def test_o_modelo_de_um_conceito_nao_acha_todas_as_ideias_de_outro(self):
        for a in explique.CONCEITOS:
            for b in explique.CONCEITOS:
                if a is not b:
                    self.assertFalse(all(explique.ideias_achadas(b, a.modelo)), f"o texto de {a.id} tiraria nota cheia de ideias em {b.id}")

    def test_a_pergunta_a_resposta_e_o_erro_comum_nao_repetem_o_modelo(self):
        for c in explique.CONCEITOS:
            self.assertNotEqual(c.resposta, c.modelo)
            self.assertNotEqual(c.erro, c.modelo)
            self.assertNotEqual(c.analogia, c.modelo)
            self.assertNotIn(c.analogia, c.modelo)

    def test_nos_arquivos_desta_funcao_nao_ha_numero_comprido_versao_do_app_nem_contato(self):
        for caminho in os_meus_arquivos():
            with open(caminho, encoding="utf-8") as f:
                fonte = f.read()
            nome = os.path.basename(caminho)
            self.assertIsNone(re.search(r"\d{9,}", fonte), f"{nome}: número de 9 dígitos ou mais (a faxina confunde com CPF ou telefone)")
            self.assertIsNone(re.search(r"\b5\.0\.\d+", fonte), f"{nome}: número de versão do app")
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", fonte), f"{nome}: e-mail")
            self.assertIsNone(re.search(r"\(?\b\d{2}\)?[ -]?9?\d{4}-\d{4}\b", fonte), f"{nome}: telefone")


class TestConferencia(unittest.TestCase):
    def test_contagem_de_palavras_e_tempo_de_fala(self):
        self.assertEqual(explique.contar_palavras(""), 0)
        self.assertEqual(explique.contar_palavras(None), 0)
        self.assertEqual(explique.contar_palavras("  um  dois\ttrês \n quatro "), 4)
        self.assertEqual(explique.contar_palavras("um - dois — três ... 4"), 4)  # Traço e reticências soltos não são palavras
        self.assertEqual([explique.tempo_estimado(n) for n in (0, 36, 48, 60)], [0, 15, 20, 25])  # 2,4 palavras por segundo
        r = explique.conferir("dns", palavras(48))
        self.assertEqual((r.palavras, r.segundos, r.resumo), (48, 20, "48 palavras · uns 20 s de fala"))
        self.assertEqual(explique.conferir("dns", "casa").resumo, "1 palavra · uns 0 s de fala")

    def test_faixas_de_tamanho_e_os_pontos_de_cada_uma(self):
        esperado = {0: (0, "erro"), 19: (0, "erro"), 20: (10, "aviso"), 29: (10, "aviso"), 30: (20, "ok"), 45: (20, "ok"), 60: (20, "ok"), 61: (10, "aviso"), 80: (10, "aviso"),
                    81: (0, "erro"), 300: (0, "erro")}
        for n, (pontos, estado) in esperado.items():
            c = conferencia(palavras(n), "tamanho")
            self.assertEqual((c.pontos, c.estado, c.maximo), (pontos, estado, 20), n)
        self.assertIn("Faltam 5 palavras", conferencia(palavras(25), "tamanho").mensagem)
        self.assertIn("Falta 1 palavra ", conferencia(palavras(29), "tamanho").mensagem)
        self.assertIn("Corte 10 palavras", conferencia(palavras(70), "tamanho").mensagem)
        self.assertIn("uns 29 s", conferencia(palavras(70), "tamanho").mensagem)
        self.assertIn("No tamanho certo", conferencia(palavras(48), "tamanho").mensagem)

    def test_ideias_chave_nenhuma_algumas_e_todas(self):
        nenhuma = conferencia("O DNS é importante.", "ideias")
        um = conferencia(IDEIA_1, "ideias")
        dois = conferencia(f"{IDEIA_1} {IDEIA_2}", "ideias")
        todas = conferencia(f"{IDEIA_1} {IDEIA_2} {IDEIA_3}", "ideias")
        self.assertEqual([c.pontos for c in (nenhuma, um, dois, todas)], [0, 11, 23, 35])
        self.assertEqual([c.estado for c in (nenhuma, um, dois, todas)], ["erro", "aviso", "aviso", "ok"])
        self.assertIn("Nenhuma das 3 ideias-chave", nenhuma.mensagem)
        self.assertIn("Você citou 2 de 3", dois.mensagem)
        self.assertIn("Faltou dizer: sem ele teríamos de decorar os números", dois.mensagem)
        self.assertIn("Você citou as 3 ideias-chave", todas.mensagem)
        achadas = explique.conferir("dns", f"{IDEIA_1} {IDEIA_3}").ideias
        self.assertEqual([apareceu for _, apareceu in achadas], [True, False, True])
        self.assertEqual([texto for texto, _ in achadas], [i.texto for i in explique.conceito("dns").ideias])

    def test_acento_maiuscula_plural_e_palavra_no_meio_nao_atrapalham_mas_ordem_e_distancia_valem(self):
        primeira = lambda texto: explique.ideias_achadas("dns", texto)[0]
        for aceito in ("O DNS TRADUZ NOMES EM ENDEREÇOS", "traduz os nomes dos sites", "traduz o nome", "Traduzindo nome", "converte nomes em número", "transforma o nome em endereco",
                       "ele traduz, sim, nomes"):
            self.assertTrue(primeira(aceito), aceito)
        for recusado in ("traduz um dois tres nome", "nome traduz", "traduza", "converter", "o nome é lindo", "", "trad uz nome"):
            self.assertFalse(primeira(recusado), recusado)

    def test_palavra_curta_vale_inteira_e_palavra_comprida_vale_pelo_comeco(self):
        self.assertEqual(explique._palavra("em"), r"em\b")
        self.assertEqual(explique._palavra("nome"), r"nome\w*")
        padrao = explique._padrao("nome em endereco")
        self.assertTrue(padrao.search("o nome em enderecos"))
        self.assertFalse(padrao.search("o nome empresa endereco"))  # "em" não vale como começo de "empresa"

    def test_ideias_achadas_com_entrada_que_nao_e_texto(self):
        for ruim in (None, 5, b"traduz nome", ["traduz nome"], {"a": 1}):
            self.assertEqual(explique.ideias_achadas("dns", ruim), (False, False, False), repr(ruim))
        with self.assertRaises(ValueError):
            explique.ideias_achadas("nao_existe", "texto")

    def test_abertura_diz_o_que_e_ou_nao(self):
        bom = conferencia("O DNS é o sistema que traduz nomes. Ele ajuda.", "abertura")
        self.assertEqual((bom.pontos, bom.estado), (15, "ok"))
        self.assertEqual(conferencia("DNS significa sistema de nomes de domínio.", "abertura").pontos, 15)
        self.assertEqual(conferencia("O DNS traduz nome em endereço.", "abertura").pontos, 15)  # Não usa “é”, mas a ideia-chave já está na primeira frase
        vago = conferencia("DNS é um negócio que traduz.", "abertura")
        self.assertEqual((vago.pontos, vago.estado), (0, "erro"))
        self.assertIn("negócio", vago.mensagem)
        meio = conferencia("DNS é uma coisa que traduz nome em endereço, como a agenda.", "abertura")
        self.assertEqual((meio.pontos, meio.estado), (8, "aviso"))
        self.assertIn("palavra vaga", meio.mensagem)
        for texto in ("Bom, vou tentar explicar isso aqui para você agora.", "Sim. O DNS é o sistema que traduz nomes.", "Não sei.", ""):
            self.assertEqual(conferencia(texto, "abertura").pontos, 0, texto)
        self.assertIn("vazio", conferencia("", "abertura").mensagem)

    def test_siglas_sem_explicacao_na_propria_frase_perdem_pontos(self):
        base = "O DNS traduz nome em endereço."
        zero = conferencia(base, "siglas")
        uma = conferencia(base + " Ele usa o TCP.", "siglas")
        duas = conferencia(base + " Ele usa o TCP e o UDP.", "siglas")
        self.assertEqual([(c.pontos, c.estado) for c in (zero, uma, duas)], [(10, "ok"), (5, "aviso"), (0, "erro")])
        self.assertIn("A sigla TCP aparece sem explicação", uma.mensagem)
        self.assertIn("As siglas TCP, UDP aparecem sem explicação", duas.mensagem)
        self.assertIn("Nenhuma sigla", zero.mensagem)

    def test_sigla_explicada_na_frase_nao_perde_pontos(self):
        explicadas = ("O TCP é um protocolo que confirma a entrega.", "O TCP (protocolo que confirma a entrega) é usado.", "Usa o protocolo (o TCP) para isso.",
                      "O TCP, um protocolo seguro, confirma tudo.", "O TCP: protocolo que confirma a entrega.", "Um protocolo chamado de TCP confirma tudo.",
                      "O TCP, ou seja, o protocolo confiável, confirma tudo.", "TCP e UDP são protocolos de transporte.", "IPv4 e IPv6 são versões do endereço.")
        for frase in explicadas:
            self.assertEqual(explique.siglas_sem_explicacao(frase), [], frase)
        self.assertEqual(explique.siglas_sem_explicacao("O TCP é um protocolo. O TCP confirma tudo. Sem o TCP nada chega."), [])  # Explicou uma vez, repete à vontade
        self.assertEqual(explique.siglas_sem_explicacao("O TCP confirma tudo. O TCP é um protocolo."), ["TCP"])  # A primeira vez é que conta
        self.assertEqual(explique.siglas_sem_explicacao("Ele usa o TCP e o UDP."), ["TCP", "UDP"])
        self.assertEqual(explique.siglas_sem_explicacao("Ele usa o TCP.", ignorar=("TCP",)), [])

    def test_o_que_nao_e_sigla_ou_todo_mundo_conhece_nao_e_cobrado(self):
        self.assertEqual(explique.siglas_do_texto("Meu PC e a TI do RH, o ID e o PDF no USB com SMS na TV, tudo OK."), [])
        self.assertEqual(explique.siglas_do_texto("SELECT nome FROM tabela WHERE x GROUP BY y; use GET e POST."), [])
        self.assertEqual(explique.siglas_do_texto("o tcp e a vpn em minúsculas, e Maria Silva"), [])  # Quem escreve em minúsculas não é cobrado
        self.assertEqual(explique.siglas_do_texto("As APIs e a API, o IaaS, o PaaS e o IPv6 e o TCP/IP"), ["API", "IaaS", "PaaS", "IPv6", "TCP/IP"])
        self.assertEqual(explique.siglas_do_texto("DNS, DHCP e DNS de novo"), ["DNS", "DHCP"])

    def test_as_siglas_do_proprio_conceito_nao_sao_cobradas(self):
        self.assertEqual(conferencia("O DNS traduz nome em endereço.", "siglas", "dns").pontos, 10)
        self.assertEqual(conferencia("O DNS traduz nome em endereço.", "siglas", "dhcp").pontos, 5)  # No conceito DHCP, o DNS é uma sigla de fora
        self.assertEqual(conferencia("IaaS, PaaS e SaaS são modelos.", "siglas", "iaas_paas_saas").pontos, 10)

    def test_muletas_de_fala_contadas_e_pontos_que_caem_5_por_muleta(self):
        todas = "É tipo um sistema, né? Basicamente isso, meio que assim, praticamente, sei lá, aí vai."
        self.assertEqual(explique.muletas(todas), {"tipo": 1, "né": 1, "basicamente": 1, "meio que": 1, "praticamente": 1, "sei lá": 1, "aí": 1})
        self.assertEqual(explique.muletas("tipo tipo tipo"), {"tipo": 3})
        pontos = [conferencia(t, "muletas").pontos for t in ("sem nenhuma", "tipo assim", "tipo e né", "tipo, né, basicamente", todas)]
        self.assertEqual(pontos, [10, 5, 0, 0, 0])
        self.assertEqual(conferencia("sem nenhuma", "muletas").estado, "ok")
        self.assertEqual(conferencia("tipo assim", "muletas").estado, "aviso")
        self.assertEqual(conferencia("tipo e né", "muletas").estado, "erro")
        self.assertIn("“tipo” (2x)", conferencia("tipo tipo", "muletas").mensagem)

    def test_o_que_parece_muleta_e_nao_e_nao_conta(self):
        for texto in ("Qual o tipo de arquivo?", "O tipo do chamado muda o prazo.", "Há dois tipos de cache.", "Nenhum nem nenhuma nele", "o aipo e o pneu"):
            self.assertEqual(explique.muletas(texto), {}, texto)
        self.assertEqual(explique.muletas("Aí eu liguei, né"), {"aí": 1, "né": 1})  # Sem acento ou com, maiúscula ou não, é a mesma muleta
        self.assertEqual(explique.muletas(""), {})
        self.assertEqual(explique.muletas(None), {})

    def test_analogia_ou_exemplo(self):
        for texto in ("É como uma agenda.", "Por exemplo, o Google.", "Parecido com uma agenda.", "Imagine uma agenda.", "Pense em uma agenda.", "Igual a uma agenda.", "Digamos que é uma agenda.",
                      "COMO UMA AGENDA", "é  como\numa agenda"):
            self.assertTrue(explique.tem_analogia(texto), texto)
            self.assertEqual(conferencia(texto, "analogia").pontos, 10)
        for texto in ("O sistema traduz nomes.", "comoção e incomum", "exemplos de nomes", ""):
            self.assertFalse(explique.tem_analogia(texto), texto)
            self.assertEqual(conferencia(texto, "analogia").pontos, 0)
        self.assertIn("Sem analogia nem exemplo", conferencia("nada", "analogia").mensagem)

    def test_a_nota_e_a_soma_das_parcelas_e_a_conta_mostra_cada_uma(self):
        r = explique.conferir("dns", f"{IDEIA_1} {IDEIA_2} Ele usa o TCP, tipo assim, para responder rápido a cada pedido de uma pessoa.")
        self.assertEqual([c.chave for c in r.conferencias], ["ideias", "tamanho", "abertura", "siglas", "analogia", "muletas"])
        self.assertEqual(sum(c.maximo for c in r.conferencias), 100)
        self.assertEqual(r.nota, sum(c.pontos for c in r.conferencias))
        self.assertEqual(r.nota, 23 + 10 + 15 + 5 + 0 + 5)
        esperado = ("Conta da nota: Ideias-chave 23/35 + Tamanho e tempo 10/20 + Começa dizendo o que é 15/15 + Siglas explicadas 5/10 + Analogia ou exemplo 0/10 "
                    "+ Muletas de fala 5/10 = 58 de 100.")
        self.assertEqual(r.conta, esperado)
        for c in r.conferencias:
            self.assertIn(f"{c.titulo} {c.pontos}/{c.maximo}", r.conta)

    def test_so_ha_nota_com_texto_escrito_e_a_conta_explica_como_a_nota_nasce(self):
        for vazio in ("", "   \n\t ", None, "- ... —"):
            r = explique.conferir("dns", vazio)
            self.assertIsNone(r.nota, repr(vazio))
            self.assertEqual(r.palavras, 0)
            self.assertTrue(r.conta.startswith("Sem nota ainda"), repr(vazio))
            self.assertIn("Ideias-chave (até 35)", r.conta)
        self.assertIsNotNone(explique.conferir("dns", "casa").nota)

    def test_o_estado_acompanha_os_pontos_e_toda_mensagem_diz_o_que_fazer(self):
        ruim = explique.conferir("dns", "Eu acho que é tipo um negócio, né, por causa do TCP e do UDP.")
        for c in ruim.conferencias:
            self.assertEqual(c.estado, "ok" if c.pontos == c.maximo else "erro" if c.pontos == 0 else "aviso", c.chave)
            self.assertTrue(0 <= c.pontos <= c.maximo)
            self.assertGreater(len(c.mensagem), 25, c.chave)
            self.assertTrue(c.mensagem.endswith((".", ")", "”", "?")), c.chave)
        self.assertEqual([c.estado for c in ruim.conferencias], ["erro"] * 6)

    def test_o_modelo_de_outro_conceito_nao_tira_a_nota_de_ideias(self):
        r = explique.conferir("dns", explique.conceito("dhcp").modelo)
        self.assertLess(r.conferencias[0].pontos, 35)
        self.assertLess(r.nota, 100)

    def test_entradas_hostis_nao_quebram(self):
        for hostil in (None, 123, 4.5, b"abc", [], {}, "\x00\x00", "a" * 200000, "🙂" * 500, "DNS " * 4000, "(" * 3000, "\n" * 9000, "é" * 100000, ". " * 5000):
            r = explique.conferir("dns", hostil)
            self.assertTrue(r.nota is None or 0 <= r.nota <= 100, repr(hostil)[:30])
            self.assertEqual(len(r.conferencias), 6)
        for ruim in (None, 5, "", "nao_existe", ["dns"]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                explique.conferir(ruim, "texto")

    def test_textos_sorteados_sempre_dao_nota_de_0_a_100_igual_a_soma_das_parcelas(self):
        rng = random.Random(7)
        vocabulario = ["DNS", "TCP", "IP", "é", "como", "tipo", "né", "traduz", "nome", "endereço", "servidor", "o", "um", "(", ")", ".", ",", "?", "\n", "decorar", "números", "casa",
                       "por exemplo", "chamado de", "basicamente", "UDP", "e", "de"]
        for _ in range(300):
            texto = " ".join(rng.choice(vocabulario) for _ in range(rng.randint(0, 90)))
            conceito = rng.choice(explique.CONCEITOS)
            r = explique.conferir(conceito, texto)
            if r.palavras == 0:
                self.assertIsNone(r.nota)
                continue
            self.assertEqual(r.nota, sum(c.pontos for c in r.conferencias), texto)
            self.assertTrue(0 <= r.nota <= 100, texto)
            for c in r.conferencias:
                self.assertTrue(0 <= c.pontos <= c.maximo, (c.chave, texto))

    def test_conferir_nao_toca_no_banco_nem_na_rede(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")):
            explique.conferir("dns", explique.conceito("dns").modelo)
            explique.ideias_achadas("dns", IDEIA_1)
            explique.siglas_sem_explicacao("O TCP confirma tudo.")
            explique.muletas("tipo")
            explique.sortear(rng=random.Random(1))


class TestProgresso(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def chaves(self):
        return banco_do_app()

    def test_sem_tentativa_nao_ha_progresso(self):
        self.assertIsNone(explique.progresso("dns"))
        self.assertEqual(explique.progressos(), {})
        self.assertEqual(explique.marca(None), "○")
        self.assertEqual(explique.texto_do_progresso(None), "ainda não treinado")
        self.assertEqual([k for k in self.chaves() if k.startswith("explique_ti")], [])

    def test_a_primeira_nota_guarda_melhor_tentativa_e_data(self):
        novo, antes = explique.registrar("dns", 80, hoje=date(2026, 12, 28))
        self.assertIsNone(antes)
        self.assertEqual(novo, explique.Progresso(80, 1, "2026-12-28"))
        self.assertEqual(json.loads(self.chaves()["explique_ti:dns"]), {"melhor": 80, "tentativas": 1, "ultima": "2026-12-28"})
        self.assertEqual(explique.progresso("dns"), novo)
        self.assertEqual(explique.progressos(), {"dns": novo})

    def test_a_melhor_nota_so_sobe_as_tentativas_contam_e_a_data_e_a_da_ultima(self):
        explique.registrar("dns", 80, hoje=date(2026, 12, 20))
        novo, antes = explique.registrar("dns", 60, hoje=date(2026, 12, 21))
        self.assertEqual((novo, antes), (explique.Progresso(80, 2, "2026-12-21"), 80))
        novo, antes = explique.registrar("dns", 95, hoje=date(2026, 12, 22))
        self.assertEqual((novo, antes), (explique.Progresso(95, 3, "2026-12-22"), 80))
        novo, antes = explique.registrar("dns", 95)
        self.assertEqual((novo.melhor, novo.tentativas, antes), (95, 4, 95))
        self.assertEqual(novo.ultima, date.today().isoformat())
        novo, _ = explique.registrar("dns", 0)
        self.assertEqual((novo.melhor, novo.tentativas), (95, 5))

    def test_cada_conceito_tem_a_sua_chave_e_so_chaves_do_modulo_sao_criadas(self):
        antes = set(self.chaves())
        explique.registrar("dns", 50)
        explique.registrar("vpn", 70)
        criadas = set(self.chaves()) - antes
        self.assertEqual(criadas, {"explique_ti:dns", "explique_ti:vpn"})
        self.assertEqual(explique.progresso("dns").melhor, 50)
        self.assertEqual(explique.progresso("vpn").melhor, 70)
        self.assertIsNone(explique.progresso("dhcp"))

    def test_nota_invalida_ou_conceito_que_nao_existe_e_recusado_sem_gravar(self):
        for nota in (-1, 101, 50.5, "80", None, True, False, float("nan"), float("inf"), [80], 10 ** 6):
            with self.assertRaises(ValueError, msg=repr(nota)):
                explique.registrar("dns", nota)
        for conceito in ("nao_existe", "", None, 3):
            with self.assertRaises(ValueError, msg=repr(conceito)):
                explique.registrar(conceito, 50)
        with self.assertRaises(ValueError):
            explique.progresso("nao_existe")
        self.assertEqual([k for k in self.chaves() if k.startswith("explique_ti")], [])
        explique.registrar("dns", 0)
        explique.registrar("vpn", 100)
        self.assertEqual((explique.progresso("dns").melhor, explique.progresso("vpn").melhor), (0, 100))

    def test_banco_estragado_e_ignorado_e_a_proxima_tentativa_conserta(self):
        lixos = ("abc", "[]", "5", "null", "true", '{"melhor": 101, "tentativas": 1}', '{"melhor": -1, "tentativas": 1}', '{"melhor": 50, "tentativas": 0}',
                 '{"melhor": true, "tentativas": 1}', '{"melhor": 50, "tentativas": "x"}', '{"melhor": 50.5, "tentativas": 1}', '{"melhor": 50}', '{"tentativas": 2}', "{")
        for lixo in lixos:
            cand_db.meta_salvar("explique_ti:dns", lixo)
            self.assertIsNone(explique.progresso("dns"), lixo)
            self.assertEqual(explique.progressos(), {}, lixo)
            self.assertEqual(explique.ordem()[0].id, explique.CONCEITOS[0].id)  # Valor estragado conta como sem tentativa: a lista segue a ordem do banco
        novo, antes = explique.registrar("dns", 60, hoje=date(2026, 12, 28))
        self.assertEqual((novo, antes), (explique.Progresso(60, 1, "2026-12-28"), None))

    def test_data_estragada_some_mas_a_nota_fica_e_chave_de_conceito_que_nao_existe_e_ignorada(self):
        cand_db.meta_salvar("explique_ti:dns", json.dumps({"melhor": 75, "tentativas": 2, "ultima": "ontem"}))
        cand_db.meta_salvar("explique_ti:nao_existe", json.dumps({"melhor": 75, "tentativas": 2, "ultima": "2026-12-28"}))
        cand_db.meta_salvar("explique_ti:", json.dumps({"melhor": 75, "tentativas": 2, "ultima": "2026-12-28"}))
        cand_db.meta_salvar("explique-ti:vpn", json.dumps({"melhor": 75, "tentativas": 2, "ultima": "2026-12-28"}))  # O _ do LIKE vale por qualquer letra: o código confere o começo
        self.assertEqual(explique.progressos(), {"dns": explique.Progresso(75, 2, "")})
        self.assertEqual(explique.texto_do_progresso(explique.progresso("dns")), "melhor nota 75 · 2 tentativas")

    def test_texto_do_progresso_e_a_marca(self):
        self.assertEqual(explique.texto_do_progresso(explique.Progresso(85, 3, "2026-12-28")), "melhor nota 85 · 3 tentativas · última em 28/12")
        self.assertEqual(explique.texto_do_progresso(explique.Progresso(40, 1, "2026-01-05")), "melhor nota 40 · 1 tentativa · última em 05/01")
        self.assertEqual([explique.marca(explique.Progresso(n, 1, "")) for n in (0, 69, 70, 100)], ["⚠", "⚠", "✔", "✔"])

    def test_o_resumo_da_lista_conta_so_os_conceitos_que_estao_nela(self):
        redes = explique.conceitos("Redes")
        self.assertEqual(explique.resumo_da_lista(redes, {}), f"Nenhum dos {len(redes)} conceitos foi treinado ainda. Comece pelo primeiro da lista.")
        feitos = {"dns": explique.Progresso(50, 1, ""), "vpn": explique.Progresso(70, 2, ""), "raid": explique.Progresso(10, 1, "")}  # O RAID não é de Redes: não entra na conta
        self.assertEqual(explique.resumo_da_lista(redes, feitos), f"2 de {len(redes)} treinados · 1 para melhorar. A lista começa pelo que mais precisa de treino.")
        self.assertEqual(explique.resumo_da_lista([], {}), "Nenhum dos 0 conceitos foi treinado ainda. Comece pelo primeiro da lista.")

    def test_a_lista_mostra_primeiro_os_de_nota_baixa_depois_os_sem_tentativa_e_por_ultimo_os_bons(self):
        for id_, nota in (("dns", 50), ("dhcp", 90), ("vpn", 30), ("nat", 70), ("vlan", 69), ("tcp_udp", 50)):
            explique.registrar(id_, nota)
        ids = [c.id for c in explique.ordem()]
        self.assertEqual(ids[:4], ["vpn", "dns", "tcp_udp", "vlan"])  # Do pior para o melhor; empate fica na ordem do banco (dns vem antes de tcp_udp)
        self.assertEqual(ids[-2:], ["nat", "dhcp"])
        meio = ids[4:-2]
        self.assertEqual(meio, [c.id for c in explique.CONCEITOS if c.id not in {"dns", "dhcp", "vpn", "nat", "vlan", "tcp_udp"}])  # Sem tentativa: ordem do banco
        self.assertEqual(sorted(ids), sorted(c.id for c in explique.CONCEITOS))  # Ninguém some nem repete
        self.assertEqual([c.id for c in explique.ordem("Redes")][:4], ["vpn", "dns", "tcp_udp", "vlan"])
        self.assertEqual({c.area for c in explique.ordem("Segurança")}, {"Segurança"})
        with self.assertRaises(ValueError):
            explique.ordem("Cozinha")

    def test_melhorar_a_nota_muda_o_lugar_na_lista(self):
        explique.registrar("dns", 40)
        self.assertEqual(explique.ordem()[0].id, "dns")
        explique.registrar("dns", 90)
        self.assertEqual(explique.ordem()[-1].id, "dns")

    def test_a_lista_le_o_banco_uma_vez_so_e_aceita_o_progresso_pronto(self):
        explique.registrar("dns", 40)
        with mock.patch.object(cand_db, "meta_com_prefixo", wraps=cand_db.meta_com_prefixo) as lendo:
            explique.ordem()
            explique.ordem("Redes")
        self.assertEqual(lendo.call_count, 2)
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")):
            self.assertEqual(explique.ordem(feitos={"vpn": explique.Progresso(10, 1, "")})[0].id, "vpn")

    def test_sortear_nao_repete_o_ultimo_respeita_a_area_e_so_repete_se_nao_ha_outro(self):
        rng = random.Random(3)
        ultimo, vistos = "dns", set()
        for _ in range(1000):
            c = explique.sortear(ultimo=ultimo, rng=rng)
            self.assertNotEqual(c.id, ultimo)
            vistos.add(c.id)
            ultimo = c.id
        self.assertEqual(vistos, {c.id for c in explique.CONCEITOS})  # Todos podem sair
        for area in explique.AREAS:
            for _ in range(20):
                self.assertEqual(explique.sortear(area, rng=rng).area, area)
        unico = explique.conceito("dns")
        with mock.patch.object(explique, "conceitos", return_value=(unico,)):
            self.assertIs(explique.sortear(ultimo="dns"), unico)
        self.assertIn(explique.sortear(ultimo="id_que_nao_existe", rng=rng), explique.CONCEITOS)
        with self.assertRaises(ValueError):
            explique.sortear("Cozinha")

    def test_o_texto_digitado_nunca_vai_para_o_banco_so_a_nota(self):
        segredo = "SegredoXYZ meu texto particular sobre o DNS que traduz nome em endereço"
        r = explique.conferir("dns", segredo)
        explique.registrar("dns", r.nota)
        explique.ideias_achadas("dns", segredo)
        explique.progressos()
        banco = self.chaves()
        self.assertEqual({k for k in banco if k.startswith("explique_ti")}, {"explique_ti:dns"})
        self.assertEqual([k for k, v in banco.items() if "SegredoXYZ" in v or "particular" in v], [])
        self.assertEqual(set(json.loads(banco["explique_ti:dns"])), {"melhor", "tentativas", "ultima"})


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def blocos(self, tela, tipo):
        return [b for b in tela["blocos"] if b["t"] == tipo]

    def botoes(self, tela):
        achados = []
        for b in tela["blocos"]:
            if b["t"] == "botao":
                achados.append((b["rotulo"], b["acao"]))
            elif b["t"] == "opcoes":
                achados += [(i["rotulo"], i["acao"]) for i in b["itens"]]
        return achados

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)

    def tela(self, acao, campos=None, dados=None):
        tela = celular_explique.agir(acao, dados if dados is not None else {}, campos if campos is not None else {})
        validada = celular.validar(tela)
        self.assertEqual(validada["blocos"], tela["blocos"])  # A página não corta nem muda nada do que a função mandou
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        return tela

    def conceitos_da_tela(self, tela):
        """Os botões da lista de conceitos (o bloco de opções cujo primeiro item abre um conceito), onde quer que ele esteja na tela."""
        return next(b for b in self.blocos(tela, "opcoes") if b["itens"] and b["itens"][0]["acao"] == "conceito")["itens"]

    def test_o_adaptador_tem_o_que_o_motor_pede(self):
        self.assertEqual(celular_explique.ID, "explique")
        self.assertRegex(celular_explique.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual(celular_explique.TITULO, explique_gui.TITULO)
        self.assertRegex(celular_explique.TITULO, r"^\W+ \w")  # Começa com um emoji
        self.assertTrue(40 < len(celular_explique.RESUMO) < 200)
        self.assertNotIn(". ", celular_explique.RESUMO)
        self.assertNotIn("Novo na", celular_explique.RESUMO)
        inspect.signature(celular_explique.abrir).bind()
        inspect.signature(celular_explique.agir).bind("conferir", {}, {})

    def test_a_tela_diz_o_que_a_conferencia_nao_faz_e_de_onde_vem_o_modelo(self):
        tela = celular.validar(celular_explique.abrir())
        for frase in FRASES_DOS_LIMITES:
            self.assertIn(frase, self.textos(tela))

    def test_abrir_mostra_as_areas_os_conceitos_com_a_nota_e_o_sortear_sem_nada_do_modelo(self):
        tela = celular.validar(celular_explique.abrir())
        self.assertFalse(tela.get("manter"))
        areas = next(b for b in self.blocos(tela, "opcoes") if b["em_linha"])
        self.assertEqual([(i["acao"], i["dados"]) for i in areas["itens"]], [("lista", {"a": n}) for n in range(6)])
        self.assertEqual([i["rotulo"].startswith("✔ ") for i in areas["itens"]], [True, False, False, False, False, False])  # “Todas” é a escolhida
        itens = self.conceitos_da_tela(tela)
        self.assertEqual([i["dados"] for i in itens], [{"c": c.id, "a": 0} for c in explique.CONCEITOS])  # Sem nota nenhuma, a ordem é a do banco
        self.assertEqual({i["detalhe"] for i in itens}, {"ainda não treinado"})
        self.assertEqual([i["rotulo"] for i in itens[:2]], [f"○ {c.nome}" for c in explique.CONCEITOS[:2]])
        self.assertIn(("🎲 Sortear um conceito", "sortear"), self.botoes(tela))
        self.assertEqual(self.blocos(tela, "campo"), [])
        self.assertIn(f"Nenhum dos {len(explique.CONCEITOS)} conceitos foi treinado ainda", self.textos(tela))
        for c in explique.CONCEITOS:
            self.assertNotIn(c.modelo, self.textos(tela))

    def test_a_lista_mostra_a_melhor_nota_e_poe_primeiro_os_fracos_e_os_nao_treinados(self):
        for id_, nota in (("dns", 50), ("dhcp", 90), ("vpn", 30)):
            explique.registrar(id_, nota)
        tela = self.tela("abrir")
        itens = self.conceitos_da_tela(tela)
        self.assertEqual([i["dados"]["c"] for i in itens], [c.id for c in explique.ordem()])
        self.assertEqual([i["dados"]["c"] for i in itens[:2]], ["vpn", "dns"])
        self.assertEqual(itens[-1]["dados"]["c"], "dhcp")
        por_id = {i["dados"]["c"]: i for i in itens}
        self.assertEqual(por_id["vpn"]["rotulo"], "⚠ VPN")
        self.assertEqual(por_id["dhcp"]["rotulo"], "✔ DHCP")
        self.assertEqual(por_id["nat"]["rotulo"], "○ NAT")
        for id_ in ("vpn", "dns", "dhcp", "nat"):
            self.assertEqual(por_id[id_]["detalhe"], explique.texto_do_progresso(explique.progresso(id_)))
        self.assertIn(f"3 de {len(explique.CONCEITOS)} treinados · 2 para melhorar", self.textos(tela))

    def test_cada_area_mostra_so_os_conceitos_dela_e_leva_a_area_nos_botoes(self):
        for n, area in enumerate(explique.AREAS, 1):
            tela = self.tela("lista", dados={"a": n})
            itens = self.conceitos_da_tela(tela)
            self.assertEqual([i["dados"]["c"] for i in itens], [c.id for c in explique.ordem(area)], area)
            self.assertEqual({i["dados"]["a"] for i in itens}, {n})
            areas = next(b for b in self.blocos(tela, "opcoes") if b["em_linha"])
            self.assertEqual([i["rotulo"].startswith("✔ ") for i in areas["itens"]], [k == n for k in range(6)])
            self.assertIn(f"{area}: {len(itens)} conceitos", [b["texto"] for b in self.blocos(tela, "secao")])
            self.assertEqual([b["dados"] for b in self.blocos(tela, "botao") if b["acao"] == "sortear"], [{"a": n}])

    def test_o_conceito_mostra_o_campo_e_os_botoes_e_nada_do_que_so_aparece_depois(self):
        c = explique.conceito("dns")
        tela = self.tela("conceito", dados={"c": "dns", "a": 2})
        self.assertFalse(tela.get("manter"))
        self.assertEqual([(x["nome"], x["valor"]) for x in self.blocos(tela, "campo")], [("explicacao", "")])
        self.assertGreaterEqual(self.blocos(tela, "campo")[0]["linhas"], 5)
        self.assertEqual(self.botoes(tela), [("← Conceitos", "lista"), ("✔ Conferir", "conferir"), ("🎲 Sortear outro", "sortear")])
        self.assertEqual(self.blocos(tela, "botao")[0]["dados"], {"a": 2})
        self.assertEqual([i["dados"] for i in self.blocos(tela, "opcoes")[0]["itens"]], [{"c": "dns", "a": 2}, {"a": 2, "u": "dns"}])
        self.assertIn(c.nome, [b["texto"] for b in self.blocos(tela, "secao")])
        self.assertIn(f"{c.area} · ainda não treinado", self.textos(tela))
        for escondido in (c.modelo, c.analogia, c.pergunta, c.resposta, c.erro):
            self.assertNotIn(escondido, self.textos(tela))
        self.assertEqual(self.blocos(tela, "copiar"), [])

    def test_conferir_mostra_nota_conta_e_avisos_e_so_depois_o_modelo(self):
        c = explique.conceito("dns")
        r = explique.conferir(c, c.modelo)
        tela = self.tela("conferir", {"explicacao": c.modelo}, {"c": "dns", "a": 0})
        self.assertTrue(tela["manter"])  # O resultado aparece embaixo do que você tocou
        self.assertIn("Nota: 100 de 100", [b["texto"] for b in self.blocos(tela, "secao")])
        avisos = [(a["texto"], a["ok"]) for a in self.blocos(tela, "aviso")]
        self.assertEqual(avisos[:6], [(f"{explique.ICONES[x.estado]} {x.titulo} ({x.pontos}/{x.maximo}): {x.mensagem}", x.estado == "ok") for x in r.conferencias])
        self.assertEqual(avisos[6], ("✔ Primeira nota deste conceito guardada: 100.", True))
        self.assertEqual(len(avisos), 7)
        for texto in (r.resumo, r.conta, c.modelo, c.analogia, c.pergunta, f"Resposta curta: {c.resposta}", c.erro):
            self.assertIn(texto, [b["texto"] for b in self.blocos(tela, "texto")])
        self.assertEqual([(b["rotulo"], b["texto"], b.get("campo")) for b in self.blocos(tela, "copiar")], [("📋 Copiar a explicação-modelo", c.modelo, None)])
        self.assertEqual([x["valor"] for x in self.blocos(tela, "campo")], [c.modelo])  # O que você escreveu volta no campo, para ajustar e conferir de novo
        self.assertEqual(self.botoes(tela)[:3], [("← Conceitos", "lista"), ("✔ Conferir", "conferir"), ("🎲 Sortear outro", "sortear")])
        posicoes = {b["t"]: i for i, b in reversed(list(enumerate(tela["blocos"])))}
        self.assertGreater(min(i for i, b in enumerate(tela["blocos"]) if b["t"] == "aviso"), posicoes["opcoes"])  # Nada do resultado fica acima dos botões

    def test_nota_baixa_mostra_os_avisos_em_vermelho_e_o_que_fazer(self):
        tela = self.tela("conferir", {"explicacao": "O DNS é tipo um negócio, né, por causa do TCP e do UDP."}, {"c": "dns", "a": 0})
        avisos = self.blocos(tela, "aviso")
        self.assertEqual([a["ok"] for a in avisos[:6]], [False] * 6)
        self.assertTrue(all(a["texto"].startswith("✘ ") for a in avisos[:6]))
        self.assertIn("Nenhuma das 3 ideias-chave", avisos[0]["texto"])
        self.assertIn("Achei 2 muletas", avisos[5]["texto"])
        self.assertIn("Nota: 0 de 100", [b["texto"] for b in self.blocos(tela, "secao")])

    def test_conferir_guarda_so_a_nota_e_nunca_o_texto(self):
        segredo = "SegredoXYZ meu texto particular: o DNS traduz nome em endereço"
        tela = self.tela("conferir", {"explicacao": segredo}, {"c": "dns", "a": 0})
        nota = explique.conferir("dns", segredo).nota
        self.assertEqual(explique.progresso("dns"), explique.Progresso(nota, 1, date.today().isoformat()))
        banco = banco_do_app()
        self.assertEqual({k for k in banco if k.startswith("explique_ti")}, {"explique_ti:dns"})
        self.assertEqual([k for k, v in banco.items() if "SegredoXYZ" in v or "particular" in v], [])
        self.assertEqual([x["valor"] for x in self.blocos(tela, "campo")], [segredo])  # Só volta para a tela, no campo
        celular_explique.abrir()
        self.assertEqual([x["valor"] for x in self.blocos(self.tela("conceito", dados={"c": "dns", "a": 0}), "campo")], [""])  # E não volta mais depois

    def test_conferir_de_novo_conta_a_tentativa_e_diz_se_foi_a_melhor(self):
        c = explique.conceito("dns")
        fraco = {"explicacao": "O DNS traduz nome em endereço, por exemplo."}
        primeira = self.tela("conferir", fraco, {"c": "dns", "a": 0})
        nota_fraca = explique.conferir(c, fraco["explicacao"]).nota
        self.assertIn(f"✔ Primeira nota deste conceito guardada: {nota_fraca}. Leia o modelo abaixo e tente de novo para subir.", self.textos(primeira))
        segunda = self.tela("conferir", {"explicacao": c.modelo}, {"c": "dns", "a": 0})
        self.assertIn(f"✔ Nova melhor nota: 100 (antes era {nota_fraca}).", self.textos(segunda))
        terceira = self.tela("conferir", fraco, {"c": "dns", "a": 0})
        self.assertIn(f"A sua melhor nota continua 100 (esta foi {nota_fraca}). A tentativa 3 ficou guardada.", self.textos(terceira))
        self.assertEqual((explique.progresso("dns").melhor, explique.progresso("dns").tentativas), (100, 3))
        self.assertIn("melhor nota 100 · 3 tentativas", self.textos(self.tela("conceito", dados={"c": "dns", "a": 0})))

    def test_conferir_sem_texto_avisa_sem_mostrar_o_modelo_nem_gravar(self):
        c = explique.conceito("dns")
        for campos in ({"explicacao": ""}, {"explicacao": "   \n "}, {}, {"explicacao": 5}, {"explicacao": None}, {"explicacao": ["x"]}, {"explicacao": "- ... —"}, {"outro": "texto"}):
            tela = self.tela("conferir", campos, {"c": "dns", "a": 1})
            self.assertTrue(tela["manter"], campos)
            self.assertEqual([(a["texto"], a["ok"]) for a in self.blocos(tela, "aviso")], [("Escreva a sua explicação antes de conferir: o modelo aparece depois.", False)])
            for escondido in (c.modelo, c.analogia, c.pergunta, c.erro):
                self.assertNotIn(escondido, self.textos(tela))
            self.assertEqual(self.blocos(tela, "copiar"), [])
            self.assertNotIn("Nota:", self.textos(tela))
        self.assertIsNone(explique.progresso("dns"))  # Sem texto não é tentativa
        self.assertEqual([k for k in banco_do_app() if k.startswith("explique_ti")], [])

    def test_sortear_nao_repete_o_conceito_da_tela_e_respeita_a_area(self):
        ultimo = "dns"
        for _ in range(40):
            tela = self.tela("sortear", dados={"a": 2, "u": ultimo})
            atual = next(i for i in self.blocos(tela, "opcoes")[0]["itens"] if i["acao"] == "conferir")["dados"]
            self.assertEqual(atual["a"], 2)
            self.assertEqual(explique.conceito(atual["c"]).area, "Sistemas")
            self.assertNotEqual(atual["c"], ultimo)
            ultimo = atual["c"]
        tela = self.tela("sortear", dados={"a": 0})  # Sem o último: qualquer um
        self.assertEqual(self.blocos(tela, "campo")[0]["valor"], "")
        self.assertFalse(tela.get("manter"))

    def test_dados_ruins_do_celular_dao_erro_e_nao_gravam_nada(self):
        for acao in ("lista", "conceito", "conferir", "sortear"):
            for ruim in (-1, 6, 99, "1", None, True, 1.0, [1], {"x": 1}):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    celular_explique.agir(acao, {"a": ruim, "c": "dns", "u": "dns"}, {"explicacao": "O DNS traduz nome em endereço"})
        for acao in ("conceito", "conferir"):
            for ruim in ("nao_existe", "", None, 5, ["dns"], {"dns": 1}, "DNS", b"dns"):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    celular_explique.agir(acao, {"c": ruim, "a": 0}, {"explicacao": "texto"})
            with self.assertRaises(ValueError):
                celular_explique.agir(acao, {"a": 0}, {})
        for ruim in ("nao_existe", None, 5, ["dns"], ""):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                celular_explique.agir("sortear", {"a": 0, "u": ruim}, {})
        self.assertEqual([k for k in banco_do_app() if k.startswith("explique_ti")], [])

    def test_acao_desconhecida_e_dados_que_nao_sao_dicionario_voltam_ao_comeco(self):
        for acao in ("abrir", "nao_existe", "", "CONFERIR", None):
            for dados, campos in (({}, {}), (None, None), ("texto", ["x"]), ({"c": "dns"}, {"explicacao": "outro texto"})):
                tela = celular.validar(celular_explique.agir(acao, dados, campos))
                self.assertEqual(self.conceitos_da_tela(tela)[0]["acao"], "conceito", (acao, dados))
                self.assertFalse(tela.get("manter"))
        self.assertEqual(self.tela("lista", None, None)["titulo"], celular_explique.TITULO)

    def test_texto_hostil_nao_quebra_nem_passa_dos_limites_da_tela(self):
        for texto in ("x" * 20000, "<script>alert(1)</script>" * 200, "\n" * 500 + "a", "ç" * 6000, "DNS " * 3000, "🙂" * 300, "(" * 5000, "\x00\x00"):
            tela = celular.validar(celular_explique.agir("conferir", {"c": "dns", "a": 0}, {"explicacao": texto}))
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
            for b in tela["blocos"]:
                if "texto" in b:
                    self.assertLessEqual(len(b["texto"]), celular.MAX_TEXTO)
        for campos in ({"explicacao": "x" * 6000, **{f"campo_{i}": "y" for i in range(30)}}, {"Nome Ruim": "z", "explicacao": "O DNS traduz nome em endereço."}):
            self.tela("conferir", celular.campos_validos(campos), {"c": "dns", "a": 0})

    def test_o_id_e_o_emoji_nao_repetem_os_das_outras_funcoes_do_celular(self):
        outros = [importlib.import_module("modules." + n) for n in celular.ADAPTADORES if n != "celular_explique"]
        self.assertTrue(outros)
        self.assertNotIn(celular_explique.ID, [m.ID for m in outros])
        self.assertNotIn(celular_explique.TITULO, [m.TITULO for m in outros])
        self.assertNotIn(celular_explique.TITULO.split()[0], [m.TITULO.split()[0] for m in outros])

    def test_pelo_motor_do_celular_depois_de_entrar_na_lista(self):
        """A lista ADAPTADORES é acrescentada na junção: aqui o motor ganha o adaptador só durante o teste, como vai ficar."""
        adaptadores = tuple(n for n in celular.ADAPTADORES if n != "celular_explique") + ("celular_explique",)
        with mock.patch.object(celular, "ADAPTADORES", adaptadores), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertIn("explique", [f.ID for f in celular.funcoes()])
            indice = celular.agir("")
            lista = next(b for b in indice["blocos"] if b["t"] == "opcoes")
            self.assertIn(celular_explique.TITULO, [i["rotulo"] for i in lista["itens"]])
            achada = next(b for b in celular.agir("", "buscar", {}, {"busca": "explique"})["blocos"] if b["t"] == "opcoes")
            self.assertIn(celular_explique.TITULO, [i["rotulo"] for i in achada["itens"]])
            tela = celular.agir("explique")
            self.assertEqual(len(self.conceitos_da_tela(tela)), len(explique.CONCEITOS))
            tela = celular.agir("explique", "conceito", {"c": "vpn", "a": 0}, {})
            self.assertEqual([c["nome"] for c in self.blocos(tela, "campo")], ["explicacao"])
            c = explique.conceito("vpn")
            tela = celular.agir("explique", "conferir", {"c": "vpn", "a": 0}, {"explicacao": c.modelo, "Nome Ruim": "x"})
            self.assertIn("Nota: 100 de 100", [b["texto"] for b in self.blocos(tela, "secao")])
            self.assertEqual(explique.progresso("vpn").melhor, 100)
            self.assertEqual(self.conceitos_da_tela(celular.agir("explique", "abrir"))[-1]["dados"]["c"], "vpn")  # Nota boa desce na lista
            with self.assertRaises(ValueError):
                celular.agir("explique", "Ação Ruim", {}, {})
            with self.assertRaises(ValueError):
                celular.agir("explique", "conceito", {"c": "nao_existe"}, {})

    def test_quando_o_banco_trava_a_tela_abre_do_mesmo_jeito(self):
        with mock.patch.object(explique, "progressos", side_effect=RuntimeError("travado")):
            tela = celular.validar(celular_explique.abrir())
        self.assertEqual(len(self.conceitos_da_tela(tela)), len(explique.CONCEITOS))
        self.assertIn(("Não consegui ler as suas notas agora: o banco do app não respondeu. A lista aparece sem notas.", False),
                      [(a["texto"], a["ok"]) for a in self.blocos(tela, "aviso")])
        c = explique.conceito("dns")
        with mock.patch.object(explique, "registrar", side_effect=RuntimeError("travado")), mock.patch.object(explique, "progresso", side_effect=RuntimeError("travado")):
            tela = self.tela("conferir", {"explicacao": c.modelo}, {"c": "dns", "a": 0})
        self.assertIn("Nota: 100 de 100", [b["texto"] for b in self.blocos(tela, "secao")])  # A nota aparece do mesmo jeito
        self.assertIn(("Não consegui guardar a nota agora: o banco do app não respondeu.", False), [(a["texto"], a["ok"]) for a in self.blocos(tela, "aviso")])
        self.assertIn("notas indisponíveis agora", self.textos(tela))
        self.assertIsNone(explique.progresso("dns"))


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
        logica, doc_logica = self.imports("explique_ti")
        celular_, doc_celular = self.imports("celular_explique")
        tela, doc_tela = self.imports("explique_ti_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | tela | celular_) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas"})  # Só o banco do app
        self.assertEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.explique_ti"})
        self.assertEqual({i for i in tela if i.startswith("modules")}, {"modules.explique_ti", "modules.ui_tema"})

    def test_a_logica_nao_usa_rede_nem_arquivo_nem_processo(self):
        logica, _ = self.imports("explique_ti")
        self.assertEqual(logica & {"socket", "urllib", "urllib.request", "http", "requests", "subprocess", "os", "shutil", "sqlite3", "ssl", "webbrowser"}, set())

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(explique_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(explique_gui.abrir).bind(None, None)

    def test_o_emoji_do_titulo_nao_repete_o_de_outra_funcao_da_aba_novas_funcoes(self):
        import modules.novas_funcoes_gui as nf
        emoji = explique_gui.TITULO.split()[0]
        outros = [titulo for _, _, funcoes in nf.GRUPOS for titulo, *_ in funcoes
                  if titulo.split()[0] == emoji and nf._chave(titulo) != nf._chave(explique_gui.TITULO)]
        self.assertEqual(outros, [])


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
        refs = explique_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def ids_da_lista(self, refs):
        """Os ids dos conceitos na ordem em que estão empacotados na lista da esquerda (os que o filtro escondeu não estão)."""
        por_botao = {id(b): i for i, b in refs["botoes"].items()}
        return [por_botao[id(w)] for w in refs["lista"].pack_slaves()]

    def escrever(self, refs, texto):
        refs["caixa"].delete("1.0", "end")
        refs["caixa"].insert("1.0", texto)
        refs["contar"]()

    def texto(self, refs):
        return refs["caixa"].get("1.0", "end-1c")

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def textos_dos_widgets(self, widget):
        achados = []
        for filho in widget.winfo_children():
            try:
                achados.append(filho.cget("text"))
            except Exception:  # Quadros, caixas de texto e barras de rolagem não têm texto
                pass
            achados += self.textos_dos_widgets(filho)
        return achados

    def test_abre_escondida_com_titulo_filtro_lista_caixa_e_botoes(self):
        refs = self.abrir()
        primeiro = explique.ordem()[0]
        self.assertEqual(refs["dialogo"].title(), "🗣 Explique em 20 segundos")
        self.assertEqual(refs["filtro"].cget("values"), ["Todas as áreas", *explique.AREAS])
        self.assertEqual(refs["filtro"].get(), "Todas as áreas")
        self.assertEqual(self.ids_da_lista(refs), [c.id for c in explique.CONCEITOS])  # Sem nota nenhuma: a ordem do banco
        self.assertIs(refs["estado"]["conceito"], primeiro)
        self.assertEqual(refs["titulo"].cget("text"), primeiro.nome)
        self.assertEqual(refs["meta"].cget("text"), f"{primeiro.area} · ainda não treinado")
        self.assertIn(f"“{primeiro.nome}”", refs["pergunta"].cget("text"))
        self.assertEqual(self.texto(refs), "")
        self.assertEqual([refs[b].cget("text") for b in ("botao_conferir", "botao_sortear", "botao_copiar", "botao_fechar")],
                         ["✔ Conferir", "🎲 Sortear um conceito", "📋 Copiar a explicação-modelo", "Fechar"])
        self.assertEqual(refs["status"].cget("text"), "")
        self.assertEqual(refs["botoes"][primeiro.id].cget("fg_color"), tema.cor_par("nav_ativo"))  # O conceito aberto fica destacado
        self.assertEqual({b.cget("fg_color") for i, b in refs["botoes"].items() if i != primeiro.id}, {"transparent"})
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertTrue(refs["caixa"]._textbox.bind("<KeyRelease>"))  # Mexeu no texto, o contador se refaz
        self.assertIn(f"Nenhum dos {len(explique.CONCEITOS)} conceitos foi treinado ainda", refs["resumo_da_lista"].cget("text"))

    def test_a_ajuda_diz_o_que_a_conferencia_nao_faz_e_de_onde_vem_o_modelo(self):
        refs = self.abrir()
        todos = " ".join(str(t) for t in self.textos_dos_widgets(refs["dialogo"]))
        for frase in FRASES_DOS_LIMITES:
            self.assertIn(frase, explique_gui.AJUDA)
            self.assertIn(frase, todos)

    def test_antes_de_conferir_nada_do_resultado_nem_do_modelo_esta_na_tela(self):
        refs = self.abrir()
        c = refs["estado"]["conceito"]
        self.assertEqual(refs["conteudo"].winfo_manager(), "")
        self.assertEqual(refs["dica"].winfo_manager(), "pack")
        for chave in ("modelo", "analogia", "acompanhamento", "erro", "nota", "resumo", "conta"):
            self.assertEqual(refs[chave].cget("text"), "", chave)
        self.assertEqual({r.cget("text") for r in refs["linhas"].values()}, {""})
        todos = " ".join(str(t) for t in self.textos_dos_widgets(refs["dialogo"]))
        for escondido in (c.modelo, c.analogia, c.pergunta, c.resposta, c.erro):
            self.assertNotIn(escondido, todos)
        self.assertIn("só depois de conferir", refs["dica"].cget("text"))

    def test_a_lista_mostra_a_melhor_nota_e_poe_primeiro_os_fracos_e_os_nao_treinados(self):
        for id_, nota in (("dns", 50), ("dhcp", 90), ("vpn", 30), ("nat", 100)):
            explique.registrar(id_, nota)
        refs = self.abrir()
        ids = self.ids_da_lista(refs)
        self.assertEqual(ids, [c.id for c in explique.ordem()])
        self.assertEqual(ids[:2], ["vpn", "dns"])
        self.assertEqual(ids[-2:], ["dhcp", "nat"])
        self.assertEqual(refs["estado"]["conceito"].id, "vpn")  # Abre no que mais precisa de treino
        self.assertEqual(refs["botoes"]["vpn"].cget("text"), "⚠  30  VPN")
        self.assertEqual(refs["botoes"]["dhcp"].cget("text"), "✔  90  DHCP")
        self.assertEqual(refs["botoes"]["nat"].cget("text"), "✔ 100  NAT")
        self.assertEqual(refs["botoes"]["vlan"].cget("text"), "○  --  VLAN")
        self.assertEqual(refs["resumo_da_lista"].cget("text"), f"4 de {len(explique.CONCEITOS)} treinados · 2 para melhorar. A lista começa pelo que mais precisa de treino.")
        self.assertEqual(refs["meta"].cget("text"), "Redes · melhor nota 30 · 1 tentativa · última em " + date.today().strftime("%d/%m"))

    def test_filtro_por_area_mostra_so_a_area_e_troca_o_conceito_se_ele_saiu_da_lista(self):
        refs = self.abrir()
        refs["filtrar"]("Segurança")
        self.assertEqual(self.ids_da_lista(refs), [c.id for c in explique.ordem("Segurança")])
        self.assertEqual(refs["estado"]["conceito"].area, "Segurança")
        self.assertEqual(refs["filtro"].get(), "Segurança")
        self.assertEqual(refs["resumo_da_lista"].cget("text"), "Nenhum dos 6 conceitos foi treinado ainda. Comece pelo primeiro da lista.")
        atual = refs["estado"]["conceito"]
        refs["filtrar"]("Segurança")
        self.assertIs(refs["estado"]["conceito"], atual)  # Continua no mesmo conceito se ele ainda está na lista
        refs["filtro"]._command("Redes")  # É o que o menu chama quando a pessoa escolhe
        self.assertEqual(self.ids_da_lista(refs), [c.id for c in explique.ordem("Redes")])
        self.assertEqual(refs["estado"]["conceito"].area, "Redes")
        refs["filtrar"]("Todas as áreas")
        self.assertEqual(len(self.ids_da_lista(refs)), len(explique.CONCEITOS))
        refs["filtrar"]("área que não existe")  # Valor estranho vale como todas
        self.assertEqual(len(self.ids_da_lista(refs)), len(explique.CONCEITOS))
        self.assertEqual(refs["filtro"].get(), "Todas as áreas")

    def test_clicar_num_conceito_troca_o_texto_limpa_a_caixa_e_esconde_o_resultado(self):
        refs = self.abrir()
        antes = refs["estado"]["conceito"]
        self.escrever(refs, explique.conceito("vpn").modelo)
        refs["conferir"]()
        self.assertEqual(refs["conteudo"].winfo_manager(), "pack")
        refs["botoes"]["vpn"].invoke()
        self.assertEqual(refs["estado"]["conceito"].id, "vpn")
        self.assertEqual(refs["titulo"].cget("text"), "VPN")
        self.assertEqual(self.texto(refs), "")
        self.assertIn("0 palavras", refs["contador"].cget("text"))
        self.assertEqual(refs["conteudo"].winfo_manager(), "")
        self.assertEqual(refs["dica"].winfo_manager(), "pack")
        self.assertEqual(refs["modelo"].cget("text"), "")
        self.assertEqual(refs["botoes"]["vpn"].cget("fg_color"), tema.cor_par("nav_ativo"))
        self.assertEqual(refs["botoes"][antes.id].cget("fg_color"), "transparent")
        self.assertEqual(refs["status"].cget("text"), "")
        with self.assertRaises(ValueError):
            refs["selecionar"]("nao_existe")

    def test_o_contador_conta_palavras_e_segundos_ao_vivo_e_muda_de_cor(self):
        refs = self.abrir()
        cores = {0: "texto_secundario", 1: "texto_secundario", 29: "texto_secundario", 30: "sucesso", 60: "sucesso", 61: "aviso", 80: "aviso", 81: "erro", 200: "erro"}
        for n, cor in cores.items():
            self.escrever(refs, palavras(n))
            esperado = f"{n} {'palavra' if n == 1 else 'palavras'} · uns {explique.tempo_estimado(n)} s de fala · meta: de 30 a 60 palavras (uns 20 s)"
            self.assertEqual(refs["contador"].cget("text"), esperado)
            self.assertEqual(refs["contador"].cget("text_color"), tema.cor_par(cor), n)
        self.assertEqual(refs["contar"](), 200)

    def test_conferir_sem_texto_avisa_e_nao_mostra_o_modelo_nem_guarda(self):
        refs = self.abrir()
        for texto in ("", "   \n  ", "- ... —"):
            self.escrever(refs, texto)
            self.assertIsNone(refs["botao_conferir"].invoke())
            self.assertEqual(refs["status"].cget("text"), "Escreva a sua explicação antes de conferir: o modelo aparece depois.")
            self.assertEqual(refs["status"].cget("text_color"), tema.cor_par("aviso"))
            self.assertEqual(refs["conteudo"].winfo_manager(), "")
        self.assertEqual(refs["modelo"].cget("text"), "")
        self.assertEqual(explique.progressos(), {})

    def test_conferir_mostra_nota_conferencias_conta_e_so_entao_o_modelo(self):
        refs = self.abrir()
        c = refs["estado"]["conceito"]
        self.escrever(refs, c.modelo)
        r = refs["botao_conferir"].invoke()
        self.assertEqual(r.nota, 100)
        self.assertEqual(refs["nota"].cget("text"), "Nota: 100 de 100")
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(refs["resumo"].cget("text"), r.resumo)
        self.assertEqual(refs["conta"].cget("text"), r.conta)
        self.assertEqual(list(refs["linhas"]), [k for k, _, _ in explique.CONFERENCIAS])
        for x in r.conferencias:
            rotulo = refs["linhas"][x.chave]
            self.assertEqual(rotulo.cget("text"), f"✔ {x.titulo} ({x.pontos}/{x.maximo}): {x.mensagem}")
            self.assertEqual(rotulo.cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(refs["conteudo"].winfo_manager(), "pack")
        self.assertEqual(refs["dica"].winfo_manager(), "")
        self.assertEqual(refs["modelo"].cget("text"), c.modelo)
        self.assertEqual(refs["analogia"].cget("text"), c.analogia)
        self.assertEqual(refs["acompanhamento"].cget("text"), f"{c.pergunta}\nResposta curta: {c.resposta}")
        self.assertEqual(refs["erro"].cget("text"), c.erro)
        self.assertEqual(refs["status"].cget("text"), "✔ Primeira nota deste conceito guardada: 100.")
        self.assertEqual(refs["status"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(refs["meta"].cget("text"), f"{c.area} · melhor nota 100 · 1 tentativa · última em " + date.today().strftime("%d/%m"))
        self.assertEqual(explique.progresso(c.id), explique.Progresso(100, 1, date.today().isoformat()))
        self.assertEqual(self.texto(refs), c.modelo)  # O texto continua na caixa, para ajustar e conferir de novo

    def test_nota_baixa_mostra_icones_cores_e_o_que_fazer(self):
        refs = self.abrir()
        self.escrever(refs, "O DNS é tipo um negócio, né, por causa do TCP e do UDP.")
        r = refs["conferir"]()
        self.assertEqual(r.nota, 0)
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("erro"))
        self.assertEqual({k: x.cget("text")[0] for k, x in refs["linhas"].items()}, dict.fromkeys(refs["linhas"], "✘"))
        self.assertEqual({x.cget("text_color") for x in refs["linhas"].values()}, {tema.cor_par("erro")})
        self.assertIn("Nenhuma das 3 ideias-chave", refs["linhas"]["ideias"].cget("text"))
        self.assertIn("Achei 2 muletas de fala", refs["linhas"]["muletas"].cget("text"))
        self.assertEqual(refs["modelo"].cget("text"), refs["estado"]["conceito"].modelo)  # O modelo aparece mesmo com nota baixa: é para aprender
        self.escrever(refs, f"{IDEIA_1} {IDEIA_2} Ele usa o TCP, tipo assim, para responder rápido a cada pedido de uma pessoa.")
        self.assertEqual(refs["conferir"]().nota, 58)
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("aviso"))  # De 50 a 79: aviso
        self.assertEqual([refs["linhas"][k].cget("text")[:2] for k in ("ideias", "tamanho", "abertura", "siglas", "analogia", "muletas")], ["⚠ ", "⚠ ", "✔ ", "⚠ ", "✘ ", "⚠ "])
        self.assertEqual(refs["linhas"]["siglas"].cget("text_color"), tema.cor_par("aviso"))
        self.assertEqual(refs["status"].cget("text"), "✔ Nova melhor nota: 58 (antes era 0).")

    def test_a_melhor_nota_so_sobe_e_a_mensagem_diz(self):
        refs = self.abrir()
        refs["selecionar"]("dns")
        c = explique.conceito("dns")
        self.escrever(refs, "O DNS traduz nome em endereço, por exemplo.")
        nota = refs["conferir"]().nota
        self.assertEqual(refs["status"].cget("text"), f"✔ Primeira nota deste conceito guardada: {nota}. Leia o modelo abaixo e tente de novo para subir.")
        self.escrever(refs, c.modelo)
        refs["conferir"]()
        self.assertEqual(refs["status"].cget("text"), f"✔ Nova melhor nota: 100 (antes era {nota}).")
        self.escrever(refs, "O DNS traduz nome em endereço, por exemplo.")
        refs["conferir"]()
        self.assertEqual(refs["status"].cget("text"), f"A sua melhor nota continua 100 (esta foi {nota}). A tentativa 3 ficou guardada.")
        self.assertEqual(refs["status"].cget("text_color"), tema.cor_par("texto_secundario"))
        self.assertEqual(explique.progresso("dns").tentativas, 3)

    def test_depois_de_conferir_a_lista_se_reordena_e_o_rotulo_mostra_a_nota(self):
        refs = self.abrir()
        primeiro, segundo = refs["estado"]["conceito"], explique.CONCEITOS[1]
        self.assertEqual(self.ids_da_lista(refs)[:2], [primeiro.id, segundo.id])
        self.escrever(refs, primeiro.modelo)
        refs["conferir"]()
        ids = self.ids_da_lista(refs)
        self.assertEqual(ids[0], segundo.id)  # O próximo que precisa de treino sobe
        self.assertEqual(ids[-1], primeiro.id)  # O que foi bem desce
        self.assertEqual(refs["botoes"][primeiro.id].cget("text"), f"✔ 100  {primeiro.nome}")
        self.assertIs(refs["estado"]["conceito"], primeiro)  # E o conceito aberto continua o mesmo, com o resultado na tela
        self.assertEqual(refs["conteudo"].winfo_manager(), "pack")

    def test_copiar_o_modelo_so_depois_de_conferir_e_sem_tocar_na_area_de_transferencia_de_verdade(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        c = refs["estado"]["conceito"]
        refs["botao_copiar"].invoke()
        anexar.assert_not_called()
        self.assertEqual(refs["status"].cget("text"), "Confira a sua explicação primeiro: o modelo aparece depois.")
        self.assertEqual(refs["status"].cget("text_color"), tema.cor_par("aviso"))
        self.assertFalse(refs["copiar_modelo"]())
        self.escrever(refs, c.modelo)
        refs["conferir"]()
        refs["botao_copiar"].invoke()
        limpar.assert_called_once_with()
        anexar.assert_called_once_with(c.modelo)
        self.assertEqual(refs["status"].cget("text"), "✔ Explicação-modelo copiada.")
        refs["selecionar"](explique.CONCEITOS[3].id)  # Trocou de conceito: o modelo do outro também só depois de conferir
        self.assertFalse(refs["copiar_modelo"]())
        self.assertEqual(anexar.call_count, 1)

    def test_sortear_troca_de_conceito_na_area_do_filtro_sem_repetir_o_atual_e_limpa_a_caixa(self):
        refs = self.abrir()
        refs["filtrar"]("Redes")
        for _ in range(30):
            antes = refs["estado"]["conceito"]
            self.escrever(refs, "texto que vai embora")
            c = refs["botao_sortear"].invoke()
            self.assertEqual(c.area, "Redes")
            self.assertNotEqual(c.id, antes.id)
            self.assertIs(refs["estado"]["conceito"], c)
            self.assertEqual(refs["titulo"].cget("text"), c.nome)
            self.assertEqual(self.texto(refs), "")
            self.assertEqual(refs["status"].cget("text"), f"Sorteado: {c.nome}. Escreva a sua explicação e aperte Conferir.")
            self.assertEqual(refs["botoes"][c.id].cget("fg_color"), tema.cor_par("nav_ativo"))
        refs["filtrar"]("Todas as áreas")
        vistos = {refs["sortear"]().area for _ in range(80)}
        self.assertEqual(vistos, set(explique.AREAS))

    def test_fechar_e_esc_fecham_sem_guardar_o_texto(self):
        refs = self.abrir()
        self.escrever(refs, "SegredoXYZ escrito e não conferido")
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))  # O Esc chama a mesma função do botão
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama
        self.assertFalse(refs["dialogo"].winfo_exists())
        self.assertEqual({k: v for k, v in banco_do_app().items() if "SegredoXYZ" in v}, {})

    def test_banco_travado_ao_abrir_e_ao_conferir(self):
        explique.registrar("vpn", 90)
        with mock.patch.object(explique, "progressos", side_effect=RuntimeError("travado")):
            refs = self.abrir()  # Abre mesmo assim, com a lista sem notas
        self.assertEqual(self.ids_da_lista(refs), [c.id for c in explique.CONCEITOS])
        self.assertEqual({b.cget("text")[0] for b in refs["botoes"].values()}, {"○"})
        self.assertEqual(refs["status"].cget("text"), explique_gui.AVISO_DO_BANCO)
        self.assertEqual(refs["status"].cget("text_color"), tema.cor_par("aviso"))
        c = refs["estado"]["conceito"]
        self.escrever(refs, c.modelo)
        with mock.patch.object(explique, "registrar", side_effect=RuntimeError("travado")):
            r = refs["conferir"]()
        self.assertEqual(r.nota, 100)
        self.assertEqual(refs["nota"].cget("text"), "Nota: 100 de 100")  # O resultado aparece do mesmo jeito
        self.assertEqual(refs["modelo"].cget("text"), c.modelo)
        self.assertIn("Não consegui guardar a nota agora", refs["status"].cget("text"))
        self.assertEqual(refs["status"].cget("text_color"), tema.cor_par("aviso"))
        self.assertIsNone(explique.progresso(c.id))
        with mock.patch.object(explique, "progressos", side_effect=RuntimeError("travado")):
            refs["filtrar"]("Redes")  # Trocar de área com o banco travado também não quebra
        self.assertEqual(refs["status"].cget("text"), explique_gui.AVISO_DO_BANCO)

    def test_o_conteudo_cabe_na_altura_da_janela_mesmo_com_todo_o_resultado_na_tela(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada parte pede: sem folga, um botão ficaria cortado na tela de 768."""
        refs = self.abrir()
        self.escrever(refs, "O DNS é tipo um negócio, né, por causa do TCP e do UDP. " + palavras(70))
        refs["conferir"]()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        self.assertLessEqual(refs["dialogo"].winfo_reqheight() / escala, 700)  # O tamanho que as partes pedem tem de caber nos 700 x 940 da janela
        self.assertLessEqual(refs["dialogo"].winfo_reqwidth() / escala, 940)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_o_nome_de_cada_conceito_cabe_no_botao_da_lista(self):
        fonte = tema.fonte(12)
        for c in explique.CONCEITOS:
            for p in (None, explique.Progresso(100, 1, ""), explique.Progresso(5, 1, "")):
                rotulo = explique_gui._rotulo(c, p)
                self.assertLessEqual(fonte.measure(rotulo), explique_gui.LARGURA_DA_LISTA - 70, rotulo)  # Descontados a barra de rolagem e a margem do botão

    def test_so_a_nota_a_contagem_e_a_data_vao_para_o_banco_e_o_texto_nunca(self):
        refs = self.abrir()
        refs["selecionar"]("dns")
        self.escrever(refs, "SegredoXYZ meu texto particular: o DNS traduz nome em endereço")
        refs["conferir"]()
        refs["fechar"]()
        banco = banco_do_app()
        self.assertEqual({k for k in banco if k.startswith("explique_ti")}, {"explique_ti:dns"})
        self.assertEqual([k for k, v in banco.items() if "SegredoXYZ" in v or "particular" in v], [])
        self.assertNotIn("Primeira nota", " ".join(banco.values()))  # As frases da tela também não vão para o banco
