"""Motor de audio en tiempo real: ecualizador, decks, transiciones y salida."""
import copy
import math
import time
import threading

import numpy as np
from scipy import signal

from .analysis import NORM, track_gain
from .constants import SR
from .mixing import compat, curves, plan_mix, smooth
from .profiles import CONF_MIN, MOVES
from .ritmo import bpm_at, frac_index, period_at, time_of


# ---------------------------------------------------------------------------
# Filtros y efectos
# ---------------------------------------------------------------------------
def rbj(kind, fc, q):
    fc = float(np.clip(fc, 20, SR * 0.45))
    w0 = 2 * math.pi * fc / SR
    cw, al = math.cos(w0), math.sin(w0) / (2 * q)
    if kind == "hp":
        b = [(1 + cw) / 2, -(1 + cw), (1 + cw) / 2]
    else:
        b = [(1 - cw) / 2, 1 - cw, (1 - cw) / 2]
    a0 = 1 + al
    return np.array([[b[0] / a0, b[1] / a0, b[2] / a0, 1.0, -2 * cw / a0, (1 - al) / a0]])


def make_boom():
    t = np.arange(int(0.9 * SR)) / SR
    sub = np.sin(2 * math.pi * (46 + 70 * np.exp(-t * 16)) * t) * np.exp(-t * 4.5) * 0.85
    nz = np.random.default_rng(7).standard_normal(len(t)) * np.exp(-t * 20) * 0.22
    b = (sub + nz).astype(np.float32)
    return np.stack([b, b], 1)

BOOM = make_boom()

MASTER_BANDS = (("ls", 80, "60 Hz"), ("pk", 250, "250 Hz"), ("pk", 1000, "1 kHz"), ("pk", 4000, "4 kHz"), ("hs", 10000, "12 kHz"))


def rbj_eq(kind, fc, db, q=0.9):
    """Biquad de EQ (peaking / low shelf / high shelf) del cookbook de RBJ."""
    A = 10 ** (db / 40.0)
    w0 = 2 * math.pi * fc / SR
    cw, sw = math.cos(w0), math.sin(w0)
    if kind == "pk":
        al = sw / (2 * q)
        b = [1 + al * A, -2 * cw, 1 - al * A]
        a = [1 + al / A, -2 * cw, 1 - al / A]
    else:
        al = sw / math.sqrt(2)
        k = 2 * math.sqrt(A) * al
        if kind == "ls":
            b = [A * ((A + 1) - (A - 1) * cw + k), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - k)]
            a = [(A + 1) + (A - 1) * cw + k, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - k]
        else:
            b = [A * ((A + 1) + (A - 1) * cw + k), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - k)]
            a = [(A + 1) - (A - 1) * cw + k, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - k]
    return [b[0] / a[0], b[1] / a[0], b[2] / a[0], 1.0, a[1] / a[0], a[2] / a[0]]


def master_sos(gains):
    return np.array([rbj_eq(k, f, float(g)) for (k, f, _), g in zip(MASTER_BANDS, gains)])


class MasterEQ:
    """Ecualizador general del programa: se aplica a todo lo que suena, por encima de la mezcla del DJ."""

    def __init__(self):
        self.gains = [0.0] * len(MASTER_BANDS)
        self.sos = None
        self.pre = 1.0
        self.z = np.zeros((len(MASTER_BANDS), 2, 2))

    def set_gains(self, gains):
        g = [float(np.clip(v, -12, 12)) for v in gains][:len(MASTER_BANDS)]
        g += [0.0] * (len(MASTER_BANDS) - len(g))
        self.gains = g
        if all(abs(v) < 0.05 for v in g):
            self.sos, self.pre = None, 1.0
        else:                                    # compensa la mitad de la subida más grande para no saturar
            self.pre = 10 ** (-max(0.0, max(g)) * 0.5 / 20)
            self.sos = master_sos(g)

    def process(self, x):
        sos = self.sos
        if sos is None:
            self.z[:] = 0
            return x
        y, self.z = signal.sosfilt(sos, x, axis=0, zi=self.z)
        return (y * self.pre).astype(np.float32)


