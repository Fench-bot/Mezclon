"""Colores, fuentes y hoja de estilo (QSS) de la interfaz Qt. Bordes casi rectos (6 px), sin botones tipo píldora."""
import os

from .. import theme

FONTS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fonts")
RADIO = 6

DARK = dict(bg="#101218", panel="#1a1d26", side="#0b0d12", txt="#e9ecf2", dim="#8a91a3", acc="#19e6ff", acc2="#ff3bd4",
            edge="#2a2f3d", on="#06222a", hover="#232836")
LIGHT = dict(bg="#f3f5f9", panel="#ffffff", side="#e8ecf4", txt="#141a28", dim="#4a5368", acc="#006a85", acc2="#a0107a",
             edge="#c9d1e0", on="#ffffff", hover="#e3e8f1")


def colores(nombre=None):
    c = dict(LIGHT if (nombre or theme.THEME["name"]) == "light" else DARK)
    c["r"], c["r2"] = RADIO, RADIO + 2
    return c


def cargar_fuentes():
    from PySide6.QtGui import QFontDatabase
    for f in ("FiraSans-Regular.ttf", "FiraSans-SemiBold.ttf", "FiraSans-Bold.ttf", "Anton-Regular.ttf"):
        p = os.path.join(FONTS, f)
        if os.path.isfile(p):
            QFontDatabase.addApplicationFont(p)


def qss(c):
    return """
* { font-family: 'Fira Sans', 'Segoe UI'; font-size: 14px; color: %(txt)s; }
QWidget { background: %(bg)s; }
QLabel { background: transparent; }
#side { background: %(side)s; }
#logo { font-family: Anton; font-size: 24px; color: %(acc)s; letter-spacing: 3px; }
#nav { text-align: left; background: transparent; border: none; padding: 10px 12px; border-radius: %(r)spx; color: %(dim)s; font-weight: 600; }
#nav:hover { background: %(hover)s; color: %(txt)s; }
#nav[on="true"] { background: %(hover)s; color: %(acc)s; }
#add, #prim { background: %(acc)s; color: %(on)s; border: none; border-radius: %(r)spx; padding: 10px 16px; font-weight: 700; letter-spacing: 1px; }
#add:hover, #prim:hover { background: %(acc2)s; }
#sec { background: %(panel)s; border: 1px solid %(edge)s; border-radius: %(r)spx; padding: 8px 14px; font-weight: 600; }
#sec:hover { background: %(hover)s; }
#h3 { color: %(dim)s; font-weight: 700; font-size: 13px; }
#lrow { background: transparent; border-radius: %(r)spx; } #lrow:hover { background: %(hover)s; }
#lt { font-weight: 700; background: transparent; } #cs { color: %(dim)s; font-size: 12px; background: transparent; }
#h1 { font-family: Anton; font-size: 32px; letter-spacing: 1px; }
#h2 { font-family: Anton; font-size: 19px; letter-spacing: 1px; }
#dim { color: %(dim)s; }
#card { background: %(panel)s; border-radius: %(r2)spx; border: 1px solid transparent; }
#card[hot="true"] { background: %(hover)s; border: 1px solid %(edge)s; }
#ct { font-weight: 700; margin-top: 8px; background: transparent; }
#fab { background: %(acc)s; color: %(on)s; border: none; border-radius: %(r)spx; font-size: 16px; font-weight: 700; }
#fab:hover { background: %(acc2)s; }
#ctl { background: transparent; border: none; font-size: 18px; border-radius: %(r)spx; } #ctl:hover { background: %(hover)s; }
QLineEdit { background: %(panel)s; border: 1px solid %(edge)s; border-radius: %(r)spx; padding: 0 16px; selection-background-color: %(acc)s; }
QLineEdit:focus { border: 1px solid %(acc)s; }
#chip { background: transparent; border: none; border-radius: %(r)spx; padding: 7px; } #chip:hover { background: %(hover)s; }
QComboBox { background: %(panel)s; border: 1px solid %(edge)s; border-radius: %(r)spx; padding: 6px 12px; }
QComboBox::drop-down { border: none; width: 20px; }
QComboBox QAbstractItemView { background: %(panel)s; border: 1px solid %(edge)s; selection-background-color: %(hover)s; outline: 0; }
QCheckBox, QRadioButton { spacing: 8px; background: transparent; }
QCheckBox::indicator, QRadioButton::indicator { width: 15px; height: 15px; border: 1px solid %(dim)s; border-radius: 3px; background: %(panel)s; }
QRadioButton::indicator { border-radius: 8px; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked { background: %(acc)s; border: 1px solid %(acc)s; }
QHeaderView { background: transparent; }
QHeaderView::section { background: transparent; border: none; border-bottom: 1px solid %(edge)s; padding: 6px; color: %(dim)s; font-weight: 700; }
QTableWidget, QTableView, QListWidget, QTextBrowser, QPlainTextEdit { background: %(bg)s; border: 1px solid %(edge)s; border-radius: %(r)spx; gridline-color: %(edge)s; selection-background-color: %(hover)s; selection-color: %(txt)s; }
QTableCornerButton::section { background: transparent; border: none; }
QMenu { background: %(panel)s; border: 1px solid %(edge)s; padding: 4px; } QMenu::item { padding: 7px 22px; border-radius: 4px; } QMenu::item:selected { background: %(hover)s; color: %(acc)s; }
QToolTip { background: %(panel)s; color: %(txt)s; border: 1px solid %(edge)s; padding: 4px 6px; }
#pill { background: %(panel)s; border: 1px solid %(edge)s; border-radius: %(r)spx; padding: 6px 14px; }
#bar { background: %(side)s; border-top: 1px solid %(edge)s; }
QSlider::groove:horizontal { height: 4px; background: %(edge)s; border-radius: 2px; }
QSlider::sub-page:horizontal { background: %(acc)s; border-radius: 2px; }
QSlider::handle:horizontal { background: %(txt)s; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }
QScrollArea { border: none; }
QScrollBar:vertical { width: 10px; background: transparent; } QScrollBar::handle:vertical { background: %(edge)s; border-radius: 5px; } QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
""" % c
