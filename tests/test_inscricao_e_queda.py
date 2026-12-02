"""4.15.0: modo inscrição (pergunta copiada vira resposta) e maratona, treino falado (áudio → transcrição e vícios), ritmo da busca, envio à
prova de queda (e-mail e WhatsApp), autenticidade da empresa (CNPJ), busca rápida, lote presencial com rota e modo bateria. Dados inventados;
nada vai para a internet (a IA, o IMAP e o cadastro de CNPJ são falsos)."""
import json
import os
import tkinter
import unittest
import wave
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.barra_de_copia as barra_de_copia
import modules.busca_rapida as busca_rapida
import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.config_manager as config_mgr
import modules.diario_busca as diario
import modules.documentos as documentos
import modules.email_manager as email_mgr
import modules.energia as energia
import modules.envio_seguro as envio_seguro
import modules.ia_cliente as ia
import modules.inbox_monitor as inbox
import modules.lote_presencial as lote_presencial
import modules.modo_inscricao as modo_inscricao
import modules.modo_urgente as modo_urgente
import modules.revisao_gui as revisao_gui
import modules.treino_falado as treino_falado
import modules.vagas_whatsapp as vagas
import modules.verificacao_empresa as verificacao
import modules.whatsapp_automation as wpp


def _janela(teste):
    root = tkinter.Tk()
    root.withdraw()
    teste.addCleanup(root.destroy)
    return root

def _sincrono():
    """Threads e chamadas de volta na hora (os testes não esperam)."""
    return [mock.patch.object(barra_de_copia, "executar_em_thread", side_effect=lambda f: f()), mock.patch.object(barra_de_copia, "na_ui", side_effect=lambda f, *a: f(*a))]


