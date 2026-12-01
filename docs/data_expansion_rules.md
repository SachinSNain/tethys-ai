# Data expansion rules (for a possible Protocol v3.0)

**Written before the search for new sources.** v2.1 and v2.2 scores were already known. v2.1 stays the baseline. This file contains no model scores.

## A source of listed places is accepted only if
1. **Publisher:** it comes from BBMP, KSNDMC, the traffic police, another public authority, or a study that explains how it collected its places.
2. **Date:** there is proof that this exact version was published before 1 May 2025. A file name, catalogue date or upload date is not enough if the file could have changed later. If unsure, hold it.
3. **Meaning:** it names places that flooded, were waterlogged or were called flood-vulnerable. Lists made only from elevation, drains, a flood model or our own inputs are rejected, because they could teach the model its own inputs.
4. **Location:** it gives coordinates, or place details that two people can locate separately without seeing scores. **Never guess a location.**
5. **New information:** check it against the 2020-21 BBMP list and other sources. Repeats are not new places or independent evidence.
6. **Reuse:** record the licence or terms. If they are unclear, keep the raw data private, as with the BBMP list.

**Do not consider model scores when accepting or rejecting a source.** Record every source checked and the reason for the decision.

## How accepted places may be used
- Keep the original source, date and meaning of each place. Do not mix dated floods and "vulnerable" places as if they were the same kind of label.
- Group repeats within 100 m before making test areas. Places within 300 m of a verified site stay out of training and the main test, as in v2.1.
- The 14 verified sites and any later verified sites remain a separate check. They are never used for training, tuning or choosing a model.
- **Comparing versions:** adding listed places also changes the background rules and the test. Before running it, write the v3.0 rules and commit them. Report both versions on the same v2.1 test rows, with the same purge applied to all training rows. Remove new training places and backgrounds that conflict with those test rows. Report the new places separately. v2.1 areas have already been seen, so any gain is exploratory.

## New map inputs
A new input must show conditions before 2022, cover the study area, have a known source and licence, and pass quality checks **before** it is tested in a model. Drain data also needs a check for uneven coverage, because missing drains are not the same as no drains.

## May 2025
Do not search for, open or use May 2025 flood locations or details. Searches must target material published before 2025. If such details appear, stop reading that result and record only the number discarded.
