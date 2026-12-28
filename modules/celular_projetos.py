"""Celular: Meus projetos. Os projetos que você fez, como na janela do PC: veja, cadastre, edite e exclua (nome, tecnologias, o que resolve, link e prova).
É com eles que o app sugere o que mostrar em cada vaga. Nada é publicado; excluir pede o segundo toque."""
import modules.candidaturas as cand_db
import modules.celular_telas as t
import modules.portfolio as portfolio

ID = "projetos"
TITULO = "🧩 Meus projetos"
RESUMO = "Os projetos que você fez, com tecnologias e link: veja, cadastre, edite e exclua. O app usa eles para sugerir o que mostrar em cada vaga."
CAMPOS = (("nome", "Nome", 1), ("tecnologias", "Tecnologias (ex.: Python, SQLite, Selenium)", 1), ("descricao", "O que resolve", 3),
          ("link", "Link (ex.: github.com/voce/projeto)", 1), ("evidencias", "Prova (README, testes, prints)", 2))
MAX_NA_TELA = 30  # shortcut: só os 30 primeiros por ordem de nome, quem tiver mais edita o resto no PC
MAX_ID = 10 ** 9


def _projeto(projeto_id):
    return next((p for p in cand_db.projetos_listar() if p["id"] == projeto_id), None)


def _id(dados):
    return t.inteiro(dados.get("id"), 0, MAX_ID, "projeto")  # 0 é o projeto novo


def _endereco(projeto):
    """O link do projeto como site (sem o https:// ele não abre no celular); vazio ou estranho, nenhum."""
    link = (projeto.get("link") or "").strip()
    if not link or " " in link:
        return None
    link = link if link.lower().startswith(("http://", "https://")) else "https://" + link
    return link if len(link) <= t.MAX_LINK else None


def _lista(aviso=None, ok=True):
    projetos = cand_db.projetos_listar()
    blocos = [t.aviso(aviso, ok) if aviso else None,
              t.texto("Cadastre só o que existe e você fez. Para cada vaga, o app sugere os projetos com as tecnologias que o anúncio pede. Nada é publicado.")]
    if projetos:
        blocos.append(t.opcoes(*[t.opcao(p["nome"], "abrir_projeto", p.get("tecnologias") or "sem tecnologias", id=p["id"]) for p in projetos[:MAX_NA_TELA]]))
        if len(projetos) > MAX_NA_TELA:
            blocos.append(t.texto(f"Mostrando {MAX_NA_TELA} de {len(projetos)}. Para ver os outros, use o PC."))
    else:
        blocos.append(t.texto("Nenhum projeto cadastrado ainda."))
    blocos.append(t.botao("➕ Novo projeto", "novo"))
    return t.tela(TITULO, *blocos, manter=bool(aviso))


def _ver(projeto_id):
    projeto = _projeto(projeto_id)
    if projeto is None:
        return _lista("Esse projeto não existe mais.", False)
    endereco = _endereco(projeto)
    return t.tela(TITULO, t.secao(projeto["nome"]), t.texto("Tecnologias: " + (projeto.get("tecnologias") or "—")),
                  t.texto("O que resolve: " + projeto["descricao"]) if projeto.get("descricao") else None,
                  t.texto("Prova: " + projeto["evidencias"]) if projeto.get("evidencias") else None,
                  t.link("🔗 Abrir o link", endereco) if endereco else None,
                  t.botao("✏ Editar", "editar", id=projeto_id), t.botao("🗑 Excluir", "excluir", id=projeto_id), t.botao("← Meus projetos", "abrir"))


def _formulario(projeto_id, valores, aviso=None, ok=True):
    """O formulário de projeto novo (id 0) ou de um que já existe, com o que estava escrito."""
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None, t.secao("Editar projeto" if projeto_id else "Novo projeto"),
                  *[t.campo(nome, rotulo, valores.get(nome, ""), linhas) for nome, rotulo, linhas in CAMPOS],
                  t.botao("💾 Salvar", "salvar", id=projeto_id), t.botao("✘ Cancelar", "abrir_projeto" if projeto_id else "abrir", id=projeto_id), manter=bool(aviso))


def _editar(projeto_id):
    projeto = _projeto(projeto_id) if projeto_id else {}
    if projeto is None:
        return _lista("Esse projeto não existe mais.", False)
    return _formulario(projeto_id, {nome: projeto.get(nome) or "" for nome, _, _ in CAMPOS})


def _salvar(projeto_id, campos):
    if projeto_id and _projeto(projeto_id) is None:
        return _lista("Esse projeto não existe mais.", False)
    valores = {nome: campos.get(nome, "") for nome, _, _ in CAMPOS}
    try:
        portfolio.salvar(projeto_id or None, nome=valores["nome"], tecnologias_texto=valores["tecnologias"], descricao=valores["descricao"],
                         link=valores["link"], evidencias=valores["evidencias"])
    except ValueError as erro:  # "Escreva o nome do projeto." Mantém o que foi digitado
        return _formulario(projeto_id, valores, str(erro), False)
    return _lista("Projeto salvo.")


def _confirmar_exclusao(projeto_id):
    projeto = _projeto(projeto_id)
    if projeto is None:
        return _lista("Esse projeto não existe mais.", False)
    return t.tela(TITULO, t.secao(f"Excluir “{projeto['nome']}”?"), t.aviso("O projeto sai da lista e das sugestões para as vagas. Isso não pode ser desfeito.", False),
                  t.botao("✔ Sim, excluir", "excluir_sim", id=projeto_id), t.botao("✘ Cancelar", "abrir_projeto", id=projeto_id))


def _excluir(projeto_id):
    projeto = _projeto(projeto_id)
    if projeto is None:
        return _lista("Esse projeto não existe mais.", False)
    cand_db.projeto_excluir(projeto_id)
    return _lista(f"Projeto “{projeto['nome']}” excluído.")


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "abrir_projeto":
        return _ver(_id(dados))
    if acao == "novo":
        return _editar(0)
    if acao == "editar":
        return _editar(_id(dados))
    if acao == "salvar":
        return _salvar(_id(dados), campos)
    if acao == "excluir":
        return _confirmar_exclusao(_id(dados))
    if acao == "excluir_sim":
        return _excluir(_id(dados))
    return _lista()
