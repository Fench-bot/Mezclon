"""Pantalla Configuración: pestañas, buscador de opciones y «restaurar valores originales»."""
import unicodedata

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from .. import aipack, guests
from ..analysis import NORM
from ..config import DEFAULTS
from ..i18n import tr
from . import cfg_apariencia, cfg_audio, cfg_avanzado, cfg_base, cfg_biblioteca, cfg_eq, cfg_estado, cfg_invitados, cfg_mezcla

TABS = [("aud", "Audio", cfg_audio), ("eq", "Ecualizador", cfg_eq), ("gen", "DJ y mezcla", cfg_mezcla),
        ("save", "Biblioteca y caché", cfg_biblioteca), ("guest", "Invitados y pedidos", cfg_invitados),
        ("app", "Apariencia", cfg_apariencia), ("adv", "Avanzado", cfg_avanzado)]


def _plegar(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")


class PaginaConfig(QWidget):
    def __init__(self, ventana):
        super().__init__()
        self.v, self.dj = ventana, ventana.dj
        cfg_estado.aplicar_config(self.dj)
        self.setStyleSheet(cfg_base.qss_extra())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 6, 24, 0)
        cab = QHBoxLayout()
        h = QLabel(tr("Configuración"))
        h.setObjectName("h1")
        cab.addWidget(h)
        cab.addStretch()
        self.buscador = QLineEdit()
        self.buscador.setPlaceholderText(tr("Buscar una opción…"))
        self.buscador.setFixedWidth(260)
        self.buscador.setFixedHeight(34)
        self.buscador.textChanged.connect(self._buscar)
        self.buscador.returnPressed.connect(self._ir_resultado)
        cab.addWidget(self.buscador)
        lay.addLayout(cab)
        self.barra = QHBoxLayout()
        self.barra.setSpacing(2)
        self.botones = {}
        for k, t, _m in TABS:
            b = QPushButton(tr(t))
            b.setObjectName("tab")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=k: self.mostrar(k))
            self.botones[k] = b
            self.barra.addWidget(b)
        self.barra.addStretch()
        lay.addLayout(self.barra)
        self.pila = QStackedWidget()
        lay.addWidget(self.pila, 1)
        self.paginas = {}
        self.res = []
        self.lista = QListWidget(self)
        self.lista.hide()
        self.lista.itemClicked.connect(lambda _i: self._ir_resultado())
        self.lista.setStyleSheet("QListWidget { border: 1px solid %s; }" % cfg_base.colores()["acc"])
        self.actual = "aud"
        self._construir()
        self.mostrar("aud")

    def _construir(self):
        while self.pila.count():
            w = self.pila.widget(0)
            self.pila.removeWidget(w)
            w.deleteLater()
        self.paginas = {}
        for k, _t, mod in TABS:
            pg = mod.construir(self.v, restaurar=self.restaurar) if mod is cfg_avanzado else mod.construir(self.v)
            self.paginas[k] = pg
            self.pila.addWidget(pg)

    def mostrar(self, k):
        self.actual = k
        for n, b in self.botones.items():
            b.setProperty("on", n == k)
            b.style().unpolish(b)
            b.style().polish(b)
        self.pila.setCurrentWidget(self.paginas[k])
        self.paginas[k].verticalScrollBar().setValue(0)
        if hasattr(self.paginas[k], "al_mostrar"):
            self.paginas[k].al_mostrar()
        self.lista.hide()

    def al_mostrar(self):
        self.mostrar(self.actual)

    def ir_a(self, k):
        if k in self.paginas:
            self.mostrar(k)

    # ---- buscador de opciones: escribís una palabra y te lleva a la pestaña donde está
    def hallazgos(self, q, limite=8):
        q = _plegar(q.strip())
        if len(q) < 2:
            return []
        vistos, out = set(), []
        for k, _t, _m in TABS:
            for w in [x for tipo in (QLabel, QCheckBox, QPushButton) for x in self.paginas[k].findChildren(tipo)]:
                t = w.text().strip()
                if len(t) < 3 or q not in _plegar(t):
                    continue
                if (k, t[:50]) not in vistos:
                    vistos.add((k, t[:50]))
                    out.append((k, t))
        out.sort(key=lambda x: len(x[1]) > 45)           # primero los nombres de opciones, después las descripciones
        return out[:limite]

    def _buscar(self, texto):
        self.res = self.hallazgos(texto)
        self.lista.clear()
        for k, t in self.res:
            t = t.replace("\n", " ")
            self.lista.addItem("%s  ›  %s" % (self.botones[k].text(), t[:62] + ("…" if len(t) > 62 else "")))
        if self.res:
            pos = self.buscador.mapTo(self, self.buscador.rect().bottomRight())
            self.lista.setFixedSize(430, min(len(self.res), 8) * 26 + 6)
            self.lista.move(pos.x() - 430, pos.y() + 2)
            self.lista.show()
            self.lista.raise_()
        else:
            self.lista.hide()

    def _ir_resultado(self):
        fila = self.lista.currentRow()
        if fila < 0 and self.res:
            fila = 0
        if 0 <= fila < len(self.res):
            self.mostrar(self.res[fila][0])
            self.buscador.blockSignals(True)
            self.buscador.clear()
            self.buscador.blockSignals(False)
            self.lista.hide()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.lista.hide()
            self.buscador.clear()
        else:
            super().keyPressEvent(e)

    # ---- restaurar valores originales
    def restaurar(self):
        dj, D = self.dj, DEFAULTS
        dj.smart, dj.repeat, dj.engine.fx_on = D["smart"], D["repeat"], D["fx"]
        dj.set_clean(D["clean"])
        NORM["on"], NORM["level"], NORM["target"] = D["norm"], bool(D["norm_level"]), float(D["norm_target"])
        dj.harmonic, dj.auto_rec, dj.arc, dj.cache_gb = D["harmonic"], D["auto_rec"], D["energy_arc"], D["cache_gb"]
        dj.engine.dj_mode = True
        aipack.CFG["on"], aipack.CFG["gpu"] = bool(D["ai_on"]), bool(D["ai_gpu"])
        aipack._S["sess"] = None
        dj.save_quality = D["quality"]
        dj.rec_dir = cfg_estado.os.path.join(D["save_dir"], "Sets")
        dj.guest_max = dict(guests.DEFAULT_MAX_MIN)
        dj.lid_mode = D["lid_mode"]
        dj.engine.meq.set_gains([0.0] * 5)
        cfg_estado.guardar(dj, save_dir=D["save_dir"], ask_dir=D["ask_dir"], auto_update=D["auto_update"], wrapped_on=D["wrapped_on"],
                           eq=[0.0] * 5, dj_mode=True)
        self._construir()
        self.mostrar(self.actual)
