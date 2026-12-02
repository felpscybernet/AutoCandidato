"""4.22.0: trocar a conta do LinkedIn da janela do app (pedido do usuário em 16/11/2026). Com uma conta já salva, o Entrar reconhecia o login e
fechava a janela na hora: não havia como trocar. Nada aqui abre o LinkedIn de verdade: o 'Chrome' é falso e a pasta do perfil é temporária."""
import os
import shutil
import tempfile
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.linkedin_automacao as linkedin
import modules.manutencao as manutencao
import modules.post_navegador as post_navegador

PERFIL_CERTO = "https://www.linkedin.com/in/maria-silva-123/"


class SemEspera:
    """Faz o papel do 'parar' do robô sem esperar de verdade os 2 segundos entre as olhadas no endereço."""
    def is_set(self):
        return False

    def wait(self, segundos=None):
        return False


class ChromeFalso:
    """Os endereços pelos quais a janela passa enquanto você entra (um por olhada) e o perfil para onde o /in/me/ leva."""
    def __init__(self, enderecos, perfil=PERFIL_CERTO):
        self.enderecos, self.perfil, self.visitas, self.fechou = list(enderecos), perfil, [], False
        self._atual = ""

    @property
    def current_url(self):
        if self._atual:
            return self._atual
        return self.enderecos.pop(0) if len(self.enderecos) > 1 else self.enderecos[0]

    def get(self, url):
        self.visitas.append(url)
        self._atual = self.perfil if url == linkedin.URL_MEU_PERFIL else ""

    def execute_script(self, *_):
        return ""

    def execute_cdp_cmd(self, *_):
        return {}

    def minimize_window(self):
        pass

    def quit(self):
        self.fechou = True


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.avisos = []
        notificar = mock.patch.object(linkedin.notificacoes, "notificar", side_effect=lambda titulo, texto, **_: self.avisos.append(titulo))
        notificar.start()
        self.addCleanup(notificar.stop)


class TestQualContaEstaNaJanela(Base):
    def test_perfil_do_endereco(self):
        self.assertEqual(linkedin.perfil_do_endereco("https://www.linkedin.com/in/Maria-Silva-123/?trk=x"), "maria-silva-123")
        self.assertEqual(linkedin.perfil_do_endereco("linkedin.com/in/maria-silva-123"), "maria-silva-123")
        self.assertEqual(linkedin.perfil_do_endereco("maria-silva-123"), "maria-silva-123")  # Só o final do endereço também serve
        self.assertEqual(linkedin.perfil_do_endereco("https://www.linkedin.com/in/jos%C3%A9-souza/"), "josé-souza")
        self.assertEqual(linkedin.perfil_do_endereco("https://www.linkedin.com/in/me/"), "")  # O atalho não é um perfil
        self.assertEqual(linkedin.perfil_do_endereco("https://www.linkedin.com/feed/"), "")
        self.assertEqual(linkedin.perfil_do_endereco(""), "")
        self.assertEqual(linkedin.perfil_do_endereco(None), "")

    def test_conta_errada_so_quando_da_para_saber(self):
        self.assertEqual(linkedin.conta_errada(), "")  # Nada anotado
        cand_db.meta_salvar(linkedin.META_CONTA, "conta-nova-456")
        self.assertEqual(linkedin.conta_errada(), "")  # Sem o Endereço do seu LinkedIn: não dá para saber
        config_mgr._current_config["meu_linkedin"] = PERFIL_CERTO
        self.assertEqual(linkedin.conta_errada(), "conta-nova-456")
        cand_db.meta_salvar(linkedin.META_CONTA, "maria-silva-123")
        self.assertEqual(linkedin.conta_errada(), "")


