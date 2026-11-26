#!/usr/bin/env python3
"""
DJ Inteligente
==============
Mezcla en tiempo real canciones (mp3, mp4, etc. y links de YouTube):
  * detecta BPM y grilla de beats / compases de cada tema
  * elige el orden y el punto de mezcla
  * hace la transición alineada a beat, con ecualización por bandas
  * se comporta según el género (carpeta de bachata, rock, electrónica, techengue)

Todo lo "ajustable" está en PROFILES (más abajo).
"""
import os
import sys
import math
import time
import random
import threading
import subprocess
from concurrent.futures import ThreadPoolExecutor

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
# Perfiles por género
#   bpm      : rango donde se "pliega" el tempo detectado (evita medio/doble tiempo)
#   beats    : duración de la transición en beats
#   style    : forma de la transición (blend / bass_swap / drop / quick)
#   max_play : segundos máximos que suena un tema antes de empezar a mezclar
#   limit    : cuánto se puede acelerar/frenar un tema para igualar tempos
#   target   : balance espectral objetivo (graves, medios, agudos) para la auto-EQ
# ---------------------------------------------------------------------------
PROFILES = {
    "bachata":     dict(nombre="Bachata",     bpm=(100, 145), beats=16, style="blend",
                        max_play=175, limit=0.05, target=(0.50, 0.42, 0.08)),
    "rock":        dict(nombre="Rock",        bpm=(90, 180),  beats=8,  style="quick",
                        max_play=210, limit=0.06, target=(0.45, 0.45, 0.10)),
    "electronica": dict(nombre="Electrónica", bpm=(105, 150), beats=32, style="bass_swap",
                        max_play=300, limit=0.06, target=(0.60, 0.32, 0.08)),
    "techengue":   dict(nombre="Techengue",   bpm=(85, 150),  beats=8,  style="drop",
                        max_play=150, limit=0.08, target=(0.58, 0.34, 0.08)),
    "general":     dict(nombre="General",     bpm=(80, 170),  beats=16, style="blend",
                        max_play=210, limit=0.06, target=(0.52, 0.40, 0.08)),
}
KEYWORDS = [
    ("techengue", ["techengue", "tekengue", "techenge", "tekenge", "dembow", "perreo", "reggaeton"]),
    ("bachata", ["bachata"]),
    ("rock", ["rock", "metal", "punk", "indie", "grunge"]),
    ("electronica", ["electr", "edm", "house", "techno", "trance", "dance", "remix"]),
]


