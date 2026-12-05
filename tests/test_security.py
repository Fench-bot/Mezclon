"""Servidor de invitados: pedidos mal formados, links adivinados, tamaños exagerados y verificación del .exe."""
import hashlib
import http.server
import os
import socket
import sys
import tempfile
import threading

from _shim import dj, guests


def raw(port, data):
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.sendall(data)
    s.settimeout(3)
    try:
        r = s.recv(4096)
    except OSError:
        r = b""
    s.close()
    return r.split(b"\r\n")[0]


gs = guests.GuestSession(lambda: 7, lambda r: True, search_fn=lambda q, n: [], info_fn=lambda u: {},
                         get_genre=lambda: ("bachata", "Bachata"), classify=lambda *a, **k: None, genre_name=lambda g: g)
gs.start()
A = "/a/%s/" % gs.admin_tok
assert b"400" in raw(gs.port, ("POST %sapi/ctl HTTP/1.1\r\nHost: x\r\nContent-Length: abc\r\n\r\n" % A).encode())
assert b"400" in raw(gs.port, ("POST %sapi/ctl HTTP/1.1\r\nHost: x\r\nContent-Length: -5\r\n\r\n" % A).encode())
assert b"413" in raw(gs.port, ("POST %sapi/ctl HTTP/1.1\r\nHost: x\r\nContent-Length: 99999999\r\n\r\n" % A).encode())
assert b"404" in raw(gs.port, b"GET /a/../../etc/passwd HTTP/1.1\r\nHost: x\r\n\r\n")
codes = [raw(gs.port, ("GET /a/adivino%d/ HTTP/1.1\r\nHost: x\r\n\r\n" % i).encode()).split(b" ")[1] for i in range(30)]
assert b"429" in codes, "no frena a quien prueba links al azar"
gs.stop()

# verificación de la copia oficial
tmp = tempfile.mkdtemp()
exe = os.path.join(tmp, "Mezclon.exe")
open(exe, "wb").write(b"programa" * 1000)
good = hashlib.sha256(open(exe, "rb").read()).hexdigest()
body = {"t": "%s  Mezclon-win64.zip\n%s  Mezclon.exe\n" % ("0" * 64, good)}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        ok = s.path.endswith("/v%s/SHA256SUMS.txt" % dj.__version__)
        b = body["t"].encode() if ok else b""
        s.send_response(200 if ok else 404)
        s.send_header("Content-Length", str(len(b)))
        s.end_headers()
        s.wfile.write(b)

    def log_message(s, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
import mezclon.updater as u
u.WEB_BASE = "http://127.0.0.1:%d" % srv.server_port
assert u.verify_copy()[0] == "na"                         # código fuente
sys.frozen = True
sys.executable = exe
assert u.verify_copy()[0] == "ok"
open(exe, "ab").write(b"x")
assert u.verify_copy()[0] == "mal"
body["t"] = "%s  Mezclon-win64.zip\n" % ("0" * 64)
assert u.verify_copy()[0] == "na"
print("OK test_security")
