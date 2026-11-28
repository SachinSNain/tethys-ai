"""Workstream B candidate records: September 2022 news evidence (docs/cohort_expansion_plan.md).

    python -m scripts.evidence_candidates_b

Writes data/evidence/candidates/claude_B_<date>.json. Quotes come from the four articles that
could be read on 29 Nov 2026: three News Minute (TNM) articles and one Quint article. The
Deccan Herald pages refused automated reads (HTTP 403) and the Udayavani page has been
removed, so leads that rest only on those sources are listed as unverified, not proposed.
Geometry comes from the local OSM 2021-01-01 gazetteer (runs/evidence_geocoding/v0.1); the
reviewer confirms event-period geometry with the OSM history API. The inventory is unchanged.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq
import shapely
from pyproj import Transformer
from shapely import wkt
from shapely.geometry import mapping

ROOT = Path(__file__).resolve().parents[1]
GAZETTEER = ROOT / "runs/evidence_geocoding/v0.1/osm2021_gazetteer.parquet"
OUT = ROOT / "data/evidence/candidates"
DATE = "2026-11-29"
EVENT = {"event_id": "bengaluru-2022-09-05", "event_date_ist": "2022-09-05",
         "event_window_ist": ["2022-09-04", "2022-09-05"]}
SRC = {
    "tnm_167535": {"source_id": "tnm_sep22_167535", "publisher": "The News Minute", "published": "2022-09-05",
                   "url": "https://www.thenewsminute.com/article/bengaluru-flooded-again-after-rains-marathahalli-orr-under-water-167535"},
    "tnm_167536": {"source_id": "tnm_sep22_167536", "publisher": "The News Minute", "published": "2022-09-05",
                   "url": "https://www.thenewsminute.com/article/bengaluru-flooded-after-rains-traffic-advisory-issued-people-asked-stay-home-167536"},
    "tnm_167602": {"source_id": "tnm_sep22_167602", "publisher": "The News Minute", "published": "2022-09-06",
                   "url": "https://www.thenewsminute.com/amp/story/karnataka/bengaluru-rains-upscale-apartments-flooded-ceos-evacuated-tractors-167602"},
    "quint": {"source_id": "quint_sep22_lakes", "publisher": "The Quint", "published": "2022-09-05",
              "url": "https://www.thequint.com/climate-change/rains-in-bengaluru-continue-to-wreak-havoc-three-lakes-overflow-into-homes"},
}

# (key, place, draft ids, sources+quotes, feature selector, kind, status, mechanism, confidence, note)
LEADS = [
    ("spice-garden-hal-airport-road", "Spice Garden, HAL Airport Road towards Kundalahalli", ["LA-018"],
     [("tnm_167536", "a heavy water logging in spice garden towards kundanahalli traffic movement is very slow.")],
     ("node", 2477336839), "point", 50, "pending_geocode_review", "pluvial", "official",
     "HAL Airport Traffic Police tweet quoted by TNM; point is the event-area Spice Garden bus stop on HAL Airport Road. "
     "The reported stretch 'towards Kundanahalli' may exceed 50 m; reviewer to confirm extent."),
    ("rainbow-drive-layout", "Rainbow Drive Layout, Sarjapur Road", ["LA-002"],
     [("tnm_167536", "On Monday morning, after rainfall through the night, around 30 apartment complexes are still inundated with water"),
      ("quint", "Fire fighters evacuate residents from flooded Rainbow Drive Layout after heavy monsoon rains at Sarjapur")],
     ("area", 101573097), "polygon", None, "context_only", "pluvial", "corroborated",
     "Gated layout mapped as one OSM polygon (15.5 ha). Polygon-site candidate if the benchmark adds polygon support."),
    ("sunny-brooks-layout", "Sunny Brooks Layout, Sarjapur Road", ["LA-003"],
     [("tnm_167536", "This is from the posh Sunny Brooks Layout at Sarjapur road.")],
     ("area", 469401559), "polygon", None, "context_only", "pluvial", "likely",
     "Embedded tweet (5 Sep 2022) shown in a flooding article; the quoted text has no flood word. Polygon (20.7 ha)."),
    ("divyasree-77-place", "DivyaSree 77 Place, Yemalur Main Road (Marathahalli)", ["LA-009"],
     [("tnm_167602", "Around 100 cars are floating in the parking space."),
      ("tnm_167602", "The water started entering the basement at 2 am in the night")],
     ("area", 636489361), "polygon", None, "context_only", "uncertain", "corroborated",
     "Basement inundation of a 3.1 ha complex; surface flooding mechanism not stated. Polygon-site candidate."),
    ("greenwood-regency-sarjapur", "Greenwood Regency, Sarjapur Road", ["LA-011"],
     [("tnm_167535", "Residents of Greenwood Regency in Sarjapura road move their vehicles out of the basement.")],
     ("area", 129732438), "polygon", None, "excluded", "uncertain", "likely",
     "Quote does not state flooding; held out unless another source confirms water."),
    ("balagere-panathur-road-disha", "Road opposite Disha apartment, Balagere-Panathur", ["LA-013"],
     [("tnm_167535", "The road opposite Disha apartment in Balagere Panathur was also inundated with vehicles trying to traverse through waterlogged roads that had thigh-deep rainwater.")],
     ("area", 702716215), "frontage", None, "ambiguous_geocode", "pluvial", "corroborated",
     "Disha Central Park (OSM residential polygon) locates the place; the inundated road segment along its frontage "
     "is not resolved to 50 m. Site may coincide with the existing Balagere-Vibgyor lead; reviewer to check."),
    ("marathahalli-flyover-orr", "Roads to Marathahalli flyover, Outer Ring Road", ["LA-006"],
     [("tnm_167535", "the roads to the Marathahalli flyover were under water, completely cutting the flyover to vehicles.")],
     ("node", 442065763), "corridor", 300, "context_only", "pluvial", "corroborated",
     "Both flyover approaches on ORR; corridor-scale uncertainty."),
    ("ecospace-orr", "ORR Bellandur near Eco Space", ["LA-005"],
     [("quint", "ORR Bellandur near Eco Space saw severe flooding due to rainwater that overflowed from stormwater drains and manholes."),
      ("tnm_167536", "At ground zero eco space 9:15 AM.")],
     None, "existing", None, "context_only", "pluvial", "corroborated",
     "Additional sources for the existing inventory observation eco-2022-09-05 (same site and event); not a new site."),
    ("hallenayakanahalli-lake-streets", "Streets by Hallenayakanahalli lake and drain to Hadosiddapura lake", ["LA-036"],
     [("quint", "The Hallenayakanahalli lake overflowed and the stormwater drain, connecting this lake and the Hadosidapura lake, flowed onto the streets")],
     None, "area", None, "excluded", "lake_overflow", "corroborated",
     "Lake overflow: recorded for audit, excluded from the pluvial benchmark (plan rules)."),
    ("varthur-lake-flooding", "Varthur, lake surroundings", ["LA-015"],
     [("quint", "The lake in Varthur caused major flooding. Boats and canoes were deployed to transport people stuck in the floods.")],
     None, "area", None, "excluded", "lake_overflow", "corroborated", "Lake overflow; excluded from the pluvial benchmark."),
    ("epsilon-residential-villas", "Epsilon Residential Villas, Yemalur", ["LA-001"],
     [("tnm_167602", "Upscale apartment buildings and gated communities like Divyasree 77 Place, Epsilon Residential Villas, and Rohan Jharoka were among the worst hit by the torrential rains.")],
     None, "area", None, "ambiguous_geocode", "pluvial", "corroborated",
     "Not mapped in the 2021 OSM snapshot; needs an event-period outline before it can be a polygon site."),
    ("rohan-jharoka-yemalur", "Rohan Jharoka, Yemalur/Kempapura", ["LA-027"],
     [("tnm_167602", "Upscale apartment buildings and gated communities like Divyasree 77 Place, Epsilon Residential Villas, and Rohan Jharoka were among the worst hit by the torrential rains.")],
     ("way", 193664736), "area", None, "ambiguous_geocode", "pluvial", "corroborated",
     "Complex mapped only by buildings and its service road (Rohan Jharoka Road); no outline."),
    ("ramagondanahalli-apartments", "Apartments in Ramagondanahalli", ["LA-026"],
     [("tnm_167602", "inflatable boats being used to evacuate residents from their apartments in Ramagondanahalli.")],
     ("node", 1170262388), "area", None, "context_only", "pluvial", "corroborated", "Village-scale place; apartments not named."),
    ("indiranagar-sep22", "Indiranagar", ["LA-029"],
     [("tnm_167535", "Indiranagar, too, saw major inundation, with water levels of the rainwater submerging cars upto the wheels.")],
     None, "area", None, "context_only", "pluvial", "corroborated", "Neighbourhood-scale; no street named."),
]
AREA_LISTS = [  # Named only in lists of affected areas: context, no geometry proposed.
    ("tnm_167536", ["Spice Garden in Old Airport Road", "Borewell Road", "DNA Apartments and surrounding areas",
                    "Forum Value mall and surrounding areas", "Thubrahalli Extension",
                    "Munnekolala (PR layout, Shanthinikethan Colony)", "Balagere Main Road and the surrounding areas"],
     "On Monday morning, after rainfall through the night, around 30 apartment complexes are still inundated with water"),
    ("tnm_167535", ["Sarjapur road", "Silk Board", "HSR Layout", "Varthur", "Eco Space", "Bellandur", "Doddakanneli"],
     "Mahadevpura area has been worst affected with Sarjapur road, Silk Board, HSR Layout"),
    ("quint", ["Bellandur", "Sarjapur Road", "Whitefield", "Outer Ring Road (ORR)", "BEML Layout"],
     "The most affected areas include Bellandur, Sarjapur Road, Whitefield, Outer Ring Road (ORR), and BEML Layout."),
]
UNREADABLE = {
    "deccanherald.com (8 articles: S03, S04, S07, S08, S11, S12, S13 and the live blog)": "HTTP 403 to automated reads",
    "udayavani.com (S05)": "article removed (page not found)",
}


def main():
    gaz = {(r["osm_type"], r["osm_id"]): r for r in pq.read_table(GAZETTEER).to_pylist()}
    to_lonlat = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
    records = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for key, place, drafts, quotes, feature, kind, radius, status, mechanism, confidence, note in LEADS:
        record = {"evidence_id": f"{key}-2022-09-05", "site_id": key, **EVENT, "place": place,
                  "draft_evidence_ids": drafts,
                  "sources": [SRC[s] | {"quote": q} for s, q in quotes],
                  "longitude": None, "latitude": None, "positional_uncertainty_m": radius,
                  "geometry_role": None, "location_source": None, "polygon_lonlat": None,
                  "polygon_support_candidate": kind == "polygon",
                  "observed_condition": "flooding or waterlogging on the night of 4-5 Sep 2022",
                  "mechanism": mechanism, "confidence": confidence, "proposed_status": status,
                  "proposer": "claude-code", "proposed_at": now, "notes": note,
                  "review": {"reviewer": None, "decision": None, "notes": None, "reviewed_at": None}}
        if key == "ecospace-orr":
            record["evidence_id"] = "eco-2022-09-05"
            record["notes"] = note
            record["additional_sources_for_existing_observation"] = True
        if feature:
            row = gaz[feature]
            record["longitude"], record["latitude"] = round(row["lon"], 7), round(row["lat"], 7)
            record["location_source"] = {"type": f"osm_{row.get('area_from') or row['osm_type']}", "id": row["osm_id"],
                                         "version": row["version"], "timestamp": row["timestamp"][:10],
                                         "snapshot": "osm_geofabrik_india_210101 (pre-event; confirm event-period version)"}
            geometry = wkt.loads(row["wkt"])
            if kind == "polygon" or kind == "frontage":
                ring = shapely.transform(geometry, lambda c: __import__("numpy").column_stack(to_lonlat.transform(c[:, 0], c[:, 1])))
                record["polygon_lonlat"] = mapping(ring)
                centroid = geometry.centroid
                far = max(centroid.distance(shapely.Point(p)) for p in shapely.get_coordinates(geometry.boundary))
                record["positional_uncertainty_m"] = round(far)
                record["geometry_role"] = f"centroid of the OSM outline '{row['name']}' ({round(row['area_m2'] / 1e4, 1)} ha)"
            elif kind == "point":
                record["geometry_role"] = f"OSM {row['osm_type']} '{row['name']}'"
            else:
                record["geometry_role"] = f"reference feature '{row['name']}' ({kind}-scale place)"
        records.append(record)
    for source, places, quote in AREA_LISTS:
        for place in places:
            records.append({"evidence_id": None, "site_id": None, **EVENT, "place": place, "sources": [SRC[source] | {"quote": quote}],
                            "proposed_status": "context_only", "mechanism": "pluvial", "confidence": "corroborated",
                            "notes": "Named only in a list of affected areas; no location proposed.", "proposer": "claude-code",
                            "proposed_at": now, "review": {"reviewer": None, "decision": None, "notes": None, "reviewed_at": None}})
    summary = {"proposed_for_review": sum(r["proposed_status"] in ("pending_benchmark_freeze", "pending_geocode_review") for r in records),
               "polygon_site_candidates": sum(bool(r.get("polygon_support_candidate")) for r in records),
               "by_status": {s: sum(r["proposed_status"] == s for r in records) for s in sorted({r["proposed_status"] for r in records})}}
    OUT.mkdir(parents=True, exist_ok=True)
    payload = {"workstream": "B", "event": "September 2022 (night of 4-5 Sep)", "proposer": "claude-code", "created": now,
               "inventory_unchanged": True, "summary": summary, "unreadable_sources": UNREADABLE,
               "geocoder": "runs/evidence_geocoding/v0.1/osm2021_gazetteer.parquet", "records": records}
    path = OUT / f"claude_B_{DATE}.json"
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    print(path, json.dumps(summary))


if __name__ == "__main__":
    main()
