"""Punto de entrada: arranca la interfaz o la autoprueba."""
import sys


def main():
    if "--selftest" in sys.argv:
        from .selftest import selftest
        k = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[k + 1] if len(sys.argv) > k + 1 else None))
    from .gui import run_gui
    run_gui()
