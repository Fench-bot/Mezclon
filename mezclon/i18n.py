"""Idiomas (español e inglés). El texto original está en español: tr("texto") lo devuelve igual o traducido.

La traducción vive en en.py (un diccionario español -> inglés). Si falta una frase, se muestra en español:
nunca falla. El idioma del programa se elige al abrir (Configuración > General). El servidor de invitados puede
atender cada pedido en su propio idioma (según el celular): usa un valor por hilo, ver `request_lang`.
"""
import threading

LANGS = {"es": "Español", "en": "English"}
_state = {"lang": "es"}
_local = threading.local()
_EN = {}


def _load():
    if not _EN:
        from .en import EN
        _EN.update(EN)
    return _EN


def set_lang(lang):
    _state["lang"] = lang if lang in LANGS else "es"


def get_lang():
    return getattr(_local, "lang", None) or _state["lang"]


def request_lang(lang):
    """Fija el idioma del hilo actual (un pedido del servidor). None = vuelve al idioma del programa."""
    _local.lang = lang if lang in LANGS else None


def tr(text):
    if get_lang() == "en":
        return _load().get(text, text)
    return text


def lang_from_header(accept_language, default="es"):
    """Idioma preferido de un celular según su cabecera Accept-Language («es-AR,es;q=0.9,en;q=0.8»)."""
    best, best_q = default, -1.0
    for part in (accept_language or "").split(",")[:8]:
        bits = part.strip().split(";")
        code = bits[0].strip().lower()[:2]
        if code not in LANGS:
            continue
        q = 1.0
        for b in bits[1:]:
            if b.strip().startswith("q="):
                try:
                    q = float(b.strip()[2:])
                except ValueError:
                    q = 0.0
        if q > best_q:
            best, best_q = code, q
    return best


def system_lang():
    """Idioma de la compu: inglés si Windows está en inglés, español en cualquier otro caso."""
    try:
        import locale
        code = (locale.getdefaultlocale()[0] or "")[:2].lower()
    except Exception:
        code = ""
    return "en" if code == "en" else "es"


_page_cache = {}


def translate_page(name, text, lang):
    """HTML/JS de las páginas del celular en el idioma pedido. Las frases viven en en.PAGE (más largas primero)."""
    if lang != "en":
        return text
    key = (name, lang)
    if key not in _page_cache:
        from .en import PAGE
        out = text.replace('<html lang="es">', '<html lang="en">')
        for es in sorted(PAGE, key=len, reverse=True):
            en = PAGE[es]
            if "'" in en and "'" not in es:        # un apóstrofo recto rompería los textos entre comillas simples del JS
                en = en.replace("'", "\u2019")
            if len(es) <= 10:                       # palabras sueltas: solo entre comillas o entre etiquetas
                for a, b in (("'", "'"), ('"', '"'), (">", "<")):
                    out = out.replace(a + es + b, a + en + b)
            else:
                out = out.replace(es, en)
        _page_cache[key] = out
    return _page_cache[key]
