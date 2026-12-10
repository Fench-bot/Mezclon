"""Resumen de la sesión («Wrapped»): se junta mientras suena la fiesta y se muestra al apretar Detener.

SessionLog anota lo que pasó; summary() lo convierte en números; render_cards() dibuja las tarjetas
(imágenes) con Pillow para mostrarlas en la ventana y guardarlas como PNG para compartir.
"""
import os
import time
import datetime

from .i18n import tr
from .util import read_json, write_json
from .constants import DATA_DIR
from .profiles import MOVES

LAST_PATH = os.path.join(DATA_DIR, "last_session.json")
MIN_SECONDS = 30.0            # una sesión más corta que esto no muestra resumen


class SessionLog:
    def __init__(self):
        self.t0 = time.time()
        self.tracks = []              # un dict por tema que sonó, en orden
        self.by_id = {}
        self.moves = {}               # técnica de mezcla -> veces
        self.skips = 0
        self.paused_s = 0.0

    def track(self, entry, genre, bpm):
        d = dict(title=entry.title, who=entry.who if entry.guest else "", guest=bool(entry.guest),
                 genre=genre, bpm=float(bpm) if bpm else 0.0, secs=0.0, t=time.time())
        self.tracks.append(d)
        self.by_id[entry.id] = d

    def tick(self, entry, dt):
        d = self.by_id.get(entry.id) if entry is not None else None
        if d is not None:
            d["secs"] += dt

    def move(self, key):
        if key in MOVES:
            self.moves[key] = self.moves.get(key, 0) + 1

    def summary(self, reqs=None, now=None):
        """reqs: lista de pedidos de invitados (dicts con status y name) o None si no hubo invitados."""
        now = now or time.time()
        tr_ = [t for t in self.tracks if t["secs"] >= 1.0]
        music = sum(t["secs"] for t in tr_)
        genres = {}
        for t in tr_:
            genres[t["genre"]] = genres.get(t["genre"], 0.0) + t["secs"]
        top_g = sorted(genres.items(), key=lambda kv: -kv[1])[:5]
        bpms = [t["bpm"] for t in tr_ if t["bpm"] > 0]
        moves = sorted(self.moves.items(), key=lambda kv: -kv[1])
        s = dict(
            version=1, date=datetime.date.fromtimestamp(self.t0).isoformat(),
            start=datetime.datetime.fromtimestamp(self.t0).strftime("%H:%M"),
            end=datetime.datetime.fromtimestamp(now).strftime("%H:%M"),
            wall=max(0.0, now - self.t0), music=music, tracks=len(tr_),
            longest=max(tr_, key=lambda t: t["secs"])["title"] if tr_ else "",
            genres=[[g, round(v, 1)] for g, v in top_g], bars=[round(t["secs"]) for t in tr_][-40:],
            top_tracks=[[t["title"], round(t["secs"])] for t in sorted(tr_, key=lambda t: -t["secs"])[:5]],
            mixes=sum(self.moves.values()), moves=[[k, n] for k, n in moves[:3]],
            bpm_min=min(bpms) if bpms else 0.0, bpm_max=max(bpms) if bpms else 0.0,
            bpm_avg=sum(bpms) / len(bpms) if bpms else 0.0,
            skips=self.skips, guest_tracks=sum(1 for t in tr_ if t["guest"]),
            asked=None)
        if reqs is not None:
            names = {}
            for q in reqs:
                n = (q.get("name") or "").strip()
                if n:
                    names[n] = names.get(n, 0) + 1
            top = sorted(names.items(), key=lambda kv: (-kv[1], kv[0].lower()))
            st = [q.get("status", "") for q in reqs]
            s["asked"] = dict(total=len(reqs), approved=sum(1 for x in st if x.startswith("aceptado")),
                              rejected=sum(1 for x in st if x == "rechazado"),
                              people=len(names), top=[list(x) for x in top[:3]])
        s["title"] = headline(s)             # en español; se traduce al mostrarlo (tr)
        return s


