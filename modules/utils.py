"""Utilitários do app: fila de mensagens para a interface, log, JSON atômico e extração de e-mails e telefones."""
import csv
import json
import os
import queue
import re
import stat
import sys
import tempfile
import threading
import unicodedata
from datetime import datetime
from tkinter import messagebox, TclError, END

APP_VERSAO = ""  # O main_app preenche ao abrir; a página do celular mostra

# Referências da GUI (configuradas ao iniciar a aplicação)
_log_text_widget_ref = None
_root_ref = None
_log_pendente = []  # Mensagens geradas antes de o widget de log existir

# Fila de tarefas que precisam rodar na thread principal (Tkinter NÃO é thread-safe)
_fila_ui = queue.Queue()
_lock_log_envios = threading.Lock()

REGEX_EMAIL = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
LOG_COLUNAS = ["data_hora", "destinatario", "assunto", "modelo", "status", "detalhe", "perfil"]
FORMATO_DATA_LOG = "%Y-%m-%d %H:%M:%S"


# --- Integração segura entre threads e Tkinter ---
def iniciar_fila_ui(root):
    """Inicia o processamento periódico da fila de tarefas da interface."""
    global _root_ref
    _root_ref = root
    _processar_fila_ui()

def _processar_fila_ui():
    try:
        while True:
            func, args, kwargs, evento, resultado = _fila_ui.get_nowait()
            try:
                resultado["valor"] = func(*args, **kwargs)
            except Exception as e:
                resultado["erro"] = e
                print(f"Erro ao executar tarefa na interface: {e}")
            finally:
                if evento:
                    evento.set()
    except queue.Empty:
        pass
    if _root_ref is not None:
        try:
            _root_ref.after(50, _processar_fila_ui)
        except TclError:
            pass  # Janela já foi fechada

def _na_thread_principal():
    return threading.current_thread() is threading.main_thread()

def na_ui(func, *args, **kwargs):
    """Agenda func para rodar na thread da interface, sem esperar o resultado."""
    if _na_thread_principal() or _root_ref is None:
        return func(*args, **kwargs)
    _fila_ui.put((func, args, kwargs, None, {}))

def na_ui_e_esperar(func, *args, **kwargs):
    """Executa func na thread da interface e espera o resultado (útil para diálogos)."""
    if _na_thread_principal() or _root_ref is None:
        return func(*args, **kwargs)
    evento, resultado = threading.Event(), {}
    _fila_ui.put((func, args, kwargs, evento, resultado))
    evento.wait()
    if "erro" in resultado:
        raise resultado["erro"]
    return resultado.get("valor")

def msg_info(titulo, mensagem):
    return na_ui_e_esperar(messagebox.showinfo, titulo, mensagem)

def msg_aviso(titulo, mensagem):
    return na_ui_e_esperar(messagebox.showwarning, titulo, mensagem)

def msg_erro(titulo, mensagem):
    return na_ui_e_esperar(messagebox.showerror, titulo, mensagem)

def msg_sim_nao(titulo, mensagem):
    return na_ui_e_esperar(messagebox.askyesno, titulo, mensagem)

def executar_em_thread(func, *args):
    """Executa func em uma thread daemon (para chamadas de rede que não podem travar a GUI)."""
    thread = threading.Thread(target=func, args=args, daemon=True)
    thread.start()
    return thread


# --- Log de atividades ---
def configurar_log_widget(widget):
    """Define a referência para o widget de log da GUI."""
    global _log_text_widget_ref
    _log_text_widget_ref = widget
    for mensagem in _log_pendente:
        _escrever_no_widget_log(mensagem)
    _log_pendente.clear()

def print_log(mensagem):
    """Imprime mensagens no console (com data e hora, útil no autocandidato.log) e no widget de log da GUI."""
    linha = f"[{datetime.now():%d/%m %H:%M:%S}] {mensagem}"
    try:
        print(linha)
    except UnicodeEncodeError:  # Saída sem UTF-8 (ex.: redirecionada no Windows): os símbolos viram '?'
        codificacao = getattr(sys.stdout, "encoding", None) or "ascii"
        print(linha.encode(codificacao, "replace").decode(codificacao))
    if _log_text_widget_ref is not None:
        na_ui(_escrever_no_widget_log, str(mensagem))
    else:
        _log_pendente.append(str(mensagem))

