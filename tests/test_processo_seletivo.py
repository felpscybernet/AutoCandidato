"""Etapas do processo seletivo, diário das entrevistas e comparação de propostas."""
import tkinter
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

import apoio
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.entrevistas as entrevistas
import modules.ia_cliente as ia
import modules.processo_gui as processo_gui
import modules.processo_seletivo as processo
import modules.proximas_acoes as proximas_acoes

MOMENTO = datetime(2026, 11, 3, 10, 0)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.id = cand_db.registrar_candidatura("rh@empresa.com.br", vaga="Suporte Técnico", empresa="Empresa Boa",
                                                texto_vaga="Suporte Técnico. Salário R$ 2.000,00 + vale-transporte. CLT. Presencial. Segunda a sexta.")

    def tearDown(self):
        self.ambiente.encerrar()


class TestEtapas(Base):
    def test_modelo_cria_as_etapas_em_ordem(self):
        self.assertTrue(processo.iniciar(self.id, "TI"))
        self.assertEqual([e["nome"] for e in processo.etapas(self.id)], list(processo.MODELOS["TI"]))
        self.assertEqual(processo.proxima(self.id)["nome"], "Entrevista com RH")

    def test_modelo_nao_mexe_em_processo_que_ja_tem_etapas(self):
        processo.adicionar(self.id, "Prova de Excel")
        self.assertFalse(processo.iniciar(self.id, "Completo"))
        self.assertEqual([e["nome"] for e in processo.etapas(self.id)], ["Prova de Excel"])

    def test_candidatura_antiga_continua_sem_etapas(self):
        self.assertEqual(processo.etapas(self.id), [])
        self.assertIsNone(processo.proxima(self.id))
        self.assertEqual(cand_db.obter(self.id)["status"], cand_db.ENVIADO)

    def test_etapa_personalizada_precisa_de_nome(self):
        with self.assertRaises(ValueError):
            processo.adicionar(self.id, "   ")

    def test_reordenar(self):
        processo.iniciar(self.id, "Simples")
        primeira, segunda = processo.etapas(self.id)
        processo.mover(segunda["id"], self.id, -1)
        self.assertEqual([e["nome"] for e in processo.etapas(self.id)], ["Proposta", "Entrevista com RH"])
        processo.mover(segunda["id"], self.id, -1)  # Já é a primeira: não muda
        self.assertEqual([e["id"] for e in processo.etapas(self.id)], [segunda["id"], primeira["id"]])

    def test_etapa_cancelada_sai_da_proxima(self):
        processo.iniciar(self.id, "Simples")
        primeira, segunda = processo.etapas(self.id)
        processo.mudar_situacao(primeira["id"], processo.CANCELADA)
        self.assertEqual(processo.proxima(self.id)["id"], segunda["id"])

    def test_concluir_entrevista_avanca_o_funil(self):
        processo.iniciar(self.id, "Simples")
        processo.mudar_situacao(processo.etapas(self.id)[0]["id"], processo.CONCLUIDA, MOMENTO)
        self.assertEqual(cand_db.obter(self.id)["status"], cand_db.ENTREVISTA)
        self.assertEqual(processo.etapas(self.id)[0]["concluida_em"], "2026-11-03")

    def test_concluir_proposta_vira_oferta(self):
        processo.adicionar(self.id, "Proposta")
        processo.mudar_situacao(processo.etapas(self.id)[0]["id"], processo.CONCLUIDA)
        self.assertEqual(cand_db.obter(self.id)["status"], cand_db.OFERTA)

    def test_funil_nunca_volta_atras(self):
        cand_db.alterar_status(self.id, cand_db.OFERTA)
        processo.adicionar(self.id, "Entrevista final")
        processo.mudar_situacao(processo.etapas(self.id)[0]["id"], processo.CONCLUIDA)
        self.assertEqual(cand_db.obter(self.id)["status"], cand_db.OFERTA)

    def test_historico_ganha_linha_e_nao_perde_nada(self):
        antes = len(cand_db.eventos(self.id))
        processo.adicionar(self.id, "Prova")
        processo.mudar_situacao(processo.etapas(self.id)[0]["id"], processo.ANDAMENTO)
        self.assertEqual(len(cand_db.eventos(self.id)), antes + 1)

    def test_excluir_candidatura_leva_as_etapas(self):
        processo.iniciar(self.id, "Simples")
        cand_db.excluir(self.id)
        self.assertEqual(processo.etapas(self.id), [])

    def test_data_da_etapa(self):
        self.assertEqual(processo.data_da_etapa("05/11/2026"), "2026-11-05")
        self.assertEqual(processo.data_da_etapa(""), "")
        with self.assertRaises(ValueError):
            processo.data_da_etapa("sem data")

    def test_feito_em_o_que_fazer_hoje_conclui_a_etapa(self):
        etapa = processo.adicionar(self.id, "Entrevista com gestor", "2026-11-04")
        prova = processo.adicionar(self.id, "Prova de Excel", "2026-11-06")
        for tipo, etapa_id in ((proximas_acoes.ETAPA, etapa), (proximas_acoes.PROVA, prova)):  # A prova tem a linha dela, 'Fazer a atividade'
            acao = next(a for a in proximas_acoes.listar(MOMENTO) if a["tipo"] == tipo)
            proximas_acoes.concluir(acao)
            self.assertEqual(cand_db.etapa_obter(etapa_id)["situacao"], processo.CONCLUIDA)

    def test_etapa_chegando_entra_em_o_que_fazer_hoje(self):
        etapa = processo.adicionar(self.id, "Entrevista com gestor", "2026-11-04")
        distante = processo.adicionar(self.id, "Final", "2026-12-20")
        prova = processo.adicionar(self.id, "Prova de Excel", "2026-11-20")
        acoes = proximas_acoes.listar(MOMENTO)
        self.assertEqual([a["detalhe"] for a in acoes if a["tipo"] == proximas_acoes.ETAPA], ["Entrevista com gestor"])
        # A prova aparece desde já, com quanto falta, e não repete como etapa comum
        self.assertEqual([a["detalhe"] for a in acoes if a["tipo"] == proximas_acoes.PROVA], ["Prova de Excel: faltam 17 dias"])
        processo.mudar_situacao(etapa, processo.CONCLUIDA)
        processo.mudar_situacao(prova, processo.CONCLUIDA)
        self.assertFalse(any(a["tipo"] in (proximas_acoes.ETAPA, proximas_acoes.PROVA) for a in proximas_acoes.listar(MOMENTO)))
        self.assertTrue(cand_db.etapa_obter(distante))


