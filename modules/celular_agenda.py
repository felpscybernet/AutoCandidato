"""Celular: Agenda de entrevistas. As próximas entrevistas (marcadas ou a confirmar) com dia, hora, quanto falta, local e estado, e as que já passaram sem você
confirmar. Ao tocar numa, você vê os detalhes, um roteiro fixo do que conferir e os botões Já fiz, Cancelada e Voltar para agendada, cada um com um segundo toque.
Daqui também se abrem os treinos de entrevista do app. Nada é enviado ao recrutador: só muda a anotação da entrevista no app."""
import re
import threading
from datetime import datetime, timedelta

import modules.agenda as agenda
import modules.candidaturas as cand_db
import modules.celular_candidaturas as celular_candidaturas
import modules.celular_telas as t
import modules.diagnostico as diagnostico
import modules.respostas_rapidas as rapidas
from modules.utils import linha_unica, remover_acentos

ID = "agenda"
TITULO = "🕒 Agenda de entrevistas"
RESUMO = ("Suas próximas entrevistas com dia, hora, local e quanto falta, o que conferir antes de cada uma e os botões Já fiz, Cancelada e Voltar para agendada, "
          "cada um com um segundo toque. Nada é enviado ao recrutador.")
MAX_POR_LISTA = 12  # shortcut: só 12 por lista (a tela do celular cabe 80 blocos); o resto fica no PC. Paginar se isso incomodar
MAX_OBSERVACOES = 1500
MAX_LOCAL_NA_LISTA = 50
ESTADOS = (cand_db.ENTREVISTA_A_CONFIRMAR, cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_REALIZADA, cand_db.ENTREVISTA_CANCELADA)
MUDANCAS = (cand_db.ENTREVISTA_REALIZADA, cand_db.ENTREVISTA_CANCELADA, cand_db.ENTREVISTA_AGENDADA)  # Para onde o celular pode mandar uma entrevista
DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
# (id da função do celular, botão): treinos que servem para entrevista de TI
PREPARACAO = (("pitch", "🎙 Ensaiar o “fale sobre você” de 1 minuto"), ("explique", "🗣 Explicar um conceito de TI em 20 segundos"),
              ("treino", "🧠 Treino técnico: perguntas e respostas"), ("cenarios", "🎧 Cenários de suporte"), ("ingles", "🌐 Inglês para TI: perguntas de entrevista"),
              ("simulado", "🏁 Simulado de prova técnica"), ("pretensao", "🏷 Pretensão salarial e contraproposta"), ("decifrador", "🕵 Decifrar a vaga"))
AVISO_PASSOU = ("O horário passou: se você não confirmou, peça para remarcar no PC ou em 📬 Pendências. "
                "Se a entrevista aconteceu, toque em Já fiz; se não vai mais acontecer, em Cancelada.")
AVISO_PASSOU_MARCADA = "O horário passou: toque em Já fiz se a entrevista aconteceu ou em Cancelada se não aconteceu."
SUMIU = "Essa entrevista não existe mais (a candidatura foi apagada?): nada mudou."
SO_FEITA_OU_CANCELADA = "Essa entrevista já passou: marque Já fiz ou Cancelada (como no PC). Nada mudou."
_ROTULOS = {cand_db.ENTREVISTA_REALIZADA: "✔ Já fiz", cand_db.ENTREVISTA_CANCELADA: "✘ Cancelada", cand_db.ENTREVISTA_AGENDADA: "↩ Voltar para agendada"}
_EFEITOS = {cand_db.ENTREVISTA_REALIZADA: "Ela sai da lista das próximas e deixa de ser lembrada.",
            cand_db.ENTREVISTA_CANCELADA: "Ela sai da lista das próximas e os lembretes dela param.",
            cand_db.ENTREVISTA_AGENDADA: ("Ela vai para a lista das próximas como agendada. Não avisa o recrutador (responda em 📬 Pendências ou pelo PC) e não cria o evento "
                                          "na agenda do celular (isso é o Salvar entrevista, no PC).")}