class TestEntrarAnotaAConta(Base):
    def _executar(self, enderecos, perfil=PERFIL_CERTO):
        chrome = ChromeFalso(enderecos, perfil)
        robo = linkedin.RoboLinkedIn(criar_driver=lambda: chrome, parar=SemEspera())
        with mock.patch.object(linkedin, "print_log") as log:
            robo.executar([], entrando=True)
        return chrome, robo, " ".join(str(c.args[0]) for c in log.call_args_list)

    def test_entrar_anota_a_conta_da_janela(self):
        chrome, robo, registrado = self._executar(["https://www.linkedin.com/feed/"])
        self.assertEqual(linkedin.conta_conectada(), "maria-silva-123")
        self.assertIn(linkedin.URL_MEU_PERFIL, chrome.visitas)
        self.assertIn("a janela do app está na conta linkedin.com/in/maria-silva-123", registrado)
        self.assertTrue(chrome.fechou)
        self.assertEqual(self.avisos, [])

    def test_o_codigo_do_linkedin_no_login_nao_para_os_robos(self):
        """Num Chrome novo o LinkedIn manda um código para o e-mail (/checkpoint/challenge): antes, a janela fechava ali e os robôs paravam 48 h."""
        chrome, robo, registrado = self._executar(["https://www.linkedin.com/login", "https://www.linkedin.com/checkpoint/challenge/AgH",
                                                   "https://www.linkedin.com/checkpoint/challenge/AgH", "https://www.linkedin.com/feed/"])
        self.assertFalse(robo.bloqueado)
        self.assertIsNone(linkedin.pausado_ate())
        self.assertIn("O app espera 10 minutos", registrado)
        self.assertEqual(linkedin.conta_conectada(), "maria-silva-123")

    def test_conta_diferente_do_seu_linkedin_avisa(self):
        config_mgr._current_config["meu_linkedin"] = "linkedin.com/in/maria-silva-123"
        self._executar(["https://www.linkedin.com/feed/"], perfil="https://www.linkedin.com/in/conta-nova-456/")
        self.assertEqual(linkedin.conta_errada(), "conta-nova-456")
        self.assertEqual(self.avisos, ["⚠ LinkedIn em outra conta"])

    def test_sem_saber_a_conta_o_login_continua_valendo(self):
        with mock.patch.object(linkedin, "TEMPO_MAX_PAGINA_SEG", 1):  # O /in/me/ não levou a perfil nenhum: não espera os 15 segundos
            chrome, robo, registrado = self._executar(["https://www.linkedin.com/feed/"], perfil="https://www.linkedin.com/in/me/")
        self.assertEqual(linkedin.conta_conectada(), "")
        self.assertIn("conta conectada", registrado)
        self.assertIn("não deu para saber em qual conta", registrado)

    def test_entrar_anota_que_voce_conferiu(self):
        cand_db.meta_salvar(linkedin.META_ENTROU, "")
        self.assertFalse(linkedin.conta_conferida())
        with mock.patch.object(linkedin, "TEMPO_MAX_PAGINA_SEG", 1):
            self._executar(["https://www.linkedin.com/feed/"], perfil="https://www.linkedin.com/in/me/")  # Mesmo sem saber a conta
        self.assertTrue(linkedin.conta_conferida())

    def test_sem_entrando_nao_abre_o_perfil(self):
        chrome = ChromeFalso(["https://www.linkedin.com/feed/"])
        with mock.patch.object(linkedin, "print_log"):
            linkedin.RoboLinkedIn(criar_driver=lambda: chrome, parar=SemEspera()).executar([])
        self.assertNotIn(linkedin.URL_MEU_PERFIL, chrome.visitas)  # A candidatura do dia a dia não passeia pelo LinkedIn


class TestTrocarDeConta(Base):
    def setUp(self):
        super().setUp()
        self.pasta = tempfile.mkdtemp(prefix="linkedin_perfil_")
        self.addCleanup(shutil.rmtree, self.pasta, True)
        self.perfil = os.path.join(self.pasta, "linkedin-profile")
        os.makedirs(os.path.join(self.perfil, "Default"))
        with open(os.path.join(self.perfil, "Default", "Cookies"), "w") as arquivo:
            arquivo.write("login guardado")
        for p in (mock.patch.object(linkedin, "PASTA_PERFIL", self.perfil), mock.patch.object(manutencao, "chrome_preso", return_value=[]),
                  mock.patch.object(linkedin.time, "sleep")):
            p.start()
            self.addCleanup(p.stop)
        cand_db.meta_salvar(linkedin.META_CONTA, "conta-nova-456")

    def test_esquecer_apaga_so_o_perfil_do_app(self):
        with mock.patch.object(linkedin, "print_log"):
            self.assertEqual(linkedin.esquecer_a_conta(), "")
        self.assertFalse(os.path.exists(self.perfil))
        self.assertEqual(os.listdir(self.pasta), [])  # Nem a pasta tirada do lugar sobrou
        self.assertEqual(linkedin.conta_conectada(), "")
        self.assertFalse(linkedin.conta_conferida())  # Até você entrar de novo, o post não sai sozinho

    def test_chrome_do_app_aberto_e_fechado_antes(self):
        with mock.patch.object(manutencao, "chrome_preso", return_value=[4321]), mock.patch.object(manutencao, "_encerrar") as encerrar, \
                mock.patch.object(linkedin, "print_log"):
            self.assertEqual(linkedin.esquecer_a_conta(), "")
        encerrar.assert_called_once_with([4321])  # Só o Chrome com o perfil do LinkedIn do app

    def test_pasta_em_uso_nao_apaga_nada(self):
        with mock.patch.object(linkedin.os, "replace", side_effect=PermissionError("em uso")), mock.patch.object(linkedin, "print_log"):
            motivo = linkedin.esquecer_a_conta()
        self.assertIn("Feche-a e tente de novo", motivo)
        self.assertTrue(os.path.exists(os.path.join(self.perfil, "Default", "Cookies")))
        self.assertEqual(linkedin.conta_conectada(), "conta-nova-456")

    def test_trocar_esquece_e_abre_a_janela_para_entrar(self):
        threads = []
        with mock.patch.object(linkedin.threading, "Thread", side_effect=lambda **k: threads.append(k) or mock.Mock()), \
                mock.patch.object(linkedin, "print_log"):
            self.assertEqual(linkedin.trocar_de_conta(), "")
        self.addCleanup(linkedin._rodando.release)  # A 'janela' falsa nunca abre: a trava fica com o teste
        (thread,) = threads
        self.assertEqual((thread["target"], thread["args"], thread["kwargs"]), (linkedin._rodar, ([],), {"entrando": True}))
        self.assertFalse(os.path.exists(self.perfil))

    def test_com_o_robo_trabalhando_nao_troca(self):
        self.assertTrue(linkedin._rodando.acquire(blocking=False))
        self.addCleanup(linkedin._rodando.release)
        self.assertIn("trabalhando agora", linkedin.trocar_de_conta())
        self.assertTrue(os.path.exists(self.perfil))  # Nada foi apagado

    def test_o_botao_das_configuracoes(self):
        import main_app  # O main_app muda a pasta atual para a do app
        with mock.patch.object(main_app.messagebox, "askyesno", return_value=False) as perguntou, \
                mock.patch.object(linkedin, "trocar_de_conta") as trocar:
            main_app.trocar_conta_do_linkedin()
        trocar.assert_not_called()  # Você disse não: nada muda
        self.assertIn("linkedin.com/in/conta-nova-456", perguntou.call_args.args[1])  # Mostra em qual conta a janela está
        with mock.patch.object(main_app.messagebox, "askyesno", return_value=True), mock.patch.object(linkedin, "trocar_de_conta", return_value=""), \
                mock.patch.object(main_app.messagebox, "showinfo") as avisou:
            main_app.trocar_conta_do_linkedin()
        self.assertIn("10 minutos", avisou.call_args.args[1])


