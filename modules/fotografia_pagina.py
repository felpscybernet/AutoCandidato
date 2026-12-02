"""Fotografia limpa da página real (WhatsApp Web ou LinkedIn) quando uma automação falha. A estrutura fica (tags, papéis, classes, ícones e os
rótulos da própria interface, como 'Anexar' e 'Publicar'), mas todo texto vira 'x', todo número vira '0' e imagens, links, estilos e scripts
saem. As partes isoladas da página (shadow DOM) entram também. É o que mostra como a página de verdade está montada, para ajustar o robô e
virar caso de teste, sem guardar mensagens, nomes ou telefones. Os arquivos ficam na pasta diagnosticos, que não vai para o GitHub."""
import os
import re
from datetime import datetime

from .utils import print_log

PASTA = "diagnosticos"
MAX_POR_SITE = 15  # As mais antigas de cada site são apagadas

JS_FOTOGRAFIA = r"""
const UI = /^(anexar|enviar|pesquisar|buscar|menu|mais op[cç][oõ]es|conversas?|mensagem|digite uma mensagem.*|emojis.*|figurinhas|lida|entregue|enviada|pendente|
voltar|fechar|publicar|come[cç]ar publica[cç][aã]o|comece uma publica[cç][aã]o|criar (uma )?publica[cç][aã]o|editor de texto.*|foto|v[ií]deo|documento|c[aâ]mera|
[aá]udio|mensagem de voz|reproduzir.*|pausar|marcar como n[aã]o lida|nova conversa|perfil|attach|send|search|close|post|start a post|create a post|read|delivered|
sent|pending|voice message|play|pause)$/i;
const ATRIBUTOS = /^(id|class|role|data-testid|data-icon|data-tab|data-id|contenteditable|tabindex|dir|type|title|placeholder|data-pre-plain-text|aria-[\w-]+)$/;
const ROTULOS = /^(aria-label|title|placeholder|aria-placeholder|aria-description|aria-valuetext|aria-roledescription)$/;
const PULAR = new Set(['SCRIPT', 'STYLE', 'LINK', 'META', 'NOSCRIPT', 'IFRAME', 'TEMPLATE', 'CANVAS', 'VIDEO', 'AUDIO', 'SOURCE', 'OBJECT', 'EMBED']);
const limpar = t => t.replace(/[0-9]/g, '0').replace(/[^\s0-9.,;:!?()\[\]{}\-_\/\\|@#%&*+=<>'"]/gu, 'x');
const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
function serializar(no, profundidade) {
  if (profundidade > 90) return '';
  if (no.nodeType === 3) return esc(limpar(no.nodeValue));
  if (no.nodeType !== 1 || PULAR.has(no.tagName)) return '';
  const tag = no.tagName.toLowerCase();
  let atributos = '';
  for (const a of Array.from(no.attributes)) {
    if (!ATRIBUTOS.test(a.name)) continue;
    let valor = a.value;
    if (ROTULOS.test(a.name) || a.name === 'data-pre-plain-text') valor = UI.test(valor.trim()) ? valor : limpar(valor);
    else valor = valor.replace(/[0-9]/g, '0');
    atributos += ` ${a.name}="${esc(valor)}"`;
  }
  if (tag === 'img' || tag === 'svg' || tag === 'input' || tag === 'textarea') return `<${tag}${atributos}></${tag}>`;
  let dentro = '';
  if (no.shadowRoot) dentro += `<template shadowrootmode="open">${Array.from(no.shadowRoot.childNodes).map(f => serializar(f, profundidade + 1)).join('')}</template>`;
  dentro += Array.from(no.childNodes).map(f => serializar(f, profundidade + 1)).join('');
  return `<${tag}${atributos}>${dentro}</${tag}>`;
}
return '<!doctype html>\n' + serializar(document.documentElement, 0);
""".replace("|\n", "|")


def _nome_seguro(texto):
    return re.sub(r"[^a-z0-9]+", "_", (texto or "falha").lower())[:40].strip("_") or "falha"

def _apagar_antigas(pasta, site):
    arquivos = sorted(f for f in os.listdir(pasta) if f.startswith(f"{site}_") and f.endswith(".html"))
    for antigo in arquivos[:-MAX_POR_SITE]:
        try:
            os.remove(os.path.join(pasta, antigo))
        except OSError:
            pass

def fotografar(driver, site, motivo, pasta=None):
    """Salva a fotografia limpa da página aberta no Chrome do robô. Retorna o caminho do arquivo, ou None se não deu para ler a página."""
    pasta = pasta or PASTA
    try:
        html = driver.execute_script(JS_FOTOGRAFIA)
    except Exception as e:  # A fotografia nunca atrapalha o robô
        print_log(f"{site.capitalize()}: não deu para fotografar a página ({e.__class__.__name__}).")
        return None
    if not html:
        return None
    os.makedirs(pasta, exist_ok=True)
    agora = datetime.now()
    caminho = os.path.join(pasta, f"{site}_{agora:%Y%m%d_%H%M%S}_{_nome_seguro(motivo)}.html")
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write(f"<!-- {site}: {motivo} ({agora:%d/%m/%Y %H:%M}). Página real limpa: textos viraram x e números viraram 0. -->\n{html}")
    _apagar_antigas(pasta, site)
    print_log(f"{site.capitalize()}: fotografia limpa da página guardada em {caminho} (para ajustar o robô; sem mensagens nem nomes).")
    return caminho
