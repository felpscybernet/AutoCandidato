"""Manutenção do app: a verificação da semana e o reparo de um clique. Só mexe no que é do próprio app: o Chrome que você abriu nunca é tocado, e nada aqui apaga candidatura."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta

from .utils import print_log
import modules.candidaturas as cand_db
import modules.diagnostico as diagnostico
import modules.documentos as documentos
import modules.linkedin_automacao as linkedin_automacao
import modules.whatsapp_automation as wpp

OK, AVISO, ERRO = diagnostico.OK, diagnostico.AVISO, diagnostico.ERRO
SERVICOS = (("Gmail (envio)", "smtp.gmail.com", 465), ("Gmail (leitura)", "imap.gmail.com", 993), ("Gemini", "generativelanguage.googleapis.com", 443), ("WhatsApp Web", "web.whatsapp.com", 443))
META_BOLETIM = "verificacao_semanal"
DIAS_ENTRE_VERIFICACOES = 7
DIAS_DO_BACKUP = 3
IDADE_DO_TEMPORARIO_SEG = 86400
SEM_JANELA = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
PASTAS_DOS_PERFIS = (wpp.PASTA_PERFIL, linkedin_automacao.PASTA_PERFIL)
SIMBOLOS = {OK: "OK", AVISO: "Atenção", ERRO: "Problema"}


# --- Reparo ---
def _processos_do_chrome():
    """[{ProcessId, CommandLine}] dos processos do Chrome. A linha de comando pode vir vazia: neste PC, desde 11/2026, o Windows não deixa ler
    a do Chrome."""
    comando = "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
    saida = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", comando], capture_output=True, text=True, timeout=40, creationflags=SEM_JANELA).stdout.strip()
    dados = json.loads(saida) if saida else []
    return dados if isinstance(dados, list) else [dados]

ARQUIVO_DE_TRAVA = "lockfile"  # Enquanto usa um perfil, o Chrome deixa este arquivo aberto na pasta do perfil (e o apaga ao fechar)
_MAIS_DADOS = 234  # ERROR_MORE_DATA

def _quem_segura(caminho):
    """Os números dos processos que estão com o arquivo aberto, pelo Gerenciador de Reinício do Windows (o mesmo que os instaladores usam
    para saber quem segura um arquivo). Só pergunta: não fecha nem muda nada. [] fora do Windows ou quando o Windows não responde."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class Processo(ctypes.Structure):  # RM_UNIQUE_PROCESS
        _fields_ = [("pid", wintypes.DWORD), ("inicio", wintypes.FILETIME)]

    class Informacao(ctypes.Structure):  # RM_PROCESS_INFO
        _fields_ = [("processo", Processo), ("nome", wintypes.WCHAR * 256), ("servico", wintypes.WCHAR * 64), ("tipo", ctypes.c_int),
                    ("situacao", wintypes.ULONG), ("sessao", wintypes.DWORD), ("reiniciavel", wintypes.BOOL)]

    try:
        rm = ctypes.WinDLL("rstrtmgr")
        rm.RmStartSession.argtypes = [ctypes.POINTER(wintypes.DWORD), wintypes.DWORD, wintypes.LPWSTR]
        rm.RmRegisterResources.argtypes = [wintypes.DWORD, wintypes.UINT, ctypes.POINTER(wintypes.LPCWSTR), wintypes.UINT, ctypes.c_void_p,
                                           wintypes.UINT, ctypes.c_void_p]
        rm.RmGetList.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.UINT), ctypes.POINTER(wintypes.UINT), ctypes.POINTER(Informacao),
                                 ctypes.POINTER(wintypes.DWORD)]
        rm.RmEndSession.argtypes = [wintypes.DWORD]
        sessao, chave = wintypes.DWORD(0), ctypes.create_unicode_buffer(33)  # CCH_RM_SESSION_KEY + 1
        if rm.RmStartSession(ctypes.byref(sessao), 0, chave):
            return []
    except (OSError, AttributeError):
        return []
    try:
        if rm.RmRegisterResources(sessao, 1, (wintypes.LPCWSTR * 1)(caminho), 0, None, 0, None):
            return []
        for _ in range(3):  # A lista pode crescer entre as duas perguntas
            precisa, cabem, motivo = wintypes.UINT(0), wintypes.UINT(0), wintypes.DWORD(0)
            if rm.RmGetList(sessao, ctypes.byref(precisa), ctypes.byref(cabem), None, ctypes.byref(motivo)) != _MAIS_DADOS:
                return []  # Ninguém segura o arquivo (ou o Windows não respondeu)
            infos = (Informacao * precisa.value)()
            cabem = wintypes.UINT(precisa.value)
            resposta = rm.RmGetList(sessao, ctypes.byref(precisa), ctypes.byref(cabem), infos, ctypes.byref(motivo))
            if resposta == 0:
                return [infos[i].processo.pid for i in range(cabem.value) if infos[i].processo.pid != os.getpid()]
            if resposta != _MAIS_DADOS:
                return []
        return []
    finally:
        rm.RmEndSession(sessao)

