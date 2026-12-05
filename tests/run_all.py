"""Corre todo: la autoprueba del programa y cada prueba de esta carpeta. Uso: python tests/run_all.py"""
import os
import subprocess
import sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)
fails = []
r = subprocess.run([sys.executable, os.path.join(root, "dj.py"), "--selftest"], capture_output=True, text=True)
print("selftest:", "OK" if r.returncode == 0 else "FALLÓ\n" + r.stdout[-800:])
if r.returncode:
    fails.append("selftest")
for f in sorted(os.listdir(here)):
    if f.startswith("test_") and f.endswith(".py"):
        r = subprocess.run([sys.executable, os.path.join(here, f)], capture_output=True, text=True, cwd=here)
        ok = r.returncode == 0
        print("%-18s %s" % (f, "OK" if ok else "FALLÓ\n" + (r.stdout + r.stderr)[-1200:]))
        if not ok:
            fails.append(f)
sys.exit(1 if fails else 0)
