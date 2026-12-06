"""Modo portátil: si al lado del programa hay un archivo portable.txt, Mezclón guarda su configuración, sus minutos y sus
descargas en la carpeta «datos» del propio programa (por ejemplo, en un pendrive) y no deja nada en la compu donde se usa.

No importa nada del resto del paquete: lo usan libs, constants y config, que corren antes que todo lo demás.
"""
import os
import sys

MUSIC_NAME = "Música Mezclón"          # carpeta de música con una subcarpeta por género
SETS_NAME = "Sets Mezclón"             # grabaciones de las fiestas (modo portátil)
MARK = "portable.txt"


def app_dir():
    """Carpeta del programa: la del .exe, o la del código fuente (una arriba del paquete)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


APP_DIR = app_dir()
PORTABLE = os.path.isfile(os.path.join(APP_DIR, MARK))
DATA_DIR = os.path.join(APP_DIR, "datos") if PORTABLE else os.path.join(os.path.expanduser("~"), ".mezclon")


def library_default():
    """Dónde se espera la carpeta de música en modo portátil: al lado de la carpeta del programa."""
    return os.path.join(os.path.dirname(APP_DIR), MUSIC_NAME)


def sets_default():
    return os.path.join(os.path.dirname(APP_DIR), SETS_NAME)
