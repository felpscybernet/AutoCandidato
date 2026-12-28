"""Calculadora de redes e sub-redes, para quem faz suporte e infraestrutura: dado um endereço IPv4 com a máscara (192.168.10.37/26 ou
192.168.10.37 255.255.255.192), mostra a rede, o broadcast, os hosts úteis, a máscara curinga e o binário; divide um bloco em sub-redes
iguais ou por setor (VLSM); e sorteia exercícios de sub-rede com a conta passo a passo. Só a biblioteca padrão (ipaddress), sem IA e sem
internet. Os endereços digitados nunca são guardados: no banco do app (meta) fica só o placar de acertos e erros do treino."""
import ipaddress
import random
import re
from collections import namedtuple

import modules.candidaturas as cand_db

PREFIXO = "calc_redes:"  # No banco do app (meta) ficam só duas chaves: acertos e erros
MAX_SUBREDES = 1024  # shortcut: a tabela para em 1024 linhas (mais que isso trava a janela e ninguém lê), subir se alguém pedir
TIPOS = ("rede", "broadcast", "hosts", "mascara", "subrede")  # Os tipos de exercício do treino
_TUDO = 0xFFFFFFFF


class ErroRede(ValueError):
    """Entrada que não dá para calcular (endereço, máscara, bloco ou resposta); a mensagem já vem em português simples."""


# --- Peças comuns ---
def _mascara_int(prefixo):
    return (_TUDO << (32 - prefixo)) & _TUDO


def _texto_ip(valor):
    return str(ipaddress.IPv4Address(valor))


def _milhar(n):
    """65534 -> '65.534' (o ponto de milhar do português)."""
    return f"{n:,}".replace(",", ".")


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _eco(texto):
    """O que o usuário digitou, sem deixar um texto gigante estourar uma mensagem."""
    return texto if len(texto) <= 40 else texto[:40] + "…"


def _binario(valor, prefixo=None):
    """32 bits em 4 grupos de 8, separados por ponto. Com `prefixo`, um traço marca onde acaba a parte da rede (no limite entre dois
    grupos o traço ocupa o lugar do ponto)."""
    texto = ""
    for i, bit in enumerate(f"{valor:032b}"):
        if i == prefixo:
            texto += "-"
        elif i and i % 8 == 0:
            texto += "."
        texto += bit
    return texto + ("-" if prefixo == 32 else "")


def _octetos_em_decimal(valor):
    octetos = [(valor >> deslocamento) & 255 for deslocamento in (24, 16, 8, 0)]
    return ", ".join(f"{o:08b} = {o}" for o in octetos)


# --- Ler o que foi digitado ---
def _ler_ip(texto):
    # shortcut: só IPv4, acrescentar IPv6 se alguém pedir
    try:
        return int(ipaddress.IPv4Address(texto))
    except ValueError:
        dica = " Esta calculadora é só de IPv4." if ":" in texto else ""
        raise ErroRede(f"“{_eco(texto)}” não é um endereço IPv4 válido: use quatro números de 0 a 255 separados por ponto, sem zero à "
                       f"esquerda, como 192.168.10.37.{dica}") from None


def _ler_mascara(texto):
    """O prefixo (0 a 32) de '26' ou de '255.255.255.192'."""
    if texto.isascii() and texto.isdigit():
        if len(texto) > 2 or int(texto) > 32:
            raise ErroRede(f"O número depois da barra vai de 0 a 32 (você escreveu /{_eco(texto)}).")
        return int(texto)
    try:
        valor = int(ipaddress.IPv4Address(texto))
    except ValueError:
        raise ErroRede(f"“{_eco(texto)}” não é uma máscara válida: escreva de /0 a /32 ou quatro números, como 255.255.255.0.") from None
    invertido = valor ^ _TUDO
    if invertido & (invertido + 1):  # A máscara boa é 1111...0000: o inverso dela (0000...1111) é sempre um número 2^n − 1
        curinga = " Isso parece uma máscara curinga (wildcard): a máscara de rede é o contrário dela." if valor & (valor + 1) == 0 else ""
        raise ErroRede(f"A máscara {texto} não é válida: em binário ({_binario(valor)}) os bits 1 têm que vir todos juntos no começo, "
                       f"sem nenhum 0 no meio.{curinga}")
    return 32 - invertido.bit_length()


