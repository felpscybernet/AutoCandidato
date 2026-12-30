"""Celular: Maratona de inscrições. As tarefas de inscrição pelo link, uma a uma, das que vencem primeiro: abra o link, faça a inscrição no site e toque em Já fiz, Pular ou
Não deu. No fim, o resumo ("6 inscrições em 52 minutos") vai para o diário da busca, como na maratona do PC. O app nunca se inscreve por você."""
import threading
from datetime import datetime

from .utils import print_log
import modules.candidaturas as cand_db
import modules.celular_telas as t
import modules.diario_busca as diario
import modules.modo_inscricao as modo_inscricao
import modules.vagas_whatsapp as vagas

ID = "maratona"
TITULO = "🏃 Maratona de inscrições"
RESUMO = "As inscrições pelo link, uma a uma, das que vencem primeiro: abra o link, inscreva-se e marque Já fiz, Pular ou Não deu. No fim, o resumo vai para o diário da busca."
_maratona = {}  # shortcut: uma maratona por vez, só na memória do app (some quando ele fecha); o que você marca como feito já fica gravado no banco
_trava = threading.Lock()


def _url(link):
    """O link como o celular abre (com https:// se faltar); None se não houver ou se não couber na tela (cortado levaria para o lugar errado)."""
    link = (link or "").strip()
    url = link if link.lower().startswith(("http://", "https://")) else "https://" + link
    return url if link and len(url) <= t.MAX_LINK else None


def _inicio(aviso=None, ok=True):
    pendentes = len(modo_inscricao.fila_da_maratona())
    if not pendentes:
        return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None,
                      t.texto("Nenhuma tarefa de inscrição pelo link agora. As vagas com link aparecem aqui quando chegam."), t.botao("🔄 Atualizar", "abrir"))
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None,
                  t.texto(f"{pendentes} inscrição(ões) pelo link esperando, das que vencem primeiro. Em cada uma: abra o link, faça a inscrição no site e volte aqui. "
                          "Já fiz põe a vaga nas suas candidaturas; Pular e Não deu só passam para a próxima. O app nunca se inscreve por você."),
                  t.botao("🏁 Começar a maratona", "comecar"))


def _comecar():
    """Uma maratona nova com a fila de agora. Retorna False se não há nenhuma tarefa."""
    fila = [{"id": v["id"], "cargo": v.get("cargo") or "", "empresa": v.get("empresa") or "", "link": v.get("link") or "", "prazo_texto": v.get("prazo_texto") or ""}
            for v in modo_inscricao.fila_da_maratona()]
    _maratona.clear()
    if fila:
        _maratona.update(fila=fila, indice=0, feitas=0, puladas=0, nao_deu=0, inicio=datetime.now())
    return bool(fila)


def _atual(aviso=None, ok=True):
    m = _maratona
    vaga = m["fila"][m["indice"]]
    minutos = int((datetime.now() - m["inicio"]).total_seconds() // 60)
    quem = f"{m['indice'] + 1} de {len(m['fila'])}: {vaga['cargo'] or 'Vaga'}" + (f" — {vaga['empresa']}" if vaga["empresa"] else "")
    detalhes = "\n".join(p for p in (f"Site: {cand_db.dominio_do_link(vaga['link']) or 'sem link'}", f"Prazo: {vaga['prazo_texto']}" if vaga["prazo_texto"] else "") if p)
    url = _url(vaga["link"])
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None,
                  t.texto(f"⏱ {minutos} min · {m['feitas']} feita(s) · {m['puladas']} pulada(s) · {m['nao_deu']} não deu"), t.secao(quem), t.texto(detalhes),
                  t.link("🔗 Abrir a vaga", url) if url else None,
                  t.opcoes(t.opcao("✅ Já fiz", "fiz", id=vaga["id"]), t.opcao("⏭ Pular", "pular", id=vaga["id"]), t.opcao("✖ Não deu", "nao_deu", id=vaga["id"]), em_linha=True),
                  t.texto("Já fiz põe a vaga nas suas candidaturas. Pular e Não deu só passam para a próxima: a vaga volta na próxima maratona."),
                  t.botao("🏁 Encerrar a maratona", "encerrar"))


def _terminar(aviso=None, ok=True):
    """Fecha a maratona: o resumo vai para o diário (uma vez, e só se algo foi marcado, como no PC) e a tela mostra o resumo."""
    m = dict(_maratona)
    _maratona.clear()
    resumo = modo_inscricao.resumo_da_maratona(m["feitas"], m["puladas"], m["nao_deu"], m["inicio"])
    if m["feitas"] or m["puladas"] or m["nao_deu"]:
        try:
            diario.anotar(resumo)
        except Exception as erro:  # Banco travado: o resumo continua na tela
            print_log(f"Maratona (celular): não consegui anotar o resumo no diário ({erro.__class__.__name__}).")
            aviso, ok = "Não consegui anotar no diário agora, mas o resumo está aqui.", False
    return t.tela(TITULO, t.aviso(aviso, ok) if aviso else None, t.secao("Maratona concluída"), t.texto(resumo), t.botao("🏃 Nova maratona", "abrir"))


def abrir():
    with _trava:
        return _atual() if _maratona else _inicio()


def agir(acao, dados, campos):
    with _trava:
        if acao == "comecar":
            return _atual() if _comecar() else _inicio("Nenhuma tarefa de inscrição pelo link agora.", False)
        if not _maratona:  # Ainda não começou, já terminou ou o app foi fechado e aberto de novo
            return _inicio()
        if acao == "encerrar":
            return _terminar()
        if acao not in ("fiz", "pular", "nao_deu"):
            return _atual()
        vaga = _maratona["fila"][_maratona["indice"]]
        if dados.get("id") != vaga["id"]:  # Toque repetido ou de uma tela velha: não faz nada e mostra onde a maratona está
            return _atual()
        campo, aviso = {"fiz": "feitas", "pular": "puladas", "nao_deu": "nao_deu"}[acao], None
        if acao == "fiz":
            try:
                feito, detalhe = vagas.concluir_tarefa(vaga["id"])
            except Exception as erro:  # Banco travado: fica na mesma vaga para tentar de novo
                print_log(f"Maratona (celular): não consegui marcar a vaga {vaga['id']} ({erro.__class__.__name__}).")
                return _atual("Não consegui marcar agora. Tente de novo em alguns segundos.", False)
            if not feito:  # Já estava no funil ou sumiu: não conta como feita agora
                campo, aviso = "puladas", f"Não marquei: {detalhe}"
        _maratona[campo] += 1
        _maratona["indice"] += 1
        if _maratona["indice"] >= len(_maratona["fila"]):
            return _terminar(aviso, False)
        return _atual(aviso, False)
