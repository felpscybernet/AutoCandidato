"""Ponto único de acesso à IA: usa o Google Gemini (gratuito) ou o Claude (pago), conforme as Configurações.
Os módulos montam partes e schemas no formato do Gemini; o claude_api traduz para o formato do Claude."""
import threading
from contextlib import contextmanager
from datetime import datetime

from .utils import print_log
import modules.camada_ia as camada
import modules.claude_api as claude
import modules.config_manager as config_mgr
import modules.gemini_api as gemini

GEMINI, CLAUDE = "Gemini", "Claude"
PROVEDORES = {GEMINI: gemini, CLAUDE: claude}
VARIAVEL_DA_CHAVE = {GEMINI: "GEMINI_API_KEY", CLAUDE: "ANTHROPIC_API_KEY"}
_forcado = threading.local()  # Provedor pedido para uma comparação, só nesta thread

limpar_bloco_codigo = gemini.limpar_bloco_codigo  # Qualquer IA às vezes coloca cercas ``` em volta do texto
P1, P2, P3 = camada.P1, camada.P2, camada.P3  # 1: recrutador e vagas da Rainha; 2: nota e carta das vagas; 3: post e nota de vaga de site


class IAErro(Exception):
    """Erro de qualquer provedor de IA (chave ausente ou inválida, sem créditos, sobrecarga, resposta vazia ou inválida)."""


def provedor():
    """Provedor escolhido em Configurações ('Gemini' ou 'Claude')."""
    escolhido = getattr(_forcado, "nome", None) or config_mgr.get_config().get("ia_provedor")
    return escolhido if escolhido in PROVEDORES else GEMINI

@contextmanager
def com_provedor(nome):
    """Dentro do 'with', as chamadas desta thread vão para esse provedor, sem cair no outro: serve para comparar os dois."""
    _forcado.nome = nome
    try:
        yield
    finally:
        _forcado.nome = None

def _configurado(nome):
    return gemini.gemini_configurado() if nome == GEMINI else claude.claude_configurado()

def ia_configurada():
    """True se o provedor escolhido tem API Key."""
    return _configurado(provedor())

def modelo_da_tarefa(tarefa, nome_do_provedor):
    """O modelo escolhido para a tarefa ('triagem' ou 'carta'), se for desse provedor; None usa o modelo principal."""
    modelo = (config_mgr.get_config().get(f"modelo_{tarefa}") or "").strip() if tarefa else ""
    prefixo = "gemini" if nome_do_provedor == GEMINI else "claude"
    return modelo if modelo.lower().startswith(prefixo) else None

def _contar_chamada():
    """Quantas vezes a IA foi usada hoje (aparece no Início: a cota grátis tem limite por dia)."""
    import modules.candidaturas as cand_db  # Import local: o banco é opcional para quem só usa a IA
    chave = f"ia_chamadas:{datetime.now():%Y-%m-%d}"
    try:
        cand_db.meta_salvar(chave, int(cand_db.meta_obter(chave, 0) or 0) + 1)
    except Exception:
        pass  # A contagem nunca atrapalha a chamada

def chamadas_hoje():
    import modules.candidaturas as cand_db
    try:
        return int(cand_db.meta_obter(f"ia_chamadas:{datetime.now():%Y-%m-%d}", 0) or 0)
    except Exception:
        return 0  # Sem o banco (ex.: só a IA em uso), a contagem não atrapalha

def _mascara_do_perfil():
    try:
        import modules.profile_manager as profile_mgr  # Import local: o perfil é opcional para quem só usa a IA
        return camada.Mascara(profile_mgr.get_active_profile_data("seu_nome_completo") or "", profile_mgr.get_active_profile_data("seu_primeiro_nome") or "")
    except Exception:
        return camada.Mascara()

