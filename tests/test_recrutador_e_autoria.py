"""Rodada 3 das sugestões (4.7.0): quem escreveu cada mensagem (votação de sinais, com "incerto"), recrutador que escreve de outro número
(contatos da candidatura e sugestão de vínculo só pela prévia), áudio e ligação perdida como contato urgente, fotografia limpa da página e
canário. A IA é falsa e o WhatsApp é a página falsa, no Chrome sem janela."""
import json
import os
import queue
import re
import shutil
import tempfile
import threading
import time
import tkinter
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from apoio import AmbienteDeTeste
from test_inbox import ImapFalso, _email
from test_robo_respostas import BaseDoRobo
from test_whatsapp_monitor import CHROME_INSTALADO, PAGINA_FALSA

import modules.autoria_mensagem as autoria
import modules.candidaturas as cand_db
import modules.candidaturas_gui as cand_gui
import modules.fotografia_pagina as fotografia
import modules.inbox_monitor as inbox
import modules.linkedin_automacao as linkedin_automacao
import modules.post_navegador as robo_post
import modules.proximas_acoes as proximas_acoes
import modules.robo_respostas as robo
import modules.vagas_whatsapp as vagas
import modules.vinculo_recrutador as vinculo
import modules.whatsapp_automation as wpp

PREVIA_DA_ANA = "Oi Maria, aqui é a Ana do RH da Loja Boa, recebi seu currículo para Vendedora. Podemos conversar?"


