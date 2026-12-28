"""Ajustes rápidos do celular com o robô de respostas, as fontes de vagas, os tipos de vaga e o salário mínimo: ligar o que manda mensagem sozinho só no segundo toque,
só as chaves das listas, tipos que sempre deixam um marcado e salário que o app entende. Nada grava o config.json de verdade."""
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.categorias_vaga as categorias
import modules.celular_ajustes as ajustes
import modules.celular_telas as celular
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        parada = mock.patch.object(config_mgr, "salvar_configuracoes_internamente")  # Nunca grava o config.json de verdade
        self.salvou = parada.start()
        self.addCleanup(parada.stop)

    def agir(self, acao, dados=None, campos=None):
        return celular.validar(ajustes.agir(acao, dados or {}, campos or {}))

    def valor(self, chave):
        return config_mgr.get_config().get(chave)


class TestTela(Base):
    def test_tem_os_grupos_na_ordem_e_cabe_no_limite_do_motor(self):
        tela = celular.validar(ajustes.abrir())
        self.assertEqual([b["texto"] for b in _blocos(tela, "secao")],
                         ["📨 Follow-up", "🤖 Robô de respostas", "🔎 Vagas", "🎯 Tipos de vaga que você procura", "💰 Salário mínimo"])
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        trocas = [b["dados"]["chave"] for b in _blocos(tela, "botao") if b["acao"] == "trocar"]
        self.assertEqual(trocas, [chave for chave, _, _ in ajustes.CHAVES])

    def test_toda_chave_da_lista_existe_na_configuracao_do_app(self):
        for chave in ajustes.NOMES:
            self.assertIn(chave, config_mgr.get_config(), chave)

    def test_cada_chave_mostra_o_estado_e_o_botao_certo(self):
        config_mgr._current_config.update(fontes_remotas_ativo=True, fontes_concursos_ativo=False)
        tela = celular.validar(ajustes.abrir())
        self.assertIn("✔ Vagas remotas de TI do Brasil todo", _textos(tela))
        self.assertIn("✘ Concursos e processos seletivos de TI no DF", _textos(tela))
        rotulo = {b["dados"]["chave"]: b["rotulo"] for b in _blocos(tela, "botao") if b["acao"] == "trocar"}
        self.assertEqual((rotulo["fontes_remotas_ativo"], rotulo["fontes_concursos_ativo"]), ("Desligar", "Ligar"))

    def test_o_que_manda_mensagem_sozinho_esta_na_lista_de_risco(self):
        self.assertEqual(ajustes.RISCO, {"followup_envio_automatico", "robo_responder_sozinho", "robo_responder_email", "robo_responder_whatsapp"})


class TestLigarEDesligar(Base):
    def test_ligar_o_que_manda_sozinho_so_no_segundo_toque(self):
        for chave in sorted(ajustes.RISCO):
            config_mgr._current_config[chave] = False
            self.salvou.reset_mock()
            confirmar = self.agir("trocar", {"chave": chave})
            self.assertFalse(self.valor(chave), chave)  # O primeiro toque não muda nada
            self.salvou.assert_not_called()
            self.assertIn(("✔ Sim, ligar", "ligar"), [(b["rotulo"], b["acao"]) for b in _blocos(confirmar, "botao")])
            self.assertIn("✘ Cancelar", [b["rotulo"] for b in _blocos(confirmar, "botao")])
            depois = self.agir("ligar", {"chave": chave})
            self.assertTrue(self.valor(chave), chave)
            self.salvou.assert_called_once()
            self.assertIn(f"{ajustes.NOMES[chave]}: ligado.", _textos(depois))

    def test_desligar_o_que_manda_sozinho_e_direto(self):
        for chave in sorted(ajustes.RISCO):
            config_mgr._current_config[chave] = True
            tela = self.agir("trocar", {"chave": chave})
            self.assertFalse(self.valor(chave), chave)
            self.assertIn(f"{ajustes.NOMES[chave]}: desligado.", _textos(tela))

    def test_o_que_nao_manda_nada_liga_e_desliga_com_um_toque(self):
        for chave in ("fontes_remotas_ativo", "fontes_concursos_ativo", "fontes_ativo", "segurar_duvidosas", "followup_ativo", "followup_whatsapp_ativo"):
            config_mgr._current_config[chave] = False
            self.agir("trocar", {"chave": chave})
            self.assertTrue(self.valor(chave), chave)
            self.agir("trocar", {"chave": chave})
            self.assertFalse(self.valor(chave), chave)

    def test_ligar_so_vale_para_as_chaves_que_pedem_confirmacao(self):
        config_mgr._current_config.update(fontes_ativo=False, gmail_senha_app="x")
        for chave in ("fontes_ativo", "gmail_senha_app", "", None, 7):
            with self.assertRaises(ValueError, msg=repr(chave)):
                ajustes.agir("ligar", {"chave": chave}, {})
        self.assertFalse(self.valor("fontes_ativo"))
        self.assertEqual(self.valor("gmail_senha_app"), "x")
        self.salvou.assert_not_called()

    def test_trocar_so_mexe_nas_chaves_da_lista(self):
        config_mgr._current_config["gmail_senha_app"] = "x"
        for chave in ("gmail_senha_app", "", None, 7):
            with self.assertRaises(ValueError, msg=repr(chave)):
                ajustes.agir("trocar", {"chave": chave}, {})
        self.assertEqual(self.valor("gmail_senha_app"), "x")
        self.salvou.assert_not_called()


