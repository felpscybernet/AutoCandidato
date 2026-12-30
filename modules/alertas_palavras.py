"""Aviso de vaga por palavra-chave: você escreve o que importa (uma ferramenta, um cargo, uma cidade) e, quando uma vaga nova lida pelos sites, pelas
newsletters, pelas agências ou pelos alertas do LinkedIn trouxer essa palavra, o aviso vai para o celular na hora, sem esperar a prioridade da vaga.
Uma regra por linha ou por vírgula; "a + b" exige as duas palavras na mesma vaga. Só avisa: o app nunca se inscreve por causa de um aviso.
As regras e os últimos avisos ficam no banco do app, só neste computador. Sem IA e sem internet."""
import json
import re
from datetime import datetime

from .utils import contem_palavra, print_log, remover_acentos
import modules.candidaturas as cand_db
import modules.notificacoes as notificacoes

CHAVE_REGRAS = "alertas_palavras:regras"
CHAVE_HISTORICO = "alertas_palavras:historico"
PREFIXO_DIA = "alertas_palavras:dia:"
MAX_REGRAS = 20
MAX_PALAVRAS_POR_REGRA = 4
TAMANHO_MIN, TAMANHO_MAX = 2, 40  # Letras de cada palavra
MAX_ESCRITAS_POR_VEZ = 40  # Pedaços de um texto colado: o resto é ignorado
MAX_AVISOS_POR_DIA = 10  # Passou disso, a vaga só entra no histórico: o celular não vira uma chuva de avisos
MAX_HISTORICO = 30
MAX_LINK_GUARDADO = 1000  # Link maior que isso não é guardado: cortar levaria para a vaga errada
FORMATO_QUANDO = "%Y-%m-%d %H:%M"


def normalizar(texto):
    """Minúsculas, sem acento e com espaços simples: 'Gerência  de Redes' vira 'gerencia de redes'."""
    return re.sub(r"\s+", " ", remover_acentos(str(texto or "")).lower()).strip()


def limpar_regra(texto):
    """Como a regra fica na lista: a grafia que você usou, com espaços simples e ' + ' entre as palavras."""
    partes = (re.sub(r"\s+", " ", parte).strip() for parte in str(texto or "").split("+"))
    return " + ".join(p for p in partes if p)


def palavras_da_regra(regra):
    """As palavras da regra já normalizadas (sem as vazias)."""
    return [p for p in (normalizar(parte) for parte in str(regra or "").split("+")) if p]


def erro_da_regra(regra):
    """O motivo de a regra não servir, ou '' se serve."""
    palavras = palavras_da_regra(regra)
    if not palavras:
        return "escreva pelo menos uma palavra."
    if len(palavras) > MAX_PALAVRAS_POR_REGRA:
        return f"use no máximo {MAX_PALAVRAS_POR_REGRA} palavras juntas (a + b + c)."
    if any(len(p) < TAMANHO_MIN for p in palavras):
        return f"cada palavra precisa de pelo menos {TAMANHO_MIN} letras."
    if any(len(p) > TAMANHO_MAX for p in palavras):
        return f"cada palavra pode ter no máximo {TAMANHO_MAX} letras."
    return ""


def _lista(chave):
    try:
        valor = json.loads(cand_db.meta_obter(chave) or "[]")
    except ValueError:
        return []
    return valor if isinstance(valor, list) else []


def regras():
    """As regras da lista, na ordem em que foram escritas."""
    return [r for r in _lista(CHAVE_REGRAS) if isinstance(r, str) and not erro_da_regra(r)][:MAX_REGRAS]  # Regra mexida à mão no banco e fora das regras não avisa


def adicionar(texto):
    """Põe na lista as regras escritas (separadas por vírgula, ponto e vírgula ou linha). Devolve (quantas entraram, a frase para a tela)."""
    atuais = regras()
    chaves = {normalizar(limpar_regra(r)) for r in atuais}
    entraram, recusas = [], []
    for bruto in re.split(r"[,;\n]+", str(texto or ""))[:MAX_ESCRITAS_POR_VEZ]:
        regra = limpar_regra(bruto)
        if not regra:
            continue
        erro = erro_da_regra(regra)
        if erro:
            recusas.append(f"“{regra[:30]}”: {erro}")
        elif normalizar(regra) in chaves:
            recusas.append(f"“{regra}” já está na lista.")
        elif len(atuais) + len(entraram) >= MAX_REGRAS:
            recusas.append(f"A lista já tem {MAX_REGRAS} regras: tire alguma antes de pôr outra.")
            break
        else:
            entraram.append(regra)
            chaves.add(normalizar(regra))
    if entraram:
        cand_db.meta_salvar(CHAVE_REGRAS, json.dumps(atuais + entraram, ensure_ascii=False))
    if not entraram and not recusas:
        recusas.append("Escreva uma palavra, como zabbix ou suporte + brasília.")
    frases = ([f"✔ Entrou na lista: {', '.join(entraram)}."] if entraram else []) + recusas
    return len(entraram), " ".join(frases)


