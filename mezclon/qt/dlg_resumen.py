"""Resumen de la noche (tarjetas para mirar y guardar como imagen), «Mis números» y grabación del set."""
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel, QLineEdit, QComboBox, QFileDialog, QMessageBox, QVBoxLayout, QWidget

from .. import wrapped
from ..config import load_config
from ..i18n import tr
from ..media import human
from ..profiles import genre_label
from ..stats import fmt_minutes
from ..util import fmt
from .dlg_base import Dialogo, boton, etiqueta, guardar_config, pil_a_pixmap


def _carpeta():
    d = load_config().get("save_dir") or ""
    return d if os.path.isdir(d) else os.path.expanduser("~")


# ---- textos editables antes de generar las tarjetas
def mostrar_textos(ventana, summ, despues=None):
    d = Dialogo(ventana, tr("Textos del resumen"), 460, modal=True)
    d.cuerpo.addWidget(etiqueta(tr("Cambiá lo que dice el resumen antes de generar las imágenes. Si dejás un campo vacío se usa el texto de siempre."), "dim", 440))
    nombres = {"auto": tr("Fiesta o juntada (automático)"), "solo": tr("Escuchando yo solo")}
    preset = summ.get("preset") or load_config().get("wr_preset", "auto")
    if preset not in nombres:
        preset = "auto"
    d.cuerpo.addWidget(QLabel(tr("Tipo de sesión")))
    combo = QComboBox()
    for k, v in nombres.items():
        combo.addItem(v, k)
    combo.setCurrentIndex(list(nombres).index(preset))
    d.cuerpo.addWidget(combo)
    etiquetas = {"title": tr("Título (portada y sello)"), "ticket": tr("Encabezado del ticket"),
                 "thanks": tr("Despedida del ticket"), "rhythm": tr("Frase del ritmo")}
    campos = {}
    base = wrapped.texts(dict(summ, preset=preset))
    for k in wrapped.TEXT_KEYS:
        d.cuerpo.addWidget(QLabel(etiquetas[k]))
        e = QLineEdit(base[k])
        e.setMaxLength(wrapped.TEXT_MAX[k])
        e.setFixedHeight(36)
        campos[k] = e
        d.cuerpo.addWidget(e)

    def restablecer():
        t = wrapped.texts(dict(summ, preset=combo.currentData(), texts={}))
        for k in wrapped.TEXT_KEYS:
            campos[k].setText(t[k])
    combo.currentIndexChanged.connect(lambda _=0: restablecer())

    def generar():
        k = combo.currentData()
        dflt = wrapped.texts(dict(summ, preset=k, texts={}))
        summ["preset"] = k
        summ["texts"] = {n: campos[n].text().strip() for n in wrapped.TEXT_KEYS
                         if campos[n].text().strip() and campos[n].text().strip() != dflt[n]}
        guardar_config(wr_preset=k)
        wrapped.save_last(summ)
        d.accept()
        if despues:
            despues()
    d.botonera(boton(tr("Generar tarjetas"), True, cb=generar), boton(tr("Restablecer"), cb=restablecer),
               boton(tr("Cancelar"), cb=d.reject))
    d.centrar()
    d.show()
    return d


# ---- tarjetas
def mostrar_tarjetas(ventana, summ):
    """Resumen de la sesión: tarjetas para mirar de a una y guardar como imagen."""
    d = Dialogo(ventana, tr("Resumen de la sesión"), 420, titulo_visible=False)
    try:
        tarjetas = wrapped.render_cards(summ)
    except Exception as ex:
        ventana.dj.log(tr("No pude dibujar las tarjetas (%s); muestro el resumen en texto") % ex)
        tarjetas = None
    if not tarjetas:
        lineas = [wrapped.texts(summ)["title"], "", tr("Música: %s") % wrapped.fmt_hm(summ["music"]), tr("Temas: %d") % summ["tracks"],
                  tr("Mezclas: %d") % summ["mixes"]]
        if summ.get("asked"):
            lineas.append(tr("Pedidos: %d") % summ["asked"]["total"])
        d.cuerpo.addWidget(QLabel("\n".join(lineas)))
        d.botonera(boton(tr("Cerrar"), cb=d.accept))
        d.centrar()
        d.show()
        return d
    alto = max(420, min(680, ventana.height() - 160))
    ancho = int(alto * wrapped.W / wrapped.H)
    pix = [pil_a_pixmap(c).scaled(ancho, alto, Qt.KeepAspectRatio, Qt.SmoothTransformation) for c in tarjetas]
    lab = QLabel()
    lab.setAlignment(Qt.AlignCenter)
    d.cuerpo.addWidget(lab)
    puntos = etiqueta("", "dim")
    puntos.setAlignment(Qt.AlignCenter)
    pos = {"i": 0}

    def ver(i):
        pos["i"] = i % len(tarjetas)
        lab.setPixmap(pix[pos["i"]])
        puntos.setText("  ".join("●" if k == pos["i"] else "○" for k in range(len(tarjetas))))
    d.cuerpo.addWidget(puntos)
    d.botonera(boton("◀", cb=lambda: ver(pos["i"] - 1)), boton("▶", cb=lambda: ver(pos["i"] + 1)))
    base = "Mezclon-resumen-%s" % summ["date"]

    def guardar(cual):
        img = tarjetas[pos["i"]] if cual == "una" else wrapped.join_cards(tarjetas)
        nombre = base + ("-%d" % (pos["i"] + 1) if cual == "una" else "")
        ruta, _ = QFileDialog.getSaveFileName(d, tr("Guardar el resumen"), os.path.join(_carpeta(), nombre + ".png"), tr("Imagen PNG") + " (*.png)")
        if not ruta:
            return
        if not ruta.lower().endswith(".png"):
            ruta += ".png"
        try:
            img.save(ruta, "PNG")
            ventana.dj.log(tr("Guardé el resumen en %s") % ruta)
            ventana.aviso(tr("Guardé el resumen en %s") % ruta)
        except Exception as ex:
            QMessageBox.critical(d, tr("Resumen"), tr("No pude guardar la imagen: %s") % ex)

    def editar():
        d.close()
        mostrar_textos(ventana, summ, lambda: mostrar_tarjetas(ventana, summ))
    d.botonera(boton(tr("Guardar esta tarjeta"), cb=lambda: guardar("una")), boton(tr("Guardar todas"), cb=lambda: guardar("todas")),
               boton(tr("Editar textos"), cb=editar), boton(tr("Cerrar"), cb=d.accept))
    ver(0)
    d.centrar()
    d.show()
    d._pix = pix
    return d


