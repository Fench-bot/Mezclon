#!/usr/bin/env python3
"""
Mezclón - el DJ que mezcla solo
===============================
Un DJ que mezcla en tiempo real tus canciones (mp3, mp4, carpetas, links y playlists de YouTube).

Required Notice: Copyright (c) 2026 Nzzo (https://github.com/Fench-bot/mezclon)
Licencia: PolyForm Noncommercial 1.0.0 (ver LICENSE). Uso no comercial; no se puede vender ni redistribuir con fines comerciales.
"Mezclón" y su logo son marcas del autor y no están cubiertos por la licencia del código.

  * detecta BPM, grilla de beats y compases de cada tema
  * elige el siguiente tema por tempo y energía
  * mezcla como lo haría una persona en una mesa: cambio de graves con EQ, barridos de filtro,
    rolls, echo out, cortes en el uno, freno de plato y backspin, con riser e impacto en los drops
  * la técnica depende del género (bachata, rock, electrónica, techengue)

Todo lo "ajustable" está en PROFILES y MOVES.
"""
import os
import json
import sys
import math
import time
import random
import threading
import subprocess
import re
import shutil
import unicodedata
import queue
import datetime

__version__ = "0.15.0"

# --- Librerías que se actualizan solas en cada PC (solo versiones estables) -----------------------------
# Las descargadas viven en ~/.mezclon/libs y, si son más nuevas que las que vienen dentro del programa,
# se ponen primero en sys.path. Tiene que pasar ANTES de importar numpy/scipy, por eso está acá arriba.
LIBS = {"yt-dlp": "yt_dlp", "numpy": "numpy", "scipy": "scipy",
        "sounddevice": "sounddevice", "imageio-ffmpeg": "imageio_ffmpeg"}
LIBS_DIR = os.path.join(os.path.expanduser("~"), ".mezclon", "libs")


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
        meta = json.load(open(mk, encoding="utf8")) if os.path.isfile(mk) else {}
        if os.path.isdir(LIBS_DIR) and meta.get("app") != __version__:
            for n in os.listdir(LIBS_DIR):                  # versión nueva del programa = base nueva: se empieza de cero
                shutil.rmtree(os.path.join(LIBS_DIR, n), ignore_errors=True)
            json.dump({"app": __version__}, open(mk, "w", encoding="utf8"))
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

from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, parse_qs

import numpy as np
from scipy import signal
from scipy.ndimage import uniform_filter1d, gaussian_filter1d

import guests
import novedades

APP_NAME = "Mezclón"
SR = 44100            # frecuencia de reproducción
ASR = 22050           # frecuencia de análisis
HOP = 256
NFFT = 1024
FPS = ASR / HOP
DATA_DIR = os.path.join(os.path.expanduser("~"), ".mezclon")
_OLD_DIR = os.path.join(os.path.expanduser("~"), ".dj_inteligente")
if os.path.isdir(_OLD_DIR) and not os.path.exists(DATA_DIR):     # venías de "DJ Inteligente": se conservan tu config y descargas
    try:
        os.rename(_OLD_DIR, DATA_DIR)
    except OSError:
        pass
CACHE = os.path.join(DATA_DIR, "cache")


# ---------------------------------------------------------------------------
# Actualizaciones (solo versiones estables, nunca betas)
#   - Librerías (yt-dlp, numpy, scipy, sounddevice, imageio-ffmpeg): se miran en PyPI en cada PC. Si hay una
#     estable más nueva, se pregunta, se descarga, se prueba con --selftest y se reinicia el programa.
#   - Mezclón: se mira el último Release de GitHub. Si es más nuevo, se pregunta y se instala al reiniciar.
#   Nada se instala sin preguntar. GitHub solo recibe lo que publica el autor.
# ---------------------------------------------------------------------------
GITHUB_REPO = "Fench-bot/mezclon"                   # usuario/repositorio donde se publican las versiones
WEB_BASE = os.environ.get("MEZCLON_WEB", "https://github.com")   # página pública de GitHub (no la API: esa limita por conexión)
CHECK_TIMEOUT = 4                                   # segundos máximos por consulta al buscar actualizaciones
PYPI_BASE = os.environ.get("MEZCLON_PYPI", "https://pypi.org")
UPDATE_DIR = os.path.join(DATA_DIR, "update")
ZIP_NAME = "Mezclon-win64.zip"


def _get_json(url, timeout=15):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mezclon/" + __version__, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf8"))


def _download(url, dest, sha256=None, timeout=60, progress=None):
    """Descarga a un .part, verifica la huella SHA-256 (si se conoce) y recién ahí lo deja en su lugar.
    `progress(fracción)` se llama mientras baja (0 a 1)."""
    import urllib.request
    import hashlib
    req = urllib.request.Request(url, headers={"User-Agent": "Mezclon/" + __version__})
    h = hashlib.sha256()
    part = dest + ".part"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with urllib.request.urlopen(req, timeout=timeout) as r, open(part, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got, last = 0, -1.0
        while True:
            b = r.read(1 << 16)
            if not b:
                break
            h.update(b)
            f.write(b)
            got += len(b)
            if progress and total and got / total - last >= 0.01:
                last = got / total
                progress(min(1.0, last))
    if sha256 and h.hexdigest().lower() != sha256.lower():
        os.remove(part)
        raise RuntimeError("La descarga no coincide con su huella SHA-256")
    os.replace(part, dest)
    return h.hexdigest()


def _safe_extract(zf, dest):
    root = os.path.realpath(dest)
    for m in zf.namelist():
        target = os.path.realpath(os.path.join(dest, m))
        if target != root and not target.startswith(root + os.sep):
            raise RuntimeError("Archivo con ruta sospechosa en el zip: " + m)
    zf.extractall(dest)


def lib_version(pypi_name):
    """Versión que está en uso ahora: la descargada si es más nueva, si no la incluida en el programa."""
    v = ACTIVE_LIBS.get(pypi_name) or _bundled_version(pypi_name)
    if not v:
        m = sys.modules.get(LIBS.get(pypi_name, ""))
        v = getattr(m, "__version__", None)
    return v or "0"


def ytdlp_version():
    v = lib_version("yt-dlp")
    return v if v != "0" else "?"


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def install_dir():
    return os.path.dirname(os.path.abspath(sys.executable))


def pick_wheel(files):
    """Elige el wheel que sirve para esta PC: en Windows el de win_amd64 de este Python, si no el universal."""
    tag = "cp%d%d" % sys.version_info[:2]
    plat, univ = [], []
    for f in files:
        n = f.get("filename", "")
        if f.get("packagetype") != "bdist_wheel" or f.get("yanked") or not n.endswith(".whl"):
            continue
        parts = n[:-4].split("-")
        py, abi, pl = parts[-3], parts[-2], parts[-1]
        if pl == "any" and abi == "none" and py.startswith(("py3", "py2.py3")):
            univ.append(f)
        elif os.name == "nt" and pl == "win_amd64" and (
                (py == tag and abi == tag) or abi == "abi3" or (abi == "none" and py.startswith("py3"))):
            plat.append(f)
    return (plat or univ or [None])[0]


def _rejected():
    try:
        return set(json.load(open(os.path.join(UPDATE_DIR, "rechazadas.json"), encoding="utf8")))
    except Exception:
        return set()


def _check_lib(pypi, rej):
    """Una librería: (dict de actualización | None, error | None)."""
    try:
        data = _get_json("%s/pypi/%s/json" % (PYPI_BASE, pypi), CHECK_TIMEOUT)
        ver = str(data["info"]["version"])
        cur = lib_version(pypi)
        if cur == "0" or not is_stable(ver) or ver_tuple(ver) <= ver_tuple(cur) or "%s-%s" % (pypi, ver) in rej:
            return None, None                               # versión actual desconocida: mejor no tocar nada
        w = pick_wheel(data.get("urls", []))
        if w:
            return {"name": pypi, "mod": LIBS[pypi], "cur": cur, "new": ver, "url": w["url"],
                    "sha256": w["digests"]["sha256"], "filename": w["filename"]}, None
    except Exception as ex:
        return None, "%s: %s" % (pypi, str(ex)[:50])
    return None, None


def find_lib_updates():
    """Librerías con una versión estable más nueva que la que se usa. Lista de dicts; no descarga nada."""
    rej = _rejected()
    with ThreadPoolExecutor(max_workers=len(LIBS)) as ex:
        res = list(ex.map(lambda p: _check_lib(p, rej), LIBS))
    return [r for r, _ in res if r], [e for _, e in res if e]


def _get_text(url, timeout=CHECK_TIMEOUT):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Mezclon/" + __version__})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf8", "replace")


def latest_stable_tag():
    """Tag del último Release estable, leído de la página pública de GitHub (el feed de Releases y, si falla, la
    redirección de /releases/latest). No usa la API, que corta con «rate limit exceeded» si hay muchas consultas
    desde la misma conexión. Devuelve None si no hay ninguno estable."""
    import urllib.request
    import urllib.error
    from urllib.parse import unquote
    try:
        feed = _get_text("%s/%s/releases.atom" % (WEB_BASE, GITHUB_REPO))
        tags = [unquote(t) for t in re.findall(r'/releases/tag/([^"<>\s?#]+)', feed)]
        tags = [t for t in tags if is_stable(t)]
        return max(tags, key=ver_tuple) if tags else None
    except Exception as first:
        err = first

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        req = urllib.request.Request("%s/%s/releases/latest" % (WEB_BASE, GITHUB_REPO), headers={"User-Agent": "Mezclon/" + __version__})
        urllib.request.build_opener(_NoRedirect).open(req, timeout=CHECK_TIMEOUT)
    except urllib.error.HTTPError as e:
        m = re.search(r"/releases/tag/([^/?#]+)$", e.headers.get("Location") or "")
        if e.code in (301, 302, 303, 307, 308) and m:
            tag = unquote(m.group(1))
            return tag if is_stable(tag) else None
    except Exception:
        pass
    raise err


def check_app_update():
    """Último Release estable de GitHub si es más nuevo que esta versión: (version, {nombre: url}, link) o None."""
    from urllib.parse import quote
    tag = latest_stable_tag()
    if not tag or ver_tuple(tag) <= ver_tuple(__version__):
        return None
    base = "%s/%s/releases/download/%s/" % (WEB_BASE, GITHUB_REPO, quote(tag))
    assets = {ZIP_NAME: base + ZIP_NAME, "SHA256SUMS.txt": base + "SHA256SUMS.txt"}
    return tag.lstrip("v"), assets, "%s/%s/releases/tag/%s" % (WEB_BASE, GITHUB_REPO, quote(tag))


def find_updates():
    """Todo lo que hay para actualizar, buscando todo a la vez (así tarda unos segundos como mucho):
    {"app": (ver, assets, url) | None, "libs": [...], "errors": [...]}."""
    rej = _rejected()
    with ThreadPoolExecutor(max_workers=len(LIBS) + 1) as ex:
        fa = ex.submit(check_app_update)
        fl = [ex.submit(_check_lib, p, rej) for p in LIBS]
        libs, errs = [], []
        for f in fl:
            r, e = f.result()
            if r:
                libs.append(r)
            if e:
                errs.append(e)
        app = None
        try:
            app = fa.result()
        except Exception as ex_:
            errs.append("Mezclón: %s" % str(ex_)[:50])
    return {"app": app, "libs": libs, "errors": errs}


def can_self_install():
    return os.name == "nt" and is_frozen() and os.path.isfile(os.path.join(install_dir(), "Mezclon.exe"))


def describe_updates(u):
    lines = []
    if u["app"]:
        lines.append("Mezclón %s (ahora tenés la %s)" % (u["app"][0], __version__))
    for l in u["libs"]:
        lines.append("%s %s (ahora %s)" % (l["name"], l["new"], l["cur"]))
    return lines


class Progress:
    """Reparte una barra de avance (0 a 1) entre varios pasos con distinto peso. `cb(fracción, texto)`."""

    def __init__(self, cb=None, total=1.0):
        self.cb, self.total, self.base = cb or (lambda f, t: None), float(total), 0.0

    def step(self, weight, text):
        base = self.base
        self.base += weight

        def f(frac=0.0, t=None):
            self.cb(min(1.0, (base + weight * frac) / self.total), t or text)
        f(0.0)
        return f


def stage_libs(libs, log=lambda m: None, prog=None):
    """Descarga las librerías, verifica su SHA-256, las prueba en un proceso aparte con --selftest y recién ahí las confirma."""
    import zipfile
    prog = prog or Progress(None, len(libs) + 1)
    trial = os.path.join(UPDATE_DIR, "libs-prueba")
    shutil.rmtree(trial, ignore_errors=True)
    os.makedirs(trial)
    try:
        for l in libs:
            log("Descargando %s %s..." % (l["name"], l["new"]))
            pf = prog.step(1, "Descargando %s %s" % (l["name"], l["new"]))
            whl = os.path.join(UPDATE_DIR, l["filename"])
            _download(l["url"], whl, l["sha256"], timeout=180, progress=pf)
            dest = os.path.join(trial, "%s-%s" % (l["mod"], l["new"]))
            try:
                with zipfile.ZipFile(whl) as z:
                    _safe_extract(z, dest)
            finally:
                os.remove(whl)
            if not (os.path.isdir(os.path.join(dest, l["mod"])) or os.path.isfile(os.path.join(dest, l["mod"] + ".py"))):
                raise RuntimeError("El paquete de %s descargado está incompleto" % l["name"])
        log("Probando las librerías nuevas...")
        prog.step(1, "Probando las librerías nuevas")
        out = os.path.join(UPDATE_DIR, "prueba.txt")
        cmd = [sys.executable, "--selftest", out] if is_frozen() else [sys.executable, os.path.abspath(__file__), "--selftest", out]
        env = dict(os.environ, MEZCLON_LIBS_TRY=trial)
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        try:
            rc = subprocess.run(cmd, env=env, timeout=300, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, **kw).returncode
        except Exception:
            rc = -1
        if rc != 0:
            bad = _rejected() | {"%s-%s" % (l["name"], l["new"]) for l in libs}
            json.dump(sorted(bad), open(os.path.join(UPDATE_DIR, "rechazadas.json"), "w", encoding="utf8"))
            raise RuntimeError("Las librerías nuevas no pasaron la prueba; sigo con las actuales")
        os.makedirs(LIBS_DIR, exist_ok=True)
        json.dump({"app": __version__}, open(os.path.join(LIBS_DIR, "meta.json"), "w", encoding="utf8"))
        for l in libs:
            for pypi, ver, path in _lib_entries(LIBS_DIR):
                if pypi == l["name"]:
                    shutil.rmtree(path, ignore_errors=True)
            os.replace(os.path.join(trial, "%s-%s" % (l["mod"], l["new"])),
                       os.path.join(LIBS_DIR, "%s-%s" % (l["mod"], l["new"])))
    finally:
        shutil.rmtree(trial, ignore_errors=True)
    return True


def stage_app_update(ver, assets, prog=None):
    """Descarga el zip del Release, verifica su SHA-256 contra SHA256SUMS.txt y lo extrae. Devuelve (carpeta_archivos, carpeta_trabajo)."""
    import zipfile
    if ZIP_NAME not in assets or "SHA256SUMS.txt" not in assets:
        raise RuntimeError("El Release %s no trae el zip y su SHA256SUMS.txt" % ver)
    prog = prog or Progress(None, 1.0)
    d = os.path.join(UPDATE_DIR, ver)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    prog.step(0.3, "Verificando la versión %s" % ver)
    sums = os.path.join(d, "SHA256SUMS.txt")
    _download(assets["SHA256SUMS.txt"], sums)
    want = None
    for line in open(sums, encoding="utf8", errors="ignore"):
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == ZIP_NAME:
            want = parts[0]
    if not want:
        raise RuntimeError("SHA256SUMS.txt no incluye " + ZIP_NAME)
    zp = os.path.join(d, ZIP_NAME)
    _download(assets[ZIP_NAME], zp, want, timeout=300, progress=prog.step(4.7, "Descargando Mezclón %s" % ver))
    prog.step(1.0, "Instalando los archivos nuevos")
    files = os.path.join(d, "files")
    with zipfile.ZipFile(zp) as z:
        _safe_extract(z, files)
    if not os.path.isfile(os.path.join(files, "Mezclon.exe")):
        raise RuntimeError("El zip descargado no trae Mezclon.exe")
    os.remove(zp)
    return files, d


def prepare_updates(u, log=lambda m: None, progress=None):
    """Descarga y verifica todo lo elegido. Devuelve lo que hay que instalar al reiniciar: (carpeta_archivos, carpeta_trabajo) o None.
    `progress(fracción, texto)` avisa cómo va (para la barra)."""
    app = bool(u["app"] and can_self_install())
    prog = Progress(progress, (len(u["libs"]) + 1 if u["libs"] else 0) + (6.0 if app else 0))
    if u["libs"]:
        stage_libs(u["libs"], log, prog)
    stage = None
    if app:
        log("Descargando Mezclón %s..." % u["app"][0])
        stage = stage_app_update(u["app"][0], u["app"][1], prog)
    if progress:
        progress(1.0, "Listo")
    return stage


def write_update_script(src_files, dst_dir, work_dir, relaunch=None):
    """Script de Windows que espera a que Mezclón se cierre, copia los archivos nuevos encima (sin borrar nada),
    limpia y vuelve a abrir el programa."""
    bat = os.path.join(UPDATE_DIR, "instalar_actualizacion.bat")
    log = os.path.join(UPDATE_DIR, "actualizacion.log")
    txt = "@echo off\r\ntimeout /t 2 /nobreak >nul\r\n"
    if src_files:
        txt += ("robocopy \"%s\" \"%s\" /E /R:30 /W:2 /NFL /NDL /NJH /NJS /NP >nul\r\n"
                "if errorlevel 8 (\r\n  echo %%date%% %%time%% error al copiar la actualizacion >> \"%s\"\r\n  goto :abrir\r\n)\r\n"
                "rmdir /s /q \"%s\"\r\n"
                "echo %%date%% %%time%% actualizado >> \"%s\"\r\n") % (src_files, dst_dir, log, work_dir, log)
    if relaunch:
        txt += ":abrir\r\nstart \"\" " + " ".join('"%s"' % a for a in relaunch) + "\r\n"
    with open(bat, "w", encoding="utf8", newline="") as f:
        f.write(txt)
    return bat


