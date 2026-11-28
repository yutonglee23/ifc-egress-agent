# Task C7 (Codex): final pass before publishing

Work in the git worktree you are started in (a branch off `main`, which now contains the six-model sweep, the R2 fixes and the front-end fixes). Commit there with messages starting `[codex]`, one topic per commit. A reviewer checks everything before it is merged and published, so prefer accuracy over polish: every sentence in the README must be true of the code at this commit.

Environment: `$env:PYTHONPATH = (Get-Location).Path; .venv\Scripts\python.exe ...`. The open IFC models are in `data\raw\<id>\` (read only; never copy them into the repo).

## 1. Likely exits as data (back end + contract)
The "no exit doors are marked" data issue lists likely exits only inside its message. Add an optional finding field `related_elements` (array of `{"global_id", "name", "note"}`) to `contracts/results.schema.json`, fill it for that data issue from `egress/exits.py` candidates (note = the reasons joined), and test it. The front end already renders the field when present.

## 2. Wording that assumes an agent on the web page
Some `fix_hint` texts say "ask the agent" / "let the agent propose", which confuses users of the web page (`docs/qa/ui_review.md`, issue #3). Rewrite them to work in both interfaces, e.g. "Mark the exit doors with Pset_DoorCommon.FireExit = true in the authoring tool; an AI agent connected through the MCP server can propose them for you to confirm (see README)." Update any test that asserts on the old text.

## 3. Regenerate derived files from the current code
- `web/static/sample_results.json` ← results for the TU Wien model with exits marked: run `tools/mark_exits.py data\raw\tuwien_custom\CustomTestModel-EscapeRouteAnalysis-ZDB-v2.ifc --write data\raw\tuwien_custom\CustomTestModel-EscapeRouteAnalysis-ZDB-v2.exits.ifc` from the worktree root (the worktree's `data/` is git-ignored and writable; the main checkout's is not), then check that copy.
- If git cannot write the worktree's index from your sandbox, package your commits as a git bundle as you did before and give its path.
- `docs/img/dead_end_l1.png`, `docs/img/office_l1.png`, `docs/img/tuwien_floor0.png` ← `tools/plot_results.py` on fresh results (`tuwien_floor0` = storey index 1 of the TU Wien marked model).
- Validate both sample JSON files against the schema.

## 4. README.md
Rewrite only what is now wrong or missing; keep the structure, voice and the author's statements. In particular:
- test counts, and "tested on six published models" with a link to `docs/qa/model_sweep.md`; add the sweep's lessons (assembly walls, door-less floor-level openings, jamb clipping, route simplification) to "What running it on real models taught me";
- the R2 section: replace "these are being fixed next" with what was fixed (list the C6 commits by hash and one line each) and anything that remains open;
- "How it works", "Design decisions" and "Limitations": update every statement the R2 fixes or the sweep changed (connected areas and per-area limits, exits counted per connected area, shafts, unfilled openings, unassigned elements, exit codes, upload limit, the ramp/3D limitation from the sweep);
- the authorship table: Codex wrote the front end (FE1, FE2), CI, the synthetic generator, the sweep, the R2 fixes, this pass, and the two read-only reviews; Antigravity did the browser test (`docs/qa/ui_review.md`) and an evidence sheet for the thresholds (kept out of the repo because it reproduces pages of the code), and the author's portfolio page; Claude Code led, built the core, reviewed and merged everything. **Do not change the author's row**, except to keep its HTML comment.
- Keep the hero image line but point it to `docs/qa/img/readme_overview.png` with an accurate caption (the reviewer will refresh the screenshot).

## 5. PROGRESS.md
Update the status table and the author's to-do list to match.

## 6. Licence (the author chose MIT)
- Add `LICENSE` with the standard MIT text, `Copyright (c) 2026 Yutong Li`.
- Add `license = "MIT"` (and `license-files = ["LICENSE"]` if the build backend accepts it; check with a build dry run or by reading hatchling's docs installed in the venv) to `pyproject.toml`.
- Add a short "Licence" section at the end of the README: the code is MIT; the open IFC models keep their own licences and are fetched, not redistributed (point to the Credits section); `docs/qa/img` figures derived from those models carry the attributions given under them.

## Done means
All Python tests and `node web/static/lib.test.mjs` pass; both sample JSON files validate; in your final message list the commits and every README statement you were unsure about.
