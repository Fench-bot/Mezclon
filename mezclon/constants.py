"""Constantes y carpetas de datos."""
import os

APP_NAME = "Mezclón"

SR = 44100            # frecuencia de reproducción

ASR = 22050           # frecuencia de análisis

HOP = 256

NFFT = 1024

FPS = ASR / HOP

DATA_DIR = os.path.join(os.path.expanduser("~"), ".mezclon")

_OLD_DIR = os.path.join(os.path.expanduser("~"), ".dj_inteligente")


if os.path.isdir(_OLD_DIR) and not os.path.exists(DATA_DIR):     # venías de "DJ Inteligente": se conservan tu config y descargas
    try:
        os.rename(_OLD_DIR, DATA_DIR)
    except OSError:
        pass

CACHE = os.path.join(DATA_DIR, "cache")
