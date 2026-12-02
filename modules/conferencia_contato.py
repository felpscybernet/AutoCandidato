"""Conferir o contato antes de enviar. O domínio do e-mail recebe e-mail? (registro MX, consultado por DNS sobre HTTPS e guardado por
7 dias.) O e-mail parece ter erro de digitação ('gmial.com', ou 'rn' lido como 'm' no cartaz)? O DDD do WhatsApp existe? O PDF do
currículo está inteiro? Contato com dúvida não sai sozinho: espera o seu clique, como as vagas duvidosas. Sem internet, a consulta não
bloqueia nada. O app nunca corrige sozinho: ele sugere e você decide."""
import difflib
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from .utils import print_log, linha_unica, FORMATO_DATA_LOG
import modules.candidaturas as cand_db

SERVIDORES_DNS = ("https://dns.google/resolve", "https://cloudflare-dns.com/dns-query")
ESPERA_SEG = 5
DIAS_DA_MEMORIA = 7
PREFIXO_DA_MEMORIA = "dominio_email:"
RECEBE, SEM_MX, NAO_EXISTE = "recebe", "sem_mx", "nao_existe"

PROVEDORES = ("gmail.com", "hotmail.com", "hotmail.com.br", "outlook.com", "outlook.com.br", "live.com", "msn.com", "yahoo.com", "yahoo.com.br",
              "icloud.com", "bol.com.br", "uol.com.br", "terra.com.br", "ig.com.br", "globo.com", "protonmail.com")
ERROS_CONHECIDOS = {"gmial.com": "gmail.com", "gamil.com": "gmail.com", "gmai.com": "gmail.com", "gmail.co": "gmail.com", "gmail.con": "gmail.com",
                    "gmail.com.br": "gmail.com", "gmaill.com": "gmail.com", "gnail.com": "gmail.com", "gmal.com": "gmail.com", "gmail.cm": "gmail.com",
                    "hotmial.com": "hotmail.com", "hotmal.com": "hotmail.com", "hotmai.com": "hotmail.com", "homail.com": "hotmail.com",
                    "hotmail.con": "hotmail.com", "hotmeil.com": "hotmail.com", "outlok.com": "outlook.com", "outllok.com": "outlook.com",
                    "outlook.con": "outlook.com", "otlook.com": "outlook.com", "yahooo.com": "yahoo.com", "yaho.com": "yahoo.com",
                    "yahoo.com.b": "yahoo.com.br", "yahoo.con.br": "yahoo.com.br"}
CONFUSOES_DE_LEITURA = (("rn", "m"), ("m", "rn"), ("1", "l"), ("l", "1"), ("0", "o"), ("o", "0"), ("vv", "w"), ("cl", "d"))
DDDS = {11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 24, 27, 28, 31, 32, 33, 34, 35, 37, 38, 41, 42, 43, 44, 45, 46, 47, 48, 49, 51, 53, 54, 55,
        61, 62, 63, 64, 65, 66, 67, 68, 69, 71, 73, 74, 75, 77, 79, 81, 82, 83, 84, 85, 86, 87, 88, 89, 91, 92, 93, 94, 95, 96, 97, 98, 99}


# --- DNS ---
MINUTOS_SEM_TENTAR = 10  # Nenhum servidor respondeu: as próximas vagas não esperam a internet de novo por um tempo
_sem_resposta = {"ate": None}

def consultar_dns(nome, tipo):
    """Respostas do DNS para o nome (tipo 'MX' ou 'A'): lista (vazia se não há registro), ou None sem resposta de nenhum servidor.
    'nao_existe' quando o domínio não existe (NXDOMAIN). Depois de uma rodada sem resposta, fica 10 minutos sem tentar."""
    if _sem_resposta["ate"] and datetime.now() < _sem_resposta["ate"]:
        return None
    resposta_dns = _perguntar(nome, tipo)
    _sem_resposta["ate"] = datetime.now() + timedelta(minutes=MINUTOS_SEM_TENTAR) if resposta_dns is None and SERVIDORES_DNS else None
    return resposta_dns

