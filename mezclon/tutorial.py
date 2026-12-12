"""Tutorial en pantalla: oscurece la ventana (sin taparla del todo), deja un hueco con borde en lo que hay que tocar y pone un mensaje al lado.

Cómo funciona: la ventana principal se rodea con cuatro paneles negros semitransparentes (arriba, abajo, izquierda y derecha del hueco) y un
marco fino alrededor del hueco. Como el hueco queda realmente libre, los clics llegan al botón de verdad: en los pasos «interactivos» el
tutorial avanza solo cuando se toca lo marcado. Siempre hay «Siguiente» y «Saltar», por si algo no se puede tocar en ese momento.

Es independiente del resto del programa: recibe la ventana raíz y una lista de pasos (dicts), así se puede probar sin abrir la interfaz completa.
Paso: {"target": widget | [widgets] | callable que los devuelve | None (cartel centrado), "title": str, "text": str,
       "click": bool (avanza al tocar el objetivo), "pre": callable que se llama antes de mostrar el paso}"""
try:
    import tkinter as tk
except ImportError:                                   # entornos sin Tk (pruebas): el módulo se puede importar igual
    tk = None

DIM_ALPHA = 0.62
PAD = 6


def _boxes(widgets):
    """Rectángulo (x0, y0, x1, y1) en pantalla que cubre a todos los widgets visibles, o None."""
    rs = []
    for w in widgets:
        try:
            if w is None or not w.winfo_exists() or not w.winfo_viewable():
                continue
            rs.append((w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height()))
        except Exception:
            continue
    if not rs:
        return None
    return (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))


