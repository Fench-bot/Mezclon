"""Paquete IA (opcional): un modelo liviano que detecta beats y compases con más precisión que el análisis propio.
- El programa base NO lo necesita: sin el paquete, el Motor 2 usa su análisis de siempre (ritmo.py / forma.py).
- Se descarga una sola vez desde Configuración y después funciona sin internet (vive en la carpeta de datos del programa).
- Corre en CPU. Si la PC tiene placa de video compatible (DirectML en Windows, CUDA) la usa sola; el modelo es chico
  (decenas de MB de memoria de video como mucho), y si la placa falla o no alcanza se vuelve a la CPU sin avisar.
- Cualquier error (paquete roto, modelo raro, resultado dudoso) = se usa el análisis propio. Nunca se corta la música por esto."""
import hashlib
import json
import os
import shutil
import sys
import sysconfig
import threading
import urllib.request
import zipfile

import numpy as np

from .constants import DATA_DIR
from .i18n import tr
from .util import read_json, write_json

PACK_DIR = os.path.join(DATA_DIR, "ia")
MANIFEST_URL = "https://github.com/Fench-bot/mezclon/releases/download/ia-pack/manifest.json"
MODEL_FILE = "beat.onnx"
RUNTIME_DIR = "runtime"
CFG = {"on": True, "gpu": True}          # Configuración: usar el paquete si está instalado / permitir placa de video

SR_M, FFT, HOP_M, MELS, FPS_M = 22050, 1024, 441, 128, 50.0        # lo que espera el modelo (50 cuadros por segundo)
CHUNK, OVER = 1500, 150                                            # cuadros por pasada y solape (para no armar atención sobre un tema entero)
MAX_BYTES = 400 * 1024 * 1024
_S = {"sess": None, "prov": "", "fail": 0, "lock": threading.RLock(), "run": threading.Lock()}
FLAG, NOGPU, OFF = "running.flag", "nogpu.flag", "off.flag"      # marcas para detectar si el programa se cerró de golpe usando el modelo


def _flag_check():
    """Si la vez anterior el programa se cerró a la mitad de una pasada del modelo, no se vuelve a probar lo mismo."""
    try:
        f = _p(FLAG)
        if os.path.exists(f):
            prov = open(f).read().strip()
            os.remove(f)
            open(_p(OFF if prov == "CPU" else NOGPU), "w").write(prov)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Estado y archivos
# ---------------------------------------------------------------------------
def _p(*a):
    return os.path.join(PACK_DIR, *a)


def manifest():
    try:
        m = read_json(_p("manifest.json"))
        return m if isinstance(m, dict) else None
    except Exception:
        return None


def runtime_path():
    d = _p(RUNTIME_DIR)
    return d if os.path.isdir(os.path.join(d, "onnxruntime")) else None


def _activate_runtime():
    d = runtime_path()
    if d and d not in sys.path:
        sys.path.insert(0, d)


def _purge_ort():
    for k in [k for k in sys.modules if k == "onnxruntime" or k.startswith("onnxruntime.")]:
        sys.modules.pop(k, None)


_ORT_LOCK = threading.RLock()


def _ort():
    """El módulo onnxruntime, o None si no está o está roto (por ejemplo una carpeta vacía que se hace pasar por el módulo).
    Con candado: si la pantalla y la instalación lo piden a la vez, no se ve un módulo a medio cargar."""
    with _ORT_LOCK:
        _activate_runtime()
        try:
            import onnxruntime as ort
            if hasattr(ort, "SessionOptions") and hasattr(ort, "InferenceSession"):
                ort.SessionOptions()                       # prueba real: que el módulo nativo cargó de verdad
                return ort
            _S["ort_err"] = "onnxruntime incompleto (%s)" % (getattr(ort, "__file__", None) or list(getattr(ort, "__path__", []))[:1])
        except BaseException as ex:
            _S["ort_err"] = "%s: %s" % (type(ex).__name__, ex)
        _purge_ort()
        return None


def installed():
    return os.path.isfile(_p(MODEL_FILE)) and manifest() is not None and _ort() is not None


def ready():
    """¿Se puede usar ahora? (instalado, activado en Configuración y sin fallas repetidas)."""
    if "checked" not in _S:
        _S["checked"] = True
        _flag_check()
    return bool(CFG["on"]) and _S["fail"] < 3 and not os.path.exists(_p(OFF)) and installed()


