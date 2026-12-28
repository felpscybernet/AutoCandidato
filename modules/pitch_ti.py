"""Ensaio do pitch de 1 minuto, para a pergunta de abertura de toda entrevista de TI ("fale sobre você"). Você escreve 4 respostas curtas
(quem é, o que sabe fazer, uma conquista com resultado, o que busca e por quê) e o app liga tudo com frases fixas ("Meu nome é...",
"Trabalho com...", "Um resultado de que me orgulho:...", "Hoje busco..."): nunca inventa tecnologia, empresa, número nem experiência, e o campo
vazio vira [preencha]. As conferências são locais, sem IA e sem internet: tamanho e tempo (130 palavras por minuto), número na conquista, cargo
que você busca, muletas de fala, frases longas e se o texto começa se apresentando, com uma nota de 0 a 100 que mostra a conta. Também cuida do
tempo do ensaio de 60 segundos. No banco do app (meta) ficam só as 4 respostas e os últimos 10 tempos do ensaio com o melhor, neste computador."""
import json
import math
import re
from collections import Counter, namedtuple

from .utils import linha_unica, remover_acentos
import modules.candidaturas as cand_db

PREFIXO = "pitch_ti:"
CHAVE_CAMPOS = PREFIXO + "campos"  # JSON com as 4 respostas
CHAVE_ENSAIOS = PREFIXO + "ensaios"  # JSON com os últimos tempos do ensaio e o melhor
PREENCHA = "[preencha]"  # No lugar do que ficou sem resposta: o app nunca inventa o que falta
LIMITE_CAMPO = 600  # Letras por resposta; acima disso já não é pitch, e o texto pesaria no banco e na tela do celular
ICONES = {"ok": "✔", "aviso": "⚠", "erro": "✘"}
PALAVRAS_POR_MINUTO = 130
IDEAL_MIN, IDEAL_MAX = 110, 150  # A faixa de palavras que dá cerca de 1 minuto
AVISO_CURTO, AVISO_LONGO = 80, 170  # Abaixo ou acima disso o tamanho fica sem nenhum ponto
MAX_PALAVRAS_DA_FRASE = 25
LIMITE_ENSAIO = 60  # Segundos da contagem regressiva
AVISO_FINAL = 10  # Nos últimos segundos o relógio muda de cor
TETO_ENSAIO = 180  # Sem ninguém apertar Parar, o ensaio acaba aqui e o tempo não é guardado
MINIMO_ENSAIO = 10  # Um ensaio mais curto foi clique sem querer e não é guardado
GUARDADOS = 10  # Quantos tempos ficam no banco (além do melhor)

Pergunta = namedtuple("Pergunta", "chave titulo ajuda exemplo")
PERGUNTAS = (
    Pergunta("quem", "1. Quem sou", "Seu nome, a sua área ou cargo e o tempo de experiência (ou “em transição para TI”).",
             "Ana Souza, analista de suporte, 3 anos de experiência"),
    Pergunta("sabe", "2. O que sei fazer", "Duas ou três tecnologias ou habilidades que você realmente usa. O app não acrescenta nenhuma.",
             "Windows, Active Directory e atendimento ao usuário"),
    Pergunta("conquista", "3. Uma conquista com resultado", "Algo que você fez e o que mudou, de preferência com número (quanto, quantos, em quanto tempo).",
             "Reduzi o tempo de resposta dos chamados de 2 horas para 40 minutos"),
    Pergunta("busco", "4. O que busco e por quê", "O cargo e o tipo de empresa, e por que essa empresa.",
             "uma vaga de analista de suporte em uma empresa de tecnologia, porque quero crescer em infraestrutura"),
)
CAMPOS = tuple(p.chave for p in PERGUNTAS)
# (chave, título, pontos): os pontos somam 100 e são a conta da nota
CONFERENCIAS = (("tamanho", "Tamanho e tempo", 30), ("conquista", "Conquista com número", 20), ("cargo", "Cargo que busca", 15),
                ("apresentacao", "Começa se apresentando", 10), ("muletas", "Muletas de fala", 15), ("frases", "Frases longas", 10))
