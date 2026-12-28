"""Celular: Pedir indicação. Vaga ou candidatura de uma empresa onde você conhece alguém vira um pedido com a mensagem pronta (você edita, copia e abre o LinkedIn), como em "O que fazer hoje"
no PC; e dá para procurar quem você conhece numa empresa qualquer antes de se candidatar. A sua rede fica só no seu PC e nunca vai para a IA."""
from datetime import datetime

import modules.candidaturas as cand_db
import modules.celular_telas as t
import modules.profile_manager as profile_mgr
import modules.rede_contatos as rede

ID = "indicacao"
TITULO = "🤝 Pedir indicação"
RESUMO = "Vagas de empresas onde você conhece alguém, com a mensagem pronta para pedir indicação, e a busca de quem você conhece numa empresa."
MAX_NA_TELA = 15
MAX_ID = 10 ** 9
LINKEDIN = "https://www.linkedin.com/messaging/"
SAIU_DA_LISTA = "Esse pedido não está mais na lista (já foi feito, a vaga passou ou o contato foi apagado)."


def _chave(contato_id, empresa):
    return f"indicacao:{contato_id}:{rede.chave_da_empresa(empresa)}"  # A mesma chave do "O que fazer hoje" do PC


def _sugestoes():
    """Os pedidos que o PC também mostra: sem os que você já dispensou ou adiou em "O que fazer hoje"."""
    ocultas = cand_db.acoes_ocultas(datetime.now())
    return [s for s in rede.sugestoes() if _chave(s["contato"]["id"], s["empresa"]) not in ocultas][:MAX_NA_TELA]


def _contexto(dados):
    """Quem, de qual empresa e para qual vaga, ou None se o pedido saiu da lista. Da lista de sugestões, vale o que o app guardou; da busca, o que você escreveu."""
    contato_id = t.inteiro(dados.get("c"), 1, MAX_ID, "contato")
    contato = cand_db.rede_obter(contato_id)
    if not contato:
        return None
    if dados.get("tipo") in ("candidatura", "vaga"):
        referencia = t.inteiro(dados.get("ref"), 0, MAX_ID, "referência")
        achada = next((s for s in _sugestoes() if s["contato"]["id"] == contato_id and s["tipo"] == dados["tipo"] and s["ref_id"] == referencia), None)
        if achada is None:
            return None
        return {"contato": contato, "empresa": achada["empresa"], "cargo": achada["cargo"] or "", "tipo": achada["tipo"], "ref_id": referencia,
                "chave": _chave(contato_id, achada["empresa"])}
    return {"contato": contato, "empresa": str(dados.get("e") or "").strip()[:80] or contato["empresa"], "cargo": str(dados.get("v") or "").strip()[:80], "tipo": "",
            "ref_id": None, "chave": None}


def _tela(aviso=None, ok=True, empresa="", vaga="", achados=None):
    total = cand_db.rede_total()
    blocos = [t.aviso(aviso, ok) if aviso else None,
              t.texto("Pedir indicação a quem trabalha na empresa é o jeito que mais abre portas. A sua rede fica só neste PC e nunca vai para a IA.")]
    if not total:
        blocos.append(t.texto("Você ainda não cadastrou ninguém. No PC, abra 🤝 Minha rede e indicações e importe as suas conexões do LinkedIn (o arquivo Connections.csv)."))
    elif achados is not None:
        blocos += [t.secao(f"Quem você conhece na {empresa}"),
                   t.opcoes(*[t.opcao(c["nome"], "pedido", c["cargo"] or "cargo não informado", c=c["id"], e=empresa[:80], v=vaga[:80]) for c in achados[:MAX_NA_TELA]])]
    else:
        sugestoes = _sugestoes()
        if sugestoes:
            blocos += [t.secao("Para pedir agora"),
                       t.opcoes(*[t.opcao(f"{s['contato']['nome']} ({s['empresa']})", "pedido", f"vaga de {s['cargo'] or 'vaga'}", c=s["contato"]["id"], tipo=s["tipo"], ref=s["ref_id"])
                                  for s in sugestoes])]
        else:
            blocos.append(t.texto(f"Nenhuma vaga ou candidatura dos últimos {rede.DIAS_DA_VAGA} dias em empresa onde você conhece alguém (ou você já pediu a essas pessoas nos últimos "
                                  f"{rede.DIAS_SEM_REPETIR} dias). Você tem {total} contato(s) na sua rede."))
    if total:
        blocos += [t.secao("🔎 Quem eu conheço numa empresa?"), t.campo("empresa", "Empresa da vaga", empresa), t.campo("vaga", "Vaga (opcional)", vaga),
                   t.botao("🔎 Procurar na minha rede", "procurar")]
    return t.tela(TITULO, *blocos, manter=bool(aviso or achados is not None))


