"""Evita que la compu se suspenda durante la fiesta."""
import os
import threading

_AWAKE = {"who": set(), "ev": threading.Event(), "th": None}


def _awake_worker():
    import ctypes
    k = ctypes.windll.kernel32
    cont, system = 0x80000000, 0x00000001
    while True:
        _AWAKE["ev"].wait(60)                              # se reafirma cada minuto, por si algo lo pisa
        _AWAKE["ev"].clear()
        try:
            k.SetThreadExecutionState(cont | system if _AWAKE["who"] else cont)
        except Exception:
            pass


def keep_awake(on, who="party"):
    """Pide a Windows que no suspenda el equipo mientras alguien lo necesite (modo fiesta, pedidos de invitados).
    La pantalla NO se mantiene encendida: se apaga sola, para no gastarla. `who=None` con on=False libera todo.
    Se hace desde un hilo propio porque Windows guarda este estado por hilo. En otros sistemas no hace nada."""
    if os.name != "nt":
        return False
    if on:
        _AWAKE["who"].add(who)
    elif who is None:
        _AWAKE["who"].clear()
    else:
        _AWAKE["who"].discard(who)
    try:
        if _AWAKE["th"] is None:
            _AWAKE["th"] = threading.Thread(target=_awake_worker, daemon=True)
            _AWAKE["th"].start()
        _AWAKE["ev"].set()
        return True
    except Exception:
        return False


def lower_thread_priority():
    """Hilos de análisis y descarga con prioridad un poco menor (Windows): el audio en vivo no se corta si la compu anda justa."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetThreadPriority(k.GetCurrentThread(), -1)      # THREAD_PRIORITY_BELOW_NORMAL
    except Exception:
        pass
