"""Qt: en una ventana baja (notebook 1366x768 al 125 %) nada se aplasta ni se corta."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import _shim  # noqa: F401

from PySide6.QtWidgets import QApplication
from mezclon.core import DJ
from mezclon.qt.estilo import colores, cargar_fuentes, qss
from mezclon.qt.ventana import Ventana

app = QApplication([])
cargar_fuentes()
app.setStyleSheet(qss(colores()))
w = Ventana(DJ())
w.show()
son, bib = w.pag["sonando"], w.pag["biblioteca"]
for ancho, alto, baja in ((1093, 560, True), (1280, 800, False)):
    w.setMinimumSize(900, 540)
    w.resize(ancho, alto)
    for k in ("sonando", "biblioteca", "invitados"):
        w.ir(k)
        app.processEvents()
    assert w.caja_listas.isVisibleTo(w) == (not baja)
    w.ir("sonando")
    app.processEvents()
    assert (son.mesa.height() <= 120) == baja, son.mesa.height()
    w.ir("biblioteca")
    app.processEvents()
    assert bib.b_guardar.isVisibleTo(bib) == (not baja) and bib.a_guardar.isVisible() == baja
    print("  ok", ancho, alto)
print("TODO BIEN")
os._exit(0)
