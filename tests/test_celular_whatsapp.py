"""Celular: WhatsApp (modules/celular_whatsapp.py): o estado das vagas automáticas do WhatsApp só para ler (monitoramento, envio automático, pausa, envios de hoje contra o limite do dia,
vagas esperando horário, últimas vagas lidas e o log do WhatsApp com contatos escondidos). Nada aqui pode abrir o Chrome, iniciar o robô, entrar na conta nem mandar mensagem: cada função que
faria isso é trocada por um `mock` e a conferência no fim de cada teste exige que nenhuma tenha sido chamada. Banco e log são temporários; nomes, e-mails e telefones são inventados."""
import ast
import json
import os
import re
import sqlite3
import subprocess
import unittest
import webbrowser
from contextlib import closing
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.celular_telas as celular
import modules.celular_whatsapp as zap
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.email_manager as email_mgr
import modules.pausa_geral as pausa_geral
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

ADAPTADORES_REAIS = celular.ADAPTADORES  # A lista de verdade, antes de os testes trocarem por uma só com esta função
PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORMATO = "%Y-%m-%d %H:%M:%S"
NUMERO = "61" + "90000" + "4333"  # Montado aqui: um número comprido escrito direto no arquivo confunde a faxina de privacidade
NUMERO_FORMATADO = "(61) 90000-4333"
EMAIL = "joana.rh@example.com"
CHAVE_DO_GOOGLE = "AIza" + "a" * 30
CAMINHO = r"C:\Pasta\Exemplo\curriculo.pdf"
PALAVRAS_DA_LUPA = ("whatsapp", "monitoramento", "envio", "automatico", "pausa", "limite", "agenda", "vagas", "log", "lidas")
ARQUIVOS_REAIS = ("config.json", "profiles.json", "email_templates.json", "blocked_emails.json", "candidaturas.db", "autocandidato.log")
# O que abre o Chrome, inicia o robô, entra na conta ou manda mensagem, e o que liga, desliga ou retoma algo: nenhuma pode ser chamada
PROIBIDAS = ((wpp, "criar_driver"), (wpp, "iniciar_monitoramento_whatsapp_gerenciador_agora"), (wpp, "encerrar_monitoramento_whatsapp_agora"), (wpp, "ler_mensagens_antigas"),
             (wpp, "reabrir_se_der"), (wpp, "enfileirar_envio"), (wpp, "abrir_whatsapp_com_mensagem"), (vagas, "liberar_agendadas"), (vagas, "retomar_envios"),
             (vagas, "definir_envio_automatico"), (vagas, "aprovar_em_lote"), (vagas, "cancelar_envio"), (vagas, "enviar_pelo_whatsapp"), (seguranca, "pausar"),
             (seguranca, "retomar"), (pausa_geral, "parar"), (pausa_geral, "retomar"), (subprocess, "Popen"), (subprocess, "run"), (webbrowser, "open"))
MARCAS = ("⚙ Monitoramento", "📤 Envios e limites", "📅 Esperando horário", "📥 Últimas vagas lidas", "🧾 O log fala")  # As seções, na ordem da tela


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _tudo(tela):
    """A tela inteira como a página recebe (botões e dados também), para conferir que um contato não aparece em lugar nenhum."""
    return json.dumps(tela, ensure_ascii=False)


def _secao(tela, inicio):
    """Os textos da seção que começa com `inicio` (até a próxima seção), um por bloco."""
    achados, dentro = [], False
    for b in tela["blocos"]:
        if b["t"] == "secao":
            dentro = b["texto"].startswith(inicio)
        elif dentro and b["t"] == "texto":
            achados.append(b["texto"])
    return achados


def _depois_da_secao(tela, inicio):
    """O primeiro texto da seção que começa com `inicio`."""
    return _secao(tela, inicio)[0]


def _avisos(tela):
    return [b for b in tela["blocos"] if b["t"] == "aviso"]


def _foto_do_banco():
    with closing(sqlite3.connect(cand_db._caminho_db)) as con:
        return list(con.iterdump())


