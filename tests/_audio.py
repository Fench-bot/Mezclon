"""Temas sintéticos para las pruebas: un bombo en cada beat más un poco de ruido (sin archivos de audio en el repo)."""
import os
import wave

import numpy as np


def make_track(path, bpm=124, secs=40, sr=44100, seed=0):
    rng = np.random.RandomState(seed)
    n = int(sr * secs)
    x = rng.randn(n) * 0.02
    step = int(sr * 60.0 / bpm)
    k = np.arange(int(sr * 0.12))
    kick = np.sin(2 * np.pi * (60 + 90 * np.exp(-k / 400.0)) * k / sr) * np.exp(-k / 1500.0)
    for i in range(0, n - len(kick), step):
        x[i:i + len(kick)] += kick * 0.8
    st = np.repeat(np.clip(x, -1, 1)[:, None], 2, axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((st * 32000).astype("<i2").tobytes())
    return path


def make_set(folder, n=4):
    os.makedirs(folder, exist_ok=True)
    return [make_track(os.path.join(folder, "Tema %d.wav" % (i + 1)), bpm=118 + 4 * i, seed=i) for i in range(n)]


def make_song(path, bpm0=124, bpm1=None, secs=120, sr=44100, seed=0, intro_bars=8, outro_bars=8, vocal_from=None):
    """Tema con forma: intro solo de hi-hat, cuerpo con bombo + bajo y una «voz» (tonos sostenidos en los medios) por tramos, y outro sin voz.
    Si bpm1 es distinto de bpm0 el tempo cambia de a poco (como una banda en vivo). Devuelve los tiempos reales de cada beat."""
    bpm1 = bpm1 or bpm0
    rng = np.random.RandomState(seed)
    n = int(sr * secs)
    x = rng.randn(n) * 0.01
    t, beats = 0.5, []
    while t < secs - 1.0:
        beats.append(t)
        t += 60.0 / np.interp(t, [0, secs], [bpm0, bpm1])
    beats = np.array(beats)
    k = np.arange(int(sr * 0.14))
    kick = np.sin(2 * np.pi * (55 + 100 * np.exp(-k / 350.0)) * k / sr) * np.exp(-k / 1800.0)
    hat = rng.randn(int(sr * 0.03)) * np.exp(-np.arange(int(sr * 0.03)) / 150.0) * 0.12
    nbar = len(beats) // 4
    for i, b in enumerate(beats):
        bar = i // 4
        a = int(b * sr)
        if a + len(hat) < n:
            x[a:a + len(hat)] += hat
        mid = int((beats[i + 1] - b) / 2 * sr) if i + 1 < len(beats) else 0
        if mid and a + mid + len(hat) < n:
            x[a + mid:a + mid + len(hat)] += hat * 0.7
        body = intro_bars <= bar < nbar - outro_bars
        if body and a + len(kick) < n:
            x[a:a + len(kick)] += kick * (0.9 if i % 4 else 1.1)
    tt = np.arange(n) / sr
    voc = np.zeros(n)
    vf = intro_bars if vocal_from is None else vocal_from
    for bar in range(nbar):
        if vf <= bar < nbar - outro_bars and (bar - vf) % 16 < 12:       # 12 compases con voz, 4 sin (puente)
            a, b = int(beats[bar * 4] * sr), int(beats[min(bar * 4 + 4, len(beats) - 1)] * sr)
            f0 = 330 * 2 ** (((bar * 5) % 7) / 12.0)
            seg = tt[a:b]
            voc[a:b] = (np.sin(2 * np.pi * f0 * seg) + 0.5 * np.sin(2 * np.pi * 2 * f0 * seg + 0.3) + 0.3 * np.sin(2 * np.pi * 3 * f0 * seg)) \
                * np.hanning(b - a) ** 0.3 * (1 + 0.04 * np.sin(2 * np.pi * 5 * seg))
    x = x + 0.22 * voc + 0.05 * np.sin(2 * np.pi * 55 * tt) * (voc != 0)
    x = x / np.abs(x).max() * 0.8
    st = np.repeat(x[:, None], 2, axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((st * 32000).astype("<i2").tobytes())
    return beats
