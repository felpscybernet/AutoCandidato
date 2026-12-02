"""Reparo, verificação da semana, pacote de dados, bandeja, modo demonstração e laboratório da IA."""
import json
import os
import subprocess
import sys
import tempfile
import tkinter
import unittest
import zipfile
from datetime import date, datetime, timedelta
from unittest import mock

import apoio
from apoio import AmbienteDeTeste

import modules.bandeja as bandeja
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.diagnostico as diagnostico
import modules.ia_cliente as ia
import modules.laboratorio_gui as laboratorio_gui
import modules.laboratorio_ia as laboratorio
import modules.manutencao as manutencao
import modules.proximas_acoes as proximas_acoes
import modules.relatorios as relatorios
import modules.registro_envios as registro
import modules.vagas_whatsapp as vagas

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANUNCIO = "Vaga de auxiliar administrativo. Salário R$ 1.800,00. CLT. Enviar currículo para rh@lojaboa.com.br ou (61) 90000-1928 até 05/11/2026."


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.pasta = self.ambiente.pasta.name

    def tearDown(self):
        self.ambiente.encerrar()

    def _vaga(self, **campos):
        padrao = dict(cargo="Auxiliar Administrativo", empresa="Loja Boa", email="rh@lojaboa.com.br", texto=ANUNCIO, decisao=vagas.AGUARDANDO, motivo="Revise", leitura="IA", categoria="Administrativo")
        return cand_db.registrar_vaga_recebida(**{**padrao, **campos})


class TestReparo(Base):
    PROCESSOS = [{"ProcessId": 10, "CommandLine": r'"chrome.exe" --user-data-dir=D:\app\whatsapp-profile --no-first-run'},
                 {"ProcessId": 11, "CommandLine": r'"chrome.exe" --type=renderer --user-data-dir=D:\app\whatsapp-profile'},
                 {"ProcessId": 12, "CommandLine": r'"chrome.exe" --profile-directory=Default'},
                 {"ProcessId": 13, "CommandLine": None}]

    def test_so_o_chrome_do_app_e_encerrado(self):
        self.assertEqual(manutencao.chrome_preso([r"D:\app\whatsapp-profile"], self.PROCESSOS), [10])

    def test_com_o_monitor_ligado_nao_mexe_no_chrome(self):
        with mock.patch.object(manutencao.wpp, "monitoramento_ativo", return_value=True), mock.patch.object(manutencao, "_processos_do_chrome") as listar, mock.patch.object(manutencao, "_encerrar") as encerrar:
            situacao, _, detalhe = manutencao._reparar_chrome()
        self.assertEqual(situacao, manutencao.AVISO)
        self.assertIn("Pare o monitoramento", detalhe)
        listar.assert_not_called()
        encerrar.assert_not_called()

    def test_encerra_o_que_esta_preso(self):
        with mock.patch.object(manutencao, "chrome_preso", return_value=[10]), mock.patch.object(manutencao, "_encerrar") as encerrar:
            self.assertIn("1 janela", manutencao._reparar_chrome()[2])
        encerrar.assert_called_once_with([10])

    def test_banco_e_compactado_sem_perder_nada(self):
        candidatura = cand_db.registrar_candidatura("a@b.com", vaga="Caixa")
        self.assertEqual(manutencao._reparar_banco()[0], manutencao.OK)
        self.assertEqual(cand_db.obter(candidatura)["vaga"], "Caixa")

    def test_so_apaga_temporario_antigo(self):
        antigo, novo, outro = (os.path.join(self.pasta, n) for n in ("a.tmp", "b.tmp", "c.txt"))
        for caminho in (antigo, novo, outro):
            open(caminho, "w").close()
        os.utime(antigo, (0, 0))
        self.assertIn("1 apagado", manutencao._limpar_temporarios(self.pasta)[2])
        self.assertFalse(os.path.exists(antigo))
        self.assertTrue(os.path.exists(novo) and os.path.exists(outro))

    def test_conexao_sem_resposta_e_aviso(self):
        with mock.patch.object(manutencao.socket, "create_connection", side_effect=OSError()):
            self.assertTrue(all(r[0] == manutencao.AVISO for r in manutencao.conexoes()))


