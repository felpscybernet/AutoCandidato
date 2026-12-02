"""Próximas ações, respostas sugeridas, conferência antes do envio e vagas diferentes do mesmo contato."""
import os
import tkinter
import unittest
from datetime import date, datetime, timedelta
from unittest import mock
from urllib.parse import parse_qs, urlparse

import customtkinter as ctk

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.central_gui as central
import modules.checklist_envio as checklist
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.proximas_acoes as acoes
import modules.respostas_rapidas as respostas
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_gui as whatsapp_gui

CAIXA = "Vaga: Caixa\nInteressados enviar currículo pelo WhatsApp (61) 90000-4333"
REPOSITOR = "Vaga: Repositor\nInteressados enviar currículo pelo WhatsApp (61) 90000-4333"
CAIXA_EMAIL = "Vaga: Caixa\nInteressados enviar currículo para rh@loja.com.br"
NUMERO = "61900004333"


def _horas_atras(horas):
    return (datetime.now() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")

def _automatico():
    config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, nota_minima_atendimento=0,
                                      nota_minima_operacional=0, whatsapp_enviar_pelo_whatsapp=True, limite_envios_whatsapp_hora=5,
                                      limite_envios_whatsapp_dia=10)


class TestMesmoContato(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        _automatico()

    def tearDown(self):
        self.ambiente.encerrar()

    def _enviada(self, cargo, horas_atras, destino=cand_db.PREFIXO_WHATSAPP + NUMERO):
        return cand_db.registrar_candidatura(destino, vaga=cargo, data=_horas_atras(horas_atras))

    def test_outra_vaga_do_mesmo_contato_espera_um_dia_e_sai_sozinha(self):
        self._enviada("Repositor", 2)
        resultado, = vagas.processar_mensagem(CAIXA, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGENDADA)
        self.assertIn("outra vaga do mesmo contato", resultado["motivo"])
        self.assertEqual(vagas.liberar_agendadas(datetime.now() + timedelta(hours=21)), 0)
        self.assertEqual(vagas.liberar_agendadas(datetime.now() + timedelta(hours=23)), 1)
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual((envio.numero, envio.descricao), (NUMERO, "Caixa"))

    def test_comparacao_de_cargos(self):
        for um, outro in (("Vendedor", "Vendedora"), ("Caixa", "Operador de Caixa"), ("", "Caixa"), ("Caixa", "")):
            self.assertTrue(vagas._mesmo_cargo(um, outro), (um, outro))
        for um, outro in (("Auxiliar de Cozinha", "Auxiliar de Limpeza"), ("TI", "Estoquista"), ("Analista de Dados", "Analista de Marketing")):
            self.assertFalse(vagas._mesmo_cargo(um, outro), (um, outro))

    def test_a_mesma_vaga_continua_repetida(self):
        self._enviada("Caixa", 2)
        resultado, = vagas.processar_mensagem(CAIXA, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.DUPLICADA)
        self.assertIn("Caixa", resultado["motivo"])

    def test_cargo_parecido_conta_como_a_mesma_vaga(self):
        self._enviada("Operador de Caixa", 200)
        self.assertEqual(vagas.processar_mensagem(CAIXA, origem="Rainha")[0]["decisao"], vagas.DUPLICADA)

    def test_sem_saber_o_cargo_conta_como_a_mesma_vaga(self):
        self._enviada("", 2)
        self.assertEqual(vagas.processar_mensagem(CAIXA, origem="Rainha")[0]["decisao"], vagas.DUPLICADA)

    def test_passado_um_dia_a_outra_vaga_sai_na_hora(self):
        self._enviada("Repositor", 30)
        self.assertEqual(vagas.processar_mensagem(CAIXA, origem="Rainha")[0]["decisao"], vagas.ENVIANDO_WHATSAPP)

    def test_duas_vagas_diferentes_na_mesma_hora(self):
        self.assertEqual(vagas.processar_mensagem(REPOSITOR, origem="Rainha")[0]["decisao"], vagas.ENVIANDO_WHATSAPP)
        self.assertEqual(vagas.processar_mensagem(CAIXA, origem="Rainha")[0]["decisao"], vagas.AGENDADA)
        self.assertEqual(vagas.processar_mensagem(REPOSITOR, origem="Amigo")[0]["decisao"], vagas.DUPLICADA)

    def test_na_saida_confere_de_novo_e_guarda_para_o_dia_seguinte(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Caixa", whatsapp=NUMERO, decisao=vagas.VIA_WHATSAPP)
        vagas.agendar_vaga(vaga_id, datetime.now() - timedelta(minutes=1))
        self._enviada("Repositor", 1)
        self.assertEqual(vagas.liberar_agendadas(), 0)
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.AGENDADA)
        self.assertGreater(vaga["enviar_depois_de"], _horas_atras(-22))

    def test_por_email_tambem_espera_e_sai_depois(self):
        self._enviada("Repositor", 2, "rh@loja.com.br")
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=SmtpFalso()) as abrir:
            resultado, = vagas.processar_mensagem(CAIXA_EMAIL, origem="Rainha")
            self.assertEqual(resultado["decisao"], vagas.AGENDADA)
            vagas.liberar_agendadas(datetime.now() + timedelta(hours=21))
            abrir.assert_not_called()
            vagas.liberar_agendadas(datetime.now() + timedelta(hours=23))
        self.assertEqual(cand_db.obter_vaga_recebida(resultado["id"])["decisao"], vagas.ENVIADA)

    def test_pendentes_nao_repetem_a_mesma_vaga_mas_mostram_a_outra(self):
        self._enviada("Repositor", 30)
        outra = cand_db.registrar_vaga_recebida(cargo="Caixa", whatsapp=NUMERO, decisao=vagas.AGUARDANDO)
        cand_db.registrar_vaga_recebida(cargo="Repositor", whatsapp=NUMERO, decisao=vagas.AGUARDANDO)
        self.assertEqual([v["id"] for v in vagas.vagas_pendentes()], [outra])


