"""Lote 5.0.51: aba "Novas funções" no menu, lupa de pesquisa no topo e o "• novo" do menu. Nada real: pasta temporária e janela escondida."""
import inspect
import os
import subprocess
import sys
import tempfile
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import main_app
import modules.candidaturas as cand_db
import modules.central_gui as central_gui
import modules.config_manager as config_mgr
import modules.novas_funcoes_gui as nf
import modules.painel_da_busca as painel_da_busca

PASTA_DO_CODIGO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def todas_as_funcoes(root=None):
    return [f for _, _, lista in nf.catalogo(root, main_app.PAGINAS, central_gui.comandos_das_ferramentas()) for f in lista]


class TestCatalogo(unittest.TestCase):
    def test_todo_alvo_existe_e_aceita_so_a_janela(self):
        funcoes = todas_as_funcoes()
        self.assertGreater(len(funcoes), 50)
        paginas = {chave for chave, _, _ in main_app.PAGINAS}
        for titulo, _, alvo, _ in funcoes:
            if callable(alvo):
                continue
            tipo, _, nome = alvo.partition(":")
            if tipo == "config":
                self.assertTrue(nome in config_mgr.ABAS_CONFIG or nome == "Backups", titulo)
            elif tipo == "pagina":
                self.assertIn(nome, paginas, titulo)
            else:
                funcao = getattr(nf.MODULOS[tipo], nome, None)
                self.assertTrue(callable(funcao), f"{titulo}: {alvo}")
                inspect.signature(funcao).bind(None)  # Só pede a janela principal (o resto tem valor padrão)

    def test_titulos_unicos_e_sempre_com_explicacao(self):
        funcoes = todas_as_funcoes()
        titulos = [f[0] for f in funcoes]
        self.assertEqual(len(titulos), len(set(titulos)))
        self.assertEqual(len({nf._chave(t) for t in titulos}), len(titulos))  # Nem com outro emoji
        for titulo, descricao, _, _ in funcoes:
            self.assertGreater(len(descricao), 25, titulo)

    def test_o_que_o_app_ja_tinha_entra_sozinho_sem_repetir(self):
        titulos = {f[0] for f in todas_as_funcoes()}
        for esperado in ("🛠 Reparar o app", "🎉 Fui contratado", "🧰 Auditor do ambiente", "🏠 Início", "💬 WhatsApp", "⚙ Configurações: Vagas",
                         "⚙ Configurações: Backups", "🤖 Robô de respostas"):
            self.assertIn(esperado, titulos)
        self.assertEqual(sum("robo de respostas" in nf._chave(t) for t in titulos), 1)
        self.assertNotIn("✨ Novas funções", titulos)  # A própria aba não se lista

    def test_novo_so_nas_funcoes_novas(self):
        novas = {f[0] for f in todas_as_funcoes() if "Novo" in f[1]}
        self.assertGreaterEqual(len(novas), 10)
        for titulo, descricao, _, palavras in todas_as_funcoes():
            palavras_do_indice = nf._chave(" ".join((titulo, descricao, palavras))).split()
            self.assertEqual(any(p.startswith("novo") for p in palavras_do_indice), titulo in novas, titulo)

    def test_configuracoes_da_ferramenta_nova_ficam_na_aba_certa(self):
        por_titulo = {f[0]: f[2] for f in todas_as_funcoes()}
        self.assertEqual(por_titulo["⚙ Salário mínimo e horário de trabalho"], "config:Vagas")
        self.assertIn("motor_em_processo_proprio", [c for sec in config_mgr.SECOES_CONFIG if sec[0] == "Geral" for c, *_ in sec[1]])
        self.assertIn("Geral", config_mgr.ABAS_CONFIG[por_titulo["⚙ Motor em processo separado"].partition(":")[2]])


class TestBusca(unittest.TestCase):
    def indice(self, titulo):
        funcao = next(f for f in todas_as_funcoes() if f[0] == titulo)
        return nf._chave(" ".join((funcao[0], funcao[1], funcao[3])))

    def test_inicial_nome_e_sem_acento(self):
        treino = self.indice("🧠 Treino técnico de TI")
        for digitado in ("trei", "Treino", "treino tec", "TÉCNICO", "estudar", ""):
            self.assertTrue(nf.casa(digitado, treino), digitado)
        for digitado in ("reino", "salario", "treinox"):
            self.assertFalse(nf.casa(digitado, treino), digitado)
        self.assertTrue(nf.casa("salario", self.indice("💰 Salários e benefícios")))

    def test_ordem_das_palavras_nao_importa(self):
        rede = self.indice("🤝 Minha rede e indicações")
        self.assertTrue(nf.casa("minha rede", rede))
        self.assertTrue(nf.casa("rede minha", rede))
        self.assertFalse(nf.casa("rede de apoio", rede))

    def test_digitar_novo_acha_so_as_novas(self):
        achadas = {f[0] for f in todas_as_funcoes() if nf.casa("novo", nf._chave(" ".join((f[0], f[1], f[3]))))}
        self.assertEqual(achadas, {f[0] for f in todas_as_funcoes() if "Novo" in f[1]})
        self.assertIn("🎓 Trilha de carreira em TI", achadas)
        self.assertNotIn("📓 Diário da busca", achadas)

    def test_busca_acha_funcao_antiga_pelo_nome(self):
        for digitado, titulo in (("diario", "📓 Diário da busca"), ("reparar", "🛠 Reparar o app"), ("wifi", "📱 Página do celular (Wi-Fi de casa)"),
                                 ("gemini", "⚙ Configurações: IA"), ("hist", "🕑 Histórico")):
            achadas = [f[0] for f in todas_as_funcoes() if nf.casa(digitado, nf._chave(" ".join((f[0], f[1], f[3]))))]
            self.assertTrue(any(titulo in a for a in achadas), f"{digitado}: {achadas}")