class Tour:
    def __init__(self, root, steps, colors, labels, on_done=None):
        """colors: dict(bg, panel, txt, dim, acc). labels: dict(next, skip, done, of, tap) con los textos ya traducidos."""
        self.root, self.steps, self.c, self.L, self.on_done = root, list(steps), colors, labels, on_done
        self.i = -1
        self.active = False
        self.dims, self.ring, self.bub = [], [], None
        self._sid = 0
        self._cfg = None

    # ---- ventanas auxiliares -------------------------------------------------
    def _panel(self, color, alpha):
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.configure(bg=color)
        try:
            w.attributes("-alpha", alpha)
        except Exception:
            pass
        try:
            w.transient(self.root)
        except Exception:
            pass
        w.geometry("1x1+0+0")
        return w

    def _put(self, w, x0, y0, x1, y1):
        if x1 - x0 < 1 or y1 - y0 < 1:
            w.withdraw()
            return
        w.geometry("%dx%d+%d+%d" % (x1 - x0, y1 - y0, x0, y0))
        w.deiconify()
        w.lift()

    def _build(self):
        self.dims = [self._panel("#000000", DIM_ALPHA) for _ in range(4)]
        self.ring = [self._panel(self.c["acc"], 0.95) for _ in range(4)]
        b = tk.Toplevel(self.root)
        b.overrideredirect(True)
        b.configure(bg=self.c["acc"])
        try:
            b.transient(self.root)
        except Exception:
            pass
        inner = tk.Frame(b, bg=self.c["panel"], padx=14, pady=10)
        inner.pack(padx=2, pady=2)
        self.t_title = tk.Label(inner, text="", bg=self.c["panel"], fg=self.c["acc"], font=("TkDefaultFont", 12, "bold"), anchor="w", justify="left")
        self.t_title.pack(fill="x")
        self.t_text = tk.Label(inner, text="", bg=self.c["panel"], fg=self.c["txt"], wraplength=300, anchor="w", justify="left")
        self.t_text.pack(fill="x", pady=(4, 8))
        self.t_hint = tk.Label(inner, text="", bg=self.c["panel"], fg=self.c["acc"], anchor="w", font=("TkDefaultFont", 9, "bold"))
        self.t_hint.pack(fill="x")
        row = tk.Frame(inner, bg=self.c["panel"])
        row.pack(fill="x", pady=(6, 0))
        self.t_count = tk.Label(row, text="", bg=self.c["panel"], fg=self.c["dim"])
        self.t_count.pack(side="left")
        self.t_next = tk.Button(row, text="", command=self.next, bg=self.c["acc"], fg="#001014", relief="flat", padx=12, pady=3, cursor="hand2")
        self.t_next.pack(side="right")
        self.t_skip = tk.Label(row, text=self.L["skip"], bg=self.c["panel"], fg=self.c["dim"], cursor="hand2")
        self.t_skip.pack(side="right", padx=12)
        self.t_skip.bind("<Button-1>", lambda e: self.stop(False))
        self.bub = b
        for w in (b, self.t_next):
            w.bind("<Escape>", lambda e: self.stop(False))
        if self._cfg is None:                                              # no se desatiende: alcanza con que _on_conf mire si sigue activo
            self._cfg = self.root.bind("<Configure>", self._on_conf, "+")

    def _on_conf(self, ev):
        if self.active and ev.widget is self.root:
            self.root.after_idle(self._layout)

    # ---- recorrido -----------------------------------------------------------
    def start(self):
        if not self.steps or self.active:
            return
        self.active = True
        self._build()
        try:
            self.root.focus_force()
        except Exception:
            pass
        self.root.bind("<Escape>", lambda e: self.stop(False), "+")
        self.i = -1
        self.next()

    def next(self):
        if not self.active:
            return
        self.i += 1
        if self.i >= len(self.steps):
            self.stop(True)
            return
        st = self.steps[self.i]
        self._sid += 1
        pre = st.get("pre")
        if pre:
            try:
                pre()
            except Exception:
                pass
        self.root.update_idletasks()
        if st.get("target") is not None and _boxes(self._widgets(st)) is None:         # lo marcado no está visible: se pasa al siguiente paso
            self.root.after(0, self.next)
            return
        self._fill(st)
        self._layout()
        if st.get("click"):
            sid = self._sid
            for w in self._widgets(st):
                try:
                    w.bind("<ButtonRelease-1>", lambda e, sid=sid: self._clicked(sid), "+")
                except Exception:
                    pass

    def _clicked(self, sid):
        if self.active and sid == self._sid:
            self.root.after(250, lambda: self.next() if (self.active and sid == self._sid) else None)

    def _widgets(self, st):
        t = st.get("target")
        if callable(t):
            t = t()
        if t is None:
            return []
        return [w for w in (t if isinstance(t, (list, tuple)) else [t]) if w is not None]

    def _fill(self, st):
        n, last = len(self.steps), self.i == len(self.steps) - 1
        self.t_title.config(text=st.get("title", ""))
        self.t_text.config(text=st.get("text", ""))
        self.t_hint.config(text=self.L["tap"] if st.get("click") else "")
        self.t_count.config(text="%d %s %d" % (self.i + 1, self.L["of"], n))
        self.t_next.config(text=self.L["done"] if last else self.L["next"])
        if last:
            self.t_skip.pack_forget()
        else:
            self.t_skip.pack(side="right", padx=12)

    def _layout(self):
        if not self.active or not (0 <= self.i < len(self.steps)):
            return
        st = self.steps[self.i]
        r = self.root
        r.update_idletasks()
        rx0, ry0 = r.winfo_rootx(), r.winfo_rooty()
        rx1, ry1 = rx0 + r.winfo_width(), ry0 + r.winfo_height()
        box = _boxes(self._widgets(st))
        if box is None:                                                    # sin objetivo: todo oscuro y el cartel al centro
            self._put(self.dims[0], rx0, ry0, rx1, ry1)
            for w in self.dims[1:] + self.ring:
                w.withdraw()
            hole = None
        else:
            hx0, hy0 = max(rx0, box[0] - PAD), max(ry0, box[1] - PAD)
            hx1, hy1 = min(rx1, box[2] + PAD), min(ry1, box[3] + PAD)
            self._put(self.dims[0], rx0, ry0, rx1, hy0)                    # arriba
            self._put(self.dims[1], rx0, hy1, rx1, ry1)                    # abajo
            self._put(self.dims[2], rx0, hy0, hx0, hy1)                    # izquierda
            self._put(self.dims[3], hx1, hy0, rx1, hy1)                    # derecha
            t = 2
            self._put(self.ring[0], hx0 - t, hy0 - t, hx1 + t, hy0)
            self._put(self.ring[1], hx0 - t, hy1, hx1 + t, hy1 + t)
            self._put(self.ring[2], hx0 - t, hy0, hx0, hy1)
            self._put(self.ring[3], hx1, hy0, hx1 + t, hy1)
            hole = (hx0, hy0, hx1, hy1)
        b = self.bub
        b.update_idletasks()
        bw, bh = b.winfo_reqwidth(), b.winfo_reqheight()
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        if hole is None:
            x, y = (rx0 + rx1 - bw) // 2, (ry0 + ry1 - bh) // 2
        else:
            hx0, hy0, hx1, hy1 = hole
            cx = (hx0 + hx1) // 2
            x = cx - bw // 2
            if hy1 + 12 + bh <= min(ry1, sh):                              # debajo
                y = hy1 + 12
            elif hy0 - 12 - bh >= max(ry0, 0):                             # arriba
                y = hy0 - 12 - bh
            elif hx1 + 12 + bw <= min(rx1, sw):                            # a la derecha
                x, y = hx1 + 12, hy0
            elif hx0 - 12 - bw >= 0:                                       # a la izquierda
                x, y = hx0 - 12 - bw, hy0
            else:                                                          # el hueco es enorme: el cartel va adentro, abajo
                y = hy1 - bh - 16
        x = max(rx0 + 6, min(x, min(rx1, sw) - bw - 6))
        y = max(ry0 + 6, min(y, min(ry1, sh) - bh - 6))
        b.geometry("%dx%d+%d+%d" % (bw, bh, x, y))
        b.deiconify()
        b.lift()
        b.update_idletasks()

    def stop(self, finished):
        if not self.active:
            return
        self.active = False
        for w in self.dims + self.ring + ([self.bub] if self.bub else []):
            try:
                w.destroy()
            except Exception:
                pass
        self.dims, self.ring, self.bub = [], [], None
        if self.on_done:
            try:
                self.on_done(finished)
            except Exception:
                pass