_INFO = {chave: (titulo, maximo) for chave, titulo, maximo in CONFERENCIAS}
Conferencia = namedtuple("Conferencia", "chave titulo estado pontos maximo mensagem")  # estado: ok, aviso ou erro
Conferido = namedtuple("Conferido", "palavras segundos resumo tempo conferencias nota pendencias conta")  # nota: None até o texto estar completo


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def _faltam(n, singular, plural):
    return f"{'falta' if n == 1 else 'faltam'} {_plural(n, singular, plural)}"


# --- As 4 respostas ---
def limpar_campos(campos):
    """As 4 respostas, cada uma numa linha só (quebras e espaços repetidos viram um espaço) e com até LIMITE_CAMPO letras (o corte deixa um …).
    Chave que falta ou valor que não é texto vira vazio: o que vem do banco e do celular não é de confiança."""
    campos = campos if isinstance(campos, dict) else {}
    limpas = {}
    for chave in CAMPOS:
        valor = linha_unica(campos[chave]) if isinstance(campos.get(chave), str) else ""
        limpas[chave] = valor[:LIMITE_CAMPO - 1].rstrip() + "…" if len(valor) > LIMITE_CAMPO else valor
    return limpas


def campos_guardados():
    """As 4 respostas guardadas no banco do app (vazias se nunca foram guardadas ou se o valor guardado está estragado)."""
    try:
        dados = json.loads(cand_db.meta_obter(CHAVE_CAMPOS) or "")
    except ValueError:
        dados = None
    return limpar_campos(dados)


def guardar_campos(campos):
    """Guarda as 4 respostas (já limpas) no banco do app e devolve o que ficou guardado."""
    limpas = limpar_campos(campos)
    cand_db.meta_salvar(CHAVE_CAMPOS, json.dumps(limpas, ensure_ascii=False))
    return limpas


# --- Montar o texto ---
# Quem já escreveu a própria abertura (Sou a Ana..., Busco uma vaga...) não ganha a nossa de novo: "Hoje busco Busco uma vaga" ficaria feio
_ABRE_O_NOME = re.compile(r"(?:meu nome|me chamo|eu sou|sou|ola|oi|bom dia|boa tarde|boa noite)\b")  # Confere o texto sem acento e em minúsculas
_VERBO_DE_SABER = re.compile(r"^(?:eu\s+)?(?:trabalho|atuo)\s+com(?:\s+|$)", re.I)
_VERBO_DE_BUSCAR = re.compile(r"^(?:hoje\s+)?(?:eu\s+)?(?:estou\s+)?(?:busco|buscando|procuro|procurando|quero)(?:\s+|$)", re.I)


def _com_ponto(parte):
    parte = parte.rstrip(" ,;:")
    return parte if parte.endswith((".", "!", "?", "…")) else parte + "."


def montar(campos):
    """O texto do pitch: as 4 respostas ligadas pelas frases fixas, uma por linha. Resposta vazia vira [preencha]; o app nunca acrescenta
    tecnologia, empresa, número nem experiência que você não escreveu."""
    c = limpar_campos(campos)
    ja_se_apresentou = _ABRE_O_NOME.match(remover_acentos(c["quem"]).lower())
    partes = [c["quem"] if ja_se_apresentou else f"Meu nome é {c['quem'] or PREENCHA}",
              f"Trabalho com {_VERBO_DE_SABER.sub('', c['sabe'], count=1) or PREENCHA}",
              f"Um resultado de que me orgulho: {c['conquista'] or PREENCHA}",
              f"Hoje busco {_VERBO_DE_BUSCAR.sub('', c['busco'], count=1) or PREENCHA}"]
    return "\n".join(_com_ponto(p) for p in partes)


def pendencias(texto):
    """Quantos trechos do texto ainda estão com [preencha]."""
    return (texto or "").count(PREENCHA)


# --- Conferir o texto ---
def contar_palavras(texto):
    """Pedaços separados por espaço que têm letra ou número (um traço solto não é palavra)."""
    return sum(1 for p in (texto or "").split() if any(c.isalnum() for c in p))


def tempo_estimado(palavras):
    """Segundos para falar essas palavras a 130 por minuto."""
    return round(palavras * 60 / PALAVRAS_POR_MINUTO)


