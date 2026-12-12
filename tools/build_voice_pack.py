"""Agrega voces de Mezclón (Piper, formato ONNX) al manifest del Paquete IA. Solo lo usa quien publica; el programa no lo necesita.

Qué hace: baja cada voz (modelo .onnx + configuración .onnx.json) del repositorio rhasspy/piper-voices de Hugging Face, calcula las firmas SHA-256
y las anota en `manifest.json` (junto con el modelo de beats si ya estaba). Después subís a la Release «ia-pack» de GitHub el manifest.json y los
archivos de la carpeta de salida (las `url` del manifest ya apuntan ahí).

Uso:  python tools/build_voice_pack.py [--out ia_pack] [--default es_AR-daniela-high]

OJO (no se pudo probar donde se programó Mezclón, sin acceso a Hugging Face):
  - revisá que las rutas de VOICES existan (si una falla, miralas en huggingface.co/rhasspy/piper-voices) y ajustá nombre/calidad;
  - revisá la LICENCIA de cada voz (cada una tiene su MODEL_CARD) antes de redistribuirla en tu Release;
  - el programa asume la convención de Piper: entradas «input», «input_lengths», «scales» (y «sid» si tiene varios hablantes) y el mapa de fonemas
    del .json. Probá cada voz con «Probar voz» en Configuración antes de publicar."""
import argparse
import hashlib
import json
import os
import urllib.request

HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
REL = "https://github.com/Fench-bot/mezclon/releases/download/ia-pack/"
# id, nombre para mostrar, descripción, carpeta en el repositorio
VOICES = [
    ("es_AR-daniela-high", "Daniela (Argentina)", "Voz rioplatense, la más natural para Mezclón.", "es/es_AR/daniela/high/es_AR-daniela-high"),
    ("es_MX-claude-high", "Claude (México)", "Voz neutra latina, de varón.", "es/es_MX/claude/high/es_MX-claude-high"),
    ("es_ES-davefx-medium", "Davefx (España)", "Voz de varón, castellano.", "es/es_ES/davefx/medium/es_ES-davefx-medium"),
]


def fetch(url, dest):
    with urllib.request.urlopen(url, timeout=120) as r:
        data = r.read()
    open(dest, "wb").write(data)
    return dict(sha256=hashlib.sha256(data).hexdigest(), size=len(data))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="ia_pack")
    ap.add_argument("--default", default=VOICES[0][0])
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    mp = os.path.join(a.out, "manifest.json")
    man = json.load(open(mp, encoding="utf-8-sig")) if os.path.isfile(mp) else {"version": 1}
    out = []
    for vid, name, desc, path in VOICES:
        try:
            o = fetch(HF + path + ".onnx", os.path.join(a.out, vid + ".onnx"))
            c = fetch(HF + path + ".onnx.json", os.path.join(a.out, vid + ".onnx.json"))
        except Exception as ex:
            print("No pude bajar", vid, "->", ex)
            continue
        out.append(dict(id=vid, name=name, desc=desc, onnx=dict(url=REL + vid + ".onnx", **o), config=dict(url=REL + vid + ".onnx.json", **c)))
        print("OK", vid, "%.1f MB" % (o["size"] / 1e6))
    man["voices"] = out
    if any(v["id"] == a.default for v in out):
        man["default_voice"] = a.default
    json.dump(man, open(mp, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print("manifest.json listo con", len(out), "voces")


if __name__ == "__main__":
    main()
