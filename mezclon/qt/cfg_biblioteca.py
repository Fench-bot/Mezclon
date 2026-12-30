"""Pestaña Biblioteca y caché: guardado de música, grabación de sets, descargas temporales, carpeta «Mi música» y exportar a un pendrive."""
import os
import sys
import tempfile
import threading

from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout)

from .. import library
from ..biblioteca import LIMITS_GB
from ..config import CONFIG_PATH, load_config
from ..i18n import tr
from ..media import QUALITIES, cache_size, clear_cache, human
from ..stats import STATS_PATH
from .cfg_base import Desc, PaginaScroll, Progreso, _dlg, carpeta, confirmar, elegir, error, info
from .cfg_estado import guardar


class Biblioteca:
    """Estado y acciones de «Mi música» (la carpeta con una subcarpeta por género)."""
    def __init__(self, v):
        self.v, self.dj = v, v.dj
        cfg = load_config()
        self.root, self.done = cfg["music_root"], cfg["setup_done"]
        self.lbl = None

    def refrescar(self):
        if self.lbl is None:
            return
        r = library.resolve_root(self.root)
        self.lbl.setText(tr("Todavía no elegiste una carpeta de música.") if r is None else "%s\n%s" % (r, tr("%d canciones") % library.count_audio(r)))

    def set_root(self, path):
        self.root, self.done = path, True
        guardar(self.dj, music_root=path, setup_done=True)
        self.refrescar()

    def marcar_hecho(self):
        self.done = True
        guardar(self.dj, setup_done=True)

    def default_parent(self):
        if library.PORTABLE:
            return os.path.dirname(library.APP_DIR)
        m = os.path.join(os.path.expanduser("~"), "Music")
        return m if os.path.isdir(m) else os.path.expanduser("~")

    def setup_library(self, first=False):
        """Arma (o encuentra) la carpeta de música. True si quedó una carpeta elegida."""
        v = self.v
        found = library.find_libraries()
        parent = self.default_parent()
        title = tr("¡Bienvenido a Mezclón!") if first else tr("Tu música")
        if found:
            c = elegir(v, title, tr("Encontré una carpeta de música en:\n%s\n\n¿Querés usarla?") % found[0],
                       [tr("Usar esa carpeta"), tr("Crear una nueva"), tr("Más tarde")])
            if c == 0:
                self.set_root(found[0])
                return True
            if c != 1:
                self.marcar_hecho()
                return False
        while True:
            c = elegir(v, title, tr("Voy a crear una carpeta «%s» con una subcarpeta por cada género (Bachata, Cumbia, Rock…). "
                                    "Ponés tus canciones en la carpeta que corresponda y Mezclón detecta el género solo.\n\n"
                                    "Se crea dentro de:\n%s") % (library.MUSIC_NAME, parent),
                       [tr("Crear carpetas"), tr("Elegir otra ubicación…"), tr("Más tarde")])
            if c == 1:
                d = carpeta(v, tr("¿Dónde la creo?"), parent)
                if d:
                    parent = d
                continue
            if c != 0:
                self.marcar_hecho()
                return False
            break
        try:
            r = library.create_structure(parent)
        except OSError as ex:
            error(v, tr("Mi música"), tr("No pude crear las carpetas: %s") % ex)
            return False
        self.set_root(r)
        self.dj.log(tr("Carpeta de música creada: %s") % r)
        if confirmar(v, tr("Mi música"), tr("Listo: creé las carpetas en\n%s\n\n¿Querés abrirla ahora para poner tus canciones?") % r):
            library.open_folder(r)
        return True

    def cargar(self):
        """«Mi música»: agrega a la lista todo lo de la carpeta de música (el género sale del nombre de cada subcarpeta)."""
        dj = self.dj
        r = library.resolve_root(self.root)
        if r is None:
            if self.root:
                info(self.v, tr("Mi música"), tr("No encuentro tu carpeta de música (%s). Si está en un pendrive, conectalo; "
                                                 "si no, te ayudo a encontrarla o a armar una nueva.") % self.root)
            if not self.setup_library():
                return
            r = library.resolve_root(self.root)
            if r is None:
                return
        elif r != self.root:
            self.set_root(r)

        def work():
            n, sk = dj.add_folder(r)
            dj.log(dj._summary(n, sk) if n or sk else tr("La carpeta de música está vacía: poné canciones en la carpeta de su género."))
        threading.Thread(target=work, daemon=True).start()

    def elegir_otra(self):
        d = carpeta(self.v, tr("Elegí tu carpeta de música"), self.root or self.default_parent())
        if d:
            self.set_root(d)

    def crear(self):
        d = carpeta(self.v, tr("¿Dónde creo la carpeta de música?"), self.default_parent())
        if not d:
            return
        try:
            self.set_root(library.create_structure(d))
        except OSError as ex:
            error(self.v, tr("Mi música"), tr("No pude crear las carpetas: %s") % ex)

    def abrir(self):
        r = library.resolve_root(self.root)
        if r is None or not library.open_folder(r):
            info(self.v, tr("Mi música"), tr("Todavía no hay una carpeta de música para abrir."))

    def exportar(self):
        """Ventana «Exportar a un pendrive»."""
        v, dj = self.v, self.dj
        d = _dlg(v, tr("Exportar a un pendrive"))
        lay = QVBoxLayout(d)
        lay.setContentsMargins(18, 18, 18, 18)
        h = QLabel(tr("Exportar a un pendrive"))
        h.setObjectName("h2")
        lay.addWidget(h)
        lay.addWidget(Desc(tr("Elegí la unidad del pendrive (por ejemplo E:\\) y qué querés llevarte.")))
        roots = [x for x in library.drive_roots() if not library.PORTABLE or os.path.normcase(x) != os.path.normcase(os.path.splitdrive(library.APP_DIR)[0] + os.sep)]
        dest = QLineEdit(roots[-1] if roots else "")
        dest.setMinimumWidth(420)
        fila = QHBoxLayout()
        fila.addWidget(dest, 1)
        el = QPushButton(tr("Elegir…"))
        el.setObjectName("sec")
        el.clicked.connect(lambda _=False: dest.setText(carpeta(d, tr("Elegí la unidad del pendrive")) or dest.text()))
        fila.addWidget(el)
        lay.addLayout(fila)
        frozen = getattr(sys, "frozen", False)
        c_prog = QCheckBox(tr("El programa completo (carpeta «Mezclon»): andá a cualquier compu y abrilo desde el pendrive"))
        c_prog.setChecked(frozen)
        lay.addSpacing(8)
        lay.addWidget(c_prog)
        if not frozen:
            c_prog.setEnabled(False)
            lay.addWidget(Desc(tr("Solo disponible con el programa instalado (Mezclon.exe)."), True))
        c_conf = QCheckBox(tr("Mi configuración y mis minutos (viajan con el programa)"))
        c_conf.setChecked(True)
        lay.addWidget(c_conf)
        c_mus = QCheckBox(tr("Una carpeta «%s» con una subcarpeta por género, afuera de la del programa") % library.MUSIC_NAME)
        c_mus.setChecked(True)
        lay.addWidget(c_mus)
        cur = library.resolve_root(self.root)
        c_copy = QCheckBox(tr("Copiar también las canciones de mi carpeta de música actual"))
        c_copy.setEnabled(cur is not None)
        lay.addWidget(c_copy)
        lay.addWidget(Desc(tr("Si en la otra compu ya está Mezclón instalado, alcanza con la carpeta de música: ahí tocás «Mi música» y la encuentra sola.")))
        fb = QHBoxLayout()
        ok = QPushButton(tr("Exportar"))
        ok.setObjectName("prim")
        ca = QPushButton(tr("Cancelar"))
        ca.setObjectName("sec")
        ca.clicked.connect(d.reject)
        fb.addWidget(ok)
        fb.addStretch()
        fb.addWidget(ca)
        lay.addLayout(fb)

        def go():
            dd = dest.text().strip()
            if not dd or not os.path.isdir(dd):
                return info(d, tr("Exportar"), tr("Elegí la unidad o carpeta de destino."))
            if not (c_prog.isChecked() or c_mus.isChecked()):
                return info(d, tr("Exportar"), tr("Marcá al menos una cosa para llevarte."))
            files = []
            if c_prog.isChecked() and c_conf.isChecked():
                files = library.portable_config_files(CONFIG_PATH, STATS_PATH, tempfile.mkdtemp())
            opts = dict(program=c_prog.isChecked(), music=c_mus.isChecked(), copy_music=c_copy.isChecked())
            d.accept()
            pw = Progreso(v, tr("Exportando al pendrive"), tr("Mezclón copia solo lo que marcaste al destino que elegiste. No toca nada más. No cierres esta ventana."),
                          tr("No se pudo exportar: %s"))

            def fin(r):
                if r["ok"]:
                    extra = []
                    if r.get("program"):
                        extra.append(tr("Programa: %s") % r["program"])
                    if r.get("music"):
                        extra.append(tr("Música: %s") % r["music"])
                    pw.done(tr("Listo. %d archivos copiados.") % r["copied"] + ("\n" + "\n".join(extra) if extra else ""))
                    dj.log(tr("Exportado a %s") % dd)
                else:
                    pw.fail("; ".join(r["errors"][:3]))
            library.export_async(dd, music_root=cur, config_files=files, progress=lambda fr, t: pw.set(fr, t), done=fin, **opts)
            pw.exec()
        ok.clicked.connect(lambda _=False: go())
        d.exec()


