"""5.0.25: as chaves e senhas das Configurações (Gemini, Claude, OCR.space, Telegram...) ficam no Gerenciador de Credenciais do Windows,
como as senhas dos perfis, e o config.json grava essas vazias. Nos testes o cofre é sempre um falso (um dicionário)."""
import json
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import faxina
import modules.config_manager as config_mgr
import modules.profile_manager as profile_mgr

CHAVE = "AIza" + "Sy" + "Teste0123456789abcdefghijklmnopqrst"  # Inventadas (no formato do Google)
OUTRA = "AIza" + "Sy" + "Outra0123456789abcdefghijklmnopqrst"
OCR = "K8" + "teste1234567"


class CofreFalso:
    def __init__(self, falhar=False, estragar=False):
        self.guardado, self.falhar, self.estragar = {}, falhar, estragar

    def get_password(self, servico, nome):
        valor = self.guardado.get((servico, nome))
        return valor + "!" if valor and self.estragar else valor

    def set_password(self, servico, nome, valor):
        if self.falhar:
            raise RuntimeError("cofre indisponível")
        self.guardado[(servico, nome)] = valor

    def delete_password(self, servico, nome):
        del self.guardado[(servico, nome)]


class TestChavesNoCofre(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.cofre = CofreFalso()
        for patch in (mock.patch.object(profile_mgr, "keyring", self.cofre), mock.patch.dict(config_mgr._no_cofre, clear=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def _arquivo(self):
        with open(config_mgr.CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)

    def _abrir(self, **no_arquivo):
        """Grava o config.json e abre o app de novo: o que estava na memória some. Devolve o que foi para o log."""
        with open(config_mgr.CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(no_arquivo, f)
        config_mgr._no_cofre.clear()
        with mock.patch.object(config_mgr, "print_log") as log:
            config_mgr.carregar_configuracoes()
        return " | ".join(str(chamada.args[0]) for chamada in log.call_args_list)

    def no_cofre(self, chave):
        return self.cofre.guardado.get((config_mgr.SERVICO_NO_COFRE, chave))

    def test_a_chave_do_arquivo_vai_para_o_cofre(self):
        log = self._abrir(gemini_api_key=CHAVE, ocr_space_api_key=OCR)
        self.assertEqual(config_mgr.get_config()["gemini_api_key"], CHAVE)  # O app continua usando a chave
        self.assertEqual((self.no_cofre("gemini_api_key"), self.no_cofre("ocr_space_api_key")), (CHAVE, OCR))
        arquivo = self._arquivo()
        self.assertEqual((arquivo["gemini_api_key"], arquivo["ocr_space_api_key"]), ("", ""))
        self.assertIn("Gerenciador de Credenciais do Windows (API Key do Gemini, API Key do OCR.space)", log)
        self.assertNotIn("DICA DE SEGURANÇA", log)
        self.assertNotIn(CHAVE, log)

    def test_ao_abrir_de_novo_a_chave_volta_do_cofre(self):
        self._abrir(gemini_api_key=CHAVE)
        log = self._abrir(**self._arquivo())
        self.assertEqual(config_mgr.get_config()["gemini_api_key"], CHAVE)
        self.assertEqual(self._arquivo()["gemini_api_key"], "")
        self.assertNotIn("Gerenciador de Credenciais", log)  # Já estava lá: nada a avisar
        self.assertNotIn("DICA DE SEGURANÇA", log)

    def test_trocar_e_apagar_a_chave(self):
        self._abrir(gemini_api_key=CHAVE)
        config_mgr.definir_valor("gemini_api_key", OUTRA)
        self.assertEqual(self.no_cofre("gemini_api_key"), OUTRA)
        self.assertEqual(self._arquivo()["gemini_api_key"], "")
        config_mgr.definir_valor("gemini_api_key", "")  # Você apagou a chave na página de Configurações
        self.assertIsNone(self.no_cofre("gemini_api_key"))
        self._abrir(**self._arquivo())
        self.assertEqual(config_mgr.get_config()["gemini_api_key"], "")  # Não volta do cofre

    def test_a_chave_mudada_a_mao_no_arquivo_vale(self):
        self._abrir(gemini_api_key=CHAVE)
        self._abrir(**dict(self._arquivo(), gemini_api_key=OUTRA))
        self.assertEqual(config_mgr.get_config()["gemini_api_key"], OUTRA)
        self.assertEqual(self.no_cofre("gemini_api_key"), OUTRA)
        self.assertEqual(self._arquivo()["gemini_api_key"], "")

    def test_a_chave_publica_do_ocr_fica_no_arquivo(self):
        log = self._abrir(ocr_space_api_key=config_mgr.DEFAULT_CONFIG["ocr_space_api_key"])
        self.assertEqual(self._arquivo()["ocr_space_api_key"], config_mgr.DEFAULT_CONFIG["ocr_space_api_key"])
        self.assertIsNone(self.no_cofre("ocr_space_api_key"))
        self.assertNotIn("Gerenciador de Credenciais", log)
        self._abrir(ocr_space_api_key=OCR)  # A sua chave do OCR.space vai para o cofre; voltar para a pública tira ela de lá
        config_mgr.definir_valor("ocr_space_api_key", config_mgr.DEFAULT_CONFIG["ocr_space_api_key"])
        self.assertIsNone(self.no_cofre("ocr_space_api_key"))
        self.assertEqual(self._arquivo()["ocr_space_api_key"], config_mgr.DEFAULT_CONFIG["ocr_space_api_key"])

    def test_sem_o_config_json_as_chaves_voltam_do_cofre(self):
        self._abrir(gemini_api_key=CHAVE, ocr_space_api_key=OCR)
        os.remove(config_mgr.CONFIG_FILE)
        config_mgr._no_cofre.clear()
        config_mgr.carregar_configuracoes()  # O app recria o config.json com os padrões
        self.assertEqual((config_mgr.get_config()["gemini_api_key"], config_mgr.get_config()["ocr_space_api_key"]), (CHAVE, OCR))
        self.assertEqual(self._arquivo()["gemini_api_key"], "")

    def test_sem_cofre_fica_no_arquivo_como_antes(self):
        with mock.patch.object(profile_mgr, "keyring", None):
            log = self._abrir(gemini_api_key=CHAVE)
        self.assertEqual(self._arquivo()["gemini_api_key"], CHAVE)
        self.assertIn("DICA DE SEGURANÇA", log)

    def test_cofre_que_falha_ou_devolve_outro_valor_deixa_no_arquivo(self):
        for cofre in (CofreFalso(falhar=True), CofreFalso(estragar=True)):
            with self.subTest(falhar=cofre.falhar), mock.patch.object(profile_mgr, "keyring", cofre):
                log = self._abrir(gemini_api_key=CHAVE)
                self.assertEqual(self._arquivo()["gemini_api_key"], CHAVE)
                self.assertEqual(config_mgr.get_config()["gemini_api_key"], CHAVE)
                self.assertEqual("AVISO: o cofre do Windows não guardou 'API Key do Gemini'" in log, cofre.falhar)
                self.assertNotIn(CHAVE, log)

    def test_a_faxina_procura_no_mesmo_lugar(self):
        self.assertEqual(config_mgr.SERVICO_NO_COFRE, faxina.COFRE_DAS_CONFIGURACOES)
        self.assertEqual(set(config_mgr.SEGREDOS), {"gemini_api_key", "anthropic_api_key", "linkedin_client_secret", "smtp_reserva_senha",
                                                    "gmail_oauth_client_secret", "telegram_token", "ocr_space_api_key"})


if __name__ == "__main__":
    unittest.main()
