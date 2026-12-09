"""Motor 2 · forma del tema: energía y «presencia de voz» compás a compás, entrada de la base (intro) y salida (outro).
Sirve para elegir DÓNDE mezclar: salir en un tramo sin voz y entrar donde el otro tema recién empieza, para que dos voces no se pisen."""
import numpy as np
from scipy.ndimage import median_filter

from .constants import FPS

MID = slice(5, 13)            # bandas de ~300 Hz a ~4 kHz (de las 16 bandas logarítmicas de 50 Hz a 8 kHz): ahí vive la voz
LOW = slice(0, 4)             # bombo y bajo


def vocal_proxy(fpb):
    """Presencia de voz/melodía por cuadro (0-1 aprox.). Sin IA: lo «armónico» de los medios, es decir lo que se sostiene en el tiempo
    (voz, sintes, guitarras), frente a lo percusivo (que cambia de golpe). Es una estimación, no un detector perfecto."""
    m = np.log1p(fpb[:, MID] * 1e-2)
    H = median_filter(m, size=(25, 1), mode="nearest")        # horizontal: lo que dura
    P = median_filter(m, size=(1, 5), mode="nearest")         # vertical: lo que es ancho de banda (golpes)
    share = H / (H + P + 1e-9)
    lvl = m.mean(1)
    return share.mean(1) * lvl


def bar_features(beats, cue_i, fpb, rms, active_start, play_end):
    """Por compás (4 beats desde el uno): tiempo de inicio, energía, graves, voz. Todo normalizado por el propio tema (0-1)."""
    idx = np.arange(cue_i, len(beats) - 4, 4)
    ts = beats[idx]
    ok = (ts >= active_start - 0.5) & (ts + 4 * (beats[idx + 4] - beats[idx]) / 4 <= play_end + 0.5)
    idx, ts = idx[ok], ts[ok]
    if len(idx) < 4:
        return None
    nfr = len(rms)
    fv = vocal_proxy(fpb)
    lw = fpb[:, LOW].sum(1)
    E, L, V, F = [], [], [], []
    for k in idx:
        a = int(beats[k] * FPS)
        b = int(beats[k + 4] * FPS)
        a, b = max(0, min(a, nfr - 1)), max(a + 1, min(b, nfr))
        E.append(float(rms[a:b].mean()))
        L.append(float(lw[a:b].mean()))
        V.append(float(fv[a:b].mean()))
        F.append(np.log(fpb[a:b].mean(0) + 1e-3))
    E, L, V = np.array(E), np.array(L), np.array(V)

    def nrm(x):
        hi = np.percentile(x, 90)
        return np.clip(x / (hi + 1e-12), 0, 1.3)
    return dict(t=ts, e=nrm(E), low=nrm(L), v=nrm(V - V.min() + 1e-6), f=np.array(F))


def novelty(F, w=4):
    """Curva de novedad (cambios de sección) con un núcleo de tablero sobre la autosimilitud de los compases."""
    n = len(F)
    if n < 2 * w + 2:
        return np.zeros(n)
    Z = (F - F.mean(0)) / (F.std(0) + 1e-6)
    S = Z @ Z.T / Z.shape[1]
    s = np.concatenate([-np.ones(w), np.ones(w)])
    K = np.outer(s, s)
    out = np.zeros(n)
    for i in range(w, n - w):
        out[i] = float((S[i - w:i + w, i - w:i + w] * K).sum())
    return np.maximum(out, 0) / (out.max() + 1e-9)


def intro_bars(bf):
    """Compases hasta que entran bombo/bajo con fuerza (0 si el tema arranca con todo)."""
    if bf is None:
        return 0
    ok = (bf["low"] >= 0.6) & (bf["e"] >= 0.55)
    i = int(np.argmax(ok)) if ok.any() else 0
    return min(i, 16)


def outro_start(bf):
    """Tiempo desde el que el tema ya no tiene voz con fuerza y empieza a apagarse (el «outro»); None si no hay."""
    if bf is None:
        return None
    n = len(bf["t"])
    quiet = (bf["v"] < 0.45) | (bf["e"] < 0.5)
    i = n
    while i > n // 2 and quiet[i - 1]:
        i -= 1
    return float(bf["t"][i]) if i < n - 1 else None


def analyze_form(beats, cue_i, fpb, rms, active_start, play_end):
    bf = bar_features(beats, cue_i, fpb, rms, active_start, play_end)
    if bf is None:
        return None
    nv = novelty(bf["f"])
    bf["nov"] = nv
    bf["intro"] = intro_bars(bf)
    bf["outro_t"] = outro_start(bf)
    del bf["f"]
    return bf
