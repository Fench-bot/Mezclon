"""Playlists de YouTube: motivo real del error, mezclas, videos ocultos, sesión del navegador y pegado de varios links (yt-dlp simulado)."""
import sys, types
from _shim import dj, guests
from mezclon import net, media, core

CALLS, OPTS = [], []
BEHAVIOR = {}          # url -> info dict o Exception


class FakeYDL:
    FAIL_COOKIES = False
    def __init__(self, opts):
        OPTS.append(dict(opts))
        if FakeYDL.FAIL_COOKIES and ("cookiesfrombrowser" in opts or "cookiefile" in opts):
            raise RuntimeError("ERROR: could not copy Chrome cookie database")
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=False):
        CALLS.append(url)
        r = BEHAVIOR.get(url, RuntimeError("ERROR: [youtube:tab] x: does not exist"))
        if isinstance(r, Exception): raise r
        return r


sys.modules["yt_dlp"] = types.SimpleNamespace(YoutubeDL=FakeYDL)


def ent(i, title=None, **kw):
    return {"id": "vid%08d" % i, "url": "https://www.youtube.com/watch?v=vid%08d" % i, "title": title or "Tema %d" % i, **kw}


def run(url, behavior):
    CALLS.clear(); BEHAVIOR.clear(); BEHAVIOR.update(behavior)
    try:
        return media.expand_playlist(url), None
    except media.PlaylistError as ex:
        return None, ex


PL = "https://www.youtube.com/playlist?list=PLabc123"
# --- clasificación del error real
for msg, kind in [("ERROR: [youtube:tab] PLx: This playlist is private", "private"),
                  ("Sign in to confirm you’re not a bot. Use --cookies-from-browser", "bot"),
                  ("ERROR: The playlist does not exist.", "missing"),
                  ("Unable to download webpage: <urlopen error [Errno -3] getaddrinfo failed>", "net"),
                  ("algo raro", "other"), ("", "other")]:
    assert media.classify_yt_error(msg) == kind, (msg, media.classify_yt_error(msg))
for msg, kind in [("This playlist is private", "private"), ("Sign in to confirm you're not a bot", "bot")]:
    _, ex = run(PL, {PL: RuntimeError("ERROR: " + msg)})
    assert ex and ex.kind == kind, (msg, ex)

# --- lista normal
r, ex = run(PL, {PL: {"title": "Mi lista", "entries": [ent(1), ent(2), None, ent(3)]}})
assert ex is None and r[0] == "Mi lista" and len(r[1]) == 3 and r[2] == 0
# entradas sin url pero con id
r, _ = run(PL, {PL: {"title": "L", "entries": [{"id": "abcdefghijk", "title": "Solo id"}]}})
assert r[1] == [("https://www.youtube.com/watch?v=abcdefghijk", "Solo id")]

# --- videos privados/borrados: se omiten y se cuentan
r, _ = run(PL, {PL: {"title": "L", "entries": [ent(1), ent(2, "[Private video]"), ent(3, "[Deleted video]"), ent(4, availability="private")]}})
assert len(r[1]) == 1 and r[2] == 3
_, ex = run(PL, {PL: {"title": "L", "entries": [ent(1, "[Private video]"), ent(2, "[Deleted video]")]}})
assert ex.kind == "allhidden" and ex.detail == "2"
_, ex = run(PL, {PL: {"title": "L", "entries": []}}); assert ex.kind == "empty"
_, ex = run(PL, {PL: {"title": "L"}}); assert ex.kind == "empty"

