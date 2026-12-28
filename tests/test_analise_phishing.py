"""Analisar e-mail suspeito: cada regra de sinal (remetente, autenticação, caminho, links, anexos e texto) aparece quando deve e NÃO aparece num e-mail limpo,
o cabeçalho dobrado e com vários Received, o HTML, os links desarmados, os 6 exemplos com gabarito, texto vazio, curto e enorme, texto que nunca é guardado nem
sai para a rede, a janela escondida e a função no celular. Tudo local: e-mails inventados (só domínios de exemplo e IPs de documentação), sem internet e sem IA,
e nenhuma janela aparece na tela."""
import ast
import base64
import inspect
import os
import random
import re
import time
import tkinter
import unicodedata
import unittest
from collections import Counter
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.analise_phishing as ap
import modules.analise_phishing_gui as ap_gui
import modules.candidaturas as cand_db
import modules.celular_phishing as celular_phishing
import modules.celular_telas as celular
import modules.ui_tema as tema

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
ARMADO = re.compile(r"(?i)\bhttps?://[\w\[-]|\bwww\.[\w-]")  # Endereço que um clique abriria (esquema ou www. com um site depois): nada disso pode sair do app
# Os sites das marcas de verdade só existem nas listas do app: os endereços dos testes saem delas, então nenhum endereço real fica escrito aqui
PAYPAL, MICROSOFT = ap.MARCAS["paypal"][0], ap.MARCAS["microsoft"][0]
PAYPAL_COM_UM = PAYPAL.replace("l", "1")  # O número 1 no lugar do l
MICROSOFT_COM_RN = MICROSOFT.replace("m", "rn", 1)  # rn no lugar de m

# --- E-mails inventados ---
BASE = {
    "Received": "from mx.empresa-teste.example (mx.empresa-teste.example [203.0.113.7]) by caixa.example.com with ESMTPS; Mon, 14 Dec 2026 09:00:10 -0300",
    "Authentication-Results": "caixa.example.com; spf=pass smtp.mailfrom=empresa-teste.example; dkim=pass header.d=empresa-teste.example; "
                              "dmarc=pass header.from=empresa-teste.example",
    "From": "Maria Souza <maria@empresa-teste.example>",
    "To": "<voce@example.com>",
    "Subject": "Ata da reunião",
    "Date": "Mon, 14 Dec 2026 09:00:00 -0300",
    "MIME-Version": "1.0",
    "Content-Type": "text/plain; charset=UTF-8",
}
CORPO = "Olá,\n\nsegue a ata da reunião de ontem, com os próximos passos de cada área.\n\nAbraço,\nMaria"
HTML = {"Content_Type": "text/html; charset=UTF-8"}


def montar(corpo=CORPO, extra=(), **mudancas):
    """Um e-mail limpo; `mudancas` troca (ou, com None, tira) um cabeçalho (Reply_To vira Reply-To) e `extra` acrescenta linhas, como Received repetido."""
    cab = dict(BASE)
    for chave, valor in mudancas.items():
        if valor is None:
            cab.pop(chave.replace("_", "-"), None)
        else:
            cab[chave.replace("_", "-")] = valor
    return "\n".join(f"{n}: {v}" for n, v in [*cab.items(), *extra]) + "\n\n" + corpo + "\n"


def auth(spf="pass", dkim="pass", dmarc="pass", spf_dominio="empresa-teste.example", dkim_dominio="empresa-teste.example"):
    return f"caixa.example.com; spf={spf} smtp.mailfrom={spf_dominio}; dkim={dkim} header.d={dkim_dominio}; dmarc={dmarc} header.from=empresa-teste.example"


def com_anexo(nome):
    corpo = ("--LIM\nContent-Type: text/plain; charset=UTF-8\n\nSegue o arquivo.\n\n--LIM\n"
             f'Content-Type: application/octet-stream; name="{nome}"\nContent-Disposition: attachment; filename="{nome}"\n'
             "Content-Transfer-Encoding: base64\n\nVGVzdGU=\n--LIM--\n")
    return montar(corpo=corpo, Content_Type='multipart/mixed; boundary="LIM"')


def ids(r):
    return [a.id for a in r.achados]


def gravidade_de(r, id_):
    return next((a.gravidade for a in r.achados if a.id == id_), None)


def todos_os_textos(r):
    """Tudo que o app mostra ou deixa copiar de um resultado: nada disso pode ter um endereço armado."""
    saida = [r.assunto, r.remetente.nome, r.parecer, ap.texto_do_relatorio(r), ap.frase_do_ip(r), ap.texto_da_autenticacao(r), *r.anexos]
    for a in r.achados:
        saida += [a.titulo, a.motivo, a.linha, ap.texto_do_achado(a)]
    for link in r.links:
        saida += [link.desarmado, link.mostrado]
    return saida