def analisar(texto):
    """(endereço como número, prefixo) de '192.168.10.37/26' ou de '192.168.10.37 255.255.255.192'. Espaços sobrando não atrapalham."""
    partes = [p for p in re.split(r"[\s/]+", texto or "") if p]
    if not partes:
        raise ErroRede("Escreva um endereço IP com a máscara, por exemplo 192.168.10.37/26 ou 192.168.10.37 255.255.255.192.")
    endereco = _ler_ip(partes[0])
    if len(partes) == 1:
        raise ErroRede(f"Faltou a máscara: escreva {_eco(partes[0])}/24 (com a barra) ou {_eco(partes[0])} 255.255.255.0 (com a máscara).")
    if len(partes) > 2:
        raise ErroRede("Escreva só o endereço e a máscara, por exemplo 192.168.10.37/26.")
    return endereco, _ler_mascara(partes[1])


# --- Calcular ---
# O primeiro que contém o endereço vale. shortcut: só as faixas mais comuns; as outras reservadas (198.18.0.0/15, 192.0.0.0/24...) saem como
# públicas, ampliar se alguém reclamar
_TIPOS_DE_ENDERECO = tuple((ipaddress.ip_network(rede), texto) for rede, texto in (
    ("0.0.0.0/8", "reservado (“esta rede”; o 0.0.0.0 quer dizer “qualquer endereço”, a rota padrão)"),
    ("10.0.0.0/8", "privado (RFC 1918): só vale dentro da rede local, não é roteado na internet"),
    ("100.64.0.0/10", "compartilhado das operadoras (CGNAT, RFC 6598): nem privado comum nem público"),
    ("127.0.0.0/8", "loopback: o próprio computador (o 127.0.0.1 é o “localhost”)"),
    ("169.254.0.0/16", "link-local / APIPA: o Windows se dá este endereço quando não encontra o servidor DHCP"),
    ("172.16.0.0/12", "privado (RFC 1918): só vale dentro da rede local, não é roteado na internet"),
    ("192.0.2.0/24", "reservado para documentação e exemplos"),
    ("192.168.0.0/16", "privado (RFC 1918): só vale dentro da rede local, não é roteado na internet"),
    ("198.51.100.0/24", "reservado para documentação e exemplos"),
    ("203.0.113.0/24", "reservado para documentação e exemplos"),
    ("224.0.0.0/4", "multicast: endereço de um grupo de equipamentos"),
    ("240.0.0.0/4", "reservado (classe E), sem uso na internet"),
))
_OBSERVACOES = {
    0: "/0 é a rota padrão: vale para todos os endereços IPv4, a internet inteira.",
    31: "/31 (RFC 3021): enlace ponto a ponto com só 2 endereços, e os dois são de equipamentos. Não há endereço de rede nem de broadcast "
        "separados; alguns equipamentos antigos não aceitam /31.",
    32: "/32 é um endereço só (um host): não há rede nem broadcast. É o que se usa em rotas para um equipamento e em loopbacks.",
}
Calculo = namedtuple("Calculo", "endereco prefixo mascara curinga rede broadcast primeiro ultimo hosts tipo classe binario_endereco "
                                "binario_mascara observacao")


def _tipo(endereco):
    ip = ipaddress.IPv4Address(endereco)
    if endereco == _TUDO:
        return "broadcast limitado: todos os equipamentos da rede local (classe E)"
    return next((texto for rede, texto in _TIPOS_DE_ENDERECO if ip in rede), "público: pode ser roteado na internet")


def _classe(endereco):
    """A classe antiga (A a E) pelo primeiro número. Só curiosidade: desde o CIDR (1993) vale a máscara, não a classe."""
    primeiro = endereco >> 24
    if primeiro < 224:
        letra, mascara = ("A", "/8") if primeiro < 128 else ("B", "/16") if primeiro < 192 else ("C", "/24")
        return f"{letra} (só curiosidade: a máscara padrão da classe era {mascara}; hoje vale a máscara que você escreveu)"
    return "D (multicast)" if primeiro < 240 else "E (reservada)"


