"""Conferência das condições: o que o anúncio dizia, o que foi dito na entrevista (o seu diário) e o que veio na proposta, lado a lado, com
a diferença destacada. Diferença não quer dizer que a empresa errou: pode ser mudança combinada ou leitura errada do anúncio. O app não tira
conclusão nenhuma, só mostra o que perguntar antes de aceitar."""
from .utils import linha_unica, remover_acentos
import modules.condicoes_vaga as condicoes_vaga
import modules.inteligencia_salarial as salarial

IGUAL, DIFERENTE, SEM_INFORMACAO, SO_UM_LADO = "igual", "diferente", "sem informação", "só de um lado"
CAMPOS = (("salario", "Salário"), ("jornada", "Jornada"), ("modalidade", "Modalidade"), ("contrato", "Contrato"), ("beneficios", "Benefícios"))


def _normal(texto):
    return " ".join(remover_acentos(linha_unica(texto)).lower().replace(".", " ").split())

def _beneficios(texto):
    return {b for b in (_normal(p) for p in (texto or "").replace(";", ",").split(",")) if b}

def _valor(texto):
    valor, modalidade = salarial.valor_mensal(texto)
    return valor if modalidade == salarial.MENSAL else None

def _comparar(campo, valores):
    preenchidos = [v for v in valores if linha_unica(v)]
    if not preenchidos:
        return SEM_INFORMACAO
    if len(preenchidos) == 1:
        return SO_UM_LADO
    if campo == "salario":
        numeros = [_valor(v) for v in preenchidos]
        if all(numeros):
            return IGUAL if max(numeros) - min(numeros) <= 0.01 * max(numeros) else DIFERENTE
    if campo == "beneficios":
        conjuntos = [_beneficios(v) for v in preenchidos]
        return IGUAL if all(c == conjuntos[0] for c in conjuntos) else DIFERENTE
    return IGUAL if len({_normal(v) for v in preenchidos}) == 1 else DIFERENTE

def conferencia(candidatura, diario=None, proposta=None):
    """[(rótulo, anúncio, entrevista, proposta, situação)]. A proposta usa o salário bruto anotado; o anúncio, o que estava escrito."""
    anuncio = condicoes_vaga.extrair(candidatura.get("texto_vaga") or "")
    diario, proposta = diario or {}, proposta or {}
    do_anuncio = {"salario": anuncio.get("salario") or "", "jornada": anuncio.get("jornada") or "", "modalidade": anuncio.get("modalidade") or "",
                  "contrato": anuncio.get("contrato") or "", "beneficios": ", ".join(anuncio.get("beneficios") or [])}
    da_entrevista = {"salario": diario.get("salario") or "", "jornada": diario.get("jornada") or "", "beneficios": diario.get("beneficios") or ""}
    salario_proposta = salarial._reais(proposta["salario_bruto"]) if proposta.get("salario_bruto") else ""
    da_proposta = {"salario": salario_proposta, "jornada": proposta.get("jornada") or "", "modalidade": proposta.get("modalidade") or "",
                   "contrato": proposta.get("contrato") or "", "beneficios": proposta.get("beneficios") or ""}
    linhas = []
    for campo, rotulo in CAMPOS:
        valores = (do_anuncio.get(campo, ""), da_entrevista.get(campo, ""), da_proposta.get(campo, ""))
        linhas.append((rotulo, *(v or "—" for v in valores), _comparar(campo, valores)))
    return linhas

def diferencas(candidatura, diario=None, proposta=None):
    """Só as linhas com diferença, em texto curto: ['Salário: anúncio R$ 2.500,00, proposta R$ 2.200']."""
    textos = []
    for rotulo, anuncio, entrevista, oferta, situacao in conferencia(candidatura, diario, proposta):
        if situacao == DIFERENTE:
            lados = [f"{nome} {valor}" for nome, valor in (("anúncio", anuncio), ("entrevista", entrevista), ("proposta", oferta)) if valor != "—"]
            textos.append(f"{rotulo}: " + ", ".join(lados))
    return textos
