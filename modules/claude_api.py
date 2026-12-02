"""Cliente da API do Claude (Anthropic). Recebe partes e schemas no formato do Gemini e traduz para o formato do Claude."""
import json
import os

from .utils import print_log
import modules.config_manager as config_mgr

# Se os filtros de segurança recusarem um pedido, o próprio servidor o refaz em outro modelo. O Haiku não tem essa opção.
MODELOS_COM_RESERVA = {"claude-opus-5-5", "claude-sonnet-5-5"}
BETA_RESERVA = "server-side-fallback-2026-07-01"
ESFORCO = "low"       # Extrair dados, classificar e escrever e-mails curtos não exige raciocínio longo: mais rápido e barato
MAX_TOKENS = 16000    # O raciocínio do modelo também conta neste limite
MAX_RETENTATIVAS = 2  # O SDK repete sozinho os erros 429, 5xx e 529 (sobrecarga), com espera crescente
TIPOS_IMAGEM = {"image/jpeg", "image/png", "image/gif", "image/webp"}
TIPOS_SCHEMA = {"OBJECT": "object", "STRING": "string", "ARRAY": "array", "INTEGER": "integer", "NUMBER": "number",
                "BOOLEAN": "boolean"}
URL_CHAVES = "https://platform.claude.com/settings/keys"
URL_CREDITOS = "https://platform.claude.com/settings/billing"


class ClaudeErro(Exception):
    """Erro ao chamar a API do Claude (chave ausente ou inválida, sem créditos, sobrecarga, resposta vazia ou inválida)."""
    def __init__(self, mensagem, indisponivel=False):
        super().__init__(mensagem)
        self.indisponivel = indisponivel  # Sobrecarga, limite de uso ou sem créditos: outro provedor pode responder


def obter_api_key():
    """A variável de ambiente ANTHROPIC_API_KEY tem prioridade sobre o config.json."""
    return os.getenv("ANTHROPIC_API_KEY") or config_mgr.get_config().get("anthropic_api_key", "")

def claude_configurado():
    return bool(obter_api_key())

def _modelo():
    return config_mgr.get_config().get("claude_model") or config_mgr.DEFAULT_CONFIG["claude_model"]

def _sdk():
    """Importa o SDK só quando o Claude é usado: se ele faltar (ou o Windows bloquear uma DLL dele), o resto do app funciona."""
    try:
        import anthropic
    except ImportError as e:
        raise ClaudeErro(f"Não foi possível carregar o pacote 'anthropic' ({e}). Rode: pip install -r requirements.txt") from e
    return anthropic


# --- Tradução do formato do Gemini para o do Claude ---
def converter_partes(parts):
    """Partes do Gemini ({"text"} e {"inline_data"}) -> blocos de conteúdo do Claude.
    Imagens e PDFs vão antes do texto, como a Anthropic recomenda."""
    anexos, textos = [], []
    for parte in parts:
        if "text" in parte:
            textos.append({"type": "text", "text": parte["text"]})
            continue
        dados = parte.get("inline_data") or {}
        tipo = dados.get("mime_type", "")
        fonte = {"type": "base64", "media_type": tipo, "data": dados.get("data", "")}
        if tipo == "application/pdf":
            anexos.append({"type": "document", "source": fonte})
        elif tipo in TIPOS_IMAGEM:
            anexos.append({"type": "image", "source": fonte})
        else:
            raise ClaudeErro(f"O Claude não aceita arquivos do tipo '{tipo or 'desconhecido'}' (use PNG, JPEG, GIF, WebP ou PDF).")
    return anexos + textos

def converter_schema(schema):
    """Schema do Gemini (OBJECT, STRING, ARRAY...) -> JSON Schema da saída estruturada do Claude.
    A API exige additionalProperties: false em todo objeto. Todos os campos viram obrigatórios: os prompts já pedem
    string vazia quando a informação não existe, e assim a resposta sempre traz as mesmas chaves.
    Outras chaves do Gemini (nullable, format...) não são usadas pelo app e ficam de fora."""
    convertido = {}
    if "type" in schema:
        convertido["type"] = TIPOS_SCHEMA.get(str(schema["type"]).upper(), str(schema["type"]).lower())
    for chave in ("description", "enum"):
        if chave in schema:
            convertido[chave] = schema[chave]
    if "items" in schema:
        convertido["items"] = converter_schema(schema["items"])
    if convertido.get("type") == "object":
        propriedades = schema.get("properties", {})
        convertido["properties"] = {nome: converter_schema(sub) for nome, sub in propriedades.items()}
        convertido["required"] = list(propriedades)
        convertido["additionalProperties"] = False
    return convertido


# --- Chamada à API ---
def _criar_cliente(api_key, timeout):
    return _sdk().Anthropic(api_key=api_key, timeout=timeout, max_retries=MAX_RETENTATIVAS)

def _detalhe(erro):
    """A mensagem de erro da própria API (str(erro) traz o JSON inteiro da resposta)."""
    corpo = erro.body if isinstance(erro.body, dict) else {}
    return (corpo.get("error") or {}).get("message") or erro.message

