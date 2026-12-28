"""Calculadoras de infraestrutura, para quem faz suporte e infraestrutura de TI: tempo de transferência de um arquivo, capacidade de RAID, janela de
backup, disponibilidade (SLA, peças em série e em paralelo), autonomia de nobreak e conversor de unidades (KB, KiB, bits...). Cada calculadora recebe o
que foi digitado (números como 1.500,5 ou 1500.5) e devolve o resultado, a conta passo a passo, uma frase para dizer na entrevista e as premissas.
É só aritmética exata (fractions): sem IA, sem internet e sem banco; nada do que você digita é guardado."""
import math
import re
from collections import namedtuple
from fractions import Fraction

LIMITE = 10 ** 15  # shortcut: acima disso a conta perde o sentido e o texto fica ilegível; subir se alguém pedir
MAX_DISCOS = 64  # shortcut: RAID de casa e de escritório pequeno; subir se alguém pedir
MAX_DIAS = 365  # shortcut: retenção de até um ano; subir se alguém pedir
MAX_COMPONENTES = 5
SEGUNDOS_POR_ANO = 365 * 86400  # shortcut: ano de 365 dias, sem bissexto; acrescentar se alguém pedir
UNIDADES = {"bit": Fraction(1, 8), "byte": 1, "KB": 10 ** 3, "MB": 10 ** 6, "GB": 10 ** 9, "TB": 10 ** 12,  # Bytes de cada unidade: as decimais são as do
            "KiB": 2 ** 10, "MiB": 2 ** 20, "GiB": 2 ** 30, "TiB": 2 ** 40}                                  # fabricante, as binárias as que o Windows mostra
TAMANHOS = ("MB", "GB", "TB", "MiB", "GiB", "TiB")  # Unidades do arquivo a copiar
TAMANHOS_BACKUP = ("GB", "TB", "GiB", "TiB")
TAMANHOS_DISCO = ("GB", "TB")
NIVEIS = ("RAID 0", "RAID 1", "RAID 5", "RAID 6", "RAID 10")
PERIODOS = {"dia": 1, "semana": 7, "mês (30 dias)": 30, "ano (365 dias)": 365}  # Quantos dias tem cada período
MODOS_SLA = ("Porcentagem → tempo fora do ar", "Tempo fora do ar → porcentagem", "Componentes em série", "Componentes em paralelo")
SUGESTOES_SLA = ("99", "99,5", "99,9", "99,95", "99,99", "99,999")
T_TRANSFERENCIA, T_RAID, T_BACKUP, T_SLA, T_NOBREAK, T_CONVERSOR = ("Tempo de transferência", "Capacidade de RAID", "Janela de backup", "Disponibilidade e SLA",
                                                                    "Nobreak (autonomia)", "Conversor de unidades")


class ErroInfra(ValueError):
    """Entrada que não dá para calcular (número, faixa, nível de RAID...); a mensagem já vem em português simples."""


# --- Ler o que foi digitado ---
_INTEIRO = re.compile(r"[0-9]+")
_VIRGULA = re.compile(r"[0-9]*,[0-9]+")  # 3500,5
_PONTO = re.compile(r"[0-9]*\.[0-9]+")  # 1500.5
_MILHAR = re.compile(r"[1-9][0-9]{0,2}(?:\.[0-9]{3})+(?:,[0-9]+)?")  # 1.500 e 1.500,5
_AMBIGUO = re.compile(r"[1-9][0-9]{0,2}\.[0-9]{3}")  # 1.500 (milhar) ou 99.999 (decimal)?


def _eco(texto):
    """O que o usuário digitou, sem deixar um texto gigante estourar a mensagem."""
    return texto if len(texto) <= 30 else texto[:30] + "…"


def _fracao(texto):
    """O número escrito no formato brasileiro (1.500,5) ou com ponto decimal (1500.5); None se o formato não for um destes."""
    if len(texto) > 60:  # Nenhum número de verdade é tão comprido, e o Python recusa (com erro técnico) inteiros de milhares de dígitos
        return None
    if _MILHAR.fullmatch(texto):
        return Fraction(texto.replace(".", "").replace(",", "."))
    if _VIRGULA.fullmatch(texto):
        return Fraction(texto.replace(",", "."))
    if _INTEIRO.fullmatch(texto) or _PONTO.fullmatch(texto):
        return Fraction(texto)
    return None