def _escrever_no_widget_log(texto):
    try:
        _log_text_widget_ref.configure(state="normal")
        _log_text_widget_ref.insert(END, f"[{datetime.now():%H:%M:%S}] {texto}\n")
        _log_text_widget_ref.see(END)
        _log_text_widget_ref.configure(state="disabled")
    except TclError:
        pass


# --- Arquivos JSON ---
def carregar_json(caminho_arquivo, default_data=None):
    """Carrega dados de um arquivo JSON de forma segura, com opção de criar/recriar com defaults."""
    try:
        with open(caminho_arquivo, "r", encoding="utf-8") as f:
            dados = json.load(f)
        print_log(f"Carregando {os.path.basename(caminho_arquivo)}...")
        if default_data is not None and not isinstance(dados, type(default_data)):
            print_log(f"AVISO: '{caminho_arquivo}' tem formato inesperado. Usando valores padrão.")
            return default_data
        return dados
    except FileNotFoundError:
        print_log(f"Arquivo não encontrado: '{caminho_arquivo}'.")
        if default_data is not None:
            salvar_json_para_arquivo(default_data, caminho_arquivo, f"Arquivo padrão criado: '{caminho_arquivo}'",
                                     f"Erro ao criar arquivo padrão '{caminho_arquivo}'")
            return default_data
        return None
    except json.JSONDecodeError:
        print_log(f"❌ ERRO: O arquivo JSON está mal formatado: '{caminho_arquivo}'")
        if default_data is not None:
            if msg_sim_nao("JSON Corrompido", f"O arquivo '{caminho_arquivo}' está corrompido. Deseja recriá-lo com os valores padrão?\n(Uma cópia do arquivo atual será salva como .corrompido)"):
                try:
                    os.replace(caminho_arquivo, caminho_arquivo + ".corrompido")
                except OSError:
                    pass
                salvar_json_para_arquivo(default_data, caminho_arquivo, f"Arquivo padrão recriado: '{caminho_arquivo}'",
                                         f"Erro ao recriar arquivo padrão '{caminho_arquivo}'")
            return default_data
        return None
    except Exception as e:
        print_log(f"❌ ERRO ao carregar {caminho_arquivo}: {e}")
        return default_data

def salvar_json_para_arquivo(dados, caminho_arquivo, mensagem_log="Dados salvos com sucesso!", erro_mensagem="Erro ao salvar dados"):
    """Salva dados em JSON de forma atômica (grava em arquivo temporário e depois substitui)."""
    caminho_tmp = None
    try:
        pasta = os.path.dirname(os.path.abspath(caminho_arquivo))
        fd, caminho_tmp = tempfile.mkstemp(dir=pasta, prefix=".tmp_", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dados, f, indent=2, ensure_ascii=False)
        os.replace(caminho_tmp, caminho_arquivo)
        print_log(mensagem_log)
        return True
    except Exception as e:
        if caminho_tmp and os.path.exists(caminho_tmp):
            os.remove(caminho_tmp)
        print_log(f"ERRO: {erro_mensagem}: {e}")
        msg_erro("Erro de Salvamento", f"{erro_mensagem}: {e}")
        return False


