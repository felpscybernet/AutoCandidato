"""Lote 5.0.53: a página do celular acha o endereço de casa mesmo com VPN ligada (a ProtonVPN tomava a rota da internet) e mostra o endereço de fora
de casa pelo Tailscale. Tudo local: as placas de rede são falsas, e nos testes a página só escuta no próprio PC."""
import http.client
import os
import unittest
from unittest import mock

from apoio import AmbienteDeTeste
from test_servidor_mobile import _Pagina

import modules.config_manager as config_mgr
import modules.servidor_mobile as servidor

LAN = ("192.168.100.2", "255.255.255.0", "192.168.100.1", "Realtek PCIe GbE Family Controller")
PROTON = ("10.2.0.2", "255.255.255.255", "0.0.0.0", "WireGuard Tunnel")
WSL = ("172.28.64.1", "255.255.240.0", "0.0.0.0", "Hyper-V Virtual Ethernet Adapter")
TAILSCALE = ("100.101.102.103", "255.255.255.255", "0.0.0.0", "Tailscale Tunnel")


class TestEnderecoComVpn(unittest.TestCase):
    def test_vpn_tomando_a_rota_nao_engana(self):
        self.assertEqual(servidor._escolher_ip([PROTON, LAN, WSL, TAILSCALE], "10.2.0.2"), "192.168.100.2")

    def test_so_vpn_ou_rede_virtual_nao_e_rede_de_casa(self):
        self.assertIsNone(servidor._escolher_ip([PROTON, WSL, TAILSCALE], "10.2.0.2"))

    def test_duas_placas_boas_vale_a_da_internet_e_depois_a_faixa(self):
        wifi = ("10.0.0.5", "255.255.255.0", "10.0.0.1", "Intel Wi-Fi 6")
        self.assertEqual(servidor._escolher_ip([LAN, wifi], "10.0.0.5"), "10.0.0.5")  # A que o Windows já usa para a internet
        self.assertEqual(servidor._escolher_ip([wifi, LAN], None), "192.168.100.2")  # Sem rota: 192.168 vem antes de 10

    def test_nome_de_vpn_so_desempata(self):
        vpn_com_roteador = ("192.168.50.2", "255.255.255.0", "192.168.50.1", "Corporate VPN Adapter")
        self.assertEqual(servidor._escolher_ip([vpn_com_roteador, LAN], "192.168.50.2"), "192.168.100.2")
        self.assertEqual(servidor._escolher_ip([vpn_com_roteador], None), "192.168.50.2")  # Sozinha, ainda serve

    def test_ip_da_rede_usa_as_placas_e_so_sem_elas_cai_na_rota(self):
        with mock.patch.object(servidor, "_ip_da_rota", return_value="10.2.0.2"):
            with mock.patch.object(servidor, "_placas", return_value=[PROTON, LAN]):
                self.assertEqual(servidor.ip_da_rede(), "192.168.100.2")
            with mock.patch.object(servidor, "_placas", return_value=[]):  # Sem como ler as placas: o jeito antigo
                self.assertEqual(servidor.ip_da_rede(), "10.2.0.2")
        with mock.patch.object(servidor, "_ip_da_rota", return_value="8.8.8.8"), mock.patch.object(servidor, "_placas", return_value=[]):
            self.assertIsNone(servidor.ip_da_rede())

    @unittest.skipUnless(os.name == "nt", "a leitura das placas é do Windows")
    def test_leitura_real_das_placas_do_windows(self):
        placas = servidor._placas()
        for ip, mascara, saida, nome in placas:  # Só endereços IPv4 de verdade, com máscara e nome
            self.assertEqual(len(ip.split(".")), 4, ip)
            self.assertEqual(len(mascara.split(".")), 4, mascara)
            self.assertIsInstance(nome, str)
        resposta = servidor.ip_da_rede()
        self.assertTrue(resposta is None or servidor._de_casa(resposta), resposta)


