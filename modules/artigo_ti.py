"""Artigo técnico para o seu blog (dev.to, Hashnode, Medium, LinkedIn Artigos): a IA escreve um rascunho em Markdown sobre uma tecnologia,
com conceito geral e exemplo. O app só salva o arquivo; quem publica é você. Nunca usa o provedor pago."""
import os
import re
from datetime import datetime

from .utils import remover_acentos
import modules.apagar_dados as apagar_dados
import modules.ia_cliente as ia
import modules.post_linkedin as post_linkedin

PASTA = "artigos_ti"
SCHEMA = {"type": "OBJECT", "properties": {
    "titulo": {"type": "STRING"}, "texto": {"type": "STRING", "description": "O artigo em Markdown, com subtítulos (##) e blocos de código"},
    "tags": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Até 4, sem #"}}, "required": ["titulo", "texto", "tags"]}


def _prompt(tema, correcao=""):
    return (f"Escreva um artigo de blog, em português do Brasil, para quem está começando em TI, sobre: {tema}.\n"
            "Estrutura: o que é e para que serve, um exemplo prático curto (com código quando fizer sentido), erros comuns e um resumo. "
            "Entre 400 e 700 palavras, Markdown, tom simples e direto.\n"
            "REGRAS: use só conhecimento geral e correto sobre o assunto. NÃO invente experiência pessoal, empresa, cliente, cargo, número, "
            "estatística nem link. Não fale em 'no meu trabalho' nem 'na minha empresa'."
            + (f"\n{correcao}" if correcao else ""))

def escrever(tema):
    """(titulo, texto em Markdown, tags, avisos). Se a IA inventar vivência pessoal, tenta de novo uma vez e avisa se persistir."""
    correcao, avisos = "", []
    for _ in range(2):
        dados = ia.gerar_json([{"text": _prompt(tema, correcao)}], SCHEMA, temperature=0.6, timeout=120, tarefa="post", sem_reserva=True, prioridade=ia.P3)
        texto = (dados.get("texto") or "").strip()
        avisos = ["O texto fala de vivência pessoal que a IA não tem como saber: leia e tire antes de publicar."] if post_linkedin._VIVENCIA_INVENTADA.search(texto) else []
        if not avisos:
            break
        correcao = "CORRIJA: a versão anterior falava de experiência pessoal inventada. Escreva só conteúdo técnico geral."
    tags = [re.sub(r"\W", "", t) for t in (dados.get("tags") or [])][:4]
    return (dados.get("titulo") or tema).strip(), texto, [t for t in tags if t], avisos

def salvar(titulo, texto, tags, pasta=None):
    """Grava o .md (com o cabeçalho que dev.to e Hashnode entendem) na pasta artigos_ti dentro da pasta de dados. Devolve o caminho."""
    destino = os.path.join(pasta or apagar_dados.pasta_de_dados(), PASTA)
    os.makedirs(destino, exist_ok=True)
    nome = re.sub(r"[^a-z0-9]+", "-", remover_acentos(titulo).lower()).strip("-")[:60] or "artigo"
    caminho = os.path.join(destino, f"{datetime.now():%Y-%m-%d}-{nome}.md")
    cabecalho = f"---\ntitle: {titulo}\npublished: false\ntags: {', '.join(tags)}\n---\n\n"
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write(cabecalho + texto + "\n")
    return caminho
