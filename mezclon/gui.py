"""Interfaz gráfica."""
import io
import os
import sys
import math
import time
import threading
import queue
import re

import numpy as np
from scipy import signal

from .i18n import tr
from . import guests
from . import novedades, tutorial
from .analysis import NORM
from .config import CONFIG_PATH, DEFAULTS, load_config, save_config
from .constants import APP_NAME, DATA_DIR, SR
from .core import ARCS, DJ, RECENT_STARTS
from .engine import MASTER_BANDS, master_sos
from .icon import ICON_PNG
from .libs import ver_tuple
from .media import QUALITIES, cache_size, clear_cache, human, playlist_kind
from .power import keep_awake
from .profiles import AUDIO_EXT, MOVES, PROFILES, genre_label, guess_genre
from .remote import play_test_tone
from .stats import STATS_PATH, fmt_minutes, load_stats, save_stats
from . import theme
from . import iconos
from . import winframe
from . import compartir
from .legal import license_line, license_status
from .theme import MESA as M, T, _G, blend
from .updater import GITHUB_REPO, can_self_install, describe_updates, find_updates, prepare_updates, restart_program, verify_copy, ytdlp_version
from .util import fmt
from . import wrapped
from . import aipack
from . import diag, salida
from . import library
from . import net
from . import i18n
from .i18n import LANGS
from .analysis import key_cost
from .biblioteca import LIMITS_GB, fmt_dur, search as bib_search, thumb_png, url_for as bib_url
from .movil import MOVIL_URL, QR_PNG
from .version import __version__

LOUD_STEPS = [(-20.0, "Bajo"), (-17.5, "Normal"), (-15.0, "Alto")]       # sonoridad objetivo (escala aprox. de LUFS)


