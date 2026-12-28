"""Meus projetos no celular: lista, ver, cadastrar, editar e excluir (com segundo toque), com as mesmas regras do PC (o nome é obrigatório).
Os projetos são exemplos inventados e ficam só no banco temporário do teste."""
import unittest

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_projetos as projetos
import modules.celular_telas as celular
import modules.portfolio as portfolio

EXEMPLO = {"nome": "Robô de planilhas", "tecnologias": "Python, SQLite", "descricao": "confere planilhas e avisa o que está errado",
           "link": "github.com/exemplo/robo", "evidencias": "README e testes"}


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _botoes(tela):
    return [(b["rotulo"], b["acao"], b["dados"]) for b in _blocos(tela, "botao")]


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def agir(self, acao, dados=None, campos=None):
        return celular.validar(projetos.agir(acao, dados or {}, campos or {}))

    def criar(self, **mudancas):
        valores = {**EXEMPLO, **mudancas}
        portfolio.salvar(None, nome=valores["nome"], tecnologias_texto=valores["tecnologias"], descricao=valores["descricao"], link=valores["link"], evidencias=valores["evidencias"])
        return next(p["id"] for p in cand_db.projetos_listar() if p["nome"] == valores["nome"])

    def nomes(self):
        return [p["nome"] for p in cand_db.projetos_listar()]


class TestLista(Base):
    def test_sem_projeto_diz_que_esta_vazio_e_oferece_o_novo(self):
        tela = celular.validar(projetos.abrir())
        self.assertIn("Nenhum projeto cadastrado ainda.", _textos(tela))
        self.assertEqual(_blocos(tela, "opcoes"), [])
        self.assertEqual(_botoes(tela), [("➕ Novo projeto", "novo", {})])

    def test_lista_por_ordem_de_nome_com_as_tecnologias_e_o_id(self):
        b, a = self.criar(nome="Bot de chamados", tecnologias=""), self.criar(nome="Agenda de backup", tecnologias="PowerShell")
        itens = _blocos(celular.validar(projetos.abrir()), "opcoes")[0]["itens"]
        self.assertEqual([(i["rotulo"], i["detalhe"], i["acao"], i["dados"]) for i in itens],
                         [("Agenda de backup", "PowerShell", "abrir_projeto", {"id": a}), ("Bot de chamados", "sem tecnologias", "abrir_projeto", {"id": b})])

    def test_mostra_so_os_primeiros_e_avisa_quando_ha_mais(self):
        for numero in range(projetos.MAX_NA_TELA + 1):
            self.criar(nome=f"Projeto {numero:03d}")
        tela = celular.validar(projetos.abrir())
        self.assertEqual(len(_blocos(tela, "opcoes")[0]["itens"]), projetos.MAX_NA_TELA)
        self.assertIn(f"Mostrando {projetos.MAX_NA_TELA} de {projetos.MAX_NA_TELA + 1}", _textos(tela))


class TestVer(Base):
    def test_mostra_os_dados_o_link_como_site_e_os_tres_botoes(self):
        projeto_id = self.criar()
        tela = self.agir("abrir_projeto", {"id": projeto_id})
        texto = _textos(tela)
        for esperado in ("Robô de planilhas", "Tecnologias: Python, SQLite", "O que resolve: confere planilhas", "Prova: README e testes"):
            self.assertIn(esperado, texto)
        self.assertEqual([(b["rotulo"], b["url"]) for b in _blocos(tela, "link")], [("🔗 Abrir o link", "https://github.com/exemplo/robo")])
        self.assertEqual(_botoes(tela), [("✏ Editar", "editar", {"id": projeto_id}), ("🗑 Excluir", "excluir", {"id": projeto_id}), ("← Meus projetos", "abrir", {})])

    def test_link_que_ja_e_de_site_fica_como_esta(self):
        projeto_id = self.criar(link="http://exemplo.com.br/robo")
        self.assertEqual(_blocos(self.agir("abrir_projeto", {"id": projeto_id}), "link")[0]["url"], "http://exemplo.com.br/robo")

    def test_link_com_espaco_ou_grande_demais_nao_vira_botao_e_a_tela_abre(self):
        for link in ("meu projeto no github", "exemplo.com/" + "a" * 2100):
            projeto_id = self.criar(nome=f"P{len(link)}", link=link)
            tela = self.agir("abrir_projeto", {"id": projeto_id})
            self.assertEqual(_blocos(tela, "link"), [], link[:20])

    def test_o_que_esta_vazio_nao_aparece(self):
        projeto_id = self.criar(tecnologias="", descricao="", link="", evidencias="")
        tela = self.agir("abrir_projeto", {"id": projeto_id})
        self.assertIn("Tecnologias: —", _textos(tela))
        self.assertNotIn("O que resolve", _textos(tela))
        self.assertNotIn("Prova:", _textos(tela))
        self.assertEqual(_blocos(tela, "link"), [])

    def test_projeto_que_nao_existe_mais_volta_para_a_lista_com_aviso(self):
        tela = self.agir("abrir_projeto", {"id": 999})
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
        self.assertIn("Esse projeto não existe mais.", _textos(tela))


