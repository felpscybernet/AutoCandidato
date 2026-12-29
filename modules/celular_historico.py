"""Celular: Histórico de envios. Os envios de currículo por e-mail, do mais novo para o mais antigo: o mesmo registro (o log de envios) da página Histórico do PC,
com filtro por período (Hoje, 7 dias, 30 dias, Tudo) e por texto. Ao tocar num envio: a data, o canal, se deu certo ou falhou (e por quê), o assunto e a candidatura
desse contato, com um botão para abri-la em Candidaturas (é lá que se muda a situação). Só leitura: nada aqui envia nem muda. O contato aparece sempre mascarado."""
from datetime import datetime, timedelta

import modules.candidaturas as cand_db
import modules.celular_candidaturas as celular_candidaturas
import modules.celular_painel as painel
import modules.celular_telas as t
import modules.email_manager as email_mgr
from modules.utils import LOG_COLUNAS, converter_data, ler_log_envios, remover_acentos

ID = "historico"
TITULO = "🕑 Histórico de envios"
RESUMO = ("Os envios de currículo por e-mail, do mais novo para o mais antigo (a página Histórico do PC): filtre por período e por texto, veja se cada um deu "
          "certo ou falhou e abra a candidatura. Só leitura.")
MAX_NA_TELA = 30  # shortcut: só os 30 mais recentes (a tela do celular cabe 80 blocos); para chegar nos mais antigos, filtre por período ou por texto. Paginar se isso incomodar
MAX_BUSCA = 60
MAX_POSICAO = 10 ** 7
SUCESSO = "Sucesso"  # O status que o log de envios grava quando o e-mail saiu
PERIODOS = (("hoje", "Hoje"), ("7", "7 dias"), ("30", "30 dias"), ("tudo", "Tudo"))
RODAPE = ("Só leitura: nada aqui envia nem muda. O contato aparece escondido. A lista completa e a exportação para o Excel estão na página Histórico do app, "
          "no PC; para mudar a situação de uma candidatura, abra-a em Candidaturas.")
_agora = datetime.now  # Os testes trocam por um relógio falso
_contato = celular_candidaturas._contato  # A mesma máscara das outras funções: a***@empresa.com.br


# --- O log de envios ---
def _campo(registro, nome):
    return str(registro.get(nome) or "").strip()  # Linha curta ou comprida demais no CSV: o que falta vira vazio


def _registros():
    """O log de envios por e-mail, do mais antigo ao mais novo: o mesmo arquivo que a página Histórico do PC lê."""
    return ler_log_envios(email_mgr._caminho_log())


def _desde(periodo, agora):
    """Quando o período começa ('Hoje' começa à meia-noite); None para Tudo."""
    if periodo == "tudo":
        return None
    if periodo == "hoje":
        return agora.replace(hour=0, minute=0, second=0, microsecond=0)
    return agora - timedelta(days=int(periodo))


def _contatos_com(busca):
    """Os contatos cuja candidatura tem o texto na empresa, na vaga ou no assunto: o log de envios não guarda a empresa nem a vaga. O banco ignora maiúscula, mas não acento."""
    try:
        return {c["destinatario"] for c in cand_db.listar(busca=busca)}
    except Exception:  # Banco ocupado: a busca fica só com o que o log tem
        return set()


def _achados(periodo, busca):
    """[(posição no log, registro)] do período e com o texto, do mais antigo ao mais novo. O texto vale para qualquer coluna do log, como no PC (sem diferença de acento
    ou maiúscula), e também para a empresa e a vaga da candidatura do contato."""
    desde, palavra = _desde(periodo, _agora()), remover_acentos(busca).lower()
    contatos = _contatos_com(busca) if palavra else set()
    achados = []
    for posicao, r in enumerate(_registros()):
        quando = converter_data(_campo(r, "data_hora"))
        if desde and not (quando and quando >= desde):
            continue  # Data que não dá para ler só aparece em Tudo
        if palavra and palavra not in remover_acentos(" ".join(_campo(r, c) for c in LOG_COLUNAS)).lower() and _campo(r, "destinatario").lower() not in contatos:
            continue
        achados.append((posicao, r))
    return achados


def _deu_certo(r):
    return _campo(r, "status") == SUCESSO


def _quando(r):
    data = converter_data(_campo(r, "data_hora"))
    return f"{data:%d/%m %H:%M}" if data else painel._limpa(_campo(r, "data_hora"))[:16]


def _assunto(r):
    return painel._limpa(_campo(r, "assunto")) or "(sem assunto)"


# --- A lista ---
def _item(posicao, r, periodo, busca):
    situacao = "✔ " if _deu_certo(r) else f"✘ {painel._limpa(_campo(r, 'status')) or 'Falha'} · "
    # A posição no log mais a data e hora identificam o envio: se o log mudar entre dois toques, a data não bate e o detalhe não abre outro envio
    return t.opcao(_assunto(r), "ver", f"{situacao}{_quando(r)} · {_contato(_campo(r, 'destinatario'))}", n=posicao, h=_campo(r, "data_hora"), p=periodo, q=busca)


