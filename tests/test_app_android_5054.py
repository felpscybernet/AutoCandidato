"""5.0.54: o app Android do celular ficou mais completo: dois endereços (em casa e fora de casa) com escolha automática, "Compartilhar" uma vaga
de qualquer app para o PC, atalhos de segurar o ícone (parar e retomar), tema escuro automático e link de fora no navegador do celular.

Aqui se confere pelo texto o manifesto, os recursos e as fontes, o APK montado e a lógica em Java (rodada com o JDK da pasta de ferramentas, contra a
página do PC de verdade, no próprio computador). Sem internet, sem celular e sem dado pessoal."""
import glob
import os
import re
import shutil
import socket
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime

from apoio import AmbienteDeTeste

import modules.servidor_mobile as servidor

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANDROID = os.path.join(RAIZ, "android")
FONTES = os.path.join(ANDROID, "src", "br", "autocandidato", "celular")
FERRAMENTAS = os.path.join(os.path.dirname(RAIZ), "ferramentas", "android")  # Ao lado das pastas dev_*; sem ela os testes que precisam do JDK pulam
NS = "{http://schemas.android.com/apk/res/android}"


def _ler(*partes):
    with open(os.path.join(*partes), encoding="utf-8") as f:
        return f.read()


def _java(nome):
    return _ler(FONTES, nome)


def _ferramenta(*padrao):
    achados = glob.glob(os.path.join(FERRAMENTAS, *padrao))
    return achados[0] if achados else None


