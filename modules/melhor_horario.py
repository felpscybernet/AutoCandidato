"""Melhor horário de cada recrutador. Com 3 respostas ou mais do mesmo contato (o mesmo domínio de e-mail ou o mesmo número), o app vê em
que faixa de horas ele costuma responder ('9h às 11h') e mostra na candidatura. O follow-up pelo WhatsApp para esse contato espera essa
faixa, sempre dentro do horário permitido de envio. Com menos respostas, nada muda: um dado só não é hábito."""
from collections import Counter
from datetime import datetime

from .utils import FORMATO_DATA_LOG, dominio_do_email
import modules.candidaturas as cand_db

MINIMO_DE_RESPOSTAS = 3
_PROVEDORES = ("gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "yahoo.com.br", "live.com", "bol.com.br", "uol.com.br", "icloud.com")


def chave_do_contato(destinatario):
    """O mesmo recrutador: o número do WhatsApp ou o domínio do e-mail (e-mail de provedor comum vale pelo endereço inteiro)."""
    destinatario = (destinatario or "").lower().strip()
    if destinatario.startswith(cand_db.PREFIXO_WHATSAPP):
        return destinatario
    if "@" not in destinatario:
        return ""
    dominio = dominio_do_email(destinatario)
    return destinatario if dominio in _PROVEDORES else dominio

def faixa(horas, minimo=MINIMO_DE_RESPOSTAS):
    """(início, fim) da faixa de 3 horas com mais respostas, ou None. Função pura."""
    if len(horas) < minimo:
        return None
    contagem = Counter(horas)
    inicio = max(range(0, 22), key=lambda h: (sum(contagem[h + i] for i in range(3)), -h))
    if sum(contagem[inicio + i] for i in range(3)) < max(minimo, len(horas) // 2 + 1):
        return None  # Respostas espalhadas pelo dia: não há hábito
    ocupadas = [h for h in range(inicio, inicio + 3) if contagem[h]]
    return ocupadas[0], ocupadas[-1] + 1

def horas_de_resposta(chave):
    """As horas das respostas registradas desse contato, em todas as candidaturas."""
    horas = []
    for linha in cand_db.respostas_por_destinatario():
        if chave_do_contato(linha["destinatario"]) == chave:
            try:
                horas.append(datetime.strptime(linha["data"][:19], FORMATO_DATA_LOG).hour)
            except (TypeError, ValueError):
                continue
    return horas

def do_contato(destinatario):
    """(início, fim, quantas respostas) ou None."""
    chave = chave_do_contato(destinatario)
    if not chave:
        return None
    horas = horas_de_resposta(chave)
    achada = faixa(horas)
    return (*achada, len(horas)) if achada else None

def texto(destinatario):
    achado = do_contato(destinatario)
    return f"Melhor horário estimado: {achado[0]}h às {achado[1]}h (com base em {achado[2]} respostas)" if achado else ""

def agora_e_bom(destinatario, momento=None):
    """True se não há hábito conhecido ou se já está na faixa (ou depois dela, para não segurar o envio até amanhã)."""
    achado = do_contato(destinatario)
    if not achado:
        return True
    hora = (momento or datetime.now()).hour
    return hora >= achado[0]
