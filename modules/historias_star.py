"""Minhas histórias para entrevista (método STAR). Em entrevista de TI vem sempre a pergunta de comportamento (“conte uma situação em que você...”) e quem não preparou
trava. O STAR organiza a resposta em Situação, Tarefa, Ação e Resultado. Aqui ficam as histórias REAIS de quem usa o app (no máximo 30, numa só chave do banco, só neste
computador): o app confere a estrutura de cada uma com regras simples e sem IA, monta o roteiro falado de uns 2 minutos e ensaia com 40 perguntas típicas de 10 competências.
A revisão é uma heurística: olha palavras, não entende o sentido, e nada do que ela diz impede de salvar. O app nunca escreve nem inventa o conteúdo de uma história."""
import json
import random
import re
import threading
from collections import namedtuple

import modules.candidaturas as cand_db
import modules.pitch_ti as pitch
from .utils import linha_unica, remover_acentos

TITULO = "⭐ Minhas histórias para entrevista (STAR)"  # O mesmo na janela e no celular; o emoji não pode ser o de outra função
CHAVE = "historias_star"  # A única chave do banco: um JSON com a lista das histórias e o próximo número
MAX_HISTORIAS, MAX_TITULO, MAX_PARTE, MAX_ENSAIOS = 30, 80, 700, 9999
PALAVRAS_MIN, PALAVRAS_MAX = 90, 300  # Do roteiro falado: de uns 40 s a uns 2 min 20 s, a 130 palavras por minuto
ICONES = {"ok": "✅", "aviso": "⚠"}
SEM_COMPETENCIA = "(escolha a competência)"
PREENCHA = pitch.PREENCHA  # No lugar da parte que ficou em branco no roteiro
AVISO = "Escreva só o que de fato aconteceu com você. Não ponha nomes de colegas, pacientes ou clientes. Fica só neste app; só sai se você copiar."
COMO_FUNCIONA = ("O método STAR organiza a resposta a “conte uma situação em que você...” em quatro partes: Situação (o contexto), Tarefa (o que era seu para resolver), "
                 "Ação (o que VOCÊ fez) e Resultado (o que mudou). Guarde até 30 histórias reais, de preferência uma para cada uma das 10 competências que mais caem em entrevista. "
                 "O app confere cada história, monta o roteiro para falar em uns 2 minutos e ensaia com perguntas típicas: você tenta responder em voz alta e só depois olha a sua história.")
JA_EXISTE = ("Já existem no app: Ensaio do pitch de 1 minuto (o “fale sobre você”), Explique em 20 segundos (conceitos de TI), Perguntas para o recrutador e Treinar entrevista "
             "(com IA, pela página Candidaturas). Esta função cuida das perguntas de comportamento, com as suas histórias reais.")
LIMITES = ("A revisão usa regras simples (heurísticas) que olham palavras, sem IA e sem internet: ela não entende o sentido e pode errar para os dois lados, e nada do que diz impede "
           "de salvar. As 40 perguntas são exemplos típicos escritos de memória, não de uma empresa em especial. As histórias ficam só no banco deste app, neste computador.")

Parte = namedtuple("Parte", "chave nome com_artigo dica minimo")  # minimo: palavras que a revisão espera
PARTES = (Parte("situacao", "Situação", "A Situação", "Onde e quando foi e qual era o problema ou o contexto. Sem nomes de pessoas.", 8),
          Parte("tarefa", "Tarefa", "A Tarefa", "O que era seu para resolver, ou o que precisava ser feito.", 5),
          Parte("acao", "Ação", "A Ação", "O que VOCÊ fez, passo a passo (“eu analisei...”, “eu criei...”). É a parte que o entrevistador mais quer ouvir.", 15),
          Parte("resultado", "Resultado", "O Resultado", "O que mudou depois: um número, um tempo, uma quantidade ou algo que dá para observar. Se deu errado, diga o que você aprendeu.", 6))
CAMPOS = tuple(p.chave for p in PARTES)
LIGACOES = {"situacao": "Na época, a situação era esta:", "tarefa": "O que eu precisava fazer:", "acao": "O que eu fiz:", "resultado": "No fim, o resultado foi este:"}

