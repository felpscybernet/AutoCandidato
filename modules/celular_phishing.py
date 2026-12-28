"""Celular: Analisar e-mail suspeito. Cole o e-mail inteiro (com o cabeçalho) e a mesma tela mostra o parecer, cada sinal achado (com a gravidade escrita e a linha
do e-mail que o causou), o caminho, os links desarmados, o que fazer agora (caixinhas), o relatório para o time de segurança e a resposta de entrevista, ou um dos seis
e-mails de exemplo com gabarito. A leitura é do módulo analise_phishing, igual à janela do PC: tudo local, nenhum link é aberto e o celular não guarda nada (o texto
vai e volta nos campos da tela e as caixinhas marcadas viajam nos dados dos botões)."""
import modules.analise_phishing as phishing
import modules.celular_telas as t

ID = "phishing"
TITULO = "🎣 Analisar e-mail suspeito"
RESUMO = "Cole um e-mail suspeito (com o cabeçalho) e veja os sinais de golpe, o caminho dele e os links desarmados, sem abrir nada e sem internet."
MAX_ACHADOS_NA_TELA = 30  # Cada sinal é um bloco da tela (no máximo 80 blocos): o que passar disso vira uma linha só
MAX_LINKS_NA_TELA = 15  # shortcut: o celular mostra os 15 primeiros links, cada um cortado em 300 letras; o PC mostra todos (até 50), subir se faltarem
TAMANHO_DO_LINK = 300
AVISO_DE_CORTE = f"O celular manda só as primeiras {t.MAX_TEXTO} letras do e-mail (o PC lê {phishing.MAX_TEXTO}). Se faltar alguma parte, use a janela do PC."
ICONE_DO_PARECER = {phishing.GOLPE: "🚨", phishing.DESCONFIE: "⚠", phishing.POUCOS: "🔎"}


def _achado(a):
    return phishing.texto_do_achado(a)


def _resultado(r, texto, mascara):
    """Os blocos do resultado. Golpe e dúvida saem como aviso vermelho; 'poucos sinais' é texto neutro, nunca verde: nada aqui prova que o e-mail é seguro."""
    icone = ICONE_DO_PARECER[r.veredito]
    blocos = [t.aviso(f"{icone} {r.parecer}", False) if r.veredito != phishing.POUCOS else t.secao(f"{icone} {r.parecer}"),
              t.texto(f"Sinais achados: {phishing.conta(r)}. {phishing.AVISO_PISTA}")]
    exemplo = phishing.exemplo_do_texto(texto)
    if exemplo:  # O gabarito só aparece nos exemplos inventados do app, nunca num e-mail seu
        blocos.append(t.texto("🎓 " + phishing.texto_do_gabarito(exemplo, r)))
    if r.tem_cabecalho and r.remetente.endereco:
        dados = [f"De: {r.remetente.nome} <{r.remetente.endereco}>" if r.remetente.nome else f"De: {r.remetente.endereco}"]
        dados += [f"{nome}: {valor}" for nome, valor in (("Responder para", r.remetente.reply_to), ("Return-Path", r.remetente.return_path), ("Assunto", r.assunto), ("Data", r.data)) if valor]
        blocos.append(t.texto("\n".join(dados)))
    reais = [a for a in r.achados if a.gravidade != phishing.NOTA]
    notas = [a for a in r.achados if a.gravidade == phishing.NOTA]
    if reais:
        blocos.append(t.secao("Sinais achados"))
        blocos += [t.aviso(_achado(a), False) for a in reais[:MAX_ACHADOS_NA_TELA]]  # O texto começa com o ícone e a palavra da gravidade: não depende só da cor
        if len(reais) > MAX_ACHADOS_NA_TELA:
            blocos.append(t.texto(f"E mais {len(reais) - MAX_ACHADOS_NA_TELA} sinais mais fracos (veja todos na janela do PC): "
                                  + "; ".join(a.titulo for a in reais[MAX_ACHADOS_NA_TELA:MAX_ACHADOS_NA_TELA + 15])))
    else:
        blocos.append(t.texto("Não achei nenhum sinal de golpe. Isso não prova que o e-mail é seguro: confirme por outro canal se ele pedir algo."))
    blocos += [t.texto(_achado(a)) for a in notas[:3]]

    if r.tem_cabecalho:
        blocos += [t.secao("Caminho do e-mail"), t.texto(f"{phishing.frase_do_ip(r)}\nAutenticação: {phishing.texto_da_autenticacao(r)}")]
        if r.saltos:
            blocos.append(t.tabela(phishing.CABECALHO_DO_CAMINHO, phishing.linhas_do_caminho(r)))
    links = [link.desarmado[:TAMANHO_DO_LINK] for link in r.links[:MAX_LINKS_NA_TELA]]
    blocos += [t.secao("Links (desarmados)"),
               t.texto(phishing.AVISO_SEM_REDE + ("\n\n" + "\n".join(f"{i}. {url}" for i, url in enumerate(links, 1)) if links else "\n\nNão achei nenhum link no texto.")
                       + (f"\n\n(E mais {len(r.links) - MAX_LINKS_NA_TELA} links: veja todos na janela do PC.)" if len(r.links) > MAX_LINKS_NA_TELA else ""))]
    if links:
        blocos.append(t.copiar("📋 Copiar os links desarmados", "\n".join(links)))
    if r.anexos:
        blocos += [t.secao("Anexos"), t.texto("\n".join(f"• {nome}" for nome in r.anexos))]

    blocos.append(t.secao("O que fazer agora"))
    blocos += [t.marca(item, mascara >> i & 1, "marcar", m=mascara, i=i) for i, item in enumerate(phishing.O_QUE_FAZER)]
    blocos += [t.secao("Relatório para o time de segurança"), t.texto("Copie, cole no chamado ou no e-mail da segurança e preencha o que estiver entre [colchetes]."),
               t.copiar("📋 Copiar o relatório", phishing.texto_do_relatorio(r)),
               t.secao("Se perguntarem numa entrevista: “o que você faz ao receber um phishing?”"), t.texto(phishing.RESPOSTA_DE_ENTREVISTA),
               t.copiar("📋 Copiar a resposta", phishing.RESPOSTA_DE_ENTREVISTA)]
    return blocos


