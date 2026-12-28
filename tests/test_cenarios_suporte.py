"""Cenários de suporte (treino de entrevista de help desk): conteúdo bem formado, regras da nota e da melhor nota no banco, e a janela escondida.
Nada real: pasta temporária, janela escondida, sem IA e sem internet."""
import re
import tkinter
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.cenarios_suporte as cenarios
import modules.cenarios_suporte_gui as cenarios_gui
import modules.ui_tema as tema

TEMAS = {"nao_liga", "sem_internet", "impressora", "lento", "senha", "email", "tela_azul", "golpe", "vpn", "pendrive", "nervoso", "prioridade"}
# Nada de marca específica no conteúdo (palavras inteiras, sem diferenciar maiúsculas)
MARCAS = ("windows", "microsoft", "office", "outlook", "excel", "gmail", "google", "chrome", "firefox", "edge", "apple", "mac", "linux", "android",
          "iphone", "cisco", "dell", "lenovo", "hp", "samsung", "whatsapp", "teams", "zoom", "anydesk", "zabbix", "kaspersky", "norton")
# O que o suporte não faz: a melhor opção de nenhuma rodada pode mandar fazer isso
PROIBIDO_NA_MELHOR = ("reinstalar", "formatar", "desligar o antivírus", "desativar o antivírus", "pedir a senha", "anotar a senha")
LIMITE_DA_LINHA = 95  # Caracteres do texto de uma opção: o botão da janela tem uma linha só


def todos_os_textos():
    for c in cenarios.CENARIOS:
        yield c["titulo"]
        yield c["situacao"]
        yield c["entrevista"]
        for pergunta, melhor, piores in c["rodadas"]:
            yield pergunta
            for texto, porque in [melhor] + piores:
                yield texto
                yield porque


class TestConteudo(unittest.TestCase):
    def test_os_12_temas_pedidos_com_ids_e_titulos_unicos(self):
        ids = [c["id"] for c in cenarios.CENARIOS]
        self.assertEqual(len(ids), 12)
        self.assertEqual(set(ids), TEMAS)
        titulos = [c["titulo"] for c in cenarios.CENARIOS]
        self.assertEqual(len(set(titulos)), len(titulos))
        for i in ids:
            self.assertRegex(i, r"^[a-z_]+$")

    def test_cada_cenario_tem_3_rodadas_de_4_opcoes_e_so_uma_certa(self):
        for c in cenarios.CENARIOS:
            self.assertEqual(len(c["rodadas"]), cenarios.RODADAS, c["id"])
            for r in range(cenarios.RODADAS):
                self.assertEqual(len(cenarios.opcoes(c["id"], r)), cenarios.OPCOES, (c["id"], r))
                certas = [cenarios.responder(c["id"], r, e)[0] for e in range(cenarios.OPCOES)]
                self.assertEqual(sum(certas), 1, (c["id"], r))
                self.assertTrue(certas[cenarios.MELHOR], (c["id"], r))

    def test_nenhum_texto_vazio_e_toda_opcao_tem_o_porque(self):
        for texto in todos_os_textos():
            self.assertIsInstance(texto, str)
            self.assertEqual(texto, texto.strip())
            self.assertGreater(len(texto), 5, texto)
        for c in cenarios.CENARIOS:
            frases = [f for f in re.split(r"(?<=[.!?])\s+", c["situacao"]) if f]
            self.assertIn(len(frases), (2, 3), c["id"])  # A situação tem 2 ou 3 frases
            self.assertGreater(len(c["entrevista"]), 60, c["id"])
            for r, (pergunta, melhor, piores) in enumerate(c["rodadas"]):
                self.assertTrue(pergunta.endswith("?"), (c["id"], r))
                self.assertEqual(len(piores), cenarios.OPCOES - 1, (c["id"], r))
                for texto, porque in [melhor] + piores:
                    self.assertTrue(25 <= len(porque) <= 300, (c["id"], r, porque))  # Explicação curta, mas que de fato explica
                    self.assertNotEqual(texto, porque)

    def test_opcoes_diferentes_entre_si_e_cabem_em_uma_linha(self):
        for c in cenarios.CENARIOS:
            for r in range(cenarios.RODADAS):
                textos = [t for t, _ in cenarios.opcoes(c["id"], r)]
                self.assertEqual(len(set(textos)), cenarios.OPCOES, (c["id"], r))
                for t in textos:
                    self.assertLessEqual(len(t), LIMITE_DA_LINHA, t)

    def test_sem_marca_sem_email_e_sem_numero_de_telefone(self):
        for texto in todos_os_textos():
            self.assertNotIn("@", texto)
            self.assertIsNone(re.search(r"\d{5,}", texto), texto)
            for marca in MARCAS:
                self.assertIsNone(re.search(rf"\b{marca}\b", texto, re.IGNORECASE), f"{marca}: {texto}")

    def test_a_melhor_nunca_manda_fazer_o_que_o_suporte_nao_faz(self):
        for c in cenarios.CENARIOS:
            for r in range(cenarios.RODADAS):
                melhor = cenarios.melhor_opcao(c["id"], r)[0].lower()
                for proibido in PROIBIDO_NA_MELHOR:
                    self.assertNotIn(proibido, melhor, (c["id"], r))

    def test_o_texto_de_cada_opcao_cabe_em_uma_linha_do_botao_da_janela(self):
        raiz = tkinter.Tk()
        raiz.withdraw()
        try:
            fonte = tema.fonte(13)  # A fonte do botão
            mais_larga = max(fonte.measure(t) for c in cenarios.CENARIOS for r in range(cenarios.RODADAS) for t, _ in cenarios.opcoes(c["id"], r))
        finally:
            raiz.destroy()
        self.assertLess(mais_larga, cenarios_gui.LARGURA_DO_TEXTO - 60, mais_larga)