def daypart(s):
    """Momento del día en que empezó la sesión: mañana, tarde o noche (para no decir «noche» a las 2 de la tarde)."""
    try:
        h = int(str(s.get("start", "21"))[:2])
    except ValueError:
        h = 21
    return "mañana" if 6 <= h < 12 else "tarde" if 12 <= h < 19 else "noche"


_TITLES = {"noche": ("Una noche a todo ritmo", "Una noche larga"), "tarde": ("Una tarde a todo ritmo", "Una tarde larga"),
           "mañana": ("Una mañana a todo ritmo", "Una mañana larga")}
_TICKET = {"noche": "TICKET DE LA NOCHE", "tarde": "TICKET DE LA TARDE", "mañana": "TICKET DE LA MAÑANA"}
_RHYTHM = {"noche": "el ritmo de la noche", "tarde": "el ritmo de la tarde", "mañana": "el ritmo de la mañana"}
PRESETS = ("auto", "solo")                  # auto = fiesta o juntada; solo = escuchando música uno solo (para subir a historias)
TEXT_KEYS = ("title", "ticket", "thanks", "rhythm")
TEXT_MAX = {"title": 40, "ticket": 26, "thanks": 26, "rhythm": 30}


def default_texts(s, preset="auto"):
    """Textos que lleva el resumen, en español y sin traducir (el título ya viene de headline)."""
    if preset == "solo":
        return dict(title="Mi sesión de música", ticket="TICKET DE LA SESIÓN", thanks="GRACIAS POR ESCUCHAR", rhythm="el ritmo de mi sesión")
    d = daypart(s)
    return dict(title=headline(s), ticket=_TICKET[d], thanks="GRACIAS POR LA FIESTA" if d == "noche" else "GRACIAS POR LA JUNTADA", rhythm=_RHYTHM[d])


def texts(s):
    """Textos finales del resumen: los de siempre (traducidos) y, encima, lo que la persona haya escrito."""
    base = {k: tr(v) for k, v in default_texts(s, s.get("preset", "auto")).items()}
    for k, v in (s.get("texts") or {}).items():
        if k in base and isinstance(v, str) and v.strip():
            base[k] = v.strip()[:TEXT_MAX[k]]
    return base


def headline(s):
    """Título de la sesión según cómo fue (una frase corta, no una lista)."""
    a = s.get("asked") or {}
    h = s["music"] / 3600.0
    t_fast, t_long = _TITLES[daypart(s)]
    if a.get("approved", 0) >= 5 and s["tracks"] and s["guest_tracks"] / s["tracks"] >= 0.4:
        return "Una fiesta democrática"
    if h >= 4:
        return "Una maratón"
    if s["bpm_avg"] >= 125 and s["tracks"] >= 4:
        return t_fast
    if h >= 1.5:
        return t_long
    if s["tracks"] >= 3:
        return "Una juntada tranquila"
    return "Una sesión cortita"


def fmt_hm(sec):
    m = int(round(sec / 60.0))
    if m >= 60:
        return "%d h %02d min" % (m // 60, m % 60)
    return "%d min" % m


def save_last(s):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        write_json(LAST_PATH, s)
    except Exception:
        pass


def load_last():
    try:
        d = read_json(LAST_PATH)
        return d if isinstance(d, dict) and d.get("version") == 1 else None
    except Exception:
        return None


def has_summary(s):
    return bool(s) and s.get("music", 0) >= MIN_SECONDS and s.get("tracks", 0) >= 1


# ---------------------------------------------------------------------------
# Tarjetas (imágenes): los pósters se dibujan en posters.py
# ---------------------------------------------------------------------------
W, H = 1080, 1920


def render_cards(s):
    """Lista de imágenes PIL (una por tarjeta, formato vertical 9:16). Las tarjetas sin datos se omiten."""
    from . import posters
    return posters.render_all(s)


def join_cards(cards, gap=0):
    """Todas las tarjetas en una sola imagen vertical."""
    from PIL import Image
    im = Image.new("RGB", (W, len(cards) * (H + gap)), (13, 14, 32))
    for i, c in enumerate(cards):
        im.paste(c, (0, i * (H + gap)))
    return im
