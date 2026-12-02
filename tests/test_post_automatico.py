"""Publicação sem clique: desligada por padrão, uma por dia, só pela API oficial e só com texto que passou nas conferências."""
import json
import tkinter
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

import apoio
from apoio import AmbienteDeTeste

import modules.automacoes as automacoes
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.ia_cliente as ia
import modules.linkedin_api as api
import modules.noticias_ti as noticias
import modules.post_automatico as automatico
import modules.post_gui as post_gui
import modules.post_linkedin as post
import modules.proximas_acoes as proximas_acoes

DIA = "2026-11-02"
MEIO_DIA = datetime(2026, 11, 2, 12, 30)
RESUMO = "Um vazamento expôs os dados de 2 milhões de contas de uma loja virtual brasileira, segundo a empresa, que avisou os clientes e trocou as senhas de acesso nesta semana."
TEXTO = ("Um vazamento grande sempre traz uma pergunta simples: quem cuida dos dados de quem compra online? " * 4
         + "Para quem está começando em TI, é um bom lembrete de que segurança nasce nas decisões pequenas do dia a dia. O que você olha primeiro num sistema novo?")
COMPLETO = f"{TEXTO}\n\nFonte: TI Inside\nhttps://tiinside.com.br/vazamento\n\n#TI"


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(post_publicar_sozinho=True, post_hora_publicar=12, post_publicar_por=automatico.API)
        self.conectado = mock.patch.object(api, "conectado", return_value=True)
        self.publicar = mock.patch.object(api, "publicar", return_value="urn:li:share:1")
        self.notificar = mock.patch.object(automatico.notificacoes, "notificar")
        self.conectado.start()
        self.enviar = self.publicar.start()
        self.aviso = self.notificar.start()
        self.addCleanup(mock.patch.stopall)

    def tearDown(self):
        self.ambiente.encerrar()

    def _rascunho(self, **campos):
        padrao = dict(noticia_titulo="Vazamento expõe 2 milhões de contas", noticia_link="https://tiinside.com.br/vazamento", noticia_resumo=RESUMO, fonte="TI Inside", tema="Segurança digital",
                      texto=COMPLETO, avisos="[]")
        post_id = cand_db.post_criar(DIA, **{**padrao, **campos})
        self._criado_em(post_id, MEIO_DIA - timedelta(hours=5))
        return post_id

    def _criado_em(self, post_id, momento):
        with cand_db._conexao(escrita=True) as con:
            con.execute("UPDATE posts_linkedin SET criado_em = ? WHERE id = ?", (momento.strftime("%Y-%m-%d %H:%M:%S"), post_id))


class TestChave(Base):
    def test_desligada_nao_publica(self):
        config_mgr._current_config["post_publicar_sozinho"] = False
        self._rascunho()
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.enviar.assert_not_called()

    def test_ligada_publica_o_texto_inteiro_e_marca(self):
        post_id = self._rascunho()
        self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA), post_id)
        self.enviar.assert_called_once_with(COMPLETO)
        salvo = cand_db.post_obter(post_id)
        self.assertEqual((salvo["status"], salvo["urn"]), (post.PUBLICADO, "urn:li:share:1"))
        self.assertEqual(self.aviso.call_args.args[0], "✅ Post publicado no LinkedIn")


class TestHorario(Base):
    def test_antes_da_hora_espera(self):
        self._rascunho()
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA.replace(hour=11)))
        self.enviar.assert_not_called()

    def test_de_noite_fica_rascunho(self):
        self._rascunho()
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA.replace(hour=automatico.HORA_LIMITE)))
        self.enviar.assert_not_called()

    def test_sempre_sobra_uma_hora_para_descartar(self):
        post_id = self._rascunho()
        self._criado_em(post_id, MEIO_DIA - timedelta(minutes=20))
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=45)), post_id)

    def test_rascunho_de_outro_dia_nao_sai(self):
        self._rascunho()
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(days=1)))
        self.enviar.assert_not_called()


