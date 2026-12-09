"""Tarjetas del resumen (pósters): tamaño, casos extremos y que las tipografías incluidas estén."""
import os
from _shim import dj
from mezclon import wrapped, posters, i18n

for f in ("Anton-Regular.ttf", "DMSans.ttf", "OFL-Anton.txt", "OFL-DMSans.txt"):
    assert os.path.getsize(os.path.join(posters.FONT_DIR, f)) > 1000, f
assert (wrapped.W, wrapped.H) == (1080, 1920)


class E:
    def __init__(s, i, t, g=False, w=""): s.id, s.title, s.guest, s.who = str(i), t, g, w


def session(n_tracks, title="Tema", who="Mica", secs=200, genres=("bachata",), moves=("eq_blend",), asked=True):
    log = wrapped.SessionLog()
    for i in range(n_tracks):
        e = E(i, "%s %d" % (title, i), i % 2 == 0, who if i % 2 == 0 else "")
        log.track(e, genres[i % len(genres)], 100 + i % 40); log.tick(e, secs)
    for k in moves:
        log.move(k)
    reqs = [dict(status="aceptado", name=who)] * 3 + [dict(status="rechazado", name="")] if asked else None
    return log.summary(reqs, now=log.t0 + secs * n_tracks)


cases = {
    "normal": session(12, genres=("bachata", "rock", "cumbia")),
    "un_tema": session(1, secs=60),
    "sin_pedidos": session(8, asked=None if False else False),
    "sin_mezclas": session(5, moves=()),
    "nombre_gigante": session(6, title="Z" * 200, who="Ñandú " * 20),
    "maraton": session(120, secs=420, genres=("bachata", "rock", "cumbia", "techengue", "salsa", "pop")),
    "sin_nombres": session(4, who=""),
    "bpm_fuera": session(4),
}
cases["bpm_fuera"]["bpm_min"], cases["bpm_fuera"]["bpm_max"] = 30.0, 260.0
for lang in ("es", "en"):
    i18n.set_lang(lang)
    for name, s in cases.items():
        cards = wrapped.render_cards(s)
        exp = 2 + bool(s["genres"]) + bool(s.get("asked") and s["asked"]["total"]) + bool(s["mixes"]) + 1
        assert len(cards) == exp, (name, len(cards), exp)
        assert all(c.size == (wrapped.W, wrapped.H) and c.mode == "RGB" for c in cards), name
        # las tarjetas no son lisas (tienen dibujo) y cada una tiene su propio fondo
        assert all(len(c.resize((54, 96)).getcolors(maxcolors=10000)) > 20 for c in cards), name
        assert len({c.getpixel((5, 5)) for c in cards[:2]}) == 2 or name == "x"
i18n.set_lang("es")
s = cases["normal"]
assert s["bars"] and len(s["bars"]) == 12 and len(s["top_tracks"]) == 5 and s["top_tracks"][0][1] >= s["top_tracks"][-1][1]
assert len(cases["maraton"]["bars"]) == 40
# la imagen se guarda y las 6 juntas también
import tempfile
c = wrapped.render_cards(s); p = os.path.join(tempfile.mkdtemp(), "x.png")
wrapped.join_cards(c).save(p); assert os.path.getsize(p) > 50000
print("posters OK")
