"""Rebuild and check the v0.2 stack: python -m scripts.reproduce_v02

Needs requirements.txt, PyTorch, and QGIS 3.44 with GRASS (set QGIS_ROOT if it is not
under C:\\Program Files). Downloads about 4 GB on the first run.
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
    for module in ("test_terrain", "fetch_phase2_v02", "build_stack_v02",
                   "check_stack_v02_inputs"):
        run([sys.executable, "-m", f"scripts.{module}"])
    headless = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    for script in ("qgis_verify_stack_v02.py", "qgis_visual_v02.py"):
        run([buffer.value, str(Path("scripts", script))], env=headless)


if __name__ == "__main__":
    main()
