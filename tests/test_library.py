"""Carpetas de música, exportación a pendrive, modo portátil y agregar temas desde el panel del celular."""
import os, sys, json, shutil, tempfile, subprocess, urllib.request, urllib.error
from _shim import dj, guests
from mezclon import library, portable
from mezclon.profiles import PROFILES, guess_genre

tmp = tempfile.mkdtemp()

# --- estructura de carpetas: una por género, cada una se reconoce por su nombre
root = library.create_structure(tmp)
assert os.path.basename(root) == portable.MUSIC_NAME and os.path.isfile(os.path.join(root, library.README_NAME))
names = sorted(os.listdir(root))
for k, name in library.genre_folders():
    assert name in names, name
    if k != "general":
        assert guess_genre(name) == k, (name, guess_genre(name))
assert library.create_structure(tmp) == root                      # repetirlo no rompe ni pisa nada
open(os.path.join(root, "Bachata", "a.mp3"), "wb").write(b"x" * 10)
assert library.count_audio(root) == 1 and library.resolve_root(root) == root and library.resolve_root(root + "x") is None

# --- exportar: programa (falso) + música + config
app = os.path.join(tmp, "app"); os.makedirs(app + "/_internal"); os.makedirs(app + "/datos")
open(app + "/Mezclon.exe", "wb").write(b"exe"); open(app + "/_internal/x.dll", "wb").write(b"dll"); open(app + "/datos/config.json", "w").write("{}")
cfgp = os.path.join(tmp, "config.json"); json.dump({"music_root": "C:\\x", "save_dir": "C:\\y", "theme": "light", "last_check": 5}, open(cfgp, "w"))
files = library.portable_config_files(cfgp, os.path.join(tmp, "nada.json"), tempfile.mkdtemp())
assert [n for _, n in files] == ["config.json"]
c = json.load(open(files[0][0])); assert "music_root" not in c and "save_dir" not in c and c["theme"] == "light" and c["setup_done"] is True
usb = os.path.join(tmp, "usb"); os.makedirs(usb)
prog = []
r = library.export_to_drive(usb, program=True, music=True, copy_music=True, music_root=root, config_files=files, app_dir=app,
                            progress=lambda f, t: prog.append(f))
assert r["ok"], r
assert os.path.isfile(usb + "/Mezclon/Mezclon.exe") and os.path.isfile(usb + "/Mezclon/_internal/x.dll")
assert os.path.isfile(usb + "/Mezclon/portable.txt") and os.path.isfile(usb + "/Mezclon/datos/config.json")
assert json.load(open(usb + "/Mezclon/datos/config.json"))["theme"] == "light"       # la config de la compu de origen, no la «datos» del origen
assert os.path.isdir(usb + "/" + portable.MUSIC_NAME + "/Cumbia") and os.path.isfile(usb + "/" + portable.MUSIC_NAME + "/Bachata/a.mp3")
assert prog and prog[-1] == 1.0
r2 = library.export_to_drive(usb, program=True, music=True, copy_music=True, music_root=root, app_dir=app)     # de nuevo: no recopia
assert r2["ok"] and r2["copied"] == 0 and r2["skipped"] >= 3, r2
# solo música (la otra compu ya tiene el programa)
usb2 = os.path.join(tmp, "usb2"); os.makedirs(usb2)
r3 = library.export_to_drive(usb2, program=False, music=True, app_dir=app)
assert r3["ok"] and not os.path.exists(usb2 + "/Mezclon") and os.path.isdir(usb2 + "/" + portable.MUSIC_NAME + "/Rock")
# destino inexistente / sin lugar
assert not library.export_to_drive(os.path.join(tmp, "no"), app_dir=app)["ok"]
real = shutil.disk_usage
shutil.disk_usage = lambda p: type("U", (), {"free": 1 << 20})()
big = os.path.join(tmp, "bigapp"); os.makedirs(big); open(big + "/f.bin", "wb").write(b"0" * (60 << 20))
bad = library.export_to_drive(usb2, program=True, music=False, app_dir=big)
shutil.disk_usage = real
assert not bad["ok"] and "No hay lugar" in bad["errors"][0], bad
# encontrar la música en un pendrive aunque cambie la letra de la unidad
assert os.path.join(usb, portable.MUSIC_NAME) in library.find_libraries([usb])

# --- modo portátil: portable.txt al lado del programa => todo va a «datos» de ese programa
code = tmp + "/src"; shutil.copytree(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mezclon"), code + "/mezclon",
                                     ignore=shutil.ignore_patterns("__pycache__"))