def ler(texto, rotulo, minimo=None, maximo=LIMITE, inteiro=False):
    """O número escrito em `texto` (Fraction; int se `inteiro`). Vazio, texto solto e negativo são recusados com uma mensagem em português; zero também,
    a não ser que `minimo` seja dado (então vale de `minimo` a `maximo`, as pontas incluídas). Ponto com 3 dígitos depois ('1.500') é milhar, como se
    escreve no Brasil; só vira decimal ('99.999') quando o milhar passaria do `maximo`."""
    s = "" if texto is None else str(texto).strip()
    if not s:
        raise ErroInfra(f"{rotulo}: escreva um número (o campo está vazio).")
    negativo = s[0] in "-−"
    valor = _fracao(s[1:] if negativo else s)
    if valor is None:
        raise ErroInfra(f"{rotulo}: não entendi “{_eco(s)}”. Escreva só o número, como 1.500,5 ou 1500.5.")
    if negativo and valor:
        raise ErroInfra(f"{rotulo}: não pode ser negativo.")
    if valor > maximo and _AMBIGUO.fullmatch(s):
        valor = Fraction(s)
    if inteiro and valor.denominator != 1:
        raise ErroInfra(f"{rotulo}: escreva um número inteiro, sem vírgula (você escreveu {_eco(s)}).")
    if minimo is None and valor == 0:
        raise ErroInfra(f"{rotulo}: precisa ser maior que zero.")
    if valor > maximo or (minimo is not None and valor < minimo):
        if valor > maximo and maximo == LIMITE:
            raise ErroInfra(f"{rotulo}: número grande demais.")
        inicio = "maior que zero e até" if minimo is None else f"de {numero(minimo)} a"
        raise ErroInfra(f"{rotulo}: escreva um valor {inicio} {numero(maximo)} (você escreveu {_eco(s)}).")
    return int(valor) if inteiro else valor


def ler_pct(texto, rotulo, minimo=None, maximo=100):
    """Como ler(), mas aceita o sinal de % no fim ('99,9%')."""
    s = "" if texto is None else str(texto).strip()
    return ler(s[:-1] if s.endswith("%") else s, rotulo, minimo, maximo)


def _opcao(valores, nome, opcoes):
    """O que está escolhido num menu. Fora da lista não é erro de digitação (a janela e o celular só oferecem as da lista): é ValueError."""
    escolhida = valores.get(nome)
    if escolhida not in opcoes:
        raise ValueError(f"opção inválida em {nome}")
    return escolhida


# --- Escrever os números ---
def numero(valor, casas=2):
    """1234.5 -> '1.234,5': ponto nos milhares, vírgula nos decimais, sem zeros sobrando; arredonda para o mais próximo (metade para cima)."""
    valor = Fraction(valor)
    n = math.floor(abs(valor) * 10 ** casas + Fraction(1, 2))  # O valor × 10^casas, arredondado
    sinal = "-" if valor < 0 else ""
    if n == 0 and valor:  # Pequeno demais para as casas pedidas: notação científica curta
        return sinal + f"{float(abs(valor)):.2e}".replace(".", ",")
    inteira, decimais = divmod(n, 10 ** casas)
    return sinal + f"{inteira:,}".replace(",", ".") + (("," + str(decimais).zfill(casas).rstrip("0")) if decimais else "")


def _plural(n, singular, plural=None):
    return f"{n} {singular if n == 1 else plural or singular + 's'}"


def duracao(segundos):
    """4100 -> '1 h 8 min 20 s'; arredonda para o segundo mais próximo, e menos de 1 s vira 'menos de 1 s'."""
    segundos = Fraction(segundos)
    if segundos <= 0:
        return "0 s"
    if segundos < 1:
        return "menos de 1 s"
    dias, resto = divmod(math.floor(segundos + Fraction(1, 2)), 86400)
    horas, resto = divmod(resto, 3600)
    minutos, segs = divmod(resto, 60)
    partes = ((f"{numero(dias, 0)} {'dia' if dias == 1 else 'dias'}", dias), (f"{horas} h", horas), (f"{minutos} min", minutos), (f"{segs} s", segs))
    return " ".join(texto for texto, quantos in partes if quantos)


def aprox(segundos):
    """Um tempo como se diz numa conversa: 2592 -> 'uns 43 minutos'; 31536 -> 'cerca de 8,8 horas'."""
    s = Fraction(segundos)
    if s <= 0:
        return "zero segundos"
    if s < 1:
        return "menos de 1 segundo"
    if s < 90:
        n = math.floor(s + Fraction(1, 2))
        return "cerca de 1 segundo" if n == 1 else f"uns {n} segundos"
    if s < 5400:
        return f"uns {math.floor(s / 60 + Fraction(1, 2))} minutos"
    if s < 172800:
        return f"cerca de {numero(s / 3600, 1)} horas"
    return f"cerca de {numero(s / 86400, 1)} dias"


# --- O resultado de uma calculadora ---
# linhas: [(rótulo, valor)]; conta: os passos; lembretes: avisos que valem sempre; numeros: os valores exatos (Fraction) para quem quiser conferir
Resultado = namedtuple("Resultado", "titulo linhas conta entrevista lembretes premissas numeros")


def texto_do_resultado(r):
    """O resultado como texto para ler e copiar: números, a conta, a frase da entrevista, os lembretes e as premissas."""
    largura = max(len(rotulo) for rotulo, _ in r.linhas) + 2
    blocos = [r.titulo, "\n".join(f"{(rotulo + ':').ljust(largura)}{valor}" for rotulo, valor in r.linhas),
              "A conta:\n" + "\n".join(f"{i}) {passo}" for i, passo in enumerate(r.conta, 1)),
              f"Como dizer na entrevista:\n“{r.entrevista}”", *(f"⚠ {aviso}" for aviso in r.lembretes), f"Premissas: {r.premissas}"]
    return "\n\n".join(blocos)


