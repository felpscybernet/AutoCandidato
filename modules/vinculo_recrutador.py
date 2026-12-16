"""Recrutador que escreve de outro número (ou chama no WhatsApp depois de receber o seu e-mail). O app reconhece pelos contatos da candidatura:
o WhatsApp que estava no anúncio, o telefone na assinatura do e-mail do recrutador e o número ou e-mail que você confirmou. Para quem não está
em lugar nenhum, olha só a prévia da lista de conversas (ou o assunto do e-mail): se ela tem cara de recrutador, vira uma sugestão para você
dizer de qual vaga é. Antes disso a conversa não é aberta nem vai para a IA, e o robô de respostas não responde."""
import difflib
import re
from datetime import datetime, timedelta

from .utils import FORMATO_DATA_LOG, extrair_telefones, linha_unica, remover_acentos
import modules.candidaturas as cand_db

JANELA_DIAS = 60  # Candidaturas mais antigas que isso não entram na comparação
DIAS_PARA_REAVALIAR = 7  # O mesmo prazo de O que fazer hoje: sugestão mais antiga que isso esfriou e fica como está
PONTOS_PARA_SUGERIR = 4
FOLGA_PARA_ESCOLHER = 2  # A vaga sugerida precisa ganhar da segunda com esta folga; senão, você escolhe
SELECAO = re.compile(r"\b(?:curriculo|curriculos|cv|vaga|vagas|entrevista|processo seletivo|selecao|recrutamento|recrutadora?|rh|recursos humanos|"
                     r"candidatura|candidato|candidata|perfil|oportunidade|contratacao|admissao|dinamica)\b")
ASSUNTO_DE_SELECAO = re.compile(r"(?i)vaga|entrevista|processo seletivo|sele[cç][aã]o|candidatura|curr[ií]culo|recrutamento|oportunidade")
EMPRESAS_GENERICAS = {"", "confidencial", "empresa confidencial", "empresa", "nao informada", "nao informado", "sigilosa", "sigiloso"}
PALAVRAS_SEM_PESO = {"de", "da", "do", "das", "dos", "e", "em", "para", "com", "a", "o", "as", "os", "vaga", "jovem", "aprendiz"}
# Ramo ou tipo de empresa: não é o nome dela. O nome curto é a primeira palavra que sobra ('Drome' em 'Drome Smart Monitoring', 'Sayonara' em
# 'Grupo Sayonara'). shortcut: lista feita com os nomes reais de 10-12/2026; acrescente quando um caso real mostrar outra palavra
PALAVRAS_DE_RAMO = {"saude", "clinica", "clinicas", "policlinica", "odontologica", "odontologia", "odonto", "hospital", "farmacia", "drogaria",
                    "laboratorio", "colegio", "escola", "faculdade", "instituto", "academia", "idiomas", "restaurante", "lanchonete", "padaria",
                    "mercado", "supermercado", "atacado", "atacadista", "loja", "lojas", "shop", "store", "casa", "home", "center", "centro",
                    "shopping", "grupo", "empresa", "companhia", "cia", "holding", "ltda", "me", "epp", "eireli", "sa", "comercio", "servicos",
                    "solucoes", "tecnologia", "sistemas", "consultoria", "assessoria", "contabilidade", "advocacia", "distribuicao",
                    "distribuidora", "industria", "logistica", "transportes", "construtora", "construcao", "engenharia", "imobiliaria",
                    "condominios", "facilities", "brasil", "brasilia", "df", "digital", "online", "delivery"}
