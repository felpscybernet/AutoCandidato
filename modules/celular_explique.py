"""Celular: Explique em 20 segundos. A lista dos conceitos de TI por área (com a melhor nota de cada um, os de nota baixa e os ainda não treinados primeiro), o campo
para escrever a explicação e o botão Conferir, que mostra a nota com a conta, o que cada item achou e, só depois, a explicação-modelo, a analogia, a pergunta que o
entrevistador faz em seguida e o erro mais comum. O que você escreve volta nos campos da tela e nunca é guardado: no PC ficam só a melhor nota, as tentativas e a data."""
from .utils import print_log
import modules.celular_telas as t
import modules.explique_ti as explique

ID = "explique"
TITULO = "🗣 Explique em 20 segundos"
RESUMO = "Escolha um conceito de TI, explique em 30 a 60 palavras como numa entrevista e veja a nota, o que faltou e a explicação-modelo, tudo conferido no PC sem IA."
ROTULOS_DAS_AREAS = ("Todas", "Redes", "Sistemas", "Nuvem", "Segurança", "Dados")  # Um para todas as áreas e um para cada área, curtos para caberem lado a lado
INTRO = ("Escolha um conceito, escreva como você o explicaria numa entrevista, em uns 20 segundos (de 30 a 60 palavras), e toque em Conferir. A conferência é feita no PC, "
         "sem IA e sem internet: ela procura as ideias-chave e olha tamanho, siglas, analogia e muletas de fala. Ela confere palavras, não entende o sentido: compare com "
         "o modelo, que só aparece depois. Os modelos são resumos de conhecimento geral de TI, escritos sem consultar fontes oficiais: confira os detalhes na documentação "
         "antes de repetir numa entrevista. O que você escreve não é guardado; ficam só a melhor nota, as tentativas e a data.")
SEM_TEXTO = "Escreva a sua explicação antes de conferir: o modelo aparece depois."


def _area(dados):
    """A área escolhida: 0 é todas e de 1 em diante é a posição dela em AREAS (vem do celular: qualquer outro valor é ValueError)."""
    return t.inteiro(dados.get("a", 0), 0, len(explique.AREAS), "área")


def _nome_da_area(area):
    return explique.AREAS[area - 1] if area else None


def _notas():
    """As notas guardadas e, se o banco não respondeu, o aviso para a tela (a lista aparece sem notas)."""
    try:
        return explique.progressos(), None
    except Exception as erro:
        print_log(f"Celular, Explique em 20 segundos: não li as notas ({erro.__class__.__name__}).")
        return {}, t.aviso("Não consegui ler as suas notas agora: o banco do app não respondeu. A lista aparece sem notas.", False)


def _lista(area=0):
    feitos, problema = _notas()
    conceitos = explique.ordem(_nome_da_area(area), feitos)
    areas = t.opcoes(*[t.opcao(("✔ " if i == area else "") + rotulo, "lista", a=i) for i, rotulo in enumerate(ROTULOS_DAS_AREAS)], em_linha=True)
    itens = [t.opcao(f"{explique.marca(feitos.get(c.id))} {c.nome}", "conceito", explique.texto_do_progresso(feitos.get(c.id)), c=c.id, a=area) for c in conceitos]
    return t.tela(TITULO, problema, t.texto(INTRO), areas, t.secao(f"{_nome_da_area(area) or 'Todas as áreas'}: {len(conceitos)} conceitos"),
                  t.texto(explique.resumo_da_lista(conceitos, feitos)), t.opcoes(*itens),
                  t.botao("🎲 Sortear um conceito", "sortear", a=area), manter=False)


def _guardar(c, nota):
    """Soma a tentativa ao conceito e diz como ficou. Banco travado: o resultado aparece do mesmo jeito, só não fica guardado."""
    try:
        novo, antes = explique.registrar(c.id, nota)
    except Exception as erro:
        print_log(f"Celular, Explique em 20 segundos: não guardei a nota ({erro.__class__.__name__}).")
        return t.aviso("Não consegui guardar a nota agora: o banco do app não respondeu.", False)
    if antes is None:
        return t.aviso(f"✔ Primeira nota deste conceito guardada: {nota}." + ("" if nota == 100 else " Leia o modelo abaixo e tente de novo para subir."))
    if nota > antes:
        return t.aviso(f"✔ Nova melhor nota: {nota} (antes era {antes}).")
    return t.aviso(f"A sua melhor nota continua {novo.melhor} (esta foi {nota}). A tentativa {novo.tentativas} ficou guardada.")


def _resultado(c, r, guardado):
    avisos = [t.aviso(f"{explique.ICONES[x.estado]} {x.titulo} ({x.pontos}/{x.maximo}): {x.mensagem}", x.estado == "ok") for x in r.conferencias]
    return [t.secao(f"Nota: {r.nota} de 100"), t.texto(r.resumo), *avisos, t.texto(r.conta), guardado,
            t.secao("Explicação-modelo"), t.texto(c.modelo), t.copiar("📋 Copiar a explicação-modelo", c.modelo),
            t.secao("Analogia do dia a dia"), t.texto(c.analogia),
            t.secao("A pergunta que o entrevistador faz em seguida"), t.texto(c.pergunta), t.texto(f"Resposta curta: {c.resposta}"),
            t.secao("O erro mais comum"), t.texto(c.erro)]


def _conceito(c, area, texto="", resultado=None, aviso=None):
    try:
        andamento = explique.texto_do_progresso(explique.progresso(c.id))
    except Exception as erro:  # Banco travado: a tela abre do mesmo jeito, sem a linha da nota
        print_log(f"Celular, Explique em 20 segundos: não li a nota do conceito ({erro.__class__.__name__}).")
        andamento = "notas indisponíveis agora"
    blocos = [t.botao("← Conceitos", "lista", a=area), t.secao(c.nome), t.texto(f"{c.area} · {andamento}"),
              t.texto(f"Como você explicaria “{c.nome}” numa entrevista, em uns 20 segundos e com palavras simples?"),
              t.campo("explicacao", "Sua explicação", texto, linhas=7),
              t.opcoes(t.opcao("✔ Conferir", "conferir", c=c.id, a=area), t.opcao("🎲 Sortear outro", "sortear", a=area, u=c.id), em_linha=True)]
    if aviso:
        blocos.append(aviso)  # Logo abaixo dos botões: a tela é comprida e o aviso lá em cima ficaria fora da vista
    if resultado:
        blocos += resultado
    return t.tela(TITULO, *blocos, manter=bool(aviso or resultado))


def abrir():
    return _lista()


def agir(acao, dados, campos):
    dados, campos = dados if isinstance(dados, dict) else {}, campos if isinstance(campos, dict) else {}
    if acao == "lista":
        return _lista(_area(dados))
    if acao in ("conceito", "conferir"):
        c, area = explique.conceito(dados.get("c")), _area(dados)
        if acao == "conceito":
            return _conceito(c, area)
        texto = campos.get("explicacao")
        texto = texto if isinstance(texto, str) else ""  # O que você digitou volta na tela: o celular não guarda nada
        r = explique.conferir(c, texto)
        if r.nota is None:
            return _conceito(c, area, texto, aviso=t.aviso(SEM_TEXTO, False))
        return _conceito(c, area, texto, resultado=_resultado(c, r, _guardar(c, r.nota)))
    if acao == "sortear":
        area = _area(dados)
        ultimo = explique.conceito(dados["u"]).id if "u" in dados else None
        return _conceito(explique.sortear(_nome_da_area(area), ultimo), area)
    return abrir()
