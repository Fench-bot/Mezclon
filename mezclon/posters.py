"""Tarjetas del resumen de la noche («Mezclón Wrapped»): pósters verticales 9:16 dibujados con Pillow.

Cada tarjeta es un póster con su propio color y su propio dibujo hecho con los datos de la sesión (una barra por tema, palabras
del tamaño de cada género, un dial de tempo...). Tipografías incluidas en mezclon/fonts (Anton y DM Sans, licencia OFL).
Todo se dibuja al doble de tamaño y se reduce al final, para que los bordes salgan suaves, y se le agrega un poco de grano de impresión.
"""
import os
import math
import random

from .i18n import tr
from .profiles import MOVES, genre_label

W, H, S = 1080, 1920, 2                       # tamaño final y escala de dibujo


def _T(s):
    """Textos del resumen (los de siempre + lo que la persona haya editado)."""
    from . import wrapped
    return wrapped.texts(s)
INK, PAPER = (13, 14, 32), (245, 239, 228)
CY, MG, AMBER, VIOLET = (25, 230, 255), (255, 59, 212), (255, 196, 61), (96, 64, 255)
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
MX = 84                                       # margen lateral
_cache = {}


def _u(v):
    return int(round(v * S))


def disp(size):
    """Tipografía de títulos y números gigantes (Anton, condensada)."""
    return _font("Anton-Regular.ttf", size)


def body(size, weight=600):
    """Tipografía de textos (DM Sans)."""
    return _font("DMSans.ttf", size, weight)


def _font(name, size, weight=None):
    from PIL import ImageFont
    key = (name, size, weight)
    if key not in _cache:
        f = None
        try:
            f = ImageFont.truetype(os.path.join(FONT_DIR, name), _u(size))
            if weight is not None:
                f.set_variation_by_axes([min(40, max(9, size * 0.5)), weight])
        except Exception:
            for alt in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"):
                try:
                    f = ImageFont.truetype(alt, _u(size))
                    break
                except Exception:
                    continue
            if f is None:
                try:
                    f = ImageFont.load_default(_u(size))
                except Exception:
                    f = ImageFont.load_default()
        _cache[key] = f
    return _cache[key]


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Poster:
    def __init__(self, bg):
        from PIL import Image, ImageDraw
        self.im = Image.new("RGB", (_u(W), _u(H)), bg)
        self.d = ImageDraw.Draw(self.im)
        self.bg = bg

    # -- formas (coordenadas en tamaño final)
    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=0, r=0):
        box = [_u(x0), _u(y0), _u(x1), _u(y1)]
        if r:
            self.d.rounded_rectangle(box, _u(r), fill=fill, outline=outline, width=_u(width))
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=_u(width))

    def circle(self, cx, cy, r, fill=None, outline=None, width=0):
        self.d.ellipse([_u(cx - r), _u(cy - r), _u(cx + r), _u(cy + r)], fill=fill, outline=outline, width=_u(width))

    def line(self, x0, y0, x1, y1, fill, width=2):
        self.d.line([_u(x0), _u(y0), _u(x1), _u(y1)], fill=fill, width=_u(width))

    def arc(self, cx, cy, r, a0, a1, fill, width):
        self.d.arc([_u(cx - r), _u(cy - r), _u(cx + r), _u(cy + r)], a0, a1, fill=fill, width=_u(width))

    # -- texto
    def text(self, x, y, txt, font, fill, anchor="la"):
        self.d.text((_u(x), _u(y)), txt, font=font, fill=fill, anchor=anchor)

    def block(self, x, top, txt, font, fill):
        """Dibuja el texto con la parte de arriba de las letras en `top` (no la caja de la tipografía) y devuelve dónde terminan abajo."""
        b = self.d.textbbox((0, 0), txt, font=font, anchor="la")
        self.d.text((_u(x), _u(top) - b[1]), txt, font=font, fill=fill, anchor="la")
        return top + (b[3] - b[1]) / S

    def width(self, txt, font):
        return self.d.textlength(txt, font=font) / S

    def spaced(self, x, y, txt, font, fill, gap=4, anchor="l"):
        """Texto con las letras separadas (para los rótulos chicos)."""
        total = sum(self.width(c, font) + gap for c in txt) - gap
        if anchor == "r":
            x -= total
        for c in txt:
            self.text(x, y, c, font, fill)
            x += self.width(c, font) + gap

    def fit(self, txt, size, maxw, min_size=30, face="disp"):
        s = size
        while s > min_size:
            f = disp(s) if face == "disp" else body(s, 800)
            if self.width(txt, f) <= maxw:
                return f
            s -= 4
        return disp(min_size) if face == "disp" else body(min_size, 800)

    def wrap(self, txt, font, maxw):
        out, cur = [], ""
        for w in txt.split():
            t = (cur + " " + w).strip()
            if self.width(t, font) <= maxw or not cur:
                cur = t
            else:
                out.append(cur)
                cur = w
        if cur:
            out.append(cur)
        return out

    def finish(self, grain=7):
        """Reduce al tamaño final y agrega grano fino (como papel impreso)."""
        import numpy as np
        from PIL import Image
        im = self.im.resize((W, H), Image.LANCZOS)
        if grain:
            a = np.asarray(im).astype(np.int16)
            rng = np.random.default_rng(7)
            n = rng.integers(-grain, grain + 1, size=(H, W, 1), dtype=np.int16)
            im = Image.fromarray(np.clip(a + n, 0, 255).astype(np.uint8))
        return im

    # -- piezas comunes
    def header(self, n, total, fg):
        self.spaced(MX, 78, "MEZCLÓN WRAPPED", body(26, 800), fg, gap=5)
        self.spaced(W - MX, 78, "%02d / %02d" % (n, total), body(26, 800), fg, gap=5, anchor="r")
        self.line(MX, 128, W - MX, 128, fg, 2)

    def footer(self, fg):
        self.line(MX, H - 132, W - MX, H - 132, fg, 2)
        self.text(MX, H - 100, tr("Mezclón · DJ automático · por Nzzo"), body(26, 500), fg)


