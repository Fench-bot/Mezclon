"""Botonera flotante: efectos y audios propios, en páginas de 9. Queda encima de la ventana; teclas 1 a 9."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QMenu, QPushButton,
                               QSlider, QVBoxLayout)

from .. import efectos
from ..i18n import tr
from .estilo import colores


def _qss():
    c = colores()
    return """
QDialog { background: %(bg)s; }
QPushButton#pad { background: %(panel)s; border: 1px solid %(edge)s; border-bottom: 3px solid %(acc)s; border-radius: %(r)spx; padding: 6px; font-weight: 700; }
QPushButton#pad[propio="true"] { border-bottom: 3px solid %(acc2)s; }
QPushButton#pad:hover { background: %(hover)s; }
QPushButton#pad[sonando="true"] { background: %(hover)s; color: %(acc)s; border: 1px solid %(acc)s; border-bottom: 3px solid %(acc)s; }
QPushButton#pad[vacio="true"] { background: transparent; border: 1px dashed %(edge)s; color: %(dim)s; }
QCheckBox { spacing: 8px; font-weight: 600; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid %(edge)s; border-radius: 3px; background: %(panel)s; }
QCheckBox::indicator:checked { background: %(acc)s; border: 1px solid %(acc)s; }
""" % c


class VentanaBotonera(QDialog):
    def __init__(self, ventana):
        super().__init__(ventana, Qt.Tool)
        self.v, self.dj = ventana, ventana.dj
        self.bot = self.dj.botonera
        self.pagina = 0
        self.setWindowTitle(tr("Botonera"))
        self.setStyleSheet(_qss())
        self.setFixedWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        grilla = QGridLayout()
        grilla.setSpacing(8)
        self.pads = []
        for i in range(efectos.POR_PAGINA):
            b = QPushButton()
            b.setObjectName("pad")
            b.setFixedHeight(68)
            b.setMinimumWidth(1)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.tocar(i))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, i=i: self.menu(i, pos))
            grilla.addWidget(b, i // 3, i % 3)
            self.pads.append(b)
        lay.addLayout(grilla)

        fila = QHBoxLayout()
        self.b_ant = QPushButton("<")
        self.b_sig = QPushButton(">")
        self.l_pag = QLabel("")
        self.l_pag.setObjectName("dim")
        self.l_pag.setAlignment(Qt.AlignCenter)
        for b, d in ((self.b_ant, -1), (self.b_sig, 1)):
            b.setObjectName("sec")
            b.setFocusPolicy(Qt.NoFocus)
            b.setFixedWidth(48)
            b.clicked.connect(lambda _=False, d=d: self.ir_pagina(self.pagina + d))
        fila.addWidget(self.b_ant)
        fila.addWidget(self.l_pag, 1)
        fila.addWidget(self.b_sig)
        lay.addLayout(fila)

        fila = QHBoxLayout()
        l = QLabel(tr("Volumen"))
        l.setObjectName("dim")
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(int(round(self.bot.volumen * 100)))
        self.vol.setFocusPolicy(Qt.NoFocus)
        self.vol.valueChanged.connect(lambda x: setattr(self.bot, "volumen", x / 100.0))
        self.vol.sliderReleased.connect(self.bot.guardar)
        fila.addWidget(l)
        fila.addWidget(self.vol, 1)
        lay.addLayout(fila)
        self.duck = QCheckBox(tr("Bajar la música mientras suena"))
        self.duck.setChecked(self.bot.bajar)
        self.duck.setFocusPolicy(Qt.NoFocus)
        self.duck.toggled.connect(self._bajar)
        lay.addWidget(self.duck)
        self.msg = QLabel("")
        self.msg.setObjectName("dim")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        self._ayuda()

        for seq, fn in [(str(i + 1), lambda i=i: self.tocar(i)) for i in range(9)] + \
                       [("PgUp", lambda: self.ir_pagina(self.pagina - 1)), ("PgDown", lambda: self.ir_pagina(self.pagina + 1))]:
            s = QShortcut(QKeySequence(seq), self)
            s.setContext(Qt.ApplicationShortcut)              # valen también con la ventana principal activa
            s.setAutoRepeat(False)
            s.activated.connect(fn)
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self._marcar)
        self.pintar()

    def showEvent(self, e):
        super().showEvent(e)
        self.reloj.start(120)

    def hideEvent(self, e):
        self.reloj.stop()
        self.bot.guardar()
        super().hideEvent(e)

    def _ayuda(self):
        self.msg.setText(tr("Teclas 1 a 9. Clic derecho en un audio tuyo para cambiarlo."))

    def _bajar(self, on):
        self.bot.bajar = bool(on)
        self.bot.guardar()

    def ir_pagina(self, n):
        self.pagina = max(0, min(n, self.bot.paginas() - 1))
        self.pintar()

    def _en_pad(self, i):
        """(botón, None) si hay uno en ese lugar, (None, True) si es el de agregar, (None, False) si está libre."""
        botones = self.bot.botones()
        k = self.pagina * efectos.POR_PAGINA + i
        if k < len(botones):
            return botones[k], False
        return None, k == len(botones)

    def pintar(self):
        total = self.bot.paginas()
        self.pagina = min(self.pagina, total - 1)
        for i, b in enumerate(self.pads):
            boton, agregar = self._en_pad(i)
            if boton:
                b.setText("%d\n%s" % (i + 1, b.fontMetrics().elidedText(boton[1], Qt.ElideRight, 100).replace("&", "&&")))
                b.setToolTip(boton[1])
            else:
                b.setText(tr("+ Agregar\naudio") if agregar else "")
                b.setToolTip("")
            b.setEnabled(bool(boton or agregar))
            b.setProperty("propio", "true" if boton and boton[2] else "false")
            b.setProperty("vacio", "false" if boton else "true")
        for w in (self.b_ant, self.b_sig, self.l_pag):
            w.setVisible(total > 1)
        self.l_pag.setText(tr("Página %d de %d") % (self.pagina + 1, total))
        self.b_ant.setEnabled(self.pagina > 0)
        self.b_sig.setEnabled(self.pagina < total - 1)
        self._marcar()
        self.adjustSize()

    def _marcar(self):
        sonando = set(self.dj.engine.playing_shots())
        for i, b in enumerate(self.pads):
            boton, _a = self._en_pad(i)
            on = "true" if boton and boton[0] in sonando else "false"
            b.setProperty("sonando", on)
            b.style().unpolish(b)
            b.style().polish(b)

    def tocar(self, i):
        if self.v.fiesta.activo:
            return
        boton, agregar = self._en_pad(i)
        if boton:
            error = self.dj.fx(boton[0])
            if error:
                return self.msg.setText(error)
            self._ayuda()
            self._marcar()
        elif agregar:
            self.agregar()

    def agregar(self):
        filtro = tr("Audio") + " (" + " ".join("*" + e for e in efectos.AUDIO) + ")"
        rutas, _ = QFileDialog.getOpenFileNames(self, tr("Elegí los audios"), "", filtro)
        if rutas:
            self.sumar(rutas)

    def sumar(self, rutas):
        errores = [e for e in (self.bot.agregar(r) for r in rutas) if e]
        # queda a la vista el último que entró
        self.pagina = max(0, len(self.bot.botones()) - 1) // efectos.POR_PAGINA
        self.pintar()
        self.msg.setText(errores[0]) if errores else self._ayuda()

    def menu(self, i, pos):
        boton, _a = self._en_pad(i)
        if not boton or not boton[2]:
            return
        clave, nombre = boton[0], boton[1]
        m = QMenu(self)
        m.addAction(tr("Cambiar nombre")).triggered.connect(lambda _=False: self.renombrar(clave, nombre))
        m.addAction(tr("Quitar de la botonera")).triggered.connect(lambda _=False: (self.bot.quitar(clave), self.pintar()))
        m.exec(self.pads[i].mapToGlobal(pos))

    def renombrar(self, clave, nombre):
        nuevo, ok = QInputDialog.getText(self, tr("Cambiar nombre"), tr("Nombre del botón:"), text=nombre)
        if ok:
            self.bot.renombrar(clave, nuevo)
            self.pintar()


def alternar(ventana):
    """Abre o cierra la botonera."""
    d = getattr(ventana, "botonera", None)
    if d is not None and d.isVisible():
        d.hide()
        return d
    if d is None:
        d = ventana.botonera = VentanaBotonera(ventana)
        g = ventana.geometry()
        d.adjustSize()
        d.move(g.right() - d.width() - 60, g.bottom() - d.sizeHint().height() - 120)
    d.pintar()
    d.show()
    d.raise_()
    return d
