"""Revisar meu perfil do LinkedIn no celular: os dois campos, a conferência vazia, a nota e os ✔ ou ✘ do PC, o que o mercado pede e o que não é guardado.
Os textos de perfil são exemplos inventados."""
import unittest
from unittest import mock

from apoio import AmbienteDeTeste

import modules.celular_perfil as perfil
import modules.celular_telas as celular
import modules.radar_ti as radar_ti
import modules.revisor_perfil as revisor

TITULO = "Analista de Suporte | Windows | Linux | Redes"
SOBRE = ("Atuo há 3 anos com suporte técnico e já resolvi mais de 40 chamados por semana, com Windows, Linux e redes. Procuro vaga de analista de suporte no DF. "
         "Contato: pessoa@exemplo.com.br")
SEM_VAGAS = {"cedo": True, "vagas": 3, "itens": []}
COM_VAGAS = {"cedo": False, "vagas": 40, "itens": [{"nome": "VPN", "porcentagem": 55, "tenho": False}, {"nome": "Linux", "porcentagem": 80, "tenho": True},
                                                    {"nome": "SQL", "porcentagem": 30, "tenho": False}]}


def _blocos(tela, tipo):
    return [b for b in tela["blocos"] if b["t"] == tipo]


def _textos(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def analisar(self, titulo=TITULO, sobre=SOBRE, radar=SEM_VAGAS):
        with mock.patch.object(radar_ti, "radar", return_value=radar):
            return celular.validar(perfil.agir("analisar", {}, {"titulo": titulo, "sobre": sobre}))


class TestTela(Base):
    def test_abre_com_os_dois_campos_vazios_e_o_botao(self):
        tela = celular.validar(perfil.abrir())
        self.assertEqual([(c["nome"], c["valor"]) for c in _blocos(tela, "campo")], [("titulo", ""), ("sobre", "")])
        self.assertEqual([(b["rotulo"], b["acao"]) for b in _blocos(tela, "botao")], [("🔍 Analisar", "analisar")])
        self.assertIn("nada é guardado, postado nem aberto no navegador", _textos(tela))
        self.assertIn("sugestões da IA ficam só no PC", _textos(tela))
        self.assertEqual(_blocos(tela, "aviso"), [])


class TestAnalisar(Base):
    def test_sem_nenhum_texto_avisa_em_vermelho_e_nao_confere(self):
        for titulo, sobre in (("", ""), ("   ", "\n \n"), (None, None)):
            with mock.patch.object(revisor, "revisar") as revisar:
                tela = celular.validar(perfil.agir("analisar", {}, {"titulo": titulo, "sobre": sobre}))
            revisar.assert_not_called()
            self.assertEqual([b["ok"] for b in _blocos(tela, "aviso")], [False])
            self.assertIn("Cole o título e o texto Sobre do seu perfil para analisar.", _textos(tela))
        self.assertEqual(celular.validar(perfil.agir("analisar", {}, {}))["blocos"][-1]["t"], "aviso")  # Sem os campos também

    def test_mostra_a_nota_e_as_oito_verificacoes_do_pc_na_mesma_ordem(self):
        tela = self.analisar()
        with mock.patch.object(radar_ti, "radar", return_value=SEM_VAGAS):
            esperado = revisor.revisar(TITULO, SOBRE)
        self.assertEqual(len(esperado["itens"]), 8)
        self.assertIn(f"Nota: {esperado['nota']} de 100", [b["texto"] for b in _blocos(tela, "aviso")])
        linhas = [b["texto"] for b in _blocos(tela, "texto") if b["texto"][:1] in "✔✘"]
        self.assertEqual(linhas, [f"{'✔' if ok else '✘'} {nome}\n{dica}" for nome, _peso, ok, dica in esperado["itens"]])

    def test_a_cor_do_aviso_segue_a_nota_de_70(self):
        bom = self.analisar()
        ruim = self.analisar(titulo="oi", sobre="x")
        nota = lambda tela: int(_blocos(tela, "aviso")[0]["texto"].split()[1])
        self.assertGreaterEqual(nota(bom), 70)
        self.assertEqual(_blocos(bom, "aviso")[0]["ok"], True)
        self.assertLess(nota(ruim), 70)
        self.assertEqual(_blocos(ruim, "aviso")[0]["ok"], False)

    def test_o_que_falta_aparece_com_a_dica_do_pc(self):
        tela = self.analisar(titulo="x", sobre="")
        self.assertIn("✘ Cargo no título", _textos(tela))
        self.assertIn("Cole o texto Sobre do seu perfil.", _textos(tela))

    def test_so_o_titulo_ou_so_o_sobre_ja_confere(self):
        for titulo, sobre in ((TITULO, ""), ("", SOBRE)):
            tela = self.analisar(titulo=titulo, sobre=sobre)
            self.assertTrue(any(b["texto"].startswith("Nota:") for b in _blocos(tela, "aviso")))

    def test_os_campos_voltam_com_o_que_foi_colado_e_sem_as_pontas_em_branco(self):
        tela = self.analisar(titulo="  " + TITULO + "\n", sobre=SOBRE + "\n\n")
        self.assertEqual({c["nome"]: c["valor"] for c in _blocos(tela, "campo")}, {"titulo": TITULO, "sobre": SOBRE})

    def test_botoes_e_campos_ficam_antes_do_resultado(self):
        tipos = [b["t"] for b in self.analisar()["blocos"]]
        self.assertLess(max(i for i, t in enumerate(tipos) if t in ("campo", "botao")), tipos.index("aviso"))

    def test_ajuda_continua_na_tela_do_resultado(self):
        self.assertIn("nada é guardado", _textos(self.analisar()))


class TestMercado(Base):
    def test_sem_vagas_suficientes_diz_o_minimo_que_o_app_precisa(self):
        texto = _textos(self.analisar(radar=SEM_VAGAS))
        self.assertIn("O que o mercado pede", [b["texto"] for b in _blocos(self.analisar(radar=SEM_VAGAS), "secao")])
        self.assertIn(f"o app precisa ter lido {radar_ti.MINIMO_DE_VAGAS} vagas de TI nos últimos {radar_ti.DIAS} dias", texto)

    def test_lista_so_o_que_o_texto_nao_cita_com_a_porcentagem(self):
        texto = _textos(self.analisar(radar=COM_VAGAS))
        self.assertIn("Nas 40 vagas de TI lidas pelo app", texto)
        self.assertIn("• VPN (55% das vagas)", texto)
        self.assertIn("• SQL (30% das vagas)", texto)
        self.assertNotIn("• Linux", texto)  # O texto já cita
        self.assertIn("o app nunca decide isso por você", texto)

    def test_quando_o_texto_cita_tudo_diz_isso(self):
        todos = {"cedo": False, "vagas": 25, "itens": [{"nome": "Linux", "porcentagem": 80, "tenho": True}]}
        self.assertIn("O seu texto cita as tecnologias que mais aparecem nas 25 vagas", _textos(self.analisar(radar=todos)))

    def test_falha_do_radar_nao_derruba_a_conferencia(self):
        with mock.patch.object(radar_ti, "radar", side_effect=RuntimeError("banco indisponível")):
            tela = celular.validar(perfil.agir("analisar", {}, {"titulo": TITULO, "sobre": SOBRE}))
        self.assertIn("Ainda não dá para comparar", _textos(tela))
        self.assertTrue(any(b["texto"].startswith("Nota:") for b in _blocos(tela, "aviso")))


class TestPeloMotor(Base):
    def test_fluxo_pelo_motor_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", ("celular_perfil",)), mock.patch.dict(celular._cache, {"modulos": None}), \
                mock.patch.object(radar_ti, "radar", return_value=SEM_VAGAS):
            self.assertEqual([f.ID for f in celular.funcoes()], ["perfil"])
            tela = celular.agir("perfil", "analisar", {}, {"titulo": TITULO, "sobre": SOBRE})
        self.assertTrue(any(b.get("texto", "").startswith("Nota:") for b in tela["blocos"]))


if __name__ == "__main__":
    unittest.main()
