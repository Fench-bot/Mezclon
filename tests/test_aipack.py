"""Paquete IA: descarga verificada, elección de la rueda de onnxruntime, espectrograma, uso del modelo y respaldo al análisis propio.
Usa un modelo de mentira (un grafo ONNX mínimo) para probar todo el recorrido sin depender de pesos reales; la calidad de un modelo real no se puede medir acá."""
import hashlib
import http.server
import json
import os
import tempfile
import threading
import functools

import numpy as np

import _shim  # noqa: F401
from _audio import make_song
from mezclon import aipack
from mezclon.analysis import analyze
from mezclon.profiles import PROFILES

try:
    import onnx
    from onnx import TensorProto, helper
    import onnxruntime  # noqa: F401
except Exception:
    print("OMITIDA test_aipack (falta onnx/onnxruntime en esta PC de pruebas)")
    raise SystemExit(0)

tmp = tempfile.mkdtemp()
aipack.PACK_DIR = os.path.join(tmp, "ia")

# 0) sin paquete: todo sigue como antes
assert not aipack.installed() and not aipack.ready() and aipack.status()[0] == "off"
assert aipack.analyze(np.zeros(22050 * 30, np.float32), 120.0) is None

# 1) espectrograma: cuadros a 50 por segundo, 128 bandas, valores finitos
y = np.random.RandomState(0).randn(22050 * 3).astype(np.float32) * 0.1
S = aipack.log_mel(y)
assert S.shape == (151, 128) and np.isfinite(S).all() and S.min() >= 0, S.shape
fb = aipack.mel_bank()
assert fb.shape == (128, 513) and (fb.sum(1) > 0).all()

# 2) elección de la rueda de onnxruntime para esta PC
meta = {"releases": {
    "1.18.0": [dict(packagetype="bdist_wheel", filename="onnxruntime-1.18.0-cp312-cp312-win_amd64.whl", url="u1", digests={"sha256": "a"}, size=5)],
    "1.20.1": [dict(packagetype="bdist_wheel", filename="onnxruntime-1.20.1-cp312-cp312-win_amd64.whl", url="u2", digests={"sha256": "b"}, size=6),
               dict(packagetype="bdist_wheel", filename="onnxruntime-1.20.1-cp311-cp311-win_amd64.whl", url="u3", digests={"sha256": "c"}, size=6)],
    "1.21.0rc1": [dict(packagetype="bdist_wheel", filename="onnxruntime-1.21.0rc1-cp312-cp312-win_amd64.whl", url="u4", digests={"sha256": "d"}, size=6)],
    "1.22.0": [dict(packagetype="bdist_wheel", filename="onnxruntime-1.22.0-cp312-cp312-win_amd64.whl", url="u5", digests={"sha256": "e"}, size=6, yanked=True)],
    "1.19.0": [dict(packagetype="sdist", filename="onnxruntime-1.19.0.tar.gz", url="u6")]}}
assert aipack.pick_wheel(meta, "cp312", ("win_amd64",))[:3] == ("1.20.1", "u2", "b")      # estable más nueva, sin rc, sin retiradas, de la PC
assert aipack.pick_wheel(meta, "cp311", ("win_amd64",))[1] == "u3"
assert aipack.pick_wheel(meta, "cp313", ("win_amd64",)) is None
assert aipack.pick_wheel(meta, "cp312", ("manylinux", "x86_64")) is None
py, req = aipack.wheel_tags()
assert py.startswith("cp") and req

# 3) modelo de mentira: beat = (promedio de las bandas) - umbral, para un tema con bombo en cada beat
song = os.path.join(tmp, "s.wav")
gt = make_song(song, bpm0=124, secs=60, seed=7, intro_bars=0, outro_bars=0)
from mezclon.media import decode
y22 = decode(song, 22050, 1)
m = aipack.log_mel(y22).mean(1)
thr = float(np.median(m) + 0.5 * (np.percentile(m, 99.5) - np.median(m)))


def fake_model(path, thr, downbeats=False):
    X = helper.make_tensor_value_info("spec", TensorProto.FLOAT, [1, "T", 128])
    B = helper.make_tensor_value_info("beat", TensorProto.FLOAT, [1, "T"])
    D = helper.make_tensor_value_info("downbeat", TensorProto.FLOAT, [1, "T"])
    nodes = [helper.make_node("ReduceMean", ["spec"], ["mean"], axes=[2], keepdims=0),
             helper.make_node("Sub", ["mean", "thr"], ["beat"]),
             helper.make_node("Sub", ["beat", "big"], ["downbeat"])]
    inits = [helper.make_tensor("thr", TensorProto.FLOAT, [], [thr]), helper.make_tensor("big", TensorProto.FLOAT, [], [100.0])]
    g = helper.make_graph(nodes, "fake", [X], [B, D], inits)
    mod = helper.make_model(g, opset_imports=[helper.make_opsetid("", 13)])
    mod.ir_version = 8
    onnx.save(mod, path)


