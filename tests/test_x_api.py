"""API oficial do X: login OAuth 2.0 com PKCE e sem segredo, renovação que troca o token de renovação, publicação e as explicações dos erros."""
import base64
import hashlib
import threading
import unittest
import urllib.request
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from apoio import AmbienteDeTeste

import modules.config_manager as config_mgr
import modules.profile_manager as profile_mgr
import modules.x_api as x_api


class CofreFalso:
    def __init__(self):
        self.guardado = {}

    def get_password(self, servico, nome):
        return self.guardado.get((servico, nome))

    def set_password(self, servico, nome, valor):
        self.guardado[(servico, nome)] = valor

    def delete_password(self, servico, nome):
        del self.guardado[(servico, nome)]


class Resposta:
    def __init__(self, status, corpo=None):
        self.status_code, self._corpo, self.text = status, corpo, str(corpo or "")

    def json(self):
        if self._corpo is None:
            raise ValueError("sem JSON")
        return self._corpo


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.cofre = CofreFalso()
        cofre = mock.patch.object(profile_mgr, "keyring", self.cofre)
        cofre.start()
        self.addCleanup(cofre.stop)
        config_mgr._current_config["x_client_id"] = "cliente-x"
        x_api._acesso.update(token="", expira=0.0)
        self.addCleanup(x_api._acesso.update, token="", expira=0.0)

    def _conectado(self, renovacao="renova-1"):
        self.cofre.set_password(x_api.SERVICO_NO_COFRE, "renovacao", renovacao)

    def _x(self, post=None, token=None):
        """requests.post falso: o endereço de token devolve `token` e o de posts devolve `post`. Guarda os pedidos."""
        pedidos = []

        def responder(url, **kwargs):
            pedidos.append((url, kwargs))
            resposta = token if url == x_api.URL_TOKEN else post
            if isinstance(resposta, Exception):
                raise resposta
            return resposta
        return mock.patch.object(x_api.requests, "post", side_effect=responder), pedidos


class TestConectar(Base):
    def test_login_com_pkce_sem_segredo_guarda_so_a_renovacao(self):
        abertos = []

        def navegador(url):
            abertos.append(url)
            estado = parse_qs(urlsplit(url).query)["state"][0]
            threading.Thread(target=lambda: urllib.request.urlopen(f"{x_api.ENDERECO_DE_RETORNO}?state={estado}&code=codigo-1", timeout=10).read(),
                             daemon=True).start()
        falso, pedidos = self._x(token=Resposta(200, {"access_token": "acesso-1", "refresh_token": "renova-1", "expires_in": 7200}))
        with falso:
            x_api.conectar(abrir=navegador, tempo_max=15)
        endereco = urlsplit(abertos[0])
        consulta = parse_qs(endereco.query)
        self.assertEqual(f"{endereco.scheme}://{endereco.netloc}{endereco.path}", x_api.URL_AUTORIZACAO)
        self.assertEqual(consulta["scope"], ["tweet.read tweet.write users.read offline.access"])
        self.assertNotIn("+", endereco.query)  # Escopos separados por %20
        self.assertEqual((consulta["client_id"], consulta["redirect_uri"], consulta["code_challenge_method"]),
                         (["cliente-x"], [x_api.ENDERECO_DE_RETORNO], ["S256"]))
        dados = pedidos[0][1]["data"]
        self.assertEqual((dados["code"], dados["grant_type"], dados["client_id"]), ("codigo-1", "authorization_code", "cliente-x"))
        self.assertNotIn("client_secret", dados)
        desafio = base64.urlsafe_b64encode(hashlib.sha256(dados["code_verifier"].encode()).digest()).rstrip(b"=").decode()
        self.assertEqual(consulta["code_challenge"], [desafio])
        self.assertEqual(self.cofre.guardado, {(x_api.SERVICO_NO_COFRE, "renovacao"): "renova-1"})
        self.assertTrue(x_api.conectado())

    def test_sem_client_id_explica_o_que_falta(self):
        config_mgr._current_config["x_client_id"] = " "
        with self.assertRaisesRegex(x_api.ErroX, "Client ID"):
            x_api.conectar(abrir=lambda url: None)

    def test_quem_nao_autoriza_nao_fica_conectado(self):
        def navegador(url):
            estado = parse_qs(urlsplit(url).query)["state"][0]
            threading.Thread(target=lambda: urllib.request.urlopen(f"{x_api.ENDERECO_DE_RETORNO}?state={estado}&error=access_denied", timeout=10).read(),
                             daemon=True).start()
        with self.assertRaisesRegex(x_api.ErroX, "access_denied"):
            x_api.conectar(abrir=navegador, tempo_max=15)
        self.assertFalse(x_api.conectado())

    def test_app_do_tipo_errado_diz_qual_tipo_escolher(self):
        falso, _ = self._x(token=Resposta(401, {"error": "unauthorized_client", "error_description": "Missing valid authorization header"}))
        with falso, self.assertRaisesRegex(x_api.ErroX, "Native App"):
            x_api._pedir_token({"code": "c"})


