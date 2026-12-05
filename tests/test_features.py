"""0.16.0: nombre opcional, resumen de la sesión (Wrapped) y actualizador sin ventanas negras."""
import json
import os
import sys
import tempfile
import time
import urllib.request

from _shim import dj, guests
from mezclon import updater, wrapped

# ---- nombre opcional
need = {"v": True}
gs = guests.GuestSession(lambda: 7, lambda r: True, search_fn=lambda q, n: [], info_fn=lambda u: {"title": "x"},
                         get_genre=lambda: (None, ""), classify=lambda *a, **k: None, genre_name=lambda g: g,
                         name_required=lambda: need["v"])
gs.start()
gs.results["aaaaaaaaaaa"] = dict(id="aaaaaaaaaaa", title="T", channel="C", duration=100, thumb="", video=False)
gs.results["bbbbbbbbbbb"] = dict(id="bbbbbbbbbbb", title="T2", channel="C", duration=100, thumb="", video=False)
assert gs.request("192.168.1.5", "aaaaaaaaaaa", "")["ok"] is False
assert gs.request("192.168.1.5", "aaaaaaaaaaa", "x")["ok"] is False
assert gs.state_guest("192.168.1.5")["name_required"] is True
need["v"] = False
assert gs.state_guest("192.168.1.5")["name_required"] is False
r = gs.request("192.168.1.5", "aaaaaaaaaaa", "")
assert r["ok"] is True, r
assert gs.request("192.168.1.5", "bbbbbbbbbbb", "  <b>Mica</b> ")["ok"] is True
names = sorted(q["name"] for q in gs.reqs.values())
assert names == ["", "bMicab"], names
time.sleep(0.3)
adm = gs.state_admin()
assert all("name" in p for p in adm["pending"])
gs.stop()

# ---- resumen de la sesión
class E:
    def __init__(s, i, t, g=False, w=""):
        s.id, s.title, s.guest, s.who = str(i), t, g, w


log = wrapped.SessionLog()
a, b = E(1, "A", True, "Mica"), E(2, "B")
log.track(a, "bachata", 120); log.tick(a, 200); log.move("eq_blend")
log.track(b, "rock", 100); log.tick(b, 100); log.move("bass_swap"); log.move("eq_blend"); log.move("nada")
s = log.summary([dict(status="aceptado", name="Mica"), dict(status="rechazado", name="Mica"), dict(status="pendiente", name="")])
assert s["tracks"] == 2 and abs(s["music"] - 300) < 1e-6 and s["mixes"] == 3 and s["guest_tracks"] == 1
assert s["moves"][0] == ["eq_blend", 2] and s["bpm_min"] == 100 and s["bpm_max"] == 120
assert s["asked"] == dict(total=3, approved=1, rejected=1, people=1, top=[["Mica", 2]]), s["asked"]
assert wrapped.has_summary(s) and not wrapped.has_summary(None)
assert not wrapped.has_summary(wrapped.SessionLog().summary(None))      # sesión vacía: no hay resumen
for lang in ("es", "en"):
    from mezclon import i18n
    i18n.set_lang(lang)
    cards = wrapped.render_cards(wrapped.SessionLog.summary(log, [dict(status="aceptado", name="Mica")]))
    assert len(cards) == 5 and cards[0].size == (wrapped.W, wrapped.H)
    assert wrapped.render_cards(wrapped.SessionLog.summary(log, None))[2].size == (wrapped.W, wrapped.H)
    p = os.path.join(tempfile.mkdtemp(), "r.png")
    wrapped.join_cards(cards).save(p)
    assert os.path.getsize(p) > 10000
i18n.set_lang("es")
tmp = tempfile.mkdtemp()
wrapped.LAST_PATH = os.path.join(tmp, "last.json")
wrapped.save_last(s)
assert wrapped.load_last()["tracks"] == 2
open(wrapped.LAST_PATH, "w").write("{roto")
assert wrapped.load_last() is None
# títulos largos y nombres raros no rompen el dibujo
big = wrapped.SessionLog()
x = E(9, "T" * 300, True, "Ñandú " * 5)
big.track(x, "general", 0); big.tick(x, 4000)
for i in range(30):
    big.move("cut")
wrapped.render_cards(big.summary([dict(status="aceptado", name="Ñandú " * 5)]))

# ---- actualizador sin ventanas negras
assert updater.WIN_HIDDEN & 0x08000000 and not updater.WIN_HIDDEN & 0x00000008, "CREATE_NO_WINDOW sí, DETACHED_PROCESS no"
updater.UPDATE_DIR = tempfile.mkdtemp()
bat = updater.write_update_script("C:\\new", "C:\\app", "C:\\work", ["C:\\app\\Mezclon.exe"])
txt = open(bat, encoding="utf8", newline="").read()
assert txt.startswith("@echo off") and "timeout" not in txt and "ping -n 3" in txt and 'start "" "C:\\app\\Mezclon.exe"' in txt, txt
assert "REM Mezclon" in txt and "codigo abierto" in txt and "robocopy" in txt
print("features OK")
