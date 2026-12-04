"""Code-only fixtures for the private ward evidence workflow."""

import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shapely.geometry import box, mapping

from scripts import ward_evidence as evidence


class WardEvidenceTests(unittest.TestCase):
    def setUp(self):
        staging = TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        self.directory = Path(staging.name).resolve()
        self.config = {"version": 1, "datasets": {}}
        self.reference = {"1:1": box(77, 12, 77.01, 12.01), "1:2": box(77.01, 12, 77.02, 12.01)}

    def register(self, code, source="real"):
        filename = evidence.FILES[code]
        digest = sha256((self.directory / filename).read_bytes()).hexdigest()
        self.config["datasets"][code] = {
            "file": filename, "source": source, "sha256": digest, "accepted_on": "2024-03-01",
            "accepted_by": "test fixture", "evidence": "test fixture", "reuse_terms": "test fixture",
            "coverage_description": "test fixture", "excludes_locked_flood_data": True,
        }

    def run_gate(self):
        (self.directory / "acceptance.json").write_text(json.dumps(self.config), encoding="utf-8")
        return evidence.prepare(self.directory, self.reference)

    def csv_input(self, code, rows):
        path = self.directory / evidence.FILES[code]
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(("data_status", "ward_key", "observed_date", *evidence.FIELDS[code]))
            writer.writerows(rows)
        self.register(code)

    def m6_input(self, geometries):
        content = {
            "type": "FeatureCollection",
            "features": [{"type": "Feature", "geometry": mapping(geometry), "properties": {
                "ward_key": key, "data_status": "REAL", "effective_date": "2024-01-01", "official_name": "Fixture",
            }} for key, geometry in geometries.items()],
        }
        (self.directory / evidence.FILES["M6"]).write_text(json.dumps(content), encoding="utf-8")
        self.register("M6")

    @staticmethod
    def groundwater(years, well, x):
        return [("REAL", "1:1", f"{year}-01-10", well, x, 12.005, "borewell", "dry", 12) for year in years]

    def test_latest_coverage_and_staged_reports(self):
        self.m6_input(self.reference)
        self.csv_input("H7", self.groundwater(range(2019, 2022), "a", 77.002)
                       + self.groundwater(range(2019, 2022), "b", 77.004))
        self.csv_input("H8", [
            ("REAL", "1:1", "2020-01-01", "recharge", 77.005, 12.005, *["pass"] * 7),
            ("REAL", "1:1", "2021-01-01", "recharge", 77.005, 12.005, *["pass"] * 6, "unknown"),
        ])
        self.csv_input("M7", [
            ("REAL", "1:2", "2020-01-01", "drain", "existing_stormwater_drain", "unknown"),
            ("REAL", "1:2", "2021-01-01", "drain", "existing_stormwater_drain", "blocked"),
        ])
        report = self.run_gate()
        self.assertEqual(report["boundary_basis"], "accepted_official_M6")
        self.assertEqual(report["boundary_intersection_over_union"]["1:1"], 1)
        ward = report["wards"]["1:1"]
        self.assertEqual(ward["groundwater_evidence"], "direct_observations")
        self.assertEqual(ward["groundwater_stress"], "unknown")
        self.assertEqual(ward["recharge_candidates_passing_recorded_checks"], 0)
        self.assertEqual(ward["recharge_status"], "needs_site_evidence")
        other = report["wards"]["1:2"]
        self.assertEqual(other["groundwater_evidence"], "regional_evidence")
        self.assertEqual(other["drain_segments_with_known_condition"], 1)
        self.assertEqual(other["drain_status"], "needs_drain_evidence")
        evidence.stage_report(self.directory, report)
        with self.assertRaises(FileExistsError):
            evidence.stage_report(self.directory, {"new": "report"})
        self.assertEqual(json.loads((self.directory / "ward_evidence.json").read_bytes()), report)

    def test_groundwater_requires_independent_wells_and_common_years(self):
        for years, x in ((range(2020, 2023), 77.004), (range(2019, 2022), 77.002)):
            with self.subTest(years=years, x=x):
                self.csv_input("H7", self.groundwater(range(2019, 2022), "a", 77.002)
                               + self.groundwater(years, "b", x))
                summary = self.run_gate()
                self.assertEqual(summary["wards"]["1:1"]["groundwater_evidence"], "insufficient_data")
                self.assertIsNone(summary["wards"]["1:1"]["drain_segments_with_known_condition"])

    def test_acceptance_and_checksum_gates(self):
        self.csv_input("H7", self.groundwater(range(2019, 2022), "a", 77.002))
        self.config["datasets"]["H7"]["excludes_locked_flood_data"] = False
        with self.assertRaisesRegex(ValueError, "unlocked"):
            self.run_gate()
        self.register("H7", "synthetic")
        with self.assertRaisesRegex(ValueError, "real"):
            self.run_gate()
        self.register("H7")
        with (self.directory / "groundwater.csv").open("ab") as handle:
            handle.write(b"\n")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.run_gate()
        self.assertFalse((self.directory / "ward_evidence.json").exists())

    def test_rejects_non_real_rows_and_mismatched_wards(self):
        [row] = self.groundwater([2019], "a", 77.002)
        self.csv_input("H7", [("SYNTHETIC", *row[1:])])
        with self.assertRaisesRegex(ValueError, "non-real"):
            self.run_gate()
        self.csv_input("H7", [(row[0], "1:2", *row[2:])])
        with self.assertRaisesRegex(ValueError, "outside its assigned ward"):
            self.run_gate()
        self.m6_input({"1:1": self.reference["1:1"]})
        with self.assertRaisesRegex(ValueError, "ward-ID crosswalk"):
            self.run_gate()

    def test_rejects_invalid_assets_duplicate_observations_and_dates(self):
        [row] = self.groundwater([2019], "a", 77.002)
        self.csv_input("H7", [row, row])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_gate()
        self.csv_input("H7", [(row[0], row[1], "2019-02-30", *row[3:])])
        with self.assertRaisesRegex(ValueError, "calendar date"):
            self.run_gate()
        self.csv_input("H7", [row])
        self.csv_input("M7", [("REAL", "1:1", "2020-01-01", "asset", "sewer", "blocked")])
        with self.assertRaisesRegex(ValueError, "stormwater segment"):
            self.run_gate()


if __name__ == "__main__":
    unittest.main(verbosity=2)
