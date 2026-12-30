"""Praticar terminal Linux: um terminal de treino 100% SIMULADO para quem vai ser testado em vaga de suporte ou infraestrutura ("ache as linhas de erro nesse
log", "deixe o script executável", "quantos IPs diferentes aparecem?"). Você digita comandos de verdade; o programa os interpreta sobre um sistema de arquivos
INVENTADO que existe só na memória (a casa do usuário aluno, com logs, scripts e um projeto de mentira). Nada aqui roda no computador: este módulo não abre
arquivos, não chama programas e não usa o disco. São 20 missões em 4 níveis, cada uma com 3 dicas, a solução e conferência automática pelo estado final. As
estrelas ficam no banco do app, só neste computador. Sem IA e sem internet."""
import re
from collections import namedtuple

import modules.candidaturas as cand_db

PREFIXO = "terminal_linux:"
USUARIO, MAQUINA, CASA = "aluno", "treino", "/home/aluno"
PROTEGIDOS = ("/", "/home", CASA)  # Nem com rm -r: apagar isso deixaria o treino sem chão
LIMITE_LINHA, LIMITE_SAIDA, LIMITE_NOS, LIMITE_TEXTO, LIMITE_LARGURA = 300, 200, 500, 8000, 1000
LIMITE_HISTORICO, LIMITE_TERMINAL, MAX_DICAS = 100, 400, 3
DATA_FIXA = "Mar 14 09:30"  # Todo item mostra esta data no ls -l: o relógio do treino não anda
AVISO = "Terminal de treino: nada aqui roda no seu computador. Os comandos de verdade têm mais opções; veja o man e a documentação oficial."
NOMES_DOS_NIVEIS = {1: "Nível 1 · Navegar", 2: "Nível 2 · Arquivos", 3: "Nível 3 · Texto", 4: "Nível 4 · Administração"}


class ErroComando(Exception):
    """Erro de uso (ou de escrita da linha), já no estilo das mensagens do Linux: vira texto no terminal e o resto da linha não roda."""
    def __init__(self, linhas):
        self.linhas = [linhas] if isinstance(linhas, str) else list(linhas)
        super().__init__("; ".join(self.linhas))


# --- O sistema de arquivos de mentira (só na memória) ---
class No:
    """Um arquivo ou pasta do sistema de mentira. `pasta` é verdadeiro para pasta; o dono também é o grupo."""
    __slots__ = ("pasta", "texto", "modo", "dono")

    def __init__(self, pasta, texto="", modo=0o644, dono=USUARIO):
        self.pasta, self.texto, self.modo, self.dono = pasta, texto, modo, dono

    def copia(self):
        return No(self.pasta, self.texto, self.modo, self.dono)

    def tamanho(self):
        return 4096 if self.pasta else len(self.texto.encode("utf-8"))


def _t(*linhas):
    return "".join(linha + "\n" for linha in linhas)


LISTA = _t("uva", "banana", "maca", "abacaxi", "cereja", "damasco", "figo")
NOTAS = _t("Reuniao de segunda", "Pauta: migrar o servidor de arquivos", "Responsavel: equipe de suporte", "Prazo: fim do mes",
           "Risco: janela de manutencao curta", "Plano B: voltar ao servidor antigo", "Decisao: adiar para a proxima semana", "Proximo passo: testar o backup")
CONTATOS = _t("nome,setor,ramal", "Lia Teste,Suporte,201", "Beto Modelo,Infra,202", "Cris Exemplo,Suporte,203", "Davi Treino,Redes,204",
              "Eva Ficticia,Infra,205", "Fabio Amostra,Suporte,206")
APP_LOG = _t("2026-03-14 08:00:01 INFO  servico iniciado", "2026-03-14 08:00:05 INFO  conexao com o banco aberta",
             "2026-03-14 08:01:12 WARN  disco com 85% de uso", "2026-03-14 08:03:40 ERROR falha ao enviar relatorio: tempo esgotado",
             "2026-03-14 08:04:02 INFO  usuario lia entrou", "2026-03-14 08:05:17 ERROR arquivo config.ini nao encontrado",
             "2026-03-14 08:07:33 INFO  tarefa de limpeza concluida", "2026-03-14 08:10:09 WARN  memoria acima de 70%",
             "2026-03-14 08:12:45 ERROR conexao com o banco perdida", "2026-03-14 08:12:50 INFO  tentando reconectar",
             "2026-03-14 08:13:01 INFO  conexao com o banco restabelecida", "2026-03-14 08:20:30 ERROR falha ao gravar o cache: sem espaco",
             "2026-03-14 08:22:18 INFO  usuario beto saiu", "2026-03-14 08:30:00 WARN  certificado vence em 10 dias",
             "2026-03-14 08:41:27 ERROR timeout na fila de mensagens", "2026-03-14 08:50:00 INFO  rotina de backup agendada")
_ACESSOS = (("192.0.2.10", "09:00:01", "/index.html", 200), ("198.51.100.7", "09:00:05", "/produtos.html", 200), ("192.0.2.10", "09:00:09", "/contato.html", 200),
            ("203.0.113.25", "09:01:12", "/index.html", 200), ("198.51.100.7", "09:01:30", "/admin", 403), ("192.0.2.44", "09:02:03", "/index.html", 200),
            ("192.0.2.10", "09:02:41", "/produtos.html", 200), ("203.0.113.25", "09:03:15", "/sobre.html", 404), ("198.51.100.7", "09:03:59", "/admin", 403),
            ("192.0.2.44", "09:04:20", "/contato.html", 200), ("192.0.2.10", "09:05:02", "/index.html", 200), ("198.51.100.7", "09:05:44", "/admin", 403),
            ("192.0.2.99", "09:06:10", "/index.html", 200), ("203.0.113.25", "09:06:55", "/produtos.html", 200), ("192.0.2.10", "09:07:30", "/sobre.html", 200),
            ("192.0.2.10", "09:08:12", "/index.html", 200))
ACESSO_LOG = _t(*[f'{ip} - - [14/Mar/2026:{hora}] "GET {pagina}" {codigo}' for ip, hora, pagina, codigo in _ACESSOS])
SISTEMA_LOG = _t("Mar 14 08:00:00 treino kernel: sistema iniciado", "Mar 14 08:00:03 treino rede: interface eth0 ativa",
                 "Mar 14 08:02:10 treino disco: uso do volume em 85%", "Mar 14 08:15:42 treino servico: reinicio solicitado",
                 "Mar 14 08:15:48 treino servico: falha ao reiniciar o servico de impressao", "Mar 14 08:16:02 treino servico: servico de impressao ativo",
                 "Mar 14 08:40:00 treino cron: tarefa de limpeza executada", "Mar 14 08:55:12 treino disco: uso do volume em 87%")
_ARQUIVOS = {  # caminho dentro da casa -> texto (tudo inventado)
    "leiame.txt": _t("Bem-vindo ao terminal de treino!", "Aqui nada roda no seu computador: os arquivos existem so na memoria.",
                     "Explore com ls, cd e cat. Digite ajuda para ver os comandos."),
    ".perfil": _t("# arquivo escondido de configuracao do treino", "EDITOR=nano", "IDIOMA=pt_BR"),
    "documentos/lista.txt": LISTA, "documentos/notas.txt": NOTAS, "documentos/contatos.csv": CONTATOS,
    "logs/app.log": APP_LOG, "logs/acesso.log": ACESSO_LOG, "logs/sistema.log": SISTEMA_LOG,
    "scripts/backup.sh": _t("#!/bin/bash", "# copia a pasta documentos para a pasta backup", "cp -r ~/documentos ~/backup", 'echo "backup concluido"'),
    "scripts/limpar.sh": _t("#!/bin/bash", "# apaga os arquivos temporarios do projeto", "rm -f ~/projeto/temp/*.tmp", 'echo "limpeza concluida"'),
    "projeto/README.md": _t("# Projeto de exemplo", "Este projeto existe so para treinar comandos de terminal.", "- src: codigo", "- docs: documentacao",
                            "- temp: arquivos temporarios"),
    "projeto/config.ini": _t("[geral]", "nome=projeto-exemplo", "modo=treino", "[banco]", "host=servidor-exemplo", "porta=5432"),
    "projeto/src/main.py": _t("def principal():", '    print("ola, treino")', "", "", "principal()"),
    "projeto/src/util.py": _t("def somar(a, b):", "    return a + b"),
    "projeto/docs/guia.txt": _t("Guia rapido do projeto", "1. Leia o README.md", "2. Veja a pasta src", "3. Nao apague a pasta docs"),
    "projeto/temp/cache1.tmp": _t("dados temporarios 1"), "projeto/temp/cache2.tmp": _t("dados temporarios 2"),
    "projeto/temp/rascunho.tmp": _t("rascunho sem valor"), "projeto/temp/anotacoes.txt": _t("lembrete: revisar o guia antes de sexta"),
    "projeto/antigo/v1.txt": _t("versao 1 do documento"), "projeto/antigo/v2.txt": _t("versao 2 do documento"),
}
_MODOS = {"projeto/config.ini": 0o664}  # Os outros arquivos são 644 e as pastas 755
_PASTAS_VAZIAS = ("backup",)


def _sistema_novo():
    """O sistema de arquivos do começo de toda missão: sempre igual, nunca o disco do computador."""
    fs = {"/": No(True, "", 0o755, "root"), "/home": No(True, "", 0o755, "root"), CASA: No(True, "", 0o755)}
    for rel, texto in _ARQUIVOS.items():
        partes = rel.split("/")
        for k in range(1, len(partes)):
            fs.setdefault(_c("/".join(partes[:k])), No(True, "", 0o755))
        fs[_c(rel)] = No(False, texto, _MODOS.get(rel, 0o644))
    for rel in _PASTAS_VAZIAS:
        fs[_c(rel)] = No(True, "", 0o755)
    return fs


def _c(rel):
    return CASA + "/" + rel


# --- Caminhos, permissões e listagem ---
def _resolver(base, caminho):
    """Caminho absoluto e limpo (resolve . e ..) a partir da pasta `base`."""
    partes = [] if caminho.startswith("/") else [p for p in base.split("/") if p]
    for parte in caminho.split("/"):
        if parte in ("", "."):
            continue
        if parte == "..":
            if partes:
                partes.pop()
        else:
            partes.append(parte)
    return "/" + "/".join(partes)


