"""Diagnóstico passo a passo: as 10 árvores de casos (todo caminho chega a um fim com as 5 partes, sem passo solto nem volta no caminho, do mais simples ao mais profundo e
sem mandar fazer o que não se deve), o modo Explorar, o modo Treinar (opção certa, ordem embaralhada pela semente, nota), a melhor nota no banco, a página do celular (o estado
viaja nos botões e o que vem de fora não é de confiança) e a janela escondida. Tudo local: pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import importlib
import inspect
import os
import re
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_diagnostico as celular_diag
import modules.celular_telas as celular
import modules.diagnostico_guiado as diag
import modules.diagnostico_guiado_gui as diag_gui
import modules.ui_tema as tema

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_DOS_MODULOS = os.path.join(RAIZ, "modules")
ARQUIVOS = ("modules/diagnostico_guiado.py", "modules/diagnostico_guiado_gui.py", "modules/celular_diagnostico.py", "tests/test_diagnostico_guiado.py")
IDS = [c["id"] for c in diag.CASOS]
# O gabarito: caminho escolhido (a posição de cada resultado) -> o fim que ele tem de alcançar. Se o conteúdo mudar de propósito, mude aqui junto.
CAMINHOS_CONHECIDOS = (("sem_internet", [1], "f_rede_toda"), ("sem_internet", [2], "f_um_site"), ("sem_internet", [0, 0], "f_cabo"), ("sem_internet", [0, 1, 0], "f_reinicio"),
                       ("sem_internet", [0, 1, 1, 0], "f_rede_do_pc"), ("sem_internet", [0, 1, 1, 1, 0], "f_dns"), ("sem_internet", [0, 1, 1, 1, 1], "f_rede_do_pc"),
                       ("impressora", [0], "f_fisico"), ("impressora", [1, 0], "f_escolha"), ("impressora", [2, 0], "f_reinicio_impressora"),
                       ("senha", [1], "f_sem_identidade"), ("senha", [0, 2], "f_senha_vencida"), ("senha", [0, 0, 0], "f_digitacao"), ("senha", [0, 1, 1], "f_suspeita"),
                       ("senha", [0, 1, 0, 0], "f_resolvido_senha"), ("email", [0, 0], "f_anexo"), ("email", [1, 0], "f_spam"), ("email", [1, 2, 0], "f_anexo"),
                       ("tela_azul", [0, 0], "f_mudanca"), ("pasta_de_rede", [1, 1, 0], "f_reconectou"), ("pasta_de_rede", [1, 1, 1, 0], "f_remapear"),
                       ("vpn", [0], "f_internet_casa"), ("vpn", [1, 0], "f_voltou"), ("vpn", [1, 1], "f_conta"))


def caminhos(caso_id):
    """Todos os caminhos de um caso, do primeiro passo até um fim: [(posições escolhidas, id do fim)]. Caminho mais comprido que o número de passos é volta no caminho."""
    c = diag.caso(caso_id)
    achados = []

    def andar(passo_id, feitos):
        assert len(feitos) <= len(c["passos"]), f"{caso_id}: o caminho {feitos} dá voltas"
        for i, saida in enumerate(c["passos"][passo_id]["saidas"]):
            if saida["vai"] in c["passos"]:
                andar(saida["vai"], feitos + [i])
            else:
                achados.append((feitos + [i], saida["vai"]))
    andar(diag.PRIMEIRO_PASSO, [])
    return achados


def textos_do_caso(c):
    """Todo texto escrito num caso, para as regras que valem para tudo."""
    achados = [c["titulo"], c["sintoma"]] + [t for par in c["erradas"] for t in par]
    for p in c["passos"].values():
        achados += [p["texto"], p["porque"]] + [s["texto"] for s in p["saidas"]]
    for f in c["fins"].values():
        achados += [f[chave] for chave, _ in diag.PARTES_DO_FIM]
    return achados


def blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def botoes(tela):
    """Todo botão da tela, na ordem em que aparece: as opções (dentro dos blocos de opções) e os botões soltos."""
    achados = []
    for b in tela["blocos"]:
        achados += b["itens"] if b["t"] == "opcoes" else [b] if b["t"] == "botao" else []
    return achados


def todo_texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))


def tocar(botao):
    """O toque num botão, como o motor do celular faz: 'abrir' volta à tela inicial e o resto passa por agir(). A tela que volta já foi conferida."""
    if botao["acao"] == "abrir":
        return celular.validar(celular_diag.abrir())
    return celular.validar(celular_diag.agir(botao["acao"], botao["dados"], {}))


class TestConteudo(unittest.TestCase):
    def test_dez_casos_diferentes_com_id_titulo_e_sintoma_proprios(self):
        self.assertEqual(len(diag.CASOS), 10)
        for campo in ("id", "titulo", "sintoma"):
            self.assertEqual(len({c[campo] for c in diag.CASOS}), 10, campo)
        self.assertEqual(len({c["titulo"].split()[0] for c in diag.CASOS}), 10)  # Um emoji para cada caso
        for c in diag.CASOS:
            self.assertRegex(c["id"], r"^[a-z0-9_]{3,20}$")  # O id viaja nos botões do celular
            self.assertGreater(len(c["sintoma"]), 80, c["id"])

    def test_cada_arvore_tem_de_4_a_7_passos_de_2_a_3_resultados_e_destinos_que_existem(self):
        for c in diag.CASOS:
            passos, fins = c["passos"], c["fins"]
            self.assertTrue(4 <= len(passos) <= 7, c["id"])
            self.assertIn(diag.PRIMEIRO_PASSO, passos)
            self.assertFalse(set(passos) & set(fins), c["id"])
            for chave, p in passos.items():
                self.assertEqual((p["id"], chave[0]), (chave, "p"))
                self.assertTrue(p["texto"] and p["porque"], (c["id"], chave))
                self.assertIn(len(p["saidas"]), (2, 3), (c["id"], chave))
                destinos = [s["vai"] for s in p["saidas"]]
                self.assertEqual(len(set(destinos)), len(destinos), (c["id"], chave))  # Resultados diferentes levam a lugares diferentes
                for s in p["saidas"]:
                    self.assertTrue(s["texto"], (c["id"], chave))
                    self.assertTrue(s["vai"] in passos or s["vai"] in fins, (c["id"], chave, s["vai"]))
            for chave, f in fins.items():
                self.assertEqual((f["id"], chave[:2]), (chave, "f_"))

    def test_nenhum_passo_nem_fim_solto_nenhum_caminho_da_voltas_e_todo_caminho_chega_a_um_fim(self):
        for c in diag.CASOS:
            vistos, fins_vistos, pilha = set(), set(), []

            def visitar(passo_id):
                self.assertNotIn(passo_id, pilha, f"{c['id']}: volta no caminho {pilha + [passo_id]}")  # Voltar a um passo que já está no caminho é ciclo
                vistos.add(passo_id)
                pilha.append(passo_id)
                for s in c["passos"][passo_id]["saidas"]:
                    if s["vai"] in c["passos"]:
                        visitar(s["vai"])
                    else:
                        fins_vistos.add(s["vai"])
                pilha.pop()
            visitar(diag.PRIMEIRO_PASSO)
            self.assertEqual(vistos, set(c["passos"]), f"{c['id']}: passo que ninguém alcança")
            self.assertEqual(fins_vistos, set(c["fins"]), f"{c['id']}: fim que ninguém alcança")
            for caminho, fim in caminhos(c["id"]):
                self.assertIn(fim, c["fins"])
                self.assertLessEqual(len(caminho), len(c["passos"]))
                self.assertEqual(diag.seguir(c["id"], caminho)["fim"]["id"], fim)  # A lógica de seguir() anda como a árvore escrita

    def test_todo_fim_tem_as_5_partes_escritas_e_diferentes_entre_si(self):
        partes = [chave for chave, _ in diag.PARTES_DO_FIM]
        self.assertEqual(partes, ["causa", "fazer", "dizer", "registrar", "escalar"])
        for c in diag.CASOS:
            for f in c["fins"].values():
                self.assertEqual(set(f), {"id"} | set(partes), (c["id"], f["id"]))
                for chave in partes:
                    self.assertTrue(15 <= len(f[chave]) <= 400, (c["id"], f["id"], chave))
                self.assertEqual(len({f[chave] for chave in partes}), len(partes), (c["id"], f["id"]))
                self.assertRegex(f["escalar"], r"(?i)escal|N2|segurança", (c["id"], f["id"]))  # Diz quando escalar, ou que não precisa
                self.assertIsNone(re.search(r"\bDNS\b|\bping\b|ipconfig|\bdriver\b|\bcache\b|\bIP\b", f["dizer"]), (c["id"], f["id"]))  # O que se diz ao usuário não tem jargão

    def test_do_simples_ao_profundo_o_nivel_nunca_desce_e_mexer_so_depois_do_aviso(self):
        for c in diag.CASOS:
            passos = c["passos"]
            self.assertEqual(passos[diag.PRIMEIRO_PASSO]["nivel"], 1, c["id"])
            self.assertGreaterEqual(max(p["nivel"] for p in passos.values()), 2, c["id"])
            for p in passos.values():
                self.assertIn(p["nivel"], diag.NIVEIS)
                if p["nivel"] == 3:
                    self.assertTrue(p["texto"].startswith("Com "), (c["id"], p["id"]))  # "Com o OK dele...", "Com o aviso a ela...": avisar antes de mexer
                for s in p["saidas"]:
                    if s["vai"] in passos:
                        self.assertGreaterEqual(passos[s["vai"]]["nivel"], p["nivel"], (c["id"], p["id"], s["vai"]))

    def test_nenhum_passo_manda_apagar_formatar_desligar_protecao_ou_pedir_senha(self):
        proibido = re.compile(r"(?i)\bformat|reinstale o sistema|desative o (antiv|firewall)|desligue o (antiv|firewall)|apague|exclua|delete|pe[çc]a a senha|anote a senha|informe a senha|passe a senha")
        for c in diag.CASOS:
            frases = [p["texto"] for p in c["passos"].values()] + [s["texto"] for p in c["passos"].values() for s in p["saidas"]] + [diag.opcoes(c["id"])[diag.MELHOR][0]]
            for frase in frases:
                self.assertIsNone(proibido.search(frase), (c["id"], frase))

    def test_nenhum_chamado_guarda_senha(self):
        for c in diag.CASOS:
            for f in c["fins"].values():
                if "senha" in f["registrar"].lower():
                    self.assertRegex(f["registrar"], r"(?i)nunca|nenhuma|sem a senha|sem anotar", (c["id"], f["id"]))

    def test_o_treino_tem_a_certa_igual_ao_primeiro_passo_e_duas_erradas_diferentes(self):
        for c in diag.CASOS:
            lista = diag.opcoes(c["id"])
            primeiro = c["passos"][diag.PRIMEIRO_PASSO]
            self.assertEqual(len(lista), diag.OPCOES)
            self.assertEqual(lista[diag.MELHOR], (primeiro["texto"], primeiro["porque"]))
            self.assertEqual(len({texto for texto, _ in lista}), diag.OPCOES, c["id"])
            for texto, porque in lista:
                self.assertTrue(texto and len(texto) <= 95 and len(porque) >= 60, (c["id"], texto))  # Cada opção é um botão de uma linha, e o porquê ensina
            for p in c["passos"].values():
                for s in p["saidas"]:
                    self.assertLessEqual(len(s["texto"]), 95, (c["id"], s["texto"]))

    def test_exemplos_inventados_sem_marca_sem_contato_e_sem_numero_comprido(self):
        marcas = re.compile(r"(?i)windows|microsoft|google|outlook|gmail|chrome|cisco|epson|dell|lenovo|samsung|apple|android|linux|excel|zoom|whatsapp|linkedin")
        for c in diag.CASOS:
            for texto in textos_do_caso(c):
                self.assertIsNone(marcas.search(texto), (c["id"], texto))
                self.assertIsNone(re.search(r"@|https?:|www\.|\d{5,}|\b\d+\.\d+\.\d+", texto), (c["id"], texto))  # Nem e-mail, nem site, nem telefone, nem IP

    def test_a_tela_diz_que_os_casos_sao_de_memoria_e_que_cada_empresa_tem_o_seu_procedimento(self):
        for parte in ("inventados", "memória", "cada empresa", "nunca executa"):
            self.assertIn(parte, diag.AVISO)
        for parte in ("inventado", "memória", "empresa", "procedimento"):  # O lembrete que acompanha a resposta de cada fim
            self.assertIn(parte, diag.LEMBRETE)
        for parte in ("N1", "N2", "o que você faz"):
            self.assertIn(parte, diag.INTRO)


class TestExplorar(unittest.TestCase):
    def test_os_caminhos_conhecidos_chegam_ao_fim_certo(self):
        for caso_id, caminho, fim in CAMINHOS_CONHECIDOS:
            with self.subTest(caso=caso_id, caminho=caminho):
                posicao = diag.seguir(caso_id, caminho)
                self.assertEqual((posicao["fim"]["id"], posicao["passo"], len(posicao["feitos"])), (fim, None, len(caminho)))

    def test_seguir_do_comeco_mostra_o_primeiro_passo_e_cada_resultado_leva_ao_proximo(self):
        comeco = diag.seguir("sem_internet", [])
        self.assertEqual((comeco["feitos"], comeco["fim"], comeco["passo"]["id"]), ([], None, "p1"))
        self.assertEqual(comeco["caso"]["id"], "sem_internet")
        meio = diag.seguir("sem_internet", [0, 1])
        self.assertEqual((meio["passo"]["id"], meio["fim"], [p["id"] for p, _ in meio["feitos"]]), ("p3", None, ["p1", "p2"]))
        self.assertEqual([s["texto"] for _, s in meio["feitos"]], ["Só o computador dela está sem internet", "Tudo estava conectado e mesmo assim continua sem internet"])
        for c in diag.CASOS:  # Todo pedaço de todo caminho é um lugar válido: ainda há um passo, e só o último dá no fim
            for caminho, fim in caminhos(c["id"]):
                for n in range(len(caminho)):
                    pedaco = diag.seguir(c["id"], caminho[:n])
                    self.assertIsNotNone(pedaco["passo"], (c["id"], caminho, n))
                    self.assertEqual((pedaco["fim"], len(pedaco["feitos"])), (None, n))

    def test_resumo_do_caminho_numera_os_passos(self):
        linhas = diag.resumo_do_caminho(diag.seguir("sem_internet", [0, 0])["feitos"])
        self.assertEqual(len(linhas), 2)
        self.assertTrue(linhas[0].startswith("1. Pergunte se só o computador dela está sem internet") and linhas[0].endswith("→ Só o computador dela está sem internet"))
        self.assertTrue(linhas[1].startswith("2. Peça para ela ver se o cabo de rede") and "→ O cabo estava solto" in linhas[1])
        self.assertEqual(diag.resumo_do_caminho([]), [])

    def test_caminho_que_nao_existe_ou_que_nao_e_lista_e_recusado(self):
        ruins = ([3], [-1], [True], [False], ["0"], [None], [0.0], [[0]], [{"0": 0}], [0, 5], [0, 0, 0], [1, 0], [0] * 6, [0] * 9, "00", "", 0, None, {"0": 1}, {0, 1})
        for caminho in ruins:
            with self.subTest(caminho=caminho), self.assertRaises(ValueError):
                diag.seguir("sem_internet", caminho)
        with self.assertRaises(ValueError):
            diag.seguir("sem_internet", [0, 0, 0])  # Depois de um fim não há mais passo
        self.assertEqual(diag.seguir("sem_internet", (0, 0))["fim"]["id"], "f_cabo")  # Tupla também vale
        for ruim in ("nao_existe", "", None, 7, ["sem_internet"], {"c": 1}, ("a",)):
            with self.subTest(caso=ruim), self.assertRaises(ValueError):
                diag.seguir(ruim, [])
            with self.assertRaises(ValueError):
                diag.caso(ruim)


class TestTreinar(unittest.TestCase):
    def test_responder_certo_errado_e_escolha_impossivel(self):
        for caso_id in IDS:
            lista = diag.opcoes(caso_id)
            for escolha in range(diag.OPCOES):
                acertou, porque = diag.responder(caso_id, escolha)
                self.assertEqual(acertou, escolha == diag.MELHOR, (caso_id, escolha))
                self.assertEqual(porque, lista[escolha][1])
            for ruim in (3, -1, True, False, "0", None, 1.0, [0]):
                with self.assertRaises(ValueError, msg=(caso_id, ruim)):
                    diag.responder(caso_id, ruim)
        with self.assertRaises(ValueError):
            diag.responder("nao_existe", 0)

    def test_a_ordem_das_opcoes_e_embaralhada_pela_semente_e_a_certa_passa_por_todas_as_posicoes(self):
        for caso_id in IDS:
            posicoes_da_certa = set()
            for semente in range(40):
                ordem = diag.ordem_das_opcoes(caso_id, semente)
                self.assertEqual(sorted(ordem), list(range(diag.OPCOES)))
                self.assertEqual(ordem, diag.ordem_das_opcoes(caso_id, semente))  # A mesma semente, a mesma ordem
                posicoes_da_certa.add(ordem.index(diag.MELHOR))
            self.assertEqual(posicoes_da_certa, set(range(diag.OPCOES)), caso_id)  # A certa não fica sempre no mesmo lugar
        with self.assertRaises(ValueError):
            diag.ordem_das_opcoes("nao_existe", 1)

    def test_a_mesma_semente_da_a_mesma_rodada_e_sementes_diferentes_variam(self):
        for semente in range(30):
            rodada = diag.sortear_rodada(semente)
            self.assertEqual(rodada, diag.sortear_rodada(semente))
            self.assertEqual((len(rodada), len(set(rodada))), (diag.RODADA, diag.RODADA))  # Casos diferentes na mesma rodada
            self.assertTrue(set(rodada) <= set(IDS))
        self.assertGreater(len({tuple(diag.sortear_rodada(s)) for s in range(30)}), 15)
        self.assertEqual({i for s in range(60) for i in diag.sortear_rodada(s)}, set(IDS))  # Com o tempo, todos os casos aparecem

    def test_nota_100_com_todas_certas_0_com_todas_erradas_e_a_conta_no_meio(self):
        ids = diag.sortear_rodada(3)
        certas = diag.resultado(ids, [diag.MELHOR] * diag.RODADA)
        self.assertEqual((certas["nota"], certas["certas"], certas["total"], certas["revisar"], certas["acertos"]), (100, 5, 5, [], [True] * 5))
        erradas = diag.resultado(ids, [1, 2, 1, 2, 1])
        self.assertEqual((erradas["nota"], erradas["certas"], erradas["revisar"], erradas["acertos"]), (0, 0, ids, [False] * 5))
        tres = diag.resultado(ids, [0, 1, 0, 2, 0])
        self.assertEqual((tres["nota"], tres["certas"], tres["revisar"], tres["acertos"]), (60, 3, [ids[1], ids[3]], [True, False, True, False, True]))
        self.assertEqual(diag.resultado(ids, [0, 0, 0, 0, 1])["nota"], 80)
        self.assertEqual(diag.resultado(ids[:3], [0, 0, 1])["nota"], 66)  # A conta é inteira, sem casas depois da vírgula
        self.assertEqual(diag.resultado(ids[:1], [0])["nota"], 100)

    def test_rodada_que_nao_bate_com_as_respostas_e_recusada(self):
        ids = diag.sortear_rodada(3)
        for ruins, escolhas in (([], []), (ids, [0] * 4), (ids, [0] * 6), (ids, [0, 0, 0, 0, 3]), (ids, [0, 0, 0, 0, True]), (ids[:4] + ["nao_existe"], [0] * 5), (None, None)):
            with self.subTest(ids=ruins, escolhas=escolhas), self.assertRaises(ValueError):
                diag.resultado(ruins, escolhas)

    def test_marcas_e_frase_do_recorde(self):
        self.assertEqual(diag.texto_das_marcas([True, False, True]), "1 ✔  2 ✘  3 ✔")
        self.assertEqual(diag.frase_do_recorde(None, 60, 60), "Primeira rodada: a nota ficou guardada.")
        self.assertEqual(diag.frase_do_recorde(40, 60, 60), "🏆 Nova melhor nota! (antes: 40 de 100)")
        self.assertEqual(diag.frase_do_recorde(80, 60, 80), "Sua melhor nota continua 80 de 100.")
        self.assertEqual(diag.frase_do_recorde(60, 60, 60), "Sua melhor nota continua 60 de 100.")


class TestMelhorNota(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def guardado(self):
        return cand_db.meta_com_prefixo(diag.PREFIXO)

    def test_sem_rodada_nao_ha_nota_nem_nada_guardado(self):
        self.assertIsNone(diag.melhor_nota())
        self.assertEqual(self.guardado(), [])

    def test_so_a_melhor_nota_fica_e_repetir_nao_muda_nada(self):
        self.assertEqual(diag.registrar_rodada(60), (60, 60))
        self.assertEqual(diag.melhor_nota(), 60)
        self.assertEqual(diag.registrar_rodada(40), (40, 60))  # Nota pior não derruba a melhor
        self.assertEqual(diag.registrar_rodada(100), (100, 100))
        self.assertEqual(diag.registrar_rodada(100), (100, 100))  # O mesmo toque duas vezes
        self.assertEqual(diag.registrar_rodada(0), (0, 100))
        self.assertEqual(self.guardado(), [(diag.PREFIXO + "melhor", "100")])  # Uma anotação só, sem histórico

    def test_nota_que_nao_e_de_0_a_100_e_recusada_sem_gravar(self):
        diag.registrar_rodada(50)
        for ruim in (-1, 101, True, False, "80", 80.5, None, [80]):
            with self.subTest(nota=ruim), self.assertRaises(ValueError):
                diag.registrar_rodada(ruim)
        self.assertEqual(self.guardado(), [(diag.PREFIXO + "melhor", "50")])

    def test_valor_estragado_no_banco_vira_sem_nota_e_a_proxima_rodada_conserta(self):
        for estragado in ("abc", "250", "-3", "4.5", " "):
            cand_db.meta_salvar(diag.PREFIXO + "melhor", estragado)
            self.assertIsNone(diag.melhor_nota(), estragado)
        self.assertEqual(diag.registrar_rodada(50), (50, 50))
        self.assertEqual(diag.melhor_nota(), 50)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def andar(self, tela, caso_id, caminho, fins):
        """Toca em todo resultado de todo passo, a partir da `tela` do `caminho`, e confere cada tela contra a árvore."""
        pos = diag.seguir(caso_id, caminho)
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertEqual(tela["titulo"], pos["caso"]["titulo"])
        texto, secoes = todo_texto(tela), [b["texto"] for b in blocos(tela, "secao")]
        self.assertIn(pos["caso"]["sintoma"], texto)
        for linha in diag.resumo_do_caminho(pos["feitos"]):
            self.assertIn(linha, texto)  # "O que já foi feito"
        rotulos = {b["rotulo"]: b for b in botoes(tela)}
        self.assertEqual(rotulos["← Casos"]["acao"], "abrir")
        if caminho:
            self.assertEqual(rotulos["↩ Voltar um passo"]["dados"], {"c": caso_id, "p": caminho[:-1]})
            self.assertEqual(rotulos["🔁 Recomeçar"]["dados"], {"c": caso_id, "p": []})
        else:
            self.assertNotIn("↩ Voltar um passo", rotulos)
        saidas = [b for b in blocos(tela, "opcoes") if not b["em_linha"]]
        if pos["fim"]:
            self.assertEqual(saidas, [])  # No fim não há mais o que escolher
            for chave, rotulo in diag.PARTES_DO_FIM:
                self.assertIn(rotulo, secoes)
                self.assertIn(pos["fim"][chave], texto)
            self.assertIn(diag.LEMBRETE, texto)  # A resposta vem com o lembrete de que é um exemplo
            fins.add(pos["fim"]["id"])
            return
        passo = pos["passo"]
        self.assertIn(f"Passo {len(caminho) + 1} • {diag.NIVEIS[passo['nivel']]}", secoes)
        self.assertIn(passo["texto"], texto)
        self.assertIn(f"Por quê: {passo['porque']}", texto)
        self.assertEqual(len(saidas), 1)
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"]) for i in saidas[0]["itens"]],
                         [(s["texto"], "caso", {"c": caso_id, "p": caminho + [n]}) for n, s in enumerate(passo["saidas"])])
        for item in saidas[0]["itens"]:
            self.andar(tocar(item), caso_id, item["dados"]["p"], fins)

    def jogar(self, certas, semente=777):
        """Uma rodada inteira pelo celular, tocando sempre na opção certa (certas=True) ou sempre numa errada. Devolve (as telas das respostas, a tela da nota)."""
        ids, respostas, feitas = diag.sortear_rodada(semente), [], []
        tela = tocar({"acao": "pergunta", "dados": {"s": semente, "q": 0, "e": []}})
        for q, caso_id in enumerate(ids):
            itens = blocos(tela, "opcoes")[0]["itens"]
            self.assertIn(f"Pergunta {q + 1} de {diag.RODADA}", todo_texto(tela))
            for i in itens:  # O texto de cada botão é o da opção que ele manda
                self.assertEqual((i["rotulo"], i["acao"], i["dados"]["q"], i["dados"]["e"], i["dados"]["s"]), (diag.opcoes(caso_id)[i["dados"]["o"]][0], "escolher", q, feitas, semente))
            escolhida = next(i for i in itens if (i["dados"]["o"] == diag.MELHOR) == certas)
            if certas:  # O botão certo mostra o primeiro passo da árvore do caso
                self.assertEqual(escolhida["rotulo"], diag.caso(caso_id)["passos"][diag.PRIMEIRO_PASSO]["texto"])
            resposta = tocar(escolhida)
            respostas.append(resposta)
            feitas = feitas + [escolhida["dados"]["o"]]
            seguinte = botoes(resposta)[-1]
            ultima = q == diag.RODADA - 1
            self.assertEqual((seguinte["rotulo"], seguinte["acao"], seguinte["dados"]),
                             ("Ver a nota →", "nota", {"s": semente, "e": feitas}) if ultima else ("Próxima →", "pergunta", {"s": semente, "q": q + 1, "e": feitas}))
            tela = tocar(seguinte)
        return respostas, tela

    def test_o_adaptador_tem_o_que_a_lista_de_funcoes_pede(self):
        for nome in ("ID", "TITULO", "RESUMO", "abrir", "agir"):
            self.assertTrue(hasattr(celular_diag, nome), nome)
        self.assertEqual(celular_diag.ID, "diagnostico")
        self.assertEqual(celular_diag.TITULO, diag_gui.TITULO)
        resumo = celular_diag.RESUMO
        self.assertTrue(resumo.startswith("Pratique") and len(resumo) >= 25 and "\n" not in resumo and len(resumo) <= 300)
        self.assertIsNone(re.search(r"(?i)trei|novo|radar|linkedin", resumo + celular_diag.TITULO + celular_diag.ID))

    def test_a_tela_inicial_tem_o_treino_a_melhor_nota_e_os_10_casos(self):
        tela = celular.validar(celular_diag.abrir())
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        for parte in (diag.INTRO, diag.AVISO, "Você ainda não fez nenhuma rodada."):
            self.assertIn(parte, todo_texto(tela))
        self.assertEqual([(b["acao"], b["dados"]) for b in blocos(tela, "botao")], [("treinar", {})])
        lista = blocos(tela, "opcoes")
        self.assertEqual(len(lista), 1)
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"]) for i in lista[0]["itens"]], [(c["titulo"], "caso", {"c": c["id"], "p": []}) for c in diag.CASOS])
        diag.registrar_rodada(80)
        self.assertIn("Melhor nota: 80 de 100.", todo_texto(celular.validar(celular_diag.abrir())))

    def test_explorar_todos_os_caminhos_de_todos_os_casos_pelo_celular_sem_gravar_nada(self):
        casa = celular.validar(celular_diag.abrir())
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            for c in diag.CASOS:
                fins = set()
                entrada = next(i for i in blocos(casa, "opcoes")[0]["itens"] if i["dados"]["c"] == c["id"])
                self.andar(tocar(entrada), c["id"], [], fins)
                self.assertEqual(fins, set(c["fins"]), c["id"])  # Todo fim da árvore aparece no celular
        self.assertEqual(cand_db.meta_com_prefixo(diag.PREFIXO), [])

    def test_voltar_um_passo_recomecar_e_casos(self):
        funda = celular.validar(celular_diag.agir("caso", {"c": "sem_internet", "p": [0, 1]}, {}))
        rotulos = {b["rotulo"]: b for b in botoes(funda)}
        self.assertEqual(tocar(rotulos["↩ Voltar um passo"]), celular.validar(celular_diag.agir("caso", {"c": "sem_internet", "p": [0]}, {})))
        self.assertEqual(tocar(rotulos["🔁 Recomeçar"]), celular.validar(celular_diag.agir("caso", {"c": "sem_internet", "p": []}, {})))
        self.assertEqual(tocar(rotulos["← Casos"]), celular.validar(celular_diag.abrir()))
        self.assertEqual(celular.validar(celular_diag.agir("caso", {"c": "sem_internet"}, {})), celular.validar(celular_diag.agir("caso", {"c": "sem_internet", "p": []}, {})))

    def test_treinar_comeca_por_uma_semente_e_o_estado_vai_nos_botoes(self):
        with mock.patch.object(celular_diag, "random") as falso:
            falso.randrange.return_value = 4242
            tela = tocar({"acao": "treinar", "dados": {}})
        falso.randrange.assert_called_once_with(celular_diag.MAX_SEMENTE)
        self.assertEqual(tela, celular.validar(celular_diag.agir("pergunta", {"s": 4242, "q": 0, "e": []}, {})))
        caso_id = diag.sortear_rodada(4242)[0]
        c, lista, ordem = diag.caso(caso_id), diag.opcoes(caso_id), diag.ordem_das_opcoes(caso_id, 4242)
        for parte in ("Pergunta 1 de 5", c["titulo"], c["sintoma"], "O que você faz PRIMEIRO?"):
            self.assertIn(parte, todo_texto(tela))
        itens = blocos(tela, "opcoes")[0]["itens"]
        self.assertEqual([i["rotulo"] for i in itens], [lista[o][0] for o in ordem])
        for i in itens:
            self.assertEqual(({k: v for k, v in i["dados"].items() if k != "o"}, i["acao"]), ({"s": 4242, "q": 0, "e": []}, "escolher"))
        self.assertEqual(botoes(tela)[-1]["acao"], "abrir")  # "← Sair da rodada"
        for _ in range(20):  # De verdade, a semente vem do sorteio e cabe no que o celular aceita
            semente = botoes(tocar({"acao": "treinar", "dados": {}}))[0]["dados"]["s"]
            self.assertTrue(0 <= semente < celular_diag.MAX_SEMENTE)

    def test_a_mesma_semente_repete_as_mesmas_telas_e_sementes_diferentes_variam(self):
        for q in range(diag.RODADA):
            dados = {"s": 99, "q": q, "e": [0] * q}
            self.assertEqual(celular_diag.agir("pergunta", dados, {}), celular_diag.agir("pergunta", dados, {}))
        primeiras = [celular_diag.agir("pergunta", {"s": s, "q": 0, "e": []}, {}) for s in range(15)]
        self.assertGreater(len({str(p) for p in primeiras}), 5)

    def test_rodada_toda_certa_da_100(self):
        respostas, nota = self.jogar(True)
        for r in respostas:
            self.assertEqual((r["blocos"][0]["texto"], r["blocos"][0]["ok"]), ("✔ Certo!", True))
            self.assertNotIn("O melhor primeiro passo era", todo_texto(r))
        self.assertEqual((nota["blocos"][0]["texto"], nota["blocos"][0]["ok"]), ("Nota da rodada: 100 de 100", True))
        for parte in ("5 de 5 certas.", "1 ✔  2 ✔  3 ✔  4 ✔  5 ✔", "Primeira rodada: a nota ficou guardada.", "Nenhum erro"):
            self.assertIn(parte, todo_texto(nota))
        self.assertNotIn("O que revisar", todo_texto(nota))
        self.assertEqual([(b["rotulo"], b["acao"]) for b in botoes(nota)], [("🔁 Outra rodada", "treinar"), ("← Início", "abrir")])
        self.assertEqual(diag.melhor_nota(), 100)

    def test_rodada_toda_errada_da_0_mostra_o_melhor_passo_e_manda_revisar_os_5_casos(self):
        semente = 777
        respostas, nota = self.jogar(False, semente)
        ids = diag.sortear_rodada(semente)
        for caso_id, r in zip(ids, respostas):
            self.assertEqual((r["blocos"][0]["texto"], r["blocos"][0]["ok"]), ("✘ Não é o melhor agora.", False))
            melhor, porque = diag.opcoes(caso_id)[diag.MELHOR]
            for parte in ("O melhor primeiro passo era", melhor, porque):
                self.assertIn(parte, todo_texto(r))
        self.assertEqual((nota["blocos"][0]["texto"], nota["blocos"][0]["ok"]), ("Nota da rodada: 0 de 100", False))
        self.assertIn("0 de 5 certas.", todo_texto(nota))
        revisar = blocos(nota, "opcoes")[0]["itens"]
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"], i["detalhe"]) for i in revisar],
                         [(diag.caso(i)["titulo"], "caso", {"c": i, "p": []}, f"O melhor primeiro passo era: {diag.opcoes(i)[diag.MELHOR][0]}") for i in ids])
        self.assertEqual(tocar(revisar[0])["titulo"], diag.caso(ids[0])["titulo"])  # Cada caso errado abre para explorar
        self.assertEqual(diag.melhor_nota(), 0)

    def test_a_melhor_nota_so_sobe_e_tocar_a_nota_de_novo_nao_muda_nada(self):
        self.jogar(True, 5)
        _, nota = self.jogar(False, 6)
        self.assertEqual(diag.melhor_nota(), 100)
        self.assertIn("Sua melhor nota continua 100 de 100.", todo_texto(nota))
        ver = {"acao": "nota", "dados": {"s": 6, "e": [1] * diag.RODADA}}
        tocar(ver)
        tocar(ver)
        self.assertEqual(cand_db.meta_com_prefixo(diag.PREFIXO), [(diag.PREFIXO + "melhor", "100")])

    def test_responder_as_perguntas_sem_chegar_a_nota_nao_grava_nada(self):
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            tocar({"acao": "treinar", "dados": {}})
            for q in range(diag.RODADA - 1):
                tocar({"acao": "escolher", "dados": {"s": 5, "q": q, "e": [1] * q, "o": 0}})
        self.assertIsNone(diag.melhor_nota())

    def test_estado_inventado_ou_adulterado_e_recusado_e_nada_e_gravado(self):
        bom = {"s": 123, "q": 2, "e": [0, 1]}
        caso = {"c": "sem_internet", "p": [0]}
        ruins = {"caso": [{}, {"c": "nao_existe", "p": []}, {"c": ["sem_internet"], "p": []}, {"c": None}, {"c": 7}, {"c": "sem_internet", "p": None}, {"c": "sem_internet", "p": "0"},
                          {"c": "sem_internet", "p": {"0": 1}}, {**caso, "p": [3]}, {**caso, "p": [-1]}, {**caso, "p": [True]}, {**caso, "p": ["0"]}, {**caso, "p": [None]},
                          {**caso, "p": [0.0]}, {**caso, "p": [[0]]}, {**caso, "p": [0, 0, 0]}, {**caso, "p": [0] * 9}],
                 "pergunta": [{}, {**bom, "s": -1}, {**bom, "s": celular_diag.MAX_SEMENTE + 1}, {**bom, "s": True}, {**bom, "s": "123"}, {**bom, "s": 1.5}, {**bom, "s": None},
                              {**bom, "q": 5}, {**bom, "q": -1}, {**bom, "q": True}, {**bom, "q": "2"}, {**bom, "q": None}, {**bom, "e": [0]}, {**bom, "e": [0, 1, 2]},
                              {**bom, "e": [0, 3]}, {**bom, "e": [0, True]}, {**bom, "e": [0, "1"]}, {**bom, "e": [0, None]}, {**bom, "e": "01"}, {**bom, "e": None},
                              {**bom, "e": {"0": 0, "1": 1}}, {"s": 123, "q": 2}],
                 "escolher": [{**bom, "o": 3}, {**bom, "o": -1}, {**bom, "o": True}, {**bom, "o": "0"}, {**bom, "o": None}, {**bom, "o": 1.0}, bom, {**bom, "o": 0, "q": 5},
                              {**bom, "o": 0, "e": [0]}, {**bom, "o": 0, "s": -5}],
                 "nota": [{}, {"s": 5}, {"s": 5, "e": [0] * 4}, {"s": 5, "e": [0] * 6}, {"s": 5, "e": [0, 0, 0, 0, 3]}, {"s": 5, "e": [0, 0, 0, 0, True]}, {"s": 5, "e": "00000"},
                          {"s": 5, "e": None}, {"s": -1, "e": [0] * 5}, {"s": True, "e": [0] * 5}, {"s": celular_diag.MAX_SEMENTE + 1, "e": [0] * 5}]}
        for acao, lista in ruins.items():
            for dados in lista:
                with self.subTest(acao=acao, dados=dados), self.assertRaises(ValueError):
                    celular_diag.agir(acao, dados, {})
        self.assertEqual(cand_db.meta_com_prefixo(diag.PREFIXO), [])  # Nenhuma tentativa gravou nota
        self.assertIsNone(diag.melhor_nota())

    def test_acao_desconhecida_volta_para_a_tela_inicial_e_o_estado_certo_funciona(self):
        for acao in ("", "abrir", "nao_existe", "caso_", "Caso"):
            self.assertEqual(celular.validar(celular_diag.agir(acao, {}, {})), celular.validar(celular_diag.abrir()), acao)
        celular.validar(celular_diag.agir("pergunta", {"s": 123, "q": 2, "e": [0, 1]}, {}))
        celular.validar(celular_diag.agir("escolher", {"s": 123, "q": 2, "e": [0, 1], "o": 2}, {}))
        celular.validar(celular_diag.agir("nota", {"s": 123, "e": [0, 1, 2, 0, 1]}, {}))

    def test_banco_com_defeito_nao_derruba_as_telas(self):
        quebrado = RuntimeError("banco ocupado")
        with mock.patch.object(cand_db, "meta_obter", side_effect=quebrado), mock.patch.object(cand_db, "meta_salvar", side_effect=quebrado), \
                mock.patch.object(celular_diag, "print_log") as registro:
            self.assertIn("Você ainda não fez nenhuma rodada.", todo_texto(celular.validar(celular_diag.abrir())))
            _, nota = self.jogar(True)
        self.assertEqual(nota["blocos"][0]["texto"], "Nota da rodada: 100 de 100")
        self.assertIn("Não consegui guardar a nota agora", todo_texto(nota))
        self.assertTrue(registro.called)

    def test_o_motor_da_lista_de_funcoes_acha_e_abre_a_funcao_quando_ela_for_ligada(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_diagnostico",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["diagnostico"])
            lista = next(b for b in celular.agir("")["blocos"] if b["t"] == "opcoes")  # A lista começa com a lupa: acha o bloco pelo tipo
            self.assertIn(celular_diag.TITULO, [i["rotulo"] for i in lista["itens"]])
            for busca in ("diagnostico", "impressora", "vpn", "senha", "sem internet", "arvore"):  # A lupa acha a função por palavras do título e do resumo
                achadas = next(b for b in celular.agir("", "buscar", {}, {"busca": busca})["blocos"] if b["t"] == "opcoes")
                self.assertEqual([i["funcao"] for i in achadas["itens"]], ["diagnostico"], busca)
            self.assertEqual(len(blocos(celular.agir("diagnostico"), "opcoes")[0]["itens"]), len(diag.CASOS))  # "abrir" vem sem dados
            self.assertEqual(celular.agir("diagnostico", "caso", {"c": "vpn", "p": []}, {})["titulo"], diag.caso("vpn")["titulo"])
            with self.assertRaises(ValueError):
                celular.agir("diagnostico", "Ação Ruim", {}, {})
            with self.assertRaises(ValueError):
                celular.agir("diagnostico", "caso", {"c": "astronauta"}, {})


class TestArquivos(unittest.TestCase):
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

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        logica, doc_logica = self.imports("diagnostico_guiado")
        celular_, doc_celular = self.imports("celular_diagnostico")
        tela, doc_tela = self.imports("diagnostico_guiado_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas"})  # O único módulo de que a lógica depende é o do banco
        self.assertEqual({i for i in celular_ | tela if i.startswith("modules")} - {"modules.diagnostico_guiado", "modules.celular_telas", "modules.ui_tema"}, set())

    def test_nenhum_arquivo_tem_numero_de_9_digitos_nem_de_versao(self):
        for nome in ARQUIVOS:
            with open(os.path.join(RAIZ, nome), encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fonte), nome)  # A faxina de privacidade confundiria com CPF ou telefone
            self.assertIsNone(re.search(r"\b\d+\.\d+\.\d+", fonte), nome)  # Nem com versão do app

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(diag_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(diag_gui.abrir).bind(None, None)

    def test_o_emoji_do_titulo_nao_repete_o_de_outra_funcao(self):
        emoji = diag_gui.TITULO.split()[0]
        self.assertEqual(diag_gui.TITULO, celular_diag.TITULO)
        with open(os.path.join(PASTA_DOS_MODULOS, "novas_funcoes_gui.py"), encoding="utf-8") as arquivo:
            titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', arquivo.read(), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        with open(os.path.join(RAIZ, "main_app.py"), encoding="utf-8") as arquivo:
            self.assertNotIn(emoji, re.findall(r'\("\w+", "(\S+)\s', arquivo.read()))  # Nem o de uma página do menu
        outros = [importlib.import_module("modules." + n) for n in celular.ADAPTADORES if n != "celular_diagnostico"]  # Depois da junção, ela mesma está na lista
        self.assertNotIn(celular_diag.ID, [m.ID for m in outros])
        self.assertNotIn(emoji, [m.TITULO.split()[0] for m in outros])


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
        refs = diag_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and self.assertEqual(refs["dialogo"].state(), "withdrawn"))  # Até o fim do teste a janela não apareceu
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def a_vista(self, refs):
        """Os nomes das telas que estão à mostra (tem de ser uma só)."""
        return [nome for nome, tela in refs["telas"].items() if tela.winfo_manager()]

    def saidas_a_vista(self, refs):
        return [b.cget("text") for b in refs["saidas"] if b.winfo_manager()]

    def rodada(self, refs, certas, semente):
        """Uma rodada inteira pela janela, clicando sempre na opção certa (certas=True) ou sempre numa errada. Devolve o que cada clique respondeu (acertou ou não)."""
        refs["iniciar_treino"](semente)
        self.assertEqual(self.a_vista(refs), ["treino"])
        respostas = []
        for q, caso_id in enumerate(diag.sortear_rodada(semente)):
            c, lista, ordem = diag.caso(caso_id), diag.opcoes(caso_id), diag.ordem_das_opcoes(caso_id, semente)
            self.assertEqual(refs["contador"].cget("text"), f"Pergunta {q + 1} de {diag.RODADA}")
            self.assertEqual((refs["treino_titulo"].cget("text"), refs["treino_situacao"].cget("text")), (c["titulo"], c["sintoma"]))
            self.assertEqual([b.cget("text") for b in refs["opcoes"]], [lista[o][0] for o in ordem])  # As opções na ordem da semente
            self.assertEqual((refs["proxima"].cget("state"), refs["feedback"].cget("text")), ("disabled", ""))  # Só depois de responder
            self.assertEqual(refs["proxima"].cget("text"), "Próxima →" if q < diag.RODADA - 1 else "Ver a nota →")
            posicao = next(p for p, o in enumerate(ordem) if (o == diag.MELHOR) == certas)
            if certas:  # O botão certo mostra o primeiro passo da árvore do caso
                self.assertEqual(refs["opcoes"][posicao].cget("text"), c["passos"][diag.PRIMEIRO_PASSO]["texto"])
            respostas.append(refs["opcoes"][posicao].invoke())
            self.assertEqual(refs["proxima"].cget("state"), "normal")
            self.assertIsNone(refs["opcoes"][(posicao + 1) % diag.OPCOES].invoke())  # Uma resposta por pergunta: o segundo clique não faz nada
            self.assertEqual(len(refs["estado"]["escolhas"]), q + 1)
            if q < diag.RODADA - 1:
                refs["proxima"].invoke()
        refs["proxima"].invoke()
        self.assertEqual(self.a_vista(refs), ["nota"])
        return respostas

    def test_abre_escondida_com_a_lista_dos_10_casos_e_o_aviso(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), diag.TITULO)
        self.assertRegex(diag.TITULO, r"^\S+ Diagnóstico passo a passo$")  # Um emoji, um espaço e o nome
        self.assertIn("<Key-Escape>", refs["dialogo"].bind())  # Esc fecha
        self.assertEqual(self.a_vista(refs), ["inicio"])
        self.assertEqual(list(refs["botoes"]), IDS)
        self.assertEqual([b.cget("text") for b in refs["botoes"].values()], [c["titulo"] for c in diag.CASOS])
        self.assertEqual(refs["aviso"].cget("text"), diag.AVISO)
        self.assertEqual(refs["melhor"].cget("text"), "Você ainda não fez nenhuma rodada.")
        self.assertEqual(refs["botao_treinar"].cget("text"), "🎯 Treinar uma rodada de 5 casos")

    def test_a_melhor_nota_aparece_na_abertura(self):
        diag.registrar_rodada(80)
        self.assertEqual(self.abrir()["melhor"].cget("text"), "Melhor nota: 80 de 100")

    def test_explorar_todos_os_caminhos_de_todos_os_casos_pela_janela(self):
        refs = self.abrir()
        with mock.patch.object(cand_db, "meta_salvar", side_effect=AssertionError("gravou no banco")):
            for c in diag.CASOS:
                refs["botoes"][c["id"]].invoke()  # O clique no caso da lista abre o caso
                self.assertEqual((self.a_vista(refs), refs["estado"]["caso"], refs["titulo"].cget("text")), (["caso"], c["id"], c["titulo"]))
                self.assertEqual(refs["situacao"].cget("text"), c["sintoma"])
                for caminho, fim in caminhos(c["id"]):
                    refs["abrir_caso"](c["id"])
                    for n, escolha in enumerate(caminho):
                        pos = diag.seguir(c["id"], caminho[:n])
                        self.assertEqual(self.saidas_a_vista(refs), [s["texto"] for s in pos["passo"]["saidas"]])  # Só os resultados que o passo tem
                        self.assertEqual((refs["bloco_passo"].winfo_manager(), refs["bloco_fim"].winfo_manager()), ("pack", ""))
                        self.assertEqual(refs["nivel"].cget("text"), f"Passo {n + 1} • {diag.NIVEIS[pos['passo']['nivel']]}")
                        self.assertEqual(refs["passo"].cget("text"), pos["passo"]["texto"])
                        self.assertEqual(refs["porque"].cget("text"), f"Por quê: {pos['passo']['porque']}")
                        refs["saidas"][escolha].invoke()
                    self.assertEqual(refs["estado"]["caminho"], caminho)
                    self.assertEqual((refs["bloco_passo"].winfo_manager(), refs["bloco_fim"].winfo_manager()), ("", "pack"))
                    for chave, _ in diag.PARTES_DO_FIM:
                        self.assertEqual(refs["fim_partes"][chave].cget("text"), c["fins"][fim][chave], (c["id"], caminho, chave))
                    self.assertEqual(refs["lembrete"].cget("text"), diag.LEMBRETE)
        self.assertEqual(cand_db.meta_com_prefixo(diag.PREFIXO), [])

    def test_voltar_um_passo_recomecar_e_a_lista_de_casos(self):
        refs = self.abrir()
        refs["abrir_caso"]("sem_internet")
        self.assertEqual((refs["botao_voltar_passo"].cget("state"), refs["botao_recomecar"].cget("state")), ("disabled", "disabled"))  # No começo não há para onde voltar
        self.assertEqual(refs["feitos"].cget("text"), diag_gui.SEM_PASSOS)
        refs["saidas"][0].invoke()
        refs["saidas"][0].invoke()
        self.assertEqual(refs["estado"]["caminho"], [0, 0])
        self.assertEqual(refs["botao_voltar_passo"].cget("state"), "normal")
        self.assertIn("2. Peça para ela ver se o cabo de rede", refs["feitos"].cget("text"))
        self.assertIsNone(refs["escolher_saida"](0))  # No fim não há o que escolher: nada muda
        self.assertEqual(refs["estado"]["caminho"], [0, 0])
        refs["botao_voltar_passo"].invoke()
        self.assertEqual((refs["estado"]["caminho"], refs["passo"].cget("text")), ([0], diag.caso("sem_internet")["passos"]["p2"]["texto"]))
        self.assertIsNone(refs["escolher_saida"](7))  # Resultado que o passo não tem: nada muda
        self.assertEqual(refs["estado"]["caminho"], [0])
        refs["botao_recomecar"].invoke()
        self.assertEqual((refs["estado"]["caminho"], refs["passo"].cget("text"), refs["feitos"].cget("text")),
                         ([], diag.caso("sem_internet")["passos"]["p1"]["texto"], diag_gui.SEM_PASSOS))
        refs["botao_lista"].invoke()
        self.assertEqual(self.a_vista(refs), ["inicio"])
        with self.assertRaises(ValueError):
            refs["abrir_caso"]("nao_existe")

    def test_treinar_com_todas_certas_mostra_certo_a_cada_resposta_e_nota_100(self):
        refs = self.abrir()
        refs["botao_treinar"].invoke()  # O botão da abertura começa uma rodada (semente sorteada)
        self.assertEqual((self.a_vista(refs), refs["estado"]["ids"]), (["treino"], diag.sortear_rodada(refs["estado"]["semente"])))
        self.assertEqual(self.rodada(refs, True, 31), [True] * diag.RODADA)
        self.assertEqual(refs["nota_titulo"].cget("text"), "Nota da rodada: 100 de 100")
        self.assertEqual(refs["nota_titulo"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertIn("5 de 5 certas", refs["nota_detalhe"].cget("text"))
        self.assertIn("Primeira rodada: a nota ficou guardada.", refs["nota_detalhe"].cget("text"))
        self.assertEqual(refs["revisar"], [])
        self.assertEqual([f.cget("text") for f in refs["quadro_revisar"].winfo_children()], ["Nenhum erro: nada para revisar nesta rodada. 🎉"])
        self.assertEqual(diag.melhor_nota(), 100)
        self.assertEqual(refs["melhor"].cget("text"), "Melhor nota: 100 de 100")

    def test_cada_resposta_pinta_certo_de_verde_e_errado_de_vermelho_e_mostra_o_melhor_passo(self):
        refs = self.abrir()
        refs["iniciar_treino"](31)
        caso_id = refs["estado"]["ids"][0]
        melhor_texto, melhor_porque = diag.opcoes(caso_id)[diag.MELHOR]
        ordem = refs["estado"]["ordem"]
        errada = next(p for p, o in enumerate(ordem) if o != diag.MELHOR)
        certa = ordem.index(diag.MELHOR)
        self.assertFalse(refs["escolher"](errada))
        self.assertTrue(refs["feedback"].cget("text").startswith("✘ Não é o melhor agora. ") and diag.opcoes(caso_id)[ordem[errada]][1] in refs["feedback"].cget("text"))
        self.assertEqual(refs["feedback"].cget("text_color"), tema.cor_par("erro"))
        self.assertEqual(refs["opcoes"][errada].cget("fg_color"), tema.cor_par("erro"))
        self.assertEqual(refs["opcoes"][certa].cget("fg_color"), tema.cor_par("sucesso"))  # A certa também aparece, para você ver qual era
        self.assertEqual(refs["dica"].winfo_manager(), "pack")
        self.assertIn(f"O melhor primeiro passo era: {melhor_texto}", refs["dica"].cget("text"))
        self.assertIn(melhor_porque, refs["dica"].cget("text"))
        self.assertIsNone(refs["escolher"](certa))  # Já respondeu: o clique na certa não vira acerto
        self.assertEqual(refs["estado"]["escolhas"], [ordem[errada]])
        refs["proxima"].invoke()
        self.assertEqual((refs["contador"].cget("text"), refs["dica"].winfo_manager(), refs["feedback"].cget("text")), ("Pergunta 2 de 5", "", ""))  # A dica some
        certa = refs["estado"]["ordem"].index(diag.MELHOR)
        self.assertEqual(refs["opcoes"][certa].cget("fg_color"), "transparent")  # A pergunta nova começa sem cor
        self.assertTrue(refs["escolher"](certa))
        self.assertTrue(refs["feedback"].cget("text").startswith("✔ Certo! "))
        self.assertEqual(refs["feedback"].cget("text_color"), tema.cor_par("sucesso"))
        self.assertEqual(refs["opcoes"][certa].cget("fg_color"), tema.cor_par("sucesso"))
        self.assertEqual(refs["dica"].winfo_manager(), "")  # Acertou: não há melhor passo para mostrar

    def test_treinar_com_todas_erradas_da_0_e_a_revisao_abre_cada_caso_para_explorar(self):
        refs = self.abrir()
        diag.registrar_rodada(100)  # Já havia uma nota melhor
        self.assertEqual(self.rodada(refs, False, 31), [False] * diag.RODADA)
        ids = diag.sortear_rodada(31)
        self.assertEqual(refs["nota_titulo"].cget("text"), "Nota da rodada: 0 de 100")
        self.assertEqual(refs["nota_titulo"].cget("text_color"), tema.cor_par("erro"))
        self.assertIn("Sua melhor nota continua 100 de 100.", refs["nota_detalhe"].cget("text"))
        self.assertEqual([b.cget("text") for b, _ in refs["revisar"]], [diag.caso(i)["titulo"] for i in ids])
        self.assertEqual([t.cget("text") for _, t in refs["revisar"]], [f"O melhor primeiro passo era: {diag.opcoes(i)[diag.MELHOR][0]}" for i in ids])
        refs["revisar"][2][0].invoke()
        self.assertEqual((self.a_vista(refs), refs["estado"]["caso"], refs["estado"]["caminho"]), (["caso"], ids[2], []))
        self.assertEqual(diag.melhor_nota(), 100)
        refs["botao_lista"].invoke()
        refs["botao_treinar"].invoke()  # Outra rodada logo depois: começa limpa
        self.assertEqual((refs["estado"]["q"], refs["estado"]["escolhas"], refs["contador"].cget("text")), (0, [], "Pergunta 1 de 5"))

    def test_a_nota_de_60_a_79_e_de_aviso_e_a_outra_rodada_e_o_inicio_funcionam(self):
        refs = self.abrir()
        refs["iniciar_treino"](31)
        for q in range(diag.RODADA):
            ordem = refs["estado"]["ordem"]
            refs["escolher"](next(p for p, o in enumerate(ordem) if (o == diag.MELHOR) == (q < 3)))  # 3 certas e 2 erradas
            refs["avancar"]()
        self.assertEqual(refs["nota_titulo"].cget("text"), "Nota da rodada: 60 de 100")
        self.assertEqual(refs["nota_titulo"].cget("text_color"), tema.cor_par("aviso"))
        self.assertEqual(len(refs["revisar"]), 2)
        refs["outra_rodada"].invoke()
        self.assertEqual((self.a_vista(refs), refs["contador"].cget("text")), (["treino"], "Pergunta 1 de 5"))
        refs["sair"].invoke()
        self.assertEqual((self.a_vista(refs), refs["melhor"].cget("text")), (["inicio"], "Melhor nota: 60 de 100"))
        self.assertEqual((refs["estado"]["ids"], refs["estado"]["escolhas"]), ([], []))

    def test_avancar_sem_responder_nao_faz_nada(self):
        refs = self.abrir()
        refs["iniciar_treino"](31)
        refs["avancar"]()
        refs["proxima"].invoke()  # Desligado até responder
        self.assertEqual((refs["contador"].cget("text"), refs["estado"]["q"], refs["estado"]["respondida"]), ("Pergunta 1 de 5", 0, False))

    def test_banco_com_defeito_nao_derruba_a_janela(self):
        quebrado = RuntimeError("banco ocupado")
        with mock.patch.object(cand_db, "meta_obter", side_effect=quebrado), mock.patch.object(cand_db, "meta_salvar", side_effect=quebrado), \
                mock.patch.object(diag_gui, "print_log") as registro:
            refs = self.abrir()
            self.assertEqual(refs["melhor"].cget("text"), "Você ainda não fez nenhuma rodada.")
            self.assertEqual(self.rodada(refs, True, 31), [True] * diag.RODADA)
        self.assertEqual(refs["nota_titulo"].cget("text"), "Nota da rodada: 100 de 100")
        self.assertIn("Não consegui guardar a nota agora", refs["nota_detalhe"].cget("text"))
        self.assertTrue(registro.called)

    def test_cada_opcao_e_cada_resultado_cabem_em_uma_linha_do_botao(self):
        refs = self.abrir()
        limite = diag_gui.LARGURA_DO_TEXTO - 60
        textos = [s["texto"] for c in diag.CASOS for p in c["passos"].values() for s in p["saidas"]] + [t for c in diag.CASOS for t, _ in diag.opcoes(c["id"])]
        for texto in textos:
            self.assertLess(tema.fonte(13).measure(texto), limite, texto)
        self.assertEqual(len(refs["saidas"]), diag_gui.MAX_SAIDAS)
        self.assertEqual(len(refs["opcoes"]), diag.OPCOES)
        self.assertGreaterEqual(diag_gui.MAX_SAIDAS, max(len(p["saidas"]) for c in diag.CASOS for p in c["passos"].values()))


if __name__ == "__main__":
    unittest.main()
