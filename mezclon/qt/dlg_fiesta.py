"""Modo fiesta: bloquea los controles, evita que la compu se suspenda y no deja cerrar la ventana. Se sale manteniendo apretado el botón 3 s."""
import math
import time

from PySide6.QtCore import QObject, QEvent, QTimer
from PySide6.QtWidgets import QAbstractButton, QSlider, QComboBox, QLineEdit

from .. import iconos
from ..i18n import tr
from ..power import keep_awake

SEGUNDOS = 3.0
CLASES = (QAbstractButton, QSlider, QComboBox, QLineEdit)


class ModoFiesta(QObject):
    """Uso: `fiesta = ModoFiesta(ventana)`; `fiesta.vincular(boton)` para que el botón active y (mantenido 3 s) desactive.
    `bloquear(widgets)` suma widgets que se deshabilitan mientras dure (además de todos los de la ventana, que se juntan al activar)."""
    def __init__(self, ventana):
        super().__init__(ventana)
        self.ventana, self.dj = ventana, ventana.dj
        self.activo = False
        self.boton = None
        self._guardados = []
        self._extra = []
        self._t0 = 0.0
        self._tragar = False
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._tic)
        ventana.installEventFilter(self)             # no deja cerrar la ventana mientras dura

    # ---- bloqueo
    def bloquear(self, widgets):
        """Deshabilita estos widgets ahora y los vuelve a habilitar al terminar el modo."""
        for w in widgets:
            if w is None or w is self.boton:
                continue
            if w.isEnabled():
                w.setEnabled(False)
                self._guardados.append(w)

    def activar(self):
        if self.activo:
            return
        self.activo = True
        cfg = self.ventana.pag.get("config")
        if cfg is not None and self.ventana.paginas.currentWidget() is cfg:
            self.ventana.ir("sonando")
        self._guardados = []
        self.bloquear([w for w in self.ventana.findChildren(QAbstractButton) + self.ventana.findChildren(QSlider)
                       + self.ventana.findChildren(QComboBox) + self.ventana.findChildren(QLineEdit)] + list(self._extra))
        son = self.ventana.pag.get("sonando")
        if hasattr(son, "tabla"):
            self.bloquear([son.tabla])
            son.bloqueado = True
        self._texto(iconos.strip(tr("🔓 Mantené 3 s")))
        ok = keep_awake(True)
        self.dj.log(tr("Modo fiesta activo: controles bloqueados") + (tr(" y equipo sin suspender") if ok else ""))

    def desactivar(self):
        if not self.activo:
            return
        self.activo = False
        for w in self._guardados:
            try:
                w.setEnabled(True)
            except RuntimeError:
                pass
        self._guardados = []
        son = self.ventana.pag.get("sonando")
        if son is not None:
            son.bloqueado = False
        self._timer.stop()
        self._t0 = 0.0
        self._texto(iconos.strip(tr("🔒 Modo fiesta")))
        keep_awake(False)
        self.dj.log(tr("Modo fiesta terminado"))

    def permitir_cierre(self):
        return not self.activo

    # ---- botón: clic activa; en modo fiesta hay que mantenerlo 3 segundos
    def vincular(self, boton):
        self.boton = boton
        boton.installEventFilter(self)
        boton.clicked.connect(self._clic)
        self._texto(iconos.strip(tr("🔒 Modo fiesta")))

    def _texto(self, t):
        if self.boton is not None:
            self.boton.setText(t)

    def _clic(self):
        if self._tragar:                          # al soltar el botón después de desbloquear no se vuelve a bloquear
            self._tragar = False
            return
        if not self.activo:
            self.activar()

    def _tic(self):
        if not self.activo or self._t0 <= 0:
            self._timer.stop()
            return
        resto = SEGUNDOS - (time.time() - self._t0)
        if resto <= 0:
            self._timer.stop()
            self._t0 = 0.0
            self._tragar = True
            self.desactivar()
            QTimer.singleShot(400, lambda: setattr(self, "_tragar", False))
            return
        self._texto(iconos.strip(tr("🔓 Seguí… %d")) % math.ceil(resto))

    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj is self.boton and self.activo:
            if t == QEvent.MouseButtonPress:
                self._t0 = time.time()
                self._timer.start()
                self._tic()
                return True                        # el botón está deshabilitado para el resto; este lo manejamos nosotros
            if t == QEvent.MouseButtonRelease:
                self._t0 = 0.0
                self._timer.stop()
                self._texto(iconos.strip(tr("🔓 Mantené 3 s")))
                return True
        if obj is self.ventana and t == QEvent.Close and self.activo:
            ev.ignore()
            self.ventana.aviso(tr("Modo fiesta: mantené apretado el botón 3 segundos para salir"))
            return True
        return False
