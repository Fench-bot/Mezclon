"""Piezas comunes de las pestañas de Configuración: páginas con scroll, secciones, opciones, diálogos y avisos desde hilos."""
from PySide6.QtCore import Qt, QObject, Signal, Slot, QTimer, QCoreApplication
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QComboBox, QPushButton, QFrame, QScrollArea,
                               QSpinBox, QSlider, QDialog, QProgressBar, QMessageBox, QFileDialog, QLineEdit)

from ..i18n import tr
from .estilo import colores

ANCHO_MAX = 820


def qss_extra(c=None):
    """Estilo de los controles de formulario (el estilo general de la app no los cubre)."""
    c = c or colores()
    return """
QCheckBox { spacing: 8px; font-weight: 600; background: transparent; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid %(edge)s; border-radius: 3px; background: %(panel)s; }
QCheckBox::indicator:checked { background: %(acc)s; border: 1px solid %(acc)s; }
QCheckBox:disabled { color: %(dim)s; }
QComboBox, QSpinBox { background: %(panel)s; border: 1px solid %(edge)s; border-radius: %(r)spx; padding: 6px 10px; min-height: 20px; }
QComboBox:hover, QSpinBox:hover { border: 1px solid %(acc)s; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: %(panel)s; border: 1px solid %(edge)s; selection-background-color: %(hover)s; selection-color: %(acc)s; outline: 0; }
QPushButton#sec { text-align: center; }
QPushButton#sec:disabled { color: %(dim)s; }
QPushButton#tab { background: transparent; border: none; border-bottom: 2px solid transparent; padding: 8px 14px; font-weight: 600; color: %(dim)s; border-radius: 0; }
QPushButton#tab:hover { color: %(txt)s; }
QPushButton#tab[on="true"] { color: %(acc)s; border-bottom: 2px solid %(acc)s; }
QFrame#seccion { background: %(panel)s; border: 1px solid %(edge)s; border-radius: %(r2)spx; }
QFrame#seccion QLabel { background: transparent; }
QFrame#seccion QCheckBox { background: transparent; }
QSlider::groove:vertical { width: 4px; background: %(edge)s; border-radius: 2px; }
QSlider::handle:vertical { background: %(acc)s; height: 12px; width: 18px; margin: 0 -7px; border-radius: 3px; }
QProgressBar { background: %(edge)s; border: none; border-radius: 3px; height: 8px; text-align: center; color: transparent; }
QProgressBar::chunk { background: %(acc)s; border-radius: 3px; }
QDialog { background: %(bg)s; }
QToolTip { background: %(panel)s; color: %(txt)s; border: 1px solid %(edge)s; }
""" % c


class _Puente(QObject):
    llamar = Signal(object)

    def __init__(self):
        super().__init__()
        app = QCoreApplication.instance()
        if app is not None:
            self.moveToThread(app.thread())         # aunque nazca en otro hilo, atiende en el de la interfaz
        self.llamar.connect(self._correr)           # a un método propio: así Qt sabe en qué hilo ejecutarlo

    @Slot(object)
    def _correr(self, fn):
        fn()


_puente = _Puente()


def en_ui(fn):
    """Ejecuta `fn` en el hilo de la interfaz (se puede llamar desde cualquier hilo)."""
    _puente.llamar.emit(fn)


class ComboSinRueda(QComboBox):
    """La rueda del mouse mueve la página, no cambia el valor sin querer."""
    def wheelEvent(self, e):
        e.ignore()


class SpinSinRueda(QSpinBox):
    def wheelEvent(self, e):
        e.ignore()


class Desc(QLabel):
    """Texto de ayuda en gris, con ajuste de línea."""
    def __init__(self, texto, sangria=False):
        super().__init__(texto)
        self.setObjectName("cs")
        self.setWordWrap(True)
        self.setStyleSheet("font-size: 13px;")
        self.setContentsMargins(26 if sangria else 0, 0, 0, 6)


class Seccion(QFrame):
    """Tarjeta con título y controles apilados."""
    def __init__(self, titulo=None):
        super().__init__()
        self.setObjectName("seccion")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 12, 16, 12)
        self.lay.setSpacing(6)
        if titulo:
            h = QLabel(titulo)
            h.setObjectName("h2")
            self.lay.addWidget(h)

    def texto(self, t, sangria=False):
        w = Desc(t, sangria)
        self.lay.addWidget(w)
        return w

    def etiqueta(self, t, sangria=False):
        w = QLabel(t)
        w.setWordWrap(True)
        if sangria:
            w.setContentsMargins(26, 0, 0, 0)
        self.lay.addWidget(w)
        return w

    def opcion(self, texto, desc, valor, al_cambiar):
        """Casilla con su explicación. `al_cambiar(bool)` se llama al tocarla."""
        cb = QCheckBox(texto)
        cb.setChecked(bool(valor))
        cb.toggled.connect(al_cambiar)
        self.lay.addWidget(cb)
        if desc:
            self.texto(desc, sangria=True)
        return cb

    def combo(self, items, actual, al_cambiar, ancho=None, sangria=False):
        """Desplegable de solo lectura; `al_cambiar(indice)`."""
        c = ComboSinRueda()
        c.addItems(items)
        c.setCurrentIndex(max(0, min(actual, len(items) - 1)))
        c.activated.connect(al_cambiar)
        if ancho:
            c.setMaximumWidth(ancho)
        fila = QHBoxLayout()
        fila.setContentsMargins(26 if sangria else 0, 0, 0, 0)
        fila.addWidget(c)
        fila.addStretch()
        self.lay.addLayout(fila)
        return c

    def boton(self, texto, cb, primario=False):
        b = QPushButton(texto)
        b.setObjectName("prim" if primario else "sec")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False: cb())
        fila = QHBoxLayout()
        fila.addWidget(b)
        fila.addStretch()
        self.lay.addLayout(fila)
        return b

    def espacio(self, n=8):
        self.lay.addSpacing(n)


