"""Celular: Praticar terminal Linux. As mesmas missões da janela do PC, num terminal SIMULADO (nada roda no computador): história, objetivo, o campo do comando, Executar,
Dica, Solução (com confirmação) e Recomeçar, e as últimas 25 linhas do terminal. O sistema de arquivos de mentira de cada tentativa fica na memória do app, no PC
(some quando o app fecha); só as estrelas ficam gravadas no banco."""
import re
import secrets
import threading
from collections import OrderedDict

import modules.celular_telas as t
import modules.terminal_linux as tl

ID = "terminal_linux"
TITULO = "🐧 Praticar terminal Linux"
RESUMO = "Terminal de treino simulado com 20 missões: digite ls, cd, grep, chmod, find e outros comandos num sistema de arquivos de mentira, como num teste de suporte."
MAX_SESSOES = 8
_sessoes = OrderedDict()  # shortcut: só na memória do app, no máximo 8 tentativas (sai a que ficou mais tempo sem uso); o que vale de verdade, as estrelas, está no banco
_trava = threading.Lock()
_CHAVE = r"[A-Za-z0-9_-]{6,12}"  # O formato das chaves que secrets.token_urlsafe(6) gera
_NOTA = "A fonte do celular não tem largura fixa, então as colunas do ls -l podem parecer tortas. Nada do que você digita roda no celular nem no PC."


def _lista(aviso=None, ok=True):
    blocos = [t.aviso(aviso, ok) if aviso else None, t.texto(tl.AVISO),
              t.texto(f"{tl.resolvidas()} de {len(tl.MISSOES)} missões cumpridas · {tl.total_de_estrelas()} de {3 * len(tl.MISSOES)} estrelas. "
                      "Toque numa missão, digite os comandos no campo e toque em Executar.")]
    for numero, nome in tl.NOMES_DOS_NIVEIS.items():
        blocos += [t.secao(nome), t.opcoes(*[t.opcao(f"{tl.texto_de_estrelas(tl.estrelas_de(m.id))} {m.titulo}", "missao", id=m.id) for m in tl.MISSOES if m.nivel == numero])]
    return t.tela(TITULO, *blocos)


def _tela_missao(chave, aviso=None, ok=True, confirmar=False, copiar=None, manter=True):
    s = _sessoes[chave]
    m = s.missao
    proxima = tl.proxima(m.id) if s.resolvida else None
    terminal = "\n".join(s.ultimas_linhas() + [s.prompt()])  # Termina no prompt, como um terminal esperando o próximo comando
    return t.tela(TITULO, t.botao("← Missões", "abrir"), t.secao(f"{m.titulo} ({tl.NOMES_DOS_NIVEIS[m.nivel]})"), t.texto(m.historia), t.texto("🎯 Objetivo: " + m.objetivo),
                  t.campo("comando", "Comando", "", linhas=1),
                  t.opcoes(t.opcao("▶ Executar", "executar", s=chave), t.opcao("💡 Dica", "dica", s=chave), em_linha=True),
                  t.opcoes(t.opcao("✔ Confirmar: ver a solução" if confirmar else "👁 Solução", "solucao_ok" if confirmar else "solucao", s=chave),
                           t.opcao("🔄 Recomeçar", "recomecar", s=chave), em_linha=True),
                  t.aviso(aviso, ok) if aviso else None, t.copiar("📋 Copiar a solução", copiar) if copiar else None,
                  t.opcoes(t.opcao(f"➡ Próxima: {proxima.titulo}", "missao", id=proxima.id)) if proxima else None,
                  t.texto(terminal), t.texto(_NOTA), manter=manter)


def _sessao_da_missao(missao_id):
    """A tentativa em andamento desta missão (a mais recente de volta ao uso) ou uma nova, sem passar de MAX_SESSOES."""
    m = tl.missao(missao_id)  # Id que não existe: ValueError
    chave = next((c for c, s in _sessoes.items() if s.missao.id == m.id), None)
    if chave is None:
        chave = secrets.token_urlsafe(6)
        _sessoes[chave] = tl.Sessao(m.id)
    _sessoes.move_to_end(chave)
    while len(_sessoes) > MAX_SESSOES:
        _sessoes.popitem(last=False)
    return chave


def abrir():
    with _trava:
        return _lista()


def agir(acao, dados, campos):
    with _trava:
        if acao == "missao":
            return _tela_missao(_sessao_da_missao(dados.get("id")), manter=False)
        if acao not in ("executar", "dica", "solucao", "solucao_ok", "recomecar"):
            return _lista()
        chave = dados.get("s")
        if not isinstance(chave, str) or not re.fullmatch(_CHAVE, chave):
            raise ValueError("chave da sessão inválida")
        if chave not in _sessoes:  # O app foi reaberto, ou abriram missões demais: a tentativa não existe mais
            return _lista("Essa sessão acabou (o app foi reaberto ou muitas missões foram abertas). Escolha a missão de novo.", False)
        _sessoes.move_to_end(chave)
        s = _sessoes[chave]
        if acao == "dica":
            n, texto = s.dica()
            return _tela_missao(chave, f"💡 Dica {n} de {tl.MAX_DICAS}: {texto}")
        if acao == "solucao":
            return _tela_missao(chave, "Ver a solução entrega a resposta e a missão passa a valer 1 estrela. Toque em “Confirmar: ver a solução” se quiser mesmo ver.", False,
                                confirmar=True)
        if acao == "solucao_ok":
            linhas = s.solucao()
            return _tela_missao(chave, "Uma solução (digite no campo, uma linha por vez):\n" + "\n".join(linhas), copiar="\n".join(linhas))
        if acao == "recomecar":
            s.recomecar()
            return _tela_missao(chave, "Recomeçou do sistema de arquivos limpo. As dicas que você já viu continuam contando nas estrelas.")
        comando = campos.get("comando", "")
        if not isinstance(comando, str) or not comando.strip():
            return _tela_missao(chave, "Digite um comando no campo e toque em Executar.", False)
        s.executar(comando)
        estrelas = s.verificar()
        return _tela_missao(chave, f"🎉 Missão cumprida! {tl.texto_de_estrelas(estrelas)}" if estrelas else None)