def _vinyl(p, cx, cy, r, c1, c2):
    """Disco de vinilo: anillos finos, etiqueta de color y agujero."""
    for i in range(14):
        rr = r - i * (r * 0.5 / 14)
        p.circle(cx, cy, rr, outline=mix(c1, p.bg, 0.55 + 0.03 * (i % 3)), width=2)
    p.circle(cx, cy, r * 0.5, fill=c2)
    p.circle(cx, cy, r * 0.5, outline=p.bg, width=3)
    p.circle(cx, cy, r * 0.06, fill=p.bg)


def _hm(sec):
    m = int(round(sec / 60.0))
    return m // 60, m % 60


# ---------------------------------------------------------------------------
def card_cover(s, n, total):
    p = Poster(INK)
    _vinyl(p, W - 120, 1330, 640, MG, MG)                      # disco gigante que se sale de la tarjeta
    p.header(n, total, PAPER)
    f = disp(250)
    title = _T(s)["title"].upper()
    lines = p.wrap(title, f, W - 2 * MX)
    size = 250
    while (len(lines) > 4 or max(p.width(l, disp(size)) for l in lines) > W - 2 * MX) and size > 120:
        size -= 10
        lines = p.wrap(title, disp(size), W - 2 * MX)
    y = 190
    for i, ln in enumerate(lines):
        p.text(MX, y, ln, disp(size), CY if i == len(lines) - 1 else PAPER)
        y += int(size * 1.02)
    fd = body(38, 800)
    for k, txt in enumerate((s["date"], tr("de %s a %s") % (s["start"], s["end"]))):
        w_ = p.width(txt, fd)
        y_ = 1590 + k * 78
        p.rect(MX - 6, y_, MX + w_ + 26, y_ + 62, fill=CY, r=31)
        p.text(MX + 10, y_ + 8, txt, fd, INK)
    p.footer(PAPER)
    return p.finish()


