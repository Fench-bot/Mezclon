"""Estado de Configuración: aplica lo guardado al DJ al arrancar y guarda sin pisar lo que no es de esta pantalla."""
import os

from .. import aipack, guests, i18n, net
from ..analysis import NORM
from ..biblioteca import LIMITS_GB
from ..config import load_config, save_config
from ..core import ARCS, RECENT_STARTS
from ..stats import load_stats

LOUD_STEPS = [(-20.0, "Bajo"), (-17.5, "Normal"), (-15.0, "Alto")]       # sonoridad objetivo (escala aprox. de LUFS)
ARC_NAMES = [("ola", "Ola (sube y baja)"), ("subida", "Subida (de menos a más)"), ("pico", "Pico (arriba y se mantiene)"),
             ("off", "Sin curva (solo por tempo y tono)")]


def aplicar_config(dj, cfg=None):
    """Lleva la configuración guardada al DJ y a los módulos que la usan (se hace una sola vez por DJ)."""
    if getattr(dj, "_cfg_aplicada", False):
        return
    cfg = cfg or load_config()
    net.set_mode(cfg["net_mode"])
    net.set_cookies(cfg["yt_cookies"])
    dj.arc = cfg["energy_arc"] if cfg["energy_arc"] in ARCS else "ola"
    dj.cache_gb = cfg["cache_gb"] if cfg["cache_gb"] in LIMITS_GB else 2
    NORM["on"], dj.harmonic, dj.auto_rec = cfg["norm"], cfg["harmonic"], cfg["auto_rec"]
    NORM["level"], NORM["target"] = bool(cfg["norm_level"]), float(cfg["norm_target"])
    aipack.CFG["on"], aipack.CFG["gpu"] = bool(cfg["ai_on"]), bool(cfg["ai_gpu"])
    dj.rec_dir = os.path.join(cfg["save_dir"], "Sets")
    dj.guests_on, dj.lid_mode, dj.guest_max = cfg["guests_on"], cfg["lid_mode"], dict(cfg["guest_max"])
    dj.recent_starts = [k for k in cfg["recent_starts"] if isinstance(k, str)][:RECENT_STARTS]
    dj.guest_boost, dj.notify_host, dj.ntfy_on, dj.ntfy_topic = cfg["guest_boost"], cfg["notify_host"], cfg["ntfy_on"], cfg["ntfy_topic"]
    dj.stats = load_stats()
    dj.guest_msg = cfg["guest_msg"]
    dj.name_required = cfg["name_required"]
    dj.smart, dj.repeat, dj.engine.fx_on, dj.clean = cfg["smart"], cfg["repeat"], cfg["fx"], cfg["clean"]
    dj.engine.dj_mode = bool(cfg.get("dj_mode", True))
    dj.save_quality = cfg["quality"]
    dj.preview_dev = cfg["preview_dev"]
    dj.engine.meq.set_gains(list(cfg["eq"]))
    dj._cfg_aplicada = True


def guardar(dj, **cambios):
    """Lee la configuración del disco, actualiza lo que sale del estado vivo del DJ más `cambios`, y la escribe.
    No toca claves de otras pantallas (favoritos, mensaje a invitados, posición de la ventana…)."""
    cfg = load_config()
    cfg.update({"smart": bool(dj.smart), "repeat": bool(dj.repeat), "fx": bool(dj.engine.fx_on), "clean": bool(dj.clean),
                "quality": dj.save_quality, "net_mode": net.get_mode(), "yt_cookies": net.get_cookies(),
                "norm": bool(NORM["on"]), "norm_level": bool(NORM["level"]), "norm_target": float(NORM["target"]),
                "harmonic": bool(dj.harmonic), "energy_arc": dj.arc, "cache_gb": int(dj.cache_gb), "auto_rec": bool(dj.auto_rec),
                "ai_on": bool(aipack.CFG["on"]), "ai_gpu": bool(aipack.CFG["gpu"]),
                "lid_mode": bool(dj.lid_mode), "guest_max": dict(dj.guest_max), "guest_boost": int(dj.guest_boost),
                "notify_host": bool(dj.notify_host), "ntfy_on": bool(dj.ntfy_on), "ntfy_topic": dj.ntfy_topic,
                "preview_dev": dj.preview_dev or ""})
    cfg.update(cambios)
    save_config(cfg)
    return cfg


def idioma_actual():
    return i18n.get_lang()
