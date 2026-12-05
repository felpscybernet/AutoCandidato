"""Convite de entrevista que cita só o começo do cargo (5.0.4): 'vaga de Atendente SDR' para a candidatura 'Atendente SDR (Sales Development
Representative)'. Em 05/11/2026 um convite assim, de um número que o app não conhecia, empatou com as candidaturas 'SDR' e 'Atendente' e ficou
sem vaga; a candidatura recebeu um follow-up cinco dias depois do convite."""
import unittest

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.vinculo_recrutador as vinculo

NOMES = {"maria"}
CONVITE = ("Olá, Maria! Tudo bem? Sou Ana, responsável pelo processo seletivo para a vaga de Atendente SDR. Recebemos seu currículo e "
           "gostaríamos de convidar você para uma entrevista. Local de trabalho: Águas Claras. Regime: CLT.")


class TestCargoComComplemento(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _candidatura(self, vaga, empresa=""):
        return cand_db.registrar_candidatura(f"rh.selecao{len(cand_db.abertas())}@gmail.com", assunto=vaga, vaga=vaga, empresa=empresa)

    def _escolhida(self, texto, convite=True):
        achado = vinculo.pontuar(texto, cand_db.abertas(), NOMES, convite=convite)
        return achado["candidatura"]["id"] if achado and achado["candidatura"] else None

    def test_o_comeco_do_cargo_decide_no_convite(self):
        sdr = self._candidatura("Atendente SDR (Sales Development Representative)")
        self._candidatura("SDR", "Empresa Um")
        for loja in ("Loja Um", "Loja Dois", "Loja Três"):
            self._candidatura("Atendente", loja)
        self.assertEqual(self._escolhida(CONVITE), sdr)

    def test_sem_saber_que_e_convite_continua_so_sugerindo(self):  # A prévia da lista de conversas: você diz de qual vaga é, como antes
        self._candidatura("Atendente SDR (Sales Development Representative)")
        self._candidatura("SDR", "Empresa Um")
        self._candidatura("Atendente", "Loja Um")
        self.assertIsNone(self._escolhida(CONVITE, convite=False))

    def test_dois_cargos_com_o_mesmo_comeco_nao_decidem(self):  # 25/11/2026: 'assistente Administrativo / Recepção', e quatro candidaturas assim
        self._candidatura("Assistente Administrativo - Setor de Autorizações", "Clínica Um")
        self._candidatura("Assistente Administrativo", "Clínica Dois")
        texto = "Olá, Maria! Recebemos seu currículo para a vaga de assistente administrativo e gostaríamos de convidar você para uma entrevista."
        self.assertIsNone(self._escolhida(texto))

    def test_so_a_primeira_palavra_do_cargo_nao_basta(self):
        self._candidatura("Atendente SDR (Sales Development Representative)")
        self._candidatura("Vendedor (Loja Centro)", "Loja Um")
        texto = "Olá, Maria! Recebemos seu currículo para a vaga de Atendente e gostaríamos de convidar você para uma entrevista."
        self.assertIsNone(self._escolhida(texto))

    def test_o_numero_novo_fica_ligado_a_candidatura(self):
        sdr = self._candidatura("Atendente SDR (Sales Development Representative)")
        self._candidatura("SDR", "Empresa Um")
        candidatura, sugestao = vinculo.reconhecer_convite("WhatsApp", "+55 61 90000-2222", "61900002222", CONVITE, cand_db.abertas(), NOMES)
        self.assertEqual((candidatura["id"], sugestao), (sdr, None))
        contatos = vinculo.contatos_conhecidos(cand_db.abertas(), cand_db.contatos_guardados())
        self.assertEqual(contatos["61900002222"]["id"], sdr)  # A próxima conferência das respostas lê a conversa como resposta


if __name__ == "__main__":
    unittest.main()
