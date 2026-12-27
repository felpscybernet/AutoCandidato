"""Faixa salarial por cargo de TI: grupo pelo título, mediana, reais, poucos anúncios, banco sem salário e a janela. Os dados são inventados
e tudo roda numa pasta temporária, sem internet."""
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.faixa_salarial as faixa_salarial
import modules.faixa_salarial_gui as faixa_gui

SUPORTE, INFRA, DEV, DADOS, SEGURANCA, OUTROS = (faixa_salarial.SUPORTE, faixa_salarial.INFRA, faixa_salarial.DEV, faixa_salarial.DADOS,
                                                 faixa_salarial.SEGURANCA, faixa_salarial.OUTROS)
AGORA = datetime(2026, 12, 20, 10, 0)


def _anuncios(cargo, salarios, categoria="TI"):
    """Anúncios inventados (um por salário), cada um de uma empresa para nenhum contar como repetido."""
    recebida = (AGORA - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
    return [{"recebida_em": recebida, "categoria": categoria, "cargo": cargo, "empresa": f"Empresa {cargo} {i}",
             "texto": f"Salário: R$ {salario}", "condicoes": ""} for i, salario in enumerate(salarios)]

def _guardar(cargo, salarios, categoria="TI"):
    """Guarda no banco de teste um anúncio por salário; salário None é anúncio sem salário escrito."""
    for i, salario in enumerate(salarios):
        cand_db.registrar_vaga_recebida(origem="Teste", cargo=cargo, empresa=f"Empresa {cargo} {i}", categoria=categoria, decisao="Enviada",
                                        texto=f"Salário: R$ {salario}" if salario else "Salário não informado no anúncio")


class TestGrupoDoCargo(unittest.TestCase):
    def test_grupo_pelo_titulo(self):
        casos = (  # (título, tipo que o app guardou na vaga, grupo esperado)
            ("Analista de Suporte N2", "TI", SUPORTE), ("Técnico de Informática", "TI", SUPORTE), ("Help Desk Júnior", "TI", SUPORTE),
            ("Assistente de T.I.", "TI", SUPORTE), ("Técnico  de   Informática", "TI", SUPORTE),
            ("Analista de Infraestrutura Pleno", "TI", INFRA), ("Técnico em Redes", "TI", INFRA), ("Engenheiro DevOps", "TI", INFRA),
            ("Técnico de Data Center", "TI", INFRA),
            ("Desenvolvedor Python", "TI", DEV), ("Programador PHP", "TI", DEV), ("Analista de Sistemas", "TI", DEV), ("Dev Front-end React", "TI", DEV),
            ("Desenvolvedor Power BI", "TI", DADOS), ("Cientista de Dados", "TI", DADOS), ("DBA Oracle", "TI", DADOS),  # Dados vem antes de Desenvolvimento
            ("Analista de Segurança da Informação", "TI", SEGURANCA), ("ANALISTA DE SEGURANÇA DA INFORMAÇÃO", "TI", SEGURANCA),
            ("Analista de TI", "TI", OUTROS), ("Gerente de T.I.", "TI", OUTROS),
            ("Auxiliar de Estoque", "Operacional", ""), ("Operador de Caixa", "Atendimento", ""), ("Segurança Patrimonial", "Operacional", ""),
            ("Analista de Suporte Administrativo", "Administrativo", ""),  # O tipo guardado manda: 'suporte' sozinho não faz a vaga ser de TI
            ("Técnico de Informática", "", SUPORTE), ("Técnico de Informática", "Outros", SUPORTE),  # Sem tipo guardado, vale o título
            ("Auxiliar de Estoque", "Outros", ""),
        )
        for cargo, categoria, esperado in casos:
            with self.subTest(cargo=cargo, categoria=categoria):
                self.assertEqual(faixa_salarial.grupo_do_cargo(cargo, categoria), esperado)


class TestReais(unittest.TestCase):
    def test_formato_brasileiro_sem_centavos(self):
        valores = (0, 999.4, 1500, 1500.5, 3499.5, 3500.49, 12345678)
        self.assertEqual([faixa_salarial.reais(v) for v in valores], ["R$ 0", "R$ 999", "R$ 1.500", "R$ 1.501", "R$ 3.500", "R$ 3.500", "R$ 12.345.678"])
        self.assertEqual(faixa_salarial.pretensao({"mediana": 3500.0}), "R$ 3.500")


class TestFaixas(unittest.TestCase):
    def test_minimo_mediana_e_maximo_com_quantidade_impar_e_par(self):
        impar, = faixa_salarial.faixas(_anuncios("Analista de Suporte", [2000, 3000, 9000]), AGORA)
        par, = faixa_salarial.faixas(_anuncios("Analista de Suporte", [2000, 3000, 4000, 9000]), AGORA)
        self.assertEqual((impar["grupo"], impar["n"], impar["minimo"], impar["mediana"], impar["maximo"]), (SUPORTE, 3, 2000, 3000, 9000))
        self.assertEqual((par["n"], par["mediana"]), (4, 3500))  # Par: o meio entre os dois do centro

    def test_faixa_escrita_no_anuncio_conta_pelo_meio(self):
        faixa, = faixa_salarial.faixas(_anuncios("Desenvolvedor Java", ["3.000 a R$ 4.000"]), AGORA)
        self.assertEqual((faixa["grupo"], faixa["mediana"]), (DEV, 3500))

    def test_menos_de_cinco_anuncios_e_numero_fraco(self):
        quatro, = faixa_salarial.faixas(_anuncios("Analista de Suporte", [2000, 2500, 3000, 3500]), AGORA)
        cinco, = faixa_salarial.faixas(_anuncios("Analista de Suporte", [2000, 2500, 3000, 3500, 4000]), AGORA)
        self.assertTrue(quatro["fraco"])
        self.assertFalse(cinco["fraco"])
        self.assertIn("Número fraco", faixa_salarial.frase_da_pretensao(quatro))
        self.assertNotIn("fraco", faixa_salarial.frase_da_pretensao(cinco))
        self.assertIn("R$ 3.000 (mediana de Suporte e help desk; 5 anúncios)", faixa_salarial.frase_da_pretensao(cinco))
        self.assertIn("1 anúncio)", faixa_salarial.frase_da_pretensao(faixa_salarial.faixas(_anuncios("Help Desk", [2000]), AGORA)[0]))

    def test_grupos_na_ordem_da_tabela_e_so_os_que_tem_anuncio(self):
        vagas = _anuncios("Desenvolvedor Python", [6000]) + _anuncios("Analista de Segurança da Informação", [7000]) + _anuncios("Help Desk", [2000])
        self.assertEqual([f["grupo"] for f in faixa_salarial.faixas(vagas, AGORA)], [SUPORTE, DEV, SEGURANCA])

    def test_nao_ti_estagio_e_salario_que_nao_e_mensal_ficam_de_fora(self):
        vagas = (_anuncios("Auxiliar de Estoque", [1800, 1900], "Operacional") + _anuncios("Estagiário de TI", [1000]) + _anuncios("Jovem Aprendiz de TI", [900])
                 + [dict(_anuncios("Analista de Suporte", [0])[0], texto="Salário: a combinar")]
                 + [dict(_anuncios("Analista de Redes", [0])[0], texto="Valor: R$ 25,00 por hora")]
                 + _anuncios("Analista de Suporte", [3000]))
        faixa, = faixa_salarial.faixas(vagas, AGORA)
        self.assertEqual((faixa["grupo"], faixa["n"], faixa["mediana"]), (SUPORTE, 1, 3000))


class TestDoBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_banco_sem_salario_nao_da_erro(self):
        self.assertEqual(faixa_salarial.faixas_recentes(), [])
        _guardar("Analista de Suporte", [None, None])  # Vaga de TI, mas o anúncio não diz o salário
        self.assertEqual(faixa_salarial.faixas_recentes(), [])

    def test_faixas_dos_anuncios_guardados(self):
        _guardar("Técnico de Suporte", [2000, 2500, 3000, 3500, 4000])
        _guardar("Operador de Caixa", [1800], "Atendimento")
        faixa, = faixa_salarial.faixas_recentes()
        self.assertEqual((faixa["grupo"], faixa["n"], faixa["minimo"], faixa["mediana"], faixa["maximo"], faixa["fraco"]), (SUPORTE, 5, 2000, 3000, 4000, False))


class TestJanela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _abrir(self):
        refs = faixa_gui.abrir(self.root)
        self.addCleanup(refs["dialogo"].destroy)
        return refs

    def test_sem_anuncio_com_salario_a_janela_explica_e_nao_da_erro(self):
        _guardar("Analista de Suporte", [None])
        refs = self._abrir()
        self.assertEqual(refs["tabela"].get_children(), ())
        self.assertIn("Nenhum anúncio de TI com salário mensal", refs["sugestao"].cget("text"))
        self.assertEqual(refs["botao"].cget("state"), "disabled")
        with mock.patch.object(tkinter.Misc, "clipboard_append") as anexar:  # Nos testes a área de transferência do Windows não é tocada
            refs["botao"].invoke()
            refs["copiar"]()
        anexar.assert_not_called()

    def test_tabela_mostra_os_grupos_e_o_botao_copia_a_mediana_do_grupo(self):
        _guardar("Analista de Suporte", [2000, 2500, 3000, 3500, 4000])
        _guardar("Desenvolvedor Python", [6000, 8000])
        _guardar("Operador de Caixa", [1800], "Atendimento")
        refs = self._abrir()
        tabela = refs["tabela"]
        self.assertEqual(refs["dialogo"].title(), "💵 Faixa salarial por cargo (TI)")
        self.assertEqual(refs["botao"].cget("text"), "Copiar pretensão sugerida")
        self.assertEqual(tabela.get_children(), (SUPORTE, DEV))
        colunas = ("Anúncios", "Mínimo", "Mediana", "Máximo", "Confiança")
        self.assertEqual([tabela.set(SUPORTE, c) for c in colunas], ["5", "R$ 2.000", "R$ 3.000", "R$ 4.000", "Boa"])
        self.assertEqual([tabela.set(DEV, c) for c in colunas[:4]], ["2", "R$ 6.000", "R$ 7.000", "R$ 8.000"])
        self.assertIn("Fraca", tabela.set(DEV, "Confiança"))
        self.assertEqual(tabela.selection(), (SUPORTE,))  # Começa no grupo com mais anúncios
        self.assertIn("R$ 3.000", refs["sugestao"].cget("text"))
        with mock.patch.object(tkinter.Misc, "clipboard_clear") as limpar, mock.patch.object(tkinter.Misc, "clipboard_append") as anexar:
            refs["botao"].invoke()
        limpar.assert_called_once_with()
        anexar.assert_called_once_with("R$ 3.000")
        self.assertIn("Copiado: R$ 3.000", refs["aviso"].cget("text"))

    def test_escolher_outro_grupo_muda_a_sugestao_e_o_que_o_botao_copia(self):
        _guardar("Analista de Suporte", [2000, 2500, 3000, 3500, 4000])
        _guardar("Desenvolvedor Python", [6000, 8000])
        refs = self._abrir()
        refs["escolher"](DEV)
        self.assertIn("Número fraco", refs["sugestao"].cget("text"))
        with mock.patch.object(tkinter.Misc, "clipboard_clear"), mock.patch.object(tkinter.Misc, "clipboard_append") as anexar:
            refs["botao"].invoke()
        anexar.assert_called_once_with("R$ 7.000")
        refs["tabela"].selection_set(SUPORTE)  # Clicar na linha faz o mesmo (o evento é tratado no update)
        self.root.update()
        self.assertIn("R$ 3.000 (mediana de Suporte e help desk", refs["sugestao"].cget("text"))
        self.assertEqual(refs["aviso"].cget("text"), "")


if __name__ == "__main__":
    unittest.main()
