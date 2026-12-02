"""O que os seus próprios dados mostram: o que dá resposta, por que recusam, onde estão as vagas e quanto tempo o app já poupou.
Só conta o que está no banco. Com poucos envios num grupo, ele fica de fora: taxa de 100% em uma candidatura não quer dizer nada."""
import re
from collections import Counter
from datetime import datetime, timedelta

from .utils import converter_data, remover_acentos
import modules.candidaturas as cand_db
import modules.logistica_vaga as logistica
import modules.vagas_whatsapp as vagas

MINIMO_POR_GRUPO = 5
MINUTOS_POR_CANDIDATURA = 12  # Estimativa: ler a vaga, adaptar a mensagem e anexar o currículo
MINUTOS_POR_VAGA_LIDA = 1
DIAS_DA_RECORRENCIA, REPETICOES_DE_FANTASMA = 90, 4
DIAS_DA_SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_NOMES_DOS_LUGARES = {remover_acentos(cidade).lower(): cidade for cidades in logistica.ZONAS.values() for cidade in cidades}
_NIVEL = re.compile(r"(?i)\b(?:j[úu]nior|jr\.?|pleno|s[êe]nior|sr\.?|i{1,3}|\d+)\b")
_DEPOIS_DO_CARGO = re.compile(r"\s*[-–|(/,].*$")


def _acompanhadas():
    """As importadas do histórico antigo não contam: não tinham como ter a resposta acompanhada."""
    return [c for c in cand_db.listar() if c["status"] != cand_db.NAO_ENTREGUE and c["origem"] != "Importado do histórico"]

def _taxas(candidaturas, grupo):
    """[(grupo, envios, respostas, entrevistas)] dos grupos com envios suficientes, da maior taxa para a menor."""
    contagem = {}
    for c in candidaturas:
        nome = grupo(c)
        if nome:
            atual = contagem.setdefault(nome, [0, 0, 0])
            atual[0] += 1
            atual[1] += c["status"] in cand_db.RESPONDIDAS
            atual[2] += c["status"] in (cand_db.ENTREVISTA, cand_db.OFERTA)
    linhas = [(nome, *numeros) for nome, numeros in contagem.items() if numeros[0] >= MINIMO_POR_GRUPO]
    return sorted(linhas, key=lambda l: (-l[2] / l[1], -l[1]))

def _cargo_base(texto):
    """'Auxiliar Administrativo Jr - Asa Sul' e 'Auxiliar administrativo' são o mesmo cargo."""
    return " ".join(_NIVEL.sub(" ", _DEPOIS_DO_CARGO.sub("", texto or "")).split()).capitalize()

def _periodo(data):
    if not data:
        return ""
    return "manhã" if data.hour < 12 else "tarde" if data.hour < 18 else "noite"

def padroes():
    """O que está dando resultado, por cargo, tipo, canal, região, horário e dia da semana."""
    candidaturas = _acompanhadas()
    locais = cand_db.locais_das_candidaturas()
    return {"Cargo": _taxas(candidaturas, lambda c: _cargo_base(c["vaga"])), "Tipo de vaga": _taxas(candidaturas, lambda c: c.get("categoria")),
            "Canal": _taxas(candidaturas, lambda c: cand_db.canal_da_candidatura(c["destinatario"])), "Região": _taxas(candidaturas, lambda c: lugar(locais.get(c["id"]))),
            "Horário do envio": _taxas(candidaturas, lambda c: _periodo(converter_data(c["criado_em"]))),
            "Dia da semana": _taxas(candidaturas, lambda c: DIAS_DA_SEMANA[converter_data(c["criado_em"]).weekday()] if converter_data(c["criado_em"]) else "")}

def texto_dos_padroes():
    linhas = [f"{titulo}: " + "; ".join(f"{nome} {100 * respostas / envios:.0f}% ({respostas} de {envios})" for nome, envios, respostas, _ in grupos[:3])
              for titulo, grupos in padroes().items() if grupos]
    return linhas or [f"Ainda é cedo: nenhum grupo tem {MINIMO_POR_GRUPO} envios acompanhados."]

def lugar(local):
    """'Brasília, DF', 'Brasilia - DF' e 'BRASILIA/DF' são o mesmo lugar, com o nome bem escrito."""
    nome = re.split(r"\s[-–]\s|,|/", local or "")[0].strip()
    return _NOMES_DOS_LUGARES.get(remover_acentos(nome).lower(), nome.title())


# --- Recusas ---
def recusas():
    """Por que recusaram e o que as vagas recusadas pediam que o seu currículo não tem."""
    recusadas = cand_db.listar(status=cand_db.RECUSADO)
    habilidades = Counter(h for c in recusadas for h in vagas.termos_que_faltam({"texto": c["texto_vaga"]}))
    por_tipo = {}
    for c in recusadas:
        grupo = por_tipo.setdefault(c.get("categoria") or "Sem tipo", Counter())
        grupo[c.get("motivo_recusa") or "Sem motivo informado"] += 1
    return {"total": len(recusadas), "motivos": cand_db.motivos_de_recusa(), "por_tipo": por_tipo, "faltou": habilidades.most_common(5)}

