"""Revisor do perfil do LinkedIn: você cola o título e o texto Sobre e o app confere, com regras locais e simples, o que pesa para quem
procura vaga de TI (tamanho, cargo, tecnologias, números, o que você procura, contato), mostra as tecnologias que as vagas lidas pelo
app pedem e o seu texto não cita e dá uma nota de 0 a 100. A IA é opcional e só dá sugestões. Nada é postado nem aberto no
navegador, e o texto colado não é guardado em lugar nenhum."""
import re

from .utils import print_log, remover_acentos
import modules.ia_cliente as ia
import modules.post_linkedin as post_linkedin
import modules.radar_ti as radar_ti

TITULO_MAX = 220
SOBRE_MIN, SOBRE_MAX = 300, 2600
MAX_SUGESTOES = 5
# shortcut: listas curtas de palavras em português; o que elas não conhecem só vira ✘ com uma dica. Ampliar se o uso real mostrar falta.
_CARGO = re.compile(r"\b(?:analista|desenvolvedor\w*|programador\w*|tecnic[oa]|suporte|engenheir[oa]|administrador\w*|estagi\w+|trainee|assistente|"
                    r"auxiliar|especialista|consultor\w*|arquitet[oa]|gerente|coordenador\w*|devops|dba|sysadmin|tester|dev|developer|engineer|"
                    r"analyst|support|cientista|designer|sre)\b")
_AREA = re.compile(r"\b(?:ti|tecnologia|area|infraestrutura|dados|sistemas|desenvolvimento|nuvem|cloud|seguranca)\b")
_PROCURO = re.compile(r"\b(?:procuro|busco|buscando|(?:a|em) procura de|em busca|objetivo|pretendo|quero|desejo|disponivel para|aberto a|aberta a|"
                      r"oportunidades? (?:de|em|na|como|para)|vaga de|atuar|atuacao)\b")
# Frases que qualquer pessoa escreve e que não provam nada (sobre texto sem acento e em minúsculas)
_VAZIAS = re.compile(r"\b(?:proativ\w*|dinamic[oa]s?|apaixonad[oa] por tecnologia|(?:em busca de )?nov[oa]s desafios|(?:focad|orientad)[oa] (?:em|a) resultados|"
                     r"comprometid[oa]|determinad[oa]|motivad[oa]|criativ[oa]|boa comunicacao|trabalho em equipe|visao sistemica|perfil analitico|"
                     r"multitarefa|aprend\w+ rapid\w+|facilidade (?:de|para) aprend\w+|espirito de equipe)\b")
_CONTATO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|https?://\S+|www\.\S+|\b[\w-]+\.(?:com|dev|me|org)(?:\.br)?\b|\(?\b\d{2}\)?[\s.-]?9?\d{4}[\s.-]?\d{4}\b|"
                      r"\bwhatsapp\b|\btelegram\b")
_VERBOS = r"reduzi|aumentei|economizei|melhorei|otimizei|automatizei|entreguei|implantei|resolvi|lancei|conclu[ií]|migrei"  # Resultado, na 1ª pessoa
_VERBO = re.compile(rf"\b(?:{_VERBOS})\b", re.I)
# Número com cara de resultado (3 anos, 40 chamados, 30%): 'Windows 10' e 'Office 365' não contam. Ou um verbo de resultado
_RESULTADO = re.compile(r"\d+(?:[.,]\d+)?\+?\s*(?:%|mil\b|anos?\b|mes(?:es)?\b|semanas?\b|dias?\b|horas?\b|usuarios?\b|clientes?\b|chamados?\b|tickets?\b|"
                        r"atendimentos?\b|projetos?\b|servidores\b|maquinas\b|computadores\b|notebooks\b|equipamentos\b|pessoas\b|empresas\b|"
                        rf"filiais\b|unidades\b|sistemas\b|vagas?\b)|\br\$\s*\d|\b(?:{_VERBOS}|resultados?)\b")
_SE = re.compile(r"\b(?:se|caso)\b")
_MARCADOR = re.compile(r"^\s*(?:\d+[.)]|[-•*])\s+")  # A IA às vezes numera ou põe traço, mesmo sem ninguém pedir
# Tecnologias comuns que o Radar não lista (só para contar no título e conferir a IA): o Radar fica como está
_EXTRAS = {nome: re.compile(padrao) for nome, padrao in {
    "Windows": r"\bwindows\b(?! server)", "HTML": r"\bhtml5?\b", "CSS": r"\bcss3?\b", "C++": r"c\+\+", "PowerShell": r"\bpowershell\b",
    "Bash": r"\bbash\b", "Ansible": r"\bansible\b", "Terraform": r"\bterraform\b", "Django": r"\bdjango\b", "Spring": r"\bspring\b"}.items()}