def formatar_duracao(segundos):
    """58 -> '58 s'; 65 -> '1 min 5 s'; 120 -> '2 min'."""
    minutos, resto = divmod(segundos, 60)
    return f"{segundos} s" if not minutos else f"{minutos} min" + (f" {resto} s" if resto else "")


def frases(texto):
    """As frases do texto (separadas por . ! ? … : ou quebra de linha), sem as vazias. Ponto no meio de um número (2.5) não separa. Os dois pontos
    separam para a nossa frase de ligação (“Um resultado de que me orgulho:”) não pesar na conta da frase que você escreveu."""
    return [f.strip() for f in re.split(r"(?<=[.!?…:])\s+|\n+", texto or "") if contar_palavras(f)]


# "tipo de empresa" é o substantivo, não a muleta; por isso o tipo seguido de de/do/da/dos/das fica de fora
_MULETAS = re.compile(r"\b(tipo(?!\s+(?:de|do|da|dos|das)\b)|ne|entao|assim|basicamente|praticamente|meio\s+que|sei\s+la|acho\s+que)\b")
_COM_ACENTO = {"ne": "né", "entao": "então", "sei la": "sei lá"}


def muletas(texto):
    """As muletas de fala do texto e quantas vezes cada uma aparece, na ordem em que aparecem: {'então': 2, 'tipo': 1}.
    shortcut: lista fixa de 9 muletas e o "assim" conta mesmo em "assim que"; ampliar a lista se o dono pedir."""
    achadas = Counter(re.sub(r"\s+", " ", m) for m in _MULETAS.findall(remover_acentos(texto).lower()))
    return {_COM_ACENTO.get(m, m): n for m, n in achadas.items()}


_NUMERO = re.compile(r"\d|\b(?:dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|vinte|trinta|quarenta|cinquenta|sessenta|setenta|"
                     r"oitenta|noventa|cem|cento|mil|milhao|milhoes|metade|dobro|dobrei|dobrou|dobramos|triplo|triplicei|triplicou|triplicamos)\b")


def tem_numero(trecho):
    """Tem algum número no trecho, em algarismos ou por extenso (dez, metade, dobrei)?
    shortcut: qualquer número vale, até a versão de um programa (Windows 11); melhorar se alguém reclamar."""
    return bool(_NUMERO.search(remover_acentos(trecho).lower()))


# shortcut: lista fixa de cargos e níveis de TI; um cargo que não está nela dá o aviso à toa, e aí é só acrescentar o nome aqui
_CARGO = re.compile(r"\b(?:analista|tecnic[oa]|suporte|desenvolvedora?|dev|programadora?|estagi(?:o|ari[oa])|aprendiz|administradora?|engenheir[oa]|"
                    r"assistente|auxiliar|especialista|consultora?|arquiteto|arquiteta|coordenadora?|gerente|operadora?|cientista|trainee|junior|pleno|"
                    r"senior|sysadmin|devops|dba|qa|tester|help\s*desk|service\s*desk|n[123])\b")


def cargo_citado(trecho):
    """True se o trecho diz algum cargo ou nível (analista, técnico, desenvolvedor, júnior, N1...)."""
    return bool(_CARGO.search(remover_acentos(trecho).lower()))


_SE_APRESENTA = re.compile(r"\b(?:meu nome|me chamo|eu sou|sou)\b")


def se_apresenta(texto):
    """O texto começa dizendo quem fala (Meu nome é..., Me chamo..., Eu sou...)? Olha as 8 primeiras palavras."""
    return bool(_SE_APRESENTA.search(" ".join(remover_acentos(texto).lower().split()[:8])))


_MARCA_DO_RESULTADO = re.compile(r"um resultado de que me orgulho\s*:", re.I)
_MARCA_DA_BUSCA = re.compile(r"\bhoje busco\b", re.I)


def _trechos(texto):
    """(resultado, busca): os pedaços do texto que começam em “Um resultado de que me orgulho:” e em “Hoje busco”. None quando a frase não está
    no texto (quem mexe na caixa pode tê-la apagado): aí a conferência diz que não achou, em vez de olhar o texto todo e errar."""
    r, b = _MARCA_DO_RESULTADO.search(texto), _MARCA_DA_BUSCA.search(texto)
    fim = b.start() if b and r and b.start() > r.end() else len(texto)
    return (texto[r.end():fim] if r else None), (texto[b.end():] if b else None)


