"""Tutorial en pantalla: pasos, saltos de lo que no se ve, avance al tocar lo marcado y cierre limpio. Necesita pantalla (si no hay, se omite)."""
try:
    import tkinter as tk
    r = tk.Tk()
except Exception:
    print("OMITIDA test_tutorial (no hay pantalla)")
    raise SystemExit(0)
import _shim  # noqa: F401,E402
from mezclon import tutorial  # noqa: E402

r.geometry("800x500+0+0")
a, b = tk.Button(r, text="a"), tk.Button(r, text="b")
a.pack(pady=20)
b.pack(pady=20)
hidden = tk.Button(r, text="no se ve")                    # nunca se muestra
r.update()
C = dict(bg="#000", panel="#222", txt="#fff", dim="#888", acc="#0ff")
L = dict(next="Sig", skip="Saltar", done="Fin", of="de", tap="Tocá")
log = []
steps = [dict(target=None, title="uno", text="x"),
         dict(target=hidden, title="oculto", text="x"),                  # se salta solo
         dict(target=[a, b], title="dos", text="x"),
         dict(target=lambda: [], title="vacío", text="x"),               # se salta solo
         dict(target=b, click=True, title="tres", text="x"),
         dict(target=None, title="fin", text="x")]
t = tutorial.Tour(r, steps, C, L, on_done=lambda fin: log.append(fin))
t.start()
r.update()
assert t.active and t.t_title.cget("text") == "uno" and t.t_count.cget("text") == "1 de 6"
assert len(t.dims) == 4 and len(t.ring) == 4
t.next(); r.update(); r.update()
assert t.t_title.cget("text") == "dos", t.t_title.cget("text")                # saltó el oculto
box = tutorial._boxes([a, b])
assert box[0] <= a.winfo_rootx() and box[3] >= b.winfo_rooty() + b.winfo_height()
bx, by = t.bub.winfo_rootx(), t.bub.winfo_rooty()
assert 0 <= bx <= 800 and 0 <= by <= 500                                      # el cartel quedó dentro de la ventana
t.next(); r.update(); r.update()
assert t.t_title.cget("text") == "tres" and t.t_hint.cget("text") == "Tocá"   # saltó el vacío; paso interactivo
b.event_generate("<ButtonRelease-1>")                                         # tocar lo marcado avanza solo
for _ in range(10):
    r.update()
    r.after(60)
import time  # noqa: E402
time.sleep(0.4)
r.update()
assert t.t_title.cget("text") == "fin" and t.t_next.cget("text") == "Fin", t.t_title.cget("text")
t.next()
r.update()
assert not t.active and log == [True] and t.dims == []
# saltar a mitad: avisa que no terminó y no deja ventanas sueltas
t2 = tutorial.Tour(r, steps, C, L, on_done=lambda fin: log.append(fin))
t2.start(); r.update()
t2.stop(False)
assert log == [True, False] and not t2.active
assert [w for w in r.winfo_children() if isinstance(w, tk.Toplevel)] == []
# un tutorial sin pasos no hace nada
t3 = tutorial.Tour(r, [], C, L)
t3.start()
assert not t3.active
print("OK test_tutorial")
