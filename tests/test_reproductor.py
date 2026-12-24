"""0.28: listas propias y Modo DJ apagado (fundido corto, sin técnicas de DJ)."""
import os
import tempfile

import _shim  # noqa: F401
from mezclon.listas import Listas
from mezclon.engine import Engine
from mezclon.profiles import PROFILES

d = tempfile.mkdtemp()
p = os.path.join(d, "l.json")
L = Listas(p)
assert L.put("  Fiesta   sábado ", ["a", "b", "a", "", "c"]) == "Fiesta sábado"
assert L.put("   ", ["a"]) is None
assert L.get("Fiesta sábado") == ["a", "b", "c"]
L2 = Listas(p)                                   # persiste
assert L2.names() == ["Fiesta sábado"] and L2.get("Fiesta sábado") == ["a", "b", "c"]
L2.drop_track("Fiesta sábado", ["b"])
assert Listas(p).get("Fiesta sábado") == ["a", "c"]
L2.delete("Fiesta sábado")
assert Listas(p).names() == []
open(p, "w").write("{roto")
assert Listas(p).names() == []                   # archivo dañado: arranca vacío
print("OK listas")

e = Engine()
for g, prof in PROFILES.items():
    assert e._prof(prof) is prof                 # Modo DJ prendido: perfil intacto
    e.dj_mode = False
    q = e._prof(prof)
    assert q["moves"] == {"free_blend": 1.0} and q["secs"] == 2.5 and q["beats"] == 0
    assert prof["moves"] != q["moves"] or g == "x"   # no pisa el perfil original
    e.dj_mode = True
print("OK modo DJ")
