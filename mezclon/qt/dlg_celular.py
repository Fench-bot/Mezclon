"""«Pasar al celular» (QR en el Wi-Fi o archivo) y apertura de listas recibidas."""
import os
import shutil
import tempfile
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QLabel, QProgressBar

from .. import compartir, envio, guests, paquete
from ..constants import DATA_DIR
from ..i18n import tr
from ..media import download_youtube, safe_name
from .dlg_base import Dialogo, Puente, boton, etiqueta, qr_pixmap


def _mb(n):
    return "%d MB" % max(1, round(n / 1e6))


class PasarAlCelular(Dialogo):
    def __init__(self, ventana, nombre):
        super().__init__(ventana, tr("Pasar al celular"), 460)
        self.dj, self.nombre = ventana.dj, nombre
        self.vids = self.dj.listas.get(nombre)
        self.tmp = tempfile.mkdtemp(prefix="mz-envio-")
        self.ruta = os.path.join(self.tmp, "lista" + paquete.EXT)
        self.srv, self.listo, self._cancel = None, False, threading.Event()
        self.puente = Puente(self)
        self.cuerpo.addWidget(etiqueta(tr("El celular y la PC tienen que estar en el mismo Wi-Fi."), "dim", 410))
        self.info = etiqueta("%s · %d %s" % (nombre, len(self.vids), tr("temas")), "dim", 410)
        self.cuerpo.addWidget(self.info)
        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignCenter)
        self.qr.setMinimumHeight(230)
        self.cuerpo.addWidget(self.qr)
        self.direccion = etiqueta("", "dim", 410)
        self.direccion.setAlignment(Qt.AlignCenter)
        self.direccion.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.cuerpo.addWidget(self.direccion)
        self.estado = etiqueta(tr("Preparando canciones…"), None, 410)
        self.cuerpo.addWidget(self.estado)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setMaximum(max(1, len(self.vids)))
        self.cuerpo.addWidget(self.barra)
        self.b_guardar = boton(tr("Guardar como archivo…"), cb=self.guardar_archivo)
        self.b_guardar.setEnabled(False)
        self.botonera(self.b_guardar, boton(tr("Cerrar"), cb=self.accept), derecha=False)
        self.finished.connect(lambda _=0: self.cerrar())
        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self._bajadas)
        self.hilo = threading.Thread(target=self._preparar, daemon=True)
        self.hilo.start()

    def _portada(self):
        cov = self.dj.listas.info(self.nombre).get("cover") or ""
        return compartir._miniatura(cov, 320) if os.path.isfile(cov) else b""

    def _preparar(self):
        def ruta_de(v):
            p = self.dj.bib.cached_path(v)
            return p or download_youtube("https://www.youtube.com/watch?v=" + v, cancel=self._cancel.is_set)[0]
        temas = [((self.dj.bib.items.get(v) or {}).get("title") or v, v, lambda v=v: ruta_de(v)) for v in self.vids]

        def avance(i, n, t):
            self.puente.llamar.emit(lambda: (self.barra.setValue(i), self.estado.setText(
                tr("Preparando canciones: %d de %d") % (min(i + 1, n), n))))
        try:
            ok, malos = paquete.crear(self.ruta, self.nombre, self.dj.listas.info(self.nombre).get("desc") or "", temas,
                                      self._portada(), avance, self._cancel.is_set)
            self.puente.llamar.emit(lambda: self._listo(ok, malos))
        except Exception as ex:
            msg = str(ex)[:160]
            self.puente.llamar.emit(lambda: self.estado.setText(tr("No se pudo preparar la lista: %s") % msg))
        finally:
            if self._cancel.is_set():
                shutil.rmtree(self.tmp, ignore_errors=True)

    def _listo(self, ok, malos):
        if self._cancel.is_set():
            return
        self.listo = True
        detalle = "%d %s · %s" % (ok, tr("temas"), _mb(os.path.getsize(self.ruta)))
        self.info.setText("%s · %s" % (self.nombre, detalle))
        self.b_guardar.setEnabled(True)
        aviso = tr("\nNo entraron %d: %s") % (len(malos), ", ".join(m[:28] for m in malos[:3])) if malos else ""
        try:
            self.srv = envio.Envio(self.ruta, self.nombre, detalle)
            url = self.srv.start()
            self.qr.setPixmap(qr_pixmap(guests.qr_matrix(url), 230))
            self.direccion.setText(tr("Escaneá con la cámara del celular o escribí:") + "\n" + url)
            self.estado.setText(tr("Listo. Dejá esta ventana abierta hasta que termine la descarga.") + aviso)
            self.reloj.start(700)
        except Exception as ex:
            self.estado.setText(tr("No pude abrir el envío por Wi-Fi (%s). Usá «Guardar como archivo…».") % ex + aviso)

    def _bajadas(self):
        if self.srv and self.srv.descargas:
            self.estado.setText(tr("El celular ya descargó la lista. Abrila en Mezclón Móvil."))
            self.reloj.stop()

    def guardar_archivo(self):
        base = (safe_name(self.nombre) or "Lista") + paquete.EXT
        dst, _ = QFileDialog.getSaveFileName(self, tr("Guardar como archivo…"), os.path.join(os.path.expanduser("~"), base),
                                             tr("Lista de Mezclón") + " (*.mezclon)")
        if dst:
            try:
                shutil.copyfile(self.ruta, dst)
                self.estado.setText(tr("Archivo guardado."))
            except OSError as ex:
                self.estado.setText(tr("No se pudo guardar: %s") % ex)

    def cerrar(self):
        self._cancel.set()
        self.reloj.stop()
        if self.srv:
            self.srv.stop()
            self.srv = None
        if not self.hilo.is_alive():
            shutil.rmtree(self.tmp, ignore_errors=True)


