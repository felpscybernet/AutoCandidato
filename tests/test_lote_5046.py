"""Lote 5.0.46: parar tudo por e-mail, painel de controle na página do celular, Tailscale e página instalável. Tudo falso e local."""
import json
import unittest
from datetime import datetime, timedelta
from unittest import mock

from apoio import AmbienteDeTeste
from test_servidor_mobile import _Pagina

import modules.comando_por_email as comando
import modules.config_manager as config_mgr
import modules.pausa_geral as pausa_geral
import modules.servidor_mobile as servidor
import modules.whatsapp_seguranca as seguranca


class TestPainelDoCelular(_Pagina):
    def setUp(self):
        super().setUp()
        self.chamadas = []
        servidor._estado["controle"] = {"estado": lambda: ["WhatsApp: conectado", "Gmail e sites: próxima às 10:00"],
                                        "parar": lambda horas: (self.chamadas.append(("parar", horas)), datetime(2026, 12, 24, 8, 0))[1],
                                        "retomar": lambda: self.chamadas.append(("retomar",)), "pausada": lambda: False}

    def test_sem_entrar_nao_controla_nada(self):
        for caminho in ("/estado", "/parar", "/retomar"):
            self.assertEqual(self.pedir("POST", caminho, {})[0], 401)
        self.assertEqual(self.chamadas, [])

    def test_estado_parar_e_retomar(self):
        cookie = self.entrar()
        status, corpo, _ = self.pedir("POST", "/estado", {}, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(corpo)["linhas"][0], "WhatsApp: conectado")
        status, corpo, _ = self.pedir("POST", "/parar", {"horas": 6}, cookie=cookie)
        self.assertIn("Tudo parado até 24/12 às 08:00", json.loads(corpo)["mensagem"])
        self.pedir("POST", "/parar", {"horas": "abc"}, cookie=cookie)  # Valor estranho: o padrão de 12 horas
        self.pedir("POST", "/retomar", {}, cookie=cookie)
        self.assertEqual(self.chamadas, [("parar", 6), ("parar", 12), ("retomar",)])

    def test_pedido_de_fora_da_pagina_nao_controla(self):
        cookie = self.entrar()
        self.assertEqual(self.pedir("POST", "/parar", {}, cookie=cookie, cabecalho=False)[0], 403)
        self.assertEqual(self.chamadas, [])

    def test_a_pagina_tem_o_painel_e_e_instalavel(self):
        cookie = self.entrar()
        _, pagina, _ = self.pedir("GET", "/", cookie=cookie)
        self.assertIn("Parar tudo por 12 horas", pagina)
        self.assertIn('rel="manifest"', pagina)
        status, manifesto, _ = self.pedir("GET", "/manifest.json")  # Sem entrar: o celular busca o manifesto sozinho
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(manifesto)["display"], "standalone")
        self.assertIn("<svg", self.pedir("GET", "/icone.svg")[1])
        self.assertIn("replace(/\\s+/g", pagina)  # A barra invertida do JavaScript chegou como texto (a página é um texto cru), não como outro caractere


class TestTailscale(unittest.TestCase):
    def test_so_entra_com_a_opcao_ligada(self):
        with mock.patch.object(config_mgr, "get_config", return_value={"celular_pela_internet_tailscale": False}):
            self.assertFalse(servidor._da_rede_de_casa("100.101.102.103"))
            self.assertTrue(servidor._da_rede_de_casa("192.168.0.20"))
        with mock.patch.object(config_mgr, "get_config", return_value={"celular_pela_internet_tailscale": True}):
            self.assertTrue(servidor._da_rede_de_casa("100.101.102.103"))
            self.assertFalse(servidor._da_rede_de_casa("8.8.8.8"))  # A internet aberta nunca entra
            self.assertFalse(servidor._da_rede_de_casa("100.63.0.1"))  # Fora da faixa do Tailscale


