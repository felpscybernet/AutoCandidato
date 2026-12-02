"""Áudio de vaga vira texto (a sugestão 14 das IAs, de 05/11/2026). Vaga mandada por áudio ('manda currículo pro fulano, o e-mail é...')
obrigava você a ouvir e digitar. Agora o Gemini (grátis, sem cair no provedor pago) transcreve, e o texto entra no mesmo caminho das vagas
escritas:
- pelo celular: encaminhe o áudio para o bot do Telegram do app;
- no PC: página Analisar vaga, aba Arquivo / OCR, '🎤 Transcrever áudio da vaga' (arquivo .ogg, .opus, .mp3, .m4a, .wav...);
- no WhatsApp do app: o áudio da conversa que manda as vagas só é transcrito se a página do WhatsApp já tiver o arquivo dele. O app nunca
  toca o áudio (quem mandou veria que ele foi ouvido, e o som sairia no seu PC); sem o arquivo, aparece um aviso no canto da tela.
E-mail e telefone falados podem sair errados na transcrição: vaga que veio de áudio sempre espera você conferir antes do envio. Há um teto
de transcrições por dia (a cota grátis da IA é de todos os recursos do app) e de tamanho do áudio. O áudio não fica guardado no PC."""
import base64
import os
import re
from datetime import date

from .utils import linha_unica, print_log
import modules.candidaturas as cand_db

TRANSCRICOES_POR_DIA = 20
TAMANHO_MAXIMO = 10 * 1024 * 1024  # O Gemini aceita até 20 MB no pedido; 10 MB são uns 10 minutos de áudio do WhatsApp
DURACAO_MAXIMA_SEG = 6 * 60
PREFIXO = "🎤 Áudio transcrito pela IA"
DUVIDA = "veio de um áudio transcrito pela IA: confira o e-mail, o telefone e o nome da empresa"
TIPOS = {".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".mp3": "audio/mp3", ".m4a": "audio/aac", ".aac": "audio/aac",
         ".wav": "audio/wav", ".flac": "audio/flac", ".webm": "audio/webm", ".amr": "audio/amr"}
SCHEMA = {"type": "OBJECT", "properties": {
    "transcricao": {"type": "STRING", "description": "Tudo o que foi falado, em português do Brasil, com pontuação, sem resumir"},
    "clareza": {"type": "STRING", "enum": ["boa", "media", "ruim"], "description": "Se deu para entender bem a fala"}},
    "required": ["transcricao", "clareza"]}
PROMPT = ("Transcreva este áudio em português do Brasil, com pontuação, sem resumir e sem acrescentar nada. É uma mensagem que pode falar de "
          "uma vaga de emprego. Escreva e-mails, sites e telefones no formato escrito (ex.: 'rh@exemplo.com.br', '(61) 99999-0000') quando "
          "forem ditos ('rh arroba exemplo ponto com ponto br'). Se uma parte não der para entender, escreva [inaudível] no lugar. Diga também "
          "se a fala estava clara.")


class AudioRecusado(ValueError):
    """O áudio não pode ser transcrito agora (formato, tamanho, duração ou o teto do dia). A mensagem diz o que fazer."""


def duracao_em_segundos(texto):
    """'1:23' (a duração que o WhatsApp mostra) -> 83; sem duração, None."""
    achado = re.search(r"\b(\d{1,2}):(\d{2})\b", texto or "")
    return int(achado.group(1)) * 60 + int(achado.group(2)) if achado else None

def tipo_do_arquivo(caminho):
    tipo = TIPOS.get(os.path.splitext(caminho or "")[1].lower())
    if not tipo:
        raise AudioRecusado("Use um arquivo de áudio .ogg, .opus, .mp3, .m4a ou .wav.")
    return tipo

def _chave_do_dia(dia=None):
    return f"transcricoes_audio:{(dia or date.today()):%Y-%m-%d}"

def usadas_hoje(dia=None):
    try:
        return int(cand_db.meta_obter(_chave_do_dia(dia), 0) or 0)
    except (TypeError, ValueError):
        return 0

def _contar(dia=None):
    cand_db.meta_salvar(_chave_do_dia(dia), usadas_hoje(dia) + 1)

def pode_transcrever(tamanho=0, segundos=None, dia=None):
    """None se pode; senão, o motivo (para o aviso)."""
    if tamanho > TAMANHO_MAXIMO:
        return f"o áudio passa de {TAMANHO_MAXIMO // (1024 * 1024)} MB"
    if segundos and segundos > DURACAO_MAXIMA_SEG:
        return f"o áudio passa de {DURACAO_MAXIMA_SEG // 60} minutos"
    if usadas_hoje(dia) >= TRANSCRICOES_POR_DIA:
        return f"o app já transcreveu {TRANSCRICOES_POR_DIA} áudios hoje (o teto do dia, para poupar a cota grátis da IA)"
    return None

def transcrever(dados_b64, mime_type, segundos=None, origem=""):
    """{'texto', 'clareza'} do áudio (em base64). Só pelo Gemini, que ouve áudio. Levanta AudioRecusado ou ia_cliente.IAErro."""
    import modules.ia_cliente as ia  # Import local: só a transcrição usa
    if not dados_b64:
        raise AudioRecusado("O áudio veio vazio.")
    motivo = pode_transcrever(len(dados_b64) * 3 // 4, segundos)
    if motivo:
        raise AudioRecusado(f"Não transcrevi: {motivo}.")
    parts = [{"text": PROMPT}, {"inline_data": {"mime_type": (mime_type or "audio/ogg").split(";")[0], "data": dados_b64}}]
    _contar()  # Conta antes: um áudio que deu erro na IA também gastou a cota
    with ia.com_provedor(ia.GEMINI):  # O Claude não ouve áudio
        resposta = ia.gerar_json(parts, SCHEMA, temperature=0, timeout=120, tarefa="triagem", sem_reserva=True, prioridade=ia.P1)
    texto = (resposta.get("transcricao") or "").strip()
    if not texto:
        raise AudioRecusado("A IA não entendeu nada no áudio.")
    clareza = resposta.get("clareza") if resposta.get("clareza") in ("boa", "media", "ruim") else "media"
    print_log(f"Áudio{f' de {origem}' if origem else ''} transcrito pela IA ({len(texto)} letras, fala {clareza}).")
    return {"texto": texto, "clareza": clareza}

def transcrever_arquivo(caminho, origem=""):
    """O mesmo, de um arquivo de áudio do PC (o arquivo não é apagado nem guardado em outro lugar)."""
    tipo = tipo_do_arquivo(caminho)
    if not os.path.isfile(caminho):
        raise AudioRecusado("Arquivo não encontrado.")
    tamanho = os.path.getsize(caminho)
    motivo = pode_transcrever(tamanho)
    if motivo:
        raise AudioRecusado(f"Não transcrevi: {motivo}.")
    with open(caminho, "rb") as arquivo:
        dados = base64.b64encode(arquivo.read()).decode("ascii")
    return transcrever(dados, tipo, origem=origem or os.path.basename(caminho))

def texto_para_vaga(transcricao, remetente=""):
    """O texto que vai para a leitura das vagas, com o aviso de que veio de áudio (a leitura e você sabem que ele pode ter erros)."""
    quem = f" de {linha_unica(remetente)}" if remetente else ""
    clareza = {"ruim": " (fala difícil de entender)", "media": ""}.get(transcricao.get("clareza"), "")
    return f"{PREFIXO}{quem}{clareza}:\n{transcricao['texto']}"

def veio_de_audio(texto):
    return (texto or "").startswith(PREFIXO)
