"""Celular: Modelos de e-mail. Os modelos da página Modelos de e-mail do PC: veja e copie o texto de cada um e edite o texto dos que já existem, sem tirar os marcadores
que o app preenche em cada envio ({nome_vaga}, {seu_nome_completo}...). O nome do modelo não muda; criar, duplicar e apagar modelo só no PC. Nada é enviado."""
import hashlib
import re

import modules.celular_telas as t
import modules.email_manager as email_mgr
from modules.utils import na_ui_e_esperar, print_log

ID = "modelos"
TITULO = "📝 Modelos de e-mail"
RESUMO = ("Ver e copiar o texto dos modelos de e-mail do app e editar o texto dos que já existem, sem perder os marcadores que o app preenche. "
          "Criar e apagar modelo, só no PC.")
MAX_NA_TELA = 40  # shortcut: só 40 modelos na tela; quem tiver mais edita os outros no PC
MAX_LETRAS = 5000  # shortcut: o campo do celular corta em 6000 letras; abaixo disso dá para saber que o texto não foi cortado. O PC não tem limite: texto maior se edita lá
_CHAVE = re.compile(r"[0-9a-f]{12}")
SUMIU = "Esse modelo não existe mais: nada mudou."


# --- Peças ---
def _chave(nome):
    """Um código curto no lugar do nome nos botões: acha o mesmo modelo mesmo que a lista tenha mudado entre dois toques, e um nome enorme não derruba a tela."""
    return hashlib.sha256(nome.encode("utf-8")).hexdigest()[:12]


def _chave_de(dados):
    chave = dados.get("h")
    if not isinstance(chave, str) or not _CHAVE.fullmatch(chave):
        raise ValueError("modelo inválido")
    return chave


def _modelos():
    """Os modelos como a página do PC lista: nome e texto, por ordem de nome (o que não for texto, vindo de um arquivo mexido à mão, não entra)."""
    return dict(sorted((n, c) for n, c in email_mgr.get_email_models().items() if isinstance(n, str) and isinstance(c, str)))


def _achar(dados):
    """(nome, texto) do modelo que o botão aponta; None se ele já saiu da lista."""
    chave = _chave_de(dados)
    return next(((n, c) for n, c in _modelos().items() if _chave(n) == chave), None)


def _marcadores(texto):
    """Os marcadores {assim} do texto, que o app troca pelos dados da vaga e do seu perfil em cada envio."""
    return ", ".join("{" + m + "}" for m in email_mgr.placeholders_restantes(texto)) or "nenhum"


# --- Telas ---
def _lista(aviso=None, ok=True):
    modelos = _modelos()
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None,
                  t.texto("Os modelos de e-mail do app. Aqui você vê e copia o texto de cada um e edita o texto dos que já existem. "
                          "Para criar, renomear, duplicar ou apagar um modelo, use a página Modelos de e-mail do PC."),
                  t.opcoes(*[t.opcao(nome, "ver", h=_chave(nome)) for nome in list(modelos)[:MAX_NA_TELA]]) if modelos else t.texto("Nenhum modelo cadastrado."),
                  t.texto(f"Mostrando {MAX_NA_TELA} de {len(modelos)}: use o PC para os outros.") if len(modelos) > MAX_NA_TELA else None)


def _ver(dados, aviso=None, ok=True):
    achado = _achar(dados)
    if achado is None:
        return _lista(SUMIU, False)
    nome, corpo = achado
    nota = "use Copiar para pegar tudo" if len(corpo) <= t.MAX_COPIA else "grande demais para o celular, veja o resto no PC"
    visivel = corpo if len(corpo) <= t.MAX_TEXTO else corpo[:t.MAX_TEXTO - 80] + f"…\n(texto cortado na tela: {nota})"
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None, t.botao("← Modelos", "abrir"), t.secao(nome), t.texto(visivel),
                  t.texto("Marcadores que o app preenche em cada envio: " + _marcadores(corpo) + "."),
                  t.copiar("📋 Copiar o texto", corpo), t.botao("✏ Editar o texto", "editar", h=_chave(nome)))


