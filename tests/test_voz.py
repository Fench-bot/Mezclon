"""Mezclón con voz (beta), vista previa de la próxima mezcla, motor mostrado y diagnóstico.
La voz usa un modelo de mentira con la misma forma de entradas que Piper; la calidad de una voz real no se puede medir acá."""
import functools
import hashlib
import http.server
import json
import os
import tempfile
import threading
import time
import zipfile

import numpy as np

import _shim  # noqa: F401
from _audio import make_song
from mezclon import aipack, config, diag, voz
from mezclon.analysis import analyze
from mezclon.constants import SR
from mezclon.engine import Engine, TrackData
from mezclon.media import decode
from mezclon.profiles import PROFILES

tmp = tempfile.mkdtemp()
prof = dict(PROFILES["general"])

# 0) apagada por defecto
assert config.DEFAULTS["voice_on"] is False and config.DEFAULTS["voice_id"] == ""

# 1) frases
assert voz.parse_phrases("") == list(voz.DEFAULT_PHRASES)
assert voz.parse_phrases("hola\n\n  che  \n") == ["hola", "che"]
assert len(voz.parse_phrases("x" * 500)[0]) <= 140 and len(voz.parse_phrases("\n".join("f%d" % i for i in range(99)))) <= 30

# 2) pronunciación
P = voz.text_to_phonemes
assert P("hola") == "ˈola" and P("mezclón") == "mesklˈon" and P("país") == "paˈis"
assert P("hola mundo").count(" ") == 1 and P("¡D, D, D, DJ Mezclón!")
ids = voz.phoneme_ids("ab", {"^": [1], "_": [0], "$": [2], "a": [7]})
assert ids == [1, 7, 0, 2], ids

# 2b) acentos e idiomas
assert "θ" in voz.text_to_phonemes("cinco zapatos", "es-ES") and "θ" not in voz.text_to_phonemes("cinco zapatos", "es-AR")
en = voz.text_to_phonemes("Ladies and gentlemen, it's DJ Mezclón!", "en-US")
assert "dʒˈɛntəlmən" in en and "ˈ" in en and not any(c in en for c in "áéíóñ")
assert all(voz.text_to_phonemes(p, "en-GB").strip() for p in voz.DEFAULT_PHRASES_EN)
spe = voz.Speaker(Engine())
spe.lang = "en-US"
assert {spe._pick() for _ in range(80)} <= set(voz.DEFAULT_PHRASES_EN)
spe.phrases = ["hola"]
assert spe._pick() == "hola"                 # las frases propias mandan aunque la voz sea en inglés

# 3) audio: recorta, normaliza, remuestrea a SR
y = np.concatenate([np.zeros(5000), 0.3 * np.sin(np.arange(22050) * 0.2), np.zeros(5000)]).astype(np.float32)
a = voz.prepare_audio(y, 22050)
assert 0.9 * SR < len(a) < 1.2 * SR and 0.7 < np.abs(a).max() <= 0.85 and abs(a[0]) < 1e-3

# 4) el motor: la voz se oye, la música baja y vuelve
def song(n, **kw):
    p = os.path.join(tmp, n + ".wav")
    make_song(p, **kw)
    info = analyze(p, prof)
    class E:
        title = n
    return TrackData(E(), info, decode(p, SR, 2))

TA = song("A", bpm0=124, secs=150, seed=1)
TB = song("B", bpm0=126, secs=150, seed=2, intro_bars=0, vocal_from=0)
e = Engine()
e.start(TA)
base = np.abs(np.concatenate([e.render(1024) for _ in range(20)])).mean()
tone = (0.8 * np.sin(np.arange(SR) * 0.3)).astype(np.float32)
e.say(tone, delay=0.0, gain=1.0)
vals = [np.abs(e.render(1024)).mean() for _ in range(60)]
assert max(vals) > 1.5 * base * 0.3 and e.duck <= 0.99 or min(vals) < base
for _ in range(120):
    e.render(1024)