class TestUmPorDia(Base):
    def test_nao_publica_duas_vezes(self):
        self._rascunho()
        automatico.publicar_o_do_dia(MEIO_DIA)
        automatico.publicar_o_do_dia(MEIO_DIA + timedelta(hours=1))
        self.assertEqual(self.enviar.call_count, 1)

    def test_erro_nao_tenta_de_novo_e_avisa_uma_vez(self):
        post_id = self._rascunho()
        self.enviar.side_effect = api.ErroLinkedIn("Sem resposta do LinkedIn.")
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(hours=1)))
        self.assertEqual(self.enviar.call_count, 1)
        self.assertEqual(self.aviso.call_count, 1)
        self.assertEqual(cand_db.post_obter(post_id)["status"], post.RASCUNHO)

    def test_o_que_voce_copiou_para_publicar_a_mao_nao_sai_de_novo(self):
        self._rascunho()
        automatico.marcar_copiado(DIA)
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.enviar.assert_not_called()

    def test_o_que_voce_publicou_ou_descartou_nao_sai(self):
        post_id = self._rascunho()
        post.marcar(post_id, post.DESCARTADO)
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        post.marcar(post_id, post.PUBLICADO)
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.enviar.assert_not_called()


class TestConexao(Base):
    def test_sem_conectar_avisa_uma_vez_e_nao_gasta_a_tentativa_do_dia(self):
        post_id = self._rascunho()
        api.conectado.return_value = False
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=30)))
        self.assertEqual(self.aviso.call_count, 1)
        self.assertIn("não está conectada", self.aviso.call_args.args[1])
        api.conectado.return_value = True
        self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(hours=1)), post_id)

    def test_o_que_fazer_hoje_avisa_que_falta_conectar(self):
        acoes = [a for a in proximas_acoes.listar(MEIO_DIA) if a["tipo"] == proximas_acoes.RECONECTAR]
        self.assertIn("não sai sozinho", acoes[0]["detalhe"])

    def test_chave_desligada_nao_cobra_conexao(self):
        config_mgr._current_config["post_publicar_sozinho"] = False
        self.assertFalse(any(a["tipo"] == proximas_acoes.RECONECTAR for a in proximas_acoes.listar(MEIO_DIA)))


class TestConferencias(Base):
    def test_numero_inventado_nao_sai(self):
        post_id = self._rascunho(texto=f"{TEXTO} Já são 40% das lojas.\n\nFonte: TI Inside\nhttps://a.com")
        with mock.patch.object(post, "trocar_noticia", return_value=False):
            self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.enviar.assert_not_called()
        self.assertEqual(cand_db.post_obter(post_id)["status"], post.RASCUNHO)

    def test_fato_contestado_nao_sai(self):
        self._rascunho(avisos=json.dumps([f"{post.PREFIXO_DO_FATO} Exagero."], ensure_ascii=False))
        with mock.patch.object(post, "trocar_noticia", return_value=False):
            self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.enviar.assert_not_called()

    def test_frase_feita_nao_segura(self):
        post_id = self._rascunho(texto=f"{TEXTO} Cada vez mais gente fala disso.\n\nFonte: TI Inside\nhttps://a.com", avisos=json.dumps(["Frase feita: cada vez mais."], ensure_ascii=False))
        self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA), post_id)

    def test_texto_segurado_troca_de_noticia_uma_vez_e_o_novo_sai_na_proxima_verificacao(self):
        post_id = self._rascunho(avisos=json.dumps([f"{post.PREFIXO_DO_FATO} Exagero."], ensure_ascii=False))

        def trocar(identificador):
            cand_db.post_atualizar(identificador, avisos="[]")
            return True
        with mock.patch.object(post, "trocar_noticia", side_effect=trocar) as troca:
            self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
            self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=30)), post_id)
        troca.assert_called_once()
        self.enviar.assert_called_once()

    def test_se_a_troca_nao_resolve_fica_rascunho_e_avisa_uma_vez(self):
        self._rascunho(avisos=json.dumps([f"{post.PREFIXO_DO_FATO} Exagero."], ensure_ascii=False))
        with mock.patch.object(post, "trocar_noticia", return_value=True) as troca:
            for minutos in (0, 30, 60):
                self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=minutos)))
        self.assertEqual(troca.call_count, 1)
        self.assertEqual(self.aviso.call_count, 1)
        self.assertIn("não passou nas conferências", self.aviso.call_args.args[1])
        self.enviar.assert_not_called()

    def test_ia_fora_do_ar_na_troca_nao_quebra(self):
        self._rascunho(avisos=json.dumps([f"{post.PREFIXO_DO_FATO} Exagero."], ensure_ascii=False))
        with mock.patch.object(post, "trocar_noticia", side_effect=ia.IAErro("cota")):
            self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertEqual(self.aviso.call_count, 1)


