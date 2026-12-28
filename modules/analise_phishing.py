"""Analisador de e-mail suspeito: você cola o e-mail inteiro (cabeçalho e corpo) e o app lê, sem rede e sem IA, o remetente, a autenticação (SPF, DKIM e DMARC),
o caminho (Received), os links, os anexos e o texto. Cada sinal vem com a gravidade (forte, média ou fraca), o motivo em português simples e a linha do e-mail que o
causou; no fim há um parecer cauteloso, o que fazer agora, um relatório para o time de segurança e uma resposta de entrevista. Tudo local: nada de DNS, whois nem
consulta de IP, e nenhum link é aberto, baixado ou seguido (eles aparecem desarmados, como hxxps://exemplo[.]com). O texto colado só existe na memória durante a
conta: nunca vai para o banco, nem para arquivo, nem para o log. Sinal é pista, não prova: o parecer nunca diz que um e-mail é seguro."""
import email
import ipaddress
import re
from collections import namedtuple
from datetime import timedelta, timezone
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit

import modules.filtro_golpe as filtro_golpe
from .utils import remover_acentos

MAX_TEXTO = 200_000  # Letras do e-mail que o app lê; o que passar disso fica de fora (com aviso)
MINIMO_TEXTO = 20
MAX_LINHA = 200  # Letras da linha do e-mail mostradas junto de cada sinal
MAX_LINKS = 50  # shortcut: só os 50 primeiros links são analisados (e-mail de golpe raramente tem mais); subir se alguém pedir
MAX_SALTOS = 40  # shortcut: só os 40 saltos mais antigos do caminho (um e-mail normal tem de 3 a 10)
MAX_ANEXOS = 20
MAX_URL = 2000  # Letras de cada link: o que passar disso é cortado (o app só mostra o endereço, nunca o segue)
MAX_CAMPO = 2000  # Letras lidas de cada linha do cabeçalho (os resultados e os IPs vêm no começo dela)
MAX_ACHADOS = 60  # Passando disso só os mais graves aparecem, com uma nota: a essa altura o parecer já é de cuidado máximo
MAX_FRASE = 1500  # Frase maior que isso é fatiada antes de ir para o filtro de golpe de vaga (ele tem trechos de busca longos)
TOLERANCIA_DO_RELOGIO = timedelta(minutes=10)  # Relógios de servidores diferem um pouco: só é "fora de ordem" passando disso
DIFERENCA_DA_DATA = timedelta(days=1)

FORTE, MEDIA, FRACA, NOTA = "forte", "média", "fraca", "nota"  # NOTA não entra na conta: é só um aviso
ORDEM = {FORTE: 0, MEDIA: 1, FRACA: 2, NOTA: 3}
ICONES = {FORTE: "🔴", MEDIA: "🟠", FRACA: "🟡", NOTA: "⚪"}
ROTULOS = {FORTE: "FORTE", MEDIA: "MÉDIA", FRACA: "FRACA", NOTA: "NOTA"}  # O texto também diz a gravidade, não só a cor
GRUPOS = {"remetente": "Remetente", "autenticacao": "Autenticação", "caminho": "Caminho", "links": "Links", "anexos": "Anexos", "texto": "Texto", "geral": "Geral"}

GOLPE, DESCONFIE, POUCOS = "golpe", "desconfie", "poucos"
PARECERES = {GOLPE: "Vários sinais fortes: trate como golpe",
             DESCONFIE: "Há sinais: desconfie e confirme por outro canal (o site ou telefone oficial, digitado à mão)",
             POUCOS: "Poucos sinais: nada forte aqui, mas isso não prova que o e-mail é seguro"}
AVISO_PISTA = "Sinal é pista, não prova: o app lê só o texto colado, não consulta nada na internet e pode errar para os dois lados."
AVISO_SEM_REDE = "O app não abre, não testa e não segue nenhum link, e não consulta nenhum IP: tudo é lido do texto que você colou."
INSTRUCOES_DO_ORIGINAL = ("Para pegar o e-mail original: no Gmail, clique nos três pontinhos do e-mail e em “Mostrar original”; no Outlook, vá em Arquivo > "
                          "Propriedades e copie os “Cabeçalhos de Internet”. Cole tudo aqui, de cima até o fim.")

Achado = namedtuple("Achado", "id grupo gravidade titulo motivo linha")
Remetente = namedtuple("Remetente", "nome endereco dominio reply_to return_path sender")
Autenticacao = namedtuple("Autenticacao", "protocolo resultado dominio linha")
Salto = namedtuple("Salto", "numero de por ip data quando")
Link = namedtuple("Link", "url desarmado host mostrado")
Resultado = namedtuple("Resultado", "total lidas tem_cabecalho remetente assunto data achados autenticacao saltos ip_origem links anexos fortes medias fracas veredito parecer")
Exemplo = namedtuple("Exemplo", "id titulo gabarito por_que texto")

# --- Listas fixas (conferir de vez em quando: marcas e sites mudam) ---
# shortcut: poucas marcas, sem a lista pública de sufixos; o app só compara o que está aqui. As duas últimas de cada lista são inventadas, para os exemplos.
MARCAS = {  # nome de exibição (sem acento, em minúsculas) -> sites oficiais
    "paypal": ("paypal.com", "paypal.com.br"), "microsoft": ("microsoft.com", "microsoftonline.com", "outlook.com", "office.com", "office365.com", "azure.com", "live.com"),
    "google": ("google.com", "google.com.br", "googlemail.com", "gmail.com", "youtube.com"), "apple": ("apple.com", "icloud.com"),
    "amazon": ("amazon.com", "amazon.com.br", "amazonaws.com"),
    "netflix": ("netflix.com",), "facebook": ("facebook.com", "facebookmail.com", "meta.com"), "instagram": ("instagram.com",), "whatsapp": ("whatsapp.com",),
    "linkedin": ("linkedin.com",), "spotify": ("spotify.com",), "mercado livre": ("mercadolivre.com.br", "mercadolivre.com", "mercadolibre.com"),
    "mercado pago": ("mercadopago.com.br", "mercadopago.com"), "nubank": ("nubank.com.br",), "itau": ("itau.com.br", "itau.com"),
    "bradesco": ("bradesco.com.br", "bradesco.com"), "santander": ("santander.com.br", "santander.com"), "banco do brasil": ("bb.com.br", "bancodobrasil.com.br"),
    "caixa economica": ("caixa.gov.br",), "banco inter": ("bancointer.com.br", "inter.co"), "picpay": ("picpay.com",), "sicredi": ("sicredi.com.br",),
    "sicoob": ("sicoob.com.br",), "correios": ("correios.com.br",), "receita federal": ("gov.br",), "gov br": ("gov.br",),
    "serasa": ("serasa.com.br", "serasaexperian.com.br"), "shopee": ("shopee.com.br", "shopee.com"), "magazine luiza": ("magazineluiza.com.br", "magalu.com"),
    "americanas": ("americanas.com.br", "americanas.com"), "ifood": ("ifood.com.br",), "dhl": ("dhl.com", "dhl.com.br"),
    "banco exemplo": ("bancoexemplo.example",)}
EMAIL_GRATIS = ("gmail.com", "googlemail.com", "outlook.com", "outlook.com.br", "hotmail.com", "hotmail.com.br", "live.com", "msn.com", "yahoo.com", "yahoo.com.br",
                "icloud.com", "me.com", "bol.com.br", "uol.com.br", "terra.com.br", "ig.com.br", "protonmail.com", "proton.me", "aol.com", "gmx.com", "zoho.com",
                "webmail-gratis.example")
