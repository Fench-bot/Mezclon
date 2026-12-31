"""Pasar listas al celular y recibirlas: formato .mezclon, servidor del Wi-Fi y archivos tramposos."""
import json
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile

H = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["USERPROFILE"] = H
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from mezclon import envio, paquete  # noqa: E402
from mezclon.biblioteca import Biblioteca  # noqa: E402
from mezclon.listas import Listas  # noqa: E402
from mezclon.media import ffmpeg_exe  # noqa: E402

n_ok = 0


def chk(c, msg):
    global n_ok
    assert c, msg
    n_ok += 1
    print("  ok", msg)


def tono(nombre, extra=()):
    p = os.path.join(H, nombre)
    import subprocess
    subprocess.run([ffmpeg_exe(), "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=8", *extra, p], check=True)
    return p


a, b = tono("a.webm", ("-c:a", "libopus")), tono("b.mp3")
dst = os.path.join(H, "x.mezclon")
ok, malos = paquete.crear(dst, "Fiesta de verano", "con amigos", [("Uno: / raro?", "abcdefghijk", lambda: a), ("Dos", "", lambda: b),
                                                                   ("Roto", "", lambda: os.path.join(H, "no-existe.ogg"))], b"\xff\xd8\xff\xd9")
chk(ok == 2 and malos == ["Roto"], "arma el archivo y avisa el que falló")
d = paquete.leer(dst)
chk(d["nombre"] == "Fiesta de verano" and [t["f"] for t in d["temas"]] == ["audio/001.m4a", "audio/002.mp3"], "convierte webm a m4a")

bib, listas = Biblioteca(os.path.join(H, "bib.json"), os.path.join(H, "cache")), Listas(os.path.join(H, "listas.json"))
r = paquete.recibir(dst, bib, listas, os.path.join(H, "propias"), os.path.join(H, "portadas"))
chk(r["lista"] == "Fiesta de verano" and listas.get(r["lista"]) == ["abcdefghijk"], "los de YouTube quedan como lista")
chk(bib.items["abcdefghijk"]["title"] == "Uno: / raro?" and os.path.isfile(os.path.join(H, "cache", "abcdefghijk.m4a")), "y en la caché")
chk(len(r["archivos"]) == 1 and r["archivos"][0].startswith(os.path.join(H, "propias")), "las propias van a su carpeta")
r2 = paquete.recibir(dst, bib, listas, os.path.join(H, "propias"), os.path.join(H, "portadas"))
chk(r2["lista"] == r["lista"] and r2["archivos"] == r["archivos"], "abrirlo dos veces no duplica")

mal = os.path.join(H, "mal.mezclon")
with zipfile.ZipFile(mal, "w") as z:
    z.writestr("../fuera.mp3", "x" * 100)
    z.writestr("lista.json", json.dumps({"app": "mezclon", "v": 1, "n": "../../x", "t": [{"f": "../fuera.mp3", "t": "x"}]}))
for ruta in (mal, b):
    try:
        paquete.leer(ruta)
        chk(False, "debía rechazar")
    except ValueError:
        chk(True, "rechaza archivo tramposo o que no es una lista")

s = envio.Envio(dst, "Fiesta de <verano>", "2 temas")
url = s.start(ip="127.0.0.1")
pag = urllib.request.urlopen(url, timeout=5).read().decode()
chk("Descargar lista" in pag and "<verano>" not in pag, "la página escapa el nombre")
resp = urllib.request.urlopen(url + "lista", timeout=5)
chk(resp.read() == open(dst, "rb").read() and ".mezclon" in resp.headers["Content-Disposition"], "baja el archivo entero")
try:
    urllib.request.urlopen(url.replace(s.tok, "otro"), timeout=5)
    chk(False, "debía dar 404")
except urllib.error.HTTPError as e:
    chk(e.code == 404, "sin la clave no hay nada")
s.stop()
if len(sys.argv) > 1:
    shutil.copy(dst, sys.argv[1])
shutil.rmtree(H, ignore_errors=True)
print("TODO BIEN (%d)" % n_ok)
