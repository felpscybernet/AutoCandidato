"""O post do dia também no X e no Facebook, sem robô e sem chave: o app abre a rede com o texto pronto, e quem publica é você.

- X: desde fevereiro de 2026 a API do X cobra por post e pede conta de desenvolvedor. O endereço oficial de compartilhar
  (x.com/intent/tweet) abre a caixa de postar já preenchida, de graça. O X aceita 280 caracteres e conta todo link como 23: vão as
  primeiras frases inteiras do post, as hashtags que couberem e o link da notícia.
- Facebook: a API do Facebook só publica em Páginas, nunca no perfil pessoal, e o endereço de compartilhar não aceita texto pronto.
  O app copia o post e abre o Facebook: você cola com Ctrl+V e clica em Publicar."""
import re
from urllib.parse import quote, urlencode

LIMITE_DO_X = 280
TAMANHO_DO_LINK_NO_X = 23  # O X troca todo link por um endereço t.co de 23 caracteres
ENDERECO_DO_X = "https://x.com/intent/tweet"
URL_DO_FACEBOOK = "https://www.facebook.com/"
_LINK = re.compile(r"https?://\S+")
_HASHTAG = re.compile(r"(?<![\w#])#\w+")
_FIM_DE_FRASE = re.compile(r"(?<=[.!?…])\s+")
# Faixas que o X conta como 1 caractere (twitter-text, versão 3). O resto, como emoji e reticências, conta 2.
_PESO_UM = ((0x0000, 0x10FF), (0x2000, 0x200D), (0x2010, 0x201F), (0x2032, 0x2037))


def tamanho_no_x(texto):
    """Os caracteres como o X conta: cada link vale 23, e o que não é letra latina comum (emoji, por exemplo) vale 2."""
    resto = _LINK.sub("", texto)
    return len(_LINK.findall(texto)) * TAMANHO_DO_LINK_NO_X + sum(1 if any(a <= ord(c) <= b for a, b in _PESO_UM) else 2 for c in resto)

def partes(texto):
    """(parágrafos do texto, link da notícia, hashtags) do post como ele está na caixa. O app monta o texto, o 'Fonte: ...' com o link
    e as hashtags em parágrafos separados; você pode ter editado, então nenhum deles é obrigatório."""
    corpo, link, hashtags = [], "", []
    for paragrafo in re.split(r"\n\s*\n", (texto or "").strip()):
        paragrafo = paragrafo.strip()
        if paragrafo.startswith("Fonte:"):
            link = link or next(iter(_LINK.findall(paragrafo)), "")
        elif paragrafo and not _HASHTAG.sub("", paragrafo).strip():
            hashtags += _HASHTAG.findall(paragrafo)
        elif paragrafo:
            corpo.append(paragrafo)
    return corpo, link, hashtags

def _juntar(paragrafos):
    return "\n\n".join(" ".join(frases) for frases in paragrafos if frases)

def _cortar(frase, limite):
    palavras = frase.split()
    while palavras and tamanho_no_x(" ".join(palavras)) > limite:
        palavras.pop()
    return " ".join(palavras)

def texto_para_x(texto):
    """O post no tamanho do X: as primeiras frases inteiras, as hashtags que couberem e, no fim, o link da notícia."""
    corpo, link, hashtags = partes(texto)
    fim = f"\n\n{link}" if link else ""
    espaco = LIMITE_DO_X - tamanho_no_x(fim)
    escolhidos = []
    for paragrafo in corpo:
        frases = []
        for frase in _FIM_DE_FRASE.split(paragrafo):
            if tamanho_no_x(_juntar(escolhidos + [frases + [frase]])) > espaco:
                break
            frases.append(frase)
        else:  # O parágrafo inteiro coube: tenta o próximo
            escolhidos.append(frases)
            continue
        escolhidos.append(frases)
        break
    resumo = _juntar(escolhidos)
    if not resumo and corpo:  # Nem a primeira frase cabe: corta na última palavra que cabe
        resumo = _cortar(corpo[0], espaco - 2) + "…"  # As reticências contam 2 no X
    tags = []
    for tag in hashtags:
        if tamanho_no_x("\n\n".join(p for p in (resumo, " ".join(tags + [tag])) if p)) <= espaco:
            tags.append(tag)
    return "\n\n".join(p for p in (resumo, " ".join(tags)) if p) + fim

def endereco_do_x(texto):
    """O endereço que abre a caixa de postar do X com o texto pronto. O X só publica quando você clica em Postar."""
    return f"{ENDERECO_DO_X}?{urlencode({'text': texto}, quote_via=quote)}"
