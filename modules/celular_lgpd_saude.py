"""Celular: LGPD e dados de saúde para TI. Um menu com as três partes: as noções (grupos de cartões, um cartão por tela), os casos do dia a dia (a lista por nível com a melhor nota,
a situação com as opções em ordem sorteada pela semente que vai e volta nos botões, e o resultado com o porquê, o que fazer na prática e a nota) e a lista de verificação da TI de uma
clínica (caixinhas guardadas no PC, a porcentagem e o botão que copia o plano de melhoria). O aviso de que é material de estudo aparece em toda tela. Conteúdo e regras são do módulo
lgpd_saude, os mesmos da janela do PC; o celular não guarda nada."""
import random

import modules.celular_telas as t
import modules.lgpd_saude as lg

ID = "lgpd_saude"
TITULO = "🔐 LGPD e dados de saúde para TI"
RESUMO = "Estude LGPD e dados de saúde para TI: noções em linguagem simples, casos do dia a dia com nota e uma lista de verificação para a TI de uma clínica."


def _menu():
    p = lg.progresso()
    return t.tela(TITULO, t.texto(lg.AVISO), t.texto(lg.INTRO), t.texto(lg.LIMITES),
                  t.opcoes(t.opcao(f"📖 Noções ({len(lg.NOCOES)} cartões)", "nocoes", "O que cada termo quer dizer, um exemplo e o que a TI faz"),
                           t.opcao("🧪 Casos do dia a dia", "casos", f"{p['feitos']} de {p['total']} feitos · {p['certos']} com nota {lg.NOTA_CERTA}"),
                           t.opcao("✅ Minha lista de verificação", "lista", f"{lg.porcentagem()}% pronto")))


# --- Noções ---
def _grupos():
    itens = [t.opcao(grupo, "grupo", f"{len(lg.nocoes_do_grupo(grupo))} cartões", g=i) for i, grupo in enumerate(lg.GRUPOS_NOCOES)]
    return t.tela(TITULO, t.botao("← Menu", "abrir"), t.secao("Noções"), t.texto(lg.INTRO_NOCOES), t.opcoes(*itens), t.texto(lg.AVISO))


def _do_grupo(indice):
    grupo = lg.GRUPOS_NOCOES[t.inteiro(indice, 0, len(lg.GRUPOS_NOCOES) - 1, "grupo")]
    itens = [t.opcao(n.termo, "nocao", n=n.id) for n in lg.nocoes_do_grupo(grupo)]
    return t.tela(TITULO, t.botao("← Noções", "nocoes"), t.secao(grupo), t.opcoes(*itens), t.texto(lg.AVISO))


def _nocao(id_):
    n = lg.nocao(id_)  # Cartão que não existe: ValueError
    referencia = [t.secao("Referência"), t.texto(lg.texto_da_referencia(n))] if n.referencia else []
    return t.tela(TITULO, t.botao(f"← {n.grupo}", "grupo", g=lg.GRUPOS_NOCOES.index(n.grupo)), t.secao(n.termo), t.texto(n.explicacao), t.secao(lg.ROTULO_EXEMPLO), t.texto(n.exemplo),
                  t.secao(lg.ROTULO_TI), t.texto(n.ti_faz), *referencia, t.texto(lg.AVISO))


# --- Casos ---
def _casos():
    p, guardadas = lg.progresso(), lg.notas_guardadas()
    blocos = [t.botao("← Menu", "abrir"), t.texto(f"{p['feitos']} de {p['total']} casos feitos, {p['certos']} com nota {lg.NOTA_CERTA}."), t.texto(lg.INTRO_CASOS)]
    for nivel, nome in lg.NIVEIS.items():
        blocos += [t.secao(nome), t.opcoes(*[t.opcao(c.titulo, "iniciar", lg.rotulo_da_nota(guardadas.get(c.id)), c=c.id) for c in lg.casos_do_nivel(nivel)])]
    return t.tela(TITULO, *blocos, t.texto(lg.AVISO))


def _caso(caso_id, semente):
    c, lista = lg.caso(caso_id), lg.opcoes(caso_id)
    botoes = [t.opcao(lista[pos][0], "escolher", c=caso_id, o=pos) for pos in lg.ordem_das_opcoes(caso_id, semente)]
    return t.tela(c.titulo, t.texto(lg.NIVEIS[c.nivel]), t.texto(c.contexto), t.secao("O que você faz?"), t.opcoes(*botoes), t.botao("← Casos", "casos"), t.texto(lg.AVISO))