def status():
    """Para la pantalla de Configuración: (estado, texto corto)."""
    if not installed():
        return "off", tr("No instalado: el DJ usa su análisis propio (funciona igual)")
    if not CFG["on"]:
        return "paused", tr("Instalado pero apagado")
    if os.path.exists(_p(OFF)) or _S["fail"] >= 3:
        return "error", tr("Instalado, pero falló varias veces: se usa el análisis propio")
    prov = _S["prov"] or tr("listo")
    return "on", tr("Activo") + " · " + prov


def size_bytes():
    n = 0
    for r, _, fs in os.walk(PACK_DIR):
        for f in fs:
            try:
                n += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return n


def remove():
    with _S["lock"]:
        _S["sess"], _S["prov"], _S["fail"] = None, "", 0
        shutil.rmtree(PACK_DIR, ignore_errors=True)
        for k in [k for k in sys.modules if k == "onnxruntime" or k.startswith("onnxruntime.")]:
            sys.modules.pop(k, None)


# ---------------------------------------------------------------------------
# Descarga
# ---------------------------------------------------------------------------
def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mezclon"})
    return urllib.request.urlopen(req, timeout=timeout)


def _download(url, dest, sha256, progress=None, cancel=None, done=0, total=0):
    """Baja a un archivo temporal, verifica el hash y recién ahí lo deja en su lugar."""
    tmp = dest + ".part"
    h = hashlib.sha256()
    n = 0
    with _get(url) as r, open(tmp, "wb") as f:
        while True:
            if cancel is not None and cancel.is_set():
                raise RuntimeError(tr("cancelado"))
            b = r.read(256 * 1024)
            if not b:
                break
            n += len(b)
            if n > MAX_BYTES:
                raise RuntimeError(tr("archivo demasiado grande"))
            h.update(b)
            f.write(b)
            if progress:
                progress(done + n, max(total, done + n))
    if sha256 and h.hexdigest().lower() != str(sha256).lower():
        os.remove(tmp)
        raise RuntimeError(tr("la descarga no coincide con su firma (se descartó)"))
    os.replace(tmp, dest)
    return n


def wheel_tags():
    """(etiqueta de Python, trozos que debe tener la etiqueta de plataforma) de esta PC."""
    py = "cp%d%d" % sys.version_info[:2]
    plat = sysconfig.get_platform().replace("-", "_").replace(".", "_")
    if plat.startswith("win"):
        req = ("win_amd64",) if "amd64" in plat else ("win32",)
    elif plat.startswith("linux"):
        req = ("manylinux", "aarch64" if "aarch64" in plat else "x86_64")
    elif plat.startswith("macosx"):
        req = ("macosx",)
    else:
        req = (plat,)
    return py, req


def pick_wheel(meta, py, req):
    """Elige la versión estable más nueva de `meta` (JSON de PyPI) con rueda para esta PC. Devuelve (versión, url, sha256, tamaño) o None."""
    from .libs import is_stable, ver_tuple
    best = None
    for ver, files in (meta.get("releases") or {}).items():
        if not is_stable(ver):
            continue
        for f in files:
            fn = f.get("filename", "")
            if f.get("packagetype") != "bdist_wheel" or f.get("yanked") or not fn.endswith(".whl"):
                continue
            parts = fn[:-4].split("-")
            if len(parts) < 5 or parts[2] != py or parts[3] != py:
                continue
            if not all(p in parts[4] for p in req):
                continue
            key = ver_tuple(ver)
            if best is None or key > best[0]:
                best = (key, ver, f["url"], (f.get("digests") or {}).get("sha256", ""), int(f.get("size") or 0))
    return None if best is None else best[1:]


def _safe_extract(zpath, dest):
    with zipfile.ZipFile(zpath) as z:
        root = os.path.realpath(dest)
        for m in z.infolist():
            tgt = os.path.realpath(os.path.join(dest, m.filename))
            if tgt != root and not tgt.startswith(root + os.sep):
                raise RuntimeError("zip inseguro")
        z.extractall(dest)


def runtime_package():
    return "onnxruntime-directml" if sys.platform.startswith("win") and CFG.get("gpu", True) else "onnxruntime"


def _check_url(url):
    if not (str(url).startswith("https://") or str(url).startswith("http://127.0.0.1")):
        raise ValueError("url")
    return str(url)