# Logo antes do nome curto, mostram que ele é a empresa: 'Supervisor de Operações da DROME', 'a equipe Sayonara', 'Recursos Humanos Pradella'.
# Sem elas, o nome curto casava com gente nas mensagens reais ('Grupo Santa Maria', o sobrenome logo depois do nome, 'meu nome').
# shortcut: sobrenome com 'da' ('Ana da Silva') ainda passa; se um caso real aparecer, confira também a palavra de antes do 'da'
APRESENTA_EMPRESA = {"da", "na", "pela", "empresa", "equipe", "rh", "humanos"}
VINCULADO, NAO_E = "vinculado", "nao_e"
# Quem está selecionando você falando com você (não um anúncio): 'Recebemos seu currículo e gostaríamos de convidá-lo para uma entrevista',
# 'Por gentileza, confirme o recebimento e sua disponibilidade'. Em 04, 13 e 18/11/2026 três convites assim viraram vaga 'Sem contato'
_FALA_COM_VOCE = re.compile(r"recebemos (o )?seu curriculo|seu curriculo (foi|esta|chegou)|gostariamos de convid|convida l[oa]\b|"
                            r"para (participar de )?(uma|a|sua) entrevista|confirm\w* (o )?(recebimento|sua presenca|sua disponibilidade|"
                            r"sua participacao|presenca)|voce foi (pre )?(selecionad|aprovad|convidad)|seu perfil (foi|chamou)|agendar (uma|a|sua) entrevista|"
                            r"entrevista (esta )?(agendada|marcada)|voce (nos )?(encaminhou|enviou|mandou) (um |o |seu )?curriculo")


def _comparavel(texto):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", remover_acentos(texto or "").lower()).split())

def celulares(texto):
    """Os celulares que aparecem no texto (DDD + 9 + 8 dígitos): é o que pode ser WhatsApp."""
    return [n for n in extrair_telefones(texto or "") if len(n) == 11 and n[2] == "9"]

def contatos_conhecidos(candidaturas, guardados):
    """{número: candidatura}: o WhatsApp do anúncio de cada candidatura aberta e os contatos guardados (assinatura do e-mail, confirmados por você).
    Um contato guardado vale mais que o número do anúncio."""
    por_id = {c["id"]: c for c in candidaturas}
    contatos = {}
    for c in candidaturas:
        for numero in celulares(c.get("texto_vaga")):
            contatos.setdefault(numero, c)
    for guardado in guardados:
        if guardado["tipo"] == "whatsapp" and guardado["candidatura_id"] in por_id:
            contatos[guardado["valor"]] = por_id[guardado["candidatura_id"]]
        elif guardado["tipo"] == "nome_whatsapp" and guardado["candidatura_id"] in por_id:  # Contato salvo no celular: a conversa tem o nome
            contatos["nome:" + guardado["valor"]] = por_id[guardado["candidatura_id"]]
    return contatos

def emails_conhecidos(candidaturas, guardados):
    por_id = {c["id"]: c for c in candidaturas}
    return {g["valor"]: por_id[g["candidatura_id"]] for g in guardados if g["tipo"] == "email" and g["candidatura_id"] in por_id}

def _parecido(palavra, alvo):
    return palavra == alvo or (len(alvo) >= 4 and difflib.SequenceMatcher(None, palavra, alvo).ratio() >= 0.8)  # "Thiago" para "Tiago"

_COMPLEMENTO_DO_CARGO = re.compile(r"\(|\s[-–—|/]\s")  # 'Atendente SDR (Sales Development Representative)', 'Assistente Administrativo - Setor X'

def _cargo_citado(texto, vaga):
    """O cargo da candidatura escrito no texto (já comparável): o cargo inteiro, ou só a parte antes do complemento, se ela tem duas palavras
    ou mais. Em 05/11/2026 o convite dizia 'vaga de Atendente SDR' e a candidatura era 'Atendente SDR (Sales Development Representative)':
    só o cargo inteiro contava, e o convite empatou com as candidaturas 'SDR' e 'Atendente'. Retorna o cargo citado, como está na
    candidatura, ou ''."""
    inteiro = (vaga or "").strip()
    principal = _COMPLEMENTO_DO_CARGO.split(inteiro)[0].strip()
    for cargo in (inteiro, principal):
        comparavel = _comparavel(cargo)
        if comparavel and f" {comparavel} " in f" {texto} " and (cargo == inteiro or len(comparavel.split()) >= 2):
            return cargo
    return ""

