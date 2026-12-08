"""Faxina antes do GitHub: nenhum dado pessoal nem segredo vai para o repositório. Só a biblioteca padrão.

  python faxina.py --verificar     o que iria para o GitHub e não pode ir (sai com erro se achar algo)
  python faxina.py --anonimizar    troca, nos testes, os telefones por números de exemplo (9 0000-NNNN), mantendo o formato;
                                   com --simular, só mostra o que mudaria
  python faxina.py --historico     procura no histórico do git o que já foi publicado e diz como limpar

O que bloqueia:
  - segredo: as chaves e senhas das suas configurações (config.json, profiles.json e o cofre do Windows) e chaves com formato conhecido
    (Google, Anthropic, token de bot do Telegram, segredo OAuth do Google, chave privada);
  - seu dado: o seu nome completo e o seu e-mail (do perfil) e o que estiver em faxina_privado.txt (uma linha por item);
  - contato real: e-mail ou telefone de recrutador que está no seu banco (candidaturas.db), em qualquer formato;
  - CPF válido;
  - arquivo proibido: banco, logs, backups, perfis do Chrome, configurações e o que está na pasta de diagnósticos;
  - imagem, PDF, documento ou pacote que você não liberou em faxina_permitidos.txt (um print pode ter dados).
Telefone e e-mail com cara de reais fora da pasta tests/ viram aviso (confira se é exemplo). Os valores aparecem mascarados no
relatório. No GitHub Actions não há banco nem perfil: valem os padrões e os arquivos.

Nos testes, telefone de exemplo tem o assinante começando por 0000 (ou com todos os dígitos iguais), e e-mail de exemplo usa um domínio
reservado (example.com, .test, .invalid, .example) ou um domínio inventado. O que for de exemplo e cair numa regra vai para
faxina_permitidos.txt."""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import unicodedata
from dataclasses import dataclass

RAIZ = os.path.dirname(os.path.abspath(__file__))
PERMITIDOS = "faxina_permitidos.txt"
PRIVADO = "faxina_privado.txt"
TAMANHO_MAXIMO = 5 * 1024 * 1024  # Arquivos de texto maiores que isso não são lidos (só o nome conta)

SEGREDO, SEU_DADO, CONTATO_REAL, CPF, PROIBIDO, LIBERAR, AVISO = ("segredo", "seu dado", "contato real", "CPF", "arquivo proibido",
                                                                 "arquivo para liberar", "aviso")
BLOQUEIAM = (SEGREDO, SEU_DADO, CONTATO_REAL, CPF, PROIBIDO, LIBERAR)

