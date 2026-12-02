"""Modo ensaio da candidatura simplificada do LinkedIn (4.23.0): o robô faz tudo de verdade menos o clique em 'Enviar candidatura'.
Ele nunca rodou no LinkedIn de verdade (a página falsa dos testes foi escrita de memória) e vai começar na conta certa do usuário."""
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from apoio import AmbienteDeTeste
from test_whatsapp_monitor import CHROME_INSTALADO

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.linkedin_automacao as linkedin
import modules.prontidao as prontidao
import modules.vagas_whatsapp as vagas
import modules.whatsapp_automation as wpp

PAGINA = (Path(__file__).parent / "fixtures" / "linkedin_falso.html").as_uri()
PERGUNTA = "o formulário pede informações que só você pode responder"


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestEnsaioNaPaginaFalsa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.perfil = tempfile.mkdtemp(prefix="linkedin_ensaio_")
        self.robo = linkedin.RoboLinkedIn(criar_driver=lambda: wpp.criar_driver(self.perfil, headless=True), url_inicial=PAGINA, ensaio=True)
        self.robo.driver = self.robo.criar_driver()

    def tearDown(self):
        self.robo.driver.quit()
        self.ambiente.encerrar()
        shutil.rmtree(self.perfil, ignore_errors=True)

    def _candidatar(self, cenario):
        return self.robo.candidatar({"link": f"{PAGINA}?cenario={cenario}", "cargo": "Analista"})

    def _pagina(self, variavel):
        return self.robo.driver.execute_script(f"return window.{variavel}")

    def test_um_clique_para_no_botao_de_enviar_e_descarta(self):
        self.assertEqual(self._candidatar("simples"), linkedin.ENSAIO_OK)
        self.assertEqual(self._pagina("enviadas"), 0)
        self.assertEqual(self._pagina("descartadas"), 1)  # O formulário não fica aberto
        self.assertEqual(self.robo.passos, 1)

    def test_segue_os_passos_e_para_no_ultimo(self):
        self.assertEqual(self._candidatar("passos"), linkedin.ENSAIO_OK)
        self.assertEqual(self._pagina("enviadas"), 0)
        self.assertEqual(self._pagina("descartadas"), 1)
        self.assertEqual(self.robo.passos, 3)  # Avançar, Revisar e o botão de enviar, que ele não clica

    def test_pergunta_sem_resposta_continua_ficando_para_voce(self):
        self.assertEqual(self._candidatar("pergunta"), PERGUNTA)
        self.assertEqual(self._pagina("enviadas"), 0)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(linkedin_auto_ativo=True, linkedin_limite_dia=5, linkedin_nota_minima=0)

    def _vaga(self, numero=1):
        return cand_db.registrar_vaga_recebida(cargo=f"Vaga {numero}", link=f"https://www.linkedin.com/jobs/view/40000000{numero}", compatibilidade=80,
                                               decisao=vagas.INSCRICAO_LINK, origem="LinkedIn")

    def _ensaiar(self, vaga_id, falta):
        robo = linkedin.RoboLinkedIn(criar_driver=mock.MagicMock(), ensaio=True)
        robo.passos = 2
        with mock.patch.object(linkedin, "print_log"):
            robo._registrar(cand_db.obter_vaga_recebida(vaga_id), falta)


class TestOModoComecaEmEnsaio(Base):
    def test_ligada_comeca_em_ensaio(self):
        self.assertEqual(config_mgr.DEFAULT_CONFIG["linkedin_auto_modo"], linkedin.ENSAIO)
        self.assertTrue(linkedin.em_ensaio())
        self.assertTrue(linkedin.em_ensaio({"linkedin_auto_ativo": True}))  # Configuração antiga, sem a chave: ensaio
        config_mgr._current_config["linkedin_auto_modo"] = linkedin.VALENDO
        self.assertFalse(linkedin.em_ensaio())

    def test_o_robo_das_verificacoes_roda_no_modo_escolhido(self):
        criados = []

        class RoboFalso:
            def __init__(self, ensaio=False):
                criados.append(ensaio)

            def executar(self, fila, entrando=False):
                pass

        for modo in (linkedin.ENSAIO, linkedin.VALENDO):
            config_mgr._current_config["linkedin_auto_modo"] = modo
            linkedin._rodando.acquire()  # Como o iniciar_se_ligado faz; o _rodar solta
            with mock.patch.object(linkedin, "RoboLinkedIn", RoboFalso):
                linkedin._rodar([])
        self.assertEqual(criados, [True, False])
        self.assertTrue(linkedin._rodando.acquire(blocking=False))
        linkedin._rodando.release()

    def test_campo_nas_configuracoes(self):
        campos = {campo[0]: campo for _, lista in config_mgr.SECOES_CONFIG for campo in lista}
        self.assertEqual(campos["linkedin_auto_modo"][2:], ("escolha", [linkedin.ENSAIO, linkedin.VALENDO]))


