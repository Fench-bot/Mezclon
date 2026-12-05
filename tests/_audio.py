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
