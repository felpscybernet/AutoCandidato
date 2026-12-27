"""Lote 5.0.50: motor em processo próprio (opção desligada). Tudo local: o motor de verdade abre numa pasta temporária, sem internet e sem o
cofre de senhas do Windows."""
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.automacoes as automacoes
import modules.candidaturas as cand_db
import modules.inbox_monitor as inbox
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.motor as motor
import modules.motor_separado as motor_separado
import modules.profile_manager as profile_mgr
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

CODIGO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def decodificar_tudo(saida):
    return [motor_separado._decodificar(linha) for linha in saida.getvalue().splitlines()]


class TestCano(unittest.TestCase):
    def test_ida_e_volta_guarda_datas_e_listas(self):
        mensagem = {"id": 3, "valor": {"data": datetime(2026, 12, 27, 9, 30), "novidades": [{"status": "Entrevista", "entrevista": {"data_hora": datetime(2026, 12, 28, 14)}}]}}
        linha = motor_separado._codificar(mensagem)
        self.assertEqual(linha.count(b"\n"), 1)  # Uma linha só: o cano lê linha por linha
        self.assertEqual(motor_separado._decodificar(linha), mensagem)

    def _servir(self, pedidos, blocos, **extras):
        entrada = io.BytesIO(b"".join(pedidos))
        saida = io.BytesIO()
        motor_separado.servir(entrada, motor_separado._Canal(saida), blocos, **extras)
        return decodificar_tudo(saida)

    def test_responde_cada_pedido_na_ordem_e_para_no_sair(self):
        blocos = {"soma": lambda a, b: a + b, "quebra": lambda: 1 / 0}
        mensagens = self._servir([motor_separado._codificar({"id": 1, "bloco": "soma", "args": {"a": 2, "b": 3}}), b"isto nao e um pedido\n",
                                  motor_separado._codificar({"id": 2, "bloco": "quebra"}), motor_separado._codificar({"id": 3, "bloco": "nao_existe"}),
                                  motor_separado._codificar({"op": "sair"}), motor_separado._codificar({"id": 4, "bloco": "soma", "args": {"a": 1, "b": 1}})], blocos)
        self.assertTrue(mensagens[0]["pronto"])
        self.assertEqual(mensagens[1], {"id": 1, "ok": True, "valor": 5})
        self.assertEqual((mensagens[2]["id"], mensagens[2]["ok"]), (2, False))
        self.assertIn("ZeroDivisionError", mensagens[2]["erro"])
        self.assertEqual((mensagens[3]["id"], mensagens[3]["ok"]), (3, False))
        self.assertEqual(len(mensagens), 4)  # O pedido depois do 'sair' não é atendido

    def test_antes_de_cada_bloco_o_motor_recarrega(self):
        recarregou = []
        self._servir([motor_separado._codificar({"id": 1, "bloco": "x"}), motor_separado._codificar({"id": 2, "bloco": "x"})], {"x": lambda: None},
                     antes=lambda: recarregou.append(1))
        self.assertEqual(len(recarregou), 2)

    def test_resposta_que_nao_cabe_no_cano_vira_erro(self):
        mensagens = self._servir([motor_separado._codificar({"id": 1, "bloco": "x"})], {"x": lambda: {"trava": threading.Lock()}})
        self.assertFalse(mensagens[1]["ok"])
        self.assertIn("não cabe no cano", mensagens[1]["erro"])

    def test_janela_que_fecha_a_entrada_acaba_com_o_motor(self):
        acabou = threading.Event()
        self._servir([], {}, ao_acabar=acabou.set)
        self.assertTrue(acabou.wait(5))

    def test_linha_do_banco_vira_dicionario_mesmo_dentro_de_listas(self):
        con = sqlite3.connect(":memory:")
        con.row_factory = sqlite3.Row
        linha = con.execute("SELECT 1 AS a, 'x' AS b").fetchone()
        convertido = motor_separado._simples({"itens": [linha], "par": (linha, 2)})
        self.assertEqual(convertido, {"itens": [{"a": 1, "b": "x"}], "par": ({"a": 1, "b": "x"}, 2)})
        motor_separado._codificar(convertido)  # E agora cabe no cano

    def test_resposta_de_recrutador_de_verdade_cabe_no_cano(self):
        from test_inbox import ImapFalso, _email  # O mesmo servidor IMAP de mentira dos testes da caixa de entrada
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        agora = datetime.now()
        cand_db.registrar_candidatura("rh@acme.com.br", assunto="Vaga Dev", remetente="eu@gmail.com", message_id="<orig@gmail.com>",
                                      data=(agora - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"))
        servidor = ImapFalso({"10": _email("ana@acme.com.br", "Re: Vaga Dev", "Olá! Gostaríamos de agendar uma entrevista para o dia 28/12 às 14h.",
                                           agora - timedelta(days=1), "<r1@acme.com.br>", in_reply_to="<orig@gmail.com>")})
        novidades = inbox.verificar_respostas(fabrica=servidor)
        self.assertEqual([n["tipo"] for n in novidades], ["resposta"])
        recebidas = motor_separado._decodificar(motor_separado._codificar(motor_separado._simples(novidades)))
        self.assertEqual(recebidas, novidades)  # O robô de respostas, na janela, recebe exatamente o que o motor leu

    def test_o_que_o_motor_imprime_vai_para_a_janela_linha_por_linha(self):
        saida = io.BytesIO()
        log = motor_separado._SaidaDeLog(motor_separado._Canal(saida))
        print("primeira", file=log)
        log.write("meia ")
        self.assertEqual(len(decodificar_tudo(saida)), 1)  # Linha sem fim ainda não sai
        log.write("linha\n\n")
        self.assertEqual([m["log"] for m in decodificar_tudo(saida)], ["primeira", "meia linha"])


class TestSemWhatsAppNoMotor(unittest.TestCase):
    def test_envio_que_sairia_agora_fica_agendado_para_a_janela(self):
        adiar = mock.Mock()
        motor_separado._deixar_para_a_janela(wpp.EnvioWhatsApp("61900004333", "oi", None, "Vaga", None, ao_adiar=adiar))
        motivo, quando = adiar.call_args.args
        self.assertIn("janela", motivo)
        self.assertLess(abs((datetime.now() - quando).total_seconds()), 5)

    def test_vaga_deixada_pelo_motor_sai_pela_janela_no_minuto_seguinte(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, limite_envios_whatsapp_hora=5, limite_envios_whatsapp_dia=10)
        vaga_id = cand_db.registrar_vaga_recebida(origem="Gupy", cargo="Suporte TI", whatsapp="5561900001111", decisao=vagas.ENVIANDO_WHATSAPP, texto="Suporte TI")
        with mock.patch.object(vagas.wpp, "enfileirar_envio", motor_separado._deixar_para_a_janela), mock.patch.object(vagas, "_conferir_envio", return_value=""):
            vagas.enviar_pelo_whatsapp(cand_db.obter_vaga_recebida(vaga_id), vaga_id=vaga_id)  # O que o motor faz com uma vaga que tem WhatsApp
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.AGENDADA)
        self.assertIn("janela do app", vaga["motivo"])
        self.assertEqual((ambiente.envios_whatsapp(), ambiente.sessoes_whatsapp), ([], []))  # Nada entrou na fila nem abriu o WhatsApp no motor
        with mock.patch.object(vagas, "_conferir_envio", return_value=""):
            self.assertEqual(vagas.liberar_agendadas(datetime.now() + timedelta(minutes=1)), 1)  # A janela libera no minuto seguinte
        self.assertEqual(len(ambiente.envios_whatsapp()), 1)

    def test_envio_sem_como_adiar_nao_abre_o_whatsapp(self):
        with self.assertRaises(RuntimeError):
            motor_separado._deixar_para_a_janela(wpp.EnvioWhatsApp("61900004333", "oi", None, "Vaga", None))

    def test_o_motor_nunca_grava_os_arquivos_do_usuario(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        arquivos = (config_mgr.CONFIG_FILE, profile_mgr.PROFILES_FILE, email_mgr.EMAIL_TEMPLATES_FILE, email_mgr.BLOCKED_EMAILS_FILE)
        conteudo = lambda: [open(a, "rb").read() if os.path.exists(a) else None for a in arquivos]
        antes = conteudo()
        with mock.patch.object(config_mgr, "salvar_json_para_arquivo", config_mgr.salvar_json_para_arquivo), \
                mock.patch.object(email_mgr, "salvar_json_para_arquivo", email_mgr.salvar_json_para_arquivo), \
                mock.patch.object(profile_mgr, "salvar_json_para_arquivo", profile_mgr.salvar_json_para_arquivo):  # Ao sair, tudo volta ao que era
            motor_separado._guardar_so_na_janela()
            config_mgr.salvar_configuracoes_internamente()
            profile_mgr.salvar_perfis_internamente()
            email_mgr.salvar_modelos_internamente()
            email_mgr.salvar_emails_bloqueados_para_arquivo()
        self.assertEqual(conteudo(), antes)

    def test_nenhuma_caixa_de_dialogo_abre_no_motor(self):
        from tkinter import messagebox
        nomes = ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askretrycancel", "askquestion", "askyesnocancel")
        with mock.patch.multiple(messagebox, **{nome: getattr(messagebox, nome) for nome in nomes}), mock.patch.object(motor_separado, "print_log") as log:
            motor_separado._sem_janelas_de_aviso()
            self.assertEqual(messagebox.showerror("Erro", "algo"), "ok")
            self.assertIs(messagebox.askyesno("Tem certeza?", "apagar"), False)
            self.assertEqual(messagebox.askquestion("?", "?"), "no")
        self.assertIn("algo", log.call_args_list[0].args[0])


class TestBlocosDoCiclo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.addCleanup(automacoes._horarios.update, ultima=None, proxima=None)
        self.addCleanup(motor_separado._estado.update, filho=None, falhas=0, desistiu=False, pedidos=0, ultimo=None)

    def test_a_opcao_vem_desligada_e_esta_nas_configuracoes(self):
        self.assertIs(config_mgr.DEFAULT_CONFIG["motor_em_processo_proprio"], False)
        self.assertTrue(any(chave == "motor_em_processo_proprio" for _, itens in config_mgr.SECOES_CONFIG for chave, *_ in itens))
        self.assertFalse(motor_separado.ligado())
        self.assertEqual(motor_separado.resumo(), "desligado")

    def test_desligado_o_bloco_roda_aqui_e_o_motor_nem_e_chamado(self):
        with mock.patch.object(motor_separado, "pedir") as pedir, mock.patch.dict(automacoes.BLOCOS, {"caixa": mock.Mock(return_value={"novidades": [1]})}):
            self.assertEqual(automacoes._bloco("caixa", False, False), {"novidades": [1]})
        pedir.assert_not_called()

    def test_ligado_o_bloco_vai_para_o_motor(self):
        config_mgr._current_config["motor_em_processo_proprio"] = True
        with mock.patch.object(motor_separado, "pedir", return_value={"novidades": [2]}) as pedir, mock.patch.dict(automacoes.BLOCOS, {"caixa": mock.Mock()}):
            self.assertEqual(automacoes._bloco("caixa", True, False), {"novidades": [2]})
            automacoes.BLOCOS["caixa"].assert_not_called()
        pedir.assert_called_once_with("caixa", manual=True, economico=False)

    def test_motor_que_nao_abriu_deixa_o_bloco_rodar_na_janela(self):
        config_mgr._current_config["motor_em_processo_proprio"] = True
        with mock.patch.object(motor_separado, "pedir", side_effect=motor_separado.MotorIndisponivel("não abriu", comecou=False)), \
                mock.patch.dict(automacoes.BLOCOS, {"sites": mock.Mock(return_value={"vagas_sites": [3]})}), mock.patch.object(automacoes, "print_log"):
            self.assertEqual(automacoes._bloco("sites", False, False), {"vagas_sites": [3]})

    def test_motor_que_caiu_no_meio_nao_repete_o_trabalho(self):
        config_mgr._current_config["motor_em_processo_proprio"] = True
        with mock.patch.object(motor_separado, "pedir", side_effect=motor_separado.MotorIndisponivel("caiu", comecou=True)), \
                mock.patch.dict(automacoes.BLOCOS, {"sites": mock.Mock()}), mock.patch.object(automacoes, "print_log") as log:
            self.assertEqual(automacoes._bloco("sites", False, False), {})
            automacoes.BLOCOS["sites"].assert_not_called()
        self.assertIn("caiu", log.call_args_list[0].args[0])

    def test_ciclo_inteiro_com_o_motor_entrega_as_novidades_ao_robo_e_ao_aviso(self):
        config_mgr._current_config["motor_em_processo_proprio"] = True
        novidade = {"tipo": "resposta", "status": "Entrevista", "candidatura": {"id": 1}, "entrevista": {"data_hora": datetime(2026, 12, 28, 14)}}
        pedidos, recebidos = [], []
        caixa_aqui, sites_aqui = mock.Mock(), mock.Mock()

        def pedir(bloco, **argumentos):
            pedidos.append((bloco, argumentos))
            return {"novidades": [novidade]} if bloco == "caixa" else {"vagas_sites": [{"vaga": "Suporte"}], "vagas_linkedin": [], "post_id": 9}
        with mock.patch.object(motor_separado, "pedir", side_effect=pedir), mock.patch.object(automacoes.energia, "modo_economico", return_value=False), \
                mock.patch.object(automacoes.robo, "responder_novidades") as responder, mock.patch.object(automacoes.robo, "retomar_interrompidas"), \
                mock.patch.object(automacoes.robo, "retomar_agendadas"), mock.patch.object(automacoes.robo, "aposentar_superadas"), \
                mock.patch.object(automacoes.post_automatico, "publicar_o_do_dia", return_value=4) as publicar, mock.patch.object(automacoes.post_automatico, "publicar_no_x_o_do_dia"), \
                mock.patch.object(automacoes.linkedin_automacao, "iniciar_se_ligado"), mock.patch.object(automacoes.followup, "pendentes", return_value=[]), \
                mock.patch.object(automacoes.followup, "pendentes_whatsapp", return_value=[]), mock.patch.object(automacoes.conversa_de_volta, "talvez_resumo"), \
                mock.patch.dict(automacoes.BLOCOS, {"caixa": caixa_aqui, "sites": sites_aqui}), \
                mock.patch.object(automacoes, "_ao_terminar", [recebidos.append]), mock.patch.object(automacoes, "na_ui", side_effect=lambda f, *a: f(*a)):
            automacoes._executar(False)
        self.assertEqual([p[0] for p in pedidos], ["caixa", "sites"])  # Nessa ordem: as respostas dos recrutadores vêm antes dos sites
        responder.assert_called_once_with([novidade])
        publicar.assert_called_once_with()
        self.assertEqual((recebidos[0]["post_id"], recebidos[0]["post_publicado"], recebidos[0]["vagas_sites"]), (9, 4, [{"vaga": "Suporte"}]))
        caixa_aqui.assert_not_called()  # Com o motor ligado, nada disso roda na janela
        sites_aqui.assert_not_called()

    def test_bloco_sites_na_bateria_fraca_nao_le_sites_nem_prepara_post(self):
        with mock.patch.object(automacoes.linkedin, "verificar_alertas", return_value=[]), mock.patch.object(automacoes.vagas, "reler_fotos_guardadas"), \
                mock.patch.object(automacoes.fontes, "verificar_fontes", return_value=["a"]) as fontes, mock.patch.object(automacoes.newsletters, "verificar_newsletters", return_value=[]), \
                mock.patch.object(automacoes.agencias, "verificar", return_value=[]), mock.patch.object(automacoes.manutencao, "verificacao_semanal"), \
                mock.patch.object(automacoes.post_linkedin, "preparar_do_dia", return_value=5) as post:
            economico = automacoes.bloco_sites(manual=False, economico=True)
            self.assertEqual((economico, fontes.call_count, post.call_count), ({"vagas_linkedin": []}, 0, 0))
            manual = automacoes.bloco_sites(manual=True, economico=True)  # Você mandou verificar: vale mesmo na bateria
            self.assertEqual((manual["vagas_sites"], manual["post_id"]), (["a"], 5))

    def test_bloco_caixa_devolve_as_novidades_mesmo_se_o_conserto_falhar(self):
        with mock.patch.object(automacoes.inbox, "consertar_textos_crus", side_effect=RuntimeError("x")), \
                mock.patch.object(automacoes.inbox, "verificar_respostas", return_value=["n"]), mock.patch.object(automacoes, "print_log"):
            self.assertEqual(automacoes.bloco_caixa(False, False), {"novidades": ["n"]})

    def test_menu_do_icone_diz_motor_separado_so_com_a_opcao(self):
        automacoes._horarios.update(ultima=datetime(2026, 12, 27, 8, 12), proxima=datetime(2026, 12, 27, 8, 42))
        with mock.patch.object(wpp, "monitoramento_ativo", return_value=False):
            self.assertIn("Gmail e sites: última às 08:12, próxima às 08:42", motor.linhas())
            config_mgr._current_config["motor_em_processo_proprio"] = True
            self.assertIn("Gmail e sites (motor separado): última às 08:12, próxima às 08:42", motor.linhas())

    def test_duas_quedas_seguidas_devolvem_a_verificacao_para_a_janela(self):
        config_mgr._current_config["motor_em_processo_proprio"] = True
        self.assertTrue(motor_separado.ligado())
        self.assertEqual(motor_separado.resumo(), "ligado (abre no próximo ciclo)")
        with mock.patch.object(motor_separado, "print_log") as log:
            motor_separado._falhou()
            self.assertTrue(motor_separado.ligado())
            motor_separado._falhou()
        self.assertFalse(motor_separado.ligado())
        self.assertIn("2 vezes seguidas", motor_separado.resumo())
        self.assertIn("como sempre foi", log.call_args.args[0])

    def test_o_que_o_motor_escreve_entra_no_log_sem_a_hora_dele(self):
        with mock.patch.object(motor_separado, "print_log") as log:
            motor_separado._repassar_log("[27/12 10:00:01] Caixa de entrada: 3 e-mail(s)")
            motor_separado._repassar_log("linha sem hora")
        self.assertEqual([c.args[0] for c in log.call_args_list], ["[motor] Caixa de entrada: 3 e-mail(s)", "[motor] linha sem hora"])

    def test_o_aviso_do_motor_aparece_no_icone_da_janela(self):
        import modules.bandeja as bandeja
        with mock.patch.object(bandeja, "avisar") as avisar:
            motor_separado._repassar_aviso("📅 Entrevista", "amanhã às 14h")
        avisar.assert_called_once_with("📅 Entrevista", "amanhã às 14h")

    def test_encerrar_sem_motor_aberto_nao_faz_nada(self):
        motor_separado.encerrar()
        motor_separado.encerrar()

    def test_o_comando_do_motor_usa_o_console_escondido_e_a_pasta_de_dados(self):
        with tempfile.TemporaryDirectory() as pasta:
            for nome in ("python.exe", "pythonw.exe"):
                open(os.path.join(pasta, nome), "wb").close()
            with mock.patch.object(sys, "executable", os.path.join(pasta, "pythonw.exe")):
                comando = motor_separado.comando_do_motor(r"D:\dados")
        self.assertEqual(comando[0], os.path.join(pasta, "python.exe"))  # O pythonw não tem entrada e saída padrão
        self.assertEqual((os.path.basename(comando[1]), comando[2:]), ("main_app.py", ["--motor", r"D:\dados"]))
        with mock.patch.object(sys, "executable", r"C:\Programas\AutoCandidato\AutoCandidato.exe"), mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(motor_separado.comando_do_motor(r"D:\dados"), [r"C:\Programas\AutoCandidato\AutoCandidato.exe", "--motor", r"D:\dados"])


class FilhoFalso:
    """Um motor de mentira para o lado da janela: as respostas já estão na fila."""
    def __init__(self, *respostas):
        self.respostas = __import__("queue").Queue()
        for resposta in respostas:
            self.respostas.put(resposta)
        self.pedidos = []
        self.proc = mock.Mock(**{"poll.return_value": None})

    def mandar(self, mensagem):
        self.pedidos.append(mensagem)


class TestPedidoAoMotor(unittest.TestCase):
    def setUp(self):
        self.addCleanup(motor_separado._estado.update, filho=None, falhas=0, desistiu=False, pedidos=0, ultimo=None)
        self.matou = mock.patch.object(motor_separado, "_matar")
        self.matou.start()
        self.addCleanup(self.matou.stop)

    def pedir(self, filho, bloco="caixa", **argumentos):
        with mock.patch.object(motor_separado, "_abrir", return_value=filho):
            return motor_separado.pedir(bloco, **argumentos)

    def test_resposta_certa_devolve_o_valor_e_zera_as_falhas(self):
        motor_separado._estado["falhas"] = 1
        filho = FilhoFalso({"id": 99, "ok": True, "valor": "de outro pedido"}, {"id": 1, "ok": True, "valor": {"novidades": []}})
        self.assertEqual(self.pedir(filho, manual=True), {"novidades": []})  # A resposta de outro pedido é ignorada
        self.assertEqual(filho.pedidos, [{"id": 1, "bloco": "caixa", "args": {"manual": True}}])
        self.assertEqual(motor_separado._estado["falhas"], 0)

    def test_motor_que_fecha_no_meio_do_bloco(self):
        with self.assertRaises(motor_separado.MotorIndisponivel) as erro:
            self.pedir(FilhoFalso(None))
        self.assertTrue(erro.exception.comecou)  # Pode ter feito parte: a janela não repete
        self.assertEqual(motor_separado._estado["falhas"], 1)

    def test_bloco_que_da_erro_dentro_do_motor(self):
        with self.assertRaises(motor_separado.MotorIndisponivel) as erro:
            self.pedir(FilhoFalso({"id": 1, "ok": False, "erro": "KeyError: 'x'"}))
        self.assertIn("KeyError", str(erro.exception))
        self.assertTrue(erro.exception.comecou)
        self.assertEqual(motor_separado._estado["falhas"], 0)  # O motor continua de pé: não conta como queda

    def test_motor_que_demora_demais_e_fechado(self):
        with mock.patch.dict(motor_separado.LIMITES_SEG, {"caixa": 0.01}), self.assertRaises(motor_separado.MotorIndisponivel) as erro:
            self.pedir(FilhoFalso())
        self.assertIn("foi fechado", str(erro.exception))
        self.assertTrue(erro.exception.comecou)
        motor_separado._matar.assert_called_once()

    def test_pedido_que_nao_chega_ao_motor_deixa_a_janela_fazer(self):
        filho = FilhoFalso()
        filho.mandar = mock.Mock(side_effect=BrokenPipeError())
        with self.assertRaises(motor_separado.MotorIndisponivel) as erro:
            self.pedir(filho)
        self.assertFalse(erro.exception.comecou)

    def test_motor_que_nao_fica_pronto_conta_como_queda_e_nao_repete_o_pedido(self):
        filho = FilhoFalso()
        filho.pronto, filho.abriu, filho.erro = mock.Mock(**{"wait.return_value": True}), False, "ModuleNotFoundError: x"
        with mock.patch.object(motor_separado.subprocess, "Popen"), mock.patch.object(motor_separado, "_Filho", return_value=filho), \
                self.assertRaises(motor_separado.MotorIndisponivel) as erro:
            motor_separado.pedir("caixa")
        self.assertFalse(erro.exception.comecou)
        self.assertIn("ModuleNotFoundError", str(erro.exception))
        self.assertEqual(motor_separado._estado["falhas"], 1)


@unittest.skipUnless(sys.platform == "win32", "o motor em processo próprio é do Windows")
class TestMotorDeVerdade(unittest.TestCase):
    """Abre o main_app.py --motor de verdade, numa pasta temporária (sem cofre, sem chaves, sem internet para o que o bloco 'caixa' faz)."""
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.pasta.cleanup)
        cls.config = os.path.join(cls.pasta.name, "config.json")
        with open(cls.config, "w", encoding="utf-8") as f:
            json.dump({**config_mgr.DEFAULT_CONFIG, "fontes_ativo": False, "newsletters_ativo": False, "agencias_trabalhador_ativo": False,
                       "classificar_respostas_com_ia": False}, f)
        with open(cls.config, "rb") as f:
            cls.config_antes = f.read()
        ambiente = mock.patch.dict(os.environ, {"APPDATA": cls.pasta.name, "LOCALAPPDATA": cls.pasta.name, "GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": "",
                                                "EMAIL_APP_PASSWORD": "", "TELEGRAM_BOT_TOKEN": ""})
        ambiente.start()
        cls.addClassCleanup(ambiente.stop)
        comando = [sys.executable, os.path.join(CODIGO, "main_app.py"), "--motor", cls.pasta.name, "--sem-cofre"]
        cls.comando = mock.patch.object(motor_separado, "comando_do_motor", return_value=comando)
        cls.comando.start()
        cls.addClassCleanup(cls.comando.stop)
        cls.addClassCleanup(motor_separado._estado.update, filho=None, falhas=0, desistiu=False, pedidos=0, ultimo=None)
        cls.addClassCleanup(motor_separado.encerrar)

    def test_motor_de_verdade(self):
        linhas = []
        original = motor_separado._repassar_log
        with mock.patch.object(motor_separado, "_repassar_log", side_effect=lambda linha: (linhas.append(linha), original(linha))):
            ping = motor_separado.pedir("ping")
        primeiro = motor_separado._estado["filho"].proc
        self.assertNotEqual(ping["pid"], os.getpid())  # Outro processo
        self.assertTrue(os.path.samefile(ping["pasta"], self.pasta.name))
        self.assertFalse(ping["cofre"])
        self.assertTrue(any("Perfis carregados" in linha for linha in linhas), linhas)  # O que o motor imprime chega na janela
        self.assertEqual(motor_separado.pedir("caixa", manual=False, economico=False), {"novidades": []})
        with open(self.config, "rb") as f:
            self.assertEqual(f.read(), self.config_antes)  # O motor lê as configurações, mas quem grava é a janela

        motor_separado._matar(primeiro)  # Cai: o pedido seguinte abre outro
        self.assertIsNotNone(primeiro.poll())
        segundo = motor_separado.pedir("ping")
        self.assertNotEqual(segundo["pid"], ping["pid"])

        proc = motor_separado._estado["filho"].proc
        motor_separado.encerrar()  # Sair pelo ícone fecha o motor junto
        self.assertIsNotNone(proc.poll())
        self.assertIsNone(motor_separado._estado["filho"])


if __name__ == "__main__":
    unittest.main()