class TestManifestoERecursos(unittest.TestCase):
    def setUp(self):
        self.texto = _ler(ANDROID, "AndroidManifest.xml")
        self.raiz = ET.fromstring(self.texto)
        self.app = self.raiz.find("application")
        self.principal = next(a for a in self.app.findall("activity") if a.get(NS + "name") == ".MainActivity")

    def filtros(self):
        return [({a.get(NS + "name") for a in f.findall("action")}, {c.get(NS + "name") for c in f.findall("category")},
                 [(d.get(NS + "scheme"), d.get(NS + "host"), d.get(NS + "mimeType")) for d in f.findall("data")])
                for f in self.principal.findall("intent-filter")]

    def test_versao_do_app(self):
        self.assertEqual(self.raiz.get(NS + "versionCode"), "5064")
        self.assertEqual(self.raiz.get(NS + "versionName"), "5.0.64")

    def test_compartilhar_texto_e_imagem_na_activity_exportada(self):
        self.assertEqual(self.principal.get(NS + "exported"), "true")  # Tem que ser pública: é a do ícone e a do Compartilhar
        envios = [f for f in self.filtros() if "android.intent.action.SEND" in f[0]]
        self.assertEqual(sorted(d[2] for f in envios for d in f[2]), ["image/*", "text/plain"])
        for _, categorias, _ in envios:
            self.assertIn("android.intent.category.DEFAULT", categorias)  # Sem ela o Android não oferece o app na lista do Compartilhar
        varias = [f for f in self.filtros() if "android.intent.action.SEND_MULTIPLE" in f[0]]
        self.assertEqual([d[2] for f in varias for d in f[2]], ["image/*"])
        for _, categorias, _ in varias:
            self.assertIn("android.intent.category.DEFAULT", categorias)

    def test_o_link_do_qr_continua_so_para_o_host_parear(self):
        ver = [f for f in self.filtros() if "android.intent.action.VIEW" in f[0]]
        self.assertEqual(len(ver), 1)
        self.assertEqual(ver[0][2], [("autocandidato", "parear", None)])
        self.assertIn("android.intent.category.BROWSABLE", ver[0][1])

    def test_so_a_activity_principal_e_publica(self):
        componentes = [c for c in self.app if c.tag in ("activity", "service", "receiver", "provider")]
        for c in componentes:
            self.assertIsNotNone(c.get(NS + "exported"), c.get(NS + "name"))  # O Android 12 em diante exige dizer
        self.assertEqual([c.get(NS + "name") for c in componentes if c.get(NS + "exported") == "true"], [".MainActivity"])
        self.assertIn('<receiver android:name=".InstalacaoReceiver" android:exported="false" />', self.texto)

    def test_permissoes_continuam_so_as_duas(self):
        self.assertEqual(sorted(p.get(NS + "name") for p in self.raiz.findall("uses-permission")),
                         ["android.permission.INTERNET", "android.permission.REQUEST_INSTALL_PACKAGES"])

    def test_atalhos_do_icone(self):
        metas = {m.get(NS + "name"): m.get(NS + "resource") for m in self.principal.findall("meta-data")}
        self.assertEqual(metas.get("android.app.shortcuts"), "@xml/shortcuts")
        atalhos = ET.fromstring(_ler(ANDROID, "res", "xml", "shortcuts.xml")).findall("shortcut")
        self.assertEqual(len(atalhos), 2)
        strings = _ler(ANDROID, "res", "values", "strings.xml")
        acoes = set()
        for a in atalhos:
            intent = a.find("intent")
            acoes.add(intent.get(NS + "action"))
            self.assertEqual(intent.get(NS + "targetClass"), "br.autocandidato.celular.MainActivity")
            self.assertEqual(intent.get(NS + "targetPackage"), "br.autocandidato.celular")
            for atributo in ("shortcutShortLabel", "shortcutLongLabel"):
                rotulo = a.get(NS + atributo)
                self.assertTrue(rotulo.startswith("@string/"), rotulo)  # O atalho de ícone só aceita texto que vem de recurso
                self.assertIn(f'name="{rotulo[len("@string/"):]}"', strings)
            self.assertTrue(os.path.exists(os.path.join(ANDROID, "res", "drawable", a.get(NS + "icon").split("/")[1] + ".xml")))
        self.assertEqual(acoes, {"br.autocandidato.celular.PARAR_TUDO", "br.autocandidato.celular.RETOMAR_TUDO"})
        principal = _java("MainActivity.java")
        self.assertIn('ACAO_PARAR = "br.autocandidato.celular.PARAR_TUDO"', principal)
        self.assertIn('ACAO_RETOMAR = "br.autocandidato.celular.RETOMAR_TUDO"', principal)
        self.assertIn('"{\\"horas\\": 12}"', principal)  # Parar por 12 horas, como o botão da página
        self.assertIn("Parar tudo por 12 horas", strings)

    def test_tema_escuro_automatico_barra_e_icone(self):
        self.assertEqual(self.app.get(NS + "theme"), "@style/Tema")
        estilos = _ler(ANDROID, "res", "values", "estilos.xml")
        self.assertIn("Theme.DeviceDefault.DayNight", estilos)
        self.assertIn("statusBarColor", estilos)
        dia = set(re.findall(r'<color name="(\w+)"', _ler(ANDROID, "res", "values", "colors.xml")))
        noite = set(re.findall(r'<color name="(\w+)"', _ler(ANDROID, "res", "values-night", "colors.xml")))
        self.assertTrue({"fundo", "cartao", "texto", "texto_fraco", "barra", "barra_status", "destaque", "erro", "ok"} <= noite)
        self.assertTrue(noite <= dia)  # A noite só troca cores que existem de dia
        self.assertEqual(self.app.get(NS + "icon"), "@mipmap/icone")
        self.assertIn("<adaptive-icon", _ler(ANDROID, "res", "mipmap-anydpi", "icone.xml"))