class TestPublicar(Base):
    def test_renova_guarda_o_token_novo_e_publica(self):
        self._conectado("renova-1")
        falso, pedidos = self._x(post=Resposta(201, {"data": {"id": "99", "text": "Olá"}}),
                                 token=Resposta(200, {"access_token": "acesso-2", "refresh_token": "renova-2", "expires_in": 7200}))
        with falso:
            self.assertEqual(x_api.publicar("Olá"), "99")
            x_api.publicar("De novo")  # Dentro das 2 horas, sem renovar outra vez
        renovacoes = [kw["data"] for url, kw in pedidos if url == x_api.URL_TOKEN]
        self.assertEqual(renovacoes, [{"refresh_token": "renova-1", "grant_type": "refresh_token", "client_id": "cliente-x"}])
        self.assertEqual(self.cofre.get_password(x_api.SERVICO_NO_COFRE, "renovacao"), "renova-2")  # O antigo não vale mais
        url, kw = pedidos[1]
        self.assertEqual((url, kw["json"], kw["headers"]["Authorization"]), (x_api.URL_POSTS, {"text": "Olá"}, "Bearer acesso-2"))

    def test_renovacao_recusada_desconecta_e_explica(self):
        self._conectado()
        falso, _ = self._x(token=Resposta(400, {"error": "invalid_request", "error_description": "Value passed for the token was invalid."}))
        with falso, self.assertRaises(x_api.ErroX) as erro:
            x_api.publicar("Olá")
        self.assertEqual(str(erro.exception), x_api.VENCIDO)
        self.assertFalse(x_api.conectado())

    def test_sem_internet_na_renovacao_nao_apaga_o_login(self):
        self._conectado()
        falso, _ = self._x(token=x_api.requests.ConnectionError("sem rede"))
        with falso, self.assertRaisesRegex(x_api.ErroX, "Sem resposta"):
            x_api.publicar("Olá")
        self.assertTrue(x_api.conectado())

    def test_sem_conectar_explica(self):
        with self.assertRaises(x_api.ErroX) as erro:
            x_api.publicar("Olá")
        self.assertEqual(str(erro.exception), x_api.NAO_CONECTADO)

    def test_explicacoes_dos_erros_do_x(self):
        casos = {Resposta(403, {"detail": "You are not allowed to create a Tweet with duplicate content."}): "já foi publicado",
                 Resposta(402, {"title": "Payment Required"}): "créditos",
                 Resposta(429, {"title": "Too Many Requests"}): "limite",
                 Resposta(500, None): "erro 500",
                 Resposta(401, {"title": "Unauthorized"}): "venceu"}  # Por último: o 401 apaga o token de acesso
        for resposta, trecho in casos.items():
            x_api._acesso.update(token="acesso", expira=9e12)
            falso, _ = self._x(post=resposta)
            with self.subTest(trecho=trecho), falso, self.assertRaisesRegex(x_api.ErroX, trecho):
                x_api.publicar("Olá")
        self.assertEqual(x_api._acesso["token"], "")  # Depois do 401, a próxima tentativa renova o token

    def test_erro_de_rede_ao_publicar_pede_para_conferir_antes_de_repetir(self):
        x_api._acesso.update(token="acesso", expira=9e12)
        falso, _ = self._x(post=x_api.requests.Timeout("lento"))
        with falso, self.assertRaisesRegex(x_api.ErroX, "Confira no seu perfil"):
            x_api.publicar("Olá")


if __name__ == "__main__":
    unittest.main()