class TestConferenciaAntesDoEnvio(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = {"curriculo_path": self.ambiente.curriculo}

    def tearDown(self):
        self.ambiente.encerrar()

    def _achados(self, canal="email", assunto="Candidatura", corpo="Olá, vaga de Caixa", perfil=None, **vaga):
        return checklist.conferir(canal, {"cargo": "Caixa", "email": "rh@loja.com.br", "whatsapp": NUMERO, **vaga}, perfil or self.perfil, assunto, corpo)

    def test_tudo_certo(self):
        self.assertEqual(self._achados(), [])
        self.assertEqual(self._achados("whatsapp", texto="WhatsApp (61) 90000-4333"), [])

    def test_curriculo_faltando_vazio_ou_quebrado(self):
        caminho = os.path.join(self.ambiente.pasta.name, "ruim.pdf")
        self.assertIn("não foi encontrado", checklist.criticos(self._achados(perfil={"curriculo_path": caminho}))[0])
        open(caminho, "wb").close()
        self.assertIn("está vazio", checklist.criticos(self._achados(perfil={"curriculo_path": caminho}))[0])
        with open(caminho, "wb") as arquivo:
            arquivo.write(b"nao sou um pdf")
        self.assertIn("não é um PDF", checklist.criticos(self._achados(perfil={"curriculo_path": caminho}))[0])

    def test_campo_sem_preencher_nao_sai(self):
        self.assertIn("{nome_empresa}", checklist.criticos(self._achados(corpo="Caixa na {nome_empresa}"))[0])
        self.assertIn("[Nome da empresa]", checklist.criticos(self._achados(corpo="Caixa na [Nome da empresa]"))[0])
        self.assertIn("vazia", checklist.criticos(self._achados(corpo="   "))[0])

    def test_destino_invalido_ou_bloqueado(self):
        self.assertIn("inválido", checklist.criticos(self._achados(email="rh@"))[0])
        self.assertIn("bloqueio", checklist.criticos(self._achados(email="noreply@x.com"))[0])
        self.assertIn("inválido", checklist.criticos(self._achados("whatsapp", whatsapp="123"))[0])

    def test_assunto_pedido_pelo_anuncio(self):
        self.assertEqual(self._achados(assunto="vaga  CAIXA", assunto_pedido="Vaga Caixa"), [])
        self.assertIn("Vaga Caixa", checklist.criticos(self._achados(assunto="Candidatura", assunto_pedido="Vaga Caixa"))[0])

    def test_alertas_nao_seguram_o_envio(self):
        achados = self._achados("whatsapp", corpo="Olá, segue meu currículo", texto="Ligue para (61) 90000-0000")
        self.assertEqual({nivel for nivel, _ in achados}, {checklist.ALERTA})
        self.assertEqual(len(achados), 2)
        self.assertEqual(checklist.criticos(achados), [])

    def test_sem_curriculo_nada_sai_e_o_motivo_fica_na_tabela(self):
        _automatico()
        os.remove(self.ambiente.curriculo)
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=SmtpFalso()) as abrir:
            por_whatsapp, = vagas.processar_mensagem(CAIXA, origem="Rainha")
            por_email, = vagas.processar_mensagem(CAIXA_EMAIL.replace("Caixa", "Atendente"), origem="Rainha")
            abrir.assert_not_called()
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        for resultado in (por_whatsapp, por_email):
            vaga = cand_db.obter_vaga_recebida(resultado["id"])
            self.assertEqual(vaga["decisao"], vagas.AGUARDANDO)
            self.assertIn("Conferência antes do envio: o currículo não foi encontrado", vaga["motivo"])

    def test_enviar_agora_devolve_o_motivo(self):
        os.remove(self.ambiente.curriculo)
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Caixa", whatsapp=NUMERO, decisao=vagas.AGUARDANDO)
        ok, detalhe = vagas.enviar_vaga_registrada(vaga_id)
        self.assertFalse(ok)
        self.assertIn("currículo não foi encontrado", detalhe)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.AGUARDANDO)

    def test_falha_da_conferencia_nao_fica_tentando_de_novo(self):
        vaga = {"tentativas_envio": 0, "motivo": "Conferência antes do envio: o currículo não foi encontrado.", "recebida_em": _horas_atras(1)}
        self.assertFalse(vagas._pode_tentar_de_novo(vaga))