def _conf(chave, pontos, mensagem):
    titulo, maximo = _INFO[chave]
    return Conferencia(chave, titulo, "ok" if pontos == maximo else "erro" if pontos == 0 else "aviso", pontos, maximo, mensagem)


def _confere_tamanho(palavras, segundos):
    quanto = f"{_plural(palavras, 'palavra', 'palavras')}, uns {formatar_duracao(segundos)}"
    if palavras < AVISO_CURTO:
        return _conf("tamanho", 0, f"Curto demais: {quanto}. Acrescente o que você sabe fazer e o seu resultado: o ideal é de {IDEAL_MIN} a "
                                   f"{IDEAL_MAX} palavras (umas 30 em cada resposta, em frases curtas).")
    if palavras < IDEAL_MIN:
        return _conf("tamanho", 15, f"Um pouco curto: {quanto}. {_faltam(IDEAL_MIN - palavras, 'palavra', 'palavras').capitalize()} para chegar ao "
                                    f"ideal ({IDEAL_MIN} a {IDEAL_MAX}): conte mais um detalhe do que você fez.")
    if palavras <= IDEAL_MAX:
        return _conf("tamanho", 30, f"No tamanho certo: {quanto} (o ideal é de {IDEAL_MIN} a {IDEAL_MAX} palavras).")
    sobra = palavras - IDEAL_MAX
    if palavras <= AVISO_LONGO:
        return _conf("tamanho", 15, f"Um pouco longo: {quanto}. Corte {_plural(sobra, 'palavra', 'palavras')} para chegar a {IDEAL_MAX}.")
    return _conf("tamanho", 0, f"Longo demais: {quanto}. Passa de 1 minuto e quem ouve perde o fio. Corte {_plural(sobra, 'palavra', 'palavras')} e fique só com o essencial.")


def _confere_conquista(trecho):
    if trecho is None:
        return _conf("conquista", 0, "Não achei a frase “Um resultado de que me orgulho:” no texto, então não deu para ver se a conquista tem número. "
                                     "Aperte Montar de novo ou escreva essa frase.")
    if PREENCHA in trecho:
        return _conf("conquista", 0, "Falta escrever a conquista (resposta 3).")
    if tem_numero(trecho):
        return _conf("conquista", 20, "A conquista tem número: isso mostra o tamanho do resultado.")
    return _conf("conquista", 0, "A conquista está sem número. Diga quanto mudou: quantos chamados, quanto tempo, quantas pessoas (ex.: “de 2 horas para 40 minutos”). "
                                 "Use só números verdadeiros, mesmo que aproximados (“uns 20 chamados por dia”).")


def _confere_cargo(trecho):
    if trecho is None:
        return _conf("cargo", 0, "Não achei a frase “Hoje busco” no texto, então não deu para ver se ele diz o cargo. Aperte Montar de novo ou escreva essa frase.")
    if PREENCHA in trecho:
        return _conf("cargo", 0, "Falta escrever o que você busca (resposta 4).")
    if cargo_citado(trecho):
        return _conf("cargo", 15, "Diz o cargo que você busca: o recrutador entende na hora para qual vaga você serve.")
    return _conf("cargo", 0, "Não achei o cargo que você busca. Escreva o nome dele, como “analista de suporte” ou “desenvolvedor júnior”: "
                             "sem isso o recrutador não sabe para qual vaga você serve.")


def _confere_apresentacao(texto):
    if se_apresenta(texto):
        return _conf("apresentacao", 10, "Começa se apresentando: quem ouve já sabe com quem está falando.")
    return _conf("apresentacao", 0, "O texto não começa se apresentando. Abra com “Meu nome é ...” ou “Olá, eu sou ...”: é a primeira coisa que o recrutador espera ouvir.")


def _confere_muletas(texto):
    achadas = muletas(texto)
    total = sum(achadas.values())
    if not total:
        return _conf("muletas", 15, "Nenhuma muleta de fala (tipo, né, então, assim...): falando, o texto fica firme.")
    lista = ", ".join(f"“{nome}” ({n}x)" for nome, n in achadas.items())
    return _conf("muletas", max(0, 15 - 5 * total), f"Achei {_plural(total, 'muleta', 'muletas')} de fala: {lista}. Tire do texto: ditas em voz alta, "
                                                    "passam insegurança. No lugar, respire e faça uma pausa.")


