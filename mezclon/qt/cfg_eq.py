"""Pestaña Ecualizador: cinco bandas generales que se aplican sobre todo lo que suena, con curva y preajustes."""
import math

import numpy as np
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QPolygonF
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSlider, QPushButton, QFrame
from scipy import signal

from ..config import load_config
from ..constants import SR
from ..engine import MASTER_BANDS, master_sos
from ..i18n import tr
from .cfg_base import Desc, ComboSinRueda, PaginaScroll
from .cfg_estado import guardar
from .estilo import colores

PRESETS = {"Plano": [0, 0, 0, 0, 0], "Más graves": [6, 3, 0, 0, 0], "Fiesta": [5, 1, -2, 2, 4],
           "Voces claras": [-2, -1, 3, 3, 1], "Suave (menos agudos)": [1, 0, 0, -3, -5]}


class Curva(QWidget):
    """Respuesta en frecuencia del ecualizador (20 Hz a 20 kHz, ±12 dB)."""
    def __init__(self, vals):
        super().__init__()
        self.vals = vals
        self.setMinimumHeight(130)

    def paintEvent(self, e):
        c = colores()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(c["panel"]))
        f = p.font()
        f.setPointSize(7)
        p.setFont(f)
        for db in (-12, -6, 0, 6, 12):
            y = h / 2 - db / 12 * (h / 2 - 8)
            p.setPen(QPen(QColor(c["dim"] if db == 0 else c["edge"]), 1))
            p.drawLine(0, int(y), w, int(y))
            p.setPen(QColor(c["dim"]))
            p.drawText(4, int(y) - 3, ("%+d dB" % db) if db else "0 dB")
        for fq in (50, 100, 500, 1000, 5000, 10000):
            x = w * math.log10(fq / 20.0) / 3.0
            p.setPen(QPen(QColor(c["edge"]), 1))
            p.drawLine(int(x), 0, int(x), h)
            p.setPen(QColor(c["dim"]))
            p.drawText(int(x) + 3, h - 4, ("%dk" % (fq // 1000)) if fq >= 1000 else str(fq))
        fr = np.geomspace(20, 20000, 160)
        _, hh = signal.sosfreqz(master_sos(self.vals), worN=fr, fs=SR)
        pts = []
        for fq, v in zip(fr, hh):
            db = max(-14.0, min(14.0, 20 * math.log10(abs(v) + 1e-9)))
            pts.append(QPointF(w * math.log10(fq / 20.0) / 3.0, h / 2 - db / 12 * (h / 2 - 8)))
        p.setPen(QPen(QColor(c["acc"]), 2))
        p.drawPolyline(QPolygonF(pts))


class _Slider(QSlider):
    """Deslizador de banda: doble clic lo vuelve a 0; la rueda no lo mueve."""
    def __init__(self, cb0):
        super().__init__(Qt.Vertical)
        self.cb0 = cb0

    def wheelEvent(self, e):
        e.ignore()

    def mouseDoubleClickEvent(self, e):
        self.cb0()


def construir(v):
    dj = v.dj
    pg = PaginaScroll()
    vals = [float(x) for x in load_config()["eq"]]
    presets = {tr(k): val for k, val in PRESETS.items()}
    pers = tr("Personalizado")

    s = pg.seccion(tr("Ecualizador general"))
    s.texto(tr("Afecta a todo lo que suena y se aplica encima de la ecualización automática del DJ y de sus mezclas. No cambia las canciones que guardás."))
    curva = Curva(vals)
    s.lay.addWidget(curva)
    fila = QHBoxLayout()
    sliders, labels = [], []

    def aplicar(guardar_=False):
        dj.engine.meq.set_gains(vals)
        for k, lb in enumerate(labels):
            lb.setText("%+.0f dB" % vals[k])
        curva.update()
        if guardar_:
            guardar(dj, eq=[float(x) for x in vals])
            cur = [round(x) for x in vals]
            combo.setCurrentText(next((n for n, val in presets.items() if val == cur), pers))

    def poner(k, val):
        vals[k] = float(val)
        sliders[k].blockSignals(True)
        sliders[k].setValue(int(round(val * 2)))
        sliders[k].blockSignals(False)

    for k, (_, _, lab) in enumerate(MASTER_BANDS):
        col = QVBoxLayout()
        lb = QLabel("%+.0f dB" % vals[k])
        lb.setObjectName("cs")
        lb.setAlignment(Qt.AlignCenter)
        sl = _Slider(lambda k=k: (poner(k, 0.0), aplicar(True)))
        sl.setRange(-24, 24)                       # pasos de 0,5 dB
        sl.setValue(int(round(vals[k] * 2)))
        sl.setMinimumHeight(110)
        sl.valueChanged.connect(lambda x, k=k: (vals.__setitem__(k, x / 2.0), aplicar()))
        sl.sliderReleased.connect(lambda: aplicar(True))
        sl.actionTriggered.connect(lambda _a: None)
        name = QLabel(lab)
        name.setAlignment(Qt.AlignCenter)
        col.addWidget(lb)
        col.addWidget(sl, 1, Qt.AlignHCenter)
        col.addWidget(name)
        fila.addLayout(col)
        sliders.append(sl)
        labels.append(lb)
    s.lay.addLayout(fila)

    barra = QHBoxLayout()
    barra.addWidget(QLabel(tr("Preajuste:")))
    combo = ComboSinRueda()
    combo.addItems(list(presets) + [pers])
    combo.setCurrentText(next((n for n, val in presets.items() if val == [round(x) for x in vals]), pers))
    combo.setMinimumWidth(200)

    def elegir(i):
        n = combo.itemText(i)
        if n in presets:
            poner_todo(presets[n])
    barra.addWidget(combo)
    rest = QPushButton(tr("Restablecer"))
    rest.setObjectName("sec")
    barra.addWidget(rest)
    barra.addStretch()
    s.lay.addLayout(barra)
    s.texto(tr("(doble clic en un deslizador lo vuelve a 0)"))

    def poner_todo(lst):
        for k, x in enumerate(lst):
            poner(k, x)
        aplicar(True)
    combo.activated.connect(elegir)
    rest.clicked.connect(lambda _=False: poner_todo([0] * 5))
    pg.eq = dict(vals=vals, poner_todo=poner_todo, aplicar=aplicar)
    aplicar()
    pg.cerrar()
    return pg