def chrome_preso(pastas=PASTAS_DOS_PERFIS, processos=None):
    """Os processos do Chrome abertos com um perfil do app. O seu Chrome usa outro perfil, então não entra aqui. Acha pelo arquivo de trava
    do perfil (o Windows diz qual Chrome o segura) e, onde o Windows deixa ler, pela linha de comando do Chrome."""
    processos = _processos_do_chrome() if processos is None else processos
    do_chrome = {processo["ProcessId"] for processo in processos}
    alvos = [os.path.abspath(p) for p in pastas]
    # Só o que é Chrome: um antivírus que esteja lendo o arquivo de trava nessa hora nunca entra
    achados = [pid for alvo in alvos for pid in _quem_segura(os.path.join(alvo, ARQUIVO_DE_TRAVA)) if pid in do_chrome]
    for processo in processos:
        linha = (processo.get("CommandLine") or "").lower()
        if "--type=" not in linha and any(f"--user-data-dir={alvo.lower()}" in linha or f'--user-data-dir="{alvo.lower()}' in linha for alvo in alvos):
            achados.append(processo["ProcessId"])
    return list(dict.fromkeys(achados))  # Sem repetir o que as duas buscas acharam

def _encerrar(pids):
    for pid in pids:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=20, creationflags=SEM_JANELA)

def _reparar_chrome():
    if wpp.monitoramento_ativo():
        return AVISO, "Chrome do app", "o monitoramento do WhatsApp está ligado. Pare o monitoramento para reparar"
    if linkedin_automacao._rodando.locked():  # O Chrome do robô do LinkedIn (ou do post) está trabalhando: não é Chrome preso
        return AVISO, "Chrome do app", "o robô do LinkedIn está trabalhando. Espere ele terminar para reparar"
    try:
        presos = chrome_preso()
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return AVISO, "Chrome do app", f"não consegui listar os processos ({e.__class__.__name__})"
    if not presos:
        return OK, "Chrome do app", "nada preso"
    _encerrar(presos)
    return OK, "Chrome do app", f"{len(presos)} janela(s) presa(s) encerrada(s)"

def _reparar_banco():
    with cand_db._conexao() as con:
        resultado = con.execute("PRAGMA integrity_check").fetchone()[0]
    if resultado != "ok":
        return ERRO, "Banco de dados", "o banco tem erro. Restaure uma cópia em Configurações > Backups"
    try:
        cand_db.compactar()
    except Exception as e:
        return AVISO, "Banco de dados", f"íntegro, mas não deu para compactar agora ({e.__class__.__name__})"
    return OK, "Banco de dados", "íntegro e compactado"

def _limpar_temporarios(pasta=None, momento=None):
    pasta = pasta or os.path.dirname(os.path.abspath(cand_db._caminho_db))
    limite = (momento or time.time()) - IDADE_DO_TEMPORARIO_SEG
    apagados = 0
    for nome in os.listdir(pasta):
        caminho = os.path.join(pasta, nome)
        if nome.lower().endswith(".tmp") and os.path.isfile(caminho) and os.path.getmtime(caminho) < limite:
            try:
                os.remove(caminho)
                apagados += 1
            except OSError:
                continue
    return OK, "Arquivos temporários", f"{apagados} apagado(s)"

