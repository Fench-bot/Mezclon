"""Pestaña Avanzado: internet y datos, sesión de YouTube, actualizaciones, restaurar valores y «Acerca de» (con diagnóstico exportable)."""
import os
import threading
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import diag, net
from ..config import load_config
from ..i18n import tr
from ..icon import ICON_PNG
from ..legal import license_line, license_status
from ..movil import MOVIL_URL, QR_PNG
from ..stats import save_stats
from ..updater import (GITHUB_REPO, can_self_install, describe_updates, find_updates, prepare_updates, restart_program,
                       verify_copy, ytdlp_version)
from ..version import __version__
from .cfg_base import Desc, PaginaScroll, Progreso, _dlg, confirmar, en_ui, error, info
from .cfg_estado import guardar
from .estilo import colores

NET_KEYS = ["auto", "normal", "saver", "offline"]
COOKIE_KEYS = ["", "firefox", "chrome", "edge", "brave", "file"]


CADA_HORAS = 3


def buscar_actualizaciones(v, manual=False):
    """Busca versiones estables nuevas en segundo plano; si hay, pregunta. Sirve también para la búsqueda automática al abrir."""
    dj = v.dj
    if manual:
        dj.log(tr("Buscando actualizaciones..."))

    def trabajo():
        u = find_updates()
        if not u["errors"]:
            en_ui(lambda: guardar(dj, last_check=time.time()))     # solo cuenta como revisado si no falló
        en_ui(lambda: preguntar(v, u, manual))
    threading.Thread(target=trabajo, daemon=True).start()


def preguntar(v, u, manual):
    dj = v.dj
    lineas = describe_updates(u)
    if not lineas:
        if manual:
            dj.log(tr("Todo al día") + (tr(" (no pude revisar: %s)") % "; ".join(u["errors"]) if u["errors"] else ""))
        return
    if not manual:
        clave = "\n".join(lineas)
        if clave == getattr(v, "_upd_ofrecida", None):
            return                                  # ya se ofreció en esta sesión
        if dj.playing or v.fiesta.activo:
            v.aviso(tr("Hay una actualización: cuando frenes la música, andá a Configuración > Avanzado > Buscar actualizaciones."), 9000)
            return                                  # no se interrumpe la música con una ventana
        v._upd_ofrecida = clave
    if u["app"] and not can_self_install():
        dj.log(tr("Hay una versión nueva de Mezclón (%s): %s") % (u["app"][0], u["app"][2] or "GitHub"))
        u = dict(u, app=None)
        lineas = describe_updates(u)
        if not lineas:
            return
    if not confirmar(v, tr("Actualizar Mezclón"), tr("Hay versiones estables nuevas:\n\n  • ") + "\n  • ".join(lineas) +
                     tr("\n\n¿Actualizar ahora? El programa se va a reiniciar y la música se corta.")):
        dj.log(tr("Actualización pospuesta"))
        return
    dj.log(tr("Actualizando..."))
    pw = Progreso(v, tr("Actualizando programa") if u["app"] else tr("Actualizando librerías"),
                  tr("Mezclón solo copia los archivos nuevos del programa y se vuelve a abrir solo. No instala nada más ni toca tus archivos. No cierres esta ventana."))

    def trabajo():
        try:
            stage = prepare_updates(u, lambda m: en_ui(lambda: dj.log(m)), lambda f, t: pw.set(f, t))
        except Exception as ex:
            msg = str(ex)[:160]
            en_ui(lambda: dj.log(tr("No se pudo actualizar: ") + msg))
            pw.fail(msg)
            return
        pw.set(1.0, tr("Listo, reiniciando..."))
        en_ui(lambda: QTimer.singleShot(600, lambda: terminar(v, stage)))     # un QTimer desde este hilo nunca dispara
    threading.Thread(target=trabajo, daemon=True).start()
    pw.exec()


def terminar(v, stage):
    v.dj.log(tr("Listo, reiniciando..."))
    try:
        v.recordar_geometria()
        v.dj.stop()
        save_stats(v.dj.stats)
    except Exception:
        pass                                  # pase lo que pase, hay que reiniciar
    restart_program(stage)
    salir()


def salir():
    """Cierra el programa de verdad. QApplication.quit() no alcanza: Qt primero intenta cerrar las ventanas, la barra de
    progreso no se deja y entonces no sale; el instalador queda esperando para siempre."""
    vigia = threading.Timer(8, os._exit, [0])     # por si una descarga en curso traba el cierre normal
    vigia.daemon = True
    vigia.start()
    QApplication.exit(0)


