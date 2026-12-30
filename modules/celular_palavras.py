"""Celular: Aviso por palavra-chave. A lista de regras (cada uma com o botão de tirar), o campo para pôr regras novas, o teste com o texto de um anúncio ("avisaria?")
e os últimos avisos, com o link da vaga. As regras são as do módulo alertas_palavras, as mesmas da janela do PC; quem confere as vagas é o PC, quando lê os sites,
as newsletters, as agências e os alertas do LinkedIn. O celular não guarda nada: o que você escreve vai e volta nos campos da tela."""
import modules.alertas_palavras as ap
import modules.celular_telas as t

ID = "palavras_chave"
TITULO = "🔔 Aviso por palavra-chave"
RESUMO = "Escreva ferramentas, cargos ou cidades (zabbix, active directory, suporte + brasília) e o app avisa o seu celular na hora quando uma vaga nova trouxer a palavra."
INTRO = ("Escreva o que importa para você: uma ferramenta, um cargo ou uma cidade. Quando o PC ler uma vaga nova (sites de vagas, newsletters, agências e alertas do "
         f"LinkedIn) com a palavra, o aviso sai na hora pelo canal que você ligou (e-mail ou Telegram), sem esperar a prioridade da vaga: no máximo {ap.MAX_AVISOS_POR_DIA} por dia. Uma regra por "
         "linha ou por vírgula; “suporte + brasília” exige as duas palavras na mesma vaga. A palavra vale inteira: “sql” não pega “mysql” (escreva as duas). "
         "O app só avisa: nunca se inscreve por você.")
MAX_LINKS = 8


def _links():
    """Um link por aviso recente. Só entra link de site (http/https) e de tamanho que a página aceita: a validação da tela derrubaria tudo por causa de um só."""
    return [t.link(f"🔗 {h.get('cargo') or 'Vaga'}", h["link"]) for h in ap.historico()[:MAX_LINKS]
            if isinstance(h.get("link"), str) and h["link"].startswith(("https://", "http://")) and len(h["link"]) <= t.MAX_LINK]


def _tela(aviso=None, ok=True, escrito="", anuncio="", teste=None, manter=False):
    """A tela inteira. `escrito` e `anuncio` voltam nos campos; `teste` é o aviso do 'avisaria?' (já um bloco); `manter` deixa a página onde você tocou."""
    lista = ap.regras()
    historico = ap.historico()
    regras = (t.opcoes(*[t.opcao(f"🗑 {r}", "tirar", "Toque para tirar da lista", r=r) for r in lista]) if lista
              else t.texto("Nenhuma regra ainda. Escreva a primeira logo abaixo."))
    blocos = [t.texto(INTRO), t.aviso(aviso, ok) if aviso else None, t.secao(f"Suas regras ({len(lista)} de {ap.MAX_REGRAS})"), regras,
              t.campo("regras", "Regras novas (vírgula ou uma por linha)", escrito, linhas=2), t.botao("➕ Pôr na lista", "adicionar"),
              t.secao("Será que avisaria?"), t.campo("anuncio", "Cole o texto de um anúncio", anuncio, linhas=5), t.botao("🔍 Ver se avisaria", "testar"), teste,
              t.secao("Últimos avisos")]
    if historico:
        linhas = [(ap.quando_na_tela(h) or "—", f"{h.get('cargo') or 'Vaga'}" + (f" — {h['empresa']}" if h.get("empresa") else ""), ", ".join(h.get("palavras") or []),
                   "sim" if h.get("avisada") else "não") for h in historico[:MAX_LINKS]]
        blocos += [t.tabela(("Quando", "Vaga", "Casou com", "Avisou"), linhas), *_links()]
    else:
        blocos.append(t.texto("Ainda nenhuma vaga casou com as suas regras."))
    return t.tela(TITULO, *blocos, manter=bool(manter or aviso or teste))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "adicionar":
        escrito = campos.get("regras") if isinstance(campos.get("regras"), str) else ""
        entraram, frase = ap.adicionar(escrito)
        return _tela(frase, entraram > 0, escrito="" if entraram else escrito, anuncio=_anuncio(campos), manter=True)
    if acao == "tirar":
        regra = dados.get("r")
        if not isinstance(regra, str) or not regra or len(regra) > 200:
            raise ValueError("regra inválida")
        frase = f"✔ “{regra[:60]}” saiu da lista." if ap.remover(regra) else "Essa regra já não estava na lista."
        return _tela(frase, True, anuncio=_anuncio(campos), manter=True)
    if acao == "testar":
        anuncio = _anuncio(campos)
        return _tela(anuncio=anuncio, teste=_resposta_do_teste(anuncio), manter=True)
    return _tela()


def _anuncio(campos):
    texto = campos.get("anuncio")
    return texto if isinstance(texto, str) else ""


def _resposta_do_teste(anuncio):
    if not ap.regras():
        return t.aviso("Ponha uma regra na lista primeiro: sem regras nada avisa.", False)
    if not anuncio.strip():
        return t.aviso("Cole o texto de um anúncio no campo acima.", False)
    quais = ap.regras_que_casam(anuncio)
    return t.aviso(f"✔ Avisaria: casou com {', '.join(quais)}.", True) if quais else t.aviso("✘ Não avisaria: nenhuma regra apareceu nesse texto.", False)