# --- Log da execução ---
def sem_destino(fluxo):
    """Verdadeiro se não há para onde escrever: o fluxo não existe (pythonw sem console) ou vai para o NUL, como o guardião e a conferência abrem o app.
    No Windows o NUL se parece com um terminal (isatty dá True), por isso a prova é: é um dispositivo de caracteres que não aceita GetConsoleMode (só um console de verdade aceita)."""
    if fluxo is None:
        return True
    if sys.platform != "win32":  # shortcut: só o Windows tem esse caso (o app é aberto pelo guardião e pela tarefa do Windows); nos outros o Python já resolve
        return False
    try:
        import ctypes
        import msvcrt
        if not stat.S_ISCHR(os.fstat(fluxo.fileno()).st_mode):
            return False  # Arquivo ou cano: tem para onde escrever
        console = ctypes.WinDLL("kernel32")
        console.GetConsoleMode.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32))
        return not console.GetConsoleMode(msvcrt.get_osfhandle(fluxo.fileno()), ctypes.byref(ctypes.c_uint32()))
    except (OSError, ValueError, AttributeError):  # Sem número de arquivo (um objeto de captura, por exemplo): alguém o pôs ali de propósito
        return False


# --- Log de envios (CSV) ---
def girar_log(caminho, limite=1_000_000):
    """O log da execução passou do limite: vira caminho + '.1' (no lugar de um .1 mais velho) e o app começa um novo. Assim dá para ver o
    que aconteceu antes de reabrir o app. Retorna True se girou."""
    try:
        if os.path.getsize(caminho) <= limite:
            return False
        os.replace(caminho, caminho + ".1")
        return True
    except OSError:
        return False  # Sem log ainda, ou o arquivo está preso por outro programa


def linha_unica(texto):
    """Remove quebras de linha e espaços repetidos (cabeçalhos de e-mail não aceitam quebra de linha)."""
    return re.sub(r"\s+", " ", str(texto or "")).strip()

