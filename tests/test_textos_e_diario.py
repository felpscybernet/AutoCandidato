"""As sugestões das outras IAs que faltavam: o roteiro do áudio de 1 minuto, a nota do convite do LinkedIn (no máximo 280 caracteres) e o diário
da busca, com tudo numa linha do tempo e as suas anotações. A IA é falsa nos testes."""
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.central_gui as central_gui
import modules.config_manager as config_mgr
import modules.diario_busca as diario
import modules.revisao_gui as revisao_gui
import modules.robo_respostas as robo
import modules.textos_prontos as textos

PERFIL = {"seu_nome_completo": "Maria Silva", "seu_primeiro_nome": "Maria", "email_usuario": "eu@gmail.com"}
VAGA = {"cargo": "Operadora de Caixa", "empresa": "Mercado Bom", "texto": "Vaga de operadora de caixa. Salário R$ 1.800."}
CURRICULO = "Maria Silva. Operadora de caixa no Mercado Exemplo por 2 anos. Ensino médio completo."
AUDIO_DA_IA = ("[Cumprimento] Olá! Tudo bem? Meu nome é Maria Silva.\n[Formação] Tenho o ensino médio completo.\n"
               "[Experiência] " + "Trabalhei dois anos como operadora de caixa, atendendo clientes com atenção e cuidado. " * 6 +
               "\n[Por que esta vaga] Gosto de atendimento.\n[Disponibilidade] Fico à disposição para conversar. Obrigada!")


