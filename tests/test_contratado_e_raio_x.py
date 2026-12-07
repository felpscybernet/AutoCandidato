"""5.0.17: o prazo das Agências do Trabalhador em dias úteis, o 'Fui contratado' (o app para de agir sozinho e de procurar vagas, com volta)
e o Raio-X das vagas para postar (só números). Os testes usam o banco e a configuração temporários e nunca a área de transferência real."""
import os
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import customtkinter as ctk

import modules.agencias_trabalhador as agencias
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.modo_urgente as modo_urgente
import modules.painel_da_busca as painel
import modules.revisao_gui as revisao_gui
import modules.vagas_whatsapp as vagas
import modules.versao_nova as versao_nova

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestPrazoDasAgencias(unittest.TestCase):
    """Achado em 05/12/2026: a lista de quarta tinha prazo no sábado e a de quinta no domingo, com as Agências fechadas."""
    def test_os_dois_casos_reais_vao_para_a_semana_seguinte(self):
        self.assertEqual(agencias.prazo_das_vagas(datetime(2026, 12, 2, 9, 0))[0], "2026-12-07")  # Quarta: era sábado, agora segunda
        self.assertEqual(agencias.prazo_das_vagas(datetime(2026, 12, 3, 9, 0))[0], "2026-12-08")  # Quinta: era domingo, agora terça

    def test_nunca_cai_no_fim_de_semana(self):
        for dias in range(14):
            data = datetime(2026, 12, 1, 9, 0) + timedelta(days=dias)
            prazo = datetime.strptime(agencias.prazo_das_vagas(data)[0], "%Y-%m-%d")
            self.assertLess(prazo.weekday(), 5, f"lista de {data:%d/%m}")
            self.assertGreater(prazo, data)

    def test_lista_do_fim_de_semana_conta_a_partir_de_segunda(self):
        self.assertEqual(agencias.prazo_das_vagas(datetime(2026, 12, 5, 9, 0))[0], "2026-12-09")  # Sábado: segunda, terça e quarta


