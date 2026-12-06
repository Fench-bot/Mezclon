"""Temas de la lista: títulos, duplicados y huellas."""
import os
import re
import unicodedata
from urllib.parse import urlparse, parse_qs

import numpy as np


# ---------------------------------------------------------------------------
# Canciones repetidas
# ---------------------------------------------------------------------------
_NOISE = re.compile(r"\b(official|oficial|video|videoclip|clip|audio|lyrics?|letra|hd|hq|4k|1080p|visuali[sz]er|"
                    r"music|musica|remaster(?:ed)?|ft|feat|featuring)\b")


def norm_title(t):
    """Título "limpio" para comparar: sin tildes, sin (Official Video), [HD], números de pista, etc."""
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"^\s*\d{1,3}\s*[-_.)]\s*", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    t = _NOISE.sub(" ", t)
    return " ".join(t.split())


def youtube_id(url):
    try:
        u = urlparse(url.strip())
    except Exception:
        return None
    host = (u.netloc or "").lower()
    if "youtu" not in host:
        return None
    v = parse_qs(u.query).get("v")
    cand = v[0] if v else None
    if not cand:
        parts = [p for p in u.path.split("/") if p]
        if "youtu.be" in host and parts:
            cand = parts[0]
        elif len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            cand = parts[1]
    return cand if cand and re.fullmatch(r"[A-Za-z0-9_-]{11}", cand) else None


def fp_similarity(a, b):
    """Correlación máxima (≈ Pearson) entre dos huellas permitiendo desfase (intros distintas). Devuelve (score, solape en filas)."""
    na, nb = len(a), len(b)
    if min(na, nb) < 40:
        return 0.0, 0
    n = 1 << (na + nb).bit_length()
    cc = np.fft.irfft(np.fft.rfft(a, n, axis=0) * np.conj(np.fft.rfft(b, n, axis=0)), n, axis=0).sum(1)
    lags = np.arange(-(nb - 1), na)
    overlap = np.where(lags >= 0, np.minimum(na - lags, nb), np.minimum(na, nb + lags))
    score = cc[lags % n] / (np.maximum(overlap, 1) * a.shape[1])
    ok = overlap >= max(40, 0.6 * min(na, nb))
    if not ok.any():
        return 0.0, 0
    k = int(np.argmax(np.where(ok, score, -1)))
    return float(score[k]), int(overlap[k])


def same_audio(a, b, thr=0.6):
    """¿Es el mismo tema (otra subida o reencode)? Mismo tempo, duración parecida y contorno de energía casi idéntico."""
    if not hasattr(a, "fp") or not hasattr(b, "fp"):
        return False
    if min(abs(a.bpm * m / b.bpm - 1) for m in (1.0, 2.0, 0.5)) > 0.02:
        return False
    la, lb = a.play_end - a.active_start, b.play_end - b.active_start
    if abs(la - lb) > 0.2 * max(la, lb):
        return False
    sc, _ = fp_similarity(a.fp, b.fp)
    return sc >= thr


# ---------------------------------------------------------------------------
# Lista de reproducción y "cerebro" del DJ
# ---------------------------------------------------------------------------
class Entry:
    _n = 0

    def __init__(self, src, title, hint=None, is_url=False):
        Entry._n += 1
        self.id = str(Entry._n)
        self.src, self.title, self.hint, self.is_url = src, title, hint, is_url
        self.path = None if is_url else src
        self.status = "en cola"
        self.info = None
        self.played = False
        self.genre = "general"
        self.vid = None          # id de YouTube (para SponsorBlock)
        self.cuts = None         # tramos no musicales de YouTube (None = sin consultar, False = no hay)
        self.cuts_used = None
        self.order = Entry._n
        self.guest = False       # lo pidió un invitado
        self.who = ""            # nombre de quien lo pidió
        self.fav = False         # favorito: tiene ventaja para sonar antes
        self.muted = False       # silenciado: no suena en esta sesión
        self.ggenre = None       # género que se le adivinó al pedido (solo para dar prioridad)
        self.removed = False
        self.pct = None          # avance de la bajada (0-1)
        self.net_fail = False    # falló por falta de internet: se reintenta solo
        self._keys = None

    def keys(self):
        """Identificadores para reconocer la misma canción: id de YouTube, ruta del archivo y título limpio."""
        if self._keys is None:
            ks = set()
            if self.is_url:
                i = youtube_id(self.src)
                if i:
                    ks.add("yt:" + i)
            elif self.path:
                ks.add("f:" + os.path.normcase(os.path.realpath(self.path)))
            if self.vid:
                ks.add("yt:" + self.vid)
            t = norm_title(self.title) if not str(self.title).startswith("http") else ""
            if len(t) >= 4:
                ks.add("t:" + t)
            self._keys = ks
        return self._keys
