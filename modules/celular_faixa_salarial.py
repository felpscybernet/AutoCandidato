"""Celular: Faixa salarial de TI. O menor, o do meio (mediana) e o maior salário mensal dos anúncios de TI que o app leu nos últimos dias, por tipo de cargo, e a
pretensão sugerida para cada um. Os mesmos números e avisos da janela do PC."""
import modules.celular_telas as t
import modules.faixa_salarial as faixa

ID = "faixa_salarial"
TITULO = "💰 Faixa salarial de TI"
RESUMO = "Quanto pedem os anúncios de TI que o app leu (menor, mediana e maior por cargo) e a pretensão que o app sugere."


def _tela():
    faixas = faixa.faixas_recentes()
    if not faixas:
        return t.tela(TITULO, t.texto(faixa.SEM_ANUNCIOS), t.botao("🔄 Atualizar", "abrir"))
    linhas = [(f["grupo"], f"{f['n']}{' (fraco)' if f['fraco'] else ''}", faixa.reais(f["minimo"]), faixa.reais(f["mediana"]), faixa.reais(f["maximo"])) for f in faixas]
    return t.tela(TITULO, t.tabela(("Grupo", "Anúncios", "Menor", "Mediana", "Maior"), linhas), t.secao("Pretensão sugerida"),
                  *[t.texto(faixa.frase_da_pretensao(f)) for f in faixas], t.texto(faixa.AVISO), t.botao("🔄 Atualizar", "abrir"))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    return _tela()
