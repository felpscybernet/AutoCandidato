"""Supervisor de tarefas. Cada parte do app que trabalha sozinha avisa que está viva (o batimento): as automações a cada ciclo, o monitor do
WhatsApp a cada verificação, o bot do Telegram a cada consulta. O supervisor diz quem está ativo, quem está lento e quem parou (sem
batimento há muito mais tempo que o esperado), e quantos envios esperam na fila. Ele só observa: nunca interrompe nem repete nada (um envio
com resultado desconhecido nunca é refeito por ele)."""
import threading
from datetime import datetime

ATIVO, LENTO, PARADO = "ativo", "lento", "parado"
_batimentos = {}
_trava = threading.Lock()


def batimento(nome, esperado_seg, detalhe="", momento=None):
    """A tarefa `nome` está viva. `esperado_seg` é o tempo normal até o próximo batimento."""
    with _trava:
        _batimentos[nome] = {"ultimo": momento or datetime.now(), "esperado": max(1, int(esperado_seg)), "detalhe": detalhe}

def esquecer(nome):
    """A tarefa terminou de propósito (ex.: você parou o monitor): sai da lista, não conta como parada."""
    with _trava:
        _batimentos.pop(nome, None)

def situacao(momento=None):
    """[(nome, estado, segundos desde o último batimento, detalhe)], das paradas para as ativas."""
    momento = momento or datetime.now()
    with _trava:
        copia = dict(_batimentos)
    linhas = []
    for nome, dados in copia.items():
        passados = int((momento - dados["ultimo"]).total_seconds())
        estado = ATIVO if passados <= dados["esperado"] * 1.5 else LENTO if passados <= dados["esperado"] * 3 else PARADO
        linhas.append((nome, estado, passados, dados["detalhe"]))
    ordem = {PARADO: 0, LENTO: 1, ATIVO: 2}
    return sorted(linhas, key=lambda l: (ordem[l[1]], l[0]))

def filas():
    """{'Envios pelo WhatsApp em andamento': n, 'Vagas agendadas': n}."""
    import modules.candidaturas as cand_db  # Import local: o supervisor não depende do banco para receber batimentos
    import modules.vagas_whatsapp as vagas
    return {"Envios pelo WhatsApp em andamento": cand_db.whatsapp_em_andamento(), "Vagas agendadas": len(cand_db.vagas_com_decisao(vagas.AGENDADA))}

def _tempo(segundos):
    return f"{segundos} s" if segundos < 120 else f"{segundos // 60} min" if segundos < 7200 else f"{segundos // 3600} h"

def texto(momento=None):
    linhas = [f"{'🟢' if estado == ATIVO else '🟡' if estado == LENTO else '🔴'} {nome}: {estado}, último sinal há {_tempo(segundos)}" + (f" ({detalhe})" if detalhe else "")
              for nome, estado, segundos, detalhe in situacao(momento)]
    if not linhas:
        linhas = ["Nenhuma tarefa em segundo plano mandou sinal ainda (o app acabou de abrir?)."]
    try:
        linhas += [""] + [f"{nome}: {quantos}" for nome, quantos in filas().items()]
    except Exception:
        pass
    linhas += ["", "O supervisor só observa: ele nunca interrompe nem repete um envio."]
    return "\n".join(linhas)
