"""5.0.68: as 3 telas do celular que faltavam: Maratona de inscrições, Meus documentos e Treinar entrevista."""
import ast
import os
import re
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_documentos as celular_documentos
import modules.celular_entrevista as celular_entrevista
import modules.celular_maratona as celular_maratona
import modules.celular_menu as celular_menu
import modules.celular_telas as celular
import modules.cofre_documentos as cofre
import modules.diario_busca as diario
import modules.entrevistas as entrevistas
import modules.novas_funcoes_gui as novas_funcoes_gui
import modules.vagas_whatsapp as vagas

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    @staticmethod
    def textos(tela):
        partes = []
        for b in tela["blocos"]:
            partes += [b.get("texto") or "", b.get("rotulo") or ""] + [f"{i['rotulo']} {i['detalhe']}" for i in b.get("itens", [])]
        return "\n".join(partes)

    @staticmethod
    def botoes(tela):
        return [(b["rotulo"], b["acao"]) for b in tela["blocos"] if b["t"] == "botao"]

    @staticmethod
    def opcoes(tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    @staticmethod
    def campo(tela, nome):
        return next(b for b in tela["blocos"] if b["t"] == "campo" and b["nome"] == nome)

    @staticmethod
    def avisos(tela):
        return [(b["texto"], b["ok"]) for b in tela["blocos"] if b["t"] == "aviso"]


class TestMaratona(Base):
    def setUp(self):
        super().setUp()
        celular_maratona._maratona.clear()
        self.addCleanup(celular_maratona._maratona.clear)

    def agir(self, acao, dados=None):
        return celular.agir("maratona", acao, dados or {}, {})

    def vaga(self, cargo, link=None, prazo=""):
        return cand_db.registrar_vaga_recebida(origem="Rainha", cargo=cargo, empresa="Mercado Bom", decisao=vagas.INSCRICAO_LINK, texto=cargo, prazo=prazo,
                                               link=f"https://mercadobom.gupy.io/jobs/{cargo}" if link is None else link)

    def duas_vagas(self):
        amanha = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        return self.vaga("Repositor"), self.vaga("Caixa", prazo=amanha)  # A do prazo vem primeiro

    def anotacoes(self):
        return [a["texto"] for a in cand_db.anotacoes_listar()]

    def test_sem_tarefas_avisa_e_nao_oferece_comecar(self):
        tela = celular.agir("maratona")
        self.assertIn("Nenhuma tarefa de inscrição pelo link", self.textos(tela))
        self.assertEqual([a for _, a in self.botoes(tela)], ["abrir"])

    def test_com_tarefas_diz_quantas_e_so_comeca_quando_toca(self):
        self.duas_vagas()
        tela = celular.agir("maratona")
        self.assertIn("2 inscrição(ões) pelo link", self.textos(tela))
        self.assertEqual(self.botoes(tela), [("🏁 Começar a maratona", "comecar")])
        self.assertEqual(celular_maratona._maratona, {})  # Abrir a tela não começa nada

    def test_comecar_mostra_a_que_vence_primeiro_com_o_site_e_o_link(self):
        repositor, caixa = self.duas_vagas()
        tela = self.agir("comecar")
        self.assertIn("1 de 2: Caixa — Mercado Bom", self.textos(tela))
        self.assertIn("Site: mercadobom.gupy.io", self.textos(tela))
        self.assertEqual([b["url"] for b in tela["blocos"] if b["t"] == "link"], ["https://mercadobom.gupy.io/jobs/Caixa"])
        self.assertEqual([(i["acao"], i["dados"]) for i in self.opcoes(tela)], [("fiz", {"id": caixa}), ("pular", {"id": caixa}), ("nao_deu", {"id": caixa})])

    def test_ja_fiz_poe_a_vaga_nas_candidaturas_e_passa_para_a_proxima(self):
        repositor, caixa = self.duas_vagas()
        self.agir("comecar")
        tela = self.agir("fiz", {"id": caixa})
        self.assertTrue(cand_db.obter_vaga_recebida(caixa)["candidatura_id"])
        self.assertFalse(cand_db.obter_vaga_recebida(repositor)["candidatura_id"])
        self.assertIn("2 de 2: Repositor", self.textos(tela))
        self.assertIn("1 feita(s) · 0 pulada(s) · 0 não deu", self.textos(tela))

    def test_pular_e_nao_deu_nao_marcam_nada_e_o_fim_anota_o_resumo_uma_vez(self):
        repositor, caixa = self.duas_vagas()
        self.agir("comecar")
        self.agir("pular", {"id": caixa})
        tela = self.agir("nao_deu", {"id": repositor})
        self.assertFalse(cand_db.obter_vaga_recebida(caixa)["candidatura_id"] or cand_db.obter_vaga_recebida(repositor)["candidatura_id"])
        resumo = "Maratona: 0 inscrição(ões) em 1 minuto(s) (1 pulada(s), 1 não deu)."
        self.assertIn("Maratona concluída", self.textos(tela))
        self.assertIn(resumo, self.textos(tela))
        self.assertEqual(self.anotacoes(), [resumo])
        self.assertEqual(celular_maratona._maratona, {})
        self.assertIn("2 inscrição(ões) pelo link", self.textos(celular.agir("maratona")))  # As que não foram feitas voltam na próxima

    def test_toque_repetido_ou_de_tela_velha_nao_faz_nada(self):
        repositor, caixa = self.duas_vagas()
        self.agir("comecar")
        self.agir("fiz", {"id": caixa})
        for acao, id_ in (("fiz", caixa), ("pular", caixa), ("nao_deu", 999999), ("fiz", None), ("fiz", str(repositor))):
            tela = self.agir(acao, {"id": id_} if id_ is not None else {})
            self.assertIn("2 de 2: Repositor", self.textos(tela), (acao, id_))
        self.assertFalse(cand_db.obter_vaga_recebida(repositor)["candidatura_id"])
        self.assertEqual({k: celular_maratona._maratona[k] for k in ("feitas", "puladas", "nao_deu", "indice")}, {"feitas": 1, "puladas": 0, "nao_deu": 0, "indice": 1})

    def test_encerrar_no_meio_anota_uma_vez_e_sem_marcar_nada_nao_anota(self):
        repositor, caixa = self.duas_vagas()
        self.agir("comecar")
        self.agir("encerrar")
        self.assertEqual(self.anotacoes(), [])  # Nada marcado: nada para anotar, como no PC
        self.agir("comecar")
        self.agir("fiz", {"id": caixa})
        tela = self.agir("encerrar")
        self.assertIn("Maratona: 1 inscrição(ões) em 1 minuto(s).", self.textos(tela))
        self.assertEqual(len(self.anotacoes()), 1)
        self.agir("encerrar")  # Outro toque no mesmo botão
        self.assertEqual(len(self.anotacoes()), 1)

    def test_acao_de_vaga_sem_maratona_comecada_volta_ao_inicio_sem_marcar_nada(self):
        repositor, caixa = self.duas_vagas()
        for acao in ("fiz", "pular", "nao_deu", "encerrar", "qualquer_coisa"):
            tela = self.agir(acao, {"id": caixa})
            self.assertEqual(self.botoes(tela), [("🏁 Começar a maratona", "comecar")], acao)
        self.assertFalse(cand_db.obter_vaga_recebida(caixa)["candidatura_id"])

    def test_comecar_sem_tarefas_avisa(self):
        tela = self.agir("comecar")
        self.assertEqual(self.avisos(tela), [("Nenhuma tarefa de inscrição pelo link agora.", False)])
        self.assertEqual(celular_maratona._maratona, {})

    def test_link_sem_https_ganha_https_e_link_que_nao_cabe_some_sem_derrubar_a_tela(self):
        sem = self.vaga("Sem", link="vagas.exemplo.com.br/x")
        self.assertEqual([b["url"] for b in self.agir("comecar")["blocos"] if b["t"] == "link"], ["https://vagas.exemplo.com.br/x"])
        with mock.patch.object(celular, "MAX_LINK", 20):
            tela = self.agir("abrir")
        self.assertFalse([b for b in tela["blocos"] if b["t"] == "link"])
        self.assertIn("1 de 1: Sem — Mercado Bom", self.textos(tela))
        self.assertIsNone(celular_maratona._url(""))
        self.assertIsNone(celular_maratona._url(None))

    def test_vaga_que_o_funil_recusa_conta_como_pulada_e_avisa(self):
        repositor, caixa = self.duas_vagas()
        self.agir("comecar")
        with mock.patch.object(vagas, "concluir_tarefa", return_value=(False, "Esta vaga já está no funil de candidaturas.")):
            tela = self.agir("fiz", {"id": caixa})
        self.assertEqual(self.avisos(tela), [("Não marquei: Esta vaga já está no funil de candidaturas.", False)])
        self.assertEqual((celular_maratona._maratona["feitas"], celular_maratona._maratona["puladas"]), (0, 1))

    def test_banco_travado_ao_marcar_fica_na_mesma_vaga(self):
        repositor, caixa = self.duas_vagas()
        self.agir("comecar")
        with mock.patch.object(vagas, "concluir_tarefa", side_effect=sqlite3.OperationalError("database is locked")):
            tela = self.agir("fiz", {"id": caixa})
        self.assertIn("1 de 2: Caixa", self.textos(tela))
        self.assertEqual(self.avisos(tela), [("Não consegui marcar agora. Tente de novo em alguns segundos.", False)])
        self.assertEqual((celular_maratona._maratona["indice"], celular_maratona._maratona["feitas"]), (0, 0))

    def test_diario_travado_nao_perde_o_resumo(self):
        repositor, caixa = self.duas_vagas()
        self.agir("comecar")
        with mock.patch.object(diario, "anotar", side_effect=sqlite3.OperationalError("database is locked")):
            tela = self.agir("pular", {"id": caixa})
            tela = self.agir("pular", {"id": repositor})
        self.assertIn("Maratona: 0 inscrição(ões)", self.textos(tela))
        self.assertEqual(self.avisos(tela), [("Não consegui anotar no diário agora, mas o resumo está aqui.", False)])


class TestDocumentos(Base):
    def setUp(self):
        super().setUp()
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)

    def agir(self, acao, dados=None):
        return celular.agir("documentos", acao, dados or {}, {})

    def arquivo(self, nome):
        caminho = os.path.join(self.pasta.name, nome)
        with open(caminho, "wb") as arquivo:
            arquivo.write(f"%PDF-1.4 {nome}".encode())  # Conteúdo diferente em cada um: o cofre recusa arquivo repetido
        return caminho

    def cadastrar(self, nome="certificado.pdf", categoria="Certificado"):
        caminho = self.arquivo(nome)
        return cofre.adicionar(caminho, categoria), caminho

    def test_sem_documentos_explica_que_o_cadastro_e_no_pc(self):
        tela = celular.agir("documentos")
        self.assertIn("Nenhum documento cadastrado. Cadastre no PC", self.textos(tela))
        self.assertEqual(self.opcoes(tela), [])

    def test_a_lista_confere_cada_arquivo_de_verdade(self):
        bom, _ = self.cadastrar("bom.pdf")
        mudou, caminho_mudou = self.cadastrar("mudou.pdf", "Escolaridade")
        sumiu, caminho_sumiu = self.cadastrar("sumiu.pdf", "Identificação")
        with open(caminho_mudou, "ab") as arquivo:
            arquivo.write(b" versao nova")
        os.remove(caminho_sumiu)
        tela = celular.agir("documentos")
        rotulos = {i["dados"]["id"]: (i["rotulo"], i["detalhe"]) for i in self.opcoes(tela)}
        self.assertEqual(rotulos[bom][0], "✔ bom.pdf")
        self.assertIn("Certificado · atualizado em", rotulos[bom][1])
        self.assertTrue(rotulos[bom][1].endswith("Em dia"))
        self.assertEqual((rotulos[mudou][0], rotulos[sumiu][0]), ("⚠ mudou.pdf", "✘ sumiu.pdf"))
        self.assertTrue(rotulos[mudou][1].endswith(cofre.MUDOU) and rotulos[sumiu][1].endswith(cofre.SEM_ARQUIVO))
        self.assertIn("3 documento(s) · 2 pedindo atenção", self.textos(tela))
        self.assertTrue(re.search(r"atualizado em \d{2}/\d{2}/\d{4}", rotulos[bom][1]))

    def test_nunca_mostra_o_endereco_do_arquivo(self):
        identificador, caminho = self.cadastrar()
        # str(tela) escreve cada barra do Windows em dobro: o nome da pasta temporária (sem barras) é o que se acha de verdade
        pedacos = (caminho, caminho.replace("\\", "\\\\"), self.pasta.name, os.path.basename(self.pasta.name))
        for tela in (celular.agir("documentos"), self.agir("ver", {"id": identificador}), self.agir("pergunta", {"id": identificador}), self.agir("remover", {"id": identificador})):
            for pedaco in pedacos:
                self.assertNotIn(pedaco, str(tela))

    def test_detalhe_mostra_a_situacao_e_confirmar_so_aparece_quando_o_arquivo_mudou(self):
        identificador, caminho = self.cadastrar()
        tela = self.agir("ver", {"id": identificador})
        self.assertIn("Situação: ✔ Em dia", self.textos(tela))
        self.assertEqual([a for _, a in self.botoes(tela)], ["abrir", "pergunta"])
        with open(caminho, "ab") as arquivo:
            arquivo.write(b" outra versao")
        tela = self.agir("ver", {"id": identificador})
        self.assertIn("Situação: ⚠ Arquivo mudou", self.textos(tela))
        self.assertEqual([a for _, a in self.botoes(tela)], ["abrir", "atualizar", "pergunta"])

    def test_confirmar_versao_nova_volta_para_em_dia(self):
        identificador, caminho = self.cadastrar()
        with open(caminho, "ab") as arquivo:
            arquivo.write(b" outra versao")
        tela = self.agir("atualizar", {"id": identificador})
        self.assertEqual(self.avisos(tela), [("✔ Versão nova confirmada.", True)])
        self.assertIn("Situação: ✔ Em dia", self.textos(tela))
        self.assertEqual(cofre.situacao(cand_db.documento_obter(identificador)), cofre.CERTO)

    def test_confirmar_com_o_arquivo_sumido_avisa_sem_derrubar(self):
        identificador, caminho = self.cadastrar()
        os.remove(caminho)
        tela = self.agir("atualizar", {"id": identificador})
        self.assertEqual(self.avisos(tela), [("Arquivo não encontrado.", False)])
        self.assertIn("Situação: ✘ Arquivo não encontrado", self.textos(tela))

    def test_tirar_da_lista_pergunta_primeiro_e_o_arquivo_continua_no_disco(self):
        identificador, caminho = self.cadastrar()
        tela = self.agir("pergunta", {"id": identificador})
        self.assertIsNotNone(cand_db.documento_obter(identificador))  # Perguntar não tira nada
        self.assertEqual([(i["acao"], i["dados"]) for i in self.opcoes(tela)], [("remover", {"id": identificador}), ("ver", {"id": identificador})])
        tela = self.agir("remover", {"id": identificador})
        self.assertIsNone(cand_db.documento_obter(identificador))
        self.assertTrue(os.path.isfile(caminho))
        self.assertIn("saiu da lista. O arquivo continua no computador.", self.textos(tela))

    def test_tirar_duas_vezes_ou_documento_que_nao_existe_nao_da_erro(self):
        identificador, _ = self.cadastrar()
        self.agir("remover", {"id": identificador})
        for acao in ("remover", "ver", "atualizar", "pergunta"):
            self.assertEqual(self.avisos(self.agir(acao, {"id": identificador})), [("Esse documento não está mais na lista.", False)], acao)

    def test_id_estranho_e_recusado(self):
        for ruim in ("1", None, 1.5, True, -1, 10 ** 10, [1], {"a": 1}):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                self.agir("ver", {"id": ruim})

    def test_acao_desconhecida_volta_para_a_lista(self):
        self.cadastrar()
        self.assertEqual([i["acao"] for i in self.opcoes(self.agir("qualquer_coisa", {"id": "lixo"}))], ["ver"])

    def test_com_mais_de_40_mostra_40_e_diz_quantos_ha(self):
        for numero in range(45):
            cand_db.documento_salvar(None, nome=f"doc{numero:02d}.pdf", categoria="Outro", caminho=os.path.join(self.pasta.name, f"nao_existe_{numero}.pdf"), sha256="x", tamanho=1,
                                     atualizado_em=cand_db.agora())
        tela = celular.agir("documentos")
        self.assertEqual(len(self.opcoes(tela)), celular_documentos.MAX_NA_TELA)
        self.assertIn("45 documento(s) · 40 pedindo atenção · mostro os 40 primeiros", self.textos(tela))

    def test_data_em_formato_estranho_nao_derruba(self):
        self.assertEqual([celular_documentos._data(v) for v in ("2026-12-30 14:05:00", "2026-01-02", "", None, "ontem")], ["30/12/2026", "02/01/2026", "", "", "ontem"])


