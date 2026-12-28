"""Pedir indicação no celular: os pedidos de vaga ou candidatura em empresa onde você conhece alguém, a mensagem pronta, "Já pedi" uma vez só, "Não quero pedir" que vale também no PC,
a busca de quem você conhece numa empresa e os dados ruins. Os contatos e as vagas são inventados."""
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_indicacao as indicacao
import modules.celular_telas as celular
import modules.profile_manager as profile_mgr
import modules.proximas_acoes as proximas_acoes
import modules.rede_contatos as rede

CSV_DO_LINKEDIN = ("First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
                   "Joana,Pereira,https://www.linkedin.com/in/joana-exemplo,,Mercado Bom Ltda.,Analista de RH,05 Oct 2026\n"
                   "Carlos,Souza,,,\"Loja Boa Comércio e Indústria S/A\",Gerente de Loja,01 Sep 2026\n")


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _itens(tela):
    return [i for b in _blocos(tela, "opcoes") for i in b["itens"]]


def _botoes(tela):
    return {b["rotulo"]: b for b in _blocos(tela, "botao")}


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def agir(self, acao, dados=None, campos=None):
        return celular.validar(indicacao.agir(acao, dados or {}, campos or {}))

    def com_rede(self):
        rede.importar_do_linkedin(CSV_DO_LINKEDIN)

    def vaga_do_mercado(self):
        return cand_db.registrar_vaga_recebida(origem="Rainha", message_id="m1", cargo="Operador de Caixa", empresa="Mercado Bom", texto="Vaga")

    def pedido_da_joana(self):
        """A tela de pedido aberta pelo primeiro item da lista, como o toque faria."""
        self.com_rede()
        self.vaga_do_mercado()
        item = _itens(celular.validar(indicacao.abrir()))[0]
        return item["dados"], self.agir(item["acao"], item["dados"])

    def pedidos(self):
        return cand_db.rede_pedidos()


class TestLista(Base):
    def test_sem_ninguem_na_rede_manda_importar_no_pc_e_nao_mostra_a_busca(self):
        tela = celular.validar(indicacao.abrir())
        self.assertIn("Você ainda não cadastrou ninguém", _textos(tela))
        self.assertIn("Connections.csv", _textos(tela))
        self.assertEqual((_blocos(tela, "campo"), _blocos(tela, "botao")), ([], []))

    def test_com_rede_e_sem_vaga_diz_que_nao_ha_pedido_e_oferece_a_busca(self):
        self.com_rede()
        tela = celular.validar(indicacao.abrir())
        self.assertIn("Nenhuma vaga ou candidatura dos últimos 7 dias", _textos(tela))
        self.assertIn("2 contato(s) na sua rede", _textos(tela))
        self.assertEqual([c["nome"] for c in _blocos(tela, "campo")], ["empresa", "vaga"])
        self.assertIn("🔎 Procurar na minha rede", _botoes(tela))

    def test_lista_o_pedido_da_vaga_de_empresa_que_voce_conhece(self):
        self.com_rede()
        vaga = self.vaga_do_mercado()
        joana = next(c["id"] for c in cand_db.rede_listar() if c["nome"] == "Joana Pereira")
        item, = _itens(celular.validar(indicacao.abrir()))
        self.assertEqual((item["rotulo"], item["detalhe"], item["acao"], item["dados"]),
                         ("Joana Pereira (Mercado Bom)", "vaga de Operador de Caixa", "pedido", {"c": joana, "tipo": "vaga", "ref": vaga}))

    def test_o_que_voce_dispensou_no_pc_nao_aparece(self):
        self.com_rede()
        self.vaga_do_mercado()
        acao, = [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.INDICACAO]
        cand_db.marcar_acao(acao["chave"])
        self.assertEqual(_itens(celular.validar(indicacao.abrir())), [])


