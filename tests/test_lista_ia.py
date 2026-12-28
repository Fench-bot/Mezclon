"""Reproducir una lista desde un tema elegido: arranca ahí y la IA sigue eligiendo dentro de la lista, sin repetir hasta agotarla."""
import _shim  # noqa: F401
from _util import new_dj

from mezclon.biblioteca import video_id

d = new_dj(4)
E = list(d.entries)
ids = ["aaaaaaaaaa%d" % i for i in range(4)]
for e, v in zip(E, ids):
    e.vid = v
    d.bib.upsert(v, e.title)
by = dict(zip(ids, E))


def fake_add(url, whole=False, **kw):
    d.entries.append(by[video_id(url)])
d.add_url = fake_add
d.play = lambda: None
n = d.play_list_from(ids, ids[2])
assert n == 4 and d.list_random and d.smart, n
assert d.entries[0] is E[2]
assert d.pick(None) is E[2] and d.first_vid is None
E[2].played = True
seen = {E[2]}
cur = E[2].info
for _ in range(3):                       # los otros tres salen una vez cada uno
    e = d.pick(cur)
    assert e is not None and e not in seen
    e.played = True
    seen.add(e)
    cur = e.info
assert len(seen) == 4
d.now = E[3]
assert d.pick(cur) is not None           # lista agotada: vuelve a empezar (no queda en silencio)
assert d.play_list_from(["nnnnnnnnnnn"], None) == 0        # temas que no están en la biblioteca se ignoran
# si el tema elegido todavía se está analizando, no arranca con otro
d2 = new_dj(3)
F = list(d2.entries)
for i, e in enumerate(F):
    e.vid = "bbbbbbbbbb%d" % i
d2.first_vid, d2._first_t0 = F[1].vid, __import__("time").time()
F[1].status = "analizando"
assert d2.pick(None) is None
F[1].status = "listo"
assert d2.pick(None) is F[1]
print("OK lista IA")