class TestTailscale(_Pagina):
    def test_ip_do_tailscale_vem_das_placas(self):
        with mock.patch.object(servidor, "_placas", return_value=[LAN, PROTON, TAILSCALE]):
            self.assertEqual(servidor.ip_tailscale(), "100.101.102.103")
        with mock.patch.object(servidor, "_placas", return_value=[LAN, PROTON]):
            self.assertIsNone(servidor.ip_tailscale())

    def test_acesso_de_fora_em_tres_estados_e_o_qr_de_cada_um(self):
        with mock.patch.object(servidor, "_placas", return_value=[LAN]):
            self.assertEqual(servidor.acesso_de_fora(), ("sem_tailscale", ""))
        with mock.patch.object(servidor, "_placas", return_value=[LAN, TAILSCALE]):
            with mock.patch.object(servidor, "_tailscale_ligado", return_value=False):
                self.assertEqual(servidor.acesso_de_fora(), ("opcao_desligada", ""))
                self.assertEqual(servidor.link_de_pareamento(de_fora=True), "")
            with mock.patch.object(servidor, "_tailscale_ligado", return_value=True):
                situacao, fora = servidor.acesso_de_fora()
                self.assertEqual((situacao, fora), ("pronto", f"http://100.101.102.103:{self.porta}"))
                self.assertEqual(servidor.link_de_pareamento(de_fora=True), f"{fora}/parear?c={self.codigo}")
        self.assertEqual(servidor.link_de_pareamento(), f"{self.endereco}/parear?c={self.codigo}")  # O de casa não mudou
        self.assertTrue(servidor.qr_png(servidor.link_de_pareamento(de_fora=False)).startswith(b"\x89PNG"))

    def test_pagina_desligada_nao_tem_endereco_de_fora(self):
        with mock.patch.object(servidor, "_placas", return_value=[LAN, TAILSCALE]), mock.patch.object(servidor, "_tailscale_ligado", return_value=True):
            servidor.desligar()
            self.assertEqual(servidor.acesso_de_fora(), ("pronto", ""))
            self.assertEqual(servidor.link_de_pareamento(de_fora=True), "")

    def test_quem_abre_pelo_endereco_do_tailscale_recebe_o_link_do_app_com_ele(self):
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        conexao.request("GET", f"/parear?c={self.codigo}", headers={"Host": f"100.101.102.103:{self.porta}"})
        pagina = conexao.getresponse().read().decode("utf-8")
        conexao.close()
        self.assertIn(f"autocandidato://parear?u=http://100.101.102.103:{self.porta}&c={self.codigo}", pagina)


class TestRenovar(_Pagina):
    def test_mesmo_endereco_nao_mexe(self):
        with mock.patch.object(servidor, "ip_da_rede", return_value="127.0.0.1"):
            self.assertFalse(servidor.renovar())
        self.assertEqual(servidor.endereco(), self.endereco)

    def test_sem_rede_nao_derruba_a_pagina(self):
        with mock.patch.object(servidor, "ip_da_rede", return_value=None):
            self.assertFalse(servidor.renovar())
        self.assertTrue(servidor.ligada())

    def test_rede_nova_liga_de_novo_na_mesma_porta_com_o_mesmo_codigo(self):
        with mock.patch.object(servidor, "ip_da_rede", return_value="127.0.0.2"):
            self.assertTrue(servidor.renovar())
        self.assertEqual(servidor.endereco(), f"http://127.0.0.2:{self.porta}")
        self.assertEqual(servidor.codigo(), self.codigo)
        conexao = http.client.HTTPConnection("127.0.0.2", self.porta, timeout=10)  # E a página responde no endereço novo
        conexao.request("GET", "/manifest.json")
        self.assertEqual(conexao.getresponse().status, 200)
        conexao.close()


