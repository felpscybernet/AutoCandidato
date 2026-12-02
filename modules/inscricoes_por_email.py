"""E-mails da Gupy e dos sites de vagas atualizam as suas inscrições. Quando você se inscreve pelo link, a plataforma manda e-mails
('Recebemos sua candidatura para a vaga de Operador de Caixa - Mercado', 'Você avançou para a próxima etapa', 'Infelizmente não
seguiremos...'). Este módulo só lê e decide: de qual plataforma é o e-mail, se ele fala de uma inscrição (e não é alerta de vagas nem
propaganda), se é só a confirmação de que a inscrição chegou, e de qual candidatura é (pela empresa e pelo cargo). Quem grava é a caixa de
entrada. Ninguém responde esses e-mails: eles vêm de endereços que não leem resposta."""
import re
import unicodedata

PLATAFORMAS = {"gupy.io": "Gupy", "gupy.com.br": "Gupy", "infojobs.com.br": "InfoJobs", "catho.com.br": "Catho", "vagas.com.br": "Vagas.com",
               "solides.com.br": "Sólides", "solides.jobs": "Sólides", "kenoby.com": "Kenoby", "recrutei.com.br": "Recrutei", "pandape.com.br": "Pandapé",
               "abler.com.br": "Abler", "inhire.com.br": "InHire", "inhire.app": "InHire", "bne.com.br": "BNE", "empregos.com.br": "Empregos.com",
               "indeed.com": "Indeed", "linkedin.com": "LinkedIn", "99jobs.com": "99jobs", "trabalhabrasil.com.br": "Trabalha Brasil"}
# Fala de uma inscrição sua (e não de vagas para você ou de dicas)
_DA_INSCRICAO = re.compile(r"\bsua candidatura\b|\bcandidatura (?:para|a vaga|na vaga|recebida|enviada|realizada|foi)\b|\bprocesso seletivo\b|\bsua inscricao\b"
                           r"|\binscricao (?:para|na vaga|recebida|realizada|confirmada)\b|\bproxima etapa\b|\betapa do processo\b|\byour application\b"
                           r"|\bapplication (?:was|for)\b|\bobrigad[oa] por se candidatar\b")
_ALERTA_OU_PROPAGANDA = re.compile(r"\bvagas? (?:para voce|recomendadas|que combinam|abertas para voce)\b|\bnovas vagas\b|\balerta de vagas?\b|\bjobs? (?:for you|alert)\b"
                                   r"|\bdicas? (?:para|de)\b|\batualize (?:o )?seu (?:curriculo|perfil)\b|\bcomplete (?:o )?seu perfil\b|\bnewsletter\b")
# Notificação de rede social (no LinkedIn: posts, curtidas, conexões, aniversários): nunca é de uma inscrição, mesmo que o post fale de
# 'processo seletivo'. Em 07/11 e 10/11/2026 dois e-mails assim viraram candidaturas falsas
_NOTIFICACAO_SOCIAL = re.compile(r"\bpublic(?:ou|aram)\b|\bcompartilh(?:ou|aram|am)\b|\bcomentou\b|\breagi(?:u|ram)\b|\bcurtiu\b|\bmencionou\b"
                                 r"|\bviu (?:o )?seu perfil\b|\bvisualiz(?:ou|aram|acoes)\b|\bnovidades no linkedin\b|\bnovas? conex|\bquer se conectar\b"
                                 r"|\bconvite para se conectar\b|\baniversario\b|\bparabenize\b|\be outras pessoas\b|\bseguidores\b"
                                 r"|\bcommented\b|\breacted\b|\bviewed your profile\b|\bnew connections?\b|\bbirthday\b|\bmentioned you\b")
_SO_CONFIRMACAO = re.compile(r"\brecebemos (?:a )?(?:sua )?candidatura\b|\bcandidatura (?:foi )?(?:recebida|enviada|realizada|concluida|registrada)\b"
                             r"|\bobrigad[oa] por se candidatar\b|\binscricao (?:foi )?(?:recebida|realizada|confirmada)\b|\byour application was (?:sent|received)\b")
