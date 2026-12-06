"""Internet floja: modo de ahorro, bajadas ordenadas con reintentos, caché sin conexión, búsquedas livianas y cortes simulados."""
import os, sys, time, json, tempfile, threading, http.server, urllib.request, urllib.error
from _shim import dj, guests
from mezclon import net, media, core, constants

tmp = tempfile.mkdtemp()
media.CACHE = os.path.join(tmp, "cache")

# --- modo automático / manual
net.set_mode("auto"); net._S.update(kbps=None, fails=[])
assert not net.slow() and net.audio_format() == net.FMT_NORMAL and "mqdefault" in net.thumb("abcdefghijk")
net.record_speed(5_000_000, 2.0)                                   # 20 Mbit/s
assert not net.slow()
for _ in range(4): net.record_speed(1_000_000, 20.0)   # 0.4 Mbit/s varias veces
assert net.slow() and net.audio_format() == net.FMT_SAVER and "/default.jpg" in net.thumb("abcdefghijk")
assert net.changed() is True and net.changed() is False             # avisa una sola vez
net.record_speed(100, 0.1); net.record_speed(5_000_000, 0.1)       # bajadas diminutas no cuentan
net._S.update(kbps=50_000.0); assert not net.slow()
net.record_fail(); assert not net.slow(); net.record_fail(); assert net.slow()      # dos fallas seguidas
net.record_ok(); assert not net.slow()
net.set_mode("saver"); assert net.slow(); net.set_mode("normal"); net._S["kbps"] = 10.0; assert not net.slow()
net.set_mode("xx"); assert net.get_mode() == "auto"
o = net.ydl_opts(); assert o["socket_timeout"] <= 30 and o["retries"] >= 3
assert net.ydl_opts(interactive=True)["socket_timeout"] <= 15

# --- caché: si ya se bajó, no usa internet
os.makedirs(media.CACHE)
open(os.path.join(media.CACHE, "abcdefghijk.webm"), "wb").write(b"0" * 60000)
assert media.cached_download("https://www.youtube.com/watch?v=abcdefghijk") is None          # sin título guardado: no se da por buena
open(os.path.join(media.CACHE, "abcdefghijk.title"), "w", encoding="utf8").write("Tema de prueba")
p, t, v = media.cached_download("https://youtu.be/abcdefghijk"); assert t == "Tema de prueba" and v == "abcdefghijk"
open(os.path.join(media.CACHE, "zzzzzzzzzzz.webm.part"), "wb").write(b"0" * 60000)
open(os.path.join(media.CACHE, "zzzzzzzzzzz.title"), "w").write("x")
assert media.cached_download("https://youtu.be/zzzzzzzzzzz") is None                         # a medio bajar no vale
sys.modules["yt_dlp"] = None                                                                  # si intentara usar internet, falla
assert media.download_youtube("https://www.youtube.com/watch?v=abcdefghijk")[1] == "Tema de prueba"
del sys.modules["yt_dlp"]

# --- bajada real contra un servidor local lento (yt-dlp genérico): avance, velocidad medida y corte
SIZE = 600_000
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        mode = self.path
        self.send_response(200); self.send_header("Content-Type", "audio/mpeg"); self.send_header("Content-Length", str(SIZE)); self.end_headers()
        sent = 0
        try:
            while sent < SIZE:
                if mode.startswith("/stall") and sent >= 100_000:
                    time.sleep(30); return
                self.wfile.write(b"\0" * 20_000); sent += 20_000; time.sleep(0.1 if mode.startswith("/slow") else 0)
        except Exception:
            pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % srv.server_address[1]
net.set_mode("auto"); net._S.update(kbps=None, fails=[])
seen = []
path, title, vid = media.download_youtube(base + "/slow/a.mp3", progress=seen.append)
assert os.path.getsize(path) == SIZE and seen and max(x for x in seen if x) > 0.5, seen
assert net.kbps() is not None and net.kbps() < net.SLOW_KBPS and net.slow(), net.kbps()     # ~1 Mbit/s: pasa solo a ahorro
real = net.ydl_opts; net.ydl_opts = lambda interactive=False: {"socket_timeout": 1, "retries": 0, "fragment_retries": 0, "extractor_retries": 0}
t0 = time.time()
try:
    media.download_youtube(base + "/stall/b.mp3"); raise SystemExit("tendría que haber fallado")
