"""Interfaz Qt: arranca con el DJ real, muestra las listas en Inicio y la barra de reproducción responde."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import _shim  # noqa: F401
from _util import FakeOutput  # noqa: F401
import tempfile

from PySide6.QtWidgets import QApplication
from mezclon.core import DJ
from mezclon.listas import Listas
from mezclon.qt.estilo import colores, cargar_fuentes, qss
from mezclon.qt.ventana import Ventana
from mezclon.qt.widgets import Card, FilaLista

app = QApplication([])
cargar_fuentes()
app.setStyleSheet(qss(colores()))
d = DJ()
d.listas = Listas(os.path.join(tempfile.mkdtemp(), "l.json"))
d.listas.put("Fiesta", ["aaaaaaaaaa1", "aaaaaaaaaa2"])
d.listas.put("Rock", ["aaaaaaaaaa3"])
d.listas.touch("Rock")
w = Ventana(d)
w.show()
app.processEvents()
cards = w.findChildren(Card)
assert len(cards) == 3, len(cards)          # Rock (reciente) + Fiesta y Rock (Tus listas)
assert len(w.findChildren(FilaLista)) == 2
assert "Nada" in w.t_now.text()
w.ir("buscar")
assert w.paginas.currentWidget() is w.pag["buscar"]
w.ir("inicio")
d.listas.put("Cumbia", ["aaaaaaaaaa4"])     # una lista nueva aparece sola
w.tic()
assert len(w.findChildren(Card)) >= 4
w.close()
print("OK qt inicio")
