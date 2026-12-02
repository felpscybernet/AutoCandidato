"""Várias vagas coladas de uma vez: a lista mostra o que vai acontecer com cada uma, nada sai antes do clique, e o envio usa a leitura da lista."""
import tkinter
import unittest
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
from test_vagas_whatsapp import COPIADAS, TRES_VAGAS

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.email_manager as email_mgr
import modules.ia_processing as ia_proc
import modules.lote_gui as lote_gui
import modules.vagas_whatsapp as vagas

# Como sai do WhatsApp Web ao copiar várias mensagens: a mãe encaminhou vagas e comentou no meio
ENCAMINHADAS = COPIADAS + """
[13:09, 03/11/2026] Rainha: Olha aí
[13:09, 03/11/2026] Rainha: HE 03.11.26
Atendente

Empresa: BR22
Local de Trabalho: Asa Norte – Brasília / DF

Interessados enviar currículo para contato377@gmail.com
[13:10, 03/11/2026] Rainha: HE 03.11.26
Atendente

Empresa: BR22
Local de Trabalho: Asa Norte – Brasília / DF

Interessados enviar currículo para contato377@gmail.com
[13:11, 03/11/2026] Rainha: HE 03.11.26
Auxiliar Administrativo
Empresa: New Extintores
Inscrições pelo site: https://newextintores.gupy.io/jobs/123"""


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        # Modo de confirmação, nota mínima alta e limite baixo: na lista das coladas, quem escolhe é você
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_CONFIRMAR, nota_minima_envio_automatico=90, limite_envios_automaticos_dia=1,
                                          intervalo_entre_envios_seg=0, ler_paginas_de_vagas=False)
        self.smtp = SmtpFalso()
        for trocar in (mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp),
                       mock.patch.object(curriculo_ia, "obter_texto_curriculo", return_value="Atendimento ao cliente, Excel e rotinas administrativas."),
                       mock.patch.object(curriculo_ia, "calcular_compatibilidade", return_value={"nota": 55})):
            trocar.start()
            self.addCleanup(trocar.stop)


class TestTrechos(Base):
    def test_separa_cada_vaga_e_tira_conversa_e_repetida(self):
        trechos = vagas.trechos_colados(ENCAMINHADAS)
        self.assertEqual(len(trechos), 4)  # Suporte, Auxiliar de Escritório, BR22 (uma vez só) e New Extintores
        self.assertFalse(any(t == "Olha aí" for t in trechos))
        self.assertTrue(all(not t.startswith("[") for t in trechos))  # Sem o prefixo de hora e nome


class TestListaENvio(Base):
    def test_a_lista_nao_envia_nada(self):
        resultados = vagas.analisar_coladas(ENCAMINHADAS)
        self.assertEqual(self.smtp.enviados, [])
        self.assertEqual(cand_db.listar_vagas_recebidas(), [])
        prontas = [r["email"] for r in resultados if r["decisao"] == vagas.SIMULACAO]
        self.assertEqual(prontas, ["vagas.suporte@empresa-ti.com.br", "rh@aquecedores-gas.com.br", "contato377@gmail.com"])
        self.assertIn(vagas.INSCRICAO_LINK, [r["decisao"] for r in resultados])
        self.assertTrue(all(r["compatibilidade"] == 55 for r in resultados if r["decisao"] == vagas.SIMULACAO))  # A nota ajuda a escolher

    def test_uma_mensagem_com_varias_vagas(self):
        decisoes = [r["decisao"] for r in vagas.analisar_coladas(TRES_VAGAS)]
        self.assertEqual(decisoes[0], vagas.SIMULACAO)
        self.assertEqual(len(decisoes), 3)

    def test_vaga_ja_enviada_aparece_e_nao_vai_de_novo(self):
        cand_db.registrar_candidatura("contato377@gmail.com", assunto="Atendente", empresa="BR22", vaga="Atendente")
        br22 = next(r for r in vagas.analisar_coladas(ENCAMINHADAS) if r.get("email") == "contato377@gmail.com")
        self.assertEqual(br22["decisao"], vagas.DUPLICADA)

    def test_a_mesma_vaga_com_outra_quebra_de_linha_conta_uma_vez(self):
        texto = ENCAMINHADAS + "\n[13:12, 03/11/2026] Rainha: HE 03.11.26\nAtendente\nEmpresa: BR22\nInteressados enviar currículo para contato377@gmail.com"
        br22 = [r for r in vagas.analisar_coladas(texto) if r.get("email") == "contato377@gmail.com"]
        self.assertEqual([r["decisao"] for r in br22], [vagas.SIMULACAO, vagas.DUPLICADA])

    def test_envia_so_as_marcadas_sem_ler_de_novo_e_sem_as_travas_do_automatico(self):
        resultados = vagas.analisar_coladas(ENCAMINHADAS)
        escolhidas = [r for r in resultados if r["decisao"] == vagas.SIMULACAO][:2]
        with mock.patch.object(vagas, "analisar_mensagem") as ler, mock.patch.object(curriculo_ia, "calcular_compatibilidade") as nota:
            feitos = vagas.enviar_coladas(escolhidas)
        ler.assert_not_called()
        nota.assert_not_called()
        self.assertEqual([f["decisao"] for f in feitos], [vagas.ENVIADA, vagas.ENVIADA])
        self.assertEqual([e["to"] for e in self.smtp.enviados], ["vagas.suporte@empresa-ti.com.br", "rh@aquecedores-gas.com.br"])
        self.assertEqual({v["origem"] for v in cand_db.listar_vagas_recebidas()}, {vagas.ORIGEM_COLADAS})
        self.assertEqual(len(cand_db.listar()), 2)

    def test_tarefa_de_link_vai_para_a_tabela_sem_aviso_no_celular(self):
        tarefa = [r for r in vagas.analisar_coladas(ENCAMINHADAS) if r["decisao"] == vagas.INSCRICAO_LINK]
        with mock.patch.object(vagas.notificacoes, "notificar") as avisar:
            feito, = vagas.enviar_coladas(tarefa)
        self.assertEqual(feito["decisao"], vagas.INSCRICAO_LINK)
        avisar.assert_not_called()
        self.assertEqual(self.smtp.enviados, [])