def texto_das_recusas():
    dados = recusas()
    if not dados["total"]:
        return ["Nenhuma recusa registrada."]
    linhas = [f"{dados['total']} recusa(s)."]
    if dados["motivos"]:
        linhas.append("Motivos: " + ", ".join(f"{motivo} ({n})" for motivo, n in dados["motivos"].items()))
    if dados["faltou"]:
        linhas.append("Pediam e o seu currículo não tem: " + ", ".join(f"{h} ({n})" for h, n in dados["faltou"]))
    return linhas


# --- Vagas que voltam sempre ---
def vezes_anunciada(vaga, dias=DIAS_DA_RECORRENCIA):
    """Quantas vezes a mesma empresa anunciou um cargo parecido nos últimos dias, contando esta."""
    empresa = cand_db._comparavel(vaga.get("empresa"))
    if empresa in cand_db._EMPRESAS_SEM_NOME or not vaga.get("cargo"):
        return 0
    return sum(1 for v in cand_db.vagas_recentes(dias, limite=2000)
               if cand_db._comparavel(v["empresa"]) == empresa and vagas._mesmo_cargo(vaga["cargo"], v["cargo"]))

def aviso_de_vaga_fantasma(vaga):
    vezes = vezes_anunciada(vaga)
    return f"Esta empresa anunciou cargo parecido {vezes} vezes em {DIAS_DA_RECORRENCIA} dias: pode ser vaga sempre aberta." if vezes >= REPETICOES_DE_FANTASMA else ""


# --- Agências de RH ---
# 'Recrutamento e seleção' não entra: em anúncio real, é tarefa de vaga de RH, não sinal de agência
_AGENCIA = re.compile(r"(?i)\b(?:consultoria de rh|ag[êe]ncia de empregos?|ciee|iel|nube|mudes|sine)\b")

def parece_agencia(vaga):
    """Agência publica várias vagas no mesmo contato: o limite de uma vaga por dia para o mesmo contato já protege você de parecer insistente."""
    if _AGENCIA.search(f"{vaga.get('empresa') or ''}\n{vaga.get('texto') or ''}"):
        return True
    contato = vaga.get("email") or vaga.get("whatsapp")
    empresas = {cand_db._comparavel(v["empresa"]) for v in cand_db.vagas_recentes(30, limite=2000) if contato and contato in (v["email"], v["whatsapp"])}
    return len(empresas - cand_db._EMPRESAS_SEM_NOME) >= 3


# --- Mapa de oportunidades ---
def mapa(dias=30):
    """[(lugar, vagas, candidaturas, entrevistas)], do lugar com mais vagas para o com menos."""
    com_entrevista = {e["candidatura_id"] for e in cand_db.entrevistas_desde(datetime.now() - timedelta(days=dias))}
    lugares = {}
    for v in cand_db.vagas_recentes(dias, limite=2000):
        nome = lugar(v["local"])
        if nome:
            linha = lugares.setdefault(nome, [0, 0, 0])
            linha[0] += 1
            linha[1] += bool(v["candidatura_id"])
            linha[2] += v["candidatura_id"] in com_entrevista
    return sorted(((nome, *n) for nome, n in lugares.items()), key=lambda l: -l[1])