class TestDiario(Base):
    def test_precisa_de_alguma_anotacao(self):
        with self.assertRaises(ValueError):
            processo.registrar_entrevista(self.id, entrevistador=" ", notas="")

    def test_notas_incompletas_sao_aceitas(self):
        diario_id = processo.registrar_entrevista(self.id, salario="R$ 2.200", retorno_ate="")
        self.assertEqual(cand_db.diario_obter(diario_id)["salario"], "R$ 2.200")

    def test_data_de_retorno_invalida_explica(self):
        with self.assertRaises(ValueError):
            processo.registrar_entrevista(self.id, notas="ok", retorno_ate="semana que vem talvez")

    def test_duas_entrevistas_na_mesma_candidatura(self):
        processo.registrar_entrevista(self.id, notas="RH")
        processo.registrar_entrevista(self.id, notas="Gestor")
        self.assertEqual([d["notas"] for d in cand_db.diarios_da_candidatura(self.id)], ["Gestor", "RH"])

    def test_editar_nao_cria_outro(self):
        diario_id = processo.registrar_entrevista(self.id, notas="primeira")
        processo.registrar_entrevista(self.id, diario_id=diario_id, notas="corrigida")
        self.assertEqual([d["notas"] for d in cand_db.diarios_da_candidatura(self.id)], ["corrigida"])

    def test_dificuldade_vira_pergunta_no_treino(self):
        processo.registrar_entrevista(self.id, perguntas="- Como você configura um roteador?", dificuldades="Explicar o que é DNS\nExplicar o que é DNS")
        perguntas = [p for p, _ in entrevistas.perguntas_para_treinar(cand_db.obter(self.id))]
        self.assertEqual(perguntas[:2], ["Como você configura um roteador?", "Explicar o que é DNS"])
        self.assertIn("Fale um pouco sobre você.", perguntas)

    def test_temas_para_estudar_somam_as_entrevistas(self):
        outra = cand_db.registrar_candidatura("b@b.com", vaga="Analista")
        processo.registrar_entrevista(self.id, dificuldades="Tive dificuldade com SQL e redes")
        processo.registrar_entrevista(outra, dificuldades="SQL de novo")
        self.assertEqual(processo.temas_para_estudar()[0], ("sql", 2))

    def test_resumo_separa_o_que_voce_anotou_do_que_a_ia_sugere(self):
        texto = processo.formatar_resumo({"o_que_aconteceu": ["Falaram de escala 6x1"], "proximos_passos": [], "sugestoes": ["Treine DNS"]})
        self.assertLess(texto.index("O QUE VOCÊ ANOTOU"), texto.index("SUGESTÕES DA IA (não são fatos)"))
        self.assertNotIn("PRÓXIMOS PASSOS", texto)

    def test_organizar_guarda_o_resumo_e_nao_inventa_no_prompt(self):
        diario_id = processo.registrar_entrevista(self.id, notas="Foi bem, falaram em 2.300")
        with mock.patch.object(ia, "gerar_json", return_value={"o_que_aconteceu": ["Falaram em 2.300"], "proximos_passos": [], "sugestoes": []}) as gerar:
            processo.organizar_notas(cand_db.obter(self.id), cand_db.diario_obter(diario_id))
        self.assertIn("nada de completar", gerar.call_args.args[0][0]["text"])
        self.assertIn("Falaram em 2.300", cand_db.diario_obter(diario_id)["resumo"])

    def test_entrevista_feita_sem_anotacao_vira_acao_ate_anotar(self):
        entrevista = cand_db.agendar_entrevista(self.id, MOMENTO - timedelta(days=1), status=cand_db.ENTREVISTA_REALIZADA)
        self.assertTrue(any(a["tipo"] == proximas_acoes.ANOTAR for a in proximas_acoes.listar(MOMENTO)))
        processo.registrar_entrevista(self.id, entrevista_id=entrevista, notas="ok")
        self.assertFalse(any(a["tipo"] == proximas_acoes.ANOTAR for a in proximas_acoes.listar(MOMENTO)))

    def test_retorno_prometido_que_passou_vira_acao(self):
        processo.registrar_entrevista(self.id, notas="ok", retorno_ate="01/11/2026")
        acao = next(a for a in proximas_acoes.listar(MOMENTO) if a["tipo"] == proximas_acoes.COBRAR)
        self.assertIn("01/11", acao["detalhe"])
        cand_db.alterar_status(self.id, cand_db.RECUSADO)
        self.assertFalse(any(a["tipo"] == proximas_acoes.COBRAR for a in proximas_acoes.listar(MOMENTO)))


