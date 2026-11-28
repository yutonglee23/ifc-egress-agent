# Task AG4 (Antigravity): evidence sheet for the rule thresholds

Open the folder `<repo>`. **Do not modify any existing file** (in particular not `rules.yaml`). Write only under `outputs/verification/` (this folder is git-ignored on purpose: it will contain excerpts of a copyrighted code document, which must not be published).

## Context
`rules.yaml` holds the thresholds the checker uses, each with the clause and PDF page it was transcribed from (Hong Kong *Code of Practice for Fire Safety in Buildings 2011*, 2024 Edition). The PDF is at `data/raw/fs_code/fs_code2011.pdf` (246 pages; "PDF page" = page number in a PDF viewer, which differs from the printed page number). The author must confirm every value before `verified` is set to true. Your job is to make that confirmation fast and reliable: put each value next to an image of the exact source text.

## For each item below
Open the PDF at the given page (a browser's PDF viewer is fine), screenshot the relevant table or clause, crop it so the governing text is readable, and save it as `outputs/verification/img/<item>.png`. Then compare it with `rules.yaml`.

| Item | rules.yaml parameter | Value in rules.yaml | Source to look at |
|---|---|---|---|
| table_b1_office | `door_width.occupancy_factor_m2_per_person` | 9 m²/person | Table B1, use classification 4a "Offices" row (PDF p.34). Also report exactly what the neighbouring rows ("Board rooms, conference rooms, function rooms", "Staff rooms") say; their values were ambiguous in text extraction. |
| table_b2 | `door_width.exit_door_min_width_by_capacity` | all 9 rows | Table B2, column "Minimum Width (in mm) of each Exit door" (PDF p.43), and note 2 under the table. Check every row, including that 201–300 and 301–500 are both 1050 and 1501–3000 is 1500. |
| b13_4 | `door_width.absolute_min_mm` | 750 mm | Clause B13.4 (PDF p.52) |
| b11_2_c_i | `travel_distance.max_deadend_m` | 18 m | Clause B11.2(c)(i) (PDF p.46) |
| b11_3_a_iii | `travel_distance.max_travel_two_or_more_exits_m` | 36 m | Clause B11.3(a)(iii) (PDF p.47) |
| def_travel_distance | measurement end point: centre of the exit door | — | Definition of "Travel distance" in Part A (PDF p.27) |

Also check on the Buildings Department website (bd.gov.hk, "Codes and Design Manuals") whether the 2024 Edition is still the current edition, and note the date you checked.

## Deliverable
`outputs/verification/thresholds_check.md`: one section per item with the image embedded, a short quote of the governing words (under 30 words), the value in `rules.yaml`, and a verdict: **matches** / **does not match** / **unclear**, with one sentence of explanation. Start the file with a summary table of the verdicts. In your final message, list any item that does not match or is unclear.
