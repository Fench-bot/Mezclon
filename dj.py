#!/usr/bin/env python3
"""
DJ Inteligente
==============
Un DJ que mezcla en tiempo real tus canciones (mp3, mp4, carpetas, links y playlists de YouTube).

  * detecta BPM, grilla de beats y compases de cada tema
  * elige el siguiente tema por tempo y energía
  * mezcla como lo haría una persona en una mesa: cambio de graves con EQ, barridos de filtro,
    rolls, echo out, cortes en el uno, freno de plato y backspin, con riser e impacto en los drops
  * la técnica depende del género (bachata, rock, electrónica, techengue)

Todo lo "ajustable" está en PROFILES y MOVES.
"""
import os
import sys
import math
import time
import random
import threading
import subprocess
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, parse_qs

import numpy as np
from scipy import signal
from scipy.ndimage import uniform_filter1d, gaussian_filter1d

SR = 44100            # frecuencia de reproducción
ASR = 22050           # frecuencia de análisis
HOP = 256
NFFT = 1024
FPS = ASR / HOP
CACHE = os.path.join(os.path.expanduser("~"), ".dj_inteligente", "cache")
AUDIO_EXT = (".mp3", ".mp4", ".m4a", ".wav", ".flac", ".ogg", ".aac", ".webm", ".mkv", ".opus")

# ---------------------------------------------------------------------------
# Técnicas de mezcla
#   sync : necesita que los tempos sean compatibles (beatmatch)
#   pre  : beats de "preparación" antes de que entre el tema nuevo (efectos sobre el saliente)
# ---------------------------------------------------------------------------
MOVES = {
    "eq_blend":    dict(nombre="MEZCLA CON EQ",     sync=True,  pre=0),
    "bass_swap":   dict(nombre="CAMBIO DE GRAVES",  sync=True,  pre=0),
    "filter_drop": dict(nombre="FILTRO + DROP",     sync=False, pre=8),
    "roll_drop":   dict(nombre="ROLL + DROP",       sync=False, pre=4),
    "echo_out":    dict(nombre="ECHO OUT",          sync=False, pre=2),
    "cut":         dict(nombre="CORTE EN EL UNO",   sync=False, pre=0),
    "brake":       dict(nombre="FRENO DE PLATO",    sync=False, pre=2),
    "backspin":    dict(nombre="BACKSPIN",          sync=False, pre=2),
}

# ---------------------------------------------------------------------------
# Perfiles por género
#   bpm      : rango donde se "pliega" el tempo detectado (evita medio/doble tiempo)
#   beats    : duración (en beats) de las mezclas con EQ
#   moves    : técnicas que usa ese DJ y con qué frecuencia relativa
#   max_play : segundos máximos que suena un tema antes de empezar a mezclar
#   limit    : cuánto se puede acelerar/frenar un tema para igualar tempos
#   target   : balance espectral objetivo (graves, medios, agudos) para la auto-EQ
# ---------------------------------------------------------------------------
PROFILES = {
    "bachata":     dict(nombre="Bachata",     bpm=(100, 145), beats=16,
                        moves=dict(eq_blend=6, echo_out=2, filter_drop=1),
                        max_play=175, limit=0.05, target=(0.50, 0.42, 0.08)),
    "rock":        dict(nombre="Rock",        bpm=(90, 180),  beats=8,
                        moves=dict(cut=4, echo_out=2, brake=2, eq_blend=1),
                        max_play=210, limit=0.06, target=(0.45, 0.45, 0.10)),
    "electronica": dict(nombre="Electrónica", bpm=(105, 150), beats=32,
                        moves=dict(bass_swap=5, filter_drop=3, roll_drop=2, echo_out=1),
                        max_play=300, limit=0.06, target=(0.60, 0.32, 0.08)),
    "techengue":   dict(nombre="Techengue",   bpm=(85, 150),  beats=8,
                        moves=dict(roll_drop=4, backspin=2, echo_out=2, cut=2, brake=1, bass_swap=1),
                        max_play=150, limit=0.08, target=(0.58, 0.34, 0.08)),
    "general":     dict(nombre="General",     bpm=(80, 170),  beats=16,
                        moves=dict(eq_blend=3, bass_swap=2, echo_out=2, filter_drop=2, cut=1),
                        max_play=210, limit=0.06, target=(0.52, 0.40, 0.08)),
}
KEYWORDS = [
    ("techengue", ["techengue", "tekengue", "techenge", "tekenge", "dembow", "perreo", "reggaeton"]),
    ("bachata", ["bachata"]),
    ("rock", ["rock", "metal", "punk", "indie", "grunge"]),
    ("electronica", ["electr", "edm", "house", "techno", "trance", "dance", "remix"]),
]


def guess_genre(text):
    t = (text or "").lower()
    for key, words in KEYWORDS:
        if any(w in t for w in words):
            return key
    return None


