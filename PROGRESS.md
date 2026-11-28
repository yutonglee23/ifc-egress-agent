# Progress

Read this first when resuming. Full plan: `<local path>` (local only).

## Status (2026-11-28, ~06:00 MT)
| Step | Owner | State |
|---|---|---|
| Skeleton, contract, prompts | Claude | done |
| Research (C1, C2), synthetic models (C3), CI (C4) | Codex | done, reviewed, committed as [codex] |
| Loader, both rules, report, MCP server + skill, web API | Claude | done; FS Code values transcribed, `verified: false` |
| Independent review (R1) | Codex, read-only (Gemini CLI had no API key) | done; 7 false-pass/unsafe-edit cases fixed with regression tests |
| Web front end (FE1) | Codex | **running** |
| Browser test (AG1) | Antigravity – author pastes `prompts/antigravity/AG1_ui_test.md` | after FE1 |
| Portfolio page (AG2, optional) | Antigravity – author pastes `prompts/antigravity/AG2_site_page.md` | any time |
| Video, push, CV, email | author (drafts kept outside the repository) | — |

## Author to-do
1. Check each value in `rules.yaml` against the PDF page next to it (Table B2 p.43, B13.4 p.52, Table B1 p.34 "Offices 9", B11.2(c)(i) p.46, B11.3(a)(iii) p.47). Then set `verified: true` and fill in the author row in README.
2. After FE1: paste AG1 into Antigravity; try the page yourself; note what is confusing.
3. Record the video (script: the video script), create the public GitHub repo, send the email (the submission email draft).

## Before pushing
- Local git identity is a placeholder (`ifc-egress-agent@localhost`). Rewrite commit authors to the author's GitHub no-reply address before the first push.
- Check the repo for personal data and secrets. `data/` and `outputs/` are ignored.
- Regenerate `web/static/sample_results.json` and `docs/img/*` from the current code.
