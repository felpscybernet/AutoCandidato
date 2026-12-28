"""Inglês para TI: o conteúdo (termos, categorias, falsos cognatos, perguntas de entrevista com lacunas), a repetição espaçada (datas passadas
como parâmetro, sem esperar o relógio) e a janela escondida. Tudo local, em pasta temporária, sem internet e sem IA."""
import inspect
import json
import re
import tkinter
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.ingles_ti as ingles
import modules.ingles_ti_gui as ingles_gui
import modules.ui_tema as tema

HOJE = date(2026, 12, 19)
ACENTOS = re.compile("[áàâãéêíóôõúç]", re.IGNORECASE)
LACUNA = re.compile(r"\[[^\[\]]+\]")


def ids(cartoes):
    return [c[0] for c in cartoes]


class TestVocabulario(unittest.TestCase):
    def test_pelo_menos_80_termos_unicos_nas_5_categorias(self):
        self.assertGreaterEqual(len(ingles.TERMOS), 80)
        termos = [t[0].lower() for t in ingles.TERMOS]
        self.assertEqual(sorted({t for t in termos if termos.count(t) > 1}), [], "termo repetido")
        self.assertEqual(ingles.CATEGORIAS, ("Dia a dia no trabalho", "Suporte e atendimento", "Desenvolvimento", "Redes e nuvem", "Reuniões e e-mail"))
        self.assertEqual({t[3] for t in ingles.TERMOS}, set(ingles.CATEGORIAS))
        for categoria in ingles.CATEGORIAS:
            self.assertGreaterEqual(sum(t[3] == categoria for t in ingles.TERMOS), 15, categoria)

    def test_todo_campo_preenchido_e_em_inglês_onde_deve(self):
        for termo, significado, exemplo, categoria in ingles.TERMOS:
            with self.subTest(termo=termo):
                self.assertTrue(termo.strip() and significado.strip() and exemplo.strip() and categoria.strip())
                self.assertFalse(ACENTOS.search(termo + exemplo), "termo e exemplo são em inglês, sem acento")
                self.assertLessEqual(len(significado), 85, "o significado é curto")
                self.assertLessEqual(len(exemplo), 80, "o exemplo é uma frase simples")
                self.assertTrue(exemplo.endswith((".", "?", "!")))
                self.assertIn(termo.lower()[:4], exemplo.lower(), "o exemplo usa o termo")

    def test_falsos_cognatos_dao_o_significado_certo_e_avisam(self):
        por_termo = {t[0]: t[1] for t in ingles.TERMOS}
        certos = {"actually": "na verdade", "eventually": "por fim", "pretend": "fingir", "attend": "participar", "library": "biblioteca",
                  "realize": "perceber", "resume": "retomar", "agenda": "pauta"}
        for termo, certo in certos.items():
            self.assertTrue(por_termo[termo].startswith(certo), termo)
            self.assertIn("falso cognato", por_termo[termo])
        self.assertEqual({t for t, s in por_termo.items() if "falso cognato" in s}, set(certos))  # Só esses avisam, e todos têm o certo acima

    def test_o_par_verdadeiro_dos_enganosos_tambem_esta(self):
        por_termo = {t[0]: t[1] for t in ingles.TERMOS}
        self.assertTrue(por_termo["currently"].startswith("atualmente"))
        self.assertTrue(por_termo["intend"].startswith("pretender"))