probe = "import mezclon.constants as c, mezclon.libs as l, mezclon.config as g; print(c.DATA_DIR); print(l.LIBS_DIR); print(g.DEFAULTS['save_dir']); print(c.PORTABLE)"
def run(d):
    env = dict(os.environ, HOME=tempfile.mkdtemp(), USERPROFILE=tempfile.mkdtemp())
    return subprocess.run([sys.executable, "-c", probe], cwd=d, capture_output=True, text=True, env=env).stdout.split("\n")
a = run(code); assert a[3] == "False" and ".mezclon" in a[0], a
open(code + "/portable.txt", "w").write("x")
a = run(code)
assert a[3] == "True" and a[0] == os.path.join(code, "datos") and a[1] == os.path.join(code, "datos", "libs"), a
assert a[2] == os.path.join(os.path.dirname(code), portable.MUSIC_NAME), a                  # descargas junto a la música del pendrive

# --- el actualizador no borra la carpeta «datos» (robocopy sin /MIR ni /PURGE)
from mezclon import updater
src = open(updater.__file__, encoding="utf8").read()
assert "/MIR" not in src and "/PURGE" not in src

# --- agregar desde el panel del DJ
class Fake:
    def __init__(s, e): pass
    def start(s): pass
    def stop(s): pass
dj.Output = Fake
d = dj.DJ(); got = []
infos = {"cccccccccc1": dict(title="Karol G - Tusa", channel="Karol G", duration=200, tags=["reggaeton"])}
gs = guests.GuestSession(lambda: 7, lambda r: True,
    search_fn=lambda q, n: [dict(id=k, title=v["title"], channel=v["channel"], duration=v["duration"]) for k, v in infos.items()],
    info_fn=lambda u: infos["cccccccccc1"], get_genre=lambda: (None, ""), classify=dj.classify_text, genre_name=dj.genre_label,
    is_open=lambda: False, admin_add=d.phone_add, admin_playlist=lambda u, g, sw: got.append((u, g, sw)))
gs.start()
b = "http://127.0.0.1:%d" % gs.port
def call(path, body):
    rq = urllib.request.Request(b + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(rq, timeout=10))
    except urllib.error.HTTPError as ex: return dict(http=ex.code)
G, A = "/g/%s/" % gs.guest_tok, "/a/%s/" % gs.admin_tok
assert call(G + "api/asearch", {"q": "tusa"}).get("http") == 404 and call(G + "api/aadd", {"id": "cccccccccc1"}).get("http") == 404   # un invitado no puede
rs = call(A + "api/asearch", {"q": "tusa"}); assert rs["ok"] and rs["results"], rs                  # funciona con los pedidos cerrados
assert call(A + "api/aadd", {"id": "zzzzzzzzzzz", "genre": "auto"})["ok"] is False                # no se agrega algo que no se buscó
k = call(A + "api/aadd", {"id": "cccccccccc1", "genre": "cumbia", "switch": False}); assert k["ok"], k
e = d.entries[-1]; assert e.hint == "cumbia" and e.is_url and "cccccccccc1" in e.src and d.genre_sel == "auto"
assert call(A + "api/aadd", {"id": "cccccccccc1", "genre": "cumbia"})["ok"] is False             # repetido
d2 = dj.DJ(); d2.phone_add("dddddddddd2", "Tema X", "salsa", True); assert d2.genre_sel == "salsa"   # «pasar la fiesta a ese género»
d2.phone_add("eeeeeeeeeee", "Otro Y", "no_existe"); assert d2.entries[-1].hint is None or d2.entries[-1].hint in PROFILES
time_ = __import__("time"); time_.sleep(1.7)
pl = call(A + "api/asearch", {"q": "https://www.youtube.com/playlist?list=PLabc123"}); assert pl["ok"] and pl["playlist"], pl
assert call(A + "api/aplaylist", {"url": "https://www.youtube.com/playlist?list=PLabc123", "genre": "rock", "switch": True})["ok"] and got == [("https://www.youtube.com/playlist?list=PLabc123", "rock", True)]
assert call(A + "api/aplaylist", {"url": "https://evil.example/playlist", "genre": ""})["ok"] is False
assert call(G + "api/search", {"q": "tusa"})["ok"] is False                                      # los invitados siguen sin poder con los pedidos cerrados
gs.stop()
print("library OK")
