"""La ventana principal abre sin errores, navega a Biblioteca > Listas y vuelve (se omite sin pantalla)."""
try:
    import tkinter as tk
    tk.Tk().destroy()
except Exception:
    print("OMITIDA test_arranque_gui (no hay pantalla)")
    raise SystemExit(0)
import json, os, sys, tempfile
home = tempfile.mkdtemp()
os.environ["HOME"] = home
os.environ["USERPROFILE"] = home
os.environ["MEZCLON_NO_SPLASH"] = "1"
os.makedirs(os.path.join(home, ".mezclon"))
json.dump({"setup_done": True, "seen_version": "9.9.9", "lang": "es"}, open(os.path.join(home, ".mezclon", "config.json"), "w"))
import _shim  # noqa: F401,E402
from mezclon import core, engine  # noqa: E402


class FakeOut:
    def __init__(self, e):
        pass

    def start(self):
        pass

    def stop(self):
        pass


engine.Output = core.Output = FakeOut
from mezclon.gui import run_gui  # noqa: E402

seen = {}
orig = tk.Tk.mainloop


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def ml(self, n=0):
    def go():
        try:
            for w in walk(self):
                if w.winfo_class() == "Label" and "Biblioteca" in str(w.cget("text")) and "Tu" not in str(w.cget("text")):
                    w.event_generate("<Button-1>")
                    break
            self.update()
            nbs = [w for w in walk(self) if w.winfo_class() == "TNotebook"]
            seen["tabs"] = [nbs[0].tab(i, "text") for i in range(nbs[0].index("end"))] if nbs else []
            seen["labels"] = [str(w.cget("text")) for w in walk(self) if w.winfo_class() == "Label"]
        finally:
            self.quit()
    self.after(1200, go)
    orig(self, n)


tk.Tk.mainloop = ml
run_gui()
assert seen["tabs"] == ["Listas", "Canciones", "Buscar en YouTube"], seen["tabs"]
assert not any("Listas" == t.strip(" 🎵") for t in seen["labels"] if t.startswith(("🎵", "="))), "Listas ya no va en el menú"
assert any("Agregar música" in t for t in seen["labels"])
print("OK arranque de la ventana")
