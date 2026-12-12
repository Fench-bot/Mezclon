"""Mezclón con voz (beta): habla como un DJ en vivo, por encima de la mezcla, bajando un momento la música.
- Apagado por defecto. Las voces son modelos neuronales que se bajan junto al Paquete IA (corren en CPU, sin internet).
- Formato de voz: modelos Piper (ONNX + un .json con el mapa de fonemas). El texto se pasa a fonemas con reglas propias del español
  (rioplatense: seseo, «ll» e «y» como sh suave), sin depender de espeak.
- Cualquier problema (voz rota, sin paquete) = Mezclón se queda callado; la música nunca se corta por esto."""
import json
import math
import os
import random
import re
import threading
import unicodedata

import numpy as np
from scipy import signal

from .constants import SR
from .i18n import tr

# ---------------------------------------------------------------------------
# Frases
# ---------------------------------------------------------------------------
DEFAULT_PHRASES = (
    "¡D, D, D, DJ Mezclón!",
    "Esto es Mezclón. ¡Que no pare la música!",
    "Mezclón, tu DJ automático. ¡Subí ese volumen!",
    "¡Ahora sí, la pista es tuya!",
    "Mezclón en la casa. ¡Vamos con todo!",
    "¡Y seguimos! Acá manda Mezclón.",
)
DEFAULT_PHRASES_EN = (
    "D, D, D, DJ Mezclón!",
    "Ladies and gentlemen, it's DJ Mezclón!",
    "This is Mezclón. Keep the music going!",
    "The floor is yours!",
    "Mezclón is in the house!",
    "Here we go!",
)
MAX_PHRASE = 140


def parse_phrases(text):
    """Una frase por línea; vacío = las de siempre."""
    out = []
    for ln in (text or "").splitlines():
        ln = ln.strip()[:MAX_PHRASE]
        if ln:
            out.append(ln)
    return out[:30] or list(DEFAULT_PHRASES)


# ---------------------------------------------------------------------------
# Texto -> fonemas (español rioplatense, símbolos IPA como los de espeak)
# ---------------------------------------------------------------------------
VOW = "aeiou"
STRONG, WEAK = "aeo", "iu"
LETTERS = dict(b="be", c="se", d="de", f="efe", g="ge", h="ache", j="jota", k="ka", l="ele", m="eme", n="ene", p="pe", q="cu", r="erre", s="ese",
               t="te", v="uve", w="doble ve", x="equis", y="i griega", z="seta")
UNSTRESSED = {"el", "la", "los", "las", "un", "una", "de", "en", "y", "a", "que", "se", "me", "te", "lo", "mi", "tu", "su", "con", "por", "al", "del",
              "e", "o", "u", "ni", "si", "le", "les", "nos", "os"}
SPECIAL = {"dj": "dˈi ʝˈei", "djs": "dˈi ʝˈeis", "mezclón": "mesklˈon", "mezclon": "mesklˈon", "dj.": "dˈi ʝˈei"}
KEEP_PUNCT = ",.!?;:"


def _strip(w):
    """(letras sin tildes, índice de la vocal con tilde o -1, posiciones con diéresis). Conserva ñ."""
    out, acc, dier = [], -1, set()
    for ch in unicodedata.normalize("NFC", w.lower()):
        base = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u"}.get(ch)
        if base:
            acc = len(out)
            out.append(base)
        elif ch == "ü":
            dier.add(len(out))
            out.append("u")
        else:
            out.append(ch)
    return "".join(out), acc, dier


def _silent_u(s, i, dier):
    """La u de «gue», «gui», «que», «qui» no suena (salvo diéresis)."""
    return s[i] == "u" and i > 0 and s[i - 1] in "gq" and i + 1 < len(s) and s[i + 1] in "ei" and i not in dier


def _nuclei(s, acc, dier):
    """Núcleos silábicos (inicio, fin). Diptongos y triptongos son un solo núcleo; dos fuertes juntas o una débil con tilde hacen hiato."""
    n, i, res = len(s), 0, []
    while i < n:
        if s[i] in VOW and not _silent_u(s, i, dier):
            j = i + 1
            while j < n and s[j] in VOW and not _silent_u(s, j, dier):
                if s[j] in STRONG and s[j - 1] in STRONG:
                    break
                if (s[j] in WEAK and j == acc) or (s[j - 1] in WEAK and j - 1 == acc):
                    break
                j += 1
            res.append((i, j))
            i = j
        else:
            i += 1
    return res