def guess_genre(text):
    t = text.lower()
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
    t0 = phase * HOP / ASR

    # downbeat: el golpe de bombo más fuerte entre los 4 beats del compás
    nbeats = int((dur - t0) / P)
    bf = np.round((t0 + np.arange(nbeats) * P) * FPS).astype(int)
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
# Plan de mezcla y curvas de transición (por banda: graves, medios, agudos)
# ---------------------------------------------------------------------------
def smooth(p, a, b):
    x = np.clip((p - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def curves(style, p):
    c, s = np.cos(p * np.pi / 2), np.sin(p * np.pi / 2)
    if style == "bass_swap":      # electrónica: entran agudos/medios, cambio de graves en el medio
        lb = smooth(p, 0.48, 0.54)
        return ((1 - lb, 1 - smooth(p, 0.5, 0.95), 1 - smooth(p, 0.35, 0.9)),
                (lb, smooth(p, 0.1, 0.6), smooth(p, 0.0, 0.45)))
    if style == "drop":           # techengue: el tema nuevo "cae" sobre el compás
        lb = smooth(p, 0.74, 0.76)
        return ((1 - lb, 1 - smooth(p, 0.5, 0.75), 1 - smooth(p, 0.5, 0.75)),
                (lb, smooth(p, 0.55, 0.76), smooth(p, 0.55, 0.76)))
    if style == "quick":          # rock: mezcla corta
        lb = smooth(p, 0.2, 0.4)
        return ((1 - lb, c, c), (lb, s, s))
    lb = smooth(p, 0.35, 0.55)    # blend (bachata/general): fundido suave
    return ((1 - lb, c, c), (lb, s, s))


class Plan:
    pass


def plan_mix(a, b, prof, from_sec):
    """Decide en qué beat de A empieza la mezcla (alineado a frase/compás)."""
    P = a.period
    beats = prof["beats"]
    latest = a.play_end - beats * P - 0.5
    target = max(min(latest, a.cue + prof["max_play"]), from_sec)

    def snap(t, grid, up):
        k = (t - a.t0) / P
        kk = math.ceil(k) if up else math.floor(k)
        r = (kk - a.cue_k) % grid
        return kk + ((grid - r) % grid if up else -r)

    kk = snap(target, 16, False)
    if a.t0 + kk * P < from_sec:
        kk = snap(from_sec, 4, True)
    mix_t = a.t0 + kk * P
    while beats > 4 and mix_t + beats * P > a.dur:
        beats -= 4
    pl = Plan()
    pl.mix_src = mix_t * SR
    pl.cue_src = b.cue * SR
    pl.beats = beats
    pl.style = prof["style"]
    pl.limit = prof["limit"]
    return pl


# ---------------------------------------------------------------------------
# Motor de audio en tiempo real
# ---------------------------------------------------------------------------
SOS_LO = signal.butter(2, 200, "lowpass", fs=SR, output="sos")
SOS_LP2 = signal.butter(2, 2500, "lowpass", fs=SR, output="sos")


class TrackData:
    def __init__(self, entry, info, audio):
        self.entry, self.info, self.audio = entry, info, audio


class Deck:
    def __init__(self, td):
        self.t = td
        self.pos = 0.0
        self.rate = 1.0
        self.zl = np.zeros((SOS_LO.shape[0], 2, 2))
        self.zh = np.zeros((SOS_LP2.shape[0], 2, 2))

    def read(self, n):
        a = self.t.audio
        N = len(a)
        idx = self.pos + np.arange(n) * self.rate
        i0 = np.floor(idx).astype(np.int64)
        fr = (idx - i0).astype(np.float32)[:, None]
        valid = (i0 >= 0) & (i0 < N - 1)
        i0c = np.clip(i0, 0, N - 2)
        out = a[i0c] * (1 - fr) + a[i0c + 1] * fr
        out[~valid] = 0
        self.pos += n * self.rate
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


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.cur = None
        self.nxt = None
        self.plan = None
        self.trans = None
        self.running = False
        self.volume = 0.9

    # -- control
    def start(self, td):
        with self.lock:
            d = Deck(td)
            d.pos = td.info.active_start * SR
            self.cur, self.nxt, self.plan, self.trans = d, None, None, None
            self.running = True

    def queue_next(self, td, prof):
        with self.lock:
            if self.cur is None or self.trans is not None:
                return False
            self.plan = plan_mix(self.cur.t.info, td.info, prof, self.cur.pos / SR + 1.5)
            self.nxt = Deck(td)
            return True

    def skip(self):
        with self.lock:
            if self.cur is None or self.nxt is None or self.trans is not None:
                return
            a = self.cur.t.info
            P = a.period
            k = math.ceil((self.cur.pos / SR + 0.5 - a.t0) / P)
            k += (a.cue_k - k) % 4
            self.plan.mix_src = (a.t0 + k * P) * SR
            self.plan.beats = min(self.plan.beats, 8)
            self.plan.style = "quick"

    def reset(self):
        with self.lock:
            self.running = False
            self.cur = self.nxt = self.plan = self.trans = None

    # -- render (llamado desde el callback de audio)
    def _begin(self, k):
        A, B, pl = self.cur, self.nxt, self.plan
        a_eff = A.t.info.bpm * A.rate
        best = None
        for m in (1.0, 2.0, 0.5):
            r = a_eff * m / B.t.info.bpm
            if best is None or abs(r - 1) < abs(best - 1):
                best = r
        T = Transition()
        T.style, beats = pl.style, pl.beats
        if abs(best - 1) <= pl.limit:
            B.rate = best
        else:                       # tempos incompatibles: fundido corto sin igualar beats
            B.rate, T.style, beats = 1.0, "quick", 4
        B.pos = pl.cue_src - k * B.rate
        T.total = max(1, int(beats * 60.0 / a_eff * SR))
        T.tf = -k
        self.trans = T

    def render(self, n):
        out = np.zeros((n, 2), np.float32)
        with self.lock:
            A = self.cur
            if A is None or not self.running:
                return out
            if self.trans is None and self.nxt is not None and self.plan is not None:
                rem = self.plan.mix_src - A.pos
                if rem < n * A.rate:
                    self._begin(max(0, int(round(rem / A.rate))))
            T = self.trans
            if T is None:
                lo, mi, hi = A.bands(A.read(n))
                out = lo + mi + hi
                step = 0.01 * n / SR     # el tempo vuelve suavemente a su velocidad original
                A.rate += float(np.clip(1.0 - A.rate, -step, step))
                if A.pos >= len(A.t.audio) - 2:
                    self.cur = None
            else:
                B = self.nxt
                f = T.tf + np.arange(n)
                p = np.clip(f / T.total, 0, 1)
                ga, gb = curves(T.style, p)
                for deck, g in ((A, ga), (B, gb)):
                    lo, mi, hi = deck.bands(deck.read(n))
                    out += (lo * g[0][:, None] + mi * g[1][:, None] + hi * g[2][:, None]).astype(np.float32)
                T.tf += n
                if T.tf >= T.total:
                    self.cur, self.nxt, self.plan, self.trans = B, None, None, None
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
        self._stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def log(self, m):
        self.message = m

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

    def add_url(self, url):
        self._add(Entry(url, url, guess_genre(url), is_url=True))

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


# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------
def fmt(t):
    t = int(max(0, t))
    return "%d:%02d" % (t // 60, t % 60)


def run_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, simpledialog, messagebox

    dj = DJ()
    root = tk.Tk()
    root.title("DJ Inteligente")
    root.geometry("860x560")

    top = ttk.Frame(root, padding=8)
    top.pack(fill="x")
    ttk.Button(top, text="Agregar archivos", command=lambda: add_files()).pack(side="left", padx=2)
    ttk.Button(top, text="Agregar carpeta", command=lambda: add_folder()).pack(side="left", padx=2)
    ttk.Button(top, text="Link de YouTube", command=lambda: add_url()).pack(side="left", padx=2)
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
    ttk.Checkbutton(opts, text="Orden inteligente (BPM y energía)", variable=smart,
                    command=lambda: setattr(dj, "smart", smart.get())).pack(side="left")
    ttk.Checkbutton(opts, text="Repetir lista", variable=rep,
                    command=lambda: setattr(dj, "repeat", rep.get())).pack(side="left", padx=12)

    tree = ttk.Treeview(root, columns=("t", "g", "b", "s"), show="headings", height=14)
    for c, txt, w in (("t", "Título", 460), ("g", "Género", 110), ("b", "BPM", 70), ("s", "Estado", 120)):
        tree.heading(c, text=txt)
        tree.column(c, width=w, anchor="w")
    tree.pack(fill="both", expand=True, padx=8, pady=6)

    now = ttk.Label(root, text="—", font=("TkDefaultFont", 12, "bold"))
    now.pack(fill="x", padx=8)
    bar = ttk.Progressbar(root, maximum=1000)
    bar.pack(fill="x", padx=8, pady=4)
    nxt = ttk.Label(root, text="")
    nxt.pack(fill="x", padx=8)

    ctl = ttk.Frame(root, padding=8)
    ctl.pack(fill="x")
    ttk.Button(ctl, text="▶ Iniciar", command=dj.play).pack(side="left", padx=2)
    ttk.Button(ctl, text="■ Detener", command=dj.stop).pack(side="left", padx=2)
    ttk.Button(ctl, text="⏭ Mezclar ya", command=dj.engine.skip).pack(side="left", padx=2)
    ttk.Label(ctl, text="Volumen").pack(side="right")
    vol = ttk.Scale(ctl, from_=0, to=1, value=0.9, length=140,
                    command=lambda v: setattr(dj.engine, "volume", float(v)))
    vol.pack(side="right", padx=6)
    status = ttk.Label(root, text="", foreground="#555")
    status.pack(fill="x", padx=8, pady=(0, 6))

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
        u = simpledialog.askstring("YouTube", "Pegá el link:")
        if u and u.strip():
            dj.add_url(u.strip())

    def refresh():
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
        if cur:
            i = cur.t.info
            now.config(text="Sonando: %s   (%.1f BPM)" % (cur.t.entry.title, i.bpm * cur.rate))
            bar["value"] = 1000 * min(1.0, cur.pos / SR / i.dur)
            txt = "%s / %s" % (fmt(cur.pos / SR), fmt(i.dur))
            if eng.trans is not None:
                txt += "   ·   mezclando con: " + eng.nxt.t.entry.title
            elif eng.nxt is not None and eng.plan is not None:
                txt += "   ·   siguiente: %s (mezcla en %s)" % (
                    eng.nxt.t.entry.title, fmt((eng.plan.mix_src - cur.pos) / SR / max(cur.rate, 0.1)))
            nxt.config(text=txt)
        else:
            now.config(text="—")
            bar["value"] = 0
            nxt.config(text="")
        status.config(text=dj.message)
        root.after(300, refresh)

    def on_close():
        dj.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh()
    root.mainloop()


if __name__ == "__main__":
    run_gui()
