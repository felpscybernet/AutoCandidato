"""Condições da vaga tiradas do texto do anúncio: salário, contrato, jornada, benefícios e exigências. Só o que está escrito:
sem salário no anúncio, fica 'Não informado'. Nada aqui descarta vaga; no máximo pede para você conferir."""
import json
import re

from .utils import remover_acentos

NAO_INFORMADO = "Não informado"
_SALARIO = re.compile(r"(?i)R\$\s?\d(?:[\d.]*\d)?(?:,\d{2})?(?:\s*(?:a|até|-|–)\s*R?\$?\s?\d(?:[\d.]*\d)?(?:,\d{2})?)?")  # Termina em algarismo: o ponto da frase não entra
_PALAVRA_DE_SALARIO = re.compile(r"salario|remuneracao|ganhos|bolsa")
_OUTRO_VALOR = re.compile(r"vale|alimentacao|refeicao|transporte|cartao|cesta|ajuda de custo|comiss|premi|bonus|\bv[tra]\b")
_POR_DIA = re.compile(r"\s*(?:/\s*dia|por dia|ao dia)")
_A_COMBINAR = re.compile(r"\b(?:salario|remuneracao)\s*:?\s*a combinar\b")
_CONTRATOS = (("Estágio", r"\bestagi\w+"), ("Jovem aprendiz", r"\bjovem aprendiz\b"), ("Temporário", r"\btemporari[oa]\b"), ("PJ", r"\bpj\b"),
              ("CLT", r"\bclt\b|carteira assinada"))
_JORNADA = re.compile(r"(?i)\b\d{2}\s?(?:h|horas)\s*(?:semanais|/\s*semana|por semana)\b|\b(?:44|40|36|30|20)\s?(?:h|horas)\b|\b\d{1,2}\s?x\s?\d{1,2}\b|"
                      r"\bdas?\s+\d{1,2}(?::\d{2}|h\d{0,2})?\s*(?:às|as|a|até|ate)\s+\d{1,2}(?::\d{2}|h\d{0,2})?")
_MODALIDADES = (("Remoto", r"\bremot[oa]\b|home office"), ("Híbrido", r"\bhibrid[oa]\b"), ("Presencial", r"\bpresencial\b"))
_BENEFICIOS = (("Vale-transporte", r"\bvale[- ]transporte\b"), ("Vale-refeição", r"\bvale[- ]refeicao\b"),
               ("Vale-alimentação", r"\bvale[- ]alimentacao\b|cesta basica"), ("Plano de saúde", r"\bplano de saude\b|assistencia medica"),
               ("Plano odontológico", r"\bodontologic\w+"), ("Comissão", r"\bcomiss\w+"), ("Bonificação", r"\bbonifica\w+|\bpremiac\w+"))
_SIGLAS = (("Vale-transporte", r"\bVT\b"), ("Vale-refeição", r"\bVR\b"), ("Vale-alimentação", r"\bVA\b"))  # Em maiúsculas: 'vá até a loja' não é benefício
_EXIGENCIAS = (("CNH", r"\bcnh\b(?:\s+(?:categoria\s+|cat\.?\s+)([a-e]{1,2})\b|\s+(ab|ac|ad|ae|b|c|d)\b)?|carteira de motorista|\bhabilitacao\b"),
               ("Carro próprio", r"\b(?:carro|veiculo|automovel) proprio\b"), ("Moto própria", r"\bmoto propria\b"),
               ("Experiência mínima", r"\b(\d+)\s+(anos?|meses)\s+de\s+experiencia\b|\bexperiencia\s+(?:minima\s+)?de\s+(\d+)\s+(anos?|meses)\b"),
               ("Ensino superior", r"\b(?:ensino )?superior (?:completo|cursando)\b|\bgraduacao\b"),
               ("Trabalho noturno", r"\bnoturn[oa]\b|\bmadrugada\b"), ("Fins de semana", r"\bfins? de semana\b|\bfinais de semana\b|sabados? e domingos?"))
_OPCIONAL = re.compile(r"desejavel|diferencial|nao obrigatori|nao e necessari|nao precisa|nao exig|sem exigencia|opcional|sera um plus|diurno")


