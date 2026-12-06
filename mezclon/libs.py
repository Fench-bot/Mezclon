"""Librerías que se actualizan solas en cada PC (se activan antes de importar numpy/scipy)."""
import os
import sys
import re
import shutil


from .util import read_json, write_json
from .version import __version__


# --- Librerías que se actualizan solas en cada PC (solo versiones estables) -----------------------------
# Las descargadas viven en ~/.mezclon/libs y, si son más nuevas que las que vienen dentro del programa,
# se ponen primero en sys.path. Tiene que pasar ANTES de importar numpy/scipy, por eso está acá arriba.
LIBS = {"yt-dlp": "yt_dlp", "numpy": "numpy", "scipy": "scipy",
        "sounddevice": "sounddevice", "imageio-ffmpeg": "imageio_ffmpeg"}

from .portable import DATA_DIR as _DATA

LIBS_DIR = os.path.join(_DATA, "libs")


def is_stable(v):
    """Versión estable = solo números separados por puntos (sin a, b, rc, dev, post...)."""
    return bool(re.fullmatch(r"v?\d+(\.\d+)*", str(v).strip()))


def ver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v)))


def _bundled_version(pypi_name):
    try:
        from importlib import metadata
        return metadata.version(pypi_name)
    except Exception:
        return None


def _lib_entries(base):
    """[(pypi_name, version, carpeta)] de lo que haya descargado en `base`."""
    out = []
    try:
        for n in os.listdir(base):
            p = os.path.join(base, n)
            for pypi, mod in LIBS.items():
                if n.startswith(mod + "-") and is_stable(n[len(mod) + 1:]) and (
                        os.path.isdir(os.path.join(p, mod)) or os.path.isfile(os.path.join(p, mod + ".py"))):
                    out.append((pypi, n[len(mod) + 1:], p))
    except Exception:
        pass
    return out


def activate_libs():
    """Pone primero en sys.path las librerías descargadas que sean más nuevas que las incluidas. Devuelve {nombre: versión}."""
    active = {}
    if os.environ.get("MEZCLON_NOLIBS"):                    # salida de emergencia: usar solo lo que trae el programa
        return active
    try:
        mk = os.path.join(LIBS_DIR, "meta.json")
        meta = read_json(mk) if os.path.isfile(mk) else {}
        if os.path.isdir(LIBS_DIR) and meta.get("app") != __version__:
            for n in os.listdir(LIBS_DIR):                  # versión nueva del programa = base nueva: se empieza de cero
                shutil.rmtree(os.path.join(LIBS_DIR, n), ignore_errors=True)
            write_json(mk, {"app": __version__})
        entries = _lib_entries(LIBS_DIR)
        trial = os.environ.get("MEZCLON_LIBS_TRY")           # prueba de librerías recién bajadas (aún no confirmadas)
        if trial:
            entries += _lib_entries(trial)
        best = {}
        for pypi, ver, path in entries:
            if pypi not in best or ver_tuple(ver) > ver_tuple(best[pypi][0]):
                best[pypi] = (ver, path)
        for pypi, (ver, path) in best.items():
            base = _bundled_version(pypi)
            if base and ver_tuple(ver) <= ver_tuple(base):
                continue
            if path not in sys.path:
                sys.path.insert(0, path)
            active[pypi] = ver
    except Exception:
        pass
    return active

ACTIVE_LIBS = activate_libs()
