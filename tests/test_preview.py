"""Vista previa de la próxima mezcla y diagnóstico exportable."""
import json
import os
import tempfile
import zipfile

import numpy as np

import _shim  # noqa: F401
from _audio import make_song
from mezclon.analysis import analyze
from mezclon.constants import SR
from mezclon.engine import Engine, TrackData
from mezclon.media import decode
from mezclon.profiles import PROFILES

tmp = tempfile.mkdtemp()
prof = dict(PROFILES["general"])

def song(n, **kw):
    p = os.path.join(tmp, n + ".wav")
    make_song(p, **kw)
    info = analyze(p, prof)
    class E:
        title = n
    return TrackData(E(), info, decode(p, SR, 2))

TA = song("A", bpm0=124, secs=150, seed=1)
TB = song("B", bpm0=126, secs=150, seed=2, intro_bars=0, vocal_from=0)
# 6) vista previa: no toca el motor en vivo, dura algo razonable y «cambiar técnica» elige otra
pr = dict(prof, moves={"eq_blend": 1}, max_play=70)
e = Engine()
e.start(TA)
e.queue_next(TB, pr)
for _ in range(50):
    e.render(1024)
pos0, cur0 = e.cur.pos, e.cur
r = e.preview()
assert r is not None
au, mv = r
assert au.ndim == 2 and au.shape[1] == 2 and 5 * SR < len(au) <= 130 * SR and np.isfinite(au).all() and np.abs(au).max() > 0.01
assert e.cur is cur0 and e.cur.pos == pos0 and e.trans is None and e.nxt is not None, "la vista previa movió el motor en vivo"
assert Engine().preview() is None
seen = set()
for _ in range(6):
    e.replan(dict(prof, moves={"eq_blend": 1, "echo_out": 1, "bass_swap": 1}))
    seen.add(e.preview()[1])
assert len(seen) >= 2, seen

# diagnóstico: trae los archivos y no filtra datos privados
import mezclon.diag as d
cfgp = os.path.join(tmp, "config.json")
json.dump({"yt_cookies": "SECRETO123", "ntfy_topic": "SECRETO456", "music_root": os.path.expanduser("~") + "/Musica", "volume": 0.5}, open(cfgp, "w"))
import mezclon.config as C
C.CONFIG_PATH = cfgp
d.DATA_DIR = tmp
open(os.path.join(tmp, "crash.log"), "w").write("traza\n")


class FakeDJ:
    logbuf = ["12:00 hola", "12:01 chau"]
    playing = False

zp = os.path.join(tmp, "diag.zip")
names = d.export(zp, FakeDJ())
z = zipfile.ZipFile(zp)
blob = b"".join(z.read(n) for n in z.namelist()).decode("utf8", "replace")
assert {"diagnostico.txt", "config.json", "crash.log", "registro.txt"} <= set(names) <= set(z.namelist())
assert "SECRETO123" not in blob and "SECRETO456" not in blob
assert os.path.expanduser("~") not in blob or os.path.expanduser("~") == "/"
print("OK test_preview")
