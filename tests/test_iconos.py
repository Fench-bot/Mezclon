"""Los íconos propios dibujan todos, con tamaño y colores pedidos; el borde de ventana no rompe fuera de Windows."""
import _shim  # noqa: F401
from mezclon import iconos, winframe

for name in iconos.ICONS:
    im = iconos.render(name, 18, "#e9ecf2", "#19e6ff")
    assert im.size == (18, 18), name
    assert im.getbbox() is not None, "ícono vacío: " + name              # algo se dibujó
assert iconos.strip("⚙ Configuración") == "Configuración"
assert iconos.strip("＋ Agregar música") == "Agregar música"
assert iconos.strip("Inicio") == "Inicio" and iconos.strip("¿Cómo?") == "¿Cómo?"
assert winframe._rgb("#19e6ff") == 0xffe619                               # COLORREF = 0x00BBGGRR
assert winframe.paint(None, True, "#000000", "#ffffff", "#19e6ff") in (False, True)
used = {"inicio", "buscar", "biblioteca", "sonando", "agregar", "config", "play", "pausa", "stop", "siguiente", "grabar", "vista", "candado",
        "abierto", "estrella", "volumen", "silencio", "invitados", "sinred", "señal", "ia", "numeros", "info", "atras", "adelante", "cuadricula",
        "lista", "ok", "cerrar", "pin", "botonera", "lapiz", "guardar", "actualizar"}
assert used <= set(iconos.ICONS), used - set(iconos.ICONS)
print("OK íconos (%d)" % len(iconos.ICONS))
