"""Agregar música siempre a una lista: los temas de YouTube quedan guardados en la lista elegida (aunque ya estén en la cola)."""
import _shim  # noqa: F401
from _util import new_dj

import os, tempfile
from mezclon.listas import Listas
d = new_dj(1)
d.listas = Listas(os.path.join(tempfile.mkdtemp(), "listas.json"))      # sin arrastrar listas de otras corridas
V1, V2 = "dQw4w9WgXcQ", "aBcDeFgHiJk"
d.add_links("https://www.youtube.com/watch?v=%s" % V1, to_list="Mi lista")
assert d.listas.get("Mi lista") == [V1], d.listas.get("Mi lista")
d.add_links("https://www.youtube.com/watch?v=%s" % V1, to_list="Mi lista")             # repetido en la cola: sigue una sola vez en la lista
d.add_links("https://www.youtube.com/watch?v=%s" % V1, to_list="Otra")                 # y puede estar en otra lista a la vez
assert d.listas.get("Mi lista") == [V1] and d.listas.get("Otra") == [V1]
d.add_links("https://youtu.be/%s https://www.youtube.com/watch?v=%s" % (V1, V2), to_list="Mi lista")
assert d.listas.get("Mi lista") == [V1, V2]
d.add_links("https://www.youtube.com/watch?v=zzzzzzzzzzz")                              # sin lista: no toca ninguna
assert "zzzzzzzzzzz" not in d.listas.get("Mi lista")
print("OK agregar a lista")