def _formulario(nome, original, digitado, aviso=None, ok=True):
    """O texto do modelo para editar, com o que estava escrito; os marcadores mostrados são os do texto salvo (`original`), que têm de continuar lá."""
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None, t.secao(f"Editar o texto: {nome}"),
                  t.texto("Marcadores deste modelo (o app troca cada um pelo dado da vaga ou do seu perfil; não tire nenhum): " + _marcadores(original) + "."),
                  t.campo("texto", "Texto do modelo", digitado, 12), t.botao("💾 Salvar", "salvar", h=_chave(nome)),
                  t.copiar("📋 Copiar o que está escrito", campo="texto"), t.botao("✘ Cancelar", "ver", h=_chave(nome)))


def _editar(dados):
    achado = _achar(dados)
    if achado is None:
        return _lista(SUMIU, False)
    nome, texto = achado
    if len(texto) > MAX_LETRAS:
        return _ver(dados, f"Este texto tem {len(texto)} letras: é grande demais para editar no celular (o máximo é {MAX_LETRAS}). Edite no PC.", False)
    return _formulario(nome, texto, texto)


# --- Ações ---
def _gravar(chave, digitado):
    """Na thread da janela do PC (salvar atualiza a lista da página): confere as regras e troca o texto do modelo, como o botão Salvar modelo.
    Devolve (estado, nome, motivo): 'ok', 'nada' (o texto é o mesmo), 'erro' (com o motivo), 'sumiu' ou 'falhou' (não deu para gravar o arquivo)."""
    achado = next(((n, c) for n, c in _modelos().items() if _chave(n) == chave), None)
    if achado is None:
        return "sumiu", "", ""
    nome, atual = achado
    corpo = re.sub(r"\r\n?", "\n", digitado).strip()
    faltam = sorted(set(email_mgr.placeholders_restantes(atual)) - set(email_mgr.placeholders_restantes(corpo)))
    if not corpo:
        return "erro", nome, "O texto do modelo está vazio."
    if email_mgr.modelo_incompleto(corpo):
        return "erro", nome, "O texto tem uma linha só com '...' no lugar da mensagem. Escreva a mensagem no lugar do '...' e salve de novo."
    if len(corpo) > MAX_LETRAS:
        return "erro", nome, f"O texto tem {len(corpo)} letras e o máximo no celular é {MAX_LETRAS}. Encurte o texto."
    if faltam:
        return "erro", nome, "Faltam estes marcadores, que o app preenche em cada envio: " + ", ".join("{" + m + "}" for m in faltam) + ". Ponha de volta no texto."
    if corpo == atual.strip():
        return "nada", nome, ""
    modelos = email_mgr.get_email_models()
    modelos[nome] = corpo
    # A mesma gravação de salvar_modelos_internamente, mas com o resultado na mão: sem gravar, o modelo não pode ficar mudado só na memória do app
    if not email_mgr.salvar_json_para_arquivo(modelos, email_mgr.EMAIL_TEMPLATES_FILE, "Modelos de e-mail salvos."):
        modelos[nome] = atual
        return "falhou", nome, ""
    email_mgr.popular_lista_modelos()
    print_log(f"Modelo '{nome}' salvo pelo celular.")
    return "ok", nome, ""


def _salvar(dados, campos):
    chave, digitado = _chave_de(dados), campos.get("texto", "")
    try:
        estado, nome, motivo = na_ui_e_esperar(_gravar, chave, digitado)  # shortcut: com uma janela de aviso aberta no PC o toque espera ela fechar (a espera não tem limite); pôr limite se isso incomodar
    except Exception as e:  # A janela do PC pode falhar ao se atualizar: abrir o modelo de novo mostra como ficou
        print_log(f"Celular: não consegui salvar um modelo ({e.__class__.__name__}).")
        return _lista("Algo deu errado agora. Abra o modelo de novo para ver como ficou e tente outra vez.", False)
    if estado == "sumiu":
        return _lista(SUMIU, False)
    if estado in ("erro", "falhou"):
        return _formulario(nome, _modelos().get(nome, ""), digitado, motivo or "Não consegui gravar o arquivo no PC: o modelo continua como era.", False)
    return _ver(dados, "Nada mudou: o texto é o mesmo." if estado == "nada" else "✔ Texto salvo. Os próximos e-mails que usarem este modelo saem com o texto novo.")


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "ver":
        return _ver(dados)
    if acao == "editar":
        return _editar(dados)
    if acao == "salvar":
        return _salvar(dados, campos)
    raise ValueError("essa ação não existe")
