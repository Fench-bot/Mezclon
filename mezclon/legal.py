"""Autoría y licencia: aviso visible, chequeo del archivo LICENSE y verificación de la copia oficial."""
from .i18n import tr
import hashlib
import os
import sys


AUTHOR = "Nzzo"
LICENSE_NAME = "PolyForm Noncommercial 1.0.0"
NOTICE = "Required Notice: Copyright (c) 2026 Nzzo (https://github.com/Fench-bot/mezclon)"
# Huella del texto de LICENSE (con saltos de línea normalizados). Si el archivo se edita, «Acerca de» lo avisa.
LICENSE_SHA256 = "66ddaf30585c4895b14c59d27959c088c07663d7bc10f4970ee93db5551a3663"
EXE_NAME = "Mezclon.exe"


def sha256_file(path, normalize=False):
    """SHA-256 de un archivo. Con normalize=True los saltos de línea de Windows cuentan como los de Linux."""
    if normalize:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def license_status():
    """('ok' | 'falta' | 'modificada', ruta). La licencia tiene que viajar junto al programa."""
    for d in (_base_dir(), os.path.join(_base_dir(), "_internal")):
        p = os.path.join(d, "LICENSE")
        if os.path.isfile(p):
            try:
                ok = sha256_file(p, normalize=True) == LICENSE_SHA256
            except OSError:
                return "falta", p
            return ("ok" if ok else "modificada"), p
    return "falta", os.path.join(_base_dir(), "LICENSE")


def license_line():
    st, _ = license_status()
    return {"ok": tr("Licencia: %s (archivo LICENSE íntegro)") % LICENSE_NAME,
            "falta": tr("Falta el archivo LICENSE junto al programa. La licencia obliga a incluirlo."),
            "modificada": tr("El archivo LICENSE no coincide con el original publicado.")}[st]
