"""5.0.55: mais funções no celular (Candidaturas, Salário líquido, Faixa salarial, Trilha de carreira, Radar e Diário da busca). Dados inventados, tudo numa
pasta temporária, sem internet e sem currículo de verdade."""
import json
import unittest
from datetime import date, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.condicoes_vaga as condicoes_vaga
import modules.celular_diario as celular_diario
import modules.celular_radar as celular_radar
import modules.celular_telas as celular
import modules.diario_busca as diario
import modules.faixa_salarial as faixa
import modules.painel_da_busca as painel
import modules.post_linkedin as post_linkedin
import modules.radar_ti as radar_ti
import modules.salario_liquido as sl
import modules.trilha_carreira as trilha
import modules.vagas_whatsapp as vagas


def _botoes(tela):
    achados = []
    for b in tela["blocos"]:
        if b["t"] in ("botao", "marca"):
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _tabelas(tela):
    return [b for b in tela["blocos"] if b["t"] == "tabela"]


def _tocar(funcao, tela, parte, campos=None, **extra):
    """Toca no primeiro botão cujo rótulo tem `parte` e devolve a tela seguinte (como a página faz)."""
    rotulo, acao, dados = next(b for b in _botoes(tela) if parte in b[0])
    return celular.agir(funcao, acao, {**dados, **extra}, campos or {})


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)


class TestAsFuncoesNovasEstaoNaLista(Base):
    def test_as_dez_abrem_e_cabem_na_tela(self):
        achadas = {f.ID for f in celular.funcoes()}
        for id_da_funcao in ("candidaturas", "salario", "faixa_salarial", "trilha", "radar", "diario", "minha_busca", "beneficios", "comparecer", "post_do_dia"):
            self.assertIn(id_da_funcao, achadas)
            tela = celular.agir(id_da_funcao)
            self.assertEqual(celular.validar(tela), tela)


class TestCandidaturasNoCelular(Base):
    def setUp(self):
        super().setUp()
        self.acme = cand_db.registrar_candidatura("rh@acme.com.br", assunto="Vaga de suporte", vaga="Suporte N1", empresa="Acme", data="2026-12-20 10:00:00")
        self.zap = cand_db.registrar_candidatura("whatsapp:61900004166", vaga="Técnico de TI", empresa="Loja Boa", data="2026-12-21 09:00:00")

    def test_mostra_o_funil_e_as_candidaturas(self):
        tela = celular.agir("candidaturas")
        self.assertIn("2 candidaturas", _texto(tela))
        rotulos = [r for r, a, d in _botoes(tela) if a == "ver"]
        self.assertEqual(rotulos, ["Loja Boa — Técnico de TI", "Acme — Suporte N1"])  # a mais nova primeiro

    def test_o_contato_aparece_escondido(self):
        email = _texto(_tocar("candidaturas", celular.agir("candidaturas"), "Acme"))
        self.assertIn("r***@acme.com.br", email)
        self.assertNotIn("rh@acme.com.br", email)
        zap = _texto(_tocar("candidaturas", celular.agir("candidaturas"), "Loja Boa"))
        self.assertIn("WhatsApp final 4166", zap)
        self.assertNotIn("61900004166", zap)

    def test_filtra_por_situacao_e_por_texto(self):
        cand_db.alterar_status(self.acme, cand_db.ENTREVISTA)
        tela = celular.agir("candidaturas", "lista", {"sit": cand_db.ENTREVISTA}, {})
        self.assertEqual([r for r, a, d in _botoes(tela) if a == "ver"], ["Acme — Suporte N1"])
        tela = celular.agir("candidaturas", "lista", {"sit": ""}, {"busca": "loja"})
        self.assertEqual([r for r, a, d in _botoes(tela) if a == "ver"], ["Loja Boa — Técnico de TI"])
        with self.assertRaises(ValueError):
            celular.agir("candidaturas", "lista", {"sit": "Inventada"}, {})

    def test_muda_a_situacao_e_anota_na_linha_do_tempo(self):
        tela = celular.agir("candidaturas", "mudar", {"id": self.acme, "para": cand_db.ENTREVISTA, "sit": ""}, {})
        self.assertIn("Agora está como Entrevista", _texto(tela))
        self.assertEqual(cand_db.obter(self.acme)["status"], cand_db.ENTREVISTA)
        self.assertTrue(any("pelo celular" in e["descricao"] for e in cand_db.eventos(self.acme)))

    def test_mudanca_invalida_nao_grava_nada(self):
        for dados in ({"id": self.acme, "para": cand_db.ENVIADO}, {"id": self.acme, "para": "Qualquer"}, {"id": 999999, "para": cand_db.OFERTA},
                      {"id": "abc", "para": cand_db.OFERTA}, {"id": True, "para": cand_db.OFERTA}):
            with self.assertRaises(ValueError, msg=str(dados)):
                celular.agir("candidaturas", "mudar", dados, {})
        self.assertEqual(cand_db.obter(self.acme)["status"], cand_db.ENVIADO)