def calcular_rede(endereco, prefixo):
    """Os números da rede do `endereco` (inteiro de 32 bits) com a máscara /`prefixo`."""
    mascara = _mascara_int(prefixo)
    rede = endereco & mascara
    topo = rede | (mascara ^ _TUDO)  # O último endereço do bloco: é o broadcast, nas redes que têm broadcast
    pequena = prefixo >= 31  # /31 e /32 não separam rede e broadcast dos hosts
    return Calculo(_texto_ip(endereco), prefixo, _texto_ip(mascara), _texto_ip(mascara ^ _TUDO), _texto_ip(rede),
                   None if pequena else _texto_ip(topo), _texto_ip(rede if pequena else rede + 1), _texto_ip(topo if pequena else topo - 1),
                   topo - rede + 1 - (0 if pequena else 2), _tipo(endereco), _classe(endereco), _binario(endereco, prefixo),
                   _binario(mascara, prefixo), _OBSERVACOES.get(prefixo))


def calcular(texto):
    """Lê '192.168.10.37/26' (ou com a máscara em decimal) e devolve o Calculo; texto ruim levanta ErroRede."""
    return calcular_rede(*analisar(texto))


def campos(c):
    """[(rótulo, valor)] do que a janela e o texto copiado mostram, nesta ordem."""
    linhas = [("Endereço", f"{c.endereco}/{c.prefixo}"), ("Máscara", f"{c.mascara}  (/{c.prefixo})"), ("Máscara curinga (wildcard)", c.curinga),
              ("Endereço de rede", c.rede), ("Broadcast", c.broadcast or "não tem"), ("Primeiro host", c.primeiro), ("Último host", c.ultimo),
              ("Hosts úteis", _milhar(c.hosts)), ("Tipo", c.tipo), ("Classe antiga", c.classe),
              ("Endereço em binário", c.binario_endereco), ("Máscara em binário", c.binario_mascara),
              ("Como ler o binário", "o traço (-) separa a parte da rede (à esquerda) da parte dos hosts (à direita)")]
    return linhas + [("Observação", c.observacao)] if c.observacao else linhas


def texto_do_calculo(c):
    """O resultado em linhas 'rótulo: valor', com os valores alinhados (é o que o botão Copiar leva)."""
    linhas = campos(c)
    largura = max(len(rotulo) for rotulo, _ in linhas) + 2
    return "\n".join(f"{(rotulo + ':').ljust(largura)}{valor}" for rotulo, valor in linhas)


# --- Dividir em sub-redes ---
Sub = namedtuple("Sub", "nome pediu rede prefixo mascara primeiro ultimo broadcast hosts")  # pediu: hosts pedidos (None nas iguais)
Divisao = namedtuple("Divisao", "bloco subs sem_lugar avisos")  # sem_lugar: [(nome, hosts pedidos, endereços que ele precisaria)]
CABECALHO = ("Setor", "Pediu", "Rede/CIDR", "Máscara", "Primeiro host", "Último host", "Broadcast", "Hosts úteis")
_SETOR = re.compile(r"(?:(?P<nome>.*?)\s*[:=,;–—-]?\s*)?(?<![0-9])(?<![0-9][.,])(?P<hosts>[0-9]{1,10})(?:\s*hosts?)?", re.IGNORECASE)  # O número não começa no meio de outro (nem depois de '1.')


def _ler_bloco(texto):
    """(endereço da rede, prefixo, avisos) do bloco a dividir. Um endereço de host no meio do bloco vale como o endereço de rede dele."""
    endereco, prefixo = analisar(texto)
    if prefixo > 30:
        raise ErroRede(f"Um bloco /{prefixo} é pequeno demais para dividir: o menor pedaço que se usa é o /30 (2 hosts úteis).")
    rede = endereco & _mascara_int(prefixo)
    avisos = [f"O endereço {_texto_ip(endereco)} está no meio do bloco; usei o endereço de rede dele: {_texto_ip(rede)}/{prefixo}."] if rede != endereco else []
    return rede, prefixo, avisos