_ANDOU = re.compile(r"\bproxima etapa\b|\bavanc|\baprovad|\bconvite\b|\bentrevista\b|\bteste\b|\bdesafio\b|\bdinamica\b|\binfelizmente\b|\bnao (?:seguiremos|avancou)\b"
                    r"|\bencerrad|\bproposta\b|\bselecionad")
_SUFIXOS_DE_EMPRESA = re.compile(r"\b(?:ltda|s\s?/?\s?a|sa|me|epp|eireli|grupo|cia|companhia|comercio|servicos|holding)\b")
_VAGA_E_EMPRESA = (re.compile(r"vaga (?:de |para )?(?P<vaga>[^,\-–|:\n\[\]]{3,80}?)\s*(?:[-–|]|\bna empresa\b|\bna\b|\bno\b|\bda\b|\bdo\b|\bem\b)\s*(?P<empresa>[^,|:\n\[\]!.]{2,60})", re.I),
                   re.compile(r"^\s*\[(?P<empresa>[^\]]{2,60})\]\s*(?:.*?vaga (?:de )?(?P<vaga>[^,|:\n]{3,80}))?", re.I),
                   re.compile(r"^\s*(?P<empresa>[^|:\n]{2,60}?)\s*\|\s*(?P<vaga>[^:|\n]{3,80})", re.I),
                   re.compile(r"(?:candidatura|inscricao|inscrição) (?:para|na vaga de|a vaga de) (?P<vaga>[^,\-–|:\n]{3,80}?)\s*(?:[-–|]|\bna\b|\bno\b|\bem\b)\s*(?P<empresa>[^,|:\n!.]{2,60})", re.I))
_LINK_DE_VAGA = re.compile(r"https?://[\w.-]*(?:gupy\.io|infojobs\.com\.br|catho\.com\.br|vagas\.com\.br|solides\.jobs|linkedin\.com/jobs)[^\s\"'<>)]*", re.I)


def _norm(texto):
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    return " ".join(re.sub(r"[^a-z0-9@./]+", " ", sem_acento.lower()).split())

def plataforma(remetente):
    """O nome da plataforma de vagas que mandou o e-mail ('Gupy'), ou ''."""
    dominio = (remetente or "").rsplit("@", 1)[-1].lower().strip(">").strip()
    for base, nome in PLATAFORMAS.items():
        if dominio == base or dominio.endswith("." + base):
            return nome
    return ""

def notificacao_social(assunto):
    """O assunto é de notificação de rede social ('Fulano publicou...', '... compartilham novidades no LinkedIn')."""
    return bool(_NOTIFICACAO_SOCIAL.search(_norm(assunto)))

def fala_da_inscricao(assunto, corpo="", plataforma=""):
    """O e-mail é sobre uma inscrição sua (e não alerta de vagas, dica, propaganda ou notificação de rede social)? No LinkedIn, que manda
    muitos e-mails com o texto dos posts das pessoas, só o assunto decide."""
    if notificacao_social(assunto) or _ALERTA_OU_PROPAGANDA.search(_norm(assunto)):
        return False
    texto = _norm(assunto if plataforma == "LinkedIn" else f"{assunto}\n{(corpo or '')[:3000]}")
    return bool(_DA_INSCRICAO.search(texto))

def so_confirmacao(assunto, corpo=""):
    """Só a confirmação de que a inscrição chegou ('Recebemos sua candidatura'), sem nenhuma etapa nova."""
    texto = _norm(f"{assunto}\n{(corpo or '')[:3000]}")
    return bool(_SO_CONFIRMACAO.search(texto)) and not _ANDOU.search(texto)

def _empresa_comparavel(nome):
    return " ".join(_SUFIXOS_DE_EMPRESA.sub(" ", _norm(nome)).split())

