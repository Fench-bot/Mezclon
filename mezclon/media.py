"""Audio: decodificar, descargar de YouTube, cortes de SponsorBlock, guardar y caché."""
import os
import subprocess
import re
import shutil
import time
from urllib.parse import urlparse, parse_qs

import numpy as np

from .i18n import tr
from .constants import CACHE
from . import net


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
        kw["creationflags"] = 0x08000000 | 0x00004000  # sin ventana de consola, con prioridad un poco menor (no corta el audio en vivo)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    if not p.stdout:
        raise RuntimeError(tr("No pude decodificar el audio: ") + p.stderr.decode("utf8", "ignore")[-200:])
    a = np.frombuffer(p.stdout, dtype=np.float32)
    a = a[: len(a) // ch * ch]
    return a.copy() if ch == 1 else a.reshape(-1, ch).copy()


_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})")
_PARTIAL = (".part", ".ytdl", ".temp", ".title", ".json")


def cached_download(url):
    """(ruta, título, id) si ese video ya está completo en la caché (así no se usa internet); si no, None."""
    m = _ID_RE.search(url or "")
    if not m or not os.path.isdir(CACHE):
        return None
    vid = m.group(1)
    for f in os.listdir(CACHE):
        if f.startswith(vid + ".") and not f.endswith(_PARTIAL):
            path = os.path.join(CACHE, f)
            try:
                if os.path.getsize(path) < 50_000:
                    continue
                with open(os.path.join(CACHE, vid + ".title"), encoding="utf8") as t:
                    return path, t.read().strip() or url, vid
            except OSError:
                continue
    return None


class Cancelled(Exception):
    pass


def download_youtube(url, progress=None, cancel=None):
    """Baja el audio de un video de YouTube a la caché. Con internet lenta baja la versión liviana; usa tiempos máximos y reintentos.
    progress(fracción 0-1 o None), cancel() -> True para abandonar."""
    cached = cached_download(url)
    if cached:
        return cached
    import yt_dlp
    os.makedirs(CACHE, exist_ok=True)
    t0 = time.time()

    def hook(d):
        if cancel is not None and cancel():
            raise Cancelled()
        if d.get("status") == "downloading" and progress is not None:
            tot = d.get("total_bytes") or d.get("total_bytes_estimate")
            progress(d.get("downloaded_bytes", 0) / tot if tot else None)

    opts = {"format": net.audio_format(), "outtmpl": os.path.join(CACHE, "%(id)s.%(ext)s"),
            "noplaylist": True, "quiet": True, "no_warnings": True, "noprogress": True, "progress_hooks": [hook], **net.ydl_opts()}
    with net.make_ydl(yt_dlp, opts) as y:
        info = y.extract_info(url, download=True)
        path = y.prepare_filename(info)
    title, vid = (info.get("title") or url), info.get("id")
    try:
        net.record_speed(os.path.getsize(path), time.time() - t0)
        with open(os.path.join(CACHE, "%s.title" % vid), "w", encoding="utf8") as f:
            f.write(title)
    except OSError:
        pass
    return path, title, vid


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


class PlaylistError(Exception):
    """No se pudo leer una playlist. kind: private (privada o necesita cuenta), bot (YouTube pide verificar), missing (no existe o fue borrada),
    net (sin conexión), empty (no tiene videos), allhidden (todos sus videos son privados o borrados), other."""
    def __init__(self, kind, detail=""):
        super().__init__(kind + ": " + detail)
        self.kind, self.detail = kind, detail


def classify_yt_error(msg):
    t = (msg or "").lower()
    if "not a bot" in t or "confirm you" in t and "bot" in t:
        return "bot"
    if any(k in t for k in ("private", "sign in", "log in", "login", "members-only", "authentication", "cookies")):
        return "private"
    if any(k in t for k in ("does not exist", "not exist", "no longer available", "removed", "not found", "404")):
        return "missing"
    if any(k in t for k in ("timed out", "timeout", "unable to connect", "getaddrinfo", "connection", "network", "proxy", "unable to download")):
        return "net"
    return "other"


_HIDDEN_TITLES = ("[private video]", "[deleted video]", "[unavailable video]", "[video privado]", "[video eliminado]")


def playlist_candidates(url):
    """URLs a probar, en orden, y cuántos videos leer. Las «mezclas» (list=RD...) solo existen dentro de un video, no como playlist."""
    q = parse_qs(urlparse(url.strip()).query)
    lid = q["list"][0]
    vid = (q.get("v") or [None])[0]
    watch = "https://www.youtube.com/watch?v=%s&list=%s" % (vid, lid) if vid else None
    if lid.startswith(("RD", "UL")):
        return ([watch] if watch else ["https://www.youtube.com/playlist?list=" + lid]), 50
    out = ["https://www.youtube.com/playlist?list=" + lid]
    if watch:
        out.append(watch)
    return out, 300


def expand_playlist(url, limit=300):
    """Devuelve (título, [(url_video, título), ...], cantidad_oculta) sin descargar nada. Si no se puede, PlaylistError con el motivo."""
    import yt_dlp
    cands, lim = playlist_candidates(url)
    limit = min(limit, lim)
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True,
            "ignoreerrors": False, "playlistend": limit, **net.ydl_opts()}
    err, seen_hidden, title = None, 0, "Playlist"
    for pl_url in cands:
        try:
            with net.make_ydl(yt_dlp, opts) as y:
                info = y.extract_info(pl_url, download=False) or {}
        except Exception as ex:
            err = str(ex)
            continue
        items, hidden = [], 0
        for e in info.get("entries") or []:
            if not e:
                continue
            t = e.get("title") or ""
            if t.lower() in _HIDDEN_TITLES or e.get("availability") in ("private", "needs_auth"):
                hidden += 1
                continue
            u = e.get("url") or ""
            if not u.startswith("http"):
                if not e.get("id"):
                    continue
                u = "https://www.youtube.com/watch?v=" + e["id"]
            items.append((u, t or u))
        title = info.get("title") or title
        if items:
            return title, items, hidden
        seen_hidden += hidden
    if seen_hidden:
        raise PlaylistError("allhidden", str(seen_hidden))
    if err:
        raise PlaylistError(classify_yt_error(err), err.replace("ERROR: ", "")[:200])
    raise PlaylistError("empty")
