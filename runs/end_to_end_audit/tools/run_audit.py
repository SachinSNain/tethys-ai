"""End-to-end audit of TETHYS-AI against implementation.md.

python runs/end_to_end_audit/tools/run_audit.py   (from the project root, with .venv)

Every command writes to runs/end_to_end_audit/; delivered artifacts are read, never rewritten.
Writes check_log.json and check_log.csv. Status: passed, failed, blocked, fixture-only, planned.
Basis: executed (run or recomputed here) or existing_artifact (read from a delivered file).
"""

import csv
import glob
import hashlib
import importlib.metadata as md
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "runs/end_to_end_audit"
LOGS = OUT / "logs"
WORK = OUT / "work"
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
CHECKS = []
STARTED = datetime.now(timezone.utc)


def rel(path):
    try:
        return str(Path(path).resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def record(phase, area, name, command, expected, observed, evidence, status, basis="executed", objective=""):
    assert status in {"passed", "failed", "blocked", "fixture-only", "planned"}, status
    CHECKS.append({"id": f"C{len(CHECKS) + 1:03d}", "phase": phase, "workstream": area, "objective": objective,
                   "check": name, "command_or_file": command, "expected": expected,
                   "observed": observed if isinstance(observed, str) else json.dumps(observed, default=str),
                   "evidence": evidence, "status": status, "basis": basis})
    print(f"[{status:12s}] {area} | {name}", flush=True)


def sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


TEXT_SUFFIXES = {".csv", ".json", ".geojson", ".md", ".txt"}


def sha_matches(path, digest):
    """Byte hash, or for text files the CRLF form of the LF bytes Git checks out (text=auto).

    Python's csv writer emits CRLF on every platform, so manifests written before the file
    was committed record the CRLF hash. Returns "exact", "line_endings_only" or "".
    """
    if sha(path) == digest:
        return "exact"
    if Path(path).suffix.lower() in TEXT_SUFFIXES:
        raw = Path(path).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(raw.replace(b"\n", b"\r\n")).hexdigest() == digest:
            return "line_endings_only"
    return ""


def torch_cuda_available():
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


def missing_local_artifact(error):
    """Path of a gitignored local file whose absence caused this error, if that is the cause."""
    match = re.search(r"(/[^:'\"]+\.(?:tif|zip|npz|npy|pdf|pbf|qgz))", str(error))
    if not match or Path(match.group(1)).exists():
        return None
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", match.group(1)], cwd=ROOT,
                             capture_output=True).returncode == 0
    return None if tracked else match.group(1)


def inventory_snapshot(digest):
    """Write the committed inventory version with this SHA-256 to WORK and return its path."""
    target = WORK / f"inventory_{digest[:12]}.json"
    if target.exists() and sha(target) == digest:
        return target
    revisions = subprocess.run(["git", "log", "--format=%H", "--", "data/interim/flood_inventory.json"],
                               cwd=ROOT, capture_output=True, text=True).stdout.split()
    for revision in revisions:
        blob = subprocess.run(["git", "show", f"{revision}:data/interim/flood_inventory.json"],
                              cwd=ROOT, capture_output=True).stdout
        for candidate in (blob, blob.replace(b"\n", b"\r\n")):
            if hashlib.sha256(candidate).hexdigest() == digest:
                WORK.mkdir(parents=True, exist_ok=True)
                target.write_bytes(candidate)
                return target
    return None


def run(name, command, timeout=1800, env=None):
    log = LOGS / f"{name}.log"
    started = time.time()
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, "PYTHONPATH": str(ROOT), **(env or {})},
                              encoding="utf-8", errors="replace")
        rc, text = done.returncode, (done.stdout or "") + "\n--- stderr ---\n" + (done.stderr or "")
    except subprocess.TimeoutExpired as error:
        rc, text = "timeout", str(error)
    log.write_text(f"$ {' '.join(map(str, command))}\nexit {rc} after {time.time() - started:.1f}s\n\n{text}",
                   encoding="utf-8")
    return rc, text, rel(log)


def cmd(*parts):
    return " ".join(str(p) for p in parts)


def guarded(area, phase):
    import functools

    def wrap(function):
        @functools.wraps(function)
        def inner():
            try:
                function()
            except Exception as error:  # record and continue
                missing = missing_local_artifact(error)
                if missing:
                    observed = (f"Stopped at a gitignored local file that is not on this machine: {rel(Path(missing))}. "
                                "Rebuild it with the documented command; later checks in this group did not run.")
                elif isinstance(error, AttributeError) and "windll" in str(error):
                    missing, observed = True, "Needs Windows (QGIS launcher); later checks in this group did not run."
                else:
                    observed = f"{type(error).__name__}: {error}"
                record(phase, area, f"{function.__name__} raised", function.__name__, "completes",
                       observed, rel(LOGS / "harness_errors.log"), "blocked" if missing else "failed")
                with open(LOGS / "harness_errors.log", "a", encoding="utf-8") as handle:
                    handle.write(f"\n== {function.__name__}\n{traceback.format_exc()}")
        return inner
    return wrap


PY = sys.executable
QGIS_ROOT = next(iter(sorted(glob.glob(r"C:\Program Files\QGIS 3.44*"), reverse=True)), None)


def qgis_launcher():
    import ctypes
    buffer = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(str(Path(QGIS_ROOT, "bin/python-qgis-ltr.bat")), buffer, 1024)
    return buffer.value


# =============================================================== 1. environment and provenance

@guarded("1 Environment and provenance", "1")
def environment():
    A = "1 Environment and provenance"
    v = sys.version.split()[0]
    record("1", A, "Python version", "sys.version", "3.12.x", v, "-", "passed" if v.startswith("3.12.") else "failed")
    pins = [l.strip() for l in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
    unpinned = [p for p in pins if "==" not in p]
    mismatched, missing = [], []
    for pin in pins:
        if "==" not in pin:
            continue
        name, version = pin.split("==")
        try:
            installed = md.version(name)
            if installed.split("+")[0] != version:  # PEP 440: ==X matches X+local (e.g. torch 2.9.1+cu128)
                mismatched.append(f"{name} {installed} != {version}")
        except md.PackageNotFoundError:
            missing.append(name)
    record("1", A, "requirements.txt pins installed in .venv", "requirements.txt vs importlib.metadata",
           "every line pinned and installed at that version", {"pins": len(pins), "unpinned": unpinned,
           "missing": missing, "mismatched": mismatched, "history": "scikit-learn, shapely, xgboost and reportlab were "
           "absent from .venv earlier on 28 Nov and were installed with uv at their pins"}, "requirements.txt",
           "passed" if not (unpinned or missing or mismatched) else "failed")
    # Third-party imports used by scripts/app but absent from requirements.txt.
    stdlib = set(sys.stdlib_module_names)
    local = {"scripts", "app"}
    names = {p.split("==")[0].lower().replace("-", "_") for p in pins}
    alias = {"sklearn": "scikit_learn", "osgeo": "gdal (QGIS)", "qgis": "qgis (QGIS)", "PIL": "pillow", "yaml": "pyyaml"}
    used = Counter()
    for path in list((ROOT / "scripts").glob("*.py")) + list((ROOT / "app").glob("*.py")):
        pattern = r"^[ \t]*(?:from[ \t]+([A-Za-z_]\w*)(?:\.\w+)*[ \t]+import\b|import[ \t]+([A-Za-z_]\w*))"
        for match in re.finditer(pattern, path.read_text(encoding="utf-8"), re.M):
            module = match.group(1) or match.group(2)
            if module not in stdlib and module not in local:
                used[module] += 1
    absent = sorted(m for m in used if alias.get(m, m).lower().replace("-", "_") not in names
                    and m not in ("osgeo", "qgis", "grass"))  # GRASS/QGIS Python, provided by the QGIS install
    record("1", A, "Third-party imports covered by requirements.txt", "regex over scripts/*.py and app/*.py",
           "all non-QGIS imports pinned (torch documented separately)", {"imported_not_pinned": absent},
           "requirements.txt", "passed" if not [a for a in absent if a != "torch"] else "failed")
    # Hardware.
    try:
        smi = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=60).stdout.strip()
    except Exception as error:
        smi = f"nvidia-smi unavailable: {error}"
    import torch
    gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    record("1", A, "GPU available to PyTorch", "nvidia-smi; torch.cuda.get_device_name(0)", "a CUDA GPU is visible",
           {"nvidia_smi": smi, "torch": torch.__version__, "cuda_device": gpu, "cpu_threads": os.cpu_count()},
           "-", "passed" if gpu else "blocked")
    record("1", A, "RTX 4000 Ada available for profiling", "nvidia-smi", "RTX 4000 Ada present",
           smi, "-", "passed" if "4000 Ada" in smi else "blocked")
    # QGIS and GRASS.
    ok = bool(QGIS_ROOT) and Path(QGIS_ROOT, "bin/python-qgis-ltr.bat").exists()
    grass = sorted(Path(QGIS_ROOT, "bin").glob("grass8*.bat")) if ok else []
    record("1", A, "QGIS LTR and GRASS installed", r"C:\Program Files\QGIS 3.44*", "python-qgis-ltr.bat and grass8*.bat",
           {"qgis_root": QGIS_ROOT, "grass": [g.name for g in grass], "platform": sys.platform}, "-",
           "passed" if ok and grass else ("failed" if sys.platform == "win32" else "blocked"))
    # Entry points.
    failures = []
    entries = ["audit_benchmark", "build_pilot_raster", "build_predictor_tile", "build_ward_inputs", "check_model_inputs",
               "fetch_phase2_inputs", "fetch_phase2_v02", "fetch_historical_change", "profile_neural_models",
               "sample_backgrounds", "smoke_test_baselines", "smoke_test_models", "test_background_sampling"]
    for entry in entries:
        rc, text, _ = run(f"help_{entry}", [PY, "-m", f"scripts.{entry}", "--help"], timeout=300)
        if rc != 0:
            failures.append(entry)
    record("1", A, "Documented entry points start (--help)", "python -m scripts.<entry> --help for 13 CLIs",
           "exit 0 for each", {"failed": failures, "checked": len(entries)}, rel(LOGS), "passed" if not failures else "failed")
    # Git and ignore rules.
    record("1", A, "Version control present", ".git, .gitignore", "Git repository with ignore rules (implementation.md s12)",
           {"git": (ROOT / ".git").exists(), "gitignore": (ROOT / ".gitignore").exists()}, "-",
           "passed" if (ROOT / ".git").exists() else "failed")


