"""Known-answer checks for polygon flood sites (docs/polygon_site_design.md).

python -m scripts.test_polygon_sites

Point behaviour is covered by the existing tests, which must still pass unchanged:
python -m scripts.test_window_lattice and python -m scripts.test_background_sampling.
"""

from math import hypot

import numpy as np
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely import Point, Polygon, box
from sklearn.preprocessing import StandardScaler

from scripts import site_geometry as sg
from scripts.audit_benchmark import audit
from scripts.benchmark_splits import SiteSupport, separation, split_violations, windows_overlap
from scripts.sample_backgrounds import sampling_plan
from scripts.window_lattice import WindowLattice

GRID = WindowLattice(0, 0, 30)
# 300 m square on cell edges: rows and columns 10 to 19.
SQUARE = box(300, -600, 600, -300)


def rows_cols(cells):
    return {r for r, _ in cells}, {c for _, c in cells}


def test_cell_sets():
    cells = sg.support_cells(GRID, SQUARE, 0)
    assert len(cells) == 100 and rows_cols(cells) == (set(range(10, 20)), set(range(10, 20)))
    # Growing by 30 m adds one ring of cells; the corner cells overlap the rounded corner.
    grown = sg.support_cells(GRID, SQUARE, 30)
    assert len(grown) == 144 and rows_cols(grown) == (set(range(9, 21)), set(range(9, 21)))
    assert len(sg.evaluation_cells(GRID, SQUARE)) == 100

    interior = sg.interior_cells(GRID, SQUARE, 30)
    # Shrunk outline keeps centres in rows and columns 11 to 18; even indices give 4 x 4.
    assert sorted(interior) == [(r, c) for r in (12, 14, 16, 18) for c in (12, 14, 16, 18)]
    # Without shrinking there are 25 even cells, thinned to every second one in row-major order.
    assert len(sg.interior_cells(GRID, SQUARE, 0)) == 13
    assert sg.interior_cells(GRID, SQUARE, 150) == ()
    assert abs(sum(sg.interior_weights(interior).values()) - 1) < 1e-12

    # A tile with a different origin on the same lattice picks the same ground cells.
    shifted = WindowLattice(600, -600, 30)
    to_ground = lambda lattice, cells: {(lattice.west + c * 30, lattice.north - r * 30) for r, c in cells}
    assert to_ground(shifted, sg.interior_cells(shifted, SQUARE, 30)) == to_ground(GRID, interior)

    # Windows are owned by every support cell. Rows and columns 9 to 20 lie in one 32-cell core;
    # a site straddling row and column 32 reaches all four neighbouring 64-cell windows.
    assert len(GRID.bounds_for_cells(grown, 64)) == 1
    straddle = sg.support_cells(GRID, box(900, -1050, 1050, -900), 0)
    assert rows_cols(straddle) == (set(range(30, 35)), set(range(30, 35)))
    assert len(GRID.bounds_for_cells(straddle, 64)) == 4


def test_gates_and_blocks():
    assert sg.check_polygon(SQUARE, 30) is None
    assert sg.check_polygon(box(0, 0, 600, 600), 30) == "polygon_area_over_limit"
    assert sg.check_polygon(SQUARE, 60) == "edge_uncertainty_over_limit"
    assert sg.touched_blocks(box(1900, 100, 2100, 300), 0, 2000) == ("0:0", "1:0")
    assert sg.touched_blocks(box(1900, 100, 1990, 300), 0, 2000) == ("0:0",)


def test_holes_and_interior_fallback():
    hole = box(375, -525, 525, -375)
    footprint = Polygon(SQUARE.exterior, [hole.exterior])
    assert (14, 14) not in sg.support_cells(GRID, footprint, 0)
    assert (14, 14) not in sg.evaluation_cells(GRID, footprint)
    assert (14, 14) not in sg.interior_cells(GRID, footprint, 0)
    assert (12, 12) in sg.support_cells(GRID, footprint, 0)
    assert (12, 12) not in sg.evaluation_cells(GRID, footprint)
    # No even/even centre lies in this footprint. Use an interior odd/odd cell.
    thin = box(389, -426, 426, -389)
    assert sg.interior_cells(GRID, thin, 0) == ((13, 13),)
    assert thin.contains(Point(405, -405))
    for cap in (2, 8, 16):
        cells = sg.interior_cells(GRID, SQUARE, 0, cap=cap)
        assert len(cells) <= cap and abs(sum(sg.interior_weights(cells).values()) - 1) < 1e-12


def polygon_support(site_id, polygon, edge, evidence="e"):
    anchor = polygon.representative_point()
    return SiteSupport(site_id, "0:0", anchor.x, anchor.y, edge, (evidence,),
                       polygon=sg.ring_coordinates(polygon))


