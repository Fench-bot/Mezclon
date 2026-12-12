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
# id, nombre, descripción, idioma, género (f/m), ruta en el repositorio
VOICES = [
    ("es_AR-daniela-high", "Daniela", "Voz rioplatense, la más natural para Mezclón.", "es-AR", "f", "es/es_AR/daniela/high/es_AR-daniela-high"),
    ("es_MX-claude-high", "Claude", "Español latino neutro.", "es-MX", "m", "es/es_MX/claude/high/es_MX-claude-high"),
    ("es_MX-ald-medium", "Ald", "Español de México, más liviana.", "es-MX", "m", "es/es_MX/ald/medium/es_MX-ald-medium"),
    ("es_ES-davefx-medium", "Davefx", "Castellano de España.", "es-ES", "m", "es/es_ES/davefx/medium/es_ES-davefx-medium"),
    ("es_ES-carlfm-x_low", "Carlfm", "Castellano, la más chica y rápida.", "es-ES", "m", "es/es_ES/carlfm/x_low/es_ES-carlfm-x_low"),
    ("en_US-amy-medium", "Amy", "Inglés de EE.UU.", "en-US", "f", "en/en_US/amy/medium/en_US-amy-medium"),
    ("en_US-lessac-medium", "Lessac", "Inglés de EE.UU., clara.", "en-US", "f", "en/en_US/lessac/medium/en_US-lessac-medium"),
    ("en_US-ryan-high", "Ryan", "Inglés de EE.UU., de locutor.", "en-US", "m", "en/en_US/ryan/high/en_US-ryan-high"),
    ("en_US-joe-medium", "Joe", "Inglés de EE.UU.", "en-US", "m", "en/en_US/joe/medium/en_US-joe-medium"),
    ("en_GB-alba-medium", "Alba", "Inglés británico (escocesa).", "en-GB", "f", "en/en_GB/alba/medium/en_GB-alba-medium"),
    ("en_GB-jenny_dioco-medium", "Jenny", "Inglés británico.", "en-GB", "f", "en/en_GB/jenny_dioco/medium/en_GB-jenny_dioco-medium"),
    ("en_GB-alan-medium", "Alan", "Inglés británico.", "en-GB", "m", "en/en_GB/alan/medium/en_GB-alan-medium"),
]
# Piper no tiene (que yo sepa) voz masculina argentina ni femenina de México/España de una sola voz: si aparecen, agregalas acá.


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
    for vid, name, desc, lang, gender, path in VOICES:
        try:
            o = fetch(HF + path + ".onnx", os.path.join(a.out, vid + ".onnx"))
            c = fetch(HF + path + ".onnx.json", os.path.join(a.out, vid + ".onnx.json"))
        except Exception as ex:
            print("No pude bajar", vid, "->", ex)
            continue
        out.append(dict(id=vid, name=name, desc=desc, lang=lang, gender=gender, onnx=dict(url=REL + vid + ".onnx", **o), config=dict(url=REL + vid + ".onnx.json", **c)))
        print("OK", vid, "%.1f MB" % (o["size"] / 1e6))
    man["voices"] = out
    if any(v["id"] == a.default for v in out):
        man["default_voice"] = a.default
    json.dump(man, open(mp, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print("manifest.json listo con", len(out), "voces")


if __name__ == "__main__":
    main()
