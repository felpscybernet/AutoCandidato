"""4.20.0: colar no formulário pelo atalho (Ctrl+Alt+Shift+D para os seus dados, Ctrl+Alt+Shift+R para a resposta da pergunta copiada).
Nos testes nenhuma tecla vai para o Windows (ela cairia no programa que você está usando) e a área de transferência de verdade não é
tocada: o teclado e a cópia são falsos."""
import ctypes
import threading
import tkinter
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.atalho_global as atalho_global
import modules.bandeja as bandeja
import modules.barra_de_copia as barra
import modules.config_manager as config_mgr
import modules.injetor_teclado as injetor
import modules.modo_inscricao as modo_inscricao

VK_RETURN = 0x0D
CAMPOS = [("Nome", "Maria Silva"), ("E-mail", "eu@gmail.com"), ("Telefone", "(61) 99999-0000"), ("Onde moro", "Taguatinga - DF")]


class TecladoFalso:
    """Guarda o que o app copiaria e as teclas que ele mandaria ao Windows."""
    def __init__(self, frente=111):
        self.teclas, self.copiados, self.frente = [], [], [frente]

    def mandar(self, sequencia):
        self.teclas.extend(sequencia)
        return len(sequencia)

    def copiar(self, texto):
        self.copiados.append(texto)

    def ligar(self, teste, apertadas=None):
        """Troca o Windows pelo falso até o fim do teste. `apertadas`: quantas olhadas as teclas do atalho continuam apertadas."""
        olhadas = {"n": 0}

        def apertada(_vk):
            olhadas["n"] += 1
            return apertadas is not None and (apertadas == "sempre" or olhadas["n"] <= apertadas)
        for p in (mock.patch.object(injetor, "_mandar_teclas", side_effect=self.mandar), mock.patch.object(injetor, "copiar", side_effect=self.copiar),
                  mock.patch.object(injetor, "_tecla_apertada", side_effect=apertada), mock.patch.object(injetor, "janela_da_frente", side_effect=lambda: self.frente[0]),
                  mock.patch.object(injetor, "janela_do_app", side_effect=lambda janela: janela == "app"), mock.patch.object(injetor, "_dormir")):
            p.start()
            teste.addCleanup(p.stop)
        return self

    def nunca_apertou_enter(self):
        return all(vk != VK_RETURN for vk, _ in self.teclas)


class TestQualDadoVemAgora(unittest.TestCase):
    def setUp(self):
        injetor.recomecar()
        self.addCleanup(injetor.recomecar)

    def test_um_dado_por_aperto_e_depois_do_ultimo_volta_ao_primeiro(self):
        tirados = [injetor.tirar_proximo(CAMPOS, agora=100 + i)[1] for i in range(5)]
        self.assertEqual(tirados, ["Nome", "E-mail", "Telefone", "Onde moro", "Nome"])

    def test_cinco_minutos_parado_recomeca_do_nome(self):
        injetor.tirar_proximo(CAMPOS, agora=100)
        injetor.tirar_proximo(CAMPOS, agora=101)
        self.assertEqual(injetor.proximo(CAMPOS, agora=102)[1], "Telefone")
        self.assertEqual(injetor.proximo(CAMPOS, agora=101 + injetor.MINUTOS_PARA_RECOMECAR * 60 + 1)[1], "Nome")

    def test_as_setas_da_barra_escolhem_o_proximo(self):
        self.assertEqual(injetor.apontar(-1, len(CAMPOS), agora=100), 3)  # ◀ no primeiro: vai para o último
        self.assertEqual(injetor.tirar_proximo(CAMPOS, agora=101)[1], "Onde moro")

    def test_sem_dados_nao_ha_o_que_colar(self):
        self.assertIsNone(injetor.tirar_proximo([]))
        self.assertIsNone(injetor.proximo([]))

    def test_em_sequencia_so_nome_email_e_telefone_que_existem(self):
        self.assertEqual(injetor.em_sequencia([("E-mail", "eu@gmail.com"), ("LinkedIn", "x"), ("Nome", "Maria")]), ["Maria", "eu@gmail.com"])


