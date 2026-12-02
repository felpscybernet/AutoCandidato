"""Laboratório da IA, para evoluir o app com dados e não com palpite: reler uma vaga, comparar Gemini e Claude, ver as versões dos prompts, medir os acertos e guardar casos reais para os testes.
Nada aqui envia currículo, e tudo depende de um clique seu: a comparação usa o Claude, que é pago."""
import hashlib
import inspect
import json
import os
import re
from collections import defaultdict
from datetime import datetime

from .utils import REGEX_EMAIL, print_log
import modules.candidaturas as cand_db
import modules.categorias_vaga as categorias
import modules.condicoes_vaga as condicoes_vaga
import modules.curriculo_ia as curriculo_ia
import modules.entrevistas as entrevistas
import modules.ia_cliente as ia
import modules.post_linkedin as post_linkedin
import modules.prazos_vaga as prazos
import modules.vagas_whatsapp as vagas

CAMPOS = (("cargo", "Cargo"), ("empresa", "Empresa"), ("local", "Local"), ("email", "E-mail"), ("whatsapp", "WhatsApp"), ("categoria", "Tipo"))
NOTAS = {"Certo": 1.0, "Parcial": 0.5, "Errado": 0.0}
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_DOS_CASOS = os.path.join(RAIZ, "tests", "fixtures", "casos_reais")
_TELEFONE = re.compile(r"(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?[\s.-]?9?\s?\d{4}[\s.-]?\d{4}(?!\d)")


# --- Reler a vaga e comparar ---
def _lido(vaga):
    return {campo: (vaga.get(campo) or "") for campo, _ in CAMPOS}

def _mais_parecida(lidas, vaga):
    return next((v for v in lidas if vagas._mesmo_cargo(v.get("cargo"), vaga["cargo"])), lidas[0]) if lidas else None

def _diferencas(antes, depois):
    return [(rotulo, antes[campo], depois[campo]) for campo, rotulo in CAMPOS if str(antes[campo]).strip().lower() != str(depois[campo]).strip().lower()]

def reler(vaga):
    """Lê o anúncio de novo com a IA de hoje. Retorna {antes, depois, diferencas}; `depois` vazio se a IA não achou vaga. Nada muda na vaga até você aplicar."""
    lidas = vagas.analisar_com_ia(vaga["texto"])
    nova = _mais_parecida(lidas, vaga)
    antes, depois = _lido(vaga), _lido(nova) if nova else {}
    resultado = {"antes": antes, "depois": depois, "diferencas": _diferencas(antes, depois) if depois else []}
    cand_db.analise_salvar(vaga["id"], json.dumps(antes, ensure_ascii=False), json.dumps(depois, ensure_ascii=False), ia.provedor(), versao_atual("Leitura de vagas"))
    return resultado

def aplicar(vaga_id, depois):
    """Você aceitou a leitura nova: a antiga continua guardada no histórico da vaga. Campo que a IA deixou vazio não apaga o que já existe, principalmente o contato."""
    cand_db.atualizar_vaga_recebida(vaga_id, **{campo: valor for campo, valor in depois.items() if valor})

def comparar_provedores(vaga, nomes=(ia.GEMINI, ia.CLAUDE)):
    """{provedor: leitura ou mensagem de erro} da mesma vaga. Cada provedor responde sozinho, sem cair no outro."""
    resultado = {}
    for nome in nomes:
        try:
            with ia.com_provedor(nome):
                lida = _mais_parecida(vagas.analisar_com_ia(vaga["texto"]), vaga)
            resultado[nome] = _lido(lida) if lida else "Não achou vaga no texto."
        except ia.IAErro as e:
            resultado[nome] = f"Não respondeu: {str(e)[:120]}"
    return resultado

def texto_da_comparacao(resultado):
    linhas = []
    leituras = {nome: lida for nome, lida in resultado.items() if isinstance(lida, dict)}
    for nome, lida in resultado.items():
        if not isinstance(lida, dict):
            linhas.append(f"{nome}: {lida}")
    for campo, rotulo in CAMPOS:
        valores = {nome: lida[campo] for nome, lida in leituras.items()}
        marca = "  " if len({str(v).lower() for v in valores.values()}) <= 1 else "≠ "
        linhas.append(marca + f"{rotulo}: " + "  |  ".join(f"{nome}: {valor or '—'}" for nome, valor in valores.items()))
    return "\n".join(linhas)


# --- Versões dos prompts ---
def _prompts():
    return {"Leitura de vagas": vagas.analisar_com_ia, "Nota de compatibilidade": curriculo_ia._compatibilidade_ia, "Carta sob medida": curriculo_ia.gerar_carta_sob_medida,
            "Preparação para entrevista": entrevistas.preparar_entrevista, "Post do LinkedIn": post_linkedin._prompt}

