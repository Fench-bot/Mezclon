"""Biblioteca permanente de links y caché con tope (0.26.0)."""
import os
import tempfile
import time

import _shim  # noqa: F401
from mezclon.biblioteca import Biblioteca, video_id, url_for

d = tempfile.mkdtemp()
cache = os.path.join(d, "cache")
os.makedirs(cache)
path = os.path.join(d, "bib.json")


def fake(vid, mb, age):
    p = os.path.join(cache, vid + ".webm")
    with open(p, "wb") as f:
        f.write(b"x" * (mb * 1_000_000))
    with open(os.path.join(cache, vid + ".title"), "w") as f:
        f.write(vid)
    t = time.time() - age
    os.utime(p, (t, t))
    return p


assert video_id("https://youtu.be/dQw4w9WgXcQ?t=3") == "dQw4w9WgXcQ" and video_id("hola") is None
assert url_for("dQw4w9WgXcQ").endswith("v=dQw4w9WgXcQ")

b = Biblioteca(path, cache)
b.upsert("AAAAAAAAAAA", "https://youtu.be/AAAAAAAAAAA")
b.upsert("AAAAAAAAAAA", "Tema A", bpm=120.5, key="8A", dur=200)       # el título real reemplaza al provisorio
b.upsert("BBBBBBBBBBB", "Tema B")
b.upsert("CCCCCCCCCCC", "Tema C")
b.touch("AAAAAAAAAAA")
b.set_pin(["BBBBBBBBBBB"], True)
b2 = Biblioteca(path, cache)                                           # persiste entre sesiones
assert b2.items["AAAAAAAAAAA"]["title"] == "Tema A" and b2.items["AAAAAAAAAAA"]["plays"] == 1 and b2.items["AAAAAAAAAAA"]["bpm"] == 120.5
assert b2.pinned() == ["BBBBBBBBBBB"]
assert [x["title"] for x in b2.listing("tema b")] == ["Tema B"] and len(b2.listing("")) == 3
assert b2.cached_path("AAAAAAAAAAA") is None

pa, pb, pc = fake("AAAAAAAAAAA", 10, 300), fake("BBBBBBBBBBB", 10, 900), fake("CCCCCCCCCCC", 10, 100)
assert b2.cached_path("AAAAAAAAAAA") == pa and b2.cache_bytes() >= 30_000_000
assert b2.enforce(0) == 0                                              # sin límite: no borra nada
freed = b2.enforce(25_000_000)                                         # sobran ~5 MB: sale el menos usado que no está fijado (A)
assert freed >= 10_000_000 and not os.path.exists(pa) and os.path.exists(pb) and os.path.exists(pc), freed
assert not os.path.exists(os.path.join(cache, "AAAAAAAAAAA.title"))     # se va el grupo completo
b2.enforce(1_000_000, keep={pc})                                        # lo de la lista (keep) y lo offline sobreviven a cualquier tope
assert os.path.exists(pb) and os.path.exists(pc)
b2.set_pin(["BBBBBBBBBBB"], False)
b2.enforce(1_000_000, keep={pc})
assert not os.path.exists(pb) and os.path.exists(pc)
b2.remove(["CCCCCCCCCCC"])
assert "CCCCCCCCCCC" not in Biblioteca(path, cache).items
open(path, "w").write("{roto")                                          # archivo dañado: arranca vacío sin fallar
assert Biblioteca(path, cache).items == {}
print("OK test_biblioteca")

# integración con el DJ: al agregar un link queda en la biblioteca, y bib_add lo vuelve a mandar a la lista
from mezclon import core
from mezclon.entry import Entry
d2 = tempfile.mkdtemp()
core.DJ._submit = lambda self, e: None
dj = core.DJ()
dj.bib = Biblioteca(os.path.join(d2, "b.json"), os.path.join(d2, "c"))
assert dj._add(Entry("https://www.youtube.com/watch?v=DDDDDDDDDDD", "Tema D", None, is_url=True))
assert "DDDDDDDDDDD" in dj.bib.items
seen = []
dj.add_url = lambda url, whole=None, hint=None: seen.append((url, whole))
assert dj.bib_add(["DDDDDDDDDDD", "NOEXISTE0000"]) == 1 and seen == [("https://www.youtube.com/watch?v=DDDDDDDDDDD", False)]
assert dj.trim_cache() == 0
print("OK integración biblioteca")

# buscador: normalización de lo que devuelve yt-dlp
from mezclon.biblioteca import fmt_dur, normalize_results, search as bsearch
raw = [{"id": "aaaaaaaaaaa", "title": " Tema 1 ", "channel": "Canal X", "duration": 215},
       {"id": "aaaaaaaaaaa", "title": "repetido"},                                   # repetido: se descarta
       {"id": "UCxxxxxxxxxxxxxxxxxxxxxx", "title": "Un canal"},                       # no es un video de 11 caracteres
       {"id": "bbbbbbbbbbb", "title": "Tema 2", "uploader": "Subidor", "duration": 3725.4},
       {"id": "cccccccccc!", "title": "id inválido"}, None, "x"]
r = normalize_results(raw)
assert [x["id"] for x in r] == ["aaaaaaaaaaa", "bbbbbbbbbbb"] and r[0]["title"] == "Tema 1" and r[0]["channel"] == "Canal X" and r[1]["channel"] == "Subidor"
assert fmt_dur(215) == "3:35" and fmt_dur(3725) == "1:02:05" and fmt_dur(0) == "–"
from mezclon import guests
guests.yt_search = lambda q, n=12: raw
assert [x["id"] for x in bsearch("hola mundo")] == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
guests.yt_info = lambda url: {"title": "Directo", "duration": 100, "channel": "C"}
d = bsearch("https://youtu.be/dQw4w9WgXcQ")
assert d == [{"id": "dQw4w9WgXcQ", "title": "Directo", "channel": "C", "dur": 100}], d
print("OK buscador")
