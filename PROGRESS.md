# Progress

Read this first when resuming. Full plan: `<local path>` (local only).

## Status (2026-11-28, ~05:00 MT)
| Step | Owner | State |
|---|---|---|
| S0 skeleton, contract, sample, prompts | Claude | done |
| S1 C1/C2 research, C3 synthetic generator | Codex | done, reviewed, committed as [codex] |
| S1 A1 web front end | Antigravity (author pastes `prompts/antigravity/A1_web_frontend.md`) | **not started** – prompt updated for the real-model sample and `checked`/`note` |
| S2/S3 loader, both rules, report | Claude | done; FS Code values transcribed, `verified: false` |
| S4 web API, MCP server, skill | Claude | done; agent loop tested on TU Wien model |
| S5 README, Gemini review, author test | Claude + author | README drafted; Gemini review pending; author test pending |
| S6 video, push, CV, email | author | — |

## Author to-do
1. Check each value in `rules.yaml` against the PDF page given next to it (Table B2 p.43, B13.4 p.52, Table B1 p.34 "Offices 9", B11.2(c)(i) p.46, B11.3(a)(iii) p.47). Then set `verified: true` and fill in the author row in README.
2. Paste the A1 prompt into Antigravity (folder <repo>).
3. Try the web page as a user; note what is confusing.
4. Record the video (< 3 min), create the public GitHub repo, send the email.

## Before pushing
- Local git identity is a placeholder (`ifc-egress-agent@localhost`). Rewrite commit authors to the author's GitHub no-reply address before the first push.
- Check the repo for personal data and secrets. data/ and outputs/ are ignored.
