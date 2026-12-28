"""Celular: Simulado de prova técnica. Você escolhe 10, 20 ou 40 questões e a área, responde uma questão por tela e no fim vê a nota, a nota por área, o porquê
de cada erro e o que revisar. O celular não guarda nada: a semente da prova, as respostas até agora e a hora do começo vão e voltam nos botões. O tempo só é
medido e mostrado no resultado; o relógio com entrega no zero é o da janela do PC."""
import random
import time

import modules.celular_telas as t
import modules.simulado_tecnico as simulado

ID = "simulado"
TITULO = "🏁 Simulado de prova técnica"
RESUMO = "Prova de múltipla escolha de suporte (10, 20 ou 40 questões, 1 min 30 s cada), com a nota, a nota por área, o porquê de cada erro e o que revisar."
MAX_SEMENTE = 10 ** 9
MAX_INICIO = 4_000_000_000  # Segundos desde 1970: vai até o ano 2096
UM_DIA = 86400
# shortcut: no celular não dá para voltar a uma questão já respondida (Pular deixa em branco) e a prova não termina sozinha no zero;
# fazer se pedirem (precisaria guardar as respostas fora dos botões)
_agora = time.time  # Os testes trocam por um relógio falso


def _evolucao():
    try:
        historico = simulado.historico()
        return simulado.texto_da_evolucao(historico), simulado.linhas_do_historico(historico)
    except Exception:  # Banco ocupado: a prova funciona do mesmo jeito, só sem o histórico
        return "Não consegui ler o histórico agora.", []


def _tempo(quantidade):
    return simulado.duracao(simulado.limite_segundos(quantidade))


def _quantidade(dados):
    quantidade = t.inteiro(dados.get("q"), simulado.QUANTIDADES[0], simulado.QUANTIDADES[-1], "quantidade")
    simulado.tamanho_da_prova(quantidade)  # 11, por exemplo: ValueError
    return quantidade


def _area(dados):
    """0 = todas as áreas; 1 a 8 = a área nessa posição."""
    return t.inteiro(dados.get("a"), 0, len(simulado.AREAS), "área")


def _montar(semente, quantidade, area):
    return simulado.montar(semente, quantidade, simulado.AREAS[area - 1] if area else None)


def _prova_de(dados):
    """Confere tudo o que veio do celular e remonta a prova: (prova, o que volta nos botões, respostas até agora, como texto)."""
    base = {"s": t.inteiro(dados.get("s"), 0, MAX_SEMENTE, "semente"), "q": _quantidade(dados), "a": _area(dados), "i": t.inteiro(dados.get("i"), 0, MAX_INICIO, "início")}
    respostas = dados.get("r")
    if not isinstance(respostas, str) or len(respostas) > simulado.QUANTIDADES[-1] or not set(respostas) <= set("0123-"):
        raise ValueError("respostas inválidas")
    prova = _montar(base["s"], base["q"], base["a"])
    if len(respostas) > len(prova.itens):
        raise ValueError("respostas demais para a prova")
    return prova, base, respostas


def _inicio():
    evolucao, linhas = _evolucao()
    blocos = [t.texto("Prova de múltipla escolha para vaga de suporte N1, N2 e infraestrutura básica, com 1 min 30 s por questão. Os resultados ficam só no PC."),
              t.texto(evolucao)]
    if linhas:
        blocos += [t.secao("Suas últimas provas"), t.tabela(["Data", "Questões", "Nota", "Área em que foi pior"], linhas)]
    blocos += [t.secao("Quantas questões?"),
               t.opcoes(*[t.opcao(f"{q} questões", "quantas", f"Tempo: {_tempo(q)}", q=q) for q in simulado.QUANTIDADES])]
    return t.tela(TITULO, *blocos)


def _areas(quantidade):
    itens = [t.opcao("Todas as áreas", "comecar", f"{quantidade} questões, sorteadas das {len(simulado.AREAS)} áreas • {_tempo(quantidade)}", q=quantidade, a=0)]
    for n, area in enumerate(simulado.AREAS, 1):
        total = simulado.tamanho_da_prova(quantidade, area)  # Uma área só tem 10 questões
        itens.append(t.opcao(area, "comecar", f"{total} questões • {_tempo(total)}", q=quantidade, a=n))
    return t.tela(TITULO, t.secao(f"{quantidade} questões: de qual área?"), t.opcoes(*itens), t.botao("← Voltar", "abrir"))


