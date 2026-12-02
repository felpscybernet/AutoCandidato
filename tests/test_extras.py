"""Filtro anti-golpe, mesma vaga por outro contato, cópia de segurança, planilha, resumo da semana, avisos no celular
e a memória das respostas da IA."""
import csv
import io
import os
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.filtro_golpe as filtro_golpe
import modules.ia_cliente as ia
import modules.notificacoes as notificacoes
import modules.vagas_whatsapp as vagas
import modules.whatsapp_seguranca as seguranca

PELO_TELEGRAM_DE_VERDADE = notificacoes._pelo_telegram  # Os testes bloqueiam o Telegram; este teste usa a função com a rede simulada


class TestFiltroAntiGolpe(unittest.TestCase):
    def test_reconhece_os_golpes_comuns(self):
        casos = {
            "Vaga de digitador! Taxa de inscrição de R$ 50,00 via Pix. Envie currículo para rh@x.com": "pede pagamento para se candidatar",
            "Para garantir a vaga é preciso comprar o kit de trabalho (R$ 89,90).": "pede pagamento para se candidatar",
            "Faça um pix de R$ 30 para reservar sua entrevista": "pede pagamento para se candidatar",
            "Para confirmar a entrevista, me passe o código de 6 dígitos que chegou no seu WhatsApp": "pede senha, código ou dados do cartão",
            "Trabalhe em casa e ganhe R$ 500 por dia curtindo vídeos!": "promete ganho fácil",
            "Ganhe até R$ 150 por hora avaliando produtos no celular": "promete ganho fácil",
        }
        for texto, sinal in casos.items():
            with self.subTest(texto=texto):
                self.assertIn(sinal, filtro_golpe.sinais_de_golpe(texto))

    def test_vagas_normais_passam(self):
        for texto in ("Auxiliar de estoque. Salário R$ 1.621,00 + VT + VR. Pagamento semanal via Pix. Currículo: rh@loja.com.br",
                      "Diarista R$ 120 por dia. Interessados enviar currículo pelo WhatsApp (61) 90000-1928",
                      "Exame admissional por conta da empresa. Não cobramos nenhuma taxa.",
                      "Vendedor: ganhe comissão de 5% sobre as vendas"):
            with self.subTest(texto=texto):
                self.assertEqual(filtro_golpe.sinais_de_golpe(texto), [])


class TestDecisoesNovas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0,
                                          nota_minima_administrativo=0, nota_minima_operacional=0,
                                          nota_minima_atendimento=0, nota_minima_ti=0)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_anuncio_suspeito_nao_recebe_curriculo_sozinho(self):
        smtp = SmtpFalso()
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp):
            resultado, = vagas.processar_mensagem("Vaga de Digitador home office. Taxa de inscrição R$ 49,90. "
                                                  "Envie seu currículo para vagas@digita.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.SUSPEITA)
        self.assertIn("pede pagamento", resultado["motivo"])
        self.assertEqual(smtp.enviados, [])
        self.assertNotIn(resultado["id"], [v["id"] for v in vagas.vagas_pendentes()])  # Nem em "Enviar todas as pendentes"

    def test_mesma_vaga_por_outro_contato_nao_e_enviada_de_novo(self):
        cand_db.registrar_candidatura("rh@mercadobom.com.br", empresa="Mercado Bom", vaga="Repositor", followup_desativado=True)
        smtp = SmtpFalso()
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp):
            resultado, = vagas.processar_mensagem("Vaga: Repositor\nEmpresa: Mercado Bom\nCurrículos para vagas.mercadobom@gmail.com",
                                                  origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.DUPLICADA)
        self.assertIn("a mesma vaga (Repositor – Mercado Bom)", resultado["motivo"])
        self.assertEqual(smtp.enviados, [])
        self.assertIsNone(cand_db.candidatura_parecida("Confidencial", "Repositor"))  # Sem nome de empresa não compara

    def test_historico_da_empresa(self):
        primeira = cand_db.registrar_candidatura("rh@acme.com", empresa="ACME", vaga="Estoquista")
        segunda = cand_db.registrar_candidatura("whatsapp:61988887777", empresa="Acme", vaga="Vendedor")
        self.assertEqual([c["id"] for c in cand_db.candidaturas_da_empresa("acme", excluir_id=segunda)], [primeira])
        self.assertEqual(cand_db.candidaturas_da_empresa("Confidencial"), [])


