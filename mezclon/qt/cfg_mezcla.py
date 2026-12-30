"""Pestaña DJ y mezcla: mezcla, estilo del set (tonalidades, curva de energía) y Paquete IA opcional."""
import threading

from .. import aipack
from ..i18n import tr
from ..media import human
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QPushButton, QHBoxLayout
from .cfg_base import PaginaScroll, en_ui
from .cfg_estado import ARC_NAMES, guardar


def construir(v):
    dj = v.dj
    pg = PaginaScroll()
    m = pg.seccion(tr("Mezcla"))

    def on_smart(x):
        dj.smart = x
        guardar(dj)

    def on_rep(x):
        dj.repeat = x
        guardar(dj)

    def on_fx(x):
        dj.engine.fx_on = x
        guardar(dj)

    def on_clean(x):
        dj.set_clean(x)
        guardar(dj)

    m.opcion(tr("Orden inteligente (BPM y energía)"),
             tr("El DJ elige la siguiente canción según tempo y energía. Si lo apagás, suenan en el orden de la lista."), dj.smart, on_smart)
    m.opcion(tr("Repetir lista"), tr("Cuando terminan todas las canciones, vuelve a empezar (sin repetir la que acaba de sonar)."), dj.repeat, on_rep)
    m.opcion(tr("Efectos de DJ (riser e impacto)"), tr("Agrega efectos de sonido en algunas transiciones. Apagado = mezclas más limpias."), dj.engine.fx_on, on_fx)
    m.opcion(tr("Limpiar videoclips"), tr("Recorta diálogos, aplausos y partes que no son la canción. Al cambiarlo se vuelven a analizar las canciones."), dj.clean, on_clean)

    e = pg.seccion(tr("Estilo del set"))

    def on_harm(x):
        dj.harmonic = x
        guardar(dj)

    def on_arc(i):
        dj.arc = ARC_NAMES[i][0]
        guardar(dj)

    e.opcion(tr("Combinar tonalidades (géneros tranquilos)"),
             tr("Prefiere seguir con canciones cuya tonalidad combine (misma, vecina en la rueda Camelot o relativa). Pesa mucho en bachata, cumbia, salsa y baladas, y un poco en el resto."),
             dj.harmonic, on_harm)
    e.etiqueta(tr("Curva de energía del set:"))
    e.combo([tr(n) for _, n in ARC_NAMES], [k for k, _ in ARC_NAMES].index(dj.arc), on_arc, 320, sangria=True)
    e.texto(tr("Al elegir el siguiente tema también mira qué tan intenso es: el set arranca más tranquilo, sube y baja en ondas, en vez de ir al azar."), True)

    a = pg.seccion(tr("Paquete IA (opcional)"))
    a.texto(tr("Un modelo liviano que mejora la detección de beats y compases. Se baja una sola vez y después funciona sin internet. "
               "Sin el paquete, el DJ usa su análisis propio y mezcla igual."))
    lbl = QLabel("")
    lbl.setWordWrap(True)
    a.lay.addWidget(lbl)
    job = {"busy": False, "cancel": threading.Event(), "msg": ""}
    fila = QHBoxLayout()
    btn = QPushButton("")
    btn.setObjectName("sec")
    fila.addWidget(btn)
    fila.addStretch()
    a.lay.addLayout(fila)

    def refrescar():
        st, txt = aipack.status()
        if job["busy"]:
            txt = job["msg"]
        elif job["msg"]:
            txt = job["msg"] + "\n" + txt
        if st != "off":
            txt += " · " + human(aipack.size_bytes())
        lbl.setText(txt)
        btn.setText(tr("Cancelar") if job["busy"] else (tr("Quitar paquete") if aipack.installed() else tr("Descargar Paquete IA")))

    def prog(x, y):
        job["msg"] = tr("Descargando…") + " %d%%" % int(100 * x / max(y, 1))
        en_ui(refrescar)

    def trabajo():
        try:
            aipack.install(prog, job["cancel"])
            job["msg"] = tr("Listo: el Paquete IA quedó instalado.")
            dj.reanalyze_all()
        except Exception as ex:
            job["msg"] = tr("No se pudo instalar") + ": " + str(ex)
        job["busy"] = False
        en_ui(refrescar)

    def click():
        if job["busy"]:
            job["cancel"].set()
            return
        if aipack.installed():
            aipack.remove()
            job["msg"] = ""
            dj.reanalyze_all()
            refrescar()
            return
        job.update(busy=True, msg=tr("Descargando…"))
        job["cancel"] = threading.Event()
        refrescar()
        threading.Thread(target=trabajo, daemon=True).start()
    btn.clicked.connect(lambda _=False: click())

    def on_ai(_x=None):
        aipack.CFG["on"], aipack.CFG["gpu"] = on_cb.isChecked(), gpu_cb.isChecked()
        aipack._S["sess"] = None                       # se vuelve a elegir CPU / placa de video
        guardar(dj)
        if aipack.installed():
            dj.reanalyze_all()
        refrescar()

    on_cb = a.opcion(tr("Usar el Paquete IA si está instalado"), tr("Apagado = el DJ usa solo su análisis propio."), aipack.CFG["on"], on_ai)
    gpu_cb = a.opcion(tr("Permitir la placa de video"),
                      tr("Si la PC tiene una compatible la usa sola; el modelo es chico. Si falla o no alcanza, sigue con la CPU sin avisar."), aipack.CFG["gpu"], on_ai)
    refrescar()
    pg.ia = dict(on=on_cb, gpu=gpu_cb, refrescar=refrescar)
    pg.cerrar()
    return pg
