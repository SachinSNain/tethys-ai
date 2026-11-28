"""Rebuild and check the historical change products: python -m scripts.reproduce_historical_change

Needs requirements.txt (with scikit-learn) and QGIS 3.44 (set QGIS_ROOT if it is not under
C:\\Program Files). The first run downloads about 0.7 GB. Windows only.
"""

import ctypes
import glob
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command, **options):
    print(">", " ".join(map(str, command)), flush=True)
    subprocess.run(command, cwd=ROOT, check=True, **options)


def main():
    qgis = os.environ.get("QGIS_ROOT") or next(
        iter(sorted(glob.glob(r"C:\Program Files\QGIS 3.44*"), reverse=True)), None)
    if not qgis:
        raise SystemExit("QGIS 3.44 was not found; set QGIS_ROOT")
    launcher = Path(qgis, "bin/python-qgis-ltr.bat")
    buffer = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(str(launcher), buffer, 1024)
    for module in ("test_hc_common", "fetch_historical_change", "build_historical_change"):
        run([sys.executable, "-m", f"scripts.{module}"])
    run([buffer.value, str(Path("scripts", "qgis_historical_change.py"))],
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})


if __name__ == "__main__":
    main()