class TestPagina(unittest.TestCase):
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
        self.mostrar, self.config = mock.Mock(), mock.Mock()
        self.pagina = ctk.CTkFrame(self.root)
        self.addCleanup(self.pagina.destroy)
        self.refs = nf.criar_pagina(self.pagina, self.root, self.mostrar, self.config, main_app.PAGINAS)

    def visiveis(self):
        return {l["titulo"] for l in self.refs["linhas"] if l["item"].winfo_manager()}

    def test_a_lista_so_e_montada_quando_precisa(self):
        self.assertIsNone(self.refs.get("rolagem"))
        nf.filtrar("radar")  # Antes de montar, só guarda o que foi digitado
        self.assertIsNone(self.refs.get("rolagem"))
        nf.preparar()
        self.assertIn("🧭 Radar de tecnologias", self.visiveis())
        self.assertNotIn("💰 Salários e benefícios", self.visiveis())
        nf.preparar()  # Uma segunda vez não monta de novo
        self.assertEqual(len(self.refs["botoes"]), len(todas_as_funcoes()))

    def test_um_botao_por_funcao_com_o_texto_certo(self):
        nf.preparar()
        self.assertEqual(self.refs["botoes"]["⚙ Configurações: Vagas"].cget("text"), "Configurar")
        self.assertEqual(self.refs["botoes"]["🏠 Início"].cget("text"), "Ir para a página")
        self.assertEqual(self.refs["botoes"]["🧭 Radar de tecnologias"].cget("text"), "Abrir")
        self.assertEqual(self.refs["resumo"].cget("text"), f"{len(todas_as_funcoes())} funções.")

    def test_cada_botao_chama_o_que_promete(self):
        nf.preparar()
        with mock.patch.object(painel_da_busca, "abrir_radar") as radar, mock.patch.object(central_gui.laboratorio_gui, "abrir_reparo") as reparo:
            self.refs["botoes"]["🧭 Radar de tecnologias"].invoke()
            radar.assert_called_once_with(self.root)
            self.refs["botoes"]["🛠 Reparar o app"].invoke()  # Vem da lista de Ferramentas, sem estar escrito à mão
            reparo.assert_called_once_with(self.root)
        self.refs["botoes"]["⚙ Salário mínimo e horário de trabalho"].invoke()
        self.config.assert_called_once_with("Vagas")
        self.refs["botoes"]["🎤 Treinar entrevista"].invoke()
        self.mostrar.assert_called_once_with("candidaturas")

    def test_robo_e_imagem_usam_o_que_a_ferramenta_ja_usava(self):
        with mock.patch.object(nf.robo_gui, "abrir_historico") as robo, mock.patch.object(painel_da_busca, "gerar_imagem") as imagem:
            nf.abrir_alvo("novas_funcoes_gui:_robo", self.root, self.mostrar, self.config)
            self.assertEqual(robo.call_args[0], (self.root, nf.candidaturas_gui.abrir_respostas))
            nf.abrir_alvo("novas_funcoes_gui:_imagem_do_resultado", self.root, self.mostrar, self.config)
            imagem.assert_called_once_with(self.root, 7)

    def test_lupa_deixa_so_o_que_combina_e_esconde_grupos_vazios(self):
        nf.preparar()
        nf.filtrar("trei")
        self.assertEqual({t for t in self.visiveis() if "Trein" in t}, {"🧠 Treino técnico de TI", "🎤 Treinar entrevista",
                                                                                 "👥 Treino de Active Directory e Microsoft 365"})
        self.assertNotIn("📓 Diário da busca", self.visiveis())
        grupos = {l["bloco"]: l["bloco"].winfo_manager() for l in self.refs["linhas"]}
        self.assertIn("grid", grupos.values())
        self.assertIn("", grupos.values())  # Os grupos sem nada que combine saem da tela
        self.assertIn("combinam com “trei”", self.refs["resumo"].cget("text"))
        nf.filtrar("zzzz")
        self.assertEqual(self.visiveis(), set())
        self.assertTrue(self.refs["resumo"].cget("text").startswith("Nenhuma função combina com “zzzz”"))
        nf.filtrar("")
        self.assertEqual(len(self.visiveis()), len(todas_as_funcoes()))

    def test_enter_abre_a_primeira_e_sem_texto_nao_abre_nada(self):
        nf.preparar()
        with mock.patch.object(nf, "abrir_alvo") as abrir:
            nf.abrir_primeira()  # Nada digitado: não abre a primeira da lista por engano
            abrir.assert_not_called()
            nf.filtrar("radar")
            nf.abrir_primeira()
            self.assertEqual(abrir.call_args[0][0], "painel_da_busca:abrir_radar")  # O plano de estudos cita o radar, mas vem antes na lista
            nf.filtrar("linkedin")
            nf.abrir_primeira()  # 'Post do dia' só tem linkedin nas palavras; o revisor tem no nome
            self.assertEqual(abrir.call_args[0][0], "revisor_perfil_gui:abrir")
            nf.filtrar("novo")
            nf.abrir_primeira()  # Ninguém tem 'novo' no nome: vale a primeira da lista
            self.assertEqual(abrir.call_args[0][0], "plano_de_estudos_gui:abrir")
            nf.filtrar("zzzz")
            abrir.reset_mock()
            nf.abrir_primeira()
            abrir.assert_not_called()