def _confere_frases(texto):
    longas = [f for f in frases(texto) if contar_palavras(f) > MAX_PALAVRAS_DA_FRASE]
    if not longas:
        return _conf("frases", 10, f"Nenhuma frase com mais de {MAX_PALAVRAS_DA_FRASE} palavras: dá para falar sem perder o fôlego.")
    exemplos = "; ".join(f"“{' '.join(f.split()[:6])}…” ({contar_palavras(f)} palavras)" for f in longas[:3])
    mais = f" (e mais {len(longas) - 3})" if len(longas) > 3 else ""
    return _conf("frases", max(0, 10 - 5 * len(longas)), f"{_plural(len(longas), 'frase', 'frases')} com mais de {MAX_PALAVRAS_DA_FRASE} palavras: {exemplos}{mais}. "
                                                         "Divida cada uma em duas: ponha um ponto final no meio e recomece.")


def conferir(texto):
    """Confere o texto do pitch, sem IA: tamanho e tempo, conquista com número, cargo, se começa se apresentando, muletas e frases longas.
    A nota (soma dos pontos, 0 a 100) só vem com o texto completo: sem [preencha] e sem estar vazio."""
    texto = texto if isinstance(texto, str) else ""
    palavras = contar_palavras(texto)
    segundos = tempo_estimado(palavras)
    resultado, busca = _trechos(texto)
    lista = (_confere_tamanho(palavras, segundos), _confere_conquista(resultado), _confere_cargo(busca), _confere_apresentacao(texto),
             _confere_muletas(texto), _confere_frases(texto))
    faltam = pendencias(texto)
    nota = sum(c.pontos for c in lista) if palavras and not faltam else None
    cabe = "Sim." if segundos <= 60 else f"{'Quase' if segundos <= 70 else 'Não'}: passa uns {segundos - 60} s."
    tempo = f"Tempo estimado: {formatar_duracao(segundos)} (a {PALAVRAS_POR_MINUTO} palavras por minuto). Cabe em 1 minuto? {cabe}"
    if nota is not None:
        conta = "Conta da nota: " + " + ".join(f"{c.titulo} {c.pontos}/{c.maximo}" for c in lista) + f" = {nota} de 100."
    else:
        motivo = _faltam(faltam, "trecho", "trechos") + f" com {PREENCHA}" if faltam else "o texto está vazio"
        conta = (f"Sem nota ainda: {motivo}. A nota soma os pontos de cada conferência: "
                 + ", ".join(f"{titulo} (até {maximo})" for _, titulo, maximo in CONFERENCIAS) + ".")
    return Conferido(palavras, segundos, f"{_plural(palavras, 'palavra', 'palavras')} · {tempo}", tempo, lista, nota, faltam, conta)


# --- O ensaio com o relógio ---
def mmss(segundos):
    """Como o relógio mostra: 65 -> '1:05'."""
    return f"{max(0, int(segundos)) // 60}:{max(0, int(segundos)) % 60:02d}"


def painel_do_ensaio(decorrido, limite=LIMITE_ENSAIO):
    """O que a contagem regressiva mostra depois de `decorrido` segundos: (relógio, estado, acabou). Função pura: quem chama traz o tempo (do
    relógio do sistema, nos testes um número qualquer). Estado ok até faltarem AVISO_FINAL segundos, aviso nos últimos, erro depois do limite
    (o relógio mostra quanto passou, com um menos). acabou vale a partir de TETO_ENSAIO: ninguém apertou Parar."""
    decorrido = max(0, decorrido)
    faltam = limite - decorrido
    if faltam > 0:
        return mmss(math.ceil(faltam)), "aviso" if faltam <= AVISO_FINAL else "ok", False
    passou = int(-faltam)
    return ("-" if passou else "") + mmss(passou), "erro", decorrido >= TETO_ENSAIO


