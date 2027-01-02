"""El DJ: cola, elección del próximo tema, pedidos de invitados y estadísticas."""
import bisect
import math
import os
import re
import unicodedata
import time
import random
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor


from .i18n import tr
from . import guests
from .analysis import analyze, key_cost
from .constants import DATA_DIR, SR
from .portable import PORTABLE, sets_default
from .engine import Engine, Output, TrackData
from .listas import Listas
from .biblioteca import Biblioteca, url_for, video_id
from .entry import Entry, same_audio
from . import net
from .power import lower_thread_priority
from .media import Cancelled, PlaylistError, apply_cuts, cached_download, decode, download_youtube, expand_playlist, human, playlist_kind, safe_name, save_track, sponsorblock_cuts
from .power import keep_awake
from .profiles import AUDIO_EXT, PROFILES, classify_text, genre_label, guess_genre
from . import aipack
from .efectos import Botonera
from .gusto import Gusto
from .recorder import Recorder
from .remote import Remote
from .stats import new_stats
from .wrapped import SessionLog, has_summary, save_last
from .util import fmt

PICK_POOL = 4               # el próximo tema se sortea entre los 4 que mejor mezclan...

PICK_MARGIN = 0.12          # ...y que no estén mucho peor que el mejor (diferencia de tempo en proporción)

RECENT_STARTS = 6           # cuántos temas de inicio de sesiones anteriores se recuerdan

GUEST_MAX_GAP = 0.25        # diferencia de tempo máxima (en proporción) para que un pedido de invitado tenga ventaja

ARCS = ("off", "ola", "subida", "pico")


def arc_target(arc, k):
    """Nivel de energía buscado (0 = tranquilo, 1 = lo más intenso de la lista) para el tema número k del set; None = sin curva.
    ola: sube y baja cada ~10 temas; subida: arranca tranquilo y va creciendo; pico: sube hasta un máximo y se mantiene alto con respiros."""
    if arc == "ola":
        return 0.5 + 0.35 * math.sin(2 * math.pi * (k - 2.5) / 10.0)
    if arc == "subida":
        return min(0.9, 0.25 + 0.065 * k)
    if arc == "pico":
        return min(0.85, 0.3 + 0.08 * k) - (0.15 if k >= 9 and k % 4 == 0 else 0.0)
    return None


GUEST_MAX_KEYCOST = 0.1875    # y tonalidad que no choque (en géneros donde se mira)


URL_RE = re.compile(r"https?://[^\s<>\"']+")


def _words(t):
    """Minúsculas, sin tildes y con las palabras separadas por un espacio (para buscar en la lista)."""
    t = unicodedata.normalize("NFKD", t or "")
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c)).lower()).strip()