def _stress(s, acc, nuc):
    if not nuc:
        return -1
    if acc >= 0:
        for k, (a, b) in enumerate(nuc):
            if a <= acc < b:
                return k
    if len(nuc) == 1:
        return 0
    return len(nuc) - 2 if s[-1] in "aeiouns" else len(nuc) - 1


def _nucleus_ph(s, a, b, stressed):
    """Fonemas de un núcleo: la vocal más fuerte lleva la marca de acento y las débiles vecinas son semiconsonantes (j, w)."""
    seg = s[a:b]
    if len(seg) == 1:
        return ("ˈ" if stressed else "") + seg
    if all(c in WEAK for c in seg):                       # ui / iu: la segunda es la vocal
        return ("j" if seg[0] == "i" else "w") + ("ˈ" if stressed else "") + seg[1]
    k = next(i for i, c in enumerate(seg) if c in STRONG)
    out = []
    for i, c in enumerate(seg):
        if i == k:
            out.append(("ˈ" if stressed else "") + c)
        else:
            out.append(("j" if c == "i" else "w"))
    return "".join(out)


def word_phonemes(w, accent="ar"):
    """Fonemas de una palabra (con ˈ antes de la vocal tónica). accent: ar/mx (seseo) o es (distingue c/z de s)."""
    low = w.lower()
    if low in SPECIAL:
        return SPECIAL[low]
    if len(low) == 1 and low in LETTERS:                  # letra suelta: se deletrea («D» = «de»)
        return " ".join(word_phonemes(x, accent) for x in LETTERS[low].split())
    s, acc, dier = _strip(w)
    nuc = _nuclei(s, acc, dier)
    st = _stress(s, acc, nuc)
    if low in UNSTRESSED:
        st = -1
    starts = {a: (k, b) for k, (a, b) in enumerate(nuc)}
    out, i, n = [], 0, len(s)

    def prev():
        return s[i - 1] if i else ""

    def nxt(k=1):
        return s[i + k] if i + k < n else ""
    while i < n:
        if i in starts:
            k, b = starts[i]
            out.append(_nucleus_ph(s, i, b, k == st))
            i = b
            continue
        c = s[i]
        if c in VOW:                                      # u muda
            i += 1
            continue
        if c == "c":
            if nxt() == "h":
                out.append("tʃ")
                i += 2
                continue
            if nxt() == "c" and nxt(2) in ("e", "i"):
                out.append("ks")
                i += 2
                continue
            out.append(("θ" if accent == "es" else "s") if nxt() in ("e", "i") else "k")
        elif c == "q":
            out.append("k")
        elif c == "g":
            out.append("x" if nxt() in ("e", "i") else ("ɡ" if (i == 0 or prev() in "nm") else "ɣ"))
        elif c == "j":
            out.append("x")
        elif c in "bv":
            out.append("b" if (i == 0 or prev() in "mn") else "β")
        elif c == "d":
            out.append("d" if (i == 0 or prev() in "nl") else "ð")
        elif c == "l":
            if nxt() == "l":
                out.append("ʝ")
                i += 1
            else:
                out.append("l")
        elif c == "r":
            if nxt() == "r":
                out.append("r")
                i += 1
            elif i == 0 or prev() in "nls":
                out.append("r")
            else:
                out.append("ɾ")
        elif c == "ñ":
            out.append("ɲ")
        elif c == "n":
            out.append("ŋ" if nxt() in ("k", "g", "j") else "n")
        elif c == "y":
            out.append("i" if (i == n - 1 and n > 1 and prev() in VOW) else "ʝ")
        elif c == "z":
            out.append("θ" if accent == "es" else "s")
        elif c == "x":
            out.append("ks")
        elif c in "fkmpstw":
            out.append(c)
        i += 1
    return "".join(out)