class PaginaScroll(QScrollArea):
    """Página con barra de desplazamiento; el contenido se apila en `col` y no se estira más de ANCHO_MAX."""
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cuerpo = QWidget()
        ext = QHBoxLayout(cuerpo)
        ext.setContentsMargins(14, 8, 14, 20)
        cont = QWidget()
        cont.setMaximumWidth(ANCHO_MAX)
        self.col = QVBoxLayout(cont)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(12)
        ext.addWidget(cont, 1)
        ext.addStretch(0)
        self.setWidget(cuerpo)

    def seccion(self, titulo=None):
        s = Seccion(titulo)
        self.col.addWidget(s)
        return s

    def cerrar(self):
        self.col.addStretch()


# ---- diálogos
def _dlg(parent, titulo):
    d = QDialog(parent)
    d.setWindowTitle(titulo)
    d.setStyleSheet(qss_extra())
    d.setModal(True)
    return d


def info(parent, titulo, texto):
    m = QMessageBox(QMessageBox.Information, titulo, texto, QMessageBox.Ok, parent)
    m.setStyleSheet(qss_extra())
    m.exec()


def error(parent, titulo, texto):
    m = QMessageBox(QMessageBox.Critical, titulo, texto, QMessageBox.Ok, parent)
    m.setStyleSheet(qss_extra())
    m.exec()


def confirmar(parent, titulo, texto, si=None, no=None):
    m = QMessageBox(QMessageBox.Question, titulo, texto, QMessageBox.Yes | QMessageBox.No, parent)
    m.setStyleSheet(qss_extra())
    if si:
        m.button(QMessageBox.Yes).setText(si)
    if no:
        m.button(QMessageBox.No).setText(no)
    return m.exec() == QMessageBox.Yes


def elegir(parent, titulo, texto, botones):
    """Ventana con un texto y varios botones (el primero es el destacado). Devuelve el número del botón, o None si se cierra."""
    d = _dlg(parent, titulo)
    res = {"v": None}
    lay = QVBoxLayout(d)
    lay.setContentsMargins(26, 18, 26, 18)
    h = QLabel(titulo)
    h.setObjectName("h2")
    lay.addWidget(h)
    t = QLabel(texto)
    t.setWordWrap(True)
    t.setMinimumWidth(420)
    t.setMaximumWidth(460)
    lay.addWidget(t)
    fila = QHBoxLayout()
    fila.addStretch()
    for i, b in enumerate(botones):
        bt = QPushButton(b)
        bt.setObjectName("prim" if i == 0 else "sec")

        def pick(_=False, i=i):
            res["v"] = i
            d.accept()
        bt.clicked.connect(pick)
        fila.addWidget(bt)
    lay.addSpacing(12)
    lay.addLayout(fila)
    d.exec()
    return res["v"]


def carpeta(parent, titulo, inicial=""):
    return QFileDialog.getExistingDirectory(parent, titulo, inicial) or ""


class Progreso(QDialog):
    """Ventana con barra de avance. set/fail/done se pueden llamar desde cualquier hilo."""
    def __init__(self, parent, titulo, nota, fallo=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setStyleSheet(qss_extra())
        self.setModal(True)
        self.fallo = fallo
        self.cerrable = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 20, 30, 20)
        h = QLabel(titulo)
        h.setObjectName("h2")
        lay.addWidget(h)
        n = QLabel(nota)
        n.setObjectName("cs")
        n.setWordWrap(True)
        n.setMinimumWidth(400)
        lay.addWidget(n)
        lay.addSpacing(10)
        self.barra = QProgressBar()
        self.barra.setRange(0, 100)
        self.barra.setTextVisible(False)
        lay.addWidget(self.barra)
        self.info = QLabel(tr("Preparando..."))
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: %s;" % colores()["acc"])
        lay.addWidget(self.info)
        self.cerrar_b = QPushButton(tr("Cerrar"))
        self.cerrar_b.setObjectName("sec")
        self.cerrar_b.clicked.connect(self.accept)
        self.cerrar_b.hide()
        lay.addWidget(self.cerrar_b, 0, Qt.AlignRight)

    def reject(self):
        if self.cerrable:
            super().reject()

    def set(self, f, t):
        def ui():
            self.barra.setValue(int(max(0.0, min(1.0, f)) * 100))
            self.info.setText(tr("%s  ·  %d %%") % (t, round(f * 100)))
        en_ui(ui)

    def fail(self, msg):
        def ui():
            self.info.setText((self.fallo or tr("No se pudo actualizar: %s\nSeguís con la versión actual.")) % msg)
            self.info.setStyleSheet("color: #ff7a7a;")
            self.cerrable = True
            self.cerrar_b.show()
        en_ui(ui)

    def done(self, msg):
        def ui():
            self.barra.setValue(100)
            self.info.setText(msg)
            self.cerrable = True
            self.cerrar_b.show()
        en_ui(ui)
