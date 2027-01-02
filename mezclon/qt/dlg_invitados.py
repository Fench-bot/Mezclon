"""Pantalla de invitados (beta): QR, pedidos esperando tu aprobación, link de administrador, mensaje y apertura de pedidos."""
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QPixmap
from PySide6.QtWidgets import (QFrame, QScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, QLineEdit, QTableWidget, QTableWidgetItem,
                               QAbstractItemView, QHeaderView, QApplication)

from .. import guests
from ..i18n import tr
from .dlg_base import Dialogo, boton, etiqueta, guardar_config, qr_pixmap


def pendientes(dj):
    """Cuántos pedidos esperan aprobación (para poner un número en el botón de Invitados)."""
    gs = dj.guest
    return gs.counts()[0] if gs is not None else 0


def procesar_alertas(ventana):
    """Aviso solo visual cuando llegan pedidos nuevos (parpadea la barra de tareas); nada suena ni corta la música."""
    dj = ventana.dj
    if dj.guest_alerts:
        del dj.guest_alerts[:]
        QApplication.alert(ventana)
    if dj.recent_dirty:
        dj.recent_dirty = False
        guardar_config(recent_starts=list(dj.recent_starts))


class PaginaInvitados(QWidget):
    """Se puede poner como página del menú o dentro de un diálogo (`mostrar_invitados`)."""
    def __init__(self, ventana):
        super().__init__()
        self.ventana, self.dj = ventana, ventana.dj
        self.admin_visible = False
        self._firma_qr, self._firma_filas = None, None
        # toda la pantalla se puede desplazar: en una ventana baja no se encima nada
        fuera = QVBoxLayout(self)
        fuera.setContentsMargins(0, 0, 0, 0)
        caja = QScrollArea()
        caja.setFrameShape(QFrame.NoFrame)
        caja.setWidgetResizable(True)
        caja.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        caja.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        dentro = QWidget()
        caja.setWidget(dentro)
        fuera.addWidget(caja)
        raiz = QVBoxLayout(dentro)
        raiz.setContentsMargins(24, 12, 24, 12)
        raiz.addWidget(etiqueta(tr("Invitados (beta)"), "h1"))
        self.c_on = QCheckBox(tr("Dejar que los invitados pidan temas con un QR (se activa al apretar Iniciar)"))
        self.c_on.setChecked(bool(self.dj.guests_on))
        self.c_on.toggled.connect(self._on_guests)
        raiz.addWidget(self.c_on)
        cuerpo = QHBoxLayout()
        raiz.addLayout(cuerpo, 1)
        izq = QVBoxLayout()
        self.cap = etiqueta(tr("QR para invitados"), "cs")
        self.cap.setAlignment(Qt.AlignCenter)
        izq.addWidget(self.cap)
        self.qr = QLabel()
        self.qr.setFixedSize(224, 224)
        self.qr.setAlignment(Qt.AlignCenter)
        self.qr.setStyleSheet("background:#ffffff; color:#444444;")
        self.qr.setWordWrap(True)
        izq.addWidget(self.qr)
        self.url = etiqueta("", "cs", 224)
        self.url.setAlignment(Qt.AlignCenter)
        izq.addWidget(self.url)
        izq.addWidget(boton(tr("Copiar link para invitados"), cb=lambda: self._copiar(self.url.text())))
        izq.addStretch()
        cuerpo.addLayout(izq)
        der = QVBoxLayout()
        cuerpo.addLayout(der, 1)
        der.addWidget(etiqueta(tr("Pedidos esperando tu aprobación"), "h2"))
        self.tabla = QTableWidget(0, 4)
        self.tabla.setHorizontalHeaderLabels([tr("Tema"), tr("Canal"), tr("Género"), tr("Dur.")])
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.verticalHeader().hide()
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla.setMinimumHeight(140)
        der.addWidget(self.tabla, 1)
        fila = QHBoxLayout()
        fila.addWidget(boton(tr("Aceptar"), True, cb=lambda: self._decidir(True)))
        fila.addWidget(boton(tr("Rechazar"), cb=lambda: self._decidir(False)))
        fila.addStretch()
        der.addLayout(fila)
        der.addWidget(etiqueta(tr("Link de administrador (para aprobar desde el celular)"), "cs"))
        fa = QHBoxLayout()
        self.admin = QLineEdit()
        self.admin.setReadOnly(True)
        self.admin.setEchoMode(QLineEdit.Password)
        self.admin.setFixedHeight(36)
        fa.addWidget(self.admin, 1)
        self.b_ojo = boton(tr("Ver"), cb=self._ojo)
        fa.addWidget(self.b_ojo)
        fa.addWidget(boton(tr("Copiar"), cb=lambda: self._copiar(self.admin.text())))
        der.addLayout(fa)
        fm = QHBoxLayout()
        fm.addWidget(QLabel(tr("Mensaje para los invitados:")))
        self.msg = QLineEdit(self.dj.guest_msg or "")
        self.msg.setFixedHeight(36)
        self.msg.editingFinished.connect(self._poner_msg)
        fm.addWidget(self.msg, 1)
        fm.addWidget(boton(tr("Poner"), cb=self._poner_msg))
        der.addLayout(fm)
        self.c_open = QCheckBox(tr("Pedidos abiertos (destildá para pausarlos sin cerrar la sesión)"))
        self.c_open.setChecked(bool(self.dj.guests_open))
        self.c_open.toggled.connect(self._on_open)
        der.addWidget(self.c_open)
        self.c_name = QCheckBox(tr("Pedir el nombre a quien pide un tema (destildá para que sea opcional)"))
        self.c_name.setChecked(bool(self.dj.name_required))
        self.c_name.toggled.connect(self._on_name)
        der.addWidget(self.c_name)
        self.estado = etiqueta("", "cs", 520)
        der.addWidget(self.estado)
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self.refrescar)
        self.reloj.start(700)
        self.refrescar()

    # ---- acciones
    def _copiar(self, t):
        if t:
            QGuiApplication.clipboard().setText(t)
            self.ventana.aviso(tr("Link copiado"))

    def _ojo(self):
        self.admin_visible = not self.admin_visible
        self.admin.setEchoMode(QLineEdit.Normal if self.admin_visible else QLineEdit.Password)
        self.b_ojo.setText(tr("Ocultar") if self.admin_visible else tr("Ver"))
        self._firma_qr = None
        self.refrescar()

    def _on_guests(self, v):
        self.dj.set_guests(v)
        guardar_config(guests_on=bool(v))

    def _on_open(self, v):
        self.dj.guests_open = bool(v)
        self.dj.log(tr("Pedidos de invitados ") + ("abiertos" if v else "cerrados"))

    def _on_name(self, v):
        self.dj.name_required = bool(v)
        guardar_config(name_required=bool(v))

    def _poner_msg(self):
        txt = re.sub(r"[\x00-\x1f\x7f]", " ", self.msg.text()).strip()[:120]
        self.dj.guest_msg = txt
        self.msg.setText(txt)
        guardar_config(guest_msg=txt)

    def _decidir(self, ok):
        gs = self.dj.guest
        if gs is None:
            return
        for idx in self.tabla.selectionModel().selectedRows():
            it = self.tabla.item(idx.row(), 0)
            if it is not None:
                gs.decide(it.data(Qt.UserRole), ok)

    # ---- refresco
    def refrescar(self):
        dj, gs = self.dj, self.dj.guest
        procesar_alertas(self.ventana)
        if self.dj.guest_msg != self.msg.text() and not self.msg.hasFocus():       # mensaje cambiado desde el celular
            self.msg.setText(self.dj.guest_msg or "")
        if self.c_open.isChecked() != bool(dj.guests_open):
            self.c_open.blockSignals(True)
            self.c_open.setChecked(bool(dj.guests_open))
            self.c_open.blockSignals(False)
        pend, tot = gs.counts() if gs is not None else (0, 0)
        clave = (gs.guest_tok if gs is not None else None, self.admin_visible, self.c_on.isChecked())
        if clave != self._firma_qr:
            self._firma_qr = clave
            try:
                if gs is None:
                    self.qr.setPixmap(QPixmap())
                    self.qr.setText(tr("Apretá Iniciar y acá aparece el QR") if self.c_on.isChecked() else tr("Activá la casilla de arriba"))
                    self.cap.setText(tr("QR para invitados"))
                    self.url.setText("")
                    self.admin.setText("")
                else:
                    m = guests.qr_matrix(gs.admin_url if self.admin_visible else gs.guest_url)
                    self.qr.setPixmap(qr_pixmap(m, 220))
                    self.cap.setText(tr("QR de ADMINISTRADOR\nno se lo muestres a los invitados") if self.admin_visible else tr("QR para invitados"))
                    self.cap.setStyleSheet("color:#c62828;" if self.admin_visible else "")
                    self.url.setText(gs.guest_url)
                    self.admin.setText(gs.admin_url)
            except Exception as ex:
                self.qr.setPixmap(QPixmap())
                self.qr.setText(tr("No pude dibujar el QR: %s") % ex)
        filas = gs.pending_list() if gs is not None else []
        firma = tuple((r["rid"], r.get("genre")) for r in filas)
        if firma != self._firma_filas:
            self._firma_filas = firma
            sel = {self.tabla.item(i.row(), 0).data(Qt.UserRole) for i in self.tabla.selectionModel().selectedRows()}
            self.tabla.setRowCount(len(filas))
            for i, r in enumerate(filas):
                g = (r["genre_label"] + (" !" if r.get("other") else "")) if r.get("genre_label") else "—"
                for j, txt in enumerate((r["title"], r["channel"], g, guests.fmt_dur(r["duration"]))):
                    it = QTableWidgetItem(txt)
                    if j == 0:
                        it.setData(Qt.UserRole, r["rid"])
                    self.tabla.setItem(i, j, it)
                if r["rid"] in sel:
                    self.tabla.selectRow(i)
        if gs is None:
            msg = tr("Los pedidos se abren al apretar Iniciar y se cierran al Detener.") if self.c_on.isChecked() else tr("Están apagados. Activá la casilla de arriba.")
        else:
            msg = tr("Sesión activa · %d pedidos, %d esperando. Los invitados tienen que estar en la misma red Wi-Fi.") % (tot, pend)
            if gs.ip is None:
                msg += tr("\nNo encontré una red local: conectá la compu al Wi-Fi o usá el hotspot del celular.")
            if dj.guest_lid:
                msg += "\n" + tr(guests.HEAT_WARNING)
        self.estado.setText(msg)



def mostrar_invitados(ventana):
    """Abre la pantalla de invitados en una ventana propia (si el padre prefiere una página del menú, usa PaginaInvitados)."""
    d = Dialogo(ventana, tr("Invitados (beta)"), 860, titulo_visible=False)
    d.cuerpo.addWidget(PaginaInvitados(ventana))
    d.centrar()
    d.show()
    return d
