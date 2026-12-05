import json
import unittest
from unittest import mock

import requests

from apoio import AmbienteDeTeste

import modules.config_manager as config_mgr
import modules.gemini_api as gemini


class RespostaFalsa:
    def __init__(self, status, dados):
        self.status_code, self._dados, self.text = status, dados, json.dumps(dados)

    def json(self):
        return self._dados

def _ok(texto):
    return RespostaFalsa(200, {"candidates": [{"content": {"parts": [{"text": texto}]}}]})

def _erro(status, mensagem, codigo=""):
    return RespostaFalsa(status, {"error": {"status": codigo, "message": mensagem}})

APOSENTADO = _erro(404, "This model models/gemini-2.5-flash is no longer available to new users. "
                        "Please update your code to use models/gemini-3.8-flash for the latest features.", "NOT_FOUND")
SOBRECARGA = _erro(503, "This model is currently experiencing high demand.", "UNAVAILABLE")


class TestTrocaAutomaticaDeModelo(unittest.TestCase):
    """O Google aposenta modelos e fica sobrecarregado: o app deve se adaptar sozinho."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(gemini_api_key="chave-teste", gemini_model="gemini-2.5-flash")
        self.chamados = []

    def tearDown(self):
        self.ambiente.encerrar()

    def _servidor(self, respostas):
        """respostas: {modelo: resposta ou exceção}. Modelos não listados respondem 'sobrecarregado'."""
        def post(url, json=None, headers=None, timeout=None):
            modelo = url.split("/models/")[1].split(":")[0]
            self.chamados.append(modelo)
            self.assertEqual(headers, {"x-goog-api-key": "chave-teste"})  # A chave vai no cabeçalho, nunca na URL
            resposta = respostas.get(modelo, SOBRECARGA)
            if isinstance(resposta, Exception):
                raise resposta
            return resposta
        return mock.patch.object(gemini.requests, "post", side_effect=post)

    def test_modelo_aposentado_usa_o_recomendado_ou_reserva_e_salva(self):
        with self._servidor({"gemini-2.5-flash": APOSENTADO, "gemini-3.8-flash": SOBRECARGA, "gemini-3.1-flash-lite": _ok("OK")}):
            self.assertEqual(gemini.gerar_conteudo([{"text": "oi"}]), "OK")
        self.assertEqual(self.chamados, ["gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.1-flash-lite"])
        self.assertEqual(config_mgr.get_config()["gemini_model"], "gemini-3.1-flash-lite")  # Passa a usar o que funcionou

    def test_sobrecarga_usa_reserva_sem_trocar_a_configuracao(self):
        config_mgr._current_config["gemini_model"] = "gemini-3.5-flash"
        with self._servidor({"gemini-flash-lite-latest": _ok("OK")}):
            self.assertEqual(gemini.gerar_conteudo([{"text": "oi"}]), "OK")
        self.assertEqual(self.chamados, ["gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-flash-lite-latest"])
        self.assertEqual(config_mgr.get_config()["gemini_model"], "gemini-3.5-flash")  # Sobrecarga é temporária

    def test_demora_tenta_o_proximo(self):
        config_mgr._current_config["gemini_model"] = "gemini-3.5-flash"
        with self._servidor({"gemini-3.5-flash": requests.Timeout(), "gemini-flash-latest": _ok("OK")}):
            self.assertEqual(gemini.gerar_conteudo([{"text": "oi"}]), "OK")

    def test_chave_invalida_para_na_hora(self):
        invalida = _erro(400, "API key not valid. Please pass a valid API key.", "INVALID_ARGUMENT")
        with self._servidor({"gemini-2.5-flash": invalida}):
            with self.assertRaisesRegex(gemini.GeminiErro, "inválida"):
                gemini.gerar_conteudo([{"text": "oi"}])
        self.assertEqual(len(self.chamados), 1)  # Trocar de modelo não resolveria

    def test_sem_internet_para_na_hora(self):
        with self._servidor({"gemini-2.5-flash": requests.ConnectionError("sem rede")}):
            with self.assertRaisesRegex(gemini.GeminiErro, "internet"):
                gemini.gerar_conteudo([{"text": "oi"}])
        self.assertEqual(len(self.chamados), 1)

    def test_todos_sobrecarregados(self):
        with self._servidor({}), mock.patch.object(gemini.time, "sleep") as espera:
            with self.assertRaisesRegex(gemini.GeminiErro, "sobrecarregados"):
                gemini.gerar_conteudo([{"text": "oi"}])
        primeira_volta = 1 + len(gemini.MODELOS_RESERVA)
        self.assertEqual(len(set(self.chamados[:primeira_volta])), primeira_volta)  # Na primeira volta, cada modelo uma vez
        self.assertEqual(len(self.chamados), gemini.MAX_TENTATIVAS)  # Depois de uma espera curta, a segunda volta, até o limite
        espera.assert_called_once_with(gemini.ESPERA_PARA_REPETIR)

    def test_sobrecarga_passageira_responde_na_segunda_volta(self):
        """03/12/2026, 11:19: os cinco modelos deram 503 seguidos e o app desistiu; segundos depois o Google já respondia."""
        def post(url, json=None, headers=None, timeout=None):
            modelo = url.split("/models/")[1].split(":")[0]
            self.chamados.append(modelo)
            return _ok("OK") if self.chamados.count(modelo) == 2 else SOBRECARGA
        with mock.patch.object(gemini.requests, "post", side_effect=post), mock.patch.object(gemini.time, "sleep") as espera:
            self.assertEqual(gemini.gerar_conteudo([{"text": "oi"}]), "OK")
        espera.assert_called_once_with(gemini.ESPERA_PARA_REPETIR)
        self.assertEqual(len(self.chamados), 2 + len(gemini.MODELOS_RESERVA))
        self.assertEqual(self.chamados[-1], self.chamados[0])  # A segunda volta começa pelo primeiro da fila

    def test_cota_esgotada_e_demora_nao_voltam_na_segunda_volta(self):
        cota = _erro(429, "Resource has been exhausted (e.g. check quota).", "RESOURCE_EXHAUSTED")
        with self._servidor({"gemini-2.5-flash": cota, "gemini-3.1-flash-lite": requests.Timeout()}), mock.patch.object(gemini.time, "sleep"):
            with self.assertRaises(gemini.GeminiErro):
                gemini.gerar_conteudo([{"text": "oi"}])
        segunda_volta = self.chamados[1 + len(gemini.MODELOS_RESERVA):]
        self.assertTrue(segunda_volta)
        self.assertNotIn("gemini-2.5-flash", segunda_volta)  # Cota esgotada não volta tão cedo
        self.assertNotIn("gemini-3.1-flash-lite", segunda_volta)  # Nem quem demorou demais (cada demora custa 30 s)

    def test_sem_tempo_para_esperar_desiste_na_hora(self):
        with self._servidor({}), mock.patch.object(gemini.time, "sleep") as espera, mock.patch.object(gemini, "TEMPO_MAXIMO_TOTAL", 3):
            with self.assertRaises(gemini.GeminiErro):
                gemini.gerar_conteudo([{"text": "oi"}])
        espera.assert_not_called()
        self.assertEqual(len(self.chamados), 1 + len(gemini.MODELOS_RESERVA))

    def test_lembra_do_modelo_com_cota_esgotada_e_vai_direto_ao_que_funciona(self):
        """Antes, toda chamada perdia tempo tentando de novo o modelo com a cota gratuita esgotada."""
        config_mgr._current_config["gemini_model"] = "gemini-3-flash-preview"
        cota = _erro(429, "Resource has been exhausted (e.g. check quota).", "RESOURCE_EXHAUSTED")
        respostas = {"gemini-3-flash-preview": cota, "gemini-3.1-flash-lite": SOBRECARGA, "gemini-flash-lite-latest": _ok("OK")}
        with self._servidor(respostas):
            gemini.gerar_conteudo([{"text": "primeira"}])
            self.chamados.clear()
            self.assertEqual(gemini.gerar_conteudo([{"text": "segunda"}]), "OK")
        self.assertEqual(self.chamados, ["gemini-flash-lite-latest"])  # Pula os dois que acabaram de falhar

    def test_nenhuma_tentativa_espera_demais(self):
        tempos = []
        def post(url, json=None, headers=None, timeout=None):
            tempos.append(timeout)
            return _ok("OK")
        with mock.patch.object(gemini.requests, "post", side_effect=post):
            gemini.gerar_conteudo([{"text": "oi"}], timeout=90)
            gemini.gerar_conteudo([{"text": "carta longa"}], timeout=120)
        self.assertEqual(tempos, [gemini.TIMEOUT_TENTATIVA, 45])

    def test_teste_com_chave_digitada_nao_altera_configuracao_sozinho(self):
        with self._servidor({"gemini-2.5-flash": APOSENTADO, "gemini-3.8-flash": _ok("API Gemini OK")}):
            self.assertEqual(gemini.testar("chave-teste", "gemini-2.5-flash"), ("gemini-3.8-flash", "API Gemini OK"))
        self.assertEqual(config_mgr.get_config()["gemini_model"], "gemini-2.5-flash")  # Quem salva é a tela de Configurações


if __name__ == "__main__":
    unittest.main()