class TestColar(unittest.TestCase):
    def test_cola_com_ctrl_v_e_nunca_aperta_enter(self):
        teclado = TecladoFalso().ligar(self)
        self.assertEqual(injetor.colar("Maria Silva"), (True, ""))
        self.assertEqual(teclado.copiados, ["Maria Silva"])
        self.assertEqual(teclado.teclas, list(injetor.CTRL_V))
        self.assertTrue(teclado.nunca_apertou_enter())

    def test_espera_voce_soltar_as_teclas_do_atalho(self):
        teclado = TecladoFalso().ligar(self, apertadas=12)
        self.assertTrue(injetor.colar("Maria Silva")[0])
        self.assertEqual(teclado.teclas, list(injetor.CTRL_V))

    def test_teclas_presas_nao_cola_mas_deixa_copiado(self):
        teclado = TecladoFalso().ligar(self, apertadas="sempre")
        with mock.patch.object(injetor, "ESPERA_SOLTAR_SEG", 0.05):
            ok, motivo = injetor.colar("Maria Silva")
        self.assertFalse(ok)
        self.assertIn("apertadas", motivo)
        self.assertEqual((teclado.copiados, teclado.teclas), (["Maria Silva"], []))

    def test_resposta_que_demorou_nao_cai_em_outra_janela(self):
        teclado = TecladoFalso(frente=222).ligar(self)
        ok, motivo = injetor.colar("Minha pretensão é R$ 2.000", janela=111)
        self.assertEqual((ok, motivo), (False, "a janela da frente mudou"))
        self.assertEqual(teclado.teclas, [])
        self.assertEqual(teclado.copiados, ["Minha pretensão é R$ 2.000"])  # Fica pronta para o seu Ctrl+V

    def test_janela_do_proprio_app_nao_recebe_a_colagem(self):
        """Na página Analisar vaga, o Ctrl+V do app analisaria a área de transferência: com o app na frente, o dado só fica copiado."""
        teclado = TecladoFalso(frente="app").ligar(self)
        ok, motivo = injetor.colar("Maria Silva")
        self.assertFalse(ok)
        self.assertIn("próprio app", motivo)
        self.assertEqual((teclado.copiados, teclado.teclas), (["Maria Silva"], []))

    def test_a_janela_do_app_e_reconhecida_pelo_processo(self):
        self.assertFalse(injetor.janela_do_app(None))
        if injetor.sys.platform == "win32":
            root = tkinter.Tk()
            root.withdraw()
            self.addCleanup(root.destroy)
            root.update()
            janela = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
            self.assertTrue(injetor.janela_do_app(janela))
            self.assertFalse(injetor.janela_do_app(ctypes.windll.user32.GetShellWindow()))  # A área de trabalho é do Windows

    def test_texto_vazio_nao_aperta_nada(self):
        teclado = TecladoFalso().ligar(self)
        self.assertEqual(injetor.colar("   "), (False, "nada para colar"))
        self.assertEqual((teclado.copiados, teclado.teclas), ([], []))

    def test_windows_que_recusa_as_teclas_vira_motivo(self):
        TecladoFalso().ligar(self)
        with mock.patch.object(injetor, "_mandar_teclas", return_value=0):
            ok, motivo = injetor.colar("Maria Silva")
        self.assertFalse(ok)
        self.assertIn("administrador", motivo)

    def test_em_sequencia_tab_entre_os_dados_e_nenhum_enter(self):
        teclado = TecladoFalso().ligar(self)
        self.assertEqual(injetor.colar_em_sequencia(["Maria Silva", "eu@gmail.com", "(61) 99999-0000"]), (True, ""))
        self.assertEqual(teclado.copiados, ["Maria Silva", "eu@gmail.com", "(61) 99999-0000"])
        self.assertEqual(teclado.teclas, list(injetor.CTRL_V + injetor.TAB + injetor.CTRL_V + injetor.TAB + injetor.CTRL_V))
        self.assertTrue(teclado.nunca_apertou_enter())

    def test_sequencia_para_se_voce_mudar_de_janela(self):
        teclado = TecladoFalso().ligar(self)
        original = teclado.mandar

        def mandar_e_mudar(sequencia):
            teclado.frente[0] = 333  # Depois do primeiro Ctrl+V, você clicou em outro programa
            return original(sequencia)
        with mock.patch.object(injetor, "_mandar_teclas", side_effect=mandar_e_mudar):
            ok, motivo = injetor.colar_em_sequencia(["Maria Silva", "eu@gmail.com"])
        self.assertFalse(ok)
        self.assertIn("mudou", motivo)
        self.assertEqual(teclado.copiados, ["Maria Silva"])
        self.assertNotIn(injetor.TAB[0], teclado.teclas)


