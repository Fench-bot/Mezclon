"""Autoevaluación de mezclas: mide el desfase de ritmo entre dos temas, lo corrige y lo recuerda."""
import os
import tempfile

import numpy as np

import _shim  # noqa: F401
from _audio import make_song
from mezclon import evaluar
from mezclon.analysis import analyze
from mezclon.profiles import PROFILES

tmp = tempfile.mkdtemp()
prof = dict(PROFILES["general"])


def load(name, **kw):
    p = os.path.join(tmp, name + ".wav")
    make_song(p, **kw)
    return analyze(p, prof)


a = load("a", bpm0=124, bpm1=124, secs=120, seed=1)
b = load("b", bpm0=124, bpm1=124, secs=120, seed=2)
t = a.cue + 40 * a.period
m0 = evaluar.medir(a, b, t)
assert m0 is not None and m0["c0"] > 0.2, m0
assert abs(m0["lag"]) < 0.02, m0                       # bien alineados: nada que corregir
assert evaluar.decidir(m0)[0] == 0.0

# se fuerza un desfase de fase de 45 ms en la grilla de B: la autoevaluación lo encuentra y lo corrige
import copy
b2 = copy.copy(b)
b2.beats = b.beats + 0.045
b2.cue = float(b.cue + 0.045)
m = evaluar.medir(a, b2, t)
assert m["c1"] > m["c0"] + 0.04, m
assert abs(m["lag"] + 0.045) < 0.012, m                # sube B 45 ms hacia atrás para volver a calzar
lag, q = evaluar.decidir(m)
assert lag != 0.0 and q > evaluar.MIN_Q

# sin envolvente de ataques (temas viejos): no se mide y no rompe
b3 = copy.copy(b)
b3.onset = None
assert evaluar.medir(a, b3, t) is None and evaluar.decidir(None) == (0.0, None)

# memoria: promedia por par, aprende por tipo de caso y persiste
path = os.path.join(tmp, "mezclas.json")
mem = evaluar.Memoria(path)
sa, sb = evaluar.sig(a), evaluar.sig(b)
ctx = evaluar.Memoria.contexto(1.0, 0.0)
for i in range(6):
    mem.anotar(sa, sb, "eq_blend", ctx, 0.04, 0.5)
    mem.anotar(sa, sb, "quick_swap", ctx, 0.04, 0.05)
assert abs(mem.par(sa, sb)["lag"] - 0.04) < 1e-6
assert mem.factor("quick_swap", ctx) < 1.0 < mem.factor("eq_blend", ctx)
assert mem.factor("bass_swap", ctx) == 1.0             # sin datos, neutro
mem2 = evaluar.Memoria(path)
assert mem2.par(sa, sb)["n"] >= 6 and mem2.factor("quick_swap", ctx) < 1.0
open(path, "w").write("no es json")
assert evaluar.Memoria(path).par(sa, sb) is None        # archivo roto: arranca limpio

# plan_mix usa la autoevaluación y deja el corrimiento en el plan
from mezclon import mixing
evaluar._mem = evaluar.Memoria(os.path.join(tmp, "m2.json"))
pl = mixing.plan_mix(a, b2, prof, a.cue + 1.0)
assert hasattr(pl, "dphase") and hasattr(pl, "eval")
print("OK")