class _ImapFalso:
    def __init__(self, mensagens):
        self.mensagens, self.lidas, self.saiu = mensagens, [], False

    def login(self, usuario, senha):
        pass

    def select(self, caixa, readonly=False):
        return "OK", [b"1"]

    def uid(self, comando_imap, *args):
        if comando_imap == "SEARCH":
            return "OK", [b" ".join(str(u).encode() for u in self.mensagens if u not in self.lidas)]
        if comando_imap == "FETCH":
            de, assunto = self.mensagens[int(args[0])]
            return "OK", [(b"1 (BODY[HEADER.FIELDS (FROM SUBJECT)] {50}", f"From: {de}\r\nSubject: {assunto}\r\n\r\n".encode()), b")"]
        if comando_imap == "STORE":
            self.lidas.append(int(args[0]))
            return "OK", []

    def logout(self):
        self.saiu = True


class TestComandoPorEmail(unittest.TestCase):
    PERFIL = {"email_usuario": "eu@exemplo.com", "email_senha": "x"}

    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        for modulo in (pausa_geral, seguranca, comando):
            mock.patch.object(modulo, "print_log", create=True).start()
        mock.patch.object(seguranca.notificacoes, "notificar").start()
        self.avisos = mock.patch.object(comando.notificacoes, "notificar").start()
        mock.patch.object(config_mgr, "get_config", return_value={"comando_por_email_codigo": "segredo123", "imap_servidor": "imap.exemplo.com"}).start()
        self.addCleanup(mock.patch.stopall)

    def _rodar(self, mensagens):
        imap = _ImapFalso(mensagens)
        return comando.conferir(self.PERFIL, fabrica=lambda *a, **k: imap), imap

    def test_interpretar(self):
        self.assertEqual(comando.interpretar("AUTOCANDIDATO PARAR segredo123 6", "segredo123"), ("parar", 6))
        self.assertEqual(comando.interpretar("autocandidato parar segredo123", "segredo123"), ("parar", None))
        self.assertEqual(comando.interpretar("AUTOCANDIDATO RETOMAR segredo123", "segredo123"), ("retomar", None))
        self.assertIsNone(comando.interpretar("AUTOCANDIDATO PARAR errado 6", "segredo123"))
        self.assertIsNone(comando.interpretar("Vaga AUTOCANDIDATO PARAR segredo123", "segredo123"))
        self.assertIsNone(comando.interpretar("AUTOCANDIDATO PARAR curto", "curto"))  # Segredo com menos de 6 letras: desligado

    def test_parar_e_retomar_pelo_proprio_email(self):
        feito, imap = self._rodar({1: ("Eu <eu@exemplo.com>", "AUTOCANDIDATO PARAR segredo123 3")})
        self.assertEqual(feito, "parar")
        self.assertTrue(pausa_geral.ativa())
        self.assertEqual(imap.lidas, [1])  # Marcada como lida: não vale duas vezes
        self.assertTrue(imap.saiu)
        self.assertAlmostEqual((pausa_geral.ate() - datetime.now()).total_seconds() / 3600, 3, delta=0.1)
        feito, _ = self._rodar({2: ("eu@exemplo.com", "AUTOCANDIDATO RETOMAR segredo123")})
        self.assertEqual(feito, "retomar")
        self.assertFalse(pausa_geral.ativa())
        self.assertEqual(sum("por e-mail" in c.args[0] for c in self.avisos.call_args_list), 2)

    def test_de_outro_remetente_ou_segredo_errado_nao_faz_nada(self):
        feito, imap = self._rodar({1: ("Golpista <outro@exemplo.com>", "AUTOCANDIDATO PARAR segredo123"),
                                   2: ("eu@exemplo.com", "AUTOCANDIDATO PARAR palpite")})
        self.assertIsNone(feito)
        self.assertFalse(pausa_geral.ativa())
        self.assertEqual(sorted(imap.lidas), [1, 2])

    def test_sem_segredo_nem_conecta(self):
        with mock.patch.object(config_mgr, "get_config", return_value={}):
            fabrica = mock.MagicMock()
            self.assertIsNone(comando.conferir(self.PERFIL, fabrica=fabrica))
            fabrica.assert_not_called()


if __name__ == "__main__":
    unittest.main()
