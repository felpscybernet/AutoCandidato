"""Análises da busca, distância até a vaga, teste do currículo, qualidade da mensagem, documentos e revisão em lote."""
import os
import smtplib
import tkinter
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

import apoio
from apoio import AmbienteDeTeste

import modules.analise_curriculo as analise_curriculo
import modules.analise_da_busca as analise
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.central_gui as central_gui
import modules.cofre_documentos as cofre
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr
import modules.curriculo_por_vaga as curriculo_por_vaga
import modules.documentos as documentos
import modules.email_manager as email_mgr
import modules.logistica_vaga as logistica
import modules.painel_da_busca as painel
import modules.prazos_vaga as prazos
import modules.prioridade_vagas as prioridade
import modules.qualidade_mensagem as qualidade
import modules.revisao_gui as revisao_gui
import modules.vagas_whatsapp as vagas
import modules.whatsapp_gui as whatsapp_gui


def _candidaturas(quantas, status=cand_db.ENVIADO, **campos):
    ids = []
    for i in range(quantas):
        ids.append(cand_db.registrar_candidatura(f"rh{i}{campos.get('vaga', '')}@a{quantas}.com".replace(" ", ""), **campos))
        if status != cand_db.ENVIADO:
            cand_db.alterar_status(ids[-1], status)
    return ids

def _vaga(**campos):
    padrao = dict(cargo="Auxiliar Administrativo", empresa="Loja Boa", email="rh@loja.com", texto="Vaga de auxiliar administrativo na Loja Boa, enviar currículo para rh@loja.com",
                  decisao=vagas.AGUARDANDO, motivo="Revise", prioridade=50)
    return cand_db.registrar_vaga_recebida(**{**padrao, **campos})


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()


class TestPadroes(Base):
    def test_grupo_pequeno_nao_entra(self):
        _candidaturas(4, status=cand_db.RESPONDEU, vaga="Suporte")
        self.assertEqual(analise.padroes()["Cargo"], [])
        self.assertIn("Ainda é cedo", analise.texto_dos_padroes()[0])

    def test_taxa_por_cargo_junta_variacoes_do_nome(self):
        _candidaturas(3, status=cand_db.RESPONDEU, vaga="Suporte Técnico Jr - Asa Sul")
        _candidaturas(2, vaga="Suporte Técnico")
        nome, envios, respostas, _ = analise.padroes()["Cargo"][0]
        self.assertEqual((nome, envios, respostas), ("Suporte técnico", 5, 3))

    def test_importadas_e_nao_entregues_ficam_de_fora(self):
        for i in range(6):
            cand_db.registrar_candidatura(f"x{i}@b.com", vaga="Caixa", origem="Importado do histórico")
        _candidaturas(5, status=cand_db.NAO_ENTREGUE, vaga="Caixa")
        self.assertEqual(analise.padroes()["Cargo"], [])

    def test_melhor_taxa_vem_primeiro(self):
        _candidaturas(5, vaga="Caixa")
        _candidaturas(5, status=cand_db.ENTREVISTA, vaga="Suporte")
        linhas = analise.padroes()["Cargo"]
        self.assertEqual(linhas[0][0], "Suporte")
        self.assertEqual(linhas[0][3], 5)

    def test_regiao_vem_da_vaga(self):
        for candidatura in _candidaturas(5, vaga="Caixa"):
            _vaga(candidatura_id=candidatura, local="Taguatinga - DF", decisao=vagas.ENVIADA)
        self.assertEqual(analise.padroes()["Região"][0][0], "Taguatinga")


class TestRecusas(Base):
    def test_sem_recusa(self):
        self.assertEqual(analise.texto_das_recusas(), ["Nenhuma recusa registrada."])

    def test_motivos_e_o_que_faltou(self):
        candidatura = cand_db.registrar_candidatura("a@b.com", vaga="Analista", texto_vaga="Precisa de Excel avançado e SQL.")
        cand_db.registrar_resposta(candidatura, "m1", cand_db.agora(), "rh@b.com", "Retorno", cand_db.RECUSADO, motivo_recusa="Falta de experiência")
        with mock.patch.object(vagas, "_texto_curriculo", return_value="Python"):
            dados = analise.recusas()
        self.assertEqual(dados["motivos"], {"Falta de experiência": 1})
        self.assertEqual(dict(dados["faltou"]), {"excel": 1, "sql": 1})
        self.assertEqual(dados["por_tipo"]["Sem tipo"]["Falta de experiência"], 1)


