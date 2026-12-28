"""Celular: Ajustes rápidos. Liga e desliga, sem ir até o PC, o que mais pesa no dia a dia (os follow-ups, o robô de respostas e as fontes de vagas) e escolhe os tipos de vaga
e o salário mínimo. Só mexe nas chaves das listas daqui: nunca em senhas, chaves de API nem caminhos. Ligar o que manda mensagem sozinho pede um segundo toque."""
import modules.categorias_vaga as categorias
import modules.celular_telas as t
import modules.condicoes_vaga as condicoes_vaga
import modules.config_manager as config_mgr

ID = "ajustes"
TITULO = "⚙ Ajustes rápidos"
RESUMO = "Liga e desliga follow-ups, robô de respostas e fontes de vagas, e escolhe os tipos de vaga e o salário mínimo, tudo pelo celular."
# (grupo, ((chave da configuração, nome na tela, o que ela faz, manda mensagem sozinho?), ...)). Aumentar estas listas é o único jeito de o celular mexer em mais coisas.
GRUPOS = (
    ("📨 Follow-up", (
        ("followup_envio_automatico", "Enviar follow-ups sozinho",
         "Ligado: o app manda sozinho os follow-ups, por e-mail e pelo WhatsApp. Desligado: ele só avisa e espera você mandar.", True),
        ("followup_whatsapp_ativo", "Follow-up pelo WhatsApp",
         "Prepara um follow-up para quem pediu o currículo pelo WhatsApp e não respondeu. Só sai sozinho se \"Enviar follow-ups sozinho\" estiver ligado.", False),
        ("followup_ativo", "Follow-up por e-mail", "Aponta quem recebeu o seu currículo por e-mail há dias e não respondeu.", False))),
    ("🤖 Robô de respostas", (
        ("robo_responder_sozinho", "Robô responde sozinho o que é simples",
         "Ligado: o robô manda sozinho as respostas simples aos recrutadores. Desligado: ele só prepara e espera o seu toque em 📬 Pendências.", True),
        ("robo_responder_email", "Responder sozinho por e-mail", "Só vale com \"Robô responde sozinho\" ligado.", True),
        ("robo_responder_whatsapp", "Responder sozinho pelo WhatsApp", "Só vale com \"Robô responde sozinho\" ligado.", True))),
    ("🔎 Vagas", (
        ("fontes_ativo", "Ler as listas de vagas dos sites", "O app lê as listas públicas e traz as vagas para você revisar; quem se inscreve é você.", False),
        ("fontes_remotas_ativo", "Vagas remotas de TI do Brasil todo", "Lê também as vagas remotas de TI (Programathor). Vem desligado até você ligar.", False),
        ("fontes_concursos_ativo", "Concursos e processos seletivos de TI no DF", "Lê também as notícias de concursos de TI (PCI Concursos). Vem desligado até você ligar.", False),
        ("segurar_duvidosas", "Vaga duvidosa espera você conferir", "Ligado: a vaga com algo estranho espera o seu sim, mesmo com o envio automático ligado.", False))),
)
CHAVES = tuple((chave, nome, explicacao) for _, itens in GRUPOS for chave, nome, explicacao, _ in itens)
NOMES = {chave: nome for chave, nome, _ in CHAVES}
RISCO = {chave for _, itens in GRUPOS for chave, _, _, manda in itens if manda}  # Ligar estas pede um segundo toque: mandam mensagem sozinhas


def _tipos_marcados(cfg):
    """Os tipos de vaga que você procura; a configuração vazia quer dizer todos."""
    return categorias.procurados(cfg) or set(categorias.CATEGORIAS)


def _salario_do(cfg):
    return str(cfg.get("salario_minimo") or "").strip()