def _foto_dos_arquivos_reais():
    """Se existe, de quando é e quanto pesa cada arquivo de dados do app (o de verdade, na pasta do app, não o temporário do teste)."""
    achados = {}
    for nome in ARQUIVOS_REAIS:
        caminho = os.path.join(PASTA, nome)
        achados[nome] = (os.path.getmtime(caminho), os.path.getsize(caminho)) if os.path.exists(caminho) else None
    return achados


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.smtp, self.pasta, self.proibidas = SmtpFalso(), os.path.dirname(os.path.abspath(cand_db._caminho_db)), []
        for alvo, nome in PROIBIDAS:
            patcher = mock.patch.object(alvo, nome)
            self.proibidas.append((nome, patcher.start()))
            self.addCleanup(patcher.stop)
        for p in (mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp), mock.patch.object(celular, "ADAPTADORES", ("celular_painel", "celular_whatsapp")),
                  mock.patch.dict(celular._cache, {"modulos": None})):  # Só o painel (para onde o botão leva) e esta função na lista do celular
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._nenhuma_proibida_foi_chamada)

    def _nenhuma_proibida_foi_chamada(self):
        chamadas = [nome for nome, mock_ in self.proibidas if mock_.called]
        self.assertEqual(chamadas, [], "a tela do WhatsApp chamou o que abre, liga ou manda algo")
        self.assertEqual(self.smtp.enviados, [])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.assertEqual(self.ambiente.sessoes_whatsapp, [])

    def agir(self, acao="abrir", dados=None, campos=None):
        """O toque como a página manda: pelo motor de telas (que confere nome da ação, tamanho dos dados e a tela devolvida)."""
        return celular.agir("whatsapp", acao, dados or {}, campos or {})

    def whatsapp_hoje(self, quantos, dias=0):
        """Currículos mandados pelo WhatsApp `dias` antes de agora (ficam só no banco temporário). Devolve os ids."""
        data = (datetime.now() - timedelta(days=dias)).strftime(FORMATO)
        return [cand_db.registrar_candidatura("whatsapp:" + NUMERO, assunto="Candidatura", remetente="eu@example.com", empresa=f"Empresa {n}", vaga="Suporte", data=data)
                for n in range(quantos)]

    def vaga(self, **campos):
        return cand_db.registrar_vaga_recebida(**{"origem": "WhatsApp", "cargo": "Suporte N1", "empresa": "Clínica Vida", **campos})

    def escrever_log(self, linhas):
        with open(os.path.join(self.pasta, zap.celular_painel.ARQUIVO_DO_LOG), "w", encoding="utf-8") as arquivo:
            arquivo.write("\n".join(linhas) + "\n")


class TestTelaInicial(Base):
    def test_banco_e_log_vazios_abrem_com_zeros_e_dizem_que_nao_ha_nada(self):
        tela = self.agir()
        self.assertEqual(tela["titulo"], "💬 WhatsApp")
        self.assertFalse(tela["manter"])  # Abrir leva ao topo
        texto = _texto(tela)
        for esperado in ("Envios pelo WhatsApp hoje: 0 de 10 (restam 10)", "Nenhuma vaga esperando horário.", "0 vaga(s) · 0 enviada(s) · 0 esperando você · 0 agendada(s)",
                         "Nenhuma vaga lida ainda.", "Nenhuma linha do log fala de WhatsApp ainda"):
            self.assertIn(esperado, texto)
        self.assertEqual([a["texto"] for a in _avisos(tela)], ["✔ Nenhuma pausa ligada."])
        self.assertTrue(_avisos(tela)[0]["ok"])
        self.assertEqual([b["texto"][:len(m)] for b, m in zip((b for b in tela["blocos"] if b["t"] == "secao"), MARCAS)], list(MARCAS))
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)

    def test_atualizar_fica_onde_esta_e_qualquer_outra_acao_levanta_erro(self):
        self.assertTrue(self.agir("atualizar")["manter"])
        self.assertEqual([b["acao"] for b in self.agir()["blocos"] if b["t"] == "botao"], ["atualizar", "abrir"])
        for acao in ("pausar", "retomar", "iniciar", "enviar", "parar", "ligar", "qualquer_coisa"):  # Função só de leitura: não existe ação que mude ou mande algo
            with self.subTest(acao=acao):
                with self.assertRaises(ValueError):
                    self.agir(acao, {"id": 1})
        self.assertEqual(self.agir("atualizar", {"lixo": [1, 2]}, {"busca": "x", 7: "y"})["titulo"], "💬 WhatsApp")

    def test_o_botao_leva_ao_painel_do_robo_onde_se_pausa_e_se_retoma(self):
        tela = self.agir()
        botao = next(b for b in tela["blocos"] if b["t"] == "botao" and "Painel do robô" in b["rotulo"])
        self.assertEqual((botao["rotulo"], botao["acao"], botao["funcao"], botao["dados"]), ("⏸ Pausar ou retomar no Painel do robô", "abrir", "painel", {}))
        self.assertIn("painel", [f.ID for f in celular.funcoes()])
        self.assertEqual(celular.agir(botao["funcao"], botao["acao"], botao["dados"], {})["titulo"], "📊 Painel do robô")
        self.assertEqual([b["acao"] for b in tela["blocos"] if b["t"] in ("botao", "opcoes")], ["atualizar", "abrir"])  # Nada aqui pausa nem retoma