def _pontos_da_vaga(texto, palavras, candidatura):
    """Quanto o texto cita a empresa e o cargo dessa candidatura."""
    pontos, motivos = 0, []
    empresa = _comparavel(candidatura.get("empresa"))
    if empresa not in EMPRESAS_GENERICAS and len(empresa) >= 4:
        tamanho = len(empresa.split())
        janelas = [" ".join(palavras[i:i + tamanho]) for i in range(max(1, len(palavras) - tamanho + 1))]
        if f" {empresa} " in f" {texto} " or any(difflib.SequenceMatcher(None, janela, empresa).ratio() >= 0.85 for janela in janelas):
            pontos += 4
            motivos.append(f"cita a empresa {candidatura.get('empresa')}")
        else:  # Só o nome curto ('da DROME' para 'Drome Smart Monitoring'), logo depois de quem apresenta a empresa: vale um pouco menos
            curto = next((p for p in empresa.split() if p not in PALAVRAS_DE_RAMO and p not in PALAVRAS_SEM_PESO), "")
            if len(curto) >= 4 and any(p == curto and palavras[k - 1] in APRESENTA_EMPRESA for k, p in enumerate(palavras) if k):
                pontos += 3
                motivos.append(f"cita a empresa {candidatura.get('empresa')}")
    cargo = _comparavel(candidatura.get("vaga"))
    termos = [p for p in cargo.split() if len(p) >= 4 and p not in PALAVRAS_SEM_PESO]
    citado = _cargo_citado(texto, candidatura.get("vaga"))
    if citado:
        pontos += 3
        motivos.append(f"cita o cargo {citado}")
    elif termos:
        achados = [t for t in termos if any(_parecido(p, t) for p in palavras)]
        if achados:
            pontos += min(3, len(achados))
            motivos.append(f"cita {', '.join(achados)}")
    return pontos, motivos

def fala_com_voce(texto, meus_nomes=(), so_com_voce=False):
    """A mensagem é de quem está selecionando você (convite de entrevista, 'recebemos seu currículo'), não um anúncio de vaga. so_com_voce:
    a conversa é só entre você e quem escreveu (não um grupo), e aí o convite basta, mesmo sem 'você' nem o seu nome."""
    limpo = _comparavel(texto)
    if not _FALA_COM_VOCE.search(limpo):
        return False
    if so_com_voce:
        return True
    palavras = limpo.split()
    nome = any(_parecido(p, n) for n in meus_nomes if len(n) >= 3 for p in palavras[:60])
    return nome or bool(re.search(r"\bvoce\b|\bte\b|\bseu curriculo\b|\bsua candidatura\b|\bconvida l[oa]\b", limpo))

_DEPOIS_DE_VAGA = re.compile(r"\b(?:vagas?|cargos?|funcao|oportunidades?|posicao)\b([^.,;:!?\n]*)")
PALAVRAS_DEPOIS_DE_VAGA = 10  # O cargo vem logo depois de 'vaga': o resto da frase não conta

def _da_vaga_citada(previa, notas):
    """Convite que escreve o cargo depois de 'vaga', 'cargo', 'função', 'oportunidade' ou 'posição', em qualquer ordem: a candidatura com
    todas as palavras do cargo (duas ou mais) nesse trecho, de empresa desconhecida ou citada na mensagem; a de cargo mais completo, se for
    só uma. Em 11/12/2026 o convite do hotel dizia 'vaga Analista de estoque e compras' (a candidatura era 'Analista de Compras e Estoque',
    sem empresa) e se apresentava pelo 'Departamento Pessoal', cargo de outras candidaturas: cinco empataram e o convite ficou sem
    resposta. notas: [(pontos, motivos, candidatura)] de pontuar."""
    trechos = [set(_comparavel(t).split()[:PALAVRAS_DEPOIS_DE_VAGA]) for t in _DEPOIS_DE_VAGA.findall(remover_acentos(previa or "").lower())]
    achadas = []
    for _, motivos, candidatura in notas:
        empresa = _comparavel(candidatura.get("empresa"))
        cargo = {p for p in _comparavel(candidatura.get("vaga")).split() if len(p) >= 2 and p not in PALAVRAS_SEM_PESO}
        empresa_sem_citar = empresa not in EMPRESAS_GENERICAS and len(empresa) >= 4 and not any(m.startswith("cita a empresa") for m in motivos)
        if len(cargo) >= 2 and not empresa_sem_citar and any(cargo <= trecho for trecho in trechos):
            achadas.append((len(cargo), candidatura))
    achadas.sort(key=lambda achada: -achada[0])
    return achadas[0][1] if achadas and (len(achadas) == 1 or achadas[0][0] > achadas[1][0]) else None

