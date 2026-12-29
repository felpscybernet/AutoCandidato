"""Celular: Envio manual. Os três passos (escrever, conferir sem mandar nada, enviar só com o selo da conferência), as regras do PC (bloqueados e quem já recebeu ficam de fora,
campo sem valor e texto incompleto barram, pausa geral e perfil inválido não deixam enviar), no máximo 5 destinatários e um envio de cada vez. Esta é a única função do celular
que manda e-mail de verdade, então aqui NADA sai: o smtplib levanta erro se alguém tentar conectar, a conexão do app e a função de envio do PC são trocadas por falsas que só
anotam a chamada (um teste usa a função de envio de verdade, mas com um SMTP falso em memória). Endereços e nomes são inventados."""
import json
import os
import re
import smtplib
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.celular_envio_manual as envio
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.pausa_geral as pausa_geral
import modules.profile_manager as profile_mgr
from modules.utils import FORMATO_DATA_LOG, salvar_log_envio

ADAPTADORES_REAIS = celular.ADAPTADORES  # A lista de verdade, antes de os testes trocarem por uma só com esta função
PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANA, BIA, CLO, DIA = "ana.rh@empresa-exemplo.com.br", "bia@exemplo.com.br", "clo@example.org", "dia@example.com"
BLOQUEADO, DOMINIO_FECHADO = "vagas@bloqueada.example.com", "@fechada.example.net"  # Na lista de bloqueio: um endereço e um domínio inteiro
ASSUNTO = "Candidatura para Vaga - {seu_nome_completo}"
CORPO = "Olá!\n\nSegue meu currículo para a vaga.\n\nAtenciosamente,\n{seu_nome_completo}"
RECUSA = "Você mudou o texto depois de conferir: confira de novo."
ESPERE = "Espere o envio terminar."
PALAVRAS_DA_LUPA = ("envio", "manual", "e-mail", "recrutador", "curriculo", "conferencia", "mande", "envio manual")


