"""Celular: Ensaio do pitch de 1 minuto. As 4 respostas (já com as que estão guardadas no PC), o botão Montar e conferir, que mostra o texto do pitch com o
tempo estimado, a nota e os avisos e deixa copiar, e o botão Salvar, que guarda as 4 respostas no PC. O ensaio com a contagem regressiva fica na janela do PC."""
import modules.celular_telas as t
import modules.pitch_ti as pitch

ID = "pitch"
TITULO = "🎙 Ensaio do pitch de 1 minuto"
RESUMO = "Escreva 4 respostas curtas e monte o seu “fale sobre você” de 1 minuto: o app confere o tamanho, o número na conquista, o cargo e as muletas de fala, e dá uma nota."
INTRO = (f"Escreva as 4 respostas, em frases curtas (de {pitch.IDEAL_MIN} a {pitch.IDEAL_MAX} palavras no total dá cerca de 1 minuto) e toque em Montar e conferir. "
         f"O app usa só o que você escrever e deixa {pitch.PREENCHA} no que faltar. O relógio do ensaio está na janela do PC.")


def _resultado(texto):
    c = pitch.conferir(texto)
    nota = f"Nota: {c.nota} de 100" if c.nota is not None else "Nota: ainda não dá para calcular"
    avisos = [t.aviso(f"{pitch.ICONES[x.estado]} {x.titulo}: {x.mensagem}", x.estado == "ok") for x in c.conferencias]
    return [t.secao("Seu pitch"), t.texto(texto), t.copiar("📋 Copiar o pitch", texto), t.texto(c.resumo), t.secao(nota), *avisos, t.texto(c.conta)]


def _tela(valores, aviso=None, texto=None):
    blocos = [t.texto(INTRO)]
    for p in pitch.PERGUNTAS:
        blocos += [t.secao(p.titulo), t.texto(f"{p.ajuda} Exemplo: {p.exemplo}."), t.campo(p.chave, "Sua resposta", valores[p.chave], linhas=3)]
    blocos.append(t.opcoes(t.opcao("📝 Montar e conferir", "montar"), t.opcao("💾 Salvar", "salvar"), em_linha=True))
    if aviso:
        blocos.append(aviso)  # Logo abaixo dos botões: a tela é comprida e o aviso lá em cima ficaria fora da vista
    if texto is not None:
        blocos += _resultado(texto)
    return t.tela(TITULO, *blocos, manter=bool(aviso or texto is not None))


def abrir():
    return _tela(pitch.campos_guardados())


def agir(acao, dados, campos):
    valores = pitch.limpar_campos(campos)  # O que você digitou volta na tela: o celular não guarda nada
    if acao == "montar":
        return _tela(valores, texto=pitch.montar(valores))
    if acao == "salvar":
        pitch.guardar_campos(valores)
        return _tela(valores, t.aviso("✔ As 4 respostas ficaram guardadas no PC, só neste computador."))
    return abrir()