def pontuar(previa, candidaturas, meus_nomes, convite=False):
    """A prévia de uma conversa (ou o começo de um e-mail) de quem não recebeu currículo tem cara de recrutador? Retorna None (não parece) ou
    {'candidatura': a vaga mais provável ou None, 'pontos': n, 'motivo': texto}."""
    texto = _comparavel(previa)
    palavras = texto.split()
    if len(texto) < 8:
        return None
    nome = any(_parecido(p, n) for n in meus_nomes if len(n) >= 3 for p in palavras)
    selecao = bool(SELECAO.search(texto))
    notas = sorted((_pontos_da_vaga(texto, palavras, c) + (c,) for c in candidaturas), key=lambda nota: -nota[0])
    melhor, motivos_da_vaga, vaga = notas[0] if notas else (0, [], None)
    segunda = notas[1][0] if len(notas) > 1 else 0
    citada = _da_vaga_citada(previa, notas) if convite and selecao else None
    if not (selecao and (nome or melhor >= 4 or citada)) and melhor < 6:
        return None
    pontos = (2 if nome else 0) + (2 if selecao else 0) + melhor
    if pontos < PONTOS_PARA_SUGERIR and not citada:
        return None
    motivos = (["cita o seu nome"] if nome else []) + (["fala de currículo, vaga ou seleção"] if selecao else []) + motivos_da_vaga
    # Num convite de entrevista ('Vaga de Arte-Finalista / Marketing'), o cargo inteiro da candidatura basta, se ninguém mais chega perto
    escolhida = vaga if (melhor >= 4 or (convite and melhor >= 3)) and melhor - segunda >= FOLGA_PARA_ESCOLHER else None
    if escolhida is None and citada:  # Antes da regra de baixo: 'Analista de Estoque' também está escrito em 'Analista de estoque e compras'
        escolhida = citada
        motivos.append(f"convida para a vaga {citada.get('vaga')}")
    if convite and escolhida is None:  # Só uma candidatura com o cargo (de duas palavras ou mais; siglas como SDR e TI contam) escrito na mensagem: é ela
        inteiras = [nota[2] for nota in notas
                    if len([p for p in _comparavel(_cargo_citado(texto, nota[2].get("vaga"))).split() if len(p) >= 2 and p not in PALAVRAS_SEM_PESO]) >= 2]
        if len(inteiras) == 1:
            escolhida = inteiras[0]
    return {"candidatura": escolhida, "pontos": pontos, "motivo": "; ".join(motivos)}

def _tarefa_do_convite(texto, candidaturas, agora=None):
    """A vaga da sua lista de tarefas (inscrição pelo link, entrega pessoal ou perdida por prazo) de que o convite fala: só com a empresa E o
    cargo escritos na mensagem (4 pontos da empresa e 2 ou mais do cargo), ganhando com folga das candidaturas e das outras tarefas. Em
    03/12/2026 a DNA Facilities convidou para 'ANALISTA DE SUPORTE JUNIOR', vaga do InfoJobs que estava na lista como 'Inscrição pelo link'
    (inscrição feita no site, sem marcar no app); as duas candidaturas da DNA no app eram de outros cargos e o convite ficou sem resposta.
    Retorna (vaga, motivos) ou (None, [])."""
    import modules.vagas_whatsapp as vagas  # Import local: as vagas usam este módulo
    limpo = _comparavel(texto)
    palavras = limpo.split()
    agora = agora or datetime.now()
    limite, ate = (agora - timedelta(days=JANELA_DIAS)).strftime(FORMATO_DATA_LOG), agora.strftime(FORMATO_DATA_LOG)
    notas = []
    for decisao in (vagas.INSCRICAO_LINK, vagas.PRESENCIAL, vagas.PERDIDA):
        for tarefa in cand_db.vagas_com_decisao(decisao):
            empresa = _comparavel(tarefa["empresa"])
            if tarefa["candidatura_id"] or not limite <= (tarefa["recebida_em"] or "") <= ate:
                continue
            if empresa in EMPRESAS_GENERICAS or len(empresa) < 4 or f" {empresa} " not in f" {limpo} ":
                continue  # Só com o nome inteiro: parecido não basta (25/11/2026: 'Dasa' parecia 'das' no convite da Clínica AME)
            pontos, motivos = _pontos_da_vaga(limpo, palavras, {"empresa": tarefa["empresa"], "vaga": tarefa["cargo"]})
            if pontos >= 6:  # O cargo vale no máximo 3: com 6, a empresa está na mensagem
                notas.append((pontos, motivos, tarefa))
    if not notas:
        return None, []
    notas.sort(key=lambda nota: -nota[0])
    rivais = [nota[0] for nota in notas[1:2]] + [_pontos_da_vaga(limpo, palavras, c)[0] for c in candidaturas]
    if notas[0][0] - max(rivais, default=0) < FOLGA_PARA_ESCOLHER:
        return None, []
    return notas[0][2], notas[0][1]

