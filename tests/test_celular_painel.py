"""Celular: Painel do robô (modules/celular_painel.py): a tela, a pausa geral (Pausar e Retomar, com a confirmação do Retomar), os números de hoje e da
semana, o log com contatos escondidos e os limites do motor de telas. Tudo com banco e log temporários, sem rede e sem mandar nada."""
import ast
import os
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_painel as painel
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.motor as motor
import modules.pausa_geral as pausa_geral
import modules.whatsapp_seguranca as seguranca
from modules.utils import REGEX_EMAIL

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
FORMATO = "%Y-%m-%d %H:%M:%S"
ZEROS = "0" * 4  # Os telefones de exemplo são montados aqui: nenhum arquivo do projeto guarda número de telefone escrito por extenso
FONE_SO_DIGITOS = "61" + "9" + ZEROS + ZEROS
FONES = {"com DDD e parênteses": f"(61) 9{ZEROS}-{ZEROS}", "com +55": f"+55 61 9{ZEROS}-{ZEROS}", "só dígitos": FONE_SO_DIGITOS,
         "com 55 na frente": "55" + FONE_SO_DIGITOS, "celular sem DDD": f"9{ZEROS}-{ZEROS}", "fixo sem DDD": f"3{ZEROS[:3]}-{ZEROS}",
         "oito dígitos": "3" + "0" * 7, "nove dígitos": "9" + "0" * 8}
EMAILS = {"simples": "maria@example.com", "com +etiqueta": "joao.silva+vagas@empresa.test", "do WhatsApp": FONE_SO_DIGITOS + "@c.us"}
CAMINHO = r"C:\Users\usuario\Documentos\curriculo.pdf"
CHAVE_DO_GOOGLE = "AIza" + "a" * 30
TOKEN = "1234" + "5678" + ":" + "b" * 30


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    """Todo texto que a tela mostra, bloco por bloco (rótulos e explicações dos botões também)."""
    saida = []
    for b in tela["blocos"]:
        saida += [b[c] for c in ("texto", "rotulo") if c in b]
        saida += [x for i in b.get("itens", []) for x in (i["rotulo"], i["detalhe"])]
    return saida


def _tudo(tela):
    return "\n".join(_textos(tela))


