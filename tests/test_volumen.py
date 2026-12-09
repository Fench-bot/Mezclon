"""Volumen entre temas: objetivo elegible, nivelación dentro del tema y limitador (audio sintético)."""
import numpy as np
from _shim import dj
from mezclon import analysis, engine
from mezclon.analysis import NORM, loudness, level_curve, track_gain, Info
SR = 22050
rng = np.random.default_rng(3)


def tone(sec, amp):
    t = np.arange(int(sec * SR)) / SR
    return (amp * (np.sin(2 * np.pi * 220 * t) + 0.5 * np.sin(2 * np.pi * 1500 * t) + 0.3 * rng.standard_normal(len(t)))).astype(np.float32)


# --- la ganancia lleva temas de distinto volumen al mismo nivel
NORM.update(on=True, level=True, target=-17.5)
res = []
for amp in (0.04, 0.1, 0.25):
    y = tone(20, amp); i = Info(); i.loud = loudness(y, SR); i.peak = float(np.abs(y).max())
    res.append(i.loud + 20 * np.log10(track_gain(i)))
assert max(res) - min(res) < 0.3, res                                    # quedan a menos de 0,3 dB entre sí
assert abs(res[1] - (-17.5)) < 0.3
# cambiar el objetivo se nota enseguida
i = Info(); y = tone(20, 0.1); i.loud, i.peak = loudness(y, SR), float(np.abs(y).max())
g_norm = track_gain(i); NORM["target"] = -15.0; g_alto = track_gain(i); NORM["target"] = -20.0; g_bajo = track_gain(i); NORM["target"] = -17.5
assert abs(20 * np.log10(g_alto / g_norm) - 2.5) < 0.05 and abs(20 * np.log10(g_bajo / g_norm) + 2.5) < 0.05
# límites: no sube un tema casi mudo más de 12 dB ni baja a cero
i.loud, i.peak = -45.0, 0.1; assert track_gain(i) <= analysis.GAIN_MAX + 1e-6
i.loud, i.peak = -3.0, 0.9; assert track_gain(i) >= analysis.GAIN_MIN - 1e-6
i.loud = -70.0; assert track_gain(i) == 1.0
# los picos no se disparan al subir un tema flojo pero con picos altos
i.loud, i.peak = -30.0, 0.8; assert track_gain(i) * 0.8 <= analysis.PEAK_MAX + 1e-6

# --- nivelación dentro del tema: intro floja y estribillo fuerte
y = np.concatenate([tone(20, 0.03), tone(30, 0.12)])
integ = loudness(y, SR)
t, g = level_curve(y, SR, integ, 5.0)
assert len(t) == len(g) and t[0] > 5.0 and np.all(np.diff(t) > 0)
db = 20 * np.log10(g)
assert db[:10].mean() > 1.0 and db[-10:].mean() < -0.5, (db[:10].mean(), db[-10:].mean())        # sube lo flojo, baja lo fuerte
assert np.abs(db).max() <= analysis.LEVEL_MAX_DB + 0.01
assert db[:10].mean() - db[-10:].mean() < 12                                                     # corrige solo una parte de la diferencia
# tema parejo: casi no se toca
t, g = level_curve(tone(40, 0.1), SR, loudness(tone(40, 0.1), SR), 0.0); assert np.abs(20 * np.log10(g)).max() < 1.0
# tema muy corto o silencioso: sin curva
t, g = level_curve(tone(5, 0.1), SR, -20.0, 0.0); assert len(g) == 1 and g[0] == 1.0
t, g = level_curve(np.zeros(SR * 30, np.float32), SR, -70.0, 0.0); assert len(g) == 1

# --- el Deck aplica la curva solo si está activada
class A: pass
info = Info(); info.active_start, info.play_end = 0.0, 30.0
info.lv_t, info.lv_g = np.array([0.0, 30.0]), np.array([2.0, 2.0], np.float32)
info.gain, info.eq = 1.0, [1, 1, 1]
audio = np.ones((engine.SR * 31, 2), np.float32) * 0.1
d = engine.Deck(engine.TrackData(None, info, audio)); d.pos = engine.SR * 5.0
NORM.update(on=True, level=True); a = d.read(2048)
d.pos = engine.SR * 5.0; NORM["level"] = False; b = d.read(2048); NORM["level"] = True
assert abs(a[1000, 0] / b[1000, 0] - 2.0) < 1e-3

# --- limitador: nunca pasa el techo (con margen), no distorsiona lo bajo y se recupera
L = engine.Limiter()
x = (np.sin(2 * np.pi * 110 * np.arange(engine.SR * 3) / engine.SR) * 2.0)[:, None].repeat(2, 1).astype(np.float32)
x[engine.SR:2 * engine.SR] *= 0.1
out = np.concatenate([L.process(x[k:k + 1024]) for k in range(0, len(x), 1024)])
assert np.abs(out).max() < 0.95 and np.abs(np.diff(out[:, 0])).max() < 0.05          # sin saltos (clics)
seg = slice(engine.SR + 12000, engine.SR + 14000)
assert abs(np.abs(out[seg]).max() / np.abs(x[seg]).max() - 1.0) < 0.02                 # el tramo bajo recuperó su nivel
q = (rng.standard_normal((1024, 2)) * 0.05).astype(np.float32)
assert np.array_equal(engine.Limiter().process(q), q)                                  # música baja: pasa idéntica
assert engine.Limiter().process(np.zeros((0, 2), np.float32)).shape == (0, 2)
print("volumen OK")
