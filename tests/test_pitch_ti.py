"""Ensaio do pitch de 1 minuto: montagem do texto sem inventar nada, conferências (tamanho, tempo, número, cargo, muletas, frases longas), a nota com a
conta à mostra, o tempo do ensaio (contagem regressiva sem esperar o relógio), o que fica no banco do app, a função no celular e a janela escondida.
Tudo local: pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import itertools
import json
import os
import random
import re
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_pitch as celular_pitch
import modules.celular_telas as celular
import modules.pitch_ti as pitch
import modules.pitch_ti_gui as pitch_gui
import modules.ui_tema as tema

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
# Um pitch de 119 palavras: frases curtas, número na conquista, cargo na busca e nenhuma muleta de fala. Os nomes e as empresas são inventados.
CAMPOS_BONS = {
    "quem": "Ana Souza, analista de suporte com 3 anos de experiência. Atendo os usuários de uma rede com cerca de 200 computadores.",
    "sabe": "Windows 10 e 11, Active Directory, controle de chamados no GLPI e atendimento ao usuário. Também tenho noções de redes e de Linux.",
    "conquista": "Reduzi o tempo médio de resposta dos chamados de 2 horas para 40 minutos. Fiz isso organizando uma fila por prioridade e criando 15 respostas "
                 "prontas para os problemas mais comuns.",
    "busco": "uma vaga de analista de suporte em uma empresa de tecnologia, porque quero crescer em infraestrutura e redes. Gosto de equipes que documentam "
             "o que fazem e ensinam o que sabem.",
}
CURTOS = {"quem": "Ana Souza, analista de suporte", "sabe": "Windows e Linux", "conquista": "reduzi os chamados em 30%", "busco": "uma vaga de analista de suporte"}
FIXAS = ("Meu nome é", "Trabalho com", "Um resultado de que me orgulho:", "Hoje busco", pitch.PREENCHA)


def conferencia(texto, chave):
    return next(c for c in pitch.conferir(texto).conferencias if c.chave == chave)


def palavras(n):
    return " ".join(["casa"] * n)


def conquista(frase):
    return "Um resultado de que me orgulho: " + frase


def busca(frase):
    return "Hoje busco " + frase


class TestMontar(unittest.TestCase):
    def test_as_quatro_respostas_viram_o_texto_com_as_frases_fixas(self):
        self.assertEqual(pitch.montar(CURTOS), "Meu nome é Ana Souza, analista de suporte.\nTrabalho com Windows e Linux.\n"
                                              "Um resultado de que me orgulho: reduzi os chamados em 30%.\nHoje busco uma vaga de analista de suporte.")
        self.assertEqual(pitch.montar(CURTOS), pitch.montar(dict(reversed(list(CURTOS.items())))))  # A ordem das chaves não muda nada

    def test_campo_vazio_vira_preencha_e_so_nele(self):
        for vazios in itertools.product((False, True), repeat=4):
            campos = {c: "" if v else CURTOS[c] for c, v in zip(pitch.CAMPOS, vazios)}
            texto = pitch.montar(campos)
            self.assertEqual(texto.count(pitch.PREENCHA), sum(vazios), campos)
            self.assertEqual(pitch.pendencias(texto), sum(vazios))
            for linha, c, vazio in zip(texto.split("\n"), pitch.CAMPOS, vazios):
                self.assertEqual(pitch.PREENCHA in linha, vazio, (c, linha))
        self.assertEqual(pitch.montar({}), "Meu nome é [preencha].\nTrabalho com [preencha].\nUm resultado de que me orgulho: [preencha].\nHoje busco [preencha].")
        self.assertEqual(pitch.montar({"quem": "   \n\t "}), pitch.montar({}))  # Só espaço é o mesmo que vazio

    def test_o_app_nunca_inventa_tecnologia_empresa_numero_nem_experiencia(self):
        valores = {"quem": "Zeca Alfa", "sabe": "Beta Gama", "conquista": "Delta Épsilon", "busco": "Zeta Eta"}
        for vazios in itertools.product((False, True), repeat=4):
            campos = {c: "" if v else valores[c] for c, v in zip(pitch.CAMPOS, vazios)}
            sobra = pitch.montar(campos)
            for valor in campos.values():
                sobra = sobra.replace(valor, " ") if valor else sobra
            for fixa in FIXAS:
                sobra = sobra.replace(fixa, " ")
            self.assertEqual(re.sub(r"[\s.]", "", sobra), "", campos)  # Do que o app escreveu só sobram as frases fixas, o [preencha] e o ponto final
        vazio = pitch.montar({})
        self.assertFalse(re.search(r"\d", vazio))
        for inventado in ("Python", "Windows", "Linux", "SQL", "Java", "AWS", "Excel", "anos", "empresa", "analista", "R$"):
            self.assertNotIn(inventado, vazio)

    def test_quem_ja_se_apresentou_nao_ganha_o_meu_nome_e_nome_parecido_ganha(self):
        for escrito in ("Sou a Ana, analista de suporte", "Olá, meu nome é Ana", "Meu nome é Ana", "me chamo Ana", "Eu sou a Ana", "Bom dia! Sou a Ana", "oi, tudo bem? sou a Ana"):
            self.assertEqual(pitch.montar({"quem": escrito}).split("\n")[0], escrito + ".", escrito)
        for escrito in ("Ana Souza", "Souza Lima, analista", "Olavo Reis", "Oitavo Silva", "Soubemos Santos", "Olávio Reis"):  # Começar com "so", "ola" ou "oi" não é se apresentar
            self.assertEqual(pitch.montar({"quem": escrito}).split("\n")[0], f"Meu nome é {escrito}.", escrito)

    def test_trabalho_com_e_hoje_busco_nao_se_repetem(self):
        for escrito in ("Linux e Windows", "Trabalho com Linux e Windows", "eu trabalho com Linux e Windows", "Atuo com Linux e Windows"):
            self.assertEqual(pitch.montar({"sabe": escrito}).split("\n")[1], "Trabalho com Linux e Windows.", escrito)
        for escrito in ("uma vaga de analista", "Busco uma vaga de analista", "Hoje busco uma vaga de analista", "Quero uma vaga de analista", "Procuro uma vaga de analista",
                        "Estou procurando uma vaga de analista", "hoje eu estou buscando uma vaga de analista"):
            self.assertEqual(pitch.montar({"busco": escrito}).split("\n")[3], "Hoje busco uma vaga de analista.", escrito)
        self.assertEqual(pitch.montar({"sabe": "Trabalho com"}).split("\n")[1], "Trabalho com [preencha].")  # Sobrou só a abertura: é o mesmo que vazio
        self.assertEqual(pitch.montar({"busco": "Procuro"}).split("\n")[3], "Hoje busco [preencha].")
        self.assertEqual(pitch.montar({"sabe": "Trabalhos de TI"}).split("\n")[1], "Trabalho com Trabalhos de TI.")  # Só a abertura inteira sai

    def test_ponto_final_uma_vez_so_e_quebra_de_linha_vira_espaco(self):
        for escrito, esperado in (("reduzi 30%", "reduzi 30%."), ("reduzi 30%.", "reduzi 30%."), ("reduzi 30%!", "reduzi 30%!"), ("reduzi 30%?", "reduzi 30%?"),
                                  ("reduzi 30%…", "reduzi 30%…"), ("reduzi 30%;", "reduzi 30%."), ("reduzi 30%, ", "reduzi 30%."), ("reduzi\n30%\r\n em  abril", "reduzi 30% em abril.")):
            self.assertEqual(pitch.montar({"conquista": escrito}).split("\n")[2], f"Um resultado de que me orgulho: {esperado}", repr(escrito))
        self.assertEqual(len(pitch.montar({"quem": "a\nb\n\nc"}).split("\n")), 4)  # Uma linha por resposta, sempre

    def test_resposta_gigante_e_cortada_com_reticencias_e_entrada_ruim_vira_vazio(self):
        c = pitch.limpar_campos({"quem": "a" * 700, "sabe": "b" * pitch.LIMITE_CAMPO, "conquista": "c" * (pitch.LIMITE_CAMPO + 1)})
        self.assertEqual((len(c["quem"]), c["quem"][-1], c["sabe"], len(c["conquista"]), c["conquista"][-1]),
                         (pitch.LIMITE_CAMPO, "…", "b" * pitch.LIMITE_CAMPO, pitch.LIMITE_CAMPO, "…"))
        gigante = pitch.montar({c: "x" * 5000 for c in pitch.CAMPOS}).split("\n")
        for linha, abertura in zip(gigante, ("Meu nome é ", "Trabalho com ", "Um resultado de que me orgulho: ", "Hoje busco ")):
            self.assertEqual((len(linha), linha[-1]), (len(abertura) + pitch.LIMITE_CAMPO, "…"), abertura)  # O corte já termina em reticências: não ganha ponto
        vazios = dict.fromkeys(pitch.CAMPOS, "")
        for ruim in (None, "texto", [], 5, {"quem": 5, "sabe": None, "conquista": ["x"], "busco": b"x"}, {"outra": "x"}):
            self.assertEqual(pitch.limpar_campos(ruim), vazios, repr(ruim))
        self.assertEqual(pitch.limpar_campos({"quem": "  a \n b\t c  ", "extra": "x"}), {**vazios, "quem": "a b c"})
        self.assertEqual(list(pitch.limpar_campos({})), ["quem", "sabe", "conquista", "busco"])


class TestContagemETempo(unittest.TestCase):
    def test_contar_palavras(self):
        for texto, n in (("", 0), (None, 0), ("   ", 0), ("um dois", 2), ("a  b\nc\td", 4), ("—", 0), ("- x -", 1), ("e-mail Wi-Fi", 2), ("[preencha]", 1),
                         ("1 2 3", 3), ("30%", 1), ("fim.", 1), ("... ?!", 0)):
            self.assertEqual(pitch.contar_palavras(texto), n, repr(texto))

    def test_tempo_estimado_a_130_palavras_por_minuto(self):
        self.assertEqual(pitch.PALAVRAS_POR_MINUTO, 130)
        for n, s in ((0, 0), (65, 30), (110, 51), (130, 60), (150, 69), (170, 78), (260, 120)):
            self.assertEqual(pitch.tempo_estimado(n), s, n)

    def test_formatos_de_tempo(self):
        for s, esperado in ((0, "0 s"), (59, "59 s"), (60, "1 min"), (65, "1 min 5 s"), (120, "2 min"), (185, "3 min 5 s")):
            self.assertEqual(pitch.formatar_duracao(s), esperado)
        for s, esperado in ((0, "0:00"), (5, "0:05"), (65, "1:05"), (600, "10:00"), (-5, "0:00"), (59.9, "0:59"), (60.0, "1:00")):
            self.assertEqual(pitch.mmss(s), esperado)

    def test_cabe_em_1_minuto_sim_quase_ou_nao_e_diz_a_conta(self):
        for n, trecho in ((0, "Cabe em 1 minuto? Sim."), (100, "Sim."), (130, "Sim."), (140, "Quase: passa uns 5 s."), (150, "Quase: passa uns 9 s."),
                          (153, "Não: passa uns 11 s."), (170, "Não: passa uns 18 s.")):
            c = pitch.conferir(palavras(n))
            self.assertIn(trecho, c.tempo, n)
            self.assertIn("130 palavras por minuto", c.tempo)
            self.assertIn(f"{n} palavra", c.resumo)
            self.assertEqual(c.segundos, pitch.tempo_estimado(n))

    def test_faixas_de_tamanho_e_os_pontos_de_cada_uma(self):
        faixas = ((0, 0, "erro", "Curto demais"), (79, 0, "erro", "Curto demais"), (80, 15, "aviso", "Um pouco curto"), (109, 15, "aviso", "Um pouco curto"),
                  (110, 30, "ok", "No tamanho certo"), (150, 30, "ok", "No tamanho certo"), (151, 15, "aviso", "Um pouco longo"), (170, 15, "aviso", "Um pouco longo"),
                  (171, 0, "erro", "Longo demais"), (400, 0, "erro", "Longo demais"))
        for n, pontos, estado, trecho in faixas:
            c = conferencia(palavras(n), "tamanho")
            self.assertEqual((c.pontos, c.estado, c.maximo), (pontos, estado, 30), n)
            self.assertIn(trecho, c.mensagem, n)
        self.assertIn("Falta 1 palavra para chegar ao ideal", conferencia(palavras(109), "tamanho").mensagem)  # No singular
        self.assertIn("Faltam 10 palavras para chegar ao ideal", conferencia(palavras(100), "tamanho").mensagem)
        self.assertIn("Corte 1 palavra para chegar a 150", conferencia(palavras(151), "tamanho").mensagem)
        self.assertIn("Corte 21 palavras", conferencia(palavras(171), "tamanho").mensagem)
        self.assertIn("110 a 150 palavras", conferencia(palavras(20), "tamanho").mensagem)  # Diz o ideal e o que fazer


class TestConferencias(unittest.TestCase):
    def test_numero_na_conquista_em_algarismos_ou_por_extenso(self):
        for frase in ("reduzi de 2 horas para 40 minutos", "aumentei 30% a satisfação", "atendi dez usuários por dia", "cortei o tempo pela metade", "dobrei a velocidade",
                      "migrei 1.200 contas", "ganhei R$ 5 mil", "atendi duas filiais", "fiz em Três semanas", "Reduzi 12,5%"):
            c = conferencia(conquista(frase), "conquista")
            self.assertEqual((c.pontos, c.estado), (20, "ok"), frase)
        for frase in ("melhorei muito o atendimento", "deixei os usuários felizes", "um grande resultado", "uma vez só", "contei com a ajuda da equipe"):
            c = conferencia(conquista(frase), "conquista")
            self.assertEqual((c.pontos, c.estado), (0, "erro"), frase)
            self.assertIn("sem número", c.mensagem)
            self.assertIn("Use só números verdadeiros", c.mensagem)  # Nunca manda inventar

    def test_numero_so_conta_na_conquista_e_nao_na_apresentacao(self):
        texto = "Meu nome é Ana, com 3 anos de experiência e 200 usuários atendidos. " + conquista("melhorei o atendimento.") + " " + busca("uma vaga de analista.")
        self.assertEqual(conferencia(texto, "conquista").pontos, 0)
        self.assertEqual(conferencia(texto.replace("melhorei o", "melhorei em 40% o"), "conquista").pontos, 20)
        self.assertEqual(conferencia(conquista("sem número. ") + busca("vaga de 5 anos de analista"), "conquista").pontos, 0)  # O número da busca também não vale

    def test_conquista_que_falta_ou_que_foi_apagada(self):
        c = conferencia(conquista("[preencha]."), "conquista")
        self.assertEqual((c.pontos, c.mensagem), (0, "Falta escrever a conquista (resposta 3)."))
        c = conferencia("Meu nome é Ana. Fiz 40 coisas. Hoje busco uma vaga de analista.", "conquista")  # Apagou a frase de ligação: não dá para saber qual é a conquista
        self.assertEqual(c.pontos, 0)
        self.assertIn("Não achei a frase “Um resultado de que me orgulho:”", c.mensagem)
        self.assertEqual(conferencia(conquista("fiz 40 coisas") + " " + busca("uma vaga"), "conquista").pontos, 20)
        self.assertEqual(conferencia("UM RESULTADO DE QUE ME ORGULHO : fiz 40 coisas", "conquista").pontos, 20)  # Maiúsculas e espaço antes dos dois pontos

    def test_cargo_que_busca(self):
        for frase in ("uma vaga de analista de suporte", "ser Técnica de redes", "uma vaga de TÉCNICO em informática", "desenvolvedora júnior", "um estágio em TI",
                      "uma vaga de Dev pleno", "trabalhar como N1 no help desk", "ser aprendiz de infraestrutura", "uma vaga de Sysadmin", "cientista de dados"):
            c = conferencia(busca(frase), "cargo")
            self.assertEqual((c.pontos, c.estado), (15, "ok"), frase)
        for frase in ("trabalhar com tecnologia", "uma oportunidade na área de TI", "crescer na carreira", "um lugar bom para trabalhar"):
            c = conferencia(busca(frase), "cargo")
            self.assertEqual((c.pontos, c.estado), (0, "erro"), frase)
            self.assertIn("analista de suporte", c.mensagem)  # Mostra um exemplo do que escrever

    def test_cargo_so_vale_na_frase_da_busca_e_nao_na_apresentacao(self):
        texto = "Meu nome é Ana, analista de suporte. " + busca("uma oportunidade na área.")
        self.assertEqual(conferencia(texto, "cargo").pontos, 0)
        self.assertEqual(conferencia(texto.replace("uma oportunidade", "uma vaga de analista"), "cargo").pontos, 15)
        self.assertEqual(conferencia(busca("[preencha]."), "cargo").mensagem, "Falta escrever o que você busca (resposta 4).")
        c = conferencia("Meu nome é Ana, analista de suporte.", "cargo")
        self.assertEqual(c.pontos, 0)
        self.assertIn("Não achei a frase “Hoje busco”", c.mensagem)

    def test_comeca_se_apresentando(self):
        for texto in ("Meu nome é Ana.", "Olá, tudo bem? Meu nome é Ana.", "Me chamo Ana e trabalho com suporte.", "Eu sou a Ana.", "Sou a Ana.", "Bom dia! Eu sou a Ana.",
                      "MEU NOME É ANA", "Meu nome é [preencha]."):
            self.assertTrue(pitch.se_apresenta(texto), texto)
            self.assertEqual(conferencia(texto, "apresentacao").pontos, 10)
        for texto in ("Trabalho com suporte há 3 anos.", "Oi, tudo bem?", "", "Tenho 3 anos de experiência na área de suporte e redes e quero uma vaga. Sou a Ana.",
                      "Souza é meu sobrenome"):
            self.assertFalse(pitch.se_apresenta(texto), texto)
            c = conferencia(texto, "apresentacao")
            self.assertEqual((c.pontos, c.estado), (0, "erro"))
            self.assertIn("Meu nome é", c.mensagem)

    def test_muletas_de_fala_contadas(self):
        texto = "Tipo, eu trabalho com redes, né? Então, assim, basicamente é isso. Meio que gosto, sei lá, acho que dá. Praticamente tudo."
        self.assertEqual(pitch.muletas(texto), {"tipo": 1, "né": 1, "então": 1, "assim": 1, "basicamente": 1, "meio que": 1, "sei lá": 1, "acho que": 1, "praticamente": 1})
        self.assertEqual(pitch.muletas("ENTÃO tipo Entao, TIPO então"), {"então": 3, "tipo": 2})
        self.assertEqual(list(pitch.muletas("Então tipo então")), ["então", "tipo"])  # Na ordem em que aparecem
        self.assertEqual(pitch.muletas("Meio  que\nsei  la e ACHO   QUE"), {"meio que": 1, "sei lá": 1, "acho que": 1})
        self.assertEqual(pitch.muletas(""), {})

    def test_o_que_parece_muleta_e_nao_e_nao_conta(self):
        for texto in ("O tipo de empresa que busco", "Gosto do tipo do cliente", "o tipo da vaga e os tipos dos chamados", "Uso um tipográfico", "assimilar rápido", "nem sempre",
                      "sensível ao ruído", "meio ambiente", "meio período que busco", "Sei muito bem", "acho bom", "pratica diária"):
            self.assertEqual(pitch.muletas(texto), {}, texto)

    def test_pontos_das_muletas_caem_5_a_cada_uma_ate_zero(self):
        for muletas, pontos, estado in (("", 15, "ok"), ("tipo", 10, "aviso"), ("tipo, né", 5, "aviso"), ("tipo, né, então", 0, "erro"), ("tipo né então assim", 0, "erro")):
            c = conferencia(f"Meu nome é Ana, {muletas}.", "muletas")
            self.assertEqual((c.pontos, c.estado), (pontos, estado), muletas)
        c = conferencia("Então eu gosto. Então eu sei. Tipo isso.", "muletas")
        self.assertIn("3 muletas", c.mensagem)
        self.assertIn("“então” (2x)", c.mensagem)
        self.assertIn("“tipo” (1x)", c.mensagem)
        self.assertIn("pausa", c.mensagem)  # Diz o que fazer no lugar
        self.assertIn("1 muleta de fala", conferencia("Tipo isso.", "muletas").mensagem)  # No singular

    def test_frases_separadas_por_ponto_e_dois_pontos_mas_nao_no_decimal(self):
        self.assertEqual(pitch.frases("Um. Dois! Três? Quatro… Cinco\nSeis"), ["Um.", "Dois!", "Três?", "Quatro…", "Cinco", "Seis"])
        self.assertEqual(pitch.frases("Pesa 2.5 kg. Ok"), ["Pesa 2.5 kg.", "Ok"])
        self.assertEqual(pitch.frases("Um resultado: dois"), ["Um resultado:", "dois"])
        self.assertEqual((pitch.frases(""), pitch.frases(None), pitch.frases(" . ... \n — ")), ([], [], []))

    def test_frase_com_mais_de_25_palavras(self):
        def frase(n):
            return " ".join(f"p{i}" for i in range(n)) + "."
        self.assertEqual(pitch.MAX_PALAVRAS_DA_FRASE, 25)
        c = conferencia(frase(25), "frases")
        self.assertEqual((c.pontos, c.estado), (10, "ok"))
        c = conferencia(frase(26), "frases")
        self.assertEqual((c.pontos, c.estado), (5, "aviso"))
        self.assertIn("1 frase com mais de 25 palavras: “p0 p1 p2 p3 p4 p5…” (26 palavras)", c.mensagem)
        self.assertIn("Divida cada uma em duas", c.mensagem)
        c = conferencia(frase(26) + " " + frase(30), "frases")
        self.assertEqual((c.pontos, c.estado), (0, "erro"))
        self.assertIn("2 frases", c.mensagem)
        c = conferencia(" ".join(frase(26) for _ in range(5)), "frases")
        self.assertEqual(c.pontos, 0)
        self.assertEqual(c.mensagem.count("“p0 p1"), 3)  # Mostra só 3 exemplos
        self.assertIn("(e mais 2)", c.mensagem)
        self.assertEqual(conferencia(conquista(frase(25)), "frases").pontos, 10)  # A nossa frase de ligação não pesa na conta
        self.assertEqual(conferencia(frase(20) + "\n" + frase(20), "frases").pontos, 10)  # Quebra de linha também separa


class TestNota(unittest.TestCase):
    def test_o_pitch_bom_tem_nota_100_e_a_conta_bate(self):
        texto = pitch.montar(CAMPOS_BONS)
        c = pitch.conferir(texto)
        self.assertEqual((c.palavras, c.segundos, c.pendencias, c.nota), (119, 55, 0, 100))
        self.assertEqual([x.chave for x in c.conferencias], [k for k, _, _ in pitch.CONFERENCIAS])
        self.assertEqual([x.estado for x in c.conferencias], ["ok"] * 6)
        self.assertEqual(sum(m for _, _, m in pitch.CONFERENCIAS), 100)  # Os pontos máximos somam 100
        self.assertEqual(sum(x.maximo for x in c.conferencias), 100)
        self.assertEqual(c.conta, "Conta da nota: Tamanho e tempo 30/30 + Conquista com número 20/20 + Cargo que busca 15/15 + Começa se apresentando 10/10 + "
                                  "Muletas de fala 15/15 + Frases longas 10/10 = 100 de 100.")
        self.assertEqual(c.resumo, "119 palavras · " + c.tempo)

    def test_a_conta_mostra_cada_parcela_e_a_soma_bate_com_a_nota(self):
        texto = pitch.montar({**CAMPOS_BONS, "conquista": "Melhorei muito o atendimento, tipo, né. " + palavras(28) + "."})
        c = pitch.conferir(texto)
        self.assertLess(c.nota, 100)
        self.assertEqual(c.nota, sum(x.pontos for x in c.conferencias))
        self.assertIn(f"= {c.nota} de 100.", c.conta)
        for x in c.conferencias:
            self.assertIn(f"{x.titulo} {x.pontos}/{x.maximo}", c.conta)
        parcelas = [int(p) for p in re.findall(r" (\d+)/\d+", c.conta)]
        self.assertEqual(sum(parcelas), c.nota)

    def test_so_ha_nota_com_o_texto_completo(self):
        for campos, faltam in (({}, "faltam 4 trechos"), ({c: CURTOS[c] for c in ("quem", "sabe", "conquista")}, "falta 1 trecho"),
                               ({c: CURTOS[c] for c in ("quem", "busco")}, "faltam 2 trechos")):
            c = pitch.conferir(pitch.montar(campos))
            self.assertIsNone(c.nota)
            self.assertEqual(c.pendencias, int(re.search(r"\d", faltam).group()))
            self.assertTrue(c.conta.startswith(f"Sem nota ainda: {faltam} com [preencha]."), c.conta)
            self.assertIn("Tamanho e tempo (até 30)", c.conta)  # Mesmo sem nota, mostra do que a nota é feita
        for vazio in ("", "   ", None, 5, []):
            c = pitch.conferir(vazio)
            self.assertEqual((c.nota, c.palavras, c.pendencias), (None, 0, 0))
            self.assertTrue(c.conta.startswith("Sem nota ainda: o texto está vazio."))
        self.assertEqual(pitch.conferir(pitch.montar(CAMPOS_BONS).replace("[preencha]", "")).nota, 100)

    def test_texto_ruim_tem_nota_baixa_e_cada_aviso_diz_o_que_fazer(self):
        ruim = ("Tipo, eu trabalho com tecnologia, né? Então, praticamente eu gosto muito de mexer em computador e ajudar as pessoas a resolverem os problemas dela "
                "todos os dias na empresa onde eu estou. Quero um lugar bom.")
        c = pitch.conferir(ruim)
        self.assertLess(c.nota, 20)
        self.assertGreaterEqual(len([x for x in c.conferencias if x.estado != "ok"]), 4)
        for x in c.conferencias:
            if x.estado != "ok":
                self.assertTrue(re.search(r"Acrescente|Diga|Escreva|Tire|Divida|Abra com|Aperte|Corte|conte", x.mensagem), x)  # Sempre uma ordem clara
                self.assertEqual(x.mensagem, x.mensagem.strip())
            self.assertLessEqual(x.pontos, x.maximo)

    def test_estado_acompanha_os_pontos_e_a_nota_fica_de_0_a_100_em_textos_sorteados(self):
        rng = random.Random(2026)
        pecas = ["tipo", "né", "então", "assim", "analista", "suporte", "40%", "3", "dez", "Meu nome é Ana.", "Um resultado de que me orgulho:", "Hoje busco", "[preencha]",
                 "fiz", "chamados", "redes", "casa", ".", "!", "\n", "acho que", "meio que"]
        for _ in range(300):
            texto = " ".join(rng.choice(pecas) for _ in range(rng.randint(0, 200)))
            c = pitch.conferir(texto)
            for x in c.conferencias:
                self.assertTrue(0 <= x.pontos <= x.maximo, (x, texto[:60]))
                self.assertEqual(x.estado, "ok" if x.pontos == x.maximo else "erro" if x.pontos == 0 else "aviso")
            self.assertTrue(c.nota is None or 0 <= c.nota <= 100)
            self.assertEqual(c.nota is None, bool(c.pendencias) or not c.palavras)


class TestEnsaio(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_o_relogio_em_cada_instante_da_contagem_regressiva(self):
        for decorrido, esperado in ((0, ("1:00", "ok", False)), (0.4, ("1:00", "ok", False)), (1, ("0:59", "ok", False)), (49.5, ("0:11", "ok", False)),
                                    (50, ("0:10", "aviso", False)), (59.9, ("0:01", "aviso", False)), (60, ("0:00", "erro", False)), (60.5, ("0:00", "erro", False)),
                                    (61, ("-0:01", "erro", False)), (100, ("-0:40", "erro", False)), (179.9, ("-1:59", "erro", False)), (180, ("-2:00", "erro", True)),
                                    (5000, ("-82:20", "erro", True)), (-5, ("1:00", "ok", False))):
            self.assertEqual(pitch.painel_do_ensaio(decorrido), esperado, decorrido)
        self.assertEqual(pitch.painel_do_ensaio(30, limite=90), ("1:00", "ok", False))  # O limite é um parâmetro

    def test_o_painel_e_funcao_pura_e_nao_espera_nem_toca_no_banco(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), mock.patch("time.sleep", side_effect=AssertionError("esperou")):
            self.assertEqual([pitch.painel_do_ensaio(2.5) for _ in range(3)], [("0:58", "ok", False)] * 3)
            pitch.avaliar_ensaio(58)
            pitch.mmss(12)

    def test_avaliar_o_tempo_que_o_ensaio_levou(self):
        for s, estado, trecho in ((0, "aviso", "rápido demais"), (9, "aviso", "rápido demais"), (10, "aviso", "ficou curto, sobraram 50 s"), (49, "aviso", "sobraram 11 s"),
                                  (50, "ok", "coube em 1 minuto"), (60, "ok", "Você levou 1:00"), (61, "aviso", "passou 1 s de 1 minuto"), (70, "aviso", "passou 10 s"),
                                  (71, "erro", "passou 11 s"), (179, "erro", "passou 119 s"), (180, "erro", "parou sozinho"), (900, "erro", "Este tempo não foi guardado")):
            e, mensagem = pitch.avaliar_ensaio(s)
            self.assertEqual(e, estado, s)
            self.assertIn(trecho, mensagem, s)
        self.assertIn("Corte uma ou duas frases", pitch.avaliar_ensaio(90)[1])  # Diz o que fazer quando passa

    def test_guarda_so_os_ultimos_10_tempos_e_o_melhor_e_o_mais_perto_de_1_minuto(self):
        tempos = [58, 61, 40, 59, 66, 30, 62, 57, 60, 55, 50, 52]
        novos = [pitch.registrar_ensaio(s)[2] for s in tempos]
        self.assertEqual(novos, [True, True, False, True, False, False, False, False, True, False, False, False])  # 61 e 59 estão a 1 s: o 59 ganha (no empate, o que não passa)
        ultimos, melhor = pitch.ensaios()
        self.assertEqual((ultimos, melhor), (tempos[-10:], 60))
        self.assertEqual(json.loads(cand_db.meta_obter(pitch.CHAVE_ENSAIOS)), {"ultimos": tempos[-10:], "melhor": 60})
        self.assertEqual(pitch.registrar_ensaio(60)[2], False)  # Igual ao melhor não é recorde

    def test_empate_de_distancia_fica_com_o_que_nao_passa_de_1_minuto(self):
        pitch.registrar_ensaio(65)
        self.assertEqual(pitch.registrar_ensaio(55), ([65, 55], 55, True))
        self.assertEqual(pitch.registrar_ensaio(65)[1:], (55, False))
        self.assertEqual(pitch.registrar_ensaio(57)[1:], (57, True))

    def test_o_melhor_continua_guardado_quando_sai_da_lista_dos_10(self):
        pitch.registrar_ensaio(60)
        for _ in range(11):
            pitch.registrar_ensaio(75)
        ultimos, melhor = pitch.ensaios()
        self.assertEqual((ultimos, melhor), ([75] * 10, 60))

    def test_tempo_fora_do_limite_ou_de_outro_tipo_e_recusado_sem_gravar(self):
        for ruim in (9, 180, 181, -3, 0, True, False, "60", 60.0, None, [60], 10 ** 9):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                pitch.registrar_ensaio(ruim)
        self.assertIsNone(cand_db.meta_obter(pitch.CHAVE_ENSAIOS))
        self.assertEqual(pitch.registrar_ensaio(pitch.MINIMO_ENSAIO)[0], [10])  # Os dois extremos valem
        self.assertEqual(pitch.registrar_ensaio(pitch.TETO_ENSAIO - 1)[0], [10, 179])

    def test_banco_com_valor_estranho_nao_quebra_e_o_proximo_ensaio_conserta(self):
        casos = {"abc": ([], None), "[]": ([], None), "5": ([], None), '"texto"': ([], None), "null": ([], None), '{"ultimos": "x"}': ([], None),
                 '{"ultimos": [true, "5", 3, 200, 58, 9, 10, 179, 180, null, 55.5]}': ([58, 10, 179], 58), '{"ultimos": [58], "melhor": 500}': ([58], 58),
                 '{"ultimos": [58], "melhor": "x"}': ([58], 58), '{"melhor": 58}': ([], 58), '{"ultimos": ' + str(list(range(20, 45))) + ', "melhor": 59}': (list(range(35, 45)), 59)}
        for lixo, esperado in casos.items():
            cand_db.meta_salvar(pitch.CHAVE_ENSAIOS, lixo)
            self.assertEqual(pitch.ensaios(), esperado, lixo)
            self.assertIn(pitch.registrar_ensaio(61)[0][-1], (61,))
            cand_db.meta_salvar(pitch.CHAVE_ENSAIOS, lixo)

    def test_encerrar_o_ensaio_diz_como_foi_e_guarda_so_o_que_vale(self):
        e = pitch.encerrar_ensaio(57.9)
        self.assertEqual((e.segundos, e.estado, e.guardado), (57, "ok", True))  # 57,9 é o 0:57 que o relógio mostrou
        self.assertTrue(e.mensagem.endswith("É o seu melhor ensaio até agora!"))
        e = pitch.encerrar_ensaio(70.2)
        self.assertEqual((e.segundos, e.estado, e.guardado), (70, "aviso", True))
        self.assertTrue(e.mensagem.endswith("O seu melhor continua sendo 0:57."))
        self.assertEqual(pitch.ensaios(), ([57, 70], 57))
        for decorrido, guardar in ((4, True), (9.99, True), (180, True), (400, True), (58, False)):
            self.assertFalse(pitch.encerrar_ensaio(decorrido, guardar).guardado, (decorrido, guardar))
        self.assertEqual(pitch.ensaios(), ([57, 70], 57))  # Nenhum deles entrou na lista

    def test_linha_dos_ultimos_ensaios_com_o_mais_recente_primeiro(self):
        self.assertTrue(pitch.texto_dos_ensaios().startswith("Ainda sem ensaios"))
        for s in (58, 66, 61):
            pitch.registrar_ensaio(s)
        self.assertEqual(pitch.texto_dos_ensaios(), "Últimos ensaios (o mais recente primeiro): 1:01 · 1:06 · 0:58. Melhor: 1:01 (o mais perto de 1 minuto).")  # 1 s de distância ganha de 2 s


class TestBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_as_quatro_respostas_voltam_como_foram_guardadas(self):
        self.assertEqual(pitch.campos_guardados(), dict.fromkeys(pitch.CAMPOS, ""))
        guardado = pitch.guardar_campos({**CAMPOS_BONS, "quem": "Ana  Souza\n análise"})
        self.assertEqual(guardado["quem"], "Ana Souza análise")
        self.assertEqual(pitch.campos_guardados(), guardado)
        bruto = cand_db.meta_obter(pitch.CHAVE_CAMPOS)
        self.assertEqual(json.loads(bruto), guardado)
        self.assertIn("análise", bruto)  # Sem \u: o acento fica legível
        self.assertEqual(pitch.guardar_campos({"quem": "só um"}), {"quem": "só um", "sabe": "", "conquista": "", "busco": ""})

    def test_banco_estragado_devolve_so_o_que_da_para_ler(self):
        vazios = dict.fromkeys(pitch.CAMPOS, "")
        for lixo, esperado in (("", vazios), ("abc", vazios), ("[]", vazios), ("5", vazios), ("null", vazios), ('{"quem": 5}', vazios), ('{"quem": "x", "sabe": null}', {**vazios, "quem": "x"}),
                               ('{"quem": "a", "sabe": "b", "outra": "c"}', {**vazios, "quem": "a", "sabe": "b"}), ('{"quem": "' + "z" * 5000 + '"}', None)):
            cand_db.meta_salvar(pitch.CHAVE_CAMPOS, lixo)
            c = pitch.campos_guardados()
            if esperado is None:
                self.assertEqual(len(c["quem"]), pitch.LIMITE_CAMPO)
            else:
                self.assertEqual(c, esperado, lixo)

    def test_montar_conferir_e_o_relogio_nao_tocam_no_banco(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")):
            texto = pitch.montar(CAMPOS_BONS)
            pitch.conferir(texto)
            pitch.painel_do_ensaio(12)
            pitch.avaliar_ensaio(58)
            pitch.encerrar_ensaio(58, guardar=False)

    def test_no_banco_so_ficam_as_respostas_e_os_tempos(self):
        pitch.guardar_campos({"quem": "SegredoXYZ", "sabe": "x", "conquista": "y", "busco": "z"})
        pitch.registrar_ensaio(58)
        pitch.montar(CAMPOS_BONS)
        pitch.conferir(pitch.montar(CAMPOS_BONS))
        with cand_db._conexao() as con:
            linhas = {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta")}
        self.assertEqual({c for c in linhas if c.startswith("pitch_ti")}, {"pitch_ti:campos", "pitch_ti:ensaios"})
        self.assertEqual([c for c, v in linhas.items() if "SegredoXYZ" in v], ["pitch_ti:campos"])  # O que você escreve só está onde deveria
        self.assertNotIn("Ana Souza", " ".join(linhas.values()))  # O texto montado e os exemplos nunca vão para o banco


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

    def tela(self, acao, campos, dados=None):
        tela = celular_pitch.agir(acao, dados or {}, campos)
        validada = celular.validar(tela)
        self.assertEqual(validada["blocos"], tela["blocos"])  # A página não corta nem muda nada do que a função mandou
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        return tela

    def test_o_adaptador_tem_o_que_o_motor_pede(self):
        self.assertEqual(celular_pitch.ID, "pitch")
        self.assertTrue(re.fullmatch(r"[a-z0-9_]{1,30}", celular_pitch.ID))
        self.assertEqual(celular_pitch.TITULO, pitch_gui.TITULO)
        self.assertTrue(re.match(r"\W+ \w", celular_pitch.TITULO))  # Começa com um emoji
        self.assertTrue(25 <= len(celular_pitch.RESUMO) <= 300)
        inspect.signature(celular_pitch.abrir).bind()
        inspect.signature(celular_pitch.agir).bind("montar", {}, {})

    def test_abrir_mostra_os_quatro_campos_com_o_que_esta_guardado_e_os_dois_botoes(self):
        tela = celular.validar(celular_pitch.abrir())
        campos = self.blocos(tela, "campo")
        self.assertEqual([c["nome"] for c in campos], list(pitch.CAMPOS))
        self.assertEqual({c["valor"] for c in campos}, {""})
        self.assertTrue(all(c["linhas"] >= 2 and len(c["rotulo"]) <= celular.MAX_ROTULO for c in campos))
        self.assertEqual(self.botoes(tela), [("📝 Montar e conferir", "montar"), ("💾 Salvar", "salvar")])
        for p in pitch.PERGUNTAS:
            self.assertIn(p.titulo, [b["texto"] for b in self.blocos(tela, "secao")])
            self.assertIn(p.exemplo, self.textos(tela))
        self.assertNotIn("copiar", [b["t"] for b in tela["blocos"]])  # Nada de resultado antes de montar
        pitch.guardar_campos(CAMPOS_BONS)
        campos = self.blocos(celular.validar(celular_pitch.abrir()), "campo")
        self.assertEqual({c["nome"]: c["valor"] for c in campos}, pitch.limpar_campos(CAMPOS_BONS))

    def test_montar_e_conferir_mostra_o_texto_o_tempo_a_nota_os_avisos_e_o_copiar(self):
        tela = self.tela("montar", CAMPOS_BONS)
        texto = pitch.montar(CAMPOS_BONS)
        self.assertTrue(tela["manter"])  # O resultado aparece embaixo do que você mexeu
        self.assertIn(texto, [b["texto"] for b in self.blocos(tela, "texto")])
        self.assertEqual([(b["rotulo"], b["texto"], b.get("campo")) for b in self.blocos(tela, "copiar")], [("📋 Copiar o pitch", texto, None)])
        conferido = pitch.conferir(texto)
        self.assertIn(conferido.resumo, self.textos(tela))
        self.assertIn("119 palavras", self.textos(tela))
        self.assertIn("Cabe em 1 minuto? Sim.", self.textos(tela))
        self.assertIn("Nota: 100 de 100", [b["texto"] for b in self.blocos(tela, "secao")])
        avisos = self.blocos(tela, "aviso")
        self.assertEqual([(a["texto"], a["ok"]) for a in avisos], [(f"✔ {x.titulo}: {x.mensagem}", True) for x in conferido.conferencias])
        self.assertIn(conferido.conta, self.textos(tela))
        self.assertEqual({c["nome"]: c["valor"] for c in self.blocos(tela, "campo")}, pitch.limpar_campos(CAMPOS_BONS))  # O que você escreveu volta nos campos
        self.assertEqual(self.botoes(tela)[:2], [("📝 Montar e conferir", "montar"), ("💾 Salvar", "salvar")])  # Dá para ajustar e montar de novo

    def test_montar_com_o_que_falta_mostra_os_avisos_em_vermelho_e_sem_nota(self):
        tela = self.tela("montar", {"quem": "Ana", "sabe": "Linux"})
        self.assertIn("Nota: ainda não dá para calcular", [b["texto"] for b in self.blocos(tela, "secao")])
        self.assertIn("faltam 2 trechos com [preencha]", self.textos(tela))
        avisos = {a["texto"][2:].split(":")[0]: a for a in self.blocos(tela, "aviso")}
        self.assertFalse(avisos["Conquista com número"]["ok"])
        self.assertFalse(avisos["Cargo que busca"]["ok"])
        self.assertIn("Falta escrever a conquista", avisos["Conquista com número"]["texto"])
        self.assertTrue(avisos["Começa se apresentando"]["ok"])

    def test_montar_nao_guarda_nada_e_salvar_guarda_as_respostas(self):
        self.tela("montar", CAMPOS_BONS)
        self.assertEqual(pitch.campos_guardados(), dict.fromkeys(pitch.CAMPOS, ""))
        tela = self.tela("salvar", CAMPOS_BONS)
        self.assertEqual(pitch.campos_guardados(), pitch.limpar_campos(CAMPOS_BONS))
        self.assertTrue(tela["manter"])
        pos = {b["t"]: i for i, b in reversed(list(enumerate(tela["blocos"])))}
        self.assertGreater(pos["aviso"], pos["opcoes"])  # O aviso fica logo abaixo dos botões, onde a pessoa tocou
        self.assertIn("ficaram guardadas no PC", tela["blocos"][pos["aviso"]]["texto"])
        self.assertTrue(tela["blocos"][pos["aviso"]]["ok"])
        self.assertEqual({c["nome"]: c["valor"] for c in self.blocos(celular.validar(celular_pitch.abrir()), "campo")}, pitch.limpar_campos(CAMPOS_BONS))
        self.tela("salvar", {})  # Apagar tudo e salvar também vale: o dado é seu
        self.assertEqual(pitch.campos_guardados(), dict.fromkeys(pitch.CAMPOS, ""))

    def test_acao_desconhecida_volta_ao_comeco_com_o_que_esta_guardado(self):
        pitch.guardar_campos(CAMPOS_BONS)
        for acao in ("abrir", "nao_existe", "", "MONTAR"):
            tela = self.tela(acao, {"quem": "outro texto"})
            self.assertEqual({c["nome"]: c["valor"] for c in self.blocos(tela, "campo")}, pitch.limpar_campos(CAMPOS_BONS), acao)
            self.assertFalse(tela.get("manter"))  # A tela do começo não pede para manter a altura da página

    def test_dados_hostis_nao_quebram_nem_passam_dos_limites_da_tela(self):
        hostis = [{"quem": "x" * 10000, "sabe": ["lista"], "conquista": None, "busco": 5, "extra": "y", "Nome Ruim": "z"}, {c: "<script>alert(1)</script>" * 50 for c in pitch.CAMPOS},
                  None, "texto", [], {c: "\n" * 200 + "a" for c in pitch.CAMPOS}, {c: "ç" * 6000 for c in pitch.CAMPOS}]
        for campos in hostis:
            for acao in ("montar", "salvar", "abrir"):
                tela = self.tela(acao, campos)
                for b in tela["blocos"]:
                    if b["t"] in ("texto", "secao", "aviso", "copiar"):
                        self.assertLess(len(b["texto"]), celular.MAX_TEXTO)
        self.assertEqual(len(celular.validar(celular_pitch.agir("montar", {}, hostis[0]))["blocos"]), len(celular_pitch.agir("montar", {}, hostis[0])["blocos"]))

    def test_pelo_motor_do_celular_depois_de_entrar_na_lista(self):
        """A lista ADAPTADORES é acrescentada na junção: aqui o motor ganha o adaptador só durante o teste, como vai ficar."""
        with mock.patch.object(celular, "ADAPTADORES", celular.ADAPTADORES + ("celular_pitch",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertIn("pitch", [f.ID for f in celular.funcoes()])
            indice = celular.agir("")
            self.assertIn(celular_pitch.TITULO, [i["rotulo"] for b in indice["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
            tela = celular.agir("pitch")
            self.assertEqual([c["nome"] for c in self.blocos(tela, "campo")], list(pitch.CAMPOS))
            tela = celular.agir("pitch", "montar", {}, {**CAMPOS_BONS, "Nome Ruim": "x"})
            self.assertIn("Nota: 100 de 100", [b["texto"] for b in self.blocos(tela, "secao")])
            tela = celular.agir("pitch", "salvar", {}, dict(CAMPOS_BONS))
            self.assertEqual(pitch.campos_guardados(), pitch.limpar_campos(CAMPOS_BONS))
            self.assertEqual([c["valor"] for c in self.blocos(celular.agir("pitch", "abrir"), "campo")], list(pitch.limpar_campos(CAMPOS_BONS).values()))
            with self.assertRaises(ValueError):
                celular.agir("pitch", "Ação Ruim", {}, {})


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
        logica, doc_logica = self.imports("pitch_ti")
        celular_, doc_celular = self.imports("celular_pitch")
        tela, doc_tela = self.imports("pitch_ti_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | tela | celular_) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas"})  # Só o banco do app
        self.assertEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.pitch_ti"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(pitch_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(pitch_gui.abrir).bind(None, None)

    def test_o_emoji_do_titulo_nao_repete_o_de_outra_funcao_da_aba_novas_funcoes(self):
        import modules.novas_funcoes_gui as nf
        emoji = pitch_gui.TITULO.split()[0]
        outros = [titulo for _, _, funcoes in nf.GRUPOS for titulo, *_ in funcoes
                  if titulo.split()[0] == emoji and nf._chave(titulo) != nf._chave(pitch_gui.TITULO)]
        self.assertEqual(outros, [])


class RelogioFalso:
    """Um relógio que só anda quando o teste manda: nenhum teste espera um segundo de verdade."""
    def __init__(self):
        self.agora = 5000.0

    def __call__(self):
        return self.agora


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

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura (vale para a do relógio também)
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        patch = mock.patch.object(ctk, "CTkToplevel", Escondida)
        self.addCleanup(patch.stop)
        patch.start()
        self.relogio = RelogioFalso()
        relogio = mock.patch.object(pitch_gui, "RELOGIO", self.relogio)
        self.addCleanup(relogio.stop)
        relogio.start()

    def abrir(self):
        refs = pitch_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def escrever(self, refs, campos):
        for chave, caixa in refs["caixas"].items():
            caixa.delete("1.0", "end")
            caixa.insert("1.0", campos.get(chave, ""))

    def texto(self, caixa):
        return caixa.get("1.0", "end-1c")

    def pronta(self):
        """A janela com as respostas boas escritas e o pitch montado."""
        refs = self.abrir()
        self.escrever(refs, CAMPOS_BONS)
        refs["botao_montar"].invoke()
        return refs

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def agendados(self, janela):
        return janela.tk.splitlist(janela.tk.call("after", "info"))

    def andar(self, ens, segundos):
        """O relógio falso anda até `segundos` depois do começo do ensaio e a janela dá o tique."""
        self.relogio.agora = self.inicio + segundos
        ens["tique"]()

    def comecar(self, refs):
        ens = refs["ensaiar"]()
        self.inicio = self.relogio.agora
        ens["iniciar"]()
        return ens

    # --- A janela principal ---
    def test_abre_escondida_com_o_titulo_as_quatro_caixas_e_os_tres_botoes(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🎙 Ensaio do pitch de 1 minuto")
        self.assertEqual(list(refs["caixas"]), list(pitch.CAMPOS))
        self.assertEqual({self.texto(c) for c in refs["caixas"].values()}, {""})
        self.assertEqual([refs[b].cget("text") for b in ("botao_montar", "botao_copiar", "botao_ensaiar")], ["📝 Montar", "📋 Copiar", "🎙 Ensaiar"])
        self.assertEqual(self.texto(refs["texto"]), "")
        self.assertEqual(refs["status"].cget("text"), "Escreva as 4 respostas e aperte Montar.")
        self.assertTrue(refs["linha_ensaios"].cget("text").startswith("Ainda sem ensaios"))
        self.assertEqual(list(refs["linhas"]), [k for k, _, _ in pitch.CONFERENCIAS])
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertTrue(refs["texto"]._textbox.bind("<KeyRelease>"))  # Mexeu no texto, as conferências se refazem
        self.assertIsNone(refs["ensaio"])

    def test_abre_com_as_respostas_guardadas_o_texto_montado_e_os_ensaios(self):
        pitch.guardar_campos(CAMPOS_BONS)
        pitch.registrar_ensaio(58)
        refs = self.abrir()
        for chave, valor in pitch.limpar_campos(CAMPOS_BONS).items():
            self.assertEqual(self.texto(refs["caixas"][chave]), valor)
        self.assertEqual(self.texto(refs["texto"]), pitch.montar(CAMPOS_BONS))
        self.assertEqual(refs["nota"].cget("text"), "Nota: 100 de 100")
        self.assertEqual(refs["status"].cget("text"), "Estas são as respostas da última vez. Mude o que quiser e aperte Montar.")
        self.assertIn("0:58", refs["linha_ensaios"].cget("text"))

    def test_montar_enche_a_caixa_confere_mostra_a_nota_e_guarda_as_respostas(self):
        refs = self.abrir()
        self.escrever(refs, CAMPOS_BONS)
        self.assertIsNone(cand_db.meta_obter(pitch.CHAVE_CAMPOS))  # Digitar sozinho não guarda: guarda ao montar e ao fechar
        refs["botao_montar"].invoke()
        texto = pitch.montar(CAMPOS_BONS)
        self.assertEqual(self.texto(refs["texto"]), texto)
        self.assertEqual(refs["status"].cget("text"), "✔ Pitch montado. Leia em voz alta e veja as conferências ao lado.")
        self.assertEqual(refs["nota"].cget("text"), "Nota: 100 de 100")
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(refs["resumo"].cget("text"), pitch.conferir(texto).resumo)
        self.assertTrue(refs["conta"].cget("text").startswith("Conta da nota: Tamanho e tempo 30/30 + "))
        for chave, rotulo in refs["linhas"].items():
            self.assertTrue(rotulo.cget("text").startswith("✔ "), (chave, rotulo.cget("text")))
            self.assertEqual(rotulo.cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(pitch.campos_guardados(), pitch.limpar_campos(CAMPOS_BONS))

    def test_montar_com_resposta_faltando_avisa_do_preencha_e_nao_da_nota(self):
        refs = self.abrir()
        self.escrever(refs, {"quem": "Ana Souza"})
        refs["botao_montar"].invoke()
        self.assertEqual(self.texto(refs["texto"]).count("[preencha]"), 3)
        self.assertEqual(refs["status"].cget("text"), "Montei, mas ficou [preencha] onde falta resposta. Escreva o que falta e aperte Montar de novo.")
        self.assertEqual(refs["status"].cget("text_color"), tema.cor_par("aviso"))
        self.assertEqual(refs["nota"].cget("text"), "Nota: ainda não dá para calcular")
        self.assertTrue(refs["conta"].cget("text").startswith("Sem nota ainda: faltam 3 trechos com [preencha]."))
        self.assertTrue(refs["linhas"]["conquista"].cget("text").startswith("✘ Conquista com número: Falta escrever a conquista"))
        self.assertEqual(refs["linhas"]["conquista"].cget("text_color"), tema.cor_par("erro"))

    def test_cada_conferencia_aparece_com_icone_cor_e_o_que_fazer(self):
        refs = self.abrir()
        self.escrever(refs, {"quem": "Ana", "sabe": "redes", "conquista": "melhorei muito, tipo, né", "busco": "crescer na área"})
        refs["montar"]()
        icones = {k: r.cget("text")[0] for k, r in refs["linhas"].items()}
        self.assertEqual(icones, {"tamanho": "✘", "conquista": "✘", "cargo": "✘", "apresentacao": "✔", "muletas": "⚠", "frases": "✔"})
        self.assertEqual(refs["linhas"]["muletas"].cget("text_color"), tema.cor_par("aviso"))
        self.assertIn("Achei 2 muletas de fala", refs["linhas"]["muletas"].cget("text"))
        self.assertIn("sem número", refs["linhas"]["conquista"].cget("text"))
        self.assertRegex(refs["nota"].cget("text"), r"^Nota: \d+ de 100$")  # Sem [preencha] na caixa, a nota é calculada

    def test_a_nota_muda_de_cor_conforme_o_valor(self):
        refs = self.pronta()
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("sucesso"))
        refs["texto"].insert("end", " Tipo, né? Então, assim.")  # Quatro muletas: perde os 15 pontos de uma vez
        refs["conferir_texto"]()
        self.assertEqual(refs["nota"].cget("text"), "Nota: 85 de 100")
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("sucesso"))
        refs["texto"].delete("1.0", "end")
        refs["texto"].insert("1.0", "Meu nome é Ana. " + palavras(60))
        refs["conferir_texto"]()
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("erro"))

    def test_mexer_no_texto_a_mao_refaz_as_conferencias_e_caixa_vazia_limpa_tudo(self):
        refs = self.pronta()
        refs["texto"].insert("end", " Tipo, né?")
        c = refs["conferir_texto"]()
        self.assertEqual(c.nota, 90)
        self.assertEqual(refs["nota"].cget("text"), "Nota: 90 de 100")
        self.assertTrue(refs["linhas"]["muletas"].cget("text").startswith("⚠ Muletas de fala: Achei 2 muletas"))
        refs["texto"].delete("1.0", "end")
        self.assertIsNone(refs["conferir_texto"]())
        for rotulo in (refs["resumo"], refs["nota"], refs["conta"], *refs["linhas"].values()):
            self.assertEqual(rotulo.cget("text"), "")

    def test_copiar_leva_o_texto_da_caixa_sem_tocar_na_area_de_transferencia_de_verdade(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        self.assertFalse(refs["botao_copiar"].invoke() or False)
        anexar.assert_not_called()
        self.assertEqual(refs["status"].cget("text"), "Monte o pitch primeiro (botão Montar).")
        self.escrever(refs, CAMPOS_BONS)
        refs["botao_montar"].invoke()
        refs["texto"].insert("end", " E mais uma frase minha.")  # O que sai é o que está na caixa, inclusive o que você mudou
        refs["botao_copiar"].invoke()
        limpar.assert_called_once_with()
        anexar.assert_called_once_with(pitch.montar(CAMPOS_BONS) + " E mais uma frase minha.")
        self.assertEqual(refs["status"].cget("text"), "✔ Copiado. Cole onde precisar.")

    def test_fechar_e_esc_guardam_as_respostas_e_fecham(self):
        refs = self.abrir()
        self.escrever(refs, CAMPOS_BONS)  # Escreveu e fechou sem apertar Montar
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))  # O Esc chama a mesma função do botão
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        self.assertEqual(pitch.campos_guardados(), pitch.limpar_campos(CAMPOS_BONS))
        refs = self.abrir()
        self.assertEqual(self.texto(refs["caixas"]["quem"]), pitch.limpar_campos(CAMPOS_BONS)["quem"])  # Reabrir traz as respostas de volta
        self.escrever(refs, {"quem": "Outro"})
        refs["fechar"]()  # É o que o Esc chama
        self.assertFalse(refs["dialogo"].winfo_exists())
        self.assertEqual(pitch.campos_guardados()["quem"], "Outro")

    # --- O ensaio ---
    def test_ensaiar_sem_texto_avisa_e_nao_abre_o_relogio(self):
        refs = self.abrir()
        self.assertIsNone(refs["ensaiar"]())
        self.assertEqual(refs["status"].cget("text"), "Monte o pitch primeiro: o ensaio usa o texto da caixa.")
        self.assertIsNone(refs["ensaio"])

    def test_ensaiar_abre_a_janela_do_relogio_com_o_texto_e_uma_so(self):
        refs = self.pronta()
        refs["botao_ensaiar"].invoke()
        ens = refs["ensaio"]
        self.assertEqual(ens["janela"].state(), "withdrawn")
        self.assertEqual(ens["janela"].title(), "🎙 Ensaiando o pitch")
        self.assertEqual(self.texto(ens["leitura"]), pitch.montar(CAMPOS_BONS))
        self.assertEqual((ens["contagem"].cget("text"), ens["botao"].cget("text")), ("1:00", "▶ Começar"))
        self.assertIn("Aperte Começar", ens["resultado"].cget("text"))
        self.assertIs(refs["ensaiar"](), ens)  # Apertar de novo traz a mesma janela, não abre outra
        ens["fechar"]()
        self.assertFalse(ens["janela"].winfo_exists())
        self.assertIsNot(refs["ensaiar"](), ens)  # Fechada, a próxima vez abre uma nova

    def test_o_texto_do_ensaio_e_o_da_caixa_inclusive_o_que_foi_mudado_a_mao(self):
        refs = self.pronta()
        refs["texto"].insert("end", " Frase extra.")
        self.assertTrue(self.texto(refs["ensaiar"]()["leitura"]).endswith("Frase extra."))

    def test_o_relogio_conta_para_tras_e_muda_de_cor_sem_esperar_nada(self):
        refs = self.pronta()
        ens = self.comecar(refs)
        self.assertEqual(ens["botao"].cget("text"), "⏹ Parar")
        self.assertIn(ens["estado"]["tarefa"], self.agendados(ens["janela"]))  # Um tique de 1 segundo está marcado
        for segundos, relogio, cor in ((0.4, "1:00", "texto"), (12.3, "0:48", "texto"), (49.5, "0:11", "texto"), (50, "0:10", "aviso"), (59.2, "0:01", "aviso"),
                                       (60, "0:00", "erro"), (61.5, "-0:01", "erro"), (100, "-0:40", "erro")):
            self.andar(ens, segundos)
            self.assertEqual(ens["contagem"].cget("text"), relogio, segundos)
            self.assertEqual(ens["contagem"].cget("text_color"), tema.cor_par(cor), segundos)
            self.assertIn(ens["estado"]["tarefa"], self.agendados(ens["janela"]))  # Cada tique marca o seguinte
        self.assertIsNotNone(ens["estado"]["inicio"])

    def test_parar_mostra_quanto_levou_guarda_o_tempo_e_atualiza_a_linha_dos_ensaios(self):
        refs = self.pronta()
        ens = self.comecar(refs)
        self.relogio.agora = self.inicio + 57.9
        e = ens["parar"]()
        self.assertEqual((e.segundos, e.estado, e.guardado), (57, "ok", True))
        self.assertEqual(ens["resultado"].cget("text"), "✔ Você levou 0:57: coube em 1 minuto. É o seu melhor ensaio até agora!")
        self.assertEqual(ens["resultado"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(ens["botao"].cget("text"), "↻ Ensaiar de novo")
        self.assertIsNone(ens["estado"]["inicio"])
        self.assertIsNone(ens["estado"]["tarefa"])  # O tique pendente foi cancelado
        self.assertEqual(pitch.ensaios(), ([57], 57))
        self.assertIn("0:57", refs["linha_ensaios"].cget("text"))  # A janela principal já mostra o tempo novo
        self.assertIsNone(ens["parar"]())  # Parar de novo não faz nada
        ens["botao"].invoke()  # Ensaiar de novo
        self.inicio = self.relogio.agora
        self.assertEqual((ens["botao"].cget("text"), ens["contagem"].cget("text")), ("⏹ Parar", "1:00"))
        self.relogio.agora += 65
        ens["botao"].invoke()  # O mesmo botão para
        self.assertEqual(pitch.ensaios(), ([57, 65], 57))
        self.assertEqual(ens["resultado"].cget("text_color"), tema.cor_par("aviso"))
        self.assertTrue(ens["resultado"].cget("text").startswith("⚠ Você levou 1:05: passou 5 s de 1 minuto."))
        self.assertTrue(refs["linha_ensaios"].cget("text").startswith("Últimos ensaios (o mais recente primeiro): 1:05 · 0:57."))

    def test_ensaio_rapido_demais_nao_vale(self):
        refs = self.pronta()
        ens = self.comecar(refs)
        self.relogio.agora = self.inicio + 3
        e = ens["parar"]()
        self.assertEqual((e.guardado, pitch.ensaios()), (False, ([], None)))
        self.assertIn("rápido demais", ens["resultado"].cget("text"))

    def test_sem_apertar_parar_o_ensaio_acaba_sozinho_aos_3_minutos_e_nao_guarda(self):
        refs = self.pronta()
        ens = self.comecar(refs)
        self.andar(ens, 179)
        self.assertIsNotNone(ens["estado"]["inicio"])
        self.assertEqual(ens["contagem"].cget("text"), "-1:59")
        self.andar(ens, 181)
        self.assertIsNone(ens["estado"]["inicio"])
        self.assertIsNone(ens["estado"]["tarefa"])  # Não marca outro tique
        self.assertIn("parou sozinho", ens["resultado"].cget("text"))
        self.assertEqual(ens["resultado"].cget("text_color"), tema.cor_par("erro"))
        self.assertEqual(ens["botao"].cget("text"), "↻ Ensaiar de novo")
        self.assertEqual(pitch.ensaios(), ([], None))
        ens["tique"]()  # Um tique que chega atrasado não faz mais nada
        self.assertIsNone(ens["estado"]["tarefa"])

    def test_fechar_a_janela_do_relogio_cancela_o_tique_e_nao_guarda(self):
        refs = self.pronta()
        ens = self.comecar(refs)
        tarefa = ens["estado"]["tarefa"]
        self.assertIn(tarefa, self.agendados(ens["janela"]))
        ens["fechar"]()
        self.assertNotIn(tarefa, self.agendados(self.root))
        self.assertEqual(pitch.ensaios(), ([], None))

    def test_fechar_a_janela_principal_leva_a_do_relogio_junto_sem_deixar_tique(self):
        refs = self.pronta()
        ens = self.comecar(refs)
        tarefa = ens["estado"]["tarefa"]
        refs["fechar"]()
        self.assertFalse(ens["janela"].winfo_exists())
        self.assertNotIn(tarefa, self.agendados(self.root))

    def test_o_relogio_usa_o_tempo_do_sistema_e_nao_a_conta_dos_tiques(self):
        """Um tique atrasado (o Windows ocupado com um jogo) não desanda a contagem: o que vale é o relógio."""
        refs = self.pronta()
        ens = self.comecar(refs)
        self.andar(ens, 20)  # Um único tique, 20 segundos depois
        self.assertEqual(ens["contagem"].cget("text"), "0:40")
        self.relogio.agora = self.inicio + 52.4
        self.assertEqual(ens["parar"]().segundos, 52)

    # --- Quando o banco falha ---
    def test_banco_travado_ao_abrir_ao_montar_ao_fechar_e_ao_guardar_o_tempo(self):
        with mock.patch.object(pitch, "campos_guardados", side_effect=RuntimeError("travado")), mock.patch.object(pitch, "texto_dos_ensaios", side_effect=RuntimeError("travado")):
            refs = self.abrir()  # Abre mesmo assim, com as respostas em branco
        self.assertEqual({self.texto(c) for c in refs["caixas"].values()}, {""})
        self.assertEqual(refs["linha_ensaios"].cget("text"), "")
        self.escrever(refs, CAMPOS_BONS)
        with mock.patch.object(pitch, "guardar_campos", side_effect=RuntimeError("travado")):
            refs["botao_montar"].invoke()
            self.assertEqual(self.texto(refs["texto"]), pitch.montar(CAMPOS_BONS))  # O texto aparece do mesmo jeito
            self.assertIn("Não consegui guardar as respostas agora", refs["status"].cget("text"))
            self.assertEqual(refs["status"].cget("text_color"), tema.cor_par("aviso"))
        ens = self.comecar(refs)
        self.relogio.agora = self.inicio + 58
        with mock.patch.object(pitch, "registrar_ensaio", side_effect=RuntimeError("travado")):
            e = ens["parar"]()
        self.assertFalse(e.guardado)
        self.assertEqual(ens["resultado"].cget("text"), "✔ Você levou 0:58: coube em 1 minuto. Não consegui guardar este tempo agora.")
        with mock.patch.object(pitch, "guardar_campos", side_effect=RuntimeError("travado")):
            refs["fechar"]()  # Fecha do mesmo jeito
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_banco_que_falhou_ao_abrir_nao_apaga_as_respostas_guardadas_ao_montar_ou_fechar_sem_nada_escrito(self):
        pitch.guardar_campos(CAMPOS_BONS)
        with mock.patch.object(pitch, "campos_guardados", side_effect=RuntimeError("travado")):
            refs = self.abrir()  # As caixas ficam em branco só porque o banco não respondeu
        refs["botao_montar"].invoke()
        self.assertIn("Não consegui guardar as respostas agora", refs["status"].cget("text"))
        refs["fechar"]()
        self.assertEqual(pitch.campos_guardados(), pitch.limpar_campos(CAMPOS_BONS))  # As respostas de antes continuam lá
        refs = self.abrir()  # Com o banco bom, quem apaga tudo de propósito e fecha apaga mesmo
        self.escrever(refs, {})
        refs["fechar"]()
        self.assertEqual(pitch.campos_guardados(), dict.fromkeys(pitch.CAMPOS, ""))
        with mock.patch.object(pitch, "campos_guardados", side_effect=RuntimeError("travado")):
            refs = self.abrir()
        self.escrever(refs, {"quem": "Escrito depois da falha"})  # Se a pessoa escreve algo, vale o que ela escreveu
        refs["fechar"]()
        self.assertEqual(pitch.campos_guardados()["quem"], "Escrito depois da falha")

    # --- Tamanho e privacidade ---
    def test_o_conteudo_cabe_na_altura_da_janela_mesmo_com_todos_os_avisos(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada parte pede: sem folga, um botão ficaria cortado na tela de 768."""
        refs = self.abrir()
        self.escrever(refs, {"quem": "Tipo, né", "sabe": "x", "conquista": "melhorei " + palavras(60) + ". " + palavras(40), "busco": "crescer"})
        refs["montar"]()
        ens = refs["ensaiar"]()
        refs["dialogo"].update_idletasks()
        ens["janela"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        self.assertLessEqual(refs["dialogo"].winfo_reqheight() / escala, 700)  # O tamanho que as partes pedem tem de caber nos 700 x 940 da janela
        self.assertLessEqual(refs["dialogo"].winfo_reqwidth() / escala, 940)
        self.assertLessEqual(ens["janela"].winfo_reqheight() / escala, 640)  # E a janela do relógio nos 640 x 780
        self.assertLessEqual(ens["janela"].winfo_reqwidth() / escala, 780)
        self.assertEqual((refs["dialogo"].state(), ens["janela"].state()), ("withdrawn", "withdrawn"))

    def test_so_as_respostas_e_os_tempos_vao_para_o_banco_e_o_texto_montado_nao(self):
        refs = self.abrir()
        self.escrever(refs, {**CAMPOS_BONS, "quem": "SegredoXYZ, analista de suporte"})
        refs["montar"]()
        ens = self.comecar(refs)
        self.relogio.agora = self.inicio + 58
        ens["parar"]()
        refs["fechar"]()
        with cand_db._conexao() as con:
            linhas = {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta")}
        self.assertEqual({c for c in linhas if c.startswith("pitch_ti")}, {"pitch_ti:campos", "pitch_ti:ensaios"})
        self.assertEqual([c for c, v in linhas.items() if "SegredoXYZ" in v], ["pitch_ti:campos"])
        self.assertNotIn("Meu nome é", " ".join(linhas.values()))  # O texto montado (com as frases fixas) nunca é guardado


if __name__ == "__main__":
    unittest.main()