def _toques(tela):
    """(rótulo, ação, dados, função) de tudo que dá para tocar: botões, opções e caixinhas."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] in ("botao", "marca"):
            achados.append((b["rotulo"], b["acao"], b["dados"], b.get("funcao")))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"], i.get("funcao")) for i in b["itens"]]
    return achados


def _texto_do_bloco(tela, titulo_da_secao):
    """O texto que vem logo depois da seção com esse título."""
    blocos = tela["blocos"]
    i = next(n for n, b in enumerate(blocos) if b["t"] == "secao" and b["texto"].startswith(titulo_da_secao))
    return blocos[i + 1]["texto"]


def _foto_do_banco():
    with closing(sqlite3.connect(cand_db._caminho_db)) as con:
        return list(con.iterdump())


def _candidatura(destino, dias_atras=0, **campos):
    return cand_db.registrar_candidatura(destino, data=(datetime.now() - timedelta(days=dias_atras)).strftime(FORMATO), **campos)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.pasta = os.path.dirname(os.path.abspath(cand_db._caminho_db))  # A pasta temporária do ambiente: o log do teste fica ao lado do banco
        for alvo, nome in ((pausa_geral, "print_log"), (seguranca, "print_log"), (seguranca.notificacoes, "notificar")):
            self._ligar(mock.patch.object(alvo, nome))
        # Como será depois da junção: a função na lista do celular, para o teste passar pelo motor de verdade
        self._ligar(mock.patch.object(celular, "ADAPTADORES", (*[a for a in celular.ADAPTADORES if a != "celular_painel"], "celular_painel")))
        self._ligar(mock.patch.dict(celular._cache, {"modulos": None}))

    def _ligar(self, patcher):
        mock_ = patcher.start()
        self.addCleanup(patcher.stop)
        return mock_

    def abrir(self):
        return celular.agir(painel.ID)

    def tocar(self, tela, parte):
        """Toca no primeiro botão cujo rótulo tem `parte` e devolve a tela seguinte, como a página faz (pelo motor de telas)."""
        _, acao, dados, funcao = next(b for b in _toques(tela) if parte in b[0])
        return celular.agir(funcao or painel.ID, acao, dados, {})

    def escrever_log(self, linhas):
        with open(os.path.join(self.pasta, painel.ARQUIVO_DO_LOG), "w", encoding="utf-8") as arquivo:
            arquivo.write("\n".join(linhas) + "\n")

    def sem_contato(self, tela):
        """Nenhum bloco, rótulo ou explicação tem número de 8 dígitos ou mais, nem e-mail inteiro."""
        for texto in _textos(tela):
            self.assertIsNone(re.search(r"\d{8,}", texto), texto)
            self.assertIsNone(re.search(REGEX_EMAIL, texto), texto)


class TestFuncao(Base):
    def test_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(painel.ID, r"^[a-z0-9_]{1,40}$")
        self.assertEqual((painel.ID, painel.TITULO), ("painel", "📊 Painel do robô"))
        self.assertGreaterEqual(len(painel.RESUMO), 25)
        self.assertTrue(callable(painel.abrir) and callable(painel.agir))

    def test_nao_repete_id_nem_emoji_de_outra_funcao(self):
        outras = [f for f in celular.funcoes() if f.ID != painel.ID]  # Ignora a própria: depois da junção ela também está na lista
        self.assertNotIn(painel.ID, [f.ID for f in outras])
        self.assertNotIn(painel.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_lupa_acha_a_funcao_pelas_palavras_do_painel(self):
        for palavra in ("painel", "robo", "estado", "numeros", "hoje", "semana", "follow-ups", "log", "pausar", "retomar", "parar"):
            with self.subTest(palavra):
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")  # O bloco de opções, não uma posição
                self.assertIn(painel.ID, [i.get("funcao") for i in lista["itens"]])

    def test_os_botoes_de_ir_para_apontam_para_funcoes_que_existem(self):
        destinos = {funcao for _, _, _, funcao in _toques(painel.abrir()) if funcao}
        self.assertEqual(destinos, {"fazer_hoje", "ajustes"})
        self.assertLessEqual(destinos, {f.ID for f in celular.funcoes()})


class TestTelaInicial(Base):
    def test_abre_com_tudo_no_lugar_e_dentro_dos_limites(self):
        tela = self.abrir()
        self.assertEqual(tela["titulo"], painel.TITULO)
        self.assertFalse(tela["manter"])  # Abrir leva para o topo
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        primeiro = tela["blocos"][0]
        self.assertEqual((primeiro["t"], primeiro["ok"]), ("aviso", True))
        self.assertIn("Nenhuma pausa ligada", primeiro["texto"])
        self.assertEqual([b["texto"][:8] for b in _blocos(tela, "secao")], ["⏸ Pausar", "⚙ Estado", "📊 Número", "🧾 Ativid", "Ir para"])
        pausas = [(r, a, d) for r, a, d, _ in _toques(tela) if a == "pausar"]
        self.assertEqual(pausas, [("⏸ Pausar 1 hora", "pausar", {"p": "1h"}), ("⏸ Pausar 4 horas", "pausar", {"p": "4h"}),
                                  ("⏸ Pausar até amanhã", "pausar", {"p": "amanha"})])
        self.assertIn(("🔄 Atualizar", "atualizar", {}, None), _toques(tela))
        self.assertIn(("▶ Retomar", "confirmar_retomar", {}, None), _toques(tela))

    def test_o_botao_retomar_do_painel_nunca_retoma_direto(self):
        self.assertNotIn("retomar", [a for _, a, _, _ in _toques(self.abrir())])  # Só a tela de confirmação tem a ação que retoma

    def test_banco_e_log_vazios_mostram_zeros_e_avisam(self):
        tela = self.abrir()
        numeros = _texto_do_bloco(tela, "📊")
        for esperado in ("enviados hoje: 0 (e-mail 0, WhatsApp 0)", "nos últimos 7 dias: 0", "Follow-ups esperando: 0 por e-mail, 0 pelo WhatsApp (desligado)",
                         "O app manda follow-up sozinho: não, ele só avisa", "Entrevistas nos próximos 7 dias: 0", "esperando você: 0"):
            self.assertIn(esperado, numeros)
        self.assertEqual(_texto_do_bloco(tela, "🧾"), "O log está vazio ou ainda não existe.")
        self.assertIn("• WhatsApp: desligado", _texto_do_bloco(tela, "⚙"))  # Mais linhas só se outro teste deixou horário ou atalho ligado

    def test_atualizar_mantem_a_posicao_da_rolagem_e_abrir_nao(self):
        self.assertTrue(celular.agir(painel.ID, "atualizar", {}, {})["manter"])
        self.assertTrue(self.tocar(self.abrir(), "Atualizar")["manter"])
        self.assertFalse(celular.agir(painel.ID)["manter"])

    def test_acao_estranha_ou_campos_estranhos_nao_derrubam(self):
        for acao in ("qualquer_coisa", "retomar_tudo", "x"):
            self.assertEqual(celular.agir(painel.ID, acao, {"lixo": [1, 2]}, {"busca": "x", 7: "y"})["titulo"], painel.TITULO)

    def test_so_le_o_banco_e_nada_sai_sozinho(self):
        _candidatura("rh@example.com", empresa="Empresa Alfa")
        antes = _foto_do_banco()
        with mock.patch.object(email_mgr, "enviar_mensagem") as enviar:
            self.abrir()
            self.tocar(self.abrir(), "Atualizar")
            self.tocar(self.abrir(), "Retomar")  # Só pede a confirmação
        self.assertEqual(_foto_do_banco(), antes)
        enviar.assert_not_called()
        self.assertEqual(self.ambiente.envios_whatsapp(), [])


class TestEstado(Base):
    def test_mostra_as_linhas_do_motor_sem_o_endereco_nem_o_codigo_da_pagina_do_celular(self):
        linhas = ["WhatsApp: monitorando a conversa 'Rainha'", "Gmail e sites: última às 08:12, próxima às 08:42", "Celular: http://192.168.0.10:8765 (código 123456)"]
        with mock.patch.object(motor, "linhas", return_value=linhas):
            tela = self.abrir()
        self.assertEqual(_texto_do_bloco(tela, "⚙"), "• WhatsApp: monitorando a conversa 'Rainha'\n• Gmail e sites: última às 08:12, próxima às 08:42")
        for escondido in ("Celular:", "123456", "192.168"):
            self.assertNotIn(escondido, _tudo(tela))

    def test_sem_linhas_diz_que_o_app_esta_aberto(self):
        with mock.patch.object(motor, "linhas", return_value=[]):
            self.assertEqual(_texto_do_bloco(self.abrir(), "⚙"), "• App aberto.")

    def test_com_a_pausa_geral_o_aviso_vem_de_cima_e_a_linha_do_motor_nao_repete(self):
        pausa_geral.parar(2)
        self.assertTrue(motor.linhas()[0].startswith("⛔ Pausa geral"))  # É a linha do motor que o painel tira da lista de baixo
        tela = self.abrir()
        self.assertIn("PAUSA GERAL ligada até", tela["blocos"][0]["texto"])
        self.assertNotIn("Pausa geral", _texto_do_bloco(tela, "⚙"))

    def test_linhas_do_estado_saem_escondidas_e_curtas(self):
        suja = f"WhatsApp: falou com {EMAILS['simples']} e {FONES['com DDD e parênteses']} " + "x" * 500
        with mock.patch.object(motor, "linhas", return_value=[suja]):
            tela = self.abrir()
        self.sem_contato(tela)
        texto = _texto_do_bloco(tela, "⚙")
        self.assertIn("[e-mail]", texto)
        self.assertIn("[telefone]", texto)
        self.assertLessEqual(len(texto), painel.MAX_LINHA + 2)


class TestPausaNoAviso(Base):
    def test_pausa_geral_ligada_e_desligada(self):
        fim = pausa_geral.parar(3)
        aviso = self.abrir()["blocos"][0]
        self.assertFalse(aviso["ok"])  # Vermelho: é o que está em destaque
        self.assertIn(f"⛔ PAUSA GERAL ligada até {fim:%d/%m às %H:%M}", aviso["texto"])
        pausa_geral.retomar()
        self.assertEqual(self.abrir()["blocos"][0]["ok"], True)

    def test_pausa_so_do_whatsapp_tambem_aparece_em_destaque(self):
        seguranca.pausar("teste", tipo=seguranca.TIPO_SUA, horas=2)
        aviso = self.abrir()["blocos"][0]
        self.assertFalse(aviso["ok"])
        self.assertIn("Envios pelo WhatsApp pausados até", aviso["texto"])
        self.assertIn("Pausa sua", aviso["texto"])
        self.assertNotIn("PAUSA GERAL", aviso["texto"])


class TestPausar(Base):
    def test_cada_botao_pede_as_horas_certas_a_pausa_geral(self):
        fim = datetime(2026, 12, 29, 9, 0)
        agora = datetime(2026, 12, 28, 15, 0)
        for rotulo, horas in (("1 hora", 1), ("4 horas", 4), ("até amanhã", 17)):  # Às 15h, as 8h de amanhã estão a 17 horas
            with self.subTest(rotulo), mock.patch.object(painel, "_agora", return_value=agora), mock.patch.object(pausa_geral, "parar", return_value=fim) as parar:
                tela = self.tocar(self.abrir(), rotulo)
            parar.assert_called_once_with(horas)
            self.assertEqual(tela["blocos"][0]["texto"], "✔ Pausa geral ligada até 29/12 às 09:00.")

    def test_pausar_de_verdade_liga_a_pausa_geral_e_a_do_whatsapp(self):
        tela = self.tocar(self.abrir(), "Pausar 1 hora")
        self.assertTrue(pausa_geral.ativa())
        self.assertAlmostEqual((pausa_geral.ate() - datetime.now()).total_seconds() / 3600, 1, delta=0.1)
        self.assertEqual(seguranca.pausa_ativa()["tipo"], seguranca.TIPO_SUA)  # O WhatsApp para junto
        self.assertTrue(tela["manter"])  # A página fica onde o dedo estava
        feito, destaque = tela["blocos"][0], tela["blocos"][1]
        self.assertTrue(feito["ok"] and feito["texto"].startswith("✔ Pausa geral ligada até"))
        self.assertFalse(destaque["ok"])
        self.assertIn("PAUSA GERAL ligada até", destaque["texto"])

    def test_pausar_de_novo_so_muda_o_prazo(self):
        self.tocar(self.abrir(), "Pausar 4 horas")
        self.tocar(self.abrir(), "Pausar 1 hora")
        self.assertAlmostEqual((pausa_geral.ate() - datetime.now()).total_seconds() / 3600, 1, delta=0.1)

    def test_nada_sai_ao_pausar(self):
        with mock.patch.object(email_mgr, "enviar_mensagem") as enviar:
            self.tocar(self.abrir(), "Pausar 4 horas")
        enviar.assert_not_called()
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_horas_ate_amanha(self):
        casos = {datetime(2026, 12, 28, 15, 0): 17, datetime(2026, 12, 28, 23, 59, 59): 9, datetime(2026, 12, 28, 7, 59): 25,
                 datetime(2026, 12, 28, 8, 0): 24, datetime(2026, 12, 28, 0, 0): 32, datetime(2026, 12, 31, 20, 30): 12}  # Virada do ano: amanhã é 01/01
        for agora, horas in casos.items():
            with self.subTest(agora=agora):
                self.assertEqual(painel.horas_ate_amanha(agora), horas)
                volta = (agora + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
                self.assertGreaterEqual(agora + timedelta(hours=horas), volta)  # Nunca acaba antes das 8h
                self.assertLess(agora + timedelta(hours=horas), volta + timedelta(hours=1))

    def test_dados_que_nao_estao_na_lista_levantam_erro_e_nada_pausa(self):
        for dados in ({}, {"p": "9h"}, {"p": 1}, {"p": None}, {"p": ["1h"]}, {"horas": 5}, {"p": "1H"}):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                celular.agir(painel.ID, "pausar", dados, {})
        self.assertFalse(pausa_geral.ativa())
        self.assertIsNone(seguranca.pausa_ativa())

    def test_banco_ocupado_ao_pausar_vira_aviso_e_o_painel_abre(self):
        with mock.patch.object(pausa_geral, "parar", side_effect=sqlite3.OperationalError("database is locked")):
            tela = self.tocar(self.abrir(), "Pausar 1 hora")
        self.assertFalse(tela["blocos"][0]["ok"])
        self.assertIn("Não consegui agora (OperationalError)", tela["blocos"][0]["texto"])
        self.assertEqual(len(_blocos(tela, "secao")), 5)  # O resto do painel está lá


class TestRetomar(Base):
    def test_o_botao_do_painel_so_pede_a_confirmacao(self):
        pausa_geral.parar(2)
        confirmacao = self.tocar(self.abrir(), "Retomar")
        self.assertTrue(pausa_geral.ativa())  # Um toque só não retoma
        self.assertFalse(celular.validar(confirmacao)["manter"])
        self.assertEqual(_toques(confirmacao), [("✅ Sim, retomar tudo", "retomar", {}, None), ("← Não, voltar", "abrir", {}, None)])
        self.assertIn(f"Pausa geral até {pausa_geral.ate():%d/%m às %H:%M}.", _tudo(confirmacao))
        self.assertIn("Se você pausou de propósito, não toque em Sim", _tudo(confirmacao))

    def test_o_segundo_toque_retoma_a_pausa_geral_e_a_do_whatsapp(self):
        pausa_geral.parar(2)
        tela = self.tocar(self.tocar(self.abrir(), "Retomar"), "Sim")
        self.assertFalse(pausa_geral.ativa())
        self.assertIsNone(seguranca.pausa_ativa())
        self.assertFalse(tela["manter"])  # É outra tela: começa no topo
        self.assertEqual(tela["blocos"][0]["texto"], "▶ Tudo retomado: a pausa geral e a do WhatsApp foram desligadas.")
        self.assertTrue(tela["blocos"][1]["ok"])  # O aviso de cima já está verde

    def test_nao_volta_ao_painel_e_a_pausa_continua(self):
        pausa_geral.parar(2)
        tela = self.tocar(self.tocar(self.abrir(), "Retomar"), "Não, voltar")
        self.assertTrue(pausa_geral.ativa())
        self.assertEqual(tela["titulo"], painel.TITULO)
        self.assertIn("PAUSA GERAL ligada até", tela["blocos"][0]["texto"])

    def test_sem_pausa_nao_ha_o_que_retomar_e_a_confirmacao_nao_tem_o_botao(self):
        confirmacao = self.tocar(self.abrir(), "Retomar")
        self.assertIn("Nenhuma pausa ligada agora", _tudo(confirmacao))
        self.assertNotIn("retomar", [a for _, a, _, _ in _toques(confirmacao)])
        self.assertEqual(_toques(confirmacao), [("← Voltar ao painel", "abrir", {}, None)])

    def test_pausa_so_do_whatsapp_tambem_pode_ser_retomada_com_a_confirmacao(self):
        seguranca.pausar("teste", tipo=seguranca.TIPO_SUA, horas=2)
        confirmacao = self.tocar(self.abrir(), "Retomar")
        self.assertIn("Envios do WhatsApp pausados até", _tudo(confirmacao))
        self.assertNotIn("AVISO do próprio WhatsApp", _tudo(confirmacao))
        self.tocar(confirmacao, "Sim")
        self.assertIsNone(seguranca.pausa_ativa())

    def test_pausa_por_aviso_do_whatsapp_traz_o_alerta_de_risco(self):
        seguranca.pausar("conta restrita", tipo=seguranca.TIPO_AVISO, horas=24)
        confirmacao = self.tocar(self.abrir(), "Retomar")
        risco = [b for b in _blocos(confirmacao, "aviso") if not b["ok"]]
        self.assertEqual(len(risco), 1)
        self.assertIn("AVISO do próprio WhatsApp", risco[0]["texto"])
        self.assertIn("pode arriscar a conta", risco[0]["texto"])
        self.assertTrue(pausa_geral.ativa() is False and seguranca.pausa_ativa() is not None)  # Ainda não retomou

    def test_conta_as_vagas_do_whatsapp_que_voltaram_para_a_agenda(self):
        pausa_geral.parar(2)
        for voltaram, esperado in ((3, "; 3 vaga(s) do WhatsApp voltaram para a agenda."), (0, ".")):
            with self.subTest(voltaram), mock.patch.object(pausa_geral, "retomar", return_value=voltaram):
                tela = celular.agir(painel.ID, "retomar", {}, {})
            self.assertEqual(tela["blocos"][0]["texto"], "▶ Tudo retomado: a pausa geral e a do WhatsApp foram desligadas" + esperado)

    def test_o_motivo_da_pausa_sai_escondido_na_confirmacao(self):
        seguranca.pausar(f"envio não entregue para {FONES['só dígitos']} ({EMAILS['simples']})", tipo=seguranca.TIPO_FALHAS, horas=2)
        confirmacao = self.tocar(self.abrir(), "Retomar")
        self.sem_contato(confirmacao)
        self.assertIn("[telefone]", _tudo(confirmacao))

    def test_banco_ocupado_na_confirmacao_vira_aviso_com_o_botao_de_voltar(self):
        with mock.patch.object(pausa_geral, "ate", side_effect=sqlite3.OperationalError("database is locked")):
            confirmacao = celular.agir(painel.ID, "confirmar_retomar", {}, {})
        self.assertIn("Não consegui ler a pausa agora (OperationalError)", _tudo(confirmacao))
        self.assertEqual([a for _, a, _, _ in _toques(confirmacao)], ["abrir"])

    def test_banco_ocupado_ao_retomar_vira_aviso_e_a_pausa_continua_valendo(self):
        pausa_geral.parar(2)
        with mock.patch.object(pausa_geral, "retomar", side_effect=sqlite3.OperationalError("database is locked")):
            tela = celular.agir(painel.ID, "retomar", {}, {})
        self.assertIn("Não consegui agora (OperationalError)", tela["blocos"][0]["texto"])
        self.assertTrue(pausa_geral.ativa())


class TestNumeros(Base):
    def montar_um_dia_cheio(self):
        """Hoje: 2 e-mails e 1 WhatsApp. Esperando follow-up: 1 e-mail e 1 WhatsApp. Uma resposta de ontem e outra de 10 dias atrás. Entrevistas: 2 em até
        7 dias, 1 em 10 dias, 1 cancelada e 1 que já passou. Uma resposta do robô esperando e outra já enviada."""
        config_mgr._current_config.update(followup_whatsapp_ativo=True)
        a = _candidatura("rh@example.com", empresa="Empresa Alfa")
        b = _candidatura("vagas@empresa.test", empresa="Empresa Beta")
        _candidatura(cand_db.PREFIXO_WHATSAPP + FONE_SO_DIGITOS, empresa="Empresa Gama")
        d = _candidatura("antigo@example.com", dias_atras=10, empresa="Empresa Delta")
        _candidatura(cand_db.PREFIXO_WHATSAPP + "62" + "9" + ZEROS + "1111", dias_atras=8, empresa="Empresa Epsilon")
        f = _candidatura("resposta@example.com", dias_atras=3, empresa="Empresa Zeta")
        g = _candidatura("velha@example.com", dias_atras=12, empresa="Empresa Eta")
        cand_db.registrar_resposta(f, "msg-f", (datetime.now() - timedelta(days=1)).strftime(FORMATO), "Recrutadora", "Re: vaga", cand_db.RESPONDEU)
        cand_db.registrar_resposta(g, "msg-g", (datetime.now() - timedelta(days=10)).strftime(FORMATO), "Recrutador", "Re: vaga", cand_db.RESPONDEU)
        agora = datetime.now().replace(hour=14, minute=0, second=0, microsecond=0)
        self.entrevistas = [agora + timedelta(days=2), agora + timedelta(days=3)]
        cand_db.agendar_entrevista(a, self.entrevistas[0], status=cand_db.ENTREVISTA_AGENDADA)
        cand_db.agendar_entrevista(b, self.entrevistas[1], status=cand_db.ENTREVISTA_A_CONFIRMAR)
        cand_db.agendar_entrevista(d, agora + timedelta(days=10), status=cand_db.ENTREVISTA_AGENDADA)
        cand_db.agendar_entrevista(f, datetime.now() + timedelta(days=1), status=cand_db.ENTREVISTA_CANCELADA)
        cand_db.agendar_entrevista(g, datetime.now() - timedelta(days=1), status=cand_db.ENTREVISTA_AGENDADA)
        cand_db.robo_salvar(None, candidatura_id=a, canal="E-mail", recebida_id="r1", situacao="Esperando você", resposta="Olá, tudo bem?")
        cand_db.robo_salvar(None, candidatura_id=b, canal="E-mail", recebida_id="r2", situacao="Enviada", resposta="Olá!")

    def test_conta_o_que_o_banco_tem(self):
        self.montar_um_dia_cheio()
        linhas = _texto_do_bloco(self.abrir(), "📊").split("\n")
        self.assertEqual(linhas, ["📨 Currículos enviados hoje: 3 (e-mail 2, WhatsApp 1)",
                                  "💬 Respostas de recrutadores nos últimos 7 dias: 1",
                                  "🔁 Follow-ups esperando: 1 por e-mail, 1 pelo WhatsApp",
                                  "   O app manda follow-up sozinho: não, ele só avisa",
                                  "📅 Entrevistas nos próximos 7 dias: 2",
                                  f"   • {self.entrevistas[0]:%d/%m %H:%M} · Empresa Alfa",
                                  f"   • {self.entrevistas[1]:%d/%m %H:%M} · Empresa Beta (a confirmar)",
                                  "🤖 Respostas do robô esperando você: 1"])

    def test_ler_tudo_isso_nao_grava_nada_no_banco(self):
        self.montar_um_dia_cheio()
        antes = _foto_do_banco()
        self.abrir()
        celular.agir(painel.ID, "atualizar", {}, {})
        self.assertEqual(_foto_do_banco(), antes)

    def test_follow_up_sozinho_e_as_chaves_desligadas_aparecem_na_linha(self):
        config_mgr._current_config.update(followup_envio_automatico=True, followup_ativo=False, followup_whatsapp_ativo=True)
        numeros = _texto_do_bloco(self.abrir(), "📊")
        self.assertIn("O app manda follow-up sozinho: SIM (desligue em ⚙ Ajustes rápidos)", numeros)
        self.assertIn("0 por e-mail (desligado), 0 pelo WhatsApp\n", numeros)

    def test_so_as_tres_primeiras_entrevistas_sao_listadas_mas_todas_contam(self):
        a = _candidatura("rh@example.com", empresa="Empresa Alfa")
        for dias in (1, 2, 3, 4, 5):
            cand_db.agendar_entrevista(a, datetime.now() + timedelta(days=dias, minutes=5), local="Sala")
        numeros = _texto_do_bloco(self.abrir(), "📊")
        self.assertIn("Entrevistas nos próximos 7 dias: 5", numeros)
        self.assertEqual(numeros.count("   • "), painel.ENTREVISTAS_NA_TELA)

    def test_nome_de_empresa_com_contato_sai_escondido(self):
        a = _candidatura("rh@example.com", empresa=f"Loja {FONES['com DDD e parênteses']} {EMAILS['simples']}")
        cand_db.agendar_entrevista(a, datetime.now() + timedelta(days=1), local="Sala")
        tela = self.abrir()
        self.sem_contato(tela)
        self.assertIn("Loja [telefone] [e-mail]", _tudo(tela))

    def test_cada_parte_se_vira_sozinha_quando_o_banco_esta_ocupado(self):
        ocupado = sqlite3.OperationalError("database is locked")
        for nome, alvo, atributo in (("os números", cand_db, "resumo_do_periodo"), ("o estado do robô", motor, "linhas"), ("a pausa", seguranca, "pausa_ativa")):
            with self.subTest(nome), mock.patch.object(alvo, atributo, side_effect=ocupado):
                tela = self.abrir()
            avisos = [b for b in _blocos(tela, "aviso") if "Não consegui ler" in b["texto"]]
            self.assertEqual(len(avisos), 1, nome)
            self.assertFalse(avisos[0]["ok"])
            self.assertIn(f"Não consegui ler {nome} agora (OperationalError). Toque em 🔄 Atualizar", avisos[0]["texto"])
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
            self.assertIn(("⏸ Pausar 1 hora", "pausar", {"p": "1h"}, None), _toques(tela))  # Os botões continuam lá

    def test_tudo_ocupado_ao_mesmo_tempo_ainda_abre(self):
        ocupado = sqlite3.OperationalError("database is locked")
        with mock.patch.object(cand_db, "resumo_do_periodo", side_effect=ocupado), mock.patch.object(motor, "linhas", side_effect=ocupado), \
                mock.patch.object(pausa_geral, "ate", side_effect=ocupado):
            tela = self.abrir()
        self.assertEqual(len([b for b in _blocos(tela, "aviso") if not b["ok"]]), 3)
        self.assertEqual(_texto_do_bloco(tela, "🧾"), "O log está vazio ou ainda não existe.")


class TestLog(Base):
    def test_mostra_as_ultimas_15_linhas_na_ordem_do_log(self):
        self.escrever_log([f"[28/12 10:00:{n:02d}] evento número {n}" for n in range(1, 21)])
        linhas = _texto_do_bloco(self.abrir(), "🧾").split("\n")
        self.assertEqual(len(linhas), 15)
        self.assertEqual((linhas[0], linhas[-1]), ("[28/12 10:00:06] evento número 6", "[28/12 10:00:20] evento número 20"))

    def test_log_curto_mostra_tudo_e_ignora_linhas_em_branco(self):
        self.escrever_log(["[28/12 10:00:01] primeira", "", "   ", "[28/12 10:00:02] segunda"])
        self.assertEqual(_texto_do_bloco(self.abrir(), "🧾"), "[28/12 10:00:01] primeira\n[28/12 10:00:02] segunda")

    def test_telefones_em_qualquer_formato_saem_escondidos(self):
        self.escrever_log([f"[28/12 14:30:{n:02d}] Follow-up enviado pelo WhatsApp para {valor}." for n, valor in enumerate(FONES.values())])
        tela = self.abrir()
        self.sem_contato(tela)
        texto = _texto_do_bloco(tela, "🧾")
        for nome, valor in FONES.items():
            self.assertNotIn(valor, texto, nome)
        self.assertEqual(len(texto.split("\n")), len(FONES))  # Cada linha continua lá, só sem o número
        self.assertTrue(all(("[telefone]" in l or "[número]" in l) for l in texto.split("\n")), texto)

    def test_emails_chaves_e_caminhos_saem_escondidos(self):
        sujos = [*EMAILS.values(), CHAVE_DO_GOOGLE, TOKEN, "senha=abc123", CAMINHO]
        self.escrever_log([f"[28/12 14:30:{n:02d}] Detalhe: {valor} fim." for n, valor in enumerate(sujos)])
        tela = self.abrir()
        self.sem_contato(tela)
        texto = _texto_do_bloco(tela, "🧾")
        for valor in (*EMAILS.values(), CHAVE_DO_GOOGLE, TOKEN, "abc123", "usuario", "curriculo.pdf"):
            self.assertNotIn(valor, texto)
        for marca in ("[e-mail]", "[segredo]", "[caminho]"):
            self.assertIn(marca, texto)

    def test_o_que_nao_e_contato_continua_legivel(self):
        legiveis = ["[28/12 14:30:01] Entrevista de 2026-12-28 14:00 confirmada", "[28/12 14:30:02] Vaga em https://www.empresa.test/vagas/123 lida",
                    "[28/12 14:30:03] Página do celular ligada em http://192.168.0.10:8765", "[28/12 14:30:04] 7 currículos, R$ 1.500,00 de pretensão"]
        self.escrever_log(legiveis)
        self.assertEqual(_texto_do_bloco(self.abrir(), "🧾"), "\n".join(legiveis))

    def test_linha_enorme_e_cortada_e_o_texto_cabe_no_motor_sem_o_motor_cortar(self):
        self.escrever_log([f"[28/12 10:00:{n:02d}] " + "x" * 5000 for n in range(20)])
        bruto = painel.abrir()
        linhas = _texto_do_bloco(bruto, "🧾").split("\n")
        self.assertEqual(len(linhas), 15)
        self.assertTrue(all(len(l) <= painel.MAX_LINHA for l in linhas))
        validada = celular.validar(bruto)
        self.assertEqual([b.get("texto") for b in validada["blocos"]], [b.get("texto") for b in bruto["blocos"]])  # O motor não cortou nada
        self.assertLessEqual(len(bruto["blocos"]), celular.MAX_BLOCOS)

    def test_log_com_bytes_invalidos_nao_derruba(self):
        with open(os.path.join(self.pasta, painel.ARQUIVO_DO_LOG), "wb") as arquivo:
            arquivo.write(b"[28/12 10:00:01] caf\xe9 queimado\n[28/12 10:00:02] seguinte\n")
        self.assertIn("[28/12 10:00:02] seguinte", _texto_do_bloco(self.abrir(), "🧾"))

    def test_o_log_lido_e_o_da_pasta_dos_dados_do_app(self):
        self.escrever_log(["[28/12 10:00:01] linha do log do app"])
        self.assertEqual(_texto_do_bloco(self.abrir(), "🧾"), "[28/12 10:00:01] linha do log do app")
        with tempfile.TemporaryDirectory() as outra:  # O caminho vem de apagar_dados.pasta_de_dados(): trocando a pasta, troca o log
            with open(os.path.join(outra, painel.ARQUIVO_DO_LOG), "w", encoding="utf-8") as arquivo:
                arquivo.write("[28/12 10:00:01] linha da outra pasta\n")
            with mock.patch.object(painel.apagar_dados, "pasta_de_dados", return_value=outra):
                self.assertEqual(_texto_do_bloco(self.abrir(), "🧾"), "[28/12 10:00:01] linha da outra pasta")

    def test_nenhum_bloco_da_tela_cheia_de_contatos_mostra_numero_ou_email(self):
        self.escrever_log([f"[28/12 14:30:{n:02d}] {valor}" for n, valor in enumerate([*FONES.values(), *EMAILS.values()])][-15:])
        with mock.patch.object(motor, "linhas", return_value=[f"WhatsApp: {FONES['só dígitos']}", f"Gmail: {EMAILS['simples']}"]):
            self.sem_contato(self.abrir())
            self.sem_contato(celular.agir(painel.ID, "atualizar", {}, {}))


class TestMascara(unittest.TestCase):
    def test_o_que_deve_sumir(self):
        for nome, valor in {**FONES, **EMAILS, "chave": CHAVE_DO_GOOGLE, "token": TOKEN, "caminho": CAMINHO, "caminho com barra": "C:/Users/usuario/cv.pdf"}.items():
            with self.subTest(nome):
                saida = painel._limpa(f"antes {valor} depois")
                self.assertNotIn(valor, saida)
                self.assertTrue(saida.startswith("antes ") and saida.endswith(" depois"), saida)
                self.assertIsNone(re.search(r"\d{8,}", saida))

    def test_o_que_deve_ficar(self):
        for texto in ("[28/12 14:30:01] ok", "2026-12-28 14:00", "https://www.empresa.test/vagas/123", "192.168.0.10:8765", "R$ 1.500,00", "7 de 10",
                      "Vaga #123 de Suporte", "10.000.000"):
            self.assertEqual(painel._limpa(texto), texto)

    def test_a_pontuacao_depois_do_caminho_fica(self):
        self.assertEqual(painel._limpa(r"Erro em (C:\Users\usuario\cv.pdf), tente de novo."), "Erro em ([caminho]), tente de novo.")
        self.assertEqual(painel._limpa(r"Não achei C:\Users\usuario\cv.pdf."), "Não achei [caminho].")

    def test_corta_no_limite(self):
        self.assertEqual(len(painel._limpa("a" * 1000)), painel.MAX_LINHA)
        self.assertEqual(painel._limpa(12345), "12345")  # Qualquer coisa vira texto


class TestArquivosDaFuncao(unittest.TestCase):
    ARQUIVOS = (os.path.join(PASTA_DOS_MODULOS, "celular_painel.py"), os.path.abspath(__file__))

    def test_modulo_sem_janela_sem_navegador_e_sem_ia(self):
        with open(self.ARQUIVOS[0], encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        importados = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                importados |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                importados.add(("modules." if no.level else "") + no.module)
        self.assertTrue(ast.get_docstring(arvore))
        self.assertEqual([i for i in importados if i.split(".")[0] in ("tkinter", "customtkinter", "selenium") or i.endswith("_gui")], [])
        self.assertEqual(importados & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())

    def test_arquivos_sem_numero_longo_dado_pessoal_nem_versao_do_app(self):
        for caminho in self.ARQUIVOS:
            with open(caminho, encoding="utf-8") as arquivo:
                codigo = arquivo.read()
            with self.subTest(os.path.basename(caminho)):
                self.assertIsNone(re.search(r"\d{9,}", codigo))
                self.assertIsNone(re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\(\d{2}\)\s?\d{4,5}-\d{4}|\b\d{4,5}-\d{4}\b", codigo))  # CPF e telefone
                self.assertIsNone(re.search(r"\b5\.0\.\d+\b", codigo))  # Número de versão do app
                for dominio in re.findall(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", codigo):  # Só e-mails de exemplo
                    self.assertTrue(dominio.endswith((".example", ".test", ".invalid", "example.com", "example.org")), dominio)
                for usuario in re.findall(r"[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s\"']+)", codigo):  # Só o usuário de exemplo
                    self.assertEqual(usuario.lower(), "usuario")


if __name__ == "__main__":
    unittest.main()
