"""Celular: Feirões e comparecimentos. As vagas em que você precisa ir pessoalmente (feirão, entrega de currículo), juntas por empresa e dia, com onde e a que horas,
e um link do Google Maps para chegar (o mapa usa o lugar em que o celular está; o app não manda o seu endereço). Na véspera o app também avisa no celular."""
import re

import modules.celular_telas as t
import modules.lote_presencial as lote_presencial
import modules.vagas_whatsapp as vagas

ID = "comparecer"
TITULO = "📍 Feirões e comparecimentos"
RESUMO = "As vagas para ir pessoalmente, por dia, com onde e a que horas, e o link do mapa para chegar."
MAX_IDAS = 15
_DIA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _quando(dia):
    dia = str(dia or "")
    return f"{dia[8:10]}/{dia[5:7]}" if _DIA.match(dia) else "Sem data"


def _tela():
    idas = vagas.comparecimentos()
    if not idas:
        return t.tela(TITULO, t.texto("Nenhuma vaga para ir pessoalmente agora. Quando o app ler uma, ela aparece aqui e você recebe um aviso na véspera."),
                      t.botao("🔄 Atualizar", "abrir"))
    blocos = [t.texto("Leve currículo impresso e documento com foto. Depois de ir, marque a vaga como feita em O que fazer hoje."),
              t.texto(f"{len(idas)} ida(s)" + (f" (mostro as {MAX_IDAS} mais próximas)." if len(idas) > MAX_IDAS else "."))]
    for ida in idas[:MAX_IDAS]:
        blocos += [t.secao(f"{_quando(ida['dia'])} — {ida['empresa']}"),
                   t.texto("\n".join(p for p in (", ".join(ida["cargos"]), f"Onde: {ida['onde']}" if ida["onde"] else "", f"Horário: {ida['horario']}" if ida["horario"] else "") if p))]
        mapa = lote_presencial.rota("", [{"endereco": ida["onde"]}]) if ida["onde"] else ""
        if mapa and len(mapa) <= t.MAX_LINK:  # Um link cortado levaria para o lugar errado: sem o link é melhor
            blocos.append(t.link("🗺 Como chegar", mapa))
    return t.tela(TITULO, *blocos, t.botao("🔄 Atualizar", "abrir"))


def abrir():
    return _tela()


def agir(acao, dados, campos):
    return _tela()
