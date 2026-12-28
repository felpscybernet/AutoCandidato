"""Celular: Laboratórios guiados (homelab). A lista dos 12 laboratórios com o progresso; ao tocar em um, os passos para marcar (com o botão que copia cada
comando) e, na outra tela, como provar, o que mostrar no GitHub (com o esqueleto do README) e como contar na entrevista. O celular só mostra, marca e
copia: nada é baixado nem executado, e as marcas ficam só no PC."""
import modules.celular_telas as t
import modules.laboratorios_ti as lab

ID = "laboratorios"
TITULO = "🔬 Laboratórios guiados"
RESUMO = "12 laboratórios práticos de TI para fazer em máquinas virtuais, com passos para marcar, o que mostrar no GitHub e como contar na entrevista."


def _lista_de(itens):
    return "\n".join("• " + item for item in itens)


def _lista():
    todos = lab.estados()
    concluidos, feitos, total = lab.resumo()
    itens = [t.opcao(f"{lab.marcador(todos[lb.id])} {n:02d} · {lb.curto}", "lab", f"{lab.rotulo_progresso(todos[lb.id])} · {lb.nivel} · {lb.tempo}", lab=lb.id)
             for n, lb in enumerate(lab.LABORATORIOS, 1)]
    return t.tela(TITULO, t.texto(f"Laboratórios concluídos: {concluidos} de {len(lab.LABORATORIOS)}. Passos feitos: {feitos} de {total}. "
                                  "Do mais fácil ao mais difícil: cada um vira prova no GitHub e história para a entrevista."),
                  t.aviso(lab.AVISO_VM, False), t.opcoes(*itens))


def _passos(lb, manter=False):
    est = lab.estado(lb.id)
    blocos = [t.opcoes(t.opcao("← Laboratórios", "abrir"), t.opcao("Como mostrar →", "mostrar", lab=lb.id), em_linha=True),
              t.secao(f"{lab.LABORATORIOS.index(lb) + 1}. {lb.titulo}"),
              t.texto(f"{lb.nivel.capitalize()} · {lb.tempo} · {lb.area}\n{lab.rotulo_progresso(est)}"), t.aviso(lb.aviso, False),
              t.secao("O que você vai aprender"), t.texto(_lista_de(lb.aprender)), t.secao("O que você precisa"), t.texto(_lista_de(lb.precisa)),
              t.secao("Passo a passo")]
    for n, p in enumerate(lb.passos, 1):
        blocos += [t.marca(f"{n}. {p.titulo}", p.id in est.marcados, "marcar", lab=lb.id, passo=p.id), t.texto(p.detalhe)]
        if p.comando:
            blocos.append(t.copiar("📋 Copiar o comando", p.comando))
    blocos.append(t.botao("Como mostrar: provas, GitHub e entrevista →", "mostrar", lab=lb.id))
    return t.tela(TITULO, *blocos, manter=manter)


def _como_mostrar(lb):
    est = lab.estado(lb.id)
    readme, entrevista = lab.texto_readme(lb, est), lab.texto_entrevista(lb, est)
    return t.tela(TITULO, t.opcoes(t.opcao("← Laboratórios", "abrir"), t.opcao("← Passos", "lab", lab=lb.id), em_linha=True),
                  t.secao(f"{lab.LABORATORIOS.index(lb) + 1}. {lb.titulo}"), t.texto(lab.rotulo_progresso(est)),
                  t.secao("Como provar que fez"), t.texto(_lista_de(lb.provar)),
                  t.texto("Guarde as provas enquanto faz. Antes de publicar, cubra o que for seu (nome, endereço da sua casa, dados da sua rede de verdade)."),
                  t.secao("O que mostrar no GitHub"), t.texto(f"Nome sugerido para o repositório: {lb.repositorio}\n\nO que enviar:\n{_lista_de(lb.commitar)}"),
                  t.copiar("📋 Copiar esqueleto do README", readme), t.texto(readme),
                  t.secao("Como contar na entrevista"), t.copiar("📋 Copiar como contar na entrevista", entrevista), t.texto(entrevista))


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "lab":
        return _passos(lab.laboratorio(dados.get("lab")))
    if acao == "mostrar":
        return _como_mostrar(lab.laboratorio(dados.get("lab")))
    if acao == "marcar":
        lb = lab.laboratorio(dados.get("lab"))
        marcada = dados.get("marcada")
        if not isinstance(marcada, bool):
            raise ValueError("marca inválida")
        lab.marcar(lb.id, dados.get("passo"), marcada)  # Passo que não existe: ValueError, nada é gravado
        return _passos(lb, manter=True)
    return _lista()
