"""Actualizaciones (solo versiones estables): librerías y programa."""
import os
import json
import sys
import subprocess
import re
import shutil
from concurrent.futures import ThreadPoolExecutor


from .i18n import tr
from .constants import DATA_DIR
from .libs import ACTIVE_LIBS, LIBS, LIBS_DIR, _bundled_version, _lib_entries, is_stable, ver_tuple
from .util import read_json, write_json
from .version import __version__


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
        raise RuntimeError(tr("La descarga no coincide con su huella SHA-256"))
    os.replace(part, dest)
    return h.hexdigest()


def _safe_extract(zf, dest):
    root = os.path.realpath(dest)
    for m in zf.namelist():
        target = os.path.realpath(os.path.join(dest, m))
        if target != root and not target.startswith(root + os.sep):
            raise RuntimeError(tr("Archivo con ruta sospechosa en el zip: ") + m)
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


# programa principal (dj.py), una carpeta arriba del paquete; se usa al probar librerías nuevas desde el código fuente
LAUNCHER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dj.py")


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
        return set(read_json(os.path.join(UPDATE_DIR, "rechazadas.json")))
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
            errs.append(tr("Mezclón: %s") % str(ex_)[:50])
    return {"app": app, "libs": libs, "errors": errs}


def can_self_install():
    return os.name == "nt" and is_frozen() and os.path.isfile(os.path.join(install_dir(), "Mezclon.exe"))


def describe_updates(u):
    lines = []
    if u["app"]:
        lines.append(tr("Mezclón %s (ahora tenés la %s)") % (u["app"][0], __version__))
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
            log(tr("Descargando %s %s...") % (l["name"], l["new"]))
            pf = prog.step(1, tr("Descargando %s %s") % (l["name"], l["new"]))
            whl = os.path.join(UPDATE_DIR, l["filename"])
            _download(l["url"], whl, l["sha256"], timeout=180, progress=pf)
            dest = os.path.join(trial, "%s-%s" % (l["mod"], l["new"]))
            try:
                with zipfile.ZipFile(whl) as z:
                    _safe_extract(z, dest)
            finally:
                os.remove(whl)
            if not (os.path.isdir(os.path.join(dest, l["mod"])) or os.path.isfile(os.path.join(dest, l["mod"] + ".py"))):
                raise RuntimeError(tr("El paquete de %s descargado está incompleto") % l["name"])
        log(tr("Probando las librerías nuevas..."))
        prog.step(1, tr("Probando las librerías nuevas"))
        out = os.path.join(UPDATE_DIR, "prueba.txt")
        cmd = [sys.executable, "--selftest", out] if is_frozen() else [sys.executable, LAUNCHER, "--selftest", out]
        env = dict(os.environ, MEZCLON_LIBS_TRY=trial)
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        try:
            rc = subprocess.run(cmd, env=env, timeout=300, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, **kw).returncode
        except Exception:
            rc = -1
        if rc != 0:
            bad = _rejected() | {"%s-%s" % (l["name"], l["new"]) for l in libs}
            write_json(os.path.join(UPDATE_DIR, "rechazadas.json"), sorted(bad))
            raise RuntimeError(tr("Las librerías nuevas no pasaron la prueba; sigo con las actuales"))
        os.makedirs(LIBS_DIR, exist_ok=True)
        write_json(os.path.join(LIBS_DIR, "meta.json"), {"app": __version__})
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
        raise RuntimeError(tr("El Release %s no trae el zip y su SHA256SUMS.txt") % ver)
    prog = prog or Progress(None, 1.0)
    d = os.path.join(UPDATE_DIR, ver)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    prog.step(0.3, tr("Verificando la versión %s") % ver)
    sums = os.path.join(d, "SHA256SUMS.txt")
    _download(assets["SHA256SUMS.txt"], sums)
    want = None
    with open(sums, encoding="utf8", errors="ignore") as sf:
        sums_lines = sf.readlines()
    for line in sums_lines:
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == ZIP_NAME:
            want = parts[0]
    if not want:
        raise RuntimeError(tr("SHA256SUMS.txt no incluye ") + ZIP_NAME)
    zp = os.path.join(d, ZIP_NAME)
    _download(assets[ZIP_NAME], zp, want, timeout=300, progress=prog.step(4.7, tr("Descargando Mezclón %s") % ver))
    prog.step(1.0, tr("Instalando los archivos nuevos"))
    files = os.path.join(d, "files")
    with zipfile.ZipFile(zp) as z:
        _safe_extract(z, files)
    if not os.path.isfile(os.path.join(files, "Mezclon.exe")):
        raise RuntimeError(tr("El zip descargado no trae Mezclon.exe"))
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
        log(tr("Descargando Mezclón %s...") % u["app"][0])
        stage = stage_app_update(u["app"][0], u["app"][1], prog)
    if progress:
        progress(1.0, "Listo")
    return stage


