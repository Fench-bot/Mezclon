"""Actualizaciones: lo que se pide desde un hilo corre en el de la interfaz (si no, Windows cierra el programa) y la
búsqueda automática no falla."""
import os
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _shim  # noqa: F401,E402

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from mezclon import net  # noqa: E402
from mezclon.qt import cfg_avanzado, cfg_base, ventana  # noqa: E402

principal = threading.get_ident()


def bombear(listo, seg=5.0):
    fin = time.time() + seg
    while not listo() and time.time() < fin:
        app.processEvents()
        time.sleep(0.01)


# 1. el primer en_ui de todos sale de un hilo
hilos = []
t = threading.Thread(target=lambda: cfg_base.en_ui(lambda: hilos.append(threading.get_ident())))
t.start()
t.join()
bombear(lambda: hilos)
assert hilos == [principal], "en_ui no corrió en el hilo de la interfaz"


# 2. la búsqueda automática llega hasta la ventana que pregunta, en el hilo de la interfaz
class Dj:
    playing = False

    def log(self, *_):
        pass


class V:
    dj = Dj()

    class fiesta:
        activo = False


preguntas = []
cfg_avanzado.find_updates = lambda: {"app": ("9.9.9", "", ""), "errors": []}
cfg_avanzado.describe_updates = lambda u: ["Mezclón 9.9.9"]
cfg_avanzado.can_self_install = lambda: True
cfg_avanzado.guardar = lambda *a, **k: None
cfg_avanzado.confirmar = lambda *a, **k: preguntas.append(threading.get_ident()) and False
ventana.load_config = lambda: {"auto_update": True}
net.get_mode = lambda: "normal"

ventana.Ventana.buscar_solo(V())
bombear(lambda: preguntas)
assert preguntas == [principal], preguntas


# 3. después de bajar la versión nueva, el programa llega a reiniciarse
class Barra:
    def __init__(self, *a):
        pass

    def set(self, *a):
        pass

    def fail(self, m):
        raise AssertionError(m)

    def exec(self):
        pass


reinicios = []
cfg_avanzado.Progreso = Barra
cfg_avanzado.confirmar = lambda *a, **k: True
cfg_avanzado.prepare_updates = lambda u, log, avance: "etapa"
cfg_avanzado.terminar = lambda v, stage: reinicios.append((stage, threading.get_ident()))
cfg_avanzado.buscar_actualizaciones(V(), True)
bombear(lambda: reinicios)
assert reinicios == [("etapa", principal)], reinicios
print("OK test_qt_actualizar")
