"""Arrastrar un tema en la lista de la ventana cambia su lugar y lo anota en la fila (se omite sin pantalla)."""
try:
    import tkinter as tk
    tk.Tk().destroy()
except Exception:
    print("OMITIDA test_arrastrar_gui (no hay pantalla)")
    raise SystemExit(0)
import json, os, tempfile
home = tempfile.mkdtemp()
os.environ["HOME"] = home
os.environ["USERPROFILE"] = home
os.makedirs(os.path.join(home, ".mezclon"))
json.dump({"setup_done": True, "seen_version": "9.9.9", "lang": "es"}, open(os.path.join(home, ".mezclon", "config.json"), "w"))
import _shim  # noqa: F401,E402
from _util import new_dj  # noqa: E402
from mezclon import core, engine, gui  # noqa: E402


class FakeOut:
    def __init__(self, e):
        pass

    def start(self):
        pass

    def stop(self):
        pass


engine.Output = core.Output = FakeOut
D = new_dj(4)
gui.DJ = lambda: D
titles = [e.title for e in D.entries]
orig = tk.Tk.mainloop
res = {}


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def ml(self, n=0):
    def go():
        try:
            for w in walk(self):
                if w.winfo_class() == "Label" and w.cget("text").strip() == "Sonando":
                    w.event_generate("<Button-1>")
            self.update()
            tree = next(w for w in walk(self) if w.winfo_class() == "Treeview" and "t" in w.cget("columns"))
            self.update()
            kids = tree.get_children("")
            assert len(kids) == 4, kids
            b0, b3 = tree.bbox(kids[3]), tree.bbox(kids[1])
            x = b0[0] + 20
            tree.event_generate("<ButtonPress-1>", x=x, y=b0[1] + 5)
            for yy in range(b0[1], b3[1] - 4, -4):
                tree.event_generate("<B1-Motion>", x=x, y=yy)
            tree.event_generate("<ButtonRelease-1>", x=x, y=b3[1] + 2)
            self.update()
            res["order"] = [e.title for e in D.entries]
        finally:
            self.quit()
    self.after(1500, go)
    orig(self, n)


tk.Tk.mainloop = ml
gui.run_gui()
exp = [titles[0], titles[3], titles[1], titles[2]]
assert res["order"] == exp, (res["order"], exp)
assert D.queue and D.queue[0].title == titles[3]
print("OK arrastrar en la lista")
