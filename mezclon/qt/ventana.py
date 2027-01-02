"""Ventana principal Qt: menú lateral, barra superior, páginas y barra de reproducción. El motor de la música es el DJ (core.py)."""
import importlib
import os
import queue
import re
import threading
import time

from PySide6.QtCore import Qt, QTimer, Signal, QObject
from PySide6.QtGui import QPixmap, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QFrame, QLineEdit, QScrollArea,
                               QSlider, QStackedWidget, QSizePolicy, QComboBox, QCheckBox, QSpinBox, QMessageBox, QApplication)

from .. import aipack, compartir, guests, iconos, library, net, theme, winframe
from ..analysis import key_cost
from ..config import load_config
from ..constants import APP_NAME, SR, DATA_DIR
from ..i18n import tr
from ..biblioteca import thumb_png
from ..power import keep_awake
from ..profiles import AUDIO_EXT, PROFILES, genre_label
from ..stats import save_stats
from ..util import fmt
from .dlg_base import guardar_config
from .estilo import colores
from .widgets import Reaccion, Card, Cover, FilaLista, icono, poner_icono


# pantalla -> (módulo dentro de mezclon/qt, clase). Cada clase es un QWidget que recibe la Ventana: Clase(ventana).
PAGINAS = {
    "buscar": ("pag_buscar", "PaginaBuscar"),
    "biblioteca": ("pag_biblioteca", "PaginaBiblioteca"),
    "sonando": ("pag_sonando", "PaginaSonando"),
    "invitados": ("dlg_invitados", "PaginaInvitados"),
    "config": ("pag_config", "PaginaConfig"),
}


class Portadas(QObject):
    """Baja portadas en segundo plano (quedan en disco) y avisa cuando llega una."""
    llego = Signal(str)

    def __init__(self):
        super().__init__()
        self.pix, self.pedidas, self.q = {}, set(), queue.Queue()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._bombear)
        self.timer.start(400)

    def get(self, vid, size=(320, 180)):
        return self.pix.get(vid)

    def pedir(self, vids, size=(320, 180)):
        todo = [v for v in dict.fromkeys(vids) if v and v not in self.pix and v not in self.pedidas][:40]
        if not todo:
            return
        self.pedidas.update(todo)

        def work():
            for v in todo:
                self.q.put((v, thumb_png(v, size, timeout=6)))
        threading.Thread(target=work, daemon=True).start()

    def _bombear(self):
        try:
            while True:
                v, png = self.q.get_nowait()
                if png:
                    p = QPixmap()
                    if p.loadFromData(png):
                        self.pix[v] = p
                        self.llego.emit(v)
        except queue.Empty:
            pass


def atajos():
    return [(tr("Espacio"), tr("Pausar / reanudar")), ("N", tr("Pasar al siguiente (mezclando)")), ("S", tr("Saltar el próximo (el DJ elige otro)")),
            ("F", tr("Favorito (★) en la selección")), ("M", tr("Silenciar / volver a sonar la selección")),
            (tr("Intro"), tr("Tocar a continuación el tema elegido")), (tr("Ctrl + F"), tr("Buscar (en la pantalla donde estés)")),
            (tr("Ctrl + 1 … 4"), tr("Ir a Inicio, Buscar, Biblioteca o Sonando")), (tr("Ctrl + ,"), tr("Configuración")),
            (tr("Ctrl + K"), tr("Ir al buscador de arriba")), (tr("Alt + ← / →"), tr("Pantalla anterior / siguiente")),
            (tr("Ctrl + D"), tr("Prender / apagar el Modo DJ")), (tr("Ctrl + →"), tr("Pasar al siguiente (mezclando)")), (tr("Ctrl + ←"), tr("Anterior")),
            (tr("Ctrl + ↑ / ↓"), tr("Subir / bajar el volumen")), (tr("Ctrl + P"), tr("Pausa de emergencia (baja a cero y pausa)")),
            (tr("Supr"), tr("Quitar de la lista")), ("F11", tr("Pantalla completa")), ("F1", tr("Esta ayuda"))]


def boton_nav(texto, icono_=None):
    b = QPushButton("  " + texto)
    if icono_:
        poner_icono(b, icono_, 18)
    b.setObjectName("nav")
    b.setProperty("on", False)
    b.setCursor(Qt.PointingHandCursor)
    return b


