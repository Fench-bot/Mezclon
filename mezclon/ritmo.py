"""Motor 2 · ritmo: grilla de beats que sigue al tema aunque el tempo se mueva (bandas en vivo, cumbia, rock),
con índice de beat fraccionario para poder «pegar» un tema al otro beat a beat."""
import numpy as np

from .constants import ASR, FPS, HOP, NFFT

SHIFT = 0.5 * NFFT / ASR                 # el flujo espectral se detecta ~media ventana antes del golpe real
DRIFT_OK = 0.030                         # si la grilla fija nunca se aleja más de 30 ms de los golpes, el tempo es firme: se usa la grilla fija


def dp_beats(o, P, tight=120.0):
    """Seguimiento de beats por programación dinámica (Ellis, 2007) sobre la envolvente de ataques `o` (desvío 1).
    P = período en cuadros. Cada beat elige al anterior entre 1/2 y 2 períodos atrás castigando que se aleje de P:
    así la grilla acompaña los cambios lentos de tempo. Devuelve cuadros (float) de cada beat."""
    n = len(o)
    P = float(P)
    lo, hi = max(1, int(round(P * 0.5))), int(round(P * 2.0))
    offs = np.arange(lo, hi + 1)
    pen = -tight * np.log(offs / P) ** 2
    score = np.asarray(o, np.float64).copy()
    back = np.full(n, -1, np.int64)
    for t in range(lo, n):
        a = max(0, t - hi)
        seg = score[a:t - lo + 1][::-1]
        v = seg + pen[:len(seg)]
        j = int(np.argmax(v))
        if v[j] > 0:                                  # solo se encadena si suma (así no se arrastran silencios)
            score[t] += v[j]
            back[t] = t - offs[j]
    tail = max(0, n - int(1.5 * P))
    t = tail + int(np.argmax(score[tail:]))
    out = [t]
    while back[t] >= 0:
        t = int(back[t])
        out.append(t)
    return np.array(out[::-1], np.float64)


def _smooth_pos(b, sigma=3.0):
    """Suaviza posiciones conservando la tendencia lineal (reflexión impar en los bordes)."""
    if len(b) < 8:
        return b
    from scipy.ndimage import gaussian_filter1d
    k = int(3 * sigma) + 1
    pad = np.pad(b, k, mode="reflect", reflect_type="odd")
    return gaussian_filter1d(pad, sigma)[k:-k]


def grid_beats(bpm, phase, dur):
    """Grilla fija de beats (tempo constante)."""
    P_s = 60.0 / bpm
    t0 = phase * HOP / ASR + SHIFT
    k0 = int(np.floor(-t0 / P_s)) if t0 < 0 else 0
    nb = int((dur - t0) / P_s) + 1
    grid = t0 + (np.arange(nb) + k0) * P_s
    return grid[grid >= 0]


MAX_DP_SECS = 1200          # en videos larguísimos (sets de horas) no se hace el seguimiento fino: alcanza la grilla fija


def build_beats(o, bpm, phase, dur):
    """Devuelve (tiempos de beat en segundos, firme?, deriva máxima en s). `firme` = tempo constante (grilla fija)."""
    grid = grid_beats(bpm, phase, dur)
    if dur > MAX_DP_SECS or len(o) < int(12 * FPS):
        return grid, True, 0.0
    fr = dp_beats(o, 60.0 * FPS / bpm)
    if len(fr) < 12:
        return grid, True, 0.0
    raw = fr * HOP / ASR + SHIFT
    # ¿cuánto se aleja la grilla fija de los golpes reales? (deriva = diferencia con el beat más cercano)
    idx = np.clip(np.searchsorted(grid, raw), 1, len(grid) - 1)
    near = np.where(np.abs(grid[idx] - raw) < np.abs(grid[idx - 1] - raw), grid[idx], grid[idx - 1])
    dev = raw - near
    drift = float(np.percentile(np.abs(dev), 90))
    if drift <= DRIFT_OK:
        return grid, True, drift
    # tempo que se mueve: la grilla sale del seguimiento, extendida con el último período a los dos lados
    b = _smooth_pos(raw)
    d = np.diff(b)
    p0, p1 = float(np.median(d[:8])), float(np.median(d[-8:]))
    pre = []
    t = b[0] - p0
    while t >= 0:
        pre.append(t)
        t -= p0
    post = []
    t = b[-1] + p1
    while t <= dur:
        post.append(t)
        t += p1
    return np.concatenate([np.array(pre[::-1]), b, np.array(post)]), False, drift


# -- índice fraccionario de beat <-> tiempo (extrapola con el período de cada punta)
def frac_index(beats, t):
    t = np.asarray(t, np.float64)
    n = len(beats)
    x = np.interp(t, beats, np.arange(n, dtype=np.float64))
    if n >= 2:
        p0, p1 = beats[1] - beats[0], beats[-1] - beats[-2]
        x = np.where(t < beats[0], (t - beats[0]) / p0, x)
        x = np.where(t > beats[-1], (n - 1) + (t - beats[-1]) / p1, x)
    return x


def time_of(beats, x):
    x = np.asarray(x, np.float64)
    n = len(beats)
    t = np.interp(x, np.arange(n, dtype=np.float64), beats)
    if n >= 2:
        p0, p1 = beats[1] - beats[0], beats[-1] - beats[-2]
        t = np.where(x < 0, beats[0] + x * p0, t)
        t = np.where(x > n - 1, beats[-1] + (x - (n - 1)) * p1, t)
    return t


def period_at(beats, t, span=4):
    """Período (s por beat) alrededor del instante t: promedio de `span` beats a cada lado."""
    x = float(frac_index(beats, t))
    n = len(beats)
    a, b = int(np.clip(round(x) - span, 0, n - 2)), int(np.clip(round(x) + span, 1, n - 1))
    if b <= a:
        b = min(n - 1, a + 1)
    return float((beats[b] - beats[a]) / max(1, b - a))


def bpm_at(beats, t):
    return 60.0 / period_at(beats, t)
