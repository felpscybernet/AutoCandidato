"""Verificação do sistema: componentes instalados, bloqueios do Windows, Chrome, Tesseract, IA e perfis."""
import importlib
import os
import re
import sys

from .utils import print_log, remover_acentos, REGEX_EMAIL

OK, AVISO, ERRO = "ok", "aviso", "erro"

# Filtros da página de logs: o que cada um procura na linha (sem acentos e em minúsculas)
FILTROS_DE_LOG = {"Tudo": "", "Erros": r"erro|falha|traceback|exception|⛔|nao foi possivel",
                  "Avisos": r"⚠|aviso|pausad|dica",
                  "WhatsApp": r"whatsapp|vaga '|rainha", "E-mail": r"e-mail|enviando para|caixa de entrada|smtp|imap|gmail|log de envio",
                  "IA": r"gemini|claude|\bia\b|compatibilidade"}
_SEGREDOS = (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), re.compile(r"sk-ant-[0-9A-Za-z_-]+"), re.compile(r"\b\d{8,12}:[0-9A-Za-z_-]{30,}\b"),
             re.compile(r"(?i)\b(?:senha|password|api[_ ]?key|token|client_secret|refresh_token)\s*[:=]\s*\S+"))
_TELEFONE = re.compile(r"(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?[\s-]?9?\s?\d{4}[\s-]?\d{4}(?!\d)")

