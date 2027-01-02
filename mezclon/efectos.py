"""Botonera: efectos de DJ generados en el programa (sin archivos de audio) y los audios propios que agregue cada uno."""
import os
import shutil
import threading
import uuid

import numpy as np
from scipy import signal

from .constants import DATA_DIR, SR
from .i18n import tr
from .util import read_json, write_json

CARPETA = os.path.join(DATA_DIR, "botonera")
POR_PAGINA = 9
MAX_SEG = 30
MAX_PROPIOS = 90
AUDIO = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus", ".wma", ".mp4")


def _t(seg):
    return np.arange(int(seg * SR)) / SR


def _env(a, entra=0.01, sale=0.05):
    n = len(a)
    e = np.ones(n)
    i, o = max(1, int(entra * SR)), max(1, int(sale * SR))
    e[:i] = np.linspace(0, 1, i)
    e[-o:] *= np.linspace(1, 0, o)
    return a * e


def _diente(f):
    """Onda diente de sierra a partir de la frecuencia muestra a muestra."""
    return 2.0 * (np.cumsum(f) / SR % 1.0) - 1.0


def _banda(a, lo, hi):
    return signal.sosfilt(signal.butter(2, [lo, hi], "bandpass", fs=SR, output="sos"), a)


def _sirena(rng):
    t = _t(2.4)
    f = 900 + 350 * np.sin(2 * np.pi * 1.6 * t - np.pi / 2)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return _env(np.sin(ph) + 0.35 * np.sin(2 * ph), 0.02, 0.25)


def _bocina(rng):
    def toque(seg):
        t = _t(seg)
        a = sum(_diente(np.full(len(t), f) * (1 + 0.004 * np.sin(2 * np.pi * 7 * t))) for f in (370.0, 466.0, 555.0))
        return _env(np.tanh(a), 0.008, 0.03)
    hueco = np.zeros(int(0.05 * SR))
    return np.concatenate([toque(0.16), hueco, toque(0.16), hueco, toque(0.75)])


def _scratch(rng):
    t = _t(1.1)
    v = np.sin(2 * np.pi * 3.6 * t) * (1 + 0.5 * np.sin(2 * np.pi * 1.1 * t))      # la «mano» que va y viene
    f = 60 + 900 * np.abs(v)
    a = _diente(f) + 0.7 * rng.standard_normal(len(t)) * np.abs(v)
    return _env(_banda(a, 250, 5000) * np.clip(np.abs(v) * 3, 0, 1), 0.005, 0.05)


def _subida(rng):
    t = _t(3.0)
    p = t / t[-1]
    ruido = _banda(rng.standard_normal(len(t)), 1500, 12000)
    f = 200 * (2000 / 200) ** p
    return _env((ruido * 0.8 + 0.6 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * p ** 1.6, 0.02, 0.04)


def _golpes(rng, seg, momentos, largo, lo, hi, caida):
    a = np.zeros(int(seg * SR))
    m = int(largo * SR)
    for cuando, fuerza in momentos:
        i = int(cuando * SR)
        g = _banda(rng.standard_normal(m), lo, hi) * np.exp(-_t(largo)[:m] / caida) * fuerza
        k = min(m, len(a) - i)
        if k > 0:
            a[i:i + k] += g[:k]
    return a


def _aplausos(rng):
    momentos = [(rng.uniform(0, 3.0), rng.uniform(0.25, 1.0)) for _ in range(420)]
    return _env(_golpes(rng, 3.2, momentos, 0.05, 700, 5500, 0.008), 0.3, 0.9)


def _redoble(rng):
    cuando, paso, momentos = 0.0, 0.11, []
    while cuando < 2.2:
        momentos.append((cuando, 0.35 + 0.65 * cuando / 2.2))
        cuando += paso
        paso = max(0.035, paso * 0.93)
    a = _golpes(rng, 2.9, momentos, 0.09, 180, 6000, 0.022)
    plato = _golpes(rng, 2.9, [(2.25, 1.4)], 0.6, 3000, 14000, 0.18)
    return a + plato


def _cuenta(rng):
    def pip(f, seg):
        t = _t(seg)
        return _env(np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t), 0.004, 0.06)

    def seg_(x):
        return np.zeros(int(x * SR))
    return np.concatenate([pip(660, 0.18), seg_(0.82), pip(660, 0.18), seg_(0.82), pip(660, 0.18), seg_(0.82), pip(1320, 0.7)])