Competencia = namedtuple("Competencia", "id nome quer perguntas")  # quer: o que o entrevistador quer saber, em uma frase
COMPETENCIAS = (
    Competencia("problema", "Resolver um problema técnico difícil",
                "Ver como você investiga: se segue um caminho (olha os registros, testa uma hipótese de cada vez) e sabe a hora de pedir ajuda, em vez de tentar tudo ao acaso.",
                ("Conte sobre o problema técnico mais difícil que você já resolveu. Como você chegou à causa?",
                 "Fale de uma vez em que você não sabia por onde começar a resolver um defeito. O que você fez?",
                 "Já aconteceu de um problema voltar depois de você achar que tinha resolvido? Conte como lidou com isso.",
                 "Descreva uma situação em que você precisou investigar uma falha com poucas informações.")),
    Competencia("pressao", "Trabalhar sob pressão e prazo curto",
                "Entender se você mantém a calma, decide o que vem primeiro e entrega, ou avisa a tempo, quando o prazo aperta.",
                ("Conte uma situação em que você teve de resolver algo com muito pouco tempo.",
                 "Como você reage quando tudo parece urgente ao mesmo tempo? Dê um exemplo real.",
                 "Fale de um prazo apertado que você cumpriu. O que você fez para conseguir?",
                 "Já houve um prazo que você não conseguiu cumprir? O que você fez?")),
    Competencia("cliente", "Atender usuário ou cliente difícil",
                "Ver se você escuta, mantém o respeito e resolve ou encaminha o problema mesmo com alguém irritado ou sem paciência.",
                ("Conte sobre um usuário (ou cliente) muito irritado que você atendeu. Como foi?",
                 "Já atendeu alguém que não aceitava a sua explicação? O que você fez?",
                 "Descreva uma vez em que o pedido do usuário não podia ser atendido. Como você explicou?",
                 "Fale de um atendimento que começou mal e terminou bem.")),
    Competencia("erro", "Errar e aprender com isso",
                "Saber se você assume o erro com honestidade, corrige o estrago e muda alguma coisa para não repetir.",
                ("Conte sobre um erro seu no trabalho. O que aconteceu e o que você fez depois?",
                 "Já derrubou ou estragou algo sem querer (um serviço, uma configuração, um arquivo)? Como lidou com isso?",
                 "O que você mudou na sua forma de trabalhar depois de um erro?",
                 "Fale de uma vez em que você percebeu, no meio do trabalho, que estava fazendo errado.")),
    Competencia("equipe", "Trabalhar em equipe e lidar com conflito com colega",
                "Ver como você divide o trabalho, conversa e resolve diferenças sem procurar culpados.",
                ("Conte sobre uma vez em que você discordou de um colega. Como resolveram?",
                 "Fale de um trabalho em equipe de que você se orgulha. Qual foi a sua parte?",
                 "Já precisou trabalhar com alguém difícil de lidar? O que você fez?",
                 "Conte uma situação em que você ajudou um colega que estava com dificuldade.")),
    Competencia("aprender", "Aprender algo novo rápido",
                "Saber como você aprende sozinho: onde busca, como pratica e em quanto tempo consegue ser útil.",
                ("Conte sobre algo novo que você teve de aprender em pouco tempo.",
                 "Como você aprendeu uma ferramenta ou tecnologia sem ninguém para ensinar?",
                 "Fale de uma vez em que você teve de aprender algo no meio de um problema real.",
                 "Qual foi a última coisa técnica que você aprendeu e como foi o seu caminho?")),
    Competencia("iniciativa", "Tomar iniciativa e melhorar um processo",
                "Ver se você enxerga o que pode melhorar e age sem esperar que alguém mande.",
                ("Conte sobre uma vez em que você melhorou algo sem ninguém ter pedido.",
                 "Já automatizou ou simplificou uma tarefa repetitiva? Como foi?",
                 "Fale de uma ideia sua que mudou a forma como a equipe trabalhava.",
                 "Descreva uma situação em que você viu um problema chegando e agiu antes de ele acontecer.")),
    Competencia("prioridades", "Organizar várias prioridades ao mesmo tempo",
                "Entender como você decide o que vem primeiro e como avisa os outros quando não dá para fazer tudo.",
                ("Como você organiza o seu dia quando chegam vários chamados ao mesmo tempo? Dê um exemplo real.",
                 "Conte uma vez em que dois pedidos urgentes chegaram juntos. O que você fez?",
                 "Já precisou dizer “agora não” a alguém por falta de tempo? Como foi?",
                 "Fale de um período em que você cuidava de várias tarefas ao mesmo tempo. Como se organizou?")),
    Competencia("seguranca", "Cuidar de segurança e de dados de terceiros",
                "Ver se você leva a sério senhas, acessos e dados de outras pessoas, e se sabe o que fazer quando algo parece errado.",
                ("Conte sobre uma vez em que você cuidou de dados ou acessos de outras pessoas. Que cuidados você teve?",
                 "Já recebeu um pedido que parecia golpe, ou que pedia um acesso sem autorização? O que você fez?",
                 "Fale de uma situação em que você disse “não” por causa da segurança.",
                 "Como você lida com informações que não podem sair dali (de pacientes, de clientes ou da empresa)?")),
    Competencia("explicar", "Explicar algo técnico para quem não é de TI",
                "Saber se você traduz o técnico em palavras simples, sem fazer a pessoa se sentir pequena.",
                ("Conte sobre uma vez em que você explicou algo técnico para quem não entendia de TI.",
                 "Como você explicaria a um usuário por que o sistema ou a internet caiu?",
                 "Fale de uma explicação que não funcionou e como você a refez.",
                 "Já treinou alguém para usar uma ferramenta nova? Como foi?")),
)
_POR_ID = {c.id: c for c in COMPETENCIAS}
PERGUNTAS = tuple((c.id, texto) for c in COMPETENCIAS for texto in c.perguntas)  # 40: o número da pergunta é a posição aqui