def card_time(s, n, total):
    p = Poster(CY)
    p.header(n, total, INK)
    h, m = _hm(s["music"])
    big = "%d:%02d" % (h, m) if h else str(m)
    f = p.fit(big, 640, W - 2 * MX, 200)
    y = p.block(MX - 6, 170, big, f, INK) + 40
    unit = (tr("horas de música") if h >= 2 else tr("hora de música")) if h else (tr("minutos de música") if m != 1 else tr("minuto de música"))
    p.text(MX, y, unit.upper(), body(46, 800), INK)
    p.text(MX, y + 66, tr("sin parar, de %s a %s") % (s["start"], s["end"]), body(36, 500), INK)
    # una barra por tema: el alto es lo que duró
    bars = s.get("bars") or []
    if bars:
        base, top = H - 215, max(y + 190, 1100)
        mx = max(bars) or 1.0
        nb = min(len(bars), 40)
        sel = bars[-nb:]
        gap = 10
        bw = (W - 2 * MX - gap * (nb - 1)) / nb
        for i, v in enumerate(sel):
            hh = max(24, (base - top) * v / mx)
            x = MX + i * (bw + gap)
            p.rect(x, base - hh, x + bw, base, fill=INK, r=min(14, bw / 2))
        p.text(MX, base + 22, tr("Cada barra es un tema"), body(28, 600), INK)
    p.footer(INK)
    return p.finish()


