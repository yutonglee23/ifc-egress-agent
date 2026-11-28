# Progress

Read this first when resuming. Full plan: `<local path>` (local only).

## Status
| Step | Owner | State |
|---|---|---|
| S0 skeleton, contract, sample results, prompts | Claude | done |
| S1 C1 IFC samples research | Codex | started |
| S1 C2 FS Code clause research | Codex | started |
| S1 C3 synthetic IFC generator | Codex | started |
| S1 A1 web front end | Antigravity (author pastes `prompts/antigravity/A1_web_frontend.md`) | waiting for author |
| S2 IFC loader + door-width rule + data-quality checks | Claude | next |
| S3 travel-distance rule + report.py | Claude | — |
| S4 FastAPI + MCP server + skill | Claude | — |
| S5 README, Gemini review, author test | Claude + author | — |
| S6 video, push, CV, email | author | — |

## Decisions so far
- Rules: exit-door clear width; room-to-exit travel distance. Pass/fail by code, not by the LLM.
- Thresholds live in `rules.yaml` with clause + page citations from the HK FS Code 2011 Part B; `verified: false` until the author checks them.
- Contract: `contracts/results.schema.json`; illustrative example from `contracts/examples/make_sample.py` (placeholder thresholds: 850 mm, 20 m).
- Walking distance: Dijkstra on a 0.25 m grid with 16 move directions, no corner cutting (`egress/distance.py`). scikit-image's MCP_Geometric was dropped because it only allows 8 directions (up to ~8% overestimate).
- Lesson already learned: walls thinner than one grid cell leak. Walls are buffered by half a cell and subtracted, then door openings are added back. Distances are measured to the exit door line.
- Python is uv-managed CPython 3.13 (requires-python >= 3.12); `egress` is an installed package (hatchling).

## Before pushing
- Local git identity is a placeholder (`ifc-egress-agent@localhost`). Rewrite commit authors to the author's GitHub no-reply address before the first push.
- Check the repo for personal data and secrets.
