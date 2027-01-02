"""Descubrir: temas que no tenés, sacados de la mezcla que YouTube arma a partir de los que más escuchás."""
import os
import random
import re
import threading

from . import guests, net
from .constants import DATA_DIR
from .entry import norm_title
from .util import read_json, write_json

PATH = os.path.join(DATA_DIR, "descubrir.json")
DUR_MIN, DUR_MAX = 60, 600
SEMILLAS = 4
_lock = threading.Lock()


def descartados(path=None):
    try:
        return set(str(v) for v in read_json(path or PATH).get("no", []))
    except Exception:
        return set()


def descartar(vid, path=None):
    path = path or PATH
    with _lock:
        no = [v for v in _lista(path) if v != vid] + [vid]
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write_json(path, {"no": no[-2000:]})
        except OSError:
            pass


def _lista(path):
    try:
        return [str(v) for v in read_json(path).get("no", [])]
    except Exception:
        return []


def _puntaje(it, gusto):
    """Cuánto te gusta un tema: veces que sonó, menos si lo salteás."""
    saltos = 0.0
    for k in ("t:" + norm_title(it.get("title") or ""), "yt:" + it["id"]):
        v = gusto.d.get(k)
        if v and v[0] + v[1] >= 2:
            saltos = max(saltos, float(v[1]) / (v[0] + v[1]))
    return (it.get("plays", 0) + 0.2) * (1.0 - saltos)


def semillas(bib, gusto, rng=None, n=SEMILLAS):
    """[(id, título, ¿es de lo que más escuchás?)]: se sortean entre tus 12 temas preferidos, así «otras» da otra cosa."""
    rng = rng or random.Random()
    with bib._lock:
        items = [dict(it) for it in bib.items.values() if re.fullmatch(r"[A-Za-z0-9_-]{11}", it.get("id") or "")]
    items.sort(key=lambda it: (_puntaje(it, gusto), it.get("last", 0)), reverse=True)
    top = [it for it in items[:12] if _puntaje(it, gusto) > 0]
    elegidas = rng.sample(top, min(n, len(top)))
    return [(it["id"], it.get("title") or it["id"], it.get("plays", 0) >= 3) for it in elegidas]


def mezcla_de(vid, n=15):
    """Los videos que YouTube encadena a partir de este. Puede tirar excepciones de red."""
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True, "playlistend": n,
            **net.ydl_opts(interactive=True)}
    with net.make_ydl(yt_dlp, opts) as y:
        info = y.extract_info("https://www.youtube.com/watch?v=%s&list=RD%s" % (vid, vid), download=False)
    return list((info or {}).get("entries") or [])


def sugerir(bib, gusto, vistos=(), total=12, rng=None, mezcla=None):
    """[{id, title, channel, dur, semilla, mucho}] intercalando las semillas. Si todas las búsquedas fallan, tira el error."""
    from .biblioteca import normalize_results
    mezcla = mezcla or mezcla_de
    sem = semillas(bib, gusto, rng)
    if not sem:
        return []
    with bib._lock:
        tengo = set(bib.items)
        nombres = {guests._core(it.get("title")) for it in bib.items.values()}
    fuera = tengo | descartados() | set(vistos)
    colas, error = [], None
    for vid, titulo, mucho in sem:
        try:
            res = normalize_results(mezcla(vid))
        except Exception as ex:
            error = ex
            continue
        colas.append([dict(r, semilla=titulo, mucho=mucho) for r in res])
    if not colas and error is not None:
        raise error
    out = []
    while len(out) < total and any(colas):
        for c in colas:
            while c:
                r = c.pop(0)
                core = guests._core(r["title"])
                if r["id"] in fuera or (core and core in nombres) or (r["dur"] and not DUR_MIN <= r["dur"] <= DUR_MAX):
                    continue
                fuera.add(r["id"])
                nombres.add(core)
                out.append(r)
                break
            if len(out) >= total:
                break
    return out
