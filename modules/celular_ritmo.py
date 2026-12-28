"""Celular: Ritmo da busca. Troca entre Urgente, Equilibrado e Seletivo com um toque e volta ao que era, como a janela do PC: muda a nota mínima, o limite de envios por dia e os follow-ups.
O Urgente (o robô passa a responder sozinho) e o "Fui contratado" (para tudo e cancela os envios agendados) só valem no segundo toque. A proteção da conta do WhatsApp nunca muda."""
import modules.celular_telas as t
import modules.modo_urgente as ritmos

ID = "ritmo"
TITULO = "⚡ Ritmo da busca"
RESUMO = "Troque entre Urgente, Equilibrado e Seletivo com um toque, volte ao que era ou avise que foi contratado: muda a nota mínima, o limite de envios por dia e os follow-ups."
ESCOLHAS = (ritmos.URGENTE, ritmos.EQUILIBRADO, ritmos.SELETIVO)
PEDEM_CONFIRMACAO = {ritmos.URGENTE: "Mais currículos saem sozinhos e o robô passa a responder sozinho o que é simples."}


def _tela(aviso=None, ok=True):
    atual = ritmos.atual()
    blocos = [t.aviso(aviso, ok) if aviso else None,
              t.texto(f"Ritmo atual: {atual or 'o seu (personalizado)'}"),
              t.texto("Cada ritmo muda de uma vez a nota mínima, o limite do dia e os follow-ups. A proteção da conta do WhatsApp e as travas de segurança (vaga duvidosa, golpe) nunca mudam.")]
    for ritmo in ESCOLHAS:
        blocos += [t.texto(("✔ " if ritmo == atual else "▫ ") + ritmo + "\n" + ritmos.DESCRICOES[ritmo]), t.botao(f"Usar {ritmo}", "usar", ritmo=ritmo)]
    if atual:
        blocos.append(t.botao("↩ Voltar ao que era", "voltar"))
    blocos += [t.secao("🎉 Fui contratado"), t.texto(("✔ " if atual == ritmos.CONTRATADO else "") + ritmos.DESCRICOES[ritmos.CONTRATADO]), t.botao("🎉 Fui contratado", "contratado")]
    return t.tela(TITULO, *blocos, manter=bool(aviso))


def _ritmo(dados):
    ritmo = dados.get("ritmo")
    if ritmo not in ESCOLHAS:
        raise ValueError("ritmo inválido")
    return ritmo


def _usar(dados):
    ritmo = _ritmo(dados)
    if ritmo in PEDEM_CONFIRMACAO and ritmos.atual() != ritmo:  # O robô responder sozinho não pode ligar com um toque só
        return t.tela(TITULO, t.secao(f"Usar o ritmo {ritmo}?"), t.aviso(PEDEM_CONFIRMACAO[ritmo], False),
                      t.botao("✔ Sim, usar", "sim", ritmo=ritmo), t.botao("✘ Cancelar", "abrir"))
    return _sim(dados)


def _sim(dados):
    ritmo = _ritmo(dados)
    ritmos.aplicar(ritmo)
    return _tela(f"Ritmo {ritmo} ligado. Para desfazer, toque em “Voltar ao que era”.")


def _voltar():
    if ritmos.desfazer():
        return _tela("As configurações voltaram ao que eram antes do primeiro ritmo.")
    return _tela("Você ainda não escolheu nenhum ritmo: não há o que voltar.", False)


def _contratado():
    return t.tela(TITULO, t.secao("🎉 Fui contratado?"),
                  t.aviso("Nada mais vai sair sozinho (currículos, follow-ups, respostas do robô), os envios agendados serão cancelados (e não voltam) e o app para de procurar vagas. "
                          "As respostas que chegam por e-mail continuam entrando. “Voltar ao que era” liga tudo de novo.", False),
                  t.botao("✔ Sim, fui contratado", "contratado_sim"), t.botao("✘ Cancelar", "abrir"))


def _contratado_sim():
    canceladas = ritmos.fui_contratado()
    return _tela("Parabéns pelo emprego novo! A busca parou" + (f" e {canceladas} envio(s) agendado(s) foram cancelados." if canceladas else "."))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "usar":
        return _usar(dados)
    if acao == "sim":
        return _sim(dados)
    if acao == "voltar":
        return _voltar()
    if acao == "contratado":
        return _contratado()
    if acao == "contratado_sim":
        return _contratado_sim()
    return _tela()