class TestSalarioNoCelular(Base):
    def _calcular(self, bruto, acao="calcular", dependentes="0", transporte=""):
        return celular.agir("salario", acao, {}, {"bruto": bruto, "dependentes": dependentes, "transporte": transporte})

    def _linhas(self, tela):
        return {linha[0]: linha[1] for linha in _tabelas(tela)[0]["linhas"]}

    def test_calcula_igual_a_calculadora_do_pc(self):
        esperado = sl.estimar(4500, sl.CLT)
        linhas = self._linhas(self._calcular("4500"))
        self.assertEqual(linhas["Líquido estimado"], sl.reais(esperado["liquido"]))
        self.assertEqual(linhas["INSS"], sl.reais(esperado["inss"]))
        self.assertEqual(linhas["Imposto de renda"], sl.reais(esperado["ir"]))

    def test_entende_o_jeito_brasileiro_de_escrever(self):
        base = self._linhas(self._calcular("4500"))
        for texto in ("4.500", "4.500,00", "R$ 4.500,00", " 4500,00 "):
            self.assertEqual(self._linhas(self._calcular(texto)), base, texto)

    def test_vale_transporte_e_gasto_com_transporte(self):
        com_vt = self._linhas(self._calcular("4500", "com_vt"))
        self.assertEqual(com_vt["Vale-transporte (6%)"], sl.reais(270.0))
        sem_vt = self._linhas(self._calcular("4500", transporte="300"))
        liquido = sl.estimar(4500, sl.CLT)["liquido"]
        self.assertEqual(sem_vt["Sobra depois do transporte"], sl.reais(liquido - 300))

    def test_digitacao_errada_vira_aviso_e_mantem_o_que_foi_escrito(self):
        for bruto, dependentes, parte in (("", "0", "Escreva o salário bruto"), ("abc", "0", "Não entendi"), ("-5", "0", "negativo"),
                                          ("0", "0", "entre 0 e"), ("99999999", "0", "entre 0 e"), ("4500", "x", "Dependentes"), ("4500", "21", "Dependentes")):
            tela = self._calcular(bruto, dependentes=dependentes)
            avisos = [b for b in tela["blocos"] if b["t"] == "aviso"]
            self.assertTrue(avisos and not avisos[0]["ok"] and parte in avisos[0]["texto"], (bruto, dependentes))
            self.assertFalse(_tabelas(tela))
            self.assertEqual({b["nome"]: b["valor"] for b in tela["blocos"] if b["t"] == "campo"}["bruto"], bruto)

    def test_dependentes_vazio_vale_zero(self):
        self.assertEqual(self._linhas(self._calcular("4500", dependentes="")), self._linhas(self._calcular("4500")))

    def test_acao_desconhecida_volta_para_a_tela_inicial(self):
        self.assertEqual(celular.agir("salario", "qualquer", {}, {"bruto": "4500"}), celular.agir("salario"))


