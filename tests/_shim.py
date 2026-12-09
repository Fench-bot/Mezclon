"""Atajo para las pruebas: dj.X lee/escribe X en el módulo de mezclon que lo define (así se puede reemplazar Output, PICK_POOL, etc.)."""
import sys, importlib, pkgutil
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mezclon
MODS = []
for m in pkgutil.iter_modules(mezclon.__path__):
    if m.name in ("selftest",):
        continue
    MODS.append(importlib.import_module("mezclon." + m.name))
class P:
    def __getattr__(s, n):
        for m in MODS:
            if n in m.__dict__: return m.__dict__[n]
        raise AttributeError(n)
    def __setattr__(s, n, v):
        hit = False
        for m in MODS:
            if n in m.__dict__: m.__dict__[n] = v; hit = True
        if not hit: raise AttributeError(n)
dj = P()
import mezclon.guests as guests

import time as _t
from mezclon import net as _net
_net._NET.update(ok=True, t=_t.time() + 10 ** 7)      # las pruebas no sondean internet de verdad
