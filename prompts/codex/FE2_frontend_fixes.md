# Task FE2 (Codex): fix the web page issues found in browser testing and review

Work in the git worktree you are started in (a branch off `main`) and commit there, one issue (or a closely related group) per commit, messages starting `[codex]`. **Change only files in `web/static/`** (another agent is changing `egress/` and `contracts/` at the same time). A reviewer will render the page in a real browser before merging.

Read first:
- `docs/qa/ui_review.md`: a browser test with 11 ranked issues and screenshots in `docs/qa/img/`;
- `docs/reviews/R2_codex.md`, section "前端" (front end): 3 more issues;
- `contracts/results.schema.json` and `web/static/README.md`.

## Fix
From `docs/qa/ui_review.md`:
1. (#1) Selecting a finding must not re-centre the plan when the element is already visible; pan only if it is outside the view (or partly clipped), and never zoom out of a fitted storey.
2. (#2) At 1440×900 the plan legend and the top of "Finding details" must be visible without scrolling: compact the header, input bar and summary strip (target ~120–150 px less), and keep the details panel in view when a finding is selected (e.g. sticky right column, or scroll it into view).
3. (#3) Likely exits: if a finding has the new optional field `related_elements` (array of `{global_id, name, note}`, being added to the contract now), render them as a list of buttons that highlight those doors on the plan, each with its note; otherwise show the message as today. Do not change any wording that comes from the back end.
4. (#4) After an upload, reset the sample picker to a neutral state and show the uploaded file name.
5. (#5) Error banner gets a dismiss button.
6. (#6) Symbol key covers every marker colour used on the plan (passing exit, failing exit, warning door, data-issue door, not checked, failing room).
7. (#7) When a storey has no distance field, uncheck and disable "Heatmap" (and restore the user's choice on storeys that have one).
8. (#8) Add an inline SVG favicon (data URI) so there is no 404.
9. (#9) Not-checked hatching: stronger contrast, same angle in plan and legend; keep labels inside small or narrow rooms (shrink, abbreviate with a tooltip, or hide when they do not fit).
10. (#10) When a finding is selected, dim the routes of the other findings.
11. (#11) Consistent number formatting between "Measured" and the message (one decimal for metres); the unverified-thresholds banner explains in one sentence what it means (the limits were transcribed from the cited code pages but a person has not yet confirmed them; see `rules.yaml` in the repository), as plain text without a link. Sample descriptions come from the server; leave them.

From the review (R2, front end):
12. A storey can have two travel limits (18 m and 36 m in different areas): the legend must show every limit present (markers on the scale and text), not "No travel limit reported".
13. Storey exit count: use the new optional `storey.exits_connected` when present; otherwise count marked exits that have no travel-distance data issue.
14. Draw every part of a multi-part space when the new optional `space.parts` (list of polygons) is present; keep using `polygon` otherwise.
15. A finding whose geometry is `{"type": "path", "coords": []}` (or any empty geometry) is treated as "no geometry" (same message as `null`).
16. Hover reading over a downsampled distance field (`cell_size` larger than 0.25 m) shows "≈" and one decimal.

## Tests
Extend `web/static/lib.test.mjs` (pure-logic tests, no npm packages) for 1, 12, 13, 14, 15 and 16 at least, using small inline fixtures that include the optional fields. `node web/static/lib.test.mjs` and `node --check` on every `.js` file must pass. Keep `web/static/README.md` up to date.

In your final message: the commits (hash + one line), and anything you could not do.
