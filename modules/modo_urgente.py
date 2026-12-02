"""Ritmo da busca: Urgente, Equilibrado e Seletivo, com um clique e desfeito com outro. Cada ritmo muda de uma vez a nota mínima, o envio
automático, o limite do dia, os follow-ups e a carta sob medida. A proteção da conta do WhatsApp (horário, limite por hora, pausas) e as
travas de segurança (vaga duvidosa, golpe, instrução escondida) nunca mudam: urgente não quer dizer arriscado. Os valores de antes ficam
guardados, e 'Voltar ao que era' devolve tudo como estava."""
import json

from .utils import print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr

URGENTE, EQUILIBRADO, SELETIVO = "Urgente", "Equilibrado", "Seletivo"
RITMOS = {
    URGENTE: {"nota_minima_envio_automatico": 35, "limite_envios_automaticos_dia": 25, "carta_sob_medida_automatica": True, "followup_dias": 4,
              "followup_max": 2, "robo_responder_sozinho": True, "nota_minima_fontes": 30},
    EQUILIBRADO: {"nota_minima_envio_automatico": 50, "limite_envios_automaticos_dia": 15, "carta_sob_medida_automatica": True, "followup_dias": 7,
                  "followup_max": 1, "nota_minima_fontes": 40},
    SELETIVO: {"nota_minima_envio_automatico": 65, "limite_envios_automaticos_dia": 8, "carta_sob_medida_automatica": True, "followup_dias": 7,
               "followup_max": 1, "nota_minima_fontes": 55},
}
DESCRICOES = {URGENTE: "Mais vagas saem sozinhas (nota mínima 35, até 25 por dia), follow-up em 4 dias e o robô responde o simples sozinho.",
              EQUILIBRADO: "O meio-termo: nota mínima 50, até 15 por dia, follow-up em 7 dias.",
              SELETIVO: "Só as vagas que combinam muito (nota mínima 65, até 8 por dia)."}
NUNCA_MUDAM = ("segurar_duvidosas", "whatsapp_hora_inicio", "whatsapp_hora_fim", "whatsapp_pausa_horas", "filtro_golpe_ativo")
_CHAVE_ANTERIOR, _CHAVE_ATUAL = "ritmo:anterior", "ritmo:atual"


def atual():
    return cand_db.meta_obter(_CHAVE_ATUAL) or ""

def aplicar(ritmo, cfg=None):
    """Muda as configurações do ritmo e guarda as de antes (só da primeira vez: trocar de ritmo não perde o original). Retorna o que mudou."""
    if ritmo not in RITMOS:
        raise ValueError(f"Ritmo desconhecido: {ritmo}")
    cfg = cfg if cfg is not None else config_mgr._current_config
    novos = {chave: valor for chave, valor in RITMOS[ritmo].items() if chave in config_mgr.DEFAULT_CONFIG and chave not in NUNCA_MUDAM}
    if not cand_db.meta_obter(_CHAVE_ANTERIOR):
        cand_db.meta_salvar(_CHAVE_ANTERIOR, json.dumps({chave: cfg.get(chave, config_mgr.DEFAULT_CONFIG[chave]) for chave in novos}, ensure_ascii=False))
    mudou = {chave: valor for chave, valor in novos.items() if cfg.get(chave) != valor}
    cfg.update(novos)
    config_mgr.salvar_configuracoes_internamente()
    cand_db.meta_salvar(_CHAVE_ATUAL, ritmo)
    print_log(f"Ritmo da busca: {ritmo}. Mudou: {', '.join(mudou) or 'nada (já estava assim)'}.")
    return mudou

def desfazer(cfg=None):
    """Devolve as configurações de antes do primeiro ritmo. Retorna True se havia o que desfazer."""
    cfg = cfg if cfg is not None else config_mgr._current_config
    guardadas = cand_db.meta_obter(_CHAVE_ANTERIOR)
    if not guardadas:
        return False
    cfg.update(json.loads(guardadas))
    config_mgr.salvar_configuracoes_internamente()
    cand_db.meta_salvar(_CHAVE_ANTERIOR, "")
    cand_db.meta_salvar(_CHAVE_ATUAL, "")
    print_log("Ritmo da busca: as configurações voltaram ao que eram.")
    return True