class TestContatoSalvo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        _automatico()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_reconhece_pelo_numero_ou_pelo_nome(self):
        recrutadores = [{"destinatario": "whatsapp:61900004837", "contato_whatsapp": ""}, {"destinatario": "whatsapp:61977776666", "contato_whatsapp": "Maria RH"}]
        self.assertIs(wpp.candidatura_da_conversa("+55 61 90000-4837", recrutadores), recrutadores[0])
        self.assertIs(wpp.candidatura_da_conversa("maria rh", recrutadores), recrutadores[1])
        self.assertIsNone(wpp.candidatura_da_conversa("Maria", recrutadores))
        self.assertIsNone(wpp.candidatura_da_conversa("", recrutadores))

    def _enviar(self, titulo):
        vagas.processar_mensagem(CAIXA, origem="Rainha")
        envio, = self.ambiente.envios_whatsapp()
        envio.titulo_conversa = titulo
        envio.ao_concluir(True, "enviado")
        return cand_db.ultima_para_destinatario(cand_db.PREFIXO_WHATSAPP + NUMERO)

    def test_guarda_o_nome_que_aparece_na_conversa(self):
        self.assertEqual(self._enviar("Maria RH")["contato_whatsapp"], "Maria RH")

    def test_numero_nao_e_nome(self):
        self.assertEqual(self._enviar("+55 61 90000-4333")["contato_whatsapp"], "")


