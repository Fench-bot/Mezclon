"""Grabación del set a mp3."""
import os
import threading
import subprocess
import queue
import datetime

import numpy as np

from .constants import SR
from .media import ffmpeg_exe, unique_path


class Recorder:
    """Graba lo que suena (la mezcla final) a un mp3 mientras el set avanza. Escribe en un hilo aparte,
    así el audio nunca espera al disco. Al terminar deja también una lista de temas con su minuto."""

    def __init__(self):
        self.proc = None
        self.q = None
        self.th = None
        self.frames = 0
        self.dropped = 0
        self.path = None
        self.tracks = []
        self.failed = False

    @property
    def active(self):
        return self.proc is not None

    @property
    def seconds(self):
        return self.frames / float(SR)

    def start(self, folder):
        if self.active:
            return self.path
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H.%M")
        self.path = unique_path(folder, "Set Mezclon %s" % stamp, ".mp3")
        cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
               "-c:a", "libmp3lame", "-b:a", "192k", "-id3v2_version", "3",
               "-metadata", "title=Set Mezclon %s" % stamp, self.path]
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        self.q = queue.Queue(maxsize=600)                    # unos 14 s de margen si el disco se atrasa
        self.frames, self.dropped, self.tracks, self.failed = 0, 0, [], False
        self.th = threading.Thread(target=self._writer, args=(self.proc, self.q), daemon=True)
        self.th.start()
        return self.path

    def _writer(self, proc, q):
        while True:
            b = q.get()
            if b is None:
                break
            try:
                proc.stdin.write(b)
            except Exception:
                self.failed = True
                break

    def feed(self, block):
        if self.proc is None:
            return
        try:
            self.q.put_nowait(np.ascontiguousarray(block, dtype="<f4").tobytes())
            self.frames += len(block)
        except queue.Full:
            self.dropped += 1

    def add_track(self, title):
        if self.active:
            self.tracks.append((self.seconds, title))

    def stop(self):
        """Cierra el mp3 y escribe la lista de temas. Devuelve la ruta (o None si no se grabó nada)."""
        proc, q, th, path = self.proc, self.q, self.th, self.path
        if proc is None:
            return None
        self.proc = None
        try:
            q.put(None, timeout=5)
            th.join(timeout=60)
            proc.stdin.close()
            proc.wait(timeout=60)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        if self.frames < SR:                                  # menos de un segundo: no vale la pena guardarlo
            try:
                os.remove(path)
            except OSError:
                pass
            return None
        try:
            with open(os.path.splitext(path)[0] + " - temas.txt", "w", encoding="utf8") as f:
                for t, name in self.tracks:
                    f.write("%s  %s\n" % (("%d:%02d:%02d" % (t // 3600, t % 3600 // 60, t % 60)), name))
        except OSError:
            pass
        return path
