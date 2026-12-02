"""Prontidão dos robôs: o que já funcionou de verdade no seu uso e o que ainda não foi provado. É a 'homologação assistida' e o 'modo
observador' que as IAs pediram em 05/11/2026 (IA-1 #4, IA-2 #9 e #17, IA-4 #15, Claude #13): em vez de mais testes com páginas falsas, as
provas do seu próprio uso, lidas do banco, e o modo de cada robô (desligado, esperando você ou sozinho). Só lê: não abre o WhatsApp, não entra
no LinkedIn e não manda nada."""
from datetime import datetime, timedelta

from .utils import converter_data
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr

PROVADO, NUNCA, ATENCAO, DESLIGADO = "provado", "nunca", "atencao", "desligado"
SIMBOLOS = {PROVADO: "✅", NUNCA: "🟡", ATENCAO: "⚠", DESLIGADO: "⏸"}
DIAS_PARA_ESTAR_EM_DIA = 3  # O que funcionou há mais tempo que isso aparece como 'faz tempo'


def _consulta(sql, parametros=()):
    with cand_db._conexao() as con:
        return con.execute(sql, parametros).fetchall()

def _um(sql, parametros=()):
    linhas = _consulta(sql, parametros)
    return tuple(linhas[0]) if linhas else ()

def _quando(texto):
    data = converter_data(texto) if texto else None
    return f"{data:%d/%m às %H:%M}" if data else ""

def _recente(texto, momento):
    data = converter_data(texto) if texto else None
    return bool(data) and momento - data <= timedelta(days=DIAS_PARA_ESTAR_EM_DIA)

def _vezes(n, singular, plural=None):
    return f"{n} {singular if n == 1 else (plural or singular + 's')}"


# --- Cada robô ---
def _whatsapp(cfg, momento):
    canario = cand_db.meta_obter("whatsapp_canario") or ""
    quando, _, resultado = canario.partition(" | ")
    conversa = (cfg.get("nome_grupo_vagas") or "").strip()
    lidas = _um("SELECT COUNT(*) FROM vagas_recebidas WHERE origem = ?", (conversa,))[0] if conversa else 0
    if not canario:
        return NUNCA, "Leitura das vagas do WhatsApp", "o WhatsApp do app ainda não abriu"
    detalhe = f"última abertura {_quando(quando)}: {resultado}" + (f"; {_vezes(lidas, 'vaga lida', 'vagas lidas')} da conversa '{conversa}'" if conversa else "")
    completo = resultado.startswith(tuple(f"{n} de {n} " for n in range(1, 20)))
    situacao = PROVADO if completo and _recente(quando, momento) else ATENCAO
    return situacao, "Leitura das vagas do WhatsApp", detalhe + ("" if completo else ". Faltam partes da página: o WhatsApp Web pode ter mudado")

def _envios(canal, nome):
    def item(cfg, momento):
        total, ultimo = _um("SELECT COUNT(*), MAX(enviado_em) FROM registro_envios WHERE canal = ?", (canal,)) or (0, "")
        if not total:
            return NUNCA, nome, "nenhum currículo enviado por aqui ainda"
        return PROVADO, nome, f"{_vezes(total, 'currículo enviado', 'currículos enviados')}, o último em {_quando(ultimo)}"
    return item

def _respostas(cfg, momento):
    total, ultima = _um("SELECT COUNT(*), MAX(data) FROM eventos WHERE tipo = 'resposta'") or (0, "")
    verificou = _quando(next((v for _, v in _metas("inbox_ultima_verificacao:")), ""))
    if not total:
        return NUNCA, "Respostas dos recrutadores", "nenhuma resposta registrada ainda" + (f" (o e-mail foi conferido {verificou})" if verificou else "")
    return PROVADO, "Respostas dos recrutadores", (f"{_vezes(total, 'resposta registrada', 'respostas registradas')}, a última em {_quando(ultima)}"
                                                  + (f"; e-mail conferido {verificou}" if verificou else ""))