FIJOS = [("sirena", _sirena), ("bocina", _bocina), ("scratch", _scratch), ("subida", _subida), ("aplausos", _aplausos),
         ("redoble", _redoble), ("cuenta", _cuenta)]


def nombre_fijo(clave):
    return {"sirena": tr("Sirena"), "bocina": tr("Bocina"), "scratch": tr("Scratch"), "subida": tr("Subida"), "aplausos": tr("Aplausos"),
            "redoble": tr("Redoble"), "cuenta": tr("Cuenta 3, 2, 1")}[clave]


def _estereo(a):
    """Normaliza a un pico parejo y duplica a dos canales."""
    a = np.asarray(a, dtype=np.float32)
    if a.ndim == 1:
        a = np.stack([a, a], axis=1)
    pico = float(np.abs(a).max()) if len(a) else 0.0
    return (a * (0.8 / pico)).astype(np.float32) if pico > 1e-4 else a


class Botonera:
    """Lista de botones (los fijos y después los propios), en páginas de 9. Siempre queda un lugar para «agregar»."""

    def __init__(self, carpeta=None):
        self.carpeta = carpeta or CARPETA
        self.json = os.path.join(self.carpeta, "botonera.json")
        self.lock = threading.RLock()
        self.propios, self.volumen, self.bajar = [], 0.8, True
        self._cache = {}
        try:
            d = read_json(self.json)
            for p in d.get("propios", []):
                f = os.path.basename(str(p.get("f", "")))
                if f and os.path.isfile(os.path.join(self.carpeta, f)):
                    self.propios.append({"n": str(p.get("n") or f)[:40], "f": f})
            self.volumen = max(0.0, min(1.0, float(d.get("vol", 0.8))))
            self.bajar = bool(d.get("bajar", True))
        except Exception:
            pass

    def guardar(self):
        with self.lock:
            try:
                os.makedirs(self.carpeta, exist_ok=True)
                write_json(self.json, {"propios": self.propios, "vol": self.volumen, "bajar": self.bajar})
            except OSError:
                pass

    # ---- botones
    def botones(self):
        """[(clave, nombre, es_propio), ...] en orden."""
        with self.lock:
            return [(k, nombre_fijo(k), False) for k, _f in FIJOS] + [(p["f"], p["n"], True) for p in self.propios]

    def paginas(self):
        return len(self.botones()) // POR_PAGINA + 1          # + el lugar de «agregar»

    def audio(self, clave):
        """Audio estéreo float32 del botón, o None si no se puede leer."""
        a = self._cache.get(clave)
        if a is None:
            fijo = dict(FIJOS).get(clave)
            try:
                if fijo is not None:
                    a = _estereo(fijo(np.random.default_rng(7)))
                else:
                    from .media import decode
                    a = _estereo(decode(os.path.join(self.carpeta, os.path.basename(clave)), SR, 2)[:MAX_SEG * SR])
            except Exception:
                return None
            self._cache[clave] = a
        return a

    # ---- audios propios
    def agregar(self, ruta, nombre=None):
        """Copia el audio a la carpeta de la botonera. Devuelve None, o un texto con el motivo si no se pudo."""
        ext = os.path.splitext(ruta)[1].lower()
        if ext not in AUDIO:
            return tr("Ese archivo no es de audio")
        if len(self.propios) >= MAX_PROPIOS:
            return tr("La botonera está llena")
        dst = os.path.join(self.carpeta, uuid.uuid4().hex[:12] + ext)
        try:
            os.makedirs(self.carpeta, exist_ok=True)
            shutil.copyfile(ruta, dst)
        except OSError as ex:
            return tr("No pude copiar el audio: %s") % ex
        clave = os.path.basename(dst)
        if self.audio(clave) is None:
            os.remove(dst)
            return tr("No pude leer ese audio")
        with self.lock:
            self.propios.append({"n": (nombre or os.path.splitext(os.path.basename(ruta))[0]).strip()[:40], "f": clave})
        self.guardar()
        return None

    def renombrar(self, clave, nombre):
        nombre = (nombre or "").strip()[:40]
        with self.lock:
            for p in self.propios:
                if p["f"] == clave and nombre:
                    p["n"] = nombre
        self.guardar()

    def quitar(self, clave):
        with self.lock:
            self.propios = [p for p in self.propios if p["f"] != clave]
        self._cache.pop(clave, None)
        try:
            os.remove(os.path.join(self.carpeta, os.path.basename(clave)))
        except OSError:
            pass
        self.guardar()