class TestFaixaSalarialNoCelular(Base):
    def test_sem_anuncios_explica_o_motivo(self):
        self.assertIn(faixa.SEM_ANUNCIOS, _texto(celular.agir("faixa_salarial")))

    def test_mostra_a_tabela_e_a_pretensao(self):
        faixas = [{"grupo": faixa.SUPORTE, "n": 6, "minimo": 2000, "mediana": 2500, "maximo": 3200, "fraco": False},
                  {"grupo": faixa.DEV, "n": 2, "minimo": 5000, "mediana": 6500, "maximo": 8000, "fraco": True}]
        with mock.patch.object(faixa, "faixas_recentes", return_value=faixas):
            tela = celular.agir("faixa_salarial")
        linhas = _tabelas(tela)[0]["linhas"]
        self.assertEqual(linhas[0], [faixa.SUPORTE, "6", "R$ 2.000", "R$ 2.500", "R$ 3.200"])
        self.assertEqual(linhas[1][1], "2 (fraco)")
        self.assertIn("Pretensão sugerida: R$ 2.500", _texto(tela))
        self.assertIn(faixa.AVISO, _texto(tela))

    def test_com_anuncios_de_verdade_no_banco(self):
        for i, salario in enumerate((2000, 2500, 3000, 3500, 4000)):
            cand_db.registrar_vaga_recebida(origem="Teste", cargo="Técnico de Suporte", empresa=f"Empresa {i}", categoria="TI", decisao="Enviada",
                                            texto=f"Salário: R$ {salario}")
        linhas = _tabelas(celular.agir("faixa_salarial"))[0]["linhas"]
        self.assertEqual(linhas[0][2:], ["R$ 2.000", "R$ 3.000", "R$ 4.000"])


class TestTrilhaNoCelular(Base):
    def test_mostra_os_degraus_com_as_caixinhas(self):
        tela = celular.agir("trilha")
        caixinhas = [b for b in tela["blocos"] if b["t"] == "marca"]
        self.assertEqual(len(caixinhas), len(trilha.itens()))
        self.assertFalse(any(b["marcado"] for b in caixinhas))
        self.assertIn("Próximo passo", _texto(tela))
        self.assertTrue(any(b["t"] == "link" and b["url"].startswith("https://") for b in tela["blocos"]))

    def test_marcar_e_desmarcar_gravam_no_mesmo_lugar_da_janela_do_pc(self):
        tela = _tocar("trilha", celular.agir("trilha"), "Instalar e formatar Windows", marcada=True)
        self.assertTrue(trilha.feito("n1a"))
        self.assertEqual(trilha.progresso("n1")[0], 1)
        self.assertTrue(next(b for b in tela["blocos"] if b["t"] == "marca" and "Instalar e formatar" in b["rotulo"])["marcado"])
        celular.agir("trilha", "marcar", {"id": "n1a", "marcada": False}, {})
        self.assertFalse(trilha.feito("n1a"))

    def test_item_que_nao_existe_nao_grava_nada(self):
        with self.assertRaises(ValueError):
            celular.agir("trilha", "marcar", {"id": "zzz", "marcada": True}, {})
        with self.assertRaises(ValueError):
            celular.agir("trilha", "marcar", {"id": None, "marcada": True}, {})
        self.assertFalse(any(trilha.feito(i[0]) for _, i in trilha.itens()))

    def test_trilha_completa_some_o_link_de_estudo(self):
        for _, item in trilha.itens():
            trilha.marcar(item[0])
        tela = celular.agir("trilha")
        self.assertIn("Trilha completa!", _texto(tela))
        self.assertFalse(any(b["t"] == "link" for b in tela["blocos"]))


class TestRadarNoCelular(Base):
    def _com_curriculo(self, texto):
        return mock.patch.object(celular_radar, "_texto_do_curriculo", return_value=texto)

    def test_com_poucas_vagas_diz_que_e_cedo(self):
        with self._com_curriculo(""):
            self.assertIn("ainda é cedo", _texto(celular.agir("radar")))

    def test_sem_curriculo_configurado_o_texto_vem_vazio(self):
        self.assertEqual(celular_radar._texto_do_curriculo(), "")

    def test_ranking_com_vagas_de_verdade_no_banco(self):
        for i in range(6):
            cand_db.registrar_vaga_recebida(origem="Teste", cargo="Desenvolvedor", empresa=f"Empresa {i}", categoria="TI", decisao="Enviada",
                                            texto="Precisa de Python e SQL" if i < 4 else "Precisa de Python")
        with self._com_curriculo("Trabalho com Python há dois anos"):
            tela = celular.agir("radar")
        linhas = {l[0]: l for l in _tabelas(tela)[0]["linhas"]}
        self.assertEqual(linhas["Python"], ["Python", "6", "100%", "✔"])
        self.assertEqual(linhas["SQL"][1:], ["4", "67%", "✘"])
        self.assertEqual([r for r, a, d in _botoes(tela) if a == "estudar"], ["SQL"])  # só o que falta no currículo

    def test_estudar_traz_so_links_de_site(self):
        tela = celular.agir("radar", "estudar", {"nome": "Python"}, {})
        links = [b["url"] for b in tela["blocos"] if b["t"] == "link"]
        self.assertGreaterEqual(len(links), 3)
        self.assertTrue(all(u.startswith("https://") for u in links))
        for nome in ("Hackeado", "", None, 7):
            with self.assertRaises(ValueError, msg=str(nome)):
                celular.agir("radar", "estudar", {"nome": nome}, {})


