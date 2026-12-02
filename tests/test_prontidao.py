"""4.22.0: Ferramentas > Prontidão dos robôs: o que já funcionou de verdade no seu uso e o que ainda não rodou (a homologação e o modo observador
que as IAs pediram em 05/11/2026). Só lê o banco: aqui, o banco é o de teste."""
import tkinter
import unittest
from datetime import datetime
from unittest import mock

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.linkedin_automacao as linkedin
import modules.manutencao as manutencao
import modules.prontidao as prontidao
import modules.whatsapp_automation as wpp

AGORA = datetime(2026, 11, 17, 9, 0)


def _inserir(sql, *parametros):
    with cand_db._conexao(escrita=True) as con:
        con.execute(sql, parametros)


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _itens(self):
        return {nome: (situacao, detalhe) for situacao, nome, detalhe in prontidao.itens(AGORA)}


class TestProntidao(Base):
    def test_app_novo_nada_foi_provado(self):
        itens = self._itens()
        self.assertEqual(len(itens), len(prontidao.ITENS))
        self.assertEqual(itens["Leitura das vagas do WhatsApp"][0], prontidao.NUNCA)
        self.assertEqual(itens["Currículo por e-mail"], (prontidao.NUNCA, "nenhum currículo enviado por aqui ainda"))
        self.assertEqual(itens["Candidatura simplificada do LinkedIn"][0], prontidao.DESLIGADO)  # Vem desligada
        self.assertEqual(itens["Avisos pelo Telegram"][0], prontidao.DESLIGADO)

    def test_o_que_funcionou_de_verdade(self):
        cand_db.meta_salvar("whatsapp_canario", "2026-11-16 23:11:28 | 5 de 5 partes da página encontradas")
        candidatura = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa")
        for canal in ("E-mail", "E-mail", "WhatsApp"):
            _inserir("INSERT INTO registro_envios (candidatura_id, enviado_em, canal, destino) VALUES (?, ?, ?, ?)", candidatura, "2026-11-16 08:51:32",
                     canal, "x")
        itens = self._itens()
        self.assertEqual(itens["Leitura das vagas do WhatsApp"][0], prontidao.PROVADO)
        self.assertEqual(itens["Currículo por e-mail"], (prontidao.PROVADO, "2 currículos enviados, o último em 16/11 às 08:51"))
        self.assertEqual(itens["Currículo pelo WhatsApp"], (prontidao.PROVADO, "1 currículo enviado, o último em 16/11 às 08:51"))

    def test_canario_incompleto_ou_antigo_pede_atencao(self):
        cand_db.meta_salvar("whatsapp_canario", "2026-11-16 23:11:28 | 4 de 5 partes da página encontradas")
        situacao, detalhe = self._itens()["Leitura das vagas do WhatsApp"]
        self.assertEqual(situacao, prontidao.ATENCAO)
        self.assertIn("pode ter mudado", detalhe)
        cand_db.meta_salvar("whatsapp_canario", "2026-11-01 08:00:00 | 5 de 5 partes da página encontradas")
        self.assertEqual(self._itens()["Leitura das vagas do WhatsApp"][0], prontidao.ATENCAO)  # Faz tempo que o WhatsApp do app não abre

    def test_post_sem_saber_a_conta_ou_na_conta_errada(self):
        cand_db.meta_salvar(linkedin.META_ENTROU, "")  # Como quem ainda não entrou pelo app
        _inserir("INSERT INTO posts_linkedin (dia, criado_em, texto, status, publicado_em) VALUES (?, ?, ?, ?, ?)",
                 "2026-11-16", "2026-11-16 08:53:45", "Post", "Publicado", "2026-11-16 12:22:47")
        situacao, detalhe = self._itens()["Post do LinkedIn"]
        self.assertEqual(situacao, prontidao.ATENCAO)
        self.assertIn("não se sabe em qual conta", detalhe)
        cand_db.meta_salvar(linkedin.META_CONTA, "maria-silva-123")
        self.assertEqual(self._itens()["Post do LinkedIn"][0], prontidao.PROVADO)
        config_mgr._current_config["meu_linkedin"] = "linkedin.com/in/outra-conta"
        situacao, detalhe = self._itens()["Post do LinkedIn"]
        self.assertEqual(situacao, prontidao.ATENCAO)
        self.assertIn("Trocar de conta", detalhe)

    def test_robo_de_respostas_mostra_o_modo(self):
        config_mgr._current_config["robo_responder_sozinho"] = False
        self.assertIn("modo ensaio", self._itens()["Robô de respostas"][1])
        config_mgr._current_config["robo_preparar_respostas"] = False
        self.assertEqual(self._itens()["Robô de respostas"][0], prontidao.DESLIGADO)

    def test_um_item_com_problema_nao_derruba_os_outros(self):
        def quebrado(cfg, momento):
            raise RuntimeError("banco estranho")
        with mock.patch.object(prontidao, "ITENS", (quebrado,) + prontidao.ITENS[1:]):
            resultado = prontidao.itens(AGORA)
        self.assertEqual(len(resultado), len(prontidao.ITENS))
        self.assertEqual(resultado[0][0], prontidao.ATENCAO)
        self.assertIn("RuntimeError", resultado[0][2])

    def test_texto_com_simbolos(self):
        texto = prontidao.texto([(prontidao.PROVADO, "A", "ok"), (prontidao.NUNCA, "B", "falta")])
        self.assertEqual(texto, "✅ A: ok\n🟡 B: falta")


class TestChromeDoWhatsApp(Base):
    def test_em_uso_pelo_monitor(self):
        with mock.patch.object(manutencao, "chrome_preso", return_value=[10]), mock.patch.object(wpp, "monitoramento_ativo", return_value=True):
            self.assertEqual(prontidao.chrome_do_whatsapp()[0], prontidao.PROVADO)

    def test_chrome_esquecido_segurando_o_perfil(self):
        with mock.patch.object(manutencao, "chrome_preso", return_value=[10]), mock.patch.object(wpp, "monitoramento_ativo", return_value=False):
            situacao, _, detalhe = prontidao.chrome_do_whatsapp()
        self.assertEqual(situacao, prontidao.ATENCAO)
        self.assertIn("Reparar o app", detalhe)

    def test_livre_e_sem_resposta_do_windows(self):
        with mock.patch.object(manutencao, "chrome_preso", return_value=[]), mock.patch.object(wpp, "monitoramento_ativo", return_value=False):
            self.assertEqual(prontidao.chrome_do_whatsapp()[0], prontidao.PROVADO)
        with mock.patch.object(manutencao, "chrome_preso", side_effect=OSError("sem PowerShell")):
            self.assertEqual(prontidao.chrome_do_whatsapp()[0], prontidao.ATENCAO)


class TestJanelaDaProntidao(Base):
    def test_abre_pelas_ferramentas(self):
        import modules.laboratorio_gui as laboratorio_gui
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        with mock.patch.object(prontidao, "chrome_do_whatsapp", return_value=(prontidao.PROVADO, "Chrome do WhatsApp do app", "fechado")), \
                mock.patch.object(laboratorio_gui, "_em_segundo_plano") as em_segundo_plano:
            refs = laboratorio_gui.abrir_prontidao(root)
            tarefa, mostrar, _ = em_segundo_plano.call_args.args
            self.assertIn("✅ Chrome do WhatsApp do app: fechado", tarefa())  # O Chrome é conferido fora da tela e entra no fim
        self.assertEqual(len(refs["itens"]), len(prontidao.ITENS))
        refs["dialogo"].destroy()


if __name__ == "__main__":
    unittest.main()
