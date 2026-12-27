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

# arrastrar y soltar en la lista
X = list(d.entries)
d.queue = []
d.now = None
X[0].status, X[1].status, X[2].status = "sonando", "listo", "listo"
d.now = X[0]
assert not d.move_entry(X[0], X[2])                                   # el que suena no se mueve
assert d.move_entry(X[2], X[0])                                       # no se cuela antes del que suena
assert d.entries == [X[0], X[2], X[1]] and d.queue == [X[2]]
assert d.move_entry(X[1], X[2]) and d.entries == [X[0], X[1], X[2]]   # sube antes que X[2]
assert d.queue == [X[1], X[2]]                                        # la fila sigue el orden de la lista
assert d.move_entry(X[1], X[2], after=True) and d.queue == [X[2], X[1]]
X[1].status = "siguiente"
assert not d.move_entry(X[1], X[2])
d.queue, d.now = [], None
for e in X:
    e.status = "listo"
d.entries[:] = X

# ordenar por mezcla: lo fijo no se mueve, queda el mismo conjunto y la fila sigue la lista
d4 = new_dj(5)
Y = list(d4.entries)
Y[0].status, d4.now = "sonando", Y[0]
before = set(id(e) for e in Y)
n = d4.auto_order()
assert Y[0] is d4.entries[0] and set(id(e) for e in d4.entries) == before and n >= 0
assert d4.queue == [e for e in d4.entries if e in d4.queue]
assert d4.auto_order() == 0                                           # ya ordenada: no mueve nada
assert new_dj(2).auto_order() == 0                                    # con menos de 3 no hace nada

# aprender de vos: lo que salteás seguido pesa en contra
import mezclon.gusto as gu
g = gu.Gusto(os.path.join(tempfile.mkdtemp(), "gusto.json"))
e0 = d4.entries[1]
assert g.rechazo(e0) == 0.0
g.sono(e0); g.salto(e0); g.salto(e0); g.salto(e0)
assert abs(g.rechazo(e0) - 0.75) < 1e-9
assert gu.Gusto(g.path).rechazo(e0) == 0.75                           # persiste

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