# Windows: CREATE_NO_WINDOW (sin ventana) + CREATE_NEW_PROCESS_GROUP (sigue vivo cuando Mezclón se cierra).
# OJO: NO usar DETACHED_PROCESS junto con cmd.exe: cmd se abre en una consola nueva y visible (la ventana negra).
WIN_HIDDEN = 0x08000000 | 0x00000200


def write_update_script(src_files, dst_dir, work_dir, relaunch=None):
    """Script de Windows que espera a que Mezclón se cierre, copia los archivos nuevos encima (sin borrar nada),
    limpia y vuelve a abrir el programa. Corre oculto: no muestra ninguna ventana."""
    bat = os.path.join(UPDATE_DIR, "instalar_actualizacion.bat")
    log = os.path.join(UPDATE_DIR, "actualizacion.log")
    txt = ("@echo off\r\n"
           "REM Mezclon %s - instalador de actualizaciones (codigo abierto: mezclon/updater.py, write_update_script).\r\n"
           "REM Solo copia los archivos descargados sobre el programa y lo vuelve a abrir. No toca nada mas.\r\n"
           "ping -n 3 127.0.0.1 >nul\r\n") % __version__       # espera ~2 s a que se cierre (timeout falla sin teclado)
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
        subprocess.Popen(["cmd", "/c", bat], creationflags=WIN_HIDDEN, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["sh", "-c", 'sleep 2; exec "$@"', "sh"] + cmd, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def verify_copy():
    """¿Este programa es el oficial? Compara la huella de Mezclon.exe con la que el autor publicó en el Release de
    esta misma versión. Devuelve (estado, texto) con estado 'ok', 'mal' o 'na' (no se pudo comparar)."""
    from urllib.parse import quote
    from .legal import EXE_NAME, sha256_file
    if not is_frozen():
        return "na", tr("Estás usando el código fuente, no el .exe oficial: no hay huella para comparar.")
    try:
        mine = sha256_file(sys.executable)
    except OSError as ex:
        return "na", tr("No pude leer el programa: %s") % str(ex)[:60]
    url = "%s/%s/releases/download/v%s/SHA256SUMS.txt" % (WEB_BASE, GITHUB_REPO, quote(__version__))
    try:
        txt = _get_text(url, timeout=10)
    except Exception as ex:
        return "na", tr("No pude consultar la huella oficial (¿hay internet?): %s") % str(ex)[:60]
    want = None
    for line in txt.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == EXE_NAME:
            want = parts[0].lower()
    if not want:
        return "na", tr("Esa versión no publicó la huella del programa.")
    if want == mine.lower():
        return "ok", tr("Es la copia oficial de la versión %s (huella %s…).") % (__version__, mine[:12])
    return "mal", tr("Esta copia NO coincide con la oficial de la versión %s: fue modificada o está dañada. Bajala de la página del proyecto.") % __version__
