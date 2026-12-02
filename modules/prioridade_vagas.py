"""Prioridade das vagas: quando o limite do dia não dá para todas, saem primeiro as melhores, não as que chegaram antes.
Soma a nota de compatibilidade com o tipo de vaga, a região e o que as respostas reais às suas candidaturas já mostraram."""
import re

from .utils import contem_palavra, remover_acentos
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.config_manager as config_mgr
import modules.logistica_vaga as logistica
import modules.prazos_vaga as prazos

NOTA_SEM_IA = 50  # Vaga sem nota fica no meio da fila
MINIMO_DE_ENVIOS_PARA_HISTORICO = 5  # Com menos que isso, a taxa de resposta ainda não diz nada
MAXIMO_DO_HISTORICO = 10


def _regiao(vaga, cfg):
    texto = f"{vaga.get('local') or ''}\n{vaga.get('texto') or ''}"
    return next((r.strip() for r in (cfg.get("regioes_preferidas") or "").split(",") if r.strip() and contem_palavra(texto, r.strip())), None)

_SO_PCD = re.compile(r"(?<!\w)(?:pcds?|p\.c\.d\.?|pessoas? com deficiencia|deficientes?)(?!\w)")
_TAMBEM = re.compile(r"(?<!\w)(?:tambem|inclusive|e pcd|nao pcd)(?!\w)")

def so_para_pcd(cargo):
    """O título diz que a vaga é para PcD ('Atendente de Loja - PCD', 'Vaga Exclusiva Para PCD', 'Afirmativa para Pessoa com
    Deficiência'). Não conta 'também para PcD'. No texto do anúncio quase toda vaga grande diz que aceita PcD, então só o título vale."""
    titulo = remover_acentos(cargo or "").lower()
    return bool(_SO_PCD.search(titulo)) and not _TAMBEM.search(titulo)

def ajuste_so_pcd(vaga, cfg):
    """Pontos a menos para a vaga só para PcD, se você não marcou que é PcD (0 se não se aplica)."""
    if cfg.get("sou_pcd") or not so_para_pcd(vaga.get("cargo")):
        return 0
    return int(cfg.get("penalidade_so_pcd", 0) or 0)

def ajuste_do_historico(categoria):
    """Pontos a mais (ou a menos) para o tipo de vaga que responde mais (ou menos) que a média das suas candidaturas."""
    taxas = cand_db.desempenho(semanas=1)["por_tipo"]
    total, respondidas = sum(t[1] for t in taxas), sum(t[2] for t in taxas)
    do_tipo = next((t for t in taxas if t[0] == categoria), None)
    if not do_tipo or do_tipo[1] < MINIMO_DE_ENVIOS_PARA_HISTORICO or not total:
        return 0
    diferenca = round(100 * (do_tipo[2] / do_tipo[1] - respondidas / total))
    return max(-MAXIMO_DO_HISTORICO, min(MAXIMO_DO_HISTORICO, diferenca))

def calcular(vaga, nota, cfg=None):
    """(prioridade, explicação dos pontos) de uma vaga."""
    cfg = cfg or config_mgr.get_config()
    pontos = NOTA_SEM_IA if nota is None else nota
    fatores = [f"nota {nota}" if nota is not None else f"sem nota ({NOTA_SEM_IA})"]
    categoria = vaga.get("categoria") or ""
    bonus = int(cfg.get(f"prioridade_{categorias.CHAVES[categoria]}", 0) or 0) if categoria in categorias.CHAVES else 0
    if bonus:
        pontos += bonus
        fatores.append(f"{categoria} {bonus:+d}")
    regiao = _regiao(vaga, cfg)
    if regiao:
        bonus = int(cfg.get("bonus_regiao", 0) or 0)
        pontos += bonus
        fatores.append(f"{regiao} {bonus:+d}")
    bonus = int(cfg.get("bonus_urgente", 0) or 0) if vaga.get("urgente") else 0
    if bonus:
        pontos += bonus
        fatores.append(f"urgente {bonus:+d}")
    dias = prazos.dias_restantes(vaga.get("prazo"))
    bonus = int(cfg.get("bonus_prazo", 0) or 0) if dias is not None and 0 <= dias <= prazos.DIAS_DE_PRAZO_CURTO else 0
    if bonus:
        pontos += bonus
        fatores.append(f"prazo curto {bonus:+d}")
    distancia = logistica.estimar(vaga, cfg)
    bonus = int(cfg.get("penalidade_distancia", 0) or 0) if distancia and distancia["longe"] else 0
    if bonus:
        pontos += bonus
        fatores.append(f"longe de casa {bonus:+d}")
    bonus = ajuste_so_pcd(vaga, cfg)
    if bonus:
        pontos += bonus
        fatores.append(f"só para PcD {bonus:+d} (se você for PcD, ligue 'sou_pcd' em Configurações)")
    historico = ajuste_do_historico(categoria) if categoria else 0
    if historico:
        pontos += historico
        fatores.append(f"respostas reais {historico:+d}")
    return max(0, pontos), ", ".join(fatores)