def _em_mb(tamanho, un):
    """(tamanho em MB decimais, o passo da conta que mostra isso)."""
    fator = Fraction(UNIDADES[un], 10 ** 6)
    mb = tamanho * fator
    return mb, f"Tamanho em MB: {numero(tamanho)} {un}" + (f" × {numero(fator)} = {numero(mb)} MB." if fator != 1 else ".")


def _tamanho(mb):
    """Um tamanho em MB como gente fala: '2,6 TB', '350 GB'."""
    for un in ("TB", "GB"):
        if mb * 10 ** 6 >= UNIDADES[un]:
            return f"{numero(mb * 10 ** 6 / UNIDADES[un])} {un}"
    return f"{numero(mb)} MB"


# --- 1. Tempo de transferência ---
def transferencia(v):
    tamanho = ler(v.get("tamanho"), "Tamanho do arquivo")
    un = _opcao(v, "tamanho_un", TAMANHOS)
    link = ler(v.get("link"), "Velocidade do link")
    link_un = _opcao(v, "link_un", ("Mbps", "Gbps"))
    eficiencia = ler_pct(v.get("eficiencia"), "Eficiência do link", 10)
    mb, passo_mb = _em_mb(tamanho, un)
    megabits = mb * 8
    mbps_link = link * (1000 if link_un == "Gbps" else 1)  # O link é sempre decimal
    mbps = mbps_link * eficiencia / 100
    segundos, mbs = megabits / mbps, mbps / 8
    conta = [passo_mb,
             f"O link é em bits e o arquivo em bytes: cada byte tem 8 bits, então {numero(mb)} MB × 8 = {numero(megabits)} Mb (megabits).",
             (f"{numero(link)} Gbps = {numero(mbps_link)} Mbps (1 Gbps = 1.000 Mbps). " if link_un == "Gbps" else "")
             + f"Com eficiência de {numero(eficiencia)}%, o link rende {numero(mbps_link)} × {numero(eficiencia)}% = {numero(mbps)} Mbps.",
             f"Tempo = megabits ÷ Mbps = {numero(megabits)} ÷ {numero(mbps)} = {numero(segundos)} s = {duracao(segundos)}.",
             f"Velocidade efetiva em bytes: {numero(mbps)} Mbps ÷ 8 = {numero(mbs)} MB/s."]
    entrevista = (f"Copiar {numero(tamanho)} {un} num link de {numero(link)} {link_un} leva {aprox(segundos)}: o link é em bits e o arquivo em bytes, "
                  f"então {numero(mbps_link)} Mbps dão no máximo {numero(mbps_link / 8)} MB/s, e com {numero(eficiencia)}% de eficiência ficam {numero(mbs)} MB/s.")
    return Resultado(T_TRANSFERENCIA, [("Tempo de transferência", duracao(segundos)), ("Velocidade efetiva", f"{numero(mbs)} MB/s ({numero(mbps)} Mbps)")], conta,
                     entrevista, [f"bits x bytes: o link é em bits e o arquivo em bytes. Divida por 8: {numero(mbps_link)} Mbps são, no máximo, {numero(mbps_link / 8)} MB/s."],
                     "Um arquivo, um link e eficiência constante: protocolo, latência, antivírus e a velocidade do disco gastam parte do link (de 10 a 100%; 80% é um "
                     "palpite comum). O arquivo pode estar em unidades decimais (1 GB = 1.000 MB), como discos e provedores falam, ou binárias (1 GiB = 1.024 MiB), "
                     "como o Windows mostra; o link é sempre decimal (1 Gbps = 1.000 Mbps).", {"segundos": segundos, "mb_por_s": mbs, "mbps": mbps})


# --- 2. Capacidade de RAID ---
# nível: (mínimo de discos, discos úteis, fórmula, a conta com os números, por que parte do espaço some, falhas(n) -> (quantas com certeza, texto, texto curto))
_RAID = {
    0: (2, lambda n: n, "n × tamanho", "{n} × {t}", "os discos só somam espaço e velocidade, sem nenhuma proteção",
        lambda n: (0, "nenhum: se 1 disco falhar, todos os dados se perdem", "nenhuma falha de disco")),
    1: (2, lambda n: 1, "tamanho de 1 disco", "{t}", "todos os discos guardam a mesma cópia",
        lambda n: (n - 1, f"{n - 1} (todos menos um: basta sobrar 1 disco)", f"a falha de {_plural(n - 1, 'disco')}")),
    5: (3, lambda n: n - 1, "(n − 1) × tamanho", "({n} − 1) × {t}", "o espaço de 1 disco vai para a paridade",
        lambda n: (1, "1 disco", "a falha de 1 disco")),
    6: (4, lambda n: n - 2, "(n − 2) × tamanho", "({n} − 2) × {t}", "o espaço de 2 discos vai para a paridade",
        lambda n: (2, "2 discos", "a falha de 2 discos")),
    10: (4, lambda n: n // 2, "(n ÷ 2) × tamanho", "({n} ÷ 2) × {t}", "metade dos discos é cópia (espelho) da outra metade",
         lambda n: (1, f"1 disco com certeza; até {n // 2} se cada falha cair num par de espelho diferente (se os 2 discos de um mesmo par falharem, os dados se perdem)",
                    f"a falha de 1 disco com certeza (até {n // 2} se forem de pares diferentes)")),
}


