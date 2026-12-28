"""Celular: 'O que fazer hoje'. Lista as ações que esperam você (responder, inscrever, comparecer...) com os botões Feito, Amanhã e Não vou fazer,
os mesmos da página Início do PC."""
from datetime import datetime

import modules.celular_telas as t
import modules.proximas_acoes as proximas_acoes

ID = "fazer_hoje"
TITULO = "✅ O que fazer hoje"
RESUMO = "As ações que esperam você (responder, inscrever, comparecer...) com os botões Feito, Amanhã e Não vou fazer."
MAX_NA_TELA = 15
_COMANDOS = {"feito": "concluir", "amanha": "adiar", "nao": "dispensar"}  # Os nomes em proximas_acoes (resolvidos na hora de usar)
_AVISOS = {"feito": "✔ Marcado como feito.", "amanha": "⏰ Fica para amanhã.", "nao": "✖ Tirado da lista."}


def _tela(aviso=None, manter=False):
    acoes = proximas_acoes.listar()
    blocos = [t.aviso(aviso)] if aviso else []
    if not acoes:
        return t.tela(TITULO, *blocos, t.texto("Nada pendente por enquanto. 🎉"), t.botao("🔄 Atualizar", "abrir"), manter=manter)
    blocos.append(t.texto(f"{len(acoes)} coisa(s) esperando você" + (f" (mostro as {MAX_NA_TELA} primeiras)" if len(acoes) > MAX_NA_TELA else "") + "."))
    for a in acoes[:MAX_NA_TELA]:
        quando = f"{a['quando']:%d/%m %H:%M}" if isinstance(a["quando"], datetime) else ""
        blocos.append(t.secao(f"{a['tipo']}: {a['titulo']}"))
        detalhe = " · ".join(x for x in (a["detalhe"], quando) if x)
        if detalhe:
            blocos.append(t.texto(detalhe))
        if str(a.get("link") or "").startswith(("https://", "http://")):
            blocos.append(t.link("🔗 Abrir o link", a["link"]))
        blocos.append(t.opcoes(t.opcao("✔ Feito", "feito", chave=a["chave"]), t.opcao("⏰ Amanhã", "amanha", chave=a["chave"]),
                               t.opcao("✖ Não vou fazer", "nao", chave=a["chave"]), em_linha=True))
    return t.tela(TITULO, *blocos, t.botao("🔄 Atualizar", "abrir"), manter=manter)


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao in _COMANDOS:
        escolhida = next((a for a in proximas_acoes.listar() if a["chave"] == dados.get("chave")), None)
        if escolhida is None:
            return _tela("Essa ação já não estava na lista.", manter=True)
        getattr(proximas_acoes, _COMANDOS[acao])(escolhida)
        return _tela(_AVISOS[acao], manter=True)
    return _tela()
