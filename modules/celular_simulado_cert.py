"""Celular: Simulado de certificação. Você escolhe a certificação, 10, 20 ou 40 questões e o domínio, responde uma questão por tela e no fim vê a nota, a nota por
domínio, o porquê de cada erro e o que revisar. O celular não guarda nada: a semente da prova, as respostas até agora e a hora do começo vão e voltam nos botões.
O tempo só é medido e mostrado no resultado; o relógio com entrega no zero é o da janela do PC. As questões são de treino: a tela avisa que a nota não mede a prova
de verdade."""
import random
import time

import modules.celular_telas as t
import modules.simulado_certificacao as simulado

ID = "simulado_cert"
TITULO = simulado.TITULO
RESUMO = "Prova de treino de certificações de entrada em TI (A+, Network+, Security+, Linux Essentials, ITIL 4, AZ-900), com a nota por domínio e o porquê de cada erro."
MAX_SEMENTE = 10 ** 9
MAX_INICIO = 4 * 10 ** 9  # Segundos desde 1970: vai até o ano 2096
UM_DIA = 86400
# shortcut: no celular não dá para voltar a uma questão já respondida (Pular deixa em branco), a prova não termina sozinha no zero e não há modo estudo;
# fazer se pedirem (precisaria guardar as respostas fora dos botões)
_agora = time.time  # Os testes trocam por um relógio falso


def _evolucao(cert_id):
    try:
        historico = simulado.historico(cert_id)
        return simulado.texto_da_evolucao(historico), simulado.linhas_do_historico(historico)
    except Exception:  # Banco ocupado: a prova funciona do mesmo jeito, só sem o histórico
        return "Não consegui ler o histórico agora.", []


def _tempo(quantidade):
    return simulado.duracao(simulado.limite_segundos(quantidade))


def _cert(dados):
    cert_id = dados.get("c")
    if not isinstance(cert_id, str):
        raise ValueError("certificação inválida")
    return simulado.certificacao(cert_id)  # Só as que existem


def _quantidade(dados):
    return t.inteiro(dados.get("q"), simulado.QUANTIDADES[0], simulado.QUANTIDADES[-1], "quantidade")


def _dominio(dados, c):
    """0 = todos os domínios; 1 em diante = o domínio nessa posição."""
    return t.inteiro(dados.get("d"), 0, len(c.dominios), "domínio")


def _montar(c, base):
    return simulado.montar(c.id, base["s"], base["q"], c.dominios[base["d"] - 1] if base["d"] else None)  # 11 questões, por exemplo: ValueError


def _prova_de(dados):
    """Confere tudo o que veio do celular e remonta a prova: (prova, o que volta nos botões, respostas até agora, como texto)."""
    c = _cert(dados)
    base = {"c": c.id, "s": t.inteiro(dados.get("s"), 0, MAX_SEMENTE, "semente"), "q": _quantidade(dados), "d": _dominio(dados, c),
            "i": t.inteiro(dados.get("i"), 0, MAX_INICIO, "início")}
    respostas = dados.get("r")
    if not isinstance(respostas, str) or len(respostas) > simulado.QUANTIDADES[-1] or not set(respostas) <= set("0123-"):
        raise ValueError("respostas inválidas")
    prova = _montar(c, base)
    if len(respostas) > len(prova.itens):
        raise ValueError("respostas demais para a prova")
    return prova, base, respostas


def _detalhe(c):
    try:
        melhor = simulado.historico(c.id)["melhor"]
    except Exception:  # Banco ocupado: a lista aparece mesmo assim, só sem a melhor nota
        melhor = None
    return f"{len(c.questoes)} questões no banco" + ("" if melhor is None else f" • melhor nota: {melhor}")


def _inicio():
    blocos = [t.texto(simulado.AVISO)]
    certs = simulado.certificacoes()
    if not certs:
        return t.tela(TITULO, *blocos, t.aviso("Nenhum banco de questões foi encontrado nesta instalação.", False))
    blocos += [t.texto("Escolha a certificação. São 10, 20 ou 40 questões de múltipla escolha, com 1 min 30 s cada, e os resultados ficam só no PC."),
               t.opcoes(*[t.opcao(c.nome, "cert", _detalhe(c), c=c.id) for c in certs])]
    return t.tela(TITULO, *blocos)


def _quantidades(c):
    evolucao, linhas = _evolucao(c.id)
    blocos = [t.secao(c.nome), t.texto(c.para_quem), t.texto(evolucao)]
    if linhas:
        blocos += [t.secao("Suas últimas provas"), t.tabela(["Data", "Questões", "Nota", "Domínio mais fraco"], linhas)]
    blocos += [t.secao("Quantas questões?"), t.opcoes(*[t.opcao(f"{q} questões", "quantas", f"Tempo: {_tempo(q)}", c=c.id, q=q) for q in simulado.QUANTIDADES]),
               t.botao("← Voltar", "abrir")]
    return t.tela(TITULO, *blocos)


def _dominios(c, quantidade):
    itens = [t.opcao(simulado.TODOS, "comecar", f"{quantidade} questões, sorteadas dos {len(c.dominios)} domínios • {_tempo(quantidade)}", c=c.id, q=quantidade, d=0)]
    for n, dominio in enumerate(c.dominios, 1):
        total = simulado.tamanho_da_prova(c.id, quantidade, dominio)  # Um domínio tem poucas questões
        itens.append(t.opcao(dominio, "comecar", f"{total} questões • {_tempo(total)}", c=c.id, q=quantidade, d=n))
    return t.tela(TITULO, t.secao(f"{c.nome}: {quantidade} questões, de qual domínio?"), t.opcoes(*itens), t.botao("← Voltar", "cert", c=c.id))


