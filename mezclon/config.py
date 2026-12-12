"""Configuración guardada."""
import os
import json
import re


from . import guests
from .constants import DATA_DIR
from .portable import PORTABLE, library_default
from .media import QUALITIES


# ---------------------------------------------------------------------------
# Interfaz: mesa de DJ
# ---------------------------------------------------------------------------
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

DEFAULTS = {"smart": True, "repeat": True, "fx": False, "clean": True,
            "save_dir": library_default() if PORTABLE else os.path.join(os.path.expanduser("~"), "Music"), "ask_dir": True, "quality": "light", "auto_update": True, "net_mode": "auto", "yt_cookies": "", "last_check": 0.0, "norm": True, "norm_level": True, "norm_target": -17.5, "harmonic": True, "auto_rec": False, "wr_preset": "auto", "preview_dev": "", "voice_on": False, "voice_id": "", "voice_every": 4, "voice_vol": 0.9, "voice_phrases": "", "ai_on": True, "ai_gpu": True,
            "guests_on": False, "lid_mode": True, "guest_max": dict(guests.DEFAULT_MAX_MIN), "eq": [0.0, 0.0, 0.0, 0.0, 0.0],
            "guest_boost": 25, "notify_host": True, "ntfy_on": False, "ntfy_topic": "", "recent_starts": [], "seen_version": "",
            "theme": "dark", "guest_msg": "", "favs": [], "music_root": "", "setup_done": False, "name_required": True, "wrapped_on": True, "lang": ""}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf8") as f:
            data = json.load(f)
        for k in DEFAULTS:
            if k in data and type(data[k]) is type(DEFAULTS[k]):
                cfg[k] = data[k]
        if cfg["quality"] not in QUALITIES:
            cfg["quality"] = "light"
        eq = cfg["eq"]
        if len(eq) != 5 or not all(isinstance(v, (int, float)) for v in eq):
            cfg["eq"] = list(DEFAULTS["eq"])
        else:
            cfg["eq"] = [float(max(-12, min(12, v))) for v in eq]
        gm = dict(guests.DEFAULT_MAX_MIN)
        if isinstance(data.get("guest_max"), dict):
            for k in gm:
                v = data["guest_max"].get(k)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    gm[k] = int(max(1, min(30, v)))
        cfg["guest_max"] = gm
        cfg["guest_boost"] = int(max(0, min(90, cfg["guest_boost"])))
        if cfg["lang"] not in ("", "es", "en"):
            cfg["lang"] = ""
        if cfg["theme"] not in ("dark", "light"):
            cfg["theme"] = "dark"
        cfg["guest_msg"] = re.sub(r"[\x00-\x1f\x7f]", " ", cfg["guest_msg"])[:120]
        cfg["favs"] = [k for k in cfg["favs"] if isinstance(k, str)][:400]
        if not re.match(r"^[A-Za-z0-9_-]{8,64}$", cfg["ntfy_topic"] or ""):
            cfg["ntfy_topic"] = ""
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except Exception:
        pass
