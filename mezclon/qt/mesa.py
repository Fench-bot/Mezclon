"""La mesa de DJ dibujada con QPainter: dos decks (disco, BPM, SYNC/CUE, vúmetros) y el mezclador (EQ por deck y crossfader).
Se dibuja en un espacio lógico de 888x300 que se escala al tamaño del widget. Solo repinta cuando se ve y algo cambió."""
import math
import time

from PySide6.QtCore import Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QLinearGradient
from PySide6.QtWidgets import QWidget, QSizePolicy

from .. import theme
from ..constants import SR
from ..i18n import tr
from ..theme import MESA as M, blend
from ..util import fmt

W, H = 888, 300


def _c(hexcol, alpha=255):
    c = QColor(hexcol)
    c.setAlpha(alpha)
    return c


class Mesa(QWidget):
    def __init__(self, dj, parent=None):
        super().__init__(parent)
        self.dj = dj
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.vu = [[0.0, 0.0], [0.0, 0.0]]
        self._sig, self._t = None, 0.0
        self._ritmo = 40                     # ms entre cuadros; en ahorro de energía, 130
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tic)
        self.timer.start(40)

    def modo_eco(self, v):
        self._ritmo = 130 if v else 40

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return int(w * H / W)

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(W, H)

    def _tic(self):
        """Redibuja solo si se ve y algo cambió: oculta no gasta nada; quieta (pausa o vacía), casi nada."""
        eng = self.dj.engine
        if not self.isVisible() or self.window().isMinimized():
            self._sig = None
            self.timer.setInterval(250)
            return
        moving = eng.cur is not None and not self.dj.paused
        sig = (self.width(), self.height(), id(eng.cur), id(eng.nxt), self.dj.paused, eng.trans is not None,
               repr(eng.tele) if not moving else None)
        now = time.time()
        if moving or sig != self._sig or now - self._t > 2.0:
            self._sig, self._t = sig, now
            self.timer.setInterval(self._ritmo)
            self.update()
        else:
            self.timer.setInterval(120)

    # ---- dibujo
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        s = min(self.width() / W, self.height() / H)
        p.translate((self.width() - W * s) / 2, (self.height() - H * s) / 2)
        p.scale(s, s)
        p.fillRect(QRectF(-2000, -2000, 5000, 5000), _c(M["canvas"]))
        eng = self.dj.engine
        self._estatico(p)
        decks = {}
        if eng.cur is not None:
            decks[eng.cur.side] = (eng.cur, "cur")
        if eng.nxt is not None:
            decks[eng.nxt.side] = (eng.nxt, "nxt")
        tele = eng.tele
        cs = eng.cur.side if eng.cur is not None else 0
        gains = {cs: tele.get("ga", (1, 1, 1)), 1 - cs: tele.get("gb", (0, 0, 0))}
        levels = {cs: tele.get("la", (0.0, 0.0)), 1 - cs: tele.get("lb", (0.0, 0.0))}
        for side, x0 in ((0, 12), (1, 538)):
            d = decks.get(side)
            self._deck(p, side, x0, d[0] if d else None, d[1] if d else None, levels.get(side, (0.0, 0.0)), eng)
        self._mezclador(p, eng, tele, decks, gains, cs)

    def _txt(self, p, x, y, texto, color, size=9, bold=False, align="c", ancho=140):
        f = QFont("Fira Sans", 1)
        f.setPixelSize(size + 2)
        f.setBold(bold)
        p.setFont(f)
        p.setPen(_c(color))
        fl = {"c": Qt.AlignCenter, "w": Qt.AlignLeft | Qt.AlignVCenter, "e": Qt.AlignRight | Qt.AlignVCenter}[align]
        if align == "c":
            r = QRectF(x - ancho / 2, y - 12, ancho, 24)
        elif align == "w":
            r = QRectF(x, y - 12, 330, 24)
        else:
            r = QRectF(x - 330, y - 12, 330, 24)
        p.drawText(r, int(fl), texto)

    def _estatico(self, p):
        for side, x0 in ((0, 12), (1, 538)):
            col = M["side"][side]
            m = side == 1
            X = (lambda v, x0=x0, m=m: x0 + (350 - v if m else v))
            p.setPen(QPen(_c(blend(col, M["edge"], 0.7)), 1))
            p.setBrush(_c(M["panel"]))
            p.drawRect(QRectF(x0, 8, 350, 284))
            g = QLinearGradient(0, 10, 0, 70)
            g.setColorAt(0, _c(blend(col, M["panel"], 0.86)))
            g.setColorAt(1, _c(M["panel"]))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            p.drawRect(QRectF(x0 + 1, 10, 348, 60))
            p.setBrush(_c(col))
            p.drawRect(QRectF(x0, 8, 350, 2))
            self._txt(p, X(12), 22, tr("DECK %d") % (side + 1), col, 9, True, "e" if m else "w")
            cx, cy, R = X(120), 156, 92
            p.setPen(QPen(_c("#2a2f3d"), 2))
            p.setBrush(_c("#0a0b0f"))
            p.drawEllipse(QPointF(cx, cy), R, R)
            p.setPen(QPen(_c("#171a22"), 1))
            p.setBrush(Qt.NoBrush)
            for rr in (80, 68, 56, 44):
                p.drawEllipse(QPointF(cx, cy), rr, rr)
        p.setPen(QPen(_c(M["edge"]), 1))
        p.setBrush(_c(M["mixer"]))
        p.drawRect(QRectF(374, 8, 152, 284))
        self._txt(p, 450, 282, tr("CROSSFADER"), M["dim"], 7)
        p.setPen(QPen(_c(M["slot"]), 6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(396, 258, 504, 258)

    def _deck(self, p, side, x0, deck, role, level, eng):
        col = M["side"][side]
        m = side == 1
        X = (lambda v: x0 + (350 - v if m else v))
        an = "e" if m else "w"
        cx, cy, R = X(120), 156, 92
        p.setPen(Qt.NoPen)
        if deck is None:
            p.setBrush(_c(M["off"]))
            p.drawEllipse(QPointF(cx, cy), 30, 30)
            self._txt(p, cx, cy, tr("vacío"), M["dim"])
            self.vu[side] = [v * 0.8 for v in self.vu[side]]
            return
        playing = not (role == "nxt" and (eng.trans is None or eng.trans.tf < 0))
        ang = (deck.pos / SR * 200.0) if playing else 0.0
        for k in (0, 180):
            a = math.radians(-ang + k)
            p.setPen(QPen(_c("#cfd3df" if k == 0 else "#4a5062"), 3))
            p.drawLine(QPointF(cx + 34 * math.cos(a), cy + 34 * math.sin(a)), QPointF(cx + (R - 6) * math.cos(a), cy + (R - 6) * math.sin(a)))
        p.setPen(Qt.NoPen)
        p.setBrush(_c(col))
        p.drawEllipse(QPointF(cx, cy), 30, 30)
        p.setBrush(_c("#101218"))
        p.drawEllipse(QPointF(cx, cy), 4, 4)
        i = deck.t.info
        title = deck.t.entry.title
        self._txt(p, X(12), 40, (title[:44] + tr("…")) if len(title) > 45 else title, M["txt"], 10, True, an)
        tx = X(250)
        self._txt(p, tx, 86, "%.1f" % (i.bpm * max(deck.rate, 0.0)), col, 26, True)
        self._txt(p, tx, 112, tr("BPM"), M["dim"], 8)
        self._txt(p, tx, 132, "%+.1f %%" % ((deck.rate - 1) * 100), M["txt"], 10)
        self._txt(p, tx, 154, "%s / %s" % (fmt(deck.pos / SR), fmt(i.dur)), M["dim"], 9)
        sync_on = bool(eng.tele.get("sync")) and eng.trans is not None
        cue_on = role == "nxt" and eng.trans is None
        for j, (lab, on) in enumerate((("SYNC", sync_on), ("CUE", cue_on))):
            y = 182 + j * 30
            p.setPen(Qt.NoPen)
            p.setBrush(_c(col if on else M["off"]))
            p.drawRect(QRectF(tx - 32, y, 64, 22))
            self._txt(p, tx, y + 11, lab, M["on_txt"] if on else M["dim"], 9, True)
        for ch in (0, 1):
            self.vu[side][ch] = max(level[ch], self.vu[side][ch] * 0.82)
            lit = int(min(1.0, self.vu[side][ch] * 1.3) * 14)
            bx = x0 + (16 if m else 300) + ch * 20
            for sg in range(14):
                y = 262 - sg * 14
                c = col if sg < 9 else ("#ffd23b" if sg < 12 else "#ff4d4d")
                p.setPen(Qt.NoPen)
                p.setBrush(_c(c if sg < lit else M["off"]))
                p.drawRect(QRectF(bx, y, 14, 10))
            self._txt(p, bx + 7, 283, "LR"[ch], M["dim"], 7)

    def _perilla(self, p, cx, cy, r, gain, color, label):
        p.setPen(QPen(_c(M["slot"]), 2))
        p.setBrush(_c(M["knob"]))
        p.drawEllipse(QPointF(cx, cy), r, r)
        val = min(1.0, max(0.0, 0.5 * gain))
        a = math.radians(225 - 270 * val)
        p.setPen(QPen(_c(color), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx, cy), QPointF(cx + (r - 3) * math.cos(a), cy - (r - 3) * math.sin(a)))
        self._txt(p, cx, cy + r + 8, label, M["dim"], 7)

    def _mezclador(self, p, eng, tele, decks, gains, cs):
        dj = self.dj
        name = tr(tele.get("move", ""))
        recent = time.time() - tele.get("move_t", 0) < 10 or eng.trans is not None
        label, lcol = (name, M["warn"]) if (name and recent) else (tr("MESA LISTA"), M["dim"])
        if dj.paused:
            label, lcol = "PAUSA", M["hot"]
        self._txt(p, 450, 26, label, lcol, 9, True, ancho=140)
        fxl = tele.get("fx", "")
        if fxl:
            self._txt(p, 450, 46, "● " + fxl, M["hot"], 8, True)
        for ci, side in enumerate((0, 1)):
            x = 412 + ci * 76
            g = gains.get(side, (0, 0, 0)) if side in decks else (1, 1, 1)
            for ri, (lab, gi) in enumerate((("HI", 2), ("MID", 1), ("LOW", 0))):
                self._perilla(p, x, 84 + ri * 52, 17, g[gi], M["side"][side], lab)
        pos = tele.get("xf", 0.0)
        pos = pos if cs == 0 else 1 - pos
        if eng.cur is None:
            pos = 0.5
        hx = 396 + 108 * pos
        p.setPen(QPen(_c(M["fader_edge"]), 1))
        p.setBrush(_c(M["fader"]))
        p.drawRect(QRectF(hx - 8, 244, 16, 28))
        p.setPen(QPen(_c("#10121a"), 2))
        p.drawLine(QPointF(hx, 246), QPointF(hx, 270))