def _sub(nome, pediu, rede, prefixo):
    """A sub-rede de `rede`/`prefixo` (até /30: sempre tem rede, broadcast e pelo menos 2 hosts)."""
    tamanho = 1 << (32 - prefixo)
    return Sub(nome, pediu, _texto_ip(rede), prefixo, _texto_ip(_mascara_int(prefixo)), _texto_ip(rede + 1), _texto_ip(rede + tamanho - 2),
               _texto_ip(rede + tamanho - 1), tamanho - 2)


def dividir_igual(bloco, quantidade):
    """Divide o bloco em `quantidade` sub-redes do mesmo tamanho. Se a quantidade não é potência de 2, o bloco é dividido em 2^n partes e
    só as primeiras vão para a tabela (as últimas ficam livres)."""
    rede, prefixo, avisos = _ler_bloco(bloco)
    texto = str(quantidade).strip()
    if not re.fullmatch(r"[0-9]{1,9}", texto) or int(texto) < 1:
        raise ErroRede("Escreva quantas sub-redes você quer, só o número (por exemplo 4).")
    n = int(texto)
    bits = (n - 1).bit_length()  # Bits emprestados da parte dos hosts: 2^bits >= n
    # shortcut: a menor sub-rede é o /30 (2 hosts), como nas provas; liberar /31 e /32 se alguém pedir
    if prefixo + bits > 30:
        raise ErroRede(f"Um bloco /{prefixo} só pode ser dividido em até {_milhar(2 ** (30 - prefixo))} sub-redes iguais (a menor é o /30, com 2 hosts úteis).")
    if n > MAX_SUBREDES:
        raise ErroRede(f"A tabela mostra até {MAX_SUBREDES} sub-redes: escreva um número menor.")
    novo, tamanho = prefixo + bits, 1 << (32 - prefixo - bits)
    subs = [_sub(f"Sub-rede {i + 1}", None, rede + i * tamanho, novo) for i in range(n)]
    if not bits:
        avisos.append("Uma sub-rede só: é o próprio bloco.")
    else:
        avisos.append(f"Para {n} sub-redes iguais é preciso pegar {_plural(bits, 'bit emprestado', 'bits emprestados')} da parte dos hosts: a máscara "
                      f"vai de /{prefixo} para /{novo}. Cada sub-rede tem {_milhar(tamanho)} endereços ({_milhar(tamanho - 2)} hosts úteis).")
        livres = (1 << bits) - n
        if livres:
            avisos.append(f"Isso dá {1 << bits} sub-redes; {'sobra' if livres == 1 else 'sobram'} {_plural(livres, 'sub-rede livre', 'sub-redes livres')} "
                          f"no fim (a partir de {_texto_ip(rede + n * tamanho)}/{novo}).")
    return Divisao(f"{_texto_ip(rede)}/{prefixo}", subs, [], avisos)


def ler_setores(texto):
    """[(nome, hosts)] de linhas como 'Vendas 100', 'Vendas: 100' ou 'Vendas - 100' (separadas por linha ou por ponto e vírgula). Números soltos
    ('100, 50, 25') viram setores chamados 'Setor 1', 'Setor 2'..."""
    itens = []
    for linha in re.split(r"[\n;]+", texto or ""):
        linha = linha.strip()
        if not linha:
            continue
        for pedaco in [p for p in re.split(r"[\s,]+", linha) if p] if re.fullmatch(r"[0-9\s,]+", linha) else [linha]:
            achou = _SETOR.fullmatch(pedaco) if len(pedaco) <= 100 else None  # Linha enorme: nem tenta (a expressão é lenta com milhares de espaços)
            if not achou:
                raise ErroRede(f"Não entendi “{_eco(pedaco)}”. Escreva o nome do setor e quantos hosts ele precisa, por exemplo: Vendas 100")
            nome, hosts = achou["nome"], int(achou["hosts"])
            if hosts < 1:
                raise ErroRede(f"“{_eco(nome or pedaco)}” precisa de pelo menos 1 host.")
            itens.append(((nome or "").strip() or f"Setor {len(itens) + 1}", hosts))
    return itens


