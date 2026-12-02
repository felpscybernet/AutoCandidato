"""Conversa de volta com quem manda as vagas (a Rainha, a conversa monitorada no WhatsApp). Sempre um rascunho que você aprova:
- faltou o contato: a vaga dela veio sem e-mail, WhatsApp nem link (no máximo uma por vaga e três por dia);
- o resumo de domingo à noite: quantas vagas ela mandou, a quantas você se candidatou, quantas responderam e o que mais deu resposta;
- a boa notícia, na hora em que uma vaga dela vira entrevista ou proposta.
Tom informal, com emojis. Com o número dela nas configurações, o rascunho sai pelo app com um clique; sem o número, você copia e cola.
O que você aprova sai na hora; o resumo que sai sozinho (chave desligada por padrão) respeita o horário e a pausa dos envios, mas não
gasta o limite de currículos para números desconhecidos."""
from collections import Counter
from datetime import datetime, timedelta

from .utils import print_log, linha_unica, normalizar_telefone, converter_data, FORMATO_DATA_LOG
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr

FALTOU_CONTATO, RESUMO, BOA_NOTICIA = "faltou_contato", "resumo", "boa_noticia"
MAX_FALTOU_POR_DIA = 3
MAX_HORAS_DA_VAGA = 48  # Vaga mais velha que isso (da leitura das mensagens antigas): não adianta perguntar agora
DIA_DO_RESUMO, HORA_DO_RESUMO = 6, 19  # Domingo, a partir das 19h
ENVIADA, DESCARTADA = "enviada", "descartada"


def _cfg():
    return config_mgr.get_config()

def ativo(cfg=None):
    cfg = cfg or _cfg()
    return bool(cfg.get("retorno_ativo", True)) and bool((cfg.get("nome_grupo_vagas") or "").strip())

def fonte(cfg=None):
    """O nome da conversa que manda as vagas (ex.: Rainha)."""
    return ((cfg or _cfg()).get("nome_grupo_vagas") or "").strip()

def tratamento(cfg=None):
    return ((cfg or _cfg()).get("retorno_tratamento") or "Mãe").strip()

def numero(cfg=None):
    return normalizar_telefone((cfg or _cfg()).get("retorno_whatsapp"))

def _da_fonte_vaga(vaga, cfg):
    return bool(vaga) and (vaga.get("origem") or "").strip().lower() == fonte(cfg).lower()

def _da_fonte_candidatura(candidatura, cfg):
    return bool(candidatura) and (candidatura.get("origem") or "").strip().lower() == f"whatsapp ({fonte(cfg)})".lower()

def _nome_da_vaga(empresa, cargo):
    empresa, cargo = linha_unica(empresa), linha_unica(cargo)
    if empresa and cargo:
        return f"de {cargo} da {empresa}"
    return f"da {empresa}" if empresa else f"de {cargo}" if cargo else ""

def _guardar(tipo, chave, texto):
    registro_id = cand_db.retorno_salvar(tipo, chave, texto)
    if registro_id:
        print_log(f"Mensagem de volta para {fonte()} pronta ({tipo.replace('_', ' ')}): veja em O que fazer hoje.")
    return registro_id


# --- Os três rascunhos ---
def faltou_contato(vaga_id):
    """Vaga dela sem e-mail, WhatsApp nem link: rascunho pedindo o print inteiro ou o @ de onde ela viu. Retorna o id ou None."""
    cfg = _cfg()
    vaga = cand_db.obter_vaga_recebida(vaga_id)
    if not ativo(cfg) or not _da_fonte_vaga(vaga, cfg) or cand_db.retornos_hoje(FALTOU_CONTATO) >= MAX_FALTOU_POR_DIA:
        return None
    quando = converter_data(vaga.get("data_mensagem")) or converter_data(vaga.get("recebida_em"))
    if quando and datetime.now() - quando > timedelta(hours=MAX_HORAS_DA_VAGA):
        return None
    nome = _nome_da_vaga(vaga["empresa"], vaga["cargo"])
    texto = (f"{tratamento(cfg)}, essa vaga {nome} veio sem o contato 🙈 Lembra onde você viu? Se foi no Instagram, me manda o print inteiro "
             f"ou o @ da página 🙏" if nome else
             f"{tratamento(cfg)}, uma das vagas que você mandou veio sem o contato 🙈 Lembra onde viu? Me manda o print inteiro 🙏")
    return _guardar(FALTOU_CONTATO, f"vaga:{vaga_id}", texto)

def boa_noticia(candidatura_id, status):
    """Vaga dela virou entrevista ou proposta: a boa notícia na hora. Retorna o id ou None (uma por candidatura e por status)."""
    cfg = _cfg()
    candidatura = cand_db.obter(candidatura_id)
    if status not in (cand_db.ENTREVISTA, cand_db.OFERTA) or not ativo(cfg) or not _da_fonte_candidatura(candidatura, cfg):
        return None
    nome = _nome_da_vaga(candidatura["empresa"], candidatura["vaga"]) or "que você me mandou"
    if status == cand_db.ENTREVISTA:
        texto = f"{tratamento(cfg)}, aquela vaga {nome} que você me mandou me chamou pra entrevista!! 🎉 Obrigado por ficar de olho 💛"
    else:
        texto = f"{tratamento(cfg)}, aquela vaga {nome} que você me mandou me fez uma proposta!! 🏆🎉 Obrigado por tudo 💛"
    return _guardar(BOA_NOTICIA, f"noticia:{candidatura_id}:{status}", texto)