def mostrar_resumen(ventana, summ):
    """Al apretar Detener: primero los textos y después las tarjetas."""
    return mostrar_textos(ventana, summ, lambda: mostrar_tarjetas(ventana, summ))


def al_detener(ventana):
    """Detiene el DJ y, si el resumen está activado en la configuración, lo muestra. Devuelve el resumen (o None)."""
    summ = ventana.dj.stop()
    if summ is not None and load_config().get("wrapped_on", True):
        QTimer.singleShot(300, lambda: mostrar_resumen(ventana, summ))
    return summ


# ---- Mis números
def mostrar_numeros(ventana):
    s = ventana.dj.stats
    d = Dialogo(ventana, tr("Tus números con Mezclón"), 380)
    d.cuerpo.addWidget(etiqueta(tr("desde el %s") % s.get("since", ""), "dim"))
    d.cuerpo.addWidget(etiqueta(fmt_minutes(s["seconds"]), "h1"))
    d.cuerpo.addWidget(etiqueta(tr("de música sonando en total"), "dim"))
    for txt in (tr("%d sesiones") % s["sessions"], tr("%d temas mezclados") % s["tracks"],
                tr("%d pedidos de invitados que sonaron") % s["requests"], tr("Sesión más larga: %s") % fmt_minutes(s["longest"])):
        d.cuerpo.addWidget(QLabel(txt))
    gs = sorted(s["genres"].items(), key=lambda kv: -kv[1])[:3]
    if gs:
        d.cuerpo.addWidget(etiqueta(tr("Lo que más pasaste"), "h2"))
        for k, v in gs:
            d.cuerpo.addWidget(QLabel(tr("%s · %s") % (genre_label(k), fmt_minutes(v))))
    d.cuerpo.addWidget(etiqueta(tr("Se suma solo y se guarda entre sesiones y actualizaciones."), "dim", 360))
    ultimo = wrapped.load_last()
    bs = []
    if wrapped.has_summary(ultimo):
        bs.append(boton(tr("Ver la última sesión"), cb=lambda: (d.accept(), mostrar_resumen(ventana, ultimo))))
    bs.append(boton(tr("Cerrar"), cb=d.accept))
    d.botonera(*bs)
    d.centrar()
    d.show()
    return d


# ---- grabar el set
class Grabacion:
    """Alterna la grabación del set (mp3 con la mezcla tal como sonó). `vincular(boton)` mantiene el texto del botón al día."""
    def __init__(self, ventana):
        self.ventana, self.dj = ventana, ventana.dj
        self.boton = None
        self.timer = QTimer(ventana)
        self.timer.timeout.connect(self._texto)
        self.timer.start(500)

    @property
    def activa(self):
        return bool(self.dj.rec.active)

    def toggle(self):
        if self.activa:
            self.dj.stop_recording()
        else:
            self.dj.start_recording()
        self._texto()

    def etiqueta(self):
        return fmt(self.dj.rec.seconds) if self.activa else tr("Grabar")

    def vincular(self, boton):
        self.boton = boton
        boton.clicked.connect(lambda _=False: self.toggle())
        self._texto()

    def _texto(self):
        if self.boton is not None:
            self.boton.setText(" " + self.etiqueta())