class TestOQueVoceVe(Base):
    def test_o_que_fazer_hoje_diz_a_hora(self):
        self._rascunho()
        acao = next(a for a in proximas_acoes.listar(MEIO_DIA) if a["tipo"] == proximas_acoes.POSTAR)
        self.assertIn("Sai sozinho a partir das 12h", acao["detalhe"])

    def test_nao_vou_fazer_impede_a_publicacao(self):
        self._rascunho()
        acao = next(a for a in proximas_acoes.listar(MEIO_DIA) if a["tipo"] == proximas_acoes.POSTAR)
        proximas_acoes.dispensar(acao)
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.enviar.assert_not_called()

    def test_o_aviso_do_celular_diz_como_impedir(self):
        config_mgr._current_config.update(post_ativo=True, post_avisar_no_celular=True)
        noticia = {"titulo": "Vazamento expõe 2 milhões de contas", "link": "https://tiinside.com.br/v", "fonte": "TI Inside", "publicada": date.today().isoformat(), "categorias": [], "resumo": RESUMO}
        with mock.patch.object(ia, "ia_configurada", return_value=True), mock.patch.object(noticias, "buscar", return_value=[noticia]), \
                mock.patch.object(ia, "gerar_json", side_effect=[{"texto": TEXTO, "hashtags": []}, {"problemas": []}]):
            post.preparar_do_dia(datetime.now().replace(hour=8))
        titulo, texto = self.aviso.call_args.args
        self.assertEqual(titulo, "✍ Post de hoje pronto")
        self.assertIn("Sai sozinho a partir das 12h", texto)
        self.assertIn("Descartar", texto)

    def test_a_tela_mostra_que_esta_ligado(self):
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        self._rascunho()
        self.assertIn("Publicação automática ligada", post_gui.abrir(root)["ajuda"].cget("text"))
        config_mgr._current_config["post_publicar_sozinho"] = False
        self.assertNotIn("Publicação automática ligada", post_gui.abrir(root)["ajuda"].cget("text"))


