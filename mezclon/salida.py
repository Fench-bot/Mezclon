"""Salidas de audio extra: lista de dispositivos y reproducción de la vista previa de una mezcla (por auriculares, sin pasar por la fiesta)."""
import threading

from .constants import SR
from .i18n import tr


def output_devices():
    """Nombres de dispositivos de salida (sin repetir). Lista vacía si no se puede consultar."""
    try:
        import sounddevice as sd
        seen, out = set(), []
        for d in sd.query_devices():
            nm = str(d.get("name", "")).strip()
            if d.get("max_output_channels", 0) > 0 and nm and nm not in seen:
                seen.add(nm)
                out.append(nm)
        return out
    except Exception:
        return []


def device_index(name):
    """Índice de un dispositivo por su nombre (None si ya no está conectado)."""
    try:
        import sounddevice as sd
        for i, d in enumerate(sd.query_devices()):
            if d.get("max_output_channels", 0) > 0 and str(d.get("name", "")).strip() == name:
                return i
    except Exception:
        pass
    return None


class Player:
    """Reproduce un audio estéreo (a SR) en un dispositivo elegido. Un solo audio a la vez."""

    def __init__(self):
        self.lock = threading.Lock()
        self.playing = False
        self._done = None

    def play(self, audio, device_name, on_done=None, allow_default=False):
        """Devuelve None si empezó, o un texto con el motivo si no pudo. allow_default: sin dispositivo elegido usa la salida de siempre."""
        if not device_name and not allow_default:
            return tr("Elegí unos auriculares en Configuración")
        idx = device_index(device_name) if device_name else None
        if device_name and idx is None:
            return tr("No encuentro ese dispositivo de audio (¿está conectado?)")
        try:
            import sounddevice as sd
        except Exception as ex:
            return str(ex)
        self.stop()
        try:
            sd.play(audio, SR, device=idx)
        except Exception as ex:
            return str(ex)
        self.playing = True

        def wait():
            try:
                sd.wait()
            except Exception:
                pass
            self.playing = False
            if on_done:
                on_done()
        self._done = threading.Thread(target=wait, daemon=True)
        self._done.start()
        return None

    def stop(self):
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        self.playing = False
