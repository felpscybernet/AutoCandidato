"""Cliente mínimo da API Google Gemini, compartilhado por todos os módulos."""
import json
import os
import re
import threading
import time

import requests

from .utils import print_log, na_ui
import modules.config_manager as config_mgr

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

# O Google aposenta modelos e às vezes fica sobrecarregado (HTTP 503). Nesses casos o app tenta estes, em ordem
# (os "lite" primeiro: são os mais rápidos e os que menos esgotam a cota gratuita).
MODELOS_RESERVA = ["gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash", "gemini-flash-latest", "gemini-3-flash-preview"]
STATUS_TEMPORARIOS = {429, 500, 502, 503, 504}  # Sobrecarga ou limite de uso: vale tentar outro modelo
MAX_TENTATIVAS = 8           # Erros 503 chegam rápido; quem limita de fato é o tempo total
TEMPO_MAXIMO_TOTAL = 90      # Segundos somando todas as tentativas
TIMEOUT_TENTATIVA = 30       # Nenhuma tentativa espera mais que isso (tarefas longas: 45 s)
# Todos sobrecarregados: espera isso e tenta de novo os que deram 503, se ainda houver tempo. Em 03/12/2026 os cinco deram 503 em 35 s e o
# app desistia com quase um minuto sobrando; a sobrecarga costuma passar em segundos (um 503 e, 2 s depois, outro modelo respondia)
ESPERA_PARA_REPETIR = 5
# Quanto tempo evitar um modelo que falhou: cota esgotada (429) dura bem mais que uma sobrecarga (503)
PAUSA_APOS_FALHA = {"cota": 15 * 60, "sobrecarga": 2 * 60, "demora": 3 * 60, "aposentado": 24 * 3600}

_lock_memoria = threading.Lock()
_pausados = {}        # modelo -> até quando (time.monotonic()) ele deve ser evitado
_ultimo_que_funcionou = None


class GeminiErro(Exception):
    """Erro ao chamar a API Gemini (chave ausente, HTTP, resposta vazia ou inválida)."""
    def __init__(self, mensagem, indisponivel=False):
        super().__init__(mensagem)
        self.indisponivel = indisponivel  # Sobrecarga ou limite de uso: outro provedor pode responder


def obter_api_key():
    """A variável de ambiente GEMINI_API_KEY tem prioridade sobre o config.json."""
    return os.getenv("GEMINI_API_KEY") or config_mgr.get_config().get("gemini_api_key", "")

def gemini_configurado():
    return bool(obter_api_key())

def _modelo():
    return config_mgr.get_config().get("gemini_model") or config_mgr.DEFAULT_CONFIG["gemini_model"]

def _erro_da_resposta(resposta):
    """Retorna (status, mensagem, erro) do JSON de erro da API."""
    try:
        erro = resposta.json().get("error", {})
    except ValueError:
        return "", resposta.text[:300], {}
    return erro.get("status", ""), erro.get("message", "") or resposta.text[:300], erro

def _mensagem_erro_http(resposta):
    """Traduz os erros mais comuns da API para uma orientação clara."""
    status, mensagem, erro = _erro_da_resposta(resposta)
    if "API key not valid" in mensagem or "API_KEY_INVALID" in json.dumps(erro) or "expired" in mensagem.lower():
        return "a chave da API é inválida, expirou ou foi revogada. Gere uma nova em https://aistudio.google.com/apikey"
    if status == "RESOURCE_EXHAUSTED":
        return "o limite de uso da API foi atingido. Aguarde alguns minutos ou confira sua cota no Google AI Studio."
    if status == "PERMISSION_DENIED":
        return "a chave não tem permissão para usar a API Gemini (confira o projeto da chave no Google AI Studio)."
    return mensagem[:300]

def _modelo_recomendado(mensagem):
    """Quando aposenta um modelo, o Google indica o substituto: '... use models/gemini-3.8-flash ...'."""
    achado = re.search(r"use models/([\w.\-]+)", mensagem or "")
    return achado.group(1) if achado else None

def _texto_da_resposta(resposta):
    dados = resposta.json()
    candidatos = dados.get("candidates") or []
    if not candidatos:
        raise GeminiErro(f"A API Gemini não retornou conteúdo. Feedback: {dados.get('promptFeedback')}")
    texto = "".join(p.get("text", "") for p in candidatos[0].get("content", {}).get("parts", []))
    if not texto.strip():
        raise GeminiErro(f"Resposta vazia da API Gemini (motivo: {candidatos[0].get('finishReason')}).")
    return texto

def limpar_memoria_de_falhas():
    """Esquece quais modelos falharam (usado nos testes e quando a chave muda)."""
    global _ultimo_que_funcionou
    with _lock_memoria:
        _pausados.clear()
        _ultimo_que_funcionou = None

def _pausar(modelo, motivo):
    with _lock_memoria:
        _pausados[modelo] = time.monotonic() + PAUSA_APOS_FALHA[motivo]

def _disponivel(modelo):
    return _pausados.get(modelo, 0) <= time.monotonic()

def _fila_de_modelos(principal):
    """Ordem de tentativa: o configurado, o último que respondeu e os reserva. Quem falhou há pouco vai para o fim,
    assim as chamadas seguintes não perdem tempo com um modelo com a cota esgotada ou sobrecarregado."""
    ordem = list(dict.fromkeys([principal, _ultimo_que_funcionou] + MODELOS_RESERVA))
    ordem = [m for m in ordem if m]
    return [m for m in ordem if _disponivel(m)] + [m for m in ordem if not _disponivel(m)]