assert e.voice is None and abs(e.duck - 1.0) < 0.02, (e.voice, e.duck)

# 5) Speaker: apagado no habla; prendido, cada N mezclas y sin repetir la última frase
e2 = Engine()
sp = voz.Speaker(e2)
assert sp.on is False and not sp.active()
sp._mix("x")
assert e2.voice is None and sp.count == 0
sp.on, sp.voice_id, sp.every, sp.phrases = True, "v", 2, ["uno", "dos"]
said = []
e2.say = lambda au, delay=0, gain=1: said.append(gain)
sp.ready = ("uno", tone)
for _ in range(4):
    sp._mix("m")
assert len(said) == 1 and sp.ready is None and sp.last == "uno"
assert all(sp._pick() == "dos" for _ in range(20))
sp._fails = 3
assert not sp.active()

# 6) vista previa: no toca el motor en vivo, dura algo razonable y «cambiar técnica» elige otra
pr = dict(prof, moves={"eq_blend": 1}, max_play=70)
e = Engine()
e.start(TA)
e.queue_next(TB, pr)
for _ in range(50):
    e.render(1024)
pos0, cur0 = e.cur.pos, e.cur
r = e.preview()
assert r is not None
au, mv = r
assert au.ndim == 2 and au.shape[1] == 2 and 5 * SR < len(au) <= 130 * SR and np.isfinite(au).all() and np.abs(au).max() > 0.01
assert e.cur is cur0 and e.cur.pos == pos0 and e.trans is None and e.nxt is not None, "la vista previa movió el motor en vivo"
assert Engine().preview() is None
seen = set()
for _ in range(6):
    e.replan(dict(prof, moves={"eq_blend": 1, "echo_out": 1, "bass_swap": 1}))
    seen.add(e.preview()[1])
assert len(seen) >= 2, seen

# 7) voces: el paquete las lista, las baja verificadas y las quita
try:
    import onnx
    from onnx import TensorProto, helper
    import onnxruntime  # noqa: F401
except Exception:
    print("OMITIDA parte de voces de test_voz (falta onnx/onnxruntime)")
    onnx = None

