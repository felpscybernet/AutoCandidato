"""Laboratórios guiados (homelab): os 12 roteiros (estrutura, texto, comandos sem perigo e sem ferramenta de ataque), o progresso no banco do
app, os textos de README e de entrevista (só com o que foi marcado), os scripts em Python do laboratório 11 rodando de mentira numa pasta
temporária, a janela escondida e o adaptador do celular. Tudo local: sem internet, sem IA e sem executar nenhum comando dos roteiros, e nenhuma
janela aparece na tela."""
import ast
import builtins
import collections
import contextlib
import importlib
import inspect
import io
import ipaddress
import os
import pathlib
import re
import sqlite3
import tempfile
import time
import tkinter
import unittest
from datetime import date
from unittest import mock
from urllib.parse import urlsplit

import customtkinter as ctk
from apoio import AmbienteDeTeste

import modules.candidaturas as cand_db
import modules.celular_laboratorios as celular_lab
import modules.celular_telas as t
import modules.laboratorios_ti as lab_ti
import modules.laboratorios_ti_gui as lab_gui

LABS = lab_ti.LABORATORIOS
PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
ARQUIVOS = {nome: os.path.join(PASTA_DOS_MODULOS, nome + ".py") for nome in ("laboratorios_ti", "laboratorios_ti_gui", "celular_laboratorios")}

# Nada de apagar, formatar, desligar o computador nem baixar-e-executar nos blocos de comando; o app só mostra e copia, mas quem cola o bloco
# na máquina virtual (ou no PowerShell) não pode levar um comando que estraga alguma coisa.
COMANDOS_PERIGOSOS = {
    "apaga arquivos (rm)": re.compile(r"(^|[\s;&|(`])rm(\s|$)", re.M),
    "formata ou mexe em disco": re.compile(r"\b(mkfs\w*|mke2fs|wipefs|shred|fdisk|sfdisk|parted|diskpart|cryptsetup|Format-Volume|Clear-Disk|lvremove|"
                                           r"vgremove|pvremove|zpool)\b|\bformat\s+[a-z]:", re.I),
    "grava direto em disco (dd)": re.compile(r"\bdd\s+(if|of)=|of=/dev/|>\s*/dev/(sd|nvme|vd|hd|mapper)"),
    "permissão aberta demais": re.compile(r"chmod\s+(-\w+\s+)*0?777"),
    "desliga ou reinicia (só poweroff, dentro da máquina virtual)": re.compile(r"\b(shutdown|reboot|halt|init\s+0|Restart-Computer|Stop-Computer)\b", re.I),
    "apaga no Windows": re.compile(r"\b(del|erase|rmdir|rd)\s+/|\bRemove-\w+", re.I),
    "bomba de fork": re.compile(r":\(\)\s*\{"),
    "baixa e executa": re.compile(r"\b(curl|wget|iwr|Invoke-WebRequest)\b[^\n]*\|\s*(sudo\s+)?(ba|z)?sh\b|\b(iex|Invoke-Expression)\b", re.I),
    "mexe no firewall, no antivírus ou na política do Windows": re.compile(r"netsh|Set-MpPreference|Add-MpPreference|Disable-NetFirewall|"
                                                                           r"New-NetFirewallRule|Set-ExecutionPolicy", re.I),
    "mexe na senha do root": re.compile(r"\bpasswd\s+root\b|\bchpasswd\b"),
}
# Ferramenta de ataque (ou teste contra sistema dos outros) não entra em nenhum roteiro, nem como menção.
FERRAMENTAS_DE_ATAQUE = re.compile(
    r"\b(nmap|masscan|zmap|hydra|medusa|metasploit|msfconsole|msfvenom|sqlmap|aircrack|airodump|aireplay|hashcat|john|nikto|burp|ettercap|"
    r"arpspoof|bettercap|mimikatz|netcat|ncat|socat|slowloris|hping3?|loic|wpscan|dirb|gobuster|ffuf|crackmapexec|kismet|reaver)\b|\bnc\s+-|"
    r"/dev/tcp/|reverse shell|ddos|exploit|payload|brute.?force|for[cç]a bruta", re.I)
# Só endereços de laboratório (redes privadas, a máquina local) e o DNS público 8.8.8.8, usado como destino de um traceroute e como DNS de
# saída do dnsmasq: o laboratório nunca aponta nada para um endereço de fora.
IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
URL = re.compile(r"https?://[^\s\"')]+")
HOSPEDEIROS_LIBERADOS = {"github.com", "example.com", "localhost"}
MEMINFO = "MemTotal:        2012345 kB\nMemFree:          300000 kB\nMemAvailable:    1536000 kB\nHugePages_Total:       0\nHugepagesize:       2048 kB\n"


def texto_do_roteiro(lab):
    """Tudo que o usuário lê de um laboratório, menos os blocos de comando e os textos que levam [preencha] de propósito."""
    partes = [lab.titulo, lab.objetivo, lab.aviso, *lab.aprender, *lab.precisa, *lab.provar, *lab.commitar]
    for p in lab.passos:
        partes += [p.titulo, p.detalhe, p.acao]
    return "\n".join(partes)


def tudo_do_laboratorio(lab):
    return "\n".join([texto_do_roteiro(lab), lab.repositorio, *lab.ferramentas, lab.situacao, lab.resultado, lab.aprendi, *(p.comando for p in lab.passos)])


def completo(lab, data=""):
    return lab_ti.progresso(lab, {p.id for p in lab.passos}, data)


