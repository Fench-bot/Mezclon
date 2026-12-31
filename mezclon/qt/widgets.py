"""Piezas visuales reutilizables: portada, tarjeta de lista y fila de la barra lateral."""
from PySide6.QtCore import Qt, QObject, QEvent, QSize, QVariantAnimation, QRectF, QPropertyAnimation, QEasingCurve, Property, Signal, QPointF
from PySide6.QtGui import QPainter, QColor, QLinearGradient, QBrush, QPainterPath, QPixmap
from PySide6.QtWidgets import QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton

from .estilo import RADIO

_PALETA = [("#19e6ff", "#3b2bd6"), ("#ff3bd4", "#6a1b9a"), ("#6a5cff", "#1b1f6b"), ("#ffb13b", "#b83a06"), ("#3bff9e", "#00695c")]


def color_de(nombre):
    """Colores estables para una lista sin portada (siempre los mismos para el mismo nombre)."""
    return _PALETA[sum(map(ord, nombre or "")) % len(_PALETA)]


class Cover(QWidget):
    """Portada cuadrada con esquinas suaves: la imagen si hay, o un degradado con el color de la lista."""
    def __init__(self, nombre, lado, pix=None):
        super().__init__()
        self.cols, self.pix, self.zoom = color_de(nombre), pix, 1.0
        self.setFixedSize(lado, lado)

    def set_zoom(self, z):
        self.zoom = z
        self.update()

    def set_pix(self, pix):
        self.pix = pix
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), RADIO, RADIO)
        p.setClipPath(path)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.zoom != 1.0:
            p.translate(self.width() / 2, self.height() / 2)
            p.scale(self.zoom, self.zoom)
            p.translate(-self.width() / 2, -self.height() / 2)
        if self.pix is not None and not self.pix.isNull():
            p.setClipPath(path)
            s = self.pix.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawPixmap((self.width() - s.width()) // 2, (self.height() - s.height()) // 2, s)
            return
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor(self.cols[0]))
        g.setColorAt(1, QColor(self.cols[1]))
        p.fillPath(path, QBrush(g))
        p.setBrush(QColor(255, 255, 255, 60))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(self.width() * .5, self.height() * .5), self.width() * .22, self.width() * .16)


class Reaccion(QObject):
    """El ícono de un botón crece apenas al pasar el mouse y se hunde al apretar."""
    def mirar(self, boton):
        boton._base = boton.iconSize().width()
        a = boton._anim = QVariantAnimation(boton)
        a.setDuration(120)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.valueChanged.connect(lambda v, b=boton: b.setIconSize(QSize(int(v), int(v))))
        boton.installEventFilter(self)

    def eventFilter(self, b, ev):
        extra = {QEvent.Enter: 5, QEvent.Leave: 0, QEvent.MouseButtonPress: -3, QEvent.MouseButtonRelease: 5}.get(ev.type())
        if extra is not None and b.isEnabled():
            b._anim.stop()
            b._anim.setStartValue(b.iconSize().width())
            b._anim.setEndValue(b._base + extra)
            b._anim.start()
        return False


class Card(QFrame):
    """Tarjeta de lista: al pasar el mouse sube un poco y aparece ▶ con una animación corta. Clic abre; ▶ reproduce."""
    abrir = Signal(str)
    tocar = Signal(str)
    menu = Signal(str, object)

    def __init__(self, nombre, detalle, pix=None, lado=152):
        super().__init__()
        self.nombre, self.lado, self._lift = nombre, lado, 0.0
        self.setObjectName("card")
        self.setFixedWidth(lado + 24)
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(2)
        self.cov = Cover(nombre, lado, pix)
        lay.addWidget(self.cov)
        t = QLabel(nombre)
        t.setObjectName("ct")
        lay.addWidget(t)
        s = QLabel(detalle)
        s.setObjectName("cs")
        lay.addWidget(s)
        self.play = QPushButton(self.cov)
        self.play.setObjectName("fab")
        self.play.setFixedSize(40, 40)
        poner_icono(self.play, "play", 18, "on")
        self.play.setVisible(False)
        self.play.clicked.connect(lambda: self.tocar.emit(self.nombre))
        self.anim = QPropertyAnimation(self, b"lift", self)
        self.anim.setDuration(160)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.setLift(0.0)

    def getLift(self):
        return self._lift

    def setLift(self, v):
        self._lift = v
        self.cov.move(12, int(12 - 4 * v))
        self.play.setVisible(v > .05)
        self.play.move(self.lado - 48, self.lado - 48 + int(10 * (1 - v)))
        self.setProperty("hot", v > .5)
        self.style().unpolish(self)
        self.style().polish(self)
    lift = Property(float, getLift, setLift)

    def enterEvent(self, e):
        self.anim.stop()
        self.anim.setEndValue(1.0)
        self.anim.start()

    def leaveEvent(self, e):
        self.anim.stop()
        self.anim.setEndValue(0.0)
        self.anim.start()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.abrir.emit(self.nombre)
        elif e.button() == Qt.RightButton:
            self.menu.emit(self.nombre, e.globalPosition().toPoint())


class FilaLista(QFrame):
    """Fila de la barra lateral: portada chica, nombre y cantidad de temas."""
    abrir = Signal(str)

    def __init__(self, nombre, detalle, pix=None):
        super().__init__()
        self.nombre = nombre
        self.setObjectName("lrow")
        self.setCursor(Qt.PointingHandCursor)
        r = QHBoxLayout(self)
        r.setContentsMargins(4, 4, 4, 4)
        self.cov = Cover(nombre, 44, pix)
        r.addWidget(self.cov)
        self._zoom = QVariantAnimation(self)
        self._zoom.setDuration(140)
        self._zoom.valueChanged.connect(self.cov.set_zoom)
        v = QVBoxLayout()
        v.setSpacing(0)
        a = QLabel(nombre)
        a.setObjectName("lt")
        b = QLabel(detalle)
        b.setObjectName("cs")
        v.addWidget(a)
        v.addWidget(b)
        r.addLayout(v)
        r.addStretch()

    def _a_zoom(self, v):
        self._zoom.stop()
        self._zoom.setStartValue(float(self.cov.zoom))
        self._zoom.setEndValue(v)
        self._zoom.start()

    def enterEvent(self, e):
        self._a_zoom(1.15)

    def leaveEvent(self, e):
        self._a_zoom(1.0)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.abrir.emit(self.nombre)


# ---- íconos propios (mezclon/iconos.py) como QIcon
_ICONOS = {}


def icono(nombre, px=18, color="dim"):
    """QIcon dibujado al doble de tamaño para que se vea nítido. color: clave de la paleta."""
    from PySide6.QtGui import QIcon
    from .. import iconos
    from .dlg_base import pil_a_pixmap
    from .estilo import colores
    c = colores()
    k = (nombre, px, c[color], c["acc2"])
    if k not in _ICONOS:
        _ICONOS[k] = QIcon(pil_a_pixmap(iconos.render(nombre, px * 2, c[color], c["acc2"])))
    return _ICONOS[k]


def poner_icono(boton, nombre, px=18, color="dim"):
    from PySide6.QtCore import QSize
    clave = "%s/%s" % (nombre, color)
    if boton.property("icono") != clave:
        boton.setProperty("icono", clave)
        boton.setIcon(icono(nombre, px, color))
        boton.setIconSize(QSize(px, px))