class TestMonitoramento(Base):
    def test_o_que_esta_ligado_nas_configuracoes(self):
        config_mgr._current_config.update(whatsapp_iniciar_ao_abrir=False, whatsapp_monitorar_respostas=False, whatsapp_modo=vagas.MODO_CONFIRMAR, nome_grupo_vagas=wpp.NOME_PADRAO_SEM_CONFIGURAR)
        desligado = _depois_da_secao(self.agir(), "⚙")
        for esperado in ("Iniciar o monitoramento ao abrir o app: desligado", "○ Monitor das vagas agora: parado", "Conversa das vagas: ainda não escolhida (sem ela o monitor não começa)",
                         "Envio automático das vagas: desligado: a vaga nova espera você clicar em “Enviar agora” no PC", "Acompanhar as respostas dos recrutadores pelo WhatsApp: desligado"):
            self.assertIn(esperado, desligado)
        config_mgr._current_config.update(whatsapp_iniciar_ao_abrir=True, whatsapp_monitorar_respostas=True, whatsapp_modo=vagas.MODO_AUTOMATICO, nome_grupo_vagas="Grupo Exemplo de Vagas")
        tela = self.agir()
        ligado = _depois_da_secao(tela, "⚙")
        for esperado in ("Iniciar o monitoramento ao abrir o app: ligado", "Conversa das vagas: escolhida\n", "Envio automático das vagas: ligado: a vaga nova sai sozinha, sem clique",
                         "pelo WhatsApp: ligado"):
            self.assertIn(esperado, ligado)
        self.assertNotIn("Grupo Exemplo", _tudo(tela))  # O nome da conversa não sai do PC
        config_mgr._current_config.update(nome_grupo_vagas="")
        self.assertIn("ainda não escolhida", _depois_da_secao(self.agir(), "⚙"))

    def test_o_monitor_rodando_agora_vem_do_estado_do_app_sem_iniciar_nada(self):
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=True) as espiao:
            self.assertIn("● Monitor das vagas agora: rodando", _depois_da_secao(self.agir(), "⚙"))
            espiao.assert_called()
        self.assertIn("○ Monitor das vagas agora: parado", _depois_da_secao(self.agir(), "⚙"))

    def test_sem_nenhuma_configuracao_usa_os_padroes_sem_derrubar_a_tela(self):
        config_mgr._current_config.clear()
        tela = self.agir()
        self.assertEqual([a for a in _avisos(tela) if not a["ok"]], [])  # Nenhuma parte falhou
        self.assertIn("Iniciar o monitoramento ao abrir o app: desligado", _texto(tela))
        self.assertIn("Envios pelo WhatsApp hoje: 0 de 10 (restam 10)", _texto(tela))


