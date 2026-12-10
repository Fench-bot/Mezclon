"""Wrapped: textos según el momento del día, preajuste «solo» y textos editados por la persona (sin romper las tarjetas)."""
import datetime

import _shim  # noqa: F401
from mezclon import wrapped, posters
from mezclon.i18n import set_lang


def session(hour, secs=3600, tracks=6, guests=False):
    t0 = datetime.datetime(2026, 12, 6, hour, 10).timestamp()
    w = wrapped.SessionLog()
    w.t0 = t0
    for i in range(tracks):
        e = type("E", (), dict(title="Tema %d" % i, guest=guests, id=i, who="Mica"))()
        w.track(e, "rock", 100 + i * 8)
        w.tick(e, secs / tracks)
    w.move("eq_blend")
    return w.summary(None, now=t0 + secs)


set_lang("es")
# 1) a las 3 de la tarde no dice «noche» ni «fiesta»
s = session(15)
t = wrapped.texts(s)
assert "noche" not in " ".join(t.values()).lower() and "tarde" in t["ticket"].lower() and "JUNTADA" in t["thanks"], t
s = session(22)
t = wrapped.texts(s)
assert "NOCHE" in t["ticket"] and "FIESTA" in t["thanks"] and "noche" in t["rhythm"], t
assert wrapped.daypart(session(8)) == "mañana" and wrapped.daypart(session(3)) == "noche"
# 2) «escuchando yo solo»
s = session(15)
s["preset"] = "solo"
t = wrapped.texts(s)
assert t["thanks"] == "GRACIAS POR ESCUCHAR" and "SESIÓN" in t["ticket"] and "fiesta" not in " ".join(t.values()).lower(), t
# 3) textos editados: tienen prioridad, se recortan, los vacíos usan el de siempre
s["texts"] = {"title": "Domingo de mates", "thanks": "  ", "ticket": "x" * 80, "otro": "no existe"}
t = wrapped.texts(s)
assert t["title"] == "Domingo de mates" and t["thanks"] == "GRACIAS POR ESCUCHAR" and len(t["ticket"]) == wrapped.TEXT_MAX["ticket"] and "otro" not in t
# 4) las tarjetas se dibujan con los textos editados (también en inglés y con textos largos)
for lang in ("es", "en"):
    set_lang(lang)
    s = session(15, guests=True)
    s["texts"] = {"title": "Domingo de mates y sol con amigos", "ticket": "TICKET DEL DOMINGO", "thanks": "GRACIAS POR VENIR", "rhythm": "el ritmo del domingo"}
    cards = posters.render_all(s)
    assert len(cards) >= 5 and all(c.size == (1080, 1920) for c in cards)
set_lang("es")
# 5) un resumen viejo, guardado sin «texts» ni «preset», sigue funcionando
s = session(21)
s.pop("texts", None)
s.pop("preset", None)
assert wrapped.texts(s)["title"] and len(posters.render_all(s)) >= 5
print("OK test_wrapped_texto")