def _impressao(funcao):
    try:
        fonte = inspect.getsource(funcao)
    except (OSError, TypeError):
        return "", ""
    return hashlib.sha1(fonte.encode("utf-8")).hexdigest()[:10], fonte

def registrar_versoes():
    """Na abertura do app: se o texto de um prompt mudou no código, nasce uma versão nova, com a data. Retorna quantas."""
    novas = 0
    for tarefa, funcao in _prompts().items():
        versao, fonte = _impressao(funcao)
        if versao:
            novas += cand_db.prompt_registrar(versao, tarefa, fonte)
    return novas

def versao_atual(tarefa):
    return _impressao(_prompts()[tarefa])[0]

def versoes():
    """[{tarefa, versao, criado_em, vagas, nota_media}]. As vagas e a nota são as lidas enquanto aquela versão valia, sempre que a tarefa for a leitura de vagas."""
    linhas = cand_db.prompts_listar()
    vagas_lidas = cand_db.vagas_recentes(100000, limite=100000)
    for indice, linha in enumerate(linhas):
        fim = next((l["criado_em"] for l in reversed(linhas[:indice]) if l["tarefa"] == linha["tarefa"]), "9999")
        grupo = [v for v in vagas_lidas if linha["criado_em"] <= v["recebida_em"] < fim and v["compatibilidade"] is not None] if linha["tarefa"] == "Leitura de vagas" else []
        linha.update(vagas=len(grupo), nota_media=round(sum(v["compatibilidade"] for v in grupo) / len(grupo)) if grupo else None)
    return linhas


# --- Medir os acertos ---
def amostra(limite=10):
    """Vagas lidas pela IA que você ainda não conferiu, das mais novas para as mais antigas."""
    feitas = cand_db.avaliacoes_vagas()
    return [v for v in cand_db.listar_vagas_recebidas(limite=500) if v["leitura"] == "IA" and v["id"] not in feitas][:limite]

def avaliar(vaga_id, notas, modelo=None):
    """notas: {campo: 'Certo', 'Parcial' ou 'Errado'}. Campo sem nota fica de fora da conta."""
    cand_db.avaliacao_salvar(vaga_id, modelo or ia.provedor(), json.dumps(notas, ensure_ascii=False))

def metricas():
    """{modelo: {campo: (porcentagem de acerto, quantas conferidas)}}. Mostra tarefa por tarefa, sem o conteúdo dos anúncios."""
    somas = defaultdict(lambda: defaultdict(list))
    for avaliacao in cand_db.avaliacoes_listar():
        for campo, nota in json.loads(avaliacao["notas"]).items():
            if nota in NOTAS:
                somas[avaliacao["modelo"]][campo].append(NOTAS[nota])
    return {modelo: {campo: (round(100 * sum(n) / len(n)), len(n)) for campo, n in campos.items()} for modelo, campos in somas.items()}

def texto_das_metricas():
    dados = metricas()
    if not dados:
        return "Nenhuma leitura conferida ainda."
    rotulos = dict(CAMPOS)
    return "\n".join(f"{modelo}: " + ", ".join(f"{rotulos.get(campo, campo)} {taxa}% ({n})" for campo, (taxa, n) in campos.items()) for modelo, campos in dados.items())


# --- Casos reais para os testes ---
def anonimizar(texto):
    """Tira e-mail e telefone. O resto do anúncio é público e é o que os leitores precisam ver."""
    return _TELEFONE.sub("(61) 90000-0000", re.sub(REGEX_EMAIL, "contato@exemplo.com", texto or ""))

def resultado_dos_leitores(texto, hoje):
    """O que os leitores locais entendem do anúncio: é isso que o teste compara."""
    prazo, _ = prazos.extrair_prazo(texto, hoje)
    condicoes = condicoes_vaga.extrair(texto)
    return {"prazo": prazo.isoformat() if prazo else "", "urgente": prazos.urgencia(texto), "tipo": categorias.classificar(texto) or "", "salario": condicoes.get("salario") or "",
            "contrato": condicoes.get("contrato") or "", "modalidade": condicoes.get("modalidade") or ""}

def salvar_caso(vaga, pasta=PASTA_DOS_CASOS, hoje=None):
    """A vaga vira um caso de teste permanente, sem e-mail e sem telefone. Retorna o caminho."""
    hoje = hoje or datetime.now().date()
    texto = anonimizar(vaga["texto"])
    os.makedirs(pasta, exist_ok=True)
    caminho = os.path.join(pasta, f"caso_{hashlib.sha1(texto.encode('utf-8')).hexdigest()[:10]}.json")
    with open(caminho, "w", encoding="utf-8", newline="\n") as arquivo:
        json.dump({"data": hoje.isoformat(), "texto": texto, "esperado": resultado_dos_leitores(texto, hoje)}, arquivo, ensure_ascii=False, indent=1)
    print_log(f"Caso de teste guardado: {os.path.basename(caminho)}.")
    return caminho