class TestProximasAcoes(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(followup_ativo=False)
        self.agora = datetime.now()

    def tearDown(self):
        self.ambiente.encerrar()

    def _candidatura(self, **campos):
        return cand_db.registrar_candidatura("rh@loja.com.br", vaga="Caixa", empresa="Loja", **campos)

    def _tipos(self, momento=None):
        return [a["tipo"] for a in acoes.listar(momento or self.agora)]

    def test_sem_nada_a_fazer(self):
        self.assertEqual(self._tipos(), [])

    def test_ordem_das_mais_urgentes_para_as_outras(self):
        cand_db.registrar_vaga_recebida(cargo="Dev", link="gupy.io/1", decisao=vagas.INSCRICAO_LINK)
        cand_db.registrar_vaga_recebida(cargo="Dev 2", link="gupy.io/2", decisao=vagas.INSCRICAO_LINK, prazo=date.today().isoformat())
        cand_db.registrar_vaga_recebida(cargo="Erro", whatsapp=NUMERO, decisao=vagas.ERRO)
        c = self._candidatura()
        cand_db.agendar_entrevista(c, self.agora + timedelta(hours=20))
        cand_db.agendar_entrevista(self._candidatura(), self.agora + timedelta(days=5), status=cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertEqual(self._tipos(), [acoes.VENCENDO, acoes.ENTREVISTA, acoes.CONFIRMAR, acoes.INSCREVER, acoes.CORRIGIR])

    def test_entrevista_distante_ainda_nao_aparece(self):
        cand_db.agendar_entrevista(self._candidatura(), self.agora + timedelta(days=5))
        self.assertEqual(self._tipos(), [])

    def test_feito_some_e_adiar_volta_no_dia_seguinte(self):
        um = cand_db.registrar_vaga_recebida(cargo="A", whatsapp=NUMERO, decisao=vagas.AGUARDANDO)
        cand_db.registrar_vaga_recebida(cargo="B", whatsapp=NUMERO, decisao=vagas.AGUARDANDO)
        primeira, segunda = acoes.listar(self.agora)
        self.assertEqual(primeira["vaga_id"], um)
        acoes.concluir(primeira)
        acoes.adiar(segunda, momento=self.agora)
        self.assertEqual(self._tipos(), [])
        self.assertEqual(self._tipos(self.agora + timedelta(days=1, minutes=1)), [acoes.CONFERIR])

    def test_resposta_do_recrutador_e_a_nova_volta_a_aparecer(self):
        c = self._candidatura()
        cand_db.registrar_resposta(c, "m1", _horas_atras(1), "rh@loja.com.br", "Retorno", cand_db.RESPONDEU, "Qual sua pretensão?")
        acao, = acoes.listar()
        self.assertEqual((acao["tipo"], acao["detalhe"], acao["candidatura_id"]), (acoes.RESPONDER, "Qual sua pretensão?", c))
        acoes.concluir(acao)
        self.assertEqual(self._tipos(), [])
        cand_db.registrar_resposta(c, "m2", _horas_atras(0), "rh@loja.com.br", "Retorno", cand_db.RESPONDEU, "Pode começar?")
        self.assertEqual(self._tipos(), [acoes.RESPONDER])

    def test_recusa_nao_pede_resposta(self):
        c = self._candidatura()
        cand_db.registrar_resposta(c, "m1", _horas_atras(1), "rh@loja.com.br", "Retorno", cand_db.RECUSADO, "Vaga preenchida")
        self.assertEqual(self._tipos(), [])

    def test_agradecer_depois_da_entrevista(self):
        c = self._candidatura()
        cand_db.agendar_entrevista(c, self.agora + timedelta(hours=1))
        self.assertEqual(self._tipos(self.agora + timedelta(hours=10)), [])
        self.assertEqual(self._tipos(self.agora + timedelta(hours=20)), [acoes.AGRADECER])
        self.assertEqual(self._tipos(self.agora + timedelta(days=9)), [])

    def test_tarefa_feita_entra_no_funil(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Dev", link="gupy.io/1", decisao=vagas.INSCRICAO_LINK)
        acao, = acoes.listar()
        self.assertTrue(acao["tarefa"])
        acoes.concluir(acao)
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.ENVIADA)
        self.assertIsNotNone(vaga["candidatura_id"])

    def test_nao_vou_fazer_cancela_a_vaga_sem_por_no_funil(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Dev", endereco="Rua 1", decisao=vagas.PRESENCIAL)
        acoes.dispensar(acoes.listar()[0])
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.CANCELADA)
        self.assertIsNone(vaga["candidatura_id"])
        self.assertEqual(self._tipos(), [])

    def test_muitas_inscricoes_nao_lotam_a_lista(self):
        for i in range(acoes.MAX_INSCRICOES + 4):
            cand_db.registrar_vaga_recebida(cargo=f"Vaga {i}", link=f"gupy.io/{i}", decisao=vagas.INSCRICAO_LINK, prioridade=i)
        lista = acoes.listar()
        self.assertEqual(len(lista), acoes.MAX_INSCRICOES + 1)
        self.assertEqual(lista[0]["titulo"], f"Vaga {acoes.MAX_INSCRICOES + 3}")  # As de prioridade maior vêm primeiro
        self.assertNotIn("Vaga 0", [a["titulo"] for a in lista])
        self.assertEqual((lista[-1]["titulo"], lista[-1]["pagina"]), ("Mais 4 vaga(s) para se inscrever", "whatsapp"))

    def test_feirao_vira_uma_linha_so(self):
        for cargo in ("Açougueiro", "Auxiliar de Produção", "Copeiro"):
            cand_db.registrar_vaga_recebida(cargo=cargo, empresa="ASAP", endereco="Aeroporto", decisao=vagas.PRESENCIAL, prazo="2099-01-01")
        acao, = acoes.listar()
        self.assertEqual(acao["titulo"], "Feirão: ASAP (3 vagas)")
        self.assertIn("Copeiro", acao["detalhe"])

    def test_vaga_vencida_nao_vira_tarefa(self):
        cand_db.registrar_vaga_recebida(cargo="Dev", link="gupy.io/1", decisao=vagas.INSCRICAO_LINK, prazo="2020-01-01")
        self.assertEqual(self._tipos(), [])

    def test_followups_viram_uma_linha_so(self):
        config_mgr._current_config.update(followup_ativo=True, followup_dias=1, followup_max=1, followup_idade_max_dias=30)
        self._candidatura(data=_horas_atras(72))
        cand_db.registrar_candidatura("rh@outra.com.br", vaga="Caixa", empresa="Outra", data=_horas_atras(72))  # Um follow-up por endereço
        acao, = acoes.listar()
        self.assertEqual((acao["tipo"], acao["titulo"]), (acoes.FOLLOWUP, "2 candidatura(s) sem resposta"))


class TestRespostasSugeridas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.candidatura = {"vaga": "Caixa", "empresa": "Loja Boa"}

    def tearDown(self):
        self.ambiente.encerrar()

    def test_escolhe_pelo_que_o_recrutador_perguntou(self):
        for mensagem, primeira in (("Qual a sua pretensão salarial?", "Informar pretensão salarial"), ("Pode vir amanhã às 14h?", "Confirmar entrevista"),
                                   ("Temos uma entrevista para você", "Confirmar entrevista"), ("Mande RG e CPF", "Enviar documentos"),
                                   ("Onde você mora?", "Informar onde moro"), ("Oi", "Responder recrutador")):
            with self.subTest(mensagem):
                self.assertEqual(respostas.sugerir(mensagem, self.candidatura)[0][0], primeira)

    def test_no_maximo_tres_sem_repetir(self):
        nomes = [nome for nome, _ in respostas.sugerir("entrevista, salário, disponibilidade e documentos", self.candidatura)]
        self.assertEqual(len(nomes), 3)
        self.assertEqual(len(set(nomes)), 3)

    def test_preenche_com_os_seus_dados(self):
        config_mgr._current_config["minha_pretensao"] = "R$ 2.000"
        _, texto = respostas.sugerir("Qual sua pretensão?", self.candidatura)[0]
        self.assertIn("R$ 2.000", texto)
        self.assertIn("Caixa", texto)
        self.assertIn("Maria Silva", texto)

    def test_o_que_falta_fica_a_vista(self):
        _, texto = respostas.sugerir("Qual sua pretensão?", self.candidatura)[0]
        self.assertEqual(email_mgr.placeholders_restantes(texto), ["minha_pretensao"])

    def test_sem_o_cargo_o_campo_fica_a_vista(self):
        _, texto = respostas.sugerir("Oi", {"vaga": "", "empresa": ""})[0]
        self.assertEqual(email_mgr.placeholders_restantes(texto), ["nome_vaga"])

    def test_agradecimento(self):
        texto = respostas.preencher(respostas.AGRADECIMENTO, self.candidatura)
        self.assertIn("Agradeço pela entrevista para a vaga de Caixa na Loja Boa", texto)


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
        config_mgr._current_config.update(followup_ativo=False)
        self.pagina = ctk.CTkFrame(self.root)
        self.caminho = os.path.join(self.ambiente.pasta.name, "execucao.log")
        open(self.caminho, "w", encoding="utf-8").close()
        cand_gui._refs["root"] = self.root
        self.toast = mock.patch.object(cand_gui.tema, "mostrar_toast")
        self.toast.start()

    def tearDown(self):
        self.toast.stop()
        cand_gui._refs.pop("root", None)
        self.pagina.destroy()
        self.ambiente.encerrar()

    def _inicio(self):
        central.criar_pagina(self.pagina, self.root, self.caminho, lambda: None, lambda: None, lambda: None)
        return central._refs["tree_acoes"]

    def test_inicio_lista_conclui_e_guarda_a_selecao(self):
        cand_db.registrar_vaga_recebida(cargo="Dev", empresa="Acme", link="gupy.io/1", decisao=vagas.INSCRICAO_LINK, motivo="Inscreva-se")
        arvore = self._inicio()
        linha, = arvore.get_children()
        self.assertEqual(arvore.item(linha)["values"][:2], [acoes.INSCREVER, "Dev – Acme"])
        self.assertTrue(central._refs["titulo_acoes"].cget("text").startswith("O que fazer hoje (1)"))
        arvore.selection_set(linha)
        central.atualizar_acoes()  # Sem mudança, a tabela não é redesenhada
        self.assertEqual(arvore.selection(), (linha,))
        central.concluir_acao()
        self.assertEqual(arvore.get_children(), ())
        self.assertTrue(central._refs["titulo_acoes"].cget("text").startswith("O que fazer hoje: nada pendente"))

    def test_abrir_vai_direto_ao_que_a_acao_pede(self):
        cand_db.registrar_vaga_recebida(cargo="Dev", link="gupy.io/1", decisao=vagas.INSCRICAO_LINK)
        arvore = self._inicio()
        arvore.selection_set(arvore.get_children()[0])
        with mock.patch.object(central.webbrowser, "open") as abrir:
            central.abrir_acao()
        abrir.assert_called_once_with("https://gupy.io/1")

    def test_erro_na_lista_nao_impede_o_app_de_abrir(self):
        with mock.patch.object(central.proximas_acoes, "listar", side_effect=ValueError("quebrou")):
            self._inicio()
        self.assertEqual(central._refs["numeros"]["enviadas"].cget("text"), "0")

    def test_sem_selecao_so_avisa(self):
        self._inicio()
        central.abrir_acao()
        central.concluir_acao()
        self.assertEqual(central.tema.mostrar_toast.call_count, 2)

    def test_responder_copia_e_abre_sem_enviar(self):
        c = cand_db.registrar_candidatura(cand_db.PREFIXO_WHATSAPP + NUMERO, vaga="Caixa", empresa="Loja")
        cand_db.registrar_resposta(c, "m1", _horas_atras(1), "(61) 90000-4333", "pelo WhatsApp", cand_db.RESPONDEU, "Qual sua pretensão salarial?")
        refs = cand_gui.abrir_respostas(c, modal=False)
        self.assertIn("minha_pretensao", refs["aviso"].cget("text"))
        refs["caixa"].delete("1.0", "end")
        refs["caixa"].insert("1.0", "Minha pretensão é R$ 2.000")
        refs["copiar"]()
        self.assertEqual(refs["dialogo"].clipboard_get(), "Minha pretensão é R$ 2.000")
        with mock.patch.object(cand_gui.wpp, "abrir_whatsapp_com_mensagem") as abrir:
            refs["abrir_conversa"]()
        abrir.assert_called_once_with(NUMERO, mensagem="Minha pretensão é R$ 2.000")
        self.assertEqual(self.ambiente.envios_whatsapp(), [])  # Quem envia é você
        refs["dialogo"].destroy()

    def test_responder_por_email_abre_o_gmail_com_o_texto(self):
        c = cand_db.registrar_candidatura("rh@loja.com.br", vaga="Caixa", assunto="Candidatura")
        refs = cand_gui.abrir_respostas(c, agradecer=True, modal=False)
        self.assertEqual(refs["escolha"].get(), respostas.AGRADECIMENTO)
        with mock.patch.object(cand_gui.webbrowser, "open") as abrir:
            refs["abrir_email"]()
        campos = parse_qs(urlparse(abrir.call_args.args[0]).query)
        self.assertEqual((campos["to"], campos["su"]), (["rh@loja.com.br"], ["Re: Candidatura"]))
        self.assertIn("Agradeço pela entrevista", campos["body"][0])
        refs["dialogo"].destroy()

    def test_tabela_de_vagas_mostra_prazo_e_salario(self):
        with mock.patch.object(whatsapp_gui, "messagebox"):
            whatsapp_gui.criar_pagina(self.pagina, self.root)
            cand_db.registrar_vaga_recebida(cargo="Caixa", whatsapp=NUMERO, decisao=vagas.AGUARDANDO, urgente=True, prazo=date.today().isoformat(),
                                            condicoes='{"salario": "R$ 1.900,00"}')
            whatsapp_gui.atualizar()
            arvore = whatsapp_gui._refs["tree"]
            valores = arvore.set(arvore.get_children()[0])
        self.assertEqual((valores["Prazo"], valores["Salário"]), ("🔥 Vence hoje", "R$ 1.900,00"))


if __name__ == "__main__":
    unittest.main()
