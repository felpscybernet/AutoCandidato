"""Celular: Plano de estudos da semana. Os 7 dias de tarefas curtas de TI (até 30 minutos por dia), montados com o treino técnico, a trilha de carreira e o radar de
tecnologias: marque o que fez, veja os dias seguidos e abra o link para estudar. O plano e as marcas são os mesmos da janela do PC e ficam só nele."""
from datetime import date

import modules.celular_telas as t
import modules.plano_de_estudos as plano

ID = "plano"
TITULO = "📅 Plano de estudos da semana"
RESUMO = "Os 7 dias de tarefas curtas de TI (até 30 minutos por dia): marque o que fez, veja a sequência de dias seguidos e abra o link para estudar."
DIAS_DA_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")  # Escritos aqui para não depender do idioma do Windows
MAX_TEXTO_DA_TAREFA = 100  # O rótulo da caixinha cabe em 120 letras: o que passar disso é cortado, e os minutos têm que sobrar
SEM_TAREFAS = ("Nada para estudar agora: os cartões do treino estão em dia, a trilha está completa e o radar não achou tecnologia que falte no currículo. "
               "Quando isso mudar, toque em Gerar de novo.")


def _hoje():
    return date.today()


def _rotulo(tarefa):
    texto = tarefa["texto"]
    return (texto if len(texto) <= MAX_TEXTO_DA_TAREFA else texto[:MAX_TEXTO_DA_TAREFA].rstrip() + "…") + f" ({tarefa['min']} min)"


def _ligacao(tarefa):
    """O link para estudar a tarefa (ou o botão do treino do celular), ou None."""
    link = tarefa["link"]
    if link and link.startswith(("https://", "http://")) and len(link) <= t.MAX_LINK:
        return t.link("📚 Estudar", link)
    return t.botao("🧠 Treinar agora", "abrir", "treino") if tarefa["id"] == "treino" else None


def _resumo(atual, hoje):
    n = plano.sequencia(hoje)
    feitas, total = plano.progresso(atual)
    fogo = f"🔥 {n} dia{'s' if n != 1 else ''} seguido{'s' if n != 1 else ''}" if n else "🔥 Sem sequência ainda: marque uma tarefa de hoje para começar."
    return t.texto(f"{fogo}\n{feitas} de {total} tarefas da semana feitas")


def _tela(aviso=None, ok=True):
    hoje = _hoje()
    atual = plano.plano_atual(hoje)  # Na primeira vez da semana monta o plano (lê as vagas para o radar): pode levar alguns segundos
    blocos = [t.aviso(aviso, ok) if aviso else None, _resumo(atual, hoje),
              t.texto("Tarefas curtas feitas com o que o app já sabe: o treino técnico, a trilha de carreira e o radar de tecnologias. Marque o que fez; dias seguidos com ao menos "
                      "uma tarefa feita formam a sua sequência. O que ainda não chegou só aparece aqui, para você ver o que vem.")]
    if not any(tarefas for _, tarefas in atual):
        blocos.append(t.texto(SEM_TAREFAS))
    for posicao, (dia, tarefas) in enumerate(atual):
        if not tarefas:
            continue
        ja = plano.feitas(dia)
        blocos.append(t.secao(f"{DIAS_DA_SEMANA[dia.weekday()]} {dia:%d/%m}" + ("   •   hoje" if dia == hoje else "")))
        for tarefa in tarefas:
            blocos.append(t.texto(f"▫ {_rotulo(tarefa)}") if dia > hoje else t.marca(_rotulo(tarefa), tarefa["id"] in ja, "marcar", d=posicao, i=tarefa["id"]))
            blocos.append(_ligacao(tarefa))
    return t.tela(TITULO, *blocos, t.botao("🔄 Gerar de novo", "gerar"), manter=True)


def _marcar(dados):
    """Marca ou desmarca uma tarefa do plano. Posição do dia e id vêm do celular: só vale o que está mesmo no plano, e só até hoje."""
    posicao = t.inteiro(dados.get("d"), 0, plano.DIAS - 1, "dia do plano")
    tarefa_id, hoje = dados.get("i"), _hoje()
    atual = plano.plano_atual(hoje)
    dia, tarefas = atual[posicao]
    if not isinstance(tarefa_id, str) or tarefa_id not in {x["id"] for x in tarefas}:
        return _tela("O plano mudou desde que você abriu esta tela: confira de novo e marque.", False)  # Outra tela refez o plano, ou virou o dia
    if dia > hoje:  # O que ainda não chegou não se marca, como na janela do PC
        return _tela("Esse dia ainda não chegou: não dá para marcar.", False)
    plano.marcar(dia, tarefa_id, bool(dados.get("marcada")))
    return _tela()


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "marcar":
        return _marcar(dados)
    if acao == "gerar":
        plano.gerar(_hoje())
        return _tela("Plano refeito com o que o app sabe agora.")
    return _tela()
