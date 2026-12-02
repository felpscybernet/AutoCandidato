"""Envio à prova de queda: o currículo sai no máximo uma vez, mesmo se o Windows reiniciar ou o app travar no meio do envio.
- E-mail: antes de falar com o Gmail, o app grava o envio como 'em andamento', com o Message-ID que o e-mail vai usar. Se o app cair
  antes de registrar a candidatura, na próxima vez ele procura esse Message-ID na pasta Enviados: achou, registra a candidatura (já tinha
  saído); não achou, libera o envio para a próxima tentativa. Enquanto não confere, um envio igual não sai de novo.
- WhatsApp: quando o envio começa de verdade (a conversa abre e o anexo vai), o app marca a vaga. Se o app fechar com a vaga marcada, ela
  não sai de novo sozinha: fica esperando você conferir na conversa se o currículo chegou ('resultado incerto'). Vaga que estava só na
  fila, sem ter começado, volta para a agenda como antes."""
import hashlib
import json
from datetime import datetime, timedelta

from .utils import FORMATO_DATA_LOG, linha_unica, print_log
import modules.candidaturas as cand_db

_PREFIXO_EMAIL, _PREFIXO_WHATSAPP = "envio_em_andamento:email:", "envio_em_andamento:whatsapp:"
MINUTOS_ANTES_DE_CONFERIR = 2  # Um envio que está saindo agora não é interrompido
RESULTADO_INCERTO = ("Resultado incerto: o app fechou no meio do envio pelo WhatsApp. Confira na conversa se o currículo chegou; "
                     "se não chegou, clique em 'Enviar agora'.")


def chave(canal, destino, assunto=""):
    """O mesmo envio: mesmo canal, mesmo destino e mesmo assunto."""
    return hashlib.sha256(f"{canal}|{(destino or '').strip().lower()}|{linha_unica(assunto).lower()}".encode("utf-8")).hexdigest()[:24]


# --- E-mail ---
def pendente(chave_do_envio):
    texto = cand_db.meta_obter(_PREFIXO_EMAIL + chave_do_envio)
    try:
        return json.loads(texto) if texto else None
    except ValueError:
        return None

def marcar_email(chave_do_envio, destino, assunto, message_id, info=None, momento=None):
    """Grava (com commit) antes de o e-mail sair."""
    cand_db.meta_salvar(_PREFIXO_EMAIL + chave_do_envio, json.dumps({"destino": destino, "assunto": assunto, "message_id": message_id, "info": info or {},
                                                                    "inicio": (momento or datetime.now()).strftime(FORMATO_DATA_LOG)}, ensure_ascii=False))

def concluir_email(chave_do_envio):
    cand_db.meta_salvar(_PREFIXO_EMAIL + chave_do_envio, "")

def emails_interrompidos(momento=None):
    """[(chave, dados)] dos e-mails que ficaram 'em andamento' há mais de 2 minutos."""
    limite = ((momento or datetime.now()) - timedelta(minutes=MINUTOS_ANTES_DE_CONFERIR)).strftime(FORMATO_DATA_LOG)
    achados = []
    for chave_meta, valor in cand_db.meta_com_prefixo(_PREFIXO_EMAIL):
        try:
            dados = json.loads(valor) if valor else None
        except ValueError:
            dados = None
        if dados and dados.get("inicio", "") <= limite:
            achados.append((chave_meta[len(_PREFIXO_EMAIL):], dados))
    return achados

def conferir_emails(dados_perfil, esta_nos_enviados, momento=None):
    """Para cada e-mail interrompido: está na pasta Enviados? Registra a candidatura (se ainda não existe) ou libera. Sem conseguir conferir
    (sem internet), fica para a próxima. esta_nos_enviados(dados_perfil, message_id) -> bool, ou levanta erro. Retorna (saíram, não saíram)."""
    sairam, nao_sairam = 0, 0
    for chave_do_envio, dados in emails_interrompidos(momento):
        try:
            saiu = esta_nos_enviados(dados_perfil, dados["message_id"])
        except Exception as e:
            print_log(f"Envio interrompido para {dados['destino']}: não deu para conferir a pasta Enviados agora ({e.__class__.__name__}). Tento de novo depois.")
            continue
        if saiu:
            if not cand_db.candidatura_por_message_id(dados["message_id"]):
                info = dados.get("info") or {}
                texto = lambda campo: info.get(campo) or ""
                cand_db.registrar_candidatura(dados["destino"], assunto=dados["assunto"], modelo=texto("modelo"), perfil=dados_perfil.get("_nome_perfil") or "",
                                              remetente=dados_perfil.get("email_usuario") or "", message_id=dados["message_id"], empresa=texto("empresa"),
                                              vaga=texto("vaga"), origem=texto("origem"), compatibilidade=info.get("compatibilidade"),
                                              texto_vaga=texto("texto_vaga"), categoria=texto("categoria"), data=dados.get("inicio"))
            print_log(f"Envio interrompido para {dados['destino']} conferido: o e-mail tinha saído. A candidatura foi registrada (sem enviar de novo).")
            sairam += 1
        else:
            print_log(f"Envio interrompido para {dados['destino']} conferido: o e-mail não saiu. A vaga pode ser enviada de novo.")
            nao_sairam += 1
        concluir_email(chave_do_envio)
    return sairam, nao_sairam


# --- WhatsApp ---
def marcar_whatsapp(vaga_id, momento=None):
    """O envio desta vaga começou de verdade (a conversa abriu e o anexo vai sair)."""
    if vaga_id:
        cand_db.meta_salvar(f"{_PREFIXO_WHATSAPP}{vaga_id}", (momento or datetime.now()).strftime(FORMATO_DATA_LOG))

def concluir_whatsapp(vaga_id):
    if vaga_id:
        cand_db.meta_salvar(f"{_PREFIXO_WHATSAPP}{vaga_id}", "")

def whatsapp_comecou(vaga_id):
    return bool(vaga_id and cand_db.meta_obter(f"{_PREFIXO_WHATSAPP}{vaga_id}"))