def _gerar(parts, generation_config=None, timeout=60, api_key=None, modelo=None):
    """Faz a chamada com troca automática de modelo. Retorna (texto, modelo_que_respondeu)."""
    global _ultimo_que_funcionou
    api_key = api_key or obter_api_key()
    if not api_key:
        raise GeminiErro("API Key do Gemini não configurada (defina GEMINI_API_KEY ou preencha em Configurações).")
    payload = {"contents": [{"parts": parts}]}
    if generation_config:
        payload["generationConfig"] = generation_config

    principal = modelo or _modelo()
    fila = _fila_de_modelos(principal)
    limite_por_tentativa = min(timeout, 45 if timeout > 90 else TIMEOUT_TENTATIVA)
    principal_aposentado, ultimo_erro, tentativas, inicio = False, "", 0, time.monotonic()
    repetir = []  # Os que deram sobrecarga: voltam depois de uma espera curta (cota esgotada e demora não voltam)

    while tentativas < MAX_TENTATIVAS and time.monotonic() - inicio < TEMPO_MAXIMO_TOTAL:
        if not fila:
            if not repetir or time.monotonic() - inicio + ESPERA_PARA_REPETIR >= TEMPO_MAXIMO_TOTAL:
                break
            print_log(f"Gemini: todos os modelos estão sobrecarregados. Tentando de novo em {ESPERA_PARA_REPETIR} segundos...")
            time.sleep(ESPERA_PARA_REPETIR)
            fila, repetir = repetir, []
        atual = fila.pop(0)
        tentativas += 1
        try:
            # A chave vai no cabeçalho (não na URL) para não aparecer em logs/proxies.
            resposta = requests.post(API_URL.format(modelo=atual), json=payload, headers={"x-goog-api-key": api_key},
                                     timeout=limite_por_tentativa)
        except requests.Timeout:
            ultimo_erro = f"o modelo '{atual}' demorou demais para responder"
            _pausar(atual, "demora")
            print_log(f"Gemini: {ultimo_erro}. Tentando outro modelo...")
            continue
        except requests.RequestException as e:
            raise GeminiErro(f"Falha de conexão com a API Gemini (confira sua internet): {e}") from e

        if resposta.status_code == 200:
            texto = _texto_da_resposta(resposta)
            if atual != principal:
                print_log(f"Gemini: respondido pelo modelo '{atual}' ('{principal}' está indisponível).")
                if principal_aposentado and modelo is None:
                    na_ui(config_mgr.definir_valor, "gemini_model", atual)  # Passa a usar o modelo que funciona
            with _lock_memoria:
                _ultimo_que_funcionou = atual
                _pausados.pop(atual, None)
            return texto, atual

        status, mensagem, _ = _erro_da_resposta(resposta)
        if resposta.status_code == 404:  # Modelo aposentado ou inexistente
            principal_aposentado = principal_aposentado or atual == principal
            _pausar(atual, "aposentado")
            recomendado = _modelo_recomendado(mensagem)
            if recomendado and recomendado not in fila and recomendado != atual:
                fila.insert(0, recomendado)
            ultimo_erro = f"o modelo '{atual}' não está mais disponível"
            print_log(f"Gemini: {ultimo_erro}.")
            continue
        if resposta.status_code in STATUS_TEMPORARIOS:
            cota = resposta.status_code == 429
            _pausar(atual, "cota" if cota else "sobrecarga")
            if not cota:
                repetir.append(atual)
            ultimo_erro = (f"o modelo '{atual}' atingiu o limite de uso gratuito (HTTP 429)" if cota
                           else f"o modelo '{atual}' está sobrecarregado (HTTP {resposta.status_code})")
            print_log(f"Gemini: {ultimo_erro}. Tentando outro modelo...")
            continue
        raise GeminiErro(f"API Gemini retornou HTTP {resposta.status_code}: {_mensagem_erro_http(resposta)}")

    raise GeminiErro("Nenhum modelo do Gemini respondeu agora: os servidores do Google parecem sobrecarregados. "
                     f"Tente de novo em alguns minutos.\n(Último erro: {ultimo_erro})", indisponivel=True)

def gerar_conteudo(parts, generation_config=None, timeout=60, modelo=None):
    """Envia as partes (texto/imagem) ao Gemini e retorna o texto da resposta."""
    return _gerar(parts, generation_config, timeout, modelo=modelo)[0]

def testar(api_key, modelo=None):
    """Teste rápido de chave/modelo. Retorna (modelo_que_respondeu, resposta)."""
    texto, usado = _gerar([{"text": "Responda apenas: API Gemini OK"}], {"temperature": 0}, timeout=30, api_key=api_key, modelo=modelo)
    return usado, texto.strip()

def gerar_json(parts, schema, temperature=0.2, timeout=90, modelo=None):
    """Pede uma resposta estruturada (JSON) seguindo o schema informado."""
    texto = gerar_conteudo(parts, {"responseMimeType": "application/json", "responseSchema": schema,
                                   "temperature": temperature}, timeout, modelo)
    try:
        return json.loads(texto)
    except json.JSONDecodeError as e:
        print_log(f"Resposta JSON inválida do Gemini: {texto[:500]}")
        raise GeminiErro(f"A IA retornou um JSON inválido: {e}") from e

def limpar_bloco_codigo(texto):
    """Remove cercas ``` que a IA às vezes coloca em volta do texto."""
    texto = texto.strip()
    texto = re.sub(r"^```[a-zA-Z]*\s*\n", "", texto)
    texto = re.sub(r"\n?```$", "", texto)
    return texto.strip()
