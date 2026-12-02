"""Revisão de 17/11/2026 (4.22.2): o e-mail que saiu com '...' no lugar do texto.

Às 07:18 de 17/11/2026 a IA estava sobrecarregada, a carta sob medida falhou e o app usou o 'Modelo Padrão' do email_templates.json, que
tinha só '...' entre a saudação e a assinatura: o recrutador recebeu o currículo com um e-mail vazio. Em 03/11 tinham saído 13 assim."""
import json
import unittest
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
import modules.checklist_envio as checklist
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.utils as utils
import modules.vagas_whatsapp as vagas

STUB_PADRAO = "Prezados(as) recrutadores(as),\n\n...\n\nAtenciosamente,\n{seu_nome_completo}"  # O texto real do arquivo do usuário
STUB_PYTHON = "Olá equipe de recrutamento,\n\n...\n\nCordialmente,\n{seu_nome_completo}"


class TestModeloComReticencias(unittest.TestCase):
    def test_reconhece_a_linha_por_fazer(self):
        for texto in (STUB_PADRAO, STUB_PYTHON, "Olá,\n…\nAtt", "Olá,\n[...]\nAtt", "Olá,\n(...)\nAtt", "Olá,\r\n...\r\nAtt", "Olá,\n  ....  \nAtt"):
            self.assertTrue(email_mgr.modelo_incompleto(texto), repr(texto))

    def test_reticencias_no_meio_da_frase_nao_contam(self):
        for texto in (email_mgr.DEFAULT_EMAIL_TEMPLATES["Modelo Padrão"], "Obrigado...\nAtt", "Tenho interesse... e envio o currículo.", "", None):
            self.assertFalse(email_mgr.modelo_incompleto(texto), repr(texto))

    def test_completa_com_o_texto_padrao(self):
        self.assertEqual(email_mgr.completar_modelo(STUB_PADRAO), email_mgr.DEFAULT_EMAIL_TEMPLATES["Modelo Padrão"])
        feito = email_mgr.completar_modelo(STUB_PYTHON)
        self.assertTrue(feito.startswith("Olá equipe de recrutamento,\n\nEscrevo para expressar meu interesse"))
        self.assertTrue(feito.endswith("Cordialmente,\n{seu_nome_completo}"))  # A saudação e a despedida ficam como estavam
        self.assertFalse(email_mgr.modelo_incompleto(feito))
        self.assertEqual(email_mgr.completar_modelo("Texto completo"), "Texto completo")

    def test_o_padrao_do_app_tem_o_paragrafo_padrao(self):
        self.assertIn(email_mgr.PARAGRAFO_PADRAO, email_mgr.DEFAULT_EMAIL_TEMPLATES["Modelo Padrão"])


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.perfil = {"seu_nome_completo": "Maria Silva", "curriculo_path": self.ambiente.curriculo}


class TestAoAbrirOModeloECompletado(Base):
    def test_modelos_com_reticencias_ganham_o_texto_e_sao_gravados(self):
        modelos = dict(email_mgr.DEFAULT_EMAIL_TEMPLATES, **{"Modelo Padrão": STUB_PADRAO, "Vaga Desenvolvimento Python": STUB_PYTHON})
        with open(email_mgr.EMAIL_TEMPLATES_FILE, "w", encoding="utf-8") as f:
            json.dump(modelos, f, ensure_ascii=False)
        with mock.patch.object(email_mgr, "print_log") as log:
            carregados = email_mgr.carregar_modelos_email()
        self.assertEqual(carregados["Modelo Padrão"], email_mgr.DEFAULT_EMAIL_TEMPLATES["Modelo Padrão"])
        self.assertFalse(email_mgr.modelo_incompleto(carregados["Vaga Desenvolvimento Python"]))
        with open(email_mgr.EMAIL_TEMPLATES_FILE, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["Modelo Padrão"], email_mgr.DEFAULT_EMAIL_TEMPLATES["Modelo Padrão"])
        avisos = " ".join(str(c) for c in log.call_args_list)
        self.assertIn("Modelo Padrão, Vaga Desenvolvimento Python", avisos)
        self.assertIn("Modelos de E-mail", avisos)

    def test_modelos_completos_nao_mudam_nem_regravam(self):
        modelos = dict(email_mgr.DEFAULT_EMAIL_TEMPLATES, **{"Meu modelo": "Olá!\n\nTenho interesse.\n\n{seu_nome_completo}"})
        with open(email_mgr.EMAIL_TEMPLATES_FILE, "w", encoding="utf-8") as f:
            json.dump(modelos, f, ensure_ascii=False)
        with mock.patch.object(email_mgr, "salvar_modelos_internamente") as salvar:
            self.assertEqual(email_mgr.carregar_modelos_email(), modelos)
        salvar.assert_not_called()