class TestFuiContratado(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_as_chaves_existem_e_nenhuma_e_trava_de_seguranca(self):  # Chave fora das configurações seria ignorada sem aviso
        chaves = set(modo_urgente.RITMOS[modo_urgente.CONTRATADO])
        self.assertLessEqual(chaves, set(config_mgr.DEFAULT_CONFIG))
        self.assertFalse(chaves & set(modo_urgente.NUNCA_MUDAM))

    def test_para_tudo_cancela_as_agendadas_e_volta(self):
        cfg = config_mgr._current_config
        cfg.update(whatsapp_modo=vagas.MODO_AUTOMATICO, followup_ativo=True, robo_responder_sozinho=True, fontes_ativo=True, post_ativo=True,
                   linkedin_auto_ativo=True)
        agendada = cand_db.registrar_vaga_recebida(cargo="Caixa", email="rh@loja.com", decisao=vagas.AGENDADA,
                                                   enviar_depois_de=datetime.now() + timedelta(hours=1))
        esperando = cand_db.registrar_vaga_recebida(cargo="Repositor", email="rh@mercado.com", decisao=vagas.AGUARDANDO)
        self.assertEqual(modo_urgente.fui_contratado(), 1)
        self.assertEqual(cand_db.obter_vaga_recebida(agendada)["decisao"], vagas.CANCELADA)  # Ia sair sozinha
        self.assertEqual(cand_db.obter_vaga_recebida(esperando)["decisao"], vagas.AGUARDANDO)  # Já esperava o seu clique
        self.assertEqual(modo_urgente.atual(), modo_urgente.CONTRATADO)
        self.assertEqual((cfg["whatsapp_modo"], cfg["followup_ativo"], cfg["robo_responder_sozinho"], cfg["fontes_ativo"], cfg["linkedin_auto_ativo"]),
                         (vagas.MODO_CONFIRMAR, False, False, False, False))
        self.assertTrue(cfg["verificar_respostas_inbox"])  # As respostas por e-mail continuam chegando
        self.assertTrue(modo_urgente.desfazer())
        self.assertEqual((cfg["whatsapp_modo"], cfg["followup_ativo"], cfg["robo_responder_sozinho"], cfg["fontes_ativo"], cfg["post_ativo"]),
                         (vagas.MODO_AUTOMATICO, True, True, True, True))

    def test_trocar_de_ritmo_nao_perde_o_original(self):  # Antes, o Urgente guardava só as chaves dele, e o Contratado não voltava
        cfg = config_mgr._current_config
        cfg.update(nota_minima_envio_automatico=55, followup_dias=6, followup_ativo=True, fontes_ativo=True)
        modo_urgente.aplicar(modo_urgente.URGENTE)
        modo_urgente.fui_contratado()
        modo_urgente.desfazer()
        self.assertEqual((cfg["nota_minima_envio_automatico"], cfg["followup_dias"], cfg["followup_ativo"], cfg["fontes_ativo"]), (55, 6, True, True))

    def test_tela_pergunta_antes_e_sugere_indicar(self):
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        tela = revisao_gui.abrir_ritmo(root, modal=False)
        with mock.patch.object(revisao_gui.messagebox, "askyesno", return_value=False):
            self.assertFalse(tela["escolher"](modo_urgente.CONTRATADO))
        self.assertEqual(modo_urgente.atual(), "")  # Disse não: nada mudou
        with mock.patch.object(revisao_gui.messagebox, "askyesno", side_effect=[True, True]), mock.patch.object(painel, "indicar") as indicar:
            self.assertTrue(tela["escolher"](modo_urgente.CONTRATADO))
        indicar.assert_called_once_with(root)
        self.assertIn(modo_urgente.CONTRATADO, tela["atual"].cget("text"))

    def test_esta_nas_ferramentas(self):
        with open(os.path.join(RAIZ, "modules", "central_gui.py"), encoding="utf-8") as arquivo:
            self.assertIn('"🎉 Fui contratado": lambda: revisao_gui.abrir_ritmo(root)', arquivo.read())


class TestRaioX(unittest.TestCase):
    DADOS = {"vagas": 200, "tipos": [("Atendimento", 80), ("Administrativo", 50)], "empresas": [("Mercado Bom Preço", 9)],
             "lugares": [("Brasília", 60), ("Distrito Federal", 40), ("Taguatinga", 30)], "salario_mediano": 1800.0, "salarios_contados": 36,
             "exigencias": [("Ensino médio", 20)], "faltam": []}

    def test_so_numeros_areas_e_regioes(self):
        texto = painel.texto_do_raio_x(self.DADOS)
        for trecho in ("200 anúncios", "Atendimento (40%)", "Administrativo (25%)", "Brasília, Taguatinga.", "18% dos anúncios diziam o salário",
                       "R$ 1.800,00", "Ensino médio (10%)"):
            self.assertIn(trecho, texto)
        self.assertNotIn("Mercado Bom Preço", texto)  # Nome de empresa não vai para o post
        self.assertNotIn("Distrito Federal", texto)  # Anúncio sem a cidade não diz onde
        self.assertTrue(texto.endswith(versao_nova.PAGINA))
        for palavra in ("whatsapp", "robô", "automático"):  # Nada dos robôs, que os termos do WhatsApp e do LinkedIn proíbem
            self.assertNotIn(palavra, texto.lower())

    def test_com_poucas_vagas_diz_que_e_cedo(self):
        texto = painel.texto_do_raio_x(dict(self.DADOS, vagas=10))
        self.assertIn("ainda é cedo", texto)
        self.assertNotIn("%", texto)

    def test_copia_e_avisa(self):
        janela = mock.Mock()
        with mock.patch.object(painel, "texto_do_raio_x", return_value="RAIO-X"), mock.patch.object(painel.tema, "mostrar_toast") as toast:
            painel.copiar_raio_x(janela)
        janela.clipboard_append.assert_called_once_with("RAIO-X")
        toast.assert_called_once()

    def test_no_painel_e_no_botao(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        self.assertIn("RAIO-X DAS VAGAS, PARA POSTAR", painel.resumo())
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        refs = painel.abrir(root)
        textos = [b.cget("text") for quadro in refs["dialogo"].winfo_children() if isinstance(quadro, ctk.CTkFrame)
                  for b in quadro.winfo_children() if isinstance(b, ctk.CTkButton)]
        self.assertIn("📊 Copiar Raio-X das vagas", textos)
        refs["dialogo"].destroy()


if __name__ == "__main__":
    unittest.main()
