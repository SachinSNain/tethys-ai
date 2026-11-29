"""Three-tier DEMONSTRATION label set: verified sites + official BBMP lists + synthetic derived points.

    python -m scripts.demo_labels

FOR COURSE DEMONSTRATION ONLY. This is not the benchmark inventory and never feeds
data/interim/flood_inventory.json. Every row carries `label_tier`:

  verified           the reviewed, dated 2022-2024 sites (benchmark_status pending_benchmark_freeze),
                     one row per site at its reviewed point. These are the honest test labels.
  official_list      BBMP/KSRSAC flood-vulnerable, flood-prone and low-lying locations published on
                     OpenCity (public domain). Real but UNDATED; many entries name a whole layout or
                     street, and the positional accuracy of the coordinates is unknown.
  synthetic_derived  SYNTHETIC points made by a fixed rule from each official location: within
                     RADIUS_M of the listed point, the K valid 30 m cells with the lowest 90 m
                     topographic position index (the most locally sunken ground), at least
                     MIN_SPACING_M apart. They are plausible ponding cells, NOT observed floods.

Inputs: data/raw/official_lists/{flood_vulnerable,flood_prone,low_lying}.kml (downloaded by a team
member from https://data.opencity.in/dataset/flooding-locations-in-bengaluru-urban), the v0.3
predictor stack and the inventory. Writes runs/demo_labels/v0.1/.
"""

import hashlib
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer

from scripts.window_lattice import WindowLattice

ROOT = Path(__file__).resolve().parents[1]
LISTS = ROOT / "data/raw/official_lists"
STACK = ROOT / "runs/phase2/v0.3"
INVENTORY = ROOT / "data/interim/flood_inventory.json"
OUT = ROOT / "runs/demo_labels/v0.1"
SOURCES = {
    "flood_vulnerable": "Map of Locations Vulnerable to Flooding in Bengaluru Urban (BBMP/KSRSAC via OpenCity)",
    "flood_prone": "Flood Prone Locations Map (BBMP via OpenCity)",
    "low_lying": "BBMP Low Lying Areas (via OpenCity)",
}
RADIUS_M = 150
K = 2
MIN_SPACING_M = 60
DUPLICATE_M = 30
KML = "{http://www.opengis.net/kml/2.2}"


def read_kml(path, list_name, skipped=None):
    skipped = [] if skipped is None else skipped
    rows = []
    for pm in ET.parse(path).getroot().iter(f"{KML}Placemark"):
        coords = pm.find(f".//{KML}Point/{KML}coordinates")
        if coords is None:
            continue
        lon, lat = map(float, coords.text.strip().split(",")[:2])
        if not (math.isfinite(lon) and math.isfinite(lat)):
            skipped.append(pm.findtext(f"{KML}name") or pm.get("id"))
            continue
        data = {d.get("name"): (d.text or "").strip() for d in pm.iter(f"{KML}SimpleData")}
        name = (pm.findtext(f"{KML}name") or data.get("LocationName") or "").strip()
        rows.append({"source_list": list_name, "source_feature_id": pm.get("id"), "name": name,
                     "ward_name": data.get("WARD_NAME", ""), "ward_no": data.get("WARDNO", ""),
                     "lon": lon, "lat": lat})
    return rows


