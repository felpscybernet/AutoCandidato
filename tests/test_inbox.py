import unittest
from datetime import date, datetime, timedelta
from email.utils import format_datetime

from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.inbox_monitor as inbox


def _email(remetente, assunto, corpo, data, message_id, in_reply_to="", extras=""):
    cabecalho = (f"From: Recrutadora <{remetente}>\r\nTo: eu@gmail.com\r\nSubject: {assunto}\r\n"
                 f"Date: {format_datetime(data.astimezone())}\r\nMessage-ID: {message_id}\r\n"  # Fuso do computador: o GitHub roda em UTC
                 + (f"In-Reply-To: {in_reply_to}\r\nReferences: {in_reply_to}\r\n" if in_reply_to else "") + extras
                 + "MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n")
    return cabecalho.encode("utf-8") + b"\r\n" + corpo.encode("utf-8")


class ImapFalso:
    """Servidor IMAP mínimo em memória, suficiente para os comandos usados pelo app."""
    def __init__(self, mensagens, texto_primeiro=False):
        self.mensagens = mensagens  # {uid: bytes}
        self.texto_primeiro = texto_primeiro  # Como o Gmail faz às vezes: o texto do e-mail vem antes do cabeçalho
        self.readonly = None
        self.login_usado = None

    def __call__(self, servidor, timeout=None):
        return self

    def login(self, usuario, senha):
        self.login_usado = (usuario, senha)
        return "OK", [b"Logged in"]

    def select(self, pasta, readonly=False):
        self.readonly = readonly
        return "OK", [str(len(self.mensagens)).encode()]

    def uid(self, comando, *args):
        if comando == "SEARCH":
            return "OK", [" ".join(self.mensagens).encode()]
        conjunto, itens = args
        resposta = []
        for uid in conjunto.split(","):
            cabecalho, _, corpo = self.mensagens[uid].partition(b"\r\n\r\n")
            if "HEADER.FIELDS" in itens:
                resposta += [(f"{uid} (UID {uid} BODY[HEADER.FIELDS (...)] {{{len(cabecalho)}}}".encode(), cabecalho + b"\r\n\r\n"), b")"]
            else:
                partes = [(f" BODY[HEADER] {{{len(cabecalho)}}}".encode(), cabecalho + b"\r\n\r\n"), (f" BODY[TEXT]<0> {{{len(corpo)}}}".encode(), corpo)]
                if self.texto_primeiro:
                    partes.reverse()
                resposta += [(f"{uid} (UID {uid}".encode() + partes[0][0], partes[0][1]), partes[1], b")"]
        return "OK", resposta

    def logout(self):
        return "BYE", [b""]