def _salario(original):
    """O primeiro valor que é salário mesmo: 'Vale Alimentação (R$ 28,00/Dia)' e 'comissão de até R$ 3.000' não contam."""
    for achado in _SALARIO.finditer(original):
        antes = remover_acentos(original[max(0, achado.start() - 30):achado.start()]).lower()
        depois = remover_acentos(original[achado.end():achado.end() + 8]).lower()
        if _PALAVRA_DE_SALARIO.search(antes[-20:]) or not (_OUTRO_VALOR.search(antes) or _POR_DIA.match(depois)):
            return achado[0]
    return ""

_VALOR = re.compile(r"\d[\d.]*(?:,\d{1,2})?")
# shortcut: valor abaixo de R$ 300 é hora, dia ou salário em milhares e não conta (a vaga entra normal); se aparecer anúncio com 'R$ 15/hora', ler a unidade
VALOR_MENSAL_MINIMO = 300

def valor_do_salario(texto):
    """O maior valor em reais de 'R$ 1.800,00 a R$ 2.200' (2200.0), ou None quando não há um valor mensal."""
    valores = []
    for achado in _VALOR.findall(texto or ""):
        try:
            valor = float(achado.replace(".", "").replace(",", "."))
        except ValueError:
            continue
        if valor >= VALOR_MENSAL_MINIMO:
            valores.append(valor)
    return max(valores) if valores else None

def salario_abaixo_do_minimo(salario, minimo):
    """O salário escrito ('R$ 1.500 a R$ 1.800') fica abaixo do mínimo que você aceita ('2.500')? Sem valor de um lado ou do outro, não."""
    teto, piso = valor_do_salario(salario), valor_do_salario(minimo)
    return bool(teto and piso and teto < piso)

def contrato_nao_aceito(texto, fora):
    """O anúncio fala de um contrato que você não quer (Configurações > Vagas, ex.: 'estágio, aprendiz')? Devolve o nome ('Estágio') ou ''.
    shortcut: procura no texto todo, então 'oferecemos oportunidade de estágio' também barra; quem se importa tira o tipo da lista."""
    quer_fora = [remover_acentos(n).strip().lower() for n in re.split(r"[,;\n]", fora or "") if n.strip()]
    if not quer_fora:
        return ""
    base = remover_acentos(texto or "").lower()
    return next((nome for nome, padrao in _CONTRATOS if any(q in remover_acentos(nome).lower() for q in quer_fora) and re.search(padrao, base)), "")

def anuncio_abaixo_do_minimo(texto, minimo):
    """O anúncio diz um salário menor que o seu mínimo (Configurações > Vagas)? Anúncio sem salário entra normal."""
    return bool(minimo) and salario_abaixo_do_minimo(extrair(texto)["salario"], minimo)

def _exigido(base, achado):
    """'CNH desejável' ou 'carro próprio não obrigatório' não são exigências."""
    return not _OPCIONAL.search(base[max(0, achado.start() - 30):achado.end() + 30])

def _nome_da_exigencia(nome, achado):
    grupos = [g for g in achado.groups() if g]
    if nome == "CNH" and grupos:
        return f"CNH {grupos[0].upper()}"
    if nome == "Experiência mínima":
        return f"{grupos[0]} {grupos[1]} de experiência"
    return nome

def extrair(texto):
    """As condições que estão escritas no anúncio."""
    original = texto or ""
    base = remover_acentos(original).lower()
    jornada = _JORNADA.search(original)
    exigencias = []
    for nome, padrao in _EXIGENCIAS:
        achado = next((a for a in re.finditer(padrao, base) if _exigido(base, a)), None)
        if achado:
            exigencias.append(_nome_da_exigencia(nome, achado))
    beneficios = [nome for nome, padrao in _BENEFICIOS if re.search(padrao, base)]
    beneficios += [nome for nome, padrao in _SIGLAS if nome not in beneficios and re.search(padrao, original)]
    return {"salario": _salario(original) or ("A combinar" if _A_COMBINAR.search(base) else ""),
            "contrato": next((nome for nome, padrao in _CONTRATOS if re.search(padrao, base)), ""), "jornada": jornada[0] if jornada else "",
            "modalidade": next((nome for nome, padrao in _MODALIDADES if re.search(padrao, base)), ""), "beneficios": beneficios, "exigencias": exigencias}

