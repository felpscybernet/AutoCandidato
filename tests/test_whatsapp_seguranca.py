"""Proteção da conta do WhatsApp: avisos de conta em risco, pausa automática, horário de envio, limites e a agenda."""
import os
import queue
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

VENDEDOR = """BSB 29.10.26
Vendedor Externo
Empresa: Vero Internet
Interessados devem enviar o currículo pelo WhatsApp no número
(61) 90000-4333"""


def _hoje_as(hora, minuto=0):
    return datetime.now().replace(hour=hora, minute=minuto, second=0, microsecond=0)


class TestAvisosDeContaEmRisco(unittest.TestCase):
    def test_reconhece_os_avisos(self):
        for aviso in ("Sua conta está temporariamente restrita. Por enquanto, você não pode iniciar novas conversas.",
                      "Este número de telefone está banido do WhatsApp. Entre em contato com o suporte.",
                      "Você não pode enviar mensagens para este número no momento.",
                      "Your account has been banned from using WhatsApp.",
                      "Detectamos atividade incomum na sua conta",
                      "Você está enviando mensagens demais. Tente de novo mais tarde.",
                      "Sua conta foi suspensa por spam."):
            with self.subTest(aviso=aviso):
                self.assertEqual(seguranca.detectar_risco(["Ativar notificações", aviso]), aviso)

    def test_nao_confunde_com_avisos_comuns(self):
        for texto in ("Você não pode enviar mensagens para este grupo porque não é mais participante.",
                      "Só administradores podem enviar mensagens", "Mensagens temporárias estão ativadas",
                      "Você bloqueou este contato. Toque para desbloquear.", "Computador sem conexão",
                      "Tudo  Não lidas  Favoritas  Grupos", "Denunciar spam", "Bloquear e denunciar spam",
                      "Você tem muitas mensagens não lidas", ""):
            with self.subTest(texto=texto):
                self.assertIsNone(seguranca.detectar_risco([texto]))


class TestHorarioDeEnvio(unittest.TestCase):
    def test_dentro_e_fora_do_horario(self):
        cfg = {"whatsapp_hora_inicio": 7, "whatsapp_hora_fim": 21}
        self.assertFalse(seguranca.dentro_do_horario(_hoje_as(3, 49), cfg))  # Como os envios da madrugada de 30/10
        self.assertTrue(seguranca.dentro_do_horario(_hoje_as(7), cfg))
        self.assertFalse(seguranca.dentro_do_horario(_hoje_as(21), cfg))
        self.assertEqual(seguranca.proximo_horario(_hoje_as(3, 49), cfg), _hoje_as(7))
        self.assertEqual(seguranca.proximo_horario(_hoje_as(22, 30), cfg), _hoje_as(7) + timedelta(days=1))
        self.assertEqual(seguranca.proximo_horario(_hoje_as(10), cfg), _hoje_as(10))

    def test_zero_e_24_liberam_qualquer_hora(self):
        cfg = {"whatsapp_hora_inicio": 0, "whatsapp_hora_fim": 24}
        self.assertTrue(seguranca.dentro_do_horario(_hoje_as(3), cfg))
        self.assertEqual(seguranca.descrever_horario(cfg), "a qualquer hora")
        self.assertEqual(seguranca.descrever_horario({"whatsapp_hora_inicio": 8, "whatsapp_hora_fim": 18}), "das 8h às 18h")


