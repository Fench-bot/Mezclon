"""Elección de la técnica de transición y armado del plan de mezcla."""
import math
import random

import numpy as np

from .analysis import key_cost
from . import evaluar
from .ritmo import bpm_at, frac_index, time_of
from .constants import SR
from .profiles import CONF_MIN, MOVES


# ---------------------------------------------------------------------------
# Plan de mezcla: qué técnica usa el DJ y dónde
# ---------------------------------------------------------------------------
def compat(a, b, limit, ta=None, tb=None):
    """¿Se pueden mezclar a tempo? Hace falta grilla confiable en los dos temas y tempos parecidos
    (se comparan los tempos en el punto de mezcla, no los promedios, porque en vivo el tempo se mueve)."""
    if a.conf < CONF_MIN or b.conf < CONF_MIN:
        return False
    ba = bpm_at(a.beats, a.cue if ta is None else ta)
    bb = bpm_at(b.beats, b.cue if tb is None else tb)
    r = min(abs(ba * m / bb - 1) for m in (1.0, 2.0, 0.5))
    return r <= limit


def move_weights(a, b, prof, ok):
    """Pesos de cada técnica: lo que suele tocar ese género, ajustado a ESTE par de temas (tonalidad, energía, ritmo)."""
    w = {m: float(x) for m, x in prof["moves"].items() if ok or not MOVES[m]["sync"]}
    if not ok and "free_blend" not in w:
        w["free_blend"] = 6.0                   # tempos distintos: mezcla larga y suave, sin forzar beats
    kc = key_cost(getattr(a, "key", None), getattr(b, "key", None), getattr(a, "key_conf", 0), getattr(b, "key_conf", 0))
    en = (b.energy - a.energy) / (a.energy + 1e-9)

    def mul(names, f):
        for n in names:
            if n in w:
                w[n] *= f
    if kc >= 0.7:
        mul(("bass_kill",), 1.6)                               # tonalidades que chocan: mezclas tapadas o cortas, que no dejan convivir las melodías
        mul(("filter_blend", "lp_open", "quick_swap"), 1.8)
        mul(("eq_blend", "slow_fade"), 0.4)
    elif kc <= 0.1:
        mul(("eq_blend", "slow_fade"), 1.3)
    if en > 0.25:                               # el que entra es más intenso: entra abriéndose
        mul(("lp_open", "bass_swap"), 1.4)
        mul(("slow_fade",), 0.6)
    elif en < -0.25:                            # baja la intensidad: fundido más largo
        mul(("slow_fade", "eq_blend"), 1.4)
        mul(("quick_swap",), 0.6)
    return w


def _contexto(a, b, ta=None):
    from .ritmo import bpm_at
    ba = bpm_at(a.beats, a.cue if ta is None else ta)
    bb = bpm_at(b.beats, b.cue)
    r = min((ba * m / bb for m in (1.0, 2.0, 0.5)), key=lambda v: abs(v - 1))
    kc = key_cost(getattr(a, "key", None), getattr(b, "key", None), getattr(a, "key_conf", 0), getattr(b, "key_conf", 0))
    return evaluar.Memoria.contexto(r, kc)


def choose_move(a, b, prof, last, ta=None):
    ok = compat(a, b, prof["limit"], ta=ta)
    w = move_weights(a, b, prof, ok)
    ctx = _contexto(a, b, ta)
    mem = evaluar.memoria()
    w = {m: x * mem.factor(m, ctx) for m, x in w.items()}      # lo aprendido: las técnicas que en casos parecidos salieron mal pesan menos
    opts = list(w.items())
    if last and len(opts) > 1:
        opts = [(m, x) for m, x in opts if m != last] or opts
    names, weights = zip(*opts)
    return random.choices(names, weights)[0]