except Exception as ex:
    assert not isinstance(ex, SystemExit) and time.time() - t0 < 15, (ex, time.time() - t0)    # la conexión colgada no cuelga el programa
net.ydl_opts = real

# --- el DJ: fila de bajadas
class Fake:
    def __init__(s, e): pass
    def start(s): pass
    def stop(s): pass
dj.Output = Fake
core.DJ.RETRY_WAIT = 0.05; core.DJ.NET_WATCH_SECS = 0.3
dj.STATS_PATH = os.path.join(tmp, "stats.json")
SD = os.path.dirname(os.path.abspath(__file__))
wav = os.path.join(tmp, "t.wav")
import numpy as np, wave
sr = 44100; t = np.arange(sr * 12) / sr
x = (np.sin(2 * np.pi * 110 * t) * 0.3 * (np.sin(2 * np.pi * 2 * t) > 0)).astype(np.float32)
with wave.open(wav, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((x * 32767).astype(np.int16).tobytes())
calls, gate, active, peak = [], threading.Event(), [0], [0]
fails = {"n": {}}
def fake_dl(url, progress=None, cancel=None):
    vid = url.split("=")[-1]
    calls.append(vid)
    active[0] += 1; peak[0] = max(peak[0], active[0])
    try:
        if vid.startswith("slow"):
            gate.wait(10)
        if vid.startswith("flaky"):
            fails["n"][vid] = fails["n"].get(vid, 0) + 1
            if fails["n"][vid] < 3: raise OSError("Unable to download: timed out")
        if vid.startswith("gone"): raise OSError("ERROR: Video unavailable")
        if vid.startswith("cut"):
            for _ in range(60):
                if cancel(): raise media.Cancelled()
                time.sleep(0.05)
        if vid.startswith("down"): raise OSError("timed out")
        if progress: progress(0.5)
        return wav, "Titulo " + vid, vid
    finally:
        active[0] -= 1
core.download_youtube = fake_dl
def mk(d, vid, guest=False):
    e = core.Entry("https://www.youtube.com/watch?v=" + vid, vid, None, is_url=True); e.guest = guest
    return e
def wait(cond, secs=30):
    t = time.time()
    while time.time() - t < secs:
        if cond(): return True
        time.sleep(0.05)
    return False

net.set_mode("saver")                                   # lenta: de a una
d = core.DJ()
a, b, c, g = mk(d, "slowAAAAAAA"), mk(d, "bbbbbbbbbbb"), mk(d, "ccccccccccc"), mk(d, "gggggggggg1", guest=True)
for e in (a, b, c):
    d.entries.append(e); d._submit(e)
assert wait(lambda: calls == ["slowAAAAAAA"], 5)
d.entries.append(g); d._submit(g)                       # pedido de un invitado llega mientras baja la primera
time.sleep(0.3); assert calls == ["slowAAAAAAA"] and peak[0] == 1        # sigue de a una
gate.set()
assert wait(lambda: all(e.status == "listo" for e in (a, b, c, g))), [(e.title, e.status) for e in (a, b, c, g)]
assert calls[1] == "gggggggggg1", calls                  # el pedido del invitado pasó adelante de los otros
assert peak[0] == 1, peak
# reintentos y fallas definitivas
f = mk(d, "flakyAAAAAA"); d.entries.append(f); d._submit(f)
assert wait(lambda: f.status == "listo"), f.status and (f.status, fails)
assert fails["n"]["flakyAAAAAA"] == 3
gz = mk(d, "goneAAAAAAA"); d.entries.append(gz); d._submit(gz)
assert wait(lambda: gz.status == "error") and calls.count("goneAAAAAAA") == 1 and gz.net_fail is False     # no insiste con un video borrado
dn = mk(d, "downAAAAAAA"); d.entries.append(dn); d._submit(dn)
assert wait(lambda: dn.status == "error") and calls.count("downAAAAAAA") == 3 and dn.net_fail is True
# vuelve internet: se reintenta solo
net._NET.update(ok=True, t=time.time() + 1000)
before = calls.count("downAAAAAAA")
assert wait(lambda: calls.count("downAAAAAAA") > before, 10), "no reintentó solo"
# quitar un tema mientras baja lo cancela
ct = mk(d, "cutAAAAAAAA"); d.entries.append(ct); d._submit(ct)
assert wait(lambda: "cutAAAAAAAA" in calls); ct.removed = True; time.sleep(1.0)
assert ct.status != "listo" and ct.info is None
# buena conexión: hasta dos a la vez
net.set_mode("normal"); gate.clear(); peak[0] = 0
s1, s2, s3 = mk(d, "slowBBBBBBB"), mk(d, "slowCCCCCCC"), mk(d, "slowDDDDDDD")
for e in (s1, s2, s3): d.entries.append(e); d._submit(e)
time.sleep(0.5); assert peak[0] == 2, peak; gate.set()
assert wait(lambda: all(e.status == "listo" for e in (s1, s2, s3)))

# --- invitados: búsquedas livianas, caché y aviso inmediato
net.set_mode("auto"); net._S.update(kbps=None, fails=[])
sq = []
def search(q, n):
    sq.append((q, n)); return [dict(id="q" + __import__("hashlib").md5(q.encode()).hexdigest()[:9] + str(i), title="Tema %d - %s" % (i, q), channel="Canal", duration=200) for i in range(3)]
slow_info = {"n": 0}
def info(u):
    slow_info["n"] += 1; time.sleep(4); return dict(title="x", tags=["bachata"])
notified = []
gs = guests.GuestSession(lambda: 7, lambda r: True, search_fn=search, info_fn=info, get_genre=lambda: (None, ""), classify=dj.classify_text,
                         genre_name=dj.genre_label, on_new=lambda q: notified.append(time.time()))
gs.start(); b0 = "http://127.0.0.1:%d" % gs.port; G = "/g/%s/" % gs.guest_tok
def call(path, body):
    rq = urllib.request.Request(b0 + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(rq, timeout=15))
r1 = call(G + "api/search", {"q": "bachata romantica"}); assert r1["ok"] and len(sq) == 2 and sq[0][1] == 12      # buena conexión: dos consultas
assert "mqdefault" in r1["results"][0]["thumb"]
for ip in list(gs.last_search): gs.last_search[ip] = 0
call(G + "api/search", {"q": "Bachata  romantica"}); assert len(sq) == 2                                         # repetida: sin internet
net.set_mode("saver"); sq.clear()
for ip in list(gs.last_search): gs.last_search[ip] = 0
r2 = call(G + "api/search", {"q": "salsa vieja"}); assert r2["ok"] and len(sq) == 1 and sq[0][1] == 8, sq       # floja: una consulta, 8 resultados
assert "/default.jpg" in r2["results"][0]["thumb"]
t0 = time.time(); r3 = call(G + "api/request", {"id": r2["results"][0]["id"], "name": "Mica"}); assert r3["ok"]
assert wait(lambda: notified, 2) and notified[0] - t0 < 1.5 and slow_info["n"] == 0                              # avisa al DJ de inmediato y no consulta más
net.set_mode("normal")
for ip in list(gs.last_search): gs.last_search[ip] = 0
rr = call(G + "api/search", {"q": "cumbia nueva"})
r4 = call(G + "api/request", {"id": rr["results"][0]["id"], "name": "Nico"}); assert r4["ok"]
assert wait(lambda: len(notified) == 2, 2) and notified[1] - time.time() > -2                                       # el aviso no espera la consulta pesada
gs.stop()
print("net OK")
os._exit(0)