class TestPausas(Base):
    def test_pausa_do_whatsapp_com_ate_quando_e_o_motivo_sem_contato(self):
        ate = datetime.now() + timedelta(hours=3)
        cand_db.registrar_alerta_whatsapp(seguranca.TIPO_AVISO, f"Conta restrita: falar com {EMAIL} ou {NUMERO_FORMATADO} (chave {CHAVE_DO_GOOGLE})", ate)
        tela = self.agir()
        aviso = tela["blocos"][0]
        self.assertEqual((aviso["t"], aviso["ok"]), ("aviso", False))
        self.assertIn(f"⏸ Envios pelo WhatsApp pausados até {ate:%d/%m às %H:%M}. Aviso do WhatsApp: Conta restrita: falar com [e-mail] ou [telefone] (chave [segredo])", aviso["texto"])
        self.assertNotIn("Nenhuma pausa ligada", _texto(tela))
        self.assertNotIn("Proteção da conta:", _texto(tela))  # A faixa do PC repetiria a pausa
        for escondido in (EMAIL, "joana.rh", NUMERO_FORMATADO, NUMERO, "90000", CHAVE_DO_GOOGLE):
            self.assertNotIn(escondido, _tudo(tela))
        self.assertIn("Envios pelo WhatsApp hoje: 0 de 10", _texto(tela))  # Os números continuam à vista

    def test_pausa_que_ja_acabou_ou_que_voce_retomou_nao_aparece(self):
        cand_db.registrar_alerta_whatsapp(seguranca.TIPO_SUA, "pausa antiga", datetime.now() - timedelta(hours=1))
        self.assertEqual([a["texto"] for a in _avisos(self.agir())], ["✔ Nenhuma pausa ligada."])
        cand_db.registrar_alerta_whatsapp(seguranca.TIPO_FALHAS, "dois envios falharam", datetime.now() + timedelta(hours=2))
        self.assertIn("pausados até", _avisos(self.agir())[0]["texto"])
        cand_db.encerrar_alertas_whatsapp()  # O Retomar do Painel do robô
        self.assertEqual([a["texto"] for a in _avisos(self.agir())], ["✔ Nenhuma pausa ligada."])

    def test_pausa_geral_aparece_separada_e_as_duas_podem_estar_ligadas(self):
        fim = datetime.now() + timedelta(hours=5)
        cand_db.meta_salvar(pausa_geral.CHAVE, fim.strftime(FORMATO))
        so_geral = _avisos(self.agir())
        self.assertEqual([(a["texto"], a["ok"]) for a in so_geral], [(f"⛔ PAUSA GERAL ligada até {fim:%d/%m às %H:%M}: o app não manda nada pelo WhatsApp.", False)])
        cand_db.registrar_alerta_whatsapp(seguranca.TIPO_SUA, "pausa geral pedida por você", fim)
        dois = _avisos(self.agir())
        self.assertEqual(len(dois), 2)
        self.assertTrue(dois[0]["texto"].startswith("⛔ PAUSA GERAL") and dois[1]["texto"].startswith("⏸ Envios pelo WhatsApp pausados"))


class TestEnvios(Base):
    def test_envios_de_hoje_contra_o_limite_do_dia_contando_follow_up_e_o_que_esta_na_fila(self):
        a, *_ = self.whatsapp_hoje(3)
        self.whatsapp_hoje(1, dias=1)  # Ontem não conta
        cand_db.registrar_candidatura("rh@example.com", empresa="Loja Boa Ltda.")  # E-mail não conta
        self.assertIn("Envios pelo WhatsApp hoje: 3 de 10 (restam 7)", _texto(self.agir()))
        cand_db.registrar_followup(a, "")  # Follow-up pelo WhatsApp conta, como no limite do app
        self.vaga(decisao=cand_db.ENVIANDO_WHATSAPP, whatsapp=NUMERO)  # Na fila agora: também conta
        self.assertIn("Envios pelo WhatsApp hoje: 5 de 10 (restam 5)", _texto(self.agir()))
        self.assertEqual(cand_db.envios_whatsapp_hoje(), 5)  # O mesmo número do cabeçalho da página do PC
        config_mgr._current_config.update(limite_envios_whatsapp_dia=5)
        self.assertIn("Envios pelo WhatsApp hoje: 5 de 5 (restam 0)", _texto(self.agir()))
        config_mgr._current_config.update(limite_envios_whatsapp_dia=3)
        self.assertIn("5 de 3 (restam 0)", _texto(self.agir()))  # Passou do limite: nunca "restam" negativo

    def test_sem_limite_por_dia_e_com_o_limite_baixado_por_sinais_ruins(self):
        config_mgr._current_config.update(limite_envios_whatsapp_dia=0)
        self.assertIn("Envios pelo WhatsApp hoje: 0 (sem limite por dia)", _texto(self.agir()))
        config_mgr._current_config.update(limite_envios_whatsapp_dia=10)
        with mock.patch.object(seguranca, "print_log"):
            seguranca.registrar_sinal_ruim("envio não entregue")
        tela = self.agir()
        self.assertIn("Envios pelo WhatsApp hoje: 0 de 7 (restam 7)", _texto(tela))  # O limite que vale agora, não o configurado
        self.assertIn("limite ajustado para 75% do configurado", "\n".join(_secao(tela, "📤")))  # E a faixa do PC explica por quê

    def test_a_faixa_da_protecao_da_conta_e_a_mesma_da_pagina_do_pc(self):
        config_mgr._current_config.update(whatsapp_hora_inicio=7, whatsapp_hora_fim=21)
        meio_dia, noite = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0), datetime.now().replace(hour=23, minute=0, second=0, microsecond=0)
        for agora, esperado in ((meio_dia, "🛡 Proteção da conta: 0 envio(s) na última hora (máx. 5), 0 hoje (máx. 10), envios das 7h às 21h"),
                                (noite, "🌙 Fora do horário de envio (das 7h às 21h): as vagas do WhatsApp ficam agendadas")):
            with self.subTest(agora=agora.hour), mock.patch.object(zap, "_agora", return_value=agora):
                tela = self.agir()
                self.assertEqual(_secao(tela, "📤")[1], seguranca.resumo(agora)[0])  # Exatamente o texto que a página do PC mostra
                self.assertIn(esperado, _secao(tela, "📤")[1])


