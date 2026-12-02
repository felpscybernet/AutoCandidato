"""Vagas que chegam por e-mail: os alertas de Gupy, InfoJobs, Catho e outros sites. O app só abre os e-mails dos domínios da sua lista
(Configurações > Vagas), sem marcar nada como lido, e cada vaga passa pelos mesmos filtros das vagas lidas nos sites."""
import email
import html
import imaplib
import re
from email import policy

from .utils import print_log
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.config_manager as config_mgr
import modules.fontes_de_vagas as fontes
import modules.leitor_de_links as leitor
import modules.linkedin_alertas as alertas

_LINHA_E_LINK = re.compile(r"(?m)^[ \t]*(\S[^\n]{5,89})\s*\n[ \t\n]*(https?://\S+)")
_NAO_E_CARGO = re.compile(r"(?i)\b(?:ver|veja|todas|alertas?|cancelar|descadastr\w*|privacidade|termos|ajuda|perfil|configur\w+|entrar|acessar|baixe|aplicativo)\b")


def _corpo(bruto):
    msg = email.message_from_bytes(bruto, policy=policy.default)
    parte = msg.get_body(preferencelist=("html", "plain"))
    return parte.get_content() if parte is not None else ""

def vagas_do_email(corpo):
    """[{cargo, link}]: vale o link cujo texto é um cargo dos tipos de vaga que você procura. 'Ver todas as vagas' e 'Cancelar' ficam de fora."""
    if re.search(r"(?i)<a\s", corpo or ""):
        pares = [(html.unescape(link), alertas._sem_tags(miolo)) for link, miolo in alertas._ANCORA.findall(corpo)]
    else:
        pares = [(link, texto.strip()) for texto, link in _LINHA_E_LINK.findall(corpo or "")]
    achadas = {}
    for link, texto in pares:
        if leitor.link_seguro(link) and 6 <= len(texto) <= 90 and not _NAO_E_CARGO.search(texto) and categorias.classificar(texto):
            achadas.setdefault(link, texto)
    return [{"cargo": cargo, "link": link} for link, cargo in achadas.items()]

def _do_dominio(dominio):
    return lambda mensagem: re.search(rf"[@.]{re.escape(dominio)}$", mensagem["remetente"].lower()) is not None

def _chave(mensagem):
    return f"newsletter:{mensagem['message_id'] or mensagem['uid']}"

def _ler_mensagem(imap, uid, mensagem, dominio):
    achadas = vagas_do_email(_corpo(alertas._baixar_email(imap, uid)))
    cand_db.marcar_mensagem_whatsapp(_chave(mensagem))
    print_log(f"Alertas por e-mail: {len(achadas)} vaga(s) em '{mensagem['assunto'][:70]}'.")
    return [{**vaga, "origem": fontes.NOME_DOS_SITES.get(dominio, dominio)} for vaga in achadas]

def verificar_newsletters(fabrica=imaplib.IMAP4_SSL):
    """Lê os alertas de vagas que ainda não viu. Retorna as vagas novas que entraram na tabela."""
    cfg = config_mgr.get_config()
    if not cfg.get("newsletters_ativo", True):
        return []
    dominios = [d.strip().lower() for d in (cfg.get("newsletters_remetentes") or "").split(",") if d.strip()]

    def ler(imap, desde):
        return [vaga for dominio in dominios for uid, mensagem in alertas.mensagens_novas(imap, desde, dominio, _do_dominio(dominio), _chave)
                for vaga in _ler_mensagem(imap, uid, mensagem, dominio)]
    fila = [vaga for vaga in fontes.rodizio([alertas.com_a_caixa_de_entrada(ler, "newsletters_ultima_verificacao", "os alertas de vagas", fabrica)])
            if fontes.e_nova(vaga)]
    return fontes.avaliar(fila, exigir_pagina=False) if fila else []