class TestVagaQueVoltaSempre(Base):
    def test_avisa_depois_de_varias_repeticoes(self):
        for _ in range(analise.REPETICOES_DE_FANTASMA):
            _vaga(cargo="Vendedor", empresa="Mega Lojas")
        self.assertIn("4 vezes", analise.aviso_de_vaga_fantasma({"cargo": "Vendedor", "empresa": "Mega Lojas"}))

    def test_pouca_repeticao_nao_avisa(self):
        _vaga(cargo="Vendedor", empresa="Mega Lojas")
        self.assertEqual(analise.aviso_de_vaga_fantasma({"cargo": "Vendedor", "empresa": "Mega Lojas"}), "")

    def test_confidencial_nao_conta(self):
        for _ in range(6):
            _vaga(cargo="Vendedor", empresa="Confidencial")
        self.assertEqual(analise.aviso_de_vaga_fantasma({"cargo": "Vendedor", "empresa": "Confidencial"}), "")


class TestAgencia(Base):
    def test_pelo_texto(self):
        self.assertTrue(analise.parece_agencia({"texto": "Oportunidade pelo CIEE para estudantes."}))

    def test_tarefa_de_vaga_de_rh_nao_e_agencia(self):  # Textos reais de 31/10/2026
        for texto in ("PRINCIPAIS ATIVIDADES: Apoiar os processos de Recrutamento e Seleção; Realizar entrevistas", "Nossa equipe de Recrutamento e Seleção está dedicada a oferecer a melhor experiência"):
            self.assertFalse(analise.parece_agencia({"texto": texto}), texto)

    def test_mesmo_contato_para_varias_empresas(self):
        for empresa in ("A", "B", "C"):
            _vaga(empresa=empresa, email="rh@agencia.com")
        self.assertTrue(analise.parece_agencia({"email": "rh@agencia.com", "texto": ""}))
        self.assertFalse(analise.parece_agencia({"email": "outro@empresa.com", "texto": "Vaga direta."}))


class TestMapaEMetas(Base):
    def test_mapa_conta_vagas_e_candidaturas_por_lugar(self):
        candidatura = cand_db.registrar_candidatura("a@b.com", vaga="Caixa")
        cand_db.agendar_entrevista(candidatura, datetime.now() + timedelta(days=1))
        _vaga(local="Ceilândia, DF", candidatura_id=candidatura)
        _vaga(local="Ceilandia - DF")
        _vaga(local="Gama")
        self.assertEqual(analise.mapa()[0], ("Ceilândia", 2, 1, 1))

    def test_semanas_contam_candidaturas_e_entrevistas(self):
        candidatura = cand_db.registrar_candidatura("a@b.com", vaga="Caixa")
        cand_db.agendar_entrevista(candidatura, datetime.now() + timedelta(days=2))
        ultima = analise.semanas()[-1]
        self.assertEqual(ultima[1:], (1, 1))
        self.assertEqual(len(analise.semanas()), 8)

    def test_impacto_diz_que_o_tempo_e_estimativa(self):
        cand_db.registrar_candidatura("a@b.com", vaga="Caixa")
        _vaga()
        self.assertEqual(analise.impacto()["horas"], round((analise.MINUTOS_POR_CANDIDATURA + analise.MINUTOS_POR_VAGA_LIDA) / 60, 1))
        self.assertIn("estimativa", analise.texto_do_impacto()[1])

    def test_painel_inteiro_abre_vazio(self):
        texto = painel.resumo()
        for titulo in ("METAS", "O QUE ESTÁ DANDO RESULTADO", "RECUSAS", "O QUE O APP JÁ FEZ"):
            self.assertIn(titulo, texto)

    def test_relatorio_em_pdf(self):
        caminho = os.path.join(self.ambiente.pasta.name, "busca.pdf")
        painel.gerar_pdf(caminho)
        self.assertGreater(os.path.getsize(caminho), 500)
        self.assertIn("Minha busca", "\n".join(analise_curriculo.ler_pdf(caminho)))


