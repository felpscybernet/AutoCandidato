import os
import unittest
from unittest import mock

import httpx2

from apoio import AmbienteDeTeste, ClaudeFalso, erro_claude, resposta_claude

import modules.claude_api as claude
import modules.config_manager as config_mgr

SCHEMA_COMPATIBILIDADE = {"type": "OBJECT", "properties": {
    "nota": {"type": "INTEGER", "description": "Aderência de 0 a 100"},
    "pontos_fortes": {"type": "ARRAY", "items": {"type": "STRING"}},
    "resumo": {"type": "STRING"}},
    "required": ["nota", "resumo"]}


class TestTraducaoDoFormatoGemini(unittest.TestCase):
    """Os módulos montam os pedidos no formato do Gemini; o Claude recebe outro formato."""

    def test_partes_viram_blocos_com_anexos_antes_do_texto(self):
        partes = [{"text": "Extraia os dados."},
                  {"inline_data": {"mime_type": "image/png", "data": "aW1hZ2Vt"}},
                  {"inline_data": {"mime_type": "application/pdf", "data": "cGRm"}}]
        self.assertEqual(claude.converter_partes(partes), [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "aW1hZ2Vt"}},
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": "cGRm"}},
            {"type": "text", "text": "Extraia os dados."}])

    def test_formato_de_arquivo_nao_suportado(self):
        with self.assertRaisesRegex(claude.ClaudeErro, "image/bmp"):
            claude.converter_partes([{"inline_data": {"mime_type": "image/bmp", "data": "eA=="}}])

    def test_schema_vira_json_schema_com_todos_os_campos_obrigatorios(self):
        self.assertEqual(claude.converter_schema(SCHEMA_COMPATIBILIDADE), {
            "type": "object",
            "properties": {"nota": {"type": "integer", "description": "Aderência de 0 a 100"},
                           "pontos_fortes": {"type": "array", "items": {"type": "string"}},
                           "resumo": {"type": "string"}},
            "required": ["nota", "pontos_fortes", "resumo"],
            "additionalProperties": False})

    def test_objetos_aninhados_e_enum(self):
        schema = {"type": "OBJECT", "properties": {
            "categoria": {"type": "STRING", "enum": ["entrevista", "recusa"]},
            "dados": {"type": "OBJECT", "properties": {"empresa": {"type": "STRING"}}}}}
        convertido = claude.converter_schema(schema)
        self.assertEqual(convertido["properties"]["categoria"], {"type": "string", "enum": ["entrevista", "recusa"]})
        self.assertEqual(convertido["properties"]["dados"], {"type": "object", "properties": {"empresa": {"type": "string"}},
                                                             "required": ["empresa"], "additionalProperties": False})
        self.assertEqual(convertido["required"], ["categoria", "dados"])


