"""Géneros, técnicas de mezcla y clasificación por palabras clave."""
import re

from .i18n import tr

AUDIO_EXT = (".mp3", ".mp4", ".m4a", ".wav", ".flac", ".ogg", ".aac", ".webm", ".mkv", ".opus")

CONF_MIN = 1.3   # confianza mínima de la grilla de beats para mezclar "a tempo"


# ---------------------------------------------------------------------------
# Técnicas de mezcla
#   sync : necesita tempos compatibles y grilla confiable (beatmatch)
#   ov   : los dos temas suenan a la vez (mezcla solapada, la más natural)
#   pre  : beats de "preparación" antes de que entre el tema nuevo (solo técnicas sin solape)
# ---------------------------------------------------------------------------
MOVES = {
    "eq_blend":     dict(nombre="MEZCLA CON EQ",     sync=True,  ov=True,  pre=0),
    "bass_swap":    dict(nombre="CAMBIO DE GRAVES",  sync=True,  ov=True,  pre=0),
    "filter_blend": dict(nombre="MEZCLA CON FILTRO", sync=True,  ov=True,  pre=0),
    "slow_fade":    dict(nombre="FUNDIDO SUAVE",     sync=True,  ov=True,  pre=0, scale=1.5),   # graves y medios se cruzan despacio
    "quick_swap":   dict(nombre="CAMBIO RAPIDO",     sync=True,  ov=True,  pre=0, scale=0.5),   # solape corto con cambio de graves
    "lp_open":      dict(nombre="ENTRADA CON FILTRO", sync=True, ov=True,  pre=0),              # el nuevo entra "tapado" y se abre
    "free_blend":   dict(nombre="MEZCLA LIBRE",      sync=False, ov=True,  pre=0),
    "echo_blend":   dict(nombre="MEZCLA CON ECO",    sync=True,  ov=True,  pre=0),              # el saliente se va en ecos mientras entra el nuevo
    "bass_kill":    dict(nombre="CORTE DE GRAVES",   sync=True,  ov=True,  pre=0),              # sin graves un rato (respiro) y vuelven con el nuevo
    "echo_out":     dict(nombre="ECHO OUT",          sync=False, ov=False, pre=4),
    "filter_drop":  dict(nombre="FILTRO + DROP",     sync=False, ov=False, pre=8),
    "roll_drop":    dict(nombre="ROLL + DROP",       sync=False, ov=False, pre=4),
    "cut":          dict(nombre="CORTE EN EL UNO",   sync=False, ov=False, pre=0),
    "brake":        dict(nombre="FRENO DE PLATO",    sync=False, ov=False, pre=2),
    "backspin":     dict(nombre="BACKSPIN",          sync=False, ov=False, pre=2),
}


