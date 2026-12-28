"""Celular: Decifrar vaga de TI. Cole o texto do anúncio (e, se quiser, o seu currículo) e a mesma tela mostra o nível e a experiência pedida, as siglas explicadas,
o que é obrigatório e desejável, contrato e salário, os sinais de alerta e as perguntas para o recrutador. A leitura é do módulo decifrador_vaga, igual à janela
do PC. O celular não guarda nada e o PC também não: o texto vai e volta nos campos da tela."""
import modules.celular_telas as t
import modules.decifrador_vaga as decifrador

ID = "decifrador"
TITULO = "🕵 Decifrar vaga de TI"
RESUMO = "Cole o anúncio de uma vaga e veja o nível, as siglas explicadas, os sinais de alerta e as perguntas para fazer ao recrutador."
PEDACO = 5500  # Um bloco de texto do celular aguenta 6000 letras (t.MAX_TEXTO): fica abaixo para sobrar folga
# shortcut: o celular manda só as primeiras 6000 letras do anúncio (o PC lê 8000); subir junto com t.MAX_TEXTO se anúncios longos forem comuns
AVISO_DE_CORTE = f"O celular manda só as primeiras {t.MAX_TEXTO} letras do anúncio (o PC lê {decifrador.MAX_TEXTO}). Se faltar alguma parte, use a janela do PC."


def _pedacos(paragrafos):
    """Junta os parágrafos em blocos de texto de até PEDACO letras, sem cortar um parágrafo no meio (a tela do celular tem no máximo 80 blocos)."""
    saida, atual = [], ""
    for paragrafo in paragrafos:
        paragrafo = paragrafo[:PEDACO]
        if atual and len(atual) + len(paragrafo) + 2 > PEDACO:
            saida.append(atual)
            atual = ""
        atual = f"{atual}\n\n{paragrafo}" if atual else paragrafo
    return saida + ([atual] if atual else [])


def _resultado(r):
    """Os blocos do resultado: cada alerta é um aviso (com a cor da gravidade) e o resto vai em blocos de texto."""
    blocos = [t.texto(f"Li {r.lidas} letras do anúncio" + (f" (de {r.total}: o resto ficou de fora)." if r.total > r.lidas else "."))]
    for id_, titulo, paragrafos in decifrador.secoes(r):
        blocos.append(t.secao(titulo))
        if id_ == "alertas":
            blocos += [t.aviso(p, p.startswith("✔")) for p in paragrafos]  # Só o 'não achei nada' é verde
        else:
            blocos += [t.texto(p) for p in _pedacos(paragrafos)]
        if id_ == "perguntas":
            blocos.append(t.copiar("📋 Copiar as perguntas", decifrador.texto_das_perguntas(r)))
    blocos.append(t.copiar("📋 Copiar o resultado", decifrador.texto_do_resultado(r, detalhado=False)))
    return blocos


def _tela(anuncio="", curriculo="", resultado=None, aviso=None):
    blocos = [t.aviso(aviso, False)] if aviso else []
    if len(anuncio) >= t.MAX_TEXTO:
        blocos.append(t.aviso(AVISO_DE_CORTE, False))
    blocos += [t.texto("Cole o texto do anúncio e toque em Decifrar. A conta é feita no PC, sem internet e sem IA, e o texto não é guardado."),
               t.campo("anuncio", "Texto do anúncio", anuncio, linhas=8),
               t.campo("curriculo", "Seu currículo (opcional): o app só compara palavras com o anúncio", curriculo, linhas=4),
               t.opcoes(t.opcao("🕵 Decifrar", "decifrar"), t.opcao("🗑 Limpar", "abrir"), em_linha=True)]
    if resultado:
        blocos += _resultado(resultado)
    return t.tela(TITULO, *blocos, manter=bool(resultado or aviso))  # Com resultado ou erro a página fica na altura de onde você tocou


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao != "decifrar":
        return abrir()
    anuncio, curriculo = (campos.get(nome) if isinstance(campos.get(nome), str) else "" for nome in ("anuncio", "curriculo"))
    try:
        return _tela(anuncio, curriculo, decifrador.decifrar(anuncio, curriculo))
    except decifrador.ErroDecifrador as erro:  # Texto vazio ou curto: a mesma tela, com o aviso e o que você escreveu
        return _tela(anuncio, curriculo, aviso=str(erro))
