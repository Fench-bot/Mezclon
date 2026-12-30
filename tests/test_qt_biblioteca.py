"""Qt: Biblioteca (solo listas), Buscar y Agregar música. Sin internet: la búsqueda y los diálogos se reemplazan por stubs."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import _shim  # noqa: F401
import tempfile

from PySide6.QtWidgets import QApplication
from mezclon import biblioteca, compartir
from mezclon.core import DJ
from mezclon.listas import Listas
from mezclon.qt import dlg_agregar, pag_biblioteca
from mezclon.qt.estilo import colores, cargar_fuentes, qss
from mezclon.qt.ventana import Ventana

app = QApplication([])
cargar_fuentes()
app.setStyleSheet(qss(colores()))
d = DJ()
d.listas = Listas(os.path.join(tempfile.mkdtemp(), "l.json"))
V = ["bbbbbbbbbb%d" % i for i in range(4)]
for i, v in enumerate(V):
    d.bib.upsert(v, "Tema %d" % i)
d.listas.put("Fiesta", V[:3])
d.listas.put("Rock", V[3:])
w = Ventana(d)
w.show()
app.processEvents()
bib, bus = w.pag["biblioteca"], w.pag["buscar"]
assert type(bib).__name__ == "PaginaBiblioteca" and type(bus).__name__ == "PaginaBuscar"

# --- Biblioteca: lista, tabla y selección
w.ir("biblioteca")
assert bib.nombres.count() == 2
bib.mostrar_lista("Fiesta")
assert bib.actual == "Fiesta" and bib.tabla.rowCount() == 3 and "Fiesta" in bib.l_nom.text()
assert bib.tabla.item(1, 1).text() == "Tema 1"
# doble clic en un tema: reemplaza Sonando y arranca ahí
llamadas = []
d.play_list_from = lambda vids, start=None: llamadas.append((list(vids), start)) or len(vids)
bib._doble(2, 1)
assert llamadas == [(V[:3], V[2])], llamadas
assert w.paginas.currentWidget() is w.pag["sonando"]
w.ir("biblioteca")
bib.reproducir(None)                          # «Aleatorio IA»
assert llamadas[-1] == (V[:3], None)
# sacar un tema
bib.tabla.selectRow(0)
bib.sacar_temas()
assert d.listas.get("Fiesta") == V[1:3] and bib.tabla.rowCount() == 2
# fijar, duplicar, borrar
bib.fijar("Rock")
assert d.listas.info("Rock")["pin"]
bib.duplicar("Rock")
assert len(d.listas.names()) == 3
pag_biblioteca.QMessageBox.question = staticmethod(lambda *a, **k: pag_biblioteca.QMessageBox.Yes)
bib.borrar("Fiesta")
assert "Fiesta" not in d.listas.names() and bib.actual != "Fiesta"
# editar detalles
ed = pag_biblioteca.EditarLista(w, d, "Rock")
ed.e_nom.setText("Rock nacional")
ed.e_desc.setText("Para manejar")
ed.guardar()
assert ed.nuevo == "Rock nacional" and d.listas.info("Rock nacional")["desc"] == "Para manejar"
# compartir: el código vuelve a decodificarse
bib.compartir("Rock nacional")
cod = QApplication.clipboard().text()
assert compartir.es_codigo(cod) and compartir.decodificar(cod)["nombre"] == "Rock nacional"
# importar ese código crea una lista nueva (con otro nombre porque el original existe)
dl = dlg_agregar.DialogoCompartida(w, d, cod)
assert dl.ok.isEnabled()
dl.importar()
assert dl.nombre_creado == "Rock nacional (2)" and d.listas.get(dl.nombre_creado) == d.listas.get("Rock nacional")

# --- Buscar (stub sin internet)
biblioteca.search = lambda q, n=15: [{"id": "cccccccccc1", "title": "Resultado uno", "channel": "Canal", "dur": 200},
                                     {"id": "cccccccccc2", "title": "Resultado dos", "channel": "Canal", "dur": 250}]
biblioteca.thumb_png = lambda v, *a, **k: None
import mezclon.net as net
net.offline = lambda: False
bus.buscar_texto("algo")
import time
t0 = time.time()
while bus.tabla.rowCount() == 0 and time.time() - t0 < 5:
    app.processEvents()
    time.sleep(0.05)
assert bus.tabla.rowCount() == 2 and "2" in bus.msg.text()
bus.tabla.selectRow(1)
dlg_agregar.pedir_lista = lambda parent, dj, preg, preset=None: "Mis hallazgos"
bus.agregar(False)
assert d.listas.get("Mis hallazgos") == ["cccccccccc2"]
assert d.bib.items["cccccccccc2"]["title"] == "Resultado dos"

# --- Agregar link: siempre pregunta la lista y manda to_list
vistos = []
d.add_links = lambda texto, whole=None, to_list=None: vistos.append((texto, to_list)) or 1
r = dlg_agregar.agregar_link(w, "https://youtu.be/dQw4w9WgXcQ")
assert r == "Mis hallazgos" and vistos == [("https://youtu.be/dQw4w9WgXcQ", "Mis hallazgos")]
dlg_agregar.pedir_lista = lambda *a, **k: None
assert dlg_agregar.agregar_link(w, "https://youtu.be/dQw4w9WgXcQ") is None and len(vistos) == 1

# --- diálogo ask_list: nueva lista gana sobre la elegida
pl = dlg_agregar.PedirLista(w, d, "¿A cuál?", "Rock nacional")
assert pl.combo.currentText() == "Rock nacional"
pl.nuevo.setText("  Otra   cosa ")
pl.aceptar()
assert pl.resultado == "Otra cosa"
w.close()
print("OK qt biblioteca")