class TestPropostas(Base):
    def test_ler_valor(self):
        for texto, valor in (("R$ 2.500,00", 2500.0), ("2500", 2500.0), ("2.500", 2500.0), ("1621,50", 1621.5), ("", None)):
            self.assertEqual(processo.ler_valor(texto), valor, texto)

    def test_faixa_ou_texto_invalido_explica(self):
        for texto in ("2.000 a 3.000", "a combinar"):
            with self.assertRaises(ValueError):
                processo.ler_valor(texto)

    def test_proposta_precisa_de_empresa(self):
        with self.assertRaises(ValueError):
            processo.registrar_proposta(empresa=" ")

    def test_campos_vem_do_anuncio(self):
        dados = processo.dados_do_anuncio(cand_db.obter(self.id))
        self.assertEqual((dados["empresa"], dados["cargo"], dados["contrato"]), ("Empresa Boa", "Suporte Técnico", "CLT"))
        self.assertIn("2.000,00", dados["salario"])

    def test_comparar_lado_a_lado_com_dados_incompletos(self):
        processo.registrar_proposta(empresa="A", salario="2.500,00", beneficios="VT", jornada="44h")
        processo.registrar_proposta(empresa="B", modalidade="Híbrida")
        propostas = cand_db.propostas_listar()
        linhas = dict(processo.comparar(propostas))
        self.assertEqual(linhas["Empresa"], ["B", "A"])
        self.assertEqual(linhas["Salário bruto (informado pela empresa)"], ["Não informado", "R$ 2.500,00"])
        self.assertEqual(linhas["Modalidade"], ["Híbrida", "Não informado"])

    def test_nao_ha_nota_nem_recomendacao(self):
        self.assertFalse(hasattr(processo, "melhor_proposta"))
        fonte = " ".join(r for _, r in processo.LINHAS_DA_COMPARACAO)
        self.assertNotIn("Líquido", fonte)
        self.assertNotIn("Nota", fonte)

    def test_pergunta_o_que_faltou(self):
        proposta = cand_db.propostas_listar()[0] if False else {"empresa": "A", "salario_bruto": 2000.0, "beneficios": "VT", "jornada": "", "escala": "", "modalidade": "", "endereco": "", "contrato": "CLT", "experiencia": ""}
        perguntas = processo.perguntas_que_faltam(proposta)
        self.assertIn("Qual é a jornada de trabalho?", perguntas)
        self.assertNotIn("Qual é o salário bruto?", perguntas)
        rascunho = processo.rascunho_de_resposta(proposta, "Maria Silva")
        self.assertIn("Qual é a jornada", rascunho)
        self.assertTrue(rascunho.endswith("Maria Silva"))
        self.assertNotIn("aceito", rascunho.lower())

    def test_proposta_com_prazo_entra_em_o_que_fazer_hoje(self):
        processo.registrar_proposta(candidatura_id=self.id, empresa="Empresa Boa", responder_ate="04/11/2026")
        acao = next(a for a in proximas_acoes.listar(MOMENTO) if a["tipo"] == proximas_acoes.PROPOSTA)
        self.assertEqual(acao["candidatura_id"], self.id)

    def test_excluir_candidatura_mantem_a_proposta(self):
        processo.registrar_proposta(candidatura_id=self.id, empresa="Empresa Boa")
        cand_db.excluir(self.id)
        self.assertEqual(cand_db.propostas_listar()[0]["candidatura_id"], None)


