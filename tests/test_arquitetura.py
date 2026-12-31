"""Regras de arquitetura conferidas no código (com ast, sem executar nada): os módulos de regra não dependem da interface, as telas não
pilotam o navegador, a IA só é chamada pelo ponto único, não há ciclo de import no topo dos arquivos e o mapa dos módulos está em dia."""
import ast
import os
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA = os.path.join(RAIZ, "modules")
sys.path.insert(0, os.path.join(RAIZ, "scripts"))
import mapa_modulos  # noqa: E402

# Regras de negócio e dados: rodam sem janela (testes, celular, segundo plano)
MODULOS_DE_REGRA = ("vagas_whatsapp", "categorias_vaga", "entrevistas", "candidaturas", "followup", "camada_ia", "condicoes_vaga", "prazos_vaga",
                    "silencio", "provas", "salario_liquido", "inteligencia_salarial", "divergencias_oferta", "temperatura", "objecoes", "portfolio",
                    "melhor_horario", "modo_inscricao", "envio_seguro", "verificacao_empresa", "busca_rapida", "lote_presencial", "energia",
                    "agenda", "rede_contatos", "inscricoes_por_email", "dados_com_validade", "revisita_links", "modo_urgente", "experimentos",
                    "supervisor", "auditoria_ambiente", "relatorios_laboratorio", "explicar_decisao", "pratica_sql", "cenarios_suporte", "ingles_ti",
                    "calculadora_de_redes", "cola_de_comandos", "portfolio_github", "celular_telas", "celular_pagina", "celular_menu", "celular_fazer_hoje", "celular_treino",
                    "celular_ingles", "celular_pratica_sql", "celular_cenarios", "celular_redes", "celular_comandos", "celular_github",
                    "celular_candidaturas", "celular_salario", "celular_faixa_salarial", "celular_trilha", "celular_radar", "celular_diario",
                    "celular_minha_busca", "celular_beneficios", "celular_comparecimentos", "celular_post_do_dia", "clt_pj", "celular_clt_pj", "pitch_ti", "celular_pitch", "laboratorios_ti", "celular_laboratorios", "simulado_tecnico", "celular_simulado", "plano_90_dias", "celular_plano90", "plano_certificacao", "celular_certificacao", "decifrador_vaga", "celular_decifrador", "pretensao_salarial", "celular_pretensao", "redacao_chamado", "celular_chamado", "explique_ti", "celular_explique", "calculadoras_infra", "celular_infra", "analise_phishing", "celular_phishing", "celular_ajustes", "celular_painel", "celular_pendencias", "celular_vagas", "celular_agenda", "celular_plano", "celular_ritmo", "celular_projetos", "celular_perfil", "celular_indicacao", "diagnostico_guiado", "celular_diagnostico", "celular_empresas", "celular_whatsapp", "celular_historico", "celular_logs", "celular_bloqueados", "celular_perfis", "celular_modelos", "celular_envio_manual", "portfolio_site", "celular_site_portfolio", "importar_github", "celular_importar_github", "celular_maratona", "celular_documentos", "celular_entrevista", "alertas_palavras", "celular_palavras", "perguntas_recrutador", "celular_perguntas_recrutador", "documentacao_ti", "celular_documentacao_ti", "simulado_certificacao", "celular_simulado_cert", "treino_ad_m365", "celular_treino_ad", "fila_chamados", "celular_fila_chamados", "terminal_linux", "celular_terminal_linux", "historias_star", "celular_historias_star", "lgpd_saude", "celular_lgpd_saude", "biblioteca_scripts", "celular_biblioteca_scripts")
# Quem pode importar os clientes das IAs além do ponto único (ia_cliente), e por quê
CLIENTES_DE_IA_PERMITIDOS = {"ia_cliente": "o ponto único", "config_manager": "Configurações testam a chave e listam os modelos",
                             "diagnostico": "o diagnóstico confere se cada serviço responde"}


def _imports(nome):
    """Todos os imports do arquivo, do topo e de dentro das funções."""
    with open(os.path.join(PASTA, nome + ".py"), encoding="utf-8") as arquivo:
        arvore = ast.parse(arquivo.read())
    nomes = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            nomes |= {a.name for a in no.names}
        elif isinstance(no, ast.ImportFrom) and no.module:
            nomes.add(("modules." if no.level == 1 else "") + no.module)
    return nomes

def _modulos():
    return sorted(n[:-3] for n in os.listdir(PASTA) if n.endswith(".py") and n != "__init__.py")


class TestArquitetura(unittest.TestCase):
    def test_regras_nao_dependem_da_interface(self):
        existentes = set(_modulos())
        violacoes = {m: sorted(i for i in _imports(m) if i.split(".")[0] in ("tkinter", "customtkinter") or (i.startswith("modules.") and i.endswith("_gui")))
                     for m in MODULOS_DE_REGRA if m in existentes}
        self.assertEqual({m: v for m, v in violacoes.items() if v}, {})

    def test_telas_nao_pilotam_o_navegador(self):
        self.assertEqual([m for m in _modulos() if m.endswith("_gui") and any(i.startswith("selenium") for i in _imports(m))], [])

    def test_a_ia_so_pelo_ponto_unico(self):
        quem = {m for m in _modulos() if _imports(m) & {"modules.gemini_api", "modules.claude_api"}}
        self.assertEqual(sorted(quem - set(CLIENTES_DE_IA_PERMITIDOS)), [], "Chame a IA por modules.ia_cliente (máscara, cota e troca de provedor)")

    def test_sem_ciclo_de_import_no_topo(self):
        self.assertEqual(mapa_modulos.ciclos(mapa_modulos.grafo(PASTA)), [])

    def test_mapa_dos_modulos_em_dia(self):
        with open(mapa_modulos.SAIDA, encoding="utf-8") as arquivo:
            self.assertEqual(arquivo.read(), mapa_modulos.documento(mapa_modulos.grafo(PASTA)), "Rode python scripts/mapa_modulos.py")

    def test_toda_decisao_tem_o_seu_registro(self):
        pasta = os.path.join(RAIZ, "docs", "decisoes")
        registros = sorted(n for n in os.listdir(pasta) if n.endswith(".md"))
        self.assertGreaterEqual(len(registros), 10)
        for nome in registros:
            with open(os.path.join(pasta, nome), encoding="utf-8") as arquivo:
                texto = arquivo.read()
            for parte in ("## Contexto", "## Decisão", "## Consequências"):
                self.assertIn(parte, texto, nome)


if __name__ == "__main__":
    unittest.main()