def card_genres(s, n, total):
    p = Poster(INK)
    p.header(n, total, PAPER)
    p.text(MX, 160, tr("Lo que más sonó").upper(), body(34, 800), MG)
    gs = s["genres"][:4]
    tot = sum(v for _, v in gs) or 1.0
    cols = [CY, MG, PAPER, AMBER]
    tops = s.get("top_tracks") or []
    room = H - 330 - (480 if tops else 0)                    # lo que queda para las palabras de los géneros
    y = 235
    for i, (g, v) in enumerate(gs):
        share = v / tot
        name = (genre_label(g) or g).upper()
        f = p.fit(name, int(170 + 230 * share), W - 2 * MX - 20, 90)
        bot = p.block(MX - 4, y, name, f, cols[i % 4])
        p.text(MX, bot + 10, "%d%%" % round(share * 100), body(34, 800), cols[i % 4])
        y = bot + 78
        if y > 235 + room:
            break
    if tops:
        y = max(y + 10, H - 330 - 400)
        p.line(MX, y, W - MX, y, PAPER, 2)
        p.text(MX, y + 22, tr("Los que más sonaron").upper(), body(28, 800), MG)
        for k, (t, secs) in enumerate(tops[:5]):
            yy = y + 80 + k * 66
            p.text(MX, yy, "%02d" % (k + 1), disp(44), CY)
            ft = body(32, 600)
            tt = t
            while p.width(tt, ft) > W - 2 * MX - 190 and len(tt) > 8:
                tt = tt[:-2]
            p.text(MX + 90, yy + 4, tt + ("…" if tt != t else ""), ft, PAPER)
            p.text(W - MX, yy + 4, "%d:%02d" % (int(secs) // 60, int(secs) % 60), body(30, 500), (170, 178, 205), anchor="ra")
    p.footer(PAPER)
    return p.finish()


def card_requests(s, n, total):
    a = s["asked"]
    p = Poster(AMBER)
    for k in range(5):                                          # globos de conversación decorativos
        p.circle(W - 150 + k * 22, 520 + k * 170, 70 + k * 12, outline=INK, width=4)
    p.header(n, total, INK)
    big = str(a["total"])
    f = p.fit(big, 640, W - 2 * MX, 200)
    y = p.block(MX - 6, 170, big, f, INK) + 40
    p.text(MX, y, (tr("pedidos de tus invitados") if a["total"] != 1 else tr("pedido de tus invitados")).upper(), body(44, 800), INK)
    p.text(MX, y + 70, tr("%d aprobados · %d rechazados") % (a["approved"], a["rejected"]), body(36, 500), INK)
    p.text(MX, y + 118, tr("%d de ellos sonaron") % s["guest_tracks"], body(36, 500), INK)
    if a["top"]:
        nm, c = a["top"][0]
        fn = p.fit(nm.upper(), 260, W - 2 * MX, 80)
        top = max(y + 230, 1180)
        p.rect(0, top, W, H - 132, fill=INK)
        p.text(MX, top + 44, tr("Quien más pidió").upper(), body(30, 800), AMBER)
        bot = p.block(MX - 4, top + 100, nm.upper(), fn, AMBER)
        p.text(MX, bot + 30, tr("%d pedidos") % c if c != 1 else tr("1 pedido"), body(40, 700), PAPER)
    elif a["people"] == 0:
        p.text(MX, 1300, tr("Nadie puso su nombre"), body(44, 700), INK)
    p.footer(INK)
    return p.finish()


def card_mixes(s, n, total):
    p = Poster(MG)
    p.header(n, total, INK)
    big = str(s["mixes"])
    f = p.fit(big, 640, W - 2 * MX, 200)
    y = p.block(MX - 6, 170, big, f, INK) + 40
    p.text(MX, y, tr("mezclas automáticas").upper(), body(46, 800), INK)
    if s["moves"]:
        k = s["moves"][0][0]
        nm = tr(MOVES[k]["nombre"]).upper()
        p.text(MX, y + 90, tr("La que más usé").upper(), body(28, 800), INK)
        fn = p.fit(nm, 120, W - 2 * MX, 50)
        y = p.block(MX - 3, y + 136, nm, fn, PAPER)
    if s["bpm_max"]:
        # dial de tempo: de 60 a 200 BPM; el tramo que sonó va grueso
        cx, cy, r = W / 2, 1640, 360
        for b in range(60, 201, 10):
            ang = math.radians(180 + (b - 60) / 140.0 * 180)
            r0, r1 = r + 6, r + (34 if b % 50 == 0 else 20)
            p.line(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang), cx + r1 * math.cos(ang), cy + r1 * math.sin(ang), INK, 4)
            if b % 50 == 0 or b in (60, 200):
                p.text(cx + (r + 70) * math.cos(ang), cy + (r + 70) * math.sin(ang), str(b), body(28, 700), INK, anchor="mm")
        a0 = 180 + (max(60, s["bpm_min"]) - 60) / 140.0 * 180
        a1 = 180 + (min(200, s["bpm_max"]) - 60) / 140.0 * 180
        p.arc(cx, cy, r - 10, 180, 360, mix(MG, INK, 0.25), 26)
        p.arc(cx, cy, r - 10, a0, max(a1, a0 + 3), INK, 26)
        p.text(cx, cy - 60, tr("de %d a %d BPM") % (round(s["bpm_min"]), round(s["bpm_max"])), body(54, 800), INK, anchor="mm")
        p.text(cx, cy - 10, _T(s)["rhythm"].upper(), body(26, 700), INK, anchor="mm")
    p.footer(INK)
    return p.finish()


def card_ticket(s, n, total):
    from PIL import Image, ImageDraw
    p = Poster(PAPER)
    p.header(n, total, INK)
    h, m = _hm(s["music"])
    rows = [(tr("MÚSICA"), ("%d h %02d min" % (h, m)) if h else "%d min" % m), (tr("TEMAS"), str(s["tracks"]))]
    if s.get("asked"):
        rows.append((tr("PEDIDOS"), str(s["asked"]["total"])))
    rows.append((tr("MEZCLAS"), str(s["mixes"])))
    if s["bpm_max"]:
        rows.append((tr("RITMO"), "%d-%d BPM" % (round(s["bpm_min"]), round(s["bpm_max"]))))
    if s["genres"]:
        rows.append((tr("GÉNERO"), (genre_label(s["genres"][0][0]) or s["genres"][0][0]).upper()))
    rw = 760
    rh = 330 + len(rows) * 88 + (190 if s.get("longest") else 20) + 300
    rc = Poster((255, 255, 255))                               # el ticket se dibuja aparte y se pega torcido, con sombra
    rc.im = Image.new("RGBA", (_u(rw), _u(rh)), (255, 255, 255, 255))
    rc.d = ImageDraw.Draw(rc.im)
    x0, x1 = 50, rw - 50
    bot = rc.block(rw / 2 - rc.width("MEZCLÓN", disp(110)) / 2, 56, "MEZCLÓN", disp(110), INK)
    rc.text(rw / 2, bot + 22, _T(s)["ticket"].upper(), body(28, 800), INK, anchor="ma")
    rc.text(rw / 2, bot + 66, "%s · %s - %s" % (s["date"], s["start"], s["end"]), body(24, 500), INK, anchor="ma")
    rc.line(x0, 285, x1, 285, INK, 3)
    y = 325
    for k, v in rows:
        fk, fv = body(34, 700), disp(54)
        rc.text(x0, y + 14, k, fk, INK)
        vw = rc.width(v, fv)
        kw = rc.width(k, fk)
        dots = max(0, int((x1 - x0 - kw - vw - 40) / 14))
        rc.text(x0 + kw + 14, y + 22, "." * dots, body(34, 700), (150, 150, 160))
        rc.text(x1, y, v, fv, INK, anchor="ra")
        y += 88
    if s.get("longest"):
        rc.line(x0, y + 10, x1, y + 10, INK, 3)
        rc.text(x0, y + 34, tr("EL TEMA MÁS LARGO"), body(24, 800), INK)
        ft = body(32, 700)
        for j, ln in enumerate(rc.wrap(s["longest"], ft, x1 - x0)[:2]):
            rc.text(x0, y + 74 + j * 42, ln, ft, INK)
    # código de barras: sale de los temas que sonaron
    rnd = random.Random(s.get("date", "") + str(s["tracks"]))
    bx = x0
    while bx < x1 - 6:
        wb = rnd.choice((4, 4, 8, 12))
        rc.rect(bx, rh - 200, min(x1, bx + wb), rh - 115, fill=INK)
        bx += wb + rnd.choice((6, 10))
    rc.text(rw / 2, rh - 95, _T(s)["thanks"].upper(), body(26, 800), INK, anchor="ma")
    ticket = rc.im
    # borde de papel dentado abajo
    tooth = Image.new("RGBA", ticket.size, (0, 0, 0, 0))
    td = ImageDraw.Draw(tooth)
    for k in range(0, int(rw / 22) + 1):
        td.polygon([(_u(k * 22), _u(rh)), (_u(k * 22 + 11), _u(rh - 18)), (_u(k * 22 + 22), _u(rh))], fill=(0, 0, 0, 255))
    ticket.paste((0, 0, 0, 0), (0, 0), tooth)
    ang = 4
    sh = Image.new("RGBA", ticket.size, (0, 0, 0, 0))
    sh.paste((13, 14, 32, 90), (0, 0), ticket.split()[3])
    for img, off in ((sh, (_u(14), _u(18))), (ticket, (0, 0))):
        rot = img.rotate(ang, resample=Image.BICUBIC, expand=True)
        p.im.paste(rot, (_u(W / 2 - rw / 2) - (rot.width - img.width) // 2 + off[0], _u(235) - (rot.height - img.height) // 2 + off[1]), rot)
    # sello redondo con el título de la noche
    cx, cy, r = W - 190, 1560, 150
    st = Image.new("RGBA", (_u(2 * r + 20), _u(2 * r + 20)), (0, 0, 0, 0))
    sd = ImageDraw.Draw(st)
    c = _u(r + 10)
    sd.ellipse([c - _u(r), c - _u(r), c + _u(r), c + _u(r)], fill=MG + (255,))
    sd.ellipse([c - _u(r - 12), c - _u(r - 12), c + _u(r - 12), c + _u(r - 12)], outline=INK + (255,), width=_u(4))
    t1 = _T(s)["title"].upper()
    ln = p.wrap(t1, disp(46), 2 * r - 70)[:3]
    ff = disp(46)
    yy = c - int(len(ln) * _u(26))
    for l in ln:
        sd.text((c, yy), l, font=ff, fill=INK + (255,), anchor="mt")
        yy += _u(52)
    st = st.rotate(-12, resample=Image.BICUBIC, expand=True)
    p.im.paste(st, (_u(cx - r - 10) - (st.width - _u(2 * r + 20)) // 2, _u(cy - r - 10) - (st.height - _u(2 * r + 20)) // 2), st)
    p.footer(INK)
    return p.finish()


CARDS = dict(portada=card_cover, tiempo=card_time, generos=card_genres, pedidos=card_requests, mezclas=card_mixes, cierre=card_ticket)


def render_all(s):
    """Lista de tarjetas (imágenes PIL). Las que no tienen datos se omiten."""
    plan = ["portada", "tiempo"]
    if s.get("genres"):
        plan.append("generos")
    if s.get("asked") and s["asked"]["total"]:
        plan.append("pedidos")
    if s.get("mixes"):
        plan.append("mezclas")
    plan.append("cierre")
    return [CARDS[k](s, i, len(plan)) for i, k in enumerate(plan, 1)]