def _perguntar(nome, tipo):
    for servidor in SERVIDORES_DNS:
        url = f"{servidor}?{urllib.parse.urlencode({'name': nome, 'type': tipo})}"
        pedido = urllib.request.Request(url, headers={"accept": "application/dns-json", "User-Agent": "AutoCandidato"})
        try:
            with urllib.request.urlopen(pedido, timeout=ESPERA_SEG) as resposta:
                corpo = json.loads(resposta.read().decode("utf-8"))
        except (OSError, ValueError):
            continue
        if corpo.get("Status") == 3:
            return NAO_EXISTE
        if corpo.get("Status") == 0:
            codigo = {"MX": 15, "A": 1}[tipo]
            return [r.get("data", "") for r in corpo.get("Answer") or [] if r.get("type") == codigo]
    return None

def situacao_do_dominio(dominio):
    """'recebe' (tem registro de e-mail), 'sem_mx' (existe, mas sem registro de e-mail), 'nao_existe' ou None (sem internet). Os provedores
    conhecidos nem são consultados, e o resultado fica guardado por 7 dias."""
    dominio = (dominio or "").strip().lower().rstrip(".")
    if not dominio:
        return None
    if dominio in PROVEDORES:
        return RECEBE
    guardado = cand_db.meta_obter(PREFIXO_DA_MEMORIA + dominio)
    if guardado:
        try:
            situacao, quando = guardado.split("|", 1)
            if datetime.now() - datetime.strptime(quando, FORMATO_DATA_LOG) < timedelta(days=DIAS_DA_MEMORIA):
                return situacao
        except ValueError:
            pass
    mx = consultar_dns(dominio, "MX")
    if mx is None:
        return None
    if mx == NAO_EXISTE:
        situacao = NAO_EXISTE
    elif mx:
        situacao = RECEBE
    else:
        a = consultar_dns(dominio, "A")
        if a is None:
            return None
        situacao = SEM_MX if a and a != NAO_EXISTE else NAO_EXISTE
    cand_db.meta_salvar(PREFIXO_DA_MEMORIA + dominio, f"{situacao}|{datetime.now():{FORMATO_DATA_LOG}}")
    return situacao


# --- E-mail ---
def _candidatos_de_leitura(dominio):
    """Domínios que o cartaz pode ter querido dizer: cada troca comum de leitura (rn/m, l/1, 0/o...), uma de cada vez, no nome antes do ponto."""
    nome, _, resto = dominio.partition(".")
    candidatos = []
    for errado, certo in CONFUSOES_DE_LEITURA:
        inicio = nome.find(errado)
        while inicio != -1:
            candidatos.append(f"{nome[:inicio]}{certo}{nome[inicio + len(errado):]}.{resto}")
            inicio = nome.find(errado, inicio + 1)
    return list(dict.fromkeys(c for c in candidatos if c != dominio))

def sugestao_de_digitacao(email, consultar=True):
    """O e-mail que o anúncio provavelmente quis dizer, ou ''. Erros comuns dos provedores ('gmial.com'), quase igual a um provedor
    ('gmali.com') e, quando o domínio não existe, uma troca de leitura do cartaz que leva a um domínio que recebe e-mail."""
    if "@" not in (email or ""):
        return ""
    local, dominio = email.strip().rsplit("@", 1)
    dominio = dominio.lower()
    if dominio in PROVEDORES:
        return ""
    if dominio in ERROS_CONHECIDOS:
        return f"{local}@{ERROS_CONHECIDOS[dominio]}"
    candidatos = _candidatos_de_leitura(dominio)
    for candidato in candidatos:
        if candidato in PROVEDORES:  # 'hotrnail.com': o cartaz trocou 'm' por 'rn'
            return f"{local}@{candidato}"
    if not consultar or situacao_do_dominio(dominio) != NAO_EXISTE:
        return ""  # Domínio que existe (gol.com.br é uma empresa, não um bol.com.br errado) ou sem internet: nada a sugerir
    parecido = difflib.get_close_matches(dominio, PROVEDORES, n=1, cutoff=0.86)
    if parecido:
        return f"{local}@{parecido[0]}"
    for candidato in candidatos[:6]:
        if situacao_do_dominio(candidato) == RECEBE:
            return f"{local}@{candidato}"
    return ""