def raid(v):
    nome = _opcao(v, "nivel", NIVEIS)
    nivel = int(nome.split()[1])
    n = ler(v.get("discos"), "Número de discos", 0, MAX_DISCOS, inteiro=True)
    tamanho = ler(v.get("disco"), "Tamanho de cada disco")
    un = _opcao(v, "disco_un", TAMANHOS_DISCO)
    minimo, uteis, formula, com_numeros, porque, falhas = _RAID[nivel]
    if n < minimo:
        raise ErroInfra(f"{nome} precisa de pelo menos {minimo} discos (você escreveu {n}).")
    if nivel == 10 and n % 2:
        raise ErroInfra(f"{nome} precisa de um número par de discos, para formar os pares de espelho (você escreveu {n}). Tente {n - 1} ou {n + 1}.")
    util, bruta = uteis(n) * tamanho, n * tamanho
    perda = (bruta - util) / bruta
    certas, falhas_texto, falhas_curto = falhas(n)
    em_bytes = util * UNIDADES[un]
    tib, gib = em_bytes / UNIDADES["TiB"], em_bytes / UNIDADES["GiB"]
    windows = (numero(tib), "TB", "TiB") if tib >= 1 else (numero(gib), "GB", "GiB")  # O Windows escreve TB e GB, mas conta em TiB e GiB
    t = f"{numero(tamanho)} {un}"
    conta = [f"Capacidade bruta = {n} discos × {t} = {numero(bruta)} {un}.",
             f"{nome}: capacidade útil = {formula} = {com_numeros.format(n=n, t=t)} = {numero(util)} {un}.",
             f"Parte perdida = ({numero(bruta)} − {numero(util)}) ÷ {numero(bruta)} = {numero(perda * 100)}% do espaço: {porque}.",
             f"No Windows: {numero(util)} {un} = {windows[0]} {windows[2]}. O fabricante conta de 1.000 em 1.000 e o Windows de 1.024 em 1.024, por isso o "
             f"número que aparece é menor (e ele escreve {windows[1]}, mas é {windows[2]})."]
    linhas = [("Capacidade útil", f"{numero(util)} {un}"), ("Capacidade bruta (soma dos discos)", f"{numero(bruta)} {un}"),
              ("Espaço “perdido”", f"{numero(perda * 100)}% ({numero(bruta - util)} {un})"), ("Discos que podem falhar", falhas_texto),
              ("No Windows", f"cerca de {windows[0]} {windows[1]} (na verdade {windows[2]})"), ("Mínimo de discos do nível", f"{minimo}" + (" (e par)" if nivel == 10 else ""))]
    entrevista = (f"{nome} com {n} discos de {t} dá {numero(util)} {un} úteis (perde {numero(perda * 100)}% do espaço, porque {porque}) e aguenta {falhas_curto}. "
                  "RAID não é backup.")
    return Resultado(T_RAID, linhas, conta, entrevista,
                     ["RAID não é backup: ele protege contra a falha de disco, não contra apagar sem querer, vírus, incêndio ou erro de configuração. Guarde também uma cópia em outro lugar."],
                     "Os discos são iguais (com tamanhos diferentes, todos valem como o menor). Tamanhos do fabricante, em unidades decimais (1 TB = 1.000 GB). A conta não "
                     "desconta disco reserva (hot spare), formatação nem o espaço que o controlador reserva.",
                     {"util": util, "bruta": bruta, "perda": perda, "falhas": certas, "minimo": minimo})


# --- 3. Janela de backup ---
def _veredito(uso):
    """`uso` é a parte da janela que o backup ocupa (1 = a janela inteira)."""
    return "cabe com folga" if uso <= Fraction(4, 5) else "cabe, mas apertado" if uso <= 1 else "não cabe"