class TestRegistroDoEnsaio(Base):
    def test_ensaio_que_chega_ao_botao_nao_envia_e_conta(self):
        vaga_id = self._vaga()
        self._ensaiar(vaga_id, linkedin.ENSAIO_OK)
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual(vaga["decisao"], vagas.INSCRICAO_LINK)  # Continua para você se inscrever
        self.assertFalse(vaga["candidatura_id"])
        self.assertIn("parou, sem enviar", vaga["motivo"])
        self.assertEqual(linkedin.ensaios_seguidos(), 1)
        self.assertEqual(linkedin.candidaturas_hoje(), 1)  # O ensaio conta no limite do dia

    def test_a_vaga_ensaiada_nao_e_ensaiada_de_novo_mas_vale_quando_valendo(self):
        vaga_id = self._vaga()
        self.assertEqual([v["id"] for v in linkedin.vagas_elegiveis(ensaio=True)], [vaga_id])
        self._ensaiar(vaga_id, linkedin.ENSAIO_OK)
        self.assertEqual(linkedin.vagas_elegiveis(ensaio=True), [])
        self.assertEqual([v["id"] for v in linkedin.vagas_elegiveis(ensaio=False)], [vaga_id])

    def test_a_que_ficou_para_voce_nao_volta_em_modo_nenhum(self):
        vaga_id = self._vaga()
        self._ensaiar(vaga_id, PERGUNTA)
        self.assertEqual(linkedin.vagas_elegiveis(ensaio=True), [])
        self.assertEqual(linkedin.vagas_elegiveis(ensaio=False), [])
        self.assertIn("ficou para você", cand_db.obter_vaga_recebida(vaga_id)["motivo"])

    def test_tres_ensaios_seguidos_avisam_uma_vez(self):
        with mock.patch.object(linkedin.notificacoes, "notificar") as avisar:
            for numero in range(1, 5):
                self._ensaiar(self._vaga(numero), linkedin.ENSAIO_OK)
        avisar.assert_called_once()
        self.assertIn("Valendo", avisar.call_args.args[1])
        self.assertEqual(linkedin.ensaios_seguidos(), 4)

    def test_erro_do_robo_zera_a_contagem(self):
        self._ensaiar(self._vaga(1), linkedin.ENSAIO_OK)
        self._ensaiar(self._vaga(2), linkedin.ENSAIO_OK)
        self._ensaiar(self._vaga(3), "não reconheci o próximo passo do formulário")
        self.assertEqual(linkedin.ensaios_seguidos(), 0)

    def test_pergunta_que_so_voce_responde_nao_zera(self):
        self._ensaiar(self._vaga(1), linkedin.ENSAIO_OK)
        self._ensaiar(self._vaga(2), PERGUNTA)
        self._ensaiar(self._vaga(3), "esta vaga não tem candidatura simplificada")
        self.assertEqual(linkedin.ensaios_seguidos(), 1)

    def test_valendo_continua_enviando_como_antes(self):
        vaga_id = self._vaga()
        robo = linkedin.RoboLinkedIn(criar_driver=mock.MagicMock())
        self.assertFalse(robo.ensaio)  # Quem cria o robô direto (os testes da página falsa) continua valendo
        with mock.patch.object(linkedin, "print_log"):
            robo._registrar(cand_db.obter_vaga_recebida(vaga_id), "")
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["decisao"], vagas.ENVIADA)
        self.assertEqual(linkedin.ensaios_seguidos(), 0)


class TestFotografiaNoErroDoRobo(Base):
    def _candidatar(self, falta):
        robo = linkedin.RoboLinkedIn(criar_driver=mock.MagicMock(), ensaio=True)
        robo.driver = mock.MagicMock()
        with mock.patch.object(robo, "_verificar_bloqueio", return_value=False), \
             mock.patch.object(robo, "_preencher_passos", return_value=falta), \
             mock.patch.object(robo, "_desistir_do_formulario") as desistir, \
             mock.patch.object(linkedin.fotografia, "fotografar") as fotografar:
            self.assertEqual(robo.candidatar({"link": "https://www.linkedin.com/jobs/view/400000001", "cargo": "Analista"}), falta)
        desistir.assert_called_once()  # Em todos os casos o formulário é descartado
        return fotografar

    def test_passo_que_o_robo_nao_reconhece_e_fotografado(self):
        fotografar = self._candidatar("não reconheci o próximo passo do formulário")
        fotografar.assert_called_once()
        self.assertEqual(fotografar.call_args.args[1], "linkedin")

    def test_ensaio_bom_e_pergunta_nao_sao_fotografados(self):
        self._candidatar(linkedin.ENSAIO_OK).assert_not_called()
        self._candidatar(PERGUNTA).assert_not_called()


class TestProntidaoDoEnsaio(Base):
    def _item(self):
        return [i for i in prontidao.itens(datetime(2026, 11, 17, 9, 0)) if i[1] == "Candidatura simplificada do LinkedIn"][0]

    def test_em_ensaio_sem_alertas(self):
        situacao, _, detalhe = self._item()
        self.assertEqual(situacao, prontidao.NUNCA)
        self.assertIn("em ensaio", detalhe)
        self.assertIn("Crie um alerta", detalhe)

    def test_em_ensaio_contando(self):
        cand_db.marcar_mensagem_whatsapp("linkedin:alerta-1")
        cand_db.meta_salvar(linkedin.META_ENSAIOS_SEGUIDOS, 1)
        situacao, _, detalhe = self._item()
        self.assertEqual(situacao, prontidao.NUNCA)
        self.assertIn("1 de 3 ensaios seguidos", detalhe)

    def test_passou_nos_ensaios(self):
        cand_db.meta_salvar(linkedin.META_ENSAIOS_SEGUIDOS, 3)
        situacao, _, detalhe = self._item()
        self.assertEqual(situacao, prontidao.PROVADO)
        self.assertIn("Valendo", detalhe)

    def test_valendo_mostra_as_enviadas(self):
        config_mgr._current_config["linkedin_auto_modo"] = linkedin.VALENDO
        situacao, _, detalhe = self._item()
        self.assertEqual(situacao, prontidao.NUNCA)
        self.assertNotIn("em ensaio", detalhe)


if __name__ == "__main__":
    unittest.main()
