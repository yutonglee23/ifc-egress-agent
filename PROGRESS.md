# Progress

Read this first when resuming. Full plan: `<local path>` (local only).

## Status (2026-11-28)

| Step | Owner | State |
|---|---|---|
| Skeleton, contract, prompts | Claude | done |
| Research (C1, C2), synthetic models (C3), CI (C4) | Codex | done, reviewed, committed as [codex] |
| Loader, both rules, report, MCP server + skill, web API | Claude | done. FS Code values transcribed, `verified: false` |
| Independent reviews (R1, R2) | Codex, read-only | done. Claude fixed R1 findings, and Codex addressed the R2 counter-examples in C6 |
| Six-model sweep (C5) | Codex | merged. [Sweep and remaining modelling questions](docs/qa/model_sweep.md) |
| R2 fixes (C6) | Codex | merged. [Commit list and remaining limits](README.md#what-running-it-on-real-models-taught-me) |
| Web front end (FE1, FE2) | Codex | merged. Demo GIF recorder added in T1 |
| Browser test (AG1) | Antigravity | done. [Browser QA review](docs/qa/ui_review.md) |
| Portfolio page (AG2) | Antigravity | done in the separate portfolio repository |
| Threshold evidence sheet (AG4) | Antigravity | prepared outside the repository. Author verification pending |
| Final pass (C7) | Codex | merged after review. Both sample JSON files validate, 70 Python and 14 Node tests pass, and the built wheel includes the MIT licence |
| README screenshot refresh and demo GIF | Claude | done (`docs/img/ui_overview.png`, `docs/demo/demo.gif`) |
| Video, push, CV, email | author (drafts kept outside the repository) | pending |

## Author to-do

1. Check each value in `rules.yaml` against the cited PDF page using the threshold evidence sheet (Table B2 p.43, B13.4 p.52, Table B1 p.34 "Offices 9", B11.2(c)(i) p.46, B11.3(a)(iii) p.47). Set `verified: true` after checking every value and record the work in the README author row.
2. Try the updated web page after FE2 and C7. Check that the reviewer has refreshed the README screenshot before publishing.
3. Record the video (script: the video script), create the public GitHub repo, send the email (the submission email draft).

## Before pushing

- Local git identity is a placeholder (`ifc-egress-agent@localhost`). Rewrite commit authors to the author's GitHub no-reply address before the first push.
- Check the repo for personal data and secrets. `data/` and `outputs/` are ignored.
- C7 regenerated `web/static/sample_results.json` and all three plots in `docs/img/` with the current unverified ruleset. Refresh the sample JSON if the ruleset changes before publication.
