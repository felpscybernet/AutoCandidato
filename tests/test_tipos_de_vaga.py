"""Tipos de vaga (nota, currículo e carta de cada tipo) e vagas sem e-mail nem WhatsApp (link de inscrição e presencial)."""
import json
import os
import sqlite3
import unittest
from contextlib import closing
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.config_manager as config_mgr
import modules.curriculo_ia as curriculo_ia
import modules.email_manager as email_mgr
import modules.followup as followup
import modules.vagas_whatsapp as vagas

ESTOQUE_PRESENCIAL = """CONTRATA-SE
Auxiliar de Estoque
Interessados comparecer com currículo
na QS 1, Rua 210, Lote 40, Loja 3, Taguatinga
de segunda a sexta, das 8h às 11h"""

SUPORTE_PELO_LINK = """Vaga: Analista de Suporte Júnior
Empresa: TechDF
Requisitos: Windows, redes e atendimento a usuários.
Inscrições em: https://techdf.gupy.io/jobs/12345"""

DEV_POR_EMAIL = """Vaga: Desenvolvedor Python Júnior
Requisitos: Python, Django e SQL.
Currículo para vagas@devsoft.com.br"""

ESTOQUE_POR_EMAIL = """Vaga: Auxiliar de Estoque
Ensino médio completo, disponibilidade de horário.
Currículo para rh@mercadodf.com.br"""


class TestClassificacao(unittest.TestCase):
    def test_cargos_reais_das_vagas_da_rainha(self):
        esperado = {"Auxiliar de Expedição": "Operacional", "Assistente de Departamento Pessoal": "Administrativo",
                    "Ajudante de Depósito": "Operacional", "Suporte Técnico de TI": "TI", "Vendedor Externo": "Atendimento",
                    "Administrativo Comercial": "Administrativo", "Desenvolvedor C#/.NET": "TI", "Recepcionista": "Atendimento",
                    "Operador de Galley – Hab. D": "Operacional", "Feirão de oportunidades": ""}
        self.assertEqual({cargo: categorias.classificar(cargo) for cargo in esperado}, esperado)

    def test_sem_cargo_usa_o_texto_do_anuncio(self):
        self.assertEqual(categorias.classificar("", "Pessoa para o estoque da loja, conferência de mercadorias"), "Operacional")

    def test_tipo_sugerido_pela_ia(self):
        self.assertEqual(categorias.validar("administrativo", "Vendedor"), "Administrativo")  # A IA leu o anúncio inteiro
        self.assertEqual(categorias.validar("Gerência", "Vendedor Externo"), "Atendimento")  # Valor inválido: leitura local

    def test_nota_minima_e_curriculo_de_cada_tipo(self):
        cfg = {"nota_minima_envio_automatico": 15, "nota_minima_ti": 60, "curriculo_ti": __file__, "curriculo_operacional": "nao-existe.pdf"}
        self.assertEqual(categorias.nota_minima("TI", cfg), 60)
        self.assertEqual(categorias.nota_minima("Operacional", cfg), 15)  # Sem valor próprio: vale a nota geral
        self.assertEqual(categorias.nota_minima("", cfg), 15)
        self.assertEqual(categorias.curriculo("TI", cfg, "perfil.pdf"), __file__)
        self.assertEqual(categorias.curriculo("Operacional", cfg, "perfil.pdf"), "perfil.pdf")  # Arquivo inexistente