class TestTiposDeVaga(Base):
    def marcados(self, tela):
        return [b["rotulo"] for b in _blocos(tela, "marca") if b["marcado"]]

    def test_vazio_na_configuracao_marca_todos(self):
        config_mgr._current_config["tipos_de_vaga"] = ""
        self.assertEqual(self.marcados(celular.validar(ajustes.abrir())), list(categorias.CATEGORIAS))

    def test_mostra_so_os_tipos_da_configuracao(self):
        config_mgr._current_config["tipos_de_vaga"] = "TI, Administrativo"
        self.assertEqual(self.marcados(celular.validar(ajustes.abrir())), ["TI", "Administrativo"])

    def test_desmarcar_um_tipo_guarda_a_lista_dos_outros(self):
        config_mgr._current_config["tipos_de_vaga"] = ""
        tela = self.agir("tipo", {"tipo": "Operacional", "marcada": False})
        self.assertEqual(self.valor("tipos_de_vaga"), "TI, Administrativo, Atendimento")
        self.assertEqual(self.marcados(tela), ["TI", "Administrativo", "Atendimento"])
        self.assertEqual(categorias.procurados(config_mgr.get_config()), {"TI", "Administrativo", "Atendimento"})  # O app entende o que o celular gravou

    def test_marcar_os_quatro_volta_para_vazio_que_e_todos(self):
        config_mgr._current_config["tipos_de_vaga"] = "TI, Atendimento"
        self.agir("tipo", {"tipo": "Administrativo", "marcada": True})
        self.assertEqual(self.valor("tipos_de_vaga"), "TI, Administrativo, Atendimento")
        self.agir("tipo", {"tipo": "Operacional", "marcada": True})
        self.assertEqual(self.valor("tipos_de_vaga"), "")

    def test_so_ti_fica_so_ti(self):
        config_mgr._current_config["tipos_de_vaga"] = "TI, Administrativo"
        self.agir("tipo", {"tipo": "Administrativo", "marcada": False})
        self.assertEqual(self.valor("tipos_de_vaga"), "TI")
        self.assertEqual(categorias.procurados(config_mgr.get_config()), {"TI"})

    def test_nao_deixa_desmarcar_o_ultimo_tipo(self):
        config_mgr._current_config["tipos_de_vaga"] = "TI"
        self.salvou.reset_mock()
        tela = self.agir("tipo", {"tipo": "TI", "marcada": False})
        self.assertEqual(self.valor("tipos_de_vaga"), "TI")
        self.salvou.assert_not_called()
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
        self.assertIn("pelo menos um tipo", _textos(tela))

    def test_tipo_invalido_e_erro_e_nada_muda(self):
        config_mgr._current_config["tipos_de_vaga"] = "TI"
        for ruim in ("Bobagem", "ti", "", None, 5, ["TI"]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                ajustes.agir("tipo", {"tipo": ruim, "marcada": True}, {})
        self.assertEqual(self.valor("tipos_de_vaga"), "TI")


class TestSalarioMinimo(Base):
    def test_valor_valido_guarda_so_o_numero_e_o_app_filtra_com_ele(self):
        for digitado, guardado in (("2500", "2500"), ("2.500,00", "2500"), ("R$ 3000", "3000"), (" 1800 ", "1800")):
            tela = self.agir("salario", campos={"salario": digitado})
            self.assertEqual(self.valor("salario_minimo"), guardado, digitado)
            self.assertIn(f"Salário mínimo: R$ {guardado}", _textos(tela))
        self.assertTrue(condicoes_vaga.anuncio_abaixo_do_minimo("Salário: R$ 1.500,00 + benefícios", self.valor("salario_minimo")))  # O leitor do app entende o que foi gravado
        self.assertFalse(condicoes_vaga.anuncio_abaixo_do_minimo("Salário: R$ 2.000,00", self.valor("salario_minimo")))

    def test_vazio_desliga_o_filtro(self):
        config_mgr._current_config["salario_minimo"] = "2500"
        tela = self.agir("salario", campos={"salario": "   "})
        self.assertEqual(self.valor("salario_minimo"), "")
        self.assertIn("não filtra por salário", _textos(tela))

    def test_valor_que_o_app_nao_entende_nao_grava(self):
        config_mgr._current_config["salario_minimo"] = "2500"
        self.salvou.reset_mock()
        for ruim in ("abc", "25", "dois mil", "9" * 21, "R$"):
            tela = self.agir("salario", campos={"salario": ruim})
            self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False], ruim)
        self.assertEqual(self.valor("salario_minimo"), "2500")
        self.salvou.assert_not_called()

    def test_a_tela_mostra_o_valor_guardado_no_campo(self):
        config_mgr._current_config["salario_minimo"] = "2800"
        campo = _blocos(celular.validar(ajustes.abrir()), "campo")[0]
        self.assertEqual((campo["nome"], campo["valor"]), ("salario", "2800"))


class TestPeloMotor(Base):
    def test_fluxo_completo_pelo_motor_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_ajustes",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["ajustes"])
            config_mgr._current_config["robo_responder_sozinho"] = False
            confirmar = celular.agir("ajustes", "trocar", {"chave": "robo_responder_sozinho"}, {})
            self.assertFalse(self.valor("robo_responder_sozinho"))
            celular.agir("ajustes", "ligar", {"chave": "robo_responder_sozinho"}, {})
            self.assertTrue(self.valor("robo_responder_sozinho"))
            celular.agir("ajustes", "salario", {}, {"salario": "2500"})
            self.assertEqual(self.valor("salario_minimo"), "2500")
        self.assertEqual(confirmar["titulo"], ajustes.TITULO)


if __name__ == "__main__":
    unittest.main()
