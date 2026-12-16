"""Robô de respostas: a IA escreve a resposta de cada recrutador; o simples sai sozinho (com a chave ligada) e o resto espera você.
A IA é falsa nos testes: o que se testa é o que o app faz com a leitura dela (o que sai sozinho, o que espera, como sai e o que avisa)."""
import queue
import threading
import tkinter
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso
from test_inbox import ImapFalso, _email

import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.central_gui as central_gui
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.ia_cliente as ia
import modules.inbox_monitor as inbox
import modules.proximas_acoes as proximas_acoes
import modules.robo_gui as robo_gui
import modules.robo_respostas as robo
import modules.whatsapp_automation as wpp
import modules.whatsapp_seguranca as seguranca

CURRICULO = "Maria Silva. Operadora de caixa no Mercado Bom por 2 anos. Ensino médio completo. Excel básico."
LEGENDA = "Olá! Tenho interesse na vaga de Vendedora que vocês divulgaram. Segue meu currículo em anexo. Fico à disposição para uma entrevista."


def _analise(**campos):
    return {"quem_escreveu": "recrutador", "categoria": "cumprimento", "resposta": "Olá! Obrigada pelo retorno. Tenho interesse na vaga.",
            "anexar_curriculo": False, "precisa_de_voce": "", "resumo": "A empresa cumprimentou.", **campos}

