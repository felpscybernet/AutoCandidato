"""Inteligência salarial: o que os anúncios que chegaram até você pagam. Só o que estava escrito nos anúncios (nada é estimado para quem
não divulgou), separado por tipo de vaga, sempre com o tamanho da amostra e o período. Valor por hora ou por dia e comissão não entram na
conta do salário mensal; faixa ('R$ 1.500 a R$ 2.000') conta pelo meio; o mesmo anúncio repetido conta uma vez. Com menos de 5 anúncios,
o app diz que a amostra é pequena em vez de dar um número."""
import re
import statistics
from datetime import datetime, timedelta

from .utils import FORMATO_DATA_LOG, linha_unica, remover_acentos
import modules.condicoes_vaga as condicoes_vaga

DIAS, MINIMO = 90, 5
MENSAL, POR_HORA, POR_DIA, A_COMBINAR = "mensal", "por hora", "por dia", "a combinar"
_NUMERO = re.compile(r"\d(?:[\d.]*\d)?(?:,\d{1,2})?")  # Termina em algarismo: "R$ 5.000." (guardado assim) vira 5000
_LIMITES = (300.0, 50000.0)  # Fora disso não é salário mensal ('R$ 28,00' do vale, 'R$ 120 mil' de faturamento)


def _numero(texto):
    texto = texto.strip()
    if "," in texto:
        return float(texto.replace(".", "").replace(",", "."))
    partes = texto.split(".")
    return float(texto.replace(".", "")) if len(partes) > 1 and len(partes[-1]) == 3 else float(texto)

def valor_mensal(salario, texto_ao_redor=""):
    """(valor, modalidade) do salário escrito no anúncio: (1750.0, 'mensal') para 'R$ 1.500 a R$ 2.000', (None, 'a combinar')."""
    base = remover_acentos(f"{salario or ''} {texto_ao_redor or ''}").lower()
    if not salario or remover_acentos(salario).lower().strip() == "a combinar":
        return None, A_COMBINAR
    if re.search(r"/\s*h\b|por hora|/hora|a hora", base):
        return None, POR_HORA
    if re.search(r"/\s*dia\b|por dia|ao dia|diaria", base):
        return None, POR_DIA
    valores = [_numero(v) for v in _NUMERO.findall(salario)]
    valores = [v for v in valores if _LIMITES[0] <= v <= _LIMITES[1]]
    if not valores:
        return None, ""
    return round(sum(valores[:2]) / len(valores[:2]), 2), MENSAL

def _data(texto):
    try:
        return datetime.strptime((texto or "")[:19], FORMATO_DATA_LOG)
    except ValueError:
        return None

def amostras(vagas, agora=None, dias=DIAS):
    """[(categoria, cargo, empresa, valor)] dos anúncios com salário mensal escrito nos últimos `dias`, sem repetir o mesmo anúncio."""
    agora = agora or datetime.now()
    inicio = agora - timedelta(days=dias)
    vistos, lista = set(), []
    for v in vagas:
        if (_data(v.get("recebida_em")) or agora) < inicio:
            continue
        condicoes = condicoes_vaga.de_json(v.get("condicoes")) or condicoes_vaga.extrair(v.get("texto") or "")
        valor, modalidade = valor_mensal(condicoes.get("salario"), "")
        if modalidade != MENSAL:
            continue
        chave = (remover_acentos(linha_unica(v.get("cargo"))).lower(), remover_acentos(linha_unica(v.get("empresa"))).lower(), valor)
        if chave in vistos:
            continue
        vistos.add(chave)
        lista.append((v.get("categoria") or "Outros", linha_unica(v.get("cargo")), linha_unica(v.get("empresa")), valor))
    return lista

def estatisticas(vagas, agora=None, dias=DIAS, minimo=MINIMO):
    """{categoria: {'n', 'mediana', 'media', 'minimo', 'maximo'} ou {'n', 'pouco': True}}, mais 'periodo' com os dias."""
    grupos = {}
    for categoria, _, _, valor in amostras(vagas, agora, dias):
        grupos.setdefault(categoria, []).append(valor)
    resultado = {}
    for categoria, valores in sorted(grupos.items()):
        if len(valores) < minimo:
            resultado[categoria] = {"n": len(valores), "pouco": True}
        else:
            resultado[categoria] = {"n": len(valores), "mediana": round(statistics.median(valores), 2), "media": round(statistics.fmean(valores), 2),
                                    "minimo": min(valores), "maximo": max(valores)}
    return resultado

def _reais(valor):
    return f"R$ {valor:,.0f}".replace(",", ".")

def texto_das_estatisticas(estatisticas_por_tipo, dias=DIAS):
    """Uma linha para a tela de salários."""
    if not estatisticas_por_tipo:
        return f"Nenhum anúncio com salário mensal escrito nos últimos {dias} dias."
    partes = [f"{categoria}: mediana {_reais(e['mediana'])} ({e['n']} anúncios, de {_reais(e['minimo'])} a {_reais(e['maximo'])})" if not e.get("pouco")
              else f"{categoria}: só {e['n']} anúncio(s), pouco para comparar" for categoria, e in estatisticas_por_tipo.items()]
    return f"Salário mensal escrito nos anúncios dos últimos {dias} dias. " + "; ".join(partes) + "."

def comparar_com_os_anuncios(valor, categoria, estatisticas_por_tipo, dias=DIAS):
    """'R$ 2.200 está acima da mediana dos anúncios de Operacional (R$ 1.800; 12 anúncios em 90 dias)', ou '' sem amostra suficiente."""
    e = estatisticas_por_tipo.get(categoria or "Outros")
    if not valor or not e or e.get("pouco"):
        return ""
    if abs(valor - e["mediana"]) <= 0.05 * e["mediana"]:
        posicao = "está perto da mediana"
    else:
        posicao = "está acima da mediana" if valor > e["mediana"] else "está abaixo da mediana"
    return f"{_reais(valor)} {posicao} dos anúncios de {categoria} ({_reais(e['mediana'])}; {e['n']} anúncios em {dias} dias)"
