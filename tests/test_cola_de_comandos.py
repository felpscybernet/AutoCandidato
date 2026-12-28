"""Cola de comandos de TI: o conteúdo (cerca de 120 comandos, conferidos nas regras de texto e de segurança dos exemplos), a busca sem acento, o
treino com sorteio controlado, o placar, os totais no banco e a janela escondida. Nada real: pasta temporária, nenhum comando é executado e
nenhuma janela aparece na tela."""
import ast
import inspect
import os
import random
import re
import subprocess
import tkinter
import unittest
from collections import Counter
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.cola_de_comandos as cola
import modules.cola_de_comandos_gui as cola_gui

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
PREFIXOS = {"Windows": "win_", "Linux": "lin_", "Git": "git_", "Redes": "rede_", "Banco de dados": "sql_"}
# Quem tem aviso de cuidado: apaga, reinicia, derruba a rede, muda permissão ou escreve por cima do que já existe (ou pergunta antes de reiniciar)
COM_CUIDADO = {"win_ipconfig_release", "win_chkdsk", "win_gpupdate", "win_taskkill", "win_net_user_senha", "win_net_stop", "win_shutdown_r",
               "win_restart_service", "win_robocopy_mir", "win_del", "win_rmdir", "lin_cp", "lin_mv", "lin_rm", "lin_rm_r", "lin_chmod_755", "lin_chmod_x",
               "lin_chown", "lin_sudo", "lin_kill", "lin_systemctl_restart", "lin_apt_upgrade", "git_add_tudo", "git_commit_amend", "git_rebase",
               "git_push_force", "git_reset_hard", "git_restore", "git_clean", "rede_nmap", "rede_ip_link_down", "sql_update", "sql_delete", "sql_drop"}
# Exemplos com aviso que, por natureza, só leem ou perguntam antes: não precisam de nome de mentira
SO_LEEM = {"win_chkdsk": "sem o /f só lê o disco", "win_gpupdate": "pergunta antes de sair da conta ou reiniciar", "git_add_tudo": "só prepara, não apaga",
           "lin_sudo": "só lista a pasta do administrador", "rede_nmap": "só olha o próprio computador"}
MARCAS_DE_MENTIRA = ("teste", "$!", "--dry-run", " /L")
VERBOS_QUE_MEXEM = {"rm", "del", "rmdir", "taskkill", "kill", "chmod", "chown", "mv", "cp", "drop", "delete", "update", "truncate", "shutdown", "reboot"}
PROIBIDOS_NO_CODIGO = ("subprocess", "os.system", "popen", "startfile", "eval(", "exec(", "__import__", "webbrowser", "ctypes", "shell=True")
IMPORTS_PERMITIDOS = {"cola_de_comandos": {"random", "collections", "modules.candidaturas", "modules.utils"},
                      "cola_de_comandos_gui": {"customtkinter", "modules.cola_de_comandos", "modules.ui_tema"}}


def palavra_inteira(palavra, texto):
    return re.search(r"(?<![\w-])" + re.escape(palavra) + r"(?![\w-])", texto, re.IGNORECASE) is not None


def ids(comandos):
    return [c.id for c in comandos]


def jogar(sessao, respostas):
    """Responde às perguntas na ordem (True acerta, False erra) e devolve os ids dos comandos perguntados."""
    perguntados = []
    for acertar in respostas:
        p = sessao.proxima()
        perguntados.append(p.comando.id)
        sessao.responder(p.certa if acertar else (p.certa + 1) % cola.OPCOES)
    return perguntados


