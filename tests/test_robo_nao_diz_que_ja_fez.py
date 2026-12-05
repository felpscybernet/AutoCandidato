"""Resposta do robô que diz que você já fez algo (5.0.5): o robô não sabe o que você fez fora da conversa. Em 26/11/2026 saíram sozinhas
'Já acessei o link e ingressei no grupo' e 'Já estou acessando o link enviado para realizar o preenchimento do formulário'."""
import unittest

from apoio import AmbienteDeTeste

import modules.config_manager as config_mgr
import modules.robo_respostas as robo

FATOS = "- Nome: Maria Silva\n- Telefone: (61) 90000-1234\nMaria Silva. Operadora de caixa no Mercado Bom por 2 anos. Ensino médio completo."


def _segura(texto, canal=robo.EMAIL):
    return any("já fez" in p for p in robo.problemas_da_resposta(texto, canal, FATOS))


class TestNaoDizQueJaFez(unittest.TestCase):
    def test_as_respostas_de_26_11_esperam_voce(self):
        self.assertTrue(_segura("Olá, João. Agradeço pelo retorno e pelas informações. Já acessei o link e ingressei no grupo para acompanhar "
                                "as próximas etapas do processo seletivo. Atenciosamente, Maria Silva"))
        self.assertTrue(_segura("Olá, agradeço o retorno e o contato. Já estou acessando o link enviado para realizar o preenchimento do "
                                "formulário solicitado e darei continuidade ao processo. Atenciosamente, Maria Silva"))

    def test_outros_jeitos_de_dizer_que_fez(self):
        for texto in ("Pronto, já preenchi o formulário!", "Já fiz o teste DISC.", "Entrei no grupo, obrigada!", "Acabei de enviar os documentos.",
                      "Já enviei os documentos por e-mail.", "Já me cadastrei na plataforma."):
            self.assertTrue(_segura(texto, robo.WHATSAPP), texto)

    def test_promessa_e_fatos_do_curriculo_passam(self):
        for texto in ("Obrigada! Vou acessar o link e preencher o formulário ainda hoje.", "Tenho interesse e vou ver a agenda; já retorno.",
                      "Já envio os documentos em seguida.", "Como já enviei meu currículo, fico à disposição.",
                      "Trabalhei 2 anos como operadora de caixa e concluí o ensino médio.", "Já fiz cursos de atendimento ao cliente."):
            self.assertFalse(_segura(texto), texto)

    def test_a_resposta_espera_voce(self):
        cfg = {**config_mgr.DEFAULT_CONFIG, "robo_responder_sozinho": True}
        analise = {"quem_escreveu": "recrutador", "categoria": "cumprimento", "resposta": "Já acessei o link e entrei no grupo. Obrigada!",
                   "anexar_curriculo": False, "precisa_de_voce": "", "resumo": "Mandou o link do grupo."}
        situacao, motivo = robo.decidir(analise, robo.WHATSAPP, FATOS, cfg, 0, 0)
        self.assertEqual(situacao, robo.ESPERANDO)
        self.assertIn("já fez", motivo)


class TestPedidoParaAIA(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_o_pedido_tem_a_regra(self):
        candidatura = {"id": 0, "vaga": "Vendedora", "empresa": "", "texto_vaga": "", "destinatario": "whatsapp:61900000000"}
        pedido = robo.montar_pedido(robo.WHATSAPP, candidatura, "Entre no grupo pelo link para acompanhar o processo.", "", "",
                                    {"seu_nome_completo": "Maria Silva", "seu_primeiro_nome": "Maria"}, "Maria Silva. Operadora de caixa.")
        self.assertIn("Nunca diga que Maria já fez algo", pedido)


if __name__ == "__main__":
    unittest.main()
