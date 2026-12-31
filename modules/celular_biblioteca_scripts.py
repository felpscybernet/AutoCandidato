"""Celular: Biblioteca de scripts de TI. Escolha a linguagem (PowerShell, Bash ou Python), veja a lista e abra um script: para que serve, o código, como funciona, como testar
com segurança, os cuidados e como explicar na entrevista. Dá para copiar o script ou a explicação e marcar 'Já estudei' (a marca fica só no PC). O app nunca executa nenhum
script, e o aviso de que eles foram escritos de memória aparece em toda tela. A fonte do celular não é monoespaçada, e a tela do script avisa isso."""
import modules.biblioteca_scripts as bs
import modules.celular_telas as t

ID = "biblioteca_scripts"
TITULO = "📃 Biblioteca de scripts de TI"
RESUMO = (f"{len(bs.SCRIPTS)} scripts curtos de PowerShell, Bash e Python (disco, usuários, rede, logs, backup, limpeza), cada um com explicação, teste seguro e resposta para a "
          "entrevista. O app só mostra e copia: nunca executa nada.")
FONTE_DO_CELULAR = ("A fonte do celular não é monoespaçada: os recuos e as colunas do código podem parecer tortos. Para ler com calma, copie o script e abra num editor, "
                    "ou use a janela do PC.")
ONDE_USA = {bs.POWERSHELL: "Windows e Active Directory", bs.BASH: "Linux e servidores", bs.PYTHON: "automação em qualquer sistema"}


def _marcados():
    """(os ids marcados, se o banco respondeu). Com o banco ocupado a tela abre mesmo assim, só sem as marcas."""
    try:
        return bs.estudados(), True
    except Exception:
        return set(), False


def _linguagem(valor):
    if valor not in bs.LINGUAGENS:
        raise ValueError("essa linguagem não existe")
    return valor


def _linguagens():
    marcados, respondeu = _marcados()
    n = bs.contagem_por_linguagem()
    itens = [t.opcao(f"{l} ({n[l]} scripts)", "lista", ONDE_USA[l], l=l) for l in bs.LINGUAGENS]
    progresso = bs.texto_do_progresso(marcados) + "." if respondeu else "Não consegui ler as marcas de estudo agora."
    return t.tela(TITULO, t.texto(bs.introducao()), t.texto(progresso), t.aviso(bs.AVISO, False), t.secao("Escolha a linguagem"), t.opcoes(*itens), t.texto(bs.OUTRAS_FUNCOES),
                  t.texto(FONTE_DO_CELULAR))


def _lista(linguagem):
    marcados, _ = _marcados()
    achados = bs.buscar(linguagem=linguagem)
    itens = [t.opcao(("✔ " if s.id in marcados else "") + s.titulo, "ver", f"{bs.NIVEIS[s.nivel]} · {s.categoria}", id=s.id) for s in achados]
    return t.tela(TITULO, t.botao("← Linguagens", "abrir"), t.secao(f"{linguagem}: {len(achados)} scripts"), t.texto("O ✔ marca os que você já estudou."), t.opcoes(*itens),
                  t.aviso(bs.AVISO, False))


def _script(s, aviso=None, manter=False):
    """A tela de um script. `manter` vale quando ela volta depois de marcar a caixinha: a página fica na mesma altura."""
    marcados, _ = _marcados()
    topo = [t.aviso(aviso, False)] if aviso else []
    return t.tela(TITULO, t.botao(f"← Lista de {s.linguagem}", "lista", l=s.linguagem), *topo, t.secao(s.titulo), t.texto(f"{s.linguagem} · {bs.NIVEIS[s.nivel]} · {s.categoria}"),
                  t.aviso(bs.MODOS[s.modo], True), t.marca("Já estudei este script", s.id in marcados, "estudei", id=s.id),
                  t.secao("Para que serve"), t.texto(s.serve), t.secao("Quando usar"), t.texto(s.quando),
                  t.secao("Script"), t.texto(FONTE_DO_CELULAR), t.texto(bs.texto_do_script(s)), t.copiar("📋 Copiar o script", bs.texto_do_script(s)), t.texto(bs.linha_da_conferencia(s)),
                  t.secao("Como funciona"), t.texto(bs.topicos(s.funciona)), t.secao("Como testar com segurança"), t.texto(bs.topicos(s.testar)),
                  t.secao("Cuidados"), t.aviso(bs.topicos(s.cuidados), False), t.secao("Na entrevista"), t.texto(bs.entrevista(s)),
                  t.copiar("📋 Copiar a explicação da entrevista", bs.texto_da_entrevista(s)), t.aviso(bs.AVISO, False), manter=manter)


def _estudei(dados):
    s = bs.script(dados.get("id"))  # Script que não existe: ValueError, nada é gravado
    marcada = dados.get("marcada")
    if not isinstance(marcada, bool):
        raise ValueError("a marca precisa ser verdadeiro ou falso")
    try:
        bs.marcar(s.id, marcada)
    except Exception:  # Banco ocupado: a tela volta mesmo assim, dizendo que a marca não ficou
        return _script(s, "Não consegui guardar a marca agora. Tente de novo.", manter=True)
    return _script(s, manter=True)


def abrir():
    return _linguagens()


def agir(acao, dados, campos):
    if acao == "lista":
        return _lista(_linguagem(dados.get("l")))
    if acao == "ver":
        return _script(bs.script(dados.get("id")))
    if acao == "estudei":
        return _estudei(dados)
    return _linguagens()
