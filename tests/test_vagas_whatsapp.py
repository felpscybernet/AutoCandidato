import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.email_manager as email_mgr
import modules.gemini_api as gemini
import modules.vagas_whatsapp as vagas

# Mensagens no formato das que chegam da "Rainha" (e-mails fictícios onde o texto original vinha cortado)
TRES_VAGAS = """BSB 26.10.26
Operador Logístico

R$ 2.000,00 (Bruto Mensal)
Asa Norte - Distrito Federal
Empresa de Nome Confidencial

Exigências
CNH categoria B

Interessados enviar o currículo por e-mail com o seguinte assunto “Operador Logístico”.

Enviar e-mail para:
univitta.alimentacao@gmail.com

VAGA DIVULGADA PELO PROJETO SOCIAL EMPREGAR DF
BSB 26.10.26
Vendedor Externo

R$ 1.621,00 (+ Comissão de R$ 1.000,00 a R$ 3.000,00)
Novo Gama - GO
Empresa: Vero Internet

Interessados devem enviar o currículo e o cargo desejado pelo WhatsApp no número
(61) 90000-4333

VAGA DIVULGADA PELO PROJETO SOCIAL EMPREGAR DF
BSB 26.10.26
Encarregado Operacional

R$ 3.654,39 (Bruto Mensal)
Brasília - Distrito Federal
Empresa de Nome Confidencial

Exigências
Conhecimento em gestão de indicadores"""

COPIADAS = """[17:15, 27/10/2026] Rainha: BSB 27.10.26
Suporte Técnico de TI

Salário A Combinar
Águas Claras - Distrito Federal
Empresa de Nome Confidencial

Exigências
Conhecimentos em Windows, hardware e redes.

Interessados enviar o currículo por e-mail com o seguinte assunto “Vaga – Suporte Técnico de TI”.

Enviar e-mail para: vagas.suporte@empresa-ti.com.br
[17:15, 27/10/2026] Rainha: FB 27.10.26
AUXILIAR DE ESCRITÓRIO

Salário: combina
Local de Trabalho: Guará II

Os interessados deverão enviar currículo para o endereço rh@aquecedores-gas.com.br"""

SUPORTE_TI, AUXILIAR = vagas.separar_mensagens_coladas(COPIADAS)


class TestLeituraDasVagas(unittest.TestCase):
    def test_separa_varias_vagas_da_mesma_mensagem(self):
        trechos = vagas.separar_vagas(TRES_VAGAS)
        self.assertEqual(len(trechos), 3)
        self.assertTrue(all(t.startswith("BSB 26.10.26") for t in trechos))
        self.assertIn("univitta.alimentacao@gmail.com", trechos[0])

    def test_remove_prefixo_das_mensagens_copiadas(self):
        self.assertTrue(SUPORTE_TI.startswith("BSB 27.10.26"))
        self.assertTrue(AUXILIAR.startswith("FB 27.10.26"))

    def test_assunto_pedido_no_anuncio(self):
        self.assertEqual(vagas.extrair_assunto_pedido(SUPORTE_TI), "Vaga – Suporte Técnico de TI")
        self.assertEqual(vagas.extrair_assunto_pedido(TRES_VAGAS), "Operador Logístico")
        self.assertEqual(vagas.extrair_assunto_pedido("Assunto: Vaga Auxiliar\nEnvie para x@y.com"), "Vaga Auxiliar")
        self.assertEqual(vagas.extrair_assunto_pedido(AUXILIAR), "")

    def test_leitura_local(self):
        operador, vendedor, encarregado = vagas.analisar_localmente(TRES_VAGAS)
        self.assertEqual((operador["cargo"], operador["email"], operador["assunto_pedido"], operador["empresa"]),
                         ("Operador Logístico", "univitta.alimentacao@gmail.com", "Operador Logístico", "Confidencial"))
        self.assertEqual((vendedor["cargo"], vendedor["email"], vendedor["whatsapp"], vendedor["empresa"]),
                         ("Vendedor Externo", "", "61900004333", "Vero Internet"))
        self.assertEqual((encarregado["cargo"], encarregado["email"], encarregado["whatsapp"]), ("Encarregado Operacional", "", ""))
        self.assertEqual(vagas.analisar_localmente(AUXILIAR)[0]["cargo"], "Auxiliar de Escritório")

    def test_cargo_em_maiusculas_mantem_siglas(self):
        self.assertEqual(vagas._titulo("SUPORTE DE TI"), "Suporte de TI")
        self.assertEqual(vagas._titulo("VAGA PARA SDR"), "Vaga para SDR")
        self.assertEqual(vagas._titulo("ANALISTA DE RH JR"), "Analista de RH JR")

    def test_mensagem_comum_nao_e_vaga(self):
        self.assertEqual(vagas.analisar_localmente("Cuidado com essa chuva, filho!"), [])

    def test_decisoes(self):
        base = {"modo": vagas.MODO_AUTOMATICO, "nota_minima": 50, "limite_dia": 20, "enviadas_hoje": 0, "filtro": (True, "")}
        vaga = {"email": "rh@acme.com", "whatsapp": ""}
        self.assertEqual(vagas.decidir(vaga, 80, base)[0], vagas._ENVIAR)
        self.assertEqual(vagas.decidir(vaga, None, base)[0], vagas._ENVIAR)  # Sem nota (sem currículo legível) não bloqueia
        self.assertEqual(vagas.decidir(vaga, 30, base)[0], vagas.IGNORADA)
        self.assertEqual(vagas.decidir(vaga, 80, {**base, "modo": vagas.MODO_CONFIRMAR})[0], vagas.AGUARDANDO)
        self.assertEqual(vagas.decidir(vaga, 80, {**base, "enviadas_hoje": 20})[0], vagas.LIMITE)
        self.assertEqual(vagas.decidir(vaga, 80, {**base, "ja_enviado": "10/10/2026"})[0], vagas.DUPLICADA)
        self.assertEqual(vagas.decidir(vaga, 80, {**base, "bloqueado": True})[0], vagas.BLOQUEADA)
        self.assertEqual(vagas.decidir(vaga, 80, {**base, "filtro": (False, "proibida")})[0], vagas.IGNORADA)
        self.assertEqual(vagas.decidir({"email": "", "whatsapp": "61900004333"}, None, base)[0], vagas.VIA_WHATSAPP)
        self.assertEqual(vagas.decidir({"email": "", "whatsapp": ""}, None, base)[0], vagas.SEM_CONTATO)


