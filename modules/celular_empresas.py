"""Celular: Empresas. As empresas para quem você já se candidatou, com os mesmos números da página Empresas do PC (candidaturas, respostas, entrevistas e a data da
última), a busca por nome e o filtro de período. Ao tocar numa empresa, o histórico dela: vaga, situação e quando, com o contato escondido. Só leitura: nada aqui
muda no app nem manda mensagem."""
from datetime import datetime, timedelta

import modules.candidaturas as cand_db
import modules.celular_candidaturas as celular_candidaturas
import modules.celular_painel as celular_painel
import modules.celular_telas as t
from modules.utils import converter_data, linha_unica, remover_acentos

ID = "empresas"
TITULO = "🏢 Empresas"
RESUMO = ("As empresas para quem você já se candidatou, com as candidaturas, respostas e entrevistas de cada uma, busca por nome e filtro de período; "
          "ao tocar, o histórico com a empresa. Só leitura.")
PERIODOS = (("tudo", "Tudo", None), ("30", "Últimos 30 dias", 30), ("90", "Últimos 90 dias", 90))  # Os mesmos três da página do PC (um teste compara)
MAX_NA_TELA = 30  # shortcut: só 30 por tela (a tela do celular cabe 80 blocos); o resto se acha pela busca. Paginar se isso incomodar
MAX_BUSCA, MAX_NOME = 60, 80
_limpa = celular_painel._limpa  # Chave, e-mail, telefone e caminho escondidos, como no Painel do robô
_agora = datetime.now  # Os testes trocam por um relógio falso


def _seguro(montar):
    """A lista se vira sozinha: com o banco ocupado, só ela vira um aviso e a busca continua na tela (como o _seguro do Painel do robô)."""
    try:
        return montar()
    except Exception as e:  # Banco ocupado: nada de texto do erro na tela, só o nome dele
        return [t.aviso(f"Não consegui ler as empresas agora ({e.__class__.__name__}). Toque em 🔎 Procurar para tentar de novo.", False)]


def _nome(texto):
    """O nome da empresa como aparece na tela e volta nos botões: numa linha, sem contato escondido no meio e curto."""
    return _limpa(linha_unica(texto))[:MAX_NOME]


def _quando(texto):
    momento = converter_data(texto)
    return f"{momento:%d/%m/%Y %H:%M}" if momento else "sem data"


def _numeros(e):
    return f"{e['candidaturas']} candidatura(s) · {e['respostas']} resposta(s) · {e['entrevistas']} entrevista(s)"


def _destino(destinatario):
    """O contato escondido (a***@empresa.com.br ou WhatsApp final 1234); inscrição por link e entrega pessoal não têm contato de pessoa."""
    d = destinatario or ""
    if d.startswith(cand_db.PREFIXO_LINK):
        return _limpa(f"Link ({cand_db.dominio_do_link(d[len(cand_db.PREFIXO_LINK):])})")
    return "Presencial" if d.startswith(cand_db.PREFIXO_PRESENCIAL) else celular_candidaturas._contato(d)


def _periodo(dados):
    achado = next((p for p in PERIODOS if p[0] == dados.get("p", "tudo")), None)  # Vem do celular: só vale o que está na lista
    if achado is None:
        raise ValueError("período inválido")
    return achado


def _busca(dados, campos):
    """O texto da busca: o do botão de voltar (a tela do detalhe não tem o campo) ou, senão, o que está escrito no campo."""
    texto = dados["q"] if isinstance(dados.get("q"), str) else campos.get("busca", "")
    return linha_unica(texto)[:MAX_BUSCA]


def _achadas(dias, busca):
    """As mesmas empresas da página do PC; a busca acha o pedaço do nome sem ligar para acento nem maiúscula."""
    desde = (_agora() - timedelta(days=dias)).strftime("%Y-%m-%d") if dias else None
    alvo = remover_acentos(busca).lower()
    return [e for e in cand_db.empresas(desde) if alvo in remover_acentos(e["empresa"]).lower()]


