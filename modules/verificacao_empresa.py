"""Autenticidade da empresa. Quando o anúncio traz um CNPJ, o app confere se os dígitos fecham (CNPJ inventado não fecha) e, com a opção
ligada, consulta o cadastro público da Receita pela BrasilAPI (sem login, sem chave, só o CNPJ vai na consulta): situação (ativa, baixada,
inapta), nome empresarial e desde quando existe. Também confere se o domínio do e-mail combina com o nome da empresa. Nada disso recusa
uma vaga sozinho: e-mail do Gmail é comum em empresa pequena. CNPJ que não fecha ou empresa baixada deixa a vaga duvidosa, para você ver."""
import json
import re
from datetime import datetime, timedelta

from .utils import FORMATO_DATA_LOG, linha_unica, print_log, remover_acentos

API = "https://brasilapi.com.br/api/cnpj/v1/{}"
TEMPO_MAXIMO_SEG, DIAS_DO_CACHE = 8, 30
_CNPJ = re.compile(r"(?<!\d)(\d{2})\.?(\d{3})\.?(\d{3})/?(\d{4})-?(\d{2})(?!\d)")
_PROVEDORES = ("gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "yahoo.com.br", "live.com", "bol.com.br", "uol.com.br", "icloud.com", "terra.com.br")
ATIVA = "ATIVA"


def cnpjs(texto):
    """Os CNPJs escritos no anúncio, só dígitos, sem repetir."""
    return list(dict.fromkeys("".join(achado.groups()) for achado in _CNPJ.finditer(texto or "")))

def digitos_fecham(cnpj):
    """Os dois dígitos verificadores do CNPJ conferem? ('11111111111111' e outros repetidos não valem.)"""
    numeros = [int(c) for c in re.sub(r"\D", "", cnpj or "")]
    if len(numeros) != 14 or len(set(numeros)) == 1:
        return False
    for tamanho in (12, 13):
        pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
        soma = sum(n * p for n, p in zip(numeros[:tamanho], pesos))
        digito = 0 if soma % 11 < 2 else 11 - soma % 11
        if numeros[tamanho] != digito:
            return False
    return True

def formatar(cnpj):
    c = re.sub(r"\D", "", cnpj)
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}" if len(c) == 14 else cnpj

def _palavras(texto):
    return {p for p in re.findall(r"[a-z0-9]{3,}", remover_acentos(texto or "").lower())
            if p not in ("ltda", "eireli", "comercio", "servicos", "industria", "brasil", "grupo", "empresa", "com", "br")}

def dominio_combina(email, empresa):
    """True/False se dá para dizer, None se não dá (sem e-mail, e-mail de provedor comum ou sem nome de empresa)."""
    dominio = (email or "").rsplit("@", 1)[-1].lower() if "@" in (email or "") else ""
    if not dominio or not empresa or dominio in _PROVEDORES:
        return None
    nome_do_dominio = dominio.split(".")[0]
    return any(p in nome_do_dominio or nome_do_dominio in p for p in _palavras(empresa)) if _palavras(empresa) else None

def consultar(cnpj, buscar=None, so_cache=False):
    """{'situacao', 'nome', 'fantasia', 'abertura'} do cadastro público, ou None (sem resposta). Guarda por 30 dias; com so_cache, não
    consulta a internet (só o que já foi consultado)."""
    import modules.candidaturas as cand_db  # Import local: a consulta usa o banco como cache
    chave = f"cnpj:{cnpj}"
    guardado = cand_db.meta_obter(chave)
    if guardado:
        try:
            dados = json.loads(guardado)
            if datetime.strptime(dados["consultado_em"], FORMATO_DATA_LOG) >= datetime.now() - timedelta(days=DIAS_DO_CACHE):
                return dados
        except (ValueError, KeyError):
            pass
    if so_cache:
        return None
    try:
        resposta = (buscar or _buscar)(API.format(cnpj))
    except Exception as e:
        print_log(f"Consulta do CNPJ {formatar(cnpj)} sem resposta ({e.__class__.__name__}).")
        return None
    if not resposta:
        return None
    dados = {"situacao": linha_unica(resposta.get("descricao_situacao_cadastral")).upper(), "nome": linha_unica(resposta.get("razao_social")),
             "fantasia": linha_unica(resposta.get("nome_fantasia")), "abertura": linha_unica(resposta.get("data_inicio_atividade")),
             "consultado_em": datetime.now().strftime(FORMATO_DATA_LOG)}
    cand_db.meta_salvar(chave, json.dumps(dados, ensure_ascii=False))
    return dados

def _buscar(url):
    import requests  # Import local: os testes nunca chegam aqui
    resposta = requests.get(url, timeout=TEMPO_MAXIMO_SEG, headers={"User-Agent": "AutoCandidato (consulta de CNPJ de anúncio de vaga)"})
    if resposta.status_code == 404:
        return {"descricao_situacao_cadastral": "NÃO ENCONTRADO"}
    resposta.raise_for_status()
    return resposta.json()

def verificar(vaga, consultar_online=True, buscar=None):
    """{'linhas': [o que foi conferido], 'duvida': motivo para conferir ou ''} da vaga."""
    linhas, duvida = [], ""
    for cnpj in cnpjs(vaga.get("texto"))[:2]:
        if not digitos_fecham(cnpj):
            linhas.append(f"CNPJ {formatar(cnpj)}: os dígitos não fecham (CNPJ inválido)")
            duvida = duvida or f"o CNPJ {formatar(cnpj)} do anúncio é inválido"
            continue
        dados = consultar(cnpj, buscar, so_cache=not consultar_online)
        if not dados:
            linhas.append(f"CNPJ {formatar(cnpj)}: dígitos certos" + ("; cadastro público sem resposta agora" if consultar_online else ""))
            continue
        ano = dados["abertura"][:4] if dados.get("abertura") else ""
        linhas.append(f"CNPJ {formatar(cnpj)}: {dados['situacao'] or 'situação não informada'}, {dados['fantasia'] or dados['nome'] or 'sem nome'}"
                      + (f", existe desde {ano}" if ano else ""))
        if dados["situacao"] and dados["situacao"] != ATIVA:
            duvida = duvida or f"a empresa do CNPJ {formatar(cnpj)} está {dados['situacao'].lower()} no cadastro público"
    combina = dominio_combina(vaga.get("email"), vaga.get("empresa"))
    if combina is False:
        linhas.append(f"O e-mail ({vaga['email'].rsplit('@', 1)[-1]}) não lembra o nome da empresa ({vaga['empresa']}): pode ser uma agência ou outra empresa")
    elif combina:
        linhas.append("O domínio do e-mail combina com o nome da empresa")
    return {"linhas": linhas, "duvida": duvida}
