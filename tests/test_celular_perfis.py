"""Perfis de envio no celular: a lista da página Perfis do PC (remetente escondido, só o nome do currículo, nunca a senha nem a pasta) e a troca do perfil em uso com o segundo
toque, pela mesma função do PC. Nada é criado, editado nem apagado. Tudo grava só nos arquivos temporários do teste (o ambiente de teste troca os caminhos e cada teste confere
isso); os perfis, nomes e e-mails são inventados."""
import copy
import json
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.celular_perfis as perfis
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.profile_manager as profile_mgr
import modules.utils as utils

SENHAS = ("senha-secreta-exemplo", "outra-senha-exemplo")
ARQUIVOS_REAIS = ("config.json", "profiles.json", "email_templates.json", "blocked_emails.json")


def _marcas_dos_arquivos_reais():
    """Só os dados de arquivo (existe, tamanho, hora) dos nomes que uma gravação sem o ambiente de teste atingiria; o conteúdo nunca é lido."""
    marcas = {}
    for nome in ARQUIVOS_REAIS:
        try:
            estado = os.stat(nome)
            marcas[nome] = (estado.st_size, estado.st_mtime_ns)
        except OSError:
            marcas[nome] = None
    return marcas


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _botoes(tela):
    return [(b["rotulo"], b["acao"], b["dados"]) for b in _blocos(tela, "botao")]


def _itens(tela):
    return [i for b in _blocos(tela, "opcoes") for i in b["itens"]]


def _tudo(tela):
    """A tela inteira como a página recebe, para conferir o que não pode aparecer em lugar nenhum."""
    return json.dumps(tela, ensure_ascii=False)


def _avisos(tela, ok):
    return [b["texto"] for b in _blocos(tela, "aviso") if b["ok"] is ok]


class Janela:
    """O menu e o texto do currículo da janela do PC: guardam o que seria escrito neles."""
    def __init__(self):
        self.valor = None

    def set(self, valor):
        self.valor = valor


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.pasta = os.path.normcase(os.path.realpath(self.ambiente.pasta.name))
        self.gravados, self.fora = [], []
        for modulo in (email_mgr, profile_mgr, config_mgr):  # Toda gravação de JSON passa por aqui e só vale dentro da pasta temporária
            guarda = mock.patch.object(modulo, "salvar_json_para_arquivo", self._guardar(modulo.salvar_json_para_arquivo))
            guarda.start()
            self.addCleanup(guarda.stop)
        for nome, valor in (("_combo_profile_selector_ref", None), ("_current_curriculo_path_var_ref", None), ("_on_profile_changed_callbacks", [])):  # Nenhuma janela de outro teste
            janela = mock.patch.object(profile_mgr, nome, valor)
            janela.start()
            self.addCleanup(janela.stop)
        marcas = _marcas_dos_arquivos_reais()
        self.addCleanup(lambda: self.assertEqual(_marcas_dos_arquivos_reais(), marcas, "um arquivo real foi tocado"))
        self.addCleanup(lambda: self.assertEqual(self.fora, [], "gravou fora da pasta temporária"))
        self.so_na_pasta_temporaria()
        self.pasta_do_cv = os.path.join(self.ambiente.pasta.name, "documentos reservados")
        os.makedirs(self.pasta_do_cv)
        with open(os.path.join(self.pasta_do_cv, "cv_joana.pdf"), "wb") as f:
            f.write(b"%PDF-1.4")
        profile_mgr._current_profiles.clear()
        profile_mgr._current_profiles.update({
            "Principal": {"email_usuario": "joana.exemplo@example.com", "email_senha": SENHAS[0], "curriculo_path": os.path.join(self.pasta_do_cv, "cv_joana.pdf"),
                          "seu_nome_completo": "Joana Exemplo", "seu_primeiro_nome": "Joana"},
            "Reserva": {"email_usuario": "reserva.exemplo@example.org", "email_senha": SENHAS[1], "curriculo_path": os.path.join(self.ambiente.pasta.name, "outra pasta", "cv_reserva.pdf"),
                        "seu_nome_completo": "Joana P. Exemplo", "seu_primeiro_nome": "Joana"}})  # O currículo da Reserva não existe
        profile_mgr.set_active_profile_name("Principal")
        config_mgr._current_config["default_profile_name"] = "Principal"

    def _dentro(self, caminho):
        pasta = os.path.normcase(os.path.realpath(os.path.dirname(os.path.abspath(caminho))))
        return pasta == self.pasta or pasta.startswith(self.pasta + os.sep)

    def _guardar(self, original):
        def salvar(dados, caminho, *args, **kwargs):
            if not self._dentro(caminho):
                self.fora.append(str(caminho))
                return False  # Nunca grava fora da pasta temporária
            self.gravados.append(os.path.basename(caminho))
            return original(dados, caminho, *args, **kwargs)
        return salvar

    def so_na_pasta_temporaria(self):
        """Confere que os quatro arquivos do dono apontam para a pasta temporária do teste (cada teste que grava chama isto no começo)."""
        for modulo, nome in ((config_mgr, "CONFIG_FILE"), (profile_mgr, "PROFILES_FILE"), (email_mgr, "EMAIL_TEMPLATES_FILE"), (email_mgr, "BLOCKED_EMAILS_FILE")):
            self.assertTrue(self._dentro(getattr(modulo, nome)), f"{nome} não aponta para a pasta temporária")

    def agir(self, acao, dados=None, campos=None):
        return celular.validar(perfis.agir(acao, dados or {}, campos or {}))

    def chave(self, nome):
        return {"h": perfis._chave(nome)}

    def ativo(self):
        return profile_mgr.get_active_profile_name()