class TestSemContaConferidaOPostSozinhoEspera(Base):
    """Na 4.22.0 a trava só valia com a conta anotada e o Endereço do seu LinkedIn preenchido: quem abrisse a 4.22.0 sem trocar a conta teria o
    post do dia publicado de novo na outra conta."""
    def setUp(self):
        super().setUp()
        cand_db.meta_salvar(linkedin.META_ENTROU, "")  # O ambiente de teste começa como quem já entrou pelo app

    def test_o_post_sozinho_espera_voce_conferir(self):
        criar = mock.Mock()
        situacao, motivo = post_navegador.publicar("Post de teste", clicar=True, criar_robo=criar)
        criar.assert_not_called()
        self.assertEqual(situacao, post_navegador.NAO)
        self.assertIn("Trocar de conta", motivo)
        self.assertTrue(post_navegador.precisa_de_voce(motivo))  # Um aviso no dia, sem ficar tentando

    def test_o_post_em_que_voce_clica_continua_livre(self):
        criar = mock.Mock(return_value=mock.Mock(publicar=mock.Mock(return_value=(post_navegador.PUBLICADO, ""))))
        with mock.patch.object(post_navegador, "print_log"):
            self.assertEqual(post_navegador.publicar("Post de teste", clicar=False, criar_robo=criar)[0], post_navegador.PUBLICADO)

    def test_a_candidatura_sozinha_tambem_espera(self):
        config_mgr._current_config["linkedin_auto_ativo"] = True
        with mock.patch.object(linkedin, "vagas_elegiveis") as fila:
            self.assertFalse(linkedin.iniciar_se_ligado(datetime(2026, 11, 17, 10, 0)))
        fila.assert_not_called()

    def test_a_prontidao_avisa(self):
        import modules.prontidao as prontidao
        situacao, _, detalhe = [i for i in prontidao.itens(datetime(2026, 11, 17, 9, 0)) if i[1] == "Post do LinkedIn"][0]
        self.assertIn("o post não sai sozinho até lá", detalhe)


class TestContaErradaTravaOsRobos(Base):
    def setUp(self):
        super().setUp()
        config_mgr._current_config["meu_linkedin"] = PERFIL_CERTO
        cand_db.meta_salvar(linkedin.META_CONTA, "conta-nova-456")

    def test_o_post_nao_sai_na_conta_errada(self):
        criar = mock.Mock()
        situacao, motivo = post_navegador.publicar("Post de teste", clicar=True, criar_robo=criar)
        criar.assert_not_called()  # Nem abre o Chrome
        self.assertEqual(situacao, post_navegador.NAO)
        self.assertIn("linkedin.com/in/conta-nova-456", motivo)
        self.assertTrue(post_navegador.precisa_de_voce(motivo))  # Tentar de novo sozinho não resolve

    def test_a_candidatura_nao_sai_na_conta_errada(self):
        config_mgr._current_config["linkedin_auto_ativo"] = True
        with mock.patch.object(linkedin, "vagas_elegiveis") as fila:
            self.assertFalse(linkedin.iniciar_se_ligado(datetime(2026, 11, 17, 10, 0)))
        fila.assert_not_called()

    def test_na_conta_certa_segue(self):
        cand_db.meta_salvar(linkedin.META_CONTA, "maria-silva-123")
        criar = mock.Mock(return_value=mock.Mock(publicar=mock.Mock(return_value=(post_navegador.PUBLICADO, ""))))
        with mock.patch.object(post_navegador, "print_log"):
            self.assertEqual(post_navegador.publicar("Post de teste", clicar=True, criar_robo=criar)[0], post_navegador.PUBLICADO)


if __name__ == "__main__":
    unittest.main()
