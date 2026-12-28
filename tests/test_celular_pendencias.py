"""Celular: Pendências. As respostas do robô que esperam você (editar, enviar com confirmação, descartar) e os follow-ups por e-mail e WhatsApp (mandar agora
com confirmação, dispensar). Nada sai sem o segundo toque, o contato aparece mascarado e as funções de envio são as do PC (aqui o e-mail vai para um SMTP falso e o
WhatsApp para a fila em memória: nenhum teste toca em conta de verdade). Nomes, empresas e números são inventados."""
import json
import os
import re
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.celular_ajustes as celular_ajustes
import modules.celular_pendencias as pendencias
import modules.celular_telas as celular
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.followup as followup
import modules.robo_respostas as robo
from modules.utils import FORMATO_DATA_LOG

ADAPTADORES_REAIS = celular.ADAPTADORES  # A lista de verdade, antes de os testes trocarem por uma só com esta função
PASTA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DDD, FINAL = "61", "4837"
NUMERO = f"{DDD}90000{FINAL}"  # Montados aqui: um número comprido escrito direto no arquivo confunde a faxina de privacidade
NUMERO_FORMATADO = f"({DDD}) 90000-{FINAL}"
EMAIL_RH = "ana.rh@lojaboa.test"
RESPOSTA = "Olá! Obrigada pelo retorno. Tenho interesse na vaga e fico à disposição."
PALAVRAS_DA_LUPA = ("pendencias", "respostas", "robo", "recrutadores", "follow-ups", "whatsapp", "e-mail", "aprove", "descarte", "dispense", "celular", "follow-ups whatsapp")


def _horas_atras(horas):
    return (datetime.now() - timedelta(hours=horas)).strftime(FORMATO_DATA_LOG)


def _dias_atras(dias):
    return _horas_atras(24 * dias)


def _botoes(tela):
    """Tudo que dá para tocar na tela: (rótulo, ação, dados)."""
    achados = []
    for b in tela["blocos"]:
        if b["t"] == "botao":
            achados.append((b["rotulo"], b["acao"], b["dados"]))
        elif b["t"] == "opcoes":
            achados += [(i["rotulo"], i["acao"], i["dados"]) for i in b["itens"]]
    return achados


def _texto(tela):
    return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)


