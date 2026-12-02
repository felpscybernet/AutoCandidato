"""Conferir o contato antes de enviar (conferencia_contato.py). Um servidor falso de DNS sobre HTTPS roda numa thread: nenhum teste usa
a rede. O formato das respostas é o da API JSON do Google e da Cloudflare."""
import json
import os
import threading
import time
import unittest
import urllib.parse
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from apoio import AmbienteDeTeste, SmtpFalso

import modules.candidaturas as cand_db
import modules.checklist_envio as checklist
import modules.conferencia_contato as conferencia
import modules.config_manager as config_mgr
import modules.email_manager as email_mgr
import modules.vagas_whatsapp as vagas

REGISTROS = {  # (nome, tipo) -> resposta
    ("lojareal.com.br", "MX"): {"Status": 0, "Answer": [{"type": 15, "data": "10 mx.lojareal.com.br."}]},
    ("mercadobom.com.br", "MX"): {"Status": 0, "Answer": [{"type": 15, "data": "5 mx.mercadobom.com.br."}]},
    ("sem-mx.com.br", "MX"): {"Status": 0},
    ("sem-mx.com.br", "A"): {"Status": 0, "Answer": [{"type": 1, "data": "203.0.113.7"}]},
    ("gol.com.br", "MX"): {"Status": 0, "Answer": [{"type": 15, "data": "10 mx.gol.com.br."}]},
}


class DnsFalso:
    def __init__(self, quebrado=False):
        self.pedidos = []
        falso = self

        class Pedido(BaseHTTPRequestHandler):
            def do_GET(self):
                consulta = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                nome, tipo = consulta["name"][0], consulta["type"][0]
                falso.pedidos.append((nome, tipo, self.headers.get("accept")))
                if quebrado:
                    self.send_response(503)
                    self.end_headers()
                    return
                corpo = json.dumps(REGISTROS.get((nome, tipo), {"Status": 3})).encode()  # O resto não existe (NXDOMAIN)
                self.send_response(200)
                self.send_header("Content-Type", "application/dns-json")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *args):
                pass
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}/resolve"

    def encerrar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