class TestConteudo(unittest.TestCase):
    def test_sao_12_laboratorios_com_ids_e_repositorios_diferentes(self):
        self.assertEqual(len(LABS), 12)
        ids = [lab.id for lab in LABS]
        self.assertEqual(len(set(ids)), 12)
        for lab_id in ids:
            self.assertRegex(lab_id, r"^[a-z0-9_]{2,20}$")  # O id viaja como dado de botão no celular (a ação só aceita a-z, 0-9 e _)
        repositorios = [lab.repositorio for lab in LABS]
        self.assertEqual(len(set(repositorios)), 12)
        for nome in repositorios:
            self.assertRegex(nome, r"^[a-z0-9-]+$")

    def test_cada_laboratorio_tem_todos_os_campos(self):
        for lab in LABS:
            with self.subTest(lab=lab.id):
                for campo in ("titulo", "tempo", "area", "aviso", "objetivo", "repositorio", "situacao", "resultado", "aprendi"):
                    self.assertTrue(getattr(lab, campo).strip(), campo)
                self.assertIn(lab.nivel, (lab_ti.INICIANTE, lab_ti.INTERMEDIARIO))
                self.assertEqual(len(lab.aprender), 3)
                self.assertGreaterEqual(len(lab.precisa), 3)
                self.assertIn(len(lab.provar), (3, 4))
                self.assertGreaterEqual(len(lab.commitar), 3)
                self.assertGreaterEqual(len(lab.ferramentas), 2)
                for lista in (lab.aprender, lab.precisa, lab.provar, lab.commitar, lab.ferramentas):
                    for item in lista:
                        self.assertTrue(item.strip())

    def test_nome_curto_cabe_na_lista_da_janela(self):
        curtos = [lab.curto for lab in LABS]
        self.assertEqual(len(set(curtos)), 12)
        for lab in LABS:
            self.assertTrue(0 < len(lab.curto) <= 24, lab.curto)
            self.assertNotEqual(lab.curto, lab.titulo)
            self.assertLessEqual(max(len(p.titulo) for p in lab.passos), 60, "o título do passo é o texto da caixa de marcar: não quebra linha")

    def test_do_mais_facil_ao_mais_dificil(self):
        ordem = [lab_ti.INICIANTE, lab_ti.INTERMEDIARIO]
        niveis = [ordem.index(lab.nivel) for lab in LABS]
        self.assertEqual(niveis, sorted(niveis))
        self.assertEqual(niveis.count(0), 6)  # Seis para quem está começando e seis intermediários

    def test_de_6_a_10_passos_com_ids_em_sequencia_e_acoes_para_os_textos(self):
        for lab in LABS:
            with self.subTest(lab=lab.id):
                self.assertTrue(6 <= len(lab.passos) <= 10, len(lab.passos))
                self.assertEqual([p.id for p in lab.passos], [f"p{n}" for n in range(1, len(lab.passos) + 1)])
                for p in lab.passos:
                    self.assertTrue(p.titulo.strip() and p.detalhe.strip(), p.id)
                    self.assertLessEqual(len(p.detalhe), 1100, p.id)  # No celular, texto grande demais vira parede
                    self.assertEqual(p.acao, p.acao.strip())
                    if p.acao:
                        self.assertEqual(p.acao, p.acao[0].lower() + p.acao[1:], "a ação é uma frase que entra depois de 'Eu ': começa em minúscula")
                        self.assertFalse(p.acao.endswith("."), p.acao)
                self.assertGreaterEqual(sum(1 for p in lab.passos if p.acao), 4, "poucos passos contam como feito nos textos")
                self.assertEqual(len({p.titulo for p in lab.passos}), len(lab.passos))

    def test_o_roteiro_nao_tem_preencha_perdido_e_os_textos_prontos_tem(self):
        for lab in LABS:
            with self.subTest(lab=lab.id):
                self.assertNotIn("[preencha", texto_do_roteiro(lab))
                self.assertNotIn("[preencha", lab.situacao)  # A situação é o motivo do laboratório: não depende de número nenhum
                for texto in (lab.resultado, lab.aprendi):
                    self.assertIn(lab_ti.PREENCHA[:-1], texto)  # Resultado e aprendizado têm [preencha: ...] onde só o usuário sabe
                self.assertTrue(any("[preencha" in f for f in lab.ferramentas), "a versão da ferramenta quem sabe é o usuário")
                self.assertNotIn("[preencha", "\n".join(p.comando for p in lab.passos))

    def test_todo_laboratorio_abre_com_o_aviso_de_seguranca(self):
        for lab in LABS:
            with self.subTest(lab=lab.id):
                self.assertTrue(lab.aviso.startswith("⚠"))
                self.assertIn("nunca no computador de trabalho ou da empresa", lab.aviso)
                if lab.id != "pages":
                    self.assertIn("máquina virtual", lab.aviso)
                    self.assertIn("que são suas", lab.aviso)
        self.assertEqual(sum(1 for lab in LABS if lab.aviso == lab_ti.AVISO_PESSOAL), 1)  # Só o do GitHub Pages (sem máquina virtual) tem aviso próprio
        self.assertIn("conta do GitHub", lab_ti.laboratorio("pages").aviso)

    def test_sem_preco_nem_versao_inventada(self):
        for lab in LABS:
            with self.subTest(lab=lab.id):
                texto = tudo_do_laboratorio(lab)
                self.assertNotRegex(texto, r"R\$|US\$|€|\bpor m[eê]s\b|\bpor ano\b")
                self.assertNotRegex(texto, r"\b(Ubuntu|VirtualBox|Wireshark|Samba|Prometheus|dnsmasq|fail2ban|OpenSSH)\s+v?\d")

    def test_comandos_so_com_ascii_sem_tab_e_sem_modelo_a_trocar(self):
        for lab in LABS:
            for p in lab.passos:
                with self.subTest(lab=lab.id, passo=p.id):
                    self.assertEqual(p.comando, p.comando.strip())
                    self.assertNotIn("\t", p.comando)
                    if lab.id != "pages":  # O bloco HTML do GitHub Pages tem acento de propósito
                        self.assertTrue(p.comando.isascii(), [c for c in p.comando if not c.isascii()])
                        self.assertNotRegex(p.comando, r"<[A-Za-z_-]+>", "texto <assim> para trocar não cola direito: use um valor de exemplo")
                    self.assertNotIn("\u00a0", p.comando)
                    self.assertNotRegex(p.comando, r"[“”‘’]", "aspas curvas quebram o comando")

    def test_nenhum_comando_perigoso(self):
        for lab in LABS:
            for p in lab.passos:
                for motivo, padrao in COMANDOS_PERIGOSOS.items():
                    with self.subTest(lab=lab.id, passo=p.id, motivo=motivo):
                        self.assertIsNone(padrao.search(p.comando), padrao.search(p.comando))

    def test_so_um_find_delete_e_ele_so_mexe_na_pasta_das_copias(self):
        achados = [(lab.id, linha) for lab in LABS for p in lab.passos for linha in p.comando.splitlines() if "-delete" in linha]
        self.assertEqual(len(achados), 1, achados)
        self.assertEqual(achados[0][0], "backup")
        self.assertRegex(achados[0][1], r"^find \"\$DESTINO\" -name 'dados_\*\.tar\.gz' -mtime \+7 -delete$")
        self.assertIn('DESTINO="$BASE/copias"', lab_ti.laboratorio("backup").passos[3].comando)

    def test_nenhuma_ferramenta_de_ataque(self):
        for lab in LABS:
            with self.subTest(lab=lab.id):
                achado = FERRAMENTAS_DE_ATAQUE.search(tudo_do_laboratorio(lab))
                self.assertIsNone(achado, achado and achado.group(0))

    def test_so_enderecos_e_sites_do_proprio_laboratorio(self):
        for lab in LABS:
            texto = tudo_do_laboratorio(lab)
            for achado in IP.findall(texto):
                with self.subTest(lab=lab.id, ip=achado):
                    endereco = ipaddress.ip_address(achado)
                    self.assertTrue(endereco.is_private or endereco.is_loopback or achado == "8.8.8.8", achado)
            for url in URL.findall(texto):
                with self.subTest(lab=lab.id, url=url):
                    host = urlsplit(url).hostname or ""
                    liberado = host in HOSPEDEIROS_LIBERADOS or host.endswith(".github.io") or bool(IP.fullmatch(host))
                    self.assertTrue(liberado, url)
                    if IP.fullmatch(host):
                        self.assertTrue(ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback, url)

    def test_o_servidor_do_laboratorio_usa_sempre_o_usuario_aluno(self):
        for lab in LABS:
            for p in lab.passos:
                with self.subTest(lab=lab.id, passo=p.id):
                    self.assertNotRegex(p.comando, r"\b(ssh|scp)\s+[^\n-]*\w+@")  # ssh -l aluno ...: sem 'usuario@host' (que parece e-mail para a faxina do app)
                    self.assertNotRegex(p.comando, r"\bsudo\s+(su|-i|-s)\b")  # Trabalha como usuário comum, com sudo só no que precisa

    def test_roteiros_se_apoiam_so_em_laboratorios_anteriores(self):
        for posicao, lab in enumerate(LABS, 1):
            for m in re.finditer(r"laborat[óo]rio (\d+)", "\n".join([*lab.precisa, *(p.detalhe for p in lab.passos)])):
                with self.subTest(lab=lab.id, citado=m.group(0)):
                    self.assertTrue(1 <= int(m.group(1)) <= 12)
            for m in re.finditer(r"laborat[óo]rio (\d+)", "\n".join(lab.precisa)):
                self.assertLess(int(m.group(1)), posicao, f"{lab.id} exige o laboratório {m.group(1)}, que vem depois")

    def test_ids_desconhecidos_levantam_erro(self):
        vm = lab_ti.laboratorio("vm")
        self.assertIs(lab_ti.laboratorio("vm"), vm)
        self.assertEqual(lab_ti.passo(vm, "p2").id, "p2")
        for estranho in ("", "VM", "nao_existe", None, 5, ["vm"], "vm ", "p1"):
            with self.subTest(lab=estranho):
                with self.assertRaises(ValueError):
                    lab_ti.laboratorio(estranho)
        for estranho in ("", "p0", "p99", "P1", "concluido", None, 1, ("p1",)):
            with self.subTest(passo=estranho):
                with self.assertRaises(ValueError):
                    lab_ti.passo(vm, estranho)