class TestFuncoesPuras(unittest.TestCase):
    def test_data_imap_independe_do_idioma(self):
        self.assertEqual(inbox.data_imap(date(2026, 10, 5)), "05-Oct-2026")

    def test_analisar_cabecalhos(self):
        bruto = (b"From: =?UTF-8?Q?Jo=C3=A3o?= <RH@Empresa.com>\r\nSubject: =?UTF-8?Q?Re:_Candidatura_=E2=80=93_Dev?=\r\n"
                 b"Date: Mon, 05 Oct 2026 10:00:00 +0000\r\nMessage-ID: <abc@empresa.com>\r\n"
                 b"In-Reply-To: <orig@gmail.com>\r\nReferences: <a@x> <orig@gmail.com>\r\nAuto-Submitted: auto-replied\r\n\r\n")
        msg = inbox.analisar_cabecalhos("7", bruto)
        self.assertEqual(msg["remetente"], "rh@empresa.com")
        self.assertEqual(msg["assunto"], "Re: Candidatura – Dev")
        self.assertEqual((msg["message_id"], msg["in_reply_to"], msg["references"]), ("<abc@empresa.com>", ["<orig@gmail.com>"], ["<a@x>", "<orig@gmail.com>"]))
        self.assertTrue(msg["automatica"])
        self.assertIsNone(msg["data"].tzinfo)

    def test_associar_resposta(self):
        cands = [{"id": 1, "destinatario": "vagas@rh.acme.com.br", "criado_em": "2026-10-01 10:00:00"},
                 {"id": 2, "destinatario": "talentos@gmail.com", "criado_em": "2026-10-01 10:00:00"}]
        ids = {1: ["<orig1@gmail.com>"], 2: ["<orig2@gmail.com>"]}
        base = {"in_reply_to": [], "references": [], "data": datetime(2026, 10, 3)}
        self.assertEqual(inbox.associar_resposta({**base, "remetente": "x@y.com", "references": ["<orig2@gmail.com>"]}, cands, ids)["id"], 2)
        self.assertEqual(inbox.associar_resposta({**base, "remetente": "talentos@gmail.com"}, cands, ids)["id"], 2)
        self.assertEqual(inbox.associar_resposta({**base, "remetente": "maria@acme.com.br"}, cands, ids)["id"], 1)  # Mesmo domínio
        self.assertIsNone(inbox.associar_resposta({**base, "remetente": "outra@gmail.com"}, cands, ids))           # Gmail não vale
        antiga = {**base, "remetente": "talentos@gmail.com", "data": datetime(2026, 9, 1)}
        self.assertIsNone(inbox.associar_resposta(antiga, cands, ids))  # Chegou antes da candidatura

    def test_remover_citacao(self):
        texto = ("Olá Maria, podemos conversar amanhã?\n\nEm seg., 5 de out. de 2026 às 10:00, Maria <eu@gmail.com>\nescreveu:\n"
                 "> Coloco-me à disposição para uma entrevista.\n")
        self.assertEqual(inbox.remover_citacao(texto), "Olá Maria, podemos conversar amanhã?")
        outlook = "Obrigado!\n\nDe: Maria <eu@gmail.com>\nEnviado: segunda-feira\nAssunto: Vaga\nTexto antigo"
        self.assertEqual(inbox.remover_citacao(outlook), "Obrigado!")

    def test_html_para_texto_corta_citacao_do_gmail(self):
        html = '<div>Infelizmente seguimos com outro perfil.<br>Abs</div><div class="gmail_quote">entrevista</div>'
        self.assertEqual(inbox.html_para_texto(html), "Infelizmente seguimos com outro perfil.\nAbs")

    def test_classificacao_local(self):
        self.assertEqual(inbox.classificar_resposta_local("Gostaríamos de agendar uma entrevista na quinta."), cand_db.ENTREVISTA)
        self.assertEqual(inbox.classificar_resposta_local("Infelizmente optamos por outro candidato, mas a entrevista foi ótima."), cand_db.RECUSADO)
        self.assertEqual(inbox.classificar_resposta_local("Segue a carta oferta para sua análise."), cand_db.OFERTA)
        self.assertEqual(inbox.classificar_resposta_local("Recebemos, obrigado."), cand_db.RESPONDEU)