def backup(v):
    tamanho = ler(v.get("tamanho"), "Tamanho do backup completo")
    un = _opcao(v, "tamanho_un", TAMANHOS_BACKUP)
    velocidade = ler(v.get("velocidade"), "Velocidade efetiva (MB/s)")
    janela = ler(v.get("janela"), "Janela disponível (horas)")
    mudanca = ler_pct(v.get("mudanca"), "Mudança por dia", 0)
    dias = ler(v.get("dias"), "Dias de retenção", 1, MAX_DIAS, inteiro=True)
    mb, passo_mb = _em_mb(tamanho, un)
    inc = mb * mudanca / 100
    janela_s = janela * 3600
    s_completo, s_inc = mb / velocidade, inc / velocidade
    uso, uso_inc = s_completo / janela_s, s_inc / janela_s
    # shortcut: 1 completo + (N − 1) incrementais, sem compressão nem deduplicação; trocar por um modelo semanal (completo + diferencial) se alguém pedir
    retencao = mb + (dias - 1) * inc
    minima = mb / janela_s
    conta = [passo_mb, f"Duração do completo = {numero(mb)} MB ÷ {numero(velocidade)} MB/s = {numero(s_completo)} s = {duracao(s_completo)}.",
             f"A janela de {numero(janela)} h tem {numero(janela_s)} s. O completo usa {numero(s_completo)} ÷ {numero(janela_s)} = {numero(uso * 100)}% dela: "
             f"{_veredito(uso)} (até 80%: cabe com folga; até 100%: cabe, mas apertado; acima disso: não cabe).",
             f"Incremental: {numero(mudanca)}% de {_tamanho(mb)} = {_tamanho(inc)} por dia; ÷ {numero(velocidade)} MB/s = {duracao(s_inc)}, "
             f"{numero(uso_inc * 100)}% da janela ({_veredito(uso_inc)}).",
             f"Retenção de {_plural(dias, 'dia')} = 1 completo + {_plural(dias - 1, 'incremental', 'incrementais')} = {_tamanho(mb)} + {dias - 1} × {_tamanho(inc)} = "
             f"{_tamanho(retencao)}.",
             f"Velocidade mínima para o completo caber = {numero(mb)} MB ÷ {numero(janela_s)} s = {numero(minima)} MB/s."]
    linhas = [("Backup completo", f"{duracao(s_completo)}: usa {numero(uso * 100)}% da janela, {_veredito(uso)}"),
              ("Backup incremental", f"{duracao(s_inc)} ({_tamanho(inc)} por dia): usa {numero(uso_inc * 100)}% da janela, {_veredito(uso_inc)}"),
              (f"Espaço para {_plural(dias, 'dia')}", f"{_tamanho(retencao)} (1 completo + {_plural(dias - 1, 'incremental', 'incrementais')})"),
              ("Velocidade mínima para o completo caber", f"{numero(minima)} MB/s")]
    entrevista = (f"Um backup completo de {_tamanho(mb)} a {numero(velocidade)} MB/s leva {aprox(s_completo)} e, numa janela de {numero(janela)} h, {_veredito(uso)}; "
                  f"com {numero(mudanca)}% de mudança por dia o incremental leva {aprox(s_inc)}, e guardar {_plural(dias, 'dia')} pede uns {_tamanho(retencao)}.")
    return Resultado(T_BACKUP, linhas, conta, entrevista, [],
                     "Simplificação: 1 backup completo + (N − 1) incrementais, sem compressão nem deduplicação (que costumam diminuir o espaço) e com a mesma velocidade o "
                     "tempo todo. A mudança por dia é a mesma todo dia e o incremental guarda só o que mudou desde o dia anterior.",
                     {"s_completo": s_completo, "uso": uso, "s_incremental": s_inc, "uso_incremental": uso_inc, "retencao_mb": retencao, "minima_mb_por_s": minima})


# --- 4. Disponibilidade e SLA ---
def _sla_tempo(v):
    pct = ler_pct(v.get("pct"), "Disponibilidade")
    indisp = 1 - pct / 100
    segundos = {nome: indisp * dias * 86400 for nome, dias in PERIODOS.items()}
    conta = [f"Fora do ar permitido = 100% − {numero(pct, 6)}% = {numero(indisp * 100, 6)}% do tempo."]
    conta += [f"{nome.capitalize()}: {numero(dias * 1440)} min × {numero(indisp * 100, 6)}% = {numero(indisp * dias * 1440, 4)} min = {duracao(segundos[nome])}."
              for nome, dias in PERIODOS.items()]
    entrevista = (f"{numero(pct, 6)}% de disponibilidade deixa {aprox(segundos['mês (30 dias)'])} fora do ar por mês e {aprox(segundos['ano (365 dias)'])} por ano.")
    return Resultado(T_SLA, [(f"Por {nome}", duracao(seg)) for nome, seg in segundos.items()], conta, entrevista,
                     ["Cada “9” a mais divide o tempo fora do ar por 10 (99% → 99,9% → 99,99%); 99,999% é o famoso “cinco noves”."],
                     "Mês de 30 dias e ano de 365 dias. A conta é o teto: contratos reais costumam tirar da conta as manutenções combinadas e medem num período fixo "
                     "(muitas vezes por mês); confira o texto do contrato.", {"pct": pct, "segundos": segundos})


def _sla_percentual(v):
    fora = ler(v.get("fora"), "Minutos fora do ar", 0)
    periodo = _opcao(v, "periodo", tuple(PERIODOS))
    total = PERIODOS[periodo] * 1440
    if fora > total:
        raise ErroInfra(f"Minutos fora do ar: o período “{periodo}” só tem {numero(total)} minutos (você escreveu {numero(fora)}).")
    pct = (1 - fora / total) * 100
    conta = [f"Disponibilidade = (período − fora do ar) ÷ período = ({numero(total)} − {numero(fora)}) ÷ {numero(total)} = {numero(pct / 100, 8)} = {numero(pct, 6)}%."]
    entrevista = f"Ficar {aprox(fora * 60)} fora do ar em 1 {periodo} dá {numero(pct, 6)}% de disponibilidade."
    return Resultado(T_SLA, [("Disponibilidade", f"{numero(pct, 6)}%"), ("Tempo fora do ar", duracao(fora * 60)), ("Período", f"{periodo}: {numero(total)} minutos")], conta,
                     entrevista, [], "Mês de 30 dias e ano de 365 dias. A conta soma o tempo todo fora do ar, sem separar uma queda grande de várias pequenas.",
                     {"pct": pct, "total_min": total})