# (módulo a importar, para que serve, obrigatório?)
COMPONENTES = [
    ("customtkinter", "Interface (CustomTkinter)", True),
    ("requests", "Conexão com a internet (requests)", True),
    ("yagmail", "Envio de e-mails (yagmail)", True),
    ("lxml.etree", "Formatação dos e-mails (lxml)", True),
    ("PIL._imaging", "Leitura de imagens (Pillow)", True),
    ("pypdf", "Leitura do currículo em PDF (pypdf)", True),
    ("keyring", "Cofre de senhas do Windows (keyring)", False),
    ("selenium", "Monitoramento do WhatsApp (Selenium)", False),
    ("pytesseract", "OCR local (pytesseract)", False),
    ("anthropic", "API do Claude (anthropic)", False),
]
CAMINHOS_CHROME = (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                   r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                   os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"))


def _bloqueado_pelo_windows(erro):
    texto = str(erro).lower()
    return any(p in texto for p in ("dll load failed", "policy", "política", "bloque", "application control", "controle de aplicativo"))

def verificar_componente(modulo, descricao, obrigatorio):
    try:
        importlib.import_module(modulo)
        return OK, descricao, "funcionando"
    except Exception as e:  # ImportError ou OSError (DLL bloqueada)
        nivel = ERRO if obrigatorio else AVISO
        if _bloqueado_pelo_windows(e):
            return nivel, descricao, ("o Windows (Controle Inteligente de Aplicativos) bloqueou um arquivo deste componente. "
                                      f"Reinstale-o com '{_pip()} install --force-reinstall -r requirements.txt' ou "
                                      "veja 'Segurança do Windows > Controle de aplicativos e do navegador'.")
        return nivel, descricao, f"não instalado ou com erro ({e.__class__.__name__}). Rode '{_pip()} install -r requirements.txt'."

def _pip():
    """O pip do Python que está rodando o app (a pasta do ambiente mudou de .venv para .venv2 em 28/11/2026)."""
    return os.path.join(os.path.dirname(sys.executable), "pip")

def estado_controle_inteligente():
    """Estado do Controle Inteligente de Aplicativos (Smart App Control) do Windows 11: 'ligado', 'avaliacao', 'desligado' ou None."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\CI\Policy") as chave:
            valor, _ = winreg.QueryValueEx(chave, "VerifiedAndReputablePolicyState")
        return {0: "desligado", 1: "ligado", 2: "avaliacao"}.get(valor)
    except OSError:
        return None

def verificar_sistema():
    """Lista de (nível, item, detalhe). Só lê informações: não altera nada no computador."""
    import modules.config_manager as config_mgr
    import modules.profile_manager as profile_mgr

    resultados = [verificar_componente(*componente) for componente in COMPONENTES]
    cfg = config_mgr.get_config()

    estado = estado_controle_inteligente()
    if estado == "ligado":
        resultados.append((AVISO, "Controle Inteligente de Aplicativos do Windows",
                           "ligado: o Windows pode bloquear componentes novos de pacotes Python (o app avisa aqui quando isso acontece)."))
    elif estado:
        resultados.append((OK, "Controle Inteligente de Aplicativos do Windows", estado))

    try:
        import modules.ia_cliente as ia
        provedor, configurada = ia.provedor(), ia.ia_configurada()
    except ImportError:
        import modules.gemini_api as gemini
        provedor, configurada = "Gemini", gemini.gemini_configurado()
    resultados.append((OK, "Inteligência Artificial", f"{provedor} configurado") if configurada else
                      (AVISO, "Inteligência Artificial", f"{provedor} sem chave de API: análise de vagas, notas e cartas ficam limitadas."))

    chrome = cfg.get("chrome_binary_path")
    tem_chrome = (chrome and os.path.exists(chrome)) or any(os.path.exists(c) for c in CAMINHOS_CHROME)
    resultados.append((OK, "Google Chrome (WhatsApp)", "instalado") if tem_chrome else
                      (AVISO, "Google Chrome (WhatsApp)", "não encontrado: o monitoramento do WhatsApp precisa do Chrome."))

    tesseract = cfg.get("tesseract_cmd_path")
    resultados.append((OK, "Tesseract OCR", "instalado") if tesseract and os.path.exists(tesseract) else
                      (AVISO, "Tesseract OCR", "não instalado: a aba 'Arquivo / OCR' usa a IA para ler as imagens."))

    for nome, dados in sorted(profile_mgr.get_profiles_data().items()):
        problemas = problemas_do_perfil(nome, dados)
        resultados.append((AVISO, f"Perfil '{nome}'", "; ".join(problemas) + ". Corrija na página Perfis.") if problemas else
                          (OK, f"Perfil '{nome}'", "pronto para enviar"))

    conversa = (cfg.get("nome_grupo_vagas") or "").strip()
    if conversa and conversa != "NOME DO GRUPO WHATSAPP":
        resultados.append((OK, "WhatsApp", f"conversa monitorada: '{conversa}' (modo {cfg.get('whatsapp_modo', 'Confirmar')})"))
    else:
        resultados.append((AVISO, "WhatsApp", "nenhuma conversa configurada para o envio automático."))
    return resultados

def problemas_do_perfil(nome, dados):
    """O que impede o perfil de mandar currículo: e-mail inválido, sem senha de app nem login do Google, currículo que não existe."""
    import modules.profile_manager as profile_mgr
    import modules.gmail_oauth as gmail_oauth
    problemas = []
    if not re.fullmatch(REGEX_EMAIL, dados.get("email_usuario", "") or ""):
        problemas.append("e-mail do remetente inválido")
    if not (profile_mgr.obter_senha_perfil(nome, dados) or gmail_oauth.conectado(dados.get("email_usuario"))):
        problemas.append("sem senha de app nem login do Google")
    curriculo = dados.get("curriculo_path", "")
    if not (curriculo and os.path.exists(curriculo)):
        problemas.append(f"currículo não encontrado ('{curriculo}')")
    return problemas

def mascarar(texto):
    """Esconde chaves, e-mails e telefones: o que sai daqui pode ser colado numa conversa ou num chamado."""
    for segredo in _SEGREDOS:
        texto = segredo.sub("[segredo]", texto)
    return _TELEFONE.sub("[telefone]", re.sub(REGEX_EMAIL, "[e-mail]", texto))

def nivel_da_linha(linha):
    normalizada = remover_acentos(linha).lower()
    if re.search(FILTROS_DE_LOG["Erros"], normalizada):
        return ERRO
    return AVISO if re.search(FILTROS_DE_LOG["Avisos"], normalizada) else OK

def ler_log(caminho, limite=500, filtro="Tudo", busca=""):
    """As últimas linhas do log que passam pelo filtro e pela busca. Lê só o fim do arquivo, mesmo que ele seja grande."""
    try:
        with open(caminho, "rb") as arquivo:
            arquivo.seek(0, os.SEEK_END)
            arquivo.seek(max(0, arquivo.tell() - 2_000_000))
            linhas = arquivo.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []
    padrao = FILTROS_DE_LOG.get(filtro, "")
    busca = remover_acentos(busca or "").lower().strip()
    escolhidas = []
    for linha in linhas:
        normalizada = remover_acentos(linha).lower()
        if linha.strip() and (not padrao or re.search(padrao, normalizada)) and busca in normalizada:
            escolhidas.append(linha)
    return escolhidas[-limite:]

def relatorio_para_copiar(caminho_log, versao=""):
    """Relatório para colar numa conversa quando algo der errado: sem senhas, chaves, e-mails ou telefones."""
    import platform
    import modules.whatsapp_seguranca as seguranca
    simbolos = {OK: "OK", AVISO: "ATENÇÃO", ERRO: "ERRO"}
    linhas = [f"AutoCandidato {versao}: relatório de diagnóstico", f"Python {sys.version.split()[0]}, {platform.platform()}", "",
              "Verificação do sistema:"]
    linhas += [f"- {simbolos[nivel]}: {item}: {detalhe}" for nivel, item, detalhe in verificar_sistema()]
    linhas += ["", f"Proteção do WhatsApp: {seguranca.resumo()[0]}", "", "Últimos erros do log:"]
    linhas += ler_log(caminho_log, 25, "Erros") or ["(nenhum)"]
    return mascarar("\n".join(linhas))

def registrar_problemas_no_log():
    """Roda na abertura do app: só escreve no log o que precisa de atenção."""
    try:
        for nivel, item, detalhe in verificar_sistema():
            if nivel != OK:
                print_log(f"{'⚠' if nivel == AVISO else '✖'} {item}: {detalhe}")
    except Exception as e:
        print_log(f"Não foi possível verificar o sistema: {e}")


# --- Conferência do executável gerado (scripts/gerar_instalador.py) ---
# Partes que o executável só carrega quando precisa: sem elas o programa abre, mas o WhatsApp ou o ícone ao lado do relógio quebram depois
EXTRAS_DO_EXECUTAVEL = [
    ("selenium.webdriver", "Selenium com os seus scripts (getAttribute.js, isDisplayed.js)", True),
    ("pystray._win32", "Ícone ao lado do relógio (pystray)", True),
]


def _funcoes_que_faltam():
    """As funções do celular e os bancos do Simulado de certificação que não carregam. Só são importados pelo nome: o PyInstaller não os acha sozinho."""
    try:
        nomes = [*importlib.import_module("modules.celular_telas").ADAPTADORES,
                 *(f"cert_{i}" for i in importlib.import_module("modules.simulado_certificacao").ORDEM)]
    except Exception as e:  # Sem a lista não dá para conferir nada: o pacote também não serve
        return [f"a lista ({e.__class__.__name__})"]
    return [n for n in nomes if verificar_componente(f"modules.{n}", n, True)[0] != OK]


def conferir_pacotes(caminho):
    """Para o executável gerado (--conferir-pacotes): cada componente carrega, o cofre de senhas é o do Windows e o Selenium Manager (que
    baixa o driver do Chrome) veio junto. Grava o resultado em `caminho`, porque o .exe não tem console, e devolve 0 se tudo o que é
    obrigatório funcionou, 1 se não."""
    linhas = [verificar_componente(*componente) for componente in COMPONENTES + EXTRAS_DO_EXECUTAVEL]
    faltam = _funcoes_que_faltam()
    linhas.append((ERRO if faltam else OK, "funções do celular e bancos do simulado", f"não carregam: {', '.join(faltam[:5])}" if faltam else "todos presentes"))
    try:
        import keyring
        cofre = type(keyring.get_keyring()).__name__
    except Exception as e:  # Sem cofre, a senha do e-mail não teria onde ficar guardada
        cofre = f"sem cofre ({e.__class__.__name__})"
    linhas.append((OK if cofre == "WinVaultKeyring" else ERRO, "cofre de senhas", cofre))
    try:
        import selenium
        gerenciador = os.path.join(os.path.dirname(selenium.__file__), "webdriver", "common", "windows", "selenium-manager.exe")
        tem_gerenciador = os.path.isfile(gerenciador)
    except Exception:
        tem_gerenciador = False
    linhas.append((OK if tem_gerenciador else ERRO, "selenium-manager.exe", "presente" if tem_gerenciador else "faltando"))
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write("".join(f"{nivel}\t{item}\t{detalhe}\n" for nivel, item, detalhe in linhas))
    return 1 if any(nivel == ERRO for nivel, _, _ in linhas) else 0
