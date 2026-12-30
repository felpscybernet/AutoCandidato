"""Treino de Active Directory e Microsoft 365: o conteúdo das 12 situações (estrutura, tom, higiene e honestidade técnica), a ordem sorteada das opções, a nota e a melhor nota
no banco do app, a janela escondida e a função no celular. Tudo local: pasta temporária, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import os
import re
import tkinter
import unittest
from collections import Counter
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_menu as celular_menu
import modules.celular_telas as celular
import modules.celular_treino_ad as celular_ad
import modules.treino_ad_m365 as ad
import modules.treino_ad_m365_gui as ad_gui
import modules.ui_tema as tema

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
MEUS_MODULOS = ("treino_ad_m365", "treino_ad_m365_gui", "celular_treino_ad")
IDS = {"conta_bloqueada", "esqueci_senha", "funcionario_novo", "funcionario_saiu", "acesso_pasta", "unidade_de_rede", "confianca_dominio", "troca_celular",
       "licenca_m365", "caixa_compartilhada", "link_suspeito", "filial_sem_entrar"}
AVISO_DO_PEDIDO = ("Situações inventadas para treino. Os nomes dos menus e dos módulos mudam com o tempo: confira na documentação oficial da Microsoft e nas regras da sua empresa.")
# Os únicos comandos de PowerShell que o conteúdo pode citar: os estáveis do módulo ActiveDirectory, dois do Exchange Online e três de uso geral
COMANDOS_PERMITIDOS = {"Get-ADUser", "Search-ADAccount", "Unlock-ADAccount", "Set-ADAccountPassword", "Set-ADUser", "Disable-ADAccount", "Add-ADGroupMember", "Get-ADGroupMember",
                       "Move-ADObject", "Test-ComputerSecureChannel", "Get-Mailbox", "Set-Mailbox", "Read-Host", "Select-Object", "Format-List"}
VERBOS = "Get|Set|Add|Remove|New|Test|Search|Unlock|Lock|Disable|Enable|Move|Read|Select|Format|Connect|Invoke|Start|Stop|Write|Out|Import|Export|Reset|Clear|Update|Install|Grant|Revoke|Rename|Copy|Sync|Restart|Find"
# O que a certa nunca pode mandar fazer (palavras do que o suporte não faz)
PROIBIDO_NA_CERTA = ("controle total", "reinstalar o windows", "desligar a verificação", "desligar o antivírus", "desligar o firewall", "apagar", "pedir a senha", "excluir a conta",
                     "dar a senha", "senha igual", "contas locais")
LIMITE_DA_LINHA = 76  # Caracteres do texto de uma opção: o botão da janela tem uma linha só


def fonte(nome):
    with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
        return arquivo.read()


def todos_os_passos():
    return [(s["id"], i) for s in ad.SITUACOES for i in range(len(s["passos"]))]


def todos_os_textos():
    textos = [ad.TITULO, ad.AVISO, ad.INTRO, ad.LIMITES, *ad.NIVEIS.values()]
    for s in ad.SITUACOES:
        textos += [s["titulo"], s["pedido"], s["armadilha"], *s["resumo"], *s["ferramentas"]]
        for pergunta, certa, erradas in s["passos"]:
            textos.append(pergunta)
            for texto, porque in [certa] + erradas:
                textos += [texto, porque]
    return textos


class SemBanco(unittest.TestCase):
    """Base dos testes que não podem tocar no banco do app: se algum tocar, falha na hora (e nenhum arquivo de banco nasce na pasta dos testes)."""
    def setUp(self):
        patch = mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app"))
        self.addCleanup(patch.stop)
        patch.start()


class TestConteudo(SemBanco):
    def test_as_12_situacoes_do_pedido_em_3_niveis_com_ids_e_titulos_unicos(self):
        ids = [s["id"] for s in ad.SITUACOES]
        self.assertEqual(len(ids), 12)
        self.assertEqual(set(ids), IDS)
        for i in ids:
            self.assertRegex(i, r"^[a-z0-9_]+$")
        titulos = [s["titulo"] for s in ad.SITUACOES]
        self.assertEqual(len(set(titulos)), 12)
        self.assertEqual(len({t.split()[0] for t in titulos}), 12)  # Cada situação tem o seu emoji
        self.assertEqual(Counter(s["nivel"] for s in ad.SITUACOES), {1: 3, 2: 6, 3: 3})
        self.assertEqual([s["nivel"] for s in ad.SITUACOES], sorted(s["nivel"] for s in ad.SITUACOES))  # Do mais simples ao mais delicado
        self.assertEqual(set(ad.NIVEIS), {1, 2, 3})

    def test_cada_situacao_tem_3_ou_4_passos_cada_passo_3_ou_4_opcoes_e_so_uma_certa(self):
        for s in ad.SITUACOES:
            self.assertIn(len(s["passos"]), (3, 4), s["id"])
            for i in range(len(s["passos"])):
                opcoes = ad.opcoes(s["id"], i)
                self.assertIn(len(opcoes), (3, 4), (s["id"], i))
                self.assertLessEqual(len(opcoes), ad.MAX_OPCOES)
                certas = [ad.responder(s["id"], i, e)[0] for e in range(len(opcoes))]
                self.assertEqual(sum(certas), 1, (s["id"], i))
                self.assertTrue(certas[ad.MELHOR], (s["id"], i))
        tamanhos = Counter(len(ad.opcoes(*p)) for p in todos_os_passos())
        self.assertEqual(set(tamanhos), {3, 4})  # O conteúdo usa as duas quantidades

    def test_todo_texto_preenchido_e_do_tamanho_que_cabe_na_tela_e_no_celular(self):
        for texto in todos_os_textos():
            self.assertIsInstance(texto, str)
            self.assertEqual(texto, texto.strip())
            self.assertGreater(len(texto), 5, texto)
            self.assertLessEqual(len(texto), 1200, texto)
        for s in ad.SITUACOES:
            frases = [f for f in re.split(r"(?<=[.!?])\s+", s["pedido"]) if f]
            self.assertIn(len(frases), (2, 3), s["id"])
            self.assertLessEqual(len(s["titulo"]), 34, s["id"])  # Cabe no botão da lista, que tem 290 de largura
            self.assertGreaterEqual(len(s["resumo"]), 3, s["id"])
            self.assertGreaterEqual(len(s["ferramentas"]), 2, s["id"])
            self.assertGreater(len(s["armadilha"]), 40, s["id"])
            for pergunta, certa, erradas in s["passos"]:
                self.assertTrue(pergunta.endswith("?"), (s["id"], pergunta))
                for texto, porque in [certa] + erradas:
                    self.assertLessEqual(len(texto), LIMITE_DA_LINHA, texto)
                    self.assertTrue(25 <= len(porque) <= 300, (s["id"], porque))  # Explica de verdade, mas é curta
                    self.assertNotEqual(texto, porque)

    def test_opcoes_diferentes_entre_si_e_cada_uma_com_o_seu_porque(self):
        for sid, i in todos_os_passos():
            opcoes = ad.opcoes(sid, i)
            self.assertEqual(len({t for t, _ in opcoes}), len(opcoes), (sid, i))
            self.assertEqual(len({p for _, p in opcoes}), len(opcoes), (sid, i))  # Nenhum porquê é o de outra opção

    def test_a_certa_nunca_manda_fazer_o_que_o_suporte_nao_faz(self):
        for sid, i in todos_os_passos():
            certa = ad.opcoes(sid, i)[ad.MELHOR][0].lower()
            for proibido in PROIBIDO_NA_CERTA:
                self.assertNotIn(proibido, certa, (sid, i))

    def test_as_opcoes_erradas_citam_o_motivo_de_cada_erro_e_nenhuma_so_diz_que_esta_errada(self):
        for sid, i in todos_os_passos():
            for texto, porque in ad.opcoes(sid, i)[1:]:
                self.assertGreater(len(porque.split()), 8, (sid, i, texto))

    def test_a_certa_cai_em_posicoes_variadas_e_nenhuma_posicao_passa_de_40_por_cento_com_qualquer_semente(self):
        total = len(todos_os_passos())
        vistas = set()
        for semente in range(150):
            lugares = Counter(ad.ordem_das_opcoes(sid, i, semente).index(ad.MELHOR) for sid, i in todos_os_passos())
            vistas |= set(lugares)
            self.assertLessEqual(max(lugares.values()) / total, 0.40, (semente, lugares))
        self.assertEqual(vistas, {0, 1, 2, 3})

    def test_sem_email_dominio_numero_comprido_preco_data_versao_nem_numero_de_prova(self):
        textos = "\n".join(todos_os_textos())
        tudo = textos + "\n" + "\n".join(fonte(m) for m in MEUS_MODULOS)  # Os textos e o código dos 3 módulos
        proibidos = ((r"@", "e-mail"), (r"\d{9,}", "número comprido (telefone ou documento)"), (r"\b5\.0\.\d+\b", "número de versão do app"),
                     (r"https?://|www\.", "endereço de site"), (r"[A-Z]:\\", "pasta do computador"), (r"\b\d{1,3}(\.\d{1,3}){3}\b", "endereço IP"),
                     (r"R\$|US\$|€|\d+\s*(reais|dólares|euros)\b|\bpreço", "preço"), (r"\b(19|20)\d{2}\b", "ano"), (r"\b\d{1,2}/\d{1,2}\b", "data"),
                     (r"\b(janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)\b", "mês"),
                     (r"\b(Windows|Server|Office)\s+(\d|NT|XP|Vista)", "versão de produto"), (r"\b\d+\s*(GB|MB|TB|caracteres|dias|horas|minutos|anos|meses)\b", "limite ou prazo"),
                     (r"\b\d+\s*(questões|perguntas|pontos)\b", "número de prova"), (r"\bnota m[ií]nima\b", "nota mínima de prova"))
        for padrao, nome in proibidos:
            achou = re.search(padrao, tudo, re.I)
            self.assertIsNone(achou, f"{nome}: {achou and achou.group(0)}")
        achou = re.search(r"\b[\w-]+\.(com|net|org|gov|edu|br|io|dev|app|info|biz|us|uk|pt|co|me|tv)\b", textos, re.I)  # Só nos textos: no código, "ad.me" seria uma chamada
        self.assertIsNone(achou, f"domínio de verdade: {achou and achou.group(0)}")

    def test_sem_empresa_ou_marca_alem_do_que_o_tema_pede_e_sem_nomes_antigos_da_microsoft(self):
        tudo = "\n".join(todos_os_textos())
        for marca in ("google", "amazon", "aws", "oracle", "ibm", "cisco", "vmware", "dell", "lenovo", "apple", "samsung", "intel", "red hat", "itil", "zoom", "slack", "jira",
                      "teamviewer", "anydesk", "whatsapp", "telegram", "linkedin", "github", "okta", "kaspersky", "norton"):
            self.assertIsNone(re.search(rf"\b{marca}\b", tudo, re.I), marca)
        for velho in (r"\bazure\b", r"msonline", r"\bmsol", r"\bentra id\b", r"\bmicrosoft entra\b", r"\bgraph\b"):  # Nomes antigos ou novos demais, e comandos que o pedido não deixa
            self.assertIsNone(re.search(velho, tudo, re.I), velho)

    def test_so_cita_comandos_de_powershell_que_o_pedido_permite_e_nomes_de_exemplo(self):
        citados = set()
        for texto in todos_os_textos():
            citados |= set(re.findall(rf"\b(?:{VERBOS})-[A-Z][A-Za-z]+\b", texto))
        self.assertTrue(citados, "o conteúdo cita comandos")
        self.assertEqual(sorted(citados - COMANDOS_PERMITIDOS), [])
        for obrigatorio in ("Get-ADUser", "Unlock-ADAccount", "Set-ADAccountPassword", "Set-ADUser", "Disable-ADAccount", "Add-ADGroupMember", "Get-ADGroupMember",
                            "Test-ComputerSecureChannel", "Move-ADObject", "Search-ADAccount"):
            self.assertIn(obrigatorio, citados)  # Cada comando do pedido aparece em alguma situação
        tudo = "\n".join(todos_os_textos())
        usuarios = re.findall(rf"\b(?:{VERBOS})-[A-Za-z]+ -(?:Identity|Members) (\S+)", tudo)
        self.assertGreaterEqual(len(usuarios), 8)
        for usuario in usuarios:  # Todo usuário de exemplo é do tipo nome.exemplo (ou o nome de um grupo, entre aspas simples)
            self.assertTrue(usuario.endswith(".exemplo") or usuario.startswith("'"), usuario)
        for ferramenta in ("gpupdate /force", "gpresult /r", "nslookup", "ipconfig /flushdns", "Usuários e Computadores do Active Directory", "Gerenciamento de Política de Grupo"):
            self.assertIn(ferramenta, tudo)

    def test_o_microsoft_365_so_aparece_como_acao_no_centro_de_administracao_sem_menu_exato(self):
        tudo = "\n".join(todos_os_textos())
        self.assertIn("centro de administração", tudo)
        for caminho in (">", "→ Usuários", "Configurações >", "Settings", "Admin center >"):
            self.assertNotIn(caminho, tudo, caminho)  # Nada de caminho de menu: eles mudam com o tempo

    def test_o_aviso_obrigatorio_e_os_limites_estao_escritos_como_o_pedido_manda(self):
        self.assertEqual(ad.AVISO, AVISO_DO_PEDIDO)
        for trecho in ("memória", "não usa IA nem internet", "não conhece as regras da sua empresa", "não é manual"):
            self.assertIn(trecho, ad.LIMITES)
        for trecho in ("clínica inventada", "boa a partir de 80", "só a melhor de cada situação fica guardada", "passos certos de primeira"):
            self.assertIn(trecho, ad.INTRO)
        self.assertEqual(ad.NOTA_BOA, 80)

    def test_o_titulo_e_o_mesmo_na_logica_na_janela_e_no_celular(self):
        self.assertEqual(ad.TITULO, "👥 Treino de Active Directory e Microsoft 365")
        self.assertEqual(celular_ad.TITULO, ad.TITULO)


class TestOrdem(SemBanco):
    def test_a_mesma_semente_da_sempre_a_mesma_ordem_e_outra_semente_outra_ordem(self):
        for sid, i in todos_os_passos():
            tamanho = len(ad.opcoes(sid, i))
            ordem = ad.ordem_das_opcoes(sid, i, 7)
            self.assertEqual(sorted(ordem), list(range(tamanho)))
            self.assertEqual(ordem, ad.ordem_das_opcoes(sid, i, 7))
        ordens = {tuple(ad.ordem_das_opcoes("conta_bloqueada", 2, s)) for s in range(40)}
        self.assertGreater(len(ordens), 8)  # Passo de 4 opções: dá para ver várias ordens

    def test_o_sorteio_e_repetivel_entre_execucoes_nao_depende_de_estado_nem_da_ordem_das_chamadas(self):
        primeiro = [ad.ordem_das_opcoes(sid, i, 3) for sid, i in todos_os_passos()]
        for sid, i in reversed(todos_os_passos()):
            ad.ordem_das_opcoes(sid, i, 99)  # Outra semente, outra ordem de chamadas
        self.assertEqual(primeiro, [ad.ordem_das_opcoes(sid, i, 3) for sid, i in todos_os_passos()])

    def test_semente_situacao_ou_passo_que_nao_existe_e_erro_comum(self):
        for argumentos in (("nada", 0, 1), ("conta_bloqueada", 9, 1), ("conta_bloqueada", -1, 1), ("conta_bloqueada", "0", 1), ("conta_bloqueada", True, 1),
                           ("conta_bloqueada", 0, -1), ("conta_bloqueada", 0, "1"), ("conta_bloqueada", 0, None), ("conta_bloqueada", 0, 1.5), ("conta_bloqueada", 0, True),
                           (["x"], 0, 1)):
            with self.assertRaises(ValueError, msg=argumentos):
                ad.ordem_das_opcoes(*argumentos)

    def test_responder_certo_errado_e_escolha_invalida(self):
        certa_porque = ad.opcoes("esqueci_senha", 0)[ad.MELHOR][1]
        self.assertEqual(ad.responder("esqueci_senha", 0, ad.MELHOR), (True, certa_porque))
        for escolha in range(1, len(ad.opcoes("esqueci_senha", 0))):
            acertou, porque = ad.responder("esqueci_senha", 0, escolha)
            self.assertFalse(acertou)
            self.assertEqual(porque, ad.opcoes("esqueci_senha", 0)[escolha][1])  # O porquê é o da opção escolhida, não o da certa
        for ruim in (-1, 3, 4, None, "0", 1.0, True):
            with self.assertRaises(ValueError, msg=ruim):
                ad.responder("esqueci_senha", 0, ruim)  # Este passo tem 3 opções: a de número 3 não existe
        self.assertEqual(len(ad.opcoes("esqueci_senha", 1)), 4)
        self.assertFalse(ad.responder("esqueci_senha", 1, 3)[0])  # O passo de 4 opções tem a quarta
        with self.assertRaises(ValueError):
            ad.responder("esqueci_senha", 5, 0)
        with self.assertRaises(ValueError):
            ad.responder("nada", 0, 0)

    def test_nota_de_cada_numero_de_acertos_e_so_a_nota_perfeita_e_boa(self):
        tres = ad.situacao("esqueci_senha")  # 3 passos
        quatro = ad.situacao("conta_bloqueada")  # 4 passos
        self.assertEqual((len(tres["passos"]), len(quatro["passos"])), (3, 4))
        errada = lambda sid, i: len(ad.opcoes(sid, i)) - 1  # A última opção do conteúdo é sempre errada
        notas = []
        for sid, esperado in (("esqueci_senha", [0, 33, 67, 100]), ("conta_bloqueada", [0, 25, 50, 75, 100])):
            passos = len(ad.situacao(sid)["passos"])
            for certas, nota in enumerate(esperado):
                escolhas = [ad.MELHOR if i < certas else errada(sid, i) for i in range(passos)]
                self.assertEqual(ad.nota(sid, escolhas), nota, (sid, certas))
                self.assertEqual(ad.acertos(sid, escolhas), [i < certas for i in range(passos)])
                notas.append(ad.nota(sid, escolhas))
        self.assertEqual({n for n in notas if n >= ad.NOTA_BOA}, {100})  # Com 3 ou 4 passos, só tudo certo chega aos 80 da nota boa

    def test_a_nota_pede_uma_escolha_para_cada_passo(self):
        for ruim in ([], [0, 0], [0, 0, 0, 0], "000", None, 5):
            with self.assertRaises(ValueError, msg=ruim):
                ad.nota("esqueci_senha", ruim)
        for ruim in ([0, 0, 9], [0, 0, -1], [0, 0, None], [0, 0, "0"], [0, 0, True]):
            with self.assertRaises(ValueError, msg=ruim):
                ad.nota("esqueci_senha", ruim)
        self.assertEqual(ad.nota("esqueci_senha", (0, 0, 0)), 100)  # Uma tupla também serve

    def test_a_proxima_situacao_segue_a_lista_e_volta_ao_comeco(self):
        ids = [s["id"] for s in ad.SITUACOES]
        self.assertEqual(ad.proxima(ids[0]), ids[1])
        self.assertEqual(ad.proxima(ids[-1]), ids[0])
        for ruim in ("nada", None, ["x"]):
            with self.assertRaises(ValueError, msg=ruim):
                ad.proxima(ruim)

    def test_as_tres_partes_do_fim_numeram_o_procedimento_e_listam_ferramentas_e_armadilha(self):
        for s in ad.SITUACOES:
            (t1, l1), (t2, l2), (t3, l3) = ad.partes_do_fim(s["id"])
            self.assertEqual((t1, t2, t3), ("O procedimento correto", "Ferramentas e comandos relacionados", "A armadilha mais comum"))
            self.assertEqual(l1, [f"{n}. {linha}" for n, linha in enumerate(s["resumo"], 1)])
            self.assertEqual(l2, [f"• {f}" for f in s["ferramentas"]])
            self.assertEqual(l3, [s["armadilha"]])

    def test_textos_curtos_das_marcas_da_lista_e_do_recorde(self):
        self.assertEqual(ad.texto_das_marcas([True, False, True]), "Passo 1 ✔   Passo 2 ✘   Passo 3 ✔")
        self.assertEqual(ad.rotulo_da_nota(None), "ainda não feita")
        self.assertEqual(ad.rotulo_da_nota(0), "melhor nota: 0")
        self.assertEqual(ad.rotulo_da_nota(75), "melhor nota: 75")
        self.assertEqual(ad.rotulo_da_nota(100), "⭐ melhor nota: 100")
        self.assertEqual(ad.rotulo_da_nota(80), "⭐ melhor nota: 80")
        self.assertEqual(ad.frase_do_recorde(None, 50, 50), "Primeira vez nesta situação: a nota ficou guardada.")
        self.assertEqual(ad.frase_do_recorde(25, 50, 50), "🏆 Nova melhor nota! (antes: 25)")
        self.assertEqual(ad.frase_do_recorde(75, 50, 75), "Sua melhor nota nesta situação: 75.")
        self.assertEqual(ad.frase_do_recorde(75, 75, 75), "Sua melhor nota nesta situação: 75.")  # Empatar não é recorde
        self.assertEqual(ad.frase_do_recorde(25, 50, None), "Não consegui guardar a nota agora.")


class TestBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(ad.PREFIXO)}

    def test_a_melhor_nota_so_sobe_e_fica_no_banco_como_numero(self):
        self.assertIsNone(ad.melhor_nota("esqueci_senha"))
        self.assertEqual(ad.registrar("esqueci_senha", [0, 3, 2]), (33, 33))
        self.assertEqual(ad.registrar("esqueci_senha", [0, 0, 2]), (67, 67))
        self.assertEqual(ad.registrar("esqueci_senha", [1, 1, 1]), (0, 67))  # Tentativa pior: a melhor nota fica
        self.assertEqual(ad.melhor_nota("esqueci_senha"), 67)
        self.assertEqual(self.meta(), {"treino_ad_m365:esqueci_senha": "67"})
        self.assertEqual(ad.registrar("esqueci_senha", [0, 0, 0]), (100, 100))
        self.assertEqual(ad.melhor_nota("esqueci_senha"), 100)
        self.assertIsNone(ad.melhor_nota("conta_bloqueada"))  # Uma situação não mexe na outra

    def test_registrar_a_mesma_tentativa_de_novo_nao_muda_nada(self):
        ad.registrar("conta_bloqueada", [0, 0, 0, 2])
        antes = self.meta()
        self.assertEqual(ad.registrar("conta_bloqueada", [0, 0, 0, 2]), (75, 75))
        self.assertEqual(self.meta(), antes)

    def test_nota_zero_tambem_conta_como_feita(self):
        ad.registrar("link_suspeito", [1, 1, 1, 1])
        self.assertEqual(ad.melhor_nota("link_suspeito"), 0)
        self.assertEqual(ad.progresso(), {"total": 12, "feitas": 1, "boas": 0})

    def test_valor_estragado_no_banco_vira_nao_feita_e_o_proximo_registro_conserta(self):
        for lixo in ("abc", "101", "-1", "", "2.5", "None"):
            cand_db.meta_salvar("treino_ad_m365:acesso_pasta", lixo)
            self.assertIsNone(ad.melhor_nota("acesso_pasta"), lixo)
        self.assertEqual(ad.progresso()["feitas"], 0)
        self.assertEqual(ad.registrar("acesso_pasta", [0, 1, 1]), (33, 33))
        self.assertEqual(ad.melhor_nota("acesso_pasta"), 33)

    def test_progresso_conta_feitas_e_com_nota_boa(self):
        self.assertEqual(ad.progresso(), {"total": 12, "feitas": 0, "boas": 0})
        ad.registrar("esqueci_senha", [0, 0, 0])  # 100
        ad.registrar("acesso_pasta", [0, 0, 1])  # 67: feita, mas não é boa
        ad.registrar("funcionario_novo", [0, 0, 0, 0])  # 100
        self.assertEqual(ad.progresso(), {"total": 12, "feitas": 3, "boas": 2})

    def test_so_a_melhor_nota_de_cada_situacao_vai_para_o_banco_nunca_texto_ou_escolhas(self):
        ad.registrar("filial_sem_entrar", [0, 1, 0, 2])
        ad.registrar("troca_celular", [0, 0, 0])
        for chave, valor in self.meta().items():
            self.assertTrue(chave.startswith("treino_ad_m365:"), chave)
            self.assertRegex(valor, r"^\d{1,3}$")
        self.assertEqual(sorted(self.meta()), ["treino_ad_m365:filial_sem_entrar", "treino_ad_m365:troca_celular"])

    def test_situacao_que_nao_existe_e_erro_comum_e_nao_grava(self):
        for ruim in ("nada", None, ["x"], 5):
            with self.assertRaises(ValueError, msg=ruim):
                ad.melhor_nota(ruim)
            with self.assertRaises(ValueError, msg=ruim):
                ad.registrar(ruim, [0, 0, 0])
        with self.assertRaises(ValueError):
            ad.registrar("esqueci_senha", [0, 0])  # Poucas escolhas
        self.assertEqual(self.meta(), {})


class TestArquitetura(SemBanco):
    def imports(self, nome):
        arvore = ast.parse(fonte(nome))
        nomes = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(("modules." if no.level == 1 else "") + no.module)
        return nomes, ast.get_docstring(arvore)

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        logica, doc_logica = self.imports("treino_ad_m365")
        celular_, doc_celular = self.imports("celular_treino_ad")
        tela, doc_tela = self.imports("treino_ad_m365_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas"})
        self.assertLessEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.treino_ad_m365"})
        self.assertLessEqual({i for i in tela if i.startswith("modules")}, {"modules.treino_ad_m365", "modules.ui_tema"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(ad_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(ad_gui.abrir).bind(None, None)

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_da_lista_nem_de_pagina_do_menu(self):
        emoji = celular_ad.TITULO.split()[0]
        self.assertEqual(emoji, "👥")
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte("novas_funcoes_gui"), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        self.assertNotIn(emoji, [pagina[1].split()[0] for pagina in celular_menu.PAGINAS])  # O nome da página do menu é o segundo item
        for nome in (m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_treino_ad.py"):
            achou = re.search(r'^TITULO = "(\S+) ', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != emoji, nome)  # Nenhum outro adaptador do celular usa o mesmo emoji
        self.assertEqual(len({s["titulo"].split()[0] for s in ad.SITUACOES} | {emoji}), 13)  # Os emojis das situações também não repetem o da função

    def test_o_id_do_celular_e_do_formato_pedido_e_nao_repete_o_de_outro_adaptador(self):
        self.assertEqual(celular_ad.ID, "treino_ad")
        self.assertRegex(celular_ad.ID, r"^[a-z0-9_]+$")
        for nome in (m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_treino_ad.py"):
            achou = re.search(r'^ID = "([^"]+)"', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != celular_ad.ID, nome)
        self.assertGreaterEqual(len(celular_ad.RESUMO), 25)
        self.assertTrue(celular_ad.RESUMO.endswith("."))
        self.assertNotIn("Novo na", celular_ad.RESUMO + celular_ad.TITULO)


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
        refs = ad_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def quadros_visiveis(self, refs):
        return [nome for nome, quadro in refs["quadros"].items() if quadro.winfo_manager()]

    def visiveis(self, refs):
        return [b for b in refs["opcoes"] if b.winfo_manager()]

    def botao_da_certa(self, refs):
        texto = ad.opcoes(refs["estado"]["id"], refs["estado"]["passo"])[ad.MELHOR][0]
        return next(b for b in self.visiveis(refs) if b.cget("text") == texto)

    def botao_de_uma_errada(self, refs):
        texto = ad.opcoes(refs["estado"]["id"], refs["estado"]["passo"])[ad.MELHOR][0]
        return next(b for b in self.visiveis(refs) if b.cget("text") != texto)

    def jogar(self, refs, certas):
        """Responde todos os passos da situação aberta (todos certos ou todos errados), clicando no botão de baixo depois de cada um."""
        for _ in range(len(ad.situacao(refs["estado"]["id"])["passos"])):
            (self.botao_da_certa if certas else self.botao_de_uma_errada)(refs).invoke()
            refs["proximo"].invoke()

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(ad.PREFIXO)}

    def test_abre_escondida_na_explicacao_com_as_12_situacoes_nenhuma_nota_e_o_aviso(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), ad.TITULO)
        self.assertEqual(self.quadros_visiveis(refs), ["intro"])
        self.assertEqual(set(refs["botoes"]), IDS)
        for s in ad.SITUACOES:
            self.assertEqual(refs["botoes"][s["id"]].cget("text"), s["titulo"])
            self.assertEqual(refs["notas"][s["id"]].cget("text"), f"Nível {s['nivel']} · ainda não feita")
        self.assertEqual(refs["progresso"].cget("text"), "0 de 12 situações feitas • 0 com nota boa")
        self.assertEqual(refs["aviso"].cget("text"), AVISO_DO_PEDIDO)
        self.assertTrue(refs["aviso"].winfo_manager())  # O aviso fica embaixo, fora das telas que trocam
        self.assertEqual((refs["proximo"].cget("state"), refs["refazer"].cget("state")), ("disabled", "disabled"))
        self.assertTrue(refs["dialogo"].bind("<Escape>"))

    def test_o_aviso_fica_na_janela_e_nao_nas_telas_que_trocam_entao_aparece_em_todas(self):
        refs = self.abrir()
        for momento in ("intro", "passo", "fim"):
            if momento == "passo":
                refs["iniciar"]("esqueci_senha", semente=1)
            elif momento == "fim":
                self.jogar(refs, certas=True)
            self.assertEqual(self.quadros_visiveis(refs), [momento])
            self.assertEqual(refs["aviso"].cget("text"), AVISO_DO_PEDIDO, momento)
            self.assertEqual(refs["aviso"].winfo_manager(), "grid", momento)  # Na grade da janela: não troca junto com as telas
            self.assertIs(refs["aviso"].master, refs["dialogo"])

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_texto_de_cada_opcao_e_o_titulo_de_cada_situacao_cabem_em_uma_linha(self):
        fonte_do_botao = tema.fonte(13)
        mais_larga = max(fonte_do_botao.measure(texto) for sid, i in todos_os_passos() for texto, _ in ad.opcoes(sid, i))
        self.assertLess(mais_larga, ad_gui.LARGURA_DO_TEXTO - 60, mais_larga)
        mais_larga_da_lista = max(fonte_do_botao.measure(s["titulo"]) for s in ad.SITUACOES)
        self.assertLess(mais_larga_da_lista, ad_gui.LARGURA_DA_LISTA - 70, mais_larga_da_lista)

    def test_clicar_na_situacao_mostra_o_pedido_o_passo_a_pergunta_e_as_opcoes_embaralhadas(self):
        refs = self.abrir()
        refs["botoes"]["esqueci_senha"].invoke()
        s = ad.situacao("esqueci_senha")
        self.assertEqual(self.quadros_visiveis(refs), ["passo"])
        self.assertEqual(refs["titulo"].cget("text"), s["titulo"])
        self.assertEqual(refs["nivel"].cget("text"), "Nível 1")
        self.assertEqual(refs["pedido"].cget("text"), s["pedido"])
        self.assertEqual(refs["passo"].cget("text"), "Passo 1 de 3")
        self.assertEqual(refs["pergunta"].cget("text"), s["passos"][0][0])
        self.assertEqual(refs["feedback"].cget("text"), "")
        self.assertEqual(refs["proximo"].cget("state"), "disabled")  # Só depois de responder
        self.assertEqual(refs["refazer"].cget("state"), "normal")
        refs["iniciar"]("esqueci_senha", semente=5)
        esperado = [ad.opcoes("esqueci_senha", 0)[i][0] for i in ad.ordem_das_opcoes("esqueci_senha", 0, 5)]
        self.assertEqual([b.cget("text") for b in self.visiveis(refs)], esperado)
        self.assertEqual(len(esperado), 3)
        self.assertEqual(len(self.visiveis(refs)), 3)  # O quarto botão fica escondido quando o passo tem 3 opções
        self.assertEqual(tuple(refs["botoes"]["esqueci_senha"].cget("fg_color")), tema.cor_par("nav_ativo"))  # A situação aberta fica marcada na lista

    def test_passo_de_quatro_opcoes_mostra_os_quatro_botoes_e_o_seguinte_de_tres_esconde_um(self):
        refs = self.abrir()
        refs["iniciar"]("esqueci_senha", semente=2)
        self.botao_da_certa(refs).invoke()
        refs["proximo"].invoke()  # O passo 2 desta situação tem 4 opções
        self.assertEqual(len(self.visiveis(refs)), 4)
        self.assertEqual(sorted(b.cget("text") for b in self.visiveis(refs)), sorted(t for t, _ in ad.opcoes("esqueci_senha", 1)))
        self.botao_da_certa(refs).invoke()
        refs["proximo"].invoke()
        self.assertEqual(len(self.visiveis(refs)), 3)

    def test_acertar_pinta_de_verde_mostra_o_porque_e_libera_o_proximo(self):
        refs = self.abrir()
        refs["iniciar"]("esqueci_senha", semente=1)
        certa_texto, certa_porque = ad.opcoes("esqueci_senha", 0)[ad.MELHOR]
        botao = self.botao_da_certa(refs)
        self.assertTrue(botao.invoke())
        self.assertEqual(refs["feedback"].cget("text"), f"✔ Certo! {certa_porque}")
        self.assertEqual(tuple(refs["feedback"].cget("text_color")), tema.cor_par("sucesso"))
        self.assertEqual(tuple(botao.cget("fg_color")), tema.cor_par("sucesso"))
        self.assertEqual(refs["dica"].winfo_manager(), "")  # Acertou: não precisa dizer qual era a certa
        self.assertEqual((refs["proximo"].cget("state"), refs["proximo"].cget("text")), ("normal", "Próximo passo ➜"))
        outro = next(b for b in self.visiveis(refs) if b is not botao)
        self.assertIsNone(outro.invoke())  # Depois de responder, o clique em outra opção não muda nada
        self.assertEqual(refs["estado"]["escolhas"], [ad.MELHOR])
        self.assertEqual(refs["feedback"].cget("text"), f"✔ Certo! {certa_porque}")

    def test_errar_mostra_o_porque_da_escolhida_e_qual_era_a_certa(self):
        refs = self.abrir()
        refs["iniciar"]("esqueci_senha", semente=1)
        certa_texto, certa_porque = ad.opcoes("esqueci_senha", 0)[ad.MELHOR]
        errada = self.botao_de_uma_errada(refs)
        porque_da_errada = next(p for t, p in ad.opcoes("esqueci_senha", 0) if t == errada.cget("text"))
        self.assertFalse(errada.invoke())
        self.assertEqual(refs["feedback"].cget("text"), f"✘ Não é o melhor passo agora. {porque_da_errada}")
        self.assertEqual(tuple(refs["feedback"].cget("text_color")), tema.cor_par("erro"))
        self.assertEqual(tuple(errada.cget("fg_color")), tema.cor_par("erro"))
        self.assertEqual(tuple(self.botao_da_certa(refs).cget("fg_color")), tema.cor_par("sucesso"))
        self.assertEqual(refs["dica"].winfo_manager(), "pack")
        self.assertEqual(refs["dica"].cget("text"), f"✔ O certo era: {certa_texto}\n{certa_porque}")
        refs["proximo"].invoke()  # O passo seguinte começa limpo
        self.assertEqual(refs["passo"].cget("text"), "Passo 2 de 3")
        self.assertEqual(refs["feedback"].cget("text"), "")
        self.assertEqual(refs["dica"].winfo_manager(), "")
        self.assertTrue(all(b.cget("fg_color") == "transparent" for b in refs["opcoes"]))
        self.assertEqual(refs["proximo"].cget("state"), "disabled")

    def test_todos_os_passos_de_todas_as_situacoes_abrem_e_respondem_certo_na_janela(self):
        refs = self.abrir()
        for s in ad.SITUACOES:
            refs["iniciar"](s["id"], semente=11)
            for i, (pergunta, certa, erradas) in enumerate(s["passos"]):
                self.assertEqual(refs["passo"].cget("text"), f"Passo {i + 1} de {len(s['passos'])}")
                self.assertEqual(refs["pergunta"].cget("text"), pergunta)
                self.assertEqual(len(self.visiveis(refs)), 1 + len(erradas), (s["id"], i))
                self.assertTrue(self.botao_da_certa(refs).invoke(), (s["id"], i))
                refs["proximo"].invoke()
            self.assertEqual(self.quadros_visiveis(refs), ["fim"], s["id"])
            self.assertEqual(refs["fim_nota"].cget("text"), "Nota 100 de 100", s["id"])
        self.assertEqual(ad.progresso(), {"total": 12, "feitas": 12, "boas": 12})

    def test_o_resumo_tem_nota_marcas_procedimento_ferramentas_armadilha_e_guarda_a_nota(self):
        refs = self.abrir()
        refs["iniciar"]("conta_bloqueada", semente=3)
        for r in range(4):
            if r == 3:
                self.assertEqual(refs["proximo"].cget("text"), "Ver o resumo ➜")  # No último passo o botão muda de nome
            self.botao_da_certa(refs).invoke()
            refs["proximo"].invoke()
        s = ad.situacao("conta_bloqueada")
        self.assertEqual(self.quadros_visiveis(refs), ["fim"])
        self.assertEqual(refs["fim_titulo"].cget("text"), s["titulo"])
        self.assertEqual(refs["fim_nota"].cget("text"), "Nota 100 de 100")
        self.assertEqual(tuple(refs["fim_nota"].cget("text_color")), tema.cor_par("sucesso"))
        detalhe = refs["fim_detalhe"].cget("text")
        self.assertIn("4 de 4 passos certos de primeira. Passo 1 ✔   Passo 2 ✔   Passo 3 ✔   Passo 4 ✔", detalhe)
        self.assertIn("Primeira vez nesta situação", detalhe)
        self.assertNotIn("A nota boa começa em 80", detalhe)
        textos = [(t.cget("text"), x.cget("text")) for t, x in refs["fim_partes"]]
        self.assertEqual(textos, [(nome, "\n".join(linhas)) for nome, linhas in ad.partes_do_fim("conta_bloqueada")])
        self.assertIn("1. Abrir o chamado e confirmar quem pede", textos[0][1])
        self.assertIn("Unlock-ADAccount", textos[1][1])
        self.assertIn(s["armadilha"], textos[2][1])
        self.assertEqual((refs["proximo"].cget("text"), refs["proximo"].cget("state")), ("➡ Próxima situação", "normal"))
        self.assertEqual(ad.melhor_nota("conta_bloqueada"), 100)
        self.assertEqual(self.meta(), {"treino_ad_m365:conta_bloqueada": "100"})
        self.assertEqual(refs["notas"]["conta_bloqueada"].cget("text"), "Nível 1 · ⭐ melhor nota: 100")  # A lista já está atualizada
        self.assertEqual(refs["progresso"].cget("text"), "1 de 12 situações feitas • 1 com nota boa")

    def test_resumo_de_quem_errou_tudo_e_depois_melhorou(self):
        refs = self.abrir()
        refs["iniciar"]("licenca_m365", semente=2)
        self.jogar(refs, certas=False)
        self.assertEqual(refs["fim_nota"].cget("text"), "Nota 0 de 100")
        self.assertEqual(tuple(refs["fim_nota"].cget("text_color")), tema.cor_par("erro"))
        self.assertIn("Passo 1 ✘   Passo 2 ✘   Passo 3 ✘   Passo 4 ✘", refs["fim_detalhe"].cget("text"))
        self.assertIn("A nota boa começa em 80", refs["fim_detalhe"].cget("text"))
        self.assertEqual(refs["notas"]["licenca_m365"].cget("text"), "Nível 2 · melhor nota: 0")  # Zero também é "feita"
        refs["refazer"].invoke()
        self.jogar(refs, certas=True)
        self.assertIn("🏆 Nova melhor nota! (antes: 0)", refs["fim_detalhe"].cget("text"))
        self.assertEqual(refs["notas"]["licenca_m365"].cget("text"), "Nível 2 · ⭐ melhor nota: 100")

    def test_nota_de_75_nao_e_boa_e_a_pior_tentativa_nao_apaga_a_melhor(self):
        refs = self.abrir()
        refs["iniciar"]("funcionario_saiu", semente=4)
        for r in range(4):  # Erra só o último passo: 3 de 4 = 75
            (self.botao_da_certa if r < 3 else self.botao_de_uma_errada)(refs).invoke()
            refs["proximo"].invoke()
        self.assertEqual(refs["fim_nota"].cget("text"), "Nota 75 de 100")
        self.assertEqual(tuple(refs["fim_nota"].cget("text_color")), tema.cor_par("aviso"))
        self.assertIn("3 de 4 passos certos de primeira", refs["fim_detalhe"].cget("text"))
        self.assertIn("A nota boa começa em 80", refs["fim_detalhe"].cget("text"))
        self.assertEqual(refs["notas"]["funcionario_saiu"].cget("text"), "Nível 2 · melhor nota: 75")
        refs["refazer"].invoke()
        self.jogar(refs, certas=False)
        self.assertEqual(refs["fim_nota"].cget("text"), "Nota 0 de 100")
        self.assertIn("Sua melhor nota nesta situação: 75.", refs["fim_detalhe"].cget("text"))
        self.assertEqual(ad.melhor_nota("funcionario_saiu"), 75)

    def test_refazer_recomeca_e_o_botao_de_baixo_leva_a_proxima_situacao(self):
        refs = self.abrir()
        refs["iniciar"]("esqueci_senha", semente=9)
        self.jogar(refs, certas=True)
        refs["refazer"].invoke()
        self.assertEqual(self.quadros_visiveis(refs), ["passo"])
        self.assertEqual(refs["titulo"].cget("text"), ad.situacao("esqueci_senha")["titulo"])
        self.assertEqual((refs["passo"].cget("text"), refs["feedback"].cget("text"), refs["estado"]["escolhas"]), ("Passo 1 de 3", "", []))
        self.assertTrue(all(b.cget("fg_color") == "transparent" for b in refs["opcoes"]))
        self.jogar(refs, certas=True)
        refs["proximo"].invoke()  # No resumo, o botão de baixo é "Próxima situação"
        seguinte = ad.situacao(ad.proxima("esqueci_senha"))
        self.assertEqual(self.quadros_visiveis(refs), ["passo"])
        self.assertEqual((refs["titulo"].cget("text"), refs["pedido"].cget("text"), refs["passo"].cget("text")),
                         (seguinte["titulo"], seguinte["pedido"], f"Passo 1 de {len(seguinte['passos'])}"))
        self.assertIsNone(ad.melhor_nota(seguinte["id"]))  # Abrir uma situação não guarda nada dela
        refs["botoes"]["conta_bloqueada"].invoke()  # Trocar de situação no meio do caminho recomeça na outra, sem guardar a que ficou
        self.assertEqual(refs["estado"]["id"], "conta_bloqueada")
        self.assertEqual(refs["estado"]["escolhas"], [])

    def test_a_ultima_situacao_leva_de_volta_a_primeira(self):
        refs = self.abrir()
        ultima, primeira = ad.SITUACOES[-1], ad.SITUACOES[0]
        refs["iniciar"](ultima["id"], semente=1)
        self.jogar(refs, certas=True)
        refs["proximo"].invoke()
        self.assertEqual(refs["titulo"].cget("text"), primeira["titulo"])

    def test_botoes_sem_situacao_aberta_ou_antes_de_responder_nao_fazem_nada(self):
        refs = self.abrir()
        self.assertIsNone(refs["escolher"](0))
        refs["proximo"].invoke()
        refs["refazer"].invoke()
        self.assertEqual(self.quadros_visiveis(refs), ["intro"])
        refs["iniciar"]("esqueci_senha", semente=1)
        refs["proximo"].invoke()  # Desabilitado até a resposta
        self.assertEqual(refs["passo"].cget("text"), "Passo 1 de 3")
        for posicao in (-1, 3, 9):
            self.assertIsNone(refs["escolher"](posicao))  # Passo de 3 opções: a quarta posição não existe
        self.assertEqual(refs["estado"]["escolhas"], [])
        with self.assertRaises(ValueError):
            refs["iniciar"]("nao_existe")

    def test_o_que_o_celular_guardou_aparece_na_lista_ao_abrir_a_janela(self):
        ad.registrar("esqueci_senha", [0, 0, 0])
        ad.registrar("acesso_pasta", [0, 0, 1])
        refs = self.abrir()
        self.assertEqual(refs["notas"]["esqueci_senha"].cget("text"), "Nível 1 · ⭐ melhor nota: 100")
        self.assertEqual(refs["notas"]["acesso_pasta"].cget("text"), "Nível 2 · melhor nota: 67")
        self.assertEqual(refs["progresso"].cget("text"), "2 de 12 situações feitas • 1 com nota boa")

    def test_banco_com_erro_nao_derruba_a_janela(self):
        with mock.patch.object(cand_db, "meta_obter", side_effect=RuntimeError("banco travado")), \
                mock.patch.object(cand_db, "meta_salvar", side_effect=RuntimeError("banco travado")):
            refs = self.abrir()
            self.assertEqual(refs["notas"]["link_suspeito"].cget("text"), "Nível 3 · ainda não feita")
            self.assertEqual(refs["progresso"].cget("text"), "12 situações")
            refs["iniciar"]("link_suspeito", semente=1)
            self.jogar(refs, certas=True)
            self.assertEqual(self.quadros_visiveis(refs), ["fim"])
            self.assertEqual(refs["fim_nota"].cget("text"), "Nota 100 de 100")
            self.assertIn("Não consegui guardar a nota agora.", refs["fim_detalhe"].cget("text"))


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def tela(self, acao="abrir", dados=None, campos=None):
        """A tela como a página do celular a receberia: depois da conferência do motor (limite de blocos, ações e nomes de campo)."""
        bruta = celular_ad.abrir() if acao == "abrir" else celular_ad.agir(acao, dados or {}, campos or {})
        tela = celular.validar(bruta)
        self.assertEqual([b.get("texto") for b in tela["blocos"]], [b.get("texto") for b in bruta["blocos"]])  # A conferência não cortou nenhum texto
        self.assertEqual(len(tela["blocos"]), len(bruta["blocos"]))
        return tela

    def itens(self, tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))

    def botoes(self, tela):
        return [(b["rotulo"], b["acao"], b["dados"]) for b in tela["blocos"] if b["t"] == "botao"]

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(ad.PREFIXO)}

    def escolher(self, tela, certa=True):
        """Toca na opção certa (ou numa errada) da tela do passo, como a página faz: manda a ação dela com os dados dela."""
        itens = self.itens(tela)
        certo = ad.opcoes(itens[0]["dados"]["c"], itens[0]["dados"]["r"])[ad.MELHOR][0]
        item = next(i for i in itens if (i["rotulo"] == certo) == certa)
        return self.tela(item["acao"], item["dados"])

    def percorrer(self, situacao_id, certas=True):
        """Começa a situação e responde todos os passos; devolve todas as telas, da primeira à do resumo."""
        telas = [self.tela("iniciar", {"c": situacao_id})]
        for _ in ad.situacao(situacao_id)["passos"]:
            telas.append(self.escolher(telas[-1], certas))
            continuar = self.botoes(telas[-1])
            if continuar and continuar[0][1] == "passo":
                telas.append(self.tela("passo", continuar[0][2]))
        return telas

    def test_identidade_e_resumo_da_funcao(self):
        self.assertEqual(celular_ad.ID, "treino_ad")
        self.assertEqual(celular_ad.TITULO, "👥 Treino de Active Directory e Microsoft 365")
        self.assertGreaterEqual(len(celular_ad.RESUMO), 25)
        self.assertTrue(celular_ad.RESUMO.endswith("."))
        self.assertEqual(celular_ad.abrir()["titulo"], celular_ad.TITULO)
        self.assertTrue(all(hasattr(celular_ad, x) for x in ("ID", "TITULO", "RESUMO", "abrir", "agir")))

    def test_a_lista_mostra_as_12_situacoes_com_nivel_e_nota_e_os_avisos(self):
        tela = self.tela()
        itens = self.itens(tela)
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"]) for i in itens], [(s["titulo"], "iniciar", {"c": s["id"]}) for s in ad.SITUACOES])
        for item, s in zip(itens, ad.SITUACOES):
            self.assertEqual(item["detalhe"], f"Nível {s['nivel']} · ainda não feita")
        texto = self.textos(tela)
        for parte in ("0 de 12 situações feitas, 0 com nota boa.", ad.INTRO, ad.LIMITES, ad.AVISO):
            self.assertIn(parte, texto)
        ad.registrar("acesso_pasta", [0, 0, 0])
        self.assertEqual(next(i for i in self.itens(self.tela()) if i["dados"] == {"c": "acesso_pasta"})["detalhe"], "Nível 2 · ⭐ melhor nota: 100")
        self.assertIn("1 de 12 situações feitas, 1 com nota boa.", self.textos(self.tela()))

    def test_toda_tela_do_fluxo_leva_o_aviso_e_passa_pela_conferencia_do_motor(self):
        for sid in ("conta_bloqueada", "esqueci_senha", "link_suspeito"):
            for certas in (True, False):
                for tela in self.percorrer(sid, certas):
                    self.assertIn(ad.AVISO, self.textos(tela), sid)
                    self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertIn(ad.AVISO, self.textos(self.tela()))
        self.assertIn(ad.AVISO, self.textos(self.tela("abrir_nada")))  # Ação desconhecida volta para a lista, que também leva o aviso

    def test_o_passo_mostra_nivel_pedido_pergunta_e_as_opcoes_embaralhadas_pela_semente(self):
        s = ad.situacao("funcionario_novo")
        tela = self.tela("iniciar", {"c": "funcionario_novo"})
        texto = self.textos(tela)
        self.assertIn(f"Nível 1 · Passo 1 de {len(s['passos'])}", texto)
        self.assertIn(s["pedido"], texto)
        self.assertIn(s["passos"][0][0], texto)
        itens = self.itens(tela)
        self.assertEqual(sorted(i["rotulo"] for i in itens), sorted(t for t, _ in ad.opcoes("funcionario_novo", 0)))
        self.assertEqual({i["acao"] for i in itens}, {"escolher"})
        dados = itens[0]["dados"]
        self.assertEqual((dados["c"], dados["r"], dados["e"]), ("funcionario_novo", 0, []))
        semente = dados["s"]
        self.assertTrue(all(i["dados"]["s"] == semente for i in itens))
        esperado = [ad.opcoes("funcionario_novo", 0)[p][0] for p in ad.ordem_das_opcoes("funcionario_novo", 0, semente)]
        self.assertEqual([i["rotulo"] for i in itens], esperado)  # A ordem vem só da semente que vai e volta no botão
        self.assertEqual(self.tela("passo", {"c": "funcionario_novo", "r": 0, "e": [], "s": semente}), tela)  # Pedir o passo de novo com a mesma semente dá a mesma tela

    def test_acertar_mostra_o_porque_e_o_botao_de_continuar_com_o_estado_dentro(self):
        tela = self.tela("iniciar", {"c": "esqueci_senha"})
        resultado = self.escolher(tela, certa=True)
        certa_texto, certa_porque = ad.opcoes("esqueci_senha", 0)[ad.MELHOR]
        avisos = [(b["texto"], b["ok"]) for b in resultado["blocos"] if b["t"] == "aviso"]
        self.assertEqual(avisos[0], ("✅ Certo!", True))
        self.assertIn(f"Você escolheu: {certa_texto}", self.textos(resultado))
        self.assertIn(certa_porque, self.textos(resultado))
        self.assertNotIn("O certo era", self.textos(resultado))
        (rotulo, acao, dados), = self.botoes(resultado)
        self.assertEqual((rotulo, acao), ("Continuar →", "passo"))
        self.assertEqual((dados["c"], dados["r"], dados["e"], dados["s"]), ("esqueci_senha", 1, [ad.MELHOR], self.itens(tela)[0]["dados"]["s"]))
        self.assertFalse(resultado["manter"])

    def test_errar_mostra_o_porque_da_escolhida_e_qual_era_a_certa(self):
        tela = self.tela("iniciar", {"c": "esqueci_senha"})
        certa_texto, certa_porque = ad.opcoes("esqueci_senha", 0)[ad.MELHOR]
        errada = next(i for i in self.itens(tela) if i["rotulo"] != certa_texto)
        resultado = self.tela(errada["acao"], errada["dados"])
        porque = next(p for t, p in ad.opcoes("esqueci_senha", 0) if t == errada["rotulo"])
        avisos = [(b["texto"], b["ok"]) for b in resultado["blocos"] if b["t"] == "aviso"]
        self.assertEqual(avisos[0], ("❌ Não é o melhor passo agora.", False))
        texto = self.textos(resultado)
        for parte in (f"Você escolheu: {errada['rotulo']}", porque, "O certo era", certa_texto, certa_porque):
            self.assertIn(parte, texto)
        self.assertEqual(self.botoes(resultado)[0][2]["e"], [ad.opcoes("esqueci_senha", 0).index((errada["rotulo"], porque))])

    def test_o_fluxo_inteiro_chega_ao_resumo_com_nota_procedimento_ferramentas_armadilha_e_guarda_a_nota(self):
        telas = self.percorrer("conta_bloqueada", certas=True)
        self.assertEqual(len(telas), 1 + 4 + 3)  # A tela de entrada, 4 resultados e 3 telas de "continuar"
        fim = telas[-1]
        texto = self.textos(fim)
        self.assertIn("Nota: 100 de 100", texto)
        self.assertIn("4 de 4 passos certos de primeira. Passo 1 ✔   Passo 2 ✔   Passo 3 ✔   Passo 4 ✔", texto)
        self.assertIn("Primeira vez nesta situação", texto)
        self.assertNotIn("A nota boa começa em 80", texto)
        for nome, linhas in ad.partes_do_fim("conta_bloqueada"):
            self.assertIn(nome, texto)
            self.assertIn("\n".join(linhas), texto)
        self.assertEqual([(i["rotulo"], i["dados"]) for i in self.itens(fim)],
                         [("🔁 Tentar de novo", {"c": "conta_bloqueada"}), ("➡ Próxima situação", {"c": ad.proxima("conta_bloqueada")})])
        self.assertTrue(next(b for b in fim["blocos"] if b["t"] == "opcoes")["em_linha"])
        self.assertEqual(self.botoes(fim), [("← Situações", "abrir", {})])
        self.assertEqual(ad.melhor_nota("conta_bloqueada"), 100)
        self.assertEqual(self.meta(), {"treino_ad_m365:conta_bloqueada": "100"})  # Só a melhor nota fica guardada: o estado vai e volta nos botões

    def test_quem_erra_tudo_ve_o_que_fazer_e_a_melhor_nota_nao_cai(self):
        self.percorrer("troca_celular", certas=True)
        fim = self.percorrer("troca_celular", certas=False)[-1]
        texto = self.textos(fim)
        self.assertIn("Nota: 0 de 100", texto)
        self.assertIn("0 de 3 passos certos de primeira. Passo 1 ✘   Passo 2 ✘   Passo 3 ✘", texto)
        self.assertIn("A nota boa começa em 80", texto)
        self.assertIn("Sua melhor nota nesta situação: 100.", texto)
        self.assertEqual(ad.melhor_nota("troca_celular"), 100)

    def test_as_notas_do_celular_e_as_do_pc_sao_as_mesmas(self):
        self.percorrer("licenca_m365", certas=True)
        self.assertEqual(ad.melhor_nota("licenca_m365"), 100)  # O que o celular fez a janela do PC vê
        ad.registrar("link_suspeito", [0, 0, 0, 1])  # E o que o PC fez o celular vê
        item = next(i for i in self.itens(self.tela()) if i["dados"] == {"c": "link_suspeito"})
        self.assertEqual(item["detalhe"], "Nível 3 · melhor nota: 75")

    def test_todos_os_passos_de_todas_as_situacoes_passam_pelo_motor_do_celular(self):
        for s in ad.SITUACOES:
            telas = self.percorrer(s["id"], certas=True)
            self.assertIn("Nota: 100 de 100", self.textos(telas[-1]), s["id"])
            self.assertEqual(sum(1 for t in telas if any(b["t"] == "aviso" for b in t["blocos"])), len(s["passos"]), s["id"])
        self.assertEqual(ad.progresso(), {"total": 12, "feitas": 12, "boas": 12})

    def test_dados_que_nao_servem_dao_erro_e_nao_gravam_nada(self):
        base = {"c": "esqueci_senha", "r": 0, "e": [], "s": 5, "o": 0}
        self.assertTrue(celular_ad.agir("escolher", base, {}))  # O ponto de partida é válido
        sem_situacao = [{**base, "c": "nada"}, {**base, "c": None}, {**base, "c": ["x"]}, {**base, "c": 5}]
        ruins = [{**base, "r": -1}, {**base, "r": 3}, {**base, "r": True}, {**base, "r": "0"}, {**base, "r": None},
                 {**base, "s": -1}, {**base, "s": ad.MAX_SEMENTE + 1}, {**base, "s": "5"}, {**base, "s": True}, {**base, "s": 1.5},
                 {**base, "o": -1}, {**base, "o": 3}, {**base, "o": "0"}, {**base, "o": None}, {**base, "o": True},  # O passo 1 tem 3 opções: a de número 3 não existe
                 {**base, "e": [0]}, {**base, "e": "0"}, {**base, "e": None}, {**base, "e": [[0]]},  # No passo 1 não há escolhas anteriores
                 {**base, "r": 1, "e": []}, {**base, "r": 1, "e": [9]}, {**base, "r": 1, "e": [True]}, {**base, "r": 1, "e": ["0"]}, {**base, "r": 1, "e": [0, 0]},
                 {**base, "r": 2, "e": [0, 4]}]  # O passo 2 desta situação tem 4 opções (0 a 3): a de número 4 não existe
        for acao in ("escolher", "passo", "iniciar"):
            for dados in sem_situacao:  # A situação ruim vale para as três ações
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    celular_ad.agir(acao, dados, {})
        for dados in ruins:
            with self.assertRaises(ValueError, msg=dados):
                celular_ad.agir("escolher", dados, {})
        for dados in ({}, {"r": 0}):
            with self.assertRaises(ValueError, msg=dados):
                celular_ad.agir("iniciar", dados, {})
        self.assertEqual(self.meta(), {})
        self.assertTrue(celular_ad.agir("escolher", {**base, "r": 1, "e": [0], "o": 3}, {}))  # Passo de 4 opções: a quarta existe

    def test_acao_desconhecida_ou_abrir_volta_para_a_lista_e_o_que_vem_nos_campos_nao_importa(self):
        lista = self.tela()
        for acao in ("abrir", "qualquer", "iniciar_tudo"):
            self.assertEqual(self.tela(acao, {"c": "esqueci_senha"}, {"busca": "x"}), lista)
        self.assertEqual(self.tela("iniciar", {"c": "esqueci_senha"}, {"busca": "x"})["titulo"], ad.situacao("esqueci_senha")["titulo"])

    def test_o_celular_nunca_recebe_mais_do_que_cabe_no_estado_dos_botoes(self):
        for s in ad.SITUACOES:
            for tela in self.percorrer(s["id"], certas=False):
                for item in self.itens(tela):
                    self.assertLessEqual(len(str(item["dados"])), 200)
                for _, _, dados in self.botoes(tela):
                    self.assertLessEqual(len(str(dados)), 200)


if __name__ == "__main__":
    unittest.main()
