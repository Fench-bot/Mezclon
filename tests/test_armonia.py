"""Tonalidad, curva de energía y transiciones nuevas (0.25.0)."""
import numpy as np
import _shim  # noqa: F401
from mezclon.analysis import key_cost
from mezclon.core import ARCS, arc_target
from mezclon.profiles import MOVES, PROFILES
from mezclon.mixing import curves

# tonalidad: misma < vecina < +2 (salto de energía) < lejana
assert key_cost("8A", "8A") == 0 and key_cost("8A", "9A") <= 0.1 and key_cost("8A", "8B") <= 0.1
assert 0.1 < key_cost("8A", "10A") <= 0.4 < key_cost("8A", "3A")
# curvas: nunca fuera de rango, ola oscila, subida crece, off = None
assert arc_target("off", 3) is None and set(ARCS) == {"off", "ola", "subida", "pico"}
for a in ("ola", "subida", "pico"):
    assert all(0.0 <= arc_target(a, k) <= 1.0 for k in range(60)), a
assert arc_target("subida", 12) > arc_target("subida", 0)
w = [arc_target("ola", k) for k in range(20)]
assert max(w) - min(w) > 0.5
# transiciones nuevas registradas, sincronizadas y con curvas válidas
for m in ("echo_blend", "bass_kill"):
    assert MOVES[m]["sync"] and MOVES[m]["ov"]
    assert any(m in p["moves"] for p in PROFILES.values()), m
    p = np.linspace(0, 1, 200)
    ga, gb = curves(m, p)
    for g in (*ga, *gb):
        assert np.all(np.isfinite(g)) and g.min() >= -1e-9 and g.max() <= 1.0001
    # los graves nunca suenan juntos a pleno
    assert np.max(np.minimum(ga[0], gb[0])) < 0.6
print("OK test_armonia")

# motor: las transiciones nuevas completan la mezcla, sin NaN, sin picos, sin silencios largos
from _audio import make_song
from mezclon.analysis import analyze
from mezclon.constants import SR
from mezclon.engine import Engine, TrackData
from mezclon.media import decode
import os, tempfile
from mezclon.profiles import PROFILES as PR
prof = PR["general"]


def load(name, **kw):
    d = tempfile.mkdtemp()
    pth = os.path.join(d, name + ".wav")
    make_song(pth, **kw)
    info = analyze(pth, prof)
    return TrackData(type("E", (), dict(title=name, guest=False))(), info, decode(pth, SR, 2))


for mv in ("echo_blend", "bass_kill"):
    A = load("A", bpm0=124, secs=150, seed=1)
    B = load("B", bpm0=126, secs=150, seed=2)
    eng = Engine()
    eng.start(A)
    eng.queue_next(B, dict(prof, moves={mv: 1}, max_play=70))
    tot, peak, quiet, worst, seen = 0, 0.0, 0, 0, False
    while tot < 170 * SR:
        o = eng.render(1024)
        tot += 1024
        assert np.all(np.isfinite(o))
        peak = max(peak, float(np.abs(o).max()))
        quiet = quiet + 1024 if float(np.abs(o).max()) < 1e-4 else 0
        worst = max(worst, quiet)
        seen = seen or eng.tele.get("move", "") == MOVES[mv]["nombre"]
        if eng.cur is not None and eng.cur.t is B and eng.trans is None:
            break
    assert eng.cur is not None and eng.cur.t is B, mv + ": no terminó la mezcla"
    assert seen and peak <= 1.0 and worst < 0.5 * SR, (mv, seen, peak, worst / SR)
print("OK motor armonia")