class TestAtalhosDoFormulario(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        config_mgr._current_config.update(meu_telefone="(61) 99999-0000", minha_regiao="Taguatinga - DF")
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.teclado = TecladoFalso().ligar(self)
        self.avisos = []
        for p in (mock.patch.object(injetor, "executar_em_thread", side_effect=lambda f: f()), mock.patch.object(injetor, "na_ui", side_effect=lambda f, *a: f(*a)),
                  mock.patch.object(bandeja, "avisar", side_effect=lambda titulo, texto: self.avisos.append((titulo, texto)) or True)):
            p.start()
            self.addCleanup(p.stop)
        self.assertEqual([tecla for tecla, _ in injetor.atalhos(self.root)], [injetor.VK_D, injetor.VK_R])
        injetor.recomecar()
        self.addCleanup(injetor.recomecar)

    def _abrir_barra(self):
        janela = barra.abrir(self.root, {"seu_nome_completo": "Maria Silva", "email_usuario": "eu@gmail.com"}, vaga={"categoria": "Operacional", "cargo": "Repositor"})
        self.addCleanup(lambda: janela.winfo_exists() and janela.destroy())
        return janela

    def test_dados_cola_o_proximo_e_a_barra_mostra_o_seguinte(self):
        self._abrir_barra()
        refs = barra._janela["refs"]
        self.assertEqual(refs["proximo_do_atalho"].cget("text"), "⌨ Próximo: Nome")
        with mock.patch.object(injetor, "print_log") as log:
            injetor.ao_apertar_dados()
            injetor.ao_apertar_dados()
        self.assertEqual(self.teclado.copiados, ["Maria Silva", "eu@gmail.com"])
        self.assertEqual(refs["proximo_do_atalho"].cget("text"), "⌨ Próximo: Telefone")
        registrado = " ".join(str(c.args[0]) for c in log.call_args_list)
        self.assertIn("colei Nome", registrado)
        self.assertNotIn("Maria Silva", registrado)  # O seu dado não vai para o log, só o nome do campo
        self.assertTrue(self.teclado.nunca_apertou_enter())

    def test_seta_da_barra_pula_um_dado(self):
        self._abrir_barra()
        barra._janela["refs"]["mudar_proximo"](1)
        injetor.ao_apertar_dados()
        self.assertEqual(self.teclado.copiados, ["eu@gmail.com"])

    def test_com_a_barra_fechada_usa_o_perfil_ativo(self):
        injetor.ao_apertar_dados()
        self.assertEqual(self.teclado.copiados, ["Maria Silva"])  # O nome do perfil do ambiente de teste

    def test_em_sequencia_cola_nome_email_e_telefone(self):
        config_mgr._current_config["injetor_em_sequencia"] = True
        injetor.ao_apertar_dados()
        self.assertEqual(self.teclado.copiados, ["Maria Silva", "eu@gmail.com", "(61) 99999-0000"])
        self.assertEqual(self.teclado.teclas.count(injetor.TAB[0]), 2)

    def test_nao_colou_o_proximo_aperto_tenta_o_mesmo(self):
        with mock.patch.object(injetor, "_mandar_teclas", return_value=0):
            injetor.ao_apertar_dados()
        self.assertIn("Não colei: Nome", self.avisos[-1][0])
        injetor.ao_apertar_dados()
        self.assertEqual(self.teclado.copiados, ["Maria Silva", "Maria Silva"])

    def test_resposta_da_pergunta_copiada_vai_para_o_campo(self):
        self._abrir_barra()
        resposta = {"resposta": "Minha pretensão salarial é R$ 2.000.", "fonte": modo_inscricao.SALARIO, "dica": ""}
        with mock.patch.object(self.root, "clipboard_get", return_value="Qual a sua pretensão salarial?"), \
                mock.patch.object(modo_inscricao, "responder", return_value=resposta) as responder:
            injetor.ao_apertar_resposta()
        self.assertEqual(responder.call_args.args[0], "Qual a sua pretensão salarial?")
        self.assertEqual(responder.call_args.args[1]["cargo"], "Repositor")  # Com a vaga da barra
        self.assertEqual(self.teclado.copiados, ["Minha pretensão salarial é R$ 2.000."])
        self.assertEqual(self.teclado.teclas, list(injetor.CTRL_V))
        self.assertIn("Confira", barra._janela["refs"]["situacao_do_atalho"].cget("text"))

    def test_sem_pergunta_copiada_so_avisa(self):
        with mock.patch.object(self.root, "clipboard_get", return_value="oi"), mock.patch.object(modo_inscricao, "responder") as responder:
            injetor.ao_apertar_resposta()
        responder.assert_not_called()
        self.assertEqual(self.teclado.teclas, [])
        self.assertIn("Copie a pergunta", self.avisos[-1][0])

    def test_resposta_que_demorou_fica_copiada_se_voce_mudou_de_janela(self):
        resposta = {"resposta": "Tenho disponibilidade para trabalhar aos sábados.", "fonte": modo_inscricao.IA, "dica": ""}

        def responder_e_mudar(*_):
            self.teclado.frente[0] = 999  # Enquanto a IA escrevia, você foi para outra janela
            return resposta
        with mock.patch.object(self.root, "clipboard_get", return_value="Você tem disponibilidade aos sábados?"), \
                mock.patch.object(modo_inscricao, "responder", side_effect=responder_e_mudar):
            injetor.ao_apertar_resposta()
        self.assertEqual(self.teclado.teclas, [])
        self.assertEqual(self.teclado.copiados, [resposta["resposta"]])
        self.assertIn("ficou copiada", self.avisos[-1][0])

    def test_erro_ao_montar_a_resposta_so_avisa(self):
        with mock.patch.object(self.root, "clipboard_get", return_value="Por que você quer trabalhar aqui?"), \
                mock.patch.object(modo_inscricao, "responder", side_effect=RuntimeError("banco ocupado")):
            injetor.ao_apertar_resposta()
        self.assertEqual(self.teclado.teclas, [])
        self.assertIn("banco ocupado", self.avisos[-1][1])

    def test_desligado_nao_registra_os_atalhos(self):
        config_mgr._current_config["injetor_teclado_ativo"] = False
        self.assertEqual(injetor.atalhos(self.root), [])
        self.assertIn("desligados", injetor.texto_do_estado({}))

    def test_estado_diz_quais_atalhos_o_windows_deixou(self):
        texto = injetor.texto_do_estado({injetor.DADOS: True, injetor.RESPOSTA: False})
        self.assertIn("Ctrl+Alt+Shift+D (dados) ligado", texto)
        self.assertIn("Ctrl+Alt+Shift+R (resposta) ocupado por outro programa", texto)

class TestProtecaoDosTestes(unittest.TestCase):
    def test_nos_testes_nenhuma_tecla_vai_para_o_windows(self):
        ambiente = AmbienteDeTeste()  # Sem o teclado falso: vale a proteção do ambiente de teste
        self.addCleanup(ambiente.encerrar)
        with self.assertRaises(AssertionError):
            injetor._mandar_teclas(injetor.CTRL_V)


class TestVariosAtalhosNoWindows(unittest.TestCase):
    """Os atalhos são registrados de verdade (e liberados no fim). O aperto é simulado: ninguém aperta tecla nenhuma."""
    def test_cada_atalho_chama_a_sua_funcao(self):
        self.addCleanup(atalho_global.encerrar)
        dados, resposta = threading.Event(), threading.Event()
        with mock.patch.object(atalho_global, "na_ui", side_effect=lambda f: f()):
            atalho_global.iniciar(None, extras=[(injetor.VK_D, dados.set), (injetor.VK_R, resposta.set)])
            ligados = atalho_global.ligados()
            if not all(ligados.values()):
                self.skipTest(f"atalhos já usados por outro programa neste computador: {ligados}")
            self.assertFalse(atalho_global.ativo())  # O Ctrl+Alt+Shift+V não foi pedido
            ctypes.windll.user32.PostThreadMessageW(atalho_global._estado["thread_id"], atalho_global.WM_HOTKEY, atalho_global.ID_DO_ATALHO + 2, 0)
            self.assertTrue(resposta.wait(5))
            self.assertFalse(dados.is_set())
        atalho_global.encerrar()
        self.assertEqual(atalho_global.ligados(), {})

    def test_sem_nenhum_atalho_nao_abre_a_thread(self):
        self.assertFalse(atalho_global.iniciar(None, extras=()))
        self.assertIsNone(atalho_global._estado["thread"])


if __name__ == "__main__":
    unittest.main()
