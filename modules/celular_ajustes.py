"""Celular: Ajustes rápidos. Liga e desliga os follow-ups (e-mail e WhatsApp) sem ir até o PC. Só mexe nas chaves da lista CHAVES: nunca em senhas, chaves de API nem caminhos."""
import modules.celular_telas as t
import modules.config_manager as config_mgr

ID = "ajustes"
TITULO = "⚙ Ajustes rápidos"
RESUMO = "Liga e desliga os follow-ups (e-mail e WhatsApp) pelo celular e mostra o que está valendo."
# (chave da configuração, nome na tela, o que ela faz). Aumentar esta lista é o único jeito de o celular mexer em mais coisas.
CHAVES = (
    ("followup_envio_automatico", "Enviar follow-ups sozinho",
     "Ligado: o app manda sozinho os follow-ups, por e-mail e pelo WhatsApp. Desligado: ele só avisa e espera você mandar."),
    ("followup_whatsapp_ativo", "Follow-up pelo WhatsApp",
     "Prepara um follow-up para quem pediu o currículo pelo WhatsApp e não respondeu. Só sai sozinho se \"Enviar follow-ups sozinho\" estiver ligado."),
    ("followup_ativo", "Follow-up por e-mail",
     "Aponta quem recebeu o seu currículo por e-mail há dias e não respondeu."),
)
NOMES = {chave: nome for chave, nome, _ in CHAVES}


def _tela(aviso=None):
    cfg = config_mgr.get_config()
    blocos = [t.aviso(aviso, True)] if aviso else []
    blocos.append(t.texto("Toque para ligar ou desligar. A mudança vale na hora e fica salva no PC."))
    for chave, nome, explicacao in CHAVES:
        ligado = bool(cfg.get(chave))
        blocos += [t.secao(("✔ " if ligado else "✘ ") + nome), t.texto(explicacao), t.botao("Desligar" if ligado else "Ligar", "trocar", chave=chave)]
    return t.tela(TITULO, *blocos, manter=bool(aviso))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao != "trocar":
        return _tela()
    chave = dados.get("chave")
    if chave not in NOMES:
        raise ValueError("essa chave não pode ser mudada pelo celular")
    novo = not bool(config_mgr.get_config().get(chave))
    config_mgr.definir_valor(chave, novo)
    return _tela(f"{NOMES[chave]}: {'ligado' if novo else 'desligado'}.")
