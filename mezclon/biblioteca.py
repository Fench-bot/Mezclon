"""Biblioteca permanente de links (como la de un reproductor): se acuerda de cada tema aunque cierres el programa.

La música no se guarda en la compu: de YouTube solo queda un archivo temporal en la caché, que se borra solo cuando se pasa del tope
elegido. Los temas marcados «offline» no se borran nunca de la caché."""
import json
import os
import re
import threading
import time

from .constants import CACHE
from .portable import DATA_DIR

BIB_PATH = os.path.join(DATA_DIR, "biblioteca.json")
_PARTIAL = (".part", ".ytdl", ".temp", ".title", ".json")
_ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})")
LIMITS_GB = (1, 2, 5, 10, 0)                      # 0 = sin límite


def video_id(url):
    m = _ID_RE.search(url or "")
    return m.group(1) if m else None


def url_for(vid):
    return "https://www.youtube.com/watch?v=" + vid


class Biblioteca:
    def __init__(self, path=BIB_PATH, cache=CACHE):
        self.path, self.cache = path, cache
        self.items = {}                 # id -> dict(id, title, added, last, plays, bpm, key, dur, pin)
        self._lock = threading.RLock()
        self._dirty = False
        self.load()

    # ---- guardado
    def load(self):
        try:
            with open(self.path, encoding="utf8") as f:
                d = json.load(f)
            self.items = {k: v for k, v in (d.get("items") or {}).items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            self.items = {}

    def save(self):
        with self._lock:
            if not self._dirty:
                return
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf8") as f:
                    json.dump({"v": 1, "items": self.items}, f, ensure_ascii=False)
                os.replace(tmp, self.path)
                self._dirty = False
            except OSError:
                pass

    # ---- temas
    def upsert(self, vid, title=None, **fields):
        if not vid:
            return None
        with self._lock:
            it = self.items.get(vid)
            if it is None:
                it = self.items[vid] = {"id": vid, "title": title or vid, "added": time.time(), "last": 0, "plays": 0,
                                        "bpm": 0, "key": "", "dur": 0, "pin": False}
            if title and (it["title"] in (vid, "") or title != it["title"]):
                it["title"] = title
            for k, v in fields.items():
                if v is not None:
                    it[k] = v
            self._dirty = True
        self.save()
        return it

    def touch(self, vid):
        with self._lock:
            it = self.items.get(vid)
            if it:
                it["plays"] = it.get("plays", 0) + 1
                it["last"] = time.time()
                self._dirty = True
        self.save()

    def remove(self, vids):
        with self._lock:
            for v in vids:
                self.items.pop(v, None)
                self._dirty = True
        self.save()

    def set_pin(self, vids, pin):
        with self._lock:
            for v in vids:
                if v in self.items:
                    self.items[v]["pin"] = bool(pin)
                    self._dirty = True
        self.save()

    def pinned(self):
        with self._lock:
            return [v for v, it in self.items.items() if it.get("pin")]

    def listing(self, query=""):
        q = (query or "").strip().lower()
        with self._lock:
            out = [dict(it) for it in self.items.values() if not q or q in it["title"].lower()]
        return sorted(out, key=lambda it: it["added"], reverse=True)

    # ---- caché
    def cached_path(self, vid):
        """Ruta del audio ya bajado de ese video (completo), o None."""
        try:
            for f in os.listdir(self.cache):
                if f.startswith(vid + ".") and not f.endswith(_PARTIAL):
                    p = os.path.join(self.cache, f)
                    if os.path.getsize(p) >= 50_000:
                        return p
        except OSError:
            pass
        return None

    def cache_bytes(self):
        tot = 0
        try:
            for f in os.listdir(self.cache):
                p = os.path.join(self.cache, f)
                if os.path.isfile(p):
                    tot += os.path.getsize(p)
        except OSError:
            pass
        return tot

    def pinned_paths(self):
        return {p for p in (self.cached_path(v) for v in self.pinned()) if p}

    def enforce(self, limit_bytes, keep=()):
        """Borra de la caché lo menos usado hasta entrar en el tope. No toca lo que está en la lista (keep) ni lo marcado offline.
        Devuelve los bytes liberados."""
        if not limit_bytes:
            return 0
        keep_ids = {os.path.basename(k).split(".")[0] for k in set(keep) | self.pinned_paths()}
        groups = {}                                    # id -> [último uso, bytes, archivos]
        try:
            for f in os.listdir(self.cache):
                p = os.path.join(self.cache, f)
                if not os.path.isfile(p):
                    continue
                vid = f.split(".")[0]
                g = groups.setdefault(vid, [0, 0, []])
                g[0] = max(g[0], os.path.getmtime(p), (self.items.get(vid) or {}).get("last", 0))
                g[1] += os.path.getsize(p)
                g[2].append(p)
        except OSError:
            return 0
        total, freed = sum(g[1] for g in groups.values()), 0
        for vid, (last, sz, files) in sorted(groups.items(), key=lambda kv: kv[1][0]):
            if total - freed <= limit_bytes:
                break
            if vid in keep_ids:
                continue
            for p in files:
                try:
                    os.remove(p)
                except OSError:
                    sz = 0
            freed += sz
        return freed


# ---- buscador de YouTube (se usa desde la ventana Biblioteca)
def fmt_dur(sec):
    if not sec:
        return "–"
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%d:%02d" % (m, s)


def normalize_results(entries):
    """De lo que devuelve yt-dlp a [{id, title, channel, dur}] solo con videos (sin canales ni playlists)."""
    out, seen = [], set()
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        vid = e.get("id") or ""
        if len(vid) != 11 or vid in seen or not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
            continue
        seen.add(vid)
        out.append({"id": vid, "title": (e.get("title") or vid).strip(), "channel": (e.get("channel") or e.get("uploader") or "").strip(),
                    "dur": int(e.get("duration") or 0)})
    return out


def search(query, n=15):
    """Busca en YouTube por nombre. Si el texto es un link de un video lo devuelve directo. Puede tirar excepciones de red."""
    from . import guests
    vid = guests.video_id_from_link(query)
    if vid:
        info = guests.yt_info("https://www.youtube.com/watch?v=" + vid) or {}
        return normalize_results([{**info, "id": vid}])
    return normalize_results(guests.yt_search(query, n))[:n]


THUMBS = os.path.join(os.path.dirname(BIB_PATH), "thumbs")
THUMBS_MAX = 1200                    # cantidad de portadas guardadas (cada una pesa ~10-20 KB)


def _prune_thumbs(folder, keep=THUMBS_MAX):
    try:
        fs = sorted((os.path.getmtime(os.path.join(folder, f)), f) for f in os.listdir(folder) if f.endswith((".png", ".jpg")))
        for _t, f in fs[:max(0, len(fs) - keep)]:
            os.remove(os.path.join(folder, f))
    except OSError:
        pass


_THUMB_NET = {"n": 0, "until": 0.0}


def thumb_png(vid, size=(96, 54), timeout=8, folder=None):
    """Portada del video como PNG (bytes), o None si no se pudo bajar. Queda guardada en disco: la segunda vez no usa internet."""
    import io
    import urllib.request
    folder = folder or THUMBS
    path = os.path.join(folder, "%s_%dx%d.png" % (vid, size[0], size[1])) if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid or "") else None
    if path:
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            pass
    src = os.path.join(folder, "%s_src.jpg" % vid) if path else None       # el original se baja UNA vez; los tamaños salen de él
    try:
        from PIL import Image
        raw = None
        if src:
            try:
                with open(src, "rb") as f:
                    raw = f.read()
            except OSError:
                pass
        if raw is None:
            if time.time() < _THUMB_NET["until"]:                           # varias fallas seguidas: se deja de intentar un rato
                return None
            req = urllib.request.Request("https://i.ytimg.com/vi/%s/mqdefault.jpg" % vid, headers={"User-Agent": "Mozilla/5.0"})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read()
                _THUMB_NET["n"] = 0
            except Exception:
                _THUMB_NET["n"] += 1
                if _THUMB_NET["n"] >= 3:
                    _THUMB_NET["until"] = time.time() + 120
                    _THUMB_NET["n"] = 0
                return None
            if src:
                try:
                    os.makedirs(folder, exist_ok=True)
                    with open(src, "wb") as f:
                        f.write(raw)
                except OSError:
                    pass
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im = im.resize(size, Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "PNG")
        data = b.getvalue()
    except Exception:
        return None
    if path:
        try:
            os.makedirs(folder, exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            _prune_thumbs(folder)
        except OSError:
            pass
    return data