def dividir_vlsm(bloco, setores):
    """Uma sub-rede para cada setor, do maior pedido para o menor, sem sobreposição. `setores` é o texto da janela ('Vendas 100' por linha)
    ou uma lista de (nome, hosts). O que não cabe no bloco vai para `sem_lugar`, e os avisos dizem quanto falta."""
    rede, prefixo, avisos = _ler_bloco(bloco)
    if isinstance(setores, str):
        setores = ler_setores(setores)
    if not setores:
        raise ErroRede("Escreva pelo menos um setor, com o nome e quantos hosts ele precisa (por exemplo: Vendas 100).")
    if any(not isinstance(hosts, int) or hosts < 1 for _, hosts in setores):  # Lista montada em código: o texto já foi conferido em ler_setores
        raise ErroRede("Cada setor precisa de pelo menos 1 host.")
    if len(setores) > MAX_SUBREDES:
        raise ErroRede(f"A tabela mostra até {MAX_SUBREDES} setores: escreva menos.")
    # Cada setor leva 2^n endereços, o bastante para os hosts mais o de rede e o de broadcast; o menor bloco é o /30 (2 hosts úteis).
    # O sort é estável: pedidos iguais ficam na ordem em que foram escritos
    pedidos = sorted(((nome, hosts, 1 << max(2, (hosts + 1).bit_length())) for nome, hosts in setores), key=lambda p: -p[1])
    capacidade = 1 << (32 - prefixo)
    ponteiro, subs, sem_lugar = rede, [], []
    for nome, hosts, tamanho in pedidos:  # Do maior para o menor cada bloco já nasce alinhado, sem buraco entre eles
        if ponteiro + tamanho > rede + capacidade:
            sem_lugar.append((nome, hosts, tamanho))
        else:
            subs.append(_sub(nome, hosts, ponteiro, 33 - tamanho.bit_length()))
            ponteiro += tamanho
    if sem_lugar:
        precisam = sum(tamanho for _, _, tamanho in pedidos)
        sugestao = 32 - (precisam - 1).bit_length()
        avisos.append(f"Não cabe: os setores pedem {_milhar(precisam)} endereços (cada pedido arredondado para 4, 8, 16... endereços, para caber os "
                      f"hosts mais o de rede e o de broadcast) e o bloco {_texto_ip(rede)}/{prefixo} tem só {_milhar(capacidade)}."
                      + (f" Um bloco /{sugestao} resolveria." if sugestao >= 0 else ""))
        avisos += [f"Ficou de fora: {nome} ({_milhar(hosts)} hosts, precisaria de {_milhar(tamanho)} endereços)." for nome, hosts, tamanho in sem_lugar]
    sobra = rede + capacidade - ponteiro
    avisos.append(f"Usados {_milhar(ponteiro - rede)} de {_milhar(capacidade)} endereços. "
                  + (f"Sobram {_milhar(sobra)} (de {_texto_ip(ponteiro)} até {_texto_ip(rede + capacidade - 1)})." if sobra else "Não sobra nenhum."))
    return Divisao(f"{_texto_ip(rede)}/{prefixo}", subs, sem_lugar, avisos)


def linhas_da_divisao(d):
    """As linhas da tabela, em texto, na ordem de CABECALHO."""
    return [(s.nome, "" if s.pediu is None else str(s.pediu), f"{s.rede}/{s.prefixo}", s.mascara, s.primeiro, s.ultimo, s.broadcast, str(s.hosts))
            for s in d.subs]


def texto_da_divisao(d):
    """A tabela separada por tabulação (cola direto no Excel ou no Word) e, embaixo, os avisos. É o que o botão Copiar leva."""
    tabela = ["\t".join(CABECALHO)] + ["\t".join(linha) for linha in linhas_da_divisao(d)]
    return "\n".join(tabela + [""] + d.avisos)