class TestLista(Base):
    def test_lista_com_o_perfil_em_uso_o_remetente_escondido_e_so_o_nome_do_curriculo(self):
        tela = celular.validar(perfis.abrir())
        self.assertEqual([(i["rotulo"], i["detalhe"], i["acao"], i["dados"]) for i in _itens(tela)],
                         [("✔ Principal — em uso", "j***@example.com · currículo: cv_joana.pdf", "ver", self.chave("Principal")),
                          ("Reserva", "r***@example.org · currículo: cv_reserva.pdf", "ver", self.chave("Reserva"))])
        self.assertIn("página Perfis do PC", _textos(tela))

    def test_nenhuma_tela_mostra_senha_endereco_inteiro_nem_pasta(self):
        telas = [celular.validar(perfis.abrir()), self.agir("ver", self.chave("Principal")), self.agir("ver", self.chave("Reserva")), self.agir("usar", self.chave("Reserva"))]
        telas.append(self.agir("usar_sim", self.chave("Reserva")))
        for tela in telas:
            for proibido in (*SENHAS, "joana.exemplo", "reserva.exemplo", "documentos reservados", "outra pasta", self.ambiente.pasta.name, "senha"):
                self.assertNotIn(proibido, _tudo(tela))
        self.assertIn("cv_reserva.pdf", _tudo(telas[2]))  # O nome do arquivo aparece, a pasta não

    def test_sem_nenhum_perfil_diz_que_esta_vazio(self):
        profile_mgr._current_profiles.clear()
        tela = celular.validar(perfis.abrir())
        self.assertIn("Nenhum perfil cadastrado.", _textos(tela))
        self.assertEqual(_itens(tela), [])

    def test_mostra_so_os_primeiros_e_avisa_que_ha_mais(self):
        profile_mgr._current_profiles.update({f"Perfil {n:02d}": {"email_usuario": f"p{n}@example.com"} for n in range(perfis.MAX_NA_TELA)})
        tela = celular.validar(perfis.abrir())
        self.assertEqual(len(_itens(tela)), perfis.MAX_NA_TELA)
        self.assertIn(f"Mostrando {perfis.MAX_NA_TELA} de {perfis.MAX_NA_TELA + 2}", _textos(tela))

    def test_nome_enorme_ou_dado_faltando_ou_estranho_nao_derruba_a_tela(self):
        profile_mgr._current_profiles.clear()
        enorme = "x" * 300
        profile_mgr._current_profiles.update({enorme: {"email_usuario": 5, "curriculo_path": None, "seu_nome_completo": None}, "Quebrado": None, "Lista": [1], "Vazio": {}, 7: {}})
        profile_mgr.set_active_profile_name(enorme)
        tela = celular.validar(perfis.abrir())
        self.assertEqual(len(_itens(tela)), 2)  # O que não é um perfil de verdade fica de fora
        for nome in (enorme, "Vazio"):
            self.assertIn("Currículo: nenhum definido (⚠ arquivo não encontrado no PC)", _textos(self.agir("ver", self.chave(nome))))
        self.assertEqual(len(_botoes(self.agir("usar", self.chave("Vazio")))), 2)


