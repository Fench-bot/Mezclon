"""Pantalla «Sonando»: la mesa de DJ y la cola de temas (buscar, ordenar, arrastrar para reordenar, favoritos, silenciar, guardar)."""
import os
import time

from PySide6.QtCore import Qt, QTimer, Signal, QPoint
from PySide6.QtGui import QColor, QAction
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QTableWidget,
                               QTableWidgetItem, QHeaderView, QAbstractItemView, QMenu, QFrame, QInputDialog,
                               QFileDialog, QMessageBox, QSizePolicy)

from ..config import load_config, save_config
from ..constants import SR
from .. import iconos
from ..i18n import tr
from ..profiles import MOVES, genre_label
from ..util import fmt
from .estilo import colores
from .mesa import Mesa
from .widgets import poner_icono

COLS = [("t", "Título"), ("g", "Género"), ("k", "Tono"), ("b", "BPM"), ("s", "Estado")]
ORDEN_ESTADO = ["sonando", "siguiente", "listo", "en cola", "tocada", "error"]


def _btn(texto, nombre=None, tip=None):
    b = QPushButton(texto)
    if nombre:
        b.setObjectName(nombre)
    b.setCursor(Qt.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    return b


class Tabla(QTableWidget):
    """Tabla de la cola. Arrastrar una fila la mueve (dj.move_entry) con una línea que marca dónde cae."""
    soltada = Signal(str, str, bool)          # id que se movió, id destino, ¿debajo del destino?

    def __init__(self):
        super().__init__(0, len(COLS))
        self._press = None
        self._arrastrando = False
        self._linea = QFrame(self.viewport())
        self._linea.setFixedHeight(2)
        self._linea.hide()
        self.setMouseTracking(False)

    def _destino(self, y):
        row = self.rowAt(y)
        if row < 0:
            row = self.rowCount() - 1
            if row < 0:
                return None, False, 0
            it = self.item(row, 0)
            r = self.visualItemRect(it)
            return it.data(Qt.UserRole), True, r.bottom()
        it = self.item(row, 0)
        r = self.visualItemRect(it)
        debajo = y > r.center().y()
        return it.data(Qt.UserRole), debajo, (r.bottom() if debajo else r.top())

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            row = self.rowAt(int(e.position().y()))
            self._press = (self.item(row, 0).data(Qt.UserRole), e.position().toPoint()) if row >= 0 else None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._press is not None and (e.buttons() & Qt.LeftButton):
            if self._arrastrando or (e.position().toPoint() - self._press[1]).manhattanLength() > 8:
                self._arrastrando = True
                self.setCursor(Qt.ClosedHandCursor)
                _, _, y = self._destino(int(e.position().y()))
                self._linea.setStyleSheet("background: %s;" % colores()["acc"])
                self._linea.setGeometry(0, y, self.viewport().width(), 2)
                self._linea.show()
                return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._arrastrando and self._press is not None:
            iid, debajo, _ = self._destino(int(e.position().y()))
            self._linea.hide()
            self.unsetCursor()
            src = self._press[0]
            self._press, self._arrastrando = None, False
            if iid is not None and iid != src:
                self.soltada.emit(src, iid, debajo)
            return
        self._press, self._arrastrando = None, False
        super().mouseReleaseEvent(e)

    @property
    def arrastrando(self):
        return self._arrastrando


class PaginaSonando(QWidget):
    detenido = Signal(object)          # resumen de la sesión (dict) o None, al tocar «Detener»; lo atiende quien muestra el resumen
    vista_previa = Signal()            # el botón «Vista previa» (auriculares); lo conecta quien tiene ese diálogo

    def resizeEvent(self, ev):
        """En una ventana baja los decks se achican para que la lista de temas siga entrando."""
        super().resizeEvent(ev)
        baja = self.height() < 520
        self.mesa.setMinimumHeight(110 if baja else 150)
        self.mesa.setMaximumHeight(120 if baja else 16777215)

    def __init__(self, ventana):
        super().__init__()
        self.v = ventana
        self.dj = ventana.dj
        self.favs = set(load_config().get("favs") or [])
        self.orden = {"col": None, "rev": False}
        self.bloqueado = False
        self._sig = None
        self.setAcceptDrops(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 4, 24, 12)
        lay.setSpacing(8)

        # controles de la mesa
        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.b_stop = _btn(" " + tr("Detener"), "sec")
        self.btn_vista = _btn(" " + tr("Vista previa"), "sec")
        self.btn_grabar = _btn(" " + tr("Grabar"), "sec")
        self.btn_fiesta = _btn(tr("Modo fiesta"), "sec")
        self.btn_botonera = _btn(" " + tr("Botonera"), "sec")
        self.btn_botonera.clicked.connect(self._botonera)
        for b, ic in ((self.b_stop, "stop"), (self.btn_vista, "vista"), (self.btn_grabar, "grabar"), (self.btn_fiesta, "candado"),
                      (self.btn_botonera, "botonera")):
            poner_icono(b, ic, 16, "txt")
        fila.addWidget(self.b_stop)
        self.estado = QLabel("")
        self.estado.setObjectName("dim")
        self.estado.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        fila.addSpacing(6)
        fila.addWidget(self.estado, 1)
        for b in (self.btn_botonera, self.btn_vista, self.btn_grabar, self.btn_fiesta):
            fila.addWidget(b)
        lay.addLayout(fila)
        self.b_stop.clicked.connect(self._detener)
        self.btn_vista.clicked.connect(self._vista)

        self.mesa = Mesa(self.dj)
        lay.addWidget(self.mesa, 0)

        # barra de la cola
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText(tr("Buscar en la lista…"))
        self.filtro.setFixedHeight(34)
        self.filtro.setMaximumWidth(300)
        self.filtro.textChanged.connect(lambda _: self.sincronizar(True))
        bar.addWidget(self.filtro)
        bar.addStretch()
        self.b_orden = _btn(tr("Ordenar por mezcla"), "sec")
        self.b_orden.clicked.connect(self.ordenar_mezcla)
        self.b_sig = _btn(tr("Tocar a continuación"), "sec")
        self.b_sig.clicked.connect(self.act_siguiente)
        self.b_mas = _btn(tr("Más"), "sec")
        poner_icono(self.b_mas, "menu", 16, "txt")
        self.menu_mas = QMenu(self)
        for texto, fn in ((tr("Favorito"), self.act_fav), (tr("Silenciar"), self.act_mute), (None, None),
                          (tr("Guardar música…"), self.guardar_sel), (tr("Guardar todo…"), self.guardar_todo),
                          (tr("Guardar como lista…"), self.guardar_lista),
                          (tr("Buscar duplicados"), self.repetidas), (None, None), (tr("Eliminar"), self.eliminar),
                          (tr("Limpiar lista"), self.limpiar)):
            if texto is None:
                self.menu_mas.addSeparator()
            else:
                self.menu_mas.addAction(texto).triggered.connect(lambda _=False, fn=fn: fn())
        self.b_mas.clicked.connect(lambda _=False: self.menu_mas.exec(self.b_mas.mapToGlobal(QPoint(0, self.b_mas.height()))))
        for b in (self.b_orden, self.b_sig, self.b_mas):
            bar.addWidget(b)
        lay.addLayout(bar)

        self.tabla = Tabla()
        t = self.tabla
        t.setHorizontalHeaderLabels([tr(n) for _, n in COLS])
        t.verticalHeader().hide()
        t.setShowGrid(False)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setAlternatingRowColors(False)
        t.verticalHeader().setDefaultSectionSize(34)
        h = t.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in ((1, 130), (2, 70), (3, 70), (4, 130)):
            h.setSectionResizeMode(i, QHeaderView.Fixed)
            t.setColumnWidth(i, w)
        h.setSectionsClickable(True)
        h.sectionClicked.connect(self._clic_columna)
        t.setContextMenuPolicy(Qt.CustomContextMenu)
        t.customContextMenuRequested.connect(self.menu)
        t.cellDoubleClicked.connect(self._doble)
        t.soltada.connect(self._soltada)
        t.setStyleSheet("QTableWidget { background: transparent; border: none; } "
                        "QHeaderView::section { background: transparent; border: none; border-bottom: 1px solid %(edge)s; padding: 6px; color: %(dim)s; font-weight: 700; } "
                        "QTableWidget::item { padding-left: 6px; } QTableWidget::item:selected { background: %(hover)s; color: %(txt)s; }" % colores())
        lay.addWidget(t, 1)
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self.tic)
        self.reloj.start(300)

    # ---- API para otras partes (modo fiesta)
    def set_bloqueado(self, v):
        """En modo fiesta se bloquean los controles y la lista (nada se pausa ni se cambia sin querer)."""
        self.bloqueado = bool(v)
        for w in (self.b_stop, self.btn_botonera, self.btn_vista, self.btn_grabar, self.b_orden, self.b_sig,
                  self.b_mas, self.filtro):
            w.setEnabled(not v)
        d = getattr(self.v, "botonera", None)
        if v and d is not None:
            d.hide()                                  # en modo fiesta nadie toca efectos sin querer
        self.tabla.setEnabled(not v)
        self.setAcceptDrops(not v)

    def al_mostrar(self):
        self.sincronizar(True)

    # ---- acciones
    def repetidas(self):
        from . import dlg_dups
        self.v.dlg_repetidas = dlg_dups.buscar_repetidas(self.v)

    def _botonera(self):
        from . import dlg_botonera
        dlg_botonera.alternar(self.v)

    def _detener(self):
        self.detenido.emit(self.dj.stop())

    def _vista(self):
        if self.receivers("2vista_previa()") == 0:
            self.v.aviso(tr("La vista previa todavía no está disponible en esta pantalla"))
        else:
            self.vista_previa.emit()

    def seleccion(self):
        ids = {self.tabla.item(i.row(), 0).data(Qt.UserRole) for i in self.tabla.selectedIndexes()}
        return [e for e in self.dj.entries if e.id in ids]

    def _una(self):
        s = self.seleccion()
        return s[0] if s else None

    def act_siguiente(self):
        e = self._una()
        if e is None:
            return self.v.aviso(tr("Elegí un tema de la lista"))
        if not self.dj.queue_front(e):
            self.dj.log(tr("«%s» todavía no está lista para sonar (se está analizando) o ya está sonando") % e.title[:40])
        else:
            self.dj.log(tr("«%s» va a sonar a continuación") % e.title[:40])

    def act_arrancar(self):
        e = self._una()
        if e is not None and not self.dj.start_from(e):
            self.dj.log(tr("«%s» todavía no está lista para sonar") % e.title[:40])

    def act_fav(self):
        for e in self.seleccion():
            self.dj.toggle_fav(e)
        self.sincronizar(True)

    def act_mute(self):
        for e in self.seleccion():
            self.dj.toggle_mute(e)
        self.sincronizar(True)

    def eliminar(self):
        sel = self.seleccion()
        if not sel:
            return self.v.aviso(tr("Elegí uno o más temas de la lista"))
        self.dj.remove_entries(sel)
        self.sincronizar(True)

    def ordenar_mezcla(self):
        if self.orden["col"] or self.filtro.text().strip():
            return self.dj.log(tr("Para ordenar por mezcla, sacá primero el filtro o el orden por columna"))
        n = self.dj.auto_order()
        self.dj.log(tr("Ordené la lista para que mezcle mejor: moví %d temas") % n if n else tr("No hay temas para reordenar (hacen falta al menos 3 analizados)"))
        self.sincronizar(True)

    def guardar_sel(self):
        sel = self.seleccion()
        if not sel:
            return self.v.aviso(tr("Elegí uno o más temas de la lista"))
        self._guardar(sel)

    def guardar_todo(self):
        if not self.dj.entries:
            return self.v.aviso(tr("La lista está vacía"))
        self._guardar(list(self.dj.entries))

    def limpiar(self):
        if self.bloqueado or not self.dj.entries:
            return
        if QMessageBox.question(self, tr("Limpiar lista"), tr("¿Vaciar la lista de Sonando? La música se detiene.")) == QMessageBox.Yes:
            self.dj.clear()
            self.sincronizar(True)

    def _guardar(self, entradas):
        web = [e for e in entradas if e.is_url]
        if not web:
            return QMessageBox.information(self, tr("Guardar música"), tr("Esas canciones ya son archivos de tu computadora: no hace falta guardarlas."))
        d = QFileDialog.getExistingDirectory(self, tr("Elegí la carpeta donde guardar la música"), load_config().get("save_dir") or "")
        if d:
            cfg = load_config()
            cfg["save_dir"] = d
            save_config(cfg)
            self.dj.rec_dir = os.path.join(d, "Sets")
            self.dj.save_entries(web, d)

    def guardar_lista(self):
        vids = self.dj.queue_vids()
        if not vids:
            return QMessageBox.information(self, tr("Listas"), tr("La lista de Sonando no tiene temas de YouTube para guardar."))
        name, ok = QInputDialog.getText(self, tr("Listas"), tr("Nombre de la lista:"))
        if ok and name.strip() and self.dj.listas.put(name, vids):
            self.v.aviso(tr("Lista guardada"))
            self.v._firma = None
            self.v.refrescar()

    def _doble(self, row, col):
        if self.bloqueado:
            return
        iid = self.tabla.item(row, 0).data(Qt.UserRole)
        e = next((x for x in self.dj.entries if x.id == iid), None)
        if e is not None and not self.dj.start_from(e):
            self.dj.log(tr("«%s» todavía no está lista para sonar") % e.title[:40])

    def _soltada(self, src, dst, debajo):
        a = next((x for x in self.dj.entries if x.id == src), None)
        b = next((x for x in self.dj.entries if x.id == dst), None)
        if a is not None and b is not None and not self.dj.move_entry(a, b, debajo):
            self.dj.log(tr("Ese tema no se puede mover: está sonando o es el siguiente"))
        self.sincronizar(True)

    def _clic_columna(self, i):
        col = COLS[i][0]
        if col == "k":
            return
        if self.orden["col"] == col:
            if self.orden["rev"]:
                self.orden["col"], self.orden["rev"] = None, False        # tercer clic: vuelve al orden de la lista
            else:
                self.orden["rev"] = True
        else:
            self.orden["col"], self.orden["rev"] = col, False
        self.sincronizar(True)

    def menu(self, pos):
        row = self.tabla.rowAt(pos.y())
        if row < 0 or self.bloqueado:
            return
        if not self.tabla.item(row, 0).isSelected():
            self.tabla.selectRow(row)
        e = self._una()
        if e is None:
            return
        m = QMenu(self)
        for texto, fn in ((tr("Tocar este a continuación"), self.act_siguiente), (tr("Arrancar desde acá"), self.act_arrancar),
                          (tr("Sacar de favoritos") if e.fav else tr("Favorito"), self.act_fav),
                          (tr("Volver a sonar") if e.muted else tr("Silenciar en esta sesión"), self.act_mute)):
            m.addAction(texto, fn)
        m.addSeparator()
        m.addAction(tr("Eliminar de la lista"), self.eliminar)
        m.addAction(tr("Guardar esta canción…"), self.guardar_sel)
        m.exec(self.tabla.viewport().mapToGlobal(pos))

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Delete and not self.bloqueado and self.tabla.hasFocus():
            return self.eliminar()
        super().keyPressEvent(ev)

    # ---- arrastrar archivos y carpetas a la ventana
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        rutas = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if not self.bloqueado:
            self.agregar_rutas(rutas)

    def agregar_rutas(self, rutas):
        sueltos = [r for r in rutas if os.path.isfile(r)]
        for d in (r for r in rutas if os.path.isdir(r)):
            self.dj.add_folder(d)
        if sueltos:
            self.dj.add_files(sueltos)
        return len(rutas)

    # ---- lista
    def _valores(self, e):
        marca = ("★ " if e.fav else "") + ("◉ " if e.guest else "") + ("⊘ " if e.muted else "")
        titulo = marca + e.title + (tr(" · pidió %s") % e.who if e.guest and e.who else "")
        st = tr(e.status)
        if e.status == "descargando" and e.pct:
            st = tr("descargando %d %%") % int(e.pct * 100)
        elif e in self.dj.queue and st in ("listo", "tocada"):
            st = tr("en fila #%d") % (self.dj.queue.index(e) + 1)
        elif e.muted:
            st = tr("silenciada")
        tono = (getattr(e.info, "key", "") or "") if e.info else ""
        return (titulo, genre_label(e.genre) if e.info else "", tono, "%.1f" % e.info.bpm if e.info else "", st)

    def _clave(self, e):
        c = self.orden["col"]
        if c == "t":
            return e.title.lower()
        if c == "g":
            return (genre_label(e.genre) if e.info else "~").lower()
        if c == "b":
            return e.info.bpm if e.info else 9999.0
        return ORDEN_ESTADO.index(e.status) if e.status in ORDEN_ESTADO else 9

    def _favoritos(self):
        """Los favoritos se recuerdan entre sesiones (config «favs»)."""
        cambio = False
        for e in self.dj.entries:
            if not hasattr(e, "_favseen"):
                e.fav = e.fav or any(k in self.favs for k in e.keys())
                e._favseen = e.fav
            elif e.fav != e._favseen:
                e._favseen = e.fav
                ks = sorted(e.keys(), key=lambda k: (not k.startswith(("yt:", "f:")), k))
                for k in e.keys():
                    self.favs.discard(k)
                if e.fav and ks:
                    self.favs.add(ks[0])
                cambio = True
        if cambio:
            cfg = load_config()
            cfg["favs"] = sorted(self.favs)[:400]
            save_config(cfg)

    def sincronizar(self, forzar=False):
        if self.tabla.arrastrando:
            return
        self._favoritos()
        q = self.filtro.text().strip().lower()
        vis = [e for e in self.dj.entries if not q or q in e.title.lower() or q in (e.who or "").lower()]
        if self.orden["col"]:
            vis.sort(key=self._clave, reverse=self.orden["rev"])
        filas = [(e.id, self._valores(e), e.status) for e in vis]
        if filas == self._sig and not forzar:
            return
        self._sig = filas
        t = self.tabla
        sel = {i for i in (t.item(ix.row(), 0).data(Qt.UserRole) for ix in t.selectedIndexes())}
        c = colores()
        sb = t.verticalScrollBar().value()
        t.setUpdatesEnabled(False)
        t.setRowCount(len(filas))
        for r, (iid, vals, st) in enumerate(filas):
            for j, v in enumerate(vals):
                it = t.item(r, j)
                if it is None:
                    it = QTableWidgetItem()
                    t.setItem(r, j, it)
                it.setText(v)
                it.setData(Qt.UserRole, iid)
                it.setForeground(QColor(c["acc"] if st == "sonando" else c["txt"] if st != "tocada" else c["dim"]))
                if j in (2, 3):
                    it.setTextAlignment(Qt.AlignCenter)
            if iid in sel:
                t.selectRow(r) if len(sel) == 1 else t.item(r, 0).setSelected(True)
        t.setUpdatesEnabled(True)
        t.verticalScrollBar().setValue(sb)
        ind = {None: "", False: " ▲", True: " ▼"}
        for i, (k, n) in enumerate(COLS):
            t.horizontalHeaderItem(i).setText(tr(n) + (ind[self.orden["rev"]] if self.orden["col"] == k else ""))

    def tic(self):
        if not self.isVisible():
            return
        dj, eng = self.dj, self.dj.engine
        self.btn_grabar.setText(" " + (fmt(dj.rec.seconds) if dj.rec.active else tr("Grabar")))
        poner_icono(self.btn_grabar, "stop" if dj.rec.active else "grabar", 16, "txt")
        cur = eng.cur
        msg = dj.message if time.time() - dj.message_t < 8 else ""
        if cur and not msg:
            if eng.trans is not None:
                msg = tr("Mezclando con: ") + eng.nxt.t.entry.title
            elif eng.nxt is not None and eng.plan is not None:
                msg = tr("Siguiente: %s  ·  %s en %s") % (eng.nxt.t.entry.title, tr(MOVES[eng.plan.move]["nombre"]).title(),
                                                     fmt((eng.plan.mix_src - cur.pos) / SR / max(cur.rate, 0.1)))
        if dj.rec.active:
            msg = (tr("● REC  ") + msg) if msg else tr("● Grabando el set...")
        if dj.panic_on:
            msg = iconos.strip(tr("⏸ PAUSA DE EMERGENCIA  (Ctrl+P o desde el celular para volver)"))
        self.estado.setText(msg)
        self.sincronizar()