# Roteiro geral do app, escrito para qualquer entrevista (não vem do anúncio nem do recrutador)
_ROTEIROS = {"presencial": ("Leve documento com foto e o currículo impresso.", "Veja a rota antes e saia com folga: chegue 10 minutos antes."),
             "online": ("Abra o link da reunião e teste 10 minutos antes.", "Câmera, microfone e internet funcionando, com o aparelho carregado."),
             "telefone": ("Fique num lugar silencioso, com sinal bom e bateria carregada.", "Deixe o currículo e a vaga abertos à sua frente.")}
_SEM_MODALIDADE = "Confirme com o recrutador se é presencial, online ou por telefone."
_REVISAR = "Revise a vaga e ensaie o seu “fale sobre você” de 1 minuto (botão 🎓 Preparar-me)."
_NOTA_ROTEIRO = "(Roteiro geral do app, igual para toda entrevista: confira também o que o recrutador pediu.)"
_LINK = re.compile(r"https?://\S+")
_trava = threading.Lock()  # Um toque que muda o estado de cada vez: dois toques seguidos não passam juntos pela conferência


def _agora():
    return datetime.now()


# --- Peças ---
def _quando(momento):
    return f"{DIAS[momento.weekday()]} {momento:%d/%m} às {momento:%H:%M}"