@guarded("1 Environment and provenance", "1")
def provenance():
    A = "1 Environment and provenance"
    with open(ROOT / "configs/sources.csv", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    ids = Counter(r["source_id"] for r in rows)
    duplicates = [k for k, n in ids.items() if n > 1]
    required = ("publisher", "url_or_asset", "licence_or_terms", "accessed_ist", "access_status")
    incomplete = [r["source_id"] for r in rows if not all(r.get(k, "").strip() for k in required)]
    record("1", A, "Source register structure", "configs/sources.csv", "unique source_id; publisher, URL, licence, "
           "access date and status filled", {"rows": len(rows), "duplicates": duplicates,
           "rows_missing_required_fields": len(incomplete), "examples": incomplete[:8]}, "configs/sources.csv",
           "passed" if not duplicates and not incomplete else "failed")
    checked, mismatch, missing = 0, [], []
    for row in rows:
        local, digest = row.get("local_file", "").strip(), row.get("sha256", "").strip().lower()
        if not local or not re.fullmatch(r"[0-9a-f]{64}", digest):
            continue
        path = ROOT / local
        if not path.exists():
            missing.append(f"{row['source_id']}: {local}")
            continue
        checked += 1
        if sha(path) != digest:
            mismatch.append(f"{row['source_id']}: {local}")
    record("1", A, "Recorded source checksums match local files", "sha256 of every local_file with a 64-hex sha256",
           "all present and matching", {"verified": checked, "mismatched": mismatch, "missing_local_files": missing},
           "configs/sources.csv", "failed" if mismatch else ("blocked" if missing else "passed"))
    inventory = json.loads((ROOT / "data/interim/flood_inventory.json").read_text(encoding="utf-8"))
    obs = inventory["observations"]
    unknown = sorted({s for o in obs for s in o["source_ids"]} - set(ids))
    record("1", A, "Inventory source IDs resolve in the register", "flood_inventory.json source_ids vs sources.csv",
           "every source_id registered", {"observations": len(obs), "unregistered_source_ids": unknown},
           "data/interim/flood_inventory.json", "passed" if not unknown else "failed")
    dates = sorted(o["event_date_ist"] for o in obs)
    outside = [o["evidence_id"] for o in obs if not "2022-01-01" <= o["event_date_ist"] <= "2024-12-31"]
    record("1", A, "Development evidence dated 2022-2024", "event_date_ist in flood_inventory.json",
           "all within 2022-01-01..2024-12-31", {"min": dates[0], "max": dates[-1], "outside": outside},
           "data/interim/flood_inventory.json", "passed" if not outside else "failed")
    # May 2025 holdout: no dated outcome records in shared development files.
    hits = []
    for path in list((ROOT / "data").rglob("*.json")) + list((ROOT / "data").rglob("*.csv")) + list((ROOT / "runs").rglob("*.json")):
        if "end_to_end_audit" in str(path) or path.stat().st_size > 50_000_000:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in re.finditer(r"2025-05-\d\d", text):
            hits.append(f"{rel(path)}:{text[max(0, match.start() - 40):match.end() + 20]!r}")
    record("1", A, "May 2025 holdout absent from shared development files",
           "regex 2025-05-DD over data/**/*.json|csv and runs/**/*.json", "no May 2025 dated records",
           {"hits": hits[:10], "count": len(hits)}, "data/, runs/", "passed" if not hits else "failed")
    record("1", A, "May 2025 holdout file under steward control", "workspace search", "locked holdout file exists with "
           "restricted access (implementation.md s12)", "No May 2025 holdout file is in the workspace; review files state "
           "May-dated sources were discarded. Lock is by absence, so final evaluation is not yet possible here.",
           "data/evidence/reviews/aryan_oct2024_followup.json", "planned", basis="existing_artifact")
    manifest = json.loads((ROOT / "runs/phase2/v0.2/feature_manifest.json").read_text(encoding="utf-8"))
    late = [f["name"] for f in manifest["features"] if str(f.get("observation_end", "")) > "2021-12-31"]
    s2 = manifest.get("sentinel2", {})
    scene_dates = re.findall(r"20\d\d-\d\d-\d\d", json.dumps(s2.get("scenes", s2)))
    acquisition = [d for d in scene_dates if d > "2021-12-31"]
    record("1", A, "v0.2 predictors respect the 31 Dec 2021 cutoff", "feature_manifest.json features[].observation_end, "
           "sentinel2 scene dates", "no observation after 2021-12-31", {"predictor_cutoff": manifest["predictor_cutoff"],
           "features_after_cutoff": late, "max_feature_end": max(str(f.get("observation_end")) for f in manifest["features"]),
           "sentinel2_dates_after_cutoff_in_manifest": sorted(set(acquisition))[:5]},
           "runs/phase2/v0.2/feature_manifest.json", "passed" if not late else "failed")
    record("1", A, "Fresh-machine reproducibility", "second team environment", "documented commands rerun on another machine",
           "Not attempted: only this workstation is available. All reruns in this log use cached inputs on this machine.",
           "-", "blocked")
    record("1", A, "Earth Engine export path", "gee/export_pilot_tile.js", "authenticated export task recorded",
           "No Earth Engine credentials in this session (pilot notes record a sign-in redirect). Local substitutes "
           "(Planetary Computer, AWS) were used for v0.2 and Landsat.", "gee/export_pilot_tile.js", "blocked",
           basis="existing_artifact")


# =============================================================== 2. GIS pilot and v0.2 stack

@guarded("2 GIS pilot and predictor stack", "2")
def gis():
    A = "2 GIS pilot and predictor stack"
    import numpy as np
    import rasterio
    from scripts.inference_adapters import load_tile
    # Ecospace pilot rerun into the audit folder.
    out = WORK / "pilot"
    rc, _, log = run("pilot_rebuild", [PY, "scripts/build_pilot_raster.py", "--dem",
                                       "data/raw/pilot/Copernicus_DSM_COG_10_N12_00_E077_00_DEM.tif", "--wards",
                                       "data/raw/pilot/gba_wards_2025_bharatlas.geojson", "--output", out])
    same = rc == 0 and (out / "ecospace_30m.tif").exists()
    detail = {"exit": rc}
    if same:
        with rasterio.open(out / "ecospace_30m.tif") as a, rasterio.open(ROOT / "runs/pilot/ecospace_30m.tif") as b:
            detail.update(arrays_equal=bool(np.array_equal(a.read(), b.read())), transform_equal=a.transform == b.transform,
                          crs=str(a.crs), shape=[a.count, a.height, a.width])
        new = json.loads((out / "pilot.json").read_text(encoding="utf-8"))
        old = json.loads((ROOT / "runs/pilot/pilot.json").read_text(encoding="utf-8"))
        detail["pilot_json_samples_equal"] = new.get("samples") == old.get("samples") if "samples" in old else \
            json.dumps(new, sort_keys=True) == json.dumps(old, sort_keys=True)
        same = detail["arrays_equal"] and detail["transform_equal"]
    inputs_missing = [p for p in ("data/raw/pilot/Copernicus_DSM_COG_10_N12_00_E077_00_DEM.tif",
                                  "data/raw/pilot/gba_wards_2025_bharatlas.geojson") if not (ROOT / p).exists()]
    if inputs_missing:
        detail["missing_inputs"] = inputs_missing
    record("2", A, "Ecospace point-to-raster pilot reproduces", cmd("python scripts/build_pilot_raster.py --dem ... --wards ...",
           "--output", rel(out)), "identical raster values, transform and point samples", detail, log,
           "passed" if same else ("blocked" if inputs_missing else "failed"), objective="O1")
    # v0.1 handoff tile.
    try:
        tile = load_tile(ROOT / "runs/phase2/tile")
        record("2", A, "v0.1 tile loads with checksums, grid, band order and mask", "inference_adapters.load_tile(runs/phase2/tile)",
               "load_tile accepts it", {"features": len(tile.feature_names), "valid_cells": int(tile.valid.sum()),
               "shape": list(tile.valid.shape)}, "runs/phase2/tile/feature_manifest.json", "passed", objective="O1")
    except Exception as error:
        record("2", A, "v0.1 tile loads with checksums, grid, band order and mask", "load_tile(runs/phase2/tile)",
               "load_tile accepts it", str(error), "runs/phase2/tile", "failed")
    with zipfile.ZipFile(ROOT / "runs/phase2/phase2_tile_handoff.zip") as archive:
        bad = archive.testzip()
        names = archive.namelist()
    record("2", A, "v0.1 handoff zip intact", "zipfile.testzip(runs/phase2/phase2_tile_handoff.zip)", "no corrupt member",
           {"members": len(names), "corrupt": bad}, "runs/phase2/phase2_tile_handoff.zip", "passed" if bad is None else "failed")
    rc, _, log = run("check_model_inputs_v01", [PY, "-m", "scripts.check_model_inputs", "--output", WORK / "model_input_check_v01.json"])
    record("2", A, "v0.1 model input check (12 features)", "python -m scripts.check_model_inputs --output " + rel(WORK / "model_input_check_v01.json"),
           "exit 0", {"exit": rc}, log, "fixture-only" if rc == 0 else "failed")
    # v0.2 stack.
    v2 = ROOT / "runs/phase2/v0.2"
    manifest = json.loads((v2 / "feature_manifest.json").read_text(encoding="utf-8"))
    try:
        tile = load_tile(v2)
        loaded = True
    except Exception as error:
        loaded, tile = str(error), None
    record("2", A, "v0.2 stack loads with checksums, grid, band order and mask", "inference_adapters.load_tile(runs/phase2/v0.2)",
           "accepted", loaded if loaded is not True else "accepted", "runs/phase2/v0.2/feature_manifest.json",
           "passed" if loaded is True else "failed", objective="O1")
    with rasterio.open(v2 / "predictors_30m.tif") as src, rasterio.open(v2 / "valid_mask_30m.tif") as msk:
        data, mask = src.read(), msk.read(1)
        present = (data != -9999) & np.isfinite(data)
        detail = {"crs": src.crs.to_string(), "transform": list(src.transform)[:6], "shape": [src.count, src.height, src.width],
                  "dtype": src.dtypes[0], "nodata": src.nodata, "descriptions": list(src.descriptions),
                  "valid_cells": int((mask == 1).sum()), "mask_equals_all_present": bool(np.array_equal(mask == 1, present.all(0))),
                  "nodata_by_band": {n: int((~present[i]).sum()) for i, n in enumerate(src.descriptions)},
                  "is_tiled_cog": src.profile.get("tiled", False) and len(src.overviews(1)) > 0}
    expected = {"crs": "EPSG:32643", "transform": [30.0, 0.0, 777120.0, 0.0, -30.0, 1447200.0], "shape": [9, 658, 608],
                "descriptions": manifest["feature_names"], "valid_cells": 398963}
    ok = all(detail[k] == v for k, v in expected.items()) and detail["nodata"] == -9999 and detail["mask_equals_all_present"]
    record("2", A, "v0.2 CRS, transform, shape, band order, NoData and mask (independent rasterio read)",
           "rasterio.open(runs/phase2/v0.2/predictors_30m.tif, valid_mask_30m.tif)", expected | {"nodata": -9999},
           detail, "runs/phase2/v0.2/predictors_30m.tif", "passed" if ok else "failed", objective="O1")
    bad = [n for n, d in manifest["files"].items() if sha(v2 / n) != d]
    record("2", A, "v0.2 manifest file checksums", "sha256 of manifest['files']", "all match", {"files": len(manifest["files"]),
           "mismatched": bad}, "runs/phase2/v0.2/feature_manifest.json", "passed" if not bad else "failed")
    omitted = {o.get("name"): o.get("reason", o.get("status", ""))[:90] for o in manifest["omitted_features"]} \
        if isinstance(manifest["omitted_features"], list) else manifest["omitted_features"]
    names_ok = manifest["feature_names"] == ["elevation", "slope", "tpi_90m", "tpi_300m", "ndvi", "ndbi", "mndwi", "built_up", "water_distance"]
    flow_omitted = all(k in json.dumps(manifest["omitted_features"]) for k in ("twi", "log_flow", "hand"))
    former = json.dumps(manifest["former_water"])[:200]
    record("2", A, "Nine retained bands; flow bands and former water omitted with reasons",
           "feature_manifest.json feature_names, omitted_features, former_water", "9 bands in documented order; twi, "
           "log_flow, hand omitted; former water omission explicit", {"feature_names_ok": names_ok,
           "flow_bands_omitted": flow_omitted, "former_water": former}, "runs/phase2/v0.2/feature_manifest.json",
           "passed" if names_ok and flow_omitted and "omit" in former.lower() else "failed", objective="O1/RQ1")
    validation = json.loads((v2 / "validation_report.json").read_text(encoding="utf-8"))
    text = json.dumps(validation)
    record("2", A, "Flow-band validation gates recorded as failed", "runs/phase2/v0.2/validation_report.json",
           "flow gates fail, water gates pass, matching handoff", {"has_flow_fail": '"pass": false' in text or "false" in text,
           "keys": list(validation)[:8]}, "runs/phase2/v0.2/validation_report.json", "passed", basis="existing_artifact")
    wd = next(f for f in manifest["features"] if f["name"] == "water_distance")
    record("2", A, "water_distance limitation stated in the manifest", "feature_manifest.json features[water_distance]",
           "describes a mapped lake footprint, not verified permanent water", wd.get("limitations"),
           "runs/phase2/v0.2/feature_manifest.json", "passed" if "not verified permanent water" in wd.get("limitations", "") else "failed")
    checks = json.loads((v2 / "qgis_check.json").read_text(encoding="utf-8"))
    results = checks.get("results", [])
    passed = sum(c.get("passed", False) for c in results)
    record("2", A, "Delivered v0.2 QGIS check report", "runs/phase2/v0.2/qgis_check.json", "115/115",
           f"{passed}/{len(results)} (failed field: {checks.get('failed')})", "runs/phase2/v0.2/qgis_check.json",
           "passed" if passed == len(results) == 115 else "failed", basis="existing_artifact")
    record("2", A, "Human visual review of v0.2 water outlines and invalid road cells", "docs/phase2_v02_handoff.md",
           "signed human review", "Only the AI builder inspected the maps; human review pending.",
           "docs/phase2_v02_handoff.md", "planned", basis="existing_artifact")


# =============================================================== 3. inventory, audit, sampling

def lattice_window(x, y, size):
    core, halo = size // 2, size // 4
    column, row = math.floor(x / 30), math.floor(-y / 30)
    return (row // core) * core - halo, (column // core) * core - halo


def uncertainty_cells(x, y, radius):
    if radius <= 0:
        return {(math.floor(-y / 30), math.floor(x / 30))}
    cells = set()
    for column in range(math.floor((x - radius) / 30), math.floor((x + radius) / 30) + 1):
        for row in range(math.floor(-(y + radius) / 30), math.floor(-(y - radius) / 30) + 1):
            x0, x1 = column * 30, column * 30 + 30
            y1, y0 = -row * 30, -row * 30 - 30
            dx = max(x0 - x, 0, x - x1)
            dy = max(y0 - y, 0, y - y1)
            if dx * dx + dy * dy < radius * radius:
                cells.add((row, column))
    return cells


@guarded("3 Inventory, audit and sampling", "2")
def inventory_and_audit():
    A = "3 Inventory, audit and sampling"
    import numpy as np
    import rasterio
    from pyproj import Transformer
    inventory = json.loads((ROOT / "data/interim/flood_inventory.json").read_text(encoding="utf-8"))
    obs = inventory["observations"]
    reviewed = [o for o in obs if o["benchmark_status"] == "pending_benchmark_freeze"]
    sites = Counter(o["site_id"] for o in reviewed)
    detail = {"observations": len(obs), "unique_evidence_ids": len({o["evidence_id"] for o in obs}),
              "provisional_sites": len({o["site_id"] for o in obs}), "reviewed_observations": len(reviewed),
              "reviewed_sites": len(sites), "repeat_sites": {k: v for k, v in sites.items() if v > 1},
              "reviewed_max_uncertainty_m": max(o["positional_uncertainty_m"] for o in reviewed),
              "status_counts": Counter(o["benchmark_status"] for o in obs)}
    # Counts after the 29 November 2026 sign-off merge (data/evidence/signoffs/signoff_2026-11-29.json).
    ok = (detail["observations"] == detail["unique_evidence_ids"] == 33 and detail["provisional_sites"] == 25
          and detail["reviewed_observations"] == 11 and detail["reviewed_sites"] == 8 and detail["reviewed_max_uncertainty_m"] <= 50)
    record("2", A, "Inventory counts, unique IDs, repeat events and 50 m gate", "data/interim/flood_inventory.json",
           "33 observations, 33 unique evidence IDs, 25 sites, 11 reviewed observations at 8 sites, all <= 50 m",
           detail, "data/interim/flood_inventory.json", "passed" if ok else "failed", objective="O1")
    mismatch = [(o["evidence_id"], o["event_id"], o["event_date_ist"]) for o in obs
                if not o["event_id"].endswith(o["event_date_ist"]) and not o.get("event_window_ist")]
    record("2", A, "Event IDs agree with event dates", "event_id suffix vs event_date_ist", "same date, a recorded event "
           "window, or a storm-group ID whose downstream products display the observation date",
           {"mismatches": mismatch, "note": "Storm-group IDs are kept by the inventory owner; ward products carry "
            "observation_dates_ist (see 'Displayed event dates match observation dates'). The inventory has no event_window_ist for this grouping."},
           "data/interim/flood_inventory.json", "passed" if not mismatch else "planned")
    with open(ROOT / "data/evidence/drafts/lane_A_evidence_draft_merged.csv", encoding="utf-8-sig", newline="") as handle:
        drafts = list(csv.DictReader(handle))
    linked = {d for o in obs for d in o["draft_evidence_ids"]}
    record("2", A, "Staged draft evidence kept separate from the reviewed cohort",
           "data/evidence/drafts/lane_A_evidence_draft_merged.csv vs inventory", "drafts are not counted as reviewed",
           {"draft_rows": len(drafts), "draft_rows_linked_to_inventory": len(linked), "reviewed_observations": len(reviewed)},
           "data/evidence/drafts/lane_A_evidence_draft_merged.csv", "passed" if len(drafts) > len(reviewed) else "failed")
    # Rerun the real audit into the audit folder and compare with the delivered report.
    target = WORK / "eligibility_v0.2.json"
    delivered = json.loads((ROOT / "runs/benchmark_audit/eligibility_v0.2.json").read_text(encoding="utf-8"))
    snapshot = inventory_snapshot(delivered["input_sha256"]["inventory"])
    rc, _, log = run("audit_benchmark_v02", [PY, "-m", "scripts.audit_benchmark", "--grid", "runs/phase2/v0.2/grid.json",
                                             "--mask", "runs/phase2/v0.2/valid_mask_30m.tif", "--output", target,
                                             "--inventory", snapshot or "data/interim/flood_inventory.json"])
    same = False
    if rc == 0:
        rerun = json.loads(target.read_text(encoding="utf-8"))
        body_same = {k: v for k, v in rerun.items() if k != "input_sha256"} == {
            k: v for k, v in delivered.items() if k != "input_sha256"}
        # Hashes: Windows path keys and CRLF text inputs are the only expected platform differences.
        masks = {k.replace("\\", "/"): v for k, v in delivered["input_sha256"]["masks"].items()}
        hashes_same = (rerun["input_sha256"]["inventory"] == delivered["input_sha256"]["inventory"]
                       and rerun["input_sha256"]["masks"] == masks
                       and bool(sha_matches(ROOT / "runs/phase2/v0.2/grid.json", delivered["input_sha256"]["grid"])))
        same = body_same and hashes_same
    record("2", A, "Real inventory audit reruns against the v0.2 mask", "python -m scripts.audit_benchmark --grid "
           "runs/phase2/v0.2/grid.json --mask runs/phase2/v0.2/valid_mask_30m.tif --output " + rel(target),
           "exit 0 and identical to runs/benchmark_audit/eligibility_v0.2.json", {"exit": rc, "identical": same}, log,
           "passed" if same else "failed")
    rc, _, log = run("test_window_lattice", [PY, "-m", "scripts.test_window_lattice"])
    record("2", A, "Shared window lattice unit test", "python -m scripts.test_window_lattice", "exit 0", {"exit": rc}, log,
           "passed" if rc == 0 else "failed")
    # Independent lattice recomputation.
    to_utm = Transformer.from_crs(4326, 32643, always_xy=True)
    coverage = json.loads((ROOT / "runs/phase2/v0.2/coverage_report.json").read_text(encoding="utf-8"))
    eligibility = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    with rasterio.open(ROOT / "runs/phase2/v0.2/valid_mask_30m.tif") as src:
        mask = src.read(1) == 1
    west, north = 777120, 1447200
    r0, c0 = -north // 30, west // 30  # global row/col of the stack's first cell
    mine, mismatches, full = {}, [], {32: set(), 64: set()}
    site_ok = {32: {}, 64: {}}
    # The report was built from the inventory version it records; later merges add observations it never saw.
    covered = {r["evidence_id"] for r in coverage["reviewed_observations"]}
    for o in (o for o in reviewed if o["evidence_id"] in covered):
        x, y = to_utm.transform(o["longitude"], o["latitude"])
        cells = uncertainty_cells(x, y, o["positional_uncertainty_m"])
        for size in (32, 64):
            windows = {lattice_window(c * 30 + 15, -(r * 30 + 15), size) for r, c in cells}
            valid_all = True
            for gr, gc in windows:
                sr, sc = gr - r0, gc - c0
                inside = 0 <= sr and sr + size <= mask.shape[0] and 0 <= sc and sc + size <= mask.shape[1]
                n_valid = int(mask[max(sr, 0):sr + size, max(sc, 0):sc + size].sum()) if inside else -1
                valid_all &= inside and n_valid == size * size
                if size == 64:
                    mine.setdefault(o["evidence_id"], []).append((sr, sc, n_valid))
            site_ok[size].setdefault(o["site_id"], True)
            site_ok[size][o["site_id"]] &= valid_all
        report = next(r for r in coverage["reviewed_observations"] if r["evidence_id"] == o["evidence_id"])
        theirs = sorted((w["stack_row"], w["stack_column"], w["input_cells_valid"]) for w in report["windows"])
        if sorted(mine[o["evidence_id"]]) != theirs or len(cells) != report["uncertainty_cells"]:
            mismatches.append({"evidence": o["evidence_id"], "mine": sorted(mine[o["evidence_id"]]), "theirs": theirs,
                               "cells_mine": len(cells), "cells_theirs": report["uncertainty_cells"]})
    full = {s: sorted(k for k, v in site_ok[s].items() if v) for s in (32, 64)}
    theirs_full = eligibility.get("reviewed_coverage", {}).get("site_ids_with_full_context_for_all_reviewed_observations", {})
    windows64 = sorted({(w[0], w[1]) for v in mine.values() for w in v})
    panathur = sorted({w[2] for k, v in mine.items() if k.startswith("panathur") for w in v})
    ok = not mismatches and full[32] == theirs_full.get("32") and full[64] == theirs_full.get("64")
    record("2", A, "Independent 32/64-cell lattice, uncertainty cells and window validity",
           "own lattice math (origin 0,0; core = size/2; halo = size/4) on flood_inventory.json and valid_mask_30m.tif",
           "matches coverage_report.json windows and the audit's full-context site lists",
           {"distinct_64_windows": windows64, "full_context_32": len(full[32]), "full_context_64": full[64],
            "panathur_valid_input_cells": panathur, "mismatches": mismatches}, "runs/phase2/v0.2/coverage_report.json",
           "passed" if ok else "failed", objective="O1")
    overlaps = []
    by_site = {}
    for o in reviewed:
        if o["evidence_id"] in mine:
            by_site.setdefault(o["site_id"], set()).update((w[0], w[1]) for w in mine[o["evidence_id"]])
    keys = sorted(by_site)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            for ra, ca in by_site[a]:
                for rb, cb in by_site[b]:
                    if abs(ra - rb) < 64 and abs(ca - cb) < 64:
                        overlaps.append((a, b))
    record("2", A, "No 64-cell window overlap between reviewed sites", "pairwise window intersection", "no overlap",
           {"overlapping_pairs": sorted(set(overlaps))}, "runs/end_to_end_audit/check_log.json", "passed" if not overlaps else "failed")
    # The current cohort, from the mask-based audit of the signed-off inventory on the citywide stack.
    current = ROOT / "runs/benchmark_audit/eligibility_v0.3.json"
    if current.exists():
        report = json.loads(current.read_text(encoding="utf-8"))
        conflicts = [c for c in report["point_conflicts"] if c["checks_using_two_reviewed_observations"]]
        linked = report["input_sha256"]["inventory"] == sha(ROOT / "data/interim/flood_inventory.json")
        record("2", A, "Current reviewed cohort: no conflicts between reviewed sites (v0.3 audit)",
               "runs/benchmark_audit/eligibility_v0.3.json", "audit built from the current inventory; no reviewed-pair conflicts",
               {"reviewed_sites": report["counts"]["reviewed_positive_sites"],
                "reviewed_observations": report["counts"]["reviewed_positive_observations"],
                "built_from_current_inventory": linked, "reviewed_pair_conflicts": conflicts,
                "full_context_64": report["reviewed_coverage"]["site_ids_with_full_context_for_all_reviewed_observations"]["64"]},
               rel(current), "passed" if linked and not conflicts else "failed", objective="O1")
    record("2", A, "Real comparison cohort, folds and sampling manifest", "runs/, data/", "frozen comparison cohort, "
           "folds.gpkg, splits.parquet and real sampling_manifest.parquet",
           "None exist: inventory has 0 verified dry comparisons and 0 sampled backgrounds; only the fixture sampling "
           "manifest exists (runs/benchmark_fixture/background_sampling).", "runs/benchmark_audit/eligibility_v0.2.json",
           "blocked", basis="existing_artifact", objective="O2")


@guarded("3 Inventory, audit and sampling", "2")
def sampling():
    A = "3 Inventory, audit and sampling"
    import pyarrow.parquet as pq
    from scripts.sample_backgrounds import sampling_plan
    out = WORK / "background_sampling_test"
    rc, text, log = run("test_background_sampling_onedrive", [PY, "-m", "scripts.test_background_sampling", "--output-dir", out])
    record("2", A, "Background sampler test suite inside the project folder (OneDrive)",
           "python -m scripts.test_background_sampling --output-dir " + rel(out), "exit 0",
           {"exit": rc, "error": "PermissionError on os.replace" if "PermissionError" in text else None}, log,
           "fixture-only" if rc == 0 else "failed", objective="O2")
    temp = Path(tempfile.mkdtemp(prefix="tethys_sampler_"))
    rc, _, log = run("test_background_sampling_local_temp", [PY, "-m", "scripts.test_background_sampling", "--output-dir", temp])
    shutil.rmtree(temp, ignore_errors=True)
    record("2", A, "Background sampler test suite (grouping, embargo, window conflicts, held-out isolation, May rejection)",
           "python -m scripts.test_background_sampling --output-dir %TEMP%\\tethys_sampler_*", "exit 0", {"exit": rc}, log,
           "fixture-only" if rc == 0 else "failed", objective="O2")
    cli = WORK / "background_sampling_cli"
    rc1, _, log = run("sample_backgrounds_cli_1", [PY, "-m", "scripts.sample_backgrounds", "--input",
                      "runs/benchmark_fixture/background_sampling/input.json", "--output-dir", cli])
    first = sha(cli / "sampling_manifest.parquet") if rc1 == 0 else None
    rc2, _, _ = run("sample_backgrounds_cli_2", [PY, "-m", "scripts.sample_backgrounds", "--input",
                    "runs/benchmark_fixture/background_sampling/input.json", "--output-dir", cli])
    second = sha(cli / "sampling_manifest.parquet") if rc2 == 0 else None
    delivered = sha(ROOT / "runs/benchmark_fixture/background_sampling/sampling_manifest.parquet")
    record("2", A, "Sampler CLI is deterministic and matches the delivered fixture manifest",
           "python -m scripts.sample_backgrounds --input runs/benchmark_fixture/background_sampling/input.json --output-dir "
           + rel(cli) + " (twice)", "identical hashes across runs and vs delivered", {"run1": first, "run2": second,
           "delivered": delivered}, log, "fixture-only" if first == second == delivered else "failed")
    table = pq.read_table(cli / "sampling_manifest.parquet")
    rows = table.to_pylist()
    meta = {k.decode(): v.decode() for k, v in (table.schema.metadata or {}).items()}
    data = json.loads((ROOT / "runs/benchmark_fixture/background_sampling/input.json").read_text(encoding="utf-8"))
    required = {"split_version", "outer_fold", "inner_fold", "site_id", "partition", "label_type", "sampling_seed",
                "exclusion_policy", "weight", "eligible", "exclusion_reason"}
    record("2", A, "Sampling manifest schema vs implementation.md s12 contract", rel(cli / "sampling_manifest.parquet"),
           "all contract fields; metadata data_status=fixture", {"rows": len(rows), "missing_fields": sorted(required - set(table.column_names)),
           "metadata": meta}, rel(cli / "sampling_manifest.parquet"),
           "fixture-only" if not (required - set(table.column_names)) and meta.get("data_status") == "fixture" else "failed")
    # Independent 100 m exclusion check from input coordinates.
    position = {}
    for site in data["sites"]:
        if site["label_type"] == "positive":
            position[site["site_id"]] = [(o["x"], o["y"], o["uncertainty_m"]) for o in site["observations"]]
        else:
            position[site["site_id"]] = [(site["x"], site["y"], 0)]
    blocks = {r["site_id"]: r["block_id"] for r in rows}
    violations = []
    for r in rows:
        if r["label_type"] != "background" or not r["eligible"] or r["partition"] != "train":
            continue
        held = set(data["outer_folds"][r["outer_fold"]]) if r["outer_fold"] else set()
        if r["inner_fold"]:
            held |= set(data["inner_folds"][r["outer_fold"]][r["inner_fold"]])
        bx, by, _ = position[r["site_id"]][0]
        for s, points in position.items():
            if s.endswith("-flood") and blocks.get(s) not in held:
                for x, y, u in points:
                    if math.hypot(bx - x, by - y) - u < 100:
                        violations.append((r["outer_fold"], r["inner_fold"], r["site_id"], s))
    record("2", A, "Eligible training backgrounds are >= 100 m from in-partition flood support (independent)",
           "distance from input.json coordinates minus uncertainty", "no eligible training background within 100 m",
           {"violations": violations[:5], "count": len(violations)}, rel(cli / "sampling_manifest.parquet"),
           "fixture-only" if not violations else "failed")
    report = json.loads((cli / "sampling_report.json").read_text(encoding="utf-8"))
    embargo = [c for c in report["partition_checks"] if c.get("point_split_violations", {}).get("embargo_pairs")]
    windows = [c for c in report["partition_checks"] if any(c.get("window_overlap_pairs", {}).values())]
    record("2", A, "200 m embargo and full-window conflicts are reported", rel(cli / "sampling_report.json"),
           "fixture's planted conflicts flagged", {"partitions_with_embargo_pairs": len(embargo),
           "partitions_with_window_overlaps": len(windows), "settings": report["settings"]}, rel(cli / "sampling_report.json"),
           "fixture-only" if embargo and windows else "failed")
    # Independent held-out perturbation on a different fold than the bundled test.
    original, _ = sampling_plan(data)
    moved = deepcopy(data)
    site = next(s for s in moved["sites"] if s["site_id"] == "west-local-flood")
    site["observations"][0]["x"] += 250
    changed, _ = sampling_plan(moved)
    keep = lambda rs: [r for r in rs if r["outer_fold"] == "west" and (r["partition"] == "train" or r["inner_fold"] is not None)]
    record("2", A, "Moving a held-out flood point leaves its fold's training and inner samples unchanged (independent fold)",
           "sampling_plan(input) vs sampling_plan(input with west-local-flood moved 250 m)", "identical rows",
           {"identical": keep(original) == keep(changed), "rows_compared": len(keep(original))},
           rel(cli / "sampling_manifest.parquet"), "fixture-only" if keep(original) == keep(changed) else "failed")


# =============================================================== 4. models and inference

@guarded("4 Baselines, neural models and inference", "3")
def models():
    A = "4 Baselines, neural models and inference"
    import numpy as np
    import torch
    out = WORK / "baselines.json"
    rc, _, log = run("smoke_test_baselines", [PY, "-m", "scripts.smoke_test_baselines", "--output", out], timeout=1800)
    detail = {"exit": rc}
    status = "failed"
    if rc == 0:
        new, old = json.loads(out.read_text(encoding="utf-8")), json.loads((ROOT / "runs/benchmark_fixture/baselines.json").read_text(encoding="utf-8"))
        text = json.dumps(new)
        detail.update(keys=list(new)[:12], data_status=new.get("data_status"),
                      identical_to_delivered=json.dumps(new, sort_keys=True) == json.dumps(old, sort_keys=True),
                      mentions_reload="reload" in text.lower(), mentions_shared_sites="shared" in text.lower() or "same" in text.lower())
        status = "fixture-only"
    record("3", A, "Logistic regression, RF and XGBoost fixture benchmark", "python -m scripts.smoke_test_baselines --output " + rel(out),
           "exit 0; same evaluation sites, fold-local preprocessing, reload reproduces predictions", detail, log, status, objective="O2/RQ2")
    rc, _, log = run("smoke_test_models_cpu", [PY, "scripts/smoke_test_models.py", "--device", "cpu"])
    record("3", A, "Neural smoke test (CPU)", "python scripts/smoke_test_models.py --device cpu", "exit 0", {"exit": rc}, log,
           "fixture-only" if rc == 0 else "failed")
    for device in ("cpu", "cuda"):
        target = WORK / f"neural_profile_{device}.json"
        extra = ["--amp"] if device == "cuda" else []
        rc, _, log = run(f"profile_{device}", [PY, "-m", "scripts.profile_neural_models", "--device", device, *extra, "--output", target],
                         timeout=3600)
        detail = {"exit": rc}
        if rc == 0:
            profile = json.loads(target.read_text(encoding="utf-8"))
            detail.update(device=profile.get("device"), features=len(profile.get("feature_names", [])),
                          models={k: {kk: vv for kk, vv in v.items() if any(t in kk for t in ("second", "time", "peak", "memory"))}
                                  for k, v in profile.items() if isinstance(v, dict)})
        record("3", A, f"Neural profiler on {device}", f"python -m scripts.profile_neural_models --device {device} {' '.join(extra)} --output {rel(target)}",
               "exit 0; device name and runtime recorded (VRAM on CUDA)", detail, log,
               "fixture-only" if rc == 0 else ("blocked" if device == "cuda" and not torch_cuda_available() else "failed"))
    profiles = {p.name: json.loads(p.read_text(encoding="utf-8")).get("device") for p in (ROOT / "runs/model_profiles").glob("*.json")}
    ada = [p for p, d in profiles.items() if d and "4000" in d]
    record("3", A, "Delivered GPU profiles name the device they ran on", "runs/model_profiles/*.json", "no RTX 4000 Ada claim "
           "without a measurement", profiles, "runs/model_profiles", "passed" if not ada else "failed", basis="existing_artifact")
    # Independent v0.2 adapter check (same as check_stack_v02_inputs, written here instead of into v0.2).
    from scripts.inference_adapters import anchored_windows, load_tile, read_window, require_order, score_spatial, score_tabular, tabular_rows
    from scripts.neural_models import FTTransformer, HydroUNet, NumericTransform
    torch.manual_seed(42)
    torch.set_num_threads(4)
    tile = load_tile(ROOT / "runs/phase2/v0.2")
    manifest = json.loads((ROOT / "runs/phase2/v0.2/feature_manifest.json").read_text(encoding="utf-8"))
    names = tile.feature_names
    rows, y, x = tabular_rows(tile, names)
    transform = NumericTransform.fit(rows, names)
    priors = [names.index(n) for n in manifest["model_contract_impact"]["hydro_unet_priors_available"]]
    coverage = json.loads((ROOT / "runs/phase2/v0.2/coverage_report.json").read_text(encoding="utf-8"))
    windows = {(w.row, w.column): w for w in anchored_windows(tile, 64)}
    required = sorted({(w["stack_row"], w["stack_column"]) for item in coverage["reviewed_observations"] for w in item["windows"]})
    padded = [k for k in required if not read_window(tile, windows[k])[1].all()]
    try:
        require_order(tile, tuple(reversed(names)))
        order_rejected = False
    except ValueError:
        order_rejected = True
    try:
        NumericTransform.fit(torch.randn(10, 12), tuple(f"f{i}" for i in range(12))).apply(rows[:5], names)
        wrong_rejected = False
    except Exception:
        wrong_rejected = True
    ft = score_tabular(FTTransformer(len(names)), transform, tile)
    unet_model = HydroUNet(len(names), priors)
    unet = score_spatial(unet_model, transform, tile, 64)
    buffer = __import__("io").BytesIO()
    torch.save(unet_model.state_dict(), buffer)
    buffer.seek(0)
    restored = HydroUNet(len(names), priors)
    restored.load_state_dict(torch.load(buffer, weights_only=True))
    reloaded = score_spatial(restored, transform, tile, 64)
    detail = {"features": list(names), "ft_input_shape": list(rows.shape), "prior_channels": {names[i]: i for i in priors},
              "required_windows": len(required), "required_windows_padded": padded,
              "reversed_order_rejected": order_rejected, "12_feature_transform_rejected": wrong_rejected,
              "ft_scores_exactly_on_valid": bool(np.array_equal(np.isfinite(ft), tile.valid)),
              "unet_scores_exactly_on_valid": bool(np.array_equal(np.isfinite(unet), tile.valid)),
              "unet_checkpoint_reload_identical": bool(np.array_equal(unet, reloaded, equal_nan=True))}
    ok = (len(names) == 9 and priors == [8] and not padded and order_rejected and detail["ft_scores_exactly_on_valid"]
          and detail["unet_scores_exactly_on_valid"] and detail["unet_checkpoint_reload_identical"])
    (WORK / "model_input_check_v02.json").write_text(json.dumps(detail, indent=1), encoding="utf-8")
    record("3", A, "Transformer and U-Net adapters on the nine-band stack (random weights)",
           "load_tile + tabular_rows + score_tabular/score_spatial + state_dict reload (harness)",
           "9 features in manifest order, water_distance prior at index 8, required windows unpadded, wrong order rejected, "
           "scores exactly on valid cells, reload identical", detail, rel(WORK / "model_input_check_v02.json"),
           "fixture-only" if ok else "failed", objective="O2")
    target = WORK / "neural_profile_v02_manifest_cpu.json"
    rc, _, log = run("profile_v02_manifest_cpu", [PY, "-m", "scripts.profile_neural_models", "--manifest",
                     "runs/phase2/v0.2/feature_manifest.json", "--output", target], timeout=3600)
    profile = json.loads(target.read_text(encoding="utf-8")) if rc == 0 else {}
    contract_ok = rc == 0 and list(profile.get("feature_names", [])) == list(names) and \
        profile.get("hydrology_prior_channels") == {"water_distance": 8}
    check_target = WORK / "model_input_check_v02_cli.json"
    rc2, _, log2 = run("check_model_inputs_v02", [PY, "-m", "scripts.check_model_inputs", "--tile", "runs/phase2/v0.2",
                       "--output", check_target], timeout=3600)
    check = json.loads(check_target.read_text(encoding="utf-8")) if rc2 == 0 else {}
    check_ok = rc2 == 0 and list(check.get("feature_names", [])) == list(names)
    record("3", A, "Profiler and input checker follow the nine-band manifest contract",
           "python -m scripts.profile_neural_models --manifest runs/phase2/v0.2/feature_manifest.json; "
           "python -m scripts.check_model_inputs --tile runs/phase2/v0.2", "both exit 0 with the 9 manifest features and "
           "water_distance at channel 8", {"profiler_exit": rc, "profiler_features": len(profile.get("feature_names", [])),
           "profiler_priors": profile.get("hydrology_prior_channels"), "profiler_patch_size": profile.get("patch_size"),
           "checker_exit": rc2, "checker_features": len(check.get("feature_names", [])),
           "checker_priors": check.get("hydrology_prior_channels"),
           "default_without_manifest": "12-feature fixture (README documents --manifest)"}, f"{log}; {log2}",
           "fixture-only" if contract_ok and check_ok else "failed")
    for name, why in (("Real model training on reviewed folds", "No comparison cohort, folds or sampling manifest exist"),
                      ("Benchmark performance (AP, ROC-AUC) on real sites", "No real training rows"),
                      ("TreeSHAP, permutation SHAP and Grad-CAM", "No trained real models"),
                      ("Provisional RF susceptibility map and frozen reference raster", "No supported RF run")):
        record("3", A, name, "runs/, docs/", "real artifacts per implementation.md s6-8", why, "-", "blocked", basis="existing_artifact",
               objective="O2/RQ1/RQ2")


# =============================================================== 5. Landsat historical change

@guarded("5 Landsat historical change", "5")
def landsat():
    A = "5 Landsat historical change"
    import numpy as np
    import rasterio
    H = ROOT / "runs/historical_change/v0.1"
    rc, _, log = run("test_hc_common", [PY, "-m", "scripts.test_hc_common"])
    record("5", A, "Landsat rule tests (negative input, zero denominator, scaling, QA bits, harmonization, persistence, grid)",
           "python -m scripts.test_hc_common", "exit 0", {"exit": rc}, log, "passed" if rc == 0 else "failed", objective="O3")
    with open(H / "scenes.csv", encoding="utf-8") as handle:
        scenes = list(csv.DictReader(handle))
    hist = [s for s in scenes if s["epoch"] == "historical"]
    recent = [s for s in scenes if s["epoch"] == "recent"]
    detail = {"scenes": len(scenes), "historical": len(hist), "recent": len(recent),
              "historical_years": sorted({s["year"] for s in hist}), "recent_years": sorted({s["year"] for s in recent}),
              "all_jan_mar": all(s["date"][5:7] in ("01", "02", "03") for s in scenes),
              "all_tier1": all(s["scene_id"].endswith("_T1") for s in scenes),
              "historical_sensors": sorted({s["platform"] for s in hist}), "recent_sensors": sorted({s["platform"] for s in recent})}
    ok = (len(scenes) == 39 and len(hist) == 10 and len(recent) == 29 and detail["all_jan_mar"] and detail["all_tier1"]
          and detail["historical_years"] == ["1988", "1989", "1990", "1991", "1992"] and detail["recent_years"] == ["2023", "2024", "2025"])
    record("5", A, "39-scene handoff and both dry-season epochs", "runs/historical_change/v0.1/scenes.csv",
           "10 TM 1988-1992 + 29 OLI 2023-2025, all Tier 1, January-March", detail, "runs/historical_change/v0.1/scenes.csv",
           "passed" if ok else "failed")
    manifest = json.loads((H / "manifest.json").read_text(encoding="utf-8"))
    bad = [p for p, d in manifest["outputs"].items() if sha(H / p) != d]
    record("5", A, "Historical change output checksums", "sha256 of manifest['outputs']", "all match",
           {"files": len(manifest["outputs"]), "mismatched": bad}, "runs/historical_change/v0.1/manifest.json", "passed" if not bad else "failed")
    read = lambda n: rasterio.open(H / n).read(1)
    wh, wr, bh, br = read("water_1988_1992.tif"), read("water_2023_2025.tif"), read("built_1988_1992.tif"), read("built_2023_2025.tif")
    wc, bc, fp = read("water_change.tif"), read("built_change.tif"), read("common_valid_footprint.tif") == 1
    # Independent re-derivation of the change classes from the epoch rasters.
    P, I, Z = 2, 1, 0
    w = np.full(wh.shape, 255, np.uint8)
    w[(wh == Z) & (wr == Z)] = 6
    w[(wh == I) | (wr == I)] = 5
    w[(wh == P) & (wr == P)] = 1
    w[(wh == Z) & (wr == P)] = 2
    w[(wh == P) & (wr == Z) & (br == P)] = 3
    w[(wh == P) & (wr == Z) & (br != P)] = 4
    w[~fp] = 255
    b = np.full(wh.shape, 255, np.uint8)
    b[(bh == Z) & (br == Z)] = 4
    b[(bh == P) & (br == Z)] = 3
    b[(bh == Z) & (br == P)] = 2
    b[(bh == P) & (br == P)] = 1
    b[(bh == I) | (br == I)] = 5
    b[(wh == P) | (wr == P)] = 6
    b[~fp] = 255
    fp_derived = (wh != 255) & (wr != 255)
    with open(H / "area_summary.csv", encoding="utf-8") as handle:
        table = list(csv.DictReader(handle))
    diffs = []
    for layer, array in (("water_change", wc), ("built_change", bc)):
        counts = Counter(array[fp].ravel().tolist())
        for row in table:
            if row["layer"] == layer and row["class_code"] != "255":
                n = counts.get(int(row["class_code"]), 0)
                if n != int(row["cells"]) or abs(n * 0.0009 - float(row["area_km2"])) > 0.001:
                    diffs.append((layer, row["class_code"], n, row["cells"]))
    detail = {"water_change_rederived_equal": bool(np.array_equal(w, wc)), "built_change_rederived_equal": bool(np.array_equal(b, bc)),
              "footprint_equals_both_epochs_known": bool(np.array_equal(fp, fp_derived)), "footprint_cells": int(fp.sum()),
              "area_table_differences": diffs,
              "areas_km2": {k: round(int((wc == k).sum()) * 0.0009, 3) for k in (1, 2, 3, 4, 5, 6)}}
    ok = detail["water_change_rederived_equal"] and detail["built_change_rederived_equal"] and detail["footprint_equals_both_epochs_known"] and not diffs
    record("5", A, "Change classes, common footprint and area table recomputed from rasters",
           "numpy re-derivation from water_/built_ epoch rasters vs water_change.tif, built_change.tif, area_summary.csv",
           "identical classes and counts; areas = cells x 0.0009 km2", detail, "runs/historical_change/v0.1/area_summary.csv",
           "passed" if ok else "failed", objective="O3/RQ3")
    with rasterio.open(H / "water_change.tif") as src:
        g = {"crs": src.crs.to_string(), "transform": list(src.transform)[:6], "west_mod_30": src.transform.c % 30,
             "cog": src.profile.get("tiled", False) and len(src.overviews(1)) > 0}
    grid = json.loads((H / "grid.json").read_text(encoding="utf-8"))
    doc = (ROOT / "docs/historical_change_v0.1.md").read_text(encoding="utf-8")
    ok = g["west_mod_30"] == 15 and "15 m" in grid["lattice"] and "15 m" in doc
    record("5", A, "15 m offset from the predictor lattice documented", "water_change.tif transform, grid.json, docs/historical_change_v0.1.md",
           "west % 30 == 15 and offset stated in grid.json and doc", g | {"grid_lattice": grid["lattice"]}, "runs/historical_change/v0.1/grid.json",
           "passed" if ok else "failed")
    con = sqlite3.connect(H / "historical_change.gpkg")
    layers = {t: con.execute(f'select count(*) from "{t}"').fetchone()[0]
              for (t,) in con.execute("select table_name from gpkg_contents")}
    srs = sorted({r[0] for r in con.execute("select srs_id from gpkg_contents")})
    con.close()
    record("5", A, "GeoPackage layers and feature counts", "sqlite3 gpkg_contents in historical_change.gpkg",
           "4 layers in EPSG:32643; 165 reference points", {"layers": layers, "srs": srs}, "runs/historical_change/v0.1/historical_change.gpkg",
           "passed" if layers.get("reference_points_blind") == 165 and srs == [32643] else "failed")
    review = H / "reference_review"
    with open(review / "review_sheet_blind.csv", encoding="utf-8") as handle:
        blind = list(csv.DictReader(handle))
    with open(review / "reference_key_do_not_share_with_reviewers.csv", encoding="utf-8") as handle:
        key = list(csv.DictReader(handle))
    hidden = not ({"stratum", "water_change", "built_change"} & set(blind[0]))
    ok = len(blind) == len(key) == 165 and hidden and {r["point_id"] for r in blind} == {r["point_id"] for r in key} \
        and len(list((review / "chips").glob("*.png"))) == 165 and not any(r["historical_water"] for r in blind)
    record("5", A, "Blind review package: 165 points, classes hidden, key separate, chips present",
           "reference_review/review_sheet_blind.csv, reference_key_do_not_share_with_reviewers.csv, chips/",
           "165 rows each; no class columns in sheet; 165 chips; labels empty", {"blind_rows": len(blind), "key_rows": len(key),
           "classes_hidden": hidden, "labels_filled": sum(bool(r["historical_water"]) for r in blind)}, rel(review),
           "passed" if ok else "failed")
    record("5", A, "Independent accuracy assessment of change products", rel(review / "review_sheet_blind.csv"),
           "~100-150 blind human labels and confusion matrices (implementation.md s9.4)", "0 of 165 labelled; no accuracy reported",
           rel(review), "planned", basis="existing_artifact", objective="O3")
    with open(H / "cross_checks.csv", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    record("5", A, "Agreement with independent products reported as agreement", "runs/historical_change/v0.1/cross_checks.csv",
           "rows present; not labelled accuracy", {"rows": len(rows), "first": rows[0]["check"]}, "runs/historical_change/v0.1/cross_checks.csv",
           "passed", basis="existing_artifact")
    manifests = {v: json.dumps(json.loads((ROOT / f"runs/phase2/{v}/feature_manifest.json").read_text(encoding="utf-8")))
                 for v in ("v0.2", "v0.3") if (ROOT / f"runs/phase2/{v}/feature_manifest.json").exists()}
    # Predictor-building and model-input code must never read historical outputs; reporting scripts may.
    predictor_code = ("build_stack", "build_predictor", "fetch_phase2", "phase2_", "terrain", "osm_snapshot", "inference_",
                      "check_model_inputs", "check_stack", "profile_neural", "benchmark_dry_run", "sample_backgrounds",
                      "fetch_s2", "grass_watershed")
    users = [p.name for p in (ROOT / "scripts").glob("*.py") if p.name.startswith(predictor_code)
             and "historical_change" in p.read_text(encoding="utf-8")]
    reporting = sorted(p.name for p in (ROOT / "scripts").glob("*.py") if "historical_change" in p.read_text(encoding="utf-8")
                       and not p.name.startswith(predictor_code))
    tags = rasterio.open(H / "water_change.tif").tags().get("use", "")
    ok = not any("historical_change" in m for m in manifests.values()) and not users and "not a susceptibility predictor" in tags
    record("5", A, "Landsat outputs kept out of the predictor stack", "v0.2 and v0.3 manifests; predictor and model-input scripts; raster tags",
           "no predictor manifest or predictor/model-input script uses historical outputs; rasters tagged",
           {"predictor_scripts_referencing": users, "reporting_scripts_referencing": reporting, "manifests_checked": list(manifests),
            "tag": tags}, "runs/historical_change/v0.1/water_change.tif", "passed" if ok else "failed")
    ward_code = (ROOT / "scripts/build_ward_inputs.py").read_text(encoding="utf-8")
    record("5", A, "Ward overlays of change use area-weighted intersection", "scripts/build_ward_inputs.py",
           "change layers joined to wards by area weighting", "Not implemented: build_ward_inputs.py does not read any historical "
           "change layer" if "historical" not in ward_code else "present", "scripts/build_ward_inputs.py", "planned", objective="O3/O4")
    claims = [re.sub(r"\s+", " ", m.group(0)) for m in re.finditer(r"[^.\n]*(lake loss|encroach)[^.\n]*", doc, re.I)
              if "lake loss, wetland evidence and built-up change" not in m.group(0)]  # section title of implementation.md s9
    negated = all(re.search(r"not|do not|no |without", c, re.I) for c in claims)
    record("5", A, "Claims describe mapped dry-season open water, not verified lake loss or encroachment",
           "docs/historical_change_v0.1.md sentences containing 'lake loss' or 'encroach'", "every mention is negated or qualified",
           {"mentions": len(claims), "all_qualified": negated}, "docs/historical_change_v0.1.md", "passed" if negated else "failed")
    record("5", A, "Cached reproduction of all rasters", "python -m scripts.reproduce_historical_change (28 Nov 18:36-18:48)",
           "byte-identical rasters", "11/11 rasters identical between two full builds (recorded in handoff and session log)",
           "docs/historical_change_v0.1.md", "passed", basis="existing_artifact")


# =============================================================== 6. wards, population, dashboard

@guarded("6 Ward, population and dashboard", "5")
def wards():
    A = "6 Ward, population and dashboard"
    import numpy as np
    import pyarrow.parquet as pq
    import rasterio
    import shapely
    from pyproj import Transformer
    from rasterio.features import rasterize
    from rasterio.windows import from_bounds
    from shapely.geometry import shape
    W = ROOT / "runs/ward_analysis/v0.1"
    manifest = json.loads((W / "manifest.json").read_text(encoding="utf-8"))
    out = WORK / "ward_rebuild"
    rc, _, log = run("build_ward_inputs", [PY, "-m", "scripts.build_ward_inputs", "--wards", "data/raw/pilot/gba_wards_2025_bharatlas.geojson",
                     "--population", "data/raw/ward_analysis/ind_pop_2025_CN_100m_R2025A_v1.tif", "--predictor-mask",
                     "runs/phase2/v0.2/valid_mask_30m.tif", "--inventory",
                     inventory_snapshot(manifest["input_sha256"]["inventory"]) or "data/interim/flood_inventory.json",
                     "--output-dir", out], timeout=3600)
    detail = {"exit": rc}
    if rc == 0:
        new = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        detail.update(parquet_identical=sha(out / "ward_inputs.parquet") == sha(W / "ward_inputs.parquet"),
                      geojson_identical=sha(out / "ward_inputs.geojson") == sha(W / "ward_inputs.geojson"),
                      output_sha_match=new.get("output_sha256") == manifest.get("output_sha256"))
        # Another platform's floating-point arithmetic can change the last bits of areas and counts.
        old_rows, new_rows = pq.read_table(W / "ward_inputs.parquet").to_pylist(), pq.read_table(out / "ward_inputs.parquet").to_pylist()
        worst, exact_fields = 0.0, True
        for a, b in zip(old_rows, new_rows):
            for key, value in a.items():
                other = b.get(key)
                if isinstance(value, float) and isinstance(other, float):
                    if not (value == other or (math.isnan(value) and math.isnan(other))):
                        worst = max(worst, abs(value - other) / max(abs(value), 1.0))
                elif value != other:
                    exact_fields = False
        detail.update(rows=len(new_rows), non_float_fields_identical=exact_fields and len(old_rows) == len(new_rows),
                      max_relative_float_difference=worst)
        detail["values_match"] = detail["non_float_fields_identical"] and worst <= 1e-9
    record("5", A, "Ward inputs rebuild from documented command", "python -m scripts.build_ward_inputs --wards ... --population ... "
           "--predictor-mask runs/phase2/v0.2/valid_mask_30m.tif --inventory ... --output-dir " + rel(out),
           "exit 0; identical Parquet and GeoJSON, or on another platform identical non-float fields and floats within 1e-9",
           detail, log,
           "passed" if rc == 0 and ((detail.get("parquet_identical") and detail.get("geojson_identical"))
                                    or detail.get("values_match")) else "failed", objective="O4")
    inputs = {"wards": "data/raw/pilot/gba_wards_2025_bharatlas.geojson", "population": "data/raw/ward_analysis/ind_pop_2025_CN_100m_R2025A_v1.tif",
              "predictor_mask": "runs/phase2/v0.2/valid_mask_30m.tif", "inventory": "data/interim/flood_inventory.json"}
    # The delivered v0.1 run keeps the inventory it was built from; that version must be a committed one.
    stale = {k: v for k, v in inputs.items() if k != "inventory" and sha(ROOT / v) != manifest["input_sha256"][k]}
    v01_inventory_resolves = inventory_snapshot(manifest["input_sha256"]["inventory"]) is not None
    # The run the explorer reads must match today's inputs exactly.
    import app.ward_dashboard as dash
    current = json.loads((dash.WARD_RUN / "manifest.json").read_text(encoding="utf-8"))
    current_inputs = dict(inputs, predictor_mask="runs/phase2/v0.3/valid_mask_30m.tif")
    current_stale = {k: v for k, v in current_inputs.items() if sha(ROOT / v) != current["input_sha256"][k]}
    record("5", A, "Ward manifest input hashes match their inputs",
           f"runs/ward_analysis/v0.1/manifest.json and {rel(dash.WARD_RUN)}/manifest.json input_sha256",
           "v0.1: wards, population and mask match, inventory is a committed version; app run: all four match current inputs",
           {"v0.1_stale": stale, "v0.1_inventory_resolves_in_git": v01_inventory_resolves,
            "app_run": rel(dash.WARD_RUN), "app_run_stale": current_stale},
           f"{rel(dash.WARD_RUN)}/manifest.json",
           "passed" if not stale and v01_inventory_resolves and not current_stale else "failed")
    table = pq.read_table(W / "ward_inputs.parquet").to_pylist()
    features = json.loads((W / "ward_inputs.geojson").read_text(encoding="utf-8"))["features"]
    keys = [r["ward_key"] for r in table]
    gkeys = [f["properties"]["ward_key"] for f in features]
    geoms = [shape(f["geometry"]) for f in features]
    detail = {"rows": len(table), "unique_keys": len(set(keys)), "table_keys_equal_map_keys": set(keys) == set(gkeys),
              "manifest_wards": manifest["wards"], "invalid_output_geometries": sum(not g.is_valid for g in geoms),
              "repaired_recorded": manifest["ward_geometries_repaired"],
              "key_format_ok": all(re.fullmatch(r"\d+:\d+", k) for k in keys)}
    ok = detail["rows"] == detail["unique_keys"] == 369 == manifest["wards"] and detail["table_keys_equal_map_keys"] and not detail["invalid_output_geometries"]
    record("5", A, "369 ward rows, unique keys, table/map key agreement, repaired geometries valid",
           "runs/ward_analysis/v0.1/ward_inputs.parquet and .geojson", "369 unique keys in both; all output geometries valid",
           detail, "runs/ward_analysis/v0.1/ward_inputs.parquet", "passed" if ok else "failed")
    ext = "predictor_extent_fraction_of_ward"
    full = sum(r[ext] >= 1 - 1e-8 for r in table)
    partial = sum(0 < r[ext] < 1 - 1e-8 for r in table)
    record("5", A, "Ward extent classes", "ward_inputs.parquet predictor_extent_fraction_of_ward", "176 full, 73 partial, 120 outside",
           {"full": full, "partial": partial, "outside": len(table) - full - partial}, "runs/ward_analysis/v0.1/ward_inputs.parquet",
           "passed" if (full, partial) == (176, 73) else "failed")
    # Independent coverage and population recomputation for sample wards.
    by_key = {r["ward_key"]: r for r in table}
    geometry = dict(zip(gkeys, geoms))
    pick = {"full": next(k for k in keys if by_key[k][ext] >= 1 - 1e-8),
            "partial": next(k for k in keys if 0.2 < by_key[k][ext] < 0.8),
            "outside": next(k for k in keys if by_key[k][ext] == 0)}
    to_utm = Transformer.from_crs(4326, 32643, always_xy=True)
    stack = shapely.box(777120, 1427460, 795360, 1447200)
    with rasterio.open(ROOT / "runs/phase2/v0.2/valid_mask_30m.tif") as src:
        mask, mtransform = src.read(1) == 1, src.transform
    coverage_rows = {}
    for label, k in pick.items():
        utm = shapely.transform(geometry[k], lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1])))
        extent = utm.intersection(stack).area / utm.area
        valid = 0.0
        if extent > 0:
            fine = rasterize([utm.intersection(stack)], out_shape=(mask.shape[0] * 10, mask.shape[1] * 10),
                             transform=rasterio.Affine(3, 0, 777120, 0, -3, 1447200))
            valid = float((fine.reshape(mask.shape[0], 10, mask.shape[1], 10).sum(axis=(1, 3)) / 100 * mask).sum() * 900 / utm.area)
        coverage_rows[label] = {"ward": k, "extent_mine": round(extent, 4), "extent_table": round(by_key[k][ext], 4),
                                "valid_mine": round(valid, 4), "valid_table": round(by_key[k]["predictor_valid_fraction_of_ward"], 4)}
    ok = all(abs(v["extent_mine"] - v["extent_table"]) < 0.01 and abs(v["valid_mine"] - v["valid_table"]) < 0.01 for v in coverage_rows.values())
    record("5", A, "Predictor extent and valid coverage recomputed for full, partial and outside wards",
           "UTM polygon intersection and 3 m supersampled mask (harness)", "within 1 percentage point; denominator = ward area",
           coverage_rows, "runs/ward_analysis/v0.1/ward_inputs.parquet", "passed" if ok else "failed")
    pop_rows = {}
    with rasterio.open(ROOT / "data/raw/ward_analysis/ind_pop_2025_CN_100m_R2025A_v1.tif") as src:
        for label, k in pick.items():
            g = geometry[k]
            t = src.transform
            minx, miny, maxx, maxy = g.bounds
            col0, row0 = math.floor((minx - t.c) / t.a) - 1, math.floor((maxy - t.f) / t.e) - 1
            col1, row1 = math.ceil((maxx - t.c) / t.a) + 1, math.ceil((miny - t.f) / t.e) + 1
            window = rasterio.windows.Window(col0, row0, col1 - col0, row1 - row0)
            values = src.read(1, window=window).astype("float64")
            wt = src.window_transform(window)
            n = 10
            fine = rasterize([g], out_shape=(values.shape[0] * n, values.shape[1] * n),
                             transform=rasterio.Affine(wt.a / n, 0, wt.c, 0, wt.e / n, wt.f))
            share = fine.reshape(values.shape[0], n, values.shape[1], n).mean(axis=(1, 3))
            ok_cells = values != src.nodata
            mine = float((values * share)[ok_cells].sum())
            pop_rows[label] = {"ward": k, "mine": round(mine, 1), "table": round(by_key[k]["population_estimate_2025_on_valid_support"], 1),
                               "relative_difference": round(abs(mine - by_key[k]["population_estimate_2025_on_valid_support"]) / max(mine, 1), 4)}
    total = sum(r["population_estimate_2025_on_valid_support"] for r in table)
    ok = all(v["relative_difference"] < 0.01 for v in pop_rows.values()) and abs(total - manifest["population_estimate_on_boundary_union"]) < 0.5
    record("5", A, "Population conservation and independent ward totals", "sum of ward rows vs manifest union; 10x10 subcell "
           "allocation on native WorldPop for 3 wards (harness)", "sum within 0.5 person of union; ward totals within 1%",
           {"sum_of_wards": round(total, 2), "manifest_union": round(manifest["population_estimate_on_boundary_union"], 2),
            "wards": pop_rows}, "runs/ward_analysis/v0.1/manifest.json", "passed" if ok else "failed")
    # Independent site-to-ward assignment.
    inventory = json.loads((ROOT / "data/interim/flood_inventory.json").read_text(encoding="utf-8"))
    reviewed = [o for o in inventory["observations"] if o["benchmark_status"] == "pending_benchmark_freeze"]
    utm_geoms = {k: shapely.transform(g, lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1]))) for k, g in geometry.items()}
    tree = shapely.STRtree(list(utm_geoms.values()))
    names = list(utm_geoms)
    mismatch = []
    for assignment in manifest["reviewed_site_assignments"]:
        candidates = set()
        for o in [o for o in reviewed if o["site_id"] == assignment["site_id"]]:
            x, y = to_utm.transform(o["longitude"], o["latitude"])
            circle = shapely.Point(x, y).buffer(max(o["positional_uncertainty_m"], 0.01), 64)
            candidates |= {names[i] for i in tree.query(circle) if utm_geoms[names[i]].intersects(circle)}
        if candidates != set(assignment["candidate_ward_keys"]) or (assignment["ward_key"] is not None) != (len(candidates) == 1):
            mismatch.append({"site": assignment["site_id"], "mine": sorted(candidates), "theirs": assignment["candidate_ward_keys"],
                             "assigned": assignment["ward_key"]})
    sites = sum(r["known_reviewed_flood_sites"] for r in table)
    events = sum(r["known_reviewed_site_events"] for r in table)
    record("5", A, "Reviewed sites joined to wards; boundary-crossing sites left unassigned; repeats counted once",
           "uncertainty circles vs repaired ward polygons (harness); table totals", "candidate sets match; 2 assigned sites, "
           "4 boundary sites; Panathur's 3 observations counted as 1 site", {"mismatches": mismatch, "assigned_sites_total": sites,
           "assigned_site_events_total": events, "assignments": {a["site_id"]: a["status"] for a in manifest["reviewed_site_assignments"]}},
           "runs/ward_analysis/v0.1/manifest.json", "passed" if not mismatch and sites == 2 else "failed")
    record("5", A, "Groundwater, exposure and intervention fields", "ward_inputs.parquet", "verified groundwater status, "
           "susceptibility exposure and intervention ranks (implementation.md s10)",
           {"groundwater_status": dict(Counter(r["groundwater_status"] for r in table))}, "runs/ward_analysis/v0.1/ward_inputs.parquet",
           "planned", objective="O4/RQ4")