class TestDetalhe(Base):
    def test_o_perfil_em_uso_mostra_os_dados_e_nao_oferece_trocar(self):
        tela = self.agir("ver", self.chave("Principal"))
        self.assertIn("Principal — em uso agora", _textos(tela))
        for esperado in ("Remetente: j***@example.com", "Assina como: Joana Exemplo", "Currículo: cv_joana.pdf"):
            self.assertIn(esperado, _textos(tela))
        self.assertNotIn("⚠", _tudo(tela))
        self.assertEqual(_botoes(tela), [("← Perfis", "abrir", {})])
        self.assertEqual(_avisos(tela, True), ["Este é o perfil em uso: os próximos envios saem com ele."])

    def test_outro_perfil_oferece_trocar_e_avisa_do_curriculo_que_nao_existe(self):
        tela = self.agir("ver", self.chave("Reserva"))
        self.assertIn("Currículo: cv_reserva.pdf (⚠ arquivo não encontrado no PC)", _textos(tela))
        self.assertEqual(_avisos(tela, False), [perfis.SEM_CURRICULO])
        self.assertEqual(_botoes(tela), [("← Perfis", "abrir", {}), ("✔ Usar este perfil", "usar", self.chave("Reserva"))])


class TestTrocar(Base):
    def test_o_primeiro_toque_so_pergunta_e_diz_o_que_muda(self):
        tela = self.agir("usar", self.chave("Reserva"))
        texto = _textos(tela)
        self.assertIn("Usar o perfil “Reserva”?", texto)
        self.assertIn("Nada foi mudado ainda", texto)
        for esperado in ("próximos envios", "remetente", "nome da assinatura", "currículo", "O que já foi enviado não muda e nada é enviado agora", "Remetente: r***@example.org"):
            self.assertIn(esperado, texto)
        self.assertEqual(_avisos(tela, False), [perfis.SEM_CURRICULO])
        self.assertEqual(_botoes(tela), [("✔ Sim, usar este perfil", "usar_sim", self.chave("Reserva")), ("✘ Não, voltar", "abrir", {})])
        self.assertEqual(self.ativo(), "Principal")
        self.assertEqual(config_mgr.get_config()["default_profile_name"], "Principal")
        self.assertEqual(self.gravados, [])

    def test_o_segundo_toque_troca_pela_mesma_funcao_do_pc_e_guarda_a_escolha_so_na_pasta_temporaria(self):
        self.so_na_pasta_temporaria()
        with mock.patch.object(profile_mgr, "ativar_perfil", wraps=profile_mgr.ativar_perfil) as ativar:
            tela = self.agir("usar_sim", self.chave("Reserva"))
        ativar.assert_called_once_with("Reserva")
        self.assertEqual(self.ativo(), "Reserva")
        self.assertEqual(config_mgr.get_config()["default_profile_name"], "Reserva")
        with open(config_mgr.CONFIG_FILE, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["default_profile_name"], "Reserva")
        self.assertEqual(self.gravados, ["config.json"])  # Os perfis em si não são regravados
        self.assertEqual(_avisos(tela, True), ["✔ Perfil em uso agora: “Reserva”. Os próximos envios saem com o remetente, o nome da assinatura e o currículo dele."])
        self.assertEqual([i["rotulo"] for i in _itens(tela)], ["Principal", "✔ Reserva — em uso"])

    def test_a_janela_do_pc_se_atualiza_junto(self):
        menu, texto = Janela(), Janela()
        with mock.patch.object(profile_mgr, "_combo_profile_selector_ref", menu), mock.patch.object(profile_mgr, "_current_curriculo_path_var_ref", texto):
            self.agir("usar_sim", self.chave("Reserva"))
        self.assertEqual(menu.valor, "Reserva")
        self.assertTrue(texto.valor.startswith("⚠ Currículo não encontrado"))

    def test_usar_o_perfil_que_ja_esta_em_uso_nao_faz_nada(self):
        with mock.patch.object(profile_mgr, "ativar_perfil") as ativar:
            for acao in ("usar", "usar_sim"):
                tela = self.agir(acao, self.chave("Principal"))
                self.assertEqual(_avisos(tela, True), ["“Principal” já é o perfil em uso: nada mudou."])
        ativar.assert_not_called()
        self.assertEqual(self.gravados, [])

    def test_toque_duplo_no_sim_troca_uma_vez_so(self):
        with mock.patch.object(profile_mgr, "ativar_perfil", wraps=profile_mgr.ativar_perfil) as ativar:
            self.agir("usar_sim", self.chave("Reserva"))
            tela = self.agir("usar_sim", self.chave("Reserva"))
        self.assertEqual(ativar.call_count, 1)
        self.assertEqual(_avisos(tela, True), ["“Reserva” já é o perfil em uso: nada mudou."])
        self.assertEqual(self.gravados, ["config.json"])

    def test_perfil_que_sumiu_entre_os_dois_toques_nao_derruba_a_tela_nem_troca_outro(self):
        self.agir("usar", self.chave("Reserva"))
        del profile_mgr._current_profiles["Reserva"]  # O PC apagou o perfil
        with mock.patch.object(profile_mgr, "ativar_perfil") as ativar:
            for acao in ("usar_sim", "usar", "ver"):
                self.assertEqual(_avisos(self.agir(acao, self.chave("Reserva")), False), [perfis.SUMIU], acao)
        ativar.assert_not_called()
        self.assertEqual(self.ativo(), "Principal")
        self.assertEqual(self.gravados, [])

    def test_avisa_quando_os_envios_automaticos_usam_outro_perfil(self):
        for escolhido, avisa in (("Principal", True), ("Reserva", False), ("", False), ("Perfil que não existe mais", False)):
            config_mgr._current_config["whatsapp_perfil"] = escolhido
            avisos = _avisos(self.agir("usar", self.chave("Reserva")), False)
            self.assertEqual(len(avisos), 2 if avisa else 1, escolhido)
            self.assertEqual(any("continuam com o perfil “Principal”" in a for a in avisos), avisa, escolhido)


