import os
import tempfile
import time

from _audio import make_set
from _shim import dj


class FakeOutput:
    """Salida de audio falsa: las pruebas no necesitan placa de sonido."""
    def __init__(self, engine):
        pass

    def start(self):
        pass

    def stop(self):
        pass


def new_dj(n=4):
    dj.Output = FakeOutput
    d = dj.DJ()
    d.add_files(make_set(tempfile.mkdtemp(), n))
    t = time.time()
    while any(e.status in ("en cola", "analizando") for e in d.entries) and time.time() - t < 90:
        time.sleep(0.3)
    return d
