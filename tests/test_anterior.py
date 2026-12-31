"""«Anterior»: reinicia el tema si ya avanzó; recién empezado, mezcla hacia el que sonó antes y después sigue con el actual."""
import time
from _util import new_dj
from mezclon.constants import SR

d = new_dj(3)
eng = d.engine


def hasta(cond, s=60):
    t = time.time()
    while not cond():
        assert time.time() - t < s, "no llegó"
        eng.render(4096)
        time.sleep(0.01)


d.play()
hasta(lambda: d.now is not None and eng.nxt is not None)
primero = d.now
assert d.historial == []
# sin historial: siempre reinicia
for _ in range(100):
    eng.render(4096)
assert d.prev_track() == "reinicio" and eng.cur.pos == eng.cur.t.info.active_start * SR
d.mix_now()
hasta(lambda: d.now is not primero and eng.trans is None)
segundo = d.now
assert d.historial == [primero]
# pasado el umbral reinicia; la segunda vez vuelve al anterior con mezcla
eng.cur.pos = (eng.cur.t.info.active_start + 6) * SR
assert d.prev_track() == "reinicio" and d.now is segundo
assert d.prev_track() == "anterior"
assert d.prev_track() is None                       # no se encadenan pedidos
hasta(lambda: d.now is primero and eng.trans is None)
assert d.historial == [], d.historial
hasta(lambda: eng.nxt is not None)
assert eng.nxt.t.entry is segundo                   # después sigue con el que estaba sonando
d.stop()
assert d.historial == []
print("OK anterior")