class DJ:
    RETRY_WAIT = 4               # segundos base entre reintentos de una bajada
    NET_WATCH_SECS = 30         # cada cuánto se reintentan las bajadas que fallaron por falta de internet

    def __init__(self):
        self.entries = []
        self.engine = Engine()
        self.output = Output(self.engine)
        self.botonera = Botonera()
        self.logbuf = deque(maxlen=80)                      # últimos mensajes (para «Exportar diagnóstico»)
        self.preview_dev = ""                              # salida de auriculares para previsualizar mezclas
        self.pool = ThreadPoolExecutor(max_workers=2, initializer=lower_thread_priority)    # análisis (CPU)
        self.alerts = []                  # avisos pendientes para mostrar en pantalla: (título, texto)
        self._dl = []                     # bajadas de YouTube esperando turno; se bajan de a una cuando la conexión es lenta
        self._dl_lock = threading.Lock()
        self._dl_active = 0
        threading.Thread(target=self._net_watch, daemon=True).start()
        self.genre_sel = "auto"
        self.gusto = Gusto()          # qué temas dejás sonar y cuáles salteás
        self.smart = True
        self.repeat = True
        self.list_random = False      # lista puesta con «reproducir desde este tema»: la IA sigue eligiendo dentro de ella
        self.first_vid = None
        self._first_t0 = 0.0
        self.clean = True
        self.paused = False
        self.playing = False
        self.now = None
        self.message = ""
        self.message_t = 0.0
        self.historial = []                # temas que ya sonaron, para «anterior»
        self._volviendo = None             # tema al que se está volviendo (no se anota en el historial al dejar el actual)
        self.skip_pending = False
        self.save_quality = "light"
        self.harmonic = True
        self.bib = Biblioteca()
        self.listas = Listas()       # listas propias
        self.cache_gb = 2             # tope de la caché de YouTube (0 = sin límite)
        self._prefetching = False
        self.arc = "ola"            # curva de energía del set: off / ola / subida / pico
        self.set_n = 0              # temas que ya sonaron en este set
        self.rec = Recorder()
        self.rec_dir = sets_default() if PORTABLE else os.path.join(os.path.expanduser("~"), "Music", "Sets")
        self.auto_rec = False
        self._rec_seen = set()
        self.guests_on = False        # pedidos de invitados (beta)
        self.lid_mode = True
        self.guest_max = dict(guests.DEFAULT_MAX_MIN)
        self.guest = None             # GuestSession de la sesión actual
        self.guest_lid = False
        self.guest_boost = 25         # % de ventaja en la elección del próximo tema para los pedidos de invitados
        self.notify_host = True       # sonido y aviso en esta compu cuando llega un pedido
        self.ntfy_on = False          # aviso al celular con ntfy (opcional)
        self.ntfy_topic = ""
        self.guest_alerts = []        # pedidos nuevos que la ventana todavía no avisó
        self.recent_starts = []       # temas con los que arrancaron las últimas sesiones (para no repetir el inicio)
        self.recent_dirty = False
        self.queue = []               # temas que el anfitrión puso en fila: suenan primero y en este orden
        self.guests_open = True       # los invitados pueden pedir (el anfitrión lo cierra desde el celular)
        self.guest_msg = ""           # mensaje que ven los invitados
        self.name_required = True     # ¿los invitados tienen que poner su nombre?
        self.sess = None              # registro de la sesión en curso (para el resumen al detener)
        self._move_t = 0.0
        self.panic_on = False         # pausa de emergencia puesta
        self._panic_vol = None
        self.stats = new_stats()      # contador de reproducción (la ventana lo carga y lo guarda)
        self.stats_dirty = False
        self._tick = time.time()
        self._sess_secs = 0.0
        self._add_lock = threading.Lock()
        self._dup_lock = threading.Lock()
        self._focus_warned = set()    # géneros de los que ya se avisó que no quedan temas
        self.dups = []                # pares de canciones que parecen la misma: [{a, b, why}] para que el usuario elija cuál sacar
        self.dup_t = 0.0              # hora del último par encontrado (la ventana espera a que termine de cargar la tanda)
        self._stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def log(self, m):
        self.message = m
        self.message_t = time.time()
        self.logbuf.append(time.strftime("%H:%M:%S ") + str(m))

    def alert(self, title, text):
        """Aviso que la pantalla muestra en una ventana (los mensajes de la barra de estado duran pocos segundos y se pisan)."""
        self.alerts.append((title, text))

    # -- agregar material
    def _summary(self, added, skipped):
        msg = tr("Ninguna canción nueva") if added == 0 else (tr("1 canción agregada") if added == 1 else "%d canciones agregadas" % added)
        if skipped:
            names = ", ".join(tr("«%s»") % t[:28] for t in skipped[:3])
            more = tr(" y %d más") % (len(skipped) - 3) if len(skipped) > 3 else ""
            msg += tr(" · %d %s (%s%s)") % (len(skipped), tr("repetida omitida") if len(skipped) == 1 else tr("repetidas omitidas"),
                                      names, more)
        return msg

    def add_files(self, paths, hint=None):
        added, skipped = 0, []
        for p in paths:
            e = Entry(p, os.path.splitext(os.path.basename(p))[0], hint or guess_genre(p))
            if self._add(e):
                added += 1
            else:
                skipped.append(e.title)
        return added, skipped

    def add_folder(self, folder):
        top = guess_genre(os.path.basename(os.path.normpath(folder)))
        found = []
        for root, _, files in os.walk(folder):
            for f in sorted(files):
                if f.lower().endswith(AUDIO_EXT):
                    full = os.path.join(root, f)
                    rel = os.path.relpath(root, folder)
                    found.append((full, guess_genre(rel) or top))
        added, skipped = 0, []
        for full, h in found:
            e = Entry(full, os.path.splitext(os.path.basename(full))[0], h)
            if self._add(e):
                added += 1
            else:
                skipped.append(e.title)
        return added, skipped

    def phone_add(self, vid, title, genre, switch=False):
        """Un tema que el anfitrión agregó desde el panel del celular. genre: clave de género o None (se adivina por el título)."""
        g = genre if genre in PROFILES else None
        e = Entry("https://www.youtube.com/watch?v=" + vid, title, g or guess_genre(title), is_url=True)
        added = self._add(e)
        if added:
            self.log(tr("Celular: agregué «%s»") % title[:50])
            if g and switch:
                self.set_genre(g)
        return added

    def phone_playlist(self, url, genre, switch=False):
        g = genre if genre in PROFILES else None
        self.add_url(url, whole=True, hint=g)
        if g and switch:
            self.set_genre(g)

    # ---- biblioteca y listas, desde el panel del celular
    def phone_lib_list(self, q):
        rows = self.bib.listing(q)[:40]
        return [dict(id=r["id"], title=r["title"], bpm=int(round(r["bpm"])) if r.get("bpm") else 0, key=r.get("key") or "",
                     dur=r.get("dur") or 0, offline=bool(r.get("pin"))) for r in rows]

    def phone_lib_add(self, vid):
        n = self.bib_add([vid])
        if n:
            self.log(tr("Celular: agregué «%s» de la biblioteca") % self.bib.items[vid]["title"][:50])
        return bool(n)

    def phone_lists(self):
        return [dict(name=n, count=len(self.listas.get(n))) for n in self.listas.names()]

    def phone_list_load(self, name):
        n = self.bib_add(self.listas.get(name))
        if n:
            self.log(tr("Celular: cargué la lista «%s»") % name[:40])
        return n

    # ---- biblioteca y caché
    def trim_cache(self):
        """Mantiene la caché de YouTube dentro del tope elegido (sin tocar lo que está en la lista ni lo marcado offline)."""
        try:
            return self.bib.enforce(int(self.cache_gb * 1e9), {e.path for e in self.entries if e.path})
        except Exception:
            return 0

    def library_keep(self):
        """Archivos de la caché que no se deben borrar: los de la lista y los marcados offline."""
        return {e.path for e in self.entries if e.path} | self.bib.pinned_paths()

    def queue_vids(self):
        """ids de video de lo que hay en la lista ahora (los temas de archivo no tienen)."""
        return [e.vid for e in self.entries if getattr(e, 'vid', None) and not e.removed]

    def bib_add(self, vids):
        """Lleva temas de la biblioteca a la lista de reproducción."""
        n = 0
        for v in vids:
            it = self.bib.items.get(v)
            if it is not None:
                self.add_url(url_for(v), whole=False)
                n += 1
        return n

    def prefetch_pinned(self):
        """Baja en segundo plano los temas marcados offline que todavía no están en la caché."""
        if self._prefetching or net.offline():
            return
        todo = [v for v in self.bib.pinned() if self.bib.cached_path(v) is None]
        if not todo:
            return
        self._prefetching = True

        def work():
            try:
                for v in todo:
                    if net.offline() or not self.bib.items.get(v, {}).get("pin"):
                        continue
                    try:
                        download_youtube(url_for(v))
                        self.bib.upsert(v)
                    except Exception as ex:
                        self.log(tr("No pude guardar «%s» para offline: %s") % (self.bib.items.get(v, {}).get("title", v)[:40], str(ex).replace("ERROR: ", "")[:80]))
                self.log(tr("Biblioteca: listo lo que marcaste para offline"))
            finally:
                self._prefetching = False
        threading.Thread(target=work, daemon=True).start()

    def add_url(self, url, whole=None, hint=None, to_list=None):
        """Video suelto o playlist. whole=True/False decide qué hacer con un video que viene dentro de una playlist."""
        url = url.strip()
        kind = playlist_kind(url)
        if whole is None:
            whole = kind == "playlist"
        if kind and whole:
            threading.Thread(target=self._add_playlist, args=(url, hint, to_list), daemon=True).start()
        elif not self._add(Entry(url, url, hint or guess_genre(url), is_url=True), to_list):
            self.log(tr("Ese video ya está en la lista, lo omito"))

    def add_links(self, text, whole=None, to_list=None):
        """Uno o varios links pegados juntos (separados por líneas o espacios): videos sueltos y/o playlists. Devuelve cuántos links había."""
        urls = []
        for u in (URL_RE.findall(text or "") or ([text.strip()] if (text or "").strip() else [])):
            u = u.rstrip(".,;)")
            if u not in urls:
                urls.append(u)
        if len(urls) == 1:
            self.add_url(urls[0], whole, to_list=to_list)
        else:
            for u in urls:
                self.add_url(u, playlist_kind(u) == "playlist", to_list=to_list)      # un video que viene dentro de una playlist entra solo, sin la lista
        return len(urls)

    PLAYLIST_HELP = {
        "private": "Esta playlist es privada o YouTube pide iniciar sesión para verla.\n\nProbá una de estas:\n"
                   "• En YouTube, cambiá la playlist a «No listada» o «Pública» y volvé a pegar el link.\n"
                   "• En Configuración > Guardado e internet, elegí tu navegador en «Sesión de YouTube» (Firefox es lo más confiable).\n"
                   "• O pegá los links de los videos en «Link YouTube / Playlist» (uno por línea).",
        "bot": "YouTube pidió comprobar que no sos un robot. Pasa con algunas conexiones compartidas (antenas, Starlink) o muy usadas.\n\n"
               "Probá: esperar unos minutos, usar otra conexión, o elegir tu navegador en «Sesión de YouTube» en Configuración > Guardado e internet.",
        "missing": "La playlist no existe o fue borrada. Revisá que el link esté completo (tiene que traer «list=...»).",
        "net": "No pude conectarme con YouTube. Revisá tu internet y volvé a intentar.",
        "empty": "La playlist no tiene videos.",
        "allhidden": "Todos los videos de esta playlist (%s) son privados o están borrados: no hay nada para reproducir.",
        "other": "No pude leer la playlist.\n\nDetalle: %s\n\nSi pasa seguido, actualizá las librerías (Configuración > General > Buscar ahora): YouTube cambia seguido.",
    }

    def _add_playlist(self, url, hint=None, to_list=None):
        try:
            self.log(tr("Leyendo la playlist de YouTube..."))
            title, items, hidden = expand_playlist(url)
        except PlaylistError as ex:
            txt = tr(self.PLAYLIST_HELP.get(ex.kind, self.PLAYLIST_HELP["other"]))
            if "%s" in txt:
                txt = txt % ex.detail
            self.log(tr("No pude leer la playlist"))
            self.alert(tr("Playlist de YouTube"), txt)
            return
        except Exception as ex:
            self.log(tr("No pude leer la playlist: %s") % ex)
            return
        if net.cookie_problem():
            self.alert(tr("Sesión de YouTube"), tr("No pude leer tu sesión del navegador, así que seguí sin ella:\n%s\n\n"
                                                  "Probá con Firefox o con un archivo cookies.txt (Configuración > Guardado e internet).") % net.cookie_problem())
        g = hint or guess_genre(title)
        added, skipped = 0, []
        for u, t in items:
            if self._add(Entry(u, t, g or guess_genre(t), is_url=True), to_list):
                added += 1
            else:
                skipped.append(t)
        msg = tr("Playlist «%s»: %s") % (title[:40], self._summary(added, skipped))
        if hidden:
            msg += tr(" · %d videos privados o borrados omitidos") % hidden
        self.log(msg)

    def clear(self):
        self.historial, self._volviendo = [], None
        self.stop()
        self.skip_pending = False
        self.entries.clear()
        self.list_random = False
        self.first_vid = None

    def play_list_from(self, vids, start_vid=None):
        """Reproduce una lista: reemplaza la cola, arranca en `start_vid` (o en uno al azar) y de ahí en más
        la IA elige cada próximo tema entre los de esa lista que mejor mezclan; al agotarlos vuelve a empezar sin repetir."""
        vids = [v for v in vids if v in self.bib.items]
        if not vids:
            return 0
        self.clear()
        self.list_random = True
        self.smart = True
        if start_vid in vids:
            self.first_vid = start_vid
            self._first_t0 = time.time()
            vids = [start_vid] + [v for v in vids if v != start_vid]
        for v in vids:
            self.add_url(url_for(v), whole=False)
        self.play()
        return len(vids)

    def _dup_of(self, e):
        """Otra canción de la lista que sea EXACTAMENTE la misma (mismo archivo o mismo video de YouTube), o None."""
        ks = {k for k in e.keys() if not k.startswith("t:")}
        if not ks:
            return None
        for o in list(self.entries):
            if o is not e and not o.removed and ks & o.keys():
                return o
        return None

    def _title_dup(self, e):
        """Otra canción con el mismo título «limpio» (puede ser otra versión o el mismo tema en otro archivo), o None."""
        ks = {k for k in e.keys() if k.startswith("t:")}
        if not ks:
            return None
        for o in list(self.entries):
            if o is not e and not o.removed and ks & o.keys():
                return o
        return None

    def _note_dup(self, a, b, why):
        """Anota que a y b parecen la misma canción; el usuario decide cuál sacar (la ventana de duplicados). Devuelve True si el par es nuevo."""
        with self._dup_lock:
            if any((x["a"] is a and x["b"] is b) or (x["a"] is b and x["b"] is a) for x in self.dups):
                return False
            self.dups.append(dict(a=a, b=b, why=why))
            self.dup_t = time.time()
        return True

    def pending_dups(self):
        """Pares que todavía no se resolvieron (se descartan los que ya no están en la lista)."""
        with self._dup_lock:
            self.dups = [x for x in self.dups if not x["a"].removed and not x["b"].removed]
            return list(self.dups)

    def find_duplicates(self):
        """Revisa TODA la lista: mismo título o suenan igual. Devuelve cuántos pares nuevos encontró (los pares quedan en pending_dups)."""
        es = [e for e in list(self.entries) if not e.removed]
        new = 0
        for i, a in enumerate(es):
            for b in es[i + 1:]:
                ka, kb = a.keys(), b.keys()
                if {k for k in ka if k.startswith("t:")} & kb:
                    new += self._note_dup(a, b, "mismo título")
                elif a.info is not None and b.info is not None and same_audio(a.info, b.info):
                    new += self._note_dup(a, b, "suenan igual")
        return new

    def _add(self, e, to_list=None):
        """Agrega a la lista salvo que ya esté. Devuelve False si es repetida (se omite).
        Con `to_list`, el tema de YouTube además queda guardado en esa lista de la biblioteca (aunque ya estuviera en la cola)."""
        if to_list and e.is_url:
            v = video_id(e.src)
            if v:
                self.bib.upsert(v, e.title)
                self.listas.append(to_list, [v])
        with self._add_lock:
            if self._dup_of(e) is not None:
                return False
            twin = self._title_dup(e)
            self.entries.append(e)
        if e.is_url:
            self.bib.upsert(video_id(e.src), e.title)
        if twin is not None:
            self._note_dup(twin, e, "mismo título")
        self._submit(e)
        return True

    def _drop(self, e):
        e.removed = True
        try:
            self.entries.remove(e)
        except ValueError:
            pass

    def _audio_dup(self, e):
        for o in list(self.entries):
            if o is e or o.removed or o.info is None:
                continue
            if same_audio(e.info, o.info):
                return o
        return None

    def remove_entries(self, entries):
        """Saca canciones de la lista. Si está sonando, el DJ pasa a la siguiente; si ya se está mezclando, se quita cuando termine."""
        eng = self.engine
        removed, last = 0, ""
        for e in list(entries):
            if e not in self.entries:
                continue
            with eng.lock:
                cur = eng.cur.t.entry if eng.cur is not None else None
                nxt = eng.nxt.t.entry if eng.nxt is not None else None
                if e is nxt and eng.trans is not None:
                    self.log(tr("«%s» ya se está mezclando: eliminala cuando suene") % e.title[:40])
                    continue
                if e is nxt:
                    eng.nxt, eng.plan = None, None          # el DJ elige otra
                if e is cur and eng.trans is None:
                    if eng.nxt is not None:
                        eng.skip()
                    else:
                        self.skip_pending = True
            self._drop(e)
            removed, last = removed + 1, e.title
        if removed:
            self.log(tr("«%s» eliminada de la lista") % last[:40] if removed == 1 else "%d canciones eliminadas de la lista" % removed)
        return removed

    def session_genre(self):
        if self.genre_sel != "auto":
            return self.genre_sel
        hints = [x.hint for x in self.entries if x.hint]
        return max(set(hints), key=hints.count) if hints else "general"

    def focus(self):
        """Género al que saltó el anfitrión: mientras queden temas de ese género (por su carpeta o etiqueta), suenan solo esos.
        None = no hay foco (automático, o un género que no tiene temas propios y entonces se usa para mezclar todo)."""
        g = self.genre_sel
        if g != "auto" and any(e.hint == g and not e.removed for e in list(self.entries)):
            return g
        return None

    def entry_genre(self, e):
        if self.genre_sel != "auto":
            return e.hint if (e.hint and self.focus()) else self.genre_sel
        return e.hint or self.session_genre()

    def set_genre(self, sel, now=False):
        """Cambia el género de la fiesta. Si hay temas de ese género, el DJ sigue con ellos: el tema que suena termina y el próximo ya es del género
        nuevo (now=True: mezcla enseguida). Cada tema conserva su estilo de mezcla. Si no hay temas de ese género, se mezcla todo con su estilo."""
        prev = self.genre_sel
        was_forced = prev != "auto" and not any(e.hint == prev and not e.removed for e in list(self.entries))
        self.genre_sel = sel
        forced = sel != "auto" and not any(e.hint == sel and not e.removed for e in list(self.entries))
        if was_forced or forced:
            self._reanalyze()
        elif prev != sel:
            self._reanalyze(only_unhinted=True)           # los de carpeta ya tienen su estilo; solo cambian los que no tienen género propio
        f = self.focus()
        if f:
            eng = self.engine
            with eng.lock:
                n = eng.nxt.t.entry if eng.nxt is not None else None
            if n is not None and n.hint != f:
                self._drop_next_if_other(None)            # el siguiente que ya estaba cargado era de otro género: vuelve a la lista
            if now:
                self.mix_now()
            self.log(tr("Género: %s. Los próximos temas son de ese género") % genre_label(f) +
                     ("" if now else tr(" (el que suena termina; tocá la flecha de pasar para cambiar ahora)")))

    def set_clean(self, v):
        self.clean = bool(v)
        self._reanalyze()

    def reanalyze_all(self):
        self._reanalyze()

    def _reanalyze(self, only_unhinted=False):
        for e in self.entries:
            if only_unhinted and e.hint:
                continue
            if e.status in ("listo", "error") and e is not self.now and e.path:
                e.status = "en cola"
                self.pool.submit(self._prepare, e)

    # -- bajadas de YouTube: de a una (o dos si hay buena conexión), los pedidos y la fila primero, con reintentos
    def _submit(self, e):
        if e.is_url and not e.path:
            self._dl_enqueue(e)
        else:
            self.pool.submit(self._prepare, e)

    def _dl_prio(self, e):
        return (0 if e in self.queue else 1 if e.guest else 2, e.order)

    def _dl_enqueue(self, e):
        e.status = "en cola"
        with self._dl_lock:
            if e not in self._dl:
                self._dl.append(e)
            if self._dl_active < min(1 if net.slow() else 2, len(self._dl)):
                self._dl_active += 1
                threading.Thread(target=self._dl_worker, daemon=True).start()

    def _dl_worker(self):
        lower_thread_priority()
        while True:
            with self._dl_lock:
                self._dl = [x for x in self._dl if not x.removed]
                if not self._dl or (net.slow() and self._dl_active > 1):
                    self._dl_active -= 1
                    return
                e = min(self._dl, key=self._dl_prio)
                self._dl.remove(e)
            try:
                self._download(e)
            except Exception as ex:
                e.status = "error"
                self.log(tr("Error con %s: %s") % (e.title, ex))

    @staticmethod
    def _permanent(ex):
        t = str(ex).lower()
        return any(k in t for k in ("unavailable", "private video", "members-only", "copyright", "confirm your age", "not available",
                                    "has been removed", "this video is not", "premieres in", "live event"))

    def _download(self, e):
        ok = False
        if net.offline() and cached_download(e.src) is None:      # sin internet y no está bajado: no se pierde tiempo, queda esperando
            e.status, e.net_fail = "sin internet", True
            return
        for attempt in (1, 2, 3):
            if e.removed:
                return
            e.status, e.pct = "descargando", None
            try:
                e.path, e.title, e.vid = download_youtube(e.src, progress=lambda f: setattr(e, "pct", f), cancel=lambda: e.removed)
                e._keys = None
                ok = True
                net.record_ok()
                self.bib.upsert(e.vid, e.title)
                self.trim_cache()
                break
            except Cancelled:
                return
            except Exception as ex:
                perm = self._permanent(ex)
                if not perm:
                    net.record_fail()
                if perm or attempt == 3:
                    e.status, e.net_fail = "error", not perm
                    low = str(ex).lower()
                    if perm and ("video unavailable" in low or "private video" in low or "not available" in low):
                        self.log(tr("«%s» ya no está disponible en YouTube (privado o borrado): la saco de la lista") % e.title[:50])
                    else:
                        self.log(tr("Error con %s: %s") % (e.title[:50], str(ex).replace("ERROR: ", "")[:120]) +
                                 ("" if perm else tr(" (sin conexión estable; lo reintento solo más tarde)")))
                    return
                self.log(tr("Conexión floja: reintento (%d/3) de «%s»") % (attempt + 1, e.title[:40]))
                end = time.time() + self.RETRY_WAIT * attempt * attempt          # espera 4 s y después 16 s, cancelable
                while time.time() < end:
                    if e.removed:
                        return
                    time.sleep(min(0.25, max(0.0, end - time.time())))
        if not ok or e.removed:
            return
        e.pct = None
        other = self._dup_of(e)          # ahora que se conoce el título real
        if other is not None:
            self._drop(e)
            self.log(tr("«%s» ya está en la lista, la omito") % e.title[:40])
            return
        twin = self._title_dup(e)        # con el título real puede resultar ser otra versión de uno que ya estaba
        if twin is not None:
            self._note_dup(twin, e, "mismo título")
        if net.changed():
            self.log(tr("Conexión lenta: bajo versiones livianas y de a una canción") if net.slow()
                     else tr("La conexión mejoró: vuelvo a bajar con calidad normal"))
        self.pool.submit(self._prepare, e)

    def _net_watch(self):
        """Cada tanto vuelve a intentar las bajadas que fallaron por falta de internet."""
        while True:
            time.sleep(self.NET_WATCH_SECS)
            try:
                self.offline_check()
            except Exception:
                pass

    def offline_check(self):
        """Avisa cuando se pierde o vuelve internet y, si hay, reintenta lo que quedó sin bajar."""
        if net.offline_changed():
            if net.offline():
                self.log(tr("Sin internet: sigue sonando lo que ya está bajado. Los temas de YouTube sin bajar esperan."))
            else:
                self.log(tr("Volvió internet"))
        if net.offline():
            return
        for e in list(self.entries):
            if e.net_fail and e.status in ("error", "sin internet") and not e.removed:
                e.net_fail = False
                self.log(tr("Reintentando «%s»") % e.title[:40])
                self._dl_enqueue(e)

    def _prepare(self, e):
        try:
            if e.removed:
                return
            if e.is_url and not e.path:          # todavía no se bajó: pasa por la fila de bajadas, que después lo manda a analizar
                self._dl_enqueue(e)
                return
            if self.clean and e.vid and e.cuts is None:
                e.status = "revisando video"
                e.cuts = sponsorblock_cuts(e.vid) or False
            e.status = "analizando"
            e.genre = self.entry_genre(e)
            e.cuts_used = (e.cuts or None) if self.clean else None
            e.info = analyze(e.path, PROFILES[e.genre], self.clean, e.cuts_used)
            if e.removed:
                return
            other = self._audio_dup(e)           # mismo tema con otro nombre / otra subida: se avisa para que elijas cuál sacar
            if other is not None and self._note_dup(other, e, "suenan igual"):
                self.log(tr("«%s» suena igual que «%s»") % (e.title[:32], other.title[:32]))
            e.status = "listo"
            i = e.info
            if e.vid:
                self.bib.upsert(e.vid, e.title, bpm=round(float(i.bpm), 1), key=getattr(i, "key", "") or "", dur=round(float(i.play_end - i.active_start), 1))
            if self.clean and (i.trim_lead > 3 or i.trim_tail > 3 or e.cuts_used):
                self.log(tr("«%s»: limpiado (intro %s, final %s%s)") % (
                    e.title[:40], fmt(i.trim_lead), fmt(i.trim_tail), tr(", partes no musicales quitadas") if e.cuts_used else ""))
        except Exception as ex:
            e.status = "error"
            self.log(tr("Error con %s: %s") % (e.title, ex))

    # -- decisiones del DJ
    def pick(self, cur_info):
        nk = self.now.keys() if self.now is not None else set()
        if self.first_vid and cur_info is None:  # lista con tema elegido: arranca con ese, aunque otros estén listos antes
            fe = next((x for x in self.entries if x.vid == self.first_vid and not x.removed), None)
            if fe is not None and fe.status == "listo" and fe.info is not None:
                self.first_vid = None
                return fe
            if fe is not None and fe.status != "error" and time.time() - self._first_t0 < 90:
                return None
            self.first_vid = None

        def fresh(e):                            # lista, no eliminada, no silenciada y distinta de la que está sonando
            return e.status == "listo" and not e.removed and not e.muted and not (nk and e.keys() & nk)

        while self.queue:                        # primero lo que el anfitrión puso en fila
            e = self.queue.pop(0)
            if (e in self.entries and not e.removed and not e.muted and e.info is not None
                    and e.status in ("listo", "tocada") and not (nk and e.keys() & nk)):
                e.status, e.played = "listo", False
                return e

        c = [e for e in self.entries if fresh(e) and not e.played]
        fg = self.focus()
        if fg:                                   # el anfitrión saltó a un género: suenan sus temas mientras haya
            cf = [e for e in c if e.hint == fg]
            if not cf and self.repeat:           # ya sonaron todos los de ese género: con «repetir» vuelven a empezar
                for e in self.entries:
                    if e.hint == fg and e.status in ("listo", "tocada") and e is not self.now and not e.removed:
                        e.status, e.played = "listo", False
                cf = [e for e in self.entries if fresh(e) and not e.played and e.hint == fg and e is not self.now]
            if cf:
                c = cf
            elif c and fg not in self._focus_warned:
                self._focus_warned.add(fg)
                self.log(tr("No quedan temas de %s para tocar: sigo con el resto") % genre_label(fg))
        if not c and (self.repeat or self.list_random):   # se terminó la lista: vuelve a empezar
            for e in self.entries:
                if e.status in ("listo", "tocada") and e is not self.now and not e.removed:
                    e.status, e.played = "listo", False
            c = [e for e in self.entries if fresh(e) and not e.played and e is not self.now]
        if not c:
            return None
        if not self.smart:
            return c[0]                          # orden de lista: tal cual
        if cur_info is None:
            return self._random_start(c)

        harm = bool(PROFILES[self.session_genre()].get("harm")) and self.harmonic
        eng_all = sorted(x.info.energy for x in self.entries if x.info is not None and not x.removed)
        tgt = arc_target(self.arc, self.set_n)

        def pct(e):
            return (bisect.bisect_left(eng_all, e.info.energy) + 0.5) / max(len(eng_all), 1)

        sg = self.session_genre()

        def cost(e):
            r = min(abs(e.info.bpm * m - cur_info.bpm) / cur_info.bpm for m in (1.0, 2.0, 0.5))
            en = abs(e.info.energy - cur_info.energy) / (cur_info.energy + 1e-9)
            hc = 0.0
            if self.harmonic:                    # tonalidad: pesa mucho en géneros melódicos y un poco en el resto
                kw = 0.25 if (harm and PROFILES[self.entry_genre(e)].get("harm")) else 0.07
                hc = kw * key_cost(cur_info.key, e.info.key, cur_info.key_conf, e.info.key_conf)
            c = r + 0.1 * en + hc + 0.3 * self.gusto.rechazo(e)      # los que salteás seguido salen menos
            if tgt is not None and len(eng_all) >= 4:     # curva de energía: cuánto se aleja del nivel que toca en este punto del set
                c += 0.18 * abs(pct(e) - tgt)
            # pedidos de invitados: ventaja, pero solo si el tema se puede mezclar bien y es del género de la fiesta
            if ((e.guest or e.fav) and self.guest_boost > 0 and r <= GUEST_MAX_GAP and hc <= GUEST_MAX_KEYCOST
                    and not (e.guest and e.ggenre and sg != "general" and e.ggenre != sg)):
                c *= 1.0 - min(self.guest_boost, 90) / 100.0
            return c
        # no siempre el mejor: se sortea entre los que mejor mezclan (nunca uno que choque)
        ranked = sorted(((cost(e), e) for e in c), key=lambda t: t[0])
        top = [e for cv, e in ranked[:PICK_POOL] if cv <= ranked[0][0] + PICK_MARGIN]
        return random.choice(top)

    def _random_start(self, c):
        """Tema inicial al azar, sin repetir los de las últimas sesiones (si hay otros para elegir)."""
        recent = set(self.recent_starts)
        pool = [e for e in c if not (e.keys() & recent)] or c
        e = random.choice(pool)
        ks = sorted(e.keys())
        if ks:
            self.recent_starts = ([ks[0]] + [k for k in self.recent_starts if k != ks[0]])[:RECENT_STARTS]
            self.recent_dirty = True
        return e

    def _load(self, e):
        audio = apply_cuts(decode(e.path, SR, 2), SR, e.cuts_used)
        e.played = True
        e.status = "siguiente"
        return TrackData(e, e.info, audio)

    def _loop(self):
        while not self._stop.is_set():
            time.sleep(0.25)
            try:
                eng = self.engine
                cur = eng.cur
                ce = cur.t.entry if cur else None
                if ce is not self.now:
                    if self.now is not None:
                        self.now.status = "tocada"
                        if not (self._volviendo is not None and ce is self._volviendo):
                            self.historial = [x for x in self.historial if x is not self.now][-199:] + [self.now]
                    if ce is not None:
                        ce.status = "sonando"
                        if ce.vid:
                            self.bib.touch(ce.vid)
                        self.stats["tracks"] += 1
                        self.gusto.sono(ce)
                        self.stats["requests"] += 1 if ce.guest else 0
                        self.stats_dirty = True
                        if self.sess is not None:
                            self.sess.track(ce, self.entry_genre(ce), ce.info.bpm if ce.info is not None else 0)
                    if ce is not None:
                        self.set_n += 1
                    self.now = ce
                    self.skip_pending = False
                    self._volviendo = None
                self._count_time(ce)
                mt = eng.tele.get("move_t", 0.0)
                if mt != self._move_t:                    # empezó una mezcla nueva
                    self._move_t = mt
                    if self.sess is not None and self.playing:
                        self.sess.move(eng.last_move)
                    ev = eng.tele.get("eval")
                    if ev and ev[0] == "corregida":
                        self.log(tr("Autoevaluación: corregí un desfase de ritmo de %d ms en esta mezcla") % round(abs(ev[1]) * 1000))
                    elif ev and ev[0] == "par_malo":
                        self.log(tr("Autoevaluación: estos dos temas no calzaron antes; mezclo suave, sin forzar el ritmo"))
                if self.rec.active and self.rec.failed:
                    self.log(tr("La grabación se cortó (¿disco lleno?). Guardé lo que se alcanzó a grabar."))
                    self.stop_recording()
                if self.rec.active:                    # lista de temas del set: se anota cuando empieza a oírse cada uno
                    for en in (ce, eng.nxt.t.entry if (eng.trans is not None and eng.nxt is not None) else None):
                        if en is not None and en.id not in self._rec_seen:
                            self._rec_seen.add(en.id)
                            self.rec.add_track(en.title)
                if not self.playing:
                    continue
                if cur is None:
                    e = self.pick(None)
                    td = self._safe_load(e) if e else None
                    if td:
                        eng.start(td)
                        self.output.start()
                elif eng.nxt is None and eng.trans is None:
                    e = self.pick(cur.t.info)
                    td = self._safe_load(e) if e else None
                    if td and self._volviendo is not None and e is not self._volviendo and self._volviendo in self.queue:
                        e.status, e.played = "listo", False      # pidieron «anterior» mientras se cargaba otro: ese queda para después
                        td = None
                    if td and eng.queue_next(td, PROFILES[self.entry_genre(e)]) and self.skip_pending:
                        self.skip_pending = False
                        eng.skip()
            except Exception as ex:
                self.log(tr("Error: %s") % ex)

    def engine_label(self):
        """Qué motor de mezcla se está usando: (clave, texto). «ia» si el tema que suena se analizó con el Paquete IA; si no, «clasico»."""
        cur = self.engine.cur
        info = cur.t.info if (self.playing and cur is not None) else None
        if info is not None:
            use = bool(getattr(info, "ai", False))
        else:
            use = aipack.ready()
        return ("ia", tr("Motor: Mezclón IA")) if use else ("clasico", tr("Motor: Mezclón clásico"))

    def preview_next(self):
        """Renderiza cómo va a sonar la próxima mezcla. Devuelve (audio, técnica, None) o (None, None, motivo)."""
        if not self.playing or self.engine.cur is None:
            return None, None, tr("Iniciá la mezcla para previsualizar la próxima transición")
        if self.engine.nxt is None or self.engine.trans is not None:
            return None, None, tr("Todavía no hay un tema siguiente listo (o ya está mezclando)")
        r = self.engine.preview()
        if r is None:
            return None, None, tr("No se pudo armar la previsualización")
        return r[0], r[1], None

    def change_next_move(self):
        """«Cambiar técnica»: elige otra técnica para la próxima mezcla. Devuelve su nombre o None."""
        eng = self.engine
        e = eng.nxt.t.entry if eng.nxt is not None else None
        if e is None:
            return None
        return eng.replan(PROFILES[self.entry_genre(e)])

    def _count_time(self, ce):
        """Contador de minutos: suma el tiempo que de verdad suena música (no pausa, no silencio)."""
        t = time.time()
        dt, self._tick = min(t - self._tick, 1.0), t
        if self.playing and not self.paused and ce is not None and self.engine.running and dt > 0:
            s = self.stats
            s["seconds"] += dt
            g = self.entry_genre(ce)
            s["genres"][g] = s["genres"].get(g, 0.0) + dt
            self._sess_secs += dt
            if self.sess is not None:
                self.sess.tick(ce, dt)
            s["longest"] = max(s["longest"], self._sess_secs)
            self.stats_dirty = True

    def _safe_load(self, e):
        """Si un archivo no se puede abrir, se salta y la fiesta sigue."""
        try:
            return self._load(e)
        except Exception as ex:
            e.status, e.played = "error", True
            self.log(tr("No pude abrir %s: %s") % (e.title, ex))
            return None

    def pause(self, v=None):
        """Pausa / reanuda en el mismo punto (no borra nada)."""
        if v is None:
            v = not self.paused
        if not self.playing or self.engine.cur is None:
            v = False
        self.paused = v
        self.engine.paused = v

    def play(self):
        if not self.playing:
            self.stats["sessions"] += 1
            self._sess_secs = 0.0
            self.stats_dirty = True
            self.sess = SessionLog()
        self.playing = True
        if self.paused:
            self.pause(False)
        if self.auto_rec and not self.rec.active:
            self.start_recording()
        if self.guests_on and self.guest is None:
            self.start_guests()

    # -- botonera
    def fx(self, clave):
        """Toca (o corta) un botón de la botonera, suene o no la música. Devuelve None, o un texto con el problema."""
        bot = self.botonera
        if clave not in [b[0] for b in bot.botones()]:
            return tr("Ese botón ya no existe")
        audio = bot.audio(clave)
        if audio is None:
            return tr("No pude leer ese audio")
        try:
            self.output.start()               # sin música la salida puede estar cerrada
        except Exception as ex:
            return tr("No pude abrir el audio: %s") % str(ex)[:80]
        self.engine.shot(clave, audio, bot.volumen, bot.bajar)
        return None

    # -- pedidos de invitados (beta)
    def start_guests(self):
        """Abre una sesión nueva: servidor local, links nuevos y, si está activado, tapa cerrada sin suspender."""
        if self.guest is not None:
            return
        try:
            gs = guests.GuestSession(get_max_min=lambda: self.guest_max.get(self.session_genre(), 7),
                                     on_approve=self._guest_approved,
                                     now_playing=lambda: self.now.title if self.now is not None else "",
                                     now_thumb=lambda: net.thumb(self.now.vid) if (self.now is not None and self.now.vid) else "",
                                     phone_lib=(self.phone_lib_list, self.phone_lib_add, self.phone_lists, self.phone_list_load),
                                     skip=self.mix_now, get_genre=self._guest_genre,
                                     remote=Remote(self), track_state=self.track_state,
                                     is_open=lambda: self.guests_open,
                                     get_message=lambda: self.guest_msg, name_required=lambda: self.name_required,
                                     classify=classify_text, genre_name=genre_label, on_new=self._guest_new,
                                     admin_add=self.phone_add, admin_playlist=self.phone_playlist, local_search=self.local_search)
            gs.start()
        except Exception as ex:
            self.log(tr("No pude abrir los pedidos de invitados: %s") % ex)
            return
        self.guests_open = True
        self.guest = gs
        keep_awake(True, "invitados")
        msg = tr("Pedidos de invitados activos")
        if self.lid_mode:
            ok, m = guests.lid_mode_on(DATA_DIR)
            self.guest_lid = ok
            msg += tr(" · ") + m
        if gs.ip is None:
            msg += tr(" · no encontré una red local: los celulares no van a poder entrar")
        self.log(msg)

    def stop_guests(self):
        gs, self.guest = self.guest, None
        if gs is not None:
            gs.stop()
            self.log(tr("Pedidos de invitados cerrados"))
        keep_awake(False, "invitados")
        if self.guest_lid:
            guests.lid_mode_off(DATA_DIR)
            self.guest_lid = False

    def set_guests(self, on):
        self.guests_on = bool(on)
        if on and self.playing and self.guest is None:
            self.start_guests()
        elif not on:
            self.stop_guests()

    def _guest_genre(self):
        k = self.session_genre()
        return (None, "") if k == "general" else (k, genre_label(k))

    def _guest_new(self, req):
        """Llegó un pedido: aviso en esta compu (la ventana lo recoge) y, si está activado, en el celular."""
        g = req.get("genre_label") or ""
        self.log(tr("Pedido nuevo: «%s»%s") % (req["title"][:50], " (%s)" % g if g else ""))
        if self.notify_host:
            self.guest_alerts.append(req)
        if self.ntfy_on and self.ntfy_topic:
            txt = tr("Nuevo pedido: %s%s") % (req["title"][:80], " (%s)" % g if g else "")
            threading.Thread(target=guests.ntfy_push, args=(self.ntfy_topic, txt), daemon=True).start()

    def local_search(self, q):
        """Temas de la lista que coinciden con lo que escribió el invitado (todas las palabras), para pedir sin internet."""
        toks = _words(q).split()
        out = []
        if not toks:
            return out
        for e in list(self.entries):
            if e.removed or e is self.now or e.status in ("error", "sin internet"):
                continue
            nt = _words(e.title)
            if all(t in nt for t in toks):
                out.append((nt.find(toks[0]), e))
        out.sort(key=lambda x: (x[0], x[1].order))
        return [dict(id="L" + e.id, title=e.title, duration=(e.info.dur if e.info is not None else None)) for _, e in out]

    def _guest_approved(self, req):
        if str(req.get("id", "")).startswith("L"):                # pedido de un tema que ya estaba en la lista (sin internet)
            e = self._entry(str(req["id"])[1:])
            if e is None:
                self.log(tr("Invitados: «%s» ya no está en la lista") % req["title"][:50])
                return False
            e.guest, e.ggenre, e.who = True, req.get("genre"), req.get("name", "")
            if e.info is not None and self.queue_front(e):
                self.log(tr("Invitados: «%s» pasa como próximo") % req["title"][:50])
            else:
                self.log(tr("Invitados: «%s» va a sonar pronto") % req["title"][:50])
            return e
        e = Entry("https://www.youtube.com/watch?v=" + req["id"], req["title"], None, is_url=True)
        e.guest, e.ggenre, e.who = True, req.get("genre"), req.get("name", "")
        if self._add(e):
            self.log(tr("Invitados: agregué «%s»") % req["title"][:50])
            return e
        self.log(tr("Invitados: «%s» ya estaba en la lista") % req["title"][:50])
        return False

    # -- control (lo usan la ventana y el celular de administrador)
    def _entry(self, eid):
        return next((e for e in self.entries if e.id == str(eid) and not e.removed), None)

    def set_volume(self, v):
        self.engine.volume = max(0.0, min(1.0, float(v)))

    def _drop_next_if_other(self, e):
        """Si el DJ ya tenía cargado otro tema como siguiente (y todavía no empezó a mezclar), lo devuelve a la lista."""
        eng = self.engine
        with eng.lock:
            n = eng.nxt.t.entry if eng.nxt is not None else None
            if n is None or n is e or eng.trans is not None:
                return
            eng.nxt, eng.plan = None, None
        n.status, n.played = "listo", False

    def queue_front(self, e):
        """«Tocar este siguiente»."""
        if e is None or e is self.now or e.info is None or e.status not in ("listo", "tocada", "siguiente"):
            return False
        e.muted = False
        self.queue = [x for x in self.queue if x is not e]
        if e.status != "siguiente":
            self.queue.insert(0, e)
            self._drop_next_if_other(e)
        return True

    def queue_move(self, e, d):
        """Sube (d=-1) o baja (d=+1) un tema en la fila. Si no estaba en la fila, subir lo pone al final de la fila;
        si baja desde el último lugar, vuelve a la elección automática."""
        if e is None or e is self.now or e.info is None or e.status not in ("listo", "tocada"):
            return False
        if e not in self.queue:
            if d < 0:
                e.muted = False
                self.queue.append(e)
                if len(self.queue) == 1:
                    self._drop_next_if_other(e)
            return d < 0
        i = self.queue.index(e)
        j = i + d
        if j >= len(self.queue):
            self.queue.remove(e)
        elif j >= 0:
            self.queue[i], self.queue[j] = self.queue[j], self.queue[i]
            if j == 0:
                self._drop_next_if_other(e)
        return True

    def _fixed(self, e):
        """El tema que suena y el que ya está cargado como siguiente no se mueven: mover uno rompería la mezcla en curso."""
        return e is self.now or e.status in ("sonando", "siguiente")

    def move_entry(self, e, target, after=False):
        """Arrastrar y soltar en la lista: pone `e` antes (o después, si after) de `target`.
        Además lo anota en la fila para que suene según ese lugar: la fila queda ordenada igual que la lista.
        El que suena y el siguiente no se mueven, y nada se puede poner antes de ellos."""
        if e is None or target is None or e is target or e.removed or target.removed or self._fixed(e):
            return False
        if e not in self.entries or target not in self.entries:
            return False
        if self._fixed(target) and not after:
            after = True                                   # no se cuela por delante de lo que está sonando o por sonar
        self.entries.remove(e)
        i = self.entries.index(target) + (1 if after else 0)
        # lo que está fijo arriba (sonando / siguiente) siempre va antes que lo movido
        last_fixed = max([k for k, x in enumerate(self.entries) if self._fixed(x)], default=-1)
        i = max(i, last_fixed + 1)
        self.entries.insert(i, e)
        for o, x in zip(sorted(x.order for x in self.entries), self.entries):    # los números de orden siguen la lista
            x.order = o
        if e.info is not None and e.status in ("listo", "tocada"):
            e.muted = False
            if e not in self.queue:
                self.queue.append(e)
            self.queue.sort(key=self.entries.index)
            if self.queue and self.queue[0] is e:
                self._drop_next_if_other(e)
        return True

    def auto_order(self):
        """«Ordenar por mezcla»: reacomoda lo que todavía no suena para que cada tema mezcle bien con el anterior
        (tempo parecido, tonalidad compatible, energía sin saltos bruscos y dejando para el final lo que soles saltear).
        El que suena y el siguiente no se mueven; lo que todavía no se analizó queda donde está. Devuelve cuántos temas se movieron."""
        slots = [k for k, e in enumerate(self.entries)
                 if not self._fixed(e) and not e.removed and e.info is not None and e.status in ("listo", "tocada")]
        if len(slots) < 3:
            return 0
        pool = [self.entries[k] for k in slots]
        fixed = [e for e in self.entries if self._fixed(e) and e.info is not None]
        prev = fixed[-1].info if fixed else None

        def cost(a, e):
            if a is None:
                return 0.3 * self.gusto.rechazo(e)
            r = min(abs(e.info.bpm * m - a.bpm) / a.bpm for m in (1.0, 2.0, 0.5))
            en = abs(e.info.energy - a.energy) / (a.energy + 1e-9)
            hc = 0.12 * key_cost(a.key, e.info.key, a.key_conf, e.info.key_conf) if self.harmonic else 0.0
            return r + 0.1 * en + hc + 0.3 * self.gusto.rechazo(e)
        if prev is None:                                  # sin tema de arranque: se empieza por el de energía más baja
            first = min(pool, key=lambda e: e.info.energy)
            order, pool, prev = [first], [e for e in pool if e is not first], first.info
        else:
            order = []
        while pool:
            nxt = min(pool, key=lambda e: cost(prev, e))
            order.append(nxt)
            pool.remove(nxt)
            prev = nxt.info
        moved = sum(1 for k, e in zip(slots, order) if self.entries[k] is not e)
        for k, e in zip(slots, order):
            self.entries[k] = e
        for o, x in zip(sorted(x.order for x in self.entries), self.entries):
            x.order = o
        self.queue = [e for e in order if not e.muted]
        if self.queue:
            self._drop_next_if_other(self.queue[0])
        return moved

    def toggle_fav(self, e):
        if e is not None:
            e.fav = not e.fav
            return e.fav

    def toggle_mute(self, e):
        """Silenciar: no suena en esta sesión (sigue en la lista)."""
        if e is None or e is self.now:
            return None
        e.muted = not e.muted
        if e.muted:
            self.queue = [x for x in self.queue if x is not e]
            eng = self.engine
            with eng.lock:
                n = eng.nxt.t.entry if eng.nxt is not None else None
                if n is e and eng.trans is None:
                    eng.nxt, eng.plan = None, None
                    e.status = "listo"
        return e.muted

    def skip_next(self):
        """«Saltar el próximo»: el que estaba por sonar queda para más adelante y el DJ elige otro."""
        eng = self.engine
        with eng.lock:
            n = eng.nxt.t.entry if eng.nxt is not None else None
            if n is None or eng.trans is not None:
                return False
            eng.nxt, eng.plan = None, None
        n.status = "listo"
        self.gusto.salto(n)
        self.log(tr("Salté «%s»; el DJ elige otro") % n.title[:40])
        return True

    def mix_now(self):
        eng = self.engine
        if self.sess is not None:
            self.sess.skips += 1
        cu = eng.cur
        if self.now is not None and cu is not None and eng.trans is None:
            info = cu.t.info
            frac = (cu.pos / 44100.0 - info.active_start) / max(info.play_end - info.active_start, 1.0)
            if frac < 0.5:                       # lo cortaste a la mitad: cuenta como «no me gustó ahora»
                self.gusto.salto(self.now)
        if eng.nxt is not None and eng.trans is None:
            eng.skip()
        elif eng.cur is not None and eng.trans is None:
            self.skip_pending = True

    REINICIO_S = 3.0          # pasado este tiempo, «anterior» primero reinicia el tema

    def prev_track(self):
        """«Anterior», como en Spotify: si el tema ya lleva unos segundos, vuelve a empezar; si recién empezó,
        mezcla hacia el que sonó antes (y después sigue con el que estaba sonando).
        Devuelve "reinicio", "anterior" o None (mezclando o sin música)."""
        eng = self.engine
        with eng.lock:
            cu = eng.cur
            if not self.playing or cu is None or eng.trans is not None:
                return None
            ini = cu.t.info.active_start * SR
            previos = [x for x in self.historial if x in self.entries and not x.removed and not x.muted
                       and x.info is not None and x.status in ("tocada", "listo") and x is not self.now]
            if self._volviendo is not None and self._volviendo.status != "error":   # ya está volviendo: no encadenar pedidos
                return None
            if cu.pos - ini > self.REINICIO_S * SR or not previos:
                cu.pos = ini
                return "reinicio"
            e, actual = previos[-1], self.now
            self.historial = self.historial[:next(i for i, x in enumerate(self.historial) if x is e)]
            self._drop_next_if_other(e)
            ya = eng.nxt is not None and eng.nxt.t.entry is e
            resto = [x for x in self.queue if x is not e and x is not actual]
            self.queue = ([] if ya else [e]) + ([actual] if actual is not None else []) + resto
            self._volviendo = e
        if ya:
            eng.skip()
        else:
            self.skip_pending = True
        return "anterior"

    def start_from(self, e):
        """Doble clic: arrancar desde este tema (si ya suena música, entra en la próxima mezcla)."""
        if e is None or e.info is None:
            return False
        if e is self.now:
            return True
        if not self.queue_front(e):
            return False
        if self.playing and self.engine.cur is not None:
            self.skip_pending = True
        else:
            self.play()
        return True

    def _ramp(self, a, b, secs, then=None):
        def run():
            n = max(1, int(secs / 0.05))
            for i in range(1, n + 1):
                self.engine.volume = a + (b - a) * i / n
                time.sleep(0.05)
            if then:
                then()
        threading.Thread(target=run, daemon=True).start()

    def panic_toggle(self):
        """Pausa de emergencia: baja el volumen a cero en 1,5 s y pausa; al volver, sube de a poco."""
        if not self.playing or self.engine.cur is None:
            return False
        if self.panic_on:
            vol = self._panic_vol if self._panic_vol is not None else 0.9
            self.engine.volume = 0.0
            self.pause(False)
            self.panic_on = False
            self._ramp(0.0, vol, 1.5)
        else:
            self.panic_on = True
            self._panic_vol = vol = self.engine.volume

            def done():
                self.pause(True)
                self.engine.volume = vol
            self._ramp(vol, 0.0, 1.5, done)
        return True

    def track_state(self, e):
        """Dónde está un tema de la lista, para decirle al invitado que lo pidió: (estado, minutos aproximados)."""
        if e is None or e.removed or e not in self.entries:
            return ("quitado", 0)
        eng = self.engine
        cur = eng.cur
        left = max(0.0, cur.t.info.dur - cur.pos / SR) if cur is not None else 0.0
        if e is self.now:
            return ("sonando", 0)
        nxt = eng.nxt.t.entry if eng.nxt is not None else None
        if e is nxt:
            return ("siguiente", int(round(left / 60.0)))
        if e.status == "tocada" or (e.played and e.status != "listo"):
            return ("tocada", 0)
        durs = [x.info.dur for x in self.entries if x.info is not None] or [210.0]
        avg = max(90.0, sum(durs) / len(durs) - 15.0)
        ahead = 1 if nxt is not None else 0
        if e in self.queue:
            ahead += self.queue.index(e)
        else:
            ahead += len(self.queue) + sum(1 for x in self.entries if x.guest and not x.played and x.order < e.order
                                           and x is not e and x not in self.queue and not x.removed)
        return (tr("en lista"), int(round((left + ahead * avg) / 60.0)))

    def start_recording(self):
        try:
            path = self.rec.start(self.rec_dir)
            self._rec_seen = set()
            self.engine.rec = self.rec
            self.log(tr("Grabando el set en %s") % path)
        except Exception as ex:
            self.log(tr("No pude empezar a grabar: %s") % ex)

    def stop_recording(self):
        self.engine.rec = None
        path = self.rec.stop()
        if path:
            self.log(tr("Set guardado: %s") % path)
            if self.rec.dropped:
                self.log(tr("Ojo: el disco se atrasó y se perdieron %d fragmentos de audio en la grabación") % self.rec.dropped)
        return path

    def save_entries(self, entries, folder):
        threading.Thread(target=self._save_worker, args=(list(entries), folder), daemon=True).start()

    def _save_worker(self, entries, folder):
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception as ex:
            self.log(tr("No pude usar esa carpeta: %s") % ex)
            return
        ok = ya = pend = 0
        size = 0
        for i, e in enumerate(entries, 1):
            if not e.path or not os.path.exists(e.path):
                pend += 1
                continue
            base = safe_name(e.title)
            if any(os.path.exists(os.path.join(folder, base + x)) for x in AUDIO_EXT):
                ya += 1
                continue
            try:
                self.log(tr("Guardando %d de %d: %s") % (i, len(entries), e.title[:40]))
                dst = save_track(e.path, e.title, e.cuts or None, folder, self.save_quality)
                size += os.path.getsize(dst)
                ok += 1
            except Exception as ex:
                self.log(tr("No pude guardar %s: %s") % (e.title[:40], ex))
        extra = ""
        if ya:
            extra += tr(" · %d ya estaban") % ya
        if pend:
            extra += tr(" · %d todavía no se descargaron (probá de nuevo en un rato)") % pend
        self.log(tr("Guardadas %d canciones (%s) en %s%s") % (ok, human(size), folder, extra))

    def stop(self):
        """Detiene la fiesta. Devuelve el resumen de la sesión (o None si fue demasiado corta)."""
        self.historial, self._volviendo = [], None
        was = self.playing
        self.playing = False
        self.paused = False
        if self.rec.active:
            self.stop_recording()
        reqs = None
        if self.guest is not None:
            with self.guest.lock:
                reqs = [dict(q) for q in self.guest.reqs.values()]
        self.stop_guests()
        summary = None
        if was and self.sess is not None:
            try:
                summary = self.sess.summary(reqs)
            except Exception as ex:
                self.log(tr("No pude armar el resumen de la sesión: %s") % ex)
        self.sess = None
        if has_summary(summary):
            save_last(summary)
        else:
            summary = None
        self.engine.reset()
        self.output.stop()
        self.queue = []
        self.panic_on = False
        for e in self.entries:
            if e.status in ("sonando", "siguiente", "tocada"):
                e.status = "listo"
            e.played = False
        self.now = None
        self.set_n = 0
        return summary