def _horas_atras(horas):
    return (datetime.now() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")


class TestTextosProntos(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self._curriculo = mock.patch.object(robo, "_texto_do_curriculo", return_value=CURRICULO)
        self._curriculo.start()
        self.addCleanup(self._curriculo.stop)

    def _com_ia(self, resposta):
        """IA falsa que responde `resposta`; self.gerar guarda os pedidos."""
        self.gerar = mock.Mock(return_value=resposta)
        return mock.patch.multiple(textos.ia, ia_configurada=mock.Mock(return_value=True), gerar_conteudo=self.gerar)

    def test_cortar_termina_numa_frase_ou_numa_palavra(self):
        texto = "Primeira frase curta. " + "palavra " * 60
        cortado = textos.cortar(texto, 80)
        self.assertLessEqual(len(cortado), 80)
        self.assertTrue(cortado.endswith("…") or cortado.endswith("."))
        self.assertEqual(textos.cortar("Curto.", 280), "Curto.")

    def test_nota_da_ia_nunca_passa_de_280_caracteres(self):
        with self._com_ia("Olá! Me candidatei à vaga de Operadora de Caixa no Mercado Bom. " * 8):
            nota, da_ia = textos.nota_de_conexao(VAGA, PERFIL)
        self.assertTrue(da_ia)
        self.assertLessEqual(len(nota), textos.LIMITE_DA_NOTA)

    def test_nota_sem_ia_usa_os_seus_dados(self):
        nota, da_ia = textos.nota_de_conexao(VAGA, PERFIL)
        self.assertFalse(da_ia)
        self.assertLessEqual(len(nota), textos.LIMITE_DA_NOTA)
        self.assertIn("Operadora de Caixa", nota)
        self.assertIn("Maria", nota)

    def test_roteiro_da_ia_e_o_pedido_so_com_os_seus_fatos(self):
        config_mgr._current_config.update(minha_disponibilidade="imediata", minha_pretensao="")
        with self._com_ia(AUDIO_DA_IA):
            roteiro, da_ia = textos.roteiro_de_audio(VAGA, PERFIL)
        self.assertTrue(da_ia)
        self.assertEqual(roteiro, AUDIO_DA_IA.strip())
        pedido = self.gerar.call_args.args[0][0]["text"]
        for trecho in ("entre 120 e 150 palavras", "Nunca invente", "- Disponibilidade: imediata", CURRICULO, "Vaga: Operadora de Caixa", "[Disponibilidade]"):
            self.assertIn(trecho, pedido)

    def test_roteiro_sem_ia_nao_inventa_nada(self):
        config_mgr._current_config.update(minha_regiao="Taguatinga", minha_disponibilidade="", post_sobre_mim="Estudante de Sistemas de Informação.")
        roteiro, da_ia = textos.roteiro_de_audio(VAGA, PERFIL)
        self.assertFalse(da_ia)
        self.assertIn("Meu nome é Maria Silva e moro em Taguatinga.", roteiro)
        self.assertIn("Estudante de Sistemas de Informação.", roteiro)
        self.assertIn("Fico à disposição para conversar.", roteiro)  # Sem disponibilidade informada, nada de inventar uma
        for marca in textos.MARCAS_DO_AUDIO:
            self.assertIn(marca, roteiro)

    def test_roteiro_curto_demais_da_ia_vira_o_simples(self):
        with self._com_ia("Olá, sou a Maria."):
            _, da_ia = textos.roteiro_de_audio(VAGA, PERFIL)
        self.assertFalse(da_ia)

    def test_contar_palavras_ignora_as_marcas(self):
        self.assertEqual(textos.contar_palavras("[Cumprimento] Olá, tudo bem? [Formação] Ensino médio."), 5)


class TestDiarioDaBusca(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.cascol = cand_db.registrar_candidatura("whatsapp:61900004166", vaga="Serviços Gerais", empresa="Cascol", data=_horas_atras(48))
        cand_db.registrar_resposta(self.cascol, "whatsapp:3EB0C1", _horas_atras(24), "(61) 90000-4166", "pelo WhatsApp", cand_db.ENTREVISTA,
                                   "A empresa convidou para entrevista presencial.")
        cand_db.agendar_entrevista(self.cascol, datetime.now() + timedelta(days=1), "Rua 10")
        self.outra = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(30))

    def test_tudo_numa_linha_do_tempo_da_mais_nova_para_a_mais_antiga(self):
        anotacao = diario.anotar("Liguei para a Cascol e confirmei a entrevista.")
        itens = diario.linha_do_tempo()
        tipos = [i["tipo"] for i in itens]
        self.assertTrue(tipos[0].startswith(diario.ENTREVISTA_MARCADA))  # A entrevista de amanhã vem primeiro
        self.assertIn(diario.ANOTACAO, tipos)
        self.assertIn("Resposta do recrutador", tipos)
        self.assertEqual(tipos.count("Currículo enviado"), 2)
        self.assertEqual([i["quando"] for i in itens], sorted((i["quando"] for i in itens), reverse=True))
        self.assertEqual(next(i for i in itens if i["tipo"] == diario.ANOTACAO)["anotacao_id"], anotacao)

    def test_busca_por_palavra_sem_acento(self):
        itens = diario.linha_do_tempo("cascol entrevista")
        self.assertTrue(itens)
        self.assertTrue(all("cascol" in f"{i['vaga']} {i['detalhe']}".lower() for i in itens))
        self.assertTrue(diario.linha_do_tempo("SERVICOS GERAIS"))
        self.assertEqual(diario.linha_do_tempo("palavra que não existe"), [])

    def test_correcao_da_versao_450_nao_aparece(self):
        with cand_db._conexao(escrita=True) as con:
            con.execute("UPDATE eventos SET tipo = 'resposta_desfeita' WHERE candidatura_id = ? AND tipo = 'resposta'", (self.cascol,))
        self.assertNotIn("Resposta do recrutador", [i["tipo"] for i in diario.linha_do_tempo()])

    def test_post_publicado_entra_e_anotacao_vazia_nao(self):
        post_id = cand_db.post_criar(datetime.now().date().isoformat(), texto="Meu post sobre segurança da informação", noticia_titulo="Notícia")
        cand_db.post_atualizar(post_id, status="Publicado", publicado_em=cand_db.agora())
        self.assertIn(diario.POST, [i["tipo"] for i in diario.linha_do_tempo()])
        self.assertIsNone(diario.anotar("   "))

    def test_apagar_anotacao(self):
        anotacao = diario.anotar("Anotação para apagar")
        diario.apagar_anotacao(anotacao)
        self.assertNotIn(diario.ANOTACAO, [i["tipo"] for i in diario.linha_do_tempo()])


class TestTelas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self._sincrono = mock.patch.object(revisao_gui, "executar_em_thread", side_effect=lambda funcao, *a: funcao(*a))
        self._sincrono.start()
        self.addCleanup(self._sincrono.stop)

    def test_diario_procura_anota_e_apaga(self):
        cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(30))
        janela = revisao_gui.abrir_diario(self.root, modal=False)
        self.assertEqual(len(janela["tabela"].get_children()), 1)
        janela["nova"].set("A Loja Boa ligou")
        janela["anotar"]()
        self.assertEqual(len(janela["tabela"].get_children()), 2)
        janela["busca"].set("ligou")
        iid, = janela["tabela"].get_children()
        janela["tabela"].selection_set(iid)
        janela["apagar"]()
        self.assertEqual(janela["tabela"].get_children(), ())
        self.assertIn("0 acontecimento", janela["contagem"].cget("text"))

    def test_texto_pronto_mostra_o_tamanho_e_copia(self):
        janela = revisao_gui.abrir_nota_do_linkedin(self.root, VAGA, PERFIL)
        texto = janela["caixa"].get("1.0", "end").strip()
        self.assertIn("Operadora de Caixa", texto)
        self.assertIn(f"de {textos.LIMITE_DA_NOTA} caracteres", janela["situacao"].cget("text"))
        with mock.patch.object(revisao_gui.tema, "mostrar_toast"):
            janela["copiar"]()
        self.assertEqual(self.root.clipboard_get(), texto)

    def test_roteiro_sem_ia_avisa_que_e_o_simples(self):
        janela = revisao_gui.abrir_roteiro_de_audio(self.root, VAGA, PERFIL)
        self.assertIn("Sem a IA agora", janela["situacao"].cget("text"))
        self.assertIn("[Cumprimento]", janela["caixa"].get("1.0", "end"))

    def test_diario_nas_ferramentas(self):
        janela = central_gui.abrir_ferramentas(self.root, {})
        self.assertIn("📓 Diário da busca", janela["opcoes"])
        janela["dialogo"].destroy()

    def test_pedido_de_audio_tem_a_dica_do_roteiro_no_aviso(self):
        self.assertIn("Roteiro de áudio", robo._dica_do_audio({"precisa_de_voce": "Gravar o áudio de apresentação"}))
        self.assertEqual(robo._dica_do_audio({"precisa_de_voce": "Confirmar o horário"}), "")
        pedido = robo.montar_pedido(robo.WHATSAPP, {"id": 0, "vaga": "Caixa", "empresa": "", "texto_vaga": "", "destinatario": "whatsapp:61900000000"},
                                    "Manda um áudio se apresentando?", "", "", PERFIL, CURRICULO)
        self.assertIn("áudio ou vídeo se apresentando", pedido)


if __name__ == "__main__":
    unittest.main()