def _alternativas(item, respostas, base):
    """Os 4 botões das alternativas. Se alguma não couber no botão (o celular corta o rótulo), o texto inteiro vai na tela e os botões ficam só com a letra."""
    rotulos = [simulado.texto_da_alternativa(item.textos, p) for p in range(simulado.ALTERNATIVAS)]
    if all(len(r) <= t.MAX_ROTULO for r in rotulos):
        return [t.opcoes(*[t.opcao(r, "responder", r=respostas, o=p, **base) for p, r in enumerate(rotulos)])]
    return [t.texto("\n".join(rotulos)), t.opcoes(*[t.opcao(simulado.LETRAS[p], "responder", r=respostas, o=p, **base) for p in range(simulado.ALTERNATIVAS)], em_linha=True)]


def _questao(prova, base, respostas):
    n = len(respostas)
    item = prova.itens[n]
    blocos = [t.texto(f"Questão {n + 1} de {len(prova.itens)}  •  {item.questao.dominio}")]
    if n == 0:
        blocos.append(t.texto(f"{prova.cert.nome}. Limite da prova: {simulado.duracao(prova.limite)}. O relógio já está contando; o tempo gasto aparece no resultado."))
    blocos += [t.secao(item.questao.enunciado), *_alternativas(item, respostas, base),
               t.opcoes(t.opcao("⏭ Pular", "pular", r=respostas, **base), t.opcao("✔ Entregar agora", "entregar", r=respostas, **base), em_linha=True)]
    return t.tela(TITULO, *blocos)


def _confirmar(prova, base, respostas):
    respondidas = sum(ch != "-" for ch in respostas)
    faltam = len(prova.itens) - respondidas
    return t.tela(TITULO, t.aviso(f"Entregar agora? Você respondeu {respondidas} de {len(prova.itens)} questões; "
                                  f"{faltam} {'conta' if faltam == 1 else 'contam'} como erro.", False),
                  t.opcoes(t.opcao("✔ Sim, entregar", "confirmar", r=respostas, **base), t.opcao("← Voltar para a prova", "voltar", r=respostas, **base)))


def _resultado(prova, base, respostas):
    segundos = max(0, min(int(_agora()) - base["i"], UM_DIA))
    marcadas = [None if ch == "-" else int(ch) for ch in respostas.ljust(len(prova.itens), "-")]  # O que não foi visto conta como em branco
    resultado = simulado.corrigir(prova, marcadas, segundos)
    try:
        novo = simulado.registrar(resultado, chave=f"{base['s']}-{base['i']}")  # A chave evita gravar duas vezes se o mesmo toque chegar de novo
        evolucao = simulado.texto_da_evolucao(novo) if novo else "Prova toda em branco: ela não entra no histórico."
    except Exception:  # Banco ocupado: o resultado aparece mesmo assim
        evolucao = "Não consegui guardar esta prova no histórico agora."
    blocos = [t.aviso(f"Nota {resultado.nota} de 100", resultado.nota >= simulado.NOTA_BOA),
              t.texto(f"{resultado.nome}: {resultado.acertos} de {resultado.total} questões certas" + (f", {resultado.em_branco} em branco" if resultado.em_branco else "")
                      + f". Tempo: {simulado.duracao(segundos)} de {simulado.duracao(prova.limite)}.")]
    if segundos > prova.limite:
        blocos.append(t.aviso("⏱ Passou do tempo da prova. No PC ela seria entregue sozinha no zero.", False))
    revisao = "\n".join(f"• {simulado.linha_de_revisao(r)}" for r in resultado.revisar)
    blocos += [t.texto(simulado.AVISO_CURTO), t.texto(evolucao), t.secao("Nota por domínio"),
               t.tabela(["Domínio", "Acertos", "Nota"], [(dominio, f"{acertos} de {total}", nota) for dominio, acertos, total, nota in resultado.por_dominio]),
               t.secao("Revise isto"), t.texto(f"{revisao}\n{simulado.DICA_DE_ESTUDO}" if revisao else "Nenhum erro: nada para revisar nesta prova. 🎉")]
    if resultado.erradas:
        blocos += [t.secao(f"Questões erradas ({len(resultado.erradas)})"), *[t.texto(simulado.texto_da_errada(e)) for e in resultado.erradas]]
    blocos += [t.copiar("📋 Copiar o resultado", simulado.texto_do_resultado(resultado, limite=t.MAX_COPIA)), t.botao("🔁 Nova prova", "abrir")]
    return t.tela(TITULO, *blocos)


def abrir():
    return _inicio()


def agir(acao, dados, campos):
    if acao == "cert":
        return _quantidades(_cert(dados))
    if acao == "quantas":
        c = _cert(dados)
        quantidade = _quantidade(dados)
        simulado.tamanho_da_prova(c.id, quantidade)  # 11, por exemplo: ValueError
        return _dominios(c, quantidade)
    if acao == "comecar":
        c = _cert(dados)
        base = {"c": c.id, "s": random.randrange(MAX_SEMENTE), "q": _quantidade(dados), "d": _dominio(dados, c), "i": int(_agora())}
        return _questao(_montar(c, base), base, "")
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
