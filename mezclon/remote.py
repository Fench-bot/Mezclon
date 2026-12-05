"""Control remoto desde el celular y estado de la notebook (batería, internet)."""
import os
import time
import threading
import re

import numpy as np

from .constants import SR
from .i18n import tr
from .profiles import PROFILES, genre_label


def battery_status():
    """(porcentaje, enchufada) de la batería, o None si no hay batería o no se puede leer."""
    if os.name != "nt":
        return None
    try:
        import ctypes

        class SPS(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("sys", ctypes.c_ubyte),
                        ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]
        s = SPS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)) or s.flag == 128 or s.pct > 100:
            return None
        return int(s.pct), s.ac == 1
    except Exception:
        return None

_NET = {"ok": None, "t": 0.0, "busy": False}


def internet_ok():
    """True/False según si hay internet (se prueba en segundo plano cada 20 s); None si todavía no se sabe."""
    def probe():
        import socket
        ok = False
        for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
            try:
                socket.create_connection((host, port), timeout=2).close()
                ok = True
                break
            except Exception:
                pass
        _NET.update(ok=ok, t=time.time(), busy=False)
    if time.time() - _NET["t"] > 20 and not _NET["busy"]:
        _NET["busy"] = True
        threading.Thread(target=probe, daemon=True).start()
    return _NET["ok"]


def play_test_tone(volume=0.9):
    """Un acorde corto para probar parlantes y volumen. Devuelve None si sonó o un texto con el problema."""
    try:
        import sounddevice as sd
        t = np.arange(int(0.45 * SR)) / SR
        env = np.minimum(1.0, np.minimum(t / 0.02, (t[-1] - t) / 0.12))
        tone = lambda f: np.sin(2 * np.pi * f * t) * env
        a = np.concatenate([tone(523.25), tone(659.25), tone(783.99)]) * 0.3 * max(0.15, float(volume))
        sd.play(np.stack([a, a], axis=1).astype(np.float32), SR)
        return None
    except Exception as ex:
        return str(ex)[:100]


class Remote:
    """Lo que el celular de administrador puede ver y mandar. Todo pasa por acá y solo con estas acciones."""

    def __init__(self, dj):
        self.dj = dj

    def status(self):
        d, eng = self.dj, self.dj.engine
        cur = eng.cur
        pos = cur.pos / SR if cur is not None else 0.0
        dur = cur.t.info.dur if cur is not None else 0.0
        nxt = eng.nxt.t.entry if eng.nxt is not None else None
        b = battery_status()
        return dict(now=d.now.title if d.now is not None else "", pos=int(pos), dur=int(dur), left=int(max(0.0, dur - pos)),
                    playing=d.playing, paused=d.paused, panic=d.panic_on, volume=round(eng.volume, 2),
                    genre=d.genre_sel, genres=[["auto", tr("Automático")]] + [[k, genre_label(k)] for k in PROFILES],
                    open=d.guests_open, message=d.guest_msg, next=nxt.title if nxt is not None else "",
                    mixing=eng.trans is not None, battery=list(b) if b else None, online=internet_ok(),
                    minutes=int(d.stats["seconds"] // 60), errors=[e.title for e in d.entries if e.status == "error"][:5])

    def queue(self):
        d = self.dj
        eng = d.engine
        nxt = eng.nxt.t.entry if eng.nxt is not None else None
        out = []

        def row(e, st):
            return dict(id=e.id, title=e.title, st=st, fav=e.fav, muted=e.muted, guest=e.guest, who=e.who,
                        genre=genre_label(e.genre) if e.info else "", bpm=round(e.info.bpm) if e.info else 0)
        if d.now is not None:
            out.append(row(d.now, "sonando"))
        if nxt is not None:
            out.append(row(nxt, "siguiente"))
        for i, e in enumerate(d.queue):
            if e is not nxt and e is not d.now:
                out.append(row(e, "cola"))
        seen = {r["id"] for r in out}
        rest = [e for e in d.entries if e.id not in seen and not e.removed]
        out += [row(e, "tocada" if e.status == "tocada" else ("error" if e.status == "error" else "auto"))
                for e in rest if e.status != "en cola"]
        return out[:90]

    def act(self, name, v=None):
        d = self.dj
        try:
            if name == "pause":
                d.pause()
            elif name == "volume":
                d.set_volume(float(v))
            elif name == "mix_now":
                d.mix_now()
            elif name == "skip_next":
                return dict(ok=d.skip_next())
            elif name == "panic":
                return dict(ok=d.panic_toggle())
            elif name == "genre":
                keys = ["auto"] + list(PROFILES)
                if v not in keys:
                    return dict(ok=False)
                d.set_genre(v)
            elif name == "open":
                d.guests_open = bool(v)
            elif name == "message":
                txt = re.sub(r"[\x00-\x1f\x7f]", " ", str(v or "")).strip()[:120]
                d.guest_msg = txt
            elif name in ("next", "up", "down", "fav", "mute", "remove", "start"):
                e = d._entry(v)
                if e is None:
                    return dict(ok=False)
                if name == "next":
                    return dict(ok=d.queue_front(e))
                if name == "up":
                    return dict(ok=d.queue_move(e, -1))
                if name == "down":
                    return dict(ok=d.queue_move(e, 1))
                if name == "fav":
                    d.toggle_fav(e)
                elif name == "mute":
                    d.toggle_mute(e)
                elif name == "remove":
                    d.remove_entries([e])
                elif name == "start":
                    return dict(ok=d.start_from(e))
            else:
                return dict(ok=False)
            return dict(ok=True)
        except (TypeError, ValueError):
            return dict(ok=False)
