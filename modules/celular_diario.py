"""Celular: Diário da busca. A linha do tempo de tudo o que aconteceu na sua busca (currículos enviados, respostas, entrevistas, follow-ups, posts e as suas
anotações), da mais nova para a mais antiga, com busca por palavra. Dá para escrever uma anotação nova (uma ligação, um contato que alguém passou)."""
import modules.celular_telas as t
import modules.diario_busca as diario

ID = "diario"
TITULO = "📓 Diário da busca"
RESUMO = "Tudo o que aconteceu na sua busca numa linha do tempo, com busca por palavra, e um campo para anotar o que você quiser lembrar."
MAX_NA_TELA = 40
MAX_BUSCA = 60
MAX_ANOTACAO = 600  # O PC aceita 2000; no celular uma anotação é um lembrete curto


def _tela(busca="", aviso=None):
    achados = diario.linha_do_tempo(busca, limite=MAX_NA_TELA + 1)
    linhas = [(str(i["quando"])[:16], i["tipo"], " · ".join(p for p in (i["vaga"], i["detalhe"]) if p)[:200]) for i in achados[:MAX_NA_TELA]]
    nota = "Nada encontrado." if not linhas else ("Os " + str(MAX_NA_TELA) + " mais recentes (use a busca para achar os outros).") if len(achados) > MAX_NA_TELA else f"{len(linhas)} acontecimento(s)."
    blocos = [aviso] if aviso else []
    blocos += [t.campo("anotacao", "Anotar (uma ligação, como foi a entrevista, um contato...)", "", 3), t.botao("📝 Guardar anotação", "anotar"),
               t.secao("Linha do tempo"), t.campo("busca", "Procurar por palavra", busca), t.botao("🔎 Procurar", "buscar"), t.texto(nota)]
    if linhas:
        blocos.append(t.tabela(("Quando", "O quê", "Detalhe"), linhas))
    return t.tela(TITULO, *blocos, manter=bool(aviso or busca))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    busca = str(campos.get("busca", ""))[:MAX_BUSCA].strip()
    if acao == "anotar":
        texto = str(campos.get("anotacao", "")).strip()
        if not texto:
            return _tela(busca, t.aviso("Escreva a anotação primeiro.", False))
        diario.anotar(texto[:MAX_ANOTACAO])
        return _tela(busca, t.aviso("✔ Anotação guardada no diário."))
    return _tela(busca if acao == "buscar" else "")
