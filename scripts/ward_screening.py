"""Ward exposure and screening for RQ4. Rules: docs/ward_screening_v0.1.md."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import shapes
import shapely
from shapely.geometry import shape

from scripts.build_ward_inputs import EQUAL_AREA, population_for_geometry, project, projector
from scripts.protocol_v2 import ROOT, sha256

RULES = ROOT / "configs/ward_screening_v0_1.json"
GROUNDWATER = ROOT / "runs/groundwater/v0.1/ward_groundwater.csv"


def screen(table, rules):
    """Add eligibility, screening ranks, weight sensitivity and dual-stress fields."""
    out = table.copy()
    out["eligible"] = ((out.extent_share >= rules["min_ward_coverage"]) & (out.scored_share >= rules["min_scored_share"])
                       & out.high_class_share.notna() & out.exposed_population.notna())
    ok = out[out.eligible]
    share, people = ok.high_class_share.rank(pct=True), ok.exposed_population.rank(pct=True)
    weight = rules["weights"]["high_class_share"]
    if not np.isclose(weight + rules["weights"]["exposed_population"], 1):
        raise ValueError("Screening weights must add up to 1")
    # Round first so floating-point noise cannot split ties.
    rank = lambda w: (w * share + (1 - w) * people).round(12).rank(ascending=False, method="min").astype(int)
    ranks = pd.concat([rank(w) for w in rules["sensitivity_weights_on_high_class_share"]], axis=1)
    cutoff = int(np.ceil(len(ok) * (1 - rules["upper_quartile"])))
    out["screening_score"] = (weight * share + (1 - weight) * people).round(5)
    out["screening_rank"] = rank(weight).astype("Int64")
    out["best_rank"], out["worst_rank"] = ranks.min(axis=1).astype("Int64"), ranks.max(axis=1).astype("Int64")
    out["always_top_quarter"] = (ranks.max(axis=1) <= cutoff).astype("boolean")
    limit = float(ok.high_class_share.quantile(rules["upper_quartile"]))
    stressed = out.unit_category.isin(rules["regional_stress_categories"])
    out["high_susceptibility_quarter"] = (out.high_class_share >= limit).where(out.eligible).astype("boolean")
    out["dual_stress_regional"] = (out.high_susceptibility_quarter & stressed).where(
        out.eligible & out.unit_category.notna()).astype("boolean")
    out["drain_cleaning_status"], out["recharge_status"] = "needs_drain_evidence", "needs_site_evidence"
    return out, limit, cutoff


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--population", type=Path, required=True)
    args = parser.parse_args()
    rules = json.loads(RULES.read_text(encoding="utf-8"))
    if sha256(args.population) != rules["population_sha256"]:
        raise SystemExit("The WorldPop file does not match the recorded hash")
    run, wards_path = ROOT / rules["susceptibility_run"], ROOT / rules["ward_run"] / "ward_inputs.geojson"
    class_path = run / "susceptibility_class.tif"
    recorded = json.loads((run / "results.json").read_text(encoding="utf-8"))["map"]["files"]["susceptibility_class.tif"]
    if sha256(class_path) != recorded:
        raise SystemExit("The class map does not match results.json")
    with rasterio.open(class_path) as src:
        grid, transform, crs = src.read(1), src.transform, src.crs
        high = grid == rules["high_class_value"]
        footprint = shapely.union_all([shape(g) for g, _ in shapes(high.astype("uint8"), mask=high, transform=transform)])
    cell_km2 = abs(transform.a * transform.e) / 1e6
    to_area, to_native = projector("EPSG:4326", EQUAL_AREA), projector(EQUAL_AREA, "EPSG:4326")
    footprint = project(shapely.segmentize(footprint, transform.a), projector(crs, EQUAL_AREA))
    shapely.prepare(footprint)

    features = json.loads(wards_path.read_text(encoding="utf-8"))["features"]
    susceptibility = pd.read_csv(run / "ward_susceptibility.csv").set_index("ward_key")
    groundwater = pd.read_csv(GROUNDWATER).set_index("ward_key")
    keys = [f["properties"]["ward_key"] for f in features]
    if len(set(keys)) != len(keys) or set(keys) != set(susceptibility.index) or set(keys) != set(groundwater.index):
        raise SystemExit("The ward tables do not have the same wards")
    rows, areas, largest = [], [], 0.0
    with rasterio.open(args.population) as raster:
        for feature in features:
            p = feature["properties"]
            key, geometry = p["ward_key"], shape(feature["geometry"])
            area = project(geometry, to_area)
            total, _ = population_for_geometry(raster, geometry, area, to_area)
            saved = p["population_estimate_2025_on_valid_support"]
            if (total is None) != (saved is None):
                raise SystemExit(f"Ward {key}: population is missing in only one table")
            if total is not None:
                largest = max(largest, abs(total - saved))
            part, exposed = area.intersection(footprint), None
            if total is not None:
                exposed = 0.0
                if part.area:
                    # None means no WorldPop value in this part. WorldPop has no settlement there.
                    exposed = population_for_geometry(raster, project(part, to_native), part, to_area)[0] or 0.0
                if exposed > total + 1e-6:
                    raise SystemExit(f"Ward {key}: high-class residents exceed the ward population")
            s, g = susceptibility.loc[key], groundwater.loc[key]
            areas.append(part)
            rows.append({"ward_key": key, "corporation": p["corporation"], "ward_id": p["ward_id"], "ward_name_source": p["ward_name_source"],
                         "ward_area_km2": p["ward_area_km2"], "extent_share": p["predictor_extent_fraction_of_ward"],
                         "scored_share": min(1.0, s.scored_cells * cell_km2 / p["ward_area_km2"]),
                         "mean_relative_score": s.mean_relative_score, "high_class_share": s.high_class_share,
                         "population_2025": total, "exposed_population": exposed,
                         "exposed_population_share": exposed / total if total else None,
                         "groundwater_status": g.groundwater_status, "groundwater_unit_id": g.groundwater_unit_id,
                         "unit_category": g.unit_category})
        if largest > rules["population_tolerance"]:
            raise SystemExit(f"Ward populations differ from the saved table by up to {largest}")
        union = shapely.union_all(areas)
        combined = population_for_geometry(raster, project(union, to_native), union, to_area)[0] or 0.0
    table, limit, cutoff = screen(pd.DataFrame(rows), rules)
    summed = float(table.exposed_population.sum())
    if not np.isclose(summed, combined, rtol=1e-6, atol=1e-3):
        raise SystemExit(f"High-class residents do not match the combined check: {summed} / {combined}")

    out = ROOT / rules["output"]
    out.mkdir(parents=True, exist_ok=True)
    table.round(5).to_csv(out / "ward_screening.csv", index=False, lineterminator="\n")
    ok = table[table.eligible]
    units = table.groundwater_unit_id.nunique()
    summary = {
        "version": rules["version"], "status": rules["status"], "wards": len(table), "eligible_wards": len(ok),
        "population_2025": round(float(table.population_2025.sum())), "residents_in_high_class_areas": round(summed),
        "high_class_share_cutoff": round(limit, 5), "top_quarter_rank_cutoff": cutoff,
        "wards_always_in_top_quarter": int(table.always_top_quarter.sum()),
        "rank_range": {"median": float((ok.worst_rank - ok.best_rank).median()), "max": int((ok.worst_rank - ok.best_rank).max())},
        "rq4": {"dual_stress_wards_using_regional_groundwater": int(table.dual_stress_regional.sum()),
                "eligible_wards_with_groundwater_category": int(ok.unit_category.notna().sum()),
                "eligible_wards_with_direct_groundwater_observations": int((ok.groundwater_status == "direct_observations").sum()),
                "eligible_wards_with_unknown_groundwater": int(ok.unit_category.isna().sum()), "groundwater_units": units,
                "note": "All wards use one city-wide groundwater result, so the dual-stress count depends only on "
                        "susceptibility. It does not show local groundwater stress." if units == 1 else ""},
        "checks": {"largest_ward_population_difference": largest, "high_class_residents_summed": summed, "high_class_residents_combined": combined},
        "input_sha256": {"rules": sha256(RULES), "population": rules["population_sha256"], "class_map": recorded,
                         "ward_susceptibility": sha256(run / "ward_susceptibility.csv"), "ward_inputs": sha256(wards_path),
                         "groundwater": sha256(GROUNDWATER), "code": sha256(Path(__file__))},
        "output_sha256": {"ward_screening.csv": sha256(out / "ward_screening.csv")},
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