def _falta(momento, agora):
    """'daqui a 2 dias', 'amanhã', 'hoje, daqui a 3 h 20 min' ou, se já passou, 'passou há 2 dias'."""
    if momento < agora:
        dias = (agora.date() - momento.date()).days
        return f"passou há {dias} dias" if dias >= 2 else "passou ontem" if dias == 1 else "passou hoje"
    dias = (momento.date() - agora.date()).days
    if dias >= 1:
        return f"daqui a {dias} dias" if dias >= 2 else "amanhã"
    horas, minutos = divmod(max(int((momento - agora).total_seconds() // 60), 1), 60)
    return "hoje, daqui a " + " ".join(p for p in (f"{horas} h" if horas else "", f"{minutos} min" if minutos else "") if p)


def _id(dados):
    return t.inteiro(dados.get("id"), 1, 10 ** 9, "entrevista")


def _escolha(dados, chave, validos):
    """O estado que veio do botão, só se for um dos permitidos (tudo que vem do celular é entrada não confiável)."""
    if dados.get(chave) not in validos:
        raise ValueError("estado da entrevista inválido")
    return dados[chave]


def _achar(entrevista_id):
    return next((e for e in cand_db.entrevistas_listar() if e["id"] == entrevista_id), None)


def _agendada_no_passado(e, novo):
    """Marcar como agendada uma entrevista que já passou a faria sumir das listas (como no PC, ela só pode ser Já fiz ou Cancelada)."""
    momento = rapidas.momento_da(e)
    return novo == cand_db.ENTREVISTA_AGENDADA and bool(momento and momento < _agora())


def _mais(total):
    return t.texto(f"E mais {total - MAX_POR_LISTA}: veja todas no PC.") if total > MAX_POR_LISTA else None


def _link(local):
    achado = _LINK.search(local or "")
    url = achado.group(0).rstrip(".,;:!?)") if achado else ""
    return url if 0 < len(url) <= t.MAX_LINK else ""  # Um link cortado levaria para o lugar errado: sem o link é melhor


def _roteiro(modalidade):
    chave = remover_acentos(modalidade or "").strip().lower()
    itens = next((v for k, v in _ROTEIROS.items() if chave.startswith(k)), (_SEM_MODALIDADE,))
    return "\n".join([*(f"• {i}" for i in (*itens, _REVISAR)), _NOTA_ROTEIRO])


def _item(e, agora):
    momento = rapidas.momento_da(e)
    local = linha_unica(e["local"])
    partes = (_falta(momento, agora) if momento else "sem data válida", e["modalidade"], local[:MAX_LOCAL_NA_LISTA] + ("…" if len(local) > MAX_LOCAL_NA_LISTA else ""), e["status"])
    return t.opcao(f"{_quando(momento) if momento else '?'} · {celular_candidaturas._titulo(e)}", "ver", " · ".join(p for p in partes if p), id=e["id"])


def _que_passaram(agora):
    """As 'A confirmar' cujo horário passou há poucos dias: as mesmas que o PC manda remarcar (a última da candidatura, sem outra marcada depois)."""
    desde = agora - timedelta(days=rapidas.DIAS_PARA_REMARCAR)
    achadas = []
    for e in cand_db.entrevistas_desde(desde):
        momento = rapidas.momento_da(e)
        if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR and momento and momento < agora:
            ultima = rapidas.entrevista_que_passou({"id": e["candidatura_id"]}, agora)
            if ultima and ultima["id"] == e["id"]:
                achadas.append(e)
    return achadas


# --- A lista ---
def _lista(aviso=None):
    agora = _agora()
    proximas = cand_db.proximas_entrevistas(agora, limite=1000)
    passaram = _que_passaram(agora)
    blocos = [aviso]
    if proximas or passaram:
        blocos.append(t.texto(f"{len(proximas)} entrevista(s) pela frente" + (f" e {len(passaram)} com o horário já passado e ainda a confirmar" if passaram else "") + "."))
    else:
        blocos.append(t.texto("Nenhuma entrevista pela frente por enquanto. Quando o app ler no e-mail ou no WhatsApp um convite com dia e hora, ele aparece aqui para você confirmar. 🙂"))
    if proximas:
        blocos += [t.secao(f"📅 Próximas ({len(proximas)})"), t.opcoes(*[_item(e, agora) for e in proximas[:MAX_POR_LISTA]]), _mais(len(proximas))]
    if passaram:
        blocos += [t.secao(f"⏰ O horário passou ({len(passaram)})"), t.aviso(AVISO_PASSOU, False), t.opcoes(*[_item(e, agora) for e in passaram[:MAX_POR_LISTA]]),
                   _mais(len(passaram))]
    return t.tela(TITULO, *blocos, t.botao("🎓 Preparar-me", "preparar"), t.botao("🔄 Atualizar", "abrir"))


# --- Uma entrevista ---
def _detalhe(e, aviso=None):
    agora, momento = _agora(), rapidas.momento_da(e)
    aberta = e["status"] in (cand_db.ENTREVISTA_A_CONFIRMAR, cand_db.ENTREVISTA_AGENDADA)
    passou = bool(momento and momento < agora)
    local, obs = linha_unica(e["local"]), (e["observacoes"] or "").strip()
    visivel = diagnostico.mascarar(obs[:MAX_OBSERVACOES])
    blocos = [aviso, t.botao("← Agenda", "abrir"), t.secao(celular_candidaturas._titulo(e)),
              t.texto(f"{_quando(momento)} ({_falta(momento, agora)})" if momento else "Esta entrevista está sem data válida: acerte no PC."),
              t.texto(f"Estado: {e['status']}\nModalidade: {e['modalidade'] or 'não informada'}\nLocal: {local or 'não informado'}\n"
                      f"Contato: {celular_candidaturas._contato(e['destinatario'])}")]
    if _link(local):
        blocos.append(t.link("🔗 Abrir o link da reunião", _link(local)))
    if obs:
        blocos += [t.secao("Observações"), t.texto(visivel + ("…\n(texto cortado: leia inteiro no PC)" if len(obs) > MAX_OBSERVACOES else "")
                                                   + ("\n(telefone e e-mail escondidos: veja no PC)" if visivel != obs[:MAX_OBSERVACOES] else ""))]
    if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR and not passou:
        blocos.append(t.aviso("O app leu a data e a hora na resposta do recrutador, mas você ainda não confirmou: confira o dia, a hora, o local e a modalidade com ele.", False))
    if aberta and passou:
        blocos.append(t.aviso(AVISO_PASSOU if e["status"] == cand_db.ENTREVISTA_A_CONFIRMAR else AVISO_PASSOU_MARCADA, False))
    elif aberta and momento:
        blocos += [*[t.aviso(a, False) for a in agenda.avisos_de_choque(e)], t.secao("✅ O que conferir antes"), t.texto(_roteiro(e["modalidade"]))]
    blocos.append(t.secao("Mudar o estado"))
    for novo in MUDANCAS:
        if novo != e["status"] and not _agendada_no_passado(e, novo):
            rotulo = "✔ Confirmada: marcar como agendada" if (novo, e["status"]) == (cand_db.ENTREVISTA_AGENDADA, cand_db.ENTREVISTA_A_CONFIRMAR) else _ROTULOS[novo]
            blocos.append(t.botao(rotulo, "pedir_estado", id=e["id"], para=novo))
    return t.tela(TITULO, *blocos, t.botao("🎓 Preparar-me", "preparar", id=e["id"]))


def _ver(dados):
    e = _achar(_id(dados))
    return _detalhe(e) if e else _lista(t.aviso(SUMIU, False))


def _conferir(dados):
    """1º toque num botão de estado: mostra o que vai mudar. Nada muda aqui."""
    entrevista_id, novo = _id(dados), _escolha(dados, "para", MUDANCAS)
    e = _achar(entrevista_id)
    if e is None:
        return _lista(t.aviso(SUMIU, False))
    if e["status"] == novo:
        return _detalhe(e, t.aviso(f"Essa entrevista já está como “{novo}”: nada mudou.", False))
    if _agendada_no_passado(e, novo):
        return _detalhe(e, t.aviso(SO_FEITA_OU_CANCELADA, False))
    momento = rapidas.momento_da(e)
    return t.tela(TITULO, t.secao("Confirme a mudança"), t.texto("Nada mudou ainda: só o toque em “Sim, marcar” muda."),
                  t.texto(f"{celular_candidaturas._titulo(e)}\n{_quando(momento) if momento else 'sem data válida'}\nDe “{e['status']}” para “{novo}”."),
                  t.texto(f"{_EFEITOS[novo]} O recrutador não recebe nada: só muda a anotação no app."),
                  t.botao(f"✔ Sim, marcar como {novo}", "mudar_estado", id=e["id"], para=novo, de=e["status"]), t.botao("← Voltar sem mudar", "ver", id=e["id"]))


def _mudar(dados):
    """2º toque, em “Sim, marcar”: muda o estado, uma vez só. O estado é conferido de novo aqui dentro, na trava: a página não trava o botão enquanto o PC responde."""
    entrevista_id, novo, antes = _id(dados), _escolha(dados, "para", MUDANCAS), _escolha(dados, "de", ESTADOS)
    with _trava:
        e = _achar(entrevista_id)
        if e is None:
            return _lista(t.aviso(SUMIU, False))
        if e["status"] == novo:
            return _detalhe(e, t.aviso(f"Essa entrevista já está como “{novo}”: nada mudou.", False))
        if e["status"] != antes:
            return _detalhe(e, t.aviso(f"O estado mudou depois que você conferiu (agora é “{e['status']}”): nada foi alterado. Confira e toque de novo.", False))
        if _agendada_no_passado(e, novo):  # O horário pode ter passado entre os dois toques
            return _detalhe(e, t.aviso(SO_FEITA_OU_CANCELADA, False))
        cand_db.alterar_status_entrevista(entrevista_id, novo)
    return _detalhe({**e, "status": novo}, t.aviso(f"✔ Marcada como “{novo}”."))


def _preparar(dados):
    voltar = t.botao("← Entrevista", "ver", id=_id(dados)) if "id" in dados else t.botao("← Agenda", "abrir")
    return t.tela(TITULO, voltar, t.secao("🎓 Preparar-me"),
                  t.texto("Treinos do app que servem para entrevista de TI. Cada botão abre a função no celular; para voltar à agenda, procure “Agenda de entrevistas” na lista de funções."),
                  *[t.botao(rotulo, "abrir", destino) for destino, rotulo in PREPARACAO])


def abrir():
    return _lista()


def agir(acao, dados, campos):
    if acao == "ver":
        return _ver(dados)
    if acao == "pedir_estado":
        return _conferir(dados)
    if acao == "mudar_estado":
        return _mudar(dados)
    if acao == "preparar":
        return _preparar(dados)
    return _lista()