def _erro_http(erro, modelo):
    """Traduz os erros HTTP mais comuns da API para uma orientação clara."""
    anthropic = _sdk()
    indisponivel = False
    if isinstance(erro, anthropic.AuthenticationError):
        mensagem = f"a chave da API é inválida ou foi revogada. Gere uma nova em {URL_CHAVES}"
    elif erro.status_code == 402 or erro.type == "billing_error":
        mensagem, indisponivel = f"a conta da Anthropic está sem créditos. Compre créditos em {URL_CREDITOS}", True
    elif isinstance(erro, anthropic.PermissionDeniedError):
        mensagem = f"a chave não tem permissão para usar o modelo '{modelo}' ({_detalhe(erro)})."
    elif isinstance(erro, anthropic.NotFoundError):
        mensagem = f"o modelo '{modelo}' não existe ou não está disponível na sua conta. Escolha outro em Configurações."
    elif isinstance(erro, anthropic.RateLimitError):
        mensagem, indisponivel = "o limite de uso da API foi atingido. Aguarde alguns minutos.", True
    elif isinstance(erro, anthropic.RequestTooLargeError):
        mensagem = "o pedido é grande demais (arquivo ou texto muito longo)."
    elif erro.status_code >= 500:  # 500, 503 e 529 (sobrecarga)
        mensagem, indisponivel = "os servidores da Anthropic estão sobrecarregados. Tente de novo em alguns minutos.", True
    else:
        mensagem = _detalhe(erro)
    return ClaudeErro(f"API do Claude retornou HTTP {erro.status_code}: {mensagem}", indisponivel=indisponivel)

def _texto_da_resposta(resposta, modelo):
    if any(getattr(iteracao, "type", "") == "fallback_message" for iteracao in resposta.usage.iterations or []):
        print_log(f"Claude: '{modelo}' recusou o pedido e o modelo reserva '{resposta.model}' respondeu.")
    if resposta.stop_reason == "refusal":
        categoria = getattr(resposta.stop_details, "category", None)
        raise ClaudeErro("O Claude recusou o pedido pelos filtros de segurança" + (f" (categoria: {categoria})." if categoria else "."))
    if resposta.stop_reason == "max_tokens":
        raise ClaudeErro("A resposta do Claude foi cortada por ser longa demais.")
    texto = "".join(bloco.text for bloco in resposta.content if bloco.type == "text")  # Ignora os blocos de raciocínio
    if not texto.strip():
        raise ClaudeErro(f"Resposta vazia da API do Claude (motivo: {resposta.stop_reason}).")
    return texto

def _gerar(parts, schema=None, timeout=60, api_key=None, modelo=None):
    """Faz a chamada ao Claude e retorna o texto da resposta."""
    api_key = api_key or obter_api_key()
    if not api_key:
        raise ClaudeErro("API Key do Claude não configurada (defina ANTHROPIC_API_KEY ou preencha em Configurações).")
    anthropic = _sdk()
    modelo = modelo or _modelo()
    pedido = {"model": modelo, "max_tokens": MAX_TOKENS, "output_config": {"effort": ESFORCO},
              "messages": [{"role": "user", "content": converter_partes(parts)}]}
    if schema:
        pedido["output_config"]["format"] = {"type": "json_schema", "schema": converter_schema(schema)}
    if modelo in MODELOS_COM_RESERVA:
        pedido.update(betas=[BETA_RESERVA], fallbacks="default")
    try:
        with _criar_cliente(api_key, timeout) as cliente:
            resposta = cliente.beta.messages.create(**pedido)
    except anthropic.APIStatusError as e:
        raise _erro_http(e, modelo) from e
    except anthropic.APITimeoutError as e:  # Subclasse de APIConnectionError: precisa vir antes dela
        raise ClaudeErro(f"O Claude ('{modelo}') demorou demais para responder. Tente de novo em alguns minutos.",
                         indisponivel=True) from e
    except anthropic.APIConnectionError as e:
        raise ClaudeErro(f"Falha de conexão com a API do Claude (confira sua internet): {e}") from e
    return _texto_da_resposta(resposta, modelo)

def gerar_conteudo(parts, generation_config=None, timeout=60, modelo=None):
    """Envia as partes (texto/imagem/PDF) ao Claude e retorna o texto da resposta.
    Do generation_config do Gemini só o responseSchema é usado: a API atual do Claude não aceita temperature."""
    return _gerar(parts, (generation_config or {}).get("responseSchema"), timeout, modelo=modelo)

def testar(api_key, modelo=None):
    """Teste rápido de chave/modelo. Retorna (modelo, resposta)."""
    modelo = modelo or _modelo()
    texto = _gerar([{"text": "Responda apenas: API do Claude OK"}], timeout=30, api_key=api_key, modelo=modelo)
    return modelo, texto.strip()

def gerar_json(parts, schema, temperature=0.2, timeout=90, modelo=None):
    """Pede uma resposta estruturada (JSON) seguindo o schema (no formato do Gemini).
    temperature existe só para manter a interface do gemini_api: o Claude não recebe esse parâmetro."""
    texto = _gerar(parts, schema, timeout, modelo=modelo)
    try:
        return json.loads(texto)
    except json.JSONDecodeError as e:
        print_log(f"Resposta JSON inválida do Claude: {texto[:500]}")
        raise ClaudeErro(f"A IA retornou um JSON inválido: {e}") from e
