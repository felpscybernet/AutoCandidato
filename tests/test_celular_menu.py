"""O menu do celular: as mesmas páginas e os mesmos grupos do app do PC, nenhuma função sem lugar, e a lista de funções por grupo."""
import json
import os
import re
import unittest

from apoio import AmbienteDeTeste

import modules.celular_menu as menu
import modules.celular_telas as celular
import modules.servidor_mobile as servidor
import modules.utils as utils

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _fonte(nome):
    with open(os.path.join(RAIZ, nome), encoding="utf-8") as f:
        return f.read()


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


class TestIgualAoDoPc(unittest.TestCase):
    def test_as_paginas_tem_o_mesmo_nome_e_a_mesma_ordem_da_barra_lateral_do_pc(self):
        pc = re.findall(r'^\s+\("(\w+)", "([^"]+)", "[^"]+"\),$', _fonte("main_app.py").split("PAGINAS = [", 1)[1].split("\n]", 1)[0], re.M)
        self.assertGreaterEqual(len(pc), 12)
        ordem_pc = [chave for chave, _ in pc]
        nomes_pc = dict(pc)
        celular_chaves = [chave for chave, _, _ in menu.PAGINAS]
        self.assertEqual(celular_chaves, [c for c in ordem_pc if c in celular_chaves], "a ordem é a do PC (o que o celular não tem fica de fora)")
        for chave, nome, _ in menu.PAGINAS:
            self.assertEqual(nome, nomes_pc[chave], chave)

    def test_os_grupos_tem_os_nomes_dos_grupos_das_novas_funcoes_do_pc(self):
        trecho = _fonte(os.path.join("modules", "novas_funcoes_gui.py")).split("GRUPOS = [", 1)[1].split("\n]\n", 1)[0]
        nomes_pc = re.findall(r'^    \("([^"]+)", "[^"]*", \[$', trecho, re.M)
        self.assertEqual([nome for nome, _ in menu.GRUPOS], nomes_pc)


class TestCadaFuncaoTemLugar(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.ids = [f.ID for f in celular.funcoes()]

    def test_toda_funcao_do_celular_esta_em_um_so_grupo(self):
        nos_grupos = [i for _, lista in menu.GRUPOS for i in lista]
        self.assertEqual(sorted(nos_grupos), sorted(set(nos_grupos)), "uma função em dois grupos")
        self.assertEqual(sorted(i for i in self.ids if i not in nos_grupos), [], "função do celular sem grupo (iria para 'Outras funções')")
        self.assertEqual(sorted(i for i in nos_grupos if i not in self.ids), [], "grupo cita função que não existe ou não abriu")

    def test_toda_pagina_com_funcao_aponta_para_uma_funcao_que_existe(self):
        for chave, _, funcao in menu.PAGINAS:
            if funcao:
                self.assertIn(funcao, self.ids, chave)
        self.assertEqual(len({chave for chave, _, _ in menu.PAGINAS}), len(menu.PAGINAS))

    def test_a_lista_de_funcoes_mostra_cada_funcao_uma_vez_e_agrupada(self):
        tela = celular.indice()
        self.assertEqual(tela["titulo"], "✨ Novas funções")
        secoes = [b["texto"] for b in _blocos(tela, "secao")]
        self.assertEqual(secoes, [nome for nome, _ in menu.grupos(self.ids)])
        itens = [i for b in _blocos(tela, "opcoes") for i in b["itens"]]
        self.assertEqual(sorted(i["funcao"] for i in itens), sorted(self.ids))
        primeiro_grupo = _blocos(tela, "opcoes")[0]["itens"]
        self.assertEqual([i["funcao"] for i in primeiro_grupo], [i for i in menu.GRUPOS[0][1] if i in self.ids])

    def test_a_busca_continua_uma_lista_so_com_o_que_casa(self):
        tela = celular.agir("", "buscar", {}, {"busca": "plano estudos"})
        self.assertTrue(tela["manter"])
        self.assertIn("encontrada(s)", [b["texto"] for b in _blocos(tela, "secao")][0])
        itens = [i["funcao"] for b in _blocos(tela, "opcoes") for i in b["itens"]]
        self.assertIn("plano", itens)
        self.assertLess(len(itens), len(self.ids))
        vazia = celular.agir("", "buscar", {}, {"busca": "zzzxxx"})
        self.assertEqual(_blocos(vazia, "opcoes"), [])
        self.assertIn("Nenhuma função", _blocos(vazia, "texto")[0]["texto"])


class TestPaginasEGrupos(unittest.TestCase):
    def test_pagina_cuja_funcao_nao_abriu_some_do_menu(self):
        chaves = lambda ids: [p["chave"] for p in menu.paginas(ids)]
        self.assertEqual(chaves([]), ["inicio", "novas", "vaga"])
        self.assertEqual(chaves(["candidaturas", "ajustes"]), ["inicio", "novas", "candidaturas", "vaga", "config"])
        self.assertEqual([p["funcao"] for p in menu.paginas(["candidaturas"])], [None, "", "candidaturas", None])

    def test_grupos_seguem_a_ordem_do_pc_e_sem_grupo_vazio(self):
        self.assertEqual(menu.grupos(["trilha", "painel", "plano"]), [("Crescer em TI", ["plano", "trilha"]), ("No celular e longe do PC", ["painel"])])
        self.assertEqual(menu.grupos([]), [])

    def test_funcao_nova_sem_grupo_vai_para_outras_funcoes(self):
        self.assertEqual(menu.grupos(["plano", "funcao_nova"])[-1], ("Outras funções", ["funcao_nova"]))


class TestMenuNaPagina(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _menu_da_pagina(self, pagina):
        achado = re.search(r"const MENU = (\{.*?\}), PAGINAS", pagina, re.S)
        self.assertTrue(achado)
        return json.loads(achado.group(1))

    def test_quem_entrou_recebe_o_menu_e_a_lista_das_funcoes_que_abriram(self):
        pagina = servidor._Pedido._pagina(True)
        self.assertNotIn("%MENU%", pagina)
        dados = self._menu_da_pagina(pagina)
        self.assertEqual([p["chave"] for p in dados["paginas"][:2]], ["inicio", "novas"])
        self.assertEqual(sorted(dados["funcoes"]), sorted(f.ID for f in celular.funcoes()))
        self.assertIn("🏠  Início", [p["rotulo"] for p in dados["paginas"]])
        self.assertEqual(dados["versao"], utils.APP_VERSAO)

    def test_quem_ainda_nao_entrou_nao_recebe_a_lista_de_funcoes(self):
        dados = self._menu_da_pagina(servidor._Pedido._pagina(False))
        self.assertEqual(dados["funcoes"], [])
        self.assertEqual([p["chave"] for p in dados["paginas"]], ["inicio", "novas", "vaga"])

    def test_nada_do_menu_pode_fechar_o_script(self):
        pagina = servidor._Pedido._pagina(True)
        self.assertEqual(pagina.count("</script>"), 1)
        self.assertEqual(pagina.count("<script>"), 1)


if __name__ == "__main__":
    unittest.main()