def _robo_de_respostas(cfg, momento):
    import modules.robo_respostas as robo  # Import local: a prontidão não carrega o robô sem precisar
    contagem = dict(_consulta("SELECT situacao, COUNT(*) FROM respostas_robo GROUP BY situacao"))
    sozinhas, voce, esperando = contagem.get(robo.ENVIADA_SOZINHA, 0), contagem.get(robo.ENVIADA_POR_VOCE, 0), contagem.get(robo.ESPERANDO, 0)
    if not cfg.get("robo_preparar_respostas", True):
        return DESLIGADO, "Robô de respostas", "desligado nas Configurações"
    modo = "responde sozinho o simples" if cfg.get("robo_responder_sozinho") else "escreve e espera você enviar (modo ensaio)"
    provas = f"{_vezes(sozinhas, 'resposta enviada sozinha', 'respostas enviadas sozinhas')}, {voce} por você, {esperando} esperando você"
    return (PROVADO if sozinhas or voce else NUNCA), "Robô de respostas", f"{modo}: {provas}"

def _post_do_linkedin(cfg, momento):
    import modules.linkedin_automacao as linkedin  # Imports locais: só este item precisa
    import modules.post_linkedin as post_linkedin
    total, ultimo = _um("SELECT COUNT(*), MAX(publicado_em) FROM posts_linkedin WHERE status = ?", (post_linkedin.PUBLICADO,)) or (0, "")
    if not cfg.get("post_ativo", True):
        return DESLIGADO, "Post do LinkedIn", "desligado nas Configurações"
    conectada, errada = linkedin.conta_conectada(), linkedin.conta_errada(cfg)
    if errada:
        return ATENCAO, "Post do LinkedIn", f"{linkedin.texto_conta_errada(errada)}. O robô não publica até lá"
    entrou = cand_db.meta_obter(linkedin.META_ENTROU) or ""
    conta = (f"janela na conta linkedin.com/in/{conectada}" if conectada else
             f"você entrou pela janela do app em {_quando(entrou)}, mas não deu para saber a conta" if entrou else
             "não se sabe em qual conta a janela do LinkedIn do app está, e o post não sai sozinho até lá: clique em Entrar (ou Trocar de "
             "conta) em Configurações > LinkedIn")
    publicados = f"{_vezes(total, 'post publicado', 'posts publicados')}" + (f", o último em {_quando(ultimo)}" if total else "")
    return (PROVADO if total and conectada else ATENCAO if total else NUNCA), "Post do LinkedIn", f"{publicados}; {conta}"

def _candidatura_do_linkedin(cfg, momento):
    enviadas = _um("SELECT COUNT(*) FROM vagas_recebidas WHERE motivo LIKE 'Candidatura simplificada enviada%'")[0]
    alertas = _um("SELECT COUNT(*) FROM mensagens_whatsapp WHERE message_id LIKE 'linkedin:%'")[0]
    if not cfg.get("linkedin_auto_ativo", False):
        return DESLIGADO, "Candidatura simplificada do LinkedIn", "desligada nas Configurações (o LinkedIn pode restringir a conta)"
    import modules.linkedin_automacao as linkedin  # Import local: só este item precisa
    if linkedin.em_ensaio(cfg):
        seguidos = linkedin.ensaios_seguidos()
        if seguidos >= linkedin.ENSAIOS_PARA_VALER:
            return PROVADO, "Candidatura simplificada do LinkedIn", (
                f"em ensaio: foi até o botão Enviar candidatura em {seguidos} vagas seguidas, sem erro, e não enviou. Para enviar de verdade: "
                "Configurações > LinkedIn > Candidatura simplificada: Valendo")
        if not alertas:
            return NUNCA, "Candidatura simplificada do LinkedIn", ("em ensaio, mas nenhum e-mail de alerta de vagas do LinkedIn chegou: sem alerta, "
                                                                  "não há vaga para ensaiar. Crie um alerta de vagas no LinkedIn")
        return NUNCA, "Candidatura simplificada do LinkedIn", (
            f"em ensaio: {seguidos} de {linkedin.ENSAIOS_PARA_VALER} ensaios seguidos sem erro (o robô vai até o botão Enviar candidatura e para)")
    if not enviadas:
        motivo = ("nenhum e-mail de alerta de vagas do LinkedIn chegou: sem alerta, não há vaga para o robô. Crie um alerta de vagas no LinkedIn"
                  if not alertas else f"{_vezes(alertas, 'alerta lido', 'alertas lidos')}, nenhuma candidatura enviada ainda")
        return NUNCA, "Candidatura simplificada do LinkedIn", motivo
    return PROVADO, "Candidatura simplificada do LinkedIn", f"{_vezes(enviadas, 'candidatura enviada', 'candidaturas enviadas')} pelo robô"

