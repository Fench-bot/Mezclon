"""Íconos propios de Mezclón, dibujados en código (sin emojis ni archivos de imagen).

Cada ícono vive en una rejilla de 24x24 con trazo fino de puntas redondas y un detalle del color de acento: la firma de Mezclón.
Primitivas: ("l", puntos) línea · ("p", puntos) polígono · ("c", x, y, r) círculo · ("a", x, y, r, ang0, ang1) arco;
con una F delante ("Fp", "Fc") van rellenos: los círculos con el acento, los polígonos con el color del ícono.
"""
import math

ICONS = {
 "inicio":   [("l",[(3,11),(12,3),(21,11)]),("l",[(5,10),(5,21),(10,21),(10,15),(14,15),(14,21),(19,21),(19,10)]),("Fc",12,9,1.6)],
 "buscar":   [("c",10.5,10.5,6.5),("l",[(15.5,15.5),(21,21)]),("Fc",10.5,10.5,1.6)],
 "biblioteca":[("l",[(4,4),(4,20)]),("l",[(9,4),(9,20)]),("l",[(14.5,6),(19.5,19)]),("Fc",4,4,1.6)],
 "sonando":  [("a",12,13,8,180,360),("l",[(4,13),(4,18)]),("l",[(20,13),(20,18)]),("p",[(4,15),(8,15),(8,21),(4,21)]),("p",[(16,15),(20,15),(20,21),(16,21)]),("Fc",12,8.5,1.6)],
 "agregar":  [("l",[(12,5),(12,19)]),("l",[(5,12),(19,12)])],
 "config":   [("l",[(4,7),(13,7)]),("l",[(17,7),(20,7)]),("l",[(4,17),(7,17)]),("l",[(11,17),(20,17)]),("c",15,7,2),("Fc",9,17,2)],
 "play":     [("Fp",[(7,4.5),(19.5,12),(7,19.5)])],
 "pausa":    [("Fp",[(6.5,5),(10,5),(10,19),(6.5,19)]),("Fp",[(14,5),(17.5,5),(17.5,19),(14,19)])],
 "stop":     [("Fp",[(6,6),(18,6),(18,18),(6,18)])],
 "siguiente":[("Fp",[(5,5),(15,12),(5,19)]),("l",[(19,5),(19,19)])],
 "anterior": [("Fp",[(19,5),(9,12),(19,19)]),("l",[(5,5),(5,19)])],
 "grabar":   [("c",12,12,8),("Fc",12,12,3.6)],
 "fiesta":   [("l",[(12,3),(12,9)]),("l",[(5.5,6),(9,10)]),("l",[(18.5,6),(15,10)]),("p",[(6,12),(18,12),(16,21),(8,21)])],
 "vista":    [("a",12,13,8,180,360),("p",[(4,15),(8,15),(8,21),(4,21)]),("p",[(16,15),(20,15),(20,21),(16,21)]),("l",[(4,13),(4,15)]),("l",[(20,13),(20,15)])],
 "pin":      [("l",[(9,3),(15,3)]),("l",[(10,3),(10,10),(7,14),(17,14),(14,10),(14,3)]),("l",[(12,14),(12,21)])],
 "estrella": [("p",[(12,3.5),(14.7,9.2),(21,10),(16.4,14.3),(17.6,20.5),(12,17.5),(6.4,20.5),(7.6,14.3),(3,10),(9.3,9.2)])],
 "volumen":  [("p",[(4,9),(8,9),(13,5),(13,19),(8,15),(4,15)]),("a",13,12,4,-50,50),("a",13,12,8,-50,50)],
 "silencio": [("p",[(4,9),(8,9),(13,5),(13,19),(8,15),(4,15)]),("l",[(17,9),(21,15)]),("l",[(21,9),(17,15)])],
 "invitados":[("c",9,9,3.5),("a",9,20,6.5,180,360),("c",17,10,2.6),("a",17,20,4.5,200,340)],
 "candado":  [("p",[(5,11),(19,11),(19,21),(5,21)]),("a",12,11,4.5,180,360),("Fc",12,16,1.6)],
 "abierto":  [("p",[(5,11),(19,11),(19,21),(5,21)]),("l",[(7.5,11),(7.5,7)]),("a",12,7,4.5,180,360),("Fc",12,16,1.6)],
 "sinred":   [("l",[(4,9),(20,9)]),("l",[(7,13),(17,13)]),("l",[(10,17),(14,17)]),("l",[(4,4),(20,20)])],
 "lapiz":    [("l",[(4,20),(5,15),(16,4),(20,8),(9,19),(4,20)]),("l",[(14,6),(18,10)])],
 "ojo":      [("a",12,13,9,200,340),("a",12,11,9,20,160),("Fc",12,12,3)],
 "guardar":  [("p",[(5,4),(17,4),(20,7),(20,20),(5,20)]),("l",[(8,4),(8,9),(15,9),(15,4)]),("Fc",12.5,15,2)],
 "numeros":  [("l",[(5,20),(5,12)]),("l",[(10,20),(10,6)]),("l",[(15,20),(15,10)]),("l",[(20,20),(20,4)])],
 "señal":    [("l",[(5,19),(5,16)]),("l",[(10,19),(10,12)]),("l",[(15,19),(15,8)]),("l",[(20,19),(20,4)])],
 "ia":       [("c",12,12,3),("l",[(12,3),(12,9)]),("l",[(12,15),(12,21)]),("l",[(3,12),(9,12)]),("l",[(15,12),(21,12)]),("Fc",12,12,1.4)],
 "cuadricula":[("p",[(4,4),(10.5,4),(10.5,10.5),(4,10.5)]),("p",[(13.5,4),(20,4),(20,10.5),(13.5,10.5)]),("p",[(4,13.5),(10.5,13.5),(10.5,20),(4,20)]),("p",[(13.5,13.5),(20,13.5),(20,20),(13.5,20)])],
 "lista":    [("l",[(9,6),(20,6)]),("l",[(9,12),(20,12)]),("l",[(9,18),(20,18)]),("Fc",4.5,6,1.4),("Fc",4.5,12,1.4),("Fc",4.5,18,1.4)],
 "ok":       [("l",[(4,12.5),(9.5,18),(20,6.5)])],
 "cerrar":   [("l",[(6,6),(18,18)]),("l",[(18,6),(6,18)])],
 "aviso":    [("p",[(12,3.5),(21.5,20),(2.5,20)]),("l",[(12,10),(12,14.5)]),("Fc",12,17.3,1.1)],
 "actualizar":[("a",12,12,8,30,330),("l",[(17,2.5),(18.5,7.5),(13.5,8.5)])],
 "nube":     [("a",8.5,15,4,90,270),("a",13,10,5,170,360),("a",17,14.5,4,-90,90),("l",[(8.5,19),(17,19)]),("l",[(8.5,11),(11,11)])],
 "orden":    [("l",[(8,5),(8,19)]),("l",[(5,16),(8,19),(11,16)]),("l",[(16,19),(16,5)]),("l",[(13,8),(16,5),(19,8)])],
 "menu":     [("l",[(4,7),(20,7)]),("l",[(4,12),(20,12)]),("l",[(4,17),(20,17)])],
 "atras":    [("l",[(15,5),(8,12),(15,19)])],
 "adelante": [("l",[(9,5),(16,12),(9,19)])],
 "nota":     [("l",[(9,17),(9,5),(19,3),(19,15)]),("c",6.5,17.5,2.5),("Fc",16.5,15.5,2.5)],
 "info":     [("c",12,12,9),("l",[(12,11),(12,17)]),("Fc",12,7.6,1.2)],
 "mano":     [("l",[(8,12),(8,5),(11,5),(11,11)]),("l",[(11,8),(14,8),(14,12)]),("l",[(14,10),(17,10),(17,17),(12,21),(9,21),(5,15),(8,12)])],
}


