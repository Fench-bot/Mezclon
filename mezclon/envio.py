"""Servidor chico para pasar una lista al celular por el Wi-Fi: una página y un archivo, con un link difícil de adivinar.
Solo vive mientras la ventana «Pasar al celular» está abierta."""
import html
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

from .guests import local_ip
from .i18n import tr


def pagina(nombre, detalle, link):
    pasos = "".join("<li>%s</li>" % html.escape(p) for p in (
        tr("Abrí Mezclón Móvil"), tr("En Biblioteca tocá «Abrir lista recibida»"), tr("Elegí el archivo en Descargas")))
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<title>Mezclón</title><style>body{margin:0;background:#12141b;color:#e8ecf5;font:16px system-ui,sans-serif;padding:24px 18px}"
            "h1{color:#19e6ff;margin:0;font-size:28px}.d{color:#8b93a5;font-size:13px}.c{background:#1a1d27;border:1px solid #2a3040;border-radius:6px;padding:14px;margin-top:14px}"
            "a{display:block;background:#19e6ff;color:#04141a;text-align:center;text-decoration:none;font-weight:700;border-radius:6px;padding:15px;margin-top:14px}"
            "li{line-height:1.9}</style>"
            "<h1>MEZCL<span style='color:#ff3bd4'>Ó</span>N</h1><div class=d>%s</div>"
            "<div class=c><b>%s</b><div class=d>%s</div></div><a href='%s' download>%s</a><div class=c><b>%s</b><ol>%s</ol></div>") % (
        html.escape(tr("Lista enviada desde tu PC")), html.escape(nombre), html.escape(detalle), html.escape(link),
        html.escape(tr("Descargar lista")), html.escape(tr("Después")), pasos)


class _Silencioso(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass


class Envio:
    def __init__(self, ruta, nombre, detalle):
        self.ruta, self.nombre, self.detalle = ruta, nombre, detalle
        self.tok = secrets.token_urlsafe(9)
        self.descargas = 0
        self.srv = None
        self.url = ""

    def start(self, ip=None, puertos=range(8801, 8840)):
        envio = self
        archivo = "".join(c for c in self.nombre if c.isalnum() or c in " -_").strip() or "Lista"

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _cabecera(self, tipo, largo, extra=()):
                self.send_response(200)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(largo))
                self.send_header("Cache-Control", "no-store")
                for k, v in extra:
                    self.send_header(k, v)
                self.end_headers()

            def do_GET(self):
                base = "/l/%s/" % envio.tok
                if self.path == base:
                    b = pagina(envio.nombre, envio.detalle, base + "lista").encode("utf-8")
                    self._cabecera("text/html; charset=utf-8", len(b))
                    self.wfile.write(b)
                elif self.path == base + "lista":
                    with open(envio.ruta, "rb") as f:
                        self._cabecera("application/octet-stream", os.path.getsize(envio.ruta), [(
                            "Content-Disposition", "attachment; filename*=UTF-8''%s.mezclon" % quote(archivo))])
                        while True:
                            b = f.read(256 * 1024)
                            if not b:
                                break
                            self.wfile.write(b)
                    envio.descargas += 1
                else:
                    self.send_error(404)

        for port in puertos:
            try:
                self.srv = _Silencioso(("0.0.0.0", port), H)
                break
            except OSError:
                continue
        if self.srv is None:
            raise OSError(tr("No encontré un puerto libre para pasar la lista"))
        self.url = "http://%s:%d/l/%s/" % (ip or local_ip() or "127.0.0.1", self.srv.server_address[1], self.tok)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.3}, daemon=True).start()
        return self.url

    def stop(self):
        srv, self.srv = self.srv, None
        if srv is not None:
            srv.shutdown()
            srv.server_close()
