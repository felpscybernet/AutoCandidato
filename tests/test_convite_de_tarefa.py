"""Convite de entrevista para uma vaga da sua lista de tarefas (5.0.6). Em 03/12/2026 a DNA Facilities escreveu de um número novo: 'recebemos
seu curriculo ... vaga de ANALISTA DE SUPORTE JUNIOR, e gostaríamos de te convocar para nossa entrevista'. A vaga estava na lista como
'Inscrição pelo link' (InfoJobs), as duas candidaturas da DNA no app eram de outros cargos, e o robô não respondeu."""
import unittest
from datetime import datetime, timedelta

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.vagas_whatsapp as vagas
import modules.vinculo_recrutador as vinculo

NOMES = {"maria"}
CONVITE = ("Olá, somos da DNA FACILITIES e recebemos seu curriculo. Estamos com um processo seletivo para vaga de ANALISTA DE SUPORTE "
           "JUNIOR, e gostaríamos de te convocar para nossa entrevista, segue dados: * SALÁRIO: R$ 1924,52 + VA 44 por dia trabalhado")
CONTATO, NUMERO = "+55 61 90000-3333", "61900003333"


class TestConviteDeTarefa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _candidatura(self, vaga, empresa):
        return cand_db.registrar_candidatura(f"rh{len(cand_db.abertas())}@empresa.com.br", assunto=vaga, vaga=vaga, empresa=empresa)

    def _tarefa(self, cargo, empresa, decisao=vagas.INSCRICAO_LINK, origem="InfoJobs"):
        link = f"https://www.{origem.lower()}.com.br/vaga-{cargo.lower().replace(' ', '-')}.aspx"
        return cand_db.registrar_vaga_recebida(origem=origem, cargo=cargo, empresa=empresa, decisao=decisao, texto=f"{cargo}\n{empresa}", link=link)

    def _dna(self):
        self._candidatura("OFICIAL DE MANUTENÇÃO", "DNA FACILITIES")
        self._candidatura("Auxiliar De Serviços Gerais", "DNA Facilities")
        self._tarefa("ANALISTA SUPORTE JR", "ADMINISTRADOR DE REDES", origem="Gupy")  # O mesmo cargo em outra empresa
        return self._tarefa("ANALISTA DE SUPORTE JR", "DNA Facilities")

    def _reconhecer(self, texto=CONVITE):
        return vinculo.reconhecer_convite("WhatsApp", CONTATO, NUMERO, texto, cand_db.abertas(), NOMES)

    def test_o_convite_da_dna_liga_a_vaga_da_lista(self):
        tarefa = self._dna()
        candidatura, sugestao = self._reconhecer()
        self.assertIsNone(sugestao)
        self.assertEqual(candidatura["vaga"], "ANALISTA DE SUPORTE JR")
        vaga = cand_db.obter_vaga_recebida(tarefa)
        self.assertEqual((vaga["decisao"], vaga["candidatura_id"], vaga["motivo"]), (vagas.ENVIADA, candidatura["id"], vinculo.MOTIVO_DA_TAREFA))
        contatos = vinculo.contatos_conhecidos(cand_db.abertas(), cand_db.contatos_guardados())
        self.assertEqual(contatos[NUMERO]["id"], candidatura["id"])  # A conferência das respostas lê a conversa e o robô responde
        registro = cand_db.possivel_recrutador_do_contato("WhatsApp", CONTATO)
        self.assertEqual(registro["decisao"], vinculo.VINCULADO)
        self.assertIn("vaga da sua lista de tarefas (InfoJobs)", registro["motivo"])

    def test_sem_a_empresa_a_vaga_da_lista_nao_vale(self):
        tarefa = self._dna()
        texto = "Olá! Recebemos seu currículo para a vaga de Analista de Suporte Junior e gostaríamos de convidar você para uma entrevista."
        candidatura, sugestao = self._reconhecer(texto)
        self.assertIsNone(candidatura)
        self.assertIsNotNone(sugestao)  # Você diz de qual vaga é, como antes
        self.assertEqual(cand_db.obter_vaga_recebida(tarefa)["decisao"], vagas.INSCRICAO_LINK)

    def test_a_empresa_sem_o_cargo_nao_vale(self):
        tarefa = self._dna()
        texto = "Olá, somos da DNA Facilities e recebemos seu currículo. Gostaríamos de convidar você para uma entrevista amanhã."
        candidatura, _ = self._reconhecer(texto)
        self.assertIsNone(candidatura)
        self.assertEqual(cand_db.obter_vaga_recebida(tarefa)["decisao"], vagas.INSCRICAO_LINK)

    def test_duas_vagas_iguais_na_lista_nao_decidem(self):  # O mesmo anúncio em dois sites: você escolhe qual foi
        self._dna()
        self._tarefa("Analista de Suporte Júnior", "DNA Facilities", origem="Gupy")
        candidatura, sugestao = self._reconhecer()
        self.assertIsNone(candidatura)
        self.assertIsNotNone(sugestao)

    def test_a_candidatura_com_o_cargo_ganha_da_lista(self):
        candidatura_id = self._candidatura("Analista de Suporte Jr", "DNA Facilities")
        tarefa = self._tarefa("ANALISTA DE SUPORTE JR", "DNA Facilities")
        candidatura, _ = self._reconhecer()
        self.assertEqual(candidatura["id"], candidatura_id)
        self.assertEqual(cand_db.obter_vaga_recebida(tarefa)["decisao"], vagas.INSCRICAO_LINK)

    def test_vaga_antiga_da_lista_fica_de_fora(self):
        self._dna()
        tarefa, _ = vinculo._tarefa_do_convite(CONVITE, cand_db.abertas(), agora=datetime.now() + timedelta(days=vinculo.JANELA_DIAS + 1))
        self.assertIsNone(tarefa)

    def test_a_vaga_perdida_por_prazo_tambem_vale(self):  # O anúncio costuma fechar quando a seleção começa
        self._candidatura("OFICIAL DE MANUTENÇÃO", "DNA FACILITIES")
        tarefa = self._tarefa("ANALISTA DE SUPORTE JR", "DNA Facilities", decisao=vagas.PERDIDA)
        candidatura, _ = self._reconhecer()
        self.assertEqual(cand_db.obter_vaga_recebida(tarefa)["candidatura_id"], candidatura["id"])

    def test_o_convite_ja_sugerido_e_ligado_depois(self):  # O convite de 03/12 ficou como '🔎 Recrutador novo?' antes da 5.0.6
        tarefa = self._dna()
        cand_db.possivel_recrutador_salvar(canal="WhatsApp", contato=CONTATO, numero=NUMERO, previa=CONVITE, candidatura_id=None, pontos=6,
                                           motivo="fala de currículo, vaga ou seleção; cita a empresa DNA Facilities")
        candidatura, sugestao = self._reconhecer()
        self.assertIsNone(sugestao)  # Não avisa de novo
        self.assertEqual(cand_db.obter_vaga_recebida(tarefa)["candidatura_id"], candidatura["id"])
        self.assertEqual(cand_db.possivel_recrutador_do_contato("WhatsApp", CONTATO)["decisao"], vinculo.VINCULADO)

    def test_nome_de_empresa_so_parecido_nao_vale(self):  # 25/11/2026: o convite da Clínica AME ia para uma vaga da 'Dasa' ('das')
        tarefa = self._tarefa("Assistente Administrativo | Operações de Atendimento", "Dasa")
        texto = ("Olá Maria, boa tarde. Me chamo Bia, sou recrutadora da Clinica Ame. Recebi seu currículo para uma vaga de recepção. "
                 "Cargo: assistente Administrativo / Recepção. Horário das 7h às 17h.")
        candidatura, _ = self._reconhecer(texto)
        self.assertIsNone(candidatura)
        self.assertEqual(cand_db.obter_vaga_recebida(tarefa)["decisao"], vagas.INSCRICAO_LINK)

    def test_quem_voce_disse_que_nao_e_recrutador_nao_muda(self):
        tarefa = self._dna()
        registro = cand_db.possivel_recrutador_salvar(canal="WhatsApp", contato=CONTATO, numero=NUMERO, previa=CONVITE, candidatura_id=None,
                                                      pontos=6, motivo="convite de entrevista")
        vinculo.recusar(registro)
        self.assertEqual(self._reconhecer(), (None, None))
        self.assertEqual(cand_db.obter_vaga_recebida(tarefa)["decisao"], vagas.INSCRICAO_LINK)


if __name__ == "__main__":
    unittest.main()