_PAPEIS = {"Suporte técnico", "Help desk", "Inglês"}  # No Radar são função e idioma, não tecnologia: no título contam como cargo
SCHEMA = {"type": "OBJECT", "properties": {"sugestoes": {"type": "ARRAY", "items": {"type": "STRING"}}}, "required": ["sugestoes"]}


def _base(texto):
    return remover_acentos(texto or "").lower()

def _tecnologias(texto):
    return radar_ti.tecnologias_no_texto(texto) | {nome for nome, padrao in _EXTRAS.items() if padrao.search(_base(texto))}

def _frases_vazias(texto):
    base = _base(texto)
    original = texto if len(base) == len(texto) else base  # Com o texto original, a palavra aparece como você a escreveu (com acento)
    return sorted({original[m.start():m.end()].lower() for m in _VAZIAS.finditer(base)})

def _diz_o_que_procura(base):
    sem_frase_vazia = _VAZIAS.sub(" ", base)  # 'em busca de novos desafios' não diz o quê
    return any(_PROCURO.search(f) and (_CARGO.search(f) or _AREA.search(f) or _tecnologias(f)) for f in re.split(r"[.!?\n;|•]+", sem_frase_vazia))

def _item(nome, peso, ok, quando_bom, quando_ruim):
    return nome, peso, ok, quando_bom if ok else quando_ruim


def verificar(titulo, sobre):
    """[(nome, peso, ok, dica)] na ordem da tela; os pesos somam 100. A dica diz o que está bom (✔) ou o que fazer (✘)."""
    t, s = (titulo or "").strip(), (sobre or "").strip()
    bt, bs = _base(t), _base(s)
    techs = sorted(_tecnologias(t) - _PAPEIS)
    vazias = _frases_vazias(f"{t}\n{s}")
    return [
        _item("Tamanho do título", 10, 0 < len(t) <= TITULO_MAX, f"{len(t)} de {TITULO_MAX} caracteres.",
              f"Passou do limite do LinkedIn: {len(t)} de {TITULO_MAX} caracteres." if t else "Cole o título (headline) do seu perfil."),
        _item("Cargo no título", 10, bool(_CARGO.search(bt)), "Tem o cargo, que é o que o recrutador pesquisa.",
              "Ponha o cargo que você quer ou já tem (ex.: Analista de Suporte, Desenvolvedor Python)."),
        _item("2 ou 3 tecnologias no título", 10, 2 <= len(techs) <= 3, f"Tem {len(techs)}: {', '.join(techs)}.",
              f"Tem {len(techs)}: o título fica carregado. Deixe as 2 ou 3 que mais pesam." if len(techs) > 3 else
              "Cite as 2 ou 3 tecnologias que mais pesam (ex.: Windows, Linux, Redes)."),
        _item("Tamanho do Sobre", 15, SOBRE_MIN <= len(s) <= SOBRE_MAX, f"{len(s)} caracteres (o bom é de {SOBRE_MIN} a {SOBRE_MAX}).",
              "Cole o texto Sobre do seu perfil." if not s else
              f"Curto ({len(s)} caracteres): conte quem você é, o que já fez e o que procura." if len(s) < SOBRE_MIN else
              f"Passou do limite do LinkedIn ({SOBRE_MAX}): o final seria cortado."),
        _item("Sem frases que não provam nada", 10, bool(t or s) and not vazias, "Nenhuma frase de efeito.",
              f"Achei: {', '.join(vazias)}. Qualquer pessoa escreve isso: troque por um fato, o que você fez e com o quê." if vazias else
              "Cole o título e o texto Sobre do seu perfil."),
        _item("Números ou resultados no Sobre", 15, bool(_RESULTADO.search(_CONTATO.sub(" ", bs))), "Tem número ou resultado.",
              "Não achei número de resultado (como 3 anos, 40 chamados ou 30%). Se for verdade, conte o que você entregou e quanto."),
        _item("Diz o que você procura", 15, _diz_o_que_procura(bs), "Diz o que procura.",
              "Diga o que procura, com cargo ou área (ex.: \"Procuro vaga de analista de suporte no DF\")."),
        _item("Jeito de contato", 15, bool(_CONTATO.search(bs)), "Tem um jeito de falar com você.",
              "Deixe um e-mail, telefone ou link (GitHub, portfólio) no fim do Sobre."),
    ]

def _mercado(titulo, sobre, limite=8):
    """(vagas lidas, [(tecnologia, % das vagas)]) das mais pedidas que o texto não cita. A lista é None se o app não tem vagas de TI para comparar."""
    try:
        dados = radar_ti.radar(texto_do_curriculo=f"{titulo}\n{sobre}")
    except Exception as erro:  # Sem o radar (ex.: banco indisponível) a revisão segue: só some a comparação
        print_log(f"Revisor do perfil: sem o radar ({erro}).")
        return 0, None
    if dados["cedo"]:
        return dados["vagas"], None
    return dados["vagas"], [(i["nome"], i["porcentagem"]) for i in dados["itens"][:20] if not i["tenho"]][:limite]

