"""Ritmo da busca no celular: escolher Urgente, Equilibrado ou Seletivo, o segundo toque do Urgente e do "Fui contratado", voltar ao que era e o que nunca muda.
Nada grava o config.json de verdade nem manda mensagem."""
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_ritmo as ritmo
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.modo_urgente as ritmos
import modules.vagas_whatsapp as vagas


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _botoes(tela):
    return [(b["rotulo"], b["acao"], b.get("dados", {})) for b in _blocos(tela, "botao")]


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        parada = mock.patch.object(config_mgr, "salvar_configuracoes_internamente")  # Nunca grava o config.json de verdade
        self.salvou = parada.start()
        self.addCleanup(parada.stop)
        self.cfg = config_mgr._current_config

    def agir(self, acao, dados=None):
        return celular.validar(ritmo.agir(acao, dados or {}, {}))


class TestTela(Base):
    def test_sem_ritmo_mostra_personalizado_os_tres_botoes_e_o_contratado(self):
        tela = celular.validar(ritmo.abrir())
        self.assertIn("Ritmo atual: o seu (personalizado)", _textos(tela))
        self.assertEqual([(r, a, d) for r, a, d in _botoes(tela)],
                         [("Usar Urgente", "usar", {"ritmo": "Urgente"}), ("Usar Equilibrado", "usar", {"ritmo": "Equilibrado"}),
                          ("Usar Seletivo", "usar", {"ritmo": "Seletivo"}), ("🎉 Fui contratado", "contratado", {})])  # Sem ritmo, não há "Voltar ao que era"

    def test_cada_ritmo_mostra_a_descricao_do_app(self):
        texto = _textos(celular.validar(ritmo.abrir()))
        for nome in (ritmos.URGENTE, ritmos.EQUILIBRADO, ritmos.SELETIVO, ritmos.CONTRATADO):
            self.assertIn(ritmos.DESCRICOES[nome], texto)

    def test_diz_que_a_protecao_do_whatsapp_nao_muda(self):
        self.assertIn("proteção da conta do WhatsApp", _textos(celular.validar(ritmo.abrir())))


class TestUsar(Base):
    def test_equilibrado_e_seletivo_valem_com_um_toque(self):
        for nome, nota, limite in ((ritmos.EQUILIBRADO, 50, 15), (ritmos.SELETIVO, 65, 8)):
            tela = self.agir("usar", {"ritmo": nome})
            self.assertEqual((self.cfg["nota_minima_envio_automatico"], self.cfg["limite_envios_automaticos_dia"]), (nota, limite))
            self.assertEqual(ritmos.atual(), nome)
            self.assertIn(f"Ritmo {nome} ligado.", _textos(tela))
            self.assertIn("Ritmo atual: " + nome, _textos(tela))
            self.assertIn("↩ Voltar ao que era", [b[0] for b in _botoes(tela)])

    def test_urgente_pede_o_segundo_toque_e_o_primeiro_nao_muda_nada(self):
        self.cfg.update(nota_minima_envio_automatico=55, robo_responder_sozinho=False)
        self.salvou.reset_mock()
        confirmar = self.agir("usar", {"ritmo": "Urgente"})
        self.assertEqual((self.cfg["nota_minima_envio_automatico"], self.cfg["robo_responder_sozinho"], ritmos.atual()), (55, False, ""))
        self.salvou.assert_not_called()
        self.assertEqual([(r, a, d) for r, a, d in _botoes(confirmar)], [("✔ Sim, usar", "sim", {"ritmo": "Urgente"}), ("✘ Cancelar", "abrir", {})])
        self.assertIn("responder sozinho", _textos(confirmar))
        depois = self.agir("sim", {"ritmo": "Urgente"})
        self.assertEqual((self.cfg["nota_minima_envio_automatico"], self.cfg["limite_envios_automaticos_dia"], self.cfg["robo_responder_sozinho"]), (35, 25, True))
        self.assertEqual(ritmos.atual(), "Urgente")
        self.assertIn("Ritmo Urgente ligado.", _textos(depois))

    def test_urgente_que_ja_esta_ligado_nao_pergunta_de_novo(self):
        ritmos.aplicar("Urgente")
        tela = self.agir("usar", {"ritmo": "Urgente"})
        self.assertIn("Ritmo Urgente ligado.", _textos(tela))

    def test_ritmo_que_nao_existe_ou_nao_e_escolha_e_erro_e_nada_muda(self):
        self.cfg["nota_minima_envio_automatico"] = 55
        for ruim in ("Bobagem", "urgente", "Contratado", "", None, 5, ["Urgente"]):
            for acao in ("usar", "sim"):
                with self.assertRaises(ValueError, msg=f"{acao} {ruim!r}"):
                    ritmo.agir(acao, {"ritmo": ruim}, {})
        self.assertEqual((self.cfg["nota_minima_envio_automatico"], ritmos.atual()), (55, ""))
        self.salvou.assert_not_called()

    def test_nunca_mexe_na_protecao_do_whatsapp_nem_nas_travas(self):
        guardado = {chave: self.cfg.get(chave) for chave in ritmos.NUNCA_MUDAM}
        for nome in ("Urgente", "Equilibrado", "Seletivo"):
            self.agir("sim", {"ritmo": nome})
        self.assertEqual({chave: self.cfg.get(chave) for chave in ritmos.NUNCA_MUDAM}, guardado)