MOTIVO_DA_TAREFA = "O recrutador escreveu convidando para esta vaga: ela entrou nas candidaturas (inscrição feita fora do app)."

def _candidatura_da_tarefa(texto, candidaturas):
    """A tarefa de que o convite fala vira candidatura (como se você a marcasse como feita). Retorna (candidatura, motivos) ou (None, [])."""
    tarefa, motivos = _tarefa_do_convite(texto, candidaturas)
    if not tarefa:
        return None, []
    import modules.vagas_whatsapp as vagas  # Import local: as vagas usam este módulo
    ok, _ = vagas.concluir_tarefa(tarefa["id"], motivo=MOTIVO_DA_TAREFA)
    vaga = cand_db.obter_vaga_recebida(tarefa["id"])
    if not (ok and vaga and vaga["candidatura_id"]):
        return None, []
    return cand_db.obter(vaga["candidatura_id"]), motivos + [f"vaga da sua lista de tarefas ({tarefa['origem'] or 'site'})"]

def nomes_do_dono(dados_perfil):
    """Os seus nomes como um recrutador escreveria (primeiro nome e nome completo, sem acento)."""
    nomes = {_comparavel(dados_perfil.get("seu_primeiro_nome")), *(_comparavel(dados_perfil.get("seu_nome_completo")).split()[:1])}
    return {n for n in nomes if n}

def sugerir(canal, contato, numero, previa, candidaturas, meus_nomes):
    """Guarda a sugestão de vínculo, se a prévia tem cara de recrutador e essa conversa ainda não foi sugerida. Retorna a sugestão ou None."""
    if cand_db.possivel_recrutador_do_contato(canal, contato):
        return None
    achado = pontuar(previa, candidaturas, meus_nomes)
    if not achado:
        return None
    candidatura = achado["candidatura"]
    registro_id = cand_db.possivel_recrutador_salvar(canal=canal, contato=contato, numero=numero or "", previa=linha_unica(previa)[:500],
                                                     candidatura_id=candidatura["id"] if candidatura else None, pontos=achado["pontos"], motivo=achado["motivo"])
    return cand_db.possivel_recrutador_obter(registro_id)

def confirmar(registro_id, candidatura_id, origem="você confirmou"):
    """Você disse de qual vaga é: o número (ou e-mail) entra nos contatos da candidatura, e a próxima verificação lê a conversa como resposta.
    Contato salvo no seu celular aparece pelo nome, sem número: o nome dele fica guardado no lugar."""
    sugestao = cand_db.possivel_recrutador_obter(registro_id)
    if not sugestao or not cand_db.obter(candidatura_id):
        return False
    tipo, valor = ("whatsapp", sugestao["numero"]) if sugestao["canal"] == "WhatsApp" else ("email", sugestao["contato"].lower())
    if not valor and sugestao["canal"] == "WhatsApp" and sugestao["contato"]:
        tipo, valor = "nome_whatsapp", remover_acentos(sugestao["contato"]).lower().strip()
    if valor:
        cand_db.contato_salvar(candidatura_id, tipo, valor, origem)
    cand_db.possivel_recrutador_decidir(registro_id, VINCULADO, candidatura_id)
    quem = "confirmado por você" if origem == "você confirmou" else f"ligado sozinho ({origem})"
    cand_db.adicionar_nota_evento(candidatura_id, f"Contato novo {quem} ({sugestao['canal']}): {sugestao['contato']}")
    return True

