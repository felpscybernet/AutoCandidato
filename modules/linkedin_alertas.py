"""Vagas do LinkedIn pelos alertas que chegam no e-mail. O app nunca entra no LinkedIn: as regras dele proíbem robôs e a conta
pode ser restringida. Ele só lê no Gmail os alertas que o próprio LinkedIn manda, dá uma nota para cada vaga e deixa tudo na
tabela para você abrir e se candidatar no site."""
import email
import html
import imaplib
import re
from datetime import datetime, timedelta
from email import policy

from .utils import print_log, linha_unica, converter_data
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.inbox_monitor as inbox
import modules.notificacoes as notificacoes
import modules.profile_manager as profile_mgr
import modules.vagas_whatsapp as vagas

DIAS_NA_PRIMEIRA_LEITURA = 7
MAX_VAGAS_POR_ALERTA = 15  # Cada vaga custa uma chamada de IA para a nota
TAMANHO_MAXIMO_EMAIL = 300_000
_REMETENTE_DE_ALERTA = re.compile(r"(?i)^jobs?[\w.-]*@(?:[\w-]+\.)*linkedin\.com$")  # jobalerts-noreply@, jobs-listings@...
_LINK_DA_VAGA = re.compile(r"(?i)https?://[^\s<>\"']*linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#\s<>\"']*-)?\d{6,}[^\s<>\"']*")
_SEPARADOR = re.compile(r"^[-=_*\s]{5,}$")
_ROTULO_DO_LINK = re.compile(r"(?i)^(?:ver (?:a )?vaga|view job|candidatar-se|apply)\s*:?$")
# Linhas do cartão da vaga que não são o cargo, a empresa nem o local
_RUIDO = re.compile(r"(?i)^(?:candidatura simplificada|easy apply|promovid[ao]|promoted|novo|new|"
                    r"esta empresa est[aá] contratando.*|this company is actively hiring.*|recrutando ativamente.*|actively recruiting.*|"
                    r"\d+\s+(?:conex\w+|connections?|ex-alun\w+|alumni).*|.*\b(?:candidaturas?|applicants?)\b.*|r\$.*)$")
_ANCORA = re.compile(r"(?is)<a\b[^>]*\bhref=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>")


def _linhas_do_cartao(trecho):
    linhas = []
    for linha in trecho.splitlines():
        linha = linha_unica(linha).strip(" •|")
        if linha and not _SEPARADOR.fullmatch(linha) and not _ROTULO_DO_LINK.fullmatch(linha) and not _RUIDO.fullmatch(linha):
            linhas.append(linha)
    return linhas

def _montar_vaga(linhas, link):
    """Título, empresa e local. Eles vêm em linhas separadas ou em 'Empresa · Local'."""
    partes = [p.strip() for linha in linhas[1:] for p in re.split(r"\s+[·•]\s+", linha) if p.strip()]
    return {"cargo": linhas[0], "empresa": partes[0] if partes else "", "local": partes[1] if len(partes) > 1 else "",
            "link": vagas.link_canonico(link)}

def vagas_do_email(texto):
    """Vagas de um alerta em texto simples: cada cartão termina no link da vaga, e o que está acima dele é a própria vaga."""
    encontradas, vistos, inicio = [], set(), 0
    for achado in _LINK_DA_VAGA.finditer(texto or ""):
        cartao = re.split(r"(?m)^\s*[-=_*]{5,}\s*$", texto[inicio:achado.start()])[-1]
        inicio = achado.end()
        # Antes da primeira vaga vem a apresentação do alerta, separada por uma linha em branco
        ultimo_bloco = _linhas_do_cartao(re.split(r"\n\s*\n", cartao.strip())[-1])
        linhas = ultimo_bloco[:3] if len(ultimo_bloco) >= 2 else _linhas_do_cartao(cartao)[-3:]
        link = vagas.link_canonico(achado.group(0))
        if linhas and link not in vistos:
            vistos.add(link)
            encontradas.append(_montar_vaga(linhas, link))
    return encontradas

def vagas_do_email_html(conteudo):
    """Vagas de um alerta só em HTML: o texto da âncora é o cargo (ou o cartão inteiro), e a empresa vem logo depois."""
    ancoras, encontradas, vistos = list(_ANCORA.finditer(conteudo or "")), [], set()
    for i, ancora in enumerate(ancoras):
        link = vagas.link_canonico(html.unescape(ancora.group(1)))
        fim = ancoras[i + 1].start() if i + 1 < len(ancoras) else len(conteudo)
        # O logotipo também é um link para a vaga, mas sem texto: vale a âncora que tiver o cargo
        cartao = re.sub(r"(?i)</(?:td|tr|p|div|table|h\d)>|<br\s*/?>", "\n", ancora.group(2) + "\n" + conteudo[ancora.end():fim])
        linhas = _linhas_do_cartao(html.unescape(re.sub(r"<[^>]+>", " ", cartao)))
        if _LINK_DA_VAGA.fullmatch(html.unescape(ancora.group(1))) and link not in vistos and _sem_tags(ancora.group(2)) and linhas:
            vistos.add(link)
            encontradas.append(_montar_vaga(linhas[:3], link))
    return encontradas

def _sem_tags(trecho):
    return linha_unica(html.unescape(re.sub(r"<[^>]+>", " ", trecho or "")))

def _vagas_da_mensagem(bruto):
    msg = email.message_from_bytes(bruto, policy=policy.default)
    parte = msg.get_body(preferencelist=("plain", "html"))
    if parte is None:
        return []
    return vagas_do_email_html(parte.get_content()) if parte.get_content_type() == "text/html" else vagas_do_email(parte.get_content())