def salvar_log_envio(caminho_log, destinatario, assunto, modelo, status="Sucesso", detalhe="", perfil=""):
    """Acrescenta um registro de envio ao log CSV."""
    if not caminho_log:
        print_log("AVISO: Caminho do log de envios não configurado. Registro não salvo.")
        return
    linha = [datetime.now().strftime(FORMATO_DATA_LOG), destinatario, linha_unica(assunto), modelo,
             status, linha_unica(detalhe)[:200], perfil]
    try:
        with _lock_log_envios:
            arquivo_novo = not os.path.exists(caminho_log) or os.path.getsize(caminho_log) == 0
            with open(caminho_log, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                if arquivo_novo:
                    writer.writerow(LOG_COLUNAS)
                writer.writerow(linha)
        print_log(f"Log de envio salvo: {destinatario} - {status}")
    except Exception as e:
        print_log(f"Erro ao salvar log de envio: {e}")

def ler_log_envios(caminho_log):
    """Lê o log CSV e retorna uma lista de dicionários (mais antigo primeiro)."""
    if not caminho_log or not os.path.exists(caminho_log):
        return []
    with open(caminho_log, "r", newline="", encoding="utf-8") as f:
        return [linha for linha in csv.DictReader(f) if linha.get("destinatario")]

def ultimo_envio_com_sucesso(caminho_log, email):
    """Retorna a data/hora do último envio bem-sucedido para o e-mail, ou None."""
    email = (email or "").strip().lower()
    for registro in reversed(ler_log_envios(caminho_log)):
        if registro.get("destinatario", "").strip().lower() == email and registro.get("status") == "Sucesso":
            return registro.get("data_hora")
    return None

def migrar_log_legado(caminho_log):
    """Converte o log antigo ('Para: x | Assunto: y | ...') para CSV, mantendo um backup .bak."""
    if not caminho_log or not os.path.exists(caminho_log):
        return False
    with open(caminho_log, "r", encoding="utf-8") as f:
        conteudo = f.read()
    if not conteudo.strip() or conteudo.startswith(",".join(LOG_COLUNAS)):
        return False

    padrao = re.compile(r"Para: (?P<dest>.*?) \| Assunto: (?P<assunto>.*) \| Modelo: (?P<modelo>.*?)"
                        r" \| Status: (?P<status>.*?) \| Data: (?P<data>.*)$", re.S)
    linhas = []
    for registro in re.split(r"(?m)^(?=Para: )", conteudo):
        m = padrao.match(registro.strip())
        if not m:
            continue
        status, detalhe = m["status"].strip(), ""
        m_status = re.match(r"(\w+) \((.*)\)$", status, re.S)
        if m_status:
            status, detalhe = m_status.group(1), m_status.group(2)
        linhas.append([m["data"].strip(), m["dest"].strip(), linha_unica(m["assunto"]), m["modelo"].strip(),
                       status, linha_unica(detalhe), ""])

    caminho_backup = f"{caminho_log}.{datetime.now():%Y%m%d%H%M%S}.bak"
    os.replace(caminho_log, caminho_backup)
    with open(caminho_log, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(LOG_COLUNAS)
        writer.writerows(linhas)
    print_log(f"Log antigo convertido para CSV ({len(linhas)} registros). Backup: {caminho_backup}")
    return True


# --- Extração de dados de texto ---
def extrair_emails(texto):
    """Extrai todos os e-mails únicos de um texto, na ordem em que aparecem."""
    if not texto:
        return []
    vistos = []
    for email in re.findall(REGEX_EMAIL, texto):
        email = email.lower().rstrip(".")
        if email not in vistos:
            vistos.append(email)
    return vistos

def extrair_email(texto):
    """Extrai o primeiro endereço de e-mail de uma string."""
    emails = extrair_emails(texto)
    return emails[0] if emails else None

def normalizar_telefone(numero):
    """Retorna apenas DDD + número (10 ou 11 dígitos), removendo o +55 se houver. None se inválido."""
    digitos = re.sub(r"\D", "", numero or "")
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    return digitos if len(digitos) in (10, 11) else None

def extrair_telefones(texto):
    """Todos os telefones brasileiros (fixos ou celulares, com ou sem +55) do texto, sem repetição."""
    if not texto:
        return []
    padrao = r"(?<!\d)(?:\+?55[\s.-]?)?\(?\d{2}\)?[\s.-]?(?:9[\s.-]?)?\d{4}[\s.-]?\d{4}(?!\d)"
    numeros = []
    for candidato in re.findall(padrao, texto):
        numero = normalizar_telefone(candidato)
        if numero and numero not in numeros:
            numeros.append(numero)
    return numeros

def extrair_telefone(texto):
    """Extrai o primeiro telefone brasileiro (fixo ou celular, com ou sem +55) de uma string."""
    numeros = extrair_telefones(texto)
    return numeros[0] if numeros else None

def formatar_telefone(numero):
    """'61900004333' -> '(61) 90000-4333'."""
    digitos = normalizar_telefone(numero) or ""
    if len(digitos) == 11:
        return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
    if len(digitos) == 10:
        return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
    return numero or ""

def encontrar_placeholders(texto_template):
    """Encontra placeholders {chave} em uma string de template (exceto os dados do perfil)."""
    if not texto_template:
        return []
    excluir = {"seu_nome_completo", "seu_primeiro_nome"}
    placeholders = set(re.findall(r"\{([a-zA-Z0-9_]+)\}", texto_template))
    return sorted(placeholders - excluir)

def remover_acentos(texto):
    """Remove acentos para comparações mais tolerantes (ex.: 'técnico' == 'tecnico')."""
    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn")

def contem_palavra(texto, palavra):
    """Verifica se a palavra/expressão aparece como palavra inteira, ignorando maiúsculas e acentos."""
    texto_norm = remover_acentos(texto).lower()
    palavra_norm = remover_acentos(palavra).lower().strip()
    if not palavra_norm:
        return False
    return re.search(rf"(?<!\w){re.escape(palavra_norm)}(?!\w)", texto_norm) is not None


# --- Datas e domínios de e-mail ---
def converter_data(texto):
    """Converte 'AAAA-MM-DD HH:MM:SS' (formato usado nos registros) em datetime. None se inválido."""
    try:
        return datetime.strptime(str(texto).strip()[:19], FORMATO_DATA_LOG)
    except (TypeError, ValueError):
        return None

# Provedores de e-mail pessoal: o domínio não identifica a empresa
DOMINIOS_GENERICOS = {
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.com.br", "outlook.com", "outlook.com.br", "live.com",
    "msn.com", "yahoo.com", "yahoo.com.br", "icloud.com", "me.com", "bol.com.br", "uol.com.br", "terra.com.br",
    "ig.com.br", "globo.com", "globomail.com", "protonmail.com", "proton.me", "aol.com", "zoho.com", "gmx.com",
}
_SEGUNDO_NIVEL = {"com", "net", "org", "gov", "edu", "co", "ind", "inf", "art", "adv", "eng"}

def dominio_do_email(email):
    email = (email or "").strip().lower()
    return email.rsplit("@", 1)[-1] if "@" in email else ""

def dominio_base(dominio):
    """'rh.empresa.com.br' -> 'empresa.com.br'; 'mail.empresa.com' -> 'empresa.com'."""
    partes = [p for p in (dominio or "").lower().split(".") if p]
    if len(partes) >= 3 and len(partes[-1]) == 2 and partes[-2] in _SEGUNDO_NIVEL:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:])