class TestConteudo(unittest.TestCase):
    def test_de_100_a_130_comandos_nas_cinco_categorias(self):
        self.assertTrue(100 <= len(cola.COMANDOS) <= 130, len(cola.COMANDOS))
        self.assertEqual(cola.CATEGORIAS, ("Windows", "Linux", "Git", "Redes", "Banco de dados"))
        por_categoria = Counter(c.categoria for c in cola.COMANDOS)
        self.assertEqual(set(por_categoria), set(cola.CATEGORIAS))
        for categoria, quantos in por_categoria.items():
            self.assertGreaterEqual(quantos, 10, categoria)  # O treino precisa de pelo menos 4, e a lista de algo para mostrar

    def test_nada_repetido_e_o_id_diz_a_categoria(self):
        for campo in ("id", "comando", "faz"):
            valores = [getattr(c, campo) for c in cola.COMANDOS]
            self.assertEqual(sorted(v for v in set(valores) if valores.count(v) > 1), [], campo)
        for c in cola.COMANDOS:
            self.assertTrue(c.id.startswith(PREFIXOS[c.categoria]), c.id)
            self.assertIs(cola.comando(c.id), c)
        with self.assertRaises(ValueError):
            cola.comando("nao_existe")

    def test_todo_campo_esta_preenchido_curto_e_bem_escrito(self):
        for c in cola.COMANDOS:
            with self.subTest(id=c.id):
                for texto in (c.comando, c.faz, c.exemplo):
                    self.assertTrue(texto and texto == texto.strip())
                self.assertLessEqual(len(c.comando), 70)  # Cabe no botão do treino
                self.assertLessEqual(len(c.faz), 115)
                self.assertLessEqual(len(c.exemplo), 110)
                self.assertTrue(c.faz.endswith("."))
                self.assertNotIn("\n", c.comando + c.faz + c.exemplo + c.cuidado)
                if c.cuidado:
                    self.assertTrue(c.cuidado.startswith("Cuidado: ") and c.cuidado.endswith("."), c.cuidado)
                    self.assertLessEqual(len(c.cuidado), 160)

    def test_a_descricao_nao_entrega_o_comando(self):
        """O 'o que faz' é a pergunta do treino: se citasse o próprio comando, a resposta estaria na pergunta."""
        for c in cola.COMANDOS:
            palavras = c.comando.split()
            nomes = {palavras[0], palavras[1] if palavras[0] == "sudo" else palavras[0]}
            for nome in nomes:
                self.assertFalse(palavra_inteira(nome, c.faz), f"{c.id}: '{nome}' aparece em: {c.faz}")

    def test_o_comando_pede_o_que_trocar_e_o_exemplo_ja_vem_preenchido(self):
        for c in cola.COMANDOS:
            with self.subTest(id=c.id):
                sinais = re.findall(r"<[^<>]+>", c.comando)
                self.assertEqual((c.comando.count("<"), c.comando.count(">")), (len(sinais), len(sinais)))  # Nenhum sinal aberto sem fechar
                self.assertNotRegex(c.exemplo, r"<[^<>]+>")
                if sinais:
                    self.assertNotEqual(c.exemplo, c.comando)
                for texto in (c.comando, c.exemplo):
                    self.assertEqual(texto.count('"') % 2, 0)
                    self.assertEqual(texto.count("("), texto.count(")"))

    def test_comando_que_apaga_reinicia_derruba_ou_muda_permissao_tem_cuidado(self):
        com_aviso = {c.id for c in cola.COMANDOS if c.cuidado}
        self.assertEqual(COM_CUIDADO - com_aviso, set())
        self.assertEqual(com_aviso - COM_CUIDADO, set(), "aviso novo: acrescente na lista COM_CUIDADO")
        for c in cola.COMANDOS:
            palavras = c.comando.split()
            nome = palavras[1] if palavras[0] == "sudo" else palavras[0]
            if nome.lower() in VERBOS_QUE_MEXEM and c.id != "win_shutdown_a":  # O shutdown /a só cancela
                self.assertTrue(c.cuidado, f"{c.id} mexe em dados ou no sistema e não tem aviso")

    def test_exemplo_com_aviso_nunca_mexe_em_nada_de_verdade(self):
        for id_so_le, motivo in SO_LEEM.items():
            self.assertTrue(cola.comando(id_so_le).cuidado, f"{id_so_le}: {motivo}")
        for c in cola.COMANDOS:
            if c.cuidado and c.id not in SO_LEEM:
                self.assertTrue(any(marca in c.exemplo for marca in MARCAS_DE_MENTIRA), f"{c.id}: o exemplo precisa de nome de mentira, simulação ou dry-run: {c.exemplo}")

    def test_so_pastas_de_exemplo_nos_exemplos_que_escrevem(self):
        for c in cola.COMANDOS:
            if c.id in SO_LEEM:
                continue
            caminhos = re.findall(r"(?<![\w.:$])/(?:tmp|var|etc|root|home|usr|bin|dev|opt|srv|mnt|boot|lib|proc|sys)\b\S*", c.exemplo)
            caminhos += re.findall(r"[A-Za-z]:\\\S*", c.exemplo)
            for caminho in caminhos:
                if c.cuidado:
                    self.assertTrue(caminho.startswith(("/tmp/teste", "C:\\teste")), f"{c.id}: {caminho}")
                else:  # Os que só leem podem olhar os logs e o nome da máquina
                    self.assertTrue(caminho.startswith(("/tmp/teste", "C:\\teste", "/var/log", "/etc/hostname")), f"{c.id}: {caminho}")
        self.assertEqual([c.id for c in cola.COMANDOS if "rm" in c.comando.split() and "/tmp/teste" not in c.exemplo], [])

    def test_so_dados_inventados_nos_exemplos(self):
        for c in cola.COMANDOS:
            for host in re.findall(r"https?://([^/\s]+)", c.exemplo):
                self.assertTrue(host == "example.com" or host.endswith(".example.com"), f"{c.id}: {host}")
            for email in re.findall(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", c.exemplo):
                self.assertTrue(email.endswith("@example.com"), f"{c.id}: {email}")
            for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", c.exemplo):
                self.assertTrue(ip.startswith(("192.168.", "127.")), f"{c.id}: {ip}")
            self.assertNotRegex(c.exemplo, r"(?i)(senha|password|token|chave)\s*[=:]\s*\S", c.id)

    def test_cobre_o_que_foi_pedido(self):
        comandos = {c.comando.split()[0].lower() for c in cola.COMANDOS}
        for esperado in ("ipconfig", "ping", "tracert", "nslookup", "netstat", "sfc", "chkdsk", "dism", "gpupdate", "taskkill", "net", "get-process",
                         "get-service", "get-eventlog", "ls", "cd", "grep", "find", "chmod", "chown", "systemctl", "journalctl", "ssh", "scp", "df", "du",
                         "top", "ps", "tar", "curl", "sudo", "git", "dig", "ip", "ss", "arp", "select", "insert", "update", "delete"):
            self.assertIn(esperado, comandos)
        git = {" ".join(c.comando.split()[:2]) for c in cola.COMANDOS if c.categoria == cola.GIT}
        for esperado in ("git init", "git clone", "git status", "git add", "git commit", "git branch", "git merge", "git rebase", "git stash", "git log",
                         "git reset", "git restore"):
            self.assertIn(esperado, git)


class TestBusca(unittest.TestCase):
    def test_sem_texto_devolve_tudo_na_ordem_da_lista(self):
        for vazio in ("", "   ", "\t"):
            self.assertEqual(cola.buscar(vazio), list(cola.COMANDOS))
        self.assertEqual(cola.buscar(), list(cola.COMANDOS))

    def test_sem_acento_e_sem_diferenciar_maiuscula(self):
        base = ids(cola.buscar("políticas de grupo"))
        self.assertEqual(set(base), {"win_gpupdate", "win_gpresult"})
        for digitado in ("politicas de grupo", "POLÍTICAS DE GRUPO", "PoLiTiCaS dE gRuPo"):
            self.assertEqual(ids(cola.buscar(digitado)), base, digitado)
        self.assertEqual(ids(cola.buscar("IPCONFIG")), ids(cola.buscar("ipconfig")))
        self.assertEqual(len(cola.buscar("ipconfig")), 4)
        self.assertIn("win_net_stop", ids(cola.buscar("fila de impressao")))  # A descrição tem 'impressão'

    def test_acha_pelo_comando_e_pelo_que_ele_faz(self):
        self.assertIn("win_net_user_senha", ids(cola.buscar("senha")))  # Só na descrição
        self.assertIn("lin_chmod_755", ids(cola.buscar("755")))  # Só no comando
        self.assertIn("win_ipconfig_all", ids(cola.buscar("/all")))
        self.assertIn("git_clean", ids(cola.buscar("clean -fd")))
        self.assertEqual(cola.buscar("zzzzqq"), [])

    def test_todas_as_palavras_precisam_aparecer(self):
        self.assertEqual(set(ids(cola.buscar("git reset"))), {"git_reset_soft", "git_reset_hard"})
        self.assertEqual(ids(cola.buscar("reset hard")), ["git_reset_hard"])
        self.assertEqual(cola.buscar("git reset banana"), [])

    def test_quem_tem_a_palavra_no_comando_vem_antes_de_quem_so_a_tem_na_descricao(self):
        achados = cola.buscar("dns")
        self.assertEqual(achados[0].id, "win_ipconfig_dns")  # Na ordem da lista, o ipconfig /all (que só cita DNS na descrição) viria antes
        no_comando = [c for c in cola.COMANDOS if "dns" in c.comando.lower()]
        so_na_descricao = [c for c in cola.COMANDOS if c not in no_comando and "dns" in c.faz.lower()]
        self.assertTrue(so_na_descricao)
        self.assertEqual(achados, no_comando + so_na_descricao)  # E cada grupo segue a ordem da lista

    def test_filtro_de_categoria(self):
        for categoria in cola.CATEGORIAS:
            achados = cola.buscar("", categoria)
            self.assertEqual(achados, [c for c in cola.COMANDOS if c.categoria == categoria])
        for todas in (cola.TODAS, None, ""):
            self.assertEqual(cola.buscar("", todas), list(cola.COMANDOS))
        self.assertEqual(set(ids(cola.buscar("reset", cola.GIT))), {"git_reset_soft", "git_reset_hard"})
        self.assertEqual(cola.buscar("reset", cola.LINUX), [])
        with self.assertRaises(ValueError):
            cola.buscar("", "Mainframe")

    def test_simbolos_do_comando_nao_quebram_a_busca(self):
        for digitado in ("-rf", "<arquivo>", "$!", "*", "(", "\\", "%", "[a-z", "?"):
            cola.buscar(digitado)  # Não é expressão regular: nada disso pode dar erro
        self.assertIn("lin_rm", ids(cola.buscar("<arquivo>")))  # Acha o texto do jeito que está escrito
        self.assertIn("lin_grep", ids(cola.buscar('-rn "')))
        self.assertEqual(cola.buscar("$!"), [])  # O $! só está no exemplo, e a busca é pelo comando e pelo que ele faz


class TestPergunta(unittest.TestCase):
    def conferir(self, comando, pergunta):
        self.assertIs(pergunta.comando, comando)
        self.assertEqual(len(pergunta.opcoes), cola.OPCOES)
        self.assertEqual(pergunta.opcoes[pergunta.certa], comando)
        self.assertEqual(pergunta.opcoes.count(comando), 1)
        self.assertEqual({o.categoria for o in pergunta.opcoes}, {comando.categoria})  # As 3 erradas são da mesma categoria
        self.assertEqual(len({o.comando for o in pergunta.opcoes}), cola.OPCOES)  # Nenhuma opção repetida

    def test_cada_comando_vira_pergunta_com_uma_certa_e_tres_da_mesma_categoria(self):
        for semente, comando in enumerate(cola.COMANDOS):
            self.conferir(comando, cola.montar_pergunta(comando, random.Random(semente)))

    def test_sem_sorteio_dado_tambem_funciona(self):
        for comando in cola.COMANDOS[::10]:
            self.conferir(comando, cola.montar_pergunta(comando))

    def test_com_a_mesma_semente_a_pergunta_sai_sempre_igual(self):
        comando = cola.comando("lin_grep")
        primeira = cola.montar_pergunta(comando, random.Random(42))
        self.assertEqual(cola.montar_pergunta(comando, random.Random(42)), primeira)
        outras = {cola.montar_pergunta(comando, random.Random(s)) for s in range(30)}
        self.assertGreater(len(outras), 10)  # Outras sementes dão outras opções

    def test_a_certa_muda_de_lugar_e_as_erradas_variam(self):
        comando = cola.comando("git_merge")
        perguntas = [cola.montar_pergunta(comando, random.Random(s)) for s in range(200)]
        self.assertEqual({p.certa for p in perguntas}, {0, 1, 2, 3})
        erradas = {o.id for p in perguntas for o in p.opcoes if o != comando}
        self.assertGreater(len(erradas), 15)  # Não são sempre as mesmas 3
        self.assertTrue(erradas <= {c.id for c in cola.COMANDOS if c.categoria == cola.GIT})


class TestSessao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_com_a_mesma_semente_a_sessao_inteira_sai_igual(self):
        roteiro = [True, False] * 15
        a = jogar(cola.Sessao(random.Random(5)), roteiro)
        b = jogar(cola.Sessao(random.Random(5)), roteiro)
        c = jogar(cola.Sessao(random.Random(6)), roteiro)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_sem_semente_tambem_sorteia(self):
        self.assertEqual(len(jogar(cola.Sessao(), [True] * 5)), 5)

    def test_nenhum_comando_repete_ate_acabarem_todos_e_depois_recomeca(self):
        sessao = cola.Sessao(random.Random(1))
        primeira = jogar(sessao, [True] * len(cola.COMANDOS))
        self.assertEqual(sorted(primeira), sorted(c.id for c in cola.COMANDOS))  # Todos saíram, uma vez cada
        segunda = jogar(sessao, [True] * len(cola.COMANDOS))
        self.assertEqual(sorted(segunda), sorted(primeira))
        self.assertNotEqual(segunda, primeira)  # Outra ordem

    def test_o_que_errou_volta_depois_de_tres_outras_e_continua_voltando_ate_acertar(self):
        sessao = cola.Sessao(random.Random(1))
        perguntados = jogar(sessao, [False, True, True, True, False, True, True, True, True, True, True, True, True])
        errado = perguntados[0]
        self.assertEqual(cola.REVISAO_APOS, 3)
        self.assertEqual(perguntados[4], errado)  # Errou na 1ª: volta na 5ª, depois de 3 outras
        self.assertEqual(perguntados[8], errado)  # Errou de novo: volta de novo depois de 3 outras
        self.assertNotIn(errado, perguntados[1:4] + perguntados[5:8] + perguntados[9:])  # Acertou: acabou
        self.assertEqual((sessao.acertos, sessao.erros), (11, 2))

    def test_dois_erros_seguidos_voltam_na_ordem_em_que_foram_feitos(self):
        perguntados = jogar(cola.Sessao(random.Random(2)), [False, False, True, True, True, True, True, True])
        a, b = perguntados[:2]
        self.assertEqual(perguntados[4:6], [a, b])
        self.assertEqual(len(set(perguntados)), 6)

    def test_responder_so_vale_uma_vez_por_pergunta(self):
        sessao = cola.Sessao(random.Random(1))
        with self.assertRaises(ValueError):
            sessao.responder(0)  # Ainda não há pergunta
        p = sessao.proxima()
        for invalida in (-1, 4, 99):
            with self.assertRaises(ValueError):
                sessao.responder(invalida)
        self.assertIs(sessao.pergunta, p)  # A pergunta continua aberta depois de um erro de uso
        r = sessao.responder(p.certa)
        self.assertEqual((r.acertou, r.certo, r.escolhido), (True, p.comando, p.comando))
        with self.assertRaises(ValueError):
            sessao.responder(p.certa)  # Não conta duas vezes
        self.assertEqual((sessao.acertos, sessao.erros, cola.totais()), (1, 0, (1, 0)))

    def test_errar_devolve_o_certo_e_o_que_foi_escolhido(self):
        sessao = cola.Sessao(random.Random(1))
        p = sessao.proxima()
        errada = (p.certa + 1) % cola.OPCOES
        r = sessao.responder(errada)
        self.assertEqual((r.acertou, r.certo, r.escolhido), (False, p.comando, p.opcoes[errada]))
        self.assertNotEqual(r.certo, r.escolhido)
        self.assertEqual((sessao.acertos, sessao.erros, cola.totais()), (0, 1, (0, 1)))

    def test_o_placar_e_da_sessao_e_o_total_e_de_todas(self):
        primeira, segunda = cola.Sessao(random.Random(1)), cola.Sessao(random.Random(2))
        jogar(primeira, [True, True, False])
        jogar(segunda, [True, False])
        self.assertEqual(((primeira.acertos, primeira.erros), (segunda.acertos, segunda.erros)), ((2, 1), (1, 1)))
        self.assertEqual(cola.totais(), (3, 2))
        self.assertEqual(cola.texto_total(), "Você já acertou 3 de 5")


class TestTotais(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def chaves_no_banco(self):
        with cand_db._conexao() as con:
            return {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta WHERE chave LIKE 'cola_comandos:%'")}

    def test_comeca_zerado(self):
        self.assertEqual(cola.totais(), (0, 0))
        self.assertEqual(cola.texto_total(), "Você já acertou 0 de 0")
        self.assertEqual(self.chaves_no_banco(), {})

    def test_soma_acertos_e_erros_no_banco_do_app_com_o_prefixo_do_modulo(self):
        for acertou in (True, True, False, True, False):
            cola.registrar(acertou)
        self.assertEqual(cola.totais(), (3, 2))
        self.assertEqual(cola.texto_total(), "Você já acertou 3 de 5")
        self.assertEqual(self.chaves_no_banco(), {"cola_comandos:acertos": "3", "cola_comandos:erros": "2"})  # Só os totais: nada de histórico por comando

    def test_valor_estragado_no_banco_recomeca_do_zero_sem_erro(self):
        for lixo in ("lixo", "", "-5", "1.5", "[1]"):
            cand_db.meta_salvar(cola.CHAVE_ACERTOS, lixo)
            self.assertEqual(cola.totais()[0], 0, lixo)
            self.assertEqual(cola.texto_total(), "Você já acertou 0 de 0")
        cola.registrar(True)
        self.assertEqual(cola.totais(), (1, 0))

    def test_so_um_lado_gravado(self):
        cola.registrar(False)
        self.assertEqual(cola.totais(), (0, 1))
        self.assertEqual(cola.texto_total(), "Você já acertou 0 de 1")


class TestSemExecutarNada(unittest.TestCase):
    def codigo(self, nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            return arquivo.read()

    def test_o_codigo_nao_tem_como_executar_comando(self):
        for nome, permitidos in IMPORTS_PERMITIDOS.items():
            texto = self.codigo(nome)
            for proibido in PROIBIDOS_NO_CODIGO:
                self.assertNotIn(proibido.lower(), texto.lower(), f"{nome}: {proibido}")
            importados = set()
            for no in ast.walk(ast.parse(texto)):
                if isinstance(no, ast.Import):
                    importados |= {a.name for a in no.names}
                elif isinstance(no, ast.ImportFrom) and no.module:
                    importados.add(("modules." if no.level == 1 else "") + no.module)
            self.assertEqual(importados - permitidos, set(), f"{nome}: import novo precisa de revisão")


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

    def test_logica_sem_janela_tela_sem_navegador_e_sem_ia(self):
        logica, doc_logica = self.imports("cola_de_comandos")
        tela, doc_tela = self.imports("cola_de_comandos_gui")
        self.assertTrue(doc_logica and doc_tela)
        self.assertEqual([i for i in logica if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(cola_gui.abrir).bind(None)
        with self.assertRaises(TypeError):
            inspect.signature(cola_gui.abrir).bind(None, None)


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
                   # Nada de área de transferência de verdade e nada de executar comando, aconteça o que acontecer na janela
                   mock.patch.object(tkinter.Misc, "clipboard_clear"), mock.patch.object(tkinter.Misc, "clipboard_append"),
                   mock.patch.object(subprocess, "Popen", side_effect=AssertionError("executou um comando")),
                   mock.patch.object(os, "system", side_effect=AssertionError("executou um comando")),
                   mock.patch.object(os, "popen", side_effect=AssertionError("executou um comando")),
                   mock.patch.object(os, "startfile", create=True, side_effect=AssertionError("abriu um programa"))]
        for patch in patches:
            self.addCleanup(patch.stop)
            patch.start()
        self.limpar, self.anexar = tkinter.Misc.clipboard_clear, tkinter.Misc.clipboard_append

    def abrir(self, semente=1):
        """Abre a janela com o sorteio do treino controlado: nenhum teste depende da sorte."""
        original = cola.Sessao
        with mock.patch.object(cola, "Sessao", lambda: original(random.Random(semente))):
            refs = cola_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def linhas(self, refs):
        return list(refs["tabela"].get_children())

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def errada(self, refs):
        p = refs["estado"]["pergunta"]
        return p, (p.certa + 1) % cola.OPCOES

    # --- Consultar ---
    def test_abre_escondida_com_as_duas_abas_a_lista_toda_e_o_primeiro_no_painel(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "📋 Cola de comandos de TI")
        self.assertEqual(refs["abas"].get(), "Consultar")
        refs["abas"].tab("Treinar")  # Não existe aba com outro nome: daria erro
        primeiro = cola.COMANDOS[0]
        self.assertEqual(self.linhas(refs), ids(cola.COMANDOS))
        self.assertEqual(refs["contagem"].cget("text"), f"{len(cola.COMANDOS)} de {len(cola.COMANDOS)} comandos")
        self.assertEqual(refs["tabela"].selection(), (primeiro.id,))
        self.assertEqual((self.texto(refs["comando"]), self.texto(refs["exemplo"]), refs["faz"].cget("text")), (primeiro.comando, primeiro.exemplo, primeiro.faz))
        self.assertEqual(refs["tabela"].set(primeiro.id, "Categoria"), primeiro.categoria)
        self.assertEqual((refs["botao_comando"].cget("state"), refs["botao_exemplo"].cget("state"), refs["aviso_copia"].cget("text")), ("normal", "normal", ""))

    def test_digitar_filtra_na_hora_sem_acento_nem_maiuscula(self):
        refs = self.abrir()
        refs["texto_busca"].set("POLÍTICAS de grupo")
        self.assertEqual(self.linhas(refs), ["win_gpupdate", "win_gpresult"])
        self.assertEqual(refs["contagem"].cget("text"), f"2 de {len(cola.COMANDOS)} comandos")
        self.assertEqual(self.texto(refs["comando"]), "gpupdate /force")  # O primeiro resultado já aparece no painel
        refs["busca"].delete(0, "end")
        refs["busca"].insert(0, "ipconfig")  # Digitar na caixa de verdade, não só mexer na variável
        self.assertEqual(len(self.linhas(refs)), 4)
        refs["texto_busca"].set("")
        self.assertEqual(self.linhas(refs), ids(cola.COMANDOS))

    def test_categoria_filtra_junto_com_o_texto(self):
        refs = self.abrir()
        refs["escolher_categoria"]("Git")
        self.assertEqual(self.linhas(refs), ids(cola.buscar("", "Git")))
        self.assertEqual({refs["tabela"].set(i, "Categoria") for i in self.linhas(refs)}, {"Git"})
        refs["texto_busca"].set("reset")
        self.assertEqual(self.linhas(refs), ["git_reset_soft", "git_reset_hard"])
        refs["escolher_categoria"]("Linux")
        self.assertEqual(self.linhas(refs), [])
        refs["escolher_categoria"]("Todas")
        self.assertEqual(self.linhas(refs), ["git_reset_soft", "git_reset_hard"])
        refs["texto_busca"].set("")
        refs["categoria"].set("Redes")
        refs["categoria"].cget("command")("Redes")  # É o que o clique no menu chama, depois de o menu trocar o valor
        self.assertEqual(self.linhas(refs), ids(cola.buscar("", "Redes")))

    def test_sem_resultado_avisa_esvazia_o_painel_e_nao_copia_nada(self):
        refs = self.abrir()
        refs["texto_busca"].set("zzzz")
        self.assertEqual(self.linhas(refs), [])
        self.assertEqual(refs["contagem"].cget("text"), "Nenhum comando combina com “zzzz”. Tente outra palavra.")
        self.assertEqual((self.texto(refs["comando"]), self.texto(refs["exemplo"]), refs["faz"].cget("text"), refs["cuidado"].cget("text")), ("", "", "", ""))
        self.assertEqual((refs["botao_comando"].cget("state"), refs["botao_exemplo"].cget("state")), ("disabled", "disabled"))
        refs["copiar"]("comando")
        self.anexar.assert_not_called()
        refs["texto_busca"].set("ping")
        self.assertEqual(refs["botao_comando"].cget("state"), "normal")  # Voltou a ter resultado

    def test_escolher_na_lista_mostra_o_comando_o_que_faz_o_exemplo_e_o_cuidado(self):
        refs = self.abrir()
        refs["selecionar"]("lin_rm_r")
        c = cola.comando("lin_rm_r")
        self.assertEqual((self.texto(refs["comando"]), refs["faz"].cget("text"), self.texto(refs["exemplo"])), ("rm -r <pasta>", c.faz, "rm -r /tmp/teste/antiga"))
        self.assertEqual(refs["cuidado"].cget("text"), "⚠ " + c.cuidado)
        refs["selecionar"]("lin_pwd")
        self.assertEqual(refs["cuidado"].cget("text"), "")  # Sem cuidado, nada de aviso sobrando do comando anterior
        refs["tabela"].selection_set("git_clean")  # Clique de verdade na linha: o evento chama o painel
        refs["ao_selecionar"]()
        self.assertEqual(self.texto(refs["comando"]), "git clean -fd")
        self.assertTrue(refs["tabela"].bind("<<TreeviewSelect>>"))

    def test_copiar_o_comando_e_o_exemplo(self):
        refs = self.abrir()
        refs["selecionar"]("git_reset_hard")
        refs["botao_comando"].invoke()
        self.limpar.assert_called_once_with()
        self.anexar.assert_called_once_with("git reset --hard <commit>")  # Exatamente o texto, com o que você troca
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Comando copiado")
        self.anexar.reset_mock()
        refs["botao_exemplo"].invoke()
        self.anexar.assert_called_once_with("git -C projeto-teste reset --hard HEAD~1")
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Exemplo copiado")
        refs["selecionar"]("git_status")
        self.assertEqual(refs["aviso_copia"].cget("text"), "")  # O aviso era do comando anterior

    def test_o_que_se_copia_e_exatamente_o_que_esta_na_lista_de_comandos(self):
        refs = self.abrir()
        for c in cola.COMANDOS:
            refs["selecionar"](c.id)
            self.anexar.reset_mock()
            refs["botao_comando"].invoke()
            self.anexar.assert_called_once_with(c.comando)
            self.anexar.reset_mock()
            refs["botao_exemplo"].invoke()
            self.anexar.assert_called_once_with(c.exemplo)

    # --- Treinar ---
    def test_treinar_mostra_o_que_faz_e_quatro_opcoes_da_mesma_categoria(self):
        refs = self.abrir()
        p = refs["estado"]["pergunta"]
        self.assertEqual(refs["pergunta"].cget("text"), p.comando.faz)
        self.assertIn(p.comando.categoria, refs["categoria_da_pergunta"].cget("text"))
        self.assertEqual([b.cget("text") for b in refs["opcoes"]], [o.comando for o in p.opcoes])
        self.assertEqual(len(refs["opcoes"]), 4)
        self.assertEqual(refs["seguinte"].cget("state"), "disabled")
        self.assertEqual(refs["veredito"].cget("text"), "Escolha uma das opções.")
        self.assertEqual(refs["placar"].cget("text"), "Nesta sessão: 0 acertos e 0 erros")
        self.assertEqual(refs["total"].cget("text"), "Você já acertou 0 de 0")

    def test_acertar_pinta_de_verde_explica_e_conta(self):
        refs = self.abrir()
        p = refs["estado"]["pergunta"]
        padrao = refs["opcoes"][(p.certa + 1) % 4].cget("fg_color")
        refs["opcoes"][p.certa].invoke()
        self.assertEqual(refs["veredito"].cget("text"), "✔ Certo!")
        self.assertIn(f"Exemplo: {p.comando.exemplo}", refs["explicacao"].cget("text"))
        self.assertEqual(refs["opcoes"][p.certa].cget("fg_color"), cola_gui.VERDE)
        self.assertEqual(refs["opcoes"][(p.certa + 1) % 4].cget("fg_color"), padrao)  # As outras ficam como estavam
        self.assertEqual(refs["seguinte"].cget("state"), "normal")
        self.assertEqual(refs["placar"].cget("text"), "Nesta sessão: 1 acerto e 0 erros")
        self.assertEqual(refs["total"].cget("text"), "Você já acertou 1 de 1")
        self.assertEqual(cand_db.meta_obter("cola_comandos:acertos"), "1")

    def test_errar_pinta_de_vermelho_mostra_o_certo_e_o_que_voce_escolheu(self):
        refs = self.abrir()
        p, errada = self.errada(refs)
        refs["opcoes"][errada].invoke()
        escolhido = p.opcoes[errada]
        self.assertEqual(refs["veredito"].cget("text"), f"✘ Não foi esse. O certo é: {p.comando.comando}")
        explicacao = refs["explicacao"].cget("text")
        self.assertIn(f"Exemplo: {p.comando.exemplo}", explicacao)
        self.assertIn(f"O que você escolheu ({escolhido.comando}): {escolhido.faz}", explicacao)  # Explica também o comando em que clicou
        self.assertIn("volta daqui a pouco", explicacao)
        self.assertEqual((refs["opcoes"][p.certa].cget("fg_color"), refs["opcoes"][errada].cget("fg_color")), (cola_gui.VERDE, cola_gui.VERMELHO))
        self.assertEqual(refs["placar"].cget("text"), "Nesta sessão: 0 acertos e 1 erro")
        self.assertEqual(refs["total"].cget("text"), "Você já acertou 0 de 1")
        self.assertEqual(cand_db.meta_obter("cola_comandos:erros"), "1")

    def test_o_cuidado_do_comando_aparece_na_explicacao(self):
        refs = self.abrir()
        for _ in range(len(cola.COMANDOS)):  # Em uma volta toda, o comando aparece
            if refs["estado"]["pergunta"].comando.id == "lin_rm_r":
                break
            refs["opcoes"][refs["estado"]["pergunta"].certa].invoke()
            refs["proxima"]()
        self.assertEqual(refs["estado"]["pergunta"].comando.id, "lin_rm_r")
        refs["opcoes"][refs["estado"]["pergunta"].certa].invoke()
        self.assertIn("⚠ " + cola.comando("lin_rm_r").cuidado, refs["explicacao"].cget("text"))

    def test_depois_de_responder_outro_clique_nao_conta_de_novo(self):
        refs = self.abrir()
        p, errada = self.errada(refs)
        refs["opcoes"][errada].invoke()
        refs["opcoes"][p.certa].invoke()
        refs["opcoes"][errada].invoke()
        self.assertEqual((refs["sessao"].acertos, refs["sessao"].erros, cola.totais()), (0, 1, (0, 1)))
        self.assertTrue(refs["veredito"].cget("text").startswith("✘"))

    def test_proxima_traz_outra_pergunta_e_limpa_as_cores_e_a_explicacao(self):
        refs = self.abrir()
        antes, errada = self.errada(refs)
        padrao = refs["opcoes"][errada].cget("fg_color")
        refs["opcoes"][errada].invoke()
        refs["seguinte"].invoke()
        depois = refs["estado"]["pergunta"]
        self.assertNotEqual(depois.comando, antes.comando)
        self.assertEqual(refs["pergunta"].cget("text"), depois.comando.faz)
        self.assertEqual([b.cget("fg_color") for b in refs["opcoes"]], [padrao] * 4)
        self.assertEqual((refs["explicacao"].cget("text"), refs["veredito"].cget("text"), refs["seguinte"].cget("state")), ("", "Escolha uma das opções.", "disabled"))
        self.assertEqual(refs["placar"].cget("text"), "Nesta sessão: 0 acertos e 1 erro")  # O placar continua

    def test_o_que_errou_volta_na_mesma_sessao(self):
        refs = self.abrir()
        primeiro = refs["estado"]["pergunta"].comando
        refs["opcoes"][(refs["estado"]["pergunta"].certa + 1) % 4].invoke()
        vistos = []
        for _ in range(cola.REVISAO_APOS + 1):
            refs["proxima"]()
            vistos.append(refs["estado"]["pergunta"].comando)
            refs["opcoes"][refs["estado"]["pergunta"].certa].invoke()
        self.assertEqual(vistos[-1], primeiro)
        self.assertNotIn(primeiro, vistos[:-1])

    def test_o_total_de_sempre_continua_ao_reabrir_e_o_placar_zera(self):
        refs = self.abrir()
        refs["opcoes"][refs["estado"]["pergunta"].certa].invoke()
        refs["proxima"]()
        refs["opcoes"][(refs["estado"]["pergunta"].certa + 1) % 4].invoke()
        refs["dialogo"].destroy()
        outra = self.abrir()
        self.assertEqual(outra["placar"].cget("text"), "Nesta sessão: 0 acertos e 0 erros")
        self.assertEqual(outra["total"].cget("text"), "Você já acertou 1 de 2")

    # --- Geral ---
    def test_o_conteudo_de_cada_aba_cabe_na_altura_da_janela(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada aba pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        for nome in ("Consultar", "Treinar"):
            self.assertLessEqual(refs["abas"].tab(nome).winfo_reqheight() / escala, 560, nome)  # A janela tem 680; o título das abas e o Fechar ocupam uns 90

    def test_o_painel_de_qualquer_comando_cabe_na_aba_consultar(self):
        """Texto comprido de 'o que faz', de exemplo ou de cuidado não pode empurrar os botões de copiar para fora da janela."""
        refs = self.abrir()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        piores = []
        for c in cola.COMANDOS:
            refs["selecionar"](c.id)
            refs["dialogo"].update_idletasks()
            piores.append((refs["abas"].tab("Consultar").winfo_reqheight() / escala, c.id))
        self.assertLessEqual(max(piores)[0], 560, max(piores))

    def test_a_explicacao_mais_longa_do_treino_tambem_cabe_na_aba(self):
        """O pior caso: errar uma pergunta de descrição comprida, cujo comando tem exemplo e cuidado compridos e cuja opção escolhida também tem descrição comprida."""
        refs = self.abrir()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        maiores = sorted(cola.COMANDOS, key=lambda c: -(len(c.faz) + len(c.exemplo) + len(c.cuidado)))[:12]
        medidas = []
        for c in maiores:
            comprida = max((o for o in cola.COMANDOS if o.categoria == c.categoria and o != c), key=lambda o: len(o.faz))
            p = cola.Pergunta(c, (c, comprida, *[o for o in cola.COMANDOS if o.categoria == c.categoria and o not in (c, comprida)][:2]), 0)
            refs["sessao"].pergunta = refs["estado"]["pergunta"] = p
            refs["estado"]["resultado"] = None
            refs["pergunta"].configure(text=c.faz)
            for botao, o in zip(refs["opcoes"], p.opcoes):
                botao.configure(text=o.comando)
            refs["escolher"](1)  # Erra de propósito: é a explicação mais comprida
            refs["dialogo"].update_idletasks()
            medidas.append(refs["abas"].tab("Treinar").winfo_reqheight() / escala)
        self.assertLessEqual(max(medidas), 560, medidas)

    def test_esc_fecha_e_nada_foi_executado(self):
        refs = self.abrir()
        self.assertTrue(refs["dialogo"].bind("<Escape>"))
        subprocess.Popen.assert_not_called()
        os.system.assert_not_called()


if __name__ == "__main__":
    unittest.main()