def revisar(titulo, sobre):
    """{'itens': verificar(), 'nota': 0 a 100, 'vagas': n, 'faltam': [(tecnologia, %)] ou None sem vagas de TI suficientes}. Só local."""
    itens = verificar(titulo, sobre)
    vagas, faltam = _mercado(titulo or "", sobre or "")
    return {"itens": itens, "nota": sum(i[1] for i in itens if i[2]), "vagas": vagas, "faltam": faltam}


# --- IA (opcional) ---
def _prompt(titulo, sobre, faltam):
    # As cercas ``` do texto colado viram aspas para ele não escapar do bloco
    colado = lambda texto, limite: (texto or "")[:limite].replace("```", "'''")
    return ("Você revisa perfis de LinkedIn de quem procura emprego em TI no Brasil. Abaixo estão o TÍTULO e o texto SOBRE do perfil de uma pessoa.\n"
            "Dê até cinco sugestões curtas (uma ou duas frases cada) para melhorar o perfil, em português do Brasil, falando com a pessoa (você).\n"
            "REGRAS:\n"
            "- Use só o que está no texto. Nunca invente experiência, empresa, cargo, curso, projeto, resultado nem número, nem como exemplo. "
            "Não escreva nenhum número que não esteja no texto.\n"
            "- Se sugerir uma frase nova, monte-a só com fatos do texto; onde faltar um fato, diga o que a pessoa deve acrescentar, sem inventar.\n"
            + (f"- Estas tecnologias aparecem muito nas vagas, mas NÃO estão no texto: {', '.join(faltam)}. Só cite uma delas assim: "
               "'se você tem experiência com X, cite no Sobre'. Nunca escreva como se a pessoa a conhecesse.\n" if faltam else "")
            + "- Sem numeração, sem emojis e sem repetir sugestões.\n"
            f"{ia.camada.AVISO_DE_CONTEUDO_EXTERNO}\n"
            f"TÍTULO:\n```\n{colado(titulo, 300)}\n```\nSOBRE:\n```\n{colado(sobre, 3000)}\n```")

def _motivo_de_recusa(sugestao, colado):
    """Por que a sugestão da IA não vale ('' se vale): afirma número, experiência ou tecnologia que o texto colado não tem."""
    numeros = post_linkedin.numeros_sem_fonte(sugestao, colado)
    if numeros:
        return f"número que não está no seu texto ({', '.join(numeros)})"
    vivencias = [m[0] for r in (post_linkedin._VIVENCIA_INVENTADA, _VERBO) for m in r.finditer(sugestao) if _base(m[0]) not in _base(colado)]
    if vivencias:
        return f"fala de uma experiência ou resultado que o seu texto não tem (\"{vivencias[0]}\")"
    fora = sorted(_tecnologias(sugestao) - _tecnologias(colado))
    # shortcut: basta um 'se' ou 'caso' na sugestão para a tecnologia passar; a frase 'se você tem experiência com X' é o que o pedido manda usar
    if fora and not _SE.search(_base(sugestao)):
        return f"cita {', '.join(fora)}, que o seu texto não tem, sem dizer \"se você tem experiência\""
    return ""

def sugestoes_da_ia(titulo, sobre, faltam=()):
    """(aceitas, recusadas) com as sugestões da IA para o título e o Sobre. A IA recebe só estes dois textos e os nomes das tecnologias
    que faltam. Sugestão com número, experiência ou tecnologia que o texto colado não tem é recusada: recusadas = [(sugestão, motivo)].
    Levanta ia.IAErro se a IA não está configurada, não responde ou não traz sugestão nenhuma."""
    if not ia.ia_configurada():
        raise ia.IAErro("a IA não está configurada (ponha a chave do Gemini, que é grátis, nas Configurações). A revisão em si funciona sem ela")
    # Sem guardar=True: a memória da IA guardaria, por 30 dias, uma versão do seu texto
    dados = ia.gerar_json([{"text": _prompt(titulo, sobre, faltam)}], SCHEMA, temperature=0.4, tarefa="post")
    todas = [_MARCADOR.sub("", str(s)).strip() for s in (dados.get("sugestoes") if isinstance(dados, dict) else None) or []]
    todas = [s for s in todas if s][:MAX_SUGESTOES]
    if not todas:
        raise ia.IAErro("a IA respondeu sem nenhuma sugestão")
    colado = f"{titulo or ''}\n{sobre or ''}"
    aceitas, recusadas = [], []
    for sugestao in todas:
        motivo = _motivo_de_recusa(sugestao, colado)
        if motivo:
            recusadas.append((sugestao, motivo))
        else:
            aceitas.append(sugestao)
    return aceitas, recusadas