# Uma história inventada, só para mostrar como fica (nunca vai para o banco)
EXEMPLO = {"id": 0, "titulo": "Servidor de arquivos lento de manhã", "competencia": "problema", "ensaios": 0, "alterada_em": "",
           "situacao": "Numa empresa fictícia de contabilidade, o servidor de arquivos ficava muito lento todas as manhãs. Os 20 funcionários levavam minutos para abrir uma planilha e a reclamação era geral.",
           "tarefa": "Eu era o único técnico de TI da empresa e precisava descobrir a causa e resolver antes do fechamento do mês, que seria na semana seguinte.",
           "acao": "Comecei olhando o uso do disco e da memória do servidor nos horários de lentidão. Percebi que o disco estava com 95% de uso e que um backup rodava justamente às 8h. "
                   "Movi os arquivos antigos para outro volume, mudei o horário do backup para a madrugada e configurei um alerta para avisar quando o disco passasse de 80%. "
                   "Depois, expliquei ao gerente o que tinha acontecido.",
           "resultado": "A lentidão acabou: abrir uma planilha passou de uns 3 minutos para menos de 5 segundos, e as reclamações pararam. "
                        "O alerta já avisou duas vezes que o disco estava enchendo, antes de o problema voltar."}


class ErroHistoria(ValueError):
    """O que está errado ao salvar ou editar, já em português para quem usa (a mensagem vai direto para a tela)."""


def competencia(id_):
    try:
        return _POR_ID[id_]
    except (KeyError, TypeError):
        raise ValueError("competência inválida") from None


def pergunta(numero):
    """(competência, texto) da pergunta de número 0 a 39; qualquer outra coisa é ValueError."""
    if not isinstance(numero, int) or isinstance(numero, bool) or not 0 <= numero < len(PERGUNTAS):
        raise ValueError("pergunta inválida")
    comp_id, texto = PERGUNTAS[numero]
    return competencia(comp_id), texto


# --- Guardar e ler (uma chave só, com trava) ---
_trava = threading.RLock()  # O celular e a janela mexem na mesma lista: quem lê, muda e grava faz isso sozinho, sem ser atropelado pelo outro


def _inteiro(valor, minimo, maximo=10 ** 9):
    return isinstance(valor, int) and not isinstance(valor, bool) and minimo <= valor <= maximo


def _texto_limpo(valor):
    return valor.replace("\r\n", "\n").replace("\r", "\n").strip() if isinstance(valor, str) else ""