class TestProgresso(unittest.TestCase):
    def setUp(self):
        self.amb = AmbienteDeTeste()
        self.addCleanup(self.amb.encerrar)
        self.vm = lab_ti.laboratorio("vm")
        self.ids = [p.id for p in self.vm.passos]
        self.chave_do_dia = "laboratorios_ti:vm:concluido"

    def test_funcao_pura_conta_so_passos_do_laboratorio(self):
        vazio = lab_ti.progresso(self.vm, set())
        self.assertEqual((vazio.feitos, vazio.total, vazio.concluido, vazio.data, vazio.marcados), (0, len(self.ids), False, "", frozenset()))
        parcial = lab_ti.progresso(self.vm, ["p1", "zzz", "p1", "p3", "concluido", "ssh:p2"])
        self.assertEqual((parcial.feitos, parcial.concluido), (2, False))
        self.assertEqual(parcial.marcados, frozenset({"p1", "p3"}))
        for tipo in (set, list, tuple, frozenset):
            self.assertTrue(lab_ti.progresso(self.vm, tipo(self.ids)).concluido, tipo)
        self.assertEqual(lab_ti.progresso(self.vm, self.ids, "2026-12-28").data, "2026-12-28")
        for lixo in ("ontem", "2026-13-40", "28/12/2026", "", None, 5):
            self.assertEqual(lab_ti.progresso(self.vm, self.ids, lixo).data, "", repr(lixo))
        self.assertEqual(lab_ti.progresso(self.vm, self.ids[:-1], "2026-12-28").data, "", "sem concluir, o dia não vale")

    def test_sem_marca_no_banco_esta_tudo_zerado(self):
        todos = lab_ti.estados()
        self.assertEqual(list(todos), [lab.id for lab in LABS])
        self.assertTrue(all(e.feitos == 0 and not e.concluido and e.data == "" for e in todos.values()))
        self.assertEqual(lab_ti.resumo(), (0, 0, sum(len(lab.passos) for lab in LABS)))
        self.assertEqual(cand_db.meta_com_prefixo("laboratorios_ti:"), [])

    def test_marcar_e_desmarcar_grava_no_banco_e_um_laboratorio_nao_mexe_no_outro(self):
        est = lab_ti.marcar("vm", "p2")
        self.assertEqual((est.feitos, est.marcados), (1, frozenset({"p2"})))
        self.assertEqual(cand_db.meta_obter("laboratorios_ti:vm:p2"), "1")
        self.assertEqual(lab_ti.estado("ssh").feitos, 0)
        lab_ti.marcar("ssh", "p2")
        self.assertEqual((lab_ti.estado("vm").feitos, lab_ti.estado("ssh").feitos), (1, 1))
        est = lab_ti.marcar("vm", "p2", False)
        self.assertEqual(est.feitos, 0)
        self.assertEqual(cand_db.meta_obter("laboratorios_ti:vm:p2"), "0")
        self.assertEqual(lab_ti.estado("ssh").marcados, frozenset({"p2"}))
        self.assertEqual(lab_ti.marcar("vm", "p2", True).feitos, 1)
        self.assertEqual(lab_ti.marcar("vm", "p2", True).feitos, 1, "marcar duas vezes não conta duas")

    def test_concluir_guarda_o_dia_e_desmarcar_apaga(self):
        for pid in self.ids[:-1]:
            est = lab_ti.marcar("vm", pid, hoje=date(2026, 12, 20))
        self.assertEqual((est.feitos, est.concluido, est.data), (len(self.ids) - 1, False, ""))
        self.assertIsNone(cand_db.meta_obter(self.chave_do_dia))
        est = lab_ti.marcar("vm", self.ids[-1], hoje=date(2026, 12, 28))
        self.assertEqual((est.feitos, est.total, est.concluido, est.data), (len(self.ids), len(self.ids), True, "2026-12-28"))
        self.assertEqual(cand_db.meta_obter(self.chave_do_dia), "2026-12-28")
        self.assertEqual(lab_ti.resumo()[0], 1)
        est = lab_ti.marcar("vm", self.ids[0], True, hoje=date(2027, 1, 5))
        self.assertEqual(est.data, "2026-12-28", "marcar de novo um passo já feito não troca o dia da conclusão")
        est = lab_ti.marcar("vm", self.ids[2], False)
        self.assertEqual((est.concluido, est.data), (False, ""))
        self.assertEqual(cand_db.meta_obter(self.chave_do_dia), "")
        self.assertEqual(lab_ti.estado("vm").data, "")
        self.assertEqual(lab_ti.resumo()[0], 0)
        est = lab_ti.marcar("vm", self.ids[2], True, hoje=date(2027, 1, 6))
        self.assertEqual((est.concluido, est.data), (True, "2027-01-06"))

    def test_sem_informar_o_dia_vale_o_de_hoje(self):
        antes = date.today().isoformat()
        for pid in self.ids:
            est = lab_ti.marcar("vm", pid)
        self.assertIn(est.data, (antes, date.today().isoformat()))  # (a virada da meia-noite no meio do teste não derruba)

    def test_id_errado_levanta_erro_sem_gravar_nada(self):
        for lab_id, passo_id in (("nao_existe", "p1"), ("vm", "p99"), ("vm", None), (None, "p1"), ("vm", "concluido"), ("", ""), ("vm", 1), ("VM", "p1")):
            with self.subTest(lab=lab_id, passo=passo_id):
                with self.assertRaises(ValueError):
                    lab_ti.marcar(lab_id, passo_id)
        self.assertEqual(cand_db.meta_com_prefixo("laboratorios_ti:"), [])
        with self.assertRaises(ValueError):
            lab_ti.estado("nao_existe")
        with self.assertRaises(ValueError):
            lab_ti.readme_do("nao_existe")
        with self.assertRaises(ValueError):
            lab_ti.entrevista_do("nao_existe")

    def test_lixo_no_banco_nao_conta_como_marca(self):
        for chave, valor in (("vm:p1", "talvez"), ("vm:p2", "1"), ("vm:p99", "1"), ("vm:concluido", "ontem"), ("nao_existe:p1", "1"), ("vm:p3", "")):
            cand_db.meta_salvar("laboratorios_ti:" + chave, valor)
        est = lab_ti.estado("vm")
        self.assertEqual((est.feitos, est.concluido, est.data, est.marcados), (1, False, "", frozenset({"p2"})))
        self.assertEqual(lab_ti.resumo()[1], 1)
        for pid in self.ids:  # Tudo marcado direto no banco, com o dia estragado: concluído sem data, e o próximo marcar acerta o dia
            cand_db.meta_salvar(f"laboratorios_ti:vm:{pid}", "1")
        est = lab_ti.estado("vm")
        self.assertEqual((est.concluido, est.data), (True, ""))
        self.assertEqual(lab_ti.marcar("vm", "p1", True, hoje=date(2026, 12, 28)).data, "2026-12-28")

    def test_resumo_geral_soma_os_12(self):
        for pid in self.ids:
            lab_ti.marcar("vm", pid)
        for pid in ("p1", "p2", "p3"):
            lab_ti.marcar("ssh", pid)
        total = sum(len(lab.passos) for lab in LABS)
        self.assertEqual(lab_ti.resumo(), (1, len(self.ids) + 3, total))

    def test_textos_pelo_banco_usam_so_o_que_foi_marcado(self):
        acoes = [p for p in self.vm.passos if p.acao]
        lab_ti.marcar("vm", acoes[0].id)
        readme, entrevista = lab_ti.readme_do("vm"), lab_ti.entrevista_do("vm")
        self.assertIn(acoes[0].acao[0].upper() + acoes[0].acao[1:], readme)
        self.assertIn(f"Eu {acoes[0].acao}.", entrevista)
        for outra in acoes[1:]:
            self.assertNotIn(outra.acao, readme)
            self.assertNotIn(outra.acao, entrevista)
        self.assertNotIn("Concluí", readme + entrevista)
        for pid in self.ids:
            lab_ti.marcar("vm", pid, hoje=date(2026, 12, 28))
        self.assertIn("Concluí este laboratório em 28/12/2026.", lab_ti.readme_do("vm"))
        self.assertIn("Concluí em 28/12.", lab_ti.entrevista_do("vm"))


