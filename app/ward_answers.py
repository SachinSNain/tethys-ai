"""Read-only answers drawn from the verified ward comparison rows."""

from dataclasses import dataclass, field
import re

from app.ward_report import BOUNDARY_SOURCE


@dataclass(frozen=True)
class Source:
    source_id: str
    label: str
    url: str | None = None


@dataclass
class Answer:
    status: str
    message: str
    metric_ids: tuple[str, ...] = ()
    rows: list[dict] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    notes: tuple[str, ...] = ()


TOPICS = {
    "susceptibility": r"(?:relative )?(?:flood )?susceptibility(?: scores?| share)?|high-class share|"
                      r"how susceptible (?:is this ward|are these wards)",
    "exposure": r"(?:population |resident )?exposure|residents in high-class areas|"
                r"how many (?:people|residents) live in high-class areas",
    "screening": r"screening(?: ranks?)?|(?:ward )?priority(?: ranks?)?|(?:drain[- ]cleaning|desilting|recharge)(?: ranking| priority)?",
    "coverage": r"(?:predictor |data |grid )?coverage|how much of (?:the ward|this ward|each ward) is covered|"
                r"how much of (?:the ward|this ward|each ward) has valid predictors",
    "population": r"(?:estimated |residential |2025 )?population(?: estimates?)?|"
                  r"how many (?:people|residents) live (?:here|in (?:this|the|each) ward)",
    "evidence": r"(?:reviewed )?flood (?:evidence|reports|records|sites|observations)|"
                r"how many (?:reviewed )?flood (?:reports|sites|observations) (?:are there|are recorded)",
    "groundwater": r"groundwater(?: evidence| status)?",
}

FIELDS = {
    "susceptibility": ("High-class share of scored area",),
    "exposure": ("Est. residents in high-class areas", "Est. population in ward"),
    "screening": ("Screening rank", "Rank range across weights", "Drain-cleaning ranking", "Recharge ranking"),
    "coverage": ("Area (km²)", "Within predictor extent", "Ward with valid predictors"),
    "population": ("Est. population in ward", "Est. population where predictors are valid", "Ward with population data"),
    "evidence": ("Assigned reviewed sites", "Assigned reviewed site-events"),
    "groundwater": ("Groundwater evidence",),
}

METRIC_IDS = {
    "susceptibility": ("high_class_share",),
    "exposure": ("exposed_population", "population_estimate_2025_on_valid_support"),
    "screening": ("screening_rank", "best_rank", "worst_rank", "drain_cleaning_status", "recharge_status"),
    "coverage": ("ward_area_km2", "predictor_extent_fraction_of_ward", "predictor_valid_fraction_of_ward"),
    "population": ("population_estimate_2025_on_valid_support", "population_estimate_2025_inside_valid_predictor_area",
                   "population_valid_fraction_of_ward"),
    "evidence": ("known_reviewed_flood_sites", "known_reviewed_site_events"),
    "groundwater": ("groundwater_status",),
}

TITLES = {
    "susceptibility": "Provisional relative susceptibility",
    "exposure": "Estimated residents in high-class areas",
    "screening": "Provisional ward screening",
    "coverage": "Predictor coverage for the selected wards",
    "population": "2025 residential population estimates",
    "evidence": "Reviewed flood evidence from 2022–2024",
    "groundwater": "Groundwater evidence for the selected wards",
}

NOTES = {
    "susceptibility": ("The share of scored ward cells in the city's top 10%. It is not a flood probability or forecast. "
                       "The model learned from BBMP's 2020-21 vulnerable list, which is not a list of confirmed floods.",),
    "exposure": ("WorldPop 2025 residents, split by area overlap with high-class cells. "
                 "This is where people live, not the number expected to be flooded.",),
    "screening": ("The rank combines high-class share and residents in high-class areas equally. The range shows how it "
                  "changes with other weights. It suggests where to look first. It is not a drain-cleaning or recharge "
                  "ranking, because both need evidence the project does not have.",),
    "coverage": ("Both percentages use total ward area. Grid extent measures where the grid reaches. "
                 "Valid predictor coverage measures where all retained bands have data.",),
    "population": ("WorldPop estimates use area-weighted allocation from available population cells. "
                   "The count inside valid predictor coverage is a residential estimate for that area.",),
    "evidence": ("Several dated observations can refer to one site. The counts include only sites assigned to one ward. "
                 "A zero means no assigned record in the reviewed inventory.",),
    "groundwater": ("All wards share one city-wide GWRA 2024 result, so it cannot show differences between wards. "
                    "No ward has enough direct observations.",),
}