def _procurar(campos):
    empresa, vaga = (campos.get("empresa") or "").strip()[:80], (campos.get("vaga") or "").strip()[:80]
    if len(rede.chave_da_empresa(empresa)) < 2:
        return _tela("Escreva o nome da empresa.", False, empresa, vaga)
    achados = rede.quem_conheco(empresa)
    if not achados:
        return _tela(f"Ninguém da sua rede aparece em “{empresa}”. Se a empresa tem outro nome no LinkedIn, cadastre um apelido no PC.", False, empresa, vaga)
    return _tela(empresa=empresa, vaga=vaga, achados=achados)


def _pedido(dados):
    contexto = _contexto(dados)
    if contexto is None:
        return _tela(SAIU_DA_LISTA, False)
    contato, primeiro = contexto["contato"], (profile_mgr.get_active_profile_data("seu_primeiro_nome") or "").strip()
    endereco = (contato["url"] or "").strip()
    endereco = endereco if endereco.lower().startswith(("http://", "https://")) and " " not in endereco and len(endereco) <= t.MAX_LINK else LINKEDIN
    ja_pediu = not rede.pode_pedir(contato["id"])
    quem = {chave: dados[chave] for chave in ("c", "tipo", "ref", "e", "v") if chave in dados}  # Só estas chaves voltam nos botões
    return t.tela(TITULO, t.secao(f"Pedir indicação a {contato['nome']}"),
                  t.aviso(f"Você já pediu a {contato['nome']} nos últimos {rede.DIAS_SEM_REPETIR} dias. Espere um pouco para não incomodar.", False) if ja_pediu else None,
                  t.texto(f"{contato['nome']} ({contato['cargo'] or 'cargo não informado'}) trabalha na {contato['empresa']}. {rede.DICA_DA_GUPY}"),
                  t.campo("mensagem", "Mensagem (você pode editar)", rede.mensagem_de_pedido(contato, contexto["empresa"], contexto["cargo"], primeiro), 8),
                  t.copiar("📋 Copiar a mensagem", campo="mensagem"), t.link("💼 Abrir o LinkedIn", endereco),
                  t.botao("✔ Já pedi", "ja_pedi", **quem), t.botao("Não quero pedir", "nao_quero", **quem) if contexto["chave"] else None, t.botao("← Voltar", "abrir"))


def _ja_pedi(dados):
    contexto = _contexto(dados)
    if contexto is None:
        return _tela(SAIU_DA_LISTA, False)
    contato = contexto["contato"]
    if not rede.pode_pedir(contato["id"]):  # Segundo toque sem querer: não grava o pedido duas vezes
        return _tela(f"Você já pediu a {contato['nome']} nos últimos {rede.DIAS_SEM_REPETIR} dias.", False)
    rede.registrar_pedido(contato["id"], contexto["empresa"], contexto["cargo"], contexto["tipo"], contexto["ref_id"])
    return _tela(f"Pedido a {contato['nome']} registrado. O app não sugere pedir a essa pessoa de novo por {rede.DIAS_SEM_REPETIR} dias.")


def _nao_quero(dados):
    contexto = _contexto(dados)
    if contexto is None or not contexto["chave"]:
        return _tela(SAIU_DA_LISTA, False)
    cand_db.marcar_acao(contexto["chave"])
    return _tela(f"Certo: não vou sugerir pedir a {contexto['contato']['nome']} por essa vaga.")


def abrir():
    return _tela()


def agir(acao, dados, campos):
    if acao == "procurar":
        return _procurar(campos)
    if acao == "pedido":
        return _pedido(dados)
    if acao == "ja_pedi":
        return _ja_pedi(dados)
    if acao == "nao_quero":
        return _nao_quero(dados)
    return _tela()