class TestVerificacaoDaSemana(Base):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(diagnostico, "verificar_sistema", return_value=[(diagnostico.OK, "Google Chrome (WhatsApp)", "instalado")])
        patch.start()
        self.addCleanup(patch.stop)

    def test_gera_o_boletim_uma_vez_por_semana(self):
        momento = datetime(2026, 11, 1, 10, 0)
        self.assertTrue(manutencao.verificacao_semanal(momento))
        self.assertIsNone(manutencao.verificacao_semanal(momento + timedelta(days=3)))
        self.assertTrue(manutencao.verificacao_semanal(momento + timedelta(days=8)))

    def test_pdf_de_teste_e_gerado_de_verdade(self):
        self.assertEqual(manutencao._conferir_pdf()[0], manutencao.OK)

    def test_sem_copia_avisa(self):
        self.assertEqual(manutencao._conferir_backup(datetime.now())[0], manutencao.AVISO)

    def test_copia_corrompida_e_problema_e_vira_acao(self):
        pasta = os.path.join(self.pasta, cand_db.PASTA_BACKUPS)
        os.makedirs(pasta)
        with open(os.path.join(pasta, "candidaturas_2026-11-01_100000_000000.db"), "wb") as arquivo:
            arquivo.write(b"lixo")
        manutencao.verificacao_semanal(forcar=True)
        self.assertIn("Cópia de segurança", dict(manutencao.problemas_do_boletim()))
        acoes = [a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.MANUTENCAO]
        self.assertEqual(acoes[0]["titulo"], "Cópia de segurança")

    def test_chrome_desatualizado_ou_sem_erro_nao_vira_acao(self):
        manutencao.verificacao_semanal(forcar=True)
        self.assertFalse(any(a["tipo"] == proximas_acoes.MANUTENCAO for a in proximas_acoes.listar()))

    def test_relatorio_nao_tem_segredo(self):
        with mock.patch.object(diagnostico, "verificar_sistema", return_value=[(diagnostico.OK, "Perfil", "pronto para enviar")]):
            texto = manutencao.texto(manutencao.verificacao())
        self.assertNotIn("senha-app", texto)


class TestPacoteDeDados(Base):
    def _exportar(self, nome="pacote.zip"):
        cand_db.registrar_candidatura("a@b.com", vaga="Caixa")
        pasta_registro = os.path.join(self.pasta, registro.PASTA)
        os.makedirs(pasta_registro, exist_ok=True)
        with open(os.path.join(pasta_registro, "abc_cv.pdf"), "wb") as arquivo:
            arquivo.write(b"%PDF")
        caminho = os.path.join(self.pasta, nome)
        relatorios.exportar_tudo(caminho)
        return caminho

    def _reescrever(self, caminho, alterar):
        with zipfile.ZipFile(caminho) as origem:
            itens = {n: origem.read(n) for n in origem.namelist()}
        alterar(itens)
        with zipfile.ZipFile(caminho, "w") as destino:
            for nome, conteudo in itens.items():
                destino.writestr(nome, conteudo)

    def test_pacote_nao_leva_senha_nem_chave(self):
        with zipfile.ZipFile(self._exportar()) as pacote:
            nomes = pacote.namelist()
            manifesto = json.loads(pacote.read("manifesto.json"))
        self.assertFalse(any(n in nomes for n in ("config.json", "profiles.json")))
        self.assertEqual(manifesto["candidaturas"], 1)
        self.assertEqual(manifesto["versao_do_banco"], cand_db.VERSAO_ESQUEMA)

    def test_exportar_e_importar_traz_tudo_de_volta(self):
        caminho = self._exportar()
        cand_db.excluir(cand_db.listar()[0]["id"])
        os.remove(os.path.join(self.pasta, registro.PASTA, "abc_cv.pdf"))
        preventiva = relatorios.importar_tudo(caminho)
        self.assertEqual(len(cand_db.listar()), 1)
        self.assertTrue(os.path.exists(os.path.join(self.pasta, registro.PASTA, "abc_cv.pdf")))
        self.assertTrue(os.path.exists(preventiva))

    def test_pacote_alterado_e_recusado_sem_mexer_em_nada(self):
        caminho = self._exportar()
        self._reescrever(caminho, lambda itens: itens.__setitem__("candidaturas.db", itens["candidaturas.db"] + b"x"))
        with self.assertRaises(ValueError) as erro:
            relatorios.importar_tudo(caminho)
        self.assertIn("não confere", str(erro.exception))
        self.assertEqual(len(cand_db.listar()), 1)

    def test_versao_mais_nova_e_recusada(self):
        caminho = self._exportar()
        self._reescrever(caminho, lambda itens: itens.__setitem__("manifesto.json", json.dumps({**json.loads(itens["manifesto.json"]), "versao_do_banco": 999})))
        with self.assertRaises(ValueError) as erro:
            relatorios.importar_tudo(caminho)
        self.assertIn("mais nova", str(erro.exception))

    def test_zip_qualquer_e_recusado(self):
        caminho = os.path.join(self.pasta, "outro.zip")
        with zipfile.ZipFile(caminho, "w") as pacote:
            pacote.writestr("foto.txt", "x")
        with self.assertRaises(ValueError):
            relatorios.importar_tudo(caminho)

    def test_caminho_estranho_dentro_do_zip_nao_sai_da_pasta(self):
        caminho = self._exportar()
        self._reescrever(caminho, lambda itens: itens.__setitem__("../../fora.txt", b"x"))
        relatorios.importar_tudo(caminho)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(os.path.dirname(self.pasta)), "fora.txt")))


