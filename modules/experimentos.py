"""Teste A/B das mensagens. Você não sabe se a legenda curta do WhatsApp traz mais resposta que a longa, e olhar o passado não separa o efeito
do texto (mudou a vaga, a empresa, o canal). Só um sorteio separa: para um tipo de vaga, cada envio pelo WhatsApp sorteia a versão A (o seu
modelo de hoje) ou a B (a que você quer testar), em blocos de dois (a cada dois envios, um de cada), com uma semente por experimento para o
sorteio ser repetível. A resposta conta se chegar em até 7 dias. O resultado é bayesiano (Beta-Binomial, priori Beta(1,1)): 'chance de a B
ser melhor: 83%', ou 'dados ainda insuficientes' até 30 envios maduros por versão. Um experimento ativo por tipo de vaga. Só biblioteca
padrão."""
import random
from datetime import datetime, timedelta

from .utils import FORMATO_DATA_LOG, linha_unica, print_log
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr

LEGENDA_WHATSAPP = "legenda_whatsapp"
ATIVO, PAUSADO, ENCERRADO = "ativo", "pausado", "encerrado"
DIAS_PARA_RESPOSTA, MINIMO_POR_VERSAO, AMOSTRAS = 7, 30, 20000
_CHAVE_DO_MODELO = {"TI": "ti", "Administrativo": "administrativo", "Atendimento": "atendimento", "Operacional": "operacional"}


def modelo_atual(categoria, cfg=None):
    """O modelo de legenda que o app usa hoje para esse tipo de vaga (a versão A)."""
    cfg = cfg or config_mgr.get_config()
    chave = _CHAVE_DO_MODELO.get(categoria)
    return (cfg.get(f"mensagem_whatsapp_{chave}") if chave else "") or cfg.get("mensagem_whatsapp_curriculo") or config_mgr.DEFAULT_CONFIG["mensagem_whatsapp_curriculo"]

def criar(categoria, texto_b, texto_a=None, variavel=LEGENDA_WHATSAPP):
    """Começa um experimento. Um ativo por tipo de vaga; a versão B precisa ser diferente da A."""
    texto_a = (texto_a or modelo_atual(categoria)).strip()
    texto_b = (texto_b or "").strip()
    if not texto_b or texto_b == texto_a:
        raise ValueError("Escreva a versão B, diferente do seu modelo de hoje.")
    if any(e["categoria"] == categoria and e["variavel"] == variavel and e["estado"] == ATIVO for e in cand_db.experimentos_listar()):
        raise ValueError(f"Já existe um experimento ativo para vagas de {categoria or 'todos os tipos'}: encerre ou pause antes.")
    return cand_db.experimento_salvar(None, variavel=variavel, categoria=categoria or "", texto_a=texto_a, texto_b=texto_b, estado=ATIVO,
                                      semente=random.SystemRandom().randrange(1, 2 ** 31))

def versao_do_envio(semente, numero):
    """'A' ou 'B' para o envio de número `numero` (0, 1, 2...): em cada bloco de dois, uma de cada, na ordem sorteada pela semente."""
    bloco = ["A", "B"]
    random.Random(f"{semente}:{numero // 2}").shuffle(bloco)
    return bloco[numero % 2]

def escolher(categoria, variavel=LEGENDA_WHATSAPP):
    """(experimento, versão, texto) para o próximo envio desse tipo de vaga, ou None sem experimento ativo."""
    ativo = next((e for e in cand_db.experimentos_listar() if e["categoria"] == (categoria or "") and e["variavel"] == variavel and e["estado"] == ATIVO), None)
    if not ativo:
        return None
    versao = versao_do_envio(ativo["semente"], cand_db.experimento_envios_quantos(ativo["id"]))
    return ativo, versao, ativo["texto_a"] if versao == "A" else ativo["texto_b"]

def registrar_envio(experimento_id, candidatura_id, versao, momento=None):
    cand_db.experimento_envio_registrar(experimento_id, candidatura_id, versao, (momento or datetime.now()).strftime(FORMATO_DATA_LOG))

def _respondeu_a_tempo(envio):
    try:
        enviado = datetime.strptime(envio["enviado_em"][:19], FORMATO_DATA_LOG)
        resposta = datetime.strptime((envio.get("resposta_em") or "")[:19], FORMATO_DATA_LOG)
    except ValueError:
        return False
    return resposta - enviado <= timedelta(days=DIAS_PARA_RESPOSTA)