ENCURTADORES = ("bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "cutt.ly", "rb.gy", "shorturl.at", "encurta.example")
PALAVRAS_DE_EMPRESA = frozenset("banco suporte atendimento seguranca central financeiro cobranca pagamento pagamentos rh recrutamento selecao departamento setor equipe "
                                "empresa ltda oficial sac diretoria contabilidade fiscal fatura faturamento".split())
_SUFIXOS_DE_DOIS = frozenset("com.br net.br org.br gov.br edu.br mil.br com.ar com.mx com.pt co.uk org.uk com.au co.jp co.za com.co com.pe com.uy com.cl".split())
_PARTES_DE_ENDERECO = frozenset("com net org gov edu co br".split())  # Pedaços que só fazem sentido no fim de um endereço: antes dele, enganam
_TLDS_COMUNS = frozenset("com net org br gov edu io co info biz xyz top online site app dev me test example invalid".split())
EXT_PERIGOSAS = frozenset("exe scr js vbs bat cmd lnk iso img jar msi ps1 hta".split())  # Programas e scripts: forte
EXT_COM_MACRO_OU_PAGINA = frozenset("docm xlsm pptm html htm".split())  # Macro ou página que pede senha: média
EXT_COMPACTADAS = frozenset("zip rar 7z".split())
_EXT_COMUNS = frozenset("pdf doc docx xls xlsx ppt pptx txt jpg jpeg png gif rtf csv mp3 mp4".split())
_DOCUMENTACAO = tuple(ipaddress.ip_network(r) for r in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32"))  # Contam como públicos: os exemplos usam só estes

_RESULTADOS = frozenset("pass fail softfail neutral none temperror permerror".split())
_SINONIMOS = {"hardfail": "fail", "bestguesspass": "pass", "policy": "neutral"}
_ANGULO = re.compile(r"^(.*?)<([^<>]*)>")
_ENDERECO = re.compile(r"(?<![\w.%+'-])[\w.%+'-]+@[\w-]+(?:\.[\w-]+)+")  # O "não precedido por" evita reler a mesma sequência de cada letra (lento em linha enorme)
_PRIMEIRA_E_CABECALHO = re.compile(r"[!-9;-~]+:")
_INICIO_BRUTO = re.compile(r"(?im)^(?:delivered-to|received|return-path|authentication-results|received-spf|arc-seal|dkim-signature|x-received|mime-version|message-id)[ \t]*:")
_URL = re.compile(r"(?i)(?<![@\w.-])(?:https?://|www\.)[^\s<>\"'`]+")
_ESQUEMA = re.compile(r"(?i)\b(https?)://")
_SITE_DESARMADO = re.compile(r"(?i)\b(hxxps?://)([^/?#\s\x00-\x1f]*)")
_LINHA_DE = re.compile(r"(?im)^(?:from|de)[ \t]*:")
_PARECE_HTML = re.compile(r"(?i)<(?:a\s[^>]{0,300}href|html|body|table|div|p|br)\b")
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_IPV6 = re.compile(r"\[(?:IPv6:)?([0-9A-Fa-f:.]{3,45})\]")
_PONTUACAO_FINAL = ".,;:!?)]}>'\""
_NEGACAO = re.compile(r"\b(?:nunca|jamais|evite|nao)\s+(?:\w+\s+){0,2}(?:envie|enviar|informe|informar|mande|mandar|passe|passar|compartilh\w+|forneca|fornecer|digite|digitar"
                      r"|pedimos|pedir|solicitamos|solicitar|cobramos|cobra|cobrar|pague|pagar)\b|\bsem (?:nenhuma? )?(?:taxa|custo|cobranca|pagamento)s?\b"
                      r"|\bnenhuma? (?:taxa|custo|cobranca|pagamento)\b|\bgratuit\w+|\bisent\w+")
_CONTEXTO_DE_VAGA = re.compile(r"\b(?:vagas?|emprego|contratacao|selecao|processo seletivo|recrutamento|candidat\w+|curriculo|oportunidade de trabalho|home office)\b")

# (id, gravidade, título, padrão sobre o texto SEM acento e em minúsculas, motivo). Os que dizem "e algumas em inglês" vêm no mesmo padrão.
_REGRAS_DE_TEXTO = tuple((i, g, t, re.compile(p), m) for i, g, t, p, m in (
    ("txt_ameaca", MEDIA, "Ameaça de bloqueio ou de punição",
     r"\b(?:sua|a)\s+conta\s+(?:sera|vai ser|foi|esta|ficara)\s+(?:bloquead|suspens|encerrad|cancelad|desativad)\w*|\bconta\s+(?:bloquead|suspens|encerrad)\w*"
     r"|\bultim[ao]\s+(?:chance|aviso|notificacao)\b|\bintimacao\b|\byour account (?:has been|will be|is) (?:suspended|locked|closed|disabled|limited)\b|\b(?:final|last) (?:notice|warning)\b",
     "Dizer que a conta será bloqueada, que é a última chance ou que há uma intimação faz você agir com medo, sem conferir. Empresa de verdade avisa com calma."),
    ("txt_pressa", FRACA, "Pressa",
     r"\burgente\b|\bimediatamente\b|\burgent\b|\bimmediately\b|\bem ate \d{1,2} ?(?:h|horas)\b",
     "Golpe pede pressa para você não conferir. Mas e-mail de verdade também diz “urgente”, por isso é um sinal fraco."),
    ("txt_acao", FRACA, "Manda você clicar ou confirmar dados",
     r"\bconfirme (?:os |seus )?dados\b|\batualize (?:o |seu )?cadastro\b|\bclique (?:aqui|no link|abaixo)\b|\bverifique sua identidade\b|\bclick here\b"
     r"|\bverify your (?:identity|account)\b|\bconfirm your (?:identity|details|account)\b",
     "Golpe quer que você clique ou “confirme” algo. Em vez de clicar, entre no site oficial digitando o endereço à mão."),
    ("txt_dinheiro", FRACA, "Fala de pagamento, boleto, Pix ou prêmio",
     r"\bpagamento (?:esta |ainda )?(?:pendente|em atraso|atrasado)\b|\bboletos?\b|\bpix\b|\bpremio\b|\bvoce ganhou\b|\bcobranca\b|\bpayment (?:pending|overdue)\b|\byou(?:'ve| have) won\b",
     "Dinheiro é a isca mais comum. Também aparece em e-mail de verdade (conta, loja), por isso é um sinal fraco: confira pelo site ou app oficial."),
    ("txt_sensivel", FRACA, "Cita senha, cartão, CPF ou código",
     r"\bsenhas?\b|\bcartao\b|\bcpf\b|\bcodigo\b|\bpassword\b|\bcard number\b",
     "Golpe quer dados que dão acesso a você. A palavra sozinha não prova nada (muito aviso de segurança fala de senha), mas atenção ao que o e-mail pede."),
    ("txt_saudacao", FRACA, "Saudação genérica",
     r"\b(?:prezad[oa]|caro|cara|ola)s?\s+(?:cliente|usuario|correntista|titular|associado|contribuinte)\b|\bdear\s+(?:valued\s+)?(?:customer|user|client|member|account holder)\b",
     "Quem tem o seu cadastro costuma chamar você pelo nome. “Prezado cliente” serve para mandar a mesma mensagem a milhares de pessoas.")))

_GOLPES_DE_VAGA = (  # Texto do sinal do filtro de golpe de vaga -> (id, gravidade, título, motivo)
    ("pagamento", "txt_taxa_vaga", FORTE, "Pede pagamento para uma vaga de emprego",
     "Vaga séria não cobra para contratar: nada de taxa, kit, curso ou “investimento” antes de começar. É o sinal mais forte de falsa vaga. Não pague e não passe dados do cartão."),
    ("senha", "txt_pede_segredo", FORTE, "Pede senha, código ou dados do cartão",
     "Empresa de verdade não pede a sua senha, um código de verificação (como o do SMS) nem os dados do cartão por e-mail."),
    ("ganho", "txt_ganho_facil", MEDIA, "Promete ganho fácil",
     "Ganho alto por tarefa simples ou “renda extra garantida” é um padrão conhecido de golpe."),
    ("telegram", "txt_telegram", MEDIA, "Leva a seleção para o Telegram",
     "Empresa séria faz a seleção por e-mail, telefone ou site oficial de vagas. Levar a conversa para o Telegram, com “código” ou “recrutador”, é o roteiro de falsa vaga."))

O_QUE_FAZER = (
    "Não clicar em nenhum link, não abrir nenhum anexo e não responder o e-mail.",
    "Confirmar pelo canal oficial: o site ou o telefone da empresa, digitados à mão (não use os do e-mail).",
    "Avisar o time de TI e usar o botão “Denunciar phishing” do Gmail ou do Outlook.",
    "Se já clicou: trocar a senha direto no site oficial, ligar a verificação em duas etapas e avisar o time de TI.",
    "Se digitou dados de cartão: ligar para o banco, pelo número que está no cartão, e bloquear.")
RESPOSTA_DE_ENTREVISTA = (
    "Primeiro eu não clico, não abro anexo e não respondo: trato o e-mail como suspeito até confirmar. "
    "Depois olho as pistas sem abrir nada (o endereço real do remetente, o cabeçalho com SPF, DKIM e DMARC e para onde os links apontam) e confirmo com a pessoa ou com a "
    "empresa por outro canal, pelo site ou telefone oficial digitado à mão. "
    "Por fim aviso o time de segurança e uso o botão Denunciar phishing; se alguém já clicou, troco a senha direto no site oficial, ligo a verificação em duas etapas e "
    "registro tudo num chamado, com o relatório do e-mail.")
CABECALHO_DO_CAMINHO = ("#", "De", "Por", "IP", "Data")


class ErroPhishing(ValueError):
    """Texto que não dá para analisar (vazio ou curto demais); a mensagem já vem em português simples."""


# --- Peças pequenas ---
def _cortar(texto, limite=MAX_LINHA):
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= limite else texto[:limite - 1] + "…"


def _desdobrar(valor):
    return " ".join(str(valor).split())[:MAX_CAMPO]


def _decodificar(valor):
    """O texto de um campo sem as palavras codificadas (=?UTF-8?B?...?=); campo quebrado fica como veio."""
    try:
        return str(make_header(decode_header(valor)))
    except Exception:
        return valor


def _normal(texto):
    return remover_acentos(texto).lower()


def _registravel(host):
    """O nome do site de verdade: os dois últimos pedaços do endereço (três em .com.br, .gov.br e parecidos)."""
    partes = host.lower().strip(".").split(".")
    return ".".join(partes[-3:] if len(partes) >= 3 and ".".join(partes[-2:]) in _SUFIXOS_DE_DOIS else partes[-2:])


def _rotulo(dominio):
    return _registravel(dominio).split(".")[0]


def _dominio_de(endereco):
    return endereco.rpartition("@")[2].strip("[]<> .").lower()


def _eh_ip(host):
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return bool(re.fullmatch(r"0x[0-9a-f]+|\d{5,}", host))  # IP escrito em decimal ou em hexadecimal, como alguns golpes fazem


def _publico(ip):
    return ip.is_global or any(ip in rede for rede in _DOCUMENTACAO)


def _oficial(host, dominios):
    return any(host == d or host.endswith("." + d) for d in dominios)


def desarmar(url):
    """O endereço sem perigo para colar numa mensagem: hxxps://exemplo[.]com/caminho (o esquema vira hxxp e os pontos do site viram [.]).
    Endereço escondido dentro do caminho (links de rastreio levam o destino na ponta) também é desarmado."""
    if not _ESQUEMA.match(url):  # Sem esquema (www.exemplo.com/...): o começo até a primeira barra é o site
        inicio, resto = re.match(r"(?s)([^/?#]*)(.*)", url).groups()
        url = inicio.replace(".", "[.]") + resto
    url = _ESQUEMA.sub(lambda m: f"hxxp{m.group(1)[4:].lower()}://", url)  # Primeiro todos os esquemas: um endereço colado no outro não escapa
    url = _SITE_DESARMADO.sub(lambda m: m.group(1) + m.group(2).replace(".", "[.]"), url)
    return re.sub(r"(?i)\bwww\.", "www[.]", url)


def _desarmar_no_texto(texto):
    """O texto com todo endereço que ele tiver desarmado (a pontuação colada no fim do endereço fica de fora)."""
    def troca(m):
        url = m.group().rstrip(_PONTUACAO_FINAL)
        return desarmar(url) + m.group()[len(url):]
    return _URL.sub(troca, texto)


def _contexto(fontes, trecho):
    """O pedaço do e-mail em volta de `trecho` (sempre com os links desarmados), para mostrar de onde veio o sinal."""
    for fonte in fontes:
        i = fonte.find(trecho)
        if i >= 0:
            return _cortar(_desarmar_no_texto(fonte[max(0, i - 60): i + len(trecho) + 80]))
    return _cortar(_desarmar_no_texto(trecho))


def _a_uma_letra(a, b):
    """True se a e b diferem por exatamente uma letra (a mais, a menos ou trocada)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    a, b = sorted((a, b), key=len)
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:]


def _confuso(rotulo):
    """O nome com os truques tirados: número no lugar de letra (0 por o, 1 por l...), rn por m, vv por w e hífens."""
    return rotulo.replace("-", "").replace("rn", "m").replace("vv", "w").translate(str.maketrans("01i345", "olleas"))


def _com_palavras_a_mais(rotulo, marca):
    """bancoexemplo-seguro ou banco-exemplo-seguro para a marca 'bancoexemplo': o nome da marca com outras palavras coladas por hífen."""
    pedacos, marca = rotulo.split("-")[:10], marca.replace("-", "")
    return any("".join(pedacos[i:j]) == marca and (j - i) < len(pedacos) for i in range(len(pedacos)) for j in range(i + 1, len(pedacos) + 1))


def _semelhantes(rotulo, marca):
    return (rotulo != marca and len(marca) >= 4 and (_confuso(rotulo) == _confuso(marca) or (len(marca) >= 6 and _a_uma_letra(rotulo, marca))
                                                       or (len(marca) >= 5 and _com_palavras_a_mais(rotulo, marca))))


REFERENCIAS_DE_MARCAS = tuple(sorted({(_rotulo(d), d) for dominios in MARCAS.values() for d in dominios}))


def _parecido_com(host, referencias):
    """O site de `referencias` ((rótulo, domínio)) com que `host` se parece sem ser ele; None se não parece com nenhum."""
    registravel = _registravel(host)
    if any(_registravel(dominio) == registravel for _, dominio in referencias):
        return None  # É o próprio
    return next((dominio for rotulo, dominio in referencias if _semelhantes(registravel.split(".")[0], rotulo)), None)


def _sinais_do_dominio(host, referencias, desarmado=False):
    """Sinais do nome de um site: [(chave, gravidade, título, motivo)]. `referencias` são os sites com que ele pode se parecer; com `desarmado`, os nomes saem como exemplo[.]com."""
    if not host or _eh_ip(host):
        return []
    nome = desarmar if desarmado else str
    registravel = _registravel(host)
    rotulo, sinais = registravel.split(".")[0], []
    sub = host[:len(host) - len(registravel)].strip(".")
    if "xn--" in host or not host.isascii():
        sinais.append(("idn", MEDIA, "Endereço com letras fora do comum",
                       f"O endereço {nome(host)} usa letras acentuadas ou especiais (ou o código xn--), que podem imitar letras comuns de outro site. Confira letra por letra."))
    if rotulo.count("-") >= 3:
        sinais.append(("hifens", MEDIA, "Endereço cheio de hífens", f"O nome {nome(registravel)} tem hífens demais. Golpes juntam palavras com hífen para parecer um endereço oficial."))
    if any(parte in _PARTES_DE_ENDERECO for parte in sub.split(".")):
        sinais.append(("subdominio", FORTE, "Subdomínio enganoso",
                       f"No endereço {nome(host)}, o nome do site de verdade é {nome(registravel)}; o que vem antes é enfeite para parecer outro site (como banco.com antes do nome verdadeiro)."))
    parecido = _parecido_com(host, referencias)
    if parecido:
        sinais.append(("parecido", FORTE, "Endereço parecido com o de outro site",
                       f"O endereço {nome(registravel)} parece o de {nome(parecido)}, mas é outro: troca letras por números, junta palavras com hífen ou muda uma letra."))
    return sinais


class _Achados:
    """Junta os sinais sem repetir (mesmo sinal e mesma chave). Todo texto guardado já sai com os endereços desarmados."""

    def __init__(self):
        self.lista, self._vistos = [], set()

    def add(self, id_, grupo, gravidade, titulo, motivo, linha="", chave=None):
        if (id_, chave) not in self._vistos:
            self._vistos.add((id_, chave))
            self.lista.append(Achado(id_, grupo, gravidade, titulo, _desarmar_no_texto(motivo), _cortar(_desarmar_no_texto(linha))))


def _primeiro(cab, *nomes):
    nomes = {n.lower() for n in nomes}
    return next(((n, v) for n, v in cab if n.lower() in nomes), None)


def _linha(item):
    return f"{item[0]}: {item[1]}" if item else ""


def _nome_e_endereco(valor):
    """(nome que aparece, endereço verdadeiro) de um campo como o From. O endereço verdadeiro é o que está entre < >; sem eles, o primeiro endereço do campo."""
    m = _ANGULO.match(valor)
    if m:
        nome, endereco = m.group(1), m.group(2)
    else:
        achado = _ENDERECO.search(valor)
        endereco = achado.group() if achado else ""
        nome = valor[:achado.start()] + valor[achado.end():] if achado else valor
    return _decodificar(nome.strip().strip('",').strip()).strip().strip("()").strip(), endereco.strip().lower()


def _enderecos(valor):
    dentro = [e.strip().lower() for e in re.findall(r"<([^<>]*)>", valor) if "@" in e]
    return dentro or [e.lower() for e in _ENDERECO.findall(valor)]


# --- 1) Remetente ---
def _remetente(cab, achados):
    de = _primeiro(cab, "From", "De")
    nome, endereco = _nome_e_endereco(de[1]) if de else ("", "")
    dominio = _dominio_de(endereco)
    linha = _linha(de)
    if de and not dominio:
        achados.add("rem_ilegivel", "remetente", NOTA, "Não consegui ler o endereço do remetente", "O campo From está sem um endereço que eu reconheça. Confira no e-mail original.", linha)
    campos = {}
    for campo, id_, gravidade, titulo, motivo in (
            ("Reply-To", "rem_reply_to", MEDIA, "“Responder para” de outro domínio",
             "Se você responder, a resposta vai para {outro}, que não é o domínio de quem aparece como remetente ({dominio}). Golpe usa isso para receber a sua resposta; "
             "alguns serviços de verdade também, por isso é um sinal médio."),
            ("Return-Path", "rem_return_path", FRACA, "Endereço de devolução de outro domínio",
             "O endereço técnico de devolução ({outro}) é de outro domínio que o remetente ({dominio}). Serviços de envio em massa fazem isso normalmente: só pesa se a "
             "autenticação também falhar."),
            ("Sender", "rem_sender", FRACA, "Campo Sender de outro domínio",
             "O campo Sender (quem enviou de fato, {outro}) é de outro domínio que o remetente ({dominio}). Listas de e-mail e assistentes fazem isso de forma legítima.")):
        item = _primeiro(cab, campo)
        enderecos = _enderecos(item[1]) if item else []
        campos[campo] = enderecos[0] if enderecos else ""
        outros = [d for d in map(_dominio_de, enderecos) if d and dominio and _registravel(d) != _registravel(dominio)]
        if outros:
            achados.add(id_, "remetente", gravidade, titulo, motivo.format(outro=outros[0], dominio=dominio), _linha(item))
    if dominio:
        for outro in _ENDERECO.findall(nome):
            if _registravel(_dominio_de(outro)) != _registravel(dominio):
                achados.add("rem_nome_outro_email", "remetente", FORTE, "O nome mostra um e-mail, mas o endereço é outro",
                            f"O nome que aparece como remetente é (ou tem) o endereço {outro.lower()}, mas o e-mail vem de {dominio}. Truque comum: quem só olha o nome é enganado.", linha)
        palavras = " ".join(re.findall(r"[a-z0-9]+", _normal(nome)))
        marcas = [m for m in MARCAS if f" {m} " in f" {palavras} "]
        falsas = [m for m in marcas if not _oficial(dominio, MARCAS[m])]
        gratis = _registravel(dominio) in EMAIL_GRATIS
        if gratis and (falsas or PALAVRAS_DE_EMPRESA & set(palavras.split())):
            achados.add("rem_webmail", "remetente", FORTE if falsas else MEDIA, "Nome de empresa em e-mail grátis",
                        f"O nome parece de uma empresa ou setor, mas o endereço é de um serviço gratuito ({_registravel(dominio)}). Empresa de verdade escreve do próprio domínio.", linha)
        elif falsas:
            achados.add("rem_nome_marca", "remetente", MEDIA, "O nome cita uma marca, mas o endereço não é dela",
                        f"O nome cita “{falsas[0]}”, mas o e-mail vem de {dominio}, que não está entre os sites oficiais que o app conhece. Confira no site oficial.", linha)
        for chave, gravidade, titulo, motivo in _sinais_do_dominio(dominio, REFERENCIAS_DE_MARCAS):
            achados.add("rem_dom_" + chave, "remetente", gravidade, titulo, motivo, linha)
    assunto = _primeiro(cab, "Subject", "Assunto")
    data = _primeiro(cab, "Date", "Data", "Enviado")
    return (Remetente(_desarmar_no_texto(nome), endereco, dominio, campos["Reply-To"], campos["Return-Path"], campos["Sender"]),
            _desarmar_no_texto(_decodificar(assunto[1])) if assunto else "", _cortar(data[1], 80) if data else "")


# --- 2) Autenticação ---
def _resultado(palavra):
    palavra = _SINONIMOS.get(palavra.lower(), palavra.lower())
    return palavra if palavra in _RESULTADOS else ""


def _ler_autenticacao(cab):
    """SPF, DKIM e DMARC lidos de Authentication-Results; o que faltar vem de Received-SPF e depois de ARC-Authentication-Results.
    Se o mesmo cabeçalho aparece mais de uma vez, vale o de cima (o do último servidor); os de baixo são de servidores mais antigos."""
    fontes = {"authentication-results": [], "received-spf": [], "arc-authentication-results": []}
    donos = {}  # (cabeçalho, protocolo) -> posição do cabeçalho que ficou com ele

    def guardar(posicao, nome, autenticacao):
        if donos.setdefault((nome.lower(), autenticacao.protocolo), posicao) == posicao:
            fontes[nome.lower()].append(autenticacao)
    for posicao, (nome, valor) in enumerate(cab):
        if nome.lower() not in fontes:
            continue
        linha = _cortar(f"{nome}: {valor}")
        if nome.lower() == "received-spf":
            m, de = re.match(r"\s*([A-Za-z]+)", valor), re.search(r"(?i)envelope-from=\"?<?([^\s;>\"]+)", valor)
            if m and _resultado(m.group(1)):
                guardar(posicao, nome, Autenticacao("spf", _resultado(m.group(1)), _dominio_de(de.group(1)) if de else "", linha))
            continue
        for trecho in valor.split(";"):
            m = re.match(r"\s*(spf|dkim|dmarc)\s*=\s*([A-Za-z]+)", trecho, re.I)
            if not m or not _resultado(m.group(2)):
                continue
            protocolo = m.group(1).lower()
            achado = re.search({"dkim": r"(?i)header\.d=([^\s;]+)|header\.i=@?([^\s;]+)", "spf": r"(?i)smtp\.mailfrom=([^\s;]+)|smtp\.helo=([^\s;]+)",
                                "dmarc": r"(?i)header\.from=([^\s;]+)"}[protocolo], trecho)
            dominio = _dominio_de(next((g for g in achado.groups() if g), "")) if achado else ""
            guardar(posicao, nome, Autenticacao(protocolo, _resultado(m.group(2)), dominio, linha))
    usadas, reclamados = [], set()
    for itens in fontes.values():
        novos = [a for a in itens if a.protocolo not in reclamados]
        usadas += novos
        reclamados |= {a.protocolo for a in novos}
    return sorted(usadas, key=lambda a: ("spf", "dkim", "dmarc").index(a.protocolo))


_MOTIVOS_DA_FALHA = {
    "spf": "O SPF confere se o servidor que enviou tem permissão do dono do domínio. Aqui deu “{r}”: o servidor não tem essa permissão. É sinal forte de e-mail falso.",
    "dkim": "O DKIM é uma assinatura que prova que a mensagem veio do domínio e não foi alterada. Aqui deu “{r}”: a assinatura não bate.",
    "dmarc": "O DMARC junta SPF e DKIM e confere se batem com o endereço do remetente. Aqui deu “{r}”: o e-mail pode estar fingindo ser desse domínio."}


def _achados_de_autenticacao(usadas, dominio_do_from, achados):
    dmarc_passou = any(a.protocolo == "dmarc" and a.resultado == "pass" for a in usadas)
    for protocolo in ("spf", "dkim", "dmarc"):
        itens = [a for a in usadas if a.protocolo == protocolo]
        # Um e-mail pode ter duas assinaturas DKIM: se uma passa, a outra falhar não pesa
        ruins = [] if protocolo == "dkim" and any(a.resultado == "pass" for a in itens) else [a for a in itens if a.resultado != "pass"]
        ruins.sort(key=lambda a: a.resultado not in ("fail", "softfail"))
        if ruins and ruins[0].resultado in ("fail", "softfail"):
            achados.add(f"aut_{protocolo}_falhou", "autenticacao", FORTE, f"{protocolo.upper()} falhou", _MOTIVOS_DA_FALHA[protocolo].format(r=ruins[0].resultado), ruins[0].linha)
        elif ruins:
            achados.add(f"aut_{protocolo}_incerto", "autenticacao", FRACA, f"{protocolo.upper()} sem resposta clara",
                        f"{protocolo.upper()} deu “{ruins[0].resultado}”: não dá para confirmar o remetente por esse caminho.", ruins[0].linha)
        if protocolo != "dmarc" and not dmarc_passou:  # Com DMARC "pass" um dos dois já bate com o From: o outro diferente é normal
            for a in itens:
                if a.resultado == "pass" and a.dominio and dominio_do_from and _registravel(a.dominio) != _registravel(dominio_do_from):
                    achados.add(f"aut_{protocolo}_alinhamento", "autenticacao", MEDIA, f"{protocolo.upper()} não alinhado com o remetente",
                                f"O {protocolo.upper()} passou, mas para o domínio {a.dominio}, e o remetente é {dominio_do_from}. Serviços de envio fazem isso de forma legítima; "
                                "golpistas também (eles têm o próprio SPF e DKIM).", a.linha)
                    break


def texto_da_autenticacao(r):
    if not r.autenticacao:
        return "Não achei resultado de SPF, DKIM nem DMARC no texto colado."
    return " · ".join(f"{a.protocolo.upper()}: {a.resultado}" + (f" ({a.dominio})" if a.dominio else "") for a in r.autenticacao)


# --- 3) Caminho ---
def _quando(texto):
    try:
        quando = parsedate_to_datetime(texto)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    return quando if quando.tzinfo else quando.replace(tzinfo=timezone.utc)


def _primeiro_ip(trecho):
    achados = [(m.start(), m.group()) for m in _IPV4.finditer(trecho)] + [(m.start(), m.group(1)) for m in _IPV6.finditer(trecho)]
    for _, texto in sorted(achados):
        try:
            return str(ipaddress.ip_address(texto))
        except ValueError:
            continue
    return ""


def _ler_saltos(cab):
    """Os saltos do mais antigo para o mais novo (no cabeçalho, o Received de cima é o mais novo)."""
    recebidos = [v for n, v in cab if n.lower() == "received"][:: -1][:MAX_SALTOS]
    saltos = []
    for numero, valor in enumerate(recebidos, 1):
        de, por = re.search(r"(?i)\bfrom\s+([^\s;,()]+)", valor), re.search(r"(?i)\bby\s+([^\s;,()]+)", valor)
        origem = valor[de.start(): por.start() if por and por.start() > de.start() else len(valor)] if de else ""
        data = valor.rpartition(";")[2].strip() if ";" in valor else ""
        saltos.append(Salto(numero, de.group(1) if de else "", por.group(1) if por else "", _primeiro_ip(origem), data, _quando(data) if data else None))
    return saltos


def _achados_do_caminho(cab, saltos, data_do_email, achados):
    if not saltos:
        achados.add("cam_sem_received", "caminho", FRACA, "Nenhum Received no cabeçalho",
                    "O Received registra cada servidor por onde o e-mail passou. Sem nenhum, o cabeçalho colado está incompleto ou foi apagado.")
        return
    com_data = [s for s in saltos if s.quando]
    for antigo, novo in zip(com_data, com_data[1:]):
        if novo.quando - antigo.quando < -TOLERANCIA_DO_RELOGIO:
            achados.add("cam_datas_fora_de_ordem", "caminho", MEDIA, "Datas do caminho fora de ordem",
                        f"O salto {novo.numero} tem data anterior à do salto {antigo.numero}, que veio antes dele no caminho. Relógio errado ou cabeçalho montado à mão.",
                        _cortar(f"Received: ...; {novo.data}"))
            break
    quando = _quando(data_do_email) if data_do_email else None
    if quando and com_data and abs(quando - com_data[0].quando) > DIFERENCA_DA_DATA:
        achados.add("cam_date_diferente", "caminho", MEDIA, "Data do e-mail muito diferente da do primeiro salto",
                    f"O campo Date diz {data_do_email}, mas o primeiro servidor recebeu o e-mail em {com_data[0].data}: mais de um dia de diferença. Pode ser data falsa.",
                    _linha(_primeiro(cab, "Date", "Data", "Enviado")))


def _ip_de_origem(saltos):
    for salto in saltos:
        if salto.ip and _publico(ipaddress.ip_address(salto.ip)):
            return salto.ip
    return ""


def linhas_do_caminho(r):
    return [(str(s.numero), s.de or "?", s.por or "?", s.ip or "—", s.data or "—") for s in r.saltos]


def frase_do_ip(r):
    if not r.saltos:
        return "Sem Received no texto colado: não dá para dizer por onde o e-mail passou."
    base = (f"IP de origem provável: {r.ip_origem} (o primeiro endereço público do caminho)." if r.ip_origem
            else "Não achei um IP público no caminho (só endereços internos ou escondidos).")
    return base + " O app não consulta esse IP: se quiser, confira você mesmo num serviço de reputação de IP."


# --- 4) Links ---
class _Ancoras(HTMLParser):
    """Lê um HTML e guarda os links (<a href>) com o texto que aparece nele, o texto visível e o texto fora dos links."""
    _QUEBRAS = frozenset("p div br li tr h1 h2 h3 h4 h5 h6 table td".split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ancoras, self.visivel, self.fora = [], [], []
        self._href, self._texto, self._ignorar = None, [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._ignorar += 1
        elif tag == "a" and dict(attrs).get("href") is not None:
            self._href, self._texto = "".join(dict(attrs)["href"].split()), []
        if tag in self._QUEBRAS:
            self.visivel.append("\n")
            self.fora.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._ignorar:
            self._ignorar -= 1
        elif tag == "a" and self._href is not None:
            self.ancoras.append((self._href, " ".join("".join(self._texto).split())))
            self._href = None
        if tag in self._QUEBRAS:
            self.visivel.append("\n")
            self.fora.append("\n")

    def handle_data(self, dado):
        if self._ignorar:
            return
        self.visivel.append(dado)
        if self._href is None:
            self.fora.append(dado)
        else:
            self._texto.append(dado)


def _ler_html(html):
    leitor = _Ancoras()
    try:
        leitor.feed(html)
        leitor.close()
    except Exception:  # HTML quebrado de propósito: fica com o que deu para ler
        pass
    return leitor


def _host_do_link(url):
    """(esquema, nome do site, tem arroba no endereço) de um link; ('', '', False) se não der para ler."""
    try:
        partes = urlsplit(url if "://" in url else "//" + url)
        return partes.scheme.lower(), (partes.hostname or "").lower().strip("."), "@" in partes.netloc
    except ValueError:
        return "", "", False


def _endereco_do_texto(texto):
    """O site que o texto de um link mostra, se o texto parece um endereço ('' se não parece)."""
    if len(texto) > 300:
        return ""
    texto = texto.strip().strip("<>[]()\"'").strip()
    m = re.fullmatch(r"(?i)(?:https?://)?((?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+)(?:[/:?#]\S*)?", texto)
    if not m:
        return ""
    return m.group(1).lower() if texto.lower().startswith(("http", "www.")) or m.group(1).rsplit(".", 1)[1].lower() in _TLDS_COMUNS else ""


def _links(ancoras, textos):
    """[(url, texto que o link mostra)]: primeiro os <a href>, depois os endereços escritos no texto; sem repetir e só os http/https/www."""
    vistos, saida = set(), []
    candidatos = [(href, texto) for href, texto in ancoras] + [(m.group().rstrip(_PONTUACAO_FINAL), "") for t in textos for m in _URL.finditer(t)]
    for url, texto in candidatos:
        url = url[:MAX_URL]
        if url.lower().startswith(("http://", "https://", "www.")) and url not in vistos and len(saida) < MAX_LINKS:
            vistos.add(url)
            saida.append((url, texto))
    return saida


def _achados_dos_links(pares, dominio_do_from, fontes, achados):
    links = []
    referencias = REFERENCIAS_DE_MARCAS + (((_rotulo(dominio_do_from), dominio_do_from),) if dominio_do_from and not _eh_ip(dominio_do_from) else ())
    for url, texto in pares:
        esquema, host, arroba = _host_do_link(url)
        limpo = texto.strip().strip("<>[]()\"'").strip()
        mostrado = _endereco_do_texto(limpo)
        links.append(Link(url, desarmar(url), host, desarmar(limpo) if mostrado else ""))
        if not host:
            continue
        linha = _contexto(fontes, url)

        def marcar(id_, gravidade, titulo, motivo, chave=host):
            achados.add("lnk_" + id_, "links", gravidade, titulo, motivo, linha, chave)
        if mostrado and _registravel(_host_do_link(mostrado)[1] or mostrado) != _registravel(host):
            marcar("texto_diferente", FORTE, "O link mostra um endereço e leva a outro",
                   f"O texto do link mostra {desarmar(mostrado)}, mas o destino é {desarmar(host)}. É o truque mais comum de phishing: passe o mouse ou segure o link para ver o destino.", url)
        if _eh_ip(host):
            marcar("ip", FORTE, "Link para um número de IP", "Empresa de verdade usa nome de site, não um número de IP. Esse tipo de link costuma levar a uma página falsa.")
        if arroba:
            marcar("arroba", FORTE, "Arroba dentro do endereço do link",
                   "Tudo que vem antes do @ no endereço é enfeite: o link leva ao que vem depois dele. Golpe usa isso para mostrar um nome conhecido na frente.", url)
        if not _eh_ip(host) and _registravel(host) in ENCURTADORES:
            marcar("encurtador", MEDIA, "Link encurtado", f"O {_registravel(host)} esconde o destino verdadeiro. Não dá para saber para onde o link vai sem abri-lo (o que o app não faz).")
        if esquema == "http":
            marcar("sem_https", FRACA, "Link sem HTTPS", "O endereço começa com “http” e não com “https”: a conexão não é protegida. Site sério de pagamento ou de login usa HTTPS.")
        registravel = _registravel(host)
        sub = host[:len(host) - len(registravel)].strip(".")
        if not _eh_ip(host) and sub and sub.count(".") >= 3:
            marcar("subdominios", FRACA, "Muitos subdomínios", f"O endereço {desarmar(host)} tem {sub.count('.') + 1} pedaços antes do nome do site ({desarmar(registravel)}). Costuma esconder o nome verdadeiro.")
        for chave, gravidade, titulo, motivo in _sinais_do_dominio(host, referencias, desarmado=True):
            marcar("dom_" + chave, gravidade, titulo, motivo, host)
    return links


# --- 5) Anexos ---
def _achados_dos_anexos(nomes, achados):
    for nome in nomes:
        limpo = nome.strip().lower()
        partes = limpo.split(".")
        extensao = partes[-1].strip() if len(partes) > 1 else ""
        linha = f'filename="{nome}"'
        if extensao in EXT_PERIGOSAS or extensao in EXT_COM_MACRO_OU_PAGINA:
            forte = extensao in EXT_PERIGOSAS
            achados.add("anx_perigoso", "anexos", FORTE if forte else MEDIA, f"Anexo .{extensao}",
                        ("Esse tipo de arquivo é um programa ou script: ao abrir, ele roda no computador. " if forte else
                         "Esse tipo de arquivo pode trazer macro (programa escondido em documento) ou uma página falsa que pede senha. ") + "Não abra sem confirmar com quem enviou, por outro canal.",
                        linha, nome)
        if len(partes) >= 3 and partes[-2].strip() in _EXT_COMUNS and (extensao in EXT_PERIGOSAS or extensao in EXT_COMPACTADAS):
            achados.add("anx_dupla_extensao", "anexos", FORTE if extensao in EXT_PERIGOSAS else MEDIA, "Anexo com dupla extensão",
                        f"O nome mostra .{partes[-2].strip()} mas o arquivo termina em .{extensao}: o primeiro finge ser um documento comum e o segundo é o que vale.", linha, nome)
        if re.search(r"\s{4,}\.\w{1,6}$", nome.rstrip()):
            achados.add("anx_espacos", "anexos", MEDIA, "Muitos espaços antes da extensão",
                        "Espaços de sobra empurram a extensão verdadeira para fora da vista (fatura.pdf        .exe). É um truque para esconder o tipo do arquivo.", linha, nome)
        if extensao in EXT_COMPACTADAS:
            achados.add("anx_compactado", "anexos", NOTA, f"Arquivo compactado (.{extensao})",
                        "Arquivo compactado esconde o que tem dentro, e o app não abre nada. Não extraia sem confirmar com quem enviou, por outro canal.", linha, nome)


# --- 6) Texto ---
def _blocos(texto):
    """O texto em pedaços de até MAX_FRASE letras, juntando linhas curtas: o tempo da conta cresce com o número de pedaços, não de linhas."""
    atual, tamanho = [], 0
    for linha in texto.splitlines():
        linha = linha.strip()
        for i in range(0, len(linha), MAX_FRASE):
            pedaco = linha[i:i + MAX_FRASE]
            if atual and tamanho + len(pedaco) + 1 > MAX_FRASE:
                yield "\n".join(atual)
                atual, tamanho = [], 0
            atual.append(pedaco)
            tamanho += len(pedaco) + 1
    if atual:
        yield "\n".join(atual)


def _achados_do_texto(texto, achados):
    """Palavras de pressa e ameaça, saudação genérica e os pedidos de dinheiro, senha ou código (com o aviso de que 'nunca peça a senha' não vale)."""
    de_vaga = bool(_CONTEXTO_DE_VAGA.search(_normal(texto)))
    achadas, golpes = {}, {}
    for bloco in _blocos(texto):
        norma = _normal(bloco)
        igual = len(norma) == len(bloco)  # Sem acento o texto pode encolher: aí não dá para apontar o lugar exato
        for id_, _, _, padrao, _ in _REGRAS_DE_TEXTO:
            for m in padrao.finditer(norma):
                if id_ not in achadas:
                    achadas[id_] = [bloco[max(0, m.start() - 60): m.end() + 80] if igual else bloco, []]
                achadas[id_][1].append((bloco[m.start():m.end()] if igual else m.group()).strip())
        for frase in re.split(r"(?<=[.!?;])\s+", bloco):
            if _NEGACAO.search(_normal(frase)):
                continue
            sinais = " | ".join(filtro_golpe.sinais_de_golpe(frase)).lower()
            for chave, *_ in _GOLPES_DE_VAGA:
                if chave in sinais:
                    golpes.setdefault(chave, frase)
    for id_, gravidade, titulo, _, motivo in _REGRAS_DE_TEXTO:
        if id_ in achadas:
            linha, palavras = achadas[id_]
            distintas = list(dict.fromkeys(p.lower() for p in palavras))[:5]
            achados.add(id_, "texto", gravidade, titulo, f"{motivo} Achei: " + ", ".join(f"“{p}”" for p in distintas) + ".", linha)
    for chave, id_, gravidade, titulo, motivo in _GOLPES_DE_VAGA:
        if chave in golpes and (chave != "pagamento" or de_vaga):
            achados.add(id_, "texto", gravidade, titulo, motivo, golpes[chave])


# --- A análise ---
def _tem_cabecalho(texto):
    """O primeiro bloco do texto (até a primeira linha em branco) tem uma linha From: ou De: ?"""
    return bool(_LINHA_DE.search(re.split(r"\n[ \t]*\n", texto, maxsplit=1)[0]))


def _texto_da_parte(parte):
    """O texto de uma parte do e-mail, já sem o quoted-printable ou o base64 (letra que não existe no charset vira ?, não derruba)."""
    bruto = parte.get_payload()
    if not isinstance(bruto, str):
        return ""
    if str(parte.get("Content-Transfer-Encoding", "")).strip().lower() in ("quoted-printable", "base64"):
        try:
            dados = parte.get_payload(decode=True) or b""
            try:
                return dados.decode(parte.get_content_charset() or "utf-8", errors="replace")
            except LookupError:
                return dados.decode("utf-8", errors="replace")
        except Exception:
            return ""
    return bruto


def _nome_do_anexo(parte):
    try:
        nome = parte.get_filename()
    except Exception:
        nome = None
    return _decodificar(str(nome)).strip()[:300] if nome else ""


def _partes(msg):
    """(textos simples, HTMLs, nomes dos anexos) de um e-mail, andando por todas as partes."""
    simples, htmls, anexos = [], [], []
    for parte in msg.walk():
        if parte.is_multipart():
            continue
        nome = _nome_do_anexo(parte)
        if nome:
            anexos.append(nome)  # O conteúdo de um anexo nunca é lido
        elif parte.get_content_maintype() in ("text", "multipart"):  # "multipart" sem partes: o e-mail colado veio sem as linhas de divisa
            texto = _texto_da_parte(parte)
            (htmls if parte.get_content_subtype() == "html" or _PARECE_HTML.search(texto) else simples).append(texto)
    return simples, htmls, anexos[:MAX_ANEXOS]


def _ler_mensagem(lido):
    """(cabeçalhos, textos simples, HTMLs, nomes de anexos) do e-mail; se ele tiver partes dentro de partes demais para o Python ler, sobra só o texto."""
    try:
        msg = email.message_from_string(lido)
        return ([(n, _desdobrar(v)) for n, v in msg.items()], *_partes(msg))
    except RecursionError:
        return [], [lido], [], []


def _desde_o_cabecalho(lido):
    """Tira o que vem antes do cabeçalho de verdade: o Gmail põe um resumo (SPF, DKIM, DMARC...) em cima do e-mail original, e quem copia a página inteira cola isso junto."""
    if _PRIMEIRA_E_CABECALHO.match(lido):
        return lido
    achado = _INICIO_BRUTO.search(lido)
    return lido[achado.start():] if achado else lido


def veredito(fortes, medias, fracas):
    if fortes >= 2:
        return GOLPE
    if fortes == 1 or medias >= 2 or (medias == 1 and fracas >= 2):
        return DESCONFIE
    return POUCOS


def _plural(n, singular, plural):
    return f"{n} {singular if n == 1 else plural}"


def conta(r):
    """A conta do parecer: '2 fortes, 1 média e 3 fracas'."""
    return f"{_plural(r.fortes, 'forte', 'fortes')}, {_plural(r.medias, 'média', 'médias')} e {_plural(r.fracas, 'fraca', 'fracas')}"


def analisar(texto):
    """Lê o e-mail colado e devolve o Resultado (ErroPhishing se o texto estiver vazio ou for curto demais). Não grava nada e não usa a rede."""
    if not isinstance(texto, str) or not texto.strip():
        raise ErroPhishing("Cole o e-mail inteiro (com o cabeçalho) na caixa e aperte Analisar.")
    total = len(texto)
    lido = texto[:MAX_TEXTO].replace("\r\n", "\n").replace("\r", "\n").strip("\n \t")
    if len(lido) < MINIMO_TEXTO:
        raise ErroPhishing(f"O texto é curto demais ({len(lido)} letras): cole o e-mail inteiro, com o cabeçalho, para eu ter o que ler.")
    achados = _Achados()
    lido = _desde_o_cabecalho(lido)
    tem_cabecalho = _tem_cabecalho(lido)
    if tem_cabecalho:
        cab, simples, htmls, anexos = _ler_mensagem(lido)
    else:
        cab, anexos = [], []
        simples, htmls = ([], [lido]) if _PARECE_HTML.search(lido) else ([lido], [])
        achados.add("nota_sem_cabecalho", "geral", NOTA, "Sem cabeçalho",
                    "Não achei o cabeçalho (nenhuma linha From: ou De:): analisei só o corpo (links e palavras). Para olhar remetente, autenticação e caminho, o app precisa do e-mail original. "
                    + INSTRUCOES_DO_ORIGINAL)
    if total > MAX_TEXTO:
        achados.add("nota_cortado", "geral", NOTA, "Texto cortado", f"Li só as primeiras {MAX_TEXTO} de {total} letras: o resto ficou de fora.")
    remetente, assunto, data = _remetente(cab, achados)
    usadas = _ler_autenticacao(cab)
    if tem_cabecalho and not usadas:
        achados.add("aut_sem_resultado", "autenticacao", NOTA, "Sem resultado de SPF, DKIM nem DMARC",
                    "Não achei nenhum resultado de autenticação. O cabeçalho colado pode estar incompleto: copie o e-mail original inteiro.")
    _achados_de_autenticacao(usadas, remetente.dominio, achados)
    saltos = _ler_saltos(cab)
    if tem_cabecalho:
        _achados_do_caminho(cab, saltos, data, achados)
    leitores = [_ler_html(h) for h in htmls]
    ancoras = [a for leitor in leitores for a in leitor.ancoras]
    fontes = htmls + simples
    links = _achados_dos_links(_links(ancoras, simples + ["".join(leitor.fora) for leitor in leitores]), remetente.dominio, fontes, achados)
    _achados_dos_anexos(anexos, achados)
    visivel = "\n".join(simples + ["".join(leitor.visivel) for leitor in leitores])
    _achados_do_texto(f"{assunto}\n{visivel}".strip(), achados)
    if tem_cabecalho and not visivel.strip():
        achados.add("nota_sem_corpo", "geral", NOTA, "Sem corpo", "O texto colado só tem o cabeçalho: não analisei links nem palavras.")
    notas = [a for a in achados.lista if a.gravidade == NOTA]
    lista = sorted((a for a in achados.lista if a.gravidade != NOTA), key=lambda a: ORDEM[a.gravidade])  # Estável: dentro da mesma gravidade, na ordem em que foram achados
    if len(lista) > MAX_ACHADOS:
        lista = lista[:MAX_ACHADOS]
        notas.append(Achado("nota_limite", "geral", NOTA, "Há mais sinais", f"Passou de {MAX_ACHADOS} sinais: mostro só os mais graves. O parecer já é de cuidado máximo.", ""))
    fortes, medias, fracas = (sum(a.gravidade == g for a in lista) for g in (FORTE, MEDIA, FRACA))
    chave = veredito(fortes, medias, fracas)
    return Resultado(total, min(total, MAX_TEXTO), tem_cabecalho, remetente, assunto, data, lista + notas, usadas, saltos, _ip_de_origem(saltos), links,
                     [re.sub(r"[\x00-\x1f\x7f]", " ", _desarmar_no_texto(n))[:120] for n in anexos], fortes, medias, fracas, chave, PARECERES[chave])


# --- Para mostrar e copiar ---
def rotulo(a):
    return f"{ICONES[a.gravidade]} {ROTULOS[a.gravidade]}"


def texto_do_achado(a):
    return f"{rotulo(a)} · {GRUPOS[a.grupo]}: {a.titulo}\n{a.motivo}" + (f"\nNo e-mail: “{a.linha}”" if a.linha else "")


def texto_do_relatorio(r):
    """O relatório para o time de segurança, pronto para copiar: o que o app achou (links desarmados) e [preencha] no que só você sabe."""
    rem = r.remetente
    quem = f"{rem.nome} <{rem.endereco}>".strip() if rem.endereco else "(não achei: cole o e-mail original)"
    dominios = list(dict.fromkeys(d for d in [rem.dominio, _dominio_de(rem.reply_to), _dominio_de(rem.return_path), _dominio_de(rem.sender)]
                                  + [a.dominio for a in r.autenticacao] + [l.host for l in r.links] if d))
    resultados = [f"{p.upper()} {next((a.resultado for a in r.autenticacao if a.protocolo == p), 'não achei')}" for p in ("spf", "dkim", "dmarc")]
    linhas = ["RELATÓRIO DE E-MAIL SUSPEITO PARA O TIME DE SEGURANÇA", "Quem está relatando: [preencha o seu nome]", "Horário em que recebi o e-mail: [preencha]",
              "O que eu fiz com o e-mail (nada, abri, cliquei, respondi, baixei o anexo, digitei dados): [preencha]", "",
              f"Remetente (From): {quem}", f"Responder para (Reply-To): {rem.reply_to or '—'}", f"Return-Path: {rem.return_path or '—'}",
              f"Assunto: {_cortar(r.assunto, 150) or '—'}", f"Data do e-mail: {r.data or '—'}", f"Domínios envolvidos: {', '.join(desarmar(d) for d in dominios) or '—'}",
              f"IP de origem provável: {r.ip_origem or '—'} (só lido do cabeçalho, sem consulta)", "Autenticação: " + "; ".join(resultados), "",
              "Links (desarmados):"] + [f"  {i}. {_cortar(l.desarmado, 300)}" for i, l in enumerate(r.links[:20], 1)] + (["  (nenhum)"] if not r.links else [])
    linhas += ["Anexos:"] + [f"  {i}. {n}" for i, n in enumerate(r.anexos[:10], 1)] + (["  (nenhum)"] if not r.anexos else [])
    linhas += ["", f"Sinais achados pelo app: {conta(r)}"] + [f"  - [{a.gravidade}] {a.titulo}" for a in r.achados if a.gravidade != NOTA][:40]
    linhas += ["", f"Parecer do app: {r.parecer}. É uma pista, não uma prova."]
    return _desarmar_no_texto("\n".join(linhas))


# --- Exemplos para treinar (e-mails inventados: só domínios de exemplo e IPs de documentação) ---
_EX_BANCO = """Received: from mx.example.com (mx.example.com [192.0.2.10]) by caixa.example.com with ESMTPS; Mon, 14 Dec 2026 09:12:40 -0300
Received: from envio.mailer-golpe.test (unknown [203.0.113.45]) by mx.example.com with ESMTP; Mon, 14 Dec 2026 09:12:35 -0300
Authentication-Results: mx.example.com; spf=fail smtp.mailfrom=envio.mailer-golpe.test; dkim=none; dmarc=fail header.from=banco-exemplo-seguro.test
Return-Path: <retorno@mailer-golpe.test>
From: "Banco Exemplo - Segurança" <seguranca@banco-exemplo-seguro.test>
Reply-To: <atendimento.banco@mail-golpe.test>
To: <cliente@example.com>
Subject: URGENTE: sua conta será bloqueada em 24 horas
Date: Mon, 14 Dec 2026 09:12:30 -0300
MIME-Version: 1.0
Content-Type: text/html; charset=UTF-8

<html><body>
<p>Prezado cliente,</p>
<p>Detectamos um acesso suspeito. Sua conta será bloqueada hoje. Confirme seus dados e a senha agora:</p>
<p><a href="http://bancoexemplo.com.acesso-golpe.invalid/entrar">https://www.bancoexemplo.example/seguranca</a></p>
<p>Atenciosamente, Segurança</p>
</body></html>
"""
_EX_LOJA = """Return-Path: <retorno-4f2a@bounce.mailer-exemplo.example>
Received: from mailer-exemplo.example (mailer-exemplo.example [192.0.2.80]) by mx.example.com with ESMTPS; Thu, 17 Dec 2026 10:05:12 -0300
Authentication-Results: mx.example.com; spf=pass smtp.mailfrom=bounce.mailer-exemplo.example; dkim=pass header.d=loja-exemplo.example; dmarc=pass header.from=loja-exemplo.example
From: Loja Exemplo <novidades@loja-exemplo.example>
To: <cliente@example.com>
Subject: Ofertas de fim de ano na Loja Exemplo
Date: Thu, 17 Dec 2026 10:05:00 -0300
MIME-Version: 1.0
Content-Type: text/html; charset=UTF-8

<html><body>
<h1>Ofertas de fim de ano</h1>
<p>Olá! Veja os descontos da semana e pague em até 6 vezes ou no Pix.</p>
<p><a href="https://www.loja-exemplo.example/ofertas">Ver as ofertas</a></p>
<p><a href="https://www.loja-exemplo.example/cadastro/preferencias">Cuidar das minhas preferências de e-mail</a></p>
</body></html>
"""
_EX_VAGA = """Received: from smtp.webmail-gratis.example (smtp.webmail-gratis.example [198.51.100.23]) by mx.example.com with ESMTP; Tue, 15 Dec 2026 14:03:12 -0300
From: "Recrutamento Tecnologia Exemplo" <recrutamento.tecnologiaexemplo@webmail-gratis.example>
To: <candidato@example.com>
Subject: Vaga de Suporte de TI - aprovado(a) na seleção!
Date: Tue, 15 Dec 2026 14:03:05 -0300
MIME-Version: 1.0
Content-Type: text/plain; charset=UTF-8

Olá, candidato,

Você foi pré-aprovado(a) para a vaga de Analista de Suporte de TI (home office, ganhos de até R$ 4.500 por mês). Para garantir a vaga, pague uma taxa de inscrição de R$ 89,90 por Pix e informe o código que chegou por SMS.

Confirme a sua inscrição agora, as vagas são limitadas: https://encurta.example/vaga-ti

Equipe de Recrutamento
"""
_EX_FORNECEDOR = """Received: from mail.transportes-exemplo.example (mail.transportes-exemplo.example [198.51.100.140]) by mx.example.com with ESMTP; Mon, 21 Dec 2026 11:15:09 -0300
Authentication-Results: mx.example.com; spf=pass smtp.mailfrom=transportes-exemplo.example; dkim=none; dmarc=none header.from=transportes-exemplo.example
From: "Setor Financeiro" <financeiro@transportes-exemplo.example>
Reply-To: <cobranca@contas-exemplo.example>
To: <compras@example.com>
Subject: Boleto da entrega de dezembro
Date: Mon, 21 Dec 2026 11:15:00 -0300
MIME-Version: 1.0
Content-Type: text/plain; charset=UTF-8

Bom dia,

Segue o link do boleto da entrega de dezembro, com vencimento na sexta-feira: http://pagamentos.contas-exemplo.example/boleto/dez

Se já pagou, desconsidere. Qualquer dúvida, responda este e-mail.

Setor Financeiro
"""
_EX_VPN = """Received: from srv-correio.empresa-exemplo.example (srv-correio.empresa-exemplo.example [10.0.0.25]) by mx.empresa-exemplo.example with ESMTP; Fri, 18 Dec 2026 16:41:20 -0300
Authentication-Results: mx.empresa-exemplo.example; spf=pass smtp.mailfrom=empresa-exemplo.example; dkim=pass header.d=empresa-exemplo.example; dmarc=pass header.from=empresa-exemplo.example
From: "Suporte de TI" <ti@empresa-exemplo.example>
To: <todos@empresa-exemplo.example>
Subject: Manutenção da VPN no sábado
Date: Fri, 18 Dec 2026 16:41:10 -0300
MIME-Version: 1.0
Content-Type: text/plain; charset=UTF-8

Olá, equipe.

No sábado, das 8h às 10h, a VPN ficará fora do ar para manutenção. Nada precisa ser feito antes. Se algo não funcionar na segunda-feira, abra um chamado no portal: https://portal.empresa-exemplo.example/chamados

Lembrete: nunca informe a senha por e-mail ou mensagem. Se alguém pedir, avise o time de segurança.

Suporte de TI
"""
_EX_FATURA = """Return-Path: <envios@cobranca-rapida.test>
Received: from mx.example.org (mx.example.org [192.0.2.55]) by caixa.example.com with ESMTP; Wed, 16 Dec 2026 08:20:41 -0300
Received: from relay.cobranca-rapida.test (relay.cobranca-rapida.test [198.51.100.77]) by mx.example.org with ESMTP; Wed, 16 Dec 2026 08:20:38 -0300
Received-SPF: softfail (mx.example.org: domain of envios@cobranca-rapida.test does not designate 198.51.100.77 as permitted sender) client-ip=198.51.100.77; envelope-from=envios@cobranca-rapida.test; helo=relay.cobranca-rapida.test;
From: "Financeiro" <financeiro@fornecedor-exemplo.example>
Reply-To: pagamentos@cobranca-rapida.test
To: <contas@example.com>
Subject: Fatura em aberto - segunda via do boleto
Date: Wed, 16 Dec 2026 08:20:30 -0300
MIME-Version: 1.0
Content-Type: multipart/mixed; boundary="limite-exemplo-1"

--limite-exemplo-1
Content-Type: text/plain; charset=UTF-8

Prezado cliente,

Há um pagamento pendente em seu nome. Segue a segunda via do boleto em anexo. Abra o arquivo e confira. Veja também: http://encurta.example/fatura-dez

--limite-exemplo-1
Content-Type: application/octet-stream; name="fatura_dezembro.pdf.exe"
Content-Disposition: attachment; filename="fatura_dezembro.pdf.exe"
Content-Transfer-Encoding: base64

VGVzdGU6IGVzdGUgYXJxdWl2byBuYW8gdGVtIGNvbnRldWRvIHJlYWwu
--limite-exemplo-1--
"""
EXEMPLOS = (
    Exemplo("banco", "Exemplo 1: aviso do banco", "golpe",
            "Falso aviso de banco: o endereço do remetente é uma imitação do nome do banco, o SPF e o DMARC falharam e o link mostra um endereço mas leva a outro.", _EX_BANCO),
    Exemplo("loja", "Exemplo 2: ofertas da loja", "legítimo",
            "Boletim de loja: SPF, DKIM e DMARC passaram e batem com o remetente, e os links vão todos para o mesmo site com HTTPS. O endereço de devolução de um serviço de "
            "envio é normal.", _EX_LOJA),
    Exemplo("vaga", "Exemplo 3: oportunidade de vaga", "golpe",
            "Falsa vaga: cobra taxa de inscrição e pede o código do SMS (vaga séria não cobra nem pede isso), escreve com nome de empresa de um e-mail grátis e usa link encurtado.",
            _EX_VAGA),
    Exemplo("fornecedor", "Exemplo 4: boleto do fornecedor", "duvidoso",
            "Pode ser uma cobrança verdadeira, mas o “Responder para” é de outro domínio, o link não usa HTTPS e não há DKIM nem DMARC. Confirme por telefone antes de pagar.",
            _EX_FORNECEDOR),
    Exemplo("vpn", "Exemplo 5: manutenção da VPN", "legítimo",
            "Aviso interno de TI: autenticação sem problema, link do portal da própria empresa e o texto ainda avisa que a TI não pede senha (essa frase não é um pedido de senha).",
            _EX_VPN),
    Exemplo("fatura", "Exemplo 6: fatura em aberto", "golpe",
            "Falsa fatura: anexo .pdf.exe (um programa disfarçado de documento), SPF com softfail, “Responder para” de outro domínio e link encurtado.", _EX_FATURA))
_VEREDITO_DO_GABARITO = {"golpe": GOLPE, "duvidoso": DESCONFIE, "legítimo": POUCOS}


def exemplo_do_texto(texto):
    """O exemplo cujo texto é exatamente este (sem diferença de espaço nas pontas); None se o texto foi mudado ou não é um exemplo."""
    return next((e for e in EXEMPLOS if isinstance(texto, str) and e.texto.strip() == texto.strip()), None)


def gabarito_confere(exemplo, r):
    """True se o parecer do app combina com o gabarito: golpe com 'Vários sinais fortes', duvidoso com 'Há sinais' e legítimo com 'Poucos sinais'."""
    return _VEREDITO_DO_GABARITO[exemplo.gabarito] == r.veredito


def texto_do_gabarito(exemplo, r):
    return (f"Gabarito deste exemplo inventado: {exemplo.gabarito}. {exemplo.por_que} "
            + ("O parecer do app combina com o gabarito." if gabarito_confere(exemplo, r) else "O parecer do app não combina com o gabarito: é um limite do app."))