def avaliar_ensaio(segundos):
    """(estado, mensagem) para o tempo que o ensaio levou. Função pura."""
    quanto = mmss(segundos)
    if segundos >= TETO_ENSAIO:
        return "erro", f"O ensaio passou de {formatar_duracao(TETO_ENSAIO)} e parou sozinho (esqueceu de apertar Parar?). Este tempo não foi guardado."
    if segundos < MINIMO_ENSAIO:
        return "aviso", f"Você parou em {quanto}: foi rápido demais para valer como ensaio. Leia o texto inteiro, em voz alta, no ritmo da entrevista."
    if segundos < 50:
        return "aviso", f"Você levou {quanto}: ficou curto, sobraram {LIMITE_ENSAIO - segundos} s. Fale com calma ou acrescente um detalhe do que você fez."
    if segundos <= LIMITE_ENSAIO:
        return "ok", f"Você levou {quanto}: coube em 1 minuto."
    if segundos <= 70:
        return "aviso", f"Você levou {quanto}: passou {segundos - LIMITE_ENSAIO} s de 1 minuto. Ainda serve, mas corte uma frase para ficar com folga."
    return "erro", f"Você levou {quanto}: passou {segundos - LIMITE_ENSAIO} s de 1 minuto. Corte uma ou duas frases (os detalhes menos importantes) e ensaie de novo."


def _tempo_valido(valor):
    return isinstance(valor, int) and not isinstance(valor, bool) and MINIMO_ENSAIO <= valor < TETO_ENSAIO


def _distancia(segundos):
    """Quão longe de 1 minuto: o melhor ensaio é o mais perto (nem curto demais, nem passando); no empate, o que não passa."""
    return abs(segundos - LIMITE_ENSAIO), segundos


def ensaios():
    """(últimos tempos em segundos, do mais antigo ao mais recente, e o melhor ou None). Valor estranho no banco é ignorado."""
    try:
        dados = json.loads(cand_db.meta_obter(CHAVE_ENSAIOS) or "")
    except ValueError:
        dados = None
    dados = dados if isinstance(dados, dict) else {}
    guardados = dados.get("ultimos") if isinstance(dados.get("ultimos"), list) else []
    ultimos = [s for s in guardados if _tempo_valido(s)][-GUARDADOS:]
    melhor = dados.get("melhor") if _tempo_valido(dados.get("melhor")) else (min(ultimos, key=_distancia) if ultimos else None)
    return ultimos, melhor


def registrar_ensaio(segundos):
    """Guarda o tempo (só os últimos GUARDADOS) e o melhor. Devolve (últimos, melhor, é o novo melhor). Tempo fora de 10 s a 3 min: ValueError."""
    if not _tempo_valido(segundos):
        raise ValueError("tempo de ensaio inválido")
    ultimos, melhor = ensaios()
    novo_melhor = melhor is None or _distancia(segundos) < _distancia(melhor)
    ultimos = (ultimos + [segundos])[-GUARDADOS:]
    melhor = segundos if novo_melhor else melhor
    cand_db.meta_salvar(CHAVE_ENSAIOS, json.dumps({"ultimos": ultimos, "melhor": melhor}))
    return ultimos, melhor, novo_melhor


Ensaio = namedtuple("Ensaio", "segundos estado mensagem guardado")


def encerrar_ensaio(decorrido, guardar=True):
    """Fecha o ensaio que durou `decorrido` segundos: diz como foi e guarda o tempo (menos o que foi rápido demais ou parou sozinho, ou com
    guardar=False). Os segundos são os do relógio que o usuário viu: 52,7 vira 52."""
    segundos = int(decorrido)
    estado, mensagem = avaliar_ensaio(segundos)
    guardado = guardar and _tempo_valido(segundos)
    if guardado:
        _, melhor, novo = registrar_ensaio(segundos)
        mensagem += " É o seu melhor ensaio até agora!" if novo else f" O seu melhor continua sendo {mmss(melhor)}."
    return Ensaio(segundos, estado, mensagem, guardado)


def texto_dos_ensaios():
    """A linha que mostra os últimos tempos (o mais recente primeiro) e o melhor."""
    ultimos, melhor = ensaios()
    if not ultimos:
        return "Ainda sem ensaios: aperte Ensaiar para cronometrar o seu pitch."
    return f"Últimos ensaios (o mais recente primeiro): {' · '.join(mmss(s) for s in reversed(ultimos))}. Melhor: {mmss(melhor)} (o mais perto de 1 minuto)."
