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


def _splash():
    """Cartelito mínimo mientras cargan las librerías, para que se vea que el programa arrancó. Si algo falla, se sigue sin él."""
    if "--selftest" in sys.argv or os.environ.get("MEZCLON_NO_SPLASH"):
        return None
    try:
        import tkinter as tk
        r = tk.Tk()
        r.overrideredirect(True)
        r.configure(bg="#0b0d12", highlightbackground="#19e6ff", highlightthickness=2)
        w, h = 300, 90
        r.geometry("%dx%d+%d+%d" % (w, h, (r.winfo_screenwidth() - w) // 2, (r.winfo_screenheight() - h) // 2))
        tk.Label(r, text="Mezclón", bg="#0b0d12", fg="#19e6ff", font=("Segoe UI", 20, "bold")).pack(pady=(14, 0))
        tk.Label(r, text="Cargando…", bg="#0b0d12", fg="#9aa3b2", font=("Segoe UI", 10)).pack()
        r.update()
        return r
    except Exception:
        return None


def main():
    _crash_log()
    if "--selftest" in sys.argv:
        from .selftest import selftest
        k = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[k + 1] if len(sys.argv) > k + 1 else None))
    splash = _splash()
    try:
        from .gui import run_gui                         # acá se cargan numpy/scipy, lo más lento del arranque
    finally:
        if splash is not None:
            try:
                splash.destroy()
            except Exception:
                pass
    run_gui()
