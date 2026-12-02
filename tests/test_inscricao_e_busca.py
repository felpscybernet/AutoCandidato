"""Barra de inscrição, o que falta no currículo, aprovar em lote, busca em tudo, exportar tudo, assinatura e modelos novos."""
import os
import tempfile
import tkinter
import unittest
import zipfile
from unittest import mock

import customtkinter as ctk

from apoio import AmbienteDeTeste

import modules.barra_de_copia as barra
import modules.busca_gui as busca
import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.painel_da_busca as painel
import modules.registro_envios as registro
import modules.relatorios as relatorios
import modules.vagas_whatsapp as vagas
import modules.whatsapp_gui as whatsapp_gui

PERFIL = {"seu_nome_completo": "Maria Silva", "email_usuario": "maria@gmail.com", "curriculo_path": r"C:\cv.pdf"}


class TestBarraDeInscricao(unittest.TestCase):
    def test_so_mostra_o_que_esta_preenchido(self):
        cfg = {"meu_telefone": "(61) 99999-0000", "meu_linkedin": "", "minha_regiao": "  "}
        self.assertEqual([r for r, _ in barra.campos(PERFIL, cfg=cfg)], ["Nome", "E-mail", "Telefone", "Arquivo do currículo"])

    def test_apresentacao_e_respostas_prontas(self):
        cfg = {"banco_de_respostas": "Por que esta vaga? = Porque gosto de sistemas | Tem experiência? = Sim, 2 anos | sem resposta"}
        campos = dict(barra.campos(PERFIL, "Olá, segue meu currículo", cfg))
        self.assertEqual(campos["Apresentação"], "Olá, segue meu currículo")
        self.assertEqual(campos["Por que esta vaga?"], "Porque gosto de sistemas")
        self.assertEqual(campos["Tem experiência?"], "Sim, 2 anos")
        self.assertNotIn("sem resposta", campos)

    def test_resposta_com_igual_no_meio_nao_corta(self):
        self.assertEqual(barra.respostas_prontas("Salário? = 2.000 = a combinar"), [("Salário?", "2.000 = a combinar")])


class TestVagas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_o_que_falta_no_curriculo(self):
        with mock.patch.object(vagas, "_texto_curriculo", return_value="Python, SQL e atendimento ao público"):
            faltam = vagas.termos_que_faltam({"texto": "Vaga para quem sabe Python, Java e Excel avançado", "empresa": "Acme"})
        self.assertIn("java", faltam)
        self.assertNotIn("python", faltam)

    def test_cidade_e_palavra_comum_nao_contam_como_falta(self):  # Na leitura real vinham 'brasilia', 'df' e 'feirao'
        with mock.patch.object(vagas, "_texto_curriculo", return_value="Python"):
            self.assertEqual(vagas.termos_que_faltam({"texto": "Feirão em Brasília/DF para auxiliar, com crescimento"}), [])

    def test_sem_curriculo_nao_inventa(self):
        with mock.patch.object(vagas, "_texto_curriculo", return_value=""):
            self.assertEqual(vagas.termos_que_faltam({"texto": "Java"}), [])

    def test_aprovar_em_lote_agenda_so_o_que_pode_sair(self):
        com_email = cand_db.registrar_vaga_recebida(cargo="A", email="rh@a.com", decisao=vagas.AGUARDANDO)
        com_whatsapp = cand_db.registrar_vaga_recebida(cargo="B", whatsapp="61900004333", decisao=vagas.IGNORADA)
        de_site = cand_db.registrar_vaga_recebida(cargo="C", link="gupy.io/1", decisao=vagas.INSCRICAO_LINK)
        ja_enviada = cand_db.registrar_vaga_recebida(cargo="D", email="rh@d.com", decisao=vagas.ENVIADA)
        self.assertEqual(vagas.aprovar_em_lote([com_email, com_whatsapp, de_site, ja_enviada, 999]), 2)
        self.assertEqual(cand_db.obter_vaga_recebida(com_email)["decisao"], vagas.AGENDADA)
        self.assertEqual(cand_db.obter_vaga_recebida(de_site)["decisao"], vagas.INSCRICAO_LINK)
        self.assertEqual(cand_db.obter_vaga_recebida(ja_enviada)["decisao"], vagas.ENVIADA)
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_assinatura_no_fim_do_email(self):
        config_mgr._current_config.update(assinatura_email="Maria Silva | (61) 99999-0000", carta_sob_medida_automatica=False)
        _, corpo, _ = vagas.montar_email({"cargo": "Caixa"}, email_mgr._dados_perfil_ativo(), "")
        self.assertTrue(corpo.endswith("Maria Silva | (61) 99999-0000"))

    def test_sem_assinatura_o_email_nao_muda(self):
        self.assertEqual(vagas._com_assinatura("Texto"), "Texto")

    def test_modelos_novos(self):
        for nome in ("Roteiro de áudio", "Nota de conexão no LinkedIn", "Pedir indicação"):
            self.assertIn(nome, email_mgr.DEFAULT_EMAIL_TEMPLATES)


