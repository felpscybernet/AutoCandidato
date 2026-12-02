"""4.21.0: a página do celular no Wi-Fi de casa. Nos testes ela escuta só no próprio PC (127.0.0.1), a leitura das vagas é falsa e nada
sai do computador."""
import base64
import http.client
import json
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.servidor_mobile as servidor


class _Pagina(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.lidas = []

        def processar(texto, imagem_b64, mime_type):
            self.lidas.append((texto, imagem_b64, mime_type))
            return [{"cargo": "Repositor", "empresa": "Mercado Bom", "decisao": "Enviada", "motivo": "Currículo enviado por e-mail."}]
        self.endereco, self.codigo = servidor.ligar(processar=processar, ip="127.0.0.1", porta=0)
        self.addCleanup(servidor.desligar)
        self.porta = int(self.endereco.rsplit(":", 1)[1])

    def pedir(self, metodo, caminho, corpo=None, cookie="", cabecalho=True):
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        cabecalhos = {"Content-Type": "application/json"}
        if cabecalho:
            cabecalhos[servidor.CABECALHO] = "1"
        if cookie:
            cabecalhos["Cookie"] = cookie
        dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
        conexao.request(metodo, caminho, body=dados, headers=cabecalhos)
        resposta = conexao.getresponse()
        conteudo = resposta.read().decode("utf-8")
        conexao.close()
        return resposta.status, conteudo, resposta.getheader("Set-Cookie") or ""

    def entrar(self):
        status, _, cookie = self.pedir("POST", "/entrar", {"codigo": self.codigo})
        self.assertEqual(status, 200)
        return cookie.split(";")[0]


class TestEntrarComOCodigo(_Pagina):
    def test_sem_codigo_a_pagina_pede_o_codigo(self):
        status, pagina, _ = self.pedir("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn('<div id="vaga" hidden>', pagina)
        self.assertIn('<div id="entrar">', pagina)

    def test_codigo_certo_da_um_cookie_que_so_a_pagina_usa(self):
        status, _, cookie = self.pedir("POST", "/entrar", {"codigo": self.codigo})
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        status, pagina, _ = self.pedir("GET", "/", cookie=cookie.split(";")[0])
        self.assertIn('<div id="entrar" hidden>', pagina)
        valor = cookie.split(";")[0].split("=", 1)[1]
        self.assertNotIn(valor, cand_db.meta_obter(servidor.CHAVE_SESSOES))  # O app guarda só a impressão do cookie

    def test_cinco_erros_travam_ate_o_codigo_certo(self):
        for _ in range(servidor.TENTATIVAS - 1):
            status, conteudo, _ = self.pedir("POST", "/entrar", {"codigo": "000000" if self.codigo != "000000" else "111111"})
            self.assertEqual(status, 401)
            self.assertIn("código errado", conteudo)
        status, conteudo, _ = self.pedir("POST", "/entrar", {"codigo": "x"})
        self.assertIn("muitas tentativas", conteudo)
        status, conteudo, _ = self.pedir("POST", "/entrar", {"codigo": self.codigo})  # Nem o certo passa enquanto está travado
        self.assertEqual(status, 401)
        self.assertIn("muitas tentativas", conteudo)

    def test_codigo_com_acento_nao_quebra(self):
        status, conteudo, _ = self.pedir("POST", "/entrar", {"codigo": "çãõ"})
        self.assertEqual(status, 401)

    def test_o_codigo_e_o_cookie_continuam_depois_de_reabrir(self):
        cookie = self.entrar()
        servidor.desligar()
        self.endereco, codigo = servidor.ligar(processar=lambda *a: [], ip="127.0.0.1", porta=0)
        self.porta = int(self.endereco.rsplit(":", 1)[1])
        self.assertEqual(codigo, self.codigo)
        status, pagina, _ = self.pedir("GET", "/", cookie=cookie)
        self.assertIn('<div id="entrar" hidden>', pagina)

    def test_trocar_o_codigo_desconecta_os_celulares(self):
        cookie = self.entrar()
        novo = servidor.trocar_codigo()
        self.assertEqual(servidor.codigo(), novo)
        status, _, _ = self.pedir("POST", "/vaga", {"texto": "Vaga de repositor"}, cookie=cookie)
        self.assertEqual(status, 401)


class TestMandarAVaga(_Pagina):
    def test_texto_da_vaga_vai_para_a_leitura(self):
        cookie = self.entrar()
        status, conteudo, _ = self.pedir("POST", "/vaga", {"texto": "Vaga de repositor: currículo para rh@mercadobom.test"}, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(self.lidas, [("Vaga de repositor: currículo para rh@mercadobom.test", None, None)])
        self.assertIn("Repositor — Mercado Bom: Enviada", json.loads(conteudo)["resumo"])

    def test_foto_do_cartaz(self):
        cookie = self.entrar()
        foto = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8foto-falsa").decode("ascii")
        status, _, _ = self.pedir("POST", "/vaga", {"texto": "", "foto": foto}, cookie=cookie)
        self.assertEqual(status, 200)
        texto, imagem_b64, mime_type = self.lidas[0]
        self.assertEqual((texto, base64.b64decode(imagem_b64), mime_type), ("", b"\xff\xd8foto-falsa", "image/jpeg"))

    def test_sem_cookie_nao_manda(self):
        status, _, _ = self.pedir("POST", "/vaga", {"texto": "Vaga de repositor"})
        self.assertEqual(status, 401)
        self.assertEqual(self.lidas, [])

    def test_site_de_fora_nao_consegue_mandar_por_voce(self):
        cookie = self.entrar()
        status, _, _ = self.pedir("POST", "/vaga", {"texto": "Vaga de repositor"}, cookie=cookie, cabecalho=False)
        self.assertEqual(status, 403)
        self.assertEqual(self.lidas, [])

    def test_aparelho_de_fora_da_rede_de_casa_e_recusado(self):
        with mock.patch.object(servidor, "_da_rede_de_casa", return_value=False):
            status, _, _ = self.pedir("GET", "/")
        self.assertEqual(status, 403)

    def test_vazio_e_foto_estranha_viram_motivo(self):
        cookie = self.entrar()
        status, conteudo, _ = self.pedir("POST", "/vaga", {"texto": "  "}, cookie=cookie)
        self.assertEqual(status, 400)
        self.assertIn("Mande o texto ou a foto", conteudo)
        status, conteudo, _ = self.pedir("POST", "/vaga", {"foto": "data:text/html;base64,PGI+"}, cookie=cookie)
        self.assertEqual(status, 400)
        self.assertEqual(self.lidas, [])

    def test_limite_de_vagas_por_hora(self):
        cookie = self.entrar()
        with mock.patch.object(servidor, "VAGAS_POR_HORA", 2):
            respostas = [self.pedir("POST", "/vaga", {"texto": f"Vaga {n} de repositor"}, cookie=cookie)[0] for n in range(3)]
        self.assertEqual(respostas, [200, 200, 429])

    def test_erro_na_leitura_nao_derruba_a_pagina(self):
        cookie = self.entrar()
        with mock.patch.dict(servidor._estado, processar=mock.Mock(side_effect=RuntimeError("banco ocupado"))):
            status, conteudo, _ = self.pedir("POST", "/vaga", {"texto": "Vaga de repositor"}, cookie=cookie)
        self.assertEqual(status, 500)
        self.assertEqual(self.pedir("GET", "/")[0], 200)  # Continua de pé

    def test_caminho_que_nao_existe(self):
        self.assertEqual(self.pedir("GET", "/config.json")[0], 404)
        self.assertEqual(self.pedir("POST", "/apagar", {"x": 1}, cookie=self.entrar())[0], 404)


class TestRegrasSemRede(unittest.TestCase):
    def test_redes_de_casa(self):
        for ip in ("192.168.0.10", "10.0.0.5", "172.20.1.2", "127.0.0.1"):
            self.assertTrue(servidor._da_rede_de_casa(ip), ip)
        for ip in ("8.8.8.8", "169.254.10.10", "não é ip"):
            self.assertFalse(servidor._da_rede_de_casa(ip), ip)

    def test_resumo(self):
        self.assertIn("Não achei vaga", servidor.resumo([]))
        self.assertTrue(servidor.resumo([{"cargo": "Caixa", "decisao": "Aguardando você", "motivo": "confira"}]).startswith("✅ 1 vaga(s)"))

    def test_ler_vaga_limites(self):
        with self.assertRaisesRegex(ValueError, "20 mil"):
            servidor.ler_vaga({"texto": "x" * (servidor.MAX_TEXTO + 1)})
        with self.assertRaisesRegex(ValueError, "8 MB"):
            servidor.ler_vaga({"foto": "data:image/png;base64," + "A" * (servidor.MAX_FOTO * 4 // 3 + 8)})


class TestJanelaDaPaginaDoCelular(unittest.TestCase):
    """Ferramentas > Página do celular: liga, mostra o endereço e o código, troca o código e desliga (no próprio PC, nos testes)."""
    def setUp(self):
        import tkinter
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.addCleanup(servidor.desligar)
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def test_ligar_trocar_e_desligar(self):
        import modules.central_gui as central_gui
        refs = central_gui.abrir_pagina_do_celular(self.root)
        self.assertEqual(refs["endereco"].cget("text"), "Desligada")
        refs["alternar"]()
        self.assertTrue(servidor.ligada())
        self.assertTrue(servidor.endereco().startswith("http://127.0.0.1:"))  # Nos testes, só no próprio PC
        self.assertIn(f"Código: {servidor.codigo()}", refs["endereco"].cget("text"))
        antigo = servidor.codigo()
        refs["trocar"]()
        self.assertIn("Código novo", refs["situacao"].cget("text"))
        self.assertEqual(cand_db.meta_obter(servidor.CHAVE_CODIGO), servidor.codigo())
        if antigo == servidor.codigo():  # Um em um milhão: o sorteio repetiu
            self.assertTrue(servidor.codigo().isdigit())
        refs["alternar"]()
        self.assertFalse(servidor.ligada())
        self.assertEqual(refs["endereco"].cget("text"), "Desligada")

    def test_estado_do_motor_mostra_o_endereco(self):
        import modules.motor as motor
        servidor.ligar(processar=lambda *a: [], ip="127.0.0.1", porta=0)
        self.assertTrue(any(linha.startswith("Celular: http://127.0.0.1:") for linha in motor.linhas()))

    def test_sem_rede_de_casa_explica(self):
        import modules.central_gui as central_gui
        with mock.patch.object(servidor, "ip_da_rede", return_value=None):
            refs = central_gui.abrir_pagina_do_celular(self.root)
            refs["alternar"]()
        self.assertFalse(servidor.ligada())
        self.assertIn("rede de casa", refs["situacao"].cget("text"))


if __name__ == "__main__":
    unittest.main()
