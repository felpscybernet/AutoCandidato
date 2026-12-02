"""Currículo adaptado a cada vaga, sem inventar nada: a única linha nova é o objetivo com o nome do cargo. O resto são as suas
próprias linhas, com as seções mais úteis para a vaga primeiro. A IA só escolhe a ordem, e o resultado é conferido linha por linha
antes de gerar o PDF. O currículo original nunca é alterado."""
import os
import re

from .utils import print_log, remover_acentos
import modules.analise_curriculo as analise_curriculo
import modules.candidaturas as cand_db
import modules.config_manager as config_mgr
import modules.documentos as documentos
import modules.ia_cliente as ia

PASTA = "curriculos_por_vaga"
_TITULO_DE_SECAO = re.compile(r"(?i)^(objetivos?|resumo|perfil|experi[eê]ncias?|forma[cç][aã]o|escolaridade|educa[cç][aã]o|cursos?|"
                              r"certifica[cç][oõ]es|habilidades|compet[eê]ncias|conhecimentos|idiomas|qualifica[cç][oõ]es|projetos|"
                              r"informa[cç][oõ]es)\b.{0,40}$")


def dividir_em_secoes(texto):
    """(linhas do cabeçalho, [(título, [linhas])]). O cabeçalho é o que vem antes da primeira seção: nome e contatos."""
    cabecalho, secoes = [], []
    for linha in (l.strip() for l in (texto or "").splitlines()):
        if not linha:
            continue
        if _TITULO_DE_SECAO.match(linha):
            secoes.append((linha, []))
        elif secoes:
            secoes[-1][1].append(linha)
        else:
            cabecalho.append(linha)
    return cabecalho, secoes

def _palavras(texto):
    return set(re.findall(r"\w{4,}", remover_acentos(texto or "").lower()))

def ordem_local(secoes, texto_vaga):
    """Sem IA: as seções com mais palavras em comum com o anúncio primeiro."""
    vaga = _palavras(texto_vaga)
    return sorted(range(len(secoes)), key=lambda i: -len(vaga & _palavras(" ".join([secoes[i][0], *secoes[i][1]]))))

def ordem_pela_ia(secoes, vaga):
    """A IA só devolve números: ela não tem como escrever nada no currículo. None se não vier uma ordem válida."""
    if not ia.ia_configurada():
        return None
    lista = "\n".join(f"{i}: {titulo} ({' / '.join(linhas)[:200]})" for i, (titulo, linhas) in enumerate(secoes))
    schema = {"type": "OBJECT", "properties": {"ordem": {"type": "ARRAY", "items": {"type": "INTEGER"}}}, "required": ["ordem"]}
    prompt = ("Ordene as seções de um currículo da mais útil para a menos útil para esta vaga. Devolva só os números das seções, "
              f"todos, sem repetir.\n\nVAGA:\n```\n{(vaga.get('texto') or '')[:3000]}\n```\n\nSEÇÕES:\n{lista}")
    try:
        ordem = ia.gerar_json([{"text": prompt}], schema, temperature=0, guardar=True, tarefa="triagem").get("ordem")
    except ia.IAErro as e:
        print_log(f"IA indisponível para ordenar o currículo ({e}). Usando a ordem pelas palavras do anúncio.")
        return None
    return ordem if isinstance(ordem, list) and sorted(ordem) == list(range(len(secoes))) else None

def adaptar(texto_cv, vaga):
    """As linhas do currículo para esta vaga, ou None se o texto do currículo não tiver seções reconhecíveis."""
    cabecalho, secoes = dividir_em_secoes(texto_cv)
    if len(secoes) < 2:
        return None
    ordem = ordem_pela_ia(secoes, vaga) or ordem_local(secoes, vaga.get("texto"))
    objetivo = f"Objetivo: {vaga['cargo']}" if vaga.get("cargo") else ""
    linhas = list(cabecalho) + ([objetivo] if objetivo else [])
    for indice in ordem:
        titulo, conteudo = secoes[indice]
        linhas += [titulo, *conteudo]
    return linhas if sem_invencao(texto_cv, linhas, objetivo) else None

def sem_invencao(texto_cv, linhas, objetivo=""):
    """Toda linha do original está no novo, uma vez só, e não há nada além delas e do objetivo."""
    original = sorted(l.strip() for l in (texto_cv or "").splitlines() if l.strip())
    return sorted(l for l in linhas if l != objetivo or l in original) == original

def _nome_seguro(texto):
    return re.sub(r"[^A-Za-z0-9]+", "_", remover_acentos(texto or "")).strip("_")[:40]

def _blocos_do_pdf(linhas, cabecalho):
    blocos = [("titulo" if i == 0 else "texto", linha) for i, linha in enumerate(linhas[:cabecalho])]
    for linha in linhas[cabecalho:]:
        blocos.append(("subtitulo" if _TITULO_DE_SECAO.match(linha) else "texto", linha))
    return blocos

def gerar_pdf(dados_perfil, vaga, texto_cv, pasta=None):
    """Gera o PDF desta vaga. Retorna o caminho, ou None se não der para adaptar: aí vale o currículo original."""
    linhas = adaptar(texto_cv, vaga)
    if not linhas:
        return None
    pasta = pasta or os.path.join(os.path.dirname(os.path.abspath(cand_db._caminho_db)), PASTA)
    os.makedirs(pasta, exist_ok=True)
    nome = "_".join(p for p in (_nome_seguro(dados_perfil.get("seu_primeiro_nome")), _nome_seguro(vaga.get("cargo")), _nome_seguro(vaga.get("empresa"))) if p)
    caminho = os.path.join(pasta, f"Curriculo_{nome or 'Vaga'}.pdf")
    documentos.escrever_pdf(caminho, _blocos_do_pdf(linhas, len(dividir_em_secoes(texto_cv)[0])), f"Currículo de {dados_perfil.get('seu_nome_completo', '')}")
    print_log(f"Currículo adaptado para a vaga: {os.path.basename(caminho)}.")
    return caminho

def aplicar(dados_perfil, vaga, texto_cv):
    """O perfil com o currículo adaptado, se a opção estiver ligada. Qualquer problema mantém o currículo original."""
    if not config_mgr.get_config().get("curriculo_por_vaga_ativo", False):
        return dados_perfil
    try:
        caminho = gerar_pdf(dados_perfil, vaga, texto_cv)
    except OSError as e:
        print_log(f"Não foi possível gerar o currículo da vaga ({e}). Vai o original.")
        return dados_perfil
    if caminho and not any(p.strip() for p in analise_curriculo.ler_pdf(caminho)):  # PDF que não dá para ler não vai para o recrutador
        print_log("O currículo gerado para a vaga saiu sem texto. Vai o original.")
        return dados_perfil
    return {**dados_perfil, "curriculo_path": caminho} if caminho else dados_perfil
