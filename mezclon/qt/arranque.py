"""Arranque de la interfaz Qt con red de seguridad: si la vez anterior no llegó a abrir, se usa dibujo por software y se avisa."""
import os

from ..constants import DATA_DIR

MARCA = os.path.join(DATA_DIR, "qt_abriendo")
VARIABLES = {"QT_OPENGL": "software", "QT_QUICK_BACKEND": "software", "QSG_RHI_BACKEND": "software"}


def preparar(marca=MARCA, entorno=os.environ):
    """Antes de crear la aplicación. Devuelve True si hay que arrancar (y avisar) en modo seguro."""
    seguro = os.path.exists(marca) or entorno.get("MEZCLON_QT_SOFT") == "1"
    if seguro:
        entorno.update(VARIABLES)
    try:
        os.makedirs(os.path.dirname(marca), exist_ok=True)
        with open(marca, "w") as f:
            f.write("1")
    except OSError:
        pass
    return seguro


def abierta(marca=MARCA):
    """La ventana ya se ve: se borra la marca."""
    try:
        os.remove(marca)
    except OSError:
        pass
