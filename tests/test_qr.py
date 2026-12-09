"""QR de invitados en el panel del celular del administrador."""
import json, urllib.request, urllib.error
from _shim import dj, guests

gs = guests.GuestSession(lambda: 7, lambda r: True, search_fn=lambda q, n: [], get_genre=lambda: (None, ""))
gs.start()
try:
    base = "http://127.0.0.1:%d" % gs.port
    def get(path):
        try:
            with urllib.request.urlopen(base + path, timeout=5) as r: return r.status, r.read().decode()
        except urllib.error.HTTPError as e: return e.code, ""
    st, body = get("/a/%s/api/qr" % gs.admin_tok); assert st == 200
    j = json.loads(body)
    assert j["url"].endswith("/g/%s/" % gs.guest_tok) and j["url"].startswith("http://")
    n = len(j["qr"]); assert n >= 21 and all(len(r) == n and set(r) <= {"0", "1"} for r in j["qr"])
    assert [[c == "1" for c in r] for r in j["qr"]] == guests.qr_matrix(j["url"])
    # el QR es del link de invitados: el de administrador nunca se muestra, y con el link de invitados no se puede pedir
    assert gs.admin_tok not in body
    assert get("/g/%s/api/qr" % gs.guest_tok)[0] == 404
    assert get("/a/otraclaveXXXXXXXXXXXX/api/qr")[0] == 404
    # la página del administrador trae la pestaña y el dibujo del QR
    st, page = get("/a/%s/" % gs.admin_tok); assert st == 200 and 'id="t_qr"' in page and 'id="p_qr"' in page and 'id="qrc"' in page
    st, js = get("/a/%s/app.js" % gs.admin_tok); assert "api/qr" in js and "loadQR" in js
    st, page = get("/g/%s/" % gs.guest_tok); assert 'id="p_qr"' not in page                     # los invitados no ven nada de esto
finally:
    gs.stop()
print("qr OK")