def conexoes():
    """Só abre a porta de cada serviço, sem enviar senha nem dado."""
    resultados = []
    for nome, servidor, porta in SERVICOS:
        try:
            socket.create_connection((servidor, porta), timeout=6).close()
            resultados.append((OK, f"Conexão: {nome}", "responde"))
        except OSError:
            resultados.append((AVISO, f"Conexão: {nome}", "sem resposta. Pode ser a internet ou um firewall"))
    return resultados

def reparar():
    """[(situação, item, detalhe)]. Pode rodar com o app aberto: o que estiver em uso fica como está."""
    resultados = [_reparar_chrome(), _reparar_banco(), _limpar_temporarios()] + conexoes()
    print_log("Reparo do app: " + "; ".join(f"{item}: {detalhe}" for _, item, detalhe in resultados))
    return resultados


# --- Verificação da semana ---
def _conferir_backup(momento):
    copias = cand_db.listar_backups()
    if not copias:
        return AVISO, "Cópia de segurança", "nenhuma cópia ainda"
    problema = cand_db.conferir_backup(copias[0])
    if problema:
        return ERRO, "Cópia de segurança", f"a última cópia não serve: {problema}"
    idade = momento - datetime.fromtimestamp(os.path.getmtime(copias[0]))
    return (OK, "Cópia de segurança", "a última pode ser restaurada") if idade <= timedelta(days=DIAS_DO_BACKUP) else (AVISO, "Cópia de segurança", f"a última tem {idade.days} dias")

def _conferir_pdf():
    from pypdf import PdfReader
    with tempfile.TemporaryDirectory() as pasta:
        caminho = os.path.join(pasta, "teste.pdf")
        try:
            documentos.escrever_pdf(caminho, [("texto", "Teste do AutoCandidato")], "Teste")
            legivel = "Teste" in (PdfReader(caminho).pages[0].extract_text() or "")
        except Exception as e:
            return ERRO, "Geração de PDF", f"falhou ({e.__class__.__name__})"
    return (OK, "Geração de PDF", "funcionando") if legivel else (ERRO, "Geração de PDF", "o PDF saiu sem texto")

def _conferir_banco():
    with cand_db._conexao() as con:
        resultado = con.execute("PRAGMA integrity_check").fetchone()[0]
    return (OK, "Banco de dados", "íntegro") if resultado == "ok" else (ERRO, "Banco de dados", "o banco tem erro. Restaure uma cópia em Configurações > Backups")

def verificacao(momento=None):
    """O boletim: banco, cópia, PDF, Chrome, IA e perfis. Não testa envio de verdade."""
    momento = momento or datetime.now()
    itens = [_conferir_banco(), _conferir_backup(momento), _conferir_pdf()]
    itens += [(nivel, item, detalhe) for nivel, item, detalhe in diagnostico.verificar_sistema() if item != "Controle Inteligente de Aplicativos do Windows"]
    return itens

def verificacao_semanal(momento=None, forcar=False):
    """Roda uma vez por semana e guarda o boletim. O que estiver errado vira uma linha em O que fazer hoje."""
    momento = momento or datetime.now()
    anterior = boletim()
    if not forcar and anterior and momento - datetime.fromisoformat(anterior["data"]) < timedelta(days=DIAS_ENTRE_VERIFICACOES):
        return None
    itens = verificacao(momento)
    cand_db.meta_salvar(META_BOLETIM, json.dumps({"data": momento.isoformat(timespec="seconds"), "itens": itens}, ensure_ascii=False))
    print_log(f"Verificação da semana: {sum(1 for i in itens if i[0] == ERRO)} problema(s), {sum(1 for i in itens if i[0] == AVISO)} aviso(s).")
    return itens

def boletim():
    texto = cand_db.meta_obter(META_BOLETIM)
    return json.loads(texto) if texto else None

def problemas_do_boletim():
    dados = boletim()
    return [(item, detalhe) for nivel, item, detalhe in (dados["itens"] if dados else []) if nivel == ERRO]

def texto(resultados):
    return "\n".join(f"{SIMBOLOS[situacao]:<9} {item}: {detalhe}" for situacao, item, detalhe in resultados)
