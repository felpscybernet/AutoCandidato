"""Plano de estudos da semana: 7 dias de tarefas curtas de TI (até 30 minutos por dia), montadas com o que o app já sabe: os cartões de hoje do
Treino técnico, os próximos passos da Trilha de carreira e as tecnologias do Radar que o seu currículo não cita. Você marca o que fez e o app
conta os dias seguidos. Sem IA e sem internet; o plano e as marcas ficam no banco (meta), só neste computador."""
import json
from datetime import date, timedelta
from itertools import zip_longest

import modules.candidaturas as cand_db
import modules.curriculo_ia as curriculo_ia
import modules.profile_manager as profile_mgr
import modules.radar_ti as radar_ti
import modules.treino_tecnico as treino
import modules.trilha_carreira as trilha

CHAVE_PLANO = "plano_estudos:plano"
CHAVE_FEITAS = "plano_estudos:feitas:"  # + AAAA-MM-DD: a lista (JSON) dos ids marcados naquele dia
DIAS = 7
MAX_CARTOES = 5  # Por dia
MIN_POR_CARTAO = 2
MIN_DO_TEMA = 15  # Uma tarefa da Trilha ou do Radar. 5 cartões + 1 tema = 25 minutos, dentro dos 30 do dia
TEMAS_POR_FONTE = 3


def _texto_do_curriculo():
    try:
        return curriculo_ia.obter_texto_curriculo(profile_mgr.get_active_profile_data("curriculo_path")) or ""
    except Exception:  # Sem currículo legível o radar só não sabe o que você já cita
        return ""


def _temas(curriculo):
    """Tarefas de estudo, em revezamento: um passo da Trilha, uma tecnologia do Radar que falta no currículo, outro passo..."""
    passos = [i for _, i in trilha.itens() if not trilha.feito(i[0])][:TEMAS_POR_FONTE]
    da_trilha = [{"id": "trilha:" + i[0], "texto": "Trilha: " + i[2], "min": MIN_DO_TEMA, "link": trilha.link_de_estudo(i)} for i in passos]
    try:
        radar = radar_ti.radar(texto_do_curriculo=curriculo)
    except Exception:  # Sem o radar o plano sai só com o resto
        radar = {"cedo": True, "itens": []}
    faltam = [] if radar["cedo"] else [i["nome"] for i in radar["itens"] if not i["tenho"]][:TEMAS_POR_FONTE]
    do_radar = [{"id": "radar:" + nome, "texto": "Radar: estudar " + nome, "min": MIN_DO_TEMA, "link": radar_ti.trilha(nome)[0][1]} for nome in faltam]
    return [t for par in zip_longest(da_trilha, do_radar) for t in par if t]


def _lista(inicio, dias):
    return [(inicio + timedelta(days=i), tarefas) for i, tarefas in enumerate(dias)]


def gerar(hoje=None, texto_do_curriculo=None):
    """Monta e guarda o plano dos 7 dias a partir de hoje: por dia, o treino (se há cartão para hoje) e um tema de estudo.
    Devolve [(data, [tarefa])]; cada tarefa é {'id', 'texto', 'min', 'link'}. Sem Radar ou sem Trilha, sai só com o que existe."""
    hoje = hoje or date.today()
    temas = _temas(_texto_do_curriculo() if texto_do_curriculo is None else texto_do_curriculo)
    cartoes = min(MAX_CARTOES, treino.resumo()["para_hoje"])
    do_treino = [{"id": "treino", "texto": f"Treino técnico: revisar {cartoes} " + ("cartão" if cartoes == 1 else "cartões"),
                  "min": cartoes * MIN_POR_CARTAO, "link": ""}] if cartoes else []
    dias = [do_treino + ([temas[i % len(temas)]] if temas else []) for i in range(DIAS)]
    cand_db.meta_salvar(CHAVE_PLANO, json.dumps({"inicio": hoje.isoformat(), "dias": dias}))
    return _lista(hoje, dias)


def _guardado(hoje):
    """O plano guardado, se ainda cobre hoje; senão None. Só lê."""
    try:
        guardado = json.loads(cand_db.meta_obter(CHAVE_PLANO) or "")
        inicio = date.fromisoformat(guardado["inicio"])
        if 0 <= (hoje - inicio).days < DIAS:
            return _lista(inicio, guardado["dias"])
    except (ValueError, KeyError, TypeError):  # Ainda sem plano, ou guardado em outro formato
        pass
    return None


def plano_atual(hoje=None):
    """O plano guardado, se ainda cobre hoje; senão monta um novo a partir de hoje. [(data, [tarefa])] dos 7 dias.
    Montar lê as vagas para o Radar: com muitas vagas pode levar alguns segundos (a janela do plano faz isso ao abrir)."""
    hoje = hoje or date.today()
    return _guardado(hoje) or gerar(hoje)


def feitas(dia):
    """Os ids das tarefas marcadas como feitas naquele dia (um date)."""
    try:
        return set(json.loads(cand_db.meta_obter(CHAVE_FEITAS + dia.isoformat()) or "[]"))
    except (ValueError, TypeError):
        return set()


def marcar(dia, tarefa_id, valor=True):
    """Marca (ou desmarca) a tarefa como feita naquele dia."""
    ids = feitas(dia)
    if valor:
        ids.add(tarefa_id)
    else:
        ids.discard(tarefa_id)
    cand_db.meta_salvar(CHAVE_FEITAS + dia.isoformat(), json.dumps(sorted(ids)))


def progresso(plano):
    """(tarefas feitas, total) da semana do plano."""
    feitas_n = total = 0
    for dia, tarefas in plano:
        ids = feitas(dia)
        total += len(tarefas)
        feitas_n += sum(t["id"] in ids for t in tarefas)
    return feitas_n, total


def sequencia(hoje=None):
    """Quantos dias seguidos, até hoje, tiveram ao menos uma tarefa feita. Hoje ainda sem nenhuma não quebra a sequência."""
    dia = hoje or date.today()
    if not feitas(dia):
        dia -= timedelta(days=1)
    n = 0
    while feitas(dia):
        n += 1
        dia -= timedelta(days=1)
    return n


def tarefa_de_hoje(hoje=None):
    """O texto curto da primeira tarefa de hoje que ainda falta fazer, ou '' (sem plano para hoje, nada a estudar ou tudo feito).
    Só lê o plano guardado (uns 10 ms) e não monta nada: quem monta é a janela do plano ou plano_atual()."""
    hoje = hoje or date.today()
    feitas_hoje = feitas(hoje)
    for dia, tarefas in _guardado(hoje) or []:
        if dia == hoje:
            return next((t["texto"] for t in tarefas if t["id"] not in feitas_hoje), "")
    return ""
