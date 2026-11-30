# Location audit guide: 40 BBMP vulnerable points

**For the two reviewers. Expect about 3-4 hours each, plus time to settle disagreements.**

You are checking **whether each map point matches its listed name**. You are **not** checking whether it flooded.

**Use only the v2.1 sheets.** Do not use sheets from the earlier version. BBMP point data is not in Git because its reuse terms are not confirmed. Create the sheets using the first two commands in the [protocol](protocol_v2.md#run-it), or ask the project owner to send them privately. Both reviewers must use the same sheets. Do not add completed sheets to Git.

## Before you start

- Use two different people. **Neither should have seen Protocol v2 model scores, maps or results.** Do not open `results.json`, `held_out_predictions.csv`, `explanations.json`, `protocol_v2_results.md`, the decisions log, ward scores or a susceptibility map. Do not run the `models` or `all` stage.
- Do not discuss your answers until both sheets are finished.
- Reviewer A uses `data/raw/protocol_v2/audit/reviewer_a.csv`. Reviewer B uses `reviewer_b.csv`.
- Do not search for or use May 2025 flood information. You do not need flood reports for this check.

## Check each point

1. Open `map_link`.
2. Look for the listed place on the map, nearby signs, official maps or OpenStreetMap. Use `section` (the part of the city in BBMP's list) as a clue. Names were read from a PDF, so check the original if one looks incomplete.
3. Fill in these columns:

| Column | What to enter |
| --- | --- |
| `location_matches_name` | `yes`: the point is at the named place. For an area, it is inside or right beside it. `no`: evidence shows the point is somewhere else. `unsure`: the place cannot be found, has more than one likely match, or the evidence is unclear |
| `place_type` | `spot`: one junction, underpass, building or short stretch of road. `area`: a layout, neighbourhood, lake area or long road. `unclear`: you cannot tell |
| `distance_error_m` | If clearly wrong, the approximate distance to the correct place in metres. Otherwise, leave it blank |
| `evidence_link` | The map or source you used. Required for `no`, and helpful for other answers |
| `reviewer` | Your own name, written the same way in every row |
| `review_date` | The actual date, as `YYYY-MM-DD` |
| `notes` | A short reason, especially for `no`, `unsure` and `unclear` |

Do not change `point_id`, the name, coordinates or row order. **Do not guess. Use `unsure` when needed.** AI may help find a place, but you must check the evidence and choose the answer yourself.

## Settle disagreements

1. Save both finished sheets and keep the original answers.
2. Compare them. Discuss only the rows where `location_matches_name` or `place_type` is different. Ask a third person if you cannot agree.
3. Put the final answer for **all 40 rows** in `agreed.csv`. If both reviewers gave the same answer, use it. Put the names of the people who agreed the answers in `reviewer`, fill in the date, and explain changed answers in `notes`.
4. From the project root, run:

   ```console
   python -m scripts.hotspot_audit
   ```

The script stops if any answers are missing, both sheets use the same reviewer, the points do not match, or an agreed answer changes something both reviewers already agreed on.

| Result | What to do |
| --- | --- |
| **Passed:** at most 4 of 40 wrong and at most 10 of 40 unsure | Share `runs/protocol_v2/v0.2/audit_result.json`, and send the three sheets privately. Rerun the benchmark and overlap steps |
| **Failed** | Fix the location method for the full list and record the change. Keep all three old sheets, then draw a new random sample. Do not only fix these 40 points or use model results to choose which ones to remove |

Share the result, including its confidence intervals, whether it passes or fails.
