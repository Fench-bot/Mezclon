"""Duplicados: el mismo archivo/video se omite; mismo título u otro archivo que suena igual quedan como par para elegir cuál sacar."""
import os, time, types
import numpy as np
from _shim import dj
from mezclon import core
from mezclon.entry import Entry

d = core.DJ(); d.log = lambda m: None
d._submit = lambda e: None                                       # sin bajar ni analizar

def add(path, title=None):
    e = Entry(path, title or os.path.splitext(os.path.basename(path))[0], None); return e, d._add(e)

# --- exactamente el mismo archivo: se omite sin preguntar
a, ok = add("/m/Bachata Rosa.mp3"); assert ok
b, ok = add("/m/Bachata Rosa.mp3"); assert not ok and d.pending_dups() == []
# --- mismo título en otra carpeta / con (Official Video): entra y queda anotado el par
c, ok = add("/otra/Bachata Rosa (Official Video).mp3"); assert ok and c in d.entries
ps = d.pending_dups(); assert len(ps) == 1 and ps[0]["a"] is a and ps[0]["b"] is c and ps[0]["why"] == "mismo título"
# no se repite el mismo par
assert d._note_dup(a, c, "x") is False and d._note_dup(c, a, "x") is False and len(d.pending_dups()) == 1
# canciones distintas: sin pares
add("/m/Otra cosa distinta.mp3"); add("/m/Rock del bueno.mp3"); assert len(d.pending_dups()) == 1
# el mismo video de YouTube: se omite; el de YouTube con el mismo título que un archivo: par
y1 = Entry("https://www.youtube.com/watch?v=abcdefghijk", "https://www.youtube.com/watch?v=abcdefghijk", None, is_url=True)
assert d._add(y1)
y2 = Entry("https://youtu.be/abcdefghijk", "x", None, is_url=True); assert not d._add(y2)
# --- al bajarse el título real resulta ser uno que ya estaba
y1.title = "Rock del bueno"; y1._keys = None
twin = d._title_dup(y1); assert twin is not None and d._note_dup(twin, y1, "mismo título")
assert len(d.pending_dups()) == 2

# --- quitar uno resuelve el par; los pares con temas ya quitados se descartan solos
d.remove_entries([c]); assert [x["why"] for x in d.pending_dups()] == ["mismo título"] and d.pending_dups()[0]["b"] is y1
d.dups.clear()

# --- «Buscar duplicados» revisa toda la lista: títulos y audio
d2 = core.DJ(); d2.log = lambda m: None; d2._submit = lambda e: None
rng = np.random.default_rng(5)
fp = rng.standard_normal((60, 16)).astype(np.float32)
def info(bpm, fpv, start=0.0, end=200.0):
    return types.SimpleNamespace(bpm=bpm, fp=fpv, active_start=start, play_end=end, dur=end)
ea, eb, ec, ed = (Entry("/x/%s.mp3" % n, n, None) for n in ("Uno", "Dos", "Tres", "Cuatro"))
for e in (ea, eb, ec, ed): d2.entries.append(e)
ea.info, eb.info = info(120.0, fp), info(120.5, fp + 0.01 * rng.standard_normal(fp.shape).astype(np.float32))   # el mismo tema reencodado
ec.info, ed.info = info(120.0, rng.standard_normal((60, 16)).astype(np.float32)), info(90.0, fp)            # distinto / otro tempo
n = d2.find_duplicates(); ps = d2.pending_dups()
assert n == 1 and ps[0]["why"] == "suenan igual" and {ps[0]["a"], ps[0]["b"]} == {ea, eb}, [(p["a"].title, p["b"].title, p["why"]) for p in ps]
assert d2.find_duplicates() == 0                                                                           # no repite lo ya anotado

# --- al terminar el análisis de uno que suena igual a otro: ya no se borra solo, se anota
d3 = core.DJ(); msgs = []; d3.log = msgs.append
p1 = Entry("/y/a.mp3", "Tema A", None); p2 = Entry("/y/b.mp3", "Tema B", None); d3.entries += [p1, p2]
p1.info = info(100.0, fp); p1.status = "listo"
p2.info = info(100.0, fp)
assert d3._audio_dup(p2) is p1
d3._note_dup(p1, p2, "suenan igual")
assert not p1.removed and not p2.removed and len(d3.pending_dups()) == 1
print("dups OK")
