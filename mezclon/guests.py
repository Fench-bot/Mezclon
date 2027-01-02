# -*- coding: utf-8 -*-
"""Mezclón - pedidos de invitados (beta).

Mientras dura una sesión, la notebook levanta un mini servidor web en la red local. Los invitados escanean un QR,
buscan un tema (o pegan un link de YouTube) desde el celular y el pedido queda esperando a que el DJ lo apruebe,
desde la notebook o desde un link de administrador. Nada de esto sale a internet: el servidor solo acepta
conexiones de redes privadas y cada sesión tiene links nuevos que dejan de servir al detener.

Copyright (c) 2026 Nzzo (https://github.com/Fench-bot/mezclon). Licencia PolyForm Noncommercial 1.0.0.
"""
from . import i18n
from .i18n import tr
from . import net
import os
import re
import json
import time
import socket
import secrets
import threading
import subprocess
import ipaddress
import unicodedata
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# Duración máxima (en minutos) de un tema pedido, según el género de la sesión. Se puede cambiar en Configuración.
DEFAULT_MAX_MIN = {"bachata": 5, "cumbia": 5, "cuarteto": 5, "techengue": 5, "reggaeton": 5, "pop": 5,
                   "hiphop": 6, "balada": 6, "rock": 7, "salsa": 7, "general": 7, "electronica": 9}
MIN_SECS = 60                    # menos que esto no es una canción (shorts, intros)
MAX_PENDING_PER_IP = 3           # pedidos esperando aprobación por celular
MAX_PENDING_TOTAL = 40
SEARCH_CACHE_SECS = 900          # una búsqueda repetida se contesta sin internet durante 15 minutos
SEARCH_EVERY = 1.5               # segundos mínimos entre búsquedas del mismo celular
HEAT_WARNING = ("Con la tapa cerrada la notebook se ventila peor: dejala en un lugar con aire, "
                "sin apoyarla en telas, y mirá que no se caliente de más.")


# ---------------------------------------------------------------------------
# Búsqueda: solo versiones originales, de preferencia en audio
# ---------------------------------------------------------------------------
_BAD = re.compile(
    r"\b(live|en vivo|en directo|cover|covers|remix|mashup|karaoke|karaoké|instrumental|lyrics?|letra|"
    r"reaction|reacci[oó]n|tutorial|sped up|slowed|nightcore|8d|full album|[aá]lbum completo|playlist|"
    r"compilation|compilado|recopilaci[oó]n|mejores|[eé]xitos|top \d+|\d+ ?(hours?|horas?)|1 hora|una hora|"
    r"concert|concierto|acoustic|ac[uú]stic[oa]|reprise|bootleg|trailer|teaser|preview|avance|behind the scenes|"
    r"making of|entrevista|interview|rese[ñn]a|review)\b", re.I)
_VIDEO = re.compile(r"(official (music )?video|video oficial|videoclip|video clip|music video|\(video\)|\[video\]|"
                    r"clip oficial|\bm/?v\b)", re.I)
_AUDIO = re.compile(r"(official audio|audio oficial|\(audio\)|\[audio\]|\baudio\b|solo audio)", re.I)
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


NOTE_IMG = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='48' height='36'><rect width='48' height='36' fill='%23161b26'/>"
            "<text x='24' y='25' font-size='20' text-anchor='middle' fill='%2319e6ff'>%E2%99%AA</text></svg>")


def _norm(t):
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def _core(title):
    """Nombre del tema sin artista ni adornos, para reconocer el mismo tema subido varias veces."""
    t = (title or "").split(" - ")[-1]
    t = re.sub(r"[\(\[].*?[\)\]]", "", t)
    t = re.sub(r"\b(official|oficial|audio|video|hd|hq)\b", "", t, flags=re.I)
    return _norm(t)


def rank_results(query, entries, max_min):
    """Filtra y ordena resultados crudos de YouTube. Devuelve (lista, descartados_por_duración)."""
    q = (query or "").lower()
    out, too_long, best = [], 0, {}
    for idx, e in enumerate(entries):
        vid, title = e.get("id"), (e.get("title") or "").strip()
        if not vid or not _YT_ID.match(vid) or not title:
            continue
        dur = e.get("duration")
        dur = int(dur) if isinstance(dur, (int, float)) else None
        if dur is not None and dur < MIN_SECS:
            continue
        if dur is not None and dur > max_min * 60:
            too_long += 1
            continue
        probe = re.sub(r"original mix", "", title, flags=re.I)
        if any(m.group(0).lower() not in q for m in _BAD.finditer(probe)):
            continue                                   # en vivo, cover, remix, mix, lyrics...: no es el original
        ch = (e.get("channel") or e.get("uploader") or "").strip()
        topic = ch.endswith(" - Topic")
        artist = _norm(title.split(" - ")[0]) if " - " in title else ""
        chan = _norm(re.sub(r"( - topic|vevo|official|oficial|music|records?|tv)", "", ch, flags=re.I))
        own = bool(artist and chan and len(chan) >= 3 and (artist in chan or chan in artist))
        score = 0.0
        score += 60 if topic else 0
        score += 35 if own else 0
        score += 25 if _AUDIO.search(title) else 0
        score += 10 if e.get("channel_is_verified") else 0
        score -= 30 if _VIDEO.search(title) else 0
        score -= 1.5 * idx                              # conserva algo del orden de relevancia de YouTube
        item = dict(id=vid, title=title, channel=ch.replace(" - Topic", ""), duration=dur,
                    thumb=net.thumb(vid), score=score,
                    video=bool(_VIDEO.search(title)))
        key = _core(title) or vid
        if key not in best or score > best[key]["score"]:
            best[key] = item
    out = sorted(best.values(), key=lambda r: -r["score"])
    return out[:8], too_long


def _yt_opts():
    return {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True,
            "noplaylist": True, **net.ydl_opts(interactive=True)}


def yt_search(query, n=12):
    import yt_dlp
    with net.make_ydl(yt_dlp, _yt_opts()) as ydl:
        r = ydl.extract_info("ytsearch%d:%s" % (n, query), download=False)
    return list((r or {}).get("entries") or [])


def yt_info(url):
    import yt_dlp
    o = _yt_opts()
    o["extract_flat"] = False
    with net.make_ydl(yt_dlp, o) as ydl:
        return ydl.extract_info(url, download=False)


def video_id_from_link(text):
    """Id de YouTube si el texto es un link de un video (youtube.com, youtu.be, music.youtube.com, shorts); si no, None."""
    from urllib.parse import urlparse, parse_qs
    try:
        u = urlparse(text.strip())
    except Exception:
        return None
    host = (u.netloc or "").lower()
    if "youtu" not in host:
        return None
    v = parse_qs(u.query).get("v")
    cand = v[0] if v else None
    if not cand:
        parts = [p for p in u.path.split("/") if p]
        if "youtu.be" in host and parts:
            cand = parts[0]
        elif len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            cand = parts[1]
    return cand if cand and _YT_ID.match(cand) else None


