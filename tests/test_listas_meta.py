"""Listas personalizables: descripción, portada, fijar, renombrar, duplicar y compatibilidad con el archivo viejo."""
import json, os, tempfile
import _shim  # noqa: F401
from mezclon.listas import Listas
d = tempfile.mkdtemp(); p = os.path.join(d, "l.json")
json.dump({"v": 1, "items": {"viejo": ["a" * 11]}}, open(p, "w"))
l = Listas(p)
assert l.names() == ["viejo"] and l.info("viejo") == {"desc": "", "cover": "", "pin": False}
l.put("b", ["b" * 11]); l.set_meta("b", pin=True, desc="x", cover="b" * 11)
assert l.names() == ["b", "viejo"]
assert l.rename("b", "viejo") is None and l.rename("b", "c") == "c" and l.info("c")["pin"]
n = l.duplicate("c"); assert n == "c (copia)" and not l.info(n)["pin"]
l2 = Listas(p); assert l2.info("c")["desc"] == "x" and l2.names()[0] == "c"
l2.delete("c"); assert "c" not in l2.meta
print("OK listas meta")
