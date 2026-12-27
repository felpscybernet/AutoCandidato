"""Faixa salarial por cargo de TI: o que os anúncios que o app já leu pagam em cada tipo de cargo (suporte, infraestrutura, desenvolvimento,
dados, segurança), para você escolher a pretensão salarial com base em número. Usa a leitura de salário da inteligência salarial: só o
salário mensal escrito no anúncio (faixa 'R$ 1.500 a R$ 2.000' conta pelo meio; valor por hora, por dia e 'a combinar' não entram).
Estágio e jovem aprendiz ficam de fora. Não é o mercado todo, só o que o app leu. Sem IA e sem internet."""
import re
import statistics

import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias_vaga
import modules.inteligencia_salarial as salarial
from .utils import remover_acentos

SUPORTE, INFRA, DEV, DADOS, SEGURANCA, OUTROS = ("Suporte e help desk", "Infraestrutura e redes", "Desenvolvimento", "Dados e BI", "Segurança",
                                                 "Outros de TI")
GRUPOS = (SUPORTE, INFRA, DEV, DADOS, SEGURANCA, OUTROS)  # A ordem da tabela
# O primeiro que bater no título decide ('Desenvolvedor Power BI' é de dados). shortcut: só palavras do título, sem IA; um título que não
# bate com nenhuma cai em 'Outros de TI' e a palavra nova entra aqui.
_PADROES = tuple((grupo, re.compile(padrao)) for grupo, padrao in (
    (SEGURANCA, r"seguranca (?:da informacao|cibernetica|digital|de ti|de redes)|ciberseguranca|\bcyber|infosec|seginfo|pentest|\bsoc\b|\bsiem\b"),
    (DADOS, r"\bdados\b|\bbi\b|power.?bi|\bdba\b|big.?data|\betl\b|\bdata\b(?! ?center)|machine.?learning|business.?intelligence"),
    (SUPORTE, r"help.?desk|service.?desk|suporte|\b(?:tecnico|auxiliar|assistente) (?:de |em )?(?:informatica|ti)\b"),
    (DEV, r"desenvolv|develop|\bdev\b|programador|software|full.?stack|front.?end|back.?end|\bmobile\b|analista de sistemas|c#|\.net\b|dotnet"
          r"|\b(?:java|python|php|javascript|typescript|react|angular|node|flutter|kotlin|swift|golang|ruby|android|ios)\b"),
    (INFRA, r"infraestrutura|\bredes?\b(?! sociais)|sysadmin|servidores|devops|\bsre\b|cloud|nuvem|\bnoc\b|telecom|administrador de sistemas"
            r"|virtualizacao|data.?center|\blinux\b|\bwindows\b|firewall"),
))
# shortcut: só o título diz se é estágio ou aprendiz; se aparecer anúncio que só cita estágio no texto, ler o contrato das condições.
_BOLSA = re.compile(r"estagi|aprendiz")

AVISO = (f"São só os anúncios que o app leu nos últimos {salarial.DIAS} dias e que escrevem o salário mensal: não é o mercado todo. Faixa "
         f"'R$ 1.500 a R$ 2.000' conta pelo meio; estágio e jovem aprendiz ficam de fora. Com menos de {salarial.MINIMO} anúncios no grupo, "
         "o número é fraco: use só como ideia.")
SEM_ANUNCIOS = (f"Nenhum anúncio de TI com salário mensal escrito nos últimos {salarial.DIAS} dias, então ainda não há número para sugerir. "
                "Valor por hora ou por dia e 'a combinar' não entram. Deixe o app ler mais vagas de TI e abra esta janela de novo.")


def _titulo(cargo):
    """O título em minúsculas, sem acento, com espaços simples e com 'T.I.' escrito 'ti'."""
    return re.sub(r"\bt\.\s?i\b\.?", "ti", " ".join(remover_acentos(cargo or "").lower().split()))

def grupo_do_cargo(cargo, categoria=""):
    """O grupo de TI do título da vaga ('Analista de Suporte N2' → 'Suporte e help desk'), ou '' se a vaga não é de TI. 'categoria' é o tipo
    que o app já guardou na vaga; sem ele ('' ou 'Outros'), vale a leitura do próprio título."""
    if not categoria or categoria == "Outros":
        categoria = categorias_vaga.classificar(cargo)
    if categoria != categorias_vaga.TI:
        return ""
    titulo = _titulo(cargo)
    return next((grupo for grupo, padrao in _PADROES if padrao.search(titulo)), OUTROS)

def reais(valor):
    """'R$ 3.500': reais inteiros, com ponto nos milhares (meio real arredonda para cima)."""
    return f"R$ {int(valor + 0.5):,}".replace(",", ".")

def faixas(vagas, agora=None, dias=salarial.DIAS):
    """Uma faixa por grupo que tem anúncio com salário mensal escrito, na ordem de GRUPOS: {'grupo', 'n', 'minimo', 'mediana', 'maximo', 'fraco'}.
    'fraco' é ter menos de 5 anúncios. Vaga que não é de TI, estágio e jovem aprendiz não entram."""
    # Só as vagas de TI vão para a leitura do salário: ela é a parte lenta e a maioria dos anúncios é de outro tipo
    de_ti = [v for v in vagas if grupo_do_cargo(v.get("cargo"), v.get("categoria")) and not _BOLSA.search(_titulo(v.get("cargo")))]
    valores = {}
    for categoria, cargo, _, valor in salarial.amostras(de_ti, agora, dias):
        valores.setdefault(grupo_do_cargo(cargo, categoria), []).append(valor)
    return [{"grupo": g, "n": len(valores[g]), "minimo": min(valores[g]), "mediana": statistics.median(valores[g]), "maximo": max(valores[g]),
             "fraco": len(valores[g]) < salarial.MINIMO} for g in GRUPOS if g in valores]

def faixas_recentes(dias=salarial.DIAS):
    """As faixas dos anúncios que o app guardou nos últimos `dias` dias (só lê o banco)."""
    return faixas(cand_db.vagas_recentes(dias, limite=5000), dias=dias)

def pretensao(faixa):
    """A pretensão sugerida: a mediana do grupo, como 'R$ 3.500'."""
    return reais(faixa["mediana"])

def frase_da_pretensao(faixa):
    frase = f"Pretensão sugerida: {pretensao(faixa)} (mediana de {faixa['grupo']}; {faixa['n']} anúncio{'' if faixa['n'] == 1 else 's'})."
    if faixa["fraco"]:
        frase += f" Número fraco: com menos de {salarial.MINIMO} anúncios, use só como ideia."
    return frase
