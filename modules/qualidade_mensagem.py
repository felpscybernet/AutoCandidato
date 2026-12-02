"""Olha a mensagem antes do envio: tamanho para o canal, clareza e o que ela afirma sem o currículo confirmar. Só sugere: o texto que você aprovou nunca é trocado."""
import re
from collections import Counter

from .utils import contem_palavra, remover_acentos

MAX_PALAVRAS = {"email": 220, "whatsapp": 90}
MIN_PALAVRAS = {"email": 25, "whatsapp": 8}
_SAUDACAO = re.compile(r"(?i)^\W*(ol[áa]|oi|bom dia|boa tarde|boa noite|prezad[oa]s?|cara?o?s?|sauda[çc][õo]es|a quem)\b")
_DESPEDIDA = re.compile(r"(?i)\b(obrigad[oa]|atenciosamente|agrade[çc]o|abra[çc]os?|cordialmente|[àa] disposi[çc][ãa]o)\b")
_FRASES_FEITAS = ("a quem possa interessar", "vestir a camisa", "sou proativo", "sou proativa", "sou dinâmico", "sou dinâmica", "busco novos desafios", "venho por meio desta", "sou apaixonado", "sou apaixonada")
_ANOS = re.compile(r"(?i)\b(\d{1,2})\s+anos?\s+de\s+experi[êe]ncia\b")
_PALAVRA_LONGA = re.compile(r"[a-zà-ÿ]{6,}")
_COMUNS = {"experiencia", "curriculo", "oportunidade", "empresa", "trabalho", "obrigado", "obrigada"}


def avaliar(texto, canal="email", texto_curriculo="", habilidades=()):
    """[sugestões]. Lista vazia: nada a dizer."""
    texto = (texto or "").strip()
    sugestoes = []
    palavras = texto.split()
    if len(palavras) > MAX_PALAVRAS[canal]:
        sugestoes.append(f"mensagem longa para {'e-mail' if canal == 'email' else 'WhatsApp'} ({len(palavras)} palavras): dá para cortar")
    elif len(palavras) < MIN_PALAVRAS[canal]:
        sugestoes.append(f"mensagem muito curta ({len(palavras)} palavras): diga qual vaga e por que você")
    if not _SAUDACAO.match(texto):
        sugestoes.append("começa sem saudação")
    if canal == "email" and not _DESPEDIDA.search(texto):
        sugestoes.append("termina sem despedida")
    maiusculas = [p for p in palavras if len(p) > 3 and p.isupper()]
    if palavras and len(maiusculas) / len(palavras) > 0.2:
        sugestoes.append("muitas palavras em maiúsculas: parece que está gritando")
    if texto.count("!") > 3 or "!!" in texto:
        sugestoes.append("exclamação demais")
    feitas = [f for f in _FRASES_FEITAS if f in texto.lower()]
    if feitas:
        sugestoes.append(f"frase feita: {', '.join(feitas)}")
    repetidas = [p for p, n in Counter(remover_acentos(p) for p in _PALAVRA_LONGA.findall(texto.lower())).items() if n >= 5 and p not in _COMUNS]
    if repetidas:
        sugestoes.append(f"palavra repetida muitas vezes: {repetidas[0]}")
    return sugestoes + sem_comprovacao(texto, texto_curriculo, habilidades)

def sem_comprovacao(texto, texto_curriculo, habilidades=()):
    """O que a mensagem afirma e o seu currículo não confirma. É o que mais pesa numa entrevista."""
    if not (texto_curriculo or "").strip():
        return []
    achados = []
    for anos in _ANOS.findall(texto):
        if not re.search(rf"\b{anos}\s+anos?\b", texto_curriculo):
            achados.append(f"diz {anos} anos de experiência, e o currículo não confirma")
    citadas = [h for h in habilidades if contem_palavra(texto, h) and not contem_palavra(texto_curriculo, h)]
    if citadas:
        achados.append(f"cita {', '.join(citadas[:5])}, que não está no currículo")
    return achados