def em_json(condicoes):
    return json.dumps(condicoes, ensure_ascii=False) if any(condicoes.values()) else ""

def de_json(texto):
    try:
        return json.loads(texto) if texto else {}
    except ValueError:
        return {}

def conflitos(condicoes, nao_tenho):
    """Exigências do anúncio que batem com o que você marcou que não tem (Configurações > Vagas)."""
    meus = [remover_acentos(p).lower().strip() for p in (nao_tenho or "").split(",") if p.strip()]
    return [e for e in condicoes.get("exigencias", []) if any(m in remover_acentos(e).lower() for m in meus)]

def texto(condicoes):
    """As condições em linhas, para mostrar na tela."""
    return "\n".join(f"{rotulo}: {valor}" for rotulo, valor in (
        ("Salário", condicoes.get("salario") or NAO_INFORMADO), ("Contrato", condicoes.get("contrato") or NAO_INFORMADO),
        ("Jornada ou horário", condicoes.get("jornada") or NAO_INFORMADO), ("Modalidade", condicoes.get("modalidade") or NAO_INFORMADO),
        ("Benefícios", ", ".join(condicoes.get("beneficios", [])) or NAO_INFORMADO),
        ("Exigências", ", ".join(condicoes.get("exigencias", [])) or "Nenhuma encontrada")))


# --- Permissão de contato (o que o anúncio e o recrutador pedem) ---
_SO_EMAIL = re.compile(r"\b(?:somente|apenas|exclusivamente|so)\s+(?:por\s+|via\s+|pelo\s+)?e-?mail\b|\bcurriculos?\s+(?:somente|apenas|so)\s+(?:para\s+o\s+|pelo\s+|por\s+)?e-?mail\b"
                       r"|\bnao\s+(?:aceitamos|recebemos|receberemos)\s+curriculos?\s+(?:pelo|por|via|no)\s+whats\w*|\bwhats\w*\s+(?:somente|apenas|so)\s+para\s+duvidas\b"
                       r"|\bnao\s+(?:envie|enviar|mande|mandar)\s+(?:o\s+)?curriculo\s+(?:pelo|por|no|via)\s+whats\w*")
_SO_WHATSAPP = re.compile(r"\b(?:somente|apenas|exclusivamente|so)\s+(?:por\s+|via\s+|pelo\s+)?whats\w*\b|\bcurriculos?\s+(?:somente|apenas|so)\s+(?:pelo|por|via|no)\s+whats\w*"
                          r"|\bnao\s+(?:aceitamos|recebemos)\s+curriculos?\s+(?:por|pelo|via)\s+e-?mail\b|\bnao\s+(?:envie|enviar|mande)\s+(?:o\s+)?curriculo\s+(?:por|pelo|para\s+o)\s+e-?mail\b")
_PARE = re.compile(r"\bnao\s+(?:me\s+|nos\s+)?(?:envie|enviar|mande|mandar|encaminhe)\s+mais\b|\bpar[ea]\s+de\s+(?:me\s+|nos\s+)?(?:enviar|mandar)\b"
                   r"|\bnao\s+(?:entre|entrar)\s+mais\s+em\s+contato\b|\bremov\w+\s+(?:o\s+)?(?:meu|nosso|este|o)\s+(?:numero|contato|e-?mail)\b"
                   r"|\bdescadastr\w+\b|\bnao\s+quero\s+(?:mais\s+)?receber\b|\bstop\s+(?:sending|messaging)\b")

def permissao_de_contato(texto):
    """'email', 'whatsapp' ou '' (o anúncio não restringe), com o trecho que mostra: ('email', 'somente por e-mail')."""
    base = remover_acentos(texto or "").lower()
    so_email, so_whatsapp = _SO_EMAIL.search(base), _SO_WHATSAPP.search(base)
    if so_email and not so_whatsapp:
        return "email", so_email.group(0)
    if so_whatsapp and not so_email:
        return "whatsapp", so_whatsapp.group(0)
    return "", ""  # Nada dito, ou as duas coisas (ambíguo): segue a regra de sempre

def pede_para_parar(texto):
    """O trecho em que o recrutador pede para não mandar mais mensagens ('não me envie mais mensagens'), ou ''."""
    achado = _PARE.search(remover_acentos(texto or "").lower())
    return achado.group(0) if achado else ""
