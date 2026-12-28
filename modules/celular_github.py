"""Celular: Preparar meu GitHub. O checklist de itens para deixar o seu GitHub pronto para o recrutador, com a nota de 0 a 100: marque o que já fez e
veja por que cada item importa e como fazer. O app não entra no seu GitHub; as marcas ficam só no PC."""
import modules.celular_telas as t
import modules.portfolio_github as pg

ID = "github"
TITULO = "🐙 Preparar meu GitHub"
RESUMO = "Checklist para deixar o seu GitHub pronto para o recrutador (perfil, projetos, código), com nota de 0 a 100 e o jeito de fazer cada item."


def _tela(aviso=None):
    feitos = pg.marcados()
    blocos = [t.aviso(aviso)] if aviso else []
    blocos += [t.texto(f"Nota: {pg.nota(feitos)} de 100. {pg.resumo()}")]
    for grupo in pg.GRUPOS:
        blocos.append(t.secao(grupo))
        for i in (i for i in pg.ITENS if i.grupo == grupo):
            blocos += [t.marca(f"{i.titulo} (vale {i.peso})", i.id in feitos, "marcar", id=i.id), t.opcoes(t.opcao("ℹ Por quê e como fazer", "info", id=i.id))]
    return t.tela(TITULO, *blocos, manter=True)


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "marcar":
        pg.marcar(dados.get("id"), bool(dados.get("marcada")))  # Item que não existe: ValueError, nada é gravado
        return _tela()
    if acao == "info":
        i = pg.item(dados.get("id"))
        return t.tela(TITULO, t.botao("← Checklist", "abrir"), t.secao(i.titulo), t.texto(f"Vale {i.peso} pontos · {i.grupo}"), t.secao("Por quê"), t.texto(i.por_que),
                      t.secao("Como fazer"), t.texto(i.como_fazer))
    return _tela()