def _protegido(parts, prioridade, chamar):
    """A prioridade (a cota guardada para os recrutadores) e a máscara dos dados pessoais em volta de um pedido."""
    cfg = config_mgr.get_config()
    pode, motivo = camada.pode_chamar(prioridade, chamadas_hoje(), cfg)
    if not pode:
        raise IAErro(motivo)
    if not cfg.get("ia_mascarar_dados", True):
        return chamar(parts)
    mascara = _mascara_do_perfil()
    resposta = mascara.devolver(chamar(camada.mascarar_partes(parts, mascara)))
    if mascara.mapa and camada.marca_quebrada(resposta):
        raise IAErro("a IA estragou uma das marcas dos seus dados (telefone, e-mail ou nome) e a resposta não foi usada")
    if not any("inline_data" in p for p in parts):  # Com imagem, os contatos vêm da própria imagem
        inventados = mascara.contatos_inventados(resposta)
        if inventados:
            print_log(f"IA: {len(inventados)} contato(s) que não estavam no pedido saíram da resposta (a IA não pode inventar contato).")
            resposta = camada.tirar_contatos_inventados(resposta, inventados)
    return resposta

def _executar(pedido, tarefa=None, sem_reserva=False):
    """pedido(módulo do provedor, modelo da tarefa) faz a chamada. Se o provedor escolhido estiver indisponível (sobrecarga, limite de uso
    ou sem créditos) e a opção estiver ligada, tenta o outro provedor, desde que ele tenha API Key. Com sem_reserva, não tenta: serve para
    as tarefas em segundo plano, que não podem gastar o provedor pago sem você ver."""
    principal = provedor()
    reserva = CLAUDE if principal == GEMINI else GEMINI
    sem_reserva = sem_reserva or bool(getattr(_forcado, "nome", None))
    _contar_chamada()
    try:
        return pedido(PROVEDORES[principal], modelo_da_tarefa(tarefa, principal))
    except (gemini.GeminiErro, claude.ClaudeErro) as erro:
        if sem_reserva or not (erro.indisponivel and config_mgr.get_config().get("ia_trocar_provedor_se_falhar") and _configurado(reserva)):
            raise IAErro(str(erro)) from erro
        print_log(f"{principal} indisponível ({erro}). Tentando com o {reserva}...")
        try:
            return pedido(PROVEDORES[reserva], modelo_da_tarefa(tarefa, reserva))
        except (gemini.GeminiErro, claude.ClaudeErro) as erro_reserva:
            raise IAErro(f"{principal}: {erro}\n\n{reserva}: {erro_reserva}") from erro_reserva

def gerar_conteudo(parts, generation_config=None, timeout=60, tarefa=None, prioridade=P2):
    """Envia as partes (texto/imagem/PDF, no formato do Gemini) à IA e retorna o texto da resposta."""
    return _protegido(parts, prioridade, lambda p: _executar(lambda modulo, modelo: modulo.gerar_conteudo(p, generation_config, timeout, modelo), tarefa))

def gerar_json(parts, schema, temperature=0.2, timeout=90, guardar=False, tarefa=None, sem_reserva=False, prioridade=P2):
    """Pede uma resposta estruturada (JSON) seguindo o schema (no formato do Gemini). Com guardar=True, a mesma pergunta
    (mesmo texto, imagem e schema) é respondida pela memória do app por 30 dias, sem gastar a cota da IA."""
    chave = _chave_da_pergunta(parts, schema, temperature) if guardar else None
    guardada = _memoria(chave) if chave else None
    if guardada is not None:
        return guardada
    resposta = _protegido(parts, prioridade, lambda p: _executar(lambda modulo, modelo: modulo.gerar_json(p, schema, temperature, timeout, modelo), tarefa, sem_reserva))
    if chave:
        _guardar(chave, resposta)
    return resposta

def _chave_da_pergunta(parts, schema, temperature):
    import hashlib
    import json
    conteudo = json.dumps([parts, schema, temperature, provedor()], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()

def _memoria(chave):
    import json
    import modules.candidaturas as cand_db  # Import local: o banco é opcional para quem só usa a IA
    try:
        texto = cand_db.cache_ia_obter(chave)
        return json.loads(texto) if texto else None
    except Exception:
        return None

def _guardar(chave, resposta):
    import json
    import modules.candidaturas as cand_db
    try:
        cand_db.cache_ia_salvar(chave, json.dumps(resposta, ensure_ascii=False))
    except Exception as e:
        print_log(f"Não foi possível guardar a resposta da IA: {e}")
