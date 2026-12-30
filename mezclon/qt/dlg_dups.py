"""Canciones repetidas: por cada par elegís cuál quitar de la lista (o dejás las dos)."""
import os

from PySide6.QtWidgets import QWidget, QVBoxLayout, QScrollArea, QRadioButton, QButtonGroup, QFrame, QMessageBox

from ..i18n import tr
from ..media import human
from ..util import fmt
from .dlg_base import Dialogo, boton, etiqueta


def _info(e):
    bits = []
    if e.is_url and not e.path:
        bits.append("YouTube")
    else:
        bits.append(os.path.dirname(e.path or e.src) or "—")
        try:
            bits.append(human(os.path.getsize(e.path)))
        except Exception:
            pass
    if e.info is not None:
        bits.append(fmt(e.info.play_end - e.info.active_start))
    if e.guest:
        bits.append(tr("pedida por invitado"))
    return " · ".join(bits)


class DialogoRepetidas(Dialogo):
    def __init__(self, ventana, pares):
        super().__init__(ventana, tr("Canciones repetidas"), 660)
        self.dj = ventana.dj
        self.elecciones = []
        self.cuerpo.addWidget(etiqueta(tr("Estas canciones parecen ser la misma. Elegí cuál querés eliminar de la lista (el archivo no se borra de tu compu)."), "dim", 620))
        dentro = QWidget()
        lv = QVBoxLayout(dentro)
        for x in pares:
            x["asked"] = True                      # «Decidir después» no vuelve a preguntar solo
            a, b = x["a"], x["b"]
            lv.addWidget(etiqueta(tr(x["why"]).capitalize(), "h2"))
            grupo = QButtonGroup(self)
            radios = []
            for e in (a, b):
                r = QRadioButton(tr("Eliminar esta") + ": " + e.title[:70])
                grupo.addButton(r)
                radios.append(r)
                lv.addWidget(r)
                d = etiqueta(_info(e), "cs")
                d.setIndent(26)
                lv.addWidget(d)
            r = QRadioButton(tr("Dejar las dos"))
            r.setChecked(True)
            grupo.addButton(r)
            lv.addWidget(r)
            linea = QFrame()
            linea.setFrameShape(QFrame.HLine)
            lv.addWidget(linea)
            self.elecciones.append((a, b, radios))
        lv.addStretch()
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(dentro)
        sc.setMinimumHeight(min(440, 170 * len(pares) + 20))
        self.cuerpo.addWidget(sc, 1)
        self.botonera(boton(tr("Eliminar la última agregada en todas"), cb=self.ultimas),
                      boton(tr("Decidir después"), cb=self.reject),
                      boton(tr("Aplicar"), True, cb=self.aplicar))

    def ultimas(self):
        for a, b, radios in self.elecciones:
            radios[1 if b.order > a.order else 0].setChecked(True)

    def aplicar(self):
        dj = self.dj
        fuera = []
        for a, b, radios in self.elecciones:
            if radios[0].isChecked():
                fuera.append(a)
            elif radios[1].isChecked():
                fuera.append(b)
        quedan = len(self.elecciones) - len(fuera)
        with dj._dup_lock:                          # los pares ya vistos se descartan, también los que se dejaron las dos
            vistos = {(id(a), id(b)) for a, b, _ in self.elecciones}
            dj.dups = [x for x in dj.dups if (id(x["a"]), id(x["b"])) not in vistos]
        if fuera:
            dj.remove_entries(fuera)
        dj.log(tr("Duplicadas: saqué %d de la lista") % len(fuera) + (tr(" · dejé %d pares") % quedan if quedan else ""))
        self.accept()


def mostrar_repetidas(ventana):
    pares = ventana.dj.pending_dups()
    if not pares:
        return None
    d = DialogoRepetidas(ventana, pares)
    d.centrar()
    d.show()
    return d


def buscar_repetidas(ventana):
    ventana.dj.find_duplicates()
    if ventana.dj.pending_dups():
        return mostrar_repetidas(ventana)
    QMessageBox.information(ventana, tr("Buscar duplicados"), tr("No encontré canciones repetidas en la lista."))
    return None