def _do_banco(d):
    """Uma história lida do banco, conferida e cortada nos limites; None se não dá para aproveitar (não é dicionário, id ou competência que não servem)."""
    if not isinstance(d, dict) or not _inteiro(d.get("id"), 1) or not isinstance(d.get("competencia"), str) or d["competencia"] not in _POR_ID:
        return None
    h = {"id": d["id"], "titulo": linha_unica(d.get("titulo") if isinstance(d.get("titulo"), str) else "")[:MAX_TITULO], "competencia": d["competencia"],
         "ensaios": d["ensaios"] if _inteiro(d.get("ensaios"), 0, MAX_ENSAIOS) else 0,
         "alterada_em": d["alterada_em"][:20] if isinstance(d.get("alterada_em"), str) else ""}
    h.update({c: _texto_limpo(d.get(c))[:MAX_PARTE] for c in CAMPOS})
    return h


def _ler():
    """(próximo número, histórias) como estão no banco. JSON quebrado vira lista vazia; o que passa dos limites é cortado ou descartado; sem travar."""
    try:
        dados = json.loads(cand_db.meta_obter(CHAVE) or "")
    except ValueError:
        dados = None
    dados = dados if isinstance(dados, dict) else {}
    historias, vistos = [], set()
    for d in dados["historias"] if isinstance(dados.get("historias"), list) else []:
        h = _do_banco(d)
        if h and h["id"] not in vistos and len(historias) < MAX_HISTORIAS:
            historias.append(h)
            vistos.add(h["id"])
    proximo = max((h["id"] for h in historias), default=0) + 1
    return (dados["proximo"] if _inteiro(dados.get("proximo"), proximo) else proximo), historias


def _gravar(proximo, historias):
    cand_db.meta_salvar(CHAVE, json.dumps({"proximo": proximo, "historias": historias}, ensure_ascii=False))


def listar():
    """As histórias guardadas, na ordem em que foram criadas."""
    return _ler()[1]


def obter(id_):
    return next((h for h in listar() if h["id"] == id_), None)


def _conferir(campos):
    """O título e as 4 partes prontos para guardar. Texto grande demais é recusado com a conta, nunca cortado em silêncio."""
    if not isinstance(campos, dict):
        raise ValueError("campos inválidos")
    titulo = linha_unica(campos.get("titulo")) if isinstance(campos.get("titulo"), str) else ""
    if not titulo:
        raise ErroHistoria("Escreva um título curto para a história: é como você vai achá-la na lista.")
    if len(titulo) > MAX_TITULO:
        raise ErroHistoria(f"O título tem {len(titulo)} letras e o máximo é {MAX_TITULO}: tire {len(titulo) - MAX_TITULO}.")
    if not isinstance(campos.get("competencia"), str) or campos["competencia"] not in _POR_ID:
        raise ErroHistoria(f"Escolha uma das {len(COMPETENCIAS)} competências: é com ela que o app acha a história certa no ensaio.")
    partes = {}
    for p in PARTES:
        valor = campos.get(p.chave, "")
        if not isinstance(valor, str):
            raise ErroHistoria(f"{p.com_artigo} não é um texto.")
        valor = _texto_limpo(valor)
        if len(valor) > MAX_PARTE:
            raise ErroHistoria(f"{p.com_artigo} tem {len(valor)} letras e o máximo é {MAX_PARTE}: tire {len(valor) - MAX_PARTE}. Uma história de uns 2 minutos é curta mesmo.")
        partes[p.chave] = valor
    return {"titulo": titulo, "competencia": campos["competencia"], **partes}


def salvar(campos, id_=None):
    """Cria a história (sem `id_`) ou edita a que tem esse número, e devolve como ficou. `campos`: titulo, competencia, situacao, tarefa, acao e resultado.
    O que estiver errado levanta ErroHistoria e nada é gravado. Só o título e a competência são obrigatórios: o resto pode ficar para depois (rascunho)."""
    novos = _conferir(campos)
    with _trava:
        proximo, historias = _ler()
        if id_ is None:
            if len(historias) >= MAX_HISTORIAS:
                raise ErroHistoria(f"Você já tem {MAX_HISTORIAS} histórias, que é o máximo. Exclua uma antes de criar outra.")
            h = {"id": proximo, "ensaios": 0}
            historias.append(h)
            proximo += 1
        else:
            h = next((x for x in historias if x["id"] == id_), None)
            if h is None:
                raise ErroHistoria("Essa história não existe mais: ela foi excluída?")
        h.update(novos, alterada_em=cand_db.agora())
        _gravar(proximo, historias)
    return dict(h)


