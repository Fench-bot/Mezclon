"""Diálogos de «Agregar música»: link o playlist de YouTube, archivos, carpeta, Mi música y lista compartida.
Lo de YouTube siempre pregunta a qué lista va; los archivos de la compu van a Sonando (las listas guardan solo temas de YouTube)."""
import hashlib
import os
import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QMenu, QMessageBox)

from . import dlg_celular
from .. import compartir, library
from ..core import URL_RE
from ..media import playlist_kind
from ..config import load_config
from ..constants import DATA_DIR
from ..i18n import tr
from ..profiles import AUDIO_EXT, genre_label, guess_genre


def _botones(dlg, texto_ok, ok_slot):
    fila = QHBoxLayout()
    fila.addStretch()
    cancel = QPushButton(tr("Cancelar"))
    cancel.setObjectName("sec")
    cancel.clicked.connect(dlg.reject)
    ok = QPushButton(texto_ok)
    ok.setObjectName("prim")
    ok.clicked.connect(ok_slot)
    ok.setDefault(True)
    fila.addWidget(cancel)
    fila.addWidget(ok)
    return fila, ok


class PedirLista(QDialog):
    """Pregunta a qué lista va lo que se agrega: una existente o una nueva."""
    def __init__(self, parent, dj, pregunta, preset=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Elegí una lista"))
        self.setMinimumWidth(420)
        self.resultado = None
        names = dj.listas.names()
        lay = QVBoxLayout(self)
        q = QLabel(pregunta)
        q.setWordWrap(True)
        lay.addWidget(q)
        self.combo = None
        if names:
            self.combo = QComboBox()
            self.combo.addItems(names)
            if preset in names:
                self.combo.setCurrentText(preset)
            lay.addWidget(self.combo)
        lay.addWidget(QLabel(tr("O creá una nueva:") if names else tr("Nombre de la lista nueva:")))
        self.nuevo = QLineEdit()
        self.nuevo.setFixedHeight(36)
        self.nuevo.returnPressed.connect(self.aceptar)
        lay.addWidget(self.nuevo)
        fila, _ok = _botones(self, tr("Aceptar"), self.aceptar)
        lay.addLayout(fila)

    def aceptar(self):
        n = " ".join(self.nuevo.text().split())[:60] or (self.combo.currentText() if self.combo is not None else "")
        if n:
            self.resultado = n
            self.accept()


def pedir_lista(parent, dj, pregunta, preset=None):
    """Devuelve el nombre de la lista elegida o None si cancela."""
    d = PedirLista(parent, dj, pregunta, preset)
    return d.resultado if d.exec() == QDialog.Accepted else None


class DialogoLink(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Link o playlist de YouTube"))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("Pegá uno o varios links (uno por línea):")))
        self.caja = QPlainTextEdit()
        self.caja.setFixedHeight(120)
        lay.addWidget(self.caja)
        fila, _ok = _botones(self, tr("Siguiente"), self.accept)
        lay.addLayout(fila)

    def texto(self):
        return self.caja.toPlainText().strip()


class DialogoCompartida(QDialog):
    """Pegar un código de lista compartida y agregarla a la Biblioteca."""
    def __init__(self, parent, dj, prefill=""):
        super().__init__(parent)
        self.dj, self.dato, self.nombre_creado = dj, None, None
        self.setWindowTitle(tr("Lista compartida"))
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("Pegá acá el código que te pasó tu amigo:")))
        self.caja = QPlainTextEdit()
        self.caja.setFixedHeight(110)
        self.caja.textChanged.connect(self.revisar)
        lay.addWidget(self.caja)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        fila, self.ok = _botones(self, tr("Importar lista"), self.importar)
        self.ok.setEnabled(False)
        lay.addLayout(fila)
        if prefill:
            self.caja.setPlainText(prefill)

    def revisar(self):
        txt = self.caja.toPlainText().strip()
        self.dato = None
        self.ok.setEnabled(False)
        if not txt:
            return self.info.setText("")
        try:
            d = compartir.decodificar(txt)
        except ValueError as ex:
            return self.info.setText(str(ex))
        self.dato = d
        self.info.setText(tr("«%s»: %d temas. Se bajan y se analizan en tu compu cuando los toques.") % (d["nombre"], len(d["temas"])))
        self.ok.setEnabled(True)

    def importar(self):
        d, dj = self.dato, self.dj
        if not d:
            return
        nombre, i = d["nombre"], 2
        while nombre in dj.listas.items:
            nombre, i = "%s (%d)" % (d["nombre"], i), i + 1
        for v, t in d["temas"]:
            dj.bib.upsert(v, t)
        n = dj.listas.put(nombre, [v for v, _ in d["temas"]])
        cov = ""
        if d["portada"]:
            carpeta = os.path.join(DATA_DIR, "portadas")
            os.makedirs(carpeta, exist_ok=True)
            cov = os.path.join(carpeta, "lista_%s.jpg" % hashlib.md5(nombre.encode("utf-8")).hexdigest()[:10])
            with open(cov, "wb") as f:
                f.write(d["portada"])
        dj.listas.set_meta(n, desc=d["desc"], cover=cov)
        dj.log(tr("Lista compartida «%s» importada (%d temas)") % (n, len(d["temas"])))
        self.nombre_creado = n
        self.accept()


