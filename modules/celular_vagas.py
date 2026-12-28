"""Celular: Vagas para revisar. As vagas que esperam o seu sim para receber o currículo, as mesmas (e na mesma ordem) da janela “Revisar vagas” do PC: veja o resumo
e o anúncio e mande o currículo, deixe para depois ou descarte. O currículo só vai no segundo toque, numa tela de confirmação, e sai pela agenda do app (horário
permitido, limites do dia e pausa geral). Os contatos (e-mail e WhatsApp, também dentro do anúncio) aparecem escondidos."""
import re
import threading

import modules.candidaturas as cand_db
import modules.celular_candidaturas as celular_candidaturas
import modules.celular_telas as t
import modules.checklist_envio as checklist
import modules.condicoes_vaga as condicoes_vaga
import modules.diagnostico as diagnostico
import modules.logistica_vaga as logistica
import modules.pausa_geral as pausa_geral
import modules.prazos_vaga as prazos
import modules.vagas_whatsapp as vagas
from modules.utils import linha_unica, normalizar_telefone, print_log

ID = "vagas"
TITULO = "📑 Vagas para revisar"
RESUMO = "As vagas que esperam o seu sim para revisar: veja o resumo e o anúncio e escolha aprovar e enviar o currículo (com confirmação), deixar para depois ou descartar."
MAX_NA_TELA = 12  # shortcut: só 12 vagas por tela (a tela do celular cabe 80 blocos); o resto aparece quando você resolver estas. Paginar se isso incomodar
MAX_ANUNCIO = 1500
JA_TRATADA = "Essa vaga já foi tratada (ou não existe mais): nada mudou."
_contato = celular_candidaturas._contato  # A mesma máscara das outras funções: a***@empresa.com.br ou WhatsApp final 1234
_trava = threading.Lock()  # Uma decisão de cada vez: dois toques seguidos não passam juntos pela conferência do estado
_DECISOES = {"depois": ("adiar_revisao", "⏳ Fica para depois: {}. Ela volta para esta lista amanhã."),
             "descartar": ("cancelar_envio", "🗑 Descartada: o currículo não vai para {}.")}  # Os nomes em vagas_whatsapp (resolvidos na hora de usar)


# --- Peças ---
def _sem_contato(texto, v):
    """O texto sem e-mail nem telefone: os de qualquer pessoa (como nas outras funções) e, em qualquer formato, o número desta vaga."""
    texto = diagnostico.mascarar(texto)
    if v["whatsapp"]:
        texto = texto.replace(v["whatsapp"], "[telefone]")  # Como está guardado: o aviso de “número inválido” da conferência cita o número
    # shortcut: só os telefones com DDD e o número desta vaga ficam escondidos; outro número sem DDD no anúncio aparece. Esconder todo número de 8 ou 9 dígitos se isso incomodar
    sem_ddd = (normalizar_telefone(v["whatsapp"]) or "")[2:]
    return re.sub(r"(?<!\d)" + r"[\s().-]{0,2}".join(sem_ddd) + r"(?!\d)", "[telefone]", texto) if sem_ddd else texto


def _limpo(texto, v, limite=200):
    """O texto numa linha só, sem contato e cortado em `limite` letras (com reticências)."""
    limpo = _sem_contato(linha_unica(texto), v)
    return limpo[:limite].rstrip() + "…" if len(limpo) > limite else limpo


def _titulo(v):
    return _limpo(" — ".join(x for x in (v["cargo"], v["empresa"]) if x), v, 100) or "Vaga sem título"


def _para_quem(v):
    return _contato(v["email"] or cand_db.PREFIXO_WHATSAPP + (v["whatsapp"] or ""))


def _fatos(v):
    """Tipo, nota, salário, prazo e deslocamento: os mesmos módulos que o resumo da janela do PC usa."""
    salario = condicoes_vaga.de_json(v["condicoes"]).get("salario") or condicoes_vaga.NAO_INFORMADO
    nota = "—" if v["compatibilidade"] is None else v["compatibilidade"]
    return [f"Tipo: {_limpo(v['categoria'], v) or 'não identificado'}", f"Nota: {nota}", f"Salário: {_limpo(salario, v)}", f"Prazo: {prazos.rotulo(v['prazo'], v['urgente'])}",
            f"Deslocamento: {logistica.rotulo(v)}"]