def _detalhes(tela):
    return " | ".join(i["detalhe"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"])


def _avisos(tela):
    return [b for b in tela["blocos"] if b["t"] == "aviso"]


def _tudo(tela):
    """A tela inteira como a página recebe, para conferir que um contato não aparece em lugar nenhum."""
    return json.dumps(tela, ensure_ascii=False)


def _devagar(original):
    """A mesma função, 0,3 s mais lenta: dá tempo de o segundo toque chegar enquanto o primeiro ainda está passando pela conferência."""
    def com_atraso(*args, **kwargs):
        time.sleep(0.3)
        return original(*args, **kwargs)
    return com_atraso


def _em_dois_fios(toque):
    """Dois toques ao mesmo tempo (a página não trava o botão enquanto o PC responde). Devolve as duas respostas, ou o erro de quem falhou."""
    respostas = []

    def tocar():
        try:
            respostas.append(toque())
        except Exception as erro:
            respostas.append(erro)
    fios = [threading.Thread(target=tocar) for _ in range(2)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join()
    return respostas


class Base(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.smtp, self.n = SmtpFalso(), 0
        for p in (mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp), mock.patch.object(robo.inbox, "voce_ja_respondeu", return_value=False),  # Nada de IMAP
                  mock.patch.object(celular, "ADAPTADORES", ("celular_pendencias",)), mock.patch.dict(celular._cache, {"modulos": None})):  # Só esta função na lista do celular
            p.start()
            self.addCleanup(p.stop)

    def agir(self, acao="abrir", dados=None, campos=None):
        """O toque como a página manda: pelo motor de telas (que confere nome da ação, tamanho dos dados e a tela devolvida)."""
        return celular.agir("pendencias", acao, dados or {}, campos or {})

    def tocar(self, tela, parte, campos=None, id_=None):
        """Toca no botão da tela cujo rótulo tem `parte` (e, se for o caso, que é do item `id_`), mandando os campos como a página manda."""
        _, acao, dados = next(b for b in _botoes(tela) if parte in b[0] and (id_ is None or b[2].get("id") == id_))
        return self.agir(acao, dados, campos)

    def chegou_em(self, resposta_id):
        return datetime.strptime(cand_db.robo_obter(resposta_id)["recebida_em"], FORMATO_DATA_LOG).strftime("%d/%m %H:%M")

    def rascunho(self, candidatura_id, canal=robo.EMAIL, resposta=RESPOSTA, mensagem="Olá, Maria! Podemos conversar amanhã?", referencias="", **extra):
        self.n += 1
        campos = dict(candidatura_id=candidatura_id, canal=canal, recebida_id=f"<r{self.n}@lojaboa.test>", recebida_em=_horas_atras(2),
                      de=EMAIL_RH if canal == robo.EMAIL else NUMERO_FORMATADO, assunto="Re: Candidatura - Operadora de Caixa", referencias=referencias,
                      mensagem=mensagem, quem_escreveu=robo.RECRUTADOR, categoria=robo.PERGUNTA, resposta=resposta, anexar_curriculo=0, precisa_de_voce="", resumo="",
                      situacao=robo.ESPERANDO, motivo="a chave 'Enviar sozinho' está desligada", sozinha=0)
        return cand_db.robo_salvar(None, **{**campos, **extra})

    def email_com_rascunho(self, **extra):
        mid = f"<cv{self.n + 1}@gmail.com>"  # Cada e-mail enviado tem o seu Message-ID (o banco não aceita dois iguais)
        cid = cand_db.registrar_candidatura(EMAIL_RH, assunto="Candidatura - Operadora de Caixa", remetente="eu@gmail.com", message_id=mid, empresa="Loja Boa",
                                            vaga="Operadora de Caixa", data=_horas_atras(30))
        return cid, self.rascunho(cid, referencias=mid, **extra)

    def whatsapp_com_rascunho(self, **extra):
        cid = cand_db.registrar_candidatura(f"whatsapp:{NUMERO}", assunto="Vaga de atendente", empresa="Café Central", vaga="Atendente", data=_horas_atras(30))
        return cid, self.rascunho(cid, canal=robo.WHATSAPP, **extra)

    def pendente_por_email(self, i=1, dias=10):
        return cand_db.registrar_candidatura(f"rh{i}@empresa{i}.test", assunto="Candidatura - Vendedora", remetente="eu@gmail.com", empresa=f"Empresa {i}",
                                             vaga="Vendedora", data=_dias_atras(dias))

    def pendente_por_whatsapp(self, i=1, dias=6):
        config_mgr._current_config.update(followup_whatsapp_ativo=True)
        return cand_db.registrar_candidatura(f"whatsapp:{DDD}9{i:08d}", empresa=f"Loja {i}", vaga="Atendente", data=_dias_atras(dias))


class TestRespostasDoRobo(Base):
    def test_sem_nada_esperando(self):
        tela = self.agir()
        self.assertEqual(tela["titulo"], "📬 Pendências")
        self.assertIn("Nada esperando você 🎉", _texto(tela))
        self.assertIn("Nenhuma resposta do robô esperando você.", _texto(tela))
        self.assertEqual([b[0] for b in _botoes(tela)], ["⚙ Ajustes rápidos", "🔄 Atualizar"])

    def test_lista_com_contagem_empresa_quando_chegou_e_contato_mascarado(self):
        _, por_email = self.email_com_rascunho(mensagem=f"Pode me ligar? {NUMERO_FORMATADO} ou escreva para {EMAIL_RH}")
        _, por_whatsapp = self.whatsapp_com_rascunho()
        tela = self.agir()
        self.assertIn("2 coisa(s) esperando você: 2 resposta(s) do robô, 0 follow-up(s) por e-mail e 0 pelo WhatsApp.", _texto(tela))
        self.assertIn("🤖 Respostas do robô (2)", _texto(tela))
        itens = [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"]) for i in itens],
                         [("Café Central — Atendente", "ver_resposta", {"id": por_whatsapp}), ("Loja Boa — Operadora de Caixa", "ver_resposta", {"id": por_email})])  # Mais nova primeiro
        detalhes = _detalhes(tela)
        self.assertIn(f"E-mail · a***@lojaboa.test · {self.chegou_em(por_email)} — “Pode me ligar? [telefone] ou escreva para [e-mail]”", detalhes)
        self.assertIn(f"WhatsApp · WhatsApp final {FINAL} · {self.chegou_em(por_whatsapp)}", detalhes)
        for contato in (EMAIL_RH, NUMERO, NUMERO_FORMATADO, "90000"):  # Contato inteiro não aparece em lugar nenhum da tela
            self.assertNotIn(contato, _tudo(tela))

    def test_a_lista_mostra_no_maximo_12_e_diz_quantas_faltam(self):
        for _ in range(15):
            self.email_com_rascunho()
        tela = self.agir()
        self.assertEqual(sum(1 for b in tela["blocos"] if b["t"] == "opcoes" for _ in b["itens"]), pendencias.MAX_POR_LISTA)
        self.assertIn("E mais 3: resolva estas e toque em 🔄 Atualizar.", _texto(tela))
        self.assertIn("15 coisa(s) esperando você: 15 resposta(s) do robô", _texto(tela))

    def test_abrir_mostra_a_mensagem_a_resposta_editavel_e_os_botoes(self):
        _, rid = self.email_com_rascunho(precisa_de_voce="o seu horário livre", mensagem=f"Pode ligar para {NUMERO_FORMATADO}?")
        tela = self.agir("ver_resposta", {"id": rid})
        texto = _texto(tela)
        for esperado in ("Loja Boa — Operadora de Caixa", f"E-mail · para a***@lojaboa.test · chegou {self.chegou_em(rid)}", "O que o recrutador escreveu",
                         "Pode ligar para [telefone]?", "(telefone e e-mail escondidos", "Falta você: o seu horário livre",
                         "Por que esperou você: a chave 'Enviar sozinho' está desligada"):
            self.assertIn(esperado, texto)
        self.assertNotIn(NUMERO_FORMATADO, _tudo(tela))
        campo, = [b for b in tela["blocos"] if b["t"] == "campo"]
        self.assertEqual((campo["nome"], campo["valor"], campo["linhas"]), ("texto", RESPOSTA, 8))
        self.assertEqual([b[:2] for b in _botoes(tela)], [("← Pendências", "abrir"), ("✔ Enviar", "enviar_resposta"), ("✘ Descartar", "descartar_resposta")])
        self.assertEqual([b["ok"] for b in _avisos(tela)], [False])

    def test_mensagem_muito_longa_vem_cortada_e_avisa(self):
        _, rid = self.email_com_rascunho(mensagem="Segue a descrição da vaga. " * 100)
        texto = _texto(self.agir("ver_resposta", {"id": rid}))
        self.assertIn("(mensagem cortada: leia inteira no PC)", texto)
        self.assertNotIn("Segue a descrição da vaga. " * 70, texto)

    def test_editar_e_enviar_por_email_so_sai_no_segundo_toque_com_o_texto_editado(self):
        _, rid = self.email_com_rascunho()
        novo = "Olá! Posso sim, obrigada.\nFico no aguardo do endereço."
        with mock.patch.object(robo, "enviar", wraps=robo.enviar) as espiao:
            detalhe = self.agir("ver_resposta", {"id": rid})
            confirmar = self.tocar(detalhe, "Enviar", {"texto": novo})  # 1º toque
            espiao.assert_not_called()
            self.assertEqual(self.smtp.enviados, [])
            self.assertEqual(cand_db.robo_obter(rid)["situacao"], robo.ESPERANDO)
            self.assertIn(novo, _texto(confirmar))  # O texto exato que vai sair
            self.assertIn("Nada foi enviado ainda", _texto(confirmar))
            self.assertEqual([b[0] for b in _botoes(confirmar)], ["✔ Sim, enviar", "✎ Voltar e editar", "✘ Cancelar"])
            self.assertEqual(cand_db.robo_obter(rid)["resposta"], novo)  # O que você editou fica guardado, como no Telegram
            final = self.tocar(confirmar, "Sim, enviar")  # 2º toque
            espiao.assert_called_once_with(rid, novo, conferir=True)
        enviado, = self.smtp.enviados
        self.assertEqual((enviado["to"], enviado["contents"], enviado["headers"]["In-Reply-To"]), (EMAIL_RH, novo, "<r1@lojaboa.test>"))
        self.assertEqual(cand_db.robo_obter(rid)["situacao"], robo.ENVIADA_POR_VOCE)
        self.assertEqual([a["ok"] for a in _avisos(final)], [True])
        self.assertIn("Resposta enviada para Loja Boa — Operadora de Caixa", _texto(final))
        self.assertIn("Nada esperando você 🎉", _texto(final))  # O item some da lista

    def test_sem_editar_vai_o_texto_do_robo(self):
        _, rid = self.email_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": RESPOSTA})
        self.assertEqual(cand_db.robo_obter(rid)["motivo"], "a chave 'Enviar sozinho' está desligada")  # Sem mudança, nada é regravado
        self.tocar(confirmar, "Sim, enviar")
        self.assertEqual([m["contents"] for m in self.smtp.enviados], [RESPOSTA])

    def test_voltar_e_editar_nao_envia_e_mostra_o_texto_que_ficou_guardado(self):
        _, rid = self.email_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": "Primeira versão."})
        voltou = self.tocar(confirmar, "Voltar e editar")
        self.assertEqual(next(b for b in voltou["blocos"] if b["t"] == "campo")["valor"], "Primeira versão.")
        self.assertEqual(self.smtp.enviados, [])

    def test_confirmar_duas_vezes_so_manda_uma(self):
        _, rid = self.email_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": RESPOSTA})
        with mock.patch.object(robo, "enviar", wraps=robo.enviar) as espiao:
            self.tocar(confirmar, "Sim, enviar")
            segunda = self.tocar(confirmar, "Sim, enviar")  # O toque duplo da página
            self.assertEqual(espiao.call_count, 1)
        self.assertEqual(len(self.smtp.enviados), 1)
        aviso, = _avisos(segunda)
        self.assertFalse(aviso["ok"])
        self.assertIn("já está como 'Enviada por você'", aviso["texto"])

    def test_dois_toques_ao_mesmo_tempo_em_sim_enviar_chamam_o_envio_uma_vez(self):
        _, rid = self.email_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": RESPOSTA})
        _, acao, dados = next(b for b in _botoes(confirmar) if "Sim, enviar" in b[0])
        with mock.patch.object(robo, "enviar", side_effect=_devagar(robo.enviar)) as lento:
            respostas = _em_dois_fios(lambda: self.agir(acao, dados))
            self.assertEqual(lento.call_count, 1)
        self.assertEqual([r for r in respostas if isinstance(r, Exception)], [])
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_whatsapp_entra_na_fila_com_o_texto_editado_em_um_paragrafo(self):
        _, rid = self.whatsapp_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": "Olá!\nPosso sim.\n\nObrigada."})
        self.assertEqual(self.ambiente.envios_whatsapp(), [])  # Nada na fila antes do 2º toque
        self.assertIn("Olá! Posso sim. Obrigada.", _texto(confirmar))  # O WhatsApp manda num parágrafo só: a tela mostra isso
        self.assertIn(f"WhatsApp final {FINAL}", _texto(confirmar))
        final = self.tocar(confirmar, "Sim, enviar")
        self.tocar(confirmar, "Sim, enviar")  # Toque duplo
        envio, = self.ambiente.envios_whatsapp()
        self.assertEqual((envio.numero, envio.texto, envio.manual, envio.resposta, envio.conferir_antes), (NUMERO, "Olá! Posso sim. Obrigada.", True, True, True))
        self.assertEqual(cand_db.robo_obter(rid)["situacao"], robo.NA_FILA)
        self.assertIn("Na fila do WhatsApp: sai em instantes.", _texto(final))

    def test_o_que_o_robo_decidiu_anexar_aparece_na_confirmacao(self):
        _, rid = self.email_com_rascunho(anexar_curriculo=1)
        self.assertIn("📎 O currículo vai em anexo.", _texto(self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": RESPOSTA})))

    def test_voce_ja_tinha_respondido_pelo_celular_nada_sai(self):
        _, rid = self.email_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": RESPOSTA})
        with mock.patch.object(robo.inbox, "voce_ja_respondeu", return_value=True):  # Prova de que o envio usa a conferência de quem aprova de longe
            final = self.tocar(confirmar, "Sim, enviar")
        self.assertEqual(self.smtp.enviados, [])
        self.assertIn("Não foi enviada: você já tinha respondido esse e-mail", _texto(final))
        self.assertEqual(cand_db.robo_obter(rid)["situacao"], robo.VOCE_RESPONDEU)

    def test_texto_vazio_grande_ou_com_campo_sem_preencher_fica_na_mesma_tela_com_o_que_voce_escreveu(self):
        _, rid = self.email_com_rascunho()
        _, rid_whatsapp = self.whatsapp_com_rascunho()
        casos = ((rid, "   ", "Escreva a resposta antes de enviar."), (rid_whatsapp, "a" * 701, "passou de 700 caracteres"),
                 (rid, "Tenho {sua_idade} anos.", "Falta preencher: {sua_idade}"))
        with mock.patch.object(robo, "enviar") as espiao:
            for id_, digitado, erro in casos:
                tela = self.agir("enviar_resposta", {"id": id_}, {"texto": digitado})
                aviso = next(a for a in _avisos(tela) if not a["ok"])
                self.assertIn(erro, aviso["texto"])
                self.assertEqual(next(b for b in tela["blocos"] if b["t"] == "campo")["valor"], digitado)
                self.assertIn("✔ Enviar", [b[0] for b in _botoes(tela)])  # Continua na tela de editar
                self.assertFalse(tela["manter"])  # A página volta ao topo, onde está o aviso (senão ele ficaria fora da tela, acima dos botões)
            espiao.assert_not_called()
        self.assertEqual(cand_db.robo_obter(rid)["resposta"], RESPOSTA)  # O que não passou na conferência não é guardado

    def test_resposta_do_robo_vazia_pede_para_escrever_a_sua(self):
        _, rid = self.email_com_rascunho(resposta="")
        tela = self.agir("ver_resposta", {"id": rid})
        self.assertIn("O robô não escreveu a resposta: escreva a sua abaixo.", _texto(tela))
        confirmar = self.tocar(tela, "Enviar", {"texto": "Olá! Tenho interesse e posso começar na segunda."})
        self.tocar(confirmar, "Sim, enviar")
        self.assertEqual([m["contents"] for m in self.smtp.enviados], ["Olá! Tenho interesse e posso começar na segunda."])

    def test_se_o_texto_mudou_depois_da_conferencia_nao_envia(self):
        _, rid = self.email_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": RESPOSTA})
        cand_db.robo_salvar(rid, resposta="Outro texto, que você nunca viu na confirmação.")
        final = self.tocar(confirmar, "Sim, enviar")
        self.assertEqual(self.smtp.enviados, [])
        self.assertIn("O texto mudou depois que você conferiu: nada foi enviado.", _texto(final))
        for dados in ({"id": rid}, {"id": rid, "h": "abcabcabcabc"}, {"id": rid, "h": 5}):  # Sem a marca do texto conferido, ou com uma marca falsa, também não
            self.agir("confirmar_resposta", dados)
        self.assertEqual(self.smtp.enviados, [])

    def test_o_recrutador_escreveu_de_novo_a_resposta_velha_nao_sai(self):
        cid, antiga = self.email_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": antiga}), "Enviar", {"texto": RESPOSTA})
        nova = self.rascunho(cid, mensagem="Maria, ainda tem interesse? Precisamos fechar hoje.")
        tela = self.agir("ver_resposta", {"id": antiga})
        self.assertIn("o recrutador mandou outra mensagem depois desta", _texto(tela))
        self.assertEqual([b[0] for b in _botoes(tela)], ["← Pendências", "✘ Descartar"])  # Sem Enviar nem campo para editar
        self.assertNotIn("campo", [b["t"] for b in tela["blocos"]])
        for tentativa in (self.tocar(confirmar, "Sim, enviar"), self.agir("enviar_resposta", {"id": antiga}, {"texto": RESPOSTA})):
            self.assertIn("Nada foi enviado: o recrutador mandou outra mensagem depois desta.", _texto(tentativa))
        self.assertEqual(self.smtp.enviados, [])
        self.tocar(self.tocar(self.agir("ver_resposta", {"id": nova}), "Enviar", {"texto": RESPOSTA}), "Sim, enviar")  # A mais nova sai normalmente
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_descartar_tira_da_lista_e_nao_manda_nada(self):
        _, rid = self.email_com_rascunho()
        tela = self.tocar(self.agir("ver_resposta", {"id": rid}), "Descartar")
        self.assertEqual(cand_db.robo_obter(rid)["situacao"], robo.DESCARTADA)
        self.assertIn("🗑 Descartada: o robô não vai mais responder essa mensagem de Loja Boa — Operadora de Caixa.", _texto(tela))
        self.assertIn("Nada esperando você 🎉", _texto(tela))
        self.assertEqual(self.smtp.enviados, [])

    def test_descartar_uma_resposta_que_ja_saiu_nao_apaga_o_registro_de_que_ela_saiu(self):
        _, rid = self.email_com_rascunho()
        self.tocar(self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": RESPOSTA}), "Sim, enviar")
        tela = self.agir("descartar_resposta", {"id": rid})
        self.assertEqual(cand_db.robo_obter(rid)["situacao"], robo.ENVIADA_POR_VOCE)
        self.assertIn("Essa resposta já foi tratada ou não existe mais: nada mudou.", _texto(tela))

    def test_id_que_nao_existe_mais_vira_aviso_em_portugues_e_nada_sai(self):
        with mock.patch.object(robo, "enviar") as espiao, mock.patch.object(robo, "descartar") as descartar:
            for acao in ("ver_resposta", "enviar_resposta", "confirmar_resposta", "descartar_resposta"):
                tela = self.agir(acao, {"id": 987654, "h": "abcabcabcabc"}, {"texto": "Olá!"})
                aviso = tela["blocos"][0]
                self.assertEqual((aviso["t"], aviso["ok"]), ("aviso", False), acao)
                self.assertRegex(aviso["texto"], r"já foi tratada|não existe mais")
            espiao.assert_not_called()
            descartar.assert_not_called()

    def test_dados_impossiveis_levantam_erro_e_nada_acontece(self):
        _, rid = self.email_com_rascunho()
        for acao in ("ver_resposta", "enviar_resposta", "confirmar_resposta", "descartar_resposta"):
            for dados in ({}, {"id": "1"}, {"id": True}, {"id": 0}, {"id": -3}, {"id": 10 ** 10}, {"id": None}, {"id": [1]}):
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    self.agir(acao, dados, {"texto": "x"})
        self.assertEqual(cand_db.robo_obter(rid)["situacao"], robo.ESPERANDO)
        self.assertEqual(self.smtp.enviados, [])

    def test_resposta_que_falhou_aparece_com_aviso_e_da_para_tentar_de_novo(self):
        _, rid = self.email_com_rascunho(situacao=robo.FALHOU, motivo="não foi enviada: sem conexão")
        tela = self.agir()
        self.assertEqual([i["rotulo"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]], ["⚠ Loja Boa — Operadora de Caixa"])
        detalhe = self.agir("ver_resposta", {"id": rid})
        self.assertIn("Última tentativa: não foi enviada: sem conexão", _texto(detalhe))
        self.tocar(self.tocar(detalhe, "Enviar", {"texto": RESPOSTA}), "Sim, enviar")
        self.assertEqual(len(self.smtp.enviados), 1)

    def test_erro_no_envio_vira_aviso_sem_e_mail_inteiro(self):
        _, rid = self.email_com_rascunho()
        confirmar = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": RESPOSTA})
        with mock.patch.object(robo, "enviar", return_value=(False, f"'{EMAIL_RH}' está na lista de bloqueio.")):
            final = self.tocar(confirmar, "Sim, enviar")
        self.assertIn("Não foi enviada: '[e-mail]' está na lista de bloqueio.", _texto(final))
        self.assertNotIn(EMAIL_RH, _tudo(final))


class TestFollowups(Base):
    def test_listas_por_canal_com_dias_e_contato_mascarado(self):
        por_email = self.pendente_por_email(1, dias=10)
        por_whatsapp = self.pendente_por_whatsapp(1, dias=6)
        self.pendente_por_email(2, dias=2)  # Recente: ainda não é follow-up
        tela = self.agir()
        texto = _texto(tela)
        for esperado in ("2 coisa(s) esperando você: 0 resposta(s) do robô, 1 follow-up(s) por e-mail e 1 pelo WhatsApp.", "📨 Follow-ups por e-mail (1)",
                         "💬 Follow-ups pelo WhatsApp (1)", "Empresa 1 — Vendedora\nenviada há 10 dia(s) · r***@empresa1.test",
                         "Loja 1 — Atendente\nenviada há 6 dia(s) · WhatsApp final 0001"):
            self.assertIn(esperado, texto)
        self.assertEqual([b for b in _botoes(tela) if b[1] in ("conferir_followup", "dispensar_followup")],
                         [("✉ Mandar agora", "conferir_followup", {"id": por_email, "via": "email"}), ("🔕 Dispensar", "dispensar_followup", {"id": por_email, "via": "email"}),
                          ("✉ Mandar agora", "conferir_followup", {"id": por_whatsapp, "via": "whatsapp"}),
                          ("🔕 Dispensar", "dispensar_followup", {"id": por_whatsapp, "via": "whatsapp"})])
        for contato in ("rh1@empresa1.test", f"{DDD}9{1:08d}", "Empresa 2"):
            self.assertNotIn(contato, _tudo(tela))

    def test_whatsapp_desligado_explica_e_aponta_para_os_ajustes_rapidos(self):
        cand_db.registrar_candidatura(f"whatsapp:{DDD}9{1:08d}", empresa="Loja 1", vaga="Atendente", data=_dias_atras(6))  # Estaria pendente com o follow-up do WhatsApp ligado
        self.assertFalse(config_mgr.get_config()["followup_whatsapp_ativo"])
        tela = self.agir()
        self.assertIn("💬 Follow-ups pelo WhatsApp (0)", _texto(tela))
        self.assertEqual(_texto(tela).count("Desligado: o app não prepara esses lembretes. Para ligar, use o botão ⚙ Ajustes rápidos no fim da tela."), 1)
        self.assertNotIn("Loja 1", _texto(tela))
        ajustes = next(b for b in tela["blocos"] if b["t"] == "botao" and b["rotulo"] == "⚙ Ajustes rápidos")
        self.assertEqual((ajustes["acao"], ajustes["funcao"]), ("abrir", celular_ajustes.ID))  # Um toque leva à tela que liga e desliga

    def test_follow_up_por_email_desligado_tambem_explica(self):
        self.pendente_por_email()
        config_mgr._current_config.update(followup_ativo=False)
        tela = self.agir()
        self.assertIn("📨 Follow-ups por e-mail (0)", _texto(tela))
        self.assertIn("Desligado: o app não prepara esses lembretes.", _texto(tela))
        self.assertNotIn("Empresa 1", _texto(tela))

    def test_avisa_quando_o_app_manda_follow_up_sozinho(self):
        self.assertEqual(_avisos(self.agir()), [])
        config_mgr._current_config.update(followup_envio_automatico=True)
        aviso, = _avisos(self.agir())
        self.assertFalse(aviso["ok"])
        self.assertIn("“Enviar follow-ups sozinho” está ligado", aviso["texto"])
        self.assertIn("desligue em ⚙ Ajustes rápidos", aviso["texto"])

    def test_mandar_agora_por_email_confere_o_texto_e_so_envia_no_segundo_toque(self):
        cid = self.pendente_por_email()
        assunto, corpo = followup.montar_followup(cand_db.obter(cid), email_mgr.dados_perfil_por_remetente("eu@gmail.com", ""))
        with mock.patch.object(followup, "enviar_followup", wraps=followup.enviar_followup) as espiao:
            confirmar = self.tocar(self.agir(), "Mandar agora")
            espiao.assert_not_called()
            self.assertEqual(self.smtp.enviados, [])
            texto = _texto(confirmar)
            for esperado in ("Confira o texto que vai sair", "Nada foi enviado ainda", "Para: Empresa 1 — Vendedora · r***@empresa1.test", f"Assunto: {assunto}", corpo,
                             "com o currículo anexo"):
                self.assertIn(esperado, texto)
            self.assertNotIn("rh1@empresa1.test", _tudo(confirmar))
            final = self.tocar(confirmar, "Sim, enviar")
            self.tocar(confirmar, "Sim, enviar")  # Toque duplo
            self.assertEqual(espiao.call_count, 1)
            self.assertEqual(espiao.call_args.args[0]["id"], cid)
        enviado, = self.smtp.enviados
        self.assertEqual((enviado["to"], enviado["subject"], enviado["contents"]), ("rh1@empresa1.test", assunto, corpo))
        self.assertEqual(cand_db.obter(cid)["followups_enviados"], 1)
        self.assertIn("✔ Follow-up para Empresa 1 — Vendedora: enviado por e-mail.", _texto(final))
        self.assertIn("Nada esperando você 🎉", _texto(final))

    def test_mandar_agora_pelo_whatsapp_entra_na_fila_uma_vez_com_o_texto_mostrado(self):
        cid = self.pendente_por_whatsapp()
        texto = followup.mensagem_followup_whatsapp(cand_db.obter(cid), email_mgr._dados_perfil_ativo())
        confirmar = self.tocar(self.agir(), "Mandar agora")
        self.assertEqual(self.ambiente.envios_whatsapp(), [])
        self.assertIn(texto, _texto(confirmar))
        self.assertIn("Vai pela fila do WhatsApp, sem anexo.", _texto(confirmar))
        self.assertNotIn(f"{DDD}9{1:08d}", _tudo(confirmar))
        final = self.tocar(confirmar, "Sim, enviar")
        segunda = self.tocar(confirmar, "Sim, enviar")
        envio, = self.ambiente.envios_whatsapp()  # Só um, mesmo com o toque duplo
        self.assertEqual((envio.numero, envio.texto, envio.anexo, envio.manual), (f"{DDD}9{1:08d}", texto, None, True))
        self.assertIn("✔ Follow-up para Loja 1 — Atendente: entrou na fila do WhatsApp e sai em instantes.", _texto(final))
        self.assertIn("já foi tratado", _texto(segunda))

    def test_dois_toques_ao_mesmo_tempo_no_whatsapp_enfileiram_um_so(self):
        cid = self.pendente_por_whatsapp()
        _, acao, dados = next(b for b in _botoes(self.tocar(self.agir(), "Mandar agora")) if "Sim, enviar" in b[0])
        with mock.patch.object(followup, "enviar_followup_whatsapp", side_effect=_devagar(followup.enviar_followup_whatsapp)) as lento:
            respostas = _em_dois_fios(lambda: self.agir(acao, dados))
            self.assertEqual(lento.call_count, 1)
        self.assertEqual([r for r in respostas if isinstance(r, Exception)], [])
        self.assertEqual(len(self.ambiente.envios_whatsapp()), 1)
        self.assertEqual(cand_db.obter(cid)["followups_enviados"], 0)  # Só conta quando o WhatsApp confirmar o envio

    def test_dispensar_marca_a_candidatura_e_tira_da_lista(self):
        cid, outra = self.pendente_por_email(1, dias=10), self.pendente_por_email(2, dias=11)
        tela = self.tocar(self.agir(), "Dispensar", id_=cid)
        self.assertEqual(cand_db.obter(cid)["followup_desativado"], 1)
        self.assertEqual(cand_db.obter(outra)["followup_desativado"], 0)
        self.assertTrue(tela["manter"])  # Quem dispensa vários não volta ao topo a cada toque
        self.assertIn("🔕 Dispensado: não vou mais sugerir follow-up para Empresa 1 — Vendedora.", _texto(tela))
        self.assertEqual([c["id"] for c in followup.pendentes()], [outra])
        self.assertEqual(self.smtp.enviados, [])

    def test_dispensar_o_que_nao_esta_pendente_nao_mexe_em_nada(self):
        recente = self.pendente_por_email(1, dias=2)
        tela = self.agir("dispensar_followup", {"id": recente, "via": "email"})
        self.assertEqual(cand_db.obter(recente)["followup_desativado"], 0)
        self.assertIn("nada mudou", _texto(tela))

    def test_follow_up_que_ja_nao_esta_pendente_nao_sai(self):
        cid = self.pendente_por_email()
        confirmar = self.tocar(self.agir(), "Mandar agora")
        cand_db.atualizar(cid, followup_desativado=1)  # Você dispensou no PC entre os dois toques
        with mock.patch.object(followup, "enviar_followup") as espiao:
            tela = self.tocar(confirmar, "Sim, enviar")
            espiao.assert_not_called()
        self.assertIn("Esse follow-up já foi tratado", _texto(tela))
        for via in ("email", "whatsapp"):  # E um número que não existe, em qualquer canal
            self.assertIn("já foi tratado", _texto(self.agir("conferir_followup", {"id": 987654, "via": via})))

    def test_erro_no_envio_do_follow_up_vira_aviso_sem_e_mail_inteiro(self):
        self.pendente_por_email()
        confirmar = self.tocar(self.agir(), "Mandar agora")
        with mock.patch.object(followup, "enviar_followup", return_value=(False, "Falha ao enviar para rh1@empresa1.test: caiu a conexão")):
            final = self.tocar(confirmar, "Sim, enviar")
        self.assertIn("Não foi enviado: Falha ao enviar para [e-mail]: caiu a conexão", _texto(final))
        self.assertNotIn("rh1@empresa1.test", _tudo(final))

    def test_candidatura_cujo_perfil_nao_existe_mais_nao_chega_a_confirmacao(self):
        cand_db.registrar_candidatura("rh9@empresa9.test", assunto="Candidatura", remetente="outra@pessoa.test", empresa="Empresa 9", vaga="Vendedora", data=_dias_atras(10))
        tela = self.tocar(self.agir(), "Mandar agora")
        self.assertIn("Não achei o perfil que mandou essa candidatura", _texto(tela))
        self.assertNotIn("✔ Sim, enviar", [b[0] for b in _botoes(tela)])
        self.assertEqual(self.smtp.enviados, [])

    def test_com_a_ia_ligada_o_aviso_diz_que_o_texto_final_pode_mudar(self):
        self.pendente_por_email()
        sem_ia = self.tocar(self.agir(), "Mandar agora")
        self.assertNotIn("A IA está ligada", _texto(sem_ia))
        config_mgr._current_config.update(followup_com_ia=True)  # Nos testes a IA nunca está configurada: o modelo de e-mail entra no lugar
        com_ia = self.tocar(self.agir(), "Mandar agora")
        self.assertIn("A IA está ligada para os follow-ups", _texto(com_ia))
        self.assertFalse(_avisos(com_ia)[0]["ok"])

    def test_texto_com_campo_sem_preencher_nao_vai(self):
        self.pendente_por_whatsapp()
        config_mgr._current_config.update(mensagem_followup_whatsapp="Olá {campo_que_nao_existe}! Continuo com interesse.")
        tela = self.tocar(self.agir(), "Mandar agora")
        self.assertIn("Nada foi enviado: o texto do follow-up tem campo sem preencher ({campo_que_nao_existe})", _texto(tela))
        self.assertEqual(self.ambiente.envios_whatsapp(), [])

    def test_dados_impossiveis(self):
        for acao in ("conferir_followup", "confirmar_followup", "dispensar_followup"):
            for dados in ({}, {"id": 1}, {"id": 1, "via": "sms"}, {"id": 1, "via": None}, {"id": "1", "via": "email"}, {"id": True, "via": "email"}, {"id": 0, "via": "email"},
                          {"id": 10 ** 10, "via": "whatsapp"}):
                with self.assertRaises(ValueError, msg=(acao, dados)):
                    self.agir(acao, dados)

    def test_acao_desconhecida_volta_para_a_lista(self):
        self.assertEqual(self.agir("qualquer_coisa", {"id": 1}), self.agir())


class TestLimitesDoMotor(Base):
    def test_muitos_itens_cabem_na_tela_do_celular_e_dizem_quantos_faltam(self):
        for i in range(30):
            self.email_com_rascunho()
            self.pendente_por_email(i + 1)
            self.pendente_por_whatsapp(i + 1)
        tela = self.agir()  # O motor confere o limite de blocos (MAX_BLOCOS) e o formato de cada bloco
        self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
        self.assertIn("90 coisa(s) esperando você: 30 resposta(s) do robô, 30 follow-up(s) por e-mail e 30 pelo WhatsApp.", _texto(tela))
        self.assertEqual(_texto(tela).count("E mais 18: resolva estas e toque em 🔄 Atualizar."), 3)  # Uma vez por lista
        acoes = [a for _, a, _ in _botoes(tela)]
        self.assertEqual((acoes.count("ver_resposta"), acoes.count("conferir_followup"), acoes.count("dispensar_followup")), (12, 24, 24))

    def test_todas_as_telas_passam_pela_conferencia_do_motor(self):
        _, rid = self.email_com_rascunho()
        self.whatsapp_com_rascunho()
        por_email, por_whatsapp = self.pendente_por_email(), self.pendente_por_whatsapp()
        telas = (pendencias.abrir(), pendencias.agir("ver_resposta", {"id": rid}, {}), pendencias.agir("enviar_resposta", {"id": rid}, {"texto": RESPOSTA}),
                 pendencias.agir("enviar_resposta", {"id": rid}, {"texto": ""}), pendencias.agir("conferir_followup", {"id": por_email, "via": "email"}, {}),
                 pendencias.agir("conferir_followup", {"id": por_whatsapp, "via": "whatsapp"}, {}))
        for tela in telas:
            self.assertLessEqual(len(celular.validar(tela)["blocos"]), celular.MAX_BLOCOS)

    def test_campo_com_nome_fora_do_formato_e_ignorado_e_nada_sai(self):
        _, rid = self.email_com_rascunho()
        # O motor descarta o campo "Texto Ruim": a confirmação mostra o que está guardado, e nada é enviado sem o 2º toque
        tela = celular.agir("pendencias", "enviar_resposta", {"id": rid}, {"Texto Ruim": "outro texto"})
        self.assertIn(RESPOSTA, _texto(tela))
        self.assertNotIn("outro texto", _texto(tela))
        self.assertEqual(self.smtp.enviados, [])


class TestEntrevista(Base):
    """Como na janela do PC: depois de enviar “Confirmo minha presença” a entrevista fica marcada; depois de “Não vou participar”, cancelada."""
    def com_entrevista(self, status):
        cid, rid = self.email_com_rascunho()
        cand_db.agendar_entrevista(cid, datetime.now() + timedelta(days=2), status=status)
        return cid, rid

    def enviar(self, rid, texto):
        conferir = self.tocar(self.agir("ver_resposta", {"id": rid}), "Enviar", {"texto": texto})
        self.tocar(conferir, "Sim, enviar")

    def status(self, cid):
        return cand_db.entrevistas_da_candidatura(cid)[0]["status"]

    def test_confirmar_presenca_deixa_a_entrevista_marcada(self):
        cid, rid = self.com_entrevista(cand_db.ENTREVISTA_A_CONFIRMAR)
        self.enviar(rid, "Confirmo minha presença na entrevista de amanhã. Obrigada!")
        self.assertEqual(self.status(cid), cand_db.ENTREVISTA_AGENDADA)

    def test_nao_vou_participar_cancela_a_entrevista(self):
        cid, rid = self.com_entrevista(cand_db.ENTREVISTA_AGENDADA)
        self.enviar(rid, "Obrigada pelo convite, mas não vou poder seguir no processo seletivo.")
        self.assertEqual(self.status(cid), cand_db.ENTREVISTA_CANCELADA)

    def test_outra_resposta_nao_mexe_na_entrevista(self):
        cid, rid = self.com_entrevista(cand_db.ENTREVISTA_A_CONFIRMAR)
        self.enviar(rid, RESPOSTA)
        self.assertEqual(self.status(cid), cand_db.ENTREVISTA_A_CONFIRMAR)


class TestIdentidade(Base):
    def test_a_funcao_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(pendencias.ID, r"^[a-z0-9_]{1,30}$")
        self.assertEqual((pendencias.ID, pendencias.TITULO), ("pendencias", "📬 Pendências"))
        self.assertGreaterEqual(len(pendencias.RESUMO), 25)
        self.assertEqual([f.ID for f in celular.funcoes()], ["pendencias"])  # Pelo motor, com a lista trocada pela do teste

    def test_nao_repete_id_nem_emoji_de_outra_funcao_do_celular(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_pendencias")))), mock.patch.dict(celular._cache, {"modulos": None}):
            outras = [f for f in celular.funcoes() if f.ID != pendencias.ID]  # Ignora a própria (depois da junção ela também está na lista)
            self.assertGreater(len(outras), 5)  # Carregou as outras de verdade
            self.assertNotIn(pendencias.ID, [f.ID for f in outras])
            self.assertNotIn(pendencias.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_lupa_do_celular_acha_a_funcao_pelo_titulo_e_pelo_resumo(self):
        with mock.patch.object(celular, "ADAPTADORES", tuple(dict.fromkeys((*ADAPTADORES_REAIS, "celular_pendencias")))), mock.patch.dict(celular._cache, {"modulos": None}):
            for palavra in PALAVRAS_DA_LUPA:
                lista = next(b for b in celular.agir("", "buscar", {}, {"busca": palavra})["blocos"] if b["t"] == "opcoes")  # Pelo tipo: a posição muda quando entram funções
                self.assertIn(("📬 Pendências", "pendencias"), [(i["rotulo"], i.get("funcao")) for i in lista["itens"]], palavra)

    def test_os_arquivos_da_funcao_nao_tem_numero_comprido_nem_versao_do_app(self):
        for caminho in (os.path.join(PASTA, "modules", "celular_pendencias.py"), os.path.abspath(__file__)):
            with open(caminho, encoding="utf-8") as arquivo:
                fonte = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", fonte), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", fonte), caminho)  # O app proíbe número de versão fora do main_app


if __name__ == "__main__":
    unittest.main()
