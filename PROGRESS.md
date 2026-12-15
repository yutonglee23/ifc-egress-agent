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
| Threshold evidence sheet (AG4) | Antigravity | prepared outside the repository |
| Threshold re-check (2026-12-15) | Claude | done, all six match; `verified: true`, details in `rules.yaml` `verification` (no person re-read the pages) |
| Final pass (C7) | Codex | merged after review. Both sample JSON files validate, 70 Python and 14 Node tests pass, and the built wheel includes the MIT licence |
| README screenshot refresh and demo GIF | Claude | done (`docs/img/ui_overview.png`, `docs/demo/demo.gif`) |
| Walkthrough video (2026-12-15) | Codex first cut, Claude final | published on the portfolio site and linked in the README |
| CV, email | author (drafts kept outside the repository) | pending |

## Author to-do

1. ~~Check each value in `rules.yaml` against the cited PDF page.~~ Delegated to Claude on 2026-12-15 and done.
2. Try the updated web page after FE2 and C7. Check that the reviewer has refreshed the README screenshot before publishing.
3. ~~Record the video, create the public GitHub repo.~~ Done. Send the email (the submission email draft).

## Publication

- History sanitised before the first push (local paths and private file names replaced; see the commit "Update commit references after sanitising the history for publication"); all commits use the author's GitHub no-reply address.
- Public repository: https://github.com/yutonglee23/ifc-egress-agent
- `data/` and `outputs/` stay local. Regenerate `web/static/sample_results.json` if the ruleset changes.
