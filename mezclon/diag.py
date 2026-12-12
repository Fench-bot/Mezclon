"""Exportar diagnóstico: un zip con lo que hace falta para entender un problema (versión, equipo, estado del Paquete IA, errores recientes)
sin datos personales: se sacan las cookies, el tema de avisos, el mensaje a invitados y los nombres de carpeta del usuario."""
import json
import os
import platform
import sys
import time
import zipfile

from .constants import DATA_DIR
from .version import __version__

SECRET_KEYS = ("yt_cookies", "ntfy_topic", "guest_msg", "music_root", "save_dir", "favs", "recent_starts")


def _mask(v):
    """Reemplaza la carpeta personal por «~» para no mostrar el nombre del usuario."""
    s = str(v)
    home = os.path.expanduser("~")
    return s.replace(home, "~") if home and home != "~" else s


def info_text(dj=None):
    from . import aipack, net
    L = ["Mezclón %s" % __version__, time.strftime("Generado: %Y-%m-%d %H:%M:%S"),
         "Sistema: %s %s" % (platform.system(), platform.release()), "Python: %s%s" % (sys.version.split()[0], " (programa empaquetado)" if getattr(sys, "frozen", False) else ""),
         "Procesador: %s · núcleos: %s" % (platform.machine(), os.cpu_count())]
    try:
        import numpy
        import scipy
        L.append("numpy %s · scipy %s" % (numpy.__version__, scipy.__version__))
    except Exception:
        pass
    try:
        ort = aipack._ort()
        L.append("onnxruntime: %s" % ("%s · %s" % (ort.__version__, ", ".join(ort.get_available_providers())) if ort else "no instalado"))
    except Exception as ex:
        L.append("onnxruntime: error (%s)" % ex)
    st = aipack.status()
    L.append("Paquete IA: %s · %s" % st)
    try:
        L.append("Voces: " + (", ".join("%s%s" % (v["id"], " (instalada)" if v["installed"] else "") for v in aipack.voices()) or "ninguna"))
    except Exception:
        pass
    L.append("Banderas de seguridad del paquete: " + (", ".join(f for f in (aipack.FLAG, aipack.NOGPU, aipack.OFF) if os.path.exists(os.path.join(aipack.PACK_DIR, f))) or "ninguna"))
    try:
        L.append("Modo de red: %s · sin internet: %s" % (net.get_mode(), net.offline()))
    except Exception:
        pass
    if dj is not None:
        try:
            L.append("Lista: %d temas · sonando: %s · motor: %s" % (len(dj.entries), "sí" if dj.playing else "no", dj.engine_label()[1]))
            L.append("Voz de Mezclón: %s" % ("activa" if dj.speaker.active() else "apagada"))
        except Exception:
            pass
    return "\n".join(L) + "\n"


def config_text():
    try:
        from .config import CONFIG_PATH
        cfg = json.load(open(CONFIG_PATH, encoding="utf8"))
    except Exception:
        return "{}"
    for k in SECRET_KEYS:
        if k in cfg:
            cfg[k] = "<oculto>"
    return _mask(json.dumps(cfg, indent=2, ensure_ascii=False))


def export(path, dj=None):
    """Escribe el zip en `path`. Devuelve la lista de archivos que incluyó."""
    parts = [("diagnostico.txt", info_text(dj)), ("config.json", config_text())]
    cl = os.path.join(DATA_DIR, "crash.log")
    if os.path.isfile(cl):
        try:
            with open(cl, "rb") as f:
                f.seek(0, 2)
                n = f.tell()
                f.seek(max(0, n - 120000))
                parts.append(("crash.log", _mask(f.read().decode("utf-8", "replace"))))
        except OSError:
            pass
    if dj is not None and getattr(dj, "logbuf", None):
        parts.append(("registro.txt", _mask("\n".join(dj.logbuf))))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for nm, txt in parts:
            z.writestr(nm, txt)
    return [nm for nm, _ in parts]
