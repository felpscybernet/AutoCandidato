"""Celular: Meu site de portfólio. Escreva o seu nome, cargo e contatos, marque quais projetos de "Meus projetos" aparecem e gere a página (index.html) no PC, na
pasta site_portfolio da pasta de dados do app. O app não publica nada: quem coloca no ar é você. A foto e a escolha de outra pasta ficam só no PC."""
import os

import modules.apagar_dados as apagar_dados
import modules.candidaturas as cand_db
import modules.celular_telas as t
import modules.portfolio_site as ps

ID = "site_portfolio"
TITULO = "🌐 Meu site de portfólio"
RESUMO = ("Monte a página de portfólio com os projetos de Meus projetos: escreva nome, cargo e contatos, marque o que aparece e gere o site no PC. "
          "O app não publica nada.")
LINHAS = {"sobre": 4}  # Os outros campos têm uma linha
MAX_NA_TELA = 30  # shortcut: só os 30 primeiros projetos por ordem de nome; quem tiver mais marca o resto no PC
MAX_ID = 10 ** 9


def _tela(aviso=None, ok=True, digitado=None, extras=()):
    """A tela inteira. `digitado` é o que está nos campos agora (para não apagar o texto quando algo deu errado); `extras` são blocos logo abaixo do aviso."""
    atual = {**ps.identidade(), **(digitado or {})}
    projetos, fora, foto = cand_db.projetos_listar(), ps.ocultos(), ps.foto_escolhida()
    blocos = [t.aviso(aviso, ok) if aviso else None, *extras,
              t.texto("Monta uma página de portfólio (um arquivo index.html) com os projetos de “Meus projetos” e o que você escrever aqui. Só entra o que está cadastrado. "
                      "O app não publica nada: quem coloca no ar é você."),
              t.secao("Sobre você"),
              *[t.campo(nome, f"{rotulo} — {dica}", atual.get(nome, ""), LINHAS.get(nome, 1)) for nome, rotulo, dica, _ in ps.CAMPOS],
              t.secao(f"Projetos no site ({sum(p['id'] not in fora for p in projetos)} de {len(projetos)})")]
    if projetos:
        blocos += [t.marca(p["nome"] or "(sem nome)", p["id"] not in fora, "mostrar", id=p["id"]) for p in projetos[:MAX_NA_TELA]]
        if len(projetos) > MAX_NA_TELA:
            blocos.append(t.texto(f"Mostrando {MAX_NA_TELA} de {len(projetos)}. Para marcar os outros, use o PC."))
    else:
        blocos.append(t.texto("Nenhum projeto cadastrado ainda: cadastre em “Meus projetos”."))
    blocos += [t.texto(f"Foto: {os.path.basename(foto)} (para trocar, use o PC)." if foto else "Sem foto. Para pôr uma, use o PC."),
               t.botao("💾 Salvar", "salvar"), t.botao("🔨 Gerar o site no PC", "gerar"), t.opcoes(t.opcao("ℹ Como colocar no ar", "como"))]
    return t.tela(TITULO, *blocos, manter=True)


def _gerar():
    try:
        resultado = ps.gerar(os.path.join(apagar_dados.pasta_de_dados(), ps.PASTA))
    except ValueError as erro:  # Sem nome, sem projeto, pasta que não deu para gravar
        return _tela(str(erro), False)
    n = resultado["projetos"]
    extras = [t.texto("Para melhorar:\n" + "\n".join(f"• {a}" for a in resultado["avisos"]))] if resultado["avisos"] else []
    return _tela(f"✔ Site gerado no PC com {n} projeto{'' if n == 1 else 's'}, na pasta {ps.PASTA} da pasta de dados do app. "
                 "Para ver a página e colocar no ar, abra o app no PC: Novas funções > Meu site de portfólio.", True, extras=extras)


def abrir():
    return _tela()


def agir(acao, dados, campos):
    digitado = {nome: campos[nome] for nome, _, _, _ in ps.CAMPOS if nome in campos}
    try:
        ps.salvar_identidade(**digitado)  # Todo toque guarda o que está nos campos: trocar de tela não perde o que foi digitado
    except ValueError as erro:  # Texto grande demais: nada foi gravado, e a tela volta com o que estava escrito
        return _tela(str(erro), False, digitado)
    if acao == "mostrar":
        ps.mostrar_projeto(t.inteiro(dados.get("id"), 1, MAX_ID, "projeto"), bool(dados.get("marcada")))
        return _tela()
    if acao == "salvar":
        return _tela("✔ Guardado neste computador.")
    if acao == "gerar":
        return _gerar()
    if acao == "como":
        return t.tela(TITULO, t.botao("← Meu site de portfólio", "abrir"), t.secao("Como colocar no ar"), t.texto(ps.COMO_PUBLICAR))
    return _tela()