class TestCartaDeReserva(Base):
    def _montar(self, vaga, **cfg):
        config_mgr._current_config.update(cfg)
        with mock.patch.object(vagas.ia, "ia_configurada", return_value=True), \
             mock.patch.object(vagas.curriculo_ia, "gerar_carta_sob_medida", side_effect=RuntimeError("Nenhum modelo do Gemini respondeu agora")), \
             mock.patch.object(vagas, "print_log"):
            return vagas.montar_email(vaga, self.perfil, "texto do currículo")

    def test_ia_sobrecarregada_e_modelo_com_reticencias(self):  # O caso real das 07:18 de 17/11/2026
        email_mgr._email_modelos["Modelo Padrão"] = STUB_PADRAO
        assunto, corpo, modelo = self._montar({"cargo": "Almoxarife Júnior", "email": "rh@empresa.com.br"})
        self.assertEqual(assunto, "Candidatura – Almoxarife Júnior – Maria Silva")
        self.assertFalse(email_mgr.modelo_incompleto(corpo))
        self.assertIn("Escrevo para me candidatar à vaga de Almoxarife Júnior.", corpo)
        self.assertTrue(corpo.endswith("Atenciosamente,\nMaria Silva"))
        self.assertEqual(modelo, "Carta de reserva - WhatsApp")
        self.assertEqual(checklist.criticos(checklist.conferir("email", {"cargo": "Almoxarife Júnior", "email": "rh@empresa.com.br"},
                                                              self.perfil, assunto, corpo)), [])

    def test_seu_modelo_que_cita_a_vaga_continua_valendo(self):
        email_mgr._email_modelos["Meu modelo"] = "Olá! Tenho interesse na vaga de {nome_vaga}.\n\n{seu_nome_completo}"
        _, corpo, modelo = self._montar({"cargo": "Caixa"}, modelo_email_padrao="Meu modelo")
        self.assertEqual(corpo, "Olá! Tenho interesse na vaga de Caixa.\n\nMaria Silva")
        self.assertEqual(modelo, "Meu modelo - WhatsApp")

    def test_modelo_que_nao_cita_a_vaga_da_lugar_a_carta_que_cita(self):
        _, corpo, modelo = self._montar({"cargo": "Estoquista"})  # O 'Modelo Padrão' do app fala em 'vaga divulgada'
        self.assertIn("à vaga de Estoquista.", corpo)
        self.assertEqual(modelo, "Carta de reserva - WhatsApp")

    def test_sem_cargo_a_carta_fala_da_vaga_divulgada(self):
        _, corpo, _ = self._montar({})
        self.assertIn("Escrevo para expressar meu interesse na vaga divulgada.", corpo)  # Sem cargo, o 'Modelo Padrão' serve
        self.assertIn("à vaga divulgada.", email_mgr.carta_de_reserva("", "Maria"))

    def test_oportunidade_de_sai_do_cargo(self):
        texto = email_mgr.carta_de_reserva("Oportunidade De Representante Comercial Autônomo PJ", "Maria")
        self.assertIn("à vaga de Representante Comercial Autônomo PJ.", texto)
        self.assertIn("à vaga de Motorista.", email_mgr.carta_de_reserva("Vagas para Motorista", "Maria"))
        self.assertTrue(email_mgr.carta_de_reserva("Caixa", "").endswith("Atenciosamente,"))


class TestNenhumCaminhoMandaReticencias(Base):
    CORPO = STUB_PADRAO.replace("{seu_nome_completo}", "Maria Silva")

    def test_a_conferencia_segura_a_vaga(self):
        vaga = {"cargo": "Almoxarife", "email": "rh@empresa.com.br"}
        criticos = checklist.criticos(checklist.conferir("email", vaga, self.perfil, "Candidatura – Almoxarife", self.CORPO))
        self.assertIn(email_mgr.MOTIVO_INCOMPLETO, criticos)

    def test_o_envio_do_curriculo_recusa(self):
        smtp = SmtpFalso()
        with mock.patch.object(email_mgr, "print_log"):
            ok, detalhe = email_mgr.enviar_email_core("rh@empresa.com.br", "Candidatura", self.CORPO, "Modelo Padrão",
                                                      email_mgr._dados_perfil_ativo(), smtp=smtp)
        self.assertFalse(ok)
        self.assertIn("'...'", detalhe)
        self.assertEqual(smtp.enviados, [])

    def test_o_envio_pela_tela_avisa_antes(self):
        with mock.patch.object(email_mgr.messagebox, "showerror") as erro, mock.patch.object(email_mgr, "executar_em_thread") as thread:
            self.assertFalse(email_mgr.enviar_curriculo_agora("rh@empresa.com.br", "Candidatura", self.CORPO, "Modelo Padrão"))
        self.assertEqual(erro.call_args.args[1], email_mgr.TEXTO_INCOMPLETO)
        thread.assert_not_called()

    def test_o_envio_manual_nao_sai(self):
        telas = {"entry_email_manual": mock.Mock(get=mock.Mock(return_value="rh@empresa.com.br")),
                 "combo_selecionar_modelo_manual": mock.Mock(get=mock.Mock(return_value="Modelo Padrão")),
                 "text_mensagem_manual": mock.Mock(get=mock.Mock(return_value=STUB_PADRAO)),
                 "entry_assunto_manual": mock.Mock(get=mock.Mock(return_value="Candidatura"))}
        with mock.patch.object(email_mgr, "_ref", side_effect=telas.get), \
             mock.patch.object(email_mgr.messagebox, "showerror") as erro, \
             mock.patch.object(email_mgr.messagebox, "askyesno", return_value=True) as pergunta, \
             mock.patch.object(email_mgr, "executar_em_thread") as thread:
            email_mgr.enviar_manual_gui_agora()
        self.assertEqual(erro.call_args.args[1], email_mgr.TEXTO_INCOMPLETO)
        pergunta.assert_not_called()
        thread.assert_not_called()

    def test_salvar_modelo_com_reticencias_pede_o_texto(self):
        telas = {"entry_nome_modelo_var": mock.Mock(get=mock.Mock(return_value="Meu modelo")),
                 "text_corpo_modelo": mock.Mock(get=mock.Mock(return_value=STUB_PADRAO))}
        with mock.patch.object(email_mgr, "_ref", side_effect=telas.get), mock.patch.object(email_mgr.messagebox, "showerror") as erro:
            email_mgr.salvar_modelo_atual_gui()
        self.assertIn("'...'", erro.call_args.args[1])
        self.assertNotIn("Meu modelo", email_mgr.get_email_models())


