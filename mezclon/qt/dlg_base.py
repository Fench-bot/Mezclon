"""Piezas comunes de los diálogos Qt: diálogo con el estilo de Mezclón, guardado de configuración y QR como imagen."""
from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtGui import QImage, QPainter, QColor, QPixmap
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget

from ..config import load_config, save_config


def guardar_config(**kw):
    """Cambia solo estas claves en config.json (lee, actualiza y guarda: no pisa el resto)."""
    cfg = load_config()
    cfg.update(kw)
    save_config(cfg)


def etiqueta(texto, nombre=None, ancho=None):
    l = QLabel(texto)
    if nombre:
        l.setObjectName(nombre)
    if ancho:
        l.setWordWrap(True)
        l.setMaximumWidth(ancho)
    return l


def boton(texto, primario=False, secundario=True, cb=None):
    """Botón rectangular: el primario usa el color de acento; el resto el estilo «sec» (sin píldoras)."""
    b = QPushButton(texto)
    b.setObjectName("prim" if primario else "sec")
    b.setCursor(Qt.PointingHandCursor)
    if cb:
        b.clicked.connect(lambda _=False: cb())
    return b


class Dialogo(QDialog):
    """Ventana modal-less centrada sobre la ventana principal, con título grande y un layout vertical en `self.cuerpo`."""
    def __init__(self, ventana, titulo, ancho=520, titulo_visible=True, modal=False):
        super().__init__(ventana)
        self.ventana = ventana
        self.setWindowTitle(titulo)
        self.setModal(modal)
        self.setMinimumWidth(ancho)
        self.cuerpo = QVBoxLayout(self)
        self.cuerpo.setContentsMargins(22, 18, 22, 18)
        self.cuerpo.setSpacing(8)
        if titulo_visible:
            self.cuerpo.addWidget(etiqueta(titulo, "h2"))

    def botonera(self, *botones, derecha=True):
        fila = QHBoxLayout()
        if derecha:
            fila.addStretch()
        for b in botones:
            fila.addWidget(b)
        self.cuerpo.addLayout(fila)
        return fila

    def centrar(self):
        self.adjustSize()
        v = self.ventana
        if v is not None:
            g = v.geometry()
            self.move(g.x() + max(0, (g.width() - self.width()) // 2), g.y() + max(0, (g.height() - self.height()) // 3))


def qr_pixmap(matriz, lado=220):
    """Matriz de módulos (guests.qr_matrix) -> QPixmap con zona silenciosa; negro sobre blanco siempre, para que el celular lo lea."""
    n, q = len(matriz), 4
    celda = max(1, lado // (n + 2 * q))
    tam = celda * (n + 2 * q)
    img = QImage(tam, tam, QImage.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#000000"))
    for y, fila in enumerate(matriz):
        for x, v in enumerate(fila):
            if v:
                p.drawRect((x + q) * celda, (y + q) * celda, celda, celda)
    p.end()
    return QPixmap.fromImage(img)


def pil_a_pixmap(im):
    """Imagen PIL -> QPixmap."""
    im = im.convert("RGBA")
    data = im.tobytes("raw", "RGBA")
    q = QImage(data, im.width, im.height, 4 * im.width, QImage.Format_RGBA8888).copy()
    return QPixmap.fromImage(q)


class Puente(QObject):
    """Para pasar resultados de un hilo al hilo de la interfaz: `puente.llamar.emit(funcion)`."""
    llamar = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.llamar.connect(lambda f: f())
