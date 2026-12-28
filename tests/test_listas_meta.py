"""Listas personalizables: descripción, portada, fijar, renombrar, duplicar y compatibilidad con el archivo viejo."""
import json, os, tempfile
import _shim  # noqa: F401
from mezclon.listas import Listas
d = tempfile.mkdtemp(); p = os.path.join(d, "l.json")
json.dump({"v": 1, "items": {"viejo": ["a" * 11]}}, open(p, "w"))
l = Listas(p)
assert l.names() == ["viejo"] and l.info("viejo") == {"desc": "", "cover": "", "pin": False, "last": 0.0}
l.put("b", ["b" * 11]); l.set_meta("b", pin=True, desc="x", cover="b" * 11)
assert l.names() == ["b", "viejo"]
assert l.rename("b", "viejo") is None and l.rename("b", "c") == "c" and l.info("c")["pin"]
n = l.duplicate("c"); assert n == "c (copia)" and not l.info(n)["pin"]
l2 = Listas(p); assert l2.info("c")["desc"] == "x" and l2.names()[0] == "c"
l2.delete("c"); assert "c" not in l2.meta
print("OK listas meta")

# 0.36: «escuchadas recientemente» y sumar temas a una lista
import tempfile as _t, os as _o, time as _tm
l2 = Listas(_o.path.join(_t.mkdtemp(), "l.json"))
assert l2.append("Nueva", ["a" * 11, "b" * 11, "a" * 11]) == 2 and l2.get("Nueva") == ["a" * 11, "b" * 11]
assert l2.append("Nueva", ["b" * 11, "c" * 11]) == 1 and l2.append("", ["x"]) == 0
l2.put("Otra", ["d" * 11])
assert l2.recientes() == []                               # nada escuchado todavía
l2.touch("Nueva"); _tm.sleep(0.01); l2.touch("Otra")
assert l2.recientes() == ["Otra", "Nueva"] and l2.recientes(1) == ["Otra"]
assert Listas(l2.path).recientes() == ["Otra", "Nueva"]    # se guarda
d2 = l2.duplicate("Otra")
assert l2.recent(d2) == 0 and d2 not in l2.recientes()     # la copia arranca sin historial
print("OK recientes")
