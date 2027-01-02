"""Pantalla Biblioteca: solo listas. Nombres a la izquierda; a la derecha portada, botones de reproducir y los temas de la lista."""
import hashlib
import os

from PySide6.QtCore import Qt, QSize, QPoint
from PySide6.QtGui import QAction, QCursor, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .. import compartir
from ..constants import DATA_DIR
from .. import iconos
from ..i18n import tr
from . import dlg_agregar
from .widgets import Cover, poner_icono


class EditarLista(QDialog):
    """Nombre, descripción y portada (de un tema o una imagen propia)."""
    def __init__(self, parent, dj, nombre):
        super().__init__(parent)
        self.dj, self.nombre, self.nuevo = dj, nombre, None
        inf = dj.listas.info(nombre)
        self.vids = dj.listas.get(nombre)
        self.cover = inf.get("cover") or ""
        self.setWindowTitle(tr("Editar detalles"))
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("Nombre")))
        self.e_nom = QLineEdit(nombre)
        self.e_nom.setFixedHeight(36)
        lay.addWidget(self.e_nom)
        lay.addWidget(QLabel(tr("Descripción")))
        self.e_desc = QLineEdit(inf.get("desc") or "")
        self.e_desc.setFixedHeight(36)
        lay.addWidget(self.e_desc)
        lay.addWidget(QLabel(tr("Portada")))
        self.combo = QComboBox()
        self.combo.addItem(tr("Automática (primer tema)"))
        for v in self.vids:
            self.combo.addItem(((dj.bib.items.get(v) or {}).get("title") or v)[:50], v)
        if self.cover in self.vids:
            self.combo.setCurrentIndex(self.vids.index(self.cover) + 1)
        self.combo.activated.connect(self._elegir_tema)
        lay.addWidget(self.combo)
        self.say = QLabel(tr("Imagen propia elegida") if os.path.isfile(self.cover) else "")
        self.say.setObjectName("dim")
        lay.addWidget(self.say)
        b = QPushButton(tr("Elegir imagen…"))
        b.setObjectName("sec")
        b.clicked.connect(self.imagen)
        lay.addWidget(b, 0, Qt.AlignLeft)
        self.aviso = QLabel("")
        lay.addWidget(self.aviso)
        fila = QHBoxLayout()
        fila.addStretch()
        c = QPushButton(tr("Cancelar"))
        c.setObjectName("sec")
        c.clicked.connect(self.reject)
        g = QPushButton(tr("Guardar"))
        g.setObjectName("prim")
        g.clicked.connect(self.guardar)
        fila.addWidget(c)
        fila.addWidget(g)
        lay.addLayout(fila)

    def _elegir_tema(self, i):
        self.cover = self.combo.itemData(i) or "" if i > 0 else ""
        self.say.setText("")

    def imagen(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, tr("Elegí una imagen"), "", tr("Imágenes") + " (*.png *.jpg *.jpeg *.gif *.bmp *.webp)")
        if not path:
            return
        try:
            from PIL import Image
            im = Image.open(path).convert("RGB")
            im.thumbnail((400, 400))
            carpeta = os.path.join(DATA_DIR, "portadas")
            os.makedirs(carpeta, exist_ok=True)
            dest = os.path.join(carpeta, hashlib.sha1((self.nombre + path).encode("utf8", "ignore")).hexdigest()[:12] + ".png")
            im.save(dest, "PNG")
        except Exception:
            return self.aviso.setText(tr("No pude abrir esa imagen."))
        self.cover = dest
        self.say.setText(tr("Imagen propia elegida"))
        self.combo.setCurrentIndex(0)

    def guardar(self):
        nom = self.e_nom.text().strip()
        nuevo = self.dj.listas.rename(self.nombre, nom) if nom else self.nombre
        if nuevo is None:
            return self.aviso.setText(tr("Ya hay una lista con ese nombre."))
        self.dj.listas.set_meta(nuevo, desc=self.e_desc.text().strip(), cover=self.cover)
        self.nuevo = nuevo
        self.accept()


