"""Saltar de género en plena sesión: suenan los temas de ese género, el siguiente ya cargado se cambia y todo vuelve con «Automático»."""
import types
from _shim import dj
from mezclon import core
from mezclon.entry import Entry

d = core.DJ(); logs = []; d.log = logs.append; d._submit = lambda e: None; d.pool.submit = lambda f, e: None
def ent(title, hint, status="listo"):
    e = Entry("/m/%s/%s.mp3" % (hint, title), title, hint); e.status = status; e.genre = hint or "general"
    e.info = types.SimpleNamespace(bpm=120.0, energy=1.0, key=None, key_conf=0.0, dur=200.0, play_end=200.0, active_start=0.0)
    d.entries.append(e); return e
rock = [ent("R%d" % i, "rock") for i in range(3)]
bach = [ent("B%d" % i, "bachata") for i in range(3)]
free = ent("Suelto", None)
d.smart = False; d.repeat = False

# --- automático: se respeta el orden de la lista y cada tema usa su carpeta
assert d.focus() is None and d.entry_genre(rock[0]) == "rock" and d.entry_genre(bach[0]) == "bachata"
assert d.pick(None) is rock[0]

# --- saltar a bachata: solo bachata mientras haya; cada tema conserva su estilo
d.set_genre("bachata")
assert d.focus() == "bachata" and d.session_genre() == "bachata"
assert d.entry_genre(rock[0]) == "rock" and d.entry_genre(bach[0]) == "bachata" and d.entry_genre(free) == "bachata"
assert any("Género: Bachata" in m for m in logs)
got = []
for _ in range(3):
    e = d.pick(None); got.append(e); e.played = True; e.status = "tocada"
assert got == bach
# se acabaron: avisa una sola vez y sigue con el resto
e = d.pick(None); assert e in rock + [free] and sum("No quedan temas de Bachata" in m for m in logs) == 1
d.pick(None); assert sum("No quedan temas de Bachata" in m for m in logs) == 1
# con «repetir» vuelven a empezar los del género
for x in bach: x.played = True; x.status = "tocada"
d.repeat = True; e = d.pick(None); assert e in bach and e.status == "listo"
d.repeat = False
for x in bach: x.played = False; x.status = "listo"

# --- saltar de género otra vez (rock): los de bachata esperan
d.set_genre("rock"); assert d.focus() == "rock"
assert d.pick(None) in rock
# --- la fila del anfitrión manda por encima del género
d.queue = [bach[1]]; assert d.pick(None) is bach[1]; d.queue = []; bach[1].played = False; bach[1].status = "listo"
# --- silenciados no suenan aunque sean del género
for x in rock: x.muted = True
assert d.pick(None) in bach + [free]
for x in rock: x.muted = False
# --- un género sin temas propios: se usa para mezclar todo, como siempre (y no hay foco)
d.set_genre("cumbia"); assert d.focus() is None and d.entry_genre(rock[0]) == "cumbia" and d.entry_genre(bach[0]) == "cumbia"
# --- volver a automático
d.set_genre("auto"); assert d.focus() is None and d.entry_genre(rock[0]) == "rock" and d.entry_genre(free) in ("rock", "bachata", "general")

# --- con el motor: el siguiente ya cargado de otro género vuelve a la lista; «mezclar ya» pide pasar enseguida
class Eng:
    def __init__(s): s.lock = core.threading.RLock(); s.nxt = None; s.plan = None; s.trans = None; s.cur = None
d2 = core.DJ(); d2.log = lambda m: None; d2.pool.submit = lambda f, e: None; d2._submit = lambda e: None
d2.engine = Eng()
r1 = Entry("/m/r.mp3", "R", "rock"); b1 = Entry("/m/b.mp3", "B", "bachata"); d2.entries += [r1, b1]
r1.status = "siguiente"; r1.played = True; r1.info = types.SimpleNamespace(bpm=100.0)
d2.engine.nxt = types.SimpleNamespace(t=types.SimpleNamespace(entry=r1)); d2.engine.plan = object()
d2.set_genre("bachata")
assert d2.engine.nxt is None and r1.status == "listo" and r1.played is False
# si el siguiente ya era del género, se queda
b1.status = "siguiente"; d2.engine.nxt = types.SimpleNamespace(t=types.SimpleNamespace(entry=b1)); d2.engine.plan = object()
d2.set_genre("auto"); d2.set_genre("bachata"); assert d2.engine.nxt is not None
# en plena mezcla no se toca
d2.engine.trans = object(); d2.set_genre("auto"); d2.set_genre("bachata"); assert d2.engine.nxt is not None
d2.engine.trans = None; d2.engine.nxt = None; d2.skip_pending = False
d2.mix_now = lambda: setattr(d2, "skip_pending", True); d2.set_genre("auto"); d2.set_genre("bachata", now=True); assert d2.skip_pending
# reanálisis: pasar a un género sin temas propios vuelve a analizar todos; entre géneros con temas solo los sin carpeta
d3 = core.DJ(); d3.log = lambda m: None; sub = []; d3.pool.submit = lambda f, e: sub.append(e); d3._submit = lambda e: None
x1, x2, x3 = (Entry("/m/%s.mp3" % n, n, h) for n, h in (("a", "rock"), ("b", "bachata"), ("c", None)))
for x in (x1, x2, x3): x.status = "listo"; d3.entries.append(x)
d3.set_genre("rock"); assert sub == [x3]
sub.clear(); for_x = [x3]; x3.status = "listo"; d3.set_genre("bachata"); assert sub == [x3]
for x in (x1, x2, x3): x.status = "listo"
sub.clear(); d3.set_genre("salsa"); assert set(sub) == {x1, x2, x3}
print("genero OK")
