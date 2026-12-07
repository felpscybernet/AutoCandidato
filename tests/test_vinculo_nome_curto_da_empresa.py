"""Convite de um número novo que cita só o nome curto da empresa (5.0.13). Em 04/12/2026 o supervisor de operações da Drome escreveu pelo
WhatsApp de um número que o app não conhecia: a mensagem dizia 'Supervisor de Operações da DROME', e a candidatura 'Drome Smart Monitoring'
só contava com o nome inteiro. O nome curto agora vale quando vem logo depois de uma palavra que apresenta a empresa ('da', 'na', 'pela',
'equipe', 'RH', 'Recursos Humanos'); sem isso, ele casava com nomes de gente nas mensagens reais ('Grupo Santa Maria', o sobrenome logo
depois do nome, 'meu nome')."""
import unittest

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.vinculo_recrutador as vinculo

NOMES = {"maria"}
CONVITE = ("Oi, Maria! Tudo bem? Aqui é Carlos, Supervisor de Operações da DROME. Obrigado pelo interesse na vaga de Auxiliar Técnico "
           "Operacional em Brasília - DF. Seu currículo foi selecionado para a próxima etapa e eu queria seguir com você no processo. Pode me "
           "responder rapidinho? 1. Você está trabalhando no momento? Se sim, precisaria cumprir aviso prévio? 2. A vaga é CLT, 40h semanais, "
           "híbrida, com salário de R$ 2.000,00 + benefícios (VA R$ 39,52/dia, plano de saúde e odontológico sem desconto, day off).")


def _pontos(texto, candidatura_id):
    limpo = vinculo._comparavel(texto)
    return vinculo._pontos_da_vaga(limpo, limpo.split(), cand_db.obter(candidatura_id))


class TestNomeCurtoDaEmpresa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.drome = cand_db.registrar_candidatura("selecao@drome.example", vaga="Auxiliar Técnico de Operações", empresa="Drome Smart Monitoring")
        self.saude = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Recepção Masculino", empresa="Saúde")

    def _achado(self, texto):
        return vinculo.pontuar(texto, cand_db.abertas(), NOMES, convite=True)

    def test_o_convite_de_04_12(self):  # O 'plano de saúde' dá 4 à candidatura 'Saúde'; a Drome fica com 6 (nome curto e cargo)
        achado = self._achado(CONVITE)
        self.assertEqual(achado["candidatura"]["id"], self.drome)
        self.assertIn("cita a empresa Drome Smart Monitoring", achado["motivo"])

    def test_so_o_nome_curto_basta(self):
        achado = self._achado("Olá, Maria! Aqui é do RH da Drome. Recebemos seu currículo e gostaríamos de convidar você para uma entrevista.")
        self.assertEqual(achado["candidatura"]["id"], self.drome)

    def test_o_nome_inteiro_vale_mais(self):
        self.assertEqual(_pontos("Vaga na Drome Smart Monitoring", self.drome)[0], 4)
        self.assertEqual(_pontos("Vaga na Drome", self.drome)[0], 3)

    def test_equipe_e_recursos_humanos_tambem_apresentam_a_empresa(self):
        sayonara = cand_db.registrar_candidatura("whatsapp:61900005555", vaga="Auxiliar de RH", empresa="Grupo Sayonara")
        pradella = cand_db.registrar_candidatura("whatsapp:61900006666", vaga="Estoquista", empresa="Pradella Alimentos")
        self.assertEqual(_pontos("Obrigada pelo seu tempo! A equipe Sayonara agradece.", sayonara)[0], 3)
        self.assertEqual(_pontos("Aqui é do setor de Recursos Humanos Pradella.", pradella)[0], 3)

    def test_nome_de_gente_nao_e_o_nome_curto(self):
        colegio = cand_db.registrar_candidatura("whatsapp:61900007777", vaga="Assistente Administrativo", empresa="Colégio Maria Imaculada")
        costa = cand_db.registrar_candidatura("whatsapp:61900008888", vaga="Operador de Cobrança", empresa="Costa Lima Advogados")
        sigilo = cand_db.registrar_candidatura("whatsapp:61900009999", vaga="Vendedor", empresa="Nome Confidencial")
        for texto, candidatura in (("Aqui é a Ana, do setor de pessoas do Grupo Santa Maria.", colegio),
                                   ("Bom dia, Maria Costa! Sua entrevista está confirmada.", costa),
                                   ("Oi, tudo bem? Meu nome é Ana e sou recrutadora.", sigilo)):
            with self.subTest(texto=texto):
                self.assertEqual(_pontos(texto, candidatura), (0, []))

    def test_o_sobrenome_nao_tira_a_vaga_certa(self):  # 03/12/2026: a mensagem da academia escrevia o nome inteiro da pessoa
        academia = cand_db.registrar_candidatura("whatsapp:61900001111", vaga="Recepcionista", empresa="ACADEMIA UNQ")
        cand_db.registrar_candidatura("whatsapp:61900008888", vaga="Operador de Cobrança", empresa="Costa Lima Advogados")
        achado = self._achado("Bom dia, Maria Costa! Aqui é da Academia UNQ, sobre a sua entrevista.")
        self.assertEqual(achado["candidatura"]["id"], academia)

    def test_policlinica_saude_e_vida_continua_ligada(self):  # A empresa ficou só 'Saúde' no app: a palavra inteira continua valendo
        achado = self._achado("Oi, Maria! Sua entrevista está marcada aqui na Policlínica Saúde e Vida, amanhã às 8h.")
        self.assertEqual(achado["candidatura"]["id"], self.saude)

    def test_nome_curto_demais_nao_conta_sozinho(self):  # 'Mix Papelaria': o nome é 'Mix', curto demais para contar sem o resto
        mix = cand_db.registrar_candidatura("whatsapp:61900003333", vaga="Caixa", empresa="Mix Papelaria")
        _, motivos = _pontos("Vaga de caixa na Mix, em Taguatinga", mix)
        self.assertFalse([m for m in motivos if m.startswith("cita a empresa")])


if __name__ == "__main__":
    unittest.main()