class TestBusca(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.candidatura = cand_db.registrar_candidatura("rh@renner.com.br", vaga="Assistente de Loja", empresa="Lojas Renner")
        self.vaga = cand_db.registrar_vaga_recebida(cargo="Técnico de Suporte", empresa="Wyntech", texto="Atendimento a usuários em Taguatinga", decisao=vagas.INSCRICAO_LINK)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_sem_acento_e_sem_maiuscula(self):
        achado, = cand_db.buscar("tecnico de suporte")
        self.assertEqual((achado["tipo"], achado["id"], achado["titulo"]), (cand_db.BUSCA_VAGA, self.vaga, "Técnico de Suporte – Wyntech"))

    def test_acha_candidatura_e_texto_do_anuncio(self):
        self.assertEqual(cand_db.buscar("RENNER")[0]["tipo"], cand_db.BUSCA_CANDIDATURA)
        self.assertEqual(cand_db.buscar("taguatinga")[0]["id"], self.vaga)

    def test_termo_curto_ou_vazio_nao_lista_tudo(self):
        self.assertEqual(cand_db.buscar(""), [])
        self.assertEqual(cand_db.buscar("a"), [])
        self.assertEqual(cand_db.buscar("não existe nada assim"), [])


class TestPainelDaBusca(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_meta_conta_so_a_semana_atual(self):
        cand_db.registrar_candidatura("a@x.com")
        cand_db.registrar_candidatura("b@x.com", data="2020-01-01 10:00:00")
        self.assertEqual(painel.meta_da_semana(), (1, 20))

    def test_com_poucas_respostas_nao_tira_conclusao(self):
        cand_db.registrar_candidatura("a@x.com")
        linhas = painel.saude_do_funil()
        self.assertIn("1 candidatura(s) acompanhada(s) e 0 resposta(s)", linhas[0])
        self.assertIn("ainda é cedo", linhas[1])

    def test_com_respostas_mostra_o_melhor_canal(self):
        for i in range(6):
            c = cand_db.registrar_candidatura(f"a{i}@x.com")
            cand_db.alterar_status(c, cand_db.RESPONDEU)
        self.assertTrue(any(l.startswith("Melhor canal: ") for l in painel.saude_do_funil()))

    def test_lugares_iguais_se_juntam(self):
        self.assertEqual(painel._lugar("Brasília, DF"), painel._lugar("Brasilia - DF"))
        self.assertEqual(painel._lugar("Taguatinga, Distrito Federal"), "Taguatinga")

    def test_salario_so_conta_valor_unico(self):
        self.assertEqual(painel._valor_em_reais("R$ 1.800,50"), 1800.5)
        self.assertIsNone(painel._valor_em_reais("R$ 1.800 a R$ 2.200"))
        self.assertIsNone(painel._valor_em_reais("A combinar"))

    def test_mercado_conta_as_vagas_lidas(self):
        for empresa, salario in (("Renner", "R$ 1.800,00"), ("Renner", "R$ 2.000,00"), ("Confidencial", "")):
            cand_db.registrar_vaga_recebida(cargo="Caixa", empresa=empresa, local="Brasília, DF", categoria="Atendimento", decisao=vagas.INSCRICAO_LINK,
                                            condicoes=f'{{"salario": "{salario}", "exigencias": ["CNH"]}}')
        dados = painel.mercado(palavras_que_faltam=[])
        self.assertEqual((dados["vagas"], dados["tipos"], dados["empresas"], dados["lugares"]), (3, [("Atendimento", 3)], [("Renner", 2)], [("Brasília", 3)]))
        self.assertEqual((dados["salario_mediano"], dados["salarios_contados"], dados["exigencias"]), (1900.0, 2, [("CNH", 3)]))

    def test_banco_vazio_nao_quebra_o_painel(self):
        texto = painel.resumo()
        for trecho in ("METAS", "SAÚDE DO FUNIL", "Salário mediano: não informado", "TEXTO PARA POSTAR"):
            self.assertIn(trecho, texto)

    def test_o_post_nao_cita_recrutador_nem_empresa(self):
        cand_db.registrar_candidatura("rh@segredo.com", empresa="Empresa Secreta")
        self.assertNotIn("Secreta", painel.texto_do_post())
        self.assertIn("1 candidatura(s)", painel.texto_do_post())


class TestExportarTudo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_leva_o_banco_e_o_registro_sem_senhas(self):
        registro.guardar_envio(cand_db.registrar_candidatura("rh@x.com"), "E-mail", "rh@x.com", curriculo=self.ambiente.curriculo)
        pasta_dados = os.path.dirname(os.path.abspath(cand_db._caminho_db))
        with open(os.path.join(pasta_dados, "email_templates.json"), "w", encoding="utf-8") as arquivo:
            arquivo.write("{}")
        for segredo in ("config.json", "profiles.json"):
            with open(os.path.join(pasta_dados, segredo), "w", encoding="utf-8") as arquivo:
                arquivo.write("{}")
        with tempfile.TemporaryDirectory() as saida:
            caminho = relatorios.exportar_tudo(os.path.join(saida, "dados.zip"))
            with zipfile.ZipFile(caminho) as pacote:
                nomes = pacote.namelist()
        self.assertIn("candidaturas.db", nomes)
        self.assertIn("email_templates.json", nomes)
        self.assertTrue(any(n.startswith("registro_envios/") and n.endswith("cv.pdf") for n in nomes))
        self.assertNotIn("config.json", nomes)
        self.assertNotIn("profiles.json", nomes)


class TestTelas(unittest.TestCase):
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
        self.patches = [mock.patch.object(whatsapp_gui, "messagebox"), mock.patch.object(whatsapp_gui.tema, "mostrar_toast")]
        for p in self.patches:
            p.start()
        whatsapp_gui.criar_pagina(self.pagina, self.root)
        cand_gui._refs["root"] = self.root

    def tearDown(self):
        for p in self.patches:
            p.stop()
        cand_gui._refs.pop("root", None)
        self.pagina.destroy()
        self.ambiente.encerrar()

    def test_barra_abre_por_cima_e_copia_o_campo(self):
        janela = barra.abrir(self.root, PERFIL)
        self.root.update()
        self.assertTrue(janela.attributes("-topmost"))
        barra_nova = barra.abrir(self.root, PERFIL)  # Abrir de novo troca a janela, não empilha
        self.assertFalse(janela.winfo_exists())
        barra_nova.destroy()

    def test_tabela_aceita_varias_selecoes_e_aprova(self):
        ids = [cand_db.registrar_vaga_recebida(cargo=c, email=f"rh@{c}.com", decisao=vagas.AGUARDANDO) for c in ("a", "b")]
        whatsapp_gui.atualizar()
        tabela = whatsapp_gui._refs["tree"]
        tabela.selection_set(tabela.get_children())
        whatsapp_gui.aprovar_selecionadas()
        self.assertEqual({cand_db.obter_vaga_recebida(i)["decisao"] for i in ids}, {vagas.AGENDADA})

    def test_aprovar_sem_selecao_so_avisa(self):
        whatsapp_gui.aprovar_selecionadas()
        whatsapp_gui.messagebox.showinfo.assert_called_once()

    def test_busca_lista_e_abre_o_resultado(self):
        c = cand_db.registrar_candidatura("rh@renner.com.br", vaga="Assistente", empresa="Lojas Renner")
        refs = busca.abrir(self.root)
        refs["termo"].set("renner")
        refs["procurar"]()
        self.assertEqual(refs["resumo"].cget("text"), "1 resultado(s)")
        refs["tabela"].selection_set(refs["tabela"].get_children()[0])
        with mock.patch.object(cand_gui, "abrir_detalhes") as abrir:
            refs["abrir_resultado"]()
        abrir.assert_called_once_with(c)
        refs["dialogo"].destroy()

    def test_ver_vaga_mostra_o_que_falta_e_o_trajeto(self):
        config_mgr._current_config.update(minha_regiao="Ceilândia")
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Caixa", local="Asa Sul", whatsapp="61900004333", texto="Precisa saber Java", decisao=vagas.AGUARDANDO)
        with mock.patch.object(vagas, "termos_que_faltam", return_value=["java"]), mock.patch.object(whatsapp_gui.tema, "exibir_modal") as modal:
            whatsapp_gui.ver_vaga(cand_db.obter_vaga_recebida(vaga_id))
        dialogo = modal.call_args.args[0]
        caixa = next(w for w in dialogo.winfo_children() if isinstance(w, ctk.CTkTextbox))
        self.assertIn("o seu currículo não: java", caixa.get("1.0", "end"))
        textos = [b.cget("text") for quadro in dialogo.winfo_children() if isinstance(quadro, ctk.CTkFrame) for b in quadro.winfo_children() if isinstance(b, ctk.CTkButton)]
        self.assertIn("🗺 Ver trajeto", textos)
        dialogo.destroy()


if __name__ == "__main__":
    unittest.main()