def smooth(p, a, b):
    x = np.clip((p - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def curves(move, p):
    """Ganancias por banda (graves, medios, agudos) de (saliente, entrante) en una mezcla solapada.
    Los graves nunca suenan juntos (se intercambian en el cambio de frase); medios y agudos conviven en el tramo
    central y se compensa el nivel para que la suma no suba."""
    if move == "bass_kill":                     # los graves del saliente se cortan temprano y los del nuevo vuelven recién a mitad
        lb_out, lb_in = 1 - smooth(p, 0.2, 0.26), smooth(p, 0.5, 0.53)
        mi_in, hi_in = smooth(p, 0.04, 0.40), smooth(p, 0.0, 0.30)
        mi_out, hi_out = 1 - smooth(p, 0.60, 0.98), 1 - smooth(p, 0.52, 0.92)
        comp = (1.0 + np.minimum(mi_in, mi_out)) ** -0.6
        return ((lb_out * comp, mi_out * comp, hi_out * comp), (lb_in * comp, mi_in * comp, hi_in * comp))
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


def _win(x, i, n):
    """Promedio de x en los n compases desde el i (los que existan)."""
    seg = x[i:i + n]
    return float(np.mean(seg)) if len(seg) else 0.0


def pick_exit(a, b, beats, lo, hi):
    """Elige en qué compás de A empezar a mezclar y cuántos beats dura el solape.
    Puntúa cada candidato: que no suenen dos voces a la vez (voz de A en ese tramo x voz de B en su intro), que A esté en su cierre
    (outro) o en un cambio de sección, que caiga en inicio de frase, y que A suene lo más completo posible.
    Devuelve (tiempo en s, beats) o None si no hay forma de A."""
    fa, fb = a.form, b.form
    if fa is None:
        return None
    ts = fa["t"]
    P = a.period
    cands = [i for i in range(len(ts)) if lo - 0.01 <= ts[i] <= hi + 0.01]
    if not cands:
        return None
    # el tema que entra arranca en su cue: ¿qué tan cargado de voz viene?
    if fb is not None:
        jb = int(np.argmin(np.abs(fb["t"] - b.cue)))
    best = None
    for i in cands:
        for nb in (beats, max(8, beats // 2)):
            nbar = max(1, nb // 4)
            if ts[i] + nb * P > a.play_end - 0.5:
                continue
            vA = _win(fa["v"], i, nbar)
            vB = _win(fb["v"], jb, nbar) if fb is not None else 0.5
            sc = -1.2 * vA * vB - 0.25 * (vA + vB) * 0.5
            if fa.get("outro_t") is not None and ts[i] >= fa["outro_t"] - 0.01:
                sc += 0.6
            sc += 0.4 * float(fa["nov"][i]) + (0.15 if (i % 8 == 0) else 0.0)
            sc += 0.3 * (ts[i] - lo) / max(hi - lo, 1e-6)
            sc += 0.1 if nb == beats else 0.0
            if best is None or sc > best[0]:
                best = (sc, float(ts[i]), nb)
    return None if best is None else (best[1], best[2])


def plan_mix(a, b, prof, from_sec, last_move=None):
    """Decide la técnica y el momento exacto: busca el mejor compás de A para salir (no el último posible) y deja el solape pegado a beats reales."""
    P = a.period
    span = max(a.play_end - a.cue, 1.0)
    mp = min(max(prof["max_play"], 0.86 * span), 0.9 * span)      # el tema suena casi completo: se mezcla recién en su cierre
    ta = float(np.clip(a.cue + 0.8 * mp, from_sec, max(from_sec, a.play_end - 20.0)))   # tempo esperado en el punto de mezcla
    move = choose_move(a, b, prof, last_move, ta)
    spec = MOVES[move]
    beats = prof["beats"] if spec["sync"] else 0
    if beats and spec.get("scale", 1) != 1:
        beats = max(8, int(beats * spec["scale"]) // 4 * 4)
    clash = prof.get("harm") and key_cost(getattr(a, "key", None), getattr(b, "key", None),
                                          getattr(a, "key_conf", 0), getattr(b, "key_conf", 0)) >= 0.7
    if clash and beats > 8:                      # tonalidades que chocan: se las deja convivir menos tiempo
        beats = max(8, beats // 2)
    fb = getattr(b, "form", None)
    if beats > 16 and fb is not None and fb["intro"] == 0:   # el que entra arranca con todo (y con voz): solape más corto
        beats = 16
    secs = min(prof["secs"], 10.0) if move == "free_blend" else 0.0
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
        secs = max(1.5, min(prof["secs"], 10.0, a.play_end - earliest - 1.0))
        latest = a.play_end - (secs + 0.5)
    hi = max(min(latest, a.cue + mp), earliest)
    mix_t = None
    if a.conf >= CONF_MIN and beats:
        lo = max(earliest, min(hi, a.cue + 0.80 * mp))      # un tema suena al menos ~70 % de su duración
        ex = pick_exit(a, b, beats, lo, hi)
        if ex is not None:
            mix_t, beats = ex
    if mix_t is None:
        target = hi
        if a.conf >= CONF_MIN:                  # con grilla confiable, arrancar en un cambio de frase (16 beats)
            ki = float(frac_index(a.beats, target))
            kk = int(math.floor(ki))
            kk -= (kk - a.cue_k) % 16
            if a.beats[kk] < earliest:
                kk = int(math.ceil(float(frac_index(a.beats, earliest))))
                kk += (a.cue_k - kk) % 4
            mix_t = float(time_of(a.beats, kk))
        else:
            mix_t = target
    while beats > 4 and mix_t + beats * P > a.play_end - 0.5:
        beats -= 4
    pl = Plan()
    pl.move, pl.pre, pl.beats, pl.secs = move, pre, beats, secs
    pl.mix_src = mix_t * SR
    pl.cue_src = b.cue * SR
    pl.limit = prof["limit"]
    pl.dphase, pl.quality, pl.eval = 0.0, None, ""
    if beats and spec["sync"] and spec["ov"] and a.conf >= CONF_MIN and b.conf >= CONF_MIN and compat(a, b, prof["limit"], ta=mix_t):
        _autoevaluar(pl, a, b, mix_t, move, prof)
    return pl


def _autoevaluar(pl, a, b, mix_t, move, prof):
    """Mide la alineación de ritmo de esta mezcla, corrige el desfase y lo anota. Si el mismo par ya salió mal antes, cambia a mezcla libre."""
    try:
        mem = evaluar.memoria()
        sa, sb = evaluar.sig(a), evaluar.sig(b)
        prev = mem.par(sa, sb)
        m = evaluar.medir(a, b, mix_t, nbeats=min(pl.beats, 16))
        lag, q = evaluar.decidir(m)
        if m is not None and prev and prev.get("n", 0) >= 2 and abs(prev["lag"] - m["lag"]) > 0.02 and abs(prev["lag"]) >= evaluar.MIN_FIX:
            lag = prev["lag"] if m["c0"] + 0.04 < m["c1"] else lag      # la medición actual dudosa: se confía en lo aprendido de este par
        if q is None:
            return
        if prev and prev.get("n", 0) >= 2 and prev.get("q", 1.0) < evaluar.MIN_Q and q < evaluar.MIN_Q:
            pl.eval = "par_malo"                                       # ya salió mal antes y sigue mal: no se fuerza el ritmo
            pl.move, pl.pre, pl.beats, pl.secs = "free_blend", 0, 0, min(prof["secs"], 10.0)
            return
        pl.dphase, pl.quality = float(lag), float(q)
        pl.eval = "corregida" if lag else ("ok" if q >= evaluar.MIN_Q else "dudosa")
        mem.anotar(sa, sb, move, _contexto(a, b, mix_t), float(lag), float(q))
    except Exception:
        pass
