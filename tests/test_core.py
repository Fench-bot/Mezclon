"""Cola, favoritos, silenciar, repetir, estadísticas y control remoto del DJ."""
import os
import tempfile

from _shim import dj
from _util import new_dj

d = new_dj(3)
E = d.entries
assert all(e.status == "listo" for e in E), [(e.title, e.status) for e in E]

# fila
assert d.queue_front(E[2]) and d.queue == [E[2]]
assert d.queue_front(E[1]) and d.queue == [E[1], E[2]]
assert d.queue_move(E[2], -1) and d.queue == [E[2], E[1]]
d.queue = []
d.now = None
d.queue_front(E[2])
assert d.pick(E[0].info) is E[2] and d.queue == []

# silenciar / favorito
assert d.toggle_mute(E[0]) is True
for _ in range(20):
    assert d.pick(E[1].info) is not E[0]
    for e in E:
        e.status = "listo"
assert d.toggle_mute(E[0]) is False
assert d.toggle_fav(E[0]) is True and d.toggle_fav(E[0]) is False

# repetir con todos tocados (antes la música se cortaba)
d.repeat = True
for e in E:
    e.status, e.played = "tocada", True
d.now = E[0]
assert d.pick(E[0].info) not in (None, E[0])

# estadísticas
dj.STATS_PATH = os.path.join(tempfile.mkdtemp(), "stats.json")
st = dj.new_stats()
st["seconds"] = 3725.0
dj.save_stats(st)
dj.save_stats(st)
assert dj.load_stats()["seconds"] == 3725.0
open(dj.STATS_PATH, "w").write("{roto")
assert dj.load_stats()["seconds"] == 3725.0            # archivo dañado: usa el respaldo
assert dj.fmt_minutes(3725) == "1 h 02 min"

# control remoto: valores raros no rompen nada
for e in E:
    e.status, e.played = "listo", False
R = dj.Remote(d)
assert R.act("volume", 0.4)["ok"] and abs(d.engine.volume - 0.4) < 1e-6
assert R.act("volume", "no")["ok"] is False
assert R.act("genre", "zzz")["ok"] is False
assert R.act("borrar_todo", 1)["ok"] is False
assert R.act("next", "999")["ok"] is False
print("OK test_core")