class TestLogistica(unittest.TestCase):
    CFG = {"minha_regiao": "Ceilândia", "tempo_maximo_deslocamento_min": 90}

    def test_mesma_regiao_e_perto(self):
        self.assertEqual(logistica.estimar({"local": "Taguatinga, DF"}, self.CFG)["rotulo"], "Perto (cerca de 40 min)")

    def test_plano_piloto_e_medio(self):
        self.assertEqual(logistica.rotulo({"endereco": "SIG Quadra 4", "local": "Asa Norte"}, self.CFG), "Médio (cerca de 1h)")

    def test_entorno_longe_passa_do_maximo(self):
        estimativa = logistica.estimar({"local": "Formosa - GO"}, self.CFG)
        self.assertTrue(estimativa["longe"])
        self.assertEqual(estimativa["rotulo"], "Longe (cerca de 1h50)")

    def test_cidade_do_anuncio_vale_mais_que_brasilia(self):
        self.assertEqual(logistica.zona("Brasília/DF, unidade de Sobradinho"), logistica.NORTE)
        self.assertEqual(logistica.zona("Brasília"), logistica.PLANO)

    def test_cidade_no_texto_vale_mais_que_brasilia_no_local(self):
        self.assertEqual(logistica.estimar({"local": "Brasília, Distrito Federal", "texto": "Trabalho presencial na loja de Taguatinga"}, self.CFG)["minutos"], logistica.MESMA_ZONA)

    def test_entorno_sul_nao_e_o_gama(self):
        self.assertEqual(logistica.zona("Novo Gama - GO"), logistica.ENTORNO_SUL)
        self.assertEqual(logistica.zona("Gama, DF"), logistica.SUL)
        self.assertEqual(logistica.estimar({"local": "Asa Norte"}, {"minha_regiao": "Luziania", "tempo_maximo_deslocamento_min": 90})["rotulo"], "Longe (cerca de 1h40)")
        self.assertEqual(logistica.estimar({"local": "Valparaíso de Goiás"}, {"minha_regiao": "Luziania", "tempo_maximo_deslocamento_min": 90})["rotulo"], "Perto (cerca de 40 min)")

    def test_planaltina_de_goias_nao_confunde_gama(self):
        self.assertEqual(logistica.zona("Planaltina de Goiás"), logistica.NORTE)

    def test_sem_saber_nao_inventa(self):
        self.assertIsNone(logistica.estimar({"local": "Taguatinga"}, {"minha_regiao": ""}))
        self.assertIsNone(logistica.estimar({"local": "São Paulo"}, self.CFG))
        self.assertEqual(logistica.rotulo({}, self.CFG), "—")

    def test_trabalho_remoto_nao_tem_distancia(self):
        self.assertIsNone(logistica.estimar({"local": "Gama", "texto": "Vaga em home office para todo o Brasil"}, self.CFG))

    def test_todas_as_regioes_tem_tempo(self):
        for casa in logistica.ZONAS:
            for destino in logistica.ZONAS:
                self.assertTrue(casa == destino or frozenset((casa, destino)) in logistica.TEMPOS)

    def test_longe_perde_pontos_mas_nao_some(self):
        cfg = {**self.CFG, "penalidade_distancia": -10}
        perto, _ = prioridade.calcular({"local": "Ceilândia"}, 50, cfg)
        longe, fatores = prioridade.calcular({"local": "Formosa"}, 50, cfg)
        self.assertEqual(perto - longe, 10)
        self.assertIn("longe de casa -10", fatores)


class TestTesteDoCurriculo(Base):
    TEXTO = ("Tiago Lima\ntiago@gmail.com\n(61) 99999-8888\n\nExperiência\nSuporte técnico em escola por dois anos, com atendimento a usuários e manutenção de computadores.\n\n"
             "Formação\nSistemas de Informação, cursando.\n\nHabilidades\nPython, SQL e atendimento ao público, com boa comunicação e organização.\n")

    def _pdf(self, texto, nome="cv.pdf"):
        caminho = os.path.join(self.ambiente.pasta.name, nome)
        documentos.escrever_pdf(caminho, [("texto", linha) for linha in texto.splitlines() if linha], "CV")
        return caminho

    def _situacao(self, achados, item):
        return next(s for s, i, _ in achados if i == item)

    def test_curriculo_bom_passa(self):
        achados = analise_curriculo.analisar(self._pdf(self.TEXTO))
        self.assertEqual(analise_curriculo.problemas(achados), [])
        self.assertEqual(self._situacao(achados, "Seções"), analise_curriculo.OK)
        self.assertEqual(self._situacao(achados, "Contato"), analise_curriculo.OK)

    def test_arquivo_ausente(self):
        self.assertEqual(analise_curriculo.analisar("nao_existe.pdf")[0][0], analise_curriculo.PROBLEMA)

    def test_pdf_sem_texto_e_problema(self):
        caminho = os.path.join(self.ambiente.pasta.name, "imagem.pdf")
        with open(caminho, "wb") as arquivo:
            arquivo.write(b"%PDF-1.4 corrompido")
        achados = analise_curriculo.analisar(caminho)
        self.assertIn("Texto selecionável", analise_curriculo.problemas(achados)[0])

    def test_sem_telefone_e_problema(self):
        achados = analise_curriculo.analisar(self._pdf(self.TEXTO.replace("(61) 99999-8888\n", "")))
        self.assertIn("Contato", analise_curriculo.problemas(achados)[0])

    def test_titulo_que_nao_e_reconhecido_avisa(self):
        achados = analise_curriculo.analisar(self._pdf(self.TEXTO.replace("Formação\n", "Meus estudos\n")))
        self.assertEqual(self._situacao(achados, "Seções"), analise_curriculo.ATENCAO)

    def test_linha_repetida_avisa(self):
        linha = "Suporte técnico em escola por dois anos, com atendimento a usuários e manutenção de computadores.\n"
        achados = analise_curriculo.analisar(self._pdf(self.TEXTO + linha))
        self.assertEqual(self._situacao(achados, "Repetição"), analise_curriculo.ATENCAO)

    def test_palavras_da_vaga_que_faltam(self):
        achados = analise_curriculo.analisar(self._pdf(self.TEXTO), ["excel", "power bi"])
        self.assertIn("excel, power bi", next(d for _, i, d in achados if i == "Palavras da vaga"))

    def test_o_texto_nao_promete_aprovacao(self):
        self.assertIn("Não existe aprovação garantida", analise_curriculo.texto([]))

    def test_curriculo_gerado_sem_texto_nao_sai(self):
        config_mgr._current_config["curriculo_por_vaga_ativo"] = True
        with mock.patch.object(curriculo_por_vaga, "gerar_pdf", return_value="novo.pdf"), mock.patch.object(analise_curriculo, "ler_pdf", return_value=[""]):
            dados = curriculo_por_vaga.aplicar({"curriculo_path": "original.pdf"}, {}, "texto")
        self.assertEqual(dados["curriculo_path"], "original.pdf")