class TestFrases(unittest.TestCase):
    def test_pelo_menos_12_perguntas_distintas_com_tudo_preenchido(self):
        self.assertGreaterEqual(len(ingles.FRASES), 12)
        self.assertEqual(len({f[0] for f in ingles.FRASES}), len(ingles.FRASES))
        for pergunta, traducao, esqueleto, dica in ingles.FRASES:
            with self.subTest(pergunta=pergunta):
                self.assertTrue(pergunta.endswith(("?", ".")))
                self.assertTrue(traducao.strip() and dica.strip())
                self.assertNotEqual(traducao, pergunta)
                self.assertFalse(ACENTOS.search(pergunta + esqueleto), "pergunta e esqueleto são em inglês, sem acento")

    def test_esqueleto_tem_lacunas_e_nada_inventado_fora_delas(self):
        for pergunta, _, esqueleto, _ in ingles.FRASES:
            with self.subTest(pergunta=pergunta):
                lacunas = LACUNA.findall(esqueleto)
                self.assertTrue(lacunas, "o esqueleto precisa de lacunas [entre colchetes] para a pessoa completar")
                self.assertEqual((esqueleto.count("["), esqueleto.count("]")), (len(lacunas), len(lacunas)))  # Nenhum colchete solto ou dentro de outro
                fora = LACUNA.sub("", esqueleto)
                self.assertIsNone(re.search(r"\d", fora), "número só dentro de lacuna: o app nunca inventa experiência")
                self.assertNotIn("year", fora)

    def test_cobre_as_perguntas_que_mais_caem(self):
        todas = " ".join(f[0] for f in ingles.FRASES).lower()
        for trecho in ("yourself", "strengths", "why do you want", "problem you solved", "availability", "salary", "hire you", "weakness"):
            self.assertIn(trecho, todas)