class TestSeguranca(Base):
    def test_dado_ruim_vindo_do_celular(self):
        for ruim in (None, "", 1, True, 1.5, [], {}, "abc", "ABCDEF012345", "g" * 12, "a" * 13, "a" * 11, "../../x", ["abcdefabcdef"]):
            for acao in ("ver", "usar", "usar_sim"):
                with self.assertRaises(ValueError, msg=(acao, ruim)):
                    perfis.agir(acao, {"h": ruim}, {})
        for acao in ("ver", "usar", "usar_sim", "salvar", "excluir", "novo", "editar", "", "Ver", None):
            with self.assertRaises(ValueError, msg=acao):
                perfis.agir(acao, {}, {})
        self.assertEqual(self.ativo(), "Principal")
        self.assertEqual(self.gravados, [])

    def test_nao_cria_edita_nem_apaga_perfil_nem_regrava_o_arquivo_de_perfis(self):
        antes = copy.deepcopy(profile_mgr._current_profiles)
        for nome in ("Principal", "Reserva"):
            for acao in ("ver", "usar", "usar_sim"):
                self.agir(acao, self.chave(nome))
        self.agir("usar_sim", self.chave("Principal"))
        self.assertEqual(profile_mgr._current_profiles, antes)
        self.assertNotIn("profiles.json", self.gravados)
        self.assertFalse(os.path.exists(profile_mgr.PROFILES_FILE))
        self.assertEqual({n for n in os.listdir(self.pasta) if n.endswith(".json")}, {"config.json"})

    def test_a_troca_roda_na_thread_da_janela_do_pc(self):
        with mock.patch.object(perfis, "na_ui_e_esperar", side_effect=utils.na_ui_e_esperar) as espiao:
            self.agir("usar_sim", self.chave("Reserva"))
        self.assertEqual([c.args[0] for c in espiao.call_args_list], [perfis._trocar])

    def test_erro_inesperado_vira_aviso_curto_sem_o_texto_do_erro(self):
        with mock.patch.object(profile_mgr, "ativar_perfil", side_effect=RuntimeError("segredo-do-sistema C:\\pasta\\x")):
            tela = self.agir("usar_sim", self.chave("Reserva"))
        self.assertEqual(_avisos(tela, False), ["Algo deu errado agora. Veja abaixo qual perfil está em uso e tente de novo."])
        self.assertNotIn("segredo", _tudo(tela))
        self.assertNotIn("C:", _tudo(tela))
        self.assertEqual(self.ativo(), "Principal")


class TestPeloMotor(Base):
    def test_fluxo_pelo_motor_do_celular_e_achado_pela_busca_da_lista_de_funcoes(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_perfis",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["perfis"])
            for palavra in ("perfil", "perfis", "remetente", "trocar", "curriculo"):
                lista = celular.agir("", "buscar", {}, {"busca": palavra})
                self.assertEqual([i["rotulo"] for i in _itens(lista)], [perfis.TITULO], palavra)
            celular.agir("perfis", "usar_sim", self.chave("Reserva"), {})
            tela = celular.agir("perfis", "abrir", {}, {})
            with self.assertRaises(ValueError):
                celular.agir("perfis", "excluir", {}, {})
        self.assertEqual(self.ativo(), "Reserva")
        self.assertEqual(tela["titulo"], perfis.TITULO)


if __name__ == "__main__":
    unittest.main()
