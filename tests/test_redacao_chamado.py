"""Escrever um bom chamado: as 10 situações (estrutura e gabarito), a conferência de cada item com exemplos bons e ruins, a nota e a conta dela, a melhor
nota no banco do app (e só ela, nunca o texto digitado), a janela escondida e a função no celular. Tudo local: pasta temporária, sem internet e sem IA, e
nenhuma janela aparece na tela."""
import ast
import inspect
import os
import re
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_chamado as celular_chamado
import modules.celular_telas as celular
import modules.redacao_chamado as rc
import modules.redacao_chamado_gui as rc_gui
import modules.ui_tema as tema

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")


def modelo(situacao_id):
    return rc.situacao(situacao_id).modelo._asdict()


def item(chave, situacao_id="impressora", tipo="Incidente", prioridade="P2", **campos):
    """O item `chave` da conferência de um chamado só com os campos dados (os outros ficam vazios)."""
    return {i.chave: i for i in rc.conferir(situacao_id, campos, tipo, prioridade).itens}[chave]


def pontos(chave, **campos):
    return item(chave, **campos).pontos


class TestSituacoes(unittest.TestCase):
    def test_sao_dez_com_id_titulo_relato_gabarito_e_modelo_completos(self):
        self.assertEqual(len(rc.SITUACOES), 10)
        self.assertEqual(len({s.id for s in rc.SITUACOES}), 10)
        for s in rc.SITUACOES:
            self.assertRegex(s.id, r"^[a-z0-9_]{1,30}$")
            self.assertRegex(s.titulo, r"^\S+ \S.*$")  # O emoji, um espaço e o nome
            self.assertLessEqual(len(s.titulo), 40, s.id)
            self.assertGreater(len(s.usuario), 80, s.id)
            self.assertGreaterEqual(len(s.viu), 5, s.id)
            self.assertIn(s.tipo, rc.TIPOS)
            self.assertIn(s.impacto, rc.IMPACTOS)
            self.assertIn(s.urgencia, rc.URGENCIAS)
            self.assertIn(s.prioridade, rc.PRIORIDADES)
            for texto in (s.tipo_porque, s.impacto_porque, s.urgencia_porque, *s.modelo):
                self.assertTrue(texto.strip(), s.id)
            self.assertEqual(rc.situacao(s.id), s)

    def test_a_prioridade_de_cada_situacao_e_a_da_matriz_e_o_conjunto_tem_variedade(self):
        for s in rc.SITUACOES:
            self.assertEqual(s.prioridade, rc.MATRIZ[(s.impacto, s.urgencia)], s.id)
        self.assertEqual({s.tipo for s in rc.SITUACOES}, set(rc.TIPOS))
        self.assertEqual({s.prioridade for s in rc.SITUACOES}, set(rc.PRIORIDADES))
        self.assertEqual(sum(s.tipo == "Requisição" for s in rc.SITUACOES), 2)

    def test_a_matriz_tem_as_nove_celulas_e_so_piora_quando_o_impacto_ou_a_urgencia_crescem(self):
        self.assertEqual(set(rc.MATRIZ), {(i, u) for i in rc.IMPACTOS for u in rc.URGENCIAS})
        numero = {chave: int(valor[1]) for chave, valor in rc.MATRIZ.items()}
        for i, impacto in enumerate(rc.IMPACTOS):  # Do mais grave (Alto, Alta) para o menos grave: o número só sobe (P1 é o mais grave)
            for u, urgencia in enumerate(rc.URGENCIAS):
                if i:
                    self.assertGreaterEqual(numero[(impacto, urgencia)], numero[(rc.IMPACTOS[i - 1], urgencia)])
                if u:
                    self.assertGreaterEqual(numero[(impacto, urgencia)], numero[(impacto, rc.URGENCIAS[u - 1])])
        self.assertEqual(rc.MATRIZ[("Alto", "Alta")], "P1")
        self.assertEqual(rc.linhas_da_matriz(), [("Alto", "P1", "P2", "P3"), ("Médio", "P2", "P3", "P4"), ("Baixo", "P3", "P4", "P4")])

    def test_o_modelo_de_cada_situacao_tira_nota_alta_na_propria_conferencia(self):
        for s in rc.SITUACOES:
            r = rc.conferir(s.id, modelo(s.id), s.tipo, s.prioridade)
            self.assertGreaterEqual(r.nota, 95, f"{s.id}: " + rc.texto_do_resultado(r))
            self.assertEqual([i.chave for i in r.itens if not i.ok], [], s.id)
            self.assertTrue(rc.TITULO_MIN <= len(s.modelo.titulo) <= rc.TITULO_MAX, s.id)

    def test_o_mesmo_modelo_com_tipo_ou_prioridade_errados_perde_so_esses_pontos(self):
        for s in rc.SITUACOES:
            outro_tipo = next(t for t in rc.TIPOS if t != s.tipo)
            longe = next(p for p in rc.PRIORIDADES if abs(int(p[1]) - int(s.prioridade[1])) >= 2)
            cheio = rc.conferir(s.id, modelo(s.id), s.tipo, s.prioridade).nota
            self.assertEqual(rc.conferir(s.id, modelo(s.id), outro_tipo, s.prioridade).nota, cheio - 5, s.id)
            self.assertEqual(rc.conferir(s.id, modelo(s.id), s.tipo, longe).nota, cheio - 10, s.id)

    def test_os_emojis_dos_titulos_das_situacoes_nao_se_repetem(self):
        emojis = [s.titulo.split()[0] for s in rc.SITUACOES]
        self.assertEqual(len(set(emojis)), len(emojis))

    def test_textos_sem_numero_comprido_versao_do_app_email_ou_endereco_de_site(self):
        """A faxina de privacidade confunde 9 dígitos seguidos com CPF ou telefone, e o app proíbe número de versão fora do main_app."""
        with open(os.path.join(PASTA_DOS_MODULOS, "redacao_chamado.py"), encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        textos = [fonte] + [t for s in rc.SITUACOES for t in (s.usuario, *s.viu, *s.modelo)]
        for texto in textos:
            self.assertIsNone(re.search(r"\d{9,}", texto))
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", texto))
            self.assertIsNone(re.search(r"[\w.]+@[\w.]+", texto))
        for texto in textos[1:]:
            self.assertNotIn("http", texto)

    def test_o_relato_junta_o_que_a_pessoa_disse_e_o_que_a_equipe_viu(self):
        for s in rc.SITUACOES:
            texto = rc.relato(s)
            self.assertIn(s.usuario, texto)
            self.assertTrue(texto.startswith("O que a pessoa disse:"))
            for fato in s.viu:
                self.assertIn("• " + fato, texto)

    def test_situacao_que_nao_existe_e_erro(self):
        for ruim in ("nao_existe", "", None, 5, ["impressora"], "IMPRESSORA"):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                rc.situacao(ruim)


class TestTitulo(unittest.TestCase):
    def test_titulo_com_o_que_onde_e_sintoma_tira_nota_cheia(self):
        self.assertEqual(pontos("titulo", titulo="Impressora IMP-FIN-01 do Financeiro não imprime desde as 8h"), 20)
        self.assertEqual(pontos("titulo", titulo="VPN cai a cada 10 minutos para o time comercial"), 20)

    def test_titulo_curto_ou_vago_perde_a_parte_do_detalhe(self):
        self.assertEqual(pontos("titulo", titulo="Impressora parada"), 10)  # Tamanho bom, mas só 2 palavras dizem algo
        self.assertEqual(pontos("titulo", titulo="Impressora do Financeiro não funciona"), 10)  # "não funciona" não diz o sintoma
        self.assertEqual(pontos("titulo", titulo="Problema"), 0)
        self.assertEqual(pontos("titulo", titulo="Ajuda urgente por favor"), 10)  # Tem tamanho, mas nenhuma palavra que diga o quê ou onde

    def test_as_dicas_dizem_o_que_fazer(self):
        self.assertIn("Curto demais (8 letras)", item("titulo", titulo="Problema").mensagem)
        self.assertIn("A palavra “problema” não diz nada", item("titulo", titulo="Problema na impressora").mensagem)
        self.assertIn("nenhuma palavra diz algo", item("titulo", titulo="Ajuda por favor!").mensagem)
        self.assertIn("Diga o quê", item("titulo", titulo="Impressora parada").mensagem)
        self.assertTrue(item("titulo", titulo="Impressora IMP-FIN-01 não imprime desde as 8h").ok)

    def test_titulo_comprido_demais_e_dividido_em_dois_pedacos_de_pontos(self):
        longo = "Impressora IMP-FIN-01 do Financeiro não imprime desde as 8h da manhã e o painel mostra Offline em todos os computadores"
        self.assertGreater(len(longo), rc.TITULO_MAX)
        self.assertEqual(pontos("titulo", titulo=longo), 10)  # Detalhe tem, tamanho não
        self.assertIn("Longo demais", item("titulo", titulo=longo).mensagem)
        self.assertEqual(pontos("titulo", titulo="x" * 100), 0)

    def test_limites_de_tamanho_no_cabimento_exato(self):
        for letras, esperado in ((14, 10), (15, 20), (90, 20), (91, 10)):  # Sempre com 3 palavras que dizem algo: só o tamanho muda
            titulo = "VPN cai rede" + "s" * (letras - 12)
            self.assertEqual(len(titulo), letras)
            self.assertEqual(pontos("titulo", titulo=titulo), esperado, letras)

    def test_titulo_vazio(self):
        r = item("titulo", descricao="Algum texto")
        self.assertEqual(r.pontos, 0)
        self.assertIn("vazio", r.mensagem)


class TestDescricao(unittest.TestCase):
    def test_zero_um_dois_tres_e_quatro_sinais_de_contexto(self):
        casos = (("A impressora não está imprimindo e preciso imprimir.", 0),
                 ("Começou ontem.", 6),  # quando
                 ("Começou ontem no setor Financeiro.", 12),  # quando + onde
                 ("Começou ontem no setor Financeiro e atinge 6 pessoas.", 20),  # + número
                 ("Começou ontem no setor Financeiro e atinge 6 pessoas, com a mensagem “Offline”.", 20))
        for texto, esperado in casos:
            self.assertEqual(pontos("descricao", descricao=texto), esperado, texto)

    def test_a_hora_conta_como_desde_quando_mas_nao_como_numero(self):
        r = item("descricao", descricao="Desde as 8h o setor Financeiro está parado.")
        self.assertEqual(r.pontos, 12)  # quando + onde; o "8h" não vale uma segunda vez como número
        self.assertIn("número ou o nome da máquina", r.mensagem)

    def test_nome_de_maquina_numero_codigo_e_mensagem_entre_aspas_contam(self):
        for texto in ("O IMP-FIN-01 está parado.", "São 6 computadores.", "Mostra erro 0x80070005.", 'Aparece "Acesso negado".', "Aparece ‘Offline’."):
            self.assertEqual(pontos("descricao", descricao=texto), 6, texto)  # Um sinal cada
        self.assertEqual(pontos("descricao", descricao="O Wi-Fi e o e-mail estão ruins."), 0)  # Wi-Fi e e-mail não são nome de máquina

    def test_a_dica_lista_o_que_falta_e_so_o_que_falta(self):
        r = item("descricao", descricao="Começou ontem no setor Financeiro.")
        self.assertFalse(r.ok)
        self.assertIn("Achei 2 de 4 sinais de contexto (quando e onde/quem)", r.mensagem)
        self.assertIn("um número ou o nome da máquina", r.mensagem)
        self.assertIn("a mensagem de erro entre aspas", r.mensagem)
        self.assertNotIn("desde quando (ex.", r.mensagem)
        com_tres = item("descricao", descricao="Começou ontem no setor Financeiro e atinge 6 pessoas.")
        self.assertTrue(com_tres.ok)
        self.assertIn("Se tiver, acrescente também a mensagem de erro", com_tres.mensagem)

    def test_descricao_vazia(self):
        r = item("descricao", titulo="Impressora parada de novo hoje")
        self.assertEqual((r.pontos, r.ok), (0, False))
        self.assertIn("vazia", r.mensagem)


class TestTentado(unittest.TestCase):
    def test_nada_vazio_e_curto_demais_nao_valem(self):
        for texto in ("nada", "Nada.", "Ainda não tentei nada", "não fiz nada", "n/a", "Nenhuma", "nada ainda", "Não"):
            r = item("tentado", tentado=texto, titulo="Impressora parada")
            self.assertEqual(r.pontos, 0, texto)
            self.assertIn("“Nada” não ajuda", r.mensagem, texto)
        self.assertIn("Está vazio", item("tentado", titulo="Impressora parada").mensagem)
        self.assertIn("Está vazio", item("tentado", tentado="-", titulo="Impressora parada").mensagem)
        self.assertIn("Curto demais", item("tentado", tentado="Reiniciei").mensagem)
        self.assertEqual(pontos("tentado", tentado="Reiniciei tudo"), 0)

    def test_um_passo_com_o_resultado_vale_e_nada_dentro_da_frase_nao_derruba(self):
        self.assertEqual(pontos("tentado", tentado="Reiniciei o roteador e a internet continuou fora."), 15)
        self.assertEqual(pontos("tentado", tentado="Reiniciei, mas nada mudou."), 15)  # "nada" aqui é o resultado do passo, não a falta de passos
        self.assertEqual(pontos("tentado", tentado="1. Reiniciei o PC\n2. Testei outro cabo"), 15)


class TestImpacto(unittest.TestCase):
    def test_quantos_e_urgencia_valem_oito_e_sete_pontos(self):
        casos = (("6 pessoas do Financeiro sem imprimir até as 14h de hoje.", 15),
                 ("6 pessoas sem imprimir.", 8),
                 ("É urgente, o prazo é hoje.", 7),
                 ("O setor todo está parado, urgente.", 15),
                 ("Toda a empresa sem internet agora.", 15),
                 ("Só a Marta, e pode esperar até segunda.", 15),
                 ("O fechamento do mês está parado, precisa até amanhã.", 15),
                 ("Atrapalha o trabalho.", 0))
        for texto, esperado in casos:
            self.assertEqual(pontos("impacto", impacto=texto), esperado, texto)

    def test_a_dica_diz_o_que_falta(self):
        self.assertIn("a urgência: até quando", item("impacto", impacto="6 pessoas sem imprimir.").mensagem)
        self.assertNotIn("quantas pessoas", item("impacto", impacto="6 pessoas sem imprimir.").mensagem)
        self.assertIn("quantas pessoas ou qual processo", item("impacto", impacto="Prazo hoje.").mensagem)
        self.assertIn("Está vazio", item("impacto", titulo="Impressora parada").mensagem)


class TestProximoPasso(unittest.TestCase):
    def test_acao_e_quem_faz_ou_ate_quando(self):
        casos = (("Vou trocar o cabo hoje até as 15h.", 10),
                 ("O N2 vai analisar os registros amanhã.", 10),
                 ("Aguardar o retorno do fornecedor.", 10),
                 ("Trocar o cabo.", 5),  # Ação, mas sem quem nem quando
                 ("Hoje.", 5),  # Prazo, mas sem ação
                 ("Ok", 0))
        for texto, esperado in casos:
            self.assertEqual(pontos("proximo", proximo=texto), esperado, texto)

    def test_a_dica_diz_o_que_falta(self):
        self.assertIn("quem faz ou até quando", item("proximo", proximo="Trocar o cabo.").mensagem)
        self.assertNotIn("a ação", item("proximo", proximo="Trocar o cabo.").mensagem)
        self.assertIn("a ação", item("proximo", proximo="Hoje.").mensagem)
        self.assertIn("Está vazio", item("proximo", titulo="Impressora parada").mensagem)


class TestTipoEPrioridade(unittest.TestCase):
    def test_tipo_certo_errado_e_nao_escolhido(self):
        self.assertEqual(pontos("tipo", titulo="x", tipo="Incidente"), 5)
        errado = item("tipo", titulo="x", tipo="Requisição")
        self.assertEqual((errado.pontos, errado.ok), (0, False))
        self.assertIn("Você escolheu Requisição; o certo é Incidente", errado.mensagem)
        self.assertIn("é um Incidente", errado.mensagem)
        vazio = item("tipo", titulo="x", tipo="")
        self.assertEqual(vazio.pontos, 0)
        self.assertIn("Você não escolheu o tipo", vazio.mensagem)
        self.assertEqual(item("tipo", situacao_id="pasta", titulo="x", tipo="Requisição").pontos, 5)

    def test_prioridade_certa_vizinha_e_longe(self):
        self.assertEqual(pontos("prioridade", titulo="x", prioridade="P2"), 10)  # A impressora é P2
        for escolhida, esperado in (("P1", 5), ("P3", 5), ("P4", 0), ("", 0)):
            self.assertEqual(pontos("prioridade", titulo="x", prioridade=escolhida), esperado, escolhida)
        self.assertEqual(pontos("prioridade", situacao_id="sistema", titulo="x", prioridade="P1"), 10)
        self.assertEqual(pontos("prioridade", situacao_id="sistema", titulo="x", prioridade="P4"), 0)

    def test_a_explicacao_mostra_a_conta_impacto_vezes_urgencia(self):
        certa = item("prioridade", titulo="x", prioridade="P2").mensagem
        self.assertIn("P2 é a prioridade certa", certa)
        self.assertIn("Impacto médio (um setor inteiro", certa)
        self.assertIn("× urgência alta (os boletos precisam sair até as 14h de hoje) = P2.", certa)
        quase = item("prioridade", titulo="x", prioridade="P1").mensagem
        self.assertIn("Você escolheu P1; o certo é P2 (quase: um nível de diferença vale metade dos pontos)", quase)
        self.assertIn("= P2.", quase)
        self.assertIn("Você não escolheu a prioridade", item("prioridade", titulo="x", prioridade="").mensagem)


class TestTom(unittest.TestCase):
    def fracas(self, **campos):
        return rc.fracas(rc.limpar_campos(campos))

    def trechos(self, **campos):
        return [trecho for trecho, _ in self.fracas(**campos)]

    def test_nao_funciona_nas_varias_formas(self):
        for texto in ("A impressora não funciona.", "A impressora nao funciona", "Ela não está funcionando", "O sistema novo NÃO FUNCIONA", "não funcionou"):
            self.assertEqual(len(self.fracas(descricao=texto)), 1, texto)
        self.assertEqual(self.trechos(descricao="A VPN não está funcionando desde ontem"), ["não está funcionando"])
        self.assertEqual(self.fracas(descricao="A impressora funciona, mas não imprime colorido."), [])

    def test_deu_erro_so_avisa_sem_a_mensagem(self):
        for texto in ("Deu erro ao salvar.", "Dando erro no sistema", "Aparece um erro", "Gerou erro"):
            self.assertEqual(len(self.fracas(descricao=texto)), 1, texto)
        self.assertEqual(self.fracas(descricao='Deu erro ao salvar: "timeout de conexão".'), [])  # A mensagem está escrita
        self.assertEqual(self.fracas(descricao="Deu erro 0x80070005 ao abrir."), [])  # O código está escrito
        self.assertEqual(self.fracas(descricao="Deu erro ao salvar.", tentado="Apareceu a mensagem “timeout” de novo."), [])  # Em qualquer campo

    def test_urgente_em_maiusculas_e_exclamacoes(self):
        for texto in ("URGENTE", "Resolvam, urgente!!!", "Preciso disso agora!!", "Resolvam isso, URGENTÍSSIMO para hoje"):
            self.assertEqual(len(self.fracas(titulo=texto)), 1, texto)
        self.assertEqual(self.fracas(titulo="Pedido urgente do gerente, com prazo hoje às 15h!"), [])  # Calmo e com o motivo

    def test_campo_todo_em_maiusculas(self):
        achadas = self.fracas(titulo="IMPRESSORA DO FINANCEIRO NÃO IMPRIME")
        self.assertEqual(len(achadas), 1)
        self.assertIn("campo “Título” está todo em maiúsculas", achadas[0][1])
        self.assertEqual(self.fracas(titulo="Impressora IMP-FIN-01 do Financeiro parada", descricao="Siglas como VPN, DNS e DHCP não são gritaria."), [])
        self.assertEqual(self.fracas(titulo="OK"), [])  # Curto demais para valer como gritaria

    def test_como_sempre_e_acusacoes_ao_usuario(self):
        for texto in ("Como sempre a rede caiu.", "Isso acontece sempre.", "Sempre dá problema nessa máquina"):
            self.assertEqual(len(self.fracas(descricao=texto)), 1, texto)
        for texto in ("O usuário não sabe usar o programa.", "Ele mexeu onde não devia.", "A culpa do usuário é clara.", "Ela é incompetente."):
            achadas = self.fracas(descricao=texto)
            self.assertEqual(len(achadas), 1, texto)
            self.assertIn("evite acusar o usuário", achadas[0][1])
        self.assertEqual(self.fracas(descricao="Sempre que o Carlos abre o programa, a tela fica branca."), [])

    def test_cada_aviso_tira_dois_pontos_e_so_com_texto_suficiente(self):
        base = "Impressora IMP-FIN-01 do Financeiro parou de imprimir desde ontem às 8h e a fila fica parada em Offline"  # 19 palavras
        limpo = dict(titulo=base, descricao="Começou ontem no setor Financeiro e atinge 6 pessoas, com a mensagem de offline na fila de impressão.")
        self.assertEqual(pontos("tom", **limpo), 5)
        um = dict(limpo, tentado="A impressora não funciona.")
        dois = dict(um, proximo="Resolvam, urgente!!!")
        tres = dict(dois, impacto="Como sempre isso acontece.")
        for campos, esperado in ((um, 3), (dois, 1), (tres, 0)):
            self.assertEqual(pontos("tom", **campos), esperado, campos)
        poucas = item("tom", titulo="Impressora parada")  # 2 palavras: nada para elogiar
        self.assertEqual((poucas.pontos, poucas.ok), (0, False))
        self.assertIn("pouco texto", poucas.mensagem)
        gritando = item("tom", titulo="URGENTE!!!")
        self.assertEqual(gritando.pontos, 0)
        self.assertIn("“URGENTE”", gritando.mensagem)

    def test_a_mensagem_do_item_lista_cada_trecho_com_a_dica(self):
        r = item("tom", titulo="Impressora IMP-FIN-01 parou", descricao="Como sempre não funciona e o usuário não sabe usar. " + "palavra " * 20)
        self.assertIn("Achei 3 coisas que enfraquecem o chamado (cada uma tira 2 pontos)", r.mensagem)
        for esperado in ("• “não funciona”: isso não diz", "• “Como sempre”: soa como reclamação", "• “não sabe usar”: evite acusar o usuário"):
            self.assertIn(esperado, r.mensagem)


class TestNotaEConta(unittest.TestCase):
    def test_os_oito_itens_somam_cem_pontos_na_ordem_da_tela(self):
        self.assertEqual(sum(maximo for _, _, maximo in rc.ITENS), 100)
        self.assertEqual([chave for chave, _, _ in rc.ITENS], ["titulo", "descricao", "tentado", "impacto", "proximo", "tipo", "prioridade", "tom"])
        r = rc.conferir("impressora", modelo("impressora"), "Incidente", "P2")
        self.assertEqual([(i.chave, i.maximo) for i in r.itens], [(c, m) for c, _, m in rc.ITENS])

    def test_a_nota_e_a_soma_dos_pontos_e_a_conta_mostra_cada_parcela(self):
        campos = dict(titulo="Impressora parada", descricao="Começou ontem no setor Financeiro.", tentado="Reiniciei a impressora hoje.",
                      impacto="6 pessoas sem imprimir.", proximo="Trocar o cabo.")
        r = rc.conferir("impressora", campos, "Requisição", "P1")
        self.assertEqual(r.nota, sum(i.pontos for i in r.itens))
        self.assertEqual(r.nota, 10 + 12 + 15 + 8 + 5 + 0 + 5 + 0)
        self.assertEqual(r.conta, "Conta da nota: Título 10/20 + Descrição 12/20 + O que já foi tentado 15/15 + Impacto e urgência 8/15 + Próximo passo 5/10 + "
                                  "Tipo 0/5 + Prioridade 5/10 + Tom e palavras 0/5 = 55 de 100.")
        for i in r.itens:
            self.assertEqual(i.ok, i.pontos == i.maximo)

    def test_a_conta_do_modelo_perfeito_e_cem(self):
        r = rc.conferir("backup", modelo("backup"), "Incidente", "P2")
        self.assertEqual(r.nota, 100)
        self.assertTrue(r.conta.endswith("= 100 de 100."))
        self.assertEqual(r.situacao, rc.situacao("backup"))

    def test_a_linha_de_cada_item_tem_o_icone_o_nome_e_os_pontos(self):
        r = rc.conferir("impressora", dict(titulo="Problema"), "Incidente", "P2")
        linhas = [rc.linha_do_item(i) for i in r.itens]
        self.assertTrue(linhas[0].startswith("✘ Título (0 de 20): Curto demais"))
        self.assertTrue(linhas[5].startswith("✔ Tipo (5 de 5): Incidente é o tipo certo."))
        texto = rc.texto_do_resultado(r)
        self.assertTrue(texto.startswith(f"Nota: {r.nota} de 100. "))
        self.assertIn(r.conta, texto)
        self.assertEqual(sum(l.startswith(("✔", "✘")) for l in texto.splitlines()), 8)

    def test_o_veredito_muda_nos_limites_da_nota(self):
        self.assertIn("excelente", rc.veredito(100))
        self.assertIn("excelente", rc.veredito(90))
        self.assertIn("Bom chamado", rc.veredito(89))
        self.assertIn("Bom chamado", rc.veredito(rc.BOA))
        self.assertIn("melhorar", rc.veredito(rc.BOA - 1))
        self.assertIn("melhorar", rc.veredito(60))
        self.assertIn("Ainda faltam", rc.veredito(59))


class TestErrosEEntradaRuim(unittest.TestCase):
    def test_nada_escrito_e_erro_de_chamado_com_mensagem_simples(self):
        for campos in ({}, None, {"titulo": ""}, {"titulo": "   ", "descricao": "\n\n"}, {"titulo": 5, "descricao": None, "tentado": ["x"]}, "texto solto"):
            with self.assertRaises(rc.ErroChamado, msg=repr(campos)) as erro:
                rc.conferir("impressora", campos, "Incidente", "P2")
            self.assertIn("Escreva o chamado antes de conferir", str(erro.exception))

    def test_situacao_tipo_e_prioridade_que_nao_existem_sao_erro_comum(self):
        for sid, tipo, prioridade in (("nao_existe", "", ""), ("impressora", "Problema", ""), ("impressora", "", "P9"), ("impressora", "incidente", "p2"),
                                      ("impressora", 5, ""), ("impressora", "", ["P1"])):
            with self.assertRaises(ValueError, msg=(sid, tipo, prioridade)) as erro:
                rc.conferir(sid, {"titulo": "Impressora parada"}, tipo, prioridade)
            self.assertNotIsInstance(erro.exception, rc.ErroChamado)

    def test_none_vale_como_nao_escolhido(self):
        r = rc.conferir("impressora", {"titulo": "Impressora parada"}, None, None)
        self.assertEqual([i.pontos for i in r.itens if i.chave in ("tipo", "prioridade")], [0, 0])

    def test_limpar_campos_junta_linhas_corta_e_ignora_o_que_nao_e_texto(self):
        c = rc.limpar_campos({"titulo": "  Impressora \n  parada  ", "descricao": "a" * 5000, "tentado": 7, "extra": "x"})
        self.assertEqual(c["titulo"], "Impressora parada")
        self.assertEqual(len(c["descricao"]), rc.LIMITE_CAMPO)
        self.assertEqual((c["tentado"], c["impacto"], c["proximo"]), ("", "", ""))
        self.assertEqual(set(c), set(rc.CAMPOS))
        self.assertEqual(rc.limpar_campos("não é dict"), {chave: "" for chave in rc.CAMPOS})

    def test_texto_hostil_enorme_nao_derruba_nem_trava(self):
        enorme = ("a " * 3000, "!" * 6000, '"' * 6000, "(" * 6000, "1 " * 3000, "ÉÉÉÉ " * 2000, "erro " * 2000, "deu " * 2000, "NOTE-" * 2000, "\n" * 6000 + "x")
        for texto in enorme:
            campos = {chave: texto for chave in rc.CAMPOS}
            r = rc.conferir("impressora", campos, "Incidente", "P2")
            self.assertTrue(0 <= r.nota <= 100)
            for i in r.itens:
                self.assertTrue(0 <= i.pontos <= i.maximo)

    def test_conferir_nao_muda_o_que_o_chamador_passou(self):
        campos = {"titulo": " Impressora   parada ", "descricao": "x"}
        antes = dict(campos)
        rc.conferir("impressora", campos, "Incidente", "P2")
        self.assertEqual(campos, antes)


class TestTextosProntos(unittest.TestCase):
    def test_modelo_em_branco_tem_os_sete_titulos_na_ordem_e_o_preencha(self):
        titulos = ["Título:", "Descrição\n", "Passos para reproduzir\n", "O que já foi tentado\n", "Impacto\n", "Urgência\n", "Próximo passo\n"]
        posicoes = [rc.MODELO_EM_BRANCO.index(t) for t in titulos]
        self.assertEqual(posicoes, sorted(posicoes))
        self.assertGreaterEqual(rc.MODELO_EM_BRANCO.count(rc.PREENCHA), 9)
        self.assertEqual(rc.PREENCHA, "[preencha]")
        self.assertIn("Tipo: [preencha] (Incidente ou Requisição)", rc.MODELO_EM_BRANCO)

    def test_o_guia_explica_os_tres_tipos_e_a_matriz_sem_se_dizer_regra_oficial(self):
        nomes = [nome for nome, _ in rc.GUIA]
        for esperado in ("Incidente", "Requisição", "Problema"):
            self.assertIn(esperado, nomes)
        tudo = " ".join(t for _, t in rc.GUIA) + " " + rc.AVISO
        self.assertIn("forma comum de organizar", tudo)
        self.assertNotIn("oficial", tudo.replace("não uma regra oficial", ""))
        self.assertNotRegex(tudo, r"\bITIL\b")
        self.assertIn("incidentes que se repetem", dict(rc.GUIA)["Problema"])
        self.assertEqual(rc.CABECALHO_DA_MATRIZ, ("Impacto \\ Urgência", "Alta", "Média", "Baixa"))

    def test_texto_do_chamado_e_texto_do_modelo(self):
        vazio = rc.texto_do_chamado({})
        self.assertIn("Título: (em branco)\nTipo: (não escolhido)   Prioridade: (não escolhida)", vazio)
        self.assertEqual(vazio.count("(em branco)"), 5)
        meu = rc.texto_do_chamado({"titulo": " Impressora parada ", "proximo": "Trocar o cabo."}, "Incidente", "P2")
        self.assertIn("Título: Impressora parada\nTipo: Incidente   Prioridade: P2", meu)
        self.assertIn("Próximo passo\nTrocar o cabo.", meu)
        self.assertEqual(rc.texto_do_chamado(None), vazio)
        pronto = rc.texto_do_modelo("pasta")
        for parte in rc.situacao("pasta").modelo:
            self.assertIn(parte, pronto)
        self.assertIn("Tipo: Requisição   Prioridade: P4", pronto)
        with self.assertRaises(ValueError):
            rc.texto_do_modelo("nao_existe")


class TestMelhorNota(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def chaves(self):
        with cand_db._conexao() as con:
            return {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta") if linha["chave"].startswith("redacao_chamado")}

    def test_comeca_sem_nota_e_so_guarda_a_melhor(self):
        self.assertIsNone(rc.melhor_nota("vpn"))
        self.assertEqual(rc.registrar("vpn", 60), 60)
        self.assertEqual(rc.registrar("vpn", 85), 85)
        self.assertEqual(rc.registrar("vpn", 40), 85)  # Uma tentativa pior não derruba a melhor
        self.assertEqual(rc.melhor_nota("vpn"), 85)
        self.assertEqual(rc.registrar("vpn", 0), 85)
        self.assertEqual(self.chaves(), {"redacao_chamado:vpn": "85"})
        self.assertIsNone(rc.melhor_nota("email"))

    def test_nota_zero_tambem_e_uma_nota_feita(self):
        self.assertEqual(rc.registrar("email", 0), 0)
        self.assertEqual(rc.melhor_nota("email"), 0)
        self.assertEqual(rc.progresso()["feitas"], 1)

    def test_valor_estragado_no_banco_vira_sem_nota_e_o_proximo_registro_conserta(self):
        for lixo in ("abc", "", "150", "-3", "8.5", "None", "9" * 20 + "x"):
            cand_db.meta_salvar("redacao_chamado:vpn", lixo)
            self.assertIsNone(rc.melhor_nota("vpn"), repr(lixo))
        self.assertEqual(rc.registrar("vpn", 50), 50)

    def test_nota_ou_situacao_invalidas_nao_gravam_nada(self):
        for ruim in (True, 50.5, "80", -1, 101, None, [80]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                rc.registrar("vpn", ruim)
        for sid in ("nao_existe", None, ""):
            with self.assertRaises(ValueError):
                rc.registrar(sid, 50)
            with self.assertRaises(ValueError):
                rc.melhor_nota(sid)
        self.assertEqual(self.chaves(), {})

    def test_progresso_conta_feitas_e_boas(self):
        self.assertEqual(rc.progresso(), {"total": 10, "feitas": 0, "boas": 0})
        rc.registrar("vpn", rc.BOA)
        rc.registrar("email", rc.BOA - 1)
        rc.registrar("wifi", 100)
        self.assertEqual(rc.progresso(), {"total": 10, "feitas": 3, "boas": 2})

    def test_conferir_nunca_toca_no_banco_e_so_o_numero_da_nota_fica_nele(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")):
            for s in rc.SITUACOES:
                rc.conferir(s.id, modelo(s.id), s.tipo, s.prioridade)
            with self.assertRaises(rc.ErroChamado):
                rc.conferir("vpn", {})
        segredo = "SEGREDO-ZEBRA-4242"
        campos = {chave: f"{segredo} {chave}" for chave in rc.CAMPOS}
        r = rc.conferir("vpn", campos, "Incidente", "P3")
        rc.registrar("vpn", r.nota)
        with cand_db._conexao() as con:
            tudo = " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta"))
        self.assertNotIn("ZEBRA", tudo)
        self.assertNotIn("4242", tudo)
        self.assertEqual(self.chaves(), {"redacao_chamado:vpn": str(r.nota)})


class TestArquitetura(unittest.TestCase):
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
        logica, doc_logica = self.imports("redacao_chamado")
        celular_, doc_celular = self.imports("celular_chamado")
        tela, doc_tela = self.imports("redacao_chamado_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas", "modules.utils"})
        self.assertLessEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.redacao_chamado"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(rc_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(rc_gui.abrir).bind(None, None)

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_da_lista(self):
        with open(os.path.join(PASTA_DOS_MODULOS, "novas_funcoes_gui.py"), encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte, re.M)
        emoji = celular_chamado.TITULO.split()[0]
        self.assertEqual(emoji, "🎫")
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        outros = [m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_chamado.py"]
        for nome in outros:
            with open(os.path.join(PASTA_DOS_MODULOS, nome), encoding="utf-8") as arquivo:
                achou = re.search(r'^TITULO = "(\S+) ', arquivo.read(), re.M)
            self.assertTrue(achou is None or achou.group(1) != emoji, nome)  # Nenhum outro adaptador do celular usa o mesmo emoji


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
        refs = rc_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def escrever(self, refs, campos, tipo="", prioridade=""):
        refs["entrada_titulo"].delete(0, "end")
        refs["entrada_titulo"].insert(0, campos.get("titulo", ""))
        for chave, caixa in refs["caixas"].items():
            caixa.delete("1.0", "end")
            caixa.insert("1.0", campos.get(chave, ""))
        refs["tipo"].set(tipo)
        refs["prioridade"].set(prioridade)

    def escrever_o_modelo(self, refs):
        """Escreve na janela o chamado-modelo da situação aberta, com o tipo e a prioridade certos."""
        s = rc.situacao(refs["estado"]["id"])
        self.escrever(refs, s.modelo._asdict(), s.tipo, s.prioridade)
        return s

    def copiando(self):
        """Troca a área de transferência de verdade por duas peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def trechos(self, caixa, etiqueta):
        """Os textos que levam a etiqueta de cor (a de acerto 'ok' ou a de erro) numa caixa de texto."""
        intervalos = caixa.tag_ranges(etiqueta)
        return [caixa.get(inicio, fim) for inicio, fim in zip(intervalos[::2], intervalos[1::2])]

    def nome_da_nota(self, refs):
        return refs["nota"].cget("text")

    # --- A janela e as abas ---
    def test_abre_escondida_com_as_quatro_abas_a_lista_e_a_primeira_situacao(self):
        refs = self.abrir()
        primeira = rc.SITUACOES[0]
        self.assertEqual(refs["dialogo"].title(), "🎫 Escrever um bom chamado")
        self.assertEqual(refs["abas"].get(), "Escrever")
        for nome in ("Escrever", "Resultado", "Modelo", "Como classificar"):
            refs["abas"].tab(nome)  # Não existe aba com outro nome: daria erro
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertEqual(list(refs["botoes"]), [s.id for s in rc.SITUACOES])
        for s in rc.SITUACOES:
            self.assertEqual(refs["botoes"][s.id].cget("text"), f"{s.titulo}   —")  # Ainda sem nota
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 0 de 10    Boas (80+): 0")
        self.assertEqual(refs["estado"]["id"], primeira.id)
        self.assertEqual(refs["titulo"].cget("text"), primeira.titulo)
        self.assertEqual(self.texto(refs["relato"]), rc.relato(primeira))
        self.assertEqual((refs["tipo"].get(), refs["prioridade"].get()), ("", ""))  # Começa sem tipo nem prioridade: quem escolhe é você
        self.assertEqual(self.texto(refs["resultado"]), "")
        self.assertEqual(self.nome_da_nota(refs), "Confira o seu chamado para ver a nota.")

    def test_abre_na_primeira_situacao_sem_nota_e_mostra_a_melhor_de_cada_uma(self):
        rc.registrar(rc.SITUACOES[0].id, 70)
        rc.registrar(rc.SITUACOES[1].id, 85)
        refs = self.abrir()
        self.assertEqual(refs["estado"]["id"], rc.SITUACOES[2].id)  # Continua de onde parou
        self.assertEqual(refs["botoes"][rc.SITUACOES[0].id].cget("text"), f"{rc.SITUACOES[0].titulo}   70")
        self.assertEqual(refs["botoes"][rc.SITUACOES[1].id].cget("text"), f"{rc.SITUACOES[1].titulo}   ✔ 85")
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 2 de 10    Boas (80+): 1")
        for s in rc.SITUACOES:
            rc.registrar(s.id, 90)
        refs = self.abrir()
        self.assertEqual(refs["estado"]["id"], rc.SITUACOES[0].id)  # Todas feitas: volta para a primeira

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_de_cada_aba_cabe_na_janela_ate_com_resultado(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada aba pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        self.escrever_o_modelo(refs)
        refs["conferir"]()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        for nome in ("Escrever", "Resultado", "Modelo", "Como classificar"):
            self.assertLessEqual(refs["abas"].tab(nome).winfo_reqheight() / escala, 520, nome)  # A janela tem 700 e as abas e o Fechar ocupam uns 150
        # À direita da lista de 340 e das margens sobram 572 dos 940: mais largo que isso ficaria cortado
        self.assertLessEqual(refs["abas"].winfo_reqwidth() / escala, 572)
        self.assertLessEqual(refs["dialogo"].winfo_reqheight() / escala, 700)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    # --- Escolher a situação ---
    def test_escolher_outra_situacao_troca_o_relato_e_zera_o_que_foi_escrito(self):
        refs = self.abrir()
        primeira, outra = rc.SITUACOES[0], rc.SITUACOES[3]
        self.escrever_o_modelo(refs)
        refs["conferir"]()
        self.assertEqual(refs["abas"].get(), "Resultado")
        refs["botoes"][outra.id].invoke()
        self.assertEqual(refs["estado"]["id"], outra.id)
        self.assertEqual(refs["titulo"].cget("text"), outra.titulo)
        self.assertEqual(self.texto(refs["relato"]), rc.relato(outra))
        self.assertEqual(refs["abas"].get(), "Escrever")
        self.assertEqual(refs["entrada_titulo"].get(), "")
        for caixa in (*refs["caixas"].values(), refs["resultado"], refs["seu_chamado"], refs["modelo_certo"]):
            self.assertEqual(self.texto(caixa), "")
        self.assertEqual((refs["tipo"].get(), refs["prioridade"].get()), ("", ""))
        self.assertEqual(self.nome_da_nota(refs), "Confira o seu chamado para ver a nota.")
        self.assertIsNone(refs["estado"]["resultado"])
        self.assertEqual(refs["botoes"][primeira.id].cget("fg_color"), "transparent")  # Só a situação aberta fica destacada
        self.assertNotEqual(refs["botoes"][outra.id].cget("fg_color"), "transparent")

    def test_situacao_que_nao_existe_e_erro_e_nao_muda_a_janela(self):
        refs = self.abrir()
        antes = refs["estado"]["id"]
        with self.assertRaises(ValueError):
            refs["selecionar"]("nao_existe")
        self.assertEqual(refs["estado"]["id"], antes)
        self.assertEqual(refs["titulo"].cget("text"), rc.situacao(antes).titulo)

    # --- Conferir ---
    def test_conferir_sem_nada_escrito_mostra_o_aviso_e_nao_grava_nada(self):
        refs = self.abrir()
        for chamar in (refs["conferir"], refs["botao_conferir"].invoke):
            chamar()
            self.assertIn("Escreva o chamado antes de conferir", refs["mensagem"].cget("text"))
            self.assertEqual(refs["mensagem"].cget("text_color"), tema.cor_par("erro"))
            self.assertEqual(refs["abas"].get(), "Escrever")
            self.assertIsNone(refs["estado"]["resultado"])
        self.assertIsNone(rc.melhor_nota(refs["estado"]["id"]))
        self.assertEqual(rc.progresso()["feitas"], 0)

    def test_conferir_o_modelo_da_nota_cem_com_oito_acertos_na_cor_de_acerto(self):
        refs = self.abrir()
        s = self.escrever_o_modelo(refs)
        refs["botao_conferir"].invoke()
        self.assertEqual(self.nome_da_nota(refs), "Nota 100 de 100")
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(refs["abas"].get(), "Resultado")
        self.assertIn("Chamado excelente", refs["conta"].cget("text"))
        self.assertTrue(refs["conta"].cget("text").endswith("= 100 de 100."))
        self.assertEqual(refs["melhor"].cget("text"), "Sua melhor nota nesta situação: 100 de 100.")
        acertos, erros = self.trechos(refs["resultado"], "ok"), self.trechos(refs["resultado"], "erro")
        self.assertEqual([a.split(" (")[0] for a in acertos], [f"✔ {nome}" for _, nome, _ in rc.ITENS])
        self.assertEqual(erros, [])
        self.assertEqual(rc.melhor_nota(s.id), 100)
        self.assertEqual(refs["botoes"][s.id].cget("text"), f"{s.titulo}   ✔ 100")
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 1 de 10    Boas (80+): 1")
        self.assertEqual(refs["mensagem"].cget("text"), "")

    def test_um_chamado_ruim_mostra_xis_na_cor_de_erro_com_a_dica_de_cada_item(self):
        refs = self.abrir()
        s = rc.situacao(refs["estado"]["id"])
        self.escrever(refs, {"titulo": "Problema", "descricao": "Não funciona", "tentado": "nada"})
        r = refs["conferir"]()
        self.assertEqual(r.nota, 0)
        self.assertEqual(self.nome_da_nota(refs), "Nota 0 de 100")
        self.assertEqual(refs["nota"].cget("text_color"), tema.cor_par("erro"))
        erros = self.trechos(refs["resultado"], "erro")
        self.assertEqual(len(erros), 8)
        self.assertTrue(erros[0].startswith("✘ Título (0 de 20)"))
        self.assertEqual(self.trechos(refs["resultado"], "ok"), [])
        texto = self.texto(refs["resultado"])
        self.assertIn("Curto demais (8 letras)", texto)  # A dica vem logo abaixo do ✘
        self.assertIn("“Nada” não ajuda", texto)
        self.assertEqual(rc.melhor_nota(s.id), 0)  # Zero também é nota feita
        self.assertEqual(refs["botoes"][s.id].cget("text"), f"{s.titulo}   0")
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 1 de 10    Boas (80+): 0")

    def test_a_nota_pior_nao_derruba_a_melhor_na_janela(self):
        refs = self.abrir()
        s = self.escrever_o_modelo(refs)
        refs["conferir"]()
        self.escrever(refs, {"titulo": "Problema", "descricao": "x"})
        refs["conferir"]()
        self.assertEqual(self.nome_da_nota(refs), "Nota 0 de 100")
        self.assertEqual(refs["melhor"].cget("text"), "Sua melhor nota nesta situação: 100 de 100.")
        self.assertEqual(rc.melhor_nota(s.id), 100)
        self.assertEqual(refs["botoes"][s.id].cget("text"), f"{s.titulo}   ✔ 100")

    def test_se_o_banco_falhar_o_resultado_aparece_e_so_a_nota_nao_fica_guardada(self):
        refs = self.abrir()
        s = self.escrever_o_modelo(refs)
        with mock.patch.object(rc, "registrar", side_effect=RuntimeError("banco ocupado")), mock.patch.object(rc_gui, "print_log") as log:
            r = refs["conferir"]()
        self.assertEqual(r.nota, 100)
        self.assertEqual(self.nome_da_nota(refs), "Nota 100 de 100")
        self.assertIn("Não consegui guardar a nota agora", refs["melhor"].cget("text"))
        self.assertEqual(refs["botoes"][s.id].cget("text"), f"{s.titulo}   —")
        self.assertEqual(log.call_count, 1)
        self.assertNotIn(s.modelo.titulo, str(log.call_args))  # O que você escreveu nem vai para o registro do app

    def test_nada_do_que_foi_escrito_vai_para_o_banco_so_a_nota(self):
        refs = self.abrir()
        s = rc.situacao(refs["estado"]["id"])
        self.escrever(refs, {chave: f"SEGREDO-ZEBRA-4242 {chave}" for chave in rc.CAMPOS}, "Incidente", "P3")
        r = refs["conferir"]()
        with cand_db._conexao() as con:
            meta = {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta")}
        self.assertNotIn("ZEBRA", " ".join(f"{k}={v}" for k, v in meta.items()))
        self.assertEqual({k: v for k, v in meta.items() if k.startswith("redacao_chamado")}, {f"redacao_chamado:{s.id}": str(r.nota)})

    def test_ctrl_enter_confere_e_nao_deixa_quebrar_a_linha(self):
        refs = self.abrir()
        self.escrever_o_modelo(refs)
        self.assertTrue(refs["entrada_titulo"]._entry.bind("<Control-Return>"))  # O atalho está ligado ao título e a cada caixa de texto
        for caixa in refs["caixas"].values():
            self.assertTrue(caixa._textbox.bind("<Control-Return>"))
        self.assertEqual(refs["atalho_conferir"](), "break")  # Sem o "break" o Tk ainda quebraria a linha na caixa
        self.assertEqual(self.nome_da_nota(refs), "Nota 100 de 100")

    def test_limpar_apaga_o_que_foi_escrito_e_escolhido_e_o_resultado_mas_nao_a_nota(self):
        refs = self.abrir()
        s = self.escrever_o_modelo(refs)
        refs["conferir"]()
        refs["botao_limpar"].invoke()
        self.assertEqual(refs["entrada_titulo"].get(), "")
        for caixa in (*refs["caixas"].values(), refs["resultado"], refs["seu_chamado"], refs["modelo_certo"]):
            self.assertEqual(self.texto(caixa), "")
        self.assertEqual((refs["tipo"].get(), refs["prioridade"].get()), ("", ""))
        self.assertEqual(refs["abas"].get(), "Escrever")
        self.assertEqual(self.nome_da_nota(refs), "Confira o seu chamado para ver a nota.")
        self.assertEqual(refs["estado"]["id"], s.id)  # Continua na mesma situação
        self.assertEqual(rc.melhor_nota(s.id), 100)  # A melhor nota fica

    # --- O modelo e os botões de copiar ---
    def test_o_modelo_aparece_so_depois_da_conferencia_ao_lado_do_chamado_escrito(self):
        refs = self.abrir()
        s = rc.situacao(refs["estado"]["id"])
        self.assertEqual((self.texto(refs["seu_chamado"]), self.texto(refs["modelo_certo"])), ("", ""))
        escrito = {"titulo": "Impressora parada", "proximo": "Trocar o cabo."}
        self.escrever(refs, escrito, "Incidente", "P2")
        refs["conferir"]()
        self.assertEqual(self.texto(refs["seu_chamado"]), rc.texto_do_chamado(escrito, "Incidente", "P2").strip())
        self.assertEqual(self.texto(refs["modelo_certo"]), rc.texto_do_modelo(s.id).strip())
        self.assertIn("(em branco)", self.texto(refs["seu_chamado"]))  # O que você deixou sem escrever aparece como em branco

    def test_os_botoes_de_copiar_levam_o_texto_certo_para_a_area_de_transferencia(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        refs["botao_copiar_branco"].invoke()
        anexar.assert_called_once_with(rc.MODELO_EM_BRANCO)
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Copiado")
        anexar.reset_mock()
        refs["botao_copiar_modelo"].invoke()  # Ainda não conferiu: não há chamado-modelo para copiar
        anexar.assert_not_called()
        self.assertIn("Confira o seu chamado primeiro", refs["aviso_copia"].cget("text"))
        s = self.escrever_o_modelo(refs)
        refs["conferir"]()
        self.assertEqual(refs["aviso_copia"].cget("text"), "")  # O aviso antigo some quando você confere de novo
        refs["botao_copiar_modelo"].invoke()
        anexar.assert_called_once_with(rc.texto_do_modelo(s.id))
        anexar.reset_mock()
        refs["botao_copiar_branco2"].invoke()
        anexar.assert_called_once_with(rc.MODELO_EM_BRANCO)
        self.assertTrue(limpar.called)

    # --- Como classificar ---
    def test_a_aba_como_classificar_tem_o_guia_a_matriz_e_o_aviso_dos_limites(self):
        refs = self.abrir()
        guia = self.texto(refs["guia"])
        for nome, texto in rc.GUIA:
            self.assertIn(nome, guia)
            self.assertIn(texto, guia)
        tabela = refs["tabela"]
        linhas = [tuple(str(v) for v in tabela.item(i, "values")) for i in tabela.get_children()]
        self.assertEqual(linhas, [tuple(l) for l in rc.linhas_da_matriz()])
        rotulos = [w.cget("text") for w in refs["abas"].tab("Como classificar").winfo_children() if isinstance(w, ctk.CTkLabel)]
        self.assertIn(rc.AVISO, rotulos)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def tela(self, acao="abrir", dados=None, campos=None):
        """A tela como a página do celular a receberia: depois da conferência do motor (limite de blocos, ações e nomes de campo)."""
        if acao == "abrir":
            return celular.validar(celular_chamado.abrir())
        return celular.validar(celular_chamado.agir(acao, dados or {}, campos or {}))

    def itens(self, tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))

    def valores(self, tela):
        return {b["nome"]: b["valor"] for b in tela["blocos"] if b["t"] == "campo"}

    def avisos(self, tela):
        return [(b["texto"], b["ok"]) for b in tela["blocos"] if b["t"] == "aviso"]

    def copias(self, tela):
        return {b["rotulo"]: b["texto"] for b in tela["blocos"] if b["t"] == "copiar"}

    def item(self, tela, rotulo):
        achados = [i for i in self.itens(tela) if i["rotulo"] == rotulo]
        self.assertEqual(len(achados), 1, rotulo)
        return achados[0]

    def tocar(self, tela, rotulo, campos=None):
        """Toca num botão da tela: manda a ação e os dados dele, com o que estiver escrito nos campos (como a página faz)."""
        i = self.item(tela, rotulo)
        return self.tela(i["acao"], i["dados"], campos or {chave: valor for chave, valor in self.valores(tela).items()})

    def escolhidos(self, tela):
        return [i["rotulo"][2:] for i in self.itens(tela) if i["rotulo"].startswith("● ")]

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith("redacao_chamado")}

    def test_identidade_e_resumo_da_funcao(self):
        self.assertEqual(celular_chamado.ID, "chamado")
        self.assertRegex(celular_chamado.ID, r"^[a-z0-9_]+$")
        self.assertEqual(celular_chamado.TITULO, "🎫 Escrever um bom chamado")
        self.assertGreaterEqual(len(celular_chamado.RESUMO), 25)
        self.assertNotIn("Novo na", celular_chamado.RESUMO + celular_chamado.TITULO)
        self.assertEqual(celular_chamado.abrir()["titulo"], celular_chamado.TITULO)

    def test_a_lista_mostra_as_dez_situacoes_com_a_melhor_nota_e_os_limites(self):
        tela = self.tela()
        situacoes = [i for i in self.itens(tela) if i["acao"] == "situacao"]
        self.assertEqual([(i["rotulo"], i["dados"]) for i in situacoes], [(s.titulo, {"s": s.id}) for s in rc.SITUACOES])
        self.assertEqual({i["detalhe"] for i in situacoes}, {"Ainda não feita"})
        self.assertIn("0 de 10 situações com nota; 0 com nota 80 ou mais.", self.textos(tela))
        self.assertIn(rc.AVISO, self.textos(tela))  # A tela diz o que não foi conferido
        self.assertEqual(self.copias(tela), {"📋 Copiar modelo em branco": rc.MODELO_EM_BRANCO})
        guia = [b for b in tela["blocos"] if b["t"] == "botao"]
        self.assertEqual([(b["acao"], b["dados"]) for b in guia], [("guia", {})])
        rc.registrar("vpn", 70)
        rc.registrar("wifi", 95)
        nova = self.tela()
        detalhes = {i["dados"]["s"]: i["detalhe"] for i in self.itens(nova) if i["acao"] == "situacao"}
        self.assertEqual((detalhes["vpn"], detalhes["wifi"], detalhes["email"]), ("Melhor nota: 70 de 100", "Melhor nota: 95 de 100", "Ainda não feita"))
        self.assertIn("2 de 10 situações com nota; 1 com nota 80 ou mais.", self.textos(nova))

    def test_abrir_a_situacao_mostra_o_relato_e_cinco_campos_vazios(self):
        s = rc.situacao("vpn")
        tela = self.tela("situacao", {"s": "vpn"}, {"titulo": "texto que sobrou da tela anterior"})
        texto = self.textos(tela)
        self.assertIn(s.usuario, texto)
        for fato in s.viu:
            self.assertIn("• " + fato, texto)
        self.assertEqual(self.valores(tela), {chave: "" for chave in rc.CAMPOS})  # Entra limpa, mesmo que a tela anterior tivesse texto
        self.assertEqual([b["nome"] for b in tela["blocos"] if b["t"] == "campo"], list(rc.CAMPOS))
        self.assertFalse(tela["manter"])  # Tela nova: a página volta para o começo
        rotulos = [i["rotulo"] for i in self.itens(tela)]
        for esperado in ("○ Incidente", "○ Requisição", "○ P1", "○ P2", "○ P3", "○ P4", "✔ Conferir", "🗑 Limpar"):
            self.assertIn(esperado, rotulos)
        self.assertEqual(self.item(tela, "✔ Conferir")["dados"], {"s": "vpn", "ti": "", "pr": ""})
        voltar = [b for b in tela["blocos"] if b["t"] == "botao"]
        self.assertEqual([(b["rotulo"], b["acao"]) for b in voltar], [("← Situações", "abrir")])  # "abrir" é a ação que a página trata como voltar à lista

    def test_escolher_o_tipo_e_a_prioridade_marca_a_escolha_e_devolve_o_texto_digitado(self):
        digitado = {"titulo": "VPN cai a cada 10 minutos", "descricao": "Começou ontem.\nSegunda linha com “aspas” e acentuação", "tentado": "", "impacto": "x", "proximo": ""}
        tela = self.tela("situacao", {"s": "vpn"})
        passo1 = self.tocar(tela, "○ Incidente", digitado)
        self.assertTrue(passo1["manter"])  # O resultado aparece embaixo do que você tocou: a página não pula
        self.assertEqual(self.valores(passo1), digitado)  # O texto volta igualzinho (a tela é redesenhada)
        self.assertEqual(self.escolhidos(passo1), ["Incidente"])
        passo2 = self.tocar(passo1, "○ P3", digitado)
        self.assertEqual(self.escolhidos(passo2), ["Incidente", "P3"])  # O tipo escolhido antes continua marcado
        passo3 = self.tocar(passo2, "○ Requisição", digitado)
        self.assertEqual(self.escolhidos(passo3), ["Requisição", "P3"])  # Trocar o tipo não perde a prioridade
        self.assertEqual(self.item(passo3, "✔ Conferir")["dados"], {"s": "vpn", "ti": "Requisição", "pr": "P3"})
        self.assertEqual(self.valores(passo3), digitado)
        self.assertEqual(self.meta(), {})  # Escolher não grava nada

    def test_conferir_mostra_nota_conta_oito_itens_e_o_modelo_na_mesma_tela(self):
        s = rc.situacao("vpn")
        tela = self.tela("conferir", {"s": "vpn", "ti": s.tipo, "pr": s.prioridade}, s.modelo._asdict())
        texto = self.textos(tela)
        self.assertTrue(tela["manter"])
        self.assertIn("Nota 100 de 100", texto)
        self.assertIn("= 100 de 100.", texto)
        self.assertIn("Sua melhor nota nesta situação: 100 de 100.", texto)
        self.assertEqual(len(self.avisos(tela)), 8)
        self.assertTrue(all(ok and linha.startswith("✔") for linha, ok in self.avisos(tela)))
        self.assertEqual(self.valores(tela), s.modelo._asdict())  # Os campos continuam com o que foi escrito
        self.assertEqual(self.copias(tela), {"📋 Copiar o chamado-modelo": rc.texto_do_modelo("vpn"), "📋 Copiar modelo em branco": rc.MODELO_EM_BRANCO})
        self.assertIn(rc.texto_do_modelo("vpn"), texto)
        self.assertEqual(self.meta(), {"redacao_chamado:vpn": "100"})
        self.assertLessEqual(len(tela["blocos"]), 50)  # Longe do limite de 80 blocos

    def test_conferir_um_chamado_ruim_mostra_xis_e_a_dica_de_cada_item(self):
        tela = self.tela("conferir", {"s": "vpn"}, {"titulo": "Problema", "descricao": "Não funciona", "tentado": "nada"})
        avisos = self.avisos(tela)
        self.assertEqual(len(avisos), 8)
        self.assertEqual([ok for _, ok in avisos], [False] * 8)
        self.assertTrue(avisos[0][0].startswith("✘ Título (0 de 20): Curto demais"))
        self.assertIn("“Nada” não ajuda", avisos[2][0])
        self.assertIn("Nota 0 de 100", self.textos(tela))
        self.assertEqual(self.escolhidos(tela), [])
        self.assertEqual(self.meta(), {"redacao_chamado:vpn": "0"})

    def test_a_conferencia_do_celular_e_a_mesma_da_janela(self):
        campos = {"titulo": "VPN cai a cada 10 minutos para o time comercial", "descricao": "Começou ontem e atinge 6 pessoas.", "tentado": "Reiniciei o cliente da VPN.",
                  "impacto": "6 pessoas, até as 14h de hoje.", "proximo": "Vou abrir o log hoje."}
        r = rc.conferir("vpn", campos, "Incidente", "P3")
        tela = self.tela("conferir", {"s": "vpn", "ti": "Incidente", "pr": "P3"}, campos)
        self.assertIn(f"Nota {r.nota} de 100", self.textos(tela))
        self.assertEqual([linha for linha, _ in self.avisos(tela)], [rc.linha_do_item(i) for i in r.itens])
        self.assertEqual(rc.melhor_nota("vpn"), r.nota)

    def test_nada_escrito_volta_a_mesma_tela_com_o_aviso_e_a_escolha_de_tipo(self):
        with self.assertRaises(rc.ErroChamado) as erro:
            rc.conferir("vpn", {})
        for campos in ({}, {"titulo": "   ", "descricao": "\n"}):
            tela = self.tela("conferir", {"s": "vpn", "ti": "Incidente", "pr": ""}, campos)
            self.assertEqual(self.avisos(tela), [(str(erro.exception), False)])
            self.assertTrue(tela["manter"])
            self.assertEqual(self.escolhidos(tela), ["Incidente"])  # O que você já escolheu não se perde
            self.assertNotIn("Nota ", self.textos(tela))
        self.assertEqual(self.meta(), {})

    def test_o_celular_so_grava_a_melhor_nota_e_so_ao_conferir(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            self.tela()
            self.tela("guia")
            self.tela("situacao", {"s": "vpn"})
            self.tela("escolher", {"s": "vpn", "ti": "Incidente", "pr": "P1"}, {"titulo": "x"})
            self.tela("conferir", {"s": "vpn"}, {})  # Sem nada escrito: não há nota para guardar
            self.tela("qualquer_coisa", {}, {})
        segredo = "SEGREDO-ZEBRA-4242"
        r = rc.conferir("vpn", {chave: f"{segredo} {chave}" for chave in rc.CAMPOS}, "Incidente", "P3")
        self.tela("conferir", {"s": "vpn", "ti": "Incidente", "pr": "P3"}, {chave: f"{segredo} {chave}" for chave in rc.CAMPOS})
        self.assertEqual(self.meta(), {"redacao_chamado:vpn": str(r.nota)})
        with cand_db._conexao() as con:
            self.assertNotIn("ZEBRA", " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta")))

    def test_se_o_banco_falhar_o_resultado_aparece_mesmo_assim(self):
        s = rc.situacao("vpn")
        with mock.patch.object(rc, "registrar", side_effect=RuntimeError("banco ocupado")):
            tela = self.tela("conferir", {"s": "vpn", "ti": s.tipo, "pr": s.prioridade}, s.modelo._asdict())
        self.assertIn("Nota 100 de 100", self.textos(tela))
        self.assertIn("Não consegui guardar a nota agora", self.textos(tela))

    def test_dados_que_nao_servem_dao_erro_e_nao_gravam_nada(self):
        ruins = ({}, {"s": None}, {"s": 5}, {"s": ["vpn"]}, {"s": "nao_existe"}, {"s": "VPN"})
        for acao in ("situacao", "escolher", "conferir"):
            for dados in ruins:
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    celular_chamado.agir(acao, dados, {"titulo": "VPN cai a cada 10 minutos"})
        for acao in ("escolher", "conferir"):
            for dados in ({"s": "vpn", "ti": "Problema"}, {"s": "vpn", "ti": "incidente"}, {"s": "vpn", "pr": "P9"}, {"s": "vpn", "pr": 1}, {"s": "vpn", "ti": ["Incidente"]},
                          {"s": "vpn", "pr": {"P1": 1}}, {"s": "vpn", "ti": "Requisição", "pr": "p1"}):
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    celular_chamado.agir(acao, dados, {"titulo": "VPN cai a cada 10 minutos"})
        self.assertEqual(self.meta(), {})

    def test_texto_enorme_ou_que_nao_e_texto_nao_derruba_a_tela(self):
        enorme = {chave: "A" * 6000 for chave in rc.CAMPOS}
        tela = self.tela("conferir", {"s": "vpn", "ti": "Incidente", "pr": "P3"}, enorme)
        self.assertTrue(all(len(v) <= celular.MAX_TEXTO for v in self.valores(tela).values()))
        torto = {"titulo": 5, "descricao": None, "tentado": ["x"], "impacto": {"a": 1}, "proximo": "Vou analisar hoje."}
        tela = self.tela("conferir", {"s": "vpn"}, torto)
        self.assertEqual(self.valores(tela), {"titulo": "", "descricao": "", "tentado": "", "impacto": "", "proximo": "Vou analisar hoje."})
        self.assertIn("Nota ", self.textos(tela))
        for acao in ("situacao", "escolher", "conferir"):
            self.assertLessEqual(len(self.tela(acao, {"s": "vpn"}, enorme)["blocos"]), celular.MAX_BLOCOS)

    def test_voltar_o_guia_e_a_acao_desconhecida(self):
        lista = self.tela()
        self.assertEqual(self.tela("qualquer_coisa", {}, {}), lista)  # Ação que o módulo não conhece: volta para a lista
        guia = self.tela("guia")
        self.assertFalse(guia["manter"])
        textos = self.textos(guia)
        for nome, texto in rc.GUIA:
            self.assertIn(nome, textos)
            self.assertIn(texto, textos)
        tabela = [b for b in guia["blocos"] if b["t"] == "tabela"]
        self.assertEqual(len(tabela), 1)
        self.assertEqual(tabela[0]["colunas"], list(rc.CABECALHO_DA_MATRIZ))
        self.assertEqual(tabela[0]["linhas"], [list(l) for l in rc.linhas_da_matriz()])
        self.assertIn(rc.AVISO, textos)
        self.assertEqual([(b["rotulo"], b["acao"]) for b in guia["blocos"] if b["t"] == "botao"], [("← Situações", "abrir")])

    def test_so_a_tela_nova_volta_para_o_topo_e_o_resto_fica_na_altura_do_toque(self):
        self.assertFalse(self.tela()["manter"])
        self.assertFalse(self.tela("situacao", {"s": "vpn"})["manter"])
        self.assertTrue(self.tela("escolher", {"s": "vpn", "ti": "Incidente"}, {})["manter"])
        self.assertTrue(self.tela("conferir", {"s": "vpn"}, {})["manter"])
        self.assertTrue(self.tela("conferir", {"s": "vpn"}, {"titulo": "VPN cai a cada 10 minutos"})["manter"])

    def test_cada_situacao_abre_e_confere_o_proprio_modelo_com_nota_cem(self):
        for s in rc.SITUACOES:
            self.assertIn(s.usuario, self.textos(self.tela("situacao", {"s": s.id})))
            tela = self.tela("conferir", {"s": s.id, "ti": s.tipo, "pr": s.prioridade}, s.modelo._asdict())
            self.assertIn("Nota 100 de 100", self.textos(tela), s.id)

    def test_pelo_motor_do_celular_a_funcao_abre_age_e_recusa_acao_ruim(self):
        s = rc.situacao("vpn")
        with mock.patch.object(celular, "ADAPTADORES", ("celular_chamado",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["chamado"])
            self.assertIn(celular_chamado.TITULO, [i["rotulo"] for b in celular.agir("")["blocos"] if b["t"] == "opcoes" for i in b["itens"]])
            self.assertEqual(celular.agir("chamado")["titulo"], celular_chamado.TITULO)
            self.assertIn(s.usuario, self.textos(celular.agir("chamado", "situacao", {"s": "vpn"}, {})))
            tela = celular.agir("chamado", "conferir", {"s": "vpn", "ti": s.tipo, "pr": s.prioridade}, s.modelo._asdict())
            self.assertIn("Nota 100 de 100", self.textos(tela))
            with self.assertRaises(ValueError):
                celular.agir("chamado", "Ação Ruim", {}, {})
            with self.assertRaises(ValueError):
                celular.agir("chamado", "situacao", {"s": "nao_existe"}, {})
        celular._cache["modulos"] = None  # Volta a carregar a lista de verdade na próxima


if __name__ == "__main__":
    unittest.main()
