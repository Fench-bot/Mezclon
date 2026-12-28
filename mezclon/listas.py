"""Listas propias: nombre -> temas de la biblioteca (por id de video). Se guardan en DATA_DIR/listas.json."""
import json
import os
import threading
import time

from .config import DATA_DIR

LISTAS_PATH = os.path.join(DATA_DIR, "listas.json")


class Listas:
    def __init__(self, path=LISTAS_PATH):
        self.path = path
        self.items = {}                 # nombre -> [vid, ...]
        self.meta = {}                  # nombre -> {desc, cover (id de tema o ruta de imagen propia), pin}
        self._lock = threading.RLock()
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf8") as f:
                d = json.load(f)
            self.items = {str(k): [v for v in vs if isinstance(v, str)] for k, vs in (d.get("items") or {}).items() if isinstance(vs, list)}
            self.meta = {str(k): self._clean(m) for k, m in (d.get("meta") or {}).items() if isinstance(m, dict)}
        except (OSError, ValueError, AttributeError):
            self.items, self.meta = {}, {}

    @staticmethod
    def _clean(m):
        return {"desc": str(m.get("desc") or "")[:300], "cover": str(m.get("cover") or "")[:400], "pin": bool(m.get("pin")),
                "last": float(m.get("last") or 0) if isinstance(m.get("last"), (int, float)) else 0.0}

    def info(self, name):
        return dict(self.meta.get(name) or {"desc": "", "cover": "", "pin": False, "last": 0.0})

    def set_meta(self, name, **kw):
        with self._lock:
            m = self.info(name)
            m.update({k: v for k, v in kw.items() if k in m})
            self.meta[name] = self._clean(m)
        self.save()

    def touch(self, name):
        """Anota que esta lista se escuchó ahora (para «escuchadas recientemente»)."""
        if name in self.items:
            self.set_meta(name, last=time.time())

    def recent(self, name):
        return float((self.meta.get(name) or {}).get("last") or 0)

    def recientes(self, n=8):
        """Las listas escuchadas hace poco, de la más reciente a la más vieja (solo las que se escucharon alguna vez)."""
        r = [(self.recent(k), k) for k in self.items if self.recent(k) > 0]
        return [k for _, k in sorted(r, reverse=True)[:n]]

    def append(self, name, vids):
        """Suma temas al final de una lista (la crea si no existe). Devuelve cuántos eran nuevos en ella."""
        name = " ".join(str(name).split())[:60]
        if not name:
            return 0
        with self._lock:
            cur = self.items.setdefault(name, [])
            have, n = set(cur), 0
            for v in vids:
                if isinstance(v, str) and v and v not in have:
                    cur.append(v)
                    have.add(v)
                    n += 1
        self.save()
        return n

    def rename(self, old, new):
        new = " ".join(str(new).split())[:60]
        with self._lock:
            if not new or old not in self.items:
                return None
            if new != old and new in self.items:
                return None
            if new != old:
                self.items[new] = self.items.pop(old)
                if old in self.meta:
                    self.meta[new] = self.meta.pop(old)
        self.save()
        return new

    def duplicate(self, name):
        with self._lock:
            if name not in self.items:
                return None
            n, i = name + " (copia)", 2
            while n in self.items:
                n, i = "%s (copia %d)" % (name, i), i + 1
            self.items[n] = list(self.items[name])
            if name in self.meta:
                self.meta[n] = dict(self.meta[name], pin=False, last=0.0)
        self.save()
        return n

    def save(self):
        with self._lock:
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf8") as f:
                    json.dump({"v": 2, "items": self.items, "meta": self.meta}, f, ensure_ascii=False)
                os.replace(tmp, self.path)
            except OSError:
                pass

    def names(self):
        """Las fijadas primero; después orden alfabético."""
        return sorted(self.items, key=lambda n: (not (self.meta.get(n) or {}).get("pin"), n.lower()))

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
            self.meta.pop(name, None)
        self.save()
