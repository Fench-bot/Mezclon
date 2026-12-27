"""Análisis de cada tema: tempo, grilla de beats, tonalidad, sonoridad y tramo útil."""
import math

import numpy as np
from scipy import signal
from scipy.ndimage import uniform_filter1d, gaussian_filter1d

from .i18n import tr
from .constants import ASR, FPS, HOP, NFFT
from .media import apply_cuts, decode
from .profiles import CONF_MIN
from . import aipack
from .ritmo import SHIFT, build_beats, grid_beats
from .forma import analyze_form


# ---------------------------------------------------------------------------
# Análisis: BPM, beats, compás, energía, balance espectral
# ---------------------------------------------------------------------------
class Info:
    pass


def _tempo_estimate(o, lo, hi):
    n = len(o)
    f = np.fft.rfft(o, 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac = ac / (n - np.arange(n))
    bpms = np.arange(60.0, 200.01, 0.25)
    lags = 60.0 * FPS / bpms
    x = np.arange(n)
    val = np.interp(lags, x, ac) + 0.5 * np.interp(2 * lags, x, ac) + 0.25 * np.interp(4 * lags, x, ac)
    center = math.sqrt(lo * hi)
    prior = np.exp(-0.5 * (np.log2(bpms / center) / 0.55) ** 2)
    bpm = float(bpms[np.argmax(val * prior)])
    if bpm > hi and bpm / 2 >= lo * 0.9:
        bpm /= 2
    elif bpm < lo and bpm * 2 <= hi * 1.1:
        bpm *= 2
    return bpm


def _refine(o, bpm0):
    n = len(o)
    best = (-1.0, bpm0, 0.0)
    for bpm in np.arange(bpm0 - 1.5, bpm0 + 1.5001, 0.02):
        P = 60.0 * FPS / bpm
        K = int((n - 1) // P)
        if K < 8:
            continue
        k = np.arange(K)
        phs = np.arange(0, P, 0.25)
        idx = np.clip(np.round(phs[:, None] + k[None, :] * P).astype(int), 0, n - 1)
        sc = o[idx].sum(1) / K
        j = int(np.argmax(sc))
        if sc[j] > best[0]:
            best = (float(sc[j]), float(bpm), float(phs[j]))
    return best[1], best[2]


def _song_span(o, rms, grid, med, dur):
    """Busca el tramo donde suena la canción (los golpes caen sobre una grilla estable de beats) y
    descarta intro hablada / escenas / final sin música. Devuelve (confianza de la grilla, inicio_s, fin_s);
    inicio y fin son None si no se puede asegurar (ej. baladas sin batería: ahí no se recorta nada)."""
    n = len(o)
    g = np.asarray(grid, int)
    g = g[(g >= 2) & (g < n - 2)]
    if len(g) < 16:
        return 0.0, None, None
    gm = np.zeros(n, bool)
    for d in (-1, 0, 1):
        gm[np.clip(g + d, 0, n - 1)] = True
    conf = float(o[gm].mean() / (o.mean() + 1e-9))
    W, H = int(6 * FPS), int(0.5 * FPS)
    if conf < CONF_MIN or n < 4 * W:
        return conf, None, None
    st = np.arange(0, n - W + 1, H)
    good = np.zeros(len(st), bool)
    for i, s0 in enumerate(st):
        seg, m = o[s0:s0 + W], gm[s0:s0 + W]
        sc = (seg[m].mean() + 1e-9) / (seg.mean() + 1e-9)
        good[i] = sc > 1.35 and rms[s0:s0 + W].mean() > 0.2 * med
    i = 0                                   # cerrar huecos de hasta 4 s (quiebres dentro de la canción)
    while i < len(good):
        if good[i]:
            i += 1
            continue
        j = i
        while j < len(good) and not good[j]:
            j += 1
        if i > 0 and j < len(good) and j - i <= 8:
            good[i:j] = True
        i = j
    runs, i = [], 0
    while i < len(good):
        if not good[i]:
            i += 1
            continue
        j = i
        while j < len(good) and good[j]:
            j += 1
        if j - i >= 12:
            runs.append((i, j))
        i = j
    if not runs:
        return conf, None, None
    s_f = int(st[runs[0][0]])
    e_f = int(min(n, st[runs[-1][1] - 1] + W))
    bs = np.max([o[np.clip(g + d, 0, n - 1)] for d in (-2, -1, 0, 1, 2)], axis=0)
    inside = (g >= s_f) & (g < e_f)
    if inside.sum() < 16:
        return conf, None, None
    ref = float(np.median(bs[inside]))
    hit = (bs >= 0.45 * ref).astype(int)                    # ¿hay un golpe fuerte sobre ese beat?
    rm = np.convolve(hit, np.ones(8, int), "valid")          # golpes en los próximos 8 beats (el habla casi nunca cae sobre la grilla)
    first = [i for i in range(len(rm)) if g[i] >= max(0, s_f - W // 2) and rm[i] >= 7 and hit[i]]
    last = [i + 7 for i in range(len(rm)) if g[i + 7] <= e_f and rm[i] >= 7 and hit[i + 7]]
    if not first or not last or last[-1] <= first[0]:
        return conf, None, None
    i0, j0 = first[0], last[-1]
    rs = uniform_filter1d(rms, 9)
    lvl = float(np.median(rs[g[i0]:g[j0]]))
    e = int(g[j0])
    lim = min(n - 2, e + int(3.5 * FPS))
    while e < lim and rs[e + 1] > 0.3 * lvl:               # deja sonar el último acorde
        e += 1
    start_t = g[i0] * HOP / ASR + 0.5 * NFFT / ASR - 0.02
    end_t = e * HOP / ASR + 0.5 * NFFT / ASR
    if end_t - start_t < max(30.0, 0.4 * dur):
        return conf, None, None
    return conf, max(0.0, start_t), end_t

NORM = {"on": True, "level": True, "target": -17.5}   # volumen entre temas (Configuración > General): activado, nivelar dentro del tema y sonoridad objetivo (escala aprox. de LUFS)

LEVEL_STRENGTH, LEVEL_MAX_DB = 0.5, 2.5      # nivelación dentro del tema: corrige la mitad de la diferencia, hasta 2,5 dB
GAIN_MIN, GAIN_MAX, PEAK_MAX = 0.25, 4.0, 3.0

_KS_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])

_KS_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def _weighted_cumsum(y, sr):
    hp1 = signal.butter(2, 100.0 / (sr / 2), "high", output="sos")
    hp2 = signal.butter(2, 2000.0 / (sr / 2), "high", output="sos")
    yw = signal.sosfilt(hp1, y) + 0.58 * signal.sosfilt(hp2, y)      # corta graves y realza agudos, como el oído
    return np.concatenate([[0.0], np.cumsum(yw.astype(np.float64) ** 2)])


def loudness(y, sr):
    """Sonoridad aproximada (parecida a LUFS integrado): filtro de ponderación, bloques de 400 ms y compuertas."""
    if len(y) < sr:
        return -70.0
    sq = _weighted_cumsum(y, sr)
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    st = np.arange(0, len(y) - blk, hop)
    if len(st) == 0:
        return -70.0
    ms = (sq[st + blk] - sq[st]) / blk
    lk = -0.691 + 10 * np.log10(ms + 1e-12)
    ms1 = ms[lk > -70]
    if len(ms1) == 0:
        return -70.0
    rel = -0.691 + 10 * np.log10(ms1.mean()) - 10
    ms2 = ms[lk > max(-70, rel)]
    return float(-0.691 + 10 * np.log10(ms2.mean() + 1e-12)) if len(ms2) else -70.0


def level_curve(y, sr, integrated, t_start):
    """Corrección lenta de volumen DENTRO del tema, una vez por segundo: sube un poco los tramos flojos (intro, quiebres) y baja un poco los fuertes.
    Devuelve (tiempos en segundos de la canción, ganancia lineal). Corrige la mitad de la diferencia con el promedio, hasta ±2,5 dB, y suavizada."""
    if len(y) < 8 * sr or integrated < -69:
        return np.array([0.0]), np.array([1.0], np.float32)
    sq = _weighted_cumsum(y, sr)
    win = int(3.0 * sr)
    c = np.arange(0, len(y) - win, sr)                                 # ventanas de 3 s, una por segundo
    if len(c) < 3:
        return np.array([0.0]), np.array([1.0], np.float32)
    lk = -0.691 + 10 * np.log10((sq[c + win] - sq[c]) / win + 1e-12)
    off = np.where(lk > integrated - 25, LEVEL_STRENGTH * (integrated - lk), 0.0)      # silencios y fundidos: no se tocan
    off = uniform_filter1d(np.clip(off, -LEVEL_MAX_DB, LEVEL_MAX_DB), 7, mode="nearest")
    t = t_start + c / sr + 1.5
    return t.astype(np.float64), (10 ** (off / 20.0)).astype(np.float32)


def track_gain(info):
    """Ganancia fija del tema según la sonoridad objetivo elegida (se calcula al sonar, así cambiarla en Configuración vale enseguida)."""
    loud = getattr(info, "loud", -70.0)
    if loud <= -69:
        return 1.0
    g = 10 ** ((NORM["target"] - loud) / 20.0)
    return float(np.clip(min(g, PEAK_MAX / max(getattr(info, "peak", 1.0), 1e-3)), GAIN_MIN, GAIN_MAX))


def camelot(pc, minor):
    """Tonalidad (nota 0-11, modo) a código Camelot, por ejemplo (0, mayor) = 8B y (9, menor) = 8A."""
    major_pc = (pc + 3) % 12 if minor else pc
    return "%d%s" % (((major_pc * 7) % 12 + 7) % 12 + 1, "A" if minor else "B")


def detect_key(y, sr, a, b):
    """Tonalidad por perfiles de Krumhansl sobre un cromagrama. Devuelve (código Camelot, confianza 0-1) o (None, 0)."""
    seg = y[int(a * sr): int(b * sr)]
    if len(seg) > 90 * sr:
        mid = len(seg) // 2
        seg = seg[mid - 45 * sr: mid + 45 * sr]
    n, hop = 4096, 2048
    if len(seg) < n * 6:
        return None, 0.0
    fr = np.lib.stride_tricks.sliding_window_view(seg.astype(np.float32), n)[::hop]
    mag = np.sqrt(np.abs(np.fft.rfft(fr * np.hanning(n).astype(np.float32), axis=1))).sum(0)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    sel = (f >= 65) & (f <= 2100)
    pc = np.round(12 * np.log2(f[sel] / 440.0) + 69).astype(int) % 12
    chroma = np.bincount(pc, weights=mag[sel], minlength=12)
    if chroma.std() < 1e-9:
        return None, 0.0
    sc = []
    for k in range(12):
        sc.append((np.corrcoef(np.roll(_KS_MAJ, k), chroma)[0, 1], k, False))
        sc.append((np.corrcoef(np.roll(_KS_MIN, k), chroma)[0, 1], k, True))
    sc.sort(reverse=True)
    return camelot(sc[0][1], sc[0][2]), float(sc[0][0])      # confianza = qué tan bien calza con el perfil


def key_cost(ka, kb, conf_a=1.0, conf_b=1.0):
    """0 = tonalidades que combinan (misma, vecina en la rueda Camelot o relativa), 1 = chocan. 0.5 si no se sabe."""
    if not ka or not kb or min(conf_a, conf_b) < KEY_MIN_CONF:
        return 0.5
    na, nb = int(ka[:-1]), int(kb[:-1])
    d = min((na - nb) % 12, (nb - na) % 12)
    if ka[-1] == kb[-1]:
        return (0.0, 0.1, 0.4, 0.9, 1.0, 1.0, 1.0)[d]      # d=2: «salto de energía» (+2), suena bien si sube
    return (0.1, 0.7, 1.0, 1.0, 1.0, 1.0, 1.0)[d]

KEY_MIN_CONF = 0.5


def analyze(path, prof, clean=True, cuts=None):
    y = apply_cuts(decode(path, ASR, 1), ASR, cuts)
    if len(y) < ASR * 10:
        raise ValueError(tr("canción demasiado corta"))
    dur = len(y) / ASR
    nfr = 1 + (len(y) - NFFT) // HOP
    win = np.hanning(NFFT).astype(np.float32)
    freqs = np.fft.rfftfreq(NFFT, 1.0 / ASR)
    nb = int(np.searchsorted(freqs, 5000))
    nlow = int(np.searchsorted(freqs, 150))
    i200 = int(np.searchsorted(freqs, 200))
    i2500 = int(np.searchsorted(freqs, 2500))
    flux = np.zeros(nfr)
    lflux = np.zeros(nfr)
    rms = np.zeros(nfr)
    bands = np.zeros((nfr, 3))
    fp_edges = np.geomspace(50, 8000, 17)
    fp_idx = np.searchsorted(freqs, fp_edges)
    for k in range(1, len(fp_idx)):
        fp_idx[k] = max(fp_idx[k], fp_idx[k - 1] + 1)
    fpb = np.zeros((nfr, 16))
    prev = None
    for s in range(0, nfr, 2048):
        e = min(nfr, s + 2048)
        idx = (np.arange(s, e) * HOP)[:, None] + np.arange(NFFT)[None, :]
        fr = y[idx]
        rms[s:e] = np.sqrt((fr ** 2).mean(1))
        mag = np.abs(np.fft.rfft(fr * win, axis=1))
        pw = mag ** 2
        bands[s:e, 0] = pw[:, :i200].sum(1)
        bands[s:e, 1] = pw[:, i200:i2500].sum(1)
        bands[s:e, 2] = pw[:, i2500:].sum(1)
        fpb[s:e] = np.add.reduceat(pw, fp_idx, axis=1)[:, :16]
        lm = np.log1p(10 * mag[:, :nb])
        d = np.diff(lm, axis=0, prepend=(prev if prev is not None else lm[:1]))
        d = np.maximum(d, 0)
        flux[s:e] = d.sum(1)
        lflux[s:e] = d[:, :nlow].sum(1)
        prev = lm[-1:]

    pos_rms = rms[rms > 0]
    med = float(np.median(pos_rms)) if len(pos_rms) else 1e-6
    act = np.where(rms > 0.1 * med)[0]
    if len(act) == 0:
        raise ValueError(tr("audio vacío"))
    active_start = act[0] * HOP / ASR
    play_end = min(dur, (act[-1] * HOP + NFFT) / ASR)

    o = flux - uniform_filter1d(flux, max(3, int(0.5 * FPS)))
    o = gaussian_filter1d(np.maximum(o, 0), 1.0)
    o = o / (o.std() + 1e-9)
    lo, hi = prof["bpm"]
    bpm0 = _tempo_estimate(o, lo, hi)
    bpm, phase = _refine(o, bpm0)
    # Motor 2: grilla de beats que acompaña al tema (firme = tempo constante; si no, sale del seguimiento de beats)
    try:
        beats, firm, drift = build_beats(o, bpm, phase, dur)
    except Exception:                            # si el seguimiento fino falla con algún audio raro, queda la grilla fija de siempre
        beats, firm, drift = grid_beats(bpm, phase, dur), True, 0.0
    ai = aipack.analyze(y, bpm)                  # Paquete IA (si está instalado): beats y compases del modelo; si no, queda el análisis propio
    if ai is not None:
        beats, firm, drift = ai["beats"], ai["firm"], ai["drift"]
    if len(beats) < 8:
        raise ValueError(tr("no se pudo medir el ritmo"))
    P = float(np.median(np.diff(beats)))
    bpm = 60.0 / P
    t0 = float(beats[0])

    # downbeat: el golpe de bombo más fuerte entre los 4 beats del compás
    gfr = np.round((beats - SHIFT) * FPS).astype(int)
    vi = np.where((gfr > 1) & (gfr < nfr - 2))[0]
    bf = gfr[vi]
    strength = np.array([lflux[b - 1:b + 2].max() for b in bf]) if len(bf) else np.zeros(4)
    off = 0
    if len(strength) >= 8:
        off = int((vi[0] + np.argmax([strength[i::4].mean() for i in range(4)])) % 4)
    if ai is not None and ai["off"] is not None:
        off = ai["off"]
    # limpieza: recortar intro hablada / final sin música (solo si la grilla de beats es confiable)
    conf, s_t, e_t = _song_span(o, rms, gfr, med, dur)
    trim_lead = trim_tail = 0.0
    if clean and s_t is not None:
        if s_t - active_start > 3.0:
            trim_lead, active_start = s_t - active_start, s_t
        if play_end - e_t > 3.0:
            trim_tail, play_end = play_end - e_t, e_t
    k0 = int(np.searchsorted(beats, active_start - 0.02))
    k0 = min(k0, len(beats) - 5)
    cue_k = k0 + ((off - k0) % 4)

    # volumen y balance espectral
    sel = rms > 0.3 * med
    seg_y = y[int(active_start * ASR): max(int(play_end * ASR), int(active_start * ASR) + ASR)]
    loud = loudness(seg_y, ASR)
    peak = float(np.percentile(np.abs(seg_y), 99.9)) if len(seg_y) else 1.0
    key, key_conf = detect_key(y, ASR, active_start, play_end)
    bp = bands[sel].sum(0) if sel.any() else bands.sum(0)
    share = bp / (bp.sum() + 1e-12)
    eq = [float(np.clip((t / max(s_, 1e-4)) ** 0.25, 0.7, 1.4)) for t, s_ in zip(prof["target"], share)]

    inf = Info()
    inf.dur, inf.bpm, inf.t0, inf.period = dur, bpm, t0, P
    inf.cue_k, inf.cue = cue_k, float(beats[cue_k])
    inf.beats, inf.firm, inf.drift, inf.ai = beats, firm, drift, ai is not None
    inf.active_start, inf.play_end = active_start, play_end
    inf.eq = eq
    inf.loud, inf.peak, inf.key, inf.key_conf = loud, peak, key, key_conf
    inf.gain = track_gain(inf)
    inf.lv_t, inf.lv_g = level_curve(seg_y, ASR, loud, active_start)
    inf.energy = float(flux.mean())
    inf.conf, inf.trim_lead, inf.trim_tail = conf, trim_lead, trim_tail
    # huella: energía por 16 bandas cada ~0.5 s, solo del tramo "canción", normalizada
    wf = max(1, int(0.5 * FPS))
    dt = wf * HOP / ASR
    pooled = np.log(fpb + 1e-3)[: (nfr // wf) * wf].reshape(-1, wf, 16).mean(1)
    seg = pooled[int(active_start / dt): max(int(play_end / dt), int(active_start / dt) + 1)]
    if len(seg) >= 8:
        seg = (seg - seg.mean(0)) / (seg.std(0) + 1e-6)
    inf.fp = seg.astype(np.float32)
    inf.onset = o.astype(np.float32)                 # envolvente de ataques: sirve para medir la alineación de las mezclas
    try:
        inf.form = analyze_form(beats, cue_k, fpb, rms, active_start, play_end)
    except Exception:
        inf.form = None
    return inf
