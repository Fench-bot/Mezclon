"""Aprender de vos: cuenta qué temas dejás sonar y cuáles salteás, para que el DJ los elija menos (o los ponga al final al ordenar)."""
import os
import threading

from .constants import DATA_DIR
from .util import read_json, write_json

PATH = os.path.join(DATA_DIR, "gusto.json")
MAX = 3000


class Gusto:
    def __init__(self, path=None):
        self.path = path or PATH
        self.lock = threading.Lock()
        self.d = {}
        try:
            d = read_json(self.path)
            if isinstance(d, dict):
                self.d = {str(k): v for k, v in d.items() if isinstance(v, list) and len(v) == 2}
        except Exception:
            pass

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            write_json(self.path, self.d)
        except Exception:
            pass

    @staticmethod
    def clave(e):
        ks = sorted(e.keys()) if e is not None else []
        return ks[0] if ks else None

    def _add(self, e, i):
        k = self.clave(e)
        if k is None:
            return
        with self.lock:
            v = self.d.setdefault(k, [0, 0])
            v[i] = min(int(v[i]) + 1, 99)
            if len(self.d) > MAX:
                self.d.pop(next(iter(self.d)))
            self._save()

    def sono(self, e):
        self._add(e, 0)

    def salto(self, e):
        self._add(e, 1)

    def rechazo(self, e):
        """0 (se deja sonar) a 1 (casi siempre lo salteás). Con menos de 2 datos no opina."""
        v = self.d.get(self.clave(e))
        if not v or v[0] + v[1] < 2:
            return 0.0
        return float(v[1]) / (v[0] + v[1])
