"""«Mezclón se actualizó» (novedades) y el aviso de que la última vez se cerró por un error (nada se envía solo)."""
import webbrowser

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QTextBrowser, QPlainTextEdit

from .. import diag, novedades
from ..config import load_config
from ..i18n import tr
from ..updater import ver_tuple
from ..version import __version__
from .dlg_base import Dialogo, boton, etiqueta, guardar_config
from .estilo import colores


def versiones_nuevas(previa, actual=__version__):
    """Versiones con novedades para contar: la actual y las que se saltaron desde `previa`."""
    return sorted([v for v in novedades.NOTES if v == actual or (previa and ver_tuple(previa) < ver_tuple(v) < ver_tuple(actual))],
                  key=ver_tuple, reverse=True)


def mostrar_novedades(ventana, versiones):
    d = Dialogo(ventana, tr("¡Mezclón se actualizó!"), 600)
    d.cuerpo.addWidget(etiqueta(tr("Esto es lo nuevo"), "dim"))
    c = colores()
    html = []
    for v in versiones:
        nombre, texto = novedades.NOTES[v]
        html.append("<h3 style='color:%s'>%s</h3>" % (c["acc2"], (tr("Versión %s%s\n") % (v, tr(" · ") + nombre if nombre else "")).strip()))
        lineas = [ln.strip() for ln in texto.splitlines() if ln.strip()]
        html.append("".join("<p style='margin-left:12px'>•  %s</p>" % ln[2:] if ln.startswith("- ") else "<p>%s</p>" % ln for ln in lineas))
    t = QTextBrowser()
    t.setHtml("".join(html))
    t.setMinimumHeight(360)
    d.cuerpo.addWidget(t, 1)
    d.botonera(boton(tr("Entendido"), True, cb=d.accept))
    d.centrar()
    d.show()
    return d


def al_abrir(ventana, primera_vez, actualizado):
    """Muestra las novedades una sola vez por versión (nunca en una instalación nueva). Devuelve el diálogo o None."""
    previa, cur = load_config().get("seen_version"), __version__
    if previa == cur:
        return None
    guardar_config(seen_version=cur)
    if cur not in novedades.NOTES or (primera_vez and not previa and not actualizado):
        return None
    return mostrar_novedades(ventana, versiones_nuevas(previa, cur))


def mostrar_error_previo(ventana, encontrado=None):
    try:
        encontrado = encontrado or diag.pending_crash()
    except Exception:
        return None
    if not encontrado:
        return None
    clave, txt = encontrado
    d = Dialogo(ventana, tr("Mezclón se cerró por un error"), 640)
    d.cuerpo.addWidget(etiqueta(tr("La última vez Mezclón se cerró por un error. Si querés, lo mandás a GitHub para que se arregle. No se envía nada solo: se abre una página con el informe ya escrito y lo mandás vos. No incluye tu nombre ni tus carpetas."), None, 600))
    caja = QPlainTextEdit(diag.issue_text(txt))
    caja.setReadOnly(True)
    caja.setMinimumHeight(240)
    d.cuerpo.addWidget(caja, 1)

    def cerrar():
        diag.mark_seen(clave)
        d.accept()

    def enviar():
        QGuiApplication.clipboard().setText(diag.issue_text(txt))
        webbrowser.open(diag.issue_url(txt))
        cerrar()
    d.botonera(boton(tr("Abrir informe en GitHub"), True, cb=enviar), boton(tr("Ahora no"), cb=cerrar))
    d.rejected.connect(lambda: diag.mark_seen(clave))
    d.centrar()
    d.show()
    return d