# ---------------------------------------------------------------------------
# Decodificación (ffmpeg incluido vía imageio-ffmpeg) y YouTube (yt-dlp)
# ---------------------------------------------------------------------------
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def decode(path, sr, ch):
    cmd = [ffmpeg_exe(), "-v", "error", "-nostdin", "-i", path, "-vn",
           "-f", "f32le", "-acodec", "pcm_f32le", "-ac", str(ch), "-ar", str(sr), "-"]
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000  # sin ventana de consola
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    if not p.stdout:
        raise RuntimeError("No pude decodificar el audio: " + p.stderr.decode("utf8", "ignore")[-200:])
    a = np.frombuffer(p.stdout, dtype=np.float32)
    a = a[: len(a) // ch * ch]
    return a.copy() if ch == 1 else a.reshape(-1, ch).copy()


def download_youtube(url):
    import yt_dlp
    os.makedirs(CACHE, exist_ok=True)
    opts = {"format": "bestaudio/best", "outtmpl": os.path.join(CACHE, "%(id)s.%(ext)s"),
            "noplaylist": True, "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
        path = y.prepare_filename(info)
    return path, (info.get("title") or url)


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


def analyze(path, prof):
    y = decode(path, ASR, 1)
    if len(y) < ASR * 10:
        raise ValueError("canción demasiado corta")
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
        raise ValueError("audio vacío")
    active_start = act[0] * HOP / ASR
    play_end = min(dur, (act[-1] * HOP + NFFT) / ASR)

    o = flux - uniform_filter1d(flux, max(3, int(0.5 * FPS)))
    o = gaussian_filter1d(np.maximum(o, 0), 1.0)
    o = o / (o.std() + 1e-9)
    lo, hi = prof["bpm"]
    bpm0 = _tempo_estimate(o, lo, hi)
    bpm, phase = _refine(o, bpm0)
    P = 60.0 / bpm
    t0_flux = phase * HOP / ASR                  # grilla alineada con los picos del flujo espectral
    t0 = t0_flux + 0.5 * NFFT / ASR              # el flujo se detecta ~media ventana antes del golpe real

    # downbeat: el golpe de bombo más fuerte entre los 4 beats del compás
    nbeats = int((dur - t0_flux) / P)
    bf = np.round((t0_flux + np.arange(nbeats) * P) * FPS).astype(int)
    bf = bf[(bf > 1) & (bf < nfr - 2)]
    strength = np.array([lflux[b - 1:b + 2].max() for b in bf]) if len(bf) else np.zeros(4)
    off = 0
    if len(strength) >= 8:
        off = int(np.argmax([strength[i::4].mean() for i in range(4)]))
    k0 = max(0, int(math.ceil((active_start - t0) / P)))
    cue_k = k0 + ((off - k0) % 4)

    # volumen y balance espectral
    sel = rms > 0.3 * med
    mean_rms = float(rms[sel].mean()) if sel.any() else med
    gain = float(np.clip(0.14 / (mean_rms + 1e-9), 0.3, 3.0))
    bp = bands[sel].sum(0) if sel.any() else bands.sum(0)
    share = bp / (bp.sum() + 1e-12)
    eq = [float(np.clip((t / max(s_, 1e-4)) ** 0.25, 0.7, 1.4)) for t, s_ in zip(prof["target"], share)]

    inf = Info()
    inf.dur, inf.bpm, inf.t0, inf.period = dur, bpm, t0, P
    inf.cue_k, inf.cue = cue_k, t0 + cue_k * P
    inf.active_start, inf.play_end = active_start, play_end
    inf.gain, inf.eq = gain, eq
    inf.energy = float(flux.mean())
    return inf



# ---------------------------------------------------------------------------
# Playlists de YouTube
# ---------------------------------------------------------------------------
def playlist_kind(url):
    """'playlist' = link de playlist pura, 'video_in_list' = video que viene dentro de una playlist, None = video suelto."""
    try:
        u = urlparse(url.strip())
        q = parse_qs(u.query)
    except Exception:
        return None
    if "list" not in q:
        return None
    if u.path.rstrip("/").endswith("/playlist"):
        return "playlist"
    return "video_in_list"


def expand_playlist(url, limit=300):
    """Devuelve (titulo_playlist, [(url_video, titulo), ...]) sin descargar nada."""
    import yt_dlp
    q = parse_qs(urlparse(url.strip()).query)
    pl_url = "https://www.youtube.com/playlist?list=" + q["list"][0]
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist",
            "skip_download": True, "ignoreerrors": True, "playlistend": limit}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(pl_url, download=False) or {}
    items = []
    for e in info.get("entries") or []:
        if not e:
            continue
        title = e.get("title") or ""
        if title in ("[Private video]", "[Deleted video]"):
            continue
        u = e.get("url") or ""
        if not u.startswith("http"):
            if not e.get("id"):
                continue
            u = "https://www.youtube.com/watch?v=" + e["id"]
        items.append((u, title or u))
    return (info.get("title") or "Playlist"), items


# ---------------------------------------------------------------------------
# Plan de mezcla: qué técnica usa el DJ y dónde
# ---------------------------------------------------------------------------
def compat(a_bpm, b_bpm, limit):
    r = min(abs(a_bpm * m / b_bpm - 1) for m in (1.0, 2.0, 0.5))
    return r <= limit


def choose_move(a, b, prof, last):
    ok = compat(a.bpm, b.bpm, prof["limit"])
    opts = [(m, w) for m, w in prof["moves"].items() if ok or not MOVES[m]["sync"]]
    if not opts:
        return "echo_out"
    if last and len(opts) > 1:
        opts = [(m, w) for m, w in opts if m != last] or opts
    names, weights = zip(*opts)
    return random.choices(names, weights)[0]


def smooth(p, a, b):
    x = np.clip((p - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def curves(move, p):
    """Ganancias por banda (graves, medios, agudos) de (saliente, entrante) durante una mezcla con EQ."""
    if move == "bass_swap":   # el nuevo entra sin graves; en el cambio de frase se intercambian los bajos
        lb = smooth(p, 0.49, 0.53)
        return ((1 - lb, 1 - smooth(p, 0.50, 0.95), 1 - smooth(p, 0.35, 0.90)),
                (lb, smooth(p, 0.10, 0.60), smooth(p, 0.0, 0.45)))
    lb = smooth(p, 0.42, 0.58)  # eq_blend: igual de EQ pero más suave y con graves más graduales
    return ((1 - lb, 1 - smooth(p, 0.45, 0.95), 1 - smooth(p, 0.30, 0.85)),
            (lb, smooth(p, 0.05, 0.55), smooth(p, 0.0, 0.40)))


class Plan:
    pass


def plan_mix(a, b, prof, from_sec, last_move=None):
    """Decide la técnica y en qué beat de A ocurre (alineado a frase de 16 beats)."""
    P = a.period
    move = choose_move(a, b, prof, last_move)
    spec = MOVES[move]
    beats = prof["beats"] if spec["sync"] else 0
    pre = spec["pre"]
    tail = beats * P + 0.5 if spec["sync"] else P + 0.5
    latest = a.play_end - tail
    earliest = from_sec + pre * P
    target = max(min(latest, a.cue + prof["max_play"]), earliest)

    def snap(t, grid, up):
        k = (t - a.t0) / P
        kk = math.ceil(k) if up else math.floor(k)
        r = (kk - a.cue_k) % grid
        return kk + ((grid - r) % grid if up else -r)

    kk = snap(target, 16, False)
    if a.t0 + kk * P < earliest:
        kk = snap(earliest, 4, True)
    mix_t = a.t0 + kk * P
    while beats > 4 and mix_t + beats * P > a.dur:
        beats -= 4
    pl = Plan()
    pl.move, pl.pre, pl.beats = move, pre, beats
    pl.mix_src = mix_t * SR
    pl.cue_src = b.cue * SR
    pl.limit = prof["limit"]
    return pl


# ---------------------------------------------------------------------------
# Filtros y efectos
# ---------------------------------------------------------------------------
def rbj(kind, fc, q):
    fc = float(np.clip(fc, 20, SR * 0.45))
    w0 = 2 * math.pi * fc / SR
    cw, al = math.cos(w0), math.sin(w0) / (2 * q)
    if kind == "hp":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
    else:
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
    a0 = 1 + al
    return np.array([[b[0] / a0, b[1] / a0, b[2] / a0, 1.0, -2 * cw / a0, (1 - al) / a0]])


def make_boom():
    t = np.arange(int(0.9 * SR)) / SR
    sub = np.sin(2 * math.pi * (46 + 70 * np.exp(-t * 16)) * t) * np.exp(-t * 4.5) * 0.85
    nz = np.random.default_rng(7).standard_normal(len(t)) * np.exp(-t * 20) * 0.22
    b = (sub + nz).astype(np.float32)
    return np.stack([b, b], 1)


BOOM = make_boom()


class Echo:
    """Delay con realimentación oscura, como el echo de una mesa."""

    def __init__(self):
        self.L = SR * 3
        self.buf = np.zeros((self.L, 2), np.float32)
        self.sos = signal.butter(1, 3200, "lowpass", fs=SR, output="sos")
        self.z = np.zeros((1, 2, 2))
        self.w, self.d, self.fb = 0, SR // 2, 0.58
        self.active, self.quiet = False, 0

    def arm(self, delay):
        self.buf[:] = 0
        self.z[:] = 0
        self.w, self.d, self.active, self.quiet = 0, int(max(2048, min(delay, self.L - 2048))), True, 0

    def process(self, x):
        n = len(x)
        idx = (self.w + np.arange(n)) % self.L
        wet = self.buf[(idx - self.d) % self.L]
        fbs, self.z = signal.sosfilt(self.sos, wet, axis=0, zi=self.z)
        self.buf[idx] = x + fbs.astype(np.float32) * self.fb
        self.w = (self.w + n) % self.L
        return wet


# ---------------------------------------------------------------------------
# Motor de audio en tiempo real
# ---------------------------------------------------------------------------
SOS_LO = signal.butter(2, 200, "lowpass", fs=SR, output="sos")
SOS_LP2 = signal.butter(2, 2500, "lowpass", fs=SR, output="sos")


class TrackData:
    def __init__(self, entry, info, audio):
        self.entry, self.info, self.audio = entry, info, audio


class Deck:
    def __init__(self, td, side=0):
        self.t = td
        self.side = side
        self.pos = 0.0
        self.rate = 1.0
        self.zl = np.zeros((SOS_LO.shape[0], 2, 2))
        self.zh = np.zeros((SOS_LP2.shape[0], 2, 2))

    def read(self, n, rates=None, loop=None):
        a = self.t.audio
        N = len(a)
        if rates is None:
            idx = self.pos + np.arange(n) * self.rate
            self.pos += n * self.rate
        else:
            cs = np.cumsum(rates)
            idx = self.pos + cs - rates
            self.pos += float(cs[-1])
        env = None
        if loop is not None:                 # roll: repite un tramo cada vez más corto
            ls, P = loop
            rel = idx - ls
            m = rel >= 0
            if m.any():
                L = np.where(rel < 2 * P, P, np.where(rel < 3 * P, P / 2, P / 4))
                ph = np.mod(rel, L)
                idx = np.where(m, ls + ph, idx)
                env = np.where(m, np.minimum(1.0, np.minimum(ph, L - ph) / 48.0), 1.0).astype(np.float32)[:, None]
        i0 = np.floor(idx).astype(np.int64)
        fr = (idx - i0).astype(np.float32)[:, None]
        valid = (i0 >= 0) & (i0 < N - 1)
        i0c = np.clip(i0, 0, N - 2)
        out = a[i0c] * (1 - fr) + a[i0c + 1] * fr
        out[~valid] = 0
        if env is not None:
            out = out * env
        return out

    def bands(self, x):
        lo, self.zl = signal.sosfilt(SOS_LO, x, axis=0, zi=self.zl)
        lp2, self.zh = signal.sosfilt(SOS_LP2, x, axis=0, zi=self.zh)
        g = self.t.info.gain
        e = self.t.info.eq
        return lo * (g * e[0]), (lp2 - lo) * (g * e[1]), (x - lp2) * (g * e[2])


class Transition:
    pass


def soft_limit(x):
    ax = np.abs(x)
    over = ax > 0.7
    if over.any():
        x = np.where(over, np.sign(x) * (0.7 + 0.3 * np.tanh((ax - 0.7) / 0.3)), x)
    return x


def brake_curve(move, tb, d):
    """Velocidad relativa del plato saliente (1 = normal) según el tiempo tb desde que arranca el efecto."""
    u = np.clip(tb / max(d, 1e-6), 0, 1)
    if move == "brake":
        return (1 - u) ** 1.4
    u0 = 0.18
    first = 1 - 4.5 * smooth(u, 0.0, u0)
    second = -3.5 * np.clip(1 - (u - u0) / (1 - u0), 0, 1) ** 2
    return np.where(u < u0, first, second)


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.cur = None
        self.nxt = None
        self.plan = None
        self.trans = None
        self.running = False
        self.volume = 0.9
        self.fx_on = True
        self.echo = Echo()
        self.fx_buf = None
        self.last_move = None
        self.rng = np.random.default_rng()
        self.tele = dict(move="", move_t=0.0, ga=(1, 1, 1), gb=(0, 0, 0), la=0.0, lb=0.0,
                         sync=False, fx="", xf=0.0, ra=1.0, rb=1.0)

    # -- control
    def start(self, td):
        with self.lock:
            d = Deck(td, 0)
            d.pos = td.info.active_start * SR
            self.cur, self.nxt, self.plan, self.trans = d, None, None, None
            self.running = True

    def queue_next(self, td, prof):
        with self.lock:
            if self.cur is None or self.trans is not None:
                return False
            self.plan = plan_mix(self.cur.t.info, td.info, prof, self.cur.pos / SR + 1.5, self.last_move)
            self.nxt = Deck(td, 1 - self.cur.side)
            return True

    def skip(self):
        """'Mezclar ya': el DJ entra en el próximo compás con la técnica que mejor encaje."""
        with self.lock:
            if self.cur is None or self.nxt is None or self.trans is not None:
                return
            a, b = self.cur.t.info, self.nxt.t.info
            P = a.period
            ok = compat(a.bpm, b.bpm, self.plan.limit)
            self.plan.move = "bass_swap" if ok else "echo_out"
            self.plan.pre = MOVES[self.plan.move]["pre"]
            self.plan.beats = 8 if ok else 0
            k = math.ceil((self.cur.pos / SR + 0.4 + self.plan.pre * P - a.t0) / P)
            k += (a.cue_k - k) % 4
            self.plan.mix_src = (a.t0 + k * P) * SR

    def reset(self):
        with self.lock:
            self.running = False
            self.cur = self.nxt = self.plan = self.trans = None
            self.fx_buf = None
            self.echo.active = False

    # -- inicio de una transición
    def _begin(self):
        A, B, pl = self.cur, self.nxt, self.plan
        rem = (pl.mix_src - A.pos) / A.rate
        a_eff = A.t.info.bpm * A.rate
        best = None
        for m in (1.0, 2.0, 0.5):
            r = a_eff * m / B.t.info.bpm
            if best is None or abs(r - 1) < abs(best - 1):
                best = r
        ok = abs(best - 1) <= pl.limit
        move, pre = pl.move, pl.pre
        if MOVES[move]["sync"] and not ok:
            move, pre = "echo_out", MOVES["echo_out"]["pre"]
        B.rate = best if ok else 1.0
        Pw = 60.0 / a_eff * SR            # muestras por beat (tiempo real)
        T = Transition()
        T.move, T.sync = move, MOVES[move]["sync"]
        T.pre_n = int(pre * Pw)
        T.total = int(pl.beats * Pw) if T.sync else 0
        T.end = T.total
        T.tf = -int(round(rem))
        B.pos = pl.cue_src + T.tf * B.rate
        T.Psrc = A.t.info.period * SR
        T.ls = pl.mix_src - pre * T.Psrc
        T.hz = np.zeros((1, 2, 2))
        T.nz = np.zeros((1, 2, 2))
        T.lz = np.zeros((1, 2, 2))
        T.matched = ok
        if move == "echo_out":
            self.echo.arm(0.75 * Pw)
        self.last_move = move
        self.trans = T
        self.tele["move"] = MOVES[move]["nombre"]
        self.tele["move_t"] = time.time()

    # -- render (llamado desde el callback de audio)
    def render(self, n):
        out = np.zeros((n, 2), np.float32)
        with self.lock:
            A = self.cur
            if A is None or not self.running:
                return out
            if self.trans is None and self.nxt is not None and self.plan is not None:
                pre_wall = self.plan.pre * A.t.info.period * SR / A.rate
                if (self.plan.mix_src - A.pos) / A.rate <= pre_wall + n:
                    self._begin()
            T = self.trans
            send = None
            boom_at = None
            fx = ""
            if T is None:
                lo, mi, hi = A.bands(A.read(n))
                out = lo + mi + hi
                step = 0.01 * n / SR     # el tempo vuelve suavemente a su velocidad original
                A.rate += float(np.clip(1.0 - A.rate, -step, step))
                if A.pos >= len(A.t.audio) - 2:
                    self.cur = None
                tele = dict(ga=(1, 1, 1), gb=(0, 0, 0), la=float(np.abs(out).max()), lb=0.0, xf=0.0,
                            sync=False)
            else:
                B = self.nxt
                mv = T.move
                f = T.tf + np.arange(n)
                if mv in ("brake", "backspin"):
                    tb = (f + T.pre_n) / SR
                    r = brake_curve(mv, tb, T.pre_n / SR)
                    sa = A.read(n, rates=A.rate * r)
                elif mv == "roll_drop":
                    sa = A.read(n, loop=(T.ls, T.Psrc))
                else:
                    sa = A.read(n)
                la, ma, ha = A.bands(sa)
                lb, mb, hb = B.bands(B.read(n))
                if T.sync:
                    p = np.clip(f / max(T.total, 1), 0, 1)
                    ga, gb = curves(mv, p)
                    sumA = la * ga[0][:, None] + ma * ga[1][:, None] + ha * ga[2][:, None]
                    sumB = lb * gb[0][:, None] + mb * gb[1][:, None] + hb * gb[2][:, None]
                    k = n - 1
                    dga = (float(ga[0][k]), float(ga[1][k]), float(ga[2][k]))
                    dgb = (float(gb[0][k]), float(gb[1][k]), float(gb[2][k]))
                    xf = float(gb[1][k] / (ga[1][k] + gb[1][k] + 1e-9))
                else:
                    sumA = la + ma + ha
                    prog = float(np.clip((f[n // 2] + T.pre_n) / max(T.pre_n, 1), 0, 1))
                    dga = (1.0, 1.0, 1.0)
                    if mv in ("filter_drop", "roll_drop"):
                        top = 4000.0 if mv == "filter_drop" else 1500.0
                        fc = 40.0 * (top / 40.0) ** prog
                        sumA, T.hz = signal.sosfilt(rbj("hp", fc, 1.8), sumA, axis=0, zi=T.hz)
                        sumA = sumA.astype(np.float32)
                        dga = (max(0.0, 1.0 - prog), 1.0, 1.0)
                        fx = "FILTRO"
                        if self.fx_on:                      # riser de ruido
                            amp = (0.18 * prog ** 2) * (f < 0)
                            noise = (self.rng.standard_normal((n, 2)) * amp[:, None]).astype(np.float32)
                            noise, T.nz = signal.sosfilt(rbj("hp", 800 + 8000 * prog, 0.8), noise, axis=0, zi=T.nz)
                            sumA = sumA + noise.astype(np.float32)
                    elif mv == "echo_out":
                        lvl = smooth(np.clip((f + T.pre_n) / max(T.pre_n, 1), 0, 1), 0.25, 0.75) * (f < 0)
                        send = (sumA * lvl[:, None]).astype(np.float32)
                        fx = "ECHO"
                    elif mv in ("brake", "backspin"):
                        rr = float(np.clip(r[n // 2], 0, 1))
                        if mv == "brake":
                            sumA, T.lz = signal.sosfilt(rbj("lp", 250 + 9000 * rr ** 2, 0.8), sumA, axis=0, zi=T.lz)
                            sumA = sumA.astype(np.float32)
                            sumA = sumA * np.clip(r * 6, 0, 1)[:, None]
                            dga = (1.0, rr, rr)
                        else:
                            u = np.clip((f + T.pre_n) / max(T.pre_n, 1), 0, 1)
                            sumA = sumA * np.clip(1 - (u - 0.55) / 0.40, 0, 1)[:, None]
                            dga = (1.0, 1.0, 1.0)
                        fx = "PLATO"
                    if mv == "roll_drop" and prog > 0:
                        fx = "ROLL"
                    gateA = np.clip(1 - f / (0.004 * SR), 0, 1)
                    gateB = np.clip((f + 1) / (0.0015 * SR), 0, 1)
                    sumA = sumA * gateA[:, None]
                    sumB = (lb + mb + hb) * gateB[:, None]
                    if f[0] >= 0:
                        dga, dgb, xf = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), 1.0
                    else:
                        dgb = (1.0, 1.0, 1.0) if f[-1] >= 0 else (0.0, 0.0, 0.0)
                        xf = 1.0 if f[-1] >= 0 else 0.0
                    if T.tf <= 0 < T.tf + n and mv in ("filter_drop", "roll_drop", "backspin") and self.fx_on:
                        boom_at = -T.tf
                out = (sumA + sumB).astype(np.float32)
                tele = dict(ga=dga, gb=dgb, la=float(np.abs(sumA).max()), lb=float(np.abs(sumB).max()),
                            xf=xf, sync=T.matched and T.sync, ra=float(A.rate), rb=float(B.rate))
                T.tf += n
                if T.tf >= T.end and (T.sync or T.tf > 0):
                    self.cur, self.nxt, self.plan, self.trans = B, None, None, None
            # eco que sigue sonando aunque el tema saliente ya se cortó
            e = self.echo
            if e.active:
                wet = e.process(send if send is not None else np.zeros((n, 2), np.float32))
                out = out + wet * 0.85
                pk = float(np.abs(wet).max())
                e.quiet = e.quiet + n if (send is None and pk < 2e-3) else 0
                if e.quiet > SR:
                    e.active = False
                if pk > 0.01 and self.trans is None:
                    fx = "ECO"
            # impacto en el drop
            off = 0
            if boom_at is not None:
                self.fx_buf, off = BOOM, int(boom_at)
            if self.fx_buf is not None:
                m = min(n - off, len(self.fx_buf))
                out[off:off + m] += self.fx_buf[:m]
                self.fx_buf = self.fx_buf[m:] if m < len(self.fx_buf) else None
            tele["fx"] = fx
            tele["move"] = self.tele.get("move", "")
            tele["move_t"] = self.tele.get("move_t", 0.0)
            tele.setdefault("ra", float(self.cur.rate) if self.cur else 1.0)
            tele.setdefault("rb", 1.0)
            self.tele = tele
        return soft_limit(out * self.volume).astype(np.float32)


class Output:
    def __init__(self, engine):
        self.engine = engine
        self.stream = None

    def start(self):
        if self.stream is not None:
            return
        import sounddevice as sd
        self.stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32",
                                      blocksize=1024, latency="high", callback=self._cb)
        self.stream.start()

    def stop(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

    def _cb(self, outdata, frames, t, status):
        outdata[:] = self.engine.render(frames)


# ---------------------------------------------------------------------------
# Lista de reproducción y "cerebro" del DJ
# ---------------------------------------------------------------------------
class Entry:
    _n = 0

    def __init__(self, src, title, hint=None, is_url=False):
        Entry._n += 1
        self.id = str(Entry._n)
        self.src, self.title, self.hint, self.is_url = src, title, hint, is_url
        self.path = None if is_url else src
        self.status = "en cola"
        self.info = None
        self.played = False
        self.genre = "general"


class DJ:
    def __init__(self):
        self.entries = []
        self.engine = Engine()
        self.output = Output(self.engine)
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.genre_sel = "auto"
        self.smart = True
        self.repeat = True
        self.playing = False
        self.now = None
        self.message = ""
        self.message_t = 0.0
        self._stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def log(self, m):
        self.message = m
        self.message_t = time.time()

    # -- agregar material
    def add_files(self, paths, hint=None):
        for p in paths:
            e = Entry(p, os.path.splitext(os.path.basename(p))[0], hint or guess_genre(p))
            self._add(e)

    def add_folder(self, folder):
        top = guess_genre(os.path.basename(os.path.normpath(folder)))
        found = []
        for root, _, files in os.walk(folder):
            for f in sorted(files):
                if f.lower().endswith(AUDIO_EXT):
                    full = os.path.join(root, f)
                    rel = os.path.relpath(root, folder)
                    found.append((full, guess_genre(rel) or top))
        for full, h in found:
            self._add(Entry(full, os.path.splitext(os.path.basename(full))[0], h))
        return len(found)

    def add_url(self, url, whole=None):
        """Video suelto o playlist. whole=True/False decide qué hacer con un video que viene dentro de una playlist."""
        url = url.strip()
        kind = playlist_kind(url)
        if whole is None:
            whole = kind == "playlist"
        if kind and whole:
            threading.Thread(target=self._add_playlist, args=(url,), daemon=True).start()
        else:
            self._add(Entry(url, url, guess_genre(url), is_url=True))

    def _add_playlist(self, url):
        try:
            self.log("Leyendo la playlist de YouTube...")
            title, items = expand_playlist(url)
            if not items:
                self.log("La playlist está vacía o es privada.")
                return
            g = guess_genre(title)
            for u, t in items:
                self._add(Entry(u, t, g or guess_genre(t), is_url=True))
            self.log("Playlist «%s»: %d canciones agregadas" % (title, len(items)))
        except Exception as ex:
            self.log("No pude leer la playlist: %s" % ex)

    def clear(self):
        self.stop()
        self.entries.clear()

    def _add(self, e):
        self.entries.append(e)
        self.pool.submit(self._prepare, e)

    def session_genre(self):
        if self.genre_sel != "auto":
            return self.genre_sel
        hints = [x.hint for x in self.entries if x.hint]
        return max(set(hints), key=hints.count) if hints else "general"

    def entry_genre(self, e):
        if self.genre_sel != "auto":
            return self.genre_sel
        return e.hint or self.session_genre()

    def set_genre(self, sel):
        self.genre_sel = sel
        for e in self.entries:
            if e.status in ("listo", "error") and e is not self.now:
                e.status = "en cola"
                self.pool.submit(self._prepare, e)

    def _prepare(self, e):
        try:
            if e.is_url and not e.path:
                e.status = "descargando"
                e.path, e.title = download_youtube(e.src)
            e.status = "analizando"
            e.genre = self.entry_genre(e)
            e.info = analyze(e.path, PROFILES[e.genre])
            e.status = "listo"
        except Exception as ex:
            e.status = "error"
            self.log("Error con %s: %s" % (e.title, ex))

    # -- decisiones del DJ
    def pick(self, cur_info):
        c = [e for e in self.entries if e.status == "listo" and not e.played]
        if not c and self.repeat:
            for e in self.entries:
                if e.status == "listo" and e is not self.now:
                    e.played = False
            c = [e for e in self.entries if e.status == "listo" and not e.played and e is not self.now]
        if not c:
            return None
        if not self.smart or cur_info is None:
            return c[0]

        def cost(e):
            r = min(abs(e.info.bpm * m - cur_info.bpm) / cur_info.bpm for m in (1.0, 2.0, 0.5))
            en = abs(e.info.energy - cur_info.energy) / (cur_info.energy + 1e-9)
            return r + 0.1 * en + random.random() * 0.01
        return min(c, key=cost)

    def _load(self, e):
        audio = decode(e.path, SR, 2)
        e.played = True
        e.status = "siguiente"
        return TrackData(e, e.info, audio)

    def _loop(self):
        while not self._stop.is_set():
            time.sleep(0.25)
            try:
                eng = self.engine
                cur = eng.cur
                ce = cur.t.entry if cur else None
                if ce is not self.now:
                    if self.now is not None:
                        self.now.status = "tocada"
                    if ce is not None:
                        ce.status = "sonando"
                    self.now = ce
                if not self.playing:
                    continue
                if cur is None:
                    e = self.pick(None)
                    if e:
                        eng.start(self._load(e))
                        self.output.start()
                elif eng.nxt is None and eng.trans is None:
                    e = self.pick(cur.t.info)
                    if e:
                        td = self._load(e)
                        eng.queue_next(td, PROFILES[self.entry_genre(e)])
            except Exception as ex:
                self.log("Error: %s" % ex)

    def play(self):
        self.playing = True

    def stop(self):
        self.playing = False
        self.engine.reset()
        self.output.stop()
        for e in self.entries:
            if e.status in ("sonando", "siguiente", "tocada"):
                e.status = "listo"
            e.played = False
        self.now = None


def fmt(t):
    t = int(max(0, t))
    return "%d:%02d" % (t // 60, t % 60)


# ---------------------------------------------------------------------------
# Interfaz: mesa de DJ
# ---------------------------------------------------------------------------
BG, PANEL, TXT, DIM = "#101218", "#1a1d26", "#e9ecf2", "#6f7788"
SIDE_COLOR = ("#19e6ff", "#ff3bd4")


def run_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, simpledialog, messagebox

    dj = DJ()
    root = tk.Tk()
    root.title("DJ Inteligente")
    root.geometry("920x760")
    root.configure(bg=BG)

    st = ttk.Style()
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure(".", background=BG, foreground=TXT, fieldbackground=PANEL)
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=TXT)
    st.configure("TButton", background=PANEL, foreground=TXT, padding=5)
    st.map("TButton", background=[("active", "#272b38")])
    st.configure("TCheckbutton", background=BG, foreground=TXT)
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TXT, rowheight=22, borderwidth=0)
    st.configure("Treeview.Heading", background="#222633", foreground=TXT)
    st.map("Treeview", background=[("selected", "#2b3a55")])
    st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TXT)],
           selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TXT)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TXT)

    top = ttk.Frame(root, padding=8)
    top.pack(fill="x")
    ttk.Button(top, text="Agregar archivos", command=lambda: add_files()).pack(side="left", padx=2)
    ttk.Button(top, text="Agregar carpeta", command=lambda: add_folder()).pack(side="left", padx=2)
    ttk.Button(top, text="Link YouTube / Playlist", command=lambda: add_url()).pack(side="left", padx=2)
    ttk.Button(top, text="Limpiar", command=lambda: dj.clear()).pack(side="left", padx=2)

    names = ["Automático (según la carpeta)"] + [PROFILES[k]["nombre"] for k in PROFILES]
    keys = ["auto"] + list(PROFILES)
    genre = ttk.Combobox(top, values=names, state="readonly", width=28)
    genre.current(0)
    genre.pack(side="right")
    ttk.Label(top, text="Género:").pack(side="right", padx=4)
    genre.bind("<<ComboboxSelected>>", lambda ev: dj.set_genre(keys[genre.current()]))

    opts = ttk.Frame(root, padding=(8, 0))
    opts.pack(fill="x")
    smart = tk.BooleanVar(value=True)
    rep = tk.BooleanVar(value=True)
    fxv = tk.BooleanVar(value=True)
    ttk.Checkbutton(opts, text="Orden inteligente (BPM y energía)", variable=smart,
                    command=lambda: setattr(dj, "smart", smart.get())).pack(side="left")
    ttk.Checkbutton(opts, text="Repetir lista", variable=rep,
                    command=lambda: setattr(dj, "repeat", rep.get())).pack(side="left", padx=12)
    ttk.Checkbutton(opts, text="Efectos de DJ (riser e impacto)", variable=fxv,
                    command=lambda: setattr(dj.engine, "fx_on", fxv.get())).pack(side="left")

    cv = tk.Canvas(root, width=900, height=300, bg=BG, highlightthickness=0)
    cv.pack(padx=10, pady=6)

    tree = ttk.Treeview(root, columns=("t", "g", "b", "s"), show="headings", height=9)
    for c, txt, w in (("t", "Título", 500), ("g", "Género", 110), ("b", "BPM", 70), ("s", "Estado", 120)):
        tree.heading(c, text=txt)
        tree.column(c, width=w, anchor="w")
    tree.pack(fill="both", expand=True, padx=10, pady=4)

    ctl = ttk.Frame(root, padding=8)
    ctl.pack(fill="x")
    ttk.Button(ctl, text="▶ Iniciar", command=dj.play).pack(side="left", padx=2)
    ttk.Button(ctl, text="■ Detener", command=dj.stop).pack(side="left", padx=2)
    ttk.Button(ctl, text="⏭ Mezclar ya", command=dj.engine.skip).pack(side="left", padx=2)
    ttk.Label(ctl, text="Volumen").pack(side="right")
    vol = ttk.Scale(ctl, from_=0, to=1, value=0.9, length=140,
                    command=lambda v: setattr(dj.engine, "volume", float(v)))
    vol.pack(side="right", padx=6)
    status = ttk.Label(root, text="", foreground="#9aa3b5")
    status.pack(fill="x", padx=10, pady=(0, 6))

    def add_files():
        ps = filedialog.askopenfilenames(title="Elegí canciones",
                                         filetypes=[("Audio/Video", " ".join("*" + e for e in AUDIO_EXT))])
        if ps:
            dj.add_files(ps)

    def add_folder():
        d = filedialog.askdirectory(title="Elegí una carpeta de música")
        if d:
            n = dj.add_folder(d)
            g = guess_genre(os.path.basename(os.path.normpath(d)))
            dj.log("%d canciones agregadas%s" % (n, " (género: %s)" % PROFILES[g]["nombre"] if g else ""))

    def add_url():
        u = simpledialog.askstring("YouTube", "Pegá el link de un video o de una playlist:")
        if not u or not u.strip():
            return
        u = u.strip()
        whole = None
        if playlist_kind(u) == "video_in_list":
            whole = messagebox.askyesno("Playlist", "Ese video está dentro de una playlist.\n\n"
                                        "¿Querés agregar TODA la playlist?\n(No = solo ese video)")
        dj.add_url(u, whole)

    # ---------- dibujo de la mesa
    vu = [0.0, 0.0]

    def knob(cx, cy, r, gain, color, label):
        cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#242836", outline="#3b4256", width=2)
        val = min(1.0, max(0.0, 0.5 * gain))
        a = math.radians(225 - 270 * val)
        cv.create_line(cx, cy, cx + (r - 3) * math.cos(a), cy - (r - 3) * math.sin(a),
                       fill=color, width=3, capstyle="round")
        cv.create_text(cx, cy + r + 8, text=label, fill=DIM, font=("TkDefaultFont", 7))

    def draw_deck(side, x0, deck, role, tele_g, level, eng):
        col = SIDE_COLOR[side]
        cv.create_rectangle(x0, 8, x0 + 350, 292, fill=PANEL, outline="#2a2f3d", width=1)
        cv.create_text(x0 + 12, 20, text="DECK %d" % (side + 1), fill=col, anchor="w",
                       font=("TkDefaultFont", 9, "bold"))
        cx, cy, R = x0 + 120, 156, 92
        cv.create_oval(cx - R, cy - R, cx + R, cy + R, fill="#0a0b0f", outline="#2a2f3d", width=2)
        for rr in (80, 68, 56, 44):
            cv.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline="#171a22")
        if deck is None:
            cv.create_oval(cx - 30, cy - 30, cx + 30, cy + 30, fill="#20232d", outline="")
            cv.create_text(cx, cy, text="vacío", fill=DIM)
            vu[side] *= 0.8
            return
        playing = not (role == "nxt" and (eng.trans is None or eng.trans.tf < 0))
        ang = (deck.pos / SR * 200.0) if playing else 0.0
        for k in (0, 180):
            a = math.radians(-ang + k)
            cv.create_line(cx + 34 * math.cos(a), cy + 34 * math.sin(a),
                           cx + (R - 6) * math.cos(a), cy + (R - 6) * math.sin(a),
                           fill="#cfd3df" if k == 0 else "#4a5062", width=3)
        cv.create_oval(cx - 30, cy - 30, cx + 30, cy + 30, fill=col, outline="")
        cv.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=BG, outline="")
        i = deck.t.info
        title = deck.t.entry.title
        cv.create_text(x0 + 12, 38, text=(title[:44] + "…") if len(title) > 45 else title, fill=TXT,
                       anchor="w", font=("TkDefaultFont", 10, "bold"))
        bpm = i.bpm * max(deck.rate, 0.0)
        tx = x0 + 250
        cv.create_text(tx, 86, text="%.1f" % bpm, fill=col, font=("TkDefaultFont", 26, "bold"))
        cv.create_text(tx, 112, text="BPM", fill=DIM, font=("TkDefaultFont", 8))
        pitch = (deck.rate - 1) * 100
        cv.create_text(tx, 132, text="%+.1f %%" % pitch, fill=TXT, font=("TkDefaultFont", 10))
        cv.create_text(tx, 154, text="%s / %s" % (fmt(deck.pos / SR), fmt(i.dur)), fill=DIM)
        sync_on = bool(eng.tele.get("sync")) and eng.trans is not None
        cue_on = role == "nxt" and eng.trans is None
        for j, (lab, on) in enumerate((("SYNC", sync_on), ("CUE", cue_on))):
            y = 182 + j * 30
            cv.create_rectangle(tx - 32, y, tx + 32, y + 22, fill=col if on else "#222633", outline="")
            cv.create_text(tx, y + 11, text=lab, fill=BG if on else DIM, font=("TkDefaultFont", 9, "bold"))
        # VU
        vu[side] = max(level, vu[side] * 0.82)
        lit = int(min(1.0, vu[side] * 1.3) * 14)
        for s in range(14):
            y = 262 - s * 14
            c = col if s < 9 else ("#ffd23b" if s < 12 else "#ff4d4d")
            cv.create_rectangle(x0 + 318, y, x0 + 334, y + 10, fill=c if s < lit else "#20232d", outline="")

    def draw_table():
        eng = dj.engine
        cv.delete("all")
        decks = {}
        if eng.cur is not None:
            decks[eng.cur.side] = (eng.cur, "cur")
        if eng.nxt is not None:
            decks[eng.nxt.side] = (eng.nxt, "nxt")
        tele = eng.tele
        cs = eng.cur.side if eng.cur is not None else 0
        gains = {cs: tele.get("ga", (1, 1, 1)), 1 - cs: tele.get("gb", (0, 0, 0))}
        levels = {cs: tele.get("la", 0.0), 1 - cs: tele.get("lb", 0.0)}
        for side, x0 in ((0, 12), (1, 538)):
            d = decks.get(side)
            draw_deck(side, x0, d[0] if d else None, d[1] if d else None, gains.get(side), levels.get(side, 0.0), eng)
        # mixer
        mx = 450
        cv.create_rectangle(374, 8, 526, 292, fill="#161922", outline="#2a2f3d")
        name = tele.get("move", "")
        recent = time.time() - tele.get("move_t", 0) < 10 or eng.trans is not None
        cv.create_text(mx, 26, text=name if (name and recent) else "MESA LISTA", fill="#ffd23b" if recent and name else DIM,
                       font=("TkDefaultFont", 9, "bold"), width=140)
        fxl = tele.get("fx", "")
        cv.create_text(mx, 46, text=("● " + fxl) if fxl else "", fill="#ff7a3b", font=("TkDefaultFont", 8, "bold"))
        for ci, side in enumerate((0, 1)):
            x = 412 + ci * 76
            g = gains.get(side, (0, 0, 0)) if side in decks else (1, 1, 1)
            for ri, (lab, gi) in enumerate((("HI", 2), ("MID", 1), ("LOW", 0))):
                knob(x, 84 + ri * 52, 17, g[gi], SIDE_COLOR[side], lab)
        # crossfader
        pos = tele.get("xf", 0.0)
        pos = pos if cs == 0 else 1 - pos
        if eng.cur is None:
            pos = 0.5
        cv.create_line(396, 258, 504, 258, fill="#3b4256", width=6, capstyle="round")
        hx = 396 + 108 * pos
        cv.create_rectangle(hx - 8, 244, hx + 8, 272, fill="#d9dde8", outline="#8a91a3")
        cv.create_line(hx, 246, hx, 270, fill="#10121a", width=2)
        cv.create_text(mx, 282, text="CROSSFADER", fill=DIM, font=("TkDefaultFont", 7))

    def refresh_table():
        try:
            draw_table()
        except Exception:
            pass
        root.after(40, refresh_table)

    def refresh_list():
        ids = {e.id: e for e in dj.entries}
        for iid in tree.get_children():
            if iid not in ids:
                tree.delete(iid)
        for e in dj.entries:
            vals = (e.title, PROFILES[e.genre]["nombre"] if e.info else "",
                    "%.1f" % e.info.bpm if e.info else "", e.status)
            if tree.exists(e.id):
                tree.item(e.id, values=vals)
            else:
                tree.insert("", "end", iid=e.id, values=vals)
        eng = dj.engine
        cur = eng.cur
        msg = dj.message if time.time() - dj.message_t < 8 else ""
        if cur and not msg:
            if eng.trans is not None:
                msg = "Mezclando con: " + eng.nxt.t.entry.title
            elif eng.nxt is not None and eng.plan is not None:
                msg = "Siguiente: %s  ·  %s en %s" % (eng.nxt.t.entry.title, MOVES[eng.plan.move]["nombre"].title(),
                                                     fmt((eng.plan.mix_src - cur.pos) / SR / max(cur.rate, 0.1)))
        status.config(text=msg)
        root.after(300, refresh_list)

    def on_close():
        dj.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh_table()
    refresh_list()
    root.mainloop()


if __name__ == "__main__":
    run_gui()
