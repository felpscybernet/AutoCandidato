"""Celular: Plano de estudos da semana. Abre com os 7 dias, marca e desmarca só o que é de hoje para trás, mostra a sequência e o progresso, recusa tarefa que não está no plano
e dia que ainda não chegou, refaz o plano mantendo as marcas e passa pelo motor de telas do celular. Tudo local, sem internet e sem currículo de verdade."""
import unittest
from datetime import date, timedelta
from unittest import mock

from apoio import AmbienteDeTeste

import modules.celular_plano as celular_plano
import modules.celular_telas as celular
import modules.plano_de_estudos as plano

HOJE = date(2026, 12, 28)  # Uma segunda-feira


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        for p in (mock.patch.object(celular_plano, "_hoje", return_value=HOJE), mock.patch.object(plano.curriculo_ia, "obter_texto_curriculo", return_value="")):  # Nenhum PDF é lido
            p.start()
            self.addCleanup(p.stop)

    def tocar(self, marca, marcada):
        """O toque na caixinha como a página manda: a ação e os dados do bloco, mais `marcada`."""
        return celular_plano.agir(marca["acao"], {**marca["dados"], "marcada": marcada}, {})

    def abrir(self):
        return celular.validar(celular_plano.abrir())


class TestTela(Base):
    def test_abre_com_os_7_dias_e_so_o_de_hoje_tem_caixinha(self):
        tela = self.abrir()
        self.assertEqual(tela["titulo"], "📅 Plano de estudos da semana")
        secoes = [b["texto"] for b in _blocos(tela, "secao")]
        self.assertEqual(secoes, [f"{d} {HOJE + timedelta(days=i):%d/%m}" + ("   •   hoje" if i == 0 else "")
                                  for i, d in enumerate(("seg", "ter", "qua", "qui", "sex", "sáb", "dom"))])
        marcas = _blocos(tela, "marca")
        self.assertTrue(marcas)
        self.assertTrue(all(m["dados"]["d"] == 0 for m in marcas))  # Dia que ainda não chegou só aparece como texto
        self.assertIn("Treino técnico: revisar 5 cartões (10 min)", [m["rotulo"] for m in marcas])
        self.assertIn("▫ Treino técnico: revisar 5 cartões (10 min)", _texto(tela))
        self.assertIn("Sem sequência ainda", _texto(tela))

    def test_mostra_o_progresso_da_semana(self):
        feitas, total = plano.progresso(plano.plano_atual(HOJE))
        self.assertEqual((feitas, total > 7), (0, True))
        self.assertIn(f"0 de {total} tarefas da semana feitas", _texto(self.abrir()))

    def test_tarefa_do_treino_leva_ao_treino_do_celular_e_as_outras_a_um_link_de_estudo(self):
        tela = self.abrir()
        botoes = _blocos(tela, "botao")
        self.assertIn(("🧠 Treinar agora", "abrir", "treino"), [(b["rotulo"], b["acao"], b.get("funcao")) for b in botoes])
        self.assertIn("celular_treino", celular.ADAPTADORES)  # O destino existe de verdade
        links = _blocos(tela, "link")
        self.assertTrue(links and all(b["url"].startswith("https://") for b in links))

    def test_plano_vazio_diz_o_motivo(self):
        vazio = [(HOJE + timedelta(days=i), []) for i in range(7)]
        with mock.patch.object(plano, "plano_atual", return_value=vazio):
            tela = self.abrir()
        self.assertIn("Nada para estudar agora", _texto(tela))
        self.assertEqual(_blocos(tela, "marca"), [])
        self.assertIn("gerar", [b["acao"] for b in _blocos(tela, "botao")])  # Dá para tentar de novo

    def test_a_tela_cabe_no_limite_do_motor_com_duas_tarefas_e_link_em_todos_os_dias(self):
        tarefas = [{"id": "treino", "texto": "T" * 300, "min": 10, "link": ""}, {"id": "trilha:x", "texto": "Estudar", "min": 15, "link": "https://exemplo.test/busca?q=x"}]
        cheio = [(HOJE + timedelta(days=i), tarefas) for i in range(7)]
        with mock.patch.object(plano, "plano_atual", return_value=cheio):
            tela = self.abrir()
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertTrue(all(len(m["rotulo"]) <= celular.MAX_ROTULO and m["rotulo"].endswith("(10 min)") for m in _blocos(tela, "marca") if m["dados"]["i"] == "treino"))  # Corta o texto, não os minutos


