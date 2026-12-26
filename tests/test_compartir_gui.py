"""Pegar un código de lista en el buscador abre la importación y la lista queda en Biblioteca (se omite sin pantalla)."""
try:
    import tkinter as tk
    tk.Tk().destroy()
except Exception:
    print("OMITIDA test_compartir_gui (no hay pantalla)")
    raise SystemExit(0)
import json, os, tempfile
home = tempfile.mkdtemp()
os.environ["HOME"] = home
os.environ["USERPROFILE"] = home
os.makedirs(os.path.join(home, ".mezclon"))
json.dump({"setup_done": True, "seen_version": "9.9.9", "lang": "es"}, open(os.path.join(home, ".mezclon", "config.json"), "w"))
import _shim  # noqa: F401,E402
from _util import new_dj  # noqa: E402
from mezclon import compartir, core, engine, gui  # noqa: E402


class FakeOut:
    def __init__(self, e):
        pass

    def start(self):
        pass

    def stop(self):
        pass


engine.Output = core.Output = FakeOut
D = new_dj(1)
gui.DJ = lambda: D
code = compartir.codificar("Previa 2027", "de prueba", [("dQw4w9WgXcQ", "Tema uno"), ("abcdefghijk", "Tema dos")])
orig = tk.Tk.mainloop
res = {}


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def ml(self, n=0):
    def go():
        try:
            ent = min((w for w in walk(self) if w.winfo_class() == "Entry"), key=lambda w: w.winfo_rooty())
            ent.focus_force()
            self.update()
            ent.insert(0, code)
            ent.event_generate("<Return>")
            self.update()
            top = next(w for w in walk(self) if w.winfo_class() == "Toplevel" and w.title() == "Lista compartida")
            btn = next(w for w in walk(top) if w.winfo_class() == "TButton" and "Importar" in str(w.cget("text")))
            assert str(btn.cget("state")) == "normal", "el código válido debe habilitar Importar"
            btn.invoke()
            self.update()
            res["listas"] = dict(D.listas.items)
            res["desc"] = D.listas.info("Previa 2027")["desc"]
        finally:
            self.quit()
    self.after(1500, go)
    orig(self, n)


tk.Tk.mainloop = ml
gui.run_gui()
assert res["listas"].get("Previa 2027") == ["dQw4w9WgXcQ", "abcdefghijk"], res
assert res["desc"] == "de prueba"
print("OK importar lista compartida")