class TestTextos(unittest.TestCase):
    def test_sem_nada_marcado_os_textos_nao_afirmam_nada(self):
        for lab in LABS:
            est = lab_ti.progresso(lab, set())
            readme, entrevista = lab_ti.texto_readme(lab, est), lab_ti.texto_entrevista(lab, est)
            with self.subTest(lab=lab.id):
                self.assertIn(f"Em andamento: 0 de {len(lab.passos)} passos feitos.", readme)
                self.assertIn(f"Em andamento (0 de {len(lab.passos)} passos)", entrevista)
                for texto in (readme, entrevista):
                    self.assertNotIn("Concluí", texto)
                    self.assertIn("[preencha", texto)
                    self.assertIn(lab.titulo, texto)
                    for p in lab.passos:
                        if p.acao:
                            self.assertNotIn(p.acao, texto)
                            self.assertNotIn(p.acao[0].upper() + p.acao[1:], texto)
                self.assertNotIn(lab.resultado, entrevista)
                self.assertNotIn(lab.aprendi, entrevista)
                self.assertNotIn(lab.situacao, readme)  # No README quem conta é o usuário; a situação é frase de entrevista

    def test_so_os_passos_marcados_entram(self):
        for lab in LABS:
            for p in (p for p in lab.passos if p.acao):
                est = lab_ti.progresso(lab, {p.id})
                readme, entrevista = lab_ti.texto_readme(lab, est), lab_ti.texto_entrevista(lab, est)
                with self.subTest(lab=lab.id, passo=p.id):
                    self.assertIn("- " + p.acao[0].upper() + p.acao[1:], readme)
                    self.assertIn(f"O que fiz: Eu {p.acao}.\n", entrevista)
                    for outro in lab.passos:
                        if outro.acao and outro.id != p.id:
                            self.assertNotIn(outro.acao, readme)
                            self.assertNotIn(outro.acao, entrevista)
                    self.assertNotIn("Concluí", readme + entrevista)

    def test_marcar_so_passo_sem_acao_nao_inventa_o_que_fazer(self):
        for lab in LABS:
            sem_acao = [p for p in lab.passos if not p.acao]
            if not sem_acao:
                continue
            est = lab_ti.progresso(lab, {sem_acao[0].id})
            with self.subTest(lab=lab.id):
                self.assertIn(f"{lab_ti.PREENCHA} Escreva em poucas linhas o que você fez.", lab_ti.texto_readme(lab, est))
                self.assertIn(f"O que fiz: {lab_ti.PREENCHA} Diga o que você fez", lab_ti.texto_entrevista(lab, est))

    def test_laboratorio_concluido_diz_quando_e_conta_o_resultado(self):
        for lab in LABS:
            est = completo(lab, "2026-12-28")
            readme, entrevista = lab_ti.texto_readme(lab, est), lab_ti.texto_entrevista(lab, est)
            with self.subTest(lab=lab.id):
                self.assertIn("Concluí este laboratório em 28/12/2026.", readme)
                self.assertIn("Concluí em 28/12.", entrevista)
                self.assertNotIn("Em andamento", readme + entrevista)
                for p in (p for p in lab.passos if p.acao):
                    self.assertIn("- " + p.acao[0].upper() + p.acao[1:], readme)
                    self.assertIn(p.acao, entrevista)
                self.assertIn(lab.situacao, entrevista)
                self.assertIn(lab.resultado, entrevista)
                self.assertIn(lab.aprendi, entrevista)
                self.assertIn("[preencha", readme)  # Mesmo concluído: problemas, aprendizado e próximos passos só o usuário sabe
                self.assertIn("[preencha", entrevista)

    def test_concluido_sem_dia_valido_nao_inventa_a_data(self):
        vm = lab_ti.laboratorio("vm")
        est = completo(vm, "ontem")
        self.assertIn("Concluí este laboratório.", lab_ti.texto_readme(vm, est))
        self.assertIn("Concluí.", lab_ti.texto_entrevista(vm, est))
        parcial = lab_ti.progresso(vm, {"p1"}, "2026-12-28")
        self.assertNotIn("28/12", lab_ti.texto_readme(vm, parcial) + lab_ti.texto_entrevista(vm, parcial))

    def test_estrutura_do_readme_e_da_entrevista(self):
        vm = lab_ti.laboratorio("vm")
        readme = lab_ti.texto_readme(vm, completo(vm, "2026-12-28"))
        secoes = ["# Laboratório: " + vm.titulo, "## Situação", "## O que eu usei", "## O que eu fiz", "## Como provar que funciona",
                  "## Problemas que apareceram e como resolvi", "## O que aprendi", "## Próximos passos"]
        posicoes = [readme.index(s) for s in secoes]
        self.assertEqual(posicoes, sorted(posicoes))
        self.assertTrue(readme.startswith("# Laboratório: "))
        self.assertTrue(readme.endswith("\n") and not readme.endswith("\n\n"))
        self.assertIn("Nada foi feito em equipamento de trabalho nem de empresa", readme)
        for prova in vm.provar:
            self.assertIn(prova[0].lower() + prova[1:], readme)
        for ferramenta in vm.ferramentas:
            self.assertIn("- " + ferramenta, readme)
        entrevista = lab_ti.texto_entrevista(vm, completo(vm, "2026-12-28"))
        rotulos = ["Situação:", "O que fiz:", "Resultado:", "O que aprendi:"]
        posicoes = [entrevista.index(r) for r in rotulos]
        self.assertEqual(posicoes, sorted(posicoes))
        self.assertTrue(entrevista.endswith("\n"))
        for texto in (readme, entrevista):
            self.assertNotIn("\t", texto)
            self.assertNotRegex(texto, r"\n{3,}")

    def test_marcador_e_rotulo_de_progresso(self):
        vm = lab_ti.laboratorio("vm")
        self.assertEqual([lab_ti.marcador(lab_ti.progresso(vm, quais)) for quais in (set(), {"p1"})], ["○", "●"])
        self.assertEqual(lab_ti.marcador(completo(vm)), "✔")
        self.assertEqual(lab_ti.rotulo_progresso(lab_ti.progresso(vm, {"p1", "p2"})), "2 de 9 passos")
        self.assertEqual(lab_ti.rotulo_progresso(completo(vm, "2026-12-28")), "✔ Concluído em 28/12 · 9 de 9 passos")
        self.assertEqual(lab_ti.rotulo_progresso(completo(vm)), "✔ Concluído · 9 de 9 passos")

    def test_junta_as_acoes_com_virgula_e_e(self):
        vm = lab_ti.laboratorio("vm")
        a, b, c = [p for p in vm.passos if p.acao][:3]
        um = lab_ti.texto_entrevista(vm, lab_ti.progresso(vm, {a.id}))
        dois = lab_ti.texto_entrevista(vm, lab_ti.progresso(vm, {a.id, b.id}))
        tres = lab_ti.texto_entrevista(vm, lab_ti.progresso(vm, {a.id, b.id, c.id}))
        self.assertIn(f"Eu {a.acao}.", um)
        self.assertIn(f"Eu {a.acao} e {b.acao}.", dois)
        self.assertIn(f"Eu {a.acao}, {b.acao} e {c.acao}.", tres)


def script_do_passo(laboratorio_id, numero):
    """O texto do script Python que o passo cria com `cat > arquivo <<'EOF'` (as linhas entre o EOF de abrir e o EOF de fechar)."""
    linhas = lab_ti.passo(lab_ti.laboratorio(laboratorio_id), f"p{numero}").comando.splitlines()
    inicio = next(i for i, linha in enumerate(linhas) if "<<'EOF'" in linha) + 1
    return "\n".join(linhas[inicio:linhas.index("EOF", inicio)]) + "\n"


def carregar_script(laboratorio_id, numero, nome):
    """Executa o texto do script numa área própria, como se fosse importado (o `if __name__ == "__main__"` não roda)."""
    area = {"__name__": "teste_" + nome}
    exec(compile(script_do_passo(laboratorio_id, numero), nome, "exec"), area)
    return area