def contagens(envios, momento=None):
    """{'A': (envios maduros, respostas), 'B': ...}. Maduro: passou a janela de 7 dias ou já respondeu (resposta rápida também conta)."""
    limite = ((momento or datetime.now()) - timedelta(days=DIAS_PARA_RESPOSTA)).strftime(FORMATO_DATA_LOG)
    resultado = {"A": [0, 0], "B": [0, 0]}
    for envio in envios:
        respondeu = _respondeu_a_tempo(envio)
        if envio["enviado_em"] <= limite or respondeu:
            resultado[envio["versao"]][0] += 1
            resultado[envio["versao"]][1] += respondeu
    return {versao: tuple(numeros) for versao, numeros in resultado.items()}

def _quantil(valores, q):
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(q * len(ordenados)))]

def analisar(contagem, semente=0, amostras=AMOSTRAS, minimo=MINIMO_POR_VERSAO):
    """{'suficiente', 'chance_b_melhor', 'taxa_a': (média, de, até), 'taxa_b': ...}. Função pura: Monte Carlo com semente fixa."""
    (envios_a, sim_a), (envios_b, sim_b) = contagem["A"], contagem["B"]
    sorteio = random.Random(semente)
    a = [sorteio.betavariate(1 + sim_a, 1 + envios_a - sim_a) for _ in range(amostras)]
    b = [sorteio.betavariate(1 + sim_b, 1 + envios_b - sim_b) for _ in range(amostras)]
    resumo = lambda valores: (round(sum(valores) / len(valores), 3), round(_quantil(valores, 0.05), 3), round(_quantil(valores, 0.95), 3))
    return {"suficiente": min(envios_a, envios_b) >= minimo, "chance_b_melhor": round(sum(x < y for x, y in zip(a, b)) / amostras, 3),
            "taxa_a": resumo(a), "taxa_b": resumo(b), "envios": (envios_a, envios_b), "respostas": (sim_a, sim_b)}

def resultado(experimento_id, momento=None):
    experimento = cand_db.experimento_obter(experimento_id)
    return analisar(contagens(cand_db.experimento_envios(experimento_id), momento), semente=experimento["semente"])

def texto_do_resultado(analise):
    (envios_a, envios_b), (sim_a, sim_b) = analise["envios"], analise["respostas"]
    base = f"A: {sim_a} resposta(s) em {envios_a} envio(s); B: {sim_b} em {envios_b}."
    if not analise["suficiente"]:
        return f"{base} Dados ainda insuficientes: são precisos {MINIMO_POR_VERSAO} envios de cada versão com 7 dias de espera."
    faixa = lambda taxa: f"{100 * taxa[1]:.0f}% a {100 * taxa[2]:.0f}%"
    return (f"{base} Chance de a B ser melhor: {100 * analise['chance_b_melhor']:.0f}%. Taxa de resposta provável: A {faixa(analise['taxa_a'])}, "
            f"B {faixa(analise['taxa_b'])} (intervalo de 90%).")

def mudar_estado(experimento_id, estado):
    if estado == ATIVO:
        atual = cand_db.experimento_obter(experimento_id)
        if any(e["id"] != experimento_id and e["categoria"] == atual["categoria"] and e["variavel"] == atual["variavel"] and e["estado"] == ATIVO
               for e in cand_db.experimentos_listar()):
            raise ValueError("Já existe outro experimento ativo para esse tipo de vaga.")
    cand_db.experimento_salvar(experimento_id, estado=estado)

def promover(experimento_id, versao="B"):
    """A versão vencedora vira o modelo de legenda desse tipo de vaga e o experimento acaba."""
    experimento = cand_db.experimento_obter(experimento_id)
    chave = _CHAVE_DO_MODELO.get(experimento["categoria"])
    campo = f"mensagem_whatsapp_{chave}" if chave else "mensagem_whatsapp_curriculo"
    config_mgr._current_config[campo] = experimento["texto_b"] if versao == "B" else experimento["texto_a"]
    config_mgr.salvar_configuracoes_internamente()
    cand_db.experimento_salvar(experimento_id, estado=ENCERRADO, vencedor=versao)
    print_log(f"Experimento de {experimento['categoria'] or 'todos os tipos'}: a versão {versao} virou o modelo de legenda ({campo}).")
    return campo

def descrever(experimento):
    return f"{experimento['categoria'] or 'Todos os tipos'} — {experimento['estado']}" + (f" (venceu a {experimento['vencedor']})" if experimento.get("vencedor") else "")

def resumo_curto(texto):
    return linha_unica(texto)[:60] + ("…" if len(linha_unica(texto)) > 60 else "")
