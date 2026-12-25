"""Cada nota de versión explica cómo instalar (para quien llega nuevo al repositorio)."""
import glob
import os

root = os.path.join(os.path.dirname(__file__), "..", "docs", "release-notes")
import re
files = [f for f in sorted(glob.glob(os.path.join(root, "v*.md")))
         if tuple(int(x) for x in re.search(r"v(\d+)\.(\d+)\.(\d+)", os.path.basename(f)).groups()) >= (0, 21, 0)]   # el instalador existe desde la 0.21.0
assert files
for f in files:
    s = open(f, encoding="utf8").read()
    assert "## Cómo instalar" in s and "Mezclon-Setup.exe" in s, os.path.basename(f)
    assert s.index("## Cómo instalar") < 600, "el bloque va arriba: " + os.path.basename(f)
print("OK notas de versión:", len(files))
