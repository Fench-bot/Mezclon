"""Motor 2: grilla de beats que sigue el tempo, forma del tema (voz/intro/outro), elección del punto de mezcla y beats pegados en el solape."""
import os
import tempfile

import numpy as np

import _shim  # noqa: F401
from _audio import make_song
from mezclon.analysis import analyze
from mezclon.constants import SR
from mezclon.engine import Engine, TrackData
from mezclon.media import decode
from mezclon.mixing import plan_mix
from mezclon.profiles import CONF_MIN, PROFILES
from mezclon.ritmo import frac_index, time_of, bpm_at

tmp = tempfile.mkdtemp()
prof = dict(PROFILES["general"])


class _E:
    title = "t"


def load(name, **kw):
    p = os.path.join(tmp, name + ".wav")
    gt = make_song(p, **kw)
    info = analyze(p, prof)
    return gt, info, TrackData(_E(), info, decode(p, SR, 2))


# 1) la grilla acompaña tanto un tempo firme como uno que se mueve (antes, el que se movía quedaba sin grilla confiable)
for nm, (b0, b1) in dict(firme=(124, 124), vivo=(116, 130)).items():
    gt, info, _ = load(nm, bpm0=b0, bpm1=b1, secs=150, seed=3)
    err = [float(np.min(np.abs(info.beats - x))) for x in gt[12:-12]]
    assert max(err) < 0.04, (nm, max(err))
    assert info.conf >= CONF_MIN, (nm, info.conf)
    assert info.firm == (b0 == b1), (nm, info.firm, info.drift)
    # el tempo local sigue al real
    t = float(gt[len(gt) // 2])
    real = 60.0 / np.interp(t, [0, 150], [b0, b1])
    assert abs(60.0 / bpm_at(info.beats, t) - real) < 0.01, (nm, bpm_at(info.beats, t), 60 / real)
    # índice fraccionario <-> tiempo son inversos
    x = frac_index(info.beats, [3.3, 77.7, 400.0])
    assert np.allclose(time_of(info.beats, x), [3.3, 77.7, 400.0], atol=1e-6)

# 2) forma: la voz se nota, el puente sin voz también, hay intro y outro
gt, A, TA = load("A", bpm0=124, secs=150, seed=1, intro_bars=8)
f = A.form
assert f is not None and len(f["t"]) > 40
v = f["v"]
assert v[8:14].mean() > 0.6 and v[16:19].mean() < 0.3, (v[:24].round(2))       # compases con voz vs el puente
assert f["outro_t"] is not None and f["outro_t"] > 110, f["outro_t"]
assert A.cue_k % 4 == A.cue_k % 4 and np.isclose(A.beats[A.cue_k], A.cue)

# 3) el punto de mezcla cae en un compás de A, sin pisar voz cuando el que entra arranca cantando
_, B, TB = load("B", bpm0=126, secs=150, seed=2, intro_bars=0, vocal_from=0)
pr = dict(prof, moves={"eq_blend": 1}, max_play=110)
hits = 0
for _ in range(5):
    pl = plan_mix(A, B, pr, A.cue + 1.5)
    t = pl.mix_src / SR
    bar_t = f["t"]
    assert np.min(np.abs(bar_t - t)) < 1e-6, "no cae en un inicio de compás"
    mp = max(110, 0.86 * (A.play_end - A.cue))
    assert A.cue + 0.80 * mp - 0.1 <= t <= A.cue + mp + 0.1, t
    i = int(np.argmin(np.abs(bar_t - t)))
    nb = max(1, pl.beats // 4)
    hits += float(np.mean(f["v"][i:i + nb])) < 0.45
assert hits == 5, "mezcló encima de la voz de A (%d/5)" % hits

# 4) el solape sigue los beats: A (tempo que se mueve) con B firme quedan alineados beat a beat durante toda la mezcla
_, C, TC = load("C", bpm0=118, bpm1=128, secs=150, seed=4)
_, D, TD = load("D", bpm0=124, secs=150, seed=5)
pr = dict(prof, moves={"eq_blend": 1}, max_play=70)
eng = Engine()
eng.start(TC)
eng.queue_next(TD, pr)
errs, T0, total = [], None, 0
while total < 160 * SR:
    eng.render(1024)
    total += 1024
    T = eng.trans
    if T is not None and T.follow and T.tf > 0 and eng.cur is not None and eng.nxt is not None:
        xa = float(frac_index(eng.cur.t.info.beats, eng.cur.pos / SR)) - T.mix_x
        xb = float(frac_index(eng.nxt.t.info.beats, eng.nxt.pos / SR)) - T.cue_x
        errs.append(abs(xb - T.mult * xa))
    if eng.cur is not None and eng.cur.t is TD and eng.trans is None:
        break
assert eng.cur is not None and eng.cur.t is TD, "no terminó la mezcla"
assert len(errs) > 200, len(errs)
assert max(errs) < 0.08, "los beats se separaron %.3f beats" % max(errs)
print("OK test_motor2")