def _horas_atras(horas):
    return (datetime.now() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")


class BaseDoRobo(unittest.TestCase):
    """IA falsa (devolve o que o teste mandar), currículo fixo e avisos do celular guardados numa lista."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        config_mgr._current_config.update(robo_responder_sozinho=True)
        self.leituras = [_analise()]
        self.pedidos, self.avisos = [], []

        def ia_falsa(parts, schema, **_):
            self.pedidos.append(parts[0]["text"])
            leitura = self.leituras.pop(0) if len(self.leituras) > 1 else self.leituras[0]
            if isinstance(leitura, Exception):
                raise leitura
            return dict(leitura)
        self._patches = [mock.patch.object(robo.ia, "ia_configurada", return_value=True), mock.patch.object(robo.ia, "gerar_json", side_effect=ia_falsa),
                         mock.patch.object(robo, "_texto_do_curriculo", return_value=CURRICULO),
                         mock.patch.object(robo.inbox, "voce_ja_respondeu", return_value=False),  # Nada de IMAP de verdade
                         mock.patch.object(robo.notificacoes, "notificar", side_effect=lambda titulo, texto, chave=None, **_: self.avisos.append((titulo, texto)))]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self.ambiente.encerrar()


class TestOQueSaiSozinho(unittest.TestCase):
    FATOS = "- Nome: Maria Silva\n- Telefone: (61) 90000-1234\n- LinkedIn: linkedin.com/in/maria-silva\n" + CURRICULO

    def test_numero_que_nao_esta_nos_seus_dados_segura_a_resposta(self):
        problemas = robo.problemas_da_resposta("Posso ir na quinta às 14h.", robo.EMAIL, self.FATOS)
        self.assertTrue(any("número" in p and "14" in p for p in problemas), problemas)
        self.assertTrue(any("salário" in p or "número" in p for p in robo.problemas_da_resposta("Aceito R$ 1.800.", robo.WHATSAPP, self.FATOS)))

    def test_o_que_esta_nos_seus_dados_passa(self):
        texto = "Olá! Trabalhei 2 anos como operadora de caixa. Meu telefone é (61) 90000-1234 e meu LinkedIn é https://www.linkedin.com/in/maria-silva."
        self.assertEqual(robo.problemas_da_resposta(texto, robo.EMAIL, self.FATOS), [])

    def test_confirmar_ou_aceitar_e_decisao_sua(self):
        self.assertTrue(any("confirmar ou aceitar" in p for p in robo.problemas_da_resposta("Confirmo a entrevista, estarei aí.", robo.EMAIL, self.FATOS)))
        self.assertTrue(robo.problemas_da_resposta("Combinado! Posso começar amanhã.", robo.WHATSAPP, self.FATOS))
        # Dizer que vai confirmar não é confirmar: é a resposta de espera de um convite
        self.assertEqual(robo.problemas_da_resposta("Obrigada pelo convite! Tenho interesse e vou confirmar o horário em seguida.", robo.EMAIL, self.FATOS), [])

    def test_link_e_email_inventados_seguram_a_resposta(self):
        self.assertTrue(robo.problemas_da_resposta("Veja meu portfólio: https://exemplo.com/maria", robo.EMAIL, self.FATOS))
        self.assertTrue(robo.problemas_da_resposta("Pode mandar para maria@exemplo.com.", robo.EMAIL, self.FATOS))

    def test_campo_sem_preencher_e_resposta_longa_seguram(self):
        self.assertTrue(robo.problemas_da_resposta("Minha pretensão é {minha_pretensao}.", robo.EMAIL, self.FATOS))
        self.assertTrue(robo.problemas_da_resposta("Tenho interesse. " * 60, robo.WHATSAPP, self.FATOS))
        self.assertEqual(robo.problemas_da_resposta("  ", robo.EMAIL, self.FATOS), ["a resposta ficou vazia"])

    def test_decisao(self):
        cfg = {**config_mgr.DEFAULT_CONFIG, "robo_responder_sozinho": True}
        decidir = lambda cfg=cfg, conversa=0, hoje=0, **campos: robo.decidir(_analise(**campos), robo.EMAIL, self.FATOS, cfg, conversa, hoje)
        self.assertEqual(decidir()[0], robo.ENVIANDO)
        self.assertEqual(decidir(cfg={**cfg, "robo_responder_sozinho": False}), (robo.ESPERANDO, "a chave 'Enviar sozinho' está desligada"))
        self.assertEqual(decidir(quem_escreveu="candidato")[0], robo.SEM_RESPOSTA)
        self.assertEqual(decidir(quem_escreveu="sistema")[0], robo.SEM_RESPOSTA)
        self.assertEqual(decidir(categoria="oferta"), (robo.ESPERANDO, "proposta de emprego: quem responde é você"))
        self.assertEqual(decidir(categoria="outro")[0], robo.ESPERANDO)
        self.assertEqual(decidir(categoria="pergunta", precisa_de_voce="Informar a pretensão salarial"),
                         (robo.ESPERANDO, "depende de você: Informar a pretensão salarial"))
        # Convite: a resposta de espera sai sozinha e o que falta vai no aviso
        self.assertEqual(decidir(categoria="entrevista", precisa_de_voce="Confirmar quinta às 14h")[0], robo.ENVIANDO)
        self.assertIn("3 vezes", decidir(conversa=3)[1])
        self.assertIn("limite de 15", decidir(hoje=15)[1])
        self.assertEqual(decidir(resposta="")[0], robo.ESPERANDO)
        antiga = robo.decidir(_analise(), robo.EMAIL, self.FATOS, cfg, 0, 0, idade=timedelta(hours=13))
        self.assertEqual(antiga[0], robo.ESPERANDO)
        self.assertIn("mais de 12 horas", antiga[1])
        self.assertEqual(robo.decidir(_analise(), robo.EMAIL, self.FATOS, cfg, 0, 0, idade=timedelta(hours=2))[0], robo.ENVIANDO)
        whatsapp_desligado = {**cfg, "robo_responder_whatsapp": False}
        self.assertEqual(robo.decidir(_analise(), robo.WHATSAPP, self.FATOS, whatsapp_desligado, 0, 0)[0], robo.ESPERANDO)


class TestPorEmail(BaseDoRobo):
    def setUp(self):
        super().setUp()
        self.id = cand_db.registrar_candidatura("rh@lojaboa.com.br", assunto="Candidatura - Operadora de Caixa", remetente="eu@gmail.com",
                                                message_id="<cv1@gmail.com>", empresa="Loja Boa", vaga="Operadora de Caixa", data=_horas_atras(30))
        self.smtp = SmtpFalso()
        self._smtp = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        self._smtp.start()

    def tearDown(self):
        self._smtp.stop()
        super().tearDown()

    def _responder(self, texto="Olá, Maria! Recebemos o seu currículo.", recebida_id="<r1@lojaboa.com.br>", de="rh@lojaboa.com.br"):
        return robo.responder(robo.EMAIL, cand_db.obter(self.id), texto, recebida_id, de=de, assunto="Re: Candidatura - Operadora de Caixa",
                              referencias="<cv1@gmail.com>")

    def test_o_simples_sai_sozinho_na_mesma_conversa_do_email(self):
        linha = self._responder()
        self.assertEqual(linha["situacao"], robo.ENVIADA_SOZINHA)
        enviado, = self.smtp.enviados
        self.assertEqual((enviado["to"], enviado["subject"]), ("rh@lojaboa.com.br", "Re: Candidatura - Operadora de Caixa"))
        self.assertEqual(enviado["headers"], {"In-Reply-To": "<r1@lojaboa.com.br>", "References": "<cv1@gmail.com> <r1@lojaboa.com.br>"})
        self.assertIsNone(enviado["attachments"])
        self.assertEqual(enviado["contents"], _analise()["resposta"])
        self.assertTrue(any(e["tipo"] == "robo" and e["message_id"] == enviado["message_id"] for e in cand_db.eventos(self.id)))
        self.assertIn(enviado["message_id"], cand_db.message_ids_enviados([self.id])[self.id])  # A próxima resposta dele cai na mesma candidatura
        (titulo, texto), = self.avisos
        self.assertEqual(titulo, "🤖 Respondi Loja Boa")
        self.assertIn("Recebemos o seu currículo", texto)

    def test_com_a_chave_desligada_a_resposta_espera_voce_e_vai_para_o_celular(self):
        config_mgr._current_config["robo_responder_sozinho"] = False
        linha = self._responder()
        self.assertEqual(linha["situacao"], robo.ESPERANDO)
        self.assertEqual(self.smtp.enviados, [])
        (titulo, texto), = self.avisos
        self.assertEqual(titulo, "💬 Loja Boa respondeu: a resposta está pronta")
        self.assertIn(_analise()["resposta"], texto)
        self.assertIn("Responder recrutador", texto)
        self.assertEqual(robo.sugestao_aberta(self.id)["id"], linha["id"])

    def test_pedido_de_curriculo_vai_com_o_anexo(self):
        self.leituras = [_analise(categoria="pede_curriculo", anexar_curriculo=True, resposta="Olá! Segue o meu currículo em anexo.")]
        self._responder("Pode mandar o currículo em PDF?")
        self.assertEqual(self.smtp.enviados[0]["attachments"], self.ambiente.curriculo)

    def test_convite_sai_a_resposta_de_espera_e_o_aviso_do_que_falta(self):
        self.leituras = [_analise(categoria="entrevista", precisa_de_voce="Confirmar a entrevista de quinta às 14h",
                                  resposta="Olá! Obrigada pelo convite. Tenho interesse e vou confirmar o horário em seguida.")]
        linha = self._responder("Pode vir para uma entrevista na quinta às 14h?")
        self.assertEqual(linha["situacao"], robo.ENVIADA_SOZINHA)
        self.assertIn("Falta você: Confirmar a entrevista de quinta às 14h", self.avisos[0][1])

    def test_resposta_que_confirma_o_horario_nao_sai_sozinha(self):
        self.leituras = [_analise(categoria="entrevista", resposta="Confirmo a entrevista na quinta às 14h!")]
        linha = self._responder("Pode vir para uma entrevista na quinta às 14h?")
        self.assertEqual(linha["situacao"], robo.ESPERANDO)
        self.assertIn("confirmar ou aceitar", linha["motivo"])
        self.assertNotIn("número", linha["motivo"])  # Desde a 4.24.0 a hora que o recrutador mandou ('14h') pode aparecer; o 'Confirmo' é que segura
        self.assertEqual(self.smtp.enviados, [])

    def test_proposta_e_pergunta_sem_resposta_nos_seus_dados_esperam_voce(self):
        self.leituras = [_analise(categoria="oferta", resposta="Muito obrigada! Vou responder em breve."),
                         _analise(categoria="pergunta", precisa_de_voce="Informar a pretensão salarial", resposta="Olá! Tenho interesse.")]
        self.assertEqual(self._responder("Temos uma proposta para você!")["situacao"], robo.ESPERANDO)
        self.assertEqual(self._responder("Qual a sua pretensão?", "<r2@lojaboa.com.br>")["situacao"], robo.ESPERANDO)
        self.assertEqual(self.smtp.enviados, [])

    def test_mensagem_sua_ou_automatica_nao_recebe_resposta_nem_aviso(self):
        self.leituras = [_analise(quem_escreveu="candidato", resposta=""), _analise(quem_escreveu="sistema", resposta="")]
        self.assertEqual(self._responder()["situacao"], robo.SEM_RESPOSTA)
        self.assertEqual(self._responder(recebida_id="<r2@lojaboa.com.br>")["situacao"], robo.SEM_RESPOSTA)
        self.assertEqual((self.smtp.enviados, self.avisos), ([], []))
        self.assertIsNone(robo.sugestao_aberta(self.id))

    def test_mensagem_de_quando_o_app_estava_fechado_espera_voce(self):
        linha = robo.responder(robo.EMAIL, cand_db.obter(self.id), "Pode vir amanhã às 9h?", "<velha@lojaboa.com.br>", de="rh@lojaboa.com.br",
                               recebida_em=datetime.now() - timedelta(hours=20))
        self.assertEqual(linha["situacao"], robo.ESPERANDO)
        self.assertIn("mais de 12 horas", linha["motivo"])
        self.assertEqual(self.smtp.enviados, [])

    def test_a_mesma_mensagem_nunca_e_respondida_duas_vezes(self):
        self._responder()
        self.assertIsNone(self._responder())
        self.assertEqual((len(self.pedidos), len(self.smtp.enviados)), (1, 1))

    def test_endereco_que_nao_recebe_resposta_e_ignorado(self):
        self.assertIsNone(self._responder(de="no-reply@gupy.io"))
        self.assertIsNone(self._responder(recebida_id="<r2@x>", de="noreply@x.com"))  # E a lista de bloqueio também vale
        self.assertEqual(self.pedidos, [])

    def test_ia_fora_do_ar_deixa_para_voce(self):
        self.leituras = [ia.IAErro("cota esgotada")]
        self.assertIsNone(self._responder())
        self.assertEqual((cand_db.robo_da_candidatura(self.id), self.smtp.enviados), ([], []))

    def test_robo_desligado_nem_chama_a_ia(self):
        config_mgr._current_config["robo_preparar_respostas"] = False
        self.assertIsNone(self._responder())
        self.assertEqual(self.pedidos, [])

    def test_tres_respostas_sozinho_por_conversa_e_depois_e_com_voce(self):
        situacoes = [self._responder(recebida_id=f"<r{i}@lojaboa.com.br>")["situacao"] for i in range(4)]
        self.assertEqual(situacoes, [robo.ENVIADA_SOZINHA] * 3 + [robo.ESPERANDO])
        self.assertIn("3 vezes", cand_db.robo_da_candidatura(self.id)[-1]["motivo"])

    def test_limite_por_dia(self):
        config_mgr._current_config["robo_max_por_dia"] = 1
        outra = cand_db.registrar_candidatura("vagas@outra.com.br", remetente="eu@gmail.com", empresa="Outra", data=_horas_atras(30))
        self._responder()
        linha = robo.responder(robo.EMAIL, cand_db.obter(outra), "Oi, Maria!", "<o1@outra.com.br>", de="vagas@outra.com.br")
        self.assertEqual(linha["situacao"], robo.ESPERANDO)
        self.assertIn("limite de 1", linha["motivo"])

    def test_falha_no_envio_fica_para_voce_com_aviso(self):
        self.smtp.send = mock.Mock(side_effect=OSError("sem internet"))
        linha = self._responder()
        self.assertEqual(linha["situacao"], robo.FALHOU)
        self.assertEqual(self.avisos[-1][0], "⚠️ Resposta não enviada")
        self.assertEqual(robo.sugestao_aberta(self.id)["id"], linha["id"])

    def test_se_voce_ja_respondeu_pelo_gmail_o_robo_nao_manda_nada(self):
        with mock.patch.object(robo.inbox, "voce_ja_respondeu", return_value=True) as conferiu:
            linha = self._responder()
        self.assertEqual(conferiu.call_args.args[1], "<r1@lojaboa.com.br>")
        self.assertEqual((linha["situacao"], self.smtp.enviados, self.avisos), (robo.VOCE_RESPONDEU, [], []))

    def test_sem_conferir_os_enviados_a_resposta_espera_voce(self):
        with mock.patch.object(robo.inbox, "voce_ja_respondeu", side_effect=OSError("sem internet")):
            linha = self._responder()
        self.assertEqual(linha["situacao"], robo.ESPERANDO)
        self.assertIn("não deu para conferir", linha["motivo"])
        self.assertEqual(self.smtp.enviados, [])
        self.assertEqual(self.avisos[0][0], "💬 Loja Boa respondeu: a resposta está pronta")

    def test_a_pendente_sai_da_lista_quando_a_mensagem_seguinte_foi_respondida(self):
        """07/12/2026: dois e-mails do recrutador em 3 minutos. A conferência dos Enviados deu timeout no 1º, que esperou você; o 2º saiu
        sozinho com a conversa inteira. O 1º continuava aberto e, enviado, seria um segundo 'tenho interesse'."""
        with mock.patch.object(robo.inbox, "voce_ja_respondeu", side_effect=OSError("The read operation timed out")):
            primeira = robo.responder(robo.EMAIL, cand_db.obter(self.id), "Boa noite, está interessado?", "<r1@lojaboa.com.br>",
                                      de="rh@lojaboa.com.br", recebida_em=_horas_atras(0.3))
        self.assertEqual(primeira["situacao"], robo.ESPERANDO)
        segunda = robo.responder(robo.EMAIL, cand_db.obter(self.id), "E o desafio da área fiscal?", "<r2@lojaboa.com.br>",
                                 de="rh@lojaboa.com.br", recebida_em=_horas_atras(0.25))
        self.assertEqual(segunda["situacao"], robo.ENVIADA_SOZINHA)
        self.assertEqual(len(self.smtp.enviados), 1)  # Um e-mail só para o recrutador
        primeira = cand_db.robo_obter(primeira["id"])
        self.assertEqual(primeira["situacao"], robo.DESCARTADA)
        self.assertIn("já foi respondida", primeira["motivo"])
        self.assertIsNone(robo.sugestao_aberta(self.id))
        self.assertNotIn(self.id, cand_db.robo_abertas())  # Sem o '🤖 Resposta pronta' no Início

    def test_a_pendente_que_depende_de_voce_continua_com_voce(self):
        self.leituras = [_analise(precisa_de_voce="o número do seu RG"), _analise()]
        primeira = robo.responder(robo.EMAIL, cand_db.obter(self.id), "Pode mandar o número do seu RG?", "<r1@lojaboa.com.br>",
                                  de="rh@lojaboa.com.br", recebida_em=_horas_atras(0.3))
        self.assertEqual(primeira["situacao"], robo.ESPERANDO)
        segunda = robo.responder(robo.EMAIL, cand_db.obter(self.id), "Bom dia!", "<r2@lojaboa.com.br>", de="rh@lojaboa.com.br",
                                 recebida_em=_horas_atras(0.25))
        self.assertEqual(segunda["situacao"], robo.ENVIADA_SOZINHA)
        self.assertEqual(robo.sugestao_aberta(self.id)["id"], primeira["id"])  # O RG quem manda é você

    def test_a_pendente_mais_nova_que_a_respondida_continua(self):
        """Só sai a pendente de uma mensagem ANTERIOR à respondida (e da mesma conversa): a mais nova ainda não foi respondida."""
        respondida = cand_db.robo_salvar(None, candidatura_id=self.id, canal=robo.EMAIL, recebida_id="<r1@lojaboa.com.br>",
                                         recebida_em=_horas_atras(2), mensagem="Olá!", resposta="Olá! Obrigada.", situacao=robo.VOCE_RESPONDEU, sozinha=1)
        pelo_whatsapp = cand_db.robo_salvar(None, candidatura_id=self.id, canal=robo.WHATSAPP, recebida_id="wpp-1", recebida_em=_horas_atras(3),
                                            mensagem="Oi", resposta="Oi! Tenho interesse.", situacao=robo.ESPERANDO, sozinha=1)
        mais_nova = cand_db.robo_salvar(None, candidatura_id=self.id, canal=robo.EMAIL, recebida_id="<r2@lojaboa.com.br>",
                                        recebida_em=_horas_atras(1), mensagem="Tem interesse?", resposta="Sim, tenho.", situacao=robo.ESPERANDO, sozinha=1)
        self.assertEqual(robo.aposentar_superadas(), 0)
        self.assertEqual(cand_db.robo_obter(mais_nova)["situacao"], robo.ESPERANDO)
        self.assertEqual(cand_db.robo_obter(pelo_whatsapp)["situacao"], robo.ESPERANDO)  # Outro canal, outra conversa
        self.assertEqual(cand_db.robo_obter(respondida)["situacao"], robo.VOCE_RESPONDEU)

    def test_pedido_para_a_ia_so_tem_os_seus_dados(self):
        cand_db.registrar_envio(self.id, "E-mail", "rh@lojaboa.com.br", mensagem="Segue o meu currículo para a vaga de Operadora de Caixa.")
        config_mgr._current_config.update(minha_regiao="Taguatinga", minha_pretensao="", robo_sobre_mim="Tenho CNH B.")
        self._responder("Você mora perto de Taguatinga?")
        pedido = self.pedidos[0]
        for trecho in ("- Onde mora: Taguatinga", "- Pretensão salarial: não informada", "- Mais sobre: Tenho CNH B.", CURRICULO,
                       "Vaga: Operadora de Caixa", "Você mora perto de Taguatinga?", "Segue o meu currículo para a vaga"):
            self.assertIn(trecho, pedido)
        self.assertNotIn("- Telefone:", pedido)  # Campo vazio fica de fora: o robô não fala dele

    def test_da_caixa_de_entrada_ate_a_resposta(self):
        """De ponta a ponta: a resposta chega no IMAP, entra no funil e o robô responde na mesma conversa."""
        servidor = ImapFalso({"20": _email("rh@lojaboa.com.br", "Re: Candidatura - Operadora de Caixa", "Olá, Maria! Recebemos o seu currículo.\n\n> texto antigo",
                                           datetime.now() - timedelta(hours=1), "<r20@lojaboa.com.br>", in_reply_to="<cv1@gmail.com>")})
        novidades = inbox.verificar_respostas(fabrica=servidor)
        robo.responder_novidades(novidades)
        enviado, = self.smtp.enviados
        self.assertEqual(enviado["headers"]["In-Reply-To"], "<r20@lojaboa.com.br>")
        self.assertEqual(enviado["headers"]["References"], "<cv1@gmail.com> <r20@lojaboa.com.br>")
        self.assertIn("Recebemos o seu currículo", self.pedidos[0])
        self.assertNotIn("texto antigo", self.pedidos[0])

    def test_enviar_pelo_app_sem_resposta_do_robo_responde_na_conversa(self):
        cand_db.registrar_resposta(self.id, "<r9@lojaboa.com.br>", cand_db.agora(), "rh@lojaboa.com.br", "Re: Candidatura", cand_db.RESPONDEU, "Pediu disponibilidade")
        ok, _ = robo.enviar_pelo_app(self.id, "Olá! Tenho disponibilidade de segunda a sexta.")
        self.assertTrue(ok)
        enviado, = self.smtp.enviados
        self.assertEqual(enviado["headers"], {"In-Reply-To": "<r9@lojaboa.com.br>", "References": "<cv1@gmail.com> <r9@lojaboa.com.br>"})
        self.assertEqual(cand_db.robo_da_candidatura(self.id)[-1]["situacao"], robo.ENVIADA_POR_VOCE)
        self.assertEqual(self.avisos, [])  # O que você mesmo mandou não vira aviso no celular

    def test_resposta_enviada_tira_a_linha_do_que_fazer_hoje(self):
        cand_db.registrar_resposta(self.id, "<r1@lojaboa.com.br>", cand_db.agora(), "rh@lojaboa.com.br", "Re: Candidatura", cand_db.RESPONDEU, "Recebeu")
        config_mgr._current_config["robo_responder_sozinho"] = False
        self._responder()
        acao = next(a for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.RESPONDER)
        self.assertTrue(acao["detalhe"].startswith("🤖 Resposta pronta · "))
        robo.enviar(robo.sugestao_aberta(self.id)["id"])
        self.assertFalse(any(a["tipo"] == proximas_acoes.RESPONDER for a in proximas_acoes.listar()))


class TestPeloWhatsApp(BaseDoRobo):
    def setUp(self):
        super().setUp()
        self.id = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(4), followup_desativado=True)
        cand_db.registrar_envio(self.id, "WhatsApp", "whatsapp:61900004837", mensagem=LEGENDA)

    def test_a_resposta_entra_na_fila_do_whatsapp_como_resposta(self):
        self.leituras = [_analise(resposta="Olá! Obrigada pelo retorno.\nTenho interesse na vaga.")]
        linha = robo.responder_whatsapp(cand_db.obter(self.id), "Oi, Maria! Recebemos o seu currículo.", "whatsapp:3EB0R1")
        self.assertEqual(linha["situacao"], robo.NA_FILA)
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual((envio.numero, envio.texto, envio.anexo), ("61900004837", "Olá! Obrigada pelo retorno. Tenho interesse na vaga.", None))
        self.assertTrue(envio.resposta)
        self.assertFalse(envio.manual)  # Sozinha: respeita o horário de envio e a pausa da conta
        envio.ao_concluir(True, "enviado")
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.ENVIADA_SOZINHA)
        self.assertEqual(self.avisos[-1][0], "🤖 Respondi Loja Boa")
        self.assertIn("WhatsApp", self.pedidos[0])

    def test_fora_do_horario_a_resposta_espera_e_volta_para_a_fila(self):
        linha = robo.responder_whatsapp(cand_db.obter(self.id), "Oi, Maria!", "whatsapp:3EB0R2")
        envio, = self.ambiente.envios_whatsapp()
        abre_o_horario = datetime.now() + timedelta(hours=8)  # Dentro das 12 horas em que a resposta ainda sai sozinha
        envio.ao_adiar("fora do horário de envio (das 7h às 21h)", abre_o_horario)
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.AGENDADA)
        robo.retomar_agendadas(datetime.now())
        self.assertEqual(self.ambiente.envios_whatsapp(), [])  # Ainda não deu a hora
        robo.retomar_agendadas(abre_o_horario + timedelta(minutes=1))
        de_novo, = self.ambiente.envios_whatsapp()
        self.assertTrue(de_novo.resposta)
        self.assertFalse(de_novo.manual)

    def test_resposta_agendada_que_ficou_velha_espera_voce(self):
        """Mensagem que chegou de noite: a resposta ficou para as 7h. Se até lá ela passou de 12 horas, não sai sozinha."""
        linha = robo.responder_whatsapp(cand_db.obter(self.id), "Oi, Maria! Ainda tem interesse?", "whatsapp:3EB0NOITE", datetime.now() - timedelta(hours=2))
        envio, = self.ambiente.envios_whatsapp()
        envio.ao_adiar("fora do horário de envio (das 7h às 21h)", datetime.now() + timedelta(hours=1))
        robo.retomar_agendadas(datetime.now() + timedelta(hours=11, minutes=1))
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        agora = cand_db.robo_obter(linha["id"])
        self.assertEqual(agora["situacao"], robo.ESPERANDO)
        self.assertIn("mais de 12 horas", agora["motivo"])
        self.assertEqual(self.avisos[-1][0], "💬 Loja Boa respondeu: a resposta está pronta")

    def test_se_voce_ja_respondeu_no_celular_a_resposta_nao_vai(self):
        linha = robo.responder_whatsapp(cand_db.obter(self.id), "Pode vir amanhã às 8h30?", "whatsapp:3EB0R4")
        envio, = self.ambiente.envios_whatsapp()
        envio.ao_concluir(False, wpp.JA_RESPONDIDA)
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.VOCE_RESPONDEU)
        self.assertFalse(any(titulo.startswith("⚠️") for titulo, _ in self.avisos))
        envio.ao_concluir(False, wpp.SEM_CONFERIR)
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.ESPERANDO)

    def test_texto_que_o_app_mandou_nunca_recebe_resposta(self):
        """Em 03/11/2026, a legenda do currículo foi lida como resposta do recrutador: o robô teria respondido a si mesmo."""
        self.assertIsNone(robo.responder_whatsapp(cand_db.obter(self.id), "‪" + LEGENDA, "whatsapp:3EB0EU"))
        self.assertEqual(self.pedidos, [])

    def test_a_conversa_que_manda_as_vagas_nunca_recebe_resposta(self):
        config_mgr._current_config["nome_grupo_vagas"] = "Rainha"
        cand_db.atualizar(self.id, contato_whatsapp="Rainha")
        self.assertIsNone(robo.responder_whatsapp(cand_db.obter(self.id), "Filho, olha essa vaga", "whatsapp:3EB0MAE"))
        self.assertEqual(self.pedidos, [])

    def test_resposta_pelo_whatsapp_chega_ao_robo(self):
        chamado = threading.Event()
        with mock.patch.object(robo, "responder_whatsapp", side_effect=lambda *_: chamado.set()) as responder:
            wpp._ao_receber_resposta(cand_db.obter(self.id), "Oi, Maria! Pode vir amanhã?", datetime.now(), "whatsapp:3EB0R3")
            self.assertTrue(chamado.wait(5))  # O robô roda fora da thread do WhatsApp
        self.assertEqual(responder.call_args.args[1:3], ("Oi, Maria! Pode vir amanhã?", "whatsapp:3EB0R3"))

    def test_resposta_respeita_pausa_e_horario_mas_nao_o_limite_de_curriculos(self):
        config_mgr._current_config.update(limite_envios_whatsapp_dia=1, whatsapp_hora_inicio=7, whatsapp_hora_fim=21)
        meio_dia = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
        with mock.patch.object(cand_db, "whatsapp_enviados_desde", return_value=[meio_dia.strftime("%Y-%m-%d %H:%M:%S")]):
            self.assertIn("por dia", seguranca.quando_pode_enviar(meio_dia)[0])
            self.assertIsNone(seguranca.quando_pode_responder(meio_dia))
        self.assertIn("fora do horário", seguranca.quando_pode_responder(meio_dia.replace(hour=23))[0])
        seguranca.pausar("aviso de teste", momento=meio_dia)
        self.assertIn("pausados", seguranca.quando_pode_responder(meio_dia + timedelta(minutes=5))[0])

    def test_o_monitor_adia_a_resposta_fora_do_horario(self):
        fila = queue.Queue()
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=fila)
        adiadas = []
        fila.put(wpp.EnvioWhatsApp("61900004837", "Olá!", None, "Resposta", ao_adiar=lambda motivo, quando: adiadas.append(motivo), resposta=True))
        with mock.patch.object(seguranca, "quando_pode_responder", return_value=("fora do horário de envio", datetime.now())) as responder, \
                mock.patch.object(seguranca, "quando_pode_enviar") as enviar:
            monitor.enviar_pendentes()
        self.assertEqual(adiadas, ["fora do horário de envio"])
        responder.assert_called_once()
        enviar.assert_not_called()


class TestAntesDeResponderSozinho(unittest.TestCase):
    """Logo antes de a resposta do robô sair pelo WhatsApp, o monitor lê a conversa aberta: se a última mensagem já é sua, nada vai."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=queue.Queue())
        self.monitor.driver = mock.Mock()
        self.monitor._esperar = lambda *_: None
        self.id = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", data=_horas_atras(4))
        cand_db.registrar_envio(self.id, "WhatsApp", "whatsapp:61900004837", mensagem=LEGENDA)

    def tearDown(self):
        self.ambiente.encerrar()

    def _motivo(self, *mensagens):
        self.monitor.driver.execute_script.return_value = list(mensagens)
        return self.monitor._motivo_para_nao_responder("61900004837")

    def test_ultima_do_recrutador_pode_responder(self):
        self.assertEqual(self._motivo({"id": "1", "meta": "[19:24, 03/11/2026] +55 61 90000-4837: ", "texto": "Podemos agendar amanhã às 8h30?"}), "")

    def test_ultima_sua_nao_responde(self):
        self.assertEqual(self._motivo({"id": "2", "meta": "[19:25, 03/11/2026] Lipe: ", "texto": "‪Sim!‬"}), wpp.JA_RESPONDIDA)
        self.assertEqual(self._motivo({"id": "3", "texto": "Ok", "entrega": True}), wpp.JA_RESPONDIDA)
        self.assertEqual(self._motivo({"id": "4", "texto": LEGENDA}), wpp.JA_RESPONDIDA)  # O texto que o app mandou

    def test_ultima_sem_autor_certo_espera_voce(self):
        self.assertEqual(self._motivo({"id": "5", "texto": "Olá, tudo certo?"}), wpp.AUTOR_INCERTO)

    def test_conversa_que_nao_carrega_nao_responde(self):
        self.assertEqual(self._motivo(), wpp.SEM_CONFERIR)

    def test_resposta_ja_respondida_nao_conta_para_a_pausa(self):
        fila = queue.Queue()
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, threading.Event(), criar_driver=mock.Mock(), fila_envios=fila)
        resultados = []
        fila.put(wpp.EnvioWhatsApp("61900004837", "Olá!", None, "Resposta", ao_concluir=lambda ok, detalhe: resultados.append(detalhe), resposta=True))

        def ja_respondida(numero, texto, anexo, conferir_resposta=False):
            self.assertTrue(conferir_resposta)
            monitor.ultima_falha = wpp.FALHA_JA_RESPONDIDA
            return False, wpp.JA_RESPONDIDA
        with mock.patch.object(monitor, "enviar_mensagem", side_effect=ja_respondida), mock.patch.object(seguranca, "registrar_resultado", return_value=None) as registrar:
            monitor.enviar_pendentes()
        self.assertEqual(resultados, [wpp.JA_RESPONDIDA])
        self.assertFalse(registrar.call_args.kwargs["conta"])


