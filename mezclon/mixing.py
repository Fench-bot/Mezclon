"""Elección de la técnica de transición y armado del plan de mezcla."""
import math
import random

import numpy as np

from .analysis import key_cost
from .constants import SR
from .profiles import CONF_MIN, MOVES


# ---------------------------------------------------------------------------
# Plan de mezcla: qué técnica usa el DJ y dónde
# ---------------------------------------------------------------------------
def compat(a, b, limit):
    """¿Se pueden mezclar a tempo? Hace falta grilla confiable en los dos temas y tempos parecidos."""
    if a.conf < CONF_MIN or b.conf < CONF_MIN:
        return False
    r = min(abs(a.bpm * m / b.bpm - 1) for m in (1.0, 2.0, 0.5))
    return r <= limit


def choose_move(a, b, prof, last):
    ok = compat(a, b, prof["limit"])
    opts = [(m, w) for m, w in prof["moves"].items() if ok or not MOVES[m]["sync"]]
    if not ok and not any(m == "free_blend" for m, _ in opts):
        opts.append(("free_blend", 6))          # tempos distintos: mezcla larga y suave, sin forzar beats
    if last and len(opts) > 1:
        opts = [(m, w) for m, w in opts if m != last] or opts
    names, weights = zip(*opts)
    return random.choices(names, weights)[0]


def smooth(p, a, b):
    x = np.clip((p - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def curves(move, p):
    """Ganancias por banda (graves, medios, agudos) de (saliente, entrante) en una mezcla solapada.
    Los graves nunca suenan juntos (se intercambian en el cambio de frase); medios y agudos conviven en el tramo
    central y se compensa el nivel para que la suma no suba."""
    if move in ("bass_swap", "filter_blend", "quick_swap", "lp_open"):   # el nuevo entra sin graves y se los queda de golpe
        lb = smooth(p, 0.485, 0.515)
    elif move == "slow_fade":                   # intercambio de graves muy gradual
        lb = smooth(p, 0.34, 0.66)
    else:                                       # eq_blend / free_blend: intercambio de graves gradual
        lb = smooth(p, 0.44, 0.56)
    if move == "slow_fade":
        mi_in, hi_in = smooth(p, 0.02, 0.52), smooth(p, 0.0, 0.40)
        mi_out, hi_out = 1 - smooth(p, 0.48, 1.0), 1 - smooth(p, 0.40, 0.94)
    else:
        mi_in, hi_in = smooth(p, 0.04, 0.40), smooth(p, 0.0, 0.30)
        mi_out, hi_out = 1 - smooth(p, 0.60, 0.98), 1 - smooth(p, 0.52, 0.92)
    comp = (1.0 + np.minimum(mi_in, mi_out)) ** -0.6
    return (((1 - lb) * comp, mi_out * comp, hi_out * comp),
            (lb * comp, mi_in * comp, hi_in * comp))


class Plan:
    pass


def plan_mix(a, b, prof, from_sec, last_move=None):
    """Decide la técnica y en qué momento de A empieza (alineado a frase si la grilla es confiable)."""
    P = a.period
    move = choose_move(a, b, prof, last_move)
    spec = MOVES[move]
    beats = prof["beats"] if spec["sync"] else 0
    if beats and spec.get("scale", 1) != 1:
        beats = max(8, int(beats * spec["scale"]) // 4 * 4)
    clash = prof.get("harm") and key_cost(getattr(a, "key", None), getattr(b, "key", None),
                                          getattr(a, "key_conf", 0), getattr(b, "key_conf", 0)) >= 0.7
    if clash and beats > 8:                      # tonalidades que chocan: se las deja convivir menos tiempo
        beats = max(8, beats // 2)
    secs = prof["secs"] if move == "free_blend" else 0.0
    pre = spec["pre"]
    short = min(a.play_end - a.active_start, b.play_end - b.active_start)
    while beats > 8 and beats * P > 0.4 * short:        # temas cortos: mezcla proporcionalmente más corta
        beats //= 2
    secs = min(secs, max(4.0, 0.4 * short))

    def need(beats, secs, pre, ov):
        return (beats * P if beats else secs) + 0.5 if ov else (pre + 1) * P + 0.5

    earliest = from_sec + pre * P
    latest = a.play_end - need(beats, secs, pre, spec["ov"])
    if latest < earliest:                       # tema corto o plan tardío: mezcla libre con lo que quede
        move, pre, beats = "free_blend", 0, 0
        earliest = from_sec
        secs = max(1.5, min(prof["secs"], a.play_end - earliest - 1.0))
        latest = a.play_end - (secs + 0.5)
    target = max(min(latest, a.cue + prof["max_play"]), earliest)
    if a.conf >= CONF_MIN:                      # con grilla confiable, arrancar en un cambio de frase (16 beats)
        def snap(t, grid, up):
            k = (t - a.t0) / P
            kk = math.ceil(k) if up else math.floor(k)
            r = (kk - a.cue_k) % grid
            return kk + ((grid - r) % grid if up else -r)
        kk = snap(target, 16, False)
        if a.t0 + kk * P < earliest:
            kk = snap(earliest, 4, True)
        mix_t = a.t0 + kk * P
    else:
        mix_t = target
    while beats > 4 and mix_t + beats * P > a.play_end - 0.5:
        beats -= 4
    pl = Plan()
    pl.move, pl.pre, pl.beats, pl.secs = move, pre, beats, secs
    pl.mix_src = mix_t * SR
    pl.cue_src = b.cue * SR
    pl.limit = prof["limit"]
    return pl
