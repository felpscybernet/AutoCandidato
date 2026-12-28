"""Lote 5.0.48: pareamento do celular por QR Code. Tudo local."""
import http.client
import re
import unittest

from test_servidor_mobile import _Pagina

import modules.servidor_mobile as servidor


class TestPareamento(_Pagina):
    def abrir(self, caminho, host=None, cookie=""):
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        conexao.request("GET", caminho, headers=({"Host": host} if host else {}) | ({"Cookie": cookie} if cookie else {}))
        resposta = conexao.getresponse()
        corpo = resposta.read().decode("utf-8")
        conexao.close()
        return resposta.status, corpo, resposta.getheader("Set-Cookie") or ""

    def test_link_do_qr_tem_endereco_e_codigo(self):
        self.assertEqual(servidor.link_de_pareamento(), f"{self.endereco}/parear?c={self.codigo}")

    def test_qr_e_um_png(self):
        self.assertTrue(servidor.qr_png(servidor.link_de_pareamento()).startswith(b"\x89PNG"))

    def test_codigo_certo_entra_e_oferece_abrir_no_app(self):
        status, pagina, cookie = self.abrir(f"/parear?c={self.codigo}", host="192.168.0.10:8765")
        self.assertEqual(status, 200)
        self.assertIn(servidor.COOKIE + "=", cookie)
        self.assertIn(f"autocandidato://parear?u=http://192.168.0.10:8765&c={self.codigo}", pagina)
        # Com o cookie, a página principal já mostra o controle
        _, principal, _ = self.abrir("/", cookie=cookie.split(";")[0])
        self.assertIn('<div id="entrar" hidden>', principal)

    def test_codigo_errado_nao_entra(self):
        status, pagina, cookie = self.abrir("/parear?c=000000x")
        self.assertEqual((status, cookie), (401, ""))
        self.assertNotIn("autocandidato://", pagina)

    def test_host_estranho_nao_vira_link(self):
        _, pagina, _ = self.abrir(f"/parear?c={self.codigo}", host='x"><script>')
        self.assertNotIn("autocandidato://", pagina)

    def test_app_android_tem_o_link_de_pareamento(self):
        import glob
        import os
        pasta = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "android", "src", "br", "autocandidato", "celular")
        fonte = "".join(open(arquivo, encoding="utf-8").read() for arquivo in sorted(glob.glob(os.path.join(pasta, "*.java"))))  # Desde a 5.0.54 o app tem várias classes
        self.assertIn("redeLocal", fonte)
        self.assertIn('"/parear?c="', fonte)


if __name__ == "__main__":
    unittest.main()