class TestPastaDeEnviados(unittest.TestCase):
    class Imap:
        def __init__(self, achados):
            self.achados, self.buscas, self.aberta = achados, [], None

        def __call__(self, servidor, timeout=None):
            return self

        def login(self, usuario, senha):
            return "OK", [b""]

        def list(self):
            return "OK", [rb'(\HasNoChildren) "/" "INBOX"', rb'(\All \HasNoChildren) "/" "[Gmail]/Todos os e-mails"',
                          rb'(\HasNoChildren \Sent) "/" "[Gmail]/E-mails enviados"']

        def select(self, pasta, readonly=False):
            self.aberta = (pasta, readonly)
            return "OK", [b"3"]

        def uid(self, comando, *args):
            self.buscas.append(args)
            return "OK", [self.achados]

        def logout(self):
            return "BYE", [b""]

    def test_acha_a_pasta_pela_marca_e_procura_a_resposta(self):
        ambiente = AmbienteDeTeste()
        try:
            dados = {"email_usuario": "eu@gmail.com", "email_senha": "senha-app"}
            imap = self.Imap(b"42")
            self.assertTrue(inbox.voce_ja_respondeu(dados, "<r1@lojaboa.com.br>", fabrica=imap))
            self.assertEqual(imap.aberta, ('"[Gmail]/E-mails enviados"', True))  # Só leitura
            self.assertEqual(imap.buscas[-1], (None, "HEADER", "In-Reply-To", '"<r1@lojaboa.com.br>"'))
            self.assertFalse(inbox.voce_ja_respondeu(dados, "<r2@lojaboa.com.br>", fabrica=self.Imap(b"")))
        finally:
            ambiente.encerrar()


