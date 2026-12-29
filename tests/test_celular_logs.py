"""Celular: Logs do sistema (modules/celular_logs.py): as últimas linhas do log do app com a mais nova embaixo, os filtros por botão, a busca por texto, a limpeza de contatos,
chaves e caminhos, o log gigante ou ilegível, os dados ruins que chegam do celular e a garantia de que nada é apagado nem mudado.
O log é um arquivo temporário com linhas inventadas; nomes, e-mails, telefones e chaves de exemplo."""
import hashlib
import os
import re
import tempfile
import time
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.apagar_dados as apagar_dados
import modules.celular_logs as logs
import modules.celular_painel as painel
import modules.celular_telas as celular
import modules.diagnostico as diagnostico
from modules.utils import REGEX_EMAIL

ZEROS = "0" * 4  # O telefone de exemplo é montado aqui: nenhum arquivo do projeto guarda número de telefone escrito por extenso
FONE = f"(61) 9{ZEROS}-{ZEROS}"
CAMINHO = r"C:\Users\usuario\Documentos\curriculo.pdf"
CHAVE_DO_GOOGLE = "AIza" + "a" * 30
CHAVE_DA_ANTHROPIC = "sk-ant-" + "x" * 30
TOKEN_DO_BOT = "1234" + "5678" + ":" + "b" * 30
SENHA = "senha=" + "Inventada" + "Para" + "Teste"
RH, VAGAS = "rh@empresa-exemplo.com.br", "vagas@example.com"

# O log do app em miniatura, da linha mais antiga para a mais nova. A hora da linha (os 16 primeiros letras) a identifica nos testes.
INICIO = "[28/12 08:00:01] App iniciado"
ERRO = "[28/12 08:00:10] ⛔ Erro ao abrir a planilha de vagas"
AVISO = "[28/12 08:01:00] ⚠ Aviso: a internet caiu por um minuto"
ZAP = "[28/12 08:02:00] WhatsApp: mensagem pronta para a vaga 'Analista de Suporte'"
ENVIO = f"[28/12 08:03:00] Enviando para {RH} (currículo de Joana Exemplo)"
CAIXA = "[28/12 08:04:00] Caixa de entrada do Gmail verificada: 3 mensagens novas"
FALHA = "[28/12 08:05:00] Falha no IMAP: tempo esgotado"
SALVO = f"[28/12 08:06:00] Log de envio salvo: {VAGAS} - Sucesso"
IA = "[28/12 08:07:00] ✔ Gemini respondeu em 2 s"
DADOS = f"Contato {RH}, fone {FONE}, arquivo {CAMINHO}, chave {CHAVE_DO_GOOGLE}, ia {CHAVE_DA_ANTHROPIC}, bot {TOKEN_DO_BOT}, fim {SENHA}"  # A senha por último: o que ela come é o resto da linha
DADOS_LIMPOS = "Contato [e-mail], fone [telefone], arquivo [caminho], chave [segredo], ia [segredo], bot [segredo], fim [segredo]"
SEGREDOS = "[28/12 08:08:00] " + DADOS
LOG = (INICIO, ERRO, AVISO, ZAP, ENVIO, CAIXA, FALHA, SALVO, IA, SEGREDOS)


def hora(linha):
    return linha[:16]


def numerada(n, tamanho=0):
    """Uma linha do log com o número no começo, para conferir a ordem e o corte; `tamanho` a deixa comprida."""
    return f"[28/12 08:00:00] linha numero {n:03d} " + "y" * tamanho


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    """Todo texto que a tela mostra, bloco por bloco (rótulos e explicações dos botões também)."""
    saida = []
    for b in tela["blocos"]:
        saida += [b[c] for c in ("texto", "rotulo") if c in b]
        saida += [x for i in b.get("itens", []) for x in (i["rotulo"], i["detalhe"])]
    return saida


def _tudo(tela):
    return "\n".join(_textos(tela))