class TestCopiaPlanilhaEResumo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_copia_de_seguranca_por_dia_guarda_as_ultimas(self):
        cand_db.registrar_candidatura("rh@a.com", empresa="A")
        pasta = os.path.join(self.ambiente.pasta.name, "backups")
        self.assertTrue(cand_db.backup_do_dia())
        self.assertIsNone(cand_db.backup_do_dia())  # Já tem a de hoje
        for i in range(4):
            with mock.patch.object(cand_db, "datetime", wraps=datetime) as relogio:
                relogio.now.return_value = datetime(2026, 1, 1, 10, 0, i)
                cand_db.fazer_backup(pasta, manter=3)
        self.assertEqual(len(os.listdir(pasta)), 3)
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(os.path.join(pasta, sorted(os.listdir(pasta))[-1]))) as con:
            self.assertEqual(con.execute("SELECT empresa FROM candidaturas").fetchone()[0], "A")

    def test_planilha_abre_no_excel_e_nao_vira_formula(self):
        cand_db.registrar_candidatura("whatsapp:61900004837", empresa="Loja Boa", vaga="=HYPERLINK(\"x\")", categoria="Atendimento")
        cand_db.registrar_candidatura("rh@acme.com", empresa="ACME", vaga="Auxiliar Administrativo")
        caminho = os.path.join(self.ambiente.pasta.name, "candidaturas.csv")
        self.assertEqual(cand_db.exportar_csv(caminho), 2)
        with open(caminho, "rb") as f:
            self.assertTrue(f.read().startswith(b"\xef\xbb\xbf"))  # Excel reconhece os acentos
        with open(caminho, encoding="utf-8-sig", newline="") as f:
            linhas = list(csv.reader(f, delimiter=";"))
        self.assertEqual(linhas[0][:5], ["Enviada em", "Empresa", "Vaga", "Tipo", "Canal"])
        whatsapp = next(l for l in linhas if l[1] == "Loja Boa")
        self.assertEqual((whatsapp[2], whatsapp[4], whatsapp[5]), ("'=HYPERLINK(\"x\")", "WhatsApp", "WhatsApp (61) 90000-4837"))

    def test_resumo_da_semana(self):
        cand_db.registrar_candidatura("rh@a.com", empresa="A", categoria="Administrativo")
        cand_db.registrar_candidatura("whatsapp:61900004837", empresa="B", categoria="Atendimento")
        antiga = (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S")
        cand_db.registrar_candidatura("rh@velha.com", empresa="Velha", data=antiga)
        cand_db.registrar_vaga_recebida(cargo="Feirão", decisao="Presencial", texto="Compareça")
        resumo = cand_db.resumo_do_periodo(7)
        self.assertEqual((resumo["enviadas"], resumo["recebidas"], resumo["tarefas_pendentes"]), (2, 1, 1))
        self.assertEqual(resumo["por_canal"], {"E-mail": 1, "WhatsApp": 1})
        texto = cand_db.texto_do_resumo(resumo)
        self.assertIn("2 candidatura(s) enviada(s): 1 E-mail, 1 WhatsApp", texto)
        self.assertIn("1 tarefa(s) esperando você", texto)
        self.assertNotIn("\n\n\n", texto)

    def test_janelas_do_funil(self):
        root = tkinter.Tk()
        root.withdraw()
        try:
            cand_gui._refs["root"] = root
            cand_db.registrar_candidatura("rh@a.com", empresa="A")
            janela = cand_gui.abrir_resumo(modal=False)
            self.assertIn("1 candidatura(s) enviada(s)", janela["texto"])
            janela["dialogo"].destroy()
            caminho = os.path.join(self.ambiente.pasta.name, "export.csv")
            with mock.patch.object(cand_gui.tema, "mostrar_toast") as toast:
                self.assertEqual(cand_gui.exportar_planilha(caminho), caminho)
                cand_gui.talvez_mostrar_resumo_semanal()
                cand_gui.talvez_mostrar_resumo_semanal()  # Só uma vez por semana
            self.assertEqual([c.args[1] for c in toast.call_args_list], ["📊 Planilha exportada", "📈 Resumo da semana"])
        finally:
            cand_gui._refs.pop("root", None)
            root.destroy()


class TestAvisosNoCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config["notificar_por_email"] = True

    def tearDown(self):
        self.ambiente.encerrar()

    def test_aviso_vai_para_o_seu_email_sem_anexo_e_fora_do_historico(self):
        smtp = SmtpFalso()
        with mock.patch.object(email_mgr, "_abrir_smtp", return_value=smtp):
            self.assertTrue(notificacoes.notificar("⏰ Entrevista chegando", "qui 31/10 às 14:00 — Loja Boa", em_segundo_plano=False))
            self.assertFalse(notificacoes.notificar("⏰ Entrevista chegando", "qui 31/10 às 14:00 — Loja Boa", em_segundo_plano=False))
        aviso, = smtp.enviados
        self.assertEqual((aviso["to"], aviso["subject"], aviso["attachments"]),
                         ("eu@gmail.com", "[AutoCandidato] ⏰ Entrevista chegando", None))
        self.assertIn("Para desligar", aviso["contents"])
        self.assertFalse(os.path.exists(config_mgr.get_config()["log_path"]))  # Não aparece no histórico de envios

    def test_desligado_nao_manda_nada(self):
        config_mgr._current_config["notificar_por_email"] = False
        with mock.patch.object(email_mgr, "_abrir_smtp") as abrir:
            self.assertFalse(notificacoes.notificar("Teste", "nada"))
        abrir.assert_not_called()

    def test_telegram_opcional(self):
        config_mgr._current_config.update(notificar_por_email=False, telegram_token="123:abc", telegram_chat_id="999")
        pedidos = []

        class Resposta(io.BytesIO):
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *erro):
                return False
        with mock.patch.object(notificacoes, "_pelo_telegram", PELO_TELEGRAM_DE_VERDADE), \
             mock.patch.object(notificacoes.urllib.request, "urlopen",
                               side_effect=lambda url, data=None, timeout=None: pedidos.append((url, data)) or Resposta(b"{}")):
            self.assertTrue(notificacoes.notificar("⛔ Envios pelo WhatsApp pausados", "conta restrita", em_segundo_plano=False))
        url, dados = pedidos[0]
        self.assertTrue(url.endswith("/bot123:abc/sendMessage"))
        self.assertIn(b"chat_id=999", dados)

    def test_pausa_do_whatsapp_avisa_no_celular(self):
        with mock.patch.object(notificacoes, "notificar") as notificar:
            seguranca.pausar("Sua conta está restrita", seguranca.TIPO_AVISO)
        self.assertEqual(notificar.call_args.args[0], "⛔ Envios pelo WhatsApp pausados")


class TestMemoriaDaIA(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_mesma_pergunta_nao_gasta_a_cota_de_novo(self):
        chamadas = []
        with mock.patch.object(ia, "_executar", side_effect=lambda pedido, tarefa=None, sem_reserva=False: chamadas.append(1) or {"vagas": [{"cargo": "X"}]}):
            primeira = ia.gerar_json([{"text": "vaga X"}], {"type": "OBJECT"}, temperature=0, guardar=True)
            segunda = ia.gerar_json([{"text": "vaga X"}], {"type": "OBJECT"}, temperature=0, guardar=True)
            outra = ia.gerar_json([{"text": "vaga Y"}], {"type": "OBJECT"}, temperature=0, guardar=True)
            sem_memoria = ia.gerar_json([{"text": "vaga X"}], {"type": "OBJECT"}, temperature=0)
        self.assertEqual(primeira, segunda)
        self.assertEqual(len(chamadas), 3)  # A repetida veio da memória; sem guardar=True sempre pergunta
        self.assertEqual(outra, sem_memoria)


if __name__ == "__main__":
    unittest.main()
