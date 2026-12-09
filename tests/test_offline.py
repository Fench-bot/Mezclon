"""Modo sin internet: manual y detectado, temas sin bajar que esperan, reintento al volver y pedidos de invitados desde la lista."""
import time, types, threading
from _shim import dj, guests
from mezclon import net, core, media

# --- manual: nunca sondea internet
probes = []
class Boom(Exception): pass
def fake_conn(addr, timeout=None):
    probes.append(addr); raise Boom()
net.socket.create_connection = fake_conn
net.set_mode("offline")
net._NET.update(ok=True, t=0.0, busy=False, bad=0, was_off=False)
assert net.internet_ok() is False and net.offline() and not probes
assert net.offline_changed() is True and net.offline_changed() is False
net.set_mode("auto"); assert net.get_mode() == "auto"
net.set_mode("avion"); assert net.get_mode() == "auto"

# --- detección: una prueba fallida no alcanza; dos seguidas sí; vuelve cuando responde
def settle():
    t = time.time()
    while _N["busy"] and time.time() - t < 5: time.sleep(0.02)
_N = net._NET
_N.update(ok=True, t=0.0, busy=False, bad=0, was_off=False)
net.internet_ok(); settle(); assert _N["ok"] is True and _N["bad"] == 1 and not net.offline()
_N["t"] = 0.0; net.internet_ok(); settle(); assert _N["ok"] is False and net.offline()
assert net.offline_changed() is True
class Sock:
    def close(self): pass
net.socket.create_connection = lambda a, timeout=None: Sock()
_N["t"] = 0.0; net.internet_ok(); settle(); assert _N["ok"] is True and _N["bad"] == 0 and not net.offline()
assert net.offline_changed() is True
_N.update(ok=None, t=0.0, bad=0)                                      # al arrancar sin internet: la primera prueba ya lo da por caído
net.socket.create_connection = fake_conn
net.internet_ok(); settle(); assert _N["ok"] is False
_N.update(ok=True, t=time.time() + 1000, bad=0, was_off=False)

# --- el DJ: sin internet no intenta bajar lo que no está; lo que está en la caché sí
calls = []
def fake_dl(url, progress=None, cancel=None):
    calls.append(url); v = url[-11:]; return "/x/%s.wav" % v, "Tema " + v, v
core.download_youtube = fake_dl
cached = {"https://www.youtube.com/watch?v=cachedAAAAA"}
core.cached_download = lambda u: ("x.wav", "t", "v") if u in cached else None
d = core.DJ(); d._prepare = lambda e: setattr(e, "status", "listo")
def mk(vid, title=None):
    e = core.Entry("https://www.youtube.com/watch?v=" + vid, title or vid, None, is_url=True); d.entries.append(e); return e
def wait(cond, secs=10):
    t = time.time()
    while time.time() - t < secs:
        if cond(): return True
        time.sleep(0.05)
    return False
net.set_mode("offline")
a, b = mk("missingAAAA"), mk("cachedAAAAA")
d._submit(a); d._submit(b)
assert wait(lambda: a.status == "sin internet" and b.status == "listo"), (a.status, b.status)
assert a.net_fail and calls == ["https://www.youtube.com/watch?v=cachedAAAAA"], calls      # la que falta no gastó un intento
msgs = []; d.log = msgs.append
d.offline_check(); assert any("Sin internet" in m for m in msgs) and a.status == "sin internet"     # sigue esperando
# vuelve internet (a mano): se reintenta sola
net.set_mode("auto"); d.offline_check()
assert wait(lambda: a.status == "listo"), a.status
assert any("Volvió internet" in m for m in msgs) and "https://www.youtube.com/watch?v=missingAAAA" in calls

# --- pedidos de invitados sin internet: buscan entre los temas de la lista
d = core.DJ(); d.log = lambda m: None
def ent(title, status="listo", dur=200):
    e = core.Entry("/musica/%s.mp3" % title, title, None); e.status = status
    e.info = types.SimpleNamespace(dur=dur, bpm=120.0); d.entries.append(e); return e
e1 = ent("Bachata Rosa - Juan Luis Guerra"); e2 = ent("Rosa Pastel - Maná"); e3 = ent("Dónde estás corazón", "en cola"); e4 = ent("Rojo y Negro", "sin internet")
d.now = ent("Suena Ahora - X")
yt = []
gs = guests.GuestSession(lambda: 7, d._guest_approved, search_fn=lambda q, n: yt.append(q) or [], local_search=d.local_search, name_required=lambda: False)
net.set_mode("offline")
r = gs.search("1.1.1.1", "  ROSA ")
assert r["ok"] and [x["title"] for x in r["results"]] == [e2.title, e1.title] and "Sin internet" in r["note"] and not yt
assert all(x["id"].startswith("L") and x["thumb"].startswith("data:image/svg") for x in r["results"])
assert [x["title"] for x in gs.search("1.1.1.2", "donde estas")["results"]] == [e3.title]         # sin tildes y con el tema todavía bajando
assert gs.search("1.1.1.3", "rojo negro")["results"] == [] and "No encontré" in gs.search("1.1.1.4", "rojo negro")["note"]   # el que no está bajado no se ofrece
assert gs.search("1.1.1.5", "suena ahora")["results"] == []                                          # ni el que está sonando
assert not gs.search("x", "rosa", admin=True)["ok"]                                                  # el panel del DJ no busca en YouTube sin internet
assert not gs.search("1.1.1.6", "")["ok"]
rid_before = len(gs.reqs)
ID = {x["title"]: x["id"] for x in r["results"]}
q = gs.request("1.1.1.1", ID[e2.title], "Mica"); assert q["ok"]
assert wait(lambda: len(gs.pending_list()) == 1)
assert gs.decide("1", True)
assert e2.guest and e2.who == "Mica" and d.queue and d.queue[0] is e2                              # pasa como próximo
assert gs.request("1.1.1.1", ID[e2.title], "Mica")["msg"].startswith("Ese tema ya")
assert not gs.add_from_admin(ID[e1.title], "", False)["ok"]                                # un tema local no se puede agregar como si fuera de YouTube
# el tema se sacó de la lista entre el pedido y la aprobación
gs.request("1.1.1.9", ID[e1.title], "Leo"); d.entries.remove(e1); e1.removed = True
assert wait(lambda: len(gs.pending_list()) == 1); gs.decide("2", True)
assert gs.reqs["2"]["status"].startswith("aceptado (ya") or gs.reqs["2"]["status"] == "aceptado (ya estaba)", gs.reqs["2"]["status"]
# con internet vuelve a buscar en YouTube
net.set_mode("auto")
gs.last_search.clear(); gs.search("1.1.1.1", "otra cosa"); assert yt, "con internet debe buscar en YouTube"
print("offline OK")
