"""Simulador de entrevista: perguntas do roteiro da vaga, avaliação da resposta (com e sem IA) e a janela de treino."""
import tkinter
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.entrevistas as entrevistas


class TestTreinoDeEntrevista(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.id = cand_db.registrar_candidatura("rh@mercado.com.br", vaga="Repositor", empresa="Mercado Bom", categoria="Operacional",
                                                texto_vaga="Vaga de repositor de mercadorias. Escala 6x1.")

    def tearDown(self):
        self.ambiente.encerrar()

    def test_perguntas_vem_do_roteiro_salvo_ou_do_tipo_da_vaga(self):
        c = cand_db.obter(self.id)
        sem_roteiro = entrevistas.perguntas_para_treinar(c)
        self.assertIn(entrevistas.PERGUNTAS_DO_TIPO["Operacional"][0], sem_roteiro)
        roteiro = entrevistas.formatar_preparacao({"perguntas": [{"pergunta": "Por que repositor?", "como_responder": "Fale do estoque."}]}, c)
        self.assertEqual(entrevistas.perguntas_para_treinar({**c, "preparacao": roteiro}), [("Por que repositor?", "Fale do estoque.")])

    def test_avaliacao_sem_ia_e_um_checklist(self):
        self.assertIn("Está curta", entrevistas.avaliar_resposta({}, "Fale de você", "Sou dedicado.")[0])
        boa = ("Eu organizei o estoque da loja do meu tio por 2 anos: conferia as notas, arrumava as prateleiras "
               "por validade e reduzi as perdas de produtos vencidos. Aprendi a trabalhar com atenção e rapidez.")
        texto, fonte = entrevistas.avaliar_resposta({}, "Fale de você", boa)
        self.assertEqual(fonte, "local")
        self.assertIn("Boa resposta", texto)
        self.assertIn("antes de avaliar", entrevistas.avaliar_resposta({}, "Fale de você", "  ")[0])

    def test_avaliacao_com_ia(self):
        resposta_ia = {"nota": 7, "pontos_fortes": "Exemplo real.", "melhorar": "Diga o resultado.", "resposta_sugerida": "Eu organizei..."}
        with mock.patch.object(entrevistas.ia, "ia_configurada", return_value=True), \
             mock.patch.object(entrevistas.ia, "gerar_json", return_value=resposta_ia) as gerar:
            texto, fonte = entrevistas.avaliar_resposta(cand_db.obter(self.id), "Fale de você", "Eu trabalhei com estoque.", "CV: estoque")
        self.assertEqual(fonte, "ia")
        self.assertTrue(texto.startswith("NOTA: 7/10"))
        self.assertIn("só com o que está no seu currículo", texto)
        self.assertIn("nunca invente experiências", gerar.call_args.args[0][0]["text"])

    def test_janela_de_treino(self):
        root = tkinter.Tk()
        root.withdraw()
        try:
            cand_gui._refs["root"] = root
            with mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda funcao, *a: funcao(*a)), \
                 mock.patch.object(cand_gui, "na_ui", side_effect=lambda funcao, *a: funcao(*a)), \
                 mock.patch.object(cand_gui, "_curriculo_da_candidatura", return_value="CV"):
                janela = cand_gui.abrir_treino(self.id, modal=False)
                primeira = janela["pergunta"].cget("text")
                janela["dica"]()
                self.assertTrue(janela["rotulo_dica"].cget("text").startswith("💡"))
                janela["resposta"].insert("1.0", "Sou dedicado.")
                janela["avaliar"]()
                self.assertIn("Está curta", janela["avaliacao"].get("1.0", "end"))
                janela["proxima"]()
                self.assertNotEqual(janela["pergunta"].cget("text"), primeira)
                self.assertEqual(janela["resposta"].get("1.0", "end").strip(), "")
            janela["dialogo"].destroy()
        finally:
            cand_gui._refs.pop("root", None)
            root.destroy()


if __name__ == "__main__":
    unittest.main()