def compor(em_serie, textos):
    """Peças em série (a disponibilidade multiplica e cai) ou em paralelo (as indisponibilidades multiplicam e a disponibilidade sobe), de 2 a 5. Os
    `textos` em branco são ignorados."""
    itens = [(i, t) for i, t in enumerate(textos, 1) if str("" if t is None else t).strip()]
    if len(itens) < 2:
        raise ErroInfra("Preencha pelo menos 2 componentes: com uma peça só não há o que combinar.")
    if len(itens) > MAX_COMPONENTES:
        raise ErroInfra(f"Use no máximo {MAX_COMPONENTES} componentes.")
    pcts = [ler_pct(t, f"Componente {i}") for i, t in itens]
    a = [p / 100 for p in pcts]
    total = math.prod(a) if em_serie else 1 - math.prod(1 - x for x in a)
    ano = (1 - total) * SEGUNDOS_POR_ANO
    unica = min(pcts) if em_serie else max(pcts)
    lista = ", ".join(f"{numero(p, 6)}%" for p in pcts)
    if em_serie:
        conta = [f"Em série, se uma peça para o conjunto para: as disponibilidades se multiplicam: {' × '.join(numero(x, 8) for x in a)} = {numero(total, 8)} = "
                 f"{numero(total * 100, 6)}%.",
                 f"O conjunto ficou pior que a pior peça sozinha ({numero(unica, 6)}%): cada peça a mais é mais um risco."]
        entrevista = (f"Em série as disponibilidades se multiplicam e a cadeia piora: {len(a)} peças ({lista}) dão só {numero(total * 100, 6)}%, "
                      f"ou {aprox(ano)} fora do ar por ano, pior que a pior peça sozinha.")
    else:
        conta = [f"Indisponibilidade de cada peça = 1 − disponibilidade: {'; '.join(f'1 − {numero(x, 8)} = {numero(1 - x, 8)}' for x in a)}.",
                 f"Em paralelo o conjunto só para se todas as peças pararem juntas: as indisponibilidades se multiplicam: {' × '.join(numero(1 - x, 8) for x in a)} = "
                 f"{numero(1 - total, 10)}.",
                 f"Disponibilidade = 1 − {numero(1 - total, 10)} = {numero(total, 10)} = {numero(total * 100, 6)}%."]
        entrevista = (f"Em paralelo (redundância) o conjunto só para se todas as peças pararem juntas: {len(a)} peças ({lista}) dão {numero(total * 100, 6)}%, "
                      f"só {aprox(ano)} fora do ar por ano, melhor que a melhor peça sozinha.")
    conta.append(f"Fora do ar por ano = (1 − {numero(total, 10)}) × 365 dias = {duracao(ano)}.")
    linhas = [("Disponibilidade em série" if em_serie else "Disponibilidade em paralelo", f"{numero(total * 100, 6)}%"), ("Fora do ar por ano", duracao(ano)),
              ("Peça mais fraca sozinha" if em_serie else "Peça mais forte sozinha",
               f"{numero(unica, 6)}% ({duracao((1 - unica / 100) * SEGUNDOS_POR_ANO)} fora do ar por ano)")]
    return Resultado(T_SLA, linhas, conta, entrevista, [],
                     "As peças falham uma de cada vez, sem uma derrubar a outra, e a peça reserva assume na hora e sem falha. Na prática, a troca para a reserva (failover), "
                     "uma causa comum (a mesma sala, a mesma energia, a mesma configuração) e o próprio balanceador pioram o resultado. Ano de 365 dias.",
                     {"total": total, "s_por_ano": ano})


def disponibilidade(v):
    modo = _opcao(v, "modo", MODOS_SLA)
    if modo == MODOS_SLA[0]:
        return _sla_tempo(v)
    if modo == MODOS_SLA[1]:
        return _sla_percentual(v)
    return compor(modo == MODOS_SLA[2], [v.get(f"c{i}") for i in range(1, MAX_COMPONENTES + 1)])