class TestConfiguracaoAntiga(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_nota_minima_antiga_vale_para_todos_os_tipos(self):
        with open(config_mgr.CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump({"nota_minima_envio_automatico": 0}, f)
        cfg = config_mgr.carregar_configuracoes()
        self.assertEqual([cfg[f"nota_minima_{c}"] for c in ("ti", "administrativo", "atendimento", "operacional")], [0, 0, 0, 0])

    def test_segundo_plano_liga_uma_vez_para_quem_ja_tinha_o_arquivo(self):
        """06/11/2026: o usuário pediu o app em segundo plano, como a Steam. Quem já tinha o arquivo com a opção desligada ganha a opção
        ligada uma vez; se desligar depois, fica desligada."""
        with open(config_mgr.CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump({"minimizar_para_bandeja": False}, f)
        cfg = config_mgr.carregar_configuracoes()
        self.assertTrue(cfg["minimizar_para_bandeja"])
        self.assertIn("segundo_plano_4170", cfg["migracoes_feitas"])
        with open(config_mgr.CONFIG_FILE, encoding="utf-8") as f:
            gravado = json.load(f)
        self.assertTrue(gravado["minimizar_para_bandeja"])  # Gravado no arquivo
        gravado["minimizar_para_bandeja"] = False  # Você desligou depois, em Configurações
        with open(config_mgr.CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(gravado, f)
        self.assertFalse(config_mgr.carregar_configuracoes()["minimizar_para_bandeja"])  # A sua escolha vale


class TestMigracaoDoBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def test_banco_antigo_ganha_as_colunas_novas_sem_perder_nada(self):
        caminho = os.path.join(self.ambiente.pasta.name, "antigo.db")
        with closing(sqlite3.connect(caminho)) as con:  # Estrutura da versão 2.3 (sem tipo, link, endereço e preparação)
            con.executescript(cand_db.SCHEMA.split("-- Entrevistas")[0])
            for tabela, colunas in cand_db.COLUNAS_NOVAS.items():
                for coluna in colunas:
                    self.assertNotIn(coluna, {l[1] for l in con.execute(f"PRAGMA table_info({tabela})")})
            con.execute("INSERT INTO candidaturas (criado_em, atualizado_em, destinatario) VALUES ('2026-10-01', '2026-10-01', 'rh@a.com')")
            con.commit()
        cand_db.inicializar(caminho)
        candidatura, = cand_db.listar()
        self.assertEqual((candidatura["destinatario"], candidatura["categoria"], candidatura["preparacao"]), ("rh@a.com", "", ""))
        self.assertTrue(os.path.exists(caminho + f".antes-v{cand_db.VERSAO_ESQUEMA}.bak"))  # Cópia antes de mudar a estrutura
        with closing(sqlite3.connect(caminho)) as con:
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], cand_db.VERSAO_ESQUEMA)
        cand_db.inicializar(caminho)  # Abrir de novo não migra (nem copia) outra vez
        self.assertEqual(len(cand_db.listar()), 1)

    def test_banco_novo_nao_precisa_de_copia(self):
        caminho = os.path.join(self.ambiente.pasta.name, "novo.db")
        cand_db.inicializar(caminho)
        self.assertFalse(os.path.exists(caminho + ".antes-v2.bak"))


class TestVagasPorTipo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_ti=40, nota_minima_operacional=0,
                                          carta_sob_medida_automatica=False)
        self.smtp = SmtpFalso()
        self.notas = []
        self._patches = [mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp),
                         mock.patch.object(curriculo_ia, "obter_texto_curriculo", return_value="Técnico em informática."),
                         mock.patch.object(curriculo_ia, "calcular_compatibilidade",
                                           side_effect=lambda *a, **k: self.notas.append(k.get("categoria")) or {"nota": 30})]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.ambiente.encerrar()

    def test_cada_tipo_tem_a_sua_nota_minima(self):
        dev, = vagas.processar_mensagem(DEV_POR_EMAIL, origem="Rainha")
        estoque, = vagas.processar_mensagem(ESTOQUE_POR_EMAIL, origem="Rainha")
        self.assertEqual((dev["categoria"], dev["decisao"]), ("TI", vagas.IGNORADA))  # 30 < 40 de TI
        self.assertIn("mínimo de 40 para vagas de TI", dev["motivo"])
        self.assertEqual((estoque["categoria"], estoque["decisao"]), ("Operacional", vagas.ENVIADA))  # Mínimo 0: nem calcula a nota
        self.assertEqual(self.notas, ["TI"])  # A IA recebe o tipo da vaga para usar a régua certa
        self.assertEqual([e["to"] for e in self.smtp.enviados], ["rh@mercadodf.com.br"])
        self.assertEqual(cand_db.listar()[0]["categoria"], "Operacional")  # O funil guarda o tipo
        self.assertEqual(cand_db.obter_vaga_recebida(estoque["id"])["categoria"], "Operacional")

    def test_curriculo_proprio_do_tipo_vai_anexado(self):
        curriculo_operacional = os.path.join(self.ambiente.pasta.name, "cv_operacional.pdf")
        with open(curriculo_operacional, "wb") as f:
            f.write(b"%PDF-1.4")
        config_mgr._current_config["curriculo_operacional"] = curriculo_operacional
        vagas.processar_mensagem(ESTOQUE_POR_EMAIL, origem="Rainha")
        self.assertEqual(self.smtp.enviados[0]["attachments"], curriculo_operacional)

    def test_carta_e_compatibilidade_recebem_a_orientacao_do_tipo(self):
        pedidos = []
        with mock.patch.object(curriculo_ia.ia, "gerar_json", side_effect=lambda parts, *a, **k: pedidos.append(parts[0]["text"]) or
                               {"nota": 70, "pontos_fortes": [], "lacunas": [], "resumo": "", "assunto": "A", "corpo": "B"}):
            curriculo_ia._compatibilidade_ia("CV", "Vaga de estoque", "Operacional")
            curriculo_ia.gerar_carta_sob_medida("CV", "Vaga de estoque", {}, "Maria Silva", categoria="Operacional")
            curriculo_ia.gerar_carta_sob_medida("CV", "Vaga de dev", {}, "Maria Silva", categoria="TI")
        self.assertIn("vaga operacional", pedidos[0])
        self.assertIn("não fale de programação", pedidos[1])
        self.assertIn("Entre 80 e 140 palavras", pedidos[1])
        self.assertNotIn("não fale de programação", pedidos[2])