def _lista(periodo, busca, aviso=None):
    def montar():
        achados = _achados(periodo, busca)
        if not achados:
            return [t.texto("Nenhum envio encontrado com esse período e esse texto." if periodo != "tudo" or busca else "Nenhum envio por e-mail registrado ainda.")]
        certos = [r for _, r in achados if _deu_certo(r)]
        contatos = len({_campo(r, "destinatario").lower() for r in certos})
        resumo = f"{len(achados)} envio(s): ✔ {len(certos)} com sucesso, ✘ {len(achados) - len(certos)} com falha, para {contatos} contato(s) diferente(s)."
        nota = f" Mostro os {MAX_NA_TELA} mais recentes." if len(achados) > MAX_NA_TELA else ""
        return [t.texto(resumo + nota), t.opcoes(*[_item(p, r, periodo, busca) for p, r in reversed(achados[-MAX_NA_TELA:])])]
    seletor = t.opcoes(*[t.opcao(("✔ " if codigo == periodo else "") + rotulo, "lista", p=codigo) for codigo, rotulo in PERIODOS], em_linha=True)
    return t.tela(TITULO, aviso, t.botao("🔄 Atualizar", "lista", p=periodo), seletor, t.campo("busca", "Procurar por empresa, vaga ou assunto", busca),
                  t.botao("🔎 Procurar", "lista", p=periodo), *painel._seguro("o histórico", montar), t.texto(RODAPE), manter=True)


# --- O detalhe ---
def _candidatura(contato):
    """A candidatura mais recente desse contato (o log de envios não guarda o número dela) e o botão que a abre em Candidaturas."""
    c = cand_db.ultima_para_destinatario(contato)
    if c is None:
        return [t.texto("Não achei a candidatura deste contato no app (o envio pode ser anterior ao controle de candidaturas).")]
    return [t.secao("📨 Candidatura mais recente deste contato"), t.texto(f"{painel._limpa(celular_candidaturas._titulo(c))}\nSituação: {c['status']}"),
            t.botao("📨 Abrir em Candidaturas", "ver", funcao=celular_candidaturas.ID, id=c["id"], sit="")]


def _detalhe(r, posicao, periodo, busca):
    contato, quando = _campo(r, "destinatario"), converter_data(_campo(r, "data_hora"))
    situacao = "✔ Sucesso" if _deu_certo(r) else f"✘ {painel._limpa(_campo(r, 'status')) or 'Falha'}"
    linhas = [f"Envio: {situacao}", f"Data: {quando:%d/%m/%Y às %H:%M}" if quando else f"Data: {_quando(r)}", f"Canal: {cand_db.canal_da_candidatura(contato)}",
              f"Contato: {_contato(contato)}"]
    linhas += [f"{rotulo}: {painel._limpa(_campo(r, coluna))}" for rotulo, coluna in (("Modelo", "modelo"), ("Perfil", "perfil"), ("Detalhe", "detalhe")) if _campo(r, coluna)]
    return t.tela(TITULO, t.botao("← Histórico", "lista", p=periodo, q=busca), t.secao(_assunto(r)), t.texto("\n".join(linhas)),
                  *painel._seguro("a candidatura", lambda: _candidatura(contato)), t.botao("🔄 Atualizar", "ver", n=posicao, h=_campo(r, "data_hora"), p=periodo, q=busca),
                  t.texto(RODAPE))


def _ver(dados, periodo, busca):
    posicao = t.inteiro(dados.get("n"), 0, MAX_POSICAO, "envio")
    marca = dados.get("h")
    if not isinstance(marca, str) or len(marca) > 40:
        raise ValueError("envio inválido")
    try:
        registros = _registros()
        r = registros[posicao] if posicao < len(registros) and _campo(registros[posicao], "data_hora") == marca else None
    except Exception:  # Log preso por outro programa ou com defeito: vale o mesmo aviso de quem sumiu
        r = None
    if r is None:
        return _lista(periodo, busca, t.aviso("Esse envio não está mais no histórico (ou o histórico não abriu agora). Veja a lista de novo.", False))
    return _detalhe(r, posicao, periodo, busca)


def abrir():
    return _lista("tudo", "")


def agir(acao, dados, campos):
    periodo = dados.get("p", "tudo")
    if periodo not in [codigo for codigo, _ in PERIODOS]:
        raise ValueError("esse período não existe")
    busca = (dados["q"] if isinstance(dados.get("q"), str) else campos.get("busca", ""))[:MAX_BUSCA].strip()
    if acao == "ver":
        return _ver(dados, periodo, busca)
    if acao == "lista":
        return _lista(periodo, busca)
    raise ValueError("essa ação não existe")
