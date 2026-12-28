"""Celular: Planejador de certificação. Escolha uma certificação de TI (ou um curso com certificado), escreva a data da prova e quantas horas por semana
pode estudar: o PC monta o plano semana a semana, mostra se o tempo cabe e o que fazer nesta semana, e você marca os tópicos e vê se está no ritmo. O
celular não guarda nada: o que fica (data, horas, tópicos marcados) vai para o banco do app no PC, e o que você digitou volta junto em cada toque."""
import modules.celular_telas as t
import modules.plano_certificacao as pc

ID = "certificacao"
TITULO = "🎖 Planejador de certificação"
RESUMO = "Escolha uma certificação de TI, diga a data da prova e as horas por semana: o app monta o plano semana a semana, marca o progresso e avisa se você está no ritmo."
MAX_SEMANAS_NA_TELA = 100  # shortcut: a tela do plano mostra até 100 semanas (uma prova em 2 anos tem 105); o botão Copiar leva todas, subir se alguém precisar


def _lista():
    itens = [t.opcao(c.nome, "ver", pc.resumo(c.id), c=c.id) for c in pc.CATALOGO]
    return t.tela(TITULO, t.texto("Escolha a certificação (ou o curso) que você quer tirar. Depois você diz a data da prova e quantas horas por semana "
                                  "consegue estudar, e o app monta o plano."), t.opcoes(*itens))


def _cert(cert_id, aviso=None, data=None, horas=None, manter=True):
    """A tela da certificação. `data` e `horas` são o que a pessoa digitou nos campos (sem eles, o que está guardado)."""
    v = pc.visao(cert_id)
    cert, e = v.cert, v.estado
    data = data if data is not None else (f"{e.prova:%d/%m/%Y}" if e.prova else "")
    horas = horas if horas is not None else (str(e.horas) if e.horas else "")
    blocos = [t.botao("← Certificações", "abrir")] + ([aviso] if aviso else [])
    blocos += [t.secao(cert.nome), t.texto(pc.resumo(cert_id)), t.texto(f"Para quem serve: {cert.para_quem}"),
               t.texto(f"Horas de estudo, para quem começa do zero: de {cert.horas[0]} a {cert.horas[1]} h (varia muito de pessoa para pessoa)."),
               t.texto(f"O que fazer antes e depois: {cert.ordem}"), t.texto(f"Como estudar sem gastar: {cert.gratis}"), t.texto(pc.aviso_de(cert)),
               t.campo("data", "Data da prova (dia/mês/ano)" if cert.tem_prova else "Terminar o curso até (dia/mês/ano)", data),
               t.campo("horas", "Horas por semana (de 1 a 40)", horas), t.botao("📅 Montar plano", "montar", c=cert_id)]
    if e.passei:
        blocos.append(t.aviso(f"🎉 Parabéns! Você marcou que passou em {e.passei:%d/%m/%Y}. Confira a data na linha do currículo.", True))
    elif v.prova_passou:
        blocos.append(t.aviso(f"A data guardada ({e.prova:%d/%m/%Y}) já passou. Se você passou, marque «Já passei»; se não, escreva uma data nova e "
                              "toque em Montar plano.", False))
    elif v.plano:
        blocos += [t.aviso(v.plano.aviso, v.plano.situacao == pc.FOLGA), t.secao("Esta semana"), t.texto(pc.texto_da_semana(v.plano)),
                   t.aviso(v.ritmo.texto, not v.ritmo.atraso)]
    else:
        blocos.append(t.texto("Escreva a data e as horas por semana e toque em Montar plano: o app mostra se o tempo cabe e o que estudar em cada semana."))
    blocos.append(t.secao("Tópicos: marque o que você já estudou"))
    blocos += [t.marca(tp.titulo, tp.id in e.feitos, "marcar", c=cert_id, k=tp.id) for tp in cert.topicos]
    blocos.append(t.marca("🎉 Já passei (guarda o dia de hoje)", bool(e.passei), "passei", c=cert_id))
    if v.plano:
        blocos += [t.botao("📅 Ver o plano completo", "plano", c=cert_id), t.copiar("📋 Copiar o plano", pc.texto_do_plano(v.plano))]
    blocos += [t.copiar("📋 Copiar «como contar no currículo»", pc.modelo_curriculo(cert_id, e.passei)), t.texto(pc.DICA_CURRICULO)]
    return t.tela(TITULO, *blocos, manter=manter)


def _plano_completo(cert_id):
    v = pc.visao(cert_id)
    if v.plano is None:
        return _cert(cert_id)  # Sem plano (ou já passou): a tela da certificação explica o que fazer
    linhas = pc.linhas_do_plano(v.plano)
    blocos = [t.botao("← " + v.cert.nome, "ver", c=cert_id), t.secao("O plano completo"),
              t.tabela(("Semana", "Período", "O que fazer"), linhas[:MAX_SEMANAS_NA_TELA])]
    if len(linhas) > MAX_SEMANAS_NA_TELA:
        blocos.append(t.texto(f"A tela mostra as primeiras {MAX_SEMANAS_NA_TELA} de {len(linhas)} semanas; o botão Copiar leva o plano todo."))
    return t.tela(TITULO, *blocos, t.copiar("📋 Copiar o plano", pc.texto_do_plano(v.plano)), t.texto(pc.aviso_de(v.cert)))


def _marcada(dados):
    if not isinstance(dados.get("marcada"), bool):
        raise ValueError("marca inválida")
    return dados["marcada"]


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao not in ("ver", "montar", "marcar", "passei", "plano"):
        return _lista()
    cert_id = dados.get("c")
    pc.certificacao(cert_id)  # Certificação que não existe: ValueError
    digitado = {"data": campos.get("data"), "horas": campos.get("horas")}
    if acao == "ver":
        return _cert(cert_id, manter=False)
    if acao == "plano":
        return _plano_completo(cert_id)
    if acao == "montar":
        try:
            pc.salvar_plano(cert_id, digitado["data"], digitado["horas"])
        except pc.ErroPlano as erro:  # Erro de digitação: a mesma tela, com o aviso em vermelho e o que você digitou
            return _cert(cert_id, t.aviso(str(erro), False), **digitado)
        return _cert(cert_id)
    if acao == "marcar":
        pc.marcar_topico(cert_id, dados.get("k"), _marcada(dados))  # Tópico que não existe: ValueError, nada é gravado
    else:
        pc.marcar_passei(cert_id, _marcada(dados))
    return _cert(cert_id, **digitado)