if onnx is not None:
    ii = helper.make_tensor_value_info("input", TensorProto.INT64, [1, None])
    il = helper.make_tensor_value_info("input_lengths", TensorProto.INT64, [1])
    sc = helper.make_tensor_value_info("scales", TensorProto.FLOAT, [3])
    out = helper.make_tensor_value_info("output", TensorProto.FLOAT, [1, 1, None, None])
    nodes = [
        helper.make_node("Cast", ["input"], ["f"], to=TensorProto.FLOAT),
        helper.make_node("Mul", ["f", "k"], ["g"]),
        helper.make_node("Sin", ["g"], ["s"]),
        helper.make_node("Reshape", ["s", "sh"], ["r"]),
        helper.make_node("Tile", ["r", "rep"], ["t"]),
        helper.make_node("Reshape", ["t", "sh2"], ["output"]),
    ]
    inits = [
        helper.make_tensor("k", TensorProto.FLOAT, [1], [1.3]),
        helper.make_tensor("sh", TensorProto.INT64, [3], [1, -1, 1]),
        helper.make_tensor("rep", TensorProto.INT64, [3], [1, 1, 400]),
        helper.make_tensor("sh2", TensorProto.INT64, [4], [1, 1, -1, 1]),
    ]
    g = helper.make_graph(nodes, "v", [ii, il, sc], [out], inits)
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 13)])
    m.ir_version = 8
    srv_dir = os.path.join(tmp, "srv")
    os.makedirs(srv_dir)
    open(os.path.join(srv_dir, "v1.onnx"), "wb").write(m.SerializeToString())
    idm = {c: [i + 3] for i, c in enumerate("abcdefghijklmnopqrstuvwxyzáéíóúñɾʝʃˈ ")}
    idm.update({"^": [1], "_": [0], "$": [2]})
    open(os.path.join(srv_dir, "v1.json"), "w").write(json.dumps({"audio": {"sample_rate": 22050}, "phoneme_id_map": idm, "num_speakers": 1}))
    sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
    Hd = functools.partial(http.server.SimpleHTTPRequestHandler, directory=srv_dir)
    Hd.log_message = lambda *a, **k: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Hd)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base_url = "http://127.0.0.1:%d/" % httpd.server_address[1]
    o, j = os.path.join(srv_dir, "v1.onnx"), os.path.join(srv_dir, "v1.json")
    aipack.PACK_DIR = os.path.join(tmp, "ia")
    os.makedirs(aipack.PACK_DIR, exist_ok=True)

    def man(bad=False):
        return {"voices": [dict(id="v1", name="Voz uno", desc="d", lang="en-US", gender="f",
                                onnx=dict(url=base_url + "v1.onnx", sha256=("0" * 64 if bad else sha(o)), size=os.path.getsize(o)),
                                config=dict(url=base_url + "v1.json", sha256=sha(j), size=os.path.getsize(j)))]}

    json.dump(man(True), open(os.path.join(aipack.PACK_DIR, "manifest.json"), "w"))
    assert [v["id"] for v in aipack.voices()] == ["v1"] and aipack.voices()[0]["lang"] == "en-US" and aipack.voice_info("v1")["gender"] == "f" and not aipack.voices()[0]["installed"]
    try:
        aipack.install_voice("v1", _man=man(True))
        raise AssertionError("aceptó una voz con firma mala")
    except AssertionError:
        raise
    except Exception:
        pass
    assert aipack.voice_paths("v1") is None
    aipack._ensure_runtime = lambda *a, **k: None
    aipack.install_voice("v1", _man=man())
    assert aipack.voice_paths("v1") and aipack.voices()[0]["installed"]
    assert aipack.voice_paths("../x") is None

    # 8) con la voz instalada: habla de verdad, y el Speaker arma la frase en segundo plano
    v = voz.Voice(*aipack.voice_paths("v1"))
    y = v.speak("hola che")
    assert len(y) > 0.1 * SR and np.isfinite(y).all()
    e3 = Engine()
    s3 = voz.Speaker(e3)
    s3.on, s3.voice_id, s3.every = True, "v1", 1
    s3.prepare()
    for _ in range(100):
        if s3.ready is not None:
            break
        time.sleep(0.05)
    assert s3.ready is not None
    for _ in range(4):
        s3._mix("m")
        if e3.voice is not None:
            break
    assert e3.voice is not None, "no programó la frase"
    aipack.remove_voice("v1")
    assert aipack.voice_paths("v1") is None
    httpd.shutdown()

# 9) diagnóstico: trae los archivos y no filtra datos privados
import mezclon.diag as d
cfgp = os.path.join(tmp, "config.json")
json.dump({"yt_cookies": "SECRETO123", "ntfy_topic": "SECRETO456", "music_root": os.path.expanduser("~") + "/Musica", "volume": 0.5}, open(cfgp, "w"))
import mezclon.config as C
C.CONFIG_PATH = cfgp
d.DATA_DIR = tmp
open(os.path.join(tmp, "crash.log"), "w").write("traza\n")


class FakeDJ:
    logbuf = ["12:00 hola", "12:01 chau"]
    playing = False

zp = os.path.join(tmp, "diag.zip")
names = d.export(zp, FakeDJ())
z = zipfile.ZipFile(zp)
blob = b"".join(z.read(n) for n in z.namelist()).decode("utf8", "replace")
assert {"diagnostico.txt", "config.json", "crash.log", "registro.txt"} <= set(names) <= set(z.namelist())
assert "SECRETO123" not in blob and "SECRETO456" not in blob
assert os.path.expanduser("~") not in blob or os.path.expanduser("~") == "/"
print("OK test_voz")