def _tela(aviso=None, ok=True):
    cfg = config_mgr.get_config()
    blocos = [t.aviso(aviso, ok) if aviso else None, t.texto("Toque para ligar ou desligar. A mudança vale na hora e fica salva no PC.")]
    for grupo, itens in GRUPOS:
        blocos.append(t.secao(grupo))
        for chave, nome, explicacao, _ in itens:
            ligado = bool(cfg.get(chave))
            blocos += [t.texto(("✔ " if ligado else "✘ ") + nome + "\n" + explicacao), t.botao("Desligar" if ligado else "Ligar", "trocar", chave=chave)]
    marcados = _tipos_marcados(cfg)
    blocos += [t.secao("🎯 Tipos de vaga que você procura"),
               t.texto("Marque só os tipos que servem: o app lê, avisa e envia o currículo só para eles. Com todos marcados, vale tudo."),
               *[t.marca(tipo, tipo in marcados, "tipo", tipo=tipo) for tipo in categorias.CATEGORIAS],
               t.secao("💰 Salário mínimo"),
               t.texto("Vaga que diz um salário menor que este fica de fora; anúncio sem salário entra normal. Deixe vazio para não filtrar."),
               t.campo("salario", "Salário mínimo por mês, em reais (ex.: 2500)", _salario_do(cfg)), t.botao("Salvar o salário mínimo", "salario")]
    return t.tela(TITULO, *blocos, manter=bool(aviso))


def _trocar(dados):
    chave = dados.get("chave")
    if chave not in NOMES:
        raise ValueError("essa chave não pode ser mudada pelo celular")
    ligado = bool(config_mgr.get_config().get(chave))
    if not ligado and chave in RISCO:  # Ligar o que manda mensagem sozinho: só no segundo toque
        return t.tela(TITULO, t.secao(f"Ligar “{NOMES[chave]}”?"),
                      t.aviso("O app vai mandar mensagens sem esperar o seu toque. Se foi sem querer, cancele.", False),
                      t.botao("✔ Sim, ligar", "ligar", chave=chave), t.botao("✘ Cancelar", "abrir"))
    config_mgr.definir_valor(chave, not ligado)
    return _tela(f"{NOMES[chave]}: {'desligado' if ligado else 'ligado'}.")


def _ligar(dados):
    """2º toque, em “Sim, ligar”: só vale para as chaves que pedem confirmação."""
    chave = dados.get("chave")
    if chave not in RISCO:
        raise ValueError("essa chave não pede confirmação")
    config_mgr.definir_valor(chave, True)
    return _tela(f"{NOMES[chave]}: ligado.")


def _tipo(dados):
    """Marca ou desmarca um tipo de vaga; sempre sobra pelo menos um (sem nenhum, a configuração vazia valeria todos)."""
    tipo = dados.get("tipo")
    if tipo not in categorias.CATEGORIAS:
        raise ValueError("tipo de vaga inválido")
    marcados = set(_tipos_marcados(config_mgr.get_config()))
    if dados.get("marcada"):
        marcados.add(tipo)
    else:
        marcados.discard(tipo)
    if not marcados:
        return _tela("Deixe pelo menos um tipo marcado.", False)
    todos = marcados == set(categorias.CATEGORIAS)
    config_mgr.definir_valor("tipos_de_vaga", "" if todos else ", ".join(c for c in categorias.CATEGORIAS if c in marcados))  # Todos marcados = vazio, como no PC
    return _tela("Tipos de vaga: " + ("todos" if todos else ", ".join(c for c in categorias.CATEGORIAS if c in marcados)) + ".")


def _salario(campos):
    """Guarda o salário mínimo digitado (ou limpa, se vier vazio). Valor que o app não entende não é gravado."""
    texto = (campos.get("salario") or "").strip()
    if not texto:
        config_mgr.definir_valor("salario_minimo", "")
        return _tela("Salário mínimo desligado: o app não filtra por salário.")
    valor = condicoes_vaga.valor_do_salario(texto)
    if valor is None or len(texto) > 20:
        return _tela("Não entendi o valor. Digite o salário mensal em reais, a partir de 300 (ex.: 2500 ou 2.500,00).", False)
    guardado = str(int(valor)) if valor == int(valor) else texto
    config_mgr.definir_valor("salario_minimo", guardado)
    return _tela(f"Salário mínimo: R$ {guardado}. Vaga que diz menos que isso fica de fora.")


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "trocar":
        return _trocar(dados)
    if acao == "ligar":
        return _ligar(dados)
    if acao == "tipo":
        return _tipo(dados)
    if acao == "salario":
        return _salario(campos)
    return _tela()
