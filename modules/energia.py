"""Modo bateria. No notebook fora da tomada, o Chrome do WhatsApp e as leituras dos sites gastam bateria. Com a opção ligada, quando o
notebook está na bateria com 20% ou menos (ou na economia de energia do Windows), o app entra no modo econômico: o WhatsApp confere as
conversas com menos frequência e as tarefas que podem esperar (sites de vagas, post do LinkedIn) ficam para quando voltar à tomada. As
respostas aos recrutadores e os envios continuam. A Início mostra quando o modo está ligado."""
import ctypes
import sys

import modules.config_manager as config_mgr

LIMITE_DA_BATERIA = 20
FATOR_DO_INTERVALO = 3  # No modo econômico, o WhatsApp confere as conversas três vezes menos


class _StatusDeEnergia(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte), ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def estado():
    """{'na_tomada': bool ou None, 'bateria': 0-100 ou None, 'economia': bool}. Sem bateria (PC de mesa) ou fora do Windows: na tomada."""
    if sys.platform != "win32":
        return {"na_tomada": True, "bateria": None, "economia": False}
    status = _StatusDeEnergia()
    try:
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return {"na_tomada": True, "bateria": None, "economia": False}
    except (AttributeError, OSError):
        return {"na_tomada": True, "bateria": None, "economia": False}
    tomada = {0: False, 1: True}.get(status.ACLineStatus & 0xFF)
    bateria = status.BatteryLifePercent & 0xFF
    return {"na_tomada": tomada, "bateria": None if bateria == 255 or (status.BatteryFlag & 0xFF) == 128 else bateria,
            "economia": bool(status.SystemStatusFlag & 0x01)}

def modo_economico(situacao=None, cfg=None):
    """True quando vale economizar: opção ligada e (bateria com 20% ou menos fora da tomada, ou economia de energia do Windows)."""
    cfg = cfg or config_mgr.get_config()
    if not cfg.get("modo_bateria", True):
        return False
    situacao = situacao or estado()
    if situacao.get("na_tomada") is False and situacao.get("bateria") is not None and situacao["bateria"] <= LIMITE_DA_BATERIA:
        return True
    return bool(situacao.get("economia")) and situacao.get("na_tomada") is False

def texto(situacao=None, cfg=None):
    situacao = situacao or estado()
    if not modo_economico(situacao, cfg):
        return ""
    return (f"🔋 Modo econômico: bateria em {situacao['bateria']}% fora da tomada." if situacao.get("bateria") is not None
            else "🔋 Modo econômico: economia de energia do Windows ligada.") + " Sites de vagas e post ficam para depois; respostas e envios continuam."