class TestPausaELimites(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(limite_envios_whatsapp_hora=2, limite_envios_whatsapp_dia=3)

    def tearDown(self):
        self.ambiente.encerrar()

    def _enviado_ha(self, minutos, numero="61900004333"):
        data = (datetime.now() - timedelta(minutes=minutos)).strftime("%Y-%m-%d %H:%M:%S")
        cand_db.registrar_candidatura(cand_db.PREFIXO_WHATSAPP + numero, data=data, followup_desativado=True)

    def test_limite_por_hora_libera_quando_o_mais_antigo_completa_uma_hora(self):
        self.assertIsNone(seguranca.quando_pode_enviar())
        self._enviado_ha(50)
        self._enviado_ha(10)
        motivo, quando = seguranca.quando_pode_enviar()
        self.assertIn("limite de 2 envios pelo WhatsApp por hora", motivo)
        self.assertAlmostEqual((quando - datetime.now()).total_seconds() / 60, 11, delta=1.5)
        self.assertEqual(seguranca.envios_que_cabem(), 0)

    def test_limite_por_dia_agenda_para_amanha(self):
        config_mgr._current_config["limite_envios_whatsapp_hora"] = 0  # Só o limite por dia
        for minutos in (3, 2, 1):
            self._enviado_ha(minutos)
        motivo, quando = seguranca.quando_pode_enviar()
        self.assertIn("por dia", motivo)
        self.assertEqual(quando, _hoje_as(0) + timedelta(days=1))  # Nos testes o horário vai das 0h às 24h

    def test_fila_conta_ao_decidir_mas_nao_na_hora_de_enviar(self):
        for _ in range(2):
            cand_db.registrar_vaga_recebida(cargo="Vaga", whatsapp="61900000001", decisao=vagas.ENVIANDO_WHATSAPP)
        self.assertIsNotNone(seguranca.quando_pode_enviar())  # Não cabe mais nenhuma na fila
        self.assertIsNone(seguranca.quando_pode_enviar(contar_fila=False))  # Mas as da fila podem sair

    def test_falhas_seguidas_pausam_e_numero_sem_whatsapp_nao_conta(self):
        self.assertIsNone(seguranca.registrar_resultado(False, conta=False, detalhe="número sem WhatsApp"))
        self.assertIsNone(seguranca.registrar_resultado(False, detalhe="a mensagem não apareceu"))
        self.assertIsNone(seguranca.registrar_resultado(True))  # Um envio certo zera a contagem
        self.assertIsNone(seguranca.registrar_resultado(False, detalhe="falha 1"))
        ate = seguranca.registrar_resultado(False, detalhe="falha 2")
        self.assertAlmostEqual((ate - datetime.now()).total_seconds() / 3600, seguranca.PAUSA_POR_FALHAS_HORAS, delta=0.1)
        pausa = seguranca.pausa_ativa()
        self.assertEqual(pausa["tipo"], seguranca.TIPO_FALHAS)
        self.assertIn("falha 2", pausa["motivo"])
        self.assertIn("envios pausados", seguranca.quando_pode_enviar()[0])
        self.assertEqual(seguranca.resumo()[1], "pausado")

    def test_falhas_durante_uma_pausa_nao_criam_outro_alerta(self):
        seguranca.pausar("Sua conta está restrita", seguranca.TIPO_AVISO)
        self.assertIsNone(seguranca.registrar_resultado(False, detalhe="envio seu 1"))
        self.assertIsNone(seguranca.registrar_resultado(False, detalhe="envio seu 2"))
        self.assertEqual(len(cand_db.listar_alertas_whatsapp()), 1)

    def test_retomar_encerra_a_pausa(self):
        seguranca.pausar("Sua conta está restrita", seguranca.TIPO_AVISO)
        self.assertEqual(seguranca.pausa_ativa()["tipo"], seguranca.TIPO_AVISO)
        self.assertEqual(round((seguranca.pausa_ativa()["pausa_ate"] - datetime.now()).total_seconds() / 3600), 24)
        seguranca.retomar()
        self.assertIsNone(seguranca.pausa_ativa())
        alerta, = cand_db.listar_alertas_whatsapp()
        self.assertTrue(alerta["retomado_em"])
        self.assertEqual(seguranca.resumo()[1], "ok")


class TestAgendaDoWhatsApp(unittest.TestCase):
    """Vagas que pedem o currículo pelo WhatsApp fora do horário, durante uma pausa ou além do limite ficam agendadas
    e saem sozinhas depois, sem se perder."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0,
                                          whatsapp_enviar_pelo_whatsapp=True, whatsapp_hora_inicio=7, whatsapp_hora_fim=21,
                                          limite_envios_whatsapp_hora=5, limite_envios_whatsapp_dia=10)

    def tearDown(self):
        self.ambiente.encerrar()

    def test_vaga_da_madrugada_sai_sozinha_as_7h(self):
        madrugada, manha = _hoje_as(3, 49), _hoje_as(7, 1)
        with mock.patch.object(seguranca, "datetime", wraps=datetime) as relogio:
            relogio.now.return_value = madrugada
            resultado, = vagas.processar_mensagem(VENDEDOR, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGENDADA)
        self.assertIn("fora do horário de envio (das 7h às 21h)", resultado["motivo"])
        self.assertEqual(self.ambiente.envios_whatsapp(), [])  # Nada de mensagem para o recrutador às 3h49
        self.assertEqual(vagas.liberar_agendadas(_hoje_as(6, 59)), 0)
        self.assertEqual(vagas.liberar_agendadas(manha), 1)
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual(envio.numero, "61900004333")
        self.assertFalse(envio.manual)
        self.assertEqual(cand_db.obter_vaga_recebida(resultado["id"])["decisao"], vagas.ENVIANDO_WHATSAPP)

    def test_durante_a_pausa_fica_agendada_e_nao_libera(self):
        config_mgr._current_config.update(whatsapp_hora_inicio=0, whatsapp_hora_fim=24)
        seguranca.pausar("Sua conta está restrita", seguranca.TIPO_AVISO)
        resultado, = vagas.processar_mensagem(VENDEDOR, origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGENDADA)
        self.assertIn("envios pausados", resultado["motivo"])
        self.assertEqual(vagas.liberar_agendadas(), 0)
        self.assertEqual(vagas.retomar_envios(), 1)  # Retomar solta na hora o que esperava o fim da pausa
        self.assertIsNone(seguranca.pausa_ativa())
        self.assertEqual(vagas.liberar_agendadas(), 1)

    def test_retomar_nao_adianta_a_vaga_que_espera_outra_coisa(self):
        config_mgr._current_config.update(whatsapp_hora_inicio=0, whatsapp_hora_fim=24)
        seguranca.pausar("Sua conta está restrita", seguranca.TIPO_AVISO)
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Vaga", whatsapp="61900000031", decisao=vagas.VIA_WHATSAPP)
        vagas.agendar_vaga(vaga_id, datetime.now() + timedelta(days=3), "limite de envios por dia")
        self.assertEqual(vagas.retomar_envios(), 0)
        self.assertEqual(vagas.liberar_agendadas(), 0)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.AGENDADA)

    def test_libera_no_maximo_o_limite_por_hora_e_sem_repetir_numero(self):
        config_mgr._current_config.update(whatsapp_hora_inicio=0, whatsapp_hora_fim=24, limite_envios_whatsapp_hora=2)
        for numero in ("61900000011", "61900000012", "61900000012", "61900000013"):
            vaga_id = cand_db.registrar_vaga_recebida(cargo="Vaga", whatsapp=numero, decisao=vagas.VIA_WHATSAPP)
            vagas.agendar_vaga(vaga_id)
        self.assertEqual(vagas.liberar_agendadas(), 2)
        self.assertEqual([e.numero for e in self.ambiente.envios_whatsapp()], ["61900000011", "61900000012"])
        decisoes = [v["decisao"] for v in sorted(cand_db.listar_vagas_recebidas(), key=lambda v: v["id"])]
        self.assertEqual(decisoes, [vagas.ENVIANDO_WHATSAPP, vagas.ENVIANDO_WHATSAPP, vagas.AGENDADA, vagas.AGENDADA])
        self.assertEqual(vagas.liberar_agendadas(), 0)  # As duas da fila ainda contam para o limite

    def test_envio_interrompido_volta_para_a_agenda_e_cancelar(self):
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Vaga", whatsapp="61900000021", decisao=vagas.ENVIANDO_WHATSAPP)
        self.assertEqual(vagas.recuperar_envios_interrompidos(), 1)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.AGENDADA)
        vagas.cancelar_envio(vaga_id)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.CANCELADA)
        self.assertNotIn(vaga_id, [v["id"] for v in vagas.vagas_pendentes()])


class TestEnvioAutomatico(unittest.TestCase):
    """Com o botão ligado, a vaga sai sozinha e uma falha passageira tenta de novo; desligado, nada sai sem o seu clique."""
    FALHA = "WhatsApp: o currículo (cv.pdf) não apareceu na conversa depois de enviar."

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, whatsapp_hora_inicio=0, whatsapp_hora_fim=24,
                                          limite_envios_whatsapp_hora=5, limite_envios_whatsapp_dia=10)

    def tearDown(self):
        self.ambiente.encerrar()

    def _vaga_com_erro(self, motivo=FALHA, numero="61900000041", **campos):
        return cand_db.registrar_vaga_recebida(cargo="Vendedor", whatsapp=numero, decisao=vagas.ERRO, motivo=motivo, **campos)

    def _falhar(self, vaga_id):
        """Um envio da fila termina com falha, como no monitor."""
        vagas.enviar_pelo_whatsapp(cand_db.obter_vaga_recebida(vaga_id), vaga_id, origem="Rainha")
        self.ambiente.envios_whatsapp()[-1].ao_concluir(False, "o currículo (cv.pdf) não apareceu na conversa depois de enviar.")

    def test_falha_passageira_volta_para_a_agenda_e_sai_sozinha(self):
        vaga_id = self._vaga_com_erro()
        agora = datetime.now()
        self.assertEqual(vagas.reagendar_falhas(agora), 1)
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.AGENDADA)
        self.assertIn("tentativa 1 de 3", vaga["motivo"])
        self.assertEqual(vagas.reagendar_falhas(agora), 0)  # Já está na agenda
        self.assertEqual(vagas.liberar_agendadas(agora), 0)  # Espera o intervalo entre as tentativas
        self.assertEqual(vagas.liberar_agendadas(agora + timedelta(minutes=vagas.ESPERA_ENTRE_TENTATIVAS_MIN, seconds=1)), 1)
        self.assertEqual(len(self.ambiente.envios_whatsapp()), 1)

    def test_depois_de_tres_falhas_desiste_e_avisa_no_celular(self):
        vaga_id = self._vaga_com_erro()
        with mock.patch.object(vagas.notificacoes, "notificar") as avisar:
            for tentativa in range(vagas.MAX_TENTATIVAS_DE_ENVIO):
                avisar.assert_not_called()
                self.assertEqual(vagas.reagendar_falhas(), 1, tentativa)
                self._falhar(vaga_id)
        self.assertEqual(vagas.reagendar_falhas(), 0)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.ERRO)
        avisar.assert_called_once()
        self.assertIn("Vendedor", avisar.call_args.args[1])

    def test_nao_repete_o_que_nao_adianta(self):
        sem_whatsapp = self._vaga_com_erro("WhatsApp: o número (61) 90000-0042 não tem WhatsApp (ou é inválido).", "61900000042")
        sem_arquivo = self._vaga_com_erro("WhatsApp: o currículo 'cv.pdf' não foi encontrado. Confira o perfil.", "61900000043")
        por_email = cand_db.registrar_vaga_recebida(cargo="Vendedor", email="rh@empresa.com.br", whatsapp="61900000044", decisao=vagas.ERRO,
                                                    motivo="Usuário/senha recusados pelo Gmail. Use uma 'Senha de app'.")
        self.assertEqual(vagas.reagendar_falhas(), 0)
        for vaga_id in (sem_whatsapp, sem_arquivo, por_email):
            self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.ERRO)

    def test_vaga_antiga_que_falhou_nao_sai_de_repente(self):
        vaga_id = self._vaga_com_erro()
        depois = datetime.now() + timedelta(days=vagas.DIAS_PARA_TENTAR_DE_NOVO, minutes=1)
        self.assertEqual(vagas.reagendar_falhas(depois), 0)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.ERRO)

    def test_desligado_nao_repete_e_a_agenda_volta_a_esperar_voce(self):
        falhou = self._vaga_com_erro()
        agendada = cand_db.registrar_vaga_recebida(cargo="Atendente", whatsapp="61900000045", decisao=vagas.VIA_WHATSAPP)
        vagas.agendar_vaga(agendada)
        self.assertEqual(vagas.definir_envio_automatico(False), 1)
        self.assertFalse(vagas.envio_automatico_ligado())
        self.assertEqual(vagas.reagendar_falhas(), 0)
        self.assertEqual(vagas.liberar_agendadas(), 0)
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.assertEqual(cand_db.obter_vaga_recebida(falhou)["decisao"], vagas.ERRO)
        vaga = cand_db.obter_vaga_recebida(agendada)
        self.assertEqual((vaga["decisao"], vaga["enviar_depois_de"]), (vagas.AGUARDANDO, ""))
        self.assertEqual([v["id"] for v in vagas.vagas_pendentes() if v["id"] == agendada], [agendada])  # 'Enviar todas' ainda alcança

    def test_ligar_nao_manda_o_que_estava_esperando(self):
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_CONFIRMAR)
        vaga_id = cand_db.registrar_vaga_recebida(cargo="Atendente", whatsapp="61900000046", decisao=vagas.AGUARDANDO)
        self.assertEqual(vagas.definir_envio_automatico(True), 0)
        self.assertTrue(vagas.envio_automatico_ligado())
        self.assertEqual(vagas.liberar_agendadas(), 0)
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.AGUARDANDO)


class TestFilaDoMonitor(unittest.TestCase):
    """O monitor confere a proteção da conta antes de cada envio da fila."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def _monitor(self, fila):
        monitor = wpp.MonitorWhatsApp("", None, fila_envios=fila)
        monitor.driver = mock.MagicMock()
        return monitor

    def test_pausado_volta_para_a_agenda_sem_abrir_a_conversa(self):
        seguranca.pausar("Sua conta está restrita", seguranca.TIPO_AVISO)
        adiados, fila = [], queue.Queue()
        fila.put(wpp.EnvioWhatsApp("61900004333", "Olá", ao_adiar=lambda motivo, quando: adiados.append((motivo, quando))))
        monitor = self._monitor(fila)
        with mock.patch.object(monitor, "enviar_mensagem") as enviar:
            monitor.enviar_pendentes()
        enviar.assert_not_called()
        self.assertIn("envios pausados", adiados[0][0])

    def test_envio_seu_nao_espera_a_pausa(self):
        seguranca.pausar("Sua conta está restrita", seguranca.TIPO_AVISO)
        fila, resultados = queue.Queue(), []
        fila.put(wpp.EnvioWhatsApp("61900004333", "Olá", manual=True, ao_concluir=lambda ok, d: resultados.append(ok)))
        monitor = self._monitor(fila)
        with mock.patch.object(monitor, "enviar_mensagem", return_value=(True, "ok")):
            monitor.enviar_pendentes()
        self.assertEqual(resultados, [True])

    def test_dois_envios_falhando_pausam_e_o_resto_fica_agendado(self):
        avisos, adiados, fila = [], [], queue.Queue()
        wpp._refs["ao_pausar"] = lambda tipo, motivo, ate: avisos.append(tipo)
        for numero in ("61900000031", "61900000032", "61900000033"):
            fila.put(wpp.EnvioWhatsApp(numero, "Olá", ao_concluir=lambda ok, d: None,
                                       ao_adiar=lambda motivo, quando, n=numero: adiados.append(n)))
        monitor = self._monitor(fila)

        def falhar(numero, texto, anexo):
            monitor.ultima_falha = wpp.FALHA_ENVIO
            return False, "o currículo (cv.pdf) não apareceu na conversa depois de enviar."
        with mock.patch.object(monitor, "enviar_mensagem", side_effect=falhar), mock.patch.object(wpp, "PAUSA_ENTRE_ENVIOS_SEG", (0, 0)):
            monitor.enviar_pendentes()
        self.assertEqual(avisos, [seguranca.TIPO_FALHAS])
        self.assertEqual(adiados, ["61900000033"])  # O terceiro nem foi tentado
        self.assertIsNotNone(seguranca.pausa_ativa())

    def test_numero_sem_whatsapp_nao_pausa(self):
        fila = queue.Queue()
        for numero in ("61900000041", "61900000042", "61900000043"):
            fila.put(wpp.EnvioWhatsApp(numero, "Olá"))
        monitor = self._monitor(fila)

        def sem_whatsapp(numero, texto, anexo):
            monitor.ultima_falha = wpp.FALHA_NUMERO
            return False, "o número não tem WhatsApp (ou é inválido)."
        with mock.patch.object(monitor, "enviar_mensagem", side_effect=sem_whatsapp), mock.patch.object(wpp, "PAUSA_ENTRE_ENVIOS_SEG", (0, 0)):
            monitor.enviar_pendentes()
        self.assertIsNone(seguranca.pausa_ativa())


class TestSituacaoDaMensagem(unittest.TestCase):
    def test_reconhece_os_sinais_de_entrega_mesmo_com_nomes_novos(self):
        situacao = lambda **m: wpp.situacao_da_mensagem({"icones": [], "rotulos": [], **m})
        self.assertEqual(situacao(icones=["msg-time"]), "pendente")
        self.assertEqual(situacao(icones=["wds-ic-clock"]), "pendente")
        self.assertEqual(situacao(rotulos=["Pendente"]), "pendente")
        self.assertEqual(situacao(icones=["tail-out", "msg-check"]), "enviada")
        self.assertEqual(situacao(icones=["wds-ic-check-double"]), "enviada")
        self.assertEqual(situacao(rotulos=["Entregue"]), "enviada")
        self.assertEqual(situacao(icones=["checkbox", "tail-out"]), "sem_sinal")
        self.assertEqual(situacao(progresso=True, icones=["msg-check"]), "pendente")


class TestMigracaoParaAVersao3(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_banco_da_versao_2_ganha_a_agenda_e_os_alertas(self):
        caminho = os.path.join(self.ambiente.pasta.name, "v2.db")
        with closing(sqlite3.connect(caminho)) as con:
            con.executescript(cand_db.SCHEMA.split("-- Pausas dos envios")[0])
            existentes = {linha[0] for linha in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for tabela, colunas in cand_db.COLUNAS_NOVAS.items():
                if tabela not in existentes:
                    continue  # Tabela de uma versão mais nova: o app a cria antes de migrar
                for coluna, definicao in colunas.items():
                    if coluna not in ("enviar_depois_de", "tentativas_envio"):
                        con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {definicao}")
            con.execute("INSERT INTO vagas_recebidas (recebida_em, decisao) VALUES ('2026-10-29 10:00:00', 'Pelo WhatsApp')")
            con.execute("PRAGMA user_version = 2")
            con.commit()
        cand_db.inicializar(caminho)
        vaga, = cand_db.listar_vagas_recebidas()
        self.assertEqual((vaga["decisao"], vaga["enviar_depois_de"], vaga["tentativas_envio"]), ("Pelo WhatsApp", "", 0))
        self.assertEqual(cand_db.listar_alertas_whatsapp(), [])
        self.assertTrue(os.path.exists(caminho + f".antes-v{cand_db.VERSAO_ESQUEMA}.bak"))


if __name__ == "__main__":
    unittest.main()


class TestModoRecuperacao(unittest.TestCase):
    """Depois de um aviso de risco, os envios voltam devagar: metade do limite por 48 horas."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(limite_envios_whatsapp_hora=5, limite_envios_whatsapp_dia=10)
        self.cfg = config_mgr.get_config()

    def test_metade_do_limite_nas_48_horas_depois_do_aviso(self):
        inicio = datetime(2026, 11, 2, 10, 0)
        seguranca.pausar("conta temporariamente restrita", seguranca.TIPO_AVISO, horas=24, momento=inicio)
        self.assertIsNone(seguranca.recuperacao_ate(inicio + timedelta(hours=1)))  # Durante a pausa, vale a pausa
        depois = inicio + timedelta(hours=30)
        self.assertEqual(seguranca.recuperacao_ate(depois), inicio + timedelta(hours=24 + 48))
        self.assertEqual(seguranca._limites(self.cfg, depois), (2, 5))
        self.assertIn("modo recuperação até 05/11 às 10:00", seguranca.resumo(depois.replace(hour=10), self.cfg)[0])
        self.assertEqual(seguranca._limites(self.cfg, inicio + timedelta(hours=24 + 49)), (5, 10))  # Passou: limite normal

    def test_retomar_antes_comeca_a_recuperacao_na_hora(self):
        seguranca.pausar("conta temporariamente restrita", seguranca.TIPO_AVISO, horas=24)
        seguranca.retomar()
        self.assertIsNotNone(seguranca.recuperacao_ate(datetime.now() + timedelta(seconds=1)))

    def test_pausa_sua_e_falha_tecnica_nao_contam(self):
        inicio = datetime(2026, 11, 2, 10, 0)
        seguranca.pausar("pausado por você pelo Telegram", seguranca.TIPO_SUA, horas=2, momento=inicio)
        seguranca.pausar("2 falhas seguidas", seguranca.TIPO_FALHAS, horas=2, momento=inicio)
        self.assertIsNone(seguranca.recuperacao_ate(inicio + timedelta(hours=5)))
        self.assertEqual(seguranca._limites(self.cfg, inicio + timedelta(hours=5)), (5, 10))
