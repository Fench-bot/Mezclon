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
from .profiles import MOVES, genre_label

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
            genres=[[g, round(v, 1)] for g, v in top_g],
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


def headline(s):
    """Título de la sesión según cómo fue (una frase corta, no una lista)."""
    a = s.get("asked") or {}
    h = s["music"] / 3600.0
    if a.get("approved", 0) >= 5 and s["tracks"] and s["guest_tracks"] / s["tracks"] >= 0.4:
        return "Una fiesta democrática"
    if h >= 4:
        return "Una maratón"
    if s["bpm_avg"] >= 125 and s["tracks"] >= 4:
        return "Una noche a todo ritmo"
    if h >= 1.5:
        return "Una noche larga"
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
# Tarjetas (imágenes)
# ---------------------------------------------------------------------------
W, H = 1080, 1350
CY, MG, INK, DIM = (25, 230, 255), (255, 59, 212), (245, 247, 255), (170, 178, 205)
_FONTS = ["segoeuib.ttf", "seguisb.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
_FONTS_R = ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"]


def _font(size, bold=True):
    from PIL import ImageFont
    for name in (_FONTS if bold else _FONTS_R):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size)
    except Exception:
        return ImageFont.load_default()


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _bg(variant):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), (11, 13, 26))
    px = ImageDraw.Draw(im)
    c1, c2 = (CY, MG) if variant % 2 == 0 else (MG, CY)
    for y in range(H):                                     # degradé vertical muy oscuro con luz de color arriba y abajo
        t = y / (H - 1)
        glow = max(0.0, 1 - t / 0.45) * 0.30 + max(0.0, (t - 0.65) / 0.35) * 0.30
        base = (11, 13, 26)
        col = _mix(base, c1 if t < 0.5 else c2, glow)
        px.line([(0, y), (W, y)], fill=col)
    return im


def _fit(draw, text, font_size, maxw, bold=True, min_size=22):
    size = font_size
    while size > min_size:
        f = _font(size, bold)
        if draw.textlength(text, font=f) <= maxw:
            return f
        size -= 2
    return _font(min_size, bold)


def _wrap(draw, text, font, maxw, lines=2):
    words, out, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur:
                out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        while out[-1] and draw.textlength(out[-1] + "…", font=font) > maxw:
            out[-1] = out[-1][:-1]
        out[-1] += "…"
    return out


def _card(variant, kicker, n, total):
    from PIL import ImageDraw
    im = _bg(variant)
    d = ImageDraw.Draw(im)
    d.text((MG_X, 90), "MEZCLÓN", font=_font(34), fill=CY)
    d.text((W - MG_X, 94), "%d / %d" % (n, total), font=_font(30, False), fill=DIM, anchor="ra")
    d.text((MG_X, 190), kicker.upper(), font=_font(34), fill=MG)
    return im, d


MG_X = 90


def _footer(d):
    d.text((MG_X, H - 90), tr("Mezclón · DJ automático · por Nzzo"), font=_font(28, False), fill=DIM)


def _big(d, y, text, color=INK, size=200):
    f = _fit(d, text, size, W - 2 * MG_X)
    d.text((MG_X, y), text, font=f, fill=color)


def _bars(d, y, items, total, color):
    """items: [(nombre, valor)] -> barras horizontales con el porcentaje."""
    fs = _font(34, False)
    for i, (name, v) in enumerate(items):
        yy = y + i * 120
        pct = (v / total * 100.0) if total else 0.0
        d.text((MG_X, yy), name, font=_fit(d, name, 40, 640), fill=INK)
        d.text((W - MG_X, yy + 4), "%d%%" % round(pct), font=fs, fill=DIM, anchor="ra")
        d.rounded_rectangle([MG_X, yy + 58, W - MG_X, yy + 78], 10, fill=(40, 45, 70))
        w = max(20, int((W - 2 * MG_X) * min(1.0, pct / 100.0)))
        d.rounded_rectangle([MG_X, yy + 58, MG_X + w, yy + 78], 10, fill=_mix(color, MG, i / 5.0))


