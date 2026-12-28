"""Celular: Diagnóstico passo a passo. Explorar: você escolhe o resultado de cada passo de um caso de suporte até um fim (causa provável, o que fazer, o que dizer ao
usuário, o que registrar no chamado e quando escalar). Treinar: uma rodada de 5 sintomas, cada um com 3 opções do que fazer primeiro, o ✔ ou ✘ na hora e a nota no fim.
O celular não guarda nada: o caminho no caso, a semente da rodada e as respostas até agora vão e voltam nos botões; no PC fica só a melhor nota."""
import random

from .utils import print_log
import modules.celular_telas as t
import modules.diagnostico_guiado as diag

ID = "diagnostico"
TITULO = diag.TITULO
RESUMO = "Pratique o diagnóstico de suporte em 10 casos (sem internet, impressora, senha, VPN...): siga a árvore passo a passo ou faça uma rodada de 5 sintomas, com ✔ ou ✘ na hora."
MAX_SEMENTE = 10 ** 9
# shortcut: no celular não dá para voltar a uma pergunta já respondida da rodada (só sair e começar outra); fazer se pedirem


def _melhor_nota():
    try:
        return diag.melhor_nota()
    except Exception as erro:  # Banco ocupado: a tela abre do mesmo jeito, só sem a nota
        print_log(f"Celular, Diagnóstico passo a passo: não li a melhor nota ({erro.__class__.__name__}).")
        return None


def _inicio():
    melhor = _melhor_nota()
    return t.tela(TITULO, t.texto(diag.INTRO), t.texto(diag.AVISO), t.secao("🎯 Treinar"),
                  t.texto(f"Melhor nota: {melhor} de 100." if melhor is not None else "Você ainda não fez nenhuma rodada."),
                  t.botao(f"🎯 Treinar uma rodada de {diag.RODADA} casos", "treinar"),
                  t.secao("🌳 Explorar um caso passo a passo"), t.opcoes(*[t.opcao(c["titulo"], "caso", c=c["id"], p=[]) for c in diag.CASOS]))


# --- Explorar ---
def _caso(caso_id, caminho):
    pos = diag.seguir(caso_id, caminho)  # Caso ou caminho que não existe (ou adulterado): ValueError
    c, caminho = pos["caso"], list(caminho)
    blocos = [t.texto(c["sintoma"])]
    if pos["feitos"]:
        blocos += [t.secao("O que já foi feito"), t.texto("\n".join(diag.resumo_do_caminho(pos["feitos"])))]
    if pos["passo"]:
        p = pos["passo"]
        blocos += [t.secao(f"Passo {len(caminho) + 1} • {diag.NIVEIS[p['nivel']]}"), t.texto(p["texto"]), t.texto(f"Por quê: {p['porque']}"), t.secao("O que você viu?"),
                   t.opcoes(*[t.opcao(s["texto"], "caso", c=c["id"], p=caminho + [i]) for i, s in enumerate(p["saidas"])])]
    else:
        blocos.append(t.secao("✔ Chegamos a um fim deste caminho"))
        for chave, rotulo in diag.PARTES_DO_FIM:
            blocos += [t.secao(rotulo), t.texto(pos["fim"][chave])]
        blocos.append(t.texto(diag.LEMBRETE))
    if caminho:
        blocos.append(t.opcoes(t.opcao("↩ Voltar um passo", "caso", c=c["id"], p=caminho[:-1]), t.opcao("🔁 Recomeçar", "caso", c=c["id"], p=[]), em_linha=True))
    return t.tela(c["titulo"], *blocos, t.botao("← Casos", "abrir"))


# --- Treinar ---
def _rodada_de(dados, feitas):
    """Confere o que veio do celular: a semente e as `feitas` respostas anteriores (cada uma de 0 a 2). Devolve (semente, respostas)."""
    semente = t.inteiro(dados.get("s"), 0, MAX_SEMENTE, "semente")
    escolhas = dados.get("e")
    if not isinstance(escolhas, list) or len(escolhas) != feitas:
        raise ValueError("as respostas anteriores não batem com a pergunta")
    return semente, [t.inteiro(e, 0, diag.OPCOES - 1, "resposta") for e in escolhas]


