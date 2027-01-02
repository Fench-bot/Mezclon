"""Al terminar de actualizar, el programa tiene que cerrarse de verdad (si no, no se copia nada y queda en «reiniciando»).
Se usa la ventana y la barra de progreso reales: solo se reemplazan la descarga y el lanzador."""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _shim  # noqa: F401,E402

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from mezclon.core import DJ  # noqa: E402
from mezclon.qt import cfg_avanzado  # noqa: E402
from mezclon.qt.ventana import Ventana  # noqa: E402

lanzados = []
cfg_avanzado.find_updates = lambda: {"app": ("9.9.9", "", ""), "libs": [], "errors": []}
cfg_avanzado.describe_updates = lambda u: ["Mezclón 9.9.9"]
cfg_avanzado.can_self_install = lambda: True
cfg_avanzado.guardar = lambda *a, **k: None
cfg_avanzado.confirmar = lambda *a, **k: True
cfg_avanzado.prepare_updates = lambda u, log, avance: ("archivos", "trabajo")
cfg_avanzado.restart_program = lanzados.append

w = Ventana(DJ())
w.show()
colgado = []


def rendirse():
    colgado.append(True)
    os._exit(1)


vigia = QTimer()
vigia.setSingleShot(True)
vigia.timeout.connect(lambda: (print("FALLA: el programa quedó abierto", flush=True), rendirse()))
vigia.start(8000)
QTimer.singleShot(100, lambda: cfg_avanzado.buscar_actualizaciones(w, True))
assert app.exec() == 0 and lanzados == [("archivos", "trabajo")] and not colgado, lanzados
print("OK test_qt_reinicio")