class TestFontes(unittest.TestCase):
    def setUp(self):
        self.principal = _java("MainActivity.java")
        self.cliente = _java("ClientePc.java")
        self.enderecos = _java("Enderecos.java")
        self.fotos = _java("Fotos.java")

    def test_dois_enderecos_e_a_ordem_do_teste(self):
        for pedaco in ('"url_casa"', '"url_fora"', "campoCasa", "campoFora", "Tentar de novo", "Testar conexão", "nomeEVersao()"):
            self.assertIn(pedaco, self.principal)
        busca = self.principal[self.principal.index("private void procurar(Pedido p)"):]
        self.assertLess(busca.index("adicionar(rotulos, urls, CASA"), busca.index("adicionar(rotulos, urls, FORA"))  # Em casa primeiro
        self.assertIn("testarEmOrdem(r, u, ClientePc.LIMITE_TESTE_MS, true)", busca)  # Abre o primeiro que responder
        self.assertIn("LIMITE_TESTE_MS = 2500", self.cliente)
        self.assertIn('"/manifest.json"', self.cliente)  # O teste não pede código nenhum
        self.assertIn("i.getItemId() == 2) procurar(null)", self.principal)  # "Recarregar" testa os endereços de novo
        self.assertIn("Atualizador.aoAbrir(this)", self.principal)

    def test_a_rede_so_roda_em_segundo_plano(self):
        for padrao in (r"new Thread\(\(\) -> \{\s*ClientePc\.Teste\[\] testes = ClientePc\.testarEmOrdem\(",
                       r"new Thread\(\(\) -> \{\s*Resultado r = fazer\(p, url, cookie\);",
                       r'new Thread\(\(\) -> \{\s*ClientePc\.Resposta r = ClientePc\.postar\(url, "/entrar"'):
            self.assertRegex(self.principal, padrao)
        self.assertEqual(len(re.findall(r"new Thread\(", self.principal)), 4)  # Procurar, testar conexão, mandar o pedido e entrar com o código
        self.assertEqual(len(re.findall(r"ClientePc\.postar\(", self.principal)), 3)  # Todas dentro de 'fazer', 'enviarVaga' e 'entrar'
        self.assertNotIn("HttpURLConnection", self.principal)  # A tela nunca abre conexão por conta própria
        self.assertIn("minha == geracao && !isFinishing() && !isDestroyed()", self.principal)  # Resposta atrasada não mexe numa tela que já saiu
        self.assertIn("b == null && tratar(getIntent())", self.principal)  # Recriar a tela (tema escuro) não manda a vaga outra vez

    def test_so_enderecos_de_rede_de_casa_ou_tailscale(self):
        self.assertIn("static boolean redeLocal(", self.enderecos)
        self.assertIn("redeLocal(m.group(1))", self.enderecos)
        self.assertIn("Enderecos.linkValido(u, c)", self.principal)  # O link do QR
        self.assertIn("Enderecos.normalizar(", self.principal)  # O que se digita nos campos
        self.assertIn("a == 100 && b >= 64 && b <= 127", self.enderecos)  # 100.64.0.0/10: a faixa do Tailscale
        self.assertIn("String[] p = h.split(\"\\\\.\", -1);", self.enderecos)  # Quatro números de verdade: 10.0.site.com não passa

    def test_limites_e_nomes_iguais_aos_do_pc(self):
        self.assertEqual(int(re.search(r"MAX_TEXTO = ([\d_]+)", self.cliente).group(1).replace("_", "")), servidor.MAX_TEXTO)
        self.assertEqual(re.search(r'CABECALHO = "([^"]+)"', self.cliente).group(1), servidor.CABECALHO)
        self.assertIn("ClientePc.cortar(", self.principal)  # Texto grande é cortado, nunca quebra o envio
        self.assertIn("mandei só as primeiras 20 mil letras", self.principal)  # E a pessoa é avisada
        self.assertIn("MAX_FOTOS = 5", self.principal)
        self.assertIn("LADO_MAX = 1600", self.fotos)  # A foto vai até 1600 px, como a página faz
        origem = _ler(os.path.dirname(servidor.__file__), "servidor_mobile.py")
        usadas = set(re.findall(r'"(/(?:entrar|vaga|parar|retomar|manifest\.json))"', self.principal + self.cliente))
        self.assertEqual(usadas, {"/entrar", "/vaga", "/parar", "/retomar", "/manifest.json"})
        for rota in usadas:
            self.assertIn(f'"{rota}"', origem)  # Só usa rotas que o PC já tem

    def test_seguranca(self):
        todas = "\n".join(_java(n) for n in os.listdir(FONTES) if n.endswith(".java"))
        self.assertIsNone(re.search(r"\bLog\.[a-z]\(|System\.out|printStackTrace", todas))  # Nada de log: o código e o cookie nunca vão para lá
        self.assertNotIn("addJavascriptInterface", todas)  # A página não ganha ponte nenhuma para dentro do app
        self.assertIn('"content".equals(uri.getScheme())', self.fotos)  # Só imagem entregue por outro app, nunca um file:// do próprio app
        self.assertIn("setAllowFileAccess(false)", self.principal)
        self.assertIn("X-AutoCandidato", self.cliente)
        # O código digitado vai direto para o PC e não fica guardado em lugar nenhum
        entrar = self.principal[self.principal.index("private void entrar("):self.principal.index("private void entrou(")]
        self.assertNotIn("putString", entrar)
        self.assertNotIn("SESSOES", entrar)

    def test_link_de_fora_abre_no_navegador(self):
        cliente_web = self.principal[self.principal.index("shouldOverrideUrlLoading"):self.principal.index("onReceivedError")]
        self.assertIn('Enderecos.doMesmoPc(alvo, prefs.getString("url_casa", ""), prefs.getString("url_fora", ""))', cliente_web)
        self.assertIn("r.isForMainFrame() && Enderecos.abreNoNavegador(alvo)", cliente_web)
        self.assertIn("return true;", cliente_web)  # O que não é do PC nunca carrega dentro do app
        self.assertIn("new Intent(Intent.ACTION_VIEW, Uri.parse(alvo))", self.principal)
        self.assertIn("https?://", self.enderecos)  # Só http e https


