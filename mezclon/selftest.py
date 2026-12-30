"""Autoprueba (se usa para validar librerías nuevas antes de instalarlas)."""
import os
import sys
import shutil

import numpy as np

from . import guests
from . import novedades
from .analysis import analyze
from .constants import SR
from .engine import Engine, TrackData
from .media import decode, ffmpeg_exe, human, transcode_mp3
from .profiles import PROFILES, classify_text
from .recorder import Recorder
from .stats import fmt_minutes, load_stats
from .theme import T
from .updater import ytdlp_version
from .version import __version__


PAGINAS_QT = ("ventana", "pag_sonando", "pag_biblioteca", "pag_buscar", "cfg_biblioteca", "dlg_agregar")


def _probar_interfaz(lines):
    """Carga la interfaz (PySide6 y las pantallas) sin abrir ninguna ventana: si el paquete quedó incompleto, acá se ve."""
    import importlib
    import pkgutil
    import PySide6
    from . import qt
    nombres = [m.name for m in pkgutil.iter_modules(qt.__path__)]
    if getattr(sys, "frozen", False):                       # empaquetado: que estén al menos las principales
        nombres = sorted(set(nombres) | set(PAGINAS_QT))
    for n in nombres:
        importlib.import_module("mezclon.qt." + n)
    assert os.path.isfile(os.path.join(os.path.dirname(__file__), "fonts", "Anton-Regular.ttf")), "faltan las tipografías"
    lines.append("interfaz ok (PySide6 %s)" % PySide6.__version__)


