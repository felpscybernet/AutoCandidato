"""4.16.0: proteção contra a escala zero da janela (uso real de 05/11, 22h35), teste A/B das legendas, supervisor de tarefas, auditor do
ambiente, 'Por que esta decisão?', relatórios do laboratório e o mapa dos módulos. Dados inventados; nada é enviado nem baixado."""
import os
import sys
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import customtkinter as ctk

import modules.auditoria_ambiente as auditoria
import modules.candidaturas as cand_db
import modules.central_gui as central_gui
import modules.config_manager as config_mgr
import modules.experimentos as experimentos
import modules.explicar_decisao as explicar
import modules.ia_cliente as ia
import modules.laboratorio_gui as laboratorio_gui
import modules.relatorios_laboratorio as relatorios
import modules.supervisor as supervisor
import modules.ui_tema as tema
import modules.vagas_whatsapp as vagas

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import mapa_modulos  # noqa: E402


def _janela(teste):
    root = tkinter.Tk()
    root.withdraw()
    teste.addCleanup(root.destroy)
    return root

def _dias_atras(dias, hora=10):
    return (datetime.now() - timedelta(days=dias)).replace(hour=hora, minute=0, second=0).strftime("%Y-%m-%d %H:%M:%S")


@unittest.skipUnless(sys.platform == "win32", "a escala do monitor só existe no Windows")
class TestEscalaDaJanela(unittest.TestCase):
    def test_escala_zero_vira_a_ultima_boa(self):
        tema.proteger_escala_da_janela()  # Idempotente: chamar de novo não embrulha duas vezes
        root = _janela(self)
        boa = ctk.ScalingTracker.get_window_dpi_scaling(root)
        self.assertGreater(boa, 0)
        import ctypes
        sem_monitor = mock.Mock()
        sem_monitor.GetDpiForMonitor = mock.Mock(return_value=1)  # Falha: as variáveis de DPI ficam em 0, como com a tela desligando
        with mock.patch.object(ctypes.windll, "shcore", sem_monitor):
            self.assertEqual(ctk.ScalingTracker.get_window_dpi_scaling(root), boa)
            outra = _janela(self)
            self.assertGreater(ctk.ScalingTracker.get_window_dpi_scaling(outra), 0)  # Janela sem histórico: a escala guardada ou 1


class TestVariavelForaDaJanela(unittest.TestCase):
    def test_variavel_liberada_fora_da_janela_nao_da_erro(self):
        import threading
        root = _janela(self)
        erros = []
        antigo = sys.unraisablehook
        sys.unraisablehook = lambda erro: erros.append(erro.exc_value)
        self.addCleanup(setattr, sys, "unraisablehook", antigo)
        guardadas = [tkinter.StringVar(root, value="x"), tkinter.BooleanVar(root, value=True)]
        linha = threading.Thread(target=guardadas.clear)  # A última referência some fora da linha da janela, como no coletor de lixo
        linha.start()
        linha.join()
        self.assertEqual(erros, [])
        tkinter.StringVar(root, value="y")  # Na linha da janela, tudo como antes