def _conferencia(v):
    """O que a conferência de envio do PC acharia (currículo, e-mail bloqueado...), sem contato inteiro; '' se está tudo certo."""
    try:
        achados = checklist.conferir("email" if v["email"] else "whatsapp", v, vagas._perfil_da_vaga(vagas._perfil_envio(), v), v["assunto_pedido"] or "", "Conferência da fila")
    except Exception as e:  # O resumo da vaga não pode deixar de abrir porque o perfil ou o currículo deram problema
        print_log(f"Celular: não consegui conferir a vaga {v['id']} ({e.__class__.__name__}).")
        return "não consegui conferir o perfil e o currículo agora: confira no PC antes de aprovar"
    return "; ".join(_limpo(texto, v) for _, texto in achados if "a mensagem" not in texto)  # Sem mensagem pronta, só vale o resto, como no PC


def _pausa():
    """O aviso da pausa geral (ou nada): o que for aprovado espera o fim dela."""
    fim = pausa_geral.ate()
    return t.aviso(f"A pausa geral está ligada até {fim:%d/%m às %H:%M}: o que você aprovar fica na agenda e só sai depois dela.", False) if fim else None


def _vaga(dados):
    return cand_db.obter_vaga_recebida(t.inteiro(dados.get("id"), 1, 10 ** 9, "id da vaga"))


def _espera(v):
    """A vaga ainda espera o seu sim? As mesmas condições da fila do PC (a vaga que ficou para depois continua esperando)."""
    return bool(v) and not v["candidatura_id"] and v["decisao"] in (vagas.AGUARDANDO, vagas.LIMITE, vagas.VIA_WHATSAPP) and bool(v["email"] or v["whatsapp"])


def _agendada(v):
    return bool(v) and v["decisao"] == vagas.AGENDADA and not v["candidatura_id"]


# --- Telas ---
def _item(v):
    por_que = _limpo(v["duvida"] or v["motivo"], v, 110)
    return t.opcao(_titulo(v), "ver", " · ".join(_fatos(v)) + (f" — {por_que}" if por_que else ""), id=v["id"])


def _lista(aviso=None, desfazer=None):
    """A fila de revisão, a mesma do PC. Com `desfazer` (id de uma vaga que acabou de ser aprovada), o botão ↩ Desfazer só aparece se ela ainda estiver na agenda."""
    fila = vagas.vagas_para_revisar()
    botao_desfazer = t.botao("↩ Desfazer", "desfazer", id=desfazer) if desfazer and _agendada(cand_db.obter_vaga_recebida(desfazer)) else None
    blocos = [aviso, botao_desfazer, _pausa(),
              t.texto(f"{len(fila)} vaga(s) esperando o seu sim. O currículo só vai depois do segundo toque, em “Sim, enviar o currículo”." if fila else "Nenhuma vaga esperando você 🎉")]
    if fila:
        blocos.append(t.opcoes(*[_item(v) for v in fila[:MAX_NA_TELA]]))
        if len(fila) > MAX_NA_TELA:
            blocos.append(t.texto(f"E mais {len(fila) - MAX_NA_TELA}: resolva estas e toque em 🔄 Atualizar."))
    return t.tela(TITULO, *blocos, t.botao("🔄 Atualizar", "abrir"))


def _anuncio(v, mostrar):
    """O botão que mostra o anúncio ou, depois do toque, o anúncio: só como texto (vem de fora), cortado e sem e-mail nem telefone."""
    if not mostrar:
        return [t.botao("📄 Ver anúncio", "anuncio", id=v["id"])]
    bruto = (v["texto"] or "").strip()
    escondido = _sem_contato(bruto, v)  # Esconde antes de cortar: um e-mail partido ao meio no corte não seria reconhecido
    limpo = re.sub(r"\n{3,}", "\n\n", escondido)
    notas = ("…\n(anúncio cortado: leia inteiro no PC)" if len(limpo) > MAX_ANUNCIO else "") + ("\n(telefone e e-mail escondidos: veja no PC)" if escondido != bruto else "")
    return [t.secao("Anúncio"), t.texto(limpo[:MAX_ANUNCIO] + notas if bruto else "(o app não guardou o texto desta vaga)")]


