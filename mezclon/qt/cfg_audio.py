"""Pestaña Audio: sonido (normalizar, volumen general, nivelar) y auriculares para la vista previa."""
from .. import salida
from ..analysis import NORM
from ..i18n import tr
from ..remote import play_test_tone
from .cfg_base import PaginaScroll
from .cfg_estado import LOUD_STEPS, guardar


def construir(v):
    dj = v.dj
    pg = PaginaScroll()
    s = pg.seccion(tr("Sonido"))

    def on_norm(x):
        NORM["on"] = x
        guardar(dj)

    def on_level(x):
        NORM["level"] = x
        guardar(dj)

    def on_loud(i):
        NORM["target"] = LOUD_STEPS[i][0]
        guardar(dj)

    s.opcion(tr("Normalizar el volumen"), tr("Iguala lo fuerte que suena cada canción para que no haya saltos de volumen entre una y otra."), NORM["on"], on_norm)
    s.etiqueta(tr("Volumen general de la fiesta:"), True)
    i0 = min(range(len(LOUD_STEPS)), key=lambda i: abs(LOUD_STEPS[i][0] - NORM["target"]))
    s.combo([tr(n) for _, n in LOUD_STEPS], i0, on_loud, 220, sangria=True)
    s.texto(tr("Es lo fuerte que suenan todas las canciones; el volumen de la ventana sigue mandando. «Alto» suena más parejo y con más cuerpo en lugares grandes."), True)
    s.opcion(tr("Nivelar también dentro de cada canción"),
             tr("Sube un poco los tramos flojos (intro, quiebres) y baja un poco los muy fuertes, hasta 2,5 dB, para que no haya que tocar el volumen en medio de un tema."),
             NORM["level"], on_level)

    def probar():
        if dj.playing and dj.engine.cur is not None:
            dj.log(tr("Ya está sonando música: la prueba de sonido es para antes de empezar"))
            return
        err = play_test_tone(dj.engine.volume)
        dj.log(tr("Probé el sonido: tendrías que haber escuchado tres notas") if err is None else tr("No pude reproducir la prueba: %s") % err)
    s.boton(tr("Probar sonido"), probar)

    a = pg.seccion(tr("Auriculares (vista previa)"))
    a.texto(tr("La vista previa de la próxima mezcla suena solo por esta salida de audio, sin pasar por los parlantes de la fiesta."))
    ninguno = tr("(ninguno)")
    estado = {"items": []}

    def lista():
        devs = salida.output_devices()
        if dj.preview_dev and dj.preview_dev not in devs:
            devs.append(dj.preview_dev)
        return [ninguno] + devs

    def on_dev(i):
        nombre = estado["items"][i]
        dj.preview_dev = "" if nombre == ninguno else nombre
        guardar(dj)

    estado["items"] = lista()
    cb = a.combo(estado["items"], estado["items"].index(dj.preview_dev) if dj.preview_dev in estado["items"] else 0, on_dev, 380)

    def actualizar():
        estado["items"] = lista()
        cb.clear()
        cb.addItems(estado["items"])
        cb.setCurrentIndex(estado["items"].index(dj.preview_dev) if dj.preview_dev in estado["items"] else 0)
    a.boton(tr("Actualizar lista"), actualizar)
    pg.cerrar()
    return pg