# --- mezclas (RD…): se leen desde el video, máximo 50
MIX = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDdQw4w9WgXcQ"
assert media.playlist_candidates(MIX) == (["https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDdQw4w9WgXcQ"], 50)
assert media.playlist_candidates("https://www.youtube.com/playlist?list=RDabc")[0] == ["https://www.youtube.com/playlist?list=RDabc"]
r, _ = run(MIX, {MIX: {"title": "Mix", "entries": [ent(i) for i in range(80)]}})
assert r and CALLS == [MIX] and OPTS[-1]["playlistend"] == 50
# playlist común dentro de un video: prueba primero la playlist, y si falla, el video
VL = "https://www.youtube.com/watch?v=abcdefghijk&list=PLzzz"
c, lim = media.playlist_candidates(VL); assert c == ["https://www.youtube.com/playlist?list=PLzzz", VL] and lim == 300
r, _ = run(VL, {VL: {"title": "Desde el video", "entries": [ent(1)]}})
assert r and CALLS == c                                          # el primero falló (no existe), el segundo anduvo

# --- sesión del navegador
net.set_cookies("")
run(PL, {PL: {"title": "L", "entries": [ent(1)]}}); assert "cookiesfrombrowser" not in OPTS[-1] and "cookiefile" not in OPTS[-1]
net.set_cookies("firefox"); run(PL, {PL: {"title": "L", "entries": [ent(1)]}}); assert OPTS[-1]["cookiesfrombrowser"] == ("firefox",)
net.set_cookies("file:/x/cookies.txt"); run(PL, {PL: {"title": "L", "entries": [ent(1)]}}); assert OPTS[-1]["cookiefile"] == "/x/cookies.txt"
net.set_cookies("hacker; rm"); assert net.get_cookies() == ""
net.set_cookies("chrome"); FakeYDL.FAIL_COOKIES = True
r, _ = run(PL, {PL: {"title": "L", "entries": [ent(1)]}})
assert r and "cookiesfrombrowser" not in OPTS[-1] and "Chrome" in net.cookie_problem()   # siguió sin la sesión
net.set_cookies("chrome"); assert net.cookie_problem() == ""                              # al cambiar la configuración se limpia
FakeYDL.FAIL_COOKIES = False; net.set_cookies("")

# --- DJ: avisos en ventana y resumen
d = core.DJ(); d._add = lambda e, to_list=None: True
CALLS.clear(); BEHAVIOR.clear(); BEHAVIOR[PL] = RuntimeError("ERROR: This playlist is private")
d._add_playlist(PL)
assert len(d.alerts) == 1 and "No listada" in d.alerts[0][1] and "Sesión de YouTube" in d.alerts[0][1]
for kind in core.DJ.PLAYLIST_HELP:                           # todos los textos se pueden formatear
    t = core.DJ.PLAYLIST_HELP[kind]; t % "x" if "%s" in t else t
BEHAVIOR[PL] = {"title": "L", "entries": [ent(1), ent(2, "[Private video]")]}
msgs = []; d.log = msgs.append; d.alerts.clear()
d._add_playlist(PL)
assert not d.alerts and any("1 videos privados o borrados" in m for m in msgs), msgs
BEHAVIOR[PL] = {"title": "L", "entries": [ent(1)]}
net.set_cookies("chrome"); FakeYDL.FAIL_COOKIES = True; d._add_playlist(PL)
assert d.alerts and d.alerts[0][0] == "Sesión de YouTube"; FakeYDL.FAIL_COOKIES = False; net.set_cookies("")

# --- pegar varios links juntos
d = core.DJ(); added = []; plist = []
d.add_url = lambda u, whole=None, hint=None, to_list=None: added.append((u, whole))
n = d.add_links("https://youtu.be/aaaaaaaaaaa\nhttps://www.youtube.com/watch?v=bbbbbbbbbbb&list=PLq  https://www.youtube.com/playlist?list=PLw, "
                "https://youtu.be/aaaaaaaaaaa\n\n")
assert n == 3 and added == [("https://youtu.be/aaaaaaaaaaa", False), ("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=PLq", False),
                            ("https://www.youtube.com/playlist?list=PLw", True)], added
added.clear(); assert d.add_links("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=PLq", True) == 1 and added == [("https://www.youtube.com/watch?v=bbbbbbbbbbb&list=PLq", True)]
added.clear(); assert d.add_links("   ") == 0 and not added
added.clear(); assert d.add_links("Despacito") == 1 and added == [("Despacito", None)]
print("playlist OK")