def _baixar_email(imap, uid):
    status, resposta = imap.uid("FETCH", uid, f"(BODY.PEEK[HEADER] BODY.PEEK[TEXT]<0.{TAMANHO_MAXIMO_EMAIL}>)")
    if status != "OK":
        return b""
    return inbox.juntar_cabecalho_e_texto(resposta)  # O cabeçalho sempre antes do texto, na ordem que o servidor mandar

def mensagens_novas(imap, desde, remetente, aceitar, chave):
    """[(uid, mensagem)] dos e-mails de `remetente` que o app ainda não leu. Só o cabeçalho é aberto para decidir: `aceitar` deixa de fora o resto."""
    status, dados = imap.uid("SEARCH", None, "SINCE", inbox.data_imap(desde), "FROM", f'"{remetente}"')
    uids = [u.decode() if isinstance(u, bytes) else u for u in (dados[0].split() if status == "OK" and dados and dados[0] else [])]
    alertas = []
    for lote in inbox._lotes(uids, inbox.TAMANHO_LOTE):
        status, resposta = imap.uid("FETCH", ",".join(lote), f"(BODY.PEEK[HEADER.FIELDS ({inbox.CABECALHOS})])")
        for uid, cabecalho in inbox._respostas_fetch(resposta) if status == "OK" else []:
            mensagem = inbox.analisar_cabecalhos(uid, cabecalho)
            if aceitar(mensagem) and not cand_db.mensagem_whatsapp_processada(chave(mensagem)):
                alertas.append((uid, mensagem))
    return alertas

def _alertas_novos(imap, desde):
    """Os alertas de vagas ainda não lidos (os outros e-mails do LinkedIn ficam de fora)."""
    return mensagens_novas(imap, desde, "linkedin.com", lambda mensagem: _REMETENTE_DE_ALERTA.match(mensagem["remetente"]), _chave)

def _chave(mensagem):
    return f"linkedin:{mensagem['message_id'] or mensagem['uid']}"

def _ler_alerta(imap, uid, mensagem):
    """Registra as vagas de um alerta. Retorna as que eram novas."""
    lidas = _vagas_da_mensagem(_baixar_email(imap, uid))
    novas = [r for r in (vagas.registrar_vaga_do_linkedin(**v) for v in lidas[:MAX_VAGAS_POR_ALERTA]) if r]
    if lidas:
        print_log(f"LinkedIn: alerta com {len(lidas)} vaga(s), {len(novas)} nova(s).")
    else:
        print_log(f"LinkedIn: não reconheci as vagas do e-mail '{mensagem['assunto'][:80]}' (o formato pode ter mudado).")
    cand_db.marcar_mensagem_whatsapp(_chave(mensagem))
    return novas

def _avisar(novas):
    abertas = [v for v in novas if v["decisao"] == vagas.INSCRICAO_LINK]
    if not abertas:
        return
    melhor = max(abertas, key=lambda v: v["compatibilidade"] or 0)
    nota = f" (nota {melhor['compatibilidade']})" if melhor["compatibilidade"] is not None else ""
    notificacoes.notificar("🔗 Vagas novas do LinkedIn", f"{len(abertas)} vaga(s) nova(s) na página WhatsApp do app.\nA melhor: "
                           f"{melhor['cargo'] or 'Vaga'}" + (f" — {melhor['empresa']}" if melhor["empresa"] else "") + f"{nota}\n{melhor['link']}")

def com_a_caixa_de_entrada(ler, meta, descricao, fabrica=imaplib.IMAP4_SSL):
    """Abre o Gmail do perfil ativo só para leitura e chama ler(imap, desde). Retorna a lista que ela devolver."""
    cfg = config_mgr.get_config()
    usuario = inbox._dados_perfil_ativo_email()
    nome, dados = inbox._dados_perfil_por_email(usuario)
    senha = profile_mgr.obter_senha_perfil(nome, dados) if dados else None
    if not senha and not inbox.gmail_oauth.conectado(usuario):
        return []
    chave_meta = f"{meta}:{usuario}"
    ultima = converter_data(cand_db.meta_obter(chave_meta))
    desde = ultima - timedelta(days=1) if ultima else datetime.now() - timedelta(days=DIAS_NA_PRIMEIRA_LEITURA)
    novas = []
    try:
        imap = inbox.conectar(cfg.get("imap_servidor") or "imap.gmail.com", usuario, senha, fabrica)
        try:
            status, _ = imap.select("INBOX", readonly=True)  # readonly: nada é marcado como lido
            if status != "OK":
                raise imaplib.IMAP4.error("não foi possível abrir a caixa de entrada")
            novas = ler(imap, desde)
            cand_db.meta_salvar(chave_meta, cand_db.agora())
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    except imaplib.IMAP4.error as e:
        print_log(f"Falha ao ler {descricao} em {usuario}: {e}")
    except OSError as e:
        print_log(f"Sem conexão para ler {descricao}: {e}")
    return novas

def verificar_alertas(fabrica=imaplib.IMAP4_SSL):
    """Lê no Gmail do perfil ativo os alertas do LinkedIn que ainda não viu. Retorna as vagas novas."""
    if not config_mgr.get_config().get("linkedin_alertas_ativo", True):
        return []

    def ler(imap, desde):
        return [vaga for uid, mensagem in _alertas_novos(imap, desde) for vaga in _ler_alerta(imap, uid, mensagem)]
    novas = com_a_caixa_de_entrada(ler, "linkedin_ultima_verificacao", "os alertas do LinkedIn", fabrica)
    _avisar(novas)
    return novas
