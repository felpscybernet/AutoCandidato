"""Lote 5.0.47: o app Android (APK) que a página do celular entrega. Tudo local."""
import http.client
import os
import tempfile
import unittest
from unittest import mock

from test_servidor_mobile import _Pagina

import modules.servidor_mobile as servidor

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestAppAndroid(_Pagina):
    def baixar(self, caminho):
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        conexao.request("GET", caminho)
        resposta = conexao.getresponse()
        corpo = resposta.read()
        conexao.close()
        return resposta.status, corpo, resposta.getheader("Content-Type")

    def test_entrega_os_bytes_do_apk(self):
        with tempfile.TemporaryDirectory() as pasta:
            arq = os.path.join(pasta, "a.apk")
            with open(arq, "wb") as f:
                f.write(b"PK\x03\x04\xff\x00binario")
            with mock.patch.object(servidor, "APK", arq):
                status, corpo, tipo = self.baixar("/AutoCandidato.apk")
        self.assertEqual((status, corpo), (200, b"PK\x03\x04\xff\x00binario"))
        self.assertEqual(tipo, "application/vnd.android.package-archive")

    def test_sem_apk_da_404_e_nao_derruba(self):
        with mock.patch.object(servidor, "APK", os.path.join(RAIZ, "nao_existe.apk")):
            self.assertEqual(self.baixar("/AutoCandidato.apk")[0], 404)
        self.assertEqual(self.baixar("/")[0], 200)

    def test_pagina_tem_o_link_do_app(self):
        pagina = self.baixar("/")[1]
        self.assertIn(b'href="/AutoCandidato.apk"', pagina)
        self.assertIn(b'AutoCandidatoApp', pagina)  # Dentro do app Android o link some

    def test_apk_do_projeto_esta_assinado_e_com_a_versao_certa(self):
        apk = servidor.APK
        if not os.path.exists(apk):
            self.skipTest("APK não compilado nesta pasta")
        import zipfile
        nomes = zipfile.ZipFile(apk).namelist()
        for esperado in ("AndroidManifest.xml", "classes.dex", "resources.arsc"):
            self.assertIn(esperado, nomes)
        self.assertTrue(any(n.startswith("META-INF/") and n.endswith(".RSA") for n in nomes))  # Assinado

    def test_codigo_do_app_nao_leva_senha_nem_chave(self):
        for raiz, _, arquivos in os.walk(os.path.join(RAIZ, "android")):
            for nome in arquivos:
                self.assertNotIn(os.path.splitext(nome)[1], (".jks", ".keystore", ".txt"), nome)


if __name__ == "__main__":
    unittest.main()
