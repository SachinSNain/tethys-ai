"""Run an existing stack QGIS script against another stack folder without editing it.

    python-qgis-ltr.bat scripts/qgis_for_stack.py scripts/qgis_verify_stack_v02.py runs/phase2/v0.3

The target script's single `STACK = ROOT / "runs/phase2/v0.2"` line is replaced in memory and the
script is executed as __main__, so the v0.2 scripts and their recorded checksums stay unchanged.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
script, stack = Path(sys.argv[1]), Path(sys.argv[2])
script = script if script.is_absolute() else ROOT / script
stack = stack if stack.is_absolute() else ROOT / stack
source = script.read_text(encoding="utf-8")
original = 'STACK = ROOT / "runs/phase2/v0.2"'
if source.count(original) != 1:
    raise SystemExit(f"{script.name} does not define STACK exactly once as expected")
source = source.replace(original, f"STACK = Path(r'{stack}')")
sys.argv = [str(script)]
exec(compile(source, str(script), "exec"), {"__name__": "__main__", "__file__": str(script)})