class TestQualidadeDaMensagem(unittest.TestCase):
    BOA = ("Olá! Tenho interesse na vaga de auxiliar administrativo. Estudo Sistemas de Informação, tenho experiência com atendimento ao público e organização de documentos, "
           "e gostaria de contribuir com a equipe. Segue o meu currículo em anexo. Fico à disposição para uma entrevista. Obrigado!")

    def test_mensagem_boa_nao_recebe_sugestao(self):
        self.assertEqual(qualidade.avaliar(self.BOA, "email"), [])

    def test_longa_para_o_whatsapp(self):
        self.assertTrue(any("longa" in s for s in qualidade.avaliar(self.BOA * 3, "whatsapp")))

    def test_curta_sem_saudacao_e_despedida(self):
        sugestoes = " ".join(qualidade.avaliar("Segue CV.", "email"))
        for trecho in ("muito curta", "sem saudação", "sem despedida"):
            self.assertIn(trecho, sugestoes)

    def test_gritando(self):
        self.assertTrue(any("maiúsculas" in s for s in qualidade.avaliar("OLÁ TENHO MUITO INTERESSE NESTA VAGA AGORA MESMO, OBRIGADO PELA ATENÇÃO DE VOCÊS TODOS", "whatsapp")))

    def test_frase_feita(self):
        self.assertTrue(any("frase feita" in s for s in qualidade.avaliar(self.BOA + " Busco novos desafios.", "email")))

    def test_anos_que_o_curriculo_nao_confirma(self):
        achados = qualidade.sem_comprovacao("Tenho 5 anos de experiência.", "Trabalhei 2 anos como suporte.")
        self.assertIn("5 anos", achados[0])
        self.assertEqual(qualidade.sem_comprovacao("Tenho 2 anos de experiência.", "Trabalhei 2 anos como suporte."), [])

    def test_habilidade_que_o_curriculo_nao_tem(self):
        self.assertIn("excel", qualidade.sem_comprovacao("Domino Excel e Python.", "Python", ("excel", "python"))[0])

    def test_sem_curriculo_nao_acusa_nada(self):
        self.assertEqual(qualidade.sem_comprovacao("Tenho 5 anos de experiência.", ""), [])

    def test_nao_muda_o_texto(self):
        texto = "Oi"
        qualidade.avaliar(texto)
        self.assertEqual(texto, "Oi")