class TestAgenda(Base):
    def test_vagas_agendadas_com_o_horario_e_o_contato_escondido(self):
        depois = datetime.now() + timedelta(hours=5)
        self.vaga(cargo="Suporte N1", empresa="Clínica Vida", whatsapp=NUMERO, decisao=cand_db.AGENDADA_WHATSAPP, enviar_depois_de=depois)
        self.vaga(cargo="Analista de TI", empresa="Loja Boa Ltda.", email=EMAIL, decisao=cand_db.AGENDADA_WHATSAPP, enviar_depois_de=datetime.now() - timedelta(hours=1))
        self.vaga(cargo="Já enviada", decisao=vagas.ENVIADA, whatsapp=NUMERO)  # Não está na agenda
        tela = self.agir()
        self.assertIn("📅 Esperando horário na agenda (2)", _texto(tela))
        agenda = _depois_da_secao(tela, "📅")
        self.assertEqual(agenda.split("\n"), [f"• Suporte N1 — Clínica Vida · WhatsApp final 4333 · a partir de {depois:%d/%m às %H:%M}",
                                              "• Analista de TI — Loja Boa Ltda. · j***@example.com · sai quando o horário e os limites deixarem"])
        for escondido in (EMAIL, "joana.rh", NUMERO, NUMERO_FORMATADO, "90000"):
            self.assertNotIn(escondido, _tudo(tela))

    def test_a_agenda_mostra_so_as_primeiras_e_diz_quantas_faltam(self):
        for n in range(zap.MAX_AGENDADAS + 3):
            self.vaga(cargo=f"Vaga {n:02d}", decisao=cand_db.AGENDADA_WHATSAPP, whatsapp=NUMERO)
        tela = self.agir()
        self.assertEqual(_depois_da_secao(tela, "📅").count("\n") + 1, zap.MAX_AGENDADAS)
        self.assertIn(f"📅 Esperando horário na agenda ({zap.MAX_AGENDADAS + 3})", _texto(tela))
        self.assertIn("E mais 3: veja todas na página WhatsApp do PC.", _texto(tela))