class TestMarcar(Base):
    def test_marcar_grava_e_atualiza_a_sequencia_e_o_progresso(self):
        marca = next(m for m in _blocos(self.abrir(), "marca") if m["dados"]["i"] == "treino")
        depois = celular.validar(self.tocar(marca, True))
        self.assertEqual(plano.feitas(HOJE), {"treino"})
        self.assertIn("🔥 1 dia seguido", _texto(depois))
        self.assertIn("1 de ", _texto(depois))
        self.assertTrue(next(m for m in _blocos(depois, "marca") if m["dados"]["i"] == "treino")["marcado"])
        self.assertTrue(depois["manter"])  # A página fica onde estava

    def test_desmarcar_apaga_a_marca_e_a_sequencia(self):
        marca = next(m for m in _blocos(self.abrir(), "marca") if m["dados"]["i"] == "treino")
        self.tocar(marca, True)
        depois = celular.validar(self.tocar(marca, False))
        self.assertEqual(plano.feitas(HOJE), set())
        self.assertIn("Sem sequência ainda", _texto(depois))

    def test_a_sequencia_conta_os_dias_seguidos_de_antes(self):
        for dias_atras in (1, 2):
            plano.marcar(HOJE - timedelta(days=dias_atras), "treino")
        marca = next(m for m in _blocos(self.abrir(), "marca") if m["dados"]["i"] == "treino")
        self.assertIn("🔥 3 dias seguidos", _texto(celular.validar(self.tocar(marca, True))))

    def test_dia_que_nao_chegou_nao_marca(self):
        tela = celular.validar(celular_plano.agir("marcar", {"d": 3, "i": "treino", "marcada": True}, {}))
        self.assertEqual(plano.feitas(HOJE + timedelta(days=3)), set())
        self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
        self.assertIn("ainda não chegou", _texto(tela))

    def test_tarefa_que_nao_esta_no_plano_nao_grava_nada(self):
        for tarefa_id in ("inventada", "", None, 7, ["treino"]):
            tela = celular.validar(celular_plano.agir("marcar", {"d": 0, "i": tarefa_id, "marcada": True}, {}))
            self.assertIn("O plano mudou", _texto(tela))
        self.assertEqual(plano.feitas(HOJE), set())

    def test_posicao_do_dia_invalida_e_erro(self):
        for ruim in (-1, 7, 99, "0", None, True, 1.5):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                celular_plano.agir("marcar", {"d": ruim, "i": "treino", "marcada": True}, {})
        self.assertEqual(plano.feitas(HOJE), set())

    def test_gerar_de_novo_refaz_o_plano_e_mantem_as_marcas(self):
        marca = next(m for m in _blocos(self.abrir(), "marca") if m["dados"]["i"] == "treino")
        self.tocar(marca, True)
        with mock.patch.object(plano, "gerar", wraps=plano.gerar) as gerar:
            tela = celular.validar(celular_plano.agir("gerar", {}, {}))
        gerar.assert_called_once_with(HOJE)
        self.assertIn("Plano refeito", _texto(tela))
        self.assertTrue(next(m for m in _blocos(tela, "marca") if m["dados"]["i"] == "treino")["marcado"])

    def test_acao_desconhecida_volta_para_a_tela_inicial(self):
        self.assertEqual(celular.validar(celular_plano.agir("qualquer", {}, {}))["titulo"], celular_plano.TITULO)


class TestPeloMotor(Base):
    def test_pelo_motor_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_plano",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertEqual([f.ID for f in celular.funcoes()], ["plano"])
            tela = celular.agir("plano")
            marca = next(m for m in _blocos(tela, "marca") if m["dados"]["i"] == "treino")
            depois = celular.agir("plano", marca["acao"], {**marca["dados"], "marcada": True}, {})
        self.assertEqual(plano.feitas(HOJE), {"treino"})
        self.assertIn("🔥 1 dia seguido", _texto(depois))

    def test_a_lupa_do_celular_acha_pelo_titulo_e_pelo_resumo(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_plano",)), mock.patch.dict(celular._cache, {"modulos": None}):
            for busca in ("plano de estudos", "sequencia", "dias seguidos"):
                itens = [i for b in celular.indice(busca)["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
                self.assertEqual([i["rotulo"] for i in itens], [celular_plano.TITULO], busca)


if __name__ == "__main__":
    unittest.main()