def excluir(id_):
    """True se a história existia e foi apagada."""
    with _trava:
        proximo, historias = _ler()
        restantes = [h for h in historias if h["id"] != id_]
        if len(restantes) == len(historias):
            return False
        _gravar(proximo, restantes)
    return True


def contar_ensaio(id_):
    """Soma um ensaio a essa história e devolve quantos ela tem agora (None se ela não existe mais)."""
    with _trava:
        proximo, historias = _ler()
        h = next((x for x in historias if x["id"] == id_), None)
        if h is None:
            return None
        h["ensaios"] = min(h["ensaios"] + 1, MAX_ENSAIOS)
        _gravar(proximo, historias)
    return h["ensaios"]


# --- O roteiro ---
def _t(h, chave):
    valor = h.get(chave) if isinstance(h, dict) else None
    return valor.strip() if isinstance(valor, str) else ""


def _com_ponto(texto):
    texto = texto.rstrip(" ,;:")
    return texto if texto.endswith((".", "!", "?", "…")) else texto + "."


def roteiro(h):
    """O texto corrido para falar (uns 2 minutos): cada parte vem depois de uma frase de ligação fixa e o que você escreveu fica como está. Parte vazia vira [preencha]."""
    return "\n\n".join(f"{LIGACOES[p.chave]} " + (_com_ponto(linha_unica(_t(h, p.chave))) if _t(h, p.chave) else PREENCHA) for p in PARTES)


def pendencias(h):
    """Quantas partes do roteiro ainda estão com [preencha]."""
    return roteiro(h).count(PREENCHA)


def tamanho(texto, uma_linha=False):
    """As letras de um texto como o app as conta ao salvar (o título é uma linha só; as partes mantêm as quebras de linha)."""
    return len(linha_unica(texto) if uma_linha else _texto_limpo(texto))


def palavras_do_roteiro(h):
    return pitch.contar_palavras(roteiro(h).replace(PREENCHA, ""))


def tempo_do_roteiro(palavras):
    return pitch.formatar_duracao(pitch.tempo_estimado(palavras))


# --- A revisão (sem IA) ---
Dica = namedtuple("Dica", "chave titulo estado mensagem")  # estado: ok ou aviso
# Palavras de que a revisão desconfia: o que acaba em -i ou -ei é o passado em primeira pessoa (resolvi, mudei), mas há palavras que não são verbo
_NAO_E_EU = {"aqui", "daqui", "mini", "taxi", "wiki", "kali", "safari", "xiaomi", "sushi", "tupi", "jedi", "wifi", "tsunami", "chili", "bikini", "multi", "anti", "semi", "cacti"}
_NAO_E_NOS = {"ramos", "gramos", "extremos", "supremos", "ultimos", "proximos", "minimos", "maximos", "otimos", "intimos", "animos", "legitimos", "anonimos", "sinonimos", "pessimos", "primos", "mimos"}
_EU = re.compile(r"\beu\b|\b[a-z]{3,}i\b|\b(?:fiz|tive|pude|pus|propus|expus|fui|dei|estive|soube|trouxe|quis|vi|li|sei|sou|estou|tenho|faco|posso|vou|quero)\b")  # Sem acento
_NOS = re.compile(r"\bnós\b|\ba gente\b|\bnoss[oa]s?\b")  # Com acento: sem ele, “nos” (em os) seria confundido com “nós”
_VERBO_NOS = re.compile(r"\b[a-z]+(?:amos|emos|imos|omos)\b")  # Sem acento
_MUDANCA = re.compile(r"\b(?:reduz\w*|aument\w+|diminu\w+|melhor\w+|resolv\w+|elimin\w+|evit\w+|deix(?:ou|aram|ei|amos) de|pass(?:ou|aram|ei|amos) a|nunca mais|desde entao|nao voltou|"
                      r"nao voltaram|voltou a funcionar|normaliz\w+|estabiliz\w+|cresceu|caiu|cairam|zer(?:ou|ei|amos)|aceler\w+|ganh\w+|economiz\w+|simplific\w+|automatiz\w+|"
                      r"padroniz\w+|aprov\w+|aprend\w+|cumpr\w+|entreg\w+|funcion\w+|sumiu|acabou|parou|pararam|ficou|ficaram)\b")  # Sem acento
