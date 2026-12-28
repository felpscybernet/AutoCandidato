"""Celular: Post do dia. O rascunho de hoje (o mesmo da janela do PC) para ler, editar, copiar e abrir no X com o texto pronto: o X abre a caixa de postar preenchida
e quem toca em Postar é você. O app não posta por você daqui; no fim dá para marcar como publicado, agendado ou descartado, para a sequência de dias contar."""
from datetime import date

import modules.candidaturas as cand_db
import modules.celular_telas as t
import modules.post_linkedin as post_linkedin
import modules.post_redes as post_redes

ID = "post_do_dia"
TITULO = "✍ Post do dia"
RESUMO = "O rascunho de hoje para editar, copiar e abrir no X ou no LinkedIn com o texto pronto; você toca em Postar."
SITUACOES = (post_linkedin.PUBLICADO, post_linkedin.AGENDADO, post_linkedin.DESCARTADO)
MAX_TEXTO_DO_POST = 3000  # O LinkedIn aceita 3000 caracteres


def _hoje():
    return cand_db.post_do_dia(date.today().isoformat())


def _tela(post, aviso=None):
    dias = post_linkedin.sequencia()
    blocos = [aviso] if aviso else []
    blocos.append(t.texto(f"{dias} dia(s) seguidos postando." if dias else "Nenhum dia seguido ainda: publique o de hoje."))
    if not post:
        blocos += [t.texto("Ainda não há post de hoje. O app prepara o rascunho de manhã, com a IA ligada; no PC, abra o Post do dia e clique em Preparar o post de hoje."),
                   t.botao("🔄 Atualizar", "abrir")]
        return t.tela(TITULO, *blocos)
    texto = post["texto"] or ""
    achados = post_linkedin.avisos_do_texto(post, texto)
    blocos += [t.texto(f"{post['noticia_titulo']} ({post['fonte']})") if post.get("noticia_titulo") else t.texto("Sem notícia ligada."), t.texto(f"Situação: {post['status']}"),
               t.campo("texto", "Texto do post (você pode editar)", texto, 10), t.botao("💾 Salvar o que editei", "salvar", id=post["id"]),
               t.copiar("📋 Copiar o texto", campo="texto"), t.texto(f"{len(texto)} de {post_linkedin.LIMITE_DO_LINKEDIN} caracteres." + "".join(f"\nConfira: {a}" for a in achados))]
    no_x = post_redes.endereco_do_x(post_redes.texto_para_x(texto))
    if len(no_x) <= t.MAX_LINK:
        blocos += [t.texto("O link do X usa o texto salvo: salve antes, se você editou."), t.link("🐦 Abrir no X com o texto pronto", no_x)]
    else:
        blocos.append(t.texto("O texto ficou grande para o link do X: copie e cole no X."))
    blocos += [t.link("💼 Abrir o LinkedIn (cole o texto copiado)", "https://www.linkedin.com/feed/"), t.link("📘 Abrir o Facebook (cole o texto copiado)", post_redes.URL_DO_FACEBOOK),
               t.secao("Depois de postar"), t.opcoes(*[t.opcao(rotulo, "marcar", id=post["id"], sit=sit) for rotulo, sit in
                                                      (("✔ Já publiquei", post_linkedin.PUBLICADO), ("📅 Agendei no LinkedIn", post_linkedin.AGENDADO), ("🗑 Descartar", post_linkedin.DESCARTADO))])]
    return t.tela(TITULO, *blocos, manter=bool(aviso))


def _do_dia(dados):
    """O post de hoje, conferido: o celular só mexe no de hoje (nunca num número de post escolhido de fora)."""
    post = _hoje()
    if not post or post["id"] != t.inteiro(dados.get("id"), 1, 10 ** 9, "post"):
        raise ValueError("esse post não é o de hoje")
    return post


def abrir():
    return _tela(_hoje())


def agir(acao, dados, campos):
    if acao == "salvar":
        post = _do_dia(dados)
        texto = str(campos.get("texto", "")).strip()
        if not texto:
            return _tela(post, t.aviso("O texto não pode ficar vazio.", False))
        post_linkedin.salvar_texto(post["id"], texto[:MAX_TEXTO_DO_POST])
        return _tela(_hoje(), t.aviso("✔ Texto salvo."))
    if acao == "marcar":
        post = _do_dia(dados)
        if dados.get("sit") not in SITUACOES:
            raise ValueError("essa situação não existe")
        post_linkedin.marcar(post["id"], dados["sit"])
        return _tela(_hoje(), t.aviso(f"✔ Marcado como {dados['sit'].lower()}."))
    return _tela(_hoje())