def reconhecer_convite(canal, contato, numero, texto, candidaturas, meus_nomes):
    """Convite ou resposta de quem está selecionando você, de um contato que o app não conhecia. Com a vaga clara, o contato entra na
    candidatura sozinho (o robô de respostas lê a conversa como resposta); sem ela, vira a sugestão '🔎 Recrutador novo?'. Retorna
    (candidatura ligada ou None, sugestão nova ou None). Contato que você já decidiu (ou já sugerido) não muda nem avisa de novo."""
    existente = cand_db.possivel_recrutador_do_contato(canal, contato)
    if existente and existente.get("decisao"):
        return None, None
    achado = pontuar(texto, candidaturas, meus_nomes, convite=True) or {"candidatura": None, "pontos": 0, "motivo": "convite de entrevista"}
    # Uma vaga da lista de tarefas (inscrição feita no site) com a empresa e o cargo na mensagem ganha da candidatura que só tem a empresa
    da_tarefa, motivos = _candidatura_da_tarefa(texto, candidaturas)
    candidatura = da_tarefa or achado["candidatura"]
    if da_tarefa:
        achado = {**achado, "motivo": "; ".join(motivos)}
    nova = None
    if not existente:
        registro_id = cand_db.possivel_recrutador_salvar(canal=canal, contato=contato, numero=numero or "", previa=linha_unica(texto)[:500],
                                                         candidatura_id=candidatura["id"] if candidatura else None, pontos=achado["pontos"],
                                                         motivo=achado["motivo"] or "convite de entrevista")
        existente = nova = cand_db.possivel_recrutador_obter(registro_id) if registro_id else None
    if candidatura and existente:
        confirmar(existente["id"], candidatura["id"], origem="o app reconheceu o convite")
        return candidatura, None
    return None, nova

def reavaliar_pendentes(candidaturas, meus_nomes, agora=None):
    """'🔎 Recrutador novo?' dos últimos DIAS_PARA_REAVALIAR dias, sem vaga, que você ainda não decidiu: com as regras e as candidaturas de agora
    (versão nova do app, candidatura nova), o convite que aponta uma vaga clara liga a conversa a ela, como se chegasse agora. Em 04/12/2026 a
    conversa da Drome ficou sem vaga; a 5.0.13 reconhece 'da DROME', mas a sugestão guardada não mudava, e o monitor só avalia de novo uma
    conversa desconhecida quando a última mensagem é do contato. Só candidaturas que já existem: a tarefa de inscrição não vira candidatura
    aqui (o convite da DNA de 03/12, recusado, voltaria como candidatura). Retorna [(sugestão, candidatura)] das conversas ligadas."""
    limite = ((agora or datetime.now()) - timedelta(days=DIAS_PARA_REAVALIAR)).strftime(FORMATO_DATA_LOG)
    ligadas = []
    for sugestao in cand_db.possiveis_recrutadores_pendentes():
        if sugestao["candidatura_id"] or (sugestao["criado_em"] or "") < limite or not fala_com_voce(sugestao["previa"], meus_nomes):
            continue  # Com vaga sugerida (mensagem sem cara de convite), quem decide é você
        achado = pontuar(sugestao["previa"], candidaturas, meus_nomes, convite=True)
        if achado and achado["candidatura"] and confirmar(sugestao["id"], achado["candidatura"]["id"], origem="o app reconheceu o convite"):
            ligadas.append((sugestao, achado["candidatura"]))
    return ligadas

def recusar(registro_id):
    """Não é recrutador: essa conversa nunca mais vira sugestão."""
    cand_db.possivel_recrutador_decidir(registro_id, NAO_E, None)
