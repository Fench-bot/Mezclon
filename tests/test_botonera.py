"""Botonera: los efectos suenan (con y sin música), bajan la música, se cortan al tocarlos de nuevo y los audios propios
arman páginas nuevas."""
import os
import tempfile
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from _shim import dj
from mezclon import efectos
from mezclon.engine import Engine

tmp = tempfile.mkdtemp()
b = efectos.Botonera(os.path.join(tmp, "bot"))
assert len(b.botones()) == 7 and b.paginas() == 1
for clave, _n, _p in b.botones():
    a = b.audio(clave)
    assert a is not None and a.ndim == 2 and a.shape[1] == 2 and 0.5 < np.abs(a).max() <= 0.81 and np.isfinite(a).all(), clave

# sin música: el efecto suena igual, termina y no queda nada
e = Engine()
e.volume = 0.5
assert e.shot("sirena", b.audio("sirena"), 0.8, True) is True
bloques = [e.render(1024) for _ in range(5)]
assert max(np.abs(x).max() for x in bloques) > 0.1 and e.playing_shots() == ["sirena"] and e.duck < 0.6
assert e.shot("sirena", b.audio("sirena"), 0.8, True) is False and e.playing_shots() == []     # segundo toque: lo corta
for _ in range(30):
    assert np.abs(e.render(1024)).max() == 0.0
assert e.duck == 1.0
e.shot("bocina", b.audio("bocina"))
for _ in range(100):
    e.render(1024)
assert e.playing_shots() == []


class Rec:
    n = 0

    def feed(self, x):
        self.n += 1


e.rec = Rec()
e.render(1024)
assert e.rec.n == 0                       # en silencio no graba, como antes
e.shot("subida", b.audio("subida"))
e.render(1024)
assert e.rec.n == 1                       # el efecto queda en la grabación


def wav(nombre, seg=0.3):
    p = os.path.join(tmp, nombre)
    with wave.open(p, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes((np.sin(np.arange(int(22050 * seg)) * 0.2) * 12000).astype(np.int16).tobytes())
    return p


# audios propios: las páginas aparecen a medida que se agregan (siempre queda un lugar para «agregar»)
assert b.agregar(wav("uno.wav")) is None and b.paginas() == 1
assert b.agregar(wav("dos.wav")) is None and len(b.botones()) == 9 and b.paginas() == 2
for i in range(9):
    assert b.agregar(wav("x%d.wav" % i)) is None
assert len(b.botones()) == 18 and b.paginas() == 3
malo = os.path.join(tmp, "malo.mp3")
open(malo, "wb").write(b"no es audio" * 10)
assert b.agregar(malo) and b.agregar(os.path.join(tmp, "nota.txt")) and len(b.botones()) == 18
clave = b.propios[0]["f"]
b.renombrar(clave, "Mi frase")
otra = efectos.Botonera(b.carpeta)
assert otra.propios[0]["n"] == "Mi frase" and len(otra.propios) == 11 and otra.audio(clave) is not None
otra.quitar(clave)
assert len(otra.propios) == 10 and not os.path.exists(os.path.join(b.carpeta, clave))

# la ventana: pagina, agrega y dispara
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])
from mezclon.core import DJ
from mezclon.qt.ventana import Ventana

d = DJ()
d.botonera = otra
d.output.start = lambda: None
w = Ventana(d)
w.show()
son = w.pag["sonando"]
son.btn_botonera.click()
dlg = w.botonera
assert dlg.isVisible() and dlg.l_pag.isVisibleTo(dlg) and otra.paginas() == 2
dlg.tocar(0)
assert d.engine.playing_shots() == ["sirena"]
dlg.ir_pagina(1)
assert dlg.pads[0].isEnabled() and dlg.pads[8].property("vacio") == "true"
dlg.sumar([wav("nuevo.wav")])
assert len(otra.propios) == 11 and dlg.pagina == 1
son.set_bloqueado(True)
assert not dlg.isVisible() and not son.btn_botonera.isEnabled()

# desde el celular
from mezclon.remote import Remote
r = Remote(d)
assert r.status()["fx"][0][0] == "sirena"
d.engine.reset()
assert r.act("fx", "bocina")["ok"] and d.engine.playing_shots() == ["bocina"]
assert not r.act("fx", "../../x")["ok"]
print("OK test_botonera")