def _horas_atras(horas):
    return (datetime.now() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")


class TestAutoria(unittest.TestCase):
    def test_texto_que_o_app_mandou_decide_sozinho(self):
        self.assertEqual(autoria.decidir({"texto_enviado": True, "nome_do_contato": True, "esquerda": True})[0], autoria.EU)

    def test_sinais_de_um_lado_so(self):
        self.assertEqual(autoria.decidir({"marca": True})[0], autoria.EU)
        self.assertEqual(autoria.decidir({"direita": True})[0], autoria.EU)
        self.assertEqual(autoria.decidir({"nome_do_contato": True})[0], autoria.OUTRO)
        self.assertEqual(autoria.decidir({"esquerda": True})[0], autoria.OUTRO)

    def test_sinais_que_discordam_ou_faltam_dao_incerto(self):
        self.assertEqual(autoria.decidir({"marca": True, "nome_do_contato": True})[0], autoria.INCERTO)
        self.assertEqual(autoria.decidir({"entrega": True, "esquerda": True})[0], autoria.INCERTO)
        self.assertEqual(autoria.decidir({}), (autoria.INCERTO, ["nenhum sinal de quem escreveu"]))

    def test_com_folga_de_dois_pontos_um_lado_ganha(self):
        autor, motivos = autoria.decidir({"meu_nome": True, "direita": True, "esquerda": True})
        self.assertEqual(autor, autoria.EU)
        self.assertIn("aparece com o seu nome", motivos)

    def test_autoteste_percebe_quando_a_pagina_mudou(self):
        self.assertTrue(autoria.sinais_contraditorios({"texto_enviado": True, "nome_do_contato": True}))
        self.assertEqual(autoria.sinais_contraditorios({"texto_enviado": True, "marca": True, "direita": True}), [])


class TestVinculo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.loja = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(30),
                                                  texto_vaga="Vaga de vendedora. Currículo para rh@lojaboa.com.br ou WhatsApp (61) 90000-1493.")
        self.mercado = cand_db.registrar_candidatura("vagas@mercadobom.com.br", vaga="Repositor", empresa="Mercado Bom", data=_horas_atras(20))
        self.sigilo = cand_db.registrar_candidatura("selecao@gmail.com", vaga="Auxiliar Administrativo", empresa="Confidencial", data=_horas_atras(10))

    def _abertas(self):
        return cand_db.abertas(datetime.now() - timedelta(days=vinculo.JANELA_DIAS))

    def test_celulares_do_texto(self):
        self.assertEqual(vinculo.celulares("Ligue (61) 90000-1493 ou 3333-4444, CEP 72800-000"), ["61900001493"])

    def test_whatsapp_do_anuncio_e_contato_guardado(self):
        cand_db.contato_salvar(self.mercado, "whatsapp", "61911112222", "assinatura do e-mail")
        contatos = vinculo.contatos_conhecidos(self._abertas(), cand_db.contatos_guardados())
        self.assertEqual(contatos["61900001493"]["id"], self.loja)  # Estava no anúncio
        self.assertEqual(contatos["61911112222"]["id"], self.mercado)

    def test_previa_de_recrutadora_aponta_a_vaga(self):
        achado = vinculo.pontuar(PREVIA_DA_ANA, self._abertas(), {"maria"})
        self.assertEqual(achado["candidatura"]["id"], self.loja)
        self.assertGreaterEqual(achado["pontos"], 8)
        self.assertIn("cita a empresa Loja Boa", achado["motivo"])

    def test_nome_escrito_errado_ainda_conta(self):
        achado = vinculo.pontuar("Boa noite Felipe. Podemos agendar uma entrevista amanhã?", self._abertas(), {"filipe"})
        self.assertIsNotNone(achado)
        self.assertIsNone(achado["candidatura"])  # Não cita a empresa: você escolhe a vaga
        self.assertIn("cita o seu nome", achado["motivo"])

    def test_conversa_pessoal_e_empresa_generica_nao_viram_sugestao(self):
        self.assertIsNone(vinculo.pontuar("Maria, vem almoçar domingo?", self._abertas(), {"maria"}))
        self.assertIsNone(vinculo.pontuar("Vi uma vaga confidencial de auxiliar", self._abertas(), set()))

    def test_duas_vagas_da_mesma_empresa_deixam_voce_escolher(self):
        cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", empresa="Loja Boa", data=_horas_atras(5))
        achado = vinculo.pontuar("Oi Maria, aqui é da Loja Boa, recebemos seu currículo", self._abertas(), {"maria"})
        self.assertIsNone(achado["candidatura"])

    def test_confirmar_guarda_o_contato_e_recusar_bloqueia(self):
        sugestao = vinculo.sugerir("WhatsApp", "+55 61 94444-2222", "61944442222", PREVIA_DA_ANA, self._abertas(), {"maria"})
        self.assertEqual(sugestao["candidatura_id"], self.loja)
        self.assertIsNone(vinculo.sugerir("WhatsApp", "+55 61 94444-2222", "61944442222", PREVIA_DA_ANA, self._abertas(), {"maria"}))  # Uma vez só
        self.assertTrue(vinculo.confirmar(sugestao["id"], self.loja))
        self.assertEqual([(c["tipo"], c["valor"], c["origem"]) for c in cand_db.contatos_da_candidatura(self.loja)], [("whatsapp", "61944442222", "você confirmou")])
        self.assertEqual(cand_db.possiveis_recrutadores_pendentes(), [])
        outra = vinculo.sugerir("WhatsApp", "+55 61 95555-0000", "61955550000", "Maria, sobre a vaga de repositor no Mercado Bom", self._abertas(), {"maria"})
        vinculo.recusar(outra["id"])
        self.assertIsNone(vinculo.sugerir("WhatsApp", "+55 61 95555-0000", "61955550000", "Maria, vaga nova", self._abertas(), {"maria"}))


