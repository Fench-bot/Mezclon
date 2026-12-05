"""Muchas órdenes a la vez desde varios hilos (como varios celulares): no debe haber excepciones ni trabas."""
import random
import threading
import time
import traceback

from _shim import dj
from _util import new_dj

d = new_dj(4)
d.play()
R = dj.Remote(d)
errs = []


def worker(seed):
    r = random.Random(seed)
    end = time.time() + 10
    while time.time() < end:
        try:
            es = list(d.entries)
            e = r.choice(es) if es else None
            a = r.choice(["fav", "mute", "next", "up", "down", "remove", "start", "volume", "genre", "open", "message",
                          "mix_now", "skip_next", "panic", "pause", "bad", "state", "queue"])
            if a == "state":
                R.status()
                d.track_state(e)
                continue
            if a == "queue":
                R.queue()
                continue
            v = {"volume": r.random() * 2 - .5, "genre": r.choice(["auto", "bachata", "rock", "zzz"]), "open": r.random() < .5,
                 "message": "x" * r.randint(0, 300), "bad": None}.get(a, e.id if e else "nope")
            R.act(a, v)
        except Exception:
            errs.append(traceback.format_exc())
            return


ths = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
for t in ths:
    t.start()
for t in ths:
    t.join(40)
d.stop()
assert not any(t.is_alive() for t in ths), "algún hilo quedó trabado"
assert not errs, errs[0]
print("OK test_fuzz")