def run_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, simpledialog

    _c0 = load_config()
    i18n.set_lang(_c0["lang"] or i18n.system_lang())
    theme.set_theme(_c0["theme"])            # los colores se leen acá, no al importar: no dependen del orden de los imports
    BG, PANEL, TXT, DIM, ACC, ACC2 = theme.BG, theme.PANEL, theme.TXT, theme.DIM, theme.ACC, theme.ACC2
    dj = DJ()
    try:
        from tkinterdnd2 import TkinterDnD, DND_FILES
        root = TkinterDnD.Tk()
    except Exception:
        DND_FILES = None
        root = tk.Tk()
    root.title(APP_NAME)
    try:
        root.iconphoto(True, tk.PhotoImage(data=ICON_PNG))
    except Exception:
        pass
    root.geometry("%dx%d" % (min(1120, root.winfo_screenwidth() - 20), min(760, root.winfo_screenheight() - 90)))
    geom0 = _c0.get("geom") or ""
    m_ = re.match(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)(!z)?$", str(geom0))
    if m_:                                                                  # vuelve donde la dejaste, si todavía entra en alguna pantalla
        gw, gh, gx0, gy0 = (int(m_.group(i)) for i in range(1, 5))
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        if 600 <= gw <= sw + 20 and 400 <= gh <= sh + 20 and -gw + 120 < gx0 < sw - 120 and -10 < gy0 < sh - 120:
            root.geometry("%dx%d+%d+%d" % (gw, gh, gx0, gy0))
            if m_.group(5):
                root.after(60, lambda: root.state("zoomed"))
    root.configure(bg=BG)

    st = ttk.Style()
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure(".", background=BG, foreground=TXT, fieldbackground=PANEL)
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=TXT)
    st.configure("TButton", background=PANEL, foreground=TXT, padding=5, bordercolor=T("#2f3548"),
                 lightcolor=PANEL, darkcolor=PANEL, focuscolor=PANEL)
    st.map("TButton", background=[("active", T("#1c2c3a")), ("disabled", T("#13303b"))],
           bordercolor=[("active", ACC), ("disabled", ACC)], lightcolor=[("active", T("#1c2c3a"))], darkcolor=[("active", T("#1c2c3a"))])
    st.configure("Bar.TButton", padding=(3, 5))                                     # botones de la barra de abajo: más angostos para que entren con ícono
    st.configure("BarAccent.TButton", padding=(3, 5), background=ACC, foreground=T("#06222a"), bordercolor=ACC, lightcolor=ACC, darkcolor=ACC,
                 font=("TkDefaultFont", 9, "bold"))
    st.map("BarAccent.TButton", background=[("active", T("#6ff1ff"))], bordercolor=[("active", T("#ffffff"))],
           lightcolor=[("active", T("#6ff1ff"))], darkcolor=[("active", T("#6ff1ff"))])
    st.configure("Accent.TButton", background=ACC, foreground=T("#06222a"), bordercolor=ACC, lightcolor=ACC, darkcolor=ACC,
                 padding=5, font=("TkDefaultFont", 9, "bold"))
    st.map("Accent.TButton", background=[("active", T("#6ff1ff"))], bordercolor=[("active", T("#ffffff"))],
           lightcolor=[("active", T("#6ff1ff"))], darkcolor=[("active", T("#6ff1ff"))])
    st.configure("TCheckbutton", background=BG, foreground=TXT, indicatorbackground=PANEL, indicatorforeground=T("#06222a"))
    st.map("TCheckbutton", indicatorbackground=[("selected", ACC)], background=[("active", BG)])
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TXT, rowheight=22, borderwidth=0,
                 bordercolor=T("#2f3548"), lightcolor=PANEL, darkcolor=PANEL)
    st.configure("Treeview.Heading", background=T("#1d2430"), foreground=ACC, bordercolor=T("#2f3548"))
    st.map("Treeview", background=[("selected", T("#15485c"))], foreground=[("selected", TXT)])
    st.configure("TNotebook", background=BG, bordercolor=T("#2f3548"), tabmargins=(0, 4, 0, 0))
    st.configure("TNotebook.Tab", background=PANEL, foreground=DIM, padding=(16, 6), bordercolor=T("#2f3548"))
    st.map("TNotebook.Tab", background=[("selected", BG), ("active", T("#232a3a"))], foreground=[("selected", ACC), ("active", TXT)])
    st.configure("Horizontal.TScale", background=ACC, troughcolor=T("#252a38"), bordercolor=T("#2f3548"), lightcolor=ACC, darkcolor=ACC)
    st.configure("Vertical.TScrollbar", background=T("#2a3447"), troughcolor=BG, bordercolor=BG, arrowcolor=ACC, lightcolor=T("#2a3447"), darkcolor=T("#2a3447"))
    st.map("Vertical.TScrollbar", background=[("active", T("#35506a"))])
    st.configure("Cyan.Horizontal.TProgressbar", troughcolor=T("#252a38"), background=ACC, bordercolor=T("#2f3548"),
                 lightcolor=ACC, darkcolor=ACC)
    st.configure("TEntry", bordercolor=T("#2f3548"), lightcolor=PANEL, darkcolor=PANEL, insertcolor=TXT)
    st.map("TEntry", bordercolor=[("focus", ACC)])
    st.configure("TSpinbox", bordercolor=T("#2f3548"), lightcolor=PANEL, darkcolor=PANEL, arrowcolor=ACC, background=PANEL)
    st.map("TSpinbox", bordercolor=[("focus", ACC)])
    st.configure("TCombobox", bordercolor=T("#2f3548"), lightcolor=PANEL, darkcolor=PANEL, arrowcolor=ACC, background=PANEL)
    st.map("TCombobox", bordercolor=[("focus", ACC)])
    st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TXT)],
           selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TXT)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TXT)

    first_run = not os.path.exists(CONFIG_PATH)          # primera vez que se abre en esta compu
    cfg = load_config()
    ICPX = max(14, int(round(root.winfo_fpixels("1i") / 96.0 * 16)))
    ACCFG = T("#06222a")

    def ic(name, fg=None, px=None):
        """Ícono propio (ver iconos.py) con el color del texto de su lugar y el detalle de acento."""
        return iconos.photo(name, px or ICPX, fg or TXT, ACC)

    def seticon(w, name, text="", fg=None, px=None, gap="  "):
        """Pone un ícono propio a la izquierda del texto (sin emojis). Sirve para botones, etiquetas y desplegables."""
        t = iconos.strip(text)
        if fg is None:
            try:
                fg = str(w.cget("fg"))
            except tk.TclError:
                fg = TXT
        w.config(image=ic(name, fg, px), text=(gap + t) if t else "", compound="left")

    def ibtn(parent, name, text, **kw):
        """Botón ttk con ícono propio. Si es el botón destacado, el ícono toma el color de su texto."""
        b = ttk.Button(parent, **kw)
        bset(b, name, text, ACCFG if kw.get("style") == "Accent.TButton" else None)
        return b

    def mi(name, text):
        """Opciones de un menú contextual: ícono propio con el color del texto del tema y texto sin emoji."""
        return dict(label=iconos.strip(text), image=ic(name, TXT, 15), compound="left")

    def bset(btn, name, text, fg=None):
        """Igual que seticon, para botones ttk (no tienen color de texto propio: se usa el del tema o el del botón destacado)."""
        btn.config(image=ic(name, fg or TXT, ICPX - 2), text=" " + iconos.strip(text), compound="left")

    top = ttk.Frame(root, padding=8)
    top.pack(fill="x")
    # barra superior estilo reproductor: atrás / adelante / inicio, buscador central y Configuración
    nbar = tk.Frame(root, bg=BG)
    nbar.pack(fill="x", padx=10, pady=(8, 0), before=top)
    hist = {"st": ["now"], "i": 0, "skip": False}
    hbtn = {}

    def hist_go(d):
        j = hist["i"] + d
        if 0 <= j < len(hist["st"]) and not party["on"]:
            hist["i"] = j
            hist["skip"] = True
            try:
                goto(hist["st"][j])
            finally:
                hist["skip"] = False

    def hist_paint():
        for k, d in (("back", -1), ("fwd", 1)):
            on = 0 <= hist["i"] + d < len(hist["st"])
            hbtn[k].config(image=ic(hbtn[k].ico, TXT if on else T("#3b4256")), cursor="hand2" if on else "arrow")

    def round_btn(icon, cmd, key=None):
        b_ = tk.Label(nbar, image=ic(icon), bg=PANEL, width=ICPX + 18, pady=5, cursor="hand2")
        b_.ico = icon
        b_.pack(side="left", padx=(0, 6))
        b_.bind("<Button-1>", lambda e: cmd())
        b_.bind("<Enter>", lambda e: b_.config(bg=T("#232a3a")))
        b_.bind("<Leave>", lambda e: b_.config(bg=PANEL))
        if key:
            hbtn[key] = b_
        return b_
    round_btn("atras", lambda: hist_go(-1), "back")
    round_btn("adelante", lambda: hist_go(1), "fwd")
    round_btn("inicio", lambda: goto("home"), "home")
    sbox = tk.Frame(nbar, bg=PANEL, highlightthickness=1, highlightbackground=T("#2f3548"), highlightcolor=ACC)
    sbox.pack(side="left", padx=(14, 0), ipady=3)
    tk.Label(sbox, image=ic("buscar", DIM, 15), bg=PANEL).pack(side="left", padx=(10, 2))
    navq = tk.StringVar()
    nent = tk.Entry(sbox, textvariable=navq, width=46, bg=PANEL, fg=TXT, insertbackground=TXT, relief="flat", highlightthickness=0)
    nent.pack(side="left", padx=(0, 10), ipady=2)
    nhint = tk.Label(sbox, text=tr("¿Qué querés escuchar? (tema o link de YouTube)"), bg=PANEL, fg=DIM)
    nhint.place(x=34, rely=0.5, anchor="w")
    nhint.bind("<Button-1>", lambda e: nent.focus_set())
    nent.bind("<FocusIn>", lambda e: nhint.place_forget())
    nent.bind("<FocusOut>", lambda e: None if navq.get() else nhint.place(x=34, rely=0.5, anchor="w"))

    def nav_search(ev=None):
        t = navq.get().strip()
        if not t:
            return
        navq.set("")
        if compartir.es_codigo(t):                                  # pegaste el código de una lista que te compartieron
            return import_shared(t)
        goto("search")
        libapi["search"](t)
    nent.bind("<Return>", nav_search)
    cfgbtn = ttk.Button(nbar, text=iconos.strip(tr("⚙ Configuración")), width=14, command=lambda: show_settings(not view["settings"]))
    names = [tr("Automático (por carpeta)")] + [genre_label(k) for k in PROFILES]
    keys = ["auto"] + list(PROFILES)
    genre = ttk.Combobox(top, values=names, state="readonly", width=22)
    genre.current(0)
    genre.pack(side="right")
    ttk.Label(top, text=tr("Género:")).pack(side="right", padx=4)
    genre.bind("<<ComboboxSelected>>", lambda ev: dj.set_genre(keys[genre.current()]))

    smart = tk.BooleanVar(value=cfg["smart"])
    rep = tk.BooleanVar(value=cfg["repeat"])
    fxv = tk.BooleanVar(value=cfg["fx"])
    cleanv = tk.BooleanVar(value=cfg["clean"])
    askv = tk.BooleanVar(value=cfg["ask_dir"])
    net.set_mode(cfg["net_mode"])
    net.set_cookies(cfg["yt_cookies"])
    updv = tk.BooleanVar(value=cfg["auto_update"])
    normv = tk.BooleanVar(value=cfg["norm"])
    harmv = tk.BooleanVar(value=cfg["harmonic"])
    dj.arc = cfg["energy_arc"] if cfg["energy_arc"] in ARCS else "ola"
    dj.cache_gb = cfg["cache_gb"] if cfg["cache_gb"] in LIMITS_GB else 2
    arecv = tk.BooleanVar(value=cfg["auto_rec"])
    NORM["on"], dj.harmonic, dj.auto_rec = cfg["norm"], cfg["harmonic"], cfg["auto_rec"]
    NORM["level"], NORM["target"] = bool(cfg["norm_level"]), float(cfg["norm_target"])
    levv = tk.BooleanVar(value=NORM["level"])
    aiv = tk.BooleanVar(value=cfg["ai_on"])
    aigv = tk.BooleanVar(value=cfg["ai_gpu"])
    aipack.CFG["on"], aipack.CFG["gpu"] = bool(cfg["ai_on"]), bool(cfg["ai_gpu"])
    dj.rec_dir = os.path.join(cfg["save_dir"], "Sets")
    party = {"on": False, "saved": [], "after": None, "t0": 0.0, "swallow": False}
    guestv = tk.BooleanVar(value=cfg["guests_on"])
    lidv = tk.BooleanVar(value=cfg["lid_mode"])
    maxv = {g: tk.StringVar(value=str(cfg["guest_max"][g])) for g in guests.DEFAULT_MAX_MIN}
    dj.guests_on, dj.lid_mode, dj.guest_max = cfg["guests_on"], cfg["lid_mode"], dict(cfg["guest_max"])
    boostv = tk.StringVar(value=str(cfg["guest_boost"]))
    hostv = tk.BooleanVar(value=cfg["notify_host"])
    ntfyv = tk.BooleanVar(value=cfg["ntfy_on"])
    topicv = tk.StringVar(value=cfg["ntfy_topic"])
    dj.recent_starts = [k for k in cfg["recent_starts"] if isinstance(k, str)][:RECENT_STARTS]
    dj.guest_boost, dj.notify_host, dj.ntfy_on, dj.ntfy_topic = cfg["guest_boost"], cfg["notify_host"], cfg["ntfy_on"], cfg["ntfy_topic"]
    dj.stats = load_stats()
    dj.guest_msg = cfg["guest_msg"]
    favset = set(cfg["favs"])
    msgv = tk.StringVar(value=cfg["guest_msg"])
    openv = tk.BooleanVar(value=True)
    dj.name_required = cfg["name_required"]
    namev = tk.BooleanVar(value=cfg["name_required"])
    wrapv = tk.BooleanVar(value=cfg["wrapped_on"])
    langv = tk.StringVar(value=LANGS[i18n.get_lang()])
    ecov = tk.BooleanVar(value=bool(cfg.get("eco", False)))
    themev = tk.StringVar(value=tr("Claro") if cfg["theme"] == "light" else tr("Oscuro"))
    filterv = tk.StringVar()
    sortst = {"col": None, "rev": False}
    saved = {"stats": 0.0, "msg": cfg["guest_msg"]}
    guests.lid_mode_off(DATA_DIR)          # si la sesión anterior se cortó sin restaurar la tapa, se restaura ahora
    upd_state = {"last": cfg["last_check"]}
    seen = {"v": cfg["seen_version"]}
    dj.smart, dj.repeat, dj.engine.fx_on, dj.clean = cfg["smart"], cfg["repeat"], cfg["fx"], cfg["clean"]
    dj.engine.dj_mode = bool(cfg.get("dj_mode", True))
    eq_vals = list(cfg["eq"])
    dj.save_quality = cfg["quality"]
    dj.preview_dev = cfg["preview_dev"]
    pplayer = salida.Player()
    dj.engine.meq.set_gains(eq_vals)
    view = {"settings": False, "guests": False}
    wrp = {"v": cfg.get("wr_preset", "auto") if cfg.get("wr_preset") in wrapped.PRESETS else "auto"}

    def persist():
        save_config({"smart": smart.get(), "repeat": rep.get(), "fx": fxv.get(), "clean": cleanv.get(),
                     "save_dir": last_dir["v"], "ask_dir": askv.get(), "quality": dj.save_quality,
                     "auto_update": updv.get(), "net_mode": net.get_mode(), "yt_cookies": net.get_cookies(), "last_check": upd_state["last"],
                     "norm": normv.get(), "norm_level": levv.get(), "norm_target": NORM["target"], "harmonic": harmv.get(), "energy_arc": dj.arc, "cache_gb": dj.cache_gb, "auto_rec": arecv.get(), "ai_on": aiv.get(), "ai_gpu": aigv.get(),
                     "guests_on": guestv.get(), "lid_mode": lidv.get(), "guest_max": dict(dj.guest_max),
                     "guest_boost": dj.guest_boost, "notify_host": dj.notify_host, "ntfy_on": dj.ntfy_on,
                     "ntfy_topic": dj.ntfy_topic, "recent_starts": list(dj.recent_starts), "seen_version": seen["v"],
                     "eq": list(eq_vals), "theme": "light" if themev.get() == tr("Claro") else "dark",
                     "music_root": lib["root"], "setup_done": lib["done"], "guest_msg": dj.guest_msg, "name_required": namev.get(), "wrapped_on": wrapv.get(), "wr_preset": wrp["v"], "preview_dev": dj.preview_dev, "lang": next((k for k, v in LANGS.items() if v == langv.get()), "es"), "favs": sorted(favset)[:400], "dj_mode": djv.get(), "eco": ecov.get()})

    # ---- barra inferior (siempre visible) y zona central elástica: mesa + lista
    strip = tk.Canvas(root, height=3, bg=BG, highlightthickness=0)
    strip.pack(fill="x")

    def paint_strip(_e=None):
        strip.delete("all")
        w = max(strip.winfo_width(), 2)
        for i in range(0, w, 6):
            strip.create_rectangle(i, 0, i + 6, 3, fill=blend(ACC, ACC2, i / w), outline="")
    strip.bind("<Configure>", paint_strip)

    sbar = ttk.Frame(root)
    sbar.pack(fill="x", side="bottom", padx=10, pady=(0, 6))
    status = ttk.Label(sbar, text="", foreground=T("#9aa3b5"))
    status.pack(side="left", fill="x", expand=True)
    aboutl = tk.Label(sbar, fg=ACC, bg=BG, cursor="hand2", font=("TkDefaultFont", 9))
    seticon(aboutl, "info", tr("ⓘ Acerca de"), ACC, 13, " ")
    aboutl.pack(side="right")
    aboutl.bind("<Button-1>", lambda e: show_about())
    offl = tk.Label(sbar, text="", fg=ACC, bg=BG, cursor="hand2", font=("TkDefaultFont", 9))
    offl.pack(side="right")
    engl = tk.Label(sbar, text="", fg=DIM, bg=BG, cursor="hand2", font=("TkDefaultFont", 9))
    engl.pack(side="right")
    numl = tk.Label(sbar, fg=ACC, bg=BG, cursor="hand2", font=("TkDefaultFont", 9))
    seticon(numl, "numeros", tr("📊 Mis números  "), ACC, 13, " ")
    numl.pack(side="right", padx=(0, 6))
    numl.bind("<Button-1>", lambda e: show_numbers())
    def offline_refresh():
        offline_refresh_now()
        root.after(2500, offline_refresh)

    def offline_click(ev=None):
        net.set_mode("auto" if net.get_mode() == "offline" else "offline")
        try:
            nbox.current(nkeys.index(net.get_mode()))
        except Exception:
            pass
        persist()
        offline_refresh_now()
        threading.Thread(target=dj.offline_check, daemon=True).start()

    def offline_refresh_now():
        try:
            manual = net.get_mode() == "offline"
            off = manual or net.offline()
            seticon(offl, "sinred" if off else "señal", (tr("📴 Sin internet (tocá para volver)  ") if manual else tr("📴 Sin internet detectado  ")) if off else tr("📶 En línea · tocá para trabajar sin internet  "),
                    ACC2 if off else DESC, 13, " ")
            offl.config(fg=ACC2 if off else DESC)
        except Exception:
            pass
    offl.bind("<Button-1>", offline_click)
    root.after(800, offline_refresh)

    def engine_refresh():
        try:
            key, txt = dj.engine_label()
            seticon(engl, "ia" if key == "ia" else "config", txt + "  ", ACC if key == "ia" else DIM, 13, " ")
            engl.config(fg=ACC if key == "ia" else DIM)
        except Exception:
            pass
        root.after(1500, engine_refresh)

    def engine_click(ev=None):
        st, txt = aipack.status()
        messagebox.showinfo(tr("Motor de mezcla"), tr("Mezclón IA: analiza los temas con el modelo del Paquete IA (beats y compases más precisos).\n"
                                                      "Mezclón clásico: el análisis propio de siempre, que mezcla igual de bien en casi todos los casos.\n\n"
                                                      "Paquete IA: %s") % txt, parent=root)
    engl.bind("<Button-1>", engine_click)
    root.after(600, engine_refresh)
    ctl = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground=T("#262e42"))
    ctl.pack(fill="x", side="bottom", padx=10, pady=(4, 2))
    ctl.columnconfigure(0, weight=1, minsize=120)
    ctl.columnconfigure(1, weight=4, minsize=525)
    ctl.columnconfigure(2, weight=1, minsize=375)
    zl = tk.Frame(ctl, bg=PANEL)
    zl.grid(row=0, column=0, sticky="nsew", padx=10, pady=6)
    zc = tk.Frame(ctl, bg=PANEL)
    zc.grid(row=0, column=1, sticky="nsew", pady=6)
    zr = tk.Frame(ctl, bg=PANEL)
    zr.grid(row=0, column=2, sticky="nsew", padx=10, pady=6)
    # zona izquierda: qué suena
    np_img = tk.Label(zl, text="♫", fg=DIM, bg=T("#232a3a"), width=8, height=3)
    np_img.pack(side="left", padx=(0, 10))
    npt = tk.Frame(zl, bg=PANEL)
    npt.pack(side="left", fill="x", expand=True)
    np_title = tk.Label(npt, text=tr("Nada sonando"), fg=TXT, bg=PANEL, anchor="w", justify="left", wraplength=100, font=("TkDefaultFont", 9, "bold"))
    np_title.pack(fill="x")
    np_sub = tk.Label(npt, text="", fg=DIM, bg=PANEL, anchor="w")
    np_sub.pack(fill="x")
    # zona central: controles y progreso
    crow = tk.Frame(zc, bg=PANEL)
    crow.pack()
    playbtn = ttk.Button(crow, text=iconos.strip(tr("▶ Iniciar")), style="BarAccent.TButton", command=dj.play)
    bset(playbtn, "play", tr("▶ Iniciar"), ACCFG)
    playbtn.pack(side="left", padx=2)
    pbtn = ttk.Button(crow, style="Bar.TButton", command=lambda: dj.pause())
    bset(pbtn, "pausa", tr("⏸ Pausar"))
    pbtn.pack(side="left", padx=2)
    stopbtn = ttk.Button(crow, style="Bar.TButton", command=lambda: on_stop())
    bset(stopbtn, "stop", tr("■ Detener"))
    stopbtn.pack(side="left", padx=2)
    skipbtn = ttk.Button(crow, style="Bar.TButton", command=dj.engine.skip)
    bset(skipbtn, "siguiente", tr("⏭ Mezclar ya"))
    skipbtn.pack(side="left", padx=2)
    prow = tk.Frame(zc, bg=PANEL)
    prow.pack(fill="x", padx=14, pady=(8, 0))
    np_t0 = tk.Label(prow, text="0:00", fg=DIM, bg=PANEL, width=5, anchor="e")
    np_t0.pack(side="left")
    np_t1 = tk.Label(prow, text="0:00", fg=DIM, bg=PANEL, width=5, anchor="w")
    np_t1.pack(side="right")
    np_bar = tk.Canvas(prow, height=6, bg=PANEL, highlightthickness=0)
    np_bar.pack(side="left", fill="x", expand=True, padx=6)
    # zona derecha: modo DJ, volumen y herramientas
    rrow1 = tk.Frame(zr, bg=PANEL)
    rrow1.pack(anchor="e")
    djv = tk.BooleanVar(value=dj.engine.dj_mode)

    def on_djmode():
        dj.engine.dj_mode = djv.get()
        dj.log(tr("Modo DJ: ") + (tr("mezcla automática") if djv.get() else tr("tema a tema")))
        persist()
    djsw = ttk.Checkbutton(rrow1, text=tr("Modo DJ"), variable=djv, command=on_djmode)
    djsw.pack(side="right", padx=(10, 2))
    volv = tk.Label(rrow1, text="50", fg=DIM, bg=PANEL, width=3, anchor="w")
    volv.pack(side="right")

    def on_vol(v):
        n = int(round(float(v)))
        volv.config(text=str(n))
        dj.engine.volume = n / 100.0
    vol = ttk.Scale(rrow1, from_=0, to=100, value=50, length=110, command=on_vol)
    vol.pack(side="right", padx=4)
    vol.bind("<MouseWheel>", lambda e: (vol.set(max(0, min(100, float(vol.get()) + (2 if e.delta > 0 else -2)))), "break")[-1])
    vol.bind("<Button-4>", lambda e: (vol.set(min(100, float(vol.get()) + 2)), "break")[-1])
    vol.bind("<Button-5>", lambda e: (vol.set(max(0, float(vol.get()) - 2)), "break")[-1])
    tk.Label(rrow1, image=ic("volumen", DIM, 16), bg=PANEL).pack(side="right")
    rrow2 = tk.Frame(zr, bg=PANEL)
    rrow2.pack(anchor="e", pady=(6, 0))
    prevbtn = ttk.Button(rrow2, style="Bar.TButton", command=lambda: show_preview())
    bset(prevbtn, "vista", tr("🎧 Vista previa"))
    prevbtn.pack(side="left", padx=2)
    recbtn = ttk.Button(rrow2, style="Bar.TButton", width=9, command=lambda: toggle_rec())
    bset(recbtn, "grabar", tr("● Grabar"))
    recbtn.pack(side="left", padx=2)
    partybtn = ttk.Button(rrow2, style="Bar.TButton", command=lambda: party_click())
    bset(partybtn, "candado", tr("🔒 Modo fiesta"))
    partybtn.pack(side="left", padx=2)

    def np_refresh():
        """Zona izquierda y barra de progreso de la barra de abajo."""
        cur_ = dj.engine.cur
        if cur_ is None or cur_.t is None:
            np_title.config(text=tr("Nada sonando"))
            if root.title() != APP_NAME:
                root.title(APP_NAME)
            np_sub.config(text="")
            np_img.config(image="", text="♫", width=8, height=3)
            frac, t0, t1 = 0.0, 0.0, 0.0
        else:
            e_ = cur_.t.entry
            np_title.config(text=e_.title[:80])
            tt_ = "%s  -  %s" % (e_.title[:60], APP_NAME)
            if root.title() != tt_:
                root.title(tt_)                                      # el título de la ventana (y de la barra de tareas) dice qué suena
            i_ = cur_.t.info
            np_sub.config(text=("%d BPM · %s" % (round(i_.bpm), getattr(i_, "key", None) or "–")) if i_ else "")
            t0, t1 = cur_.pos / SR, (i_.dur if i_ else 0.0)
            frac = min(1.0, t0 / t1) if t1 else 0.0
            img_ = None
            if e_.vid:
                want_covers([e_.vid], NPSIZE)
                img_ = cover(e_.vid, NPSIZE)
            if img_ is not None:
                np_img.config(image=img_, text="", width=NPSIZE[0], height=NPSIZE[1])
            else:
                np_img.config(image="", text="♫", width=8, height=3)
        w_ = max(2, np_bar.winfo_width())
        key_ = (fmt(t0), fmt(t1), int(w_ * frac), w_)
        if np_state.get("k") == key_:
            return
        np_state["k"] = key_
        np_t0.config(text=fmt(t0))
        np_t1.config(text=fmt(t1))
        np_bar.delete("all")
        np_bar.create_rectangle(0, 1, w_, 5, fill=T("#252a38"), outline="")
        np_bar.create_rectangle(0, 1, int(w_ * frac), 5, fill=ACC, outline="")
        if frac > 0:
            np_bar.create_oval(int(w_ * frac) - 4, 0, int(w_ * frac) + 4, 6, fill=TXT, outline="")
    NPSIZE = (96, 54)
    np_state = {}

    side = tk.Frame(root, bg=PANEL, width=252)
    side.pack(side="left", fill="y")
    side.pack_propagate(False)
    nav = {"cur": "now", "last": "now"}
    navbtn = {}
    navfull = {}

    navico = {"home": "inicio", "search": "buscar", "bib": "biblioteca", "now": "sonando", "cfg": "config"}

    def nav_paint(k, fg=None, bg=None):
        lb = navbtn[k]
        active = k == nav_key()
        fg = fg or (ACC if active else DIM)
        lb.config(fg=fg, bg=bg or (T("#1a2030") if active else PANEL))
        seticon(lb, navico[k], "" if slib["col"] else navfull[k], fg, gap="  ")

    def nav_item(key, text, cmd, parent=None, pady=1):
        lb = tk.Label(parent or side, fg=DIM, bg=PANEL, anchor="w", padx=14, pady=4, cursor="hand2")
        lb.pack(fill="x", padx=6, pady=pady)
        lb.bind("<Button-1>", lambda e: cmd())
        lb.bind("<Enter>", lambda e: nav_paint(key, TXT, lb.cget("bg")) if nav["cur"] != key else None)
        lb.bind("<Leave>", lambda e: nav_paint(key))
        navbtn[key] = lb
        navfull[key] = iconos.strip(text)
        seticon(lb, navico[key], text, DIM, gap="  ")
        return lb

    def nav_key():
        return {"guests": "now", "lists": "bib"}.get(nav["cur"], nav["cur"])

    sidelogo = tk.Label(side, text="MEZCLÓN", fg=ACC, bg=PANEL, font=("TkDefaultFont", 13, "bold"), anchor="w", padx=18)
    sidelogo.pack(fill="x", pady=(10, 8))
    for key, text in (("home", tr("🏠 Inicio")), ("search", tr("🔎 Buscar")), ("bib", tr("📚 Biblioteca")), ("now", tr("🎧 Sonando"))):
        nav_item(key, text, lambda k=key: goto(k))
    addbtn = tk.Label(side, fg=ACCFG, bg=ACC, pady=7, cursor="hand2", font=("TkDefaultFont", 10, "bold"))
    seticon(addbtn, "agregar", tr("＋ Agregar música"), ACCFG, gap="  ")
    addbtn.pack(fill="x", padx=14, pady=(10, 4))
    addmenu = tk.Menu(root, tearoff=0)
    for lbl_, cmd_ in ((tr("Link o playlist de YouTube"), lambda: add_url()), (tr("Archivos sueltos"), lambda: add_files()),
                       (tr("Carpeta"), lambda: add_folder()), (tr("Mi música (carpeta de música)"), lambda: load_library()),
                       (tr("Lista compartida (código)"), lambda: import_shared())):
        addmenu.add_command(label=lbl_, command=cmd_)
    addbtn.bind("<Button-1>", lambda e: addmenu.tk_popup(addbtn.winfo_rootx(), addbtn.winfo_rooty() + addbtn.winfo_height()))
    addbtns = [addbtn]
    tk.Frame(side, bg=T("#1d2230"), height=1).pack(fill="x", padx=12, pady=8)
    nav_item("cfg", tr("⚙ Configuración"), lambda: show_settings(not view["settings"]), pady=8).pack_configure(side="bottom")
    # --- Tu biblioteca (estilo Spotify): filtros, orden, vista lista/cuadrícula y colapsable
    slib = {"chip": "lists", "q": tk.StringVar(), "sort": 0, "view": "list", "col": False}
    libhdr = tk.Frame(side, bg=PANEL)
    libhdr.pack(fill="x", padx=14)
    libtitle = tk.Label(libhdr, text=tr("Tu biblioteca"), fg=TXT, bg=PANEL, font=("TkDefaultFont", 10, "bold"))
    libtitle.pack(side="left")
    libcol = tk.Label(libhdr, text="«", fg=DIM, bg=PANEL, cursor="hand2", font=("TkDefaultFont", 12))
    libcol.pack(side="right")
    libnew = tk.Label(libhdr, image=ic("agregar", DIM, 16), bg=PANEL, cursor="hand2")
    libnew.pack(side="right", padx=6)
    libchips = tk.Frame(side, bg=PANEL)
    libchips.pack(fill="x", padx=12, pady=(8, 4))
    chipw = {}
    for k_, t_ in (("lists", tr("Listas")), ("songs", tr("Canciones"))):
        chipw[k_] = tk.Label(libchips, text=t_, bg=T("#232a3a"), fg=TXT, padx=10, pady=2, cursor="hand2")
        chipw[k_].pack(side="left", padx=(0, 6))
    libtools = tk.Frame(side, bg=PANEL)
    libtools.pack(fill="x", padx=12, pady=(2, 4))
    libq = tk.Entry(libtools, textvariable=slib["q"], width=9, bg=T("#232a3a"), fg=TXT, insertbackground=TXT, relief="flat", highlightthickness=0)
    libq.pack(side="left", fill="x", expand=True, ipady=3)
    libview = tk.Label(libtools, image=ic("cuadricula", DIM, 16), bg=PANEL, cursor="hand2")
    libview.pack(side="right", padx=(6, 0))
    libsort = tk.Label(libtools, text="", fg=DIM, bg=PANEL, cursor="hand2")
    libsort.pack(side="right", padx=(6, 0))
    libwrap = tk.Frame(side, bg=PANEL)
    libwrap.pack(fill="both", expand=True, padx=(6, 0))
    libcv = tk.Canvas(libwrap, bg=PANEL, highlightthickness=0, width=100)
    libsb = ttk.Scrollbar(libwrap, orient="vertical", command=libcv.yview)
    libcv.configure(yscrollcommand=libsb.set)
    libsb.pack(side="right", fill="y")
    libcv.pack(side="left", fill="both", expand=True)
    sidelists = tk.Frame(libcv, bg=PANEL)
    libwin = libcv.create_window(0, 0, window=sidelists, anchor="nw")
    sidelists.bind("<Configure>", lambda e: libcv.configure(scrollregion=libcv.bbox("all")))
    libcv.bind("<Configure>", lambda e: libcv.itemconfigure(libwin, width=e.width))

    mid = ttk.Frame(root)
    mid.pack(fill="both", expand=True, padx=10, pady=4)
    mid.columnconfigure(0, weight=1)
    mid.rowconfigure(0, weight=2, uniform="m")
    mid.rowconfigure(1, weight=1, uniform="m")
    cv = tk.Canvas(mid, width=900, height=300, bg=M["canvas"], highlightthickness=0)
    cv.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
    gx = _G(cv)
    tf = ttk.Frame(mid)
    tf.grid(row=1, column=0, sticky="nsew")
    tree = ttk.Treeview(tf, columns=("t", "g", "b", "s"), show="headings", height=6, selectmode="extended")
    HEADS = (("t", tr("Título"), 500), ("g", tr("Género"), 110), ("b", "BPM", 70), ("s", tr("Estado"), 130))

    def sort_by(c):
        if sortst["col"] == c:
            if sortst["rev"]:
                sortst["col"], sortst["rev"] = None, False       # tercer clic: vuelve al orden de la lista
            else:
                sortst["rev"] = True
        else:
            sortst["col"], sortst["rev"] = c, False
        for k, txt, _w in HEADS:
            tree.heading(k, text=txt + (" ▼" if sortst["rev"] else " ▲") if k == sortst["col"] else txt)
        refresh_now()

    for c, txt, w in HEADS:
        tree.heading(c, text=txt, command=lambda c=c: sort_by(c))
        tree.column(c, width=w, anchor="w", stretch=(c == "t"))
    tbar = ttk.Frame(tf)
    tbar.pack(side="top", fill="x", pady=(0, 4))
    ttk.Button(tbar, style="Bar.TButton", text=tr("Limpiar lista"), command=lambda: dj.clear()).pack(side="right", padx=2)
    ttk.Button(tbar, style="Bar.TButton", text=tr("Duplicados"), command=lambda: find_dups()).pack(side="right", padx=2)
    ttk.Button(tbar, style="Bar.TButton", text=tr("Guardar todo"), command=lambda: save_all()).pack(side="right", padx=2)
    ttk.Button(tbar, style="Bar.TButton", text=tr("Guardar selección"), command=lambda: save_sel()).pack(side="right", padx=2)
    ttk.Button(tbar, style="Bar.TButton", text=tr("Eliminar selección"), command=lambda: delete_sel()).pack(side="right", padx=2)
    ttk.Button(tbar, style="Bar.TButton", text=tr("Ordenar por mezcla"), command=lambda: auto_order_ui()).pack(side="right", padx=2)
    ttk.Label(tbar, text=tr("Lista de canciones"), foreground=DIM).pack(side="left", padx=2)
    guestbtn = ttk.Button(tbar, style="Bar.TButton", command=lambda: show_guests(not view["guests"]))
    bset(guestbtn, "invitados", tr("👥 Invitados"))
    guestbtn.pack(side="left", padx=(6, 2))
    ttk.Label(tbar, image=ic("buscar", DIM, 15)).pack(side="left", padx=(4, 0))
    fentry = ttk.Entry(tbar, textvariable=filterv, width=6)
    fentry.pack(side="left", padx=2)
    fentry.bind("<Escape>", lambda ev: (filterv.set(""), tree.focus_set(), "break")[-1])
    filterv.trace_add("write", lambda *a: refresh_now())
    sb = ttk.Scrollbar(tf, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)

    def add_files():
        ps = filedialog.askopenfilenames(title=tr("Elegí canciones"),
                                         filetypes=[("Audio/Video", " ".join("*" + e for e in AUDIO_EXT))])
        if ps:
            n, sk = dj.add_files(ps)
            dj.log(dj._summary(n, sk))

    def add_folder():
        d = filedialog.askdirectory(title=tr("Elegí una carpeta de música"))
        if d:
            n, sk = dj.add_folder(d)
            g = guess_genre(os.path.basename(os.path.normpath(d)))
            dj.log(dj._summary(n, sk) + (tr(" · género: %s") % genre_label(g) if g else ""))

    def add_url():
        """Ventana para pegar uno o varios links (videos y/o playlists), uno por línea."""
        w = tk.Toplevel(root)
        w.title(tr("Link YouTube / Playlist"))
        w.configure(bg=BG)
        w.transient(root)
        f = ttk.Frame(w, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=tr("Pegá uno o varios links de YouTube (un video, varios videos o una playlist). Uno por línea."),
                  wraplength=440, justify="left").pack(anchor="w")
        box = tk.Text(f, width=58, height=8, bg=PANEL, fg=TXT, insertbackground=TXT, relief="flat", wrap="word", font=("TkDefaultFont", 10))
        box.pack(pady=8)
        box.focus_set()
        row = ttk.Frame(f)
        row.pack(fill="x")

        def go():
            u = box.get("1.0", "end").strip()
            if not u:
                w.destroy()
                return
            whole = None
            urls = [x for x in re.findall(r"https?://\S+", u)] or [u]
            if len(urls) == 1 and playlist_kind(urls[0]) == "video_in_list":
                whole = messagebox.askyesno(tr("Playlist"), tr("Ese video está dentro de una playlist.\n\n"
                                            "¿Querés agregar TODA la playlist?\n(No = solo ese video)"), parent=w)
            w.destroy()
            dj.add_links(u, whole)
        ttk.Button(row, text=tr("Agregar"), style="Accent.TButton", command=go).pack(side="left")
        ttk.Button(row, text=tr("Cancelar"), command=w.destroy).pack(side="right")
        w.bind("<Control-Return>", lambda ev: go())
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + max(0, (root.winfo_width() - w.winfo_width()) // 2), root.winfo_rooty() + 90))
        try:
            w.grab_set()
        except Exception:
            pass

    last_dir = {"v": cfg["save_dir"]}
    lib = {"root": cfg["music_root"], "done": cfg["setup_done"]}          # carpeta de música (Mi música) y si ya se ofreció armarla

    def do_save(entries):
        web = [e for e in entries if e.is_url]
        if not web:
            messagebox.showinfo(tr("Guardar música"), tr("Esas canciones ya son archivos de tu computadora: no hace falta guardarlas."))
            return
        if askv.get() or not os.path.isdir(last_dir["v"]):
            d = filedialog.askdirectory(title=tr("Elegí la carpeta donde guardar la música"), initialdir=last_dir["v"])
        else:
            d = last_dir["v"]
        if d:
            last_dir["v"] = d
            dj.rec_dir = os.path.join(d, "Sets")
            persist()
            dirlbl.config(text=d)
            dj.save_entries(web, d)

    def save_sel():
        ids = set(tree.selection())
        sel = [e for e in dj.entries if e.id in ids]
        if not sel:
            messagebox.showinfo(tr("Guardar música"), tr("Elegí una o más canciones de la lista (clic, Ctrl+clic o Shift+clic) y volvé a tocar el botón."))
            return
        do_save(sel)

    def save_all():
        do_save(list(dj.entries))

    def auto_order_ui():
        if sortst["col"] or filterv.get().strip():
            dj.log(tr("Para ordenar por mezcla, sacá primero el filtro o el orden por columna"))
            return
        n = dj.auto_order()
        dj.log(tr("Ordené la lista para que mezcle mejor: moví %d temas") % n if n else tr("No hay temas para reordenar (hacen falta al menos 3 analizados)"))
        refresh_now()

    def delete_sel(ev=None):
        ids = set(tree.selection())
        sel = [e for e in dj.entries if e.id in ids]
        if not sel:
            messagebox.showinfo(tr("Eliminar"), tr("Elegí una o más canciones de la lista (clic, Ctrl+clic o Shift+clic) y volvé a tocar el botón, o apretá Supr."))
            return
        dj.remove_entries(sel)

    def sel_entries():
        ids = set(tree.selection())
        return [e for e in dj.entries if e.id in ids]

    def sel_one():
        s_ = sel_entries()
        return s_[0] if s_ else None

    def act_next():
        e = sel_one()
        if e is None:
            return
        if not dj.queue_front(e):
            dj.log(tr("«%s» todavía no está lista para sonar (se está analizando) o ya está sonando") % e.title[:40])
        else:
            dj.log(tr("«%s» va a sonar a continuación") % e.title[:40])

    def act_fav():
        for e in sel_entries():
            dj.toggle_fav(e)
        refresh_now()

    def act_mute():
        for e in sel_entries():
            dj.toggle_mute(e)
        refresh_now()

    def act_start():
        e = sel_one()
        if e is not None and not dj.start_from(e):
            dj.log(tr("«%s» todavía no está lista para sonar") % e.title[:40])

    menu = tk.Menu(root, tearoff=0, bg=PANEL, fg=TXT)
    menu.add_command(**mi("siguiente", tr("⏭ Tocar este a continuación")), command=act_next)
    menu.add_command(**mi("play", tr("▶ Arrancar desde acá")), command=act_start)
    menu.add_command(**mi("estrella", tr("★ Favorito")), command=act_fav)
    menu.add_command(**mi("silencio", tr("🔇 Silenciar en esta sesión")), command=act_mute)
    menu.add_separator()
    menu.add_command(label=tr("Eliminar de la lista"), command=delete_sel)
    menu.add_command(label=tr("Guardar esta canción…"), command=lambda: save_sel())

    def popup(ev):
        if party["on"]:
            return
        row = tree.identify_row(ev.y)
        if row:
            if row not in tree.selection():
                tree.selection_set(row)
            e = sel_one()
            if e is not None:
                menu.entryconfigure(2, **mi("estrella", tr("★ Sacar de favoritos") if e.fav else tr("★ Favorito")))
                menu.entryconfigure(3, **mi("silencio", tr("🔇 Volver a sonar") if e.muted else tr("🔇 Silenciar en esta sesión")))
            menu.tk_popup(ev.x_root, ev.y_root)

    tree.bind("<Delete>", lambda ev: delete_sel() if tree.selection() and not party["on"] else None)
    def dbl(ev):
        if party["on"] or tree.identify_region(ev.x, ev.y) != "cell":
            return
        row = tree.identify_row(ev.y)
        e = next((x for x in dj.entries if x.id == row), None)
        if e is not None and not dj.start_from(e):
            dj.log(tr("«%s» todavía no está lista para sonar") % e.title[:40])

    # ---- arrastrar y soltar un tema para cambiar su lugar (el que suena y el siguiente quedan fijos)
    drag = {"iid": None, "y0": 0, "on": False, "line": None}

    def drag_line(y=None):
        if drag["line"] is None:
            drag["line"] = tk.Frame(tree, bg=ACC, height=2)
        if y is None:
            drag["line"].place_forget()
        else:
            drag["line"].place(x=0, y=y, relwidth=1)

    def drag_target(y):
        """Fila destino y si se suelta en su mitad de abajo."""
        iid = tree.identify_row(y)
        if not iid:
            kids = tree.get_children("")
            return (kids[-1], True) if kids else (None, False)
        bb = tree.bbox(iid)
        return iid, bool(bb) and y > bb[1] + bb[3] / 2

    def drag_press(ev):
        drag.update(iid=tree.identify_row(ev.y) if tree.identify_region(ev.x, ev.y) == "cell" else None, y0=ev.y, on=False)

    def drag_move(ev):
        if not drag["iid"] or party["on"]:
            return
        if not drag["on"]:
            if abs(ev.y - drag["y0"]) < 6:
                return
            if sortst["col"] or filterv.get().strip():
                drag["iid"] = None
                dj.log(tr("Para arrastrar temas quitá el orden por columna y el filtro"))
                return
            drag["on"] = True
            tree.config(cursor="fleur")
        h = tree.winfo_height()
        if ev.y < 24:
            tree.yview_scroll(-1, "units")
        elif ev.y > h - 24:
            tree.yview_scroll(1, "units")
        iid, below = drag_target(ev.y)
        bb = tree.bbox(iid) if iid else None
        drag_line(bb[1] + (bb[3] if below else 0) - 1 if bb else None)

    def drag_release(ev):
        if drag["on"]:
            iid, below = drag_target(ev.y)
            src = next((x for x in dj.entries if x.id == drag["iid"]), None)
            dst = next((x for x in dj.entries if x.id == iid), None)
            if src is not None and dst is not None and not dj.move_entry(src, dst, below):
                dj.log(tr("Ese tema no se puede mover: está sonando o es el siguiente"))
            refresh_now()
            tree.selection_set(drag["iid"])
        drag_line(None)
        tree.config(cursor="")
        drag.update(iid=None, on=False)
        return "break" if drag["on"] else None
    tree.bind("<ButtonPress-1>", drag_press, add="+")
    tree.bind("<B1-Motion>", drag_move, add="+")
    tree.bind("<ButtonRelease-1>", drag_release, add="+")
    tree.bind("<Double-1>", dbl)
    tree.bind("<Button-3>", popup)
    tree.bind("<Button-2>", popup)

    # ---------- configuración: ocupa el lugar de la mesa, sin abrir otra ventana
    setf = ttk.Frame(root)
    setf.columnconfigure(0, weight=1, uniform="c")
    setf.columnconfigure(1, weight=1, uniform="c")
    DESC = T("#9aa3b5")
    import tkinter.font as tkfont
    fh1 = tkfont.Font(font="TkDefaultFont"); fh1.configure(weight="bold")
    fh2 = tkfont.Font(font="TkDefaultFont"); fh2.configure(weight="bold")
    hbase = {"f1": 1.5, "f2": 1.15}

    def section(parent, col, title, row=0):
        f = ttk.Frame(parent, padding=(14, 6))
        f.grid(row=row, column=col, sticky="nsew", padx=6, pady=4)
        ttk.Label(f, text=title, font=fh2, foreground=ACC).pack(anchor="w", pady=(0, 8))
        return f

    def option(parent, text, var, desc, cmd):
        ttk.Checkbutton(parent, text=text, variable=var, command=cmd).pack(anchor="w")
        ttk.Label(parent, text=desc, foreground=DESC, wraplength=380, justify="left").pack(anchor="w", padx=(24, 0), pady=(0, 10))

    scr = {"cv": None}                     # el lienzo de la pestaña de Configuración que se está mostrando (recibe la rueda del mouse)

    def scrollable(parent):
        """Página con barra de desplazamiento y rueda del mouse: devuelve (marco exterior, marco interior donde van las opciones)."""
        outer = ttk.Frame(parent)
        outer.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)
        cv = tk.Canvas(outer, highlightthickness=0, bg=BG, bd=0)
        vsb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=lambda a, b: (vsb.set(a, b), vsb.grid_remove() if float(a) <= 0.0 and float(b) >= 1.0 else vsb.grid()))
        cv.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        inner = ttk.Frame(cv)
        win = cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda ev: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda ev: cv.itemconfigure(win, width=ev.width))
        outer.cv = cv
        return outer, inner

    wheel = {"acc": 0.0}

    def find_scroll(w):
        """El widget con barra de desplazamiento vertical más cercano al puntero (él mismo o alguno de sus padres)."""
        while isinstance(w, tk.Misc):
            try:
                if isinstance(w, (tk.Text, tk.Listbox, ttk.Treeview)):
                    return w
                if isinstance(w, tk.Canvas) and str(w.cget("yscrollcommand")) and w.yview() != (0.0, 1.0):
                    return w
            except tk.TclError:
                pass
            w = w.master
        return None

    def on_wheel(ev):
        """Rueda del mouse y touchpad (dos dedos) en TODOS los menús: el touchpad manda saltos chicos, así que se acumulan hasta llegar a una línea."""
        num = getattr(ev, "num", 0)
        d = 120 if num == 4 else -120 if num == 5 else int(getattr(ev, "delta", 0) or 0)
        w = find_scroll(ev.widget)
        if w is None or not d:
            return None
        wheel["acc"] += -d / 120.0 * 3
        n = int(wheel["acc"])
        wheel["acc"] -= n
        if n:
            try:
                w.yview_scroll(n, "units")
            except tk.TclError:
                pass
        return "break"
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_all(seq, on_wheel, add="+")
        for cls in ("Treeview", "Listbox", "Text", "Canvas"):
            root.bind_class(cls, seq, on_wheel)
        for cls in ("TCombobox", "TSpinbox"):
            root.bind_class(cls, seq, lambda ev: on_wheel(ev) or "break")      # que la rueda no cambie, sin querer, el valor de un desplegable

    ttk.Label(setf, text=tr("Configuración"), font=fh1).grid(row=0, column=0, sticky="w", padx=14, pady=(6, 0))
    setf.rowconfigure(2, weight=1)
    tabs = ttk.Frame(setf)
    tabs.grid(row=1, column=0, columnspan=2, sticky="w", padx=10, pady=(6, 4))
    cols_o, cols = scrollable(setf)
    eqpage = ttk.Frame(setf)
    guestcfg_o, guestcfg = scrollable(setf)
    guestcfg.columnconfigure(0, weight=1, uniform="g")
    guestcfg.columnconfigure(1, weight=1, uniform="g")
    cols.columnconfigure(0, weight=1, uniform="c")
    cols.columnconfigure(1, weight=1, uniform="c")

    def on_smart():
        dj.smart = smart.get(); persist()

    def on_rep():
        dj.repeat = rep.get(); persist()

    def on_fx():
        dj.engine.fx_on = fxv.get(); persist()

    def on_clean():
        dj.set_clean(cleanv.get()); persist()

    def on_norm():
        NORM["on"] = normv.get(); persist()

    def on_level():
        NORM["level"] = levv.get(); persist()

    def on_loudsel(ev=None):
        NORM["target"] = LOUD_STEPS[lbox.current()][0]; persist()

    def on_harm():
        dj.harmonic = harmv.get(); persist()

    ARC_NAMES = [("ola", "Ola (sube y baja)"), ("subida", "Subida (de menos a más)"), ("pico", "Pico (arriba y se mantiene)"), ("off", "Sin curva (solo por tempo y tono)")]

    def on_arc(ev=None):
        dj.arc = ARC_NAMES[arcbox.current()][0]; persist()

    def on_arec():
        dj.auto_rec = arecv.get(); persist()

    djg = section(cols, 1, tr("Estilo del set"))
    audpg_o, audpg = scrollable(setf)
    audpg.columnconfigure(0, weight=1, uniform="a")
    audpg.columnconfigure(1, weight=1, uniform="a")
    audf = section(audpg, 0, tr("Sonido"))
    audh = section(audpg, 1, tr("Auriculares (vista previa)"))
    apppg_o, apppg = scrollable(setf)
    apppg.columnconfigure(0, weight=1, uniform="p")
    apppg.columnconfigure(1, weight=1, uniform="p")
    appf = section(apppg, 0, tr("Apariencia"))
    advpg_o, advpg = scrollable(setf)
    advpg.columnconfigure(0, weight=1, uniform="v")
    advpg.columnconfigure(1, weight=1, uniform="v")
    updf = section(advpg, 1, tr("Actualizaciones"))
    mixf = section(cols, 0, tr("Mezcla"))
    option(mixf, tr("Orden inteligente (BPM y energía)"), smart,
           tr("El DJ elige la siguiente canción según tempo y energía. Si lo apagás, suenan en el orden de la lista."), on_smart)
    option(mixf, tr("Repetir lista"), rep, tr("Cuando terminan todas las canciones, vuelve a empezar (sin repetir la que acaba de sonar)."), on_rep)
    option(mixf, tr("Efectos de DJ (riser e impacto)"), fxv, tr("Agrega efectos de sonido en algunas transiciones. Apagado = mezclas más limpias."), on_fx)
    option(mixf, tr("Limpiar videoclips"), cleanv, tr("Recorta diálogos, aplausos y partes que no son la canción. Al cambiarlo se vuelven a analizar las canciones."), on_clean)

    # ---------- Auriculares (vista previa)
    ttk.Label(audh, text=tr("La vista previa de la próxima mezcla suena solo por esta salida de audio, sin pasar por los parlantes de la fiesta."),
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(0, 4))
    none_lbl = tr("(ninguno)")
    devbox = ttk.Combobox(audh, state="readonly", width=44)
    devbox.pack(anchor="w", pady=(0, 6))

    def dev_refresh():
        devs = salida.output_devices()
        if dj.preview_dev and dj.preview_dev not in devs:
            devs.append(dj.preview_dev)
        devbox["values"] = [none_lbl] + devs
        devbox.current(([none_lbl] + devs).index(dj.preview_dev) if dj.preview_dev else 0)

    def on_dev(ev=None):
        v = devbox.get()
        dj.preview_dev = "" if v == none_lbl else v
        persist()
    devbox.bind("<<ComboboxSelected>>", on_dev)
    ttk.Button(audh, text=tr("Actualizar lista"), command=dev_refresh).pack(anchor="w", pady=(0, 6))
    dev_refresh()

    # ---------- Paquete IA (opcional)
    ttk.Label(mixf, text=tr("Paquete IA (opcional)"), font=fh2, foreground=ACC).pack(anchor="w", pady=(10, 4))
    aif = ttk.Frame(mixf)
    aif.pack(anchor="w", fill="x")
    ttk.Label(aif, text=tr("Un modelo liviano que mejora la detección de beats y compases. Se baja una sola vez y después funciona sin internet. "
                           "Sin el paquete, el DJ usa su análisis propio y mezcla igual."), foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(0, 4))
    ai_lbl = ttk.Label(aif, text="", wraplength=380, justify="left")
    ai_lbl.pack(anchor="w", pady=(0, 4))
    ai_job = {"busy": False, "cancel": threading.Event(), "msg": ""}

    def ai_refresh():
        st, txt = aipack.status()
        if ai_job["busy"]:
            txt = ai_job["msg"]
        elif ai_job["msg"]:
            txt = ai_job["msg"] + "\n" + txt
        if st != "off":
            txt += " · " + human(aipack.size_bytes())
        ai_lbl.config(text=txt)
        ai_btn.config(text=tr("Cancelar") if ai_job["busy"] else (tr("Quitar paquete") if aipack.installed() else tr("Descargar Paquete IA")))

    def ai_prog(a, b):
        ai_job["msg"] = tr("Descargando…") + " %d%%" % int(100 * a / max(b, 1))
        root.after(0, ai_refresh)

    def ai_work():
        try:
            aipack.install(ai_prog, ai_job["cancel"])
            ai_job["msg"] = tr("Listo: el Paquete IA quedó instalado.")
            dj.reanalyze_all()
        except Exception as ex:
            ai_job["msg"] = tr("No se pudo instalar") + ": " + str(ex)
        ai_job["busy"] = False
        root.after(0, ai_refresh)

    def on_ai_btn():
        if ai_job["busy"]:
            ai_job["cancel"].set()
            return
        if aipack.installed():
            aipack.remove(); ai_job["msg"] = ""
            dj.reanalyze_all()
            ai_refresh()
            return
        ai_job.update(busy=True, msg=tr("Descargando…"))
        ai_job["cancel"] = threading.Event()
        ai_refresh()
        threading.Thread(target=ai_work, daemon=True).start()

    ai_btn = ttk.Button(aif, text="", command=on_ai_btn)
    ai_btn.pack(anchor="w", pady=(0, 6))

    def on_ai_opts():
        aipack.CFG["on"], aipack.CFG["gpu"] = aiv.get(), aigv.get()
        aipack._S["sess"] = None                       # se vuelve a elegir CPU / placa de video
        persist()
        if aipack.installed():
            dj.reanalyze_all()
        ai_refresh()

    option(aif, tr("Usar el Paquete IA si está instalado"), aiv, tr("Apagado = el DJ usa solo su análisis propio."), on_ai_opts)
    option(aif, tr("Permitir la placa de video"), aigv,
           tr("Si la PC tiene una compatible la usa sola; el modelo es chico. Si falla o no alcanza, sigue con la CPU sin avisar."), on_ai_opts)
    ai_refresh()

    savepg_o, savepg = scrollable(setf)
    savepg.columnconfigure(0, weight=1, uniform="s")
    savepg.columnconfigure(1, weight=1, uniform="s")
    sg = section(savepg, 0, tr("Guardado de música"))
    ttk.Label(sg, text=tr("Carpeta para guardar la música descargada:")).pack(anchor="w")
    dirlbl = ttk.Label(sg, text=last_dir["v"], foreground=DESC, wraplength=380, justify="left")
    dirlbl.pack(anchor="w", pady=(2, 4))

    def pick_dir():
        d = filedialog.askdirectory(title=tr("Carpeta para guardar la música"), initialdir=last_dir["v"])
        if d:
            last_dir["v"] = d
            dj.rec_dir = os.path.join(d, "Sets")
            dirlbl.config(text=d)
            persist()

    ttk.Button(sg, text=tr("Cambiar carpeta…"), command=pick_dir).pack(anchor="w", pady=(0, 8))
    ttk.Label(sg, text=tr("Calidad de las canciones guardadas:")).pack(anchor="w", pady=(4, 0))
    qkeys = list(QUALITIES)
    qbox = ttk.Combobox(sg, values=[tr(QUALITIES[k][0]) for k in qkeys], state="readonly", width=44)
    qbox.current(qkeys.index(dj.save_quality))
    qbox.pack(anchor="w", pady=(2, 0))

    def on_quality(ev=None):
        dj.save_quality = qkeys[qbox.current()]
        persist()

    qbox.bind("<<ComboboxSelected>>", on_quality)
    ttk.Label(sg, text=tr("Se guarda solo el audio (sin video). Si el original ya pesa menos, se copia tal cual."),
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(2, 10))
    option(sg, tr("Grabar cada set automáticamente"), arecv,
           tr("Al apretar Iniciar empieza a grabar la mezcla en un mp3 (más una lista de temas), dentro de la carpeta «Sets» de arriba. "
           "También se puede grabar a mano con el botón «Grabar»."), on_arec)
    option(sg, tr("Preguntar la carpeta cada vez que guardo"), askv,
           tr("Apagado = «Guardar selección» y «Guardar todo» usan siempre la carpeta de arriba, sin preguntar."), persist)
    ttk.Button(appf, text=tr("Pantalla completa (F11)"),
               command=lambda: set_fullscreen(not bool(root.attributes("-fullscreen")))).pack(anchor="w", pady=(0, 10))
    option(audf, tr("Normalizar el volumen"), normv,
           tr("Iguala lo fuerte que suena cada canción para que no haya saltos de volumen entre una y otra."), on_norm)
    ttk.Label(audf, text=tr("Volumen general de la fiesta:")).pack(anchor="w", padx=(24, 0))
    lbox = ttk.Combobox(audf, values=[tr(n) for _, n in LOUD_STEPS], state="readonly", width=28)
    lbox.current(min(range(len(LOUD_STEPS)), key=lambda i: abs(LOUD_STEPS[i][0] - NORM["target"])))
    lbox.pack(anchor="w", padx=(24, 0), pady=(2, 2))
    lbox.bind("<<ComboboxSelected>>", on_loudsel)
    ttk.Label(audf, text=tr("Es lo fuerte que suenan todas las canciones; el volumen de la ventana sigue mandando. «Alto» suena más parejo y con más cuerpo en lugares grandes."),
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", padx=(24, 0), pady=(0, 10))
    option(audf, tr("Nivelar también dentro de cada canción"), levv,
           tr("Sube un poco los tramos flojos (intro, quiebres) y baja un poco los muy fuertes, hasta 2,5 dB, para que no haya que tocar el volumen en medio de un tema."), on_level)
    option(djg, tr("Combinar tonalidades (géneros tranquilos)"), harmv,
           tr("Prefiere seguir con canciones cuya tonalidad combine (misma, vecina en la rueda Camelot o relativa). Pesa mucho en bachata, cumbia, salsa y baladas, y un poco en el resto."), on_harm)
    ttk.Label(djg, text=tr("Curva de energía del set:"), font=fh2, foreground=ACC).pack(anchor="w", pady=(4, 2))
    arcbox = ttk.Combobox(djg, values=[tr(n) for _, n in ARC_NAMES], state="readonly", width=34)
    arcbox.current([k for k, _ in ARC_NAMES].index(dj.arc))
    arcbox.pack(anchor="w", padx=(24, 0), pady=(2, 2))
    arcbox.bind("<<ComboboxSelected>>", on_arc)
    ttk.Label(djg, text=tr("Al elegir el siguiente tema también mira qué tan intenso es: el set arranca más tranquilo, sube y baja en ondas, en vez de ir al azar."),
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", padx=(24, 0), pady=(0, 10))

    # ---------- uso de internet
    ng = section(advpg, 0, tr("Internet y datos"))
    ttk.Label(ng, text=tr("Uso de internet:")).pack(anchor="w")
    nkeys = ["auto", "normal", "saver", "offline"]
    nbox = ttk.Combobox(ng, values=[tr("Automático (recomendado)"), tr("Normal"), tr("Ahorro de datos"), tr("Sin internet (solo música ya bajada)")], state="readonly", width=34)
    nbox.current(nkeys.index(net.get_mode()))
    nbox.pack(anchor="w", pady=(2, 4))
    nlbl = ttk.Label(ng, text="", foreground=ACC2, wraplength=380, justify="left")
    nlbl.pack(anchor="w", pady=(0, 6))

    def net_refresh():
        if not nlbl.winfo_exists():
            return
        k, ok = net.kbps(), net.internet_ok()
        parts = []
        if ok is False:
            parts.append(tr("Sin internet por ahora: sigue sonando lo que ya está en la lista."))
        if k is not None:
            parts.append(tr("Velocidad de bajada medida: %.1f Mbit/s.") % (k / 1000.0))
        parts.append(tr("Ahorro de datos: activo.") if net.slow() else tr("Ahorro de datos: apagado."))
        nlbl.config(text=" ".join(parts))
        root.after(3000, net_refresh)

    def on_net(ev=None):
        net.set_mode(nkeys[nbox.current()])
        persist()
        net_refresh()
        offline_refresh_now()
        threading.Thread(target=dj.offline_check, daemon=True).start()

    nbox.bind("<<ComboboxSelected>>", on_net)
    ttk.Label(ng, text=tr("Automático mide tu conexión: si es lenta (wifi malo, internet por antena), baja versiones livianas de las canciones de a una "
                          "y simplifica las búsquedas de los invitados. Ahorro de datos lo deja siempre así y no busca actualizaciones solo. "
                          "Sin internet no hace ninguna conexión: suena lo que ya está en la compu o bajado, y los invitados piden temas de la lista. "
                          "Si falta internet, el modo Automático también pasa a Sin internet solo. Con ahorro las canciones que guardes pueden tener menos calidad."),
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w")
    root.after(1500, net_refresh)

    ttk.Label(ng, text=tr("Sesión de YouTube (para playlists privadas o cuando YouTube pide verificar que no sos un robot):"), wraplength=430, justify="left").pack(anchor="w", pady=(14, 0))
    ckeys = ["", "firefox", "chrome", "edge", "brave", "file"]
    cbox = ttk.Combobox(ng, values=[tr("No usar (recomendado)"), "Firefox", "Chrome", "Edge", "Brave", tr("Un archivo cookies.txt…")], state="readonly", width=30)
    cur = net.get_cookies()
    cbox.current(5 if cur.startswith("file:") else (ckeys.index(cur) if cur in ckeys else 0))
    cbox.pack(anchor="w", pady=(2, 4))

    def on_cookies(ev=None):
        k = ckeys[cbox.current()]
        if k == "file":
            p_ = filedialog.askopenfilename(title=tr("Elegí tu archivo cookies.txt"), filetypes=[("cookies.txt", "*.txt"), ("*", "*.*")])
            if not p_:
                cur2 = net.get_cookies()
                cbox.current(5 if cur2.startswith("file:") else (ckeys.index(cur2) if cur2 in ckeys else 0))
                return
            k = "file:" + p_
        net.set_cookies(k)
        persist()
    cbox.bind("<<ComboboxSelected>>", on_cookies)
    ttk.Label(ng, text=tr("Mezclón usa tu sesión solo en esta compu para hablar con YouTube; no la guarda ni la envía a ningún otro lado. "
                          "Firefox es la opción más confiable; en Chrome y Edge puede fallar. Si no se puede leer, sigue sin ella."),
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w")

    cachelbl = ttk.Label(sg, text="", foreground=DESC, wraplength=380, justify="left")

    def keep_paths():
        return dj.library_keep()

    def refresh_cache():
        tot, n = cache_size(keep_paths())
        cachelbl.config(text=tr("Descargas temporales de YouTube: %s (%d archivos que no están en la lista)") % (human(tot), n))

    def wipe_cache():
        freed = clear_cache(keep_paths())
        refresh_cache()
        dj.log(tr("Descargas temporales vaciadas: %s liberados") % human(freed))

    def on_cachegb(ev=None):
        dj.cache_gb = LIMITS_GB[cachebox.current()]
        persist()
        dj.trim_cache()
        refresh_cache()
    ttk.Label(sg, text=tr("Espacio máximo para descargas temporales:"), foreground=DESC).pack(anchor="w", pady=(8, 2))
    cachebox = ttk.Combobox(sg, values=[(("%d GB" % g) if g else tr("Sin límite")) for g in LIMITS_GB], state="readonly", width=14)
    cachebox.current(LIMITS_GB.index(dj.cache_gb))
    cachebox.pack(anchor="w")
    cachebox.bind("<<ComboboxSelected>>", on_cachegb)
    cachelbl.pack(anchor="w", pady=(6, 2))
    ttk.Button(sg, text=tr("Vaciar descargas temporales"), command=wipe_cache).pack(anchor="w", pady=(0, 8))

    def reset_defaults():
        for v, k in ((smart, "smart"), (rep, "repeat"), (fxv, "fx"), (cleanv, "clean"), (askv, "ask_dir")):
            v.set(DEFAULTS[k])
        last_dir["v"] = DEFAULTS["save_dir"]
        dj.rec_dir = os.path.join(last_dir["v"], "Sets")
        dirlbl.config(text=last_dir["v"])
        for v, k in ((normv, "norm"), (harmv, "harmonic"), (arecv, "auto_rec"), (levv, "norm_level"), (aiv, "ai_on"), (aigv, "ai_gpu")):
            v.set(DEFAULTS[k])
        NORM["on"], dj.harmonic, dj.auto_rec = normv.get(), harmv.get(), arecv.get()
        dj.arc = DEFAULTS["energy_arc"]; arcbox.current(0)
        dj.cache_gb = DEFAULTS["cache_gb"]; cachebox.current(LIMITS_GB.index(dj.cache_gb))
        djv.set(True); dj.engine.dj_mode = True
        NORM["level"], NORM["target"] = levv.get(), DEFAULTS["norm_target"]
        lbox.current(1)
        aipack.CFG["on"], aipack.CFG["gpu"] = aiv.get(), aigv.get()
        dj.smart, dj.repeat, dj.engine.fx_on = smart.get(), rep.get(), fxv.get()
        dj.set_clean(cleanv.get())
        dj.save_quality = DEFAULTS["quality"]
        updv.set(DEFAULTS["auto_update"])
        wrapv.set(DEFAULTS["wrapped_on"])
        for g, v in maxv.items():
            v.set(str(guests.DEFAULT_MAX_MIN[g]))
        lidv.set(DEFAULTS["lid_mode"])
        on_max()
        on_lid()
        qbox.current(qkeys.index(dj.save_quality))
        eq_set([0] * 5)
        persist()

    # ----- apariencia y prueba de sonido
    arow = ttk.Frame(appf)
    arow.pack(anchor="w")
    ttk.Label(arow, text=tr("Tema:")).pack(side="left")
    tbox = ttk.Combobox(arow, values=[tr("Oscuro"), tr("Claro")], textvariable=themev, state="readonly", width=9)
    tbox.pack(side="left", padx=6)

    def on_theme(ev=None):
        persist()
        messagebox.showinfo(tr("Apariencia"), tr("El tema nuevo se ve la próxima vez que abras Mezclón."))
    tbox.bind("<<ComboboxSelected>>", on_theme)
    ecorow = ttk.Frame(appf)
    ecorow.pack(anchor="w", pady=(8, 0))
    option(ecorow, tr("Modo ahorro de energía"), ecov,
           tr("Para notebooks con batería: la mesa se dibuja menos veces por segundo y se frenan las tareas de fondo. El sonido no cambia."), persist)
    lrow = ttk.Frame(appf)
    lrow.pack(anchor="w", pady=(6, 0))
    ttk.Label(lrow, text="Idioma / Language:").pack(side="left")
    lbox = ttk.Combobox(lrow, values=list(LANGS.values()), textvariable=langv, state="readonly", width=10)
    lbox.pack(side="left", padx=6)

    def on_lang(ev=None):
        persist()
        messagebox.showinfo("Idioma / Language", "Reiniciá Mezclón para ver el programa en el idioma elegido.\n\n"
                            "Restart Mezclón to see the program in the language you chose.")
    lbox.bind("<<ComboboxSelected>>", on_lang)

    def test_sound():
        if dj.playing and dj.engine.cur is not None:
            dj.log(tr("Ya está sonando música: la prueba de sonido es para antes de empezar"))
            return
        err = play_test_tone(dj.engine.volume)
        dj.log(tr("Probé el sonido: tendrías que haber escuchado tres notas") if err is None
               else tr("No pude reproducir la prueba: %s") % err)
    ibtn(audf, "volumen", tr("🔊 Probar sonido"), command=test_sound).pack(anchor="w", pady=(6, 0))

    option(appf, tr("Mostrar el resumen de la sesión al detener"), wrapv,
           tr("Al apretar Detener, muestra tarjetas con lo que pasó en la fiesta (música, pedidos, mezclas) "
           "y te deja guardarlas como imagen para compartir."), persist)

    # ----- actualizaciones
    option(updf, tr("Buscar actualizaciones automáticamente"), updv,
           tr("Al abrir, busca versiones estables nuevas (nunca betas) de las librerías y de Mezclón. "
           "Si hay, te pregunta y se reinicia."), persist)
    verlbl = ttk.Label(updf, text="", foreground=DESC, wraplength=380, justify="left")
    verlbl.pack(anchor="w")

    def show_versions():
        verlbl.config(text=tr("Mezclón %s · yt-dlp %s") % (__version__, ytdlp_version()))

    def start_updates(manual):
        upd_state["last"] = time.time()
        persist()
        if manual:
            dj.log(tr("Buscando actualizaciones..."))

        def work():
            u = find_updates()
            root.after(0, lambda: ask_updates(u, manual))

        threading.Thread(target=work, daemon=True).start()

    def ask_updates(u, manual):
        lines = describe_updates(u)
        if not lines:
            if manual:
                dj.log(tr("Todo al día") + (tr(" (no pude revisar: %s)") % "; ".join(u["errors"]) if u["errors"] else ""))
            return
        if u["app"] and not can_self_install():
            dj.log(tr("Hay una versión nueva de Mezclón (%s): %s") % (u["app"][0], u["app"][2] or "GitHub"))
            u = dict(u, app=None)
            lines = describe_updates(u)
            if not lines:
                return
        from tkinter import messagebox
        if notes_win["w"] is not None:                       # primero que lea las novedades; después se pregunta
            root.after(700, lambda: ask_updates(u, manual))
            return
        if not messagebox.askyesno(tr("Actualizar Mezclón"), tr("Hay versiones estables nuevas:\n\n  • ") + "\n  • ".join(lines) +
                                   tr("\n\n¿Actualizar ahora? El programa se va a reiniciar y la música se corta."), parent=root):
            dj.log(tr("Actualización pospuesta"))
            return
        dj.log(tr("Actualizando..."))
        pw = show_progress(tr("Actualizando programa") if u["app"] else tr("Actualizando librerías"))

        def work2():
            try:
                stage = prepare_updates(u, lambda m: root.after(0, lambda: dj.log(m)),
                                        lambda f, t: root.after(0, lambda: pw["set"](f, t)))
            except Exception as ex:
                msg = str(ex)[:160]
                root.after(0, lambda: (dj.log(tr("No se pudo actualizar: ") + msg), pw["fail"](msg)))
                return
            root.after(0, lambda: (pw["set"](1.0, tr("Listo, reiniciando...")), root.after(600, lambda: finish_update(stage, pw))))

        threading.Thread(target=work2, daemon=True).start()

    # ---------- Mi música: carpeta con una subcarpeta por género, y llevar todo a un pendrive
    def ask_choice(title, text, buttons):
        """Ventana con un texto y varios botones. Devuelve el número del botón apretado (None si se cierra)."""
        w = tk.Toplevel(root)
        w.title(title)
        w.configure(bg=BG)
        w.resizable(False, False)
        w.transient(root)
        res = {"v": None}
        tk.Label(w, text=title, fg=TXT, bg=BG, font=("TkDefaultFont", 14, "bold")).pack(padx=26, pady=(18, 6), anchor="w")
        tk.Label(w, text=text, fg=DIM, bg=BG, wraplength=460, justify="left").pack(padx=26, anchor="w")
        row = ttk.Frame(w)
        row.pack(padx=26, pady=(16, 18), anchor="e")

        def pick(i):
            res["v"] = i
            w.destroy()
        for i, b in enumerate(buttons):
            ttk.Button(row, text=b, style="Accent.TButton" if i == 0 else "TButton", command=lambda i=i: pick(i)).pack(side="left", padx=3)
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + max(0, (root.winfo_width() - w.winfo_width()) // 2), root.winfo_rooty() + 80))
        try:
            w.grab_set()
        except Exception:
            pass
        root.wait_window(w)
        return res["v"]

    def lib_refresh():
        r = library.resolve_root(lib["root"])
        if r is None:
            rootlbl.config(text=tr("Todavía no elegiste una carpeta de música."))
        else:
            rootlbl.config(text="%s\n%s" % (r, tr("%d canciones") % library.count_audio(r)))

    def set_root(path):
        lib["root"], lib["done"] = path, True
        persist()
        lib_refresh()

    def default_parent():
        if library.PORTABLE:
            return os.path.dirname(library.APP_DIR)
        m = os.path.join(os.path.expanduser("~"), "Music")
        return m if os.path.isdir(m) else os.path.expanduser("~")

    def setup_library(first=False):
        """Arma (o encuentra) la carpeta de música. True si quedó una carpeta elegida."""
        found = library.find_libraries()
        parent = default_parent()
        title = tr("¡Bienvenido a Mezclón!") if first else tr("Tu música")
        if found:
            c = ask_choice(title, tr("Encontré una carpeta de música en:\n%s\n\n¿Querés usarla?") % found[0],
                           [tr("Usar esa carpeta"), tr("Crear una nueva"), tr("Más tarde")])
            if c == 0:
                set_root(found[0])
                return True
            if c != 1:
                lib["done"] = True
                persist()
                return False
        while True:
            c = ask_choice(title, tr("Voy a crear una carpeta «%s» con una subcarpeta por cada género (Bachata, Cumbia, Rock…). "
                                     "Ponés tus canciones en la carpeta que corresponda y Mezclón detecta el género solo.\n\n"
                                     "Se crea dentro de:\n%s") % (library.MUSIC_NAME, parent),
                           [tr("Crear carpetas"), tr("Elegir otra ubicación…"), tr("Más tarde")])
            if c == 1:
                d = filedialog.askdirectory(title=tr("¿Dónde la creo?"), initialdir=parent)
                if d:
                    parent = d
                continue
            if c != 0:
                lib["done"] = True
                persist()
                return False
            break
        try:
            r = library.create_structure(parent)
        except OSError as ex:
            messagebox.showerror(tr("Mi música"), tr("No pude crear las carpetas: %s") % ex)
            return False
        set_root(r)
        dj.log(tr("Carpeta de música creada: %s") % r)
        if messagebox.askyesno(tr("Mi música"), tr("Listo: creé las carpetas en\n%s\n\n¿Querés abrirla ahora para poner tus canciones?") % r):
            library.open_folder(r)
        return True

    def load_library():
        """Botón «Mi música»: agrega a la lista todo lo que haya en la carpeta de música (el género sale del nombre de cada subcarpeta)."""
        r = library.resolve_root(lib["root"])
        if r is None:
            if lib["root"]:
                messagebox.showinfo(tr("Mi música"), tr("No encuentro tu carpeta de música (%s). Si está en un pendrive, conectalo; "
                                                       "si no, te ayudo a encontrarla o a armar una nueva.") % lib["root"])
            if not setup_library():
                return
            r = library.resolve_root(lib["root"])
            if r is None:
                return
        elif r != lib["root"]:
            set_root(r)

        def work():
            n, sk = dj.add_folder(r)
            dj.log(dj._summary(n, sk) if n or sk else tr("La carpeta de música está vacía: poné canciones en la carpeta de su género."))
        threading.Thread(target=work, daemon=True).start()

    def pick_root():
        d = filedialog.askdirectory(title=tr("Elegí tu carpeta de música"), initialdir=lib["root"] or default_parent())
        if d:
            set_root(d)

    def make_structure():
        d = filedialog.askdirectory(title=tr("¿Dónde creo la carpeta de música?"), initialdir=default_parent())
        if not d:
            return
        try:
            set_root(library.create_structure(d))
        except OSError as ex:
            messagebox.showerror(tr("Mi música"), tr("No pude crear las carpetas: %s") % ex)

    def open_root():
        r = library.resolve_root(lib["root"])
        if r is None or not library.open_folder(r):
            messagebox.showinfo(tr("Mi música"), tr("Todavía no hay una carpeta de música para abrir."))

    def export_dialog():
        w = tk.Toplevel(root)
        w.title(tr("Exportar a un pendrive"))
        w.configure(bg=BG)
        w.resizable(False, False)
        w.transient(root)
        f = ttk.Frame(w, padding=18)
        f.pack()
        ttk.Label(f, text=tr("Exportar a un pendrive"), font=fh1, foreground=ACC).pack(anchor="w")
        ttk.Label(f, text=tr("Elegí la unidad del pendrive (por ejemplo E:\\) y qué querés llevarte."), foreground=DIM).pack(anchor="w", pady=(2, 10))
        dest = tk.StringVar()
        roots = [d for d in library.drive_roots() if not library.PORTABLE or os.path.normcase(d) != os.path.normcase(os.path.splitdrive(library.APP_DIR)[0] + os.sep)]
        if roots:
            dest.set(roots[-1])
        drow = ttk.Frame(f)
        drow.pack(fill="x")
        ttk.Entry(drow, textvariable=dest, width=40).pack(side="left", fill="x", expand=True)
        ttk.Button(drow, text=tr("Elegir…"), command=lambda: dest.set(filedialog.askdirectory(parent=w, title=tr("Elegí la unidad del pendrive")) or dest.get())).pack(side="left", padx=(6, 0))
        frozen = getattr(sys, "frozen", False)
        v_prog, v_music, v_copy, v_conf = tk.BooleanVar(value=frozen), tk.BooleanVar(value=True), tk.BooleanVar(value=False), tk.BooleanVar(value=True)
        cur = library.resolve_root(lib["root"])
        cb = ttk.Checkbutton(f, text=tr("El programa completo (carpeta «Mezclon»): andá a cualquier compu y abrilo desde el pendrive"), variable=v_prog)
        cb.pack(anchor="w", pady=(12, 0))
        if not frozen:
            cb.state(["disabled"])
            ttk.Label(f, text=tr("Solo disponible con el programa instalado (Mezclon.exe)."), foreground=DESC).pack(anchor="w", padx=(24, 0))
        ttk.Checkbutton(f, text=tr("Mi configuración y mis minutos (viajan con el programa)"), variable=v_conf).pack(anchor="w", padx=(24, 0), pady=(4, 0))
        ttk.Checkbutton(f, text=tr("Una carpeta «%s» con una subcarpeta por género, afuera de la del programa") % library.MUSIC_NAME,
                        variable=v_music).pack(anchor="w", pady=(10, 0))
        ccb = ttk.Checkbutton(f, text=tr("Copiar también las canciones de mi carpeta de música actual"), variable=v_copy)
        ccb.pack(anchor="w", padx=(24, 0), pady=(4, 0))
        if cur is None:
            ccb.state(["disabled"])
        ttk.Label(f, text=tr("Si en la otra compu ya está Mezclón instalado, alcanza con la carpeta de música: ahí tocás «Mi música» y la encuentra sola."),
                  foreground=DESC, wraplength=470, justify="left").pack(anchor="w", pady=(12, 0))
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(14, 0))

        def go():
            d = dest.get().strip()
            if not d or not os.path.isdir(d):
                messagebox.showinfo(tr("Exportar"), tr("Elegí la unidad o carpeta de destino."), parent=w)
                return
            if not (v_prog.get() or v_music.get()):
                messagebox.showinfo(tr("Exportar"), tr("Marcá al menos una cosa para llevarte."), parent=w)
                return
            files = []
            if v_prog.get() and v_conf.get():
                import tempfile
                files = library.portable_config_files(CONFIG_PATH, STATS_PATH, tempfile.mkdtemp())
            w.destroy()
            pw = show_progress(tr("Exportando al pendrive"), tr("Mezclón copia solo lo que marcaste al destino que elegiste. No toca nada más. No cierres esta ventana."),
                               tr("No se pudo exportar: %s"))

            def fin(r):
                def ui():
                    if r["ok"]:
                        extra = []
                        if r.get("program"):
                            extra.append(tr("Programa: %s") % r["program"])
                        if r.get("music"):
                            extra.append(tr("Música: %s") % r["music"])
                        pw["done"](tr("Listo. %d archivos copiados.") % r["copied"] + ("\n" + "\n".join(extra) if extra else ""))
                        dj.log(tr("Exportado a %s") % d)
                    else:
                        pw["fail"]("; ".join(r["errors"][:3]))
                root.after(0, ui)
            library.export_async(d, program=v_prog.get(), music=v_music.get(), copy_music=v_copy.get(), music_root=cur,
                                 config_files=files, progress=lambda fr, t: root.after(0, lambda: pw["set"](fr, t)), done=fin)
        ttk.Button(row, text=tr("Exportar"), style="Accent.TButton", command=go).pack(side="left")
        ttk.Button(row, text=tr("Cancelar"), command=w.destroy).pack(side="right")
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + max(0, (root.winfo_width() - w.winfo_width()) // 2), root.winfo_rooty() + 60))
        try:
            w.grab_set()
        except Exception:
            pass

    def finish_update(stage, pw=None):
        dj.log(tr("Listo, reiniciando..."))
        dj.stop()
        restart_program(stage)
        root.destroy()

    def show_progress(title, note=None, fail_text=None):
        """Ventana con barra de avance (actualizar el programa, exportar al pendrive). Devuelve {"set", "fail", "done"}."""
        w = tk.Toplevel(root)
        w.title(title)
        w.configure(bg=BG)
        w.resizable(False, False)
        w.transient(root)
        w.protocol("WM_DELETE_WINDOW", lambda: None)          # no se cierra a la mitad
        tk.Label(w, text=title, fg=TXT, bg=BG, font=("TkDefaultFont", 14, "bold")).pack(padx=30, pady=(20, 4))
        tk.Label(w, text=note or tr("Mezclón solo copia los archivos nuevos del programa y se vuelve a abrir solo. No instala nada más ni toca tus archivos. No cierres esta ventana."),
                 fg=DIM, bg=BG, wraplength=420).pack()
        bar = ttk.Progressbar(w, style="Cyan.Horizontal.TProgressbar", length=380, mode="determinate", maximum=100)
        bar.pack(padx=30, pady=(16, 6))
        info = tk.Label(w, text=tr("Preparando..."), fg=ACC, bg=BG, wraplength=380)
        info.pack(pady=(0, 16))
        btn = ttk.Button(w, text=tr("Cerrar"), command=w.destroy)
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + (root.winfo_width() - w.winfo_width()) // 2,
                               root.winfo_rooty() + (root.winfo_height() - w.winfo_height()) // 3))
        try:
            w.grab_set()
        except Exception:
            pass

        def set_(f, t):
            if w.winfo_exists():
                bar["value"] = max(0.0, min(1.0, f)) * 100
                info.config(text=tr("%s  ·  %d %%") % (t, round(f * 100)))

        def fail(msg):
            if w.winfo_exists():
                info.config(text=(fail_text or tr("No se pudo actualizar: %s\nSeguís con la versión actual.")) % msg, fg=T("#ff7a7a"))
                btn.pack(pady=(10, 0))
                w.protocol("WM_DELETE_WINDOW", w.destroy)

        def done(msg):
            if w.winfo_exists():
                bar["value"] = 100
                info.config(text=msg, fg=ACC)
                btn.pack(pady=(10, 0))
                w.protocol("WM_DELETE_WINDOW", w.destroy)
        return {"set": set_, "fail": fail, "done": done}

    notes_win = {"w": None}

    def show_notes(vers, prev=None):
        """Ventana con las novedades de las versiones `vers` (la más nueva primero)."""
        if not vers or notes_win["w"] is not None:
            return
        w = tk.Toplevel(root)
        notes_win["w"] = w
        w.title(tr("Novedades de %s") % APP_NAME)
        w.configure(bg=BG)
        w.geometry("600x520")
        w.transient(root)

        def close():
            notes_win["w"] = None
            w.destroy()
            if news_steps_exist(prev):                              # al actualizar, después de leer las novedades arranca solo el recorrido de lo nuevo
                root.after(400, lambda: start_tour(prev))
        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda e: close())
        head = tk.Frame(w, bg=BG)
        head.pack(fill="x", padx=20, pady=(16, 4))
        tk.Label(head, text=tr("¡Mezclón se actualizó!"), fg=TXT, bg=BG, font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
        tk.Label(head, text=tr("Esto es lo nuevo"), fg=ACC, bg=BG).pack(anchor="w")
        brow = ttk.Frame(w)
        brow.pack(side="bottom", pady=12)
        ttk.Button(brow, text=tr("Entendido, ver lo nuevo") if news_steps_exist(prev) else tr("Entendido"), style="Accent.TButton", command=close).pack(side="left", padx=4)
        box = tk.Frame(w, bg=PANEL)
        box.pack(fill="both", expand=True, padx=20, pady=(6, 0))
        sbn = ttk.Scrollbar(box, orient="vertical")
        txt = tk.Text(box, bg=PANEL, fg=TXT, relief="flat", wrap="word", padx=14, pady=10, highlightthickness=0,
                      yscrollcommand=sbn.set, cursor="arrow", spacing3=4, font=("TkDefaultFont", 10))
        sbn.config(command=txt.yview)
        sbn.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)
        txt.tag_config("ver", foreground=ACC2, font=("TkDefaultFont", 13, "bold"), spacing1=10, spacing3=6)
        txt.tag_config("intro", foreground=DESC)
        txt.tag_config("li", lmargin1=10, lmargin2=26)
        for v in vers:
            nombre, texto = novedades.NOTES[v]
            txt.insert("end", tr("Versión %s%s\n") % (v, tr(" · ") + nombre if nombre else ""), "ver")
            for line in texto.splitlines():
                line = line.strip()
                if not line:
                    continue
                if line.startswith("- "):
                    txt.insert("end", "•  " + line[2:] + "\n", "li")
                else:
                    txt.insert("end", line + "\n", "intro")
        txt.config(state="disabled")
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + (root.winfo_width() - 600) // 2, root.winfo_rooty() + 40))

    # ---------- tutorial en pantalla (primera vez y novedades)
    tour = {"t": None}

    def tour_steps():
        """(desde qué versión existe, paso) en el orden del recorrido; «desde» vacío = desde siempre."""
        cfg_open = lambda: [navbtn["cfg"]] if view["settings"] else []
        return [
            ("", "welcome", dict(target=None, title=tr("¡Bienvenido a Mezclón!"),
                                 text=tr("Es un DJ que mezcla tus canciones solo. Ya viene listo para usar: no hace falta configurar nada. Te muestro lo básico en un minuto."))),
            ("", "add", dict(target=addbtns, title=tr("1. Sumá música"),
                             text=tr("Arrastrá archivos a la ventana o usá este botón: archivos sueltos, una carpeta entera, un link o playlist de YouTube, o «Mi música»."))),
            ("0.26.0", "biblioteca", dict(target=lambda: [navbtn["bib"]], title=tr("Nuevo: la biblioteca"),
                                          text=tr("Todo lo que agregás por link queda guardado acá aunque cierres el programa. Podés buscarlo, mandarlo a la lista y marcarlo «offline» para escucharlo sin internet. La música no ocupa lugar en tu compu: solo se guarda temporalmente, con el tope que elijas en Configuración."))),
            ("0.27.0", "buscador", dict(target=lambda: [navbtn["search"]], title=tr("Nuevo: buscar en YouTube"),
                                        text=tr("En «Buscar» (o dentro de la Biblioteca) podés buscar en YouTube por nombre: ves portada, canal y duración, y lo mandás a la lista o solo a tu biblioteca."))),
            ("0.28.0", "menu", dict(target=lambda: [side], title=tr("Nuevo: el menú lateral"),
                                    text=tr("Mezclón ahora es un reproductor: Inicio, Buscar, Biblioteca (con tus listas adentro) y Sonando (la mesa del DJ de siempre). Tus listas guardadas están abajo."))),
            ("0.28.0", "modo_dj", dict(target=djsw, title=tr("Nuevo: Modo DJ"),
                                       text=tr("Prendido, Mezclón mezcla los temas como siempre. Apagado, suenan uno detrás del otro con un fundido corto, como un reproductor común."))),
            ("0.29.0", "atajos", dict(target=None, title=tr("Nuevo: atajos y portadas"),
                                      text=tr("Ctrl + 1 a 4 cambia de pantalla, Ctrl + F busca en la pantalla donde estés y Ctrl + D prende o apaga el Modo DJ (F1 muestra todos). Ahora las canciones tienen portada en Inicio y Biblioteca."))),
            ("0.30.0", "spotify", dict(target=None, title=tr("Nuevo: estilo reproductor"),
                                       text=tr("Arriba tenés atrás, adelante, inicio y el buscador; a la izquierda tu biblioteca con filtros; abajo, lo que suena y los controles. Clic derecho en una lista para editarla o fijarla."))),
            ("", "genre", dict(target=genre, title=tr("2. El género"),
                               text=tr("«Automático» funciona bien: Mezclón se da cuenta por la carpeta. Si querés, elegí un género para ajustar cómo mezcla."))),
            ("", "list", dict(target=tree, title=tr("3. Tu lista"),
                              text=tr("Acá van los temas. Mezclón los analiza solo (ritmo, tono y energía) y decide cuál sigue y cómo mezclarlo."))),
            ("", "play", dict(target=[playbtn, pbtn, stopbtn], title=tr("4. ¡A mezclar!"),
                              text=tr("Apretá Iniciar y empieza la mezcla. Pausar y Detener la frenan; Detener además muestra el resumen de la sesión."))),
            ("", "skip", dict(target=skipbtn, title=tr("Mezclar ya"), text=tr("¿Querés pasar al próximo tema ahora mismo? Este botón hace la transición cuando vos digas."))),
            ("0.21.0", "preview", dict(target=prevbtn, title=tr("Vista previa"),
                                       text=tr("Escuchá cómo va a sonar la próxima mezcla por unos auriculares (u otra salida de audio) sin que la oiga la fiesta. El dispositivo se elige en Configuración."))),
            ("", "party", dict(target=[recbtn, partybtn], title=tr("Grabar y Modo fiesta"),
                               text=tr("Grabar guarda la mezcla en un mp3. Modo fiesta bloquea los controles para que nadie toque nada; se sale manteniendo apretado 3 segundos."))),
            ("", "guests", dict(target=guestbtn, title=tr("Invitados"), text=tr("Tus invitados escanean un QR y piden temas desde su celular."))),
            ("0.21.0", "engine", dict(target=engl, title=tr("El motor"),
                                      text=tr("Acá ves qué motor está usando: Mezclón IA (si instalaste el Paquete IA opcional) o el clásico. Los dos mezclan bien."))),
            ("", "cfg", dict(target=lambda: [navbtn["cfg"]], click=True, pre=lambda: goto("now"), title=tr("Configuración"),
                             text=tr("Está todo ajustable, pero no hace falta cambiar nada. Tocá el botón para espiar."))),
            ("", "tabs", dict(target=lambda: [tabs] if view["settings"] else [], title=tr("Todo en pestañas"),
                              text=tr("Audio, Ecualizador, DJ y mezcla, Biblioteca y caché, Invitados y pedidos, Apariencia y Avanzado. Y arriba a la derecha hay un buscador para encontrar cualquier opción."))),
            ("", "back", dict(target=cfg_open, click=True, title=tr("Volvamos"), text=tr("Tocá «Volver» para regresar a la mesa."))),
            ("0.21.0", "about", dict(target=aboutl, pre=lambda: show_settings(False), title=tr("Ayuda y diagnóstico"),
                                     text=tr("En «Acerca de» están la versión, la licencia, «Exportar diagnóstico» si algo falla y «Ver tutorial» para repetir este recorrido."))),
            ("0.24.0", "tutorial_new", dict(target=aboutl, pre=lambda: show_settings(False), title=tr("Nuevo: el tutorial"),
                                            text=tr("Este recorrido ahora se repite cuando quieras desde «Acerca de» → «Ver tutorial»."))),
            ("", "end", dict(target=None, title=tr("¡Listo!"), text=tr("Sumá tus canciones y apretá Iniciar. Si querés repetir esto: Acerca de → Ver tutorial."))),
        ]

    def _to_now(steps):
        keep = ("welcome", "add", "biblioteca", "buscador", "menu", "genre", "cfg", "tabs", "back", "end")
        out = []
        for since, key, d in steps:
            if key not in keep and "pre" not in d:
                d["pre"] = lambda: goto("now")
            out.append((since, key, d))
        return out

    def start_tour(prev=None, after=None):
        """prev=None: recorrido completo; prev='0.20.3': solo lo que apareció después de esa versión."""
        if tour["t"] is not None and tour["t"].active or party["on"]:
            return
        steps = []
        for since, key, st in _to_now(tour_steps()):
            if prev is None:
                if not key.endswith("_new"):                       # los pasos «nuevo» solo cuentan en el recorrido de novedades
                    steps.append(st)
            elif since and ver_tuple(prev) < ver_tuple(since):
                steps.append(st)
        if not steps:
            return
        show_settings(False)
        show_guests(False)
        colors = dict(bg=BG, panel=PANEL, txt=TXT, dim=DIM, acc=ACC)
        labels = dict(next=tr("Siguiente ▸"), skip=tr("Saltar tutorial"), done=tr("Terminar"), of=tr("de"), tap=iconos.strip(tr("👆 Tocá lo marcado")))
        done = lambda finished: (show_settings(False), after() if after else None)
        tour["t"] = tutorial.Tour(root, steps, colors, labels, done)
        tour["t"].start()

    def news_steps_exist(prev):
        return bool(prev) and any(since and ver_tuple(prev) < ver_tuple(since) <= ver_tuple(__version__) for since, _k, _s in tour_steps())

    def maybe_show_notes():
        """Tras actualizar (o al abrir una versión nueva): novedades de esta versión y de las que se saltó."""
        cur = __version__
        if seen["v"] == cur or cur not in novedades.NOTES:
            seen["v"], _ = cur, persist()
            return
        updated = "--updated" in sys.argv
        prev = seen["v"]
        if first_run and not prev and not updated:
            seen["v"], _ = cur, persist()                     # instalación nueva: nada que contar
            return
        vers = sorted([v for v in novedades.NOTES if v == cur or (prev and ver_tuple(prev) < ver_tuple(v) < ver_tuple(cur))],
                      key=ver_tuple, reverse=True)
        seen["v"] = cur
        persist()
        show_notes(vers, prev)

    ttk.Button(updf, text=tr("Buscar ahora"), command=lambda: start_updates(True)).pack(anchor="w", pady=(4, 8))
    show_versions()
    ttk.Button(updf, text=tr("Restaurar valores originales"), command=reset_defaults).pack(anchor="w", pady=(6, 0))
    ttk.Label(cols, text=tr("Tus cambios se guardan solos y se recuerdan la próxima vez que abras el programa. "
                         "La música sigue sonando mientras estás acá.  ·  Versión %s") % __version__, foreground=DESC).grid(row=2, column=0, columnspan=2, sticky="w", padx=14, pady=(6, 0))

    # ----- pestaña: ecualizador general (actúa sobre todo el sonido; el EQ del DJ trabaja por debajo)
    PRESETS = {tr("Plano"): [0, 0, 0, 0, 0], tr("Más graves"): [6, 3, 0, 0, 0], tr("Fiesta"): [5, 1, -2, 2, 4],
               tr("Voces claras"): [-2, -1, 3, 3, 1], tr("Suave (menos agudos)"): [1, 0, 0, -3, -5]}
    eqpage.columnconfigure(0, weight=1)
    eqpage.rowconfigure(2, weight=1)
    ttk.Label(eqpage, text=tr("Ecualizador general"), font=fh2, foreground=ACC).grid(row=0, column=0, sticky="w", padx=14)
    ttk.Label(eqpage, text=tr("Afecta a todo lo que suena y se aplica encima de la ecualización automática del DJ y de sus mezclas. "
                           "No cambia las canciones que guardás."), foreground=DESC, wraplength=800, justify="left").grid(row=1, column=0, sticky="w", padx=14, pady=(0, 6))
    body = ttk.Frame(eqpage)
    body.grid(row=2, column=0, sticky="nsew", padx=14)
    body.columnconfigure(0, weight=1)
    body.rowconfigure(0, weight=1)
    curve = tk.Canvas(body, bg=PANEL, highlightthickness=0, height=120)
    curve.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
    sl = ttk.Frame(body)
    sl.grid(row=1, column=0, sticky="ew")
    scales, dblbls = [], []

    def draw_curve(ev=None):
        w, h = max(curve.winfo_width(), 50), max(curve.winfo_height(), 50)
        curve.delete("all")
        for db in (-12, -6, 0, 6, 12):
            y = h / 2 - db / 12 * (h / 2 - 8)
            curve.create_line(0, y, w, y, fill=T("#3b4256") if db == 0 else T("#242836"))
            curve.create_text(4, y - 7, text="%+d dB" % db if db else "0 dB", anchor="w", fill=DIM, font=("TkDefaultFont", 7))
        for fq in (50, 100, 500, 1000, 5000, 10000):
            x = w * math.log10(fq / 20.0) / 3.0
            curve.create_line(x, 0, x, h, fill=T("#242836"))
            curve.create_text(x + 3, h - 8, text=("%dk" % (fq // 1000)) if fq >= 1000 else str(fq), anchor="w", fill=DIM, font=("TkDefaultFont", 7))
        fr = np.geomspace(20, 20000, 160)
        _, hh = signal.sosfreqz(master_sos(eq_vals), worN=fr, fs=SR)
        pts = []
        for fq, v in zip(fr, hh):
            db = max(-14.0, min(14.0, 20 * math.log10(abs(v) + 1e-9)))
            pts += [w * math.log10(fq / 20.0) / 3.0, h / 2 - db / 12 * (h / 2 - 8)]
        curve.create_line(*pts, fill=ACC, width=2, smooth=True)

    curve.bind("<Configure>", draw_curve)

    def eq_apply(save=False):
        dj.engine.meq.set_gains(eq_vals)
        for k, lb in enumerate(dblbls):
            lb.config(text="%+.0f dB" % eq_vals[k])
        draw_curve()
        if save:
            persist()
            cur = [round(v) for v in eq_vals]
            presetv.set(next((n for n, v in PRESETS.items() if v == cur), tr("Personalizado")))

    def eq_set(vals):
        for k, v in enumerate(vals):
            eq_vals[k] = float(v)
            scales[k].set(float(v))
        eq_apply(True)

    def make_slider(k, label):
        f = ttk.Frame(sl)
        f.grid(row=0, column=k, sticky="ns", padx=6)
        sl.columnconfigure(k, weight=1)
        lb = ttk.Label(f, text="%+.0f dB" % eq_vals[k], foreground=DESC)
        lb.pack()
        sc = ttk.Scale(f, from_=12, to=-12, orient="vertical", length=110, value=eq_vals[k],
                       command=lambda v, k=k: (eq_vals.__setitem__(k, round(float(v) * 2) / 2), eq_apply()))
        sc.pack(pady=2)
        sc.bind("<ButtonRelease-1>", lambda ev: eq_apply(True))
        sc.bind("<Double-Button-1>", lambda ev, k=k: (eq_vals.__setitem__(k, 0.0), sc.set(0.0), eq_apply(True)))
        ttk.Label(f, text=label).pack()
        scales.append(sc)
        dblbls.append(lb)

    for k, (_, _, lab) in enumerate(MASTER_BANDS):
        make_slider(k, lab)
    bar = ttk.Frame(eqpage)
    bar.grid(row=3, column=0, sticky="w", padx=14, pady=(8, 0))
    ttk.Label(bar, text=tr("Preajuste:")).pack(side="left")
    presetv = tk.StringVar(value=tr("Plano"))
    pc = ttk.Combobox(bar, values=list(PRESETS) + [tr("Personalizado")], textvariable=presetv, state="readonly", width=22)
    pc.pack(side="left", padx=6)
    pc.bind("<<ComboboxSelected>>", lambda ev: eq_set(PRESETS[presetv.get()]) if presetv.get() in PRESETS else None)
    ttk.Button(bar, text=tr("Restablecer"), command=lambda: eq_set([0] * 5)).pack(side="left", padx=6)
    ttk.Label(bar, text=tr("(doble clic en un deslizador lo vuelve a 0)"), foreground=DESC).pack(side="left", padx=6)
    presetv.set(next((n for n, v in PRESETS.items() if v == [round(x) for x in eq_vals]), tr("Personalizado")))

    def on_lid():
        dj.lid_mode = lidv.get(); persist()

    def on_max(*_):
        for g, v in maxv.items():
            try:
                dj.guest_max[g] = int(max(1, min(30, int(v.get()))))
            except ValueError:
                pass
        persist()

    lc = section(guestcfg, 0, tr("Notebook cerrada"))
    option(lc, tr("Seguir sonando con la tapa cerrada"), lidv,
           tr("Mientras hay una sesión con pedidos de invitados, cerrar la tapa no suspende la notebook y la pantalla se apaga sola. "
           "Al terminar, Windows vuelve a como lo tenías. ") + tr(guests.HEAT_WARNING), on_lid)
    mc = section(guestcfg, 1, tr("Duración máxima de un pedido (minutos)"))
    ttk.Label(mc, text=tr("Según el género de la sesión. Sirve para que no entren mixes ni videos con varias canciones."),
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(0, 6))
    mgrid = ttk.Frame(mc)
    mgrid.pack(anchor="w")
    for i, g in enumerate(guests.DEFAULT_MAX_MIN):
        r, c = i % 6, (i // 6) * 2
        ttk.Label(mgrid, text=genre_label(g)).grid(row=r, column=c, sticky="w", padx=(0, 8), pady=2)
        sp = ttk.Spinbox(mgrid, from_=1, to=30, width=4, textvariable=maxv[g], command=on_max)
        sp.grid(row=r, column=c + 1, sticky="w", padx=(0, 22), pady=2)
        sp.bind("<FocusOut>", on_max)
        sp.bind("<Return>", on_max)

    def on_boost(*_):
        try:
            dj.guest_boost = int(max(0, min(90, int(boostv.get()))))
        except ValueError:
            pass
        persist()

    def on_host():
        dj.notify_host = hostv.get(); persist()

    def on_ntfy():
        if ntfyv.get() and not topicv.get():
            topicv.set(guests.new_ntfy_topic())
        dj.ntfy_on, dj.ntfy_topic = ntfyv.get(), topicv.get()
        persist()

    pc_ = section(guestcfg, 0, tr("Prioridad a los invitados"), row=1)
    ttk.Label(pc_, text=tr("Los temas pedidos por invitados y tus favoritos (★) tienen este % de ventaja para ser el próximo, "
              "pero solo si se mezclan bien con el que suena (tempo y tono parecidos). Los pedidos, además, tienen que ser del género de la fiesta. 0 = sin ventaja."),
              foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(0, 6))
    br = ttk.Frame(pc_)
    br.pack(anchor="w")
    bsp = ttk.Spinbox(br, from_=0, to=90, increment=5, width=4, textvariable=boostv, command=on_boost)
    bsp.pack(side="left")
    bsp.bind("<FocusOut>", on_boost)
    bsp.bind("<Return>", on_boost)
    ttk.Label(br, text="%").pack(side="left", padx=4)
    nc_ = section(guestcfg, 1, tr("Avisos de pedidos nuevos"), row=1)
    option(nc_, tr("Aviso en esta compu (sin sonido)"), hostv,
           tr("Parpadea la barra de tareas y se muestra en el botón Invitados cuando llega un pedido. Nunca suena ni corta la música. "
           "El celular de administrador puede sonar o vibrar si tocás «Activar avisos» en su panel."), on_host)
    option(nc_, tr("Avisar también al celular con la app ntfy"), ntfyv,
           tr("Llega aunque el celular esté bloqueado. Instalá la app ntfy, suscribite al tema de abajo y listo. "
           "Necesita internet y el título del pedido pasa por ntfy.sh."), on_ntfy)
    ttk.Entry(nc_, textvariable=topicv, state="readonly", width=34).pack(anchor="w", padx=(24, 0))


    # ---------- pestaña «Mi música»
    lg = section(savepg, 1, tr("Carpeta de música"))
    ttk.Label(lg, text=tr("Una carpeta con una subcarpeta por género: ponés las canciones donde corresponda y «Mi música» las carga todas, "
                          "con el género de cada carpeta."), foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(0, 8))
    rootlbl = ttk.Label(lg, text="", wraplength=380, justify="left")
    rootlbl.pack(anchor="w", pady=(0, 8))
    for txt, cmd in ((tr("Cargar mi música ahora"), lambda: load_library()), (tr("Abrir la carpeta"), open_root),
                     (tr("Elegir otra carpeta…"), pick_root), (tr("Crear las carpetas de géneros…"), make_structure)):
        ttk.Button(lg, text=txt, command=cmd).pack(anchor="w", pady=2)
    pg_ = section(savepg, 1, tr("Pendrive"), row=1)
    ttk.Label(pg_, text=tr("Llevate todo a otra compu: el programa completo en un pendrive (funciona sin instalar nada y no deja rastros), "
                           "y la carpeta de música aparte, por si en esa compu ya tenés Mezclón."), foreground=DESC, wraplength=380, justify="left").pack(anchor="w", pady=(0, 8))
    ttk.Button(pg_, text=tr("Exportar a un pendrive…"), command=export_dialog).pack(anchor="w", pady=2)
    if library.PORTABLE:
        ttk.Label(pg_, text=tr("Modo portátil: la configuración y las descargas se guardan en este pendrive."), foreground=ACC2, wraplength=380, justify="left").pack(anchor="w", pady=(10, 0))
    lib_refresh()

    tab = {"v": "aud"}
    tbtn = {}
    setpages = {"aud": audpg_o, "eq": eqpage, "gen": cols_o, "save": savepg_o, "guest": guestcfg_o, "app": apppg_o, "adv": advpg_o}

    def show_tab(name):
        tab["v"] = name
        pages = setpages
        for pg in pages.values():
            pg.grid_forget()
        pages[name].grid(row=2, column=0, columnspan=2, sticky="nsew")
        scr["cv"] = getattr(pages[name], "cv", None)
        if scr["cv"] is not None:
            scr["cv"].yview_moveto(0)
        for n, b in tbtn.items():
            b.state(["disabled"] if n == name else ["!disabled"])
        if name == "eq":
            root.after(50, draw_curve)

    for n, t in (("aud", tr("Audio")), ("eq", tr("Ecualizador")), ("gen", tr("DJ y mezcla")), ("save", tr("Biblioteca y caché")),
                 ("guest", tr("Invitados y pedidos")), ("app", tr("Apariencia")), ("adv", tr("Avanzado"))):
        tbtn[n] = ttk.Button(tabs, text=t, command=lambda n=n: show_tab(n))
        tbtn[n].pack(side="left", padx=2)
    show_tab("aud")

    # ---- buscador de opciones: escribís una palabra y te lleva a la pestaña donde está
    import unicodedata

    def fold(t):
        return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")

    def page_of(w):
        outer = {v: k for k, v in setpages.items()}
        while w is not None:
            if w in outer:
                return outer[w]
            w = getattr(w, "master", None)
        return None

    def option_hits(q, limit=8):
        q = fold(q.strip())
        if len(q) < 2:
            return []
        seen, out = set(), []

        def walk(w):
            for c in w.winfo_children():
                yield c
                yield from walk(c)
        for w in walk(setf):
            if not isinstance(w, (ttk.Label, ttk.Checkbutton, ttk.Button, tk.Label)) or w in tbtn.values():
                continue
            try:
                t = str(w.cget("text")).strip()
            except tk.TclError:
                continue
            if len(t) < 3 or q not in fold(t):
                continue
            pg = page_of(w)
            key = (pg, t[:50])
            if pg and key not in seen:
                seen.add(key)
                out.append((pg, t))
            if len(out) >= 40:
                break
        out.sort(key=lambda x: len(x[1]) > 45)           # primero los nombres de opciones, después las descripciones
        return out[:limit]

    sq = tk.StringVar()
    sent = ttk.Entry(setf, textvariable=sq, width=26)
    sent.grid(row=0, column=1, sticky="e", padx=14, pady=(6, 0))
    slist = tk.Listbox(setf, height=8, bg=PANEL, fg=TXT, selectbackground=T("#15485c"), selectforeground=TXT,
                       highlightthickness=1, highlightbackground=ACC, borderwidth=0, activestyle="none")
    sres = []

    def do_sfind(*_):
        sres[:] = option_hits(sq.get())
        slist.delete(0, "end")
        for pg, t in sres:
            slist.insert("end", "%s  ›  %s" % (tbtn[pg].cget("text"), t.replace("\n", " ")[:62] + ("…" if len(t) > 62 else "")))
        if sres:
            slist.configure(height=min(len(sres), 8))
            slist.place(in_=sent, relx=1.0, rely=1.0, anchor="ne", width=420)
            slist.lift()
        else:
            slist.place_forget()

    def sgo(ev=None):
        sel = slist.curselection() or ((0,) if sres else ())
        if sel:
            show_tab(sres[sel[0]][0])
            slist.place_forget()
            sq.set("")
    sq.trace_add("write", do_sfind)
    sent.bind("<Return>", sgo)
    sent.bind("<Escape>", lambda e: (slist.place_forget(), sq.set("")))
    slist.bind("<ButtonRelease-1>", sgo)

    # ---------- pantalla de invitados (beta): QR, pedidos esperando y link de administrador
    QRS = 220
    guestf = ttk.Frame(root)
    gtop = ttk.Frame(guestf)
    gtop.pack(fill="x", pady=(2, 4))
    ttk.Label(gtop, text=tr("Invitados (beta)"), font=fh1).pack(side="left", padx=4)
    ttk.Button(gtop, text=tr("← Volver"), command=lambda: show_guests(False)).pack(side="right", padx=4)

    def on_guests():
        dj.set_guests(guestv.get()); persist()

    ttk.Checkbutton(guestf, text=tr("Dejar que los invitados pidan temas con un QR (se activa al apretar Iniciar)"),
                    variable=guestv, command=on_guests).pack(anchor="w", padx=6)
    gbody = ttk.Frame(guestf)
    gbody.pack(fill="both", expand=True, pady=(6, 0))
    gbody.columnconfigure(1, weight=1)
    gbody.rowconfigure(0, weight=1)
    gl = ttk.Frame(gbody)
    gl.grid(row=0, column=0, sticky="n", padx=(6, 16))
    qrcap = ttk.Label(gl, text=tr("QR para invitados"), foreground=DIM, justify="center", wraplength=QRS)
    qrcap.pack(pady=(0, 4))
    qrc = tk.Canvas(gl, width=QRS, height=QRS, bg=T("#ffffff"), highlightthickness=0)
    qrc.pack()
    urlv = tk.StringVar()
    ttk.Label(gl, textvariable=urlv, foreground=DIM, wraplength=QRS, justify="center").pack(pady=(4, 2))

    def copy_text(t):
        if t:
            root.clipboard_clear()
            root.clipboard_append(t)
            dj.log(tr("Link copiado"))

    ttk.Button(gl, text=tr("Copiar link para invitados"), command=lambda: copy_text(urlv.get())).pack()
    gr = ttk.Frame(gbody)
    gr.grid(row=0, column=1, sticky="nsew")
    gr.rowconfigure(1, weight=1)
    gr.columnconfigure(0, weight=1)
    ttk.Label(gr, text=tr("Pedidos esperando tu aprobación"), font=fh2, foreground=ACC).grid(row=0, column=0, sticky="w")
    gtree = ttk.Treeview(gr, columns=("t", "c", "g", "d"), show="headings", height=5, selectmode="extended")
    for c, t, w in (("t", tr("Tema"), 230), ("c", tr("Canal"), 110), ("g", tr("Género"), 90), ("d", tr("Dur."), 45)):
        gtree.heading(c, text=t)
        gtree.column(c, width=w, anchor="w" if c != "d" else "center")
    gtree.grid(row=1, column=0, sticky="nsew", pady=(4, 4))
    gbt = ttk.Frame(gr)
    gbt.grid(row=2, column=0, sticky="w")

    def decide_sel(ok):
        gs = dj.guest
        if gs is not None:
            for rid in gtree.selection():
                gs.decide(rid, ok)

    ibtn(gbt, "ok", tr("✓ Aceptar"), command=lambda: decide_sel(True)).pack(side="left", padx=(0, 6))
    ibtn(gbt, "cerrar", tr("✗ Rechazar"), command=lambda: decide_sel(False)).pack(side="left")
    ttk.Label(gr, text=tr("Link de administrador (para aprobar desde el celular)"), foreground=DIM).grid(row=3, column=0, sticky="w", pady=(10, 2))
    gar = ttk.Frame(gr)
    gar.grid(row=4, column=0, sticky="we")
    gar.columnconfigure(0, weight=1)
    adminv = tk.StringVar()
    adminent = ttk.Entry(gar, textvariable=adminv, show="•", state="readonly")
    adminent.grid(row=0, column=0, sticky="we")
    admin_vis = {"v": False}
    eye = ttk.Button(gar, image=ic("ojo", TXT, 15), width=3, command=lambda: toggle_eye())
    eye.grid(row=0, column=1, padx=(6, 0))
    ttk.Button(gar, text=tr("Copiar"), command=lambda: copy_text(adminv.get())).grid(row=0, column=2, padx=(6, 0))
    mrow = ttk.Frame(gr)
    mrow.grid(row=5, column=0, sticky="we", pady=(8, 0))
    mrow.columnconfigure(1, weight=1)
    ttk.Label(mrow, text=tr("Mensaje para los invitados:")).grid(row=0, column=0, sticky="w")
    mentry = ttk.Entry(mrow, textvariable=msgv)
    mentry.grid(row=0, column=1, sticky="we", padx=6)

    def set_msg(ev=None):
        txt = re.sub(r"[\x00-\x1f\x7f]", " ", msgv.get()).strip()[:120]
        dj.guest_msg = saved["msg"] = txt
        msgv.set(txt)
        persist()
    mentry.bind("<Return>", set_msg)
    mentry.bind("<FocusOut>", set_msg)
    ttk.Button(mrow, text=tr("Poner"), command=set_msg).grid(row=0, column=2)

    def on_open():
        dj.guests_open = openv.get()
        dj.log(tr("Pedidos de invitados ") + ("abiertos" if dj.guests_open else "cerrados"))
    ttk.Checkbutton(gr, text=tr("Pedidos abiertos (destildá para pausarlos sin cerrar la sesión)"), variable=openv,
                    command=on_open).grid(row=6, column=0, sticky="w", pady=(4, 0))

    def on_name():
        dj.name_required = namev.get()
        persist()
    ttk.Checkbutton(gr, text=tr("Pedir el nombre a quien pide un tema (destildá para que sea opcional)"), variable=namev,
                    command=on_name).grid(row=7, column=0, sticky="w", pady=(2, 0))
    gstat = ttk.Label(gr, text="", foreground=DIM, wraplength=470, justify="left")
    gstat.grid(row=8, column=0, sticky="w", pady=(8, 0))
    gshown = {"key": None, "rows": None}

    def toggle_eye():
        admin_vis["v"] = not admin_vis["v"]
        adminent.config(show="" if admin_vis["v"] else "•")
        eye.config(image=ic("ojo", ACC if admin_vis["v"] else TXT, 15))
        gshown["key"] = None

    def draw_qr(m):
        qrc.delete("all")
        n, q = len(m), 4
        cell = max(1, QRS // (n + 2 * q))
        off = (QRS - cell * (n + 2 * q)) // 2
        for y, row in enumerate(m):
            for x, v in enumerate(row):
                if v:
                    qrc.create_rectangle(off + (x + q) * cell, off + (y + q) * cell, off + (x + q + 1) * cell,
                                         off + (y + q + 1) * cell, fill=T("#000000"), outline="")

    def draw_text(t):
        qrc.delete("all")
        qrc.create_text(QRS // 2, QRS // 2, text=t, fill=T("#444444"), width=QRS - 30, justify="center", font=fh2)

    def host_alert(n):
        """Aviso solo visual (nada suena ni corta la música): parpadea la barra de tareas y se ve en el botón Invitados."""
        try:
            import ctypes
            ctypes.windll.user32.FlashWindow(int(root.wm_frame(), 16), True)
        except Exception:
            pass

    def refresh_guests():
        if dj.recent_dirty:
            dj.recent_dirty = False
            persist()
        if dj.guest_alerts:
            n = len(dj.guest_alerts)
            del dj.guest_alerts[:]
            host_alert(n)
        gs = dj.guest
        pend, tot = gs.counts() if gs is not None else (0, 0)
        bset(guestbtn, "invitados", tr("👥 Invitados") + (" (%d)" % pend if pend else ""))
        if view["guests"]:
            key = (gs.guest_tok if gs is not None else None, admin_vis["v"], guestv.get())
            if key != gshown["key"]:
                gshown["key"] = key
                try:
                    if gs is None:
                        draw_text(tr("Apretá Iniciar y acá aparece el QR") if guestv.get() else tr("Activá la casilla de arriba"))
                        qrcap.config(text=tr("QR para invitados"), foreground=DIM)
                        urlv.set("")
                        adminv.set("")
                    elif admin_vis["v"]:
                        draw_qr(guests.qr_matrix(gs.admin_url))
                        qrcap.config(text=tr("QR de ADMINISTRADOR\nno se lo muestres a los invitados"), foreground=T("#ff8a8a"))
                        urlv.set(gs.guest_url)
                        adminv.set(gs.admin_url)
                    else:
                        draw_qr(guests.qr_matrix(gs.guest_url))
                        qrcap.config(text=tr("QR para invitados"), foreground=DIM)
                        urlv.set(gs.guest_url)
                        adminv.set(gs.admin_url)
                except Exception as ex:
                    draw_text(tr("No pude dibujar el QR: %s") % ex)
            rows = gs.pending_list() if gs is not None else []
            sig = tuple((r["rid"], r.get("genre")) for r in rows)
            if sig != gshown["rows"]:
                gshown["rows"] = sig
                sel = set(gtree.selection())
                gtree.delete(*gtree.get_children())
                for r in rows:
                    gl_ = (r["genre_label"] + (" !" if r.get("other") else "")) if r.get("genre_label") else "—"
                    gtree.insert("", "end", iid=r["rid"], values=(r["title"], r["channel"], gl_, guests.fmt_dur(r["duration"])))
                    if r["rid"] in sel:
                        gtree.selection_add(r["rid"])
            if gs is None:
                msg = (tr("Los pedidos se abren al apretar Iniciar y se cierran al Detener.") if guestv.get()
                       else tr("Están apagados. Activá la casilla de arriba."))
            else:
                msg = tr("Sesión activa · %d pedidos, %d esperando. Los invitados tienen que estar en la misma red Wi-Fi.") % (tot, pend)
                if gs.ip is None:
                    msg += tr("\nNo encontré una red local: conectá la compu al Wi-Fi o usá el hotspot del celular.")
                if dj.guest_lid:
                    msg += "\n" + tr(guests.HEAT_WARNING)
            gstat.config(text=msg)
        root.after(700, refresh_guests)

    def show_guests(v):
        if v == view["guests"]:
            return
        if v:
            gshown["key"], gshown["rows"] = None, None
        goto("guests" if v else nav["last"])

    def on_stop():
        summary = dj.stop()
        if summary is not None and wrapv.get():
            root.after(300, lambda: show_wrapped(summary))

    pv_win = {"w": None}

    def show_preview():
        """Vista previa de la próxima transición: se arma sin sonar y se escucha por los auriculares (otra salida de audio)."""
        if party["on"]:
            return
        if pv_win["w"] is not None:
            try:
                pv_win["w"].lift()
                return
            except Exception:
                pv_win["w"] = None
        w = tk.Toplevel(root)
        pv_win["w"] = w
        w.title(tr("Vista previa de la próxima mezcla"))
        w.configure(bg=BG)
        w.transient(root)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=14)
        f.pack()
        ttk.Label(f, text=tr("Vista previa de la próxima mezcla"), font=fh1, foreground=ACC).pack(anchor="w")
        dev = dj.preview_dev
        ttk.Label(f, text=(tr("Sale por: %s") % dev) if dev else tr("Elegí unos auriculares en Configuración (Auriculares) para escuchar la vista previa sin que la oiga la fiesta."),
                  foreground=DIM, wraplength=400, justify="left").pack(anchor="w", pady=(2, 8))
        info = ttk.Label(f, text="", wraplength=400, justify="left")
        info.pack(anchor="w", pady=(0, 8))
        st = {"audio": None, "busy": False}

        def build(autoplay=True):
            if st["busy"]:
                return
            st["busy"] = True
            pplayer.stop()
            info.config(text=tr("Armando la vista previa…"))

            def work():
                a, mv, why = dj.preview_next()
                def done():
                    st["busy"] = False
                    if not w.winfo_exists():
                        return
                    st["audio"] = a
                    if a is None:
                        info.config(text=why)
                        return
                    info.config(text=tr("Técnica: %s · %d s") % (mv, round(len(a) / SR)))
                    if autoplay:
                        play()
                root.after(0, done)
            threading.Thread(target=work, daemon=True).start()

        def play():
            if st["audio"] is None:
                build(True)
                return
            why = pplayer.play(st["audio"], dj.preview_dev)
            if why:
                info.config(text=why)

        def change():
            mv = dj.change_next_move()
            if mv is None:
                info.config(text=tr("Todavía no hay un tema siguiente listo (o ya está mezclando)"))
                return
            build(True)

        def close():
            pplayer.stop()
            pv_win["w"] = None
            w.destroy()
        row = ttk.Frame(f)
        row.pack(fill="x")
        ibtn(row, "play", tr("▶ Escuchar"), style="Accent.TButton", command=lambda: build(True)).pack(side="left")
        ibtn(row, "stop", tr("■ Parar"), command=pplayer.stop).pack(side="left", padx=6)
        ibtn(row, "actualizar", tr("⟳ Cambiar técnica"), command=change).pack(side="left")
        ttk.Button(row, text=tr("Cerrar"), command=close).pack(side="right")
        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda e: close())
        build(False)
        w.focus_set()

    def wr_texts(summ, then):
        """Antes de dibujar las tarjetas: se pueden cambiar los textos (para una juntada de día, escuchar solo, subir a historias...)."""
        w = tk.Toplevel(root)
        w.title(tr("Textos del resumen"))
        w.configure(bg=BG)
        w.transient(root)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=14)
        f.pack()
        ttk.Label(f, text=tr("Textos del resumen"), font=fh1, foreground=ACC).pack(anchor="w")
        ttk.Label(f, text=tr("Cambiá lo que dice el resumen antes de generar las imágenes. Si dejás un campo vacío se usa el texto de siempre."),
                  foreground=DIM, wraplength=420, justify="left").pack(anchor="w", pady=(2, 8))
        names = {"auto": tr("Fiesta o juntada (automático)"), "solo": tr("Escuchando yo solo")}
        pv = tk.StringVar(value=names[summ.get("preset", wrp["v"]) if summ.get("preset", wrp["v"]) in names else "auto"])
        ttk.Label(f, text=tr("Tipo de sesión")).pack(anchor="w")
        pc = ttk.Combobox(f, textvariable=pv, values=list(names.values()), state="readonly", width=40)
        pc.pack(anchor="w", pady=(0, 8))
        labels = {"title": tr("Título (portada y sello)"), "ticket": tr("Encabezado del ticket"),
                  "thanks": tr("Despedida del ticket"), "rhythm": tr("Frase del ritmo")}
        vs = {}
        cur = dict(summ, preset=next((k for k, v in names.items() if v == pv.get()), "auto"))
        base = wrapped.texts(cur)
        for k in wrapped.TEXT_KEYS:
            ttk.Label(f, text=labels[k]).pack(anchor="w")
            vs[k] = tk.StringVar(value=base[k])
            e_ = ttk.Entry(f, textvariable=vs[k], width=44)
            e_.pack(anchor="w", pady=(0, 6))
            vs[k].trace_add("write", lambda *a, k=k: vs[k].get()[wrapped.TEXT_MAX[k]:] and vs[k].set(vs[k].get()[:wrapped.TEXT_MAX[k]]))

        def key():
            return next((k for k, v in names.items() if v == pv.get()), "auto")

        def fill(*a):
            t = wrapped.texts(dict(summ, preset=key(), texts={}))
            for k in wrapped.TEXT_KEYS:
                vs[k].set(t[k])
        pc.bind("<<ComboboxSelected>>", fill)

        def go():
            k = key()
            dflt = wrapped.texts(dict(summ, preset=k, texts={}))
            summ["preset"] = k
            summ["texts"] = {n: vs[n].get().strip() for n in wrapped.TEXT_KEYS if vs[n].get().strip() and vs[n].get().strip() != dflt[n]}
            wrp["v"] = k
            persist()
            wrapped.save_last(summ)
            w.destroy()
            then()
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text=tr("Generar tarjetas"), style="Accent.TButton", command=go).pack(side="left")
        ttk.Button(row, text=tr("Restablecer"), command=fill).pack(side="left", padx=6)
        ttk.Button(row, text=tr("Cancelar"), command=w.destroy).pack(side="right")
        w.bind("<Return>", lambda e: go())
        w.bind("<Escape>", lambda e: w.destroy())
        w.focus_set()

    def show_wrapped(summ):
        wr_texts(summ, lambda: show_cards(summ))

    def show_cards(summ):
        """Resumen de la sesión: tarjetas para mirar de a una y guardar como imagen."""
        w = tk.Toplevel(root)
        w.title(tr("Resumen de la sesión"))
        w.configure(bg=BG)
        w.transient(root)
        f = ttk.Frame(w, padding=14)
        f.pack()
        try:
            from PIL import ImageTk
            cards = wrapped.render_cards(summ)
        except Exception as ex:
            dj.log(tr("No pude dibujar las tarjetas (%s); muestro el resumen en texto") % ex)
            cards = None
        if not cards:
            lines = [wrapped.texts(summ)["title"], "", tr("Música: %s") % wrapped.fmt_hm(summ["music"]), tr("Temas: %d") % summ["tracks"],
                     tr("Mezclas: %d") % summ["mixes"]]
            if summ.get("asked"):
                lines.append(tr("Pedidos: %d") % summ["asked"]["total"])
            ttk.Label(f, text="\n".join(lines), justify="left").pack(anchor="w")
            ttk.Button(f, text=tr("Cerrar"), command=w.destroy).pack(anchor="e", pady=(10, 0))
            return
        sh = max(420, min(680, root.winfo_screenheight() - 260))
        sw = int(sh * wrapped.W / wrapped.H)
        from PIL import Image
        thumbs = [ImageTk.PhotoImage(c.resize((sw, sh), Image.LANCZOS)) for c in cards]
        w._thumbs = thumbs
        pos = {"i": 0}
        lab = tk.Label(f, image=thumbs[0], bg=BG, bd=0)
        lab.pack()
        nav = ttk.Frame(f)
        nav.pack(fill="x", pady=(8, 0))
        dots = ttk.Label(nav, text="", foreground=DIM)

        def show(i):
            pos["i"] = i % len(cards)
            lab.config(image=thumbs[pos["i"]])
            dots.config(text="  ".join("●" if k == pos["i"] else "○" for k in range(len(cards))))
        ttk.Button(nav, text="◀", width=3, command=lambda: show(pos["i"] - 1)).pack(side="left")
        dots.pack(side="left", expand=True)
        ttk.Button(nav, text="▶", width=3, command=lambda: show(pos["i"] + 1)).pack(side="right")
        show(0)
        base = "Mezclon-resumen-%s" % summ["date"]

        def save(which):
            img = cards[pos["i"]] if which == "one" else wrapped.join_cards(cards)
            name = base + ("-%d" % (pos["i"] + 1) if which == "one" else "")
            path = filedialog.asksaveasfilename(parent=w, defaultextension=".png", initialfile=name + ".png",
                                                initialdir=last_dir["v"] if os.path.isdir(last_dir["v"]) else None,
                                                filetypes=[(tr("Imagen PNG"), "*.png")])
            if not path:
                return
            try:
                img.save(path, "PNG")
                dj.log(tr("Guardé el resumen en %s") % path)
            except Exception as ex:
                messagebox.showerror(tr("Resumen"), tr("No pude guardar la imagen: %s") % ex, parent=w)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(10, 0))
        ttk.Button(row, text=tr("Guardar esta tarjeta"), command=lambda: save("one")).pack(side="left")
        ttk.Button(row, text=tr("Guardar todas"), command=lambda: save("all")).pack(side="left", padx=6)
        ttk.Button(row, text=tr("Editar textos"), command=lambda: wr_texts(summ, lambda: (w.destroy(), show_cards(summ)))).pack(side="left")
        ttk.Button(row, text=tr("Cerrar"), command=w.destroy).pack(side="right")
        w.bind("<Left>", lambda e: show(pos["i"] - 1))
        w.bind("<Right>", lambda e: show(pos["i"] + 1))
        w.focus_set()

    dupwin = {"w": None}

    def _dup_info(e):
        """Resumen de una canción para decidir cuál sacar: origen, duración y tamaño."""
        bits = []
        if e.is_url and not e.path:
            bits.append("YouTube")
        else:
            bits.append(os.path.dirname(e.path or e.src) or "—")
            try:
                bits.append(human(os.path.getsize(e.path)))
            except Exception:
                pass
        if e.info is not None:
            bits.append(fmt(e.info.play_end - e.info.active_start))
        if e.guest:
            bits.append(tr("pedida por invitado"))
        return " · ".join(bits)

    def show_dups():
        """Ventana «Canciones repetidas»: por cada par elegís cuál quitar (o dejar las dos)."""
        pairs = dj.pending_dups()
        if dupwin["w"] is not None:
            try:
                dupwin["w"].lift()
            except Exception:
                pass
            return
        if not pairs:
            return
        for x in pairs:
            x["asked"] = True                      # «Decidir después» no vuelve a preguntar solo; queda el botón «Buscar duplicados»
        w = tk.Toplevel(root)
        dupwin["w"] = w
        w.title(tr("Canciones repetidas"))
        w.configure(bg=BG)
        w.transient(root)
        f = ttk.Frame(w, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=tr("Canciones repetidas"), font=fh1, foreground=ACC).pack(anchor="w")
        ttk.Label(f, text=tr("Estas canciones parecen ser la misma. Elegí cuál querés eliminar de la lista (el archivo no se borra de tu compu)."),
                  foreground=DIM, wraplength=640, justify="left").pack(anchor="w", pady=(2, 8))
        cv = tk.Canvas(f, bg=BG, highlightthickness=0, width=680, height=min(460, 190 * len(pairs) + 20))
        sb = ttk.Scrollbar(f, orient="vertical", command=cv.yview)
        inner = ttk.Frame(cv)
        inner.bind("<Configure>", lambda ev: cv.configure(scrollregion=cv.bbox("all")))
        cv.create_window((0, 0), window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        choices = []
        for x in pairs:
            a, b = x["a"], x["b"]
            box = ttk.Frame(inner, padding=(4, 6))
            box.pack(fill="x", anchor="w")
            ttk.Label(box, text=tr(x["why"]).capitalize(), foreground=ACC2).pack(anchor="w")
            v = tk.StringVar(value="both")
            choices.append((v, a, b))
            for val, e, lab in (("a", a, tr("Eliminar esta")), ("b", b, tr("Eliminar esta"))):
                row = ttk.Frame(box)
                row.pack(fill="x", anchor="w")
                ttk.Radiobutton(row, text=lab, variable=v, value=val).pack(side="left")
                col = ttk.Frame(row)
                col.pack(side="left", padx=6)
                ttk.Label(col, text=e.title[:80]).pack(anchor="w")
                ttk.Label(col, text=_dup_info(e), foreground=DIM).pack(anchor="w")
            ttk.Radiobutton(box, text=tr("Dejar las dos"), variable=v, value="both").pack(anchor="w")
            ttk.Separator(box).pack(fill="x", pady=(6, 0))
        row = ttk.Frame(w, padding=(14, 0, 14, 12))
        row.pack(fill="x")

        def close():
            dupwin["w"] = None
            w.destroy()

        def newest():
            for v, a, b in choices:
                v.set("b" if b.order > a.order else "a")

        def apply():
            victims = []
            for v, a, b in choices:
                if v.get() == "a":
                    victims.append(a)
                elif v.get() == "b":
                    victims.append(b)
            keep_n = len(choices) - len(victims)
            with dj._dup_lock:                                   # los pares ya vistos se descartan, también los que se dejaron las dos
                seen = {(id(a), id(b)) for _, a, b in choices}
                dj.dups = [x for x in dj.dups if (id(x["a"]), id(x["b"])) not in seen]
            if victims:
                dj.remove_entries(victims)
            dj.log(tr("Duplicadas: saqué %d de la lista") % len(victims) + (tr(" · dejé %d pares") % keep_n if keep_n else ""))
            close()
        ttk.Button(row, text=tr("Eliminar la última agregada en todas"), command=newest).pack(side="left")
        ttk.Button(row, text=tr("Aplicar"), style="Accent.TButton", command=apply).pack(side="right")
        ttk.Button(row, text=tr("Decidir después"), command=close).pack(side="right", padx=6)
        w.protocol("WM_DELETE_WINDOW", close)
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + 60, root.winfo_rooty() + 40))

    def find_dups():
        dj.find_duplicates()
        if dj.pending_dups():
            show_dups()
        else:
            messagebox.showinfo(tr("Buscar duplicados"), tr("No encontré canciones repetidas en la lista."))

    def show_numbers():
        s_ = dj.stats
        w = tk.Toplevel(root)
        w.title(tr("Mis números"))
        w.configure(bg=BG)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=20)
        f.pack()
        ttk.Label(f, text=tr("Tus números con Mezclón"), font=fh1, foreground=ACC).pack(anchor="w")
        ttk.Label(f, text=tr("desde el %s") % s_.get("since", ""), foreground=DIM).pack(anchor="w", pady=(0, 10))
        ttk.Label(f, text=fmt_minutes(s_["seconds"]), font=fh1).pack(anchor="w")
        ttk.Label(f, text=tr("de música sonando en total"), foreground=DIM).pack(anchor="w", pady=(0, 8))
        for txt in (tr("%d sesiones") % s_["sessions"], tr("%d temas mezclados") % s_["tracks"],
                    tr("%d pedidos de invitados que sonaron") % s_["requests"],
                    tr("Sesión más larga: %s") % fmt_minutes(s_["longest"])):
            ttk.Label(f, text=txt).pack(anchor="w")
        gs_ = sorted(s_["genres"].items(), key=lambda kv: -kv[1])[:3]
        if gs_:
            ttk.Label(f, text=tr("Lo que más pasaste"), font=fh2, foreground=ACC2).pack(anchor="w", pady=(10, 2))
            for k, v in gs_:
                ttk.Label(f, text=tr("%s · %s") % (genre_label(k), fmt_minutes(v))).pack(anchor="w")
        ttk.Label(f, text=tr("Se suma solo y se guarda entre sesiones y actualizaciones."), foreground=DIM).pack(anchor="w", pady=(10, 8))
        brow = ttk.Frame(f)
        brow.pack(fill="x")
        last = wrapped.load_last()
        if wrapped.has_summary(last):
            ttk.Button(brow, text=tr("Ver la última sesión"), command=lambda: (w.destroy(), show_wrapped(last))).pack(side="left")
        ttk.Button(brow, text=tr("Cerrar"), command=w.destroy).pack(side="right")

    # ---- portadas: se bajan en segundo plano, quedan guardadas en disco y se reutilizan en todas las pantallas
    covers, cov_want, cov_fail, cov_inbox = {}, set(), {}, queue.Queue()
    cov_hook = {"fn": lambda: None}

    def cover(vid, size=(96, 54)):
        return covers.get((vid,) + tuple(size))

    def want_covers(vids, size=(96, 54)):
        size = tuple(size)
        now_ = time.time()
        todo = [v for v in dict.fromkeys(vids) if v and (v,) + size not in covers and (v,) + size not in cov_want
                and now_ - cov_fail.get((v,) + size, 0) > 300][:60]
        if not todo:
            return
        cov_want.update((v,) + size for v in todo)

        def work():
            for v in todo:
                cov_inbox.put((v, size, thumb_png(v, size, timeout=2 if net.offline() else 8)))
        threading.Thread(target=work, daemon=True).start()

    def cov_pump():
        got = False
        try:
            while True:
                v, size, png = cov_inbox.get_nowait()
                cov_want.discard((v,) + size)
                if png:
                    try:
                        covers[(v,) + size] = tk.PhotoImage(data=png)
                        got = True
                    except tk.TclError:
                        cov_fail[(v,) + size] = time.time()
                else:
                    cov_fail[(v,) + size] = time.time()
        except queue.Empty:
            pass
        if got:
            cov_hook["fn"]()
        root.after(1500 if ecov.get() else 400, cov_pump)
    root.after(400, cov_pump)

    libpage = ttk.Frame(root)
    libnb = ttk.Notebook(libpage)                                       # Biblioteca: Listas · Canciones · YouTube, todo en un solo lugar
    libnb.pack(fill="both", expand=True)
    libapi = {"built": False, "nb": libnb, "search": None, "fill": None}

    def build_biblioteca():
        """Biblioteca permanente: todo lo que agregaste por link queda acá aunque cierres el programa."""
        w = libpage
        st.configure("Cov.Treeview", rowheight=58)
        nb = libnb
        tab1, tab2 = ttk.Frame(nb), ttk.Frame(nb)
        nb.add(tab1, text=tr("Canciones"))
        nb.add(tab2, text=tr("Buscar en YouTube"))
        bar = ttk.Frame(tab1, padding=8)
        bar.pack(fill="x")
        q = tk.StringVar()
        ttk.Label(bar, text=tr("Buscar:")).pack(side="left")
        ent = ttk.Entry(bar, textvariable=q, width=30)
        ent.pack(side="left", padx=6)
        info = ttk.Label(bar, text="", foreground=DESC)
        info.pack(side="right")
        fr = ttk.Frame(tab1, padding=(8, 0))
        fr.pack(fill="both", expand=True)
        cols = (("t", tr("Título"), 340), ("b", "BPM", 60), ("k", tr("Tono"), 55), ("s", tr("Estado"), 120), ("p", tr("Veces"), 55))
        tv = ttk.Treeview(fr, columns=[c[0] for c in cols], show="tree headings", selectmode="extended", style="Cov.Treeview")
        tv.heading("#0", text="")
        tv.column("#0", width=112, stretch=False)
        for k, txt, wd in cols:
            tv.heading(k, text=txt)
            tv.column(k, width=wd, anchor="w" if k == "t" else "center", stretch=(k == "t"))
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        empty = ttk.Label(tab1, text=tr("Todavía no hay nada acá. Cada link o playlist de YouTube que agregues queda guardado en esta biblioteca."),
                          foreground=DESC, wraplength=560, justify="center")

        def state(it):
            has = dj.bib.cached_path(it["id"]) is not None
            if it.get("pin"):
                return iconos.strip(tr("📌 Offline") if has else tr("📌 Bajando…"))
            return iconos.strip(tr("💾 En caché") if has else tr("☁ Solo link"))

        def fill(*_):
            sel = set(tv.selection())
            tv.delete(*tv.get_children())
            rows = dj.bib.listing(q.get())
            for it in rows:
                img = cover(it["id"])
                tv.insert("", "end", iid=it["id"], values=(it["title"], int(round(it["bpm"])) if it.get("bpm") else "–", it.get("key") or "–", state(it), it.get("plays", 0)),
                          **({"image": img} if img else {}))
            want_covers([it["id"] for it in rows[:60]])
            tv.selection_set([i for i in sel if tv.exists(i)])
            n = len(dj.bib.items)
            info.config(text=tr("%d temas · caché %s") % (n, human(dj.bib.cache_bytes())))
            if n == 0:
                empty.place(relx=0.5, rely=0.5, anchor="center")
            else:
                empty.place_forget()

        def chosen():
            return list(tv.selection())

        def to_queue():
            ids = chosen()
            if not ids:
                return messagebox.showinfo(tr("Biblioteca"), tr("Elegí uno o más temas."), parent=w)
            n = dj.bib_add(ids)
            dj.log(tr("Biblioteca: agregué %d temas a la lista") % n)

        def pin(on):
            ids = chosen()
            if not ids:
                return messagebox.showinfo(tr("Biblioteca"), tr("Elegí uno o más temas."), parent=w)
            dj.bib.set_pin(ids, on)
            if on:
                dj.prefetch_pinned()
            fill()

        def forget():
            ids = chosen()
            if ids and messagebox.askyesno(tr("Biblioteca"), tr("¿Sacar %d temas de la biblioteca? No se borra nada de tu compu.") % len(ids), parent=w):
                dj.bib.remove(ids)
                fill()
        bb = ttk.Frame(tab1, padding=8)
        bb.pack(fill="x")
        ttk.Button(bb, text=tr("Agregar a la lista"), style="Accent.TButton", command=to_queue).pack(side="left", padx=2)
        ibtn(bb, "pin", tr("📌 Guardar offline"), command=lambda: pin(True)).pack(side="left", padx=2)
        ttk.Button(bb, text=tr("Quitar offline"), command=lambda: pin(False)).pack(side="left", padx=2)
        ttk.Button(bb, text=tr("Sacar de la biblioteca"), command=forget).pack(side="left", padx=2)
        tv.bind("<Double-1>", lambda e: to_queue())
        q.trace_add("write", fill)

        # ---- pestaña «Buscar en YouTube»: resultados con portada, duración y canal
        sq = tk.StringVar()
        sbar = ttk.Frame(tab2, padding=8)
        sbar.pack(fill="x")
        ttk.Label(sbar, text=tr("Buscar en YouTube:")).pack(side="left")
        sent = ttk.Entry(sbar, textvariable=sq, width=34)
        sent.pack(side="left", padx=6)
        gob = ttk.Button(sbar, text=tr("Buscar"), style="Accent.TButton")
        gob.pack(side="left")
        smsg = ttk.Label(sbar, text="", foreground=DESC)
        smsg.pack(side="right")
        sfr = ttk.Frame(tab2, padding=(8, 0))
        sfr.pack(fill="both", expand=True)
        stv = ttk.Treeview(sfr, columns=("t", "c", "d", "s"), show="tree headings", style="Cov.Treeview", selectmode="extended")
        stv.heading("#0", text="")
        stv.column("#0", width=112, stretch=False)
        for k, txt, wd in (("t", tr("Título"), 260), ("c", tr("Canal"), 130), ("d", tr("Duración"), 70), ("s", tr("Estado"), 130)):
            stv.heading(k, text=txt)
            stv.column(k, width=wd, anchor="w" if k in "tc" else "center", stretch=(k == "t"))
        ssb = ttk.Scrollbar(sfr, orient="vertical", command=stv.yview)
        stv.configure(yscrollcommand=ssb.set)
        stv.pack(side="left", fill="both", expand=True)
        ssb.pack(side="right", fill="y")
        res_by_id, thumbs, tok, inbox = {}, {}, {"n": 0}, queue.Queue()
        w._thumbs = thumbs

        def where(vid):
            return tr("✓ En tu biblioteca") if vid in dj.bib.items else ""

        def pump():                                        # lo que hacen los hilos de fondo llega acá, ya en el hilo de la ventana
            try:
                while True:
                    inbox.get_nowait()()
            except queue.Empty:
                pass
            if w.winfo_exists():
                w.after(120, pump)

        def show(my, res):
            if my != tok["n"] or not w.winfo_exists():
                return
            gob.state(["!disabled"])
            if isinstance(res, Exception):
                smsg.config(text=tr("No pude buscar: %s") % str(res).replace("ERROR: ", "")[:70])
                return
            stv.delete(*stv.get_children())
            res_by_id.clear()
            for r in res:
                res_by_id[r["id"]] = r
                stv.insert("", "end", iid=r["id"], text="", values=(r["title"], r["channel"], fmt_dur(r["dur"]), where(r["id"])))
            smsg.config(text=(tr("%d resultados") % len(res)) if res else tr("Sin resultados"))
            threading.Thread(target=load_thumbs, args=(my, [r["id"] for r in res]), daemon=True).start()

        def load_thumbs(my, ids):
            for vid in ids:
                if my != tok["n"]:
                    return
                png = thumb_png(vid)
                if png:
                    inbox.put(lambda v=vid, p=png: put_thumb(my, v, p))

        def put_thumb(my, vid, png):
            if my == tok["n"] and stv.exists(vid):
                thumbs[vid] = tk.PhotoImage(data=png)
                stv.item(vid, image=thumbs[vid])

        def do_search(*_):
            text = sq.get().strip()
            if not text:
                return
            if net.offline():
                smsg.config(text=tr("Sin internet: no se puede buscar."))
                return
            tok["n"] += 1
            my = tok["n"]
            smsg.config(text=tr("Buscando…"))
            gob.state(["disabled"])

            def work():
                try:
                    r = bib_search(text)
                except Exception as ex:
                    r = ex
                inbox.put(lambda: show(my, r))
            threading.Thread(target=work, daemon=True).start()

        def picked():
            ids = list(stv.selection())
            if not ids:
                messagebox.showinfo(tr("Biblioteca"), tr("Elegí uno o más resultados."), parent=w)
            return ids

        def refresh_status():
            for vid in stv.get_children():
                stv.set(vid, "s", where(vid))
            fill()

        def s_to_queue():
            ids = picked()
            for vid in ids:
                dj.bib.upsert(vid, res_by_id[vid]["title"], dur=res_by_id[vid]["dur"] or None)
                dj.add_url(bib_url(vid), whole=False)
            if ids:
                dj.log(tr("Biblioteca: agregué %d temas a la lista") % len(ids))
                refresh_status()

        def s_to_lib():
            ids = picked()
            for vid in ids:
                dj.bib.upsert(vid, res_by_id[vid]["title"], dur=res_by_id[vid]["dur"] or None)
            if ids:
                smsg.config(text=tr("%d guardados en la biblioteca") % len(ids))
                refresh_status()
        sb2 = ttk.Frame(tab2, padding=8)
        sb2.pack(fill="x")
        ttk.Button(sb2, text=tr("Agregar a la lista"), style="Accent.TButton", command=s_to_queue).pack(side="left", padx=2)
        ttk.Button(sb2, text=tr("Solo a la biblioteca"), command=s_to_lib).pack(side="left", padx=2)
        gob.config(command=do_search)
        sent.bind("<Return>", do_search)
        stv.bind("<Double-1>", lambda e: s_to_queue())
        w.after(120, pump)

        def tick():
            if w.winfo_exists():
                fill()
                w.after(4000, tick)
        fill()
        w.after(4000, tick)
        nb.bind("<<NotebookTabChanged>>", lambda e: (sent if nb.index("current") == 2 else ent if nb.index("current") == 1 else nb).focus_set())

        def search_for(text):
            nb.select(2)
            sq.set(text)
            do_search()
        libapi.update(built=True, nb=nb, search=search_for, fill=fill, ent=ent, sent=sent)

    def show_about():
        """Pantalla «Acerca de»: quién lo hizo, versión y licencia."""
        if party["on"]:
            return
        w = tk.Toplevel(root)
        w.title(tr("Acerca de ") + APP_NAME)
        w.configure(bg=BG)
        w.resizable(False, False)
        w.transient(root)
        try:
            logo = tk.PhotoImage(data=ICON_PNG)
            w._logo = logo
            tk.Label(w, image=logo, bg=BG).pack(pady=(18, 4))
        except Exception:
            pass
        name = tk.Frame(w, bg=BG)
        name.pack()
        for t, c in (("Mezcl", TXT), (tr("ó"), ACC), ("n", ACC2)):
            tk.Label(name, text=t, fg=c, bg=BG, font=("TkDefaultFont", 22, "bold"), padx=0).pack(side="left")
        tk.Label(w, text=tr("El DJ que mezcla solo"), fg=DIM, bg=BG).pack()
        tk.Label(w, text=tr("Versión %s") % __version__, fg=TXT, bg=BG).pack(pady=(10, 0))
        tk.Label(w, text=tr("Creado por Nzzo"), fg=ACC, bg=BG, font=("TkDefaultFont", 12, "bold")).pack(pady=(8, 0))
        tk.Label(w, text=tr("© 2026 Nzzo · Licencia PolyForm Noncommercial 1.0.0\nUso no comercial."), fg=DIM, bg=BG,
                 justify="center").pack(pady=(6, 2))
        lic_ok = license_status()[0] == "ok"
        tk.Label(w, text=license_line(), fg=DIM if lic_ok else T("#ff8a8a"), bg=BG, wraplength=330,
                 justify="center").pack(pady=(0, 6))
        verl = tk.Label(w, text="", fg=DIM, bg=BG, wraplength=330, justify="center")
        verl.pack(pady=(0, 8))
        mv = tk.Frame(w, bg=BG, highlightthickness=1, highlightbackground=T("#2a2f3d"))
        mv.pack(padx=18, pady=(0, 10), fill="x")
        try:
            qr = tk.PhotoImage(data=QR_PNG)
            w._qr = qr
            tk.Label(mv, image=qr, bg=BG).pack(side="left", padx=10, pady=8)
        except Exception:
            pass
        mr = tk.Frame(mv, bg=BG)
        mr.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=8)
        tk.Label(mr, text=tr("Mezclón Móvil (prueba)"), fg=ACC, bg=BG, font=("TkDefaultFont", 11, "bold"), anchor="w").pack(anchor="w")
        tk.Label(mr, text=tr("Mezcla tu música en el celular, sin internet. Escaneá el QR o abrí el enlace desde el teléfono y agregalo a la pantalla de inicio."),
                 fg=DIM, bg=BG, wraplength=210, justify="left").pack(anchor="w", pady=(2, 6))
        mb = tk.Frame(mr, bg=BG)
        mb.pack(anchor="w")

        def copy_movil():
            root.clipboard_clear()
            root.clipboard_append(MOVIL_URL)
            copy_b.config(text=tr("¡Copiado!"))
            w.after(1600, lambda: copy_b.winfo_exists() and copy_b.config(text=tr("Copiar enlace")))

        def open_movil():
            import webbrowser
            webbrowser.open(MOVIL_URL)
        ttk.Button(mb, text=tr("Abrir"), command=open_movil).pack(side="left", padx=(0, 4))
        copy_b = ttk.Button(mb, text=tr("Copiar enlace"), command=copy_movil)
        copy_b.pack(side="left")
        bt = tk.Frame(w, bg=BG)
        bt.pack(pady=(0, 16))

        def verify():
            verl.config(text=tr("Verificando…"), fg=DIM)

            def work():
                st, txt = verify_copy()
                col = {"ok": ACC, "mal": T("#ff8a8a"), "na": DIM}[st]
                try:
                    root.after(0, lambda: verl.winfo_exists() and verl.config(text=txt, fg=col))
                except Exception:
                    pass
            threading.Thread(target=work, daemon=True).start()
        ttk.Button(bt, text=tr("Verificar esta copia"), command=verify).pack(side="left", padx=4)
        ttk.Button(bt, text=tr("Ver tutorial"), command=lambda: (w.destroy(), root.after(300, start_tour))).pack(side="left", padx=4)

        def open_site():
            import webbrowser
            webbrowser.open("https://github.com/" + GITHUB_REPO)
        ttk.Button(bt, text=tr("Página del proyecto"), command=open_site).pack(side="left", padx=4)

        def export_diag():
            path = filedialog.asksaveasfilename(parent=w, defaultextension=".zip", initialfile="Mezclon-diagnostico-%s.zip" % time.strftime("%Y%m%d-%H%M"),
                                                filetypes=[(tr("Archivo zip"), "*.zip")])
            if not path:
                return
            try:
                diag.export(path, dj)
                messagebox.showinfo(tr("Diagnóstico"), tr("Listo: guardé el diagnóstico en %s. No incluye cookies, carpetas personales ni el mensaje a invitados.") % path, parent=w)
            except Exception as ex:
                messagebox.showerror(tr("Diagnóstico"), tr("No pude guardar el diagnóstico: %s") % ex, parent=w)
        ttk.Button(bt, text=tr("Exportar diagnóstico"), command=export_diag).pack(side="left", padx=4)
        ttk.Button(bt, text=tr("Cerrar"), style="Accent.TButton", command=w.destroy).pack(side="left", padx=4)
        w.update_idletasks()
        w.geometry("+%d+%d" % (root.winfo_rootx() + (root.winfo_width() - w.winfo_width()) // 2,
                               root.winfo_rooty() + (root.winfo_height() - w.winfo_height()) // 3))
        w.bind("<Escape>", lambda e: w.destroy())
        try:
            w.grab_set()
        except Exception:
            pass

    def show_settings(v):
        goto("cfg" if v else nav["last"])


    # ---------- páginas del reproductor: Inicio y Listas
    homef = ttk.Frame(root)
    listsf = ttk.Frame(libnb)
    libnb.add(listsf, text=tr("Listas"))
    pages = {"now": mid, "cfg": setf, "guests": guestf, "home": homef, "bib": libpage, "search": libpage, "lists": libpage}

    def tile_color(name):
        h = sum((i + 1) * ord(c) for i, c in enumerate(name)) % 100 / 100.0
        return blend(blend(ACC, ACC2, h), BG, 0.55)

    LCOV = (64, 36)
    GCOV = (104, 58)
    ccache = {}

    def custom_cover(path, size):
        k = (path, size)
        if k not in ccache:
            try:
                from PIL import Image
                im = Image.open(path).convert("RGB").resize(size, Image.LANCZOS)
                b = io.BytesIO()
                im.save(b, "PNG")
                ccache[k] = tk.PhotoImage(data=b.getvalue())
            except Exception:
                ccache[k] = None
        return ccache[k]

    def list_cover(name, size):
        """Portada de una lista: la elegida (tema o imagen propia) o la del primer tema. Devuelve (imagen o None, id de tema a bajar)."""
        c = dj.listas.info(name).get("cover") or ""
        vids = dj.listas.get(name)
        if c and os.path.isfile(c):
            return custom_cover(c, size), None
        v = c if (c and c in vids) else (vids[0] if vids else None)
        return (cover(v, size) if v else None), v

    def cover_box(parent, name, size, vid_img=None, text="♫"):
        bg_ = tile_color(name)
        f = tk.Frame(parent, bg=bg_, width=size[0], height=size[1])
        f.pack_propagate(False)
        if vid_img is not None:
            tk.Label(f, image=vid_img, bg=bg_, borderwidth=0).pack(fill="both", expand=True)
        else:
            tk.Label(f, text=text, fg=T("#cfd6e4"), bg=bg_).pack(fill="both", expand=True)
        return f

    def side_menu_bind(widgets, cmd, menu):
        for w_ in widgets:
            w_.bind("<Button-1>", lambda e: cmd())
            w_.bind("<Button-3>", menu)

    def side_refresh():
        for c in sidelists.winfo_children():
            c.destroy()
        col = slib["col"]
        q = slib["q"].get().strip().lower()
        sortn = (["A–Z", tr("Más temas")] if slib["chip"] == "lists" else [tr("Reciente"), "A–Z", "BPM"])
        slib["sort"] %= len(sortn)
        libsort.config(text=sortn[slib["sort"]] + " ⇅")
        libview.config(image=ic("lista" if slib["view"] == "grid" else "cuadricula", DIM, 16))
        for k_, w_ in chipw.items():
            w_.config(bg=ACC if slib["chip"] == k_ else T("#232a3a"), fg=T("#06222a") if slib["chip"] == k_ else TXT)
        items = []                            # (clave, título, subtítulo, imagen, vid a bajar, comando, menú)
        if slib["chip"] == "lists":
            names = [n for n in dj.listas.names() if q in n.lower()]
            if slib["sort"] == 1:
                names.sort(key=lambda n: -len(dj.listas.get(n)))
            size = GCOV if slib["view"] == "grid" else LCOV
            for n in names:
                img, v = list_cover(n, size if not col else LCOV)
                pin = "▪ " if dj.listas.info(n).get("pin") else ""
                items.append((n, pin + n, tr("Lista · %d temas") % len(dj.listas.get(n)), img, v,
                              lambda n=n: open_list(n), lambda e, n=n: list_menu(n, e)))
        else:
            its = [i for i in dj.bib.items.values() if q in i["title"].lower()]
            if slib["sort"] == 0:
                its.sort(key=lambda i: -(i.get("last") or 0))
            elif slib["sort"] == 1:
                its.sort(key=lambda i: i["title"].lower())
            else:
                its.sort(key=lambda i: i.get("bpm") or 9999)
            for i in its[:80]:
                sub = ("%d BPM · %s" % (round(i["bpm"]), i.get("key") or "–")) if i.get("bpm") else tr("sin analizar")
                items.append((i["id"], i["title"], sub, cover(i["id"], LCOV), i["id"],
                              lambda v=i["id"]: (dj.bib_add([v]), dj.log(tr("Biblioteca: agregué %d temas a la lista") % 1)),
                              lambda e, v=i["id"]: song_menu(v, e)))
        want_covers([it[4] for it in items if it[4]], LCOV if (col or slib["view"] == "list" or slib["chip"] == "songs") else GCOV)
        if not items:
            tk.Label(sidelists, text=tr("Todavía no hay nada acá.") if not q else tr("Sin resultados."), fg=DIM, bg=PANEL, wraplength=200,
                     justify="left", padx=10, pady=10).pack(anchor="w")
        grid = slib["view"] == "grid" and slib["chip"] == "lists" and not col
        for n_, (key, ttl, sub, img, v, cmd, menu) in enumerate(items):
            if grid:
                f = tk.Frame(sidelists, bg=PANEL, cursor="hand2")
                f.grid(row=n_ // 2, column=n_ % 2, padx=4, pady=4, sticky="n")
                cb = cover_box(f, key, GCOV, img)
                cb.pack()
                a = tk.Label(f, text=ttl[:18], fg=TXT, bg=PANEL, anchor="w", font=("TkDefaultFont", 8, "bold"))
                a.pack(fill="x")
                ws = [f, cb, a] + list(cb.winfo_children())
            else:
                f = tk.Frame(sidelists, bg=PANEL, cursor="hand2")
                f.pack(fill="x", padx=2, pady=1)
                cb = cover_box(f, key, LCOV, img)
                cb.pack(side="left", padx=(6, 8), pady=3)
                ws = [f, cb] + list(cb.winfo_children())
                if not col:
                    tf_ = tk.Frame(f, bg=PANEL)
                    tf_.pack(side="left", fill="x", expand=True)
                    a = tk.Label(tf_, text=ttl[:30], fg=TXT, bg=PANEL, anchor="w", font=("TkDefaultFont", 9, "bold"))
                    a.pack(fill="x")
                    b = tk.Label(tf_, text=sub, fg=DIM, bg=PANEL, anchor="w", font=("TkDefaultFont", 8))
                    b.pack(fill="x")
                    ws += [tf_, a, b]
                    f.bind("<Enter>", lambda e, f=f, ws=ws: [w.config(bg=T("#1f2638")) for w in (f, ws[-3], ws[-2], ws[-1])])
                    f.bind("<Leave>", lambda e, f=f, ws=ws: [w.config(bg=PANEL) for w in (f, ws[-3], ws[-2], ws[-1])])
            side_menu_bind(ws, cmd, menu)

    def side_collapse():
        slib["col"] = not slib["col"]
        col = slib["col"]
        side.config(width=68 if col else 252)
        libcol.config(text="»" if col else "«")
        if col:
            libtitle.pack_forget()
            libchips.pack_forget()
            libtools.pack_forget()
        else:
            libtitle.pack(side="left", before=libcol)
            libchips.pack(fill="x", padx=12, pady=(8, 4), before=libwrap)
            libtools.pack(fill="x", padx=12, pady=(2, 4), before=libwrap)
        sidelogo.config(text="M" if col else "MEZCLÓN", padx=22 if col else 18)
        for k_, lb in navbtn.items():
            full = navfull.get(k_)
            if full:
                nav_paint(k_)
        side_refresh()

    def lib_chip(k_):
        slib["chip"], slib["sort"] = k_, 0
        side_refresh()
    for k_, w_ in chipw.items():
        w_.bind("<Button-1>", lambda e, k_=k_: lib_chip(k_))
    libcol.bind("<Button-1>", lambda e: side_collapse())
    libsort.bind("<Button-1>", lambda e: (slib.__setitem__("sort", slib["sort"] + 1), side_refresh()))
    libview.bind("<Button-1>", lambda e: (slib.__setitem__("view", "list" if slib["view"] == "grid" else "grid"), side_refresh()))
    slib["q"].trace_add("write", lambda *a: side_refresh())

    def goto(name):
        if name in ("bib", "search", "lists") and not libapi["built"]:
            build_biblioteca()
        if not hist["skip"] and hist["st"][hist["i"]] != name:
            hist["st"] = hist["st"][:hist["i"] + 1] + [name]
            hist["i"] = len(hist["st"]) - 1
        hist_paint()
        for f in set(pages.values()):
            f.pack_forget()
        nav["cur"] = name
        if name not in ("cfg", "guests"):
            nav["last"] = name
        view["settings"], view["guests"] = name == "cfg", name == "guests"
        if name == "cfg":
            refresh_cache()
        cfgbtn.config(text=tr("← Volver") if name == "cfg" else iconos.strip(tr("⚙ Configuración")))
        navfull["cfg"] = iconos.strip(tr("← Volver") if name == "cfg" else tr("⚙ Configuración"))
        navico["cfg"] = "atras" if name == "cfg" else "config"
        pages[name].pack(fill="both", expand=True, padx=10, pady=4)
        if name in ("bib", "search", "lists"):
            libapi["nb"].select({"lists": 0, "bib": 1, "search": 2}[name])
            libapi["fill"]()
        elif name == "home":
            refresh_home()
        if name == "lists":
            refresh_lists()
        for k in navbtn:
            nav_paint(k)

    # --- Inicio
    ttk.Label(homef, text="", font=fh1).pack(anchor="w", pady=(6, 6))
    greet = homef.winfo_children()[0]
    hsrow = ttk.Frame(homef)
    hsrow.pack(fill="x")
    hq = tk.StringVar()
    hent = ttk.Entry(hsrow, textvariable=hq, width=48)
    hent.pack(side="left")

    def home_search(ev=None):
        t = hq.get().strip()
        if not t:
            return
        hq.set("")
        goto("search")
        libapi["search"](t)
    hent.bind("<Return>", home_search)
    ttk.Button(hsrow, text=tr("Buscar"), style="Accent.TButton", command=home_search).pack(side="left", padx=6)
    ttk.Label(hsrow, text=tr("Tema o link de YouTube"), foreground=DESC).pack(side="left", padx=6)
    hbody = ttk.Frame(homef)
    hbody.pack(fill="both", expand=True, pady=(6, 0))

    TILE = (150, 84)

    def tile(parent, title, sub, cmd, vid=None, play=None, menu=None, cvimg=None):
        bg = tile_color(title)
        f = tk.Frame(parent, bg=bg, width=150, height=84 + 62, cursor="hand2")
        f.pack_propagate(False)
        f.pack(side="left", padx=(0, 10))
        img = cvimg if cvimg is not None else (cover(vid, TILE) if vid else None)
        im = tk.Label(f, image=img, bg=bg, width=150, height=84) if img else tk.Label(f, text="♫", fg=T("#cfd6e4"), bg=bg, width=14, height=4)
        im.pack()
        a = tk.Label(f, text=title, fg=TXT, bg=bg, anchor="w", justify="left", wraplength=136, font=("TkDefaultFont", 9, "bold"))
        a.pack(fill="x", padx=8, pady=(4, 0))
        b = tk.Label(f, text=sub, fg=T("#cfd6e4"), bg=bg, anchor="w", font=("TkDefaultFont", 8))
        b.pack(fill="x", padx=8)
        for x in (f, im, a, b):
            x.bind("<Button-1>", lambda e: cmd())
            if menu:
                x.bind("<Button-3>", menu)
        if play:                                   # ▶ al pasar el mouse, como en Spotify
            pb_ = tk.Label(f, image=ic("play", ACCFG, 14), bg=ACC, width=ICPX + 16, pady=4, cursor="hand2")
            pb_.bind("<Button-1>", lambda e: (play(), "break")[-1])
            f.bind("<Enter>", lambda e: pb_.place(x=106, y=44))
            f.bind("<Leave>", lambda e: pb_.place_forget() if not (f.winfo_containing(e.x_root, e.y_root) in (pb_, f, im, a, b)) else None)

    def refresh_home():
        h = time.localtime().tm_hour
        greet.config(text=tr("Buenos días") if 5 <= h < 13 else tr("Buenas tardes") if 13 <= h < 20 else tr("Buenas noches"))
        for c in hbody.winfo_children():
            c.destroy()
        ttk.Label(hbody, text=tr("Tus listas"), font=fh2, foreground=ACC).pack(anchor="w", pady=(6, 4))
        row = ttk.Frame(hbody)
        row.pack(fill="x")
        names = dj.listas.names()
        if not names:
            ttk.Label(row, text=tr("Todavía no tenés listas. En Biblioteca > Listas podés guardar lo que hay en la cola de Sonando."), foreground=DESC).pack(anchor="w")
        want_covers([list_cover(n, TILE)[1] for n in names[:5] if list_cover(n, TILE)[1]], TILE)
        for n in names[:5]:
            img_, v0 = list_cover(n, TILE)
            tile(row, ("▪ " if dj.listas.info(n).get("pin") else "") + n, tr("%d temas") % len(dj.listas.get(n)), lambda n=n: open_list(n), v0,
                 play=lambda n=n: play_list(n), menu=lambda e, n=n: list_menu(n, e), cvimg=img_)
        ttk.Label(hbody, text=tr("Escuchado hace poco"), font=fh2, foreground=ACC).pack(anchor="w", pady=(14, 4))
        row = ttk.Frame(hbody)
        row.pack(fill="x")
        recent = sorted((i for i in dj.bib.items.values() if i.get("last")), key=lambda i: -i["last"])[:5]
        if not recent:
            ttk.Label(row, text=tr("Cuando escuches algo, aparece acá. Tocá un tema para sumarlo a la lista."), foreground=DESC).pack(anchor="w")
        want_covers([it["id"] for it in recent], TILE)
        for it in recent:
            tile(row, it["title"][:40], tr("tocá para sumar"), lambda v=it["id"]: (dj.bib_add([v]), dj.log(tr("Biblioteca: agregué %d temas a la lista") % 1)), it["id"],
                 play=lambda v=it["id"]: (dj.bib_add([v]), None if dj.playing else dj.play()), menu=lambda e, v=it["id"]: song_menu(v, e))
        ttk.Label(hbody, text=tr("Mejor para mezclar ahora"), font=fh2, foreground=ACC).pack(anchor="w", pady=(14, 2))
        cur = dj.now.info if (dj.now is not None and dj.now.info is not None) else None
        if cur is None:
            ttk.Label(hbody, text=tr("Cuando suene un tema, acá te sugiero cuáles de tu biblioteca mezclan mejor con él."), foreground=DESC).pack(anchor="w")
        else:
            inq = set(dj.queue_vids())
            sc = []
            for it in dj.bib.items.values():
                if not it.get("bpm") or it["id"] in inq:
                    continue
                r = min(abs(it["bpm"] * m - cur.bpm) / cur.bpm for m in (1.0, 2.0, 0.5))
                sc.append((r + 0.3 * key_cost(getattr(cur, "key", None), it.get("key"), getattr(cur, "key_conf", 1.0), 1.0), it))
            sc.sort(key=lambda x: x[0])
            if not sc:
                ttk.Label(hbody, text=tr("Todavía no hay temas analizados en tu biblioteca para sugerir."), foreground=DESC).pack(anchor="w")
            for _c, it in sc[:4]:
                r_ = ttk.Frame(hbody)
                r_.pack(fill="x", pady=1)
                ttk.Button(r_, text=tr("Agregar"), command=lambda v=it["id"]: (dj.bib_add([v]), refresh_home())).pack(side="right")
                ttk.Label(r_, text="%s   ·   %d BPM · %s" % (it["title"][:70], round(it["bpm"]), it.get("key") or "–")).pack(side="left")

    def on_new_cover():
        side_refresh()
        c = nav["cur"]
        if c == "home":
            refresh_home()
        elif c in ("bib", "search"):
            libapi["fill"]()
        elif c == "lists":
            keep = ltv.selection()
            show_list()
            ltv.selection_set([i for i in keep if ltv.exists(i)])
    cov_hook["fn"] = on_new_cover

    def home_tick():
        if nav["cur"] == "home":
            refresh_home()
        root.after(20000 if ecov.get() else 8000, home_tick)
    root.after(8000, home_tick)

    # --- Listas propias
    lsel = {"name": None}
    ttk.Label(listsf, text=tr("Se guardan los temas de YouTube; los archivos sueltos de tu compu no."), foreground=DESC).pack(anchor="w", pady=(6, 0))
    lhead = tk.Frame(listsf, bg=BG)
    lhead.pack(fill="x", pady=(8, 0))
    lhead_c = tk.Frame(lhead, bg=BG, width=120, height=68)
    lhead_c.pack(side="left", padx=(0, 14))
    lht = tk.Frame(lhead, bg=BG)
    lht.pack(side="left", fill="x", expand=True)
    lhead_t = tk.Label(lht, text="", fg=TXT, bg=BG, font=fh1, anchor="w")
    lhead_t.pack(fill="x")
    lhead_d = tk.Label(lht, text="", fg=DESC, bg=BG, anchor="w", justify="left", wraplength=640)
    lhead_d.pack(fill="x")
    lbody = ttk.Frame(listsf)
    lbody.pack(fill="both", expand=True, pady=6)
    lbody.columnconfigure(1, weight=1)
    lbody.rowconfigure(0, weight=1)
    lnames = tk.Listbox(lbody, width=26, exportselection=False, bg=PANEL, fg=TXT, selectbackground=T("#15485c"), selectforeground=TXT,
                        highlightthickness=0, borderwidth=0, activestyle="none")
    lnames.grid(row=0, column=0, sticky="nsw", padx=(0, 10))
    lkeys = []
    st.configure("Cov.Treeview", rowheight=58)
    ltv = ttk.Treeview(lbody, columns=("t", "b", "k"), show="tree headings", selectmode="extended", style="Cov.Treeview")
    ltv.heading("#0", text="")
    ltv.column("#0", width=112, stretch=False)
    for k, txt, wd in (("t", tr("Título"), 420), ("b", "BPM", 60), ("k", tr("Tono"), 55)):
        ltv.heading(k, text=txt)
        ltv.column(k, width=wd, anchor="w" if k == "t" else "center", stretch=(k == "t"))
    ltv.grid(row=0, column=1, sticky="nsew")
    lbtn = ttk.Frame(listsf)
    lbtn.pack(fill="x")

    def refresh_lists(select=None):
        names = dj.listas.names()
        lkeys[:] = names
        lnames.delete(0, "end")
        for n in names:
            lnames.insert("end", ("▪ " if dj.listas.info(n).get("pin") else "") + n)
        pick = select or lsel["name"] or (names[0] if names else None)
        if pick in names:
            lnames.selection_set(names.index(pick))
        else:
            pick = None
        lsel["name"] = pick
        show_list()
        side_refresh()

    def show_list(ev=None):
        sel = lnames.curselection()
        if sel and sel[0] < len(lkeys):
            lsel["name"] = lkeys[sel[0]]
        n_ = lsel["name"]
        inf = dj.listas.info(n_) if n_ else {}
        lhead_t.config(text=n_ or tr("Elegí una lista"))
        lhead_d.config(text=(inf.get("desc") or "") if n_ else "")
        for c_ in lhead_c.winfo_children():
            c_.destroy()
        if n_:
            img_, v_ = list_cover(n_, (120, 68))
            cover_box(lhead_c, n_, (120, 68), img_).pack()
            want_covers([v_] if v_ else [], (120, 68))
        ltv.delete(*ltv.get_children())
        for v in dj.listas.get(lsel["name"]) if lsel["name"] else []:
            it = dj.bib.items.get(v) or {"title": v}
            img = cover(v)
            ltv.insert("", "end", iid=v, values=(it["title"], int(round(it["bpm"])) if it.get("bpm") else "–", it.get("key") or "–"),
                       **({"image": img} if img else {}))
        want_covers(dj.listas.get(lsel["name"]) if lsel["name"] else [])

    def open_list(name):
        goto("lists")
        refresh_lists(name)

    def save_current():
        vids = dj.queue_vids()
        if not vids:
            return messagebox.showinfo(tr("Listas"), tr("La lista de Sonando no tiene temas de YouTube para guardar."), parent=root)
        name = simpledialog.askstring(tr("Listas"), tr("Nombre de la lista:"), initialvalue=lsel["name"] or "", parent=root)
        if name and dj.listas.put(name, vids):
            refresh_lists(" ".join(name.split())[:60])

    def load_list():
        vids = dj.listas.get(lsel["name"]) if lsel["name"] else []
        if not vids:
            return messagebox.showinfo(tr("Listas"), tr("Elegí una lista con temas."), parent=root)
        n = dj.bib_add(vids)
        dj.log(tr("Biblioteca: agregué %d temas a la lista") % n)

    def drop_tracks():
        ids = list(ltv.selection())
        if ids and lsel["name"]:
            dj.listas.drop_track(lsel["name"], ids)
            show_list()

    def del_list():
        if lsel["name"] and messagebox.askyesno(tr("Listas"), tr("¿Borrar la lista «%s»? Los temas siguen en tu biblioteca.") % lsel["name"], parent=root):
            dj.listas.delete(lsel["name"])
            lsel["name"] = None
            refresh_lists()
    lnames.bind("<<ListboxSelect>>", show_list)
    ibtn(lbtn, "guardar", tr("💾 Guardar la lista actual como…"), style="Accent.TButton", command=save_current).pack(side="left", padx=2)
    ttk.Button(lbtn, text=tr("Cargar a la lista"), command=load_list).pack(side="left", padx=2)
    ttk.Button(lbtn, text=tr("Sacar tema"), command=drop_tracks).pack(side="left", padx=2)
    ttk.Button(lbtn, text=tr("Borrar lista"), command=del_list).pack(side="left", padx=2)
    ibtn(lbtn, "lapiz", tr("✎ Editar detalles"), command=lambda: edit_list(lsel["name"])).pack(side="left", padx=(12, 2))
    ibtn(lbtn, "pin", tr("📌 Fijar / soltar"), command=lambda: toggle_pin(lsel["name"])).pack(side="left", padx=2)

    def new_list():
        name = simpledialog.askstring(tr("Listas"), tr("Nombre de la lista:"), parent=root)
        n_ = dj.listas.put(name, []) if name else None
        if n_:
            open_list(n_)
    libnew.bind("<Button-1>", lambda e: new_list())

    def play_list(name):
        vids = dj.listas.get(name) if name else []
        if not vids:
            return messagebox.showinfo(tr("Listas"), tr("Elegí una lista con temas."), parent=root)
        n = dj.bib_add(vids)
        dj.log(tr("Biblioteca: agregué %d temas a la lista") % n)
        if not dj.playing:
            dj.play()

    def toggle_pin(name):
        if name:
            dj.listas.set_meta(name, pin=not dj.listas.info(name).get("pin"))
            refresh_lists(name)
            if nav["cur"] == "home":
                refresh_home()

    def share_list(name):
        """Copia al portapapeles un código con la lista para pegarlo en el Mezclón de un amigo."""
        vids = dj.listas.get(name)
        if not vids:
            return messagebox.showinfo(tr("Listas"), tr("Elegí una lista con temas."), parent=root)
        temas = [(v, (dj.bib.items.get(v) or {}).get("title") or v) for v in vids]
        cov = dj.listas.info(name).get("cover") or ""
        code = compartir.codificar(name, dj.listas.info(name).get("desc") or "", temas, cov if os.path.isfile(cov) else "")
        root.clipboard_clear()
        root.clipboard_append(code)
        messagebox.showinfo(tr("Compartir lista"),
                            tr("Copié el código de «%s» (%d temas). Mandalo por WhatsApp, y tu amigo lo pega en Mezclón: ＋ Agregar música > Lista compartida.") % (name, len(temas)),
                            parent=root)

    def import_shared(prefill=""):
        """Ventana para pegar un código de lista compartida y agregarla a Biblioteca > Listas."""
        w = tk.Toplevel(root)
        w.title(tr("Lista compartida"))
        w.transient(root)
        w.configure(bg=BG)
        w.geometry("520x380+%d+%d" % (root.winfo_rootx() + 80, root.winfo_rooty() + 80))
        ttk.Label(w, text=tr("Pegá acá el código que te pasó tu amigo:")).pack(anchor="w", padx=14, pady=(12, 4))
        box = tk.Text(w, height=6, wrap="char", bg=PANEL, fg=TXT, insertbackground=TXT, relief="flat")
        box.pack(fill="x", padx=14)
        info = ttk.Label(w, text="", wraplength=490, justify="left")
        info.pack(anchor="w", padx=14, pady=8)
        st_ = {"d": None}
        bt = ttk.Frame(w)
        bt.pack(side="bottom", fill="x", padx=14, pady=12)
        okb = ttk.Button(bt, text=tr("Importar lista"), state="disabled")
        okb.pack(side="left")
        ttk.Button(bt, text=tr("Cancelar"), command=w.destroy).pack(side="right")

        def check(*_):
            txt = box.get("1.0", "end").strip()
            st_["d"] = None
            okb.config(state="disabled")
            if not txt:
                return info.config(text="")
            try:
                d = compartir.decodificar(txt)
            except ValueError as ex:
                return info.config(text=str(ex), foreground=ACC2)
            st_["d"] = d
            info.config(text=tr("«%s»: %d temas. Se bajan y se analizan en tu compu cuando los toques.") % (d["nombre"], len(d["temas"])), foreground=TXT)
            okb.config(state="normal")

        def do_import():
            import hashlib
            d = st_["d"]
            if not d:
                return
            name_, i_ = d["nombre"], 2
            while name_ in dj.listas.items:
                name_, i_ = "%s (%d)" % (d["nombre"], i_), i_ + 1
            for v, t in d["temas"]:
                dj.bib.upsert(v, t)
            n_ = dj.listas.put(name_, [v for v, _ in d["temas"]])
            cov_ = ""
            if d["portada"]:
                folder = os.path.join(DATA_DIR, "portadas")
                os.makedirs(folder, exist_ok=True)
                cov_ = os.path.join(folder, "lista_%s.jpg" % hashlib.md5(name_.encode("utf-8")).hexdigest()[:10])
                with open(cov_, "wb") as f:
                    f.write(d["portada"])
            dj.listas.set_meta(n_, desc=d["desc"], cover=cov_)
            dj.log(tr("Lista compartida «%s» importada (%d temas)") % (n_, len(d["temas"])))
            w.destroy()
            refresh_lists(n_)
            goto("lists")
        okb.config(command=do_import)
        box.bind("<<Paste>>", lambda e: w.after(50, check))
        box.bind("<KeyRelease>", check)
        if prefill:
            box.insert("1.0", prefill)
            check()
        box.focus_set()

    def dup_list(name):
        n_ = dj.listas.duplicate(name)
        if n_:
            refresh_lists(n_)

    def del_named(name):
        if name and messagebox.askyesno(tr("Listas"), tr("¿Borrar la lista «%s»? Los temas siguen en tu biblioteca.") % name, parent=root):
            dj.listas.delete(name)
            if lsel["name"] == name:
                lsel["name"] = None
            refresh_lists()
            if nav["cur"] == "home":
                refresh_home()

    def edit_list(name):
        """Personalizar una lista: nombre, descripción y portada (de un tema o una imagen propia)."""
        if not name or name not in dj.listas.items:
            return messagebox.showinfo(tr("Listas"), tr("Elegí una lista con temas."), parent=root)
        inf = dj.listas.info(name)
        vids = dj.listas.get(name)
        w = tk.Toplevel(root)
        w.title(tr("Editar detalles"))
        w.configure(bg=BG)
        w.transient(root)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=16)
        f.pack()
        ttk.Label(f, text=tr("Nombre")).grid(row=0, column=0, sticky="w")
        nv = tk.StringVar(value=name)
        ttk.Entry(f, textvariable=nv, width=44).grid(row=1, column=0, columnspan=2, sticky="we", pady=(0, 8))
        ttk.Label(f, text=tr("Descripción")).grid(row=2, column=0, sticky="w")
        dv = tk.StringVar(value=inf.get("desc") or "")
        ttk.Entry(f, textvariable=dv, width=44).grid(row=3, column=0, columnspan=2, sticky="we", pady=(0, 8))
        ttk.Label(f, text=tr("Portada")).grid(row=4, column=0, sticky="w")
        cur = {"c": inf.get("cover") or ""}
        titles = [(dj.bib.items.get(v) or {"title": v})["title"][:50] for v in vids]
        pv = tk.StringVar(value="")
        if cur["c"] in vids:
            pv.set(titles[vids.index(cur["c"])])
        pcb = ttk.Combobox(f, values=[tr("Automática (primer tema)")] + titles, textvariable=pv, state="readonly", width=40)
        pcb.grid(row=5, column=0, columnspan=2, sticky="we")
        if not pv.get():
            pv.set(tr("Automática (primer tema)"))
        csay = ttk.Label(f, text=(tr("Imagen propia elegida") if os.path.isfile(cur["c"]) else ""), foreground=DESC)
        csay.grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))

        def pick_img():
            path = filedialog.askopenfilename(parent=w, filetypes=[(tr("Imágenes"), "*.png *.jpg *.jpeg *.gif *.bmp *.webp")])
            if not path:
                return
            try:
                from PIL import Image
                import hashlib
                im = Image.open(path).convert("RGB")
                im.thumbnail((400, 400))
                folder = os.path.join(DATA_DIR, "portadas")
                os.makedirs(folder, exist_ok=True)
                dest = os.path.join(folder, hashlib.sha1((name + path).encode("utf8", "ignore")).hexdigest()[:12] + ".png")
                im.save(dest, "PNG")
            except Exception:
                return messagebox.showerror(tr("Listas"), tr("No pude abrir esa imagen."), parent=w)
            cur["c"] = dest
            csay.config(text=tr("Imagen propia elegida"))
            pv.set(tr("Automática (primer tema)"))
        ttk.Button(f, text=tr("Elegir imagen…"), command=pick_img).grid(row=7, column=0, sticky="w", pady=(8, 0))

        def on_pick(ev=None):
            i_ = pcb.current()
            cur["c"] = vids[i_ - 1] if i_ > 0 else ""
            csay.config(text="")
        pcb.bind("<<ComboboxSelected>>", on_pick)

        def ok():
            new = dj.listas.rename(name, nv.get()) if nv.get().strip() else name
            if new is None:
                return messagebox.showinfo(tr("Listas"), tr("Ya hay una lista con ese nombre."), parent=w)
            dj.listas.set_meta(new, desc=dv.get().strip(), cover=cur["c"])
            w.destroy()
            if lsel["name"] == name:
                lsel["name"] = new
            refresh_lists(new)
            if nav["cur"] == "home":
                refresh_home()
        b = ttk.Frame(f)
        b.grid(row=8, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(b, text=tr("Guardar"), style="Accent.TButton", command=ok).pack(side="right")
        ttk.Button(b, text=tr("Cancelar"), command=w.destroy).pack(side="right", padx=6)
        w.bind("<Return>", lambda e: ok())
        w.bind("<Escape>", lambda e: w.destroy())
        w.grab_set()

    def theme_menu():
        return tk.Menu(root, tearoff=0, bg=PANEL, fg=TXT, activebackground=T("#15485c"), activeforeground=TXT, borderwidth=0)

    def list_menu(name, ev):
        m = theme_menu()
        pin = dj.listas.info(name).get("pin")
        m.add_command(**mi("play", tr("▶ Reproducir (sumar a Sonando)")), command=lambda: play_list(name))
        m.add_command(label=tr("Abrir"), command=lambda: open_list(name))
        m.add_separator()
        m.add_command(**mi("lapiz", tr("✎ Editar detalles")), command=lambda: edit_list(name))
        m.add_command(**mi("pin", tr("📌 Soltar de arriba") if pin else tr("📌 Fijar arriba")), command=lambda: toggle_pin(name))
        m.add_command(label=tr("Duplicar"), command=lambda: dup_list(name))
        m.add_command(label=tr("Compartir (copiar código)"), command=lambda: share_list(name))
        m.add_separator()
        m.add_command(label=tr("Eliminar"), command=lambda: del_named(name))
        m.tk_popup(ev.x_root, ev.y_root)
        m.grab_release()

    def song_menu(vid, ev):
        m = theme_menu()
        m.add_command(label=tr("Agregar a la lista de Sonando"), command=lambda: (dj.bib_add([vid]), dj.log(tr("Biblioteca: agregué %d temas a la lista") % 1)))
        names_ = dj.listas.names()
        if names_:
            sub = tk.Menu(m, tearoff=0, bg=PANEL, fg=TXT, activebackground=T("#15485c"), activeforeground=TXT, borderwidth=0)
            for n_ in names_:
                sub.add_command(label=n_, command=lambda n_=n_: (dj.listas.put(n_, dj.listas.get(n_) + [vid]), side_refresh()))
            m.add_cascade(label=tr("Agregar a una lista guardada"), menu=sub)
        m.tk_popup(ev.x_root, ev.y_root)
        m.grab_release()

    def lnames_menu(ev):
        i_ = lnames.nearest(ev.y)
        if 0 <= i_ < len(lkeys):
            lnames.selection_clear(0, "end")
            lnames.selection_set(i_)
            show_list()
            list_menu(lkeys[i_], ev)
    lnames.bind("<Button-3>", lnames_menu)
    side_refresh()

    # ---------- dibujo de la mesa
    vu = [[0.0, 0.0], [0.0, 0.0]]     # nivel suavizado [izquierda, derecha] de cada deck

    def knob(cx, cy, r, gain, color, label):
        gx.create_oval(cx - r, cy - r, cx + r, cy + r, fill=M["knob"], outline=M["slot"], width=2)
        val = min(1.0, max(0.0, 0.5 * gain))
        a = math.radians(225 - 270 * val)
        gx.create_line(cx, cy, cx + (r - 3) * math.cos(a), cy - (r - 3) * math.sin(a),
                       fill=color, width=3, capstyle="round")
        gx.ctext("k%d_%d" % (cx, cy), cx, cy + r + 8, text=label, fill=M["dim"], font=("TkDefaultFont", 7))

    def draw_deck_static(side, x0):
        """Lo que no cambia de un cuadro al otro (se dibuja una sola vez por tamaño de ventana)."""
        col = M["side"][side]
        m = side == 1

        def X(v):
            return x0 + (350 - v if m else v)
        an = "e" if m else "w"
        gx.create_rectangle(x0, 8, x0 + 350, 292, fill=M["panel"], outline=blend(col, M["edge"], 0.7), width=1)
        for k in range(10):                # degradé sutil del color del deck en la parte de arriba
            gx.create_rectangle(x0 + 1, 10 + k * 6, x0 + 349, 16 + k * 6, fill=blend(col, M["panel"], 0.86 + 0.14 * k / 10), outline="")
        gx.create_rectangle(x0, 8, x0 + 350, 10, fill=col, outline="")
        gx.create_text(X(12), 22, text=tr("DECK %d") % (side + 1), fill=col, anchor=an,
                       font=("TkDefaultFont", 9, "bold"))
        cx, cy, R = X(120), 156, 92
        gx.create_oval(cx - R, cy - R, cx + R, cy + R, fill="#0a0b0f", outline="#2a2f3d", width=2)
        for rr in (80, 68, 56, 44):
            gx.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline="#171a22")

    def draw_deck(side, x0, deck, role, level, eng):
        col = M["side"][side]
        m = side == 1                      # el deck 2 es el espejo del 1: disco a la derecha, datos a la izquierda

        def X(v):
            return x0 + (350 - v if m else v)
        an = "e" if m else "w"
        cx, cy, R = X(120), 156, 92
        if deck is None:
            gx.create_oval(cx - 30, cy - 30, cx + 30, cy + 30, fill=M["off"], outline="")
            gx.ctext("e%d" % side, cx, cy, text=tr("vacío"), fill=M["dim"])
            vu[side] = [v * 0.8 for v in vu[side]]
            return
        playing = not (role == "nxt" and (eng.trans is None or eng.trans.tf < 0))
        ang = (deck.pos / SR * 200.0) if playing else 0.0
        for k in (0, 180):
            a = math.radians(-ang + k)
            gx.create_line(cx + 34 * math.cos(a), cy + 34 * math.sin(a),
                           cx + (R - 6) * math.cos(a), cy + (R - 6) * math.sin(a),
                           fill="#cfd3df" if k == 0 else "#4a5062", width=3)
        gx.create_oval(cx - 30, cy - 30, cx + 30, cy + 30, fill=col, outline="")
        gx.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill="#101218", outline="")
        i = deck.t.info
        title = deck.t.entry.title
        gx.ctext("t%d" % side, X(12), 40, text=(title[:44] + tr("…")) if len(title) > 45 else title, fill=M["txt"],
                 anchor=an, font=("TkDefaultFont", 10, "bold"))
        bpm = i.bpm * max(deck.rate, 0.0)
        tx = X(250)
        gx.ctext("b%d" % side, tx, 86, text="%.1f" % bpm, fill=col, font=("TkDefaultFont", 26, "bold"))
        gx.ctext("bl%d" % side, tx, 112, text=tr("BPM"), fill=M["dim"], font=("TkDefaultFont", 8))
        pitch = (deck.rate - 1) * 100
        gx.ctext("p%d" % side, tx, 132, text="%+.1f %%" % pitch, fill=M["txt"], font=("TkDefaultFont", 10))
        gx.ctext("c%d" % side, tx, 154, text="%s / %s" % (fmt(deck.pos / SR), fmt(i.dur)), fill=M["dim"])
        sync_on = bool(eng.tele.get("sync")) and eng.trans is not None
        cue_on = role == "nxt" and eng.trans is None
        for j, (lab, on) in enumerate((("SYNC", sync_on), ("CUE", cue_on))):
            y = 182 + j * 30
            gx.create_rectangle(tx - 32, y, tx + 32, y + 22, fill=col if on else M["off"], outline="")
            gx.ctext("s%d_%d" % (side, j), tx, y + 11, text=lab, fill=M["on_txt"] if on else M["dim"], font=("TkDefaultFont", 9, "bold"))
        # VU estéreo: una barra por canal (L y R), mismo estilo de segmentos
        for ch in (0, 1):
            vu[side][ch] = max(level[ch], vu[side][ch] * 0.82)
            lit = int(min(1.0, vu[side][ch] * 1.3) * 14)
            bx = x0 + (16 if m else 300) + ch * 20
            for sg in range(14):
                y = 262 - sg * 14
                c = col if sg < 9 else ("#ffd23b" if sg < 12 else "#ff4d4d")
                gx.create_rectangle(bx, y, bx + 14, y + 10, fill=c if sg < lit else M["off"], outline="")
            gx.ctext("v%d_%d" % (side, ch), bx + 7, 283, text="LR"[ch], fill=M["dim"], font=("TkDefaultFont", 7))

    def draw_table():
        eng = dj.engine
        ssig = (cv.winfo_width(), cv.winfo_height(), cur_theme_key())
        if tbl["ssig"] != ssig:                       # capa fija: panel, degradé, disco y mezclador (una vez por tamaño)
            cv.delete("all")
            gx.reset_texts()
            gx.fit(cv.winfo_width(), cv.winfo_height())
            gx.tag = "st"
            for side_, x_ in ((0, 12), (1, 538)):
                draw_deck_static(side_, x_)
            gx.create_rectangle(374, 8, 526, 292, fill=M["mixer"], outline=M["edge"])
            gx.create_text(450, 282, text=tr("CROSSFADER"), fill=M["dim"], font=("TkDefaultFont", 7))
            gx.create_line(396, 258, 504, 258, fill=M["slot"], width=6, capstyle="round")
            gx.tag = None
            tbl["ssig"] = ssig
        cv.delete("dyn")
        gx.tag = "dyn"
        gx.begin()
        decks = {}
        if eng.cur is not None:
            decks[eng.cur.side] = (eng.cur, "cur")
        if eng.nxt is not None:
            decks[eng.nxt.side] = (eng.nxt, "nxt")
        tele = eng.tele
        cs = eng.cur.side if eng.cur is not None else 0
        gains = {cs: tele.get("ga", (1, 1, 1)), 1 - cs: tele.get("gb", (0, 0, 0))}
        levels = {cs: tele.get("la", (0.0, 0.0)), 1 - cs: tele.get("lb", (0.0, 0.0))}
        for side, x0 in ((0, 12), (1, 538)):
            d = decks.get(side)
            draw_deck(side, x0, d[0] if d else None, d[1] if d else None, levels.get(side, (0.0, 0.0)), eng)
        # mixer
        mx = 450
        name = tr(tele.get("move", ""))
        recent = time.time() - tele.get("move_t", 0) < 10 or eng.trans is not None
        label, lcol = (name, M["warn"]) if (name and recent) else (tr("MESA LISTA"), M["dim"])
        if dj.paused:
            label, lcol = "PAUSA", M["hot"]
        gx.ctext("ml", mx, 26, text=label, fill=lcol,
                 font=("TkDefaultFont", 9, "bold"), width=140)
        fxl = tele.get("fx", "")
        if fxl:
            gx.ctext("fx", mx, 46, text="● " + fxl, fill=M["hot"], font=("TkDefaultFont", 8, "bold"))
        for ci, side in enumerate((0, 1)):
            x = 412 + ci * 76
            g = gains.get(side, (0, 0, 0)) if side in decks else (1, 1, 1)
            for ri, (lab, gi) in enumerate((("HI", 2), ("MID", 1), ("LOW", 0))):
                knob(x, 84 + ri * 52, 17, g[gi], M["side"][side], lab)
        # crossfader
        pos = tele.get("xf", 0.0)
        pos = pos if cs == 0 else 1 - pos
        if eng.cur is None:
            pos = 0.5
        gx.end()
        hx = 396 + 108 * pos
        gx.create_rectangle(hx - 8, 244, hx + 8, 272, fill=M["fader"], outline=M["fader_edge"])
        gx.create_line(hx, 246, hx, 270, fill="#10121a", width=2)
        gx.tag = None

    tbl = {"sig": None, "t": 0.0, "ssig": None}

    def cur_theme_key():
        return (M["panel"], M["mixer"], tr("DECK %d") % 1)

    def refresh_table():
        """Redibuja la mesa solo cuando se ve y cuando algo cambió: oculta no gasta nada; quieta (pausa o vacía), casi nada."""
        delay = 40
        try:
            eng = dj.engine
            if nav["cur"] != "now" or view["settings"] or root.state() == "iconic":
                delay = 250                                # la mesa no se ve (otra pantalla o ventana minimizada)
                tbl["sig"] = None
            else:
                moving = eng.cur is not None and not dj.paused
                sig = (cv.winfo_width(), cv.winfo_height(), id(eng.cur), id(eng.nxt), dj.paused, eng.trans is not None,
                       repr(eng.tele) if not moving else None)
                now_ = time.time()
                if moving or sig != tbl["sig"] or now_ - tbl["t"] > 2.0:
                    tbl["sig"], tbl["t"] = sig, now_
                    draw_table()
                else:
                    delay = 120
        except Exception:
            pass
        root.after(max(delay, 130) if ecov.get() else delay, refresh_table)           # modo ahorro: la mesa se redibuja unas 8 veces por segundo en vez de 25

    def refresh_list():
        try:
            np_refresh()
        except Exception:
            pass
        bset(pbtn, "play" if dj.paused else "pausa", tr("▶ Reanudar") if dj.paused else tr("⏸ Pausar"))
        sync_list()
        eng = dj.engine
        try:
            if abs(float(vol.get()) / 100.0 - eng.volume) > 0.006:        # el celular también mueve el volumen
                vol.set(eng.volume * 100.0)
            gi = (["auto"] + list(PROFILES)).index(dj.genre_sel)
            if genre.current() != gi:
                genre.current(gi)
        except Exception:
            pass
        if dj.stats_dirty and time.time() - saved["stats"] > 20:
            dj.stats_dirty = False
            saved["stats"] = time.time()
            save_stats(dj.stats)
        if dj.guest_msg != saved["msg"]:                          # mensaje cambiado desde el celular
            saved["msg"] = dj.guest_msg
            msgv.set(dj.guest_msg)
            persist()
        if openv.get() != dj.guests_open:
            openv.set(dj.guests_open)
        cur = eng.cur
        msg = dj.message if time.time() - dj.message_t < 8 else ""
        if cur and not msg:
            if eng.trans is not None:
                msg = tr("Mezclando con: ") + eng.nxt.t.entry.title
            elif eng.nxt is not None and eng.plan is not None:
                msg = tr("Siguiente: %s  ·  %s en %s") % (eng.nxt.t.entry.title, tr(MOVES[eng.plan.move]["nombre"]).title(),
                                                     fmt((eng.plan.mix_src - cur.pos) / SR / max(cur.rate, 0.1)))
        if dj.rec.active:
            bset(recbtn, "stop", fmt(dj.rec.seconds))
            msg = (tr("● REC  ") + msg) if msg else tr("● Grabando el set...")
        else:
            bset(recbtn, "grabar", tr("● Grabar"))
        if party["on"]:
            msg = tr("🔒 MODO FIESTA  ") + msg
        if dj.panic_on:
            msg = tr("⏸ PAUSA DE EMERGENCIA  (Ctrl+P o desde el celular para volver)")
        status.config(text=msg)
        if (dupwin["w"] is None and not party["on"] and time.time() - dj.dup_t > 3.0
                and any(not x.get("asked") for x in dj.pending_dups())):
            root.after(0, show_dups)              # cuando terminó de cargarse la tanda, pregunta cuál sacar
        while dj.alerts:
            ttl, txt = dj.alerts.pop(0)
            root.after(0, lambda ttl=ttl, txt=txt: messagebox.showwarning(ttl, txt))
        root.after(300, refresh_list)

    def row_vals(e):
        mark = ("★ " if e.fav else "") + ("◉ " if e.guest else "") + ("⊘ " if e.muted else "")
        title = mark + e.title + (tr(" · pidió %s") % e.who if e.guest and e.who else "")
        st_ = tr(e.status)
        if e.status == "descargando" and e.pct:
            st_ = tr("descargando %d %%") % int(e.pct * 100)
        elif e in dj.queue and st_ in ("listo", "tocada"):
            st_ = tr("en fila #%d") % (dj.queue.index(e) + 1)
        elif e.muted:
            st_ = tr("silenciada")
        return (title, genre_label(e.genre) if e.info else "", "%.1f" % e.info.bpm if e.info else "", st_)

    def sort_key(e):
        c = sortst["col"]
        if c == "t":
            return e.title.lower()
        if c == "g":
            return (genre_label(e.genre) if e.info else "~").lower()
        if c == "b":
            return e.info.bpm if e.info else 9999.0
        order = ["sonando", "siguiente", "listo", "en cola", "tocada", "error"]
        return order.index(e.status) if e.status in order else 9

    def sync_list():
        """Pone la lista en pantalla: marcas, filtro, orden elegido y favoritos guardados."""
        for e in dj.entries:                                       # favoritos: se recuerdan entre sesiones
            if not hasattr(e, "_favseen"):
                e.fav = e.fav or any(k in favset for k in e.keys())
                e._favseen = e.fav
            elif e.fav != e._favseen:
                e._favseen = e.fav
                ks = sorted(e.keys(), key=lambda k: (not k.startswith(("yt:", "f:")), k))
                for k in e.keys():
                    favset.discard(k)
                if e.fav and ks:
                    favset.add(ks[0])
                persist()
        ids = {e.id: e for e in dj.entries}
        for iid in tree.get_children(""):
            if iid not in ids:
                tree.delete(iid)
        q = filterv.get().strip().lower()
        vis = [e for e in dj.entries if not q or q in e.title.lower() or q in (e.who or "").lower()]
        if sortst["col"]:
            vis.sort(key=sort_key, reverse=sortst["rev"])
        shown = set()
        for i, e in enumerate(vis):
            vals = row_vals(e)
            if tree.exists(e.id):
                if tree.item(e.id, "values") != tuple(str(v) for v in vals):
                    tree.item(e.id, values=vals)
                if tree.parent(e.id) != "" or tree.index(e.id) != i:
                    tree.move(e.id, "", i)
            else:
                tree.insert("", i, iid=e.id, values=vals)
            shown.add(e.id)
        for e in dj.entries:
            if e.id not in shown and tree.exists(e.id):
                tree.detach(e.id)

    def refresh_now():
        try:
            sync_list()
        except Exception:
            import traceback; traceback.print_exc()

    # ---- grabar el set
    def toggle_rec():
        if dj.rec.active:
            dj.stop_recording()
        else:
            dj.start_recording()

    # ---- modo fiesta: bloquea los controles (nada se pausa ni se cambia sin querer) y evita la suspensión
    def _widgets(w):
        yield w
        for c in w.winfo_children():
            yield from _widgets(c)

    def set_party(on):
        if on == party["on"]:
            return
        party["on"] = on
        if on:
            if view["settings"]:
                show_settings(False)
            party["saved"] = []
            for w in _widgets(root):
                if w is partybtn or not isinstance(w, (ttk.Button, ttk.Checkbutton, ttk.Combobox, ttk.Scale)):
                    continue
                try:
                    if "disabled" not in w.state():
                        w.state(["disabled"])
                        party["saved"].append(w)
                except Exception:
                    pass
            bset(partybtn, "abierto", tr("🔓 Mantené 3 s"))
            ok = keep_awake(True)
            dj.log(tr("Modo fiesta activo: controles bloqueados") + (tr(" y equipo sin suspender") if ok else ""))
        else:
            for w in party["saved"]:
                try:
                    w.state(["!disabled"])
                except Exception:
                    pass
            party["saved"] = []
            bset(partybtn, "candado", tr("🔒 Modo fiesta"))
            keep_awake(False)
            dj.log(tr("Modo fiesta terminado"))

    def party_click():
        if party["swallow"]:                 # al soltar el botón después de desbloquear, no se vuelve a bloquear
            party["swallow"] = False
            return
        set_party(True)

    def party_press(ev):
        if not party["on"]:
            return
        party["t0"] = time.time()
        party_tick()

    def party_tick():
        if not party["on"] or party["t0"] <= 0:
            return
        left = 3.0 - (time.time() - party["t0"])
        if left <= 0:
            party["t0"] = 0.0
            party["swallow"] = True
            set_party(False)
            return
        bset(partybtn, "abierto", tr("🔓 Seguí… %d") % math.ceil(left))
        party["after"] = root.after(150, party_tick)

    def party_release(ev):
        party["t0"] = 0.0
        if party["swallow"]:
            root.after(80, lambda: party.__setitem__("swallow", False))
        if party["after"]:
            root.after_cancel(party["after"])
            party["after"] = None
        if party["on"]:
            bset(partybtn, "abierto", tr("🔓 Mantené 3 s"))

    partybtn.bind("<ButtonPress-1>", party_press, add="+")
    partybtn.bind("<ButtonRelease-1>", party_release, add="+")

    # ---- atajos de teclado (no funcionan en modo fiesta ni mientras escribís en una casilla)
    SHORTCUTS = [("Espacio", tr("Pausar / reanudar")), ("N", tr("Mezclar ya")), ("S", tr("Saltar el próximo (el DJ elige otro)")),
                 ("F", tr("Favorito (★) en la selección")), ("M", tr("Silenciar / volver a sonar la selección")),
                 ("Intro", tr("Tocar a continuación el tema elegido")), (tr("Ctrl + F"), tr("Buscar (en la pantalla donde estés)")),
                 (tr("Ctrl + 1 … 4"), tr("Ir a Inicio, Buscar, Biblioteca o Sonando")), (tr("Ctrl + ,"), tr("Configuración")),
                 (tr("Ctrl + K"), tr("Ir al buscador de arriba")), (tr("Alt + ← / →"), tr("Pantalla anterior / siguiente")),
                 (tr("Ctrl + D"), tr("Prender / apagar el Modo DJ")), (tr("Ctrl + →"), tr("Mezclar ya")),
                 (tr("Ctrl + ↑ / ↓"), tr("Subir / bajar el volumen")), (tr("Ctrl + P"), tr("Pausa de emergencia (baja a cero y pausa)")),
                 ("Supr", tr("Quitar de la lista")), ("F11", tr("Pantalla completa")), ("F1", tr("Esta ayuda"))]

    def typing():
        w = root.focus_get()
        return w is not None and w.winfo_class() in ("TEntry", "Entry", "TSpinbox", "TCombobox", "Text")

    def key(fn):
        def run(ev):
            if party["on"] or typing():
                return None
            fn()
            return "break"
        return run

    def vol_step(d):
        dj.set_volume(dj.engine.volume + d)

    def show_keys():
        messagebox.showinfo(tr("Atajos de teclado"), "\n".join("%-14s %s" % kv for kv in SHORTCUTS))

    root.bind("<space>", key(lambda: dj.pause()))
    root.bind("<n>", key(lambda: dj.mix_now()))
    root.bind("<s>", key(lambda: dj.skip_next()))
    root.bind("<f>", key(act_fav))
    root.bind("<m>", key(act_mute))
    root.bind("<Return>", key(act_next))
    def find_here():
        tgt = {"home": hent, "bib": libapi.get("ent"), "search": libapi.get("sent"), "now": fentry}.get(nav["cur"])
        if tgt is not None:
            tgt.focus_set()
            try:
                tgt.selection_range(0, "end")
            except tk.TclError:
                pass

    def toggle_djmode():
        djv.set(not djv.get())
        on_djmode()

    root.bind("<Control-f>", lambda ev: (find_here(), "break")[-1] if not party["on"] else None)
    for i_, k_ in enumerate(("home", "search", "bib", "now")):
        root.bind("<Control-Key-%d>" % (i_ + 1), lambda ev, k_=k_: (goto(k_), "break")[-1] if not party["on"] else None)
    root.bind("<Alt-Left>", lambda ev: (hist_go(-1), "break")[-1])
    root.bind("<Alt-Right>", lambda ev: (hist_go(1), "break")[-1])
    root.bind("<Control-k>", lambda ev: (nent.focus_set(), "break")[-1] if not party["on"] else None)
    root.bind("<Control-comma>", lambda ev: (show_settings(not view["settings"]), "break")[-1] if not party["on"] else None)
    root.bind("<Control-d>", lambda ev: (toggle_djmode(), "break")[-1] if not party["on"] else None)
    root.bind("<Control-Right>", lambda ev: (dj.mix_now(), "break")[-1] if not party["on"] else None)
    root.bind("<Control-Up>", lambda ev: (vol_step(0.02), "break")[-1] if not party["on"] else None)
    root.bind("<Control-Down>", lambda ev: (vol_step(-0.02), "break")[-1] if not party["on"] else None)
    root.bind("<Control-p>", lambda ev: (dj.panic_toggle(), "break")[-1] if not party["on"] else None)
    root.bind("<F1>", lambda ev: show_keys())
    tree.bind("<space>", key(lambda: dj.pause()))          # el Treeview usaría la barra para otra cosa

    # ---- arrastrar archivos o carpetas a la ventana
    def on_drop(ev):
        if party["on"]:
            return
        paths = [p for p in root.tk.splitlist(ev.data) if p]
        folders = [p for p in paths if os.path.isdir(p)]
        files = [p for p in paths if os.path.isfile(p) and p.lower().endswith(tuple(AUDIO_EXT))]
        n = sk = 0
        for d in folders:
            a, b = dj.add_folder(d)
            n, sk = n + a, sk + b
        if files:
            a, b = dj.add_files(files)
            n, sk = n + a, sk + b
        if folders or files:
            dj.log(dj._summary(n, sk))
        else:
            dj.log(tr("Eso no parece música: arrastrá archivos de audio o carpetas"))

    if DND_FILES is not None:
        try:
            for w in (root, tree, cv):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", on_drop)
        except Exception:
            pass

    def on_close():
        if party["on"]:
            dj.log(tr("Modo fiesta activo: mantené apretado el botón 3 segundos para salir"))
            return
        try:
            playing = dj.engine.cur is not None and not dj.paused
        except Exception:
            playing = False
        if playing and not messagebox.askyesno(APP_NAME, tr("Está sonando música. ¿Querés cerrar Mezclón y cortarla?"), parent=root):
            return
        try:
            z = root.state() == "zoomed" or bool(root.attributes("-fullscreen"))
            g = win["normal"] or root.geometry()
            persist_geom(g + ("!z" if z else ""))
        except Exception:
            pass
        dj.stop()
        save_stats(dj.stats)
        keep_awake(False, None)
        guests.lid_mode_off(DATA_DIR)
        root.destroy()

    # ---- la interfaz crece con la ventana (letras, botones y filas) y F11 alterna pantalla completa
    import tkinter.font as tkfont
    base_fonts = {}
    for n in ("TkDefaultFont", "TkHeadingFont", "TkTextFont", "TkMenuFont"):
        try:
            base_fonts[n] = tkfont.nametofont(n).cget("size")
        except Exception:
            pass
    ui = {"f": 1.0, "job": None}
    win = {"normal": None}

    def persist_geom(g):
        c = load_config()
        c["geom"] = g
        save_config(c)

    def apply_ui_scale():
        ui["job"] = None
        f = max(1.0, min(root.winfo_width() / 920.0, root.winfo_height() / 760.0, 2.4))
        f = round(f * 10) / 10
        if f == ui["f"]:
            return
        ui["f"] = f
        for n, sz in base_fonts.items():
            try:
                tkfont.nametofont(n).configure(size=(1 if sz >= 0 else -1) * max(6, int(round(abs(sz) * f))))
            except Exception:
                pass
        st.configure("Treeview", rowheight=int(22 * f))
        st.configure("TButton", padding=int(5 * f))
        st.configure("Bar.TButton", padding=(3, int(5 * f)))
        st.configure("BarAccent.TButton", padding=(3, int(5 * f)))
        try:
            b = abs(base_fonts["TkDefaultFont"])
            fh1.configure(size=max(8, int(round(b * f * hbase["f1"]))))
            fh2.configure(size=max(8, int(round(b * f * hbase["f2"]))))
        except Exception:
            pass
        for c, w in (("g", 110), ("b", 70), ("s", 130)):
            tree.column(c, width=int(w * f), stretch=False)

    def on_resize(ev):
        if ev.widget is root and ui["job"] is None:
            ui["job"] = root.after(120, apply_ui_scale)
        if ev.widget is root:
            try:
                if root.state() == "normal" and not root.attributes("-fullscreen"):
                    win["normal"] = root.geometry()                 # la medida «normal» (sin maximizar) es la que se recuerda
            except Exception:
                pass

    def set_fullscreen(v):
        try:
            root.attributes("-fullscreen", v)
        except Exception:
            pass

    def fit_mid(ev=None):
        """En pantallas grandes los decks no crecen sin límite: el resto del alto es para la lista de canciones."""
        h = mid.winfo_height()
        if h < 60:
            return
        deck = min(int(h * 2 / 3), int(270 * ui["f"] ** 0.6))
        if mid.grid_rowconfigure(0)["minsize"] != deck:
            mid.rowconfigure(0, weight=0, minsize=deck, uniform="")
            mid.rowconfigure(1, weight=1, uniform="")
    mid.bind("<Configure>", fit_mid)

    root.minsize(min(1100, root.winfo_screenwidth() - 20), min(600, root.winfo_screenheight() - 90))
    root.bind("<Configure>", on_resize)

    def paint_frame():
        """Barra de título y borde de la ventana con los colores del tema de Mezclón."""
        dark_ = theme.THEME["name"] != "light"
        winframe.paint(root, dark_, "#0b0d12" if dark_ else "#e8ecf4", "#e9ecf2" if dark_ else "#141a28", ACC)
    root.after(150, paint_frame)
    root.bind("<F11>", lambda ev: set_fullscreen(not bool(root.attributes("-fullscreen"))))
    root.bind("<Escape>", lambda ev: set_fullscreen(False) if root.attributes("-fullscreen") else (show_settings(False), show_guests(False)))

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh_table()
    refresh_list()
    refresh_guests()
    def ask_crash_report():
        """Si la última vez el programa se cerró por un error, lo muestra y pregunta si querés mandarlo a GitHub. Nada se envía solo."""
        from . import diag
        try:
            found = diag.pending_crash()
        except Exception:
            found = None
        if not found:
            return
        key, txt = found
        w = tk.Toplevel(root)
        w.title(tr("Mezclón se cerró por un error"))
        w.transient(root)
        w.geometry("640x420")
        ttk.Label(w, text=tr("La última vez Mezclón se cerró por un error. Si querés, lo mandás a GitHub para que se arregle. No se envía nada solo: se abre una página con el informe ya escrito y lo mandás vos. No incluye tu nombre ni tus carpetas."),
                  wraplength=600, justify="left").pack(anchor="w", padx=14, pady=(12, 6))
        box = tk.Text(w, height=12, wrap="none", bg=PANEL, fg=TXT, relief="flat")
        box.pack(fill="both", expand=True, padx=14)
        box.insert("1.0", diag.issue_text(txt))
        box.config(state="disabled")
        bt = ttk.Frame(w)
        bt.pack(fill="x", padx=14, pady=10)

        def close():
            diag.mark_seen(key)
            w.destroy()

        def send():
            import webbrowser
            try:
                root.clipboard_clear()
                root.clipboard_append(diag.issue_text(txt))
            except tk.TclError:
                pass
            webbrowser.open(diag.issue_url(txt))
            close()
        ttk.Button(bt, text=tr("Abrir informe en GitHub"), command=send).pack(side="left")
        ttk.Button(bt, text=tr("Ahora no"), command=close).pack(side="right")
        w.protocol("WM_DELETE_WINDOW", close)
    root.after(2500, ask_crash_report)
    root.after(300, maybe_show_notes)
    goto("now" if first_run else "home")
    root.after(25000, dj.prefetch_pinned)                              # temas marcados offline que falten en la caché
    if library.PORTABLE and library.resolve_root(lib["root"]):         # desde un pendrive con su carpeta de música al lado: nada que preguntar
        lib["done"] = True
    if first_run:                                                     # primera vez en esta compu: tutorial completo apenas abre y, después, se ofrece armar la carpeta de música
        need_lib = not lib["done"] and not lib["root"]
        root.after(900, lambda: start_tour(None, (lambda: root.after(300, lambda: setup_library(True))) if need_lib else None))
    if (updv.get() and net.get_mode() not in ("saver", "offline")                       # al abrir: librerías y programa, todo junto
            and time.time() - float(upd_state["last"] or 0) > 12 * 3600):               # y no más de dos veces por día: son 6 consultas a internet
        root.after(800, lambda: start_updates(False))
    root.mainloop()