class TestVagasSemEmailNemWhatsApp(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, whatsapp_enviar_pelo_whatsapp=True)
        self.smtp = SmtpFalso()
        self._smtp = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self._smtp.start()

    def tearDown(self):
        self._smtp.stop()
        self.ambiente.encerrar()

    def test_cartaz_presencial_vira_tarefa_com_endereco_e_horario(self):
        vaga, = vagas.processar_mensagem(ESTOQUE_PRESENCIAL, origem="Rainha")
        self.assertEqual(vaga["decisao"], vagas.PRESENCIAL)
        self.assertEqual(vaga["endereco"], "na QS 1, Rua 210, Lote 40, Loja 3, Taguatinga")
        self.assertEqual(vaga["horario"], "segunda a sexta, das 8h às 11h")
        self.assertIn("das 8h às 11h", vaga["motivo"])
        self.assertEqual((self.smtp.enviados, self.ambiente.envios_whatsapp()), ([], []))  # Nada é enviado

    def test_vaga_com_link_vira_inscricao(self):
        vaga, = vagas.processar_mensagem(SUPORTE_PELO_LINK, origem="Rainha")
        self.assertEqual((vaga["decisao"], vaga["link"]), (vagas.INSCRICAO_LINK, "https://techdf.gupy.io/jobs/12345"))
        self.assertIn("techdf.gupy.io", vaga["motivo"])
        self.assertEqual(self.smtp.enviados, [])

    def test_sem_contato_nenhum_nao_inventa_endereco(self):
        vaga, = vagas.processar_mensagem("Vaga de auxiliar administrativo. Salário a combinar. Interessados aguardem.", origem="Rainha")
        self.assertEqual((vaga["decisao"], vaga["endereco"], vaga["link"]), (vagas.SEM_CONTATO, "", ""))

    def test_link_do_whatsapp_e_contato_e_nao_inscricao(self):
        vaga, = vagas.processar_mensagem("Vaga de vendedora. Currículo pelo WhatsApp: wa.me/5561900004333", origem="Rainha")
        self.assertEqual((vaga["whatsapp"], vaga["link"], vaga["decisao"]), ("61900004333", "", vagas.ENVIANDO_WHATSAPP))

    def test_ia_nao_pode_inventar_link_nem_endereco(self):
        resposta = {"vagas": [{"cargo": "Repositor", "empresa": "", "local": "", "categoria": "Operacional", "email": "",
                               "whatsapp": "", "link": "https://inventado.com/vaga", "endereco": "Rua das Flores, 100",
                               "horario": "amanhã às 9h", "assunto_pedido": "", "texto": "Vaga de repositor. Compareça à loja."}]}
        with mock.patch.object(vagas.ia, "gerar_json", return_value=resposta):
            vaga, = vagas.analisar_com_ia("Vaga de repositor. Compareça à loja.")
        # O local é a própria frase do anúncio; a rua e o horário que a IA inventou são descartados
        self.assertEqual((vaga["link"], vaga["endereco"], vaga["horario"], vaga["presencial"]),
                         ("", "Vaga de repositor. Compareça à loja.", "", True))

    def test_feirao_de_empregos_e_presencial_com_data_hora_e_local(self):
        """O Feirão ASAP (no aeroporto, das 9h às 14h) tinha ficado como 'sem contato'."""
        texto = ("Auxiliar de Produção - Feirão de Oportunidades ASAP Facilities, 30/10/2026, das 09h às 14h, "
                 "no Aeroporto Internacional de Brasília – Lago Sul, Brasília/DF.")
        vaga, = vagas.processar_mensagem(texto, origem="Rainha")
        self.assertEqual((vaga["decisao"], vaga["categoria"], vaga["horario"]), (vagas.PRESENCIAL, "Operacional", "30/10/2026, das 09h às 14h"))
        self.assertIn("Aeroporto Internacional de Brasília", vaga["endereco"])

    def test_vagas_antigas_sem_contato_sao_reavaliadas_ao_abrir_o_app(self):
        texto = "Açougueiro - Feirão de Oportunidades ASAP Facilities, 30/10/2026, das 09h às 14h, no Aeroporto de Brasília."
        antiga = cand_db.registrar_vaga_recebida(cargo="Açougueiro", texto=texto, decisao=vagas.SEM_CONTATO, motivo="Sem contato")
        sem_nada = cand_db.registrar_vaga_recebida(cargo="Vendedor", texto="Vaga de vendedor, salário a combinar.", decisao=vagas.SEM_CONTATO)
        self.assertEqual(vagas.reavaliar_sem_contato(), 1)
        vaga = cand_db.obter_vaga_recebida(antiga)
        self.assertEqual((vaga["decisao"], vaga["categoria"], vaga["horario"]), (vagas.PRESENCIAL, "Operacional", "30/10/2026, das 09h às 14h"))
        self.assertEqual(cand_db.obter_vaga_recebida(sem_nada)["decisao"], vagas.SEM_CONTATO)
        self.assertEqual(vagas.reavaliar_sem_contato(), 0)  # Abrir de novo não muda nada

    def test_marcar_como_feita_entra_no_funil_sem_follow_up(self):
        link, = vagas.processar_mensagem(SUPORTE_PELO_LINK, origem="Rainha")
        presencial, = vagas.processar_mensagem(ESTOQUE_PRESENCIAL, origem="Rainha")
        for vaga in (link, presencial):
            ok, detalhe = vagas.concluir_tarefa(vaga["id"])
            self.assertTrue(ok, detalhe)
            self.assertEqual(cand_db.obter_vaga_recebida(vaga["id"])["decisao"], vagas.ENVIADA)
        self.assertFalse(vagas.concluir_tarefa(link["id"])[0])  # Não registra duas vezes
        destinos = sorted(cand_db.descrever_destinatario(c["destinatario"]) for c in cand_db.listar())
        self.assertEqual(destinos, ["Link (techdf.gupy.io)", "Presencial"])
        antigas = [{**c, "criado_em": "2026-01-01 10:00:00", "ultimo_contato_em": "2026-01-01 10:00:00"} for c in cand_db.listar()]
        from datetime import datetime
        self.assertEqual(followup.candidaturas_para_followup(antigas, datetime(2026, 1, 20), 7, 1, 30), [])
        # A mesma vaga de novo não vira outra tarefa
        repetida, = vagas.processar_mensagem(SUPORTE_PELO_LINK, origem="Rainha")
        self.assertEqual(repetida["decisao"], vagas.DUPLICADA)


if __name__ == "__main__":
    unittest.main()