# --- Treino ---
Exercicio = namedtuple("Exercicio", "tipo pergunta resposta prefixo formato passos")  # formato: a dica de como escrever a resposta
_FAIXAS = ((10 << 24, 8), ((172 << 24) | (16 << 16), 12), ((192 << 24) | (168 << 16), 16))  # As redes privadas: 10/8, 172.16/12 e 192.168/16


def _linhas_binarias(prefixo, *itens):
    """Linhas 'rótulo  decimal  binário' alinhadas: o traço fica na mesma coluna em todas."""
    return [f"   {rotulo:<10}{_texto_ip(valor):<16}{_binario(valor, prefixo)}" for rotulo, valor in itens]


def _passos_da_rede(ip, prefixo):
    """Os passos para achar o endereço de rede: cada passo é uma lista de linhas (a primeira é o texto, o resto é a conta em binário)."""
    mascara = _mascara_int(prefixo)
    rede = ip & mascara
    return [[f"A máscara /{prefixo} tem {prefixo} bits 1 seguidos e {32 - prefixo} bits 0: {_texto_ip(mascara)}."],
            ["Escreva o endereço e a máscara em binário (o traço separa a parte da rede da parte dos hosts):",
             *_linhas_binarias(prefixo, ("Endereço", ip), ("Máscara", mascara))],
            ["Faça o E (AND) bit a bit: o resultado só é 1 onde os dois bits são 1. A parte da rede fica igual e a parte dos hosts vira 0:",
             *_linhas_binarias(prefixo, ("Rede", rede))],
            [f"Volte cada grupo de 8 bits para decimal: {_octetos_em_decimal(rede)}. A rede é {_texto_ip(rede)}."]]


def _atalho(ip, prefixo):
    """O truque do tamanho do bloco (só quando a máscara tem um octeto que não é 255 nem 0): nele os blocos têm tamanho 256 − máscara."""
    posicao, resto = divmod(prefixo, 8)
    if not resto:
        return None
    tamanho = 1 << (8 - resto)
    octeto = (ip >> (24 - 8 * posicao)) & 255
    inicio = octeto // tamanho * tamanho
    return (f"Atalho de prova: o octeto da vez é o {posicao + 1}º (máscara {256 - tamanho}). Tamanho do bloco = 256 − {256 - tamanho} = {tamanho}. "
            f"O {octeto} está no bloco que vai de {inicio} a {inicio + tamanho - 1}; os octetos seguintes valem 0 na rede e 255 no broadcast.")


def _texto_dos_passos(titulo, passos, resposta, atalho=None):
    linhas = [titulo]
    for n, passo in enumerate(passos, 1):
        linhas += [f"{n}) {passo[0]}", *passo[1:]]
    linhas.append(f"Resposta: {resposta}")
    return "\n".join(linhas + ([""] + [atalho] if atalho else []))


def _montar_rede(ip, prefixo):
    resposta = _texto_ip(ip & _mascara_int(prefixo))
    return Exercicio("rede", f"Qual é o endereço de rede de {_texto_ip(ip)}/{prefixo}?", resposta, prefixo, "ex.: 10.0.0.0",
                     _texto_dos_passos("Endereço de rede = endereço E máscara, bit a bit.", _passos_da_rede(ip, prefixo), resposta, _atalho(ip, prefixo)))


def _montar_broadcast(ip, prefixo):
    broadcast = (ip & _mascara_int(prefixo)) | (_mascara_int(prefixo) ^ _TUDO)
    passos = _passos_da_rede(ip, prefixo) + [
        ["O broadcast é a rede com todos os bits da parte dos hosts (depois do traço) trocados por 1:", *_linhas_binarias(prefixo, ("Broadcast", broadcast))],
        [f"Volte cada grupo de 8 bits para decimal: {_octetos_em_decimal(broadcast)}. O broadcast é {_texto_ip(broadcast)}."]]
    return Exercicio("broadcast", f"Qual é o endereço de broadcast de {_texto_ip(ip)}/{prefixo}?", _texto_ip(broadcast), prefixo, "ex.: 10.0.0.255",
                     _texto_dos_passos("Broadcast = a rede com todos os bits dos hosts em 1.", passos, _texto_ip(broadcast), _atalho(ip, prefixo)))