def _pai(p):
    return p.rsplit("/", 1)[0] or "/"


def _nome(p):
    return p.rsplit("/", 1)[1]


def _juntar(pasta, nome):
    return ("" if pasta == "/" else pasta) + "/" + nome


def _abaixo(p, base):
    """p é a própria base ou está dentro dela. Confere a barra: /a/doc NÃO está dentro de /a/documentos."""
    return p == base or p.startswith(base.rstrip("/") + "/")


def _chave_nome(nome):
    return (nome.lstrip(".").lower(), nome)  # Como o ls: ignora o ponto e a caixa


def _filhos(fs, pasta):
    return [p for p in fs if p != "/" and _pai(p) == pasta]


def _motivo(fs, p):
    """Por que um caminho não abre: 'Not a directory' se alguma pasta do caminho é na verdade um arquivo."""
    while p != "/":
        p = _pai(p)
        no = fs.get(p)
        if no is not None and not no.pasta:
            return "Not a directory"
    return "No such file or directory"


def _pode(no, letra):
    """O usuário aluno pode ler (r), escrever (w) ou executar/entrar (x)? Vale o grupo do dono, ou 'outros' nos itens de root."""
    bits = no.modo >> 6 if no.dono == USUARIO else no.modo
    return bool(bits & {"r": 4, "w": 2, "x": 1}[letra])


def _letras(no):
    return ("d" if no.pasta else "-") + "".join(c if no.modo & (1 << (8 - k)) else "-" for k, c in enumerate("rwxrwxrwx"))


def _linhas(texto):
    """Linhas de um texto (só o \\n separa; a última sem quebra também conta)."""
    partes = texto.split("\n")
    if partes and partes[-1] == "":
        partes.pop()
    return partes