def test_separation():
    a = SiteSupport("a", "0:0", 10.5, 20.25, 30)
    b = SiteSupport("b", "0:0", 310.75, -15.5, 40)
    assert separation(a, b) == hypot(a.x - b.x, a.y - b.y) - 70
    site = polygon_support("p", SQUARE, 30)
    point = SiteSupport("q", "0:0", 700, -450, 10)
    assert abs(separation(site, point) - 60) < 1e-9
    assert split_violations([site], [point], embargo_m=200)["embargo_pairs"] == [("p", "q")]
    far = SiteSupport("r", "0:1", 1000, -450, 0)
    assert "embargo_pairs" not in split_violations([site], [far], embargo_m=200)

    for gap in (199, 200, 201):
        disk = SiteSupport("disk", "1:0", 640 + gap, -450, 10)
        outline = polygon_support("outline", box(650 + gap, -550, 750 + gap, -350), 20, "other")
        for other in (disk, outline):
            assert separation(site, other) == separation(other, site) == gap
            assert ("embargo_pairs" in split_violations([site], [other])) == (gap < 200)
    inside = polygon_support("inside", box(400, -500, 500, -400), 0, "inside-evidence")
    assert separation(site, inside) == 0
    for size in (32, 64):
        windows_site = GRID.bounds_for_cells(sg.support_cells(GRID, SQUARE, 30), size)
        windows_far = GRID.bounds_for_cells(GRID.uncertainty_cells(far.x, far.y, 0), size)
        assert any(windows_overlap(x, y) for x in windows_site for y in windows_far)


def sampler_fixture(polygon):
    stratum = {"catchment_id": "c", "built_up_class": "high", "road_class": "minor"}
    ring = [list(xy) for xy in sg.ring_coordinates(polygon)]
    sites = [
        dict(stratum, site_id="complex-flood", label_type="positive", observations=[
            {"evidence_id": "complex-2022", "event_date_ist": "2022-09-05", "polygon": ring, "uncertainty_m": 30}]),
        # 60 m from the outline: inside the 100 m exclusion after both uncertainties.
        dict(stratum, site_id="near-bg", label_type="background", x=700, y=-450),
        dict(stratum, site_id="far-bg", label_type="background", x=1500, y=-1500),
        dict(stratum, site_id="east-flood", label_type="positive", observations=[
            {"evidence_id": "east-2024", "event_date_ist": "2024-10-15", "x": 8500, "y": -500, "uncertainty_m": 30}]),
        dict(stratum, site_id="east-bg", label_type="background", x=9500, y=-1500),
    ]
    return {"data_status": "fixture", "crs": "EPSG:32643", "split_version": "polygon-fixture-v1",
            "candidate_domain_id": "synthetic", "sites": sites,
            "outer_folds": {"west": ["0:-1"], "east": ["4:-1"]}}


def test_sampler():
    rows, report = sampling_plan(sampler_fixture(SQUARE))
    refit = {r["site_id"]: r for r in rows if r["partition"] == "refit"}
    assert refit["near-bg"]["exclusion_reason"] == "near_eligible_flood_support"
    assert refit["far-bg"]["eligible"]
    assert report["settings"]["polygon_rules"]["interior_cell_cap"] == 16
    # A polygon reaching a block in another fold must be merged or reserved first.
    crossing = sampler_fixture(box(1700, -600, 2300, -300))
    crossing["outer_folds"] = {"west": ["0:-1"], "east": ["1:-1", "4:-1"]}
    crossing["sites"].append(dict(crossing["sites"][1], site_id="block-bg", x=3500, y=-1500))
    try:
        sampling_plan(crossing)
    except ValueError as error:
        assert "crosses folds" in str(error)
    else:
        raise AssertionError("A polygon crossing folds reached sampling")