class TestDiarioNoCelular(Base):
    def test_diario_vazio(self):
        self.assertIn("Nada encontrado", _texto(celular.agir("diario")))

    def test_anotar_guarda_e_aparece_na_linha_do_tempo(self):
        tela = celular.agir("diario", "anotar", {}, {"anotacao": "  Liguei para o RH da Acme  ", "busca": ""})
        self.assertTrue(any(b["t"] == "aviso" and b["ok"] and "Anotação guardada" in b["texto"] for b in tela["blocos"]))
        self.assertEqual([i["detalhe"] for i in diario.linha_do_tempo()], ["Liguei para o RH da Acme"])
        self.assertIn("Liguei para o RH da Acme", str(_tabelas(tela)[0]["linhas"]))

    def test_anotacao_vazia_nao_grava(self):
        tela = celular.agir("diario", "anotar", {}, {"anotacao": "   "})
        self.assertTrue(any(b["t"] == "aviso" and not b["ok"] for b in tela["blocos"]))
        self.assertEqual(diario.linha_do_tempo(), [])

    def test_anotacao_muito_grande_e_cortada(self):
        celular.agir("diario", "anotar", {}, {"anotacao": "x" * 900})
        self.assertEqual(len(diario.linha_do_tempo()[0]["detalhe"]), celular_diario.MAX_ANOTACAO)

    def test_busca_por_palavra_e_limite_da_lista(self):
        diario.anotar("Falei com a Acme sobre a vaga")
        diario.anotar("Entrevista na Loja Boa")
        achou = celular.agir("diario", "buscar", {}, {"busca": "acme"})
        self.assertEqual(len(_tabelas(achou)[0]["linhas"]), 1)
        self.assertEqual(_tabelas(achou)[0]["linhas"][0][1], diario.ANOTACAO)
        self.assertIn("Nada encontrado", _texto(celular.agir("diario", "buscar", {}, {"busca": "inexistente"})))
        for i in range(celular_diario.MAX_NA_TELA + 5):
            diario.anotar(f"Lembrete {i}")
        cheia = celular.agir("diario", "buscar", {}, {"busca": ""})
        self.assertEqual(len(_tabelas(cheia)[0]["linhas"]), celular_diario.MAX_NA_TELA)
        self.assertIn("mais recentes", _texto(cheia))


class TestMinhaBuscaNoCelular(Base):
    def test_mostra_o_resumo_e_tres_botoes_de_copiar(self):
        tela = celular.agir("minha_busca")
        copiaveis = {b["rotulo"]: b["texto"] for b in tela["blocos"] if b["t"] == "copiar"}
        self.assertEqual(len(copiaveis), 3)
        self.assertIn(painel.TEXTO_PARA_INDICAR, copiaveis.values())
        self.assertIn(painel.texto_do_post(), copiaveis.values())
        titulos = [b["texto"] for b in tela["blocos"] if b["t"] == "secao"]
        self.assertIn("Metas", titulos)
        self.assertIn("Saúde do funil", titulos)

    def test_raio_x_com_poucas_vagas_diz_que_e_cedo(self):
        textos = [b["texto"] for b in celular.agir("minha_busca")["blocos"] if b["t"] == "copiar"]
        self.assertTrue(any("ainda é cedo para o Raio-X" in x for x in textos))

    def test_qualquer_acao_volta_para_o_resumo(self):
        self.assertEqual(celular.agir("minha_busca", "qualquer", {}, {}), celular.agir("minha_busca"))