class TestBandeja(unittest.TestCase):
    def setUp(self):
        config_mgr._current_config.update(minimizar_para_bandeja=True)
        self.addCleanup(config_mgr._current_config.clear)
        self.addCleanup(lambda: setattr(bandeja, "_icone", None))

    def test_desligada_nao_cria_icone(self):
        config_mgr._current_config["minimizar_para_bandeja"] = False
        self.assertFalse(bandeja.iniciar("t", "i.ico", None, None))

    def test_sem_a_biblioteca_o_app_segue_normal(self):
        with mock.patch.object(bandeja, "disponivel", return_value=False):
            self.assertFalse(bandeja.ligada())
            self.assertFalse(bandeja.iniciar("t", "i.ico", None, None))

    def test_icone_que_falha_nao_conta_como_ativo(self):
        import pystray
        with mock.patch.object(pystray, "Icon", side_effect=OSError("sem bandeja")), mock.patch("PIL.Image.open"):
            self.assertFalse(bandeja.iniciar("t", "i.ico", None, None))
        self.assertFalse(bandeja.ativa())

    def test_fechar_a_janela_so_esconde_com_o_icone_de_verdade(self):
        self.assertFalse(bandeja.ativa())
        bandeja._icone = mock.Mock()
        self.assertTrue(bandeja.ativa())

    def test_aviso_sem_icone_nao_quebra(self):
        self.assertFalse(bandeja.avisar("t", "m"))

    def test_aviso_importante_aparece_no_windows_mesmo_sem_email(self):
        import modules.notificacoes as notificacoes
        config_mgr._current_config.update(notificar_por_email=False, telegram_token="", telegram_chat_id="")
        bandeja._icone = mock.Mock()
        self.assertFalse(notificacoes.notificar("📅 Entrevista", "Amanhã às 14h"))
        bandeja._icone.notify.assert_called_once_with("Amanhã às 14h", "📅 Entrevista")

    def test_aviso_comprido_e_cortado_para_o_windows_aceitar(self):
        bandeja._icone = mock.Mock()
        bandeja.avisar("t" * 100, "m" * 1000)
        mensagem, titulo = bandeja._icone.notify.call_args.args
        self.assertEqual((len(mensagem), len(titulo)), (bandeja.MAX_MENSAGEM, bandeja.MAX_TITULO))

    def test_icone_e_encerrado(self):
        icone = mock.Mock()
        bandeja._icone = icone
        self.assertTrue(bandeja.avisar("Título", "Mensagem"))
        icone.notify.assert_called_once_with("Mensagem", "Título")
        bandeja.encerrar()
        icone.stop.assert_called_once()
        self.assertIsNone(bandeja._icone)

    def test_menu_do_icone_tem_abrir_e_sair(self):
        import pystray
        abriu, saiu = mock.Mock(), mock.Mock()
        with mock.patch.object(pystray, "Icon") as icone, mock.patch("PIL.Image.open"), mock.patch.object(bandeja, "na_ui", side_effect=lambda f: f()):
            self.assertTrue(bandeja.iniciar("AutoCandidato", "i.ico", abriu, saiu))
            itens = list(icone.call_args.args[3].items)
            self.assertEqual([item.text for item in itens], ["Abrir o AutoCandidato", "Sair (fechar de vez)"])
            self.assertTrue(itens[0].default)  # Clicar no ícone abre a janela
            itens[0](icone.return_value)
            itens[1](icone.return_value)
        abriu.assert_called_once()
        saiu.assert_called_once()

    def test_escondido_so_enquanto_a_janela_esta_no_icone(self):
        self.addCleanup(bandeja.marcar_escondido, False)
        self.assertFalse(bandeja.escondido())
        bandeja.marcar_escondido(True)
        self.assertTrue(bandeja.escondido())
        bandeja.marcar_escondido(False)
        self.assertFalse(bandeja.escondido())

    @unittest.skipUnless(sys.platform == "win32", "sinal do Windows")
    def test_abrir_de_novo_pede_a_janela_para_a_copia_aberta(self):
        """Com o app escondido no ícone, abrir pelo atalho tem que trazer a janela de volta (antes só a janela visível voltava)."""
        pasta = tempfile.mkdtemp(prefix="sinal_teste_")
        self.addCleanup(os.rmdir, pasta)
        self.assertFalse(bandeja.pedir_para_mostrar(pasta))  # Nenhuma cópia aberta com o sinal
        sinal = bandeja.criar_sinal(pasta)
        self.assertTrue(sinal)
        self.assertFalse(bandeja.pediram_para_mostrar(sinal))
        self.assertTrue(bandeja.pedir_para_mostrar(pasta))
        self.assertTrue(bandeja.pediram_para_mostrar(sinal))
        self.assertFalse(bandeja.pediram_para_mostrar(sinal))  # Um pedido, uma vez
        self.assertFalse(bandeja.pediram_para_mostrar(None))