class TestApk(unittest.TestCase):
    APK = os.path.join(ANDROID, "AutoCandidato.apk")

    def test_o_apk_existe_e_e_maior_que_o_da_5053(self):
        self.assertTrue(os.path.exists(self.APK))
        self.assertGreater(os.path.getsize(self.APK), 20957)  # O da 5.0.53 tinha 20.957 bytes
        self.assertTrue(zipfile.is_zipfile(self.APK))
        with zipfile.ZipFile(self.APK) as z:
            self.assertIsNone(z.testzip())
            nomes = z.namelist()
            dex = z.read("classes.dex")
        for obrigatorio in ("AndroidManifest.xml", "classes.dex", "resources.arsc"):
            self.assertIn(obrigatorio, nomes)
        self.assertTrue(any(n.endswith("shortcuts.xml") for n in nomes))
        # O APK foi montado com o código de agora (se mexer no código, monte de novo com android/compilar.sh)
        for pedaco in ("br.autocandidato.celular.PARAR_TUDO", "url_casa", "url_fora", "Tentar de novo", "Endereços do PC", "/manifest.json",
                       "X-AutoCandidato", "data:image/jpeg;base64,", "shouldOverrideUrlLoading", "mandei só as primeiras 20 mil letras"):
            self.assertTrue(pedaco.encode("utf-8") in dex, f"o APK não tem '{pedaco}': monte de novo com android/compilar.sh")

    def test_conferido_com_as_ferramentas_do_android(self):
        aapt2 = _ferramenta("sdk", "build-tools", "*", "aapt2.exe") or _ferramenta("sdk", "build-tools", "*", "aapt2")
        apksigner = _ferramenta("sdk", "build-tools", "*", "apksigner.bat") or _ferramenta("sdk", "build-tools", "*", "apksigner")
        jdk = _ferramenta("jdk", "*")
        if not (aapt2 and apksigner and jdk):
            self.skipTest("sem as ferramentas do Android ao lado da pasta dev")
        emblema = subprocess.run([aapt2, "dump", "badging", self.APK], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(emblema.returncode, 0, emblema.stderr)
        self.assertIn("versionCode='5064'", emblema.stdout)
        self.assertIn("versionName='5.0.64'", emblema.stdout)
        self.assertIn("sdkVersion:'29'", emblema.stdout)
        self.assertIn("application-label:'AutoCandidato'", emblema.stdout)
        arvore = subprocess.run([aapt2, "dump", "xmltree", "--file", "AndroidManifest.xml", self.APK], capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=120)
        for pedaco in ("android.intent.action.SEND", "android.intent.action.SEND_MULTIPLE", "text/plain", "image/*", "android.app.shortcuts"):
            self.assertIn(pedaco, arvore.stdout)
        ambiente = dict(os.environ, JAVA_HOME=jdk)
        verifica = subprocess.run([apksigner, "verify", "--verbose", self.APK], capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=120, env=ambiente)
        self.assertEqual(verifica.returncode, 0, verifica.stdout + verifica.stderr)
        self.assertIn("Verifies", verifica.stdout)


class TestLogicaEmJava(unittest.TestCase):
    """A lógica sem Android (endereços, JSON, limite de texto, links) e a conversa com a página do PC de verdade, ligada aqui no próprio computador."""

    def setUp(self):
        self.javac = _ferramenta("jdk", "*", "bin", "javac.exe") or _ferramenta("jdk", "*", "bin", "javac")
        self.java = _ferramenta("jdk", "*", "bin", "java.exe") or _ferramenta("jdk", "*", "bin", "java")
        if not (self.javac and self.java):
            self.skipTest("sem o JDK da pasta de ferramentas")
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.lidas, self.paradas, self.retomadas = [], [], []

        def processar(texto, imagem_b64, mime_type):
            self.lidas.append((texto, imagem_b64, mime_type))
            return [{"cargo": "Analista de TI", "empresa": "Empresa Exemplo", "decisao": "Enviada", "motivo": "Currículo enviado por e-mail."}]

        def parar(horas):
            self.paradas.append(horas)
            return datetime(2026, 12, 28, 20, 15)

        controle = {"estado": lambda: ["App aberto."], "parar": parar, "retomar": lambda: self.retomadas.append(True), "pausada": lambda: False}
        self.endereco, self.codigo = servidor.ligar(processar=processar, ip="127.0.0.1", porta=0, controle=controle)
        self.addCleanup(servidor.desligar)

    def test_a_conversa_com_a_pagina_do_pc(self):
        saida = tempfile.mkdtemp(prefix="ac_java_")
        self.addCleanup(shutil.rmtree, saida, True)
        with socket.socket() as s:  # Uma porta que ninguém usa: o app tem que entender "recusou"
            s.bind(("127.0.0.1", 0))
            fechada = s.getsockname()[1]
        fontes = [os.path.join(FONTES, "Enderecos.java"), os.path.join(FONTES, "ClientePc.java"),
                  os.path.join(ANDROID, "teste", "br", "autocandidato", "celular", "TesteLogica.java")]
        compilou = subprocess.run([self.javac, "-encoding", "UTF-8", "-source", "8", "-target", "8", "-Xlint:-options", "-d", saida, *fontes],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(compilou.returncode, 0, compilou.stdout + compilou.stderr)
        rodou = subprocess.run([self.java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", saida, "br.autocandidato.celular.TesteLogica",
                                self.endereco, self.codigo, f"http://127.0.0.1:{fechada}"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(rodou.returncode, 0, rodou.stdout + rodou.stderr)
        self.assertRegex(rodou.stdout, r"OK \d+")
        # O que o PC recebeu do app: o texto sem estragar nada, a foto e o texto grande já cortado
        self.assertEqual(self.lidas, [
            ('Vaga: Analista de TI "júnior"\nSalário: R$ 3.000 — 😀 \\ fim', None, None),
            ("", "AQIDBAU=", "image/jpeg"),
            ("b" * servidor.MAX_TEXTO, None, None),
        ])
        self.assertEqual(self.paradas, [12])
        self.assertEqual(self.retomadas, [True])


if __name__ == "__main__":
    unittest.main()
