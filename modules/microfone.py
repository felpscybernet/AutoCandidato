"""Microfone e voz para o treino de entrevista, sem instalar nada: o gravador do próprio Windows (MCI, o mesmo do antigo Gravador de Som)
grava a sua resposta num .wav temporário, e a voz do Windows (System.Speech, em português quando houver) lê a pergunta em voz alta.
O áudio só existe até a transcrição: quem chama apaga o arquivo. Fora do Windows, as funções avisam que não dá.
Se a gravação sair muda, o Windows pode estar bloqueando o microfone para os programas da área de trabalho (Configurações > Privacidade >
Microfone): quem decide isso é você."""
import os
import subprocess
import sys
import tempfile

APELIDO = "autocandidato_treino"
AVISO_DE_PRIVACIDADE = ("Se a gravação sair muda, confira no Windows: Configurações > Privacidade e segurança > Microfone > 'Permitir que "
                        "aplicativos da área de trabalho acessem o microfone'.")


class SemMicrofone(RuntimeError):
    """Não deu para gravar (fora do Windows, sem microfone ou o Windows recusou)."""


def _mci(comando):
    import ctypes
    resposta = ctypes.create_unicode_buffer(256)
    erro = ctypes.windll.winmm.mciSendStringW(comando, resposta, 255, None)
    if erro:
        texto = ctypes.create_unicode_buffer(256)
        ctypes.windll.winmm.mciGetErrorStringW(erro, texto, 255)
        raise SemMicrofone(texto.value or f"o gravador do Windows recusou ({erro})")
    return resposta.value


def comecar_gravacao(mci=None):
    """Liga o microfone. Chame parar_gravacao() da mesma thread (o Windows guarda a gravação por thread)."""
    mci = mci or _mci
    if sys.platform != "win32" and mci is _mci:
        raise SemMicrofone("A gravação pelo microfone só funciona no Windows.")
    try:
        mci(f"close {APELIDO}")  # Uma gravação esquecida de antes
    except SemMicrofone:
        pass
    mci(f"open new type waveaudio alias {APELIDO}")
    for ajuste in ("bitspersample 16", "channels 1", "samplespersec 16000", "bytespersec 32000", "alignment 2"):
        try:
            mci(f"set {APELIDO} {ajuste}")  # 16 kHz mono: uns 2 MB por minuto, sobra para o limite da transcrição
        except SemMicrofone:
            pass  # Alguns microfones só aceitam o padrão deles: grava assim mesmo
    mci(f"record {APELIDO}")


def parar_gravacao(mci=None, pasta=None):
    """Para, salva num .wav temporário e devolve o caminho (apague depois de transcrever)."""
    mci = mci or _mci
    caminho = os.path.join(pasta or tempfile.gettempdir(), f"autocandidato_resposta_{os.getpid()}.wav")
    try:
        mci(f"stop {APELIDO}")
        mci(f'save {APELIDO} "{caminho}"')
    finally:
        try:
            mci(f"close {APELIDO}")
        except SemMicrofone:
            pass
    return caminho


def cancelar_gravacao(mci=None):
    """Desliga o microfone sem salvar (a janela do treino foi fechada no meio)."""
    try:
        (mci or _mci)(f"close {APELIDO}")
    except SemMicrofone:
        pass


def falar(texto, abrir=subprocess.Popen):
    """Lê o texto em voz alta com a voz do Windows, em português se houver. Não espera terminar. Retorna o processo, ou None fora do
    Windows. O texto vai por variável de ambiente (sem problema de acento nem de aspas)."""
    if sys.platform != "win32" and abrir is subprocess.Popen:
        return None
    roteiro = ("Add-Type -AssemblyName System.Speech; $voz = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
               "$pt = $voz.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'pt*' } | Select-Object -First 1; "
               "if ($pt) { $voz.SelectVoice($pt.VoiceInfo.Name) }; $voz.Speak($env:AUTOCANDIDATO_FALAR)")
    return abrir(["powershell", "-NoProfile", "-NonInteractive", "-Command", roteiro], env={**os.environ, "AUTOCANDIDATO_FALAR": texto or ""},
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def falar_e_esperar(texto, abrir=subprocess.Popen):
    """Lê o texto em voz alta e só volta quando a voz termina (o modo entrevista grava a resposta depois da pergunta). False fora do Windows."""
    processo = falar(texto, abrir)
    if not processo:
        return False
    processo.wait()
    return True
