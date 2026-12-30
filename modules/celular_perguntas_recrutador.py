"""Celular: Perguntas para o recrutador. Escolha o tipo de vaga, marque “Quero perguntar” nas perguntas que vai levar (no máximo 8, em 5 grupos) e “Percebi isto” nos
sinais de alerta que notou; o celular mostra a orientação e copia o roteiro e os sinais. O celular não guarda nada: as caixinhas ficam no banco do app, no PC."""
import modules.celular_telas as t
import modules.perguntas_recrutador as pr

ID = "perguntas_recrutador"
TITULO = "🙋 Perguntas para o recrutador"
RESUMO = "Boas perguntas para fazer ao recrutador e sinais de alerta de uma vaga de TI, em 6 tipos de vaga: marque as suas e copie o roteiro."


def _inicio():
    return t.tela(TITULO, t.texto("Escolha o tipo de vaga. Cada um tem boas perguntas para fazer ao recrutador, em 5 grupos, e sinais de alerta para ficar de olho."),
                  t.texto(pr.AVISO_DECIFRADOR), t.texto(pr.AVISO),
                  t.opcoes(*[t.opcao(pr.titulo(p.id), "perfil", f"{pr.resumo_em_texto(p.id)}. {p.resumo}", p=p.id) for p in pr.PERFIS]))


def _perfil(perfil_id):
    p = pr.perfil(perfil_id)
    marcadas = pr.marcadas(p.id)
    grupos = [(g, pr.perguntas(p.id, g.id)) for g in pr.GRUPOS]
    quantos = len(pr.percebidos(p.id))
    itens = [t.opcao(g.nome, "grupo", f"{sum(q.id in marcadas for q in qs)} de {len(qs)} marcadas", p=p.id, g=g.id) for g, qs in grupos]
    itens.append(t.opcao("🚩 Sinais de alerta", "sinais", f"{quantos} percebido(s) de {len(pr.sinais(p.id))}", p=p.id))
    return t.tela(TITULO, t.botao("← Tipos de vaga", "abrir"), t.secao(pr.titulo(p.id)), t.texto(p.resumo),
                  t.texto(f"Meu roteiro: {len(marcadas)} de {pr.LIMITE_ROTEIRO} perguntas. Sinais percebidos: {quantos}."), t.opcoes(*itens),
                  t.copiar("📋 Copiar meu roteiro", pr.texto_do_roteiro(p.id)) if marcadas else None,
                  t.copiar("📋 Copiar sinais percebidos", pr.texto_dos_sinais(p.id)) if quantos else None)


def _linhas(linhas):
    return t.texto("\n".join(f"{rotulo} {texto}" for rotulo, texto in linhas))


def _grupo(perfil_id, grupo_id, avisos=None, manter=False):
    """As perguntas de um grupo. `avisos` = {id da pergunta: aviso}: a mensagem aparece logo abaixo da pergunta que a pessoa tocou, que é onde a página está."""
    p, g = pr.perfil(perfil_id), pr.grupo(grupo_id)
    marcadas = pr.marcadas(p.id)
    blocos = [t.botao(f"← {p.nome}", "perfil", p=p.id), t.secao(g.nome), t.texto("Marque as perguntas que você quer levar para a conversa.")]
    for q in pr.perguntas(p.id, g.id):
        blocos += [t.marca(q.texto, q.id in marcadas, "marcar", p=p.id, g=g.id, q=q.id), _linhas(pr.linhas_da_pergunta(q))]
        if avisos and q.id in avisos:
            blocos.append(t.aviso(avisos[q.id], False))
    blocos.append(t.texto(f"Meu roteiro: {len(marcadas)} de {pr.LIMITE_ROTEIRO} perguntas."))
    if marcadas:
        blocos.append(t.copiar("📋 Copiar meu roteiro", pr.texto_do_roteiro(p.id)))
    return t.tela(TITULO, *blocos, manter=manter)


def _sinais(perfil_id, manter=False):
    p = pr.perfil(perfil_id)
    vistos = pr.percebidos(p.id)
    o = pr.orientacao(len(vistos))
    blocos = [t.botao(f"← {p.nome}", "perfil", p=p.id), t.secao("🚩 Sinais de alerta"), t.texto(pr.AVISO_CURTO),
              t.texto("Marque o que você percebeu na conversa, nas mensagens ou no anúncio. A orientação aparece no fim da lista.")]
    for nome, grupo_de_sinais in (("Neste tipo de vaga", p.sinais), ("Em qualquer vaga", pr.SINAIS_GERAIS)):
        blocos.append(t.secao(nome))
        for s in grupo_de_sinais:
            blocos += [t.marca(s.observar, s.id in vistos, "percebi", p=p.id, s=s.id), _linhas(pr.linhas_do_sinal(s))]
    blocos += [t.secao(f"Sinais percebidos: {len(vistos)}"), t.texto(o.titulo), t.aviso(o.texto, o.nivel != "pesar")]
    if vistos:
        blocos.append(t.copiar("📋 Copiar sinais percebidos", pr.texto_dos_sinais(p.id)))
    return t.tela(TITULO, *blocos, manter=manter)


def abrir():
    return _inicio()


def agir(acao, dados, campos):
    if acao == "perfil":
        return _perfil(dados.get("p"))
    if acao == "grupo":
        return _grupo(dados.get("p"), dados.get("g"))
    if acao == "sinais":
        return _sinais(dados.get("p"))
    if acao == "marcar":
        p, g, q = dados.get("p"), dados.get("g"), dados.get("q")
        if not isinstance(q, str) or q not in {x.id for x in pr.perguntas(p, g)}:  # Também confere o tipo de vaga e o grupo: ValueError se não existirem
            raise ValueError("essa pergunta não é deste grupo")
        try:
            pr.marcar_pergunta(p, q, dados.get("marcada"))  # `marcada` que não é verdadeiro ou falso: ValueError, nada é gravado
        except pr.LimiteDoRoteiro as erro:
            return _grupo(p, g, {q: str(erro)}, manter=True)
        return _grupo(p, g, manter=True)
    if acao == "percebi":
        pr.marcar_sinal(dados.get("p"), dados.get("s"), dados.get("marcada"))
        return _sinais(dados.get("p"), manter=True)
    return _inicio()