EN_WORDS = {
    "d": "dˈiː", "dj": "dˈiː dʒˈeɪ", "mezclón": "mˈɛskloʊn", "mezclon": "mˈɛskloʊn", "ladies": "lˈeɪdiz", "and": "ænd", "gentlemen": "dʒˈɛntəlmən",
    "it's": "ɪts", "its": "ɪts", "this": "ðˈɪs", "is": "ˈɪz", "keep": "kˈiːp", "the": "ðə", "music": "mjˈuːzɪk", "going": "ɡˈoʊɪŋ", "floor": "flˈɔːɹ",
    "yours": "jˈɔːɹz", "in": "ɪn", "house": "hˈaʊs", "here": "hˈɪɹ", "we": "wˈiː", "go": "ɡˈoʊ", "let's": "lˈɛts", "party": "pˈɑːɹɾi", "hands": "hˈændz",
    "up": "ˈʌp", "all": "ˈɔːl", "night": "nˈaɪt", "long": "lˈɔŋ", "on": "ˈɒn", "to": "tə", "a": "ə", "you": "jˈuː", "are": "ɑːɹ", "ready": "ɹˈɛdi",
    "next": "nˈɛkst", "one": "wˈʌn", "is": "ˈɪz", "your": "jˈɔːɹ", "turn": "tˈɜːn", "it": "ɪt", "my": "mˈaɪ", "name": "nˈeɪm", "dance": "dˈæns",
    "tonight": "tənˈaɪt", "make": "mˈeɪk", "some": "sˈʌm", "noise": "nˈɔɪz", "now": "nˈaʊ", "yeah": "jˈɛə", "hey": "hˈeɪ", "come": "kˈʌm",
}
EN_LET = {"a": "æ", "b": "b", "c": "k", "d": "d", "e": "ɛ", "f": "f", "g": "ɡ", "h": "h", "i": "ɪ", "j": "dʒ", "k": "k", "l": "l", "m": "m", "n": "n",
          "o": "ɑː", "p": "p", "q": "k", "r": "ɹ", "s": "s", "t": "t", "u": "ʌ", "v": "v", "w": "w", "x": "ks", "y": "i", "z": "z"}


def en_word(w):
    """Palabra en inglés: diccionario para las frases de Mezclón; el resto, una aproximación letra por letra (aceptable para palabras cortas, no para todo)."""
    low = w.lower().replace("’", "'")
    if low in EN_WORDS:
        return EN_WORDS[low]
    s = low.replace("th", "θ").replace("sh", "ʃ").replace("ch", "tʃ").replace("ee", "iː").replace("oo", "uː").replace("ph", "f").replace("ck", "k")
    return "".join(EN_LET.get(c, c) for c in s if c.isalpha() or c in "θʃːɪ")


def text_to_phonemes(text, lang="es-AR"):
    """Texto -> cadena de fonemas con espacios y puntuación. lang: es-AR, es-MX, es-ES (acentos del español) o en-US / en-GB."""
    en = str(lang).lower().startswith("en")
    accent = "es" if str(lang).lower() == "es-es" else "ar"
    t = unicodedata.normalize("NFC", text or "")
    t = t.replace("¡", "").replace("¿", "").replace("…", ".")
    toks = re.findall(r"[\w'’áéíóúüñÁÉÍÓÚÜÑ]+|[,.!?;:]", t)
    out = []
    for tk in toks:
        if tk in KEEP_PUNCT:
            if out:
                out[-1] += tk
        else:
            if tk.isdigit():
                continue
            out.append(en_word(tk) if en else word_phonemes(tk, accent))
    return " ".join(out)


def phoneme_ids(phonemes, id_map):
    """Secuencia de ids para el modelo (BOS, cada fonema seguido de PAD, EOS). Los símbolos que el modelo no conoce se saltean."""
    ids = list(id_map.get("^", [1]))
    pad = list(id_map.get("_", [0]))
    for ch in phonemes:
        m = id_map.get(ch)
        if m is None:
            continue
        ids.extend(m)
        ids.extend(pad)
    ids.extend(id_map.get("$", [2]))
    return ids


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------
def prepare_audio(y, sr):
    """Recorta silencios, normaliza y lleva a la frecuencia del motor (SR)."""
    y = np.asarray(y, np.float32).reshape(-1)
    if not len(y) or not np.isfinite(y).all():
        return np.zeros(0, np.float32)
    thr = 0.02 * float(np.abs(y).max() + 1e-9)
    nz = np.where(np.abs(y) > thr)[0]
    if len(nz):
        y = y[max(0, nz[0] - int(0.03 * sr)):nz[-1] + int(0.08 * sr)]
    if sr != SR:
        g = math.gcd(int(sr), SR)
        y = signal.resample_poly(y, SR // g, int(sr) // g).astype(np.float32)
    pk = float(np.abs(y).max()) + 1e-9
    y = y * (0.8 / pk)
    f = int(0.012 * SR)
    if len(y) > 2 * f:
        y[:f] *= np.linspace(0, 1, f, dtype=np.float32)
        y[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    return y.astype(np.float32)


class Voice:
    """Una voz Piper cargada (CPU). `speak(texto)` devuelve audio mono a SR."""

    def __init__(self, onnx_path, json_path=None, lang="es-AR"):
        self.lang = lang
        from . import aipack
        ort = aipack._ort()
        if ort is None:
            raise RuntimeError(tr("El motor de IA no arrancó en esta PC"))
        cfg = json.load(open(json_path or onnx_path + ".json", encoding="utf-8"))
        self.sr = int(cfg.get("audio", {}).get("sample_rate", 22050))
        self.id_map = cfg["phoneme_id_map"]
        inf = cfg.get("inference", {})
        self.scales = np.array([inf.get("noise_scale", 0.667), inf.get("length_scale", 1.0), inf.get("noise_w", 0.8)], np.float32)
        self.speakers = int(cfg.get("num_speakers", 1))
        so = ort.SessionOptions()
        so.log_severity_level = 3
        so.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))
        self.sess = ort.InferenceSession(onnx_path, so, providers=["CPUExecutionProvider"])
        self.names = [i.name for i in self.sess.get_inputs()]

    def speak(self, text, speaker=0):
        from . import aipack
        ids = np.array([phoneme_ids(text_to_phonemes(text, self.lang), self.id_map)], np.int64)
        feed = {}
        for nm in self.names:
            if nm == "input":
                feed[nm] = ids
            elif nm == "input_lengths":
                feed[nm] = np.array([ids.shape[1]], np.int64)
            elif nm == "scales":
                feed[nm] = self.scales
            elif nm == "sid":
                feed[nm] = np.array([int(speaker) % max(1, self.speakers)], np.int64)
        with aipack._S["run"]:                                   # el motor no tolera dos pasadas a la vez
            y = self.sess.run(None, feed)[0]
        return prepare_audio(y, self.sr)