class TestJanela(unittest.TestCase):
    def setUp(self):
        import tkinter
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        self.addCleanup(servidor.desligar)
        self.root = tkinter.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        abrir_de_verdade = servidor._abrir_servidor  # Com o Tailscale ligado a página escutaria em todas as placas: nos testes, só no próprio PC
        patch = mock.patch.object(servidor, "_abrir_servidor", side_effect=lambda ip, porta: abrir_de_verdade("127.0.0.1", 0))
        patch.start()
        self.addCleanup(patch.stop)

    def test_sem_tailscale_a_janela_manda_instalar(self):
        import modules.central_gui as central_gui
        with mock.patch.object(servidor, "_placas", return_value=[LAN]):
            refs = central_gui.abrir_pagina_do_celular(self.root)
        self.assertIn("instale o Tailscale", refs["fora_de_casa"].cget("text"))

    def test_ligar_o_acesso_de_fora_mostra_o_endereco_do_tailscale_e_o_qr_dele(self):
        import modules.central_gui as central_gui
        estado = {"ligado": False}
        with mock.patch.object(servidor, "_placas", return_value=[LAN, TAILSCALE]), \
                mock.patch.object(servidor, "_tailscale_ligado", side_effect=lambda: estado["ligado"]), \
                mock.patch.object(config_mgr, "definir_valor", side_effect=lambda chave, valor: estado.update(ligado=valor)) as definir:
            refs = central_gui.abrir_pagina_do_celular(self.root)
            refs["alternar"]()  # Liga a página
            self.assertIn("Falta ligar o acesso de fora", refs["fora_de_casa"].cget("text"))
            refs["ligar_fora"]()
            definir.assert_any_call("celular_pela_internet_tailscale", True)
            definir.assert_any_call("celular_na_rede_ativo", True)  # Sem a página de pé o acesso de fora não serve: ela passa a abrir junto com o app
            self.assertEqual(refs["junto"].get(), 1)
            texto = refs["fora_de_casa"].cget("text")
            self.assertIn(f"http://100.101.102.103:{servidor._estado['servidor'].server_address[1]}", texto)
            self.assertEqual(refs["escolha_qr"].get(), central_gui.DE_FORA)  # O QR já é o de fora de casa
            self.assertTrue(servidor.ligada())

    def test_caixinha_ligar_junto_com_o_app_grava_a_opcao(self):
        import modules.central_gui as central_gui
        with mock.patch.object(servidor, "_placas", return_value=[LAN]), mock.patch.object(config_mgr, "definir_valor") as definir:
            refs = central_gui.abrir_pagina_do_celular(self.root)
            self.assertEqual(refs["junto"].get(), 0)  # A configuração de teste vem desligada
            refs["junto"].toggle()
            definir.assert_called_with("celular_na_rede_ativo", True)
            refs["junto"].toggle()
            definir.assert_called_with("celular_na_rede_ativo", False)
        with mock.patch.object(servidor, "_placas", return_value=[LAN]), mock.patch.object(config_mgr, "get_config", return_value={"celular_na_rede_ativo": True}):
            self.assertEqual(central_gui.abrir_pagina_do_celular(self.root)["junto"].get(), 1)  # Já ligada na configuração: a caixinha vem marcada