class TestVagasLidas(Base):
    def test_as_10_mais_novas_primeiro_com_cargo_empresa_origem_decisao_e_contato_escondido(self):
        decisoes = [vagas.ENVIADA] * 2 + [vagas.AGUARDANDO, vagas.LIMITE] + [vagas.AGENDADA] * 3 + ["Ignorada"] * 4 + [vagas.PRESENCIAL]  # 12 vagas
        contatos = [{"email": EMAIL}, {"whatsapp": NUMERO}, {"link": "https://empresa.gupy.io/jobs/9?token=abc"}, {}]
        for n, decisao in enumerate(decisoes):
            self.vaga(cargo=f"Vaga {n:02d}", empresa=f"Empresa {n:02d}", decisao=decisao, **contatos[n % 4])
        tela = self.agir()
        resumo, lidas = _secao(tela, "📥")
        self.assertEqual(resumo, "12 vaga(s) · 2 enviada(s) · 2 esperando você · 3 agendada(s)")
        linhas = lidas.split("\n")
        self.assertEqual([re.search(r"Vaga (\d\d)", linha).group(1) for linha in linhas], [f"{n:02d}" for n in range(11, 1, -1)])  # 11 ... 02: a 01 e a 00 ficam de fora
        self.assertEqual(len(linhas), zap.MAX_VAGAS)
        sem_hora = [re.sub(r"^• \d\d/\d\d \d\d:\d\d · ", "", linha) for linha in linhas]
        self.assertEqual(sem_hora[:4], ["Vaga 11 — Empresa 11 · WhatsApp · Presencial · Presencial", "Vaga 10 — Empresa 10 · WhatsApp · Ignorada · Link (empresa.gupy.io)",
                                        "Vaga 09 — Empresa 09 · WhatsApp · Ignorada · WhatsApp final 4333", "Vaga 08 — Empresa 08 · WhatsApp · Ignorada · j***@example.com"])
        self.assertEqual(sem_hora[4], "Vaga 07 — Empresa 07 · WhatsApp · Ignorada · sem contato")
        self.assertEqual(sem_hora[-1], "Vaga 02 — Empresa 02 · WhatsApp · Aguardando você · Link (empresa.gupy.io)")
        for escondido in (EMAIL, "joana.rh", NUMERO, "90000", "token=abc", "/jobs/9"):
            self.assertNotIn(escondido, _tudo(tela))

    def test_telefone_e_email_escritos_no_cargo_e_na_empresa_saem_escondidos(self):
        self.vaga(cargo=f"Atendente (ligar {NUMERO_FORMATADO})", empresa=f"Loja Boa {EMAIL}", whatsapp=NUMERO, origem=f"Grupo {NUMERO}")
        tela = self.agir()
        self.assertIn("Atendente (ligar [telefone]) — Loja Boa [e-mail]", _texto(tela))
        for escondido in (EMAIL, "joana.rh", NUMERO, NUMERO_FORMATADO, "90000"):
            self.assertNotIn(escondido, _tudo(tela))

    def test_vaga_sem_nenhum_dado_e_sem_horario_nao_quebra_a_tela(self):
        cand_db.registrar_vaga_recebida()  # Tudo vazio
        self.vaga(cargo="", empresa="", decisao=cand_db.AGENDADA_WHATSAPP)
        tela = self.agir()
        self.assertEqual([a for a in _avisos(tela) if not a["ok"]], [])
        self.assertIn("Vaga sem título · — · Recebida · sem contato", _texto(tela))
        self.assertIn("• Vaga sem título · sem contato · sai quando o horário e os limites deixarem", _depois_da_secao(tela, "📅"))


class TestLog(Base):
    def test_so_as_linhas_do_whatsapp_com_contato_chave_e_caminho_escondidos(self):
        self.escrever_log(["2026-12-28 09:00:00 Gmail: verificação concluída", f"2026-12-28 09:01:00 WhatsApp: vaga lida de {EMAIL} ({NUMERO_FORMATADO})",
                           f"2026-12-28 09:02:00 whatsapp: erro com {CAMINHO} e chave {CHAVE_DO_GOOGLE}", "2026-12-28 09:03:00 Follow-up: nada a fazer",
                           "2026-12-28 09:04:00 ⛔ WhatsApp: envios pausados"])
        tela = self.agir()
        log = _depois_da_secao(tela, "🧾")
        self.assertEqual(log.split("\n"), ["2026-12-28 09:01:00 WhatsApp: vaga lida de [e-mail] ([telefone])", "2026-12-28 09:02:00 whatsapp: erro com [caminho] e chave [segredo]",
                                           "2026-12-28 09:04:00 ⛔ WhatsApp: envios pausados"])  # A mais nova fica embaixo
        for escondido in (EMAIL, NUMERO_FORMATADO, CAMINHO, CHAVE_DO_GOOGLE, "Exemplo"):
            self.assertNotIn(escondido, _tudo(tela))

    def test_mostra_so_as_12_ultimas_linhas_e_aguenta_log_ilegivel(self):
        self.escrever_log([f"2026-12-28 09:{n:02d}:00 WhatsApp: linha {n:02d}" for n in range(20)])
        linhas = _depois_da_secao(self.agir(), "🧾").split("\n")
        self.assertEqual([l[-2:] for l in linhas], [f"{n:02d}" for n in range(8, 20)])
        self.assertEqual(len(linhas), zap.LINHAS_DO_LOG)
        with open(os.path.join(self.pasta, zap.celular_painel.ARQUIVO_DO_LOG), "wb") as arquivo:
            arquivo.write(b"\xff\xfe\x00 whatsapp \xc3\x28 ruim\n" + b"x" * 5000 + b" whatsapp " + b"y" * 5000 + b"\n")
        linhas = _depois_da_secao(self.agir(), "🧾").split("\n")
        self.assertEqual(len(linhas), 2)
        self.assertTrue(all(len(l) <= zap.celular_painel.MAX_LINHA for l in linhas))  # Linha enorme sai cortada

    def test_log_que_nao_existe_diz_que_nao_ha_linhas(self):
        self.assertFalse(os.path.exists(os.path.join(self.pasta, zap.celular_painel.ARQUIVO_DO_LOG)))
        self.assertIn("Nenhuma linha do log fala de WhatsApp ainda (ou o log está vazio).", _texto(self.agir()))


