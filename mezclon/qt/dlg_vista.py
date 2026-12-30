"""Vista previa de la próxima mezcla: se arma sin sonar y se escucha por los auriculares (otra salida de audio)."""
import threading

from .. import salida
from ..constants import SR
from ..i18n import tr
from .. import iconos
from .dlg_base import Dialogo, Puente, boton, etiqueta


def mostrar_vista(ventana):
    dj = ventana.dj
    player = salida.Player()
    d = Dialogo(ventana, tr("Vista previa de la próxima mezcla"), 460)
    dev = dj.preview_dev
    d.cuerpo.addWidget(etiqueta((tr("Sale por: %s") % dev) if dev else tr("Elegí unos auriculares en Configuración (Auriculares) para escuchar la vista previa sin que la oiga la fiesta."), "dim", 420))
    info = etiqueta("", None, 420)
    d.cuerpo.addWidget(info)
    puente = Puente(d)
    st = {"audio": None, "ocupado": False, "cerrado": False}

    def armar(sonar=True):
        if st["ocupado"]:
            return
        st["ocupado"] = True
        player.stop()
        info.setText(tr("Armando la vista previa…"))

        def work():
            a, mv, why = dj.preview_next()

            def listo():
                st["ocupado"] = False
                st["audio"] = a
                if a is None:
                    return info.setText(why)
                info.setText(tr("Técnica: %s · %d s") % (mv, round(len(a) / SR)))
                if sonar and not st["cerrado"]:
                    tocar()
            try:
                puente.llamar.emit(listo)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    def tocar():
        why = player.play(st["audio"], dj.preview_dev)
        if why:
            info.setText(why)

    def cambiar():
        if dj.change_next_move() is None:
            return info.setText(tr("Todavía no hay un tema siguiente listo (o ya está mezclando)"))
        armar(True)

    def cerrar(*_):
        st["cerrado"] = True
        player.stop()
    d.finished.connect(cerrar)
    d.botonera(boton(iconos.strip(tr("▶ Escuchar")), True, cb=lambda: armar(True)),
               boton(iconos.strip(tr("■ Parar")), cb=player.stop),
               boton(iconos.strip(tr("⟳ Cambiar técnica")), cb=cambiar),
               boton(tr("Cerrar"), cb=d.close))
    armar(False)
    d.centrar()
    d.show()
    return d
