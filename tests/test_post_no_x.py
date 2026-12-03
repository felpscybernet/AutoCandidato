"""O post do dia no X pela API oficial: sem o link (pela API, post com link custa 13 vezes mais), uma vez por dia, no horário e com as
mesmas conferências do post do LinkedIn."""
import json
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.post_automatico as automatico
import modules.post_linkedin as post
import modules.post_redes as redes
import modules.x_api as x_api

DIA = "2026-11-02"
MEIO_DIA = datetime(2026, 11, 2, 12, 30)
RESUMO = "Um vazamento expôs os dados de 2 milhões de contas de uma loja virtual brasileira, segundo a empresa, que avisou os clientes e trocou as senhas de acesso nesta semana."
TEXTO = ("Um vazamento grande sempre traz uma pergunta simples: quem cuida dos dados de quem compra online? " * 4
         + "Para quem está começando em TI, é um bom lembrete de que segurança nasce nas decisões pequenas do dia a dia. O que você olha primeiro num sistema novo?")
COMPLETO = f"{TEXTO}\n\nFonte: TI Inside\nhttps://tiinside.com.br/vazamento\n\n#TI"


class TestTextoSemLink(unittest.TestCase):
    def test_o_link_vira_o_nome_da_fonte(self):
        resumo = redes.texto_para_x(COMPLETO, com_link=False)
        self.assertNotIn("http", resumo)
        self.assertTrue(resumo.endswith("\n\nFonte: TI Inside"))
        self.assertIn("#TI", resumo)
        self.assertLessEqual(redes.tamanho_no_x(resumo), redes.LIMITE_DO_X)

    def test_link_no_meio_do_texto_tambem_sai(self):
        resumo = redes.texto_para_x("Veja https://exemplo.com/noticia agora. Vale a leitura.", com_link=False)
        self.assertNotIn("exemplo.com", resumo)
        self.assertTrue(resumo.startswith("Veja"))

    def test_com_link_continua_como_antes(self):
        self.assertTrue(redes.texto_para_x(COMPLETO).endswith("https://tiinside.com.br/vazamento"))


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(post_x_sozinho=True, post_hora_publicar=12, post_publicar_sozinho=False)
        self.publicar = self._trocar(x_api, "publicar", return_value="1234567890")
        self.conectado = self._trocar(x_api, "conectado", return_value=True)
        self.aviso = self._trocar(automatico.notificacoes, "notificar")

    def _trocar(self, alvo, nome, **kwargs):
        troca = mock.patch.object(alvo, nome, **kwargs)
        self.addCleanup(troca.stop)
        return troca.start()

    def _rascunho(self, criado=MEIO_DIA - timedelta(hours=5), **campos):
        padrao = dict(noticia_titulo="Vazamento expõe 2 milhões de contas", noticia_link="https://tiinside.com.br/vazamento", noticia_resumo=RESUMO,
                      fonte="TI Inside", tema="Segurança digital", texto=COMPLETO, avisos="[]")
        post_id = cand_db.post_criar(DIA, **{**padrao, **campos})
        with cand_db._conexao(escrita=True) as con:
            con.execute("UPDATE posts_linkedin SET criado_em = ? WHERE id = ?", (criado.strftime("%Y-%m-%d %H:%M:%S"), post_id))
        return post_id


class TestPostNoX(Base):
    def test_sai_sem_link_com_a_fonte_e_avisa(self):
        self._rascunho()
        self.assertEqual(automatico.publicar_no_x_o_do_dia(MEIO_DIA), "1234567890")
        enviado = self.publicar.call_args.args[0]
        self.assertEqual(enviado, redes.texto_para_x(COMPLETO, com_link=False))
        self.assertNotIn("http", enviado)
        self.assertEqual(self.aviso.call_args.args[0], "✅ Post publicado no X")
        self.assertEqual(cand_db.meta_obter(f"post_x_id:{DIA}"), "1234567890")

    def test_uma_vez_por_dia(self):
        self._rascunho()
        automatico.publicar_no_x_o_do_dia(MEIO_DIA)
        self.assertIsNone(automatico.publicar_no_x_o_do_dia(MEIO_DIA + timedelta(hours=1)))
        self.publicar.assert_called_once()

    def test_chave_desligada_nao_publica(self):
        config_mgr._current_config["post_x_sozinho"] = False
        self._rascunho()
        self.assertIsNone(automatico.publicar_no_x_o_do_dia(MEIO_DIA))
        self.publicar.assert_not_called()

    def test_antes_da_hora_e_logo_depois_do_rascunho_espera(self):
        self._rascunho(criado=MEIO_DIA - timedelta(minutes=30))
        self.assertIsNone(automatico.publicar_no_x_o_do_dia(MEIO_DIA))  # Sobra tempo para descartar
        self.assertIsNone(automatico.publicar_no_x_o_do_dia(MEIO_DIA.replace(hour=11)))
        self.publicar.assert_not_called()

    def test_publicado_no_linkedin_tambem_sai_no_x_e_descartado_nao(self):
        post_id = self._rascunho()
        post.marcar(post_id, post.PUBLICADO)
        self.assertEqual(automatico.publicar_no_x_o_do_dia(MEIO_DIA), "1234567890")
        segundo = cand_db.post_criar("2026-11-03",noticia_titulo="T", noticia_link="https://a.b/c", noticia_resumo=RESUMO, fonte="TI Inside", tema="T",
                                     texto=COMPLETO, avisos="[]")
        post.marcar(segundo, post.DESCARTADO)
        self.assertIsNone(automatico.publicar_no_x_o_do_dia(datetime(2026, 11, 3, 18, 0)))
        self.publicar.assert_called_once()

    def test_sem_login_avisa_uma_vez(self):
        self.conectado.return_value = False
        self._rascunho()
        automatico.publicar_no_x_o_do_dia(MEIO_DIA)
        automatico.publicar_no_x_o_do_dia(MEIO_DIA + timedelta(minutes=30))
        self.publicar.assert_not_called()
        self.assertEqual([c.args[0] for c in self.aviso.call_args_list], ["⚠ Post de hoje não saiu no X"])

    def test_erro_do_x_vira_aviso_e_nao_tenta_de_novo_no_dia(self):
        self.publicar.side_effect = x_api.ErroX(x_api.SEM_CREDITOS)
        self._rascunho()
        self.assertIsNone(automatico.publicar_no_x_o_do_dia(MEIO_DIA))
        self.assertIsNone(automatico.publicar_no_x_o_do_dia(MEIO_DIA + timedelta(minutes=30)))
        self.publicar.assert_called_once()
        self.assertEqual(self.aviso.call_args.args[1], x_api.SEM_CREDITOS)

    def test_texto_segurado_nao_sai(self):
        self._rascunho(avisos=json.dumps([f"{post.PREFIXO_DO_FATO} o número não está na notícia"]))
        with mock.patch.object(automatico, "_tentar_outra_noticia", return_value=False):
            self.assertIsNone(automatico.publicar_no_x_o_do_dia(MEIO_DIA))
        self.publicar.assert_not_called()
        self.assertEqual(self.aviso.call_args.args[0], "⚠ Post de hoje precisa de você")


if __name__ == "__main__":
    unittest.main()