class TestCitaOCargo(unittest.TestCase):
    def test_titulos_reais_de_novembro(self):  # Os avisos 'não cita o cargo' do log de 07 a 17/11/2026
        casos = [("SDR – Sales Development Representative", "Gostaria de submeter minha candidatura para a vaga de SDR."),
                 ("Recepção Masculino", "Gostaria de expressar meu forte interesse na vaga de Recepção."),
                 ("Almoxarife Júnior", "Envio meu currículo para a vaga de Almoxarife."),
                 ("Oportunidade De Representante Comercial Autônomo PJ", "interesse na vaga de Representante Comercial Autônomo no DF"),
                 ("Balconista, Repositor, Auxiliar de Serviços Gerais", "Tenho interesse na vaga de Repositor."),
                 ("Recepção/atendimento", "vaga de recepção e atendimento"),
                 ("Operador(a) de Caixa", "a vaga de Operador(a) de Caixa")]
        for cargo, corpo in casos:
            self.assertTrue(checklist._cita_o_cargo(cargo, corpo), cargo)

    def test_carta_que_nao_cita_continua_avisando(self):
        self.assertFalse(checklist._cita_o_cargo("Almoxarife Júnior", "Tenho interesse na vaga divulgada."))
        self.assertFalse(checklist._cita_o_cargo("Pintor", "Tenho interesse na vaga de Motorista."))
        self.assertFalse(checklist._cita_o_cargo("Vaga Júnior", "Tenho interesse."))  # Só palavras que não contam: precisa do título inteiro


class TestCargoDoSeuInteresse(Base):
    """Em 10/11/2026 o anúncio dizia 'No assunto, coloque o cargo do seu interesse' e três vagas ficaram seguradas; em 17/11 a conferência
    barrou de novo quando você clicou para enviar."""
    NOME = "Maria Silva"

    def test_vira_o_cargo(self):
        casos = {"cargo do seu interesse": "Vendedor Interno", "Nome da vaga de interesse": "Vendedor Interno",
                 "vaga de seu interesse - seu nome": "Vendedor Interno - Maria Silva", "Função pretendida": "Vendedor Interno",
                 "Cargo de interesse": "Vendedor Interno"}
        for pedido, esperado in casos.items():
            preenchido = utils.preencher_assunto_pedido(pedido, self.NOME, "Vendedor Interno")
            self.assertEqual(preenchido, esperado, pedido)
            self.assertEqual(utils.marcas_que_sobraram(preenchido), [], pedido)

    def test_a_vaga_segurada_agora_sai(self):
        vaga = {"cargo": "Administrativo", "assunto_pedido": "cargo do seu interesse", "email": "rh@empresa.com.br", "texto": "rh@empresa.com.br"}
        with mock.patch.object(vagas.ia, "ia_configurada", return_value=False):
            assunto, corpo, _ = vagas.montar_email(vaga, self.perfil, "")
        self.assertEqual(assunto, "Administrativo")
        self.assertEqual(checklist.criticos(checklist.conferir("email", vaga, self.perfil, assunto, corpo)), [])

    def test_o_que_so_voce_sabe_continua_segurando(self):
        preenchido = utils.preencher_assunto_pedido("ESTÁGIO MARKETING + seu curso", self.NOME, "Estágio")
        self.assertEqual(utils.marcas_que_sobraram(preenchido), ["seu curso"])


if __name__ == "__main__":
    unittest.main()