class TestEntrevista(Base):
    def agir(self, acao, dados=None, campos=None):
        return celular.agir("entrevista", acao, dados or {}, campos or {})

    def candidatura(self, empresa="Mercado Bom", vaga="Auxiliar de TI", status=None):
        identificador = cand_db.registrar_candidatura("rh@exemplo.com", assunto=vaga, empresa=empresa, vaga=vaga, texto_vaga="Suporte ao usuário e chamados.")
        if status:
            cand_db.alterar_status(identificador, status, descricao="teste")
        return identificador

    def perguntas(self, identificador):
        return entrevistas.perguntas_para_treinar(cand_db.obter(identificador))

    def test_sem_candidaturas_explica(self):
        tela = celular.agir("entrevista")
        self.assertIn("Nenhuma candidatura com isso", self.textos(tela))
        self.assertEqual(self.opcoes(tela), [])

    def test_a_lista_traz_primeiro_as_com_entrevista_e_a_busca_filtra(self):
        velha = self.candidatura("Alfa", "Analista", status=cand_db.ENTREVISTA)
        nova = self.candidatura("Beta", "Suporte")
        tela = celular.agir("entrevista")
        self.assertEqual([i["dados"]["id"] for i in self.opcoes(tela)], [velha, nova])
        self.assertTrue(self.opcoes(tela)[0]["rotulo"].startswith("🎯 Alfa — Analista"))
        achadas = self.agir("vagas", campos={"busca": "Suporte"})
        self.assertEqual([i["dados"]["id"] for i in self.opcoes(achadas)], [nova])

    def test_treinar_mostra_a_primeira_pergunta_com_o_campo_e_o_botao_de_avaliar(self):
        identificador = self.candidatura()
        tela = self.agir("treinar", {"id": identificador})
        perguntas = self.perguntas(identificador)
        self.assertIn(perguntas[0][0], self.textos(tela))
        self.assertIn(f"Pergunta 1 de {len(perguntas)}", self.textos(tela))
        self.assertEqual(self.campo(tela, "resposta")["valor"], "")
        self.assertIn(("✅ Avaliar a minha resposta", "avaliar"), self.botoes(tela))
        self.assertNotIn(f"💡 {perguntas[0][1]}", self.textos(tela))  # A dica só vem quando você pede

    def test_dica_aparece_so_quando_pedida_e_nao_apaga_o_que_foi_digitado(self):
        identificador = self.candidatura()
        tela = self.agir("dica", {"id": identificador, "n": 0}, {"resposta": "meu começo de resposta"})
        self.assertIn(f"💡 {self.perguntas(identificador)[0][1]}", self.textos(tela))
        self.assertEqual(self.campo(tela, "resposta")["valor"], "meu começo de resposta")
        self.assertEqual([i["acao"] for i in self.opcoes(tela)], ["proxima"])

    def test_proxima_avanca_limpa_a_resposta_e_da_a_volta_no_fim(self):
        identificador = self.candidatura()
        total = len(self.perguntas(identificador))
        tela = self.agir("proxima", {"id": identificador, "n": 0}, {"resposta": "texto antigo"})
        self.assertIn(f"Pergunta 2 de {total}", self.textos(tela))
        self.assertEqual(self.campo(tela, "resposta")["valor"], "")
        tela = self.agir("proxima", {"id": identificador, "n": total - 1})
        self.assertIn(f"Pergunta 1 de {total}", self.textos(tela))

    def test_avaliar_sem_resposta_nao_chama_a_avaliacao(self):
        identificador = self.candidatura()
        with mock.patch.object(entrevistas, "avaliar_resposta") as avaliar:
            for campos in ({}, {"resposta": ""}, {"resposta": "   \n "}):
                tela = self.agir("avaliar", {"id": identificador, "n": 0}, campos)
                self.assertEqual(self.avisos(tela), [("Escreva a sua resposta antes de avaliar (pode ser um resumo do que você falaria).", False)])
        avaliar.assert_not_called()

    def test_avaliar_manda_a_pergunta_a_resposta_e_o_curriculo_e_mostra_o_resultado(self):
        identificador = self.candidatura()
        pergunta = self.perguntas(identificador)[2][0]
        with mock.patch.object(entrevistas, "avaliar_resposta", return_value=("NOTA: 8/10\n\nO QUE FICOU BOM\nClareza", "ia")) as avaliar, \
                mock.patch.object(celular_entrevista, "_curriculo", return_value="meu curriculo"):
            tela = self.agir("avaliar", {"id": identificador, "n": 2}, {"resposta": "Eu resolvi 30 chamados por semana."})
        avaliar.assert_called_once_with(cand_db.obter(identificador), pergunta, "Eu resolvi 30 chamados por semana.", "meu curriculo")
        self.assertIn("NOTA: 8/10", self.textos(tela))
        self.assertEqual(self.campo(tela, "resposta")["valor"], "Eu resolvi 30 chamados por semana.")  # Dá para ajustar e avaliar de novo
        self.assertIn(f"Pergunta 3 de {len(self.perguntas(identificador))}", self.textos(tela))

    def test_sem_ia_usa_o_checklist_de_verdade(self):
        identificador = self.candidatura()
        tela = self.agir("avaliar", {"id": identificador, "n": 0}, {"resposta": "Eu organizei o atendimento e resolvi 20 chamados por semana, sempre registrando o resultado."})
        self.assertIn("AVALIAÇÃO (sem IA)", self.textos(tela))

    def test_falha_inesperada_da_avaliacao_mantem_a_resposta(self):
        identificador = self.candidatura()
        with mock.patch.object(entrevistas, "avaliar_resposta", side_effect=RuntimeError("quebrou")):
            tela = self.agir("avaliar", {"id": identificador, "n": 0}, {"resposta": "minha resposta"})
        self.assertEqual(self.avisos(tela), [("Não consegui avaliar agora. Tente de novo em alguns segundos.", False)])
        self.assertEqual(self.campo(tela, "resposta")["valor"], "minha resposta")

    def test_resposta_enorme_chega_cortada_pela_porta_do_celular(self):
        identificador = self.candidatura()
        with mock.patch.object(entrevistas, "avaliar_resposta", return_value=("ok", "local")) as avaliar:
            self.agir("avaliar", {"id": identificador, "n": 0}, {"resposta": "x" * 20000})
        self.assertLessEqual(len(avaliar.call_args.args[2]), celular.MAX_TEXTO)

    def test_curriculo_com_qualquer_problema_vira_vazio(self):
        import modules.email_manager as email_mgr
        with mock.patch.object(email_mgr, "dados_perfil_por_remetente", side_effect=RuntimeError("sem perfil")):
            self.assertEqual(celular_entrevista._curriculo({"id": 1}), "")

    def test_id_estranho_e_candidatura_que_nao_existe(self):
        for ruim in ("1", None, 1.5, True, -1, 10 ** 10, [1]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                self.agir("treinar", {"id": ruim})
        with self.assertRaises(ValueError):
            self.agir("treinar", {"id": 999999})
        identificador = self.candidatura()
        for ruim in ("0", -1, 1.5, True, None, 10 ** 6):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                self.agir("proxima", {"id": identificador, "n": ruim})


class TestRegistro(Base):
    def test_as_tres_telas_estao_na_lista_do_celular_nos_grupos_do_pc(self):
        ids = [f.ID for f in celular.funcoes()]
        grupos = dict(celular_menu.grupos(ids))
        for novo, grupo in (("entrevista", "Crescer em TI"), ("maratona", "Achar e escolher vagas"), ("documentos", "Acompanhar a sua busca")):
            self.assertIn(novo, grupos[grupo])
        self.assertNotIn(celular_menu.OUTRAS, grupos)

    def test_a_busca_do_celular_acha_cada_uma(self):
        for consulta, titulo in (("maratona", "Maratona de inscrições"), ("documentos", "Meus documentos"), ("treinar entrevista", "Treinar entrevista")):
            self.assertIn(titulo, self.textos(celular.indice(consulta)), consulta)

    def test_cada_uma_abre_pela_porta_do_servidor(self):
        for identificador in ("maratona", "documentos", "entrevista"):
            self.assertTrue(celular.agir(identificador)["blocos"], identificador)

    def test_a_lista_do_pc_diz_que_tambem_esta_no_celular_e_a_busca_acha(self):
        for titulo, consulta in (("🎤 Treinar entrevista", "celular entrevista"), ("🏃 Maratona de inscrições", "celular maratona"), ("📁 Meus documentos", "celular documentos")):
            achadas = [f for _, _, funcoes in novas_funcoes_gui.GRUPOS for f in funcoes if f[0] == titulo]
            self.assertEqual(len(achadas), 1, titulo)
            self.assertIn("Também no celular desde a 5.0.68", achadas[0][1])
            self.assertTrue(novas_funcoes_gui.casa(consulta, novas_funcoes_gui._chave(" ".join((achadas[0][0], achadas[0][1], achadas[0][3])))), consulta)


class TestArquitetura(unittest.TestCase):
    NOMES = ("celular_maratona", "celular_documentos", "celular_entrevista")

    def codigo(self, nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            return arquivo.read()

    def imports(self, nome):
        nomes = set()
        for no in ast.walk(ast.parse(self.codigo(nome))):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(no.module)
        return nomes

    def test_sem_janela_sem_internet_e_sem_falar_direto_com_a_ia(self):
        for nome in self.NOMES:
            usados = self.imports(nome)
            self.assertEqual([i for i in usados if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [], nome)
            self.assertEqual([i for i in usados if i.startswith(("urllib", "requests", "http", "socket", "selenium", "webbrowser", "os", "subprocess"))], [], nome)
            self.assertEqual(usados & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set(), nome)  # A avaliação passa por entrevistas

    def test_o_celular_so_le_o_arquivo_pelo_cofre_e_nao_abre_nem_apaga_arquivo(self):
        codigo = self.codigo("celular_documentos")
        self.assertNotRegex(codigo, r"os\.(startfile|remove|unlink|rename)|shutil|open\(")

    def test_arquivos_novos_sem_dado_pessoal_nem_segredo(self):
        proibidos = (r"AIza[0-9A-Za-z_-]{20,}", r"sk-ant-[0-9A-Za-z_-]{10,}", r"gh[pousr]_[0-9A-Za-z]{20,}", r"(?i)\b[cd]:\\\\?users\\", r"\(?\b61\)?\s?9\d{4}-?\d{4}\b",
                     r"[\w.+-]+@[\w-]+\.[\w.-]+")
        for nome in self.NOMES:
            for padrao in proibidos:
                self.assertIsNone(re.search(padrao, self.codigo(nome)), f"{padrao} em {nome}")


if __name__ == "__main__":
    unittest.main()
