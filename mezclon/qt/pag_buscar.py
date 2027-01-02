"""Pantalla Buscar: busca en YouTube y agrega los resultados a una lista (siempre pregunta a cuál)."""
import threading

from PySide6.QtCore import QObject, Qt, QSize, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QStackedWidget, QVBoxLayout, QWidget)

from .. import biblioteca, net
from ..i18n import tr
from . import dlg_agregar
from .cfg_base import qss_extra
from .pag_descubrir import PaginaDescubrir


class _Puente(QObject):
    resultados = Signal(int, object)
    portada = Signal(int, str, bytes)


class PaginaBuscar(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v, self.dj = ventana, ventana.dj
        self.token, self.res = 0, {}
        self.puente = _Puente()
        self.puente.resultados.connect(self._mostrar)
        self.puente.portada.connect(self._poner_portada)
        afuera = QVBoxLayout(self)
        afuera.setContentsMargins(0, 0, 0, 0)
        afuera.setSpacing(0)
        barra = QHBoxLayout()
        barra.setContentsMargins(24, 2, 24, 0)
        self.tabs = []
        for i, texto in enumerate((tr("Buscar"), tr("Descubrir"))):
            tb = QPushButton(texto)
            tb.setObjectName("tab")
            tb.setCursor(Qt.PointingHandCursor)
            tb.clicked.connect(lambda _=False, i=i: self.ver(i))
            barra.addWidget(tb)
            self.tabs.append(tb)
        barra.addStretch()
        tiras = QWidget()
        tiras.setLayout(barra)
        tiras.setStyleSheet(qss_extra())
        afuera.addWidget(tiras)
        self.pila = QStackedWidget()
        afuera.addWidget(self.pila, 1)
        buscar = QWidget()
        self.pila.addWidget(buscar)
        self.descubrir = PaginaDescubrir(ventana)
        self.pila.addWidget(self.descubrir)
        lay = QVBoxLayout(buscar)
        lay.setContentsMargins(24, 8, 24, 16)
        t = QLabel(tr("Buscar en YouTube"))
        t.setObjectName("h1")
        lay.addWidget(t)
        fila = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText(tr("Nombre del tema o artista"))
        self.q.setFixedHeight(40)
        self.q.returnPressed.connect(self.buscar)
        self.btn = QPushButton(tr("Buscar").upper())
        self.btn.setObjectName("prim")
        self.btn.clicked.connect(self.buscar)
        self.msg = QLabel("")
        self.msg.setObjectName("dim")
        fila.addWidget(self.q, 1)
        fila.addWidget(self.btn)
        fila.addWidget(self.msg)
        lay.addLayout(fila)
        self.tabla = QTableWidget(0, 5)
        self.tabla.setHorizontalHeaderLabels(["", tr("Título"), tr("Canal"), tr("Duración"), tr("Estado")])
        self.tabla.verticalHeader().hide()
        self.tabla.setIconSize(QSize(96, 54))
        self.tabla.verticalHeader().setDefaultSectionSize(60)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setShowGrid(False)
        h = self.tabla.horizontalHeader()
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for c, w in ((0, 110), (2, 150), (3, 80), (4, 150)):
            self.tabla.setColumnWidth(c, w)
        self.tabla.doubleClicked.connect(lambda _i: self.agregar(True))
        lay.addWidget(self.tabla, 1)
        pie = QHBoxLayout()                                   # anclado abajo: nunca lo tapan los resultados
        a = QPushButton(tr("Agregar a una lista"))
        a.setObjectName("prim")
        a.clicked.connect(lambda: self.agregar(False))
        b = QPushButton(tr("Agregar a una lista y a Sonando"))
        b.setObjectName("sec")
        b.clicked.connect(lambda: self.agregar(True))
        pie.addWidget(a)
        pie.addWidget(b)
        pie.addStretch()
        lay.addLayout(pie)
        self.ver(0)

    def ver(self, i):
        self.pila.setCurrentIndex(i)
        for k, tb in enumerate(self.tabs):
            tb.setProperty("on", "true" if k == i else "false")
            tb.style().unpolish(tb)
            tb.style().polish(tb)
        if i == 1:
            self.descubrir.al_mostrar()
        else:
            self.descubrir.parar()

    def al_mostrar(self):
        if self.pila.currentIndex() == 0:
            self.q.setFocus()
        else:
            self.descubrir.al_mostrar()

    def buscar_texto(self, texto):
        self.ver(0)
        self.q.setText(texto)
        self.buscar()

    def buscar(self):
        texto = self.q.text().strip()
        if not texto:
            return
        if net.offline():
            return self.msg.setText(tr("Sin internet: no se puede buscar."))
        self.token += 1
        mi = self.token
        self.msg.setText(tr("Buscando…"))
        self.btn.setEnabled(False)

        def work():
            try:
                r = biblioteca.search(texto)
            except Exception as ex:
                r = ex
            self.puente.resultados.emit(mi, r)
        threading.Thread(target=work, daemon=True).start()

    def _mostrar(self, mi, res):
        if mi != self.token:
            return
        self.btn.setEnabled(True)
        if isinstance(res, Exception):
            return self.msg.setText(tr("No pude buscar: %s") % str(res).replace("ERROR: ", "")[:70])
        self.res = {r["id"]: r for r in res}
        self.tabla.setRowCount(len(res))
        for i, r in enumerate(res):
            en = tr("✓ En tu biblioteca") if r["id"] in self.dj.bib.items else ""
            for c, val in enumerate(("", r["title"], r["channel"], biblioteca.fmt_dur(r["dur"]), en)):
                it = QTableWidgetItem(val)
                if c == 0:
                    it.setData(Qt.UserRole, r["id"])
                self.tabla.setItem(i, c, it)
        self.msg.setText((tr("%d resultados") % len(res)) if res else tr("Sin resultados"))
        ids = [r["id"] for r in res]

        def thumbs():
            for v in ids:
                if mi != self.token:
                    return
                png = biblioteca.thumb_png(v)
                if png:
                    self.puente.portada.emit(mi, v, png)
        threading.Thread(target=thumbs, daemon=True).start()

    def _poner_portada(self, mi, vid, png):
        if mi != self.token:
            return
        p = QPixmap()
        if not p.loadFromData(png):
            return
        for i in range(self.tabla.rowCount()):
            it = self.tabla.item(i, 0)
            if it is not None and it.data(Qt.UserRole) == vid:
                it.setIcon(QIcon(p))
                break

    def elegidos(self):
        filas = sorted({i.row() for i in self.tabla.selectedIndexes()})
        return [self.tabla.item(r, 0).data(Qt.UserRole) for r in filas]

    def agregar(self, tocar):
        ids = self.elegidos()
        if not ids:
            return self.msg.setText(tr("Elegí uno o más resultados."))
        bib = self.v.pag.get("biblioteca")
        preset = getattr(bib, "actual", None)
        nombre = dlg_agregar.pedir_lista(self.v, self.dj, tr("¿A qué lista van estos %d temas?") % len(ids), preset)
        if not nombre:
            return
        for vid in ids:
            r = self.res[vid]
            self.dj.bib.upsert(vid, r["title"], dur=r["dur"] or None)
        self.dj.listas.append(nombre, ids)
        if tocar:
            self.dj.bib_add(ids)
        self.dj.log(tr("Agregué %d temas a la lista «%s»") % (len(ids), nombre))
        self.msg.setText(tr("%d temas en «%s»") % (len(ids), nombre))
        self.v.refrescar()
