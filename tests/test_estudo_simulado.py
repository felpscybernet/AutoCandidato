"""Modo estudo do Simulado no celular: certo ou errado a cada questão, com o porquê e o botão da próxima; não entra no histórico das provas."""
import unittest

from apoio import AmbienteDeTeste
import modules.celular_telas as celular
import modules.simulado_tecnico as simulado


def _textos(tela):
    return " | ".join(b.get("texto") or b.get("rotulo") or "" for b in tela["blocos"])


def _opcoes(tela):
    return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]


class TestModoEstudo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _comecar(self, modo):
        return celular.agir("simulado", "comecar", {"q": 10, "a": 0, "m": modo}, {})

    def _prova_da(self, tela):
        dados = next(i["dados"] for i in _opcoes(tela) if i["acao"] == "responder")
        return dados, simulado.montar(dados["s"], dados["q"], None)

    def test_a_tela_inicial_oferece_o_modo_estudo(self):
        estudo = [i for i in _opcoes(celular.agir("simulado")) if i["acao"] == "quantas" and i["dados"].get("m") == 1]
        self.assertEqual(len(estudo), len(simulado.QUANTIDADES))

    def test_o_modo_vai_da_quantidade_para_a_area_e_para_a_prova(self):
        areas = celular.agir("simulado", "quantas", {"q": 10, "m": 1}, {})
        self.assertIn("(modo estudo)", _textos(areas))
        self.assertTrue(all(i["dados"]["m"] == 1 for i in _opcoes(areas) if i["acao"] == "comecar"))
        self.assertIn("Modo estudo: sem relógio", _textos(self._comecar(1)))

    def test_prova_comum_continua_sem_feedback(self):
        dados, prova = self._prova_da(self._comecar(0))
        proxima = celular.agir("simulado", "responder", {**dados, "o": prova.itens[0].certa}, {})
        self.assertIn("Questão 2 de 10", _textos(proxima))
        self.assertNotIn("Certo!", _textos(proxima))

    def test_acertou_mostra_certo_o_porque_e_a_proxima(self):
        dados, prova = self._prova_da(self._comecar(1))
        tela = celular.agir("simulado", "responder", {**dados, "o": prova.itens[0].certa}, {})
        texto = _textos(tela)
        self.assertIn("✔ Certo!", texto)
        self.assertIn(prova.itens[0].questao.porque, texto)
        botoes = [b for b in tela["blocos"] if b["t"] == "botao"]
        self.assertEqual([b["rotulo"] for b in botoes], ["Próxima questão →"])
        self.assertIn("Questão 2 de 10", _textos(celular.agir("simulado", "seguir", botoes[0]["dados"], {})))

    def test_errou_mostra_o_que_marcou_a_certa_e_o_porque(self):
        dados, prova = self._prova_da(self._comecar(1))
        errada = (prova.itens[0].certa + 1) % simulado.ALTERNATIVAS
        texto = _textos(celular.agir("simulado", "responder", {**dados, "o": errada}, {}))
        self.assertIn("✘ Não foi essa.", texto)
        self.assertIn("Você marcou: " + simulado.texto_da_alternativa(prova.itens[0].textos, errada), texto)
        self.assertIn("Certa: " + simulado.texto_da_alternativa(prova.itens[0].textos, prova.itens[0].certa), texto)
        self.assertIn(prova.itens[0].questao.porque, texto)

    def test_ate_o_fim_o_resultado_vem_e_nao_entra_no_historico(self):
        dados, prova = self._prova_da(self._comecar(1))
        respostas, tela = "", None
        for n, item in enumerate(prova.itens):
            tela = celular.agir("simulado", "responder", {**dados, "r": respostas, "o": item.certa}, {})
            respostas += str(item.certa)
            botao = next(b for b in tela["blocos"] if b["t"] == "botao")
            self.assertEqual(botao["rotulo"], "Ver o resultado →" if n == len(prova.itens) - 1 else "Próxima questão →")
            tela = celular.agir("simulado", "seguir", botao["dados"], {})
        texto = _textos(tela)
        self.assertIn("Nota 100 de 100", texto)
        self.assertIn("Modo estudo: esta rodada não entra no histórico das provas.", texto)
        self.assertEqual(simulado.historico()["provas"], [])

    def test_modo_adulterado_nao_vira_feedback(self):
        dados, prova = self._prova_da(self._comecar(1))
        try:
            tela = celular.agir("simulado", "responder", {**dados, "m": 2, "o": prova.itens[0].certa}, {})
        except Exception:  # Recusar com erro também vale
            return
        self.assertNotIn("Certo!", _textos(tela))


if __name__ == "__main__":
    unittest.main()
