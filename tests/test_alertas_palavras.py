"""Aviso de vaga por palavra-chave: as regras (escrever, repetir, limites, banco estragado), a conferência de um texto (palavra inteira, acento, "a + b", símbolos),
o aviso de verdade (uma vez só por vaga, teto por dia, aviso que falha, histórico), o gancho no ciclo dos sites, a tela do celular e a janela escondida. Tudo local:
pasta temporária, o aviso (e-mail ou Telegram) é trocado por um falso, sem internet, e nenhuma janela aparece na tela."""
import ast
import json
import os
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.alertas_palavras as ap
import modules.alertas_palavras_gui as gui
import modules.automacoes as automacoes
import modules.candidaturas as cand_db
import modules.celular_menu as celular_menu
import modules.celular_palavras as celular_palavras
import modules.celular_telas as celular
import modules.novas_funcoes_gui as novas_funcoes_gui

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
HOJE = datetime(2026, 12, 30, 9, 30)


def vaga(cargo, texto="", link="", empresa="Empresa Exemplo", origem="Site Exemplo", local="Brasília - DF"):
    return {"cargo": cargo, "texto": texto, "link": link or f"https://vagas.exemplo.com.br/{cargo.lower().replace(' ', '-')}", "empresa": empresa, "origem": origem, "local": local}


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        patch = mock.patch.object(ap.notificacoes, "notificar", return_value=True)
        self.notificar = patch.start()
        self.addCleanup(patch.stop)

    @staticmethod
    def textos(tela):
        partes = []
        for b in tela["blocos"]:
            partes += [b.get("texto") or "", b.get("rotulo") or ""] + [f"{i['rotulo']} {i['detalhe']}" for i in b.get("itens", [])]
            partes += [" | ".join(linha) for linha in (b["linhas"] if b["t"] == "tabela" else [])]
        return "\n".join(partes)

    @staticmethod
    def opcoes(tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    @staticmethod
    def avisos(tela):
        return [(b["texto"], b["ok"]) for b in tela["blocos"] if b["t"] == "aviso"]

    @staticmethod
    def campo(tela, nome):
        return next(b for b in tela["blocos"] if b["t"] == "campo" and b["nome"] == nome)


class TestRegras(Base):
    def test_normalizar_tira_acento_caixa_e_espaco_extra(self):
        self.assertEqual(ap.normalizar("  Gerência \n de   REDES "), "gerencia de redes")
        self.assertEqual(ap.normalizar(None), "")

    def test_limpar_regra_arruma_espacos_e_o_mais(self):
        self.assertEqual(ap.limpar_regra("  suporte+  Brasília "), "suporte + Brasília")
        self.assertEqual(ap.limpar_regra("+ zabbix +"), "zabbix")
        self.assertEqual(ap.limpar_regra(" + "), "")

    def test_erro_da_regra(self):
        self.assertEqual(ap.erro_da_regra("zabbix"), "")
        self.assertEqual(ap.erro_da_regra("active directory"), "")
        self.assertEqual(ap.erro_da_regra("a1 + b2 + c3 + d4"), "")
        self.assertIn("pelo menos uma palavra", ap.erro_da_regra(""))
        self.assertIn("no máximo 4 palavras", ap.erro_da_regra("a1 + b2 + c3 + d4 + e5"))
        self.assertIn("pelo menos 2 letras", ap.erro_da_regra("x"))
        self.assertIn("pelo menos 2 letras", ap.erro_da_regra("suporte + x"))
        self.assertEqual(ap.erro_da_regra("c#"), "")
        self.assertIn("no máximo 40 letras", ap.erro_da_regra("a" * 41))
        self.assertEqual(ap.erro_da_regra("a" * 40), "")

    def test_adicionar_varias_de_uma_vez_na_ordem(self):
        entraram, frase = ap.adicionar("zabbix, Active Directory;  suporte + Brasília\n\n .net ")
        self.assertEqual(entraram, 4)
        self.assertEqual(ap.regras(), ["zabbix", "Active Directory", "suporte + Brasília", ".net"])
        self.assertIn("Entrou na lista", frase)
        entraram, _ = ap.adicionar("grafana")
        self.assertEqual((entraram, ap.regras()[-1]), (1, "grafana"))

    def test_adicionar_recusa_repetida_mesmo_com_outra_grafia(self):
        ap.adicionar("Brasília")
        entraram, frase = ap.adicionar("BRASILIA, brasília ,  Brasilia  ")
        self.assertEqual((entraram, ap.regras()), (0, ["Brasília"]))
        self.assertIn("já está na lista", frase)

    def test_adicionar_recusa_a_ruim_e_aceita_as_outras(self):
        entraram, frase = ap.adicionar("x, zabbix, a1 + b2 + c3 + d4 + e5, grafana")
        self.assertEqual((entraram, ap.regras()), (2, ["zabbix", "grafana"]))
        self.assertIn("Entrou na lista: zabbix, grafana", frase)
        self.assertIn("pelo menos 2 letras", frase)
        self.assertIn("no máximo 4 palavras", frase)

    def test_limite_de_regras(self):
        ap.adicionar(", ".join(f"ferramenta{n}" for n in range(ap.MAX_REGRAS)))
        self.assertEqual(len(ap.regras()), ap.MAX_REGRAS)
        entraram, frase = ap.adicionar("mais uma")
        self.assertEqual((entraram, len(ap.regras())), (0, ap.MAX_REGRAS))
        self.assertIn("20 regras", frase)
        ap.remover("ferramenta3")
        self.assertEqual(ap.adicionar("mais uma")[0], 1)

    def test_adicionar_texto_vazio_explica(self):
        for vazio in ("", "   ", ",,;\n", None):
            entraram, frase = ap.adicionar(vazio)
            self.assertEqual(entraram, 0)
            self.assertIn("Escreva uma palavra", frase)
        self.assertEqual(ap.regras(), [])

    def test_texto_colado_gigante_so_le_o_comeco(self):
        entraram, _ = ap.adicionar(",".join(f"palavra{n}" for n in range(500)))
        self.assertEqual(entraram, ap.MAX_REGRAS)  # Cortado nos 40 primeiros pedaços e depois no limite de regras
        self.assertEqual(ap.regras()[0], "palavra0")

    def test_muitos_pedacos_ruins_nao_enchem_a_resposta(self):
        entraram, frase = ap.adicionar(",".join(["x"] * 500))
        self.assertEqual((entraram, frase.count("“x”")), (0, ap.MAX_ESCRITAS_POR_VEZ))

    def test_remover_ignora_grafia(self):
        ap.adicionar("Active Directory, zabbix")
        self.assertTrue(ap.remover("  active   DIRECTORY "))
        self.assertEqual(ap.regras(), ["zabbix"])
        self.assertFalse(ap.remover("active directory"))
        self.assertFalse(ap.remover(""))

    def test_banco_estragado_vira_lista_vazia(self):
        for lixo in ("{não é json", '{"a": 1}', "42", "null"):
            cand_db.meta_salvar(ap.CHAVE_REGRAS, lixo)
            self.assertEqual(ap.regras(), [])
            cand_db.meta_salvar(ap.CHAVE_HISTORICO, lixo)
            self.assertEqual(ap.historico(), [])
        self.assertEqual(ap.adicionar("zabbix")[0], 1)  # E dá para começar de novo

    def test_regra_mexida_a_mao_fora_dos_limites_nao_vale(self):
        cand_db.meta_salvar(ap.CHAVE_REGRAS, json.dumps(["a", 7, None, "+", "zabbix", "a1 + b2 + c3 + d4 + e5"]))
        self.assertEqual(ap.regras(), ["zabbix"])  # Uma letra casaria com quase tudo: não avisa

    def test_historico_estragado_ignora_o_que_nao_serve(self):
        cand_db.meta_salvar(ap.CHAVE_HISTORICO, json.dumps([{"id": "a"}, "texto", {"sem_id": 1}, {"id": ""}, 5]))
        self.assertEqual(ap.historico(), [{"id": "a"}])


class TestCasar(Base):
    def test_palavra_inteira_sql_nao_pega_mysql(self):
        self.assertEqual(ap.regras_que_casam("Conhecimento em MySQL e Oracle", ["sql"]), [])
        self.assertEqual(ap.regras_que_casam("Conhecimento em SQL Server", ["sql"]), ["sql"])
        self.assertEqual(ap.regras_que_casam("consultas sql, joins", ["sql"]), ["sql"])

    def test_acento_e_caixa_nao_importam(self):
        self.assertEqual(ap.regras_que_casam("Vaga em BRASILIA - DF", ["Brasília"]), ["Brasília"])
        self.assertEqual(ap.regras_que_casam("Analista de Suporte Técnico", ["suporte tecnico"]), ["suporte tecnico"])

    def test_mais_exige_as_duas_palavras(self):
        regra = "suporte + brasília"
        self.assertEqual(ap.regras_que_casam("Suporte N2 em Brasília", [regra]), [regra])
        self.assertEqual(ap.regras_que_casam("Suporte N2 em Goiânia", [regra]), [])
        self.assertEqual(ap.regras_que_casam("Analista em Brasília", [regra]), [])

    def test_simbolos_de_ti_valem(self):
        self.assertEqual(ap.regras_que_casam("Dev C# pleno", ["c#"]), ["c#"])
        self.assertEqual(ap.regras_que_casam("Dev .NET e C#", [".net"]), [".net"])
        self.assertEqual(ap.regras_que_casam("ASP.NET Core", [".net"]), [])  # Palavra inteira: escreva asp.net também
        self.assertEqual(ap.regras_que_casam("Vaga de abc# sênior", ["c#"]), [])
        self.assertEqual(ap.regras_que_casam("Node.js e CI/CD", ["node.js", "ci/cd"]), ["node.js", "ci/cd"])

    def test_quebra_de_linha_e_espaco_duplo_no_meio_da_frase(self):
        self.assertEqual(ap.regras_que_casam("Active\n  Directory e GPO", ["active directory"]), ["active directory"])

    def test_usa_a_lista_do_banco_quando_nao_vem_outra(self):
        ap.adicionar("zabbix, grafana")
        self.assertEqual(ap.regras_que_casam("Monitoramento com Zabbix"), ["zabbix"])
        self.assertEqual(ap.regras_que_casam("Monitoramento com Zabbix", ["grafana"]), [])

    def test_regra_sem_palavra_nunca_casa(self):
        self.assertEqual(ap.regras_que_casam("qualquer texto", ["", "+", " + "]), [])


class TestAvisar(Base):
    def test_sem_regras_nao_faz_nada(self):
        self.assertEqual(ap.avisar([vaga("Analista", "zabbix")]), [])
        self.notificar.assert_not_called()
        self.assertEqual(ap.historico(), [])

    def test_vaga_que_casa_avisa_e_entra_no_historico(self):
        ap.adicionar("zabbix")
        achadas = ap.avisar([vaga("Analista de Infra", "Monitoramento com Zabbix e Linux", origem="Gupy DF")], HOJE)
        self.assertEqual(len(achadas), 1)
        titulo, texto = self.notificar.call_args.args
        self.assertEqual(titulo, "🔔 Vaga com zabbix")
        for parte in ("Analista de Infra — Empresa Exemplo", "Brasília - DF", "Casou com: zabbix", "(Gupy DF)", "https://vagas.exemplo.com.br/analista-de-infra"):
            self.assertIn(parte, texto)
        self.assertEqual(self.notificar.call_args.kwargs, {"chave": "alerta_palavra:https://vagas.exemplo.com.br/analista-de-infra"})
        entrada = ap.historico()[0]
        self.assertEqual((entrada["cargo"], entrada["palavras"], entrada["avisada"], entrada["quando"]), ("Analista de Infra", ["zabbix"], True, "2026-12-30 09:30"))
        self.assertEqual(ap.quando_na_tela(entrada), "30/12 09:30")

    def test_so_a_vaga_que_casa_e_avisada(self):
        ap.adicionar("zabbix")
        achadas = ap.avisar([vaga("Auxiliar Administrativo", "Pacote Office"), vaga("Analista NOC", "Zabbix e Grafana"), vaga("Motorista", "CNH D")])
        self.assertEqual([a["cargo"] for a in achadas], ["Analista NOC"])
        self.assertEqual(self.notificar.call_count, 1)

    def test_a_palavra_pode_estar_so_no_cargo(self):
        ap.adicionar("noc")
        self.assertEqual(len(ap.avisar([vaga("Analista NOC", "")])), 1)

    def test_cada_vaga_e_avisada_uma_vez_so(self):
        ap.adicionar("zabbix")
        v = vaga("Analista", "zabbix")
        self.assertEqual(len(ap.avisar([v, dict(v)])), 1)  # Repetida na mesma lista
        self.assertEqual(ap.avisar([v]), [])  # E em outra leitura
        self.assertEqual(self.notificar.call_count, 1)
        self.assertEqual(len(ap.historico()), 1)

    def test_sem_link_a_vaga_e_o_cargo_com_a_empresa(self):
        ap.adicionar("zabbix")
        sem_link = {"cargo": "Analista", "empresa": "Empresa Exemplo", "texto": "zabbix", "link": ""}
        self.assertEqual(len(ap.avisar([sem_link])), 1)
        self.assertEqual(ap.avisar([sem_link]), [])
        outra = {"cargo": "Analista", "empresa": "Outra Empresa", "texto": "zabbix"}
        self.assertEqual(len(ap.avisar([outra])), 1)
        sem_nada = {"cargo": "", "empresa": "", "texto": "zabbix", "link": ""}
        self.assertEqual(ap.avisar([sem_nada]), [])  # Sem como saber se é repetida: não avisa

    def test_ignora_o_que_nao_e_vaga(self):
        ap.adicionar("zabbix")
        self.assertEqual(ap.avisar(["a", 5, None, ["zabbix"], {"cargo": "x"}]), [])
        self.assertEqual(ap.avisar(None), [])
        self.notificar.assert_not_called()

    def test_teto_por_dia_e_volta_no_dia_seguinte(self):
        ap.adicionar("zabbix")
        muitas = [vaga(f"Analista {n}", "zabbix") for n in range(ap.MAX_AVISOS_POR_DIA + 2)]
        achadas = ap.avisar(muitas, HOJE)
        self.assertEqual(len(achadas), ap.MAX_AVISOS_POR_DIA + 2)
        self.assertEqual(self.notificar.call_count, ap.MAX_AVISOS_POR_DIA)
        self.assertEqual([a["avisada"] for a in achadas].count(False), 2)  # As duas últimas só no histórico
        mais = ap.avisar([vaga("Analista extra", "zabbix")], HOJE + timedelta(hours=3))
        self.assertEqual((mais[0]["avisada"], self.notificar.call_count), (False, ap.MAX_AVISOS_POR_DIA))  # Mesmo dia: continua no teto
        amanha = ap.avisar([vaga("Analista de amanhã", "zabbix")], HOJE + timedelta(days=1))
        self.assertTrue(amanha[0]["avisada"])

    def test_aviso_recusado_nao_conta_para_o_teto(self):
        ap.adicionar("zabbix")
        self.notificar.return_value = False  # Avisos desligados ou limite por hora
        achadas = ap.avisar([vaga(f"Analista {n}", "zabbix") for n in range(ap.MAX_AVISOS_POR_DIA + 3)], HOJE)
        self.assertEqual(self.notificar.call_count, ap.MAX_AVISOS_POR_DIA + 3)  # Tentou todas: nenhuma gastou o teto
        self.assertFalse(any(a["avisada"] for a in achadas))
        self.assertEqual(len(ap.historico()), ap.MAX_AVISOS_POR_DIA + 3)

    def test_aviso_que_estoura_nao_perde_as_outras_vagas(self):
        ap.adicionar("zabbix")
        self.notificar.side_effect = [RuntimeError("Telegram caiu"), True]
        achadas = ap.avisar([vaga("Primeira", "zabbix"), vaga("Segunda", "zabbix")], HOJE)
        self.assertEqual([(a["cargo"], a["avisada"]) for a in achadas], [("Primeira", False), ("Segunda", True)])
        self.assertEqual(len(ap.historico()), 2)

    def test_historico_mais_novo_primeiro_e_com_limite(self):
        ap.adicionar("zabbix")
        for n in range(ap.MAX_HISTORICO + 5):
            ap.avisar([vaga(f"Analista {n}", "zabbix")], HOJE + timedelta(days=n))
        historico = ap.historico()
        self.assertEqual(len(historico), ap.MAX_HISTORICO)
        self.assertEqual(historico[0]["cargo"], f"Analista {ap.MAX_HISTORICO + 4}")
        self.assertEqual(historico[-1]["cargo"], "Analista 5")

    def test_link_enorme_nao_e_guardado_cortado(self):
        ap.adicionar("zabbix")
        longo = "https://vagas.exemplo.com.br/x?" + "a" * (ap.MAX_LINK_GUARDADO + 50)
        achadas = ap.avisar([vaga("Analista", "zabbix", link=longo)])
        self.assertEqual(len(achadas), 1)
        self.assertEqual(achadas[0]["link"], "")  # Cortar levaria para a vaga errada
        self.assertEqual(self.notificar.call_count, 1)
        self.assertIn(longo, self.notificar.call_args.args[1])  # No aviso o link vai inteiro
        self.assertEqual(ap.avisar([vaga("Analista", "zabbix", link=longo)]), [])  # E ainda não repete

    def test_campos_enormes_sao_cortados_no_historico(self):
        ap.adicionar("zabbix")
        achadas = ap.avisar([vaga("C" * 500, "zabbix", empresa="E" * 500, origem="O" * 500)])
        self.assertEqual((len(achadas[0]["cargo"]), len(achadas[0]["empresa"]), len(achadas[0]["origem"])), (120, 80, 40))

    def test_titulo_do_aviso_lista_ate_tres_regras(self):
        ap.adicionar("zabbix, grafana, linux, docker")
        ap.avisar([vaga("Analista", "Zabbix, Grafana, Linux e Docker")])
        self.assertEqual(self.notificar.call_args.args[0], "🔔 Vaga com zabbix, grafana, linux")
        self.assertIn("Casou com: zabbix, grafana, linux, docker", self.notificar.call_args.args[1])

    def test_resumo(self):
        self.assertEqual(ap.resumo(), "Nenhuma regra ainda")
        ap.adicionar("zabbix, grafana")
        self.assertEqual(ap.resumo(), "2 regra(s) na lista")
        ap.avisar([vaga("Analista", "zabbix")])
        self.assertEqual(ap.resumo(), "2 regra(s) na lista · 1 vaga(s) casaram nos últimos registros")

    def test_quando_na_tela_com_data_estragada(self):
        self.assertEqual(ap.quando_na_tela({"quando": "ontem"}), "")
        self.assertEqual(ap.quando_na_tela({}), "")


class TestGancho(Base):
    """O ciclo dos sites chama o aviso com o que o LinkedIn e os sites acharam; um defeito nele nunca derruba o ciclo."""

    def bloco(self, manual=True, economico=False, linkedin=(), sites=()):
        with mock.patch.object(automacoes.linkedin, "verificar_alertas", return_value=list(linkedin)), mock.patch.object(automacoes.vagas, "reler_fotos_guardadas"), \
                mock.patch.object(automacoes.fontes, "verificar_fontes", return_value=list(sites)), mock.patch.object(automacoes.newsletters, "verificar_newsletters", return_value=[]), \
                mock.patch.object(automacoes.agencias, "verificar", return_value=[]), mock.patch.object(automacoes.manutencao, "verificacao_semanal"), \
                mock.patch.object(automacoes.post_linkedin, "preparar_do_dia", return_value=5):
            return automacoes.bloco_sites(manual=manual, economico=economico)

    def test_as_vagas_do_linkedin_e_dos_sites_vao_para_o_aviso(self):
        a, b = vaga("Do LinkedIn", "zabbix"), vaga("Do site", "zabbix")
        with mock.patch.object(automacoes.alertas_palavras, "avisar") as avisar:
            resultado = self.bloco(linkedin=[a], sites=[b])
        avisar.assert_called_once_with([a, b])
        self.assertEqual((resultado["vagas_linkedin"], resultado["vagas_sites"]), ([a], [b]))  # O resultado do bloco não muda

    def test_na_bateria_fraca_so_o_linkedin(self):
        a = vaga("Do LinkedIn", "zabbix")
        with mock.patch.object(automacoes.alertas_palavras, "avisar") as avisar:
            resultado = self.bloco(manual=False, economico=True, linkedin=[a], sites=[vaga("Do site", "zabbix")])
        avisar.assert_called_once_with([a])
        self.assertEqual(resultado, {"vagas_linkedin": [a]})

    def test_defeito_no_aviso_nao_derruba_o_bloco(self):
        with mock.patch.object(automacoes.alertas_palavras, "avisar", side_effect=RuntimeError("quebrou")), mock.patch.object(automacoes, "print_log") as log:
            resultado = self.bloco(sites=[vaga("Do site", "zabbix")])
        self.assertEqual(resultado["post_id"], 5)  # O resto do bloco rodou
        self.assertTrue(any("avisos por palavra-chave" in str(c) for c in log.call_args_list))

    def test_de_ponta_a_ponta_a_vaga_nova_do_site_avisa(self):
        ap.adicionar("zabbix")
        self.bloco(sites=[vaga("Analista NOC", "Zabbix e Linux"), vaga("Motorista", "CNH D")])
        self.assertEqual(self.notificar.call_count, 1)
        self.assertEqual(self.notificar.call_args.args[0], "🔔 Vaga com zabbix")
        self.bloco(sites=[vaga("Analista NOC", "Zabbix e Linux")])  # Lida de novo: nada a mais
        self.assertEqual(self.notificar.call_count, 1)

    def test_texto_que_nao_e_vaga_no_resultado_passa_sem_erro(self):
        ap.adicionar("zabbix")
        self.assertEqual(self.bloco(sites=["a", "b"])["vagas_sites"], ["a", "b"])  # O teste antigo da bateria fraca devolve textos soltos
        self.notificar.assert_not_called()


class TestCelular(Base):
    def agir(self, acao, dados=None, campos=None):
        return celular.agir("palavras_chave", acao, dados or {}, campos or {})

    def test_tela_inicial_sem_regras_e_valida(self):
        tela = celular.validar(celular_palavras.abrir())
        texto = self.textos(tela)
        self.assertIn("Nenhuma regra ainda", texto)
        self.assertIn("Ainda nenhuma vaga casou", texto)
        self.assertIn("nunca se inscreve por você", texto)
        self.assertEqual(self.campo(tela, "regras")["valor"], "")
        self.assertEqual(self.opcoes(tela), [])

    def test_adicionar_mostra_as_regras_e_limpa_o_campo(self):
        tela = self.agir("adicionar", campos={"regras": "zabbix, suporte + Brasília"})
        self.assertEqual([i["rotulo"] for i in self.opcoes(tela)], ["🗑 zabbix", "🗑 suporte + Brasília"])
        self.assertTrue(all(i["acao"] == "tirar" for i in self.opcoes(tela)))
        self.assertEqual(self.avisos(tela)[0][1], True)
        self.assertIn("Entrou na lista", self.avisos(tela)[0][0])
        self.assertEqual(self.campo(tela, "regras")["valor"], "")
        self.assertTrue(tela["manter"])
        self.assertIn("Suas regras (2 de 20)", self.textos(tela))

    def test_adicionar_ruim_mantem_o_que_foi_escrito(self):
        tela = self.agir("adicionar", campos={"regras": "x"})
        self.assertEqual(self.avisos(tela)[0][1], False)
        self.assertEqual(self.campo(tela, "regras")["valor"], "x")
        self.assertEqual(ap.regras(), [])

    def test_adicionar_sem_campo_ou_com_campo_estranho(self):
        for campos in ({}, {"regras": 5}, {"regras": None}):
            tela = self.agir("adicionar", campos=campos)
            self.assertEqual(self.avisos(tela)[0][1], False)

    def test_o_que_estava_no_teste_volta_depois_de_adicionar(self):
        tela = self.agir("adicionar", campos={"regras": "zabbix", "anuncio": "texto que eu colei"})
        self.assertEqual(self.campo(tela, "anuncio")["valor"], "texto que eu colei")

    def test_tirar(self):
        ap.adicionar("zabbix, grafana")
        tela = self.agir("tirar", {"r": "zabbix"})
        self.assertEqual(ap.regras(), ["grafana"])
        self.assertIn("“zabbix” saiu da lista", self.avisos(tela)[0][0])
        tela = self.agir("tirar", {"r": "zabbix"})  # Toque repetido
        self.assertIn("já não estava", self.avisos(tela)[0][0])
        self.assertEqual(ap.regras(), ["grafana"])

    def test_tirar_com_dados_estranhos_e_defeito(self):
        for dados in ({}, {"r": 5}, {"r": ""}, {"r": "x" * 201}, {"r": ["a"]}):
            with self.assertRaises(ValueError):
                self.agir("tirar", dados)

    def test_testar_um_anuncio(self):
        ap.adicionar("zabbix, suporte + brasília")
        tela = self.agir("testar", campos={"anuncio": "Suporte N2 em Brasília, com Zabbix"})
        self.assertEqual(self.avisos(tela), [("✔ Avisaria: casou com zabbix, suporte + brasília.", True)])
        self.assertEqual(self.campo(tela, "anuncio")["valor"], "Suporte N2 em Brasília, com Zabbix")
        self.assertTrue(tela["manter"])
        tela = self.agir("testar", campos={"anuncio": "Motorista com CNH D"})
        self.assertEqual(self.avisos(tela), [("✘ Não avisaria: nenhuma regra apareceu nesse texto.", False)])

    def test_testar_sem_regras_ou_sem_texto(self):
        tela = self.agir("testar", campos={"anuncio": "zabbix"})
        self.assertIn("Ponha uma regra na lista primeiro", self.avisos(tela)[0][0])
        ap.adicionar("zabbix")
        for campos in ({}, {"anuncio": "  \n "}, {"anuncio": 5}):
            # O rótulo do campo também diz "Cole o texto de um anúncio": só o aviso conta
            self.assertEqual(self.avisos(self.agir("testar", campos=campos)), [("Cole o texto de um anúncio no campo acima.", False)])

    def test_acao_desconhecida_volta_para_a_tela_inicial(self):
        self.assertIn("Suas regras", self.textos(self.agir("inventada")))

    def test_historico_na_tela_com_tabela_e_link(self):
        ap.adicionar("zabbix")
        ap.avisar([vaga("Analista NOC", "zabbix", empresa="Rede Exemplo")], HOJE)
        tela = celular.validar(celular_palavras.abrir())
        tabela = next(b for b in tela["blocos"] if b["t"] == "tabela")
        self.assertEqual(tabela["colunas"], ["Quando", "Vaga", "Casou com", "Avisou"])
        self.assertEqual(tabela["linhas"], [["30/12 09:30", "Analista NOC — Rede Exemplo", "zabbix", "sim"]])
        links = [b for b in tela["blocos"] if b["t"] == "link"]
        self.assertEqual([(b["rotulo"], b["url"]) for b in links], [("🔗 Analista NOC", "https://vagas.exemplo.com.br/analista-noc")])
        self.assertNotIn("Ainda nenhuma vaga casou", self.textos(tela))

    def test_link_que_a_pagina_nao_aceita_fica_de_fora_sem_derrubar_a_tela(self):
        entradas = [{"id": str(n), "quando": "2026-12-30 09:30", "cargo": f"Vaga {n}", "empresa": "", "origem": "", "link": link, "palavras": ["zabbix"], "avisada": False}
                    for n, link in enumerate(("javascript:alert(1)", "ftp://exemplo.com/x", "https://exemplo.com/" + "a" * 2100, "", None, 7, "https://ok.exemplo.com/v"))]
        cand_db.meta_salvar(ap.CHAVE_HISTORICO, json.dumps(entradas))
        tela = celular.validar(celular_palavras.abrir())  # validar levanta ValueError se sobrar link ruim
        self.assertEqual([b["url"] for b in tela["blocos"] if b["t"] == "link"], ["https://ok.exemplo.com/v"])
        self.assertIn("não", next(b for b in tela["blocos"] if b["t"] == "tabela")["linhas"][0])

    def test_vinte_regras_e_trinta_avisos_cabem_na_tela(self):
        ap.adicionar(", ".join(f"ferramenta{n}" for n in range(20)))
        ap.avisar([vaga(f"Analista {n}", "ferramenta1") for n in range(40)], HOJE)
        tela = celular.validar(celular_palavras.abrir())
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertEqual(len(self.opcoes(tela)), 20)
        self.assertLessEqual(len([b for b in tela["blocos"] if b["t"] == "link"]), celular_palavras.MAX_LINKS)

    def test_regra_comprida_nao_estoura_o_rotulo(self):
        ap.adicionar(" + ".join(["a" * 40] * 4))
        tela = celular.validar(celular_palavras.abrir())
        self.assertLessEqual(len(self.opcoes(tela)[0]["rotulo"]), celular.MAX_ROTULO)
        self.assertEqual(self.opcoes(tela)[0]["dados"]["r"], ap.regras()[0])  # Mas o botão leva a regra inteira
        self.agir("tirar", self.opcoes(tela)[0]["dados"])
        self.assertEqual(ap.regras(), [])

    def test_o_emoji_do_titulo_nao_repete_o_de_outra_funcao(self):
        emoji = celular_palavras.TITULO.split(" ")[0]
        for nome in os.listdir(PASTA_DOS_MODULOS):
            if nome.startswith("celular_") and nome.endswith(".py") and nome != "celular_palavras.py":
                with open(os.path.join(PASTA_DOS_MODULOS, nome), encoding="utf-8") as arquivo:
                    for linha in arquivo:
                        if linha.startswith("TITULO = "):
                            self.assertNotIn(emoji, linha, nome)


class TestJanela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        for patch in (mock.patch.object(ctk, "CTkToplevel", Escondida), mock.patch.object(ap.notificacoes, "notificar", return_value=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def abrir(self):
        refs = gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    @staticmethod
    def escrever(caixa, texto):
        caixa.delete("1.0", "end")
        caixa.insert("1.0", texto)

    def test_abre_vazia_e_explica(self):
        refs = self.abrir()
        self.assertIn("Nenhuma regra ainda", refs["resumo"].cget("text"))
        self.assertEqual(refs["linhas_das_regras"], {})
        self.assertEqual(refs["tabela"].get_children(), ())

    def test_adicionar_pela_janela_mostra_a_regra_e_limpa_a_caixa(self):
        refs = self.abrir()
        self.escrever(refs["caixa_nova"], "zabbix, suporte + Brasília")
        self.assertEqual(refs["adicionar"](), 2)
        self.assertEqual(list(refs["linhas_das_regras"]), ["zabbix", "suporte + Brasília"])
        self.assertEqual(refs["caixa_nova"].get("1.0", "end").strip(), "")
        self.assertIn("Entrou na lista", refs["mensagem"].cget("text"))
        self.assertIn("2 regra(s) na lista", refs["resumo"].cget("text"))
        self.assertEqual(ap.regras(), ["zabbix", "suporte + Brasília"])

    def test_adicionar_ruim_mantem_o_texto_e_explica(self):
        refs = self.abrir()
        self.escrever(refs["caixa_nova"], "x")
        self.assertEqual(refs["adicionar"](), 0)
        self.assertEqual(refs["caixa_nova"].get("1.0", "end").strip(), "x")
        self.assertIn("pelo menos 2 letras", refs["mensagem"].cget("text"))

    def test_o_botao_adicionar_chama_o_mesmo_caminho(self):
        refs = self.abrir()
        self.escrever(refs["caixa_nova"], "grafana")
        refs["botao_adicionar"].invoke()
        self.assertEqual(ap.regras(), ["grafana"])

    def test_tirar_pelo_botao_da_regra(self):
        refs = self.abrir()
        ap.adicionar("zabbix, grafana")
        refs["atualizar"]()
        refs["linhas_das_regras"]["zabbix"].invoke()
        self.assertEqual(ap.regras(), ["grafana"])
        self.assertEqual(list(refs["linhas_das_regras"]), ["grafana"])
        self.assertIn("saiu da lista", refs["mensagem"].cget("text"))

    def test_testar_o_anuncio(self):
        refs = self.abrir()
        self.escrever(refs["caixa_anuncio"], "Vaga com Zabbix")
        self.assertEqual(refs["testar"](), [])
        self.assertIn("Ponha uma regra na lista primeiro", refs["resultado_teste"].cget("text"))
        ap.adicionar("zabbix")
        self.escrever(refs["caixa_anuncio"], "   ")
        refs["testar"]()
        self.assertIn("Cole o texto de um anúncio", refs["resultado_teste"].cget("text"))
        self.escrever(refs["caixa_anuncio"], "Vaga com Zabbix")
        refs["botao_testar"].invoke()
        self.assertIn("Avisaria: casou com zabbix", refs["resultado_teste"].cget("text"))
        self.escrever(refs["caixa_anuncio"], "Vaga de motorista")
        self.assertEqual(refs["testar"](), [])
        self.assertIn("Não avisaria", refs["resultado_teste"].cget("text"))

    def test_ultimos_avisos_na_tabela(self):
        ap.adicionar("zabbix")
        ap.avisar([vaga("Analista NOC", "zabbix", empresa="Rede Exemplo")], HOJE)
        refs = self.abrir()
        linhas = [refs["tabela"].item(i, "values") for i in refs["tabela"].get_children()]
        self.assertEqual([tuple(str(c) for c in l) for l in linhas], [("30/12 09:30", "Analista NOC — Rede Exemplo", "zabbix", "sim")])

    def test_botao_fechar_fecha(self):
        refs = self.abrir()
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())


class TestRegistro(Base):
    def test_esta_na_lista_de_novas_funcoes_e_na_busca(self):
        entrada = next(f for _, _, funcoes in novas_funcoes_gui.GRUPOS for f in funcoes if f[2] == "alertas_palavras_gui:abrir")
        self.assertIn("🔔", entrada[0])
        self.assertGreaterEqual(len(entrada[1]), 25)
        self.assertIn("alertas_palavras_gui", novas_funcoes_gui.MODULOS)
        self.assertTrue(novas_funcoes_gui.casa("palavra chave", novas_funcoes_gui._chave(entrada[0] + " " + entrada[3])))
        self.assertTrue(entrada[1].rstrip().endswith("Novo na 5.0.69."))
        titulos = [f[0].split(" ")[0] for _, _, funcoes in novas_funcoes_gui.GRUPOS for f in funcoes]
        self.assertEqual(titulos.count("🔔"), 1)

    def test_o_celular_conhece_e_o_menu_agrupa(self):
        self.assertIn("celular_palavras", celular.ADAPTADORES)
        self.assertIn("palavras_chave", [i for _, ids in celular_menu.GRUPOS for i in ids])
        lista = celular.agir("")
        self.assertIn(celular_palavras.TITULO, self.textos(lista))

    def test_modulos_de_regra_nao_usam_janela(self):
        for nome in ("alertas_palavras.py", "celular_palavras.py"):
            with open(os.path.join(PASTA_DOS_MODULOS, nome), encoding="utf-8") as arquivo:
                arvore = ast.parse(arquivo.read())
            importados = {n.names[0].name if isinstance(n, ast.Import) else (n.module or "") for n in ast.walk(arvore) if isinstance(n, (ast.Import, ast.ImportFrom))}
            self.assertFalse([m for m in importados if "tkinter" in m or "customtkinter" in m or m.endswith("_gui")], nome)


if __name__ == "__main__":
    unittest.main()