class TestMensagemSuaPeloTexto(unittest.TestCase):
    def test_reconhece_a_legenda_e_a_previa_da_lista(self):
        enviados = [LEGENDA, "Obrigada!"]
        self.assertTrue(wpp.e_texto_enviado("‪" + LEGENDA, enviados))  # Com o caractere invisível do WhatsApp
        self.assertTrue(wpp.e_texto_enviado("Olá! Tenho interesse na vaga de Vende…", enviados))  # Prévia cortada na lista
        self.assertTrue(wpp.e_texto_enviado("obrigada", enviados))
        self.assertFalse(wpp.e_texto_enviado("Obrigada pelo retorno! Vamos marcar a entrevista para amanhã.", enviados))
        self.assertFalse(wpp.e_texto_enviado("Oi", enviados))
        self.assertFalse(wpp.e_texto_enviado("Recebemos seu currículo, Maria.", enviados))


class TestMigracaoDasRespostasFalsas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()

    def tearDown(self):
        self.ambiente.encerrar()

    def _whatsapp(self, numero, resumo, minutos_depois, horas_atras=5):
        envio = datetime.now() - timedelta(hours=horas_atras)
        cid = cand_db.registrar_candidatura(f"whatsapp:{numero}", vaga="Vaga", data=envio.strftime("%Y-%m-%d %H:%M:%S"))
        chegada = (envio + timedelta(minutes=minutos_depois)).strftime("%Y-%m-%d %H:%M:%S")
        cand_db.registrar_resposta(cid, f"whatsapp:{numero}", chegada, numero, "pelo WhatsApp", cand_db.RESPONDEU, resumo, detectada_em="no WhatsApp")
        return cid

    def test_a_sua_propria_mensagem_deixa_de_ser_resposta(self):
        falsa = self._whatsapp("61900000001", "O candidato enviou seu currículo e demonstrou interesse na vaga.", 1)
        tarde = self._whatsapp("61900000002", "O candidato deve trazer os documentos amanhã.", 180)
        verdadeira = self._whatsapp("61900000003", "O recrutador convidou o candidato para uma entrevista.", 2)
        with cand_db._conexao(escrita=True) as con:
            con.execute("PRAGMA user_version = 9")
        cand_db._migrar()
        c = cand_db.obter(falsa)
        self.assertEqual((c["status"], c["resposta_resumo"], c["resposta_em"]), (cand_db.ENVIADO, "", None))
        tipos = [e["tipo"] for e in cand_db.eventos(falsa)]
        self.assertIn("resposta_desfeita", tipos)
        self.assertNotIn("resposta", tipos)
        self.assertTrue(any("era a sua própria mensagem" in e["descricao"] for e in cand_db.eventos(falsa) if e["tipo"] == "status"))
        self.assertEqual(cand_db.obter(tarde)["status"], cand_db.RESPONDEU)  # Chegou horas depois: é resposta de verdade
        self.assertEqual(cand_db.obter(verdadeira)["status"], cand_db.RESPONDEU)