class TestModoDemonstracao(unittest.TestCase):
    ROTEIRO = """
import json, os, socket, sys
sys.argv = ["main_app.py", "--demo"]
sys.path.insert(0, {raiz!r})
os.environ.update(GEMINI_API_KEY="chave-real", EMAIL_APP_PASSWORD="senha-real")
import main_app
import modules.candidaturas as cand_db, modules.email_manager as email_mgr, modules.gemini_api as gemini, modules.whatsapp_automation as wpp, modules.profile_manager as profile_mgr
import modules.post_navegador as post_navegador
import modules.linkedin_automacao as linkedin_automacao
root = main_app.construir_app()
ok, detalhe, _ = email_mgr.enviar_mensagem({{"email_usuario": "pessoa@exemplo.com", "email_senha": "x", "curriculo_path": "", "_nome_perfil": "Demonstração"}}, "rh@exemplo.com", "A", "B", "M", anexar_curriculo=False)
try:
    socket.create_connection(("example.com", 80), timeout=2)
    internet = True
except OSError:
    internet = False
print("RESULTADO" + json.dumps({{"pasta": os.getcwd(), "titulo": root.title(), "candidaturas": len(cand_db.listar()), "envio": ok, "internet": internet, "gemini": gemini.gemini_configurado(),
                               "cofre": profile_mgr.keyring is None, "propostas": len(cand_db.propostas_listar()), "post": post_navegador.publicar("Texto", clicar=True)[0],
                               "trocar": linkedin_automacao.trocar_de_conta()}}))
root.destroy()
"""

    def test_roda_isolado_com_dados_ficticios_e_sem_internet(self):
        saida = subprocess.run([sys.executable, "-c", self.ROTEIRO.format(raiz=RAIZ)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=tempfile.gettempdir(),
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        linha = next((l for l in saida.stdout.splitlines() if l.startswith("RESULTADO")), None)
        self.assertIsNotNone(linha, saida.stdout[-800:] + saida.stderr[-1500:])
        dados = json.loads(linha[len("RESULTADO"):])
        self.assertNotEqual(os.path.normcase(dados["pasta"]), os.path.normcase(RAIZ))
        self.assertIn("MODO DEMONSTRAÇÃO", dados["titulo"])
        self.assertGreaterEqual(dados["candidaturas"], 6)
        self.assertEqual(dados["propostas"], 1)
        self.assertFalse(dados["envio"])
        self.assertFalse(dados["internet"])
        self.assertFalse(dados["gemini"])
        self.assertTrue(dados["cofre"])
        self.assertEqual(dados["post"], "não")  # O robô do post nem abre o LinkedIn
        self.assertIn("modo demonstração", dados["trocar"])  # Nem a troca de conta do LinkedIn apaga ou abre algo
        self.assertFalse(os.path.exists(os.path.join(RAIZ, "candidaturas.db")))


class TestLaboratorio(Base):
    def test_reler_mostra_a_diferenca_e_nao_muda_a_vaga(self):
        vaga_id = self._vaga()
        lida = {"cargo": "Auxiliar Administrativo", "empresa": "Loja Boa Ltda", "local": "Taguatinga", "email": "rh@lojaboa.com.br", "whatsapp": "", "categoria": "Administrativo"}
        with mock.patch.object(vagas, "analisar_com_ia", return_value=[lida]):
            resultado = laboratorio.reler(cand_db.obter_vaga_recebida(vaga_id))
        self.assertEqual(resultado["diferencas"], [("Empresa", "Loja Boa", "Loja Boa Ltda"), ("Local", "", "Taguatinga")])
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["empresa"], "Loja Boa")
        self.assertEqual(len(cand_db.analises_da_vaga(vaga_id)), 1)

    def test_aplicar_muda_e_o_historico_fica(self):
        vaga_id = self._vaga()
        lida = {"cargo": "Auxiliar", "empresa": "Outra", "local": "", "email": "", "whatsapp": "", "categoria": ""}
        with mock.patch.object(vagas, "analisar_com_ia", return_value=[lida]):
            resultado = laboratorio.reler(cand_db.obter_vaga_recebida(vaga_id))
        laboratorio.aplicar(vaga_id, resultado["depois"])
        self.assertEqual(cand_db.obter_vaga_recebida(vaga_id)["empresa"], "Outra")
        self.assertIn("Loja Boa", cand_db.analises_da_vaga(vaga_id)[0]["antes"])

    def test_aplicar_nao_apaga_o_contato(self):
        vaga_id = self._vaga()
        laboratorio.aplicar(vaga_id, {"cargo": "Auxiliar", "email": "", "whatsapp": ""})
        vaga = cand_db.obter_vaga_recebida(vaga_id)
        self.assertEqual((vaga["cargo"], vaga["email"]), ("Auxiliar", "rh@lojaboa.com.br"))

    def test_comparar_usa_cada_provedor_sem_cair_no_outro(self):
        vaga = cand_db.obter_vaga_recebida(self._vaga())
        usados = []

        def ler(texto):
            usados.append(ia.provedor())
            if ia.provedor() == ia.CLAUDE:
                raise ia.IAErro("sem créditos")
            return [{"cargo": "Auxiliar Administrativo", "empresa": "Loja Boa"}]
        with mock.patch.object(vagas, "analisar_com_ia", side_effect=ler):
            resultado = laboratorio.comparar_provedores(vaga)
        self.assertEqual(usados, [ia.GEMINI, ia.CLAUDE])
        self.assertIn("sem créditos", resultado[ia.CLAUDE])
        self.assertEqual(ia.provedor(), ia.GEMINI)

    def test_diferenca_entre_provedores_fica_marcada(self):
        texto = laboratorio.texto_da_comparacao({"Gemini": {"cargo": "A", "empresa": "X", "local": "", "email": "", "whatsapp": "", "categoria": ""},
                                                 "Claude": {"cargo": "A", "empresa": "Y", "local": "", "email": "", "whatsapp": "", "categoria": ""}})
        self.assertIn("≠ Empresa: Gemini: X  |  Claude: Y", texto)
        self.assertIn("  Cargo: Gemini: A  |  Claude: A", texto)

    def test_provedor_forcado_nao_usa_a_reserva(self):
        config_mgr._current_config["ia_trocar_provedor_se_falhar"] = True
        erro = ia.gemini.GeminiErro("sobrecarga")
        erro.indisponivel = True
        with ia.com_provedor(ia.GEMINI), mock.patch.object(ia, "_configurado", return_value=True), self.assertRaises(ia.IAErro):
            ia._executar(mock.Mock(side_effect=erro))

    def test_versao_nova_so_nasce_quando_o_prompt_muda(self):
        self.assertEqual(laboratorio.registrar_versoes(), 5)
        self.assertEqual(laboratorio.registrar_versoes(), 0)
        with mock.patch.object(laboratorio, "_impressao", return_value=("novaversao", "texto")):
            self.assertEqual(laboratorio.registrar_versoes(), 1)  # Todas viram a mesma versão neste teste
        self.assertEqual(len(laboratorio.versoes()), 6)

    def test_versoes_contam_as_vagas_lidas(self):
        laboratorio.registrar_versoes()
        self._vaga(compatibilidade=60)
        self._vaga(compatibilidade=80)
        linha = next(v for v in laboratorio.versoes() if v["tarefa"] == "Leitura de vagas")
        self.assertEqual((linha["vagas"], linha["nota_media"]), (2, 70))

    def test_medicao_calcula_por_campo_e_por_modelo(self):
        um, dois = self._vaga(), self._vaga()
        laboratorio.avaliar(um, {"cargo": "Certo", "empresa": "Errado"}, "Gemini")
        laboratorio.avaliar(dois, {"cargo": "Parcial", "empresa": "Errado"}, "Gemini")
        self.assertEqual(laboratorio.metricas(), {"Gemini": {"cargo": (75, 2), "empresa": (0, 2)}})
        self.assertIn("Cargo 75% (2)", laboratorio.texto_das_metricas())

    def test_amostra_nao_repete_o_que_ja_foi_conferido(self):
        conferida, outra = self._vaga(), self._vaga()
        sem_ia = self._vaga(leitura="Sem IA")
        laboratorio.avaliar(conferida, {"cargo": "Certo"})
        self.assertEqual([v["id"] for v in laboratorio.amostra()], [outra])
        self.assertNotIn(sem_ia, [v["id"] for v in laboratorio.amostra()])

    def test_sem_medicao_diz_isso(self):
        self.assertEqual(laboratorio.texto_das_metricas(), "Nenhuma leitura conferida ainda.")

    def test_caso_real_sai_sem_contato(self):
        caminho = laboratorio.salvar_caso({"texto": ANUNCIO}, os.path.join(self.pasta, "casos"), date(2026, 11, 1))
        with open(caminho, encoding="utf-8") as arquivo:
            caso = json.load(arquivo)
        self.assertNotIn("rh@lojaboa", caso["texto"])
        self.assertNotIn("90000-1928", caso["texto"])
        self.assertEqual(caso["esperado"]["prazo"], "2026-11-05")
        self.assertEqual(caso["esperado"]["contrato"], "CLT")

    def test_ia_cliente_volta_ao_normal_mesmo_com_erro(self):
        with self.assertRaises(ValueError), ia.com_provedor(ia.CLAUDE):
            raise ValueError()
        self.assertEqual(ia.provedor(), ia.GEMINI)


class TestTelas(Base):
    def setUp(self):
        super().setUp()
        self.root = tkinter.Tk()
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()
        super().tearDown()

    def test_laboratorio_da_vaga_mostra_a_diferenca(self):
        vaga = cand_db.obter_vaga_recebida(self._vaga())
        refs = laboratorio_gui.abrir_vaga(self.root, vaga)
        refs["mostrar_releitura"]({"depois": {"empresa": "Nova"}, "diferencas": [("Empresa", "Loja Boa", "Nova")]})
        self.assertTrue(refs["botao_aplicar"].winfo_manager())
        refs["aplicar"]()
        self.assertEqual(cand_db.obter_vaga_recebida(vaga["id"])["empresa"], "Nova")

    def test_medicao_pela_tela(self):
        self._vaga()
        refs = laboratorio_gui.abrir_medicao(self.root)
        refs["respostas"]["empresa"].set("Errado")
        refs["salvar"]()
        self.assertIn("Empresa 0%", refs["metricas"].cget("text"))

    def test_versoes_e_manutencao_abrem(self):
        laboratorio.registrar_versoes()
        self.assertEqual(len(laboratorio_gui.abrir_versoes(self.root)["tabela"].get_children()), 5)
        self.assertTrue(laboratorio_gui.abrir_reparo(self.root)["dialogo"].winfo_exists())
        self.assertTrue(laboratorio_gui.abrir_verificacao(self.root)["dialogo"].winfo_exists())

    def test_cobertura_sem_relatorio_explica(self):
        self.assertIn("tests/cobertura.py", laboratorio_gui.texto_da_cobertura("nao_existe.json"))

    def test_cobertura_mostra_o_menos_coberto_primeiro(self):
        caminho = os.path.join(self.pasta, "c.json")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump({"data": "2026-11-01", "total": 70, "modulos": {"a.py": 90, "b.py": 40}}, arquivo)
        texto = laboratorio_gui.texto_da_cobertura(caminho)
        self.assertLess(texto.index("b.py"), texto.index("a.py"))


if __name__ == "__main__":
    unittest.main()
