"""Documentação de TI: as 6 situações (estrutura e gabarito), a conferência de cada tipo de documento (runbook, POP e post-mortem) com exemplos bons e ruins, a nota
e a conta dela, a melhor nota no banco do app (e só ela, nunca o texto digitado), a janela escondida e a função no celular. Tudo local: pasta temporária, sem
internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import inspect
import os
import re
import sqlite3
import time
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_documentacao_ti as celular_doc
import modules.celular_telas as celular
import modules.documentacao_ti as dt
import modules.documentacao_ti_gui as dt_gui
from modules.utils import remover_acentos

PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_DOS_MODULOS = os.path.join(PASTA, "modules")
ADAPTADORES_REAIS = celular.ADAPTADORES  # A lista de verdade, antes de os testes trocarem por uma só com esta função
PALAVRAS_DA_LUPA = ("documentacao", "runbook", "post-mortem", "culpados")
RUNBOOK, POP, POSTMORTEM = "fila_impressao", "usuario_novo", "sistema_fora"  # Uma situação de cada tipo (as outras três são parecidas)
TITULOS = {  # Os títulos de seção, exatamente como estão nos documentos-modelo de cada tipo
    "runbook": ["Objetivo e quando usar", "Pré-requisitos e acessos", "Sintomas (como perceber)", "Diagnóstico passo a passo", "Correção", "Como confirmar que resolveu",
                "Se não resolver", "Dono e data da última revisão"],
    "pop": ["Objetivo", "Quem pode executar e o que precisa ter", "Avisos de risco", "Passos", "Como conferir no fim", "Como desfazer", "Histórico de versões"],
    "postmortem": ["Resumo", "Impacto", "Linha do tempo", "Causa raiz (5 porquês)", "O que funcionou", "O que não funcionou", "Ações corretivas", "Lições"],
}


def modelo(situacao_id):
    return dt.situacao(situacao_id).modelo


def item(situacao_id, chave, texto):
    return {i.chave: i for i in dt.conferir(situacao_id, texto).itens}[chave]


def pontos(situacao_id, chave, texto):
    return item(situacao_id, chave, texto).pontos


def blocos(texto, tipo):
    """(o que vem antes do primeiro título, [(título, texto do bloco com o título)]) de um documento-modelo."""
    antes, atual, achados = [], None, []
    for linha in texto.split("\n"):
        if linha in TITULOS[tipo]:
            atual = [linha]
            achados.append((linha, atual))
        elif atual is None:
            antes.append(linha)
        else:
            atual.append(linha)
    return "\n".join(antes), [(titulo, "\n".join(linhas)) for titulo, linhas in achados]


def sem_secao(texto, tipo, titulo):
    antes, achados = blocos(texto, tipo)
    return "\n".join([antes] + [bloco for t, bloco in achados if t != titulo])


def so_o_titulo(texto, tipo, titulo):
    """O documento com o título da seção, mas sem nada escrito embaixo dele."""
    antes, achados = blocos(texto, tipo)
    return "\n".join([antes] + [t if t == titulo else bloco for t, bloco in achados])


def com_titulos(texto, tipo, transformar):
    return "\n".join(transformar(linha) if linha in TITULOS[tipo] else linha for linha in texto.split("\n"))


def segredos_de_exemplo():
    """Segredos falsos montados na hora: o arquivo do teste não tem nenhuma chave de verdade escrita por inteiro (a faxina de privacidade confundiria)."""
    return {
        "chave do Google": "AIza" + "x" * 35,
        "token do GitHub": "gh" + "p_" + "a" * 36,
        "chave sk": "sk" + "-" + "b" * 30,
        "token do Slack": "xox" + "b-" + "1" * 12 + "-" + "a" * 12,
        "chave da AWS": "AKIA" + "Q" * 16,
        "token JWT": "eyJ" + "a" * 10 + "." + "b" * 10 + "." + "c" * 10,
        "chave privada": "-----BEGIN " + "RSA PRIVATE KEY" + "-----",
        "token Bearer": "Bearer " + "a1" * 15,
        "endereço com usuário e senha": "https://" + "admin" + ":" + "Senha123" + "@" + "servidor/pasta",
    }


def tela_blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def texto_da_tela(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))


class TestSituacoes(unittest.TestCase):
    def test_sao_seis_duas_de_cada_tipo_com_id_titulo_pedido_fatos_e_modelo(self):
        self.assertEqual(len(dt.SITUACOES), 6)
        self.assertEqual(len({s.id for s in dt.SITUACOES}), 6)
        self.assertEqual(sorted(s.tipo for s in dt.SITUACOES), ["pop", "pop", "postmortem", "postmortem", "runbook", "runbook"])
        for s in dt.SITUACOES:
            self.assertRegex(s.id, r"^[a-z0-9_]{1,30}$")
            self.assertRegex(s.titulo, r"^\S+ \S.*$")  # O emoji, um espaço e o nome
            self.assertLessEqual(len(s.titulo), 34, s.id)  # Cabe na lista de 340 de largura, com a nota ao lado
            self.assertGreater(len(s.pedido), 80, s.id)
            self.assertGreaterEqual(len(s.fatos), 9, s.id)
            self.assertIn(s.tipo, dt.TIPOS)
            self.assertTrue(s.modelo.strip(), s.id)
            self.assertEqual(dt.situacao(s.id), s)
            self.assertEqual(dt.tipo_da(s.id), dt.TIPOS[s.tipo])
            self.assertLessEqual(len(dt.relato(s)), celular.MAX_TEXTO, s.id)  # Cabe num bloco de texto do celular sem ser cortado
            for fato in s.fatos:
                self.assertGreater(len(fato), 20, s.id)
        self.assertEqual(len({s.titulo.split()[0] for s in dt.SITUACOES}), 6)  # Cada situação com o seu emoji
        for ruim in ("nao_existe", None, "", 3):
            with self.assertRaises(ValueError):
                dt.situacao(ruim)

    def test_cada_tipo_tem_as_secoes_na_ordem_e_os_pontos_dos_itens_somam_cem(self):
        self.assertEqual(list(dt.TIPOS), ["runbook", "pop", "postmortem"])
        self.assertEqual([len(tipo.secoes) for tipo in dt.TIPOS.values()], [8, 6, 8])
        self.assertEqual([s.nome for s in dt.TIPOS["runbook"].secoes][:3], ["Objetivo e quando usar", "Pré-requisitos e acessos", "Sintomas (como perceber)"])
        self.assertEqual([s.nome for s in dt.TIPOS["pop"].secoes][:3], ["Objetivo", "Quem pode executar e o que precisa ter", "Passos"])
        self.assertEqual([s.nome for s in dt.TIPOS["postmortem"].secoes][2:4], ["Linha do tempo", "Causa raiz"])
        for tipo in dt.TIPOS.values():
            self.assertEqual(len({s.chave for s in tipo.secoes}), len(tipo.secoes))
            for secao in tipo.secoes:
                self.assertTrue(secao.nome and secao.precisa and secao.apelidos, secao.chave)
            self.assertEqual(len(tipo.tambem), 2)
            texto = dt.texto_das_secoes(tipo.id)
            for secao in tipo.secoes:
                self.assertIn(secao.nome, texto)
            for dica in tipo.tambem:
                self.assertIn(dica, texto)
        for tipo_id, itens in dt.ITENS.items():
            self.assertEqual(sum(maximo for _, _, maximo in itens), 100, tipo_id)
            self.assertEqual(len({chave for chave, _, _ in itens}), len(itens), tipo_id)
        s = dt.situacao
        for sid, tipo_id in ((RUNBOOK, "runbook"), (POP, "pop"), (POSTMORTEM, "postmortem")):
            self.assertEqual([i.chave for i in dt.conferir(sid, modelo(sid)).itens], [chave for chave, _, _ in dt.ITENS[tipo_id]])
            self.assertEqual(s(sid).tipo, tipo_id)

    def test_o_modelo_de_cada_situacao_tira_nota_maxima_na_propria_conferencia(self):
        for s in dt.SITUACOES:
            r = dt.conferir(s.id, s.modelo)
            self.assertEqual([i.chave for i in r.itens if not i.ok], [], s.id)
            self.assertGreaterEqual(r.nota, 95, s.id)
            self.assertFalse(r.segredo)
            palavras = len(re.findall(r"\w+", s.modelo))
            self.assertGreaterEqual(palavras, dt.MIN_PALAVRAS[s.tipo], s.id)
            self.assertLessEqual(palavras, dt.MAX_PALAVRAS, s.id)
            self.assertLessEqual(len(s.modelo), dt.LIMITE_TEXTO, s.id)
            self.assertEqual(dt.texto_do_modelo(s.id), s.modelo.strip())
            self.assertEqual(dt.conferir(s.id, dt.texto_do_modelo(s.id)).nota, r.nota)  # O que o app mostra e copia também passa
            self.assertNotIn("[preencha]", s.modelo)

    def test_o_modelo_de_cada_situacao_nao_acusa_ninguem_e_nao_guarda_segredo(self):
        for s in dt.SITUACOES:
            self.assertEqual(dt.segredos_no_texto(s.modelo), [], s.id)
        for s in dt.SITUACOES:
            if s.tipo == "postmortem":
                self.assertTrue(re.search(r"Dono: \w", s.modelo))  # Dono é a função, não uma pessoa
                for nome in ("Rogério", "Vanessa", "Fábio", "Larissa"):
                    self.assertNotIn(nome, s.modelo, s.id)  # Os nomes das pessoas só aparecem nos fatos crus, nunca no documento pronto

    def test_os_modelos_em_branco_tem_todas_as_secoes_e_tiram_zero(self):
        for tipo_id, tipo in dt.TIPOS.items():
            branco = dt.modelo_em_branco(tipo_id)
            self.assertIn(dt.PREENCHA, branco)
            sid = next(s.id for s in dt.SITUACOES if s.tipo == tipo_id)
            r = dt.conferir(sid, branco)
            self.assertEqual(r.nota, 0, tipo_id)
            self.assertEqual([i.pontos for i in r.itens], [0] * len(r.itens), tipo_id)
            achadas = {x.chave for x in tipo.secoes if x.chave in dt._Doc(dt.situacao(sid), branco).secoes}
            self.assertEqual(achadas, {x.chave for x in tipo.secoes}, tipo_id)  # O app reconhece o título de cada seção do próprio modelo em branco
            self.assertIn("[preencha]", item(sid, "secoes", branco).mensagem)
        with self.assertRaises(KeyError):
            dt.modelo_em_branco("nao_existe")

    def test_guia_explica_os_tres_tipos_sem_dizer_que_e_regra_oficial(self):
        nomes = [nome for nome, _ in dt.GUIA]
        for esperado in ("Runbook", "POP", "Post-mortem"):
            self.assertTrue(any(esperado in nome for nome in nomes), esperado)
        tudo = " ".join(t for _, t in dt.GUIA) + " " + dt.AVISO
        self.assertIn("forma comum de organizar", tudo)
        self.assertNotIn("oficial", tudo)
        self.assertIn("sem culpados", tudo.lower())
        self.assertIn("nunca escreva senha", tudo.lower())
        self.assertIn("inventados", dt.AVISO)
        self.assertIn("não sabe se o seu procedimento está tecnicamente certo", dt.AVISO)  # O limite da conferência, dito na própria função
        for tipo in dt.TIPOS.values():
            self.assertNotIn("oficial", dt.texto_das_secoes(tipo.id))

    def test_os_arquivos_da_funcao_nao_tem_numero_comprido_versao_do_app_email_nem_caminho_de_usuario(self):
        for caminho in [os.path.join(PASTA_DOS_MODULOS, f"{nome}.py") for nome in ("documentacao_ti", "documentacao_ti_gui", "celular_documentacao_ti")] + [os.path.abspath(__file__)]:
            with open(caminho, encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fonte), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", fonte), caminho)  # O app proíbe número de versão fora do main_app
            self.assertIsNone(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}", fonte), caminho)
            self.assertIsNone(re.search(r"[A-Za-z]:[\\/]+Users[\\/]", fonte), caminho)
            self.assertIsNone(re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|\b9\d{4}-\d{4}\b|\(\d{2}\)\s?9?\d{4}-\d{4}", fonte), caminho)
        todos = " ".join(s.pedido + " ".join(s.fatos) + s.modelo for s in dt.SITUACOES) + " ".join(dt.EM_BRANCO.values())
        self.assertNotRegex(todos, r"https?://|www\.")


class TestSecoes(unittest.TestCase):
    def test_o_titulo_vale_em_maiuscula_minuscula_markdown_negrito_numero_dois_pontos_e_sem_acento(self):
        variantes = {"maiúsculas": str.upper, "minúsculas": str.lower, "markdown": lambda t: "## " + t, "negrito": lambda t: f"**{t}**", "dois-pontos": lambda t: t + ":",
                     "numerado": lambda t: "1. " + t, "sem acento": remover_acentos, "faixa": lambda t: f"=== {t} ==="}
        for sid, tipo in ((RUNBOOK, "runbook"), (POP, "pop"), (POSTMORTEM, "postmortem")):
            for nome, transformar in variantes.items():
                texto = com_titulos(modelo(sid), tipo, transformar)
                self.assertTrue(item(sid, "secoes", texto).ok, f"{sid} {nome}")
                self.assertGreaterEqual(dt.conferir(sid, texto).nota, 95, f"{sid} {nome}")

    def test_plural_e_singular_e_os_outros_nomes_conhecidos_valem(self):
        texto = modelo(RUNBOOK).replace("Sintomas (como perceber)", "Sintoma").replace("Pré-requisitos e acessos", "Pre requisito").replace("Correção", "Como corrigir")
        self.assertTrue(item(RUNBOOK, "secoes", texto).ok)
        texto = modelo(POSTMORTEM).replace("Ações corretivas", "Plano de ação").replace("Linha do tempo", "Cronologia")
        self.assertTrue(item(POSTMORTEM, "secoes", texto).ok)

    def test_seccao_que_falta_tira_a_parte_dela_e_a_dica_diz_o_que_escrever(self):
        for sid, tipo, titulo, chave in ((RUNBOOK, "runbook", "Sintomas (como perceber)", "sintomas"), (POP, "pop", "Como desfazer", "desfazer"),
                                         (POSTMORTEM, "postmortem", "Lições", "licoes")):
            tipo_obj = dt.TIPOS[tipo]
            secao = next(x for x in tipo_obj.secoes if x.chave == chave)
            r = item(sid, "secoes", sem_secao(modelo(sid), tipo, titulo))
            esperado = r.maximo * (len(tipo_obj.secoes) - 1) // len(tipo_obj.secoes)
            self.assertEqual((r.pontos, r.ok), (esperado, False), sid)
            self.assertIn("Faltam 1 de", r.mensagem)
            self.assertIn(secao.precisa, r.mensagem)  # A dica diz o que escrever na seção que falta
            self.assertNotIn("Só o título", r.mensagem)

    def test_titulo_sem_texto_embaixo_conta_como_vazio(self):
        r = item(RUNBOOK, "secoes", so_o_titulo(modelo(RUNBOOK), "runbook", "Correção"))
        self.assertEqual(r.pontos, 35 * 7 // 8)
        self.assertIn("Só o título, sem texto: “Correção”", r.mensagem)
        tudo_vazio = "\n".join(TITULOS["runbook"])
        self.assertEqual(item(RUNBOOK, "secoes", tudo_vazio).pontos, 0)

    def test_marcador_de_modelo_em_branco_nao_conta_como_texto_e_e_avisado(self):
        texto = modelo(RUNBOOK).replace("Destravar a fila de impressão do servidor SRV-IMPRESSAO. Use este guia quando o alerta", "[preencha] (o que este guia resolve); use quando o alerta")
        r = item(RUNBOOK, "secoes", texto)
        self.assertIn("Ainda há", r.mensagem)
        self.assertIn("[preencha]", r.mensagem)
        self.assertNotIn("[preencha]", dt.conferir(RUNBOOK, texto).conta)

    def test_ordem_diferente_nao_tira_pontos_mas_a_dica_avisa(self):
        antes, achados = blocos(modelo(RUNBOOK), "runbook")
        ordem = [achados[0], achados[1], achados[2], achados[4], achados[3]] + achados[5:]  # Correção antes do Diagnóstico
        r = item(RUNBOOK, "secoes", "\n".join([antes] + [bloco for _, bloco in ordem]))
        self.assertTrue(r.ok)
        self.assertIn("fora da ordem", r.mensagem)
        self.assertNotIn("fora da ordem", item(RUNBOOK, "secoes", modelo(RUNBOOK)).mensagem)

    def test_frase_que_termina_em_ponto_nao_e_titulo_e_titulo_repetido_vira_corpo(self):
        r = item(POSTMORTEM, "secoes", modelo(POSTMORTEM).replace("\nImpacto\n", "\nImpacto.\n"))
        self.assertEqual(r.pontos, 30 * 7 // 8)
        self.assertIn("“Impacto”", r.mensagem)
        repetido = modelo(RUNBOOK) + "\nCorreção\nOutra correção: reinicie o servidor inteiro."
        self.assertTrue(item(RUNBOOK, "secoes", repetido).ok)
        self.assertEqual(dt.conferir(RUNBOOK, repetido).nota, 100)

    def test_titulo_com_o_texto_na_mesma_linha_conta(self):
        texto = "Runbook: x\nObjetivo: destravar a fila de impressão.\nDono: Time de Infraestrutura. Última revisão: 12/10/2026."
        self.assertEqual(item(RUNBOOK, "dono", texto).pontos, 5)
        self.assertNotIn("“Objetivo e quando usar”", item(RUNBOOK, "secoes", texto).mensagem.split("Faltam")[1].split("O que precisa")[0])


class TestRunbook(unittest.TestCase):
    def test_comando_escrito_por_inteiro_vale_o_total_de_qualquer_jeito_de_escrever(self):
        for jeito in ("Rode `Get-Service Spooler` e veja o status.", "No PowerShell digite Restart-Service Spooler e espere.", "$ systemctl restart cups",
                      "Execute ipconfig /flushdns no computador.", "PS C:> Get-PrintJob"):
            self.assertEqual(pontos(RUNBOOK, "concreto", "Correção\n" + jeito), 15, jeito)

    def test_passos_de_acao_sem_comando_valem_dois_tercos_e_sem_nada_zero(self):
        acoes = "Correção\n1. Reinicie o serviço de impressão.\n2. Apague os arquivos temporários.\n3. Teste uma impressão."
        r = item(RUNBOOK, "concreto", acoes)
        self.assertEqual(r.pontos, 10)
        self.assertIn("nenhum comando", r.mensagem)
        r = item(RUNBOOK, "concreto", "Correção\nO serviço precisa ser reiniciado pela equipe.")
        self.assertEqual(r.pontos, 0)
        self.assertIn("comando exato", r.mensagem)

    def test_criterio_de_resolveu_e_o_sinal_que_da_para_conferir(self):
        self.assertEqual(pontos(RUNBOOK, "resolveu", modelo(RUNBOOK)), 15)
        sem = modelo(RUNBOOK).replace("O problema está resolvido quando Get-PrintJob não mostra trabalhos parados, a página de teste sai na impressora e o alerta fecha sozinho em até 5 minutos.",
                                      "Veja se está tudo funcionando de novo.")
        self.assertEqual(pontos(RUNBOOK, "resolveu", sem), 0)
        self.assertEqual(pontos(RUNBOOK, "resolveu", "Correção\nO problema está resolvido quando o alerta fecha."), 15)
        self.assertEqual(pontos(RUNBOOK, "resolveu", "Como confirmar que resolveu\nO uso do disco fica abaixo de 80%."), 15)
        self.assertEqual(pontos(RUNBOOK, "resolveu", "Como confirmar que resolveu\nQuando as impressoras voltarem a imprimir."), 15)

    def test_so_o_titulo_como_confirmar_que_resolveu_nao_e_criterio(self):
        r = item(RUNBOOK, "resolveu", "Como confirmar que resolveu\nOK.")
        self.assertEqual(r.pontos, 0)
        self.assertIn("Não achei como saber que resolveu", r.mensagem)

    def test_escalar_precisa_dizer_para_quem_e_depois_de_quanto_tempo(self):
        self.assertEqual(pontos(RUNBOOK, "escalar", modelo(RUNBOOK)), 10)
        so_quem = item(RUNBOOK, "escalar", "Se não resolver\nAcione o time de infraestrutura pelo chat.")
        self.assertEqual(so_quem.pontos, 5)
        self.assertIn("quando", so_quem.mensagem)
        so_quando = item(RUNBOOK, "escalar", "Se não resolver\nSe passar de 20 minutos, tente de novo.")
        self.assertEqual(so_quando.pontos, 5)
        self.assertIn("para quem", so_quando.mensagem)
        self.assertEqual(pontos(RUNBOOK, "escalar", "Se não resolver\nVeja o que fazer depois."), 0)
        sem_secao_ = item(RUNBOOK, "escalar", sem_secao(modelo(RUNBOOK), "runbook", "Se não resolver"))
        self.assertEqual(sem_secao_.pontos, 0)
        self.assertIn("Não achei a seção", sem_secao_.mensagem)

    def test_dono_e_data_da_revisao(self):
        self.assertEqual(pontos(RUNBOOK, "dono", modelo(RUNBOOK)), 5)
        self.assertEqual(pontos(RUNBOOK, "dono", "Dono e data da última revisão\n12/10/2026."), 3)
        self.assertEqual(pontos(RUNBOOK, "dono", "Dono e data da última revisão\nTime de Infraestrutura."), 2)
        self.assertEqual(pontos(RUNBOOK, "dono", sem_secao(modelo(RUNBOOK), "runbook", "Dono e data da última revisão")), 0)
        self.assertEqual(pontos(RUNBOOK, "dono", "Dono: Infra. Revisado em 10/11/2026."), 5)

    def test_runbook_ruim_tira_nota_baixa_e_o_mediano_fica_no_meio(self):
        ruim = "Fila de impressão travada\n\nQuando a fila travar, reinicie o spooler e pronto. Se não funcionar, chame alguém da TI."
        r = dt.conferir(RUNBOOK, ruim)
        self.assertEqual(r.nota, 0)
        self.assertIn("chame alguém", item(RUNBOOK, "vagas", ruim).mensagem)
        mediano = ("Runbook - Fila de impressão\n\nObjetivo: destravar a fila.\n\nSintomas: Impressoras não imprimem. O alerta dispara.\n\nDiagnóstico:\n1. Abra o PowerShell\n"
                   "2. Rode Get-Service Spooler\n\nCorreção:\n1. Stop-Service Spooler\n2. Apague os arquivos da pasta de spool\n3. Start-Service Spooler\n\n"
                   "Resolveu: quando as impressoras voltarem a imprimir.\n\nEscalar: ligar pro N3 se passar de 20 minutos.\n\nDono: Infra. Revisado em 10/11/2026.\n")
        r = dt.conferir(RUNBOOK, mediano)
        self.assertTrue(40 < r.nota < 80, r.nota)
        self.assertEqual([i.chave for i in r.itens if i.ok], ["concreto", "resolveu", "escalar", "dono"])


class TestPOP(unittest.TestCase):
    def test_titulo_comeca_com_verbo(self):
        for ok in ("Criar usuário novo", "Crie usuário novo", "Título: Criar usuário", "# Criar usuário novo", "Procedimento: Restaurar arquivo"):
            self.assertEqual(pontos(POP, "titulo", ok + "\nObjetivo\nx"), 8, ok)
        for ruim in ("Usuário novo", "Como criar usuário"):
            r = item(POP, "titulo", ruim + "\nObjetivo\nx")
            self.assertEqual(r.pontos, 0, ruim)
            self.assertIn("não parece um verbo", r.mensagem)
        r = item(POP, "titulo", "Objetivo\nx")
        self.assertEqual(r.pontos, 0)
        self.assertIn("Não achei o título", r.mensagem)

    def test_passos_numerados_em_ordem_pelo_menos_tres(self):
        self.assertEqual(pontos(POP, "passos", "Passos\n1. Abra a tela.\n2. Crie o usuário.\n3. Salve."), 10)
        self.assertEqual(pontos(POP, "passos", "Passos\nPasso 1: Abra a tela.\nPasso 2: Crie o usuário.\nPasso 3: Salve."), 10)
        pouco = item(POP, "passos", "Passos\n1. Abra a tela.\n2. Crie o usuário.")
        self.assertEqual(pouco.pontos, 3)
        self.assertIn("pelo menos 3", pouco.mensagem)
        pulou = item(POP, "passos", "Passos\n1. Abra a tela.\n2. Crie o usuário.\n4. Salve.")
        self.assertEqual(pulou.pontos, 6)
        self.assertIn("1, 2, 4", pulou.mensagem)
        nenhum = item(POP, "passos", "Passos\nAbra a tela e crie.")
        self.assertEqual(nenhum.pontos, 0)
        self.assertIn("Não achei passos numerados", nenhum.mensagem)

    def test_cada_passo_precisa_de_verbo_no_imperativo(self):
        self.assertEqual(pontos(POP, "verbos", modelo(POP)), 12)
        r = item(POP, "verbos", "Passos\n1. Abra a tela.\n2. Crie o usuário.\n3. O usuário é salvo.")
        self.assertEqual(r.pontos, 8)
        self.assertIn("passo 3", r.mensagem)
        infinitivo = item(POP, "verbos", "Passos\n1. Abrir a tela.\n2. Criar o usuário.\n3. Salvar.")
        self.assertEqual(infinitivo.pontos, 0)
        self.assertIn("No infinitivo", infinitivo.mensagem)
        self.assertEqual(pontos(POP, "verbos", "Passos\n1. Se a tela estiver aberta, feche e abra de novo.\n2. Depois, crie o usuário.\n3. Então salve."), 12)
        self.assertEqual(pontos(POP, "verbos", "Objetivo\nx"), 0)

    def test_cada_passo_diz_o_resultado_esperado(self):
        self.assertEqual(pontos(POP, "resultado", modelo(POP)), 10)
        r = item(POP, "resultado", "Passos\n1. Abra a tela. Resultado esperado: a tela abre.\n2. Crie o usuário.\n3. Salve. A conta aparece na lista.")
        self.assertEqual(r.pontos, 6)
        self.assertIn("passo 2", r.mensagem)
        sem_resultado = re.sub(r" Resultado esperado:.*", "", modelo(POP))  # Tira a frase do resultado de todos os passos
        r = item(POP, "resultado", sem_resultado)
        self.assertEqual(r.pontos, 0)
        self.assertIn("0 de 7 passos dizem o resultado esperado", r.mensagem)

    def test_aviso_de_risco_tem_que_vir_antes_do_passo_perigoso(self):
        com_aviso = "Passos\nAtenção: este passo apaga a conta antiga e não tem volta.\n1. Apague a conta antiga.\n2. Crie a nova.\n3. Salve."
        self.assertEqual(pontos(POP, "aviso", com_aviso), 10)
        depois = item(POP, "aviso", "Passos\n1. Apague a conta antiga.\nAtenção: este passo apaga a conta antiga e não tem volta.\n2. Crie a nova.\n3. Salve.")
        self.assertEqual(depois.pontos, 0)
        self.assertIn("ANTES", depois.mensagem)
        so_titulo = item(POP, "aviso", "Avisos de risco\n\nPassos\n1. Apague a conta antiga.\n2. Crie a nova.\n3. Salve.")
        self.assertEqual(so_titulo.pontos, 0)  # O título "Avisos de risco" sozinho não avisa ninguém
        self.assertEqual(pontos(POP, "aviso", "Avisos de risco\nCuidado: isto apaga a conta antiga.\nPassos\n1. Apague a conta antiga.\n2. Crie a nova.\n3. Salve."), 10)
        self.assertEqual(pontos(POP, "aviso", "Passos\n1. Abra a tela.\n2. Crie a nova.\n3. Salve."), 10)  # Nenhum passo perigoso
        self.assertEqual(pontos(POP, "aviso", "Objetivo\nx"), 0)  # Sem passos não há o que conferir

    def test_aviso_na_secao_avisos_de_risco_vale_e_a_secao_nao_vira_parte_da_anterior(self):
        self.assertEqual(pontos(POP, "aviso", modelo(POP)), 10)
        sem = sem_secao(modelo(POP), "pop", "Avisos de risco")
        r = item(POP, "aviso", sem)
        self.assertEqual(r.pontos, 0)
        self.assertIn("Passo", r.mensagem.replace("passo", "Passo", 1))
        vazia = so_o_titulo(modelo(POP), "pop", "Quem pode executar e o que precisa ter")
        self.assertIn("Só o título, sem texto: “Quem pode executar e o que precisa ter”", item(POP, "secoes", vazia).mensagem)  # Os avisos não enchem a seção anterior
        antes, achados = blocos(modelo(POP), "pop")
        depois = "\n".join([antes] + [b for t, b in achados if t != "Avisos de risco"] + [b for t, b in achados if t == "Avisos de risco"])
        self.assertEqual(pontos(POP, "aviso", depois), 0)  # Os avisos no fim do documento já não protegem o passo

    def test_pop_sem_numeracao_perde_os_itens_de_passo_mas_o_titulo_e_as_secoes_contam(self):
        texto = "Criar usuário\nObjetivo\nCriar a conta de rede da pessoa nova.\nPassos\n- Abra o AD\n- Crie o usuário\n- Libere a pasta\nComo conferir\nVeja se entrou.\n"
        r = dt.conferir(POP, texto)
        self.assertEqual({i.chave: i.pontos for i in r.itens}["titulo"], 8)
        self.assertEqual({i.chave: i.pontos for i in r.itens}["passos"], 0)
        self.assertEqual({i.chave: i.pontos for i in r.itens}["verbos"], 0)


class TestPostMortem(unittest.TestCase):
    def test_resumo_em_duas_ou_tres_frases(self):
        self.assertEqual(pontos(POSTMORTEM, "resumo", modelo(POSTMORTEM)), 5)
        self.assertEqual(pontos(POSTMORTEM, "resumo", "Resumo\nO sistema caiu. Foram 47 minutos."), 5)
        self.assertEqual(pontos(POSTMORTEM, "resumo", "Resumo\nUma. Duas. Três."), 5)
        um = item(POSTMORTEM, "resumo", "Resumo\nO sistema caiu.")
        self.assertEqual((um.pontos, "só 1 frase" in um.mensagem), (0, True))
        quatro = item(POSTMORTEM, "resumo", "Resumo\nO sistema caiu. Foram 47 minutos. Voltou. Sem perda.")
        self.assertEqual(quatro.pontos, 0)
        self.assertIn("4 frases", quatro.mensagem)
        self.assertEqual(pontos(POSTMORTEM, "resumo", "Resumo\n"), 0)
        self.assertIn("Não achei a seção", item(POSTMORTEM, "resumo", "Impacto\nxxx").mensagem)

    def test_horarios_hh_mm_na_linha_do_tempo(self):
        quatro = "Linha do tempo\n14:05 a\n14:09 b\n14:11 c\n14:27 d"
        self.assertEqual(pontos(POSTMORTEM, "horarios", quatro), 10)
        self.assertEqual(pontos(POSTMORTEM, "horarios", "Linha do tempo\nÀs 14h05 a\nàs 14h09 b\n14h11 c\n14h27 d"), 10)
        self.assertEqual(pontos(POSTMORTEM, "horarios", "Linha do tempo\n14:05 a\n14:09 b\n14:11 c"), 6)
        self.assertEqual(pontos(POSTMORTEM, "horarios", "Linha do tempo\n14:05 a\n14:09 b"), 6)
        self.assertEqual(pontos(POSTMORTEM, "horarios", "Linha do tempo\n14:05 a\n14:05 b"), 3)  # O mesmo horário duas vezes conta uma
        nenhum = item(POSTMORTEM, "horarios", "Linha do tempo\nDepois de um tempo voltou.")
        self.assertEqual(nenhum.pontos, 0)
        self.assertIn("Não achei nenhum horário", nenhum.mensagem)
        self.assertEqual(pontos(POSTMORTEM, "horarios", re.sub(r"\b\d\d:\d\d\b", "mais tarde", modelo(POSTMORTEM))), 0)

    def test_causa_raiz_com_cinco_porques_respondidos(self):
        cinco = "Causa raiz\n" + "\n".join(f"{i}. Por que o item {i} falhou? Porque o processo deixou acontecer." for i in range(1, 6))
        self.assertEqual(pontos(POSTMORTEM, "causa", cinco), 10)
        self.assertEqual(pontos(POSTMORTEM, "causa", cinco.rsplit("\n", 2)[0]), 8)  # Três
        self.assertEqual(pontos(POSTMORTEM, "causa", "Causa raiz\n1. Por que o item falhou? Porque o processo deixou acontecer."), 5)
        self.assertEqual(pontos(POSTMORTEM, "causa", "Causa raiz\nO sistema caiu porque faltou configuração no servidor."), 3)
        self.assertEqual(pontos(POSTMORTEM, "causa", "Causa raiz\n1. Por que?\n2. Por que?\n3. Por que?"), 0)  # Pergunta sem resposta não conta
        self.assertEqual(pontos(POSTMORTEM, "causa", "Causa raiz\n"), 0)
        self.assertEqual(pontos(POSTMORTEM, "causa", "Impacto\nx"), 0)

    def test_erro_humano_nao_e_causa_raiz(self):
        cinco = "Causa raiz\n" + "\n".join(f"{i}. Por que o item {i} falhou? Porque o processo deixou acontecer." for i in range(1, 6))
        r = item(POSTMORTEM, "causa", cinco + "\nTudo isso foi erro humano.")
        self.assertEqual(r.pontos, 7)
        self.assertIn("não é causa raiz", r.mensagem)

    def test_acoes_precisam_de_dono_e_prazo(self):
        ok = "Ações corretivas\n1. Criar o alerta. Dono: Time de Monitoramento. Prazo: 20/11/2026.\n2. Revisar o checklist. Dono: Gerência de TI. Prazo: 30/11/2026."
        self.assertEqual(pontos(POSTMORTEM, "acoes", ok), 15)
        sem = item(POSTMORTEM, "acoes", "Ações corretivas\n1. Criar o alerta.\n2. Revisar o checklist.")
        self.assertEqual(sem.pontos, 0)
        self.assertIn("Sem dono na ação 1 e 2", sem.mensagem)
        self.assertIn("Sem prazo na ação 1 e 2", sem.mensagem)
        so_dono = item(POSTMORTEM, "acoes", "Ações corretivas\n1. Criar o alerta. Dono: Time de Monitoramento.\n2. Revisar o checklist. Dono: Gerência de TI.")
        self.assertEqual(so_dono.pontos, 6)
        metade = item(POSTMORTEM, "acoes", "Ações corretivas\n1. Criar o alerta. Dono: Time de Monitoramento. Prazo: 20/11/2026.\n2. Revisar o checklist.")
        self.assertEqual(metade.pontos, 12)
        self.assertIn("1 de 2 ações com dono e prazo", metade.mensagem)
        tabela = "Ações corretivas\n| Criar o alerta | Time de Monitoramento | 20/11/2026 |\n| Revisar o checklist | Gerência de TI | 30/11/2026 |"
        self.assertEqual(pontos(POSTMORTEM, "acoes", tabela), 15)
        introducao = "Ações corretivas\nEstas são as ações:\n1. Criar o alerta. Dono: Time de Monitoramento. Prazo: 20/11/2026."
        self.assertEqual(pontos(POSTMORTEM, "acoes", introducao), 15)
        self.assertEqual(pontos(POSTMORTEM, "acoes", "Resumo\nx"), 0)
        self.assertEqual(pontos(POSTMORTEM, "acoes", "Ações corretivas\n"), 0)

    def test_dono_que_parece_nome_de_pessoa_recebe_a_dica_com_o_nome_como_foi_escrito(self):
        r = item(POSTMORTEM, "acoes", "Ações corretivas\n1. Criar o alerta. Dono: Rogério. Prazo: 20/11/2026.")
        self.assertEqual(r.pontos, 15)  # A ação está completa; a dica é só um conselho
        self.assertIn("“Dono: Rogério” parece o nome de uma pessoa", r.mensagem)
        funcao = item(POSTMORTEM, "acoes", "Ações corretivas\n1. Criar o alerta. Dono: Gerência. Prazo: 20/11/2026.")
        self.assertNotIn("parece o nome", funcao.mensagem)

    def test_linguagem_de_culpa_tira_pontos_e_sem_culpados_nao(self):
        base = modelo(POSTMORTEM)
        self.assertEqual(pontos(POSTMORTEM, "culpa", base), 10)
        for dura in ("Foi culpa do Rogério.", "Houve negligência no processo.", "Foi descuido do Fábio e negligência da Larissa.", "Quem errou foi o plantão."):
            self.assertEqual(pontos(POSTMORTEM, "culpa", base + "\n" + dura), 0, dura)
        for suave in ("O erro do Rogério atrasou tudo.", "A falha do técnico atrasou tudo.", "Foi o Rogério que publicou."):
            self.assertEqual(pontos(POSTMORTEM, "culpa", base + "\n" + suave), 5, suave)
        for liberada in ("Este post-mortem é sem culpados. Ninguém é culpado.", "Não há culpados aqui.", "O erro do Windows atrasou tudo.", "A falha do servidor atrasou tudo."):
            self.assertEqual(pontos(POSTMORTEM, "culpa", base + "\n" + liberada), 10, liberada)

    def test_a_dica_de_culpa_mostra_o_trecho_com_acento_e_diz_o_limite_da_detecao(self):
        r = item(POSTMORTEM, "culpa", modelo(POSTMORTEM) + "\nO erro do Rogério atrasou tudo.")
        self.assertIn("“erro do Rogério”", r.mensagem)
        self.assertIn("Se for o nome de um sistema, ignore", r.mensagem)
        ok = item(POSTMORTEM, "culpa", modelo(POSTMORTEM))
        self.assertIn("só reconhece algumas formas", ok.mensagem)  # O limite, dito na própria conferência

    def test_post_mortem_com_varias_acusacoes_nunca_passa_de_zero_para_baixo(self):
        r = item(POSTMORTEM, "culpa", modelo(POSTMORTEM) + "\nCulpa do Rogério. Negligência. Incompetência. Descuido. Foi culpa de todos.")
        self.assertEqual(r.pontos, 0)
        self.assertGreaterEqual(dt.conferir(POSTMORTEM, modelo(POSTMORTEM) + "\nCulpa. Negligência. Incompetência.").nota, 0)


class TestComuns(unittest.TestCase):
    def test_tamanho_nem_curto_nem_romance(self):
        for sid in (RUNBOOK, POP, POSTMORTEM):
            self.assertEqual(pontos(sid, "tamanho", modelo(sid)), 5)
        curto = item(RUNBOOK, "tamanho", "Runbook\nObjetivo\nDestravar a fila de impressão.\nCorreção\nReinicie o serviço.")
        self.assertEqual(curto.pontos, 0)
        self.assertIn("Curto demais", curto.mensagem)
        longo = item(RUNBOOK, "tamanho", modelo(RUNBOOK) + "\n" + "ab " * 450)
        self.assertEqual(longo.pontos, 0)
        self.assertIn("Longo demais", longo.mensagem)
        cortado = item(RUNBOOK, "tamanho", modelo(RUNBOOK) + "\n" + "linha de enchimento. " * 400)
        self.assertEqual(cortado.pontos, 0)
        self.assertIn(f"passa de {dt.LIMITE_TEXTO} letras", cortado.mensagem)

    def test_cada_palavra_vaga_tira_dois_pontos_e_a_dica_diz_o_que_fazer(self):
        vagas = {"etc": "Se der erro, olhe os logs, etc.", "alguma coisa": "Pode ser alguma coisa no servidor.", "e outros": "Verifique o disco e outros itens.",
                 "só reiniciar": "Tente só reiniciar.", "uma olhada": "Dê uma olhada no painel.", "tudo certo": "Veja se está tudo certo.", "arrume": "Arrume o serviço.",
                 "alguém": "Chame alguém da TI.", "o quanto antes": "Faça isso o quanto antes."}
        for nome, frase in vagas.items():
            r = item(RUNBOOK, "vagas", modelo(RUNBOOK) + "\n" + frase)
            self.assertEqual((r.pontos, r.ok), (3, False), nome)
            self.assertIn("cada uma tira 2 pontos", r.mensagem)
        r = item(RUNBOOK, "vagas", modelo(RUNBOOK) + "\n" + " ".join(vagas.values()))
        self.assertEqual(r.pontos, 0)  # Nove palavras vagas: nunca abaixo de zero
        self.assertEqual(item(RUNBOOK, "vagas", modelo(RUNBOOK) + "\nCorte etc.").mensagem.count("•"), 1)
        self.assertIn("“etc”", item(RUNBOOK, "vagas", modelo(RUNBOOK) + "\nCorte etc.").mensagem)

    def test_segredo_colado_vale_zero_limita_a_nota_em_cinquenta_e_o_valor_nunca_aparece(self):
        for nome, valor in segredos_de_exemplo().items():
            texto = modelo(RUNBOOK) + f"\nUse {valor} para entrar."
            r = dt.conferir(RUNBOOK, texto)
            seg = {i.chave: i for i in r.itens}["segredos"]
            self.assertEqual(seg.pontos, 0, nome)
            self.assertTrue(r.segredo, nome)
            self.assertEqual(r.nota, dt.TETO_COM_SEGREDO, nome)
            self.assertIn("PERIGO", seg.mensagem)
            self.assertIn("linha", seg.mensagem)
            self.assertNotIn(valor, seg.mensagem, nome)
            self.assertNotIn(valor, r.conta, nome)
            self.assertIn(f"limitada a {dt.TETO_COM_SEGREDO}", r.conta)
            self.assertIn("Tire a senha", dt.veredito(r.nota, r.segredo))

    def test_senha_escrita_com_palavra_chave_e_valor_e_achada_sem_ecoar_o_valor(self):
        valor = "Spool" + "2026!"
        for frase in (f"Senha do administrador: {valor}", f"password={valor}", f"A senha é {valor}", f"token: {valor}", f"Chave de API: {valor}", f"net use -password {valor}",
                      f"SENHA = {valor}"):
            r = dt.conferir(RUNBOOK, modelo(RUNBOOK) + "\n" + frase)
            seg = {i.chave: i for i in r.itens}["segredos"]
            self.assertEqual((seg.pontos, r.segredo), (0, True), frase)
            self.assertNotIn(valor, seg.mensagem, frase)
            self.assertNotIn(valor.lower(), seg.mensagem.lower(), frase)
            self.assertNotIn(valor, r.conta)

    def test_texto_que_so_fala_de_senha_sem_escrever_uma_nao_e_segredo(self):
        for frase in ("Senha: [preencha]", "A senha fica no cofre de senhas da empresa.", "senha: cofre", "Senha: ********", "Senha: <senha>", "token: %TOKEN%", "A senha é secreta",
                      "token: abc", "Nunca escreva a senha neste guia.", "senhas: guardadas no cofre", "password: cofre", "Senha e usuário ficam no cofre.", "senha: aaaaaa"):
            r = dt.conferir(RUNBOOK, modelo(RUNBOOK) + "\n" + frase)
            self.assertFalse(r.segredo, frase)
            self.assertEqual({i.chave: i for i in r.itens}["segredos"].pontos, 10, frase)
            self.assertEqual(dt.segredos_no_texto(frase), [], frase)

    def test_com_segredo_o_teto_so_aparece_na_conta_quando_ele_realmente_corta(self):
        valor = "Spool" + "2026!"
        r = dt.conferir(RUNBOOK, "Senha: " + valor)
        self.assertTrue(r.segredo)
        self.assertLessEqual(r.nota, dt.TETO_COM_SEGREDO)
        self.assertNotIn("limitada", r.conta)  # A soma já era baixa: não houve corte
        alta = dt.conferir(RUNBOOK, modelo(RUNBOOK) + "\nSenha: " + valor)
        self.assertEqual(alta.nota, dt.TETO_COM_SEGREDO)
        self.assertIn("= 90 de 100", alta.conta)
        self.assertIn("limitada a 50", alta.conta)

    def test_pouco_texto_nao_ganha_pontos_por_nao_ter_erro(self):
        r = dt.conferir(RUNBOOK, "Runbook\nObjetivo\nDestravar a fila.")
        feitos = {i.chave: i for i in r.itens}
        for chave in ("vagas", "segredos"):
            self.assertEqual(feitos[chave].pontos, 0, chave)
            self.assertIn("Ainda não há documento para avaliar", feitos[chave].mensagem)
        lixo = dt.conferir(POSTMORTEM, "senha " * 2000)  # Muito texto, nenhuma seção
        self.assertEqual(lixo.nota, 0)
        self.assertEqual({i.chave: i for i in lixo.itens}["culpa"].pontos, 0)

    def test_nada_escrito_ou_que_nao_e_texto_pede_para_escrever_e_situacao_errada_e_value_error(self):
        for vazio in ("", "   \n\t ", None, 123, b"abc", [], {}, 4.5):
            with self.assertRaises(dt.ErroDocumento) as contexto:
                dt.conferir(RUNBOOK, vazio)
            self.assertIn("Escreva (ou cole) o documento antes de conferir", str(contexto.exception))
        for sid in ("nao_existe", None, "", 7):
            with self.assertRaises(ValueError) as contexto:
                dt.conferir(sid, "Resumo\nO sistema caiu.")
            self.assertNotIsInstance(contexto.exception, dt.ErroDocumento)
        self.assertTrue(issubclass(dt.ErroDocumento, ValueError))

    def test_limpar_texto_iguala_quebras_tira_sobras_e_nao_corta(self):
        self.assertEqual(dt.limpar_texto("a  \r\nb\r\n\r\n\r\n\r\nc\t\n"), "a\nb\n\nc")
        self.assertEqual(dt.limpar_texto("Cafe\u0301"), "Café")  # Letra e acento separados viram uma letra só
        self.assertEqual(dt.limpar_texto("x" * 20000), "x" * 20000)
        for nao_texto in (None, 5, b"x", ["x"]):
            self.assertEqual(dt.limpar_texto(nao_texto), "")

    def test_entrada_hostil_ou_gigante_termina_rapido_e_devolve_nota_valida(self):
        hostis = ["a" * 1000000, "senha " * 20000, ":" * 5000, "- " * 5000, "1. " * 2000, "Por que " * 2000, ("a" * 50 + ": ") * 200, "\x00\x01\x0b\x0c" * 500,
                  "Resumo\u0301\n" * 50 + "Impacto\n" * 50, "\t\t\x00Resumo\r\n\r\n\r\n\r\n\r\nImpacto\x0b\x0c" * 200, "😀 ‏مرحبا\n" * 300, ("-" * 5000 + "\n") * 3,
                  "".join(f"{i}. Abra a tela {i}. Resultado esperado: ok\n" for i in range(1, 1000)), "14:05 " * 3000, "Dono: Fulano. " * 1000]
        for sid in (RUNBOOK, POP, POSTMORTEM):
            for hostil in hostis:
                inicio = time.perf_counter()
                r = dt.conferir(sid, hostil)
                self.assertLess(time.perf_counter() - inicio, 3, repr(hostil[:30]))
                self.assertTrue(0 <= r.nota <= 100)
                self.assertTrue(all(0 <= i.pontos <= i.maximo and i.mensagem for i in r.itens))

    def test_texto_gigante_so_confere_o_comeco_e_avisa(self):
        r = dt.conferir(RUNBOOK, modelo(RUNBOOK) + "\n" + "mais texto. " * 3000)
        self.assertIn(f"passa de {dt.LIMITE_TEXTO} letras", {i.chave: i for i in r.itens}["tamanho"].mensagem)
        self.assertEqual(dt.LIMITE_TEXTO, celular.MAX_TEXTO)  # É o que o celular consegue mandar num campo


class TestNota(unittest.TestCase):
    def test_a_nota_e_a_soma_dos_pontos_e_a_conta_mostra_cada_parte(self):
        for texto in (modelo(RUNBOOK), sem_secao(modelo(RUNBOOK), "runbook", "Correção"), modelo(RUNBOOK) + "\nTente só reiniciar, etc.", "Resumo\nO sistema caiu."):
            r = dt.conferir(RUNBOOK, texto)
            self.assertEqual(r.nota, sum(i.pontos for i in r.itens))
            self.assertEqual(r.conta, "Conta da nota: " + " + ".join(f"{i.nome} {i.pontos}/{i.maximo}" for i in r.itens) + f" = {r.nota} de 100.")
        self.assertEqual(dt.conferir(RUNBOOK, modelo(RUNBOOK)).conta[:46], "Conta da nota: Seções 35/35 + Comando ou ação ")

    def test_item_ok_quando_tira_o_maximo_e_os_pontos_ficam_entre_zero_e_o_maximo(self):
        textos = [modelo(s.id) for s in dt.SITUACOES] + list(dt.EM_BRANCO.values()) + ["x", "Resumo\nabc. def.", modelo(POP) + "\nSenha: Spool2026!"]
        for sid in (RUNBOOK, POP, POSTMORTEM):
            for texto in textos:
                for i in dt.conferir(sid, texto).itens:
                    self.assertEqual(i.ok, i.pontos == i.maximo)
                    self.assertTrue(0 <= i.pontos <= i.maximo)
                    self.assertTrue(i.mensagem.strip())

    def test_veredito_muda_nos_limites(self):
        self.assertIn("excelente", dt.veredito(100))
        self.assertIn("excelente", dt.veredito(90))
        self.assertIn("Bom documento", dt.veredito(89))
        self.assertIn("Bom documento", dt.veredito(dt.BOA))
        self.assertIn("Dá para melhorar", dt.veredito(dt.BOA - 1))
        self.assertIn("Dá para melhorar", dt.veredito(60))
        self.assertIn("Ainda faltam coisas importantes", dt.veredito(59))
        self.assertIn("Ainda faltam coisas importantes", dt.veredito(0))
        self.assertIn("Tire a senha", dt.veredito(100, True))

    def test_o_cabecalho_do_item_marca_certo_ou_errado_e_a_linha_junta_a_dica(self):
        r = dt.conferir(POP, re.sub(r" Resultado esperado:.*", "", modelo(POP)))
        self.assertEqual(dt.cabecalho_do_item(r.itens[0]), "✔ Seções (30 de 30)")
        ruim = next(i for i in r.itens if not i.ok)
        self.assertEqual(dt.cabecalho_do_item(ruim), "✘ Resultado esperado (0 de 10)")
        self.assertEqual(dt.linha_do_item(ruim), dt.cabecalho_do_item(ruim) + ": " + ruim.mensagem)

    def test_a_conferencia_nao_mexe_no_documento_nem_depende_de_quem_chama(self):
        texto = modelo(RUNBOOK)
        primeiro, segundo = dt.conferir(RUNBOOK, texto), dt.conferir(RUNBOOK, texto)
        self.assertEqual(primeiro, segundo)  # A mesma entrada dá sempre o mesmo resultado
        self.assertEqual(dt.conferir(RUNBOOK, texto.replace("\n", "\r\n")).nota, primeiro.nota)
        self.assertEqual(dt.conferir(RUNBOOK, "\n\n  " + texto + "\n\n\n").nota, primeiro.nota)


class TestMelhorNota(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def chaves(self):
        with cand_db._conexao() as con:
            return {linha["chave"]: linha["valor"] for linha in con.execute("SELECT chave, valor FROM meta") if linha["chave"].startswith("documentacao_ti")}

    def test_comeca_sem_nota_e_so_guarda_a_melhor(self):
        self.assertIsNone(dt.melhor_nota(POP))
        self.assertEqual(dt.registrar(POP, 60), 60)
        self.assertEqual(dt.registrar(POP, 85), 85)
        self.assertEqual(dt.registrar(POP, 40), 85)  # Uma tentativa pior não derruba a melhor
        self.assertEqual(dt.melhor_nota(POP), 85)
        self.assertEqual(dt.registrar(POP, 0), 85)
        self.assertEqual(self.chaves(), {"documentacao_ti:usuario_novo": "85"})
        self.assertIsNone(dt.melhor_nota(RUNBOOK))

    def test_nota_zero_tambem_e_uma_nota_feita(self):
        self.assertEqual(dt.registrar(RUNBOOK, 0), 0)
        self.assertEqual(dt.melhor_nota(RUNBOOK), 0)
        self.assertEqual(dt.progresso()["feitas"], 1)

    def test_valor_estragado_no_banco_vira_sem_nota_e_o_proximo_registro_conserta(self):
        for lixo in ("abc", "", "150", "-3", "8.5", "None", "9" * 20 + "x"):
            cand_db.meta_salvar("documentacao_ti:usuario_novo", lixo)
            self.assertIsNone(dt.melhor_nota(POP), repr(lixo))
        self.assertEqual(dt.registrar(POP, 50), 50)

    def test_nota_ou_situacao_invalidas_nao_gravam_nada(self):
        for ruim in (True, 50.5, "80", -1, 101, None, [80]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                dt.registrar(POP, ruim)
        for sid in ("nao_existe", None, ""):
            with self.assertRaises(ValueError):
                dt.registrar(sid, 50)
            with self.assertRaises(ValueError):
                dt.melhor_nota(sid)
        self.assertEqual(self.chaves(), {})

    def test_progresso_conta_feitas_e_boas(self):
        self.assertEqual(dt.progresso(), {"total": 6, "feitas": 0, "boas": 0})
        dt.registrar(RUNBOOK, dt.BOA)
        dt.registrar(POP, dt.BOA - 1)
        dt.registrar(POSTMORTEM, 100)
        self.assertEqual(dt.progresso(), {"total": 6, "feitas": 3, "boas": 2})

    def test_conferir_nunca_toca_no_banco_e_so_o_numero_da_nota_fica_nele(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")):
            for s in dt.SITUACOES:
                dt.conferir(s.id, s.modelo)
            with self.assertRaises(dt.ErroDocumento):
                dt.conferir(POP, "")
        segredo = "SEGREDO-ZEBRA-4242"
        r = dt.conferir(POP, f"Criar usuário\nObjetivo\n{segredo} objetivo\nPassos\n1. Abra {segredo}.\n2. Crie {segredo}.\n3. Salve {segredo}.")
        dt.registrar(POP, r.nota)
        with cand_db._conexao() as con:
            tudo = " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta"))
        self.assertNotIn("ZEBRA", tudo)
        self.assertNotIn("4242", tudo)
        self.assertEqual(self.chaves(), {"documentacao_ti:usuario_novo": str(r.nota)})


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
        logica, doc_logica = self.imports("documentacao_ti")
        celular_, doc_celular = self.imports("celular_documentacao_ti")
        tela, doc_tela = self.imports("documentacao_ti_gui")
        self.assertTrue(doc_logica and doc_celular and doc_tela)
        for sem_janela in (logica, celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((logica | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.candidaturas", "modules.utils"})
        self.assertLessEqual({i for i in celular_ if i.startswith("modules")}, {"modules.celular_telas", "modules.documentacao_ti"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(dt_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(dt_gui.abrir).bind(None, None)

    def test_a_logica_nao_usa_rede_nem_arquivo_nem_processo(self):
        with open(os.path.join(PASTA_DOS_MODULOS, "documentacao_ti.py"), encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        for proibido in ("requests", "urllib", "socket", "subprocess", "selenium", "open(", "os.system", "input("):
            self.assertNotIn(proibido, fonte, proibido)

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_da_lista(self):
        with open(os.path.join(PASTA_DOS_MODULOS, "novas_funcoes_gui.py"), encoding="utf-8") as arquivo:
            fonte = arquivo.read()
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte, re.M)
        emoji = celular_doc.TITULO.split()[0]
        self.assertEqual(emoji, "📚")
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        outros = [m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_documentacao_ti.py"]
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
        refs = dt_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def escrever(self, refs, texto):
        refs["documento"].delete("1.0", "end")
        refs["documento"].insert("1.0", texto)

    def escrever_o_modelo(self, refs):
        """Escreve na janela o documento-modelo da situação aberta."""
        s = dt.situacao(refs["estado"]["id"])
        self.escrever(refs, s.modelo)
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
        primeira = dt.SITUACOES[0]
        self.assertEqual(refs["dialogo"].title(), "📚 Documentação de TI")
        self.assertEqual(refs["abas"].get(), "Escrever")
        for nome in ("Escrever", "Resultado", "Modelo", "Tipos de documento"):
            refs["abas"].tab(nome)  # Não existe aba com outro nome: daria erro
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha
        self.assertEqual(list(refs["botoes"]), [s.id for s in dt.SITUACOES])
        for s in dt.SITUACOES:
            self.assertEqual(refs["botoes"][s.id].cget("text"), f"{s.titulo}   —")  # Ainda sem nota
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 0 de 6    Boas (80+): 0")
        self.assertEqual(refs["estado"]["id"], primeira.id)
        self.assertEqual(refs["titulo"].cget("text"), primeira.titulo)
        self.assertEqual(self.texto(refs["relato"]), dt.relato(primeira))
        self.assertTrue(refs["secoes"].cget("text").startswith("Seções esperadas (runbook): Objetivo e quando usar · Pré-requisitos e acessos"))
        self.assertEqual(self.texto(refs["documento"]), "")
        self.assertEqual(self.texto(refs["resultado"]), "")
        self.assertEqual(self.nome_da_nota(refs), "Confira o seu documento para ver a nota.")

    def test_abre_na_primeira_situacao_sem_nota_e_mostra_a_melhor_de_cada_uma(self):
        dt.registrar(dt.SITUACOES[0].id, 70)
        dt.registrar(dt.SITUACOES[1].id, 85)
        refs = self.abrir()
        self.assertEqual(refs["estado"]["id"], dt.SITUACOES[2].id)  # Continua de onde parou
        self.assertEqual(refs["botoes"][dt.SITUACOES[0].id].cget("text"), f"{dt.SITUACOES[0].titulo}   70")
        self.assertEqual(refs["botoes"][dt.SITUACOES[1].id].cget("text"), f"{dt.SITUACOES[1].titulo}   ✔ 85")
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 2 de 6    Boas (80+): 1")
        for s in dt.SITUACOES:
            dt.registrar(s.id, 90)
        refs = self.abrir()
        self.assertEqual(refs["estado"]["id"], dt.SITUACOES[0].id)  # Todas feitas: volta para a primeira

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
        for nome in ("Escrever", "Resultado", "Modelo", "Tipos de documento"):
            self.assertLessEqual(refs["abas"].tab(nome).winfo_reqheight() / escala, 520, nome)  # A janela tem 700 e as abas e o Fechar ocupam uns 150
        # À direita da lista de 340 e das margens sobram 572 dos 940: mais largo que isso ficaria cortado
        self.assertLessEqual(refs["abas"].winfo_reqwidth() / escala, 572)
        self.assertLessEqual(refs["dialogo"].winfo_reqheight() / escala, 700)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    # --- Escolher a situação e guardar o que foi escrito só na memória ---
    def test_escolher_outra_situacao_troca_o_pedido_as_secoes_e_zera_o_resultado(self):
        refs = self.abrir()
        outra = dt.SITUACOES[4]
        self.escrever_o_modelo(refs)
        refs["conferir"]()
        self.assertEqual(refs["abas"].get(), "Resultado")
        refs["botoes"][outra.id].invoke()
        self.assertEqual(refs["estado"]["id"], outra.id)
        self.assertEqual(refs["titulo"].cget("text"), outra.titulo)
        self.assertEqual(self.texto(refs["relato"]), dt.relato(outra))
        self.assertIn("Seções esperadas (post-mortem): Resumo em 2 frases", refs["secoes"].cget("text"))
        self.assertEqual(refs["abas"].get(), "Escrever")
        for caixa in (refs["documento"], refs["resultado"], refs["seu_documento"], refs["modelo_certo"]):
            self.assertEqual(self.texto(caixa), "")
        self.assertEqual(self.nome_da_nota(refs), "Confira o seu documento para ver a nota.")
        self.assertIsNone(refs["estado"]["resultado"])

    def test_o_que_voce_escreveu_volta_ao_voltar_para_a_situacao_e_limpar_esquece(self):
        refs = self.abrir()
        primeira, outra = dt.SITUACOES[0], dt.SITUACOES[3]
        self.escrever(refs, "meu rascunho do runbook")
        refs["botoes"][outra.id].invoke()
        self.assertEqual(self.texto(refs["documento"]), "")  # Na outra situação o quadro começa vazio
        self.escrever(refs, "meu rascunho do POP")
        refs["botoes"][primeira.id].invoke()
        self.assertEqual(self.texto(refs["documento"]), "meu rascunho do runbook")
        refs["botoes"][outra.id].invoke()
        self.assertEqual(self.texto(refs["documento"]), "meu rascunho do POP")
        refs["botao_limpar"].invoke()
        self.assertEqual(self.texto(refs["documento"]), "")
        refs["botoes"][primeira.id].invoke()
        refs["botoes"][outra.id].invoke()
        self.assertEqual(self.texto(refs["documento"]), "")  # Limpar também esquece o rascunho
        self.assertEqual(list(refs["rascunhos"]), [primeira.id])

    # --- Conferir ---
    def test_conferir_o_modelo_mostra_nota_cem_a_conta_os_itens_e_guarda_a_melhor_nota(self):
        refs = self.abrir()
        s = self.escrever_o_modelo(refs)
        r = refs["conferir"]()
        self.assertEqual(r.nota, 100)
        self.assertEqual(refs["abas"].get(), "Resultado")
        self.assertEqual(self.nome_da_nota(refs), "Nota 100 de 100")
        self.assertIn(dt.veredito(100), refs["conta"].cget("text"))
        self.assertIn(r.conta, refs["conta"].cget("text"))
        self.assertEqual(refs["melhor"].cget("text"), "Sua melhor nota nesta situação: 100 de 100.")
        self.assertEqual(len(self.trechos(refs["resultado"], "ok")), len(r.itens))
        self.assertEqual(self.trechos(refs["resultado"], "erro"), [])
        self.assertEqual(dt.melhor_nota(s.id), 100)
        self.assertEqual(refs["botoes"][s.id].cget("text"), f"{s.titulo}   ✔ 100")
        self.assertEqual(refs["resumo"].cget("text"), "Com nota: 1 de 6    Boas (80+): 1")
        self.assertEqual(self.texto(refs["seu_documento"]), dt.limpar_texto(s.modelo))
        self.assertEqual(self.texto(refs["modelo_certo"]), dt.texto_do_modelo(s.id))
        self.assertIs(refs["estado"]["resultado"], r)

    def test_documento_fraco_mostra_os_itens_com_erro_em_vermelho_e_a_dica_de_cada_um(self):
        refs = self.abrir()
        self.escrever(refs, "Fila de impressão travada\n\nQuando a fila travar, reinicie o spooler e pronto. Se não funcionar, chame alguém da TI.")
        r = refs["conferir"]()
        self.assertEqual(r.nota, 0)
        self.assertEqual(self.nome_da_nota(refs), "Nota 0 de 100")
        erros = self.trechos(refs["resultado"], "erro")
        self.assertEqual(len(erros), len(r.itens))
        self.assertIn("✘ Seções (0 de 35)", erros[0])
        self.assertIn("Faltam 8 de 8 seções", self.texto(refs["resultado"]))
        self.assertIn("chame alguém", self.texto(refs["resultado"]))
        self.assertIn(dt.veredito(0), refs["conta"].cget("text"))

    def test_so_a_melhor_nota_fica_guardada(self):
        refs = self.abrir()
        s = self.escrever_o_modelo(refs)
        refs["conferir"]()
        self.escrever(refs, "Runbook\nObjetivo\nDestravar a fila.")
        refs["conferir"]()
        self.assertEqual(dt.melhor_nota(s.id), 100)
        self.assertEqual(refs["melhor"].cget("text"), "Sua melhor nota nesta situação: 100 de 100.")
        self.assertLess(refs["estado"]["resultado"].nota, 100)

    def test_documento_vazio_pede_para_escrever_e_nao_guarda_nota(self):
        refs = self.abrir()
        r = refs["conferir"]()
        self.assertIsNone(r)
        self.assertEqual(refs["mensagem"].cget("text"), "✘ Escreva (ou cole) o documento antes de conferir.")
        self.assertEqual(refs["abas"].get(), "Escrever")
        self.assertIsNone(dt.melhor_nota(dt.SITUACOES[0].id))
        self.assertEqual(self.nome_da_nota(refs), "Confira o seu documento para ver a nota.")
        self.escrever(refs, "   \n\n ")
        self.assertIsNone(refs["conferir"]())

    def test_com_senha_no_texto_a_nota_fica_limitada_e_o_valor_nao_vai_para_o_resultado_nem_para_o_banco(self):
        refs = self.abrir()
        s = self.escrever_o_modelo(refs)
        valor = "Spool" + "2026!"
        self.escrever(refs, s.modelo + f"\nSenha do administrador: {valor}")
        r = refs["conferir"]()
        self.assertEqual(r.nota, dt.TETO_COM_SEGREDO)
        self.assertIn("Tire a senha", refs["conta"].cget("text"))
        self.assertIn("PERIGO", self.texto(refs["resultado"]))
        self.assertNotIn(valor, refs["conta"].cget("text"))
        self.assertNotIn(valor, self.texto(refs["resultado"]))  # A dica diz a linha do segredo, nunca o segredo
        with cand_db._conexao() as con:
            tudo = " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta"))
        self.assertNotIn(valor, tudo)
        self.assertEqual(dt.melhor_nota(s.id), dt.TETO_COM_SEGREDO)

    def test_o_texto_digitado_nunca_vai_para_o_banco_so_o_numero(self):
        refs = self.abrir()
        s = dt.situacao(refs["estado"]["id"])
        self.escrever(refs, "Runbook\nObjetivo\nSEGREDO-ZEBRA-4242 acontece aqui.\nCorreção\n1. Reinicie SEGREDO-ZEBRA-4242.")
        refs["conferir"]()
        with cand_db._conexao() as con:
            tudo = " ".join(f"{l['chave']}={l['valor']}" for l in con.execute("SELECT chave, valor FROM meta"))
            outras = [t for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        self.assertNotIn("ZEBRA", tudo)
        for tabela in outras:
            with cand_db._conexao() as con:
                linhas = con.execute(f'SELECT * FROM "{tabela}"').fetchall()
            self.assertNotIn("ZEBRA", " ".join(str(tuple(l)) for l in linhas), tabela)
        self.assertEqual(dt.melhor_nota(s.id), refs["estado"]["resultado"].nota)

    def test_se_o_banco_estiver_ocupado_o_resultado_aparece_mesmo_assim(self):
        refs = self.abrir()
        self.escrever_o_modelo(refs)
        with mock.patch.object(dt, "registrar", side_effect=sqlite3.OperationalError("database is locked")), mock.patch.object(dt_gui, "print_log") as log:
            r = refs["conferir"]()
        self.assertEqual(r.nota, 100)
        self.assertEqual(self.nome_da_nota(refs), "Nota 100 de 100")
        self.assertEqual(refs["melhor"].cget("text"), "Não consegui guardar a nota agora (o banco está ocupado).")
        self.assertIn("não guardei a nota", log.call_args.args[0])  # Fica no log do app, para quem for investigar

    def test_ctrl_enter_confere_e_nao_quebra_a_linha(self):
        refs = self.abrir()
        self.escrever_o_modelo(refs)
        self.assertTrue(refs["documento"]._textbox.bind("<Control-Return>"))  # O bind do CTkTextbox não devolve nada: pergunta ao Text de dentro
        self.assertEqual(refs["atalho_conferir"](), "break")
        self.assertEqual(refs["abas"].get(), "Resultado")
        self.assertEqual(refs["estado"]["resultado"].nota, 100)

    # --- Copiar ---
    def test_copiar_modelo_em_branco_copia_o_do_tipo_da_situacao_aberta(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        self.assertTrue(refs["copiar_branco"]())
        anexar.assert_called_once_with(dt.modelo_em_branco("runbook"))
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Copiado")
        refs["botoes"][dt.SITUACOES[4].id].invoke()
        refs["botao_copiar_branco"].invoke()
        self.assertEqual(anexar.call_args.args[0], dt.modelo_em_branco("postmortem"))
        refs["botao_copiar_branco2"].invoke()
        self.assertEqual(anexar.call_count, 3)
        self.assertEqual(limpar.call_count, 3)

    def test_copiar_o_documento_modelo_so_depois_de_conferir(self):
        limpar, anexar = self.copiando()
        refs = self.abrir()
        self.assertFalse(refs["copiar_modelo"]())
        self.assertIn("Confira o seu documento primeiro", refs["aviso_copia"].cget("text"))
        anexar.assert_not_called()
        s = self.escrever_o_modelo(refs)
        refs["conferir"]()
        self.assertTrue(refs["copiar_modelo"]())
        anexar.assert_called_once_with(dt.texto_do_modelo(s.id))

    # --- A aba dos tipos ---
    def test_a_aba_tipos_de_documento_explica_os_tres_tipos_e_as_secoes(self):
        refs = self.abrir()
        guia = self.texto(refs["guia"])
        for nome, texto in dt.GUIA:
            self.assertIn(nome, guia)
            self.assertIn(texto, guia)
        for tipo in dt.TIPOS.values():
            for secao in tipo.secoes:
                self.assertIn(secao.nome, guia)
        self.assertIn("forma comum de organizar", guia)
        self.assertNotIn("oficial", guia)
        rotulos = [w.cget("text") for w in refs["abas"].tab("Tipos de documento").winfo_children() if isinstance(w, ctk.CTkLabel)]
        self.assertIn(dt.AVISO, rotulos)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def sem_corte(self, tela):
        """A tela passa pelo conferidor do motor e nenhum texto, rótulo ou campo foi cortado por ser grande demais."""
        validada = celular.validar(tela)
        self.assertLessEqual(len(validada["blocos"]), celular.MAX_BLOCOS)
        for antes, depois in zip(tela["blocos"], validada["blocos"]):
            for chave in ("texto", "rotulo", "valor"):
                if chave in antes:
                    self.assertEqual(antes[chave], depois[chave], chave)
            for opcao in antes.get("itens", []):
                self.assertLessEqual(len(opcao["rotulo"]), celular.MAX_ROTULO)
                self.assertLessEqual(len(opcao["detalhe"]), 300)
        return validada

    def abrir_situacao(self, sid=RUNBOOK):
        return self.sem_corte(celular_doc.agir("situacao", {"s": sid}, {}))

    def conferir(self, sid, documento):
        return self.sem_corte(celular_doc.agir("conferir", {"s": sid}, {"documento": documento}))

    def test_a_funcao_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(celular_doc.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual((celular_doc.ID, celular_doc.TITULO), ("documentacao_ti", "📚 Documentação de TI"))
        self.assertGreaterEqual(len(celular_doc.RESUMO), 25)
        self.assertFalse(celular_doc.RESUMO.startswith("Novo"))
        for palavra in ("runbook", "POP", "post-mortem"):
            self.assertIn(palavra, celular_doc.RESUMO)
        with mock.patch.object(celular, "ADAPTADORES", ("celular_documentacao_ti",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["documentacao_ti"])  # Pelo motor, com a lista trocada pela do teste

    def test_nao_repete_id_nem_emoji_de_outra_funcao_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_documentacao_ti")))), mock.patch.dict(celular._cache, {"modulos": None}):
            outras = [f for f in celular.funcoes() if f.ID != celular_doc.ID]  # Ignora a própria (depois da junção ela também está na lista)
            self.assertGreater(len(outras), 5)  # Carregou as outras de verdade
            self.assertNotIn(celular_doc.ID, [f.ID for f in outras])
            self.assertNotIn(celular_doc.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_lupa_do_celular_acha_a_funcao_pelo_titulo_e_pelo_resumo(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_documentacao_ti")))), mock.patch.dict(celular._cache, {"modulos": None}):
            for palavra in PALAVRAS_DA_LUPA:
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")  # Pelo tipo: a posição muda quando entram funções
                self.assertIn(("📚 Documentação de TI", "documentacao_ti"), [(i["rotulo"], i.get("funcao")) for i in lista["itens"]], palavra)
            for palavra in PALAVRAS_DA_LUPA:
                self.assertFalse(palavra.startswith("novo"))
                self.assertNotIn(palavra, ("radar", "linkedin"))

    def test_o_motor_abre_a_lista_a_situacao_e_confere_pelo_mesmo_caminho_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_documentacao_ti",)), mock.patch.dict(celular._cache, {"modulos": None}):
            lista = celular.agir("documentacao_ti", "abrir")
            self.assertEqual(len(tela_blocos(lista, "opcoes")[0]["itens"]), 6)
            situacao = celular.agir("documentacao_ti", "situacao", {"s": RUNBOOK}, {})
            self.assertEqual(tela_blocos(situacao, "campo")[0]["nome"], "documento")
            resultado = celular.agir("documentacao_ti", "conferir", {"s": RUNBOOK}, {"documento": modelo(RUNBOOK), "nome_estranho!": "x"})
            self.assertIn("Nota 100 de 100", texto_da_tela(resultado))
            with self.assertRaises(ValueError):
                celular.agir("documentacao_ti", "conferir", {"s": "nao_existe"}, {"documento": "x"})

    def test_a_lista_mostra_as_seis_situacoes_com_a_melhor_nota_e_os_modelos_em_branco(self):
        tela = self.sem_corte(celular_doc.abrir())
        opcoes = tela_blocos(tela, "opcoes")[0]["itens"]
        self.assertEqual([(o["rotulo"], o["acao"], o["dados"], o["detalhe"]) for o in opcoes],
                         [(s.titulo, "situacao", {"s": s.id}, "Ainda não feita") for s in dt.SITUACOES])
        self.assertIn("0 de 6 situações com nota; 0 com nota 80 ou mais.", texto_da_tela(tela))
        self.assertIn(dt.AVISO, texto_da_tela(tela))
        botoes = tela_blocos(tela, "botao")
        self.assertEqual([(b["acao"], b["dados"]) for b in botoes], [("guia", {})])
        copias = {c["rotulo"]: c["texto"] for c in tela_blocos(tela, "copiar")}
        self.assertEqual(sorted(copias.values()), sorted(dt.EM_BRANCO.values()))
        self.assertEqual(len(copias), 3)
        dt.registrar(POP, 77)
        dt.registrar(POSTMORTEM, 91)
        tela = self.sem_corte(celular_doc.abrir())
        detalhes = {o["dados"]["s"]: o["detalhe"] for o in tela_blocos(tela, "opcoes")[0]["itens"]}
        self.assertEqual((detalhes[POP], detalhes[POSTMORTEM], detalhes[RUNBOOK]), ("Melhor nota: 77 de 100", "Melhor nota: 91 de 100", "Ainda não feita"))
        self.assertIn("2 de 6 situações com nota; 1 com nota 80 ou mais.", texto_da_tela(tela))

    def test_a_tela_da_situacao_tem_pedido_fatos_secoes_o_campo_e_os_botoes(self):
        for s in dt.SITUACOES:
            tela = self.abrir_situacao(s.id)
            texto = texto_da_tela(tela)
            self.assertIn(s.pedido, texto)
            for fato in s.fatos:
                self.assertIn("• " + fato, texto)
            self.assertIn(" · ".join(x.nome for x in dt.TIPOS[s.tipo].secoes), texto)
            campos = tela_blocos(tela, "campo")
            self.assertEqual([(c["nome"], c["linhas"], c["valor"]) for c in campos], [("documento", 10, "")])
            self.assertEqual(tela["blocos"][0]["acao"], "abrir")  # ← Situações
            self.assertEqual(tela["blocos"][0]["rotulo"], "← Situações")
            botoes = tela_blocos(tela, "opcoes")[0]["itens"]
            self.assertEqual([(b["rotulo"], b["acao"], b["dados"]) for b in botoes], [("✔ Conferir", "conferir", {"s": s.id}), ("🗑 Limpar", "situacao", {"s": s.id})])
            self.assertEqual([c["texto"] for c in tela_blocos(tela, "copiar")], [dt.modelo_em_branco(s.tipo)])
            self.assertFalse(tela["manter"])

    def test_conferir_o_modelo_mostra_nota_cem_um_aviso_por_item_o_modelo_e_o_texto_volta_no_campo(self):
        for s in dt.SITUACOES:
            tela = self.conferir(s.id, s.modelo)
            texto = texto_da_tela(tela)
            self.assertIn("Nota 100 de 100", texto)
            self.assertIn(dt.veredito(100), texto)
            avisos = tela_blocos(tela, "aviso")
            self.assertEqual(len(avisos), len(dt.ITENS[s.tipo]))
            self.assertTrue(all(a["ok"] for a in avisos), s.id)
            self.assertIn(dt.texto_do_modelo(s.id), texto)
            self.assertEqual({c["texto"] for c in tela_blocos(tela, "copiar")}, {dt.modelo_em_branco(s.tipo), dt.texto_do_modelo(s.id)})
            self.assertEqual(tela_blocos(tela, "campo")[0]["valor"], s.modelo)  # O texto que você mandou volta no campo
            self.assertTrue(tela["manter"])  # A página fica na altura em que você tocou
            self.assertEqual(dt.melhor_nota(s.id), 100)
            self.assertIn("Sua melhor nota nesta situação: 100 de 100.", texto)

    def test_documento_fraco_volta_com_itens_com_erro_e_a_conta(self):
        tela = self.conferir(POP, "Criar usuário\nObjetivo\nCriar a conta de rede da pessoa nova.\nPassos\n1. Abra o AD.\n2. O usuário.\n3. Salve.")
        avisos = tela_blocos(tela, "aviso")
        self.assertEqual(len(avisos), 9)
        self.assertTrue(any(not a["ok"] for a in avisos))
        self.assertTrue(any(a["ok"] for a in avisos))
        self.assertIn("✘ Seções", "\n".join(a["texto"] for a in avisos))
        self.assertIn("Conta da nota:", texto_da_tela(tela))
        self.assertEqual(tela_blocos(tela, "campo")[0]["valor"], "Criar usuário\nObjetivo\nCriar a conta de rede da pessoa nova.\nPassos\n1. Abra o AD.\n2. O usuário.\n3. Salve.")

    def test_documento_vazio_ou_sem_campo_volta_a_mesma_tela_com_aviso_vermelho_e_sem_nota(self):
        for campos in ({"documento": ""}, {"documento": "  \n "}, {}, {"documento": 5}, {"documento": None}):
            tela = self.sem_corte(celular_doc.agir("conferir", {"s": RUNBOOK}, campos))
            avisos = tela_blocos(tela, "aviso")
            self.assertEqual([(a["texto"], a["ok"]) for a in avisos], [("Escreva (ou cole) o documento antes de conferir.", False)], campos)
            self.assertTrue(tela["manter"])
            self.assertNotIn("Nota ", texto_da_tela(tela).replace("Nota 0", "x"))
            self.assertEqual(len(tela_blocos(tela, "campo")), 1)
        self.assertIsNone(dt.melhor_nota(RUNBOOK))

    def test_situacao_que_nao_existe_e_value_error_e_acao_desconhecida_volta_para_a_lista(self):
        for dados in ({"s": "nao_existe"}, {}, {"s": None}, {"s": 3}):
            for acao in ("situacao", "conferir"):
                with self.assertRaises(ValueError):
                    celular_doc.agir(acao, dados, {"documento": "x"})
        self.assertEqual(celular_doc.agir("outra_coisa", {}, {}), celular_doc.abrir())
        self.assertEqual(celular_doc.agir("abrir", {}, {}), celular_doc.abrir())

    def test_o_guia_explica_os_tres_tipos_e_tem_o_caminho_de_volta(self):
        tela = self.sem_corte(celular_doc.agir("guia", {}, {}))
        self.assertEqual((tela["blocos"][0]["rotulo"], tela["blocos"][0]["acao"]), ("← Situações", "abrir"))
        texto = texto_da_tela(tela)
        for nome, conteudo in dt.GUIA:
            self.assertIn(nome, texto)
            self.assertIn(conteudo, texto)
        for tipo in dt.TIPOS.values():
            self.assertIn(dt.texto_das_secoes(tipo.id), texto)
        self.assertIn("forma comum de organizar", texto)
        self.assertNotIn("oficial", texto)

    def test_se_o_banco_estiver_ocupado_a_tela_mostra_o_resultado_e_avisa(self):
        with mock.patch.object(dt, "registrar", side_effect=sqlite3.OperationalError("database is locked")):
            tela = self.conferir(RUNBOOK, modelo(RUNBOOK))
        texto = texto_da_tela(tela)
        self.assertIn("Nota 100 de 100", texto)
        self.assertIn("Não consegui guardar a nota agora (o banco do PC está ocupado).", texto)

    def test_com_senha_no_texto_o_aviso_vermelho_aparece_e_o_valor_nao_e_repetido_no_resultado(self):
        valor = "Spool" + "2026!"
        tela = self.conferir(RUNBOOK, modelo(RUNBOOK) + f"\nSenha do administrador: {valor}")
        texto = texto_da_tela(tela)
        self.assertIn("Nota 50 de 100", texto)
        self.assertIn("Tire a senha", texto)
        perigo = [a for a in tela_blocos(tela, "aviso") if "PERIGO" in a["texto"]]
        self.assertEqual(len(perigo), 1)
        self.assertFalse(perigo[0]["ok"])
        self.assertNotIn(valor, perigo[0]["texto"])
        self.assertEqual(dt.melhor_nota(RUNBOOK), 50)

    def test_documento_no_limite_do_campo_do_celular_e_gigante_nao_derrubam_a_tela(self):
        for documento in ("a" * celular.MAX_TEXTO, modelo(POSTMORTEM) * 3, "x\n" * 5000):
            documento = documento[:celular.MAX_TEXTO]  # O motor corta o que o celular manda no tamanho de um campo
            tela = self.conferir(POSTMORTEM, documento)
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        tela = celular.validar(celular_doc.agir("conferir", {"s": POSTMORTEM}, celular.campos_validos({"documento": "y" * 50000})))
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_todas_as_telas_de_todas_as_situacoes_passam_pela_conferencia_do_motor(self):
        for s in dt.SITUACOES:
            for tela in (celular_doc.agir("situacao", {"s": s.id}, {}), celular_doc.agir("conferir", {"s": s.id}, {"documento": s.modelo}),
                         celular_doc.agir("conferir", {"s": s.id}, {"documento": dt.modelo_em_branco(s.tipo)}), celular_doc.agir("conferir", {"s": s.id}, {"documento": ""})):
                self.sem_corte(tela)
        self.sem_corte(celular_doc.agir("guia", {}, {}))


if __name__ == "__main__":
    unittest.main()