class TestLogica(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_ordem_embaralhada_mas_sempre_a_mesma_para_a_mesma_semente(self):
        ordem = cenarios.ordem_das_opcoes("nao_liga", 0, 7)
        self.assertEqual(sorted(ordem), [0, 1, 2, 3])
        self.assertEqual(ordem, cenarios.ordem_das_opcoes("nao_liga", 0, 7))
        self.assertGreater(len({tuple(cenarios.ordem_das_opcoes("nao_liga", 0, s)) for s in range(30)}), 5)  # Outra semente, outra ordem
        # A melhor opção não fica sempre no mesmo lugar
        lugares = {cenarios.ordem_das_opcoes(c["id"], r, s).index(cenarios.MELHOR) for c in cenarios.CENARIOS for r in range(3) for s in range(3)}
        self.assertEqual(lugares, {0, 1, 2, 3})

    def test_ordem_com_cenario_ou_rodada_que_nao_existe(self):
        for argumentos in (("nada", 0, 1), ("nao_liga", 3, 1), ("nao_liga", -1, 1), ("nao_liga", "0", 1)):
            with self.assertRaises(ValueError, msg=argumentos):
                cenarios.ordem_das_opcoes(*argumentos)

    def test_responder_certo_errado_e_escolha_invalida(self):
        melhor_porque = cenarios.melhor_opcao("senha", 0)[1]
        self.assertEqual(cenarios.responder("senha", 0, cenarios.MELHOR), (True, melhor_porque))
        for escolha in (1, 2, 3):
            acertou, porque = cenarios.responder("senha", 0, escolha)
            self.assertFalse(acertou)
            self.assertEqual(porque, cenarios.opcoes("senha", 0)[escolha][1])  # O porquê é o da opção escolhida, não o da melhor
            self.assertNotEqual(porque, melhor_porque)
        for ruim in (-1, 4, None, "0", 1.0):
            with self.assertRaises(ValueError, msg=ruim):
                cenarios.responder("senha", 0, ruim)
        with self.assertRaises(ValueError):
            cenarios.responder("senha", 3, 0)
        with self.assertRaises(ValueError):
            cenarios.responder("nada", 0, 0)

    def test_nota_conta_as_rodadas_certas(self):
        self.assertEqual(cenarios.nota("vpn", [0, 0, 0]), 3)
        self.assertEqual(cenarios.nota("vpn", [1, 2, 3]), 0)
        self.assertEqual(cenarios.nota("vpn", [0, 1, 0]), 2)
        self.assertEqual(cenarios.nota("vpn", [3, 0, 2]), 1)
        for ruim in ([], [0, 0], [0, 0, 0, 0]):
            with self.assertRaises(ValueError, msg=ruim):
                cenarios.nota("vpn", ruim)
        with self.assertRaises(ValueError):
            cenarios.nota("vpn", [0, 0, 9])

    def test_melhor_nota_so_sobe_e_fica_no_banco(self):
        self.assertIsNone(cenarios.melhor_nota("vpn"))
        self.assertEqual(cenarios.registrar("vpn", [0, 1, 2]), (1, 1))
        self.assertEqual(cenarios.registrar("vpn", [0, 0, 3]), (2, 2))
        self.assertEqual(cenarios.registrar("vpn", [1, 1, 1]), (0, 2))  # Tentativa pior: a melhor nota fica
        self.assertEqual(cenarios.melhor_nota("vpn"), 2)
        self.assertEqual(cand_db.meta_obter("cenarios_suporte:vpn"), "2")
        self.assertEqual(cenarios.registrar("vpn", [0, 0, 0]), (3, 3))
        self.assertEqual(cenarios.melhor_nota("vpn"), 3)
        self.assertIsNone(cenarios.melhor_nota("senha"))  # Um cenário não mexe no outro

    def test_nota_zero_tambem_conta_como_feito(self):
        cenarios.registrar("golpe", [1, 1, 1])
        self.assertEqual(cenarios.melhor_nota("golpe"), 0)
        self.assertEqual(cenarios.progresso(), {"total": 12, "feitos": 1, "perfeitos": 0})

    def test_valor_estragado_no_banco_vira_nao_feito_e_o_proximo_registro_conserta(self):
        for lixo in ("abc", "7", "-1", "", "2.5"):
            cand_db.meta_salvar("cenarios_suporte:lento", lixo)
            self.assertIsNone(cenarios.melhor_nota("lento"), lixo)
        self.assertEqual(cenarios.registrar("lento", [0, 1, 1]), (1, 1))
        self.assertEqual(cenarios.melhor_nota("lento"), 1)

    def test_progresso_conta_feitos_e_perfeitos(self):
        self.assertEqual(cenarios.progresso(), {"total": 12, "feitos": 0, "perfeitos": 0})
        cenarios.registrar("vpn", [0, 0, 0])
        cenarios.registrar("senha", [0, 1, 0])
        cenarios.registrar("lento", [0, 0, 0])
        self.assertEqual(cenarios.progresso(), {"total": 12, "feitos": 3, "perfeitos": 2})

    def test_sequencia_ideal_e_proximo_cenario(self):
        sequencia = cenarios.sequencia_ideal("nao_liga")
        self.assertEqual(sequencia, [cenarios.melhor_opcao("nao_liga", r)[0] for r in range(3)])
        ids = [c["id"] for c in cenarios.CENARIOS]
        self.assertEqual(cenarios.proximo(ids[0]), ids[1])
        self.assertEqual(cenarios.proximo(ids[-1]), ids[0])  # Depois do último, volta ao primeiro
        with self.assertRaises(ValueError):
            cenarios.proximo("nada")


def escondendo(criar):
    """Faz o diálogo sair da tela assim que é criado: ninguém joga em tela cheia e vê uma janela surgir."""
    def criar_escondido(*args, **kwargs):
        dialogo = criar(*args, **kwargs)
        dialogo.withdraw()
        return dialogo
    return criar_escondido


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
        esconder = mock.patch.object(tema, "criar_dialogo", escondendo(tema.criar_dialogo))
        esconder.start()
        self.addCleanup(esconder.stop)

    def abrir(self):
        refs = cenarios_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        return refs

    def telas_visiveis(self, refs):
        return [nome for nome, tela in refs["telas"].items() if tela.winfo_manager()]

    def botao_da_melhor(self, refs, cenario_id, rodada):
        texto = cenarios.melhor_opcao(cenario_id, rodada)[0]
        return next(b for b in refs["opcoes"] if b.cget("text") == texto)

    def botao_de_uma_pior(self, refs, cenario_id, rodada):
        texto = cenarios.melhor_opcao(cenario_id, rodada)[0]
        return next(b for b in refs["opcoes"] if b.cget("text") != texto)

    def jogar(self, refs, cenario_id, certas):
        """Responde as 3 rodadas (todas certas ou todas erradas), clicando em Próxima depois de cada uma."""
        for r in range(cenarios.RODADAS):
            (self.botao_da_melhor if certas else self.botao_de_uma_pior)(refs, cenario_id, r).invoke()
            refs["proxima"].invoke()

    def test_abre_escondida_na_lista_com_os_12_cenarios_e_nenhuma_nota(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        self.assertEqual(refs["dialogo"].title(), "🎧 Cenários de suporte")
        self.assertEqual(self.telas_visiveis(refs), ["lista"])
        self.assertEqual(set(refs["botoes"]), TEMAS)
        for c in cenarios.CENARIOS:
            self.assertEqual(refs["botoes"][c["id"]].cget("text"), c["titulo"])
            self.assertEqual(refs["notas"][c["id"]].cget("text"), "ainda não feito")
        self.assertIn("0 de 12 cenários feitos", refs["progresso"].cget("text"))
        self.assertTrue(refs["dialogo"].bind("<Escape>"))

    def test_clicar_no_cenario_mostra_situacao_passo_pergunta_e_4_opcoes_embaralhadas(self):
        refs = self.abrir()
        refs["botoes"]["senha"].invoke()
        c = cenarios.cenario("senha")
        self.assertEqual(self.telas_visiveis(refs), ["cenario"])
        self.assertEqual(refs["titulo"].cget("text"), c["titulo"])
        self.assertEqual(refs["situacao"].cget("text"), c["situacao"])
        self.assertEqual(refs["passo"].cget("text"), "Passo 1 de 3")
        self.assertEqual(refs["pergunta"].cget("text"), c["rodadas"][0][0])
        self.assertEqual(refs["feedback"].cget("text"), "")
        self.assertEqual(refs["proxima"].cget("state"), "disabled")  # Só depois de responder
        refs["iniciar"]("senha", semente=5)
        esperado = [cenarios.opcoes("senha", 0)[i][0] for i in cenarios.ordem_das_opcoes("senha", 0, 5)]
        self.assertEqual([b.cget("text") for b in refs["opcoes"]], esperado)
        self.assertEqual(len(set(esperado)), 4)

    def test_acertar_pinta_de_verde_mostra_o_porque_e_libera_a_proxima(self):
        refs = self.abrir()
        refs["iniciar"]("vpn", semente=1)
        melhor_texto, melhor_porque = cenarios.melhor_opcao("vpn", 0)
        botao = self.botao_da_melhor(refs, "vpn", 0)
        botao.invoke()
        self.assertEqual(refs["feedback"].cget("text"), f"✔ Boa escolha! {melhor_porque}")
        self.assertEqual(tuple(refs["feedback"].cget("text_color")), tema.cor_par("sucesso"))
        self.assertEqual(tuple(botao.cget("fg_color")), tema.cor_par("sucesso"))
        self.assertEqual(refs["dica"].winfo_manager(), "")  # Acertou: não precisa dizer qual era a melhor
        self.assertEqual(refs["proxima"].cget("state"), "normal")
        self.assertEqual(refs["proxima"].cget("text"), "Próxima ➜")
        refs["opcoes"][0].invoke()  # Depois de responder, o clique em outra opção não muda nada
        refs["opcoes"][1].invoke()
        self.assertEqual(refs["estado"]["escolhas"], [cenarios.MELHOR])
        self.assertEqual(refs["feedback"].cget("text"), f"✔ Boa escolha! {melhor_porque}")

    def test_errar_mostra_o_porque_da_escolhida_e_qual_era_a_melhor(self):
        refs = self.abrir()
        refs["iniciar"]("vpn", semente=1)
        melhor_texto, melhor_porque = cenarios.melhor_opcao("vpn", 0)
        errada = self.botao_de_uma_pior(refs, "vpn", 0)
        porque_da_errada = next(p for t, p in cenarios.opcoes("vpn", 0) if t == errada.cget("text"))
        errada.invoke()
        self.assertEqual(refs["feedback"].cget("text"), f"✘ Não é a melhor opção. {porque_da_errada}")
        self.assertEqual(tuple(refs["feedback"].cget("text_color")), tema.cor_par("erro"))
        self.assertEqual(tuple(errada.cget("fg_color")), tema.cor_par("erro"))
        self.assertEqual(tuple(self.botao_da_melhor(refs, "vpn", 0).cget("fg_color")), tema.cor_par("sucesso"))
        self.assertEqual(refs["dica"].winfo_manager(), "pack")
        self.assertEqual(refs["dica"].cget("text"), f"✔ A melhor era: {melhor_texto}\n{melhor_porque}")
        self.assertEqual(refs["proxima"].cget("state"), "normal")
        refs["proxima"].invoke()  # A rodada seguinte começa limpa
        self.assertEqual(refs["passo"].cget("text"), "Passo 2 de 3")
        self.assertEqual(refs["feedback"].cget("text"), "")
        self.assertEqual(refs["dica"].winfo_manager(), "")
        self.assertTrue(all(b.cget("fg_color") == "transparent" for b in refs["opcoes"]))
        self.assertEqual(refs["proxima"].cget("state"), "disabled")

    def test_tres_rodadas_e_o_resumo_com_a_nota_guardada(self):
        refs = self.abrir()
        refs["iniciar"]("nao_liga", semente=3)
        for r in range(3):
            if r == 2:
                self.assertEqual(refs["proxima"].cget("text"), "Ver o resumo ➜")  # No último passo o botão muda de nome
            self.botao_da_melhor(refs, "nao_liga", r).invoke()
            refs["proxima"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["fim"])
        self.assertEqual(refs["fim_titulo"].cget("text"), cenarios.cenario("nao_liga")["titulo"])
        self.assertEqual(refs["fim_nota"].cget("text"), "Você acertou 3 de 3")
        self.assertEqual(tuple(refs["fim_nota"].cget("text_color")), tema.cor_par("sucesso"))
        self.assertIn("Passo 1 ✔   Passo 2 ✔   Passo 3 ✔", refs["fim_detalhe"].cget("text"))
        self.assertIn("Primeira vez neste cenário", refs["fim_detalhe"].cget("text"))
        for i, passo in enumerate(cenarios.sequencia_ideal("nao_liga"), 1):
            self.assertIn(f"{i}. {passo}", refs["fim_sequencia"].cget("text"))
        self.assertIn(cenarios.cenario("nao_liga")["entrevista"], refs["fim_entrevista"].cget("text"))
        self.assertEqual(cenarios.melhor_nota("nao_liga"), 3)
        self.assertEqual(refs["notas"]["nao_liga"].cget("text"), "⭐ 3 de 3")  # A lista já está atualizada para quando voltar
        self.assertIn("1 de 12 cenários feitos • 1 com a nota máxima", refs["progresso"].cget("text"))

    def test_resumo_de_quem_errou_tudo_e_depois_melhorou(self):
        refs = self.abrir()
        refs["iniciar"]("lento", semente=2)
        self.jogar(refs, "lento", certas=False)
        self.assertEqual(refs["fim_nota"].cget("text"), "Você acertou 0 de 3")
        self.assertEqual(tuple(refs["fim_nota"].cget("text_color")), tema.cor_par("erro"))
        self.assertIn("Passo 1 ✘   Passo 2 ✘   Passo 3 ✘", refs["fim_detalhe"].cget("text"))
        self.assertEqual(refs["notas"]["lento"].cget("text"), "0 de 3")  # Zero também é "feito"
        refs["refazer"].invoke()
        self.jogar(refs, "lento", certas=True)
        self.assertIn("🏆 Nova melhor nota! (antes: 0 de 3)", refs["fim_detalhe"].cget("text"))
        self.assertEqual(refs["notas"]["lento"].cget("text"), "⭐ 3 de 3")

    def test_nota_pior_nao_apaga_a_melhor(self):
        refs = self.abrir()
        refs["iniciar"]("email", semente=4)
        self.jogar(refs, "email", certas=True)
        refs["refazer"].invoke()
        self.jogar(refs, "email", certas=False)
        self.assertEqual(refs["fim_nota"].cget("text"), "Você acertou 0 de 3")
        self.assertIn("Sua melhor nota neste cenário: 3 de 3.", refs["fim_detalhe"].cget("text"))
        self.assertEqual(cenarios.melhor_nota("email"), 3)
        self.assertEqual(refs["notas"]["email"].cget("text"), "⭐ 3 de 3")

    def test_refazer_recomeca_e_proximo_cenario_vai_para_o_seguinte(self):
        refs = self.abrir()
        refs["iniciar"]("nao_liga", semente=9)
        self.jogar(refs, "nao_liga", certas=True)
        refs["refazer"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["cenario"])
        self.assertEqual(refs["titulo"].cget("text"), cenarios.cenario("nao_liga")["titulo"])
        self.assertEqual((refs["passo"].cget("text"), refs["feedback"].cget("text"), refs["estado"]["escolhas"]), ("Passo 1 de 3", "", []))
        self.assertTrue(all(b.cget("fg_color") == "transparent" for b in refs["opcoes"]))
        self.jogar(refs, "nao_liga", certas=True)
        refs["proximo_cenario"].invoke()
        seguinte = cenarios.cenario(cenarios.proximo("nao_liga"))
        self.assertEqual(self.telas_visiveis(refs), ["cenario"])
        self.assertEqual(refs["titulo"].cget("text"), seguinte["titulo"])
        self.assertEqual(refs["situacao"].cget("text"), seguinte["situacao"])
        self.assertEqual(refs["passo"].cget("text"), "Passo 1 de 3")
        refs["voltar"].invoke()  # Voltar no meio do cenário não guarda nada dele
        self.assertEqual(self.telas_visiveis(refs), ["lista"])
        self.assertIsNone(cenarios.melhor_nota(seguinte["id"]))

    def test_lista_do_resumo_volta_para_a_lista(self):
        refs = self.abrir()
        refs["iniciar"]("pendrive", semente=1)
        self.jogar(refs, "pendrive", certas=True)
        refs["lista_do_fim"].invoke()
        self.assertEqual(self.telas_visiveis(refs), ["lista"])
        self.assertEqual(refs["notas"]["pendrive"].cget("text"), "⭐ 3 de 3")

    def test_o_ultimo_cenario_leva_de_volta_ao_primeiro(self):
        refs = self.abrir()
        ultimo, primeiro = cenarios.CENARIOS[-1], cenarios.CENARIOS[0]
        refs["iniciar"](ultimo["id"], semente=1)
        self.jogar(refs, ultimo["id"], certas=True)
        refs["proximo_cenario"].invoke()
        self.assertEqual(refs["titulo"].cget("text"), primeiro["titulo"])

    def test_banco_com_erro_nao_derruba_a_janela(self):
        with mock.patch.object(cand_db, "meta_obter", side_effect=RuntimeError("banco travado")), \
                mock.patch.object(cand_db, "meta_salvar", side_effect=RuntimeError("banco travado")):
            refs = self.abrir()
            self.assertEqual(refs["notas"]["vpn"].cget("text"), "ainda não feito")
            self.assertEqual(refs["progresso"].cget("text"), "12 cenários")
            refs["iniciar"]("vpn", semente=1)
            self.jogar(refs, "vpn", certas=True)
            self.assertEqual(self.telas_visiveis(refs), ["fim"])
            self.assertEqual(refs["fim_nota"].cget("text"), "Você acertou 3 de 3")
            self.assertIn("Não consegui guardar a nota agora.", refs["fim_detalhe"].cget("text"))


if __name__ == "__main__":
    unittest.main()
