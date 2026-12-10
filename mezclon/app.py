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


def main():
    _crash_log()
    if "--selftest" in sys.argv:
        from .selftest import selftest
        k = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[k + 1] if len(sys.argv) > k + 1 else None))
    from .gui import run_gui
    run_gui()