class TestDocumentos(Base):
    def _arquivo(self, nome="certificado.pdf", conteudo=b"%PDF-1.4 certificado"):
        caminho = os.path.join(self.ambiente.pasta.name, nome)
        with open(caminho, "wb") as arquivo:
            arquivo.write(conteudo)
        return caminho

    def test_cadastra_e_confere(self):
        documento = cand_db.documento_obter(cofre.adicionar(self._arquivo(), "Certificado"))
        self.assertEqual((documento["nome"], cofre.situacao(documento)), ("certificado.pdf", cofre.CERTO))

    def test_arquivo_ausente_ou_extensao_invalida(self):
        with self.assertRaises(ValueError):
            cofre.adicionar("nao_existe.pdf", "Certificado")
        with self.assertRaises(ValueError):
            cofre.adicionar(self._arquivo("virus.exe"), "Outro")

    def test_duplicado_e_recusado(self):
        cofre.adicionar(self._arquivo("a.pdf"), "Certificado")
        with self.assertRaises(ValueError):
            cofre.adicionar(self._arquivo("b.pdf"), "Certificado")

    def test_arquivo_que_mudou_ou_sumiu_avisa(self):
        caminho = self._arquivo()
        documento_id = cofre.adicionar(caminho, "Certificado")
        with open(caminho, "ab") as arquivo:
            arquivo.write(b"novo")
        self.assertEqual(cofre.situacao(cand_db.documento_obter(documento_id)), cofre.MUDOU)
        cofre.atualizar(documento_id)
        self.assertEqual(cofre.situacao(cand_db.documento_obter(documento_id)), cofre.CERTO)
        os.remove(caminho)
        self.assertEqual(cofre.situacao(cand_db.documento_obter(documento_id)), cofre.SEM_ARQUIVO)

    def test_tirar_da_lista_nao_apaga_o_arquivo(self):
        caminho = self._arquivo()
        cofre.remover(cofre.adicionar(caminho, "Certificado"))
        self.assertTrue(os.path.exists(caminho))
        self.assertEqual(cand_db.documentos_listar(), [])

    def test_anuncio_pede_documento_e_o_app_mostra_o_que_voce_tem(self):
        cofre.adicionar(self._arquivo(), "Certificado")
        texto = cofre.texto_das_sugestoes("Enviar currículo e certificado de curso e cópia do RG.")
        self.assertIn("Certificado: certificado.pdf", texto)
        self.assertIn("Identificação: você não cadastrou nenhum", texto)

    def test_anuncio_sem_pedido_fica_quieto(self):
        self.assertEqual(cofre.texto_das_sugestoes("Enviar currículo."), "")


class TestCurriculoRapido(Base):
    def setUp(self):
        super().setUp()
        self.rapido = os.path.join(self.ambiente.pasta.name, "rapido.pdf")
        with open(self.rapido, "wb") as arquivo:
            arquivo.write(b"%PDF-1.4")
        config_mgr._current_config.update(curriculo_rapido=self.rapido, curriculo_rapido_tipos="Operacional, Atendimento")

    def test_tipo_marcado_usa_o_rapido(self):
        self.assertEqual(categorias.curriculo(categorias.OPERACIONAL, config_mgr.get_config(), "completo.pdf"), self.rapido)
        self.assertEqual(categorias.curriculo(categorias.TI, config_mgr.get_config(), "completo.pdf"), "completo.pdf")

    def test_sua_escolha_vale_mais(self):
        self.assertEqual(categorias.curriculo(categorias.TI, config_mgr.get_config(), "completo.pdf", categorias.CURRICULO_RAPIDO), self.rapido)
        self.assertEqual(categorias.curriculo(categorias.OPERACIONAL, config_mgr.get_config(), "completo.pdf", categorias.CURRICULO_COMPLETO), "completo.pdf")

    def test_arquivo_que_sumiu_cai_no_completo(self):
        config_mgr._current_config["curriculo_rapido"] = "nao_existe.pdf"
        self.assertEqual(categorias.curriculo(categorias.OPERACIONAL, config_mgr.get_config(), "completo.pdf"), "completo.pdf")

    def test_escolha_fica_guardada_na_vaga(self):
        vaga_id = _vaga(categoria=categorias.TI)
        cand_db.atualizar_vaga_recebida(vaga_id, curriculo_escolhido=categorias.CURRICULO_RAPIDO)
        perfil = vagas._perfil_da_vaga({"curriculo_path": "completo.pdf"}, cand_db.obter_vaga_recebida(vaga_id))
        self.assertEqual(perfil["curriculo_path"], self.rapido)