_cache = {}
SS = 8      # sobremuestreo: se dibuja 8 veces más grande y se achica, para que los bordes salgan suaves


def _arc(cx, cy, r, a0, a1, n=28):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def render(name, px, fg, accent):
    """Imagen RGBA de un ícono de `px` píxeles; fg y accent son colores '#rrggbb'."""
    from PIL import Image, ImageDraw
    big = px * SS
    k = big / 24.0
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w = max(2, int(round(1.8 * k)))

    def line(pts, closed=False):
        pts = [(x * k, y * k) for x, y in pts] + ([(pts[0][0] * k, pts[0][1] * k)] if closed else [])
        d.line(pts, fill=fg, width=w, joint="curve")
        for x, y in (pts[0], pts[-1]) if not closed else pts:
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=fg)
    for pr in ICONS[name]:
        kind, args = pr[0], pr[1:]
        fill = kind.startswith("F")
        kind = kind.lstrip("F")
        if kind == "l":
            line(args[0])
        elif kind == "p":
            if fill:
                d.polygon([(x * k, y * k) for x, y in args[0]], fill=fg)
            line(args[0], closed=True)
        elif kind == "c":
            x, y, r = args
            if fill:
                d.ellipse(((x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k), fill=accent)
            else:
                d.ellipse(((x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k), outline=fg, width=w)
        elif kind == "a":
            line(_arc(*args))
    return im.resize((px, px), Image.LANCZOS)


def photo(name, px, fg, accent):
    """PhotoImage de Tk, guardada para que no se la lleve el recolector de basura."""
    key = (name, px, fg, accent)
    if key not in _cache:
        from PIL import ImageTk
        _cache[key] = ImageTk.PhotoImage(render(name, px, fg, accent))
    return _cache[key]


def strip(text):
    """El texto sin el emoji o símbolo del principio: '⚙ Configuración' -> 'Configuración'."""
    t = text.lstrip()
    if t and ord(t[0]) > 0x2000 and not t[0].isalnum():
        t = t[1:].lstrip()
    return t