class TestBeneficiosNoCelular(Base):
    def _vaga(self, cargo, empresa, texto, decisao=None):
        cand_db.registrar_vaga_recebida(origem="Teste", cargo=cargo, empresa=empresa, categoria="TI", decisao=decisao or vagas.AGUARDANDO, texto=texto,
                                        condicoes=json.dumps(condicoes_vaga.extrair(texto), ensure_ascii=False))

    def test_sem_vagas_abertas(self):
        self.assertIn("Nenhuma vaga aberta agora", _texto(celular.agir("beneficios")))

    def test_do_maior_salario_para_o_menor_com_o_liquido_estimado(self):
        self._vaga("Técnico de Suporte", "Acme", "Salário: R$ 3.000. CLT. Vale-transporte e vale-refeição.")
        self._vaga("Analista de Redes", "Beta", "Salário: R$ 5.000. CLT.")
        self._vaga("Estagiário de TI", "Gama", "Vaga de estágio, bolsa a combinar.")
        linhas = _tabelas(celular.agir("beneficios"))[0]["linhas"]
        self.assertEqual([l[0] for l in linhas], ["Analista de Redes", "Técnico de Suporte", "Estagiário de TI"])
        self.assertEqual(linhas[1][3], f"~{sl.reais(sl.estimar(3000, sl.CLT)['liquido'])}")
        self.assertIn("Vale-transporte", linhas[1][5])
        self.assertEqual(linhas[2][3], "—")  # sem salário escrito, sem líquido

    def test_vaga_ja_enviada_nao_aparece_e_a_lista_tem_limite(self):
        for i in range(45):
            self._vaga(f"Técnico {i}", f"Empresa {i}", f"Salário: R$ {2000 + i}. CLT.")
        tela = celular.agir("beneficios")
        self.assertEqual(len(_tabelas(tela)[0]["linhas"]), 40)
        self.assertIn("45 vaga(s) aberta(s) (mostro as 40 primeiras)", _texto(tela))
        self.assertIn(sl.AVISO, _texto(tela))


class TestComparecimentosNoCelular(Base):
    def _ida(self, empresa, cargo, dia, onde="Rua das Flores, 10, Taguatinga", horario="9h às 12h"):
        cand_db.registrar_vaga_recebida(origem="Teste", cargo=cargo, empresa=empresa, categoria="TI", decisao=vagas.PRESENCIAL, prazo=dia, endereco=onde,
                                        horario=horario, texto=f"Entregar currículo na {empresa}")

    def test_sem_idas(self):
        self.assertIn("Nenhuma vaga para ir pessoalmente", _texto(celular.agir("comparecer")))

    def test_junta_por_empresa_e_dia_com_link_do_mapa_sem_origem(self):
        dia = (date.today() + timedelta(days=3)).isoformat()
        self._ida("Loja Boa", "Atendente", dia)
        self._ida("Loja Boa", "Estoquista", dia)
        self._ida("Outra", "Técnico de TI", dia, onde="")
        tela = celular.agir("comparecer")
        textos = _texto(tela)
        self.assertIn("Atendente, Estoquista", textos)
        self.assertIn("Onde: Rua das Flores, 10, Taguatinga", textos)
        self.assertIn("Horário: 9h às 12h", textos)
        self.assertIn(f"{dia[8:10]}/{dia[5:7]} — Loja Boa", [b["texto"] for b in tela["blocos"] if b["t"] == "secao"])
        links = [b["url"] for b in tela["blocos"] if b["t"] == "link"]
        self.assertEqual(len(links), 1)  # a que não tem endereço fica sem mapa
        self.assertTrue(links[0].startswith("https://www.google.com/maps/dir/?"))
        self.assertIn("destination=", links[0])
        self.assertNotIn("origin=", links[0])

    def test_o_que_ja_passou_nao_aparece_e_sem_data_aparece_assim(self):
        self._ida("Antiga", "Auxiliar", (date.today() - timedelta(days=2)).isoformat())
        self._ida("Sem Data", "Auxiliar", "")
        secoes = [b["texto"] for b in celular.agir("comparecer")["blocos"] if b["t"] == "secao"]
        self.assertEqual(secoes, ["Sem data — Sem Data"])

    def test_endereco_enorme_fica_sem_link_em_vez_de_link_cortado(self):
        self._ida("Loja Boa", "Atendente", (date.today() + timedelta(days=1)).isoformat(), onde="Rua " + "Muito Comprida " * 200)
        tela = celular.agir("comparecer")
        self.assertFalse(any(b["t"] == "link" for b in tela["blocos"]))