def _questao(prova, base, respostas):
    n = len(respostas)
    item = prova.itens[n]
    blocos = [t.texto(f"Questão {n + 1} de {len(prova.itens)}  •  {item.questao.area}  •  {item.questao.nivel}")]
    if n == 0:
        blocos.append(t.texto(f"Limite da prova: {simulado.duracao(prova.limite)}. O relógio já está contando; o tempo gasto aparece no resultado."))
    blocos += [t.secao(item.questao.enunciado),
               t.opcoes(*[t.opcao(simulado.texto_da_alternativa(item.textos, p), "responder", r=respostas, o=p, **base) for p in range(simulado.ALTERNATIVAS)]),
               t.opcoes(t.opcao("⏭ Pular", "pular", r=respostas, **base), t.opcao("✔ Entregar agora", "entregar", r=respostas, **base), em_linha=True)]
    return t.tela(TITULO, *blocos)


def _confirmar(prova, base, respostas):
    respondidas = sum(c != "-" for c in respostas)
    faltam = len(prova.itens) - respondidas
    return t.tela(TITULO, t.aviso(f"Entregar agora? Você respondeu {respondidas} de {len(prova.itens)} questões; "
                                  f"{faltam} {'conta' if faltam == 1 else 'contam'} como erro.", False),
                  t.opcoes(t.opcao("✔ Sim, entregar", "confirmar", r=respostas, **base), t.opcao("← Voltar para a prova", "voltar", r=respostas, **base)))


def _resultado(prova, base, respostas):
    segundos = max(0, min(int(_agora()) - base["i"], UM_DIA))
    marcadas = [None if c == "-" else int(c) for c in respostas.ljust(len(prova.itens), "-")]  # O que não foi visto conta como em branco
    resultado = simulado.corrigir(prova, marcadas, segundos)
    try:
        novo = simulado.registrar(resultado, chave=f"{base['s']}-{base['i']}")  # A chave evita gravar duas vezes se o mesmo toque chegar de novo
        evolucao = simulado.texto_da_evolucao(novo) if novo else "Prova toda em branco: ela não entra no histórico."
    except Exception:  # Banco ocupado: o resultado aparece mesmo assim
        evolucao = "Não consegui guardar esta prova no histórico agora."
    blocos = [t.aviso(f"Nota {resultado.nota} de 100", resultado.nota >= simulado.NOTA_BOA),
              t.texto(f"{resultado.acertos} de {resultado.total} questões certas" + (f", {resultado.em_branco} em branco" if resultado.em_branco else "")
                      + f". Tempo: {simulado.duracao(segundos)} de {simulado.duracao(prova.limite)}.")]
    if segundos > prova.limite:
        blocos.append(t.aviso("⏱ Passou do tempo da prova. No PC ela seria entregue sozinha no zero.", False))
    blocos += [t.texto(evolucao), t.secao("Nota por área"),
               t.tabela(["Área", "Acertos", "Nota"], [(area, f"{acertos} de {total}", nota) for area, acertos, total, nota in resultado.por_area]),
               t.secao("Revise isto"),
               t.texto("\n".join(f"• {simulado.linha_de_revisao(r)}" for r in resultado.revisar) or "Nenhum erro: nada para revisar nesta prova. 🎉")]
    if resultado.erradas:
        blocos += [t.secao(f"Questões erradas ({len(resultado.erradas)})"), *[t.texto(simulado.texto_da_errada(e)) for e in resultado.erradas]]
    blocos += [t.copiar("📋 Copiar o resultado", simulado.texto_do_resultado(resultado, limite=t.MAX_COPIA)), t.botao("🔁 Nova prova", "abrir")]
    return t.tela(TITULO, *blocos)


def abrir():
    return _inicio()


def agir(acao, dados, campos):
    if acao == "quantas":
        return _areas(_quantidade(dados))
    if acao == "comecar":
        base = {"s": random.randrange(MAX_SEMENTE), "q": _quantidade(dados), "a": _area(dados), "i": int(_agora())}
        return _questao(_montar(base["s"], base["q"], base["a"]), base, "")
    if acao not in ("responder", "pular", "entregar", "confirmar", "voltar"):
        return _inicio()
    prova, base, respostas = _prova_de(dados)
    total = len(prova.itens)
    if acao in ("responder", "pular"):
        if len(respostas) >= total:
            raise ValueError("a prova já terminou")
        respostas += "-" if acao == "pular" else str(t.inteiro(dados.get("o"), 0, simulado.ALTERNATIVAS - 1, "alternativa"))
    if acao == "confirmar" or len(respostas) == total:
        return _resultado(prova, base, respostas)
    return _confirmar(prova, base, respostas) if acao == "entregar" else _questao(prova, base, respostas)
