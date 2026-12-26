"""Compartir listas: ida y vuelta, y rechazo de códigos rotos, enormes o raros."""
import base64
import json
import os
import tempfile
import zlib

import _shim  # noqa: F401
from mezclon import compartir

# ida y vuelta, con portada propia
from PIL import Image
ruta = os.path.join(tempfile.mkdtemp(), "p.png")
Image.new("RGB", (400, 300), (200, 30, 90)).save(ruta)
temas = [("dQw4w9WgXcQ", "Rick Astley - Never Gonna Give You Up"), ("abcdefghijk", "Ñandú — canción «rara»")]
code = compartir.codificar("Noche de viernes", "para la previa", temas, ruta)
assert code.startswith("MEZCLON1:") and compartir.es_codigo(code)
d = compartir.decodificar("  " + code[:30] + "\n" + code[30:] + "  ")      # tolera saltos de línea y espacios del chat
assert d["nombre"] == "Noche de viernes" and d["desc"] == "para la previa" and d["temas"] == temas, d
assert d["portada"][:2] == b"\xff\xd8" and len(code) < 4000, len(code)
# sin portada, un tema inválido se descarta
code2 = compartir.codificar("x", "", temas + [("corto", "mal id"), ("dQw4w9WgXcQ", "repetido")])
assert compartir.decodificar(code2)["temas"] == temas


def falla(c):
    try:
        compartir.decodificar(c)
    except ValueError as e:
        return str(e)
    raise AssertionError("tenía que fallar: " + c[:40])


falla("hola")
falla("MEZCLON1:")
falla("MEZCLON1:%%%%")
falla(code[:-20])                                                          # cortado
falla("MEZCLON1:" + base64.urlsafe_b64encode(zlib.compress(b"no es json")).decode())
falla("MEZCLON1:" + base64.urlsafe_b64encode(zlib.compress(json.dumps({"v": 9, "t": []}).encode())).decode())
falla("MEZCLON1:" + base64.urlsafe_b64encode(zlib.compress(json.dumps({"v": 1, "t": [["../../x", "y"]]}).encode())).decode())
bomba = zlib.compress(b"0" * 50_000_000, 9)                                # pocos bytes que se inflan muchísimo
falla("MEZCLON1:" + base64.urlsafe_b64encode(bomba).decode())
falla("MEZCLON1:" + "A" * 500_000)
# portada falsa (no es JPEG) se ignora, la lista entra igual
mala = {"v": 1, "n": "ok", "t": [["dQw4w9WgXcQ", "t"]], "c": base64.b64encode(b"<script>alert(1)</script>").decode()}
r = compartir.decodificar("MEZCLON1:" + base64.urlsafe_b64encode(zlib.compress(json.dumps(mala).encode())).decode())
assert r["portada"] == b"" and r["nombre"] == "ok"
print("OK compartir")