srv_dir = os.path.join(tmp, "srv")
os.makedirs(srv_dir)
fake_model(os.path.join(srv_dir, "beat.onnx"), thr)
sha = hashlib.sha256(open(os.path.join(srv_dir, "beat.onnx"), "rb").read()).hexdigest()
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=srv_dir)
H.log_message = lambda *a, **k: None
httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d/" % httpd.server_address[1]


def publish(sha_):
    json.dump({"version": 1, "model": {"url": base + "beat.onnx", "sha256": sha_, "size": os.path.getsize(os.path.join(srv_dir, "beat.onnx"))}},
              open(os.path.join(srv_dir, "manifest.json"), "w"))


aipack.MANIFEST_URL = base + "manifest.json"

# 4) una descarga alterada se descarta y no deja nada instalado
publish("0" * 64)
try:
    aipack.install()
    raise AssertionError("aceptó un modelo con firma mala")
except RuntimeError as ex:
    assert "firma" in str(ex), ex
assert not aipack.installed() and not os.path.exists(aipack.PACK_DIR)

# 5) descarga buena: queda instalada y activa (el motor onnxruntime ya está en esta PC)
publish(sha)
prog = []
aipack.install(progress=lambda a, b: prog.append((a, b)))
assert aipack.installed() and aipack.ready() and aipack.status()[0] == "on", aipack.status()
assert prog and prog[-1][0] > 0
assert aipack.size_bytes() > 0

# 6) con el modelo, los beats salen de ahí y calzan con los reales
res = aipack.analyze(y22, 124.0)
assert res is not None and res["firm"], res
err = [float(np.min(np.abs(res["beats"] - t))) for t in gt[8:-8]]
assert max(err) < 0.045, max(err)
assert res["off"] is None                                   # este modelo no marca compases
info = analyze(song, PROFILES["general"])
assert info.ai is True and abs(info.bpm - 124) < 1.0 and np.isclose(info.cue, info.beats[info.cue_k])

# 7) resultado absurdo (tempo que no coincide con el oído) = se descarta; modelo roto = se cuenta la falla y se vuelve al análisis propio
assert aipack.analyze(y22, 90.0) is None
aipack.CFG["on"] = False
assert aipack.analyze(y22, 124.0) is None and aipack.status()[0] == "paused"
aipack.CFG["on"] = True
fake_model(os.path.join(aipack.PACK_DIR, "beat.onnx"), 100.0)    # umbral imposible: ningún beat
aipack._S["sess"] = None
assert aipack.analyze(y22, 124.0) is None
info = analyze(song, PROFILES["general"])
assert info.ai is False and abs(info.bpm - 124) < 1.0
open(os.path.join(aipack.PACK_DIR, "beat.onnx"), "wb").write(b"no es un modelo")
aipack._S["sess"], aipack._S["fail"] = None, 0
for _ in range(4):
    assert analyze(song, PROFILES["general"]).ai is False       # nunca rompe el análisis
assert aipack.session() is None

# 7b) dos temas analizándose a la vez: el modelo se usa de a una pasada (en Windows, dos hilos juntos cerraban el programa)
fake_model(os.path.join(aipack.PACK_DIR, "beat.onnx"), thr)
aipack._S["sess"], aipack._S["fail"] = None, 0
active, peak, res_ = [0], [0], []
real_run = aipack.session().run


class Spy:
    def __init__(self, s):
        self.s = s

    def get_inputs(self):
        return self.s.get_inputs()

    def get_outputs(self):
        return self.s.get_outputs()

    def run(self, *a, **k):
        active[0] += 1
        peak[0] = max(peak[0], active[0])
        try:
            return self.s.run(*a, **k)
        finally:
            active[0] -= 1


aipack._S["sess"] = Spy(aipack.session())
ths = [threading.Thread(target=lambda: res_.append(aipack.analyze(y22, 124.0))) for _ in range(4)]
[t.start() for t in ths]
[t.join() for t in ths]
assert peak[0] == 1 and len(res_) == 4 and all(r is not None for r in res_), (peak, len(res_))
assert not os.path.exists(os.path.join(aipack.PACK_DIR, "running.flag"))

# 7c) si el programa se cerró de golpe usando la placa de video, la próxima vez va en CPU; si ya iba en CPU, se apaga el paquete
aipack._S.pop("checked", None)
aipack._S["sess"] = None
open(os.path.join(aipack.PACK_DIR, "running.flag"), "w").write("placa de video")
assert aipack.ready() and os.path.exists(os.path.join(aipack.PACK_DIR, "nogpu.flag"))
assert "DmlExecutionProvider" not in aipack.providers(onnxruntime, True) and not os.path.exists(os.path.join(aipack.PACK_DIR, "running.flag"))
aipack._S.pop("checked", None)
open(os.path.join(aipack.PACK_DIR, "running.flag"), "w").write("CPU")
assert not aipack.ready() and aipack.status()[0] == "error"
os.remove(os.path.join(aipack.PACK_DIR, "off.flag"))
os.remove(os.path.join(aipack.PACK_DIR, "nogpu.flag"))
aipack._S["sess"] = None

# 8) quitar el paquete
aipack.remove()
assert not aipack.installed() and aipack.status()[0] == "off"
httpd.shutdown()
print("OK test_aipack")