def _detalhe(v, anuncio=False):
    linhas = [f"Empresa: {_limpo(v['empresa'], v) or 'não informada'}", f"Contato: {_para_quem(v)}", *_fatos(v), f"Por que está aqui: {_limpo(v['duvida'] or v['motivo'], v, 500) or '—'}"]
    conferencia = _conferencia(v)
    return t.tela(TITULO, t.botao("← Vagas para revisar", "abrir"), t.secao(_titulo(v)), t.texto("\n".join(linhas)), t.texto(f"Conferência: {conferencia}") if conferencia else None,
                  *_anuncio(v, anuncio), t.botao("✔ Enviar o currículo", "enviar", id=v["id"]), t.botao("⏳ Depois", "depois", id=v["id"]), t.botao("✘ Descartar", "descartar", id=v["id"]),
                  manter=anuncio)  # Com o anúncio aberto, a página fica onde estava: ele aparece logo abaixo do botão que você tocou


def _confirmar(v):
    """1º toque em Enviar o currículo: mostra para quem vai. Nada é aprovado aqui."""
    via = "por e-mail" if v["email"] else "pelo WhatsApp"
    return t.tela(TITULO, t.secao("Confirme o envio do currículo"), t.texto("Nada foi enviado ainda: só o toque em “Sim, enviar o currículo” aprova."),
                  t.texto(f"Vaga: {_limpo(v['cargo'], v) or 'sem título'}\nEmpresa: {_limpo(v['empresa'], v) or 'não informada'}\nPara: {_para_quem(v)} ({via})"),
                  t.texto("O currículo entra na agenda do app e só sai no horário permitido, respeitando os limites do dia e a pausa geral."), _pausa(),
                  t.botao("✔ Sim, enviar o currículo", "confirmar", id=v["id"]), t.botao("← Voltar à vaga", "ver", id=v["id"]), t.botao("✘ Cancelar", "abrir"))


# --- Ações ---
def _ler(dados, acao):
    """Ver a vaga, o anúncio ou a confirmação: só mostra, não muda nada."""
    v = _vaga(dados)
    if not _espera(v):
        return _lista(t.aviso(JA_TRATADA, False))
    return _confirmar(v) if acao == "enviar" else _detalhe(v, anuncio=acao == "anuncio")


def _aprovar(dados):
    """2º toque, em Sim, enviar o currículo: põe a vaga na agenda uma vez só (a mesma função do PC e do Telegram). O estado é conferido dentro da trava."""
    with _trava:
        v = _vaga(dados)
        if _agendada(v):  # O toque duplo, ou a vaga já foi aprovada em outro lugar: não aprova de novo
            return _lista(t.aviso(f"✔ {_titulo(v)} já está na agenda: o currículo sai no horário permitido. Não aprovei de novo."), v["id"])
        if not _espera(v):
            return _lista(t.aviso(JA_TRATADA, False))
        if not vagas.aprovar_em_lote([v["id"]]):
            return _lista(t.aviso("Não consegui agendar essa vaga (ela mudou agora há pouco): nada foi enviado.", False))
    return _lista(t.aviso(f"✔ Agendada: {_titulo(v)}. O currículo sai no horário permitido, respeitando os limites do dia. Foi sem querer? Toque em ↩ Desfazer."), v["id"])


def _desfazer(dados):
    """Cancela o envio de uma vaga que ainda está na agenda; se ela já saiu (ou mudou de estado), não mexe em nada."""
    with _trava:
        v = _vaga(dados)
        if not _agendada(v):
            return _lista(t.aviso(f"Não mexi em nada: essa vaga já não está na agenda (agora está como “{v['decisao']}”). Se o currículo já saiu, veja em Candidaturas." if v else JA_TRATADA, False))
        vagas.cancelar_envio(v["id"])  # shortcut: entre conferir e cancelar passam alguns milissegundos em que a agenda do PC pode soltar a vaga. Trocar por um UPDATE que só vale se ainda estiver agendada, se isso acontecer
    return _lista(t.aviso(f"↩ Desfeito: o currículo não vai para {_titulo(v)}. A vaga ficou como “{vagas.CANCELADA}” e não volta para esta lista."))


def _decidir(dados, acao):
    """Depois ou Descartar, só se a vaga ainda espera o seu sim (conferido dentro da trava)."""
    funcao, aviso = _DECISOES[acao]
    with _trava:
        v = _vaga(dados)
        if not _espera(v):
            return _lista(t.aviso(JA_TRATADA, False))
        getattr(vagas, funcao)(v["id"])
    return _lista(t.aviso(aviso.format(_titulo(v))))


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao in ("ver", "anuncio", "enviar"):
        return _ler(dados, acao)
    if acao == "confirmar":
        return _aprovar(dados)
    if acao == "desfazer":
        return _desfazer(dados)
    if acao in _DECISOES:
        return _decidir(dados, acao)
    return _lista()
