"""Celular: Minhas histórias para entrevista (STAR). A lista das histórias e a cobertura das 10 competências; a história com a revisão (sem IA), o roteiro de 2 minutos e o botão
de copiar; o formulário (título, competência e as 4 partes) para criar e editar; a exclusão com confirmação em 2 toques; o ensaio (uma pergunta, e só depois do botão a sua história,
com o botão Ensaiei) e um exemplo inventado. Tudo é feito pela mesma lógica da janela do PC (historias_star), e as histórias ficam só no banco do PC: o celular não guarda nada, e
o que está nos botões é só o número da história, da competência e da pergunta."""
import sqlite3

import modules.celular_telas as t
import modules.historias_star as hs

ID = "historias_star"
TITULO = "⭐ Minhas histórias para entrevista (STAR)"
RESUMO = "Guarde as suas histórias reais no método STAR (situação, tarefa, ação, resultado), receba uma revisão sem IA e o roteiro de 2 minutos, e ensaie com 40 perguntas de comportamento."
MAX_NUMERO = 10 ** 9
CAMPOS_DA_TELA = ("titulo", *hs.CAMPOS)
SUMIU = "Essa história não existe mais: ela foi excluída?"


def _lista(aviso=None, ok=True):
    historias = hs.listar()
    itens = [t.opcao(h["titulo"] or "(sem título)", "historia", hs.detalhe_da_historia(h), h=h["id"]) for h in historias]
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None, t.texto(hs.AVISO), t.texto(hs.COMO_FUNCIONA),
                  t.secao(f"Minhas histórias ({len(historias)} de {hs.MAX_HISTORIAS})"),
                  t.opcoes(*itens) if itens else t.texto("Você ainda não guardou nenhuma história."),
                  t.opcoes(t.opcao("➕ Nova história", "nova"), t.opcao("🎲 Ensaiar com uma pergunta", "ensaiar", "Tente responder em voz alta e só depois veja a sua história"),
                           t.opcao("👀 Ver um exemplo", "exemplo", "Uma história inventada, só para mostrar como fica")),
                  t.secao("Cobertura das 10 competências"), t.texto(hs.texto_da_cobertura(historias)), t.texto(hs.JA_EXISTE), t.texto(hs.LIMITES))


def _revisao(h):
    """Os blocos da revisão (✅ ou ⚠ com o porquê) e do roteiro de 2 minutos, com o botão de copiar."""
    dicas, texto, palavras = hs.revisar(h), hs.roteiro(h), hs.palavras_do_roteiro(h)
    return [t.secao("Revisão (regras simples, sem IA)"), t.texto(hs.resumo_da_revisao(dicas)), *[t.aviso(hs.linha_da_dica(d), d.estado == "ok") for d in dicas],
            t.secao("Roteiro de 2 minutos"), t.texto(texto), t.texto(f"{palavras} palavras, uns {hs.tempo_do_roteiro(palavras)} de fala."), t.copiar("📋 Copiar o roteiro", texto)]


def _historia(h, aviso=None, ok=True):
    comp = hs.competencia(h["competencia"])
    partes = [b for p in hs.PARTES for b in (t.secao(p.nome), t.texto(h[p.chave] or "(em branco)"))]
    return t.tela(TITULO, t.botao("← Histórias", "abrir"), t.aviso(aviso, ok) if aviso else None, t.secao(h["titulo"]),
                  t.texto(f"{comp.nome} · {hs.texto_dos_ensaios(h['ensaios'])}"), t.texto("O que o entrevistador quer saber: " + comp.quer), *partes, *_revisao(h),
                  t.opcoes(t.opcao("✏ Editar", "editar", h=h["id"]), t.opcao("🗑 Excluir", "excluir", h=h["id"]), em_linha=True), t.texto(hs.LIMITES))


def _formulario(h_id, comp_id, valores, aviso=None, manter=False):
    """O formulário de uma história nova (h_id 0) ou da que está sendo editada. `valores` é o que está nos campos; o tipo de competência escolhido volta nos botões."""
    bolinha = lambda c: ("● " if c.id == comp_id else "○ ") + c.nome
    blocos = [t.botao("← Cancelar", "historia" if h_id else "abrir", **({"h": h_id} if h_id else {})), t.secao("Editar a história" if h_id else "Nova história"), t.texto(hs.AVISO),
              t.campo("titulo", f"Título (até {hs.MAX_TITULO} letras)", valores["titulo"]), t.secao("Competência (o que o entrevistador quer testar)"),
              t.opcoes(*[t.opcao(bolinha(c), "competencia", h=h_id, c=c.id) for c in hs.COMPETENCIAS])]
    for p in hs.PARTES:
        blocos += [t.texto(f"{p.nome}: {p.dica}"), t.campo(p.chave, f"{p.nome} (até {hs.MAX_PARTE} letras)", valores[p.chave], linhas=5)]
    blocos.append(t.opcoes(t.opcao("💾 Salvar", "salvar", h=h_id, c=comp_id), t.opcao("Cancelar", "historia" if h_id else "abrir", **({"h": h_id} if h_id else {})), em_linha=True))
    if aviso:
        blocos.append(aviso)  # Logo abaixo dos botões: a tela é comprida e o aviso lá em cima ficaria fora da vista
    return t.tela(TITULO, *blocos, manter=bool(manter or aviso))


