"""Carro, moto, CNH ou transporte que não estão nos seus dados (5.0.10): a resposta que fala disso espera você. Em 03/12/2026, num teste
com uma mensagem real de recrutador ('mora em qual cidade? possui meio de locomoção?'), a IA escreveu 'tenho meio de locomoção próprio' sem
esse dado nas Configurações nem no currículo."""
import unittest

from apoio import AmbienteDeTeste

import modules.config_manager as config_mgr
import modules.robo_respostas as robo

FATOS = "- Nome: Maria Silva\n- Onde mora: Valparaíso\nMaria Silva. Atendimento remoto ao cliente por 2 anos. Ensino médio completo."


def _segura(texto, fatos=FATOS):
    return any("carro, CNH ou transporte" in p for p in robo.problemas_da_resposta(texto, robo.WHATSAPP, fatos))


class TestNaoInventaVeiculo(unittest.TestCase):
    def test_a_resposta_do_teste_espera_voce(self):
        self.assertTrue(_segura("Olá, bom dia. Sim, tenho interesse na vaga. Moro em Valparaíso e tenho meio de locomoção próprio."))

    def test_outros_jeitos_de_dizer(self):
        for texto in ("Possuo CNH categoria B.", "Sou habilitado e tenho moto.", "Não tenho carro, mas moro perto.",
                      "Tenho carteira de motorista.", "Com transporte próprio, chego fácil.", "Possuo veículo próprio."):
            self.assertTrue(_segura(texto), texto)

    def test_com_o_dado_nas_configuracoes_passa(self):
        self.assertFalse(_segura("Possuo CNH categoria B e carro próprio.", FATOS + "\n- Mais sobre: Tenho CNH B e carro próprio."))
        self.assertFalse(_segura("Não tenho carro.", FATOS + "\n- O que não tem: carro próprio"))

    def test_o_que_nao_fala_de_veiculo_passa(self):
        for texto in ("Tenho interesse na vaga e moro em Valparaíso.", "Agradeço as informações sobre o vale-transporte.",
                      "Trabalhei com atendimento remoto ao cliente.", "Tenho experiência com vendas.",
                      "Conto com a sua ajuda. Sou grata pela oportunidade.", "Tenho disponibilidade para começar logo."):
            self.assertFalse(_segura(texto), texto)

    def test_a_resposta_espera_voce(self):
        cfg = {**config_mgr.DEFAULT_CONFIG, "robo_responder_sozinho": True}
        analise = {"quem_escreveu": "recrutador", "categoria": "pergunta", "anexar_curriculo": False, "precisa_de_voce": "",
                   "resposta": "Moro em Valparaíso e tenho meio de locomoção próprio.", "resumo": "Perguntou onde mora e se tem locomoção."}
        situacao, motivo = robo.decidir(analise, robo.WHATSAPP, FATOS, cfg, 0, 0)
        self.assertEqual(situacao, robo.ESPERANDO)
        self.assertIn("Mais sobre você para o robô", motivo)


class TestPedidoParaAIA(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_o_pedido_tem_a_regra(self):
        candidatura = {"id": 0, "vaga": "Recepcionista", "empresa": "", "texto_vaga": "", "destinatario": "whatsapp:61900000000"}
        pedido = robo.montar_pedido(robo.WHATSAPP, candidatura, "Mora em qual cidade? Possui meio de locomoção?", "", "",
                                    {"seu_nome_completo": "Maria Silva", "seu_primeiro_nome": "Maria"}, "Maria Silva. Recepcionista.")
        self.assertIn("carro, moto, CNH ou transporte que não estão nos fatos: não diga que tem nem que não tem", pedido)


if __name__ == "__main__":
    unittest.main()