class TestPrazoEFila(Base):
    def test_prazo_que_passou_vira_perdida_e_sai_da_fila(self):
        vaga_id = _vaga(prazo="2026-10-20", prazo_texto="até 20/10")
        self.assertEqual(vagas.marcar_perdidas_por_prazo(datetime(2026, 11, 1)), 1)
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.PERDIDA)
        self.assertIn("até 20/10", vaga["motivo"])

    def test_sem_prazo_ou_no_prazo_fica(self):
        _vaga()
        _vaga(prazo="2026-11-05", prazo_texto="até 05/11")
        self.assertEqual(vagas.marcar_perdidas_por_prazo(datetime(2026, 11, 1)), 0)

    def test_vaga_ja_enviada_nao_conta(self):
        candidatura = cand_db.registrar_candidatura("a@b.com", vaga="Caixa")
        _vaga(prazo="2026-10-20", candidatura_id=candidatura)
        self.assertEqual(vagas.marcar_perdidas_por_prazo(datetime(2026, 11, 1)), 0)

    def test_fila_de_revisao_vem_por_prioridade_e_adiada_volta_amanha(self):
        fraca, forte = _vaga(prioridade=10), _vaga(prioridade=90, email="b@b.com")
        self.assertEqual([v["id"] for v in vagas.vagas_para_revisar()], [forte, fraca])
        momento = datetime.now()
        vagas.adiar_revisao(forte, momento=momento)
        self.assertEqual([v["id"] for v in vagas.vagas_para_revisar(momento)], [fraca])
        self.assertEqual(len(vagas.vagas_para_revisar(momento + timedelta(days=2))), 2)

    def test_salarios_em_ordem_e_sem_salario_no_fim(self):
        _vaga(cargo="Sem", condicoes=condicoes_vaga.em_json({}))
        _vaga(cargo="Menor", condicoes=condicoes_vaga.em_json({"salario": "R$ 1.600,00"}))
        _vaga(cargo="Maior", condicoes=condicoes_vaga.em_json({"salario": "R$ 2.500,00"}))
        self.assertEqual([v["cargo"] for v, _ in vagas.vagas_por_salario()], ["Maior", "Menor", "Sem"])


class TestVagasParecidas(Base):
    def setUp(self):
        super().setUp()
        texto = "Vaga de vendedor na loja do centro, com salário fixo e comissão, enviar currículo para o nosso contato nesta semana ainda."
        self.primeira = _vaga(cargo="Vendedor", texto=texto, email="a@a.com")
        self.segunda = _vaga(cargo="Vendedor", texto=texto + " Urgente.", email="b@b.com", duvida="parece com a vaga 'Vendedor' recebida em 2026-10-30")

    def test_compara_com_a_outra_e_nao_com_ela_mesma(self):
        outra = vagas.vaga_parecida_registrada(cand_db.obter_vaga_recebida(self.segunda))
        self.assertEqual(outra["id"], self.primeira)

    def test_unir_tira_da_fila(self):
        vagas.unir_vagas(self.segunda, self.primeira)
        vaga = cand_db.obter_vaga_recebida(self.segunda)
        self.assertEqual(vaga["decisao"], vagas.DUPLICADA)
        self.assertIn("mesma vaga", vaga["motivo"])

    def test_manter_separadas_tira_a_duvida(self):
        vagas.manter_separada(self.segunda)
        vaga = cand_db.obter_vaga_recebida(self.segunda)
        self.assertEqual((vaga["decisao"], vaga["duvida"]), (vagas.AGUARDANDO, ""))