class TestEnvioAutomatico(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=50,
                                          limite_envios_automaticos_dia=20, carta_sob_medida_automatica=True)
        self.smtp = SmtpFalso()
        self.nota = 80
        self._patches = [mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp),
                         mock.patch.object(curriculo_ia, "obter_texto_curriculo", return_value="Técnico em TI: Windows, redes e hardware."),
                         mock.patch.object(curriculo_ia, "calcular_compatibilidade", side_effect=lambda *a, **k: {"nota": self.nota})]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.ambiente.encerrar()

    def test_envia_sozinho_com_o_assunto_pedido_e_nao_repete(self):
        resultado, = vagas.processar_mensagem(SUPORTE_TI, origem="Rainha", message_id="M1")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)
        enviado = self.smtp.enviados[0]
        self.assertEqual((enviado["to"], enviado["subject"]), ("vagas.suporte@empresa-ti.com.br", "Vaga – Suporte Técnico de TI"))
        self.assertIn("Maria Silva", enviado["contents"])  # Assinatura do perfil
        self.assertEqual(enviado["attachments"], self.ambiente.curriculo)
        candidatura = cand_db.listar()[0]
        self.assertEqual((candidatura["origem"], candidatura["vaga"], candidatura["compatibilidade"]), ("WhatsApp (Rainha)", "Suporte Técnico de TI", 80))
        registro = cand_db.listar_vagas_recebidas()[0]
        self.assertEqual((registro["decisao"], registro["candidatura_id"]), (vagas.ENVIADA, candidatura["id"]))

        repetida, = vagas.processar_mensagem(SUPORTE_TI, origem="Rainha", message_id="M2")  # Mãe reenviou a mesma vaga
        self.assertEqual(repetida["decisao"], vagas.DUPLICADA)
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_uma_mensagem_com_tres_vagas(self):
        decisoes = [r["decisao"] for r in vagas.processar_mensagem(TRES_VAGAS, origem="Rainha")]
        self.assertEqual(decisoes, [vagas.ENVIADA, vagas.VIA_WHATSAPP, vagas.SEM_CONTATO])
        self.assertEqual(self.smtp.enviados[0]["subject"], "Operador Logístico")

    def test_compatibilidade_baixa_nao_envia(self):
        self.nota = 20
        resultado, = vagas.processar_mensagem(AUXILIAR, origem="Rainha")
        self.assertEqual((resultado["decisao"], resultado["compatibilidade"]), (vagas.IGNORADA, 20))
        self.assertEqual(self.smtp.enviados, [])

    def test_nota_minima_zero_envia_todas_sem_gastar_ia_com_a_nota(self):
        """As vagas com nota baixa ficavam de fora e acabavam enviadas uma a uma no 'Enviar agora'."""
        config_mgr._current_config.update(nota_minima_envio_automatico=0, nota_minima_ti=0, nota_minima_administrativo=0,
                                          nota_minima_atendimento=0, nota_minima_operacional=0)
        with mock.patch.object(curriculo_ia, "calcular_compatibilidade") as calcular:
            resultado, = vagas.processar_mensagem(AUXILIAR, origem="Rainha")
        calcular.assert_not_called()
        self.assertEqual((resultado["decisao"], resultado["compatibilidade"]), (vagas.ENVIADA, None))
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_no_modo_confirmar_a_nota_aparece_mesmo_com_minimo_zero(self):
        config_mgr._current_config.update(nota_minima_envio_automatico=0, whatsapp_modo=vagas.MODO_CONFIRMAR)
        resultado, = vagas.processar_mensagem(AUXILIAR, origem="Rainha")
        self.assertEqual((resultado["decisao"], resultado["compatibilidade"]), (vagas.AGUARDANDO, 80))

    def test_modo_confirmacao_e_enviar_agora(self):
        config_mgr._current_config["whatsapp_modo"] = vagas.MODO_CONFIRMAR
        resultado, = vagas.processar_mensagem(AUXILIAR, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertEqual(self.smtp.enviados, [])
        ok, _ = vagas.enviar_vaga_registrada(resultado["id"])
        self.assertTrue(ok)
        self.assertEqual(self.smtp.enviados[0]["to"], "rh@aquecedores-gas.com.br")
        self.assertEqual(self.smtp.enviados[0]["subject"], "Candidatura – Auxiliar de Escritório – Maria Silva")
        self.assertEqual(cand_db.obter_vaga_recebida(resultado["id"])["decisao"], vagas.ENVIADA)

    def test_limite_diario(self):
        config_mgr._current_config["limite_envios_automaticos_dia"] = 1
        vagas.processar_mensagem(SUPORTE_TI, origem="Rainha")
        resultado, = vagas.processar_mensagem(AUXILIAR, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.LIMITE)
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_simulacao_nao_envia_nem_registra(self):
        resultado, = vagas.processar_mensagem(SUPORTE_TI, origem="Rainha", simular=True)
        self.assertEqual(resultado["decisao"], vagas.SIMULACAO)
        self.assertEqual((self.smtp.enviados, cand_db.listar_vagas_recebidas()), ([], []))

    def test_email_bloqueado(self):
        email_mgr._blocked_emails_list.append("@empresa-ti.com.br")
        resultado, = vagas.processar_mensagem(SUPORTE_TI, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.BLOQUEADA)

    def test_carta_sob_medida_com_ia(self):
        carta = {"assunto": "Assunto inventado pela IA", "corpo": "Prezados, ... Maria Silva"}
        with mock.patch.object(gemini, "gemini_configurado", return_value=True), \
             mock.patch.object(vagas, "analisar_com_ia", side_effect=lambda texto, *a: vagas.analisar_localmente(texto)), \
             mock.patch.object(curriculo_ia, "gerar_carta_sob_medida", return_value=carta):
            vagas.processar_mensagem(SUPORTE_TI, origem="Rainha")
        enviado = self.smtp.enviados[0]
        self.assertEqual(enviado["contents"], carta["corpo"])
        self.assertEqual(enviado["subject"], "Vaga – Suporte Técnico de TI")  # O assunto exigido pelo anúncio prevalece


class TestLeituraComIA(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_ia_nunca_inventa_contato(self):
        resposta = {"vagas": [{"cargo": "Dev", "empresa": "", "local": "", "email": "inventado@empresa.com",
                               "whatsapp": "61999998888", "assunto_pedido": "", "texto": "Vaga de Dev"}]}
        with mock.patch.object(gemini, "gerar_json", return_value=resposta):
            vaga, = vagas.analisar_com_ia("Vaga de Dev, mande mensagem para a recrutadora")
        self.assertEqual((vaga["email"], vaga["whatsapp"]), ("", ""))

    def test_ia_mantem_contatos_reais(self):
        resposta = {"vagas": [{"cargo": "Suporte Técnico de TI", "empresa": "", "local": "Águas Claras",
                               "email": "VAGAS.SUPORTE@empresa-ti.com.br", "whatsapp": "", "assunto_pedido": "", "texto": SUPORTE_TI}]}
        with mock.patch.object(gemini, "gerar_json", return_value=resposta):
            vaga, = vagas.analisar_com_ia(SUPORTE_TI)
        self.assertEqual(vaga["email"], "vagas.suporte@empresa-ti.com.br")
        self.assertEqual(vaga["assunto_pedido"], "Vaga – Suporte Técnico de TI")  # Completado pela leitura local

    def test_conversa_comum_nao_vai_para_a_ia(self):
        """Cada 'Tem feijão na geladeira' da conversa ia para a IA: agora é descartado na hora."""
        with mock.patch.object(vagas.ia, "ia_configurada", return_value=True), \
             mock.patch.object(vagas.ia, "gerar_json", side_effect=AssertionError("chamou a IA")):
            for texto in ("Tem feijão na geladeira para temperar", "Cadê as entrevistas eh?", "Pois é", "0:19", ""):
                self.assertEqual(vagas.analisar_mensagem(texto), ([], "local"))

    def test_o_que_pode_ser_vaga_vai_para_a_ia(self):
        resposta = {"vagas": [{"cargo": "Garçom", "empresa": "", "local": "", "email": "", "whatsapp": "61900009730",
                               "assunto_pedido": "", "texto": "Precisa-se de garçom"}]}
        with mock.patch.object(vagas.ia, "ia_configurada", return_value=True), \
             mock.patch.object(vagas.ia, "gerar_json", return_value=resposta) as gerar:
            for texto in ("Precisa-se de garçom. Chamar no (61) 90000-9730", "Mandar currículo para rh@loja.com.br",
                          "Ligar para 61 90000-9730 e falar com a Ana"):
                self.assertEqual(vagas.analisar_mensagem(texto)[1], "ia")
            self.assertEqual(vagas.analisar_mensagem("", imagem_b64="aW1hZ2Vt")[1], "ia")  # Imagens sempre vão
        self.assertEqual(gerar.call_count, 4)


VENDEDOR = """BSB 26.10.26
Vendedor Externo

R$ 1.621,00 (+ Comissão de R$ 1.000,00 a R$ 3.000,00)
Novo Gama - GO
Empresa: Vero Internet

Interessados devem enviar o currículo e o cargo desejado pelo WhatsApp no número
(61) 90000-4333"""


class TestEnvioPeloWhatsApp(unittest.TestCase):
    """Vagas que pedem o currículo pelo WhatsApp: mensagem + PDF pelo WhatsApp Web, sem você anexar nada."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0,
                                          whatsapp_enviar_pelo_whatsapp=True, limite_envios_whatsapp_dia=10)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_vaga_que_pede_pelo_whatsapp_vai_com_mensagem_e_curriculo(self):
        resultado, = vagas.processar_mensagem(VENDEDOR, origem="Rainha", message_id="M1")
        self.assertEqual(resultado["decisao"], vagas.ENVIANDO_WHATSAPP)
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual((envio.numero, envio.anexo, envio.descricao), ("61900004333", self.ambiente.curriculo, "Vendedor Externo"))
        self.assertIn("vaga de Vendedor Externo", envio.texto)
        self.assertIn("Maria Silva", envio.texto)  # Assinatura do perfil
        self.assertEqual(self.ambiente.sessoes_whatsapp, [""])  # Sem monitoramento ligado, abre o WhatsApp Web só para enviar

        envio.ao_concluir(True, "mensagem e currículo enviados para (61) 90000-4333.")  # O WhatsApp Web terminou
        vaga = cand_db.obter_vaga_recebida(resultado["id"])
        self.assertEqual(vaga["decisao"], vagas.ENVIADA)
        self.assertIn("pelo WhatsApp para (61) 90000-4333", vaga["motivo"])
        candidatura = cand_db.obter(vaga["candidatura_id"])
        self.assertEqual((candidatura["destinatario"], candidatura["origem"], candidatura["followup_desativado"]),
                         ("whatsapp:61900004333", "WhatsApp (Rainha)", 0))  # Entra no funil (follow-up só pelo WhatsApp, se ligado)
        self.assertEqual(cand_db.descrever_destinatario(candidatura["destinatario"]), "WhatsApp (61) 90000-4333")

    def test_nao_manda_duas_vezes_para_o_mesmo_numero(self):
        vagas.processar_mensagem(VENDEDOR, origem="Rainha")
        na_fila, = vagas.processar_mensagem(VENDEDOR, origem="Rainha")  # Chegou de novo antes de o envio terminar
        self.assertEqual(na_fila["decisao"], vagas.DUPLICADA)
        envio, = self.ambiente.envios_whatsapp()
        envio.ao_concluir(True, "ok")
        depois, = vagas.processar_mensagem(VENDEDOR, origem="Rainha")
        self.assertEqual(depois["decisao"], vagas.DUPLICADA)
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_limite_diario_do_whatsapp_agenda_para_amanha(self):
        config_mgr._current_config["limite_envios_whatsapp_dia"] = 1
        vagas.processar_mensagem(VENDEDOR, origem="Rainha")
        outro, = vagas.processar_mensagem(VENDEDOR.replace("90000-4333", "90000-1928"), origem="Rainha")
        self.assertEqual(outro["decisao"], vagas.AGENDADA)  # Não se perde: sai sozinha amanhã
        self.assertIn("limite de 1 envios pelo WhatsApp por dia", outro["motivo"])
        amanha = (datetime.now() + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        self.assertEqual(cand_db.obter_vaga_recebida(outro["id"])["enviar_depois_de"], amanha.strftime("%Y-%m-%d %H:%M:%S"))
        self.assertEqual(len(self.ambiente.envios_whatsapp()), 1)

    def test_falha_no_whatsapp_fica_registrada(self):
        resultado, = vagas.processar_mensagem(VENDEDOR, origem="Rainha")
        envio, = self.ambiente.envios_whatsapp()
        envio.ao_concluir(False, "o número (61) 90000-4333 não tem WhatsApp (ou é inválido).")
        vaga = cand_db.obter_vaga_recebida(resultado["id"])
        self.assertEqual((vaga["decisao"], vaga["candidatura_id"]), (vagas.ERRO, None))
        self.assertIn("não tem WhatsApp", vaga["motivo"])

    def test_opcao_desligada_so_avisa_e_enviar_agora_manda_pelo_whatsapp(self):
        config_mgr._current_config["whatsapp_enviar_pelo_whatsapp"] = False
        resultado, = vagas.processar_mensagem(VENDEDOR, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.VIA_WHATSAPP)
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        ok, detalhe = vagas.enviar_vaga_registrada(resultado["id"])
        self.assertTrue(ok, detalhe)
        self.assertEqual(cand_db.obter_vaga_recebida(resultado["id"])["decisao"], vagas.ENVIANDO_WHATSAPP)
        envio, = self.ambiente.envios_whatsapp()
        envio.ao_concluir(True, "ok")
        self.assertIn("(envio manual)", cand_db.obter_vaga_recebida(resultado["id"])["motivo"])

    def test_vagas_pendentes_sem_repetir_destino(self):
        def registrar(decisao, email="", whatsapp=""):
            cand_db.registrar_vaga_recebida(cargo="Vaga", email=email, whatsapp=whatsapp, decisao=decisao)
        registrar(vagas.IGNORADA, email="rh@a.com.br")
        registrar(vagas.AGUARDANDO, email="rh@a.com.br")  # A mesma empresa duas vezes: entra uma vez só
        registrar(vagas.VIA_WHATSAPP, whatsapp="61900004333")
        registrar(vagas.ENVIADA, email="rh@b.com.br")
        registrar(vagas.SEM_CONTATO)
        registrar(vagas.IGNORADA, email="vagas@spam.com")  # Na lista de bloqueio
        cand_db.registrar_candidatura("rh@c.com.br")
        registrar(vagas.ERRO, email="rh@c.com.br")  # Já se candidatou
        pendentes = vagas.vagas_pendentes()
        self.assertEqual(sorted(v["email"] or v["whatsapp"] for v in pendentes), ["61900004333", "rh@a.com.br"])

    def test_simulacao_mostra_o_numero_e_nao_envia(self):
        resultado, = vagas.processar_mensagem(VENDEDOR, origem="Simulação", simular=True)
        self.assertEqual(resultado["decisao"], vagas.SIMULACAO)
        self.assertIn("WhatsApp (61) 90000-4333", resultado["motivo"])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])


if __name__ == "__main__":
    unittest.main()