# --- Metas e impacto ---
def semanas(quantas=8, momento=None):
    """[(segunda-feira, candidaturas, entrevistas marcadas)] das últimas semanas, da mais antiga para a atual."""
    momento = momento or datetime.now()
    segunda = (momento - timedelta(days=momento.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    datas = [converter_data(c["criado_em"]) for c in cand_db.listar() if c["origem"] != "Importado do histórico"]
    entrevistas = [converter_data(e) for e in cand_db.datas_das_entrevistas()]
    linhas = []
    for i in reversed(range(quantas)):
        inicio, fim = segunda - timedelta(weeks=i), segunda - timedelta(weeks=i - 1)
        linhas.append((inicio, sum(1 for d in datas if d and inicio <= d < fim), sum(1 for d in entrevistas if d and inicio <= d < fim)))
    return linhas

def impacto():
    """Números do projeto. O tempo poupado é uma estimativa, e o texto diz isso."""
    funil = cand_db.resumo_funil()
    lidas = len(cand_db.listar_vagas_recebidas(limite=100000))
    horas = (funil["total"] * MINUTOS_POR_CANDIDATURA + lidas * MINUTOS_POR_VAGA_LIDA) / 60
    return {"vagas": lidas, "candidaturas": funil["total"], "respostas": funil["responderam"], "entrevistas": funil["entrevistas"], "ofertas": funil["ofertas"], "horas": round(horas, 1)}

def texto_do_impacto():
    dados = impacto()
    return [f"{dados['vagas']} vagas lidas, {dados['candidaturas']} candidaturas, {dados['respostas']} respostas e {dados['entrevistas']} entrevistas.",
            f"Tempo poupado: cerca de {dados['horas']:.0f} horas (estimativa de {MINUTOS_POR_CANDIDATURA} min por candidatura e {MINUTOS_POR_VAGA_LIDA} min por vaga lida)."]



# --- Chance de resposta, mudança no mercado e empresas que contratam sempre ---
MINIMO_PARA_CHANCE, DIAS_PARA_CONTAR = 10, 7
_NOME_DO_CANAL = {"email": "E-mail", "whatsapp": "WhatsApp", "link": "Link de inscrição", "presencial": "Presencial"}

def chance_de_resposta(vaga, candidaturas=None, agora=None):
    """'Chance de resposta: 30% (12 de 40 envios de Operacional por e-mail; 3 viraram entrevista)', pelo grupo mais parecido com envios
    suficientes. Envio de menos de 7 dias ainda não teve tempo de resposta e fica de fora. Sem grupo com 10 envios, ''."""
    agora = agora or datetime.now()
    limite = agora - timedelta(days=DIAS_PARA_CONTAR)
    candidaturas = [c for c in (candidaturas if candidaturas is not None else _acompanhadas())
                    if (converter_data(c.get("criado_em")) or agora) <= limite]
    categoria, canal = vaga.get("categoria"), _NOME_DO_CANAL.get(vagas.canal_da_vaga(vaga))
    grupos = ((f"{categoria} por {canal}", lambda c: c.get("categoria") == categoria and cand_db.canal_da_candidatura(c["destinatario"]) == canal),
              (categoria, lambda c: c.get("categoria") == categoria), (f"envios por {canal}", lambda c: cand_db.canal_da_candidatura(c["destinatario"]) == canal))
    for nome, do_grupo in grupos:
        if not nome or "None" in nome:
            continue
        escolhidas = [c for c in candidaturas if do_grupo(c)]
        if len(escolhidas) >= MINIMO_PARA_CHANCE:
            respostas = sum(c["status"] in cand_db.RESPONDIDAS for c in escolhidas)
            entrevistas = sum(c["status"] in (cand_db.ENTREVISTA, cand_db.OFERTA) for c in escolhidas)
            return (f"Chance de resposta: {100 * respostas / len(escolhidas):.0f}% ({respostas} de {len(escolhidas)} envios de {nome}"
                    + (f"; {entrevistas} viraram entrevista)" if entrevistas else ")"))
    return ""

def mudanca_de_mercado(agora=None, dias=30, minimo=5, limite_de_variacao=30):
    """['Administrativo: +40% (10 → 14 vagas)'] dos tipos de vaga que cresceram ou caíram 30% ou mais entre os últimos 30 dias e os 30 de antes."""
    agora = agora or datetime.now()
    meio, inicio = agora - timedelta(days=dias), agora - timedelta(days=2 * dias)
    antes, depois = Counter(), Counter()
    for v in cand_db.vagas_recentes(2 * dias + 1, limite=5000):
        data = converter_data(v.get("recebida_em"))
        if not data or not v.get("categoria"):
            continue
        if data >= meio:
            depois[v["categoria"]] += 1
        elif data >= inicio:
            antes[v["categoria"]] += 1
    linhas = []
    for categoria in sorted(set(antes) | set(depois)):
        a, d = antes[categoria], depois[categoria]
        if max(a, d) < minimo or not a:
            continue
        variacao = 100 * (d - a) / a
        if abs(variacao) >= limite_de_variacao:
            linhas.append(f"{categoria}: {variacao:+.0f}% ({a} → {d} vagas)")
    return linhas

def empresas_que_contratam(agora=None, dias=90, minimo=3):
    """[(empresa, cargos diferentes, vagas)] das empresas que anunciaram 3 cargos diferentes ou mais em 90 dias: contratam sempre, vale
    estar no banco de talentos delas. O mesmo cargo repetido não conta (pode ser vaga que nunca fecha)."""
    import modules.rede_contatos as rede  # Import local: a rede usa as candidaturas
    agora = agora or datetime.now()
    inicio = agora - timedelta(days=dias)
    grupos = {}
    for v in cand_db.vagas_recentes(dias + 1, limite=5000):
        empresa = (v.get("empresa") or "").strip()
        if not empresa or remover_acentos(empresa).lower() in ("confidencial", "empresa confidencial", "sigilosa") or (converter_data(v.get("recebida_em")) or agora) < inicio:
            continue
        nome, cargos, vagas_da_empresa = grupos.setdefault(rede.chave_da_empresa(empresa), [empresa, set(), 0])
        cargos.add(_cargo_base(v.get("cargo")).lower())
        grupos[rede.chave_da_empresa(empresa)][2] = vagas_da_empresa + 1
    linhas = [(nome, len(cargos), quantas) for nome, cargos, quantas in grupos.values() if len(cargos) >= minimo]
    return sorted(linhas, key=lambda l: (-l[1], -l[2], l[0]))
