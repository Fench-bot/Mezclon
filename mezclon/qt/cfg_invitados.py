"""Pestaña Invitados y pedidos: tapa cerrada, duración máxima de pedidos, prioridad y avisos de pedidos nuevos."""
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLineEdit

from .. import guests
from ..i18n import tr
from ..profiles import genre_label
from .cfg_base import PaginaScroll, SpinSinRueda
from .cfg_estado import guardar


def construir(v):
    dj = v.dj
    pg = PaginaScroll()

    lc = pg.seccion(tr("Notebook cerrada"))

    def on_lid(x):
        dj.lid_mode = x
        guardar(dj)
    lc.opcion(tr("Seguir sonando con la tapa cerrada"),
              tr("Mientras hay una sesión con pedidos de invitados, cerrar la tapa no suspende la notebook y la pantalla se apaga sola. "
                 "Al terminar, Windows vuelve a como lo tenías. ") + tr(guests.HEAT_WARNING), dj.lid_mode, on_lid)

    mc = pg.seccion(tr("Duración máxima de un pedido (minutos)"))
    mc.texto(tr("Según el género de la sesión. Sirve para que no entren mixes ni videos con varias canciones."))
    grid = QGridLayout()
    grid.setHorizontalSpacing(10)
    spins = {}

    def on_max(*_):
        for g, sp in spins.items():
            dj.guest_max[g] = int(max(1, min(30, sp.value())))
        guardar(dj)
    for i, g in enumerate(guests.DEFAULT_MAX_MIN):
        r, c = i % 6, (i // 6) * 2
        grid.addWidget(QLabel(genre_label(g)), r, c)
        sp = SpinSinRueda()
        sp.setRange(1, 30)
        sp.setValue(int(dj.guest_max.get(g, guests.DEFAULT_MAX_MIN[g])))
        sp.setFixedWidth(70)
        sp.editingFinished.connect(on_max)
        sp.valueChanged.connect(on_max)
        grid.addWidget(sp, r, c + 1)
        spins[g] = sp
    fila = QHBoxLayout()
    fila.addLayout(grid)
    fila.addStretch()
    mc.lay.addLayout(fila)
    pg.max_spins = spins

    pc = pg.seccion(tr("Prioridad a los invitados"))
    pc.texto(tr("Los temas pedidos por invitados y tus favoritos (★) tienen este % de ventaja para ser el próximo, "
                "pero solo si se mezclan bien con el que suena (tempo y tono parecidos). Los pedidos, además, tienen que ser del género de la fiesta. 0 = sin ventaja."))
    fb = QHBoxLayout()
    boost = SpinSinRueda()
    boost.setRange(0, 90)
    boost.setSingleStep(5)
    boost.setValue(int(dj.guest_boost))
    boost.setFixedWidth(80)

    def on_boost(*_):
        dj.guest_boost = int(max(0, min(90, boost.value())))
        guardar(dj)
    boost.valueChanged.connect(on_boost)
    fb.addWidget(boost)
    fb.addWidget(QLabel("%"))
    fb.addStretch()
    pc.lay.addLayout(fb)
    pg.boost = boost

    nc = pg.seccion(tr("Avisos de pedidos nuevos"))

    def on_host(x):
        dj.notify_host = x
        guardar(dj)
    nc.opcion(tr("Aviso en esta compu (sin sonido)"),
              tr("Parpadea la barra de tareas y se muestra en el botón Invitados cuando llega un pedido. Nunca suena ni corta la música. "
                 "El celular de administrador puede sonar o vibrar si tocás «Activar avisos» en su panel."), dj.notify_host, on_host)
    topic = QLineEdit(dj.ntfy_topic)
    topic.setReadOnly(True)
    topic.setMaximumWidth(360)

    def on_ntfy(x):
        if x and not dj.ntfy_topic:
            dj.ntfy_topic = guests.new_ntfy_topic()
            topic.setText(dj.ntfy_topic)
        dj.ntfy_on = x
        guardar(dj)
    pg.ntfy = nc.opcion(tr("Avisar también al celular con la app ntfy"),
                        tr("Llega aunque el celular esté bloqueado. Instalá la app ntfy, suscribite al tema de abajo y listo. "
                           "Necesita internet y el título del pedido pasa por ntfy.sh."), dj.ntfy_on, on_ntfy)
    nc.lay.addWidget(topic)
    pg.cerrar()
    return pg