# Nome depois de “o”, “a”, “com”, “colega”, “paciente”... (se vier nome e sobrenome, pega o primeiro). Capitalizada, para não pegar “o servidor”
_NOME_DEPOIS_DE = re.compile(r"(?i:\b(?:o|a|os|as|do|da|dos|das|ao|aos|pelo|pela|com|para|pro|pra|seu|dona|dr|dra|sr|sra|doutora?|senhora?|colega|paciente|cliente|chefe|gerente|"
                             r"supervisora?|coordenadora?|diretora?|enfermeir[oa]|m[eé]dic[oa]|analista|t[eé]cnic[oa]|funcion[aá]ri[oa]|usu[aá]ri[oa]|atendente|recepcionista)\.?\s+)"
                             r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]{2,})\b")
# shortcut: lista fixa de programas e marcas; o que não está nela aparece como “pode ser nome” e a pessoa decide. Acrescentar o que aparecer demais
_NAO_E_NOME = {"windows", "linux", "ubuntu", "debian", "centos", "android", "macos", "excel", "word", "outlook", "teams", "office", "microsoft", "google", "apple", "amazon", "azure",
               "cisco", "dell", "lenovo", "samsung", "zabbix", "grafana", "docker", "python", "java", "javascript", "powershell", "bash", "github", "gitlab", "jira", "glpi",
               "whatsapp", "linkedin", "telegram", "chrome", "firefox", "edge", "zoom", "slack", "vmware", "proxmox", "veeam", "fortinet", "mikrotik", "unifi", "pfsense",
               "active", "directory", "exchange", "sharepoint", "onedrive", "bitlocker", "defender", "intune", "server", "desktop", "service", "help", "desk"}
_CONTATO = re.compile(r"\x40|\(\d{2}\)\s?\d{4,5}-?\d{4}|\b9\d{4}-\d{4}\b|\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")  # Texto com arroba, telefone com DDD ou celular com hífen, CPF com pontos


CHAVES_DA_REVISAO = ("partes", "acao", "resultado", "tamanho", "nomes")  # Na ordem em que revisar() devolve


def _plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def pessoas(acao):
    """(marcas de primeira pessoa, marcas de “nós” ou “a gente”) no texto: “eu”, verbos como resolvi e mudei, e de outro lado “nós”, “a gente” e verbos como fizemos."""
    minusculo = acao.lower()
    sem_acento = remover_acentos(minusculo)
    eu = sum(1 for m in _EU.findall(sem_acento) if m not in _NAO_E_EU)
    nos = len(_NOS.findall(minusculo)) + sum(1 for m in _VERBO_NOS.findall(sem_acento) if m not in _NAO_E_NOS)
    return eu, nos


def _revisa_partes(h):
    faltam = []
    for p in PARTES:
        n = pitch.contar_palavras(_t(h, p.chave))
        if n < p.minimo:
            faltam.append(f"{p.nome} ({'vazia' if not n else _plural(n, 'palavra', 'palavras')}; o mínimo é {p.minimo})")
    if not faltam:
        return Dica("partes", "As 4 partes", "ok", "As 4 partes estão preenchidas e têm um tamanho razoável.")
    return Dica("partes", "As 4 partes", "aviso", "Falta preencher ou contar mais: " + "; ".join(faltam) + ". Sem as quatro partes, a história fica sem começo, meio ou fim.")