def selftest(out=None):
    """Prueba rápida sin ventana ni audio real: librerías, análisis, mezcla completa, ecualizador general y guardado.
    Sirve para comprobar que todo funciona (también la usan las actualizaciones de librerías). Código de salida 0 = todo bien."""
    import tempfile
    import traceback
    from scipy.io import wavfile
    lines, ok = ["Mezclon %s" % __version__], True
    try:
        assert __version__ in novedades.NOTES, "falta la entrada de %s en novedades.py" % __version__
        import scipy
        lines.append("numpy %s, scipy %s" % (np.__version__, scipy.__version__))
        try:
            import sounddevice
            lines.append("sounddevice %s" % sounddevice.__version__)
        except Exception as ex:                                   # en Windows PortAudio viene con el paquete
            lines.append("sounddevice no disponible: %s" % ex)
            if os.name == "nt":
                raise
        lines.append("ffmpeg: %s" % os.path.basename(ffmpeg_exe()))
        assert os.path.exists(ffmpeg_exe()) or shutil.which(ffmpeg_exe()), "no encuentro ffmpeg"
        import yt_dlp  # noqa: F401
        _probar_interfaz(lines)
        assert T("#19e6ff") == "#19e6ff" and fmt_minutes(3725) == "1 h 02 min"
        assert load_stats()["seconds"] >= 0
        from .legal import license_status
        if not getattr(sys, "frozen", False):
            assert license_status()[0] == "ok", "el archivo LICENSE cambió: actualizá LICENSE_SHA256 en legal.py"
        lines.append("yt-dlp %s" % ytdlp_version())
        tmp = tempfile.mkdtemp(prefix="mezclon_test_")

        def song(bpm, secs, path, kick):
            n = int(secs * SR)
            y = np.zeros(n)
            t = np.arange(int(0.25 * SR)) / SR
            kk = np.sin(2 * np.pi * (kick + 80 * np.exp(-t * 30)) * t) * np.exp(-t * 12)
            k, P = 0, 60.0 / bpm
            while k * P / 2 < secs - 0.3:
                i = int(k * P / 2 * SR)
                if k % 2 == 0:
                    m = min(len(kk), n - i)
                    y[i:i + m] += kk[:m]
                k += 1
            tt = np.arange(n) / SR
            y += 0.1 * np.sin(2 * np.pi * 220 * tt)
            y = (y / np.abs(y).max() * 0.7).astype(np.float32)
            wavfile.write(path, SR, np.stack([y, y], 1))

        A, B = os.path.join(tmp, "a.wav"), os.path.join(tmp, "b.wav")
        song(126, 40, A, 55)
        song(124, 40, B, 90)
        prof = dict(PROFILES["general"])
        prof["max_play"], prof["moves"] = 12, {"eq_blend": 1}

        class _E:
            title = "prueba"

        ta = TrackData(_E(), analyze(A, prof), decode(A, SR, 2))
        tb = TrackData(_E(), analyze(B, prof), decode(B, SR, 2))
        assert 110 < ta.info.bpm < 140, "BPM mal detectado: %s" % ta.info.bpm
        def mezclar(pr, rec=None, eq=True):
            eng = Engine()
            if eq:
                eng.meq.set_gains([3, 0, -2, 0, 4])
            eng.rec = rec
            eng.start(ta)
            eng.queue_next(tb, pr)
            peak, total = 0.0, 0
            while total < 90 * SR:
                blk = eng.render(1024)
                total += 1024
                assert np.isfinite(blk).all(), "salida con NaN"
                peak = max(peak, float(np.abs(blk).max()))
                if eng.cur is not None and eng.cur.t is tb and eng.trans is None:
                    break
            assert eng.cur is not None and eng.cur.t is tb, "la mezcla no terminó (%s)" % list(pr["moves"])
            assert 0.05 < peak <= 1.0, "nivel fuera de rango: %.3f" % peak
            return peak

        peak = mezclar(prof)
        lines.append("mezcla completa OK (pico %.2f)" % peak)
        for mv in ("slow_fade", "quick_swap", "lp_open", "bass_swap", "filter_blend"):
            pr = dict(prof, moves={mv: 1})
            mezclar(pr, eq=False)
        lines.append("mezclas nuevas OK (fundido suave, cambio rápido, entrada con filtro)")
        # sonoridad parejas y tonalidad
        assert abs(ta.info.loud - tb.info.loud) < 6 and np.isfinite(ta.info.gain), "sonoridad rara"
        lines.append("volumen: %.1f y %.1f (ganancias %.2f / %.2f)" % (ta.info.loud, tb.info.loud, ta.info.gain, tb.info.gain))
        # pedidos de invitados: QR y servidor local (con un buscador de mentira)
        import urllib.request
        gs = guests.GuestSession(lambda: 5, lambda r: True, search_fn=lambda q, n: [
            dict(id="abcdefghijk", title="Artista - Tema (Official Audio)", channel="Artista", duration=200)])
        gs.start()
        try:
            assert len(guests.qr_matrix(gs.guest_url)) > 20, "QR vacío"
            with urllib.request.urlopen("http://127.0.0.1:%d/g/%s/" % (gs.port, gs.guest_tok), timeout=10) as r:
                assert r.status == 200, "la página de invitados no abre"
            r = gs.search("127.0.0.1", "artista tema")
            assert r["ok"] and len(r["results"]) == 1, "la búsqueda de invitados no devolvió nada"
            assert gs.request("127.0.0.1", "abcdefghijk", "Mica")["ok"] and gs.decide("1", True), "el pedido no se aprobó"
        finally:
            gs.stop()
        assert classify_text("Artista - Tema (Bachata)") == "bachata" and classify_text("Artista - Tema remix") is None, "género de pedidos"
        assert not guests.ntfy_push("../mal", "x"), "tema de ntfy sin validar"
        lines.append("invitados OK (QR, servidor local, pedido, aprobación y género)")
        # grabación del set
        rec = Recorder()
        rec.start(os.path.join(tmp, "sets"))
        rec.add_track("prueba A")
        mezclar(prof, rec=rec)
        rpath = rec.stop()
        assert rpath and os.path.getsize(rpath) > 20000, "la grabación quedó vacía"
        assert os.path.exists(os.path.splitext(rpath)[0] + " - temas.txt"), "falta la lista de temas"
        lines.append("grabación OK (%s, %.0f s)" % (human(os.path.getsize(rpath)), rec.seconds))
        mp3 = os.path.join(tmp, "t.mp3")
        transcode_mp3(A, mp3, 128, "prueba")
        assert os.path.getsize(mp3) > 1000, "no se pudo guardar el mp3"
        lines.append("guardado mp3 OK (%s)" % human(os.path.getsize(mp3)))
        shutil.rmtree(tmp, ignore_errors=True)
    except Exception:
        ok = False
        lines.append("FALLÓ:\n" + traceback.format_exc())
    text = "\n".join(lines) + ("\nTODO BIEN" if ok else "")
    if out:
        with open(out, "w", encoding="utf8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 0 if ok else 1