class TestSalarioComPontoFinal(unittest.TestCase):
    """'Salário: R$ 5.000.' (ponto da frase) derrubava as estatísticas salariais com float('5.000.')."""

    def test_o_ponto_da_frase_nao_entra_no_salario(self):
        import modules.inteligencia_salarial as salarial
        self.assertEqual(condicoes_vaga.extrair("Salário: R$ 5.000. CLT.")["salario"], "R$ 5.000")
        self.assertEqual(condicoes_vaga.extrair("Remuneração: R$ 1.800,00. Vale-transporte.")["salario"], "R$ 1.800,00")
        self.assertEqual(salarial.valor_mensal("R$ 5.000."), (5000.0, salarial.MENSAL))  # Já guardado assim em versões antigas
        self.assertEqual(salarial.valor_mensal("R$ 1.500 a R$ 2.000."), (1750.0, salarial.MENSAL))
        self.assertEqual(salarial.valor_mensal("R$ 1.500,50 a R$ 2.000,75."), (1750.62, salarial.MENSAL))


class TestLupaDaListaDeFuncoes(Base):
    def _titulos(self, tela):
        return [i["rotulo"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def test_sem_busca_mostra_todas_e_o_campo(self):
        tela = celular.agir("")
        self.assertEqual(len(self._titulos(tela)), len(celular.funcoes()))
        self.assertTrue(any(b["t"] == "campo" and b["nome"] == "busca" for b in tela["blocos"]))
        self.assertTrue(any(b["t"] == "botao" and b["acao"] == "buscar" for b in tela["blocos"]))

    def test_busca_sem_acento_nem_maiuscula_por_titulo_resumo_e_nome(self):
        achou = self._titulos(celular.agir("", "buscar", {}, {"busca": "SALARIO"}))
        self.assertIn("🧾 Salário líquido", achou)
        self.assertLess(len(achou), len(celular.funcoes()))
        self.assertTrue(any("Calculadora de redes" in t for t in self._titulos(celular.agir("", "buscar", {}, {"busca": "REDES"}))))  # só pelo título
        self.assertEqual(self._titulos(celular.agir("", "buscar", {}, {"busca": "zz"})), self._titulos(celular.agir("", "buscar", {}, {"busca": "zz zz"})))
        self.assertIn("🐙 Preparar meu GitHub", self._titulos(celular.agir("", "buscar", {}, {"busca": "github"})))  # outras funções também falam de GitHub

    def test_nada_encontrado_e_busca_vazia_volta_a_lista_inteira(self):
        vazio = celular.agir("", "buscar", {}, {"busca": "zzzzzz"})
        self.assertEqual(self._titulos(vazio), [])
        self.assertIn("Nenhuma função", _texto(vazio))
        self.assertEqual(len(self._titulos(celular.agir("", "buscar", {}, {"busca": "   "}))), len(celular.funcoes()))

    def test_entrada_estranha_nao_quebra(self):
        for campos in ({"busca": "x" * 5000}, {"busca": 7}, {"outro": "a"}, None, {"busca": "a b c d e f g h"}):
            celular.agir("", "buscar", {}, campos)
        self.assertEqual(len(self._titulos(celular.agir("", "outra_acao", {}, {"busca": "github"}))), len(celular.funcoes()))  # só "buscar" filtra


class TestPostDoDiaNoCelular(Base):
    def _rascunho(self, dia=None, status=post_linkedin.RASCUNHO):
        return cand_db.post_criar((dia or date.today()).isoformat(), noticia_titulo="Nova versão do Linux", noticia_link="https://exemplo.com/linux", fonte="Exemplo",
                                  tema="Linux", status=status, texto="O Linux ganhou uma versão nova e vale testar no laboratório.\n\nFonte: Exemplo https://exemplo.com/linux\n\n#linux #ti")

    def test_sem_post_de_hoje(self):
        self.assertIn("Ainda não há post de hoje", _texto(celular.agir("post_do_dia")))

    def test_mostra_o_rascunho_com_copiar_e_os_links(self):
        self._rascunho()
        tela = celular.agir("post_do_dia")
        campo = next(b for b in tela["blocos"] if b["t"] == "campo")
        self.assertEqual(campo["nome"], "texto")
        self.assertIn("O Linux ganhou uma versão nova", campo["valor"])
        self.assertTrue(any(b["t"] == "copiar" and b.get("campo") == "texto" for b in tela["blocos"]))
        links = {b["rotulo"]: b["url"] for b in tela["blocos"] if b["t"] == "link"}
        self.assertTrue(next(u for r, u in links.items() if "X" in r).startswith("https://x.com/intent/tweet?text="))
        self.assertTrue(any(u.startswith("https://www.linkedin.com/") for u in links.values()))
        self.assertIn("Situação: Rascunho", _texto(tela))

    def test_salvar_o_que_editou(self):
        post_id = self._rascunho()
        tela = celular.agir("post_do_dia", "salvar", {"id": post_id}, {"texto": "  Texto novo, escrito no celular.  "})
        self.assertEqual(cand_db.post_obter(post_id)["texto"], "Texto novo, escrito no celular.")
        self.assertTrue(any(b["t"] == "aviso" and b["ok"] for b in tela["blocos"]))
        celular.agir("post_do_dia", "salvar", {"id": post_id}, {"texto": "x" * 5000})
        self.assertEqual(len(cand_db.post_obter(post_id)["texto"]), 3000)
        vazio = celular.agir("post_do_dia", "salvar", {"id": post_id}, {"texto": "   "})
        self.assertTrue(any(b["t"] == "aviso" and not b["ok"] for b in vazio["blocos"]))
        self.assertEqual(len(cand_db.post_obter(post_id)["texto"]), 3000)

    def test_marcar_como_publicado_conta_na_sequencia(self):
        post_id = self._rascunho()
        tela = celular.agir("post_do_dia", "marcar", {"id": post_id, "sit": post_linkedin.PUBLICADO}, {})
        self.assertEqual(cand_db.post_obter(post_id)["status"], post_linkedin.PUBLICADO)
        self.assertIn("1 dia(s) seguidos", _texto(tela))
        celular.agir("post_do_dia", "marcar", {"id": post_id, "sit": post_linkedin.DESCARTADO}, {})
        self.assertIn("Ainda não há post de hoje", _texto(celular.agir("post_do_dia")))  # o descartado não conta

    def test_so_mexe_no_post_de_hoje_e_so_em_situacao_valida(self):
        hoje = self._rascunho()
        ontem = self._rascunho(date.today() - timedelta(days=1))
        for dados in ({"id": ontem, "sit": post_linkedin.PUBLICADO}, {"id": 999999, "sit": post_linkedin.PUBLICADO}, {"id": "abc", "sit": post_linkedin.PUBLICADO},
                      {"id": hoje, "sit": post_linkedin.RASCUNHO}, {"id": hoje, "sit": "Qualquer"}, {"id": hoje}):
            with self.assertRaises(ValueError, msg=str(dados)):
                celular.agir("post_do_dia", "marcar", dados, {})
        with self.assertRaises(ValueError):
            celular.agir("post_do_dia", "salvar", {"id": ontem}, {"texto": "mudado"})
        self.assertEqual((cand_db.post_obter(hoje)["status"], cand_db.post_obter(ontem)["status"]), (post_linkedin.RASCUNHO, post_linkedin.RASCUNHO))

    def test_link_grande_demais_fica_de_fora_em_vez_de_cortado(self):
        self._rascunho()
        with mock.patch.object(celular, "MAX_LINK", 40):
            tela = celular.agir("post_do_dia")
        self.assertIn("copie e cole no X", _texto(tela))
        self.assertFalse(any(b["t"] == "link" and "x.com" in b["url"] for b in tela["blocos"]))


class TestLinkNaoECortado(unittest.TestCase):
    def test_link_ate_o_limite_passa_inteiro_e_acima_dele_e_defeito(self):
        ok = "https://exemplo.com/" + "a" * (celular.MAX_LINK - len("https://exemplo.com/"))
        self.assertEqual(celular.validar(celular.tela("t", celular.link("x", ok)))["blocos"][0]["url"], ok)
        with self.assertRaises(ValueError):
            celular.validar(celular.tela("t", celular.link("x", ok + "a")))


if __name__ == "__main__":
    unittest.main()
