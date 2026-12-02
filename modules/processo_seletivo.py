"""Depois da resposta: as etapas de cada processo seletivo, o diário das entrevistas e a comparação das propostas. Só organiza o que você registra.
Nada aqui vai para o recrutador, e o app nunca diz qual proposta aceitar: a decisão depende do que é importante para você."""
import re
from collections import Counter
from datetime import datetime, timedelta

from .utils import remover_acentos
import modules.candidaturas as cand_db
import modules.condicoes_vaga as condicoes_vaga
import modules.entrevistas as entrevistas
import modules.ia_cliente as ia

PENDENTE, ANDAMENTO, CONCLUIDA, CANCELADA = "Pendente", "Em andamento", "Concluída", "Cancelada"
MODELOS = {"Simples": ("Entrevista com RH", "Proposta"),
           "Completo": ("Triagem", "Entrevista com RH", "Teste prático", "Entrevista com gestor", "Análise de documentos", "Proposta"),
           "TI": ("Entrevista com RH", "Teste técnico", "Entrevista técnica", "Entrevista com gestor", "Proposta")}
NAO_INFORMADO = "Não informado"
_PALAVRAS_DE_ENTREVISTA = re.compile(r"(?i)entrevista|din[âa]mica")
_PROPOSTA = re.compile(r"(?i)proposta|oferta")
_VALOR = re.compile(r"\d[\d.]*(?:,\d{1,2})?")
_PALAVRAS_COMUNS = {"nao", "que", "com", "para", "uma", "sobre", "como", "mais", "muito", "dificuldade", "dificuldades", "pergunta", "perguntas", "tive", "fiquei", "sei", "falar", "explicar", "responder"}


# --- Etapas do processo ---
def etapas(candidatura_id):
    return cand_db.etapas_da_candidatura(candidatura_id)

def iniciar(candidatura_id, modelo="Simples"):
    """Cria as etapas do modelo. Quem já tem etapas não perde nada: o modelo só vale para o processo vazio."""
    if etapas(candidatura_id):
        return False
    for ordem, nome in enumerate(MODELOS[modelo]):
        cand_db.etapa_salvar(None, candidatura_id=candidatura_id, ordem=ordem, nome=nome)
    return True

def adicionar(candidatura_id, nome, data_prevista=""):
    nome = (nome or "").strip()
    if not nome:
        raise ValueError("Escreva o nome da etapa.")
    atuais = etapas(candidatura_id)
    return cand_db.etapa_salvar(None, candidatura_id=candidatura_id, ordem=max((e["ordem"] for e in atuais), default=-1) + 1, nome=nome, data_prevista=data_prevista)

def mover(etapa_id, candidatura_id, direcao):
    """direcao: -1 sobe, +1 desce."""
    lista = etapas(candidatura_id)
    posicao = next(i for i, e in enumerate(lista) if e["id"] == etapa_id)
    destino = posicao + direcao
    if 0 <= destino < len(lista):
        lista[posicao], lista[destino] = lista[destino], lista[posicao]
        for ordem, etapa in enumerate(lista):
            cand_db.etapa_salvar(etapa["id"], ordem=ordem)

def _sincronizar(etapa):
    """O funil anda junto, sem voltar atrás. O histórico fica como estava: só entra uma linha nova na linha do tempo."""
    if etapa["situacao"] != CONCLUIDA:
        return
    if _PROPOSTA.search(etapa["nome"]):
        cand_db.alterar_status(etapa["candidatura_id"], cand_db.OFERTA, automatico=True, descricao=f"etapa concluída: {etapa['nome']}")
    elif _PALAVRAS_DE_ENTREVISTA.search(etapa["nome"]):
        cand_db.alterar_status(etapa["candidatura_id"], cand_db.ENTREVISTA, automatico=True, descricao=f"etapa concluída: {etapa['nome']}")

def mudar_situacao(etapa_id, situacao, momento=None):
    cand_db.etapa_salvar(etapa_id, situacao=situacao, concluida_em=(momento or datetime.now()).strftime("%Y-%m-%d") if situacao == CONCLUIDA else "")
    etapa = cand_db.etapa_obter(etapa_id)
    cand_db.adicionar_nota_evento(etapa["candidatura_id"], f"Etapa '{etapa['nome']}': {situacao.lower()}")
    _sincronizar(etapa)

