"""Quem eu conheço lá? (rede_contatos.py e rede_gui.py): o Connections.csv do LinkedIn com as linhas de aviso, nomes de empresa escritos
de jeitos diferentes, o pedido de indicação em O que fazer hoje, os 30 dias sem repetir e a garantia de que a rede não vai para a IA.
Os contatos são inventados."""
import os
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_robo_respostas import BaseDoRobo, _horas_atras

import modules.candidaturas as cand_db
import modules.proximas_acoes as proximas_acoes
import modules.rede_contatos as rede
import modules.rede_gui as rede_gui
import modules.robo_respostas as robo

CSV_DO_LINKEDIN = ("Notes:\n\"When exporting your connection data, you may notice that some of the email addresses are missing.\"\n\n"
                   "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
                   "Joana,Pereira,https://www.linkedin.com/in/joana-exemplo,,Mercado Bom Ltda.,Analista de RH,05 Oct 2026\n"
                   "Carlos,Souza,https://www.linkedin.com/in/carlos-exemplo,,\"Loja Boa Comércio e Indústria S/A\",Gerente de Loja,01 Sep 2026\n"
                   "Sem,Empresa,https://www.linkedin.com/in/sem-empresa,,,,\n")


class TestRede(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_ler_o_arquivo_do_linkedin(self):
        contatos = rede.ler_conexoes_do_linkedin(CSV_DO_LINKEDIN.encode("utf-8-sig"))
        self.assertEqual([(c["nome"], c["empresa"], c["cargo"]) for c in contatos],
                         [("Joana Pereira", "Mercado Bom Ltda.", "Analista de RH"), ("Carlos Souza", "Loja Boa Comércio e Indústria S/A", "Gerente de Loja")])
        self.assertEqual(rede.importar_do_linkedin(CSV_DO_LINKEDIN), (2, 2))
        self.assertEqual(rede.importar_do_linkedin(CSV_DO_LINKEDIN), (2, 0))  # Importar de novo não duplica
        self.assertEqual(rede.ler_conexoes_do_linkedin("nome;empresa\nx;y"), [])

    def test_mesma_empresa_escrita_de_jeitos_diferentes(self):
        self.assertEqual(rede.chave_da_empresa("Mercado Bom Ltda."), "mercado bom")
        self.assertEqual(rede.chave_da_empresa("LOJA BOA COMÉRCIO E INDÚSTRIA S/A"), "loja boa")
        rede.importar_do_linkedin(CSV_DO_LINKEDIN)
        self.assertEqual([c["nome"] for c in rede.quem_conheco("MERCADO BOM")], ["Joana Pereira"])
        self.assertEqual([c["nome"] for c in rede.quem_conheco("Supermercado Mercado Bom")], ["Joana Pereira"])  # O nome curto dentro do longo
        self.assertEqual(rede.quem_conheco("Mercado Novo"), [])
        cand_db.rede_apelido_salvar("mbom", "mercado bom")
        self.assertEqual([c["nome"] for c in rede.quem_conheco("MBom")], ["Joana Pereira"])  # Apelido que você cadastrou
        self.assertEqual(rede.selo("Loja Boa"), "você conhece 1 pessoa lá")

    def test_pedir_indicacao_uma_vez_a_cada_30_dias(self):
        rede.importar_do_linkedin(CSV_DO_LINKEDIN)
        vaga = cand_db.registrar_vaga_recebida(origem="Rainha", message_id="m1", cargo="Operador de Caixa", empresa="Mercado Bom", texto="Vaga")
        acao, = [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.INDICACAO]
        self.assertEqual((acao["titulo"], acao["vaga_id"], acao["pagina"]), ("Joana Pereira (Mercado Bom)", vaga, "indicacao"))
        self.assertIn("Analista de RH lá; vaga de Operador de Caixa", acao["detalhe"])
        contato = cand_db.rede_obter(acao["registro_id"])
        self.assertEqual(rede.mensagem_de_pedido(contato, "Mercado Bom", "Operador de Caixa", "Maria"),
                         "Oi, Joana! Tudo bem? Vi que a Mercado Bom abriu a vaga de Operador de Caixa e me candidatei. Você poderia me indicar ou "
                         "me dizer com quem falar? Se ajudar, te mando o meu currículo. Obrigado(a)! Maria")
        rede.registrar_pedido(contato["id"], "Mercado Bom", "Operador de Caixa", "vaga", vaga)
        self.assertFalse(rede.pode_pedir(contato["id"]))
        self.assertEqual(rede.sugestoes(), [])
        self.assertTrue(rede.pode_pedir(contato["id"], datetime.now() + timedelta(days=31)))

    def test_tela_da_rede_e_do_pedido(self):
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        caminho = os.path.join(self.ambiente.pasta.name, "Connections.csv")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write(CSV_DO_LINKEDIN)
        tela = rede_gui.abrir(root, modal=False)
        self.assertEqual(tela["importar"](caminho), (2, 2))
        self.assertEqual(len(tela["tabela"].get_children()), 2)
        tela["campos"]["nome"].insert(0, "Professora Ana")
        tela["campos"]["empresa"].insert(0, "Atacado Exemplo")
        self.assertTrue(tela["adicionar"]())
        self.assertEqual(len(tela["tabela"].get_children()), 3)
        tela["apelidos"].delete("1.0", "end")
        tela["apelidos"].insert("1.0", "atacadao exemplo = atacado exemplo")
        tela["guardar_apelidos"]()
        self.assertEqual(cand_db.rede_apelidos(), [{"apelido": "atacadao exemplo", "empresa": "atacado exemplo"}])
        tela["dialogo"].destroy()
        cand_db.registrar_vaga_recebida(origem="Site", message_id="m2", cargo="Repositor", empresa="Atacadão Exemplo", texto="Vaga")
        acao = next(a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.INDICACAO and a["empresa"] == "Atacadão Exemplo")
        pedido = rede_gui.abrir_pedido(root, acao, modal=False)
        self.assertIn("Oi, Professora!", pedido["caixa"].get("1.0", "end"))
        pedido["ja_pedi"]()
        self.assertEqual(cand_db.rede_pedidos()[0]["nome"], "Professora Ana")
        self.assertFalse(any(a["chave"] == acao["chave"] for a in proximas_acoes.listar()))


class TestRedeNuncaVaiParaAIA(BaseDoRobo):
    def test_resposta_do_robo_sem_nomes_da_rede(self):
        rede.importar_do_linkedin(CSV_DO_LINKEDIN)
        cid = cand_db.registrar_candidatura("whatsapp:61900002222", vaga="Caixa", empresa="Mercado Bom", data=_horas_atras(3))
        robo.responder_whatsapp(cand_db.obter(cid), "Oi, Maria! Recebemos seu currículo. Pode vir amanhã?", "whatsapp:3EB0R1")
        self.assertTrue(self.pedidos)
        for pedido in self.pedidos:
            self.assertNotIn("Joana", pedido)
            self.assertNotIn("Carlos", pedido)


if __name__ == "__main__":
    unittest.main()
