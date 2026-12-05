"""Recrutador que só pergunta se você tem interesse (5.0.9): a resposta diz que sim e que fica no aguardo, sem 'vou ver a agenda e
retorno'. Em 03/12/2026 uma academia perguntou se ainda havia interesse no processo seletivo e disse que mandaria as informações depois; a
resposta que saiu sozinha prometia 'Vou verificar minha agenda e retorno em seguida com mais detalhes'."""
import unittest

from apoio import AmbienteDeTeste

import modules.config_manager as config_mgr
import modules.robo_respostas as robo

MENSAGEM = ("Bom dia, Maria! Me chamo Ana, faço parte do time de gestão. Vi que você enviou seu currículo e gostaria de confirmar se ainda "
            "tem interesse em participar do nosso processo seletivo para a recepção. Se tiver interesse, me confirma por aqui para que eu possa "
            "te passar as informações certinhas depois.")
FATOS = "- Nome: Maria Silva\nMaria Silva. Recepcionista por 2 anos."


class TestSoPerguntaInteresse(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _pedido(self):
        candidatura = {"id": 0, "vaga": "Recepcionista", "empresa": "Academia", "texto_vaga": "", "destinatario": "whatsapp:61900000000"}
        return robo.montar_pedido(robo.WHATSAPP, candidatura, MENSAGEM, "", "", {"seu_nome_completo": "Maria Silva", "seu_primeiro_nome": "Maria"},
                                  "Maria Silva. Recepcionista.")

    def test_o_pedido_tem_a_regra(self):
        pedido = self._pedido()
        self.assertIn("Se o recrutador só quer saber se Maria tem interesse", pedido)
        self.assertIn("fica no aguardo das informações", pedido)
        self.assertIn("Não diga que vai ver a agenda nem que vai retornar", pedido)

    def test_convite_com_data_continua_com_a_resposta_de_espera(self):
        self.assertIn("Convite para entrevista, teste ou dinâmica com data, horário ou opções para escolher", self._pedido())

    def test_a_resposta_certa_sai_sozinha(self):
        cfg = {**config_mgr.DEFAULT_CONFIG, "robo_responder_sozinho": True}
        analise = {"quem_escreveu": "recrutador", "categoria": "entrevista", "anexar_curriculo": False, "precisa_de_voce": "",
                   "resposta": "Bom dia, Ana! Tenho interesse, sim, e fico no aguardo das informações. Obrigada!",
                   "resumo": "Perguntou se ainda há interesse no processo seletivo."}
        self.assertEqual(robo.decidir(analise, robo.WHATSAPP, FATOS, cfg, 0, 0, mensagem=MENSAGEM), (robo.ENVIANDO, ""))


if __name__ == "__main__":
    unittest.main()