class TestExperimentos(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_sorteio_equilibrado_e_repetivel(self):
        for semente in (1, 7, 123456):
            versoes = [experimentos.versao_do_envio(semente, n) for n in range(200)]
            for bloco in range(100):
                self.assertEqual(sorted(versoes[2 * bloco:2 * bloco + 2]), ["A", "B"])
            self.assertEqual(versoes, [experimentos.versao_do_envio(semente, n) for n in range(200)])
        self.assertNotEqual([experimentos.versao_do_envio(1, n) for n in range(40)], [experimentos.versao_do_envio(2, n) for n in range(40)])

    def test_resultado_bayesiano(self):
        melhor = experimentos.analisar({"A": (100, 5), "B": (100, 30)}, semente=3, amostras=5000)
        self.assertTrue(melhor["suficiente"])
        self.assertGreater(melhor["chance_b_melhor"], 0.99)
        iguais = experimentos.analisar({"A": (100, 10), "B": (100, 10)}, semente=3, amostras=5000)
        self.assertTrue(0.4 < iguais["chance_b_melhor"] < 0.6)
        pouco = experimentos.analisar({"A": (12, 3), "B": (29, 9)}, semente=3, amostras=2000)
        self.assertFalse(pouco["suficiente"])
        self.assertIn("Dados ainda insuficientes", experimentos.texto_do_resultado(pouco))
        self.assertIn("Chance de a B ser melhor", experimentos.texto_do_resultado(melhor))

    def test_janela_de_sete_dias(self):
        agora = datetime(2026, 11, 20, 12, 0)
        envios = [{"versao": "A", "enviado_em": "2026-11-01 10:00:00", "resposta_em": "2026-11-03 09:00:00"},  # Respondeu em 2 dias
                  {"versao": "A", "enviado_em": "2026-11-01 10:00:00", "resposta_em": "2026-11-15 09:00:00"},  # Depois de 7 dias: não conta
                  {"versao": "B", "enviado_em": "2026-11-18 10:00:00", "resposta_em": None},  # Ainda dentro da janela: não entra
                  {"versao": "B", "enviado_em": "2026-11-18 10:00:00", "resposta_em": "2026-11-19 09:00:00"}]  # Respondeu rápido: entra
        self.assertEqual(experimentos.contagens(envios, agora), {"A": (2, 1), "B": (1, 1)})

    def test_um_por_tipo_e_a_legenda_sai_sorteada(self):
        with self.assertRaises(ValueError):
            experimentos.criar("Operacional", experimentos.modelo_atual("Operacional"))  # B igual à A
        exp = experimentos.criar("Operacional", "Bom dia! Vi a vaga de {nome_vaga} e posso começar já. Segue o currículo. {seu_primeiro_nome}")
        with self.assertRaises(ValueError):
            experimentos.criar("Operacional", "Outra versão")
        legendas = []
        for numero in range(4):
            vaga_id = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Repositor", empresa="Mercado Bom", categoria="Operacional",
                                                      whatsapp=f"55619000{numero:05d}", decisao=vagas.AGUARDANDO, texto="Repositor")
            enfileirados = []
            with mock.patch.object(vagas.wpp, "enfileirar_envio", side_effect=enfileirados.append), mock.patch.object(vagas, "_conferir_envio", return_value=""):
                vagas.enviar_pelo_whatsapp(cand_db.obter_vaga_recebida(vaga_id), vaga_id=vaga_id)
            envio, = enfileirados
            legendas.append(envio.texto)
            envio.ao_concluir(True, "ok")
        self.assertEqual(sum("Vi a vaga de Repositor e posso começar já" in l for l in legendas), 2)  # Dois de cada versão em quatro envios
        self.assertTrue(all("{nome_vaga}" not in l for l in legendas))
        envios = cand_db.experimento_envios(exp)
        self.assertEqual(sorted(e["versao"] for e in envios), ["A", "A", "B", "B"])
        campo = experimentos.promover(exp)
        self.assertEqual(config_mgr.get_config()[campo], cand_db.experimento_obter(exp)["texto_b"])
        self.assertEqual(cand_db.experimento_obter(exp)["estado"], experimentos.ENCERRADO)
        self.assertIsNone(experimentos.escolher("Operacional"))

    def test_tela(self):
        tela = laboratorio_gui.abrir_experimentos(_janela(self))
        tela["categoria"].set("TI")
        tela["criar"]()
        self.assertEqual([e["categoria"] for e in cand_db.experimentos_listar()], ["TI"])
        tela["tabela"].selection_set(tela["tabela"].get_children()[0])
        tela["mudar"](experimentos.PAUSADO)
        self.assertEqual(cand_db.experimentos_listar()[0]["estado"], experimentos.PAUSADO)
        tela["dialogo"].destroy()


class TestSupervisor(unittest.TestCase):
    def test_ativo_lento_e_parado(self):
        agora = datetime(2026, 11, 5, 23, 0)
        supervisor.batimento("Teste: ativo", 60, momento=agora - timedelta(seconds=30))
        supervisor.batimento("Teste: lento", 60, momento=agora - timedelta(seconds=120))
        supervisor.batimento("Teste: parado", 60, "conversa 'Rainha'", momento=agora - timedelta(minutes=30))
        self.addCleanup(lambda: [supervisor.esquecer(n) for n in ("Teste: ativo", "Teste: lento", "Teste: parado")])
        estados = {nome: estado for nome, estado, _, _ in supervisor.situacao(agora) if nome.startswith("Teste")}
        self.assertEqual(estados, {"Teste: ativo": supervisor.ATIVO, "Teste: lento": supervisor.LENTO, "Teste: parado": supervisor.PARADO})
        self.assertEqual(supervisor.situacao(agora)[0][0], "Teste: parado")  # As paradas primeiro
        supervisor.esquecer("Teste: parado")
        self.assertNotIn("Teste: parado", [n for n, *_ in supervisor.situacao(agora)])
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        texto = supervisor.texto(agora)
        self.assertIn("Envios pelo WhatsApp em andamento: 0", texto)
        self.assertIn("nunca interrompe", texto)