def empresa_pelo_email(email):
    """Sugere o nome da empresa a partir do domínio corporativo ('vagas@opah.com.br' -> 'Opah')."""
    dominio = dominio_do_email(email)
    if not dominio or dominio in DOMINIOS_GENERICOS:
        return ""
    nome = dominio_base(dominio).split(".")[0]
    return nome.replace("-", " ").title()


# --- Assunto exigido pelo anúncio ---
_ASSUNTO_ENTRE_ASPAS = re.compile(r"assunto[^\n“”\"]{0,40}?[“\"]([^”\"\n]{3,150})[”\"]", re.I)
_ASSUNTO_DOIS_PONTOS = re.compile(r"assunto\s*:\s*([^\n]{3,150})", re.I)
_ASSUNTO_NOME_DA_VAGA = re.compile(r"no\s+assunto\s+(?:o\s+)?(?:nome\s+da\s+vaga|cargo|t[ií]tulo\s+da\s+vaga)\s*:?\s*([^\n.]{3,100})", re.I)

# Marcas que o anúncio põe no assunto para você trocar: 'Vaga Recepção + seu nome', '[Nome da vaga] - [Seu nome]', 'Currículo - Nome completo'
# 'nome completo do cargo de interesse' é o nome do cargo (02/12/2026: saiu 'Fulano de Tal do Setor Administrativo')
_NOME_PEDIDO = (r"(?:o\s+)?(?:seu\s+nome(?:\s+completo|\s+e\s+sobrenome)?|nome\s+completo(?!\s+d[oa]\s+(?:vaga|cargo|fun[çc][ãa]o))|"
                r"nome\s+e\s+sobrenome|"
                r"nome\s+do\s*\(?a?\)?\s*candidat[oa](?:\s*\(a\))?)")
_NOME_NO_ASSUNTO = re.compile(r"\s*(?:\+|-|–|—|/|\||,|\be\b|\bcom\b)?\s*[\[(<{]?\s*" + _NOME_PEDIDO + r"(?:\s*[\])>}])?", re.I)
_NOME_SOLTO_NO_ASSUNTO = re.compile(r"\s*(?:\+|-|–|—|/|\|)\s*[\[(<{]?\s*nome(?:\s*[\])>}])?(?=\s*$|\s*(?:\+|-|–|—|/|\|))", re.I)
# 'vaga de interesse', 'cargo do seu interesse' (10/11/2026: três vagas ficaram seguradas por causa dele), 'cargo pretendido', 'função desejada',
# 'vaga de pretenção' (10/11/2026: saiu assim, ao pé da letra, no assunto)
_DE_INTERESSE = r"(?:\s+(?:d[eo]\s+(?:seu\s+|sua\s+)?(?:interesse|preten[çcs][ãa]o)|pretendid[ao]|desejad[ao]))"
_VAGA_NO_ASSUNTO = re.compile(r"[\[(<{]\s*(?:o\s+)?(?:nome\s+da\s+vaga|cargo(?:\s+pretendido)?|t[ií]tulo\s+da\s+vaga|vaga)" + _DE_INTERESSE + r"?\s*[\])>}]"
                              r"|\b(?:o\s+)?nome\s+(?:completo\s+)?d[oa]\s+(?:vaga|cargo|fun[çc][ãa]o)" + _DE_INTERESSE + r"?\b|\b(?:vaga|cargo|fun[çc][ãa]o)" + _DE_INTERESSE + r"\b"
                              r"|\bt[ií]tulo\s+da\s+vaga\b", re.I)