class TestCadastrar(Base):
    def test_o_formulario_novo_traz_os_cinco_campos_vazios(self):
        tela = self.agir("novo")
        self.assertEqual([(c["nome"], c["valor"]) for c in _blocos(tela, "campo")], [(nome, "") for nome, _, _ in projetos.CAMPOS])
        self.assertEqual(_botoes(tela), [("💾 Salvar", "salvar", {"id": 0}), ("✘ Cancelar", "abrir", {"id": 0})])

    def test_salvar_cria_o_projeto_e_ele_entra_nas_sugestoes_das_vagas(self):
        tela = self.agir("salvar", {"id": 0}, EXEMPLO)
        self.assertEqual(self.nomes(), ["Robô de planilhas"])
        self.assertIn("Projeto salvo.", _textos(tela))
        self.assertEqual(_blocos(tela, "opcoes")[0]["itens"][0]["rotulo"], "Robô de planilhas")
        self.assertIn("Robô de planilhas", portfolio.para_a_vaga("Vaga de suporte com Python e SQLite", "Suporte"))  # É o mesmo cadastro do PC

    def test_sem_nome_nao_grava_avisa_em_vermelho_e_guarda_o_que_foi_digitado(self):
        tela = self.agir("salvar", {"id": 0}, {**EXEMPLO, "nome": "   "})
        self.assertEqual(self.nomes(), [])
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
        self.assertIn("Escreva o nome do projeto.", _textos(tela))
        self.assertEqual({c["nome"]: c["valor"] for c in _blocos(tela, "campo")}, {**EXEMPLO, "nome": "   "})

    def test_campos_que_faltam_viram_vazios(self):
        self.agir("salvar", {"id": 0}, {"nome": "Só o nome"})
        projeto = cand_db.projetos_listar()[0]
        self.assertEqual((projeto["nome"], projeto["tecnologias"], projeto["link"]), ("Só o nome", "", ""))


class TestEditar(Base):
    def test_o_formulario_vem_preenchido(self):
        projeto_id = self.criar()
        tela = self.agir("editar", {"id": projeto_id})
        self.assertEqual({c["nome"]: c["valor"] for c in _blocos(tela, "campo")}, EXEMPLO)
        self.assertEqual(_botoes(tela), [("💾 Salvar", "salvar", {"id": projeto_id}), ("✘ Cancelar", "abrir_projeto", {"id": projeto_id})])

    def test_salvar_muda_o_mesmo_projeto_sem_criar_outro(self):
        projeto_id = self.criar()
        self.agir("salvar", {"id": projeto_id}, {**EXEMPLO, "nome": "Robô de planilhas 2", "tecnologias": "Python, Excel"})
        projetos_salvos = cand_db.projetos_listar()
        self.assertEqual([(p["id"], p["nome"], p["tecnologias"]) for p in projetos_salvos], [(projeto_id, "Robô de planilhas 2", "Python, Excel")])

    def test_editar_sem_nome_nao_apaga_o_projeto(self):
        projeto_id = self.criar()
        self.agir("salvar", {"id": projeto_id}, {**EXEMPLO, "nome": ""})
        self.assertEqual(self.nomes(), ["Robô de planilhas"])

    def test_projeto_que_nao_existe_mais_nao_edita_nem_cria(self):
        for acao, campos in (("editar", {}), ("salvar", EXEMPLO)):
            tela = self.agir(acao, {"id": 999}, campos)
            self.assertIn("Esse projeto não existe mais.", _textos(tela), acao)
        self.assertEqual(self.nomes(), [])


class TestExcluir(Base):
    def test_o_primeiro_toque_so_pergunta_e_nao_apaga(self):
        projeto_id = self.criar()
        tela = self.agir("excluir", {"id": projeto_id})
        self.assertEqual(self.nomes(), ["Robô de planilhas"])
        self.assertIn("Excluir “Robô de planilhas”?", _textos(tela))
        self.assertIn("não pode ser desfeito", _textos(tela))
        self.assertEqual([(r, a) for r, a, _ in _botoes(tela)], [("✔ Sim, excluir", "excluir_sim"), ("✘ Cancelar", "abrir_projeto")])

    def test_o_segundo_toque_apaga_so_aquele_projeto(self):
        a, b = self.criar(nome="A"), self.criar(nome="B")
        tela = self.agir("excluir_sim", {"id": a})
        self.assertEqual(self.nomes(), ["B"])
        self.assertIn("Projeto “A” excluído.", _textos(tela))
        self.assertTrue(b)

    def test_projeto_que_ja_foi_apagado_nao_apaga_outro(self):
        self.criar(nome="A")
        for acao in ("excluir", "excluir_sim"):
            self.assertIn("Esse projeto não existe mais.", _textos(self.agir(acao, {"id": 999})), acao)
        self.assertEqual(self.nomes(), ["A"])


class TestEntradaRuim(Base):
    def test_id_que_nao_e_numero_inteiro_valido_e_erro_em_toda_acao_com_id(self):
        self.criar()
        for ruim in ("1", "", None, True, 1.5, -1, 10 ** 10, [1]):
            for acao in ("abrir_projeto", "editar", "salvar", "excluir", "excluir_sim"):
                with self.assertRaises(ValueError, msg=f"{acao} {ruim!r}"):
                    projetos.agir(acao, {"id": ruim}, EXEMPLO)
        with self.assertRaises(ValueError):
            projetos.agir("excluir_sim", {}, {})
        self.assertEqual(self.nomes(), ["Robô de planilhas"])


class TestPeloMotor(Base):
    def test_fluxo_pelo_motor_do_celular(self):
        from unittest import mock
        with mock.patch.object(celular, "ADAPTADORES", ("celular_projetos",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["projetos"])
            celular.agir("projetos", "salvar", {"id": 0}, EXEMPLO)
            self.assertEqual(self.nomes(), ["Robô de planilhas"])
            tela = celular.agir("projetos", "abrir", {}, {})
        self.assertEqual(tela["titulo"], projetos.TITULO)


if __name__ == "__main__":
    unittest.main()