def remover(regra):
    """Tira a regra da lista (a grafia não importa). Devolve False se ela não estava lá."""
    alvo = normalizar(limpar_regra(regra))
    atuais = regras()
    restantes = [r for r in atuais if normalizar(limpar_regra(r)) != alvo]
    if len(restantes) == len(atuais):
        return False
    cand_db.meta_salvar(CHAVE_REGRAS, json.dumps(restantes, ensure_ascii=False))
    return True


def regras_que_casam(texto, lista=None):
    """As regras que o texto cumpre inteiras (em 'a + b' as duas palavras têm de aparecer). Palavra inteira: 'sql' não aparece em 'mysql' (escreva as duas)."""
    alvo = normalizar(texto)
    casam = []
    for regra in regras() if lista is None else lista:
        palavras = palavras_da_regra(regra)
        if palavras and all(contem_palavra(alvo, p) for p in palavras):
            casam.append(regra)
    return casam


def _identidade(vaga):
    """Quem a vaga é, para avisar uma vez só: o link ou, sem link, o cargo com a empresa."""
    return str(vaga.get("link") or f"{vaga.get('cargo') or ''}|{vaga.get('empresa') or ''}").strip().strip("|")[:MAX_LINK_GUARDADO]


def _texto_do_aviso(vaga, quais):
    linhas = [(vaga.get("cargo") or "Vaga") + (f" — {vaga['empresa']}" if vaga.get("empresa") else ""), str(vaga.get("local") or ""),
              f"Casou com: {', '.join(quais)}", f"({vaga.get('origem') or 'site'})", str(vaga.get("link") or "")]
    return "\n".join(linha for linha in linhas if linha)


def historico():
    """Os últimos avisos, do mais novo para o mais antigo (cada um: id, quando, cargo, empresa, origem, link, palavras, avisada)."""
    return [h for h in _lista(CHAVE_HISTORICO) if isinstance(h, dict) and h.get("id")]


def quando_na_tela(entrada):
    """'dd/mm HH:MM' do aviso, ou '' se a data guardada não serve."""
    try:
        return datetime.strptime(str(entrada.get("quando")), FORMATO_QUANDO).strftime("%d/%m %H:%M")
    except ValueError:
        return ""


def avisar(vagas, momento=None):
    """Confere as vagas novas contra as regras e avisa o celular das que casam (no máximo MAX_AVISOS_POR_DIA por dia; as outras só ficam no histórico).
    Cada vaga é avisada uma vez só. Devolve as entradas do histórico que nasceram agora."""
    lista = regras()
    if not lista:
        return []
    momento = momento or datetime.now()
    antigas = historico()
    vistas = {h["id"] for h in antigas}
    dia = PREFIXO_DIA + momento.strftime("%Y-%m-%d")
    enviados = int(cand_db.meta_obter(dia, 0) or 0)
    novas = []
    for vaga in vagas or []:
        if not isinstance(vaga, dict):
            continue
        identidade = _identidade(vaga)
        if not identidade or identidade in vistas:
            continue
        quais = regras_que_casam(f"{vaga.get('cargo') or ''}\n{vaga.get('texto') or ''}", lista)
        if not quais:
            continue
        vistas.add(identidade)
        avisada = False
        if enviados < MAX_AVISOS_POR_DIA:
            # shortcut: a vaga que também é "muito boa" (prioridade máxima) chega nos dois avisos; juntar só se isso incomodar
            try:
                avisada = bool(notificacoes.notificar(f"🔔 Vaga com {', '.join(quais[:3])}", _texto_do_aviso(vaga, quais), chave=f"alerta_palavra:{identidade}"))
            except Exception as erro:  # O aviso falhou: a vaga fica no histórico e as outras seguem
                print_log(f"Aviso por palavra-chave: não consegui avisar ({type(erro).__name__}).")
            enviados += 1 if avisada else 0
        link = str(vaga.get("link") or "")
        novas.append({"id": identidade, "quando": momento.strftime(FORMATO_QUANDO), "cargo": str(vaga.get("cargo") or "")[:120],
                      "empresa": str(vaga.get("empresa") or "")[:80], "origem": str(vaga.get("origem") or "")[:40],
                      "link": link if len(link) <= MAX_LINK_GUARDADO else "", "palavras": quais, "avisada": avisada})
    if novas:
        cand_db.meta_salvar(CHAVE_HISTORICO, json.dumps((novas[::-1] + antigas)[:MAX_HISTORICO], ensure_ascii=False))
        cand_db.meta_salvar(dia, enviados)
    return novas


def resumo():
    """Uma frase com o estado: quantas regras e quantos avisos nos últimos registros."""
    n, h = len(regras()), len(historico())
    return (f"{n} regra(s) na lista" if n else "Nenhuma regra ainda") + (f" · {h} vaga(s) casaram nos últimos registros" if h else "")