CHAVES_CONHECIDAS = (
    ("chave do Google", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("chave da Anthropic", re.compile(r"sk-ant-[0-9A-Za-z_\-]{20,}")),
    ("token de bot do Telegram", re.compile(r"(?<![\w:])\d{8,10}:[A-Za-z0-9_\-]{35}(?![\w\-])")),
    ("segredo OAuth do Google", re.compile(r"GOCSPX-[0-9A-Za-z_\-]{20,}")),
    ("chave privada", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
)
CAMPO_SECRETO = re.compile(r"api_key|token|secret|senha|password", re.I)
COFRE_DAS_CONFIGURACOES = "AutoCandidato Configuracoes"  # O mesmo de config_manager.SERVICO_NO_COFRE (5.0.25)

# Telefones brasileiros: formatado com DDD, internacional, celular só com dígitos e celular sem DDD com hífen
TELEFONES = (
    re.compile(r"(?<![\w])(?:\+?55\s?)?\(([1-9]\d)\)\s?(9?\d{4})[\s.-]?(\d{4})(?!\d)"),
    re.compile(r"(?<![\w+])\+?55[\s.-]([1-9]\d)[\s.-](9?\d{4})[\s.-]?(\d{4})(?!\d)"),
    re.compile(r"(?<![\w.])(?:55)?([1-9]\d)(9\d{4})(\d{4})(?![\w])"),
    re.compile(r"(?<![\w(.-])(9\d{4})-(\d{4})(?![\w-])"),
    re.compile(r"(?<![\w])([1-9]\d)\s(9)\s(\d{4})\s(\d{4})(?![\w])"),  # '61 9 9999 0000', como muita gente escreve
)
DEZ_DIGITOS = re.compile(r"(?<![\w.])([1-9]\d)(\d{8})(?![\w])")  # Celular sem o 9 da frente: sozinho é ambíguo, só vale com um número conhecido
DDDS = {11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 24, 27, 28, 31, 32, 33, 34, 35, 37, 38, 41, 42, 43, 44, 45, 46, 47, 48, 49, 51, 53, 54, 55,
        61, 62, 63, 64, 65, 66, 67, 68, 69, 71, 73, 74, 75, 77, 79, 81, 82, 83, 84, 85, 86, 87, 88, 89, 91, 92, 93, 94, 95, 96, 97, 98, 99}
EMAIL = re.compile(r"(?<![\w.%+-])[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
DOMINIOS_DE_EXEMPLO = re.compile(r"(?:^|\.)(?:example\.(?:com|org|net)|exemplo\.com(?:\.br)?|empresa-exemplo\.com\.br|localhost)$|\.(?:test|invalid|example|localhost)$", re.I)
JID_DO_WHATSAPP = re.compile(r"@(?:c|g|s)\.(?:us|whatsapp\.net)$", re.I)
CPF_FORMATADO = re.compile(r"(?<![\d.])(\d{3})\.(\d{3})\.(\d{3})-(\d{2})(?![\d])")
CPF_SEM_PONTOS = re.compile(r"(?<![\w])(\d{11})(?![\w])")
CAMINHO_DO_SEU_PC = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+([^\\/\s\"']+)", re.I)

PASTAS_PROIBIDAS = ("whatsapp-profile", "linkedin-profile", "facebook-profile", "backups", "agenda", "_backup_versoes", "_backup_original", "registro_envios",
                    "curriculos_por_vaga", "pacotes_entrevista", "diagnosticos", ".venv", ".venv2", "venv")
ARQUIVOS_PROIBIDOS = ("config.json", "profiles.json", "blocked_emails.json", "email_templates.json", PRIVADO, "log_envios.csv*",
                      "log_emails_enviados.txt", "*.db", "*.db-wal", "*.db-shm", "*.sqlite", "*.sqlite3", "*.bak", "*.log", "*.log.1", "*.corrompido")
PARA_LIBERAR = ("*.png", "*.jpg", "*.jpeg", "*.gif", "*.webp", "*.bmp", "*.pdf", "*.doc", "*.docx", "*.xls", "*.xlsx", "*.odt", "*.zip", "*.7z", "*.rar")


@dataclass
class Achado:
    caminho: str
    linha: int
    tipo: str
    valor: str  # Já mascarado
    detalhe: str = ""

    def __str__(self):
        onde = f"{self.caminho}:{self.linha}" if self.linha else self.caminho
        return f"{onde}  [{self.tipo}] {self.valor}" + (f" ({self.detalhe})" if self.detalhe else "")


# --- Valores ---
def mascarar(valor):
    """Mostra só o bastante para você achar o item: 'f***@gmail.com', '(61) 9****-**32', 'F*** S*** A***'."""
    valor = str(valor)
    if "@" in valor:
        local, dominio = valor.split("@", 1)
        return f"{local[:1]}***@{dominio}"
    digitos = re.sub(r"\D", "", valor)
    if len(digitos) >= 8 and len(digitos) >= len(valor) * 0.6:
        return re.sub(r"\d", "*", valor[:-2]) + valor[-2:]
    if len(valor) > 12 and " " not in valor:
        return valor[:4] + "*" * 8
    return " ".join(p[:1] + "***" for p in valor.split()) or "***"

def _normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", sem_acento).strip().lower()

def chave_do_telefone(digitos):
    """('61', '92381932'): DDD (ou '' quando o número não tem) e os 8 últimos dígitos. Com ou sem o 9 da frente, é o mesmo celular."""
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) in (10, 11):
        return digitos[:2], digitos[-8:]
    if len(digitos) in (8, 9):
        return "", digitos[-8:]
    return None

def telefone_de_exemplo(digitos):
    """Assinante começando por 0000 ou com no máximo dois dígitos diferentes (9999-9999, 4444-2222): número de exemplo."""
    chave = chave_do_telefone(digitos)
    return not chave or chave[1].startswith("0000") or len(set(chave[1])) <= 2

def telefones_no_texto(texto, finais_sem_9=()):
    """(início, fim, dígitos) de cada telefone do texto, sem repetir trechos. Com finais_sem_9 (8 últimos dígitos de números conhecidos),
    também o celular escrito sem o 9 da frente, só com dígitos."""
    achados, ocupados = [], []
    for padrao in TELEFONES:
        for m in padrao.finditer(texto):
            if any(m.start() < fim and inicio < m.end() for inicio, fim in ocupados):
                continue
            digitos = re.sub(r"\D", "", m.group(0))
            if m.lastindex >= 3 and int(m.group(1)) not in DDDS:
                continue
            ocupados.append((m.start(), m.end()))
            achados.append((m.start(), m.end(), digitos))
    if finais_sem_9:
        for m in DEZ_DIGITOS.finditer(texto):
            if int(m.group(1)) in DDDS and m.group(2) in finais_sem_9 and not any(m.start() < fim and inicio < m.end() for inicio, fim in ocupados):
                ocupados.append((m.start(), m.end()))
                achados.append((m.start(), m.end(), m.group(0)))
    return sorted(achados)

def cpf_valido(digitos):
    if len(digitos) != 11 or len(set(digitos)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(int(d) * peso for d, peso in zip(digitos[:tamanho], range(tamanho + 1, 1, -1)))
        if (soma * 10 % 11) % 10 != int(digitos[tamanho]):
            return False
    return True


# --- Quais arquivos iriam para o GitHub ---
def _git(raiz, *argumentos):
    try:
        resultado = subprocess.run(["git", *argumentos], cwd=raiz, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    return resultado.stdout if resultado.returncode == 0 else None

def e_repositorio(raiz):
    """A pasta é a raiz de um repositório git. Compara a pasta no disco, não o texto do caminho: no Windows a mesma pasta pode ter nome curto
    (RUNNER~1, no GitHub Actions) e o git devolve o nome longo."""
    saida = _git(raiz, "rev-parse", "--show-toplevel")
    try:
        return bool(saida) and os.path.samefile(saida.decode("utf-8", "replace").strip(), raiz)
    except OSError:
        return False

def _regras_do_gitignore(raiz):
    regras = []
    try:
        with open(os.path.join(raiz, ".gitignore"), encoding="utf-8") as arquivo:
            linhas = arquivo.read().splitlines()
    except OSError:
        return regras
    for linha in linhas:
        linha = linha.rstrip()
        if not linha or linha.startswith("#"):
            continue
        negada = linha.startswith("!")
        padrao = linha[1:] if negada else linha
        so_pasta = padrao.endswith("/")
        padrao = padrao.strip("/") if so_pasta else padrao.lstrip("/") if padrao.startswith("/") else padrao
        regras.append((padrao, negada, so_pasta, "/" in padrao))
    return regras

def _ignorado(relativo, regras):
    partes = relativo.split("/")
    ignorado = False
    for padrao, negada, so_pasta, ancorado in regras:
        alvos = ["/".join(partes[:i]) for i in range(1, len(partes))] if so_pasta else ["/".join(partes[:i]) for i in range(1, len(partes) + 1)]
        if ancorado:
            bate = any(fnmatch.fnmatchcase(alvo, padrao) for alvo in alvos)
        else:
            nomes = partes[:-1] if so_pasta else partes
            bate = any(fnmatch.fnmatchcase(nome, padrao) for nome in nomes)
        if bate:
            ignorado = not negada
    return ignorado

def listar_arquivos(raiz):
    """Os arquivos que iriam para o GitHub: os do git (rastreados e novos que não são ignorados) ou, fora de um repositório, os que o
    .gitignore não ignora."""
    if e_repositorio(raiz):
        saida = (_git(raiz, "ls-files", "-z") or b"") + (_git(raiz, "ls-files", "-z", "--others", "--exclude-standard") or b"")
        return sorted({nome for nome in saida.decode("utf-8", "replace").split("\0") if nome})
    regras, arquivos = _regras_do_gitignore(raiz), []
    for pasta, subpastas, nomes in os.walk(raiz):
        relativa = os.path.relpath(pasta, raiz).replace(os.sep, "/")
        relativa = "" if relativa == "." else relativa + "/"
        subpastas[:] = [s for s in subpastas if s != ".git" and not _ignorado(f"{relativa}{s}/x", regras)]
        arquivos += [f"{relativa}{nome}" for nome in nomes if not _ignorado(f"{relativa}{nome}", regras)]
    return sorted(arquivos)


# --- O que é seu, o que é real e o que pode ---
@dataclass
class Referencias:
    segredos: dict  # valor -> de onde veio (nunca impresso)
    seus_dados: dict  # valor normalizado -> (descrição, como foi escrito)
    emails_reais: set
    telefones_reais: set  # (ddd, 8 últimos)
    permitidos: set
    permitidos_por_arquivo: set  # (caminho, valor)
    arquivos_liberados: list  # padrões glob

    @property
    def finais_reais(self):
        return {final for _, final in self.telefones_reais}


def _ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except (OSError, ValueError):
        return {}

def _contatos_do_banco(caminho):
    """E-mails e telefones de recrutadores guardados no banco do app (só leitura)."""
    emails, telefones = set(), set()
    if not os.path.exists(caminho):
        return emails, telefones
    consultas = ("SELECT destinatario FROM candidaturas", "SELECT email FROM vagas_recebidas", "SELECT whatsapp FROM vagas_recebidas",
                 "SELECT valor FROM contatos_candidatura", "SELECT contato FROM possiveis_recrutadores", "SELECT numero FROM possiveis_recrutadores",
                 'SELECT "de" FROM respostas_robo')
    try:
        con = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return emails, telefones
    try:
        for consulta in consultas:
            try:
                valores = [linha[0] for linha in con.execute(consulta) if linha[0]]
            except sqlite3.Error:
                continue  # Tabela de uma versão mais nova do app
            for valor in valores:
                valor = str(valor).strip()
                for m in EMAIL.finditer(valor):
                    emails.add(m.group(0).lower())
                for _, _, digitos in telefones_no_texto(valor.split(":", 1)[-1] if valor.startswith("whatsapp:") else valor):
                    chave = chave_do_telefone(digitos)
                    if chave and not telefone_de_exemplo(digitos):
                        telefones.add(chave)
                digitos = re.sub(r"\D", "", valor) if re.fullmatch(r"(?:whatsapp:)?\+?[\d\s().-]{10,}", valor) else ""
                chave = chave_do_telefone(digitos) if digitos else None
                if chave and not telefone_de_exemplo(digitos):
                    telefones.add(chave)
    finally:
        con.close()
    return emails, telefones

def _cofre_do_windows():
    """O keyring, se existir (no Python do app): desde a 5.0.25 as chaves das Configurações ficam lá. Sem ele (no GitHub Actions), valem
    os formatos conhecidos."""
    try:
        import keyring
        return keyring
    except Exception:
        return None

def carregar_referencias(raiz, com_dados_locais=True, dados=None, cofre=None):
    """O que procurar. dados: a pasta com config.json, profiles.json, candidaturas.db e faxina_privado.txt (padrão: a própria raiz).
    cofre: o cofre do Windows, onde ficam as chaves que o config.json guarda vazias."""
    dados = dados or raiz
    segredos, seus_dados = {}, {}
    emails_reais, telefones_reais = set(), set()
    if com_dados_locais:
        config = _ler_json(os.path.join(dados, "config.json"))
        exemplo = _ler_json(os.path.join(raiz, "config.example.json"))
        publicos = {str(v).strip() for v in exemplo.values()} if isinstance(exemplo, dict) else set()  # Ex.: a chave de demonstração do OCR.space
        for chave, valor in config.items() if isinstance(config, dict) else ():
            if isinstance(valor, str) and len(valor.strip()) >= 8 and CAMPO_SECRETO.search(chave) and valor.strip() not in publicos:
                segredos[valor.strip()] = f"config.json ({chave})"
        for chave in config if cofre and isinstance(config, dict) else ():
            if CAMPO_SECRETO.search(chave):
                try:
                    valor = (cofre.get_password(COFRE_DAS_CONFIGURACOES, chave) or "").strip()
                except Exception:
                    continue
                if len(valor) >= 8 and valor not in publicos:
                    segredos[valor] = f"cofre do Windows ({chave})"
        perfis = _ler_json(os.path.join(dados, "profiles.json"))
        for perfil in perfis.values() if isinstance(perfis, dict) else ():
            if not isinstance(perfil, dict):
                continue
            for chave, valor in perfil.items():
                if not isinstance(valor, str) or not valor.strip():
                    continue
                if CAMPO_SECRETO.search(chave) and len(valor.strip()) >= 6:
                    segredos[valor.strip()] = f"profiles.json ({chave})"
                elif chave in ("email_usuario", "seu_nome_completo") and len(valor.split()) >= (1 if "@" in valor else 2):
                    seus_dados[_normalizar(valor)] = ("seu e-mail" if "@" in valor else "seu nome completo", valor.strip())
        try:
            with open(os.path.join(dados, PRIVADO), encoding="utf-8") as arquivo:
                for linha in arquivo.read().splitlines():
                    if linha.strip() and not linha.startswith("#") and len(linha.strip()) >= 3:
                        seus_dados[_normalizar(linha)] = (f"da lista {PRIVADO}", linha.strip())
        except OSError:
            pass
        emails_reais, telefones_reais = _contatos_do_banco(os.path.join(dados, "candidaturas.db"))
        emails_reais -= {v for v in seus_dados if "@" in v}  # O seu e-mail aparece como "seu dado"
    permitidos, por_arquivo, liberados = set(), set(), []
    try:
        with open(os.path.join(raiz, PERMITIDOS), encoding="utf-8") as arquivo:
            linhas = arquivo.read().splitlines()
    except OSError:
        linhas = []
    for linha in linhas:
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        if linha.startswith("arquivo "):
            liberados.append(linha[len("arquivo "):].strip())
        elif "::" in linha:
            caminho, valor = linha.split("::", 1)
            por_arquivo.add((caminho.strip(), _normalizar(valor)))
        else:
            permitidos.add(_normalizar(linha))
    return Referencias(segredos, seus_dados, emails_reais, telefones_reais, permitidos, por_arquivo, liberados)


# --- Verificação ---
def _regra_do_arquivo(relativo, refs):
    partes = relativo.split("/")
    nome = partes[-1].lower()
    if any(p.lower() in PASTAS_PROIBIDAS for p in partes[:-1]):
        return PROIBIDO, "pasta com dados do app no seu PC"
    if any(fnmatch.fnmatchcase(nome, padrao) for padrao in ARQUIVOS_PROIBIDOS):
        return PROIBIDO, "dados ou configurações do seu PC"
    if any(fnmatch.fnmatchcase(nome, padrao) for padrao in PARA_LIBERAR) and not any(fnmatch.fnmatchcase(relativo, p) for p in refs.arquivos_liberados):
        return LIBERAR, f"confira se não tem dado pessoal e libere em {PERMITIDOS} com 'arquivo {relativo}'"
    return None

def _permitido(relativo, valor, refs):
    normalizado = _normalizar(valor)
    return normalizado in refs.permitidos or (relativo, normalizado) in refs.permitidos_por_arquivo

def verificar_texto(relativo, texto, refs):
    achados = []
    nos_testes = relativo.startswith("tests/")
    linhas = texto.splitlines()
    normalizadas = None
    for numero, linha in enumerate(linhas, 1):
        for valor, origem in refs.segredos.items():
            if valor in linha:
                achados.append(Achado(relativo, numero, SEGREDO, mascarar(valor), origem))
        for descricao, padrao in CHAVES_CONHECIDAS:
            for m in padrao.finditer(linha):
                if m.group(0) not in refs.segredos and not _permitido(relativo, m.group(0), refs):
                    achados.append(Achado(relativo, numero, SEGREDO, mascarar(m.group(0)), descricao))
        for m in EMAIL.finditer(linha):
            endereco, dominio = m.group(0), m.group(1)
            if JID_DO_WHATSAPP.search(endereco) or _permitido(relativo, endereco, refs) or _normalizar(endereco) in refs.seus_dados:
                continue  # O seu e-mail aparece como "seu dado", logo abaixo
            if endereco.lower() in refs.emails_reais:
                achados.append(Achado(relativo, numero, CONTATO_REAL, mascarar(endereco), "e-mail de recrutador do seu banco"))
            elif not nos_testes and not DOMINIOS_DE_EXEMPLO.search(dominio):
                achados.append(Achado(relativo, numero, AVISO, mascarar(endereco), "e-mail com cara de real: confira se é exemplo"))
        for inicio, fim, digitos in telefones_no_texto(linha, refs.finais_reais):
            trecho = linha[inicio:fim]
            chave = chave_do_telefone(digitos)
            if not chave or _permitido(relativo, trecho, refs):
                continue
            real = chave in refs.telefones_reais or (not chave[0] and any(c[1] == chave[1] for c in refs.telefones_reais))
            if real:
                achados.append(Achado(relativo, numero, CONTATO_REAL, mascarar(trecho), "telefone de recrutador do seu banco"))
            elif not nos_testes and not telefone_de_exemplo(digitos):
                achados.append(Achado(relativo, numero, AVISO, mascarar(trecho), "telefone com cara de real: confira se é exemplo"))
        for m in CPF_FORMATADO.finditer(linha):
            if cpf_valido("".join(m.groups())) and not _permitido(relativo, m.group(0), refs):
                achados.append(Achado(relativo, numero, CPF, mascarar(m.group(0))))
        for m in CPF_SEM_PONTOS.finditer(linha):
            digitos = m.group(1)
            celular = int(digitos[:2]) in DDDS and digitos[2] == "9"
            if not celular and cpf_valido(digitos) and not _permitido(relativo, digitos, refs):
                achados.append(Achado(relativo, numero, CPF, mascarar(digitos)))
        for m in CAMINHO_DO_SEU_PC.finditer(linha):
            if m.group(1).lower() not in ("public", "default", "usuario", "voce", "seu_usuario", "<usuario>", "%username%"):
                achados.append(Achado(relativo, numero, AVISO, f"...\\Users\\{m.group(1)[:1]}***", "caminho do seu PC"))
    if refs.seus_dados:
        normalizadas = [_normalizar(l) for l in linhas]
        for numero, linha in enumerate(normalizadas, 1):
            for valor, (descricao, original) in refs.seus_dados.items():
                if re.search(r"(?<![a-z0-9])" + re.escape(valor) + r"(?![a-z0-9])", linha) and not _permitido(relativo, valor, refs):
                    achados.append(Achado(relativo, numero, SEU_DADO, mascarar(original), descricao))
    return achados

def verificar(raiz=RAIZ, arquivos=None, com_dados_locais=True, dados=None, cofre=None):
    """Tudo o que iria para o GitHub e não pode ir (e os avisos). Retorna a lista de Achado."""
    refs = carregar_referencias(raiz, com_dados_locais, dados, cofre)
    achados = []
    for relativo in arquivos if arquivos is not None else listar_arquivos(raiz):
        if relativo in (PERMITIDOS,):
            continue
        regra = _regra_do_arquivo(relativo, refs)
        if regra:
            achados.append(Achado(relativo, 0, regra[0], os.path.basename(relativo), regra[1]))
            if regra[0] == PROIBIDO:
                continue
        caminho = os.path.join(raiz, relativo)
        try:
            if os.path.getsize(caminho) > TAMANHO_MAXIMO:
                continue
            with open(caminho, "rb") as arquivo:
                conteudo = arquivo.read()
        except OSError:
            continue
        if b"\0" in conteudo[:8192]:
            continue  # Binário: vale a regra do nome
        achados += verificar_texto(relativo, conteudo.decode("utf-8", "replace"), refs)
    return achados


# --- Anonimizar os testes ---
def _novos_digitos(digitos, chave, mapa):
    """Os mesmos dígitos, com os 8 últimos trocados pelo exemplo da chave (DDD, 55 e o 9 da frente ficam)."""
    return digitos[:-8] + mapa[chave[1]]

def mapa_de_exemplos(chaves, ja_usados=()):
    """8 últimos dígitos de verdade -> '0000NNNN', sempre o mesmo para o mesmo número e sem repetir entre números diferentes."""
    usados, mapa = set(ja_usados), {}
    for final in sorted(set(chaves)):
        candidato = int(hashlib.sha256(final.encode("ascii")).hexdigest(), 16) % 9999 + 1
        while f"0000{candidato:04d}" in usados:
            candidato = candidato % 9999 + 1
        mapa[final] = f"0000{candidato:04d}"
        usados.add(mapa[final])
    return mapa

def email_de_exemplo(endereco, usados):
    """O e-mail real vira 'contatoNNN@' com o mesmo domínio (a regra do domínio, como Gmail ou empresa, continua valendo)."""
    dominio = endereco.split("@", 1)[1]
    numero = int(hashlib.sha256(endereco.lower().encode("utf-8")).hexdigest(), 16) % 900 + 100
    while f"contato{numero}@{dominio}".lower() in usados:
        numero = numero % 999 + 1
    novo = f"contato{numero}@{dominio}"
    usados.add(novo.lower())
    return novo

def anonimizar(raiz=RAIZ, pastas=("tests",), simular=False, dados=None):
    """Troca os telefones dos arquivos de texto das pastas (ou arquivos) por números de exemplo, mantendo o formato: '(DD) 9XXXX-XXXX'
    vira '(DD) 90000-NNNN'. O mesmo número vira sempre o mesmo exemplo (com ou sem o 9 da frente), então os testes continuam batendo.
    E-mails de recrutadores do seu banco viram 'contatoNNN@' com o mesmo domínio. Rodar de novo não muda nada. Retorna {caminho: trocas}."""
    alvos = [p.strip("/") for p in pastas]
    arquivos = [r for r in listar_arquivos(raiz) if any(r == p or r.startswith(p + "/") for p in alvos)]
    refs = carregar_referencias(raiz, dados=dados)
    reais, finais_reais = refs.emails_reais, refs.finais_reais
    trocas_de_email, usados = {}, set()
    textos, finais, ja_exemplo = {}, [], set()
    for relativo in arquivos:
        try:
            with open(os.path.join(raiz, relativo), "rb") as arquivo:
                conteudo = arquivo.read()
        except OSError:
            continue
        if b"\0" in conteudo[:8192] or len(conteudo) > TAMANHO_MAXIMO:
            continue
        texto = conteudo.decode("utf-8")
        textos[relativo] = texto
        for m in EMAIL.finditer(texto):
            if m.group(0).lower() in reais and m.group(0).lower() not in trocas_de_email:
                trocas_de_email[m.group(0).lower()] = email_de_exemplo(m.group(0), usados)
        for _, _, digitos in telefones_no_texto(texto, finais_reais):
            chave = chave_do_telefone(digitos)
            if chave:
                (ja_exemplo.add(chave[1]) if telefone_de_exemplo(digitos) else finais.append(chave[1]))
    mapa = mapa_de_exemplos(finais, ja_exemplo)
    trocas = {}
    for relativo, texto in textos.items():
        partes, posicao, vezes = [], 0, 0
        for inicio, fim, digitos in telefones_no_texto(texto, set(mapa)):
            chave = chave_do_telefone(digitos)
            if not chave or telefone_de_exemplo(digitos) or chave[1] not in mapa:
                continue
            novos = iter(_novos_digitos(digitos, chave, mapa))
            trecho = "".join(next(novos) if c.isdigit() else c for c in texto[inicio:fim])
            partes += [texto[posicao:inicio], trecho]
            posicao, vezes = fim, vezes + 1
        novo = "".join(partes) + texto[posicao:]
        if trocas_de_email:
            vezes += sum(1 for m in EMAIL.finditer(novo) if m.group(0).lower() in trocas_de_email)
            novo = EMAIL.sub(lambda m: trocas_de_email.get(m.group(0).lower(), m.group(0)), novo)
        if vezes:
            trocas[relativo] = vezes
            if not simular:
                with open(os.path.join(raiz, relativo), "w", encoding="utf-8", newline="") as arquivo:
                    arquivo.write(novo)
    return trocas


# --- Histórico do git ---
def verificar_historico(raiz=RAIZ, dados=None, cofre=None):
    """O que já foi publicado: procura nas linhas acrescentadas de todos os commits. Retorna (é repositório, achados)."""
    if not e_repositorio(raiz):
        return False, []
    saida = _git(raiz, "log", "-p", "--all", "--no-color", "--format=commit %H") or b""
    refs = carregar_referencias(raiz, dados=dados, cofre=cofre)
    achados, commit, arquivo = [], "", ""
    for linha in saida.decode("utf-8", "replace").splitlines():
        if linha.startswith("commit "):
            commit = linha.split()[1][:10]
        elif linha.startswith("+++ b/"):
            arquivo = linha[6:]
        elif linha.startswith("+") and not linha.startswith("+++"):
            for achado in verificar_texto(arquivo, linha[1:], refs):
                if achado.tipo in BLOQUEIAM:
                    achado.detalhe = f"{achado.detalhe}; commit {commit}".strip("; ")
                    achados.append(achado)
    return True, achados

COMO_LIMPAR = """Se algo já foi publicado, apagar o arquivo não basta: ele continua no histórico.
  1. Troque na hora as chaves e senhas que apareceram (Google AI Studio, Anthropic, @BotFather, senha de app do Gmail).
  2. Limpe o histórico com o git filter-repo (pip install git-filter-repo):
       git filter-repo --replace-text substituicoes.txt     (uma linha por texto: valor==>***)
       git filter-repo --invert-paths --path candidaturas.db   (para tirar um arquivo inteiro)
  3. Envie de novo com git push --force e peça ao GitHub para limpar o cache, se o repositório for público."""


# --- Linha de comando ---
def _resumo(achados, mostrar_tudo=False):
    linhas = []
    por_tipo = {}
    for achado in achados:
        por_tipo.setdefault(achado.tipo, []).append(achado)
    for tipo in BLOQUEIAM + (AVISO,):
        lista = por_tipo.get(tipo, [])
        if not lista:
            continue
        linhas.append(f"\n{tipo.upper()} ({len(lista)})")
        for achado in lista if mostrar_tudo else lista[:25]:
            linhas.append(f"  {achado}")
        if len(lista) > 25 and not mostrar_tudo:
            linhas.append(f"  ... e mais {len(lista) - 25} (use --tudo)")
    return "\n".join(linhas)

def main(argv=None):
    parser = argparse.ArgumentParser(description="Faxina antes do GitHub: nenhum dado pessoal nem segredo no repositório.")
    modo = parser.add_mutually_exclusive_group(required=True)
    modo.add_argument("--verificar", action="store_true", help="lista o que não pode ir para o GitHub")
    modo.add_argument("--anonimizar", action="store_true", help="troca os telefones dos testes por números de exemplo")
    modo.add_argument("--historico", action="store_true", help="procura no histórico do git o que já foi publicado")
    parser.add_argument("--simular", action="store_true", help="com --anonimizar: só mostra o que mudaria")
    parser.add_argument("--tudo", action="store_true", help="mostra todos os itens, não só os 25 primeiros de cada tipo")
    parser.add_argument("--onde", nargs="+", default=["tests"], help="com --anonimizar: pastas ou arquivos (padrão: tests)")
    parser.add_argument("--pasta", default=RAIZ, help=argparse.SUPPRESS)
    parser.add_argument("--dados", default=None, help=argparse.SUPPRESS)  # Onde estão o banco e as configurações (padrão: a pasta)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.anonimizar:
        trocas = anonimizar(args.pasta, args.onde, simular=args.simular, dados=args.dados)
        for caminho, vezes in sorted(trocas.items()):
            print(f"  {caminho}: {vezes} contato(s)")
        print(f"{'Mudariam' if args.simular else 'Trocados'} {sum(trocas.values())} contato(s) em {len(trocas)} arquivo(s)." if trocas
              else "Nenhum telefone com cara de real nem e-mail de recrutador do seu banco.")
        return 0
    if args.historico:
        repositorio, achados = verificar_historico(args.pasta, args.dados, _cofre_do_windows())
        if not repositorio:
            print("Esta pasta ainda não é um repositório git: nada foi publicado daqui.")
            return 0
        if not achados:
            print("Nada de dado pessoal nem segredo no histórico do git.")
            return 0
        print(_resumo(achados, args.tudo))
        print("\n" + COMO_LIMPAR)
        return 1
    achados = verificar(args.pasta, dados=args.dados, cofre=_cofre_do_windows())
    bloqueiam = [a for a in achados if a.tipo in BLOQUEIAM]
    if achados:
        print(_resumo(achados, args.tudo))
    if bloqueiam:
        print(f"\n{len(bloqueiam)} item(ns) não podem ir para o GitHub. Resolva (ou libere o que for exemplo em {PERMITIDOS}) e rode de novo.")
        return 1
    print("\nTudo certo: nada de dado pessoal nem segredo no que iria para o GitHub." + (" Veja os avisos acima." if achados else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