class TestPedido(Base):
    def test_mostra_a_mensagem_pronta_com_o_seu_nome_o_link_do_contato_e_os_botoes(self):
        self.com_rede()
        self.vaga_do_mercado()
        item = _itens(celular.validar(indicacao.abrir()))[0]
        with mock.patch.object(profile_mgr, "get_active_profile_data", return_value="Maria"):
            tela = self.agir("pedido", item["dados"])
        joana = cand_db.rede_obter(item["dados"]["c"])
        texto = _textos(tela)
        self.assertIn("Pedir indicação a Joana Pereira", texto)
        self.assertIn("Joana Pereira (Analista de RH) trabalha na Mercado Bom Ltda.", texto)
        self.assertIn(rede.DICA_DA_GUPY, texto)
        campo, = _blocos(tela, "campo")
        self.assertEqual((campo["nome"], campo["valor"]), ("mensagem", rede.mensagem_de_pedido(joana, "Mercado Bom", "Operador de Caixa", "Maria")))
        self.assertTrue(campo["valor"].endswith("Obrigado(a)! Maria"))
        self.assertEqual([(b["rotulo"], b.get("campo")) for b in _blocos(tela, "copiar")], [("📋 Copiar a mensagem", "mensagem")])
        self.assertEqual([b["url"] for b in _blocos(tela, "link")], ["https://www.linkedin.com/in/joana-exemplo"])
        botoes = _botoes(tela)
        self.assertEqual(list(botoes), ["✔ Já pedi", "Não quero pedir", "← Voltar"])
        self.assertEqual((botoes["✔ Já pedi"]["dados"], botoes["Não quero pedir"]["dados"]), (item["dados"], item["dados"]))

    def test_contato_sem_link_abre_a_conversa_do_linkedin(self):
        self.com_rede()
        carlos = next(c["id"] for c in cand_db.rede_listar() if c["nome"] == "Carlos Souza")
        tela = self.agir("pedido", {"c": carlos, "e": "Loja Boa", "v": ""})
        self.assertEqual([b["url"] for b in _blocos(tela, "link")], [indicacao.LINKEDIN])

    def test_link_estranho_do_contato_nao_derruba_a_tela(self):
        self.com_rede()
        joana = next(c["id"] for c in cand_db.rede_listar() if c["nome"] == "Joana Pereira")
        for estranho in ("javascript:alert(1)", "linkedin.com/in/x", "https://exemplo.com/a b", "https://exemplo.com/" + "a" * 2100):
            with mock.patch.object(cand_db, "rede_obter", return_value={**cand_db.rede_obter(joana), "url": estranho}):
                tela = self.agir("pedido", {"c": joana, "e": "Mercado Bom", "v": ""})
            self.assertEqual([b["url"] for b in _blocos(tela, "link")], [indicacao.LINKEDIN], estranho[:30])

    def test_ja_pedi_grava_o_pedido_uma_vez_e_tira_da_lista(self):
        dados, _ = self.pedido_da_joana()
        tela = self.agir("ja_pedi", dados)
        pedido, = self.pedidos()
        self.assertEqual((pedido["nome"], pedido["empresa"], pedido["vaga"], pedido["tipo"], pedido["ref_id"]), ("Joana Pereira", "Mercado Bom", "Operador de Caixa", "vaga", dados["ref"]))
        self.assertIn("Pedido a Joana Pereira registrado", _textos(tela))
        self.assertEqual(_itens(tela), [])  # Saiu da lista: um pedido por pessoa a cada 30 dias
        outra = self.agir("ja_pedi", dados)  # Segundo toque
        self.assertEqual([b["ok"] for b in _blocos(outra, "aviso")], [False])
        self.assertIn("não está mais na lista", _textos(outra))
        self.assertEqual(len(self.pedidos()), 1)

    def test_nao_quero_some_da_lista_e_do_o_que_fazer_hoje_sem_gravar_pedido(self):
        dados, _ = self.pedido_da_joana()
        tela = self.agir("nao_quero", dados)
        self.assertEqual(self.pedidos(), [])
        self.assertIn("não vou sugerir pedir a Joana Pereira", _textos(tela))
        self.assertEqual(_itens(tela), [])
        self.assertEqual([a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.INDICACAO], [])

    def test_vaga_que_saiu_da_lista_nao_deixa_pedir(self):
        dados, _ = self.pedido_da_joana()
        for acao in ("pedido", "ja_pedi", "nao_quero"):
            tela = self.agir(acao, {**dados, "ref": dados["ref"] + 50})  # Referência que não é mais sugestão
            self.assertIn("não está mais na lista", _textos(tela), acao)
        self.assertEqual(self.pedidos(), [])

    def test_contato_apagado_nao_derruba_nada(self):
        dados, _ = self.pedido_da_joana()
        cand_db.rede_excluir(dados["c"])
        for acao in ("pedido", "ja_pedi", "nao_quero"):
            self.assertIn("não está mais na lista", _textos(self.agir(acao, dados)), acao)

    def test_dados_de_mais_nao_viram_chaves_dos_botoes(self):
        dados, _ = self.pedido_da_joana()
        tela = self.agir("pedido", {**dados, "acao": "x", "rotulo": "y", "funcao": "z"})
        self.assertEqual(_botoes(tela)["✔ Já pedi"]["dados"], dados)


