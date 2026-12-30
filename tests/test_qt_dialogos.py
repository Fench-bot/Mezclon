"""Interfaz Qt: todo enganchado (botones, menú «Más», invitados, atajos), diálogos que faltaban, tutorial, cierre."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import time

import _shim  # noqa: F401
from _util import new_dj

from PySide6.QtWidgets import QApplication, QLabel

from mezclon.config import load_config
from mezclon.qt.estilo import colores, cargar_fuentes, qss
from mezclon.qt import dlg_dups, dlg_novedades, dlg_vista, dlg_invitados, dlg_resumen
from mezclon.qt.ventana import Ventana
from mezclon.version import __version__

d = new_dj(4)
app = QApplication([])
app.setStyle("Fusion")
cargar_fuentes()
app.setStyleSheet(qss(colores()))
w = Ventana(d)
w.restaurar_geometria()
w.resize(1280, 800)
w.show()


def vueltas(n=5):
    for _ in range(n):
        app.processEvents()


def foto(widget, nombre):
    destino = os.environ.get("MEZCLON_SHOTS")
    if destino:
        vueltas()
        widget.grab().save(os.path.join(destino, nombre + ".png"))


assert isinstance(w.pag["invitados"], dlg_invitados.PaginaInvitados)
for p in ("inicio", "buscar", "biblioteca", "sonando", "invitados", "config"):
    w.ir(p)
    vueltas()
    foto(w, p)
w.historial(-1)
assert w.paginas.currentWidget() is w.pag["invitados"]
son = w.pag["sonando"]
acciones = [a.text() for a in son.menu_mas.actions() if a.text()]
assert len(acciones) == 8, acciones
# modo DJ y género
w.djsw.setChecked(False)
assert d.engine.dj_mode is False and load_config()["dj_mode"] is False
w.djsw.setChecked(True)
w.genero.setCurrentIndex(1)
w.genero.activated.emit(1)
assert d.genre_sel == w.generos[1]
# ahorro y sin internet
w.modo_eco(True)
assert son.mesa._ritmo == 130
w.modo_eco(False)
w.alternar_offline()
assert load_config()["net_mode"] == "offline"
w.alternar_offline()
# repetidas
d.add_files([d.entries[0].path])
a, b = d.entries[0], d.entries[1]
d.dups.append({"a": a, "b": b, "why": "mismo audio", "asked": False})
r = dlg_dups.mostrar_repetidas(w)
assert r is not None
foto(r, "repetidas")
n = len(d.entries)
r.ultimas()
r.aplicar()
assert len(d.entries) < n and not d.pending_dups()
# novedades y aviso de error
nov = dlg_novedades.mostrar_novedades(w, dlg_novedades.versiones_nuevas("0.36.0"))
foto(nov, "novedades")
nov.accept()
err = dlg_novedades.mostrar_error_previo(w, ("clave", "Traceback\nValueError: prueba"))
foto(err, "error_previo")
err.reject()
from mezclon.qt.dlg_base import guardar_config
guardar_config(seen_version=None)          # instalación nueva, sin importar lo que haya quedado de otra corrida
assert dlg_novedades.al_abrir(w, True, False) is None and load_config()["seen_version"] == __version__
# tutorial completo
t = w.iniciar_tutorial()
for i in range(len(t.lista)):
    vueltas()
    if i in (0, 3):
        foto(w, "tutorial_%d" % i)
    t.siguiente()
assert w.tour is None
# sonando, vista previa, grabar, fiesta
w.ir("sonando")
d.play()
time.sleep(1.0)
w.tic()
son.tic()
foto(w, "sonando_play")
pv = dlg_vista.mostrar_vista(w)
time.sleep(1.5)
vueltas()
foto(pv, "vista_previa")
pv.close()
son.btn_grabar.click()
assert d.rec.active
son.btn_grabar.click()
assert not d.rec.active
son.btn_fiesta.click()
assert w.fiesta.activo and son.bloqueado and not son.tabla.isEnabled() and not w.navs["inicio"].isEnabled()
assert not w.close()                       # en modo fiesta no se cierra
w.fiesta.desactivar()
assert not son.bloqueado and son.tabla.isEnabled()
# red de seguridad al arrancar
import tempfile
from mezclon.qt import arranque
marca = os.path.join(tempfile.mkdtemp(), "m")
env = {}
assert arranque.preparar(marca, env) is False and not env
assert arranque.preparar(marca, env) is True and env["QT_OPENGL"] == "software"
arranque.abierta(marca)
assert arranque.preparar(marca, {}) is False
# arrastrar algo que no es música
w.soltar(["/no/existe.txt"])
# cierre: con música pregunta; si decís que no, sigue abierta
w.confirmar_cierre = lambda: False
assert not w.close() and w.isVisible()
w.confirmar_cierre = lambda: True
assert w.close()
assert load_config()["geom"].startswith("%dx%d" % (w.width(), w.height()))
# código de lista pegado en el buscador de arriba
from mezclon import compartir
from mezclon.qt import dlg_agregar
from PySide6.QtWidgets import QMessageBox
vistos = []
original = dlg_agregar.agregar_link
dlg_agregar.agregar_link = lambda v, texto=None, preset=None: vistos.append(texto)
codigo = compartir.codificar("Prueba", "", [("dQw4w9WgXcQ", "x")])
w.q.setText(codigo)
w.buscar_arriba()
assert vistos == [codigo]
dlg_agregar.agregar_link = original
# video dentro de una playlist: pregunta si va toda
llamadas, preguntas = [], []
dlg_agregar.pedir_lista = lambda *a, **k: "Prueba"
QMessageBox.question = lambda *a, **k: preguntas.append(1) or QMessageBox.No
d.add_links = lambda texto, whole=None, to_list=None: llamadas.append(whole) or 1
dlg_agregar.agregar_link(w, "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123456789")
dlg_agregar.agregar_link(w, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
assert llamadas == [False, None] and len(preguntas) == 1, (llamadas, preguntas)
# sugerencias de Inicio: mejor tempo primero, sin lo que ya está en la lista
from types import SimpleNamespace
d.bib.items.clear()
for i, bpm in (("lejos", 90), ("cerca", 121), ("sin", None)):
    d.bib.items[i] = {"id": i, "title": i, "bpm": bpm, "key": None}
assert [x["id"] for x in w.sugeridos(SimpleNamespace(bpm=120.0, key=None))] == ["cerca", "lejos"]
# limpiar lista vacía la cola (con confirmación)
QMessageBox.question = lambda *a, **k: QMessageBox.Yes
son.limpiar()
assert not d.entries
print("OK qt dialogos")
os._exit(0)