class Echo:
    """Delay con realimentación oscura, como el echo de una mesa."""

    def __init__(self):
        self.L = SR * 3
        self.buf = np.zeros((self.L, 2), np.float32)
        self.sos = signal.butter(1, 3200, "lowpass", fs=SR, output="sos")
        self.z = np.zeros((1, 2, 2))
        self.w, self.d, self.fb = 0, SR // 2, 0.58
        self.active, self.quiet = False, 0

    def arm(self, delay):
        self.buf[:] = 0
        self.z[:] = 0
        self.w, self.d, self.active, self.quiet = 0, int(max(2048, min(delay, self.L - 2048))), True, 0

    def process(self, x):
        n = len(x)
        idx = (self.w + np.arange(n)) % self.L
        wet = self.buf[(idx - self.d) % self.L]
        fbs, self.z = signal.sosfilt(self.sos, wet, axis=0, zi=self.z)
        self.buf[idx] = x + fbs.astype(np.float32) * self.fb
        self.w = (self.w + n) % self.L
        return wet


# ---------------------------------------------------------------------------
# Motor de audio en tiempo real
# ---------------------------------------------------------------------------
# Crossover de 24 dB/oct (Linkwitz-Riley): las bandas se suman exactamente al original y cada una queda bien separada
SOS_LO = np.vstack([signal.butter(2, 200, "lowpass", fs=SR, output="sos")] * 2)

SOS_LP2 = np.vstack([signal.butter(2, 2500, "lowpass", fs=SR, output="sos")] * 2)


class TrackData:
    def __init__(self, entry, info, audio):
        self.entry, self.info, self.audio = entry, info, audio


class Deck:
    def __init__(self, td, side=0):
        self.t = td
        self.side = side
        self.pos = 0.0
        self.rate = 1.0
        self.zl = np.zeros((SOS_LO.shape[0], 2, 2))
        self.zh = np.zeros((SOS_LP2.shape[0], 2, 2))

    def read(self, n, rates=None, loop=None, idx=None):
        a = self.t.audio
        N = len(a)
        if idx is not None:                  # posiciones dadas (el tema sigue los beats del otro)
            idx = np.asarray(idx, np.float64)
            self.pos = float(idx[-1] + (idx[-1] - idx[-2] if n > 1 else self.rate))
        elif rates is None:
            idx = self.pos + np.arange(n) * self.rate
            self.pos += n * self.rate
        else:
            cs = np.cumsum(rates)
            idx = self.pos + cs - rates
            self.pos += float(cs[-1])
        env = None
        if loop is not None:                 # roll: repite un tramo cada vez más corto
            ls, P = loop
            rel = idx - ls
            m = rel >= 0
            if m.any():
                L = np.where(rel < 2 * P, P, np.where(rel < 3 * P, P / 2, P / 4))
                ph = np.mod(rel, L)
                idx = np.where(m, ls + ph, idx)
                env = np.where(m, np.minimum(1.0, np.minimum(ph, L - ph) / 48.0), 1.0).astype(np.float32)[:, None]
        i0 = np.floor(idx).astype(np.int64)
        fr = (idx - i0).astype(np.float32)[:, None]
        valid = (i0 >= 0) & (i0 < N - 1)
        i0c = np.clip(i0, 0, N - 2)
        out = a[i0c] * (1 - fr) + a[i0c + 1] * fr
        out[~valid] = 0
        if env is not None:
            out = out * env
        info = self.t.info                   # solo suena la parte "canción": con micro-fundido de entrada y salida
        s_src, e_src = info.active_start * SR, info.play_end * SR
        g = np.minimum(np.clip((idx - s_src) / (0.02 * SR), 0, 1), np.clip((e_src - idx) / (1.5 * SR), 0, 1))
        g = g.astype(np.float32)
        if NORM["on"] and NORM["level"] and len(info.lv_t) > 1:         # nivelación lenta dentro del tema
            g = g * np.interp(idx / SR, info.lv_t, info.lv_g).astype(np.float32)
        return out * g[:, None]

    def bands(self, x):
        lo, self.zl = signal.sosfilt(SOS_LO, x, axis=0, zi=self.zl)
        lp2, self.zh = signal.sosfilt(SOS_LP2, x, axis=0, zi=self.zh)
        g = track_gain(self.t.info) if NORM["on"] else 1.0
        e = self.t.info.eq
        return lo * (g * e[0]), (lp2 - lo) * (g * e[1]), (x - lp2) * (g * e[2])