def _fetch_manifest():
    with _get(MANIFEST_URL) as r:
        raw = r.read(1 << 20)
    try:
        txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        txt = raw.decode("cp1252", "replace")                         # manifest guardado en Windows con la codificación de la PC
    return json.loads(txt)


def _ensure_runtime(progress=None, cancel=None, done=0):
    """Si no está, baja el motor de ejecución (onnxruntime) de PyPI, con su hash, y lo deja listo."""
    if _ort() is not None:
        return
    if runtime_path():                                                 # hay algo, pero no sirve: se rehace desde cero
        shutil.rmtree(_p(RUNTIME_DIR), ignore_errors=True)
        _purge_ort()
    py, req = wheel_tags()
    got = None
    for pkg in (runtime_package(), "onnxruntime"):
        with _get("https://pypi.org/pypi/%s/json" % pkg) as r:
            meta = json.loads(r.read(40 << 20).decode("utf-8"))
        got = pick_wheel(meta, py, req)
        if got:
            break
    if not got:
        raise RuntimeError(tr("No hay motor de IA para esta PC"))
    ver, wurl, wsha, wsize = got
    whl = _p("runtime.whl")
    _download(wurl, whl, wsha, progress, cancel, done, done + wsize)
    shutil.rmtree(_p(RUNTIME_DIR), ignore_errors=True)
    _safe_extract(whl, _p(RUNTIME_DIR))
    os.remove(whl)
    if _ort() is None:
        raise RuntimeError(tr("El motor de IA no arrancó en esta PC") + " (%s)" % _S.get("ort_err", ""))


def install(progress=None, cancel=None):
    """Baja el modelo, el motor de ejecución (onnxruntime) y la voz por defecto, y los deja listos.
    Lanza RuntimeError con un mensaje claro si algo falla. Si solo falla la voz, el Paquete IA queda instalado y se avisa en el resultado."""
    from . import net
    if net.offline():
        raise RuntimeError(tr("Sin internet: el Paquete IA se baja una sola vez, con conexión"))
    os.makedirs(PACK_DIR, exist_ok=True)
    note = ""
    try:
        man = _fetch_manifest()
        model = man["model"]
        url, sha = _check_url(model["url"]), str(model["sha256"])
        total = int(model.get("size") or 0)
        _download(url, _p(MODEL_FILE), sha, progress, cancel, 0, total)
        _ensure_runtime(progress, cancel, total)
        write_json(_p("manifest.json"), man)
        _S["sess"], _S["fail"] = None, 0
        session()                                                      # prueba real: si no abre el modelo, no queda «instalado»
        if _S["sess"] is None:
            raise RuntimeError(tr("El modelo no se pudo abrir en esta PC"))
    except Exception:
        remove()
        raise
    dv = man.get("default_voice")
    if dv and any(v.get("id") == dv for v in man.get("voices", [])):
        try:
            install_voice(dv, progress, cancel, _man=man)
        except Exception as ex:
            note = tr("La voz no se pudo bajar") + ": " + str(ex)
    return note


# ---------------------------------------------------------------------------
# Voces de Mezclón (Piper, ONNX): se bajan por separado y viven en la carpeta del paquete
# ---------------------------------------------------------------------------
VOICE_ID = __import__("re").compile(r"^[A-Za-z0-9_.-]{1,60}$")


def _vdir():
    return _p("voices")


def voices():
    """Voces que ofrece el paquete (según su manifest): lista de dict(id, name, desc, installed)."""
    m = manifest() or {}
    out = []
    for v in m.get("voices", []):
        vid = str(v.get("id", ""))
        if not VOICE_ID.match(vid):
            continue
        out.append(dict(id=vid, name=str(v.get("name") or vid), desc=str(v.get("desc") or ""), lang=str(v.get("lang") or "es-AR"),
                        gender=str(v.get("gender") or ""), size=int((v.get("onnx") or {}).get("size") or 0), installed=voice_paths(vid) is not None))
    return out


def voice_info(vid):
    return next((v for v in voices() if v["id"] == vid), None)


def voice_paths(vid):
    """(onnx, json) de una voz instalada, o None."""
    if not VOICE_ID.match(str(vid or "")):
        return None
    o, j = os.path.join(_vdir(), vid + ".onnx"), os.path.join(_vdir(), vid + ".onnx.json")
    return (o, j) if os.path.isfile(o) and os.path.isfile(j) else None