def _pergunta(semente, q, escolhas):
    caso_id = diag.sortear_rodada(semente)[q]
    c, lista = diag.caso(caso_id), diag.opcoes(caso_id)
    botoes = [t.opcao(lista[pos][0], "escolher", s=semente, q=q, e=escolhas, o=pos) for pos in diag.ordem_das_opcoes(caso_id, semente)]
    return t.tela(TITULO, t.texto(f"Pergunta {q + 1} de {diag.RODADA}"), t.secao(c["titulo"]), t.texto(c["sintoma"]), t.secao("O que você faz PRIMEIRO?"),
                  t.opcoes(*botoes), t.botao("← Sair da rodada", "abrir"))


def _resposta(semente, q, escolhas, escolha):
    caso_id = diag.sortear_rodada(semente)[q]
    lista = diag.opcoes(caso_id)
    acertou, porque = diag.responder(caso_id, escolha)
    blocos = [t.aviso("✔ Certo!" if acertou else "✘ Não é o melhor agora.", acertou), t.texto(f"Você escolheu: {lista[escolha][0]}"), t.texto(porque)]
    if not acertou:
        blocos += [t.secao("O melhor primeiro passo era"), t.texto(lista[diag.MELHOR][0]), t.texto(lista[diag.MELHOR][1])]
    feitas = escolhas + [escolha]
    seguinte = (t.botao("Próxima →", "pergunta", s=semente, q=q + 1, e=feitas) if q + 1 < diag.RODADA else t.botao("Ver a nota →", "nota", s=semente, e=feitas))
    return t.tela(diag.caso(caso_id)["titulo"], *blocos, seguinte)


def _nota(semente, escolhas):
    r = diag.resultado(diag.sortear_rodada(semente), escolhas)
    antes = _melhor_nota()
    try:
        _, melhor = diag.registrar_rodada(r["nota"])  # Repetir o mesmo toque não muda nada: só a melhor nota fica
        recorde = diag.frase_do_recorde(antes, r["nota"], melhor)
    except Exception as erro:  # Banco ocupado: a nota aparece do mesmo jeito
        print_log(f"Celular, Diagnóstico passo a passo: não guardei a nota ({erro.__class__.__name__}).")
        recorde = "Não consegui guardar a nota agora: o banco do app não respondeu."
    blocos = [t.aviso(f"Nota da rodada: {r['nota']} de 100", r["nota"] >= diag.NOTA_BOA),
              t.texto(f"{r['certas']} de {r['total']} certas.   {diag.texto_das_marcas(r['acertos'])}"), t.texto(recorde)]
    if r["revisar"]:
        blocos += [t.secao("O que revisar"), t.texto("Abra cada caso e siga a árvore até o fim, vendo o porquê de cada passo."),
                   t.opcoes(*[t.opcao(diag.caso(i)["titulo"], "caso", f"O melhor primeiro passo era: {diag.opcoes(i)[diag.MELHOR][0]}", c=i, p=[]) for i in r["revisar"]])]
    else:
        blocos.append(t.texto("Nenhum erro: nada para revisar nesta rodada. 🎉"))
    return t.tela(TITULO, *blocos, t.opcoes(t.opcao("🔁 Outra rodada", "treinar"), t.opcao("← Início", "abrir"), em_linha=True))


def abrir():
    return _inicio()


def agir(acao, dados, campos):
    if acao == "caso":
        return _caso(dados.get("c"), dados.get("p", []))
    if acao == "treinar":
        return _pergunta(random.randrange(MAX_SEMENTE), 0, [])
    if acao in ("pergunta", "escolher"):
        q = t.inteiro(dados.get("q"), 0, diag.RODADA - 1, "pergunta")
        semente, escolhas = _rodada_de(dados, q)
        if acao == "pergunta":
            return _pergunta(semente, q, escolhas)
        return _resposta(semente, q, escolhas, t.inteiro(dados.get("o"), 0, diag.OPCOES - 1, "opção"))
    if acao == "nota":
        return _nota(*_rodada_de(dados, diag.RODADA))
    return _inicio()