class TestRegrasETelas(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.loja = cand_db.registrar_candidatura("rh@lojaboa.com.br", assunto="Vendedora", remetente="eu@gmail.com", message_id="<cv1@gmail.com>",
                                                  vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(30))

    def test_o_que_fazer_hoje_mostra_as_decisoes_e_o_contato_urgente_primeiro(self):
        sugestao = vinculo.sugerir("WhatsApp", "+55 61 94444-2222", "61944442222", PREVIA_DA_ANA, cand_db.abertas(), {"maria"})
        cand_db.mensagem_incerta_salvar(self.loja, "whatsapp:INC1", "61944442222", "Olá, tudo certo?", cand_db.agora(), "", "nenhum sinal")
        vagas.registrar_contato_urgente(dict(cand_db.obter(self.loja), numero_da_conversa="61944442222"), "ligacao", "", datetime.now(), "whatsapp:LIG1")
        acoes = proximas_acoes.listar()
        self.assertEqual(acoes[0]["tipo"], proximas_acoes.RETORNAR)
        tipos = {a["tipo"]: a for a in acoes}
        self.assertEqual((tipos[proximas_acoes.VINCULAR]["pagina"], tipos[proximas_acoes.VINCULAR]["registro_id"]), ("vinculo", sugestao["id"]))
        self.assertEqual(tipos[proximas_acoes.QUEM_ESCREVEU]["pagina"], "autoria")

    def test_telas_de_vinculo_e_de_autoria(self):
        root = tkinter.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        cand_gui._refs["root"] = root
        self.addCleanup(cand_gui._refs.pop, "root", None)
        sugestao = vinculo.sugerir("WhatsApp", "+55 61 94444-2222", "61944442222", PREVIA_DA_ANA, cand_db.abertas(), {"maria"})
        janela = cand_gui.abrir_vinculo(sugestao["id"], modal=False)
        self.assertEqual(janela["rotulos"][janela["escolha"].get()], self.loja)  # A vaga sugerida já vem escolhida
        with mock.patch.object(cand_gui.tema, "mostrar_toast"):
            janela["confirmar"]()
        self.assertEqual(cand_db.contatos_da_candidatura(self.loja)[0]["valor"], "61944442222")
        registro = cand_db.mensagem_incerta_salvar(self.loja, "whatsapp:INC2", "61944442222", "Bom dia!", cand_db.agora(), "Lipe", "nenhum sinal")
        cand_gui.abrir_autoria(registro, modal=False)["decidir"](False)  # Fui eu: o nome 'Lipe' passa a contar como seu
        self.assertIn("lipe", json.loads(cand_db.meta_obter(wpp.CHAVE_MEUS_NOMES)))
        self.assertEqual(cand_db.mensagens_incertas_pendentes(), [])

    def test_e_mail_de_quem_nao_recebeu_curriculo_vira_sugestao(self):
        ontem = datetime.now() - timedelta(hours=2)
        servidor = ImapFalso({
            "30": _email("ana.rh@gmail.com", "Vaga de Vendedora - Loja Boa", "Olá Maria, recebemos seu currículo para a vaga de vendedora da Loja Boa. "
                         "Pode conversar amanhã?", ontem, "<ana1@gmail.com>"),
            "31": _email("novidades@lojaboa.com.br", "Vagas da semana na Loja Boa", "Maria, veja as vagas de vendedora da Loja Boa.", ontem, "<lista1@lojaboa.com.br>",
                         extras="List-Unsubscribe: <mailto:sair@lojaboa.com.br>\r\n"),
        })
        self.assertEqual(inbox.verificar_respostas(fabrica=servidor), [])
        sugestao, = cand_db.possiveis_recrutadores_pendentes()  # A lista de e-mails (List-Unsubscribe) não vira sugestão
        self.assertEqual((sugestao["canal"], sugestao["contato"], sugestao["candidatura_id"]), ("E-mail", "ana.rh@gmail.com", self.loja))
        vinculo.confirmar(sugestao["id"], self.loja)
        novidade, = inbox.verificar_respostas(fabrica=servidor)  # Confirmado: o e-mail dela já conta como resposta
        self.assertEqual((novidade["candidatura"]["id"], novidade["remetente"]), (self.loja, "ana.rh@gmail.com"))

    def test_celular_na_assinatura_do_recrutador_vira_contato(self):
        servidor = ImapFalso({"40": _email("rh@lojaboa.com.br", "Re: Vendedora", "Olá! Me chame no WhatsApp (61) 90000-4576.\n\nAna - RH",
                                           datetime.now() - timedelta(hours=1), "<r40@lojaboa.com.br>", in_reply_to="<cv1@gmail.com>")})
        inbox.verificar_respostas(fabrica=servidor)
        self.assertEqual([(c["tipo"], c["valor"], c["origem"]) for c in cand_db.contatos_da_candidatura(self.loja)],
                         [("whatsapp", "61900004576", "assinatura do e-mail")])

    def test_robo_agradece_currculo_recebido(self):
        self.assertIn("só confirma que recebeu o currículo", robo.montar_pedido(robo.WHATSAPP, cand_db.obter(self.loja), "Currículo recebido!", "", "",
                                                                             {"seu_nome_completo": "Maria Silva"}, ""))


class TestRoboNoNumeroNovo(BaseDoRobo):
    def test_responde_no_numero_de_quem_escreveu(self):
        cid = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(30))
        robo.responder_whatsapp(dict(cand_db.obter(cid), numero_da_conversa="61944442222"), "Oi Maria, recebi seu currículo!", "whatsapp:3EB0N1")
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual(envio.numero, "61944442222")  # O currículo foi por e-mail; quem chamou no WhatsApp recebe a resposta lá
        self.assertIsNone(robo.responder_whatsapp(cand_db.obter(cid), "Oi!", "whatsapp:3EB0N2"))  # Sem o número da conversa, não há para onde responder

    def test_ultima_mensagem_sem_autor_certo_volta_a_esperar(self):
        cid = cand_db.registrar_candidatura("whatsapp:61900004837", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(4))
        linha = robo.responder_whatsapp(cand_db.obter(cid), "Oi, Maria!", "whatsapp:3EB0R9")
        envio, = self.ambiente.envios_whatsapp()
        envio.ao_concluir(False, wpp.AUTOR_INCERTO)
        self.assertEqual(cand_db.robo_obter(linha["id"])["situacao"], robo.ESPERANDO)