# --- 5. Nobreak (autonomia) ---
def nobreak(v):
    carga = ler(v.get("carga"), "Carga ligada ao nobreak")
    carga_un = _opcao(v, "carga_un", ("W", "VA"))
    fp = ler(v.get("fp"), "Fator de potência", Fraction(1, 10), 1) if carga_un == "VA" else None
    tensao = ler(v.get("tensao"), "Tensão da bateria (V)")
    capacidade = ler(v.get("capacidade"), "Capacidade da bateria (Ah)")
    eficiencia = ler_pct(v.get("eficiencia"), "Eficiência do nobreak", 10)
    descarga = ler_pct(v.get("descarga"), "Descarga útil da bateria", 10)
    watts = carga * fp if fp else carga
    cheia = tensao * capacidade
    wh = cheia * descarga / 100 * eficiencia / 100
    minutos = wh / watts * 60
    folga = (watts / Fraction(4, 5), watts / Fraction(7, 10))  # Carga em 80% e em 70% da potência do nobreak
    conta = ([f"Carga em watts = VA × fator de potência = {numero(carga)} × {numero(fp)} = {numero(watts)} W."] if fp else []) + [
        f"Bateria: {numero(tensao)} V × {numero(capacidade)} Ah = {numero(cheia)} Wh de energia guardada.",
        f"Só se usa a descarga útil ({numero(descarga)}%) e o nobreak perde parte na conversão (eficiência de {numero(eficiencia)}%): "
        f"{numero(cheia)} × {numero(descarga)}% × {numero(eficiencia)}% = {numero(wh)} Wh.",
        f"Autonomia = Wh ÷ W × 60 = {numero(wh)} ÷ {numero(watts)} × 60 = {numero(minutos)} min.",
        f"Folga: a carga deve ficar abaixo de 70% a 80% da potência do nobreak. Para {numero(watts)} W, o nobreak precisa ter de {numero(folga[0])} W "
        f"(carga em 80%) a {numero(folga[1])} W (carga em 70%)."]
    linhas = [("Autonomia (ordem de grandeza)", f"{aprox(minutos * 60)} ({numero(minutos)} min)"), ("Energia útil da bateria", f"{numero(wh)} Wh"),
              ("Carga em watts", f"{numero(watts)} W"), ("Potência mínima do nobreak", f"de {numero(folga[0])} W a {numero(folga[1])} W (carga em 80% a 70% da potência dele)")]
    entrevista = (f"Com {numero(carga)} {carga_un} ligados e uma bateria de {numero(tensao)} V e {numero(capacidade)} Ah, a autonomia é de {aprox(minutos * 60)}, "
                  "mas só como ordem de grandeza: bateria velha, calor e carga que muda alteram muito.")
    return Resultado(T_NOBREAK, linhas, conta, entrevista,
                     ["ORDEM DE GRANDEZA: bateria velha, calor e carga que muda alteram muito a autonomia. Para um número firme, use a tabela do fabricante ou teste com a carga de verdade.",
                      "Regra de folga: a carga deve ficar abaixo de 70% a 80% da potência do nobreak (nobreak é vendido em VA: veja na etiqueta quantos watts ele entrega)."],
                     "Carga constante e bateria em bom estado. Wh = V × Ah × descarga útil × eficiência: a descarga útil (padrão 80%) é a parte da bateria que se usa sem "
                     "estragá-la e a eficiência (padrão 85%) é o que o nobreak perde ao converter. Várias baterias: em série somam a tensão (2 de 12 V = 24 V, com os mesmos Ah); "
                     "em paralelo somam os Ah (2 de 7 Ah = 14 Ah, com a mesma tensão). O fator de potência 0,7 é só um palpite para quando a etiqueta não diz; se a carga já "
                     "está em W, use W.", {"minutos": minutos, "wh": wh, "watts": watts, "potencia_minima": folga})


# --- 6. Conversor de unidades ---
_PAR = {"bit": "byte", "byte": "bit", "KB": "KiB", "MB": "MiB", "GB": "GiB", "TB": "TiB", "KiB": "KB", "MiB": "MB", "GiB": "GB", "TiB": "TB"}


def _unidade(un, quantidade):
    """'bit' ou 'bits' conforme a quantidade (até 1, no singular, como em português); as outras unidades são siglas e não mudam."""
    return {"bit": "bits", "byte": "bytes"}.get(un, un) if quantidade > 1 else un


def conversor(v):
    valor = ler(v.get("valor"), "Valor")
    un = _opcao(v, "unidade", tuple(UNIDADES))
    em_bytes = valor * UNIDADES[un]
    todas = {u: em_bytes / fator for u, fator in UNIDADES.items()}
    par, equivale = _PAR[un], numero(em_bytes / UNIDADES[_PAR[un]], 4)
    conta = [f"Tudo passa pelo byte: {numero(valor)} {un} × {numero(UNIDADES[un], 6)} bytes por {un} = {numero(em_bytes, 6)} bytes.",
             "Daí, para cada unidade: bytes ÷ bytes da unidade (1 KB = 1.000 bytes; 1 KiB = 1.024 bytes; 1 byte = 8 bits)."]
    verbo = "equivale" if valor <= 1 else "equivalem"
    if un in ("bit", "byte"):
        entrevista = f"{numero(valor)} {_unidade(un, valor)} {verbo} a {equivale} {_unidade(par, em_bytes / UNIDADES[par])} (1 byte tem 8 bits)."
    elif un.endswith("iB"):
        entrevista = f"{numero(valor)} {un} no Windows {verbo} a {equivale} {par} do fabricante, que conta de 1.000 em 1.000."
    else:
        entrevista = (f"{numero(valor)} {un} do fabricante {verbo} a {equivale} {par}, que é o que o Windows mostra (ele escreve {un}): o fabricante conta de 1.000 "
                      "em 1.000 e o Windows de 1.024 em 1.024.")
    um_tb = numero(Fraction(UNIDADES["TB"], UNIDADES["GiB"]), 0)
    return Resultado(T_CONVERSOR, [(u, numero(x, 4)) for u, x in todas.items()], conta, entrevista,
                     [f"Um disco de 1 TB aparece com cerca de {um_tb} GiB no Windows: o fabricante conta de 1.000 em 1.000 e o Windows, de 1.024 em 1.024 (e escreve “GB”)."],
                     "KB, MB, GB e TB são decimais (1.000); KiB, MiB, GiB e TiB são binárias (1.024). Um byte tem 8 bits. Velocidades de rede (Mbps) são em bits.",
                     todas)