def pasar_al_celular(ventana, nombre):
    if not ventana.dj.listas.get(nombre):
        return ventana.aviso(tr("Elegí una lista con temas."))
    d = PasarAlCelular(ventana, nombre)
    d.centrar()
    d.exec()


def recibir_archivo(ventana, ruta=None):
    """Abre un .mezclon: la lista queda en la Biblioteca y las canciones propias en la carpeta de música, cargadas en Sonando."""
    if not ruta:
        ruta, _ = QFileDialog.getOpenFileName(ventana, tr("Elegí la lista recibida"), "", tr("Lista de Mezclón") + " (*.mezclon)")
        if not ruta:
            return
    dj = ventana.dj
    puente = getattr(ventana, "_puente_cel", None) or Puente(ventana)
    ventana._puente_cel = puente
    ventana.aviso(tr("Abriendo la lista recibida…"))

    def work():
        try:
            from ..config import load_config
            base = os.path.join(load_config().get("save_dir") or os.path.join(os.path.expanduser("~"), "Music"), "Mezclón recibidas")
            r = paquete.recibir(ruta, dj.bib, dj.listas, base, os.path.join(DATA_DIR, "portadas"))
        except ValueError as ex:
            msg = str(ex)
            return puente.llamar.emit(lambda: ventana.aviso(msg, 9000))
        except Exception as ex:
            msg = tr("No pude abrir la lista: %s") % str(ex)[:120]
            return puente.llamar.emit(lambda: ventana.aviso(msg, 9000))

        def fin():
            partes = []
            if r["lista"]:
                partes.append(tr("«%s» quedó en la Biblioteca (%d temas)") % (r["lista"], r["yt"]))
            if r["archivos"]:
                dj.add_files(r["archivos"])
                partes.append(tr("%d canciones propias guardadas en «Mezclón recibidas» y cargadas en Sonando") % len(r["archivos"]))
            txt = " · ".join(partes)
            dj.log(txt)
            ventana.aviso(txt, 9000)
            ventana.refrescar()
        puente.llamar.emit(fin)
    threading.Thread(target=work, daemon=True).start()