def mostrar_acerca(v):
    """Ventana «Acerca de»: versión, licencia, verificación de la copia, Mezclón Móvil y diagnóstico exportable."""
    dj = v.dj
    c = colores()
    d = _dlg(v, tr("Acerca de"))
    lay = QVBoxLayout(d)
    lay.setContentsMargins(26, 18, 26, 18)
    lay.setSpacing(6)
    pm = QPixmap()
    pm.loadFromData(__import__("base64").b64decode(ICON_PNG))
    logo = QLabel()
    logo.setPixmap(pm.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    logo.setAlignment(Qt.AlignCenter)
    lay.addWidget(logo)
    nombre = QLabel("<span style='font-size:26px'>Mezcl<span style='color:%s'>ó</span><span style='color:%s'>n</span></span>" % (c["acc"], c["acc2"]))
    nombre.setAlignment(Qt.AlignCenter)
    lay.addWidget(nombre)
    for t, estilo in ((tr("El DJ que mezcla solo"), "color:%s" % c["dim"]), (tr("Versión %s") % __version__, ""),
                      (tr("Creado por Nzzo"), "font-weight:700;color:%s" % c["acc"]),
                      (tr("© 2026 Nzzo · Licencia PolyForm Noncommercial 1.0.0\nUso no comercial."), "color:%s" % c["dim"]),
                      (license_line(), "color:%s" % (c["dim"] if license_status()[0] == "ok" else "#ff8a8a"))):
        l = QLabel(t)
        l.setStyleSheet(estilo)
        l.setAlignment(Qt.AlignCenter)
        l.setWordWrap(True)
        l.setMaximumWidth(380)
        lay.addWidget(l, 0, Qt.AlignHCenter)
    verl = QLabel("")
    verl.setAlignment(Qt.AlignCenter)
    verl.setWordWrap(True)
    verl.setMaximumWidth(380)
    lay.addWidget(verl, 0, Qt.AlignHCenter)

    fila_m = QHBoxLayout()
    qr = QLabel()
    q = QPixmap()
    q.loadFromData(__import__("base64").b64decode(QR_PNG))
    qr.setPixmap(q.scaled(110, 110, Qt.KeepAspectRatio, Qt.FastTransformation))
    fila_m.addWidget(qr)
    col = QVBoxLayout()
    t = QLabel(tr("Mezclón Móvil (prueba)"))
    t.setStyleSheet("font-weight:700;color:%s" % c["acc"])
    col.addWidget(t)
    col.addWidget(Desc(tr("Mezcla tu música en el celular, sin internet. Escaneá el QR o abrí el enlace desde el teléfono y agregalo a la pantalla de inicio.")))
    bm = QHBoxLayout()
    abrir = QPushButton(tr("Abrir"))
    abrir.setObjectName("sec")
    abrir.clicked.connect(lambda _=False: __import__("webbrowser").open(MOVIL_URL))
    copiar = QPushButton(tr("Copiar enlace"))
    copiar.setObjectName("sec")

    def copiar_():
        QApplication.clipboard().setText(MOVIL_URL)
        copiar.setText(tr("¡Copiado!"))
        QTimer.singleShot(1600, lambda: copiar.setText(tr("Copiar enlace")))
    copiar.clicked.connect(lambda _=False: copiar_())
    bm.addWidget(abrir)
    bm.addWidget(copiar)
    bm.addStretch()
    col.addLayout(bm)
    fila_m.addLayout(col, 1)
    lay.addSpacing(6)
    lay.addLayout(fila_m)

    def verificar():
        verl.setText(tr("Verificando…"))

        def trabajo():
            st, txt = verify_copy()
            col_ = {"ok": c["acc"], "mal": "#ff8a8a", "na": c["dim"]}[st]
            en_ui(lambda: (verl.setText(txt), verl.setStyleSheet("color:%s" % col_)))
        threading.Thread(target=trabajo, daemon=True).start()

    def exportar_diag():
        path, _ = QFileDialog.getSaveFileName(d, tr("Exportar diagnóstico"), "Mezclon-diagnostico-%s.zip" % time.strftime("%Y%m%d-%H%M"),
                                              tr("Archivo zip") + " (*.zip)")
        if not path:
            return
        try:
            diag.export(path, dj)
            info(d, tr("Diagnóstico"), tr("Listo: guardé el diagnóstico en %s. No incluye cookies, carpetas personales ni el mensaje a invitados.") % path)
        except Exception as ex:
            error(d, tr("Diagnóstico"), tr("No pude guardar el diagnóstico: %s") % ex)

    def tutorial():
        d.accept()
        if hasattr(v, "iniciar_tutorial"):
            QTimer.singleShot(300, v.iniciar_tutorial)
    bt = QHBoxLayout()
    for texto, cb in ((tr("Verificar esta copia"), verificar), (tr("Ver tutorial"), tutorial),
                      (tr("Página del proyecto"), lambda: __import__("webbrowser").open("https://github.com/" + GITHUB_REPO)),
                      (tr("Exportar diagnóstico"), exportar_diag)):
        b = QPushButton(texto)
        b.setObjectName("sec")
        b.clicked.connect(lambda _=False, cb=cb: cb())
        bt.addWidget(b)
    lay.addSpacing(6)
    lay.addLayout(bt)
    cerrar = QPushButton(tr("Cerrar"))
    cerrar.setObjectName("prim")
    cerrar.clicked.connect(d.accept)
    lay.addWidget(cerrar, 0, Qt.AlignHCenter)
    d.exec()


def construir(v, restaurar=None):
    dj = v.dj
    cfg = load_config()
    pg = PaginaScroll()

    ng = pg.seccion(tr("Internet y datos"))
    ng.etiqueta(tr("Uso de internet:"))
    nlbl = Desc("")
    nlbl.setStyleSheet("font-size: 13px; color: %s;" % colores()["acc2"])

    def refrescar_red():
        k, ok = net.kbps(), net.internet_ok()
        partes = []
        if ok is False:
            partes.append(tr("Sin internet por ahora: sigue sonando lo que ya está en la lista."))
        if k is not None:
            partes.append(tr("Velocidad de bajada medida: %.1f Mbit/s.") % (k / 1000.0))
        partes.append(tr("Ahorro de datos: activo.") if net.slow() else tr("Ahorro de datos: apagado."))
        nlbl.setText(" ".join(partes))

    def on_net(i):
        net.set_mode(NET_KEYS[i])
        guardar(dj)
        refrescar_red()
        if hasattr(v, "offline_refrescar"):
            v.offline_refrescar()
        threading.Thread(target=dj.offline_check, daemon=True).start()
    pg.net = ng.combo([tr("Automático (recomendado)"), tr("Normal"), tr("Ahorro de datos"), tr("Sin internet (solo música ya bajada)")],
                      NET_KEYS.index(net.get_mode()), on_net, 340)
    ng.lay.addWidget(nlbl)
    ng.texto(tr("Automático mide tu conexión: si es lenta (wifi malo, internet por antena), baja versiones livianas de las canciones de a una "
                "y simplifica las búsquedas de los invitados. Ahorro de datos lo deja siempre así y no busca actualizaciones solo. "
                "Sin internet no hace ninguna conexión: suena lo que ya está en la compu o bajado, y los invitados piden temas de la lista. "
                "Si falta internet, el modo Automático también pasa a Sin internet solo. Con ahorro las canciones que guardes pueden tener menos calidad."))
    timer = QTimer(pg)
    timer.timeout.connect(refrescar_red)
    timer.start(3000)
    refrescar_red()
    pg.al_mostrar = refrescar_red

    ng.espacio(8)
    ng.etiqueta(tr("Sesión de YouTube (para playlists privadas o cuando YouTube pide verificar que no sos un robot):"))
    cur = net.get_cookies()

    def indice_cookies():
        c = net.get_cookies()
        return 5 if c.startswith("file:") else (COOKIE_KEYS.index(c) if c in COOKIE_KEYS else 0)

    def on_cookies(i):
        k = COOKIE_KEYS[i]
        if k == "file":
            p, _ = QFileDialog.getOpenFileName(v, tr("Elegí tu archivo cookies.txt"), "", "cookies.txt (*.txt);;* (*.*)")
            if not p:
                cb.setCurrentIndex(indice_cookies())
                return
            k = "file:" + p
        net.set_cookies(k)
        guardar(dj)
    cb = ng.combo([tr("No usar (recomendado)"), "Firefox", "Chrome", "Edge", "Brave", tr("Un archivo cookies.txt…")], indice_cookies(), on_cookies, 300)
    pg.cookies = cb
    ng.texto(tr("Mezclón usa tu sesión solo en esta compu para hablar con YouTube; no la guarda ni la envía a ningún otro lado. "
                "Firefox es la opción más confiable; en Chrome y Edge puede fallar. Si no se puede leer, sigue sin ella."))

    u = pg.seccion(tr("Actualizaciones"))
    u.opcion(tr("Buscar actualizaciones automáticamente"),
             tr("Al abrir, busca versiones estables nuevas (nunca betas) de las librerías y de Mezclón. Si hay, te pregunta y se reinicia."),
             cfg["auto_update"], lambda x: guardar(dj, auto_update=bool(x)))
    u.texto(tr("Mezclón %s · yt-dlp %s") % (__version__, ytdlp_version()))
    u.boton(tr("Buscar actualizaciones ahora"), lambda: buscar_actualizaciones(v, True))
    u.boton(tr("Restaurar valores originales"), lambda: restaurar() if restaurar else None)

    a = pg.seccion(tr("Acerca de"))
    a.texto(tr("Versión %s") % __version__ + " · " + tr("Creado por Nzzo"))
    a.boton(tr("Acerca de"), lambda: mostrar_acerca(v))
    pg.cerrar()
    return pg