class TestContaReserva(Base):
    def setUp(self):
        super().setUp()
        config_mgr._current_config.update(smtp_reserva_servidor="smtp.teste.com", smtp_reserva_porta=587, smtp_reserva_usuario="reserva@teste.com", smtp_reserva_senha="s3nha")
        self.dados = email_mgr._dados_perfil_ativo()

    def _limite_do_gmail(self):
        falso = mock.Mock()
        falso.send.side_effect = smtplib.SMTPSenderRefused(550, b"Daily user sending limit exceeded", "eu@gmail.com")
        return falso

    def test_limite_do_gmail_vai_pela_reserva(self):
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=self._limite_do_gmail()), mock.patch.object(email_mgr, "SmtpReserva") as reserva:
            reserva.return_value.send.return_value = {}
            ok, detalhe, _ = email_mgr.enviar_mensagem(self.dados, "rh@empresa.com", "Assunto", "Corpo", "Modelo")
        self.assertTrue(ok, detalhe)
        reserva.return_value.send.assert_called_once()

    def test_destinatario_recusado_nao_tenta_na_reserva(self):
        falso = mock.Mock()
        falso.send.side_effect = smtplib.SMTPRecipientsRefused({"x@y.com": (550, b"no")})
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=falso), mock.patch.object(email_mgr, "SmtpReserva") as reserva:
            ok, _, _ = email_mgr.enviar_mensagem(self.dados, "rh@empresa.com", "Assunto", "Corpo", "Modelo")
        self.assertFalse(ok)
        reserva.assert_not_called()

    def test_sem_reserva_configurada_continua_como_antes(self):
        config_mgr._current_config["smtp_reserva_servidor"] = ""
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=self._limite_do_gmail()), mock.patch.object(email_mgr, "SmtpReserva") as reserva:
            ok, _, _ = email_mgr.enviar_mensagem(self.dados, "rh@empresa.com", "Assunto", "Corpo", "Modelo")
        self.assertFalse(ok)
        reserva.assert_not_called()

    def test_perfil_com_login_do_google_tambem_usa_a_reserva(self):
        dados = {**self.dados, "email_senha": ""}
        with mock.patch.object(email_mgr.gmail_oauth, "conectado", side_effect=lambda usuario: usuario == dados["email_usuario"]), \
                mock.patch.object(email_mgr, "_abrir_smtp", return_value=self._limite_do_gmail()), mock.patch.object(email_mgr, "SmtpReserva") as reserva:
            reserva.return_value.send.return_value = {}
            ok, detalhe, _ = email_mgr.enviar_mensagem(dados, "rh@empresa.com", "Assunto", "Corpo", "Modelo", anexar_curriculo=False)
        self.assertTrue(ok, detalhe)

    def test_reserva_usa_tls_e_login(self):
        conexao = mock.MagicMock()
        email_mgr.SmtpReserva(config_mgr.get_config(), conexao=conexao).send("rh@empresa.com", "Assunto", "Corpo")
        servidor = conexao.return_value.__enter__.return_value
        conexao.assert_called_once_with("smtp.teste.com", 587, timeout=60)
        servidor.starttls.assert_called_once()
        servidor.login.assert_called_once_with("reserva@teste.com", "s3nha")
        servidor.send_message.assert_called_once()


class TestTelas(Base):
    def setUp(self):
        super().setUp()
        self.root = tkinter.Tk()
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()
        super().tearDown()

    def test_revisao_em_lote_envia_adia_e_descarta(self):
        um, dois, tres = _vaga(prioridade=3, email="a@a.com"), _vaga(prioridade=2, email="b@b.com"), _vaga(prioridade=1, email="c@c.com")
        terminou = mock.Mock()
        refs = revisao_gui.abrir_lote(self.root, terminou, modal=False)
        self.assertEqual(refs["titulo"].cget("text"), "Auxiliar Administrativo")
        refs["aprovar"]()
        refs["adiar"]()
        refs["descartar"]()
        self.assertEqual(cand_db.obter_vaga_recebida(um)["decisao"], vagas.AGENDADA)
        self.assertEqual(cand_db.obter_vaga_recebida(dois)["decisao"], vagas.AGUARDANDO)
        self.assertEqual(cand_db.obter_vaga_recebida(tres)["decisao"], vagas.CANCELADA)
        self.assertIn("1 aprovada(s), 1 para depois, 1 descartada(s)", refs["titulo"].cget("text"))

    def test_revisao_sem_vagas(self):
        self.assertIn("Nenhuma vaga", revisao_gui.abrir_lote(self.root, modal=False)["titulo"].cget("text"))

    def test_beneficios_lista_as_vagas(self):
        _vaga(condicoes=condicoes_vaga.em_json({"salario": "R$ 2.000,00", "beneficios": ["Vale-transporte"]}))
        refs = revisao_gui.abrir_beneficios(self.root, modal=False)
        linha = refs["tabela"].item(refs["tabela"].get_children()[0], "values")
        self.assertEqual((linha[2], linha[4]), ("R$ 2.000,00", "Vale-transporte"))
        self.assertEqual(linha[3], "~R$ 1.844,31")  # Líquido estimado (CLT, tabelas de 2026): INSS de R$ 155,69 e sem IR

    def test_cofre_pela_tela(self):
        caminho = os.path.join(self.ambiente.pasta.name, "rg.pdf")
        with open(caminho, "wb") as arquivo:
            arquivo.write(b"%PDF")
        refs = revisao_gui.abrir_cofre(self.root, modal=False)
        refs["categoria"].set("Identificação")
        refs["adicionar"](caminho)
        self.assertEqual(refs["tabela"].item(refs["tabela"].get_children()[0], "values")[1], "Identificação")
        refs["adicionar"]("nao_existe.pdf")
        self.assertIn("não encontrado", refs["aviso"].cget("text"))