class TestTelas(Base):
    def setUp(self):
        super().setUp()
        self.root = tkinter.Tk()
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()
        super().tearDown()

    def test_etapas_pela_tela(self):
        refs = processo_gui.abrir(self.root, self.id, modal=False)
        refs["modelo"].set("TI")
        refs["usar_modelo"]()
        self.assertEqual(len(refs["tabela_etapas"].get_children()), len(processo.MODELOS["TI"]))
        refs["nova_etapa"].set("Prova de inglês")
        refs["adicionar_etapa"]()
        ultima = refs["tabela_etapas"].get_children()[-1]
        self.assertEqual(refs["tabela_etapas"].item(ultima, "values")[0], "Prova de inglês")
        refs["tabela_etapas"].selection_set(ultima)
        refs["mudar_etapa"](processo.CONCLUIDA)
        self.assertEqual(processo.etapas(self.id)[-1]["situacao"], processo.CONCLUIDA)

    def test_diario_pela_tela(self):
        refs = processo_gui.abrir(self.root, self.id, aba="Diário da entrevista", modal=False)
        self.assertFalse(refs["salvar_diario"]())
        refs["diario_entrevistador"].set("Ana do RH")
        refs["diario_retorno"].set("10/11/2026")
        self.assertTrue(refs["salvar_diario"]())
        salvo = cand_db.diarios_da_candidatura(self.id)[0]
        self.assertEqual((salvo["entrevistador"], salvo["retorno_ate"]), ("Ana do RH", "2026-11-10"))
        self.assertTrue(refs["salvar_diario"]())  # Salvar de novo edita, não duplica
        self.assertEqual(len(cand_db.diarios_da_candidatura(self.id)), 1)

    def test_proposta_pela_tela_vem_do_anuncio_e_vira_oferta(self):
        refs = processo_gui.abrir(self.root, self.id, aba="Proposta", modal=False)
        self.assertEqual(refs["proposta_campos"]["empresa"].get(), "Empresa Boa")
        refs["proposta_campos"]["salario"].set("2.300,00")
        self.assertTrue(refs["salvar_proposta"]())
        self.assertEqual(cand_db.propostas_listar()[0]["salario_bruto"], 2300.0)
        self.assertEqual(cand_db.obter(self.id)["status"], cand_db.OFERTA)

    def test_comparacao_sem_propostas_explica(self):
        self.assertIsNone(processo_gui.abrir_comparacao(self.root, modal=False)["tabela"])

    def test_comparacao_mostra_uma_coluna_por_proposta(self):
        processo.registrar_proposta(empresa="A", salario="2.500,00")
        processo.registrar_proposta(empresa="B")
        refs = processo_gui.abrir_comparacao(self.root, modal=False)
        self.assertEqual(len(refs["tabela"]["columns"]), 3)
        self.assertIn("Olá! Muito obrigado", refs["texto"].get("1.0", "end"))


if __name__ == "__main__":
    unittest.main()