def _pontos(candidatura, texto):
    """Quanto o e-mail parece desta candidatura: a empresa escrita (4) e o cargo (3, ou 2 se a maior parte das palavras aparece)."""
    pontos, motivos = 0, []
    empresa = _empresa_comparavel(candidatura.get("empresa"))
    if len(empresa) >= 3 and re.search(rf"(?<![a-z0-9]){re.escape(empresa)}(?![a-z0-9])", texto):
        pontos += 4
        motivos.append(f"cita a empresa {candidatura.get('empresa')}")
    vaga = _norm(candidatura.get("vaga"))
    palavras = [p for p in vaga.split() if len(p) >= 4]
    if len(vaga) >= 4 and vaga in texto:
        pontos += 3
        motivos.append(f"cita o cargo {candidatura.get('vaga')}")
    elif palavras and sum(p in texto for p in palavras) / len(palavras) >= 0.6:
        pontos += 2
        motivos.append(f"cita o cargo {candidatura.get('vaga')}")
    return pontos, motivos

def candidatura_do_email(assunto, corpo, candidaturas):
    """(candidatura, motivo) do e-mail, ou (None, ''). Precisa da empresa e do cargo, ou da empresa quando ela só tem uma inscrição aberta.
    Empate entre duas candidaturas: não escolhe (melhor criar uma nova do que mudar a errada)."""
    texto = _norm(f"{assunto}\n{(corpo or '')[:4000]}")
    notas = sorted(((*_pontos(c, texto), c) for c in candidaturas), key=lambda n: -n[0])
    notas = [n for n in notas if n[0]]
    if not notas:
        return None, ""
    melhor = notas[0]
    segunda = notas[1][0] if len(notas) > 1 else 0
    com_a_empresa = [n for n in notas if n[0] >= 4]
    if melhor[0] >= 6 and melhor[0] - segunda >= 2:
        return melhor[2], "; ".join(melhor[1])
    if melhor[0] >= 4 and len(com_a_empresa) == 1 and segunda < 4:
        return melhor[2], "; ".join(melhor[1])
    return None, ""

def vaga_e_empresa(assunto, corpo=""):
    """(vaga, empresa) escritas no assunto (ou no começo do texto), para registrar uma inscrição que o app ainda não conhecia."""
    for texto in (assunto or "", (corpo or "")[:600]):
        for padrao in _VAGA_E_EMPRESA:
            achado = padrao.search(texto)
            if achado:
                vaga = " ".join((achado.groupdict().get("vaga") or "").split()).strip(" -–|:")
                empresa = " ".join((achado.groupdict().get("empresa") or "").split()).strip(" -–|:")
                if vaga or empresa:
                    return vaga[:80], empresa[:60]
    return "", ""

def link_da_vaga(corpo):
    achado = _LINK_DE_VAGA.search(corpo or "")
    return achado.group(0).rstrip(".,;") if achado else ""


# --- Inscrição que não foi confirmada ---
DIAS_ATE_CONFERIR, DIAS_ATE_DESISTIR = 2, 10

def plataforma_do_link(link):
    """'Gupy' para https://empresa.gupy.io/jobs/123, ou ''."""
    from urllib.parse import urlparse
    try:
        return plataforma(urlparse(link if "//" in (link or "") else f"https://{link}").hostname or "")
    except ValueError:
        return ""

def sem_confirmacao(candidaturas, agora):
    """Função pura: [(candidatura, plataforma)] das inscrições pelo link de uma plataforma que manda confirmação, feitas há 2 a 10 dias,
    ainda 'Enviado' e sem comprovante (nem o e-mail da plataforma nem um protocolo anotado por você)."""
    from datetime import datetime, timedelta
    de, ate = (agora - timedelta(days=DIAS_ATE_DESISTIR)).strftime("%Y-%m-%d %H:%M:%S"), (agora - timedelta(days=DIAS_ATE_CONFERIR)).strftime("%Y-%m-%d %H:%M:%S")
    achadas = []
    for c in candidaturas:
        destinatario = c.get("destinatario") or ""
        if not destinatario.startswith("link:") or c.get("status") != "Enviado" or c.get("comprovante") or not de <= (c.get("criado_em") or "") <= ate:
            continue
        nome = plataforma_do_link(destinatario[len("link:"):])
        if nome and nome not in ("LinkedIn", "Indeed"):  # Estas nem sempre mandam e-mail de confirmação
            achadas.append((c, nome))
    return achadas
