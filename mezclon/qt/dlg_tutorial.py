"""Tutorial corto: oscurece la ventana, recuadra lo que se está explicando y pone un cartel al lado. Se repite desde «Acerca de»."""
from PySide6.QtCore import Qt, QRect, QPoint, QEvent
from PySide6.QtGui import QPainter, QColor, QPen, QPainterPath
from PySide6.QtWidgets import QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel

from ..i18n import tr
from .dlg_base import boton
from .estilo import colores


def pasos(v):
    """(widgets a recuadrar, pantalla a la que ir, título, texto)."""
    return [
        ([], "inicio", tr("¡Bienvenido a Mezclón!"), tr("Es un DJ que mezcla tus canciones solo. Ya viene listo para usar.")),
        ([v.b_agregar], "inicio", tr("1. Sumá música"), tr("Links de YouTube, archivos o carpetas. Siempre te pregunta a qué lista van. También podés arrastrarlos a la ventana.")),
        ([v.navs["buscar"], v.navs["biblioteca"]], "inicio", tr("2. Tus listas"), tr("En Buscar encontrás temas por nombre. En Biblioteca están tus listas: doble clic en un tema y el DJ sigue desde ahí.")),
        ([v.b_play, v.djsw], "sonando", tr("3. ¡A mezclar!"), tr("Apretá play. Con «Modo DJ» prendido mezcla los temas; apagado, suenan uno detrás del otro.")),
        ([v.navs["invitados"]], "sonando", tr("4. Invitados"), tr("Tus invitados escanean un QR y piden temas desde su celular.")),
        ([v.navs["config"]], "inicio", tr("¡Listo!"), tr("No hace falta configurar nada. Para repetir este recorrido: Configuración → Avanzado → Acerca de → Ver tutorial.")),
    ]


class Recorrido(QWidget):
    def __init__(self, ventana, al_terminar=None):
        super().__init__(ventana)
        self.ventana, self.al_terminar = ventana, al_terminar
        self.lista = pasos(ventana)
        self.i, self.hueco = -1, QRect()
        self.cartel = QFrame(self)
        self.cartel.setObjectName("tour")
        c = colores()
        self.cartel.setStyleSheet("#tour { background: %s; border: 1px solid %s; border-radius: 8px; } #tour QLabel { background: transparent; }" % (c["panel"], c["acc"]))
        self.cartel.setFixedWidth(360)
        lay = QVBoxLayout(self.cartel)
        self.titulo = QLabel()
        self.titulo.setObjectName("h2")
        self.texto = QLabel()
        self.texto.setWordWrap(True)
        self.cuenta = QLabel()
        self.cuenta.setObjectName("cs")
        lay.addWidget(self.titulo)
        lay.addWidget(self.texto)
        fila = QHBoxLayout()
        fila.addWidget(self.cuenta)
        fila.addStretch()
        self.b_saltar = boton(tr("Saltar tutorial"), cb=self.terminar)
        self.b_sig = boton(tr("Siguiente"), True, cb=self.siguiente)
        fila.addWidget(self.b_saltar)
        fila.addWidget(self.b_sig)
        lay.addLayout(fila)
        ventana.installEventFilter(self)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setGeometry(ventana.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.siguiente()

    def siguiente(self):
        self.i += 1
        if self.i >= len(self.lista):
            return self.terminar()
        _w, pagina, titulo, texto = self.lista[self.i]
        self.ventana.ir(pagina)
        self.titulo.setText(titulo)
        self.texto.setText(texto)
        self.cuenta.setText("%d %s %d" % (self.i + 1, tr("de"), len(self.lista)))
        ultimo = self.i == len(self.lista) - 1
        self.b_sig.setText(tr("Terminar") if ultimo else tr("Siguiente"))
        self.b_saltar.setVisible(not ultimo)
        self.raise_()
        self.ubicar()

    def terminar(self):
        self.ventana.removeEventFilter(self)
        self.hide()
        self.deleteLater()
        self.ventana.tour = None
        self.ventana.ir("inicio")
        if self.al_terminar:
            self.al_terminar()

    def ubicar(self):
        r = QRect()
        for w in self.lista[self.i][0]:
            if w.isVisible():
                r = r.united(QRect(w.mapTo(self.ventana, QPoint(0, 0)), w.size()))
        self.hueco = r.adjusted(-6, -6, 6, 6) if not r.isNull() else r
        self.cartel.adjustSize()
        cw, ch = self.cartel.width(), self.cartel.height()
        if self.hueco.isNull():
            x, y = (self.width() - cw) // 2, (self.height() - ch) // 2
        else:
            h = self.hueco
            x = h.right() + 14 if h.right() + 14 + cw < self.width() else max(10, min(h.left(), self.width() - cw - 10))
            if h.right() + 14 + cw < self.width():
                y = h.top()
            else:
                y = h.bottom() + 12 if h.bottom() + 12 + ch < self.height() else h.top() - ch - 12
            y = max(10, min(y, self.height() - ch - 10))
        self.cartel.move(x, y)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fondo = QPainterPath()
        fondo.addRect(self.rect())
        if not self.hueco.isNull():
            agujero = QPainterPath()
            agujero.addRoundedRect(self.hueco, 8, 8)
            fondo = fondo.subtracted(agujero)
        p.fillPath(fondo, QColor(0, 0, 0, 165))
        if not self.hueco.isNull():
            p.setPen(QPen(QColor(colores()["acc"]), 2))
            p.drawRoundedRect(self.hueco, 8, 8)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.terminar()
        elif e.key() in (Qt.Key_Return, Qt.Key_Right, Qt.Key_Space):
            self.siguiente()

    def eventFilter(self, obj, ev):
        if obj is self.ventana and ev.type() == QEvent.Resize:
            self.setGeometry(self.ventana.rect())
            self.ubicar()
        return False
