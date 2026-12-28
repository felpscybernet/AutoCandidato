"""Celular: Candidaturas. O funil da busca (enviadas, respostas, entrevistas, ofertas) e a lista das mais recentes, filtrada por situação ou por texto. Ao tocar
numa candidatura dá para ver os dados dela e mudar a situação (por exemplo, para Entrevista depois de uma ligação). O contato aparece mascarado."""
import modules.candidaturas as cand_db
import modules.celular_telas as t

ID = "candidaturas"
TITULO = "📨 Candidaturas"
RESUMO = "O funil da sua busca e as candidaturas mais recentes: veja a situação de cada uma e mude para Respondeu, Entrevista, Oferta ou Recusado."
MAX_NA_TELA = 30
MAX_BUSCA = 60
MUDANCAS = (cand_db.RESPONDEU, cand_db.ENTREVISTA, cand_db.OFERTA, cand_db.RECUSADO)  # As que fazem sentido depois de falar com a empresa


def _situacao(valor):
    if valor in (None, ""):
        return ""
    if valor not in cand_db.STATUS:
        raise ValueError("essa situação não existe")
    return valor


def _contato(destinatario):
    """O contato sem mostrar inteiro: a***@empresa.com.br ou WhatsApp final 1234."""
    d = (destinatario or "").strip()
    if d.startswith(cand_db.PREFIXO_WHATSAPP):
        numero = d[len(cand_db.PREFIXO_WHATSAPP):]
        return f"WhatsApp final {numero[-4:]}" if len(numero) >= 4 else "WhatsApp"
    usuario, _, dominio = d.partition("@")
    return f"{usuario[:1]}***@{dominio}" if dominio else "contato escondido"


def _titulo(c):
    return " — ".join(x for x in (c["empresa"], c["vaga"]) if x) or "Sem empresa e sem vaga anotadas"


def _lista(situacao, busca):
    f = cand_db.resumo_funil()
    achadas = cand_db.listar(situacao or None, busca)
    resumo = (f"{f['total']} candidaturas · {f['responderam']} respostas ({f['taxa_resposta']}%) · {f['entrevistas']} entrevistas · {f['ofertas']} ofertas · "
              f"{f['aguardando']} aguardando")
    seletor = t.opcoes(*[t.opcao(("✔ " if s == situacao else "") + (s or "Todas"), "lista", sit=s) for s in ("", *cand_db.STATUS)], em_linha=True)
    nota = f"{len(achadas)} encontrada(s)" + (f" (mostro as {MAX_NA_TELA} mais recentes)" if len(achadas) > MAX_NA_TELA else "") + "."
    itens = [t.opcao(_titulo(c), "ver", f"{c['status']} · {str(c['criado_em'] or '')[:16]}", id=c["id"], sit=situacao) for c in achadas[:MAX_NA_TELA]]
    return t.tela(TITULO, t.texto(resumo), t.campo("busca", "Procurar por empresa, vaga ou assunto", busca), t.botao("🔎 Procurar", "lista", sit=situacao), seletor,
                  t.texto(nota), t.opcoes(*itens), manter=True)


def _candidatura(id_da_candidatura):
    c = cand_db.obter(t.inteiro(id_da_candidatura, 1, 10 ** 9, "candidatura"))
    if c is None:
        raise ValueError("essa candidatura não existe")
    return c


def _detalhe(c, situacao, aviso=None):
    muda = t.opcoes(*[t.opcao(f"→ {s}", "mudar", id=c["id"], sit=situacao, para=s) for s in MUDANCAS if s != c["status"]], em_linha=True)
    dados = [f"Situação: {c['status']}", f"Enviada em: {str(c['criado_em'] or '')[:16]}", f"Contato: {_contato(c['destinatario'])}"]
    if c.get("assunto"):
        dados.append(f"Assunto: {c['assunto']}")
    return t.tela(TITULO, *([t.aviso(aviso)] if aviso else []), t.botao("← Candidaturas", "lista", sit=situacao), t.secao(_titulo(c)), *[t.texto(d) for d in dados],
                  t.secao("Mudar a situação"), muda, t.texto("A mudança fica anotada na linha do tempo da candidatura, no PC."))


def abrir():
    return _lista("", "")


def agir(acao, dados, campos):
    situacao = _situacao(dados.get("sit"))
    if acao == "ver":
        return _detalhe(_candidatura(dados.get("id")), situacao)
    if acao == "mudar":
        c = _candidatura(dados.get("id"))
        if dados.get("para") not in MUDANCAS:
            raise ValueError("essa situação não existe")
        cand_db.alterar_status(c["id"], dados["para"], descricao="pelo celular")
        return _detalhe(_candidatura(c["id"]), situacao, f"✔ Agora está como {dados['para']}.")
    return _lista(situacao, (dados["q"] if isinstance(dados.get("q"), str) else campos.get("busca", ""))[:MAX_BUSCA].strip())
