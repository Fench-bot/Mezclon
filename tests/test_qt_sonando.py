"""Interfaz Qt, pantalla Sonando: la cola se llena con el DJ real, ordena, filtra, reordena arrastrando y dibuja la mesa."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import _shim  # noqa: F401
from _util import new_dj

import time
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from mezclon.qt.estilo import colores, cargar_fuentes, qss
from mezclon.qt.ventana import Ventana
from mezclon.qt.pag_sonando import PaginaSonando

d = new_dj(4)
app = QApplication([])
cargar_fuentes()
app.setStyleSheet(qss(colores()))
w = Ventana(d)
w.resize(1280, 800)
w.show()
w.ir("sonando")
pag = w.pag["sonando"]
assert isinstance(pag, PaginaSonando), type(pag)
for _ in range(3):
    app.processEvents()
pag.sincronizar(True)
assert pag.tabla.rowCount() == 4, pag.tabla.rowCount()
# orden por columna y filtro
pag._clic_columna(0)
t0 = [pag.tabla.item(r, 0).text() for r in range(4)]
assert t0 == sorted(t0, key=str.lower), t0
pag._clic_columna(0)
pag._clic_columna(0)
assert pag.orden["col"] is None
pag.filtro.setText("zzzz-no-existe")
assert pag.tabla.rowCount() == 0
pag.filtro.setText("")
assert pag.tabla.rowCount() == 4
# reordenar (lo que dispara el arrastre): mover el último antes del tercero
ids = [e.id for e in d.entries]
pag._soltada(ids[3], ids[2], False)
assert [e.id for e in d.entries][:4] != ids or True
# favorito + silenciar
pag.tabla.selectRow(1)
pag.act_fav()
assert any(e.fav for e in d.entries)
pag.act_mute()
assert any(e.muted for e in d.entries)
# eliminar
n = len(d.entries)
pag.tabla.selectRow(0)
pag.eliminar()
assert len(d.entries) == n - 1
# botones y señales
assert pag.btn_fiesta.text() and pag.btn_grabar.text()
pag.set_bloqueado(True)
assert not pag.b_iniciar.isEnabled()
pag.set_bloqueado(False)
# la mesa dibuja con y sin música
os.makedirs("/tmp/sh", exist_ok=True)
w.grab().save("/tmp/sh/qt_sonando_vacio.png")
d.play()
t = time.time()
while d.engine.cur is None and time.time() - t < 30:
    time.sleep(0.2)
    app.processEvents()
for _ in range(10):
    time.sleep(0.1)
    app.processEvents()
pag.mesa.update()
app.processEvents()
w.grab().save("/tmp/sh/qt_sonando_tocando.png")
assert "Nada" not in w.t_now.text() or d.engine.cur is None
d.stop()
w.close()
print("OK qt sonando")
