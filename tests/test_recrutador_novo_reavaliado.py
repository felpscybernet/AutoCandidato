"""'🔎 Recrutador novo?' que as regras de agora já resolvem (5.0.14). Em 04/12/2026 a conversa da Drome ficou sem vaga; a 5.0.13 reconhece
'Supervisor de Operações da DROME', mas a sugestão guardada não mudava, e o monitor só avalia de novo uma conversa desconhecida quando a
última mensagem é do contato (a última era a resposta mandada pelo celular). E a tela da sugestão sem vaga abria com a primeira vaga da lista
já escolhida."""
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_vinculo_nome_curto_da_empresa import CONVITE

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.vinculo_recrutador as vinculo
import modules.whatsapp_automation as wpp

NOMES = {"maria"}


class _DriverSemConversas:
    """O WhatsApp Web sem conversa nova na lista: só a reavaliação das sugestões trabalha."""
    def execute_script(self, *args):
        return []

    def find_elements(self, *args):
        return []


class TestRecrutadorNovoReavaliado(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.drome = cand_db.registrar_candidatura("selecao@drome.example", vaga="Auxiliar Técnico de Operações", empresa="Drome Smart Monitoring")
        cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Recepção Masculino", empresa="Saúde")

    def _sugestao(self, previa=CONVITE, candidatura_id=None, dias=0):
        """A sugestão como a 5.0.12 guardou (o convite da Drome ficou sem vaga), criada há `dias` dias."""
        registro = cand_db.possivel_recrutador_salvar(canal="WhatsApp", contato="+55 61 98888-1111", numero="61988881111", previa=previa,
                                                      candidatura_id=candidatura_id, pontos=8, motivo="cita a empresa Saúde")
        if dias:
            with cand_db._conexao() as con:
                con.execute("UPDATE possiveis_recrutadores SET criado_em = ? WHERE id = ?",
                            ((datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d %H:%M:%S"), registro))
        return registro

    def test_a_conversa_da_drome_fica_ligada(self):
        registro = self._sugestao()
        ligadas = vinculo.reavaliar_pendentes(cand_db.abertas(), NOMES)
        self.assertEqual([(sugestao["id"], candidatura["id"]) for sugestao, candidatura in ligadas], [(registro, self.drome)])
        sugestao = cand_db.possivel_recrutador_obter(registro)
        self.assertEqual((sugestao["decisao"], sugestao["candidatura_id"]), (vinculo.VINCULADO, self.drome))
        self.assertEqual(cand_db.contatos_da_candidatura(self.drome)[0]["valor"], "61988881111")
        self.assertEqual(cand_db.possiveis_recrutadores_pendentes(), [])

    def test_sugestao_de_mais_de_7_dias_fica_como_esta(self):
        self._sugestao(dias=8)
        self.assertEqual(vinculo.reavaliar_pendentes(cand_db.abertas(), NOMES), [])
        self.assertEqual(len(cand_db.possiveis_recrutadores_pendentes()), 1)

    def test_sem_vaga_clara_continua_esperando_voce(self):
        self._sugestao(previa="Olá, Maria! Recebemos seu currículo e gostaríamos de conversar com você amanhã. Pode ser?")
        self.assertEqual(vinculo.reavaliar_pendentes(cand_db.abertas(), NOMES), [])
        self.assertEqual(len(cand_db.possiveis_recrutadores_pendentes()), 1)

    def test_vaga_sugerida_sem_cara_de_convite_espera_voce(self):
        self._sugestao(candidatura_id=self.drome)
        self.assertEqual(vinculo.reavaliar_pendentes(cand_db.abertas(), NOMES), [])
        self.assertEqual(cand_db.possiveis_recrutadores_pendentes()[0]["decisao"], "")

    def test_anuncio_que_nao_fala_com_voce_nao_liga_sozinho(self):
        self._sugestao(previa="Vaga na DROME: Auxiliar Técnico de Operações em Brasília. Interessados, mandar currículo pelo e-mail do anúncio.")
        self.assertEqual(vinculo.reavaliar_pendentes(cand_db.abertas(), NOMES), [])

    def test_o_monitor_reavalia_antes_de_ler_a_lista(self):
        registro = self._sugestao()
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, ao_responder=lambda *args: None, ao_sugerir_vinculo=lambda sugestao: None,
                                      intervalo_respostas=0)
        monitor.driver = _DriverSemConversas()
        with mock.patch.object(wpp, "print_log") as log:
            monitor.verificar_respostas()
        self.assertEqual(cand_db.possivel_recrutador_obter(registro)["candidatura_id"], self.drome)
        self.assertTrue(any("agora é reconhecido" in chamada.args[0] for chamada in log.call_args_list))

    def test_tela_sem_vaga_sugerida_nao_escolhe_nenhuma(self):
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        janela = cand_gui.abrir_vinculo(self._sugestao(previa="Oi, tudo bem? Pode falar agora?"), modal=False)
        self.assertEqual(janela["escolha"].get(), cand_gui.ESCOLHA_A_VAGA)
        with mock.patch.object(cand_gui.tema, "mostrar_toast") as aviso:
            janela["confirmar"]()
        self.assertEqual(aviso.call_args.args[1], "Escolha a vaga")
        self.assertEqual(cand_db.contatos_da_candidatura(self.drome), [])
        janela["escolha"].set(next(rotulo for rotulo, cid in janela["rotulos"].items() if cid == self.drome))
        with mock.patch.object(cand_gui.tema, "mostrar_toast"):
            janela["confirmar"]()
        self.assertEqual(cand_db.contatos_da_candidatura(self.drome)[0]["valor"], "61988881111")


if __name__ == "__main__":
    unittest.main()
