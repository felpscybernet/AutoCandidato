"""Início, logs, relatório de diagnóstico, empresas, abas de configuração e o fechamento com envios na fila."""
import os
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.central_gui as central
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.empresas_gui as empresas_gui
import modules.logs_gui as logs_gui
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

LOG = """[30/10 10:00:00] WhatsApp: monitorando a conversa 'Rainha'.
[30/10 10:00:01] Enviando para rh@empresa.com.br (remetente: eu@gmail.com) | Assunto: 'Vaga'
[30/10 10:00:02] Erro ao enviar para rh@empresa.com.br: conexão caiu
[30/10 10:00:03] ⚠ WhatsApp: aviso sobre a sua conta
[30/10 10:00:04] Gemini: o modelo está sobrecarregado
[30/10 10:00:05] WhatsApp: enviando o currículo para (61) 90000-4333...
"""


class TestLog(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.caminho = os.path.join(self.ambiente.pasta.name, "autocandidato.log")
        with open(self.caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write(LOG)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_filtros_e_busca(self):
        self.assertEqual(len(diagnostico.ler_log(self.caminho)), 6)
        self.assertEqual(len(diagnostico.ler_log(self.caminho, filtro="Erros")), 1)
        self.assertEqual(len(diagnostico.ler_log(self.caminho, filtro="WhatsApp")), 3)
        self.assertEqual(len(diagnostico.ler_log(self.caminho, filtro="IA")), 1)
        self.assertEqual(len(diagnostico.ler_log(self.caminho, busca="CONEXAO")), 1)  # Sem diferença de maiúscula ou acento

    def test_so_as_ultimas_linhas(self):
        self.assertEqual(len(diagnostico.ler_log(self.caminho, limite=2)), 2)
        self.assertIn("(61) 90000-4333", diagnostico.ler_log(self.caminho, limite=1)[0])

    def test_arquivo_que_nao_existe(self):
        self.assertEqual(diagnostico.ler_log(self.caminho + ".nada"), [])

    def test_nivel_de_cada_linha(self):
        linhas = diagnostico.ler_log(self.caminho)
        self.assertEqual(diagnostico.nivel_da_linha(linhas[2]), diagnostico.ERRO)
        self.assertEqual(diagnostico.nivel_da_linha(linhas[3]), diagnostico.AVISO)
        self.assertEqual(diagnostico.nivel_da_linha(linhas[0]), diagnostico.OK)

    def test_relatorio_nao_leva_dados_pessoais_nem_chaves(self):
        with open(self.caminho, "a", encoding="utf-8") as arquivo:
            arquivo.write("[30/10 10:00:06] Erro com a chave AIzaSyA1234567890abcdefghijklmnop e token: abc123 no 61 90000-4333\n")
        with mock.patch.object(diagnostico, "verificar_sistema", return_value=[(diagnostico.OK, "Chrome", "instalado")]):
            texto = diagnostico.relatorio_para_copiar(self.caminho, "v3.0.0")
        self.assertIn("AutoCandidato v3.0.0", texto)
        self.assertIn("OK: Chrome: instalado", texto)
        for segredo in ("AIzaSy", "abc123", "rh@empresa.com.br", "90000-4333"):
            self.assertNotIn(segredo, texto)
        self.assertIn("[e-mail]", texto)
        self.assertIn("[telefone]", texto)


class TestInicio(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def _estado(self, nome):
        return next(e for e in central.estado_dos_servicos() if e[0] == nome)

    def test_whatsapp_parado_em_pausa_e_monitorando(self):
        self.assertEqual(self._estado("WhatsApp")[1], diagnostico.ERRO)
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=True):
            self.assertEqual(self._estado("WhatsApp")[1], diagnostico.OK)
            seguranca.pausar("Conta restrita", seguranca.TIPO_AVISO)
            self.assertEqual(self._estado("WhatsApp")[1], diagnostico.AVISO)

    def test_ia_sem_chave(self):
        self.assertEqual(self._estado("Inteligência artificial")[1], diagnostico.ERRO)

    def test_resumo_de_hoje_nao_conta_ontem(self):
        cand_db.registrar_candidatura("ontem@x.com", data=(datetime.now() - timedelta(days=1, hours=2)).strftime("%Y-%m-%d %H:%M:%S"))
        cand_db.registrar_candidatura("hoje@x.com")
        cand_db.registrar_vaga_recebida(cargo="Vaga", decisao="Enviada")
        resumo = central.resumo_de_hoje()
        self.assertEqual((resumo["enviadas"], resumo["recebidas"]), (1, 1))

    def test_texto_das_entrevistas(self):
        self.assertEqual(central.texto_das_entrevistas([]), "Nenhuma entrevista marcada.")
        texto = central.texto_das_entrevistas([{"data_hora": "2026-11-02 14:00", "empresa": "Tech", "vaga": "Dev", "status": cand_db.ENTREVISTA_A_CONFIRMAR}])
        self.assertIn("Tech (a confirmar)", texto)


class TestPaginas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pagina = ctk.CTkFrame(self.root)
        self.caminho = os.path.join(self.ambiente.pasta.name, "autocandidato.log")
        with open(self.caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write(LOG)

    def tearDown(self):
        self.pagina.destroy()
        self.ambiente.encerrar()

    def test_inicio_mostra_os_servicos_os_numeros_e_as_atividades(self):
        cand_db.registrar_candidatura("hoje@x.com")
        central.criar_pagina(self.pagina, self.root, self.caminho, lambda: None, lambda: None, lambda: None)
        self.assertEqual(central._refs["cartoes"]["WhatsApp"][0].cget("text"), "● Parado")
        self.assertEqual(central._refs["numeros"]["enviadas"].cget("text"), "1")
        self.assertIn("enviando o currículo", central._refs["atividades"].get("1.0", "end"))

    def test_logs_filtra_e_copia_sem_dados_pessoais(self):
        logs_gui.criar_pagina(self.pagina, self.root, self.caminho, lambda: None)
        logs_gui._refs["filtro"].set("Erros")
        logs_gui.atualizar()
        self.assertIn("conexão caiu", logs_gui._refs["caixa"].get("1.0", "end"))
        self.assertNotIn("monitorando", logs_gui._refs["caixa"].get("1.0", "end"))
        with mock.patch.object(logs_gui.tema, "mostrar_toast"):
            logs_gui.copiar_tela()
        copiado = self.root.clipboard_get()
        self.assertIn("conexão caiu", copiado)
        self.assertNotIn("rh@empresa.com.br", copiado)

    def test_empresas_mostra_o_historico_da_selecionada(self):
        cand_db.registrar_candidatura("rh@boa.com", empresa="Loja Boa", vaga="Vendedor")
        cand_db.registrar_candidatura("x@outra.com", empresa="Outra", vaga="Caixa")
        empresas_gui.criar_pagina(self.pagina)
        tree = empresas_gui._refs["tree"]
        self.assertEqual(len(tree.get_children()), 2)
        empresas_gui._refs["busca"].set("boa")
        empresas_gui.atualizar()
        item, = tree.get_children()
        tree.selection_set(item)
        empresas_gui.mostrar_historico()
        linha, = empresas_gui._refs["historico"].get_children()
        self.assertIn("Vendedor", empresas_gui._refs["historico"].item(linha, "values"))


class TestAbasDeConfiguracao(unittest.TestCase):
    def test_toda_secao_esta_em_uma_aba(self):
        com_aba = [s for secoes in config_mgr.ABAS_CONFIG.values() for s in secoes]
        self.assertEqual(sorted(com_aba), sorted(s for s, _ in config_mgr.SECOES_CONFIG))


class TestFecharOApp(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        pasta = os.getcwd()
        import main_app  # O main_app muda a pasta atual para a do app
        os.chdir(pasta)
        self.app = main_app
        self.root = mock.MagicMock()

    def tearDown(self):
        self.ambiente.encerrar()

    def _fechar(self, pendentes, resposta=None):
        with mock.patch.object(self.app.whatsapp_auto, "envios_na_fila", return_value=pendentes), \
                mock.patch.object(self.app.messagebox, "askyesnocancel", return_value=resposta) as pergunta:
            self.app.ao_fechar(self.root)
        return pergunta

    def test_sem_fila_fecha_direto(self):
        self._fechar(0).assert_not_called()
        self.root.destroy.assert_called_once()

    def test_cancelar_continua_com_o_app_aberto(self):
        self._fechar(2, None)
        self.root.destroy.assert_not_called()
        self.root.withdraw.assert_not_called()

    def test_fechar_agora(self):
        self._fechar(2, False)
        self.root.destroy.assert_called_once()

    def test_concluir_a_fila_esconde_a_janela_e_fecha_quando_acabar(self):
        self._fechar(1, True)
        self.root.withdraw.assert_called_once()
        self.root.destroy.assert_not_called()
        self.root.after.assert_called_once()
        with mock.patch.object(self.app.whatsapp_auto, "envios_na_fila", return_value=0):
            self.app._fechar_quando_a_fila_acabar(self.root, 10 ** 9)
        self.root.destroy.assert_called_once()

    def test_nao_espera_para_sempre(self):
        with mock.patch.object(self.app.whatsapp_auto, "envios_na_fila", return_value=3):
            self.app._fechar_quando_a_fila_acabar(self.root, 0)
        self.root.destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