class TestBusca(Base):
    def test_acha_pelo_nome_parecido_e_abre_o_pedido_com_a_vaga_digitada(self):
        self.com_rede()
        tela = self.agir("procurar", campos={"empresa": "  Supermercado Mercado Bom ", "vaga": "Auxiliar de loja"})
        self.assertIn("Quem você conhece na Supermercado Mercado Bom", _textos(tela))
        item, = _itens(tela)
        self.assertEqual((item["rotulo"], item["detalhe"], item["acao"]), ("Joana Pereira", "Analista de RH", "pedido"))
        pedido = self.agir(item["acao"], item["dados"])
        self.assertIn("abriu a vaga de Auxiliar de loja", _blocos(pedido, "campo")[0]["valor"])
        self.assertNotIn("Não quero pedir", _botoes(pedido))  # Sem sugestão do app, não há o que dispensar
        self.agir("ja_pedi", item["dados"])
        registro, = self.pedidos()
        self.assertEqual((registro["nome"], registro["empresa"], registro["vaga"], registro["tipo"]), ("Joana Pereira", "Supermercado Mercado Bom", "Auxiliar de loja", ""))

    def test_empresa_vazia_ou_curta_avisa_e_ninguem_na_rede_avisa_mantendo_o_que_foi_digitado(self):
        self.com_rede()
        for empresa in ("", "   ", "a"):
            tela = self.agir("procurar", campos={"empresa": empresa, "vaga": "x"})
            self.assertIn("Escreva o nome da empresa.", _textos(tela))
        tela = self.agir("procurar", campos={"empresa": "Empresa Que Ninguem Tem", "vaga": "Analista"})
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
        self.assertIn("Ninguém da sua rede aparece em “Empresa Que Ninguem Tem”", _textos(tela))
        self.assertEqual({c["nome"]: c["valor"] for c in _blocos(tela, "campo")}, {"empresa": "Empresa Que Ninguem Tem", "vaga": "Analista"})

    def test_quem_ja_recebeu_pedido_nos_ultimos_30_dias_mostra_aviso_e_nao_grava_de_novo(self):
        self.com_rede()
        joana = next(c for c in cand_db.rede_listar() if c["nome"] == "Joana Pereira")
        rede.registrar_pedido(joana["id"], "Mercado Bom", "Outra vaga")
        dados = {"c": joana["id"], "e": "Mercado Bom", "v": "Caixa"}
        tela = self.agir("pedido", dados)
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
        self.assertIn("Você já pediu a Joana Pereira nos últimos 30 dias", _textos(tela))
        resposta = self.agir("ja_pedi", dados)
        self.assertIn("Você já pediu a Joana Pereira", _textos(resposta))
        self.assertEqual(len(self.pedidos()), 1)

    def test_texto_digitado_e_cortado_em_80_letras_nos_botoes(self):
        self.com_rede()
        tela = self.agir("procurar", campos={"empresa": "Mercado Bom", "vaga": "v" * 300})
        item, = _itens(tela)
        self.assertEqual(len(item["dados"]["v"]), 80)


class TestDadosRuins(Base):
    def test_numero_de_contato_que_nao_e_inteiro_valido_e_erro_em_toda_acao(self):
        self.com_rede()
        for ruim in ("1", "", None, True, 0, -1, 10 ** 10, 1.5, [1]):
            for acao in ("pedido", "ja_pedi", "nao_quero"):
                with self.assertRaises(ValueError, msg=f"{acao} {ruim!r}"):
                    indicacao.agir(acao, {"c": ruim}, {})
        self.assertEqual(self.pedidos(), [])

    def test_referencia_que_nao_e_inteiro_valido_e_erro(self):
        self.com_rede()
        for ruim in ("1", None, True, -1, 10 ** 10):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                indicacao.agir("pedido", {"c": 1, "tipo": "vaga", "ref": ruim}, {})

    def test_contato_que_nao_existe_cai_na_lista_com_aviso(self):
        self.com_rede()
        tela = self.agir("pedido", {"c": 99999})
        self.assertIn("não está mais na lista", _textos(tela))


class TestPeloMotor(Base):
    def test_fluxo_pelo_motor_do_celular(self):
        self.com_rede()
        self.vaga_do_mercado()
        with mock.patch.object(celular, "ADAPTADORES", ("celular_indicacao",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["indicacao"])
            lista = celular.agir("indicacao", "abrir", {}, {})
            item = next(i for b in lista["blocos"] if b["t"] == "opcoes" for i in b["itens"])
            celular.agir("indicacao", "ja_pedi", item["dados"], {})
        self.assertEqual(len(self.pedidos()), 1)
        self.assertEqual(lista["titulo"], indicacao.TITULO)


if __name__ == "__main__":
    unittest.main()