def install_voice(vid, progress=None, cancel=None, _man=None):
    """Baja una voz del manifest (modelo + configuración, cada uno con su firma). Si falta el motor de ejecución, lo baja también."""
    from . import net
    if net.offline():
        raise RuntimeError(tr("Sin internet: el Paquete IA se baja una sola vez, con conexión"))
    if not VOICE_ID.match(str(vid or "")):
        raise RuntimeError("voz")
    os.makedirs(_vdir(), exist_ok=True)
    man = _man or _fetch_manifest()
    v = next((x for x in man.get("voices", []) if x.get("id") == vid), None)
    if v is None:
        raise RuntimeError(tr("Esa voz no está disponible"))
    total = int(v["onnx"].get("size") or 0) + int(v["config"].get("size") or 0)
    done = _download(_check_url(v["config"]["url"]), os.path.join(_vdir(), vid + ".onnx.json"), str(v["config"]["sha256"]), progress, cancel, 0, total)
    try:
        _download(_check_url(v["onnx"]["url"]), os.path.join(_vdir(), vid + ".onnx"), str(v["onnx"]["sha256"]), progress, cancel, done, total)
        _ensure_runtime(progress, cancel, total)
    except Exception:
        remove_voice(vid)
        raise
    if _man is None:
        write_json(_p("manifest.json"), man)


def remove_voice(vid):
    for ext in (".onnx", ".onnx.json"):
        try:
            os.remove(os.path.join(_vdir(), str(vid) + ext))
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Ejecución
# ---------------------------------------------------------------------------
def providers(ort, gpu=True):
    """Orden de proveedores: placa de video (si hay y está permitida) y siempre CPU de respaldo."""
    av = list(ort.get_available_providers())
    gpu = gpu and not os.path.exists(_p(NOGPU))
    pref = [p for p in ("DmlExecutionProvider", "CUDAExecutionProvider") if gpu and p in av]
    return pref + ["CPUExecutionProvider"]


def _prov_name(p):
    return {"DmlExecutionProvider": tr("placa de video"), "CUDAExecutionProvider": tr("placa de video"),
            "CPUExecutionProvider": "CPU"}.get(p, p)


def session():
    with _S["lock"]:
        if _S["sess"] is not None:
            return _S["sess"]
        ort = _ort()
        if ort is None or not os.path.isfile(_p(MODEL_FILE)):
            return None
        so = ort.SessionOptions()
        so.log_severity_level = 3
        so.enable_mem_pattern = False                  # lo pide DirectML
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        so.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))        # sin pelear la CPU con el audio que está sonando
        for prov in (providers(ort, CFG["gpu"]), ["CPUExecutionProvider"]):
            try:
                s = ort.InferenceSession(_p(MODEL_FILE), so, providers=prov)
                x = np.zeros((1, 200, MELS), np.float32)                              # prueba: si la placa de video falla acá, cae a CPU
                with _S["run"]:
                    s.run(None, {s.get_inputs()[0].name: x})
                _S["sess"], _S["prov"] = s, _prov_name(prov[0])
                return s
            except Exception:
                continue
        return None


# -- espectrograma (igual al de entrenamiento: mel de 128 bandas, escala Slaney, log1p(1000 x))
def _hz2mel(f):
    f = np.asarray(f, np.float64)
    lin = f / (200.0 / 3)
    return np.where(f >= 1000.0, 15.0 + np.log(np.maximum(f, 1e-9) / 1000.0) / (np.log(6.4) / 27.0), lin)


def _mel2hz(m):
    m = np.asarray(m, np.float64)
    return np.where(m >= 15.0, 1000.0 * np.exp((np.log(6.4) / 27.0) * (m - 15.0)), (200.0 / 3) * m)