class TestVoltar(Base):
    def test_volta_ao_valor_de_antes_do_primeiro_ritmo_mesmo_depois_de_trocar(self):
        self.cfg.update(nota_minima_envio_automatico=55, followup_dias=6, robo_responder_sozinho=False)
        self.agir("sim", {"ritmo": "Urgente"})
        self.agir("usar", {"ritmo": "Seletivo"})
        tela = self.agir("voltar")
        self.assertEqual((self.cfg["nota_minima_envio_automatico"], self.cfg["followup_dias"], self.cfg["robo_responder_sozinho"], ritmos.atual()), (55, 6, False, ""))
        self.assertIn("voltaram ao que eram", _textos(tela))
        self.assertNotIn("↩ Voltar ao que era", [b[0] for b in _botoes(tela)])

    def test_voltar_sem_ter_escolhido_nada_avisa_em_vermelho_e_nao_grava(self):
        self.salvou.reset_mock()
        tela = self.agir("voltar")
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
        self.assertIn("não há o que voltar", _textos(tela))
        self.salvou.assert_not_called()


class TestContratado(Base):
    def vaga_agendada(self):
        return cand_db.registrar_vaga_recebida(cargo="Caixa", email="rh@loja.com", decisao=vagas.AGENDADA, enviar_depois_de=datetime.now() + timedelta(hours=1))

    def test_o_primeiro_toque_so_pergunta_e_nao_cancela_nada(self):
        agendada = self.vaga_agendada()
        self.cfg.update(followup_ativo=True, fontes_ativo=True)
        confirmar = self.agir("contratado")
        self.assertEqual(cand_db.obter_vaga_recebida(agendada)["decisao"], vagas.AGENDADA)
        self.assertEqual((self.cfg["followup_ativo"], self.cfg["fontes_ativo"], ritmos.atual()), (True, True, ""))
        self.assertEqual([(r, a) for r, a, _ in _botoes(confirmar)], [("✔ Sim, fui contratado", "contratado_sim"), ("✘ Cancelar", "abrir")])
        self.assertIn("não voltam", _textos(confirmar))

    def test_o_segundo_toque_para_tudo_cancela_as_agendadas_e_da_para_voltar(self):
        agendada = self.vaga_agendada()
        esperando = cand_db.registrar_vaga_recebida(cargo="Repositor", email="rh@mercado.com", decisao=vagas.AGUARDANDO)
        self.cfg.update(followup_ativo=True, robo_responder_sozinho=True, fontes_ativo=True)
        tela = self.agir("contratado_sim")
        self.assertEqual(cand_db.obter_vaga_recebida(agendada)["decisao"], vagas.CANCELADA)
        self.assertEqual(cand_db.obter_vaga_recebida(esperando)["decisao"], vagas.AGUARDANDO)  # Já esperava o seu toque
        self.assertEqual((self.cfg["followup_ativo"], self.cfg["robo_responder_sozinho"], self.cfg["fontes_ativo"], ritmos.atual()), (False, False, False, "Contratado"))
        self.assertIn("Parabéns", _textos(tela))
        self.assertIn("1 envio(s) agendado(s) foram cancelados", _textos(tela))
        self.assertIn("↩ Voltar ao que era", [b[0] for b in _botoes(tela)])
        self.agir("voltar")
        self.assertEqual((self.cfg["followup_ativo"], self.cfg["robo_responder_sozinho"], self.cfg["fontes_ativo"]), (True, True, True))

    def test_sem_vaga_agendada_nao_fala_em_cancelamento(self):
        self.assertNotIn("foram cancelados", _textos(self.agir("contratado_sim")))


class TestPeloMotor(Base):
    def test_fluxo_pelo_motor_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_ritmo",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["ritmo"])
            celular.agir("ritmo", "usar", {"ritmo": "Seletivo"}, {})
            self.assertEqual(ritmos.atual(), "Seletivo")
            tela = celular.agir("ritmo", "abrir", {}, {})
        self.assertEqual(tela["titulo"], ritmo.TITULO)


if __name__ == "__main__":
    unittest.main()
