"""4.25.2: 'Recrutador novo?' e 'Quem escreveu?' com mais de 7 dias saem de O que fazer hoje (e do resumo da manhã).

Em 25/11/2026 a lista tinha um 'Recrutador novo?' de 05/11 e outro de 18/11, e um 'Quem escreveu?' de 09/11: com o resumo da manhã, eles iriam
para o celular todo dia."""
import unittest
from datetime import datetime, timedelta

from apoio import AmbienteDeTeste
import modules.candidaturas as cand_db
import modules.proximas_acoes as proximas_acoes


class TestSugestoesVelhasSaemDaLista(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        cid = cand_db.registrar_candidatura("whatsapp:61900002222", vaga="Atendente", empresa="Loja Exemplo")
        cand_db.possivel_recrutador_salvar(canal="WhatsApp", contato="+55 61 90000-3333", numero="61900003333",
                                           previa="Olá Maria, vi seu currículo. Ainda tem interesse na vaga?", pontos=7, motivo="cita o seu nome")
        cand_db.mensagem_incerta_salvar(cid, "whatsapp:INC1", "61900002222", "Pode vir amanhã?", cand_db.agora(), "", "nenhum sinal de quem escreveu")

    def _tipos(self, dias_depois):
        return {a["tipo"] for a in proximas_acoes.listar(datetime.now() + timedelta(days=dias_depois))}

    def test_na_primeira_semana_aparecem(self):
        self.assertTrue({proximas_acoes.VINCULAR, proximas_acoes.QUEM_ESCREVEU} <= self._tipos(1))

    def test_depois_de_sete_dias_saem(self):
        self.assertFalse({proximas_acoes.VINCULAR, proximas_acoes.QUEM_ESCREVEU} & self._tipos(8))
        self.assertEqual(len(cand_db.possiveis_recrutadores_pendentes()), 1)  # A sugestão continua guardada


if __name__ == "__main__":
    unittest.main()
