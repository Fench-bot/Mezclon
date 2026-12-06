"""Biblioteca de música: carpeta con una subcarpeta por género, búsqueda de esa carpeta en pendrives y exportación a un pendrive."""
import os
import sys
import glob
import shutil
import string
import threading

from .i18n import tr
from .portable import MUSIC_NAME, MARK, APP_DIR, PORTABLE, library_default
from .profiles import PROFILES, AUDIO_EXT

README_NAME = "LEEME.txt"
README = ("Mezclón - carpeta de música\r\n"
          "===========================\r\n\r\n"
          "Poné tus canciones (mp3, mp4, wav, flac...) en la carpeta del género que corresponda.\r\n"
          "En Mezclón, tocá «Mi música»: lee todas las carpetas y usa el nombre de cada una para saber el género.\r\n"
          "Podés crear carpetas nuevas adentro; si no sabés el género, ponelas en «Otros».\r\n\r\n"
          "Para llevarla a otra compu: copiá esta carpeta entera a un pendrive. En la otra compu, con Mezclón\r\n"
          "instalado, tocá «Mi música» y la encuentra sola.\r\n\r\n"
          "English: put your songs in the folder of their genre, then press \"Mi música\" (My music) in Mezclón.\r\n")
SKIP_DIRS = {"datos", "__pycache__", "update"}


def genre_folders():
    """[(clave, nombre de carpeta)]: una por género, más «Otros». Los nombres son siempre en español para que se reconozcan."""
    out = []
    for k, v in PROFILES.items():
        if k == "general":
            continue
        out.append((k, v["nombre"].replace("/", "-")))
    out.append(("general", "Otros"))
    return out


def create_structure(parent):
    """Crea «Música Mezclón» con una carpeta por género dentro de `parent`. Devuelve la ruta. Si ya existe, no pisa nada."""
    root = os.path.join(parent, MUSIC_NAME)
    os.makedirs(root, exist_ok=True)
    for _, name in genre_folders():
        os.makedirs(os.path.join(root, name), exist_ok=True)
    readme = os.path.join(root, README_NAME)
    if not os.path.exists(readme):
        try:
            with open(readme, "w", encoding="utf8", newline="") as f:
                f.write(README)
        except OSError:
            pass
    return root


def count_audio(root, limit=20000):
    n = 0
    for _, _, files in os.walk(root):
        n += sum(1 for f in files if f.lower().endswith(AUDIO_EXT))
        if n >= limit:
            break
    return n


def drive_roots():
    """Raíces donde puede haber un pendrive o disco extra (letras de unidad en Windows; /media, /mnt y /run/media en el resto)."""
    if sys.platform.startswith("win"):
        return [c + ":\\" for c in string.ascii_uppercase if os.path.isdir(c + ":\\")]
    out = []
    for pat in ("/media/*", "/media/*/*", "/mnt/*", "/run/media/*/*", "/Volumes/*"):
        out += [p for p in glob.glob(pat) if os.path.isdir(p)]
    return out


def find_libraries(extra_roots=()):
    """Carpetas «Música Mezclón» que ya existen en los discos y pendrives conectados (o al lado del programa)."""
    cands = [library_default()] + [os.path.join(r, MUSIC_NAME) for r in list(extra_roots) + drive_roots()]
    seen, out = set(), []
    for c in cands:
        try:
            k = os.path.normcase(os.path.realpath(c))
            if k not in seen and os.path.isdir(c):
                seen.add(k)
                out.append(c)
        except OSError:
            pass
    return out


def resolve_root(saved):
    """Carpeta de música que corresponde usar: en modo portátil la que está al lado del programa; si no, la guardada (si existe)."""
    if PORTABLE and os.path.isdir(library_default()):
        return library_default()
    if saved and os.path.isdir(saved):
        return saved
    return None