def test_polygon_holdout_isolation():
    def nearby_fixture(footprint):
        data = sampler_fixture(footprint)
        data["outer_folds"]["east"] = ["1:-1"]
        sites = {row["site_id"]: row for row in data["sites"]}
        sites["east-bg"].update(x=2005, y=-450)
        sites["east-flood"]["observations"][0]["x"] = 3500
        return data

    def train_rows_and_transform(data):
        rows, _ = sampling_plan(data)
        train = [row for row in rows if row["outer_fold"] == "west" and row["partition"] == "train"]
        assert {r["site_id"] for r in train if r["eligible"]} == {"east-bg", "east-flood"}
        coords = {site["site_id"]: (site.get("observations") or [site])[0] for site in data["sites"]}
        selected = [r for r in train if r["eligible"]]
        model = StandardScaler().fit([[coords[r["site_id"]]["x"], coords[r["site_id"]]["y"]] for r in selected],
                                     sample_weight=[r["weight"] for r in selected])
        return train, model.mean_, model.scale_

    near = train_rows_and_transform(nearby_fixture(box(1650, -600, 1950, -300)))
    far = train_rows_and_transform(nearby_fixture(SQUARE))
    assert near[0] == far[0]
    np.testing.assert_array_equal(near[1:], far[1:])

    data = nearby_fixture(box(1650, -600, 1950, -300))
    next(site for site in data["sites"] if site["site_id"] == "east-bg")["x"] = 2110
    default, _ = sampling_plan(data)
    separated, _ = sampling_plan(data, separate_evaluation_backgrounds=True)
    for rows, reason in ((default, None), (separated, "cross_partition_support_conflict")):
        background = next(row for row in rows if row["site_id"] == "east-bg"
                          and row["outer_fold"] == "east" and row["partition"] == "evaluation")
        assert background["exclusion_reason"] == reason


def test_audit():
    grid = {"crs": "EPSG:32643", "cell_size_m": 30, "crs_transform": [30, 0, 765120, 0, -30, 1456320]}
    to_lonlat = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)

    def outline(west, south, size):
        ring = [(west, south), (west + size, south), (west + size, south + size), (west, south + size), (west, south)]
        return {"type": "Polygon", "coordinates": [[list(to_lonlat.transform(x, y)) for x, y in ring]]}

    base = {"event_id": "bengaluru-2022-09-05", "event_date_ist": "2022-09-05", "confidence": "corroborated",
            "benchmark_status": "pending_benchmark_freeze", "geometry_type": "polygon",
            "positional_uncertainty_m": 30}
    inventory = {"observations": [
        dict(base, evidence_id="complex-a", site_id="complex-a", polygon_lonlat=outline(780000, 1430000, 300)),
        dict(base, evidence_id="point-b", site_id="point-b", geometry_type=None,
             longitude=77.70, latitude=12.95, positional_uncertainty_m=30),
    ]}
    report = audit(inventory, grid)
    row = next(r for r in report["observations"] if r["evidence_id"] == "complex-a")
    assert row["support_type"] == "polygon" and row["polygon_rejection_reason"] is None
    assert 85_000 < row["polygon_area_m2"] < 95_000
    assert row["interior_training_cells"] and abs(row["interior_cell_weight"] * len(row["interior_training_cells"]) - 1) < 1e-12
    assert report["counts"]["reviewed_positive_sites"] == 2
    assert "polygon_rules" in report["parameters"]

    footprint = inventory["observations"][0]
    for rings in ([], [[[780000, 1430000], [780030, 1430000], [780030, 1430030], [780000, 1430000]]],
                  [footprint["polygon_lonlat"]["coordinates"][0][:-1]]):
        malformed = dict(footprint, polygon_lonlat={"type": "Polygon", "coordinates": rings})
        try:
            audit({"observations": [malformed]}, grid)
        except ValueError:
            pass
        else:
            raise AssertionError("A malformed or wrong-CRS ring passed the audit")

    masked = np.ones((70, 70), dtype=np.uint8)
    masked[35:55, 20:50] = 0
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", width=70, height=70, count=1, dtype="uint8", crs=grid["crs"],
                         transform=from_origin(779100, 1431540, 30, 30)) as mask:
            mask.write(masked, 1)
            masked_report = audit({"observations": [footprint]}, grid, [mask])["observations"][0]
    assert masked_report["uncertainty_cell_count"] == row["uncertainty_cell_count"]
    assert masked_report["evaluation_cells_valid"] < masked_report["evaluation_cell_count"]
    assert masked_report["interior_cells_valid"] < len(masked_report["interior_training_cells"])

    too_big = dict(inventory["observations"][0], polygon_lonlat=outline(780000, 1430000, 600))
    try:
        audit({"observations": [too_big]}, grid)
    except ValueError as error:
        assert "polygon or evidence gate" in str(error)
    else:
        raise AssertionError("An oversized reviewed polygon passed the audit")
    # The same outline as context only is reported with its reason instead of failing.
    context = audit({"observations": [dict(too_big, benchmark_status="context_only")]}, grid)
    assert context["observations"][0]["polygon_rejection_reason"] == "polygon_area_over_limit"


if __name__ == "__main__":
    test_cell_sets()
    test_holes_and_interior_fallback()
    test_gates_and_blocks()
    test_separation()
    test_sampler()
    test_polygon_holdout_isolation()
    test_audit()
    print("Polygon site checks passed.")
