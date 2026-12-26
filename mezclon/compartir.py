"""Compartir listas: una lista viaja como un código de texto que se pega en el Mezclón del amigo.

Lleva nombre, descripción, orden, el título y el id de YouTube de cada tema y, si la lista tiene una imagen propia de portada, una miniatura.
El código NO lleva rutas ni nombres de tu compu, ni archivos de música: de tu biblioteca solo viajan temas de YouTube.
Al importar se desconfía de todo lo que llega: tamaños máximos, formato de cada campo y nada se ejecuta.
"""
import base64
import io
import json
import re
import zlib

from .i18n import tr

PREFIJO = "MEZCLON1:"
MAX_COMPRIMIDO = 400_000          # tamaño máximo del código pegado (caracteres)
MAX_DESCOMPRIMIDO = 1_000_000     # tamaño máximo ya descomprimido (contra «bombas» de compresión)
MAX_TEMAS = 1000
_VID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _miniatura(ruta, lado=96):
    """Imagen de portada propia reducida a JPEG chico (bytes) o b'' si no hay o no se puede leer."""
    if not ruta:
        return b""
    try:
        from PIL import Image
        im = Image.open(ruta).convert("RGB")
        w, h = im.size
        m = min(w, h)
        im = im.crop(((w - m) // 2, (h - m) // 2, (w - m) // 2 + m, (h - m) // 2 + m)).resize((lado, lado), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=60, optimize=True)
        return b.getvalue()
    except Exception:
        return b""


def codificar(nombre, desc, temas, portada_ruta=""):
    """temas: [(id de YouTube, título)]. Devuelve el código de texto."""
    t = [[v, (ti or v)[:150]] for v, ti in temas if _VID.match(v or "")][:MAX_TEMAS]
    d = {"v": 1, "n": str(nombre)[:60], "d": str(desc or "")[:300], "t": t}
    img = _miniatura(portada_ruta)
    if img:
        d["c"] = base64.b64encode(img).decode("ascii")
    raw = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return PREFIJO + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii")


def es_codigo(texto):
    return str(texto or "").strip().startswith(PREFIJO)


def decodificar(codigo):
    """Valida y devuelve {'nombre','desc','temas':[(id,título)],'portada': bytes JPEG o b''}. Lanza ValueError con un mensaje claro."""
    s = "".join(str(codigo or "").split())
    if not s.startswith(PREFIJO):
        raise ValueError(tr("Eso no parece un código de lista de Mezclón"))
    s = s[len(PREFIJO):]
    if not s or len(s) > MAX_COMPRIMIDO:
        raise ValueError(tr("El código está vacío o es demasiado grande"))
    try:
        s += "=" * (-len(s) % 4)
        comp = base64.urlsafe_b64decode(s.encode("ascii"))
        dec = zlib.decompressobj()
        raw = dec.decompress(comp, MAX_DESCOMPRIMIDO + 1)
        if len(raw) > MAX_DESCOMPRIMIDO or dec.unconsumed_tail:
            raise ValueError
        d = json.loads(raw.decode("utf-8"))
    except Exception:
        raise ValueError(tr("El código está cortado o dañado: pedile que lo vuelva a copiar completo")) from None
    if not isinstance(d, dict) or d.get("v") != 1 or not isinstance(d.get("t"), list):
        raise ValueError(tr("Este código es de una versión que no entiendo"))
    nombre = " ".join(str(d.get("n") or "").split())[:60] or "Lista compartida"
    temas, vistos = [], set()
    for it in d["t"][:MAX_TEMAS]:
        if isinstance(it, list) and len(it) == 2 and isinstance(it[0], str) and _VID.match(it[0]) and it[0] not in vistos:
            vistos.add(it[0])
            temas.append((it[0], " ".join(str(it[1]).split())[:150] or it[0]))
    if not temas:
        raise ValueError(tr("La lista no tiene temas de YouTube"))
    portada = b""
    c = d.get("c")
    if isinstance(c, str) and c and len(c) < 60_000:
        try:
            from PIL import Image
            b = base64.b64decode(c, validate=True)
            im = Image.open(io.BytesIO(b))
            im.load()
            if im.format == "JPEG" and max(im.size) <= 256:
                portada = b
        except Exception:
            portada = b""
    return {"nombre": nombre, "desc": " ".join(str(d.get("d") or "").split())[:300], "temas": temas, "portada": portada}