def _sites(cfg, momento):
    ultima = cand_db.meta_obter("fontes_ultima_verificacao") or ""
    recusaram = sorted(chave.split(":", 1)[1] for chave, _ in _metas("site_recusou:"))
    if not ultima:
        return NUNCA, "Sites de vagas", "ainda não leu os sites"
    detalhe = f"lidos {_quando(ultima)}" + (f"; recusam o app (ele tenta de novo a cada 24 horas): {', '.join(recusaram)}" if recusaram else "")
    return (PROVADO if _recente(ultima, momento) else ATENCAO), "Sites de vagas", detalhe

def _telegram(cfg, momento):
    import os
    if not ((cfg.get("telegram_token") or os.environ.get("TELEGRAM_BOT_TOKEN")) and cfg.get("telegram_chat_id")):
        return DESLIGADO, "Avisos pelo Telegram", "não configurado: os avisos vão por e-mail (e no canto da tela)"
    return PROVADO, "Avisos pelo Telegram", "configurado"

def _copia(cfg, momento):
    ultima = cand_db.meta_obter("ultimo_backup") or ""
    if not ultima:
        return NUNCA, "Cópia de segurança do banco", "nenhuma cópia ainda"
    return (PROVADO if _recente(ultima, momento) else ATENCAO), "Cópia de segurança do banco", f"a última em {_quando(ultima)}"

def _metas(prefixo):
    return _consulta("SELECT chave, valor FROM meta WHERE chave LIKE ?", (prefixo + "%",))

ITENS = (_whatsapp, _envios("E-mail", "Currículo por e-mail"), _envios("WhatsApp", "Currículo pelo WhatsApp"), _respostas, _robo_de_respostas,
         _post_do_linkedin, _candidatura_do_linkedin, _sites, _telegram, _copia)


def itens(momento=None, cfg=None):
    """[(situação, nome, detalhe)] de cada robô. Um item que não deu para ler vira aviso, sem atrapalhar os outros."""
    momento, cfg = momento or datetime.now(), cfg or config_mgr.get_config()
    resultado = []
    for item in ITENS:
        try:
            resultado.append(item(cfg, momento))
        except Exception as e:
            resultado.append((ATENCAO, getattr(item, "__name__", "item").strip("_").replace("_", " ").capitalize(), f"não deu para ler ({e.__class__.__name__})"))
    return resultado

def chrome_do_whatsapp():
    """(situação, nome, detalhe) do perfil do WhatsApp do app: em uso pelo monitor, preso por um Chrome esquecido ou livre. Demora uns segundos
    (pergunta ao Windows): chame fora da tela."""
    import modules.manutencao as manutencao  # Imports locais: só esta conferência precisa
    import modules.whatsapp_automation as wpp
    nome = "Chrome do WhatsApp do app"
    try:
        presos = manutencao.chrome_preso((wpp.PASTA_PERFIL,))
    except Exception as e:
        return ATENCAO, nome, f"não deu para conferir ({e.__class__.__name__})"
    if wpp.monitoramento_ativo():
        return PROVADO, nome, "aberto e em uso pelo WhatsApp do app"
    if presos:
        return ATENCAO, nome, ("um Chrome esquecido está segurando o perfil do WhatsApp: o app fecha só ele ao abrir o WhatsApp, ou use "
                               "Ferramentas > Reparar o app")
    return PROVADO, nome, "fechado, e o perfil está livre para abrir"

def texto(resultado):
    return "\n".join(f"{SIMBOLOS[situacao]} {nome}: {detalhe}" for situacao, nome, detalhe in resultado)

LEGENDA = ("✅ funcionou de verdade no seu uso · 🟡 ainda não rodou de verdade · ⚠ precisa de você · ⏸ desligado\n"
           "Modo ensaio: o robô de respostas com 'Enviar sozinho' desligado escreve e espera você; o robô do post sem a chave de publicar "
           "sozinho escreve e espera você clicar em Publicar.")
