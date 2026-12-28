"""Celular: Trilha de carreira em TI. Os cinco degraus (do suporte N1 até redes e segurança) com as habilidades, a certificação e o projeto de cada um: marque o
que você já fez e veja o próximo passo, com um link de busca de curso gratuito. O progresso é o mesmo da janela do PC e fica só nele."""
import modules.celular_telas as t
import modules.trilha_carreira as trilha

ID = "trilha"
TITULO = "🎓 Trilha de carreira em TI"
RESUMO = "Os degraus do suporte N1 até redes e segurança: marque o que já fez e veja o próximo passo com um link para estudar de graça."


def _tela(aviso=None):
    blocos = [t.aviso(aviso)] if aviso else []
    blocos.append(t.texto(trilha.texto_do_resumo()))
    proximo = trilha.proximo_passo()
    if proximo:
        blocos.append(t.link("📖 Estudar o próximo passo (busca de cursos gratuitos)", trilha.link_de_estudo(proximo[1])))
    for degrau in trilha.DEGRAUS:
        feitos, total = trilha.progresso(degrau[0])
        blocos += [t.secao(f"{degrau[1]} — {feitos}/{total}"), t.texto(degrau[2])]
        blocos += [t.marca(f"{item[1]}: {item[2]}", trilha.feito(item[0]), "marcar", id=item[0]) for item in degrau[3]]
    return t.tela(TITULO, *blocos, manter=True)


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "marcar":
        item = str(dados.get("id"))
        trilha.marcar(item, bool(dados.get("marcada")))  # Item que não existe: ValueError, nada é gravado
        return _tela()
    return _tela()