def _toques(tela):
    """(rótulo, ação, dados) de tudo que dá para tocar: botões e opções."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] == "botao":
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _linhas_do_log(tela):
    """As linhas do log que a tela mostra, na ordem da tela (a de baixo é a mais nova)."""
    avisos = ("Mostrando as últimas", "Nada encontrado", "O log está vazio")
    textos = [b["texto"] for b in _blocos(tela, "texto") if b["texto"] != logs.RODAPE and not b["texto"].startswith(avisos)]
    return [linha for texto in textos for linha in texto.split("\n")]


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.pasta = apagar_dados.pasta_de_dados()  # A pasta temporária do ambiente: ali fica o log do teste, nunca o do app
        self.caminho = os.path.join(self.pasta, painel.ARQUIVO_DO_LOG)
        # Como será depois da junção: a função na lista do celular, para o teste passar pelo motor de verdade
        for patcher in (mock.patch.object(celular, "ADAPTADORES", (*[a for a in celular.ADAPTADORES if a != "celular_logs"], "celular_logs")),
                        mock.patch.dict(celular._cache, {"modulos": None})):
            patcher.start()
            self.addCleanup(patcher.stop)

    def escrever(self, *linhas):
        self.escrever_bytes(("\n".join(linhas) + "\n").encode("utf-8"))

    def escrever_bytes(self, dados):
        with open(self.caminho, "wb") as arquivo:
            arquivo.write(dados)

    def abrir(self):
        return celular.agir(logs.ID)

    def ver(self, filtro="tudo", busca=""):
        """O toque como a página manda: pelo motor de telas, que confere o nome da ação, o tamanho dos dados e a tela devolvida."""
        return celular.agir(logs.ID, "ver", {"f": filtro}, {"busca": busca})

    def sem_segredo(self, tela):
        """Nada na tela que o log escondeu: e-mail, telefone, caminho de pasta, chave, token nem senha."""
        texto = _tudo(tela)
        for segredo in (RH, VAGAS, FONE, CAMINHO, "usuario", "curriculo.pdf", CHAVE_DO_GOOGLE, CHAVE_DA_ANTHROPIC, TOKEN_DO_BOT, SENHA, "InventadaParaTeste"):
            self.assertNotIn(segredo, texto)
        self.assertIsNone(re.search(REGEX_EMAIL, texto), texto)
        self.assertIsNone(re.search(r"\d{8,}", texto), texto)


class TestFuncao(Base):
    def test_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(logs.ID, r"^[a-z0-9_]{1,40}$")
        self.assertEqual((logs.ID, logs.TITULO), ("logs", "📜 Logs do sistema"))
        self.assertGreaterEqual(len(logs.RESUMO), 25)
        self.assertTrue(callable(logs.abrir) and callable(logs.agir))

    def test_nao_repete_id_nem_emoji_de_outra_funcao(self):
        todas = celular.funcoes()
        outras = [f for f in todas if f.ID != logs.ID]
        self.assertEqual(len(todas), len(outras) + 1)
        self.assertNotIn(logs.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_lupa_acha_a_funcao_pelas_palavras_do_log(self):
        for palavra in ("log", "logs", "sistema", "erros", "avisos", "whatsapp", "gmail", "e-mail", "filtre", "atualize", "chaves"):
            with self.subTest(palavra):
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")
                self.assertIn(logs.ID, [i.get("funcao") for i in lista["itens"]])


class TestTela(Base):
    def test_sem_log_diz_que_esta_vazio_e_ainda_mostra_os_botoes(self):
        tela = self.abrir()  # O arquivo do teste ainda nem existe
        self.assertIn("O log está vazio ou ainda não existe.", _tudo(tela))
        self.assertEqual(_linhas_do_log(tela), [])
        self.assertEqual([r for r, *_ in _toques(tela)], ["🔄 Atualizar", "✔ Tudo", "⚠ Só erros e avisos", "WhatsApp", "E-mail", "Gmail / Caixa de entrada", "🔎 Procurar", "🔄 Atualizar"])
        self.assertFalse(tela["manter"])  # Abrir a função começa do topo
        self.escrever_bytes(b"")  # O arquivo existe, mas sem nada: a mesma resposta
        self.assertIn("O log está vazio ou ainda não existe.", _tudo(self.abrir()))
        self.escrever("", "   ", "")  # E só linhas em branco também
        self.assertEqual(_linhas_do_log(self.abrir()), [])

    def test_mostra_as_ultimas_60_com_a_mais_nova_embaixo_e_ignora_linha_em_branco(self):
        self.escrever(*[linha for n in range(100) for linha in (numerada(n), "")])  # Uma linha em branco depois de cada uma
        tela = self.abrir()
        self.assertEqual(_linhas_do_log(tela), [numerada(n) for n in range(40, 100)])
        self.assertIn("Mostrando as últimas 60 linha(s); a de baixo é a mais nova.", _tudo(tela))
        self.escrever(*[numerada(n) for n in range(7)])
        tela = self.abrir()
        self.assertEqual(_linhas_do_log(tela), [numerada(n) for n in range(7)])  # Com menos de 60, mostra todas
        self.assertIn("Mostrando as últimas 7 linha(s)", _tudo(tela))

    def test_linhas_compridas_cabem_no_motor_e_a_mais_nova_nao_e_cortada(self):
        self.escrever(*[numerada(n, 400) for n in range(80)])
        bruto = logs.abrir()
        tela = self.abrir()
        mostradas = _linhas_do_log(tela)
        self.assertEqual(len(mostradas), logs.LINHAS)
        self.assertEqual([m[:34] for m in mostradas][-1], numerada(79)[:34])  # A última linha chegou à tela
        self.assertTrue(all(len(m) <= painel.MAX_LINHA for m in mostradas))
        self.assertEqual([b.get("texto") for b in bruto["blocos"]], [b.get("texto") for b in celular.validar(bruto)["blocos"]])  # O motor não cortou nada
        self.assertLessEqual(max(len(b["texto"]) for b in _blocos(bruto, "texto")), 6000)
        self.assertEqual([len(b["texto"].split("\n")) for b in _blocos(tela, "texto")[1:-1]], [20, 20, 20])  # Três blocos de 20 linhas
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_byte_ruim_no_arquivo_nao_derruba(self):
        self.escrever_bytes(b"[28/12 08:00:00] caf\xe9 aberto\n[28/12 08:00:01] tudo certo\n")
        tela = self.abrir()
        self.assertEqual(_linhas_do_log(tela), ["[28/12 08:00:00] caf\ufffd aberto", "[28/12 08:00:01] tudo certo"])
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [])

    def test_arquivo_gigante_le_so_o_fim(self):
        enchimento = "[28/12 08:00:00] linha de enchimento do log " + "." * 50 + "\n"
        self.escrever_bytes(("PRIMEIRA LINHA ANTIGA\n" + enchimento * 25_000 + "ULTIMA LINHA NOVA\n").encode())  # Uns 2,4 MB: passa dos 2 MB que se leem
        self.assertGreater(os.path.getsize(self.caminho), 2_100_000)
        comeco = time.perf_counter()
        ultimas = _linhas_do_log(self.ver())
        achou_a_nova = _linhas_do_log(self.ver(busca="ultima linha"))
        achou_a_antiga = self.ver(busca="primeira linha")
        self.assertLess(time.perf_counter() - comeco, 10)
        self.assertEqual((ultimas[-1], len(ultimas), achou_a_nova), ("ULTIMA LINHA NOVA", 60, ["ULTIMA LINHA NOVA"]))
        self.assertEqual(_linhas_do_log(achou_a_antiga), [])  # Ficou fora do que se lê
        self.assertIn("Nada encontrado com esse filtro e essa busca.", _tudo(achou_a_antiga))

    def test_le_o_log_da_pasta_de_dados_na_hora_e_so_ele(self):
        self.assertTrue(self.pasta.startswith(self.ambiente.pasta.name))  # Nunca o autocandidato.log de verdade
        self.escrever(INICIO)
        with mock.patch.object(logs.diagnostico, "ler_log", wraps=diagnostico.ler_log) as lido:
            self.assertEqual(_linhas_do_log(self.abrir()), [INICIO])
        self.assertEqual(lido.call_args.args[0], self.caminho)
        with tempfile.TemporaryDirectory() as outra, mock.patch.object(logs.apagar_dados, "pasta_de_dados", return_value=outra):
            with open(os.path.join(outra, "autocandidato.log"), "w", encoding="utf-8") as arquivo:
                arquivo.write(AVISO + "\n")
            self.assertEqual(_linhas_do_log(self.abrir()), [AVISO])  # A pasta é perguntada a cada toque, não guardada


class TestFiltros(Base):
    def setUp(self):
        super().setUp()
        self.escrever(*LOG)

    def test_cada_filtro_mostra_so_as_linhas_dele(self):
        esperado = {"tudo": LOG, "problemas": (ERRO, AVISO, FALHA), "whatsapp": (ZAP,), "email": (ENVIO, CAIXA, FALHA, SALVO), "gmail": (CAIXA, FALHA)}
        for filtro, linhas in esperado.items():
            with self.subTest(filtro):
                self.assertEqual([hora(m) for m in _linhas_do_log(self.ver(filtro))], [hora(m) for m in linhas])
        self.assertEqual([hora(m) for m in _linhas_do_log(self.abrir())], [hora(m) for m in LOG])  # Ao abrir é Tudo

    def test_so_erros_e_avisos_junta_o_que_a_pagina_do_pc_chama_de_erros_e_de_avisos(self):
        pc = {nome: {hora(m) for m in diagnostico.ler_log(self.caminho, 500, nome)} for nome in ("Erros", "Avisos", "WhatsApp", "E-mail")}
        self.assertEqual(pc["Erros"] | pc["Avisos"], {hora(m) for m in _linhas_do_log(self.ver("problemas"))})
        self.assertEqual(pc["WhatsApp"], {hora(m) for m in _linhas_do_log(self.ver("whatsapp"))})
        self.assertEqual(pc["E-mail"], {hora(m) for m in _linhas_do_log(self.ver("email"))})
        self.assertEqual([f[1] for f in logs.FILTROS], ["Tudo", "⚠ Só erros e avisos", "WhatsApp", "E-mail", "Gmail / Caixa de entrada"])

    def test_o_filtro_escolhido_aparece_marcado_e_vai_nos_botoes(self):
        for codigo, rotulo, _ in logs.FILTROS:
            with self.subTest(codigo):
                toques = _toques(self.ver(codigo))
                marcados = [r for r, *_ in toques if r.startswith("✔ ")]
                self.assertEqual(marcados, ["✔ " + rotulo])
                self.assertEqual({a for _, a, _ in toques}, {"ver"})  # Tudo é só ver de novo
                self.assertEqual([d for r, _, d in toques if r in ("🔄 Atualizar", "🔎 Procurar")], [{"f": codigo}] * 3)  # Atualizar de cima, Procurar e Atualizar de baixo
        self.assertEqual([d["f"] for _, _, d in _toques(self.ver())], ["tudo", "tudo", "problemas", "whatsapp", "email", "gmail", "tudo", "tudo"])

    def test_a_busca_ignora_acento_e_maiuscula_e_junta_com_o_filtro(self):
        achados = lambda filtro, busca: [hora(m) for m in _linhas_do_log(self.ver(filtro, busca))]
        self.assertEqual(achados("tudo", "CURRICULO de joana"), [hora(ENVIO)])  # O log tem "currículo": a busca vale sem acento
        self.assertEqual(achados("tudo", "internet"), [hora(AVISO)])
        self.assertEqual(achados("tudo", "  gemini  "), [hora(IA)])  # Espaços do começo e do fim saem
        self.assertEqual(achados("email", "gmail"), [hora(CAIXA)])  # Filtro e texto, os dois
        self.assertEqual(achados("whatsapp", "gmail"), [])
        self.assertEqual(achados("problemas", "imap"), [hora(FALHA)])
        self.assertEqual(achados("tudo", "imap tempo"), [])  # No meio, o espaço conta

    def test_a_busca_pode_ter_letra_de_regex_e_texto_enorme(self):
        achados = lambda busca: _linhas_do_log(self.ver("tudo", busca))
        for busca in ("[a-z", ".*", "^", "$", "+", "?", "a{2", "|", "(?P<x>", "(sem fechar"):  # Nenhuma destas está no log, e nenhuma vira expressão
            with self.subTest(busca):
                self.assertEqual(achados(busca), [])
        self.assertEqual([hora(m) for m in achados("(")], [hora(ENVIO), hora(SEGREDOS)])  # Só as linhas que têm mesmo um parêntese
        self.assertEqual([hora(m) for m in achados("\\")], [hora(SEGREDOS)])  # E a única com uma barra invertida (o caminho de pasta)
        self.assertEqual(len(achados("")), len(LOG))
        self.escrever("[28/12 08:00:00] abriu a.b.c (1)", "[28/12 08:00:01] abriu abc 1")
        self.assertEqual(achados("a.b"), ["[28/12 08:00:00] abriu a.b.c (1)"])  # O ponto é um ponto
        self.assertEqual(achados("(1)"), ["[28/12 08:00:00] abriu a.b.c (1)"])
        tela = self.ver("tudo", "z" * 5000)
        self.assertEqual(_blocos(tela, "campo")[0]["valor"], "z" * logs.MAX_BUSCA)  # O que se mostra no campo é o que se usou
        self.assertIn("Nada encontrado com esse filtro e essa busca.", _tudo(tela))

    def test_a_busca_vem_do_campo_com_ate_60_letras_e_volta_para_o_campo(self):
        tela = self.ver("email", "  caixa de entrada  ")
        campo = _blocos(tela, "campo")[0]
        self.assertEqual((campo["nome"], campo["valor"]), ("busca", "caixa de entrada"))
        self.assertEqual(_linhas_do_log(tela), [CAIXA])
        self.assertEqual(len(_blocos(self.ver("tudo", "a" * 61), "campo")[0]["valor"]), 60)
        self.assertEqual(_blocos(self.abrir(), "campo")[0]["valor"], "")

    def test_a_busca_e_o_filtro_olham_o_log_inteiro_antes_de_pegar_as_60_ultimas(self):
        self.escrever(numerada(0) + "raro", *[numerada(n) for n in range(1, 200)])
        self.assertEqual(len(_linhas_do_log(self.ver("tudo", "raro"))), 1)  # A linha 0 está muito antes das 60 mais novas
        self.escrever(*[ERRO.replace("Erro", f"Erro {n:03d}") for n in range(100)], *[numerada(n) for n in range(100)])
        tela = self.ver("problemas")
        self.assertEqual([m.split("⛔ ")[1] for m in _linhas_do_log(tela)], [f"Erro {n:03d} ao abrir a planilha de vagas" for n in range(40, 100)])  # As 60 últimas dos erros, não das 60 do fim
        self.assertIn("Mostrando as últimas 60 linha(s)", _tudo(tela))

    def test_nada_encontrado_e_diferente_de_log_vazio(self):
        for tela in (self.ver("whatsapp", "zzz"), self.ver("tudo", "zzz")):
            self.assertIn("Nada encontrado com esse filtro e essa busca.", _tudo(tela))
            self.assertNotIn("O log está vazio", _tudo(tela))
            self.assertEqual(_linhas_do_log(tela), [])
        self.escrever(INICIO)
        self.assertIn("Nada encontrado com esse filtro e essa busca.", _tudo(self.ver("gmail")))


class TestLimpeza(Base):
    def test_email_telefone_caminho_chaves_token_e_senha_nunca_aparecem(self):
        self.escrever(INICIO, SEGREDOS)
        tela = self.abrir()
        self.sem_segredo(tela)
        self.assertEqual(_linhas_do_log(tela), [INICIO, "[28/12 08:08:00] " + DADOS_LIMPOS])  # O que não tem segredo fica como está

    def test_a_limpeza_vale_em_todos_os_filtros_e_na_busca(self):
        self.escrever("[28/12 08:00:00] ⛔ Erro no WhatsApp e no e-mail do Gmail (aviso): " + DADOS)  # Entra em todos os filtros
        for filtro, _, _ in logs.FILTROS:
            with self.subTest(filtro):
                tela = self.ver(filtro)
                self.assertEqual(len(_linhas_do_log(tela)), 1)
                self.sem_segredo(tela)
        for busca in ("empresa-exemplo", "9" + ZEROS, "curriculo.pdf", "AIza"):
            with self.subTest(busca):
                tela = self.ver("tudo", busca)
                self.assertEqual(len(_linhas_do_log(tela)), 1)  # A busca acha pelo texto de verdade do log...
                self.sem_segredo(tela)  # ...mas a tela mostra a linha limpa

    def test_numero_comprido_e_linha_comprida_ficam_curtos(self):
        self.escrever(f"[28/12 08:00:00] {'1' * 3 + '4' * 3 + '5' * 3} protocolo " + "palavra " * 100)
        linha = _linhas_do_log(self.abrir())[0]
        self.assertEqual(len(linha), painel.MAX_LINHA)
        self.assertIn("[número] protocolo palavra", linha)

    def test_linha_gigante_e_rapida_e_curta(self):
        self.escrever(INICIO, "[28/12 09:00:00] Contato " + "a" * 100_000, "[28/12 09:00:01] " + f"Contato {RH} e mais " + "z" * 5000, FALHA)
        comeco = time.perf_counter()
        tela = self.abrir()
        self.assertLess(time.perf_counter() - comeco, 1.5)  # A máscara de e-mail demora ao quadrado num texto sem fim: só o começo da linha passa por ela
        mostradas = _linhas_do_log(tela)
        self.assertEqual((mostradas[0], mostradas[-1]), (INICIO, FALHA))
        self.assertTrue(all(len(m) <= painel.MAX_LINHA for m in mostradas))
        self.assertEqual(mostradas[2], "[28/12 09:00:01] Contato [e-mail] e mais")  # O e-mail da linha gigante também sai
        self.sem_segredo(tela)

    def test_email_partido_no_corte_da_linha_gigante_nao_vaza_pedaco(self):
        # Um caminho enorme encolhe para '[caminho]' e puxa para perto do começo o que vem depois dele: o pedaço de e-mail que o corte deixa no fim apareceria na tela
        for onde in range(logs.MAX_ANTES_DE_LIMPAR - 30, logs.MAX_ANTES_DE_LIMPAR + 2):  # O e-mail começa em cada uma das colunas perto do corte
            with self.subTest(onde=onde):
                self.escrever("C:\\" + "a" * (onde - 4) + " maria.exemplo@example.com " + "z" * 3000)
                linha = _linhas_do_log(self.abrir())[0]
                self.assertIn(linha, ("[caminho]", "[caminho] [e-mail]"))  # O e-mail inteiro vira [e-mail]; o partido some


class TestSoLeitura(Base):
    def foto(self):
        """O log (conteúdo e hora da última mudança) e os arquivos da pasta de dados como estão agora."""
        with open(self.caminho, "rb") as arquivo:
            return hashlib.sha256(arquivo.read()).hexdigest(), os.stat(self.caminho).st_mtime_ns, sorted(os.listdir(self.pasta))

    def test_o_log_e_a_pasta_ficam_iguais_depois_de_tocar_em_tudo(self):
        self.escrever(*LOG)
        antes = self.foto()
        self.abrir()
        for f, busca in [(f, b) for f, _, _ in logs.FILTROS for b in ("", "erro", "zzz")]:
            for _, acao, dados in _toques(self.ver(f, busca)):
                celular.agir(logs.ID, acao, dados, {"busca": busca})  # Cada botão de cada tela
        self.assertEqual(self.foto(), antes)

    def test_so_ha_uma_acao_e_nenhum_botao_apaga_ou_envia(self):
        self.escrever(*LOG)
        telas = [self.abrir()] + [self.ver(f) for f, _, _ in logs.FILTROS]
        todos = [t for tela in telas for t in _toques(tela)]
        self.assertEqual({a for _, a, _ in todos}, {"ver"})
        self.assertFalse([r for r, *_ in todos if re.search(r"apagar|excluir|remover|limpar|deletar|enviar|zerar", r, re.I)])
        self.assertFalse([b for tela in telas for b in _blocos(tela, "botao") if b.get("funcao")])  # Nenhum botão leva para outra função

    def test_o_arquivo_que_nao_existe_nao_e_criado(self):
        self.abrir()
        self.ver("gmail", "x")
        self.assertFalse(os.path.exists(self.caminho))


class TestEntradaRuim(Base):
    def test_filtro_que_nao_existe_e_erro(self):
        self.escrever(*LOG)
        for ruim in ("erros", "Tudo", "", None, 5, True, ["tudo"], {"f": "tudo"}, "tudo ", "a" * 100):
            with self.assertRaises(ValueError, msg=f"f={ruim!r}") as erro:
                logs.agir("ver", {"f": ruim}, {})
            self.assertEqual(str(erro.exception), "esse filtro não existe")

    def test_acao_desconhecida_e_erro(self):
        for acao in ("apagar", "limpar", "filtrar", "buscar", "abrir", "VER", ""):
            with self.assertRaises(ValueError, msg=acao) as erro:
                logs.agir(acao, {}, {})
            self.assertEqual(str(erro.exception), "essa ação não existe")
        with self.assertRaises(ValueError):
            celular.agir(logs.ID, "Ação Inválida", {}, {})  # O motor também barra o nome fora do formato
        with self.assertRaises(ValueError):
            celular.agir(logs.ID, "ver", {"f": "x" * 3000}, {})  # E dados grandes demais

    def test_campos_que_nao_servem_sao_ignorados_pelo_motor(self):
        self.escrever(*LOG)
        tela = celular.agir(logs.ID, "ver", {}, {"busca": 5, "nome ruim": "z", "outro": ["a"]})
        self.assertEqual((_blocos(tela, "campo")[0]["valor"], len(_linhas_do_log(tela))), ("", len(LOG)))
        tela = celular.agir(logs.ID, "ver", {"outra": "coisa"}, [("busca", "gmail")])  # Campos que nem são um dicionário
        self.assertEqual(len(_linhas_do_log(tela)), len(LOG))

    def test_pelo_motor_cada_tela_cabe_e_o_manter_segue_a_regra(self):
        self.escrever(*[numerada(n, 150) for n in range(300)])
        telas = [self.abrir(), *[self.ver(f) for f, _, _ in logs.FILTROS], self.ver("tudo", "numero 29")]
        for tela in telas:
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertEqual([t["manter"] for t in telas], [False] + [True] * (len(telas) - 1))  # Atualizar e filtrar não levam ao topo


if __name__ == "__main__":
    unittest.main()