# ---------------------------------------------------------------------------
# Quién habla y cuándo
# ---------------------------------------------------------------------------
class Speaker:
    """Programa las frases: cada tanto (cada `every` mezclas, con algo de azar) Mezclón dice algo mientras se mezcla.
    La frase se sintetiza antes, en segundo plano, para que no haya demora cuando empieza la mezcla."""

    def __init__(self, engine, log=None):
        self.engine = engine
        self.log = log or (lambda m: None)
        self.on = False                 # beta: apagado por defecto
        self.voice_id = ""
        self.every = 4
        self.phrases = list(DEFAULT_PHRASES)
        self.volume = 0.9
        self.count = 0
        self.ready = None               # (texto, audio)
        self.last = ""
        self._busy = False
        self._voice = None
        self._voice_id = None
        self.lang = "es-AR"
        self._fails = 0
        self._need = None
        self.engine.on_mix = self._mix

    def active(self):
        return bool(self.on and self.voice_id and self._fails < 3)

    def _load(self):
        if self._voice is not None and self._voice_id == self.voice_id:
            return self._voice
        from . import aipack
        paths = aipack.voice_paths(self.voice_id)
        if paths is None:
            return None
        info = aipack.voice_info(self.voice_id) or {}
        self.lang = str(info.get("lang") or "es-AR")
        self._voice = Voice(paths[0], paths[1], self.lang)
        self._voice_id = self.voice_id
        return self._voice

    def _pick(self):
        pool = list(self.phrases)
        if pool == list(DEFAULT_PHRASES) and str(self.lang).lower().startswith("en"):       # frases de siempre: en el idioma de la voz
            pool = list(DEFAULT_PHRASES_EN)
        opts = [p for p in pool if p != self.last] or pool
        return random.choice(opts)

    def prepare(self):
        """Llamar seguido (cada tick del DJ): si falta, arma la próxima frase en segundo plano."""
        if not self.active() or self.ready is not None or self._busy:
            return
        self._busy = True
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self):
        try:
            txt = self._pick()
            v = self._load()
            if v is None:
                raise RuntimeError("voz no instalada")
            y = v.speak(txt)
            if len(y):
                self.ready = (txt, y)
                self._fails = 0
        except Exception as ex:
            self._fails += 1
            self.log(tr("Voz de Mezclón: no pude armar la frase (%s)") % ex)
        finally:
            self._busy = False

    def _mix(self, move):
        """Lo llama el motor cuando empieza una mezcla."""
        if not self.active():
            return
        self.count += 1
        if self.count < max(1, self.every + random.choice((-1, 0, 0, 1))):
            return
        r = self.ready
        if r is None:
            return
        self.ready = None
        self.count = 0
        self.last = r[0]
        self.engine.say(r[1], delay=1.5, gain=self.volume)

    def test(self, text=None):
        """Para «Probar voz» en Configuración: devuelve el audio (o lanza el error)."""
        v = self._load()
        if v is None:
            raise RuntimeError(tr("Esa voz no está descargada"))
        return v.speak(text or self._pick())