# ---------------------------------------------------------------------------
# Perfiles por género
#   bpm      : rango donde se "pliega" el tempo detectado (evita medio/doble tiempo)
#   beats    : duración (en beats) de las mezclas a tempo (32 beats ≈ 15 s a 128 BPM: los dos temas conviven bastante)
#   secs     : duración (en segundos) de la mezcla libre, cuando los tempos no calzan
#   moves    : técnicas que usa ese DJ y con qué frecuencia relativa
#   max_play : segundos máximos que suena un tema antes de empezar a mezclar
#   limit    : cuánto se puede acelerar/frenar un tema para igualar tempos
#   target   : balance espectral objetivo (graves, medios, agudos) para la auto-EQ
#   harm     : True = géneros tranquilos/melódicos, donde importa que las tonalidades combinen
# Los cortes secos (cut, brake, backspin, drops) quedaron fuera de los perfiles: suenan forzados.
# ---------------------------------------------------------------------------
PROFILES = {
    "bachata":     dict(nombre="Bachata",     bpm=(100, 145), beats=16, secs=16, harm=True,
                        moves=dict(eq_blend=5, slow_fade=2, filter_blend=1, echo_out=1),
                        max_play=175, limit=0.05, target=(0.50, 0.42, 0.08)),
    "rock":        dict(nombre="Rock",        bpm=(90, 180),  beats=16, secs=12,
                        moves=dict(eq_blend=5, filter_blend=1, lp_open=1, echo_out=1,echo_blend=1),
                        max_play=210, limit=0.05, target=(0.45, 0.45, 0.10)),
    "electronica": dict(nombre="Electrónica", bpm=(105, 150), beats=16, secs=20,
                        moves=dict(bass_swap=5, filter_blend=4, lp_open=2, eq_blend=1, echo_out=1,bass_kill=2, echo_blend=1),
                        max_play=300, limit=0.05, target=(0.60, 0.32, 0.08)),
    "techengue":   dict(nombre="Techengue",   bpm=(85, 150),  beats=16, secs=12,
                        moves=dict(bass_swap=4, quick_swap=2, filter_blend=3, eq_blend=2, echo_out=1,bass_kill=1, echo_blend=1),
                        max_play=150, limit=0.05, target=(0.58, 0.34, 0.08)),
    "reggaeton":   dict(nombre="Reggaetón",   bpm=(85, 112),  beats=16, secs=12,
                        moves=dict(bass_swap=4, quick_swap=3, eq_blend=2, filter_blend=1, echo_out=1,echo_blend=1, bass_kill=1),
                        max_play=170, limit=0.05, target=(0.58, 0.34, 0.08)),
    "hiphop":      dict(nombre="Hip hop / Trap", bpm=(70, 112), beats=16, secs=12,
                        moves=dict(quick_swap=3, eq_blend=3, bass_swap=2, echo_out=2,echo_blend=1),
                        max_play=150, limit=0.05, target=(0.58, 0.34, 0.08)),
    "cumbia":      dict(nombre="Cumbia",      bpm=(80, 118),  beats=16, secs=14, harm=True,
                        moves=dict(eq_blend=5, slow_fade=2, bass_swap=1, echo_out=1),
                        max_play=170, limit=0.05, target=(0.50, 0.42, 0.08)),
    "cuarteto":    dict(nombre="Cuarteto",    bpm=(115, 150), beats=16, secs=12,
                        moves=dict(eq_blend=4, quick_swap=3, bass_swap=2, filter_blend=1),
                        max_play=170, limit=0.05, target=(0.50, 0.42, 0.08)),
    "salsa":       dict(nombre="Salsa",       bpm=(140, 200), beats=16, secs=16, harm=True,
                        moves=dict(eq_blend=5, slow_fade=2, echo_out=1),
                        max_play=200, limit=0.05, target=(0.46, 0.46, 0.08)),
    "pop":         dict(nombre="Pop",         bpm=(85, 135),  beats=16, secs=14,
                        moves=dict(eq_blend=4, filter_blend=2, lp_open=2, quick_swap=1, echo_out=1,echo_blend=1),
                        max_play=190, limit=0.05, target=(0.50, 0.42, 0.08)),
    "balada":      dict(nombre="Baladas / Lentos", bpm=(55, 100), beats=16, secs=18, harm=True,
                        moves=dict(slow_fade=5, eq_blend=2, echo_out=1),
                        max_play=200, limit=0.05, target=(0.46, 0.46, 0.08)),
    "general":     dict(nombre="General",     bpm=(80, 170),  beats=16, secs=14,
                        moves=dict(eq_blend=4, bass_swap=2, filter_blend=2, lp_open=1, echo_out=1,echo_blend=1, bass_kill=1),
                        max_play=210, limit=0.05, target=(0.52, 0.40, 0.08)),
}

KEYWORDS = [                      # "xxx$" = palabra exacta; sin $ = cualquier palabra que empiece así
    ("techengue", ["techengue", "tekengue", "techenge", "tekenge", "dembow"]),
    ("reggaeton", ["reggaeton", "reggaetón", "regueton", "reguetón", "perreo", "urbano"]),
    ("hiphop", ["hip hop", "hip-hop", "hiphop", "rap$", "rapero", "trap", "drill"]),
    ("cuarteto", ["cuarteto"]),
    ("cumbia", ["cumbia", "villera"]),
    ("salsa", ["salsa", "timba"]),
    ("bachata", ["bachata"]),
    ("balada", ["balada", "romantic", "romántic", "lento", "slow$"]),
    ("rock", ["rock", "metal", "punk", "indie", "grunge"]),
    ("pop", ["pop$"]),
    ("electronica", ["electr", "edm", "house", "techno", "trance", "dance", "remix"]),
]


def classify_text(text):
    """Género probable de un tema según su título, canal y etiquetas (None si no se nota)."""
    return guess_genre(re.sub(r"\b(remix\w*|dance\w*)", " ", text or "", flags=re.I))


def genre_label(key):
    return tr(PROFILES[key]["nombre"]) if key in PROFILES else (key or "")


def guess_genre(text):
    t = (text or "").lower()
    for key, words in KEYWORDS:
        for w in words:
            pat = r"\b" + re.escape(w[:-1]) + r"\b" if w.endswith("$") else r"\b" + re.escape(w)
            if re.search(pat, t):
                return key
    return None