def _montar_hosts(prefixo):
    bits, total = 32 - prefixo, 1 << (32 - prefixo)
    passos = [[f"O endereço IPv4 tem 32 bits. Com /{prefixo}, {prefixo} bits são da rede e sobram 32 − {prefixo} = {bits} bits para os hosts."],
              [f"Com {bits} bits dá para formar 2^{bits} = {_milhar(total)} endereços."],
              ["O primeiro endereço é o da rede e o último é o de broadcast: nenhum dos dois vai para um equipamento. "
               f"Hosts úteis = {_milhar(total)} − 2 = {_milhar(total - 2)}."]]
    return Exercicio("hosts", f"Quantos hosts úteis tem um /{prefixo}?", _milhar(total - 2), prefixo, "só o número, ex.: 254",
                     _texto_dos_passos("Hosts úteis = 2^(bits dos hosts) − 2.", passos, _milhar(total - 2)))


def _montar_mascara(prefixo):
    mascara = _mascara_int(prefixo)
    passos = [[f"/{prefixo} quer dizer {prefixo} bits 1 seguidos e, no resto ({32 - prefixo} bits), zeros:", f"   {_binario(mascara, prefixo)}"],
              [f"Cada grupo de 8 bits vira um número decimal: {_octetos_em_decimal(mascara)}."]]
    posicao, resto = divmod(prefixo, 8)
    atalho = (f"Atalho de prova: os {posicao} primeiros octetos valem 255; no octeto seguinte, {resto} bits 1 valem 256 − 2^{8 - resto} = "
              f"{256 - (1 << (8 - resto))}; os que sobram valem 0.") if resto else None
    return Exercicio("mascara", f"Qual é a máscara de um /{prefixo}?", _texto_ip(mascara), prefixo, "ex.: 255.255.255.0",
                     _texto_dos_passos("Máscara = os bits 1 da rede, seguidos dos bits 0 dos hosts.", passos, _texto_ip(mascara), atalho))


def _montar_subrede(bloco, prefixo_do_bloco, prefixo, host):
    rede = host & _mascara_int(prefixo)
    resposta = f"{_texto_ip(rede)}/{prefixo}"
    passos = _passos_da_rede(host, prefixo) + [
        [f"A sub-rede do host é {resposta}: ela vai de {_texto_ip(rede)} a {_texto_ip(rede + (1 << (32 - prefixo)) - 1)} "
         f"({_milhar(1 << (32 - prefixo))} endereços)."]]
    pergunta = (f"O bloco {_texto_ip(bloco)}/{prefixo_do_bloco} foi dividido em sub-redes /{prefixo}. "
                f"Em qual sub-rede está o host {_texto_ip(host)}? (responda com a rede/CIDR)")
    return Exercicio("subrede", pergunta, resposta, prefixo, "ex.: 10.0.0.0/24",
                     _texto_dos_passos(f"A sub-rede do host é a rede dele com a máscara /{prefixo} (endereço E máscara, bit a bit).", passos, resposta,
                                       _atalho(host, prefixo)))


_MONTAR = {"rede": _montar_rede, "broadcast": _montar_broadcast, "hosts": _montar_hosts, "mascara": _montar_mascara, "subrede": _montar_subrede}


def montar_exercicio(tipo, *parametros):
    """O exercício do `tipo` com estes números (rede e broadcast: endereço e prefixo; hosts e mascara: prefixo; subrede: endereço do bloco,
    prefixo do bloco, prefixo das sub-redes e endereço do host). Sem sorteio, para conferir contas conhecidas."""
    if tipo not in _MONTAR:
        raise ValueError(f"tipo de exercício desconhecido: {tipo}")
    return _MONTAR[tipo](*parametros)


def _sortear_host(rng):
    """(endereço de um host, prefixo) numa rede privada de verdade; o host nunca é o endereço de rede nem o de broadcast."""
    base, prefixo_da_faixa = rng.choice(_FAIXAS)
    prefixo = rng.randint(prefixo_da_faixa, 30)
    tamanho = 1 << (32 - prefixo)
    rede = base | (rng.randrange(1 << (32 - prefixo_da_faixa)) & ~(tamanho - 1))
    return rede + rng.randint(1, tamanho - 2), prefixo


