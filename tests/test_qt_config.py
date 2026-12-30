"""Configuración Qt: cada opción cambia el DJ y se guarda con las mismas claves que usaba la versión anterior; buscador y restaurar."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import _shim  # noqa: F401
import json
import tempfile

import mezclon.config as config
config.CONFIG_PATH = os.path.join(tempfile.mkdtemp(), "config.json")      # no toca la configuración real

from PySide6.QtWidgets import QApplication, QWidget, QCheckBox
from mezclon import aipack
from mezclon.analysis import NORM
from mezclon.core import DJ
from mezclon.qt.estilo import colores, cargar_fuentes, qss
from mezclon.qt.pag_config import PaginaConfig, TABS

app = QApplication([])
cargar_fuentes()
app.setStyleSheet(qss(colores()))


class Ventana(QWidget):
    def __init__(self, dj):
        super().__init__()
        self.dj = dj
        self.avisos = []

    def aviso(self, t, ms=0):
        self.avisos.append(t)


def guardado():
    return json.load(open(config.CONFIG_PATH, encoding="utf8"))


d = DJ()
v = Ventana(d)
pg = PaginaConfig(v)
v.resize(1100, 760)
pg.resize(1100, 700)
pg.show()
app.processEvents()
assert set(pg.paginas) == {k for k, _t, _m in TABS}

# --- DJ y mezcla
gen = pg.paginas["gen"]
cbs = {c.text(): c for c in gen.findChildren(QCheckBox)}
c = cbs["Orden inteligente (BPM y energía)"]
c.setChecked(False)
assert d.smart is False and guardado()["smart"] is False
cbs["Efectos de DJ (riser e impacto)"].setChecked(True)
assert d.engine.fx_on is True and guardado()["fx"] is True
cbs["Combinar tonalidades (géneros tranquilos)"].setChecked(False)
assert d.harmonic is False and guardado()["harmonic"] is False
cbs["Permitir la placa de video"].setChecked(False)
assert aipack.CFG["gpu"] is False and guardado()["ai_gpu"] is False
# --- Audio
aud = pg.paginas["aud"]
ab = {c.text(): c for c in aud.findChildren(QCheckBox)}
ab["Normalizar el volumen"].setChecked(False)
assert NORM["on"] is False and guardado()["norm"] is False
# --- EQ
eq = pg.paginas["eq"].eq
eq["poner_todo"]([6, 3, 0, 0, 0])
assert guardado()["eq"] == [6.0, 3.0, 0.0, 0.0, 0.0]
# --- Invitados
gu = pg.paginas["guest"]
gu.boost.setValue(40)
assert d.guest_boost == 40 and guardado()["guest_boost"] == 40
sp = next(iter(gu.max_spins.values()))
sp.setValue(9)
assert 9 in d.guest_max.values() and 9 in guardado()["guest_max"].values()
gu.ntfy.setChecked(True)
assert d.ntfy_on and guardado()["ntfy_topic"] == d.ntfy_topic and len(d.ntfy_topic) >= 8
# --- Apariencia (el idioma y el tema se guardan sin tocar lo demás)
ap = pg.paginas["app"]
import mezclon.qt.cfg_base as cb_
cb_.info = lambda *a, **k: None                 # sin ventanas emergentes
import mezclon.qt.cfg_apariencia as cap
cap.info = lambda *a, **k: None
ap.tema.activated.emit(1)
assert guardado()["theme"] == "light"
ap.eco.setChecked(True)
assert guardado()["eco"] is True
ap.wrap.setChecked(False)
assert guardado()["wrapped_on"] is False
# lo anterior sigue guardado (no se pisa)
assert guardado()["smart"] is False and guardado()["eq"][0] == 6.0
# --- buscador
hits = pg.hallazgos("tonalid")
assert hits and hits[0][0] == "gen", hits
pg.buscador.setText("internet")
app.processEvents()
assert pg.res and pg.lista.isVisible()
pg._ir_resultado()
assert pg.actual in ("adv", "aud", "guest", "save"), pg.actual
pg.mostrar("gen")
# --- restaurar valores originales
pg.restaurar()
app.processEvents()
assert d.smart is True and d.engine.fx_on is False and d.harmonic is True and NORM["on"] is True
g = guardado()
assert g["smart"] is True and g["eq"] == [0.0] * 5 and g["wrapped_on"] is True
cbs = {c.text(): c for c in pg.paginas["gen"].findChildren(QCheckBox)}
assert cbs["Orden inteligente (BPM y energía)"].isChecked()          # la pantalla se reconstruye con los valores nuevos

# --- capturas
os.makedirs("/tmp/sh", exist_ok=True)
for k, _t, _m in TABS:
    pg.mostrar(k)
    app.processEvents()
    pg.grab().save("/tmp/sh/qt_config_%s.png" % k)
print("OK qt config")