def open_folder(path):
    """Abre una carpeta en el Explorador. Devuelve True si pudo."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)                                      # noqa: S606 (solo Windows)
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", path])
        else:
            import subprocess
            subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Exportar a un pendrive
# ---------------------------------------------------------------------------
def _files(top, only_audio=False):
    for root, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if only_audio and not f.lower().endswith(AUDIO_EXT):
                continue
            yield os.path.join(root, f)


def export_plan(dest, program=True, music=True, copy_music=False, music_root=None, app_dir=None):
    """Cuánto hay que copiar: {'files': [(origen, destino)], 'bytes': n}. No toca el disco de destino."""
    app_dir = app_dir or APP_DIR
    items = []
    if program:
        top = os.path.join(dest, "Mezclon")
        for f in _files(app_dir):
            items.append((f, os.path.join(top, os.path.relpath(f, app_dir))))
    if music and copy_music and music_root and os.path.isdir(music_root):
        top = os.path.join(dest, MUSIC_NAME)
        for f in _files(music_root, only_audio=True):
            items.append((f, os.path.join(top, os.path.relpath(f, music_root))))
    total = 0
    for s, d in items:
        try:
            total += os.path.getsize(s)
        except OSError:
            pass
    return dict(files=items, bytes=total)


def export_to_drive(dest, program=True, music=True, copy_music=False, music_root=None, config_files=(), app_dir=None,
                    progress=None, cancel=None):
    """Copia a `dest` (la raíz del pendrive, por ejemplo E:\\):
       - program: la carpeta del programa → dest/Mezclon, con portable.txt (modo portátil) y, si hay `config_files`
         [(origen, nombre)], su configuración y minutos dentro de dest/Mezclon/datos;
       - music: la carpeta «Música Mezclón» con una subcarpeta por género, fuera de la del programa;
       - copy_music: además, copia las canciones de `music_root` conservando sus carpetas.
       progress(fraccion, texto). Devuelve dict(ok, copied, skipped, errors, music, program)."""
    app_dir = app_dir or APP_DIR
    res = dict(ok=False, copied=0, skipped=0, errors=[], music=None, program=None)
    if not os.path.isdir(dest):
        res["errors"].append(tr("No encuentro el destino: %s") % dest)
        return res
    plan = export_plan(dest, program, music, copy_music, music_root, app_dir)
    try:
        free = shutil.disk_usage(dest).free
    except OSError:
        free = None
    if free is not None and plan["bytes"] > free - (50 << 20):
        res["errors"].append(tr("No hay lugar: hacen falta %d MB y hay %d MB libres") % (plan["bytes"] >> 20, free >> 20))
        return res
    n, done = max(1, len(plan["files"])), 0
    for s, d in plan["files"]:
        if cancel is not None and cancel.is_set():
            res["errors"].append(tr("Cancelado"))
            return res
        try:
            os.makedirs(os.path.dirname(d), exist_ok=True)
            if os.path.exists(d) and os.path.getsize(d) == os.path.getsize(s) and os.path.getmtime(d) >= os.path.getmtime(s) - 2:
                res["skipped"] += 1                                     # ya estaba igual
            else:
                shutil.copy2(s, d)
                res["copied"] += 1
        except OSError as ex:
            res["errors"].append("%s: %s" % (os.path.basename(s), ex))
        done += 1
        if progress is not None and (done % 8 == 0 or done == n):
            progress(done / n, tr("Copiando %d de %d") % (done, n))
    if program:
        top = os.path.join(dest, "Mezclon")
        try:
            os.makedirs(top, exist_ok=True)
            with open(os.path.join(top, MARK), "w", encoding="utf8", newline="") as f:
                f.write("Modo portátil de Mezclón: la configuración y los minutos se guardan en la carpeta «datos» de esta carpeta.\r\n"
                        "Borrá este archivo para que Mezclón vuelva a guardar todo en la compu donde se use.\r\n")
            if config_files:
                data = os.path.join(top, "datos")
                os.makedirs(data, exist_ok=True)
                for src, name in config_files:
                    if os.path.isfile(src):
                        shutil.copy2(src, os.path.join(data, name))
            res["program"] = top
        except OSError as ex:
            res["errors"].append(str(ex))
    if music:
        try:
            res["music"] = create_structure(dest)
        except OSError as ex:
            res["errors"].append(str(ex))
    res["ok"] = not res["errors"]
    if progress is not None:
        progress(1.0, tr("Listo"))
    return res


def export_async(*a, done=None, **k):
    """export_to_drive en un hilo; done(resultado) se llama al terminar."""
    def run():
        try:
            r = export_to_drive(*a, **k)
        except Exception as ex:
            r = dict(ok=False, copied=0, skipped=0, errors=[str(ex)], music=None, program=None)
        if done is not None:
            done(r)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def portable_config_files(config_path, stats_path, tmpdir):
    """Config y minutos para llevar al pendrive. Las carpetas de esta compu no sirven allá: se saca la ruta de música y de guardado
    (en modo portátil se usan las que están al lado del programa)."""
    import json
    out = []
    try:
        with open(config_path, encoding="utf8") as f:
            data = json.load(f)
        for k in ("music_root", "save_dir", "last_check", "seen_version"):
            data.pop(k, None)
        data["setup_done"] = True
        p = os.path.join(tmpdir, "config.json")
        with open(p, "w", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        out.append((p, "config.json"))
    except (OSError, ValueError):
        pass
    if os.path.isfile(stats_path):
        out.append((stats_path, "stats.json"))
    return out