def classify(question):
    phrase = " ".join(question.casefold().strip().strip("?.!").split())
    phrase = re.sub(r"^(?:show(?: me)?|compare|tell me about|what is|what are)\s+(?:the\s+)?", "", phrase)
    phrase = re.sub(r"\s+for (?:(?:the )?selected wards?|(?:this|each) ward)$", "", phrase)
    return next((topic for topic, pattern in TOPICS.items() if re.fullmatch(pattern, phrase)), None)


def answer_question(question, rows, evidence, evidence_links, manifest):
    """Use allowlisted intents and return citations beside the same values shown in the app."""
    if not rows:
        return Answer("needs_ward", "Select a ward in Compare wards first.")
    topic = classify(question)
    if topic is None:
        return Answer(
            "unsupported",
            "I can answer questions about relative susceptibility, residents in high-class areas, screening ranks, predictor coverage, 2025 population, reviewed flood evidence, or groundwater for the selected wards.",
            notes=("This project cannot give flood forecasts, probabilities or water depths.",),
        )

    ward_source = Source("gba_wards_2025", "2025 GBA ward boundaries", BOUNDARY_SOURCE)
    predictor_source = Source("phase2-stack-v0.3.0", "TETHYS-AI v0.3 · 30 m predictor-validity mask")
    ward_run = Source(manifest["version"], f"TETHYS-AI ward data · {manifest['version']} · provisional")
    sources = [ward_run]
    selected_evidence = []
    notes = NOTES[topic]
    status = "answered"

    if topic == "coverage":
        sources += [predictor_source, ward_source]
    elif topic == "population":
        doi = manifest["population_source"]["doi"]
        sources += [Source("worldpop_india_2025", "WorldPop Global2 R2025A v1 · 2025", f"https://doi.org/{doi}"),
                    predictor_source, ward_source]
    elif topic == "evidence":
        sources.append(Source("data/interim/flood_inventory.json", "TETHYS-AI reviewed flood inventory · 2022–2024"))
        selected_evidence = evidence
        for entry in evidence:
            for evidence_id in entry["Evidence IDs"].split(", "):
                if evidence_id in evidence_links:
                    sources.append(Source(evidence_id, evidence_id, evidence_links[evidence_id]))
        if evidence and not evidence_links:
            notes += ("Direct report links are unavailable for this snapshot. The evidence IDs are shown above.",)
    elif topic in {"susceptibility", "exposure", "screening"}:
        version = manifest["screening_version"]
        sources.append(Source(version, f"TETHYS-AI ward screening · {version} · provisional"))
        sources.append(Source("protocol-v2.1", "TETHYS-AI susceptibility map · protocol-v2.1 · provisional"))
        if topic != "susceptibility":
            doi = manifest["population_source"]["doi"]
            sources.append(Source("worldpop_india_2025", "WorldPop Global2 R2025A v1 · 2025", f"https://doi.org/{doi}"))
    elif topic == "groundwater":
        sources.append(Source("cgwb_bengaluru_aquifer", "CGWB Aquifer Management Plan of Bengaluru City (GWRA 2024), PDF pages 11, 14 and 130"))
        if all(row["Groundwater evidence"] == "Unknown" for row in rows):
            status = "unknown"

    values = [{key: row[key] for key in ("Ward", *FIELDS[topic])} for row in rows]
    return Answer(status, TITLES[topic], METRIC_IDS[topic], values, selected_evidence, sources, notes)