def _revisa_acao(h):
    acao = _t(h, "acao")
    eu, nos = pessoas(acao)
    if not acao:
        mensagem, ok = "A Ação está vazia: é a parte que o entrevistador mais quer ouvir. Conte o que VOCÊ fez, passo a passo.", False
    elif nos > eu:
        quantas = _plural(nos, "vez", "vezes")
        mensagem, ok = ((f"A Ação só fala em “nós” ou “a gente” ({quantas}). Em equipe isso é normal, mas o entrevistador quer saber o que VOCÊ fez: conte a sua parte (“eu analisei...”, “eu criei...”)."
                         if not eu else
                         f"A Ação tem mais “nós” ou “a gente” ({nos}) do que marcas de primeira pessoa ({eu}). Em equipe isso é normal, mas conte também o que VOCÊ fez (“eu analisei...”)."), False)
    elif not eu:
        mensagem, ok = "Não achei verbos na primeira pessoa (“analisei”, “configurei”, “resolvi”). Texto como “foi feito” esconde quem fez: diga o que VOCÊ fez.", False
    else:
        mensagem, ok = f"A Ação fala do que você fez ({_plural(eu, 'marca', 'marcas')} de primeira pessoa).", True
    return Dica("acao", "A Ação é sua", "ok" if ok else "aviso", mensagem)


def _revisa_resultado(h):
    r = _t(h, "resultado")
    if not r:
        return Dica("resultado", "Resultado concreto", "aviso", "O Resultado está vazio: diga o que mudou depois da sua ação.")
    if pitch.tem_numero(r):
        return Dica("resultado", "Resultado concreto", "ok", "O Resultado tem número: isso mostra o tamanho do que mudou. Use só números verdadeiros, mesmo que aproximados.")
    if _MUDANCA.search(remover_acentos(r).lower()):
        return Dica("resultado", "Resultado concreto", "ok", "O Resultado diz o que mudou. Se tiver um número verdadeiro, mesmo aproximado (tempo, chamados, pessoas), a história fica mais forte.")
    return Dica("resultado", "Resultado concreto", "aviso", "Não achei número nem uma mudança que dê para observar. Diga quanto (tempo, chamados, pessoas) ou o que passou a ser diferente "
                                                             "(“o problema não voltou”, “o prazo foi cumprido”). Se deu errado, diga o que você aprendeu.")


def _revisa_tamanho(h):
    palavras = palavras_do_roteiro(h)
    quanto = f"{_plural(palavras, 'palavra', 'palavras')} no roteiro, uns {tempo_do_roteiro(palavras)} de fala"
    if palavras < PALAVRAS_MIN:
        return Dica("tamanho", "Cabe em uns 2 minutos", "aviso", f"Curta: {quanto}. Para uns 2 minutos o ideal é de {PALAVRAS_MIN} a {PALAVRAS_MAX} palavras: conte mais um detalhe do que você fez ou do que mudou.")
    if palavras > PALAVRAS_MAX:
        return Dica("tamanho", "Cabe em uns 2 minutos", "aviso", f"Longa: {quanto}. Passa de uns 2 minutos e quem ouve perde o fio: corte {_plural(palavras - PALAVRAS_MAX, 'palavra', 'palavras')}, "
                                                                 "deixando o que mostra a sua Ação e o Resultado.")
    return Dica("tamanho", "Cabe em uns 2 minutos", "ok", f"No tamanho: {quanto} (a {pitch.PALAVRAS_POR_MINUTO} palavras por minuto). Cabe numa resposta de uns 2 minutos.")


def _revisa_nomes(h):
    texto = "\n".join(_t(h, c) for c in ("titulo", *CAMPOS))
    nomes = [n for n in dict.fromkeys(m.group(1) for m in _NOME_DEPOIS_DE.finditer(texto)) if remover_acentos(n).lower() not in _NAO_E_NOME]
    contato = bool(_CONTATO.search(texto))
    if not nomes and not contato:
        return Dica("nomes", "Sem nomes de terceiros", "ok", "Não achei nomes de pessoas nem e-mail, telefone ou CPF. A busca é só por sinais: releia e confira você mesmo.")
    partes = []
    if nomes:
        partes.append(f"Palavras que podem ser nomes: {', '.join(nomes[:5])}. Se for gente (colega, paciente, cliente), troque por “uma colega”, “o gestor”, “um paciente”. Se for empresa ou programa, pode ignorar.")
    if contato:
        partes.append("Tem cara de e-mail, telefone ou CPF: tire.")
    partes.append("Em saúde, o nome de um paciente junto de um atendimento ou de um problema dele é dado sensível pela LGPD (Lei Geral de Proteção de Dados Pessoais), e o entrevistador pode concluir que você não guarda sigilo.")
    return Dica("nomes", "Sem nomes de terceiros", "aviso", " ".join(partes))