class PaginaBiblioteca(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v, self.dj = ventana, ventana.dj
        self.actual = None
        self.claves = []
        self._vids = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 8, 24, 16)
        t = QLabel(tr("Biblioteca"))
        t.setObjectName("h1")
        lay.addWidget(t)
        cuerpo = QHBoxLayout()
        lay.addLayout(cuerpo, 1)
        # --- columna de nombres
        izq = QVBoxLayout()
        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText(tr("Filtrar listas"))
        self.filtro.setFixedHeight(34)
        self.filtro.textChanged.connect(lambda _t: self.llenar())
        self.orden = QComboBox()
        for txt, k in ((tr("Reciente"), "rec"), (tr("A–Z"), "az"), (tr("Más temas"), "n")):
            self.orden.addItem(txt, k)
        self.orden.currentIndexChanged.connect(lambda _i: self.llenar())
        self.nombres = QListWidget()
        self.nombres.setFixedWidth(240)
        self.nombres.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nombres.setTextElideMode(Qt.ElideRight)
        self.nombres.currentRowChanged.connect(self._cambio_fila)
        self.nombres.setContextMenuPolicy(Qt.CustomContextMenu)
        self.nombres.customContextMenuRequested.connect(self._menu_nombres)
        nueva = QPushButton(iconos.strip(tr("＋ Nueva lista")))
        nueva.setObjectName("sec")
        nueva.clicked.connect(self.nueva_lista)
        comp = QPushButton(tr("Lista compartida"))
        comp.setObjectName("sec")
        comp.clicked.connect(lambda: dlg_agregar.importar_compartida(self.v))
        for w in (self.filtro, self.orden, self.nombres, nueva, comp):
            izq.addWidget(w)
        cuerpo.addLayout(izq)
        # --- detalle de la lista
        der = QVBoxLayout()
        cab = QHBoxLayout()
        self.cab_cov = QVBoxLayout()
        cab.addLayout(self.cab_cov)
        tx = QVBoxLayout()
        self.l_nom = QLabel(tr("Elegí una lista"))
        self.l_nom.setObjectName("h2")
        self.l_desc = QLabel("")
        self.l_desc.setObjectName("dim")
        self.l_desc.setWordWrap(True)
        tx.addWidget(self.l_nom)
        tx.addWidget(self.l_desc)
        bf = QHBoxLayout()
        self.b_play = QPushButton(" " + tr("Reproducir"))
        self.b_play.setObjectName("prim")
        poner_icono(self.b_play, "play", 16, "on")
        self.b_play.clicked.connect(lambda: self.reproducir(self._seleccionado()))
        self.b_rand = QPushButton(tr("Aleatorio IA"))
        self.b_rand.setObjectName("sec")
        self.b_rand.clicked.connect(lambda: self.reproducir(None))
        bf.addWidget(self.b_play)
        bf.addWidget(self.b_rand)
        bf.addStretch()
        tx.addLayout(bf)
        cab.addLayout(tx, 1)
        der.addLayout(cab)
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels(["", tr("Título"), "BPM", tr("Tono")])
        self.tabla.verticalHeader().hide()
        self.tabla.verticalHeader().setDefaultSectionSize(58)
        self.tabla.setIconSize(QSize(96, 54))
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for c, w in ((0, 110), (2, 70), (3, 70)):
            self.tabla.setColumnWidth(c, w)
        self.tabla.cellDoubleClicked.connect(self._doble)
        self.tabla.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabla.customContextMenuRequested.connect(self._menu_temas)
        der.addWidget(self.tabla, 1)
        pie = QHBoxLayout()                                    # botones anclados abajo
        for txt, fn, prim in ((tr("Guardar Sonando como…"), self.guardar_sonando, True), (tr("Cargar a Sonando"), self.cargar, False),
                              (tr("Editar detalles"), self.editar, False)):
            b = QPushButton(txt)
            b.setObjectName("prim" if prim else "sec")
            b.clicked.connect(lambda _=False, fn=fn: fn())
            pie.addWidget(b)
            if prim:
                self.b_guardar = b
        self.b_mas = QPushButton(tr("Más"))
        self.b_mas.setObjectName("sec")
        poner_icono(self.b_mas, "menu", 16, "txt")
        self.menu_mas = QMenu(self)
        for txt, fn in ((tr("Sacar tema"), self.sacar_temas), (tr("Fijar / soltar"), self.fijar), (tr("Borrar lista"), self.borrar)):
            self.menu_mas.addAction(txt).triggered.connect(lambda _=False, fn=fn: fn())
        # en una ventana angosta «Guardar Sonando como…» pasa al menú «Más» (entero no entra)
        self.a_guardar = self.menu_mas.addAction(tr("Guardar Sonando como…"))
        self.a_guardar.triggered.connect(lambda _=False: self.guardar_sonando())
        self.a_guardar.setVisible(False)
        self.b_mas.clicked.connect(lambda _=False: self.menu_mas.exec(self.b_mas.mapToGlobal(QPoint(0, self.b_mas.height()))))
        pie.addWidget(self.b_mas)
        pie.addStretch()
        der.addLayout(pie)
        cuerpo.addLayout(der, 1)
        ventana.portadas.llego.connect(lambda _v: self.mostrar())
        self.llenar()

    # ---- helpers
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        angosta = self.width() < 900
        self.b_guardar.setVisible(not angosta)
        self.a_guardar.setVisible(angosta)

    def al_mostrar(self):
        self.llenar()

    def _seleccionado(self):
        filas = sorted({i.row() for i in self.tabla.selectedIndexes()})
        return self._vids[filas[0]] if filas else None

    def _pix(self, vid):
        return self.v.portadas.get(vid) if vid else None

    def _pix_lista(self, n):
        c = self.dj.listas.info(n).get("cover") or ""
        if c and os.path.isfile(c):
            p = QPixmap(c)
            return None, p
        vids = self.dj.listas.get(n)
        v = c if (c and c in vids) else (vids[0] if vids else None)
        return v, self._pix(v)

    def llenar(self):
        dj = self.dj
        nombres = dj.listas.names()
        q = self.filtro.text().strip().lower()
        if q:
            nombres = [n for n in nombres if q in n.lower()]
        k = self.orden.currentData()
        if k == "rec":
            nombres.sort(key=lambda n: (not dj.listas.info(n).get("pin"), -dj.listas.recent(n)))
        elif k == "n":
            nombres.sort(key=lambda n: (not dj.listas.info(n).get("pin"), -len(dj.listas.get(n))))
        self.claves = nombres
        self.nombres.blockSignals(True)
        self.nombres.clear()
        pedir = []
        for n in nombres:
            v, pix = self._pix_lista(n)
            if v:
                pedir.append(v)
            it = QListWidgetItem(("▪ " if dj.listas.info(n).get("pin") else "") + n + "\n" + tr("Lista · %d temas") % len(dj.listas.get(n)))
            it.setIcon(QIcon(Cover(n, 44, pix).grab()))       # la imagen de la lista o, si no hay, su degradado
            self.nombres.addItem(it)
        self.nombres.setIconSize(QSize(44, 44))
        if self.actual not in nombres:
            self.actual = nombres[0] if nombres else None
        if self.actual in nombres:
            self.nombres.setCurrentRow(nombres.index(self.actual))
        self.nombres.blockSignals(False)
        self.v.portadas.pedir(pedir)
        self.mostrar()

    def mostrar_lista(self, nombre):
        self.filtro.blockSignals(True)
        self.filtro.setText("")
        self.filtro.blockSignals(False)
        self.actual = nombre
        self.llenar()

    def _cambio_fila(self, i):
        if 0 <= i < len(self.claves):
            self.actual = self.claves[i]
            self.mostrar()

    def mostrar(self):
        n = self.actual
        inf = self.dj.listas.info(n) if n else {}
        self.l_nom.setText(n or tr("Elegí una lista"))
        self.l_desc.setText((inf.get("desc") or "") if n else "")
        while self.cab_cov.count():
            w = self.cab_cov.takeAt(0).widget()
            if w:
                w.hide()                      # deleteLater tarda una vuelta: que no quede pintada encima del título
                w.deleteLater()
        if n:
            _v, pix = self._pix_lista(n)
            self.cab_cov.addWidget(Cover(n, 96, pix))
        vids = self.dj.listas.get(n) if n else []
        self._vids = vids
        sel = self._seleccionado_filas()
        self.tabla.setRowCount(len(vids))
        for i, v in enumerate(vids):
            it = self.dj.bib.items.get(v) or {"title": v}
            for c, val in enumerate(("", it.get("title") or v, str(int(round(it["bpm"]))) if it.get("bpm") else "–", it.get("key") or "–")):
                cel = QTableWidgetItem(val)
                if c in (2, 3):
                    cel.setTextAlignment(Qt.AlignCenter)
                if c == 0 and self._pix(v) is not None:
                    cel.setIcon(QIcon(self._pix(v)))
                self.tabla.setItem(i, c, cel)
        self.v.portadas.pedir(vids)
        for r in sel:
            if r < len(vids):
                self.tabla.selectRow(r)

    def _seleccionado_filas(self):
        return sorted({i.row() for i in self.tabla.selectedIndexes()})

    # ---- acciones
    def reproducir(self, vid):
        n = self.actual
        vids = self.dj.listas.get(n) if n else []
        if not vids:
            return self.v.aviso(tr("Elegí una lista con temas."))
        if self.dj.play_list_from(vids, vid):
            self.dj.listas.touch(n)
            self.dj.log(tr("Reproduciendo «%s»: la IA elige los próximos temas de esta lista") % n)
            self.v.ir("sonando")

    def _doble(self, fila, _col):
        if 0 <= fila < len(self._vids):
            self.reproducir(self._vids[fila])

    def nueva_lista(self):
        from PySide6.QtWidgets import QInputDialog
        nom, ok = QInputDialog.getText(self, tr("Listas"), tr("Nombre de la lista:"))
        if ok and nom:
            n = self.dj.listas.put(nom, [])
            if n:
                self.mostrar_lista(n)
                self.v.refrescar()

    def guardar_sonando(self):
        from PySide6.QtWidgets import QInputDialog
        vids = self.dj.queue_vids()
        if not vids:
            return self.v.aviso(tr("La lista de Sonando no tiene temas de YouTube para guardar."))
        nom, ok = QInputDialog.getText(self, tr("Listas"), tr("Nombre de la lista:"), text=self.actual or "")
        if ok and nom and self.dj.listas.put(nom, vids):
            self.mostrar_lista(" ".join(nom.split())[:60])
            self.v.refrescar()

    def cargar(self):
        n = self.actual
        vids = self.dj.listas.get(n) if n else []
        if not vids:
            return self.v.aviso(tr("Elegí una lista con temas."))
        k = self.dj.bib_add(vids)
        self.dj.listas.touch(n)
        self.dj.log(tr("Biblioteca: agregué %d temas a la lista") % k)
        self.v.aviso(tr("Biblioteca: agregué %d temas a la lista") % k)

    def sacar_temas(self):
        ids = [self._vids[r] for r in self._seleccionado_filas() if r < len(self._vids)]
        if ids and self.actual:
            self.dj.listas.drop_track(self.actual, ids)
            self.mostrar()
            self.v.refrescar()

    def editar(self, nombre=None):
        n = nombre or self.actual
        if not n or n not in self.dj.listas.items:
            return self.v.aviso(tr("Elegí una lista con temas."))
        d = EditarLista(self.v, self.dj, n)
        if d.exec() == QDialog.Accepted:
            self.mostrar_lista(d.nuevo)
            self.v.refrescar()

    def fijar(self, nombre=None):
        n = nombre or self.actual
        if n:
            self.dj.listas.set_meta(n, pin=not self.dj.listas.info(n).get("pin"))
            self.mostrar_lista(n)
            self.v.refrescar()

    def duplicar(self, nombre):
        n = self.dj.listas.duplicate(nombre)
        if n:
            self.mostrar_lista(n)
            self.v.refrescar()

    def borrar(self, nombre=None):
        n = nombre or self.actual
        if not n:
            return
        r = QMessageBox.question(self, tr("Listas"), tr("¿Borrar la lista «%s»? Los temas siguen en tu biblioteca.") % n)
        if r == QMessageBox.Yes:
            self.dj.listas.delete(n)
            if self.actual == n:
                self.actual = None
            self.llenar()
            self.v.refrescar()

    def compartir(self, nombre):
        vids = self.dj.listas.get(nombre)
        if not vids:
            return self.v.aviso(tr("Elegí una lista con temas."))
        temas = [(v, (self.dj.bib.items.get(v) or {}).get("title") or v) for v in vids]
        cov = self.dj.listas.info(nombre).get("cover") or ""
        code = compartir.codificar(nombre, self.dj.listas.info(nombre).get("desc") or "", temas, cov if os.path.isfile(cov) else "")
        QApplication.clipboard().setText(code)
        self.v.aviso(tr("Copié el código de «%s» (%d temas). Mandalo por WhatsApp: tu amigo lo pega en ＋ Agregar música > Lista compartida.") % (nombre, len(temas)), 9000)

    # ---- menús contextuales
    def _menu_nombres(self, pos):
        it = self.nombres.itemAt(pos)
        if it is None:
            return
        n = self.claves[self.nombres.row(it)]
        self.menu_lista(n)

    def menu_lista(self, n):
        m = QMenu(self)
        pin = self.dj.listas.info(n).get("pin")
        m.addAction(iconos.strip(tr("▶ Reproducir (aleatorio IA)")), lambda: (self.mostrar_lista(n), self.reproducir(None)))
        m.addAction(tr("Cargar a Sonando"), lambda: (self.mostrar_lista(n), self.cargar()))
        m.addSeparator()
        m.addAction(tr("Editar detalles"), lambda: self.editar(n))
        m.addAction(tr("Soltar de arriba") if pin else tr("Fijar arriba"), lambda: self.fijar(n))
        m.addAction(tr("Duplicar"), lambda: self.duplicar(n))
        m.addAction(tr("Compartir (copiar código)"), lambda: self.compartir(n))
        m.addAction(tr("Pasar al celular"), lambda: __import__("mezclon.qt.dlg_celular", fromlist=["x"]).pasar_al_celular(self.v, n))
        m.addSeparator()
        m.addAction(tr("Eliminar"), lambda: self.borrar(n))
        m.exec(QCursor.pos())

    def _menu_temas(self, pos):
        filas = self._seleccionado_filas()
        if not filas:
            return
        m = QMenu(self)
        m.addAction(tr("Reproducir desde este tema"), lambda: self.reproducir(self._vids[filas[0]]))
        vids = [self._vids[r] for r in filas]
        m.addAction(tr("Agregar a la lista de Sonando"), lambda: (self.dj.bib_add(vids), self.v.aviso(tr("Biblioteca: agregué %d temas a la lista") % len(vids))))
        otras = [n for n in self.dj.listas.names() if n != self.actual]
        if otras:
            sub = m.addMenu(tr("Agregar a otra lista"))
            for n in otras:
                sub.addAction(n, lambda n=n: (self.dj.listas.append(n, vids), self.v.refrescar()))
        m.addSeparator()
        m.addAction(tr("Sacar tema"), self.sacar_temas)
        m.exec(QCursor.pos())