def is_playlist_link(text):
    from urllib.parse import urlparse
    try:
        u = urlparse(text.strip())
        return "youtu" in (u.netloc or "").lower() and u.path.rstrip("/").endswith("/playlist")
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Red local, QR y tapa cerrada
# ---------------------------------------------------------------------------
def is_private_ip(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        return a.is_private or a.is_loopback or a.is_link_local
    except Exception:
        return False


def local_ip():
    """IP de esta compu en la red local (la que usan los celulares) o None si no hay una privada."""
    cands = []
    for target in ("10.255.255.255", "192.168.255.255", "8.8.8.8"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.3)
            s.connect((target, 9))
            cands.append(s.getsockname()[0])
            s.close()
        except Exception:
            pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            cands.append(info[4][0])
    except Exception:
        pass
    for ip in cands:
        if is_private_ip(ip) and not ip.startswith("127.") and not ip.startswith("169.254."):
            return ip
    return None


def qr_matrix(text):
    """Matriz de módulos (lista de listas de bool) del QR de `text`, sin zona silenciosa."""
    import segno
    qr = segno.make(text, error="m", micro=False)
    return [[bool(c) for c in row] for row in qr.matrix]


def parse_power_values(text):
    """Los dos últimos valores hexadecimales de 8 dígitos que imprime `powercfg /query` son el índice actual en CA y en CC.
    Sirve en cualquier idioma de Windows."""
    vals = re.findall(r"0x([0-9a-fA-F]{8})", text or "")
    if len(vals) < 2:
        return None
    return int(vals[-2], 16), int(vals[-1], 16)


def _powercfg(*args):
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
    return subprocess.run(["powercfg", *args], capture_output=True, text=True, errors="ignore", timeout=20, **kw)


def lid_mode_on(data_dir):
    """Cierra la tapa = no hacer nada (se restaura con lid_mode_off). Devuelve (ok, mensaje)."""
    if os.name != "nt":
        return False, tr("El modo tapa cerrada solo existe en Windows")
    backup = os.path.join(data_dir, "lid_backup.json")
    try:
        if not os.path.exists(backup):                       # si ya hay copia es que quedó de antes: no la pisamos
            r = _powercfg("/query", "SCHEME_CURRENT", "SUB_BUTTONS", "LIDACTION")
            vals = parse_power_values(r.stdout)
            if r.returncode != 0 or vals is None:
                return False, tr("No pude leer la configuración de la tapa; la dejé como estaba")
            os.makedirs(data_dir, exist_ok=True)
            with open(backup, "w", encoding="utf8") as f:
                json.dump({"ac": vals[0], "dc": vals[1]}, f)
        for cmd in ("/setacvalueindex", "/setdcvalueindex"):
            _powercfg(cmd, "SCHEME_CURRENT", "SUB_BUTTONS", "LIDACTION", "0")
        _powercfg("/setactive", "SCHEME_CURRENT")
        return True, tr("Tapa cerrada sin suspender: activado")
    except Exception as ex:
        return False, tr("No pude activar el modo tapa cerrada: %s") % ex


def lid_mode_off(data_dir):
    """Devuelve la tapa a lo que el usuario tenía. No hace nada si no hay copia de seguridad."""
    backup = os.path.join(data_dir, "lid_backup.json")
    if os.name != "nt" or not os.path.exists(backup):
        return False
    try:
        with open(backup, encoding="utf8") as f:
            b = json.load(f)
        _powercfg("/setacvalueindex", "SCHEME_CURRENT", "SUB_BUTTONS", "LIDACTION", str(int(b["ac"])))
        _powercfg("/setdcvalueindex", "SCHEME_CURRENT", "SUB_BUTTONS", "LIDACTION", str(int(b["dc"])))
        _powercfg("/setactive", "SCHEME_CURRENT")
        os.remove(backup)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Sesión de invitados
# ---------------------------------------------------------------------------
NTFY_BASE = os.environ.get("MEZCLON_NTFY", "https://ntfy.sh")
_TOPIC = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def new_ntfy_topic():
    return "mezclon-" + secrets.token_urlsafe(9).replace("=", "")


def ntfy_push(topic, text):
    """Aviso al celular con ntfy (opcional). Devuelve True si el servidor lo aceptó."""
    if not _TOPIC.match(topic or ""):
        return False
    import urllib.request
    req = urllib.request.Request("%s/%s" % (NTFY_BASE.rstrip("/"), topic), data=text.encode("utf8"),
                                 headers={"Title": "Mezclon", "Tags": "musical_note", "Priority": "high"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


def info_text(info):
    """Texto de un video de YouTube que sirve para adivinar el género: etiquetas, género, tema, álbum (no la descripción)."""
    info = info or {}
    parts = [info.get("title") or "", info.get("channel") or info.get("uploader") or "", info.get("track") or "",
             info.get("album") or "", " ".join(str(x) for x in (info.get("genres") or [info.get("genre")] if info.get("genre") else [])),
             " ".join(str(x) for x in (info.get("tags") or [])[:25]),
             " ".join(str(x) for x in (info.get("categories") or []) if str(x).lower() != "music")]
    return " ".join(p for p in parts if p)


def clean_name(name):
    """Nombre de quien pide: sin caracteres raros, 2 a 24 letras."""
    n = re.sub(r"[^\w .'\-]", "", str(name or ""), flags=re.U)
    n = re.sub(r"\s+", " ", n).strip()[:24]
    return n if len(re.findall(r"\w", n, flags=re.U)) >= 2 else ""


def fmt_dur(s):
    if s is None:
        return "?"
    s = int(s)
    return "%d:%02d" % (s // 60, s % 60)


class _QuietServer(ThreadingHTTPServer):
    """Un celular que corta la conexión es normal: no se imprime como error. Los hilos no frenan el cierre."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass


class GuestSession:
    def __init__(self, get_max_min, on_approve, now_playing=lambda: "", skip=lambda: None,
                 search_fn=None, info_fn=None, get_genre=lambda: (None, ""), classify=lambda text: None,
                 genre_name=lambda k: k or "", on_new=lambda req: None, remote=None,
                 track_state=lambda e: ("", 0), is_open=lambda: True, get_message=lambda: "", name_required=lambda: True,
                 admin_add=None, admin_playlist=None, local_search=None, now_thumb=lambda: "", phone_lib=None):
        self.get_max_min = get_max_min          # () -> minutos máximos según el género de la sesión
        self.on_approve = on_approve            # (req) -> True si se agregó a la lista del DJ
        self.now_playing = now_playing
        self.skip = skip
        self.search_fn = search_fn or yt_search
        self.info_fn = info_fn or yt_info
        self.get_genre = get_genre              # () -> (clave, nombre) del género de la sesión; clave None = sin género
        self.classify = classify                # (texto) -> clave de género o None
        self.genre_name = genre_name
        self.on_new = on_new                    # (pedido) -> aviso al anfitrión cuando llega un pedido
        self.remote = remote                    # control remoto del DJ (solo para el link de administrador)
        self.track_state = track_state          # (entrada) -> (estado, minutos aprox.) para decirle al invitado
        self.is_open = is_open                  # ¿se aceptan pedidos?
        self.get_message = get_message          # mensaje del anfitrión para los invitados
        self.admin_add = admin_add              # (id, título, género|None, pasar_la_fiesta) -> True/False: agrega un tema desde el celular del DJ
        self.admin_playlist = admin_playlist    # (url, género|None, pasar_la_fiesta) -> agrega una playlist entera
        self.local_search = local_search        # (texto) -> [{id, title, duration}] de la lista del DJ: se usa para pedir temas cuando no hay internet
        self.now_thumb = now_thumb              # () -> portada del tema que suena (URL de YouTube) o ""
        self.phone_lib = phone_lib              # (listar, agregar, listas, cargar_lista) de la biblioteca de la PC, solo para el panel del DJ
        self.name_required = name_required      # ¿hay que poner el nombre para pedir? (Configuración > Invitados)
        self.guest_tok = secrets.token_urlsafe(12)
        self.admin_tok = secrets.token_urlsafe(18)
        self.lock = threading.RLock()
        self.reqs = {}                          # rid -> pedido
        self.scache = {}               # búsquedas recientes: clave -> (hora, resultados)
        self.results = {}                       # id de YouTube -> resultado que se le mostró a alguien
        self.last_search = {}
        self.misses = {}
        self.seq = 0
        self.srv = None
        self.port = None
        self.ip = None
        self.active = False

    # -- servidor
    def start(self):
        sess = self

        class H(_Handler):
            session = sess

        for port in range(8765, 8800):
            try:
                self.srv = _QuietServer(("0.0.0.0", port), H)
                self.port = port
                break
            except OSError:
                continue
        if self.srv is None:
            raise OSError(tr("No encontré un puerto libre para el servidor de invitados"))
        self.srv.daemon_threads = True
        self.ip = local_ip()
        self.active = True
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.3}, daemon=True).start()

    def stop(self):
        self.active = False
        srv, self.srv = self.srv, None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass

    def _base(self):
        return "http://%s:%d" % (self.ip or "127.0.0.1", self.port)

    @property
    def guest_url(self):
        return "%s/g/%s/" % (self._base(), self.guest_tok)

    @property
    def admin_url(self):
        return "%s/a/%s/" % (self._base(), self.admin_tok)

    # -- búsqueda
    # -- freno a quien prueba links al azar (adivinar el secreto del administrador)
    MISS_MAX, MISS_WINDOW, MISS_BLOCK = 20, 60.0, 120.0

    def miss(self, ip):
        now = time.time()
        with self.lock:
            n, t0, until = self.misses.get(ip, (0, now, 0.0))
            if now - t0 > self.MISS_WINDOW:
                n, t0 = 0, now
            n += 1
            if n >= self.MISS_MAX:
                until, n = now + self.MISS_BLOCK, 0
            self.misses[ip] = (n, t0, until)
            if len(self.misses) > 500:                       # no crece sin límite
                self.misses = {k: v for k, v in self.misses.items() if v[2] > now}

    def blocked(self, ip):
        with self.lock:
            return self.misses.get(ip, (0, 0.0, 0.0))[2] > time.time()

    def search(self, ip, q, admin=False):
        """Busca en YouTube. admin=True (panel del DJ): funciona aunque los pedidos estén cerrados y acepta links de playlists."""
        q = (q or "").strip()[:150]
        if not admin and not self.is_open():
            return dict(ok=False, msg=tr("Los pedidos están cerrados por ahora"))
        if len(q) < 2:
            return dict(ok=False, msg=tr("Escribí el nombre del tema o pegá un link"))
        if admin:
            ip = "admin"
        now = time.time()
        with self.lock:
            if now - self.last_search.get(ip, 0) < SEARCH_EVERY:
                return dict(ok=False, msg=tr("Esperá un segundo y probá de nuevo"))
            self.last_search[ip] = now
        if net.offline():
            return self._search_local(q, admin)
        mx = self.get_max_min()
        try:
            if re.match(r"https?://", q, re.I) and not video_id_from_link(q) and not is_playlist_link(q):
                return dict(ok=False, msg=tr("Solo se aceptan links de YouTube (Spotify no). Buscá el tema por nombre"))
            if is_playlist_link(q):
                if admin and not video_id_from_link(q):
                    return dict(ok=True, results=[], playlist=q, note=tr("Es una playlist: podés agregarla entera."))
                if not admin:
                    return dict(ok=False, msg=tr("Los links de playlists no se pueden pedir: pegá el link de un tema"))
            vid = video_id_from_link(q)
            if vid:
                info = self.info_fn("https://www.youtube.com/watch?v=" + vid) or {}
                entries = [dict(id=vid, title=info.get("title"), duration=info.get("duration"),
                                channel=info.get("channel") or info.get("uploader"),
                                channel_is_verified=info.get("channel_is_verified"))]
                res, too_long = [], 0
                e = entries[0]
                if e["duration"] is not None and e["duration"] > mx * 60:
                    too_long = 1
                elif e["duration"] is not None and e["duration"] < MIN_SECS:
                    pass
                elif e["title"]:
                    res = [dict(id=vid, title=e["title"], channel=(e["channel"] or "").replace(" - Topic", ""),
                                duration=e["duration"], thumb=net.thumb(vid),
                                score=0, video=False, meta=info_text(info), meta_done=True)]
            else:
                key = re.sub(r"\s+", " ", q.lower())
                with self.lock:
                    hit = self.scache.get(key)
                if hit is not None and time.time() - hit[0] < SEARCH_CACHE_SECS:
                    results = hit[1]                          # la misma búsqueda de hace un rato: no gasta internet
                else:
                    results = {}
                    errs = []
                    lite = net.slow()                         # conexión floja: una sola consulta y menos resultados

                    def run(qq):
                        try:
                            for e in self.search_fn(qq, 8 if lite else 12):
                                results.setdefault(e.get("id"), e)
                        except Exception as ex:
                            errs.append(ex)

                    ts = [threading.Thread(target=run, args=(qq,), daemon=True) for qq in ((q + " audio",) if lite else (q + " audio", q))]
                    for t in ts:
                        t.start()
                    for t in ts:
                        t.join(25)
                    if not results and errs:
                        net.record_fail()
                        return dict(ok=False, msg=tr("No pude buscar ahora (¿el equipo tiene internet?)"))
                    if not results:
                        return dict(ok=False, msg=tr("La búsqueda tardó demasiado, probá de nuevo"))
                    with self.lock:
                        if len(self.scache) > 60:
                            self.scache.clear()
                        self.scache[key] = (time.time(), dict(results))
                res, too_long = rank_results(q, list(results.values()), mx)
        except Exception:
            return dict(ok=False, msg=tr("No pude buscar ahora, probá de nuevo"))
        with self.lock:
            for r in res:
                self.results[r["id"]] = r
        note = ""
        if too_long:
            note = tr("Se descartaron %d resultado(s) por durar más de %d minutos.") % (too_long, mx)
        if not res:
            return dict(ok=True, results=[], note=note or tr("No encontré una versión original. Probá agregando el artista."))
        out = []
        for r in res:
            g = self._genre_of(r)
            out.append(dict(id=r["id"], title=r["title"], channel=r["channel"], dur=fmt_dur(r["duration"]),
                            thumb=r["thumb"], video=r["video"], other=self._other(g), genre=self.genre_name(g) if g else ""))
        return dict(ok=True, results=out, note=note)

    def _search_local(self, q, admin):
        """Sin internet no se puede buscar en YouTube: los invitados buscan entre los temas que ya están en la lista del DJ."""
        if admin or self.local_search is None:
            return dict(ok=False, msg=tr("Sin internet: no se puede buscar en YouTube. Solo suena la música que ya está en la lista."))
        try:
            found = self.local_search(q)[:12]
        except Exception:
            found = []
        res = []
        for f in found:
            res.append(dict(id=f["id"], title=f["title"], channel=tr("En la lista del DJ"), duration=f.get("duration"),
                            thumb=NOTE_IMG, score=0, video=False, meta="", meta_done=True, local=True))
        with self.lock:
            for r in res:
                self.results[r["id"]] = r
        note = tr("Sin internet: solo podés pedir temas que ya están en la lista del DJ.")
        if not res:
            return dict(ok=True, results=[], note=note + " " + tr("No encontré ese tema en la lista."))
        return dict(ok=True, results=[dict(id=r["id"], title=r["title"], channel=r["channel"], dur=fmt_dur(r["duration"]), thumb=r["thumb"],
                                           video=False, other=False, genre="") for r in res], note=note)

    def _genre_of(self, r):
        try:
            return self.classify("%s %s %s" % (r.get("title") or "", r.get("channel") or "", r.get("meta") or ""))
        except Exception:
            return None

    def _other(self, g):
        """True si el tema es de un género conocido y distinto al de la fiesta."""
        sk, _ = self.get_genre()
        return bool(g and sk and g != sk)

    # -- agregar temas desde el panel del DJ (sin pasar por la aprobación)
    def add_from_admin(self, vid, genre, switch):
        with self.lock:
            r = self.results.get(vid)
        if r is None or self.admin_add is None or r.get("local"):
            return dict(ok=False, msg=tr("Buscá el tema de nuevo y elegilo de la lista"))
        g = genre if genre and genre != "auto" else self._genre_of(r)
        try:
            added = self.admin_add(vid, r["title"], g, bool(switch))
        except Exception:
            added = False
        if added:
            return dict(ok=True, msg=tr("Agregado a la lista"))
        return dict(ok=False, msg=tr("Ese tema ya estaba en la lista"))

    def add_playlist_from_admin(self, url, genre, switch):
        if self.admin_playlist is None or not is_playlist_link(str(url)):
            return dict(ok=False, msg=tr("Pegá el link de una playlist de YouTube"))
        try:
            self.admin_playlist(str(url).strip()[:300], genre if genre and genre != "auto" else None, bool(switch))
        except Exception:
            return dict(ok=False, msg=tr("No pude agregar la playlist"))
        return dict(ok=True, msg=tr("Agregando la playlist; los temas van apareciendo en la lista"))

    # -- pedidos
    def request(self, ip, vid, name=""):
        if not self.is_open():
            return dict(ok=False, msg=tr("Los pedidos están cerrados por ahora"))
        name = clean_name(name)
        if not name and self.name_required():
            return dict(ok=False, msg=tr("Poné tu nombre para que el DJ sepa quién pidió"))
        with self.lock:
            r = self.results.get(vid)
            if r is None:
                return dict(ok=False, msg=tr("Buscá el tema de nuevo y elegilo de la lista"))
            for q in self.reqs.values():
                if q["id"] == vid and q["status"] in ("pendiente", "aceptado"):
                    return dict(ok=False, msg=tr("Ese tema ya fue pedido"))
            pend = [q for q in self.reqs.values() if q["status"] == "pendiente"]
            if len(pend) >= MAX_PENDING_TOTAL:
                return dict(ok=False, msg=tr("Hay muchos pedidos esperando. Probá en un rato"))
            if sum(1 for q in pend if q["ip"] == ip) >= MAX_PENDING_PER_IP:
                return dict(ok=False, msg=tr("Ya tenés %d pedidos esperando; esperá a que el DJ los revise") % MAX_PENDING_PER_IP)
            self.seq += 1
            rid = str(self.seq)
            g = self._genre_of(r)
            self.reqs[rid] = dict(rid=rid, id=vid, title=r["title"], channel=r["channel"], duration=r["duration"],
                                  ip=ip, status="pendiente", t=time.time(), genre=g, notified=False, name=name)
        threading.Thread(target=self._classify_and_notify, args=(rid, r), daemon=True).start()
        msg = tr("¡Pedido enviado! Cuando el DJ lo apruebe entra a la lista.")
        if self._other(g):
            _, sname = self.get_genre()
            msg += tr(" Ojo: parece %s y la fiesta va con %s; el DJ decide.") % (self.genre_name(g), sname)
        return dict(ok=True, msg=msg)

    def _classify_and_notify(self, rid, r):
        """Avisa al anfitrión enseguida (con el género que sale del título) y después, si la conexión lo permite,
        lo mejora con los datos completos del video (etiquetas, género)."""
        with self.lock:
            q = self.reqs.get(rid)
            snap = dict(q) if q is not None else None
            if q is not None:
                q["notified"] = True
        if snap is not None:
            snap["genre_label"] = self.genre_name(snap.get("genre")) if snap.get("genre") else ""
            try:
                self.on_new(snap)
            except Exception:
                pass
        if r.get("meta_done") or net.slow():
            return
        try:
            info = self.info_fn("https://www.youtube.com/watch?v=" + r["id"]) or {}
            r["meta"] = info_text(info)
            r["meta_done"] = True
            g = self._genre_of(r)
            with self.lock:
                q = self.reqs.get(rid)
                if q is not None and g:
                    q["genre"] = g
        except Exception:
            net.record_fail()

    def decide(self, rid, ok):
        with self.lock:
            q = self.reqs.get(str(rid))
            if q is None or q["status"] != "pendiente":
                return False
            q["status"] = "aceptado" if ok else "rechazado"
        if ok:
            try:
                added = self.on_approve(dict(q))
            except Exception:
                added = False
            with self.lock:
                if added is False:
                    q["status"] = "aceptado (ya estaba)"
                elif added is not True and added is not None:
                    q["entry"] = added
        return True

    # -- estado
    def _label(self, q):
        """Texto en vivo para el invitado: dónde está su pedido."""
        st = q["status"]
        if st == "pendiente":
            return tr("esperando al DJ"), ""
        if st == "rechazado":
            return tr("el DJ lo rechazó"), "no"
        if st.startswith("aceptado (ya"):
            return tr("ya estaba en la lista"), "ok"
        e = q.get("entry")
        try:
            s, mins = self.track_state(e) if e is not None else (tr("en lista"), 0)
        except Exception:
            s, mins = tr("en lista"), 0
        if s == "sonando":
            return tr("¡suena ahora!"), "ok"
        if s == "siguiente":
            return tr("es el próximo") + (tr(" (en unos %d min)") % mins if mins >= 2 else ""), "ok"
        if s == "tocada":
            return tr("ya sonó"), "ok"
        if s == "quitado":
            return tr("el DJ lo sacó de la lista"), "no"
        return (tr("aprobado · suena en unos %d min (aprox.)") % mins) if mins >= 2 else tr("aprobado · va a sonar pronto"), "ok"

    def state_guest(self, ip):
        with self.lock:
            qs = [q for q in self.reqs.values() if q["ip"] == ip][-8:]
            mine = []
            for q in qs:
                label, kind = self._label(q)
                mine.append(dict(title=q["title"], status=q["status"], label=label, kind=kind))
        sk, sname = self.get_genre()
        return dict(now=self.now_playing() or "", thumb=self.safe_thumb(), mine=mine, genre=sname if sk else "",
                    open=bool(self.is_open()), message=self.get_message() or "",
                    name_required=bool(self.name_required()))

    def safe_thumb(self):
        try:
            t = self.now_thumb() or ""
        except Exception:
            return ""
        return t if t.startswith("https://i.ytimg.com/") else ""

    # -- biblioteca y listas de la PC (panel del DJ)
    def lib_list(self, q):
        if self.phone_lib is None:
            return dict(ok=False, msg=tr("La biblioteca no está disponible"))
        rows = []
        for r in self.phone_lib[0](str(q or "")[:80]):
            rows.append(dict(id=r["id"], title=r["title"], bpm=r["bpm"], key=r["key"], dur=fmt_dur(r["dur"]) if r["dur"] else "",
                             offline=r["offline"], thumb="https://i.ytimg.com/vi/%s/default.jpg" % r["id"]))
        return dict(ok=True, items=rows)

    def lib_add(self, vid):
        if self.phone_lib is None or not re.fullmatch(r"[A-Za-z0-9_-]{11}", str(vid)):
            return dict(ok=False, msg=tr("No pude agregarlo, probá de nuevo"))
        try:
            ok = self.phone_lib[1](str(vid))
        except Exception:
            ok = False
        return dict(ok=ok, msg=tr("Agregado a la lista") if ok else tr("No pude agregarlo, probá de nuevo"))

    def lists_get(self):
        if self.phone_lib is None:
            return dict(ok=True, lists=[])
        return dict(ok=True, lists=self.phone_lib[2]())

    def list_load(self, name):
        if self.phone_lib is None:
            return dict(ok=False, msg=tr("No pude cargar la lista"))
        try:
            n = self.phone_lib[3](str(name)[:60])
        except Exception:
            n = 0
        return dict(ok=bool(n), msg=(tr("Cargué %d temas a la lista") % n) if n else tr("Esa lista no tiene temas para cargar"))

    def pending_list(self):
        with self.lock:
            out = [dict(q) for q in self.reqs.values() if q["status"] == "pendiente"]
        for q in out:
            q["genre_label"] = self.genre_name(q.get("genre")) if q.get("genre") else ""
            q["other"] = self._other(q.get("genre"))
        return out

    def state_admin(self):
        with self.lock:
            pend = [dict(rid=q["rid"], title=q["title"], channel=q["channel"], dur=fmt_dur(q["duration"]), name=q.get("name", ""),
                         genre=self.genre_name(q.get("genre")) if q.get("genre") else "", other=self._other(q.get("genre")),
                         ready=q.get("notified", False))
                    for q in self.reqs.values() if q["status"] == "pendiente"]
            done = [dict(title=q["title"], status=q["status"], name=q.get("name", "")) for q in self.reqs.values()
                    if q["status"] != "pendiente"][-10:]
        sk, sname = self.get_genre()
        out = dict(now=self.now_playing() or "", thumb=self.safe_thumb(), pending=pend, done=done, genre=sname if sk else "")
        if self.remote is not None:
            try:
                out["ctl"] = self.remote.status()
                out["queue"] = self.remote.queue()
            except Exception:
                pass
        return out

    def qr_payload(self):
        """El QR del link de invitados, para mostrarlo en el celular del administrador (solo con el link de administrador)."""
        url = self.guest_url
        return dict(url=url, qr=["".join("1" if c else "0" for c in row) for row in qr_matrix(url)])

    def counts(self):
        with self.lock:
            return sum(1 for q in self.reqs.values() if q["status"] == "pendiente"), len(self.reqs)


# ---------------------------------------------------------------------------
# Servidor HTTP
# ---------------------------------------------------------------------------
_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src https://i.ytimg.com data:; connect-src 'self'; base-uri 'none'; form-action 'none'")


class _Handler(BaseHTTPRequestHandler):
    session = None
    protocol_version = "HTTP/1.1"
    server_version = "Mezclon"
    timeout = 15

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _route(self, method):
        i18n.request_lang(i18n.lang_from_header(self.headers.get("Accept-Language"), i18n.get_lang()))
        try:
            return self._route2(method)
        finally:
            i18n.request_lang(None)

    def _route2(self, method):
        s = self.session
        ip = self.client_address[0]
        if not s.active or not is_private_ip(ip):          # solo la red local
            return self._send(403, "No")
        if s.blocked(ip):                                    # demasiados links equivocados seguidos: se frena un rato
            return self._send(429, tr("Esperá un momento"))
        m = re.match(r"^/([ga])/([A-Za-z0-9_-]+)(/.*)?$", self.path.split("?")[0])
        if not m:
            s.miss(ip)
            return self._send(404, tr("No encontrado"))
        role, tok, rest = m.group(1), m.group(2), m.group(3)
        good = s.guest_tok if role == "g" else s.admin_tok
        if not secrets.compare_digest(tok, good):
            s.miss(ip)
            return self._send(404, tr("No encontrado"))
        if rest is None:                                     # sin barra final: se agrega para que app.js cargue bien
            return self._send(302, "", extra={"Location": "/%s/%s/" % (role, tok)})
        rest = rest[1:]
        body = {}
        if method == "POST":
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0:
                return self._send(400, tr("Pedido inválido"))
            if n > 4096:
                return self._send(413, tr("Demasiado grande"))
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    body = {}
            except Exception:
                body = {}
        if rest == "":
            return self._send(200, i18n.translate_page("h" + role, GUEST_HTML if role == "g" else ADMIN_HTML, i18n.get_lang()))
        if rest == "app.js":
            return self._send(200, i18n.translate_page("j" + role, GUEST_JS if role == "g" else ADMIN_JS, i18n.get_lang()), "application/javascript; charset=utf-8")
        if role == "g":
            if rest == "api/search" and method == "POST":
                return self._json(s.search(ip, str(body.get("q", ""))))
            if rest == "api/request" and method == "POST":
                return self._json(s.request(ip, str(body.get("id", "")), str(body.get("name", ""))))
            if rest == "api/state":
                return self._json(s.state_guest(ip))
        else:
            if rest == "api/state":
                return self._json(s.state_admin())
            if rest == "api/decide" and method == "POST":
                return self._json(dict(ok=s.decide(str(body.get("rid", "")), bool(body.get("ok")))))
            if rest == "api/asearch" and method == "POST":
                return self._json(s.search(ip, str(body.get("q", "")), admin=True))
            if rest == "api/aadd" and method == "POST":
                return self._json(s.add_from_admin(str(body.get("id", ""))[:20], str(body.get("genre", ""))[:20], body.get("switch")))
            if rest == "api/aplaylist" and method == "POST":
                return self._json(s.add_playlist_from_admin(str(body.get("url", "")), str(body.get("genre", ""))[:20], body.get("switch")))
            if rest == "api/blist" and method == "POST":
                return self._json(s.lib_list(body.get("q", "")))
            if rest == "api/badd" and method == "POST":
                return self._json(s.lib_add(body.get("id", "")))
            if rest == "api/lists":
                return self._json(s.lists_get())
            if rest == "api/lload" and method == "POST":
                return self._json(s.list_load(body.get("name", "")))
            if rest == "api/qr":
                return self._json(s.qr_payload())
            if rest == "api/skip" and method == "POST":
                try:
                    s.skip()
                except Exception:
                    pass
                return self._json(dict(ok=True))
            if rest == "api/ctl" and method == "POST" and s.remote is not None:
                v = body.get("v")
                if not isinstance(v, (str, int, float, bool, type(None))):
                    v = None
                return self._json(s.remote.act(str(body.get("a", ""))[:20], v))
        return self._send(404, tr("No encontrado"))

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")


# ---------------------------------------------------------------------------
# Páginas del celular (oscuras, como el programa)
# ---------------------------------------------------------------------------
_CSS = """
:root{color-scheme:dark light;--bg:#0d0f15;--panel:#171a23;--panel2:#212633;--line:#262c3b;--txt:#eef1f7;--dim:#8a93a8;--c1:#19e6ff;--c2:#ff3bd4;--ok:#5be38a;--bad:#ff6b6b;--onc:#06222a;--tip:#1b2030;--warnbg:#4a3320;--warn:#ffc98a;--chipbg:#26304a;--chip:#9fe9ff}
@media (prefers-color-scheme:light){:root{--bg:#f3f5fa;--panel:#fff;--panel2:#e9edf5;--line:#dde2ee;--txt:#141824;--dim:#586178;--c1:#00a3bd;--c2:#cc1596;--ok:#16863f;--bad:#c93232;--onc:#fff;--tip:#eaf0fb;--warnbg:#fde9d3;--warn:#8a4a00;--chipbg:#dff3f8;--chip:#06566a}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}body{margin:0;background:var(--bg);color:var(--txt);font:16px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding-bottom:calc(138px + env(safe-area-inset-bottom))}
header.top{position:sticky;top:0;z-index:5;background:var(--bg)}header.top .in{max-width:620px;margin:0 auto;padding:12px 16px 8px;display:flex;align-items:center;justify-content:space-between;gap:10px}
.logo{font-weight:800;letter-spacing:1.5px;font-size:18px}.logo b{color:var(--c1)}.logo small{color:var(--dim);font-weight:600;letter-spacing:0;font-size:13px;margin-left:8px}
.strip{height:3px;background:linear-gradient(90deg,var(--c1),var(--c2))}
main{max-width:620px;margin:0 auto;padding:12px 16px}h1{font-size:22px;margin:4px 0 2px}h1 b{color:var(--c1)}
.sub{color:var(--dim);font-size:14px;margin:0 0 14px}h2{font-size:13px;color:var(--dim);margin:18px 0 8px;font-weight:700;letter-spacing:.6px;text-transform:uppercase}
.pg{display:none}.pg.on{display:block}ul{list-style:none;margin:0;padding:0}
form{display:flex;gap:8px;margin-bottom:8px}input,select{min-width:0;background:var(--panel);border:1px solid var(--line);border-radius:999px;color:var(--txt);padding:12px 16px;font-size:16px}
form input{flex:1}select{width:100%;border-radius:12px}input[type=range]{width:100%;padding:0;border:0;background:none}input[type=checkbox]{width:22px;height:22px;padding:0;flex:none}
button{background:var(--c1);color:var(--onc);border:0;border-radius:999px;padding:10px 16px;font-size:15px;font-weight:700;font-family:inherit}
button:active{transform:scale(.97)}button:disabled{opacity:.45}button.no{background:var(--panel2);color:var(--bad)}button.sec{background:var(--panel2);color:var(--txt)}button.red{background:#c0392b;color:#fff}button.on{outline:2px solid var(--c2)}nav.nav button.on,.seg button.on{outline:0}input[type=range],input[type=checkbox]{accent-color:var(--c1)}
.msg{min-height:22px;font-size:14px;margin:6px 0 10px;color:var(--dim)}
li.r{display:flex;gap:12px;align-items:center;background:var(--panel);border-radius:16px;padding:8px;margin-bottom:10px}
.cov{position:relative;width:112px;height:63px;flex:none;border-radius:11px;overflow:hidden;background:linear-gradient(135deg,var(--c1),var(--c2));opacity:.95}.cov img{width:100%;height:100%;object-fit:cover;display:block}
.cov i{position:absolute;right:4px;bottom:4px;background:rgba(0,0,0,.78);color:#fff;font-style:normal;font-size:11px;font-weight:700;padding:1px 6px;border-radius:6px}
.t{flex:1;min-width:0}.t div{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.t .a{font-weight:700}.t .b{color:var(--dim);font-size:13px}
.chip{display:inline-block;font-size:12px;border-radius:99px;padding:1px 9px;background:var(--chipbg);color:var(--chip);margin-left:6px;white-space:nowrap}.chip.warn{background:var(--warnbg);color:var(--warn)}
li.m{display:flex;justify-content:space-between;align-items:center;gap:10px;background:var(--panel);border-radius:14px;padding:12px 14px;margin-bottom:8px;font-size:15px}
li.m span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}.st{font-size:13px;color:var(--dim);flex:none;text-align:right}.st.ok{color:var(--ok)}.st.no{color:var(--bad)}
.tip{background:var(--tip);border-left:3px solid var(--c2);border-radius:10px;padding:9px 12px;margin:0 0 12px;font-size:14px}.tip b{color:var(--c2)}
.card{background:var(--panel);border-radius:16px;padding:12px 14px;margin-bottom:10px}.card .t{margin-bottom:6px}.card .t div{white-space:normal}
.row{display:flex;gap:8px;margin-top:8px}.row>*{flex:1}.row input{flex:1}
.ctl{background:var(--panel);border-radius:16px;padding:12px 14px;margin-bottom:10px}.ctl label{display:block;color:var(--dim);font-size:13px;margin-bottom:6px}
.sw{display:flex;justify-content:space-between;align-items:center}.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:10px 0}.grid button{padding:15px 8px;border-radius:16px}
.bar{height:6px;background:var(--panel2);border-radius:99px;overflow:hidden;margin:10px 0 6px}.bar i{display:block;height:100%;background:linear-gradient(90deg,var(--c1),var(--c2));width:0}
.big{display:flex;gap:14px;align-items:center;background:var(--panel);border-radius:18px;padding:12px;margin-bottom:10px}.big .cov{width:128px;height:128px;border-radius:14px}.big .t{white-space:normal}.big .t .a{white-space:normal;font-size:17px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.chips span{background:var(--panel2);border-radius:99px;padding:3px 11px;font-size:13px}.err{color:var(--bad);font-size:13px}
.seg{display:flex;gap:6px;background:var(--panel);border-radius:999px;padding:4px;margin:6px 0 12px}.seg button{flex:1;background:none;color:var(--dim);padding:8px 4px}.seg button.on{background:var(--c1);color:var(--onc);outline:0}
li.q{display:flex;align-items:center;gap:6px;background:var(--panel);border-radius:14px;padding:8px 10px;margin-bottom:8px}li.q .t .b{font-size:12px}li.q button{padding:7px 10px;font-size:14px;background:var(--panel2);color:var(--txt);border-radius:10px}
li.q.now2{border:1px solid var(--c1)}li.q.nx{border:1px solid var(--c2)}li.q.mu .a{text-decoration:line-through;opacity:.55}li.q button.on{outline:2px solid var(--c2)}
.qrbox{background:#fff;border-radius:16px;padding:8px;display:flex;justify-content:center;margin:6px 0 12px}.qrbox canvas{max-width:100%;height:auto;image-rendering:pixelated}
.bell{float:right;padding:6px 12px;font-size:13px}.badge{background:var(--c2);color:#fff;border-radius:99px;font-size:11px;padding:0 7px;margin-left:4px;font-weight:700}
.mini{position:fixed;left:8px;right:8px;bottom:calc(60px + env(safe-area-inset-bottom));max-width:604px;margin:0 auto;z-index:6;background:var(--panel2);border-radius:16px;display:flex;align-items:center;gap:10px;padding:6px 10px 8px 6px;box-shadow:0 6px 22px rgba(0,0,0,.32);overflow:hidden}
.mini .cov{width:46px;height:46px;border-radius:10px}.mini .t .a{font-size:14px}.mini .t .b{font-size:12px}.mini button{padding:8px 12px;background:var(--panel);color:var(--txt)}
.mini .pr{position:absolute;left:0;bottom:0;height:3px;background:linear-gradient(90deg,var(--c1),var(--c2));width:0}
.eq{display:flex;gap:2px;align-items:flex-end;height:16px;flex:none}.eq i{width:3px;height:4px;background:var(--c1);border-radius:2px;animation:eq 1s infinite ease-in-out}.eq i:nth-child(2){animation-delay:.25s}.eq i:nth-child(3){animation-delay:.5s}
.eq.off i{animation:none}@keyframes eq{0%,100%{height:4px}50%{height:16px}}@media (prefers-reduced-motion:reduce){.eq i{animation:none;height:9px}}
nav.nav{position:fixed;left:0;right:0;bottom:0;z-index:7;background:var(--panel);border-top:1px solid var(--line);display:flex;padding-bottom:env(safe-area-inset-bottom)}
nav.nav button{flex:1;background:none;color:var(--dim);border-radius:0;padding:8px 2px 7px;font-size:11px;font-weight:700;display:flex;flex-direction:column;align-items:center;gap:1px}
nav.nav button b{font-size:19px;line-height:1.1}nav.nav button.on{color:var(--c1)}
.offb{position:sticky;top:0;z-index:9;background:#c0392b;color:#fff;padding:9px 14px;text-align:center;font-weight:600;font-size:.9rem}body.off main{opacity:.4;pointer-events:none}
"""

GUEST_HTML = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="robots" content="noindex"><meta name="color-scheme" content="dark light">
<title>Pedí tu tema</title><style>%s</style></head><body><div class="offb" id="off" hidden></div>
<header class="top"><div class="in"><div class="logo">MEZCL<b>Ó</b>N<small>Pedí tu tema</small></div><span class="chip" id="gchip" hidden></span></div><div class="strip"></div></header>
<main>
<section class="pg on" id="p_ped">
<p class="sub">Buscá por nombre o pegá un link de YouTube. El DJ lo revisa y, si va con la fiesta, entra a la lista.</p>
<div class="tip" id="closed" hidden></div><div class="tip" id="note" hidden></div><div class="tip" id="tip" hidden></div>
<input id="name" maxlength="24" placeholder="Tu nombre (obligatorio)" autocomplete="nickname" style="margin-bottom:8px;width:100%%">
<form id="f"><input id="q" placeholder="Artista - tema, o link de YouTube" autocomplete="off" enterkeyhint="search"><button id="go">Buscar</button></form>
<div class="msg" id="msg"></div><ul id="res"></ul>
</section>
<section class="pg" id="p_mine"><h2>Tus pedidos</h2><ul id="mine"></ul></section>
</main>
<div class="mini"><div class="cov"><img id="mcv" alt="" referrerpolicy="no-referrer" hidden></div><div class="t"><div class="b">Ahora suena</div><div class="a" id="now">...</div></div><div class="eq off" id="eq"><i></i><i></i><i></i></div></div>
<nav class="nav"><button id="n_ped" class="on"><b>🔎</b>Pedir</button><button id="n_mine"><b>🎵</b>Mis pedidos<span class="badge" id="mbadge" hidden></span></button></nav>
<script src="app.js"></script></body></html>""" % _CSS

GUEST_JS = r"""
let NAMEREQ = true;
const base = location.pathname.replace(/\/$/, '') + '/';
const $ = id => document.getElementById(id);
let fails = 0;
function link(ok) {
  fails = ok ? 0 : fails + 1;
  const down = fails >= 2, off = $('off');
  off.hidden = !down; document.body.classList.toggle('off', down);
  if (down) off.textContent = 'Sin conexión con la notebook, reintentando… Si la fiesta terminó, ya no hace falta esta página.';
}
async function fetchT(url, o) {
  const c = new AbortController(), t = setTimeout(() => c.abort(), 6000);
  try { return await fetch(url, Object.assign({signal: c.signal}, o)); } finally { clearTimeout(t); }
}
async function api(path, body) {
  const o = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  const r = await fetchT(base + path, o);
  if (!r.ok) throw new Error(r.status);
  const t = await r.text();
  if (path === 'api/state' && body === undefined) { if (t === STX) return SAME; STX = t; } 
  return JSON.parse(t);
}
let STX = ''; const SAME = {same: true};
function div(cls, text) { const d = document.createElement('div'); if (cls) d.className = cls; d.textContent = text; return d; }
function say(t) { $('msg').textContent = t || ''; }
function go(p) {
  for (const k of ['ped', 'mine']) { $('p_' + k).classList.toggle('on', k === p); $('n_' + k).classList.toggle('on', k === p); }
  window.scrollTo(0, 0);
}
$('n_ped').onclick = () => go('ped'); $('n_mine').onclick = () => go('mine');
function cover(src, dur) {
  const c = div('cov', ''); const img = document.createElement('img'); img.src = src || ''; img.alt = ''; img.referrerPolicy = 'no-referrer'; img.loading = 'lazy';
  img.onerror = () => { img.remove(); }; c.appendChild(img);
  if (dur) { const i = document.createElement('i'); i.textContent = dur; c.appendChild(i); }
  return c;
}
$('f').addEventListener('submit', async ev => {
  ev.preventDefault();
  const q = $('q').value.trim(); if (!q) return;
  $('go').disabled = true; say('Buscando...'); $('res').textContent = '';
  try {
    const j = await api('api/search', {q});
    if (!j.ok) { say(j.msg); return; }
    say(j.note || (j.results.length ? 'Elegí cuál es:' : ''));
    j.results.forEach(r => {
      const li = document.createElement('li'); li.className = 'r';
      const t = document.createElement('div'); t.className = 't';
      t.appendChild(div('a', r.title)); const bb = div('b', r.channel + (r.video ? ' · videoclip' : ' · audio'));
      if (r.genre) { const c = document.createElement('span'); c.className = 'chip' + (r.other ? ' warn' : ''); c.textContent = r.genre; bb.appendChild(c); }
      t.appendChild(bb);
      const b = document.createElement('button'); b.textContent = 'Pedir';
      b.onclick = async () => {
        b.disabled = true;
        const nm = $('name').value.trim();
        if (nm.length < 2 && (nm.length || NAMEREQ)) { say('Poné tu nombre para que el DJ sepa quién pidió'); $('name').focus(); b.disabled = false; return; }
        try { localStorage.setItem('mz_name', nm); } catch (e) {}
        try { const k = await api('api/request', {id: r.id, name: nm}); say(k.msg); if (k.ok) { b.textContent = '✓'; setTimeout(() => go('mine'), 900); } else b.disabled = false; }
        catch (e) { say('No se pudo enviar, probá de nuevo'); b.disabled = false; }
        poll();
      };
      li.append(cover(r.thumb, r.dur), t, b); $('res').appendChild(li);
    });
  } catch (e) { say('No se pudo conectar con el DJ'); }
  finally { $('go').disabled = false; }
});
try { $('name').value = localStorage.getItem('mz_name') || ''; } catch (e) {}
async function poll() {
  try {
    const j = await api('api/state');
    if (j === SAME) { link(true); return; }
    $('now').textContent = j.now || '—';
    const mc = $('mcv'); mc.onerror = () => { mc.hidden = true; }; if (j.thumb) { if (mc.getAttribute('src') !== j.thumb) mc.src = j.thumb; mc.hidden = false; } else mc.hidden = true;
    $('eq').classList.toggle('off', !j.now);
    NAMEREQ = j.name_required !== false; $('name').placeholder = NAMEREQ ? 'Tu nombre (obligatorio)' : 'Tu nombre (opcional)';
    const cl = $('closed'); cl.hidden = j.open; cl.textContent = j.open ? '' : 'Los pedidos están cerrados por ahora.';
    const nt = $('note'); nt.hidden = !j.message; nt.textContent = j.message || '';
    const tip = $('tip'), gc = $('gchip');
    if (j.genre) { tip.hidden = false; tip.textContent = ''; const b = document.createElement('b'); b.textContent = j.genre;
      tip.append('Hoy va con ', b, ': pedí temas de ese estilo y es más fácil que entren. Si es de otro género, el DJ decide.'); $('q').placeholder = 'Un tema de ' + j.genre + ', o link de YouTube';
      gc.hidden = false; gc.textContent = j.genre; }
    else { tip.hidden = true; gc.hidden = true; }
    const ul = $('mine'); ul.textContent = '';
    const mb = $('mbadge'); mb.hidden = !j.mine.length; mb.textContent = j.mine.length;
    if (!j.mine.length) { const li = document.createElement('li'); li.className = 'm'; li.textContent = 'Todavía no pediste nada'; ul.appendChild(li); }
    j.mine.slice().reverse().forEach(m => {
      const li = document.createElement('li'); li.className = 'm';
      const a = document.createElement('span'); a.textContent = m.title;
      const s = document.createElement('span'); s.className = 'st ' + (m.kind || '');
      s.textContent = m.label;
      li.append(a, s); ul.appendChild(li);
    });
    link(true);
  } catch (e) { link(false); }
}
let PT = null, QUIET = 0;
async function loop() {
  clearTimeout(PT); if (document.hidden) return;
  const before = STX; await poll(); QUIET = STX === before ? Math.min(QUIET + 1, 4) : 0;
  PT = setTimeout(loop, 4000 * (1 + QUIET * 0.5));
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) loop(); });
loop();
"""

ADMIN_HTML = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="robots" content="noindex"><meta name="color-scheme" content="dark light">
<title>Panel del DJ</title><style>%s</style></head><body><div class="offb" id="off" hidden></div>
<header class="top"><div class="in"><div class="logo">MEZCL<b>Ó</b>N<small>Panel del DJ</small></div><span class="chip" id="gchip" hidden></span></div><div class="strip"></div></header>
<main>
<section class="pg on" id="p_ctl">
<div class="big"><div class="cov"><img id="bcv" alt="" referrerpolicy="no-referrer" hidden></div><div class="t"><div class="b">Sonando</div><div class="a" id="now" style="font-weight:700">—</div>
<div class="bar"><i id="prog"></i></div><div class="st" id="left"></div><div class="st" id="nxt"></div></div></div>
<div class="grid"><button id="b_pause" class="sec">⏯ Pausar</button><button id="b_mix" class="sec">⏭ Mezclar ya</button>
<button id="b_skip" class="sec">⤼ Saltar el próximo</button><button id="b_panic" class="red">🛑 Pausa de emergencia</button></div>
<div class="ctl"><label>Volumen <b id="volv"></b></label><input type="range" id="vol" min="0" max="100" step="1"></div>
<div class="ctl"><label>Género de la fiesta</label><select id="genre"></select></div>
<div class="ctl"><div class="sw"><span>Pedidos de invitados abiertos</span><input type="checkbox" id="open"></div></div>
<div class="ctl"><label>Mensaje para los invitados</label><div class="row"><input id="msg" maxlength="120" placeholder="Ej: Barra abierta hasta las 3" style="border-radius:12px"><button id="msgb" style="flex:none">Enviar</button></div></div>
<div class="ctl"><label>Botonera</label><div class="grid" id="fxs"></div></div>
<div class="chips" id="chips"></div><div class="err" id="errs"></div>
</section>

<section class="pg" id="p_ped">
<div class="tip" id="gen" hidden></div><button class="sec bell" id="bell">🔔 Activar avisos</button>
<h2>Pedidos esperando</h2><div id="pend"></div><h2>Últimos</h2><ul id="done"></ul>
</section>

<section class="pg" id="p_lis"><p class="sub">▲ ▼ ordenan la fila · ⏭ lo pone como siguiente · ★ favorito · 🔇 silenciar · ✕ sacar. Los que no están en la fila los elige el DJ.</p><ul id="q"></ul></section>

<section class="pg" id="p_add">
<div class="seg"><button id="s_yt" class="on">YouTube</button><button id="s_lib">Biblioteca</button><button id="s_lst">Listas</button></div>
<div class="msg" id="amsg"></div>
<div id="a_yt"><p class="sub">Buscá un tema o pegá un link (de un tema o de una playlist) y agregalo directo a la lista, sin esperar pedidos.</p>
<form id="af"><input id="aq" maxlength="150" placeholder="Nombre del tema, artista o link" autocomplete="off"><button id="ago">Buscar</button></form>
<div class="ctl"><label>Género de lo que agregues</label><select id="agenre"></select>
<div class="sw" style="margin-top:8px"><span>Pasar la fiesta a ese género</span><input type="checkbox" id="aswitch"></div></div><ul id="ares"></ul></div>
<div id="a_lib" hidden><p class="sub">Los temas de tu biblioteca de Mezclón en la compu.</p>
<form onsubmit="return false"><input id="lq" maxlength="80" placeholder="Filtrar por título" autocomplete="off"></form><ul id="lres"></ul></div>
<div id="a_lst" hidden><p class="sub">Tus listas guardadas. «Cargar» las suma al final de la lista que suena.</p><ul id="lsts"></ul></div>
</section>

<section class="pg" id="p_qr"><p class="sub">Mostrale este QR a los invitados: lo escanean con la cámara del celular y entran a pedir temas.</p>
<div class="qrbox"><canvas id="qrc" width="10" height="10"></canvas></div><div class="msg" id="qmsg"></div>
<div class="tip" id="qurl" style="word-break:break-all;user-select:all"></div><button class="sec" id="qcopy">Copiar link</button></section>
</main>
<div class="mini"><div class="cov"><img id="mcv" alt="" referrerpolicy="no-referrer" hidden></div><div class="t"><div class="a" id="mnow">—</div><div class="b" id="mleft"></div></div><div class="eq off" id="eq"><i></i><i></i><i></i></div><button id="m_pause">⏯</button><button id="m_mix">⏭</button><div class="pr" id="mpr"></div></div>
<nav class="nav"><button id="n_ctl" class="on"><b>🎧</b>Sonando</button><button id="n_ped"><b>📥</b>Pedidos<span class="badge" id="badge" hidden></span></button><button id="n_lis"><b>🎵</b>Lista</button><button id="n_add"><b>➕</b>Agregar</button><button id="n_qr"><b>🔳</b>QR</button></nav>
<script src="app.js"></script></body></html>""" % _CSS

ADMIN_JS = r"""
const base = location.pathname.replace(/\/$/, '') + '/';
const $ = id => document.getElementById(id);
let fails = 0;
function link(ok) {
  fails = ok ? 0 : fails + 1;
  const down = fails >= 2, off = $('off');
  off.hidden = !down; document.body.classList.toggle('off', down);
  if (down) off.textContent = 'Sin conexión con la notebook, reintentando… Si la fiesta terminó, ya no hace falta esta página.';
}
async function fetchT(url, o) {
  const c = new AbortController(), t = setTimeout(() => c.abort(), 6000);
  try { return await fetch(url, Object.assign({signal: c.signal}, o)); } finally { clearTimeout(t); }
}
async function api(path, body) {
  const o = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  const r = await fetchT(base + path, o);
  if (!r.ok) throw new Error(r.status);
  const t = await r.text();
  if (path === 'api/state' && body === undefined) { if (t === STX) return SAME; STX = t; } 
  return JSON.parse(t);
}
let STX = ''; const SAME = {same: true};
function div(cls, text) { const d = document.createElement('div'); if (cls) d.className = cls; d.textContent = text; return d; }
function mk(tag, text, cls) { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; }
function cover(src, dur) {
  const c = mk('div', '', 'cov'); const img = document.createElement('img'); img.src = src || ''; img.alt = ''; img.referrerPolicy = 'no-referrer'; img.loading = 'lazy';
  img.onerror = () => { img.remove(); }; c.appendChild(img);
  if (dur) c.appendChild(mk('i', dur));
  return c;
}
const fmt = s => Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
async function decide(rid, ok) { try { await api('api/decide', {rid, ok}); } catch (e) {} poll(); }
async function ctl(a, v) { try { await api('api/ctl', {a, v}); } catch (e) {} poll(); }
const TABS = [['n_ctl', 'p_ctl'], ['n_ped', 'p_ped'], ['n_lis', 'p_lis'], ['n_add', 'p_add'], ['n_qr', 'p_qr']];
for (const [t, p] of TABS) {
  $(t).onclick = () => { for (const [t2, p2] of TABS) { $(t2).classList.toggle('on', t2 === t); $(p2).classList.toggle('on', p2 === p); }
    window.scrollTo(0, 0); if (t === 'n_qr') loadQR(); if (t === 'n_add') showAdd(addMode); };
}
let qrUrl = '';
async function loadQR() {
  try {
    const j = await api('api/qr'); qrUrl = j.url; $('qurl').textContent = j.url; $('qmsg').textContent = '';
    const m = j.qr, n = m.length, q = 4, px = Math.max(4, Math.floor(Math.min(window.innerWidth - 40, 380) / (n + 2 * q))), c = $('qrc');
    c.width = c.height = (n + 2 * q) * px; const x = c.getContext('2d');
    x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.fillStyle = '#000';
    for (let r = 0; r < n; r++) for (let k = 0; k < n; k++) if (m[r][k] === '1') x.fillRect((k + q) * px, (r + q) * px, px, px);
  } catch (e) { $('qmsg').textContent = 'No se pudo cargar el QR. Probá de nuevo.'; }
}
$('qcopy').onclick = async () => {
  try { await navigator.clipboard.writeText(qrUrl); $('qmsg').textContent = 'Link copiado'; }
  catch (e) { const r = document.createRange(); r.selectNodeContents($('qurl')); const s = getSelection(); s.removeAllRanges(); s.addRange(r); $('qmsg').textContent = 'Mantené apretado el link para copiarlo'; }
};
let actx = null, alertsOn = false, seen = null, flashT = null, dragVol = false, editing = false;
const baseTitle = document.title;
function beep() {
  try { const o = actx.createOscillator(), g = actx.createGain(); o.connect(g); g.connect(actx.destination);
    o.frequency.value = 880; g.gain.setValueAtTime(0.25, actx.currentTime); g.gain.exponentialRampToValueAtTime(0.001, actx.currentTime + 0.5);
    o.start(); o.stop(actx.currentTime + 0.5); } catch (e) {}
}
$('bell').onclick = () => {
  try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); actx.resume(); } catch (e) {}
  alertsOn = true; $('bell').textContent = '🔔 Avisos activados'; beep();
  try { if (window.Notification && Notification.permission === 'default') Notification.requestPermission(); } catch (e) {}
};
function newRequest(q) {
  if (alertsOn) { beep(); try { navigator.vibrate && navigator.vibrate([200, 100, 200]); } catch (e) {} }
  try { if (window.Notification && Notification.permission === 'granted' && document.hidden) new Notification('Nuevo pedido', {body: q.title}); } catch (e) {}
  clearInterval(flashT); let k = 0;
  flashT = setInterval(() => { document.title = (k++ % 2 ? baseTitle : '🎵 Nuevo pedido'); if (k > 12) { clearInterval(flashT); document.title = baseTitle; } }, 800);
}
$('b_pause').onclick = () => ctl('pause'); $('m_pause').onclick = () => ctl('pause');
$('b_mix').onclick = () => ctl('mix_now'); $('m_mix').onclick = () => ctl('mix_now');
$('b_skip').onclick = () => ctl('skip_next');
$('b_panic').onclick = () => ctl('panic');
$('open').onchange = () => ctl('open', $('open').checked);
$('genre').onchange = () => ctl('genre', $('genre').value);
$('msgb').onclick = () => { ctl('message', $('msg').value); editing = false; };
$('msg').oninput = () => { editing = true; };
$('vol').oninput = () => { dragVol = true; $('volv').textContent = $('vol').value + ' %'; };
$('vol').onchange = async () => { await api('api/ctl', {a: 'volume', v: $('vol').value / 100}); dragVol = false; };

const asay = t => { $('amsg').textContent = t; };
let addMode = 's_yt';
const MODES = {s_yt: 'a_yt', s_lib: 'a_lib', s_lst: 'a_lst'};
function showAdd(m) {
  addMode = m; asay('');
  for (const k in MODES) { $(k).classList.toggle('on', k === m); $(MODES[k]).hidden = k !== m; }
  if (m === 's_lib') loadLib(); if (m === 's_lst') loadLists();
}
for (const k in MODES) $(k).onclick = () => showAdd(k);
function addResult(r) {
  const li = mk('li', '', 'r');
  const t = mk('div', '', 't'); t.appendChild(div('a', r.title));
  t.appendChild(div('b', r.channel + (r.genre ? ' · ' + r.genre : ''))); li.append(cover(r.thumb, r.dur), t);
  const b = mk('button', 'Agregar');
  b.onclick = async () => {
    b.disabled = true;
    try { const k = await api('api/aadd', {id: r.id, genre: $('agenre').value, switch: $('aswitch').checked && $('agenre').value !== 'auto'}); asay(k.msg); b.textContent = k.ok ? '✓' : 'Agregar'; if (!k.ok) b.disabled = false; poll(); }
    catch (e) { asay('No pude agregarlo, probá de nuevo'); b.disabled = false; }
  };
  li.appendChild(b); return li;
}
$('af').onsubmit = async ev => {
  ev.preventDefault();
  const q = $('aq').value.trim(), ul = $('ares'), go = $('ago');
  if (q.length < 2) { asay('Escribí el nombre del tema o pegá un link'); return; }
  go.disabled = true; asay('Buscando…'); ul.textContent = '';
  try {
    const j = await api('api/asearch', {q});
    asay(j.ok ? (j.note || (j.results.length ? 'Elegí cuál es:' : '')) : j.msg);
    if (j.ok && j.playlist) {
      const li = mk('li', '', 'r'); const t = mk('div', '', 't'); t.appendChild(div('a', 'Playlist de YouTube')); t.appendChild(div('b', j.playlist)); li.appendChild(t);
      const b = mk('button', 'Agregar toda');
      b.onclick = async () => { b.disabled = true;
        try { const k = await api('api/aplaylist', {url: j.playlist, genre: $('agenre').value, switch: $('aswitch').checked && $('agenre').value !== 'auto'}); asay(k.msg); if (!k.ok) b.disabled = false; poll(); }
        catch (e) { asay('No pude agregarla, probá de nuevo'); b.disabled = false; } };
      li.appendChild(b); ul.appendChild(li);
    }
    if (j.ok) j.results.forEach(r => ul.appendChild(addResult(r)));
  } catch (e) { asay('No pude buscar, probá de nuevo'); }
  go.disabled = false;
};
let lqT = null;
async function loadLib() {
  const ul = $('lres');
  try {
    const j = await api('api/blist', {q: $('lq').value.trim()});
    ul.textContent = '';
    if (!j.ok) { asay(j.msg); return; }
    if (!j.items.length) ul.appendChild(div('sub', 'No hay temas en la biblioteca con eso.'));
    j.items.forEach(it => {
      const li = mk('li', '', 'r'); const t = mk('div', '', 't'); t.appendChild(div('a', it.title));
      t.appendChild(div('b', [it.bpm ? it.bpm + ' BPM' : '', it.key, it.offline ? '📌 offline' : ''].filter(Boolean).join(' · ') || 'sin analizar')); li.append(cover(it.thumb, it.dur), t);
      const b = mk('button', 'Agregar');
      b.onclick = async () => { b.disabled = true;
        try { const k = await api('api/badd', {id: it.id}); asay(k.msg); b.textContent = k.ok ? '✓' : 'Agregar'; if (!k.ok) b.disabled = false; poll(); }
        catch (e) { asay('No pude agregarlo, probá de nuevo'); b.disabled = false; } };
      li.appendChild(b); ul.appendChild(li);
    });
  } catch (e) { asay('No pude cargar la biblioteca'); }
}
$('lq').oninput = () => { clearTimeout(lqT); lqT = setTimeout(loadLib, 350); };
async function loadLists() {
  const ul = $('lsts');
  try {
    const j = await api('api/lists'); ul.textContent = '';
    if (!j.lists.length) ul.appendChild(div('sub', 'Todavía no hay listas guardadas. Se crean en la compu, en «Listas».'));
    j.lists.forEach(l => {
      const li = mk('li', '', 'm'); li.appendChild(mk('span', l.name + ' · ' + l.count));
      const b = mk('button', 'Cargar');
      b.onclick = async () => { b.disabled = true;
        try { const k = await api('api/lload', {name: l.name}); asay(k.msg); b.textContent = k.ok ? '✓' : 'Cargar'; if (!k.ok) b.disabled = false; poll(); }
        catch (e) { asay('No pude cargar la lista'); b.disabled = false; } };
      li.appendChild(b); ul.appendChild(li);
    });
  } catch (e) { asay('No pude cargar las listas'); }
}
function renderCtl(c, thumb) {
  $('now').textContent = c.now || '—'; $('mnow').textContent = c.now || '—';
  const pr = (c.dur ? Math.min(100, 100 * c.pos / c.dur) : 0) + '%';
  $('prog').style.width = pr; $('mpr').style.width = pr;
  const left = c.dur ? 'Faltan ' + fmt(c.left) + (c.mixing ? ' · mezclando' : '') : '';
  $('left').textContent = left; $('mleft').textContent = left || (c.next ? 'Sigue: ' + c.next : '');
  $('nxt').textContent = c.next ? 'Sigue: ' + c.next : '';
  $('eq').classList.toggle('off', !c.now || c.paused);
  for (const id of ['bcv', 'mcv']) { const im = $(id); im.onerror = () => { im.hidden = true; }; if (thumb) { if (im.getAttribute('src') !== thumb) im.src = thumb; im.hidden = false; } else im.hidden = true; }
  $('b_pause').textContent = c.paused ? '▶ Reanudar' : '⏯ Pausar'; $('m_pause').textContent = c.paused ? '▶' : '⏯';
  $('b_panic').textContent = c.panic ? '▶ Volver de la pausa' : '🛑 Pausa de emergencia';
  if (!dragVol) { $('vol').value = Math.round(c.volume * 100); $('volv').textContent = Math.round(c.volume * 100) + ' %'; }
  const fx = $('fxs'), huella = JSON.stringify(c.fx || []);
  if (fx.dataset.l !== huella) {
    fx.dataset.l = huella; fx.textContent = '';
    (c.fx || []).forEach(([k, n]) => { const b = mk('button', n, 'sec'); b.onclick = () => ctl('fx', k); fx.appendChild(b); });
  }
  const g = $('genre');
  if (!g.options.length) c.genres.forEach(([k, n]) => { const o = document.createElement('option'); o.value = k; o.textContent = n; g.appendChild(o); });
  if (document.activeElement !== g) g.value = c.genre;
  const ag = $('agenre');
  if (!ag.options.length) c.genres.forEach(([k, n]) => { const o = document.createElement('option'); o.value = k; o.textContent = k === 'auto' ? 'Detectar solo' : n; ag.appendChild(o); });
  $('open').checked = c.open;
  if (!editing && document.activeElement !== $('msg')) $('msg').value = c.message || '';
  const ch = $('chips'); ch.textContent = '';
  ch.appendChild(mk('span', c.battery ? '🔋 ' + c.battery[0] + ' %' + (c.battery[1] ? ' · enchufada' : ' · con batería') : '🔌 sin batería'));
  ch.appendChild(mk('span', c.online === null ? '🌐 ...' : c.online ? '🌐 con internet' : '🌐 sin internet'));
  ch.appendChild(mk('span', '⏱ ' + Math.floor(c.minutes / 60) + ' h ' + (c.minutes % 60) + ' min en total'));
  $('errs').textContent = c.errors && c.errors.length ? 'No se pudo abrir: ' + c.errors.join(', ') : '';
}
function renderQueue(items) {
  const ul = $('q'); ul.textContent = '';
  let qi = 0;
  items.forEach(it => {
    const li = mk('li', '', 'q' + (it.st === 'sonando' ? ' now2' : '') + (it.st === 'siguiente' ? ' nx' : '') + (it.muted ? ' mu' : ''));
    const t = mk('div', '', 't');
    const tag = {sonando: '▶ suena · ', siguiente: '⏭ sigue · ', cola: '#' + (++qi) + ' en fila · ', tocada: 'ya sonó · ', error: 'error · '}[it.st] || '';
    t.appendChild(div('a', (it.fav ? '★ ' : '') + (it.guest ? '👥 ' : '') + it.title));
    t.appendChild(div('b', tag + (it.genre || '') + (it.bpm ? ' · ' + it.bpm + ' BPM' : '') + (it.who ? ' · pidió ' + it.who : '')));
    li.appendChild(t);
    if (it.st !== 'sonando' && it.st !== 'error') {
      const btn = (txt, a, extra) => { const b = mk('button', txt); if (extra) b.className = extra; b.onclick = () => ctl(a, it.id); li.appendChild(b); };
      if (it.st !== 'siguiente') { btn('▲', 'up'); if (it.st === 'cola') btn('▼', 'down'); btn('⏭', 'next'); }
      btn('★', 'fav', it.fav ? 'on' : ''); btn('🔇', 'mute', it.muted ? 'on' : '');
      const x = mk('button', '✕'); x.onclick = () => { if (confirm('¿Sacar «' + it.title + '» de la lista?')) ctl('remove', it.id); }; li.appendChild(x);
    }
    ul.appendChild(li);
  });
}
async function poll() {
  try {
    const j = await api('api/state');
    if (j === SAME) { link(true); return; }
    const gen = $('gen'), gc = $('gchip');
    if (j.genre) { gen.hidden = false; gen.textContent = 'Género de la fiesta: ' + j.genre; gc.hidden = false; gc.textContent = j.genre; } else { gen.hidden = true; gc.hidden = true; }
    const ids = new Set(j.pending.map(q => q.rid));
    if (seen !== null) j.pending.forEach(q => { if (!seen.has(q.rid)) newRequest(q); });
    seen = ids;
    const bd = $('badge'); bd.hidden = !j.pending.length; bd.textContent = j.pending.length;
    const p = $('pend'); p.textContent = '';
    if (!j.pending.length) p.appendChild(div('sub', 'No hay pedidos esperando.'));
    j.pending.forEach(q => {
      const c = document.createElement('div'); c.className = 'card';
      c.appendChild(div('t', q.title)); const st = div('st', q.channel + ' · ' + q.dur + (q.name ? ' · pidió ' + q.name : ''));
      const ch = document.createElement('span'); ch.className = 'chip' + (q.other ? ' warn' : '');
      ch.textContent = q.genre ? (q.other ? 'Género: ' + q.genre + ' (distinto)' : 'Género: ' + q.genre) : (q.ready ? 'Género sin identificar' : 'mirando el género...');
      st.appendChild(ch); c.appendChild(st);
      const row = document.createElement('div'); row.className = 'row';
      const a = document.createElement('button'); a.textContent = 'Aceptar'; a.onclick = () => { a.disabled = true; decide(q.rid, true); };
      const n = document.createElement('button'); n.className = 'no'; n.textContent = 'Rechazar'; n.onclick = () => { n.disabled = true; decide(q.rid, false); };
      row.append(a, n); c.appendChild(row); p.appendChild(c);
    });
    const d = $('done'); d.textContent = '';
    j.done.slice().reverse().forEach(m => {
      const li = document.createElement('li'); li.className = 'm';
      const a = document.createElement('span'); a.textContent = m.title + (m.name ? ' · ' + m.name : '');
      const s = document.createElement('span'); s.className = 'st ' + (m.status.startsWith('aceptado') ? 'ok' : 'no'); s.textContent = m.status;
      li.append(a, s); d.appendChild(li);
    });
    if (j.ctl) renderCtl(j.ctl, j.thumb);
    if (j.queue) renderQueue(j.queue);
    link(true);
  } catch (e) { link(false); }
}
let PT = null, QUIET = 0;
async function loop() {
  clearTimeout(PT); if (document.hidden) return;
  const before = STX; await poll(); QUIET = STX === before ? Math.min(QUIET + 1, 4) : 0;
  PT = setTimeout(loop, 2500 * (1 + QUIET * 0.5));
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) loop(); });
loop();
"""