class Ventana(QWidget):
    def __init__(self, dj):
        super().__init__()
        self.dj = dj
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 800)
        self.setAcceptDrops(True)
        self.tour = None
        self.dlg_repetidas = None
        self.eco = bool(load_config().get("eco", False))
        self.historia, self.hpos = ["inicio"], 0
        self._t_stats = self._t_estado = 0.0
        self._msg_inv = dj.guest_msg
        self.portadas = Portadas()
        self.portadas.llego.connect(lambda v: self.refrescar())
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        c = colores()
        grad = QFrame()
        grad.setFixedHeight(2)
        grad.setStyleSheet("background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 %s, stop:1 %s);" % (c["acc"], c["acc2"]))
        raiz.addWidget(grad)
        medio = QHBoxLayout()
        medio.setSpacing(0)
        raiz.addLayout(medio, 1)

        self.lado = QFrame()
        self.lado.setObjectName("side")
        self.lado.setFixedWidth(240)
        sl = QVBoxLayout(self.lado)
        sl.setContentsMargins(14, 16, 14, 12)
        logo = QLabel("MEZCL<span style='color:%s'>Ó</span>N" % c["acc2"])
        logo.setObjectName("logo")
        sl.addWidget(logo)
        sl.addSpacing(10)
        self.navs = {}
        for k, t, ic in (("inicio", tr("Inicio"), "inicio"), ("buscar", tr("Buscar"), "buscar"), ("biblioteca", tr("Biblioteca"), "biblioteca"),
                         ("sonando", tr("Sonando"), "sonando"), ("invitados", tr("Invitados"), "invitados")):
            b = boton_nav(t, ic)
            b.clicked.connect(lambda _=False, k=k: self.ir(k))
            self.navs[k] = b
            sl.addWidget(b)
        add = self.b_agregar = QPushButton("  " + tr("Agregar música").upper())
        poner_icono(add, "agregar", 16, "on")
        add.setObjectName("add")
        add.setCursor(Qt.PointingHandCursor)
        add.clicked.connect(lambda: self.agregar_musica())
        sl.addSpacing(8)
        sl.addWidget(add)
        sl.addSpacing(14)
        h = self.h_listas = QLabel(tr("Tu biblioteca"))
        h.setObjectName("h3")
        sl.addWidget(h)
        # las listas del costado se desplazan: en una ventana baja no se aplastan
        dentro = QWidget()
        dv = QVBoxLayout(dentro)
        dv.setContentsMargins(0, 0, 0, 0)
        self.filas = QVBoxLayout()
        dv.addLayout(self.filas)
        dv.addStretch()
        self.caja_listas = QScrollArea()
        self.caja_listas.setFrameShape(QFrame.NoFrame)
        self.caja_listas.setWidgetResizable(True)
        self.caja_listas.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.caja_listas.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.caja_listas.setMinimumHeight(0)
        self.caja_listas.setWidget(dentro)
        sl.addWidget(self.caja_listas, 1)
        self.hueco_listas = QWidget()          # ocupa el lugar cuando las listas se esconden
        self.hueco_listas.setStyleSheet("background: transparent;")
        self.hueco_listas.hide()
        sl.addWidget(self.hueco_listas, 1)
        cfg = boton_nav(tr("Configuración"), "config")
        self.navs["config"] = cfg
        cfg.clicked.connect(lambda: self.ir("config"))
        sl.addWidget(cfg)
        medio.addWidget(self.lado)

        centro = QVBoxLayout()
        medio.addLayout(centro, 1)
        top = QHBoxLayout()
        top.setContentsMargins(24, 14, 24, 6)
        self.q = QLineEdit()
        self.q.setPlaceholderText(tr("¿Qué querés escuchar? (tema o link de YouTube)"))
        self.q.setFixedHeight(40)
        self.q.setMaximumWidth(520)
        self.q.returnPressed.connect(self.buscar_arriba)
        top.addWidget(self.q, 1)
        top.addStretch()
        self.msg = QLabel("")
        self.msg.setObjectName("dim")
        top.addWidget(self.msg)
        self.b_red = self._chip("señal", self.alternar_offline)
        self.b_motor = self._chip("ia", self.info_motor)
        self.b_numeros = self._chip("numeros", self.ver_numeros)
        self.b_numeros.setToolTip(tr("Mis números"))
        for b in (self.b_red, self.b_motor, self.b_numeros):
            top.addWidget(b)
        self.generos = ["auto"] + list(PROFILES)
        self.genero = QComboBox()
        for k in self.generos:
            self.genero.addItem(tr("Género: ") + (tr("Automático") if k == "auto" else genre_label(k)))
        self.genero.activated.connect(lambda i: self.dj.set_genre(self.generos[i]))
        top.addWidget(self.genero)
        centro.addLayout(top)
        self.paginas = QStackedWidget()
        centro.addWidget(self.paginas, 1)
        self.pag = {}
        self._inicio()
        for k, (mod, cls) in PAGINAS.items():        # cada pantalla vive en su módulo; si falta, queda un cartel
            try:
                w = getattr(importlib.import_module("mezclon.qt." + mod), cls)(self)
            except ModuleNotFoundError as ex:
                if not str(ex).endswith("'mezclon.qt.%s'" % mod):
                    raise
                w = QLabel(tr("Esta pantalla todavía se está migrando a la interfaz nueva."))
                w.setObjectName("dim")
                w.setAlignment(Qt.AlignCenter)
            self.pag[k] = w
            self.paginas.addWidget(w)
        raiz.addWidget(self._barra())
        self._conectar()
        self._atajos()
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self.tic)
        self.reloj.start(250)
        self._firma = None
        self.modo_eco(self.eco)
        self.offline_refrescar()
        self.refrescar()

    ALTO_LISTAS = 660        # más baja que esto, las listas del costado se esconden (están en Biblioteca)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        hay = self.height() >= self.ALTO_LISTAS
        self.h_listas.setVisible(hay)
        self.caja_listas.setVisible(hay)
        self.hueco_listas.setVisible(not hay)

    def _chip(self, ic, cb):
        b = QPushButton()
        b.setObjectName("chip")
        b.setCursor(Qt.PointingHandCursor)
        poner_icono(b, ic, 18)
        b.clicked.connect(lambda _=False: cb())
        return b

    # ---- conexión entre pantallas
    def _conectar(self):
        from . import dlg_fiesta, dlg_resumen, dlg_vista
        son = self.pag["sonando"]
        self.fiesta = dlg_fiesta.ModoFiesta(self)
        self.fiesta.vincular(son.btn_fiesta)
        self.grabacion = dlg_resumen.Grabacion(self)
        self.grabacion.boton = son.btn_grabar
        son.btn_grabar.clicked.connect(lambda _=False: self.grabacion.toggle())
        son.detenido.connect(self.al_detener)
        son.vista_previa.connect(lambda: dlg_vista.mostrar_vista(self))

    def al_detener(self, resumen):
        from . import dlg_resumen
        if resumen is not None and load_config().get("wrapped_on", True):
            QTimer.singleShot(300, lambda: dlg_resumen.mostrar_resumen(self, resumen))

    def ver_numeros(self):
        from . import dlg_resumen
        dlg_resumen.mostrar_numeros(self)

    def info_motor(self):
        _st, txt = aipack.status()
        QMessageBox.information(self, tr("Motor de mezcla"), tr("Mezclón IA: analiza los temas con el modelo del Paquete IA (beats y compases más precisos).\n"
                                "Mezclón clásico: el análisis propio de siempre, que mezcla igual de bien en casi todos los casos.\n\n"
                                "Paquete IA: %s") % txt)

    def alternar_offline(self):
        net.set_mode("auto" if net.get_mode() == "offline" else "offline")
        guardar_config(net_mode=net.get_mode())
        self.offline_refrescar()
        threading.Thread(target=self.dj.offline_check, daemon=True).start()

    def offline_refrescar(self):
        manual = net.get_mode() == "offline"
        off = manual or net.offline()
        poner_icono(self.b_red, "sinred" if off else "señal", 18, "acc2" if off else "dim")
        self.b_red.setToolTip((tr("Sin internet (tocá para volver)") if manual else tr("Sin internet detectado")) if off
                              else tr("En línea · tocá para trabajar sin internet"))

    def modo_eco(self, v):
        """Ahorro de energía: la mesa se dibuja menos veces por segundo y se frenan las tareas de fondo."""
        self.eco = bool(v)
        if hasattr(self, "reloj"):
            self.reloj.setInterval(500 if v else 250)
        self.portadas.timer.setInterval(1500 if v else 400)
        mesa = getattr(self.pag.get("sonando"), "mesa", None)
        if mesa is not None and hasattr(mesa, "modo_eco"):
            mesa.modo_eco(self.eco)

    def iniciar_tutorial(self, al_terminar=None):
        from . import dlg_tutorial
        if self.tour is None and not self.fiesta.activo:
            self.tour = dlg_tutorial.Recorrido(self, al_terminar)
        return self.tour

    def buscar_arriba(self):
        t = self.q.text().strip()
        if not t:
            return
        self.q.clear()
        if t.startswith(("http://", "https://")) or compartir.es_codigo(t):
            from . import dlg_agregar
            dlg_agregar.agregar_link(self, t)
        else:
            self.ir("buscar")
            self.pag["buscar"].buscar_texto(t)

    # ---- atajos de teclado
    def _atajos(self):
        def tecla(seq, fn, escribiendo=False):
            def run():
                foco = QApplication.focusWidget()
                if self.fiesta.activo or self.tour is not None or (not escribiendo and isinstance(foco, (QLineEdit, QComboBox, QSpinBox))):
                    return
                fn()
            QShortcut(QKeySequence(seq), self).activated.connect(run)
        son = self.pag["sonando"]
        en_sonando = lambda fn: (lambda: fn() if self.paginas.currentWidget() is son else None)
        tecla("Space", lambda: self.dj.pause())
        tecla("N", lambda: self.dj.mix_now())
        tecla("S", lambda: self.dj.skip_next())
        tecla("F", en_sonando(son.act_fav))
        tecla("M", en_sonando(son.act_mute))
        tecla("Return", en_sonando(son.act_siguiente))
        tecla("Ctrl+F", self.buscar_aca, True)
        for i, k in enumerate(("inicio", "buscar", "biblioteca", "sonando")):
            tecla("Ctrl+%d" % (i + 1), lambda k=k: self.ir(k), True)
        tecla("Ctrl+,", lambda: self.ir("config"), True)
        tecla("Ctrl+K", lambda: (self.q.setFocus(), self.q.selectAll()), True)
        tecla("Alt+Left", lambda: self.historial(-1), True)
        tecla("Alt+Right", lambda: self.historial(1), True)
        tecla("Ctrl+D", lambda: self.djsw.setChecked(not self.djsw.isChecked()), True)
        tecla("Ctrl+Right", lambda: self.dj.mix_now())
        tecla("Ctrl+Left", self.anterior)
        tecla("Ctrl+Up", lambda: self.vol.setValue(self.vol.value() + 2), True)
        tecla("Ctrl+Down", lambda: self.vol.setValue(self.vol.value() - 2), True)
        tecla("Ctrl+P", lambda: self.dj.panic_toggle(), True)
        tecla("F1", self.ayuda_atajos, True)
        tecla("F11", self.pantalla_completa, True)
        tecla("Escape", lambda: self.showNormal() if self.isFullScreen() else None, True)

    def buscar_aca(self):
        w = self.paginas.currentWidget()
        campo = getattr(w, "filtro", None) if w is self.pag["sonando"] else getattr(w, "q", None) or getattr(w, "buscador", None) or getattr(w, "filtro", None)
        campo = campo if isinstance(campo, QLineEdit) else self.q
        campo.setFocus()
        campo.selectAll()

    def ayuda_atajos(self):
        QMessageBox.information(self, tr("Atajos de teclado"), "\n".join("%s   —   %s" % kv for kv in atajos()))

    def pantalla_completa(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    # ---- arrastrar archivos o carpetas a cualquier parte de la ventana
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls() and not self.fiesta.activo:
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        if not self.fiesta.activo:
            self.soltar([u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()])

    def soltar(self, rutas):
        for p in [p for p in rutas if os.path.isfile(p) and p.lower().endswith(".mezclon")]:
            __import__("mezclon.qt.dlg_celular", fromlist=["x"]).recibir_archivo(self, p)
            rutas = [x for x in rutas if x != p]
            if not rutas:
                return
        carpetas = [p for p in rutas if os.path.isdir(p)]
        sueltos = [p for p in rutas if os.path.isfile(p) and p.lower().endswith(tuple(AUDIO_EXT))]
        n = sk = 0
        for d in carpetas:
            a, b = self.dj.add_folder(d)
            n, sk = n + a, sk + b
        if sueltos:
            a, b = self.dj.add_files(sueltos)
            n, sk = n + a, sk + b
        msg = self.dj._summary(n, sk) if carpetas or sueltos else tr("Eso no parece música: arrastrá archivos de audio o carpetas")
        self.dj.log(msg)
        self.aviso(msg)

    # ---- ventana: tamaño recordado y cierre
    def recordar_geometria(self):
        g = self.normalGeometry() if (self.isMaximized() or self.isFullScreen()) else self.geometry()
        z = "!z" if (self.isMaximized() or self.isFullScreen()) else ""
        guardar_config(geom="%dx%d+%d+%d%s" % (g.width(), g.height(), g.x(), g.y(), z))

    def restaurar_geometria(self):
        g = load_config().get("geom") or ""
        m = re.match(r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)(!z)?", g)
        scr = QApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(min(1100, scr.width() - 20), min(640, scr.height() - 60))
        if not m:
            self.resize(min(1280, scr.width() - 40), min(800, scr.height() - 60))
            return False
        w, h = min(int(m.group(1)), scr.width()), min(int(m.group(2)), scr.height())
        x, y = int(m.group(3).replace("+", "")), int(m.group(4).replace("+", ""))
        self.resize(w, h)
        if any(s.availableGeometry().contains(x + 60, y + 40) for s in QApplication.screens()):
            self.move(x, y)
        return bool(m.group(5))

    def closeEvent(self, ev):
        dj = self.dj
        if self.fiesta.activo:
            ev.ignore()
            return
        sonando = dj.engine.cur is not None and not dj.paused
        if sonando and not self.confirmar_cierre():
            ev.ignore()
            return
        self.recordar_geometria()
        dj.stop()
        save_stats(dj.stats)
        keep_awake(False, None)
        guests.lid_mode_off(DATA_DIR)
        ev.accept()
        QApplication.quit()

    def confirmar_cierre(self):
        return QMessageBox.question(self, APP_NAME, tr("Está sonando música. ¿Querés cerrar Mezclón y cortarla?")) == QMessageBox.Yes

    # ---- servicios para las pantallas
    def aviso(self, texto, ms=5000):
        """Mensaje corto arriba a la derecha."""
        self.msg.setText(texto)
        QTimer.singleShot(ms, lambda: self.msg.setText("") if self.msg.text() == texto else None)

    def agregar_musica(self):
        """Abre el diálogo «Agregar música» (lo define dlg_agregar.py)."""
        try:
            importlib.import_module("mezclon.qt.dlg_agregar").agregar_musica(self)
        except ModuleNotFoundError:
            self.aviso(tr("Agregar música todavía se está migrando"))

    # ---- navegación
    def historial(self, paso):
        i = self.hpos + paso
        if 0 <= i < len(self.historia):
            self.hpos = i
            self.ir(self.historia[i], anotar=False)

    def ir(self, k, anotar=True):
        if anotar and self.historia[self.hpos] != k:
            del self.historia[self.hpos + 1:]
            self.historia.append(k)
            self.hpos += 1
        for n, b in self.navs.items():
            b.setProperty("on", n == k)
            b.style().unpolish(b)
            b.style().polish(b)
        self.paginas.setCurrentWidget(self.pag[k])
        if hasattr(self.pag[k], "al_mostrar"):
            self.pag[k].al_mostrar()

    # ---- Inicio
    def _inicio(self):
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        self.cuerpo = QWidget()
        self.bl = QVBoxLayout(self.cuerpo)
        self.bl.setContentsMargins(24, 8, 24, 24)
        sc.setWidget(self.cuerpo)
        self.pag["inicio"] = sc
        self.paginas.addWidget(sc)

    def _limpiar(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
            elif it.layout():
                self._limpiar(it.layout())

    def _pix_lista(self, n):
        vids = self.dj.listas.get(n)
        v = vids[0] if vids else None
        return v, (self.portadas.get(v) if v else None)

    def refrescar(self):
        dj = self.dj
        h = time.localtime().tm_hour
        saludo = tr("Buenos días") if 5 <= h < 13 else tr("Buenas tardes") if 13 <= h < 20 else tr("Buenas noches")
        nombres = dj.listas.names()
        rec = dj.listas.recientes(5)
        firma = (saludo, tuple(nombres), tuple(rec), tuple(self.portadas.pix), tuple(len(dj.listas.get(n)) for n in nombres),
                 getattr(self._info_sonando(), "path", None), tuple(dj.queue_vids()))
        if firma == self._firma:
            return
        self._firma = firma
        self._limpiar(self.bl)
        self._limpiar(self.filas)
        t = QLabel(saludo)
        t.setObjectName("h1")
        self.bl.addWidget(t)
        pedir = []
        for titulo, lst, vacio in ((tr("Escuchadas recientemente"), rec, tr("Cuando escuches una lista, aparece acá.")),
                                   (tr("Tus listas"), sorted(nombres, key=lambda n: not dj.listas.info(n).get("pin"))[:5],
                                    tr("Todavía no tenés listas. Con ＋ Agregar música armás la primera."))):
            h2 = QLabel(titulo)
            h2.setObjectName("h2")
            self.bl.addSpacing(10)
            self.bl.addWidget(h2)
            fila = QHBoxLayout()
            fila.setSpacing(12)
            if not lst:
                d = QLabel(vacio)
                d.setObjectName("dim")
                fila.addWidget(d)
            for n in lst:
                v, pix = self._pix_lista(n)
                pedir.append(v)
                card = Card(n, tr("%d temas") % len(dj.listas.get(n)), pix)
                card.abrir.connect(self.abrir_lista)
                card.tocar.connect(self.tocar_lista)
                fila.addWidget(card)
            fila.addStretch()
            self.bl.addLayout(fila)
        self._sugerencias()
        self.bl.addStretch()
        for n in nombres[:6]:
            v, pix = self._pix_lista(n)
            pedir.append(v)
            f = FilaLista(n, tr("Lista · %d temas") % len(dj.listas.get(n)), pix)
            f.abrir.connect(self.abrir_lista)
            self.filas.addWidget(f)
        self.portadas.pedir(pedir)

    def _info_sonando(self):
        now = self.dj.now
        return now.info if now is not None else None

    def sugeridos(self, cur, cuantos=4):
        """Temas de la biblioteca que no están en la lista, ordenados por lo bien que mezclan con `cur` (tempo y tono)."""
        inq = set(self.dj.queue_vids())
        sc = []
        for it in list(self.dj.bib.items.values()):
            if not it.get("bpm") or it["id"] in inq:
                continue
            r = min(abs(it["bpm"] * m - cur.bpm) / cur.bpm for m in (1.0, 2.0, 0.5))
            sc.append((r + 0.3 * key_cost(getattr(cur, "key", None), it.get("key"), getattr(cur, "key_conf", 1.0), 1.0), it))
        sc.sort(key=lambda x: x[0])
        return [it for _c, it in sc[:cuantos]]

    def _sugerencias(self):
        h2 = QLabel(tr("Mejor para mezclar ahora"))
        h2.setObjectName("h2")
        self.bl.addSpacing(10)
        self.bl.addWidget(h2)
        cur = self._info_sonando()
        lst = self.sugeridos(cur) if cur is not None else []
        if not lst:
            d = QLabel(tr("Cuando suene un tema, acá te sugiero cuáles de tu biblioteca mezclan mejor con él.") if cur is None
                       else tr("Todavía no hay temas analizados en tu biblioteca para sugerir."))
            d.setObjectName("dim")
            d.setWordWrap(True)
            self.bl.addWidget(d)
        for it in lst:
            caja = QWidget()
            f = QHBoxLayout(caja)
            f.setContentsMargins(0, 0, 0, 0)
            l = QLabel("%s   ·   %d BPM · %s" % (it["title"][:70], round(it["bpm"]), it.get("key") or "–"))
            l.setTextFormat(Qt.PlainText)
            f.addWidget(l, 1)
            b = QPushButton(tr("Agregar"))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=it["id"]: (self.dj.bib_add([v]), self.refrescar()))
            f.addWidget(b)
            self.bl.addWidget(caja)

    def abrir_lista(self, n):
        self.ir("biblioteca")
        if hasattr(self.pag["biblioteca"], "mostrar_lista"):
            self.pag["biblioteca"].mostrar_lista(n)

    def tocar_lista(self, n):
        vids = self.dj.listas.get(n)
        if vids and self.dj.play_list_from(vids, None):
            self.dj.listas.touch(n)

    # ---- barra de reproducción
    def _barra(self):
        bar = QFrame()
        bar.setObjectName("bar")
        bar.setFixedHeight(84)
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(16, 8, 16, 8)
        self.cov_now = Cover("", 60)
        bh.addWidget(self.cov_now)
        v = QVBoxLayout()
        v.setSpacing(0)
        self.t_now = QLabel(tr("Nada sonando"))
        self.t_now.setObjectName("lt")
        self.s_now = QLabel("")
        self.s_now.setObjectName("cs")
        v.addStretch()
        v.addWidget(self.t_now)
        v.addWidget(self.s_now)
        v.addStretch()
        bh.addLayout(v)
        bh.addStretch()
        ctr = QVBoxLayout()
        r = QHBoxLayout()
        r.addStretch()
        self.b_play = QPushButton()
        poner_icono(self.b_play, "play", 22, "on")
        self.b_play.setObjectName("fab")
        self.b_play.setFixedSize(44, 44)
        self.b_play.clicked.connect(self.play_pausa)
        self.b_ant, self.b_sig = QPushButton(), QPushButton()
        for b, ic, ayuda, fn in ((self.b_ant, "anterior", tr("Anterior"), self.anterior),
                                 (self.b_sig, "siguiente", tr("Pasar al siguiente (mezclando)"), lambda: self.dj.mix_now())):
            poner_icono(b, ic, 22, "txt")
            b.setToolTip(ayuda)
            b.setObjectName("ctl")
            b.setFixedSize(40, 40)
            b.clicked.connect(lambda _=False, fn=fn: fn())
        r.addWidget(self.b_ant)
        r.addWidget(self.b_play)
        r.addWidget(self.b_sig)
        self.reaccion = Reaccion(self)
        for b in (self.b_ant, self.b_play, self.b_sig):
            self.reaccion.mirar(b)
        r.addStretch()
        ctr.addLayout(r)
        pr = QHBoxLayout()
        self.l_t0 = QLabel("0:00")
        self.l_t0.setObjectName("cs")
        self.prog = QSlider(Qt.Horizontal)
        self.prog.setEnabled(False)
        self.prog.setRange(0, 1000)
        self.prog.setFixedWidth(380)
        self.l_t1 = QLabel("0:00")
        self.l_t1.setObjectName("cs")
        pr.addWidget(self.l_t0)
        pr.addWidget(self.prog)
        pr.addWidget(self.l_t1)
        ctr.addLayout(pr)
        bh.addLayout(ctr)
        bh.addStretch()
        der = QVBoxLayout()
        der.setSpacing(2)
        der.addStretch()
        self.l_sigue = QLabel("")
        self.l_sigue.setObjectName("cs")
        self.l_sigue.setAlignment(Qt.AlignRight)
        self.l_sigue.setTextFormat(Qt.PlainText)
        der.addWidget(self.l_sigue)
        aj = QHBoxLayout()
        aj.addStretch()
        der.addLayout(aj)
        der.addStretch()
        bh.addLayout(der)
        self.djsw = QCheckBox(tr("Modo DJ"))
        self.djsw.setChecked(bool(self.dj.engine.dj_mode))
        self.djsw.toggled.connect(self._modo_dj)
        aj.addWidget(self.djsw)
        aj.addSpacing(12)
        ic_vol = QLabel()
        ic_vol.setPixmap(icono("volumen", 18, "dim").pixmap(18, 18))
        ic_vol.setToolTip(tr("Volumen"))
        aj.addWidget(ic_vol)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(int(round(max(0.0, min(1.0, float(self.dj.engine.volume))) * 100)))
        self.vol.setFixedWidth(120)
        self.vol.valueChanged.connect(lambda x: self.dj.set_volume(x / 100.0))
        aj.addWidget(self.vol)
        self.l_vol = QLabel(str(self.vol.value()))
        self.l_vol.setObjectName("cs")
        self.l_vol.setFixedWidth(26)
        self.vol.valueChanged.connect(lambda x: self.l_vol.setText(str(x)))
        aj.addWidget(self.l_vol)
        return bar

    def _modo_dj(self, v):
        self.dj.engine.dj_mode = bool(v)
        guardar_config(dj_mode=bool(v))
        self.dj.log(tr("Modo DJ: ") + (tr("mezcla automática") if v else tr("tema a tema")))

    def play_pausa(self):
        if not self.dj.playing:
            self.dj.play()
        else:
            self.dj.pause()

    def tic(self):
        dj = self.dj
        eng = dj.engine
        cur = eng.cur
        e = dj.now
        poner_icono(self.b_play, "pausa" if (dj.playing and not dj.paused) else "play", 22, "on")
        self._periodico()
        if cur is not None and e is not None:
            self.t_now.setText(e.title[:48])
            self.s_now.setText("%d BPM" % round(cur.t.info.bpm) + (tr("  ·  Género: ") + str(e.hint) if e.hint else ""))
            tot = len(cur.t.audio) / SR
            pos = min(cur.pos / SR, tot)
            self.prog.setValue(int(1000 * pos / tot) if tot else 0)
            self.l_t0.setText(fmt(pos))
            self.l_t1.setText(fmt(tot))
            self.setWindowTitle("%s · %s" % (e.title[:60], APP_NAME))
            v = e.vid
            if v and self.portadas.get(v) is not None:
                self.cov_now.set_pix(self.portadas.get(v))
            elif v:
                self.portadas.pedir([v])
        else:
            self.t_now.setText(tr("Nada sonando"))
            self.s_now.setText("")
            self.prog.setValue(0)
        nxt = eng.nxt
        self.l_sigue.setText(tr("Sigue: %s") % nxt.t.entry.title[:36] if (cur is not None and nxt is not None) else "")
        self.refrescar()

    def anterior(self):
        self.dj.prev_track()

    # ---- tareas periódicas
    def _periodico(self):
        dj = self.dj
        now = time.time()
        from . import dlg_invitados
        dlg_invitados.procesar_alertas(self)
        n = dlg_invitados.pendientes(dj)
        texto = "  " + tr("Invitados") + (" (%d)" % n if n else "")
        if self.navs["invitados"].text() != texto:
            self.navs["invitados"].setText(texto)
        if abs(self.vol.value() / 100.0 - dj.engine.volume) > 0.006:        # el celular también mueve el volumen
            self.vol.blockSignals(True)
            self.vol.setValue(int(round(dj.engine.volume * 100)))
            self.vol.blockSignals(False)
            self.l_vol.setText(str(self.vol.value()))
        if dj.genre_sel in self.generos and not self.genero.view().isVisible():
            self.genero.setCurrentIndex(self.generos.index(dj.genre_sel))
        if dj.stats_dirty and now - self._t_stats > 20:
            dj.stats_dirty, self._t_stats = False, now
            save_stats(dj.stats)
        if dj.guest_msg != self._msg_inv:                                   # mensaje cambiado desde el celular
            self._msg_inv = dj.guest_msg
            self.pag["invitados"].msg.setText(dj.guest_msg)
            guardar_config(guest_msg=dj.guest_msg)
        if now - self._t_estado > (8 if self.eco else 2):
            self._t_estado = now
            self.offline_refrescar()
            key, txt = dj.engine_label()
            poner_icono(self.b_motor, "ia" if key == "ia" else "config", 18, "acc" if key == "ia" else "dim")
            self.b_motor.setToolTip(txt)
        if (not self.fiesta.activo and self.tour is None and (self.dlg_repetidas is None or not self.dlg_repetidas.isVisible())
                and now - dj.dup_t > 3.0 and any(not x.get("asked") for x in dj.pending_dups())):
            from . import dlg_dups
            self.dlg_repetidas = dlg_dups.mostrar_repetidas(self)
        while dj.alerts:
            titulo, txt = dj.alerts.pop(0)
            QTimer.singleShot(0, lambda a=titulo, b=txt: QMessageBox.warning(self, a, b))

    # ---- al abrir
    def al_abrir(self, primera_vez, actualizado):
        from . import cfg_avanzado, cfg_biblioteca, dlg_novedades
        cfg = load_config()
        dj = self.dj
        self.ir("sonando" if primera_vez else "inicio")
        QTimer.singleShot(25000, dj.prefetch_pinned)
        if library.PORTABLE and library.resolve_root(cfg.get("music_root") or ""):
            guardar_config(setup_done=True)
        if primera_vez:
            pedir = not cfg.get("setup_done") and not cfg.get("music_root") and not library.PORTABLE
            armar = (lambda: QTimer.singleShot(300, lambda: cfg_biblioteca.Biblioteca(self).setup_library(True))) if pedir else None
            QTimer.singleShot(900, lambda: self.iniciar_tutorial(armar))
        QTimer.singleShot(300, lambda: dlg_novedades.al_abrir(self, primera_vez, actualizado))
        QTimer.singleShot(2500, lambda: dlg_novedades.mostrar_error_previo(self))
        # al abrir siempre se busca; mientras sigue abierto, cada pocas horas
        QTimer.singleShot(800, self.buscar_solo)
        self.reloj_upd = QTimer(self)
        self.reloj_upd.timeout.connect(self.buscar_solo)
        self.reloj_upd.start(cfg_avanzado.CADA_HORAS * 3600 * 1000)

    def buscar_solo(self):
        from . import cfg_avanzado
        if load_config().get("auto_update") and net.get_mode() not in ("saver", "offline"):
            cfg_avanzado.buscar_actualizaciones(self, False)

    def pintar_marco(self):
        dark = theme.THEME["name"] != "light"
        winframe.paint(_Hwnd(self), dark, "#0b0d12" if dark else "#e8ecf4", "#e9ecf2" if dark else "#141a28", colores()["acc"])


class _Hwnd:
    """Lo que winframe.paint necesita de una ventana: su identificador de Windows."""
    def __init__(self, w):
        self.w = w

    def update_idletasks(self):
        pass

    def winfo_id(self):
        return int(self.w.winId())


def run_qt(seguro=False, splash=None):
    import sys
    from PySide6.QtWidgets import QApplication
    from ..config import load_config, CONFIG_PATH
    from ..core import DJ
    from ..icon import ico_path
    from .cfg_estado import aplicar_config
    from .estilo import cargar_fuentes, qss
    from .. import i18n
    from . import arranque
    primera = not os.path.exists(CONFIG_PATH)
    cfg = load_config()
    i18n.set_lang(cfg["lang"] or i18n.system_lang())     # antes de armar cualquier texto
    theme.set_theme(cfg["theme"])
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        app.setWindowIcon(QIcon(ico_path()))
    except Exception:
        pass
    app.setStyle("Fusion")
    cargar_fuentes()
    app.setStyleSheet(qss(colores()))
    dj = DJ()
    aplicar_config(dj, cfg)
    w = Ventana(dj)
    maximizar = w.restaurar_geometria()
    w.showMaximized() if maximizar else w.show()
    if splash is not None:
        splash.close()
    w.pintar_marco()
    QTimer.singleShot(1500, arranque.abierta)
    if seguro:
        w.aviso(tr("La vez pasada la interfaz no llegó a abrir: arranqué en modo seguro (dibujo por software)."), 12000)
    w.al_abrir(primera, "--updated" in sys.argv)
    return app.exec()
