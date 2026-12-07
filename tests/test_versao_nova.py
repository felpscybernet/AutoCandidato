"""Versão nova: compara os números (5.0.10 é mais nova que 5.0.9) e fica quieto sem internet. No Atualizar agora, só baixa o instalador
publicado com a versão, confere o SHA-256, espera o app fechar, instala sem perguntar e abre de novo; ao abrir, diz se a versão entrou."""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.versao_nova as versao_nova

SHA = "ab" * 32
INSTALADOR = {"nome": "AutoCandidato-Setup-9.9.9.exe", "sha256": SHA,
              "url": "https://github.com/felpscybernet/AutoCandidato/releases/download/v9.9.9/AutoCandidato-Setup-9.9.9.exe"}
NOVA = {"versao": "9.9.9", "instalador": INSTALADOR}


def _github(tag, arquivos=()):
    def abrir(pedido, timeout):
        return io.BytesIO(json.dumps({"tag_name": tag, "html_url": versao_nova.PAGINA, "assets": list(arquivos)}).encode())
    return abrir

def _arquivo(nome, digest=f"sha256:{SHA}"):
    return {"name": nome, "browser_download_url": f"{versao_nova.DOWNLOADS}v9.9.9/{nome}", "digest": digest, "size": 10}


class TestVersaoNova(unittest.TestCase):
    def test_compara_os_numeros_e_nao_o_texto(self):
        self.assertTrue(versao_nova.mais_nova("5.0.9", "v5.0.10"))
        self.assertTrue(versao_nova.mais_nova("5.0.0", "v5.1.0"))
        self.assertFalse(versao_nova.mais_nova("5.0.0", "v5.0.0"))
        self.assertFalse(versao_nova.mais_nova("5.0.10", "5.0.9"))

    def test_avisa_so_quando_o_github_tem_uma_mais_nova(self):
        self.assertEqual(versao_nova.conferir("5.0.0", abrir=_github("v5.0.1"))["versao"], "5.0.1")
        self.assertIsNone(versao_nova.conferir("5.0.1", abrir=_github("v5.0.1")))

    def test_sem_internet_fica_quieto(self):
        def sem_rede(pedido, timeout):
            raise OSError("sem rede")
        self.assertIsNone(versao_nova.conferir("5.0.0", abrir=sem_rede))

    def test_pergunta_so_a_ultima_versao_publicada(self):
        pedidos = []

        def abrir(pedido, timeout):
            pedidos.append(pedido)
            return _github("v5.0.0")(pedido, timeout)
        versao_nova.conferir("5.0.0", abrir=abrir)
        self.assertEqual(pedidos[0].full_url, versao_nova.ENDERECO)
        self.assertEqual(pedidos[0].get_method(), "GET")

    def test_o_instalador_e_o_desta_versao_com_o_sha256_do_github(self):
        nova = versao_nova.conferir("5.0.0", abrir=_github("v9.9.9", [_arquivo("notas.txt"), _arquivo("AutoCandidato-Setup-9.9.9.exe")]))
        self.assertEqual(nova, NOVA)
        for arquivos in ([_arquivo("AutoCandidato-Setup-9.9.8.exe")],  # O de outra versão
                         [_arquivo("AutoCandidato-Setup-9.9.9.exe", digest=None)],  # Sem a conferência do GitHub
                         [_arquivo("AutoCandidato-Setup-9.9.9.exe", digest="md5:abc")], []):
            with self.subTest(arquivos=arquivos):
                nova = versao_nova.conferir("5.0.0", abrir=_github("v9.9.9", arquivos))
                self.assertEqual(nova, {"versao": "9.9.9", "instalador": None})  # O aviso manda baixar pela página
        nova = versao_nova.conferir("5.0.0", abrir=_github("v9.9.9/../../x", [_arquivo("AutoCandidato-Setup-9.9.9/../../x.exe")]))
        self.assertIsNone(nova["instalador"])  # A versão vira nome de arquivo: só números

    def test_baixa_e_confere_o_sha256(self):
        conteudo = b"instalador" * 300000  # Mais de um bloco de 1 MB

        def abrir(pedido, timeout):
            self.assertEqual(pedido.full_url, INSTALADOR["url"])
            return io.BytesIO(conteudo)
        with tempfile.TemporaryDirectory() as pasta:
            certo = dict(INSTALADOR, sha256=hashlib.sha256(conteudo).hexdigest())
            caminho = versao_nova.baixar(certo, pasta, abrir=abrir)
            self.assertEqual(caminho, os.path.join(pasta, "AutoCandidato-Setup-9.9.9.exe"))
            with open(caminho, "rb") as arquivo:
                self.assertEqual(arquivo.read(), conteudo)
            with self.assertRaises(ValueError):  # Veio diferente do publicado: apaga e não instala
                versao_nova.baixar(INSTALADOR, pasta, abrir=abrir)
            self.assertEqual(os.listdir(pasta), [])

    def test_a_anotacao_da_atualizacao_vale_uma_vez(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertIsNone(versao_nova.ler_pendente(pasta))
            versao_nova.anotar_pendente(pasta, "9.9.9", "5.0.23")
            self.assertEqual(versao_nova.ler_pendente(pasta), {"versao": "9.9.9", "de": "5.0.23"})
            self.assertIsNone(versao_nova.ler_pendente(pasta))  # Lida uma vez, apagada
            with open(os.path.join(pasta, versao_nova.ARQUIVO_PENDENTE), "w", encoding="utf-8") as arquivo:
                arquivo.write("{quebrado")
            self.assertIsNone(versao_nova.ler_pendente(pasta))
            self.assertEqual(os.listdir(pasta), [])


@unittest.skipUnless(sys.platform == "win32", "a instalação roda pelo PowerShell do Windows")
class TestInstalarEReabrir(unittest.TestCase):
    """Um app falso (o pythonw de um ambiente virtual, que anota cada vez que abre) e um instalador falso (um .cmd que anota o que recebeu),
    numa pasta com espaço, apóstrofo e acento no nome, como a pasta de usuário de alguém chamado D'Ávila."""

    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory(prefix="Atualização d'Ávila ", ignore_cleanup_errors=True)
        app = os.path.join(cls.pasta.name, "app")
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", app], check=True)
        cls.exe = os.path.join(app, "Scripts", "pythonw.exe")
        cls.ordem = os.path.join(cls.pasta.name, "ordem.txt")
        with open(os.path.join(app, "Lib", "site-packages", "sitecustomize.py"), "w", encoding="utf-8") as arquivo:
            arquivo.write(f"open({cls.ordem!r}, 'a', encoding='utf-8').write('abriu\\n')\n")

    @classmethod
    def tearDownClass(cls):
        cls.pasta.cleanup()

    def setUp(self):
        with contextlib.suppress(FileNotFoundError):
            os.remove(self.ordem)
        self.instalador = os.path.join(self.pasta.name, "AutoCandidato-Setup-9.9.9.cmd")
        with open(self.instalador, "w", encoding="ascii") as arquivo:
            arquivo.write('@echo instalou %*>>"%~dp0ordem.txt"\n')

    def _abrir_app(self, segundos):
        return subprocess.Popen([self.exe, "-c", f"import time; time.sleep({segundos}); "
                                                 f"open({self.ordem!r}, 'a', encoding='utf-8').write('fechou\\n')"])

    def _linhas(self, quantas, limite=30):
        fim, linhas = time.monotonic() + limite, []
        while time.monotonic() < fim:
            with contextlib.suppress(FileNotFoundError):
                with open(self.ordem, encoding="utf-8", errors="replace") as arquivo:
                    linhas = [linha.strip() for linha in arquivo if linha.strip()]
            if len(linhas) >= quantas:
                break
            time.sleep(0.2)
        return linhas

    def test_espera_o_app_fechar_instala_e_abre_de_novo(self):
        app = self._abrir_app(4)
        self.assertEqual(self._linhas(1), ["abriu"])
        versao_nova.instalar_e_reabrir(self.instalador, exe=self.exe).wait(timeout=120)
        self.assertEqual(self._linhas(4), ["abriu", "fechou", "instalou /VERYSILENT /SUPPRESSMSGBOXES /NORESTART", "abriu"])
        self.assertFalse(os.path.exists(self.instalador))
        app.wait(timeout=10)

    def test_se_o_app_nao_fecha_a_tempo_nao_instala_nem_abre_outro(self):
        app = self._abrir_app(10)
        self.assertEqual(self._linhas(1), ["abriu"])
        versao_nova.instalar_e_reabrir(self.instalador, exe=self.exe, espera_seg=1).wait(timeout=60)
        self.assertFalse(os.path.exists(self.instalador))
        app.wait(timeout=30)
        self.assertEqual(self._linhas(2), ["abriu", "fechou"])


class TestAtualizarAgoraNoApp(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        pasta = os.getcwd()
        import main_app  # O main_app muda a pasta atual para a do app
        os.chdir(pasta)
        self.app = main_app
        self.app._atualizando = False
        self.root = mock.MagicMock()
        self.pasta = tempfile.TemporaryDirectory()
        for patch in (mock.patch.object(main_app, "BASE_DIR", self.pasta.name), mock.patch.object(main_app.utils, "print_log"),
                      mock.patch.object(main_app.utils, "executar_em_thread", side_effect=lambda funcao, *args: funcao(*args))):
            patch.start()
        self.toast = mock.patch.object(main_app.tema, "mostrar_toast").start()

    def tearDown(self):
        mock.patch.stopall()
        self.app._atualizando = False
        self.pasta.cleanup()
        self.ambiente.encerrar()

    def test_o_aviso_tem_o_botao_atualizar_agora(self):
        self.root.winfo_viewable.return_value = 0  # Escondido no ícone ao lado do relógio
        with mock.patch.object(self.app.bandeja, "avisar") as avisar:
            self.app._mostrar_versao_nova(self.root, NOVA)
        avisar.assert_called_once()
        _, titulo, _, _, acao, texto_acao, duracao = self.toast.call_args[0]
        self.assertEqual((titulo, texto_acao), ("⬆ Versão 9.9.9 disponível", "Atualizar agora"))
        self.assertGreaterEqual(duracao, 20 * 3600 * 1000)  # Fica até a conferência do dia seguinte
        self.root.winfo_viewable.return_value = 1
        with mock.patch.object(self.app.bandeja, "avisar") as avisar:
            self.app._mostrar_versao_nova(self.root, {"versao": "9.9.9", "instalador": None})
        avisar.assert_not_called()
        self.assertEqual(self.toast.call_args[0][4:6], (self.app.versao_nova.abrir_pagina, "Baixar"))

    def test_atualizar_agora_baixa_anota_e_fecha(self):
        with mock.patch.object(self.app.versao_nova, "baixar", return_value="C:/temp/AutoCandidato-Setup-9.9.9.exe") as baixar, \
                mock.patch.object(self.app.versao_nova, "instalar_e_reabrir") as instalar, \
                mock.patch.object(self.app, "_fechar_quando_a_fila_acabar") as fechar:
            self.app._atualizar_agora(self.root, NOVA)
            self.app._atualizar_agora(self.root, NOVA)  # O segundo clique não baixa de novo
        baixar.assert_called_once_with(INSTALADOR)
        instalar.assert_called_once_with("C:/temp/AutoCandidato-Setup-9.9.9.exe")
        self.root.withdraw.assert_called_once()
        fechar.assert_called_once()
        self.assertEqual(versao_nova.ler_pendente(self.pasta.name), {"versao": "9.9.9", "de": self.app.APP_VERSAO})

    def test_se_nao_der_para_baixar_o_app_continua_aberto(self):
        with mock.patch.object(self.app.versao_nova, "baixar", side_effect=ValueError("o arquivo baixado não é igual ao publicado")), \
                mock.patch.object(self.app.versao_nova, "instalar_e_reabrir") as instalar, \
                mock.patch.object(self.app, "_fechar_quando_a_fila_acabar") as fechar:
            self.app._atualizar_agora(self.root, NOVA)
        instalar.assert_not_called()
        fechar.assert_not_called()
        self.assertEqual(self.toast.call_args[0][1], "⚠ Não deu para atualizar agora")
        self.assertIsNone(versao_nova.ler_pendente(self.pasta.name))
        self.assertFalse(self.app._atualizando)  # Dá para tentar de novo

    def test_ao_abrir_de_novo_diz_se_a_versao_nova_entrou(self):
        versao_nova.anotar_pendente(self.pasta.name, self.app.APP_VERSAO, "5.0.22")
        self.app._conferir_atualizacao(self.root)
        self.assertEqual(self.toast.call_args[0][1], f"✅ Atualizado para a versão {self.app.APP_VERSAO}")
        versao_nova.anotar_pendente(self.pasta.name, "99.0.0", self.app.APP_VERSAO)
        self.app._conferir_atualizacao(self.root)
        self.assertEqual(self.toast.call_args[0][1], "⚠ A atualização não foi instalada")
        self.toast.reset_mock()
        self.app._conferir_atualizacao(self.root)  # Sem anotação: nada a dizer
        self.toast.assert_not_called()

    def test_o_ajudante_espera_mais_que_a_fila_do_whatsapp(self):
        self.assertGreater(versao_nova.ESPERA_PELO_APP_SEG, self.app.ESPERA_MAXIMA_DA_FILA_SEG + 5 * 60)


if __name__ == "__main__":
    unittest.main()