class BaseDaConferencia(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.dns = DnsFalso()
        self.addCleanup(self.dns.encerrar)
        trocar = mock.patch.object(conferencia, "SERVIDORES_DNS", (self.dns.url,))
        trocar.start()
        self.addCleanup(trocar.stop)


class TestDominios(BaseDaConferencia):
    def test_situacao_de_cada_dominio(self):
        self.assertEqual(conferencia.situacao_do_dominio("lojareal.com.br"), conferencia.RECEBE)
        self.assertEqual(conferencia.situacao_do_dominio("sem-mx.com.br"), conferencia.SEM_MX)
        self.assertEqual(conferencia.situacao_do_dominio("nao-existe-mesmo.com.br"), conferencia.NAO_EXISTE)
        self.assertEqual(self.dns.pedidos[0][2], "application/dns-json")
        self.dns.pedidos.clear()
        self.assertEqual(conferencia.situacao_do_dominio("gmail.com"), conferencia.RECEBE)  # Provedor conhecido: nem consulta
        self.assertEqual(conferencia.situacao_do_dominio("LojaReal.com.br."), conferencia.RECEBE)  # Guardado por 7 dias
        self.assertEqual(self.dns.pedidos, [])

    def test_memoria_vence_em_sete_dias(self):
        antigo = (datetime.now() - timedelta(days=8)).strftime("%Y-%m-%d %H:%M:%S")
        cand_db.meta_salvar(conferencia.PREFIXO_DA_MEMORIA + "lojareal.com.br", f"{conferencia.NAO_EXISTE}|{antigo}")
        self.assertEqual(conferencia.situacao_do_dominio("lojareal.com.br"), conferencia.RECEBE)
        self.assertEqual(len(self.dns.pedidos), 1)

    def test_sem_internet_nao_decide_nada(self):
        with mock.patch.object(conferencia, "SERVIDORES_DNS", ("http://127.0.0.1:9/resolve",)):
            self.assertIsNone(conferencia.situacao_do_dominio("lojareal.com.br"))
            self.assertEqual(conferencia.duvida_do_email("rh@lojareal.com.br"), "")
        self.assertIsNone(cand_db.meta_obter(conferencia.PREFIXO_DA_MEMORIA + "lojareal.com.br"))  # Nada guardado: tenta de novo depois

    def test_sem_resposta_espera_dez_minutos_para_tentar_de_novo(self):
        with mock.patch.object(conferencia, "SERVIDORES_DNS", ("http://127.0.0.1:9/resolve",)):
            self.assertIsNone(conferencia.situacao_do_dominio("lojareal.com.br"))
        self.assertIsNone(conferencia.situacao_do_dominio("mercadobom.com.br"))  # A internet voltou, mas a próxima vaga não espera de novo
        self.assertEqual(self.dns.pedidos, [])
        conferencia._sem_resposta["ate"] = datetime.now() - timedelta(seconds=1)  # Passaram os 10 minutos
        self.assertEqual(conferencia.situacao_do_dominio("mercadobom.com.br"), conferencia.RECEBE)

    def test_servidor_reserva(self):
        quebrado = DnsFalso(quebrado=True)
        self.addCleanup(quebrado.encerrar)
        with mock.patch.object(conferencia, "SERVIDORES_DNS", (quebrado.url, self.dns.url)):
            self.assertEqual(conferencia.situacao_do_dominio("mercadobom.com.br"), conferencia.RECEBE)
        self.assertEqual(len(quebrado.pedidos), 1)


class TestEmails(BaseDaConferencia):
    def test_erros_de_digitacao_e_de_leitura(self):
        self.assertEqual(conferencia.sugestao_de_digitacao("rh@gmial.com"), "rh@gmail.com")
        self.assertEqual(conferencia.sugestao_de_digitacao("maria@hotrnail.com"), "maria@hotmail.com")  # 'm' lido como 'rn'
        self.assertEqual(conferencia.sugestao_de_digitacao("vagas@rnercadobom.com.br"), "vagas@mercadobom.com.br")  # O domínio lido não existe
        self.assertEqual(conferencia.sugestao_de_digitacao("rh@gmali.com"), "rh@gmail.com")  # Quase igual a um provedor e não existe
        self.assertEqual(conferencia.sugestao_de_digitacao("contato@gol.com.br"), "")  # Existe: não é um bol.com.br errado
        self.assertEqual(conferencia.sugestao_de_digitacao("rh@lojareal.com.br"), "")
        self.assertEqual(conferencia.sugestao_de_digitacao("rh@gmail.com"), "")

    def test_duvida_e_alerta(self):
        self.assertIn("erro de digitação: gmial.com → gmail.com?", conferencia.duvida_do_email("rh@gmial.com"))
        self.assertIn("não existe", conferencia.duvida_do_email("rh@xyzqwk-inexistente.com.br"))
        self.assertEqual(conferencia.duvida_do_email("rh@lojareal.com.br"), "")
        self.assertIn("não diz que recebe e-mail", conferencia.alerta_do_email("rh@sem-mx.com.br"))
        self.assertEqual(conferencia.alerta_do_email("rh@lojareal.com.br"), "")

    def test_telefone(self):
        self.assertIn("DDD 20 não existe", conferencia.duvida_do_telefone("(20) 98765-0000"))
        self.assertIn("não começa com 9", conferencia.duvida_do_telefone("61 81234-0000"))
        self.assertEqual(conferencia.duvida_do_telefone("+55 61 90000-1234"), "")
        self.assertEqual(conferencia.duvida_do_telefone("6133330000"), "")  # Fixo com 10 dígitos


class TestNaFilaDeVagas(BaseDaConferencia):
    def setUp(self):
        super().setUp()
        self.smtp = SmtpFalso()
        envio = mock.patch.object(email_mgr, "_abrir_smtp", return_value=self.smtp)
        envio.start()
        self.addCleanup(envio.stop)
        config_mgr._current_config.update(whatsapp_modo=vagas.MODO_AUTOMATICO, nota_minima_envio_automatico=0, segurar_duvidosas=True)

    def test_email_com_erro_de_digitacao_espera_voce(self):
        resultado, = vagas.processar_mensagem("Vaga de Auxiliar. Currículo para rh@gmial.com", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertIn("gmial.com → gmail.com?", resultado["motivo"])
        self.assertEqual(self.smtp.enviados, [])

    def test_dominio_que_nao_existe_espera_voce_e_o_que_existe_sai(self):
        resultado, = vagas.processar_mensagem("Vaga de Repositor. Currículo para rh@qwzk-inexistente.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.AGUARDANDO)
        self.assertIn("não existe", resultado["motivo"])
        resultado, = vagas.processar_mensagem("Vaga de Caixa. Currículo para rh@lojareal.com.br", origem="Rainha")
        self.assertEqual(resultado["decisao"], vagas.ENVIADA)

    def test_conferencia_antes_do_envio_avisa_sem_bloquear(self):
        achados = checklist.conferir("email", {"email": "rh@sem-mx.com.br"}, {"curriculo_path": self.ambiente.curriculo}, "Assunto", "Olá")
        self.assertEqual([n for n, t in achados if "não diz que recebe" in t], [checklist.ALERTA])


class TestPdfDoCurriculo(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def _pdf(self, nome, conteudo):
        caminho = os.path.join(self.ambiente.pasta.name, nome)
        with open(caminho, "wb") as arquivo:
            arquivo.write(conteudo)
        return caminho

    def test_inteiro_cortado_e_com_senha(self):
        corpo = b"%PDF-1.7\n" + b"1 0 obj << /Type /Page >> endobj\n" * 60
        self.assertIsNone(conferencia.problema_do_pdf(self._pdf("bom.pdf", corpo + b"trailer\n%%EOF\n")))
        self.assertEqual(conferencia.problema_do_pdf(self._pdf("cortado.pdf", corpo))[0], "crítico")
        self.assertEqual(conferencia.problema_do_pdf(self._pdf("senha.pdf", corpo + b"/Encrypt 5 0 R\n%%EOF\n"))[0], "alerta")
        self.assertEqual(conferencia.problema_do_pdf(self._pdf("word.pdf", b"PK\x03\x04" + corpo + b"%%EOF"))[0], "crítico")

    def test_pdf_cortado_nao_vai(self):
        cortado = self._pdf("cv.pdf", b"%PDF-1.7\n" + b"x" * 4000)
        achados = checklist.conferir("email", {"email": "rh@lojareal.com.br"}, {"curriculo_path": cortado}, "Assunto", "Olá")
        self.assertIn((checklist.CRITICO, "o PDF do currículo está cortado (falta o fim do arquivo): gere o PDF de novo"), achados)
        with open(cortado, "ab") as arquivo:  # Gerou de novo: a conferência percebe a mudança do arquivo
            arquivo.write(b"\n%%EOF\n")
        time.sleep(0.01)
        os.utime(cortado)
        self.assertFalse(checklist.criticos(checklist.conferir("email", {"email": "rh@lojareal.com.br"}, {"curriculo_path": cortado}, "Assunto", "Olá")))


if __name__ == "__main__":
    unittest.main()