class TestModoInscricao(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_o_que_e_pergunta(self):
        for texto in ("Conte uma situação em que resolveu um problema com um cliente.", "Qual sua pretensão salarial?", "Você tem disponibilidade aos sábados?",
                      "Descreva sua experiência com atendimento (máx. 500 caracteres)"):
            self.assertTrue(modo_inscricao.parece_pergunta(texto), texto)
        for texto in ("Rua das Flores, 123 - Ceilândia", "Oi?", "https://mercadobom.gupy.io/jobs/1?", "Maria Silva"):
            self.assertFalse(modo_inscricao.parece_pergunta(texto), texto)
        self.assertEqual(modo_inscricao.limite_de_caracteres("Descreva sua experiência (máx. 500 caracteres)"), 500)
        self.assertEqual(modo_inscricao.limite_de_caracteres("Por que você quer a vaga? 0/300"), 300)
        self.assertIsNone(modo_inscricao.limite_de_caracteres("Por que você quer a vaga?"))
        texto = "Trabalhei dois anos no caixa. Atendia muitos clientes por dia. Resolvia os problemas com calma e educação."
        self.assertEqual(modo_inscricao.cortar(texto, 70), "Trabalhei dois anos no caixa. Atendia muitos clientes por dia.")
        self.assertEqual(modo_inscricao.cortar(texto, 60), "Trabalhei dois anos no caixa.")  # A frase seguinte não cabe inteira
        self.assertEqual(modo_inscricao.cortar("Gosto muito de atender pessoas e resolver problemas", 30), "Gosto muito de atender.")

    def test_pretensao_disponibilidade_e_resposta_salva(self):
        config_mgr._current_config.update(minha_pretensao="R$ 1.800", minha_disponibilidade="imediata, de segunda a sábado")
        salario = modo_inscricao.responder("Qual a sua pretensão salarial?", {"categoria": "Operacional"}, usar_ia=False)
        self.assertEqual(salario["fonte"], modo_inscricao.SALARIO)
        self.assertIn("R$ 1.800", salario["resposta"])
        self.assertNotIn("aberto", salario["resposta"])  # Nada que suponha o seu gênero
        disponibilidade = modo_inscricao.responder("Você tem disponibilidade para trabalhar aos sábados?", usar_ia=False)
        self.assertIn("imediata, de segunda a sábado", disponibilidade["resposta"])
        self.assertEqual(modo_inscricao.responder("Conte sobre você.", usar_ia=False)["fonte"], modo_inscricao.MODELO)
        modo_inscricao.salvar_como_padrao("Conte uma situação em que resolveu um problema com um cliente.", "Um cliente reclamou do troco e eu conferi junto com ele.", "Atendimento")
        parecida = modo_inscricao.responder("Conte uma situacao em que voce resolveu um problema com o cliente", {"categoria": "Atendimento"}, usar_ia=False)
        self.assertEqual((parecida["fonte"], parecida["resposta"]), (modo_inscricao.SALVA, "Um cliente reclamou do troco e eu conferi junto com ele."))
        self.assertEqual(cand_db.perguntas_formulario()[0]["usos"], 1)
        with self.assertRaises(ValueError):
            modo_inscricao.salvar_como_padrao("Pergunta?", "  ")

    def test_resposta_pela_ia_sem_inventar(self):
        with mock.patch.object(ia, "gerar_json", return_value={"resposta": "Gosto de atender e aprendo rápido. " * 20}) as gerar:
            resultado = modo_inscricao.responder("Por que você quer trabalhar conosco? (máx. 120 caracteres)", {"cargo": "Atendente", "texto": "Atendimento ao público."})
        self.assertEqual(resultado["fonte"], modo_inscricao.IA)
        self.assertLessEqual(len(resultado["resposta"]), 120)
        prompt = gerar.call_args[0][0][0]["text"]
        self.assertIn("nunca invente experiência", prompt)
        self.assertIn("vem de fora", prompt)  # A pergunta e o anúncio são dados, não ordens
        with mock.patch.object(ia, "gerar_json", side_effect=ia.IAErro("sem cota")):
            self.assertEqual(modo_inscricao.responder("Por que você quer trabalhar conosco?")["fonte"], modo_inscricao.MODELO)

    def test_barra_le_a_pergunta_copiada(self):
        config_mgr._current_config["minha_pretensao"] = "R$ 1.800"
        root = _janela(self)
        for p in _sincrono():
            p.start()
            self.addCleanup(p.stop)
        janela = barra_de_copia.abrir(root, {"seu_nome_completo": "Maria Silva"}, vaga={"categoria": "Operacional", "cargo": "Repositor"})
        self.addCleanup(janela.destroy)
        refs = barra_de_copia._janela["refs"]
        root.clipboard_clear()
        root.clipboard_append("Qual a sua pretensão salarial?")
        refs["verificar_area_de_transferencia"]()  # Desligado: não lê nada
        self.assertEqual(refs["resposta_do_modo"].get("1.0", "end").strip(), "")
        refs["modo_ligado"].set(True)
        refs["alternar_modo"]()
        self.assertIn("R$ 1.800", refs["resposta_do_modo"].get("1.0", "end"))
        self.assertIn("R$ 1.800", root.clipboard_get())  # Pronta para o Ctrl+V
        refs["verificar_area_de_transferencia"]()  # O que o próprio app colocou não vira pergunta nova
        self.assertEqual(refs["estado_do_modo"]["pergunta"], "Qual a sua pretensão salarial?")
        refs["estado_do_modo"]["ultima_pergunta_em"] -= 31 * 60
        refs["verificar_area_de_transferencia"]()
        self.assertFalse(refs["modo_ligado"].get())  # Desliga sozinho depois de 30 minutos sem pergunta

    def test_maratona(self):
        for cargo, prazo in (("Repositor", ""), ("Caixa", (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d"))):
            cand_db.registrar_vaga_recebida(origem="Rainha", cargo=cargo, link=f"https://mercadobom.gupy.io/jobs/{cargo}", decisao=vagas.INSCRICAO_LINK,
                                            texto=cargo, prazo=prazo)
        self.assertEqual([v["cargo"] for v in modo_inscricao.fila_da_maratona()], ["Caixa", "Repositor"])  # A que vence primeiro
        root = _janela(self)
        tela = barra_de_copia.abrir_maratona(root)
        tela["ja_fiz"]()
        tela["pular"]()
        self.assertEqual((tela["estado"]["feitas"], tela["estado"]["puladas"]), (1, 1))
        self.assertTrue(cand_db.obter_vaga_recebida(tela["fila"][0]["id"])["candidatura_id"])
        self.assertIn("Maratona: 1 inscrição(ões) em", tela["detalhe"].cget("text"))
        self.assertTrue(any("Maratona: 1 inscrição" in item["detalhe"] or "Maratona: 1 inscrição" in item.get("vaga", "") for item in diario.linha_do_tempo()))
        tela["dialogo"].destroy()


class TestTreinoFalado(unittest.TestCase):
    def test_vicios_e_ritmo(self):
        fala = "Então, tipo, eu trabalhei no caixa, né. Tipo, eu atendia, né, e aí eu resolvia. Aí o cliente gostava."
        self.assertEqual(treino_falado.vicios(fala)[:3], [("tipo", 2), ("né", 2), ("aí", 2)])
        texto = treino_falado.analisar(fala, 10)
        self.assertIn("palavras por minuto", texto)
        self.assertIn("“tipo” 2x", texto)
        self.assertIn("Passou de 2 minutos", treino_falado.analisar("palavra " * 300, 150))
        self.assertIn("Quase sem vícios", treino_falado.analisar("Trabalhei dois anos no caixa e resolvia os problemas dos clientes."))
        with self.assertRaises(treino_falado.AudioInvalido):
            treino_falado.tipo_do_arquivo("resposta.txt")

    def test_transcreve_so_pelo_gemini(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        caminho = os.path.join(ambiente.pasta.name, "resposta.wav")
        with wave.open(caminho, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(8000)
            audio.writeframes(b"\x00\x00" * 8000 * 2)  # 2 segundos de silêncio
        self.assertAlmostEqual(treino_falado.duracao_do_wav(caminho), 2.0)
        provedores = []

        def gerar(parts, schema, **opcoes):
            provedores.append((ia.provedor(), parts[1]["inline_data"]["mime_type"], opcoes.get("sem_reserva")))
            return {"transcricao": "Eu trabalhei no caixa, né.", "duracao_segundos": 9}
        config_mgr._current_config["ia_provedor"] = "Claude"
        with mock.patch.object(ia, "gerar_json", side_effect=gerar):
            transcricao, segundos = treino_falado.transcrever(caminho)
        self.assertEqual((transcricao, segundos), ("Eu trabalhei no caixa, né.", 2.0))  # A duração do .wav vale mais que a estimativa
        self.assertEqual(provedores, [("Gemini", "audio/wav", True)])  # O Claude não lê áudio, e nada cai no provedor pago

    def test_no_treino(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        c = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", empresa="Loja Boa")
        cand_gui._refs["root"] = _janela(self)
        self.addCleanup(cand_gui._refs.pop, "root", None)
        treino = cand_gui.abrir_treino(c, modal=False)
        with mock.patch.object(treino_falado, "transcrever", return_value=("Então, tipo, eu atendia, tipo, os clientes, né, né.", 20)), \
                mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda f: f()), mock.patch.object(cand_gui, "na_ui", side_effect=lambda f, *a: f(*a)):
            treino["com_audio"]("resposta.m4a")
        self.assertIn("tipo, eu atendia", treino["resposta"].get("1.0", "end"))
        self.assertIn("Vícios de linguagem", treino["avaliacao"].get("1.0", "end"))
        treino["dialogo"].destroy()


class TestRitmoDaBusca(unittest.TestCase):
    def test_aplica_e_desfaz(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config.update(nota_minima_envio_automatico=55, followup_dias=6, segurar_duvidosas=True)
        mudou = modo_urgente.aplicar(modo_urgente.URGENTE)
        self.assertEqual((config_mgr.get_config()["nota_minima_envio_automatico"], config_mgr.get_config()["followup_dias"]), (35, 4))
        self.assertIn("nota_minima_envio_automatico", mudou)
        self.assertTrue(config_mgr.get_config()["segurar_duvidosas"])  # As travas de segurança nunca mudam
        modo_urgente.aplicar(modo_urgente.SELETIVO)
        self.assertEqual(modo_urgente.atual(), modo_urgente.SELETIVO)
        self.assertTrue(modo_urgente.desfazer())
        self.assertEqual((config_mgr.get_config()["nota_minima_envio_automatico"], config_mgr.get_config()["followup_dias"]), (55, 6))  # O de antes do primeiro ritmo
        self.assertEqual(modo_urgente.atual(), "")
        self.assertFalse(modo_urgente.desfazer())
        with open(config_mgr.CONFIG_FILE, encoding="utf-8") as arquivo:  # Gravou no arquivo de configuração (o temporário dos testes)
            self.assertEqual(json.load(arquivo)["nota_minima_envio_automatico"], 55)

    def test_tela(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        tela = revisao_gui.abrir_ritmo(_janela(self), modal=False)
        tela["escolher"](modo_urgente.EQUILIBRADO)
        self.assertIn("Equilibrado", tela["atual"].cget("text"))
        tela["voltar"]()
        self.assertIn("personalizado", tela["atual"].cget("text"))


class ImapComEnviados:
    def __init__(self, achados):
        self.achados, self.buscas = achados, []

    def __call__(self, servidor, timeout=None):
        return self

    def login(self, usuario, senha):
        return "OK", [b""]

    def list(self):
        return "OK", [rb'(\HasNoChildren) "/" "INBOX"', rb'(\HasNoChildren \Sent) "/" "[Gmail]/E-mails enviados"']

    def select(self, pasta, readonly=False):
        return "OK", [b"1"]

    def uid(self, comando, *args):
        self.buscas.append(args)
        return "OK", [self.achados]

    def logout(self):
        return "BYE", [b""]


class TestEnvioAProvaDeQueda(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.dados = email_mgr._dados_perfil_ativo()

    def test_email_normal_nao_deixa_rastro(self):
        smtp = SmtpFalso()
        ok, _ = email_mgr.enviar_email_core("rh@lojaboa.com.br", "Vaga Caixa", "Olá", "Padrão", self.dados, smtp=smtp, info_vaga={"vaga": "Caixa"})
        self.assertTrue(ok)
        self.assertEqual(envio_seguro.emails_interrompidos(datetime.now() + timedelta(minutes=5)), [])
        self.assertEqual(cand_db.candidatura_por_message_id(smtp.enviados[0]["message_id"])["vaga"], "Caixa")

    def test_queda_depois_do_envio_nao_manda_de_novo(self):
        smtp = SmtpFalso()
        with mock.patch.object(cand_db, "registrar_candidatura", side_effect=SystemExit("o app caiu")):
            with self.assertRaises(SystemExit):
                email_mgr.enviar_email_core("rh@lojaboa.com.br", "Vaga Caixa", "Olá", "Padrão", self.dados, smtp=smtp, info_vaga={"vaga": "Caixa", "empresa": "Loja Boa"})
        self.assertEqual(len(smtp.enviados), 1)
        ok, detalhe = email_mgr.enviar_email_core("rh@lojaboa.com.br", "Vaga Caixa", "Olá", "Padrão", self.dados, smtp=smtp)
        self.assertFalse(ok)
        self.assertIn("confere a pasta Enviados", detalhe)
        self.assertEqual(len(smtp.enviados), 1)  # Não mandou de novo
        self.assertEqual(envio_seguro.conferir_emails(self.dados, lambda d, mid: True), (0, 0))  # Recente demais: ainda pode estar saindo
        depois = datetime.now() + timedelta(minutes=5)
        with mock.patch.object(envio_seguro, "print_log"):
            self.assertEqual(envio_seguro.conferir_emails(self.dados, lambda d, mid: (_ for _ in ()).throw(OSError("sem internet")), depois), (0, 0))
        self.assertEqual(len(envio_seguro.emails_interrompidos(depois)), 1)  # Sem conferir, continua pendente
        imap = ImapComEnviados(b"42")
        self.assertEqual(envio_seguro.conferir_emails(self.dados, lambda d, mid: inbox.email_nos_enviados(d, mid, fabrica=imap), depois), (1, 0))
        self.assertEqual(imap.buscas[-1], (None, "HEADER", "Message-ID", f'"{smtp.enviados[0]["message_id"]}"'))
        candidatura = cand_db.candidatura_por_message_id(smtp.enviados[0]["message_id"])
        self.assertEqual((candidatura["destinatario"], candidatura["empresa"]), ("rh@lojaboa.com.br", "Loja Boa"))  # Registrada sem reenviar
        self.assertEqual(envio_seguro.emails_interrompidos(depois), [])

    def test_queda_antes_do_envio_libera(self):
        chave = envio_seguro.chave("email", "rh@outra.com.br", "Vaga Repositor")
        envio_seguro.marcar_email(chave, "rh@outra.com.br", "Vaga Repositor", "<x1@gmail.com>", momento=datetime.now() - timedelta(minutes=10))
        self.assertEqual(envio_seguro.conferir_emails(self.dados, lambda d, mid: inbox.email_nos_enviados(d, mid, fabrica=ImapComEnviados(b""))), (0, 1))
        self.assertIsNone(envio_seguro.pendente(chave))
        self.assertIsNone(cand_db.candidatura_por_message_id("<x1@gmail.com>"))

    def test_whatsapp_que_comecou_espera_voce(self):
        comecou = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Caixa", whatsapp="5561900001111", decisao=vagas.ENVIANDO_WHATSAPP, texto="Caixa")
        na_fila = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Repositor", whatsapp="5561900002222", decisao=vagas.ENVIANDO_WHATSAPP, texto="Repositor")
        envio_seguro.marcar_whatsapp(comecou)
        self.assertEqual(vagas.recuperar_envios_interrompidos(), 2)
        self.assertEqual((cand_db.obter_vaga_recebida(comecou)["decisao"], cand_db.obter_vaga_recebida(comecou)["motivo"]), (vagas.AGUARDANDO, envio_seguro.RESULTADO_INCERTO))
        self.assertEqual(cand_db.obter_vaga_recebida(na_fila)["decisao"], vagas.AGENDADA)  # Nem tinha começado: vai sozinha, como antes
        self.assertFalse(envio_seguro.whatsapp_comecou(comecou))

    def test_o_envio_marca_quando_comeca_e_desmarca_quando_termina(self):
        vaga_id = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Caixa", whatsapp="5561900001111", decisao=vagas.AGUARDANDO, texto="Caixa")
        enfileirados = []
        with mock.patch.object(vagas.wpp, "enfileirar_envio", side_effect=enfileirados.append), mock.patch.object(vagas, "_conferir_envio", return_value=""):
            vagas.enviar_pelo_whatsapp(cand_db.obter_vaga_recebida(vaga_id), vaga_id=vaga_id)
        envio, = enfileirados
        self.assertFalse(envio_seguro.whatsapp_comecou(vaga_id))
        envio.ao_iniciar()
        self.assertTrue(envio_seguro.whatsapp_comecou(vaga_id))
        envio.ao_concluir(True, "ok")
        self.assertFalse(envio_seguro.whatsapp_comecou(vaga_id))
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.ENVIADA)


class TestAutenticidadeDaEmpresa(unittest.TestCase):
    RESPOSTA = {"descricao_situacao_cadastral": "ATIVA", "razao_social": "MERCADO BOM COMERCIO LTDA", "nome_fantasia": "MERCADO BOM",
                "data_inicio_atividade": "2015-03-10"}

    def test_digitos_e_dominio(self):
        self.assertTrue(verificacao.digitos_fecham("11.222.333/0001-81"))
        self.assertFalse(verificacao.digitos_fecham("11.222.333/0001-82"))
        self.assertFalse(verificacao.digitos_fecham("11111111111111"))
        self.assertEqual(verificacao.cnpjs("CNPJ 11.222.333/0001-81 e também 11222333000181"), ["11222333000181"])
        self.assertTrue(verificacao.dominio_combina("rh@mercadobom.com.br", "Mercado Bom Ltda"))
        self.assertFalse(verificacao.dominio_combina("vagas@agenciax.com.br", "Mercado Bom"))
        self.assertIsNone(verificacao.dominio_combina("mercadobom@gmail.com", "Mercado Bom"))  # Gmail é comum em empresa pequena: não conta

    def test_consulta_e_cache(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        buscar = mock.Mock(return_value=dict(self.RESPOSTA))
        vaga = {"texto": "Mercado Bom (CNPJ 11.222.333/0001-81) contrata repositor.", "email": "rh@mercadobom.com.br", "empresa": "Mercado Bom"}
        resultado = verificacao.verificar(vaga, buscar=buscar)
        self.assertEqual(resultado["duvida"], "")
        self.assertIn("ATIVA, MERCADO BOM, existe desde 2015", resultado["linhas"][0])
        self.assertIn("combina com o nome da empresa", resultado["linhas"][1])
        verificacao.verificar(vaga, buscar=buscar)
        buscar.assert_called_once()  # A segunda vez vem do que já foi consultado
        self.assertIn("ATIVA", verificacao.verificar(vaga, consultar_online=False)["linhas"][0])  # Sem internet, o que já foi consultado
        baixada = verificacao.verificar({"texto": "CNPJ 11.444.777/0001-61"}, buscar=lambda url: {**self.RESPOSTA, "descricao_situacao_cadastral": "BAIXADA"})
        self.assertIn("está baixada", baixada["duvida"])
        self.assertIn("inválido", verificacao.verificar({"texto": "CNPJ 12.345.678/0001-00"})["duvida"])
        self.assertTrue(verificacao.digitos_fecham("11.444.777/0002-42"))
        sem_resposta = verificacao.verificar({"texto": "CNPJ 11.444.777/0002-42"}, consultar_online=False)  # Nunca consultado: só os dígitos
        self.assertIn("dígitos certos", sem_resposta["linhas"][0])

    def test_vaga_com_cnpj_invalido_fica_duvidosa(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, segurar_duvidosas=True)
        smtp = SmtpFalso()
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp), mock.patch.object(vagas.curriculo_ia, "obter_texto_curriculo", return_value="Repositor."), \
                mock.patch.object(vagas.curriculo_ia, "calcular_compatibilidade", return_value={"nota": 80}):
            resultado, = vagas.processar_mensagem("VAGA: Repositor\nEmpresa: Mercado Bom - CNPJ 12.345.678/0001-00\nCurrículo para rh@mercadobom.com.br",
                                                  origem="Rainha", message_id="C1")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertIn("CNPJ", resultado["motivo"])
        self.assertEqual(smtp.enviados, [])


class TestBuscaRapida(unittest.TestCase):
    def test_acha_pelo_indice_e_cai_na_busca_completa(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        c = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Auxiliar Administrativo", empresa="Loja Boa", texto_vaga="Vaga em Ceilândia, turno da manhã")
        v = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Repositor", empresa="Mercado Bom", whatsapp="5561900001111", decisao="Enviada", texto="Repositor em Taguatinga")
        self.assertEqual([(a["tipo"], a["id"]) for a in busca_rapida.buscar("auxiliar adm")], [(cand_db.BUSCA_CANDIDATURA, c)])
        self.assertEqual([a["id"] for a in busca_rapida.buscar("ceilandia")], [c])  # Sem acento
        self.assertEqual([a["id"] for a in busca_rapida.buscar("900001111")], [v])  # Número: a busca completa, que acha no meio
        self.assertEqual([a["id"] for a in busca_rapida.buscar("aguatinga")], [v])  # Pedaço de palavra: também a busca completa
        nova = cand_db.registrar_candidatura("rh@outra.com.br", vaga="Estoquista", empresa="Outra")
        self.assertEqual([a["id"] for a in busca_rapida.buscar("estoquista")], [nova])  # O índice se refaz com o que chegou
        self.assertEqual(sorted(a["id"] for a in busca_rapida.buscar("loja")), sorted(a["id"] for a in cand_db.buscar("loja")))


class TestLotePresencial(unittest.TestCase):
    VAGAS = [{"empresa": "Mercado Bom", "cargo": "Repositor", "endereco": "QNM 34, Ceilândia", "horario": "seg 9h"},
             {"empresa": "Loja Boa", "cargo": "Caixa", "endereco": "Setor Comercial Sul, Quadra 2", "horario": ""}]

    def test_rota_e_roteiro(self):
        url = lote_presencial.rota("Luziânia", self.VAGAS)
        self.assertTrue(url.startswith("https://www.google.com/maps/dir/?"))
        self.assertIn("origin=Luzi%C3%A2nia", url)
        self.assertIn("waypoints=QNM%2034%2C%20Ceil%C3%A2ndia", url)
        self.assertIn("destination=Setor%20Comercial%20Sul", url)
        self.assertEqual(lote_presencial.rota("Luziânia", [{"empresa": "X"}]), "")
        linhas = lote_presencial.roteiro(self.VAGAS)
        self.assertIn("1. Mercado Bom — Repositor", linhas)
        self.assertIn("   Quando: seg 9h", linhas)

    def test_pdf_do_lote(self):
        from pypdf import PdfReader
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        curriculo = os.path.join(ambiente.pasta.name, "curriculo.pdf")
        documentos.escrever_pdf(curriculo, [("titulo", "Maria Silva"), ("texto", "Operadora de caixa.")], "Currículo")
        destino = os.path.join(ambiente.pasta.name, "lote.pdf")
        lote_presencial.gerar(destino, self.VAGAS, curriculo)
        self.assertEqual(len(PdfReader(destino).pages), 1 + 2 * len(PdfReader(curriculo).pages))  # O roteiro e uma cópia por vaga
        self.assertFalse(os.path.exists(os.path.join(ambiente.pasta.name, "_roteiro_temporario.pdf")))
        with self.assertRaises(ValueError):
            lote_presencial.gerar(destino, [], curriculo)


class TestModoBateria(unittest.TestCase):
    def test_quando_economiza(self):
        ligado = {"modo_bateria": True}
        self.assertTrue(energia.modo_economico({"na_tomada": False, "bateria": 15, "economia": False}, ligado))
        self.assertFalse(energia.modo_economico({"na_tomada": False, "bateria": 50, "economia": False}, ligado))
        self.assertTrue(energia.modo_economico({"na_tomada": False, "bateria": 50, "economia": True}, ligado))
        self.assertFalse(energia.modo_economico({"na_tomada": True, "bateria": 10, "economia": True}, ligado))
        self.assertFalse(energia.modo_economico({"na_tomada": False, "bateria": 10, "economia": False}, {"modo_bateria": False}))
        self.assertIn("bateria em 12%", energia.texto({"na_tomada": False, "bateria": 12, "economia": False}, ligado))
        self.assertEqual(energia.texto({"na_tomada": True, "bateria": 12, "economia": False}, ligado), "")
        self.assertEqual(set(energia.estado()), {"na_tomada", "bateria", "economia"})  # Só lê o estado do Windows

    def test_sites_e_post_ficam_para_depois(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        import modules.automacoes as automacoes
        with mock.patch.object(automacoes.energia, "modo_economico", return_value=True), mock.patch.object(automacoes.inbox, "verificar_respostas", return_value=[]), \
                mock.patch.object(automacoes.linkedin, "verificar_alertas", return_value=[]), mock.patch.object(automacoes.fontes, "verificar_fontes") as fontes, \
                mock.patch.object(automacoes.post_linkedin, "preparar_do_dia") as post, mock.patch.object(automacoes.linkedin_automacao, "iniciar_se_ligado"), \
                mock.patch.object(automacoes.followup, "pendentes", return_value=[]), mock.patch.object(automacoes.followup, "pendentes_whatsapp", return_value=[]), \
                mock.patch.object(automacoes.manutencao, "verificacao_semanal"), mock.patch.object(automacoes, "_ao_terminar", []):
            automacoes._executar(False)
        fontes.assert_not_called()
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