class Transition:
    pass




class Limiter:
    """Limitador del master: baja la ganancia ya al llegar un pico (ataque de ~1,5 ms) y la devuelve despacio (~250 ms); así los temas que se
    suben para igualar el volumen no distorsionan. Trabaja por bloques de 64 muestras con rampas entre bloques."""
    CEIL, BLK = 0.89, 64
    REL = 1.0 / (0.25 * SR / 64)             # cuánto sube la ganancia por bloque al recuperarse

    def __init__(self):
        self.g = 1.0

    def process(self, x):
        n = len(x)
        if n == 0 or (float(np.abs(x).max()) <= self.CEIL and self.g >= 1.0):
            return x
        nb = -(-n // self.BLK)
        pad = nb * self.BLK - n
        pk = np.abs(x).max(axis=1)
        if pad:
            pk = np.concatenate([pk, np.zeros(pad, pk.dtype)])
        pk = pk.reshape(nb, self.BLK).max(axis=1)
        need = np.minimum(1.0, self.CEIL / np.maximum(pk, 1e-9))
        cap = np.empty(nb + 1)                                           # tope de ganancia en cada borde de bloque: mira el bloque que viene
        cap[0], cap[nb] = 1.0, need[-1]
        cap[1:nb] = np.minimum(need[:-1], need[1:])
        gs = np.empty(nb + 1)
        gs[0] = self.g
        for i in range(nb):
            gs[i + 1] = min(cap[i + 1], gs[i] + self.REL, 1.0)           # baja de golpe, sube despacio
        ramp = np.linspace(0.0, 1.0, self.BLK, endpoint=False)
        gain = (gs[:-1, None] + (gs[1:, None] - gs[:-1, None]) * ramp[None, :]).reshape(-1)[:n]
        self.g = float(gs[-1])
        return x * gain.astype(np.float32)[:, None]


def soft_limit(x):
    ax = np.abs(x)
    over = ax > 0.7
    if over.any():
        x = np.where(over, np.sign(x) * (0.7 + 0.3 * np.tanh((ax - 0.7) / 0.3)), x)
    return x


def brake_curve(move, tb, d):
    """Velocidad relativa del plato saliente (1 = normal) según el tiempo tb desde que arranca el efecto."""
    u = np.clip(tb / max(d, 1e-6), 0, 1)
    if move == "brake":
        return (1 - u) ** 1.4
    u0 = 0.18
    first = 1 - 4.5 * smooth(u, 0.0, u0)
    second = -3.5 * np.clip(1 - (u - u0) / (1 - u0), 0, 1) ** 2
    return np.where(u < u0, first, second)


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.cur = None
        self.nxt = None
        self.plan = None
        self.trans = None
        self.running = False
        self.volume = 0.5
        self.lim = Limiter()
        self.paused = False
        self.pg = 1.0               # ganancia de pausa (micro-fundido al pausar / reanudar)
        self.dj_mode = True         # apagado: reproduce tema a tema con un fundido corto, sin técnicas de DJ
        self.fx_on = False          # riser e impacto: apagados por defecto (suenan forzados)
        self.echo = Echo()
        self.meq = MasterEQ()
        self.fx_buf = None
        self.last_move = None
        self.rng = np.random.default_rng()
        self.rec = None             # Recorder activo (graba la mezcla final)
        self.shots = []             # efectos de la botonera sonando: [clave, audio, posición, ganancia, bajar la música]
        self.duck = 1.0             # cuánto está sonando la música por debajo de un efecto
        self.tele = dict(move="", move_t=0.0, ga=(1, 1, 1), gb=(0, 0, 0), la=(0.0, 0.0), lb=(0.0, 0.0),
                         sync=False, fx="", xf=0.0, ra=1.0, rb=1.0)

    # -- control
    def start(self, td):
        with self.lock:
            d = Deck(td, 0)
            d.pos = td.info.active_start * SR
            self.cur, self.nxt, self.plan, self.trans = d, None, None, None
            self.running = True

    def _prof(self, prof):
        if self.dj_mode:
            return prof
        p = dict(prof)
        p.update(moves={"free_blend": 1.0}, secs=2.5, beats=0)
        return p

    def queue_next(self, td, prof):
        prof = self._prof(prof)
        with self.lock:
            if self.cur is None or self.trans is not None:
                return False
            self.plan = plan_mix(self.cur.t.info, td.info, prof, self.cur.pos / SR + 1.5, self.last_move)
            self.nxt = Deck(td, 1 - self.cur.side)
            return True

    def replan(self, prof):
        """Cambia la técnica de la próxima mezcla por otra (mientras no haya empezado). Devuelve la nueva técnica o None."""
        prof = self._prof(prof)
        with self.lock:
            if self.cur is None or self.nxt is None or self.trans is not None or self.plan is None:
                return None
            self.plan = plan_mix(self.cur.t.info, self.nxt.t.info, prof, self.cur.pos / SR + 1.5, self.plan.move)
            return self.plan.move

    def preview(self, pre=12.0, post=8.0, cap=100.0):
        """Renderiza (sin sonar) cómo va a ser la próxima mezcla: unos segundos antes, la transición y unos después.
        Usa un motor aparte con el mismo plan, así lo que se escucha es lo que va a pasar. Devuelve (audio estéreo, técnica) o None."""
        with self.lock:
            if self.cur is None or self.nxt is None or self.trans is not None or self.plan is None:
                return None
            ta, tb = self.cur.t, self.nxt.t
            plan = copy.copy(self.plan)
            pos = self.cur.pos
            vol, fx = self.volume, self.fx_on
        e = Engine()
        e.volume, e.fx_on = vol, fx
        e.last_move = None
        d = Deck(ta, 0)
        d.pos = max(ta.info.active_start * SR, min(plan.mix_src, max(pos, plan.mix_src - pre * SR)))
        e.cur, e.nxt, e.plan, e.running = d, Deck(tb, 1), plan, True
        out, n, started, left = [], 1024, False, None
        while len(out) * n < cap * SR:
            out.append(e.render(n))
            if e.trans is not None:
                started = True
            elif started:
                left = post * SR if left is None else left
                left -= n
                if left <= 0:
                    break
            if e.cur is None:
                break
        if not started:
            return None
        return np.concatenate(out), MOVES[plan.move]["nombre"]

    def skip(self):
        """'Mezclar ya': el DJ entra en el próximo compás con la técnica que mejor encaje."""
        with self.lock:
            if self.cur is None or self.nxt is None or self.trans is not None:
                return
            a, b = self.cur.t.info, self.nxt.t.info
            ta = self.cur.pos / SR + 0.4
            ok = compat(a, b, self.plan.limit, ta=ta)
            self.plan.move = "bass_swap" if ok else "free_blend"
            self.plan.pre = 0
            self.plan.beats = 8 if ok else 0
            self.plan.secs = 0.0 if ok else 4.0
            k = int(math.ceil(float(frac_index(a.beats, ta))))
            if a.conf >= CONF_MIN:
                k += (a.cue_k - k) % 4
            self.plan.mix_src = float(time_of(a.beats, k)) * SR

    def reset(self):
        with self.lock:
            self.running = False
            self.paused, self.pg = False, 1.0
            self.cur = self.nxt = self.plan = self.trans = None
            self.fx_buf = None
            self.shots, self.duck = [], 1.0
            self.echo.active = False

    # -- inicio de una transición
    def _begin(self):
        A, B, pl = self.cur, self.nxt, self.plan
        rem = (pl.mix_src - A.pos) / A.rate
        ia, ib = A.t.info, B.t.info
        a_eff = bpm_at(ia.beats, pl.mix_src / SR) * A.rate           # tempos en el punto de mezcla (en vivo el tempo se mueve)
        b_loc = bpm_at(ib.beats, ib.cue)
        best, mult = None, 1.0
        for m in (1.0, 2.0, 0.5):
            r = a_eff * m / b_loc
            if best is None or abs(r - 1) < abs(best - 1):
                best, mult = r, m
        ok = abs(best - 1) <= pl.limit and A.t.info.conf >= CONF_MIN and B.t.info.conf >= CONF_MIN
        move, pre, secs = pl.move, pl.pre, pl.secs
        if MOVES[move]["sync"] and not ok:      # los tempos ya no calzan: mezcla libre en vez de forzar beats
            move, pre, secs = "free_blend", 0, min(max(pl.secs, 8.0), 10.0)
        spec = MOVES[move]
        B.rate = best if (ok and move != "free_blend") else 1.0
        Pw = 60.0 / a_eff * SR                  # muestras por beat (tiempo real)
        T = Transition()
        T.move, T.ov, T.Pw = move, spec["ov"], Pw
        T.pre_n = int(pre * Pw)
        if T.ov:                                 # nunca pasarse del final del tema saliente
            room = (A.t.info.play_end * SR - pl.mix_src) / A.rate - 0.3 * SR
            total = pl.beats * Pw if spec["sync"] else secs * SR
            T.total = int(max(0.5 * SR, min(total, room)))
            T.end = T.total
        else:
            T.total = 0
            T.end = int(0.15 * Pw) if move == "echo_out" else 256
        T.tf = -int(round(rem))
        T.dph = float(getattr(pl, 'dphase', 0.0)) * SR if (ok and spec['sync'] and spec['ov']) else 0.0   # corrección de desfase medida por la autoevaluación
        B.pos = pl.cue_src + T.tf * B.rate + T.dph
        T.Psrc = period_at(ia.beats, pl.mix_src / SR) * SR
        T.ls = pl.mix_src - pre * T.Psrc
        T.follow = bool(ok and spec["sync"] and spec["ov"])        # B se pega a los beats de A: acompaña su deriva
        T.mix_x = float(frac_index(ia.beats, pl.mix_src / SR))
        T.cue_x = float(frac_index(ib.beats, ib.cue))
        T.mult = mult
        T.limit = pl.limit
        T.hz = np.zeros((1, 2, 2))
        T.nz = np.zeros((1, 2, 2))
        T.lz = np.zeros((1, 2, 2))
        T.bz = np.zeros((1, 2, 2))
        T.matched = ok and spec["sync"]
        if move in ("echo_out", "echo_blend"):
            self.echo.arm(0.75 * Pw)
        self.last_move = move
        self.trans = T
        self.tele["move"] = MOVES[move]["nombre"]
        self.tele["eval"] = (getattr(pl, "eval", ""), float(getattr(pl, "dphase", 0.0)), getattr(pl, "quality", None))
        self.tele["move_t"] = time.time()

    # -- render (llamado desde el callback de audio)
    # -- botonera
    def shot(self, clave, audio, gain=1.0, duck=True):
        """Suma un efecto sobre lo que suena; si ese mismo ya estaba sonando, lo corta. Devuelve True si arrancó."""
        with self.lock:
            if any(s[0] == clave for s in self.shots):
                self.shots = [s for s in self.shots if s[0] != clave]
                return False
            self.shots.append([clave, audio, 0, float(gain), bool(duck)])
            del self.shots[:-6]
            return True

    def playing_shots(self):
        with self.lock:
            return [s[0] for s in self.shots]

    def render(self, n):
        res, vivo = self._music(n)
        with self.lock:
            shots = list(self.shots)
        tgt = 0.35 if any(s[4] for s in shots) else 1.0
        d0 = self.duck
        d1 = max(tgt, d0 - n / (0.08 * SR)) if tgt < d0 else min(tgt, d0 + n / (0.35 * SR))
        self.duck = d1
        if d0 != 1.0 or d1 != 1.0:
            res = res * np.linspace(d0, d1, n, dtype=np.float32)[:, None]
        if shots:
            fx = np.zeros((n, 2), np.float32)
            for s in shots:
                trozo = s[1][s[2]:s[2] + n]
                fx[:len(trozo)] += trozo * s[3]
                s[2] += n
            with self.lock:
                self.shots = [s for s in self.shots if s[2] < len(s[1])]
            res = soft_limit(res + fx * min(1.0, self.volume * 1.4)).astype(np.float32)
        rec = self.rec
        if rec is not None and (vivo or shots):
            rec.feed(res)
        return res

    def _music(self, n):
        """La música (ya con volumen) y si había algo avanzando."""
        out = np.zeros((n, 2), np.float32)
        with self.lock:
            A = self.cur
            if A is None or not self.running:
                return out, False
            if self.paused and self.pg <= 0.0:
                return out, False                # en pausa: nada avanza, se retoma exactamente acá
            end_src = A.t.info.play_end * SR
            if self.trans is None and self.nxt is not None and self.plan is not None:
                remain = (end_src - A.pos) / A.rate / SR
                pl = self.plan
                if remain < 1.2:                 # último recurso anti-silencio: el tema se acaba, entra el siguiente ya
                    pl.move, pl.pre, pl.beats, pl.secs = "free_blend", 0, 0, max(0.6, remain - 0.2)
                    pl.mix_src = A.pos
                    self._begin()
                else:
                    pre_wall = pl.pre * period_at(A.t.info.beats, pl.mix_src / SR) * SR / A.rate
                    if (pl.mix_src - A.pos) / A.rate <= pre_wall + n:
                        self._begin()
            T = self.trans
            send = None
            boom_at = None
            fx = ""
            if T is None:
                lo, mi, hi = A.bands(A.read(n))
                out = lo + mi + hi
                step = 0.03 * n / SR     # el tempo vuelve a su velocidad original en un par de segundos
                A.rate += float(np.clip(1.0 - A.rate, -step, step))
                if A.pos >= end_src:
                    self.cur = None
                tele = dict(ga=(1, 1, 1), gb=(0, 0, 0), la=tuple(float(v) for v in np.abs(out).max(axis=0)), lb=(0.0, 0.0), xf=0.0,
                            sync=False)
            else:
                B = self.nxt
                mv = T.move
                a_start = A.pos
                f = T.tf + np.arange(n)
                if mv in ("brake", "backspin"):
                    tb = (f + T.pre_n) / SR
                    r = brake_curve(mv, tb, T.pre_n / SR)
                    sa = A.read(n, rates=A.rate * r)
                elif mv == "roll_drop":
                    sa = A.read(n, loop=(T.ls, T.Psrc))
                else:
                    sa = A.read(n)
                la, ma, ha = A.bands(sa)
                if T.follow and T.ov:
                    xa = frac_index(A.t.info.beats, (a_start + np.arange(n) * A.rate) / SR)
                    ib_ = time_of(B.t.info.beats, T.cue_x + T.mult * (xa - T.mix_x)) * SR + T.dph
                    d = float(np.median(np.diff(ib_))) if n > 2 else B.rate
                    if abs(d / max(B.rate, 1e-6) - 1) > max(2 * T.limit, 0.08):
                        T.follow = False             # se desviaría demasiado: se sigue a velocidad fija
                        B.rate = d if abs(d - 1) <= 0.08 else 1.0      # nunca queda estirado de más
                        sb = B.read(n)
                    else:
                        sb = B.read(n, idx=ib_)
                        B.rate = float(np.clip(d, 0.92, 1.08))
                else:
                    sb = B.read(n)
                lb, mb, hb = B.bands(sb)
                if T.ov:
                    p = np.clip(f / max(T.total, 1), 0, 1)
                    ga, gb = curves(mv, p)
                    sumA = la * ga[0][:, None] + ma * ga[1][:, None] + ha * ga[2][:, None]
                    sumB = lb * gb[0][:, None] + mb * gb[1][:, None] + hb * gb[2][:, None]
                    k = n - 1
                    dga = (float(ga[0][k]), float(ga[1][k]), float(ga[2][k]))
                    dgb = (float(gb[0][k]), float(gb[1][k]), float(gb[2][k]))
                    xf = float(gb[1][k] / (ga[1][k] + gb[1][k] + 1e-9))
                    if mv in ("filter_blend", "lp_open"):     # el saliente se va "apagando" con un filtro y el nuevo se abre
                        pm = float(p[n // 2])
                        if mv == "filter_blend":
                            fcA = 20.0 * (2500.0 / 20.0) ** float(smooth(pm, 0.30, 0.95))
                            sumA, T.hz = signal.sosfilt(rbj("hp", fcA, 1.0), sumA, axis=0, zi=T.hz)
                        fcB = 300.0 * (18000.0 / 300.0) ** float(smooth(pm, 0.0, 0.55 if mv == "filter_blend" else 0.8))
                        sumB, T.bz = signal.sosfilt(rbj("lp", fcB, 0.8), sumB, axis=0, zi=T.bz)
                        sumA, sumB = sumA.astype(np.float32), sumB.astype(np.float32)
                        fx = "FILTRO"
                    if mv == "echo_blend":                    # el saliente alimenta el eco en el tramo final y el eco sigue sonando después
                        send = (sumA * smooth(p, 0.45, 0.9)[:, None]).astype(np.float32)
                        fx = "ECO"
                else:
                    sumA = la + ma + ha
                    prog = float(np.clip((f[n // 2] + T.pre_n) / max(T.pre_n, 1), 0, 1))
                    dga = (1.0, 1.0, 1.0)
                    gateA = np.clip(1 - f / (0.004 * SR), 0, 1)
                    gateB = np.clip((f + 1) / (0.0015 * SR), 0, 1)
                    if mv in ("filter_drop", "roll_drop"):
                        top = 4000.0 if mv == "filter_drop" else 1500.0
                        fc = 40.0 * (top / 40.0) ** prog
                        sumA, T.hz = signal.sosfilt(rbj("hp", fc, 1.8), sumA, axis=0, zi=T.hz)
                        sumA = sumA.astype(np.float32)
                        dga = (max(0.0, 1.0 - prog), 1.0, 1.0)
                        fx = "FILTRO"
                        if self.fx_on:                      # riser de ruido
                            amp = (0.18 * prog ** 2) * (f < 0)
                            noise = (self.rng.standard_normal((n, 2)) * amp[:, None]).astype(np.float32)
                            noise, T.nz = signal.sosfilt(rbj("hp", 800 + 8000 * prog, 0.8), noise, axis=0, zi=T.nz)
                            sumA = sumA + noise.astype(np.float32)
                    elif mv == "echo_out":
                        # el saliente se apaga en ~1 beat mientras su eco sigue sonando; el nuevo entra suave
                        lvl = smooth(np.clip((f + T.pre_n) / max(T.pre_n, 1), 0, 1), 0.1, 0.5) * (f < 0)
                        send = (sumA * lvl[:, None]).astype(np.float32)
                        ff = f.astype(np.float64)
                        gateA = 1.0 - smooth(ff, -1.25 * T.Pw, 0.0)
                        gateB = smooth(ff, 0.0, 0.12 * T.Pw)
                        dga = (float(gateA[-1]),) * 3
                        fx = "ECHO"
                    elif mv in ("brake", "backspin"):
                        rr = float(np.clip(r[n // 2], 0, 1))
                        if mv == "brake":
                            sumA, T.lz = signal.sosfilt(rbj("lp", 250 + 9000 * rr ** 2, 0.8), sumA, axis=0, zi=T.lz)
                            sumA = sumA.astype(np.float32)
                            sumA = sumA * np.clip(r * 6, 0, 1)[:, None]
                            dga = (1.0, rr, rr)
                        else:
                            u = np.clip((f + T.pre_n) / max(T.pre_n, 1), 0, 1)
                            sumA = sumA * np.clip(1 - (u - 0.55) / 0.40, 0, 1)[:, None]
                        fx = "PLATO"
                    if mv == "roll_drop" and prog > 0:
                        fx = "ROLL"
                    sumA = sumA * gateA[:, None]
                    sumB = (lb + mb + hb) * gateB[:, None]
                    gB = float(gateB[-1])
                    xf = gB
                    dgb = (gB, gB, gB)
                    if f[0] >= 0:
                        dga = (0.0, 0.0, 0.0)
                    if T.tf <= 0 < T.tf + n and mv in ("filter_drop", "roll_drop", "backspin") and self.fx_on:
                        boom_at = -T.tf
                out = (sumA + sumB).astype(np.float32)
                tele = dict(ga=dga, gb=dgb, la=tuple(float(v) for v in np.abs(sumA).max(axis=0)),
                            lb=tuple(float(v) for v in np.abs(sumB).max(axis=0)),
                            xf=xf, sync=T.matched, ra=float(A.rate), rb=float(B.rate))
                T.tf += n
                if T.tf >= T.end:
                    self.cur, self.nxt, self.plan, self.trans = B, None, None, None
            # eco que sigue sonando aunque el tema saliente ya se apagó
            e = self.echo
            if e.active:
                wet = e.process(send if send is not None else np.zeros((n, 2), np.float32))
                out = out + wet * 1.0
                pk = float(np.abs(wet).max())
                e.quiet = e.quiet + n if (send is None and pk < 2e-3) else 0
                if e.quiet > SR:
                    e.active = False
                if pk > 0.01 and self.trans is None:
                    fx = "ECO"
            # impacto en el drop (solo con "Efectos de DJ" activado)
            off = 0
            if boom_at is not None:
                self.fx_buf, off = BOOM, int(boom_at)
            if self.fx_buf is not None:
                m = min(n - off, len(self.fx_buf))
                out[off:off + m] += self.fx_buf[:m]
                self.fx_buf = self.fx_buf[m:] if m < len(self.fx_buf) else None
            tele["fx"] = fx
            tele["move"] = self.tele.get("move", "")
            tele["move_t"] = self.tele.get("move_t", 0.0)
            tele.setdefault("ra", float(self.cur.rate) if self.cur else 1.0)
            tele.setdefault("rb", 1.0)
            self.tele = tele
        tgt = 0.0 if self.paused else 1.0
        step = n / (0.08 * SR)
        pg1 = min(tgt, self.pg + step) if tgt > self.pg else max(tgt, self.pg - step)
        if pg1 != 1.0 or self.pg != 1.0:
            out = out * np.linspace(self.pg, pg1, n, dtype=np.float32)[:, None]
        self.pg = pg1
        out = self.meq.process(out)
        return soft_limit(self.lim.process(out * self.volume)).astype(np.float32), True


class Output:
    def __init__(self, engine):
        self.engine = engine
        self.stream = None

    def start(self):
        if self.stream is not None:
            return
        import sounddevice as sd
        self.stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32",
                                      blocksize=1024, latency="high", callback=self._cb)
        self.stream.start()

    def stop(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

    def _cb(self, outdata, frames, t, status):
        outdata[:] = self.engine.render(frames)