def numeros_da_semana(agora=None, cfg=None):
    """O que ela mandou nos últimos 7 dias e no que deu."""
    cfg = cfg or _cfg()
    agora = agora or datetime.now()
    desde = (agora - timedelta(days=7)).strftime(FORMATO_DATA_LOG)
    vagas = [v for v in cand_db.vagas_recebidas_desde(desde) if _da_fonte_vaga(v, cfg)]
    candidaturas = [c for c in cand_db.candidaturas_desde(desde) if _da_fonte_candidatura(c, cfg)]
    responderam = [c for c in candidaturas if c["status"] in (cand_db.RESPONDEU, cand_db.ENTREVISTA, cand_db.OFERTA, cand_db.RECUSADO)]
    tipos = Counter(c["categoria"] for c in responderam if c.get("categoria"))
    return {"vagas": len(vagas), "candidaturas": len(candidaturas), "responderam": len(responderam),
            "entrevistas": sum(c["status"] in (cand_db.ENTREVISTA, cand_db.OFERTA) for c in candidaturas),
            "sem_contato": sum(v["decisao"] == "Sem contato" for v in vagas), "tipo_que_mais_respondeu": tipos.most_common(1)[0][0] if tipos else ""}

def texto_do_resumo(numeros, cfg=None):
    cfg = cfg or _cfg()
    linhas = [f"Oi, {tratamento(cfg)}! 💛 O resumo da semana das vagas que você me mandou:", f"📨 {numeros['vagas']} vaga(s)",
              f"✅ Me candidatei a {numeros['candidaturas']}", f"💬 {numeros['responderam']} responderam"]
    if numeros["entrevistas"]:
        linhas.append(f"🎉 {numeros['entrevistas']} entrevista(s)!")
    if numeros["tipo_que_mais_respondeu"]:
        linhas.append(f"⭐ O que mais deu resposta: vagas de {numeros['tipo_que_mais_respondeu'].lower()}")
    if numeros["sem_contato"]:
        linhas.append(f"🙈 {numeros['sem_contato']} vieram sem contato: quando der, manda o print inteiro")
    linhas.append("Obrigado por me ajudar! 🙏")
    return "\n".join(linhas)

def talvez_resumo(agora=None):
    """Domingo, a partir das 19h: o rascunho do resumo da semana (uma vez por semana). Com a chave ligada e o número dela, sai sozinho,
    respeitando o horário de envio. Retorna o id do rascunho ou None."""
    cfg = _cfg()
    agora = agora or datetime.now()
    if not ativo(cfg) or agora.weekday() != DIA_DO_RESUMO or agora.hour < HORA_DO_RESUMO:
        return None
    numeros = numeros_da_semana(agora, cfg)
    if not numeros["vagas"]:
        return None  # Semana sem vaga dela: nada a contar
    ano, semana, _ = agora.isocalendar()
    registro_id = _guardar(RESUMO, f"resumo:{ano}-{semana:02d}", texto_do_resumo(numeros, cfg))
    if registro_id and cfg.get("retorno_resumo_sozinho") and numero(cfg):
        enviar(registro_id, sozinho=True)
    return registro_id


# --- Enviar, copiar, descartar ---
_na_fila = set()  # Mensagens que estão na fila do WhatsApp agora: um segundo clique em Enviar não manda de novo

def enviar(registro_id, texto=None, sozinho=False):
    """Manda pelo WhatsApp do app. Retorna (ok, detalhe). Você aprovou: sai na hora. Sozinho (o resumo): respeita o horário e a pausa."""
    import modules.whatsapp_automation as wpp  # Import local: o WhatsApp só é carregado quando precisa
    registro = cand_db.retorno_obter(registro_id)
    if not registro or registro["situacao"]:
        return False, "Essa mensagem já foi enviada ou descartada."
    if registro_id in _na_fila:
        return False, "Essa mensagem já está na fila do WhatsApp: sai em instantes."
    destino = numero()
    if not destino:
        return False, f"Para enviar pelo app, preencha o número de {fonte() or 'quem manda as vagas'} em Configurações > WhatsApp. Ou use Copiar."
    texto = (texto if texto is not None else registro["texto"]).strip()
    if not texto:
        return False, "A mensagem está vazia."
    cand_db.retorno_atualizar(registro_id, texto=texto)

    def concluir(ok, detalhe):
        _na_fila.discard(registro_id)
        if ok:
            cand_db.retorno_atualizar(registro_id, situacao=ENVIADA, resolvida_em=cand_db.agora())
            print_log(f"Mensagem de volta para {fonte()} enviada.")
        else:
            print_log(f"Mensagem de volta para {fonte()} não foi: {detalhe}. Ela continua em O que fazer hoje.")
    _na_fila.add(registro_id)
    try:
        wpp.enfileirar_envio(wpp.EnvioWhatsApp(destino, texto, None, f"Mensagem para {fonte()}", concluir, manual=not sozinho, resposta=True))
    except Exception:
        _na_fila.discard(registro_id)
        raise
    return True, "Na fila do WhatsApp: sai em instantes."

def descartar(registro_id):
    cand_db.retorno_atualizar(registro_id, situacao=DESCARTADA, resolvida_em=cand_db.agora())

def marcar_como_copiada(registro_id):
    """Você copiou para mandar pelo celular: conta como enviada."""
    cand_db.retorno_atualizar(registro_id, situacao=ENVIADA, resolvida_em=cand_db.agora())
