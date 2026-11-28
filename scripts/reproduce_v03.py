"""Rebuild and check the citywide v0.3 stack: python -m scripts.reproduce_v03

Needs requirements.txt and QGIS 3.44 with GRASS (set QGIS_ROOT if it is not under
C:\\Program Files). Downloads about 4 GB of Sentinel-2 clips on the first run. Windows only.
"""

import ctypes
import glob
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STACK = "runs/phase2/v0.3"


def run(command, **options):
    print(">", " ".join(map(str, command)), flush=True)
    subprocess.run(command, cwd=ROOT, check=True, **options)


def main():
    qgis = os.environ.get("QGIS_ROOT") or next(
        iter(sorted(glob.glob(r"C:\Program Files\QGIS 3.44*"), reverse=True)), None)
    if not qgis:
        raise SystemExit("QGIS 3.44 was not found; set QGIS_ROOT")
    buffer = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(str(Path(qgis, "bin/python-qgis-ltr.bat")), buffer, 1024)
    run([sys.executable, "-m", "scripts.test_terrain"])
    run([sys.executable, "-m", "scripts.build_stack_v03"])
    run([sys.executable, "-m", "scripts.check_model_inputs", "--tile", STACK,
         "--output", f"{STACK}/model_input_check.json"])
    headless = {**os.environ, "QT_QPA_PLATFORM": "offscreen",
                "QT_QPA_FONTDIR": os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")}
    for script in ("qgis_verify_stack_v02.py", "qgis_visual_v02.py"):
        run([buffer.value, "scripts/qgis_for_stack.py", f"scripts/{script}", STACK], env=headless)


if __name__ == "__main__":
    main()
