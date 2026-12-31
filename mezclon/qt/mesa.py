"""La mesa de DJ dibujada con QPainter: dos decks (información arriba y medio disco abajo, SYNC/CUE, vúmetros) y el mezclador (EQ por deck y crossfader).
Se dibuja en un espacio lógico de 888x214 que se escala al tamaño del widget. Solo repinta cuando se ve y algo cambió."""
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

W, H = 888, 214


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

    # Cada deck: la información arriba y medio disco que asoma desde abajo (el centro queda en el borde).
    CY, R = 210, 98

    def _estatico(self, p):
        for side, x0 in ((0, 12), (1, 538)):
            col = M["side"][side]
            p.setPen(QPen(_c(blend(col, M["edge"], 0.7)), 1))
            p.setBrush(_c(M["panel"]))
            p.drawRect(QRectF(x0, 4, 350, 206))
            g = QLinearGradient(0, 4, 0, 110)
            g.setColorAt(0, _c(blend(col, M["panel"], 0.82)))
            g.setColorAt(1, _c(M["panel"]))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            p.drawRect(QRectF(x0 + 1, 6, 348, 104))
            p.setBrush(_c(col))
            p.drawRect(QRectF(x0, 4, 350, 2))
            self._txt(p, x0 + 12, 18, tr("DECK %d") % (side + 1), col, 9, True, "w")
            cx = x0 + 175
            p.save()
            p.setClipRect(QRectF(x0, 4, 350, self.CY - 4))
            p.setPen(QPen(_c("#2a2f3d"), 2))
            p.setBrush(_c("#0a0b0f"))
            p.drawEllipse(QPointF(cx, self.CY), self.R, self.R)
            p.setPen(QPen(_c("#171a22"), 1))
            p.setBrush(Qt.NoBrush)
            for rr in (88, 78, 68, 58, 48):
                p.drawEllipse(QPointF(cx, self.CY), rr, rr)
            p.restore()
        p.setPen(QPen(_c(M["edge"]), 1))
        p.setBrush(_c(M["mixer"]))
        p.drawRect(QRectF(374, 4, 152, 206))
        self._txt(p, 450, 201, tr("CROSSFADER"), M["dim"], 7)
        p.setPen(QPen(_c(M["slot"]), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(396, 182, 504, 182)

    def _deck(self, p, side, x0, deck, role, level, eng):
        col = M["side"][side]
        cx, cy, R = x0 + 175, self.CY, self.R
        if deck is None:
            p.save()
            p.setClipRect(QRectF(x0, 4, 350, cy - 4))
            p.setPen(Qt.NoPen)
            p.setBrush(_c(M["off"]))
            p.drawEllipse(QPointF(cx, cy), 36, 36)
            p.restore()
            self._txt(p, cx, 60, tr("vacío"), M["dim"])
            self.vu[side] = [v * 0.8 for v in self.vu[side]]
            return
        playing = not (role == "nxt" and (eng.trans is None or eng.trans.tf < 0))
        ang = (deck.pos / SR * 200.0) if playing else 0.0
        p.save()
        p.setClipRect(QRectF(x0, 4, 350, cy - 4))
        for k, tono in ((0, "#e8ecf5"), (120, "#4a5062"), (240, "#4a5062")):
            a = math.radians(-ang + 90 + k)          # la marca clara arranca apuntando arriba
            p.setPen(QPen(_c(tono), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx + 42 * math.cos(a), cy - 42 * math.sin(a)), QPointF(cx + (R - 6) * math.cos(a), cy - (R - 6) * math.sin(a)))
        p.setPen(Qt.NoPen)
        p.setBrush(_c(col))
        p.drawEllipse(QPointF(cx, cy), 36, 36)
        p.setBrush(_c("#101218"))
        p.drawEllipse(QPointF(cx, cy), 7, 7)
        p.restore()
        i = deck.t.info
        estado = tr("Mezclando") if eng.trans is not None else (tr("Sonando") if role == "cur" else tr("Siguiente"))
        self._txt(p, x0 + 338, 18, estado, M["dim"], 8, False, "e")
        title = deck.t.entry.title
        self._txt(p, x0 + 12, 46, (title[:27] + tr("…")) if len(title) > 28 else title, M["txt"], 12, True, "w")
        datos = "%s / %s  ·  %+.1f %%" % (fmt(deck.pos / SR), fmt(i.dur), (deck.rate - 1) * 100)
        self._txt(p, x0 + 12, 70, datos, M["dim"], 9, False, "w")
        self._txt(p, x0 + 338, 49, "%.1f" % (i.bpm * max(deck.rate, 0.0)), col, 24, True, "e")
        self._txt(p, x0 + 338, 72, tr("BPM"), M["dim"], 8, False, "e")
        p.setPen(Qt.NoPen)
        p.setBrush(_c(M["off"]))
        p.drawRect(QRectF(x0 + 12, 86, 326, 3))
        p.setBrush(_c(col))
        p.drawRect(QRectF(x0 + 12, 86, 326 * min(1.0, max(0.0, deck.pos / max(len(deck.t.audio), 1))), 3))
        sync_on = bool(eng.tele.get("sync")) and eng.trans is not None
        cue_on = role == "nxt" and eng.trans is None
        for lab, on, bx in (("SYNC", sync_on, x0 + 12), ("CUE", cue_on, x0 + 294)):
            p.setPen(Qt.NoPen)
            p.setBrush(_c(col if on else M["off"]))
            p.drawRect(QRectF(bx, 186, 44, 18))
            self._txt(p, bx + 22, 195, lab, M["on_txt"] if on else M["dim"], 8, True)
        for ch in (0, 1):                             # vúmetros: uno a cada lado del disco
            self.vu[side][ch] = max(level[ch], self.vu[side][ch] * 0.82)
            lit = int(min(1.0, self.vu[side][ch] * 1.3) * 10)
            bx = x0 + (20 if ch == 0 else 316)
            for sg in range(10):
                y = 171 - sg * 8
                c = col if sg < 7 else ("#ffd23b" if sg < 9 else "#ff4d4d")
                p.setPen(Qt.NoPen)
                p.setBrush(_c(c if sg < lit else M["off"]))
                p.drawRect(QRectF(bx, y, 14, 5))

    def _perilla(self, p, cx, cy, r, gain, color, label):
        p.setPen(QPen(_c(M["slot"]), 2))
        p.setBrush(_c(M["knob"]))
        p.drawEllipse(QPointF(cx, cy), r, r)
        val = min(1.0, max(0.0, 0.5 * gain))
        a = math.radians(225 - 270 * val)
        p.setPen(QPen(_c(color), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx, cy), QPointF(cx + (r - 3) * math.cos(a), cy - (r - 3) * math.sin(a)))
        self._txt(p, cx, cy + r + 7, label, M["dim"], 7)

    def _mezclador(self, p, eng, tele, decks, gains, cs):
        dj = self.dj
        name = tr(tele.get("move", ""))
        recent = time.time() - tele.get("move_t", 0) < 10 or eng.trans is not None
        label, lcol = (name, M["warn"]) if (name and recent) else (tr("MESA LISTA"), M["dim"])
        if dj.paused:
            label, lcol = "PAUSA", M["hot"]
        self._txt(p, 450, 18, label, lcol, 9, True, ancho=140)
        fxl = tele.get("fx", "")
        if fxl:
            self._txt(p, 450, 33, "● " + fxl, M["hot"], 8, True)
        for ci, side in enumerate((0, 1)):
            x = 412 + ci * 76
            g = gains.get(side, (0, 0, 0)) if side in decks else (1, 1, 1)
            for ri, (lab, gi) in enumerate((("HI", 2), ("MID", 1), ("LOW", 0))):
                self._perilla(p, x, 54 + ri * 42, 13, g[gi], M["side"][side], lab)
        pos = tele.get("xf", 0.0)
        pos = pos if cs == 0 else 1 - pos
        if eng.cur is None:
            pos = 0.5
        hx = 396 + 108 * pos
        p.setPen(QPen(_c(M["fader_edge"]), 1))
        p.setBrush(_c(M["fader"]))
        p.drawRect(QRectF(hx - 7, 171, 14, 22))
        p.setPen(QPen(_c("#10121a"), 2))
        p.drawLine(QPointF(hx, 173), QPointF(hx, 191))
