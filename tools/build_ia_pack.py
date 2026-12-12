"""Arma el «Paquete IA» de Mezclón (solo lo usa quien publica la versión; el programa NO necesita este script).

Qué hace: exporta el modelo de beats/compases Beat This! (CPJKU, licencia MIT) a ONNX, calcula su firma SHA-256 y escribe manifest.json.
Después se suben `beat.onnx` y `manifest.json` como archivos de una Release de GitHub llamada «ia-pack» (la dirección está en mezclon/aipack.py: MANIFEST_URL)
y editás en manifest.json la `url` para que apunte al beat.onnx subido.

Requisitos (en tu PC, una sola vez):  pip install torch beat_this onnx
Uso:  python tools/build_ia_pack.py [--checkpoint final0] [--out ia_pack]

OJO: este script no se pudo probar en el entorno donde se programó Mezclón (sin acceso a los pesos del modelo). El programa sí está probado
con un modelo de mentira que respeta el mismo contrato (entrada «spec» de forma 1×T×128; salidas «beat» y «downbeat» de forma 1×T, en logits).
Si la API de beat_this cambió, ajustá load_model()/forward() acá abajo."""
import argparse
import hashlib
import json
import os


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", default="final0")
    ap.add_argument("--out", default="ia_pack")
    ap.add_argument("--solo-manifest", action="store_true", help="no exporta: arma manifest.json con el beat.onnx que ya está en la carpeta de salida")
    a = ap.parse_args()
    if a.solo_manifest:
        path = os.path.join(a.out, "beat.onnx")
        data = open(path, "rb").read()
        man = {"version": 1, "model": {"url": "https://github.com/Fench-bot/mezclon/releases/download/ia-pack/beat.onnx",
                                       "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}}
        json.dump(man, open(os.path.join(a.out, "manifest.json"), "w", encoding="utf-8"), indent=2)
        print("manifest.json listo para", path)
        return
    import torch
    from beat_this.inference import load_model

    net = load_model(a.checkpoint, "cpu").eval()

    class Wrap(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, spec):
            r = self.m(spec)
            return r["beat"], r["downbeat"]

    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "beat.onnx")
    net.eval()
    x = torch.zeros(1, 500, 128)
    torch.onnx.export(Wrap(net), x, path, input_names=["spec"], output_names=["beat", "downbeat"],
                      dynamic_axes={"spec": {1: "T"}, "beat": {1: "T"}, "downbeat": {1: "T"}}, opset_version=17, dynamo=False)
    data = open(path, "rb").read()
    man = {"version": 1, "model": {"url": "https://github.com/Fench-bot/mezclon/releases/download/ia-pack/beat.onnx",
                                   "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}}
    json.dump(man, open(os.path.join(a.out, "manifest.json"), "w", encoding="utf-8"), indent=2)
    print("Listo:", path, "%.1f MB" % (len(data) / 1e6))


if __name__ == "__main__":
    main()
