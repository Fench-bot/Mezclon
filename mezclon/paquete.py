"""Lista con canciones en un solo archivo (.mezclon): así viaja entre la PC y el celular, o entre dos celulares.

Es un zip sin comprimir (el audio ya está comprimido) con `lista.json`, `audio/001.m4a…` y, si hay, `portada.jpg`.
Al abrir uno se desconfía de todo: tamaños máximos, nombres internos fijos y nunca se escribe usando un nombre que venga de adentro.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile

from .i18n import tr
from .media import ffmpeg_exe, safe_name

EXT = ".mezclon"
SIRVEN = (".mp3", ".m4a", ".aac", ".wav", ".flac")     # lo que el iPhone reproduce sin convertir
MAX_TEMAS = 1000
MAX_TEMA = 300 * 1024 * 1024
MAX_TOTAL = 4 * 1024 ** 3
_VID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_AUDIO = re.compile(r"^audio/\d{3,4}\.(mp3|m4a|aac|wav|flac|ogg|opus|webm|mp4|aif|aiff)$")


def para_celular(ruta, carpeta, n):
    """El mismo archivo si el celular lo puede leer; si no, una copia en m4a dentro de `carpeta`."""
    if ruta.lower().endswith(SIRVEN):
        return ruta
    dst = os.path.join(carpeta, "%04d.m4a" % n)
    kw = {"creationflags": 0x08000000 | 0x00004000} if os.name == "nt" else {}
    p = subprocess.run([ffmpeg_exe(), "-y", "-v", "error", "-nostdin", "-i", ruta, "-vn", "-map", "0:a:0",
                        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", dst],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    if p.returncode or not os.path.isfile(dst):
        raise RuntimeError(tr("no se pudo convertir"))
    return dst


def crear(destino, nombre, desc, temas, portada=b"", avance=None, cancelado=lambda: False):
    """temas: [(título, id de YouTube o "", función que devuelve la ruta del audio)].
    Devuelve (cuántos entraron, [títulos que fallaron])."""
    malos, lista = [], []
    tmp = tempfile.mkdtemp(prefix="mz-paq-")
    parcial = destino + ".part"
    try:
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_STORED, allowZip64=False) as z:
            for i, (titulo, vid, ruta_de) in enumerate(temas[:MAX_TEMAS], 1):
                if cancelado():
                    raise RuntimeError(tr("cancelado"))
                if avance:
                    avance(i - 1, len(temas), titulo)
                try:
                    ruta = para_celular(ruta_de(), tmp, i)
                    dentro = "audio/%03d%s" % (i, os.path.splitext(ruta)[1].lower())
                    if not _AUDIO.match(dentro) or os.path.getsize(ruta) > MAX_TEMA:
                        raise ValueError
                    if z.fp.tell() + os.path.getsize(ruta) > MAX_TOTAL - 1024 * 1024:
                        raise ValueError
                    z.write(ruta, dentro)
                    lista.append({"f": dentro, "t": str(titulo)[:150], "y": vid if _VID.match(vid or "") else ""})
                    if ruta.startswith(tmp):
                        os.remove(ruta)
                except Exception:
                    malos.append(titulo)
            if not lista:
                raise RuntimeError(tr("No pude preparar ninguna canción de la lista"))
            if portada:
                z.writestr("portada.jpg", portada)
            z.writestr("lista.json", json.dumps({"app": "mezclon", "v": 1, "n": str(nombre)[:60], "d": str(desc or "")[:200], "t": lista},
                                                ensure_ascii=False))
        os.replace(parcial, destino)
        if avance:
            avance(len(temas), len(temas), "")
        return len(lista), malos
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.exists(parcial):
            try:
                os.remove(parcial)
            except OSError:
                pass


def leer(ruta):
    """Valida y devuelve {'nombre','desc','temas':[{'f','t','y'}],'portada': bytes}. Lanza ValueError con un mensaje claro."""
    mal = tr("Ese archivo no es una lista de Mezclón o está dañado")
    try:
        with zipfile.ZipFile(ruta) as z:
            tam = {i.filename: i.file_size for i in z.infolist()}
            if tam.get("lista.json", 10 ** 9) > 1_000_000 or sum(tam.values()) > MAX_TOTAL:
                raise ValueError(mal)
            d = json.loads(z.read("lista.json").decode("utf-8"))
            if d.get("app") != "mezclon" or d.get("v") != 1:
                raise ValueError(mal)
            temas = []
            for it in d["t"][:MAX_TEMAS]:
                f = str(it.get("f") or "")
                if _AUDIO.match(f) and 0 < tam.get(f, 0) <= MAX_TEMA:
                    y = str(it.get("y") or "")
                    temas.append({"f": f, "t": " ".join(str(it.get("t") or "").split())[:150] or "Tema", "y": y if _VID.match(y) else ""})
            portada = z.read("portada.jpg") if 0 < tam.get("portada.jpg", 0) <= 2_000_000 else b""
    except (OSError, KeyError, TypeError, AttributeError, zipfile.BadZipFile, UnicodeDecodeError, ValueError):
        raise ValueError(mal) from None
    if not temas:
        raise ValueError(mal)
    return {"nombre": " ".join(str(d.get("n") or "").split())[:60] or "Lista recibida",
            "desc": " ".join(str(d.get("d") or "").split())[:200], "temas": temas, "portada": portada}


def _copiar(z, dentro, destino):
    with z.open(dentro) as a, open(destino + ".part", "wb") as b:
        shutil.copyfileobj(a, b, 256 * 1024)
    os.replace(destino + ".part", destino)


def recibir(ruta, bib, listas, carpeta_propias, carpeta_datos, avance=None):
    """Guarda una lista recibida. Los temas de YouTube van a la caché y quedan como lista en la Biblioteca;
    los demás se copian a `carpeta_propias/<nombre>`. Devuelve {'lista': nombre o "", 'yt': n, 'archivos': [rutas]}."""
    d = leer(ruta)
    vids, archivos = [], []
    os.makedirs(bib.cache, exist_ok=True)
    carpeta = os.path.join(carpeta_propias, safe_name(d["nombre"]) or "Lista")
    with zipfile.ZipFile(ruta) as z:
        for i, it in enumerate(d["temas"], 1):
            if avance:
                avance(i - 1, len(d["temas"]), it["t"])
            ext = os.path.splitext(it["f"])[1]
            vid = it["y"]
            if vid:
                if bib.cached_path(vid) is None:
                    _copiar(z, it["f"], os.path.join(bib.cache, vid + ext))
                    with open(os.path.join(bib.cache, vid + ".title"), "w", encoding="utf8") as f:
                        f.write(it["t"])
                bib.upsert(vid, it["t"])
                vids.append(vid)
            else:
                os.makedirs(carpeta, exist_ok=True)
                base = safe_name(it["t"]) or "Tema %d" % i
                dst, n = os.path.join(carpeta, base + ext), 2
                while os.path.exists(dst) and os.path.getsize(dst) != z.getinfo(it["f"]).file_size:
                    dst, n = os.path.join(carpeta, "%s (%d)%s" % (base, n, ext)), n + 1
                if not os.path.exists(dst):
                    _copiar(z, it["f"], dst)
                archivos.append(dst)
    nombre = ""
    if vids:
        nombre, n = d["nombre"], 2
        while nombre in listas.items and listas.get(nombre) != vids:
            nombre, n = "%s (%d)" % (d["nombre"][:54], n), n + 1
        nombre = listas.put(nombre, vids)
        cover = ""
        if d["portada"][:3] == b"\xff\xd8\xff":
            os.makedirs(carpeta_datos, exist_ok=True)
            cover = os.path.join(carpeta_datos, "lista-%s.jpg" % vids[0])
            with open(cover, "wb") as f:
                f.write(d["portada"])
        listas.set_meta(nombre, desc=d["desc"], cover=cover)
    return {"lista": nombre, "yt": len(vids), "archivos": archivos}
