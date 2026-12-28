"""Celular: Praticar SQL. Os mesmos exercícios da janela do PC (consultas só de leitura, num banco de treino que existe só na memória): enunciado, dica,
campo para escrever a consulta, Executar, Conferir (marca o exercício como resolvido) e Ver a solução."""
import modules.celular_telas as t
import modules.pratica_sql as sql

ID = "pratica_sql"
TITULO = "🗃 Praticar SQL"
RESUMO = "Exercícios de SQL (SELECT, filtros, JOIN, agrupamento) num banco de treino, com conferência do resultado e a solução."


def _lista():
    blocos = [t.texto(f"{sql.resolvidos()} de {len(sql.EXERCICIOS)} exercícios resolvidos. As tabelas são de um setor de TI de mentira (setores, técnicos, equipamentos e "
                      "chamados): nada do seu app entra aqui."), t.botao("🗂 Ver as tabelas", "tabelas")]
    for nivel in sql.NIVEIS:
        blocos += [t.secao(nivel), t.opcoes(*[t.opcao(("✔ " if sql.estado(e.id) == "resolvido" else "") + e.titulo, "exercicio", id=e.id) for e in sql.EXERCICIOS if e.nivel == nivel])]
    return t.tela(TITULO, *blocos)


def _tabela_do_resultado(resultado):
    linhas = [["NULL" if v is None else v for v in linha] for linha in resultado.linhas[:100]]  # A tela mostra até 100 linhas
    blocos = [t.tabela(resultado.colunas, linhas)]
    if resultado.truncado or len(resultado.linhas) > 100:
        blocos.append(t.texto("Mostrando só as primeiras 100 linhas. Use WHERE para filtrar."))
    return blocos


def _exercicio(ex, consulta="", antes=(), resultado=None):
    blocos = [*antes, t.botao("← Exercícios", "abrir"), t.secao(f"{ex.titulo} ({ex.nivel})"), t.texto(ex.enunciado), t.texto(f"💡 {ex.dica}"),
              t.campo("sql", "Sua consulta SQL", consulta, linhas=6),
              t.opcoes(t.opcao("▶ Executar", "executar", id=ex.id), t.opcao("✔ Conferir", "conferir", id=ex.id), em_linha=True),
              t.opcoes(t.opcao("👁 Ver a solução", "solucao", id=ex.id), t.opcao("🗂 Ver as tabelas", "tabelas", id=ex.id), em_linha=True)]
    if resultado is not None:
        blocos += _tabela_do_resultado(resultado)
    return t.tela(TITULO, *blocos, manter=bool(antes) or resultado is not None)


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "tabelas":
        voltar = t.botao("← Voltar ao exercício", "exercicio", id=dados["id"]) if isinstance(dados.get("id"), str) else t.botao("← Exercícios", "abrir")
        return t.tela(TITULO, voltar, t.secao("Tabelas do banco de treino"), t.texto(sql.texto_das_tabelas()))
    if acao not in ("exercicio", "executar", "conferir", "solucao"):
        return _lista()
    ex = sql.exercicio(dados.get("id"))  # Exercício que não existe: ValueError, vira 'Exercício desconhecido'
    consulta = campos.get("sql", "")
    if acao == "exercicio":
        return _exercicio(ex)
    if acao == "solucao":
        sql.marcar_visto(ex.id)
        return t.tela(TITULO, t.botao("← Voltar ao exercício", "exercicio", id=ex.id), t.secao(f"Solução: {ex.titulo}"), t.texto(ex.solucao),
                      t.copiar("📋 Copiar a solução", ex.solucao), t.texto("Ver a solução não conta como resolver: tente escrever você mesmo e use Conferir."))
    try:
        resultado = sql.executar(consulta)
        if acao == "executar":
            return _exercicio(ex, consulta, [t.aviso(f"✔ Rodou: {len(resultado.linhas)} linha(s).")], resultado)
        certo, mensagem = sql.conferir(ex, resultado)
        if certo:
            sql.marcar_resolvido(ex.id)
        return _exercicio(ex, consulta, [t.aviso(("🎉 " if certo else "") + mensagem, certo)], resultado)
    except sql.ErroSql as erro:
        return _exercicio(ex, consulta, [t.aviso(str(erro), False)])
