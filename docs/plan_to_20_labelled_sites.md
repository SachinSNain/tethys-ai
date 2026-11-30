# Plan to reach 20 labelled flood sites

**Updated 30 November 2026 · For the teammates finding, reviewing and merging flood sites**

Start here. You do not need any earlier chats. If this plan differs from the [older worksheet](labelling_worksheet_to_20.md), use this plan. The full rules are in the [cohort expansion plan](cohort_expansion_plan.md).

## 1. Where we are

**We have 14 labelled sites.** We count each `site_id` with at least one `pending_benchmark_freeze` record in the [inventory](../data/interim/flood_inventory.json). Another flood date at a labelled site does not add a site.

| | If Marathahalli stays | If it goes on hold |
| --- | ---: | ---: |
| Labelled now | 14 | 13 |
| **New sites needed for 20** | **6** | **7** |
| Still needed if Cantonment and Salem are added | 4 | 5 |

- **Marathahalli:** the flood is confirmed, but the police posts do not say which HAL underpass flooded. The two possible places are about 4.4 km apart. Aryan needs to decide whether to keep it or put it on hold. See the [sign-off sheet](cohort_signoff_2026-11-29.md#open-question-after-sign-off).
- **20 is a milestone.** The project calls anything below 30 sites data-limited. Do not loosen the rules to reach 20.

## 2. Choose your role first

**The same person cannot do both jobs for the same site.** You can collect evidence for one site and review a different one.

| Job | What you do | Who cannot do it |
| --- | --- | --- |
| **Evidence** | Find sources, photos and locations, and help write records | Anyone who will review that site |
| **Independent review** | Check the exact final record and make a decision | Anyone who proposed, researched, wrote or corrected that site |
| **Sign-off** | Sachin decides on the accepted record. Preferably, Sachin is not also its reviewer | Nobody else can fill in Sachin's decision |
| **Merge and audit** | Add approved records and run the checks | Anyone without Sachin's actual decision |

A new AI chat is not automatically independent. Claude Code proposed Cantonment, and other Claude chats worked on it, so a Claude chat can only do an extra check. Codex proposed Salem, and Claude has also worked on it. **If you plan to review a site, read only its record, sources and raw evidence. Skip its findings in section 4, section 5 or section 6.**

| Task | Person | Status or date |
| --- | --- | --- |
| Cantonment: collect missing evidence | | |
| Cantonment: independent review (different person) | | |
| Salem: collect photo evidence | | |
| Salem: review new evidence (see section 5) | | |
| Other candidates: evidence | | |
| New site search | | |
| Marathahalli decision | Aryan | |
| Storm-group decision (section 4) | | |
| Sign-off | Sachin | |
| Merge and audit | | |

## 3. Rules for every site

A site needs all seven:

1. **Flood:** a source explicitly reports flooding, waterlogging or standing water there, or dated media clearly shows it. Slow traffic, a diversion or rain alone is not enough.
2. **Date:** the flood was between 1 January 2022 and 31 December 2024, India time. A post time does not prove when its media was recorded or when the flood started.
3. **Source:** either an official source explicitly reports flooding there (`official`), or at least two independent sources report the same flood there (`corroborated`). Copies of one post or article count as one source.
4. **Place:** the evidence identifies the exact place. The point uses OpenStreetMap (OSM) as it was on the flood date.
5. **Distance:** an uncertainty of 50 m or less covers where the reported water could have been. OSM locates a structure; it does not show where the water was.
6. **Cause:** rain-related surface or road flooding. Check for sewage, lake or river overflow, burst pipes, roadworks and blocked drains.
7. **Duplicates:** the same flood is not counted twice. Another flood date is not proof of this one.

**Also:**
- **Do not search for, use or save May 2025 content. It is reserved for final testing.** If you come across it, close it and record only the number of items discarded.
- Open sources normally. Do not bypass logins, paywalls or blocks, read hidden page code, or use archive or cached copies to get around them. Search results and AI summaries are only leads.
- To match a photo to a place, look for at least two fixed features, such as statues, signs, walls or bridge shapes. Save the comparison link and image date. Images from outside 2022-2024 can only help identify the place. Check whether anything changed.
- If something essential is missing or unclear, choose `hold`. Do not keep asking new reviewers for a yes. Ask for another review only if there is new evidence, the record is corrected, or the team agrees on a general rule.
- **Distance rule:** the team has not agreed whether an official report naming a small underpass can support 50 m on its own. Geddalahalli was accepted partly on that basis; Salem's reviewer did not accept it for Salem. If you agree on a rule, write it down and check all labelled sites against it.

Before you start, read the [claims ledger](../data/evidence/candidates/claims_ledger.csv). Add a row for the place and flood date unless someone has already claimed that work. If they have, ask for their findings first. Codex has claimed photo checks for Salem, Sahakar Nagar, Benniganahalli, Okalipuram, Anand Rao Circle and Jakkur. Its batch 08 file was not in this copy of the project on 30 November.

Save important screenshots and original media somewhere the team can access. Include links and dates. Hide personal account details and avoid sharing readable number plates, but do not cover evidence such as the post, water or landmarks. Keep the unedited originals private.

## 4. Priority 1: Cantonment

**Status: a draft is ready for independent review, but the storm group must be checked first.** It is not labelled.

- **Draft:** [claude_X_2026-11-30_cantonment.json](../data/evidence/candidates/claude_X_2026-11-30_cantonment.json)
- **Evidence ID:** `cantonment-railway-bridge-2024-10-21`
- **New point:** `12.994462950, 77.595882700`, with a proposed uncertainty of 50 m. Do not use the older point in the middle of the four tunnels.
- **Police post:** [High Ground Traffic Police, 21 October 2024](https://x.com/highgroundtrfps/status/1848191418998960397). Its ID gives a post time of 08:05:46 IST.
- **Same post in the news:** [Oneindia](https://www.oneindia.com/bengaluru/bengaluru-traffic-advisory-find-out-which-areas-are-affected-and-roads-closed-3965701.html). These count as one source.

**What we found:** screenshots from the police media show brown water between a drain grating and a railway underpass. OSM had an elephant statue (node 11282630691) and a Thimmaiah statue (node 7255929407) near the point before the flood. From the tunnel mouth, the map puts them in the same order as the photo. This strongly suggests the northbound approach at Millers Road, but **it has not been checked against Street View or by an independent reviewer**. The proposer saw screenshots from the videos, not the full videos.

### Evidence collector: complete these checks

- [ ] Save the original photos and videos, if available, plus a full screenshot of the post. They are not stored with the draft.
- [ ] Open [Google Maps at the new point](https://www.google.com/maps?q=12.994462950,77.595882700). In Street View, face roughly south. Find both statues, the striped median and the drain grating.
- [ ] Save the Street View links, screenshots and image dates. Write down both matches and differences. Check the Bore Bank Road bridge, about 1 km away, as another possibility. One Street View image labels the road at the older point "Jayamahal Main Rd". Check whether this is only a naming difference.
- [ ] Find the grating and measure its distance from the new point. Watch the full videos and note the water's edges. **In one clip, a thin sheet of water appears beyond the grating, and its end is not visible.** A road node 49.0 m south of the point is almost at the 50 m limit. If the reported water could reach beyond 50 m, do not pass the site as it is.
- [ ] Check the rain's timing and the cause. Look for sewage, roadworks and drainage problems. The post mentions a "water blockage", which does not prove the cause. [ETV Bharat](https://www.etvbharat.com/en/!state/bengaluru-rains-update-monday-enn24102101187) reports rain on Sunday night and flooding at Millers Road, but does not name the bridge or underpass.
- [ ] Read the [21 October Deccan Herald article](https://deccanherald.com/amp/story/india%2Fkarnataka%2Fbengaluru%2Fbengaluru-rains-waterlogging-slow-moving-traffic-tree-falls-disrupt-normal-life-as-imd-issues-orange-alert-3241096). An earlier check reported that it lists Millers Road underpass as flooded and Cantonment railway bridge separately under slow traffic. Check whether it treats them as different places.
- [ ] Read the [22 October Deccan Herald article](https://deccanherald.com/amp/story/india%2Fkarnataka%2Fbengaluru%2Finfra-woes-knock-on-doors-at-dawn-as-rain-pounds-bengaluru-3242438) to check when the rain started and stopped.

Street View findings: ________

Water edges and grating distance: ________

Cause and rain timing: ________

### Team: fix the storm group before the final review

The draft uses event group `bengaluru-2024-10-21`, with a window of 21 October only. Sahakar Nagar, Thindlu and Bhoopasandra are in the same group, but say "Night of October 21–22". Cantonment was reported that morning, so it may be from a different storm.

- [ ] Use dated evidence to decide which records share a storm. Do not change dates just to make them match.
- [ ] Check KR Circle, Panathur and the older Cantonment record too. They are in this group but have no window. **Merging the draft as it is would give all three its 21 October window.**
- [ ] Plan how to replace the older `cantonment-bridge-2024-10-21` record. It covers the same observation. It should become `superseded` only after the new record is merged. The status script only allows this if both records have the **same event ID and date**. If the new record's group changes, agree on a documented fix for the older record first. Do not bypass the script's check.
- [ ] Make any evidence-based changes to the draft **before** the review. If it changes later, the new version needs another independent review.

Decision, evidence and person: ________

### Independent reviewer: review the exact final draft

Use someone who has not worked on Cantonment. Send them the [Cantonment review prompt](cantonment_independent_review_prompt.md), which includes the seven rules and all the checks below. Give them the final JSON, sources, raw media, OSM history and Street View evidence. **Do not give them this plan, old reviews or a preferred result.** They need to check the record's claims themselves.

Ask them to:
1. Check all seven rules, including evidence against the record. The team can copy section 3 for them, without the rest of this plan.
2. Check the post time. The calculation is `floor(post ID / 4194304) + 1288834974657`, which gives UTC milliseconds. Use exact integer arithmetic, then convert to IST. This is only the post time.
3. Check the statues, traffic direction, other bridges and any photo differences.
4. Recalculate the point: the EPSG:32643 midpoint of OSM way [764327045 v4](https://www.openstreetmap.org/way/764327045/history), using nodes [1568898440 v5](https://www.openstreetmap.org/node/1568898440/history) and [1568898460 v3](https://www.openstreetmap.org/node/1568898460/history).
5. Check both statue histories: [elephant](https://www.openstreetmap.org/node/11282630691/history) and [Thimmaiah](https://www.openstreetmap.org/node/7255929407/history).
6. Check the claimed distances to the far end of the [northbound tunnel](https://www.openstreetmap.org/way/143364234/history) ([node 660676763](https://www.openstreetmap.org/node/660676763/history), 42.1 m) and to the [upstream node](https://www.openstreetmap.org/node/2105846890/history) (49.0 m). Decide whether 50 m covers all the reported water.
7. Check the cause, storm group, window and plan for the older record.

Then follow section 7.

## 5. Priority 2: Salem

**Status: on hold.** Use the Codex record `salem-orr-2023-10-09` in [codex_A_2026-11-29_followup.json](../data/evidence/candidates/codex_A_2026-11-29_followup.json). Do not use the rejected duplicate in `claude_A2_2026-11-29.json`.

A Gemini review said `hold`. It said it had not worked on Salem before. The flood, date, official source and cause passed. Duplicates also passed, but the project files still need checking before any merge. The point was unclear because Gemini could not open OSM. The distance was unclear because nothing showed that the water stayed within 45 m. Claude Code later matched the point and both crossings, each 11.1 m away, to OSM history. A reviewer still needs to check this, and it does not settle the distance.

- [ ] Ask for Codex's batch 08 photo findings first.
- [ ] Open the [police post](https://x.com/Jointcptraffic/status/1711396186610143320), shared at 20:30:21 IST on 9 October 2023 according to its ID. Save the full post and original photo. [Oneindia](https://www.oneindia.com/bengaluru/bengaluru-weather-alert-will-it-rain-today-evening-3655503.html) embeds the same post, so it is not a second source.
- [ ] Match at least two fixed features to dated Street View images near [the proposed point](https://www.google.com/maps?q=12.973000298,77.6986687124). Find the water's edges and check whether 45 m is justified.
- [ ] Save the history of OSM ways [23515902](https://www.openstreetmap.org/way/23515902/history), [1188322173](https://www.openstreetmap.org/way/1188322173/history) and [1188322179](https://www.openstreetmap.org/way/1188322179/history), and their nodes.
- [ ] Give the new evidence to the same Gemini reviewer, or to a teammate who has not worked on Salem. If the photo does not help and there is no agreed distance rule, leave it on hold.
- [ ] Keep all earlier decisions. Sachin must see them, along with any new review.

Findings and decision: ________

## 6. Priority 3: Find at least 4-5 more sites

This is how many more we need **if both Cantonment and Salem are added**. If they are not, we need 6-7.

### Check these existing leads

**All ten are on hold. None is ready to merge.** For the first five, earlier checks matched the proposed points to OSM history. Banaswadi's point was on the road mapped at the flood date. These checks do not prove where the water was, and each independent reviewer must repeat them. The last four sites have no accepted point.

| Site and flood date | What to find | Start here |
| --- | --- | --- |
| **Maharani**, 6 May 2024 | Who reported this underpass? Are the two sources independent? Is 50 m justified? Do not use text hidden behind the paywall | [Indian Express](https://indianexpress.com/article/cities/bangalore/bengaluru-heavy-rains-waterlogging-traffic-blocks-flight-delays-9313175/), [Mint](https://www.livemint.com/news/india/bengaluru-rains-waterlogged-roads-fallen-trees-hailstorm-grip-city-days-after-severe-water-crisis/amp-11715006817058.html) |
| **Horamavu ORR**, 9 Oct 2023 | An official or second source, the correct carriageway and support for 40 m. Do not confuse it with the railway underpass about 785 m away | [Moneycontrol](https://www.moneycontrol.com/news/business/heavy-rain-lashes-bengaluru-electronics-city-flyover-towards-city-closed-11504961.html) |
| **Kino Theatre**, 2 Jun 2024 | The bus's date and exact location, an official or second source, and support for 45 m. A Seshadripuram report does not prove it was Kino | Bangalore Mirror [article](https://bangaloremirror.indiatimes.com/bangalore/civic/downpour-brings-bengaluru-to-screechy-halt-on-sunday/amp_articleshow/110645652.cms) and [follow-up](https://bangaloremirror.indiatimes.com/bangalore/civic/bengaluru-records-wettest-june-day-in-133-years/articleshow/110677873.cms) |
| **Cauvery Junction**, 6-7 Nov 2023 | Exact wording, credited source, an official or second source, and support for 35 m | [Times of India](https://timesofindia.indiatimes.com/city/bengaluru/rain-does-it-again-crawling-traffic-flooded-houses-and-underpasses/articleshow/105054080.cms) |
| **Nagawara**, 31 Jul 2024 | An official or second source, which part flooded at ground level, the cause and support for 50 m. Compare it with the unlabelled `nagavara-junction`, about 13 m away. If they are the same place, use that ID | [Asianet](https://newsable.asianetnews.com/amp/karnataka-news/bengaluru-rains-roads-flooded-vehicles-damaged-after-heavy-downpour-vkp-shiwxc) |
| **Banaswadi petrol bunk**, 6 Nov 2023 | The police source, the bunk there in 2023, the flooded stretch and support for 50 m. A report quoted a News24 advisory, but its full link is missing and it has not been verified | [Kannada Prabha](https://www.kannadaprabha.com/karnataka/2023/Nov/06/bengaluru-rains-bengaluru-traffic-police-issues-advisory-to-avoid-traffic-congestion-areas-and-water-logged-roads-505793.html) |
| **Vidya Shilpa service road**, 6 Nov 2023 | The exact place and water extent. The police video shows a tunnel and an open road, which may be different places. Check the Bellary Road railway crossing near `13.0927, 77.5971`; it is only a lead. Look for yellow-and-black tunnel panels, a mural wall and NCC metro barriers. A long flooded stretch may not fit within 50 m | [Police post](https://x.com/blrcitytraffic/status/1721508271025201421), posted at 18:12:10 IST |
| **Srirampura**, 6-7 Nov 2023 | Independent or official sources, the right underpass and the water's location. India Today names no source for this claim. The tunnel near Mill Corner Road (OSM way 752960709) is only a lead | [India Today](https://www.indiatoday.in/cities/bengaluru/story/bengaluru-heavy-rain-roads-flooded-traffic-slows-down-2459045-2023-11-07), [Times of India](https://timesofindia.indiatimes.com/city/bengaluru/rain-does-it-again-crawling-traffic-flooded-houses-and-underpasses/articleshow/105054080.cms) |
| **Windsor Manor**, 15 Oct 2024 | The original police post, the correct bridge and where the water was. Two possible bridges are about 64 m apart | [The News Minute](https://www.thenewsminute.com/karnataka/bengaluru-holiday-declared-for-city-schools-on-oct-16-amid-heavy-rainfall) |
| **Jayaram Das Junction**, 19-20 Oct 2024 | The exact location, flooded sides and whether the reports are independent. Use one site ID if `jayaram-das-junction-mysuru-road` and `jayaramdas-junction` are the same place | [New Indian Express](https://www.newindianexpress.com/states/karnataka/2024/Oct/21/rain-woes-continue-to-haunt-bengaluru), [Vijay Karnataka](https://vijaykarnataka.com/news/bengaluru-city/bengaluru-rains-cause-disruption-at-many-places-lake-like-silkboard-junction-city-weather-prediction/articleshow/114402132.cms) |

**Separate Horamavu date:** browser and article checks reported that [Deccan Herald](https://www.deccanherald.com/india/karnataka/bengaluru/rain-cripples-parts-of-city-traffic-paralysed-roads-waterlogged-3007385) names Horamavu underpass in its 3 May 2024 flood report. It does not say which underpass, and cannot prove the October 2023 flood.

### Look for new sites

**Start with police posts that include photos or videos.** They can help prove both the flood and where the water was.

1. Search X for posts by `@blrcitytraffic`, `@Jointcptraffic`, `@BlrCityPolice` and local traffic police stations. Check that each account is genuine.
2. Use searches such as `from:blrcitytraffic waterlogging since:2024-10-01 until:2024-11-01`. Try other dates in 2022-2024, and words such as `water logging`, `underpass`, `flooded` and `ಜಲಾವೃತ`. Do not include May 2025 in any search.
3. Prioritise posts that show landmarks and the water's edges. Look for news reports too, but do not count copies of the police post as more sources.
4. Check the ledger, [inventory](../data/interim/flood_inventory.json) and [candidate files](../data/evidence/candidates/) for the place and its other names.

Do not add these labelled sites again: Devinagar, Geddalahalli, Kadubeesanahalli, Kalyan Nagar, Khoday/KSR Railway Subway, KR Circle, Lingarajapuram, Lowry, Marathahalli ORR, Panathur, Ramamurthy Nagar, RR Nagar Arch, Shivananda Circle and Thindlu/Kodigehalli.

Do not prioritise these unless you find new evidence that fixes the earlier problem: Le Meridien/Sankey Road, Spice Garden, the open Khoday ramp, Ecospace, Rainbow Drive, Jayanthi Nagar, Vaddarapalya and Jaipuria Junction.

### Evidence form: copy this for each site

| Field | Your findings |
| --- | --- |
| Site and flood date | |
| Evidence collector | |
| Source link, account or publisher, and post or publication time | |
| Exact quote naming the place and flood | |
| Who is credited for this exact claim? | |
| Official source, or independent second source? Explain why | |
| Photo or video link, and what it shows | |
| At least two fixed-feature matches, with links and image dates | |
| Differences or other possible places | |
| OSM IDs, versions, point and calculation | |
| Water edges and farthest possible distance from the point | |
| Cause, and other causes checked | |
| Duplicates or nearby labelled sites | |
| What is still missing? | |
| Suggested next step: hold, or write a final record | |
| May 2025 items discarded (number only) | |

**Found enough evidence?** Write or update the candidate record using the contract in the [cohort expansion plan](cohort_expansion_plan.md#candidate-record-contract). Keep the original proposer on existing records, note any changes, and leave the review blank. Then move to section 7.

## 7. Review and approval

1. **Freeze the final record.** Give it and its raw evidence to an independent reviewer. Do not include earlier reviews or a preferred result.
2. **The reviewer checks all seven rules** and marks each one PASS, FAIL or UNCLEAR. Any FAIL or UNCLEAR rules out both accept decisions.
3. **Use their actual decision:**

   | Decision | What to do |
   | --- | --- |
   | `accept` | All seven rules pass and nothing needs changing. Continue to Sachin |
   | `accept_with_changes` | All seven rules pass, but the record needs evidence-based corrections. Make them, then get the **new version independently reviewed**. Only continue if it is accepted without more changes |
   | `hold` | Do not merge. Find what is missing |
   | `reject` | Check the reason. If it holds up, drop the record. Missing evidence alone is not a reason to reject |

4. **Save the review** in a matching `_reviewed.json` copy. Fill in only `reviewer`, `decision`, `notes` and `reviewed_at`. Use the reviewer's real name and actual completion time. Never overwrite other people's reviews. The merge script only checks that the reviewer and proposer have different names. **Your team must check that the review was truly independent.**
5. **Show Sachin** the final record, its accepted review, all earlier decisions, new evidence and any team rule. Ask Sachin to reply directly:

   > I reviewed the final record `[evidence ID]` and the independent review by `[reviewer]`. I approve / do not approve this record for merging. Name: ____ Date: ____

Sachin has previously given standing approval for records that pass independent review, but **get Sachin's direct decision on these sites**. Never fill in or assume it. An AI must not sign for anyone.

## 8. Merge and check

**Only continue after Sachin approves.** Work from the project root on a new Git branch. Check for other people's changes, and back up the inventory, sources and ledger. Do not commit private files or the `.venv` folder.

The commands below are for macOS or Linux. On Windows, use a Python 3.12 environment, activate it the usual way and use `python`.

1. Set up Python 3.12:

   ```console
   python3.12 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

2. Before merging, restore or rebuild `runs/phase2/v0.3/valid_mask_30m.tif`. Rebuilding it downloads data from 54 satellite scenes and checks the result:

   ```console
   python -m scripts.rebuild_mask_v03
   ```

   **If the mask is missing or its checks fail, stop.** Check the exact point and full model windows with the mask before merging. Saved coverage results are only a guide: earlier checks found full 32- and 64-cell windows for Cantonment. At Salem, they found a full 32-cell window and 4,095 of 4,096 valid cells in the 64-cell window.

3. Register every evidence and location source in [sources.csv](../configs/sources.csv). For Cantonment, `oi_oct21_police24` is already registered, but `highgroundtrfps_oct21_cantonment24` and a source for the new OSM approach still need adding. Salem's three evidence sources and its 2023 OSM source also need adding. `osm_salem_orr24` describes the 2024 road versions.

4. Create a sign-off JSON in [data/evidence/signoffs](../data/evidence/signoffs/). Use [this new-record example](../data/evidence/signoffs/signoff_2026-11-30_kadubeesanahalli.json) for its **format only**. Replace every value, including its approval wording, with the actual review and Sachin's direct decision. Link it to the correct reviewed file.

5. Test the merge on a copy. Replace `YOUR_FILE`:

   ```console
   cp data/interim/flood_inventory.json /tmp/flood_inventory_test.json
   python -m scripts.merge_signed_off_candidates --signoff data/evidence/signoffs/YOUR_FILE.json --inventory /tmp/flood_inventory_test.json
   diff -u data/interim/flood_inventory.json /tmp/flood_inventory_test.json
   python -m scripts.audit_benchmark --inventory /tmp/flood_inventory_test.json --grid runs/phase2/v0.3/grid.json --mask runs/phase2/v0.3/valid_mask_30m.tif --valid-context --report-fold-groups --output /tmp/flood_audit_test.json
   ```

   `diff` should show only the approved record and any event-window changes you have agreed. Check the new site's result in `/tmp/flood_audit_test.json`. **If you see an error or unexpected change, stop. Do not edit dates or evidence just to make the script pass.**

6. If the test is correct, merge the approved record:

   ```console
   python -m scripts.merge_signed_off_candidates --signoff data/evidence/signoffs/YOUR_FILE.json
   ```

   This adds new evidence records, including Salem's 2023 record. Use `scripts.apply_signoff_status_changes` only for status changes to records already in the inventory. It also needs an approved sign-off file and cannot update their evidence or location. See the [format example](../data/evidence/signoffs/signoff_2026-11-30_geddalahalli.json).

   **For Cantonment:** after the new record is merged, use the agreed, approved plan to mark the older one as `superseded`. If you use this script, its sign-off entry also needs `replacement_evidence_id`, and the event ID and date must match. Check the result before continuing.

7. Run the full audit:

   ```console
   python -m scripts.audit_benchmark --grid runs/phase2/v0.3/grid.json --mask runs/phase2/v0.3/valid_mask_30m.tif --valid-context --report-fold-groups --output runs/benchmark_audit/eligibility_v0.3.json
   ```

   Check:
   - `reviewed_positive_sites` is the expected total.
   - Each new site has a valid point cell and passes the valid-context check for the patch size being used. The proposed rule needs at least 98% valid cells in every owning window.
   - Nearby sites that must stay together are in the same `reviewed_fold_groups` group.

8. Rebuild the ward outputs, or the app's PDF export will stay blocked. Get the ward and population files listed in [sources.csv](../configs/sources.csv), and check that their hashes match. Then run:

   ```console
   python -m scripts.build_ward_inputs --wards data/raw/pilot/gba_wards_2025_bharatlas.geojson --population data/raw/ward_analysis/ind_pop_2025_CN_100m_R2025A_v1.tif --predictor-mask runs/phase2/v0.3/valid_mask_30m.tif --inventory data/interim/flood_inventory.json --output-dir runs/ward_analysis/v0.3 --version ward-inputs-v0.3
   ```

9. Check the app and PDF export. Update the claims ledger, [sign-off sheet](cohort_signoff_2026-11-29.md), project counts and the table below.

## 9. Progress

Add a row for each new site. **Only update the total after the merge and full audit.**

| Site | Evidence complete | Independent decision and reviewer | Sachin's decision and date | Merged | Full audit passed | Total |
| --- | --- | --- | --- | --- | --- | ---: |
| Current inventory | — | — | — | — | Saved audit matches the inventory, allowing for line endings | **14** |
| Cantonment | Draft saved; checks needed | | | | | |
| Salem | Photo needed | Gemini: `hold` | | | | |
| | | | | | | |
| | | | | | | |
| | | | | | | |
| | | | | | | |

## 10. Finished when

- [ ] Marathahalli has a recorded decision, and the total is up to date.
- [ ] Every new site meets all seven rules and has an accepted independent review, plus Sachin's direct approval.
- [ ] Storm groups and duplicates are resolved, and all sources are registered.
- [ ] The full masked audit shows at least **20 unique labelled sites**. Coverage and fold groups have been checked.
- [ ] The ward outputs are rebuilt, and the app and PDF export work.
- [ ] No May 2025 evidence was used, and any accidental results were discarded.

**Start here:** one person collects the missing Cantonment evidence, while the team works on its storm group. Choose someone else as its reviewer now, and keep them out of that work. Another teammate can start looking for new sites.