# --- A lista das calculadoras (a janela do PC e a página do celular montam os campos a partir daqui) ---
# opcoes: o campo é um menu (sem rótulo, o menu fica na mesma linha do campo de cima); quando: ("campo", valores) = só vale com essa escolha;
# sugestoes: valores prontos para um campo de texto
Campo = namedtuple("Campo", "nome rotulo padrao opcoes quando sugestoes", defaults=(None, None, None))
Calculadora = namedtuple("Calculadora", "id titulo resumo campos calcular")
CALCULADORAS = (
    Calculadora("transferencia", T_TRANSFERENCIA, "Quanto tempo leva para copiar um arquivo num link de rede, e por que o link é em bits e o arquivo em bytes.",
                (Campo("tamanho", "Tamanho do arquivo", "500"), Campo("tamanho_un", "", "GB", TAMANHOS),
                 Campo("link", "Velocidade do link", "200"), Campo("link_un", "", "Mbps", ("Mbps", "Gbps")),
                 Campo("eficiencia", "Eficiência do link (10 a 100%)", "80")), transferencia),
    Calculadora("raid", T_RAID, "Quanto espaço sobra num RAID 0, 1, 5, 6 ou 10 e quantos discos podem falhar.",
                (Campo("nivel", "Nível do RAID", "RAID 5", NIVEIS), Campo("discos", "Número de discos", "4"),
                 Campo("disco", "Tamanho de cada disco", "4"), Campo("disco_un", "", "TB", TAMANHOS_DISCO)), raid),
    Calculadora("backup", T_BACKUP, "Se o backup completo cabe na janela, quanto leva o incremental e quanto espaço guardar por N dias.",
                (Campo("tamanho", "Tamanho do backup completo", "2"), Campo("tamanho_un", "", "TB", TAMANHOS_BACKUP),
                 Campo("velocidade", "Velocidade efetiva (MB/s)", "100"), Campo("janela", "Janela disponível (horas)", "8"),
                 Campo("mudanca", "Mudança por dia (%)", "5"), Campo("dias", "Dias de retenção", "7")), backup),
    Calculadora("sla", T_SLA, "Quantos minutos fora do ar cada porcentagem permite, o contrário, e o efeito de peças em série e em paralelo.",
                (Campo("modo", "O que calcular", MODOS_SLA[0], MODOS_SLA),
                 Campo("pct", "Disponibilidade (%)", "99,9", None, ("modo", MODOS_SLA[:1]), SUGESTOES_SLA),
                 Campo("fora", "Minutos fora do ar", "43,2", None, ("modo", MODOS_SLA[1:2])),
                 Campo("periodo", "Em um período de", "mês (30 dias)", tuple(PERIODOS), ("modo", MODOS_SLA[1:2])),
                 *[Campo(f"c{i}", f"Componente {i} (%)" + ("" if i < 3 else ", opcional"), "99,9" if i < 3 else "", None, ("modo", MODOS_SLA[2:]))
                   for i in range(1, MAX_COMPONENTES + 1)]), disponibilidade),
    Calculadora("nobreak", T_NOBREAK, "Quantos minutos o nobreak segura a carga (ordem de grandeza) e a folga de potência que ele precisa ter.",
                (Campo("carga", "Carga ligada ao nobreak", "120"), Campo("carga_un", "", "W", ("W", "VA")),
                 Campo("fp", "Fator de potência (só para VA)", "0,7", None, ("carga_un", ("VA",))),
                 Campo("tensao", "Tensão da bateria (V)", "12"), Campo("capacidade", "Capacidade da bateria (Ah)", "7"),
                 Campo("eficiencia", "Eficiência do nobreak (%)", "85"), Campo("descarga", "Descarga útil da bateria (%)", "80")), nobreak),
    Calculadora("conversor", T_CONVERSOR, "Converte bits, bytes, KB a TB (decimais) e KiB a TiB (binárias): por que o disco de 1 TB aparece com 931 GiB no Windows.",
                (Campo("valor", "Valor", "1"), Campo("unidade", "", "TB", tuple(UNIDADES))), conversor)
)


def calculadora(id_da_calculadora):
    """A calculadora com esse id; id que não existe não é erro de digitação: é ValueError."""
    achada = next((c for c in CALCULADORAS if c.id == id_da_calculadora), None)
    if achada is None:
        raise ValueError("essa calculadora não existe")
    return achada


def visiveis(calc, valores):
    """Os campos que a calculadora usa com as escolhas de `valores` (o fator de potência, por exemplo, só vale quando a carga é em VA)."""
    return [c for c in calc.campos if c.quando is None or valores.get(c.quando[0]) in c.quando[1]]


def calcular(id_da_calculadora, valores):
    """O Resultado da calculadora com o que foi digitado (`valores`: nome do campo -> texto). Menu que faltar vale o padrão; número que faltar é erro (vazio)."""
    calc = calculadora(id_da_calculadora)
    if not isinstance(valores, dict):
        raise ValueError("os valores têm que vir num dicionário")
    return calc.calcular({c.nome: valores.get(c.nome, c.padrao if c.opcoes else None) for c in calc.campos})