def restart_program(stage=None):
    """Lanza el reinicio (instalando antes la versión nueva si hay `stage`). Después hay que cerrar la ventana.
    Si se instaló una versión nueva, el programa se abre con --updated para mostrar las novedades."""
    extra = [a for a in sys.argv[1:] if a != "--updated"]
    cmd = [sys.executable] if is_frozen() else [sys.executable, os.path.abspath(sys.argv[0])]
    cmd += extra + (["--updated"] if stage else [])
    if os.name == "nt":
        bat = write_update_script(stage[0] if stage else None, install_dir(), stage[1] if stage else None, cmd)
        subprocess.Popen(["cmd", "/c", bat], creationflags=0x00000008 | 0x08000000, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["sh", "-c", 'sleep 2; exec "$@"', "sh"] + cmd, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

AUDIO_EXT = (".mp3", ".mp4", ".m4a", ".wav", ".flac", ".ogg", ".aac", ".webm", ".mkv", ".opus")

CONF_MIN = 1.3   # confianza mínima de la grilla de beats para mezclar "a tempo"

# ---------------------------------------------------------------------------
# Técnicas de mezcla
#   sync : necesita tempos compatibles y grilla confiable (beatmatch)
#   ov   : los dos temas suenan a la vez (mezcla solapada, la más natural)
#   pre  : beats de "preparación" antes de que entre el tema nuevo (solo técnicas sin solape)
# ---------------------------------------------------------------------------
MOVES = {
    "eq_blend":     dict(nombre="MEZCLA CON EQ",     sync=True,  ov=True,  pre=0),
    "bass_swap":    dict(nombre="CAMBIO DE GRAVES",  sync=True,  ov=True,  pre=0),
    "filter_blend": dict(nombre="MEZCLA CON FILTRO", sync=True,  ov=True,  pre=0),
    "slow_fade":    dict(nombre="FUNDIDO SUAVE",     sync=True,  ov=True,  pre=0, scale=1.5),   # graves y medios se cruzan despacio
    "quick_swap":   dict(nombre="CAMBIO RAPIDO",     sync=True,  ov=True,  pre=0, scale=0.5),   # solape corto con cambio de graves
    "lp_open":      dict(nombre="ENTRADA CON FILTRO", sync=True, ov=True,  pre=0),              # el nuevo entra "tapado" y se abre
    "free_blend":   dict(nombre="MEZCLA LIBRE",      sync=False, ov=True,  pre=0),
    "echo_out":     dict(nombre="ECHO OUT",          sync=False, ov=False, pre=4),
    "filter_drop":  dict(nombre="FILTRO + DROP",     sync=False, ov=False, pre=8),
    "roll_drop":    dict(nombre="ROLL + DROP",       sync=False, ov=False, pre=4),
    "cut":          dict(nombre="CORTE EN EL UNO",   sync=False, ov=False, pre=0),
    "brake":        dict(nombre="FRENO DE PLATO",    sync=False, ov=False, pre=2),
    "backspin":     dict(nombre="BACKSPIN",          sync=False, ov=False, pre=2),
}

# ---------------------------------------------------------------------------
# Perfiles por género
#   bpm      : rango donde se "pliega" el tempo detectado (evita medio/doble tiempo)
#   beats    : duración (en beats) de las mezclas a tempo (32 beats ≈ 15 s a 128 BPM: los dos temas conviven bastante)
#   secs     : duración (en segundos) de la mezcla libre, cuando los tempos no calzan
#   moves    : técnicas que usa ese DJ y con qué frecuencia relativa
#   max_play : segundos máximos que suena un tema antes de empezar a mezclar
#   limit    : cuánto se puede acelerar/frenar un tema para igualar tempos
#   target   : balance espectral objetivo (graves, medios, agudos) para la auto-EQ
#   harm     : True = géneros tranquilos/melódicos, donde importa que las tonalidades combinen
# Los cortes secos (cut, brake, backspin, drops) quedaron fuera de los perfiles: suenan forzados.
# ---------------------------------------------------------------------------
PROFILES = {
    "bachata":     dict(nombre="Bachata",     bpm=(100, 145), beats=32, secs=16, harm=True,
                        moves=dict(eq_blend=5, slow_fade=2, filter_blend=1, echo_out=1),
                        max_play=175, limit=0.06, target=(0.50, 0.42, 0.08)),
    "rock":        dict(nombre="Rock",        bpm=(90, 180),  beats=32, secs=12,
                        moves=dict(eq_blend=5, filter_blend=1, lp_open=1, echo_out=1),
                        max_play=210, limit=0.08, target=(0.45, 0.45, 0.10)),
    "electronica": dict(nombre="Electrónica", bpm=(105, 150), beats=64, secs=20,
                        moves=dict(bass_swap=5, filter_blend=4, lp_open=2, eq_blend=1, echo_out=1),
                        max_play=300, limit=0.08, target=(0.60, 0.32, 0.08)),
    "techengue":   dict(nombre="Techengue",   bpm=(85, 150),  beats=32, secs=12,
                        moves=dict(bass_swap=4, quick_swap=2, filter_blend=3, eq_blend=2, echo_out=1),
                        max_play=150, limit=0.10, target=(0.58, 0.34, 0.08)),
    "reggaeton":   dict(nombre="Reggaetón",   bpm=(85, 112),  beats=32, secs=12,
                        moves=dict(bass_swap=4, quick_swap=3, eq_blend=2, filter_blend=1, echo_out=1),
                        max_play=170, limit=0.08, target=(0.58, 0.34, 0.08)),
    "hiphop":      dict(nombre="Hip hop / Trap", bpm=(70, 112), beats=32, secs=12,
                        moves=dict(quick_swap=3, eq_blend=3, bass_swap=2, echo_out=2),
                        max_play=150, limit=0.08, target=(0.58, 0.34, 0.08)),
    "cumbia":      dict(nombre="Cumbia",      bpm=(80, 118),  beats=32, secs=14, harm=True,
                        moves=dict(eq_blend=5, slow_fade=2, bass_swap=1, echo_out=1),
                        max_play=170, limit=0.07, target=(0.50, 0.42, 0.08)),
    "cuarteto":    dict(nombre="Cuarteto",    bpm=(115, 150), beats=32, secs=12,
                        moves=dict(eq_blend=4, quick_swap=3, bass_swap=2, filter_blend=1),
                        max_play=170, limit=0.08, target=(0.50, 0.42, 0.08)),
    "salsa":       dict(nombre="Salsa",       bpm=(140, 200), beats=32, secs=16, harm=True,
                        moves=dict(eq_blend=5, slow_fade=2, echo_out=1),
                        max_play=200, limit=0.06, target=(0.46, 0.46, 0.08)),
    "pop":         dict(nombre="Pop",         bpm=(85, 135),  beats=32, secs=14,
                        moves=dict(eq_blend=4, filter_blend=2, lp_open=2, quick_swap=1, echo_out=1),
                        max_play=190, limit=0.08, target=(0.50, 0.42, 0.08)),
    "balada":      dict(nombre="Baladas / Lentos", bpm=(55, 100), beats=16, secs=18, harm=True,
                        moves=dict(slow_fade=5, eq_blend=2, echo_out=1),
                        max_play=200, limit=0.05, target=(0.46, 0.46, 0.08)),
    "general":     dict(nombre="General",     bpm=(80, 170),  beats=32, secs=14,
                        moves=dict(eq_blend=4, bass_swap=2, filter_blend=2, lp_open=1, echo_out=1),
                        max_play=210, limit=0.08, target=(0.52, 0.40, 0.08)),
}
KEYWORDS = [                      # "xxx$" = palabra exacta; sin $ = cualquier palabra que empiece así
    ("techengue", ["techengue", "tekengue", "techenge", "tekenge", "dembow"]),
    ("reggaeton", ["reggaeton", "reggaetón", "regueton", "reguetón", "perreo", "urbano"]),
    ("hiphop", ["hip hop", "hip-hop", "hiphop", "rap$", "rapero", "trap", "drill"]),
    ("cuarteto", ["cuarteto"]),
    ("cumbia", ["cumbia", "villera"]),
    ("salsa", ["salsa", "timba"]),
    ("bachata", ["bachata"]),
    ("balada", ["balada", "romantic", "romántic", "lento", "slow$"]),
    ("rock", ["rock", "metal", "punk", "indie", "grunge"]),
    ("pop", ["pop$"]),
    ("electronica", ["electr", "edm", "house", "techno", "trance", "dance", "remix"]),
]


PICK_POOL = 4               # el próximo tema se sortea entre los 4 que mejor mezclan...
PICK_MARGIN = 0.12          # ...y que no estén mucho peor que el mejor (diferencia de tempo en proporción)
RECENT_STARTS = 6           # cuántos temas de inicio de sesiones anteriores se recuerdan
GUEST_MAX_GAP = 0.25        # diferencia de tempo máxima (en proporción) para que un pedido de invitado tenga ventaja
GUEST_MAX_KEYCOST = 0.09    # y tonalidad que no choque (en géneros donde se mira)


def classify_text(text):
    """Género probable de un tema según su título, canal y etiquetas (None si no se nota)."""
    return guess_genre(re.sub(r"\b(remix\w*|dance\w*)", " ", text or "", flags=re.I))


STATS_PATH = os.path.join(DATA_DIR, "stats.json")


def new_stats():
    return {"seconds": 0.0, "sessions": 0, "tracks": 0, "requests": 0, "genres": {}, "longest": 0.0,
            "since": datetime.date.today().isoformat()}


def load_stats():
    """Contador de reproducción: se guarda en ~/.mezclon y sobrevive a sesiones y actualizaciones."""
    s = new_stats()
    for path in (STATS_PATH, STATS_PATH + ".bak"):
        try:
            d = json.load(open(path, encoding="utf8"))
            for k in ("seconds", "longest"):
                if isinstance(d.get(k), (int, float)) and d[k] >= 0:
                    s[k] = float(d[k])
            for k in ("sessions", "tracks", "requests"):
                if isinstance(d.get(k), int) and d[k] >= 0:
                    s[k] = d[k]
            if isinstance(d.get("genres"), dict):
                s["genres"] = {str(g): float(v) for g, v in d["genres"].items() if isinstance(v, (int, float)) and v >= 0}
            if isinstance(d.get("since"), str) and re.fullmatch(r"\d{4}-\d\d-\d\d", d["since"]):
                s["since"] = d["since"]
            return s
        except Exception:
            continue
    return s


def save_stats(s):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = STATS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(s, f)
        if os.path.exists(STATS_PATH):
            shutil.copyfile(STATS_PATH, STATS_PATH + ".bak")
        os.replace(tmp, STATS_PATH)
    except Exception:
        pass


def fmt_minutes(seconds):
    m = int(seconds // 60)
    return "%d h %02d min" % (m // 60, m % 60) if m >= 60 else "%d min" % m


def genre_label(key):
    return PROFILES[key]["nombre"] if key in PROFILES else (key or "")


def guess_genre(text):
    t = (text or "").lower()
    for key, words in KEYWORDS:
        for w in words:
            pat = r"\b" + re.escape(w[:-1]) + r"\b" if w.endswith("$") else r"\b" + re.escape(w)
            if re.search(pat, t):
                return key
    return None


# ---------------------------------------------------------------------------
# Decodificación (ffmpeg incluido vía imageio-ffmpeg) y YouTube (yt-dlp)
# ---------------------------------------------------------------------------
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def decode(path, sr, ch):
    cmd = [ffmpeg_exe(), "-v", "error", "-nostdin", "-i", path, "-vn",
           "-f", "f32le", "-acodec", "pcm_f32le", "-ac", str(ch), "-ar", str(sr), "-"]
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000  # sin ventana de consola
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    if not p.stdout:
        raise RuntimeError("No pude decodificar el audio: " + p.stderr.decode("utf8", "ignore")[-200:])
    a = np.frombuffer(p.stdout, dtype=np.float32)
    a = a[: len(a) // ch * ch]
    return a.copy() if ch == 1 else a.reshape(-1, ch).copy()


def download_youtube(url):
    import yt_dlp
    os.makedirs(CACHE, exist_ok=True)
    opts = {"format": "bestaudio/best", "outtmpl": os.path.join(CACHE, "%(id)s.%(ext)s"),
            "noplaylist": True, "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
        path = y.prepare_filename(info)
    return path, (info.get("title") or url), info.get("id")


def sponsorblock_cuts(video_id):
    """Partes NO musicales de un video de YouTube (intro hablada, skits, créditos) según SponsorBlock.
    Devuelve (lista de (inicio, fin) en segundos, duración del video) o None si no hay datos / no hay conexión."""
    import json
    import hashlib
    import urllib.request
    from urllib.parse import quote
    try:
        h = hashlib.sha256(video_id.encode()).hexdigest()[:4]
        url = ("https://sponsor.ajay.app/api/skipSegments/%s?categories=%s&actionTypes=%s"
               % (h, quote('["music_offtopic"]'), quote('["skip"]')))
        req = urllib.request.Request(url, headers={"User-Agent": "Mezclon"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.load(r)
    except Exception:
        return None
    segs, vdur = [], 0.0
    for item in data:
        if item.get("videoID") != video_id:
            continue
        for sg in item.get("segments", [item]):
            if sg.get("category") != "music_offtopic" or not sg.get("segment"):
                continue
            s0, e0 = float(sg["segment"][0]), float(sg["segment"][1])
            if e0 - s0 >= 1.0:
                segs.append((s0, e0))
            vdur = float(sg.get("videoDuration") or vdur or 0)
    return (segs, vdur) if segs else None


def apply_cuts(a, sr, cuts):
    """Saca del audio los tramos no musicales (con micro-fundidos para que no haya clicks)."""
    if not cuts:
        return a
    segs, vdur = cuts
    dur = len(a) / sr
    if vdur and abs(vdur - dur) > 5:        # el archivo no es el mismo video que vieron los usuarios de SponsorBlock
        return a
    keep = np.ones(len(a), bool)
    for s0, e0 in segs:
        keep[int(s0 * sr):int(e0 * sr)] = False
    if keep.all() or keep.sum() < 20 * sr:
        return a
    edges = np.flatnonzero(np.diff(np.concatenate(([0], keep.view(np.int8), [0]))))
    parts = []
    fade = int(0.01 * sr)
    for i in range(0, len(edges), 2):
        p = a[edges[i]:edges[i + 1]].copy()
        m = min(fade, len(p) // 2)
        if m > 1:
            ramp = np.linspace(0, 1, m, dtype=np.float32)
            ramp = ramp if p.ndim == 1 else ramp[:, None]
            p[:m] *= ramp
            p[-m:] *= ramp[::-1]
        parts.append(p)
    return np.concatenate(parts) if parts else a


def safe_name(t):
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", t or "").strip(" .")
    return t[:120] or "cancion"


def unique_path(folder, base, ext):
    p = os.path.join(folder, base + ext)
    k = 2
    while os.path.exists(p):
        p = os.path.join(folder, "%s (%d)%s" % (base, k, ext))
        k += 1
    return p


QUALITIES = {   # clave: (texto en pantalla, kbps; None = sin recomprimir)
    "light": ("Liviana · MP3 128 kbps (≈ 1 MB por minuto)", 128),
    "mid":   ("Equilibrada · MP3 192 kbps (≈ 1,4 MB por minuto)", 192),
    "high":  ("Alta · MP3 256 kbps (≈ 1,9 MB por minuto)", 256),
    "orig":  ("Original · sin recomprimir (puede pesar más)", None),
}
AUDIO_ONLY = (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".webm")
_NOWIN = {"creationflags": 0x08000000} if os.name == "nt" else {}


def encode_mp3(audio, sr, dst, title="", kbps=192):
    cmd = [ffmpeg_exe(), "-y", "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
           "-vn", "-codec:a", "libmp3lame", "-b:a", "%dk" % kbps, "-metadata", "title=" + title, dst]
    p = subprocess.run(cmd, input=np.ascontiguousarray(audio, dtype=np.float32).tobytes(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_NOWIN)
    if p.returncode != 0 or not os.path.exists(dst):
        raise RuntimeError(p.stderr.decode("utf8", "ignore")[-200:])


def transcode_mp3(src, dst, kbps, title=""):
    """Convierte cualquier archivo (también un mp4 con video) a mp3 solo-audio del bitrate pedido."""
    cmd = [ffmpeg_exe(), "-y", "-v", "error", "-nostdin", "-i", src, "-vn", "-map", "0:a:0",
           "-codec:a", "libmp3lame", "-b:a", "%dk" % kbps, "-metadata", "title=" + title, dst]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_NOWIN)
    if p.returncode != 0 or not os.path.exists(dst):
        raise RuntimeError(p.stderr.decode("utf8", "ignore")[-200:])


def probe_kbps(path):
    """Bitrate (kbps) que informa ffmpeg para el archivo, o None."""
    try:
        p = subprocess.run([ffmpeg_exe(), "-hide_banner", "-nostdin", "-i", path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=30, **_NOWIN)
        m = re.search(r"bitrate:\s*(\d+)\s*kb/s", p.stderr.decode("utf8", "ignore"))
        return int(m.group(1)) if m else None
    except Exception:
        return None


def save_track(path, title, cuts, folder, quality="light"):
    """Guarda la canción en la carpeta, solo audio y liviana. Si ya es un audio igual o más liviano que lo pedido,
    se copia sin recomprimir (no se pierde calidad ni se agranda); si SponsorBlock marcó partes no musicales, se guarda limpia."""
    kbps = QUALITIES.get(quality, QUALITIES["light"])[1]
    base = safe_name(title)
    ext = os.path.splitext(path)[1].lower()
    if cuts:
        a = decode(path, 44100, 2)
        b = apply_cuts(a, 44100, cuts)
        if len(b) != len(a):
            dst = unique_path(folder, base, ".mp3")
            try:
                encode_mp3(b, 44100, dst, title, kbps or 192)
                return dst
            except Exception:
                if os.path.exists(dst):
                    os.remove(dst)
    if ext in AUDIO_ONLY:
        src_kbps = probe_kbps(path) if kbps else None
        if kbps is None or (src_kbps and src_kbps <= kbps * 1.1):
            dst = unique_path(folder, base, ext)
            shutil.copy2(path, dst)
            return dst
    dst = unique_path(folder, base, ".mp3")
    try:
        transcode_mp3(path, dst, kbps or 192, title)
        return dst
    except Exception:
        if os.path.exists(dst):
            os.remove(dst)
        dst = unique_path(folder, base, ext or ".m4a")
        shutil.copy2(path, dst)
        return dst


def cache_size(keep=()):
    """Tamaño de las descargas temporales y cuántos archivos se pueden borrar (los de `keep` están en uso)."""
    total = n = 0
    try:
        for f in os.listdir(CACHE):
            p = os.path.join(CACHE, f)
            if os.path.isfile(p):
                total += os.path.getsize(p)
                n += p not in keep
    except Exception:
        pass
    return total, n


def clear_cache(keep=()):
    freed = 0
    try:
        for f in os.listdir(CACHE):
            p = os.path.join(CACHE, f)
            if os.path.isfile(p) and p not in keep:
                try:
                    sz = os.path.getsize(p)
                    os.remove(p)
                    freed += sz
                except Exception:
                    pass
    except Exception:
        pass
    return freed


def human(nbytes):
    for u in ("B", "KB", "MB", "GB"):
        if nbytes < 1024 or u == "GB":
            return ("%.0f %s" if u in ("B", "KB") else "%.1f %s") % (nbytes, u)
        nbytes /= 1024.0


# ---------------------------------------------------------------------------
# Análisis: BPM, beats, compás, energía, balance espectral
# ---------------------------------------------------------------------------
class Info:
    pass


def _tempo_estimate(o, lo, hi):
    n = len(o)
    f = np.fft.rfft(o, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac = ac / (n - np.arange(n))
    bpms = np.arange(60.0, 200.01, 0.25)
    lags = 60.0 * FPS / bpms
    x = np.arange(n)
    val = np.interp(lags, x, ac) + 0.5 * np.interp(2 * lags, x, ac) + 0.25 * np.interp(4 * lags, x, ac)
    center = math.sqrt(lo * hi)
    prior = np.exp(-0.5 * (np.log2(bpms / center) / 0.55) ** 2)
    bpm = float(bpms[np.argmax(val * prior)])
    if bpm > hi and bpm / 2 >= lo * 0.9:
        bpm /= 2
    elif bpm < lo and bpm * 2 <= hi * 1.1:
        bpm *= 2
    return bpm


def _refine(o, bpm0):
    n = len(o)
    best = (-1.0, bpm0, 0.0)
    for bpm in np.arange(bpm0 - 1.5, bpm0 + 1.5001, 0.02):
        P = 60.0 * FPS / bpm
        K = int((n - 1) // P)
        if K < 8:
            continue
        k = np.arange(K)
        phs = np.arange(0, P, 0.25)
        idx = np.clip(np.round(phs[:, None] + k[None, :] * P).astype(int), 0, n - 1)
        sc = o[idx].sum(1) / K
        j = int(np.argmax(sc))
        if sc[j] > best[0]:
            best = (float(sc[j]), float(bpm), float(phs[j]))
    return best[1], best[2]


def _song_span(o, rms, bpm, phase, med, dur):
    """Busca el tramo donde suena la canción (los golpes caen sobre una grilla estable de beats) y
    descarta intro hablada / escenas / final sin música. Devuelve (confianza de la grilla, inicio_s, fin_s);
    inicio y fin son None si no se puede asegurar (ej. baladas sin batería: ahí no se recorta nada)."""
    n = len(o)
    Pf = 60.0 * FPS / bpm
    K = int((n - 1 - phase) // Pf)
    g = np.round(phase + np.arange(max(K, 0)) * Pf).astype(int)
    g = g[(g >= 2) & (g < n - 2)]
    if len(g) < 16:
        return 0.0, None, None
    gm = np.zeros(n, bool)
    for d in (-1, 0, 1):
        gm[np.clip(g + d, 0, n - 1)] = True
    conf = float(o[gm].mean() / (o.mean() + 1e-9))
    W, H = int(6 * FPS), int(0.5 * FPS)
    if conf < CONF_MIN or n < 4 * W:
        return conf, None, None
    st = np.arange(0, n - W + 1, H)
    good = np.zeros(len(st), bool)
    for i, s0 in enumerate(st):
        seg, m = o[s0:s0 + W], gm[s0:s0 + W]
        sc = (seg[m].mean() + 1e-9) / (seg.mean() + 1e-9)
        good[i] = sc > 1.35 and rms[s0:s0 + W].mean() > 0.2 * med
    i = 0                                   # cerrar huecos de hasta 4 s (quiebres dentro de la canción)
    while i < len(good):
        if good[i]:
            i += 1
            continue
        j = i
        while j < len(good) and not good[j]:
            j += 1
        if i > 0 and j < len(good) and j - i <= 8:
            good[i:j] = True
        i = j
    runs, i = [], 0
    while i < len(good):
        if not good[i]:
            i += 1
            continue
        j = i
        while j < len(good) and good[j]:
            j += 1
        if j - i >= 12:
            runs.append((i, j))
        i = j
    if not runs:
        return conf, None, None
    s_f = int(st[runs[0][0]])
    e_f = int(min(n, st[runs[-1][1] - 1] + W))
    bs = np.max([o[np.clip(g + d, 0, n - 1)] for d in (-2, -1, 0, 1, 2)], axis=0)
    inside = (g >= s_f) & (g < e_f)
    if inside.sum() < 16:
        return conf, None, None
    ref = float(np.median(bs[inside]))
    hit = (bs >= 0.45 * ref).astype(int)                    # ¿hay un golpe fuerte sobre ese beat?
    rm = np.convolve(hit, np.ones(8, int), "valid")          # golpes en los próximos 8 beats (el habla casi nunca cae sobre la grilla)
    first = [i for i in range(len(rm)) if g[i] >= max(0, s_f - W // 2) and rm[i] >= 7 and hit[i]]
    last = [i + 7 for i in range(len(rm)) if g[i + 7] <= e_f and rm[i] >= 7 and hit[i + 7]]
    if not first or not last or last[-1] <= first[0]:
        return conf, None, None
    i0, j0 = first[0], last[-1]
    rs = uniform_filter1d(rms, 9)
    lvl = float(np.median(rs[g[i0]:g[j0]]))
    e = int(g[j0])
    lim = min(n - 2, e + int(3.5 * FPS))
    while e < lim and rs[e + 1] > 0.3 * lvl:               # deja sonar el último acorde
        e += 1
    start_t = g[i0] * HOP / ASR + 0.5 * NFFT / ASR - 0.02
    end_t = e * HOP / ASR + 0.5 * NFFT / ASR
    if end_t - start_t < max(30.0, 0.4 * dur):
        return conf, None, None
    return conf, max(0.0, start_t), end_t


NORM = {"on": True}              # normalización de volumen entre temas (Configuración > General)
LOUD_TARGET = -17.5              # sonoridad objetivo (escala aproximada de LUFS)
_KS_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_KS_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def loudness(y, sr):
    """Sonoridad aproximada (parecida a LUFS integrado): filtro de ponderación, bloques de 400 ms y compuertas."""
    if len(y) < sr:
        return -70.0
    hp1 = signal.butter(2, 100.0 / (sr / 2), "high", output="sos")
    hp2 = signal.butter(2, 2000.0 / (sr / 2), "high", output="sos")
    yw = signal.sosfilt(hp1, y) + 0.58 * signal.sosfilt(hp2, y)      # corta graves y realza agudos, como el oído
    sq = np.concatenate([[0.0], np.cumsum(yw.astype(np.float64) ** 2)])
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    st = np.arange(0, len(yw) - blk, hop)
    if len(st) == 0:
        return -70.0
    ms = (sq[st + blk] - sq[st]) / blk
    lk = -0.691 + 10 * np.log10(ms + 1e-12)
    ms1 = ms[lk > -70]
    if len(ms1) == 0:
        return -70.0
    rel = -0.691 + 10 * np.log10(ms1.mean()) - 10
    ms2 = ms[lk > max(-70, rel)]
    return float(-0.691 + 10 * np.log10(ms2.mean() + 1e-12)) if len(ms2) else -70.0


def camelot(pc, minor):
    """Tonalidad (nota 0-11, modo) a código Camelot, por ejemplo (0, mayor) = 8B y (9, menor) = 8A."""
    major_pc = (pc + 3) % 12 if minor else pc
    return "%d%s" % (((major_pc * 7) % 12 + 7) % 12 + 1, "A" if minor else "B")


def detect_key(y, sr, a, b):
    """Tonalidad por perfiles de Krumhansl sobre un cromagrama. Devuelve (código Camelot, confianza 0-1) o (None, 0)."""
    seg = y[int(a * sr): int(b * sr)]
    if len(seg) > 90 * sr:
        mid = len(seg) // 2
        seg = seg[mid - 45 * sr: mid + 45 * sr]
    n, hop = 4096, 2048
    if len(seg) < n * 6:
        return None, 0.0
    fr = np.lib.stride_tricks.sliding_window_view(seg.astype(np.float32), n)[::hop]
    mag = np.sqrt(np.abs(np.fft.rfft(fr * np.hanning(n).astype(np.float32), axis=1))).sum(0)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    sel = (f >= 65) & (f <= 2100)
    pc = np.round(12 * np.log2(f[sel] / 440.0) + 69).astype(int) % 12
    chroma = np.bincount(pc, weights=mag[sel], minlength=12)
    if chroma.std() < 1e-9:
        return None, 0.0
    sc = []
    for k in range(12):
        sc.append((np.corrcoef(np.roll(_KS_MAJ, k), chroma)[0, 1], k, False))
        sc.append((np.corrcoef(np.roll(_KS_MIN, k), chroma)[0, 1], k, True))
    sc.sort(reverse=True)
    return camelot(sc[0][1], sc[0][2]), float(sc[0][0])      # confianza = qué tan bien calza con el perfil


def key_cost(ka, kb, conf_a=1.0, conf_b=1.0):
    """0 = tonalidades que combinan (misma, vecina en la rueda Camelot o relativa), 1 = chocan. 0.5 si no se sabe."""
    if not ka or not kb or min(conf_a, conf_b) < KEY_MIN_CONF:
        return 0.5
    na, nb = int(ka[:-1]), int(kb[:-1])
    d = min((na - nb) % 12, (nb - na) % 12)
    if ka[-1] == kb[-1]:
        return (0.0, 0.1, 0.55, 0.9, 1.0, 1.0, 1.0)[d]
    return (0.1, 0.7, 1.0, 1.0, 1.0, 1.0, 1.0)[d]


KEY_MIN_CONF = 0.5


def analyze(path, prof, clean=True, cuts=None):
    y = apply_cuts(decode(path, ASR, 1), ASR, cuts)
    if len(y) < ASR * 10:
        raise ValueError("canción demasiado corta")
    dur = len(y) / ASR
    nfr = 1 + (len(y) - NFFT) // HOP
    win = np.hanning(NFFT).astype(np.float32)
    freqs = np.fft.rfftfreq(NFFT, 1.0 / ASR)
    nb = int(np.searchsorted(freqs, 5000))
    nlow = int(np.searchsorted(freqs, 150))
    i200 = int(np.searchsorted(freqs, 200))
    i2500 = int(np.searchsorted(freqs, 2500))
    flux = np.zeros(nfr)
    lflux = np.zeros(nfr)
    rms = np.zeros(nfr)
    bands = np.zeros((nfr, 3))
    fp_edges = np.geomspace(50, 8000, 17)
    fp_idx = np.searchsorted(freqs, fp_edges)
    for k in range(1, len(fp_idx)):
        fp_idx[k] = max(fp_idx[k], fp_idx[k - 1] + 1)
    fpb = np.zeros((nfr, 16))
    prev = None
    for s in range(0, nfr, 2048):
        e = min(nfr, s + 2048)
        idx = (np.arange(s, e) * HOP)[:, None] + np.arange(NFFT)[None, :]
        fr = y[idx]
        rms[s:e] = np.sqrt((fr ** 2).mean(1))
        mag = np.abs(np.fft.rfft(fr * win, axis=1))
        pw = mag ** 2
        bands[s:e, 0] = pw[:, :i200].sum(1)
        bands[s:e, 1] = pw[:, i200:i2500].sum(1)
        bands[s:e, 2] = pw[:, i2500:].sum(1)
        fpb[s:e] = np.add.reduceat(pw, fp_idx, axis=1)[:, :16]
        lm = np.log1p(10 * mag[:, :nb])
        d = np.diff(lm, axis=0, prepend=(prev if prev is not None else lm[:1]))
        d = np.maximum(d, 0)
        flux[s:e] = d.sum(1)
        lflux[s:e] = d[:, :nlow].sum(1)
        prev = lm[-1:]

    pos_rms = rms[rms > 0]
    med = float(np.median(pos_rms)) if len(pos_rms) else 1e-6
    act = np.where(rms > 0.1 * med)[0]
    if len(act) == 0:
        raise ValueError("audio vacío")
    active_start = act[0] * HOP / ASR
    play_end = min(dur, (act[-1] * HOP + NFFT) / ASR)

    o = flux - uniform_filter1d(flux, max(3, int(0.5 * FPS)))
    o = gaussian_filter1d(np.maximum(o, 0), 1.0)
    o = o / (o.std() + 1e-9)
    lo, hi = prof["bpm"]
    bpm0 = _tempo_estimate(o, lo, hi)
    bpm, phase = _refine(o, bpm0)
    P = 60.0 / bpm
    t0_flux = phase * HOP / ASR                  # grilla alineada con los picos del flujo espectral
    t0 = t0_flux + 0.5 * NFFT / ASR              # el flujo se detecta ~media ventana antes del golpe real

    # downbeat: el golpe de bombo más fuerte entre los 4 beats del compás
    nbeats = int((dur - t0_flux) / P)
    bf = np.round((t0_flux + np.arange(nbeats) * P) * FPS).astype(int)
    bf = bf[(bf > 1) & (bf < nfr - 2)]
    strength = np.array([lflux[b - 1:b + 2].max() for b in bf]) if len(bf) else np.zeros(4)
    off = 0
    if len(strength) >= 8:
        off = int(np.argmax([strength[i::4].mean() for i in range(4)]))
    # limpieza: recortar intro hablada / final sin música (solo si la grilla de beats es confiable)
    conf, s_t, e_t = _song_span(o, rms, bpm, phase, med, dur)
    trim_lead = trim_tail = 0.0
    if clean and s_t is not None:
        if s_t - active_start > 3.0:
            trim_lead, active_start = s_t - active_start, s_t
        if play_end - e_t > 3.0:
            trim_tail, play_end = play_end - e_t, e_t
    k0 = max(0, int(math.ceil((active_start - t0) / P)))
    cue_k = k0 + ((off - k0) % 4)

    # volumen y balance espectral
    sel = rms > 0.3 * med
    seg_y = y[int(active_start * ASR): max(int(play_end * ASR), int(active_start * ASR) + ASR)]
    loud = loudness(seg_y, ASR)
    peak = float(np.percentile(np.abs(seg_y), 99.9)) if len(seg_y) else 1.0
    gain = 10 ** ((LOUD_TARGET - loud) / 20.0) if loud > -69 else 1.0
    gain = float(np.clip(min(gain, 2.2 / max(peak, 1e-3)), 0.3, 3.2))     # sin pasarse de agudos picos
    key, key_conf = detect_key(y, ASR, active_start, play_end)
    bp = bands[sel].sum(0) if sel.any() else bands.sum(0)
    share = bp / (bp.sum() + 1e-12)
    eq = [float(np.clip((t / max(s_, 1e-4)) ** 0.25, 0.7, 1.4)) for t, s_ in zip(prof["target"], share)]

    inf = Info()
    inf.dur, inf.bpm, inf.t0, inf.period = dur, bpm, t0, P
    inf.cue_k, inf.cue = cue_k, t0 + cue_k * P
    inf.active_start, inf.play_end = active_start, play_end
    inf.gain, inf.eq = gain, eq
    inf.loud, inf.key, inf.key_conf = loud, key, key_conf
    inf.energy = float(flux.mean())
    inf.conf, inf.trim_lead, inf.trim_tail = conf, trim_lead, trim_tail
    # huella: energía por 16 bandas cada ~0.5 s, solo del tramo "canción", normalizada
    wf = max(1, int(0.5 * FPS))
    dt = wf * HOP / ASR
    pooled = np.log(fpb + 1e-3)[: (nfr // wf) * wf].reshape(-1, wf, 16).mean(1)
    seg = pooled[int(active_start / dt): max(int(play_end / dt), int(active_start / dt) + 1)]
    if len(seg) >= 8:
        seg = (seg - seg.mean(0)) / (seg.std(0) + 1e-6)
    inf.fp, inf.fp_dt = seg.astype(np.float32), dt
    return inf



# ---------------------------------------------------------------------------
# Playlists de YouTube
# ---------------------------------------------------------------------------
def playlist_kind(url):
    """'playlist' = link de playlist pura, 'video_in_list' = video que viene dentro de una playlist, None = video suelto."""
    try:
        u = urlparse(url.strip())
        q = parse_qs(u.query)
    except Exception:
        return None
    if "list" not in q:
        return None
    if u.path.rstrip("/").endswith("/playlist"):
        return "playlist"
    return "video_in_list"


def expand_playlist(url, limit=300):
    """Devuelve (titulo_playlist, [(url_video, titulo), ...]) sin descargar nada."""
    import yt_dlp
    q = parse_qs(urlparse(url.strip()).query)
    pl_url = "https://www.youtube.com/playlist?list=" + q["list"][0]
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist",
            "skip_download": True, "ignoreerrors": True, "playlistend": limit}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(pl_url, download=False) or {}
    items = []
    for e in info.get("entries") or []:
        if not e:
            continue
        title = e.get("title") or ""
        if title in ("[Private video]", "[Deleted video]"):
            continue
        u = e.get("url") or ""
        if not u.startswith("http"):
            if not e.get("id"):
                continue
            u = "https://www.youtube.com/watch?v=" + e["id"]
        items.append((u, title or u))
    return (info.get("title") or "Playlist"), items


# ---------------------------------------------------------------------------
# Plan de mezcla: qué técnica usa el DJ y dónde
# ---------------------------------------------------------------------------
def compat(a, b, limit):
    """¿Se pueden mezclar a tempo? Hace falta grilla confiable en los dos temas y tempos parecidos."""
    if a.conf < CONF_MIN or b.conf < CONF_MIN:
        return False
    r = min(abs(a.bpm * m / b.bpm - 1) for m in (1.0, 2.0, 0.5))
    return r <= limit


def choose_move(a, b, prof, last):
    ok = compat(a, b, prof["limit"])
    opts = [(m, w) for m, w in prof["moves"].items() if ok or not MOVES[m]["sync"]]
    if not ok and not any(m == "free_blend" for m, _ in opts):
        opts.append(("free_blend", 6))          # tempos distintos: mezcla larga y suave, sin forzar beats
    if last and len(opts) > 1:
        opts = [(m, w) for m, w in opts if m != last] or opts
    names, weights = zip(*opts)
    return random.choices(names, weights)[0]


def smooth(p, a, b):
    x = np.clip((p - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def curves(move, p):
    """Ganancias por banda (graves, medios, agudos) de (saliente, entrante) en una mezcla solapada.
    Los graves nunca suenan juntos (se intercambian en el cambio de frase); medios y agudos conviven en el tramo
    central y se compensa el nivel para que la suma no suba."""
    if move in ("bass_swap", "filter_blend", "quick_swap", "lp_open"):   # el nuevo entra sin graves y se los queda de golpe
        lb = smooth(p, 0.485, 0.515)
    elif move == "slow_fade":                   # intercambio de graves muy gradual
        lb = smooth(p, 0.34, 0.66)
    else:                                       # eq_blend / free_blend: intercambio de graves gradual
        lb = smooth(p, 0.44, 0.56)
    if move == "slow_fade":
        mi_in, hi_in = smooth(p, 0.02, 0.52), smooth(p, 0.0, 0.40)
        mi_out, hi_out = 1 - smooth(p, 0.48, 1.0), 1 - smooth(p, 0.40, 0.94)
    else:
        mi_in, hi_in = smooth(p, 0.04, 0.40), smooth(p, 0.0, 0.30)
        mi_out, hi_out = 1 - smooth(p, 0.60, 0.98), 1 - smooth(p, 0.52, 0.92)
    comp = (1.0 + np.minimum(mi_in, mi_out)) ** -0.6
    return (((1 - lb) * comp, mi_out * comp, hi_out * comp),
            (lb * comp, mi_in * comp, hi_in * comp))


class Plan:
    pass


def plan_mix(a, b, prof, from_sec, last_move=None):
    """Decide la técnica y en qué momento de A empieza (alineado a frase si la grilla es confiable)."""
    P = a.period
    move = choose_move(a, b, prof, last_move)
    spec = MOVES[move]
    beats = prof["beats"] if spec["sync"] else 0
    if beats and spec.get("scale", 1) != 1:
        beats = max(8, int(beats * spec["scale"]) // 4 * 4)
    clash = prof.get("harm") and key_cost(getattr(a, "key", None), getattr(b, "key", None),
                                          getattr(a, "key_conf", 0), getattr(b, "key_conf", 0)) >= 0.7
    if clash and beats > 8:                      # tonalidades que chocan: se las deja convivir menos tiempo
        beats = max(8, beats // 2)
    secs = prof["secs"] if move == "free_blend" else 0.0
    pre = spec["pre"]
    short = min(a.play_end - a.active_start, b.play_end - b.active_start)
    while beats > 8 and beats * P > 0.4 * short:        # temas cortos: mezcla proporcionalmente más corta
        beats //= 2
    secs = min(secs, max(4.0, 0.4 * short))

    def need(beats, secs, pre, ov):
        return (beats * P if beats else secs) + 0.5 if ov else (pre + 1) * P + 0.5

    earliest = from_sec + pre * P
    latest = a.play_end - need(beats, secs, pre, spec["ov"])
    if latest < earliest:                       # tema corto o plan tardío: mezcla libre con lo que quede
        move, pre, beats = "free_blend", 0, 0
        earliest = from_sec
        secs = max(1.5, min(prof["secs"], a.play_end - earliest - 1.0))
        latest = a.play_end - (secs + 0.5)
    target = max(min(latest, a.cue + prof["max_play"]), earliest)
    if a.conf >= CONF_MIN:                      # con grilla confiable, arrancar en un cambio de frase (16 beats)
        def snap(t, grid, up):
            k = (t - a.t0) / P
            kk = math.ceil(k) if up else math.floor(k)
            r = (kk - a.cue_k) % grid
            return kk + ((grid - r) % grid if up else -r)
        kk = snap(target, 16, False)
        if a.t0 + kk * P < earliest:
            kk = snap(earliest, 4, True)
        mix_t = a.t0 + kk * P
    else:
        mix_t = target
    while beats > 4 and mix_t + beats * P > a.play_end - 0.5:
        beats -= 4
    pl = Plan()
    pl.move, pl.pre, pl.beats, pl.secs = move, pre, beats, secs
    pl.mix_src = mix_t * SR
    pl.cue_src = b.cue * SR
    pl.limit = prof["limit"]
    return pl


# ---------------------------------------------------------------------------
# Filtros y efectos
# ---------------------------------------------------------------------------
def rbj(kind, fc, q):
    fc = float(np.clip(fc, 20, SR * 0.45))
    w0 = 2 * math.pi * fc / SR
    cw, al = math.cos(w0), math.sin(w0) / (2 * q)
    if kind == "hp":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
    else:
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
    a0 = 1 + al
    return np.array([[b[0] / a0, b[1] / a0, b[2] / a0, 1.0, -2 * cw / a0, (1 - al) / a0]])


def make_boom():
    t = np.arange(int(0.9 * SR)) / SR
    sub = np.sin(2 * math.pi * (46 + 70 * np.exp(-t * 16)) * t) * np.exp(-t * 4.5) * 0.85
    nz = np.random.default_rng(7).standard_normal(len(t)) * np.exp(-t * 20) * 0.22
    b = (sub + nz).astype(np.float32)
    return np.stack([b, b], 1)


BOOM = make_boom()


MASTER_BANDS = (("ls", 80, "60 Hz"), ("pk", 250, "250 Hz"), ("pk", 1000, "1 kHz"), ("pk", 4000, "4 kHz"), ("hs", 10000, "12 kHz"))


def rbj_eq(kind, fc, db, q=0.9):
    """Biquad de EQ (peaking / low shelf / high shelf) del cookbook de RBJ."""
    A = 10 ** (db / 40.0)
    w0 = 2 * math.pi * fc / SR
    cw, sw = math.cos(w0), math.sin(w0)
    if kind == "pk":
        al = sw / (2 * q)
        b = [1 + al * A, -2 * cw, 1 - al * A]
        a = [1 + al / A, -2 * cw, 1 - al / A]
    else:
        al = sw / math.sqrt(2)
        k = 2 * math.sqrt(A) * al
        if kind == "ls":
            b = [A * ((A + 1) - (A - 1) * cw + k), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - k)]
            a = [(A + 1) + (A - 1) * cw + k, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - k]
        else:
            b = [A * ((A + 1) + (A - 1) * cw + k), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - k)]
            a = [(A + 1) - (A - 1) * cw + k, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - k]
    return [b[0] / a[0], b[1] / a[0], b[2] / a[0], 1.0, a[1] / a[0], a[2] / a[0]]


def master_sos(gains):
    return np.array([rbj_eq(k, f, float(g)) for (k, f, _), g in zip(MASTER_BANDS, gains)])


class MasterEQ:
    """Ecualizador general del programa: se aplica a todo lo que suena, por encima de la mezcla del DJ."""

    def __init__(self):
        self.gains = [0.0] * len(MASTER_BANDS)
        self.sos = None
        self.pre = 1.0
        self.z = np.zeros((len(MASTER_BANDS), 2, 2))

    def set_gains(self, gains):
        g = [float(np.clip(v, -12, 12)) for v in gains][:len(MASTER_BANDS)]
        g += [0.0] * (len(MASTER_BANDS) - len(g))
        self.gains = g
        if all(abs(v) < 0.05 for v in g):
            self.sos, self.pre = None, 1.0
        else:                                    # compensa la mitad de la subida más grande para no saturar
            self.pre = 10 ** (-max(0.0, max(g)) * 0.5 / 20)
            self.sos = master_sos(g)

    def process(self, x):
        sos = self.sos
        if sos is None:
            self.z[:] = 0
            return x
        y, self.z = signal.sosfilt(sos, x, axis=0, zi=self.z)
        return (y * self.pre).astype(np.float32)


class Echo:
    """Delay con realimentación oscura, como el echo de una mesa."""

    def __init__(self):
        self.L = SR * 3
        self.buf = np.zeros((self.L, 2), np.float32)
        self.sos = signal.butter(1, 3200, "lowpass", fs=SR, output="sos")
        self.z = np.zeros((1, 2, 2))
        self.w, self.d, self.fb = 0, SR // 2, 0.58
        self.active, self.quiet = False, 0

    def arm(self, delay):
        self.buf[:] = 0
        self.z[:] = 0
        self.w, self.d, self.active, self.quiet = 0, int(max(2048, min(delay, self.L - 2048))), True, 0

    def process(self, x):
        n = len(x)
        idx = (self.w + np.arange(n)) % self.L
        wet = self.buf[(idx - self.d) % self.L]
        fbs, self.z = signal.sosfilt(self.sos, wet, axis=0, zi=self.z)
        self.buf[idx] = x + fbs.astype(np.float32) * self.fb
        self.w = (self.w + n) % self.L
        return wet


# ---------------------------------------------------------------------------
# Motor de audio en tiempo real
# ---------------------------------------------------------------------------
# Crossover de 24 dB/oct (Linkwitz-Riley): las bandas se suman exactamente al original y cada una queda bien separada
SOS_LO = np.vstack([signal.butter(2, 200, "lowpass", fs=SR, output="sos")] * 2)
SOS_LP2 = np.vstack([signal.butter(2, 2500, "lowpass", fs=SR, output="sos")] * 2)


class TrackData:
    def __init__(self, entry, info, audio):
        self.entry, self.info, self.audio = entry, info, audio


class Deck:
    def __init__(self, td, side=0):
        self.t = td
        self.side = side
        self.pos = 0.0
        self.rate = 1.0
        self.zl = np.zeros((SOS_LO.shape[0], 2, 2))
        self.zh = np.zeros((SOS_LP2.shape[0], 2, 2))

    def read(self, n, rates=None, loop=None):
        a = self.t.audio
        N = len(a)
        if rates is None:
            idx = self.pos + np.arange(n) * self.rate
            self.pos += n * self.rate
        else:
            cs = np.cumsum(rates)
            idx = self.pos + cs - rates
            self.pos += float(cs[-1])
        env = None
        if loop is not None:                 # roll: repite un tramo cada vez más corto
            ls, P = loop
            rel = idx - ls
            m = rel >= 0
            if m.any():
                L = np.where(rel < 2 * P, P, np.where(rel < 3 * P, P / 2, P / 4))
                ph = np.mod(rel, L)
                idx = np.where(m, ls + ph, idx)
                env = np.where(m, np.minimum(1.0, np.minimum(ph, L - ph) / 48.0), 1.0).astype(np.float32)[:, None]
        i0 = np.floor(idx).astype(np.int64)
        fr = (idx - i0).astype(np.float32)[:, None]
        valid = (i0 >= 0) & (i0 < N - 1)
        i0c = np.clip(i0, 0, N - 2)
        out = a[i0c] * (1 - fr) + a[i0c + 1] * fr
        out[~valid] = 0
        if env is not None:
            out = out * env
        info = self.t.info                   # solo suena la parte "canción": con micro-fundido de entrada y salida
        s_src, e_src = info.active_start * SR, info.play_end * SR
        g = np.minimum(np.clip((idx - s_src) / (0.02 * SR), 0, 1), np.clip((e_src - idx) / (1.5 * SR), 0, 1))
        return out * g.astype(np.float32)[:, None]

    def bands(self, x):
        lo, self.zl = signal.sosfilt(SOS_LO, x, axis=0, zi=self.zl)
        lp2, self.zh = signal.sosfilt(SOS_LP2, x, axis=0, zi=self.zh)
        g = self.t.info.gain if NORM["on"] else 1.0
        e = self.t.info.eq
        return lo * (g * e[0]), (lp2 - lo) * (g * e[1]), (x - lp2) * (g * e[2])


class Transition:
    pass


def soft_limit(x):
    ax = np.abs(x)
    over = ax > 0.7
    if over.any():
        x = np.where(over, np.sign(x) * (0.7 + 0.3 * np.tanh((ax - 0.7) / 0.3)), x)
    return x


def brake_curve(move, tb, d):
    """Velocidad relativa del plato saliente (1 = normal) según el tiempo tb desde que arranca el efecto."""
    u = np.clip(tb / max(d, 1e-6), 0, 1)
    if move == "brake":
        return (1 - u) ** 1.4
    u0 = 0.18
    first = 1 - 4.5 * smooth(u, 0.0, u0)
    second = -3.5 * np.clip(1 - (u - u0) / (1 - u0), 0, 1) ** 2
    return np.where(u < u0, first, second)


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.cur = None
        self.nxt = None
        self.plan = None
        self.trans = None
        self.running = False
        self.volume = 0.9
        self.paused = False
        self.pg = 1.0               # ganancia de pausa (micro-fundido al pausar / reanudar)
        self.fx_on = False          # riser e impacto: apagados por defecto (suenan forzados)
        self.echo = Echo()
        self.meq = MasterEQ()
        self.fx_buf = None
        self.last_move = None
        self.rng = np.random.default_rng()
        self.rec = None             # Recorder activo (graba la mezcla final)
        self.tele = dict(move="", move_t=0.0, ga=(1, 1, 1), gb=(0, 0, 0), la=(0.0, 0.0), lb=(0.0, 0.0),
                         sync=False, fx="", xf=0.0, ra=1.0, rb=1.0)

    # -- control
    def start(self, td):
        with self.lock:
            d = Deck(td, 0)
            d.pos = td.info.active_start * SR
            self.cur, self.nxt, self.plan, self.trans = d, None, None, None
            self.running = True

    def queue_next(self, td, prof):
        with self.lock:
            if self.cur is None or self.trans is not None:
                return False
            self.plan = plan_mix(self.cur.t.info, td.info, prof, self.cur.pos / SR + 1.5, self.last_move)
            self.nxt = Deck(td, 1 - self.cur.side)
            return True

    def skip(self):
        """'Mezclar ya': el DJ entra en el próximo compás con la técnica que mejor encaje."""
        with self.lock:
            if self.cur is None or self.nxt is None or self.trans is not None:
                return
            a, b = self.cur.t.info, self.nxt.t.info
            P = a.period
            ok = compat(a, b, self.plan.limit)
            self.plan.move = "bass_swap" if ok else "free_blend"
            self.plan.pre = 0
            self.plan.beats = 8 if ok else 0
            self.plan.secs = 0.0 if ok else 4.0
            k = math.ceil((self.cur.pos / SR + 0.4 - a.t0) / P)
            if a.conf >= CONF_MIN:
                k += (a.cue_k - k) % 4
            self.plan.mix_src = (a.t0 + k * P) * SR

    def reset(self):
        with self.lock:
            self.running = False
            self.paused, self.pg = False, 1.0
            self.cur = self.nxt = self.plan = self.trans = None
            self.fx_buf = None
            self.echo.active = False

    # -- inicio de una transición
    def _begin(self):
        A, B, pl = self.cur, self.nxt, self.plan
        rem = (pl.mix_src - A.pos) / A.rate
        a_eff = A.t.info.bpm * A.rate
        best = None
        for m in (1.0, 2.0, 0.5):
            r = a_eff * m / B.t.info.bpm
            if best is None or abs(r - 1) < abs(best - 1):
                best = r
        ok = abs(best - 1) <= pl.limit and A.t.info.conf >= CONF_MIN and B.t.info.conf >= CONF_MIN
        move, pre, secs = pl.move, pl.pre, pl.secs
        if MOVES[move]["sync"] and not ok:      # los tempos ya no calzan: mezcla libre en vez de forzar beats
            move, pre, secs = "free_blend", 0, max(pl.secs, 12.0)
        spec = MOVES[move]
        B.rate = best if (ok and move != "free_blend") else 1.0
        Pw = 60.0 / a_eff * SR                  # muestras por beat (tiempo real)
        T = Transition()
        T.move, T.sync, T.ov, T.Pw = move, spec["sync"], spec["ov"], Pw
        T.pre_n = int(pre * Pw)
        if T.ov:                                 # nunca pasarse del final del tema saliente
            room = (A.t.info.play_end * SR - pl.mix_src) / A.rate - 0.3 * SR
            total = pl.beats * Pw if spec["sync"] else secs * SR
            T.total = int(max(0.5 * SR, min(total, room)))
            T.end = T.total
        else:
            T.total = 0
            T.end = int(0.15 * Pw) if move == "echo_out" else 256
        T.tf = -int(round(rem))
        B.pos = pl.cue_src + T.tf * B.rate
        T.Psrc = A.t.info.period * SR
        T.ls = pl.mix_src - pre * T.Psrc
        T.hz = np.zeros((1, 2, 2))
        T.nz = np.zeros((1, 2, 2))
        T.lz = np.zeros((1, 2, 2))
        T.bz = np.zeros((1, 2, 2))
        T.matched = ok and spec["sync"]
        if move == "echo_out":
            self.echo.arm(0.75 * Pw)
        self.last_move = move
        self.trans = T
        self.tele["move"] = MOVES[move]["nombre"]
        self.tele["move_t"] = time.time()

    # -- render (llamado desde el callback de audio)
    def render(self, n):
        out = np.zeros((n, 2), np.float32)
        with self.lock:
            A = self.cur
            if A is None or not self.running:
                return out
            if self.paused and self.pg <= 0.0:
                return out                       # en pausa: nada avanza, se retoma exactamente acá
            end_src = A.t.info.play_end * SR
            if self.trans is None and self.nxt is not None and self.plan is not None:
                remain = (end_src - A.pos) / A.rate / SR
                pl = self.plan
                if remain < 1.2:                 # último recurso anti-silencio: el tema se acaba, entra el siguiente ya
                    pl.move, pl.pre, pl.beats, pl.secs = "free_blend", 0, 0, max(0.6, remain - 0.2)
                    pl.mix_src = A.pos
                    self._begin()
                else:
                    pre_wall = pl.pre * A.t.info.period * SR / A.rate
                    if (pl.mix_src - A.pos) / A.rate <= pre_wall + n:
                        self._begin()
            T = self.trans
            send = None
            boom_at = None
            fx = ""
            if T is None:
                lo, mi, hi = A.bands(A.read(n))
                out = lo + mi + hi
                step = 0.01 * n / SR     # el tempo vuelve suavemente a su velocidad original
                A.rate += float(np.clip(1.0 - A.rate, -step, step))
                if A.pos >= end_src:
                    self.cur = None
                tele = dict(ga=(1, 1, 1), gb=(0, 0, 0), la=tuple(float(v) for v in np.abs(out).max(axis=0)), lb=(0.0, 0.0), xf=0.0,
                            sync=False)
            else:
                B = self.nxt
                mv = T.move
                f = T.tf + np.arange(n)
                if mv in ("brake", "backspin"):
                    tb = (f + T.pre_n) / SR
                    r = brake_curve(mv, tb, T.pre_n / SR)
                    sa = A.read(n, rates=A.rate * r)
                elif mv == "roll_drop":
                    sa = A.read(n, loop=(T.ls, T.Psrc))
                else:
                    sa = A.read(n)
                la, ma, ha = A.bands(sa)
                lb, mb, hb = B.bands(B.read(n))
                if T.ov:
                    p = np.clip(f / max(T.total, 1), 0, 1)
                    ga, gb = curves(mv, p)
                    sumA = la * ga[0][:, None] + ma * ga[1][:, None] + ha * ga[2][:, None]
                    sumB = lb * gb[0][:, None] + mb * gb[1][:, None] + hb * gb[2][:, None]
                    k = n - 1
                    dga = (float(ga[0][k]), float(ga[1][k]), float(ga[2][k]))
                    dgb = (float(gb[0][k]), float(gb[1][k]), float(gb[2][k]))
                    xf = float(gb[1][k] / (ga[1][k] + gb[1][k] + 1e-9))
                    if mv in ("filter_blend", "lp_open"):     # el saliente se va "apagando" con un filtro y el nuevo se abre
                        pm = float(p[n // 2])
                        if mv == "filter_blend":
                            fcA = 20.0 * (2500.0 / 20.0) ** float(smooth(pm, 0.30, 0.95))
                            sumA, T.hz = signal.sosfilt(rbj("hp", fcA, 1.0), sumA, axis=0, zi=T.hz)
                        fcB = 300.0 * (18000.0 / 300.0) ** float(smooth(pm, 0.0, 0.55 if mv == "filter_blend" else 0.8))
                        sumB, T.bz = signal.sosfilt(rbj("lp", fcB, 0.8), sumB, axis=0, zi=T.bz)
                        sumA, sumB = sumA.astype(np.float32), sumB.astype(np.float32)
                        fx = "FILTRO"
                else:
                    sumA = la + ma + ha
                    prog = float(np.clip((f[n // 2] + T.pre_n) / max(T.pre_n, 1), 0, 1))
                    dga = (1.0, 1.0, 1.0)
                    gateA = np.clip(1 - f / (0.004 * SR), 0, 1)
                    gateB = np.clip((f + 1) / (0.0015 * SR), 0, 1)
                    if mv in ("filter_drop", "roll_drop"):
                        top = 4000.0 if mv == "filter_drop" else 1500.0
                        fc = 40.0 * (top / 40.0) ** prog
                        sumA, T.hz = signal.sosfilt(rbj("hp", fc, 1.8), sumA, axis=0, zi=T.hz)
                        sumA = sumA.astype(np.float32)
                        dga = (max(0.0, 1.0 - prog), 1.0, 1.0)
                        fx = "FILTRO"
                        if self.fx_on:                      # riser de ruido
                            amp = (0.18 * prog ** 2) * (f < 0)
                            noise = (self.rng.standard_normal((n, 2)) * amp[:, None]).astype(np.float32)
                            noise, T.nz = signal.sosfilt(rbj("hp", 800 + 8000 * prog, 0.8), noise, axis=0, zi=T.nz)
                            sumA = sumA + noise.astype(np.float32)
                    elif mv == "echo_out":
                        # el saliente se apaga en ~1 beat mientras su eco sigue sonando; el nuevo entra suave
                        lvl = smooth(np.clip((f + T.pre_n) / max(T.pre_n, 1), 0, 1), 0.1, 0.5) * (f < 0)
                        send = (sumA * lvl[:, None]).astype(np.float32)
                        ff = f.astype(np.float64)
                        gateA = 1.0 - smooth(ff, -1.25 * T.Pw, 0.0)
                        gateB = smooth(ff, 0.0, 0.12 * T.Pw)
                        dga = (float(gateA[-1]),) * 3
                        fx = "ECHO"
                    elif mv in ("brake", "backspin"):
                        rr = float(np.clip(r[n // 2], 0, 1))
                        if mv == "brake":
                            sumA, T.lz = signal.sosfilt(rbj("lp", 250 + 9000 * rr ** 2, 0.8), sumA, axis=0, zi=T.lz)
                            sumA = sumA.astype(np.float32)
                            sumA = sumA * np.clip(r * 6, 0, 1)[:, None]
                            dga = (1.0, rr, rr)
                        else:
                            u = np.clip((f + T.pre_n) / max(T.pre_n, 1), 0, 1)
                            sumA = sumA * np.clip(1 - (u - 0.55) / 0.40, 0, 1)[:, None]
                        fx = "PLATO"
                    if mv == "roll_drop" and prog > 0:
                        fx = "ROLL"
                    sumA = sumA * gateA[:, None]
                    sumB = (lb + mb + hb) * gateB[:, None]
                    gB = float(gateB[-1])
                    xf = gB
                    dgb = (gB, gB, gB)
                    if f[0] >= 0:
                        dga = (0.0, 0.0, 0.0)
                    if T.tf <= 0 < T.tf + n and mv in ("filter_drop", "roll_drop", "backspin") and self.fx_on:
                        boom_at = -T.tf
                out = (sumA + sumB).astype(np.float32)
                tele = dict(ga=dga, gb=dgb, la=tuple(float(v) for v in np.abs(sumA).max(axis=0)),
                            lb=tuple(float(v) for v in np.abs(sumB).max(axis=0)),
                            xf=xf, sync=T.matched, ra=float(A.rate), rb=float(B.rate))
                T.tf += n
                if T.tf >= T.end:
                    self.cur, self.nxt, self.plan, self.trans = B, None, None, None
            # eco que sigue sonando aunque el tema saliente ya se apagó
            e = self.echo
            if e.active:
                wet = e.process(send if send is not None else np.zeros((n, 2), np.float32))
                out = out + wet * 1.0
                pk = float(np.abs(wet).max())
                e.quiet = e.quiet + n if (send is None and pk < 2e-3) else 0
                if e.quiet > SR:
                    e.active = False
                if pk > 0.01 and self.trans is None:
                    fx = "ECO"
            # impacto en el drop (solo con "Efectos de DJ" activado)
            off = 0
            if boom_at is not None:
                self.fx_buf, off = BOOM, int(boom_at)
            if self.fx_buf is not None:
                m = min(n - off, len(self.fx_buf))
                out[off:off + m] += self.fx_buf[:m]
                self.fx_buf = self.fx_buf[m:] if m < len(self.fx_buf) else None
            tele["fx"] = fx
            tele["move"] = self.tele.get("move", "")
            tele["move_t"] = self.tele.get("move_t", 0.0)
            tele.setdefault("ra", float(self.cur.rate) if self.cur else 1.0)
            tele.setdefault("rb", 1.0)
            self.tele = tele
        tgt = 0.0 if self.paused else 1.0
        step = n / (0.08 * SR)
        pg1 = min(tgt, self.pg + step) if tgt > self.pg else max(tgt, self.pg - step)
        if pg1 != 1.0 or self.pg != 1.0:
            out = out * np.linspace(self.pg, pg1, n, dtype=np.float32)[:, None]
        self.pg = pg1
        out = self.meq.process(out)
        res = soft_limit(out * self.volume).astype(np.float32)
        rec = self.rec
        if rec is not None:
            rec.feed(res)
        return res


class Recorder:
    """Graba lo que suena (la mezcla final) a un mp3 mientras el set avanza. Escribe en un hilo aparte,
    así el audio nunca espera al disco. Al terminar deja también una lista de temas con su minuto."""

    def __init__(self):
        self.proc = None
        self.q = None
        self.th = None
        self.frames = 0
        self.dropped = 0
        self.path = None
        self.tracks = []
        self.failed = False
        self.t_start = 0.0

    @property
    def active(self):
        return self.proc is not None

    @property
    def seconds(self):
        return self.frames / float(SR)

    def start(self, folder):
        if self.active:
            return self.path
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H.%M")
        self.path = unique_path(folder, "Set Mezclon %s" % stamp, ".mp3")
        cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
               "-c:a", "libmp3lame", "-b:a", "192k", "-id3v2_version", "3",
               "-metadata", "title=Set Mezclon %s" % stamp, self.path]
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        self.q = queue.Queue(maxsize=600)                    # unos 14 s de margen si el disco se atrasa
        self.frames, self.dropped, self.tracks, self.failed = 0, 0, [], False
        self.th = threading.Thread(target=self._writer, args=(self.proc, self.q), daemon=True)
        self.th.start()
        return self.path

    def _writer(self, proc, q):
        while True:
            b = q.get()
            if b is None:
                break
            try:
                proc.stdin.write(b)
            except Exception:
                self.failed = True
                break

    def feed(self, block):
        if self.proc is None:
            return
        try:
            self.q.put_nowait(np.ascontiguousarray(block, dtype="<f4").tobytes())
            self.frames += len(block)
        except queue.Full:
            self.dropped += 1

    def add_track(self, title):
        if self.active:
            self.tracks.append((self.seconds, title))

    def stop(self):
        """Cierra el mp3 y escribe la lista de temas. Devuelve la ruta (o None si no se grabó nada)."""
        proc, q, th, path = self.proc, self.q, self.th, self.path
        if proc is None:
            return None
        self.proc = None
        try:
            q.put(None, timeout=5)
            th.join(timeout=60)
            proc.stdin.close()
            proc.wait(timeout=60)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        if self.frames < SR:                                  # menos de un segundo: no vale la pena guardarlo
            try:
                os.remove(path)
            except OSError:
                pass
            return None
        try:
            with open(os.path.splitext(path)[0] + " - temas.txt", "w", encoding="utf8") as f:
                for t, name in self.tracks:
                    f.write("%s  %s\n" % (("%d:%02d:%02d" % (t // 3600, t % 3600 // 60, t % 60)), name))
        except OSError:
            pass
        return path


class Output:
    def __init__(self, engine):
        self.engine = engine
        self.stream = None

    def start(self):
        if self.stream is not None:
            return
        import sounddevice as sd
        self.stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32",
                                      blocksize=1024, latency="high", callback=self._cb)
        self.stream.start()

    def stop(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

    def _cb(self, outdata, frames, t, status):
        outdata[:] = self.engine.render(frames)


# ---------------------------------------------------------------------------
# Canciones repetidas
# ---------------------------------------------------------------------------
_NOISE = re.compile(r"\b(official|oficial|video|videoclip|clip|audio|lyrics?|letra|hd|hq|4k|1080p|visuali[sz]er|"
                    r"music|musica|remaster(?:ed)?|ft|feat|featuring)\b")


def norm_title(t):
    """Título "limpio" para comparar: sin tildes, sin (Official Video), [HD], números de pista, etc."""
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"^\s*\d{1,3}\s*[-_.)]\s*", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    t = _NOISE.sub(" ", t)
    return " ".join(t.split())


def youtube_id(url):
    try:
        u = urlparse(url.strip())
    except Exception:
        return None
    host = (u.netloc or "").lower()
    if "youtu" not in host:
        return None
    v = parse_qs(u.query).get("v")
    cand = v[0] if v else None
    if not cand:
        parts = [p for p in u.path.split("/") if p]
        if "youtu.be" in host and parts:
            cand = parts[0]
        elif len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            cand = parts[1]
    return cand if cand and re.fullmatch(r"[A-Za-z0-9_-]{11}", cand) else None


def fp_similarity(a, b):
    """Correlación máxima (≈ Pearson) entre dos huellas permitiendo desfase (intros distintas). Devuelve (score, solape en filas)."""
    na, nb = len(a), len(b)
    if min(na, nb) < 40:
        return 0.0, 0
    n = 1 << (na + nb).bit_length()
    cc = np.fft.irfft(np.fft.rfft(a, n, axis=0) * np.conj(np.fft.rfft(b, n, axis=0)), n, axis=0).sum(1)
    lags = np.arange(-(nb - 1), na)
    overlap = np.where(lags >= 0, np.minimum(na - lags, nb), np.minimum(na, nb + lags))
    score = cc[lags % n] / (np.maximum(overlap, 1) * a.shape[1])
    ok = overlap >= max(40, 0.6 * min(na, nb))
    if not ok.any():
        return 0.0, 0
    k = int(np.argmax(np.where(ok, score, -1)))
    return float(score[k]), int(overlap[k])


def same_audio(a, b, thr=0.6):
    """¿Es el mismo tema (otra subida o reencode)? Mismo tempo, duración parecida y contorno de energía casi idéntico."""
    if not hasattr(a, "fp") or not hasattr(b, "fp"):
        return False
    if min(abs(a.bpm * m / b.bpm - 1) for m in (1.0, 2.0, 0.5)) > 0.02:
        return False
    la, lb = a.play_end - a.active_start, b.play_end - b.active_start
    if abs(la - lb) > 0.2 * max(la, lb):
        return False
    sc, _ = fp_similarity(a.fp, b.fp)
    return sc >= thr


# ---------------------------------------------------------------------------
# Lista de reproducción y "cerebro" del DJ
# ---------------------------------------------------------------------------
class Entry:
    _n = 0

    def __init__(self, src, title, hint=None, is_url=False):
        Entry._n += 1
        self.id = str(Entry._n)
        self.src, self.title, self.hint, self.is_url = src, title, hint, is_url
        self.path = None if is_url else src
        self.status = "en cola"
        self.info = None
        self.played = False
        self.genre = "general"
        self.vid = None          # id de YouTube (para SponsorBlock)
        self.cuts = None         # tramos no musicales de YouTube (None = sin consultar, False = no hay)
        self.cuts_used = None
        self.order = Entry._n
        self.guest = False       # lo pidió un invitado
        self.who = ""            # nombre de quien lo pidió
        self.dur_hint = 0        # duración que mostró YouTube (para estimar cuándo suena)
        self.fav = False         # favorito: tiene ventaja para sonar antes
        self.muted = False       # silenciado: no suena en esta sesión
        self.ggenre = None       # género que se le adivinó al pedido (solo para dar prioridad)
        self.removed = False
        self._keys = None

    def keys(self):
        """Identificadores para reconocer la misma canción: id de YouTube, ruta del archivo y título limpio."""
        if self._keys is None:
            ks = set()
            if self.is_url:
                i = youtube_id(self.src)
                if i:
                    ks.add("yt:" + i)
            elif self.path:
                ks.add("f:" + os.path.normcase(os.path.realpath(self.path)))
            if self.vid:
                ks.add("yt:" + self.vid)
            t = norm_title(self.title) if not str(self.title).startswith("http") else ""
            if len(t) >= 4:
                ks.add("t:" + t)
            self._keys = ks
        return self._keys


class DJ:
    def __init__(self):
        self.entries = []
        self.engine = Engine()
        self.output = Output(self.engine)
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.genre_sel = "auto"
        self.smart = True
        self.repeat = True
        self.clean = True
        self.paused = False
        self.playing = False
        self.now = None
        self.message = ""
        self.message_t = 0.0
        self.skip_pending = False
        self.save_quality = "light"
        self.harmonic = True
        self.rec = Recorder()
        self.rec_dir = os.path.join(os.path.expanduser("~"), "Music", "Sets")
        self.auto_rec = False
        self._rec_seen = set()
        self.guests_on = False        # pedidos de invitados (beta)
        self.lid_mode = True
        self.guest_max = dict(guests.DEFAULT_MAX_MIN)
        self.guest = None             # GuestSession de la sesión actual
        self.guest_lid = False
        self.guest_boost = 25         # % de ventaja en la elección del próximo tema para los pedidos de invitados
        self.notify_host = True       # sonido y aviso en esta compu cuando llega un pedido
        self.ntfy_on = False          # aviso al celular con ntfy (opcional)
        self.ntfy_topic = ""
        self.guest_alerts = []        # pedidos nuevos que la ventana todavía no avisó
        self.recent_starts = []       # temas con los que arrancaron las últimas sesiones (para no repetir el inicio)
        self.recent_dirty = False
        self.queue = []               # temas que el anfitrión puso en fila: suenan primero y en este orden
        self.guests_open = True       # los invitados pueden pedir (el anfitrión lo cierra desde el celular)
        self.guest_msg = ""           # mensaje que ven los invitados
        self.panic_on = False         # pausa de emergencia puesta
        self._panic_vol = None
        self.stats = new_stats()      # contador de reproducción (la ventana lo carga y lo guarda)
        self.stats_dirty = False
        self._tick = time.time()
        self._sess_secs = 0.0
        self._add_lock = threading.Lock()
        self._dup_lock = threading.Lock()
        self._stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def log(self, m):
        self.message = m
        self.message_t = time.time()

    # -- agregar material
    def _summary(self, added, skipped):
        msg = "Ninguna canción nueva" if added == 0 else ("1 canción agregada" if added == 1 else "%d canciones agregadas" % added)
        if skipped:
            names = ", ".join("«%s»" % t[:28] for t in skipped[:3])
            more = " y %d más" % (len(skipped) - 3) if len(skipped) > 3 else ""
            msg += " · %d %s (%s%s)" % (len(skipped), "repetida omitida" if len(skipped) == 1 else "repetidas omitidas",
                                      names, more)
        return msg

    def add_files(self, paths, hint=None):
        added, skipped = 0, []
        for p in paths:
            e = Entry(p, os.path.splitext(os.path.basename(p))[0], hint or guess_genre(p))
            if self._add(e):
                added += 1
            else:
                skipped.append(e.title)
        return added, skipped

    def add_folder(self, folder):
        top = guess_genre(os.path.basename(os.path.normpath(folder)))
        found = []
        for root, _, files in os.walk(folder):
            for f in sorted(files):
                if f.lower().endswith(AUDIO_EXT):
                    full = os.path.join(root, f)
                    rel = os.path.relpath(root, folder)
                    found.append((full, guess_genre(rel) or top))
        added, skipped = 0, []
        for full, h in found:
            e = Entry(full, os.path.splitext(os.path.basename(full))[0], h)
            if self._add(e):
                added += 1
            else:
                skipped.append(e.title)
        return added, skipped

    def add_url(self, url, whole=None):
        """Video suelto o playlist. whole=True/False decide qué hacer con un video que viene dentro de una playlist."""
        url = url.strip()
        kind = playlist_kind(url)
        if whole is None:
            whole = kind == "playlist"
        if kind and whole:
            threading.Thread(target=self._add_playlist, args=(url,), daemon=True).start()
        elif not self._add(Entry(url, url, guess_genre(url), is_url=True)):
            self.log("Ese video ya está en la lista, lo omito")

    def _add_playlist(self, url):
        try:
            self.log("Leyendo la playlist de YouTube...")
            title, items = expand_playlist(url)
            if not items:
                self.log("La playlist está vacía o es privada.")
                return
            g = guess_genre(title)
            added, skipped = 0, []
            for u, t in items:
                if self._add(Entry(u, t, g or guess_genre(t), is_url=True)):
                    added += 1
                else:
                    skipped.append(t)
            self.log("Playlist «%s»: %s" % (title[:40], self._summary(added, skipped)))
        except Exception as ex:
            self.log("No pude leer la playlist: %s" % ex)

    def clear(self):
        self.stop()
        self.skip_pending = False
        self.entries.clear()

    def _dup_of(self, e):
        """Otra canción de la lista que sea la misma (por id de YouTube, archivo o título), o None."""
        ks = e.keys()
        if not ks:
            return None
        for o in list(self.entries):
            if o is not e and not o.removed and ks & o.keys():
                return o
        return None

    def _add(self, e):
        """Agrega a la lista salvo que ya esté. Devuelve False si es repetida (se omite)."""
        with self._add_lock:
            if self._dup_of(e) is not None:
                return False
            self.entries.append(e)
        self.pool.submit(self._prepare, e)
        return True

    def _drop(self, e):
        e.removed = True
        try:
            self.entries.remove(e)
        except ValueError:
            pass

    def _in_use(self, e):
        eng = self.engine
        return (e is self.now or (eng.cur is not None and eng.cur.t.entry is e)
                or (eng.nxt is not None and eng.nxt.t.entry is e))

    def _audio_dup(self, e):
        for o in list(self.entries):
            if o is e or o.removed or o.info is None:
                continue
            if same_audio(e.info, o.info):
                return o
        return None

    def _resolve_dup(self, e, o):
        """Dos canciones suenan igual: queda la que se agregó primero (salvo que esté sonando)."""
        victim, keep = (e, o) if e.order > o.order else (o, e)
        if self._in_use(victim):
            victim, keep = keep, victim
            if self._in_use(victim):
                return
        self._drop(victim)
        self.log("«%s» suena igual que «%s»: la omito" % (victim.title[:32], keep.title[:32]))

    def remove_entries(self, entries):
        """Saca canciones de la lista. Si está sonando, el DJ pasa a la siguiente; si ya se está mezclando, se quita cuando termine."""
        eng = self.engine
        removed, last = 0, ""
        for e in list(entries):
            if e not in self.entries:
                continue
            with eng.lock:
                cur = eng.cur.t.entry if eng.cur is not None else None
                nxt = eng.nxt.t.entry if eng.nxt is not None else None
                if e is nxt and eng.trans is not None:
                    self.log("«%s» ya se está mezclando: eliminala cuando suene" % e.title[:40])
                    continue
                if e is nxt:
                    eng.nxt, eng.plan = None, None          # el DJ elige otra
                if e is cur and eng.trans is None:
                    if eng.nxt is not None:
                        eng.skip()
                    else:
                        self.skip_pending = True
            self._drop(e)
            removed, last = removed + 1, e.title
        if removed:
            self.log("«%s» eliminada de la lista" % last[:40] if removed == 1 else "%d canciones eliminadas de la lista" % removed)
        return removed

    def session_genre(self):
        if self.genre_sel != "auto":
            return self.genre_sel
        hints = [x.hint for x in self.entries if x.hint]
        return max(set(hints), key=hints.count) if hints else "general"

    def entry_genre(self, e):
        if self.genre_sel != "auto":
            return self.genre_sel
        return e.hint or self.session_genre()

    def set_genre(self, sel):
        self.genre_sel = sel
        self._reanalyze()

    def set_clean(self, v):
        self.clean = bool(v)
        self._reanalyze()

    def _reanalyze(self):
        for e in self.entries:
            if e.status in ("listo", "error") and e is not self.now and e.path:
                e.status = "en cola"
                self.pool.submit(self._prepare, e)

    def _prepare(self, e):
        try:
            if e.removed:
                return
            if e.is_url and not e.path:
                e.status = "descargando"
                e.path, e.title, e.vid = download_youtube(e.src)
                e._keys = None
                if e.removed:
                    return
                other = self._dup_of(e)          # ahora que se conoce el título real
                if other is not None:
                    self._drop(e)
                    self.log("«%s» ya está en la lista, la omito" % e.title[:40])
                    return
            if self.clean and e.vid and e.cuts is None:
                e.status = "revisando video"
                e.cuts = sponsorblock_cuts(e.vid) or False
            e.status = "analizando"
            e.genre = self.entry_genre(e)
            e.cuts_used = (e.cuts or None) if self.clean else None
            e.info = analyze(e.path, PROFILES[e.genre], self.clean, e.cuts_used)
            if e.removed:
                return
            with self._dup_lock:                 # mismo tema con otro nombre / otra subida
                other = self._audio_dup(e)
                if other is not None:
                    self._resolve_dup(e, other)
                    if e.removed:
                        return
            e.status = "listo"
            i = e.info
            if self.clean and (i.trim_lead > 3 or i.trim_tail > 3 or e.cuts_used):
                self.log("«%s»: limpiado (intro %s, final %s%s)" % (
                    e.title[:40], fmt(i.trim_lead), fmt(i.trim_tail), ", partes no musicales quitadas" if e.cuts_used else ""))
        except Exception as ex:
            e.status = "error"
            self.log("Error con %s: %s" % (e.title, ex))

    # -- decisiones del DJ
    def pick(self, cur_info):
        nk = self.now.keys() if self.now is not None else set()

        def fresh(e):                            # lista, no eliminada, no silenciada y distinta de la que está sonando
            return e.status == "listo" and not e.removed and not e.muted and not (nk and e.keys() & nk)

        while self.queue:                        # primero lo que el anfitrión puso en fila
            e = self.queue.pop(0)
            if (e in self.entries and not e.removed and not e.muted and e.info is not None
                    and e.status in ("listo", "tocada") and not (nk and e.keys() & nk)):
                e.status, e.played = "listo", False
                return e

        c = [e for e in self.entries if fresh(e) and not e.played]
        if not c and self.repeat:                # se terminó la lista: vuelve a empezar
            for e in self.entries:
                if e.status in ("listo", "tocada") and e is not self.now and not e.removed:
                    e.status, e.played = "listo", False
            c = [e for e in self.entries if fresh(e) and not e.played and e is not self.now]
        if not c:
            return None
        if not self.smart:
            return c[0]                          # orden de lista: tal cual
        if cur_info is None:
            return self._random_start(c)

        harm = bool(PROFILES[self.session_genre()].get("harm")) and self.harmonic

        sg = self.session_genre()

        def cost(e):
            r = min(abs(e.info.bpm * m - cur_info.bpm) / cur_info.bpm for m in (1.0, 2.0, 0.5))
            en = abs(e.info.energy - cur_info.energy) / (cur_info.energy + 1e-9)
            hc = 0.0
            if harm and PROFILES[self.entry_genre(e)].get("harm"):
                hc = 0.12 * key_cost(cur_info.key, e.info.key, cur_info.key_conf, e.info.key_conf)
            c = r + 0.1 * en + hc
            # pedidos de invitados: ventaja, pero solo si el tema se puede mezclar bien y es del género de la fiesta
            if ((e.guest or e.fav) and self.guest_boost > 0 and r <= GUEST_MAX_GAP and hc <= GUEST_MAX_KEYCOST
                    and not (e.guest and e.ggenre and sg != "general" and e.ggenre != sg)):
                c *= 1.0 - min(self.guest_boost, 90) / 100.0
            return c
        # no siempre el mejor: se sortea entre los que mejor mezclan (nunca uno que choque)
        ranked = sorted(((cost(e), e) for e in c), key=lambda t: t[0])
        top = [e for cv, e in ranked[:PICK_POOL] if cv <= ranked[0][0] + PICK_MARGIN]
        return random.choice(top)

    def _random_start(self, c):
        """Tema inicial al azar, sin repetir los de las últimas sesiones (si hay otros para elegir)."""
        recent = set(self.recent_starts)
        pool = [e for e in c if not (e.keys() & recent)] or c
        e = random.choice(pool)
        ks = sorted(e.keys())
        if ks:
            self.recent_starts = ([ks[0]] + [k for k in self.recent_starts if k != ks[0]])[:RECENT_STARTS]
            self.recent_dirty = True
        return e

    def _load(self, e):
        audio = apply_cuts(decode(e.path, SR, 2), SR, e.cuts_used)
        e.played = True
        e.status = "siguiente"
        return TrackData(e, e.info, audio)

    def _loop(self):
        while not self._stop.is_set():
            time.sleep(0.25)
            try:
                eng = self.engine
                cur = eng.cur
                ce = cur.t.entry if cur else None
                if ce is not self.now:
                    if self.now is not None:
                        self.now.status = "tocada"
                    if ce is not None:
                        ce.status = "sonando"
                        self.stats["tracks"] += 1
                        self.stats["requests"] += 1 if ce.guest else 0
                        self.stats_dirty = True
                    self.now = ce
                    self.skip_pending = False
                self._count_time(ce)
                if self.rec.active:                    # lista de temas del set: se anota cuando empieza a oírse cada uno
                    for en in (ce, eng.nxt.t.entry if (eng.trans is not None and eng.nxt is not None) else None):
                        if en is not None and en.id not in self._rec_seen:
                            self._rec_seen.add(en.id)
                            self.rec.add_track(en.title)
                if not self.playing:
                    continue
                if cur is None:
                    e = self.pick(None)
                    td = self._safe_load(e) if e else None
                    if td:
                        eng.start(td)
                        self.output.start()
                elif eng.nxt is None and eng.trans is None:
                    e = self.pick(cur.t.info)
                    td = self._safe_load(e) if e else None
                    if td and eng.queue_next(td, PROFILES[self.entry_genre(e)]) and self.skip_pending:
                        self.skip_pending = False
                        eng.skip()
            except Exception as ex:
                self.log("Error: %s" % ex)

    def _count_time(self, ce):
        """Contador de minutos: suma el tiempo que de verdad suena música (no pausa, no silencio)."""
        t = time.time()
        dt, self._tick = min(t - self._tick, 1.0), t
        if self.playing and not self.paused and ce is not None and self.engine.running and dt > 0:
            s = self.stats
            s["seconds"] += dt
            g = self.entry_genre(ce)
            s["genres"][g] = s["genres"].get(g, 0.0) + dt
            self._sess_secs += dt
            s["longest"] = max(s["longest"], self._sess_secs)
            self.stats_dirty = True

    def _safe_load(self, e):
        """Si un archivo no se puede abrir, se salta y la fiesta sigue."""
        try:
            return self._load(e)
        except Exception as ex:
            e.status, e.played = "error", True
            self.log("No pude abrir %s: %s" % (e.title, ex))
            return None

    def pause(self, v=None):
        """Pausa / reanuda en el mismo punto (no borra nada)."""
        if v is None:
            v = not self.paused
        if not self.playing or self.engine.cur is None:
            v = False
        self.paused = v
        self.engine.paused = v

    def play(self):
        if not self.playing:
            self.stats["sessions"] += 1
            self._sess_secs = 0.0
            self.stats_dirty = True
        self.playing = True
        if self.paused:
            self.pause(False)
        if self.auto_rec and not self.rec.active:
            self.start_recording()
        if self.guests_on and self.guest is None:
            self.start_guests()

    # -- pedidos de invitados (beta)
    def start_guests(self):
        """Abre una sesión nueva: servidor local, links nuevos y, si está activado, tapa cerrada sin suspender."""
        if self.guest is not None:
            return
        try:
            gs = guests.GuestSession(get_max_min=lambda: self.guest_max.get(self.session_genre(), 7),
                                     on_approve=self._guest_approved,
                                     now_playing=lambda: self.now.title if self.now is not None else "",
                                     skip=self.mix_now, get_genre=self._guest_genre,
                                     remote=Remote(self), track_state=self.track_state,
                                     is_open=lambda: self.guests_open,
                                     get_message=lambda: self.guest_msg,
                                     classify=classify_text, genre_name=genre_label, on_new=self._guest_new)
            gs.start()
        except Exception as ex:
            self.log("No pude abrir los pedidos de invitados: %s" % ex)
            return
        self.guests_open = True
        self.guest = gs
        keep_awake(True, "invitados")
        msg = "Pedidos de invitados activos"
        if self.lid_mode:
            ok, m = guests.lid_mode_on(DATA_DIR)
            self.guest_lid = ok
            msg += " · " + m
        if gs.ip is None:
            msg += " · no encontré una red local: los celulares no van a poder entrar"
        self.log(msg)

    def stop_guests(self):
        gs, self.guest = self.guest, None
        if gs is not None:
            gs.stop()
            self.log("Pedidos de invitados cerrados")
        keep_awake(False, "invitados")
        if self.guest_lid:
            guests.lid_mode_off(DATA_DIR)
            self.guest_lid = False

    def set_guests(self, on):
        self.guests_on = bool(on)
        if on and self.playing and self.guest is None:
            self.start_guests()
        elif not on:
            self.stop_guests()

    def _guest_genre(self):
        k = self.session_genre()
        return (None, "") if k == "general" else (k, PROFILES[k]["nombre"])

    def _guest_new(self, req):
        """Llegó un pedido: aviso en esta compu (la ventana lo recoge) y, si está activado, en el celular."""
        g = req.get("genre_label") or ""
        self.log("Pedido nuevo: «%s»%s" % (req["title"][:50], " (%s)" % g if g else ""))
        if self.notify_host:
            self.guest_alerts.append(req)
        if self.ntfy_on and self.ntfy_topic:
            txt = "Nuevo pedido: %s%s" % (req["title"][:80], " (%s)" % g if g else "")
            threading.Thread(target=guests.ntfy_push, args=(self.ntfy_topic, txt), daemon=True).start()

    def _guest_approved(self, req):
        e = Entry("https://www.youtube.com/watch?v=" + req["id"], req["title"], None, is_url=True)
        e.guest, e.ggenre, e.who, e.dur_hint = True, req.get("genre"), req.get("name", ""), req.get("duration") or 0
        if self._add(e):
            self.log("Invitados: agregué «%s»" % req["title"][:50])
            return e
        self.log("Invitados: «%s» ya estaba en la lista" % req["title"][:50])
        return False

    # -- control (lo usan la ventana y el celular de administrador)
    def _entry(self, eid):
        return next((e for e in self.entries if e.id == str(eid) and not e.removed), None)

    def set_volume(self, v):
        self.engine.volume = max(0.0, min(1.0, float(v)))

    def _drop_next_if_other(self, e):
        """Si el DJ ya tenía cargado otro tema como siguiente (y todavía no empezó a mezclar), lo devuelve a la lista."""
        eng = self.engine
        with eng.lock:
            n = eng.nxt.t.entry if eng.nxt is not None else None
            if n is None or n is e or eng.trans is not None:
                return
            eng.nxt, eng.plan = None, None
        n.status, n.played = "listo", False

    def queue_front(self, e):
        """«Tocar este siguiente»."""
        if e is None or e is self.now or e.info is None or e.status not in ("listo", "tocada", "siguiente"):
            return False
        e.muted = False
        self.queue = [x for x in self.queue if x is not e]
        if e.status != "siguiente":
            self.queue.insert(0, e)
            self._drop_next_if_other(e)
        return True

    def queue_move(self, e, d):
        """Sube (d=-1) o baja (d=+1) un tema en la fila. Si no estaba en la fila, subir lo pone al final de la fila;
        si baja desde el último lugar, vuelve a la elección automática."""
        if e is None or e is self.now or e.info is None or e.status not in ("listo", "tocada"):
            return False
        if e not in self.queue:
            if d < 0:
                e.muted = False
                self.queue.append(e)
                if len(self.queue) == 1:
                    self._drop_next_if_other(e)
            return d < 0
        i = self.queue.index(e)
        j = i + d
        if j >= len(self.queue):
            self.queue.remove(e)
        elif j >= 0:
            self.queue[i], self.queue[j] = self.queue[j], self.queue[i]
            if j == 0:
                self._drop_next_if_other(e)
        return True

    def toggle_fav(self, e):
        if e is not None:
            e.fav = not e.fav
            return e.fav

    def toggle_mute(self, e):
        """Silenciar: no suena en esta sesión (sigue en la lista)."""
        if e is None or e is self.now:
            return None
        e.muted = not e.muted
        if e.muted:
            self.queue = [x for x in self.queue if x is not e]
            eng = self.engine
            with eng.lock:
                n = eng.nxt.t.entry if eng.nxt is not None else None
                if n is e and eng.trans is None:
                    eng.nxt, eng.plan = None, None
                    e.status = "listo"
        return e.muted

    def skip_next(self):
        """«Saltar el próximo»: el que estaba por sonar queda para más adelante y el DJ elige otro."""
        eng = self.engine
        with eng.lock:
            n = eng.nxt.t.entry if eng.nxt is not None else None
            if n is None or eng.trans is not None:
                return False
            eng.nxt, eng.plan = None, None
        n.status = "listo"
        self.log("Salté «%s»; el DJ elige otro" % n.title[:40])
        return True

    def mix_now(self):
        eng = self.engine
        if eng.nxt is not None and eng.trans is None:
            eng.skip()
        elif eng.cur is not None and eng.trans is None:
            self.skip_pending = True

    def start_from(self, e):
        """Doble clic: arrancar desde este tema (si ya suena música, entra en la próxima mezcla)."""
        if e is None or e.info is None:
            return False
        if e is self.now:
            return True
        if not self.queue_front(e):
            return False
        if self.playing and self.engine.cur is not None:
            self.skip_pending = True
        else:
            self.play()
        return True

    def _ramp(self, a, b, secs, then=None):
        def run():
            n = max(1, int(secs / 0.05))
            for i in range(1, n + 1):
                self.engine.volume = a + (b - a) * i / n
                time.sleep(0.05)
            if then:
                then()
        threading.Thread(target=run, daemon=True).start()

    def panic_toggle(self):
        """Pausa de emergencia: baja el volumen a cero en 1,5 s y pausa; al volver, sube de a poco."""
        if not self.playing or self.engine.cur is None:
            return False
        if self.panic_on:
            vol = self._panic_vol if self._panic_vol is not None else 0.9
            self.engine.volume = 0.0
            self.pause(False)
            self.panic_on = False
            self._ramp(0.0, vol, 1.5)
        else:
            self.panic_on = True
            self._panic_vol = vol = self.engine.volume

            def done():
                self.pause(True)
                self.engine.volume = vol
            self._ramp(vol, 0.0, 1.5, done)
        return True

    def track_state(self, e):
        """Dónde está un tema de la lista, para decirle al invitado que lo pidió: (estado, minutos aproximados)."""
        if e is None or e.removed or e not in self.entries:
            return ("quitado", 0)
        eng = self.engine
        cur = eng.cur
        left = max(0.0, cur.t.info.dur - cur.pos / SR) if cur is not None else 0.0
        if e is self.now:
            return ("sonando", 0)
        nxt = eng.nxt.t.entry if eng.nxt is not None else None
        if e is nxt:
            return ("siguiente", int(round(left / 60.0)))
        if e.status == "tocada" or (e.played and e.status != "listo"):
            return ("tocada", 0)
        durs = [x.info.dur for x in self.entries if x.info is not None] or [210.0]
        avg = max(90.0, sum(durs) / len(durs) - 15.0)
        ahead = 1 if nxt is not None else 0
        if e in self.queue:
            ahead += self.queue.index(e)
        else:
            ahead += len(self.queue) + sum(1 for x in self.entries if x.guest and not x.played and x.order < e.order
                                           and x is not e and x not in self.queue and not x.removed)
        return ("en lista", int(round((left + ahead * avg) / 60.0)))

    def start_recording(self):
        try:
            path = self.rec.start(self.rec_dir)
            self._rec_seen = set()
            self.engine.rec = self.rec
            self.log("Grabando el set en %s" % path)
        except Exception as ex:
            self.log("No pude empezar a grabar: %s" % ex)

    def stop_recording(self):
        self.engine.rec = None
        path = self.rec.stop()
        if path:
            self.log("Set guardado: %s" % path)
        return path

    def save_entries(self, entries, folder):
        threading.Thread(target=self._save_worker, args=(list(entries), folder), daemon=True).start()

    def _save_worker(self, entries, folder):
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception as ex:
            self.log("No pude usar esa carpeta: %s" % ex)
            return
        ok = ya = pend = 0
        size = 0
        for i, e in enumerate(entries, 1):
            if not e.path or not os.path.exists(e.path):
                pend += 1
                continue
            base = safe_name(e.title)
            if any(os.path.exists(os.path.join(folder, base + x)) for x in AUDIO_EXT):
                ya += 1
                continue
            try:
                self.log("Guardando %d de %d: %s" % (i, len(entries), e.title[:40]))
                dst = save_track(e.path, e.title, e.cuts or None, folder, self.save_quality)
                size += os.path.getsize(dst)
                ok += 1
            except Exception as ex:
                self.log("No pude guardar %s: %s" % (e.title[:40], ex))
        extra = ""
        if ya:
            extra += " · %d ya estaban" % ya
        if pend:
            extra += " · %d todavía no se descargaron (probá de nuevo en un rato)" % pend
        self.log("Guardadas %d canciones (%s) en %s%s" % (ok, human(size), folder, extra))

    def stop(self):
        self.playing = False
        self.paused = False
        if self.rec.active:
            self.stop_recording()
        self.stop_guests()
        self.engine.reset()
        self.output.stop()
        self.queue = []
        self.panic_on = False
        for e in self.entries:
            if e.status in ("sonando", "siguiente", "tocada"):
                e.status = "listo"
            e.played = False
        self.now = None


def battery_status():
    """(porcentaje, enchufada) de la batería, o None si no hay batería o no se puede leer."""
    if os.name != "nt":
        return None
    try:
        import ctypes

        class SPS(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("sys", ctypes.c_ubyte),
                        ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]
        s = SPS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)) or s.flag == 128 or s.pct > 100:
            return None
        return int(s.pct), s.ac == 1
    except Exception:
        return None


_NET = {"ok": None, "t": 0.0, "busy": False}


def internet_ok():
    """True/False según si hay internet (se prueba en segundo plano cada 20 s); None si todavía no se sabe."""
    def probe():
        import socket
        ok = False
        for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
            try:
                socket.create_connection((host, port), timeout=2).close()
                ok = True
                break
            except Exception:
                pass
        _NET.update(ok=ok, t=time.time(), busy=False)
    if time.time() - _NET["t"] > 20 and not _NET["busy"]:
        _NET["busy"] = True
        threading.Thread(target=probe, daemon=True).start()
    return _NET["ok"]


def play_test_tone(volume=0.9):
    """Un acorde corto para probar parlantes y volumen. Devuelve None si sonó o un texto con el problema."""
    try:
        import sounddevice as sd
        t = np.arange(int(0.45 * SR)) / SR
        env = np.minimum(1.0, np.minimum(t / 0.02, (t[-1] - t) / 0.12))
        tone = lambda f: np.sin(2 * np.pi * f * t) * env
        a = np.concatenate([tone(523.25), tone(659.25), tone(783.99)]) * 0.3 * max(0.15, float(volume))
        sd.play(np.stack([a, a], axis=1).astype(np.float32), SR)
        return None
    except Exception as ex:
        return str(ex)[:100]


class Remote:
    """Lo que el celular de administrador puede ver y mandar. Todo pasa por acá y solo con estas acciones."""

    def __init__(self, dj):
        self.dj = dj

    def status(self):
        d, eng = self.dj, self.dj.engine
        cur = eng.cur
        pos = cur.pos / SR if cur is not None else 0.0
        dur = cur.t.info.dur if cur is not None else 0.0
        nxt = eng.nxt.t.entry if eng.nxt is not None else None
        b = battery_status()
        return dict(now=d.now.title if d.now is not None else "", pos=int(pos), dur=int(dur), left=int(max(0.0, dur - pos)),
                    playing=d.playing, paused=d.paused, panic=d.panic_on, volume=round(eng.volume, 2),
                    genre=d.genre_sel, genres=[["auto", "Automático"]] + [[k, PROFILES[k]["nombre"]] for k in PROFILES],
                    open=d.guests_open, message=d.guest_msg, next=nxt.title if nxt is not None else "",
                    mixing=eng.trans is not None, battery=list(b) if b else None, online=internet_ok(),
                    minutes=int(d.stats["seconds"] // 60), errors=[e.title for e in d.entries if e.status == "error"][:5])

    def queue(self):
        d = self.dj
        eng = d.engine
        nxt = eng.nxt.t.entry if eng.nxt is not None else None
        out = []

        def row(e, st):
            return dict(id=e.id, title=e.title, st=st, fav=e.fav, muted=e.muted, guest=e.guest, who=e.who,
                        genre=PROFILES[e.genre]["nombre"] if e.info else "", bpm=round(e.info.bpm) if e.info else 0)
        if d.now is not None:
            out.append(row(d.now, "sonando"))
        if nxt is not None:
            out.append(row(nxt, "siguiente"))
        for i, e in enumerate(d.queue):
            if e is not nxt and e is not d.now:
                out.append(row(e, "cola"))
        seen = {r["id"] for r in out}
        rest = [e for e in d.entries if e.id not in seen and not e.removed]
        out += [row(e, "tocada" if e.status == "tocada" else ("error" if e.status == "error" else "auto"))
                for e in rest if e.status != "en cola"]
        return out[:90]

    def act(self, name, v=None):
        d = self.dj
        try:
            if name == "pause":
                d.pause()
            elif name == "volume":
                d.set_volume(float(v))
            elif name == "mix_now":
                d.mix_now()
            elif name == "skip_next":
                return dict(ok=d.skip_next())
            elif name == "panic":
                return dict(ok=d.panic_toggle())
            elif name == "genre":
                keys = ["auto"] + list(PROFILES)
                if v not in keys:
                    return dict(ok=False)
                d.set_genre(v)
            elif name == "open":
                d.guests_open = bool(v)
            elif name == "message":
                txt = re.sub(r"[\x00-\x1f\x7f]", " ", str(v or "")).strip()[:120]
                d.guest_msg = txt
            elif name in ("next", "up", "down", "fav", "mute", "remove", "start"):
                e = d._entry(v)
                if e is None:
                    return dict(ok=False)
                if name == "next":
                    return dict(ok=d.queue_front(e))
                if name == "up":
                    return dict(ok=d.queue_move(e, -1))
                if name == "down":
                    return dict(ok=d.queue_move(e, 1))
                if name == "fav":
                    d.toggle_fav(e)
                elif name == "mute":
                    d.toggle_mute(e)
                elif name == "remove":
                    d.remove_entries([e])
                elif name == "start":
                    return dict(ok=d.start_from(e))
            else:
                return dict(ok=False)
            return dict(ok=True)
        except (TypeError, ValueError):
            return dict(ok=False)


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


def fmt(t):
    t = int(max(0, t))
    return "%d:%02d" % (t // 60, t % 60)


# ---------------------------------------------------------------------------
# Interfaz: mesa de DJ
# ---------------------------------------------------------------------------
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULTS = {"smart": True, "repeat": True, "fx": False, "clean": True,
            "save_dir": os.path.join(os.path.expanduser("~"), "Music"), "ask_dir": True, "quality": "light", "auto_update": True, "last_check": 0.0, "norm": True, "harmonic": True, "auto_rec": False,
            "guests_on": False, "lid_mode": True, "guest_max": dict(guests.DEFAULT_MAX_MIN), "eq": [0.0, 0.0, 0.0, 0.0, 0.0],
            "guest_boost": 25, "notify_host": True, "ntfy_on": False, "ntfy_topic": "", "recent_starts": [], "seen_version": "",
            "theme": "dark", "guest_msg": "", "favs": []}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf8") as f:
            data = json.load(f)
        for k in DEFAULTS:
            if k in data and type(data[k]) is type(DEFAULTS[k]):
                cfg[k] = data[k]
        if cfg["quality"] not in QUALITIES:
            cfg["quality"] = "light"
        eq = cfg["eq"]
        if len(eq) != 5 or not all(isinstance(v, (int, float)) for v in eq):
            cfg["eq"] = list(DEFAULTS["eq"])
        else:
            cfg["eq"] = [float(max(-12, min(12, v))) for v in eq]
        gm = dict(guests.DEFAULT_MAX_MIN)
        if isinstance(data.get("guest_max"), dict):
            for k in gm:
                v = data["guest_max"].get(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    gm[k] = int(max(1, min(30, v)))
        cfg["guest_max"] = gm
        cfg["guest_boost"] = int(max(0, min(90, cfg["guest_boost"])))
        if cfg["theme"] not in ("dark", "light"):
            cfg["theme"] = "dark"
        cfg["guest_msg"] = re.sub(r"[\x00-\x1f\x7f]", " ", cfg["guest_msg"])[:120]
        cfg["favs"] = [k for k in cfg["favs"] if isinstance(k, str)][:400]
        if not re.match(r"^[A-Za-z0-9_-]{8,64}$", cfg["ntfy_topic"] or ""):
            cfg["ntfy_topic"] = ""
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


BG, PANEL, TXT, DIM = "#101218", "#1a1d26", "#e9ecf2", "#6f7788"
SIDE_COLOR = ("#19e6ff", "#ff3bd4")
ACC, ACC2 = SIDE_COLOR           # los dos colores de Mezclón: cian y magenta
THEME = {"name": "dark"}
D_BG, D_PANEL, D_TXT, D_DIM = BG, PANEL, TXT, DIM       # la mesa siempre es oscura (como un equipo real)
D_ACC, D_ACC2 = D_SIDE = SIDE_COLOR
_LIGHT_MAP = {"#19e6ff": "#0891b2", "#ff3bd4": "#c0148f", "#06222a": "#ffffff", "#6ff1ff": "#22b8d6",
              "#ff8a8a": "#c62828", "#101218": "#f3f5f9", "#1a1d26": "#ffffff", "#e9ecf2": "#1b2130",
              "#15485c": "#bfe6f2", "#9aa3b5": "#59627a", "#6f7788": "#6b7385"}


def set_theme(name):
    """Tema claro: los colores de Mezclón se oscurecen un poco para que se lean sobre fondo blanco. Se aplica al abrir."""
    global BG, PANEL, TXT, DIM, SIDE_COLOR, ACC, ACC2
    THEME["name"] = name
    if name == "light":
        BG, PANEL, TXT, DIM = "#f3f5f9", "#ffffff", "#1b2130", "#6b7385"
        SIDE_COLOR = (_LIGHT_MAP["#19e6ff"], _LIGHT_MAP["#ff3bd4"])
        ACC, ACC2 = SIDE_COLOR


def T(c):
    """Color de la interfaz según el tema (en oscuro no cambia nada). Blanco y negro puros no se tocan (QR)."""
    if THEME["name"] != "light" or c in ("#ffffff", "#000000"):
        return c
    c = c.lower()
    if c in _LIGHT_MAP:
        return _LIGHT_MAP[c]
    import colorsys
    r, g, b = (int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, 1.0 - l, s)
    return "#%02x%02x%02x" % (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


def blend(c1, c2, t):
    """Mezcla dos colores #rrggbb: t=0 da c1, t=1 da c2."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


class _G:
    """Dibuja en coordenadas lógicas (900x300) escaladas al tamaño real del canvas: la mesa se adapta a cualquier pantalla."""

    def __init__(self, cv):
        self.cv, self.s, self.ox, self.oy = cv, 1.0, 0.0, 0.0

    def fit(self, w, h):
        self.s = max(0.3, min(w / 900.0, h / 300.0))
        self.ox, self.oy = (w - 900 * self.s) / 2, (h - 300 * self.s) / 2

    def _c(self, c):
        return [(self.ox if i % 2 == 0 else self.oy) + v * self.s for i, v in enumerate(c)]

    def _kw(self, kw, text=False):
        kw = dict(kw)
        if "width" in kw:
            kw["width"] = max(1, int(round(kw["width"] * self.s)))
        f = kw.get("font", ("TkDefaultFont", 9) if text else None)
        if f:
            kw["font"] = (f[0], max(6, int(round(f[1] * self.s)))) + tuple(f[2:])
        return kw

    def create_rectangle(self, *c, **kw):
        return self.cv.create_rectangle(*self._c(c), **self._kw(kw))

    def create_oval(self, *c, **kw):
        return self.cv.create_oval(*self._c(c), **self._kw(kw))

    def create_line(self, *c, **kw):
        return self.cv.create_line(*self._c(c), **self._kw(kw))

    def create_text(self, *c, **kw):
        return self.cv.create_text(*self._c(c), **self._kw(kw, True))


ICON_PNG = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAAIGNIUk0AAHomAACAhAAA+gAAAIDoAAB1MAAA6mAAADqYAAAXcJy6UTwAAAAGYktHRAD/AP8A/6C9p5MAAAAHdElNRQfqCx4AKy4Wu3NfAAAW40lEQVR42p2bWZAk13Wev3NvbrX1Miswg2UGxG5yRIIACFIiRAEBELTDEZIMOiTLZFiy3xSOkOXQi+SgQYsWnxzhsOwXh80QCTukkCgrbAdFEgQhcYMEcDFALMRGADOYBZitu6try+Xe44fMrsqsqp4ZKLurqzozK/P+//nPuefce1PYZVvbew1RKyYbp/uBjwo8CPIhhCNAD8QKwOwPACKy5GrNfUtPAVQX9iw5R5vHdecsdcA2ypugTyk8Bnxnrd06tzEcsXXx1NJ7LjRldc81iCjAOvBJkF8HjgnSnp0tNRAy+9tAViflkre8JOgZXm3s1Lnzy/O0xouOgGdB/wj4M2ADhc05IhqtWdtzGFQFkbsRPgtyPxAIMj1z9nk3q8sc6MsBvtxWB9gkYrkaGiQAFKDfRPmMinxfUN28MCPBNsCDQeSTwH9F5IOAuRR4WQJeZAe8NMFLee6VvFhQzPLrikjdDNWv1P6VEhNyI8KDopxS9KWk1dN0vD0jYHXPYQIxKPqPgf+CcGj6dZFdwEvNzFJzixrwOugFJcgiSTMal5CxjIiyfbNrLyNhJnDgFwQ5box9IUl6TMbbyOr6YURA4SMCf4xw3Tz4Jrg6GSyNB41GsHjsChS/GAtm0W62R9nFJeaOTWOGgnIC+FXgSVWwSXsF0D2C/GfgDuTvAn5elk1lIDPLyeV+diwsTYXsqGLe3RqxiOVtnmIq/64C14F+RYSxqYT1MHAf85ak8cW52Dd/k3o8kJkcp2pYLvfFXQI1MlhC8CXbsECHNG9UfuE+kIdBMAr7gU8j2Jn0a19pkH4phuf8sAF8GjErNUgjNsz8ffrFGoh5Ihbjz3xb6lzK8s8W+LTCfiNwL/D+Babmg55cTl418EuAS3PvXBCUuT3LiZjvgXZ1U1mOYe79/QL3GuAhhM68xee87cokNx/8asDr8WAKrvGSmt8vJ0IW4tHuLtlo83IVdICHAuCuRYeU3dm4QmIWfLDxtltXoGj9OgqCAoLKTi8giCiqAiiCoEtSZqTWQQigOzsa73cHzW5vsZHybmWmHvy0/QuRW0UQIwscaIVP1S92gFWXVu8tEJ2CEpGqC5wjp75/h6adr5afrw3KwmaZ9S+xNaI94D2KEHS6RFddRXz1YcL9Bwl6K0gU4bOMYrtPfu4s2ZnT5GffwY+G5VerS3RswsFoD4fifRyI1ugFHWITkvqcbTfknXSD0+k53p5cYOjGqIIRmVlWpMqXZWkRtVwF9AKQYIlSL239nRO8w0Qx7ZtuYe0jH2X17ntIrj+KXVmFMEIrn/ZeUe/waUbe32Jy/E36P3iK7OknufbMmA+3bufutds50rqK1bBLZEKMMdMuz6PkWrDlhrw5PsNTG8/z3YvP8srgBJnmmErBWrPPMheZnjP7EMja3mt0MeW9hPwrpsUYVo69n4P/6FdY+9mPEqzvBRF8UeDzonz3HtVKwmLAWrwNMGK4XZSHxlu875U+yXdH5K8Ncd7hxOPw+DIAICIYMQTGEtiAwFgUuJBv8d2Lz/Knpx7nx/1Xceox7Ei+mQlOM0TVWrFUfpojYJmfzwU474kOHOTQP/k0B3/xYcJ9+/FFgZtMKCYT1PnS8saCCIqgXvHeURSOvcAn17t8ohuxHhpUhGIro//XZzj7l2/gN3NsYLGVAhRQURxl460xxDYmCSICYzmXbfK/zvwV/+PEVzmbbmCm+pyRsDRFbhJQ6793Ivgy63tP730/w9Hf+h1W7roHVaUYjSjGYzAGEyUQhpXsPeo96hVFcCLcbg3/IoFjsUEppQ0gxgCQvbjF9p+eJH19GzXUFCAYU34n14KJz/DiaQcJrSBBRHhq4wX+w2v/k+e2XqtIWKaCWslcvdtWe+WRK5K/V9Y/8lFueuTf033vz+CzjHxrE+8cQaeHSVp473GjEcV4hEtTXJbj8pwiTblTc357LeLmyJaqmOV503sHBxOCW7r0T24wOtOnUEfmcyY+I/UZhTpCY2kHCaGETFzK2KUEJuBI5xB3rt3Gm6MznBi/vUscX8wSL0+AlJZfu+vD3PTZP6B1/VGK8Zi8v4VJWthOtyRjsI0WDoliTNLGJC1MlKBRzJ2tFv96PeFwZHCAr/pJQXDOkWYZeVEgGMK1hN6te7CnCuwFTxJEJDYiMhEiMHEZE5dixdAJ2wAM8hFGDAeSdT6wdgsvb7/JyfHZspe4zFYjYLn/4z3t99zIzf/u87RvuJFiNCIfDgh6q2BD8n4f7xy23cXElQrSCW48JpuMuS7P+O3ViGsji6vkaDEIhsIVnLtwniefeprzFy6wvrZKFEbYXoi5rsXF595huDEgp8CpJxBLK0gITcDYpaQ+o20TIhMyKEYIwr54jdt6R3l64wUuZFsIZokI5AoJULDdLu/5nd9l7Z6fo5hMyAcDgu5K6Y/9LSSKF1RAECJxi26U8JsrCXe0AvxcD6woRVHwwos/4Xd//9/yymuvcM9dH2J1dQUrlnA9Jlltoc+PCJwFgdRlTHxl/aCFAsNiTGIjYhMxcCOsWK5K9rIerfC9C8+Q+WK3OhTK4aJLeIp69j/4Cfbe9yA+z8kH29hOB0XI+31Mu4OJE/L+FsVkgu30sN0VMIZiMuFecu5JDE4VX3VTOz6vCkVRcGHjApubG5y/cJ7hYADVud57kg+uE9y1SlqkGDX0gg4d22ZSpPSzIbFEdGxCPxtWyVSLQT6k8I7799/Nxw9+eHma3CRgF25UiQ5cxdW/+ikkisiHQySIEBuSb/cxrTbYgGxrE2xA0FvFFwXZ1gb5aMR+EX6xExKZWcBTVZx6isIxGo3Y7PcZjkbTKJ27AtVaFRFaVh48hF2PGeVjtrJtnHesBF2sGLbybQIsbROznQ0IsYQSMMxHxBLya9d8goPxnrnB06apzW7MqPfsve8BOjfdiktTfJ5jW23y4QCCAAkj8u0+EkaYpEU+6FOMx5h2F9Nb5d5emxviEK87sbSK+QqD4YBv/NUT/PdHH+XU6dPTBhZFQZpOKPIC9QpeaV3fY8/dV7NiO3Rsi3ExYTsf0jYJkYT08yGRCQnEMizGtExC7gtSl3FL93ru338X/hIqWEqAAkGvx74HHoIgpBiPkTjBO1cR0aEYDcu+P2mR9/uoQrBSBsauwr2RYKX0dUEa/e/WVp8//79/wRce/QIvvvwKquCc443jJ/jKY9/gtTfeIMuykhgjJHftQVqWAMtq0AWFfjagZWIMwjAf0zYJmcvx6klMxLiYEIjhwQP30Avau1JglhYO3tN+z820b7kdn+f4PEeimGI8QqIY7xwuzTCtDsVwiAK20yuBqHLEwA2BNJjfAe+cYzQeMh6N8M4zGA5QlDx3PPHtv+bffO4zfP2JxxhPJmUa7SG8vkN4uIU6Dwpd24IqAHZMawo8NhGjYkIkIbkvyF3Bbd0j3Ni5dtr1zpt6uQuo0n3vMWxvBZemZVqr4PMCiZIpEeo9Lksxne4051eFWy10TXOqyznH9mCbU2+/zcbGFoVzIDTkf+78eYbDIe+cfYcsy6ZtMe2A8IZudf2SyI5pkbqsAh4yKibEElK4ouy9MGQuZyXocGzlRnYLA0FT+FXwCQI6t/49MBaXZRBGuDyHKmX1eY7ttSmGQyRKQEyZ7wNWlZuswSA4/DSgZVnGj378Y/7bo1/kxqNHZwCnvYLiva8E6KeflbLwCo90SoetcngjQiKlxTtBQr8YggWDUPiCUAIyl9MJWtzWO1IWUUtYaCpAK8aThPjQYdR7vHOIDfB5DjbAuwLFoJSVX6kErb6qRMBBW0b+2SyVkuU5z7/4HN/81uN8/0c/ZDJJkeYAWj04UxvJL3P2fTESmtKSWhY4kQQUvpgm1c47ArHkLifA4tSh3nMo3k9iotrcwowIs2T+FdNqY1fXq4JGURG8c2AsvnBgbVnoVGXuDniv0FJYFW32v5Xvp2mKEUOe51MXuKJNwfRCJDLgdUqCqUKY9x6DofAOi5mVxl7xqqyFPVo2XhruzJTmmQCQIKxZVquS1ldE+LLM9dV7BX7H/61AuEsOXrfqlW+lBiQUsFW9rzMSpBpGMwhePaJlJYrutMsTS0goAQ2zVGII5v1/2tQaqOmgxsLn+VcdojSvq+8C+W7nTQcOd+iUxr13kq2pJWvHdruJWbZT8xyfpqjIDNjU6gbv/EwVU6JK8LkvX8uuKzI3pPYuSNDco7mf+v8OSPUeqdygrNqb9b9oWUPkVU0wf2EDc3FBwI3H5JsbJUiRsv8Vgy+K0v9dgUoZkLxzdaMwUmVL6/VEVQFaQxTFeO8JwxBr7ZUrQsD3c/zETe+jqrjKAKYKgBaL80UZB3zpDqLCZr7N2E2W8ltLhGat8ZMxk9MnqzNsCTwI8XmOGlsNcnqwAS5NGzIcK5wudG5OUYiiiPfd/l7u//n7ufMDH6QVx+glShWZNqms5YqzEzR1DQWkLiOQsj1eFYsh9wUBlsIXZZAETo7PMvZZDf0Ms1nWAi0KRi+9gHcesUGZC9hgOsgpNsClEyRJ8JMJ3rtpXMgVXs48fidAVTeIwpA7jh3jc7/3GR782C8QxdGCexgpG2yMQYwpvVwBp2Q/3a5coATgvWfiUhKJmbiUgLJnct4TYMl8TojFeceLgzeq7nLRzczOp3k3GDz/LEV/E8IIXxQz4JMJkrRwkwkqBqKIYjCYxgBFeT5Xtud6OWstvW6Pw1ddxfr6GkHlAjtxIQgs+/fto9PpcGD/AeIonhLjhwXpK9sz31YYFCMiCTEIqctomYiJy0oiVCm8I5SArXzAc9uvzTKO2aKqWQxYWJQghsnrrzJ86UUIwkrqEyRu4SvgEka44QCTtMsbDrZLq6vwWqG8kvraCO1swNVaS7vVptVqYayh2+4gCGEQcN+9P8/v/95n+fh9D5IkcUmOgez1AdmJYdWxKNvFEFWlbWIG+YhQAgRh4jJaJiatFBFgeWnwJj8dnawNj2njzWgtBkxVIOAG22w+8TV8nmPiFm48QY2BIMSNhphWB1+4sgTurJQkbG2iRU7fwxNjT6HMzd2VJKyurPDL//CX+I1f+3Vuu+UWpCLmyHXX8Q8eeIAbjx4liqKSAKeMnjyHDnNyX7CZD1CFnm0zdilOHW0TMyomhGIxKoxdSiIRhS/4xoWnGBTjpdbXRjG0oAJh69uPM371ZYgiJAhwwyHS6uDzHJemmO4KPktx4yHS6SFxi2Kwjdve5PGNAa+Ns530vaoMy8nPbrfLgx+7j3/+qU9xzaFD0xmgMAyIk4QgDKZrBkZv9Dn/vbfYKoYMihGJRHRNi1ExIXUZPdshdSU5bZMwdGMCAiIJeXl0gic2flhbMqBzWKfd4LwKyrm2/OzbnP+zL+HTFGl3cFmGzzNMp4cbD0t1dFdR5yi2t8BYTG8NE7c4Uzj+ZCMl9TvZmlYrE0zpBp02qysrtNutqYsENqydCz53bPyf42Tnx7RszKrtYjH08wFOHSu2Q+5yxm5C17TIXV4WQCYh9Rl//PZjvJNerMYjdMH6JQFzS+2o5wUibH3zq2x96zEwAbbTxQ3LgGc6K7jREJ9OMO1eWSYPB7hBH3UeEyd8Pbd8a9thRTCYsl6o3TAMAvas72VtdY29e/fS6XSg6g2MMQyfPEf2nQskJsJ5R79SQVypYOJSRm5C15RxaFCM6JoWFsM3L/6Ar1/829L6uijwnc82aXUfYdnMUOUGmqWkr79K69gHCQ5cXc7yDAfl+GDSwo/HpUKiGElaZb2Q52g6YTSZ8Opwwh2diP2RrU1eSpm7oyRxzM3vuYWP3vOz3HDkelpJgrGG8WtbnPjDZxie3ybHARCbiE41GDLwYzxKz3ZQPAM3om1btEzES+PjfP6tL3I236yCXzPXqVeFNm71HlmcHK2RYAxu8yLZ8ddpHbsTu74PFcENt8sVIK0OiuJGQzTLwFgkiiFOMFHCRRtxPIe7YstaYPC19McaQytpcf1113D40NW0W23CMKA4PebCH76MvjYqJ0ZMRGACvHpGfkLmcxIT0bYJmeYM/YSOadEyMW9lZ/ncyT/ixdGb1fR5Y4lcw92BGgGN9T0skJCfOUl6/HXi245h9xwoE6PxGJ9lSFhZH8FnaZkcpSk+z9As4/howk8HKcc6EXtD25iLN8YQBgFhEGIDy+TENsf/4/9j80dvk+PINCetXko57NW2CQBDP8apo2vbxCbizfQMf3DqSzw9eHEX8IuubuOk+0hjHV2DhPpaHEN+6jjpS88THL6O4OprZ8NiO9a3FokTiBMII7AB2AAJIo4T8sJEOWLhUGRm6xlgumJk/OxFLvynlyie6xOagFAskQTEUqogNAFuTgUd28KK4QfDl/j86Uf54fDlOfBzPdy0kqzK6ZW1q3Te72v/zZFQTpXZfQdY+aV/SvehX8as7y9Hi9NJ+SpcGTvElIMlUg1MOEfhHAeN8M8OrfHw3hb7IosXyC9OuPiXJzj95y/jLqTl9LhU0+PV6JCXnelxS2wiYhsRiOW83+J/b32XP7n4OOfyjTKdboBvRv15VZQETI0/D3oXElTBGOJbj9H9+58kvvtezNre6TCZFkU5dOb8LEUWUxZWJsAYwwdC4VfMgDte3MR85SLpT7Zw6ssFElJGivoCCWssobFYsajARd/ne6Pn+Iut7/D8+HX8zvjjuwAPIL21g1oHOltGNk/CokrwHgkjwqM3E9/5c0Tvvwd7+AjSW0WDcp2AIviqbtcsw29v4U69SfrsUwTP/A1HT424W27izuRWrgsPsmo6RKZcRTJVgCg5jr4OOV68w/fHL/E3oxd4NTtJ7vPK6nWoWvNznSOjSYz0Vg/mSPVMwBWS0FBDRQRQzgrtvwp78DBmz36k3YMoRrMUHW7jL57Dnz2NP/82jMv5BF/dry0JB+wah+xe9tlVuqZFLCEpOQM/4bzb5LS7wDvFRYZ+UiUxMmfZdwcepZDe6oGLIOvzLnDFJMyvKvOzlRiLQ4PV+gOzfL7WT9Ok5srw+nK/eoHVtPq7Bg/oRgCcAF2nKlqmfrRDgtYWKgIyXZZWrsHaGXaaEjEFtzMpWmt9Y6sf3UlLZeFkXfLpyoBTS3yWxIPy/YRR+P7uAeNSPtW8gU5HIOut1NlPdZjGS5sDnfUB1unda6OpOt+uS7et0a7lqnjaoPpVheFyEur/NS80lZHqLkQsPuDQIGSXn4Xh4xpRi8Bn2V0T3C6G0wb4IejXDPAdVJ9pdB1zDx8tdC21iy4SUYeh03H8BWsv84g5Zag2aZmTyBzwJf4+D77pEs+gfNsA54AvoermZVW/9aJL7EYEc1qfwzZ1ibnXEh00mFl2P5r3m5c89XY1wRfAF4HzO2OCXwaeaKykrOXPy9RwKSIWyFh0/su/5hSjlwW+TJ3zsWpKzhPAlwFsHLcBGQM/BR6onqlZfBZQmp3fYnc4f6y57TINuutWH7yY27l4dO75wXng1AZZql7vX4K8CorN0hFR1AZr3kL1DMjHgHIB3pKnQZbBXk4GiznC32VbMpKxHPjlu0DgPOhvqZivCcqgf758bjDLRoRhC5SfiHAc+BDI6gzDohouRwTshv1KGNFL/zfXuzQ50uaR2cG3gH8FfFlQHfTPQ/3J0TwbEcdtRfVFRP4WuAbk+uk5Irtad+mM3y4Z0OXg6257dHH/7sAbVs9BHwd+s3qgWocV+KXtaff2Yco1TWsCD4P8RvlQFa1diVh42/UZmyvbdPcDS2v85cDHoM8AX6gC3qZXZbR94cqa1FnZB86A9fvLJ8vk48CdpTJYQyS8FBFcgTNcKRO6uGsZ8BzYBE4CPwD9usK3QzHncu8Zbp9feof/D//JlJKdwmYpAAAAAElFTkSuQmCC"


def run_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, simpledialog, messagebox

    dj = DJ()
    set_theme(load_config()["theme"])
    try:
        from tkinterdnd2 import TkinterDnD, DND_FILES
        root = TkinterDnD.Tk()
    except Exception:
        DND_FILES = None
        root = tk.Tk()
    root.title(APP_NAME)
    try:
        root.iconphoto(True, tk.PhotoImage(data=ICON_PNG))
    except Exception:
        pass
    root.geometry("920x760")
    root.configure(bg=BG)

    st = ttk.Style()
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure(".", background=BG, foreground=TXT, fieldbackground=PANEL)
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=TXT)
    st.configure("TButton", background=PANEL, foreground=TXT, padding=5, bordercolor=T("#2f3548"),
                 lightcolor=PANEL, darkcolor=PANEL, focuscolor=PANEL)
    st.map("TButton", background=[("active", T("#1c2c3a")), ("disabled", T("#13303b"))],
           bordercolor=[("active", ACC), ("disabled", ACC)], lightcolor=[("active", T("#1c2c3a"))], darkcolor=[("active", T("#1c2c3a"))])
    st.configure("Accent.TButton", background=ACC, foreground=T("#06222a"), bordercolor=ACC, lightcolor=ACC, darkcolor=ACC,
                 padding=5, font=("TkDefaultFont", 9, "bold"))
    st.map("Accent.TButton", background=[("active", T("#6ff1ff"))], bordercolor=[("active", T("#ffffff"))],
           lightcolor=[("active", T("#6ff1ff"))], darkcolor=[("active", T("#6ff1ff"))])
    st.configure("TCheckbutton", background=BG, foreground=TXT, indicatorbackground=PANEL, indicatorforeground=T("#06222a"))
    st.map("TCheckbutton", indicatorbackground=[("selected", ACC)], background=[("active", BG)])
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TXT, rowheight=22, borderwidth=0,
                 bordercolor=T("#2f3548"), lightcolor=PANEL, darkcolor=PANEL)
    st.configure("Treeview.Heading", background=T("#1d2430"), foreground=ACC, bordercolor=T("#2f3548"))
    st.map("Treeview", background=[("selected", T("#15485c"))], foreground=[("selected", TXT)])
    st.configure("Horizontal.TScale", background=ACC, troughcolor=T("#252a38"), bordercolor=T("#2f3548"), lightcolor=ACC, darkcolor=ACC)
    st.configure("Vertical.TScrollbar", background=T("#2a3447"), troughcolor=BG, bordercolor=BG, arrowcolor=ACC, lightcolor=T("#2a3447"), darkcolor=T("#2a3447"))
    st.map("Vertical.TScrollbar", background=[("active", T("#35506a"))])
    st.configure("Cyan.Horizontal.TProgressbar", troughcolor=T("#252a38"), background=ACC, bordercolor=T("#2f3548"),
                 lightcolor=ACC, darkcolor=ACC)
    st.configure("TEntry", bordercolor=T("#2f3548"), lightcolor=PANEL, darkcolor=PANEL, insertcolor=TXT)
    st.map("TEntry", bordercolor=[("focus", ACC)])
    st.configure("TSpinbox", bordercolor=T("#2f3548"), lightcolor=PANEL, darkcolor=PANEL, arrowcolor=ACC, background=PANEL)
    st.map("TSpinbox", bordercolor=[("focus", ACC)])
    st.configure("TCombobox", bordercolor=T("#2f3548"), lightcolor=PANEL, darkcolor=PANEL, arrowcolor=ACC, background=PANEL)
    st.map("TCombobox", bordercolor=[("focus", ACC)])
    st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TXT)],
           selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TXT)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TXT)

    first_run = not os.path.exists(CONFIG_PATH)          # primera vez que se abre en esta compu
    cfg = load_config()
    top = ttk.Frame(root, padding=8)
    top.pack(fill="x")
    ttk.Button(top, text="Agregar archivos", command=lambda: add_files()).pack(side="left", padx=2)
    ttk.Button(top, text="Agregar carpeta", command=lambda: add_folder()).pack(side="left", padx=2)
    ttk.Button(top, text="Link YouTube / Playlist", command=lambda: add_url()).pack(side="left", padx=2)

    cfgbtn = ttk.Button(top, text="⚙ Configuración", width=14, command=lambda: show_settings(not view["settings"]))
    cfgbtn.pack(side="right", padx=(10, 2))
    names = ["Automático (por carpeta)"] + [PROFILES[k]["nombre"] for k in PROFILES]
    keys = ["auto"] + list(PROFILES)
    genre = ttk.Combobox(top, values=names, state="readonly", width=22)
    genre.current(0)
    genre.pack(side="right")
    ttk.Label(top, text="Género:").pack(side="right", padx=4)
    genre.bind("<<ComboboxSelected>>", lambda ev: dj.set_genre(keys[genre.current()]))

    smart = tk.BooleanVar(value=cfg["smart"])
    rep = tk.BooleanVar(value=cfg["repeat"])
    fxv = tk.BooleanVar(value=cfg["fx"])
    cleanv = tk.BooleanVar(value=cfg["clean"])
    askv = tk.BooleanVar(value=cfg["ask_dir"])
    updv = tk.BooleanVar(value=cfg["auto_update"])
    normv = tk.BooleanVar(value=cfg["norm"])
    harmv = tk.BooleanVar(value=cfg["harmonic"])
    arecv = tk.BooleanVar(value=cfg["auto_rec"])
    NORM["on"], dj.harmonic, dj.auto_rec = cfg["norm"], cfg["harmonic"], cfg["auto_rec"]
    dj.rec_dir = os.path.join(cfg["save_dir"], "Sets")
    party = {"on": False, "saved": [], "after": None, "t0": 0.0, "swallow": False}
    guestv = tk.BooleanVar(value=cfg["guests_on"])
    lidv = tk.BooleanVar(value=cfg["lid_mode"])
    maxv = {g: tk.StringVar(value=str(cfg["guest_max"][g])) for g in guests.DEFAULT_MAX_MIN}
    dj.guests_on, dj.lid_mode, dj.guest_max = cfg["guests_on"], cfg["lid_mode"], dict(cfg["guest_max"])
    boostv = tk.StringVar(value=str(cfg["guest_boost"]))
    hostv = tk.BooleanVar(value=cfg["notify_host"])
    ntfyv = tk.BooleanVar(value=cfg["ntfy_on"])
    topicv = tk.StringVar(value=cfg["ntfy_topic"])
    dj.recent_starts = [k for k in cfg["recent_starts"] if isinstance(k, str)][:RECENT_STARTS]
    dj.guest_boost, dj.notify_host, dj.ntfy_on, dj.ntfy_topic = cfg["guest_boost"], cfg["notify_host"], cfg["ntfy_on"], cfg["ntfy_topic"]
    dj.stats = load_stats()
    dj.guest_msg = cfg["guest_msg"]
    favset = set(cfg["favs"])
    msgv = tk.StringVar(value=cfg["guest_msg"])
    openv = tk.BooleanVar(value=True)
    themev = tk.StringVar(value="Claro" if cfg["theme"] == "light" else "Oscuro")
    filterv = tk.StringVar()
    sortst = {"col": None, "rev": False}
    saved = {"stats": 0.0, "msg": cfg["guest_msg"]}
    dj.stats = load_stats()
    dj.guest_msg = cfg["guest_msg"]
    favset = set(cfg["favs"])
    msgv = tk.StringVar(value=cfg["guest_msg"])
    openv = tk.BooleanVar(value=True)
    themev = tk.StringVar(value="Claro" if cfg["theme"] == "light" else "Oscuro")
    filterv = tk.StringVar()
    sortst = {"col": None, "rev": False}
    saved = {"stats": 0.0, "msg": cfg["guest_msg"]}
    guests.lid_mode_off(DATA_DIR)          # si la sesión anterior se cortó sin restaurar la tapa, se restaura ahora
    upd_state = {"last": cfg["last_check"]}
    seen = {"v": cfg["seen_version"]}
    dj.smart, dj.repeat, dj.engine.fx_on, dj.clean = cfg["smart"], cfg["repeat"], cfg["fx"], cfg["clean"]
    eq_vals = list(cfg["eq"])
    dj.save_quality = cfg["quality"]
    dj.engine.meq.set_gains(eq_vals)
    view = {"settings": False, "guests": False}

    def persist():
        save_config({"smart": smart.get(), "repeat": rep.get(), "fx": fxv.get(), "clean": cleanv.get(),
                     "save_dir": last_dir["v"], "ask_dir": askv.get(), "quality": dj.save_quality,
                     "auto_update": updv.get(), "last_check": upd_state["last"],
                     "norm": normv.get(), "harmonic": harmv.get(), "auto_rec": arecv.get(),
                     "guests_on": guestv.get(), "lid_mode": lidv.get(), "guest_max": dict(dj.guest_max),
                     "guest_boost": dj.guest_boost, "notify_host": dj.notify_host, "ntfy_on": dj.ntfy_on,
                     "ntfy_topic": dj.ntfy_topic, "recent_starts": list(dj.recent_starts), "seen_version": seen["v"],
                     "eq": list(eq_vals), "theme": "light" if themev.get() == "Claro" else "dark",
                     "guest_msg": dj.guest_msg, "favs": sorted(favset)[:400]})

    # ---- barra inferior (siempre visible) y zona central elástica: mesa + lista
    strip = tk.Canvas(root, height=3, bg=BG, highlightthickness=0)
    strip.pack(fill="x")

    def paint_strip(_e=None):
        strip.delete("all")
        w = max(strip.winfo_width(), 2)
        for i in range(0, w, 6):
            strip.create_rectangle(i, 0, i + 6, 3, fill=blend(ACC, ACC2, i / w), outline="")
    strip.bind("<Configure>", paint_strip)

    sbar = ttk.Frame(root)
    sbar.pack(fill="x", side="bottom", padx=10, pady=(0, 6))
    status = ttk.Label(sbar, text="", foreground=T("#9aa3b5"))
    status.pack(side="left", fill="x", expand=True)
    aboutl = tk.Label(sbar, text="ⓘ Acerca de", fg=ACC, bg=BG, cursor="hand2", font=("TkDefaultFont", 9))
    aboutl.pack(side="right")
    aboutl.bind("<Button-1>", lambda e: show_about())
    numl = tk.Label(sbar, text="📊 Mis números  ", fg=ACC, bg=BG, cursor="hand2", font=("TkDefaultFont", 9))
    numl.pack(side="right")
    numl.bind("<Button-1>", lambda e: show_numbers())
    ctl = ttk.Frame(root, padding=8)
    ctl.pack(fill="x", side="bottom")
    ttk.Button(ctl, text="▶ Iniciar", style="Accent.TButton", command=dj.play).pack(side="left", padx=2)
    pbtn = ttk.Button(ctl, text="⏸ Pausar", command=lambda: dj.pause())
    pbtn.pack(side="left", padx=2)
    ttk.Button(ctl, text="■ Detener", command=dj.stop).pack(side="left", padx=2)
    ttk.Button(ctl, text="⏭ Mezclar ya", command=dj.engine.skip).pack(side="left", padx=2)
    recbtn = ttk.Button(ctl, text="● Grabar", width=11, command=lambda: toggle_rec())
    recbtn.pack(side="left", padx=(14, 2))
    partybtn = ttk.Button(ctl, text="🔒 Modo fiesta", width=14, command=lambda: party_click())
    partybtn.pack(side="left", padx=2)
    ttk.Label(ctl, text="Volumen").pack(side="right")
    vol = ttk.Scale(ctl, from_=0, to=1, value=0.9, length=100,
                    command=lambda v: setattr(dj.engine, "volume", float(v)))
    vol.pack(side="right", padx=6)

    mid = ttk.Frame(root)
    mid.pack(fill="both", expand=True, padx=10, pady=4)
    mid.columnconfigure(0, weight=1)
    mid.rowconfigure(0, weight=2, uniform="m")
    mid.rowconfigure(1, weight=1, uniform="m")
    cv = tk.Canvas(mid, width=900, height=300, bg="#101218", highlightthickness=0)   # la mesa queda oscura en los dos temas
    cv.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
    gx = _G(cv)
    tf = ttk.Frame(mid)
    tf.grid(row=1, column=0, sticky="nsew")
    tree = ttk.Treeview(tf, columns=("t", "g", "b", "s"), show="headings", height=6, selectmode="extended")
    HEADS = (("t", "Título", 500), ("g", "Género", 110), ("b", "BPM", 70), ("s", "Estado", 130))

    def sort_by(c):
        if sortst["col"] == c:
            if sortst["rev"]:
                sortst["col"], sortst["rev"] = None, False       # tercer clic: vuelve al orden de la lista
            else:
                sortst["rev"] = True
        else:
            sortst["col"], sortst["rev"] = c, False
        for k, txt, _w in HEADS:
            tree.heading(k, text=txt + (" ▼" if sortst["rev"] else " ▲") if k == sortst["col"] else txt)
        refresh_now()

    for c, txt, w in HEADS:
        tree.heading(c, text=txt, command=lambda c=c: sort_by(c))
        tree.column(c, width=w, anchor="w", stretch=(c == "t"))
    tbar = ttk.Frame(tf)
    tbar.pack(side="top", fill="x", pady=(0, 4))
    ttk.Label(tbar, text="Lista de canciones", foreground=DIM).pack(side="left", padx=2)
    guestbtn = ttk.Button(tbar, text="👥 Invitados", command=lambda: show_guests(not view["guests"]))
    guestbtn.pack(side="left", padx=(10, 2))
    ttk.Button(tbar, text="Limpiar lista", command=lambda: dj.clear()).pack(side="right", padx=2)
    ttk.Label(tbar, text="🔎").pack(side="left", padx=(10, 0))
    fentry = ttk.Entry(tbar, textvariable=filterv, width=9)
    fentry.pack(side="left", padx=2)
    fentry.bind("<Escape>", lambda ev: (filterv.set(""), tree.focus_set(), "break")[-1])
    filterv.trace_add("write", lambda *a: refresh_now())
    ttk.Button(tbar, text="Guardar todo", command=lambda: save_all()).pack(side="right", padx=2)
    ttk.Button(tbar, text="Guardar selección", command=lambda: save_sel()).pack(side="right", padx=2)
    ttk.Button(tbar, text="Eliminar selección", command=lambda: delete_sel()).pack(side="right", padx=2)
    sb = ttk.Scrollbar(tf, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)

    def add_files():
        ps = filedialog.askopenfilenames(title="Elegí canciones",
                                         filetypes=[("Audio/Video", " ".join("*" + e for e in AUDIO_EXT))])
        if ps:
            n, sk = dj.add_files(ps)
            dj.log(dj._summary(n, sk))

    def add_folder():
        d = filedialog.askdirectory(title="Elegí una carpeta de música")
        if d:
            n, sk = dj.add_folder(d)
            g = guess_genre(os.path.basename(os.path.normpath(d)))
            dj.log(dj._summary(n, sk) + (" · género: %s" % PROFILES[g]["nombre"] if g else ""))

    def add_url():
        u = simpledialog.askstring("YouTube", "Pegá el link de un video o de una playlist:")
        if not u or not u.strip():
            return
        u = u.strip()
        whole = None
        if playlist_kind(u) == "video_in_list":
            whole = messagebox.askyesno("Playlist", "Ese video está dentro de una playlist.\n\n"
                                        "¿Querés agregar TODA la playlist?\n(No = solo ese video)")
        dj.add_url(u, whole)

    last_dir = {"v": cfg["save_dir"]}

    def do_save(entries):
        web = [e for e in entries if e.is_url]
        if not web:
            messagebox.showinfo("Guardar música", "Esas canciones ya son archivos de tu computadora: no hace falta guardarlas.")
            return
        if askv.get() or not os.path.isdir(last_dir["v"]):
            d = filedialog.askdirectory(title="Elegí la carpeta donde guardar la música", initialdir=last_dir["v"])
        else:
            d = last_dir["v"]
        if d:
            last_dir["v"] = d
            dj.rec_dir = os.path.join(d, "Sets")
            persist()
            dirlbl.config(text=d)
            dj.save_entries(web, d)

    def save_sel():
        ids = set(tree.selection())
        sel = [e for e in dj.entries if e.id in ids]
        if not sel:
            messagebox.showinfo("Guardar música", "Elegí una o más canciones de la lista (clic, Ctrl+clic o Shift+clic) y volvé a tocar el botón.")
            return
        do_save(sel)

    def save_all():
        do_save(list(dj.entries))

    def delete_sel(ev=None):
        ids = set(tree.selection())
        sel = [e for e in dj.entries if e.id in ids]
        if not sel:
            messagebox.showinfo("Eliminar", "Elegí una o más canciones de la lista (clic, Ctrl+clic o Shift+clic) y volvé a tocar el botón, o apretá Supr.")
            return
        dj.remove_entries(sel)

    def sel_entries():
        ids = set(tree.selection())
        return [e for e in dj.entries if e.id in ids]

    def sel_one():
        s_ = sel_entries()
        return s_[0] if s_ else None

    def act_next():
        e = sel_one()
        if e is None:
            return
        if not dj.queue_front(e):
            dj.log("«%s» todavía no está lista para sonar (se está analizando) o ya está sonando" % e.title[:40])
        else:
            dj.log("«%s» va a sonar a continuación" % e.title[:40])

    def act_fav():
        for e in sel_entries():
            dj.toggle_fav(e)
        refresh_now()

    def act_mute():
        for e in sel_entries():
            dj.toggle_mute(e)
        refresh_now()

    def act_start():
        e = sel_one()
        if e is not None and not dj.start_from(e):
            dj.log("«%s» todavía no está lista para sonar" % e.title[:40])

    menu = tk.Menu(root, tearoff=0, bg=PANEL, fg=TXT)
    menu.add_command(label="⏭ Tocar este a continuación", command=act_next)
    menu.add_command(label="▶ Arrancar desde acá", command=act_start)
    menu.add_command(label="★ Favorito", command=act_fav)
    menu.add_command(label="🔇 Silenciar en esta sesión", command=act_mute)
    menu.add_separator()
    menu.add_command(label="Eliminar de la lista", command=delete_sel)
    menu.add_command(label="Guardar esta canción…", command=lambda: save_sel())

    def popup(ev):
        if party["on"]:
            return
        row = tree.identify_row(ev.y)
        if row:
            if row not in tree.selection():
                tree.selection_set(row)
            e = sel_one()
            if e is not None:
                menu.entryconfigure(2, label="★ Sacar de favoritos" if e.fav else "★ Favorito")
                menu.entryconfigure(3, label="🔇 Volver a sonar" if e.muted else "🔇 Silenciar en esta sesión")
            menu.tk_popup(ev.x_root, ev.y_root)

    tree.bind("<Delete>", lambda ev: delete_sel() if tree.selection() and not party["on"] else None)
    def dbl(ev):
        if party["on"] or tree.identify_region(ev.x, ev.y) != "cell":
            return
        row = tree.identify_row(ev.y)
        e = next((x for x in dj.entries if x.id == row), None)
        if e is not None and not dj.start_from(e):
            dj.log("«%s» todavía no está lista para sonar" % e.title[:40])

    tree.bind("<Double-1>", dbl)
    tree.bind("<Button-3>", popup)
    tree.bind("<Button-2>", popup)

    # ---------- configuración: ocupa el lugar de la mesa, sin abrir otra ventana
    setf = ttk.Frame(root)
    setf.columnconfigure(0, weight=1, uniform="c")
    setf.columnconfigure(1, weight=1, uniform="c")
    DESC = T("#9aa3b5")
    import tkinter.font as tkfont
    fh1 = tkfont.Font(font="TkDefaultFont"); fh1.configure(weight="bold")
    fh2 = tkfont.Font(font="TkDefaultFont"); fh2.configure(weight="bold")
    hbase = {"f1": 1.5, "f2": 1.15}

    def section(parent, col, title, row=0):
        f = ttk.Frame(parent, padding=(14, 6))
        f.grid(row=row, column=col, sticky="nsew", padx=6, pady=4)
        ttk.Label(f, text=title, font=fh2, foreground=ACC).pack(anchor="w", pady=(0, 8))
        return f

    def option(parent, text, var, desc, cmd):
        ttk.Checkbutton(parent, text=text, variable=var, command=cmd).pack(anchor="w")
        ttk.Label(parent, text=desc, foreground=DESC, wraplength=380, justify="left").pack(anchor="w", padx=(24, 0), pady=(0, 10))

    ttk.Label(setf, text="Configuración", font=fh1).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(6, 0))
    setf.rowconfigure(2, weight=1)
    tabs = ttk.Frame(setf)
    tabs.grid(row=1, column=0, columnspan=2, sticky="w", padx=10, pady=(6, 4))
    cols = ttk.Frame(setf)
    eqpage = ttk.Frame(setf)
    guestcfg = ttk.Frame(setf)
    guestcfg.columnconfigure(0, weight=1, uniform="g")
    guestcfg.columnconfigure(1, weight=1, uniform="g")
    reqcfg = ttk.Frame(setf)
    reqcfg.columnconfigure(0, weight=1, uniform="r")
    reqcfg.columnconfigure(1, weight=1, uniform="r")
    cols.columnconfigure(0, weight=1, uniform="c")
    cols.columnconfigure(1, weight=1, uniform="c")

    def on_smart():
        dj.smart = smart.get(); persist()

    def on_rep():
        dj.repeat = rep.get(); persist()

    def on_fx():
        dj.engine.fx_on = fxv.get(); persist()

    def on_clean():
        dj.set_clean(cleanv.get()); persist()

    def on_norm():
        NORM["on"] = normv.get(); persist()

    def on_harm():
        dj.harmonic = harmv.get(); persist()

    def on_arec():
        dj.auto_rec = arecv.get(); persist()

    mixf = section(cols, 0, "Mezcla")
    option(mixf, "Orden inteligente (BPM y energía)", smart,
           "El DJ elige la siguiente canción según tempo y energía. Si lo apagás, suenan en el orden de la lista.", on_smart)
    option(mixf, "Repetir lista", rep, "Cuando terminan todas las canciones, vuelve a empezar (sin repetir la que acaba de sonar).", on_rep)
    option(mixf, "Efectos de DJ (riser e impacto)", fxv, "Agrega efectos de sonido en algunas transiciones. Apagado = mezclas más limpias.", on_fx)
    option(mixf, "Limpiar videoclips", cleanv, "Recorta diálogos, aplausos y partes que no son la canción. Al cambiarlo se vuelven a analizar las canciones.", on_clean)

    sf = section(cols, 1, "Pantalla y valores")
    savepg = ttk.Frame(setf)
    savepg.columnconfigure(0, weight=1)
    sg = section(savepg, 0, "Guardado de música")
    ttk.Label(sg, text="Carpeta para guardar la música descargada:").pack(anchor="w")
    dirlbl = ttk.Label(sg, text=last_dir["v"], foreground=DESC, wraplength=380, justify="left")
    dirlbl.pack(anchor="w", pady=(2, 4))

    def pick_dir():
        d = filedialog.askdirectory(title="Carpeta para guardar la música", initialdir=last_dir["v"])
        if d:
            last_dir["v"] = d
            dj.rec_dir = os.path.join(d, "Sets")
            dirlbl.config(text=d)
            persist()

    ttk.Button(sg, text="Cambiar carpeta…", command=pick_dir).pack(anchor="w", pady=(0, 8))
    ttk.Label(sg, text="Calidad de las canciones guardadas:").pack(anchor="w", pady=(4, 0))
    qkeys = list(QUALITIES)
    qbox = ttk.Combobox(sg, values=[QUALITIES[k][0] for k in qkeys], state="readonly", width=44)
    qbox.current(qkeys.index(dj.save_quality))
    qbox.pack(anchor="w", pady=(2, 0))

    def on_quality(ev=None):
        dj.save_quality = qkeys[qbox.current()]
        persist()

    qbox.bind("<<ComboboxSelected>>", on_quality)
    ttk.Label(sg, text="Se guarda solo el audio (sin video). Si el original ya pesa menos, se copia tal cual.",
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(2, 10))
    option(sg, "Grabar cada set automáticamente", arecv,
           "Al apretar Iniciar empieza a grabar la mezcla en un mp3 (más una lista de temas), dentro de la carpeta «Sets» de arriba. "
           "También se puede grabar a mano con el botón «Grabar».", on_arec)
    option(sg, "Preguntar la carpeta cada vez que guardo", askv,
           "Apagado = «Guardar selección» y «Guardar todo» usan siempre la carpeta de arriba, sin preguntar.", persist)
    ttk.Button(sf, text="Pantalla completa (F11)",
               command=lambda: set_fullscreen(not bool(root.attributes("-fullscreen")))).pack(anchor="w", pady=(0, 10))
    ttk.Label(sf, text="Sonido", font=fh2, foreground=ACC).pack(anchor="w", pady=(4, 6))
    option(sf, "Normalizar el volumen", normv,
           "Iguala lo fuerte que suena cada canción para que no haya saltos de volumen entre una y otra.", on_norm)
    option(sf, "Combinar tonalidades (géneros tranquilos)", harmv,
           "En bachata, cumbia, salsa y baladas prefiere seguir con canciones cuya tonalidad combine. En rock, electrónica y el resto no se usa.", on_harm)


    cachelbl = ttk.Label(sg, text="", foreground=DESC, wraplength=380, justify="left")

    def keep_paths():
        return {e.path for e in dj.entries if e.path}

    def refresh_cache():
        tot, n = cache_size(keep_paths())
        cachelbl.config(text="Descargas temporales de YouTube: %s (%d archivos que no están en la lista)" % (human(tot), n))

    def wipe_cache():
        freed = clear_cache(keep_paths())
        refresh_cache()
        dj.log("Descargas temporales vaciadas: %s liberados" % human(freed))

    cachelbl.pack(anchor="w", pady=(6, 2))
    ttk.Button(sg, text="Vaciar descargas temporales", command=wipe_cache).pack(anchor="w", pady=(0, 8))

    def reset_defaults():
        for v, k in ((smart, "smart"), (rep, "repeat"), (fxv, "fx"), (cleanv, "clean"), (askv, "ask_dir")):
            v.set(DEFAULTS[k])
        last_dir["v"] = DEFAULTS["save_dir"]
        dj.rec_dir = os.path.join(last_dir["v"], "Sets")
        dirlbl.config(text=last_dir["v"])
        for v, k in ((normv, "norm"), (harmv, "harmonic"), (arecv, "auto_rec")):
            v.set(DEFAULTS[k])
        NORM["on"], dj.harmonic, dj.auto_rec = normv.get(), harmv.get(), arecv.get()
        dj.smart, dj.repeat, dj.engine.fx_on = smart.get(), rep.get(), fxv.get()
        dj.set_clean(cleanv.get())
        dj.save_quality = DEFAULTS["quality"]
        updv.set(DEFAULTS["auto_update"])
        for g, v in maxv.items():
            v.set(str(guests.DEFAULT_MAX_MIN[g]))
        lidv.set(DEFAULTS["lid_mode"])
        on_max()
        on_lid()
        qbox.current(qkeys.index(dj.save_quality))
        eq_set([0] * 5)
        persist()

    # ----- apariencia y prueba de sonido
    ttk.Label(mixf, text="Apariencia", font=fh2, foreground=ACC).pack(anchor="w", pady=(12, 4))
    arow = ttk.Frame(mixf)
    arow.pack(anchor="w")
    ttk.Label(arow, text="Tema:").pack(side="left")
    tbox = ttk.Combobox(arow, values=["Oscuro", "Claro"], textvariable=themev, state="readonly", width=9)
    tbox.pack(side="left", padx=6)

    def on_theme(ev=None):
        persist()
        messagebox.showinfo("Tema", "El tema nuevo se ve la próxima vez que abras Mezclón.")
    tbox.bind("<<ComboboxSelected>>", on_theme)

    def test_sound():
        if dj.playing and dj.engine.cur is not None:
            dj.log("Ya está sonando música: la prueba de sonido es para antes de empezar")
            return
        err = play_test_tone(dj.engine.volume)
        dj.log("Probé el sonido: tendrías que haber escuchado tres notas" if err is None
               else "No pude reproducir la prueba: %s" % err)
    ttk.Button(mixf, text="🔊 Probar sonido", command=test_sound).pack(anchor="w", pady=(6, 0))

    # ----- actualizaciones
    ttk.Label(sf, text="Actualizaciones", font=fh2, foreground=ACC).pack(anchor="w", pady=(10, 4))
    option(sf, "Buscar actualizaciones automáticamente", updv,
           "Al abrir, busca versiones estables nuevas (nunca betas) de las librerías y de Mezclón. "
           "Si hay, te pregunta y se reinicia.", persist)
    verlbl = ttk.Label(sf, text="", foreground=DESC, wraplength=380, justify="left")
    verlbl.pack(anchor="w")

    def show_versions():
        verlbl.config(text="Mezclón %s · yt-dlp %s" % (__version__, ytdlp_version()))

    def start_updates(manual):
        upd_state["last"] = time.time()
        persist()
        if manual:
            dj.log("Buscando actualizaciones...")

        def work():
            u = find_updates()
            root.after(0, lambda: ask_updates(u, manual))

        threading.Thread(target=work, daemon=True).start()

    def ask_updates(u, manual):
        lines = describe_updates(u)
        if not lines:
            if manual:
                dj.log("Todo al día" + (" (no pude revisar: %s)" % "; ".join(u["errors"]) if u["errors"] else ""))
            return
        if u["app"] and not can_self_install():
            dj.log("Hay una versión nueva de Mezclón (%s): %s" % (u["app"][0], u["app"][2] or "GitHub"))
            u = dict(u, app=None)
            lines = describe_updates(u)
            if not lines:
                return
        from tkinter import messagebox
        if notes_win["w"] is not None:                       # primero que lea las novedades; después se pregunta
            root.after(700, lambda: ask_updates(u, manual))
            return
        if not messagebox.askyesno("Actualizar Mezclón", "Hay versiones estables nuevas:\n\n  • " + "\n  • ".join(lines) +
                                   "\n\n¿Actualizar ahora? El programa se va a reiniciar y la música se corta.", parent=root):
            dj.log("Actualización pospuesta")
            return
        dj.log("Actualizando...")
        pw = show_progress("Actualizando programa" if u["app"] else "Actualizando librerías")

        def work2():
            try:
                stage = prepare_updates(u, lambda m: root.after(0, lambda: dj.log(m)),
                                        lambda f, t: root.after(0, lambda: pw["set"](f, t)))
            except Exception as ex:
                msg = str(ex)[:160]
                root.after(0, lambda: (dj.log("No se pudo actualizar: " + msg), pw["fail"](msg)))
                return
            root.after(0, lambda: (pw["set"](1.0, "Listo, reiniciando..."), root.after(600, lambda: finish_update(stage, pw))))

        threading.Thread(target=work2, daemon=True).start()

    def finish_update(stage, pw=None):
        dj.log("Listo, reiniciando...")
        dj.stop()
        restart_program(stage)
        root.destroy()

    def show_progress(title):
        """Ventana «Actualizando programa» con barra de avance. Devuelve {"set": f(fracción, texto), "fail": f(mensaje)}."""
        w = tk.Toplevel(root)
        w.title(title)
        w.configure(bg=BG)
        w.resizable(False, False)
        w.transient(root)
        w.protocol("WM_DELETE_WINDOW", lambda: None)          # no se cierra a la mitad
        tk.Label(w, text=title, fg=TXT, bg=BG, font=("TkDefaultFont", 14, "bold")).pack(padx=30, pady=(20, 4))
        tk.Label(w, text="No cierres el programa. Se va a reiniciar solo.", fg=DIM, bg=BG).pack()
        bar = ttk.Progressbar(w, style="Cyan.Horizontal.TProgressbar", length=380, mode="determinate", maximum=100)
        bar.pack(padx=30, pady=(16, 6))
        info = tk.Label(w, text="Preparando...", fg=ACC, bg=BG, wraplength=380)
        info.pack(pady=(0, 16))
        btn = ttk.Button(w, text="Cerrar", command=w.destroy)
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + (root.winfo_width() - w.winfo_width()) // 2,
                               root.winfo_rooty() + (root.winfo_height() - w.winfo_height()) // 3))
        try:
            w.grab_set()
        except Exception:
            pass

        def set_(f, t):
            if w.winfo_exists():
                bar["value"] = max(0.0, min(1.0, f)) * 100
                info.config(text="%s  ·  %d %%" % (t, round(f * 100)))

        def fail(msg):
            if w.winfo_exists():
                info.config(text="No se pudo actualizar: %s\nSeguís con la versión actual." % msg, fg=T("#ff7a7a"))
                btn.pack(pady=(10, 0))
                w.protocol("WM_DELETE_WINDOW", w.destroy)
        return {"set": set_, "fail": fail}

    notes_win = {"w": None}

    def show_notes(vers):
        """Ventana con las novedades de las versiones `vers` (la más nueva primero)."""
        if not vers or notes_win["w"] is not None:
            return
        w = tk.Toplevel(root)
        notes_win["w"] = w
        w.title("Novedades de %s" % APP_NAME)
        w.configure(bg=BG)
        w.geometry("600x520")
        w.transient(root)

        def close():
            notes_win["w"] = None
            w.destroy()
        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda e: close())
        head = tk.Frame(w, bg=BG)
        head.pack(fill="x", padx=20, pady=(16, 4))
        tk.Label(head, text="¡Mezclón se actualizó!", fg=TXT, bg=BG, font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        tk.Label(head, text="Esto es lo nuevo", fg=ACC, bg=BG).pack(anchor="w")
        ttk.Button(w, text="Entendido", style="Accent.TButton", command=close).pack(side="bottom", pady=12)
        box = tk.Frame(w, bg=PANEL)
        box.pack(fill="both", expand=True, padx=20, pady=(6, 0))
        sbn = ttk.Scrollbar(box, orient="vertical")
        txt = tk.Text(box, bg=PANEL, fg=TXT, relief="flat", wrap="word", padx=14, pady=10, highlightthickness=0,
                      yscrollcommand=sbn.set, cursor="arrow", spacing3=4, font=("TkDefaultFont", 10))
        sbn.config(command=txt.yview)
        sbn.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)
        txt.tag_config("ver", foreground=ACC2, font=("TkDefaultFont", 13, "bold"), spacing1=10, spacing3=6)
        txt.tag_config("intro", foreground=DESC)
        txt.tag_config("li", lmargin1=10, lmargin2=26)
        for v in vers:
            nombre, texto = novedades.NOTES[v]
            txt.insert("end", "Versión %s%s\n" % (v, " · " + nombre if nombre else ""), "ver")
            for line in texto.splitlines():
                line = line.strip()
                if not line:
                    continue
                if line.startswith("- "):
                    txt.insert("end", "•  " + line[2:] + "\n", "li")
                else:
                    txt.insert("end", line + "\n", "intro")
        txt.config(state="disabled")
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + (root.winfo_width() - 600) // 2, root.winfo_rooty() + 40))

    def maybe_show_notes():
        """Tras actualizar (o al abrir una versión nueva): novedades de esta versión y de las que se saltó."""
        cur = __version__
        if seen["v"] == cur or cur not in novedades.NOTES:
            seen["v"], _ = cur, persist()
            return
        updated = "--updated" in sys.argv
        prev = seen["v"]
        if first_run and not prev and not updated:
            seen["v"], _ = cur, persist()                     # instalación nueva: nada que contar
            return
        vers = sorted([v for v in novedades.NOTES if v == cur or (prev and ver_tuple(prev) < ver_tuple(v) < ver_tuple(cur))],
                      key=ver_tuple, reverse=True)
        seen["v"] = cur
        persist()
        show_notes(vers)

    ttk.Button(sf, text="Buscar ahora", command=lambda: start_updates(True)).pack(anchor="w", pady=(4, 8))
    show_versions()
    ttk.Button(sf, text="Restaurar valores originales", command=reset_defaults).pack(anchor="w", pady=(6, 0))
    ttk.Label(cols, text="Tus cambios se guardan solos y se recuerdan la próxima vez que abras el programa. "
                         "La música sigue sonando mientras estás acá.  ·  Versión %s" % __version__, foreground=DESC).grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(6, 0))

    # ----- pestaña: ecualizador general (actúa sobre todo el sonido; el EQ del DJ trabaja por debajo)
    PRESETS = {"Plano": [0, 0, 0, 0, 0], "Más graves": [6, 3, 0, 0, 0], "Fiesta": [5, 1, -2, 2, 4],
               "Voces claras": [-2, -1, 3, 3, 1], "Suave (menos agudos)": [1, 0, 0, -3, -5]}
    eqpage.columnconfigure(0, weight=1)
    eqpage.rowconfigure(2, weight=1)
    ttk.Label(eqpage, text="Ecualizador general", font=fh2, foreground=ACC).grid(row=0, column=0, sticky="w", padx=14)
    ttk.Label(eqpage, text="Afecta a todo lo que suena y se aplica encima de la ecualización automática del DJ y de sus mezclas. "
                           "No cambia las canciones que guardás.", foreground=DESC, wraplength=800, justify="left").grid(row=1, column=0, sticky="w", padx=14, pady=(0, 6))
    body = ttk.Frame(eqpage)
    body.grid(row=2, column=0, sticky="nsew", padx=14)
    body.columnconfigure(0, weight=1)
    body.rowconfigure(0, weight=1)
    curve = tk.Canvas(body, bg=PANEL, highlightthickness=0, height=120)
    curve.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
    sl = ttk.Frame(body)
    sl.grid(row=1, column=0, sticky="ew")
    scales, dblbls = [], []

    def draw_curve(ev=None):
        w, h = max(curve.winfo_width(), 50), max(curve.winfo_height(), 50)
        curve.delete("all")
        for db in (-12, -6, 0, 6, 12):
            y = h / 2 - db / 12 * (h / 2 - 8)
            curve.create_line(0, y, w, y, fill=T("#3b4256") if db == 0 else T("#242836"))
            curve.create_text(4, y - 7, text="%+d dB" % db if db else "0 dB", anchor="w", fill=DIM, font=("TkDefaultFont", 7))
        for fq in (50, 100, 500, 1000, 5000, 10000):
            x = w * math.log10(fq / 20.0) / 3.0
            curve.create_line(x, 0, x, h, fill=T("#242836"))
            curve.create_text(x + 3, h - 8, text=("%dk" % (fq // 1000)) if fq >= 1000 else str(fq), anchor="w", fill=DIM, font=("TkDefaultFont", 7))
        fr = np.geomspace(20, 20000, 160)
        _, hh = signal.sosfreqz(master_sos(eq_vals), worN=fr, fs=SR)
        pts = []
        for fq, v in zip(fr, hh):
            db = max(-14.0, min(14.0, 20 * math.log10(abs(v) + 1e-9)))
            pts += [w * math.log10(fq / 20.0) / 3.0, h / 2 - db / 12 * (h / 2 - 8)]
        curve.create_line(*pts, fill=ACC, width=2, smooth=True)

    curve.bind("<Configure>", draw_curve)

    def eq_apply(save=False):
        dj.engine.meq.set_gains(eq_vals)
        for k, lb in enumerate(dblbls):
            lb.config(text="%+.0f dB" % eq_vals[k])
        draw_curve()
        if save:
            persist()
            cur = [round(v) for v in eq_vals]
            presetv.set(next((n for n, v in PRESETS.items() if v == cur), "Personalizado"))

    def eq_set(vals):
        for k, v in enumerate(vals):
            eq_vals[k] = float(v)
            scales[k].set(float(v))
        eq_apply(True)

    def make_slider(k, label):
        f = ttk.Frame(sl)
        f.grid(row=0, column=k, sticky="ns", padx=6)
        sl.columnconfigure(k, weight=1)
        lb = ttk.Label(f, text="%+.0f dB" % eq_vals[k], foreground=DESC)
        lb.pack()
        sc = ttk.Scale(f, from_=12, to=-12, orient="vertical", length=110, value=eq_vals[k],
                       command=lambda v, k=k: (eq_vals.__setitem__(k, round(float(v) * 2) / 2), eq_apply()))
        sc.pack(pady=2)
        sc.bind("<ButtonRelease-1>", lambda ev: eq_apply(True))
        sc.bind("<Double-Button-1>", lambda ev, k=k: (eq_vals.__setitem__(k, 0.0), sc.set(0.0), eq_apply(True)))
        ttk.Label(f, text=label).pack()
        scales.append(sc)
        dblbls.append(lb)

    for k, (_, _, lab) in enumerate(MASTER_BANDS):
        make_slider(k, lab)
    bar = ttk.Frame(eqpage)
    bar.grid(row=3, column=0, sticky="w", padx=14, pady=(8, 0))
    ttk.Label(bar, text="Preajuste:").pack(side="left")
    presetv = tk.StringVar(value="Plano")
    pc = ttk.Combobox(bar, values=list(PRESETS) + ["Personalizado"], textvariable=presetv, state="readonly", width=22)
    pc.pack(side="left", padx=6)
    pc.bind("<<ComboboxSelected>>", lambda ev: eq_set(PRESETS[presetv.get()]) if presetv.get() in PRESETS else None)
    ttk.Button(bar, text="Restablecer", command=lambda: eq_set([0] * 5)).pack(side="left", padx=6)
    ttk.Label(bar, text="(doble clic en un deslizador lo vuelve a 0)", foreground=DESC).pack(side="left", padx=6)
    presetv.set(next((n for n, v in PRESETS.items() if v == [round(x) for x in eq_vals]), "Personalizado"))

    def on_lid():
        dj.lid_mode = lidv.get(); persist()

    def on_max(*_):
        for g, v in maxv.items():
            try:
                dj.guest_max[g] = int(max(1, min(30, int(v.get()))))
            except ValueError:
                pass
        persist()

    lc = section(guestcfg, 0, "Notebook cerrada")
    option(lc, "Seguir sonando con la tapa cerrada", lidv,
           "Mientras hay una sesión con pedidos de invitados, cerrar la tapa no suspende la notebook y la pantalla se apaga sola. "
           "Al terminar, Windows vuelve a como lo tenías. " + guests.HEAT_WARNING, on_lid)
    mc = section(guestcfg, 1, "Duración máxima de un pedido (minutos)")
    ttk.Label(mc, text="Según el género de la sesión. Sirve para que no entren mixes ni videos con varias canciones.",
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(0, 6))
    mgrid = ttk.Frame(mc)
    mgrid.pack(anchor="w")
    for i, g in enumerate(guests.DEFAULT_MAX_MIN):
        r, c = i % 6, (i // 6) * 2
        ttk.Label(mgrid, text=PROFILES[g]["nombre"]).grid(row=r, column=c, sticky="w", padx=(0, 8), pady=2)
        sp = ttk.Spinbox(mgrid, from_=1, to=30, width=4, textvariable=maxv[g], command=on_max)
        sp.grid(row=r, column=c + 1, sticky="w", padx=(0, 22), pady=2)
        sp.bind("<FocusOut>", on_max)
        sp.bind("<Return>", on_max)

    def on_boost(*_):
        try:
            dj.guest_boost = int(max(0, min(90, int(boostv.get()))))
        except ValueError:
            pass
        persist()

    def on_host():
        dj.notify_host = hostv.get(); persist()

    def on_ntfy():
        if ntfyv.get() and not topicv.get():
            topicv.set(guests.new_ntfy_topic())
        dj.ntfy_on, dj.ntfy_topic = ntfyv.get(), topicv.get()
        persist()

    pc_ = section(reqcfg, 0, "Prioridad a los invitados")
    ttk.Label(pc_, text="Los temas pedidos por invitados y tus favoritos (★) tienen este % de ventaja para ser el próximo, "
              "pero solo si se mezclan bien con el que suena (tempo y tono parecidos). Los pedidos, además, tienen que ser del género de la fiesta. 0 = sin ventaja.",
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(0, 6))
    br = ttk.Frame(pc_)
    br.pack(anchor="w")
    bsp = ttk.Spinbox(br, from_=0, to=90, increment=5, width=4, textvariable=boostv, command=on_boost)
    bsp.pack(side="left")
    bsp.bind("<FocusOut>", on_boost)
    bsp.bind("<Return>", on_boost)
    ttk.Label(br, text="%").pack(side="left", padx=4)
    nc_ = section(reqcfg, 1, "Avisos de pedidos nuevos")
    option(nc_, "Aviso en esta compu (sin sonido)", hostv,
           "Parpadea la barra de tareas y se muestra en el botón Invitados cuando llega un pedido. Nunca suena ni corta la música. "
           "El celular de administrador puede sonar o vibrar si tocás «Activar avisos» en su panel.", on_host)
    option(nc_, "Avisar también al celular con la app ntfy", ntfyv,
           "Llega aunque el celular esté bloqueado. Instalá la app ntfy, suscribite al tema de abajo y listo. "
           "Necesita internet y el título del pedido pasa por ntfy.sh.", on_ntfy)
    ttk.Entry(nc_, textvariable=topicv, state="readonly", width=34).pack(anchor="w", padx=(24, 0))

    tab = {"v": "gen"}
    tbtn = {}

    def show_tab(name):
        tab["v"] = name
        cols.grid_forget()
        eqpage.grid_forget()
        savepg.grid_forget()
        guestcfg.grid_forget()
        reqcfg.grid_forget()
        {"gen": cols, "save": savepg, "eq": eqpage, "guest": guestcfg, "req": reqcfg}[name].grid(row=2, column=0, columnspan=2, sticky="nsew")
        for n, b in tbtn.items():
            b.state(["disabled"] if n == name else ["!disabled"])
        if name == "eq":
            root.after(50, draw_curve)

    for n, t in (("gen", "General"), ("save", "Guardado"), ("eq", "Ecualizador general"), ("guest", "Invitados"), ("req", "Pedidos")):
        tbtn[n] = ttk.Button(tabs, text=t, command=lambda n=n: show_tab(n))
        tbtn[n].pack(side="left", padx=2)
    show_tab("gen")

    # ---------- pantalla de invitados (beta): QR, pedidos esperando y link de administrador
    QRS = 220
    guestf = ttk.Frame(root)
    gtop = ttk.Frame(guestf)
    gtop.pack(fill="x", pady=(2, 4))
    ttk.Label(gtop, text="Invitados (beta)", font=fh1).pack(side="left", padx=4)
    ttk.Button(gtop, text="← Volver", command=lambda: show_guests(False)).pack(side="right", padx=4)

    def on_guests():
        dj.set_guests(guestv.get()); persist()

    ttk.Checkbutton(guestf, text="Dejar que los invitados pidan temas con un QR (se activa al apretar Iniciar)",
                    variable=guestv, command=on_guests).pack(anchor="w", padx=6)
    gbody = ttk.Frame(guestf)
    gbody.pack(fill="both", expand=True, pady=(6, 0))
    gbody.columnconfigure(1, weight=1)
    gbody.rowconfigure(0, weight=1)
    gl = ttk.Frame(gbody)
    gl.grid(row=0, column=0, sticky="n", padx=(6, 16))
    qrcap = ttk.Label(gl, text="QR para invitados", foreground=DIM, justify="center", wraplength=QRS)
    qrcap.pack(pady=(0, 4))
    qrc = tk.Canvas(gl, width=QRS, height=QRS, bg=T("#ffffff"), highlightthickness=0)
    qrc.pack()
    urlv = tk.StringVar()
    ttk.Label(gl, textvariable=urlv, foreground=DIM, wraplength=QRS, justify="center").pack(pady=(4, 2))

    def copy_text(t):
        if t:
            root.clipboard_clear()
            root.clipboard_append(t)
            dj.log("Link copiado")

    ttk.Button(gl, text="Copiar link para invitados", command=lambda: copy_text(urlv.get())).pack()
    gr = ttk.Frame(gbody)
    gr.grid(row=0, column=1, sticky="nsew")
    gr.rowconfigure(1, weight=1)
    gr.columnconfigure(0, weight=1)
    ttk.Label(gr, text="Pedidos esperando tu aprobación", font=fh2, foreground=ACC).grid(row=0, column=0, sticky="w")
    gtree = ttk.Treeview(gr, columns=("t", "c", "g", "d"), show="headings", height=5, selectmode="extended")
    for c, t, w in (("t", "Tema", 230), ("c", "Canal", 110), ("g", "Género", 90), ("d", "Dur.", 45)):
        gtree.heading(c, text=t)
        gtree.column(c, width=w, anchor="w" if c != "d" else "center")
    gtree.grid(row=1, column=0, sticky="nsew", pady=(4, 4))
    gbt = ttk.Frame(gr)
    gbt.grid(row=2, column=0, sticky="w")

    def decide_sel(ok):
        gs = dj.guest
        if gs is not None:
            for rid in gtree.selection():
                gs.decide(rid, ok)

    ttk.Button(gbt, text="✓ Aceptar", command=lambda: decide_sel(True)).pack(side="left", padx=(0, 6))
    ttk.Button(gbt, text="✗ Rechazar", command=lambda: decide_sel(False)).pack(side="left")
    ttk.Label(gr, text="Link de administrador (para aprobar desde el celular)", foreground=DIM).grid(row=3, column=0, sticky="w", pady=(10, 2))
    gar = ttk.Frame(gr)
    gar.grid(row=4, column=0, sticky="we")
    gar.columnconfigure(0, weight=1)
    adminv = tk.StringVar()
    adminent = ttk.Entry(gar, textvariable=adminv, show="•", state="readonly")
    adminent.grid(row=0, column=0, sticky="we")
    admin_vis = {"v": False}
    eye = ttk.Button(gar, text="👁", width=3, command=lambda: toggle_eye())
    eye.grid(row=0, column=1, padx=(6, 0))
    ttk.Button(gar, text="Copiar", command=lambda: copy_text(adminv.get())).grid(row=0, column=2, padx=(6, 0))
    mrow = ttk.Frame(gr)
    mrow.grid(row=5, column=0, sticky="we", pady=(8, 0))
    mrow.columnconfigure(1, weight=1)
    ttk.Label(mrow, text="Mensaje para los invitados:").grid(row=0, column=0, sticky="w")
    mentry = ttk.Entry(mrow, textvariable=msgv)
    mentry.grid(row=0, column=1, sticky="we", padx=6)

    def set_msg(ev=None):
        txt = re.sub(r"[\x00-\x1f\x7f]", " ", msgv.get()).strip()[:120]
        dj.guest_msg = saved["msg"] = txt
        msgv.set(txt)
        persist()
    mentry.bind("<Return>", set_msg)
    mentry.bind("<FocusOut>", set_msg)
    ttk.Button(mrow, text="Poner", command=set_msg).grid(row=0, column=2)

    def on_open():
        dj.guests_open = openv.get()
        dj.log("Pedidos de invitados " + ("abiertos" if dj.guests_open else "cerrados"))
    ttk.Checkbutton(gr, text="Pedidos abiertos (destildá para pausarlos sin cerrar la sesión)", variable=openv,
                    command=on_open).grid(row=6, column=0, sticky="w", pady=(4, 0))
    gstat = ttk.Label(gr, text="", foreground=DIM, wraplength=470, justify="left")
    gstat.grid(row=7, column=0, sticky="w", pady=(8, 0))
    gshown = {"key": None, "rows": None}

    def toggle_eye():
        admin_vis["v"] = not admin_vis["v"]
        adminent.config(show="" if admin_vis["v"] else "•")
        eye.config(text="🙈" if admin_vis["v"] else "👁")
        gshown["key"] = None

    def draw_qr(m):
        qrc.delete("all")
        n, q = len(m), 4
        cell = max(1, QRS // (n + 2 * q))
        off = (QRS - cell * (n + 2 * q)) // 2
        for y, row in enumerate(m):
            for x, v in enumerate(row):
                if v:
                    qrc.create_rectangle(off + (x + q) * cell, off + (y + q) * cell, off + (x + q + 1) * cell,
                                         off + (y + q + 1) * cell, fill=T("#000000"), outline="")

    def draw_text(t):
        qrc.delete("all")
        qrc.create_text(QRS // 2, QRS // 2, text=t, fill=T("#444444"), width=QRS - 30, justify="center", font=fh2)

    def host_alert(n):
        """Aviso solo visual (nada suena ni corta la música): parpadea la barra de tareas y se ve en el botón Invitados."""
        try:
            import ctypes
            ctypes.windll.user32.FlashWindow(int(root.wm_frame(), 16), True)
        except Exception:
            pass

    def refresh_guests():
        if dj.recent_dirty:
            dj.recent_dirty = False
            persist()
        if dj.guest_alerts:
            n = len(dj.guest_alerts)
            del dj.guest_alerts[:]
            host_alert(n)
        gs = dj.guest
        pend, tot = gs.counts() if gs is not None else (0, 0)
        guestbtn.config(text="👥 Invitados" + (" (%d)" % pend if pend else ""))
        if view["guests"]:
            key = (gs.guest_tok if gs is not None else None, admin_vis["v"], guestv.get())
            if key != gshown["key"]:
                gshown["key"] = key
                try:
                    if gs is None:
                        draw_text("Apretá Iniciar y acá aparece el QR" if guestv.get() else "Activá la casilla de arriba")
                        qrcap.config(text="QR para invitados", foreground=DIM)
                        urlv.set("")
                        adminv.set("")
                    elif admin_vis["v"]:
                        draw_qr(guests.qr_matrix(gs.admin_url))
                        qrcap.config(text="QR de ADMINISTRADOR\nno se lo muestres a los invitados", foreground=T("#ff8a8a"))
                        urlv.set(gs.guest_url)
                        adminv.set(gs.admin_url)
                    else:
                        draw_qr(guests.qr_matrix(gs.guest_url))
                        qrcap.config(text="QR para invitados", foreground=DIM)
                        urlv.set(gs.guest_url)
                        adminv.set(gs.admin_url)
                except Exception as ex:
                    draw_text("No pude dibujar el QR: %s" % ex)
            rows = gs.pending_list() if gs is not None else []
            sig = tuple((r["rid"], r.get("genre")) for r in rows)
            if sig != gshown["rows"]:
                gshown["rows"] = sig
                sel = set(gtree.selection())
                gtree.delete(*gtree.get_children())
                for r in rows:
                    gl_ = (r["genre_label"] + (" ⚠" if r.get("other") else "")) if r.get("genre_label") else "—"
                    gtree.insert("", "end", iid=r["rid"], values=(r["title"], r["channel"], gl_, guests.fmt_dur(r["duration"])))
                    if r["rid"] in sel:
                        gtree.selection_add(r["rid"])
            if gs is None:
                msg = ("Los pedidos se abren al apretar Iniciar y se cierran al Detener." if guestv.get()
                       else "Están apagados. Activá la casilla de arriba.")
            else:
                msg = "Sesión activa · %d pedidos, %d esperando. Los invitados tienen que estar en la misma red Wi-Fi." % (tot, pend)
                if gs.ip is None:
                    msg += "\nNo encontré una red local: conectá la compu al Wi-Fi o usá el hotspot del celular."
                if dj.guest_lid:
                    msg += "\n" + guests.HEAT_WARNING
            gstat.config(text=msg)
        root.after(700, refresh_guests)

    def show_guests(v):
        if v == view["guests"]:
            return
        if v:
            if view["settings"]:
                show_settings(False)
            mid.pack_forget()
            guestf.pack(fill="both", expand=True, padx=10, pady=4)
            gshown["key"], gshown["rows"] = None, None
        else:
            guestf.pack_forget()
            mid.pack(fill="both", expand=True, padx=10, pady=4)
        view["guests"] = v

    def show_numbers():
        s_ = dj.stats
        w = tk.Toplevel(root)
        w.title("Mis números")
        w.configure(bg=BG)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=20)
        f.pack()
        ttk.Label(f, text="Tus números con Mezclón", font=fh1, foreground=ACC).pack(anchor="w")
        ttk.Label(f, text="desde el %s" % s_.get("since", ""), foreground=DIM).pack(anchor="w", pady=(0, 10))
        ttk.Label(f, text=fmt_minutes(s_["seconds"]), font=fh1).pack(anchor="w")
        ttk.Label(f, text="de música sonando en total", foreground=DIM).pack(anchor="w", pady=(0, 8))
        for txt in ("%d sesiones" % s_["sessions"], "%d temas mezclados" % s_["tracks"],
                    "%d pedidos de invitados que sonaron" % s_["requests"],
                    "Sesión más larga: %s" % fmt_minutes(s_["longest"])):
            ttk.Label(f, text=txt).pack(anchor="w")
        gs_ = sorted(s_["genres"].items(), key=lambda kv: -kv[1])[:3]
        if gs_:
            ttk.Label(f, text="Lo que más pasaste", font=fh2, foreground=ACC2).pack(anchor="w", pady=(10, 2))
            for k, v in gs_:
                ttk.Label(f, text="%s · %s" % (genre_label(k), fmt_minutes(v))).pack(anchor="w")
        ttk.Label(f, text="Se suma solo y se guarda entre sesiones y actualizaciones.", foreground=DIM).pack(anchor="w", pady=(10, 8))
        ttk.Button(f, text="Cerrar", command=w.destroy).pack(anchor="e")

    def show_about():
        """Pantalla «Acerca de»: quién lo hizo, versión y licencia."""
        if party["on"]:
            return
        w = tk.Toplevel(root)
        w.title("Acerca de " + APP_NAME)
        w.configure(bg=BG)
        w.resizable(False, False)
        w.transient(root)
        try:
            logo = tk.PhotoImage(data=ICON_PNG)
            w._logo = logo
            tk.Label(w, image=logo, bg=BG).pack(pady=(18, 4))
        except Exception:
            pass
        name = tk.Frame(w, bg=BG)
        name.pack()
        for t, c in (("Mezcl", TXT), ("ó", ACC), ("n", ACC2)):
            tk.Label(name, text=t, fg=c, bg=BG, font=("TkDefaultFont", 22, "bold"), padx=0).pack(side="left")
        tk.Label(w, text="El DJ que mezcla solo", fg=DIM, bg=BG).pack()
        tk.Label(w, text="Versión %s" % __version__, fg=TXT, bg=BG).pack(pady=(10, 0))
        tk.Label(w, text="Creado por Nzzo", fg=ACC, bg=BG, font=("TkDefaultFont", 12, "bold")).pack(pady=(8, 0))
        tk.Label(w, text="© 2026 Nzzo · Licencia PolyForm Noncommercial 1.0.0\nUso no comercial.", fg=DIM, bg=BG,
                 justify="center").pack(pady=(6, 10))
        bt = tk.Frame(w, bg=BG)
        bt.pack(pady=(0, 16))

        def open_site():
            import webbrowser
            webbrowser.open("https://github.com/" + GITHUB_REPO)
        ttk.Button(bt, text="Página del proyecto", command=open_site).pack(side="left", padx=4)
        ttk.Button(bt, text="Cerrar", style="Accent.TButton", command=w.destroy).pack(side="left", padx=4)
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + (root.winfo_width() - w.winfo_width()) // 2,
                               root.winfo_rooty() + (root.winfo_height() - w.winfo_height()) // 3))
        w.bind("<Escape>", lambda e: w.destroy())
        try:
            w.grab_set()
        except Exception:
            pass

    def show_settings(v):
        view["settings"] = v
        if v:
            if view["guests"]:
                show_guests(False)
            refresh_cache()
            mid.pack_forget()
            setf.pack(fill="both", expand=True, padx=10, pady=4)
            cfgbtn.config(text="← Volver")
        else:
            setf.pack_forget()
            mid.pack(fill="both", expand=True, padx=10, pady=4)
            cfgbtn.config(text="⚙ Configuración")

    # ---------- dibujo de la mesa
    vu = [[0.0, 0.0], [0.0, 0.0]]     # nivel suavizado [izquierda, derecha] de cada deck

    def knob(cx, cy, r, gain, color, label):
        gx.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#242836", outline="#3b4256", width=2)
        val = min(1.0, max(0.0, 0.5 * gain))
        a = math.radians(225 - 270 * val)
        gx.create_line(cx, cy, cx + (r - 3) * math.cos(a), cy - (r - 3) * math.sin(a),
                       fill=color, width=3, capstyle="round")
        gx.create_text(cx, cy + r + 8, text=label, fill=D_DIM, font=("TkDefaultFont", 7))

    def draw_deck(side, x0, deck, role, tele_g, level, eng):
        col = D_SIDE[side]
        m = side == 1                      # el deck 2 es el espejo del 1: disco a la derecha, datos a la izquierda

        def X(v):
            return x0 + (350 - v if m else v)
        an = "e" if m else "w"
        gx.create_rectangle(x0, 8, x0 + 350, 292, fill=D_PANEL, outline=blend(col, "#2a2f3d", 0.7), width=1)
        for k in range(10):                # degradé sutil del color del deck en la parte de arriba
            gx.create_rectangle(x0 + 1, 10 + k * 6, x0 + 349, 16 + k * 6, fill=blend(col, D_PANEL, 0.86 + 0.14 * k / 10), outline="")
        gx.create_rectangle(x0, 8, x0 + 350, 10, fill=col, outline="")
        gx.create_text(X(12), 22, text="DECK %d" % (side + 1), fill=col, anchor=an,
                       font=("TkDefaultFont", 9, "bold"))
        cx, cy, R = X(120), 156, 92
        gx.create_oval(cx - R, cy - R, cx + R, cy + R, fill="#0a0b0f", outline="#2a2f3d", width=2)
        for rr in (80, 68, 56, 44):
            gx.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline="#171a22")
        if deck is None:
            gx.create_oval(cx - 30, cy - 30, cx + 30, cy + 30, fill="#20232d", outline="")
            gx.create_text(cx, cy, text="vacío", fill=D_DIM)
            vu[side] = [v * 0.8 for v in vu[side]]
            return
        playing = not (role == "nxt" and (eng.trans is None or eng.trans.tf < 0))
        ang = (deck.pos / SR * 200.0) if playing else 0.0
        for k in (0, 180):
            a = math.radians(-ang + k)
            gx.create_line(cx + 34 * math.cos(a), cy + 34 * math.sin(a),
                           cx + (R - 6) * math.cos(a), cy + (R - 6) * math.sin(a),
                           fill="#cfd3df" if k == 0 else "#4a5062", width=3)
        gx.create_oval(cx - 30, cy - 30, cx + 30, cy + 30, fill=col, outline="")
        gx.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=D_BG, outline="")
        i = deck.t.info
        title = deck.t.entry.title
        gx.create_text(X(12), 40, text=(title[:44] + "…") if len(title) > 45 else title, fill=D_TXT,
                       anchor=an, font=("TkDefaultFont", 10, "bold"))
        bpm = i.bpm * max(deck.rate, 0.0)
        tx = X(250)
        gx.create_text(tx, 86, text="%.1f" % bpm, fill=col, font=("TkDefaultFont", 26, "bold"))
        gx.create_text(tx, 112, text="BPM", fill=D_DIM, font=("TkDefaultFont", 8))
        pitch = (deck.rate - 1) * 100
        gx.create_text(tx, 132, text="%+.1f %%" % pitch, fill=D_TXT, font=("TkDefaultFont", 10))
        gx.create_text(tx, 154, text="%s / %s" % (fmt(deck.pos / SR), fmt(i.dur)), fill=D_DIM)
        sync_on = bool(eng.tele.get("sync")) and eng.trans is not None
        cue_on = role == "nxt" and eng.trans is None
        for j, (lab, on) in enumerate((("SYNC", sync_on), ("CUE", cue_on))):
            y = 182 + j * 30
            gx.create_rectangle(tx - 32, y, tx + 32, y + 22, fill=col if on else "#222633", outline="")
            gx.create_text(tx, y + 11, text=lab, fill=D_BG if on else D_DIM, font=("TkDefaultFont", 9, "bold"))
        # VU estéreo: una barra por canal (L y R), mismo estilo de segmentos
        for ch in (0, 1):
            vu[side][ch] = max(level[ch], vu[side][ch] * 0.82)
            lit = int(min(1.0, vu[side][ch] * 1.3) * 14)
            bx = x0 + (16 if m else 300) + ch * 20
            for sg in range(14):
                y = 262 - sg * 14
                c = col if sg < 9 else ("#ffd23b" if sg < 12 else "#ff4d4d")
                gx.create_rectangle(bx, y, bx + 14, y + 10, fill=c if sg < lit else "#20232d", outline="")
            gx.create_text(bx + 7, 283, text="LR"[ch], fill=D_DIM, font=("TkDefaultFont", 7))

    def draw_table():
        eng = dj.engine
        cv.delete("all")
        gx.fit(cv.winfo_width(), cv.winfo_height())
        decks = {}
        if eng.cur is not None:
            decks[eng.cur.side] = (eng.cur, "cur")
        if eng.nxt is not None:
            decks[eng.nxt.side] = (eng.nxt, "nxt")
        tele = eng.tele
        cs = eng.cur.side if eng.cur is not None else 0
        gains = {cs: tele.get("ga", (1, 1, 1)), 1 - cs: tele.get("gb", (0, 0, 0))}
        levels = {cs: tele.get("la", (0.0, 0.0)), 1 - cs: tele.get("lb", (0.0, 0.0))}
        for side, x0 in ((0, 12), (1, 538)):
            d = decks.get(side)
            draw_deck(side, x0, d[0] if d else None, d[1] if d else None, gains.get(side), levels.get(side, (0.0, 0.0)), eng)
        # mixer
        mx = 450
        gx.create_rectangle(374, 8, 526, 292, fill="#161922", outline="#2a2f3d")
        name = tele.get("move", "")
        recent = time.time() - tele.get("move_t", 0) < 10 or eng.trans is not None
        label, lcol = (name, "#ffd23b") if (name and recent) else ("MESA LISTA", D_DIM)
        if dj.paused:
            label, lcol = "PAUSA", "#ff7a3b"
        gx.create_text(mx, 26, text=label, fill=lcol,
                       font=("TkDefaultFont", 9, "bold"), width=140)
        fxl = tele.get("fx", "")
        gx.create_text(mx, 46, text=("● " + fxl) if fxl else "", fill="#ff7a3b", font=("TkDefaultFont", 8, "bold"))
        for ci, side in enumerate((0, 1)):
            x = 412 + ci * 76
            g = gains.get(side, (0, 0, 0)) if side in decks else (1, 1, 1)
            for ri, (lab, gi) in enumerate((("HI", 2), ("MID", 1), ("LOW", 0))):
                knob(x, 84 + ri * 52, 17, g[gi], D_SIDE[side], lab)
        # crossfader
        pos = tele.get("xf", 0.0)
        pos = pos if cs == 0 else 1 - pos
        if eng.cur is None:
            pos = 0.5
        gx.create_line(396, 258, 504, 258, fill="#3b4256", width=6, capstyle="round")
        hx = 396 + 108 * pos
        gx.create_rectangle(hx - 8, 244, hx + 8, 272, fill="#d9dde8", outline="#8a91a3")
        gx.create_line(hx, 246, hx, 270, fill="#10121a", width=2)
        gx.create_text(mx, 282, text="CROSSFADER", fill=D_DIM, font=("TkDefaultFont", 7))

    def refresh_table():
        try:
            draw_table()
        except Exception:
            pass
        root.after(40, refresh_table)

    def refresh_list():
        pbtn.config(text="▶ Reanudar" if dj.paused else "⏸ Pausar")
        sync_list()
        eng = dj.engine
        try:
            if abs(float(vol.get()) - eng.volume) > 0.012:        # el celular también mueve el volumen
                vol.set(eng.volume)
            gi = (["auto"] + list(PROFILES)).index(dj.genre_sel)
            if genre.current() != gi:
                genre.current(gi)
        except Exception:
            pass
        if dj.stats_dirty and time.time() - saved["stats"] > 20:
            dj.stats_dirty = False
            saved["stats"] = time.time()
            save_stats(dj.stats)
        if dj.guest_msg != saved["msg"]:                          # mensaje cambiado desde el celular
            saved["msg"] = dj.guest_msg
            msgv.set(dj.guest_msg)
            persist()
        if openv.get() != dj.guests_open:
            openv.set(dj.guests_open)
        cur = eng.cur
        msg = dj.message if time.time() - dj.message_t < 8 else ""
        if cur and not msg:
            if eng.trans is not None:
                msg = "Mezclando con: " + eng.nxt.t.entry.title
            elif eng.nxt is not None and eng.plan is not None:
                msg = "Siguiente: %s  ·  %s en %s" % (eng.nxt.t.entry.title, MOVES[eng.plan.move]["nombre"].title(),
                                                     fmt((eng.plan.mix_src - cur.pos) / SR / max(cur.rate, 0.1)))
        if dj.rec.active:
            recbtn.config(text="■ %s" % fmt(dj.rec.seconds))
            msg = ("● REC  " + msg) if msg else "● Grabando el set..."
        else:
            recbtn.config(text="● Grabar")
        if party["on"]:
            msg = "🔒 MODO FIESTA  " + msg
        if dj.panic_on:
            msg = "⏸ PAUSA DE EMERGENCIA  (Ctrl+P o desde el celular para volver)"
        status.config(text=msg)
        root.after(300, refresh_list)

    def row_vals(e):
        mark = ("★ " if e.fav else "") + ("👥 " if e.guest else "") + ("🔇 " if e.muted else "")
        title = mark + e.title + (" · pidió %s" % e.who if e.guest and e.who else "")
        st_ = e.status
        if e in dj.queue and st_ in ("listo", "tocada"):
            st_ = "en fila #%d" % (dj.queue.index(e) + 1)
        elif e.muted:
            st_ = "silenciada"
        return (title, PROFILES[e.genre]["nombre"] if e.info else "", "%.1f" % e.info.bpm if e.info else "", st_)

    def sort_key(e):
        c = sortst["col"]
        if c == "t":
            return e.title.lower()
        if c == "g":
            return (PROFILES[e.genre]["nombre"] if e.info else "~").lower()
        if c == "b":
            return e.info.bpm if e.info else 9999.0
        order = ["sonando", "siguiente", "listo", "en cola", "tocada", "error"]
        return order.index(e.status) if e.status in order else 9

    def sync_list():
        """Pone la lista en pantalla: marcas, filtro, orden elegido y favoritos guardados."""
        for e in dj.entries:                                       # favoritos: se recuerdan entre sesiones
            if not hasattr(e, "_favseen"):
                e.fav = e.fav or any(k in favset for k in e.keys())
                e._favseen = e.fav
            elif e.fav != e._favseen:
                e._favseen = e.fav
                ks = sorted(e.keys(), key=lambda k: (not k.startswith(("yt:", "f:")), k))
                for k in e.keys():
                    favset.discard(k)
                if e.fav and ks:
                    favset.add(ks[0])
                persist()
        ids = {e.id: e for e in dj.entries}
        for iid in tree.get_children(""):
            if iid not in ids:
                tree.delete(iid)
        q = filterv.get().strip().lower()
        vis = [e for e in dj.entries if not q or q in e.title.lower() or q in (e.who or "").lower()]
        if sortst["col"]:
            vis.sort(key=sort_key, reverse=sortst["rev"])
        shown = set()
        for i, e in enumerate(vis):
            vals = row_vals(e)
            if tree.exists(e.id):
                if tree.item(e.id, "values") != tuple(str(v) for v in vals):
                    tree.item(e.id, values=vals)
                if tree.parent(e.id) != "" or tree.index(e.id) != i:
                    tree.move(e.id, "", i)
            else:
                tree.insert("", i, iid=e.id, values=vals)
            shown.add(e.id)
        for e in dj.entries:
            if e.id not in shown and tree.exists(e.id):
                tree.detach(e.id)

    def refresh_now():
        try:
            sync_list()
        except Exception:
            import traceback; traceback.print_exc()

    # ---- grabar el set
    def toggle_rec():
        if dj.rec.active:
            dj.stop_recording()
        else:
            dj.start_recording()

    # ---- modo fiesta: bloquea los controles (nada se pausa ni se cambia sin querer) y evita la suspensión
    def _widgets(w):
        yield w
        for c in w.winfo_children():
            yield from _widgets(c)

    def set_party(on):
        if on == party["on"]:
            return
        party["on"] = on
        if on:
            if view["settings"]:
                show_settings(False)
            party["saved"] = []
            for w in _widgets(root):
                if w is partybtn or not isinstance(w, (ttk.Button, ttk.Checkbutton, ttk.Combobox, ttk.Scale)):
                    continue
                try:
                    if "disabled" not in w.state():
                        w.state(["disabled"])
                        party["saved"].append(w)
                except Exception:
                    pass
            partybtn.config(text="🔓 Mantené 3 s")
            ok = keep_awake(True)
            dj.log("Modo fiesta activo: controles bloqueados" + (" y equipo sin suspender" if ok else ""))
        else:
            for w in party["saved"]:
                try:
                    w.state(["!disabled"])
                except Exception:
                    pass
            party["saved"] = []
            partybtn.config(text="🔒 Modo fiesta")
            keep_awake(False)
            dj.log("Modo fiesta terminado")

    def party_click():
        if party["swallow"]:                 # al soltar el botón después de desbloquear, no se vuelve a bloquear
            party["swallow"] = False
            return
        set_party(True)

    def party_press(ev):
        if not party["on"]:
            return
        party["t0"] = time.time()
        party_tick()

    def party_tick():
        if not party["on"] or party["t0"] <= 0:
            return
        left = 3.0 - (time.time() - party["t0"])
        if left <= 0:
            party["t0"] = 0.0
            party["swallow"] = True
            set_party(False)
            return
        partybtn.config(text="🔓 Seguí… %d" % math.ceil(left))
        party["after"] = root.after(150, party_tick)

    def party_release(ev):
        party["t0"] = 0.0
        if party["swallow"]:
            root.after(80, lambda: party.__setitem__("swallow", False))
        if party["after"]:
            root.after_cancel(party["after"])
            party["after"] = None
        if party["on"]:
            partybtn.config(text="🔓 Mantené 3 s")

    partybtn.bind("<ButtonPress-1>", party_press, add="+")
    partybtn.bind("<ButtonRelease-1>", party_release, add="+")

    # ---- atajos de teclado (no funcionan en modo fiesta ni mientras escribís en una casilla)
    SHORTCUTS = [("Espacio", "Pausar / reanudar"), ("N", "Mezclar ya"), ("S", "Saltar el próximo (el DJ elige otro)"),
                 ("F", "Favorito (★) en la selección"), ("M", "Silenciar / volver a sonar la selección"),
                 ("Intro", "Tocar a continuación el tema elegido"), ("Ctrl + F", "Buscar en la lista"),
                 ("Ctrl + ↑ / ↓", "Subir / bajar el volumen"), ("Ctrl + P", "Pausa de emergencia (baja a cero y pausa)"),
                 ("Supr", "Quitar de la lista"), ("F11", "Pantalla completa"), ("F1", "Esta ayuda")]

    def typing():
        w = root.focus_get()
        return w is not None and w.winfo_class() in ("TEntry", "Entry", "TSpinbox", "TCombobox", "Text")

    def key(fn):
        def run(ev):
            if party["on"] or typing():
                return None
            fn()
            return "break"
        return run

    def vol_step(d):
        dj.set_volume(dj.engine.volume + d)

    def show_keys():
        messagebox.showinfo("Atajos de teclado", "\n".join("%-14s %s" % kv for kv in SHORTCUTS))

    root.bind("<space>", key(lambda: dj.pause()))
    root.bind("<n>", key(lambda: dj.mix_now()))
    root.bind("<s>", key(lambda: dj.skip_next()))
    root.bind("<f>", key(act_fav))
    root.bind("<m>", key(act_mute))
    root.bind("<Return>", key(act_next))
    root.bind("<Control-f>", lambda ev: (fentry.focus_set(), "break")[-1] if not party["on"] else None)
    root.bind("<Control-Up>", lambda ev: (vol_step(0.05), "break")[-1] if not party["on"] else None)
    root.bind("<Control-Down>", lambda ev: (vol_step(-0.05), "break")[-1] if not party["on"] else None)
    root.bind("<Control-p>", lambda ev: (dj.panic_toggle(), "break")[-1] if not party["on"] else None)
    root.bind("<F1>", lambda ev: show_keys())
    tree.bind("<space>", key(lambda: dj.pause()))          # el Treeview usaría la barra para otra cosa

    # ---- arrastrar archivos o carpetas a la ventana
    def on_drop(ev):
        if party["on"]:
            return
        paths = [p for p in root.tk.splitlist(ev.data) if p]
        folders = [p for p in paths if os.path.isdir(p)]
        files = [p for p in paths if os.path.isfile(p) and p.lower().endswith(tuple(AUDIO_EXT))]
        n = sk = 0
        for d in folders:
            a, b = dj.add_folder(d)
            n, sk = n + a, sk + b
        if files:
            a, b = dj.add_files(files)
            n, sk = n + a, sk + b
        if folders or files:
            dj.log(dj._summary(n, sk))
        else:
            dj.log("Eso no parece música: arrastrá archivos de audio o carpetas")

    if DND_FILES is not None:
        try:
            for w in (root, tree, cv):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", on_drop)
        except Exception:
            pass

    def on_close():
        if party["on"]:
            dj.log("Modo fiesta activo: mantené apretado el botón 3 segundos para salir")
            return
        dj.stop()
        save_stats(dj.stats)
        keep_awake(False, None)
        guests.lid_mode_off(DATA_DIR)
        root.destroy()

    # ---- la interfaz crece con la ventana (letras, botones y filas) y F11 alterna pantalla completa
    import tkinter.font as tkfont
    base_fonts = {}
    for n in ("TkDefaultFont", "TkHeadingFont", "TkTextFont", "TkMenuFont"):
        try:
            base_fonts[n] = tkfont.nametofont(n).cget("size")
        except Exception:
            pass
    ui = {"f": 1.0, "job": None}

    def apply_ui_scale():
        ui["job"] = None
        f = max(1.0, min(root.winfo_width() / 920.0, root.winfo_height() / 760.0, 2.4))
        f = round(f * 10) / 10
        if f == ui["f"]:
            return
        ui["f"] = f
        for n, sz in base_fonts.items():
            try:
                tkfont.nametofont(n).configure(size=(1 if sz >= 0 else -1) * max(6, int(round(abs(sz) * f))))
            except Exception:
                pass
        st.configure("Treeview", rowheight=int(22 * f))
        st.configure("TButton", padding=int(5 * f))
        try:
            b = abs(base_fonts["TkDefaultFont"])
            fh1.configure(size=max(8, int(round(b * f * hbase["f1"]))))
            fh2.configure(size=max(8, int(round(b * f * hbase["f2"]))))
        except Exception:
            pass
        for c, w in (("g", 110), ("b", 70), ("s", 130)):
            tree.column(c, width=int(w * f), stretch=False)

    def on_resize(ev):
        if ev.widget is root and ui["job"] is None:
            ui["job"] = root.after(120, apply_ui_scale)

    def set_fullscreen(v):
        try:
            root.attributes("-fullscreen", v)
        except Exception:
            pass

    root.minsize(900, 600)
    root.bind("<Configure>", on_resize)
    root.bind("<F11>", lambda ev: set_fullscreen(not bool(root.attributes("-fullscreen"))))
    root.bind("<Escape>", lambda ev: set_fullscreen(False) if root.attributes("-fullscreen") else (show_settings(False), show_guests(False)))

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh_table()
    refresh_list()
    refresh_guests()
    root.after(300, maybe_show_notes)
    if updv.get():                                                     # al abrir: librerías y programa, todo junto
        root.after(800, lambda: start_updates(False))
    root.mainloop()


def selftest(out=None):
    """Prueba rápida sin ventana ni audio real: librerías, análisis, mezcla completa, ecualizador general y guardado.
    Sirve para comprobar que todo funciona (también la usan las actualizaciones de librerías). Código de salida 0 = todo bien."""
    import tempfile
    import traceback
    from scipy.io import wavfile
    lines, ok = ["Mezclon %s" % __version__], True
    try:
        assert __version__ in novedades.NOTES, "falta la entrada de %s en novedades.py" % __version__
        import scipy
        lines.append("numpy %s, scipy %s" % (np.__version__, scipy.__version__))
        try:
            import sounddevice
            lines.append("sounddevice %s" % sounddevice.__version__)
        except Exception as ex:                                   # en Windows PortAudio viene con el paquete
            lines.append("sounddevice no disponible: %s" % ex)
            if os.name == "nt":
                raise
        lines.append("ffmpeg: %s" % os.path.basename(ffmpeg_exe()))
        assert os.path.exists(ffmpeg_exe()) or shutil.which(ffmpeg_exe()), "no encuentro ffmpeg"
        import yt_dlp  # noqa: F401
        try:
            import tkinterdnd2  # noqa: F401
            lines.append("tkinterdnd2 ok")
        except Exception:
            lines.append("tkinterdnd2 no disponible (se puede usar igual, sin arrastrar y soltar)")
        assert T("#19e6ff") == "#19e6ff" and fmt_minutes(3725) == "1 h 02 min"
        assert load_stats()["seconds"] >= 0
        lines.append("yt-dlp %s" % ytdlp_version())
        tmp = tempfile.mkdtemp(prefix="mezclon_test_")

        def song(bpm, secs, path, kick):
            n = int(secs * SR)
            y = np.zeros(n)
            t = np.arange(int(0.25 * SR)) / SR
            kk = np.sin(2 * np.pi * (kick + 80 * np.exp(-t * 30)) * t) * np.exp(-t * 12)
            k, P = 0, 60.0 / bpm
            while k * P / 2 < secs - 0.3:
                i = int(k * P / 2 * SR)
                if k % 2 == 0:
                    m = min(len(kk), n - i)
                    y[i:i + m] += kk[:m]
                k += 1
            tt = np.arange(n) / SR
            y += 0.1 * np.sin(2 * np.pi * 220 * tt)
            y = (y / np.abs(y).max() * 0.7).astype(np.float32)
            wavfile.write(path, SR, np.stack([y, y], 1))

        A, B = os.path.join(tmp, "a.wav"), os.path.join(tmp, "b.wav")
        song(126, 40, A, 55)
        song(124, 40, B, 90)
        prof = dict(PROFILES["general"])
        prof["max_play"], prof["moves"] = 12, {"eq_blend": 1}

        class _E:
            title = "prueba"

        ta = TrackData(_E(), analyze(A, prof), decode(A, SR, 2))
        tb = TrackData(_E(), analyze(B, prof), decode(B, SR, 2))
        assert 110 < ta.info.bpm < 140, "BPM mal detectado: %s" % ta.info.bpm
        def mezclar(pr, rec=None, eq=True):
            eng = Engine()
            if eq:
                eng.meq.set_gains([3, 0, -2, 0, 4])
            eng.rec = rec
            eng.start(ta)
            eng.queue_next(tb, pr)
            peak, total = 0.0, 0
            while total < 90 * SR:
                blk = eng.render(1024)
                total += 1024
                assert np.isfinite(blk).all(), "salida con NaN"
                peak = max(peak, float(np.abs(blk).max()))
                if eng.cur is not None and eng.cur.t is tb and eng.trans is None:
                    break
            assert eng.cur is not None and eng.cur.t is tb, "la mezcla no terminó (%s)" % list(pr["moves"])
            assert 0.05 < peak <= 1.0, "nivel fuera de rango: %.3f" % peak
            return peak

        peak = mezclar(prof)
        lines.append("mezcla completa OK (pico %.2f)" % peak)
        for mv in ("slow_fade", "quick_swap", "lp_open", "bass_swap", "filter_blend"):
            pr = dict(prof, moves={mv: 1})
            mezclar(pr, eq=False)
        lines.append("mezclas nuevas OK (fundido suave, cambio rápido, entrada con filtro)")
        # sonoridad parejas y tonalidad
        assert abs(ta.info.loud - tb.info.loud) < 6 and np.isfinite(ta.info.gain), "sonoridad rara"
        lines.append("volumen: %.1f y %.1f (ganancias %.2f / %.2f)" % (ta.info.loud, tb.info.loud, ta.info.gain, tb.info.gain))
        # pedidos de invitados: QR y servidor local (con un buscador de mentira)
        import urllib.request
        gs = guests.GuestSession(lambda: 5, lambda r: True, search_fn=lambda q, n: [
            dict(id="abcdefghijk", title="Artista - Tema (Official Audio)", channel="Artista", duration=200)])
        gs.start()
        try:
            assert len(guests.qr_matrix(gs.guest_url)) > 20, "QR vacío"
            with urllib.request.urlopen("http://127.0.0.1:%d/g/%s/" % (gs.port, gs.guest_tok), timeout=10) as r:
                assert r.status == 200, "la página de invitados no abre"
            r = gs.search("127.0.0.1", "artista tema")
            assert r["ok"] and len(r["results"]) == 1, "la búsqueda de invitados no devolvió nada"
            assert gs.request("127.0.0.1", "abcdefghijk", "Mica")["ok"] and gs.decide("1", True), "el pedido no se aprobó"
        finally:
            gs.stop()
        assert classify_text("Artista - Tema (Bachata)") == "bachata" and classify_text("Artista - Tema remix") is None, "género de pedidos"
        assert not guests.ntfy_push("../mal", "x"), "tema de ntfy sin validar"
        lines.append("invitados OK (QR, servidor local, pedido, aprobación y género)")
        # grabación del set
        rec = Recorder()
        rec.start(os.path.join(tmp, "sets"))
        rec.add_track("prueba A")
        mezclar(prof, rec=rec)
        rpath = rec.stop()
        assert rpath and os.path.getsize(rpath) > 20000, "la grabación quedó vacía"
        assert os.path.exists(os.path.splitext(rpath)[0] + " - temas.txt"), "falta la lista de temas"
        lines.append("grabación OK (%s, %.0f s)" % (human(os.path.getsize(rpath)), rec.seconds))
        mp3 = os.path.join(tmp, "t.mp3")
        transcode_mp3(A, mp3, 128, "prueba")
        assert os.path.getsize(mp3) > 1000, "no se pudo guardar el mp3"
        lines.append("guardado mp3 OK (%s)" % human(os.path.getsize(mp3)))
        shutil.rmtree(tmp, ignore_errors=True)
    except Exception:
        ok = False
        lines.append("FALLÓ:\n" + traceback.format_exc())
    text = "\n".join(lines) + ("\nTODO BIEN" if ok else "")
    if out:
        with open(out, "w", encoding="utf8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        k = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[k + 1] if len(sys.argv) > k + 1 else None))
    run_gui()