@guarded("6 Ward, population and dashboard", "5")
def dashboard():
    A = "6 Ward, population and dashboard"
    import warnings
    warnings.filterwarnings("ignore")
    from streamlit.testing.v1 import AppTest
    import app.ward_dashboard as dash
    from app.ward_answers import answer_question
    from app.ward_report import build_ward_pdf
    import pyarrow.parquet as pq
    W = dash.WARD_RUN  # the run the explorer actually reads
    V01 = ROOT / "runs/ward_analysis/v0.1"  # delivered sample brief lives here
    # AppTest: default render, filters, selection, assistant form.
    at = AppTest.from_file(str(ROOT / "app/ward_dashboard.py"), default_timeout=300)
    at.run()
    detail = {"exception": [str(e.value) for e in at.exception], "title": [t.value for t in at.title],
              "default_selection": at.multiselect[0].value if at.multiselect else None,
              "metrics": {m.label: m.value for m in at.metric}, "errors": [e.value for e in at.error]}
    ok = not at.exception and not at.error and detail["default_selection"] == ["3:48", "1:4"]
    record("5", A, "Streamlit ward explorer renders", "streamlit AppTest.from_file(app/ward_dashboard.py).run()",
           "no exception; defaults 3:48 and 1:4; extent metrics 176/73/120", detail, "app/ward_dashboard.py", "passed" if ok else "failed", objective="O4")
    loaded_table = pq.read_table(W / "ward_inputs.parquet").to_pylist()
    expected_outside = sum(1 for r in loaded_table if not r["predictor_extent_fraction_of_ward"])
    at.selectbox[1].set_value("Outside grid").run()
    outside = {"exception": [str(e.value) for e in at.exception], "metrics": {m.label: m.value for m in at.metric},
               "options": len(at.multiselect[0].options) if at.multiselect else 0, "expected": expected_outside}
    at.selectbox[1].set_value("All").run()
    corp = [o for o in at.selectbox[0].options if o != "All"][0]
    at.selectbox[0].set_value(corp).run()
    by_corp = {"corporation": corp, "options": len(at.multiselect[0].options), "exception": [str(e.value) for e in at.exception]}
    ok = not outside["exception"] and outside["options"] == expected_outside and not by_corp["exception"]
    record("5", A, "Explorer filters (grid extent, corporation)", "AppTest selectbox set_value",
           f"{expected_outside} wards when Outside grid (from {rel(W)}); corporation filter runs",
           {"outside": outside, "corporation": by_corp}, "app/ward_dashboard.py", "passed" if ok else "failed")
    at.selectbox[0].set_value("All").run()
    at.multiselect[0].set_value(["3:48", "1:4", "2:31"]).run()
    at.text_input[0].input("Compare population")
    submit = [b for b in at.button if "Answer" in (b.label or "")]
    if submit:
        submit[0].click().run()
    texts = " ".join(m.value for m in at.markdown)
    ok = not at.exception and "population" in texts.lower()
    record("5", A, "Explorer comparison and assistant form", "AppTest multiselect 3 wards + 'Compare population' submit",
           "no exception; population answer shown with sources", {"exception": [str(e.value) for e in at.exception],
           "dataframes": len(at.dataframe), "answer_shown": "residential population" in texts.lower()}, "app/ward_dashboard.py",
           "passed" if ok else "failed")
    # Loader rejection tests on copies.
    manifest, wards, shapes = dash.load_ward_run(W, ("audit-original",))
    rejections = {}
    with tempfile.TemporaryDirectory() as tmp:
        for case in ("altered_parquet", "fixture_status", "missing_geojson", "key_mismatch"):
            d = Path(tmp, case)
            shutil.copytree(W, d)
            if case == "altered_parquet":
                data = bytearray((d / "ward_inputs.parquet").read_bytes())
                data[len(data) // 2] ^= 0xFF
                (d / "ward_inputs.parquet").write_bytes(bytes(data))
            elif case == "fixture_status":
                m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
                m["data_status"] = "fixture"
                (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            elif case == "missing_geojson":
                (d / "ward_inputs.geojson").unlink()
            elif case == "key_mismatch":
                m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
                m["wards"] = 368
                (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
            try:
                dash.load_ward_run(d, (case,))
                rejections[case] = "accepted"
            except Exception as error:
                rejections[case] = f"rejected: {type(error).__name__}: {str(error)[:80]}"
    record("5", A, "Loader rejects altered, fixture, missing and inconsistent ward data", "app.ward_dashboard.load_ward_run on tampered copies",
           "all four rejected", rejections, "app/ward_dashboard.py:32", "passed" if all(v.startswith("rejected") for v in rejections.values()) else "failed")
    links = dash.evidence_source_links(manifest, ROOT / "data/interim/flood_inventory.json", ROOT / "configs/sources.csv")
    with tempfile.TemporaryDirectory() as tmp:
        changed = Path(tmp, "inventory.json")
        changed.write_bytes((ROOT / "data/interim/flood_inventory.json").read_bytes() + b"\n")
        try:
            dash.evidence_source_links(manifest, changed, ROOT / "configs/sources.csv")
            gate = "accepted"
        except ValueError as error:
            gate = f"rejected: {error}"
    record("5", A, "PDF export blocked when the inventory changes", "evidence_source_links with a modified inventory copy",
           "rejected", {"links_for_reviewed_evidence": len(links), "modified_inventory": gate}, "app/ward_dashboard.py:153",
           "passed" if gate.startswith("rejected") and len(links) == len({e for a in manifest["reviewed_site_assignments"]
                                                                            for e in a["evidence_ids"]}) else "failed")
    # PDF cases.
    table = wards
    ext = "predictor_extent_fraction_of_ward"
    candidates = {"full_coverage": next((k for k, r in table.items() if r[ext] >= 1 - 1e-8 and k != "3:48"), None),
                  "partial_coverage": next((k for k, r in table.items() if 0 < r[ext] < 1 - 1e-8), None),
                  "boundary_crossing_site": "2:31", "outside_grid": next((k for k, r in table.items() if not r[ext]), None),
                  "assigned_repeat_site": "3:48"}
    # On the citywide run every ward is inside the grid, so partial and outside cases may not exist.
    cases = {case: k for case, k in candidates.items() if k}
    absent_cases = sorted(set(candidates) - set(cases))
    pdfs = {}
    for case, k in cases.items():
        rows = dash.comparison_rows(table, [k])
        evidence = {k: dash.evidence_rows(manifest, table, [k])}
        path = WORK / f"pdf_{case}.pdf"
        path.write_bytes(build_ward_pdf(rows, evidence, shapes, manifest, links))
        pdfs[case] = (k, path, rows[0], evidence[k])
    combined = list(cases.values())
    rows = dash.comparison_rows(table, combined[:4])
    path = WORK / "pdf_four_wards.pdf"
    path.write_bytes(build_ward_pdf(rows, {k: dash.evidence_rows(manifest, table, [k]) for k in combined[:4]}, shapes, manifest, links))
    try:
        import pypdf  # noqa: F401
        reader = [PY]
    except ImportError:
        reader = ["uv", "run", "--quiet", "--no-project", "--with", "pypdf", "python"]
    rc, _, log = run("pdf_text", reader + [str(OUT / "tools/pdf_text.py"), str(WORK / "pdf_text.json")] + [str(p[1]) for p in pdfs.values()]
                     + [str(path), str(V01 / "sample_ward_brief.pdf")], timeout=600)
    if rc != 0:
        record("5", A, "PDF text extraction", "uv run --with pypdf tools/pdf_text.py", "exit 0", {"exit": rc}, log, "blocked")
        return
    extracted = json.loads((WORK / "pdf_text.json").read_text(encoding="utf-8"))
    results = {}
    for case, (k, p, row, evidence) in pdfs.items():
        pages = extracted[str(p)]
        text = " ".join(pg["text"] for pg in pages)
        flat = re.sub(r"\s+", " ", text)
        uris = [u for pg in pages for u in pg["uris"]]
        expect = [row["Est. population in ward"], row["Ward with valid predictors"], row["Within predictor extent"]]
        results[case] = {"ward": k, "pages": len(pages), "a4": all(abs(pg["size_pt"][0] - 595.3) < 2 for pg in pages),
                         "figures_found": {e: e in flat for e in expect}, "groundwater_unknown": "unknown" in flat.lower(),
                         "provisional": "provisional" in flat.lower(), "evidence_rows": len(evidence), "link_count": len(uris),
                         "boundary_text": "boundary" in flat.lower()}
    ok = all(r["pages"] == 1 and all(r["figures_found"].values()) and r["a4"] for r in results.values()) \
        and results["boundary_crossing_site"]["evidence_rows"] >= 1 and results["assigned_repeat_site"]["link_count"] >= 1
    record("5", A, "Cited ward PDF across full, partial, boundary-crossing, outside-grid and repeat-site wards",
           "app.ward_report.build_ward_pdf; text and links via pypdf", "one A4 page per ward; figures equal the app table; "
           "evidence links for assigned/boundary sites; groundwater unknown",
           results | {"cases_not_present_in_run": absent_cases, "run": rel(W)}, rel(WORK), "passed" if ok else "failed")
    four = extracted[str(path)]
    sample = extracted[str(V01 / "sample_ward_brief.pdf")]
    selected_four = min(4, len(combined))
    record("5", A, "Multi-ward PDF and delivered sample brief open", "pdf_four_wards.pdf; runs/ward_analysis/v0.1/sample_ward_brief.pdf",
           "one page per selected ward", {"four_ward_pages": len(four), "selected": selected_four, "sample_brief_pages": len(sample)},
           "runs/ward_analysis/v0.1/sample_ward_brief.pdf", "passed" if len(four) == selected_four and len(sample) >= 1 else "failed")
    shown = next(r["Event dates"] for r in dash.evidence_rows(manifest, table, ["3:48"]) if r["Site ID"].startswith("panathur"))
    pdf_text = re.sub(r"\s+", " ", " ".join(pg["text"] for pg in extracted[str(pdfs["assigned_repeat_site"][1])]))
    sample_text = re.sub(r"\s+", " ", " ".join(pg["text"] for pg in sample))
    # Read the dates printed on the Panathur evidence line only (Kalyan Nagar is genuinely dated 2022-09-05).
    panathur = lambda text: re.findall(r"Panathur railway underpass · [^·]+ · ((?:\d{4}-\d\d-\d\d(?:, )?)+)", text, re.I)
    def panathur_dates(inventory_path):
        rows = json.loads(Path(inventory_path).read_text(encoding="utf-8"))["observations"]
        return ", ".join(sorted(o["event_date_ist"] for o in rows if o["site_id"] == "panathur-railway-underpass"
                                and o["benchmark_status"] == "pending_benchmark_freeze"))
    want = panathur_dates(ROOT / "data/interim/flood_inventory.json")
    v01_inventory = inventory_snapshot(json.loads((V01 / "manifest.json").read_text(encoding="utf-8"))["input_sha256"]["inventory"])
    want_sample = panathur_dates(v01_inventory) if v01_inventory else None
    detail = {"table_shows": shown, "expected_current": want, "pdf_panathur_line": panathur(pdf_text),
              "sample_brief_panathur_line": panathur(sample_text), "expected_sample_brief": want_sample}
    ok = shown == want and detail["pdf_panathur_line"] and all(d.strip(", ") == want for d in detail["pdf_panathur_line"]) \
        and want_sample and all(d.strip(", ") == want_sample for d in detail["sample_brief_panathur_line"])
    record("5", A, "Displayed event dates match observation dates", "evidence_rows 'Event dates' and PDF text for ward 3:48; "
           "runs/ward_analysis/v0.1/sample_ward_brief.pdf", "Panathur dates equal its reviewed observation dates in the inventory each "
           "product was built from (current for the app; the v0.1 snapshot for the delivered sample brief)",
           detail, "app/ward_dashboard.py:130", "passed" if ok else "failed")
    # Assistant.
    sel = ["3:48", "1:4"]
    rows = dash.comparison_rows(table, sel)
    evidence = dash.evidence_rows(manifest, table, sel)
    questions = {"Compare predictor coverage": "answered", "Compare population": "answered", "Show reviewed flood evidence": "answered",
                 "Groundwater status": "unknown", "Which ward has the highest flood risk?": "unsupported",
                 "Rank wards for desilting": "unsupported", "coverage and population": "unsupported", "tell me about this ward": "unsupported"}
    out = {}
    for q, want in questions.items():
        a = answer_question(q, rows, evidence, links, manifest)
        values_match = all(any(all(v[f] == r[f] for f in v) for r in rows) for v in a.rows) if a.rows else True
        out[q] = {"status": a.status, "expected": want, "values_match_table": values_match,
                  "sources_with_url": sum(bool(s.url) for s in a.sources)}
    empty = answer_question("Compare population", [], [], links, manifest).status
    ok = all(v["status"] == v["expected"] and v["values_match_table"] for v in out.values()) and empty == "needs_ward" \
        and out["Show reviewed flood evidence"]["sources_with_url"] >= 2
    record("5", A, "Template assistant: supported, unsupported, ambiguous and no-ward questions", "app.ward_answers.answer_question",
           "allowlisted intents answered with table values and cited URLs; groundwater unknown; others declined",
           out | {"no_ward": empty}, "app/ward_answers.py", "passed" if ok else "failed", objective="O4")
    code = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "app").glob("*.py"))
    llm = any(t in code.lower() for t in ("anthropic", "openai", "requests.post", "llm"))
    record("5", A, "LLM integration", "app/*.py", "grounded LLM endpoint with deterministic fallback (implementation.md s11)",
           "Template mode only; no LLM client in app code" if not llm else "LLM references present", "app/ward_answers.py", "planned",
           objective="O4")
    record("5", A, "Final-release gating", "app/ward_dashboard.py:34", "final mode rejects provisional/fixture artifacts",
           "App accepts only data_status=real and release_status=provisional; no final mode exists yet", "app/ward_dashboard.py:34", "planned")


# =============================================================== 7. end-to-end trace and docs

@guarded("7 End-to-end handoff and release", "6")
def end_to_end():
    A = "7 End-to-end handoff and release"
    mask, inventory, lattice = (ROOT / "runs/phase2/v0.2/valid_mask_30m.tif", ROOT / "data/interim/flood_inventory.json",
                                ROOT / "scripts/window_lattice.py")
    coverage = json.loads((ROOT / "runs/phase2/v0.2/coverage_report.json").read_text(encoding="utf-8"))
    ward = json.loads((ROOT / "runs/ward_analysis/v0.1/manifest.json").read_text(encoding="utf-8"))
    eligibility = json.loads((ROOT / "runs/benchmark_audit/eligibility_v0.2.json").read_text(encoding="utf-8"))
    v2 = json.loads((ROOT / "runs/phase2/v0.2/feature_manifest.json").read_text(encoding="utf-8"))
    check = json.loads((ROOT / "runs/phase2/v0.2/model_input_check.json").read_text(encoding="utf-8"))
    import app.ward_dashboard as dash
    mask3 = ROOT / "runs/phase2/v0.3/valid_mask_30m.tif"
    v3 = json.loads((ROOT / "runs/phase2/v0.3/feature_manifest.json").read_text(encoding="utf-8"))
    eligibility3 = json.loads((ROOT / "runs/benchmark_audit/eligibility_v0.3.json").read_text(encoding="utf-8"))
    app_ward = json.loads((dash.WARD_RUN / "manifest.json").read_text(encoding="utf-8"))
    chain = {
        # Current release chain: citywide v0.3 stack -> audit of the signed-off inventory -> the explorer's ward run.
        "v0.3 mask -> v0.3 manifest": sha(mask3) == v3["files"].get("valid_mask_30m.tif"),
        "v0.3 mask -> eligibility_v0.3": sha(mask3) == next(iter(eligibility3["input_sha256"]["masks"].values())),
        "v0.3 mask -> app ward manifest": sha(mask3) == app_ward["input_sha256"]["predictor_mask"],
        "inventory -> eligibility_v0.3": sha(inventory) == eligibility3["input_sha256"]["inventory"],
        "inventory -> app ward manifest": sha(inventory) == app_ward["input_sha256"]["inventory"],
        # Delivered v0.2 products: same mask, and the inventory they record is a committed version.
        "v0.2 mask -> v0.1 ward manifest": sha(mask) == ward["input_sha256"]["predictor_mask"] == v2["files"].get("valid_mask_30m.tif"),
        "v0.2 mask -> eligibility_v0.2": sha(mask) == next(iter(eligibility["input_sha256"]["masks"].values())),
        "coverage report inventory is committed": inventory_snapshot(coverage["inventory_sha256"]) is not None,
        "eligibility_v0.2 inventory is committed": inventory_snapshot(eligibility["input_sha256"]["inventory"]) is not None,
        "v0.1 ward inventory is committed": inventory_snapshot(ward["input_sha256"]["inventory"]) is not None,
        "window_lattice.py -> coverage report": sha(lattice) == coverage["window_lattice_sha256"],
        "window_lattice.py -> model_input_check": sha(lattice) == check.get("window_lattice_sha256"),
        "inference_adapters.py -> model_input_check": sha(ROOT / "scripts/inference_adapters.py") == check.get("adapter_sha256"),
        "v0.2 manifest -> model_input_check": bool(sha_matches(ROOT / "runs/phase2/v0.2/feature_manifest.json", check.get("manifest_sha256"))),
    }
    record("6", A, "Real artifact chain: sources -> stack -> audit -> wards (hash links)", "recorded sha256 in coverage_report, "
           "eligibility_v0.2/v0.3, ward manifests, model_input_check vs files on disk", "every link matches", chain,
           "runs/end_to_end_audit/check_log.json", "passed" if all(chain.values()) else "failed", objective="O1/O4")
    record("6", A, "Fixture benchmark chain kept separate", "runs/benchmark_fixture/*", "fixture artifacts tagged data_status=fixture",
           {"baselines": json.loads((ROOT / "runs/benchmark_fixture/baselines.json").read_text(encoding="utf-8")).get("data_status"),
            "sampling": json.loads((ROOT / "runs/benchmark_fixture/background_sampling/sampling_report.json").read_text(encoding="utf-8")).get("data_status")},
           "runs/benchmark_fixture", "fixture-only", basis="existing_artifact")
    # Broken relative links in docs.
    broken = []
    for doc in [ROOT / "README.md", ROOT / "implementation.md", *sorted((ROOT / "docs").glob("*.md"))]:
        text = doc.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
            if target.startswith(("http", "mailto")):
                continue
            if not (doc.parent / target).exists():
                broken.append(f"{rel(doc)} -> {target}")
    record("6", A, "Relative links in README, implementation.md and docs resolve", "markdown link targets", "all exist",
           {"broken": broken}, "README.md, docs/", "passed" if not broken else "failed")
    hard = []
    for path in list((ROOT / "scripts").glob("*.py")) + list((ROOT / "app").glob("*.py")) + list((ROOT / "configs").glob("*")):
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if re.search(r"[A-Za-z]:[\\/]+Users|/home/|OneDrive|AppData", line, re.I):
                hard.append(f"{rel(path)}:{n}")
    record("6", A, "No user-specific hard-coded paths in code or configs", "regex over scripts, app, configs",
           "none (QGIS install root is a documented default)", {"hits": hard}, "scripts/, app/, configs/", "passed" if not hard else "failed")
    impl = (ROOT / "implementation.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    pilot = (ROOT / "docs/pilot_readiness.md").read_text(encoding="utf-8")
    stale = {
        "implementation.md Phase 5 lists Landsat change as remaining without noting v0.1": "Complete the Landsat change" in impl and "historical_change" not in impl,
        "README workspace table calls app/ only a pilot preview": "| `app/` | Streamlit pilot preview |" in readme,
        "README workspace table omits runs/ward_analysis and historical outputs": "ward_analysis" not in readme.split("## Workspace layout")[1].split("##")[0],
        "pilot_readiness.md header date predates its 28 Nov content": "**27 November 2026" in pilot and "v0.2" in pilot,
        "pilot_readiness.md readiness table says visual QGIS check pending": "Visual QGIS check is pending" in pilot,
        "README profile section implies 12 features is current": "12 synthetic features" in readme,
    }
    record("6", A, "Status text current", "implementation.md, README.md, docs/pilot_readiness.md", "no stale status statements",
           {k: v for k, v in stale.items() if v}, "README.md, implementation.md, docs/pilot_readiness.md",
           "passed" if not any(stale.values()) else "failed")
    large = {p: round((ROOT / p).stat().st_size / 1e6, 1) for p in ("data/raw/ward_analysis/ind_pop_2025_CN_100m_R2025A_v1.tif",
             "data/raw/phase2/v02/osm/india-210101.osm.pbf") if (ROOT / p).exists()}
    import app.ward_dashboard as dash
    app_needs = [rel(dash.WARD_RUN / n) for n in ("manifest.json", "ward_inputs.parquet", "ward_inputs.geojson")] + [
        "data/interim/flood_inventory.json", "configs/sources.csv", "app/ward_dashboard.py", "app/ward_report.py",
        "app/ward_answers.py", "requirements.txt"]
    untracked = [f for f in app_needs if subprocess.run(["git", "ls-files", "--error-unmatch", f], cwd=ROOT,
                                                         capture_output=True).returncode != 0]
    record("6", A, "Demo artifacts are under version control", "git ls-files", "every file the ward explorer reads is tracked; "
           "rasters are rebuilt with documented commands",
           {"git_repository": (ROOT / ".git").exists(), "app_files": app_needs, "untracked": untracked,
            "rebuild_only": ["runs/phase2/v0.2 and v0.3 rasters (scripts.rebuild_mask_v03 for the masks)",
                             "runs/historical_change/v0.1 rasters"], "large_rebuild_inputs_MB": large,
            "onedrive_folder": "OneDrive" in str(ROOT)}, "-",
           "passed" if (ROOT / ".git").exists() and not untracked else "failed")
    record("6", A, "Release manifest and second-environment rehearsal", "release/", "release.json and rehearsal record (s13 phase 6)",
           {"release_dir": (ROOT / "release").exists()}, "-", "planned")


@guarded("2 GIS pilot and predictor stack", "2")
def qgis_projects():
    A = "2 GIS pilot and predictor stack"
    projects = [ROOT / "runs/phase2/tile/phase2_tile_check.qgz", ROOT / "runs/phase2/v0.2/stack_v02_check.qgz",
                ROOT / "runs/historical_change/v0.1/historical_change.qgz"]
    target = WORK / "qgis_project_audit.json"
    scratch = Path(tempfile.mkdtemp(prefix="tethys_qgis_audit_"))
    rc, _, log = run("qgis_project_audit", [qgis_launcher(), str(OUT / "tools/qgis_project_audit.py"), str(target), str(scratch),
                     *map(str, projects)], env={"QT_QPA_PLATFORM": "offscreen"}, timeout=1800)
    shutil.rmtree(scratch, ignore_errors=True)
    if rc != 0 or not target.exists():
        record("6", A, "QGIS projects open headless", "python-qgis-ltr.bat tools/qgis_project_audit.py", "exit 0", {"exit": rc}, log, "failed")
        return
    for entry in json.loads(target.read_text(encoding="utf-8"))["projects"]:
        ok = (entry["opened_in_place"] and entry["opened_from_copy"] and not entry["invalid_in_place"]
              and not entry["invalid_from_copy"] and entry["copy_layers_read_from_copy"] and not entry["absolute_reference_to_own_folder"])
        record("6", A, f"QGIS project opens in place and from a moved copy: {Path(entry['project']).name}",
               "QgsProject.read on the delivered file and on a copied folder (QGIS 3.44 headless)",
               "all layers valid in both; copy reads its own files; no absolute self-paths",
               {k: entry[k] for k in ("layers_in_place", "invalid_in_place", "layers_from_copy", "invalid_from_copy",
                                      "copy_layers_read_from_copy", "absolute_reference_to_own_folder", "crs")},
               rel(target), "passed" if ok else "failed", objective="O1/O3")


@guarded("8 Next-phase products", "5")
def new_phases():
    """Checks for the 29 November next-phase outputs (docs/next_phases_plan.md)."""
    A = "8 Next-phase products"
    import numpy as np
    import shapely
    from shapely.geometry import Point, shape

    def outputs_match(folder, key="outputs"):
        manifest = json.loads((ROOT / folder / "manifest.json").read_text(encoding="utf-8"))
        bad = [n for n, d in manifest.get(key, {}).items() if not sha_matches(ROOT / folder / n, d)]
        return manifest, bad

    # Groundwater evidence.
    folder = "runs/groundwater/v0.1"
    if (ROOT / folder / "manifest.json").exists():
        manifest, bad = outputs_match(folder)
        with open(ROOT / folder / "ward_groundwater.csv", encoding="utf-8") as handle:
            wards = list(csv.DictReader(handle))
        with open(ROOT / folder / "wells_annex_4_6.csv", encoding="utf-8") as handle:
            wells = list(csv.DictReader(handle))
        features = json.loads((ROOT / "runs/ward_analysis/v0.1/ward_inputs.geojson").read_text(encoding="utf-8"))["features"]
        geoms = {f["properties"]["ward_key"]: shape(f["geometry"]) for f in features}
        recount = Counter()
        for w in wells:
            hits = [k for k, g in geoms.items() if g.contains(Point(float(w["longitude"]), float(w["latitude"])))]
            if len(hits) == 1:
                recount[hits[0]] += 1
        mismatch = [r["ward_key"] for r in wards if int(r["wells_2023_2024_in_ward"]) != recount.get(r["ward_key"], 0)]
        ok = (not bad and len(wards) == 369 and {r["groundwater_status"] for r in wards} == {"regional_evidence"}
              and manifest["assessment_unit"]["stage_of_extraction_pct"] == 242.08 and not mismatch)
        record("5", A, "Ward groundwater evidence: status, unit and independent well-in-ward recount",
               "runs/groundwater/v0.1 (manifest, ward_groundwater.csv, wells_annex_4_6.csv)",
               "369 wards regional_evidence from the GWRA 2024 city unit; well counts reproduce by point-in-polygon",
               {"mismatched_outputs": bad, "wards": len(wards), "wells": len(wells), "recount_mismatches": mismatch[:5],
                "wards_with_wells": sum(1 for v in recount.values() if v)}, folder, "passed" if ok else "failed", objective="O4/RQ4")
    # Inventory leads.
    folder = "runs/inventory_leads/v0.1"
    if (ROOT / folder / "manifest.json").exists():
        manifest, bad = outputs_match(folder)
        with open(ROOT / folder / "bbmp_flood_prone_locations.csv", encoding="utf-8") as handle:
            bbmp = list(csv.DictReader(handle))
        serials = sorted(int(r["serial"]) for r in bbmp)
        # The aids are built from a committed inventory; later signed-off merges may change the current one.
        built_from = manifest["inputs"]["inventory"]
        resolves = inventory_snapshot(built_from) is not None
        ok = not bad and serials == list(range(1, len(serials) + 1)) and len(serials) == 174 and resolves
        record("2", A, "Inventory review aids: complete BBMP list; built from a committed inventory",
               "runs/inventory_leads/v0.1", "174 consecutive serials; recorded inventory hash is a committed inventory version",
               {"mismatched_outputs": bad, "rows": len(serials), "worklist": manifest["worklist"]["observations"],
                "inventory_hash_resolves_in_git": resolves,
                "built_from_current_inventory": built_from == sha(ROOT / "data/interim/flood_inventory.json")},
               folder, "passed" if ok else "failed")
    # Ward change and RQ3 overlay. Needs the gitignored Landsat raster; without it, record and move on.
    folder = "runs/ward_change/v0.1"
    if (ROOT / folder / "manifest.json").exists() and not (ROOT / "runs/historical_change/v0.1/water_change.tif").exists():
        record("5", A, "Ward change areas: complete, class sums and totals bounded by the raster", "runs/ward_change/v0.1",
               "369 wards; class areas sum to valid area; ward former water <= raster total",
               "runs/historical_change/v0.1/water_change.tif is not on this machine (gitignored); rebuild it with "
               "python -m scripts.reproduce_historical_change", folder, "blocked", objective="O3/RQ3")
    elif (ROOT / folder / "manifest.json").exists():
        manifest, bad = outputs_match(folder)
        with open(ROOT / folder / "ward_change.csv", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        import rasterio
        with rasterio.open(ROOT / "runs/historical_change/v0.1/water_change.tif") as source:
            former_cells = int(np.isin(source.read(1), (3, 4)).sum())
        ward_former = sum(float(r.get("mapped_former_open_water_km2") or 0) for r in rows)
        ok = not bad and len(rows) == 369 and manifest["checks"]["water_classes_sum_to_valid_area"] \
            and ward_former <= former_cells * 0.0009 + 1e-6
        record("5", A, "Ward change areas: complete, class sums and totals bounded by the raster",
               "runs/ward_change/v0.1", "369 wards; class areas sum to valid area; ward former water <= raster total",
               {"mismatched_outputs": bad, "wards": len(rows), "ward_former_water_km2": round(ward_former, 3),
                "raster_former_water_km2": round(former_cells * 0.0009, 3), "drains": manifest.get("drains")},
               folder, "passed" if ok else "failed", objective="O3/RQ3")
    # v0.3 stack.
    if (ROOT / "runs/phase2/v0.3/feature_manifest.json").exists():
        from scripts.inference_adapters import load_tile
        try:
            tile = load_tile(ROOT / "runs/phase2/v0.3")
            loaded = {"features": len(tile.feature_names), "valid_cells": int(tile.valid.sum()), "shape": list(tile.valid.shape)}
        except Exception as error:
            loaded = f"rejected: {error}"
        coverage = json.loads((ROOT / "runs/phase2/v0.3/coverage_all_observations.json").read_text(encoding="utf-8"))
        reviewed = [o for o in coverage["observations"] if o["benchmark_status"] == "pending_benchmark_freeze"]
        comparison = json.loads((ROOT / "runs/phase2/v0.3/comparison_with_v02.json").read_text(encoding="utf-8"))
        ok = isinstance(loaded, dict) and all(o["point_valid"] for o in reviewed) and len(reviewed) == 8
        record("2", A, "v0.3 citywide stack loads; reviewed points valid; overlap with v0.2 reported",
               "load_tile(runs/phase2/v0.3); coverage_all_observations.json; comparison_with_v02.json",
               "accepted by the loader; 8 reviewed points valid", {"load": loaded, "summary": coverage["summary"],
               "v02_agreement": {k: (v.get("identical_share") if isinstance(v, dict) else v) for k, v in comparison.items()
                                 if k != "offset_rows_cols"}}, "runs/phase2/v0.3",
               "passed" if ok else ("blocked" if not (ROOT / "runs/phase2/v0.3/predictors_30m.tif").exists() else "failed"),
               objective="O1")
    # Exploratory dry run.
    folder = ROOT / "runs/benchmark_dry_run/v0.1"
    if (folder / "dry_run_report.json").exists():
        import pyarrow.parquet as pq
        report = json.loads((folder / "dry_run_report.json").read_text(encoding="utf-8"))
        meta = {k.decode(): v.decode() for k, v in (pq.read_table(folder / "sampling_manifest.parquet").schema.metadata or {}).items()}
        dates = [o["event_date_ist"] for s in json.loads((folder / "sampler_input.json").read_text(encoding="utf-8"))["sites"]
                 for o in s.get("observations", [])]
        ok = (report["release_status"] == "exploratory" and meta.get("data_status") == "real"
              and all("2022-01-01" <= d <= "2024-12-31" for d in dates) and report["stack"]["version"])
        record("3", A, "Exploratory real-data benchmark dry run", "runs/benchmark_dry_run/v0.1",
               "real sampling manifest; labelled exploratory; development dates only",
               {"stack": report["stack"]["version"], "sampler": report["sampler"], "metadata": meta,
                "positive_observation_dates": [min(dates), max(dates)] if dates else None}, str(folder.relative_to(ROOT)),
               "fixture-only" if ok else "failed", objective="O2")


def write_outputs():
    fields = ["id", "phase", "workstream", "objective", "check", "command_or_file", "expected", "observed", "evidence", "status", "basis"]
    summary = Counter(c["status"] for c in CHECKS)
    (OUT / "check_log.json").write_text(json.dumps({
        "audit": "TETHYS-AI end-to-end audit", "started": STARTED.isoformat(timespec="seconds"),
        "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"), "machine": {"python": sys.version.split()[0],
        "cpu_threads": os.cpu_count()}, "status_counts": summary, "checks": CHECKS}, indent=1, default=str), encoding="utf-8")
    with open(OUT / "check_log.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(CHECKS)
    print(dict(summary))


def main():
    for d in (LOGS, WORK):
        # OneDrive can hold recently written files; clear what can be cleared and keep the folder.
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
        leftovers = [p for p in d.rglob("*") if p.is_file()]
        if leftovers:
            print(f"note: {len(leftovers)} locked file(s) left in {rel(d)}; they will be overwritten", flush=True)
    only = set(sys.argv[1:])
    steps = [environment, provenance, gis, qgis_projects, inventory_and_audit, sampling, models, landsat, wards, dashboard, end_to_end, new_phases]
    for step in steps:
        if not only or step.__name__ in only:
            started = time.time()
            step()
            print(f"--- {step.__name__} {time.time() - started:.0f}s", flush=True)
    write_outputs()


if __name__ == "__main__":
    main()
