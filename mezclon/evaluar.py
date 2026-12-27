"""Autoevaluación de mezclas: antes de cada transición a tempo se mide qué tan alineados quedan los golpes del tema que sale
y los del que entra, se corrige el desfase si lo hay, y se guarda lo aprendido (por par de temas y por tipo de caso)
para que la próxima vez que se repita el caso el DJ ya sepa qué hacer."""
import os
import threading

import numpy as np

from .constants import DATA_DIR, FPS
from .ritmo import SHIFT, frac_index, time_of
from .util import read_json, write_json

LEDGER = os.path.join(DATA_DIR, "mezclas.json")
MAX_LAG = 0.12            # desfase máximo que se intenta corregir (s)
MIN_FIX = 0.012           # desfases menores se dejan (no se perciben)
MIN_Q = 0.05              # calidad mínima de alineación para dar por buena una mezcla a tempo
MAX_PAIRS = 400


def sig(info):
    """Huella barata de un tema (para reconocerlo en otra sesión sin depender de rutas)."""
    return "%.1f|%.2f|%d" % (info.dur, info.bpm, len(info.beats))


def mult_for(a, b, t_mix):
    """Qué múltiplo de tempo usa el motor para pegar B a A (1, 2 o 1/2)."""
    from .ritmo import bpm_at
    ba, bb = bpm_at(a.beats, t_mix), bpm_at(b.beats, b.cue)
    return min((1.0, 2.0, 0.5), key=lambda m: abs(ba * m / bb - 1))


def _onset(info):
    o = getattr(info, "onset", None)
    return None if o is None or len(o) < 16 else o


def _sample(o, t):
    """Envolvente de ataques en los instantes t (s)."""
    x = (np.asarray(t) - SHIFT) * FPS
    return np.interp(x, np.arange(len(o)), o, left=0.0, right=0.0)


def _corr(u, v):
    u, v = u - u.mean(), v - v.mean()
    d = float(np.sqrt((u * u).sum() * (v * v).sum()))
    return float((u * v).sum() / d) if d > 1e-9 else 0.0


def medir(a, b, t_mix, mult=None, nbeats=16):
    """Alineación entre los golpes de A (desde t_mix) y los de B (desde su cue) con el motor pegando B a la grilla de A.
    Devuelve dict(lag, c0, c1): `lag` es el corrimiento (s) a sumar al tiempo leído de B para que calcen, `c0` la
    correlación sin corregir y `c1` la que queda con la corrección. None si no hay datos para medirlo."""
    oa, ob = _onset(a), _onset(b)
    if oa is None or ob is None:
        return None
    mult = mult_for(a, b, t_mix) if mult is None else mult
    n = int(nbeats * a.period * FPS)
    if n < 32:
        return None
    ta = t_mix + np.arange(n) / FPS
    if ta[-1] > a.dur:
        return None
    xa = frac_index(a.beats, ta)
    x0 = float(frac_index(a.beats, t_mix))
    cx = float(frac_index(b.beats, b.cue))
    tb = time_of(b.beats, cx + mult * (xa - x0))
    if tb[0] < 0 or tb[-1] > b.dur:
        return None
    ua = _sample(oa, ta)
    lags = np.arange(-int(MAX_LAG * FPS), int(MAX_LAG * FPS) + 1) / FPS
    cs = np.array([_corr(ua, _sample(ob, tb + d)) for d in lags])
    k0 = int(np.argmin(np.abs(lags)))
    j = int(np.argmax(cs))
    return dict(lag=float(lags[j]), c0=float(cs[k0]), c1=float(cs[j]))


def decidir(m):
    """De una medición, el corrimiento a aplicar (s) y la calidad final. Solo corrige si el desfase se nota y la mejora es clara."""
    if m is None:
        return 0.0, None
    if abs(m["lag"]) >= MIN_FIX and m["c1"] > MIN_Q and m["c1"] >= m["c0"] + 0.04:
        return m["lag"], m["c1"]
    return 0.0, m["c0"]


class Memoria:
    """Lo aprendido, guardado en ~/.mezclon/mezclas.json: por par de temas (corrimiento y calidad) y por tipo de caso (cómo le fue a cada técnica)."""

    def __init__(self, path=None):
        self.path = path or LEDGER
        self.lock = threading.Lock()
        self.d = {"pares": {}, "casos": {}}
        try:
            d = read_json(self.path)
            if isinstance(d.get("pares"), dict) and isinstance(d.get("casos"), dict):
                self.d = d
        except Exception:
            pass

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            write_json(self.path, self.d)
        except Exception:
            pass

    @staticmethod
    def contexto(ratio, kc):
        r = abs(np.log2(max(ratio, 1e-3)))
        return "%s|%s" % ("t0" if r < 0.02 else "t1" if r < 0.06 else "t2", "k0" if kc < 0.3 else "k1" if kc < 0.7 else "k2")

    def par(self, sa, sb):
        p = self.d["pares"].get(sa + ">" + sb)
        return p if isinstance(p, dict) else None

    def anotar(self, sa, sb, move, ctx, lag, q):
        """Guarda cómo salió esta mezcla. El corrimiento se promedia con lo anterior para no depender de una sola medición."""
        with self.lock:
            k = sa + ">" + sb
            p = self.d["pares"].get(k) or {"n": 0, "lag": 0.0, "q": 0.0}
            n = int(p.get("n", 0))
            p["lag"] = (float(p.get("lag", 0.0)) * n + lag) / (n + 1)
            p["q"], p["n"], p["move"] = (float(p.get("q", 0.0)) * n + q) / (n + 1), min(n + 1, 20), move
            self.d["pares"][k] = p
            if len(self.d["pares"]) > MAX_PAIRS:
                self.d["pares"].pop(next(iter(self.d["pares"])))
            c = self.d["casos"].setdefault(ctx, {}).setdefault(move, [0, 0.0])
            c[0], c[1] = min(c[0] + 1, 50), (c[1] * min(c[0], 49) + q) / (min(c[0], 49) + 1)
            self._save()

    def factor(self, move, ctx):
        """Peso extra de una técnica en este tipo de caso según cómo le fue antes (0.6 a 1.4; 1 si hay pocos datos)."""
        c = self.d["casos"].get(ctx, {})
        m = c.get(move)
        tot = sum(v[0] for v in c.values())
        if not m or m[0] < 4 or tot < 10:
            return 1.0
        avg = sum(v[0] * v[1] for v in c.values()) / tot
        return float(np.clip((m[1] + 0.05) / (avg + 0.05), 0.6, 1.4))


_mem = None


def memoria():
    global _mem
    if _mem is None:
        _mem = Memoria()
    return _mem
