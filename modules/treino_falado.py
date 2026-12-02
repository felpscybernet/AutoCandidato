"""Treino falado. Você grava a sua resposta (no celular ou no gravador do Windows), escolhe o arquivo de áudio no treino da entrevista, e o
app transcreve com o Gemini (grátis, sem cair no provedor pago), conta os vícios de linguagem ('tipo', 'né', 'aí', 'éé'), mede a
velocidade quando o arquivo diz a duração e passa o texto pela avaliação do treino. O áudio não fica guardado: só o texto que você vê."""
import base64
import os
import re
import wave
from collections import Counter

from .utils import remover_acentos

TIPOS = {".wav": "audio/wav", ".mp3": "audio/mp3", ".m4a": "audio/aac", ".aac": "audio/aac", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac",
         ".webm": "audio/webm"}
TAMANHO_MAXIMO = 15 * 1024 * 1024  # O Gemini aceita até 20 MB inline; 15 MB são uns 10 minutos de áudio comum
VICIOS = (("tipo", r"\btipo\b(?!\s+(?:de|assim de)\b)"), ("né", r"\bne\b"), ("aí", r"\bai\b"), ("então", r"\bentao\b"), ("assim", r"\bassim\b"),
          ("tá", r"\bta\b"), ("é...", r"\be+\.{2,}|\bee+h*\b"), ("hum", r"\bh?u+m+\b"), ("na verdade", r"\bna verdade\b"), ("basicamente", r"\bbasicamente\b"))
PALAVRAS_POR_MINUTO = (110, 170)  # Abaixo, fala arrastada; acima, apressada (referência para entrevista)
SCHEMA = {"type": "OBJECT", "properties": {"transcricao": {"type": "STRING", "description": "O que a pessoa falou, palavra por palavra, com os vícios de linguagem"},
                                           "duracao_segundos": {"type": "NUMBER", "description": "Duração aproximada da fala, em segundos"}},
          "required": ["transcricao"]}


class AudioInvalido(ValueError):
    pass


def tipo_do_arquivo(caminho):
    tipo = TIPOS.get(os.path.splitext(caminho or "")[1].lower())
    if not tipo:
        raise AudioInvalido("Use um arquivo de áudio .wav, .mp3, .m4a, .ogg ou .opus.")
    return tipo

def duracao_do_wav(caminho):
    """Segundos de um .wav, ou None (outros formatos: quem diz a duração é a transcrição)."""
    if not caminho.lower().endswith(".wav"):
        return None
    try:
        with wave.open(caminho, "rb") as audio:
            return audio.getnframes() / float(audio.getframerate() or 1)
    except (wave.Error, EOFError, OSError):
        return None

def vicios(texto):
    """[(vício, vezes)] do mais usado para o menos usado, só os que aparecem 2 vezes ou mais."""
    base = remover_acentos(texto or "").lower()
    contagem = Counter({nome: len(re.findall(padrao, base)) for nome, padrao in VICIOS})
    return [(nome, vezes) for nome, vezes in contagem.most_common() if vezes >= 2]

def analisar(transcricao, segundos=None):
    """O que dá para medir na fala: palavras, velocidade (com a duração) e vícios. Retorna o texto para a tela."""
    palavras = len(re.findall(r"\w+", transcricao or ""))
    linhas = [f"FALA ({palavras} palavras)"]
    if segundos and segundos > 3:
        ritmo = round(palavras / (segundos / 60))
        linhas.append(f"• Duração: {int(segundos // 60)}min{int(segundos % 60):02d}s, {ritmo} palavras por minuto"
                      + (": fale um pouco mais rápido e com energia." if ritmo < PALAVRAS_POR_MINUTO[0]
                         else ": respire e vá mais devagar." if ritmo > PALAVRAS_POR_MINUTO[1] else ": bom ritmo."))
        if segundos > 120:
            linhas.append("• Passou de 2 minutos: em entrevista, tente responder em 1 a 2 minutos.")
    achados = vicios(transcricao)
    if achados:
        linhas.append("• Vícios de linguagem: " + ", ".join(f"“{nome}” {vezes}x" for nome, vezes in achados) + ". Troque por uma pausa curta.")
    else:
        linhas.append("• Quase sem vícios de linguagem. Muito bom.")
    return "\n".join(linhas)

def transcrever(caminho):
    """(transcrição, segundos ou None). Só pelo Gemini, que lê áudio; sem cair no provedor pago. Levanta AudioInvalido ou ia_cliente.IAErro."""
    import modules.ia_cliente as ia  # Import local: só o treino falado usa
    tipo = tipo_do_arquivo(caminho)
    if not os.path.isfile(caminho):
        raise AudioInvalido("Arquivo não encontrado.")
    tamanho = os.path.getsize(caminho)
    if tamanho > TAMANHO_MAXIMO:
        raise AudioInvalido("O áudio passa de 15 MB: grave uma resposta mais curta (1 a 2 minutos bastam).")
    with open(caminho, "rb") as arquivo:
        dados = base64.b64encode(arquivo.read()).decode("ascii")
    parts = [{"text": "Transcreva a fala deste áudio em português do Brasil, palavra por palavra, mantendo os vícios de linguagem (tipo, né, aí, é...). "
                      "Não corrija, não resuma e não acrescente nada. Diga também a duração aproximada da fala, em segundos."},
             {"inline_data": {"mime_type": tipo, "data": dados}}]
    with ia.com_provedor(ia.GEMINI):  # O Claude não lê áudio
        resposta = ia.gerar_json(parts, SCHEMA, temperature=0, timeout=120, tarefa="triagem", sem_reserva=True, prioridade=ia.P2)
    transcricao = (resposta.get("transcricao") or "").strip()
    segundos = duracao_do_wav(caminho) or (float(resposta["duracao_segundos"]) if resposta.get("duracao_segundos") else None)
    return transcricao, segundos
