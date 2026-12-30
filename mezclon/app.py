"""Punto de entrada: arranca la interfaz o la autoprueba."""
import os
import sys
import time


def _crash_log():
    """Anota en «crash.log» (carpeta de datos) cualquier error que cierre el programa, incluidos los cierres bruscos."""
    import faulthandler
    import threading
    import traceback
    from .constants import DATA_DIR
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, "crash.log")
        if os.path.exists(path) and os.path.getsize(path) > 200000:
            os.remove(path)
        f = open(path, "a", buffering=1)
        f.write("\n--- %s ---\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
        faulthandler.enable(f, all_threads=True)

        def note(kind, et, ev, tb):
            f.write("%s: %s\n" % (kind, "".join(traceback.format_exception(et, ev, tb))))
        old = sys.excepthook
        sys.excepthook = lambda et, ev, tb: (note("error", et, ev, tb), old(et, ev, tb))
        oldt = threading.excepthook
        threading.excepthook = lambda a: (note("error en un hilo", a.exc_type, a.exc_value, a.exc_traceback), oldt(a))
    except Exception:
        pass


def _crear_app():
    """La aplicación Qt, con el nombre y el ícono que Windows muestra en la barra de tareas."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Nzzo.Mezclon")
        except Exception:
            pass
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication(sys.argv)


def _splash(app):
    """Cartelito mínimo mientras cargan las librerías, para que se vea que el programa arrancó. Si algo falla, se sigue sin él."""
    if os.environ.get("MEZCLON_NO_SPLASH"):
        return None
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel
        from . import i18n
        from .config import load_config
        i18n.set_lang(load_config()["lang"] or i18n.system_lang())
        r = QLabel()
        r.setTextFormat(Qt.RichText)
        r.setText("<div style='font-size:20pt; font-weight:bold; color:#19e6ff'>Mezclón</div>"
                  "<div style='font-size:10pt; color:#9aa3b2'>%s</div>" % i18n.tr("Cargando…"))
        r.setWindowFlags(Qt.SplashScreen | Qt.FramelessWindowHint)
        r.setAlignment(Qt.AlignCenter)
        r.setStyleSheet("background:#0b0d12; border:2px solid #19e6ff")
        r.resize(300, 90)
        r.move(app.primaryScreen().availableGeometry().center() - r.rect().center())
        r.show()
        app.processEvents()
        return r
    except Exception:
        return None


def main():
    _crash_log()
    if "--selftest" in sys.argv:
        from .selftest import selftest
        k = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[k + 1] if len(sys.argv) > k + 1 else None))
    from .qt import arranque
    seguro = arranque.preparar()                    # antes de crear la aplicación: puede forzar el dibujo por software
    splash = _splash(_crear_app())
    try:
        from .qt.ventana import run_qt              # acá se cargan numpy/scipy, lo más lento del arranque
    except Exception:
        if splash is not None:
            splash.close()
        raise
    sys.exit(run_qt(seguro, splash))
