"""Descubrir: sugiere a partir de lo que más escuchás, sin repetir lo que ya tenés ni lo que descartaste."""
import os
import random
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from _shim import dj
from mezclon import descubrir
from mezclon.biblioteca import Biblioteca
from mezclon.gusto import Gusto

tmp = tempfile.mkdtemp()
descubrir.PATH = os.path.join(tmp, "descubrir.json")
bib = Biblioteca(os.path.join(tmp, "bib.json"), tmp)
gusto = Gusto(os.path.join(tmp, "gusto.json"))
assert descubrir.sugerir(bib, gusto, mezcla=lambda v: []) == []

vid = lambda i: "v%010d" % i
for i in range(20):
    bib.upsert(vid(i), "Artista - Tema %d" % i, plays=i)
gusto.d["yt:" + vid(19)] = [0, 5]                       # siempre lo salteás: no sirve de semilla
sem = descubrir.semillas(bib, gusto, random.Random(1))
assert len(sem) == 4 and vid(19) not in [s[0] for s in sem] and all(int(s[0][1:]) >= 7 for s in sem), sem


def mezcla(v):
    n = int(v[1:])
    e = [{"id": vid(3), "title": "Ya lo tengo", "duration": 200},
         {"id": "largo%06d" % n, "title": "Mix de una hora %d" % n, "duration": 3600},
         {"id": "otra_%06d" % n, "title": "Otro Canal - Tema 5", "duration": 200},          # mismo tema, otra subida
         {"id": "comun000000", "title": "En todas las mezclas", "duration": 200, "channel": "C"}]
    return e + [{"id": "n%02d_%07d" % (n, k), "title": "Nuevo %d %d" % (n, k), "duration": 180} for k in range(5)]


res = descubrir.sugerir(bib, gusto, rng=random.Random(1), mezcla=mezcla)
ids = [r["id"] for r in res]
assert len(res) == 12 and len(set(ids)) == 12 and ids.count("comun000000") == 1, ids
assert not any(i.startswith(("v00", "largo", "otra")) for i in ids)
assert len({r["semilla"] for r in res[:4]}) == 4 and all(r["mucho"] for r in res)
descubrir.descartar(ids[0])
res2 = descubrir.sugerir(bib, gusto, vistos=ids[1:], rng=random.Random(1), mezcla=mezcla)
assert res2 and not set(ids) & {r["id"] for r in res2}


def cae(v):
    raise OSError("sin red")


try:
    descubrir.sugerir(bib, gusto, mezcla=cae)
    raise AssertionError("tenía que fallar")
except OSError:
    pass

# la pantalla: muestra, descarta y agrega
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])
from mezclon.core import DJ
from mezclon.qt import dlg_agregar, pag_descubrir
from mezclon.qt.ventana import Ventana

pag_descubrir.biblioteca.thumb_png = lambda *a, **k: None
d = DJ()
d.bib = bib
w = Ventana(d)
w.show()
w.ir("buscar")
bus = w.pag["buscar"]
pag = bus.descubrir
pag.cargado = True
bus.ver(1)
pag.mostrar(pag.token, res)
assert len(pag.filas) == 12
pag.descartar(pag.filas[ids[1]])
assert ids[1] in descubrir.descartados() and len(pag.filas) == 11
dlg_agregar.pedir_lista = lambda *a, **k: "Nuevas"
pag.agregar(pag.filas[ids[2]])
assert ids[2] in d.listas.get("Nuevas") and ids[2] in bib.items and len(pag.filas) == 10
d.listas.delete("Nuevas")
d.playing, d.preview_dev = True, ""
pag.escuchar(pag.filas[ids[3]])
assert pag.sonando is None and pag.msg.text()           # no suena encima de la fiesta
d.playing = False
bus.buscar_texto("")
assert bus.pila.currentIndex() == 0
print("OK test_descubrir")
