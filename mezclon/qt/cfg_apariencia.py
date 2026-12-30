"""Pestaña Apariencia: tema, pantalla completa, modo ahorro de energía, idioma y resumen de la sesión."""
from .. import i18n
from ..config import load_config
from ..i18n import LANGS, tr
from .cfg_base import PaginaScroll, info
from .cfg_estado import guardar


def construir(v):
    dj = v.dj
    cfg = load_config()
    pg = PaginaScroll()
    s = pg.seccion(tr("Apariencia"))

    def pantalla_completa():
        v.showNormal() if v.isFullScreen() else v.showFullScreen()
    s.boton(tr("Pantalla completa (F11)"), pantalla_completa)

    s.etiqueta(tr("Tema:"))

    def on_tema(i):
        guardar(dj, theme="light" if i == 1 else "dark")
        info(v, tr("Apariencia"), tr("El tema nuevo se ve la próxima vez que abras Mezclón."))
    pg.tema = s.combo([tr("Oscuro"), tr("Claro")], 1 if cfg["theme"] == "light" else 0, on_tema, 160, sangria=True)

    def on_eco(x):
        guardar(dj, eco=bool(x))
        if hasattr(v, "modo_eco"):
            v.modo_eco(bool(x))
    pg.eco = s.opcion(tr("Modo ahorro de energía"),
                      tr("Para notebooks con batería: la mesa se dibuja menos veces por segundo y se frenan las tareas de fondo. El sonido no cambia."),
                      bool(cfg.get("eco", False)), on_eco)

    s.etiqueta("Idioma / Language:")
    langs = list(LANGS)

    def on_lang(i):
        guardar(dj, lang=langs[i])
        info(v, "Idioma / Language", "Reiniciá Mezclón para ver el programa en el idioma elegido.\n\n"
                                     "Restart Mezclón to see the program in the language you chose.")
    pg.lang = s.combo(list(LANGS.values()), langs.index(i18n.get_lang()), on_lang, 160, sangria=True)

    pg.wrap = s.opcion(tr("Mostrar el resumen de la sesión al detener"),
                       tr("Al apretar Detener, muestra tarjetas con lo que pasó en la fiesta (música, pedidos, mezclas) y te deja guardarlas como imagen para compartir."),
                       cfg["wrapped_on"], lambda x: guardar(dj, wrapped_on=bool(x)))
    pg.cerrar()
    return pg