class TestRespostasDaEntrevista(BaseDoRobo):
    """07/11/2026: a Havaianas convidou para segunda às 16h e o robô escreveu 'vou verificar minha agenda'. Agora 'Confirmar presença', já
    com o dia, a hora e o currículo impresso, vem primeiro, e 'Pedir outro horário' também fica pronto."""
    CONVITE = "Olá! Seu currículo foi selecionado para uma entrevista na segunda às 16h. Pedimos que traga uma cópia do seu currículo."
    DA_IA = "Olá, Denila. Agradeço pelo retorno. Vou verificar minha agenda e retorno em seguida para confirmar minha presença."
    PERFIL = {"seu_nome_completo": "Maria Silva", "seu_primeiro_nome": "Maria"}

    def setUp(self):
        super().setUp()
        config_mgr._current_config["robo_responder_sozinho"] = False
        self.momento = (datetime.now() + timedelta(days=3)).replace(hour=16, minute=0, second=0, microsecond=0)
        self.leituras = [_analise(categoria="entrevista", resposta=self.DA_IA, precisa_de_voce="Confirmar a entrevista")]

    def _candidatura(self, destinatario):
        c = cand_db.registrar_candidatura(destinatario, vaga="Caixa", empresa="Loja Boa", data=_horas_atras(3), followup_desativado=True)
        cand_db.registrar_resposta(c, "convite-1", cand_db.agora(), destinatario, "Re: Vaga de Caixa", cand_db.ENTREVISTA, "Convite para entrevista na segunda às 16h")
        cand_db.agendar_entrevista(c, self.momento, status=cand_db.ENTREVISTA_A_CONFIRMAR)
        return cand_db.obter(c)

    def test_confirmar_presenca_vem_primeiro_com_dia_hora_e_curriculo(self):
        import modules.respostas_rapidas as respostas
        c = self._candidatura("rh@lojaboa.com.br")
        sugestoes = respostas.sugerir(c["resposta_resumo"], c, self.PERFIL, texto_da_ia=self.DA_IA, recebida=self.CONVITE)
        titulos = [t for t, _ in sugestoes]
        self.assertEqual(titulos[:2], [respostas.CONFIRMAR_PRESENCA, respostas.OUTRO_HORARIO])
        self.assertNotIn(respostas.CONFIRMAR_ENTREVISTA, titulos)  # O modelo genérico não repete a confirmação
        confirmar, outro = sugestoes[0][1], sugestoes[1][1]
        self.assertTrue(confirmar.startswith("Olá, Denila!"))
        self.assertIn(f"Confirmo minha presença na entrevista para a vaga de Caixa {respostas.quando(self.momento)}.", confirmar)
        self.assertIn("Levarei a cópia do currículo impressa.", confirmar)
        self.assertTrue(confirmar.endswith("Atenciosamente,\nMaria Silva"))
        self.assertTrue(respostas.confirmou_presenca(confirmar))
        self.assertIn("não consigo nesse horário", outro)
        self.assertIn("Seria possível outro dia ou horário?", outro)  # Sem a agenda da semana nas configurações
        self.assertFalse(respostas.confirmou_presenca(outro))

    def test_pelo_whatsapp_e_um_paragrafo_so(self):
        import modules.respostas_rapidas as respostas
        c = self._candidatura("whatsapp:61900004837")
        confirmar = dict(respostas.sugerir(c["resposta_resumo"], c, self.PERFIL, recebida=self.CONVITE))[respostas.CONFIRMAR_PRESENCA]
        self.assertNotIn("\n", confirmar)
        self.assertNotIn("Atenciosamente", confirmar)
        self.assertTrue(confirmar.startswith("Olá, tudo bem? Confirmo minha presença"))  # Sem o nome de quem escreveu
        self.assertIn("Levo a cópia do currículo impressa.", confirmar)

    def test_sem_entrevista_marcada_nao_ha_confirmacao_pronta(self):
        import modules.respostas_rapidas as respostas
        c = cand_db.obter(cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", followup_desativado=True))
        titulos = [t for t, _ in respostas.sugerir("Podemos marcar uma entrevista?", c, self.PERFIL)]
        self.assertNotIn(respostas.CONFIRMAR_PRESENCA, titulos)
        self.assertIn(respostas.CONFIRMAR_ENTREVISTA, titulos)

    def test_entrevista_que_ja_passou_pede_para_remarcar(self):
        """12/12/2026: o convite do hotel era para 11/12 às 14h, o app só o leu de madrugada e a tela sugeria 'Confirmo a minha presença na
        entrevista'. Com o horário passado, o pedido para remarcar vem primeiro, e nenhuma sugestão confirma a presença."""
        import modules.agenda as agenda
        import modules.respostas_rapidas as respostas
        self.momento = (datetime.now() - timedelta(days=1)).replace(hour=14, minute=0, second=0, microsecond=0)
        c = self._candidatura("whatsapp:61900004837")
        sugestoes = respostas.sugerir(c["resposta_resumo"], c, self.PERFIL, texto_da_ia=self.DA_IA, recebida=self.CONVITE)
        titulos = [t for t, _ in sugestoes]
        self.assertEqual(titulos[0], respostas.REMARCAR)
        self.assertNotIn(respostas.CONFIRMAR_ENTREVISTA, titulos)
        self.assertNotIn(respostas.CONFIRMAR_PRESENCA, titulos)
        self.assertFalse(any(respostas.confirmou_presenca(texto) for _, texto in sugestoes))
        self.assertEqual(sugestoes[0][1], f"Olá, Denila! Peço desculpas por não ter confirmado a tempo a entrevista para a vaga de Caixa "
                                          f"{respostas.quando(self.momento)}. Ainda seria possível remarcar para outro dia ou horário? "
                                          "Sigo com muito interesse na vaga.")
        livre = (datetime.now() + timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
        with mock.patch.object(agenda, "horarios_livres", return_value=[livre]):  # Com a agenda da semana nas configurações
            remarcar = dict(respostas.sugerir(c["resposta_resumo"], c, self.PERFIL))[respostas.REMARCAR]
        self.assertIn(f"Ainda seria possível remarcar? Posso {agenda.descrever_horario(livre)}. Sigo", remarcar)

    def test_entrevista_antiga_ou_seguida_de_outra_nao_pede_para_remarcar(self):
        import modules.respostas_rapidas as respostas
        self.momento = datetime.now() - timedelta(days=respostas.DIAS_PARA_REMARCAR + 1)
        c = self._candidatura("rh@lojaboa.com.br")
        self.assertIsNone(respostas.entrevista_que_passou(c))  # Passou há mais de uma semana
        ontem = (datetime.now() - timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        cand_db.agendar_entrevista(c["id"], ontem - timedelta(days=2), status=cand_db.ENTREVISTA_A_CONFIRMAR)
        cand_db.agendar_entrevista(c["id"], ontem, status=cand_db.ENTREVISTA_AGENDADA)  # Depois do convite, outra foi marcada e aconteceu
        self.assertIsNone(respostas.entrevista_que_passou(c))
        self.assertIn(respostas.CONFIRMAR_ENTREVISTA, [t for t, _ in respostas.sugerir("Podemos marcar outra entrevista?", c, self.PERFIL)])

    def test_tela_poe_o_pedido_para_remarcar_primeiro(self):
        import modules.respostas_rapidas as respostas
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        self.momento = (datetime.now() - timedelta(days=1)).replace(hour=14, minute=0, second=0, microsecond=0)
        c = self._candidatura("whatsapp:61900004837")
        robo.responder_whatsapp(c, self.CONVITE, "whatsapp:3EB0CONVITE")
        janela = cand_gui.abrir_respostas(c["id"], modal=False)
        self.assertEqual(list(janela["opcoes"])[:2], [respostas.REMARCAR, robo.ROTULO_DA_IA])
        self.assertEqual(janela["escolha"].get(), respostas.REMARCAR)
        self.assertIsNone(janela["entrevista"])  # Nenhuma entrevista por vir para marcar como confirmada

    def test_tela_mostra_as_opcoes_e_a_confirmacao_marca_a_entrevista(self):
        import modules.respostas_rapidas as respostas
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        c = self._candidatura("whatsapp:61900004837")
        robo.responder_whatsapp(c, self.CONVITE, "whatsapp:3EB0CONVITE")
        janela = cand_gui.abrir_respostas(c["id"], modal=False)
        self.assertEqual(list(janela["opcoes"])[:3], [respostas.CONFIRMAR_PRESENCA, robo.ROTULO_DA_IA, respostas.OUTRO_HORARIO])
        self.assertEqual(janela["escolha"].get(), respostas.CONFIRMAR_PRESENCA)
        self.assertTrue(janela["caixa"].get("1.0", "end").strip().startswith("Olá, Denila! Confirmo minha presença"))
        self.assertEqual(janela["entrevista"]["status"], cand_db.ENTREVISTA_A_CONFIRMAR)
        with mock.patch.object(cand_gui.messagebox, "askyesno", return_value=True), \
                mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda funcao, *a: funcao(*a)), mock.patch.object(cand_gui.tema, "mostrar_toast"):
            janela["enviar_pelo_app"]()
        envio, = self.ambiente.envios_whatsapp()
        self.assertIn("Confirmo minha presença", envio.texto)
        self.assertEqual(cand_db.entrevistas_da_candidatura(c["id"])[0]["status"], cand_db.ENTREVISTA_AGENDADA)  # Você confirmou: marcada


    def test_nao_vou_participar_fica_pronto_com_o_dia_e_a_hora(self):
        """13/12/2026: um emprego novo e duas entrevistas a confirmar; a janela só oferecia confirmar ou pedir outro horário."""
        import modules.respostas_rapidas as respostas
        c = self._candidatura("rh@lojaboa.com.br")
        sugestoes = respostas.sugerir(c["resposta_resumo"], c, self.PERFIL, texto_da_ia=self.DA_IA, recebida=self.CONVITE)
        titulos = [t for t, _ in sugestoes]
        self.assertEqual(titulos[:3], [respostas.CONFIRMAR_PRESENCA, respostas.OUTRO_HORARIO, respostas.RECUSAR])
        self.assertIn(respostas.PADRAO, titulos)  # A resposta sobre o resto da mensagem continua
        recusar = dict(sugestoes)[respostas.RECUSAR]
        self.assertTrue(recusar.startswith("Olá, Denila!"))
        self.assertIn(f"Agradeço muito pelo convite para a entrevista para a vaga de Caixa {respostas.quando(self.momento)}.", recusar)
        self.assertIn("não vou poder seguir no processo seletivo", recusar)
        self.assertTrue(recusar.endswith("Atenciosamente,\nMaria Silva"))
        self.assertTrue(respostas.recusou(recusar))
        self.assertFalse(respostas.confirmou_presenca(recusar))
        self.assertEqual([t for t, texto in sugestoes if respostas.recusou(texto)], [respostas.RECUSAR])
        self.assertFalse(respostas.recusou("Não vou poder comparecer nesse horário. Seria possível remarcar?"))  # Remarcar não é sair

    def test_nao_vou_participar_enviado_pelo_app_cancela_a_entrevista(self):
        import modules.respostas_rapidas as respostas
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        c = self._candidatura("whatsapp:61900004837")
        janela = cand_gui.abrir_respostas(c["id"], modal=False)
        janela["escolha"].set(respostas.RECUSAR)
        janela["mostrar"]()
        with mock.patch.object(cand_gui.messagebox, "askyesno", return_value=True), \
                mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda funcao, *a: funcao(*a)), mock.patch.object(cand_gui.tema, "mostrar_toast"):
            janela["enviar_pelo_app"]()
        envio, = self.ambiente.envios_whatsapp()
        self.assertIn("não vou poder seguir no processo seletivo", envio.texto)
        self.assertEqual(cand_db.entrevistas_da_candidatura(c["id"])[0]["status"], cand_db.ENTREVISTA_CANCELADA)  # Os lembretes param
        self.assertFalse([a for a in proximas_acoes.listar() if a["candidatura_id"] == c["id"] and a["tipo"] == proximas_acoes.CONFIRMAR])

    def test_entrevista_a_confirmar_leva_a_resposta(self):
        """O que fazer hoje > Confirmar entrevista abre a tela da entrevista: dali, um botão leva à resposta pronta para o recrutador."""
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        c = self._candidatura("rh@lojaboa.com.br")
        with mock.patch.object(cand_gui, "abrir_respostas") as abrir:
            janela = cand_gui.abrir_entrevista(c["id"], modal=False)
            janela["responder"]()
        abrir.assert_called_once_with(c["id"])
        sem_canal = cand_db.registrar_candidatura("link:https://empresa.gupy.io/vaga", vaga="Caixa", followup_desativado=True)
        cand_db.agendar_entrevista(sem_canal, self.momento, status=cand_db.ENTREVISTA_A_CONFIRMAR)
        self.assertIsNone(cand_gui.abrir_entrevista(sem_canal, modal=False)["responder"])  # Sem e-mail nem WhatsApp: não há para quem responder


class TestTelasDoRobo(BaseDoRobo):
    def setUp(self):
        super().setUp()
        config_mgr._current_config["robo_responder_sozinho"] = False
        self.root = tkinter.Tk()
        self.root.withdraw()
        cand_gui._refs["root"] = self.root
        self.id = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(4), followup_desativado=True)
        cand_db.registrar_resposta(self.id, "whatsapp:3EB0R1", cand_db.agora(), "(61) 90000-4837", "pelo WhatsApp", cand_db.RESPONDEU, "Pediu a disponibilidade")
        self.linha = robo.responder_whatsapp(cand_db.obter(self.id), "Qual a sua disponibilidade?", "whatsapp:3EB0R1")

    def tearDown(self):
        cand_gui._refs.pop("root", None)
        self.root.destroy()
        super().tearDown()

    def test_responder_mostra_a_resposta_do_robo_primeiro_e_envia_pelo_app(self):
        janela = cand_gui.abrir_respostas(self.id, modal=False)
        self.assertEqual(janela["escolha"].get(), robo.ROTULO_DA_IA)
        self.assertEqual(janela["caixa"].get("1.0", "end").strip(), self.linha["resposta"])
        janela["caixa"].insert("end", " Fico no aguardo.")
        with mock.patch.object(cand_gui.messagebox, "askyesno", return_value=True), \
                mock.patch.object(cand_gui, "executar_em_thread", side_effect=lambda funcao, *a: funcao(*a)), \
                mock.patch.object(cand_gui.tema, "mostrar_toast") as toast:
            janela["enviar_pelo_app"]()
        envio, = self.ambiente.envios_whatsapp()
        self.assertTrue(envio.texto.endswith("Fico no aguardo."))
        self.assertTrue(envio.manual)  # Pelo seu clique: sai na hora, como o 'Enviar agora'
        self.assertEqual(toast.call_args.args[1], "📤 Resposta na fila do WhatsApp")
        envio.ao_concluir(True, "enviado")
        self.assertEqual(cand_db.robo_obter(self.linha["id"])["situacao"], robo.ENVIADA_POR_VOCE)

    def test_descartar_a_resposta_do_robo(self):
        janela = cand_gui.abrir_respostas(self.id, modal=False)
        with mock.patch.object(cand_gui.tema, "mostrar_toast"):
            janela["descartar_sugestao"]()
        self.assertEqual(cand_db.robo_obter(self.linha["id"])["situacao"], robo.DESCARTADA)
        self.assertNotIn(robo.ROTULO_DA_IA, cand_gui.abrir_respostas(self.id, modal=False)["escolha"].get())

    def test_historico_mostra_o_que_o_robo_fez_e_abre_o_responder(self):
        abrir = mock.Mock()
        janela = robo_gui.abrir_historico(self.root, abrir)
        iid, = janela["tabela"].get_children()
        self.assertEqual(janela["tabela"].item(iid)["values"][-1], robo.ESPERANDO)
        janela["tabela"].selection_set(iid)
        janela["dialogo"].update()
        self.assertIn("Qual a sua disponibilidade?", janela["detalhe"].get("1.0", "end"))
        janela["responder"]()
        abrir.assert_called_once_with(self.id)
        self.assertIn("espera o seu clique", robo_gui.estado_da_chave())

    def test_robo_nas_ferramentas_do_inicio(self):
        janela = central_gui.abrir_ferramentas(self.root, {})
        self.assertIn("🤖 Robô de respostas", janela["opcoes"])
        janela["dialogo"].destroy()

    def test_chaves_nas_configuracoes(self):
        secoes = dict(config_mgr.SECOES_CONFIG)
        chaves = [chave for chave, *_ in secoes["Robô de respostas (IA)"]]
        self.assertEqual(chaves[:2], ["robo_preparar_respostas", "robo_responder_sozinho"])
        self.assertFalse(config_mgr.DEFAULT_CONFIG["robo_responder_sozinho"])  # Nada sai sozinho sem você ligar
        self.assertIn("Robô de respostas (IA)", config_mgr.ABAS_CONFIG["E-mail e follow-up"])


if __name__ == "__main__":
    unittest.main()