@unittest.skipUnless(CHROME_INSTALADO, "Google Chrome não instalado")
class TestNaPaginaFalsa(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.perfil = tempfile.mkdtemp(prefix="wpp_r3_")
        self.addCleanup(shutil.rmtree, self.perfil, ignore_errors=True)

    def _rodar_monitor(self, parametros, pronto, segundos=120):
        """Roda o monitor na página falsa até pronto() dar verdadeiro. Retorna (novidades, conversas abertas, linhas do log)."""
        novidades, log, parar, drivers = [], [], threading.Event(), []
        wpp._refs["ao_resposta"] = novidades.append

        def criar():
            driver = wpp.criar_driver(self.perfil, headless=True)
            drivers.append(driver)
            driver.quit = lambda: None
            return driver
        monitor = wpp.MonitorWhatsApp("Rainha", lambda m: None, parar, criar_driver=criar, intervalo=0.5, url=PAGINA_FALSA.as_uri() + "?" + parametros,
                                      fila_envios=queue.Queue(), ao_responder=wpp._ao_receber_resposta, intervalo_respostas=0,
                                      ao_contato_urgente=wpp._ao_receber_contato_urgente, ao_autor_incerto=wpp._ao_receber_autor_incerto,
                                      ao_sugerir_vinculo=wpp._ao_sugerir_vinculo)
        with mock.patch.object(wpp, "print_log", side_effect=log.append):
            thread = threading.Thread(target=monitor.executar, daemon=True)
            thread.start()
            limite = time.time() + segundos
            while time.time() < limite and not pronto(novidades):
                time.sleep(0.3)
            time.sleep(3)
            parar.set()
            thread.join(30)
        driver, = drivers
        try:
            abertas = driver.execute_script("return window.abertas")
        finally:
            type(driver).quit(driver)
        return novidades, abertas, log

    def test_numero_desconhecido_vira_sugestao_sem_abrir_a_conversa(self):
        loja = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Vendedora", empresa="Loja Boa", data=_horas_atras(30))
        _, abertas, _ = self._rodar_monitor("desconhecido=sim", lambda _: cand_db.possiveis_recrutadores_pendentes())
        sugestao, = cand_db.possiveis_recrutadores_pendentes()
        self.assertEqual((sugestao["contato"], sugestao["candidatura_id"]), ("+55 61 94444-2222", loja))
        self.assertNotIn("+55 61 94444-2222", abertas)  # Só a prévia da lista foi lida
        self.assertNotIn("+55 61 93333-1111", abertas)
        vinculo.confirmar(sugestao["id"], loja)
        novidades, abertas, _ = self._rodar_monitor("desconhecido=sim", lambda novidades: novidades)
        self.assertEqual([n["candidatura"]["id"] for n in novidades], [loja])
        self.assertEqual(cand_db.obter(loja)["status"], cand_db.RESPONDEU)
        self.assertNotIn("+55 61 93333-1111", abertas)  # A conversa pessoal nunca é aberta

    def test_audio_e_ligacao_perdida_viram_contato_urgente(self):
        cid = cand_db.registrar_candidatura("whatsapp:61955553333", vaga="Repositor", empresa="Mercado Bom", data=_horas_atras(5))
        desde = datetime.now() - timedelta(days=1)
        with mock.patch.object(vagas.notificacoes, "notificar") as aviso:
            novidades, _, _ = self._rodar_monitor("audio=sim", lambda _: len(cand_db.contatos_urgentes_desde(desde)) >= 2)
        ligacao, audio = sorted((e["descricao"] for e in cand_db.contatos_urgentes_desde(desde)), key=lambda d: not d.startswith("📞"))
        self.assertTrue(ligacao.startswith("📞 Mercado Bom te ligou"), ligacao)
        self.assertTrue(audio.startswith("🎤 Mercado Bom mandou um áudio") and "0:42" in audio, audio)
        self.assertTrue({"📞 Mercado Bom te ligou", "🎤 Mercado Bom mandou um áudio"} <= {c.args[0] for c in aviso.call_args_list})
        self.assertEqual(cand_db.obter(cid)["status"], cand_db.RESPONDEU)  # Ligou e mandou áudio: respondeu
        self.assertEqual(proximas_acoes.listar()[0]["tipo"], proximas_acoes.RETORNAR)

    def test_mensagem_sem_autor_certo_espera_voce(self):
        cid = cand_db.registrar_candidatura("whatsapp:61922228888", vaga="Caixa", data=_horas_atras(5))
        outra = cand_db.registrar_candidatura("whatsapp:61922227777", vaga="Atendente", data=_horas_atras(5))
        novidades, _, log = self._rodar_monitor("incerta=sim", lambda _: len(cand_db.mensagens_incertas_pendentes()) >= 2)
        pendentes = {m["candidatura_id"]: m for m in cand_db.mensagens_incertas_pendentes()}
        self.assertEqual(sorted(pendentes), sorted([cid, outra]), log)
        incerta = pendentes[cid]
        self.assertEqual(incerta["texto"], "Olá, tudo certo?")  # Sem data nenhuma: em vez de sumir, espera você
        self.assertEqual((pendentes[outra]["texto"], pendentes[outra]["remetente"]), ("Pode vir amanhã às 9h?", "Atendimento"))
        self.assertEqual((novidades, cand_db.obter(cid)["status"], cand_db.obter(outra)["status"]), ([], cand_db.ENVIADO, cand_db.ENVIADO))  # Não viraram resposta
        self.assertTrue(any("sem autor certo" in linha for linha in log))
        with mock.patch.object(wpp, "_responder_com_o_robo"):
            self.assertTrue(vagas.resolver_autoria(incerta["id"], True))
        self.assertEqual(cand_db.obter(cid)["status"], cand_db.RESPONDEU)

    def test_canario_ao_abrir(self):
        _, _, log = self._rodar_monitor("", lambda _: False, segundos=8)
        self.assertIn("WhatsApp (canário): 5 de 5 partes da página encontradas.", log)

    def test_fotografia_limpa_da_pagina(self):
        driver = wpp.criar_driver(self.perfil, headless=True)
        try:
            driver.get(PAGINA_FALSA.as_uri() + "?respostas=sim")
            time.sleep(2)
            driver.execute_script("abrirConversa('+55 61 90000-4837');")
            time.sleep(1)
            caminho = fotografia.fotografar(driver, "whatsapp", "teste")
        finally:
            driver.quit()
        self.assertTrue(caminho.startswith(fotografia.PASTA))
        with open(caminho, encoding="utf-8") as arquivo:
            html = arquivo.read()
        sem_tags = re.sub(r"<[^>]+>", " ", html.split("-->", 1)[1])
        self.assertIsNone(re.search(r"[1-9]", sem_tags))  # Nenhum número de verdade
        self.assertNotIn("Recebemos seu currículo", html)
        self.assertNotIn("Maria", html)
        self.assertIn('aria-label="Anexar"', html)  # Os rótulos da interface ficam: é o que mostra como a página está montada

    def test_robo_do_linkedin_fotografa_a_pagina_quando_nao_acha_a_caixa(self):
        pagina = (Path(__file__).parent / "fixtures" / "linkedin_post_falso.html").as_uri()

        def driver():
            return wpp.criar_driver(self.perfil, headless=True, aviso_de_automacao=True)
        robo_do_post = lambda: robo_post.RoboDoPost(criar_driver=driver, url_inicial=f"{pagina}?cenario=vazio")
        with mock.patch.object(robo_post, "TEMPO_MAX_PAGINA_SEG", 1), mock.patch.object(linkedin_automacao.notificacoes, "notificar"):
            self.assertEqual(robo_post.publicar("Texto do post", clicar=True, criar_robo=robo_do_post), (robo_post.NAO, robo_post.SEM_CAIXA))
        self.assertTrue(any(nome.startswith("linkedin_") for nome in os.listdir(fotografia.PASTA)))


if __name__ == "__main__":
    unittest.main()


class TestUsoRealDe0511(unittest.TestCase):
    """O que o WhatsApp de verdade mostrou em 05/11/2026."""
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_avisos_do_whatsapp_nao_sao_mensagem(self):
        for aviso in ("\u202aEsta empresa agora usa um serviço seguro da Meta para gerenciar esta conversa. Toque para saber mais.",
                      "As mensagens e as ligações são protegidas com a criptografia de ponta a ponta.", "Mensagem apagada",
                      "Aguardando esta mensagem. Isso pode levar alguns instantes.", "This business uses a secure service from Meta to manage this chat."):
            self.assertTrue(wpp.e_aviso_do_whatsapp(aviso), aviso)
        for mensagem in ("Olá Maria! A mensagem apagada era um teste, desculpe", "Recebemos seu currículo, aguarde nosso contato", "Pode vir amanhã?"):
            self.assertFalse(wpp.e_aviso_do_whatsapp(mensagem), mensagem)

    def test_pendente_que_era_aviso_sai_sozinho(self):
        cid = cand_db.registrar_candidatura("whatsapp:61900002222", vaga="Impressor", empresa="Gráfica Exemplo")
        aviso = cand_db.mensagem_incerta_salvar(cid, "whatsapp:AV1", "61900002222", "\u202aEsta empresa agora usa um serviço seguro da Meta para gerenciar",
                                                cand_db.agora(), "", "nenhum sinal de quem escreveu")
        de_verdade = cand_db.mensagem_incerta_salvar(cid, "whatsapp:AV2", "61900002222", "Olá, tudo certo?", cand_db.agora(), "", "nenhum sinal")
        self.assertEqual([a["registro_id"] for a in proximas_acoes.listar() if a["tipo"] == proximas_acoes.QUEM_ESCREVEU], [de_verdade])
        self.assertEqual(cand_db.mensagem_incerta_obter(aviso)["decisao"], "aviso do WhatsApp")

    def test_texto_do_recrutador_sem_sobra(self):
        self.assertEqual(wpp.limpar_texto_recebido("]\nOlá! \n\n\n\nCurrículo recebido com sucesso!\n\n\n\nSeu currículo seguirá para avaliação"),
                         "Olá! \n\nCurrículo recebido com sucesso!\n\nSeu currículo seguirá para avaliação")
        self.assertEqual(wpp.limpar_texto_recebido("\u202aPode vir amanhã às 9h?\u202c"), "Pode vir amanhã às 9h?")
        self.assertEqual(wpp.limpar_texto_recebido("(Vaga) Repositor"), "(Vaga) Repositor")  # Parêntese de verdade fica
