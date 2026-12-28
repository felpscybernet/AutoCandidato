"""Celular: Cenários de suporte. Uma situação de atendimento em 3 passos: você escolhe o que faria, vê o porquê de cada opção e, no fim, a nota (a melhor
fica guardada) e o caminho ideal. A ordem das opções é sorteada por uma semente que vai e volta no botão, então o celular não guarda nada."""
import random

import modules.celular_telas as t
import modules.cenarios_suporte as cenarios

ID = "cenarios"
TITULO = "🎧 Cenários de suporte"
RESUMO = "Situações de atendimento em 3 passos (o que você faz primeiro?), com a explicação de cada opção e a sua melhor nota."
MAX_SEMENTE = 10 ** 9


def _lista():
    p = cenarios.progresso()
    itens = []
    for c in cenarios.CENARIOS:
        nota = cenarios.melhor_nota(c["id"])
        itens.append(t.opcao(c["titulo"], "iniciar", "Ainda não feito" if nota is None else f"Melhor nota: {nota} de {cenarios.RODADAS}", c=c["id"]))
    return t.tela(TITULO, t.texto(f"{p['feitos']} de {p['total']} cenários feitos, {p['perfeitos']} com nota máxima. Cada cenário tem {cenarios.RODADAS} passos: "
                                  "escolha o que você faria."), t.opcoes(*itens))


def _escolhas(valor, rodada):
    """As escolhas dos passos anteriores: exatamente `rodada` números de 0 a 3."""
    if not isinstance(valor, list) or len(valor) != rodada:
        raise ValueError("as respostas anteriores não batem com o passo")
    return [t.inteiro(v, 0, cenarios.OPCOES - 1, "resposta") for v in valor]


def _passo(c, rodada, escolhas, semente, antes=()):
    cen = cenarios.cenario(c)
    lista = cenarios.opcoes(c, rodada)
    botoes = [t.opcao(lista[pos][0], "escolher", c=c, r=rodada, e=escolhas, s=semente, o=pos) for pos in cenarios.ordem_das_opcoes(c, rodada, semente)]
    return t.tela(cen["titulo"], *antes, t.texto(f"Passo {rodada + 1} de {cenarios.RODADAS}"), t.texto(cen["situacao"]), t.secao(cen["rodadas"][rodada][0]), t.opcoes(*botoes))


def _resultado(c, rodada, escolha, escolhas, semente):
    acertou, porque = cenarios.responder(c, rodada, escolha)
    blocos = [t.aviso("✅ Boa escolha!" if acertou else "❌ Não era a melhor opção.", acertou), t.texto(f"Você escolheu: {cenarios.opcoes(c, rodada)[escolha][0]}"), t.texto(porque)]
    if not acertou:
        melhor, melhor_porque = cenarios.melhor_opcao(c, rodada)
        blocos += [t.secao("A melhor era"), t.texto(melhor), t.texto(melhor_porque)]
    feitas = escolhas + [escolha]
    if rodada + 1 < cenarios.RODADAS:
        return t.tela(cenarios.cenario(c)["titulo"], *blocos, t.botao("Continuar →", "passo", c=c, r=rodada + 1, e=feitas, s=semente))
    nota, melhor_nota = cenarios.registrar(c, feitas)
    ideal = [t.texto(f"{n}. {texto}") for n, texto in enumerate(cenarios.sequencia_ideal(c), 1)]
    return t.tela(cenarios.cenario(c)["titulo"], *blocos, t.secao(f"Resultado: {nota} de {cenarios.RODADAS}"),
                  t.texto(f"Sua melhor nota neste cenário: {melhor_nota} de {cenarios.RODADAS}."), t.secao("O caminho ideal"), *ideal,
                  t.opcoes(t.opcao("🔁 Tentar de novo", "iniciar", c=c), t.opcao("➡ Próximo cenário", "iniciar", c=cenarios.proximo(c)), em_linha=True),
                  t.botao("← Cenários", "abrir"))


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao not in ("iniciar", "passo", "escolher"):
        return _lista()
    c = dados.get("c")
    cenarios.cenario(c)  # Cenário que não existe: ValueError
    if acao == "iniciar":
        return _passo(c, 0, [], random.randrange(MAX_SEMENTE))
    rodada = t.inteiro(dados.get("r"), 0, cenarios.RODADAS - 1, "passo")
    semente = t.inteiro(dados.get("s"), 0, MAX_SEMENTE, "semente")
    if acao == "passo":
        return _passo(c, rodada, _escolhas(dados.get("e"), rodada), semente)
    return _resultado(c, rodada, t.inteiro(dados.get("o"), 0, cenarios.OPCOES - 1, "opção"), _escolhas(dados.get("e"), rodada), semente)
