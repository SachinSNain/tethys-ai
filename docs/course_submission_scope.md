# Course submission scope

**1 December 2026 · For the TETHYS-AI team, Codex and Claude Code**

Sachin decided that independent reviewers are not practical with the time and data we have. **Missing independent reviews do not block the course submission.** We state what was not checked instead. The rest of this page is the working plan based on that decision. The team can still change it.

This page does not change the full research rules in `implementation.md`, or any saved protocol, sign-off or result. Those rules apply if the project continues after the course.

## What we submit

1. **Official layer:** places BBMP listed as vulnerable. They are not confirmed floods. Show the 2020-21 points publicly only if reuse is allowed. The OpenCity lists are undated, and project notes date the flood-prone and low-lying uploads to July 2025. Show them only as undated context, and do not use them to train the submitted model.
2. **Flood report layer:** the current 14 sites and 20 dated observations. **Stop adding sites for this submission.**
3. **Ward comparison:** the 369 wards, with sources and missing data shown.
4. **Optional model layer:** Protocol v2.1 from branch `v3`, if it is ready in time. Label it **"Exploratory similarity to BBMP-listed vulnerable places"**.
5. **Lake and built-up change:** mapped change only. It has not been tested for accuracy and does not prove lake loss or encroachment.

Final results use no synthetic labels. The synthetic demo stays in the repository as an old experiment.

## How we handle checks we cannot do

| Check | For this submission |
| --- | --- |
| Independent review of flood sites | Not required. Call the sites **"documented flood reports, checked by the team with AI help"**. Do not call the whole set independently verified |
| 40-location check for v2.1 | Not required to show the exploratory map. Report it as **not done**. Do not fill in the sheets just to get a pass, and keep the results marked provisional |
| Cantonment, Salem and other unfinished sites | Leave them out |
| Human accuracy check of the Landsat maps | If it is not done, say the maps have not been tested for accuracy |
| May 2025 test | Keep it locked. If it is not run, report it as future work and make no claim about it |

These are limits, not passed checks. Do not change scores, records or status fields to make a check look complete. Branch `v3` still lists the 40-location check in its own steps. Aryan and the team need to agree how to handle that before merging it.

## Known limits of the flood reports

- **Geddalahalli, Shivananda, Ramamurthy Nagar and RR Nagar:** we have not confirmed who read some of the articles, or whether the reviews were independent. Some may have been AI browser reads. HT and CurlyTales count as one source because CurlyTales cites HT.
- **Khoday:** the 21 September photo shows only wet patches, not deep water. The quoted posts do not prove rain was the cause, and translations differ. The 1-2 October storm window was assumed, and other 2 October records may also use it. **The sign-off sheet's description of deep water and stuck vehicles in all three photos is wrong.** Do not use the 21 September photo as an example of a flood. The 1.3 km distance to Shivananda was not measured.
- **Marathahalli:** the flood was reported, but two possible locations are about 4.4 km apart. Show the site as **location uncertain**.
- **All sites:** this is a small set, mostly underpasses. It does not represent the whole city, and we have no confirmed dry places. If any record is changed or removed, update the counts. Any new v2.1 site check needs a new version, and the old results must be kept.

## What to say in the presentation and viva

> "Public flood records with exact dates and locations were limited. We used 14 documented flood-report sites, checked by the team with AI help, not by fully independent reviewers. Some evidence is uncertain, and one location is unclear. The official places are listed as vulnerable, not confirmed as flooded. Our model is exploratory: it shows similarity to listed places, not the chance of flooding."

If the model is included, add:

> "The model missed its 0.85 AUC target. The planned check of 40 locations was not completed."

Do not say that the model accurately predicts floods across Bengaluru, that low-scoring areas are safe, or that the model was validated using May 2025.

## Work left

1. Agree with Aryan whether `v3` will be included, and how to mark the check that was not done.
2. The app shows provisional ward scores and can open the original 30 m class raster once it is available locally and passes the saved checksum.
3. The app shows dates, sources, uncertainty and the city-wide CGWB result. Independent review of the historical maps remains open.
4. Finish the report, slides and viva answers.

If time is short, leave out the model layer. The official layer, flood reports and ward comparison can be submitted without it.