class TestChamadaAoClaude(unittest.TestCase):
    """O SDK oficial monta o pedido de verdade, mas quem responde é um servidor falso: nada sai do computador."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(anthropic_api_key="chave-teste", claude_model="claude-opus-5-5")

    def tearDown(self):
        self.ambiente.encerrar()

    def test_pedido_no_formato_do_claude(self):
        servidor = ClaudeFalso(resposta_claude('{"nota": 80, "pontos_fortes": ["Python"], "resumo": "Boa aderência."}'))
        with servidor.ativar():
            dados = claude.gerar_json([{"text": "Compare."}], SCHEMA_COMPATIBILIDADE, temperature=0.2)
        self.assertEqual(dados["nota"], 80)
        cabecalhos, corpo = servidor.pedidos[0]["headers"], servidor.pedidos[0]["json"]
        self.assertEqual(cabecalhos["authorization"], "Bearer chave-teste")  # A chave vai no cabeçalho, nunca na URL
        self.assertIn(claude.BETA_RESERVA, cabecalhos["anthropic-beta"])
        self.assertEqual(corpo["model"], "claude-opus-5-5")
        self.assertEqual(corpo["fallbacks"], "default")  # Pedido recusado pelos filtros de segurança é refeito em outro modelo
        self.assertEqual(corpo["output_config"], {"effort": claude.ESFORCO, "format": {
            "type": "json_schema", "schema": claude.converter_schema(SCHEMA_COMPATIBILIDADE)}})
        self.assertEqual(corpo["messages"], [{"role": "user", "content": [{"type": "text", "text": "Compare."}]}])
        self.assertNotIn("temperature", corpo)  # A API atual do Claude recusa esse parâmetro

    def test_haiku_sem_modelo_reserva_e_texto_livre(self):
        config_mgr._current_config["claude_model"] = "claude-haiku-5-5"
        servidor = ClaudeFalso(resposta_claude("Texto melhorado."))
        with servidor.ativar():
            self.assertEqual(claude.gerar_conteudo([{"text": "Melhore."}], {"temperature": 0.7}), "Texto melhorado.")
        cabecalhos, corpo = servidor.pedidos[0]["headers"], servidor.pedidos[0]["json"]
        self.assertNotIn("fallbacks", corpo)  # O Haiku não aceita o parâmetro
        self.assertNotIn("anthropic-beta", cabecalhos)
        self.assertEqual(corpo["output_config"], {"effort": claude.ESFORCO})  # Sem schema: resposta em texto

    def test_variavel_de_ambiente_tem_prioridade(self):
        servidor = ClaudeFalso(resposta_claude("OK"))
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "chave-do-ambiente"}), servidor.ativar():
            claude.gerar_conteudo([{"text": "oi"}])
        self.assertEqual(servidor.pedidos[0]["headers"]["authorization"], "Bearer chave-do-ambiente")

    def test_sem_chave_nao_chama_a_api(self):
        config_mgr._current_config["anthropic_api_key"] = ""
        servidor = ClaudeFalso()
        with servidor.ativar(), self.assertRaisesRegex(claude.ClaudeErro, "não configurada"):
            claude.gerar_conteudo([{"text": "oi"}])
        self.assertEqual(servidor.pedidos, [])

    def test_chave_invalida_para_na_hora(self):
        servidor = ClaudeFalso(erro_claude(401, "authentication_error", "invalid x-api-key"))
        with servidor.ativar(), self.assertRaisesRegex(claude.ClaudeErro, "inválida") as contexto:
            claude.gerar_conteudo([{"text": "oi"}])
        self.assertFalse(contexto.exception.indisponivel)  # Trocar de provedor não resolveria
        self.assertEqual(len(servidor.pedidos), 1)

    def test_sobrecarga_limite_e_falta_de_creditos_deixam_trocar_de_provedor(self):
        for status, tipo, trecho in [(529, "overloaded_error", "sobrecarregados"), (429, "rate_limit_error", "limite de uso"),
                                     (402, "billing_error", "sem créditos")]:
            with self.subTest(status=status):
                with ClaudeFalso(erro_claude(status, tipo)).ativar(), \
                        self.assertRaisesRegex(claude.ClaudeErro, trecho) as contexto:
                    claude.gerar_conteudo([{"text": "oi"}])
                self.assertTrue(contexto.exception.indisponivel)

    def test_modelo_inexistente(self):
        with ClaudeFalso(erro_claude(404, "not_found_error", "model: claude-opus-5-5")).ativar(), \
                self.assertRaisesRegex(claude.ClaudeErro, "'claude-opus-5-5' não existe.*Configurações"):
            claude.gerar_conteudo([{"text": "oi"}])

    def test_demora_e_falta_de_internet(self):
        with ClaudeFalso(httpx2.ReadTimeout("lento"), httpx2.ConnectError("sem rede")).ativar():
            with self.assertRaisesRegex(claude.ClaudeErro, "demorou") as demora:
                claude.gerar_conteudo([{"text": "oi"}])
            with self.assertRaisesRegex(claude.ClaudeErro, "internet") as sem_rede:
                claude.gerar_conteudo([{"text": "oi"}])
        self.assertTrue(demora.exception.indisponivel)
        self.assertFalse(sem_rede.exception.indisponivel)  # Sem internet, o outro provedor também falharia

    def test_recusa_dos_filtros_de_seguranca(self):
        recusa = resposta_claude("", stop_reason="refusal", stop_details={"type": "refusal", "category": "cyber"})
        with ClaudeFalso(recusa).ativar(), self.assertRaisesRegex(claude.ClaudeErro, "recusou.*cyber"):
            claude.gerar_conteudo([{"text": "oi"}])

    def test_resposta_cortada(self):
        with ClaudeFalso(resposta_claude('{"nota": 8', stop_reason="max_tokens")).ativar(), \
                self.assertRaisesRegex(claude.ClaudeErro, "cortada"):
            claude.gerar_json([{"text": "oi"}], SCHEMA_COMPATIBILIDADE)

    def test_teste_com_chave_digitada_nao_altera_configuracao_sozinho(self):
        servidor = ClaudeFalso(resposta_claude("API do Claude OK\n"))
        with servidor.ativar():
            self.assertEqual(claude.testar("chave-digitada", "claude-sonnet-5-5"), ("claude-sonnet-5-5", "API do Claude OK"))
        self.assertEqual(servidor.pedidos[0]["headers"]["authorization"], "Bearer chave-digitada")
        self.assertEqual(servidor.pedidos[0]["json"]["model"], "claude-sonnet-5-5")
        self.assertEqual(config_mgr.get_config()["claude_model"], "claude-opus-5-5")  # Quem salva é a tela de Configurações


class VariavelFalsa:
    """Imita o StringVar de um campo da página de Configurações."""
    def __init__(self, valor):
        self.valor = valor

    def get(self):
        return self.valor

    def set(self, valor):
        self.valor = valor


class TestBotaoTestarDoClaude(unittest.TestCase):
    """O botão 'Testar' usa o que está digitado na tela e só salva se a chave funcionar."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.campos = {"anthropic_api_key": VariavelFalsa(" chave-digitada "), "claude_model": VariavelFalsa("claude-haiku-5-5"),
                       "ia_provedor": VariavelFalsa("Claude")}
        self.mensagens = []
        self._patches = [mock.patch.object(config_mgr, "_config_entries_ref", self.campos),
                         mock.patch.object(config_mgr, "executar_em_thread", lambda funcao, *args: funcao(*args)),
                         mock.patch.object(config_mgr, "msg_info", lambda titulo, texto: self.mensagens.append(("info", texto))),
                         mock.patch.object(config_mgr, "msg_erro", lambda titulo, texto: self.mensagens.append(("erro", texto)))]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.ambiente.encerrar()

    def test_chave_que_funciona_e_salva_com_modelo_e_provedor(self):
        servidor = ClaudeFalso(resposta_claude("API do Claude OK"))
        with servidor.ativar():
            config_mgr.testar_api_claude_gui()
        cfg = config_mgr.get_config()
        self.assertEqual((cfg["anthropic_api_key"], cfg["claude_model"], cfg["ia_provedor"]),
                         ("chave-digitada", "claude-haiku-5-5", "Claude"))
        self.assertEqual(servidor.pedidos[0]["json"]["model"], "claude-haiku-5-5")
        self.assertEqual(self.mensagens[0][0], "info")

    def test_chave_invalida_nao_salva_nada(self):
        with ClaudeFalso(erro_claude(401, "authentication_error")).ativar():
            config_mgr.testar_api_claude_gui()
        cfg = config_mgr.get_config()
        self.assertEqual((cfg["anthropic_api_key"], cfg["ia_provedor"]), ("", "Gemini"))
        self.assertEqual(self.mensagens[0][0], "erro")
        self.assertIn("inválida", self.mensagens[0][1])


if __name__ == "__main__":
    unittest.main()
