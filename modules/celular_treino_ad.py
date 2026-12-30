"""Celular: Treino de Active Directory e Microsoft 365. Uma situação de chamado de administração em 3 ou 4 passos: você escolhe o próximo passo, vê o porquê de cada opção e, no fim,
a nota (a melhor fica guardada no PC), o procedimento correto, as ferramentas relacionadas e a armadilha mais comum. A ordem das opções é sorteada por uma semente que vai e volta
no botão, então o celular não guarda nada. O aviso de que as situações são inventadas aparece em toda tela."""
import random

import modules.celular_telas as t
import modules.treino_ad_m365 as ad

ID = "treino_ad"
TITULO = "👥 Treino de Active Directory e Microsoft 365"
RESUMO = "Chamados de administração passo a passo (conta bloqueada, funcionário novo, licença, link suspeito): escolha o próximo passo, veja o porquê e ganhe uma nota."


def _lista():
    p = ad.progresso()
    itens = [t.opcao(s["titulo"], "iniciar", f"{ad.NIVEIS[s['nivel']]} · {ad.rotulo_da_nota(ad.melhor_nota(s['id']))}", c=s["id"]) for s in ad.SITUACOES]
    return t.tela(TITULO, t.texto(f"{p['feitas']} de {p['total']} situações feitas, {p['boas']} com nota boa."), t.texto(ad.INTRO), t.texto(ad.LIMITES), t.opcoes(*itens),
                  t.texto(ad.AVISO))


def _escolhas(c, valor, passo):
    """As escolhas dos passos anteriores: exatamente `passo` números, cada um uma opção que existe naquele passo."""
    if not isinstance(valor, list) or len(valor) != passo:
        raise ValueError("as respostas anteriores não batem com o passo")
    return [t.inteiro(v, 0, len(ad.opcoes(c, k)) - 1, "resposta") for k, v in enumerate(valor)]


def _passo(c, passo, escolhas, semente):
    s = ad.situacao(c)
    lista = ad.opcoes(c, passo)
    botoes = [t.opcao(lista[pos][0], "escolher", c=c, r=passo, e=escolhas, s=semente, o=pos) for pos in ad.ordem_das_opcoes(c, passo, semente)]
    return t.tela(s["titulo"], t.texto(f"{ad.NIVEIS[s['nivel']]} · Passo {passo + 1} de {len(s['passos'])}"), t.texto(s["pedido"]), t.secao(s["passos"][passo][0]),
                  t.opcoes(*botoes), t.texto(ad.AVISO))


def _resultado(c, passo, escolha, escolhas, semente):
    s = ad.situacao(c)
    acertou, porque = ad.responder(c, passo, escolha)
    blocos = [t.aviso("✅ Certo!" if acertou else "❌ Não é o melhor passo agora.", acertou), t.texto(f"Você escolheu: {ad.opcoes(c, passo)[escolha][0]}"), t.texto(porque)]
    if not acertou:
        certa, certa_porque = ad.opcoes(c, passo)[ad.MELHOR]
        blocos += [t.secao("O certo era"), t.texto(certa), t.texto(certa_porque)]
    feitas = escolhas + [escolha]
    if passo + 1 < len(s["passos"]):
        return t.tela(s["titulo"], *blocos, t.botao("Continuar →", "passo", c=c, r=passo + 1, e=feitas, s=semente), t.texto(ad.AVISO))
    antes = ad.melhor_nota(c)
    nota, melhor = ad.registrar(c, feitas)
    certos = ad.acertos(c, feitas)
    treinar = "" if nota >= ad.NOTA_BOA else f" A nota boa começa em {ad.NOTA_BOA}: tente de novo para treinar."
    partes = [b for nome, linhas in ad.partes_do_fim(c) for b in (t.secao(nome), t.texto("\n".join(linhas)))]
    return t.tela(s["titulo"], *blocos, t.secao(f"Nota: {nota} de 100"),
                  t.texto(f"{sum(certos)} de {len(certos)} passos certos de primeira. {ad.texto_das_marcas(certos)}\n{ad.frase_do_recorde(antes, nota, melhor)}{treinar}"),
                  *partes, t.opcoes(t.opcao("🔁 Tentar de novo", "iniciar", c=c), t.opcao("➡ Próxima situação", "iniciar", c=ad.proxima(c)), em_linha=True),
                  t.botao("← Situações", "abrir"), t.texto(ad.AVISO))


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao not in ("iniciar", "passo", "escolher"):
        return _lista()
    c = dados.get("c")
    passos = len(ad.situacao(c)["passos"])  # Situação que não existe: ValueError
    if acao == "iniciar":
        return _passo(c, 0, [], random.randrange(ad.MAX_SEMENTE))
    passo = t.inteiro(dados.get("r"), 0, passos - 1, "passo")
    semente = t.inteiro(dados.get("s"), 0, ad.MAX_SEMENTE, "semente")
    escolhas = _escolhas(c, dados.get("e"), passo)
    if acao == "passo":
        return _passo(c, passo, escolhas, semente)
    return _resultado(c, passo, t.inteiro(dados.get("o"), 0, len(ad.opcoes(c, passo)) - 1, "opção"), escolhas, semente)