def _tela(texto="", resultado=None, aviso=None, mascara=0):
    blocos = [t.aviso(aviso, False)] if aviso else []
    if len(texto) >= t.MAX_TEXTO:
        blocos.append(t.aviso(AVISO_DE_CORTE, False))
    blocos += [t.texto("Cole o e-mail inteiro, com o cabeçalho, e toque em Analisar. A conta é feita no PC, sem internet e sem IA: nenhum link é aberto e o texto não é guardado."),
               t.texto(phishing.INSTRUCOES_DO_ORIGINAL),
               t.campo("email", "E-mail suspeito (com o cabeçalho)", texto, linhas=8),
               t.opcoes(t.opcao("🎣 Analisar", "analisar"), t.opcao("🗑 Limpar", "abrir"), em_linha=True)]
    if resultado:
        blocos += _resultado(resultado, texto, mascara)
    blocos += [t.secao("Ver um exemplo"), t.texto("São e-mails inventados, com gabarito: dá para treinar o olho sem risco."),
               t.opcoes(*[t.opcao(e.titulo, "exemplo", i=i) for i, e in enumerate(phishing.EXEMPLOS)])]
    return t.tela(TITULO, *blocos, manter=bool(resultado or aviso))  # Com resultado ou erro a página fica na altura de onde você tocou


def _analisar(texto, mascara=0):
    try:
        return _tela(texto, phishing.analisar(texto), mascara=mascara)
    except phishing.ErroPhishing as erro:  # Texto vazio ou curto: a mesma tela, com o aviso e o que você escreveu
        return _tela(texto, aviso=str(erro))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    texto = campos.get("email") if isinstance(campos.get("email"), str) else ""
    if acao == "analisar":
        return _analisar(texto)
    if acao == "exemplo":
        return _analisar(phishing.EXEMPLOS[t.inteiro(dados.get("i"), 0, len(phishing.EXEMPLOS) - 1, "exemplo")].texto)
    if acao == "marcar":  # As caixinhas marcadas viajam em `m` (um bit por item): o celular não guarda nada
        mascara, i = t.inteiro(dados.get("m"), 0, 2 ** len(phishing.O_QUE_FAZER) - 1, "marcas"), t.inteiro(dados.get("i"), 0, len(phishing.O_QUE_FAZER) - 1, "item")
        return _analisar(texto, mascara | 1 << i if dados.get("marcada") else mascara & ~(1 << i))
    return abrir()