def _resultado(caso_id, escolha):
    c = lg.caso(caso_id)
    acertou, porque = lg.responder(caso_id, escolha)
    try:
        antes = lg.melhor_nota(caso_id)
        nota, melhor = lg.registrar(caso_id, escolha)
    except Exception:  # Banco ocupado: o resultado aparece mesmo assim, só a nota não fica guardada
        antes, (nota, melhor) = None, (lg.nota(caso_id, escolha), None)
    blocos = [t.aviso(("✅ " + lg.ACERTOU) if acertou else ("❌ " + lg.ERROU), acertou), t.texto(f"Você escolheu: {lg.opcoes(caso_id)[escolha][0]}"), t.texto(porque)]
    if not acertou:
        melhor_texto, melhor_porque = lg.opcoes(caso_id)[lg.MELHOR]
        blocos += [t.secao("A melhor opção era"), t.texto(melhor_texto), t.texto(melhor_porque)]
    blocos += [t.secao("O que fazer na prática"), t.texto(lg.pratica_em_texto(caso_id)), t.secao(f"Nota deste caso: {nota} de 100"), t.texto(lg.frase_do_recorde(antes, nota, melhor)),
               t.opcoes(t.opcao("🔁 Tentar de novo", "iniciar", c=caso_id), t.opcao("➡ Próximo caso", "iniciar", c=lg.proximo(caso_id)), em_linha=True),
               t.botao("← Casos", "casos"), t.texto(lg.AVISO)]
    return t.tela(c.titulo, *blocos)


# --- Lista de verificação ---
def _lista(manter=False):
    feitos = lg.marcados()
    blocos = [t.botao("← Menu", "abrir"), t.texto(f"{lg.porcentagem(feitos)}% pronto: {len(feitos)} de {len(lg.ITENS)} itens marcados. {lg.resumo_da_lista(feitos)}"), t.texto(lg.INTRO_LISTA)]
    for grupo in lg.GRUPOS_LISTA:
        itens = [i for i in lg.ITENS if i.grupo == grupo]
        blocos += [t.secao(grupo), *[t.marca(i.titulo, i.id in feitos, "marcar", id=i.id) for i in itens],
                   t.opcoes(*[t.opcao(f"ℹ {i.titulo}", "info", "Por que importa e como começar", id=i.id) for i in itens])]
    blocos += [t.copiar("📋 Copiar meu plano de melhoria", lg.plano_de_melhoria(feitos)), t.texto(lg.AVISO)]
    return t.tela(TITULO, *blocos, manter=manter)


def _info(id_do_item):
    i = lg.item(id_do_item)  # Item que não existe: ValueError
    return t.tela(TITULO, t.botao("← Minha lista", "lista"), t.secao(i.titulo), t.texto(f"Grupo: {i.grupo}"), t.secao("Por que importa"), t.texto(i.por_que),
                  t.secao("Como começar"), t.texto(i.como_comecar), t.texto(lg.AVISO))


def abrir():
    return _menu()


def agir(acao, dados, campos):
    if acao == "nocoes":
        return _grupos()
    if acao == "grupo":
        return _do_grupo(dados.get("g"))
    if acao == "nocao":
        return _nocao(dados.get("n"))
    if acao == "casos":
        return _casos()
    if acao in ("iniciar", "escolher"):
        caso_id = dados.get("c")
        lg.caso(caso_id)  # Caso que não existe: ValueError
        if acao == "iniciar":
            return _caso(caso_id, random.randrange(lg.MAX_SEMENTE))
        escolha = t.inteiro(dados.get("o"), 0, len(lg.opcoes(caso_id)) - 1, "opção")  # A posição em opcoes(), e não na tela: a ordem sorteada já foi usada para desenhar os botões
        return _resultado(caso_id, escolha)
    if acao == "lista":
        return _lista()
    if acao == "marcar":
        marcada = dados.get("marcada")
        if not isinstance(marcada, bool):
            raise ValueError("marca inválida")
        lg.marcar(dados.get("id"), marcada)  # Item que não existe: ValueError, nada é gravado
        return _lista(manter=True)
    if acao == "info":
        return _info(dados.get("id"))
    return _menu()
