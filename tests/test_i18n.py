"""Idioma: toda frase marcada con tr() tiene su traducción, los marcadores coinciden y las páginas del celular salen en inglés."""
import ast
import glob
import os
import re
import urllib.request

from _shim import dj, guests
import mezclon
from mezclon import i18n
from mezclon.en import EN, PAGE

PKG = os.path.dirname(mezclon.__file__)
FMT = re.compile(r"%[sd]|%%")

keys, consts = set(), set()
for f in glob.glob(PKG + "/**/*.py", recursive=True):
    if os.path.basename(f) in ("i18n.py", "en.py"):
        continue
    for n in ast.walk(ast.parse(open(f, encoding="utf8").read())):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            consts.add(n.value)
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr" and n.args and isinstance(n.args[0], ast.Constant):
            keys.add(n.args[0].value)
assert len(keys) > 350, len(keys)

# 1. cada frase tiene traducción (salvo las que no tienen letras o son iguales en los dos idiomas)
SAME = {"BPM", "CROSSFADER", "Ctrl + F", "Ctrl + ↑ / ↓", "Ctrl + P", "Mezclón", "…", "ó"}
missing = [k for k in keys if k not in EN and k not in SAME and re.search(r"[A-Za-zÁ-ú]{3}", FMT.sub("", k))]
assert not missing, missing
# 2. los marcadores de formato coinciden
bad = [k for k in keys if k in EN and sorted(FMT.findall(k)) != sorted(FMT.findall(EN[k]))]
assert not bad, bad
# 3. no quedan traducciones sobrantes (frases que ya no existen en el código)
extra = [k for k in EN if k not in keys and k not in consts]
assert not extra, extra[:5]

# 4. tr() según el idioma
i18n.set_lang("en")
assert i18n.tr("Cerrar") == "Close" and i18n.tr("frase inventada") == "frase inventada"
i18n.set_lang("es")
assert i18n.tr("Cerrar") == "Cerrar"
i18n.request_lang("en")
assert i18n.tr("Cerrar") == "Close"
i18n.request_lang(None)
assert i18n.tr("Cerrar") == "Cerrar"
# 5. idioma del celular
assert i18n.lang_from_header("es-AR,es;q=0.9,en;q=0.8") == "es"
assert i18n.lang_from_header("en-US,en;q=0.9,es;q=0.5") == "en"
assert i18n.lang_from_header("fr-FR,fr;q=0.9") == "es" and i18n.lang_from_header("") == "es"
assert i18n.lang_from_header("de", "en") == "en" and i18n.lang_from_header("x;q=zz,en;q=0.1") == "en"
assert i18n.lang_from_header("en;q=0.2,es;q=0.9") == "es"

# 6. las frases de las páginas existen en el código y las páginas en inglés no dejan español
pages = {"hg": guests.GUEST_HTML, "jg": guests.GUEST_JS, "ha": guests.ADMIN_HTML, "ja": guests.ADMIN_JS}
allsrc = "\n".join(pages.values())
gone = [k for k in PAGE if k not in allsrc]
assert not gone, gone
for name, src in pages.items():
    en = i18n.translate_page(name, src, "en")
    assert i18n.translate_page(name + "x", src, "es") == src
    body = re.sub(r"<style>.*?</style>", "", en, flags=re.S).replace("Mezclón", "")
    left = re.findall(r"[áéíóúñ¿¡]|\b(?:pedido|pedidos|tema|invitad\w+|lista|nombre|género)\b", body)
    assert not left, (name, sorted(set(left)))
assert '<html lang="en">' in i18n.translate_page("hg", guests.GUEST_HTML, "en")

# 7. servidor: cada celular recibe el idioma que pide
gs = guests.GuestSession(lambda: 7, lambda r: True, search_fn=lambda q, n: [], info_fn=lambda u: {},
                         get_genre=lambda: (None, ""), classify=lambda *a, **k: None, genre_name=lambda g: g)
gs.start()
base = "http://127.0.0.1:%d/g/%s/" % (gs.port, gs.guest_tok)


def get(path, lang):
    return urllib.request.urlopen(urllib.request.Request(base + path, headers={"Accept-Language": lang}), timeout=5).read().decode()


assert "Request a song" in get("", "en-US,en;q=0.9") and "Pedí tu tema" in get("", "es-AR")
assert "Request" in get("app.js", "en") and "Pedir" in get("app.js", "es")
assert i18n.get_lang() == "es"                    # el idioma de un pedido no se queda pegado en el servidor


def post(path, body, lang):
    import json
    r = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "Accept-Language": lang})
    return json.load(urllib.request.urlopen(r, timeout=5))


gs.reqs.clear()
gs.results["aaaaaaaaaaa"] = dict(id="aaaaaaaaaaa", title="T", channel="C", duration=100, thumb="", video=False)
assert "Enter your name" in post("api/request", {"id": "aaaaaaaaaaa"}, "en")["msg"]
assert "Poné tu nombre" in post("api/request", {"id": "aaaaaaaaaaa"}, "es")["msg"]
gs.stop()
print("i18n OK:", len(keys), "frases,", len(PAGE), "de las páginas")

# el JS traducido tiene que seguir siendo JS válido (un apóstrofo en «Couldn't» rompía la página)
import shutil, subprocess, tempfile
if shutil.which("node"):
    for name in ("GUEST_JS", "ADMIN_JS"):
        f = os.path.join(tempfile.mkdtemp(), name + ".js")
        open(f, "w", encoding="utf8").write(i18n.translate_page(name, getattr(guests, name), "en"))
        r = subprocess.run(["node", "--check", f], capture_output=True, text=True)
        assert r.returncode == 0, (name, r.stderr[:300])
print("js en válido")