def _listar(fs, itens, longo, com_total):
    """Linhas do ls para itens = [(nome, nó, caminho)]."""
    if not longo:
        return [nome for nome, _, _ in itens]
    colunas = []
    for nome, no, p in itens:
        links = 2 + sum(fs[q].pasta for q in _filhos(fs, p)) if no.pasta else 1
        colunas.append((_letras(no), str(links), no.dono, str(no.tamanho()), nome))
    larg = [max(len(c[k]) for c in colunas) if colunas else 0 for k in range(4)]
    saida = [f"{c[0]} {c[1]:>{larg[1]}} {c[2]:<{larg[2]}} {c[2]:<{larg[2]}} {c[3]:>{larg[3]}} {DATA_FIXA} {c[4]}" for c in colunas]
    if com_total:
        saida.insert(0, "total " + str(sum(4 if no.pasta else 4 * -(-no.tamanho() // 4096) for _, no, _ in itens)))
    return saida


def _listar_pasta(fs, p, longo, todos):
    """O que o ls (-l, -a) mostra para a pasta `p`."""
    itens = [(_nome(q), fs[q], q) for q in sorted(_filhos(fs, p), key=lambda q: _chave_nome(_nome(q))) if todos or not _nome(q).startswith(".")]
    if todos:
        itens = [(".", fs[p], p), ("..", fs[_pai(p)], _pai(p))] + itens
    return _listar(fs, itens, longo, True)


# --- Ler a linha digitada ---
Palavra = namedtuple("Palavra", "texto livre")  # livre: nada foi posto entre aspas nem escapado (só então ~ e * valem)
_VARIAVEL = r"\$[\w{(?@*#!$-]"  # $ seguido de algo que o bash trocaria por um valor


def _sintaxe(token):
    return ErroComando(f"bash: syntax error near unexpected token `{token}'")


def ler_linha(linha):
    """Quebra a linha em palavras (Palavra) e operadores ('|', '>', '>>'). Aspas simples e duplas e a barra invertida protegem o que vem dentro; # começa
    um comentário. O que o treino não entende (; & < ( ) { } ` e variáveis como $HOME) levanta ErroComando com uma explicação."""
    pecas, buf, ativo, livre, i = [], [], False, True, 0

    def fechar():
        nonlocal buf, ativo, livre
        if ativo:
            texto = "".join(buf)
            if livre and (texto == "~" or texto.startswith("~/")):
                texto = CASA + texto[1:]
            pecas.append(Palavra(texto, livre))
        buf, ativo, livre = [], False, True

    while i < len(linha):
        c = linha[i]
        if c in " \t":
            fechar()
        elif c == "#" and not ativo:
            break
        elif c == "'":
            fim = linha.find("'", i + 1)
            if fim < 0:
                raise ErroComando(["bash: unexpected EOF while looking for matching `''", "bash: syntax error: unexpected end of file"])
            buf.append(linha[i + 1:fim])
            ativo, livre, i = True, False, fim
        elif c == '"':
            i += 1
            while i < len(linha) and linha[i] != '"':
                if re.match(_VARIAVEL, linha[i:i + 2]):
                    raise ErroComando("bash: variáveis ($NOME) não são suportadas neste treino. Use ~ para a sua casa.")
                if linha[i] == "\\" and linha[i + 1:i + 2] in ('"', "\\"):
                    i += 1
                buf.append(linha[i])
                i += 1
            if i >= len(linha):
                raise ErroComando(["bash: unexpected EOF while looking for matching `\"'", "bash: syntax error: unexpected end of file"])
            ativo, livre = True, False
        elif c == "\\":
            if i + 1 >= len(linha):
                raise ErroComando("bash: barra invertida no fim da linha não é suportada neste treino")
            buf.append(linha[i + 1])
            ativo, livre, i = True, False, i + 1
        elif c == "|":
            if linha[i + 1:i + 2] == "|":
                raise ErroComando("bash: não suportado neste treino: ||")
            fechar()
            pecas.append("|")
        elif c == ">":
            if ativo and livre and buf in (["1"], ["2"]):
                raise ErroComando(f"bash: redirecionar a saída de erro ({buf[0]}>) não é suportado neste treino")
            fechar()
            duplo = linha[i + 1:i + 2] == ">"
            pecas.append(">>" if duplo else ">")
            i += duplo
        elif re.match(_VARIAVEL, linha[i:i + 2]):
            raise ErroComando("bash: variáveis ($NOME) não são suportadas neste treino. Use ~ para a sua casa.")
        elif c in ";&<`(){}":
            raise ErroComando(f"bash: não suportado neste treino: {c * 2 if c == '&' and linha[i + 1:i + 2] == '&' else c}")
        else:
            buf.append(c)
            ativo = True
        i += 1
    fechar()
    return pecas


def montar_comandos(pecas):
    """(comandos, redirecionamento): `comandos` é uma lista de listas de Palavra (um por trecho do pipe); o redirecionamento, (op, Palavra) ou None,
    só vale no fim da linha."""
    comandos, atual, redir, i = [], [], None, 0
    so_no_fim = ErroComando("bash: não suportado neste treino: o redirecionamento (> ou >>) só vale no fim da linha")
    while i < len(pecas):
        peca, i = pecas[i], i + 1
        if peca == "|":
            if redir:
                raise so_no_fim
            if not atual:
                raise _sintaxe("|")
            comandos.append(atual)
            atual = []
        elif peca in (">", ">>"):
            if redir:
                raise so_no_fim
            if not atual and comandos:
                raise _sintaxe(peca)
            if i >= len(pecas):
                raise _sintaxe("newline")
            if isinstance(pecas[i], str):
                raise _sintaxe(pecas[i])
            redir, i = (peca, pecas[i]), i + 1
        else:
            if redir:
                raise so_no_fim
            atual.append(peca)
    if comandos and not atual:
        raise ErroComando("bash: syntax error: unexpected end of file")
    if atual or redir:
        comandos.append(atual)
    return comandos, redir


def _casa_nome(padrao, nome):
    """Curinga do shell e do find: * vale por qualquer sequência de letras (sem expressão regular: o tempo é sempre curto)."""
    p = n = 0
    estrela, marca = -1, 0
    while n < len(nome):
        if p < len(padrao) and padrao[p] == "*":
            estrela, marca = p, n
            p += 1
        elif p < len(padrao) and padrao[p] == nome[n]:
            p, n = p + 1, n + 1
        elif estrela >= 0:
            marca += 1
            p, n = estrela + 1, marca
        else:
            return False
    while p < len(padrao) and padrao[p] == "*":
        p += 1
    return p == len(padrao)


# --- Opções e entradas dos comandos ---
def _opcoes(cmd, args, validas="", com_valor=""):
    """Separa as opções (-l, -la, -n 3) dos operandos. Opção que o treino não tem vira ErroComando em português; -- encerra as opções."""
    flags, operandos, fim, i = {}, [], False, 0
    while i < len(args):
        a, i = args[i], i + 1
        if fim or a == "-" or not a.startswith("-"):
            operandos.append(a)
        elif a == "--":
            fim = True
        elif a.startswith("--"):
            raise ErroComando(f"{cmd}: opção '{a}' não suportada neste treino. Digite ajuda")
        else:
            for k, letra in enumerate(a[1:]):
                if letra in com_valor:
                    valor = a[k + 2:]
                    if not valor:
                        if i >= len(args):
                            raise ErroComando([f"{cmd}: option requires an argument -- '{letra}'", f"Try '{cmd} --help' for more information."])
                        valor, i = args[i], i + 1
                    flags[letra] = valor
                    break
                if letra not in validas:
                    raise ErroComando(f"{cmd}: opção '-{letra}' não suportada neste treino. Digite ajuda")
                flags[letra] = True
    return flags, operandos


def _falta(cmd, o_que):
    return ErroComando([f"{cmd}: {o_que}", f"Try '{cmd} --help' for more information."])


def _fontes(s, cmd, ops, entrada):
    """[(nome, texto)] de cada arquivo (ou da entrada do pipe) e as mensagens dos que não deu para ler. O que foi lido fica em s.leu."""
    if not ops or ops == ["-"]:
        if entrada is None:
            raise ErroComando(f"{cmd}: sem arquivo e sem pipe: este treino não espera por digitação. Dê um arquivo ou use |")
        return [(None, entrada)], []
    fontes, erros = [], []
    for a in ops:
        p = _resolver(s.cwd, a)
        no = s.fs.get(p)
        if no is None:
            erros.append(f"{cmd}: {a}: {_motivo(s.fs, p)}")
        elif no.pasta:
            erros.append(f"{cmd}: {a}: Is a directory")
        elif not _pode(no, "r"):
            erros.append(f"{cmd}: {a}: Permission denied")
        else:
            s.leu.add(p)
            fontes.append((a, no.texto))
    return fontes, erros


# --- Os comandos: cada um recebe (sessão, argumentos, entrada do pipe) e devolve (saída, [mensagens de erro]) ---
def _pwd(s, args, entrada):
    _opcoes("pwd", args)
    return s.cwd + "\n", []


def _ls(s, args, entrada):
    f, ops = _opcoes("ls", args, "la")
    erros, arquivos, pastas = [], [], []
    for a in ops or ["."]:
        p = _resolver(s.cwd, a)
        no = s.fs.get(p)
        if no is None:
            erros.append(f"ls: cannot access '{a}': {_motivo(s.fs, p)}")
        elif no.pasta and not _pode(no, "r"):
            erros.append(f"ls: cannot open directory '{a}': Permission denied")
        elif no.pasta:
            pastas.append((a, p))
        else:
            arquivos.append((a, no, p))
    blocos = []
    if arquivos:
        blocos.append(_listar(s.fs, sorted(arquivos, key=lambda x: _chave_nome(x[0])), f.get("l"), False))
    for a, p in sorted(pastas, key=lambda x: _chave_nome(x[0])):  # O ls também ordena o que foi pedido: primeiro os arquivos, depois as pastas
        titulo = [a + ":"] if len(ops) > 1 else []
        blocos.append(titulo + _listar_pasta(s.fs, p, f.get("l"), f.get("a")))
    linhas = []
    for bloco in blocos:
        linhas += ([""] if linhas else []) + bloco
    return _t(*linhas), erros


def _cd(s, args, entrada):
    if len(args) > 1:
        raise ErroComando("bash: cd: too many arguments")
    alvo = args[0] if args else CASA
    if alvo.startswith("-"):
        raise ErroComando(f"bash: cd: {alvo}: não suportado neste treino")
    p = _resolver(s.cwd, alvo)
    no = s.fs.get(p)
    if no is None:
        raise ErroComando(f"bash: cd: {alvo}: {_motivo(s.fs, p)}")
    if not no.pasta:
        raise ErroComando(f"bash: cd: {alvo}: Not a directory")
    if not _pode(no, "x"):
        raise ErroComando(f"bash: cd: {alvo}: Permission denied")
    s.cwd = p
    return "", []


def _cat(s, args, entrada):
    _, ops = _opcoes("cat", args)
    fontes, erros = _fontes(s, "cat", ops, entrada)
    return "".join(texto for _, texto in fontes), erros


def _numero_de_linhas(cmd, valor):
    if cmd == "tail" and re.fullmatch(r"\+\d+", valor):
        return int(valor[1:]), True
    if not re.fullmatch(r"\d{1,9}", valor):
        raise ErroComando(f"{cmd}: invalid number of lines: '{valor}'")
    return int(valor), False


def _cabeca_ou_cauda(s, cmd, args, entrada):
    args = [x for k, a in enumerate(args) for x in (("-n", a[1:]) if re.fullmatch(r"-\d+", a) and (k == 0 or args[k - 1] != "-n") else (a,))]  # head -3 vale como head -n 3
    f, ops = _opcoes(cmd, args, "", "n")
    n, a_partir_de = _numero_de_linhas(cmd, f.get("n", "10"))
    fontes, erros = _fontes(s, cmd, ops, entrada)
    saida = []
    for k, (nome, texto) in enumerate(fontes):
        linhas = _linhas(texto)
        if len(fontes) > 1:
            saida += ([""] if k else []) + [f"==> {nome} <=="]
        if cmd == "head":
            saida += linhas[:n]
        else:
            saida += linhas[max(n - 1, 0):] if a_partir_de else (linhas[-n:] if n else [])
    return _t(*saida), erros


def _head(s, args, entrada):
    return _cabeca_ou_cauda(s, "head", args, entrada)


def _tail(s, args, entrada):
    return _cabeca_ou_cauda(s, "tail", args, entrada)


def _wc(s, args, entrada):
    f, ops = _opcoes("wc", args, "lwc")
    colunas = [c for c in "lwc" if f.get(c)] or ["l", "w", "c"]
    fontes, erros = _fontes(s, "wc", ops, entrada)
    linhas = [(nome, [{"l": texto.count("\n"), "w": len(texto.split()), "c": len(texto.encode("utf-8"))}[c] for c in colunas]) for nome, texto in fontes]
    if len(linhas) > 1:
        linhas.append(("total", [sum(valores[k] for _, valores in linhas) for k in range(len(colunas))]))
    largura = 0 if len(colunas) == 1 else 7 if fontes and fontes[0][0] is None else max([len(str(v)) for _, valores in linhas for v in valores] or [1])
    saida = [" ".join(f"{v:>{largura}}" for v in valores) + (f" {nome}" if nome else "") for nome, valores in linhas]
    return _t(*saida), erros


def _compilar(padrao):
    """Padrão do grep: texto simples com ^ (começo da linha), $ (fim), . (uma letra qualquer) e x* (zero ou mais x). A barra invertida torna o próximo
    símbolo comum. Devolve (começo, fim, [(qualquer, letra, estrela)])."""
    comeco = padrao.startswith("^")
    corpo = padrao[1:] if comeco else padrao
    fim = corpo.endswith("$") and not corpo.endswith("\\$")
    corpo = corpo[:-1] if fim else corpo
    itens, i = [], 0
    while i < len(corpo):
        if corpo[i] == "\\" and i + 1 < len(corpo):
            itens.append([False, corpo[i + 1], False])
            i += 2
        else:
            itens.append([corpo[i] == ".", corpo[i], False])
            i += 1
        if i < len(corpo) and corpo[i] == "*":
            itens[-1][2] = True
            i += 1
    return comeco, fim, itens


def _procura(programa, linha):
    """A linha tem um trecho que casa com o padrão? Simula todos os caminhos de uma vez (não existe padrão que demore muito)."""
    comeco, fim, itens = programa
    n = len(itens)

    def fechar(estados):  # Um item com * pode ser pulado
        achados, pilha = set(estados), list(estados)
        while pilha:
            k = pilha.pop()
            if k < n and itens[k][2] and k + 1 not in achados:
                achados.add(k + 1)
                pilha.append(k + 1)
        return achados

    atuais = fechar({0})
    if n in atuais and not fim:
        return True
    for letra in linha:
        proximos = {k if itens[k][2] else k + 1 for k in atuais if k < n and (itens[k][0] or itens[k][1] == letra)}
        if not comeco:
            proximos.add(0)
        atuais = fechar(proximos)
        if n in atuais and not fim:
            return True
    return n in atuais


def _arvore(fs, p):
    """Os caminhos de p para baixo, pasta antes do que há dentro e em ordem de nome (a mesma sempre)."""
    pilha, achados = [p], []
    while pilha:
        q = pilha.pop()
        achados.append(q)
        if fs[q].pasta:
            pilha += sorted(_filhos(fs, q), key=lambda x: _chave_nome(_nome(x)), reverse=True)
    return achados


def _grep(s, args, entrada):
    f, ops = _opcoes("grep", args, "incvr")
    if not ops:
        raise ErroComando(["Usage: grep [OPTION]... PATTERNS [FILE]...", "Try 'grep --help' for more information."])
    padrao, alvos = ops[0], ops[1:]
    programa = _compilar(padrao.lower() if f.get("i") else padrao)
    fontes, erros, com_nome = [], [], len(alvos) > 1
    if f.get("r"):
        com_nome = com_nome or not alvos or any(s.fs.get(_resolver(s.cwd, a)) is not None and s.fs[_resolver(s.cwd, a)].pasta for a in alvos)
        for a in alvos or ["."]:
            p = _resolver(s.cwd, a)
            no = s.fs.get(p)
            if no is None or not no.pasta:
                dados, avisos = _fontes(s, "grep", [a], None)
                fontes, erros = fontes + dados, erros + avisos
                continue
            prefixo = "" if not alvos else a.rstrip("/") + "/" if a != "/" else "/"
            for q in _arvore(s.fs, p)[1:]:
                if not s.fs[q].pasta:
                    dados, avisos = _fontes(s, "grep", [q], None)
                    fontes += [(prefixo + q[len(p.rstrip("/")) + 1:], texto) for _, texto in dados]
                    erros += avisos
    else:
        fontes, erros = _fontes(s, "grep", alvos, entrada)
    saida = []
    for nome, texto in fontes:
        achadas = [(k, linha) for k, linha in enumerate(_linhas(texto), 1) if _procura(programa, linha.lower() if f.get("i") else linha) != bool(f.get("v"))]
        prefixo = f"{nome}:" if com_nome and nome else ""
        if f.get("c"):
            saida.append(f"{prefixo}{len(achadas)}")
        else:
            saida += [prefixo + (f"{k}:" if f.get("n") else "") + linha for k, linha in achadas]
    return _t(*saida), erros


def _echo(s, args, entrada):
    if args and re.fullmatch(r"-[neE]+", args[0]):
        raise ErroComando(f"echo: opção '{args[0]}' não suportada neste treino. Digite ajuda")
    return " ".join(args) + "\n", []


def _mkdir(s, args, entrada):
    f, ops = _opcoes("mkdir", args, "p")
    if not ops:
        raise _falta("mkdir", "missing operand")
    erros = []
    for a in ops:
        p = _resolver(s.cwd, a)
        if p in s.fs:
            if not (f.get("p") and s.fs[p].pasta):
                erros.append(f"mkdir: cannot create directory '{a}': File exists")
            continue
        faltam, q = [], p
        while q not in s.fs:
            faltam.append(q)
            q = _pai(q)
        if not s.fs[q].pasta:
            erros.append(f"mkdir: cannot create directory '{a}': Not a directory")
        elif len(faltam) > 1 and not f.get("p"):
            erros.append(f"mkdir: cannot create directory '{a}': No such file or directory")
        elif not _pode(s.fs[q], "w"):
            erros.append(f"mkdir: cannot create directory '{a}': Permission denied")
        elif len(s.fs) + len(faltam) > LIMITE_NOS:
            erros.append(f"mkdir: cannot create directory '{a}': No space left on device")
        else:
            for d in reversed(faltam):
                s.fs[d] = No(True, "", 0o755)
    return "", erros


def _touch(s, args, entrada):
    _, ops = _opcoes("touch", args)
    if not ops:
        raise _falta("touch", "missing file operand")
    erros = []
    for a in ops:
        p = _resolver(s.cwd, a)
        pai = s.fs.get(_pai(p))
        if p in s.fs:
            continue
        if pai is None or not pai.pasta:
            erros.append(f"touch: cannot touch '{a}': {_motivo(s.fs, p)}")
        elif not _pode(pai, "w"):
            erros.append(f"touch: cannot touch '{a}': Permission denied")
        elif len(s.fs) >= LIMITE_NOS:
            erros.append(f"touch: cannot touch '{a}': No space left on device")
        else:
            s.fs[p] = No(False, "", 0o644)
    return "", erros


def _destino_final(s, a, destino):
    """(caminho final, texto como o usuário o vê) de copiar/mover `a` para `destino`: dentro dele se for uma pasta, senão o próprio destino."""
    po, pd = _resolver(s.cwd, a), _resolver(s.cwd, destino)
    no = s.fs.get(pd)
    if no is not None and no.pasta:
        return _juntar(pd, _nome(po)), destino.rstrip("/") + "/" + _nome(po)
    return pd, destino


def _cp(s, args, entrada):
    f, ops = _opcoes("cp", args, "rR")
    if not ops:
        raise _falta("cp", "missing file operand")
    if len(ops) == 1:
        raise _falta("cp", f"missing destination file operand after '{ops[0]}'")
    *origens, destino = ops
    nd = s.fs.get(_resolver(s.cwd, destino))
    if len(origens) > 1 and (nd is None or not nd.pasta):
        raise ErroComando(f"cp: target '{destino}' is not a directory")
    erros = []
    for a in origens:
        po = _resolver(s.cwd, a)
        no = s.fs.get(po)
        final, exibido = _destino_final(s, a, destino)
        alvo, pai = s.fs.get(final), s.fs.get(_pai(final))
        if no is None:
            erros.append(f"cp: cannot stat '{a}': {_motivo(s.fs, po)}")
        elif no.pasta and not (f.get("r") or f.get("R")):
            erros.append(f"cp: -r not specified; omitting directory '{a}'")
        elif not no.pasta and not _pode(no, "r"):
            erros.append(f"cp: cannot open '{a}' for reading: Permission denied")
        elif po == final:
            erros.append(f"cp: '{a}' and '{exibido}' are the same file")
        elif no.pasta and _abaixo(final, po):
            erros.append(f"cp: cannot copy a directory, '{a}', into itself, '{exibido}'")
        elif alvo is not None and no.pasta != alvo.pasta:
            erros.append(f"cp: cannot overwrite {'non-directory' if no.pasta else 'directory'} '{exibido}' with {'directory' if no.pasta else 'non-directory'}"
                         + (f" '{a}'" if no.pasta else ""))
        elif pai is None or not pai.pasta:
            erros.append(f"cp: cannot create {'directory' if no.pasta else 'regular file'} '{exibido}': {_motivo(s.fs, final)}")
        elif not _pode(pai, "w"):
            erros.append(f"cp: cannot create {'directory' if no.pasta else 'regular file'} '{exibido}': Permission denied")
        else:
            pares = [(q, final + q[len(po):]) for q in _arvore(s.fs, po)]
            if any(novo in s.fs and s.fs[novo].pasta != s.fs[q].pasta for q, novo in pares):
                erros.append(f"cp: cannot overwrite '{exibido}': um arquivo e uma pasta com o mesmo nome")
                continue
            if len(s.fs) + sum(novo not in s.fs for _, novo in pares) > LIMITE_NOS:
                erros.append(f"cp: cannot create regular file '{exibido}': No space left on device")
                continue
            for q, novo in pares:
                origem = s.fs[q]
                if novo in s.fs:
                    if not origem.pasta:
                        s.fs[novo].texto = origem.texto
                else:
                    s.fs[novo] = No(origem.pasta, origem.texto, origem.modo & ~0o022)
    return "", erros


def _mv(s, args, entrada):
    _, ops = _opcoes("mv", args)
    if not ops:
        raise _falta("mv", "missing file operand")
    if len(ops) == 1:
        raise _falta("mv", f"missing destination file operand after '{ops[0]}'")
    *origens, destino = ops
    nd = s.fs.get(_resolver(s.cwd, destino))
    if len(origens) > 1 and (nd is None or not nd.pasta):
        raise ErroComando(f"mv: target '{destino}' is not a directory")
    erros = []
    for a in origens:
        po = _resolver(s.cwd, a)
        no = s.fs.get(po)
        final, exibido = _destino_final(s, a, destino)
        alvo, pai = s.fs.get(final), s.fs.get(_pai(final))
        if no is None:
            erros.append(f"mv: cannot stat '{a}': {_motivo(s.fs, po)}")
        elif po in PROTEGIDOS or _abaixo(s.cwd, po):
            erros.append(f"mv: operação recusada neste treino: '{a}' é uma pasta protegida ou a pasta em que você está (saia dela com cd antes)")
        elif po == final:
            erros.append(f"mv: '{a}' and '{exibido}' are the same file")
        elif no.pasta and _abaixo(final, po):
            erros.append(f"mv: cannot move '{a}' to a subdirectory of itself, '{exibido}'")
        elif alvo is not None and no.pasta and not alvo.pasta:
            erros.append(f"mv: cannot overwrite non-directory '{exibido}' with directory '{a}'")
        elif alvo is not None and alvo.pasta and not no.pasta:
            erros.append(f"mv: cannot overwrite directory '{exibido}' with non-directory")
        elif alvo is not None and alvo.pasta and _filhos(s.fs, final):
            erros.append(f"mv: cannot move '{a}' to '{exibido}': Directory not empty")
        elif pai is None or not pai.pasta:
            erros.append(f"mv: cannot move '{a}' to '{exibido}': {_motivo(s.fs, final)}")
        elif not _pode(pai, "w") or not _pode(s.fs[_pai(po)], "w"):
            erros.append(f"mv: cannot move '{a}' to '{exibido}': Permission denied")
        else:
            movidos = {q: s.fs.pop(q) for q in [q for q in s.fs if _abaixo(q, po)]}
            s.fs.pop(final, None)
            for q, item in movidos.items():
                s.fs[final + q[len(po):]] = item
    return "", erros


def _rm(s, args, entrada):
    f, ops = _opcoes("rm", args, "rRf")
    recursivo, forcar = f.get("r") or f.get("R"), f.get("f")
    if not ops:
        if forcar:
            return "", []
        raise _falta("rm", "missing operand")
    erros = []
    for a in ops:
        p = _resolver(s.cwd, a)
        no = s.fs.get(p)
        if a.rstrip("/").rsplit("/", 1)[-1] in (".", ".."):
            erros.append(f"rm: refusing to remove '.' or '..' directory: skipping '{a}'")
        elif no is None:
            if not forcar:
                erros.append(f"rm: cannot remove '{a}': {_motivo(s.fs, p)}")
        elif no.pasta and not recursivo:
            erros.append(f"rm: cannot remove '{a}': Is a directory")
        elif p in PROTEGIDOS:
            erros.append(f"rm: operação recusada neste treino: '{a}' não pode ser apagado (num computador de verdade, isso destruiria o sistema)")
        elif _abaixo(s.cwd, p):
            erros.append(f"rm: operação recusada neste treino: '{a}' é a pasta em que você está (ou contém ela). Saia dela com cd antes")
        elif not _pode(s.fs[_pai(p)], "w"):
            erros.append(f"rm: cannot remove '{a}': Permission denied")
        else:
            for q in [q for q in s.fs if _abaixo(q, p)]:
                del s.fs[q]
    return "", erros


def _aplicar_modo(modo, texto):
    """O modo (número) depois de aplicar `texto` (755, u+x, g-w, a=r, go-w, u=rwx,go=rx...), ou None se o treino não entende esse texto."""
    if re.fullmatch(r"[0-7]{3}", texto):
        return int(texto, 8)
    for parte in texto.split(","):
        achou = re.fullmatch(r"([ugoa]*)([-+=])([rwx]*)", parte)
        if not achou:
            return None
        quem, operador, letras = achou.groups()
        bits = sum({"r": 4, "w": 2, "x": 1}[c] for c in set(letras))
        classes = "ugo" if not quem or "a" in quem else quem
        umask = 0o022 if not quem and operador != "-" else 0  # Sem "quem", + e = respeitam a umask comum do Linux (022)
        for c in set(classes):
            desloc = {"u": 6, "g": 3, "o": 0}[c]
            if operador == "+":
                modo |= (bits << desloc) & ~umask
            elif operador == "-":
                modo &= ~(bits << desloc)
            else:
                modo = (modo & ~(7 << desloc)) | ((bits << desloc) & ~umask)
    return modo


def _chmod(s, args, entrada):
    if args and re.fullmatch(r"-[A-Za-z]+", args[0]) and re.search(r"[^rwxugoa-]", args[0]):
        raise ErroComando(f"chmod: opção '{args[0]}' não suportada neste treino. Digite ajuda")
    if not args:
        raise _falta("chmod", "missing operand")
    if len(args) == 1:
        raise _falta("chmod", f"missing operand after '{args[0]}'")
    if _aplicar_modo(0, args[0]) is None:
        raise _falta("chmod", f"invalid mode: '{args[0]}'")
    erros = []
    for a in args[1:]:
        no = s.fs.get(_resolver(s.cwd, a))
        if no is None:
            erros.append(f"chmod: cannot access '{a}': {_motivo(s.fs, _resolver(s.cwd, a))}")
        elif no.dono != USUARIO:
            erros.append(f"chmod: changing permissions of '{a}': Operation not permitted")
        else:
            no.modo = _aplicar_modo(no.modo, args[0])
    return "", erros


def _chave_numerica(linha):
    achou = re.match(r"\s*([-+]?\d+(?:\.\d+)?)", linha)
    return (float(achou.group(1)) if achou else 0.0, linha)  # Sem número vale 0; empate desempata pela linha inteira, como o sort


def _sort(s, args, entrada):
    f, ops = _opcoes("sort", args, "rn")
    fontes, erros = _fontes(s, "sort", ops, entrada)
    # shortcut: ordem simples por letras (maiúsculas antes das minúsculas); o sort de um Linux de verdade segue o idioma do sistema
    linhas = sorted((l for _, texto in fontes for l in _linhas(texto)), key=_chave_numerica if f.get("n") else None, reverse=bool(f.get("r")))
    return _t(*linhas), erros


def _uniq(s, args, entrada):
    f, ops = _opcoes("uniq", args, "c")
    if len(ops) > 1:
        raise ErroComando("uniq: o treino aceita só um arquivo de entrada (sem arquivo de saída)")
    fontes, erros = _fontes(s, "uniq", ops, entrada)
    grupos = []
    for _, texto in fontes:
        for linha in _linhas(texto):
            if grupos and grupos[-1][0] == linha:
                grupos[-1][1] += 1
            else:
                grupos.append([linha, 1])
    return _t(*[f"{n:>7} {linha}" if f.get("c") else linha for linha, n in grupos]), erros


def _lista_de_campos(lista):
    """'1', '1,3', '2-4', '2-' ou '-3' viram faixas (início, fim ou None)."""
    faixas = []
    for parte in lista.split(","):
        achou = re.fullmatch(r"(\d{0,6})(-?)(\d{0,6})", parte)
        if not achou or not (achou.group(1) or achou.group(3)):
            raise ErroComando(f"cut: invalid field value '{lista}'")
        ini = int(achou.group(1) or 1)
        fim = (int(achou.group(3)) if achou.group(3) else None) if achou.group(2) else ini
        if ini == 0 or fim == 0:
            raise _falta("cut", "fields are numbered from 1")
        faixas.append((ini, fim))
    return faixas


def _cut(s, args, entrada):
    f, ops = _opcoes("cut", args, "", "df")
    if "f" not in f:
        raise _falta("cut", "you must specify a list of bytes, characters, or fields")
    delimitador = f.get("d", "\t")
    if len(delimitador) != 1:
        raise _falta("cut", "the delimiter must be a single character")
    faixas = _lista_de_campos(f["f"])
    fontes, erros = _fontes(s, "cut", ops, entrada)
    saida = []
    for _, texto in fontes:
        for linha in _linhas(texto):
            if delimitador not in linha:
                saida.append(linha)  # Sem o separador a linha vai inteira, como no cut de verdade
                continue
            partes = linha.split(delimitador)
            saida.append(delimitador.join(p for k, p in enumerate(partes, 1) if any(ini <= k and (fim is None or k <= fim) for ini, fim in faixas)))
    return _t(*saida), erros


def _find(s, args, entrada):
    caminhos, nome, tipo, i = [], None, None, 0
    while i < len(args) and not args[i].startswith("-"):
        caminhos.append(args[i])
        i += 1
    while i < len(args):
        a = args[i]
        if a in ("-name", "-type"):
            if i + 1 >= len(args):
                raise ErroComando(f"find: missing argument to `{a}'")
            valor, i = args[i + 1], i + 2
            if a == "-name":
                nome = valor
            elif valor in ("f", "d"):
                tipo = valor
            else:
                raise ErroComando(f"find: Unknown argument to -type: {valor}")
        elif a.startswith("-"):
            raise ErroComando(f"find: opção '{a}' não suportada neste treino (só -name e -type). Digite ajuda")
        else:
            raise ErroComando(f"find: paths must precede expression: `{a}'")
    saida, erros = [], []
    for a in caminhos or ["."]:
        p = _resolver(s.cwd, a)
        if p not in s.fs:
            erros.append(f"find: '{a}': {_motivo(s.fs, p)}")
            continue
        topo = a.rstrip("/")
        for q in _arvore(s.fs, p):
            sufixo = q[len(p.rstrip("/")):]
            nome_do_item = _nome(q) if q != p else (topo.rsplit("/", 1)[-1] or "/")
            if (nome is None or _casa_nome(nome, nome_do_item)) and (tipo is None or s.fs[q].pasta == (tipo == "d")):
                saida.append((topo + sufixo) or "/")
    return _t(*saida), erros


def texto_de_ajuda():
    """O que o comando ajuda (e o botão 'Comandos aceitos') mostra: a lista fechada do que o treino entende."""
    return _t(
        "Comandos que este terminal de treino entende:",
        "  pwd                      mostra a pasta atual",
        "  ls [-l] [-a] [pasta]     lista, um nome por linha; -l mostra detalhes e -a inclui os escondidos (.nome)",
        "  cd [pasta]               entra numa pasta (.. sobe, ~ ou nada = sua casa)",
        "  cat arquivo...           mostra o conteúdo",
        "  head / tail [-n N] arq   as primeiras / últimas N linhas (padrão 10; tail -n +2 pula a primeira)",
        "  wc [-l] [-w] [-c] arq    conta linhas, palavras e bytes",
        "  grep [-i -n -c -v -r] texto arq...",
        "                           procura linhas; o texto aceita só ^ (começo) $ (fim) . (uma letra) e *; o resto vale como letra comum",
        "  echo texto               escreve o texto (com > ou >> grava num arquivo)",
        "  mkdir [-p] pasta         cria pastas (-p cria também as de cima)",
        "  touch arquivo            cria arquivo vazio",
        "  cp [-r] origem destino   copia (-r para pastas)",
        "  mv origem destino        move ou renomeia",
        "  rm [-r] [-f] alvo        apaga. Não existe lixeira: apagou, sumiu",
        "  chmod modo arquivo       modo em octal de 3 dígitos (755) ou em letras (u+x, g-w, a=r, go-w, u=rwx,go=rx)",
        "  sort [-r] [-n]           ordena as linhas (-r inverte, -n ordena como número)",
        "  uniq [-c]                junta linhas iguais VIZINHAS (use depois do sort); -c conta",
        "  cut -d X -f N            pega colunas separadas por X (ex.: cut -d, -f1,3)",
        "  find [pasta] [-name 'padrão'] [-type f|d]",
        "                           procura por nome (o * vale por qualquer coisa; ponha o padrão entre aspas)",
        "  ajuda                    mostra esta lista",
        "",
        "Aceita: aspas simples e duplas, o pipe | entre comandos, > e >> no fim da linha, ~ para a sua casa e * no último pedaço do caminho (logs/*.log).",
        "Não aceita: ; && || & < `, variáveis ($HOME), ? e [ ] como curinga, sudo, programas de verdade. Se um script tem permissão de execução, ./script só",
        "avisa que o treino não executa nada.",
        "Limites: 300 letras por linha digitada, 200 linhas de saída por comando (cada uma com até 1000 letras), 500 arquivos e pastas, 8000 letras por arquivo.",
        "O sort e o ls ordenam por letra simples; no seu Linux a ordem pode variar com o idioma. Os comandos de verdade têm muito mais opções: veja o man.")


COMANDOS = {"pwd": _pwd, "ls": _ls, "cd": _cd, "cat": _cat, "head": _head, "tail": _tail, "wc": _wc, "grep": _grep, "echo": _echo, "mkdir": _mkdir,
            "touch": _touch, "cp": _cp, "mv": _mv, "rm": _rm, "chmod": _chmod, "sort": _sort, "uniq": _uniq, "cut": _cut, "find": _find,
            "ajuda": lambda s, args, entrada: (texto_de_ajuda(), [])}


# --- A sessão: uma tentativa de uma missão ---
def _cortar(linhas):
    linhas = [l if len(l) <= LIMITE_LARGURA else l[:LIMITE_LARGURA] + "…" for l in linhas]  # Um echo com muitos * pode fazer uma linha enorme
    if len(linhas) <= LIMITE_SAIDA:
        return linhas
    return linhas[:LIMITE_SAIDA] + [f"... (saída cortada: mais de {LIMITE_SAIDA} linhas; use head, grep ou um pipe | para filtrar)"]


class Sessao:
    """Uma tentativa de uma missão: o sistema de arquivos de mentira (só dela), a pasta atual, o que apareceu no terminal e as dicas já usadas. Cada sessão
    nasce de um sistema de arquivos limpo e igual; as dicas e a solução vistas continuam contando mesmo depois de Recomeçar."""
    def __init__(self, missao_id):
        self.missao = missao(missao_id)
        self.dicas, self.viu_solucao, self.historico = 0, False, []
        self.recomecar()

    def recomecar(self):
        self.fs, self.cwd, self.terminal = _sistema_novo(), CASA, []
        self.saida, self.comandos, self.leu, self.cwd_antes, self.resolvida = "", [], set(), CASA, False

    def prompt(self):
        caminho = "~" + self.cwd[len(CASA):] if _abaixo(self.cwd, CASA) else self.cwd
        return f"{USUARIO}@{MAQUINA}:{caminho}$ "

    def executar(self, linha):
        """Roda uma linha digitada e devolve o que apareceu no terminal (a linha com o prompt e a resposta). Nada aqui toca no computador."""
        texto = linha if isinstance(linha, str) else ""
        if not texto.strip():
            return ""
        self.historico = (self.historico + [texto[:LIMITE_LINHA]])[-LIMITE_HISTORICO:]
        self.saida, self.comandos, self.leu, self.cwd_antes = "", [], set(), self.cwd
        eco = self.prompt() + texto[:LIMITE_LINHA] + ("…" if len(texto) > LIMITE_LINHA else "")
        try:
            self.saida, erros = self._rodar(texto)
        except ErroComando as erro:
            erros = erro.linhas
        except Exception:  # Rede de segurança: um defeito aqui nunca derruba a janela nem o celular
            erros = ["bash: erro interno neste treino; se o terminal ficar estranho, use Recomeçar."]
        novas = [eco] + _cortar(erros + _linhas(self.saida))  # shortcut: as mensagens de erro saem antes da saída normal (no Linux de verdade elas se misturam na ordem)
        self.terminal = (self.terminal + novas)[-LIMITE_TERMINAL:]
        return "\n".join(novas)

    def _rodar(self, texto):
        if len(texto) > LIMITE_LINHA:
            raise ErroComando(f"bash: linha longa demais para este treino (máximo {LIMITE_LINHA} letras)")
        if any(ord(c) < 32 and c != "\t" or ord(c) == 127 for c in texto):
            raise ErroComando("bash: caractere de controle não suportado neste treino")
        comandos, redir = montar_comandos(ler_linha(texto))
        if not comandos:
            return "", []
        expandidos = [[a for palavra in seg for a in self._expandir(palavra)] for seg in comandos]
        destino = self._abrir_destino(*redir) if redir else None  # Como o bash: o > esvazia o arquivo ANTES de os comandos rodarem
        self.comandos = [seg[0] for seg in expandidos if seg]
        entrada, erros = None, []
        for seg in expandidos:
            if seg:
                entrada, avisos = self._comando(seg[0], seg[1:], entrada)
                erros += avisos
        saida = entrada or ""
        if destino is None:
            return saida, erros
        return "", erros + self._gravar(destino, redir, saida)

    def _expandir(self, palavra):
        """O * no último pedaço do caminho vira os nomes que combinam (como o bash; sem nenhum, o texto fica como está)."""
        texto = palavra.texto
        if not palavra.livre or "*" not in texto:
            return [texto]
        pasta, _, padrao = texto.rpartition("/")
        if "*" in pasta:
            raise ErroComando("bash: o curinga (*) só vale no último pedaço do caminho neste treino (ex.: logs/*.log)")
        base = _resolver(self.cwd, pasta or ("/" if texto.startswith("/") else "."))
        no = self.fs.get(base)
        if no is None or not no.pasta:
            return [texto]
        nomes = [_nome(q) for q in _filhos(self.fs, base)]
        achados = sorted((n for n in nomes if _casa_nome(padrao, n) and (padrao.startswith(".") or not n.startswith("."))), key=_chave_nome)
        return [texto[:len(texto) - len(padrao)] + n for n in achados] or [texto]

    def _comando(self, nome, args, entrada):
        if nome == "sudo":
            return "", ["sudo: este treino não usa sudo: você já é o usuário aluno, com permissão na sua casa."]
        if "/" in nome and (nome.startswith(("./", "../")) or _resolver(self.cwd, nome) in self.fs or not nome.startswith("/")):
            return self._arquivo(nome)
        funcao = COMANDOS.get(nome)
        if funcao is None:
            return "", [f"comando não suportado neste treino: {nome}. Digite ajuda"]
        try:
            return funcao(self, args, entrada)
        except ErroComando as erro:
            return "", erro.linhas

    def _arquivo(self, nome):
        """./script: mostra a permissão de verdade (negada ou não), mas NUNCA executa nada."""
        p = _resolver(self.cwd, nome)
        no = self.fs.get(p)
        if no is None:
            return "", [f"bash: {nome}: {_motivo(self.fs, p)}"]
        if no.pasta:
            return "", [f"bash: {nome}: Is a directory"]
        if not _pode(no, "x"):
            return "", [f"bash: {nome}: Permission denied"]
        return "", [f"(treino) {nome} tem permissão de execução, mas este terminal nunca executa programas: num computador de verdade o script rodaria agora."]

    def _abrir_destino(self, op, palavra):
        nome = palavra.texto
        p = _resolver(self.cwd, nome)
        no = self.fs.get(p)
        if no is not None:
            if no.pasta:
                raise ErroComando(f"bash: {nome}: Is a directory")
            if not _pode(no, "w"):
                raise ErroComando(f"bash: {nome}: Permission denied")
            if op == ">":
                no.texto = ""
            return no
        pai = self.fs.get(_pai(p))
        if pai is None or not pai.pasta:
            raise ErroComando(f"bash: {nome}: {_motivo(self.fs, p)}")
        if not _pode(pai, "w"):
            raise ErroComando(f"bash: {nome}: Permission denied")
        if len(self.fs) >= LIMITE_NOS:
            raise ErroComando(f"bash: {nome}: No space left on device")
        no = self.fs[p] = No(False, "", 0o644)
        return no

    def _gravar(self, no, redir, texto):
        novo = no.texto + texto  # Se o comando apagou o arquivo, o texto vai para um arquivo que já saiu da árvore (some, como no Linux)
        no.texto = novo[:LIMITE_TEXTO]
        return [f"bash: {redir[1].texto}: File too large"] if len(novo) > LIMITE_TEXTO else []

    # --- Para as missões, a janela e o celular ---
    def linhas_da_saida(self):
        """A saída do último comando, linha a linha, sem os espaços do fim e sem linhas vazias no final."""
        linhas = [l.rstrip() for l in _linhas(self.saida)]
        while linhas and not linhas[-1]:
            linhas.pop()
        return linhas

    def ultimas_linhas(self, quantas=25, letras=5500):
        """As últimas linhas do terminal para a tela do celular (e só o que cabe nela: o que passar das `letras` perde as mais antigas)."""
        linhas = self.terminal[-quantas:]
        while len(linhas) > 1 and sum(len(l) + 1 for l in linhas) > letras:
            linhas = linhas[1:]
        return linhas

    def dica(self):
        """(número, texto) da próxima dica; depois da terceira, repete a última."""
        self.dicas = min(self.dicas + 1, MAX_DICAS)
        return self.dicas, self.missao.dicas[self.dicas - 1]

    def solucao(self):
        """As linhas de comando de uma solução. Ver a solução vale uma estrela só."""
        self.viu_solucao = True
        return list(self.missao.solucoes[0])

    def estrelas(self):
        """3 sem dicas, 2 com 1 ou 2 dicas, 1 se viu as 3 dicas ou a solução."""
        if self.viu_solucao or self.dicas >= MAX_DICAS:
            return 1
        return 3 if self.dicas == 0 else 2

    def conferir(self):
        """(deu certo, mensagem do que ainda falta): olha o ESTADO do sistema de arquivos e, quando a missão pede uma resposta na tela, a saída do último comando."""
        falta = self.missao.confere(self)
        return (falta is None), falta or "Missão cumprida!"

    def verificar(self):
        """Confere o objetivo; na primeira vez que ele passa, grava as estrelas no banco do app e devolve quantas foram (senão, None)."""
        if self.resolvida or not self.conferir()[0]:
            return None
        self.resolvida = True
        registrar(self.missao.id, self.estrelas())
        return self.estrelas()


# --- As missões ---
def _intacto(s, liberados=(), so_texto=()):
    """None se tudo que existia no começo continua igual (menos o que a missão libera); senão o aviso."""
    livres, so_texto = [_c(r) for r in liberados], [_c(r) for r in so_texto]
    for p, base in _BASE.items():
        if any(_abaixo(p, livre) for livre in livres):
            continue
        no = s.fs.get(p)
        if no is None or no.pasta != base.pasta or no.texto != base.texto or (no.modo != base.modo and p not in so_texto):
            return f"'{p[len(CASA) + 1:] or p}' foi apagado ou alterado, e a missão pede para não mexer nele."
    return None


def _normal(linhas):
    return [" ".join(l.split()) for l in linhas]


def _na_tela(aceitas, arquivos=(), ferramentas=()):
    """Missão cuja resposta aparece na tela: a saída do último comando tem que ser uma das de `aceitas(sessão)` (compara linha a linha, sem ligar para espaços),
    vir da leitura dos `arquivos` (não de um echo) e nada do começo pode ter sido apagado ou mudado."""
    def confere(s):
        erro = _intacto(s)
        if erro:
            return erro
        if not s.comandos:
            return "Digite um comando para ver o resultado na tela."
        if s.comandos[0] == "echo":
            return "O echo só repete o que você digita: o resultado precisa vir de um comando que descubra isso no sistema."
        if ferramentas and not set(ferramentas) & set(s.comandos):
            return "O que aparece na tela não vem do comando que a missão pede. A 💡 Dica ajuda."
        for a in arquivos:
            if _c(a) not in s.leu:
                return f"O resultado precisa sair da leitura de {a}."
        obtido, boas = _normal(s.linhas_da_saida()), [_normal(l) for l in aceitas(s)]
        if obtido in boas:
            return None
        if len(obtido) != len(boas[0]):
            return f"A tela mostra {len(obtido)} linha(s), mas o objetivo pede {len(boas[0])}."
        return "O número de linhas está certo, mas o conteúdo ou a ordem não é o pedido."
    return confere


def _so_se(condicao, aviso):
    return None if condicao else aviso


def _confere_pasta_logs(s):
    return _intacto(s) or _so_se(s.cwd == _c("logs"), "A pasta atual ainda não é a logs (use pwd para ver onde você está).")


def _confere_estrutura(s):
    pasta, arquivo = s.fs.get(_c("relatorios")), s.fs.get(_c("relatorios/janeiro.txt"))
    return (_intacto(s) or _so_se(pasta is not None and pasta.pasta, "Falta a pasta relatorios na sua casa.")
            or _so_se(arquivo is not None and not arquivo.pasta, "Falta o arquivo janeiro.txt dentro de relatorios.")
            or _so_se(arquivo.texto == "", "O arquivo janeiro.txt precisa estar vazio."))


def _confere_copia(s):
    copia, original = s.fs.get(_c("backup/notas.txt")), _BASE[_c("documentos/notas.txt")]
    return _intacto(s) or _so_se(copia is not None and not copia.pasta and copia.texto == original.texto, "Falta a cópia de notas.txt dentro da pasta backup.")


def _confere_mover(s):
    novo = s.fs.get(_c("compras.txt"))
    return (_intacto(s, ("documentos/lista.txt",)) or _so_se(novo is not None and novo.texto == LISTA, "Falta o arquivo compras.txt na sua casa, com a lista.")
            or _so_se(_c("documentos/lista.txt") not in s.fs, "O lista.txt ainda está em documentos: era para sair de lá."))


def _confere_tmp(s):
    sobrou = [_nome(p) for p in _filhos(s.fs, _c("projeto/temp")) if p.endswith(".tmp")]
    return _intacto(s, [f"projeto/temp/{n}" for n in ("cache1.tmp", "cache2.tmp", "rascunho.tmp")]) or _so_se(not sobrou, f"Ainda existe {sobrou[0] if sobrou else ''} em projeto/temp.")


def _confere_pasta_antiga(s):
    return _intacto(s, ("projeto/antigo",)) or _so_se(not any(_abaixo(p, _c("projeto/antigo")) for p in s.fs), "A pasta projeto/antigo ainda existe.")


def _confere_gravar(s):
    erros = s.fs.get(_c("erros.txt"))
    return _intacto(s) or _so_se(erros is not None and not erros.pasta and _linhas(erros.texto) == ERROS, "O erros.txt precisa ter só as linhas de ERROR do app.log, na ordem.")


def _confere_755(s):
    return _intacto(s, so_texto=("scripts/backup.sh",)) or _so_se(s.fs[_c("scripts/backup.sh")].modo == 0o755, "O backup.sh ainda não está com a permissão 755.")


def _confere_grupo(s):
    return _intacto(s, so_texto=("projeto/config.ini",)) or _so_se(s.fs[_c("projeto/config.ini")].modo == 0o644, "O config.ini ainda não está só com a escrita do dono (644).")


def _confere_find(s):
    erro = _intacto(s)
    if erro:
        return erro
    if "find" not in s.comandos:
        return "O que aparece na tela não vem do comando que a missão pede. A 💡 Dica ajuda."
    certo = sorted(p for p, no in s.fs.items() if not no.pasta and p.endswith(".txt") and _abaixo(p, _c("projeto")))
    if sorted(_resolver(s.cwd_antes, l) for l in s.linhas_da_saida()) != certo:
        return "A lista não é a pedida: faltam ou sobram arquivos (todos os .txt de projeto, e só eles)."
    return None


def _confere_pasta_inteira(s):
    for p, no in _BASE.items():
        if _abaixo(p, _c("documentos")) and not no.pasta and (_c("backup/documentos/") + _nome(p) not in s.fs or s.fs[_c("backup/documentos/") + _nome(p)].texto != no.texto):
            return f"Falta a cópia de {_nome(p)} dentro de backup/documentos."
    return _intacto(s)


ERROS = [l for l in _linhas(APP_LOG) if " ERROR " in l]
_BASE = _sistema_novo()  # Só para comparar: nenhuma sessão mexe nele (cada uma tem a sua cópia)
_IPS = {}
for _ip, *_ in _ACESSOS:
    _IPS[_ip] = _IPS.get(_ip, 0) + 1
RANKING_DE_IPS = [f"{n:>7} {ip}" for ip, n in sorted(_IPS.items(), key=lambda par: -par[1])]  # Sem empates: a ordem é só uma

Missao = namedtuple("Missao", "id nivel titulo historia objetivo dicas solucoes confere")
MISSOES = [
    Missao("onde_estou", 1, "Onde estou?",
           "É o seu primeiro dia no suporte de TI. O chefe abriu um terminal numa máquina de teste e pediu para você não mexer em nada antes de saber onde está. "
           "Todo terminal fica 'dentro' de uma pasta, e você precisa descobrir qual.",
           "Mostre na tela o caminho completo da pasta em que você está.",
           ("O terminal sempre está dentro de uma pasta. Existe um comando de 3 letras que mostra qual é (do inglês print working directory).",
            "O nome do comando é formado pelas letras p, w e d.", "Digite pwd e aperte Enter."),
           (("pwd",),), _na_tela(lambda s: [[s.cwd]], ferramentas=("pwd",))),
    Missao("listar", 1, "O que tem aqui?",
           "Agora que sabe onde está, o chefe quer saber o que existe nessa pasta. Ele pediu a lista completa, com o dono, o tamanho e as permissões de cada item.",
           "Liste o conteúdo da pasta atual em formato detalhado (uma linha por item, com permissões, dono e tamanho).",
           ("O comando ls lista (list) o conteúdo de uma pasta.",
            "Letras depois de um traço (opções) mudam o jeito de listar. A opção -l (de long, longo) mostra os detalhes.", "Digite ls -l"),
           (("ls -l",), ("ls -la",)),
           _na_tela(lambda s: [_listar_pasta(s.fs, s.cwd, True, False), _listar_pasta(s.fs, s.cwd, True, True)], ferramentas=("ls",))),
    Missao("entrar_pasta", 1, "Entrar na pasta de logs",
           "Os registros (logs) do sistema ficam numa pasta chamada logs, dentro da sua casa. O chefe pediu para você entrar nela antes de procurar qualquer coisa.",
           "Deixe a pasta logs como a pasta atual.",
           ("cd (change directory) troca de pasta: cd nome_da_pasta.", "A pasta logs está dentro da pasta em que você está agora, então basta o nome dela.",
            "Digite cd logs"),
           (("cd logs",), ("cd /home/aluno/logs",), ("cd ~/logs",)), _confere_pasta_logs),
    Missao("ler_arquivo", 1, "Ler o bilhete",
           "Alguém deixou um arquivo de texto chamado leiame.txt na sua casa. O chefe disse que ele explica como o treino funciona e pediu que você leia.",
           "Mostre na tela o conteúdo do arquivo leiame.txt, que está na sua casa.",
           ("O comando cat mostra o conteúdo de um arquivo de texto.",
            "Escreva o comando e, depois de um espaço, o nome do arquivo. Se você saiu da sua casa, volte com cd ~ ou use o caminho ~/leiame.txt.",
            "Digite cat leiame.txt"),
           (("cat leiame.txt",), ("cat ~/leiame.txt",)), _na_tela(lambda s: [_linhas(_ARQUIVOS["leiame.txt"])], arquivos=("leiame.txt",))),
    Missao("criar_estrutura", 2, "Montar a pasta de relatórios",
           "O chefe quer organizar os relatórios do mês. Ele pediu uma pasta nova chamada relatorios na sua casa, com um arquivo vazio chamado janeiro.txt dentro "
           "dela, pronto para ser preenchido depois.",
           "Crie a pasta relatorios e, dentro dela, o arquivo vazio janeiro.txt.",
           ("mkdir cria uma pasta nova; touch cria um arquivo vazio.",
            "Faça em duas etapas: primeiro a pasta, depois o arquivo dentro dela (o caminho do arquivo começa com relatorios/).",
            "Digite mkdir relatorios e depois touch relatorios/janeiro.txt"),
           (("mkdir relatorios", "touch relatorios/janeiro.txt"), ("mkdir relatorios", "cd relatorios", "touch janeiro.txt")), _confere_estrutura),
    Missao("copiar", 2, "Copiar antes de mexer",
           "Antes de alterar o arquivo notas.txt, o chefe pediu uma cópia de segurança dele. A cópia vai para a pasta backup, e o original precisa continuar na pasta "
           "documentos.",
           "Deixe uma cópia de documentos/notas.txt dentro da pasta backup, mantendo o original onde está.",
           ("cp copia arquivos: cp origem destino.", "O destino pode ser só a pasta: o arquivo copiado mantém o mesmo nome.", "Digite cp documentos/notas.txt backup"),
           (("cp documentos/notas.txt backup",), ("cp documentos/notas.txt backup/notas.txt",)), _confere_copia),
    Missao("mover", 2, "Mover e renomear de uma vez",
           "A lista de compras está em documentos/lista.txt, mas o chefe quer que ela fique solta na sua casa, com o nome compras.txt. Nada deve sobrar na pasta "
           "documentos.",
           "Deixe o arquivo na sua casa com o nome compras.txt e sem nenhuma cópia em documentos.",
           ("mv serve para mover e também para renomear: mv origem destino.", "Se o destino é um nome novo de arquivo, o arquivo é movido e ganha esse nome.",
            "Digite mv documentos/lista.txt compras.txt"),
           (("mv documentos/lista.txt compras.txt",), ("mv documentos/lista.txt ~/compras.txt",), ("cp documentos/lista.txt compras.txt", "rm documentos/lista.txt")),
           _confere_mover),
    Missao("apagar_certo", 2, "Apagar só o lixo",
           "A pasta projeto/temp acumulou arquivos temporários, os que terminam em .tmp, e pode ser limpa. Mas lá também mora o anotacoes.txt, que é importante e não "
           "pode sumir, porque o terminal não tem lixeira.",
           "Apague todos os arquivos .tmp de projeto/temp e mantenha o anotacoes.txt.",
           ("rm apaga arquivos e não tem lixeira: apagou, sumiu.", "O asterisco * vale por 'qualquer coisa': *.tmp são todos os nomes que terminam em .tmp.",
            "Digite rm projeto/temp/*.tmp"),
           (("rm projeto/temp/*.tmp",), ("cd projeto/temp", "rm cache1.tmp cache2.tmp rascunho.tmp")), _confere_tmp),
    Missao("apagar_pasta", 2, "Remover uma pasta inteira",
           "A pasta projeto/antigo guarda versões velhas que ninguém usa mais. O chefe autorizou apagar a pasta inteira, com tudo que há dentro, mas o resto do projeto "
           "precisa ficar intacto.",
           "Apague a pasta projeto/antigo com tudo que há dentro, sem tocar no resto.",
           ("rm sozinho recusa apagar pastas.",
            "A opção -r (recursive) apaga a pasta e tudo que está dentro dela. Não tem volta, então confira o nome antes.", "Digite rm -r projeto/antigo"),
           (("rm -r projeto/antigo",), ("rm -rf projeto/antigo",)), _confere_pasta_antiga),
    Missao("linhas_de_erro", 3, "Achar as linhas de erro",
           "O sistema da empresa travou hoje de manhã. O registro está em logs/app.log, mas ele é longo e o chefe só quer ver as linhas de ERROR.",
           "Mostre na tela somente as linhas de logs/app.log que têm a palavra ERROR.",
           ("grep procura as linhas que contêm um texto: grep texto arquivo.", "O texto é ERROR, em maiúsculas, e o arquivo é logs/app.log.",
            "Digite grep ERROR logs/app.log"),
           (("grep ERROR logs/app.log",), ("cat logs/app.log | grep ERROR",), ("cd logs", "grep ERROR app.log")),
           _na_tela(lambda s: [ERROS], arquivos=("logs/app.log",))),
    Missao("contar_erros", 3, "Quantos erros?",
           "Agora o chefe só quer o número: quantas linhas de erro existem no log da aplicação? Ele vai colocar esse total no relatório do dia.",
           "Mostre apenas o número de linhas de ERROR em logs/app.log.",
           ("O grep tem uma opção que conta as linhas em vez de mostrá-las.",
            "A opção é -c (count). Outro jeito: mandar o resultado do grep para o wc -l usando o pipe |.", "Digite grep -c ERROR logs/app.log"),
           (("grep -c ERROR logs/app.log",), ("grep ERROR logs/app.log | wc -l",)), _na_tela(lambda s: [[str(len(ERROS))]], arquivos=("logs/app.log",))),
    Missao("ordenar", 3, "Em ordem alfabética",
           "A lista de compras em documentos/lista.txt está bagunçada. O chefe quer vê-la em ordem alfabética, sem mudar o arquivo.",
           "Mostre as linhas de documentos/lista.txt em ordem alfabética.",
           ("sort ordena as linhas de um arquivo.", "Escreva sort e o nome do arquivo. O arquivo em si não muda: só a tela.", "Digite sort documentos/lista.txt"),
           (("sort documentos/lista.txt",), ("cat documentos/lista.txt | sort",)),
           _na_tela(lambda s: [sorted(_linhas(LISTA))], arquivos=("documentos/lista.txt",))),
    Missao("ultimas_linhas", 3, "As 3 últimas linhas",
           "O que aconteceu por último no sistema? As linhas mais recentes ficam no fim do arquivo de registro. O chefe quer olhar só as 3 últimas de logs/app.log.",
           "Mostre as 3 últimas linhas de logs/app.log.",
           ("tail mostra o fim de um arquivo; head mostra o começo.", "A opção -n diz quantas linhas mostrar: tail -n 3 arquivo.", "Digite tail -n 3 logs/app.log"),
           (("tail -n 3 logs/app.log",), ("tail -3 logs/app.log",), ("cat logs/app.log | tail -n 3",)),
           _na_tela(lambda s: [_linhas(APP_LOG)[-3:]], arquivos=("logs/app.log",))),
    Missao("colunas", 3, "Só os nomes (pipe e cut)",
           "O arquivo documentos/contatos.csv tem várias colunas separadas por vírgula. O chefe quer só a primeira coluna, os nomes, e só das 4 primeiras linhas. "
           "Isso pede dois comandos ligados pelo pipe |.",
           "Mostre só a primeira coluna das 4 primeiras linhas de documentos/contatos.csv (o cabeçalho conta como linha).",
           ("cut separa colunas: -d diz qual é o separador e -f diz qual coluna mostrar. head -n 4 pega as 4 primeiras linhas.",
            "O separador do arquivo é a vírgula e a coluna é a 1: cut -d, -f1. O pipe | entrega a saída de um comando para o próximo.",
            "Digite head -n 4 documentos/contatos.csv | cut -d, -f1"),
           (("head -n 4 documentos/contatos.csv | cut -d, -f1",), ("cut -d, -f1 documentos/contatos.csv | head -n 4",)),
           _na_tela(lambda s: [[l.split(",")[0] for l in _linhas(CONTATOS)[:4]]], arquivos=("documentos/contatos.csv",), ferramentas=("cut",))),
    Missao("gravar_erros", 3, "Guardar os erros num arquivo",
           "O chefe quer mandar só os erros para a equipe de desenvolvimento. Em vez de copiar da tela, você vai gravar as linhas de ERROR do log num arquivo novo. "
           "O log original não pode mudar.",
           "Crie o arquivo erros.txt na sua casa com somente as linhas de ERROR de logs/app.log.",
           ("O sinal > manda a saída de um comando para um arquivo em vez de mostrá-la na tela.",
            "Use o grep da missão anterior e termine com > erros.txt. Cuidado: > apaga o que já existia no arquivo de destino; >> acrescenta no fim.",
            "Digite grep ERROR logs/app.log > erros.txt"),
           (("grep ERROR logs/app.log > erros.txt",), ("cat logs/app.log | grep ERROR > erros.txt",), ("cd logs", "grep ERROR app.log > ../erros.txt")), _confere_gravar),
    Missao("script_executavel", 4, "Script que não roda",
           "O script scripts/backup.sh foi copiado de outro lugar e não roda: o sistema responde Permission denied (permissão negada). Falta a permissão de execução. "
           "O chefe pediu o modo 755, o padrão para scripts.",
           "Deixe scripts/backup.sh com a permissão 755 (o dono lê, escreve e executa; os outros leem e executam).",
           ("chmod muda as permissões. Cada número de 3 dígitos vale para dono, grupo e outros, e soma r=4, w=2 e x=1.",
            "7 = 4+2+1 (rwx) e 5 = 4+1 (r-x). Então 755 é dono rwx, grupo r-x e outros r-x.", "Digite chmod 755 scripts/backup.sh"),
           (("chmod 755 scripts/backup.sh",), ("chmod +x scripts/backup.sh",), ("chmod u=rwx,go=rx scripts/backup.sh",)), _confere_755),
    Missao("tirar_escrita", 4, "Tirar a escrita do grupo",
           "O arquivo projeto/config.ini está com a permissão 664, que deixa o grupo escrever nele. Só o dono deveria poder alterar essa configuração.",
           "Tire a escrita do grupo em projeto/config.ini, sem mudar mais nada (deve ficar 644).",
           ("chmod também aceita letras: quem (u dono, g grupo, o outros, a todos), um sinal (+ dá, - tira) e o que (r, w, x).",
            "Para tirar (-) a escrita (w) do grupo (g): g-w.", "Digite chmod g-w projeto/config.ini"),
           (("chmod g-w projeto/config.ini",), ("chmod 644 projeto/config.ini",), ("chmod u=rw,g=r,o=r projeto/config.ini",)), _confere_grupo),
    Missao("achar_por_nome", 4, "Onde estão os arquivos .txt?",
           "Alguém pediu todos os arquivos de texto, os que terminam em .txt, que existem dentro da pasta projeto, inclusive nas subpastas. Procurar pasta por pasta "
           "levaria uma eternidade.",
           "Liste todos os arquivos .txt dentro de projeto, inclusive os das subpastas.",
           ("find procura arquivos a partir de uma pasta: find onde -name 'padrão'.",
            "O padrão com * vale por 'qualquer coisa': '*.txt' são os nomes terminados em .txt. Coloque entre aspas para o * chegar inteiro ao find.",
            "Digite find projeto -name '*.txt'"),
           (("find projeto -name '*.txt'",), ("cd projeto", "find . -name '*.txt'"), ("find ~/projeto -name '*.txt' -type f",)), _confere_find),
    Missao("copia_de_seguranca", 4, "Cópia de segurança de uma pasta",
           "Antes de uma mudança grande, o chefe quer uma cópia de segurança da pasta documentos inteira, com todos os arquivos, dentro da pasta backup. O original "
           "continua onde está.",
           "Copie a pasta documentos, com tudo que há dentro, para dentro de backup.",
           ("cp sozinho não copia pastas.", "A opção -r (recursive) copia a pasta com todo o conteúdo: cp -r origem destino.", "Digite cp -r documentos backup"),
           (("cp -r documentos backup",), ("mkdir backup/documentos", "cp documentos/* backup/documentos")), _confere_pasta_inteira),
    Missao("ips_diferentes", 4, "Quantos IPs diferentes?",
           "O servidor web registra cada acesso em logs/acesso.log, e o primeiro campo de cada linha é o IP de quem acessou. O chefe quer saber quantos IPs diferentes "
           "visitaram o site e qual deles acessou mais.",
           "Mostre cada IP de logs/acesso.log com a quantidade de acessos, do que mais acessou para o que menos acessou.",
           ("Pegue só a coluna dos IPs com cut (o separador é o espaço) e conte as repetições com sort e uniq -c. O uniq só junta linhas vizinhas iguais, por isso o "
            "sort vem antes.",
            "A sequência é: cut -d' ' -f1 arquivo | sort | uniq -c | sort -rn. O último sort -rn ordena pelo número (n), do maior para o menor (r).",
            "Digite cut -d' ' -f1 logs/acesso.log | sort | uniq -c | sort -rn"),
           (("cut -d' ' -f1 logs/acesso.log | sort | uniq -c | sort -rn",),),
           _na_tela(lambda s: [RANKING_DE_IPS], arquivos=("logs/acesso.log",), ferramentas=("uniq",))),
]
_POR_ID = {m.id: m for m in MISSOES}


def missao(missao_id):
    if not isinstance(missao_id, str) or missao_id not in _POR_ID:
        raise ValueError("missão desconhecida")
    return _POR_ID[missao_id]


def proxima(missao_id):
    """A missão que vem depois desta na lista, ou None se for a última."""
    posicao = MISSOES.index(missao(missao_id)) + 1
    return MISSOES[posicao] if posicao < len(MISSOES) else None


# --- Progresso (no banco do app) ---
def estrelas_de(missao_id):
    """Melhor nota da missão (0 se ainda não foi cumprida)."""
    valor = cand_db.meta_obter(PREFIXO + missao(missao_id).id, "")
    return int(valor) if valor in ("1", "2", "3") else 0


def registrar(missao_id, estrelas):
    """Guarda as estrelas só se forem mais que as de antes: a melhor vale."""
    m = missao(missao_id)
    if not isinstance(estrelas, int) or isinstance(estrelas, bool) or not 1 <= estrelas <= 3:
        raise ValueError("estrelas inválidas")
    if estrelas > estrelas_de(m.id):
        cand_db.meta_salvar(PREFIXO + m.id, str(estrelas))


def resolvidas():
    return sum(estrelas_de(m.id) > 0 for m in MISSOES)


def total_de_estrelas():
    return sum(estrelas_de(m.id) for m in MISSOES)


def texto_de_estrelas(quantas):
    return "★" * quantas + "☆" * (3 - quantas)