SCRIPT_DA_ABERTURA = r'''
import os, sys, time
codigo = sys.argv[1]
sys.path[:0] = [codigo, os.path.join(codigo, "tests")]
import customtkinter as ctk
from apoio import AmbienteDeTeste
import main_app
import modules.config_manager as config_mgr
import modules.novas_funcoes_gui as nf

ambiente = AmbienteDeTeste()
root = ctk.CTk()
root.withdraw()
try:
    main_app.construir_interface(root)
    todas = {chave for _, campos in config_mgr.SECOES_CONFIG for chave, _, _, _ in campos}
    assert nf._refs.get("rolagem") is None and not nf._refs.get("pronta"), "a lista das Novas funções não devia estar montada na abertura"
    assert len(config_mgr._config_entries_ref) < len(todas), (len(config_mgr._config_entries_ref), len(todas))
    main_app.abrir_configuracao("Vagas")  # Abrir uma aba monta só ela, na hora
    do_vagas = {chave for secao, campos in config_mgr.SECOES_CONFIG if secao in config_mgr.ABAS_CONFIG["Vagas"] for chave, _, _, _ in campos}
    assert do_vagas <= set(config_mgr._config_entries_ref), do_vagas - set(config_mgr._config_entries_ref)
    fim = time.time() + 150  # O resto chega aos poucos, sem ninguém pedir
    while time.time() < fim and (not nf._refs.get("pronta") or set(config_mgr._config_entries_ref) != todas):
        root.update()
        time.sleep(0.01)
    assert nf._refs.get("pronta"), "a lista das Novas funções não terminou de montar"
    assert set(config_mgr._config_entries_ref) == todas, todas - set(config_mgr._config_entries_ref)
    assert len(nf._refs["linhas"]) > 50, len(nf._refs["linhas"])  # Todas as funções, sem repetir
    nf.filtrar("trei")  # Com tudo pronto, a lupa responde e a lista volta inteira ao limpar
    assert "Treino técnico de TI" in " ".join(l["titulo"] for l in nf._refs["linhas"] if l["item"].winfo_manager())
    nf.filtrar("")
    assert all(l["item"].winfo_manager() for l in nf._refs["linhas"])
    print("TUDO_CERTO")
finally:
    root.destroy()
    ambiente.encerrar()
'''


class TestAbertura(unittest.TestCase):
    def test_a_abertura_deixa_o_pesado_para_depois_e_nada_se_perde(self):
        """As Configurações e a aba Novas funções são montadas aos poucos depois que o app abre: no fim, todos os campos e todas as funções estão lá."""
        import subprocess
        import sys
        import tempfile
        codigo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as pasta:
            script = os.path.join(pasta, "abertura.py")
            with open(script, "w", encoding="utf-8") as f:
                f.write(SCRIPT_DA_ABERTURA)
            feito = subprocess.run([sys.executable, "-X", "utf8", "-W", "ignore", script, codigo], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=300, cwd=pasta)
        self.assertIn("TUDO_CERTO", feito.stdout, feito.stdout[-1500:] + feito.stderr[-2500:])


class TestAppAndroid(unittest.TestCase):
    """O app do celular se atualiza: o código-fonte e o manifesto têm o que o Android exige (compilado e conferido com o aapt2)."""
    PASTA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "android")

    def ler(self, *partes):
        with open(os.path.join(self.PASTA, *partes), encoding="utf-8") as f:
            return f.read()

    def test_manifesto_pede_para_instalar_e_registra_o_receptor_fechado(self):
        manifesto = self.ler("AndroidManifest.xml")
        self.assertIn("android.permission.REQUEST_INSTALL_PACKAGES", manifesto)
        self.assertIn('<receiver android:name=".InstalacaoReceiver" android:exported="false" />', manifesto)
        self.assertIn('android:versionCode="5064"', manifesto)

    def test_o_atualizador_confere_o_hash_e_so_o_app_de_teste_troca_o_endereco(self):
        fonte = self.ler("src", "br", "autocandidato", "celular", "Atualizador.java")
        self.assertIn("felpscybernet/AutoCandidato/releases/latest", fonte)
        self.assertIn("SHA-256", fonte)
        self.assertIn("FLAG_DEBUGGABLE", fonte)  # O endereço da busca só muda no app depurável (o de teste)
        self.assertIn("abandon()", fonte)  # Arquivo que não bate com o do GitHub é descartado
        principal = self.ler("src", "br", "autocandidato", "celular", "MainActivity.java")
        self.assertIn("Atualizador.aoAbrir(this)", principal)
        self.assertIn("Procurar atualização do app", principal)
        self.assertIn("Tailscale", principal)  # O erro de conexão fala do Tailscale para fora de casa

    def test_o_apk_do_pc_e_o_novo(self):
        self.assertTrue(os.path.getsize(os.path.join(self.PASTA, "AutoCandidato.apk")) > 18000)  # O de 5.0.48 tinha 16.862 bytes: o novo tem o atualizador


if __name__ == "__main__":
    unittest.main()