def duvida_do_email(email):
    """Por que o e-mail não deve sair sozinho, ou ''."""
    if "@" not in (email or ""):
        return ""
    sugestao = sugestao_de_digitacao(email)
    if sugestao:
        return f"o e-mail parece ter erro de digitação: {email.split('@')[1]} → {sugestao.split('@')[1]}? (confira no anúncio)"
    situacao = situacao_do_dominio(email.rsplit("@", 1)[1])
    if situacao == NAO_EXISTE:
        return f"o domínio {email.rsplit('@', 1)[1]} não existe: o e-mail voltaria (confira no anúncio)"
    return ""

def alerta_do_email(email):
    """Aviso que não segura o envio (o domínio existe, mas não tem registro de e-mail), ou ''."""
    if "@" in (email or "") and situacao_do_dominio(email.rsplit("@", 1)[1]) == SEM_MX:
        return f"o domínio {email.rsplit('@', 1)[1]} existe, mas não diz que recebe e-mail (pode voltar)"
    return ""


# --- Telefone ---
def duvida_do_telefone(numero):
    """DDD que não existe ou celular sem o 9: por que o número não deve receber mensagem sozinho, ou ''."""
    digitos = "".join(c for c in (numero or "") if c.isdigit())
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) not in (10, 11):
        return ""
    if int(digitos[:2]) not in DDDS:
        return f"o DDD {digitos[:2]} não existe (confira o número no anúncio)"
    if len(digitos) == 11 and digitos[2] != "9":
        return "o celular tem 11 dígitos, mas não começa com 9 depois do DDD (confira o número no anúncio)"
    return ""


# --- Currículo em PDF ---
_conferidos = {}

def problema_do_pdf(caminho):
    """('crítico' ou 'alerta', o que achou), ou None se o PDF está inteiro. Cortado (sem o fim do arquivo) não pode ir; com senha, avisa."""
    try:
        estado = os.stat(caminho)
    except OSError:
        return None  # A falta do arquivo é conferida antes
    chave = (caminho, estado.st_mtime, estado.st_size)
    if chave not in _conferidos:
        try:
            with open(caminho, "rb") as arquivo:
                inicio = arquivo.read(1024)
                arquivo.seek(max(0, estado.st_size - 2048))
                fim = arquivo.read()
                arquivo.seek(0)
                tem_senha = b"/Encrypt" in arquivo.read(min(estado.st_size, 20 * 1024 * 1024))
        except OSError as e:
            _conferidos[chave] = ("crítico", f"não deu para ler o currículo ({e.__class__.__name__})")
            return _conferidos[chave]
        if not inicio.startswith(b"%PDF-"):
            _conferidos[chave] = ("crítico", "o arquivo do currículo não é um PDF válido")
        elif estado.st_size >= 1024 and b"%%EOF" not in fim:  # Um currículo de verdade tem bem mais que 1 KB
            _conferidos[chave] = ("crítico", "o PDF do currículo está cortado (falta o fim do arquivo): gere o PDF de novo")
        elif tem_senha:
            _conferidos[chave] = ("alerta", "o PDF do currículo tem proteção: alguns sistemas de recrutamento não conseguem ler")
        else:
            _conferidos[chave] = None
        if _conferidos[chave]:
            print_log(f"Currículo: {linha_unica(_conferidos[chave][1])}.")
    return _conferidos[chave]
