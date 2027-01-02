"""Buscar > Descubrir: sugerencias a partir de lo que más escuchás. Nada se agrega sin que lo elijas."""
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import biblioteca, descubrir, media, net, salida
from ..constants import SR
from ..i18n import tr
from . import dlg_agregar
from .dlg_base import Puente
from .estilo import colores

PRUEBA_SEG = 30


def muestra(ruta):
    """30 segundos desde un tercio del tema (la intro suele decir poco)."""
    a = media.decode(ruta, SR, 2)
    i = max(0, min(len(a) // 3, len(a) - PRUEBA_SEG * SR))
    return a[i:i + PRUEBA_SEG * SR] * 0.8


class Fila(QFrame):
    def __init__(self, pag, r):
        super().__init__()
        self.r = r
        self.setObjectName("sug")
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(12)
        self.portada = QLabel()
        self.portada.setFixedSize(92, 52)
        self.portada.setStyleSheet("background: %s; border-radius: 4px;" % colores()["panel"])
        h.addWidget(self.portada)
        col = QVBoxLayout()
        col.setSpacing(2)
        for texto, nombre in ((r["title"], "lt"), ("%s · %s" % (r["channel"], biblioteca.fmt_dur(r["dur"])), "cs")):
            l = QLabel(texto)
            l.setTextFormat(Qt.PlainText)
            l.setObjectName(nombre)
            l.setMinimumWidth(1)
            l.setToolTip(texto)
            col.addWidget(l)
        h.addLayout(col, 3)
        self.por = QLabel((tr("Porque escuchás mucho «%s»") if r["mucho"] else tr("Parecido a «%s»")) % r["semilla"])
        self.por.setTextFormat(Qt.PlainText)
        self.por.setObjectName("cs")
        self.por.setWordWrap(True)
        self.por.setMinimumWidth(1)
        h.addWidget(self.por, 2)
        self.b_oir = QPushButton(tr("Escuchar"))
        self.b_oir.setObjectName("sec")
        self.b_oir.clicked.connect(lambda _=False: pag.escuchar(self))
        self.b_add = QPushButton(tr("Agregar a lista"))
        self.b_add.setObjectName("prim")
        self.b_add.clicked.connect(lambda _=False: pag.agregar(self))
        self.b_no = QPushButton(tr("No me interesa"))
        self.b_no.setObjectName("chip")
        self.b_no.clicked.connect(lambda _=False: pag.descartar(self))
        for b in (self.b_oir, self.b_add, self.b_no):
            b.setCursor(Qt.PointingHandCursor)
            h.addWidget(b)


class _Portadas(QObject):
    llego = Signal(int, str, bytes)


class PaginaDescubrir(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v, self.dj = ventana, ventana.dj
        self.filas, self.vistos = {}, set()
        self.token, self.cargando, self.cargado = 0, False, False
        self.sonando = None              # id del que se está escuchando o preparando
        self.player = salida.Player()
        self.puente = Puente(self)
        self.portadas = _Portadas(self)
        self.portadas.llego.connect(self._poner_portada)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 8, 24, 16)
        cab = QHBoxLayout()
        col = QVBoxLayout()
        t = QLabel(tr("Para vos"))
        t.setObjectName("h1")
        s = QLabel(tr("Temas que no tenés, a partir de lo que más escuchás"))
        s.setObjectName("dim")
        s.setWordWrap(True)
        col.addWidget(t)
        col.addWidget(s)
        cab.addLayout(col, 1)
        self.b_otras = QPushButton(tr("Otras sugerencias"))
        self.b_otras.setObjectName("sec")
        self.b_otras.clicked.connect(lambda _=False: self.cargar())
        cab.addWidget(self.b_otras, 0, Qt.AlignBottom)
        lay.addLayout(cab)
        self.msg = QLabel("")
        self.msg.setObjectName("dim")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        w = QWidget()
        self.caja = QVBoxLayout(w)
        self.caja.setContentsMargins(0, 0, 0, 0)
        self.caja.setSpacing(0)
        self.caja.addStretch()
        area.setWidget(w)
        w.setStyleSheet("QFrame#sug { border-bottom: 1px solid %s; }" % colores()["edge"])
        lay.addWidget(area, 1)

    def al_mostrar(self):
        if not self.cargado and not self.cargando:
            self.cargar()

    def cargar(self):
        if self.cargando:
            return
        if net.offline():
            return self.msg.setText(tr("Sin internet: no se pueden buscar sugerencias."))
        self.parar()
        self.cargando = True
        self.token += 1
        mi = self.token
        self.b_otras.setEnabled(False)
        self.msg.setText(tr("Buscando sugerencias…"))
        vistos = set(self.vistos)

        def work():
            try:
                res = descubrir.sugerir(self.dj.bib, self.dj.gusto, vistos)
            except Exception as ex:
                res = ex
            self.puente.llamar.emit(lambda: self.mostrar(mi, res))
        threading.Thread(target=work, daemon=True).start()

    def mostrar(self, mi, res):
        if mi != self.token:
            return
        self.cargando = False
        self.b_otras.setEnabled(True)
        if isinstance(res, Exception):
            return self.msg.setText(tr("No pude buscar: %s") % str(res).replace("ERROR: ", "")[:90])
        if not res:
            if not self.dj.bib.items:
                return self.msg.setText(tr("Cuando escuches algunos temas de YouTube, acá aparecen sugerencias."))
            return self.msg.setText(tr("No encontré temas nuevos esta vez. Probá «Otras sugerencias»."))
        self.cargado = True
        for f in list(self.filas.values()):
            self._sacar(f)
        self.msg.setText("")
        for r in res:
            f = Fila(self, r)
            f.por.setVisible(self.width() >= 800 or self.width() == 0)
            self.filas[r["id"]] = f
            self.vistos.add(r["id"])
            self.caja.insertWidget(self.caja.count() - 1, f)
        ids = [r["id"] for r in res]

        def thumbs():
            for v in ids:
                if mi != self.token:
                    return
                png = biblioteca.thumb_png(v, (92, 52))
                if png:
                    self.portadas.llego.emit(mi, v, png)
        threading.Thread(target=thumbs, daemon=True).start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        for f in self.filas.values():
            f.por.setVisible(self.width() >= 800)

    def _poner_portada(self, mi, vid, png):
        p = QPixmap()
        f = self.filas.get(vid)
        if mi == self.token and f is not None and p.loadFromData(png):
            f.portada.setPixmap(p)

    def _sacar(self, f):
        self.filas.pop(f.r["id"], None)
        self.caja.removeWidget(f)
        f.hide()
        f.deleteLater()

    # ---- acciones
    def parar(self):
        f = self.filas.get(self.sonando)
        if f is not None:
            f.b_oir.setText(tr("Escuchar"))
        self.sonando = None
        self.player.stop()

    def escuchar(self, f):
        vid = f.r["id"]
        if self.sonando == vid:
            return self.parar()
        self.parar()
        if self.dj.playing and not self.dj.preview_dev:
            return self.msg.setText(tr("Para escuchar sin cortar la música, elegí unos auriculares en Configuración."))
        self.sonando = vid
        f.b_oir.setText(tr("Parar"))
        self.msg.setText(tr("Bajando la muestra…"))

        def work():
            try:
                res = muestra(media.download_youtube(biblioteca.url_for(vid))[0])
            except Exception as ex:
                res = ex
            self.puente.llamar.emit(lambda: self._sonar(vid, res))
        threading.Thread(target=work, daemon=True).start()

    def _sonar(self, vid, res):
        if self.sonando != vid:
            return                                   # se canceló mientras bajaba
        if isinstance(res, Exception):
            self.parar()
            return self.msg.setText(tr("No se pudo escuchar: %s") % str(res).replace("ERROR: ", "")[:90])

        def fin():
            try:
                self.puente.llamar.emit(lambda: self.sonando == vid and not self.player.playing and self.parar())
            except RuntimeError:
                pass
        error = self.player.play(res, self.dj.preview_dev, fin, allow_default=not self.dj.playing)
        self.msg.setText(error or "")
        if error:
            self.parar()

    def agregar(self, f):
        r = f.r
        bib = self.v.pag.get("biblioteca")
        nombre = dlg_agregar.pedir_lista(self.v, self.dj, tr("¿A qué lista van estos %d temas?") % 1, getattr(bib, "actual", None))
        if not nombre:
            return
        if self.sonando == r["id"]:
            self.parar()
        self.dj.bib.upsert(r["id"], r["title"], dur=r["dur"] or None)
        self.dj.listas.append(nombre, [r["id"]])
        self.dj.log(tr("Agregué %d temas a la lista «%s»") % (1, nombre))
        self._sacar(f)
        self.msg.setText(tr("%d temas en «%s»") % (1, nombre))
        self.v.refrescar()

    def descartar(self, f):
        if self.sonando == f.r["id"]:
            self.parar()
        descubrir.descartar(f.r["id"])
        self._sacar(f)