# --- Telas ---
def _lista(periodo, busca, aviso=None, manter=True):
    codigo, _, dias = periodo

    def corpo():
        achadas = _achadas(dias, busca)
        if not achadas:
            return [t.texto("Nenhuma empresa por aqui ainda: quando o app mandar um currículo, a empresa aparece." if not (busca or dias)
                            else "Nenhuma empresa com esse filtro. Procure de novo com o campo vazio ou escolha “Tudo”.")]
        resumo = (f"{len(achadas)} empresa(s), {sum(e['candidaturas'] for e in achadas)} candidatura(s), {sum(e['respostas'] for e in achadas)} resposta(s)"
                  + (f" (mostro as {MAX_NA_TELA} com candidatura mais recente)" if len(achadas) > MAX_NA_TELA else "") + ".")
        return [t.texto(resumo), t.opcoes(*[t.opcao(_nome(e["empresa"]), "ver", f"{_numeros(e)} · última {_quando(e['ultima'])}", e=_nome(e["empresa"]), p=codigo, q=busca)
                                            for e in achadas[:MAX_NA_TELA]])]
    seletor = t.opcoes(*[t.opcao(("✔ " if c == codigo else "") + rotulo, "lista", p=c) for c, rotulo, _ in PERIODOS], em_linha=True)
    return t.tela(TITULO, aviso, t.campo("busca", "Procurar empresa", busca), t.botao("🔎 Procurar", "lista", p=codigo), seletor, *_seguro(corpo), manter=manter)


def _linha(c):
    """Uma candidatura do histórico, como a tabela do PC: quando, vaga, situação, contato e o motivo da recusa."""
    linhas = [f"{_quando(c['criado_em'])} · {_limpa(linha_unica(c['vaga'])) or 'vaga não anotada'}", f"Situação: {c['status']} · Contato: {_destino(c['destinatario'])}"]
    if c.get("motivo_recusa"):
        linhas.append(f"Motivo da recusa: {_limpa(linha_unica(c['motivo_recusa']))}")
    return "\n".join(linhas)


def _ver(periodo, busca, nome):
    voltar = t.botao("← Empresas", "lista", p=periodo[0], q=busca)
    try:
        empresa = next((g for g in cand_db.empresas() if _nome(g["empresa"]) == nome), None)
        historico = cand_db.candidaturas_da_empresa(empresa["empresa"]) if empresa else []  # Todas, como no PC (o período só vale para a lista)
    except Exception as e:  # Banco ocupado: a lista continua a um toque de distância
        return t.tela(TITULO, t.aviso(f"Não consegui ler o histórico agora ({e.__class__.__name__}). Toque em Voltar e tente de novo.", False), voltar)
    if empresa is None:  # A candidatura foi apagada entre os dois toques
        return _lista(periodo, busca, t.aviso("Essa empresa não aparece mais na lista (as candidaturas foram apagadas?): nada mudou.", False), manter=False)
    mais = len(historico) - MAX_NA_TELA
    return t.tela(TITULO, voltar, t.secao(nome), t.texto(f"Ao todo: {_numeros(empresa)} · última {_quando(empresa['ultima'])}"), t.secao(f"Histórico com a empresa ({len(historico)})"),
                  *[t.texto(_linha(c)) for c in historico[:MAX_NA_TELA]], t.texto(f"E mais {mais}: veja todas na página Empresas do PC.") if mais > 0 else None,
                  t.texto("Só leitura, com o contato escondido. Para mudar a situação de uma candidatura, use 📨 Candidaturas."))


def abrir():
    return _lista(PERIODOS[0], "", manter=False)


def agir(acao, dados, campos):
    if acao not in ("lista", "ver"):
        raise ValueError("essa ação não existe")
    periodo, busca = _periodo(dados), _busca(dados, campos)
    if acao == "lista":
        return _lista(periodo, busca, manter="q" not in dados)  # Com o "q" você voltou do detalhe: volta ao topo; procurar e trocar o período ficam onde estão
    nome = dados.get("e")
    if not isinstance(nome, str) or not nome.strip() or len(nome) > MAX_NOME:
        raise ValueError("empresa inválida")
    return _ver(periodo, busca, nome)
