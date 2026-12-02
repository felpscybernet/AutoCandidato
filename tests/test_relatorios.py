"""Excel, PDF, relatório para o portfólio, restauração de backup, empresas, modelos por tipo e modelo de IA por tarefa."""
import os
import sqlite3
import unittest
import zipfile
from contextlib import closing
from unittest import mock
from xml.etree import ElementTree

from pypdf import PdfReader

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.documentos as documentos
import modules.ia_cliente as ia
import modules.relatorios as relatorios
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

NS = {"p": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _textos_da_aba(caminho, numero):
    with zipfile.ZipFile(caminho) as pacote:
        raiz = ElementTree.fromstring(pacote.read(f"xl/worksheets/sheet{numero}.xml"))
    return ["".join(t.text or "" for t in c.iter("{%s}t" % NS["p"])) or (c.find("p:v", NS).text if c.find("p:v", NS) is not None else "")
            for c in raiz.iter("{%s}c" % NS["p"])]


class TestDocumentos(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pasta = self.ambiente.pasta.name

    def tearDown(self):
        self.ambiente.encerrar()

    def test_planilha_valida_com_acentos_numeros_e_simbolos(self):
        caminho = os.path.join(self.pasta, "a.xlsx")
        documentos.escrever_xlsx(caminho, {"Aba": [["Empresa", "Nota"], ["Café & Cia <ltda>", 82], [None, ""]]})
        self.assertEqual(_textos_da_aba(caminho, 1), ["Empresa", "Nota", "Café & Cia <ltda>", "82"])
        with zipfile.ZipFile(caminho) as pacote:
            for nome in pacote.namelist():
                ElementTree.fromstring(pacote.read(nome))  # Todo XML do pacote é válido

    def test_pdf_abre_com_acentos_quebra_de_linha_e_varias_paginas(self):
        caminho = os.path.join(self.pasta, "a.pdf")
        blocos = [("titulo", "Currículo (versão) de João"), ("texto", "palavra " * 200)] + [("texto", f"Linha número {i}") for i in range(90)]
        documentos.escrever_pdf(caminho, blocos, "Teste")
        leitor = PdfReader(caminho)
        self.assertGreater(len(leitor.pages), 1)
        self.assertIn("Currículo (versão) de João", leitor.pages[0].extract_text())
        self.assertIn("Linha número 89", leitor.pages[-1].extract_text())

    def test_emoji_nao_quebra_o_pdf(self):
        caminho = os.path.join(self.pasta, "b.pdf")
        documentos.escrever_pdf(caminho, [("texto", "Vaga 🎉 boa")])
        self.assertIn("Vaga", PdfReader(caminho).pages[0].extract_text())


class TestExportacao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pasta = self.ambiente.pasta.name
        cand_db.registrar_candidatura("rh@cafe.com.br", vaga="Vendedor", empresa="Café Bom", compatibilidade=70, categoria="Atendimento")
        cand_db.registrar_candidatura("whatsapp:61900004333", vaga="Dev", empresa="Tech", categoria="TI")

    def tearDown(self):
        self.ambiente.encerrar()

    def test_escolhe_o_formato_pela_extensao(self):
        for nome in ("a.xlsx", "a.pdf", "a.csv"):
            caminho = os.path.join(self.pasta, nome)
            self.assertEqual(relatorios.exportar(caminho), 2)
            self.assertGreater(os.path.getsize(caminho), 100)

    def test_excel_tem_as_candidaturas_e_as_empresas(self):
        caminho = os.path.join(self.pasta, "a.xlsx")
        relatorios.exportar(caminho)
        self.assertIn("Café Bom", _textos_da_aba(caminho, 1))
        self.assertIn("Motivo da recusa", _textos_da_aba(caminho, 1))
        self.assertIn("Tech", _textos_da_aba(caminho, 3))

    def test_pdf_lista_as_candidaturas(self):
        caminho = os.path.join(self.pasta, "a.pdf")
        relatorios.exportar(caminho)
        self.assertIn("Café Bom", PdfReader(caminho).pages[0].extract_text())

    def test_banco_vazio_nao_quebra(self):
        with closing(sqlite3.connect(cand_db._caminho_db)) as con:
            con.execute("DELETE FROM candidaturas")
            con.commit()
        for nome in ("v.xlsx", "v.pdf"):
            self.assertEqual(relatorios.exportar(os.path.join(self.pasta, nome)), 0)

    def test_relatorio_de_portfolio_nao_tem_dados_pessoais(self):
        texto = relatorios.relatorio_portfolio("v3.0.0")
        self.assertIn("Candidaturas: 2", texto)
        self.assertIn("`vagas_whatsapp.py`", texto)
        self.assertIn("Testes automatizados", texto)
        for pessoal in ("rh@cafe.com.br", "61900004333", "Café Bom"):
            self.assertNotIn(pessoal, texto)


class TestEmpresas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_agrupa_a_mesma_empresa_e_conta_as_respostas(self):
        a = cand_db.registrar_candidatura("a@x.com", empresa="Loja Boa", vaga="A")
        cand_db.registrar_candidatura("b@x.com", empresa="loja boa", vaga="B")
        cand_db.registrar_candidatura("c@x.com", empresa="Outra", vaga="C")
        cand_db.registrar_candidatura("d@x.com", empresa="Confidencial", vaga="D")
        cand_db.alterar_status(a, cand_db.ENTREVISTA)
        empresas = {e["empresa"].lower(): e for e in cand_db.empresas()}
        self.assertEqual(set(empresas), {"loja boa", "outra"})
        self.assertEqual((empresas["loja boa"]["candidaturas"], empresas["loja boa"]["respostas"], empresas["loja boa"]["entrevistas"]), (2, 1, 1))


class TestRestauracao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pasta = self.ambiente.pasta.name

    def tearDown(self):
        self.ambiente.encerrar()

    def test_volta_para_a_copia_e_guarda_o_estado_atual(self):
        cand_db.registrar_candidatura("antes@x.com", empresa="Antes")
        copia = cand_db.fazer_backup()
        cand_db.registrar_candidatura("depois@x.com", empresa="Depois")
        preventiva = cand_db.restaurar_backup(copia)
        self.assertEqual([c["empresa"] for c in cand_db.listar()], ["Antes"])
        self.assertTrue(os.path.exists(preventiva))
        cand_db.restaurar_backup(preventiva)
        self.assertEqual(len(cand_db.listar()), 2)  # Dá para desfazer

    def test_recusa_arquivo_ruim_sem_mexer_no_banco(self):
        cand_db.registrar_candidatura("a@x.com")
        ruim = os.path.join(self.pasta, "ruim.db")
        with open(ruim, "wb") as f:
            f.write(b"isto nao e um banco" * 100)
        self.assertIn("não é um banco", cand_db.conferir_backup(ruim))
        self.assertIn("não existe", cand_db.conferir_backup(os.path.join(self.pasta, "nada.db")))
        with self.assertRaises(ValueError):
            cand_db.restaurar_backup(ruim)
        self.assertEqual(len(cand_db.listar()), 1)

    def test_recusa_banco_de_outro_programa(self):
        outro = os.path.join(self.pasta, "outro.db")
        with closing(sqlite3.connect(outro)) as con:
            con.execute("CREATE TABLE qualquer (id INTEGER)")
            con.commit()
        self.assertIn("não é um banco do AutoCandidato", cand_db.conferir_backup(outro))

    def test_lista_as_copias_da_mais_nova_para_a_mais_antiga(self):
        primeira = cand_db.fazer_backup()
        os.rename(primeira, primeira.replace("candidaturas_", "candidaturas_0000-"))
        segunda = cand_db.fazer_backup()
        self.assertEqual(cand_db.listar_backups()[0], segunda)
        self.assertEqual(len(cand_db.listar_backups()), 2)


class TestModelosPorTipo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_mensagem_do_whatsapp_por_tipo(self):
        config_mgr._current_config.update(mensagem_whatsapp_operacional="Bom dia! Tenho interesse em {nome_vaga}.")
        perfil = {"seu_nome_completo": "Maria"}
        self.assertEqual(wpp.mensagem_com_curriculo({"nome_vaga": "Estoque", "categoria": "Operacional"}, perfil), "Bom dia! Tenho interesse em Estoque.")
        self.assertIn("Segue meu currículo", wpp.mensagem_com_curriculo({"nome_vaga": "Dev", "categoria": "TI"}, perfil))

    def test_modelo_de_email_por_tipo(self):
        vagas.email_mgr._email_modelos["Modelo Operacional"] = "Olá, tenho interesse em {nome_vaga}. {seu_nome_completo}"
        config_mgr._current_config.update(modelo_email_operacional="Modelo Operacional", carta_sob_medida_automatica=False)
        _, corpo, modelo = vagas.montar_email({"cargo": "Estoque", "categoria": "Operacional"}, {"seu_nome_completo": "Maria"}, "")
        self.assertIn("tenho interesse em Estoque", corpo)
        self.assertIn("Modelo Operacional", modelo)

    def test_carta_usa_o_texto_base_do_tipo(self):
        config_mgr._current_config.update(carta_base_ti="Sou desenvolvedor júnior focado em Python.")
        import modules.curriculo_ia as curriculo_ia
        with mock.patch.object(curriculo_ia.ia, "gerar_json", return_value={"assunto": "A", "corpo": "B"}) as gerar:
            curriculo_ia.gerar_carta_sob_medida("cv", "vaga", {}, "Maria", categoria="TI")
        self.assertIn("Sou desenvolvedor júnior focado em Python.", gerar.call_args.args[0][0]["text"])
        self.assertEqual(gerar.call_args.kwargs["tarefa"], "carta")


class TestModeloPorTarefa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_cada_tarefa_usa_o_seu_modelo(self):
        config_mgr._current_config.update(modelo_triagem="gemini-lite", modelo_carta="gemini-forte")
        self.assertEqual(ia.modelo_da_tarefa("triagem", ia.GEMINI), "gemini-lite")
        self.assertEqual(ia.modelo_da_tarefa("carta", ia.GEMINI), "gemini-forte")
        self.assertIsNone(ia.modelo_da_tarefa(None, ia.GEMINI))

    def test_modelo_de_outro_provedor_e_ignorado(self):
        config_mgr._current_config.update(modelo_triagem="gemini-lite")
        self.assertIsNone(ia.modelo_da_tarefa("triagem", ia.CLAUDE))

    def test_o_modelo_chega_ao_provedor_e_a_chamada_e_contada(self):
        config_mgr._current_config.update(modelo_triagem="gemini-lite")
        with mock.patch.object(ia.gemini, "gerar_json", return_value={"ok": True}) as gerar, mock.patch.object(ia, "provedor", return_value=ia.GEMINI):
            ia.gerar_json([{"text": "x"}], {}, tarefa="triagem")
        self.assertEqual(gerar.call_args.args[4], "gemini-lite")
        self.assertEqual(ia.chamadas_hoje(), 1)


class TestModoAssistido(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, whatsapp_enviar_pelo_whatsapp=True, whatsapp_modo_assistido=True,
                                          nota_minima_envio_automatico=0)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_o_app_nao_envia_e_a_sua_confirmacao_entra_no_funil(self):
        resultado, = vagas.processar_mensagem("Vaga de Vendedor. Currículo pelo WhatsApp (61) 90000-4333", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.VIA_WHATSAPP)
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        vagas.marcar_enviada_por_voce(resultado["id"])
        self.assertEqual(cand_db.obter_vaga_recebida(resultado["id"])["decisao"], vagas.ENVIADA)
        self.assertEqual(cand_db.listar()[0]["destinatario"], "whatsapp:61900004333")


if __name__ == "__main__":
    unittest.main()