def render_cards(s):
    """Lista de imágenes PIL (una por tarjeta). Las tarjetas sin datos se omiten."""
    plan = ["intro", "temas"]
    if s.get("asked") and s["asked"]["total"]:
        plan.append("pedidos")
    if s.get("mixes"):
        plan.append("mezclas")
    plan.append("cierre")
    total, out = len(plan), []
    for n, kind in enumerate(plan, 1):
        im, d = _card(n - 1, {"intro": tr("Tu sesión"), "temas": tr("La música"), "pedidos": tr("Los pedidos"),
                              "mezclas": tr("Las mezclas"), "cierre": tr("Resumen")}[kind], n, total)
        if kind == "intro":
            d.text((MG_X, 330), tr("Sonó música durante"), font=_font(44, False), fill=DIM)
            _big(d, 400, fmt_hm(s["music"]), CY, 190)
            d.text((MG_X, 660), tr("de %s a %s") % (s["start"], s["end"]), font=_font(44, False), fill=INK)
            d.text((MG_X, 760), s["date"], font=_font(36, False), fill=DIM)
            d.text((MG_X, 1010), tr(s["title"]), font=_fit(d, tr(s["title"]), 74, W - 2 * MG_X), fill=MG)
        elif kind == "temas":
            _big(d, 290, str(s["tracks"]), CY, 230)
            d.text((MG_X, 560), tr("temas sonaron") if s["tracks"] != 1 else tr("tema sonó"), font=_font(52), fill=INK)
            if s["genres"]:
                tg = sum(v for _, v in s["genres"]) or 1.0
                items = [(genre_label(g) or g, v) for g, v in s["genres"][:4]]
                d.text((MG_X, 690), tr("Lo que más sonó"), font=_font(36, False), fill=DIM)
                _bars(d, 750, items, sum(v for _, v in s["genres"]) or tg, CY)
        elif kind == "pedidos":
            a = s["asked"]
            _big(d, 290, str(a["total"]), MG, 230)
            d.text((MG_X, 560), tr("pedidos de tus invitados") if a["total"] != 1 else tr("pedido de tus invitados"), font=_font(46), fill=INK)
            d.text((MG_X, 660), tr("%d aprobados · %d rechazados") % (a["approved"], a["rejected"]), font=_font(40, False), fill=DIM)
            d.text((MG_X, 740), tr("%d de ellos sonaron") % s["guest_tracks"], font=_font(40, False), fill=DIM)
            if a["top"]:
                d.text((MG_X, 880), tr("Quien más pidió"), font=_font(36, False), fill=DIM)
                nm, c = a["top"][0]
                d.text((MG_X, 940), nm, font=_fit(d, nm, 100, W - 2 * MG_X), fill=CY)
                d.text((MG_X, 1070), tr("%d pedidos") % c if c != 1 else tr("1 pedido"), font=_font(40, False), fill=INK)
            elif a["people"] == 0:
                d.text((MG_X, 900), tr("Nadie puso su nombre"), font=_font(44, False), fill=DIM)
        elif kind == "mezclas":
            _big(d, 290, str(s["mixes"]), CY, 230)
            d.text((MG_X, 560), tr("mezclas automáticas"), font=_font(52), fill=INK)
            if s["moves"]:
                k = s["moves"][0][0]
                d.text((MG_X, 700), tr("La que más usé"), font=_font(36, False), fill=DIM)
                nm = tr(MOVES[k]["nombre"]).capitalize()
                d.text((MG_X, 760), nm, font=_fit(d, nm, 80, W - 2 * MG_X), fill=MG)
            if s["bpm_max"]:
                d.text((MG_X, 920), tr("Ritmo"), font=_font(36, False), fill=DIM)
                d.text((MG_X, 970), tr("de %d a %d BPM") % (round(s["bpm_min"]), round(s["bpm_max"])), font=_font(60), fill=INK)
        else:
            d.text((MG_X, 330), tr(s["title"]), font=_fit(d, tr(s["title"]), 96, W - 2 * MG_X), fill=CY)
            rows = [(tr("Música"), fmt_hm(s["music"])), (tr("Temas"), str(s["tracks"]))]
            if s.get("asked"):
                rows.append((tr("Pedidos"), "%d" % s["asked"]["total"]))
            rows.append((tr("Mezclas"), str(s["mixes"])))
            for i, (k, v) in enumerate(rows):
                y = 520 + i * 120
                d.text((MG_X, y), k, font=_font(42, False), fill=DIM)
                d.text((W - MG_X, y), v, font=_font(50), fill=INK, anchor="ra")
            if s.get("longest"):
                d.text((MG_X, 1120), tr("El tema más largo"), font=_font(30, False), fill=DIM)
                for j, ln in enumerate(_wrap(d, s["longest"], _font(38), W - 2 * MG_X, 2)):
                    d.text((MG_X, 1165 + j * 48), ln, font=_font(38), fill=INK)
        _footer(d)
        out.append(im)
    return out


def join_cards(cards, gap=0):
    """Todas las tarjetas en una sola imagen vertical."""
    from PIL import Image
    im = Image.new("RGB", (W, len(cards) * (H + gap)), (11, 13, 26))
    for i, c in enumerate(cards):
        im.paste(c, (0, i * (H + gap)))
    return im
