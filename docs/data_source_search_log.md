# Search for more listed places: log

**1 December 2026.** Rules: [data_expansion_rules.md](data_expansion_rules.md), committed in `b883b9f` before this search. This file contains no model scores. **No new source was accepted.** Online searches cannot prove that no other list exists.

May 2025 items opened: 0. Some search results listed later articles. Their pages were not opened, and no May 2025 locations were used. Pages that refused automated reading were not opened another way.

| Source | What was checked | Decision |
| --- | --- | --- |
| [Citizen Matters, 5 June 2020](https://citizenmatters.in/bengaluru-rain-flooding-stormwater-drains-vulnerable-areas-list/) | Article opened. It links to the BBMP PDF already used and to a web map, which was not opened | **Already used** (PDF) |
| [Asianet Newsable, 7 June 2019](https://newsable.asianetnews.com/news/bengaluru-municipality-to-inspect-128-spots-prone-to-water-logging-psqckp) | Traffic police list of 128 spots. No place names or coordinates. It says only a few differ from BBMP's list | **Hold:** request the full list, then check for repeats |
| [Deccan Chronicle, 26 June 2019](https://www.deccanchronicle.com/nation/current-affairs/260619/bbmp-are-you-waiting-for-the-floods.html) | More than 43 police spots. No names or coordinates | **Hold:** request the full list |
| Deccan Herald articles [753332](https://www.deccanherald.com/india/karnataka/bengaluru/bbmp-identifies-182-flood-critical-spots-753332.html), [1217968](https://www.deccanherald.com/india/karnataka/bengaluru/bengaluru-traffic-police-bbmps-battle-plan-to-keep-city-flowing-1217968.html) and [3016438](https://www.deccanherald.com/india/karnataka/bengaluru/bengaluru-police-prepare-to-avoid-monsoon-chaos-3016438) | Automated reading refused. Counts in search results were not checked | **Not checked:** needs a person with a browser |
| [Current Science, 10 May 2021](https://www.currentscience.ac.in/Volumes/120/09/1441.pdf) (IISc and KSNDMC) | PDF text searched. Areas appear only on a small map and came from BBMP and other government bodies through KSNDMC | **Hold:** do not copy points from the map. Request the data, recorded depths and dates |
| [JEIMP, July-December 2023](https://journal.hmjournals.com/index.php/JEIMP/article/download/2718/2465/5032) | Describes flood-prone areas from surveys. The downloaded PDF was created on 7 October 2026, so this exact version cannot be dated before 1 May 2025. Its locations were not collected | **Hold:** needs proof of an earlier version and the survey data |
| [CAG Report 2 of 2021](https://cag.gov.in/en/audit-report/details/114419), appendices | Text search found drain maps and work records, but no list of flood-prone places. Two of 25 pages had little readable text | **No usable list found:** a person should check the two pages |
| [Frontiers in Earth Science, 24 May 2022](https://www.frontiersin.org/journals/earth-science/articles/10.3389/feart.2022.883842/full) | No flood-place table found in the article. Supplementary files were not checked; a summary says Table S3 has drain sensor locations | **Hold:** sensor sites alone are not flood labels |
| IISc/ICWaR ITRA urban flood monograph | Not opened because the site's security certificate had expired | **Not checked** |
| GitHub and ResearchGate leads | Not opened. Search results suggest they use BBMP or KSNDMC locations | **Not checked:** do not treat as independent |
| OpenCity flood-place lists | Not reopened. Earlier decisions still apply | **No change** |

## Possible new inputs
| Source | What was checked | Decision |
| --- | --- | --- |
| OpenCity drain maps | Page refused automated reading. Search results label the maps 2022 | **Hold:** they need proof that they show pre-2022 conditions. Keep them out of the pre-2022 benchmark unless that is found |
| KSNDMC rain gauges | [MDPI Water, 30 November 2022](https://www.mdpi.com/2073-4441/14/23/3900) used hourly data from 51 stations for 2010-2019. Its data statement, read in summary only, says data is available on request | **Request:** may support a pre-2022 rainfall input if coverage, coordinates and quality checks pass |
| OpenCity rainfall and gauge pages | Pages refused automated reading. Search results suggest area totals and gauge locations, not rain records for each station | **Not checked** |

## AI research reports, 1 December 2026
A team member ran Prompts 1 and 2 from the [AI research prompts](ai_research_prompts.md) and shared both reports. **These are AI findings. We did not reopen their sources or see the four saved files**, unless stated below. No new source was accepted. The report files are not in Git.

### Prompt 1: search for lists
The report found no CANDIDATE, 1 HOLD and 8 REJECT. It reported 16 results discarded under the May 2025 rule, and about 11 more by its helper. These may overlap.

| Lead | Reported | Our decision |
| --- | --- | --- |
| [The News Minute, 30 August 2018](https://www.thenewsminute.com/karnataka/bengaluru-will-see-moderate-rainfall-year-flooding-still-possibility-87527): a KSNDMC list | Place names printed under "low-lying areas". About 168 lines by a manual count, with at least 4 repeats. No coordinates. Overlap, version date and reuse terms not checked | **Hold.** Ask KSNDMC for the original, its date and method. It must show these are flood places, not just low ground. A list made only from elevation is rejected |
| World Bank document dated 19 August 2024, citing WRI India: 372 flood hotspots and 1,167 flood events, 2013-2020 | Totals only. The report says the person who wrote it did not open the documents. No places or coordinates seen | **Not checked.** Ask WRI India for the data, its sources and method |

Where the report differs from our own checks:
- It did not find the 128-spot police figure. We had opened the 7 June 2019 Asianet article above, which gives it.
- It lists the Current Science paper as REJECT after seeing only a search snippet. We had searched the PDF's text. **Our decision stays Hold.**

### Prompt 2: pages saved by a person
This updates the "Not checked" row above for the three Deccan Herald articles.

| File | Reported | Our decision |
| --- | --- | --- |
| Deccan Herald, 10 August 2019 | BBMP: 182 flood-vulnerable spots. No full list or coordinates | **Hold:** request the list |
| Deccan Herald, 12 May 2023 | Traffic police: 65 waterlogging-prone places. No full list or coordinates | **Hold:** request the list |
| Deccan Herald, 10 May 2024 | Traffic police: 113 waterlogging spots. No full list or coordinates | **Hold:** request the list |
| OpenCity drain map catalogue page | 13 map files. Page created 4 September 2023 and updated 25 November 2025. No survey date, method or proof of pre-2022 conditions | **Hold** |

The second OpenCity page, for rain gauges, was not among the four files reviewed.

**Do not add these totals together.** The lists may overlap.