class TestComparecimentos(Base):
    def _presencial(self, **campos):
        return _vaga(**{**dict(email="", decisao=vagas.PRESENCIAL, endereco="Rua 10, Taguatinga", horario="9h", prazo="2026-11-05", prazo_texto="05/11", empresa="Mercado Bom"), **campos})

    def test_feirao_junta_as_vagas_num_grupo_so(self):
        self._presencial(cargo="Caixa")
        self._presencial(cargo="Repositor")
        self._presencial(cargo="Padeiro", empresa="Outra Loja", prazo="2026-11-03")
        grupos = vagas.comparecimentos(datetime(2026, 11, 1))
        self.assertEqual([g["empresa"] for g in grupos], ["Outra Loja", "Mercado Bom"])
        self.assertEqual(sorted(grupos[1]["cargos"]), ["Caixa", "Repositor"])

    def test_data_que_passou_sai_da_lista(self):
        self._presencial(prazo="2026-10-20")
        self.assertEqual(vagas.comparecimentos(datetime(2026, 11, 1)), [])

    def test_aviso_so_na_vespera_e_uma_vez(self):
        self._presencial()
        with mock.patch.object(vagas.notificacoes, "notificar") as notificar:
            self.assertEqual(vagas.avisar_comparecimentos(datetime(2026, 11, 2, 8)), 0)
            self.assertEqual(vagas.avisar_comparecimentos(datetime(2026, 11, 4, 8)), 1)
            self.assertEqual(vagas.avisar_comparecimentos(datetime(2026, 11, 4, 12)), 0)
        titulo, texto = notificar.call_args.args
        self.assertIn("Mercado Bom", titulo)
        self.assertIn("Rua 10", texto)

    def test_de_madrugada_espera_as_7h_e_o_titulo_diz_o_dia(self):
        """09/12/2026: às 00h02 chegou 'Amanhã' para uma ida na quinta; de madrugada, parecia ser a quarta que começava."""
        self._presencial()
        with mock.patch.object(vagas.notificacoes, "notificar") as notificar:
            self.assertEqual(vagas.avisar_comparecimentos(datetime(2026, 11, 4, 0, 2)), 0)
            self.assertEqual(vagas.avisar_comparecimentos(datetime(2026, 11, 4, 6, 59)), 0)
            notificar.assert_not_called()
            self.assertEqual(vagas.avisar_comparecimentos(datetime(2026, 11, 4, 7)), 1)
        self.assertEqual(notificar.call_args.args[0], "📍 Amanhã (quinta, 05/11): Mercado Bom")

    def test_tela_lista_os_comparecimentos(self):
        daqui_a_pouco = date.today() + timedelta(days=3)  # A tela compara com hoje: uma data fixa vence (em 06/11/2026 venceu a de 05/11)
        self._presencial(prazo=daqui_a_pouco.isoformat(), prazo_texto=f"{daqui_a_pouco:%d/%m}")
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        refs = revisao_gui.abrir_comparecimentos(root, modal=False)
        self.assertEqual(refs["tabela"].item(refs["tabela"].get_children()[0], "values")[1], "Mercado Bom")


class TestTelasNovasDaVaga(Base):
    def setUp(self):
        super().setUp()
        self.root = tkinter.Tk()
        self.root.withdraw()
        whatsapp_gui._refs["root"] = self.root

    def tearDown(self):
        whatsapp_gui._refs.pop("root", None)
        self.root.destroy()
        super().tearDown()

    def test_ver_vaga_abre_com_os_avisos(self):
        config_mgr._current_config["minha_regiao"] = "Ceilândia"
        vaga_id = _vaga(local="Gama, DF", texto="Vaga pelo CIEE. Enviar certificado para rh@loja.com")
        with mock.patch.object(whatsapp_gui.tema, "exibir_modal"), mock.patch.object(vagas, "_texto_curriculo", return_value="Python"):
            whatsapp_gui.ver_vaga(cand_db.obter_vaga_recebida(vaga_id))
        linhas = whatsapp_gui._avisos_da_vaga(cand_db.obter_vaga_recebida(vaga_id))
        self.assertTrue(any(l.startswith("Deslocamento: Longe") for l in linhas), linhas)
        self.assertTrue(any("agência de RH" in l for l in linhas))
        self.assertTrue(any("O anúncio pede documentos" in l for l in linhas))

    def test_testar_o_curriculo_pela_tela(self):
        vaga = cand_db.obter_vaga_recebida(_vaga())
        self.assertIn(analise_curriculo.PROBLEMA, [s for s, _, _ in whatsapp_gui.testar_curriculo(vaga)])  # O currículo de teste é um PDF vazio

    def test_ferramentas_mostram_tudo_e_abrem(self):
        refs = central_gui.abrir_ferramentas(self.root, {"📄 Relatório": mock.Mock()})
        self.assertIn("🛠 Reparar o app", refs["opcoes"])
        self.assertIn("📍 Feirões e comparecimentos", refs["opcoes"])
