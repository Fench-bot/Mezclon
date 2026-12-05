"""Archivos raros: vacíos, de medio segundo, silencio, roto, de otro formato. El programa no se cae y toca lo que sirve."""
import os
import tempfile
import time
import wave

import numpy as np

from _audio import make_track
from _shim import dj
from _util import FakeOutput

tmp = tempfile.mkdtemp()


def wav(name, sr, n, ch=1, noise=False):
    p = os.path.join(tmp, name)
    x = np.random.randn(n) * 0.3 if noise else np.zeros(n)
    with wave.open(p, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(np.repeat(x, ch), -1, 1) * 32000).astype("<i2").tobytes())
    return p


files = [wav("vacio.wav", 44100, 0), wav("medio.wav", 44100, 22050, noise=True), wav("silencio.wav", 44100, 44100 * 20),
         wav("mono8k.wav", 8000, 8000 * 20, noise=True), make_track(os.path.join(tmp, "bueno.wav"))]
open(os.path.join(tmp, "roto.mp3"), "wb").write(os.urandom(5000))
open(os.path.join(tmp, "texto.mp3"), "w").write("no soy un mp3")
files += [os.path.join(tmp, "roto.mp3"), os.path.join(tmp, "texto.mp3")]
dj.Output = FakeOutput
d = dj.DJ()
d.add_files(files)
t = time.time()
while any(e.status in ("en cola", "analizando") for e in d.entries) and time.time() - t < 90:
    time.sleep(0.3)
st = {os.path.basename(e.title): e.status for e in d.entries}
print(st)
assert st["bueno"] == "listo"
assert st["roto"] == "error" and st["texto"] == "error" and st["vacio"] == "error"
d.play()
time.sleep(3)
assert d.now is not None
d.stop()
print("OK test_edge")
