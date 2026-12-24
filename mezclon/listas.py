"""Listas propias: nombre -> temas de la biblioteca (por id de video). Se guardan en DATA_DIR/listas.json."""
import json
import os
import threading

from .config import DATA_DIR

LISTAS_PATH = os.path.join(DATA_DIR, "listas.json")


class Listas:
    def __init__(self, path=LISTAS_PATH):
        self.path = path
        self.items = {}                 # nombre -> [vid, ...]
        self._lock = threading.RLock()
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf8") as f:
                d = json.load(f)
            self.items = {str(k): [v for v in vs if isinstance(v, str)] for k, vs in (d.get("items") or {}).items() if isinstance(vs, list)}
        except (OSError, ValueError, AttributeError):
            self.items = {}

    def save(self):
        with self._lock:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf8") as f:
                    json.dump({"v": 1, "items": self.items}, f, ensure_ascii=False)
                os.replace(tmp, self.path)
            except OSError:
                pass

    def names(self):
        return sorted(self.items, key=str.lower)

    def put(self, name, vids):
        name = " ".join(str(name).split())[:60]
        if not name:
            return None
        seen, out = set(), []
        for v in vids:
            if v and v not in seen:
                seen.add(v)
                out.append(v)
        with self._lock:
            self.items[name] = out
        self.save()
        return name

    def get(self, name):
        return list(self.items.get(name, []))

    def drop_track(self, name, vids):
        with self._lock:
            if name in self.items:
                self.items[name] = [v for v in self.items[name] if v not in set(vids)]
        self.save()

    def delete(self, name):
        with self._lock:
            self.items.pop(name, None)
        self.save()