def construir(v):
    dj = v.dj
    cfg = load_config()
    pg = PaginaScroll()
    bib = Biblioteca(v)
    pg.bib = bib
    estado = {"dir": cfg["save_dir"], "ask": cfg["ask_dir"]}

    s = pg.seccion(tr("Guardado de música"))
    s.etiqueta(tr("Carpeta para guardar la música descargada:"))
    dirlbl = s.texto(estado["dir"])

    def cambiar_dir():
        d = carpeta(v, tr("Carpeta para guardar la música"), estado["dir"])
        if d:
            estado["dir"] = d
            dj.rec_dir = os.path.join(d, "Sets")
            dirlbl.setText(d)
            guardar(dj, save_dir=d)
    s.boton(tr("Cambiar carpeta…"), cambiar_dir)
    s.etiqueta(tr("Calidad de las canciones guardadas:"))
    qk = list(QUALITIES)

    def on_q(i):
        dj.save_quality = qk[i]
        guardar(dj)
    s.combo([tr(QUALITIES[k][0]) for k in qk], qk.index(dj.save_quality), on_q, 380)
    s.texto(tr("Se guarda solo el audio (sin video). Si el original ya pesa menos, se copia tal cual."))

    def on_arec(x):
        dj.auto_rec = x
        guardar(dj)

    def on_ask(x):
        estado["ask"] = x
        guardar(dj, ask_dir=x)
    s.opcion(tr("Grabar cada set automáticamente"),
             tr("Al apretar Iniciar empieza a grabar la mezcla en un mp3 (más una lista de temas), dentro de la carpeta «Sets» de arriba. "
                "También se puede grabar a mano con el botón «Grabar»."), dj.auto_rec, on_arec)
    s.opcion(tr("Preguntar la carpeta cada vez que guardo"),
             tr("Apagado = «Guardar selección» y «Guardar todo» usan siempre la carpeta de arriba, sin preguntar."), estado["ask"], on_ask)
    s.etiqueta(tr("Espacio máximo para descargas temporales:"))
    cache_lbl = Desc("")

    def refrescar_cache():
        tot, n = cache_size(dj.library_keep())
        cache_lbl.setText(tr("Descargas temporales de YouTube: %s (%d archivos que no están en la lista)") % (human(tot), n))

    def on_gb(i):
        dj.cache_gb = LIMITS_GB[i]
        guardar(dj)
        dj.trim_cache()
        refrescar_cache()
    s.combo([(("%d GB" % g) if g else tr("Sin límite")) for g in LIMITS_GB], LIMITS_GB.index(dj.cache_gb), on_gb, 160)
    s.lay.addWidget(cache_lbl)

    def vaciar():
        freed = clear_cache(dj.library_keep())
        refrescar_cache()
        dj.log(tr("Descargas temporales vaciadas: %s liberados") % human(freed))
    s.boton(tr("Vaciar descargas temporales"), vaciar)
    pg.refrescar_cache = refrescar_cache
    pg.al_mostrar = refrescar_cache
    refrescar_cache()

    m = pg.seccion(tr("Carpeta de música"))
    m.texto(tr("Una carpeta con una subcarpeta por género: ponés las canciones donde corresponda y «Mi música» las carga todas, con el género de cada carpeta."))
    bib.lbl = m.etiqueta("")
    for t, cb in ((tr("Cargar mi música ahora"), bib.cargar), (tr("Abrir la carpeta"), bib.abrir),
                  (tr("Elegir otra carpeta…"), bib.elegir_otra), (tr("Crear las carpetas de géneros…"), bib.crear)):
        m.boton(t, cb)
    bib.refrescar()

    p = pg.seccion(tr("Pendrive"))
    p.texto(tr("Llevate todo a otra compu: el programa completo en un pendrive (funciona sin instalar nada y no deja rastros), "
               "y la carpeta de música aparte, por si en esa compu ya tenés Mezclón."))
    p.boton(tr("Exportar a un pendrive…"), bib.exportar)
    if library.PORTABLE:
        p.texto(tr("Modo portátil: la configuración y las descargas se guardan en este pendrive."))
    pg.cerrar()
    return pg
