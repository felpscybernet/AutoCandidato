import json
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste, ClaudeFalso, resposta_claude

import modules.candidaturas as cand_db
import modules.claude_api as claude
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.gemini_api as gemini
import modules.ia_cliente as ia
import modules.ia_processing as ia_proc
import modules.inbox_monitor as inbox

SCHEMA = {"type": "OBJECT", "properties": {"resumo": {"type": "STRING"}}}
PARTES = [{"text": "oi"}]


class TestEscolhaETrocaDeProvedor(unittest.TestCase):
    """A camada ia_cliente usa o provedor escolhido e só troca de provedor quando o escolhido está indisponível."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.gemini = mock.Mock(return_value={"resumo": "Gemini"})
        self.claude = mock.Mock(return_value={"resumo": "Claude"})
        self._patches = [mock.patch.object(gemini, "gerar_json", self.gemini),
                         mock.patch.object(claude, "gerar_json", self.claude),
                         mock.patch.object(gemini, "gemini_configurado", return_value=True),
                         mock.patch.object(claude, "claude_configurado", return_value=True)]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.ambiente.encerrar()

    def _usar(self, provedor, trocar=True):
        config_mgr._current_config.update(ia_provedor=provedor, ia_trocar_provedor_se_falhar=trocar)

    def test_gemini_gratuito_e_o_padrao(self):
        self.assertEqual(config_mgr.DEFAULT_CONFIG["ia_provedor"], "Gemini")
        self.assertEqual(ia.gerar_json(PARTES, SCHEMA), {"resumo": "Gemini"})
        self.claude.assert_not_called()

    def test_usa_o_claude_quando_escolhido(self):
        self._usar("Claude")
        self.assertEqual(ia.gerar_json(PARTES, SCHEMA, temperature=0, timeout=30), {"resumo": "Claude"})
        self.claude.assert_called_once_with(PARTES, SCHEMA, 0, 30, None)
        self.gemini.assert_not_called()

    def test_valor_desconhecido_volta_para_o_gemini(self):
        self._usar("ChatGPT")
        self.assertEqual(ia.provedor(), "Gemini")

    def test_ia_configurada_olha_so_o_provedor_escolhido(self):
        self._usar("Claude")
        with mock.patch.object(claude, "claude_configurado", return_value=False):
            self.assertFalse(ia.ia_configurada())  # O Gemini tem chave, mas o usuário escolheu o Claude

    def test_gemini_sobrecarregado_troca_para_o_claude(self):
        self.gemini.side_effect = gemini.GeminiErro("Nenhum modelo do Gemini respondeu agora", indisponivel=True)
        self.assertEqual(ia.gerar_json(PARTES, SCHEMA), {"resumo": "Claude"})

    def test_claude_sem_creditos_troca_para_o_gemini(self):
        self._usar("Claude")
        self.claude.side_effect = claude.ClaudeErro("a conta está sem créditos", indisponivel=True)
        self.assertEqual(ia.gerar_json(PARTES, SCHEMA), {"resumo": "Gemini"})

    def test_nao_troca_com_a_opcao_desligada(self):
        self._usar("Gemini", trocar=False)
        self.gemini.side_effect = gemini.GeminiErro("sobrecarregado", indisponivel=True)
        with self.assertRaisesRegex(ia.IAErro, "sobrecarregado"):
            ia.gerar_json(PARTES, SCHEMA)
        self.claude.assert_not_called()

    def test_nao_troca_se_o_outro_nao_tem_chave(self):
        self.gemini.side_effect = gemini.GeminiErro("sobrecarregado", indisponivel=True)
        with mock.patch.object(claude, "claude_configurado", return_value=False), self.assertRaises(ia.IAErro):
            ia.gerar_json(PARTES, SCHEMA)
        self.claude.assert_not_called()

    def test_chave_invalida_nao_troca(self):
        self._usar("Claude")
        self.claude.side_effect = claude.ClaudeErro("a chave da API é inválida")
        with self.assertRaisesRegex(ia.IAErro, "inválida"):
            ia.gerar_json(PARTES, SCHEMA)
        self.gemini.assert_not_called()  # Trocar esconderia um problema que só o usuário resolve

    def test_os_dois_indisponiveis(self):
        self.gemini.side_effect = gemini.GeminiErro("Google sobrecarregado", indisponivel=True)
        self.claude.side_effect = claude.ClaudeErro("Anthropic sobrecarregada", indisponivel=True)
        with self.assertRaises(ia.IAErro) as contexto:
            ia.gerar_json(PARTES, SCHEMA)
        self.assertIn("Google sobrecarregado", str(contexto.exception))
        self.assertIn("Anthropic sobrecarregada", str(contexto.exception))


class TestFuncoesDoAppPeloClaude(unittest.TestCase):
    """Com o Claude escolhido, cada recurso de IA do app chega a ele no formato do Claude (servidor falso, sem rede)."""

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(ia_provedor="Claude", anthropic_api_key="chave-teste", classificar_respostas_com_ia=True)
        self.configurado = mock.patch.object(claude, "claude_configurado", return_value=True)
        self.configurado.start()

    def tearDown(self):
        self.configurado.stop()
        self.ambiente.encerrar()

    def test_analise_de_imagem_da_vaga(self):
        resposta = {"texto_completo_extraido_img": "Vaga Dev na Acme. rh@acme.com", "resumo_vaga": "Dev na Acme.",
                    "dados_estruturados_vaga_img": {"nome_empresa": "Acme", "nome_vaga": "Dev", "email_contato": "rh@acme.com",
                                                    "telefone_contato": ""}}
        servidor = ClaudeFalso(resposta_claude(json.dumps(resposta)))
        with servidor.ativar():
            dados = ia_proc.extrair_info_vaga_com_ia(None, ["nome_empresa", "nome_vaga"], imagem_base64="aW1n",
                                                     mime_type="image/png", solicitar_resumo=True)
        self.assertEqual((dados["nome_empresa"], dados["email_contato"], dados["_resumo_vaga_ia_"]), ("Acme", "rh@acme.com", "Dev na Acme."))
        conteudo = servidor.pedidos[0]["json"]["messages"][0]["content"]
        self.assertEqual([bloco["type"] for bloco in conteudo], ["image", "text"])

    def test_imagem_pesada_e_convertida_para_caber_no_limite_do_claude(self):
        from PIL import Image
        caminho = os.path.join(self.ambiente.pasta.name, "print.png")
        Image.frombytes("RGB", (1100, 1100), os.urandom(1100 * 1100 * 3)).save(caminho)  # Ruído não comprime: PNG > 3,5 MB
        self.assertGreater(os.path.getsize(caminho), ia_proc.TAMANHO_MAX_BYTES_IMAGEM_IA)
        dados, tipo = ia_proc._imagem_para_base64(caminho)
        self.assertEqual(tipo, "image/jpeg")
        self.assertLess(len(dados), 5 * 1024 * 1024)

    def test_compatibilidade(self):
        servidor = ClaudeFalso(resposta_claude('{"nota": 85, "pontos_fortes": ["Python"], "lacunas": ["AWS"], "resumo": "Boa."}'))
        with servidor.ativar():
            resultado = curriculo_ia.calcular_compatibilidade("Python e Django", "Vaga Python com AWS")
        self.assertEqual((resultado["nota"], resultado["fonte"], resultado["lacunas"]), (85, "ia", ["AWS"]))

    def test_carta_sob_medida(self):
        servidor = ClaudeFalso(resposta_claude('{"assunto": "Candidatura Dev", "corpo": "```\\nPrezados, ...\\n```"}'))
        with servidor.ativar():
            carta = curriculo_ia.gerar_carta_sob_medida("Python", "Vaga Dev", {"nome_empresa": "Acme"}, "Maria Silva")
        self.assertEqual(carta, {"assunto": "Candidatura Dev", "corpo": "Prezados, ..."})

    def test_melhoria_de_email(self):
        servidor = ClaudeFalso(resposta_claude("Prezados, segue meu currículo."))
        with servidor.ativar():
            self.assertEqual(ia_proc.sugerir_melhoria_email_com_ia("Oi, segue cv", None, {}), "Prezados, segue meu currículo.")
        self.assertNotIn("format", servidor.pedidos[0]["json"]["output_config"])  # Texto livre, sem schema

    def test_classificacao_de_resposta_do_recrutador(self):
        servidor = ClaudeFalso(resposta_claude('{"categoria": "entrevista", "resumo": "Convite para entrevista na quinta."}'))
        with servidor.ativar():
            status, resumo = inbox.classificar_resposta("Re: Vaga Dev", "Podemos conversar na quinta?")
        self.assertEqual((status, resumo), (cand_db.ENTREVISTA, "Convite para entrevista na quinta."))
        schema = servidor.pedidos[0]["json"]["output_config"]["format"]["schema"]
        self.assertEqual(schema["properties"]["categoria"]["enum"], ["entrevista", "recusa", "oferta", "outro"])

    def test_transcricao_de_curriculo_escaneado(self):
        caminho = os.path.join(self.ambiente.pasta.name, "escaneado.pdf")
        with open(caminho, "wb") as f:
            f.write(b"%PDF-1.4 sem texto selecionavel")
        servidor = ClaudeFalso(resposta_claude("Maria Silva\nDesenvolvedora Python"))
        with servidor.ativar():
            self.assertEqual(curriculo_ia.obter_texto_curriculo(caminho), "Maria Silva\nDesenvolvedora Python")
        bloco = servidor.pedidos[0]["json"]["messages"][0]["content"][0]
        self.assertEqual((bloco["type"], bloco["source"]["media_type"]), ("document", "application/pdf"))


if __name__ == "__main__":
    unittest.main()