class TestVerificacaoCompleta(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        agora = datetime.now()
        self.envio = (agora - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
        self.dev = cand_db.registrar_candidatura("rh@acme.com.br", assunto="Vaga Dev", remetente="eu@gmail.com",
                                                 message_id="<orig@gmail.com>", data=self.envio)
        self.qa = cand_db.registrar_candidatura("errado@beta.com", assunto="Vaga QA", remetente="eu@gmail.com", data=self.envio)
        self.ux = cand_db.registrar_candidatura("ux@gama.io", assunto="Vaga UX", remetente="eu@gmail.com", data=self.envio)
        ontem = agora - timedelta(days=1)
        self.servidor = ImapFalso({
            "10": _email("ana@acme.com.br", "Re: Vaga Dev", "Olá! Gostaríamos de agendar uma entrevista.\n\n> texto antigo",
                         ontem, "<r1@acme.com.br>", in_reply_to="<orig@gmail.com>"),
            "11": _email("mailer-daemon@googlemail.com", "Delivery Status Notification (Failure)", "Endereço não encontrado",
                         ontem, "<b1@google.com>", extras="X-Failed-Recipients: errado@beta.com\r\n"),
            "12": _email("ux@gama.io", "Resposta automática: Vaga UX", "Estou de férias.", ontem, "<a1@gama.io>",
                         extras="Auto-Submitted: auto-replied\r\n"),
            "13": _email("newsletter@loja.com", "Promoções", "Compre já", ontem, "<n1@loja.com>"),
        })

    def tearDown(self):
        self.ambiente.encerrar()

    def test_detecta_resposta_entrega_falha_e_ignora_automatica(self):
        novidades = inbox.verificar_respostas(fabrica=self.servidor)
        self.assertTrue(self.servidor.readonly)  # Nunca marca e-mails como lidos
        self.assertEqual(self.servidor.login_usado, ("eu@gmail.com", "senha-app"))
        self.assertEqual(sorted(n["tipo"] for n in novidades), ["nao_entregue", "resposta"])
        self.assertEqual(cand_db.obter(self.dev)["status"], cand_db.ENTREVISTA)
        self.assertEqual(cand_db.obter(self.qa)["status"], cand_db.NAO_ENTREGUE)
        self.assertEqual(cand_db.obter(self.ux)["status"], cand_db.ENVIADO)  # Resposta automática não conta
        self.assertIn("resposta_automatica", [e["tipo"] for e in cand_db.eventos(self.ux)])
        self.assertEqual(inbox.verificar_respostas(fabrica=self.servidor), [])  # Nada é processado duas vezes


if __name__ == "__main__":
    unittest.main()


def _convite_do_gmail():
    """Um convite de entrevista como o Gmail manda: duas partes (texto e HTML), acentos codificados e o e-mail original citado."""
    texto = ("Ol=C3=A1! Tudo bem?\r\n\r\nSeu curr=C3=ADculo foi selecionado para participar de uma entrevista para a=\r\n vaga na Loja Boa.\r\n\r\n"
             "A entrevista ser=C3=A1 no dia 09/11 =C3=A0s 16h. Pedimos que traga uma c=C3=B3pia do seu curr=C3=ADculo.\r\n\r\n"
             "Em s=C3=A1b., 7 de nov. de 2026 =C3=A0s 10:21, Maria <eu@gmail.com> escreveu:\r\n> Segue meu curr=C3=ADculo.\r\n")
    return ("From: Ana <rh@lojaboa.com.br>\r\nTo: eu@gmail.com\r\nSubject: Re: Vaga de Caixa\r\nDate: Sat, 07 Nov 2026 12:33:00 -0300\r\n"
            "Message-ID: <convite@lojaboa.com.br>\r\nMIME-Version: 1.0\r\nContent-Type: multipart/alternative; boundary=\"0000000000000bca6e\"\r\n\r\n"
            "--0000000000000bca6e\r\nContent-Type: text/plain; charset=\"UTF-8\"\r\nContent-Transfer-Encoding: quoted-printable\r\n\r\n" + texto +
            "\r\n--0000000000000bca6e\r\nContent-Type: text/html; charset=\"UTF-8\"\r\nContent-Transfer-Encoding: quoted-printable\r\n\r\n"
            "<div>Ol=C3=A1! Entrevista dia 09/11.</div>\r\n--0000000000000bca6e--\r\n").encode("ascii")


class TestEmailNaOrdemDoGmail(unittest.TestCase):
    """Em 07/11/2026 o Gmail mandou o texto do convite da Havaianas antes do cabeçalho, e o app guardou o e-mail cru ('Ol=C3=A1!')."""

    def _confere(self, texto):
        self.assertTrue(texto.startswith("Olá! Tudo bem?"), texto[:80])
        self.assertIn("entrevista para a vaga na Loja Boa", texto)
        self.assertIn("traga uma cópia do seu currículo", texto)
        for cru in ("Content-Type", "=C3", "0000000000000bca6e", "escreveu", "Segue meu"):  # Sem códigos e sem o e-mail citado
            self.assertNotIn(cru, texto)

    def test_texto_antes_do_cabecalho_ainda_e_lido(self):
        self._confere(inbox._baixar_corpo(ImapFalso({"7": _convite_do_gmail()}, texto_primeiro=True), "7"))
        self._confere(inbox._baixar_corpo(ImapFalso({"7": _convite_do_gmail()}), "7"))  # Na ordem de sempre também

    def test_alertas_de_vagas_tambem_juntam_na_ordem_certa(self):
        import modules.linkedin_alertas as alertas
        bruto = alertas._baixar_email(ImapFalso({"7": _convite_do_gmail()}, texto_primeiro=True), "7")
        self.assertTrue(bruto.startswith(b"From: Ana"))

    def test_email_sem_cabecalho_ainda_e_lido(self):
        corpo = _convite_do_gmail().partition(b"\r\n\r\n")[2]
        self._confere(inbox.extrair_texto_mensagem(corpo))

    def test_texto_guardado_cru_e_desfeito(self):
        guardado = inbox.extrair_texto_mensagem(b"\r\n\r\n" + _convite_do_gmail().partition(b"\r\n\r\n")[2])  # Sem cabeçalho nenhum
        cru = _convite_do_gmail().partition(b"\r\n\r\n")[2].decode("ascii").replace("\r\n", "\n")
        self.assertTrue(inbox.texto_cru(cru))
        self.assertFalse(inbox.texto_cru(guardado))
        self._confere(inbox.decodificar_texto_cru(cru))
        resumo_cru = " ".join(cru.split())[:160] + "…"  # O resumo de uma linha só, como ficou na candidatura
        self.assertTrue(inbox.decodificar_texto_cru(resumo_cru).startswith("Olá! Tudo bem? Seu currículo foi"))
        self.assertEqual(inbox.decodificar_texto_cru("Texto normal"), "Texto normal")


class TestConsertoDosTextosCrus(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_respostas_resumo_e_linha_do_tempo_ficam_legiveis_uma_vez(self):
        cru = _convite_do_gmail().partition(b"\r\n\r\n")[2].decode("ascii").replace("\r\n", "\n")
        resumo_cru = " ".join(cru.split())[:160] + "…"
        c = cand_db.registrar_candidatura("rh@lojaboa.com.br", vaga="Caixa", empresa="Loja Boa", followup_desativado=True)
        cand_db.registrar_resposta(c, "<convite@lojaboa.com.br>", cand_db.agora(), "rh@lojaboa.com.br", "Re: Vaga de Caixa", cand_db.ENTREVISTA, resumo_cru)
        robo_id = cand_db.robo_salvar(None, candidatura_id=c, canal="E-mail", recebida_id="<convite@lojaboa.com.br>", recebida_em=cand_db.agora(), de="rh@lojaboa.com.br",
                                      assunto="Re: Vaga de Caixa", referencias="", mensagem=cru, quem_escreveu="recrutador", categoria="entrevista",
                                      resposta="Olá, Ana.", anexar_curriculo=0, precisa_de_voce="", resumo="", situacao="Esperando você", motivo="", sozinha=0)
        outra = cand_db.registrar_candidatura("rh@outra.com.br", vaga="Vendedor", followup_desativado=True)
        cand_db.registrar_resposta(outra, "<oi@outra.com.br>", cand_db.agora(), "rh@outra.com.br", "Re: Vaga", cand_db.RESPONDEU, "Recebemos seu currículo.")
        self.assertEqual(inbox.consertar_textos_crus(), 3)
        self.assertTrue(cand_db.robo_obter(robo_id)["mensagem"].startswith("Olá! Tudo bem?"))
        self.assertIn("entrevista", cand_db.obter(c)["resposta_resumo"])
        self.assertFalse(inbox.texto_cru(cand_db.obter(c)["resposta_resumo"]))
        descricao = next(e["descricao"] for e in cand_db.eventos(c) if e["tipo"] == "resposta")
        self.assertIn("— Olá! Tudo bem?", descricao)
        self.assertEqual(cand_db.obter(outra)["resposta_resumo"], "Recebemos seu currículo.")  # O que não estava cru fica igual
        self.assertEqual(inbox.consertar_textos_crus(), 0)  # Uma vez só