class TestSelo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_novo_ate_abrir_a_aba_e_de_novo_na_versao_seguinte(self):
        self.assertEqual(nf.selo("novas", "5.0.51"), nf.SELO)
        self.assertEqual(nf.selo("inicio", "5.0.51"), "")
        nf.marcar_como_vista("5.0.51")
        self.assertEqual(nf.selo("novas", "5.0.51"), "")
        self.assertEqual(nf.selo("novas", "5.0.52"), nf.SELO)

    def test_erro_no_banco_nunca_atrapalha_a_abertura(self):
        with mock.patch.object(cand_db, "meta_obter", side_effect=RuntimeError("banco travado")), \
                mock.patch.object(cand_db, "meta_salvar", side_effect=RuntimeError("banco travado")):
            self.assertEqual(nf.selo("novas", "5.0.51"), "")
            nf.marcar_como_vista("5.0.51")


SCRIPT_DA_JANELA = r'''
import os, sys
codigo = sys.argv[1]
sys.path[:0] = [codigo, os.path.join(codigo, "tests")]
import customtkinter as ctk
from apoio import AmbienteDeTeste
import main_app
import modules.candidaturas as cand_db
import modules.novas_funcoes_gui as nf

ambiente = AmbienteDeTeste()
root = ctk.CTk()
root.withdraw()
try:
    main_app.construir_interface(root)
    botao = main_app._botoes_menu["novas"]
    assert "Novas funções" in botao.cget("text") and "novo" in botao.cget("text"), botao.cget("text")
    assert [c for c, _, _ in main_app.PAGINAS][:2] == ["inicio", "novas"]
    main_app._ui["busca"].insert(0, "trei")
    main_app.procurar_funcao()  # A lupa, vindo de outra página: abre a aba sozinha
    assert main_app._ui["pagina_atual"] == "novas", main_app._ui.get("pagina_atual")
    visiveis = {l["titulo"] for l in nf._refs["linhas"] if l["item"].winfo_manager()}
    assert {"🧠 Treino técnico de TI", "🎤 Treinar entrevista"} <= visiveis, visiveis
    assert "💰 Salários e benefícios" not in visiveis
    assert "novo" not in botao.cget("text"), botao.cget("text")
    assert cand_db.meta_obter(nf.CHAVE_DA_VISTA) == main_app.APP_VERSAO
    main_app.abrir_configuracao("Vagas")
    assert main_app._ui["pagina_atual"] == "config" and main_app._ui["abas_config"].get() == "Vagas"
    main_app.limpar_busca()
    assert main_app._ui["busca"].get() == ""
    for chave, _, _ in main_app.PAGINAS:
        main_app.mostrar_pagina(chave)
    print("TUDO_CERTO")
finally:
    root.destroy()
    ambiente.encerrar()
'''


class TestJanelaPrincipal(unittest.TestCase):
    def test_menu_lupa_aba_e_configuracoes_na_janela_de_verdade(self):
        """Monta a janela principal inteira (escondida, em outro processo, com banco temporário), como o teste de fumaça faz com os dados reais."""
        with tempfile.TemporaryDirectory() as pasta:
            script = os.path.join(pasta, "janela.py")
            with open(script, "w", encoding="utf-8") as f:
                f.write(SCRIPT_DA_JANELA)
            feito = subprocess.run([sys.executable, "-X", "utf8", "-W", "ignore", script, PASTA_DO_CODIGO], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=180, cwd=pasta)
        self.assertIn("TUDO_CERTO", feito.stdout, feito.stdout[-1500:] + feito.stderr[-2500:])


if __name__ == "__main__":
    unittest.main()
