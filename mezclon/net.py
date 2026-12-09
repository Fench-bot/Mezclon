"""Uso de internet: modo de ahorro automático, velocidad medida, reintentos y datos livianos para conexiones flojas.

La música que suena nunca depende de internet (se baja y decodifica antes). Esto cuida que bajar temas y buscar pedidos
no trabe nada cuando el wifi es lento o se corta: pocos datos, tiempos máximos y reintentos.
"""
import socket
import threading
import time

MODES = ("auto", "normal", "saver", "offline")   # automático (recomendado) / siempre calidad normal / siempre ahorro de datos / sin internet (solo lo ya bajado)
SLOW_KBPS = 2000                           # por debajo de ~2 Mbit/s en las bajadas, el modo automático pasa a ahorro
FAIL_WINDOW = 300                          # segundos que cuentan las fallas recientes

FMT_NORMAL = "bestaudio/best"
FMT_SAVER = "bestaudio[abr<=70]/worstaudio/worst"      # ~50-70 kbps: 2 o 3 veces menos datos que la calidad normal

_S = {"mode": "auto", "kbps": None, "fails": [], "was_slow": False, "cookies": "", "cookie_problem": ""}
_lock = threading.Lock()
_NET = {"ok": None, "t": 0.0, "busy": False, "bad": 0, "was_off": False}


def set_mode(mode):
    _S["mode"] = mode if mode in MODES else "auto"


def get_mode():
    return _S["mode"]


def record_speed(nbytes, secs):
    """Registra una bajada terminada (solo cuenta si fue de tamaño razonable). Promedio móvil en kbit/s."""
    if nbytes < 300_000 or secs <= 0.5:
        return
    kbps = nbytes * 8 / 1000.0 / secs
    with _lock:
        old = _S["kbps"]
        _S["kbps"] = kbps if old is None else old * 0.4 + kbps * 0.6


def record_fail():
    with _lock:
        _S["fails"] = [t for t in _S["fails"] if time.time() - t < FAIL_WINDOW] + [time.time()]


def record_ok():
    with _lock:
        _S["fails"] = []


def kbps():
    return _S["kbps"]


def slow():
    """True si conviene gastar poco: modo ahorro, o automático con bajadas lentas / fallas recientes."""
    m = _S["mode"]
    if m == "saver":
        return True
    if m == "normal":
        return False
    with _lock:
        recent = [t for t in _S["fails"] if time.time() - t < FAIL_WINDOW]
        return (_S["kbps"] is not None and _S["kbps"] < SLOW_KBPS) or len(recent) >= 2


def changed():
    """True una sola vez cuando el modo efectivo cambia (para avisar en el registro)."""
    now = slow()
    if now != _S["was_slow"]:
        _S["was_slow"] = now
        return True
    return False


def audio_format():
    return FMT_SAVER if slow() else FMT_NORMAL


def thumb(vid):
    """Miniatura de YouTube: la chica (120x90, ~3 KB) cuando la conexión es floja, la mediana (~12 KB) si no."""
    return "https://i.ytimg.com/vi/%s/%s.jpg" % (vid, "default" if slow() else "mqdefault")


BROWSERS = ("firefox", "chrome", "edge", "brave")


def set_cookies(spec):
    """Sesión de YouTube del usuario, para playlists privadas o cuando YouTube pide confirmar que no sos un robot.
    spec: "" (ninguna), un navegador (firefox, chrome, edge, brave) o "file:RUTA" (un cookies.txt). Solo se usa de forma local."""
    _S["cookies"] = spec if isinstance(spec, str) and (spec in BROWSERS or spec.startswith("file:")) else ""
    _S["cookie_problem"] = ""


def get_cookies():
    return _S["cookies"]


def cookie_problem():
    """Texto del último problema al leer las cookies (o ''), para avisarle al usuario."""
    return _S["cookie_problem"]


def _cookie_opts():
    c = _S["cookies"]
    if c in BROWSERS:
        return {"cookiesfrombrowser": (c,)}
    if c.startswith("file:"):
        return {"cookiefile": c[5:]}
    return {}


def make_ydl(yt_dlp, opts):
    """yt_dlp.YoutubeDL con las cookies elegidas; si no se pueden leer (navegador abierto, cifrado nuevo de Chrome...) sigue sin ellas."""
    o = {**opts, **_cookie_opts()}
    try:
        return yt_dlp.YoutubeDL(o)
    except Exception as ex:
        if len(o) == len(opts):
            raise
        _S["cookie_problem"] = str(ex).replace("ERROR: ", "")[:160]
        return yt_dlp.YoutubeDL(opts)


def ydl_opts(interactive=False):
    """Tiempos y reintentos para yt-dlp. interactive=True (búsquedas de invitados) falla rápido: el celular no espera 2 minutos."""
    if interactive:
        return {"socket_timeout": 12, "retries": 1, "extractor_retries": 1}
    return {"socket_timeout": 20, "retries": 5, "fragment_retries": 8, "extractor_retries": 2, "concurrent_fragment_downloads": 1}


def internet_ok():
    """True/False según si hay internet (se prueba en segundo plano cada 20 s); None si todavía no se sabe.
    En modo «sin internet» siempre es False y no se hace ninguna conexión. Con la conexión andando, una sola prueba fallida no alcanza:
    se necesitan dos seguidas para darla por caída (así un tropiezo de unos segundos no pasa el programa a offline)."""
    if _S["mode"] == "offline":
        return False
    def probe():
        ok = False
        for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
            try:
                socket.create_connection((host, port), timeout=2).close()
                ok = True
                break
            except Exception:
                pass
        if ok:
            _NET.update(ok=True, bad=0)
        else:
            _NET["bad"] += 1
            if _NET["ok"] is None or _NET["bad"] >= 2:
                _NET["ok"] = False
        _NET.update(t=time.time(), busy=False)
    if time.time() - _NET["t"] > 20 and not _NET["busy"]:
        _NET["busy"] = True
        threading.Thread(target=probe, daemon=True).start()
    return _NET["ok"]


def offline():
    """True si no hay internet: elegido a mano (modo «sin internet») o detectado. Entonces solo suena lo que ya está bajado."""
    return _S["mode"] == "offline" or internet_ok() is False


def offline_changed():
    """True una sola vez cada vez que el programa pasa a offline o vuelve a estar en línea (para avisar en el registro)."""
    now = offline()
    if now != _NET["was_off"]:
        _NET["was_off"] = now
        return True
    return False