def foto_do_banco():
    """Todas as linhas de todas as tabelas do banco (de teste) do app: para provar que a análise não gravou nada."""
    with cand_db._conexao() as con:
        tabelas = [linha[0] for linha in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {t: [tuple(linha) for linha in con.execute(f"SELECT * FROM {t}")] for t in tabelas}


# (id do sinal, gravidade, o que muda no e-mail limpo)
REGRAS = (
    # 1) Remetente
    ("rem_reply_to", ap.MEDIA, dict(Reply_To="<maria@outro-dominio.example>")),
    ("rem_return_path", ap.FRACA, dict(Return_Path="<devolucao@bounce.outro-dominio.example>")),
    ("rem_sender", ap.FRACA, dict(Sender="<lista@outro-dominio.example>")),
    ("rem_nome_outro_email", ap.FORTE, dict(From='"diretor@empresa-teste.example" <golpe@fraude-teste.example>')),
    ("rem_nome_marca", ap.MEDIA, dict(From='"PayPal Atendimento" <ajuda@pagamentos-teste.example>')),
    ("rem_webmail", ap.MEDIA, dict(From='"Setor Financeiro" <financeiro@webmail-gratis.example>')),  # Os webmails de verdade estão no teste da lista inteira
    ("rem_webmail", ap.FORTE, dict(From='"Banco Exemplo" <atendimento@webmail-gratis.example>')),
    ("rem_dom_parecido", ap.FORTE, dict(From=f"Pagamentos <suporte@{PAYPAL_COM_UM}>")),  # número no lugar de letra
    ("rem_dom_parecido", ap.FORTE, dict(From=f"Suporte <ajuda@{MICROSOFT_COM_RN}>")),  # rn no lugar de m
    ("rem_dom_parecido", ap.FORTE, dict(From="Aviso <aviso@paypal-seguranca.example>")),  # a marca com outra palavra colada por hífen
    ("rem_dom_hifens", ap.MEDIA, dict(From="Aviso <aviso@conta-segura-meu-banco-online.example>")),
    ("rem_dom_idn", ap.MEDIA, dict(From="Aviso <aviso@xn--exemplo-9ua.example>")),
    ("rem_dom_subdominio", ap.FORTE, dict(From="Aviso <aviso@conta.com.golpe-teste.example>")),
    # 2) Autenticação
    ("aut_spf_falhou", ap.FORTE, dict(Authentication_Results=auth(spf="fail"))),
    ("aut_spf_falhou", ap.FORTE, dict(Authentication_Results=auth(spf="softfail"))),
    ("aut_dkim_falhou", ap.FORTE, dict(Authentication_Results=auth(dkim="fail"))),
    ("aut_dmarc_falhou", ap.FORTE, dict(Authentication_Results=auth(dmarc="fail"))),
    ("aut_spf_incerto", ap.FRACA, dict(Authentication_Results=auth(spf="neutral"))),
    ("aut_dkim_incerto", ap.FRACA, dict(Authentication_Results=auth(dkim="none"))),
    ("aut_dmarc_incerto", ap.FRACA, dict(Authentication_Results=auth(dmarc="temperror"))),
    ("aut_dkim_alinhamento", ap.MEDIA, dict(Authentication_Results=auth(dkim_dominio="terceiro-teste.example", dmarc="none"))),
    ("aut_spf_alinhamento", ap.MEDIA, dict(Authentication_Results=auth(spf_dominio="bounce.terceiro-teste.example", dmarc="none"))),
    ("aut_spf_falhou", ap.FORTE, dict(Authentication_Results=None, extra=[("Received-SPF", "fail (caixa.example.com: o servidor não é autorizado) "
                                                                            "client-ip=203.0.113.7; envelope-from=x@empresa-teste.example;")])),
    ("aut_spf_falhou", ap.FORTE, dict(Authentication_Results=None, extra=[("ARC-Authentication-Results",
                                                                            "i=1; caixa.example.com; spf=fail smtp.mailfrom=empresa-teste.example")])),
    ("aut_spf_falhou", ap.FORTE, dict(Authentication_Results=auth(spf="fail"), extra=[("Authentication-Results", auth())])),  # O de cima falhou, o de baixo passou
    ("aut_sem_resultado", ap.NOTA, dict(Authentication_Results=None)),
    # 3) Caminho
    ("cam_sem_received", ap.FRACA, dict(Received=None)),
    ("cam_datas_fora_de_ordem", ap.MEDIA, dict(extra=[("Received", "from velho.example (velho.example [198.51.100.9]) by mx.empresa-teste.example "
                                                                    "with ESMTP; Mon, 14 Dec 2026 12:30:00 -0300")])),
    ("cam_date_diferente", ap.MEDIA, dict(Date="Mon, 07 Dec 2026 09:00:00 -0300")),
    # 4) Links
    ("lnk_texto_diferente", ap.FORTE, dict(Content_Type=HTML["Content_Type"], corpo='<p>Entre: <a href="http://destino-teste.invalid/entrar">'
                                                                                     'https://www.empresa-teste.example/entrar</a></p>')),
    ("lnk_ip", ap.FORTE, dict(corpo="Acesse https://203.0.113.9/login agora.")),
    ("lnk_arroba", ap.FORTE, dict(corpo="Acesse https://www.empresa-teste.example@golpe-teste.example/entrar agora.")),
    ("lnk_sem_https", ap.FRACA, dict(corpo="Acesse http://www.empresa-teste.example/pagina agora.")),
    ("lnk_subdominios", ap.FRACA, dict(corpo="Acesse https://a.b.c.d.empresa-teste.example/x agora.")),
    ("lnk_dom_parecido", ap.FORTE, dict(corpo="Acesse https://empresa-teste-login.example/entrar agora.")),  # parecido com o domínio do remetente
    ("lnk_dom_parecido", ap.FORTE, dict(corpo=f"Acesse https://www.{PAYPAL_COM_UM}/entrar agora.")),  # parecido com uma marca
    ("lnk_dom_idn", ap.MEDIA, dict(corpo="Acesse http://xn--pypal-4ve.example/ agora.")),
    ("lnk_dom_subdominio", ap.FORTE, dict(corpo=f"Acesse https://www.{PAYPAL}.conta-teste.example/login agora.")),
)  # Os anexos (e-mail com várias partes) têm teste próprio

ENCURTADORES = ("bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "cutt.ly", "rb.gy", "shorturl.at")

# (id, gravidade, frases que o disparam): vão no fim do corpo de um e-mail limpo
FRASES = (
    ("txt_ameaca", ap.MEDIA, ("Sua conta será bloqueada hoje.", "Sua conta foi suspensa por segurança.", "Esta é a sua última chance de regularizar.",
                              "Your account has been suspended.", "Você recebeu uma intimação.", "Aviso: conta bloqueada.")),
    ("txt_pressa", ap.FRACA, ("É URGENTE responder.", "Responda imediatamente.", "Urgent action needed.")),
    ("txt_acao", ap.FRACA, ("Clique aqui para continuar.", "Confirme seus dados no formulário.", "Atualize seu cadastro.", "Verifique sua identidade.",
                            "Click here to log in.")),
    ("txt_dinheiro", ap.FRACA, ("Há um pagamento pendente.", "Segue o boleto.", "Pague no Pix.", "Você ganhou um prêmio.", "Cobrança em aberto.")),
    ("txt_sensivel", ap.FRACA, ("Sua senha expira hoje.", "Atualize o cartão.", "Informe o CPF.", "Digite o código.", "Reset your password.")),
    ("txt_saudacao", ap.FRACA, ("Prezado cliente, tudo bem?", "Caro usuário,", "Dear customer,")),
    ("txt_taxa_vaga", ap.FORTE, ("Parabéns, você foi aprovado na vaga! Para garantir a vaga, pague uma taxa de inscrição de R$ 90 por Pix.",)),
    ("txt_pede_segredo", ap.FORTE, ("Informe a senha do seu e-mail para continuar.", "Mande o código que chegou por SMS.")),
    ("txt_ganho_facil", ap.MEDIA, ("Trabalhe em casa e ganhe até R$ 500 por dia.",)),
    ("txt_telegram", ap.MEDIA, ("Você foi pré-aprovado. Fale com o recrutador pelo Telegram.",)),
)
# (id que NÃO pode aparecer, frase)
SEM_SINAL = (
    ("txt_taxa_vaga", "Não cobramos nenhuma taxa de inscrição para a vaga."),
    ("txt_taxa_vaga", "Para garantir a vaga, você não precisa pagar uma taxa de inscrição."),
    ("txt_taxa_vaga", "A inscrição para a vaga é gratuita."),
    ("txt_taxa_vaga", "Pague a taxa de inscrição do condomínio até sexta."),  # sem nada de emprego por perto
    ("txt_pede_segredo", "Nunca informe a senha por e-mail ou mensagem."),
    ("txt_pede_segredo", "Jamais envie o seu código de verificação a ninguém."),
    ("txt_ameaca", "A conta de luz do escritório chegou."),
    ("txt_pressa", "Conforme combinado, segue o material."),
)

ARQUIVOS_DE_RISCO = ("socket", "ssl", "urllib.request", "http", "subprocess", "smtplib", "ftplib", "requests", "urllib3", "webbrowser", "sqlite3", "logging", "os",
                     "shutil", "pathlib", "json", "pickle")


class TestSemSinal(unittest.TestCase):
    def test_email_limpo_nao_tem_nenhum_sinal(self):
        r = ap.analisar(montar())
        self.assertEqual(r.achados, [])
        self.assertEqual((r.fortes, r.medias, r.fracas), (0, 0, 0))
        self.assertEqual(r.veredito, ap.POUCOS)
        self.assertTrue(r.tem_cabecalho)
        self.assertEqual((r.remetente.nome, r.remetente.dominio, r.assunto), ("Maria Souza", "empresa-teste.example", "Ata da reunião"))
        self.assertEqual(r.ip_origem, "203.0.113.7")
        self.assertEqual({a.protocolo: a.resultado for a in r.autenticacao}, {"spf": "pass", "dkim": "pass", "dmarc": "pass"})

    def test_casos_parecidos_mas_normais_nao_acendem_sinal(self):
        casos = (
            ("rem_reply_to", dict(Reply_To="<ajuda@suporte.empresa-teste.example>")),  # outro subdomínio do mesmo site
            ("rem_return_path", dict(Return_Path="<devolucao@empresa-teste.example>")),
            ("rem_webmail", dict(From="Maria Souza <maria.souza@webmail-gratis.example>")),  # pessoa em e-mail grátis é normal
            ("rem_nome_outro_email", dict(From='"maria@empresa-teste.example" <maria@empresa-teste.example>')),
            ("rem_nome_marca", dict(From=f'"PayPal" <service@{PAYPAL}>')),
            ("rem_dom_parecido", dict(From=f'"PayPal" <service@mail.{PAYPAL}>')),  # a própria marca, com subdomínio
            ("rem_dom_parecido", dict(From=f'"Microsoft" <aviso@{MICROSOFT}>')),
            ("aut_dkim_falhou", dict(Authentication_Results="x; dkim=fail header.d=lista.example; dkim=pass header.d=empresa-teste.example; spf=pass "
                                                            "smtp.mailfrom=empresa-teste.example; dmarc=pass")),  # uma assinatura boa vale mais que uma ruim
            ("aut_spf_falhou", dict(extra=[("Received-SPF", "fail (x) envelope-from=x@empresa-teste.example;")])),  # Authentication-Results manda
            ("aut_spf_falhou", dict(extra=[("Authentication-Results", "x; spf=fail smtp.mailfrom=outro-teste.example")])),  # Vale o cabeçalho de cima; o de baixo é de um servidor antigo
            ("aut_dkim_alinhamento", dict(Authentication_Results=auth(dkim_dominio="terceiro-teste.example"))),  # com DMARC pass o alinhamento está garantido
            ("cam_date_diferente", dict(Date="Sun, 13 Dec 2026 15:00:00 -0300")),  # menos de um dia
            ("cam_date_diferente", dict(Date="lixo que não é data")),
            ("cam_datas_fora_de_ordem", dict(extra=[("Received", "from velho.example (velho.example [198.51.100.9]) by mx.empresa-teste.example "
                                                                 "with ESMTP; Mon, 14 Dec 2026 08:59:00 -0300")])),
        )
        for id_, mudancas in casos:
            with self.subTest(id_=id_, mudancas=mudancas):
                self.assertNotIn(id_, ids(ap.analisar(montar(**mudancas))))

    def test_links_normais_nao_acendem_sinal(self):
        corpo = (f"Veja https://www.empresa-teste.example/a e https://blog.empresa-teste.example/b e https://www.{PAYPAL}/signin.\n"
                 "Mais um: https://empresa-teste.example/c.")
        r = ap.analisar(montar(corpo=corpo))
        self.assertEqual([i for i in ids(r) if i.startswith("lnk_")], [])
        self.assertEqual(len(r.links), 4)
        html = ('<p><a href="https://www.empresa-teste.example/a">Clique para ver a ata</a> '
                '<a href="https://www.empresa-teste.example/b">www.empresa-teste.example</a></p>')
        self.assertEqual([i for i in ids(ap.analisar(montar(corpo=html, **HTML))) if i.startswith("lnk_")], [])

    def test_nao_passa_de_sinal_em_texto_de_negacao_e_de_html_escondido(self):
        for id_, frase in SEM_SINAL:
            with self.subTest(frase=frase):
                self.assertNotIn(id_, ids(ap.analisar(montar(corpo=CORPO + "\n\n" + frase))))
        for html in ('<div class="urgente senha"><p>Segue a ata da reunião de ontem.</p></div>',
                     '<script>var x = "urgente imediatamente senha";</script><style>.urgente {}</style><p>Segue a ata da reunião de ontem.</p>'):
            with self.subTest(html=html):
                self.assertEqual(ids(ap.analisar(montar(corpo=html, **HTML))), [])


class TestRegras(unittest.TestCase):
    def test_cada_regra_aparece_com_a_gravidade_certa(self):
        for id_, gravidade, mudancas in REGRAS:
            with self.subTest(id_=id_, mudancas=mudancas):
                r = ap.analisar(montar(**mudancas))
                self.assertEqual(gravidade_de(r, id_), gravidade, ids(r))

    def test_encurtadores_conhecidos(self):
        for dominio in ENCURTADORES:
            with self.subTest(dominio=dominio):
                r = ap.analisar(montar(corpo=f"Veja https://{dominio}/abc123 agora."))
                self.assertEqual(gravidade_de(r, "lnk_encurtador"), ap.MEDIA)
        self.assertNotIn("lnk_encurtador", ids(ap.analisar(montar(corpo="Veja https://www.empresa-teste.example/bit.ly agora."))))

    def test_todo_webmail_da_lista_acende_o_sinal_e_os_quatro_do_pedido_estao_nela(self):
        for nome in ("gmail", "outlook", "hotmail", "yahoo"):
            self.assertTrue(any(d.startswith(nome + ".") for d in ap.EMAIL_GRATIS), nome)
        for dominio in ap.EMAIL_GRATIS:
            with self.subTest(dominio=dominio):
                self.assertEqual(gravidade_de(ap.analisar(montar(From=f'"Setor Financeiro" <financeiro@{dominio}>')), "rem_webmail"), ap.MEDIA)
                self.assertNotIn("rem_webmail", ids(ap.analisar(montar(From=f"Maria Souza <maria.souza@{dominio}>"))))  # Pessoa em e-mail grátis é normal

    def test_frases_de_texto_sem_olhar_acento_nem_maiuscula(self):
        for id_, gravidade, frases in FRASES:
            for frase in frases:
                for variante in (frase, frase.upper(), unicodedata.normalize("NFD", frase)):
                    with self.subTest(id_=id_, frase=variante):
                        r = ap.analisar(montar(corpo=CORPO + "\n\n" + variante))
                        self.assertEqual(gravidade_de(r, id_), gravidade, ids(r))

    def test_assunto_tambem_e_lido(self):
        self.assertEqual(gravidade_de(ap.analisar(montar(Subject="URGENTE: atualize")), "txt_pressa"), ap.FRACA)

    def test_texto_mostra_a_linha_do_email_que_causou_o_sinal(self):
        r = ap.analisar(montar(corpo=CORPO + "\n\nPor favor, responda IMEDIATAMENTE a este aviso."))
        achado = next(a for a in r.achados if a.id == "txt_pressa")
        self.assertIn("IMEDIATAMENTE", achado.linha)
        self.assertIn("imediatamente", achado.motivo)
        r = ap.analisar(montar(Reply_To="<maria@outro-dominio.example>"))
        self.assertIn("Reply-To: <maria@outro-dominio.example>", next(a for a in r.achados if a.id == "rem_reply_to").linha)

    def test_anexos(self):
        casos = [("fatura.pdf.exe", "anx_perigoso", ap.FORTE), ("fatura.pdf.exe", "anx_dupla_extensao", ap.FORTE), ("foto.jpg.scr", "anx_dupla_extensao", ap.FORTE),
                 ("fatura.pdf.zip", "anx_dupla_extensao", ap.MEDIA), ("fatura.pdf        .exe", "anx_espacos", ap.MEDIA),
                 ("dados.zip", "anx_compactado", ap.NOTA), ("dados.rar", "anx_compactado", ap.NOTA), ("dados.7z", "anx_compactado", ap.NOTA)]
        casos += [(f"arquivo.{ext}", "anx_perigoso", ap.FORTE) for ext in "exe scr js vbs bat cmd lnk iso img jar msi ps1 hta".split()]
        casos += [(f"arquivo.{ext}", "anx_perigoso", ap.MEDIA) for ext in "docm xlsm pptm html htm".split()]
        for nome, id_, gravidade in casos:
            with self.subTest(nome=nome, id_=id_):
                r = ap.analisar(com_anexo(nome))
                self.assertEqual(gravidade_de(r, id_), gravidade, ids(r))
                self.assertEqual(r.anexos, [nome])
        for nome in ("relatorio.pdf", "relatorio.final.pdf", "curriculo.docx.pdf", "foto.jpg", "planilha.xlsx", "ata.txt"):
            with self.subTest(nome=nome):
                self.assertEqual([i for i in ids(ap.analisar(com_anexo(nome))) if i.startswith("anx_")], [])

    def test_anexo_so_com_name_e_nome_codificado(self):
        corpo = ('--LIM\nContent-Type: text/plain\n\nOi.\n\n--LIM\nContent-Type: application/octet-stream; name="boleto.pdf.exe"\n'
                 "Content-Transfer-Encoding: base64\n\nVGVzdGU=\n--LIM--\n")
        r = ap.analisar(montar(corpo=corpo, Content_Type='multipart/mixed; boundary="LIM"'))
        self.assertEqual(r.anexos, ["boleto.pdf.exe"])
        self.assertIn("anx_dupla_extensao", ids(r))
        nome = "=?UTF-8?B?" + base64.b64encode("relatório.pdf.exe".encode()).decode() + "?="
        self.assertEqual(ap.analisar(com_anexo(nome)).anexos, ["relatório.pdf.exe"])

    def test_notas_nao_entram_na_conta(self):
        r = ap.analisar(montar(Authentication_Results=None))
        self.assertEqual(ids(r), ["aut_sem_resultado"])
        self.assertEqual((r.fortes, r.medias, r.fracas, r.veredito), (0, 0, 0, ap.POUCOS))
        self.assertIn("incompleto", r.achados[0].motivo)

    def test_mais_sinais_que_o_limite_mostra_so_os_mais_graves(self):
        links = "\n".join(f"http://{i}.bit.ly/x{i}" for i in range(50))
        r = ap.analisar(montar(corpo=links, Reply_To="<a@outro-dominio.example>", Authentication_Results=auth(spf="fail"), extra=[("Sender", "<b@outro-dominio.example>")]))
        reais = [a for a in r.achados if a.gravidade != ap.NOTA]
        self.assertLessEqual(len(reais), ap.MAX_ACHADOS)
        self.assertIn("aut_spf_falhou", ids(r))  # o forte nunca é cortado
        self.assertEqual([a.gravidade for a in reais], sorted((a.gravidade for a in reais), key=ap.ORDEM.get))
        self.assertEqual(len(r.links), ap.MAX_LINKS)
        self.assertEqual(len(reais), ap.MAX_ACHADOS)
        self.assertIn("nota_limite", ids(r))


class TestCabecalhoECaminho(unittest.TestCase):
    def test_cabecalho_dobrado_em_varias_linhas_e_texto_codificado(self):
        assunto = "=?UTF-8?B?" + base64.b64encode("Ata da reunião de teste".encode()).decode() + "?="
        texto = ("Received: from relay.empresa-teste.example (relay.empresa-teste.example\n [198.51.100.9]) by caixa.example.com\n"
                 " with ESMTPS; Mon, 14 Dec 2026 09:00:10 -0300\n"
                 "Authentication-Results: caixa.example.com;\n spf=fail smtp.mailfrom=empresa-teste.example;\n dkim=pass header.d=empresa-teste.example;\n"
                 " dmarc=pass header.from=empresa-teste.example\n"
                 "From: =?UTF-8?Q?Jos=C3=A9_Souza?=\n <jose@empresa-teste.example>\n"
                 f"Subject: {assunto}\nDate: Mon, 14 Dec 2026 09:00:00 -0300\n\nOlá, segue a ata da reunião de ontem, com os próximos passos.\n")
        r = ap.analisar(texto)
        self.assertEqual(gravidade_de(r, "aut_spf_falhou"), ap.FORTE)
        self.assertEqual((r.remetente.nome, r.remetente.endereco, r.assunto), ("José Souza", "jose@empresa-teste.example", "Ata da reunião de teste"))
        self.assertEqual((r.saltos[0].de, r.saltos[0].por, r.saltos[0].ip), ("relay.empresa-teste.example", "caixa.example.com", "198.51.100.9"))

    def test_varios_received_do_mais_antigo_para_o_mais_novo(self):
        recebidos = [("Received", "from mx.empresa-teste.example (mx.empresa-teste.example [203.0.113.7]) by caixa.example.com; Mon, 14 Dec 2026 09:00:10 -0300"),
                     ("Received", "from interno.empresa-teste.example ([10.0.0.5]) by mx.empresa-teste.example; Mon, 14 Dec 2026 09:00:08 -0300"),
                     ("Received", "from notebook (unknown [192.168.0.20]) by interno.empresa-teste.example; Mon, 14 Dec 2026 09:00:05 -0300")]
        r = ap.analisar(montar(Received=None, extra=recebidos))
        self.assertEqual([s.numero for s in r.saltos], [1, 2, 3])
        self.assertEqual([s.por for s in r.saltos], ["interno.empresa-teste.example", "mx.empresa-teste.example", "caixa.example.com"])
        self.assertEqual(r.ip_origem, "203.0.113.7")  # os dois mais antigos são endereços internos
        self.assertEqual(ids(r), [])  # datas em ordem: nada a avisar
        linhas = ap.linhas_do_caminho(r)
        self.assertEqual(len(linhas), 3)
        self.assertTrue(all(len(linha) == len(ap.CABECALHO_DO_CAMINHO) for linha in linhas))
        self.assertEqual(linhas[0][3], "192.168.0.20")
        publico_no_comeco = recebidos[:2] + [("Received", "from notebook (unknown [198.51.100.9]) by interno.empresa-teste.example; Mon, 14 Dec 2026 09:00:05 -0300")]
        self.assertEqual(ap.analisar(montar(Received=None, extra=publico_no_comeco)).ip_origem, "198.51.100.9")

    def test_ip_v6_de_documentacao_e_so_enderecos_internos(self):
        r = ap.analisar(montar(Received="from a.example (a.example [IPv6:2001:db8::5]) by b.example; Mon, 14 Dec 2026 09:00:10 -0300"))
        self.assertEqual(r.ip_origem, "2001:db8::5")
        r = ap.analisar(montar(Received="from a.example ([10.1.2.3]) by b.example; Mon, 14 Dec 2026 09:00:10 -0300"))
        self.assertEqual(r.ip_origem, "")
        self.assertIn("Não achei um IP público", ap.frase_do_ip(r))

    def test_o_app_nunca_consulta_o_ip_e_diz_isso(self):
        frase = ap.frase_do_ip(ap.analisar(montar()))
        self.assertIn("203.0.113.7", frase)
        self.assertIn("não consulta", frase)
        self.assertIn("reputação", frase)
        self.assertIn("não abre", ap.AVISO_SEM_REDE)
        self.assertIn("nenhum IP", ap.AVISO_SEM_REDE)

    def test_gmail_com_resumo_em_cima_do_original(self):
        resumo = "Original Message\nMessage ID\t<abc@example.com>\nCreated at:\tMon, Dec 14, 2026\nFrom:\tMaria\nSPF:\tPASS with IP 203.0.113.7\nDownload Original\n"
        r = ap.analisar(resumo + "Delivered-To: voce@example.com\n" + montar(Reply_To="<a@outro-dominio.example>"))
        self.assertIn("rem_reply_to", ids(r))
        self.assertEqual(r.remetente.dominio, "empresa-teste.example")

    def test_html_em_quoted_printable_e_em_base64(self):
        html = '<html><body><p>Veja: <a href="http://destino-teste.invalid/x">https://www.empresa-teste.example/x</a></p></body></html>'
        qp = html.replace('="', '=3D"')
        corpo = ('--LIM\nContent-Type: text/plain; charset=UTF-8\n\nVersão em texto.\n\n--LIM\nContent-Type: text/html; charset=UTF-8\n'
                 f"Content-Transfer-Encoding: quoted-printable\n\n{qp}\n--LIM--\n")
        r = ap.analisar(montar(corpo=corpo, Content_Type='multipart/alternative; boundary="LIM"'))
        self.assertEqual(gravidade_de(r, "lnk_texto_diferente"), ap.FORTE)
        corpo = ("--LIM\nContent-Type: text/html; charset=UTF-8\nContent-Transfer-Encoding: base64\n\n" + base64.b64encode(html.encode()).decode() + "\n--LIM--\n")
        r = ap.analisar(montar(corpo=corpo, Content_Type='multipart/alternative; boundary="LIM"'))
        self.assertEqual(gravidade_de(r, "lnk_texto_diferente"), ap.FORTE)

    def test_multipart_sem_as_linhas_de_divisa_ainda_le_o_texto(self):
        r = ap.analisar(montar(corpo="Pague uma taxa de inscrição de R$ 50 para garantir a vaga.", Content_Type='multipart/mixed; boundary="LIM"'))
        self.assertIn("txt_taxa_vaga", ids(r))


class TestLinksDesarmados(unittest.TestCase):
    def test_desarmar(self):
        casos = {"https://www.example.com/caminho?a=1.2": "hxxps://www[.]example[.]com/caminho?a=1.2", "http://x.example": "hxxp://x[.]example",
                 "HTTPS://X.EXAMPLE/A.B": "hxxps://X[.]EXAMPLE/A.B", "www.example.com/a.b": "www[.]example[.]com/a.b",
                 "http://u:p@a.example:8080/x#f.g": "hxxp://u:p@a[.]example:8080/x#f.g", "http://203.0.113.9/login": "hxxp://203[.]0[.]113[.]9/login",
                 "https://rastreio.example/r?u=https://golpe.example/x&w=www.golpe.example": "hxxps://rastreio[.]example/r?u=hxxps://golpe[.]example/x&w=www[.]golpe.example"}
        for url, esperado in casos.items():
            with self.subTest(url=url):
                self.assertEqual(ap.desarmar(url), esperado)

    def test_links_do_email_saem_desarmados_e_com_o_destino_certo(self):
        r = ap.analisar(montar(corpo="Entre em https://www.empresa-teste.example/entrar?x=1.2, depois em (http://bit.ly/abc)."))
        self.assertEqual([l.desarmado for l in r.links], ["hxxps://www[.]empresa-teste[.]example/entrar?x=1.2", "hxxp://bit[.]ly/abc"])
        self.assertEqual([l.host for l in r.links], ["www.empresa-teste.example", "bit.ly"])  # sem a vírgula nem o parêntese do fim
        r = ap.analisar(montar(corpo='<a href="http://destino-teste.invalid/x?a=b">https://www.empresa-teste.example/x</a>', **HTML))
        self.assertEqual((r.links[0].desarmado, r.links[0].mostrado), ("hxxp://destino-teste[.]invalid/x?a=b", "hxxps://www[.]empresa-teste[.]example/x"))

    def test_nenhum_texto_do_resultado_tem_endereco_armado(self):
        entradas = [e.texto for e in ap.EXEMPLOS] + [
            montar(From='"http://golpe.example/x" <a@b.example>', Subject="Veja http://golpe.example/y agora", Reply_To="<http://z.example@c.example>"),
            montar(corpo="Aviso: www.golpe.example/entrar e http://[::1/x e https://203.0.113.9/a e http://a.b.c.d.golpe.example/ e http://bit.ly/x."),
            com_anexo("http://golpe.example/fatura.pdf.exe"), "http://golpe.example/entrar www.outro.example/a sua senha urgente prezado cliente"]
        for texto in entradas:
            r = ap.analisar(texto)
            for saida in todos_os_textos(r):
                self.assertIsNone(ARMADO.search(saida), saida)

    def test_link_longo_e_cortado_e_so_ha_ate_50(self):
        r = ap.analisar(montar(corpo="http://x.example/" + "a" * 5000))
        self.assertLessEqual(len(r.links[0].url), ap.MAX_URL)
        r = ap.analisar(montar(corpo="\n".join(f"https://s{i}.example/p" for i in range(80))))
        self.assertEqual(len(r.links), ap.MAX_LINKS)


class TestSemCabecalhoEEntradas(unittest.TestCase):
    def test_texto_sem_cabecalho_analisa_so_o_corpo_e_avisa(self):
        r = ap.analisar("Olá, seu pagamento está pendente. Clique aqui: http://bit.ly/abc agora.\n\nAtenciosamente, Equipe")
        self.assertFalse(r.tem_cabecalho)
        self.assertIn("nota_sem_cabecalho", ids(r))
        self.assertEqual([i for i in ids(r) if i.startswith(("rem_", "aut_", "cam_"))], [])
        self.assertIn("lnk_encurtador", ids(r))
        self.assertIn("txt_dinheiro", ids(r))
        nota = next(a for a in r.achados if a.id == "nota_sem_cabecalho")
        self.assertIn("Mostrar original", nota.motivo)
        self.assertIn("Cabeçalhos de Internet", nota.motivo)
        self.assertEqual(r.saltos, [])

    def test_so_o_cabecalho_sem_corpo_avisa(self):
        r = ap.analisar(montar(corpo=""))
        self.assertIn("nota_sem_corpo", ids(r))

    def test_so_html_sem_cabecalho_tambem_acha_o_link(self):
        r = ap.analisar('<html><body><a href="http://destino-teste.invalid/x">https://www.empresa-teste.example/x</a></body></html>')
        self.assertIn("lnk_texto_diferente", ids(r))

    def test_vazio_curto_e_tipo_errado(self):
        for entrada in ("", "   \n\t ", None, 123, b"abc", "curto demais"):
            with self.subTest(entrada=entrada):
                with self.assertRaises(ap.ErroPhishing):
                    ap.analisar(entrada)
        self.assertTrue(issubclass(ap.ErroPhishing, ValueError))
        with self.assertRaises(ap.ErroPhishing) as e:
            ap.analisar("")
        self.assertIn("Cole o e-mail", str(e.exception))

    def test_texto_enorme_e_cortado_com_aviso(self):
        r = ap.analisar(montar() + "palavra comum de teste. " * 12_000)
        self.assertGreater(r.total, ap.MAX_TEXTO)
        self.assertEqual(r.lidas, ap.MAX_TEXTO)
        nota = next(a for a in r.achados if a.id == "nota_cortado")
        self.assertIn(str(ap.MAX_TEXTO), nota.motivo)
        r = ap.analisar("a " * (ap.MAX_TEXTO // 2))  # no limite exato: nada é cortado
        self.assertNotIn("nota_cortado", ids(r))
        self.assertEqual((r.total, r.lidas), (ap.MAX_TEXTO, ap.MAX_TEXTO))

    def test_entradas_ruins_nao_travam_nem_quebram(self):
        profundo = "".join(f'--L{i}\nContent-Type: multipart/mixed; boundary="L{i + 1}"\n\n' for i in range(3000))
        enormes = ["a" * 250_000, "<a " * 80_000, " " * 250_000 + "x", "." * 250_000, "From: " + "x" * 250_000, "http://" * 30_000, "@" * 100_000, "a@" * 100_000,
                   "Received: " + "from " * 40_000, "From: a@b.example\n\n" + "<!--" * 60_000, "From: a@b.example\n\n" + "a\n" * 90_000,
                   montar(corpo=profundo, Content_Type='multipart/mixed; boundary="L0"'), "From: x@y.example\n\n" + "fatura.pdf" + " " * 150_000 + ".exe"]
        for texto in enormes:
            inicio = time.perf_counter()
            try:
                ap.analisar(texto)
            except ap.ErroPhishing:
                pass
            self.assertLess(time.perf_counter() - inicio, 20, texto[:30])

    def test_texto_aleatorio_nunca_levanta_erro_fora_o_do_app(self):
        pedacos = ["From: a@b.example\n", "From: <>\n", 'From: "x" <y@z.example>\n', "Reply-To: ;;;\n", "Received: from\n", "Received: ; lixo\n",
                   "Received: from a ([999.1.1.1]) by b; Date\n", "Date: lixo\n", "Date: Mon, 99 Foo 0000 99:99:99 +9999\n", "Date: Mon, 01 Jan 0001 00:00:00 +0000\n",
                   "Authentication-Results: spf=; dkim=pass header.d=\n", "Subject: =?UTF-8?B?@@@?=\n", 'Content-Type: multipart/mixed; boundary="X"\n', "\n", "\n\n",
                   "--X\n", "--X--\n", 'Content-Disposition: attachment; filename="a.exe"\n', "Content-Disposition: attachment; filename*=UTF-8''%FF\n",
                   '<a href="http://[::1">x</a>', "<a href='http://[\"'>", "http://[::1", "http://a@b@c.example/", "https://xn--.example", "www.", "http://",
                   "<html><body><script>", "</a>", "<a>", "\x00", "\ufeff", "ççç", " " * 50, "A" * 3000, "urgente ", "senha ", "pague uma taxa de inscrição da vaga ",
                   "Prezado cliente ", "http://bit.ly/x ", "[IPv6:2001:db8::1]", "from ([203.0.113.4]) ", "=?UTF-8?Q?x?=", "<", ">", "&#x110000;", "&amp;"]
        sorteio = random.Random(2026)
        for _ in range(400):
            texto = "".join(sorteio.choice(pedacos) for _ in range(sorteio.randint(3, 25)))
            try:
                r = ap.analisar(texto)
            except ap.ErroPhishing:
                continue
            self.assertIn(r.veredito, (ap.GOLPE, ap.DESCONFIE, ap.POUCOS))
            for saida in todos_os_textos(r):
                self.assertIsNone(ARMADO.search(saida), (texto, saida))


class TestParecer(unittest.TestCase):
    def test_as_tres_frases_do_parecer_e_nenhuma_diz_que_e_seguro(self):
        self.assertEqual(ap.PARECERES, {
            ap.GOLPE: "Vários sinais fortes: trate como golpe",
            ap.DESCONFIE: "Há sinais: desconfie e confirme por outro canal (o site ou telefone oficial, digitado à mão)",
            ap.POUCOS: "Poucos sinais: nada forte aqui, mas isso não prova que o e-mail é seguro"})
        for frase in ap.PARECERES.values():
            self.assertNotIn("é seguro", frase.replace("não prova que o e-mail é seguro", ""))
        self.assertIn("pista, não prova", ap.AVISO_PISTA)

    def test_limites_do_parecer(self):
        casos = {(2, 0, 0): ap.GOLPE, (5, 5, 5): ap.GOLPE, (1, 0, 0): ap.DESCONFIE, (1, 3, 9): ap.DESCONFIE, (0, 2, 0): ap.DESCONFIE, (0, 1, 2): ap.DESCONFIE,
                 (0, 1, 1): ap.POUCOS, (0, 1, 0): ap.POUCOS, (0, 0, 9): ap.POUCOS, (0, 0, 0): ap.POUCOS}
        for conta, esperado in casos.items():
            with self.subTest(conta=conta):
                self.assertEqual(ap.veredito(*conta), esperado)

    def test_conta_do_parecer_em_portugues(self):
        r = ap.analisar(montar(Reply_To="<a@outro-dominio.example>", Authentication_Results=auth(spf="fail"), corpo=CORPO + "\n\nSegue o boleto e o Pix."))
        self.assertEqual((r.fortes, r.medias, r.fracas), (1, 1, 1))
        self.assertEqual(ap.conta(r), "1 forte, 1 média e 1 fraca")
        self.assertEqual(ap.veredito(1, 1, 1), ap.DESCONFIE)
        self.assertEqual(r.veredito, ap.DESCONFIE)
        self.assertEqual(r.parecer, ap.PARECERES[ap.DESCONFIE])

    def test_oque_fazer_relatorio_e_resposta_de_entrevista(self):
        self.assertEqual(len(ap.O_QUE_FAZER), 5)
        juntos = " ".join(ap.O_QUE_FAZER).lower()
        for trecho in ("não clicar", "anexo", "responder", "canal oficial", "denunciar phishing", "senha", "verificação em duas etapas", "banco"):
            self.assertIn(trecho, juntos)
        self.assertEqual(len(re.split(r"(?<=[.!?])\s+", ap.RESPOSTA_DE_ENTREVISTA.strip())), 3)
        r = ap.analisar(ap.EXEMPLOS[0].texto)
        relatorio = ap.texto_do_relatorio(r)
        for trecho in ("seguranca@banco-exemplo-seguro.test", "atendimento.banco@mail-golpe.test", "203.0.113.45", "hxxp://bancoexemplo[.]com[.]acesso-golpe[.]invalid/entrar",
                       "SPF fail", "DKIM none", "DMARC fail", "Anexos:", "Parecer do app", "pista, não uma prova"):
            self.assertIn(trecho, relatorio)
        self.assertGreaterEqual(relatorio.count("[preencha"), 3)  # nome, horário e o que a pessoa fez
        self.assertLess(len(relatorio), 15_000)
        self.assertIn("fatura_dezembro.pdf.exe", ap.texto_do_relatorio(ap.analisar(ap.EXEMPLOS[5].texto)))


class TestExemplos(unittest.TestCase):
    def test_seis_exemplos_cada_gabarito_bate_com_o_parecer_do_app(self):
        self.assertEqual(len(ap.EXEMPLOS), 6)
        self.assertEqual(Counter(e.gabarito for e in ap.EXEMPLOS), {"golpe": 3, "legítimo": 2, "duvidoso": 1})
        for e in ap.EXEMPLOS:
            with self.subTest(e.titulo):
                r = ap.analisar(e.texto)
                self.assertTrue(ap.gabarito_confere(e, r), (e.gabarito, r.veredito, ap.conta(r)))
                self.assertIn("Gabarito", ap.texto_do_gabarito(e, r))
                self.assertIn(e.gabarito, ap.texto_do_gabarito(e, r))
                self.assertTrue(e.por_que.endswith("."))
                self.assertIs(ap.exemplo_do_texto(e.texto), e)
                self.assertIs(ap.exemplo_do_texto("\n" + e.texto + "  \n"), e)
                self.assertIsNone(ap.exemplo_do_texto(e.texto + " mudei uma coisa"))
        self.assertIsNone(ap.exemplo_do_texto(""))
        self.assertIsNone(ap.exemplo_do_texto(None))

    def test_titulos_nao_entregam_o_gabarito_e_os_tres_golpes_sao_de_tipos_diferentes(self):
        for e in ap.EXEMPLOS:
            self.assertRegex(e.titulo, r"^Exemplo \d: ")
            self.assertFalse(re.search(r"golpe|phishing|falso|falsa|leg[ií]tim|duvid|seguro", e.titulo.lower()), e.titulo)
        achados = {e.id: set(ids(ap.analisar(e.texto))) for e in ap.EXEMPLOS}
        self.assertIn("lnk_texto_diferente", achados["banco"])  # credenciais por link falso
        self.assertIn("txt_taxa_vaga", achados["vaga"])  # taxa por falsa vaga
        self.assertIn("anx_dupla_extensao", achados["fatura"])  # programa disfarçado de documento
        self.assertEqual({e.id for e in ap.EXEMPLOS}, {"banco", "loja", "vaga", "fornecedor", "vpn", "fatura"})

    def test_o_exemplo_do_vpn_nao_toma_a_frase_nunca_informe_a_senha_por_pedido_de_senha(self):
        r = ap.analisar(next(e for e in ap.EXEMPLOS if e.id == "vpn").texto)
        self.assertNotIn("txt_pede_segredo", ids(r))
        self.assertEqual(r.ip_origem, "")  # só endereço interno no caminho

    def test_so_ha_enderecos_e_ips_de_exemplo_e_nenhum_numero_longo(self):
        sufixos = (".example", ".test", ".invalid", "example.com", "example.org")
        for e in ap.EXEMPLOS:
            with self.subTest(e.titulo):
                dominios = re.findall(r"@([\w.-]+)", e.texto) + re.findall(r"https?://(?:[^/@\s]*@)?([\w.-]+)", e.texto) + re.findall(r"\bfrom\s+([\w.-]+)", e.texto)
                for d in dominios:
                    d = d.rstrip(".")
                    self.assertTrue(d.endswith(sufixos) or re.fullmatch(r"[\d.]+", d), d)
                for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", e.texto):
                    self.assertTrue(ip.startswith(("192.0.2.", "198.51.100.", "203.0.113.", "10.0.0.")), ip)
                self.assertIsNone(re.search(r"\d{9,}", e.texto + e.por_que + e.titulo))


class TestNadaGuardadoNemSaiParaARede(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_o_texto_colado_nunca_vai_para_o_banco_para_arquivo_para_o_log_nem_para_a_rede(self):
        antes = foto_do_banco()
        segredo = montar(corpo="Pague a taxa de inscrição da vaga 4f9a1c e informe a senha trocar-isto-agora por Pix.")
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), \
                mock.patch("builtins.open", side_effect=AssertionError("abriu um arquivo")), \
                mock.patch("socket.socket", side_effect=AssertionError("abriu a rede")), \
                mock.patch("socket.getaddrinfo", side_effect=AssertionError("consultou um nome na rede")), \
                mock.patch("socket.create_connection", side_effect=AssertionError("abriu a rede")), \
                mock.patch("socket.gethostbyname", side_effect=AssertionError("consultou um nome na rede")), \
                self.assertNoLogs(level="DEBUG"):
            for texto in [e.texto for e in ap.EXEMPLOS] + [segredo]:
                r = ap.analisar(texto)
                ap.texto_do_relatorio(r), ap.frase_do_ip(r), ap.linhas_do_caminho(r), [ap.texto_do_achado(a) for a in r.achados]
        self.assertEqual(foto_do_banco(), antes)
        self.assertNotIn("trocar-isto-agora", repr(foto_do_banco()))


class TestArquitetura(unittest.TestCase):
    @staticmethod
    def imports(nome):
        with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
            arvore = ast.parse(arquivo.read())
        nomes_ = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes_ |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes_.add(("modules." if no.level else "") + no.module)  # 'from .utils import x' vira modules.utils
        return nomes_, ast.get_docstring(arvore)

    def test_logica_sem_janela_sem_banco_sem_ia_e_so_com_os_dois_modulos_de_apoio(self):
        logica, doc = self.imports("analise_phishing")
        self.assertTrue(doc)
        self.assertEqual([i for i in logica if i.split(".")[0] in ("tkinter", "customtkinter", "selenium") or i.endswith("_gui")], [])
        self.assertEqual(logica & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente", "modules.candidaturas", "modules.config_manager"}, set())
        self.assertEqual({i for i in logica if i.startswith("modules")}, {"modules.filtro_golpe", "modules.utils"})

    def test_nenhum_modulo_da_funcao_importa_rede_programa_externo_log_arquivo_ou_banco(self):
        for nome in ("analise_phishing", "analise_phishing_gui", "celular_phishing"):
            importados, doc = self.imports(nome)
            with self.subTest(nome):
                self.assertTrue(doc)
                ruins = [i for i in importados if any(i == r or i.startswith(r + ".") for r in ARQUIVOS_DE_RISCO)]
                self.assertEqual(ruins, [])
                self.assertEqual([i for i in importados if i.startswith("selenium")], [])
                self.assertEqual(importados & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente", "modules.candidaturas", "modules.config_manager"}, set())

    def test_arquivos_da_funcao_sem_numero_longo_dado_pessoal_nem_versao_do_app(self):
        arquivos = [os.path.join(PASTA_DOS_MODULOS, f"{nome}.py") for nome in ("analise_phishing", "analise_phishing_gui", "celular_phishing")]
        arquivos.append(os.path.abspath(__file__))
        for caminho in arquivos:
            with open(caminho, encoding="utf-8") as arquivo:
                codigo = arquivo.read()
            with self.subTest(os.path.basename(caminho)):
                self.assertIsNone(re.search(r"\d{9,}", codigo))
                self.assertIsNone(re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\(\d{2}\)\s?\d{4,5}-\d{4}|\b\d{4,5}-\d{4}\b", codigo))  # CPF e telefone
                self.assertIsNone(re.search(r"\b5\.0\.\d+\b", codigo))  # Número de versão do app
                for dominio in re.findall(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", codigo):  # Só e-mails de exemplo: nenhum endereço que pareça real
                    self.assertTrue(dominio.endswith((".example", ".test", ".invalid", "example.com", "example.org")), dominio)


def descendentes(widget):
    for filho in widget.winfo_children():
        yield filho
        yield from descendentes(filho)


def textos_de(widget):
    """Todo texto que a tela mostra dentro de `widget`: rótulos, botões, caixinhas e caixas de texto."""
    saida = []
    for w in (widget, *descendentes(widget)):
        try:
            saida.append(w.cget("text"))
        except (tkinter.TclError, ValueError, AttributeError):  # Quadro, canvas e outras peças sem texto
            pass
        if isinstance(w, ctk.CTkTextbox):
            saida.append(w.get("1.0", "end"))
    return [s for s in saida if isinstance(s, str) and s.strip()]


class TestJanela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

        class Escondida(ctk.CTkToplevel):  # Esconde a janela no instante em que ela nasce, antes de qualquer pintura
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.withdraw()
        alvos = [mock.patch.object(ctk, "CTkToplevel", Escondida)]
        # A janela nunca abre link nem programa: se tentar, o teste quebra
        alvos += [mock.patch(nome, side_effect=AssertionError("abriu algo fora do app")) for nome in ("webbrowser.open", "webbrowser.open_new", "webbrowser.open_new_tab")]
        if hasattr(os, "startfile"):
            alvos.append(mock.patch("os.startfile", side_effect=AssertionError("abriu algo fora do app")))
        for patch in alvos:
            self.addCleanup(patch.stop)
            patch.start()

    def abrir(self):
        refs = ap_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def escrever(self, caixa, texto):
        caixa.delete("1.0", "end")
        caixa.insert("1.0", texto)

    def tela(self, refs):
        return "\n".join(textos_de(refs["painel"]))

    def copiando(self):
        """Troca a área de transferência de verdade por peças falsas: nada vai para o que o dono copiou no computador dele."""
        limpar = mock.patch.object(tkinter.Misc, "clipboard_clear")
        anexar = mock.patch.object(tkinter.Misc, "clipboard_append")
        self.addCleanup(limpar.stop)
        self.addCleanup(anexar.stop)
        return limpar.start(), anexar.start()

    def test_abre_escondida_com_o_titulo_o_esc_o_menu_de_exemplos_e_a_ajuda(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), "🎣 Analisar e-mail suspeito")
        self.assertTrue(refs["dialogo"].bind("<Escape>"))
        self.assertTrue(refs["texto"]._textbox.bind("<Control-Return>"))  # Ctrl+Enter analisa (o CTkTextbox só devolve a marca pelo Text de dentro)
        self.assertEqual((self.texto(refs["texto"]), refs["mensagem"].cget("text"), refs["status"].cget("text"), refs["estado"]["resultado"]), ("", "", "", None))
        for nome, texto in (("botao_analisar", "🎣 Analisar"), ("botao_colar", "📋 Colar"), ("botao_limpar", "🗑 Limpar"), ("botao_fechar", "Fechar")):
            self.assertEqual(refs[nome].cget("text"), texto)
        self.assertEqual(refs["menu_exemplos"].cget("values"), [ap_gui.VER_EXEMPLO] + [e.titulo for e in ap.EXEMPLOS])
        self.assertEqual(refs["menu_exemplos"].get(), ap_gui.VER_EXEMPLO)
        esquerda = "\n".join(textos_de(refs["esquerda"]))
        for esperado in ("Mostrar original", "Cabeçalhos de Internet", "nenhum link é aberto", "não é guardado"):
            self.assertIn(esperado, esquerda)
        self.assertIn(ap_gui.AJUDA_VAZIA, self.tela(refs))

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_o_conteudo_cabe_na_altura_da_janela_ate_com_resultado_e_erro(self):
        """Ninguém vê a janela aqui, mas o Tk já sabe quanto espaço cada coluna pede: sem folga, o botão de baixo ficaria cortado na tela de 768."""
        refs = self.abrir()
        refs["ver_exemplo"](0)
        refs["dialogo"].update_idletasks()
        escala = ctk.ScalingTracker.get_window_scaling(refs["dialogo"])
        self.assertLessEqual(refs["esquerda"].winfo_reqheight() / escala, 480, "a coluna da esquerda não cabe: numa tela de 768 com zoom de 125% sobram uns 470")
        self.escrever(refs["texto"], "curto")
        refs["botao_analisar"].invoke()  # Com a mensagem de erro de duas linhas
        refs["dialogo"].update_idletasks()
        self.assertLessEqual(refs["esquerda"].winfo_reqheight() / escala, 480)
        self.assertLessEqual(refs["esquerda"].winfo_reqwidth() / escala, 420)  # Deixa o resto dos 940 para o resultado
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_analisar_mostra_parecer_conta_e_cada_sinal_com_a_gravidade_escrita_e_a_cor(self):
        refs = self.abrir()
        exemplo = ap.EXEMPLOS[0]
        self.escrever(refs["texto"], exemplo.texto)
        refs["botao_analisar"].invoke()
        partes, r = refs["partes"], refs["estado"]["resultado"]
        self.assertEqual(r.achados, ap.analisar(exemplo.texto).achados)
        self.assertIn(ap.PARECERES[ap.GOLPE], partes["parecer"].cget("text"))
        self.assertEqual(tuple(partes["parecer"].cget("text_color")), tuple(ap_gui.COR_DO_PARECER[ap.GOLPE]))
        self.assertIn(ap.conta(r), partes["conta"].cget("text"))
        self.assertIn(ap.AVISO_PISTA, partes["pista"].cget("text"))
        self.assertEqual(len(partes["badges"]), len(r.achados))
        palavras = {ap.FORTE: "FORTE", ap.MEDIA: "MÉDIA", ap.FRACA: "FRACA", ap.NOTA: "NOTA"}
        for achado, selo in zip(r.achados, partes["badges"]):
            self.assertIn(palavras[achado.gravidade], selo.cget("text"))  # A gravidade está escrita, não só na cor
            self.assertEqual(tuple(selo.cget("fg_color")), tuple(ap_gui.COR_DA_GRAVIDADE[achado.gravidade]))
        self.assertGreaterEqual(len({tuple(s.cget("fg_color")) for s in partes["badges"]}), 3)  # Vermelho, laranja e amarelo
        primeiro = "\n".join(textos_de(partes["achados"][0]))
        self.assertIn(r.achados[0].titulo, primeiro)
        self.assertIn("No e-mail:", primeiro)
        tela = self.tela(refs)
        for titulo in (f"Sinais fortes ({r.fortes})", f"Sinais médios ({r.medias})", f"Sinais fracos ({r.fracas})", "Caminho do e-mail", "Links (desarmados)", "O que fazer agora",
                       "Relatório para o time de segurança", "Gabarito deste exemplo inventado: golpe"):
            self.assertIn(titulo, tela)
        self.assertEqual(refs["status"].cget("text"), f"Li as {r.lidas} letras do e-mail.")

    def test_parecer_de_poucos_sinais_nunca_fica_verde(self):
        refs = self.abrir()
        refs["ver_exemplo"](1)
        cor = tuple(refs["partes"]["parecer"].cget("text_color"))
        self.assertNotEqual(cor, tuple(tema.cor_par("sucesso")))
        self.assertEqual(cor, tuple(tema.cor_par("texto")))
        self.assertIn("não prova que o e-mail é seguro", refs["partes"]["parecer"].cget("text"))

    def test_os_seis_exemplos_enchem_a_caixa_e_so_neles_aparece_o_gabarito(self):
        refs = self.abrir()
        for i, e in enumerate(ap.EXEMPLOS):
            with self.subTest(e.titulo):
                r = refs["ver_exemplo"](i)
                self.assertEqual(self.texto(refs["texto"]), e.texto.strip())
                gabarito = refs["partes"]["gabarito"].cget("text")
                self.assertIn(e.gabarito, gabarito)
                self.assertIn("combina com o gabarito", gabarito)
                self.assertTrue(ap.gabarito_confere(e, r))
        self.escrever(refs["texto"], ap.EXEMPLOS[0].texto + "\nmudei uma linha")
        refs["analisar"]()
        self.assertNotIn("gabarito", refs["partes"])
        refs["ver_exemplo_do_menu"](ap.EXEMPLOS[2].titulo)
        self.assertEqual(refs["menu_exemplos"].get(), ap_gui.VER_EXEMPLO)  # Volta ao aviso: o mesmo exemplo pode ser escolhido de novo
        self.assertIn("Gabarito", refs["partes"]["gabarito"].cget("text"))
        self.assertIsNone(refs["ver_exemplo_do_menu"](ap_gui.VER_EXEMPLO))

    def test_sem_cabecalho_a_janela_avisa_e_nao_mostra_remetente_nem_caminho(self):
        refs = self.abrir()
        self.escrever(refs["texto"], "Seu pagamento está pendente. Clique aqui: http://bit.ly/abc agora.")
        refs["analisar"]()
        tela = self.tela(refs)
        self.assertIn("Não achei o cabeçalho", tela)
        self.assertNotIn("Caminho do e-mail", tela)
        self.assertNotIn("remetente", refs["partes"])
        self.assertIn("hxxp://bit[.]ly/abc", tela)

    def test_links_aparecem_desarmados_com_botao_de_copiar_e_nada_e_aberto(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        r = refs["ver_exemplo"](0)
        tela = self.tela(refs)
        self.assertIn("hxxp://bancoexemplo[.]com[.]acesso-golpe[.]invalid/entrar", tela)
        self.assertIn(ap.AVISO_SEM_REDE, tela)
        self.assertIn("(o texto do link mostra hxxps://www[.]bancoexemplo[.]example/seguranca)", tela)
        self.assertEqual(len(refs["partes"]["botoes_links"]), len(r.links))
        refs["partes"]["botoes_links"][0].invoke()
        self.assertEqual(anexar.call_args[0][0], r.links[0].desarmado)
        refs["partes"]["botao_copiar_links"].invoke()
        self.assertEqual(anexar.call_args[0][0], "\n".join(link.desarmado for link in r.links))
        self.assertFalse(refs["copiar_link"](99))  # Link que não existe: avisa e não copia
        for i in range(len(ap.EXEMPLOS)):
            refs["ver_exemplo"](i)
            for texto in textos_de(refs["painel"]):
                self.assertIsNone(ARMADO.search(texto), texto)  # Nem na tela, nem no relatório editável

    def test_o_que_fazer_agora_tem_cinco_caixinhas_e_o_anexo_e_mostrado(self):
        refs = self.abrir()
        refs["ver_exemplo"](5)
        caixinhas = refs["partes"]["caixinhas"]
        tela = self.tela(refs)
        self.assertEqual(len(caixinhas), len(ap.O_QUE_FAZER))
        for item in ap.O_QUE_FAZER:
            self.assertIn(item, tela)
        self.assertEqual([c.get() for c in caixinhas], [0] * 5)
        caixinhas[1].toggle()
        self.assertEqual([c.get() for c in caixinhas], [0, 1, 0, 0, 0])
        self.assertIn("• fatura_dezembro.pdf.exe", refs["partes"]["anexos"].cget("text"))

    def test_relatorio_e_resposta_copiam_o_que_esta_na_tela(self):
        refs = self.abrir()
        limpar, anexar = self.copiando()
        self.assertFalse(refs["copiar_relatorio"]())
        self.assertEqual(refs["aviso_copia"].cget("text"), "Analise um e-mail primeiro.")
        anexar.assert_not_called()
        r = refs["ver_exemplo"](5)
        caixa = refs["partes"]["relatorio"]
        self.assertEqual(self.texto(caixa), ap.texto_do_relatorio(r))
        caixa.delete("1.0", "1.end")  # O que a pessoa preenche na caixa também vai
        caixa.insert("1.0", "RELATÓRIO PREENCHIDO")
        refs["partes"]["botao_copiar_relatorio"].invoke()
        copiado = anexar.call_args[0][0]
        self.assertTrue(copiado.startswith("RELATÓRIO PREENCHIDO"))
        self.assertIn("fatura_dezembro.pdf.exe", copiado)
        self.assertEqual(refs["aviso_copia"].cget("text"), "✔ Copiado")
        refs["partes"]["botao_copiar_resposta"].invoke()
        self.assertEqual(anexar.call_args[0][0], ap.RESPOSTA_DE_ENTREVISTA)
        self.assertEqual((limpar.call_count, anexar.call_count), (2, 2))

    def test_texto_vazio_ou_curto_mostra_o_erro_e_apaga_o_resultado_velho(self):
        refs = self.abrir()
        refs["ver_exemplo"](0)
        self.assertIn("parecer", refs["partes"])
        self.escrever(refs["texto"], "   ")
        self.assertIsNone(refs["analisar"]())
        self.assertEqual(refs["mensagem"].cget("text"), "✘ Cole o e-mail inteiro (com o cabeçalho) na caixa e aperte Analisar.")
        self.assertEqual((refs["status"].cget("text"), refs["estado"]["resultado"], list(refs["partes"])), ("", None, []))
        self.assertIn(ap_gui.AJUDA_VAZIA, self.tela(refs))
        self.escrever(refs["texto"], "e-mail curto")
        refs["botao_analisar"].invoke()
        self.assertIn("curto demais (12 letras)", refs["mensagem"].cget("text"))

    def test_email_maior_que_o_limite_diz_que_o_resto_ficou_de_fora(self):
        refs = self.abrir()
        self.escrever(refs["texto"], montar() + "palavra comum de teste. " * 12_000)
        r = refs["analisar"]()
        self.assertEqual(refs["status"].cget("text"), f"Li só as primeiras {ap.MAX_TEXTO} de {r.total} letras: o resto ficou de fora.")
        self.assertIn("Li só as primeiras", self.tela(refs))  # E a nota também aparece entre os sinais

    def test_colar_traz_o_texto_e_avisa_quando_nao_ha_texto_para_colar(self):
        refs = self.abrir()
        self.escrever(refs["texto"], "texto antigo")
        patch = mock.patch.object(tkinter.Misc, "clipboard_get", return_value=ap.EXEMPLOS[3].texto)
        self.addCleanup(patch.stop)
        patch.start()
        refs["botao_colar"].invoke()
        self.assertEqual(self.texto(refs["texto"]), ap.EXEMPLOS[3].texto.strip())
        refs = self.abrir()
        self.escrever(refs["texto"], "texto que fica")
        with mock.patch.object(tkinter.Misc, "clipboard_get", side_effect=tkinter.TclError("CLIPBOARD selection doesn't exist")):
            self.assertFalse(refs["colar"]())
        self.assertEqual(self.texto(refs["texto"]), "texto que fica")  # Não apaga o que estava
        self.assertIn("A área de transferência está vazia", refs["mensagem"].cget("text"))
        with mock.patch.object(tkinter.Misc, "clipboard_get", return_value="  \n "):
            self.assertFalse(refs["colar"]())

    def test_limpar_apaga_o_email_o_resultado_e_as_mensagens(self):
        refs = self.abrir()
        self.copiando()
        refs["ver_exemplo"](0)
        refs["copiar_resposta"]()
        refs["botao_limpar"].invoke()
        self.assertEqual((self.texto(refs["texto"]), refs["mensagem"].cget("text"), refs["status"].cget("text"), refs["aviso_copia"].cget("text")), ("", "", "", ""))
        self.assertEqual((refs["estado"]["resultado"], list(refs["partes"])), (None, []))
        self.assertIn(ap_gui.AJUDA_VAZIA, self.tela(refs))

    def test_atalho_ctrl_enter_analisa_e_nao_quebra_a_linha(self):
        refs = self.abrir()
        self.escrever(refs["texto"], ap.EXEMPLOS[2].texto)
        self.assertEqual(refs["atalho"](None), "break")
        self.assertIn(ap.PARECERES[ap.GOLPE], refs["partes"]["parecer"].cget("text"))

    def test_o_pior_caso_de_sinais_aparece_inteiro_na_janela(self):
        refs = self.abrir()
        links = "\n".join(f"http://{i}.bit.ly/p{i}" for i in range(50))
        self.escrever(refs["texto"], montar(corpo=links, Authentication_Results=auth(spf="fail"), Reply_To="<a@outro-dominio.example>"))
        r = refs["analisar"]()
        self.assertEqual(len(refs["partes"]["achados"]), len(r.achados))
        self.assertEqual(len(refs["partes"]["botoes_links"]), ap.MAX_LINKS)
        self.assertIn("Há mais sinais", self.tela(refs))

    def test_a_janela_nunca_toca_no_banco_em_arquivo_nem_na_rede(self):
        antes = foto_do_banco()
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), mock.patch("builtins.open", side_effect=AssertionError("abriu um arquivo")), \
                mock.patch("socket.socket", side_effect=AssertionError("abriu a rede")), mock.patch("socket.getaddrinfo", side_effect=AssertionError("consultou um nome na rede")):
            refs = self.abrir()
            self.copiando()
            for i in range(len(ap.EXEMPLOS)):
                refs["ver_exemplo"](i)
            refs["copiar_relatorio"](), refs["copiar_resposta"](), refs["copiar_links"](), refs["limpar"]()
        self.assertEqual(foto_do_banco(), antes)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def agir(self, acao="analisar", email="", dados=None):
        return celular.validar(celular_phishing.agir(acao, dados or {}, {"email": email}))

    def blocos(self, tela, tipo):
        return [b for b in tela["blocos"] if b["t"] == tipo]

    def texto(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if "texto" in b)

    def toques(self, tela, em_linha=None):
        return [(i["rotulo"], i["acao"], i["dados"]) for b in self.blocos(tela, "opcoes") if em_linha is None or b["em_linha"] == em_linha for i in b["itens"]]

    def test_a_funcao_tem_tudo_que_a_lista_do_celular_exige(self):
        self.assertRegex(celular_phishing.ID, r"^[a-z0-9_]+$")
        self.assertEqual(celular_phishing.ID, "phishing")
        self.assertEqual(celular_phishing.TITULO, "🎣 Analisar e-mail suspeito")
        self.assertGreaterEqual(len(celular_phishing.RESUMO), 25)
        self.assertTrue(callable(celular_phishing.abrir) and callable(celular_phishing.agir))

    def test_a_funcao_nao_repete_id_nem_emoji_de_outra_do_celular(self):
        outras = [f for f in celular.funcoes() if f.ID != celular_phishing.ID]  # Ignora a própria (depois da junção ela também está na lista)
        self.assertNotIn(celular_phishing.ID, [f.ID for f in outras])
        self.assertNotIn(celular_phishing.TITULO.split()[0], [f.TITULO.split()[0] for f in outras])

    def test_a_tela_inicial_tem_o_campo_os_botoes_e_a_lista_de_exemplos(self):
        tela = celular.validar(celular_phishing.abrir())
        self.assertEqual(tela["titulo"], "🎣 Analisar e-mail suspeito")
        self.assertFalse(tela["manter"])
        self.assertEqual([(c["nome"], c["linhas"], c["valor"]) for c in self.blocos(tela, "campo")], [("email", 8, "")])
        self.assertEqual(self.toques(tela, em_linha=True), [("🎣 Analisar", "analisar", {}), ("🗑 Limpar", "abrir", {})])
        self.assertEqual(self.toques(tela, em_linha=False), [(e.titulo, "exemplo", {"i": i}) for i, e in enumerate(ap.EXEMPLOS)])
        for esperado in ("o texto não é guardado", "Mostrar original", "Cabeçalhos de Internet", "nenhum link é aberto"):
            self.assertIn(esperado, self.texto(tela))
        self.assertEqual([b["t"] for b in tela["blocos"] if b["t"] in ("link", "aviso", "marca")], [])

    def test_analisar_mostra_o_resultado_na_mesma_tela_com_o_que_foi_escrito(self):
        e = ap.EXEMPLOS[0]
        r = ap.analisar(e.texto)
        tela = self.agir(email=e.texto)
        self.assertTrue(tela["manter"])  # A página fica na altura de onde você tocou
        self.assertEqual([c["valor"] for c in self.blocos(tela, "campo")], [e.texto])
        avisos = self.blocos(tela, "aviso")
        reais = [a for a in r.achados if a.gravidade != ap.NOTA]
        self.assertEqual(avisos[0]["texto"], f"🚨 {ap.PARECERES[ap.GOLPE]}")
        self.assertTrue(all(a["ok"] is False for a in avisos))
        self.assertEqual([a["texto"] for a in avisos[1:]], [ap.texto_do_achado(a) for a in reais])
        for aviso, achado in zip(avisos[1:], reais):
            self.assertIn(ap.ROTULOS[achado.gravidade], aviso["texto"])  # A gravidade está escrita, não só na cor
        texto = self.texto(tela)
        for esperado in (f"Sinais achados: {ap.conta(r)}", "Gabarito deste exemplo inventado: golpe", "Caminho do e-mail", "203.0.113.45", ap.AVISO_SEM_REDE,
                         "hxxp://bancoexemplo[.]com[.]acesso-golpe[.]invalid/entrar", "De: Banco Exemplo - Segurança <seguranca@banco-exemplo-seguro.test>"):
            self.assertIn(esperado, texto)
        copias = {b["rotulo"]: b["texto"] for b in self.blocos(tela, "copiar")}
        self.assertEqual(copias, {"📋 Copiar os links desarmados": "hxxp://bancoexemplo[.]com[.]acesso-golpe[.]invalid/entrar",
                                  "📋 Copiar o relatório": ap.texto_do_relatorio(r), "📋 Copiar a resposta": ap.RESPOSTA_DE_ENTREVISTA})
        tabela = self.blocos(tela, "tabela")[0]
        self.assertEqual((tabela["colunas"], len(tabela["linhas"])), (list(ap.CABECALHO_DO_CAMINHO), len(r.saltos)))
        self.assertEqual([(m["rotulo"], m["marcado"], m["acao"], m["dados"]) for m in self.blocos(tela, "marca")],
                         [(item, False, "marcar", {"m": 0, "i": i}) for i, item in enumerate(ap.O_QUE_FAZER)])
        self.assertTrue(all(len(item) <= celular.MAX_ROTULO for item in ap.O_QUE_FAZER))  # Senão o motor cortaria o rótulo da caixinha
        self.assertEqual(self.blocos(tela, "link"), [])

    def test_poucos_sinais_nunca_sai_verde_nem_como_aviso(self):
        tela = self.agir(email=ap.EXEMPLOS[1].texto)
        self.assertEqual([a for a in self.blocos(tela, "aviso") if a["ok"]], [])
        self.assertEqual(self.blocos(tela, "secao")[0]["texto"], "🔎 " + ap.PARECERES[ap.POUCOS])
        self.assertIn("Gabarito deste exemplo inventado: legítimo", self.texto(tela))

    def test_os_seis_exemplos_pelo_botao_e_pelo_texto_colado_cabem_na_tela_sem_corte(self):
        for i, e in enumerate(ap.EXEMPLOS):
            with self.subTest(e.titulo):
                telas = (celular_phishing.agir("exemplo", {"i": i}, {}), celular_phishing.agir("analisar", {}, {"email": e.texto}))
                for bruto in telas:
                    self.assertLessEqual(len(bruto["blocos"]), celular.MAX_BLOCOS)
                    self.assertEqual([b.get("texto") for b in celular.validar(bruto)["blocos"]], [b.get("texto") for b in bruto["blocos"]])
                    self.assertEqual([b for b in bruto["blocos"] if b["t"] == "link"], [])
                tela = celular.validar(telas[0])
                self.assertEqual([c["valor"] for c in self.blocos(tela, "campo")], [e.texto])  # O exemplo vai para o campo
                self.assertIn(f"Gabarito deste exemplo inventado: {e.gabarito}", self.texto(tela))
                self.assertIn("combina com o gabarito", self.texto(tela))

    def test_gabarito_so_aparece_com_o_texto_do_exemplo(self):
        mudado = self.agir(email=ap.EXEMPLOS[0].texto + "\nmudei uma linha")
        self.assertNotIn("Gabarito", self.texto(mudado))

    def test_exemplo_ou_caixinha_com_dados_invalidos_levanta_erro(self):
        for dados in ({}, {"i": 6}, {"i": -1}, {"i": "1"}, {"i": True}, {"i": 1.5}):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                celular_phishing.agir("exemplo", dados, {})
        for dados in ({}, {"m": 32, "i": 0}, {"m": -1, "i": 0}, {"m": 0, "i": 5}, {"m": "0", "i": 0}, {"m": 0, "i": None}, {"i": 0}):
            with self.subTest(dados=dados), self.assertRaises(ValueError):
                celular_phishing.agir("marcar", dados, {"email": ap.EXEMPLOS[0].texto})

    def test_caixinhas_viajam_nos_dados_do_botao_e_o_email_continua_no_campo(self):
        e = ap.EXEMPLOS[0]

        def marcadas(tela):
            return [(m["marcado"], m["dados"]["m"]) for m in self.blocos(tela, "marca")]
        tela = self.agir("marcar", e.texto, {"m": 0, "i": 2, "marcada": True})
        self.assertEqual(marcadas(tela), [(False, 4), (False, 4), (True, 4), (False, 4), (False, 4)])
        self.assertEqual([c["valor"] for c in self.blocos(tela, "campo")], [e.texto])
        self.assertTrue(tela["manter"])
        tela = self.agir("marcar", e.texto, {"m": 4, "i": 0, "marcada": True})
        self.assertEqual(marcadas(tela), [(True, 5), (False, 5), (True, 5), (False, 5), (False, 5)])
        tela = self.agir("marcar", e.texto, {"m": 5, "i": 2, "marcada": False})
        self.assertEqual(marcadas(tela), [(True, 1), (False, 1), (False, 1), (False, 1), (False, 1)])
        tela = self.agir("marcar", e.texto, {"m": 31, "i": 4, "marcada": False})
        self.assertEqual([m for m, _ in marcadas(tela)], [True, True, True, True, False])
        self.assertIn("Sinais achados", self.texto(self.agir("marcar", e.texto, {"m": 0, "i": 1, "marcada": True})))  # O resultado continua na tela

    def test_texto_vazio_ou_curto_volta_a_mesma_tela_com_o_aviso_e_o_que_foi_digitado(self):
        for email, esperado in (("", "Cole o e-mail inteiro"), ("curto", "curto demais (5 letras)")):
            tela = self.agir(email=email)
            self.assertTrue(tela["manter"])
            self.assertEqual(tela["blocos"][0]["t"], "aviso")
            self.assertFalse(tela["blocos"][0]["ok"])
            self.assertIn(esperado, tela["blocos"][0]["texto"])
            self.assertEqual([c["valor"] for c in self.blocos(tela, "campo")], [email])
            self.assertEqual([b["texto"] for b in self.blocos(tela, "secao")], ["Ver um exemplo"])  # Nada de resultado velho

    def test_abrir_ou_acao_desconhecida_volta_para_o_inicio_sem_o_que_foi_escrito(self):
        inicio = celular.validar(celular_phishing.abrir())
        for acao in ("abrir", "qualquer_coisa", ""):
            self.assertEqual(self.agir(acao, email=ap.EXEMPLOS[0].texto), inicio, acao)

    def test_campos_de_tipo_estranho_nao_derrubam(self):
        for campos in ({}, {"email": 123}, {"email": ["a"]}, {"email": None}, {"outro": "x"}):
            tela = celular.validar(celular_phishing.agir("analisar", {}, campos))
            self.assertIn("Cole o e-mail inteiro", self.texto(tela), campos)

    def test_email_que_enche_o_campo_avisa_que_o_celular_so_manda_seis_mil_letras(self):
        cheio = (ap.EXEMPLOS[0].texto * 8)[:celular.MAX_TEXTO]
        self.assertEqual(len(cheio), celular.MAX_TEXTO)
        tela = self.agir(email=cheio)
        self.assertEqual(tela["blocos"][0]["t"], "aviso")
        self.assertIn(f"só as primeiras {celular.MAX_TEXTO} letras", tela["blocos"][0]["texto"])
        tela = self.agir(email=cheio[:-1])
        self.assertNotIn("só as primeiras", self.texto(tela))

    def test_o_pior_caso_cabe_nos_oitenta_blocos_e_nenhum_texto_e_cortado(self):
        recebidos = [("Received", f"from s{i}.empresa-teste.example (s{i}.empresa-teste.example [198.51.100.{i + 1}]) by s{i + 1}.empresa-teste.example; Mon, 14 Dec 2026 09:00:{i:02d} -0300")
                     for i in range(8)]
        cabecalho = montar(Authentication_Results=auth(spf="fail", dkim="fail", dmarc="fail"), Reply_To="<a@outro-dominio.example>", Return_Path="<b@outro-teste.example>",
                           Sender="<c@outro-teste.example>", From=f'"PayPal Atendimento" <ajuda@{PAYPAL_COM_UM}>', extra=recebidos, corpo="")
        links = "\n".join(f"http://{i}.bit.ly/p{i}" for i in range(25))
        pior = (cabecalho + links + "\nUrgente: sua conta será bloqueada. Clique aqui. Pague uma taxa de inscrição da vaga e informe a senha. Prezado cliente, boleto e Pix.")[:celular.MAX_TEXTO]
        r = ap.analisar(pior)
        reais = [a for a in r.achados if a.gravidade != ap.NOTA]
        self.assertGreater(len(reais), celular_phishing.MAX_ACHADOS_NA_TELA)  # É o caso pesado de verdade
        bruto = celular_phishing.agir("analisar", {}, {"email": pior})
        self.assertGreater(len(bruto["blocos"]), 40)
        self.assertLessEqual(len(bruto["blocos"]), celular.MAX_BLOCOS)
        for b in bruto["blocos"]:
            if b["t"] in ("texto", "aviso"):
                self.assertLessEqual(len(b["texto"]), celular.MAX_TEXTO)
        # O validar corta texto grande em silêncio: o que sai do adaptador tem de voltar igualzinho da conferência
        self.assertEqual([b.get("texto") for b in celular.validar(bruto)["blocos"]], [b.get("texto") for b in bruto["blocos"]])
        self.assertIn(f"E mais {len(reais) - celular_phishing.MAX_ACHADOS_NA_TELA} sinais", self.texto(celular.validar(bruto)))
        self.assertIn(f"(E mais {len(r.links) - celular_phishing.MAX_LINKS_NA_TELA} links", self.texto(celular.validar(bruto)))
        self.assertEqual([b for b in bruto["blocos"] if b["t"] == "link"], [])

    def test_pela_rota_do_motor_com_a_funcao_na_lista(self):
        e = ap.EXEMPLOS[2]
        # Sem o próprio adaptador na lista de hoje, para valer antes e depois de ele entrar nela (senão aparece duas vezes)
        sem_o_meu = tuple(a for a in celular.ADAPTADORES if a != "celular_phishing")
        with mock.patch.object(celular, "ADAPTADORES", sem_o_meu + ("celular_phishing",)), mock.patch.dict(celular._cache, {"modulos": None}):
            self.assertIn("phishing", [f.ID for f in celular.funcoes()])
            achadas = celular.indice("phishing golpe")
            self.assertEqual([i["funcao"] for b in achadas["blocos"] if b["t"] == "opcoes" for i in b["itens"]], ["phishing"])
            inicio = celular.agir("phishing")
            self.assertEqual(inicio["titulo"], "🎣 Analisar e-mail suspeito")
            tela = celular.agir("phishing", "analisar", {}, {"email": e.texto, "estranho": "x", "nome inválido": "y"})
            self.assertIn(ap.PARECERES[ap.GOLPE], self.texto(tela))
            self.assertTrue(tela["manter"])
            self.assertIn("Gabarito", self.texto(celular.agir("phishing", "exemplo", {"i": 2}, {})))
            self.assertIn("Sinais achados", self.texto(celular.agir("phishing", "marcar", {"m": 0, "i": 1, "marcada": True}, {"email": e.texto})))
            self.assertEqual(celular.agir("phishing", "abrir", {}, {"email": e.texto}), inicio)
            with self.assertRaises(ValueError):
                celular.agir("phishing", "exemplo", {"i": 99}, {})

    def test_a_funcao_nunca_toca_no_banco_em_arquivo_nem_na_rede(self):
        antes = foto_do_banco()
        with mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app")), mock.patch("builtins.open", side_effect=AssertionError("abriu um arquivo")), \
                mock.patch("socket.socket", side_effect=AssertionError("abriu a rede")), mock.patch("socket.getaddrinfo", side_effect=AssertionError("consultou um nome na rede")):
            celular_phishing.abrir()
            for e in ap.EXEMPLOS:
                celular_phishing.agir("analisar", {}, {"email": e.texto})
            celular_phishing.agir("analisar", {}, {"email": "curto"})
            celular_phishing.agir("marcar", {"m": 0, "i": 0, "marcada": True}, {"email": ap.EXEMPLOS[0].texto})
        self.assertEqual(foto_do_banco(), antes)