class TestScriptsDoLaboratorio11(unittest.TestCase):
    """Os dois scripts em Python do laboratório 11 rodam aqui, no próprio teste, só em pasta temporária e com o sistema falso."""

    def test_inventario_so_le_e_mostra_o_resumo(self):
        area = carregar_script("script", 3, "inventario.py")
        abertos = []

        def abrir_falso(caminho, modo="r", *args, **kwargs):
            abertos.append((caminho, modo))
            if caminho == "/proc/meminfo":
                return io.StringIO(MEMINFO)
            if caminho == "/proc/uptime":
                return io.StringIO("3700.55 12345.60\n")
            raise AssertionError(f"o inventário tentou abrir {caminho}")

        disco = collections.namedtuple("Uso", "total used free")(20 * 1024**3, 5 * 1024**3, 15 * 1024**3)
        saida = io.StringIO()
        with mock.patch.object(builtins, "open", abrir_falso), mock.patch("socket.gethostname", return_value="srv-lab"), \
                mock.patch("platform.platform", return_value="Linux-teste"), mock.patch("os.cpu_count", return_value=2), \
                mock.patch("shutil.disk_usage", return_value=disco), mock.patch("socket.if_nameindex", return_value=[(1, "lo"), (2, "enp0s3")]), \
                contextlib.redirect_stdout(saida):
            area["main"]()
        self.assertEqual(abertos, [("/proc/meminfo", "r"), ("/proc/uptime", "r")], "só leitura, e só desses dois arquivos")
        texto = saida.getvalue()
        for esperado in ("Nome da maquina : srv-lab", "Sistema         : Linux-teste", "Processadores   : 2",
                         "Memoria (MB)    : 1965 no total, 1500 disponiveis", "Disco / (GB)    : 20 no total, 15 livres",
                         "Ligada ha       : 1h 1min", "Placas de rede  : lo, enp0s3"):
            self.assertIn(esperado, texto)

    def test_inventario_so_tem_leitura(self):
        codigo = script_do_passo("script", 3)
        for proibido in ("unlink", "remove", "rmtree", "write", "subprocess", "os.system", "chmod", "rename", "mkdir"):
            self.assertNotIn(proibido, codigo)
        self.assertEqual(re.findall(r"open\(([^)]*)\)", codigo), ['"/proc/meminfo"', '"/proc/uptime"'])

    def preparar(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        casa = pathlib.Path(pasta.name).resolve()
        lixo = casa / "lixo"
        lixo.mkdir()
        agora = time.time()
        for nome, dias in (("velho1.tmp", 10), ("velho2.log", 10), ("antigo.txt", 10), ("novo.tmp", 0)):
            arquivo = lixo / nome
            arquivo.write_text("x")
            os.utime(arquivo, (agora - dias * 86400, agora - dias * 86400))
        return casa, lixo

    def rodar(self, casa, *args):
        area = carregar_script("script", 6, "limpa_antigos.py")
        saida = io.StringIO()
        with mock.patch("pathlib.Path.home", return_value=casa), contextlib.redirect_stdout(saida):
            codigo = area["main"](list(map(str, args)))
        return codigo, saida.getvalue()

    def test_limpeza_simula_por_padrao_e_so_apaga_com_apagar(self):
        casa, lixo = self.preparar()
        codigo, texto = self.rodar(casa, lixo)
        self.assertEqual(codigo, 0)
        self.assertEqual(texto.splitlines(), ["apagaria: velho1.tmp", "apagaria: velho2.log",
                                              "2 arquivo(s) (simulacao: nada foi apagado; use --apagar para valer)."])
        self.assertEqual(sorted(p.name for p in lixo.iterdir()), ["antigo.txt", "novo.tmp", "velho1.tmp", "velho2.log"])
        codigo, texto = self.rodar(casa, lixo, "--apagar")
        self.assertEqual(codigo, 0)
        self.assertEqual(texto.splitlines(), ["apagado : velho1.tmp", "apagado : velho2.log", "2 arquivo(s) apagado(s)."])
        self.assertEqual(sorted(p.name for p in lixo.iterdir()), ["antigo.txt", "novo.tmp"])
        codigo, texto = self.rodar(casa, lixo, "--apagar")
        self.assertEqual((codigo, texto.splitlines()), (0, ["0 arquivo(s) apagado(s)."]))

    def test_limpeza_respeita_os_dias_e_nao_entra_em_subpastas(self):
        casa, lixo = self.preparar()
        self.assertEqual(self.rodar(casa, lixo, "--dias", 20, "--apagar")[1].splitlines(), ["0 arquivo(s) apagado(s)."])
        sub = lixo / "sub"
        sub.mkdir()
        fundo = sub / "fundo.tmp"
        fundo.write_text("x")
        antigo = time.time() - 30 * 86400
        os.utime(fundo, (antigo, antigo))
        self.rodar(casa, lixo, "--dias", 5, "--apagar")
        self.assertTrue(fundo.exists(), "não pode apagar o que está dentro de subpasta")
        self.assertEqual(sorted(p.name for p in lixo.iterdir()), ["antigo.txt", "novo.tmp", "sub"])

    def test_limpeza_recusa_pasta_fora_da_pasta_pessoal_e_ate_a_propria_pasta_pessoal(self):
        casa, lixo = self.preparar()
        fora = tempfile.TemporaryDirectory()
        self.addCleanup(fora.cleanup)
        arquivo_de_fora = pathlib.Path(fora.name) / "velho.tmp"
        arquivo_de_fora.write_text("x")
        antigo = time.time() - 30 * 86400
        os.utime(arquivo_de_fora, (antigo, antigo))
        arquivo_na_casa = casa / "velho.log"
        arquivo_na_casa.write_text("x")
        os.utime(arquivo_na_casa, (antigo, antigo))
        # Com --apagar só em pasta que é deste teste (se a recusa falhasse, só arquivo de mentira iria embora); as pastas de verdade vão sem ele
        for pasta, extra in ((fora.name, ("--apagar",)), (casa, ("--apagar",)), (casa / "nao_existe", ("--apagar",)), (lixo / "novo.tmp", ("--apagar",)),
                             (lixo / "..", ("--apagar",)), (casa.parent, ()), ("/", ()), (pathlib.Path(casa.anchor), ())):
            with self.subTest(pasta=str(pasta)):
                codigo, texto = self.rodar(casa, pasta, *extra)
                self.assertEqual(codigo, 2)
                self.assertTrue(texto.startswith("RECUSADO: "), texto)
        self.assertTrue(arquivo_de_fora.exists() and arquivo_na_casa.exists())
        codigo, texto = self.rodar(casa, lixo, "--dias", 0, "--apagar")
        self.assertEqual((codigo, texto.startswith("RECUSADO: --dias")), (2, True))
        self.assertEqual(sorted(p.name for p in lixo.iterdir()), ["antigo.txt", "novo.tmp", "velho1.tmp", "velho2.log"])

    def test_limpeza_com_argumento_errado_sai_com_erro_do_argparse(self):
        casa, lixo = self.preparar()
        for args in (("--dias", "abc"), ()):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as erro:
                    self.rodar(casa, *((lixo,) + args if args else ()))
                self.assertEqual(erro.exception.code, 2)
        self.assertEqual(len(list(lixo.iterdir())), 4)

    def test_so_o_script_de_limpeza_apaga_e_so_com_unlink_em_arquivo_da_lista(self):
        codigo = script_do_passo("script", 6)
        self.assertEqual(codigo.count(".unlink("), 1)
        for proibido in ("rmtree", "os.remove", "os.system", "subprocess", "shutil", "rglob", "os.walk", "glob("):
            self.assertNotIn(proibido, codigo)
        self.assertLess(codigo.index("RECUSADO"), codigo.index(".unlink("), "a recusa vem antes de qualquer apagar")
        self.assertIn("if args.apagar:", codigo)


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
        patches = [mock.patch.object(ctk, "CTkToplevel", Escondida), mock.patch.object(lab_gui, "print_log"),
                   mock.patch.object(tkinter.Misc, "clipboard_clear"),  # Nem a área de transferência de verdade do dono do computador
                   mock.patch.object(tkinter.Misc, "clipboard_append")]
        mocks = []
        for patch in patches:
            self.addCleanup(patch.stop)
            mocks.append(patch.start())
        _, self.log, self.limpar, self.anexar = mocks

    def abrir(self):
        refs = lab_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def texto(self, caixa):
        return caixa.get("1.0", "end").strip()

    def copiado(self):
        """O texto que foi para a área de transferência (falsa) na última cópia."""
        return self.anexar.call_args[0][0]

    def marcar_direto(self, lab_id, quantos=None, hoje=date(2026, 12, 28)):
        lab = lab_ti.laboratorio(lab_id)
        for p in lab.passos[:quantos]:
            lab_ti.marcar(lab_id, p.id, True, hoje)

    def test_abre_escondida_com_a_lista_dos_12_e_o_primeiro_laboratorio(self):
        with mock.patch.object(lab_gui.tema, "criar_dialogo", wraps=lab_gui.tema.criar_dialogo) as criar:
            refs = self.abrir()
        criar.assert_called_once_with(self.root, "🔬 Laboratórios guiados (homelab)", 940, 700)
        self.assertEqual(refs["dialogo"].title(), "🔬 Laboratórios guiados (homelab)")
        self.assertEqual(list(refs["botoes"]), [lab.id for lab in LABS])
        for n, lab in enumerate(LABS, 1):
            self.assertEqual(refs["botoes"][lab.id].cget("text"), f"○ {n:02d}  {lab.curto}  ·  0/{len(lab.passos)}")
        total = sum(len(lab.passos) for lab in LABS)
        self.assertEqual(refs["resumo"].cget("text"), f"Laboratórios concluídos: 0 de 12\nPassos feitos: 0 de {total}")
        vm = LABS[0]
        self.assertEqual(refs["atual"](), "vm")
        self.assertEqual(refs["titulo"].cget("text"), f"1. {vm.titulo}")
        self.assertEqual(refs["meta"].cget("text"), f"Iniciante  ·  {vm.tempo}  ·  {vm.area}")
        self.assertEqual(refs["aviso"].cget("text"), vm.aviso)
        self.assertEqual(refs["progresso"].cget("text"), f"0 de {len(vm.passos)} passos")
        self.assertEqual(refs["barra"].get(), 0)
        self.assertEqual(refs["abas"].get(), "Passos")
        for nome in ("Passos", "Como provar", "GitHub", "Entrevista"):
            refs["abas"].tab(nome)  # Não existe aba com outro nome: daria erro
        self.assertEqual(list(refs["caixas"]), [p.id for p in vm.passos])
        self.assertTrue(all(c.get() == 0 for c in refs["caixas"].values()))
        self.assertEqual(refs["botao_readme"].cget("text"), "📋 Copiar esqueleto do README")
        self.assertEqual(refs["botao_entrevista"].cget("text"), "📋 Copiar como contar na entrevista")
        self.assertEqual(refs["status"].cget("text"), "")
        self.assertTrue(refs["dialogo"].bind("<Escape>"))  # Esc fecha

    def test_continua_de_onde_parou(self):
        self.marcar_direto("vm")
        self.marcar_direto("ssh", 3)
        refs = self.abrir()
        self.assertEqual(refs["atual"](), "ssh", "abre no primeiro laboratório que ainda não terminou")
        self.assertEqual([c.get() for c in list(refs["caixas"].values())[:4]], [1, 1, 1, 0])
        self.assertEqual(refs["botoes"]["vm"].cget("text"), "✔ 01  Máquina virtual  ·  9/9")
        self.assertEqual(refs["botoes"]["ssh"].cget("text"), "● 02  Acesso por SSH  ·  3/10")
        self.assertEqual(refs["botoes"]["rede"].cget("text"), "○ 03  Rede com IP fixo  ·  0/10")
        self.assertEqual(refs["progresso"].cget("text"), "3 de 10 passos")
        self.assertTrue(refs["resumo"].cget("text").startswith("Laboratórios concluídos: 1 de 12\nPassos feitos: 12 de "))
        for lab in LABS:
            self.marcar_direto(lab.id)
        self.assertEqual(self.abrir()["atual"](), "vm", "tudo concluído: abre no primeiro")

    def test_escolher_outro_laboratorio_troca_o_conteudo_e_o_botao_marcado(self):
        refs = self.abrir()
        refs["selecionar"]("rede")
        rede = lab_ti.laboratorio("rede")
        self.assertEqual(refs["atual"](), "rede")
        self.assertEqual(refs["titulo"].cget("text"), f"3. {rede.titulo}")
        self.assertEqual(refs["aviso"].cget("text"), rede.aviso)
        self.assertEqual(list(refs["caixas"]), [p.id for p in rede.passos])
        self.assertEqual(refs["botoes"]["vm"].cget("fg_color"), "transparent")
        self.assertEqual(tuple(refs["botoes"]["rede"].cget("fg_color")), tuple(lab_gui.tema.cor_par("nav_ativo")))
        self.assertEqual(refs["repositorio"].cget("text"), f"Nome sugerido para o repositório: {rede.repositorio}")
        for item in rede.commitar:
            self.assertIn("• " + item, refs["commitar"].cget("text"))
        for item in rede.provar:
            self.assertIn("• " + item, refs["provar"].cget("text"))
        self.assertTrue(self.texto(refs["texto_readme"]).startswith("# Laboratório: " + rede.titulo))
        self.assertIn(rede.situacao, self.texto(refs["texto_entrevista"]))
        with self.assertRaises(ValueError):
            refs["selecionar"]("nao_existe")
        self.assertEqual(refs["atual"](), "rede", "um id errado não tira o laboratório da tela")
        refs["botoes"]["ssh"].invoke()  # O clique no botão da lista faz o mesmo
        self.assertEqual(refs["atual"](), "ssh")
        self.assertEqual(refs["botoes"]["rede"].cget("fg_color"), "transparent")

    def test_todo_laboratorio_abre_com_uma_caixa_por_passo_e_um_comando_copiavel_e_so_afirma_o_que_foi_marcado(self):
        """Um laço só pelos 12 (montar os passos de um laboratório leva quase um segundo): a tela de cada um e o que ele manda copiar."""
        refs = self.abrir()
        for lab in LABS:
            with self.subTest(lab=lab.id):
                refs["selecionar"](lab.id)
                self.assertEqual(list(refs["caixas"]), [p.id for p in lab.passos])
                self.assertEqual(list(refs["botoes_comando"]), [p.id for p in lab.passos if p.comando])
                self.assertEqual(list(refs["caixas_comando"]), list(refs["botoes_comando"]))
                for p in (p for p in lab.passos if p.comando):
                    self.assertEqual(self.texto(refs["caixas_comando"][p.id]), p.comando)
                    self.assertEqual(refs["caixas_comando"][p.id].cget("state"), "disabled", "o comando é para copiar, não para editar")
                self.assertEqual(refs["aviso"].cget("text"), lab.aviso)
                self.assertEqual(refs["progresso"].cget("text"), f"0 de {len(lab.passos)} passos")
                refs["copiar_readme"]()
                readme = self.copiado()
                refs["copiar_entrevista"]()
                entrevista = self.copiado()
                for texto in (readme, entrevista):
                    self.assertNotIn("Concluí", texto)
                    self.assertIn("[preencha", texto)
                    for p in (p for p in lab.passos if p.acao):
                        self.assertNotIn(p.acao, texto)
                self.assertIn(f"Em andamento: 0 de {len(lab.passos)} passos feitos.", readme)
        self.assertEqual(refs["dialogo"].state(), "withdrawn")

    def test_marcar_pela_caixa_grava_no_banco_e_atualiza_a_tela_e_os_textos(self):
        refs = self.abrir()
        vm = LABS[0]
        passo = next(p for p in vm.passos if p.acao)
        antes = self.texto(refs["texto_readme"])
        refs["caixas"][passo.id].toggle()  # É o clique do mouse na caixa
        self.assertEqual(cand_db.meta_obter(f"laboratorios_ti:vm:{passo.id}"), "1")
        self.assertEqual(refs["progresso"].cget("text"), f"1 de {len(vm.passos)} passos")
        self.assertAlmostEqual(refs["barra"].get(), 1 / len(vm.passos))
        self.assertEqual(refs["botoes"]["vm"].cget("text"), f"● 01  Máquina virtual  ·  1/{len(vm.passos)}")
        self.assertTrue(refs["resumo"].cget("text").startswith("Laboratórios concluídos: 0 de 12\nPassos feitos: 1 de "))
        self.assertNotEqual(self.texto(refs["texto_readme"]), antes)
        self.assertIn("- " + passo.acao[0].upper() + passo.acao[1:], self.texto(refs["texto_readme"]))
        self.assertIn(f"O que fiz: Eu {passo.acao}.", self.texto(refs["texto_entrevista"]))
        outros = [p.acao for p in vm.passos if p.acao and p.id != passo.id]
        for outro in outros:
            self.assertNotIn(outro, self.texto(refs["texto_readme"]) + self.texto(refs["texto_entrevista"]))
        refs["caixas"][passo.id].toggle()  # Desmarcou
        self.assertEqual(cand_db.meta_obter(f"laboratorios_ti:vm:{passo.id}"), "0")
        self.assertEqual(refs["progresso"].cget("text"), f"0 de {len(vm.passos)} passos")
        self.assertEqual(self.texto(refs["texto_readme"]), antes)
        self.assertEqual(refs["barra"].get(), 0)
        self.assertEqual(refs["status"].cget("text"), "")

    def test_a_funcao_marcar_faz_o_mesmo_que_o_clique(self):
        refs = self.abrir()
        est = refs["marcar"]("p2")
        self.assertEqual((est.feitos, refs["caixas"]["p2"].get()), (1, 1))
        est = refs["marcar"]("p2", False)
        self.assertEqual((est.feitos, refs["caixas"]["p2"].get()), (0, 0))
        with self.assertRaises(KeyError):
            refs["marcar"]("p99")  # Passo que não está na tela

    def test_concluir_mostra_o_dia_e_desmarcar_desfaz(self):
        refs = self.abrir()
        vm = LABS[0]
        antes = date.today()
        for p in vm.passos:
            refs["marcar"](p.id)
        self.assertIn(refs["progresso"].cget("text"), {f"✔ Concluído em {dia:%d/%m} · 9 de 9 passos" for dia in (antes, date.today())})
        self.assertEqual(tuple(refs["progresso"].cget("text_color")), tuple(lab_gui.tema.cor_par("sucesso")))
        self.assertEqual(refs["botoes"]["vm"].cget("text"), "✔ 01  Máquina virtual  ·  9/9")
        self.assertTrue(refs["resumo"].cget("text").startswith("Laboratórios concluídos: 1 de 12"))
        self.assertIn("Concluí este laboratório em ", self.texto(refs["texto_readme"]))
        self.assertIn("Concluí em ", self.texto(refs["texto_entrevista"]))
        self.assertAlmostEqual(refs["barra"].get(), 1.0)
        refs["marcar"]("p4", False)
        self.assertEqual(refs["progresso"].cget("text"), "8 de 9 passos")
        self.assertEqual(refs["botoes"]["vm"].cget("text"), "● 01  Máquina virtual  ·  8/9")
        self.assertNotIn("Concluí", self.texto(refs["texto_readme"]) + self.texto(refs["texto_entrevista"]))
        self.assertIn("Em andamento: 8 de 9 passos feitos.", self.texto(refs["texto_readme"]))

    def test_banco_travado_desfaz_a_caixa_e_avisa(self):
        refs = self.abrir()
        with mock.patch.object(lab_ti, "marcar", side_effect=sqlite3.OperationalError("database is locked")):
            refs["caixas"]["p1"].toggle()
        self.assertEqual(refs["caixas"]["p1"].get(), 0, "a tela não pode mostrar uma marca que não foi guardada")
        self.assertIn("Não consegui guardar a marca", refs["status"].cget("text"))
        self.assertEqual(refs["progresso"].cget("text"), "0 de 9 passos")
        self.assertEqual(cand_db.meta_com_prefixo("laboratorios_ti:"), [])
        self.log.assert_called_once()
        lab_ti.marcar("vm", "p1")  # O que já estava marcado e não pôde ser desmarcado também volta ao que está guardado
        refs = self.abrir()
        with mock.patch.object(lab_ti, "marcar", side_effect=sqlite3.OperationalError("database is locked")):
            refs["caixas"]["p1"].toggle()
        self.assertEqual(refs["caixas"]["p1"].get(), 1)
        refs["caixas"]["p2"].toggle()  # Passou o problema: volta a funcionar normalmente
        self.assertEqual(refs["progresso"].cget("text"), "2 de 9 passos")
        self.assertEqual(refs["status"].cget("text"), "")

    def test_os_botoes_copiam_exatamente_o_texto_mostrado(self):
        refs = self.abrir()
        vm = LABS[0]
        passo = next(p for p in vm.passos if p.acao)
        refs["marcar"](passo.id)
        est = lab_ti.estado("vm")
        self.assertTrue(refs["copiar_readme"]())
        self.limpar.assert_called()
        self.assertEqual(self.copiado(), lab_ti.texto_readme(vm, est))
        self.assertEqual(self.copiado().strip(), self.texto(refs["texto_readme"]))
        self.assertIn("Esqueleto do README copiado", refs["status"].cget("text"))
        refs["botao_readme"].invoke()
        self.assertEqual(self.anexar.call_count, 2)
        self.assertTrue(refs["copiar_entrevista"]())
        self.assertEqual(self.copiado(), lab_ti.texto_entrevista(vm, est))
        self.assertEqual(self.copiado().strip(), self.texto(refs["texto_entrevista"]))
        self.assertIn("Texto de entrevista copiado", refs["status"].cget("text"))
        refs["botao_entrevista"].invoke()
        self.assertEqual(self.copiado(), lab_ti.texto_entrevista(vm, est))
        for p in (p for p in vm.passos if p.comando):
            refs["botoes_comando"][p.id].invoke()
            self.assertEqual(self.copiado(), p.comando)
        self.assertIn("Comando copiado", refs["status"].cget("text"))
        chamadas = self.anexar.call_count
        self.assertFalse(refs["copiar_comando"]("p1"))  # O passo 1 não tem comando
        self.assertEqual(self.anexar.call_count, chamadas)
        self.assertEqual(refs["status"].cget("text"), "Este passo não tem comando para copiar.")
        with self.assertRaises(ValueError):
            refs["copiar_comando"]("p99")

    def test_as_marcas_ficam_guardadas_ao_fechar_e_abrir_de_novo(self):
        refs = self.abrir()
        refs["marcar"]("p1")
        refs["marcar"]("p3")
        refs["fechar"]()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        self.assertEqual([c.get() for c in list(refs["caixas"].values())[:4]], [1, 0, 1, 0])
        self.assertEqual(refs["progresso"].cget("text"), "2 de 9 passos")

    def test_o_botao_fechar_e_o_esc_fecham_a_janela(self):
        refs = self.abrir()
        # Não dá para apertar a tecla numa janela escondida (e roubar o foco do jogo do dono): confere que o Esc chama a mesma função do botão
        self.assertIn("fechar", refs["dialogo"].bind("<Escape>"))
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()  # É o que o Esc chama, com o evento ou sem ele
        self.assertFalse(refs["dialogo"].winfo_exists())

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(lab_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(lab_gui.abrir).bind(None, None)


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def blocos(self, tela, tipo):
        return [b for b in tela["blocos"] if b["t"] == tipo]

    def pelo_motor(self):
        """O motor das telas do celular com só este adaptador na lista: ele confere tudo que sai, como a página do celular recebe."""
        for patch in (mock.patch.object(t, "ADAPTADORES", ("celular_laboratorios",)), mock.patch.dict(t._cache, modulos=None)):
            self.addCleanup(patch.stop)
            patch.start()
        return t

    def copias(self, tela):
        return {b["rotulo"]: b["texto"] for b in self.blocos(tela, "copiar")}

    def test_o_adaptador_tem_o_que_o_motor_pede_e_nao_repete_id_nem_emoji(self):
        self.assertEqual(celular_lab.ID, "laboratorios")
        self.assertRegex(celular_lab.ID, r"^[a-z0-9_]{1,40}$")
        self.assertEqual(celular_lab.TITULO, "🔬 Laboratórios guiados")
        self.assertGreaterEqual(len(celular_lab.RESUMO), 25)
        self.assertEqual(list(inspect.signature(celular_lab.abrir).parameters), [])
        self.assertEqual(list(inspect.signature(celular_lab.agir).parameters), ["acao", "dados", "campos"])
        outros = [importlib.import_module("modules." + nome) for nome in t.ADAPTADORES if nome != "celular_laboratorios"]  # Depois da junção, ele mesmo está na lista
        self.assertNotIn(celular_lab.ID, [m.ID for m in outros])
        self.assertNotIn(celular_lab.TITULO.split()[0], [m.TITULO.split()[0] for m in outros])

    def test_a_lista_mostra_os_12_com_o_progresso_e_o_aviso(self):
        tela = t.validar(celular_lab.abrir())
        self.assertEqual(tela["titulo"], celular_lab.TITULO)
        self.assertFalse(tela["manter"])
        total = sum(len(lab.passos) for lab in LABS)
        self.assertIn(f"Laboratórios concluídos: 0 de 12. Passos feitos: 0 de {total}.", self.blocos(tela, "texto")[0]["texto"])
        aviso = self.blocos(tela, "aviso")[0]
        self.assertFalse(aviso["ok"])
        self.assertIn("máquina virtual", aviso["texto"])
        itens = self.blocos(tela, "opcoes")[0]["itens"]
        self.assertEqual(len(itens), 12)
        for n, (item, lab) in enumerate(zip(itens, LABS), 1):
            self.assertEqual((item["acao"], item["dados"]), ("lab", {"lab": lab.id}))
            self.assertEqual(item["rotulo"], f"○ {n:02d} · {lab.curto}")
            self.assertEqual(item["detalhe"], f"0 de {len(lab.passos)} passos · {lab.nivel} · {lab.tempo}")
        self.marcar_tudo("vm")
        self.assertEqual(self.blocos(celular_lab.abrir(), "opcoes")[0]["itens"][0]["rotulo"], "✔ 01 · Máquina virtual")

    def marcar_tudo(self, lab_id):
        for p in lab_ti.laboratorio(lab_id).passos:
            celular_lab.agir("marcar", {"lab": lab_id, "passo": p.id, "marcada": True}, {})

    def test_passos_de_todos_os_laboratorios_cabem_nos_limites_da_pagina(self):
        for lab in LABS:
            for acao in ("lab", "mostrar"):
                with self.subTest(lab=lab.id, tela=acao):
                    crua = celular_lab.agir(acao, {"lab": lab.id}, {})
                    tela = t.validar(crua)
                    self.assertLessEqual(len(crua["blocos"]), t.MAX_BLOCOS)
                    self.assertEqual(tela["blocos"], [t._bloco(b) for b in crua["blocos"]])
                    for b in crua["blocos"]:
                        if b["t"] in ("texto", "secao", "aviso"):
                            self.assertLessEqual(len(b["texto"]), t.MAX_TEXTO)  # O motor corta em silêncio: nada pode ser cortado aqui
                        elif b["t"] == "copiar":
                            self.assertLessEqual(len(b["texto"]), t.MAX_COPIA)
                        elif b["t"] in ("marca", "botao"):
                            self.assertLessEqual(len(b["rotulo"]), t.MAX_ROTULO)
                        elif b["t"] == "opcoes":
                            for item in b["itens"]:
                                self.assertLessEqual(len(item["rotulo"]), t.MAX_ROTULO)
                                self.assertLessEqual(len(item["detalhe"]), 300)
                    self.assertEqual(crua["titulo"], celular_lab.TITULO)

    def test_a_tela_de_passos_tem_uma_marca_por_passo_e_copiar_so_onde_tem_comando(self):
        for lab in LABS:
            with self.subTest(lab=lab.id):
                tela = t.validar(celular_lab.agir("lab", {"lab": lab.id}, {}))
                marcas = self.blocos(tela, "marca")
                self.assertEqual([(m["dados"], m["acao"], m["marcado"]) for m in marcas],
                                 [({"lab": lab.id, "passo": p.id}, "marcar", False) for p in lab.passos])
                self.assertEqual([m["rotulo"] for m in marcas], [f"{n}. {p.titulo}" for n, p in enumerate(lab.passos, 1)])
                comandos = [b["texto"] for b in self.blocos(tela, "copiar")]
                self.assertEqual(comandos, [p.comando for p in lab.passos if p.comando])
                textos = [b["texto"] for b in self.blocos(tela, "texto")]
                for p in lab.passos:
                    self.assertIn(p.detalhe, textos)
                self.assertIn(lab.aviso, [b["texto"] for b in self.blocos(tela, "aviso")])
                self.assertIn(lab_ti.rotulo_progresso(lab_ti.estado(lab.id)), textos[0])

    def test_marcar_pelo_celular_grava_e_devolve_a_tela_mantendo_a_altura(self):
        tela = t.validar(celular_lab.agir("marcar", {"lab": "vm", "passo": "p3", "marcada": True}, {}))
        self.assertTrue(tela["manter"])
        self.assertEqual(cand_db.meta_obter("laboratorios_ti:vm:p3"), "1")
        self.assertEqual([m["marcado"] for m in self.blocos(tela, "marca")][:4], [False, False, True, False])
        self.assertIn("1 de 9 passos", self.blocos(tela, "texto")[0]["texto"])
        tela = t.validar(celular_lab.agir("marcar", {"lab": "vm", "passo": "p3", "marcada": False}, {}))
        self.assertEqual(cand_db.meta_obter("laboratorios_ti:vm:p3"), "0")
        self.assertTrue(tela["manter"])
        self.assertFalse(any(m["marcado"] for m in self.blocos(tela, "marca")))
        self.assertFalse(t.validar(celular_lab.agir("lab", {"lab": "vm"}, {}))["manter"], "abrir o laboratório começa do alto da página")

    def test_concluir_pelo_celular_mostra_a_conclusao_e_o_texto_de_entrevista(self):
        self.marcar_tudo("ssh")
        tela = t.validar(celular_lab.agir("lab", {"lab": "ssh"}, {}))
        self.assertTrue(all(m["marcado"] for m in self.blocos(tela, "marca")))
        self.assertRegex(self.blocos(tela, "texto")[0]["texto"], r"✔ Concluído em \d\d/\d\d · 10 de 10 passos")
        copias = self.copias(t.validar(celular_lab.agir("mostrar", {"lab": "ssh"}, {})))
        self.assertRegex(copias["📋 Copiar como contar na entrevista"], r"Concluí em \d\d/\d\d\.")
        self.assertRegex(copias["📋 Copiar esqueleto do README"], r"Concluí este laboratório em \d\d/\d\d/\d{4}\.")
        self.assertEqual(self.blocos(celular_lab.abrir(), "opcoes")[0]["itens"][1]["rotulo"], "✔ 02 · Acesso por SSH")

    def test_dados_invalidos_levantam_erro_e_nao_gravam_nada(self):
        invalidos = [{}, {"lab": "vm"}, {"lab": "vm", "passo": "p3"}, {"lab": "vm", "passo": "p3", "marcada": "true"},
                     {"lab": "vm", "passo": "p3", "marcada": 1}, {"lab": "vm", "passo": "p3", "marcada": None},
                     {"lab": "vm", "passo": "p99", "marcada": True}, {"lab": "vm", "passo": "concluido", "marcada": True},
                     {"lab": "nao_existe", "passo": "p1", "marcada": True}, {"lab": ["vm"], "passo": "p1", "marcada": True},
                     {"lab": "vm", "passo": ["p1"], "marcada": True}, {"lab": None, "passo": None, "marcada": True}]
        for dados in invalidos:
            with self.subTest(dados=dados):
                with self.assertRaises(ValueError):
                    celular_lab.agir("marcar", dados, {})
        for acao in ("lab", "mostrar"):
            for dados in ({}, {"lab": "nao_existe"}, {"lab": 5}, {"lab": ["vm"]}, {"lab": None}):
                with self.subTest(acao=acao, dados=dados):
                    with self.assertRaises(ValueError):
                        celular_lab.agir(acao, dados, {})
        self.assertEqual(cand_db.meta_com_prefixo("laboratorios_ti:"), [])

    def test_acao_desconhecida_volta_para_a_lista(self):
        self.assertEqual(celular_lab.agir("qualquer_coisa", {}, {}), celular_lab.abrir())

    def test_como_mostrar_so_afirma_o_que_foi_marcado(self):
        for lab in LABS:
            with self.subTest(lab=lab.id):
                tela = t.validar(celular_lab.agir("mostrar", {"lab": lab.id}, {}))
                copias = self.copias(tela)
                self.assertEqual(list(copias), ["📋 Copiar esqueleto do README", "📋 Copiar como contar na entrevista"])
                est = lab_ti.estado(lab.id)
                self.assertEqual(copias["📋 Copiar esqueleto do README"], lab_ti.texto_readme(lab, est))
                self.assertEqual(copias["📋 Copiar como contar na entrevista"], lab_ti.texto_entrevista(lab, est))
                textos = [b["texto"] for b in self.blocos(tela, "texto")]
                self.assertIn(copias["📋 Copiar esqueleto do README"], textos)
                self.assertIn(copias["📋 Copiar como contar na entrevista"], textos)
                for texto in copias.values():
                    self.assertNotIn("Concluí", texto)
                    for p in (p for p in lab.passos if p.acao):
                        self.assertNotIn(p.acao, texto)
                self.assertIn(f"Nome sugerido para o repositório: {lab.repositorio}", "\n".join(textos))
                self.assertEqual([i["acao"] for i in self.blocos(tela, "opcoes")[0]["itens"]], ["abrir", "lab"])
        vm = lab_ti.laboratorio("vm")
        passo = next(p for p in vm.passos if p.acao)
        celular_lab.agir("marcar", {"lab": "vm", "passo": passo.id, "marcada": True}, {})
        copias = self.copias(t.validar(celular_lab.agir("mostrar", {"lab": "vm"}, {})))
        self.assertIn(f"Eu {passo.acao}.", copias["📋 Copiar como contar na entrevista"])
        self.assertIn("- " + passo.acao[0].upper() + passo.acao[1:], copias["📋 Copiar esqueleto do README"])

    def test_pelo_motor_do_celular_lista_abre_marca_e_recusa(self):
        motor = self.pelo_motor()
        item = self.blocos(motor.indice(), "opcoes")[0]["itens"][0]  # Com a lupa, a lista não começa mais pelo bloco de funções
        self.assertEqual((item["funcao"], item["rotulo"], item["detalhe"]), ("laboratorios", celular_lab.TITULO, celular_lab.RESUMO))
        self.assertEqual(motor.agir("laboratorios")["titulo"], celular_lab.TITULO)
        self.assertEqual(len(self.blocos(motor.agir("laboratorios", "abrir"), "opcoes")[0]["itens"]), 12)
        tela = motor.agir("laboratorios", "lab", {"lab": "ssh"})
        self.assertEqual(len(self.blocos(tela, "marca")), 10)
        tela = motor.agir("laboratorios", "marcar", {"lab": "ssh", "passo": "p2", "marcada": True})
        self.assertTrue(tela["manter"])
        self.assertEqual(lab_ti.estado("ssh").marcados, frozenset({"p2"}))
        with self.assertRaises(ValueError):
            motor.agir("laboratorios", "marcar", {"lab": "ssh", "passo": "p99", "marcada": True})
        with self.assertRaises(ValueError):
            motor.agir("laboratorios", "Marcar!", {})  # Nome de ação fora do formato
        self.assertEqual(lab_ti.estado("ssh").marcados, frozenset({"p2"}))


class TestArquitetura(unittest.TestCase):
    def importados(self, nome):
        with open(ARQUIVOS[nome], encoding="utf-8") as f:
            arvore = ast.parse(f.read())
        achados = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                achados.update(a.name for a in no.names)
            elif isinstance(no, ast.ImportFrom):
                achados.add(no.module)
        return achados

    def test_a_logica_nao_conhece_janela_rede_nem_programa_externo(self):
        achados = self.importados("laboratorios_ti")
        self.assertEqual(achados, {"collections", "datetime", "modules.candidaturas"})
        with open(ARQUIVOS["laboratorios_ti"], encoding="utf-8") as f:
            arvore = ast.parse(f.read())
        chamadas = {no.func.id for no in ast.walk(arvore) if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)}
        self.assertFalse(chamadas & {"open", "exec", "eval", "compile", "__import__", "input"}, chamadas)

    def test_a_janela_e_o_celular_nao_baixam_nem_executam_nada(self):
        proibidos = ("selenium", "subprocess", "socket", "urllib", "requests", "http", "webbrowser", "ftplib", "smtplib", "shutil", "ctypes",
                     "modules.ia_cliente", "modules.gemini_api", "modules.claude_api", "modules.whatsapp_automation", "modules.linkedin_automacao")
        for nome in ("laboratorios_ti_gui", "celular_laboratorios"):
            with self.subTest(modulo=nome):
                achados = self.importados(nome)
                for achado in achados:
                    self.assertFalse(any(achado == p or achado.startswith(p + ".") for p in proibidos), achado)
                with open(ARQUIVOS[nome], encoding="utf-8") as f:
                    codigo = f.read()
                for chamada in ("os.system", "os.startfile", "Popen(", "subprocess.", "eval(", "exec("):
                    self.assertNotIn(chamada, codigo)

    def test_a_logica_nao_importa_a_janela_nem_o_celular(self):
        for nome in ("laboratorios_ti_gui", "celular_laboratorios"):
            self.assertNotIn("modules." + nome, self.importados("laboratorios_ti"))
        self.assertNotIn("modules.celular_laboratorios", self.importados("laboratorios_ti_gui"))
        self.assertNotIn("modules.laboratorios_ti_gui", self.importados("celular_laboratorios"))

    def test_todo_modulo_tem_explicacao_no_topo(self):
        for nome, caminho in ARQUIVOS.items():
            with self.subTest(modulo=nome), open(caminho, encoding="utf-8") as f:
                doc = ast.get_docstring(ast.parse(f.read()))
                self.assertTrue(doc and len(doc) > 80, nome)

    def test_nenhum_dos_arquivos_traz_versao_do_app_dado_pessoal_nem_segredo(self):
        caminhos = list(ARQUIVOS.values()) + [os.path.abspath(__file__)]
        for caminho in caminhos:
            with self.subTest(arquivo=os.path.basename(caminho)), open(caminho, encoding="utf-8") as f:
                texto = f.read()
            self.assertNotRegex(texto, r"\b5\.0\.\d+\b", "a versão em que a função entra é escrita na junção, não aqui")
            self.assertNotRegex(texto, r"[\w.+-]+@[\w-]+\.[\w.-]+", "nada que pareça e-mail")
            self.assertNotRegex(texto, r"(?i)C:\\Users|/home/[a-z]+/\.ssh|api[_-]?key|BEGIN [A-Z ]*PRIVATE KEY|AKIA[0-9A-Z]{8}")
            self.assertNotRegex(texto, r"\b\d{9,}\b", "nada que pareça telefone ou documento")


if __name__ == "__main__":
    unittest.main()