def importar_compartida(ventana, prefill=""):
    d = DialogoCompartida(ventana, ventana.dj, prefill)
    if d.exec() == QDialog.Accepted and d.nombre_creado:
        ventana.aviso(tr("Lista «%s» importada") % d.nombre_creado)
        ventana.refrescar()
        ventana.ir("biblioteca")
        bib = ventana.pag.get("biblioteca")
        if hasattr(bib, "mostrar_lista"):
            bib.mostrar_lista(d.nombre_creado)
        return d.nombre_creado
    return None


def agregar_link(ventana, texto=None, preset=None):
    dj = ventana.dj
    if texto is None:
        d = DialogoLink(ventana)
        if d.exec() != QDialog.Accepted:
            return None
        texto = d.texto()
    if not texto:
        return None
    if compartir.es_codigo(texto):
        return importar_compartida(ventana, texto)
    nombre = pedir_lista(ventana, dj, tr("¿A qué lista van estos temas?"), preset)
    if not nombre:
        return None
    whole = None
    urls = URL_RE.findall(texto)
    if len(urls) == 1 and playlist_kind(urls[0].rstrip(".,;)")) == "video_in_list":
        whole = QMessageBox.question(ventana, tr("Playlist"),
                                     tr("Ese video está dentro de una playlist.\n\n¿Querés agregar TODA la playlist?\n(No = solo ese video)")) == QMessageBox.Yes
    n = dj.add_links(texto, whole, to_list=nombre)
    ventana.aviso(tr("Agregando %d link(s) a «%s»") % (n, nombre))
    ventana.refrescar()
    return nombre


def agregar_archivos(ventana):
    filtro = tr("Audio/Video") + " (" + " ".join("*" + e for e in AUDIO_EXT) + ")"
    ps, _ = QFileDialog.getOpenFileNames(ventana, tr("Elegí canciones"), "", filtro)
    if ps:
        n, sk = ventana.dj.add_files(ps)
        ventana.dj.log(ventana.dj._summary(n, sk))
        ventana.aviso(ventana.dj._summary(n, sk))


def agregar_carpeta(ventana):
    d = QFileDialog.getExistingDirectory(ventana, tr("Elegí una carpeta de música"))
    if d:
        n, sk = ventana.dj.add_folder(d)
        g = guess_genre(os.path.basename(os.path.normpath(d)))
        msg = ventana.dj._summary(n, sk) + (tr(" · género: %s") % genre_label(g) if g else "")
        ventana.dj.log(msg)
        ventana.aviso(msg)


def mi_musica(ventana):
    """Agrega todo lo que haya en la carpeta «Mi música» (el género sale de cada subcarpeta)."""
    dj = ventana.dj
    raiz = library.resolve_root(load_config().get("music_root") or "")
    if raiz is None:
        ventana.aviso(tr("No encuentro tu carpeta de música. Elegila en Configuración > Biblioteca y caché."), 8000)
        return

    def work():
        n, sk = dj.add_folder(raiz)
        dj.log(dj._summary(n, sk) if n or sk else tr("La carpeta de música está vacía: poné canciones en la carpeta de su género."))
    threading.Thread(target=work, daemon=True).start()
    ventana.aviso(tr("Cargando tu carpeta de música…"))


def agregar_musica(ventana):
    """Menú de «Agregar música» junto al botón del menú lateral."""
    m = QMenu(ventana)
    for texto, fn in ((tr("Link o playlist de YouTube"), lambda: agregar_link(ventana)),
                      (tr("Archivos sueltos"), lambda: agregar_archivos(ventana)),
                      (tr("Carpeta"), lambda: agregar_carpeta(ventana)),
                      (tr("Mi música (carpeta de música)"), lambda: mi_musica(ventana)),
                      (tr("Lista compartida (código)"), lambda: importar_compartida(ventana)),
                      (tr("Lista recibida (archivo del celular)"), lambda: dlg_celular.recibir_archivo(ventana))):
        m.addAction(texto, fn)
    from PySide6.QtGui import QCursor
    m.exec(QCursor.pos())