def proxima(candidatura_id):
    """A próxima etapa que depende de alguém fazer algo, ou None."""
    return next((e for e in etapas(candidatura_id) if e["situacao"] in (PENDENTE, ANDAMENTO)), None)

def data_da_etapa(texto):
    """'05/11', 'amanhã' ou 'sexta' -> '2026-11-05'; vazio continua vazio."""
    if not (texto or "").strip():
        return ""
    dia, _ = entrevistas.sugerir_data(texto)
    if not dia:
        raise ValueError("Escreva a data assim: 05/11/2026.")
    return dia.isoformat()


# --- Diário das entrevistas ---
SCHEMA_RESUMO = {"type": "OBJECT", "properties": {
    "o_que_aconteceu": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Só o que está nas anotações"},
    "proximos_passos": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Só o que está nas anotações"},
    "sugestoes": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Sugestões suas para a próxima entrevista"}},
    "required": ["o_que_aconteceu", "proximos_passos", "sugestoes"]}
CAMPOS_DO_DIARIO = (("entrevistador", "Entrevistador"), ("perguntas", "Perguntas feitas"), ("dificuldades", "Onde teve dificuldade"), ("salario", "Salário informado"),
                    ("jornada", "Jornada"), ("beneficios", "Benefícios"), ("atividades", "Atividades do cargo"), ("notas", "Notas"))

def registrar_entrevista(candidatura_id, entrevista_id=None, diario_id=None, **campos):
    """Guarda as anotações. Pelo menos um campo precisa estar preenchido, e a data de retorno precisa ser uma data."""
    if not any(str(v or "").strip() for v in campos.values()):
        raise ValueError("Anote pelo menos uma informação da entrevista.")
    campos["retorno_ate"] = data_da_etapa(campos.get("retorno_ate"))
    dados = {c: (v or "").strip() for c, v in campos.items()}
    if diario_id:
        cand_db.diario_salvar(diario_id, **dados)
        return diario_id
    return cand_db.diario_salvar(None, candidatura_id=candidatura_id, entrevista_id=entrevista_id, **dados)

def _anotacoes(diario):
    return "\n".join(f"{rotulo}: {diario[c]}" for c, rotulo in CAMPOS_DO_DIARIO if diario.get(c))

def formatar_resumo(dados):
    """O que você anotou e o que a IA sugere ficam separados: sugestão não vira fato."""
    secoes = (("O QUE VOCÊ ANOTOU", dados.get("o_que_aconteceu")), ("PRÓXIMOS PASSOS", dados.get("proximos_passos")), ("SUGESTÕES DA IA (não são fatos)", dados.get("sugestoes")))
    return "\n\n".join(f"{titulo}\n" + "\n".join(f"- {str(item).strip()}" for item in itens) for titulo, itens in secoes if itens)

def organizar_notas(candidatura, diario):
    """Resumo das anotações, com a IA. Nada é enviado ao recrutador; o texto fica só no diário."""
    prompt = ("Organize as anotações de uma entrevista de emprego, em português do Brasil.\n"
              "Em 'o_que_aconteceu' e 'proximos_passos', use só o que está escrito: impressão continua sendo impressão, e nada de completar o que faltou.\n"
              "Em 'sugestoes', dê até 3 ideias para a próxima entrevista, a partir das dificuldades anotadas.\n\n"
              f"CARGO: {candidatura.get('vaga') or '(não informado)'}\nANOTAÇÕES:\n```\n{_anotacoes(diario)[:5000]}\n```")
    resumo = formatar_resumo(ia.gerar_json([{"text": prompt}], SCHEMA_RESUMO, temperature=0.2, timeout=90))
    cand_db.diario_salvar(diario["id"], resumo=resumo)
    return resumo

def temas_para_estudar(limite=5):
    """[(palavra, quantas vezes)] das dificuldades de todas as entrevistas."""
    contagem = Counter()
    for diario in cand_db.diarios_recentes(limite=200):
        palavras = re.findall(r"[a-z0-9+#]{3,}", remover_acentos(diario["dificuldades"]).lower())
        contagem.update(set(palavras) - _PALAVRAS_COMUNS)
    return [(p, n) for p, n in contagem.most_common(limite)]


# --- Propostas ---
LINHAS_DA_COMPARACAO = (("empresa", "Empresa"), ("cargo", "Cargo"), ("salario", "Salário bruto (informado pela empresa)"), ("beneficios", "Benefícios"), ("jornada", "Jornada"),
                        ("escala", "Escala"), ("modalidade", "Modalidade"), ("endereco", "Endereço"), ("contrato", "Contrato"), ("experiencia", "Experiência"), ("responder_ate", "Responder até"),
                        ("observacoes", "Observações"))
PERGUNTAS = {"salario": "Qual é o salário bruto?", "beneficios": "Quais são os benefícios? Tem vale-transporte e vale-alimentação ou refeição, e de quanto?", "jornada": "Qual é a jornada de trabalho?",
             "escala": "Qual é a escala? Trabalha em sábado, domingo ou feriado?", "modalidade": "O trabalho é presencial, híbrido ou remoto?", "endereco": "Qual é o local de trabalho?",
             "contrato": "É CLT, PJ, estágio ou temporário?", "experiencia": "Tem contrato de experiência? De quantos dias?"}

def ler_valor(texto):
    """'R$ 2.500,00' -> 2500.0; vazio -> None. Faixa de valores não vale: anote o valor que a empresa ofereceu."""
    texto = (texto or "").strip()
    if not texto:
        return None
    valores = _VALOR.findall(texto.replace("R$", ""))
    if len(valores) != 1:
        raise ValueError("Escreva um valor só, assim: 2.500,00.")
    valor = valores[0]
    return float(valor.replace(".", "").replace(",", ".")) if "," in valor or valor.count(".") != 1 or len(valor.split(".")[1]) == 3 else float(valor)

def formatar_valor(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if valor else NAO_INFORMADO

def registrar_proposta(proposta_id=None, candidatura_id=None, salario="", **campos):
    if not (campos.get("empresa") or "").strip():
        raise ValueError("Escreva o nome da empresa.")
    dados = {c: (v or "").strip() for c, v in campos.items()}
    dados["responder_ate"] = data_da_etapa(dados.get("responder_ate"))
    return cand_db.proposta_salvar(proposta_id, candidatura_id=candidatura_id, salario_bruto=ler_valor(salario), **dados)

def dados_do_anuncio(candidatura):
    """Campos da proposta já preenchidos com o que estava no anúncio, para você corrigir."""
    condicoes = condicoes_vaga.extrair(candidatura.get("texto_vaga") or "")
    return {"empresa": candidatura.get("empresa") or "", "cargo": candidatura.get("vaga") or "", "salario": condicoes.get("salario") or "", "beneficios": ", ".join(condicoes.get("beneficios") or []),
            "jornada": condicoes.get("jornada") or "", "modalidade": condicoes.get("modalidade") or "", "contrato": condicoes.get("contrato") or ""}

def _valor_da_linha(proposta, campo):
    if campo == "salario":
        return formatar_valor(proposta.get("salario_bruto"))
    return proposta.get(campo) or NAO_INFORMADO

def comparar(propostas):
    """[(condição, [valor em cada proposta])]. Mostra tudo lado a lado e não dá nota: salário maior não quer dizer proposta melhor."""
    return [(rotulo, [_valor_da_linha(p, campo) for p in propostas]) for campo, rotulo in LINHAS_DA_COMPARACAO]

def perguntas_que_faltam(proposta):
    """O que a empresa ainda não disse."""
    return [pergunta for campo, pergunta in PERGUNTAS.items() if not (proposta.get("salario_bruto") if campo == "salario" else proposta.get(campo))]

def rascunho_de_resposta(proposta, nome=""):
    """Mensagem para pedir o que faltou, para você revisar. O app não envia nem sugere aceitar ou recusar."""
    faltam = perguntas_que_faltam(proposta)
    pedido = ("Antes de responder, gostaria de confirmar alguns pontos:\n" + "\n".join(f"- {p}" for p in faltam) + "\n\n") if faltam else "Estou analisando com atenção e retorno em breve.\n\n"
    return f"Olá! Muito obrigado pela proposta para {proposta.get('cargo') or 'a vaga'} na {proposta['empresa']}.\n\n{pedido}Fico à disposição.\n{nome}".strip()


# --- O que fazer hoje ---
DIAS_DE_ANTECEDENCIA = 2

def etapas_chegando(momento=None):
    """Etapas com data nos próximos dias ou que já passaram."""
    hoje = (momento or datetime.now()).date()
    limite = (hoje + timedelta(days=DIAS_DE_ANTECEDENCIA)).isoformat()
    return [e for e in cand_db.etapas_com_data(limite) if e["situacao"] in (PENDENTE, ANDAMENTO)]

def retornos_atrasados(momento=None):
    """Entrevistas cuja empresa prometeu retorno até uma data que já passou, com a candidatura ainda aberta."""
    hoje = (momento or datetime.now()).date().isoformat()
    return [d for d in cand_db.diarios_recentes(limite=200) if d["retorno_ate"] and d["retorno_ate"] < hoje and d["status"] in cand_db.STATUS_ABERTOS]

def entrevistas_sem_diario(momento=None, dias=7):
    """Entrevistas que já aconteceram e ainda não têm anotação: a memória dura pouco."""
    momento = momento or datetime.now()
    registradas = {d["entrevista_id"] for d in cand_db.diarios_recentes(limite=500)}
    return [e for e in cand_db.entrevistas_desde(momento - timedelta(days=dias))
            if e["status"] == cand_db.ENTREVISTA_REALIZADA and e["id"] not in registradas and datetime.strptime(e["data_hora"], "%Y-%m-%d %H:%M") <= momento]

def propostas_vencendo(momento=None):
    hoje = (momento or datetime.now()).date()
    limite = (hoje + timedelta(days=DIAS_DE_ANTECEDENCIA)).isoformat()
    return [p for p in cand_db.propostas_listar() if p["responder_ate"] and hoje.isoformat() <= p["responder_ate"] <= limite]



# --- Líquido estimado, anúncios parecidos e conferência com o anúncio ---
def estimativa_da_proposta(proposta, cfg=None):
    """A estimativa do líquido (salario_liquido.estimar) com o contrato, o vale-transporte e o custo de passagem que você informou."""
    import modules.config_manager as config_mgr  # Import local: o processo seletivo não depende das configurações
    import modules.salario_liquido as liquido
    cfg = cfg or config_mgr.get_config()
    return liquido.estimar(proposta.get("salario_bruto") or 0, liquido.tipo_de_contrato(proposta.get("contrato")) or liquido.CLT,
                           vale_transporte=liquido.tem_vale_transporte(proposta.get("beneficios")),
                           custo_transporte=float(cfg.get("custo_transporte_mensal") or 0), dependentes=int(cfg.get("dependentes_ir") or 0))

def linhas_extras(propostas, cfg=None):
    """Linhas a mais em Comparar propostas: líquido estimado, o que sobra depois do transporte, comparação com os anúncios e as diferenças
    entre o anúncio, a entrevista e a proposta."""
    import modules.divergencias_oferta as divergencias  # Imports locais: só a comparação usa
    import modules.inteligencia_salarial as salarial
    import modules.salario_liquido as liquido
    estatisticas = salarial.estatisticas(cand_db.vagas_recentes(salarial.DIAS, limite=5000))
    liquidos, sobras, mercado, diferencas = [], [], [], []
    for p in propostas:
        estimativa = estimativa_da_proposta(p, cfg)
        suposto = "" if liquido.tipo_de_contrato(p.get("contrato")) else " (se for CLT)"
        liquidos.append(NAO_INFORMADO if "incompleto" in estimativa else f"~{liquido.reais(estimativa['liquido'])}{suposto}")
        sobras.append("—" if "incompleto" in estimativa else (f"~{liquido.reais(estimativa['efetivo'])}" if estimativa["transporte_por_sua_conta"] or estimativa["vale_transporte"]
                                                             else "informe o gasto com passagem em Configurações"))
        candidatura = cand_db.obter(p["candidatura_id"]) if p.get("candidatura_id") else None
        mercado.append(salarial.comparar_com_os_anuncios(p.get("salario_bruto"), (candidatura or {}).get("categoria"), estatisticas) or "poucos anúncios para comparar")
        if candidatura:
            diario = (cand_db.diarios_da_candidatura(candidatura["id"]) or [None])[0]
            diferencas.append("; ".join(divergencias.diferencas(candidatura, diario, p)) or "nenhuma")
        else:
            diferencas.append("—")
    return [("Líquido estimado (" + liquido.AVISO.split(" (")[0].lower() + ")", liquidos), ("Sobra depois do transporte", sobras),
            ("Comparado aos anúncios", mercado), ("Diferenças do anúncio e da entrevista", diferencas)]
