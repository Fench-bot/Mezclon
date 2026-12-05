"""Contador de minutos («Mis números»)."""
import os
import json
import re
import shutil
import datetime


from .util import read_json
from .constants import DATA_DIR

STATS_PATH = os.path.join(DATA_DIR, "stats.json")


def new_stats():
    return {"seconds": 0.0, "sessions": 0, "tracks": 0, "requests": 0, "genres": {}, "longest": 0.0,
            "since": datetime.date.today().isoformat()}


def load_stats():
    """Contador de reproducción: se guarda en ~/.mezclon y sobrevive a sesiones y actualizaciones."""
    s = new_stats()
    for path in (STATS_PATH, STATS_PATH + ".bak"):
        try:
            d = read_json(path)
            for k in ("seconds", "longest"):
                if isinstance(d.get(k), (int, float)) and d[k] >= 0:
                    s[k] = float(d[k])
            for k in ("sessions", "tracks", "requests"):
                if isinstance(d.get(k), int) and d[k] >= 0:
                    s[k] = d[k]
            if isinstance(d.get("genres"), dict):
                s["genres"] = {str(g): float(v) for g, v in d["genres"].items() if isinstance(v, (int, float)) and v >= 0}
            if isinstance(d.get("since"), str) and re.fullmatch(r"\d{4}-\d\d-\d\d", d["since"]):
                s["since"] = d["since"]
            return s
        except Exception:
            continue
    return s


def save_stats(s):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = STATS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(s, f)
        if os.path.exists(STATS_PATH):
            shutil.copyfile(STATS_PATH, STATS_PATH + ".bak")
        os.replace(tmp, STATS_PATH)
    except Exception:
        pass


def fmt_minutes(seconds):
    m = int(seconds // 60)
    return "%d h %02d min" % (m // 60, m % 60) if m >= 60 else "%d min" % m