# O que sobra para você preencher depois do nome e do cargo: 'ESTÁGIO MARKETING + seu curso', 'Vaga + sua cidade'
_MARCA_A_PREENCHER = re.compile(r"\b(?:seu|sua)\s+(?!nome\b)[a-zà-ú]{3,}", re.I)
# 'Identifique a vaga pretendida ao enviar o e-mail!' não é o assunto, é o pedido de pôr a vaga nele: em 23/11/2026 saiu
# 'Identifique a Vendas ao enviar o e-mail!'
_PEDIDO_EM_VEZ_DO_ASSUNTO = re.compile(
    r"^\W*(?:(?:por\s+)?favor,?\s+)?(?:identifi(?:que|car)|inform(?:e|ar)|indi(?:que|car)|coloque|colocar|mencion(?:e|ar)|especifi(?:que|car)|"
    r"escrev(?:a|er)|insira|inserir|inclu(?:a|ir)|cit(?:e|ar)|preench(?:a|er)|digit(?:e|ar)|ponha|p[oô]r)m?\b|\bao\s+enviar\b|\bno\s+assunto\b", re.I)
_FALA_DA_VAGA = re.compile(r"\b(?:vaga|cargo|fun[çc][ãa]o|t[ií]tulo)\b", re.I)

def marcas_que_sobraram(assunto):
    """Partes do assunto pedido que o app não sabe preencher ('seu curso', 'sua cidade'): lista vazia quando não sobra nenhuma."""
    return [achado.group(0) for achado in _MARCA_A_PREENCHER.finditer(assunto or "")]

def preencher_assunto_pedido(assunto, nome, cargo=""):
    """O assunto que o anúncio pede, com as marcas trocadas: 'Vaga Recepção + seu nome' vira 'Vaga Recepção - Maria Silva Souza', e
    '[Nome da vaga] - [Seu nome]' vira 'Recepção - Maria Silva Souza'. Sem marca, fica como está. Em 09/11/2026 um currículo saiu com o
    assunto 'Vaga Recepção + seu nome', ao pé da letra."""
    texto = assunto or ""
    if not texto:
        return ""
    if _PEDIDO_EM_VEZ_DO_ASSUNTO.search(texto):  # O assunto é o que o pedido manda pôr: a vaga e, se ele pede, o seu nome
        return " - ".join(([cargo] if cargo and _FALA_DA_VAGA.search(texto) else []) + ([nome] if nome and _NOME_NO_ASSUNTO.search(texto) else []))
    if nome:
        texto, trocas = _NOME_NO_ASSUNTO.subn(lambda _: f" - {nome}", texto)
        if not trocas:
            texto = _NOME_SOLTO_NO_ASSUNTO.sub(lambda _: f" - {nome}", texto)
    if cargo:
        texto = _VAGA_NO_ASSUNTO.sub(lambda _: cargo, texto)
    texto = re.sub(r"\s+-\s+-\s+", " - ", texto)
    return linha_unica(re.sub(r"^\s*[-–—]\s*", "", texto)).strip(" -–—")

def extrair_assunto_pedido(texto):
    """Assunto que o anúncio exige no e-mail: 'com o seguinte assunto “Vaga – Suporte Técnico de TI”',
    'Assunto: Vaga Auxiliar' ou 'informando no assunto o nome da vaga AUXILIAR DE ESCRITÓRIO'."""
    texto = texto or ""
    achado = _ASSUNTO_ENTRE_ASPAS.search(texto) or _ASSUNTO_DOIS_PONTOS.search(texto) or _ASSUNTO_NOME_DA_VAGA.search(texto)
    return linha_unica(achado.group(1)).strip(" .") if achado else ""