def revisar(h):
    """As 5 conferências da história (partes, ação em primeira pessoa, resultado concreto, tamanho e nomes de terceiros). Serve também para o que ainda não foi salvo."""
    return [_revisa_partes(h), _revisa_acao(h), _revisa_resultado(h), _revisa_tamanho(h), _revisa_nomes(h)]


def linha_da_dica(d):
    return f"{ICONES[d.estado]} {d.titulo}: {d.mensagem}"


def resumo_da_revisao(dicas):
    certas = sum(1 for d in dicas if d.estado == "ok")
    return f"{certas} de {len(dicas)} conferências sem aviso."


REGRAS = (("As 4 partes", "Cada parte precisa de um mínimo de palavras: " + ", ".join(f"{p.nome} {p.minimo}" for p in PARTES) + "."),
          ("A Ação é sua", "Conta as marcas de primeira pessoa (“eu”, verbos como resolvi, mudei, configurei) e as de “nós” e “a gente” (inclusive verbos como fizemos). Avisa se há mais de “nós” do que de “eu”, ou nenhum verbo seu."),
          ("Resultado concreto", "Procura um número (também por extenso, como dois ou metade) ou palavras de mudança (reduziu, parou, o problema não voltou, aprendi)."),
          ("Cabe em uns 2 minutos", f"Conta as palavras do roteiro: de {PALAVRAS_MIN} a {PALAVRAS_MAX} está bom (a {pitch.PALAVRAS_POR_MINUTO} palavras por minuto, de {tempo_do_roteiro(PALAVRAS_MIN)} a {tempo_do_roteiro(PALAVRAS_MAX)} de fala)."),
          ("Sem nomes de terceiros", "Procura uma palavra com inicial maiúscula depois de “o”, “a”, “com”, “colega”, “paciente”, “cliente”..., e e-mail, telefone ou CPF escritos. "
                                     "Marcas e programas conhecidos são ignorados, mas o que a lista não conhece aparece como “pode ser nome”."))


# --- Cobertura e ensaio ---
def completa(h):
    """A história tem as 4 partes escritas (só essas contam como pronta para a cobertura e para o ensaio)."""
    return all(_t(h, c) for c in CAMPOS)


def cobertura(historias=None):
    """(competências com história pronta, competências sem)."""
    historias = listar() if historias is None else historias
    prontas = {h["competencia"] for h in historias if completa(h)}
    return [c for c in COMPETENCIAS if c.id in prontas], [c for c in COMPETENCIAS if c.id not in prontas]


def texto_da_cobertura(historias=None):
    tem, faltam = cobertura(historias)
    linha = f"Você tem história pronta para {len(tem)} de {len(COMPETENCIAS)} competências (só contam as que têm as 4 partes escritas)."
    return linha + (" Faltam: " + "; ".join(c.nome for c in faltam) + "." if faltam else " Parabéns: todas estão cobertas.")


def historias_da_competencia(competencia_id, historias=None):
    """As histórias prontas que servem para essa competência."""
    competencia(competencia_id)
    return [h for h in (listar() if historias is None else historias) if h["competencia"] == competencia_id and completa(h)]


def sortear_pergunta(ultima=None, sorteio=random.choice):
    """O número de uma das 40 perguntas, nunca a mesma de `ultima`. `sorteio` escolhe um item de uma lista (os testes põem o deles)."""
    return sorteio([i for i in range(len(PERGUNTAS)) if i != ultima])


def texto_dos_ensaios(n):
    return "ainda não ensaiada" if not n else f"ensaiada {_plural(n, 'vez', 'vezes')}"


def detalhe_da_historia(h):
    """A linha que acompanha o título na lista: competência, ensaios e, se faltar parte, que é rascunho."""
    return f"{competencia(h['competencia']).nome} · {texto_dos_ensaios(h['ensaios'])}" + ("" if completa(h) else " · rascunho (faltam partes)")