def main():
    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    with rasterio.open(STACK / "predictors_30m.tif") as src:
        tpi = src.read(manifest["feature_names"].index("tpi_90m") + 1).astype("float64")
        nodata = src.nodata
    with rasterio.open(STACK / "valid_mask_30m.tif") as src:
        valid = src.read(1) == 1
        west, north = src.transform.c, src.transform.f
    tpi[~valid] = np.nan
    if nodata is not None:
        tpi[tpi == nodata] = np.nan
    lattice = WindowLattice(west, north, 30.0)
    nrow, ncol = valid.shape
    to_utm = Transformer.from_crs(4326, 32643, always_xy=True)
    to_geo = Transformer.from_crs(32643, 4326, always_xy=True)

    def cell(x, y):
        r, c = lattice.pixel(x, y)
        inside = 0 <= r < nrow and 0 <= c < ncol
        return r, c, inside, bool(inside and valid[r, c])

    # Tier 1: verified sites (one row per site, all reviewed dates listed)
    inv = json.loads(INVENTORY.read_text(encoding="utf-8"))["observations"]
    verified = {}
    for o in inv:
        if o["benchmark_status"] != "pending_benchmark_freeze":
            continue
        v = verified.setdefault(o["site_id"], {"lon": o["longitude"], "lat": o["latitude"],
                                               "uncertainty_m": o["positional_uncertainty_m"], "dates": [], "place": o["place"]})
        v["dates"].append(o["event_date_ist"])
    rows = []
    for site, v in sorted(verified.items()):
        x, y = to_utm.transform(v["lon"], v["lat"])
        r, c, inside, ok = cell(x, y)
        rows.append({"label_id": f"verified:{site}", "label_tier": "verified", "source_list": "flood_inventory (reviewed)",
                     "name": v["place"], "lon": v["lon"], "lat": v["lat"], "x": x, "y": y, "row": r, "col": c,
                     "inside_grid": inside, "cell_valid": ok, "event_dates": ";".join(sorted(v["dates"])),
                     "positional_uncertainty_m": v["uncertainty_m"], "parent_label_id": "", "derivation": "",
                     "tpi_90m": float(tpi[r, c]) if ok else None})

    # Tier 2: official lists
    official, skipped = [], []
    for name in SOURCES:
        official += read_kml(LISTS / f"{name}.kml", name, skipped)
    vx = np.array([[r["x"], r["y"]] for r in rows]) if rows else np.zeros((0, 2))
    kept, dupes = [], 0
    for i, o in enumerate(official):
        x, y = to_utm.transform(o["lon"], o["lat"])
        if any(math.hypot(x - k["x"], y - k["y"]) < DUPLICATE_M for k in kept):
            dupes += 1
            continue
        r, c, inside, ok = cell(x, y)
        d = float(np.min(np.hypot(vx[:, 0] - x, vx[:, 1] - y))) if len(vx) else None
        kept.append({"label_id": f"official:{o['source_list']}:{o['source_feature_id']}", "label_tier": "official_list",
                     "source_list": o["source_list"], "name": o["name"], "ward_name": o["ward_name"], "ward_no": o["ward_no"],
                     "lon": o["lon"], "lat": o["lat"], "x": x, "y": y, "row": r, "col": c, "inside_grid": inside, "cell_valid": ok,
                     "event_dates": "", "positional_uncertainty_m": None, "parent_label_id": "", "derivation": "",
                     "nearest_verified_m": round(d, 1) if d is not None else None, "tpi_90m": float(tpi[r, c]) if ok else None})

    # Tier 3: synthetic derived points
    synth = []
    reach = int(math.ceil(RADIUS_M / 30))
    for o in kept:
        if not o["inside_grid"]:
            continue
        cands = []
        for dr in range(-reach, reach + 1):
            for dc in range(-reach, reach + 1):
                rr, cc = o["row"] + dr, o["col"] + dc
                if not (0 <= rr < nrow and 0 <= cc < ncol) or not valid[rr, cc] or np.isnan(tpi[rr, cc]):
                    continue
                cx, cy = west + (cc + 0.5) * 30, north - (rr + 0.5) * 30
                if math.hypot(cx - o["x"], cy - o["y"]) <= RADIUS_M:
                    cands.append((tpi[rr, cc], rr, cc, cx, cy))
        picks = []
        for t, rr, cc, cx, cy in sorted(cands):
            if all(math.hypot(cx - p[3], cy - p[4]) >= MIN_SPACING_M for p in picks):
                picks.append((t, rr, cc, cx, cy))
            if len(picks) == K:
                break
        for j, (t, rr, cc, cx, cy) in enumerate(picks, 1):
            lon, lat = to_geo.transform(cx, cy)
            synth.append({"label_id": f"synthetic:{o['label_id'].split(':', 1)[1]}:{j}", "label_tier": "synthetic_derived",
                          "source_list": o["source_list"], "name": f"SYNTHETIC near {o['name']}", "ward_name": o.get("ward_name", ""),
                          "ward_no": o.get("ward_no", ""), "lon": lon, "lat": lat, "x": cx, "y": cy, "row": rr, "col": cc,
                          "inside_grid": True, "cell_valid": True, "event_dates": "", "positional_uncertainty_m": None,
                          "parent_label_id": o["label_id"],
                          "derivation": f"lowest tpi_90m rank {j} within {RADIUS_M} m of the official point, spacing >= {MIN_SPACING_M} m",
                          "offset_from_parent_m": round(math.hypot(cx - o["x"], cy - o["y"]), 1), "tpi_90m": float(t)})

    table = pd.DataFrame(rows + kept + synth)
    OUT.mkdir(parents=True, exist_ok=True)
    table.to_parquet(OUT / "demo_labels.parquet", index=False)
    table.to_csv(OUT / "demo_labels.csv", index=False)
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
              "properties": {k: (None if (isinstance(v, float) and math.isnan(v)) else v) for k, v in r.items() if k not in ("lon", "lat")}}
             for r in table.to_dict("records")]
    (OUT / "demo_labels.geojson").write_text(json.dumps({"type": "FeatureCollection", "name": "demo_labels_DEMONSTRATION_ONLY",
                                                          "features": feats}), encoding="utf-8")
    off = table[table.label_tier == "official_list"]
    summary = {
        "status": "DEMONSTRATION ONLY. Not the benchmark inventory. Tier 3 points are synthetic.",
        "counts_by_tier": table.label_tier.value_counts().to_dict(),
        "official_by_list": off.source_list.value_counts().to_dict(),
        "official_raw_placemarks": len(official) + len(skipped), "official_skipped_no_coordinates": skipped, "official_duplicates_removed_within_m": {"m": DUPLICATE_M, "removed": dupes},
        "official_inside_grid": int(off.inside_grid.sum()), "official_on_valid_cell": int(off.cell_valid.sum()),
        "official_within_100m_of_a_verified_site": int((off.nearest_verified_m <= 100).sum()),
        "official_within_300m_of_a_verified_site": int((off.nearest_verified_m <= 300).sum()),
        "synthetic_rule": {"radius_m": RADIUS_M, "per_official_point": K, "min_spacing_m": MIN_SPACING_M, "criterion": "lowest tpi_90m (valid cells only)"},
        "input_sha256": {f"{n}.kml": hashlib.sha256((LISTS / f"{n}.kml").read_bytes()).hexdigest() for n in SOURCES},
        "sources": SOURCES,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
