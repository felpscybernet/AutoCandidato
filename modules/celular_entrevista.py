"""Celular: Treinar entrevista. Escolha uma candidatura e treine as perguntas dela, uma por vez: escreva a resposta (ou fale pelo microfone do teclado do celular) e o PC avalia,
com a IA se ela estiver configurada (nota, o que ficou bom, o que melhorar e uma versão melhor só com o que está no seu currículo) ou com o checklist simples. A voz do Windows
e o microfone do PC ficam só na janela do PC."""
from .utils import print_log
import modules.candidaturas as cand_db
import modules.celular_telas as t
import modules.entrevistas as entrevistas

ID = "entrevista"
TITULO = "🎤 Treinar entrevista"
RESUMO = "Treine as perguntas de uma vaga: responda por escrito ou falando pelo teclado do celular e receba a nota, o que melhorar e uma versão melhor da resposta."
MAX_NA_TELA = 30
MAX_BUSCA = 60


def _titulo(c):
    return " — ".join(x for x in (c["empresa"], c["vaga"]) if x) or "Sem empresa e sem vaga anotadas"


def _curriculo(c):
    """O texto do currículo desta candidatura (o do perfil e da categoria dela), como no treino do PC. Qualquer problema: sem currículo, e a avaliação usa só a resposta."""
    try:
        import modules.categorias_vaga as categorias
        import modules.config_manager as config_mgr
        import modules.curriculo_ia as curriculo_ia
        import modules.email_manager as email_mgr
        dados = email_mgr.dados_perfil_por_remetente(c.get("remetente"), c.get("perfil")) or email_mgr._dados_perfil_ativo()
        return curriculo_ia.obter_texto_curriculo(categorias.curriculo(c.get("categoria"), config_mgr.get_config(), dados.get("curriculo_path"))) or ""
    except Exception:
        return ""


def _vagas(busca=""):
    achadas = sorted(cand_db.listar(None, busca), key=lambda c: c["status"] != cand_db.ENTREVISTA)  # Estável: as com entrevista primeiro, o resto na ordem de antes
    itens = [t.opcao(("🎯 " if c["status"] == cand_db.ENTREVISTA else "") + _titulo(c), "treinar", f"{c['status']} · {str(c['criado_em'] or '')[:10]}", id=c["id"])
             for c in achadas[:MAX_NA_TELA]]
    nota = (f"{len(achadas)} encontrada(s)" + (f" (mostro as {MAX_NA_TELA} primeiras; as com entrevista vêm antes)" if len(achadas) > MAX_NA_TELA else "") + "."
            if achadas else "Nenhuma candidatura com isso. O treino usa as perguntas de uma candidatura: envie um currículo ou cadastre uma vaga primeiro.")
    return t.tela(TITULO, t.texto("Escolha a vaga para treinar. As perguntas vêm do roteiro salvo em Preparar entrevista; sem roteiro, são as perguntas comuns e as do tipo da vaga. "
                                  "Para treinar falando, use o microfone do teclado do celular."),
                  t.campo("busca", "Procurar por empresa, vaga ou assunto", busca), t.botao("🔎 Procurar", "vagas"), t.texto(nota), t.opcoes(*itens), manter=True)


def _pergunta(c, n, resposta="", dica=False, avaliacao=None, aviso=None):
    perguntas = entrevistas.perguntas_para_treinar(c)
    n %= len(perguntas)
    texto, ajuda = perguntas[n]
    dados = {"id": c["id"], "n": n}
    blocos = [t.aviso(*aviso) if aviso else None, t.botao("← Outras vagas", "vagas"), t.texto(f"{_titulo(c)}\nPergunta {n + 1} de {len(perguntas)} · responda como se estivesse na entrevista"),
              t.secao(texto), t.texto(f"💡 {ajuda}") if dica else None,
              t.campo("resposta", "Sua resposta (dá para falar pelo microfone do teclado)", resposta, linhas=8), t.botao("✅ Avaliar a minha resposta", "avaliar", **dados)]
    if avaliacao:
        blocos += [t.secao("📝 Avaliação"), t.texto(avaliacao)]
    blocos.append(t.opcoes(*([] if dica else [t.opcao("💡 Ver a dica", "dica", **dados)]), t.opcao("⏭ Próxima pergunta", "proxima", **dados), em_linha=True))
    return t.tela(TITULO, *blocos, manter=True)


def abrir():
    return _vagas()


def agir(acao, dados, campos):
    if acao not in ("treinar", "dica", "proxima", "avaliar"):
        return _vagas(campos.get("busca", "")[:MAX_BUSCA].strip())
    c = cand_db.obter(t.inteiro(dados.get("id"), 1, 10 ** 9, "candidatura"))
    if c is None:
        raise ValueError("essa candidatura não existe")
    n = t.inteiro(dados.get("n", 0), 0, 10_000, "pergunta")
    resposta = campos.get("resposta", "")
    if acao == "treinar":
        return _pergunta(c, 0)
    if acao == "proxima":
        return _pergunta(c, n + 1)
    if acao == "dica":
        return _pergunta(c, n, resposta, dica=True)
    if not resposta.strip():
        return _pergunta(c, n, resposta, aviso=("Escreva a sua resposta antes de avaliar (pode ser um resumo do que você falaria).", False))
    perguntas = entrevistas.perguntas_para_treinar(c)
    try:
        avaliacao, _ = entrevistas.avaliar_resposta(c, perguntas[n % len(perguntas)][0], resposta, _curriculo(c))
    except Exception as erro:  # A IA falhou de um jeito que o treino não previu: a resposta digitada continua na tela
        print_log(f"Treinar entrevista (celular): não consegui avaliar ({erro.__class__.__name__}).")
        return _pergunta(c, n, resposta, aviso=("Não consegui avaliar agora. Tente de novo em alguns segundos.", False))
    return _pergunta(c, n, resposta, avaliacao=avaliacao)