class TestFalhas(Base):
    def test_cada_parte_se_vira_sozinha_quando_a_leitura_falha(self):
        erro = sqlite3.OperationalError("database is locked: C:\\Pasta\\Exemplo\\banco.db")
        casos = ((pausa_geral, "ate", {"as pausas"}), (wpp, "monitoramento_ativo", {"o monitoramento"}), (cand_db, "envios_whatsapp_hoje", {"a proteção da conta"}),
                 (cand_db, "vagas_agendadas", {"a agenda", "a proteção da conta"}),  # A faixa do PC também conta as agendadas
                 (cand_db, "listar_vagas_recebidas", {"as vagas lidas"}), (diagnostico, "ler_log", {"o log"}))
        todas = {"as pausas", "o monitoramento", "a proteção da conta", "a agenda", "as vagas lidas", "o log"}
        for alvo, nome, caem in casos:
            with self.subTest(nome), mock.patch.object(alvo, nome, side_effect=erro):
                tela = self.agir()
                falhas = {re.search(r"Não consegui ler (.+) agora \(OperationalError\)", a["texto"]).group(1) for a in _avisos(tela) if not a["ok"]}
                self.assertEqual(falhas, caem)
                for parte, marca in zip(("o monitoramento", "a proteção da conta", "a agenda", "as vagas lidas", "o log"), MARCAS):
                    self.assertEqual(marca in _texto(tela), parte not in caem, parte)  # Só a parte que falhou some; as outras continuam
                self.assertIn("⏸ Pausar ou retomar no Painel do robô", [b["rotulo"] for b in tela["blocos"] if b["t"] == "botao"])  # O botão e o Atualizar ficam
                self.assertIn("🔄 Atualizar", [b["rotulo"] for b in tela["blocos"] if b["t"] == "botao"])
                for vazado in ("locked", "Exemplo", "banco.db"):
                    self.assertNotIn(vazado, _tudo(tela))  # Só o nome do erro, nunca o texto dele (que pode ter caminho)
        self.assertEqual(todas, {"as pausas", "o monitoramento", "a proteção da conta", "a agenda", "as vagas lidas", "o log"})

    def test_tudo_falhando_ao_mesmo_tempo_ainda_abre_a_tela(self):
        erro = sqlite3.OperationalError("database is locked")
        with (mock.patch.object(cand_db, "_conexao", side_effect=erro), mock.patch.object(config_mgr, "get_config", side_effect=erro),
              mock.patch.object(diagnostico, "ler_log", side_effect=erro), mock.patch.object(wpp, "monitoramento_ativo", side_effect=erro)):
            tela = self.agir()
        self.assertEqual(len(_avisos(tela)), 6)
        self.assertEqual([b["rotulo"] for b in tela["blocos"] if b["t"] == "botao"], ["🔄 Atualizar", "⏸ Pausar ou retomar no Painel do robô"])