class TestPeloNavegador(Base):
    def setUp(self):
        super().setUp()
        config_mgr._current_config["post_publicar_por"] = automatico.NAVEGADOR
        api.conectado.return_value = False
        self.robo = mock.patch.object(automatico.post_navegador, "publicar", return_value=(automatico.post_navegador.PUBLICADO, "")).start()

    def test_vem_marcado_o_navegador(self):
        self.assertEqual(config_mgr.DEFAULT_CONFIG["post_publicar_por"], automatico.NAVEGADOR)

    def test_publica_pelo_chrome_sem_a_api(self):
        post_id = self._rascunho()
        self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA), post_id)
        self.robo.assert_called_once_with(COMPLETO, clicar=True)
        self.enviar.assert_not_called()
        self.assertEqual(cand_db.post_obter(post_id)["status"], post.PUBLICADO)
        self.assertEqual(self.aviso.call_args.args[0], "✅ Post publicado no LinkedIn")

    def test_robo_ocupado_tenta_na_proxima_verificacao(self):
        post_id = self._rascunho()
        self.robo.side_effect = [None, (automatico.post_navegador.PUBLICADO, "")]
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=30)), post_id)
        self.assertEqual(self.robo.call_count, 2)

    def test_sem_confirmacao_avisa_e_nao_tenta_de_novo(self):
        post_id = self._rascunho()
        self.robo.return_value = (automatico.post_navegador.TALVEZ, "o robô clicou em Publicar, mas o LinkedIn não confirmou")
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(hours=1)))
        self.robo.assert_called_once()
        self.assertEqual(self.aviso.call_count, 1)
        self.assertIn("Veja no seu perfil", self.aviso.call_args.args[1])
        self.assertEqual(cand_db.post_obter(post_id)["status"], post.RASCUNHO)

    def test_sem_achar_a_caixa_tenta_mais_duas_vezes_e_so_entao_avisa(self):
        """Em 03 e 04/11/2026 o robô não achou a caixa de publicação na única tentativa do dia."""
        post_id = self._rascunho()
        self.robo.return_value = (automatico.post_navegador.NAO, automatico.post_navegador.SEM_CAIXA)
        for meia_hora in range(3):
            self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=30 * meia_hora)))
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(hours=2)))
        self.assertEqual(self.robo.call_count, automatico.TENTATIVAS_POR_DIA)
        self.assertEqual(self.aviso.call_count, 1)  # O aviso só vai depois da última
        self.assertEqual(self.aviso.call_args.args[0], "⚠ Post de hoje não saiu")
        self.assertEqual(cand_db.post_obter(post_id)["status"], post.RASCUNHO)

    def test_na_segunda_tentativa_publica(self):
        post_id = self._rascunho()
        self.robo.side_effect = [(automatico.post_navegador.NAO, automatico.post_navegador.SEM_CAIXA), (automatico.post_navegador.PUBLICADO, "")]
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertEqual(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=30)), post_id)
        self.assertEqual(self.aviso.call_args.args[0], "✅ Post publicado no LinkedIn")

    def test_sem_login_nao_insiste(self):
        self.robo.return_value = (automatico.post_navegador.NAO, automatico.post_navegador.SEM_LOGIN)
        self._rascunho()
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA + timedelta(minutes=30)))
        self.robo.assert_called_once()

    def test_sem_login_avisa_o_que_fazer(self):
        self.robo.return_value = (automatico.post_navegador.NAO, "o Chrome do robô não está conectado à sua conta. Clique em Entrar, em Configurações > LinkedIn")
        self._rascunho()
        self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.assertIn("Clique em Entrar", self.aviso.call_args.args[1])

    def test_texto_segurado_nem_abre_o_chrome(self):
        self._rascunho(avisos=json.dumps([f"{post.PREFIXO_DO_FATO} Exagero."], ensure_ascii=False))
        with mock.patch.object(post, "trocar_noticia", return_value=False):
            self.assertIsNone(automatico.publicar_o_do_dia(MEIO_DIA))
        self.robo.assert_not_called()

    def test_o_que_fazer_hoje_nao_pede_a_api(self):
        self.assertFalse(any(a["tipo"] == proximas_acoes.RECONECTAR for a in proximas_acoes.listar(MEIO_DIA)))


class TestVerificacaoPeriodica(Base):
    def test_publica_depois_de_preparar_e_devolve_o_resultado(self):
        ordem, recebidos = [], []
        with mock.patch.object(automacoes.inbox, "verificar_respostas", return_value=[]), mock.patch.object(automacoes.linkedin, "verificar_alertas", return_value=[]), \
                mock.patch.object(automacoes.fontes, "verificar_fontes", return_value=[]), mock.patch.object(automacoes.newsletters, "verificar_newsletters", return_value=[]), \
                mock.patch.object(automacoes.linkedin_automacao, "iniciar_se_ligado"), mock.patch.object(automacoes.followup, "pendentes", return_value=[]), \
                mock.patch.object(automacoes.followup, "pendentes_whatsapp", return_value=[]), mock.patch.object(automacoes.manutencao, "verificacao_semanal"), \
                mock.patch.object(post, "preparar_do_dia", side_effect=lambda: ordem.append("rascunho")), \
                mock.patch.object(automatico, "publicar_o_do_dia", side_effect=lambda: ordem.append("publicar") or 7), \
                mock.patch.object(automacoes, "_ao_terminar", [recebidos.append]), mock.patch.object(automacoes, "na_ui", side_effect=lambda f, *a: f(*a)):
            automacoes._executar(False)
        self.assertEqual(ordem, ["rascunho", "publicar"])
        self.assertEqual(recebidos[0]["post_publicado"], 7)


if __name__ == "__main__":
    unittest.main()