class TestAuditorDoAmbiente(unittest.TestCase):
    def test_relatorio(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        caminho = os.path.join(ambiente.pasta.name, "requirements.txt")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("customtkinter>=5.2  # janela\nrequests\npypdf>=4.0\nausente>=1.0\n")
        instaladas = {"customtkinter": {"nome": "customtkinter", "versao": "5.2.2", "requer_python": ">=3.7", "dependencias": ["darkdetect"], "nativos": []},
                      "darkdetect": {"nome": "darkdetect", "versao": "0.8", "requer_python": "", "dependencias": [], "nativos": []},
                      "requests": {"nome": "requests", "versao": "2.32", "requer_python": "", "dependencias": ["urllib3<3"], "nativos": []},
                      "urllib3": {"nome": "urllib3", "versao": "2.2", "requer_python": "", "dependencias": [], "nativos": []},
                      "pypdf": {"nome": "pypdf", "versao": "5.0", "requer_python": "", "dependencias": [], "nativos": []},
                      "pillow": {"nome": "pillow", "versao": "11.0", "requer_python": "", "dependencias": [], "nativos": ["_imaging.cp314-win_amd64.pyd"]}}
        dados = auditoria.relatorio(caminho, instaladas)
        self.assertEqual(dados["faltando"], ["ausente"])
        self.assertEqual(dados["sem_minimo"], ["requests"])
        self.assertEqual(dados["junto"], ["darkdetect", "urllib3"])
        self.assertEqual(dados["sobrando"], ["pillow"])
        self.assertEqual(dados["nativos"], [("pillow", ["_imaging.cp314-win_amd64.pyd"])])
        texto = auditoria.texto(dados)
        self.assertIn("pillow: _imaging", texto)
        self.assertGreater(len(auditoria.distribuicoes()), 5)  # O ambiente de verdade, só lendo


class TestPorQueEstaDecisao(unittest.TestCase):
    def test_explica_sem_efeito_nenhum(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        config_mgr._current_config.update(nota_minima_envio_automatico=50, whatsapp_modo=vagas.MODO_AUTOMATICO)
        vaga_id = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Repositor", empresa="Mercado Bom", email="rh@mercadobom.com.br", categoria="",
                                                  compatibilidade=30, decisao=vagas.IGNORADA, motivo="Compatibilidade 30/100, abaixo do mínimo de 50.",
                                                  texto="Vaga de repositor. Currículo para rh@mercadobom.com.br")
        golpe_id = cand_db.registrar_vaga_recebida(origem="Rainha", cargo="Digitador", email="rh@exemplo.com.br", compatibilidade=90, decisao=vagas.SUSPEITA,
                                                   texto="Digitador. Pague uma taxa de inscrição de R$ 50. Envie para rh@exemplo.com.br")
        antes = (len(cand_db.listar()), [cand_db.obter_vaga_recebida(i)["decisao"] for i in (vaga_id, golpe_id)])
        with mock.patch.object(ia, "gerar_json", side_effect=AssertionError("a explicação não chama a IA")):
            baixa = explicar.explicar(vaga_id)
            golpe = explicar.explicar(golpe_id)
        criterios = {criterio: (sinal, resultado) for sinal, criterio, resultado in baixa["criterios"]}
        self.assertEqual(criterios["Compatibilidade"][0], explicar.BARRA)
        self.assertIn("30/100", criterios["Compatibilidade"][1])
        self.assertEqual(baixa["agora"][0], vagas.IGNORADA)
        self.assertEqual({c: s for s, c, _ in golpe["criterios"]}["Golpe"], explicar.BARRA)
        self.assertEqual(golpe["agora"][0], vagas.SUSPEITA)
        self.assertEqual((len(cand_db.listar()), [cand_db.obter_vaga_recebida(i)["decisao"] for i in (vaga_id, golpe_id)]), antes)  # Nada mudou
        texto = explicar.texto(baixa)
        self.assertIn("Na hora: Ignorada", texto)
        self.assertIn("Só leitura", texto)
        tela = laboratorio_gui.abrir_por_que(_janela(self), vaga_id)
        tela["dialogo"].destroy()


class TestRelatoriosDoLaboratorio(unittest.TestCase):
    LOG = ("[05/11 22:34:17] Caixa de entrada: 52 e-mail(s)\nException in Tkinter callback\nZeroDivisionError: division by zero\n"
           "ZeroDivisionError: division by zero\n[05/11 18:40:00] WhatsApp: não foi possível abrir o Chrome: WebDriverException: Service chromedriver.exe "
           "unexpectedly exited. Status code was: 3221225794\n[05/11 20:34:46] Não consegui ler www.vagas.com.br (resposta 403).\n")

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_erros_conhecidos(self):
        achados = {titulo: (vezes, quando) for titulo, vezes, quando, _, _ in relatorios.erros_conhecidos(self.LOG)}
        self.assertEqual(achados["A janela leu escala zero do monitor"], (2, "05/11 22:34:17"))
        self.assertEqual(achados["O Chrome não conseguiu abrir (0xC0000142)"][0], 1)
        self.assertIn("Um site de vagas bloqueou a leitura (403)", achados)
        caminho = os.path.join(self.ambiente.pasta.name, "autocandidato.log")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("x" * 50 + self.LOG)
        self.assertTrue(relatorios.ler_log(caminho, maximo=len(self.LOG.encode("utf-8")) + 10).rstrip().endswith("(resposta 403)."))  # O Windows grava \r\n

    def test_versoes_uso_e_dia(self):
        relatorios.registrar_versao("4.15.0", datetime.now() - timedelta(days=10))
        relatorios.registrar_versao("4.15.0", datetime.now())  # Só a primeira vez conta
        cand_db.registrar_candidatura("rh@a.com.br", vaga="Caixa", data=_dias_atras(8))
        relatorios.registrar_versao("4.16.0", datetime.now() - timedelta(days=5))
        cand_db.alterar_status(cand_db.registrar_candidatura("rh@b.com.br", vaga="Repositor", data=_dias_atras(2)), cand_db.RESPONDEU)
        linhas = {versao: (envios, respostas) for versao, _, envios, respostas, _ in relatorios.comparacao_entre_versoes()}
        self.assertEqual(linhas, {"4.15.0": (1, "0%"), "4.16.0": (1, "100%")})
        relatorios.registrar_uso("🧩 Meus projetos")
        relatorios.registrar_uso("🧩 Meus projetos")
        usadas, paradas = relatorios.uso_das_ferramentas(["🧩 Meus projetos", "⚡ Ritmo da busca"])
        self.assertEqual((usadas, paradas), ([("🧩 Meus projetos", 2)], ["⚡ Ritmo da busca"]))
        c = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa")
        cand_db.adicionar_nota_evento(c, "Resposta de ana@lojaboa.com.br pelo (61) 90000-1234")
        dia = relatorios.linha_do_dia()
        self.assertTrue(any("[contato]" in texto for _, texto in dia))
        self.assertFalse(any("ana@lojaboa" in texto or "90000-1234" in texto for _, texto in dia))  # Sem contatos

    def test_dependencia_simulacao_e_ensaio(self):
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, limite_envios_automaticos_dia=1, nota_minima_envio_automatico=0)
        for numero in range(3):
            cand_db.registrar_vaga_recebida(origem="Rainha", cargo=f"Vaga {numero}", email=f"rh{numero}@empresa.com.br", compatibilidade=80, decisao=vagas.AGUARDANDO,
                                            texto=f"Vaga {numero}. Currículo para rh{numero}@empresa.com.br", leitura="IA" if numero else "Sem IA", prioridade=numero)
        simuladas = relatorios.simular_fila()
        self.assertEqual([d for _, _, d in simuladas], ["Enviaria agora", "esperaria amanhã (limite de 1 por dia)", "esperaria amanhã (limite de 1 por dia)"])
        self.assertIn("67% pela IA", relatorios.dependencia_da_ia()[0])
        self.assertTrue(all(isinstance(ligado, bool) for _, ligado in relatorios.recursos_em_ensaio()))
        texto = relatorios.texto_completo(os.path.join(self.ambiente.pasta.name, "nao_existe.log"), ["🧩 Meus projetos"])
        for titulo in ("DEPENDÊNCIA DA IA", "ERROS CONHECIDOS NO LOG", "SIMULAÇÃO", "COMPARAÇÃO ENTRE VERSÕES", "RECURSOS EM ENSAIO", "O DIA DE HOJE"):
            self.assertIn(titulo, texto)


class TestFerramentasEMapa(unittest.TestCase):
    def test_ferramentas_novas(self):
        ambiente = AmbienteDeTeste()
        self.addCleanup(ambiente.encerrar)
        janela = central_gui.abrir_ferramentas(_janela(self), {})
        for nome in ("🔀 Experimentos A/B", "🩺 Supervisor de tarefas", "🧰 Auditor do ambiente", "📊 Relatórios do laboratório"):
            self.assertIn(nome, janela["opcoes"])
        janela["dialogo"].destroy()

    def test_mapa_e_ciclos(self):
        self.assertEqual(mapa_modulos.ciclos({"a": ["b"], "b": ["c"], "c": ["a"], "d": ["a"]}), [("a", "b", "c")])
        self.assertEqual(mapa_modulos.main(["--conferir"]), 0)
        self.assertEqual(mapa_modulos.grupo("whatsapp_gui"), "Interface")
        self.assertEqual(mapa_modulos.grupo("camada_ia"), "IA")
        self.assertEqual(mapa_modulos.grupo("candidaturas"), "Dados")


if __name__ == "__main__":
    unittest.main()