def _pergunta(q):
    comp, texto = hs.pergunta(q)
    servem = hs.historias_da_competencia(comp.id)
    blocos = [t.botao("← Histórias", "abrir"), t.secao(f"Competência: {comp.nome}"), t.texto("O que o entrevistador quer saber: " + comp.quer), t.secao("A pergunta"), t.texto(texto),
              t.texto("Tente responder em voz alta, sem olhar. Só depois abra a sua história.")]
    if servem:
        blocos.append(t.opcoes(*[t.opcao("👁 Mostrar minha história", "mostrar", h["titulo"], h=h["id"], q=q) for h in servem]))
    else:
        blocos += [t.texto("Você ainda não tem uma história pronta para esta competência. Crie uma (ou termine um rascunho): quando ela tiver as 4 partes, aparece aqui."),
                   t.botao("➕ Criar uma para esta competência", "nova", c=comp.id)]
    return t.tela(TITULO, *blocos, t.opcoes(t.opcao("🎲 Outra pergunta", "ensaiar", q=q)))


def _mostrar(h, q):
    return t.tela(TITULO, t.botao("← Histórias", "abrir"), t.secao("A pergunta"), t.texto(hs.pergunta(q)[1]), t.secao(f"A sua história: {h['titulo']}"), t.texto(hs.roteiro(h)),
                  t.texto("Compare com o que você disse em voz alta: a Ação ficou clara? O Resultado tem número? Quando terminar, toque em Ensaiei."),
                  t.opcoes(t.opcao("✔ Ensaiei", "ensaiei", h=h["id"], q=q), t.opcao("🎲 Outra pergunta", "ensaiar", q=q), em_linha=True))


def _exemplo():
    ex = hs.EXEMPLO
    partes = [b for p in hs.PARTES for b in (t.secao(p.nome), t.texto(ex[p.chave]))]
    return t.tela(TITULO, t.botao("← Histórias", "abrir"), t.aviso("EXEMPLO INVENTADO: não é a sua história e não foi guardado. Escreva a sua só com o que de fato aconteceu com você.", False),
                  t.secao(ex["titulo"]), t.texto(f"Competência: {hs.competencia(ex['competencia']).nome}"), *partes, *_revisao(ex), t.opcoes(t.opcao("➕ Escrever a minha", "nova")))


def _numero(dados, nome="h"):
    return t.inteiro(dados.get(nome), 1, MAX_NUMERO, "história" if nome == "h" else "pergunta")


def _competencia(valor):
    """A competência que veio no botão: vazia (ainda não escolhida) ou uma das 10; qualquer outra coisa é ValueError."""
    if valor in ("", None):
        return ""
    hs.competencia(valor)
    return valor


def _valores(campos):
    return {k: campos[k] if isinstance(campos.get(k), str) else "" for k in CAMPOS_DA_TELA}


def _salvar(h_id, comp_id, valores):
    try:
        h = hs.salvar({**valores, "competencia": comp_id}, h_id or None)
    except hs.ErroHistoria as erro:  # Texto grande demais, sem título ou sem competência: o mesmo formulário, com o que você escreveu
        return _formulario(h_id, comp_id, valores, t.aviso(str(erro), False))
    except sqlite3.Error:  # Banco ocupado: nada se perde, o texto continua nos campos
        return _formulario(h_id, comp_id, valores, t.aviso("Não consegui guardar agora: o banco do app está ocupado. O seu texto continua aqui: toque em Salvar de novo.", False))
    return _historia(h, "✔ História guardada. Veja abaixo a revisão e o roteiro.")


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "nova":
        return _formulario(0, _competencia(dados.get("c")), _valores({}))
    if acao in ("editar", "competencia", "salvar"):
        h_id = t.inteiro(dados.get("h", 0), 1 if acao == "editar" else 0, MAX_NUMERO, "história")  # 0 é a história nova
        if acao == "editar":
            h = hs.obter(h_id) if h_id else None
            return _formulario(h_id, h["competencia"], h) if h else _lista(SUMIU, False)
        comp_id, valores = _competencia(dados.get("c")), _valores(campos)
        return _formulario(h_id, comp_id, valores, manter=True) if acao == "competencia" else _salvar(h_id, comp_id, valores)
    if acao == "exemplo":
        return _exemplo()
    if acao == "ensaiar":
        return _pergunta(hs.sortear_pergunta(t.inteiro(dados["q"], 0, len(hs.PERGUNTAS) - 1, "pergunta") if "q" in dados else None))
    if acao in ("historia", "excluir", "excluir_ok", "mostrar", "ensaiei"):
        h = hs.obter(_numero(dados))
        q = t.inteiro(dados.get("q"), 0, len(hs.PERGUNTAS) - 1, "pergunta") if acao in ("mostrar", "ensaiei") else None
        if h is None:
            return _lista(SUMIU, False)
        if acao == "historia":
            return _historia(h)
        if acao == "excluir":
            return t.tela(TITULO, t.aviso(f"Excluir a história “{h['titulo']}”? Isso não tem volta.", False),
                          t.opcoes(t.opcao("🗑 Sim, excluir", "excluir_ok", h=h["id"]), t.opcao("Cancelar", "historia", h=h["id"]), em_linha=True))
        if acao == "excluir_ok":
            feita = hs.excluir(h["id"])
            return _lista("✔ História excluída." if feita else SUMIU, feita)
        if acao == "mostrar":
            return _mostrar(h, q)
        n = hs.contar_ensaio(h["id"])
        if n is None:
            return _lista(SUMIU, False)
        return t.tela(TITULO, t.aviso(f"✔ Anotado: “{h['titulo']}” está {hs.texto_dos_ensaios(n)}.", True), t.opcoes(t.opcao("🎲 Outra pergunta", "ensaiar", q=q)),
                      t.botao("← Histórias", "abrir"))
    return _lista()
