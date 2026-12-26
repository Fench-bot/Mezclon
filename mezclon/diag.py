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
    L.append("Banderas de seguridad del paquete: " + (", ".join(f for f in (aipack.FLAG, aipack.NOGPU, aipack.OFF) if os.path.exists(os.path.join(aipack.PACK_DIR, f))) or "ninguna"))
    try:
        L.append("Modo de red: %s · sin internet: %s" % (net.get_mode(), net.offline()))
    except Exception:
        pass
    if dj is not None:
        try:
            L.append("Lista: %d temas · sonando: %s · motor: %s" % (len(dj.entries), "sí" if dj.playing else "no", dj.engine_label()[1]))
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


# ---------------------------------------------------------------------------
# Aviso de errores: solo con permiso de la persona, y sin datos personales
# ---------------------------------------------------------------------------
SEEN_PATH = os.path.join(DATA_DIR, "crash_seen.txt")
_BAD = ("error:", "error en un hilo:", "fatal exception", "fatal python error")


def _blocks():
    """El crash.log partido en tandas (una por cada vez que se abrió el programa): [(encabezado, texto)]."""
    try:
        with open(os.path.join(DATA_DIR, "crash.log"), encoding="utf-8", errors="replace") as f:
            raw = f.read()
    except OSError:
        return []
    out, head, buf = [], None, []
    for line in raw.splitlines():
        if line.startswith("--- ") and line.endswith(" ---"):
            if head is not None:
                out.append((head, "\n".join(buf).strip()))
            head, buf = line, []
        elif head is not None:
            buf.append(line)
    if head is not None:
        out.append((head, "\n".join(buf).strip()))
    return out


def _seen():
    try:
        with open(SEEN_PATH, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def pending_crash():
    """(clave, texto sin datos personales) del último cierre con error que todavía no se mostró, o None.
    La tanda actual (la sesión que recién empezó) se ignora: es la que está corriendo."""
    bl = _blocks()[:-1]
    seen = _seen()
    for head, txt in reversed(bl):
        if head == seen:
            return None
        try:                                                # errores de hace más de una semana ya no se ofrecen (ni al actualizar)
            import datetime
            if (datetime.datetime.now() - datetime.datetime.strptime(head.strip("- "), "%Y-%m-%d %H:%M:%S")).days > 7:
                return None
        except ValueError:
            pass
        if txt and any(b in txt.lower() for b in _BAD):
            return head, _mask(txt)[-6000:]
    return None


def mark_seen(key):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(SEEN_PATH, "w", encoding="utf-8") as f:
            f.write(key)
    except OSError:
        pass


def issue_text(crash):
    """Cuerpo del informe: versión y equipo (sin nombres) más el error."""
    return "Mezclón %s · %s %s · Python %s\n\n```\n%s\n```\n" % (__version__, platform.system(), platform.release(), sys.version.split()[0], crash)


def issue_url(crash, repo="Fench-bot/mezclon"):
    """Dirección de GitHub con el informe ya escrito (se corta para que entre en el link; el texto completo se copia al portapapeles)."""
    from urllib.parse import quote
    first = next((ln.strip() for ln in reversed(crash.splitlines()) if ln.strip() and not ln.startswith(" ")), "error")[:80]
    body = issue_text(crash)
    while len(quote(body)) > 5500 and len(body) > 400:
        body = body[:int(len(body) * 0.85)] + "\n```\n(recortado)"
    return "https://github.com/%s/issues/new?title=%s&body=%s" % (repo, quote("Error: " + first), quote(body))
