# Prompts

The test asks for "code + prompts". This folder keeps every prompt handed to an AI tool while building this repo, so a reader can see what each tool was asked to do and compare it with what came back. Commit messages are prefixed with the tool that wrote the change: `[claude]`, `[codex]`, `[antigravity]`, `[human]`.

| File | Tool | Task | Outcome |
|---|---|---|---|
| `claude/00_brief.md` | Claude Code | The test brief and the decisions given to the lead agent | Plan, contracts, checker, MCP server, README |
| `codex/C1_ifc_samples.md` | Codex CLI | Find openly licensed IFC sample models | `sources/ifc_samples.md` |
| `codex/C2_fs_code_clauses.md` | Codex CLI | Locate the HK fire-code clauses for both rules | `sources/fs_code_clauses.md`; every value re-checked against the PDF before use |
| `codex/C3_make_test_ifc.md` | Codex CLI | Generator for synthetic IFC test models | `tools/make_test_ifc.py`, `samples/synthetic/` |
| `codex/FE1_web_frontend.md` | Codex CLI | Web front end against the JSON contract (first written for Antigravity, reassigned) | `web/static/` |
| `codex/C4_ci.md` | Codex CLI | GitHub Actions running the tests on Linux and Windows | `.github/workflows/tests.yml` |
| `codex/R1_review.md` | Codex CLI (read-only) | Independent review of the checker and README (Gemini CLI was unavailable) | Findings and what was changed: see `PROGRESS.md` |
| `antigravity/AG1_ui_test.md` | Antigravity | Use the page in a real browser and report problems with screenshots | `docs/qa/` |
| `antigravity/AG2_site_page.md` | Antigravity | Add the project to the author's portfolio site (separate repo) | — |
| `../.claude/skills/egress-review/SKILL.md` | Claude Code (runtime) | How the agent reviews a model with the MCP tools | — |
