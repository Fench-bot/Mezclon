"""Colores y tema claro/oscuro."""

BG, PANEL, TXT, DIM = "#101218", "#1a1d26", "#e9ecf2", "#6f7788"

SIDE_COLOR = ("#19e6ff", "#ff3bd4")

ACC, ACC2 = SIDE_COLOR           # los dos colores de Mezclón: cian y magenta

THEME = {"name": "dark"}

# Colores de la mesa (decks, mezclador, vúmetros). Se cambian en el lugar al elegir el tema.
_MESA_DARK = {"canvas": "#101218", "panel": "#1a1d26", "mixer": "#161922", "edge": "#2a2f3d", "off": "#20232d",
              "slot": "#3b4256", "knob": "#242836", "fader": "#d9dde8", "fader_edge": "#8a91a3", "txt": "#e9ecf2",
              "dim": "#6f7788", "on_txt": "#101218", "warn": "#ffd23b", "hot": "#ff7a3b", "side": ("#19e6ff", "#ff3bd4")}
_MESA_LIGHT = {"canvas": "#eef1f7", "panel": "#ffffff", "mixer": "#f6f8fc", "edge": "#c9d1e0", "off": "#e3e8f1",
               "slot": "#c4ccdb", "knob": "#e9edf5", "fader": "#ffffff", "fader_edge": "#98a2b8", "txt": "#1b2130",
               "dim": "#6b7385", "on_txt": "#ffffff", "warn": "#b7791f", "hot": "#d9480f", "side": ("#0891b2", "#c0148f")}
MESA = dict(_MESA_DARK)

_LIGHT_MAP = {"#19e6ff": "#0891b2", "#ff3bd4": "#c0148f", "#06222a": "#ffffff", "#6ff1ff": "#22b8d6",
              "#ff8a8a": "#c62828", "#101218": "#f3f5f9", "#1a1d26": "#ffffff", "#e9ecf2": "#1b2130",
              "#15485c": "#bfe6f2", "#9aa3b5": "#59627a", "#6f7788": "#6b7385"}


def set_theme(name):
    """Tema claro: los colores de Mezclón se oscurecen un poco para que se lean sobre fondo blanco. Se aplica al abrir."""
    global BG, PANEL, TXT, DIM, SIDE_COLOR, ACC, ACC2
    THEME["name"] = name
    if name == "light":
        BG, PANEL, TXT, DIM = "#f3f5f9", "#ffffff", "#1b2130", "#6b7385"
        SIDE_COLOR = (_LIGHT_MAP["#19e6ff"], _LIGHT_MAP["#ff3bd4"])
        ACC, ACC2 = SIDE_COLOR
    MESA.clear()
    MESA.update(_MESA_LIGHT if name == "light" else _MESA_DARK)


def T(c):
    """Color de la interfaz según el tema (en oscuro no cambia nada). Blanco y negro puros no se tocan (QR)."""
    if THEME["name"] != "light" or c in ("#ffffff", "#000000"):
        return c
    c = c.lower()
    if c in _LIGHT_MAP:
        return _LIGHT_MAP[c]
    import colorsys
    r, g, b = (int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, 1.0 - l, s)
    return "#%02x%02x%02x" % (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


def blend(c1, c2, t):
    """Mezcla dos colores #rrggbb: t=0 da c1, t=1 da c2."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


class _G:
    """Dibuja en coordenadas lógicas (900x300) escaladas al tamaño real del canvas: la mesa se adapta a cualquier pantalla."""

    def __init__(self, cv):
        self.cv, self.s, self.ox, self.oy = cv, 1.0, 0.0, 0.0
        self.tag = None                       # etiqueta que se le pone a todo lo que se dibuje (capa fija / capa que cambia)
        self.tc, self.used = {}, set()        # textos que se reutilizan entre cuadros: crear texto es lo más caro de Tk

    def reset_texts(self):
        self.tc.clear()

    def begin(self):
        self.used = set()

    def end(self):
        for k, (i, _sig) in self.tc.items():
            if k not in self.used and self.cv.itemcget(i, "state") != "hidden":
                self.cv.itemconfigure(i, state="hidden")
        self.cv.tag_raise("txt")

    def ctext(self, key, *c, **kw):
        """Texto persistente: se crea una vez y después solo se toca si cambió algo."""
        self.used.add(key)
        coords, opts = self._c(c), self._kw(kw, True)
        sig = (tuple(round(v, 1) for v in coords), tuple(sorted((k, str(v)) for k, v in opts.items())))
        ent = self.tc.get(key)
        if ent is None:
            opts["tags"] = ("txt",)
            self.tc[key] = (self.cv.create_text(*coords, **opts), sig)
        elif ent[1] != sig:
            self.cv.coords(ent[0], *coords)
            self.cv.itemconfigure(ent[0], state="normal", **opts)
            self.tc[key] = (ent[0], sig)
        elif self.cv.itemcget(ent[0], "state") == "hidden":
            self.cv.itemconfigure(ent[0], state="normal")

    def fit(self, w, h):
        self.s = max(0.3, min(w / 900.0, h / 300.0))
        self.ox, self.oy = (w - 900 * self.s) / 2, (h - 300 * self.s) / 2

    def _c(self, c):
        return [(self.ox if i % 2 == 0 else self.oy) + v * self.s for i, v in enumerate(c)]

    def _kw(self, kw, text=False):
        kw = dict(kw)
        if self.tag:
            kw["tags"] = (self.tag,)
        if "width" in kw:
            kw["width"] = max(1, int(round(kw["width"] * self.s)))
        f = kw.get("font", ("TkDefaultFont", 9) if text else None)
        if f:
            kw["font"] = (f[0], max(6, int(round(f[1] * self.s)))) + tuple(f[2:])
        return kw

    def create_rectangle(self, *c, **kw):
        return self.cv.create_rectangle(*self._c(c), **self._kw(kw))

    def create_oval(self, *c, **kw):
        return self.cv.create_oval(*self._c(c), **self._kw(kw))

    def create_line(self, *c, **kw):
        return self.cv.create_line(*self._c(c), **self._kw(kw))

    def create_text(self, *c, **kw):
        return self.cv.create_text(*self._c(c), **self._kw(kw, True))