class TestRepeticao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def estado(self, termo):
        return json.loads(cand_db.meta_obter(ingles.CHAVE))[termo]

    def test_acertou_volta_em_1_3_7_e_14_dias_e_errou_volta_hoje(self):
        dia = HOJE
        for caixa, dias in ((1, 1), (2, 3), (3, 7), (4, 14), (4, 14)):  # Depois da última caixa continua em 14
            self.assertEqual(ingles.responder("deadline", True, dia), caixa)
            self.assertEqual(self.estado("deadline")["volta"], str(dia + timedelta(days=dias)))
            dia += timedelta(days=dias)
        self.assertEqual(ingles.responder("deadline", False, dia), 0)
        self.assertEqual(self.estado("deadline")["volta"], str(dia))  # Volta hoje
        self.assertEqual(ingles.responder("deadline", True, dia), 1)  # Errou e acertou: volta a subir desde a primeira caixa
        self.assertEqual(self.estado("deadline")["volta"], str(dia + timedelta(days=1)))
        self.assertEqual(self.estado("deadline")["primeira"], str(HOJE))  # O dia em que o cartão entrou não muda

    def test_o_cartao_so_volta_no_dia_certo_e_os_vencidos_vem_antes_dos_novos(self):
        ingles.responder("deadline", True, HOJE)
        self.assertNotIn("deadline", ids(ingles.sessao(HOJE)))
        amanha = ingles.sessao(HOJE + timedelta(days=1))
        self.assertEqual(ids(amanha)[0], "deadline")  # Vencido sai antes dos novos
        self.assertEqual(len(amanha), 1 + ingles.NOVOS_POR_DIA)

    def test_primeira_sessao_tem_5_novos_na_ordem_da_lista_e_o_limite_de_novos_vale_o_dia_todo(self):
        fila = ingles.sessao(HOJE)
        self.assertEqual(ids(fila), ids(ingles.TERMOS[:5]))
        self.assertEqual(ingles.faltam(HOJE), 5)
        for cartao in fila:
            ingles.responder(cartao[0], True, HOJE)
        self.assertEqual(ingles.sessao(HOJE), [])  # Os 5 novos de hoje já entraram: nenhum outro entra no mesmo dia
        self.assertEqual(ingles.faltam(HOJE), 0)
        self.assertEqual(len(ingles.sessao(HOJE + timedelta(days=1))), 5 + 5)  # Os 5 voltam amanhã e entram mais 5 novos

    def test_o_que_errou_vai_para_o_fim_e_errar_nao_faz_o_contador_baixar(self):
        fila = ingles.sessao(HOJE)
        ingles.responder(fila[0][0], False, HOJE)
        depois = ingles.sessao(HOJE)
        self.assertEqual(ids(depois), ids(fila[1:]) + [fila[0][0]])
        self.assertEqual(ingles.faltam(HOJE), 5)
        for cartao in depois:
            ingles.responder(cartao[0], True, HOJE)  # Acerta tudo, inclusive o que tinha errado
        self.assertEqual(ingles.sessao(HOJE), [])

    def test_no_maximo_10_cartoes_diferentes_por_dia_e_os_que_sobram_ficam_para_depois(self):
        for cartao in ingles.TERMOS[:12]:
            ingles.responder(cartao[0], True, HOJE)  # 12 cartões voltam amanhã
        amanha = HOJE + timedelta(days=1)
        fila = ingles.sessao(amanha)
        self.assertEqual(ids(fila), ids(ingles.TERMOS[:10]))  # Só 10, todos vencidos, nenhum novo
        for cartao in fila:
            ingles.responder(cartao[0], True, amanha)
        self.assertEqual(ingles.sessao(amanha), [])  # O limite do dia acabou
        depois = ingles.sessao(amanha + timedelta(days=1))
        self.assertEqual(ids(depois[:2]), ids(ingles.TERMOS[10:12]))  # Os 2 atrasados vêm primeiro
        self.assertEqual(len(depois), 2 + ingles.NOVOS_POR_DIA)

    def test_atrasado_ha_mais_tempo_vem_primeiro(self):
        antigo, recente = ingles.TERMOS[3][0], ingles.TERMOS[1][0]  # O mais antigo está depois na lista, de propósito
        ingles.responder(antigo, True, HOJE)
        ingles.responder(recente, True, HOJE + timedelta(days=1))
        fila = ingles.sessao(HOJE + timedelta(days=5))
        self.assertEqual(ids(fila)[:2], [antigo, recente])

    def test_aprendidos_por_categoria(self):
        total = {c: sum(t[3] == c for t in ingles.TERMOS) for c in ingles.CATEGORIAS}
        self.assertEqual(ingles.aprendidos_por_categoria(), {c: (0, n) for c, n in total.items()})
        for _ in range(3):
            ingles.responder("deadline", True, HOJE)  # Três acertos seguidos: aprendido
        ingles.responder("ticket", True, HOJE)
        ingles.responder("ticket", True, HOJE)  # Dois: ainda não
        esperado = {c: (0, n) for c, n in total.items()}
        esperado["Dia a dia no trabalho"] = (1, total["Dia a dia no trabalho"])
        self.assertEqual(ingles.aprendidos_por_categoria(), esperado)
        ingles.responder("deadline", False, HOJE)  # Errou: deixa de contar
        self.assertEqual(ingles.aprendidos_por_categoria()["Dia a dia no trabalho"][0], 0)

    def test_termo_desconhecido_e_recusado_sem_gravar_nada(self):
        with self.assertRaises(ValueError):
            ingles.responder("banana", True, HOJE)
        self.assertIsNone(cand_db.meta_obter(ingles.CHAVE))

    def test_banco_ilegivel_comeca_do_zero_sem_erro_e_o_proximo_acerto_conserta(self):
        for lixo in ("{não é json", "[1, 2]", "42", '{"deadline": 5}', '{"banana": {"caixa": 4}}'):
            with self.subTest(lixo=lixo):
                cand_db.meta_salvar(ingles.CHAVE, lixo)
                self.assertEqual(ingles.faltam(HOJE), 5)
                self.assertEqual(sum(a for a, _ in ingles.aprendidos_por_categoria().values()), 0)
        ingles.responder("deadline", True, HOJE)
        self.assertEqual(set(json.loads(cand_db.meta_obter(ingles.CHAVE))), {"deadline"})

    def test_datetime_vale_como_o_dia_dele_e_sem_data_vale_hoje(self):
        ingles.responder("deadline", True, datetime(2026, 12, 19, 23, 59))
        self.assertEqual(self.estado("deadline")["volta"], "2026-12-20")
        self.assertEqual(ingles.faltam(datetime(2026, 12, 20, 0, 1)), 1 + ingles.NOVOS_POR_DIA)
        ingles.responder("ticket", True)
        self.assertEqual(self.estado("ticket")["ultima"], str(date.today()))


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

    def abrir(self):
        """Abre a janela e a esconde na hora: ninguém pode ver uma janela piscar (o dono pode estar jogando em tela cheia)."""
        criar = tema.criar_dialogo

        def escondido(*args, **kwargs):
            dialogo = criar(*args, **kwargs)
            dialogo.withdraw()
            return dialogo
        with mock.patch.object(tema, "criar_dialogo", escondido):
            refs = ingles_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        return refs

    def responder(self, refs, botao):
        refs["mostrar"].invoke()
        refs[botao].invoke()

    def test_abre_escondida_com_as_duas_abas_e_a_sessao_do_dia(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🌐 Inglês para TI")
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        self.assertEqual(refs["abas"].get(), "Vocabulário")
        for nome in ("Vocabulário", "Frases de entrevista"):
            refs["abas"].tab(nome)  # Não existe aba com outro nome: daria erro
        primeiro = ingles.TERMOS[0]
        self.assertEqual(refs["faltam"].cget("text"), "faltam 5 hoje")
        self.assertEqual((refs["termo"].cget("text"), refs["categoria"].cget("text")), (primeiro[0], primeiro[3]))
        self.assertEqual((refs["significado"].cget("text"), refs["exemplo"].cget("text")), ("", ""))  # A resposta começa escondida
        self.assertEqual(refs["mostrar"].cget("state"), "normal")
        self.assertEqual(refs["acertei"].winfo_manager(), "")

    def test_mostrar_acertei_e_errei_gravam_e_andam_a_fila(self):
        refs = self.abrir()
        primeiro, segundo, terceiro = ingles.TERMOS[:3]
        refs["mostrar"].invoke()
        self.assertEqual(refs["significado"].cget("text"), primeiro[1])
        self.assertIn(primeiro[2], refs["exemplo"].cget("text"))
        self.assertEqual(refs["mostrar"].cget("state"), "disabled")
        self.assertEqual((refs["acertei"].winfo_manager(), refs["errei"].winfo_manager()), ("pack", "pack"))
        refs["acertei"].invoke()
        self.assertEqual(json.loads(cand_db.meta_obter(ingles.CHAVE))[primeiro[0]]["caixa"], 1)
        self.assertEqual(refs["faltam"].cget("text"), "faltam 4 hoje")
        self.assertEqual(refs["termo"].cget("text"), segundo[0])
        self.assertEqual((refs["significado"].cget("text"), refs["exemplo"].cget("text")), ("", ""))
        self.assertEqual(refs["acertei"].winfo_manager(), "")  # Os botões somem até o próximo Mostrar
        self.responder(refs, "errei")
        self.assertEqual(json.loads(cand_db.meta_obter(ingles.CHAVE))[segundo[0]]["caixa"], 0)
        self.assertEqual(refs["faltam"].cget("text"), "faltam 4 hoje")  # Errar não faz o contador baixar
        self.assertEqual(refs["termo"].cget("text"), terceiro[0])  # E o que errou não volta na hora

    def test_fim_da_sessao_e_o_ultimo_cartao_que_errou_volta_porque_nao_tem_outro(self):
        refs = self.abrir()
        for _ in range(4):
            self.responder(refs, "acertei")
        quinto = refs["termo"].cget("text")
        self.assertEqual(refs["faltam"].cget("text"), "falta 1 hoje")
        self.responder(refs, "errei")
        self.assertEqual((refs["termo"].cget("text"), refs["faltam"].cget("text")), (quinto, "falta 1 hoje"))
        self.responder(refs, "acertei")
        self.assertEqual(refs["faltam"].cget("text"), "faltam 0 hoje")
        self.assertIn("Por hoje é só", refs["termo"].cget("text"))
        self.assertIn("Volte amanhã", refs["significado"].cget("text"))
        self.assertEqual((refs["categoria"].cget("text"), refs["mostrar"].cget("state")), ("", "disabled"))
        self.assertIsNone(refs["estado"]["cartao"])
        refs["mostrar"].invoke()  # Desligado: não faz nada
        self.assertEqual(refs["exemplo"].cget("text"), "")

    def test_aprendidos_por_categoria_aparecem_na_aba(self):
        for _ in range(3):
            ingles.responder("deadline", True)
        refs = self.abrir()
        total = {c: sum(t[3] == c for t in ingles.TERMOS) for c in ingles.CATEGORIAS}
        esperado = [f"{c}: {1 if c == ingles.CATEGORIAS[0] else 0} de {total[c]}" for c in ingles.CATEGORIAS]
        self.assertEqual(refs["aprendidos"].cget("text").split("\n"), esperado)

    def test_frases_lista_as_perguntas_e_mostra_traducao_esqueleto_e_dica(self):
        refs = self.abrir()
        lista = refs["lista"]
        self.assertEqual(lista.size(), len(ingles.FRASES))
        self.assertEqual(lista.get(2), ingles.FRASES[2][0])
        self.assertEqual(refs["pergunta"].cget("text"), ingles.FRASES[0][0])  # A primeira já vem escolhida
        refs["escolher"](3)
        pergunta, traducao, esqueleto, dica = ingles.FRASES[3]
        self.assertEqual(lista.curselection(), (3,))
        self.assertEqual((refs["pergunta"].cget("text"), refs["traducao"].cget("text")), (pergunta, traducao))
        self.assertEqual(refs["esqueleto"].get("1.0", "end").strip(), esqueleto)
        self.assertIn(dica, refs["dica"].cget("text"))

    def test_clicar_na_lista_tambem_escolhe_a_pergunta(self):
        refs = self.abrir()
        lista = refs["lista"]
        lista.winfo_id()  # Cria a janela do widget (a janela do diálogo continua escondida): o Tk descarta o evento de uma lista que nunca existiu na tela
        lista.selection_clear(0, "end")
        lista.selection_set(5)
        lista.event_generate("<<ListboxSelect>>")  # É o que o clique faz
        self.assertEqual(refs["pergunta"].cget("text"), ingles.FRASES[5][0])
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_copiar_leva_o_esqueleto_sem_tocar_na_area_de_transferencia_de_verdade(self):
        refs = self.abrir()
        refs["escolher"](1)
        with mock.patch.object(tkinter.Misc, "clipboard_clear") as limpar, mock.patch.object(tkinter.Misc, "clipboard_append") as anexar:
            refs["botao_copiar"].invoke()
        limpar.assert_called_once_with()
        anexar.assert_called_once_with(ingles.FRASES[1][2])
        self.assertIn("Copiado", refs["aviso_copia"].cget("text"))
        refs["escolher"](2)
        self.assertEqual(refs["aviso_copia"].cget("text"), "")  # O aviso é da pergunta anterior

    def test_o_que_voce_digita_fica_ate_fechar_nao_vai_para_o_banco_e_e_o_que_copia(self):
        refs = self.abrir()
        caixa = refs["esqueleto"]
        caixa.delete("1.0", "end")
        caixa.insert("1.0", "My answer is mine.")
        refs["escolher"](2)
        self.assertEqual(caixa.get("1.0", "end").strip(), ingles.FRASES[2][2])
        refs["escolher"](0)
        self.assertEqual(caixa.get("1.0", "end").strip(), "My answer is mine.")
        with mock.patch.object(tkinter.Misc, "clipboard_clear"), mock.patch.object(tkinter.Misc, "clipboard_append") as anexar:
            refs["copiar"]()
        anexar.assert_called_once_with("My answer is mine.")
        with cand_db._conexao() as con:
            guardado = " ".join(linha["valor"] for linha in con.execute("SELECT valor FROM meta"))
        self.assertNotIn("My answer", guardado)
        caixa.delete("1.0", "end")
        with mock.patch.object(tkinter.Misc, "clipboard_append") as anexar:
            refs["copiar"]()  # Caixa vazia: não copia nada
        anexar.assert_not_called()

    def test_o_conteudo_de_cada_aba_cabe_na_altura_da_janela(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada aba pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        for nome in ("Vocabulário", "Frases de entrevista"):
            self.assertLessEqual(refs["abas"].tab(nome).winfo_reqheight() / escala, 560, nome)  # A janela tem 680 e o título das abas e o Fechar ocupam uns 90

    def test_so_pede_a_janela_principal_e_esc_fecha(self):
        inspect.signature(ingles_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(ingles_gui.abrir).bind(None, None)
        refs = self.abrir()
        self.assertTrue(refs["dialogo"].bind("<Escape>"))


if __name__ == "__main__":
    unittest.main()