class TestSoLeitura(Base):
    def test_nada_muda_no_banco_na_configuracao_nem_nos_arquivos_do_app(self):
        self.whatsapp_hoje(2)
        self.vaga(decisao=cand_db.AGENDADA_WHATSAPP, whatsapp=NUMERO, enviar_depois_de=datetime.now() + timedelta(hours=1))
        cand_db.registrar_alerta_whatsapp(seguranca.TIPO_AVISO, "aviso", datetime.now() + timedelta(hours=1))
        self.escrever_log(["2026-12-28 09:00:00 WhatsApp: monitorando"])
        banco, configuracao, arquivos, log = _foto_do_banco(), dict(config_mgr._current_config), _foto_dos_arquivos_reais(), open(os.path.join(self.pasta, "autocandidato.log"), "rb").read()
        for _ in range(3):
            self.agir()
            self.agir("atualizar")
        self.assertEqual(_foto_do_banco(), banco)
        self.assertEqual(dict(config_mgr._current_config), configuracao)
        self.assertEqual(_foto_dos_arquivos_reais(), arquivos)  # Nem config.json, nem perfis, nem o banco ou o log de verdade
        self.assertEqual(open(os.path.join(self.pasta, "autocandidato.log"), "rb").read(), log)

    def test_o_modulo_so_toca_no_que_le_estado_e_nunca_no_que_abre_o_whatsapp(self):
        with open(os.path.join(PASTA, "modules", "celular_whatsapp.py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        usados = lambda apelido: {n.attr for n in ast.walk(arvore) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == apelido}
        self.assertEqual(usados("wpp"), {"monitoramento_ativo", "NOME_PADRAO_SEM_CONFIGURAR"})
        self.assertEqual(usados("vagas"), {"envio_automatico_ligado", "PRESENCIAL", "ENVIADA", "AGUARDANDO", "LIMITE", "AGENDADA"})
        self.assertEqual(usados("seguranca"), {"pausa_ativa", "resumo", "_limites"})
        self.assertEqual(usados("pausa_geral"), {"ate"})
        self.assertEqual(usados("cand_db"), {"dominio_do_link", "envios_whatsapp_hoje", "vagas_agendadas", "listar_vagas_recebidas"})
        importados = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                importados |= {a.name.split(".")[0] for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                importados.add(no.module.split(".")[0])
        self.assertEqual(importados & {"selenium", "subprocess", "webbrowser", "requests", "socket", "smtplib", "yagmail", "threading"}, set())


class TestLimitesDoMotor(Base):
    def test_muita_coisa_no_banco_e_no_log_cabe_na_tela_do_celular(self):
        for n in range(400):
            self.vaga(cargo="Cargo " * 300, empresa="Empresa " * 300, email=EMAIL, origem="Origem " * 300, decisao=cand_db.AGENDADA_WHATSAPP if n % 2 else vagas.ENVIADA,
                      motivo="Motivo " * 300)
        self.escrever_log([f"2026-12-28 09:00:00 WhatsApp: {'texto ' * 500} {n}" for n in range(300)])
        tela = self.agir()
        self.assertLessEqual(len(celular.validar(tela)["blocos"]), celular.MAX_BLOCOS)
        for b in tela["blocos"]:
            if "texto" in b:
                self.assertLess(len(b["texto"]), celular.MAX_TEXTO, b["texto"][:40])  # O motor cortaria sem avisar
            if b["t"] == "botao":
                self.assertLessEqual(len(b["rotulo"]), celular.MAX_ROTULO)


class TestIdentidade(Base):
    def test_a_funcao_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(zap.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual((zap.ID, zap.TITULO), ("whatsapp", "💬 WhatsApp"))
        self.assertGreaterEqual(len(zap.RESUMO), 25)
        self.assertEqual([f.ID for f in celular.funcoes()], ["painel", "whatsapp"])  # Pelo motor, com a lista trocada pela do teste

    def test_nao_repete_id_nem_emoji_de_outra_funcao_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_whatsapp")))), mock.patch.dict(celular._cache, {"modulos": None}):
            todas = celular.funcoes()
            outras = [f for f in todas if f.ID != zap.ID]  # Ignora a própria (depois da junção ela também está na lista)
            self.assertGreater(len(outras), 5)  # Carregou as outras de verdade
            self.assertEqual([f.ID for f in todas].count("whatsapp"), 1)
            self.assertNotIn(zap.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_lupa_do_celular_acha_a_funcao_pelo_titulo_e_pelo_resumo(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_whatsapp")))), mock.patch.dict(celular._cache, {"modulos": None}):
            for palavra in PALAVRAS_DA_LUPA:
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")
                self.assertIn(("💬 WhatsApp", "whatsapp"), [(i["rotulo"], i.get("funcao")) for i in lista["itens"]], palavra)

    def test_os_arquivos_da_funcao_nao_tem_numero_comprido_nem_versao_do_app(self):
        for caminho in (os.path.join(PASTA, "modules", "celular_whatsapp.py"), os.path.abspath(__file__)):
            with open(caminho, encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fonte), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", fonte), caminho)  # O app proíbe número de versão fora do main_app


if __name__ == "__main__":
    unittest.main()