def _botoes(tela):
    """Tudo que dá para tocar na tela: (rótulo, ação, dados)."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] == "botao":
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _avisos(tela):
    return [b for b in tela["blocos"] if b["t"] == "aviso"]


def _campos(tela):
    return {b["nome"]: b["valor"] for b in tela["blocos"] if b["t"] == "campo"}


def _tudo(tela):
    """A tela inteira como a página recebe (com as barras das pastas de volta ao normal), para conferir que um segredo ou uma pasta não aparece em lugar nenhum."""
    return json.dumps(tela, ensure_ascii=False).replace("\\\\", "\\")


def _em_dois_fios(toque):
    """Dois toques ao mesmo tempo (a página não trava o botão enquanto o PC responde). Devolve as duas respostas, ou o erro de quem falhou."""
    respostas = []

    def tocar():
        try:
            respostas.append(toque())
        except Exception as erro:
            respostas.append(erro)
    fios = [threading.Thread(target=tocar) for _ in range(2)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join()
    return respostas


class Base(unittest.TestCase):
    def setUp(self):
        self.core_real = email_mgr.enviar_email_core  # Para o teste que usa a função de envio de verdade (sempre com SMTP falso)
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.chamadas, self.falhas, self.travas = [], {}, {}  # falhas: {e-mail: (ok, detalhe) ou uma exceção}; travas: {e-mail: Event} segura aquele envio
        self.smtp, sem_rede = SmtpFalso(), AssertionError("e-mail de verdade")
        self.iniciar(mock.patch.dict(envio._andamento, {"rodando": False, "total": 0, "feitos": 0, "resultados": []}))  # Cada teste começa sem envio nenhum
        for p in (mock.patch.object(smtplib, "SMTP", side_effect=sem_rede), mock.patch.object(smtplib, "SMTP_SSL", side_effect=sem_rede),
                  mock.patch.object(email_mgr, "_notificar_alteracao"), mock.patch.object(email_mgr, "_blocked_emails_list", [BLOQUEADO, DOMINIO_FECHADO]),
                  mock.patch.object(celular, "ADAPTADORES", ("celular_envio_manual",)), mock.patch.dict(celular._cache, {"modulos": None})):  # Só esta função na lista do celular
            self.iniciar(p)
        self.abrir_smtp = self.iniciar(mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp))
        self.core = self.iniciar(mock.patch.object(email_mgr, "enviar_email_core", autospec=True, side_effect=self.core_falso))
        self.relogio = self.iniciar(mock.patch.object(envio, "time"))  # Sem espera de verdade entre um e-mail e outro (o `time` desta função, só ele)
        self.addCleanup(self.soltar_tudo)  # Roda antes de tirar os falsos: nenhum fio de envio fica preso de um teste para o outro

    def iniciar(self, patcher):
        falso = patcher.start()
        self.addCleanup(patcher.stop)
        return falso

    def core_falso(self, email, assunto, corpo, modelo, dados, smtp=None, info_vaga=None):
        """O envio do PC por fora: anota a chamada e registra a candidatura (para a conferência passar a ver o destinatário), sem mandar nada."""
        if email in self.travas:
            self.travas[email].wait(5)
        self.chamadas.append({"email": email, "assunto": assunto, "corpo": corpo, "modelo": modelo, "perfil": dados["_nome_perfil"], "smtp": smtp, "info": info_vaga})
        resultado = self.falhas.get(email, (True, "Enviado"))
        if isinstance(resultado, Exception):
            raise resultado
        if resultado[0]:
            cand_db.registrar_candidatura(email, assunto=assunto, modelo=modelo, perfil=dados["_nome_perfil"], message_id=f"<{len(self.chamadas)}@exemplo.test>",
                                          origem=(info_vaga or {}).get("origem", ""))
        return resultado

    def soltar_tudo(self):
        for trava in self.travas.values():
            trava.set()
        self.esperar(lambda: not envio._andamento["rodando"], falhar=False)

    def esperar(self, pronto, falhar=True):
        """Espera (no máximo 5 segundos, em passos curtos) até `pronto()`: o envio roda em outro fio."""
        pausa, limite = threading.Event(), time.monotonic() + 5
        while not pronto() and time.monotonic() < limite:
            pausa.wait(0.01)
        if falhar:
            self.assertTrue(pronto(), "o envio em segundo plano não chegou onde devia")

    def esperar_fim(self):
        self.esperar(lambda: not envio._andamento["rodando"])

    def campos(self, emails=ANA, assunto=ASSUNTO, corpo=CORPO):
        return {"emails": emails, "assunto": assunto, "corpo": corpo}

    def agir(self, acao="abrir", dados=None, campos=None):
        """O toque como a página manda: pelo motor de telas (que confere nome da ação, tamanho dos dados e a tela devolvida)."""
        return celular.agir("envio_manual", acao, dados or {}, campos or {})

    def conferir(self, **mudancas):
        return self.agir("conferir", campos=self.campos(**mudancas))

    def selo(self, tela):
        return next(d["selo"] for _, a, d in _botoes(tela) if a == "enviar")

    def botoes_de_enviar(self, tela):
        return [r for r, a, _ in _botoes(tela) if a == "enviar"]

    def enviar(self, **mudancas):
        """Os dois toques como a página manda (Conferir, depois Sim, enviar agora, com os campos da tela de conferência) e espera o envio acabar."""
        campos = self.campos(**mudancas)
        resposta = self.agir("enviar", {"selo": self.selo(self.agir("conferir", campos=campos))}, campos)
        self.esperar_fim()
        return resposta

    def nada_saiu(self):
        self.assertEqual((self.chamadas, self.smtp.enviados), ([], []))
        self.core.assert_not_called()
        self.abrir_smtp.assert_not_called()

    def ligar_pausa(self):
        cand_db.meta_salvar(pausa_geral.CHAVE, (datetime.now() + timedelta(hours=2)).strftime(FORMATO_DATA_LOG))


class TestEscrever(Base):
    def test_abrir_traz_os_campos_o_modelo_padrao_o_perfil_e_nao_manda_nada(self):
        tela = self.agir()
        self.assertEqual(_campos(tela), {"emails": "", "assunto": ASSUNTO, "corpo": email_mgr.DEFAULT_EMAIL_TEMPLATES["Modelo Padrão"]})
        self.assertEqual([(a["ok"], a["texto"].startswith("Perfil ativo: Teste")) for a in _avisos(tela)], [(True, True)])  # Só o nome do perfil, e sem pausa
        modelos = [r for r, a, _ in _botoes(tela) if a == "modelo"]
        self.assertEqual(sorted(modelos), sorted(("✔ " if n == "Modelo Padrão" else "") + n for n in email_mgr.nomes_modelos_envio()))
        self.assertNotIn(email_mgr.MODELO_FOLLOWUP, " ".join(modelos))  # O de follow-up é do app, como no PC
        self.assertIn(("🔎 Conferir antes de enviar", "conferir", {}), _botoes(tela))
        self.assertEqual(self.botoes_de_enviar(tela), [])
        self.nada_saiu()

    def test_a_pausa_geral_ligada_aparece_em_vermelho(self):
        self.ligar_pausa()
        avisos = _avisos(self.agir())
        self.assertEqual([(a["ok"], a["texto"].startswith("Pausa geral ligada até")) for a in avisos[1:]], [(False, True)])

    def test_escolher_um_modelo_troca_so_o_corpo_e_guarda_emails_e_assunto(self):
        digitado = {"emails": f"{ANA}, {BIA}", "assunto": "Meu assunto {seu_primeiro_nome}", "corpo": "texto que eu estava escrevendo"}
        _, acao, dados = next(b for b in _botoes(self.agir()) if b[0] == "Pedir retorno")
        nova = self.agir(acao, dados, digitado)  # A página manda os campos da tela junto com o toque
        self.assertEqual(_campos(nova), {**digitado, "corpo": email_mgr.get_email_models()["Pedir retorno"]})
        self.assertTrue(nova["manter"])
        self.assertIn("✔ Pedir retorno", [r for r, a, _ in _botoes(nova) if a == "modelo"])
        self.nada_saiu()

    def test_modelo_que_nao_existe_ou_indice_ruim_e_erro_e_a_tela_fica_como_estava(self):
        for ruim in (20, 999, envio.MAX_MODELOS, -1, "1", None, True, 1.5, [1]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                envio.agir("modelo", {"i": ruim}, self.campos())
        with self.assertRaises(ValueError):
            envio.agir("modelo", {}, self.campos())

    def test_voltar_e_editar_devolve_o_que_foi_digitado(self):
        digitado = self.campos(emails=f"{ANA}, {BLOQUEADO}", assunto="Meu assunto", corpo="Meu texto {seu_primeiro_nome}")
        tela = self.conferir(**digitado)
        _, acao, dados = next(b for b in _botoes(tela) if b[0] == "← Voltar e editar")
        volta = self.agir(acao, dados, _campos(tela))  # A tela de conferência guarda os três campos, e é o que a página manda de volta
        self.assertEqual(_campos(volta), digitado)
        self.assertIn(("🔎 Conferir antes de enviar", "conferir", {}), _botoes(volta))


class TestConferir(Base):
    def test_mostra_o_que_vai_sair_com_os_campos_preenchidos_e_nao_manda_nada(self):
        tela = self.conferir(emails=f"{ANA}, {BIA}")
        texto = _texto(tela)
        for esperado in (f"Para quem vai (2)\n{ANA}\n{BIA}", "E-mails válidos: 2", "Perfil: Teste · Currículo em anexo: cv.pdf", "Candidatura para Vaga - Maria Silva",
                         "Atenciosamente,\nMaria Silva", "Nada foi enviado ainda"):
            self.assertIn(esperado, texto)
        self.assertNotIn("{seu_nome_completo}", texto)  # Preenchido na parte de cima
        self.assertEqual(_campos(tela), self.campos(emails=f"{ANA}, {BIA}"))  # O que foi digitado volta como estava (é o que o envio recalcula)
        self.assertEqual(self.botoes_de_enviar(tela), ["✅ Sim, enviar agora"])
        self.assertRegex(self.selo(tela), r"^[0-9a-f]{16}$")
        self.assertIn(("← Voltar e editar", "escrever", {}), _botoes(tela))
        self.assertNotIn(self.ambiente.pasta.name, _tudo(tela))  # O currículo só pelo nome do arquivo
        self.nada_saiu()

    def test_varios_enderecos_separados_por_virgula_espaco_ou_ponto_e_virgula_sem_repetir(self):
        tela = self.conferir(emails=f"{ANA},{BIA}; {CLO}   {ANA.upper()}\n{BIA}")
        self.assertIn(f"Para quem vai (3)\n{ANA}\n{BIA}\n{CLO}", _texto(tela))
        self.nada_saiu()

    def test_bloqueado_fica_de_fora_com_o_motivo_e_nunca_e_enviado(self):
        todos = f"{ANA}, {BLOQUEADO}, rh@fechada.example.net, {BIA}"
        texto = _texto(self.conferir(emails=todos))
        self.assertIn("Para quem vai (2)", texto)
        self.assertIn("E-mails válidos: 4", texto)
        self.assertIn(f"Ficam de fora (estão na lista de bloqueio do app):\n• {BLOQUEADO}\n• rh@fechada.example.net", texto)
        self.enviar(emails=todos)
        self.assertEqual([c["email"] for c in self.chamadas], [ANA, BIA])

    def test_quem_ja_recebeu_fica_de_fora_e_a_tela_manda_usar_o_pc(self):
        cand_db.registrar_candidatura(BIA, assunto="Vaga antiga", empresa="Loja Boa Ltda.", vaga="Atendente", message_id="<antiga@exemplo.test>")
        salvar_log_envio(config_mgr.get_config()["log_path"], CLO, "Vaga antiga", "Modelo Padrão", "Sucesso")  # Só no histórico em arquivo, como os envios mais antigos
        todos = f"{ANA}, {BIA}, {CLO}"
        texto = _texto(self.conferir(emails=todos))
        self.assertIn("Para quem vai (1)", texto)
        self.assertIn("Ficam de fora (já receberam o currículo antes; para mandar de novo, use o PC):", texto)
        self.assertRegex(texto, rf"• {re.escape(BIA)} — .*Loja Boa Ltda\.")  # A mesma descrição do PC (data, empresa, vaga)
        self.assertRegex(texto, rf"• {re.escape(CLO)} — \d{{4}}-\d{{2}}-\d{{2}}")
        self.enviar(emails=todos)
        self.assertEqual([c["email"] for c in self.chamadas], [ANA])

    def test_mais_de_cinco_destinatarios_recusa_e_cinco_passam(self):
        endereco = lambda n: f"pessoa{n}@exemplo.com.br"
        seis = ", ".join(endereco(n) for n in range(6))
        tela = self.conferir(emails=seis)
        self.assertIn("No celular são no máximo 5 e-mails por vez (você digitou 6)", _texto(tela))
        self.assertEqual(self.botoes_de_enviar(tela), [])
        selo_de_cinco = self.selo(self.conferir(emails=", ".join(endereco(n) for n in range(5))))
        recusada = self.agir("enviar", {"selo": selo_de_cinco}, self.campos(emails=seis))  # Nem com um selo de verdade de outra conferência
        self.assertEqual(self.botoes_de_enviar(recusada), [])
        self.nada_saiu()
        self.enviar(emails=", ".join(endereco(n) for n in range(5)))
        self.assertEqual(len(self.chamadas), 5)

    def test_sem_endereco_valido_corpo_vazio_ou_tudo_de_fora_nao_oferece_enviar(self):
        casos = (({"emails": ""}, "Nenhum e-mail válido foi informado."), ({"emails": "joana@@exemplo.com.br sem arroba"}, "Nenhum e-mail válido foi informado."),
                 ({"corpo": "   "}, "O corpo do e-mail está vazio."),
                 ({"emails": BLOQUEADO}, "Nada a enviar: todos os e-mails estão bloqueados ou já receberam o currículo."))
        for mudancas, esperado in casos:
            tela = self.conferir(**mudancas)
            self.assertIn(esperado, _texto(tela), mudancas)
            self.assertEqual(self.botoes_de_enviar(tela), [], mudancas)
        self.nada_saiu()

    def test_campo_sem_valor_e_texto_incompleto_barram_sem_enviar_mesmo_assim(self):
        casos = (({"corpo": "Olá, vaga de {nome_vaga} na {nome_empresa}.\n{seu_nome_completo}"}, "Falta preencher: {nome_empresa}, {nome_vaga}."),
                 ({"assunto": "Vaga {nome_vaga}"}, "Falta preencher: {nome_vaga}."),
                 ({"corpo": "Olá!\n...\nAtenciosamente,\n{seu_nome_completo}"}, email_mgr.TEXTO_INCOMPLETO), ({"assunto": "..."}, email_mgr.TEXTO_INCOMPLETO))
        for mudancas, esperado in casos:
            tela = self.conferir(**mudancas)
            self.assertIn(esperado, _texto(tela), mudancas)
            self.assertEqual(self.botoes_de_enviar(tela), [], mudancas)  # No celular não existe "enviar mesmo assim"
        self.nada_saiu()

    def test_perfil_invalido_mostra_o_motivo_sem_a_pasta_e_nao_oferece_enviar(self):
        perfil = profile_mgr.get_profiles_data()["Teste"]
        perfil["curriculo_path"] = os.path.join(self.ambiente.pasta.name, "sumiu.pdf")
        tela = self.conferir()
        self.assertIn("Currículo 'sumiu.pdf' do perfil 'Teste' não encontrado. Resolva isso no PC.", _texto(tela))
        self.assertNotIn(self.ambiente.pasta.name, _tudo(tela))
        perfil["curriculo_path"], perfil["email_usuario"] = self.ambiente.curriculo, "sem arroba"
        os.environ.pop("EMAIL_APP_PASSWORD", None)  # Sem senha de verdade escondida no ambiente deste computador
        casos = (("sem arroba", "senha-app", "E-mail do remetente inválido no perfil 'Teste'."), ("eu@exemplo.com.br", "", "Senha do e-mail não configurada para o perfil 'Teste'."))
        for usuario, senha, esperado in casos:
            perfil["email_usuario"], perfil["email_senha"] = usuario, senha
            tela = self.conferir()
            self.assertIn(esperado, _texto(tela))
            self.assertEqual(self.botoes_de_enviar(tela), [])
        self.nada_saiu()

    def test_pausa_geral_ligada_mostra_o_motivo_e_nao_oferece_enviar(self):
        self.ligar_pausa()
        tela = self.conferir()
        self.assertIn("A pausa geral está ligada até", _texto(tela))
        self.assertEqual(self.botoes_de_enviar(tela), [])
        self.nada_saiu()

    def test_assunto_vazio_usa_o_padrao_do_pc(self):
        self.assertIn("Candidatura - Maria", _texto(self.conferir(assunto="")))


class TestEnviar(Base):
    def test_com_o_selo_certo_manda_uma_vez_para_cada_pela_funcao_do_pc_com_uma_conexao(self):
        config_mgr.get_config()["intervalo_entre_envios_seg"] = 7
        self.enviar(emails=f"{ANA}, {BIA}, {CLO}")
        self.assertEqual([c["email"] for c in self.chamadas], [ANA, BIA, CLO])
        for c in self.chamadas:
            self.assertEqual((c["assunto"], c["perfil"], c["info"], c["modelo"]), ("Candidatura para Vaga - Maria Silva", "Teste", {"origem": "Envio manual (celular)"}, "Personalizado (celular)"))
            self.assertIn("Atenciosamente,\nMaria Silva", c["corpo"])
            self.assertNotIn("{", c["corpo"])
            self.assertIs(c["smtp"], self.smtp)  # Uma conexão só para o lote inteiro
        self.abrir_smtp.assert_called_once()
        self.assertEqual(self.relogio.sleep.call_args_list, [mock.call(7), mock.call(7)])  # A pausa do PC entre um e outro, e nenhuma depois do último
        email_mgr._notificar_alteracao.assert_called_once()  # O histórico do PC se atualiza
        final = self.agir("estado")
        self.assertEqual([(a["texto"], a["ok"]) for a in _avisos(final)], [("Enviados: 3. Não enviados: 0.", True)])
        self.assertIn(f"✔ {ANA}\n✔ {BIA}\n✔ {CLO}", _texto(final))
        self.assertIn(("✏ Novo e-mail", "abrir", {}), _botoes(final))

    def test_o_historico_leva_o_nome_do_modelo_ou_personalizado(self):
        padrao = email_mgr.DEFAULT_EMAIL_TEMPLATES["Modelo Padrão"]
        self.enviar(emails=ANA, corpo=padrao)  # O texto de um modelo, sem mudar nada
        self.enviar(emails=BIA, corpo=padrao + "\nAbraço!")  # Editado
        self.assertEqual([(c["email"], c["modelo"]) for c in self.chamadas], [(ANA, "Modelo Padrão"), (BIA, "Personalizado (celular)")])

    def test_mostra_enviando_1_de_3_com_atualizar_e_depois_o_resultado(self):
        self.travas.update({ANA: threading.Event(), BIA: threading.Event()})  # Seguram o envio de cada um até o teste soltar
        campos = self.campos(emails=f"{ANA}, {BIA}, {CLO}")
        resposta = self.agir("enviar", {"selo": self.selo(self.agir("conferir", campos=campos))}, campos)
        self.assertEqual([a["texto"] for a in _avisos(resposta)], ["Enviando 1 de 3..."])
        self.assertIn(("🔄 Atualizar", "estado", {}), _botoes(resposta))
        self.assertTrue(resposta["manter"])  # A página não pula para o topo a cada Atualizar
        self.travas[ANA].set()
        self.esperar(lambda: envio._andamento["feitos"] == 1)  # O primeiro saiu e o segundo está esperando
        andamento = self.agir("estado")
        self.assertEqual([a["texto"] for a in _avisos(andamento)], ["Enviando 2 de 3..."])
        self.assertIn(f"✔ {ANA}", _texto(andamento))
        self.travas[BIA].set()
        self.esperar_fim()
        self.assertEqual([a["texto"] for a in _avisos(self.agir("estado"))], ["Enviados: 3. Não enviados: 0."])

    def test_selo_errado_ausente_ou_de_outro_tipo_recusa_e_nao_envia(self):
        campos = self.campos()
        selo = self.selo(self.agir("conferir", campos=campos))
        trocado = ("0" if selo[0] != "0" else "1") + selo[1:]
        for dados in ({}, {"selo": ""}, {"selo": "x"}, {"selo": trocado}, {"selo": 123}, {"selo": [selo]}, {"selo": None}):
            tela = self.agir("enviar", dados, campos)
            self.assertIn(RECUSA, _texto(tela), dados)
            self.assertEqual(self.selo(tela), selo, dados)  # Volta ao passo 2, já com o selo certo para a próxima vez
        self.nada_saiu()
        self.assertEqual(self.relogio.sleep.call_count, 0)

    def test_texto_mudado_depois_de_conferir_recusa_e_volta_a_conferir(self):
        campos = self.campos()
        selo = self.selo(self.agir("conferir", campos=campos))
        for mudanca, novo in (({"corpo": CORPO + "\nP.S. outra coisa"}, "P.S. outra coisa"), ({"assunto": "Outro assunto"}, "Outro assunto"),
                              ({"emails": f"{ANA}, {BIA}"}, BIA), ({"emails": BIA}, BIA)):
            tela = self.agir("enviar", {"selo": selo}, {**campos, **mudanca})
            self.assertIn(RECUSA, _texto(tela), mudanca)
            self.assertIn(novo, _texto(tela), mudanca)
            self.assertNotEqual(self.selo(tela), selo, mudanca)  # A nova conferência mostra o texto novo, com o selo dele
        self.nada_saiu()

    def test_o_que_mudou_no_app_depois_de_conferir_tambem_recusa(self):
        campos = self.campos(emails=f"{ANA}, {BIA}")
        selo = self.selo(self.agir("conferir", campos=campos))
        email_mgr._blocked_emails_list.append(BIA)  # Alguém bloqueou o endereço no PC
        tela = self.agir("enviar", {"selo": selo}, campos)
        self.assertIn(RECUSA, _texto(tela))
        self.assertIn(f"Ficam de fora (estão na lista de bloqueio do app):\n• {BIA}", _texto(tela))
        email_mgr._blocked_emails_list.remove(BIA)
        selo = self.selo(self.conferir(emails=f"{ANA}, {BIA}"))
        perfis = profile_mgr.get_profiles_data()
        perfis["Outro"] = dict(perfis["Teste"])  # Trocou o perfil ativo entre a conferência e o toque
        profile_mgr.set_active_profile_name("Outro")
        self.assertIn(RECUSA, _texto(self.agir("enviar", {"selo": selo}, campos)))
        profile_mgr.set_active_profile_name("Teste")
        selo = self.selo(self.agir("conferir", campos=campos))
        self.ligar_pausa()  # A pausa geral foi ligada: o envio confere de novo e não confia na tela velha
        tela = self.agir("enviar", {"selo": selo}, campos)
        self.assertIn("A pausa geral está ligada até", _texto(tela))
        self.assertEqual(self.botoes_de_enviar(tela), [])
        self.nada_saiu()

    def test_dois_toques_seguidos_mandam_uma_vez_so(self):
        campos = self.campos(emails=f"{ANA}, {BIA}")
        selo = self.selo(self.agir("conferir", campos=campos))
        self.travas[ANA] = threading.Event()
        primeiro = self.agir("enviar", {"selo": selo}, campos)
        segundo = self.agir("enviar", {"selo": selo}, campos)  # O primeiro ainda está rodando
        self.assertIn("Enviando 1 de 2...", _texto(primeiro))
        self.assertIn(ESPERE, _texto(segundo))
        self.travas[ANA].set()
        self.esperar_fim()
        terceiro = self.agir("enviar", {"selo": selo}, campos)  # Já terminou: agora os dois "já receberam"
        self.assertIn("Nada a enviar: todos os e-mails estão bloqueados ou já receberam o currículo.", _texto(terceiro))
        self.assertEqual(self.botoes_de_enviar(terceiro), [])
        self.assertEqual([c["email"] for c in self.chamadas], [ANA, BIA])

    def test_dois_toques_ao_mesmo_tempo_mandam_uma_vez_so(self):
        campos = self.campos(emails=f"{ANA}, {BIA}")
        selo = self.selo(self.agir("conferir", campos=campos))
        self.travas[ANA] = threading.Event()
        conferencia = envio._preparar

        def lenta(campos_do_toque):  # A conferência demora um pouco: sem a trava, o segundo toque chegaria no meio dela e passaria também
            threading.Event().wait(0.2)
            return conferencia(campos_do_toque)
        with mock.patch.object(envio, "_preparar", side_effect=lenta):
            respostas = _em_dois_fios(lambda: self.agir("enviar", {"selo": selo}, campos))
        self.assertEqual([r for r in respostas if isinstance(r, Exception)], [])
        self.assertEqual(sorted(ESPERE in _texto(r) for r in respostas), [False, True])  # Um começou, o outro foi recusado
        self.travas[ANA].set()
        self.esperar_fim()
        self.assertEqual([c["email"] for c in self.chamadas], [ANA, BIA])

    def test_conferir_e_enviar_recusam_enquanto_um_envio_roda_e_voltam_depois(self):
        self.travas[ANA] = threading.Event()
        campos = self.campos()
        self.agir("enviar", {"selo": self.selo(self.agir("conferir", campos=campos))}, campos)
        outro = self.campos(emails=BIA)
        for tela in (self.agir("conferir", campos=outro), self.agir("enviar", {"selo": "x"}, outro)):
            self.assertIn(ESPERE, _texto(tela))
            self.assertIn(("🔄 Atualizar", "estado", {}), _botoes(tela))
        self.assertIn("Enviando 1 de 1...", _texto(self.agir("abrir")))  # Reabrir a função mostra o andamento, não um formulário novo
        self.travas[ANA].set()
        self.esperar_fim()
        self.assertEqual(len(self.botoes_de_enviar(self.agir("conferir", campos=outro))), 1)
        self.assertEqual([c["email"] for c in self.chamadas], [ANA])

    def test_falha_de_um_destinatario_nao_derruba_os_outros_e_o_motivo_e_curto(self):
        self.falhas = {BIA: (False, "[Errno 2] No such file or directory: 'C:\\\\pasta-x\\\\cv.pdf'"), CLO: RuntimeError("senha-secreta-abc em C:\\pasta\\segredo"),
                       DIA: (False, "Pausa geral ligada até 29/12 às 18:00 (/retomar no Telegram): o currículo não foi enviado")}
        self.enviar(emails=f"{ANA}, {BIA}, {CLO}, {DIA}")
        self.assertEqual([c["email"] for c in self.chamadas], [ANA, BIA, CLO, DIA])  # Nenhuma falha parou o lote
        self.assertEqual([c["smtp"] is self.smtp for c in self.chamadas], [True, True, False, False])  # Depois de uma falha a conexão pode ter caído: cada um abre a sua
        final = self.agir("estado")
        generico = "o envio não deu certo (veja o histórico de envios no PC)"
        self.assertEqual([(a["texto"], a["ok"]) for a in _avisos(final)], [("Enviados: 1. Não enviados: 3.", False)])
        self.assertIn(f"✔ {ANA}\n✘ {BIA} — {generico}\n✘ {CLO} — {generico}\n✘ {DIA} — a pausa geral está ligada", _texto(final))
        for proibido in ("Errno", "C:\\", "pasta-x", "senha-secreta", "segredo", "RuntimeError"):
            self.assertNotIn(proibido, _tudo(final))  # Nada de texto de exceção nem de pasta na tela

    def test_conexao_que_nao_abre_nao_derruba_o_lote(self):
        self.abrir_smtp.side_effect = OSError("sem rede em C:\\segredo")
        self.enviar(emails=f"{ANA}, {BIA}")
        self.assertEqual([(c["email"], c["smtp"]) for c in self.chamadas], [(ANA, None), (BIA, None)])  # Cada envio abre a sua conexão
        self.assertNotIn("segredo", _tudo(self.agir("estado")))

    def test_com_a_funcao_de_envio_de_verdade_do_app_e_um_smtp_falso(self):
        with mock.patch.object(email_mgr, "enviar_email_core", self.core_real):
            self.enviar(emails=f"{ANA}, {BIA}")
        self.assertEqual([(m["to"], m["subject"]) for m in self.smtp.enviados], [(ANA, "Candidatura para Vaga - Maria Silva"), (BIA, "Candidatura para Vaga - Maria Silva")])
        primeira = self.smtp.enviados[0]
        self.assertIn("Atenciosamente,\nMaria Silva", primeira["contents"])
        self.assertEqual(primeira["attachments"], self.ambiente.curriculo)
        registradas = sorted((c["destinatario"], c["origem"], c["modelo"], c["perfil"]) for c in cand_db.listar())
        self.assertEqual(registradas, [(ANA, "Envio manual (celular)", "Personalizado (celular)", "Teste"), (BIA, "Envio manual (celular)", "Personalizado (celular)", "Teste")])
        texto = _texto(self.conferir(emails=f"{ANA}, {BIA}"))  # Depois de enviado, o destinatário passa a contar como "já recebeu"
        self.assertIn("Nada a enviar", texto)
        self.assertIn("Ficam de fora (já receberam o currículo antes", texto)
        self.assertEqual(len(self.smtp.enviados), 2)

    def test_resultado_sem_envio_nenhum_diz_que_ainda_nao_mandou(self):
        self.assertEqual([a["texto"] for a in _avisos(self.agir("estado"))], ["Ainda não mandei nenhum e-mail por aqui."])


class TestEntradaRuim(Base):
    def test_emails_enorme_e_cortado_com_aviso_sem_deixar_endereco_pela_metade(self):
        tela = self.conferir(emails="x" * 20000)
        self.assertIn("O campo “E-mails dos recrutadores” passou de 1000 letras e foi cortado", _texto(tela))
        self.assertIn("Nenhum e-mail válido foi informado.", _texto(tela))
        meio = "x" * 974 + " " + ANA  # Cortar nas 1000 letras deixaria o endereço terminando em ".co": outro endereço, e válido
        tela = self.conferir(emails=meio)
        self.assertEqual(_campos(tela)["emails"], "x" * 974)
        self.assertNotIn("ana.rh", _tudo(tela))
        self.assertIn("Para quem vai (0)", _texto(tela))
        self.assertEqual(self.botoes_de_enviar(tela), [])
        self.nada_saiu()

    def test_corpo_enorme_e_cortado_com_aviso_e_o_que_a_tela_mostra_e_o_que_sai(self):
        grande = "palavra " * 3000
        tela = self.conferir(corpo=grande)
        self.assertIn("O campo “Corpo do e-mail” passou de 5000 letras e foi cortado: confira o que ficou.", _texto(tela))
        corpo = _campos(tela)["corpo"]
        self.assertLessEqual(len(corpo), envio.LIMITES["corpo"])
        self.assertTrue(corpo.endswith("palavra"))  # Sem palavra pela metade
        self.assertIn(corpo, _texto(tela))
        self.enviar(corpo=grande)
        self.assertEqual(self.chamadas[0]["corpo"], corpo)

    def test_texto_que_cresce_ao_preencher_os_campos_nao_passa_do_que_a_tela_mostra(self):
        profile_mgr.get_profiles_data()["Teste"]["seu_nome_completo"] = "Maria " * 20  # 120 letras no lugar de um campo de 19
        tela = self.conferir(corpo="{seu_nome_completo} " * 240)  # 4800 letras digitadas (cabem), quase 29 mil depois de preencher
        self.assertIn("O texto ficou grande demais depois de preencher os campos", _texto(tela))
        self.assertEqual(self.botoes_de_enviar(tela), [])

    def test_acao_desconhecida_e_erro_e_campos_que_nao_sao_texto_valem_como_vazios(self):
        for acao in ("apagar", "enviar_tudo", "", "abrir", "Conferir"):
            with self.assertRaises(ValueError, msg=repr(acao)):
                envio.agir(acao, {}, {})
        for acao in ("Ação Ruim", 5, None, "x" * 41):
            with self.assertRaises(ValueError, msg=repr(acao)):
                celular.agir("envio_manual", acao, {}, {})
        tela = celular.validar(envio.agir("conferir", {}, {"emails": 5, "assunto": None, "corpo": ["x"]}))
        self.assertIn("Nenhum e-mail válido foi informado.", _texto(tela))
        self.nada_saiu()

    def test_enviar_sem_nenhum_campo_nao_manda_e_nao_quebra(self):
        tela = self.agir("enviar", {"selo": "x"}, {})
        self.assertEqual(self.botoes_de_enviar(tela), [])
        self.nada_saiu()


class TestSeguranca(Base):
    def todas_as_telas(self):
        """Uma volta inteira, com um destinatário que falha: do formulário ao resultado."""
        perfil = profile_mgr.get_profiles_data()[profile_mgr.get_active_profile_name()]
        self.falhas = {BIA: (False, f"{perfil['email_senha']} recusada em C:\\pasta")}  # O texto de erro do servidor trazendo a senha e uma pasta
        campos = self.campos(emails=f"{ANA}, {BIA}")
        telas = [self.agir(), self.conferir(emails=f"{ANA}, {BIA}")]
        telas.append(self.agir("enviar", {"selo": self.selo(telas[-1])}, campos))
        self.esperar_fim()
        telas += [self.agir("estado"), self.agir()]
        perfil["curriculo_path"] = os.path.join(self.ambiente.pasta.name, "sumiu.pdf")
        return telas + [self.conferir()]

    def test_nenhuma_tela_mostra_senha_chave_pasta_nem_o_e_mail_do_perfil(self):
        perfil = profile_mgr.get_profiles_data()["Teste"]
        proibidos = (perfil["email_senha"], perfil["email_usuario"], "email_senha", self.ambiente.pasta.name, self.ambiente.curriculo, "C:\\")
        for tela in self.todas_as_telas():
            for proibido in proibidos:
                self.assertNotIn(proibido, _tudo(tela), "algo que não podia aparecer apareceu na tela")

    def test_avisos_e_log_nao_trazem_endereco_inteiro(self):
        perfis = profile_mgr.get_profiles_data()
        perfis["Perfil de ana.perfil@exemplo.com.br"] = perfis.pop("Teste")  # Um nome de perfil com um e-mail dentro
        profile_mgr.set_active_profile_name("Perfil de ana.perfil@exemplo.com.br")
        with mock.patch.object(envio, "print_log") as log:
            telas = self.todas_as_telas()
        endereco = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
        for tela in telas:
            for aviso in _avisos(tela):
                self.assertIsNone(endereco.search(aviso["texto"]), aviso["texto"])  # Nos avisos curtos, nenhum endereço inteiro
            self.assertNotIn("ana.perfil@exemplo.com.br", _tudo(tela))  # O nome do perfil também sai mascarado
        self.assertGreaterEqual(log.call_count, 2)  # O começo e o fim do envio ficam no log...
        for chamada in log.call_args_list:
            self.assertIsNone(endereco.search(chamada.args[0]), chamada.args[0])  # ...sem endereço

    def test_os_arquivos_reais_nao_foram_tocados(self):
        nomes = ("config.json", "profiles.json", "email_templates.json", "blocked_emails.json")
        reais = [os.path.join(pasta, nome) for pasta in {PASTA, os.getcwd()} for nome in nomes]
        assinatura = lambda c: (os.path.getsize(c), os.path.getmtime(c)) if os.path.exists(c) else None
        antes = [assinatura(c) for c in reais]
        for caminho in (config_mgr.CONFIG_FILE, profile_mgr.PROFILES_FILE, email_mgr.EMAIL_TEMPLATES_FILE, email_mgr.BLOCKED_EMAILS_FILE):
            self.assertTrue(os.path.abspath(caminho).startswith(self.ambiente.pasta.name), caminho)  # O teste só enxerga os arquivos da pasta temporária
        _, acao, dados = next(b for b in _botoes(self.agir()) if b[0] == "Pedir retorno")
        self.agir(acao, dados, self.campos())
        self.enviar(emails=f"{ANA}, {BIA}")
        self.assertEqual([assinatura(c) for c in reais], antes)


class TestIdentidade(Base):
    def test_a_funcao_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(envio.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual((envio.ID, envio.TITULO), ("envio_manual", "📧 Envio manual"))
        self.assertGreaterEqual(len(envio.RESUMO), 25)
        self.assertNotIn("\n", envio.RESUMO)
        self.assertEqual([f.ID for f in celular.funcoes()], ["envio_manual"])  # Pelo motor, com a lista trocada pela do teste
        self.assertEqual(celular.agir("envio_manual")["titulo"], envio.TITULO)

    def test_nao_repete_id_nem_emoji_de_outra_funcao_e_a_lupa_acha_pelo_titulo_e_pelo_resumo(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_envio_manual")))), mock.patch.dict(celular._cache, {"modulos": None}):
            outras = [f for f in celular.funcoes() if f.ID != envio.ID]  # Ignora a própria (depois da junção ela também está na lista)
            self.assertGreater(len(outras), 5)  # Carregou as outras de verdade
            self.assertNotIn(envio.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])
            for palavra in PALAVRAS_DA_LUPA:
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")
                self.assertIn(("📧 Envio manual", "envio_manual"), [(i["rotulo"], i.get("funcao")) for i in lista["itens"]], palavra)

    def test_os_arquivos_nao_tem_numero_comprido_versao_do_app_nem_formas_de_mandar_por_fora(self):
        fontes = {}
        for caminho in (os.path.join(PASTA, "modules", "celular_envio_manual.py"), os.path.abspath(__file__)):
            with open(caminho, encoding="utf-8") as arquivo:
                fontes[caminho] = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fontes[caminho]), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", fontes[caminho]), caminho)  # O app proíbe número de versão fora do main_app
        modulo = fontes[os.path.join(PASTA, "modules", "celular_envio_manual.py")]
        for proibido in ("smtplib", "yagmail", "import tkinter", "customtkinter", "open(", "subprocess"):
            self.assertNotIn(proibido, modulo)  # Quem manda é só a função do PC; o módulo não abre conexão nem arquivo


if __name__ == "__main__":
    unittest.main()