def _sortear_subrede(rng):
    """(bloco, prefixo do bloco, prefixo das sub-redes, host): um host qualquer de dentro de um bloco de /16 a /24."""
    base, prefixo_da_faixa = rng.choice(_FAIXAS)
    prefixo_do_bloco = rng.randint(16, 24)
    prefixo = rng.randint(prefixo_do_bloco + 2, min(30, prefixo_do_bloco + 8))
    bloco = base | (rng.randrange(1 << (32 - prefixo_da_faixa)) & ~((1 << (32 - prefixo_do_bloco)) - 1))
    return bloco, prefixo_do_bloco, prefixo, bloco + rng.randrange(1 << (32 - prefixo_do_bloco))


def gerar_exercicio(rng=None, tipo=None):
    """Um exercício sorteado (ou do `tipo` pedido). Com `rng` (random.Random(semente)) o sorteio se repete igual, para os testes.
    shortcut: um exercício por vez, sem repetição espaçada nem lista de erros; melhorar se a pessoa pedir."""
    rng = rng or random.Random()
    tipo = tipo or rng.choice(TIPOS)
    if tipo in ("rede", "broadcast"):
        return montar_exercicio(tipo, *_sortear_host(rng))
    if tipo == "hosts":
        return montar_exercicio(tipo, rng.randint(16, 30))
    if tipo == "mascara":
        return montar_exercicio(tipo, rng.randint(8, 30))
    if tipo == "subrede":
        return montar_exercicio(tipo, *_sortear_subrede(rng))
    raise ValueError(f"tipo de exercício desconhecido: {tipo}")


def conferir(exercicio, resposta):
    """(acertou, mensagem). Espaços sobrando não atrapalham, e o endereço pode vir com ou sem a /barra. Resposta que não dá para ler levanta
    ErroRede (e não conta como erro)."""
    limpa = re.sub(r"\s+", "", resposta or "")
    if not limpa:
        raise ErroRede("Escreva a resposta primeiro.")
    if len(limpa) > 40:
        raise ErroRede("A resposta é um endereço ou um número curto: confira o que você escreveu.")
    if exercicio.tipo == "hosts":
        if not re.fullmatch(r"[0-9]+(\.[0-9]{3})*", limpa):  # 65534 ou 65.534 (com o ponto de milhar)
            raise ErroRede(f"Escreva só o número de hosts, por exemplo 254 (você escreveu “{limpa}”).")
        numero = int(limpa.replace(".", ""))
        certo = numero == int(exercicio.resposta.replace(".", ""))
        dica = " Você contou todos os endereços: lembre de tirar o de rede e o de broadcast (− 2)." if numero == 1 << (32 - exercicio.prefixo) else ""
    else:
        endereco, _, sufixo = limpa.partition("/")
        try:
            valor = str(ipaddress.IPv4Address(endereco))
        except ValueError:
            raise ErroRede(f"Não entendi “{limpa}”: escreva um endereço com quatro números separados por ponto, como 10.0.0.0.") from None
        certo = valor == exercicio.resposta.partition("/")[0] and sufixo in ("", str(exercicio.prefixo))
        dica = ""
    return (True, "Certo!") if certo else (False, f"Não é essa. A resposta certa é {exercicio.resposta}.{dica}")


# --- Placar (a única coisa que fica no banco do app) ---
def _contador(nome):
    try:
        return max(0, int(cand_db.meta_obter(PREFIXO + nome) or 0))
    except ValueError:
        return 0  # Valor ilegível no banco: começa do zero, sem erro


def placar():
    """(acertos, erros) do treino, guardados no banco do app, só neste computador."""
    return _contador("acertos"), _contador("erros")


def registrar(acertou):
    """Soma um acerto ou um erro no placar e devolve o placar novo."""
    nome = "acertos" if acertou else "erros"
    cand_db.meta_salvar(PREFIXO + nome, _contador(nome) + 1)
    return placar()