def mel_bank(sr=SR_M, n_fft=FFT, n_mels=MELS, fmin=30.0, fmax=11000.0):
    fr = np.linspace(0, sr / 2, n_fft // 2 + 1)
    pts = _mel2hz(np.linspace(_hz2mel(fmin), _hz2mel(fmax), n_mels + 2))
    fb = np.zeros((n_mels, len(fr)))
    for i in range(n_mels):
        lo, c, hi = pts[i], pts[i + 1], pts[i + 2]
        up, dn = (fr - lo) / max(c - lo, 1e-9), (hi - fr) / max(hi - c, 1e-9)
        fb[i] = np.maximum(0, np.minimum(up, dn)) * (2.0 / (hi - lo))            # normalización Slaney
    return fb.astype(np.float32)


_FB = {}


def log_mel(y):
    """y: mono a 22050 Hz. Devuelve (cuadros, 128) a 50 cuadros por segundo."""
    if "fb" not in _FB:
        _FB["fb"] = mel_bank()
    y = np.asarray(y, np.float32)
    pad = FFT // 2
    y = np.pad(y, pad, mode="reflect")
    n = 1 + (len(y) - FFT) // HOP_M
    w = np.hanning(FFT + 1)[:-1].astype(np.float32)
    out = np.empty((n, MELS), np.float32)
    for s in range(0, n, 2048):
        e = min(n, s + 2048)
        idx = (np.arange(s, e) * HOP_M)[:, None] + np.arange(FFT)[None, :]
        mag = np.abs(np.fft.rfft(y[idx] * w, axis=1)) / np.sqrt((w ** 2).sum())
        out[s:e] = mag @ _FB["fb"].T
    return np.log1p(1000.0 * out)


def _peaks(logit, k=7):
    """Picos de la salida del modelo: positivos y máximos en una ventana de k cuadros."""
    from scipy.ndimage import maximum_filter1d
    mx = maximum_filter1d(logit, k, mode="nearest")
    idx = np.where((logit > 0) & (logit >= mx))[0]
    if len(idx) > 1:                                              # dos picos pegados = uno
        keep = [idx[0]]
        for i in idx[1:]:
            if i - keep[-1] > 1:
                keep.append(i)
        idx = np.array(keep)
    return idx


def run_model(y):
    """Corre el modelo por tramos y devuelve (logits de beat, logits de downbeat) por cuadro, o None."""
    s = session()
    if s is None:
        return None
    spec = log_mel(y)
    T = len(spec)
    names = [o.name for o in s.get_outputs()]
    inp = s.get_inputs()[0].name
    beat, down = np.full(T, -10.0, np.float32), np.full(T, -10.0, np.float32)
    step = CHUNK - 2 * OVER
    a = 0
    while True:
        b = min(T, a + CHUNK)
        seg = spec[a:b][None]
        with _S["run"]:                                # una sola pasada a la vez: el motor se cierra de golpe si dos hilos lo usan juntos
            try:
                open(_p(FLAG), "w").write(_S["prov"] or "CPU")
            except OSError:
                pass
            try:
                res = s.run(None, {inp: seg})
            finally:
                try:
                    os.remove(_p(FLAG))
                except OSError:
                    pass
        rb, rd = np.asarray(res[0]).reshape(-1)[:b - a], np.asarray(res[1] if len(names) > 1 else res[0]).reshape(-1)[:b - a]
        lo = 0 if a == 0 else OVER
        hi = (b - a) if b == T else (b - a) - OVER
        beat[a + lo:a + hi], down[a + lo:a + hi] = rb[lo:hi], rd[lo:hi]
        if b >= T:
            break
        a += step
    return beat, down


def analyze(y, bpm):
    """Beats y compases con el modelo. y: mono a 22050 Hz del tema; bpm: el del análisis propio (para descartar resultados absurdos).
    Devuelve dict(beats, firm, drift, off) o None si no está disponible o el resultado no es creíble."""
    if not ready():
        return None
    try:
        r = run_model(y)
        if r is None:
            raise RuntimeError("sin sesión")
        beat, down = r
        bi, di = _peaks(beat), _peaks(down)
        if len(bi) < 16:
            return None
        bt = bi / FPS_M
        per = float(np.median(np.diff(bt)))
        if min(abs(60.0 / per * m / bpm - 1) for m in (1.0, 2.0, 0.5)) > 0.12:
            return None                                           # no coincide con lo que se oye: se descarta
        from .ritmo import _smooth_pos
        k = np.arange(len(bt))
        line = np.polyval(np.polyfit(k, bt, 1), k)
        drift = float(np.percentile(np.abs(bt - line), 90))
        firm = drift <= 0.03
        beats = line if firm else _smooth_pos(bt, 2.0)
        off = None
        if len(di):
            j = np.argmin(np.abs(bt[None, :] - (di / FPS_M)[:, None]), axis=1)
            cnt = np.bincount(j % 4, minlength=4)
            off = int(np.argmax(cnt)) if cnt.max() >= 0.5 * len(j) else None
        _S["fail"] = 0
        return dict(beats=beats.astype(np.float64), firm=firm, drift=drift, off=off)
    except Exception:
        _S["fail"] += 1
        return None