class TestJanela(Base):
    def setUp(self):
        super().setUp()
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        for trocar in (mock.patch.object(lote_gui, "executar_em_thread", side_effect=lambda f: f()), mock.patch.object(lote_gui, "na_ui", side_effect=lambda f, *a: f(*a))):
            trocar.start()
            self.addCleanup(trocar.stop)

    def _abrir(self):
        return lote_gui.abrir(self.root, ENCAMINHADAS)

    def _colunas(self, janela):
        return [janela["tabela"].item(i, "values") for i in janela["tabela"].get_children()]

    def test_lista_marca_as_prontas_e_nada_sai_antes_do_clique(self):
        janela = self._abrir()
        linhas = self._colunas(janela)
        self.assertEqual(len(linhas), 4)
        self.assertEqual(sum(1 for l in linhas if l[0] == lote_gui.MARCADA), 4)  # 3 e-mails e a tarefa do link
        self.assertIn("4 vaga(s) no texto: 3 pronta(s)", janela["status"].cget("text"))
        self.assertEqual(self.smtp.enviados, [])

    def test_desmarcar_e_enviar_so_as_marcadas(self):
        janela = self._abrir()
        janela["tabela"].selection_set("0")
        janela["alternar"]()
        self.assertEqual(self._colunas(janela)[0][0], lote_gui.DESMARCADA)
        janela["enviar"]()
        self.assertEqual([e["to"] for e in self.smtp.enviados], ["rh@aquecedores-gas.com.br", "contato377@gmail.com"])
        self.assertIn("Pronto:", janela["status"].cget("text"))
        self.assertEqual(janela["botao_enviar"].cget("state"), "disabled")  # Clicar de novo não manda outra vez

    def test_os_botoes_aparecem_com_a_janela_baixa(self):  # Em 03/11/2026, a lista ficou mais alta que a tela e escondeu o Enviar
        janela = self._abrir()
        janela["dialogo"].geometry("1000x380")
        janela["dialogo"].update()
        self.assertTrue(janela["botao_enviar"].winfo_ismapped())
        self.assertTrue(janela["tabela"].winfo_ismapped())

    def test_a_janela_cabe_na_tela_do_notebook(self):
        self.assertEqual(lote_gui.tema.tamanho_que_cabe(1080, 600, 1366, 768, 1.25), (1060, 542))  # Windows em 125%
        self.assertEqual(lote_gui.tema.tamanho_que_cabe(560, 420, 1920, 1080, 1.0), (560, 420))  # Tela grande: nada muda

    def test_vaga_ja_enviada_nao_pode_ser_marcada(self):
        cand_db.registrar_candidatura("contato377@gmail.com", assunto="Atendente", empresa="BR22", vaga="Atendente")
        janela = self._abrir()
        indice = next(i for i, l in enumerate(self._colunas(janela)) if l[3] == "contato377@gmail.com")
        self.assertEqual(self._colunas(janela)[indice][0], lote_gui.FORA)
        janela["tabela"].selection_set(str(indice))
        janela["alternar"]()
        self.assertEqual(self._colunas(janela)[indice][0], lote_gui.FORA)

    def test_o_botao_de_sempre_oferece_a_lista_com_varias_vagas(self):
        caixa = mock.Mock()
        caixa.get.return_value = ENCAMINHADAS
        with mock.patch.dict(ia_proc._refs, {"text_area_colar": caixa, "root": self.root}), mock.patch.object(ia_proc.messagebox, "askyesno", return_value=True), \
                mock.patch.object(ia_proc.lote_gui, "abrir") as abrir, mock.patch.object(ia_proc, "tratar_texto_extraido_com_origem") as uma_so:
            ia_proc.processar_texto_colado_gui()
        abrir.assert_called_once_with(self.root, ENCAMINHADAS)
        uma_so.assert_not_called()


if __name__ == "__main__":
    unittest.main()
